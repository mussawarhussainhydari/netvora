/* AinV Solution Site Vault v1.5.12.7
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
    throw new Error('Secure crypto is not available here. On the laptop open http://127.0.0.1:8765 (not the LAN IP), or use the AinV Solution Android app.');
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
    if (!pin || String(pin).length < 4) throw new Error('Use a PIN of at least 4 characters.');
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
      throw new Error('This does not look like an AinV Solution vault/share file.');
    }
    var key = await deriveKey(pin, b64decode(envelope.salt), envelope.iterations || ITERATIONS);
    var plain;
    try {
      plain = await subtle().decrypt({ name: 'AES-GCM', iv: b64decode(envelope.iv) }, key, b64decode(envelope.data));
    } catch (e) {
      throw new Error('The PIN is wrong or the file is damaged.');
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
    if (/(^|[^a-z])nvr([^a-z]|$)/.test(typeof x!=='undefined'?x:t)) return 'NVR';
    if (/\bdvr\b/.test(t)) return 'DVR';
    if (/router|gateway|ont|modem|wi-?fi|ssid/.test(t)) return 'Router/Wi-Fi';
    if (/switch/.test(t)) return 'Switch';
    if (/\bzk\b|zkteco|attendance|access control/.test(t)) return 'ZK Device';
    if (/\bvms\b/.test(t)) return "VMS";
  if (/\bacs\b|access control/.test(t)) return "ACS";
  if (/\banpr\b/.test(t)) return "ANPR";
  if (/ezstation/.test(t)) return "EzStation";
  if (/ivms/.test(t)) return "iVMS";
  if (/\bpc\b|computer/.test(t)) return "PC";
  if (/server/.test(t)) return "Server";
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
    var DEVICE_WORDS = "NVR|DVR|XVR|HVR|VMS|ACS|ANPR|EZSTATION|IVMS|CAMERA|CAM|CCTV|PC|SERVER|ROUTER|SWITCH|FIREWALL|BIOMETRIC|ATTENDANCE|ACCESS\\s+CONTROL|INTERCOM|ALARM|RECORDER|WIFI|UPS|PRINTER|GATE";
  var IP_SRC = "\\d{1,3}(?:\\.\\d{1,3}){3}";
  function canonicalDevice(raw) {
    var d = cleanValue(raw).toUpperCase().replace(/\s+/g, " ");
    if (d === "ROUTER/WI-FI" || d === "ROUTER/WIFI") return "Router/Wi-Fi";
    if (d === "ROUTER") return "Router/Wi-Fi";
    if (d === "SWITCH") return "Switch / Network";
    if (d === "GATE") return "Gate / Barrier";
    if (d.indexOf("/") >= 0) return d.split("/").map(function (part) { return canonicalDevice(part); }).join("/");
    if (d === "CAMERA" || d === "CAM") return "Camera";
    if (d === "WIFI" || d === "WI-FI") return "Wi-Fi";
    if (d === "EZSTATION") return "EzStation";
    if (d === "IVMS") return "iVMS";
    if (d === "ACCESS CONTROL") return "ACS";
    if (/^(NVR|DVR|XVR|HVR|VMS|ACS|ANPR|CCTV|UPS|PC)$/.test(d)) return d;
    return d.charAt(0) + d.slice(1).toLowerCase();
  }
  function splitPasswords(value) {
    var out = [];
    String(value == null ? "" : value).split(/[\u2022\u00b7|]/).forEach(function (part) {
      part.split(/\s*\/\s*/).forEach(function (piece) {
        piece.split(/\s*[,;]\s*/).forEach(function (token) {
          var p = cleanValue(token).replace(/^["\u0027\(\[]+/, "").replace(/["\u0027\)\].,;:]+$/, "");
          if (p && !/^(uname|username|pwd|password|ip|gateway|subnet)$/i.test(p) && out.indexOf(p) < 0) out.push(p);
        });
      });
    });
    return out;
  }
  function addPasswords(entry, values) {
    if (!entry.passwords) entry.passwords = entry.password ? splitPasswords(entry.password) : [];
    (values || []).forEach(function (p) { if (p && entry.passwords.indexOf(p) < 0) entry.passwords.push(p); });
    entry.password = entry.passwords.join(" / ");
  }
  function addNote(entry, note) {
    var n = cleanValue(note);
    if (!n || n === entry.site) return;
    var lines = entry.notes ? entry.notes.split("\n") : [];
    if (lines.indexOf(n) < 0) lines.push(n);
    entry.notes = lines.join("\n");
  }
  function setDevice(entry, deviceType, deviceName) {
    if (!deviceType && !deviceName) return;
    var type = deviceType ? canonicalDevice(deviceType) : "";
    var name = cleanValue(deviceName) || type;
    if (!entry.deviceType) { entry.deviceType = type || name; entry.deviceName = name; return; }
    var types = entry.deviceType.split(" / ");
    if (type && types.indexOf(type) < 0) entry.deviceType += " / " + type;
    if (name && entry.deviceName.split(" / ").indexOf(name) < 0) {
      entry.deviceName = entry.deviceName && entry.deviceName !== type ? entry.deviceName + " / " + name : name;
    }
  }
  function cleanSiteCandidate(raw) {
    var s = cleanValue(raw).replace(/^[\u2022\u00b7\-*#>|\s]+/, "").replace(/^\d{1,4}[.)]\s+/, "");
    s = s.replace(/^(site(?:\s+name)?|branch(?:\s+name)?)\s*[:\-\u2013\u2014]\s*/i, "");
    s = s.replace(/[\s:\-\u2013\u2014,;|]+$/, "").trim();
    if (!s || s.length < 2 || !/[A-Za-z]/.test(s)) return "";
    if (/^(uname|username|user|pwd|password|pass|ip|gateway|subnet|mask|dns|idf|mdf|note|notes|remark|device|location|address)\b/i.test(s)) return "";
    if (new RegExp("^" + IP_SRC + "$").test(s)) return "";
    return s;
  }
  function extractCandidateInfo(raw) {
    var text = cleanValue(raw), notes = [], location = "";
    text = text.replace(/\b(gateway|gw|subnet(?:\s*mask)?|mask|dns)\s*(?:[:=]|[-\u2013\u2014])?\s*(\d{1,3}(?:\.\d{1,3}){3}(?:\s*\/\s*\d{1,2})?|\/\d{1,2})/gi, function (m, label, value) {
      notes.push(cleanValue(label) + ": " + cleanValue(value).replace(/\s+/g, "")); return " ";
    });
    text = text.replace(/\b(idf|mdf)(?:\s+location)?\s*(?:[:=]|[-\u2013\u2014])?\s*((?:\d+(?:st|nd|rd|th)?\s+(?:floor|level)|ground\s+floor|basement|mezzanine|(?:room|block|building|wing|rack|cabinet|gate|entrance|floor|level)\s+\S+|[A-Za-z]+\s+(?:building|block|wing|floor))(?:\s*[,\/]\s*(?:\d+(?:st|nd|rd|th)?\s+(?:floor|level)|(?:room|block|building|wing|rack|cabinet)\s+\S+))?)?/gi, function (m, label, value) {
      location = cleanValue(label.toUpperCase() + " " + (value || "")); notes.push(location); return " ";
    });
    text = cleanValue(text).replace(/^[\u2022\u00b7\-*#>|\s]+/, "").replace(/[\s:\-\u2013\u2014,;|]+$/, "");
    var deviceType = "", deviceName = "";
    var tail = new RegExp("\\b(" + DEVICE_WORDS + ")(?:\\s*[-#]?\\s*(\\d{1,3}))?\\s*[:\\-\\u2013\\u2014]?\\s*$", "i").exec(text);
    if (tail) {
      deviceType = canonicalDevice(tail[1]);
      deviceName = deviceType + (tail[2] ? " " + tail[2] : "");
      text = cleanValue(text.slice(0, tail.index)).replace(/[\s:\-\u2013\u2014,;|]+$/, "");
    } else {
      var head = new RegExp("^(" + DEVICE_WORDS + ")(?:\\s*[-#]?\\s*(\\d{1,3}))?\\s*[:\\-\\u2013\\u2014]?\\s+(.+)$", "i").exec(text);
      if (head && /^(NVR|DVR|XVR|HVR|VMS|ACS|ANPR|EZSTATION|IVMS|CAMERA|CAM|PC|SERVER|ROUTER)$/i.test(head[1]) && head[3].split(/\s+/).length <= 6) {
        deviceType = canonicalDevice(head[1]);
        deviceName = deviceType + (head[2] ? " " + head[2] : "");
        text = cleanValue(head[3]);
      }
    }
    var site = cleanSiteCandidate(text);
    if (site && site.split(/\s+/).length > 8) {
      notes.push(site);
      site = cleanSiteCandidate(site.split(/\s+/).slice(-6).join(" ").replace(/^(and|the|at|in|on|for)\s+/i, ""));
    }
    return { site: site, deviceType: deviceType, deviceName: deviceName, notes: notes, location: location };
  }
  function analyzePrefix(prefix) {
    var raw = String(prefix || "").replace(/\u00a0/g, " ");
    var lines = raw.split(/\r?\n/).map(function (line) { return cleanValue(line); }).filter(function (line) { return line && !/^[\u2022\u00b7\-*#>|]+$/.test(line); });
    var earlierNotes = [], candidate = "";
    if (lines.length > 1) {
      candidate = lines[lines.length - 1];
      earlierNotes = lines.slice(0, -1);
      var probe = extractCandidateInfo(candidate);
      if (!probe.site && earlierNotes.length) {
        var prevInfo = extractCandidateInfo(earlierNotes[earlierNotes.length - 1]);
        if (prevInfo.site) {
          candidate = earlierNotes.pop();
          if (probe.deviceType) candidate += " " + probe.deviceName;
          probe.notes.forEach(function (n) { earlierNotes.push(n); });
        }
      }
    } else {
      candidate = lines.length ? lines[0] : "";
    }
    var info = extractCandidateInfo(candidate);
    info.earlierNotes = earlierNotes.map(function (line) { return cleanValue(line); }).filter(Boolean);
    return info;
  }
  function collectAnchors(text) {
    var anchors = [];
    function add(type, regex, map) {
      var m; regex.lastIndex = 0;
      while ((m = regex.exec(text)) !== null) {
        if (!m[0]) { regex.lastIndex++; continue; }
        var a = map(m);
        if (a) { a.type = type; a.start = m.index; a.end = a.endOverride || (m.index + m[0].length); anchors.push(a); }
      }
    }
    var pwdVal = "[^\\s,;|]+(?:\\s*[\u2022\u00b7|]\\s*(?!(?:uname|username|pwd|password|ip|gateway|subnet|idf|mdf)\\b)[^\\s,;|]+|\\s*\\/\\s*(?!(?:uname|username|pwd|password|ip|gateway|subnet|idf|mdf)\\b)[^\\s,;|]+)*";
    add("user", new RegExp("\\b(?:u\\s*name|user\\s*name|username|user\\s*id|login\\s*id|login|user)\\s*(?:[:=]|[-\u2013\u2014])\\s*([^\\s,;|]+)|\\b(?:uname|username|u\\s*name)\\s+([A-Za-z][A-Za-z0-9._@-]*)", "gi"), function (m) {
      var v = cleanValue(m[1] || m[2]).replace(/[.)\]]+$/, "");
      if (!v || /^(pwd|password|ip|gateway|subnet|idf|mdf)$/i.test(v)) return null;
      var parts = v.split("/");
      return { username: parts[0], passwords: splitPasswords(parts.slice(1).join("/")) };
    });
    add("devicePwd", new RegExp("\\b(" + DEVICE_WORDS + ")(?:\\s*[-#]?\\s*(\\d{1,3}))?\\s*(?:pwd|password|passwd|pass)(?:\\s*(?:[:=]|[-\u2013\u2014])\\s*|\\s+)(" + pwdVal + ")", "gi"), function (m) {
      var pw = splitPasswords(m[3]);
      if (!pw.length || /^(is|the|and)$/i.test(pw[0])) return null;
      var type = canonicalDevice(m[1]);
      return { deviceType: type, deviceName: type + (m[2] ? " " + m[2] : ""), passwords: pw };
    });
    add("deviceIpPass", new RegExp("\\b(" + DEVICE_WORDS + ")(?:\\s*[-#]?\\s*(\\d{1,3}))?\\s*(?:[-\u2013\u2014:]\\s*)?(?:ip\\s*(?:[:=]|[-\u2013\u2014])\\s*)?(" + IP_SRC + ")(?:\\s*[:\\/]\\s*\\d{1,5})?\\s*[-\u2013\u2014:]\\s*(" + pwdVal + ")", "gi"), function (m) {
      var type = canonicalDevice(m[1]);
      return { deviceType: type, deviceName: type + (m[2] ? " " + m[2] : ""), ip: m[3], passwords: splitPasswords(m[4]) };
    });
    add("deviceIp", new RegExp("\\b(" + DEVICE_WORDS + ")(?:\\s*[-#]?\\s*(\\d{1,3}))?(?:\\s*[-\u2013\u2014:]\\s*(?:ip\\s*(?:[:=]|[-\u2013\u2014])\\s*)?|\\s+ip\\s*(?:[:=]|[-\u2013\u2014])\\s*|\\s+)(" + IP_SRC + ")", "gi"), function (m) {
      var type = canonicalDevice(m[1]);
      return { deviceType: type, deviceName: type + (m[2] ? " " + m[2] : ""), ip: m[3] };
    });
    add("pwd", new RegExp("\\b(?:pwd|password|passwd|pass)\\s*(?:[:=]|[-\u2013\u2014])\\s*(" + pwdVal + ")|\\b(?:pwd|password)\\s+([^\\s,;|]+)", "gi"), function (m) {
      var pw = splitPasswords(m[1] || m[2]);
      if (!pw.length || /^(is|the|and)$/i.test(pw[0])) return null;
      return { passwords: pw };
    });
    add("ip", new RegExp("\\b(?:ip(?:\\s*address)?|host(?:\\s*address)?)\\s*(?:[:=]|[-\u2013\u2014])\\s*(" + IP_SRC + ")", "gi"), function (m) { return { ip: m[1] }; });
    add("note", new RegExp("\\b(gateway|gw|subnet\\s*mask|subnet|mask|dns(?:\\s*server)?)\\s*(?:[:=]|[-\u2013\u2014])?\\s*(" + IP_SRC + "(?:\\s*\\/\\s*\\d{1,2})?|\\/\\d{1,2})", "gi"), function (m) {
      return { label: cleanValue(m[1]), value: cleanValue(m[2]).replace(/\s+/g, "") };
    });
    add("note", /\b(port)\s*(?:[:=]|[-\u2013\u2014])\s*(\d{1,5})/gi, function (m) { return { label: "Port", value: m[2] }; });
    function noteValue(start) {
      var rest = text.slice(start);
      var line = rest.split("\n")[0];
      if (!/\b(uname|username|pwd|password)\b/i.test(line)) return { value: cleanValue(line).replace(/[,;]+$/, ""), end: start + line.length };
      var tokens = [], tm, tokenRe = /\S+/g;
      while ((tm = tokenRe.exec(line)) !== null) tokens.push({ text: tm[0], index: tm.index });
      var used = 0;
      for (var i = 0; i < tokens.length && used < 8; i++) {
        var tok = tokens[i].text.replace(/[,;]+$/, "");
        if (/^(uname|username|pwd|password|ip|gateway|subnet|idf|mdf)$/i.test(tok)) break;
        var next = i + 1 < tokens.length ? tokens[i + 1].text.replace(/[,;]+$/, "") : "";
        var locWord = /^(floor|level|room|block|building|wing|rack|cabinet|gate|entrance|basement|mezzanine|ground|street|road|avenue|near|opposite|beside|and|the|at|in|on|\d+(st|nd|rd|th)?|[A-Za-z]|\d+)$/i.test(tok);
        var nextLoc = /^(floor|level|room|block|building|wing|rack|cabinet|gate|entrance|street|road|avenue)$/i.test(next);
        if (used >= 2 && /^[A-Z]/.test(tok) && !locWord && !nextLoc) break;
        if (used >= 1 && !locWord && !nextLoc && !/^[a-z]/.test(tok) && !/^\d/.test(tok)) break;
        used++;
      }
      if (!used) used = Math.min(1, tokens.length);
      var endTok = tokens[used - 1];
      return { value: cleanValue(line.slice(0, endTok.index + endTok.text.length)).replace(/[,;]+$/, ""), end: start + endTok.index + endTok.text.length };
    }
    add("note", /\b(idf|mdf|location|note|notes|remark|remarks|address)\s*(?:[:=]|[-\u2013\u2014])\s*/gi, function (m) {
      var nv = noteValue(m.index + m[0].length);
      if (!nv.value) return null;
      return { label: cleanValue(m[1]), value: nv.value, endOverride: nv.end };
    });
    add("siteLabel", /\b(site(?:\s*name)?|branch(?:\s*name)?)\s*(?:[:=]|[-\u2013\u2014])\s*/gi, function () { return {}; });
    add("deviceLabel", new RegExp("\\b(device(?:\\s*type|\\s*name)?|type)\\s*(?:[:=]|[-\u2013\u2014])\\s*((?:" + DEVICE_WORDS + ")(?:\\s*[-#]?\\s*\\d{1,3})?(?:\\s*\\/\\s*[A-Za-z][A-Za-z0-9-]*)?|[A-Za-z][A-Za-z0-9-]*(?:\\s+[A-Za-z][A-Za-z0-9-]*){0,2})", "gi"), function (m) {
      var info = extractCandidateInfo(m[2]);
      if (m[2].indexOf("/") >= 0) return { deviceType: canonicalDevice(m[2]), deviceName: cleanValue(m[2]) }; return { deviceType: info.deviceType || cleanValue(m[2]), deviceName: info.deviceName || cleanValue(m[2]) };
    });
    add("bareIp", new RegExp("\\b(" + IP_SRC + ")\\b", "g"), function (m) {
      var ok = m[1].split(".").every(function (o) { return Number(o) <= 255; });
      return ok ? { ip: m[1] } : null;
    });
    var priority = { deviceIpPass: 1, devicePwd: 2, user: 3, note: 4, ip: 5, deviceIp: 6, pwd: 7, deviceLabel: 8, siteLabel: 9, bareIp: 10 };
    anchors.sort(function (a, b) { return a.start - b.start || priority[a.type] - priority[b.type] || (b.end - b.start) - (a.end - a.start); });
    var kept = [], lastEnd = -1;
    anchors.forEach(function (a) { if (a.start >= lastEnd) { kept.push(a); lastEnd = a.end; } });
    return kept;
  }
  function parseConcatenated(text, context) {
    var anchors = collectAnchors(text);
    var strong = anchors.filter(function (a) { return a.type === "user" || a.type === "devicePwd" || a.type === "deviceIpPass"; });
    if (!strong.length) return null;
    var entries = [], current = null, lastEnd = 0;
    var pendingSite = "", pendingDevice = null, pendingNotes = [], pendingLocation = "";
    function newEntry(site, info) {
      var entry = { site: site || pendingSite || (current ? current.site : (context && context.site ? context.site : "")), location: pendingLocation || (context && context.location ? context.location : ""), deviceType: "", deviceName: "", ip: "", username: "", password: "", passwords: [], notes: "" };
      entries.push(entry); current = entry;
      if (pendingDevice) setDevice(entry, pendingDevice.deviceType, pendingDevice.deviceName);
      if (info) { setDevice(entry, info.deviceType, info.deviceName); (info.notes || []).forEach(function (n) { addNote(entry, n); }); if (info.location && !entry.location) entry.location = info.location; }
      pendingNotes.forEach(function (n) { addNote(entry, n); });
      pendingSite = ""; pendingDevice = null; pendingNotes = []; pendingLocation = "";
      return entry;
    }
    function attachEarlier(info, entry) {
      (info.earlierNotes || []).forEach(function (line) {
        var lineInfo = extractCandidateInfo(line);
        if (lineInfo.notes.length && !lineInfo.site) lineInfo.notes.forEach(function (n) { addNote(entry, n); });
        else addNote(entry, line);
        if (lineInfo.location && !entry.location) entry.location = lineInfo.location;
      });
    }
    anchors.forEach(function (anchor) {
      var prefix = text.slice(lastEnd, anchor.start);
      var slash = /^\s*\/\s*(\S+)\s*/.exec(prefix);
      if (slash && current && !current.password && anchor.type !== "user") {
        addPasswords(current, splitPasswords(slash[1]));
        prefix = prefix.slice(slash[0].length);
      }
      var info = analyzePrefix(prefix);
      var siteCandidate = info.site || "";
      if (anchor.type === "siteLabel") {
        if (current) attachEarlier(info, current);
        if (siteCandidate) pendingNotes.push(siteCandidate);
      } else if (anchor.type === "note") {
        var noteText = anchor.label + ": " + anchor.value;
        var isLocation = /^(idf|mdf|location)$/i.test(anchor.label);
        if (siteCandidate && (!current || siteCandidate.toLowerCase() !== current.site.toLowerCase())) {
          pendingSite = siteCandidate;
          if (info.deviceType) pendingDevice = info;
          pendingNotes.push(noteText);
          if (isLocation) pendingLocation = anchor.label.toUpperCase() === "LOCATION" ? anchor.value : anchor.label.toUpperCase() + " " + anchor.value;
          if (current) attachEarlier(info, current);
        } else if (current) {
          attachEarlier(info, current);
          addNote(current, noteText);
          if (isLocation && !current.location) current.location = /^(idf|mdf)$/i.test(anchor.label) ? anchor.label.toUpperCase() + " " + anchor.value : anchor.value;
        } else {
          pendingNotes.push(noteText);
          if (isLocation) pendingLocation = /^(idf|mdf)$/i.test(anchor.label) ? anchor.label.toUpperCase() + " " + anchor.value : anchor.value;
        }
      } else if (anchor.type === "deviceLabel") {
        if (siteCandidate) pendingSite = siteCandidate;
        if (current && !current.username && !current.password && !siteCandidate) setDevice(current, anchor.deviceType, anchor.deviceName);
        else pendingDevice = anchor;
        if (current) attachEarlier(info, current);
      } else if (anchor.type === "user") {
        var entry;
        if (current && !current.username && !siteCandidate && !pendingSite) {
          entry = current;
          attachEarlier(info, entry);
          setDevice(entry, info.deviceType, info.deviceName);
          (info.notes || []).forEach(function (n) { addNote(entry, n); });
          if (info.location && !entry.location) entry.location = info.location;
        } else {
          var previous = current;
          entry = newEntry(siteCandidate, info);
          if (previous && info.earlierNotes.length) attachEarlier(info, previous);
          else attachEarlier(info, entry);
        }
        entry.username = anchor.username;
        if (anchor.passwords && anchor.passwords.length) addPasswords(entry, anchor.passwords);
      } else if (anchor.type === "devicePwd" || anchor.type === "pwd") {
        var target;
        if (siteCandidate || !current || pendingSite) {
          var prev2 = current;
          target = newEntry(siteCandidate, info);
          if (prev2 && info.earlierNotes.length) attachEarlier(info, prev2); else attachEarlier(info, target);
        } else {
          target = current;
          attachEarlier(info, target);
          setDevice(target, info.deviceType, info.deviceName);
          (info.notes || []).forEach(function (n) { addNote(target, n); });
          if (info.location && !target.location) target.location = info.location;
        }
        if (anchor.type === "devicePwd") {
          var hadPassword = !!target.password;
          setDevice(target, anchor.deviceType, anchor.deviceName);
          addPasswords(target, anchor.passwords);
          if (hadPassword) addNote(target, anchor.deviceName + " password: " + anchor.passwords.join(" / "));
        } else {
          addPasswords(target, anchor.passwords);
        }
      } else if (anchor.type === "deviceIpPass" || anchor.type === "deviceIp") {
        var target2;
        var attach = current && !siteCandidate && !pendingSite && !current.ip && (anchor.type === "deviceIp" || !current.password);
        if (attach) {
          target2 = current;
          attachEarlier(info, target2);
          (info.notes || []).forEach(function (n) { addNote(target2, n); });
        } else {
          var prev3 = current;
          target2 = newEntry(siteCandidate, info);
          if (prev3 && info.earlierNotes.length) attachEarlier(info, prev3); else attachEarlier(info, target2);
        }
        setDevice(target2, anchor.deviceType, anchor.deviceName);
        if (anchor.ip) target2.ip = anchor.ip;
        if (anchor.passwords) addPasswords(target2, anchor.passwords);
      } else if (anchor.type === "ip" || anchor.type === "bareIp") {
        if (siteCandidate && (!current || current.ip || siteCandidate.toLowerCase() !== current.site.toLowerCase())) {
          var prev4 = current;
          var ipEntry = newEntry(siteCandidate, info);
          if (prev4 && info.earlierNotes.length) attachEarlier(info, prev4); else attachEarlier(info, ipEntry);
          ipEntry.ip = anchor.ip;
        } else if (!current) {
          var firstIp = newEntry(siteCandidate, info);
          attachEarlier(info, firstIp);
          firstIp.ip = anchor.ip;
        } else {
          attachEarlier(info, current);
          setDevice(current, info.deviceType, info.deviceName);
          (info.notes || []).forEach(function (n) { addNote(current, n); });
          if (!current.ip) current.ip = anchor.ip;
          else if (current.ip !== anchor.ip) addNote(current, "Additional IP: " + anchor.ip);
        }
      }
      lastEnd = anchor.end;
    });
    var trailing = text.slice(lastEnd);
    var trailSlash = /^\s*\/\s*(\S+)\s*/.exec(trailing);
    if (trailSlash && current && !current.password) { addPasswords(current, splitPasswords(trailSlash[1])); trailing = trailing.slice(trailSlash[0].length); }
    if (current && cleanValue(trailing)) {
      var trailInfo = analyzePrefix(trailing);
      attachEarlier(trailInfo, current);
      (trailInfo.notes || []).forEach(function (n) { addNote(current, n); });
      if (trailInfo.location && !current.location) current.location = trailInfo.location;
      if (trailInfo.site && trailInfo.site.toLowerCase() !== current.site.toLowerCase()) addNote(current, trailInfo.site);
      if (trailInfo.deviceType) setDevice(current, trailInfo.deviceType, trailInfo.deviceName);
    }
    var result = entries.filter(function (e) { return e.username || e.password || e.ip; });
    result.forEach(function (e) {
      if (!e.site) e.site = "Imported Site";
      if (!e.deviceType && e.deviceName) e.deviceType = inferDeviceType(e.deviceName);
      if (!e.passwords) e.passwords = splitPasswords(e.password);
      e.password = e.passwords.join(" / ");
    });
    return result.length ? result : null;
  }
function parseBlock(lines, context) {
  var concatEntries = parseConcatenated(lines.join("\n"), context || {});
  if (concatEntries && concatEntries.length) { if (context) { context.site = concatEntries[concatEntries.length - 1].site; context.location = concatEntries[concatEntries.length - 1].location || context.location || ""; } return concatEntries; }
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
  function parseCsvOriginal(text) {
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
    if (typeof DecompressionStream === "undefined") throw new Error("To open ZIP files, update the app / use a newer browser.");
    var stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("deflate-raw"));
    return new Uint8Array(await new Response(stream).arrayBuffer());
  }
  async function unzipEntries(buf) {
    if (!isZipBuffer(buf)) throw new Error("This does not look like a ZIP file.");
    var view = new DataView(buf); var bytes = new Uint8Array(buf);
    var eocd = -1;
    for (var i = buf.byteLength - 22; i >= Math.max(0, buf.byteLength - 65557); i--) {
      if (view.getUint32(i, true) === 0x06054b50) { eocd = i; break; }
    }
    if (eocd < 0) throw new Error("The ZIP file is damaged (end record not found).");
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
    for (var ei = 0; ei < entries.length; ei++) entries[ei].data = await readZipEntry(bytes, view, entries[ei]);
  return entries;
}
async function readZipEntry(bytes, view, e) {
  if (e.size > 20971520) throw new Error("The chat file is too large (over 20 MB).");
  var lo = e.localOffset;
  if (view.getUint32(lo, true) !== 0x04034b50) throw new Error("The ZIP file is damaged.");
  var start = lo + 30 + view.getUint16(lo + 26, true) + view.getUint16(lo + 28, true);
  var data = bytes.slice(start, start + e.compSize);
  var raw = e.method === 0 ? data : (e.method === 8 ? await inflateRaw(data) : null);
  if (!raw) throw new Error("Unsupported ZIP compression type: " + e.method);
  return raw;
}
async function extractZipText(buf) {
  var entries = await unzipEntries(buf);
  var texts = entries.filter(function (e) { return /\.(txt|csv)$/i.test(e.name) && e.name.indexOf("__MACOSX") !== 0; });
    if (!texts.length) throw new Error("No chat .txt file found inside the ZIP. Select a WhatsApp export ZIP.");
    texts.sort(function (a, b) {
      var score = function (e) { return /_chat\.txt$/i.test(e.name) ? 0 : (/whatsapp.*\.txt$/i.test(e.name) ? 1 : 2); };
      return score(a) - score(b) || b.size - a.size;
    });
    var chosen = texts[0].name.toLowerCase().indexOf("_chat") >= 0 || texts.length === 1 ? [texts[0]] : texts;
    var parts = [];
    for (var c = 0; c < chosen.length; c++) parts.push(decodeUtf8(chosen[c].data));
  return parts.join(String.fromCharCode(10));
  }
  function decodeXmlEntities(s) {
  return String(s || "").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, "\"").replace(/&apos;/g, "\u0027").replace(/&#x([0-9a-fA-F]+);/g, function (m, h) { return String.fromCharCode(parseInt(h, 16)); }).replace(/&#(\d+);/g, function (m, d) { return String.fromCharCode(parseInt(d, 10)); }).replace(/&amp;/g, "&");
}
function xmlAttr(tag, name) {
  var escaped = name.replace(/:/g, "\\:");
  var m = new RegExp(escaped + "\\s*=\\s*\"([^\"]*)\"").exec(tag) || new RegExp(escaped + "\\s*=\\s*\\u0027([^\\u0027]*)\\u0027").exec(tag);
  return m ? decodeXmlEntities(m[1]) : "";
}
function parseSharedStrings(xml) {
  var out = [];
  if (!xml) return out;
  var re = /<si\b[^>]*>([\s\S]*?)<\/si>/g, m;
  while ((m = re.exec(xml)) !== null) {
    var parts = [], tre = /<t\b[^>]*>([\s\S]*?)<\/t>/g, t;
    while ((t = tre.exec(m[1])) !== null) parts.push(decodeXmlEntities(t[1]));
    out.push(parts.join(""));
  }
  return out;
}
function columnIndex(ref) {
  var letters = /^[A-Z]+/i.exec(ref || "");
  if (!letters) return -1;
  var n = 0, s = letters[0].toUpperCase();
  for (var i = 0; i < s.length; i++) n = n * 26 + (s.charCodeAt(i) - 64);
  return n - 1;
}
function parseSheetRows(xml, shared) {
  var rows = [];
  var rowRe = /<row\b[^>]*>([\s\S]*?)<\/row>/g, rm;
  while ((rm = rowRe.exec(xml || "")) !== null) {
    var row = [], cellRe = /<c\b([^>]*?)(?:\/>|>([\s\S]*?)<\/c>)/g, cm;
    while ((cm = cellRe.exec(rm[1])) !== null) {
      var attrs = cm[1], inner = cm[2] || "";
      var idx = columnIndex(xmlAttr(attrs, "r"));
      if (idx < 0) idx = row.length;
      var type = xmlAttr(attrs, "t"), value = "";
      if (type === "inlineStr" || /<is\b/.test(inner)) {
        var parts = [], tre = /<t\b[^>]*>([\s\S]*?)<\/t>/g, t;
        while ((t = tre.exec(inner)) !== null) parts.push(decodeXmlEntities(t[1]));
        value = parts.join("");
      } else {
        var vm = /<v\b[^>]*>([\s\S]*?)<\/v>/.exec(inner);
        if (vm) value = decodeXmlEntities(vm[1]);
        if (type === "s") value = shared[parseInt(value, 10)] || "";
        else if (type === "b") value = value === "1" ? "TRUE" : "FALSE";
        else if (/^\d+\.0+$/.test(value)) value = value.replace(/\.0+$/, "");
      }
      row[idx] = String(value == null ? "" : value).trim();
    }
    if (row.some(function (c) { return cleanValue(c); })) rows.push(row);
  }
  return rows;
}
function headerField(cell){
  var h=cleanValue(cell).toLowerCase().replace(/[^a-z0-9]+/g,' ').trim();
  if(!h)return '';
  var map={'s no':'','sr no':'','serial':'','serial no':'','no':'','section':'section','area':'section','zone':'section','site':'site','site name':'site','site location':'site','site location name':'site','location':'site','location name':'site','branch':'site','branch name':'site','building':'site','system device':'deviceType','system':'deviceType','device':'deviceType','device type':'deviceType','system type':'deviceType','equipment':'deviceType','device name':'deviceName','name':'deviceName','username':'username','user name':'username','user':'username','login':'username','login id':'username','user id':'username','password':'password','passwords':'password','password s':'password','pass':'password','pwd':'password','extra notes idf ip':'notes','extra notes':'notes','notes':'notes','note':'notes','remarks':'notes','comment':'notes','ip':'ip','ip address':'ip','idf ip':'ip','gateway':'gateway','subnet':'subnet','subnet mask':'subnet','port':'port'};
  if(Object.prototype.hasOwnProperty.call(map,h))return map[h];
  if(h.indexOf('password')>=0||h.indexOf('pwd')>=0)return 'password';
  if(h.indexOf('user')>=0||h.indexOf('login')>=0)return 'username';
  if(h.indexOf('notes')>=0||h.indexOf('remark')>=0||h.indexOf('comment')>=0)return 'notes';
  if(h.indexOf('site')>=0||h.indexOf('location')>=0||h.indexOf('branch')>=0)return 'site';
  if(h.indexOf('section')>=0)return 'section';
  if(h.indexOf('device')>=0||h.indexOf('system')>=0||h.indexOf('equipment')>=0)return 'deviceType';
  if(h.indexOf('gateway')>=0)return 'gateway';
  if(h.indexOf('subnet')>=0)return 'subnet';
  if(h.indexOf('ip')>=0)return 'ip';
  if(h.indexOf('port')>=0)return 'port';
  return '';
}
function rowsToEntries(rows,sheetName){
  rows=(rows||[]).filter(function(r){return r&&r.some(function(c){return cleanValue(c).trim()!=='';});});
  if(!rows.length)return [];
  var headerIdx=-1,fields=null;
  for(var i=0;i<Math.min(rows.length,10);i++){
    var f=rows[i].map(headerField);
    var known=f.filter(Boolean);
    if(known.length>=2&&(known.indexOf('username')>=0||known.indexOf('password')>=0||known.indexOf('site')>=0)){headerIdx=i;fields=f;break;}
  }
  var out=[],lastSite='',currentSection='';
  var start=headerIdx>=0?headerIdx+1:0;
  for(var r=start;r<rows.length;r++){
    var row=rows[r],e={site:'',section:'',deviceType:'',deviceName:'',ip:'',username:'',password:'',notes:'',gateway:'',subnet:'',port:''};
    if(fields){fields.forEach(function(fld,idx){if(fld&&e[fld]==='')e[fld]=cleanValue(row[idx]).trim();});}
    else{var pos=['site','deviceType','ip','username','password','notes'];pos.forEach(function(fld,idx){e[fld]=cleanValue(row[idx]).trim();});}
    var known2=row.map(headerField).filter(Boolean);
    if(known2.length>=3&&(known2.indexOf('username')>=0||known2.indexOf('password')>=0))continue;
    var nonEmpty=row.filter(function(c){return cleanValue(c).trim()!=='';}).length;
    if(!e.username&&!e.password&&!e.ip&&!e.deviceType&&nonEmpty<=2&&(e.section||e.site)){
      currentSection=e.section||e.site;continue;
    }
    if(!e.site&&lastSite)e.site=lastSite;
    if(e.site)lastSite=e.site;
    if(!e.section&&currentSection)e.section=currentSection;
    if(!e.site&&e.section)e.site=e.section;
    if(!e.username&&!e.password&&!e.ip)continue; if(/example/i.test(e.site)||e.password==='****')continue;
    if(!e.site)e.site=cleanValue(sheetName)||'Imported';
    var notes=e.notes;
    if(e.section&&notes.indexOf(e.section)<0)notes=e.section+(notes?' · '+notes:'');
    out.push({site:e.site,location:e.section,deviceType:e.deviceType,deviceName:e.deviceName,ip:e.ip,username:e.username,password:e.password,passwords:splitPasswords(e.password),notes:notes,gateway:e.gateway,subnet:e.subnet,port:e.port,source:cleanValue(sheetName)});
  }
  return dedupeEntries(out);
}
async function parseXlsx(buf) {
  var zipEntries = await unzipEntries(buf);
  var byName = {};
  zipEntries.forEach(function (e) { byName[e.name.toLowerCase()] = e; });
  function textOf(name) { var e = byName[name.toLowerCase()]; return e ? decodeUtf8(e.data) : ""; }
  var shared = parseSharedStrings(textOf("xl/sharedStrings.xml"));
  var relMap = {}, relsXml = textOf("xl/_rels/workbook.xml.rels");
  var relRe = /<Relationship\b[^>]*>/g, rel;
  while ((rel = relRe.exec(relsXml)) !== null) relMap[xmlAttr(rel[0], "Id")] = xmlAttr(rel[0], "Target");
  var sheets = [], workbookXml = textOf("xl/workbook.xml");
  var sheetRe = /<sheet\b[^>]*>/g, sm;
  while ((sm = sheetRe.exec(workbookXml)) !== null) {
    var target = relMap[xmlAttr(sm[0], "r:id")] || relMap[xmlAttr(sm[0], "id")] || "";
    if (!target) continue;
    target = target.replace(/^\//, "").replace(/^xl\//, "");
    if (target.indexOf("../") === 0) target = target.replace(/^(\.\.\/)+/, "");
    sheets.push({ name: xmlAttr(sm[0], "name"), path: "xl/" + target });
  }
  if (!sheets.length) {
    sheets = zipEntries.filter(function (e) { return /^xl\/worksheets\/[^\/]+\.xml$/i.test(e.name); }).sort(function (a, b) { return a.name.localeCompare(b.name); }).map(function (e) { return { name: "", path: e.name }; });
  }
  var all = [];
  sheets.forEach(function (sheet) {
    var xml = textOf(sheet.path);
    if (xml) all = all.concat(rowsToEntries(parseSheetRows(xml, shared), sheet.name));
  });
  if (!all.length) throw new Error("No site entries found in the Excel file. Check the columns: Site, Device, Username, Password, IP.");
  all = dedupeEntries(all);
  all.sort(function (a, b) { return a.site.localeCompare(b.site) || a.deviceType.localeCompare(b.deviceType); });
  return all;
}
async function parseZipImport(buf) {
  var zipEntries = await unzipEntries(buf);
  var all = [];
  for (var i = 0; i < zipEntries.length; i++) {
    var e = zipEntries[i];
    if (/\.xlsx$/i.test(e.name) || /\.xlsm$/i.test(e.name)) {
      var data = e.data;
      all = all.concat(await parseXlsx(data.buffer.slice(data.byteOffset, data.byteOffset + data.byteLength)));
    }
  }
  var hasText = zipEntries.some(function (e) { return /\.(txt|csv)$/i.test(e.name) || /chat/i.test(e.name); });
  if (hasText) {
    var text = await extractZipText(buf);
    if (cleanValue(text)) all = all.concat(parseImport(text, "chat.txt"));
  }
  if (!all.length) throw new Error("No site entries found in the ZIP. Check the WhatsApp chat .txt, CSV or Excel .xlsx file.");
  all = dedupeEntries(all);
  all.sort(function (a, b) { return a.site.localeCompare(b.site) || a.deviceType.localeCompare(b.deviceType); });
  return all;
}

  function deviceTypeFromText(t) {
    var x = String(t || '').toLowerCase();
    if (/biostar|bio-star/.test(x)) return 'Access Control (Biostar)';
    if (/ivms|i-vms/.test(x)) return 'VMS (iVMS)';
    if (/anpr/.test(x)) return 'ANPR';
    if (/ssm|smartpss|security user/.test(x)) return 'ACS';
    if (/access control|acs|door|biometric|fingerprint|zkteco|zk/.test(x)) return 'Access Control';
    if (/(^|[^a-z])nvr([^a-z]|$)/.test(typeof x!=='undefined'?x:t)) return 'NVR';
    if (/dvr/.test(x)) return 'DVR';
    if (/xvr/.test(x)) return 'XVR';
    if (/vms|cms|hikcentral|milestone|genetec/.test(x)) return 'VMS';
    if (/camera|ipc|ptz/.test(x)) return 'Camera';
    if (/server|pc|computer|workstation/.test(x)) return 'Server/PC';
    if (/router|switch|firewall|gateway/.test(x)) return 'Network';
    return '';
  }
  function isHeaderOrSection(t) {
    var x = String(t || '').trim().toLowerCase();
    if (!x) return true;
    if (/^(category|site|site name|device|device type|type|username|user name|user|password|pass|ip|ip address|address|host|notes?|description|location|name|s\.?\s?no|serial|model)$/.test(x)) return true;
    if (/alphabetical sections|general admin|master passwords?|admin master|section\s*\(?[a-z]\s*-\s*[a-z]\)?/.test(x)) return true;
    return false;
  }
  function fakeSiteType(site) {
    var raw = String(site || '').trim();
    var inner = raw.replace(/^\(|\)$/g, '').trim();
    if (/^\(.*\)$/.test(raw)) return deviceTypeFromText(inner) || 'Device';
    if (/access control device details/i.test(raw)) return 'Access Control';
    if (/server room/i.test(raw)) return 'Server/PC';
    if (isHeaderOrSection(raw)) return 'Section';
    if (/^(nvr|dvr|xvr|biostar|ivms|anpr( sw)?|acs|access control|vms|camera|server room)$/i.test(inner)) return deviceTypeFromText(inner);
    return '';
  }
  function validIp(v) {
    var m = String(v || '').trim().match(/^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})(:\d+)?$/);
    if (!m) return '';
    for (var i = 1; i <= 4; i++) if (Number(m[i]) > 255) return '';
    return m[1] + '.' + m[2] + '.' + m[3] + '.' + m[4];
  }
  function fixVaultEntries(list) {
    var out = [], lastSite = '', category = '';
    (list || []).forEach(function(e) {
      if (!e) return;
      var site = String(e.site || '').trim();
      var user = String(e.username || '').trim();
      var pass = String(e.password || '').trim();
      var ipRaw = String(e.ip || '').trim();
      if (isHeaderOrSection(site) && (isHeaderOrSection(user) || /^\d+$/.test(user) || !pass)) {
        if (!isHeaderOrSection(site) || /alphabetical|general admin|master/i.test(site)) category = site;
        if (/alphabetical|general admin|master/i.test(site)) category = site;
        return;
      }
      if (/^(username|user|password|ip|ip address)$/i.test(user) && /^(password|username|ip)$/i.test(pass)) return;
      var fake = fakeSiteType(site);
      var dtype = String(e.deviceType || '').trim();
      if (fake && fake !== 'Section') {
        if (!dtype || /^device$/i.test(dtype)) dtype = fake;
        site = lastSite;
      } else if (fake === 'Section') {
        category = String(e.site || '').trim();
        return;
      }
      var paren = String(e.site || '').match(/\(([^)]+)\)/);
      if (paren) {
        var pt = deviceTypeFromText(paren[1]);
        if (pt && (!dtype || /^device$/i.test(dtype))) dtype = pt;
        if (site) site = site.replace(/\s*\([^)]+\)\s*/g, ' ').trim() || lastSite;
      }
      if (!dtype || /^device$/i.test(dtype)) dtype = deviceTypeFromText(site + ' ' + user + ' ' + (e.notes || '')) || dtype || 'Device';
      var ip = validIp(ipRaw);
      if (!ip && ipRaw) {
        if (/\s/.test(user) || deviceTypeFromText(user)) {
          var ut = deviceTypeFromText(user);
          if (ut && (!dtype || /^device$/i.test(dtype))) dtype = ut;
          user = ipRaw;
        } else if (!user) user = ipRaw;
        ip = '';
      }
      if (site && !fakeSiteType(site)) lastSite = site;
      if (!site) site = lastSite;
      e.site = site; e.username = user; e.password = pass; e.ip = ip; e.deviceType = dtype;
      if (category && !e.category) e.category = category;
      if (e.site || e.username || e.password || e.ip) out.push(e);
    });
    return out;
  }

  function maskPass(p){p=cleanValue(p);if(!p)return '—';var n=Math.min(Math.max(p.length,4),12);var out='';for(var i=0;i<n;i++)out+='•';return out;}
function parseCsv(text){var lines=String(text||'').split(String.fromCharCode(10));for(var i=0;i<Math.min(lines.length,10);i++){var cells=lines[i].split(',');var known=cells.map(headerField).filter(Boolean);if(known.length>=2&&(known.indexOf('username')>=0||known.indexOf('password')>=0))return rowsToEntries(lines.map(function(l){return l.split(',');}),'');}return parseCsvOriginal(text);}

function csvRowsV2(text){var rows=[],row=[],cell="",q=false,s=String(text||""),DQ=String.fromCharCode(34),NL=String.fromCharCode(10),CR=String.fromCharCode(13);if(s.charCodeAt(0)===0xfeff)s=s.slice(1);for(var i=0;i<s.length;i++){var c=s[i];if(q){if(c===DQ){if(s[i+1]===DQ){cell+=DQ;i++;}else q=false;}else cell+=c;}else if(c===DQ)q=true;else if(c===","){row.push(cell);cell="";}else if(c===NL){row.push(cell);rows.push(row);row=[];cell="";}else if(c!==CR)cell+=c;}if(cell!==""||row.length){row.push(cell);rows.push(row);}return rows.filter(function(r){return r.join("").trim();});}function parseCsv(text){var rows=csvRowsV2(text),hi=-1;for(var i=0;i<Math.min(rows.length,10);i++){var f=rows[i].map(headerField),k=f.filter(Boolean).length;if(k>=2&&(f.indexOf("username")>=0||f.indexOf("password")>=0)){hi=i;break;}}var low=String(text||"").toLowerCase(),user=low.indexOf("password(s)")>=0||low.indexOf("site / location")>=0||low.indexOf("system / device")>=0||low.indexOf("extra notes")>=0;if(hi>0||user)return rowsToEntries(rows);return parseCsvOriginal(text);}
var api = {maskPass:maskPass,headerField:headerField,rowsToEntries:rowsToEntries,
    encryptJson: encryptJson, decryptJson: decryptJson,
    parseText: parseText, rowsToEntries: rowsToEntries, fixVaultEntries: fixVaultEntries, parseCsv: parseCsv, parseImport: parseImport, stripWhatsAppHeader: stripWhatsAppHeader, extractZipText: extractZipText, parseXlsx: parseXlsx, parseZipImport: parseZipImport, parseConcatenated: parseConcatenated, rowsToEntries: rowsToEntries, isZipBuffer: isZipBuffer,
    dedupeEntries: dedupeEntries, entryKey: entryKey, validIp: validIp,
    ITERATIONS: ITERATIONS
  };
  if (typeof window !== 'undefined') window.NetvoraVault = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  if (typeof document === 'undefined' || !document.body) return;

  /* ---------------- UI ---------------- */

  var state = {
    pin: null, entries: [], preview: [], shared: [], sharedSearch: '', searchQuery: '',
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
    if (state.pin) state.lockTimer = setTimeout(function () { lockVault('Auto-lock: 5 minutes have passed.'); }, AUTO_LOCK_MS);
  }
  function storedEnvelope() {
    try {
      var raw = localStorage.getItem(VAULT_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch (e) { return null; }
  }
  function syncPortalFromVault() {
    /* Every vault save (manual add, Excel/CSV import, shared import, edit)
       also syncs Site Portal: portal site is created or missing details are
       filled, so sites never have to be made twice. Merge-only in the
       portal; collected camera data is never overwritten. Passwords are
       not copied to the portal plain record. */
    try {
      var api = window.AinViewNvrCompare;
      if (api && api.createSitesFromVault && !window.__ainviewSyncing) {
        window.__ainviewLastVaultSync = api.createSitesFromVault(state.entries);
        return window.__ainviewLastVaultSync;
      }
    } catch (e) {}
    return null;
  }
  function syncStatusText() {
    var r = window.__ainviewLastVaultSync;
    if (!r) return '';
    return ' Site Portal synced: ' + r.created.length + ' site(s) created, ' +
      r.updated.length + ' updated.';
  }
  async function persist() {
    if (!state.pin) throw new Error('The vault is locked.');
    var env = await encryptJson(state.pin, { entries: state.entries }, 'netvora-vault');
    localStorage.setItem(VAULT_KEY, JSON.stringify(env));
    touchLockTimer();
    syncPortalFromVault();
  }
  async function addEntries(newEntries) {
    if (!state.pin) throw new Error('The vault is locked.');
    var existing = {};
    state.entries.forEach(function (e) { existing[entryKey(e)] = 1; });
    var added = 0, skipped = 0;
    (newEntries || []).forEach(function (raw) {
      var e = normalizeEntry(Object.assign({}, raw, { id: uid(), updatedAt: new Date().toISOString() }));
      if (!e.site || /^unknown site$/i.test(e.site)) { skipped++; return; }
      if (existing[entryKey(e)]) { skipped++; return; }
      existing[entryKey(e)] = 1;
      state.entries.push(e);
      added++;
    });
    if (added) await persist(); else syncPortalFromVault();
    renderEntries();
    return { added: added, skipped: skipped, sync: window.__ainviewLastVaultSync || null };
  }
  function siteKeyOf(name) { return String(name || '').trim().toLowerCase().replace(/\s+/g, ' '); }
  async function ensureSiteEntry(name, location) {
    /* Portal -> vault: make sure the site exists in the vault (name/location
       only, no password). Existing vault entries are left untouched except
       an empty location is filled. */
    if (!state.pin || !name) return null;
    var key = siteKeyOf(name), found = null, dirty = false;
    state.entries.forEach(function (e) {
      if (siteKeyOf(e.site) === key) {
        found = e;
        if (!e.location && location) { e.location = location; dirty = true; }
      }
    });
    if (!found) {
      state.entries.push(normalizeEntry({ site: name, location: location || '',
        notes: 'Created from Site Portal. Add username/password here in Site Vault.',
        updatedAt: new Date().toISOString() }));
      dirty = true;
    }
    if (dirty) await persist();
    return { created: !found, updated: dirty && !!found };
  }
  async function renameSiteEntries(oldName, newName, location) {
    if (!state.pin || !oldName || !newName) return null;
    var key = siteKeyOf(oldName), changed = 0;
    state.entries.forEach(function (e) {
      if (siteKeyOf(e.site) === key) {
        e.site = newName;
        if (!e.location && location) e.location = location;
        changed++;
      }
    });
    if (changed) { await persist(); return { renamed: changed }; }
    return ensureSiteEntry(newName, location);
  }
  function lockVault(msg) {
    state.pin = null; state.entries = []; state.preview = []; state.shown = {}; state.editingId = null; state.searchQuery = ''; state.sharedSearch = '';
    var _sb = el('nvVaultSearch'); if (_sb) _sb.value = '';
    if (state.lockTimer) clearTimeout(state.lockTimer);
    renderVault();
    if (msg) status(msg, true);
  }
  async function setPin() {
    var pin = el('nvNewPin').value, pin2 = el('nvNewPin2').value;
    if (!pin || pin.length < 4) { status('Use a PIN of at least 4 characters. 6 digits is better.', false); return; }
    if (pin !== pin2) { status('The two PINs do not match.', false); return; }
    state.pin = pin; state.entries = [];
    try {
      await persist();
      el('nvNewPin').value = ''; el('nvNewPin2').value = '';
      renderVault();
      status('Site Vault created. Remember your PIN — if you forget it, the data cannot be recovered.', true);
    } catch (e) { state.pin = null; status(e.message, false); }
  }
  async function unlock() {
    var pin = el('nvPin').value;
    var env = storedEnvelope();
    if (!env) { status('Set a PIN first.', false); return; }
    try {
      var data = await decryptJson(pin, env);
      state.pin = pin;
      state.entries = (data.entries || []).map(normalizeEntry);
      el('nvPin').value = '';
      touchLockTimer();
      renderVault();
      status('Vault unlocked. ' + state.entries.length + ' entries.', true);
    } catch (e) { status(e.message, false); }
  }
  function normalizeEntry(e) {
    return {
      id: e.id || uid(), site: e.site || 'Unknown Site', location: e.location || '',
      deviceType: e.deviceType || '', deviceName: e.deviceName || '', ip: e.ip || '',
      username: e.username || '', password: (Array.isArray(e.passwords) && e.passwords.length ? e.passwords : splitPasswords(e.password || "")).join(" / "), passwords: Array.isArray(e.passwords) && e.passwords.length ? e.passwords.slice() : splitPasswords(e.password || ""), notes: e.notes || '',
      updatedAt: e.updatedAt || ''
    };
  }
  function deleteVault() {
    if (!confirm('Delete the whole Site Vault? All saved site details will be lost.')) return;
    if (!confirm('Are you sure? This cannot be undone.')) return;
    localStorage.removeItem(VAULT_KEY);
    lockVault('Site Vault deleted. You can now set a new PIN.');
  }
  async function changePin() {
    var pin = el('nvChangePin').value, pin2 = el('nvChangePin2').value;
    if (!pin || pin.length < 4) { status('Use a new PIN of at least 4 characters.', false); return; }
    if (pin !== pin2) { status('The two new PINs do not match.', false); return; }
    var old = state.pin;
    state.pin = pin;
    try {
      await persist();
      el('nvChangePin').value = ''; el('nvChangePin2').value = '';
      status('Vault PIN changed.', true);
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
        reader.onerror = function () { reject(new Error("Could not read the file.")); };
        reader.readAsArrayBuffer(file);
      });
    }
  var nativeImport={name:'',mime:'',size:0,chunks:[],total:0,mode:'import'};
function showChosenFile(name){var n=el('nvImportName');if(n)n.textContent=name?('Selected file: '+name):'No file chosen';}
function pickFile(){
  if(window.Android&&typeof Android.pickVaultFile==='function'){
    status('Opening file picker…',true);
    try{Android.pickVaultFile('import');return;}catch(e){status('File picker failed: '+e.message,false);return;}
  }
  var inp=el('nvImportFile');if(inp)inp.click();
}
function base64ToBytes(b64){
  var bin=atob(b64),bytes=new Uint8Array(bin.length);
  for(var i=0;i<bin.length;i++)bytes[i]=bin.charCodeAt(i);
  return bytes;
}
function importBytes(name,bytes){
  showChosenFile(name);
  if(bytes&&bytes.length>15*1024*1024){status('File is too large (max 15 MB): '+name,false);return Promise.resolve([]);}
  status('Selected file: '+name+' — reading…',true);
  var buf=bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength);
  var lower=name.toLowerCase();var job=(lower.endsWith('.xlsx')||lower.endsWith('.xlsm'))?parseXlsx(buf):(isZipBuffer(buf)?parseZipImport(buf):Promise.resolve(parseImport(decodeUtf8(bytes),name)));return job.then(function(entries){
    if(!entries||!entries.length){status('No entries found in '+name+'. Check the file has Site / Username / Password columns.',false);return entries;}
    showPreview(entries,name);
    status('Selected file: '+name+' — '+entries.length+' entries found. Review and save.',true);
    return entries;
  }).catch(function(e){status('Import failed for '+name+': '+(e&&e.message?e.message:e),false);return [];});
}
function nativeFileStart(name,mime,size,totalChunks,mode){
  nativeImport={name:name||'selected file',mime:mime||'',size:size||0,chunks:[],total:totalChunks||0,mode:mode||'import'};
  showChosenFile(nativeImport.name);
  status('Selected file: '+nativeImport.name+' — receiving…',true);
}
function nativeFileChunk(index,data){nativeImport.chunks[index]=data;}
function nativeFileDone(){
  try{
    var bytes=base64ToBytes(nativeImport.chunks.join(''));
    return importBytes(nativeImport.name,bytes);
  }catch(e){status('Could not read selected file: '+e.message,false);return Promise.resolve([]);}
}
function nativeFileError(msg){status(msg||'No file was selected.',false);}
function importFile(input){
  var file=input&&input.files&&input.files[0];
  if(!file){showChosenFile('');status('No file was selected.',false);return;}
  showChosenFile(file.name);
  status('Selected file: '+file.name+' — reading…',true);
  readFileBuffer(file).then(function(buf){return importBytes(file.name,new Uint8Array(buf));})
    .catch(function(e){status('Import failed: '+(e&&e.message?e.message:e),false);});
}
function readFileBuffer(file) {
  return new Promise(function (resolve, reject) {
    var reader = new FileReader();
    reader.onload = function () { resolve(reader.result); };
    reader.onerror = function () { reject(new Error("Could not read the file.")); };
    reader.readAsArrayBuffer(file);
  });
}
function importPaste() {
    var text = el('nvPaste').value;
    if (!text.trim()) { status('First paste the data copied from the WhatsApp chat.', false); return; }
    showPreview(parseImport(text, ''), 'pasted data');
  }
  function showPreview(entries, sourceName) {
  state.preview = entries || [];
  state.previewSelected = {};
  state.preview.forEach(function (e, i) { state.previewSelected[i] = true; });
  state.previewSearch = "";
  state.previewSource = sourceName || "";
  renderPreview();
  status(state.preview.length + " entries found" + (sourceName ? " (" + sourceName + ")" : "") + ". Check the site names, then save.", true);
}
function syncPreviewInputs() {
  state.preview.forEach(function (e, i) {
    var siteInput = el("nvPrevSite" + i);
    if (siteInput && siteInput.value) e.site = siteInput.value.trim();
    var check = el("nvPrev" + i);
    if (check) state.previewSelected[i] = !!check.checked;
  });
}
function previewVisibleIndexes() {
  var q = cleanValue(state.previewSearch).toLowerCase();
  var indexes = [];
  state.preview.forEach(function (e, i) {
    if (!q || [e.site, e.location, e.deviceType, e.deviceName, e.ip, e.username, e.notes].join(" ").toLowerCase().indexOf(q) >= 0) indexes.push(i);
  });
  return indexes;
}
function previewSelectedCount() {
  return state.preview.filter(function (e, i) { return state.previewSelected[i]; }).length;
}
function previewListHtml() {
    var q = cleanValue(state.previewSearch).toLowerCase();
    if (previewLimitQuery !== q) { previewLimitQuery = q; previewLimit = PREVIEW_PAGE; }
    var visible = previewVisibleIndexes();
    var rows = visible.slice(0, previewLimit).map(function(i) { var e = state.preview[i];
      return '<tr><td><input type="checkbox" id="nvPrev' + i + '"' + (state.previewSelected[i] ? ' checked' : '') + ' onchange="NetvoraVaultUI.previewToggle(' + i + ',this.checked)"></td>' +
        '<td><input id="nvPrevSite' + i + '" value="' + esc(e.site || '') + '" style="min-width:130px"></td>' +
        '<td>' + esc(e.deviceType || 'Device') + '</td><td>' + esc(e.username || '') + '</td>' +
        '<td>' + esc(e.ip || '') + '</td><td>' + esc(maskPass(e.password)) + '</td></tr>';
    }).join('');
    var more = visible.length > previewLimit
      ? '<div class="nv-muted" style="text-align:center;margin:8px 0">Showing ' +
        Math.min(previewLimit, visible.length) + ' of ' + visible.length + ' entries</div>' +
        '<div class="nv-actions"><button type="button" onclick="NetvoraVaultUI.showMorePreview()">Show More</button></div>'
      : '';
    return '<div style="overflow:auto"><table style="border-collapse:collapse;width:100%">' +
      '<thead><tr><th></th><th style="text-align:left">Site</th><th style="text-align:left">Device Type</th>' +
      '<th style="text-align:left">Username</th><th style="text-align:left">IP</th>' +
      '<th style="text-align:left">Password</th></tr></thead><tbody>' + rows + '</tbody></table></div>' + more;
  }
  function renderPreview() {
  var box = el("nvPreview");
  if (!state.preview.length) { box.innerHTML = ""; return; }
  var siteCount = {};
  state.preview.forEach(function (e) { siteCount[(e.site || "Unknown Site").toLowerCase()] = true; });
  box.innerHTML = "<h3>Import Preview (" + state.preview.length + " entries, " + Object.keys(siteCount).length + " sites)</h3>" +
    "<div class=\"nv-muted\">Source: " + esc(state.previewSource || "Paste") + " \u00b7 <span id=\"nvPreviewCount\">" + previewSelectedCount() + " selected</span></div>" +
    "<label>Search preview</label><input id=\"nvPreviewSearch\" placeholder=\"Search site, device, IP or username\" value=\"" + esc(state.previewSearch) + "\" oninput=\"NetvoraVaultUI.previewSearch(this.value)\">" +
    "<div class=\"nv-actions\"><button onclick=\"NetvoraVaultUI.previewSelectAll(true)\">Select all</button><button onclick=\"NetvoraVaultUI.previewSelectAll(false)\">Unselect all</button></div>" +
    "<div id=\"nvPreviewList\">" + previewListHtml() + "</div>" +
    "<div class=\"nv-actions\"><button class=\"nv-primary\" onclick=\"NetvoraVaultUI.savePreview()\">Save selected entries</button>" +
    "<button onclick=\"NetvoraVaultUI.clearPreview()\">Cancel</button></div>";
}
function renderPreviewList() {
  var list = el("nvPreviewList");
  if (list) list.innerHTML = previewListHtml();
  var count = el("nvPreviewCount");
  if (count) count.textContent = previewSelectedCount() + " selected";
}
var previewSearchRender = null;
function previewSearch(value) {
  syncPreviewInputs();
  state.previewSearch = value || "";
  if (!previewSearchRender) previewSearchRender = debounce(renderPreviewList, 160);
  previewSearchRender();
}
function previewSelectAll(selected) {
  syncPreviewInputs();
  previewVisibleIndexes().forEach(function (i) { state.previewSelected[i] = !!selected; });
  renderPreviewList();
}
function previewToggle(index, checked) {
  state.previewSelected[index] = !!checked;
  var count = el("nvPreviewCount");
  if (count) count.textContent = previewSelectedCount() + " selected";
}
function previewSite(index, value) {
  if (state.preview[index]) state.preview[index].site = cleanValue(value) || state.preview[index].site;
}
async function savePreview() {
    var existing = {};
    state.entries.forEach(function (e) { existing[entryKey(e)] = 1; });
    var added = 0, skipped = 0;
    syncPreviewInputs();
  state.preview.forEach(function (e, i) {
    if (!state.previewSelected[i]) return;
    e.site = (e.site || "Unknown Site").trim() || "Unknown Site";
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
      status(added + ' entries saved' + (skipped ? ', ' + skipped + ' duplicates skipped' : '') + '.' + syncStatusText(), true);
    } catch (e) { status(e.message, false); }
  }

  function entryMatches(e, q) {
  if (!q) return true;
  var haystack = [e.site, e.location, e.device, e.deviceName, e.name, e.username, e.user, e.ip, e.host, e.url, e.type, e.category, e.brand, e.model, e.port, e.notes]
    .filter(Boolean).join(' ').toLowerCase();
  return String(q).toLowerCase().split(/\s+/).filter(Boolean).every(function(token) { return haystack.indexOf(token) >= 0; });
}
  function entryHtml(e, i, sharedView) {
    var key = (sharedView ? 's' : 'v') + i;
    var shown = !!state.shown[key];
    var html = '<div class="nv-item"><div class="nv-top"><div><b>' + esc(e.site) + '</b>' +
      (e.deviceType ? '<span class="nv-badge">' + esc(e.deviceType) + '</span>' : '') +
      '<div class="nv-muted">' + esc(e.deviceName || '') + (e.location ? ' • ' + esc(e.location) : '') + '</div></div>';
    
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
      html += 
        '<button class="nv-btn nv-small nv-danger" onclick="NetvoraVaultUI.deleteEntry(' + i + ')">Delete</button>';
    }
    return html + '</div></div>';
  }
  /* Big lists render in pages: 174 vault cards at once made scrolling
     and every Show Password re-render heavy on the phone. */
  var ENTRY_PAGE = 40, entryLimit = ENTRY_PAGE, entryLimitQuery = null;
  var PREVIEW_PAGE = 60, previewLimit = PREVIEW_PAGE, previewLimitQuery = null;
  function debounce(fn, ms) {
    var t = null;
    return function () {
      var a = arguments, self = this;
      if (t) clearTimeout(t);
      t = setTimeout(function () { t = null; fn.apply(self, a); }, ms || 160);
    };
  }
  var searchEntriesDebounced = debounce(function (value) { renderEntries(value); }, 160);
  function searchEntries(value) {
    /* Keep the typed text in state at once; render after a short pause
       so each keystroke does not rebuild the whole list. */
    state.searchQuery = value;
    searchEntriesDebounced(value);
  }
  function showMoreEntries() { entryLimit += ENTRY_PAGE; renderEntries(); }
  function showMorePreview() { syncPreviewInputs(); previewLimit += PREVIEW_PAGE; renderPreviewList(); }

  function renderEntries(queryOverride) {
    var box = el('nvEntries');
    if (!box) return;
    /* The search text lives in state, never re-read from the DOM: the IP
       scanner panel also had an input with id "nvSearch" earlier in the
       page, so reading it here returned the scanner's empty box and the
       filtered vault list reset to everything on Show Password. */
    var fromSearch = typeof queryOverride === 'string';
    if (fromSearch) state.searchQuery = queryOverride;
    var q = String(state.searchQuery || '').trim().toLowerCase();
    var searchBox = el('nvVaultSearch');
    if (searchBox && searchBox.value !== state.searchQuery) searchBox.value = state.searchQuery;
    var keepY = fromSearch ? null : (window.scrollY || window.pageYOffset || 0);
    if (entryLimitQuery !== q) { entryLimitQuery = q; entryLimit = ENTRY_PAGE; }
    var sites = {};
    var html = '';
    var matched = 0, shown = 0;
    state.entries.forEach(function (e, i) {
      if (!entryMatches(e, q)) return;
      matched++;
      if (shown >= entryLimit) return;
      shown++;
      if (!sites[e.site]) {
        sites[e.site] = 1;
        html += '<div class="nv-sitehead"><b>' + esc(e.site) + '</b>'
      }
      html += entryHtml(e, i, false);
    });
    if (matched > shown) {
      html += '<div class="nv-item nv-muted" style="text-align:center">Showing ' + shown +
        ' of ' + matched + ' entries</div>' +
        '<div class="nv-actions"><button type="button" onclick="NetvoraVaultUI.showMoreEntries()">Show More</button></div>';
    }
    box.innerHTML = html || '<div class="nv-item nv-muted">No matching sites found. No entry found. Import a WhatsApp chat above or add one manually.</div>';
    var count = el('nvCount');
    if (count) count.textContent = state.entries.length + ' entries';
    if (keepY !== null && window.scrollTo) window.scrollTo(window.scrollX || 0, keepY);
  }
  function renderShared() {
    var box = el('nvSharedEntries');
    if (!box) return;
    var q = String(state.sharedSearch || '').trim().toLowerCase();
    var html = '';
    var sharedShown = 0;
    state.shared.forEach(function (e, i) {
      if (sharedShown < ENTRY_PAGE && entryMatches(e, q)) { sharedShown++; html += entryHtml(e, i, true); }
    });
    box.innerHTML = state.shared.length
      ? (html || '<div class="nv-item nv-muted">No entry found for this search.</div>')
      : '';
    var wrap = el('nvSharedWrap');
    if (wrap) wrap.style.display = state.shared.length ? 'block' : 'none';
  }
  function copyText(text, label) {
    function done() { status(label + ' copied.', true); }
    if (window.Android && Android.copyText) { Android.copyText(text); done(); return; }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done, function () { fallbackCopy(text, done); });
    } else fallbackCopy(text, done);
  }
  function fallbackCopy(text, done) {
    var ta = document.createElement('textarea');
    ta.value = text;
    ta.style.position = 'fixed'; ta.style.top = '0'; ta.style.left = '0'; ta.style.opacity = '0';
    ta.setAttribute('readonly', '');
    document.body.appendChild(ta);
    if (ta.focus) ta.focus({ preventScroll: true });
    ta.select();
    try { document.execCommand('copy'); done(); }
    catch (e) { status('Copy failed. Tap Show and type it yourself.', false); }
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
    el('nvManualTitle').textContent = e ? 'Edit Entry' : 'Add Manual Entry';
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
    if (!e.site) { status('Enter the site name.', false); return; }
    if (e.ip && !validIp(e.ip)) { status('The IP address is not valid.', false); return; }
    if (state.editingId) {
      state.entries = state.entries.map(function (x) { return x.id === state.editingId ? e : x; });
    } else {
      var dup = state.entries.some(function (x) { return entryKey(x) === entryKey(e); });
      if (dup) { status('This entry is already in the vault (duplicate).', false); return; }
      state.entries.push(e);
    }
    state.editingId = null;
    try {
      await persist();
      fillManual(null);
      renderEntries();
      status('Entry saved.' + syncStatusText(), true);
    } catch (err) { status(err.message, false); }
  }
  async function deleteEntry(i) {
    var e = state.entries[i];
    if (!e) return;
    if (!confirm(e.site + (e.ip ? ' (' + e.ip + ')' : '') + ' — delete this entry?')) return;
    state.entries.splice(i, 1);
    try {
      await persist();
      renderEntries();
      status('Entry deleted.', true);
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
    if (!idx.length) { status('First select the Share checkbox for the entries, then apply the common username/password.', false); return; }
    if (!user && !pass) { status('Enter a common username or password.', false); return; }
    if (!confirm(idx.length + ' selected entries: apply common ' + (user ? 'username ' : '') + (pass ? 'password' : '') + ' to them?')) return;
    idx.forEach(function (i) {
      if (user) state.entries[i].username = user;
      if (pass) state.entries[i].password = pass;
      state.entries[i].updatedAt = new Date().toISOString();
    });
    el('nvCommonPass').value = '';
    try {
      await persist();
      renderEntries();
      status(idx.length + ' entries updated.', true);
    } catch (e) { status(e.message, false); }
  }
  function downloadText(filename, text) {
    if (window.Android && Android.saveTextFile) {
      Android.saveTextFile(filename, text);
      status('Choose where to save the share file. Then send that file to your colleague and tell them the PIN separately.', true);
      return;
    }
    var a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([text], { type: 'application/json' }));
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 500);
    status('Encrypted share file downloaded. Send the file to your colleague and tell them the PIN separately.', true);
  }
  async function exportShare() {
    var idx = selectedIndexes();
    if (!idx.length) { status('First select a site/entries to share.', false); return; }
    var pin = el('nvSharePin').value, pin2 = el('nvSharePin2').value;
    if (!pin || pin.length < 4) { status('Use a share PIN of at least 4 characters.', false); return; }
    if (pin !== pin2) { status('The two share PINs do not match.', false); return; }
    var entries = idx.map(function (i) { return state.entries[i]; });
    try {
      var env = await encryptJson(pin, { entries: entries }, 'netvora-share');
      el('nvSharePin').value = ''; el('nvSharePin2').value = '';
      var sitePart = entries.length && entries.every(function (e) { return e.site === entries[0].site; })
        ? entries[0].site.replace(/[^A-Za-z0-9]+/g, '-').replace(/^-|-$/g, '') : 'selected-sites';
      downloadText('AinV-Solution-' + (sitePart || 'sites') + '.netvora', JSON.stringify(env, null, 2));
    } catch (e) { status(e.message, false); }
  }
  async function openShareFile(input) {
    if (!input.files || !input.files[0]) return;
    state.pendingShareFile = input.files[0];
    status('Share file selected. Now enter its PIN and press Open.', true);
    input.value = '';
  }
  async function openShare() {
    if (!state.pendingShareFile) { status('First select a .netvora share file.', false); return; }
    var pin = el('nvOpenSharePin').value;
    try {
      var text = await readFile(state.pendingShareFile);
      var env = JSON.parse(text);
      if (env.format !== 'netvora-share') throw new Error('This is not an AinV Solution share file.');
      var data = await decryptJson(pin, env);
      state.shared = (data.entries || []).map(normalizeEntry);
      el('nvOpenSharePin').value = '';
      renderShared();
      status('Share file opened. ' + state.shared.length + ' entries. You can search by site/IP.', true);
    } catch (e) { status(e.message, false); }
  }
  async function importShared() {
    if (!state.pin) { status('To save into your vault, first unlock it with your vault PIN.', false); return; }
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
      status(added + ' shared entries saved to your vault.' + syncStatusText(), true);
    } catch (e) { status(e.message, false); }
  }

  function vaultHtml() {
    return '<div class="nv-card"><p class="nv-muted">Site usernames/passwords are saved <b>encrypted</b> only on this device. ' +
      'WhatsApp chat files and copy-paste data are read here inside the app — nothing is uploaded anywhere. ' +
      'Other chats are ignored. A plain password file is never exported.</p><p id="nvStatus"></p></div>' +

      '<div id="nvLocked">' +
      '<div class="nv-card" id="nvSetPinCard"><h2>First time: Set Vault PIN</h2>' +
      '<label>New PIN (6 digits is better)</label><input id="nvNewPin" type="password" autocomplete="new-password">' +
      '<label>Enter PIN again</label><input id="nvNewPin2" type="password" autocomplete="new-password">' +
      '<button class="nv-btn" onclick="NetvoraVaultUI.setPin()">Set PIN and Create Vault</button>' +
      '<p class="nv-muted">If you forget the PIN, the vault data cannot be recovered.</p></div>' +
      '<div class="nv-card" id="nvUnlockCard"><h2>Unlock Vault</h2>' +
      '<label>PIN</label><input id="nvPin" type="password" autocomplete="current-password">' +
      '<button class="nv-btn" onclick="NetvoraVaultUI.unlock()">Unlock</button>' +
      '<button class="nv-btn nv-danger" onclick="NetvoraVaultUI.deleteVault()">Forgot PIN? Delete Vault</button></div></div>' +

      '<div id="nvUnlocked" style="display:none">' +
      '<div class="nv-card"><div class="nv-top"><h2>Site Vault</h2><span id="nvCount" class="nv-badge"></span></div>' +
      '<button class="nv-btn nv-secondary" onclick="NetvoraVaultUI.lock()">Lock Vault</button>' +
      '<label>Search site / location / IP / device</label><input id="nvVaultSearch" placeholder="For example: site name or 192.168.1.64" oninput="NetvoraVaultUI.searchEntries(this.value)">' +
      '<div id="nvEntries"></div></div>' +

      '<div class="nv-card"><h2>WhatsApp Chat / CSV Import</h2>' +
      '<p class="nv-muted">In WhatsApp, use <b>Export chat → Without media</b> for that chat, then select the .txt file here, ' +
      'or copy the messages and paste them below. A CSV template file also works.</p>' +
      '<label>WhatsApp ZIP / chat .txt / CSV / Excel .xlsx file</label><div class="nv-row"><button class="nv-btn" onclick="NetvoraVaultUI.pickFile()">Choose file</button><span class="nv-muted" id="nvImportName">No file chosen</span></div><input id="nvImportFile" type="file" accept=".zip,.txt,.csv,.xlsx,.xlsm" style="display:none" onchange="NetvoraVaultUI.importFile(this)">' +
      '<label>Or paste data</label><textarea id="nvPaste" placeholder="Paste WhatsApp messages here"></textarea>' +
      '<button class="nv-btn" onclick="NetvoraVaultUI.importPaste()">Extract Entries from Pasted Data</button>' +
      '<div id="nvPreview"></div></div>' +

      '<div class="nv-card"><h2>Change Vault PIN</h2>' +
      '<label>New PIN</label><input id="nvChangePin" type="password" autocomplete="new-password">' +
      '<label>New PIN again</label><input id="nvChangePin2" type="password" autocomplete="new-password">' +
      '<button class="nv-btn nv-secondary" onclick="NetvoraVaultUI.changePin()">Change PIN</button></div>' +
      '</div>' +

      '';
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
      '.nv-muted{opacity:.78;line-height:1.45}.nv-item{border:1px solid rgba(120,150,180,.4);border-radius:14px;padding:13px;margin:10px 0}.nv-preview-group{margin:18px 0 4px;font-size:1.05em}' +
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
      var nav = sidebar.querySelector('[data-page="vault"]') || document.createElement('button');
      nav.className = 'nav';
      nav.setAttribute('data-page', 'vault');
      nav.innerHTML = '&#128272; Site Vault';
      nav.onclick = function () { if (window.go) window.go('vault'); };
      if (!nav.parentNode) sidebar.appendChild(nav);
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
      var btn = navBar.querySelector('[data-tab="vaultTab"]');
      if (!btn) {
        btn = document.createElement('button');
        btn.textContent = 'Site Vault';
        navBar.appendChild(btn);
      }
      btn.setAttribute('data-tab', 'vaultTab');
      btn.onclick = function () { if (window.tab) window.tab('vaultTab', btn); };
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
    setPin: setPin, unlock: unlock, lock: function () { lockVault('Vault locked.'); },
    deleteVault: deleteVault, changePin: changePin,
    importFile: importFile,pickFile:pickFile,importBytes:importBytes,nativeFileStart:nativeFileStart,nativeFileChunk:nativeFileChunk,nativeFileDone:nativeFileDone,nativeFileError:nativeFileError,vaultHtml:vaultHtml,showPreview:showPreview,renderVault:renderVault,_state:state, importPaste: importPaste, savePreview: savePreview, previewSearch: previewSearch, previewSelectAll: previewSelectAll, previewToggle: previewToggle, previewSite: previewSite,
    clearPreview: function () { state.preview = []; state.previewSelected = {}; state.previewSearch = ""; state.previewSource = ""; renderPreview(); },
    renderEntries: renderEntries, renderShared: renderShared, searchEntries: searchEntries, showMoreEntries: showMoreEntries, showMorePreview: showMorePreview,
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
    addEntries: addEntries, ensureSiteEntry: ensureSiteEntry, renameSiteEntries: renameSiteEntries, syncPortalFromVault: syncPortalFromVault,
    exportShare: exportShare, openShareFile: openShareFile, openShare: openShare,
    importShared: importShared,
    selectSite: function (btn) {
      var site = btn.getAttribute('data-site');
      var checks = document.querySelectorAll('.nv-share-check');
      for (var i = 0; i < checks.length; i++) {
        if (checks[i].getAttribute('data-site') === site) checks[i].checked = true;
      }
      status(site + ' entries selected for sharing.', true);
    }
  };

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
