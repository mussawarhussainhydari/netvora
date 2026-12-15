/* Netvora Site Vault v1.5.12.3
   Local-only encrypted site credentials.
   - Vault and share files: AES-GCM-256, key derived with PBKDF2-SHA256.
   - PIN and plaintext passwords are never written to localStorage or files.
   - Import parsing happens entirely on this device. Nothing is uploaded.
   This file is the source; tools/sync_site_vault.py embeds it into
   app.py (laptop) and MainActivity.java (Android). */
(function () {
  'use strict';

  var VAULT_KEY = 'netvora_site_vault_v1';
  var ITERATIONS = 210000;
  var AUTO_LOCK_MS = 5 * 60 * 1000;

  /* ---------------- pure helpers (also used by tests) ---------------- */

  function b64encode(bytes) {
    var bin = '';
    var arr = new Uint8Array(bytes);
    for (var i = 0; i < arr.length; i += 0x8000) {
      bin += String.fromCharCode.apply(null, arr.subarray(i, i + 0x8000));
    }
    return btoa(bin);
  }
  function b64decode(text) {
    var bin = atob(String(text || ''));
    var arr = new Uint8Array(bin.length);
    for (var i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
    return arr;
  }
  function subtle() {
    if (typeof crypto !== 'undefined' && crypto.subtle) return crypto.subtle;
    throw new Error('Secure crypto is not available here. On the laptop open http://127.0.0.1:8765 (not the LAN IP), or use the Netvora Android app.');
  }
  function randomBytes(n) {
    var arr = new Uint8Array(n);
    crypto.getRandomValues(arr);
    return arr;
  }
  async function deriveKey(pin, salt, iterations) {
    var base = await subtle().importKey('raw', new TextEncoder().encode(String(pin)), 'PBKDF2', false, ['deriveKey']);
    return subtle().deriveKey(
      { name: 'PBKDF2', salt: salt, iterations: iterations || ITERATIONS, hash: 'SHA-256' },
      base, { name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt']);
  }
  async function encryptJson(pin, obj, format) {
    if (!pin || String(pin).length < 4) throw new Error('PIN kam se kam 4 characters ka rakhein.');
    var salt = randomBytes(16);
    var iv = randomBytes(12);
    var key = await deriveKey(pin, salt, ITERATIONS);
    var data = await subtle().encrypt({ name: 'AES-GCM', iv: iv }, key,
      new TextEncoder().encode(JSON.stringify(obj)));
    return {
      format: format || 'netvora-vault', v: 1, kdf: 'PBKDF2-SHA256',
      iterations: ITERATIONS, cipher: 'AES-GCM-256',
      salt: b64encode(salt), iv: b64encode(iv), data: b64encode(data),
      createdAt: new Date().toISOString()
    };
  }
  async function decryptJson(pin, envelope) {
    if (!envelope || !envelope.salt || !envelope.iv || !envelope.data) {
      throw new Error('Ye Netvora vault/share file nahi lagti.');
    }
    var key = await deriveKey(pin, b64decode(envelope.salt), envelope.iterations || ITERATIONS);
    var plain;
    try {
      plain = await subtle().decrypt({ name: 'AES-GCM', iv: b64decode(envelope.iv) }, key, b64decode(envelope.data));
    } catch (e) {
      throw new Error('PIN ghalat hai ya file kharab hai.');
    }
    return JSON.parse(new TextDecoder().decode(plain));
  }

  function cleanValue(v) {
    v = stripWhatsAppHeader(String(v || "").split(String.fromCharCode(10))[0]);
    if (/^\[?\d{1,2}[\/.\-]\d{1,2}([\/.\-]\d{2,4})?[,\s]+\d{1,2}:\d{2}/.test(String(v).trim())) return "";
    return String(v == null ? '' : v).trim().replace(/^["']|["']$/g, '').replace(/[,;]+$/, '').trim();
  }
  function validIp(ip) {
    var p = String(ip || '').split('.');
    return p.length === 4 && p.every(function (x) { return /^\d{1,3}$/.test(x) && Number(x) <= 255; });
  }
  function findIps(text) {
    var out = [];
    var re = /\b(?:\d{1,3}\.){3}\d{1,3}\b/g;
    var m;
    while ((m = re.exec(String(text || ''))) !== null) {
      if (validIp(m[0]) && out.indexOf(m[0]) < 0) out.push(m[0]);
    }
    return out;
  }
  function entryKey(e) {
    return [e.site, e.ip, e.username, e.password, e.deviceName]
      .map(function (x) { return String(x || '').trim().toLowerCase(); }).join('|');
  }
  function dedupeEntries(entries) {
    var seen = {}, out = [];
    (entries || []).forEach(function (e) {
      var k = entryKey(e);
      if (!seen[k]) { seen[k] = 1; out.push(e); }
    });
    return out;
  }
  function inferDeviceType(text) {
    var t = String(text || '').toLowerCase();
    if (/\bnvr\b|network video/.test(t)) return 'NVR';
    if (/\bdvr\b/.test(t)) return 'DVR';
    if (/router|gateway|ont|modem|wi-?fi|ssid/.test(t)) return 'Router/Wi-Fi';
    if (/switch/.test(t)) return 'Switch';
    if (/\bzk\b|zkteco|attendance|access control/.test(t)) return 'ZK Device';
    if (/camera|ipc|\bcam\b|hikvision|dahua|unv|uniview|imou|ezviz/.test(t)) return 'Camera';
    return '';
  }

  var LABELS = [
    ['site', /^(site|customer|client|project|shop|branch|company)\s*(name)?\s*[:=\-]\s*(.+)$/i],
    ['location', /^(location|address|area|city)\s*[:=\-]\s*(.+)$/i],
    ['deviceName', /^(device|camera|nvr|dvr|router|switch)\s*(name|no\.?|number)?\s*[:=\-]\s*(.+)$/i],
    ['ip', /^(ip|ip address|address ip|host)\s*[:=\-]\s*(.+)$/i],
    ['username', /^(user\s*name|username|user|login|id|admin user)\s*[:=\-]\s*(.+)$/i],
    ['password', /^(wi-?fi\s*)?(password|pass|pwd|pin code|admin password)\s*[:=\-]\s*(.+)$/i],
    ['notes', /^(notes?|remarks?|detail|details)\s*[:=\-]\s*(.+)$/i]
  ];
  function parseLabelSegments(line) {
    /* Handles "User: admin Pass: xyz IP: 192.168.1.64" on one line. */
    var re = /(site|customer|client|project|location|address|device|camera|nvr|dvr|router|switch|ip(?:\s*address)?|user\s*name|username|user|login|id|wi-?fi\s*password|password|pass|pwd|notes?|remarks?)\s*[:=]\s*/gi;
    var hits = [], m;
    while ((m = re.exec(line)) !== null) hits.push({ label: m[1].toLowerCase(), start: m.index, valueStart: re.lastIndex });
    if (hits.length < 2) return null;
    var fields = {};
    hits.forEach(function (h, i) {
      var end = i + 1 < hits.length ? hits[i + 1].start : line.length;
      var value = cleanValue(line.slice(h.valueStart, end));
      if (/^(site|customer|client|project)$/.test(h.label)) fields.site = value;
      else if (/^(location|address)$/.test(h.label)) fields.location = value;
      else if (/^(device|camera|nvr|dvr|router|switch)$/.test(h.label)) fields.deviceName = value;
      else if (/^ip/.test(h.label)) fields.ip = (findIps(value)[0] || value);
      else if (/^(user|login|id)/.test(h.label)) fields.username = value.split(/\s+/)[0];
      else if (/(password|pass|pwd)$/.test(h.label)) fields.password = value;
      else fields.notes = value;
    });
    return fields;
  }
  function applyLine(entry, line) {
    var seg = parseLabelSegments(line);
    if (seg) {
      Object.keys(seg).forEach(function (k) { if (seg[k]) entry[k] = seg[k]; });
      return true;
    }
    for (var i = 0; i < LABELS.length; i++) {
      var m = line.match(LABELS[i][1]);
      if (m) {
        var field = LABELS[i][0];
        var value = cleanValue(m[m.length - 1]);
        if (field === 'ip') value = findIps(value)[0] || value;
        if (field === 'username') value = value.split(/\s+/)[0];
        if (value) entry[field] = value;
        return true;
      }
    }
    return false;
  }
  function isCredentialBlock(text, entry) {
    if (isWhatsAppSystemText(text)) return false;
    var t = String(text || '').toLowerCase();
    var hasKeyword = /\b(nvr|dvr|camera|ipc|cam|router|switch|site|hikvision|dahua|unv|uniview|wi-?fi|ssid|zkteco)\b/.test(t);
    if (entry.password && (entry.ip || entry.username || entry.site || hasKeyword)) return true;
    if (entry.username && entry.ip) return true;
    if (entry.ip && hasKeyword && (entry.username || entry.password)) return true;
    return false;
  }
  var WA_DATE = "(?:\\d{4}-\\d{1,2}-\\d{1,2}|\\d{1,2}[\\/.\\-]\\d{1,2}(?:[\\/.\\-]\\d{2,4})?)";
  var WA_TIME = "\\d{1,2}:\\d{2}(?::\\d{2})?\\s*(?:[AaPp]\\.?[Mm]\\.?)?";
  var WA_PRE = "^[\\u200e\\u200f\\ufeff\\s]*";
  var headerRes = [
    new RegExp(WA_PRE + "\\[\\s*" + WA_DATE + "[,\\s]+" + WA_TIME + "\\s*\\]\\s*[^:\\n]{1,80}?:\\s?(.*)$"),
    new RegExp(WA_PRE + WA_DATE + "[,\\s]+" + WA_TIME + "\\s*[-\\u2013\\u2014]\\s*[^:\\n]{1,80}?:\\s?(.*)$"),
    /^\s*\[(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2},?\s+\d{4}[,\s]+\d{1,2}:\d{2}(?::\d{2})?\s*(?:[AaPp]\.?[Mm]\.?)?\]\s*[^:\n]{1,80}?:\s?(.*)$/i,
    new RegExp(WA_PRE + "\\[\\s*" + WA_DATE + "[,\\s]+" + WA_TIME + "\\s*\\]\\s*(.*)$"),
    new RegExp(WA_PRE + WA_DATE + "[,\\s]+" + WA_TIME + "\\s*[-\\u2013\\u2014]\\s*(.*)$")
  ];
  function stripWhatsAppHeader(line) {
    var t = String(line == null ? "" : line);
    for (var i = 0; i < headerRes.length; i++) { var m = t.match(headerRes[i]); if (m) return m[1]; }
    return t;
  }
  function isWhatsAppSystemText(t) {
    return /end-to-end encrypted|messages and calls are|created group|added you|security code changed|media omitted|this message was deleted|you deleted this message/i.test(String(t || ""));
  }
  function splitMessages(text) {
    var lines = String(text || '').replace(/\r\n?/g, '\n').split('\n');
    var messages = [], current = null, sawHeader = false;
    lines.forEach(function (line) {
      var matched = null;
      for (var i = 0; i < headerRes.length; i++) {
        matched = line.match(headerRes[i]);
        if (matched) break;
      }
      if (matched) {
        sawHeader = true;
        current = [matched[1] || ''];
        messages.push(current);
      } else if (current) {
        current.push(line);
      } else {
        current = [line];
        messages.push(current);
      }
    });
    if (!sawHeader) {
      /* Pasted text: split on blank lines, keep line groups together. */
      return String(text || '').replace(/\r\n?/g, '\n').split(/\n\s*\n/)
        .map(function (b) { return b.split('\n'); })
        .filter(function (b) { return b.join('').trim(); });
    }
    return messages;
  }
  function parseBlock(lines, context) {
    var entries = [];
    var entry = { site: context.site || '', location: context.location || '', deviceType: '', deviceName: '', ip: '', username: '', password: '', notes: '' };
    var heading = '';
    var sawLabel = false;
    function flush() {
      var text = lines.join('\n');
      if (!entry.ip) {
        var ips = findIps(text);
        if (ips.length === 1) entry.ip = ips[0];
      }
      if (!entry.site && heading) entry.site = heading;
      if (!entry.deviceType) entry.deviceType = inferDeviceType((entry.deviceName || '') + ' ' + text);
      if (isCredentialBlock(text, entry)) {
        entries.push({
          site: entry.site || 'Unknown Site', location: entry.location || '',
          deviceType: entry.deviceType || '', deviceName: entry.deviceName || '',
          ip: entry.ip || '', username: entry.username || '',
          password: entry.password || '', notes: entry.notes || ''
        });
      }
    }
    lines.forEach(function (raw) {
      var line = String(raw || '').trim();
      if (!line) return;
      if (/^(messages and calls are end-to-end encrypted|<media omitted>|image omitted|video omitted|audio omitted|document omitted|sticker omitted|gif omitted|this message was deleted|you deleted this message)/i.test(line)) return;
      var probe = { site: '', location: '', deviceName: '', ip: '', username: '', password: '', notes: '' };
      var wasLabel = applyLine(probe, line);
      var startsNewDevice = wasLabel && ((probe.ip && entry.ip && probe.ip !== entry.ip) ||
        (probe.deviceName && entry.deviceName && probe.deviceName !== entry.deviceName && (entry.ip || entry.password)));
      if (startsNewDevice) {
        var keepSite = entry.site, keepLoc = entry.location;
        flush();
        entry = { site: keepSite, location: keepLoc, deviceType: '', deviceName: '', ip: '', username: '', password: '', notes: '' };
      }
      if (wasLabel) {
        sawLabel = true;
        Object.keys(probe).forEach(function (k) { if (probe[k]) entry[k] = probe[k]; });
      } else {
        var ips = findIps(line);
        if (ips.length && !entry.ip && line.length < 80) entry.ip = ips[0];
        else if (!sawLabel && !heading && line.length >= 2 && line.length <= 70 &&
                 !/[.!?]$/.test(line) && line.split(/\s+/).length <= 8) {
          heading = cleanValue(line.replace(/^[-*#\s]+/, ''));
        } else if (entry.password || entry.username) {
          entry.notes = (entry.notes ? entry.notes + ' ' : '') + line;
        }
      }
    });
    flush();
    if (entries.length) {
      context.site = entries[entries.length - 1].site;
      context.location = entries[entries.length - 1].location || context.location || '';
    } else if (heading && /\b(site|customer|shop|branch|project)\b/i.test(heading)) {
      context.site = heading.replace(/^(site|customer|shop|branch|project)\s*[:\-]?\s*/i, '');
    }
    return entries;
  }
  function parseText(text) {
    var context = { site: '', location: '' };
    var out = [];
    splitMessages(text).forEach(function (lines) {
      out = out.concat(parseBlock(lines, context));
    });
    out.sort(function (a, b) { var x = String(a.site || "").toLowerCase(), y = String(b.site || "").toLowerCase(); if (x < y) return -1; if (x > y) return 1; return String(a.deviceType || "").localeCompare(String(b.deviceType || "")); });
    return dedupeEntries(out);
  }
  function parseCsv(text) {
    var rows = [], row = [], cell = '', quoted = false;
    var s = String(text || '').replace(/^\uFEFF/, '');
    for (var i = 0; i < s.length; i++) {
      var c = s[i];
      if (quoted) {
        if (c === '"') {
          if (s[i + 1] === '"') { cell += '"'; i++; } else quoted = false;
        } else cell += c;
      } else if (c === '"') quoted = true;
      else if (c === ',') { row.push(cell); cell = ''; }
      else if (c === '\n') { row.push(cell); rows.push(row); row = []; cell = ''; }
      else if (c !== '\r') cell += c;
    }
    if (cell !== '' || row.length) { row.push(cell); rows.push(row); }
    rows = rows.filter(function (r) { return r.join('').trim(); });
    if (!rows.length) return [];
    var head = rows[0].map(function (h) { return h.trim().toLowerCase(); });
    function idx(names) {
      for (var j = 0; j < names.length; j++) {
        var k = head.indexOf(names[j]);
        if (k >= 0) return k;
      }
      return -1;
    }
    var col = {
      site: idx(['site name', 'site', 'customer', 'client', 'project']),
      location: idx(['location', 'address', 'area', 'city']),
      deviceType: idx(['device type', 'type']),
      deviceName: idx(['device name', 'device', 'camera', 'name']),
      ip: idx(['ip address', 'ip', 'host']),
      username: idx(['username', 'user name', 'user', 'login', 'id']),
      password: idx(['password', 'pass', 'pwd']),
      notes: idx(['notes', 'note', 'remarks'])
    };
    if (col.site < 0 && col.ip < 0 && col.password < 0) return parseText(text);
    var out = [];
    rows.slice(1).forEach(function (r) {
      function get(k) { return col[k] >= 0 ? cleanValue(r[col[k]] || '') : ''; }
      var e = {
        site: get('site') || 'Unknown Site', location: get('location'),
        deviceType: get('deviceType'), deviceName: get('deviceName'),
        ip: findIps(get('ip'))[0] || get('ip'), username: get('username'),
        password: get('password'), notes: get('notes')
      };
      if (/^example site/i.test(e.site)) return;
      if (e.site !== 'Unknown Site' || e.ip || e.username || e.password) out.push(e);
    });
    return dedupeEntries(out);
  }
  function parseImport(text, filename) {
    if (/\.csv$/i.test(filename || '') || /^[^,\n]*(site name|ip address|username|password)[^,\n]*,/im.test(String(text || '').split('\n')[0] || '')) {
      return parseCsv(text);
    }
    return parseText(text);
  }

  function isZipBuffer(buf) {
    var b = new Uint8Array(buf);
    return b.length > 4 && b[0] === 0x50 && b[1] === 0x4b && (b[2] === 3 || b[2] === 5 || b[2] === 7);
  }
  function decodeUtf8(bytes) {
    var t = new TextDecoder("utf-8").decode(bytes);
    return t.charCodeAt(0) === 0xfeff ? t.slice(1) : t;
  }
  async function inflateRaw(bytes) {
    if (typeof DecompressionStream === "undefined") throw new Error("ZIP kholne ke liye app update / naya browser chahiye.");
    var stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("deflate-raw"));
    return new Uint8Array(await new Response(stream).arrayBuffer());
  }
  async function extractZipText(buf) {
    if (!isZipBuffer(buf)) throw new Error("Ye ZIP file nahi lagti.");
    var view = new DataView(buf); var bytes = new Uint8Array(buf);
    var eocd = -1;
    for (var i = buf.byteLength - 22; i >= Math.max(0, buf.byteLength - 65557); i--) {
      if (view.getUint32(i, true) === 0x06054b50) { eocd = i; break; }
    }
    if (eocd < 0) throw new Error("ZIP file kharab hai (end record nahi mila).");
    var count = view.getUint16(eocd + 10, true);
    var offset = view.getUint32(eocd + 16, true);
    var entries = [];
    for (var n = 0; n < count; n++) {
      if (view.getUint32(offset, true) !== 0x02014b50) break;
      var method = view.getUint16(offset + 10, true);
      var compSize = view.getUint32(offset + 20, true);
      var size = view.getUint32(offset + 24, true);
      var nameLen = view.getUint16(offset + 28, true);
      var extraLen = view.getUint16(offset + 30, true);
      var commentLen = view.getUint16(offset + 32, true);
      var localOffset = view.getUint32(offset + 42, true);
      var name = decodeUtf8(bytes.slice(offset + 46, offset + 46 + nameLen));
      entries.push({ name: name, method: method, compSize: compSize, size: size, localOffset: localOffset });
      offset += 46 + nameLen + extraLen + commentLen;
    }
    var texts = entries.filter(function (e) { return /\.(txt|csv)$/i.test(e.name) && e.name.indexOf("__MACOSX") !== 0; });
    if (!texts.length) throw new Error("ZIP ke andar chat .txt file nahi mili. WhatsApp export ZIP select karein.");
    texts.sort(function (a, b) {
      var score = function (e) { return /_chat\.txt$/i.test(e.name) ? 0 : (/whatsapp.*\.txt$/i.test(e.name) ? 1 : 2); };
      return score(a) - score(b) || b.size - a.size;
    });
    var chosen = texts[0].name.toLowerCase().indexOf("_chat") >= 0 || texts.length === 1 ? [texts[0]] : texts;
    var parts = [];
    for (var c = 0; c < chosen.length; c++) {
      var e = chosen[c];
      if (e.size > 20971520) throw new Error("Chat file bohat bari hai (20 MB se zyada).");
      var lo = e.localOffset;
      if (view.getUint32(lo, true) !== 0x04034b50) throw new Error("ZIP file kharab hai.");
      var start = lo + 30 + view.getUint16(lo + 26, true) + view.getUint16(lo + 28, true);
      var data = bytes.slice(start, start + e.compSize);
      var raw = e.method === 0 ? data : (e.method === 8 ? await inflateRaw(data) : null);
      if (!raw) throw new Error("ZIP compression type support nahi: " + e.method);
      parts.push(decodeUtf8(raw));
    }
    return parts.join(String.fromCharCode(10));
  }
  var api = {
    encryptJson: encryptJson, decryptJson: decryptJson,
    parseText: parseText, parseCsv: parseCsv, parseImport: parseImport, stripWhatsAppHeader: stripWhatsAppHeader, extractZipText: extractZipText, isZipBuffer: isZipBuffer,
    dedupeEntries: dedupeEntries, entryKey: entryKey, validIp: validIp,
    ITERATIONS: ITERATIONS
  };
  if (typeof window !== 'undefined') window.NetvoraVault = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  if (typeof document === 'undefined' || !document.body) return;

  /* ---------------- UI ---------------- */

  var state = {
    pin: null, entries: [], preview: [], shared: [], sharedSearch: '',
    shown: {}, lockTimer: null, editingId: null
  };
  function el(id) { return document.getElementById(id); }
  function esc(s) {
    return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function uid() {
    return 'v' + Date.now().toString(36) + Math.random().toString(36).slice(2, 9);
  }
  function status(msg, ok) {
    var n = el('nvStatus');
    if (n) n.innerHTML = '<span style="color:' + (ok === false ? '#f87171' : '#22c55e') + '">' + esc(msg) + '</span>';
  }
  function touchLockTimer() {
    if (state.lockTimer) clearTimeout(state.lockTimer);
    if (state.pin) state.lockTimer = setTimeout(function () { lockVault('Auto-lock: 5 minute guzar gaye.'); }, AUTO_LOCK_MS);
  }
  function storedEnvelope() {
    try {
      var raw = localStorage.getItem(VAULT_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch (e) { return null; }
  }
  async function persist() {
    if (!state.pin) throw new Error('Vault locked hai.');
    var env = await encryptJson(state.pin, { entries: state.entries }, 'netvora-vault');
    localStorage.setItem(VAULT_KEY, JSON.stringify(env));
    touchLockTimer();
  }
  function lockVault(msg) {
    state.pin = null; state.entries = []; state.preview = []; state.shown = {}; state.editingId = null;
    if (state.lockTimer) clearTimeout(state.lockTimer);
    renderVault();
    if (msg) status(msg, true);
  }
  async function setPin() {
    var pin = el('nvNewPin').value, pin2 = el('nvNewPin2').value;
    if (!pin || pin.length < 4) { status('PIN kam se kam 4 characters ka rakhein. 6 digit behtar hai.', false); return; }
    if (pin !== pin2) { status('Dono PIN match nahi kar rahe.', false); return; }
    state.pin = pin; state.entries = [];
    try {
      await persist();
      el('nvNewPin').value = ''; el('nvNewPin2').value = '';
      renderVault();
      status('Site Vault ban gaya. PIN yaad rakhein — PIN bhool gaye to data wapas nahi milega.', true);
    } catch (e) { state.pin = null; status(e.message, false); }
  }
  async function unlock() {
    var pin = el('nvPin').value;
    var env = storedEnvelope();
    if (!env) { status('Pehle PIN set karein.', false); return; }
    try {
      var data = await decryptJson(pin, env);
      state.pin = pin;
      state.entries = (data.entries || []).map(normalizeEntry);
      el('nvPin').value = '';
      touchLockTimer();
      renderVault();
      status('Vault khul gaya. ' + state.entries.length + ' entries hain.', true);
    } catch (e) { status(e.message, false); }
  }
  function normalizeEntry(e) {
    return {
      id: e.id || uid(), site: e.site || 'Unknown Site', location: e.location || '',
      deviceType: e.deviceType || '', deviceName: e.deviceName || '', ip: e.ip || '',
      username: e.username || '', password: e.password || '', notes: e.notes || '',
      updatedAt: e.updatedAt || ''
    };
  }
  function deleteVault() {
    if (!confirm('Poora Site Vault delete kar dun? Saari saved site details chali jayengi.')) return;
    if (!confirm('Pakka? Ye wapas nahi aayega.')) return;
    localStorage.removeItem(VAULT_KEY);
    lockVault('Site Vault delete ho gaya. Ab naya PIN set kar sakte hain.');
  }
  async function changePin() {
    var pin = el('nvChangePin').value, pin2 = el('nvChangePin2').value;
    if (!pin || pin.length < 4) { status('Naya PIN kam se kam 4 characters ka rakhein.', false); return; }
    if (pin !== pin2) { status('Dono naye PIN match nahi kar rahe.', false); return; }
    var old = state.pin;
    state.pin = pin;
    try {
      await persist();
      el('nvChangePin').value = ''; el('nvChangePin2').value = '';
      status('Vault PIN change ho gaya.', true);
    } catch (e) { state.pin = old; status(e.message, false); }
  }

    function readFile(file) {
      return new Promise(function (resolve, reject) {
        var reader = new FileReader();
        reader.onload = async function () {
          try {
            var buf = reader.result;
            if (isZipBuffer(buf)) resolve(await extractZipText(buf));
            else resolve(decodeUtf8(new Uint8Array(buf)));
          } catch (e) { reject(e); }
        };
        reader.onerror = function () { reject(new Error("File parh nahi sakti.")); };
        reader.readAsArrayBuffer(file);
      });
    }
  async function importFile(input) {
    if (!input.files || !input.files[0]) return;
    var file = input.files[0];
    try {
      var text = await readFile(file);
      showPreview(parseImport(text, file.name), file.name);
    } catch (e) { status(e.message, false); }
    input.value = '';
  }
  function importPaste() {
    var text = el('nvPaste').value;
    if (!text.trim()) { status('Pehle WhatsApp chat se copy kiya hua data paste karein.', false); return; }
    showPreview(parseImport(text, ''), 'pasted data');
  }
  function showPreview(entries, source) {
    state.preview = dedupeEntries(entries).map(normalizeEntry);
    touchLockTimer();
    renderPreview();
    if (state.preview.length) {
      status(source + ' se ' + state.preview.length + ' site entries mili. Check kar ke Save dabayein. Baaki chats save nahi hongi.', true);
    } else {
      status('Is data mein site password/IP wali entries nahi mili. WhatsApp chat export (.txt) ya sahi messages copy kar ke dobara try karein.', false);
    }
  }
  function renderPreview() {
    var box = el('nvPreview');
    if (!box) return;
    if (!state.preview.length) { box.innerHTML = ''; return; }
    var html = '<h3>Import Preview (' + state.preview.length + ')</h3>' +
      '<p class="nv-muted">Jo entry galat ho usay uncheck kar dein. Site ka naam yahin theek bhi kar sakte hain. Password yahan chhupa rahega.</p>';
    state.preview.forEach(function (e, i) {
      html += '<div class="nv-item"><label class="nv-check"><input type="checkbox" id="nvPrev' + i + '" checked> Save karein</label>' +
        '<label>Site</label><input id="nvPrevSite' + i + '" value="' + esc(e.site) + '">' +
        '<div class="nv-muted">' + esc(e.deviceType || 'Device') + (e.deviceName ? ' • ' + esc(e.deviceName) : '') +
        (e.ip ? ' • IP ' + esc(e.ip) : '') + (e.username ? ' • User ' + esc(e.username) : '') +
        (e.password ? ' • Password ••••••' : ' • Password nahi mila') +
        (e.location ? ' • ' + esc(e.location) : '') + '</div></div>';
    });
    html += '<button class="nv-btn" onclick="NetvoraVaultUI.savePreview()">Selected Entries Save Karein</button>' +
      '<button class="nv-btn nv-secondary" onclick="NetvoraVaultUI.clearPreview()">Preview Cancel</button>';
    box.innerHTML = html;
  }
  async function savePreview() {
    var existing = {};
    state.entries.forEach(function (e) { existing[entryKey(e)] = 1; });
    var added = 0, skipped = 0;
    state.preview.forEach(function (e, i) {
      var check = el('nvPrev' + i);
      if (!check || !check.checked) return;
      e.site = (el('nvPrevSite' + i).value || e.site).trim() || 'Unknown Site';
      if (existing[entryKey(e)]) { skipped++; return; }
      existing[entryKey(e)] = 1;
      e.updatedAt = new Date().toISOString();
      state.entries.push(e);
      added++;
    });
    try {
      await persist();
      state.preview = [];
      el('nvPaste').value = '';
      renderVault();
      status(added + ' entries save ho gayi' + (skipped ? ', ' + skipped + ' duplicate skip ho gayi' : '') + '.', true);
    } catch (e) { status(e.message, false); }
  }

  function entryMatches(e, q) {
    if (!q) return true;
    return [e.site, e.location, e.deviceType, e.deviceName, e.ip, e.username, e.notes]
      .join(' ').toLowerCase().indexOf(q) >= 0;
  }
  function entryHtml(e, i, sharedView) {
    var key = (sharedView ? 's' : 'v') + i;
    var shown = !!state.shown[key];
    var html = '<div class="nv-item"><div class="nv-top"><div><b>' + esc(e.site) + '</b>' +
      (e.deviceType ? '<span class="nv-badge">' + esc(e.deviceType) + '</span>' : '') +
      '<div class="nv-muted">' + esc(e.deviceName || '') + (e.location ? ' • ' + esc(e.location) : '') + '</div></div>';
    if (!sharedView) {
      html += '<label class="nv-check"><input type="checkbox" class="nv-share-check" value="' + i + '" data-site="' + esc(e.site) + '"> Share</label>';
    }
    html += '</div>';
    if (e.ip) html += '<div class="nv-row"><span>IP</span><b>' + esc(e.ip) + '</b></div>';
    if (e.username) html += '<div class="nv-row"><span>Username</span><b>' + esc(e.username) + '</b></div>';
    if (e.password) html += '<div class="nv-row"><span>Password</span><b>' + esc(shown ? e.password : '••••••••') + '</b></div>';
    if (e.notes) html += '<div class="nv-muted">' + esc(e.notes) + '</div>';
    html += '<div class="nv-actions">';
    if (e.ip) html += '<button class="nv-btn nv-small" onclick="NetvoraVaultUI.copyValue(\'' + key + '\',\'ip\')">Copy IP</button>';
    if (e.username) html += '<button class="nv-btn nv-small" onclick="NetvoraVaultUI.copyValue(\'' + key + '\',\'username\')">Copy User</button>';
    if (e.password) {
      html += '<button class="nv-btn nv-small" onclick="NetvoraVaultUI.toggleShow(\'' + key + '\')">' + (shown ? 'Hide' : 'Show') + ' Password</button>' +
        '<button class="nv-btn nv-small" onclick="NetvoraVaultUI.copyValue(\'' + key + '\',\'password\')">Copy Password</button>';
    }
    if (!sharedView) {
      html += '<button class="nv-btn nv-small nv-secondary" onclick="NetvoraVaultUI.editEntry(' + i + ')">Edit</button>' +
        '<button class="nv-btn nv-small nv-danger" onclick="NetvoraVaultUI.deleteEntry(' + i + ')">Delete</button>';
    }
    return html + '</div></div>';
  }
  function renderEntries() {
    var box = el('nvEntries');
    if (!box) return;
    var q = (el('nvSearch') ? el('nvSearch').value : '').trim().toLowerCase();
    var sites = {};
    var html = '';
    state.entries.forEach(function (e, i) {
      if (!entryMatches(e, q)) return;
      if (!sites[e.site]) {
        sites[e.site] = 1;
        html += '<div class="nv-sitehead"><b>' + esc(e.site) + '</b>' +
          '<button class="nv-btn nv-small nv-secondary" onclick="NetvoraVaultUI.selectSite(this)" data-site="' + esc(e.site) + '">Is Site Ki Saari Share Select</button></div>';
      }
      html += entryHtml(e, i, false);
    });
    box.innerHTML = html || '<div class="nv-item nv-muted">Koi entry nahi mili. Upar se WhatsApp chat import karein ya manual add karein.</div>';
    var count = el('nvCount');
    if (count) count.textContent = state.entries.length + ' entries';
  }
  function renderShared() {
    var box = el('nvSharedEntries');
    if (!box) return;
    var q = (el('nvSharedSearch') ? el('nvSharedSearch').value : '').trim().toLowerCase();
    var html = '';
    state.shared.forEach(function (e, i) {
      if (entryMatches(e, q)) html += entryHtml(e, i, true);
    });
    box.innerHTML = state.shared.length
      ? (html || '<div class="nv-item nv-muted">Search se koi entry nahi mili.</div>')
      : '';
    var wrap = el('nvSharedWrap');
    if (wrap) wrap.style.display = state.shared.length ? 'block' : 'none';
  }
  function copyText(text, label) {
    function done() { status(label + ' copy ho gaya.', true); }
    if (window.Android && Android.copyText) { Android.copyText(text); done(); return; }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done, function () { fallbackCopy(text, done); });
    } else fallbackCopy(text, done);
  }
  function fallbackCopy(text, done) {
    var ta = document.createElement('textarea');
    ta.value = text;
    ta.style.position = 'fixed'; ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.select();
    try { document.execCommand('copy'); done(); }
    catch (e) { status('Copy nahi hua. Show kar ke khud likh lein.', false); }
    document.body.removeChild(ta);
  }

  function fillManual(e) {
    el('nvMSite').value = e ? e.site : '';
    el('nvMLocation').value = e ? e.location : '';
    el('nvMType').value = e ? e.deviceType : '';
    el('nvMDevice').value = e ? e.deviceName : '';
    el('nvMIp').value = e ? e.ip : '';
    el('nvMUser').value = e ? e.username : '';
    el('nvMPass').value = e ? e.password : '';
    el('nvMNotes').value = e ? e.notes : '';
    el('nvManualTitle').textContent = e ? 'Entry Edit Karein' : 'Manual Entry Add Karein';
  }
  async function saveManual() {
    var e = normalizeEntry({
      id: state.editingId || uid(),
      site: el('nvMSite').value.trim(), location: el('nvMLocation').value.trim(),
      deviceType: el('nvMType').value.trim(), deviceName: el('nvMDevice').value.trim(),
      ip: el('nvMIp').value.trim(), username: el('nvMUser').value.trim(),
      password: el('nvMPass').value, notes: el('nvMNotes').value.trim(),
      updatedAt: new Date().toISOString()
    });
    if (!e.site) { status('Site ka naam likhein.', false); return; }
    if (e.ip && !validIp(e.ip)) { status('IP address sahi nahi hai.', false); return; }
    if (state.editingId) {
      state.entries = state.entries.map(function (x) { return x.id === state.editingId ? e : x; });
    } else {
      var dup = state.entries.some(function (x) { return entryKey(x) === entryKey(e); });
      if (dup) { status('Ye entry pehle se vault mein hai (duplicate).', false); return; }
      state.entries.push(e);
    }
    state.editingId = null;
    try {
      await persist();
      fillManual(null);
      renderEntries();
      status('Entry save ho gayi.', true);
    } catch (err) { status(err.message, false); }
  }
  async function deleteEntry(i) {
    var e = state.entries[i];
    if (!e) return;
    if (!confirm(e.site + (e.ip ? ' (' + e.ip + ')' : '') + ' ki entry delete kar dun?')) return;
    state.entries.splice(i, 1);
    try {
      await persist();
      renderEntries();
      status('Entry delete ho gayi.', true);
    } catch (err) { status(err.message, false); }
  }
  function selectedIndexes() {
    var out = [];
    var checks = document.querySelectorAll('.nv-share-check');
    for (var i = 0; i < checks.length; i++) if (checks[i].checked) out.push(Number(checks[i].value));
    return out;
  }
  async function applyCommon() {
    var idx = selectedIndexes();
    var user = el('nvCommonUser').value.trim();
    var pass = el('nvCommonPass').value;
    if (!idx.length) { status('Pehle entries ke Share checkbox select karein, phir common username/password apply karein.', false); return; }
    if (!user && !pass) { status('Common username ya password likhein.', false); return; }
    if (!confirm(idx.length + ' selected entries par common ' + (user ? 'username ' : '') + (pass ? 'password' : '') + ' laga dun?')) return;
    idx.forEach(function (i) {
      if (user) state.entries[i].username = user;
      if (pass) state.entries[i].password = pass;
      state.entries[i].updatedAt = new Date().toISOString();
    });
    el('nvCommonPass').value = '';
    try {
      await persist();
      renderEntries();
      status(idx.length + ' entries update ho gayi.', true);
    } catch (e) { status(e.message, false); }
  }
  function downloadText(filename, text) {
    if (window.Android && Android.saveTextFile) {
      Android.saveTextFile(filename, text);
      status('Share file save karne ke liye jagah select karein. Phir woh file colleague ko bhej dein, PIN alag se batayein.', true);
      return;
    }
    var a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([text], { type: 'application/json' }));
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 500);
    status('Encrypted share file download ho gayi. File colleague ko bhej dein, PIN alag se batayein.', true);
  }
  async function exportShare() {
    var idx = selectedIndexes();
    if (!idx.length) { status('Share karne ke liye pehle ek site/entries select karein.', false); return; }
    var pin = el('nvSharePin').value, pin2 = el('nvSharePin2').value;
    if (!pin || pin.length < 4) { status('Share PIN kam se kam 4 characters ka rakhein.', false); return; }
    if (pin !== pin2) { status('Dono share PIN match nahi kar rahe.', false); return; }
    var entries = idx.map(function (i) { return state.entries[i]; });
    try {
      var env = await encryptJson(pin, { entries: entries }, 'netvora-share');
      el('nvSharePin').value = ''; el('nvSharePin2').value = '';
      var sitePart = entries.length && entries.every(function (e) { return e.site === entries[0].site; })
        ? entries[0].site.replace(/[^A-Za-z0-9]+/g, '-').replace(/^-|-$/g, '') : 'selected-sites';
      downloadText('Netvora-' + (sitePart || 'sites') + '.netvora', JSON.stringify(env, null, 2));
    } catch (e) { status(e.message, false); }
  }
  async function openShareFile(input) {
    if (!input.files || !input.files[0]) return;
    state.pendingShareFile = input.files[0];
    status('Share file select ho gayi. Ab us ka PIN likh kar Open dabayein.', true);
    input.value = '';
  }
  async function openShare() {
    if (!state.pendingShareFile) { status('Pehle .netvora share file select karein.', false); return; }
    var pin = el('nvOpenSharePin').value;
    try {
      var text = await readFile(state.pendingShareFile);
      var env = JSON.parse(text);
      if (env.format !== 'netvora-share') throw new Error('Ye Netvora share file nahi hai.');
      var data = await decryptJson(pin, env);
      state.shared = (data.entries || []).map(normalizeEntry);
      el('nvOpenSharePin').value = '';
      renderShared();
      status('Share file khul gayi. ' + state.shared.length + ' entries hain. Site/IP search kar sakte hain.', true);
    } catch (e) { status(e.message, false); }
  }
  async function importShared() {
    if (!state.pin) { status('Apne vault mein save karne ke liye pehle vault PIN se unlock karein.', false); return; }
    var existing = {};
    state.entries.forEach(function (e) { existing[entryKey(e)] = 1; });
    var added = 0;
    state.shared.forEach(function (e) {
      if (!existing[entryKey(e)]) {
        existing[entryKey(e)] = 1;
        state.entries.push(normalizeEntry(Object.assign({}, e, { id: uid() })));
        added++;
      }
    });
    try {
      await persist();
      renderEntries();
      status(added + ' shared entries aap ke vault mein save ho gayi.', true);
    } catch (e) { status(e.message, false); }
  }

  function vaultHtml() {
    return '<div class="nv-card"><p class="nv-muted">Site usernames/passwords sirf is device par <b>encrypted</b> save hote hain. ' +
      'WhatsApp chat file ya copy-paste data yahin app ke andar parha jata hai — kahin upload nahi hota. ' +
      'Baaki chats ignore ho jati hain. Plain password file kabhi export nahi hoti.</p><p id="nvStatus"></p></div>' +

      '<div id="nvLocked">' +
      '<div class="nv-card" id="nvSetPinCard"><h2>Pehli dafa: Vault PIN Set Karein</h2>' +
      '<label>Naya PIN (6 digit behtar hai)</label><input id="nvNewPin" type="password" autocomplete="new-password">' +
      '<label>PIN dobara likhein</label><input id="nvNewPin2" type="password" autocomplete="new-password">' +
      '<button class="nv-btn" onclick="NetvoraVaultUI.setPin()">PIN Set Kar Ke Vault Banayein</button>' +
      '<p class="nv-muted">PIN bhool gaye to vault ka data wapas nahi milega.</p></div>' +
      '<div class="nv-card" id="nvUnlockCard"><h2>Vault Unlock Karein</h2>' +
      '<label>PIN</label><input id="nvPin" type="password" autocomplete="current-password">' +
      '<button class="nv-btn" onclick="NetvoraVaultUI.unlock()">Unlock</button>' +
      '<button class="nv-btn nv-danger" onclick="NetvoraVaultUI.deleteVault()">PIN Bhool Gaye? Vault Delete Karein</button></div></div>' +

      '<div id="nvUnlocked" style="display:none">' +
      '<div class="nv-card"><div class="nv-top"><h2>Site Vault</h2><span id="nvCount" class="nv-badge"></span></div>' +
      '<button class="nv-btn nv-secondary" onclick="NetvoraVaultUI.lock()">Lock Vault</button>' +
      '<label>Search site / location / IP / device</label><input id="nvSearch" placeholder="Maslan: site name ya 192.168.1.64" oninput="NetvoraVaultUI.renderEntries()">' +
      '<div id="nvEntries"></div></div>' +

      '<div class="nv-card"><h2>WhatsApp Chat / CSV Import</h2>' +
      '<p class="nv-muted">WhatsApp mein us chat ko <b>Export chat → Without media</b> kar ke .txt file yahan select karein, ' +
      'ya messages copy kar ke neeche paste kar dein. CSV template file bhi chalegi.</p>' +
      '<label>WhatsApp ZIP / chat .txt / CSV file</label><input id="nvImportFile" type="file" accept=".zip,.txt,.csv,application/zip,application/x-zip-compressed,text/plain,text/csv" onchange="NetvoraVaultUI.importFile(this)">' +
      '<label>Ya data paste karein</label><textarea id="nvPaste" placeholder="WhatsApp messages yahan paste karein"></textarea>' +
      '<button class="nv-btn" onclick="NetvoraVaultUI.importPaste()">Paste Data Se Entries Nikalein</button>' +
      '<div id="nvPreview"></div></div>' +

      '<div class="nv-card"><h2>Common Username / Password</h2>' +
      '<p class="nv-muted">Upar entries select kar ke ek hi username/password sab par laga sakte hain.</p>' +
      '<label>Common username</label><input id="nvCommonUser" placeholder="admin">' +
      '<label>Common password</label><input id="nvCommonPass" type="password">' +
      '<button class="nv-btn nv-secondary" onclick="NetvoraVaultUI.applyCommon()">Selected Entries Par Apply Karein</button></div>' +

      '<div class="nv-card"><h2>Colleague Ko Share File Bhejein</h2>' +
      '<p class="nv-muted">Upar ek site/entries select karein, share PIN set karein. Encrypted <b>.netvora</b> file banegi. ' +
      'File colleague ko bhej dein aur PIN alag se batayein — ek hi message mein nahi.</p>' +
      '<label>Share PIN</label><input id="nvSharePin" type="password" autocomplete="new-password">' +
      '<label>Share PIN dobara</label><input id="nvSharePin2" type="password" autocomplete="new-password">' +
      '<button class="nv-btn" onclick="NetvoraVaultUI.exportShare()">Encrypted Share File Banayein</button></div>' +

      '<div class="nv-card"><h2 id="nvManualTitle">Manual Entry Add Karein</h2>' +
      '<label>Site name</label><input id="nvMSite"><label>Location</label><input id="nvMLocation">' +
      '<label>Device type</label><input id="nvMType" placeholder="NVR / Camera / Router">' +
      '<label>Device name</label><input id="nvMDevice"><label>IP address</label><input id="nvMIp" inputmode="decimal">' +
      '<label>Username</label><input id="nvMUser"><label>Password</label><input id="nvMPass" type="password">' +
      '<label>Notes</label><textarea id="nvMNotes"></textarea>' +
      '<button class="nv-btn" onclick="NetvoraVaultUI.saveManual()">Entry Save Karein</button>' +
      '<button class="nv-btn nv-secondary" onclick="NetvoraVaultUI.cancelEdit()">Cancel Edit</button></div>' +

      '<div class="nv-card"><h2>Vault PIN Change Karein</h2>' +
      '<label>Naya PIN</label><input id="nvChangePin" type="password" autocomplete="new-password">' +
      '<label>Naya PIN dobara</label><input id="nvChangePin2" type="password" autocomplete="new-password">' +
      '<button class="nv-btn nv-secondary" onclick="NetvoraVaultUI.changePin()">PIN Change Karein</button></div>' +
      '</div>' +

      '<div class="nv-card"><h2>Share File Kholain</h2>' +
      '<p class="nv-muted">Colleague ki bheji hui .netvora file yahan khol sakte hain. Is ke liye apna vault unlock karna zaroori nahi.</p>' +
      '<label>.netvora share file</label><input id="nvShareFile" type="file" accept=".netvora,.zip,.txt,.csv,application/json,application/zip,text/plain" onchange="NetvoraVaultUI.openShareFile(this)">' +
      '<label>Share PIN</label><input id="nvOpenSharePin" type="password">' +
      '<button class="nv-btn" onclick="NetvoraVaultUI.openShare()">Share File Open Karein</button>' +
      '<div id="nvSharedWrap" style="display:none"><label>Shared entries search</label>' +
      '<input id="nvSharedSearch" placeholder="Site / IP search" oninput="NetvoraVaultUI.renderShared()">' +
      '<div id="nvSharedEntries"></div>' +
      '<button class="nv-btn nv-secondary" onclick="NetvoraVaultUI.importShared()">Ye Entries Mere Vault Mein Save Karein</button></div></div>';
  }
  function renderVault() {
    var locked = el('nvLocked'), unlocked = el('nvUnlocked');
    if (!locked || !unlocked) return;
    var hasVault = !!storedEnvelope();
    el('nvSetPinCard').style.display = hasVault ? 'none' : 'block';
    el('nvUnlockCard').style.display = hasVault ? 'block' : 'none';
    locked.style.display = state.pin ? 'none' : 'block';
    unlocked.style.display = state.pin ? 'block' : 'none';
    if (state.pin) { renderEntries(); renderPreview(); }
    renderShared();
  }
  function injectStyle() {
    if (el('nvStyle')) return;
    var style = document.createElement('style');
    style.id = 'nvStyle';
    style.textContent =
      '.nv-card{border:1px solid rgba(120,150,180,.45);border-radius:16px;padding:16px;margin:14px 0}' +
      '.nv-muted{opacity:.78;line-height:1.45}.nv-item{border:1px solid rgba(120,150,180,.4);border-radius:14px;padding:13px;margin:10px 0}' +
      '.nv-top{display:flex;justify-content:space-between;gap:10px;align-items:flex-start;flex-wrap:wrap}' +
      '.nv-row{display:flex;justify-content:space-between;gap:12px;padding:4px 0}.nv-actions{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}' +
      '.nv-btn{border:0;border-radius:12px;background:#0891b2;color:#fff;padding:13px 16px;font-size:15px;font-weight:700;margin-top:12px;cursor:pointer}' +
      '.nv-btn.nv-secondary{background:#33506e}.nv-btn.nv-danger{background:#991b1b}.nv-btn.nv-small{padding:9px 12px;margin:0;font-size:14px}' +
      '.nv-badge{display:inline-block;background:#164e63;color:#cffafe;border-radius:999px;padding:2px 9px;font-size:12px;font-weight:700;margin-left:7px}' +
      '.nv-check{display:inline-flex;gap:7px;align-items:center;font-weight:700}.nv-check input{width:auto}' +
      '.nv-sitehead{display:flex;justify-content:space-between;gap:10px;align-items:center;margin:16px 0 4px;flex-wrap:wrap}';
    document.head.appendChild(style);
  }
  function init() {
    if (el('page-vault') || el('vaultTab')) { renderVault(); return; }
    injectStyle();
    var sidebar = el('sidebar');
    if (sidebar) {
      var nav = document.createElement('button');
      nav.className = 'nav';
      nav.setAttribute('data-page', 'vault');
      nav.innerHTML = '&#128272; Site Vault';
      nav.onclick = function () { if (window.go) window.go('vault'); };
      sidebar.appendChild(nav);
      if (window.titles) {
        window.titles.vault = 'Site Vault';
        if (!window.titles.reset) window.titles.reset = 'Device Reset';
        if (!window.titles.nvrpass) window.titles.nvrpass = 'NVR Camera Passwords';
      }
      var grid = document.querySelector('.grid');
      if (grid) {
        var tile = document.createElement('button');
        tile.className = 'tile';
        tile.innerHTML = 'Site Vault<small>Encrypted site passwords, WhatsApp import and share file</small>';
        tile.onclick = function () { if (window.go) window.go('vault'); };
        grid.appendChild(tile);
      }
      var section = document.createElement('section');
      section.id = 'page-vault';
      section.className = 'page';
      section.innerHTML = '<h1>Site Vault</h1>' + vaultHtml();
      document.querySelector('main').appendChild(section);
    } else {
      var navBar = document.querySelector('nav');
      if (!navBar) return;
      var btn = document.createElement('button');
      btn.textContent = 'Site Vault';
      btn.onclick = function () { if (window.tab) window.tab('vaultTab', btn); };
      navBar.appendChild(btn);
      var tabSection = document.createElement('section');
      tabSection.id = 'vaultTab';
      tabSection.className = 'tab';
      tabSection.style.display = 'none';
      tabSection.innerHTML = '<h2>Site Vault</h2>' + vaultHtml();
      var firstTab = document.querySelector('section.tab');
      if (firstTab && firstTab.parentNode) firstTab.parentNode.appendChild(tabSection);
      else document.body.appendChild(tabSection);
    }
    renderVault();
  }

  window.NetvoraVaultUI = {
    setPin: setPin, unlock: unlock, lock: function () { lockVault('Vault lock ho gaya.'); },
    deleteVault: deleteVault, changePin: changePin,
    importFile: importFile, importPaste: importPaste, savePreview: savePreview,
    clearPreview: function () { state.preview = []; renderPreview(); },
    renderEntries: renderEntries, renderShared: renderShared,
    toggleShow: function (key) { state.shown[key] = !state.shown[key]; renderEntries(); renderShared(); touchLockTimer(); },
    copyValue: function (key, field) {
      var sharedView = key.charAt(0) === 's';
      var entry = (sharedView ? state.shared : state.entries)[Number(key.slice(1))];
      if (entry && entry[field]) copyText(entry[field], field === 'ip' ? 'IP' : field === 'username' ? 'Username' : 'Password');
      touchLockTimer();
    },
    editEntry: function (i) {
      var e = state.entries[i];
      if (!e) return;
      state.editingId = e.id;
      fillManual(e);
      el('nvMSite').scrollIntoView({ behavior: 'smooth', block: 'center' });
    },
    cancelEdit: function () { state.editingId = null; fillManual(null); },
    saveManual: saveManual, deleteEntry: deleteEntry, applyCommon: applyCommon,
    exportShare: exportShare, openShareFile: openShareFile, openShare: openShare,
    importShared: importShared,
    selectSite: function (btn) {
      var site = btn.getAttribute('data-site');
      var checks = document.querySelectorAll('.nv-share-check');
      for (var i = 0; i < checks.length; i++) {
        if (checks[i].getAttribute('data-site') === site) checks[i].checked = true;
      }
      status(site + ' ki entries share ke liye select ho gayi.', true);
    }
  };

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
