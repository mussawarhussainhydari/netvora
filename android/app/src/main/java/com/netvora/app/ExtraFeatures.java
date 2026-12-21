package com.netvora.app;

/**
 * Extra scanner tools injected into the existing WebView page.
 * Original code written for AinV Solution: CSV export, saved IP ranges,
 * device-type confidence reasons, site snapshot compare, an expanded
 * offline MAC vendor list, Wake-on-LAN, ping graph, traceroute and an
 * RTSP stream helper. The same script is used by the desktop app, where
 * Android bridge calls are replaced by local HTTP endpoints.
 * WARNING: this is a Java text block, NOT a raw string. JS escapes must be
 * doubled in this file (write backslash-backslash-n for a JS newline escape,
 * backslash-backslash-quote for an escaped quote); a single backslash is
 * consumed by Java and breaks the JS (v1.5.12.1 dead-tile bug).
 */
public final class ExtraFeatures {
    private ExtraFeatures() {
    }

    private static String js1() {
        return """
window.lastDiscoveryDevices = [];
var netvoraPingTimer = null;
var netvoraPingSeq = 0;
var netvoraPingValues = [];

function netvoraMacHex(mac) {
  return String(mac || '').replace(/[^0-9A-Fa-f]/g, '').toUpperCase();
}
function netvoraIsRandomizedMac(mac) {
  var hex = netvoraMacHex(mac);
  if (hex.length < 2) return false;
  return (parseInt(hex.substring(0, 2), 16) & 2) !== 0;
}

/* Expanded offline MAC vendor list (curated OUI prefixes, no network lookup). */
function vendorGuess(hostname, mac) {
  var h = String(hostname || '').toLowerCase();
  var hex = netvoraMacHex(mac);
  var oui = hex.substring(0, 6);
  var map = {
    '4419B6':'Hikvision','C056E3':'Hikvision','54C415':'Hikvision',
    '2857BE':'Hikvision','BCAD28':'Hikvision','E0CA3C':'Hikvision',
    '3CEF8C':'Dahua','9002A9':'Dahua','A0BD1D':'Dahua','E0508B':'Dahua',
    '00408C':'Axis','ACCC8E':'Axis','B8A44F':'Axis',
    '001C27':'Uniview','6C1FF7':'Uniview',
    '000E8F':'Wisenet / Hanwha','00166C':'Wisenet / Hanwha','2818FD':'CP Plus','5C3548':'CP Plus','F0F95D':'CP Plus','F82097':'CP Plus','00166C':'Hanwha',
    '000763':'Bosch','0004A3':'Bosch',
    '001A07':'Vivotek','0002D1':'Vivotek',
    '000C43':'Ralink/MediaTek','001018':'Broadcom','001B63':'Apple',
    '3C0754':'Apple','F01898':'Apple','A4C361':'Apple','DC2B2A':'Apple',
    '001247':'Samsung','5C3C27':'Samsung','8C7712':'Samsung',
    'CC07AB':'Samsung','E8508B':'Samsung',
    '640980':'Xiaomi','7811DC':'Xiaomi','28E31F':'Xiaomi','50EC50':'Xiaomi',
    '00E0FC':'Huawei','4846FB':'Huawei','F8E811':'Huawei','286ED4':'Huawei',
    '50C7BF':'TP-Link','54A703':'TP-Link','60A4B7':'TP-Link','C46E1F':'TP-Link',
    '001A2F':'Cisco','00260B':'Cisco','000B85':'Cisco','E89C25':'Cisco',
    '00156D':'Ubiquiti','0418D6':'Ubiquiti','24A43C':'Ubiquiti','802AA8':'Ubiquiti',
    '4C5E0C':'MikroTik','6C3B6B':'MikroTik','B869F4':'MikroTik','D4CA6D':'MikroTik',
    '001B21':'Intel','3C970E':'Intel','A0C589':'Intel',
    '001E10':'Dell','F8B156':'Dell','001422':'Dell',
    '001B78':'HP','3C4A92':'HP','002264':'HP',
    '001E65':'Lenovo','54EE75':'Lenovo',
    '001E8C':'Asus','2C56DC':'Asus','AC220B':'Asus',
    '00146C':'Netgear','20E52A':'Netgear','A42BB0':'Netgear',
    '001D0F':'D-Link','1C7EE5':'D-Link','C8D3A3':'D-Link',
    '001310':'Linksys','C05627':'Linksys',
    '0017C5':'ZKTeco','001F08':'ZKTeco',
    '001132':'Synology','0011D8':'Synology',
    '245EBE':'QNAP','00189A':'QNAP',
    'B827EB':'Raspberry Pi','DCA632':'Raspberry Pi','E45F01':'Raspberry Pi',
    '001A11':'Google','3C5AB4':'Google','F4F5D8':'Google',
    '001F3B':'Amazon','FCA183':'Amazon','68DBF5':'Amazon',
    '001788':'Philips Hue','ECB5FA':'Philips',
    '240AC4':'Espressif','30AEA4':'Espressif','A4CF12':'Espressif',
    '001E58':'D-Link','001CF0':'D-Link',
    '00904C':'Epigram/Broadcom','001E2A':'Netgear',
    '001E73':'Zyxel','4C9EFF':'Zyxel',
    '001F1F':'Edimax','001E2E':'Edimax',
    '0016B6':'Cisco-Linksys','001E8F':'Canon','001E8E':'Canon',
    '001B88':'Epson','001E8D':'Epson',
    '001E6B':'Brother','001BAA':'Brother'
  };
  if (map[oui]) return map[oui];
  if (h.indexOf('hik') >= 0 || h.indexOf('nvr') >= 0 || h.indexOf('dvr') >= 0) return 'Hikvision / CCTV';
  if (h.indexOf('dahua') >= 0) return 'Dahua';
  if (h.indexOf('mikrotik') >= 0) return 'MikroTik';
  if (h.indexOf('tplink') >= 0 || h.indexOf('tp-link') >= 0) return 'TP-Link';
  if (h.indexOf('iphone') >= 0 || h.indexOf('ipad') >= 0 || h.indexOf('macbook') >= 0) return 'Apple';
  if (h.indexOf('galaxy') >= 0 || h.indexOf('samsung') >= 0) return 'Samsung';
  if (h.indexOf('android') >= 0) return 'Android';
  if (netvoraIsRandomizedMac(mac)) return 'Private/randomized MAC';
  return '';
}

/* Why AinV Solution thinks a device is a camera, router, mobile, etc. */
function classifyDetailed(ip, hostname, ports, mac) {
  var h = String(hostname || '').toLowerCase();
  var p = String(ports || '');
  var vendor = vendorGuess(hostname, mac);
  function has(port) {
    return (',' + p.replace(/ /g, '') + ',').indexOf(',' + port + ',') >= 0;
  }
  if (has(554)) return {confidence:'High', reason:'RTSP port 554 is open, which cameras/NVRs use for video streams'};
  if (has(37777) || has(34567) || has(8899)) return {confidence:'High', reason:'CCTV service port (' + p + ') is open, typical of Dahua/XM cameras and DVRs'};
  if (vendor === 'Hikvision' || vendor === 'Dahua' || vendor === 'Axis' || vendor === 'Uniview' || vendor === 'Hanwha') return {confidence:'High', reason:'MAC vendor is ' + vendor + ', a CCTV manufacturer'};
  if (h.indexOf('hik') >= 0 || h.indexOf('dahua') >= 0 || h.indexOf('camera') >= 0 || h.indexOf('ipc') >= 0 || h.indexOf('nvr') >= 0 || h.indexOf('dvr') >= 0) return {confidence:'High', reason:'Hostname "' + hostname + '" names a camera/recorder'};
  if (has(8291)) return {confidence:'High', reason:'MikroTik WinBox port 8291 is open'};
  if (vendor === 'MikroTik' || vendor === 'Ubiquiti' || vendor === 'Cisco') return {confidence:'High', reason:'MAC vendor is ' + vendor + ', a network-equipment maker'};
  if (h.indexOf('router') >= 0 || h.indexOf('gateway') >= 0 || h.indexOf('mikrotik') >= 0 || h.indexOf('tplink') >= 0 || h.indexOf('asus') >= 0 || h.indexOf('netgear') >= 0) return {confidence:'High', reason:'Hostname "' + hostname + '" names a router/gateway'};
  if (has(4370)) return {confidence:'High', reason:'ZK attendance/access port 4370 is open'};
  if (has(62078)) return {confidence:'High', reason:'Apple mobile sync port 62078 is open (iPhone/iPad)'};
  if (h.indexOf('iphone') >= 0 || h.indexOf('android') >= 0 || h.indexOf('galaxy') >= 0 || h.indexOf('pixel') >= 0 || h.indexOf('redmi') >= 0 || h.indexOf('phone') >= 0) return {confidence:'High', reason:'Hostname "' + hostname + '" names a mobile phone'};
  if (has(5555)) return {confidence:'Medium', reason:'Port 5555 is open, often Android debug/media services'};
  if (has(53) && (has(80) || has(443))) return {confidence:'Medium', reason:'DNS (53) plus web admin ports are open, typical of a router'};
  if (has(3389)) return {confidence:'High', reason:'Windows Remote Desktop port 3389 is open'};
  if (has(22) || has(445)) return {confidence:'Medium', reason:'SSH/SMB ports (' + p + ') are open, typical of a computer or NAS'};
  if (has(161)) return {confidence:'Medium', reason:'SNMP port 161 is open, typical of managed network equipment'};
  if (has(8000) || has(8080)) return {confidence:'Medium', reason:'Web/service port ' + p + ' is open; cameras and NVRs often expose a web interface here'};
  if (has(80) || has(443)) return {confidence:'Low', reason:'Only a web interface (' + p + ') answered, which many device types have'};
  if (netvoraIsRandomizedMac(mac)) return {confidence:'Low', reason:'Private/randomized MAC address and no identifying ports; phones commonly do this for privacy'};
  if (vendor) return {confidence:'Low', reason:'MAC vendor is ' + vendor + ', but no identifying ports answered'};
  return {confidence:'Low', reason:'Device replied to ping only; no identifying ports, hostname or MAC vendor'};
}

function renderScanResults() {
  var box = el('scanResults');
  if (!box) return;
  if (!scanResultsData.length) {
    box.innerHTML = '<div class="muted small">No devices yet. Start a scan.</div>';
    return;
  }
  var html = '';
  scanResultsData.forEach(function(r) {
    var detail = classifyDetailed(r.ip, r.hostname, r.ports, r.mac);
    html += '<div class="device-row"><div><b>' + esc(r.ip) + '</b> <span class="muted">' + esc(r.category) + '</span>' +
      '<div class="small muted">' + esc(r.hostname || '') + (r.ports ? ' - Ports: ' + esc(r.ports) : ' - Ping only') + '</div>' +
      '<div class="small muted">Confidence: ' + esc(detail.confidence) + ' - ' + esc(detail.reason) + '</div>' +
      macLine(r) + '</div>' +
      '<div class="row" style="flex-wrap:wrap;gap:6px">' +
      '<button class="btn secondary" onclick="saveScanned(\\'' + esc(r.ip) + '\\',this)">Save</button>' +
      '<button class="btn secondary" onclick="openIp(\\'' + esc(r.ip) + '\\')">Open</button>' +
      (r.mac ? '<button class="btn secondary" onclick="quickWol(\\'' + esc(r.mac) + '\\')">Wake</button>' : '') +
      '<button class="btn secondary" onclick="quickPing(\\'' + esc(r.ip) + '\\')">Ping</button>' +
      '</div></div>';
  });
  box.innerHTML = html;
}

var netvoraOriginalOnDiscovery = window.onDiscovery;
window.onDiscovery = function(data) {
  window.lastDiscoveryDevices = (data && data.devices) || [];
  if (netvoraOriginalOnDiscovery) netvoraOriginalOnDiscovery(data);
  var box = el('discoveryResults');
  if (box && window.lastDiscoveryDevices.length) {
    box.innerHTML += '<div class="small muted" style="margin-top:8px">Confidence: High - these devices replied directly to SADP/ONVIF discovery probes, so they are cameras/NVRs.</div>';
  }
};

function netvoraAllDevices() {
  var rows = [];
  (scanResultsData || []).forEach(function(r) {
    var detail = classifyDetailed(r.ip, r.hostname, r.ports, r.mac);
    rows.push({source:'IP scan', ip:r.ip, name:r.hostname || '', category:r.category || '',
      confidence:detail.confidence, reason:detail.reason, ports:r.ports || '',
      mac:r.mac || '', vendor:vendorGuess(r.hostname, r.mac), model:'', serial:'', firmware:''});
  });
  (window.lastDiscoveryDevices || []).forEach(function(d) {
    rows.push({source:d.source || 'Discovery', ip:d.ip || '', name:d.name || '',
      category:'Camera / NVR', confidence:'High',
      reason:'Replied directly to ' + (d.source || 'SADP/ONVIF') + ' discovery probe',
      ports:'', mac:d.mac || '', vendor:vendorGuess(d.name, d.mac),
      model:d.model || '', serial:d.serial || '', firmware:d.firmware || ''});
  });
  return rows;
}

function exportScanCsv() {
  var rows = netvoraAllDevices();
  if (!rows.length) { alert('Nothing to export yet. Run an IP scan or discovery first.'); return; }
  var cols = ['source','ip','name','category','confidence','reason','ports','mac','vendor','model','serial','firmware'];
  function cell(v) { return '"' + String(v == null ? '' : v).replace(/"/g, '""') + '"'; }
  var csv = cols.join(',') + '\\n';
  rows.forEach(function(r) {
    csv += cols.map(function(c) { return cell(r[c]); }).join(',') + '\\n';
  });
  var now = new Date();
  var stamp = now.getFullYear() + '-' + String(now.getMonth() + 1).padStart(2, '0') + '-' + String(now.getDate()).padStart(2, '0');
  var filename = 'netvora-scan-' + stamp + '.csv';
  if (window.Android && Android.exportCsv) { Android.exportCsv(filename, csv); return; }
  var blob = new Blob([csv], {type:'text/csv'});
  var a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  setTimeout(function() { URL.revokeObjectURL(a.href); a.remove(); }, 500);
}

function netvoraLoadRanges() {
  try { return JSON.parse(localStorage.getItem('netvora_saved_ranges') || '[]'); }
  catch (e) { return []; }
}
function refreshSavedRanges() {
  var select = el('savedRangeSelect');
  if (!select) return;
  var ranges = netvoraLoadRanges();
  select.innerHTML = '<option value="">Saved IP ranges...</option>' + ranges.map(function(r, i) {
    return '<option value="' + i + '">' + esc(r.name) + ' (' + esc(r.start) + ' - ' + esc(r.end) + ')</option>';
  }).join('');
}
function saveCurrentRange() {
  var start = el('scanStart').value.trim();
  var end = el('scanEnd').value.trim();
  if (!start || !end) { alert('Enter a Start IP and End IP first.'); return; }
  var name = (el('savedRangeName').value || '').trim() || (start + ' - ' + end);
  var ranges = netvoraLoadRanges().filter(function(r) {
    return !(r.start === start && r.end === end);
  });
  ranges.unshift({name:name, start:start, end:end});
  localStorage.setItem('netvora_saved_ranges', JSON.stringify(ranges.slice(0, 30)));
  el('savedRangeName').value = '';
  refreshSavedRanges();
  alert('Saved range: ' + name);
}
function loadSavedRange() {
  var ranges = netvoraLoadRanges();
  var index = parseInt(el('savedRangeSelect').value, 10);
  if (isNaN(index) || !ranges[index]) return;
  el('scanStart').value = ranges[index].start;
  el('scanEnd').value = ranges[index].end;
}
function deleteSavedRange() {
  var ranges = netvoraLoadRanges();
  var index = parseInt(el('savedRangeSelect').value, 10);
  if (isNaN(index) || !ranges[index]) { alert('Choose a saved range first.'); return; }
  ranges.splice(index, 1);
  localStorage.setItem('netvora_saved_ranges', JSON.stringify(ranges));
  refreshSavedRanges();
}

function netvoraSnapshotDevices() {
  var byKey = {};
  netvoraAllDevices().forEach(function(r) {
    var key = netvoraMacHex(r.mac) || r.ip;
    if (!key) return;
    if (!byKey[key]) byKey[key] = r;
    else {
      byKey[key].ports = byKey[key].ports || r.ports;
      byKey[key].model = byKey[key].model || r.model;
      byKey[key].mac = byKey[key].mac || r.mac;
    }
  });
  return Object.keys(byKey).map(function(k) { return byKey[k]; });
}
function saveSiteSnapshot() {
  var devices = netvoraSnapshotDevices();
  if (!devices.length) { alert('Nothing to save yet. Run a scan or discovery first.'); return; }
  var snapshot = {time:new Date().toISOString(), devices:devices};
  localStorage.setItem('netvora_site_snapshot', JSON.stringify(snapshot));
  el('snapshotResult').innerHTML = 'Snapshot saved: ' + devices.length + ' device(s) at ' + esc(new Date(snapshot.time).toLocaleString()) + '. Next visit, scan again and tap Compare.';
}
function compareSiteSnapshot() {
  var raw = localStorage.getItem('netvora_site_snapshot');
  if (!raw) { alert('No snapshot saved yet. Scan, then tap Save snapshot.'); return; }
  var previous = JSON.parse(raw);
  var current = netvoraSnapshotDevices();
  if (!current.length) { alert('Run a scan or discovery first, then compare.'); return; }
  function keyOf(d) { return netvoraMacHex(d.mac) || d.ip; }
  var prevByKey = {}, curByKey = {};
  (previous.devices || []).forEach(function(d) { prevByKey[keyOf(d)] = d; });
  current.forEach(function(d) { curByKey[keyOf(d)] = d; });
  var added = [], missing = [], changed = [];
  current.forEach(function(d) {
    var old = prevByKey[keyOf(d)];
    if (!old) added.push(d);
    else if (old.ip !== d.ip || (old.ports || '') !== (d.ports || '') || (old.category || '') !== (d.category || '')) {
      changed.push({old:old, now:d});
    }
  });
  (previous.devices || []).forEach(function(d) {
    if (!curByKey[keyOf(d)]) missing.push(d);
  });
  function line(d) {
    return '<div class="small">' + esc(d.ip) + ' - ' + esc(d.category || d.model || 'Device') +
      (d.mac ? ' - ' + esc(d.mac) : '') + (d.vendor ? ' (' + esc(d.vendor) + ')' : '') + '</div>';
  }
  var html = '<b>Snapshot compare</b> <span class="muted small">previous ' +
    esc(new Date(previous.time).toLocaleString()) + ' (' + (previous.devices || []).length +
    ') vs current (' + current.length + ')</span>';
  html += '<div class="small" style="margin-top:6px"><b>New (' + added.length + ')</b></div>' +
    (added.length ? added.map(line).join('') : '<div class="small muted">None</div>');
  html += '<div class="small" style="margin-top:6px"><b>Missing (' + missing.length + ')</b></div>' +
    (missing.length ? missing.map(line).join('') : '<div class="small muted">None</div>');
  html += '<div class="small" style="margin-top:6px"><b>Changed (' + changed.length + ')</b></div>' +
    (changed.length ? changed.map(function(c) {
      return '<div class="small">' + esc(c.old.ip) + ' -&gt; ' + esc(c.now.ip) + ' - ' +
        esc(c.now.category || '') + (c.now.mac ? ' - ' + esc(c.now.mac) : '') +
        ' - ports ' + esc(c.old.ports || '-') + ' -&gt; ' + esc(c.now.ports || '-') + '</div>';
    }).join('') : '<div class="small muted">None</div>');
  el('snapshotResult').innerHTML = html;
}

function onToolResult(kind, message) {
  var box = el('toolResult');
  if (box) box.textContent = message;
}
function sendWakeOnLan() {
  var mac = el('wolMac').value.trim();
  var broadcast = el('wolBroadcast').value.trim();
  if (!mac) { alert('Enter the device MAC address.'); return; }
  if (window.Android && Android.wakeOnLan) { Android.wakeOnLan(mac, broadcast); return; }
  fetch('/api/wol', {method:'POST', headers:{'Content-Type':'application/json'},
    body:JSON.stringify({mac:mac, broadcast:broadcast})})
    .then(function(r) { return r.json(); })
    .then(function(d) { onToolResult('wol', d.message || 'Wake-on-LAN sent.'); })
    .catch(function(e) { onToolResult('wol', 'Wake-on-LAN failed: ' + e); });
}
function quickWol(mac) {
  el('wolMac').value = mac;
  sendWakeOnLan();
  el('netvoraExtraTools').scrollIntoView({behavior:'smooth'});
}
function quickPing(ip) {
  el('pingHost').value = ip;
  el('netvoraExtraTools').scrollIntoView({behavior:'smooth'});
  if (!netvoraPingTimer) togglePingGraph();
}
function stopBackgroundScan() {
  if (window.Android && Android.stopScan) Android.stopScan();
  onToolResult('scan', 'Stop requested. The background scan will finish with the results found so far.');
}

function togglePingGraph() {
  if (netvoraPingTimer) {
    clearInterval(netvoraPingTimer);
    netvoraPingTimer = null;
    el('pingToggle').textContent = 'Start ping graph';
    return;
  }
  var host = el('pingHost').value.trim();
  if (!host) { alert('Enter a host or IP to ping.'); return; }
  netvoraPingValues = [];
  netvoraPingSeq = 0;
  el('pingToggle').textContent = 'Stop ping graph';
  function tick() {
    var seq = ++netvoraPingSeq;
    if (window.Android && Android.pingHost) { Android.pingHost(host, seq); return; }
    fetch('/api/ping?host=' + encodeURIComponent(host))
      .then(function(r) { return r.json(); })
      .then(function(d) { onPingResult(seq, d.ms, host); })
      .catch(function() { onPingResult(seq, -1, host); });
  }
  tick();
  netvoraPingTimer = setInterval(tick, 1000);
}
function onPingResult(seq, ms, host) {
  netvoraPingValues.push(ms);
  if (netvoraPingValues.length > 60) netvoraPingValues.shift();
  var ok = netvoraPingValues.filter(function(v) { return v >= 0; });
  var loss = netvoraPingValues.length ? Math.round(100 * (netvoraPingValues.length - ok.length) / netvoraPingValues.length) : 0;
  var stats = ok.length
    ? 'last ' + (ms >= 0 ? ms.toFixed(1) + ' ms' : 'timeout') +
      ' - min ' + Math.min.apply(null, ok).toFixed(1) +
      ' - avg ' + (ok.reduce(function(a, b) { return a + b; }, 0) / ok.length).toFixed(1) +
      ' - max ' + Math.max.apply(null, ok).toFixed(1) + ' ms - loss ' + loss + '%'
    : 'no replies yet - loss ' + loss + '%';
  el('pingStats').textContent = host + ': ' + stats;
  drawPingGraph();
}
function drawPingGraph() {
  var canvas = el('pingCanvas');
  if (!canvas || !canvas.getContext) return;
  var width = canvas.clientWidth || 320;
  canvas.width = width;
  canvas.height = 110;
  var ctx = canvas.getContext('2d');
  ctx.clearRect(0, 0, width, 110);
  ctx.strokeStyle = '#cbd5e1';
  ctx.beginPath(); ctx.moveTo(0, 100); ctx.lineTo(width, 100); ctx.stroke();
  var ok = netvoraPingValues.filter(function(v) { return v >= 0; });
  var max = Math.max(50, ok.length ? Math.max.apply(null, ok) : 50);
  ctx.strokeStyle = '#0f766e';
  ctx.lineWidth = 2;
  ctx.beginPath();
  var started = false;
  netvoraPingValues.forEach(function(v, i) {
    var x = netvoraPingValues.length <= 1 ? 0 : i * (width - 4) / (netvoraPingValues.length - 1) + 2;
    if (v < 0) {
      ctx.fillStyle = '#dc2626';
      ctx.fillRect(x - 2, 96, 4, 8);
      started = false;
      return;
    }
    var y = 100 - (v / max) * 90;
    if (!started) { ctx.moveTo(x, y); started = true; }
    else ctx.lineTo(x, y);
  });
  ctx.stroke();
  ctx.fillStyle = '#64748b';
  ctx.font = '11px sans-serif';
  ctx.fillText(max.toFixed(0) + ' ms', 4, 12);
}

function runTraceroute() {
  var host = el('pingHost').value.trim();
  if (!host) { alert('Enter a host or IP first (same field as ping).'); return; }
  el('tracerouteResult').textContent = 'Traceroute to ' + host + '...';
  if (window.Android && Android.tracerouteHost) { Android.tracerouteHost(host); return; }
  fetch('/api/traceroute?host=' + encodeURIComponent(host))
    .then(function(r) { return r.json(); })
    .then(function(d) {
      el('tracerouteResult').textContent = (d.lines || []).join('\\n') || d.message || 'No route found.';
    })
    .catch(function(e) { el('tracerouteResult').textContent = 'Traceroute failed: ' + e; });
}
function onTracerouteLine(ttl, ip, ms, done) {
  var box = el('tracerouteResult');
  if (ttl === 1) box.textContent = '';
  box.textContent += ttl + '  ' + ip + (ms >= 0 ? '  ' + ms.toFixed(1) + ' ms' : '  *') + '\\n';
  if (done) box.textContent += 'Done.';
}

function openRtspStream() {
  var url = el('rtspUrl').value.trim();
  if (!url) { alert('Enter an rtsp:// stream URL.'); return; }
  if (window.Android && Android.openRtsp) { Android.openRtsp(url); return; }
  onToolResult('rtsp', 'Desktop browsers cannot play RTSP directly. Copy the URL into VLC (Media > Open Network Stream). In-app RTSP live view is planned for a later release.');
}
function copyRtspStream() {
  var url = el('rtspUrl').value.trim();
  if (!url) { alert('Enter an rtsp:// stream URL.'); return; }
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(url).then(function() {
      onToolResult('rtsp', 'RTSP URL copied.');
    });
  } else {
    el('rtspUrl').select();
    document.execCommand('copy');
    onToolResult('rtsp', 'RTSP URL copied.');
  }
}

function initExtraFeatures() {
  var page = el('page-scanner');
  if (!page || el('netvoraExtraTools')) return;
  var card = document.createElement('div');
  card.className = 'card';
  card.id = 'netvoraExtraTools';
  card.innerHTML =
    '<h3>Scan tools</h3>' +
    '<div class="small muted">Background scan keeps running when AinV Solution is minimized. Results are saved and restored when you return.</div>' +
    '<div class="row" style="flex-wrap:wrap;gap:8px;margin-top:10px">' +
    '<button class="btn" onclick="exportScanCsv()">Export CSV</button>' +
    '<button class="btn secondary" onclick="stopBackgroundScan()">Stop background scan</button></div>' +
    '<label>Saved IP ranges</label>' +
    '<div class="row" style="flex-wrap:wrap;gap:8px">' +
    '<select id="savedRangeSelect" onchange="loadSavedRange()" style="flex:1;min-width:180px"></select>' +
    '<button class="btn secondary" onclick="deleteSavedRange()">Delete</button></div>' +
    '<div class="row" style="flex-wrap:wrap;gap:8px;margin-top:8px">' +
    '<input id="savedRangeName" placeholder="Range name (optional)" style="flex:1;min-width:160px">' +
    '<button class="btn secondary" onclick="saveCurrentRange()">Save current range</button></div>' +
    '<label>Site snapshot</label>' +
    '<div class="small muted">Save today\\'s devices, then compare on the next visit to see new, missing and changed devices.</div>' +
    '<div class="row" style="flex-wrap:wrap;gap:8px;margin-top:8px">' +
    '<button class="btn secondary" onclick="saveSiteSnapshot()">Save snapshot</button>' +
    '<button class="btn secondary" onclick="compareSiteSnapshot()">Compare with snapshot</button></div>' +
    '<div id="snapshotResult" class="small" style="margin-top:8px"></div>' +
""";
    }
    private static String js2() {
        return """
    '<label>Wake-on-LAN</label>' +
    '<div class="row" style="flex-wrap:wrap;gap:8px">' +
    '<input id="wolMac" placeholder="MAC e.g. AA:BB:CC:DD:EE:FF" style="flex:1;min-width:180px">' +
    '<input id="wolBroadcast" placeholder="Broadcast (optional)" style="flex:1;min-width:150px">' +
    '<button class="btn secondary" onclick="sendWakeOnLan()">Wake</button></div>' +
    '<label>Ping graph / traceroute</label>' +
    '<div class="row" style="flex-wrap:wrap;gap:8px">' +
    '<input id="pingHost" placeholder="Host or IP e.g. 192.168.1.1" style="flex:1;min-width:180px">' +
    '<button id="pingToggle" class="btn secondary" onclick="togglePingGraph()">Start ping graph</button>' +
    '<button class="btn secondary" onclick="runTraceroute()">Traceroute</button></div>' +
    '<canvas id="pingCanvas" style="width:100%;height:110px;margin-top:8px;background:#f8fafc;border-radius:8px"></canvas>' +
    '<div id="pingStats" class="small muted">Ping graph idle.</div>' +
    '<pre id="tracerouteResult" class="small" style="white-space:pre-wrap;background:#f8fafc;border-radius:8px;padding:8px;min-height:24px"></pre>' +
    '<label>RTSP stream</label>' +
    '<div class="small muted">Open a camera RTSP stream in an installed player such as VLC. In-app live view is planned for a later release.</div>' +
    '<div class="row" style="flex-wrap:wrap;gap:8px;margin-top:8px">' +
    '<input id="rtspUrl" placeholder="rtsp://user:pass@192.168.1.64:554/Streaming/Channels/101" style="flex:1;min-width:220px">' +
    '<button class="btn secondary" onclick="openRtspStream()">Open in player</button>' +
    '<button class="btn secondary" onclick="copyRtspStream()">Copy URL</button></div>' +
    '<div id="toolResult" class="small muted" style="margin-top:8px"></div>';
  page.appendChild(card);
  refreshSavedRanges();
}
function modelFromSerial(serial,model){model=String(model||'').trim();if(model&&!/^\\d+$/.test(model))return model;let m=String(serial||'').toUpperCase().match(/^([A-Z]{2,4}-[A-Z0-9]+(?:-[A-Z0-9]+)?)/);return m?m[1].replace(/(20\\d{2}(0[1-9]|1[0-2])([0-2]\\d|3[01])).*$/,'').replace(/([A-Z]\\d)\\d{6,}$/,'$1'):model}window.modelFromSerial=modelFromSerial;let _go=window.go;window.go=function(id){document.querySelectorAll('.page').forEach(p=>{let on=p.id==='page-'+id;p.classList.toggle('active',on);p.style.display=on?'block':'none'});let scan=document.getElementById('page-scanner');document.querySelectorAll('body > .card').forEach(c=>{if(scan&&/Scan tools|confidence/i.test(c.textContent))scan.appendChild(c)});if(_go&&_go!==window.go){try{_go(id)}catch(e){}}document.querySelectorAll('.page').forEach(p=>{let on=p.id==='page-'+id;p.classList.toggle('active',on);p.style.display=on?'block':'none'});window.scrollTo(0,0)};
initExtraFeatures();
/* AinV Solution scanner table v1.5.12.7: unified online-device table.
   Root-cause fix: scan() stored results in lexical let DEV, while the
   late render() override read window.DEV (never set) -> always 0/0.
   This module owns the table, syncs DEV/window.DEV/window.SCAN, merges
   IP-scan + SADP + ONVIF (dedupe IP/MAC/serial), parses real model from
   serial, auto-detects the DHCP network, one range area + one Scan
   button, brand tabs with counts, live search inside the brand. */
(function(){
'use strict';
function s(v){return v==null?'':String(v).trim();}
function esc(v){return s(v).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');}
function modelFromSerial(serial,model){
var m=s(model),ser=s(serial).toUpperCase();
if(m&&!/^[0-9]+$/.test(m))return m;
var p=ser.match(/(DS-[A-Z0-9]+(?:-[A-Z][0-9]*)?|IPC-[A-Z0-9-]+|DH-[A-Z0-9-]+|NVR[0-9]+[A-Z0-9-]*|XVR[0-9]+[A-Z0-9-]*|IPC[0-9]+[A-Z0-9-]*|UVC-[A-Z0-9-]+)/);
if(p)return p[1].replace(/-+$/,'');
return m;
}
function portsOf(d){var p=d.ports||d.open_ports||d.openPorts||'';if(Array.isArray(p))return p.map(Number).filter(Boolean);return s(p).split(/[^0-9]+/).map(Number).filter(Boolean);}
var OUI={hikvision:['44:19:b6','c0:56:e3','4c:bd:8f','a4:14:37','bc:ad:28','e0:ca:3c','f8:4d:fc','54:c4:15','d4:e8:53','24:28:fd','94:e1:ac','18:68:cb','28:57:be','44:47:cc','98:8b:0a','b4:a3:82','bc:ba:c2','c4:2f:90','fc:9f:fd','00:bc:99','04:03:12','08:3b:c1','10:12:fb','3c:1b:f8','08:54:11','08:a1:89','08:cc:81'],dahua:['3c:ef:8c','a0:bd:1d','4c:11:bf','e0:50:8b','90:02:a9','b4:4c:3b'],unv:['6c:f1:7e','48:ea:63','e4:24:6c'],zk:['00:17:61'],'Wisenet / Hanwha':['00:0e:8f','00:16:6c'],'CP Plus':['28:18:fd','5c:35:48','f0:f9:5d','f8:20:97']};
function brandOf(d){
var t=(s(d.brand)+' '+s(d.vendor)+' '+s(d.source)+' '+s(d.model)+' '+s(d.serial)+' '+s(d.hostname||d.name)+' '+s(d.type)+' '+s(d.manufacturer)+' '+s(d.title)+' '+s(d.httpTitle)+' '+s(d.banner)+' '+s(d.scopes)+' '+s(d.onvif)).toLowerCase();
var mac=s(d.mac).toLowerCase().replace(/-/g,':'),ports=portsOf(d);
if(mac.indexOf('00:0e:8f')===0||mac.indexOf('00:16:6c')===0||/wisenet|hanwha|samsung techwin|(^|[^a-z0-9])(snp|snd|snv|qnd|qnv|xnd|xnv|pnd|pnv|tnd|tnv|lnd|lnv|hrx|xrn|qrn|prn|wrn|spc|srd|shr|sdn|scd|scb|sco|scv|snb|snz|xnb|xnz|qnb|pnb|tnb)-?[a-z0-9]/.test(t)||(/samsung/.test(t)&&!/galaxy|phone|android|tablet/.test(t)))return 'Wisenet / Hanwha';if(['28:18:fd','5c:35:48','f0:f9:5d','f8:20:97'].some(function(p){return mac.indexOf(p)===0;})||/cp[ -]?plus|cpplus|aditya infotech|(^|[^a-z0-9])cp-[a-z][a-z0-9-]*/.test(t))return 'CP Plus';if(/hikvision|sadp|ds-|ids-|cs-/.test(t)||(ports.indexOf(8000)>=0&&(ports.indexOf(554)>=0||ports.indexOf(80)>=0)))return 'Hikvision';
if(/dahua|dh-|ipc-h|dhi-/.test(t)||ports.indexOf(37777)>=0)return 'Dahua';
if(/uniview|unv|uvc-|ipc[0-9]{3}/.test(t))return 'UNV';
if(/zkteco|zk|4370/.test(t)||ports.indexOf(4370)>=0)return 'ZK';
for(var b in OUI){for(var i=0;i<OUI[b].length;i++){if(mac.indexOf(OUI[b][i])===0)return b==='unv'?'UNV':(b==='zk'?'ZK':(b.indexOf(' ')>=0?b:b.charAt(0).toUpperCase()+b.slice(1)));}}
return 'Other';
}
function categoryOf(d){
var t=(s(d.model)+' '+s(d.hostname)+' '+s(d.title)+' '+s(d.scopes)+' '+s(d.deviceType)+' '+s(d.type)).toLowerCase().replace(/camera\\/nvr( \\(possible\\))?/g,'');
var ports=portsOf(d);
if(/nvr|network video recorder|ds-7[6-9]|ds-8[6-9]|ds-9[0-9]/.test(t))return 'NVR';
if(/dvr|xvr|digital video recorder|ds-7[0-3]/.test(t))return 'DVR/XVR';
if(/ipcamera|ip camera|ipc[-0-9]|ds-2c|ds-2d|ds-2p|cs-|camera/.test(t))return 'Camera (IPC)';
if(/zk|attendance|access/.test(t)||ports.indexOf(4370)>=0)return 'ZK attendance/access';
if(/router|gateway|switch/.test(t))return 'Router/Switch';
if(/mobile|iphone|android/.test(t))return 'Mobile';
if(/laptop|desktop|windows|macbook/.test(t))return 'Laptop/PC';
if(ports.indexOf(554)>=0||ports.indexOf(8000)>=0||ports.indexOf(37777)>=0)return 'Unknown type (Camera/NVR?)';
if(ports.indexOf(80)>=0||ports.indexOf(443)>=0)return 'Web device (unknown type)';
return 'Unknown device';
}
function norm(d,source){
if(!d||typeof d!=='object')return null;
var ip=s(d.ip||d.ipv4||d.address||d.host);if(!ip)return null;
var o={ip:ip,type:s(d.type||d.kind||d.device_type),hostname:s(d.hostname||d.name||d.host_name),model:'',serial:s(d.serial||d.serial_number||d.sn),mac:s(d.mac||d.mac_address),ports:portsOf(d),status:s(d.status)||'Online',source:s(d.source)||source||'scan',brand:s(d.brand||d.vendor||d.manufacturer),manufacturer:s(d.manufacturer),title:s(d.title||d.httpTitle),banner:s(d.banner),scopes:s(d.scopes),onvif:s(d.onvif),firmware:s(d.firmware),deviceType:s(d.deviceType||d.device_type)};
o.model=modelFromSerial(o.serial,d.model||d.device_model);
if(!o.type||/^camera\\/nvr( \\(possible\\))?$/i.test(o.type))o.type=categoryOf(o);
o.brand=brandOf(o);return o;
}
function keyOf(d){return [s(d.ip),s(d.mac).toLowerCase(),s(d.serial).toUpperCase()];}
function ipNum(ip){return s(ip).split('.').reduce(function(n,p){return n*256+(parseInt(p,10)||0);},0);}
function ipStr(n){return [24,16,8,0].map(function(sh){return Math.floor(n/Math.pow(2,sh))%256;}).join('.');}
function mergeDevices(lists){
var out=[],seen={};
(lists||[]).forEach(function(list){(list||[]).forEach(function(raw){
var d=norm(raw,raw&&raw.source);if(!d)return;
var keys=keyOf(d),hit=null;
for(var i=0;i<keys.length;i++){if(keys[i]&&seen[keys[i]]){hit=seen[keys[i]];break;}}
if(!hit){out.push(d);hit=d;}else{
['hostname','model','serial','mac','status','title','banner','scopes','manufacturer','firmware','deviceType'].forEach(function(f){if(!hit[f]||/^[0-9]+$/.test(hit[f]))hit[f]=d[f]||hit[f];});
if(d.type&&!/unknown|web device/i.test(d.type))hit.type=d.type;
d.ports.forEach(function(p){if(hit.ports.indexOf(p)<0)hit.ports.push(p);});
if(d.mac)hit.mac=d.mac;if(hit.source.indexOf(d.source)<0)hit.source+='+'+d.source;
hit.model=modelFromSerial(hit.serial,hit.model);if(!hit.type||/unknown|web device|^camera\\/nvr/i.test(hit.type))hit.type=categoryOf(hit);hit.brand=brandOf(hit);
}
keyOf(hit).forEach(function(k){if(k)seen[k]=hit;});
});});
out.sort(function(a,b){return ipNum(a.ip)-ipNum(b.ip);});return out;
}
function networkRange(ip,prefix){
var p=(prefix==null||prefix==='')?24:parseInt(prefix,10);if(isNaN(p)||p<8||p>30)p=24;
var n=ipNum(ip),mask=4294967296-Math.pow(2,32-p),net=Math.floor(n/Math.pow(2,32-p))*Math.pow(2,32-p);
var size=Math.pow(2,32-p),start=net+1,end=net+size-2;
if(size>1024){var base=Math.floor(n/256)*256;start=base+1;end=base+254;}
return {ip:ip,prefix:p,mask:ipStr(mask),network:ipStr(net)+'/'+p,gateway:ipStr(net+1),start:ipStr(start),end:ipStr(end)};
}
function filterDevices(list,brand,query){
var q=s(query).toLowerCase();
return (list||[]).filter(function(d){
if(brand&&brand!=='All'&&d.brand!==brand)return false;
if(!q)return true;
var hay=[d.ip,d.type,d.hostname,d.model,d.serial,d.mac,d.brand,d.ports.join(','),d.status].join(' ').toLowerCase();
return q.split(/ +/).every(function(w){return hay.indexOf(w)>=0;});
});
}
function ipNumV2(ip){var p=String(ip||'').split('.');if(p.length!==4)return -1;return ((+p[0])*16777216+(+p[1])*65536+(+p[2])*256+(+p[3]))>>>0;}function seedSelfGateway(net,start,end){
  var out=[];if(!net)return out;
  function inRange(ip){var a=ipNumV2(ip),b=ipNumV2(start),c=ipNumV2(end);return a!==null&&b!==null&&c!==null&&a>=Math.min(b,c)&&a<=Math.max(b,c);}
  if(net.gateway&&inRange(net.gateway))out.push({ip:net.gateway,hostname:'Gateway',ports:[],mac:'',online:true,note:'Gateway'});
  if(net.ip&&net.ip!==net.gateway&&inRange(net.ip))out.push({ip:net.ip,hostname:'This device',ports:[],mac:'',online:true,note:'This device'});
  return out;
}
function scanPayloadDevices(payload){
  if(!payload)return [];
  var list=Array.isArray(payload)?payload:(payload.devices||payload.results||[]);
  return list.map(function(d){return {ip:d.ip||d.address||'',hostname:d.hostname||d.name||'',type:d.type||'',brand:d.brand||'',model:d.model||'',serial:d.serial||'',ports:d.ports||d.open_ports||[],mac:d.mac||'',status:d.status||'Online',source:d.source||'scan',manufacturer:d.manufacturer||'',title:d.title||'',banner:d.banner||'',scopes:d.scopes||'',firmware:d.firmware||'',deviceType:d.deviceType||'',online:d.online!==false,note:d.note||''};}).filter(function(d){return d.ip;});
}
var api = {modelFromSerial:modelFromSerial,brandOf:brandOf,categoryOf:categoryOf,mergeDevices:mergeDevices,networkRange:networkRange,seedSelfGateway:seedSelfGateway,scanPayloadDevices:scanPayloadDevices,filterDevices:filterDevices,norm:norm};
if(typeof module!=='undefined'&&module.exports){module.exports=api;return;}
if(typeof document==='undefined')return;
var BRANDS=['All','Hikvision','Dahua','UNV','ZK','Wisenet / Hanwha','CP Plus','Other'];
var state={devices:[],brand:'All',query:'',sortKey:'ip',sortDir:1,free:[],freeOpen:false,nets:[],scanning:false};
var ROW_PAGE=80,rowLimit=ROW_PAGE,rowLimitKey=null;
function debounce(fn,ms){var t=null;return function(){var a=arguments,self=this;if(t)clearTimeout(t);t=setTimeout(function(){t=null;fn.apply(self,a);},ms||160);};}
window.__netvoraScanner=state;window.__netvoraScannerApi=api;
function $(id){return document.getElementById(id);}
function syncGlobals(){window.DEV=state.devices;window.SCAN=state.devices;window.FREE=state.free;try{DEV=state.devices;}catch(e){}try{FREE=state.free;}catch(e){}}
/* Scan persistence (2026-12-21): results must survive app close/reopen
   on laptop and phone. Verified write, restored on start. */
var SCAN_KEY='ainview_last_scan_v1';
function persistScan(){
  if(!state.devices.length)return false;
  try{
    var raw=JSON.stringify({at:new Date().toISOString(),devices:state.devices,free:state.free});
    localStorage.setItem(SCAN_KEY,raw);
    return localStorage.getItem(SCAN_KEY)===raw;
  }catch(e){return false;}
}
function restoreScan(){
  try{
    var o=JSON.parse(localStorage.getItem(SCAN_KEY)||'null');
    if(o&&Array.isArray(o.devices)&&o.devices.length){
      state.devices=mergeDevices([o.devices]);
      state.free=Array.isArray(o.free)?o.free:[];
      window.lastDiscoveryDevices=state.devices;
      syncGlobals();
      return o.at||'';
    }
  }catch(e){}
  return '';
}
window.__nvPersistScan=persistScan;window.__nvRestoreScan=restoreScan;
var SAVED_KEY='netvora_devices';
function savedListRaw(key){try{var a=JSON.parse(localStorage.getItem(key)||'[]');return Array.isArray(a)?a:[];}catch(e){return[];}}
function savedDeviceKey(d){return String((d&&(d.ip||d.host))||'').trim().toLowerCase();}
function asSavedDevice(x){if(typeof x==='string')return{id:'saved-'+x,ip:x,name:x,type:'Device',category:'Device',source:'scanner'};if(!x||typeof x!=='object')return null;var d=Object.assign({},x);d.ip=d.ip||d.host||'';if(!d.ip)return null;d.name=d.name||d.hostname||d.device||d.type||d.ip;d.type=d.type||d.category||'Device';d.category=d.category||d.type;if(!d.id)d.id='saved-'+d.ip;return d;}
function mergeSavedDevice(old,d){Object.keys(d).forEach(function(k){var v=d[k];if(v==null||v===''||(Array.isArray(v)&&!v.length))return;if(k==='brand'&&(old.brand==='Other'||!old.brand)){old.brand=v;return;}if(k==='model'&&String(v).length>String(old.model||'').length){old.model=v;return;}if(!old[k]||(Array.isArray(old[k])&&!old[k].length))old[k]=v;});return old;}
var savedCacheRaw=null,savedCacheList=null;
function readSavedDevices(){
var rawKey='';try{rawKey=(localStorage.getItem('netvoraSavedIps')||'')+'|'+(localStorage.getItem('netvora_saved')||'')+'|'+(localStorage.getItem(SAVED_KEY)||'')+'|'+((window.SAVED||[]).length)+'|'+(((window.SAVED||[])[0]||{}).ip||'')+'|'+(((window.SAVED||[])[(window.SAVED||[]).length-1]||{}).ip||'');}catch(e){}
if(savedCacheList&&rawKey===savedCacheRaw)return savedCacheList;
var out=[],seen={};['netvoraSavedIps','netvora_saved',SAVED_KEY].forEach(function(key){savedListRaw(key).forEach(function(x){var d=asSavedDevice(x);if(!d)return;var k=savedDeviceKey(d);if(seen[k])mergeSavedDevice(seen[k],d);else{seen[k]=d;out.push(d);}});});(window.SAVED||[]).forEach(function(x){var d=asSavedDevice(x);if(!d)return;var k=savedDeviceKey(d);if(seen[k])mergeSavedDevice(seen[k],d);else{seen[k]=d;out.push(d);}});
savedCacheRaw=rawKey;savedCacheList=out;return out;}
function refreshSavedLists(){try{if(typeof window.renderSavedDevices==='function')window.renderSavedDevices();}catch(e){}try{if(typeof window.renderSaved==='function')window.renderSaved();}catch(e){}try{if(typeof window.renderDevices==='function')window.renderDevices();}catch(e){}}
function writeSavedDevices(list){var clean=[],seen={};(list||[]).forEach(function(x){var d=asSavedDevice(x);if(!d)return;var k=savedDeviceKey(d);if(seen[k])mergeSavedDevice(seen[k],d);else{seen[k]=d;clean.push(d);}});try{localStorage.setItem(SAVED_KEY,JSON.stringify(clean));localStorage.setItem('netvora_saved','[]');localStorage.setItem('netvoraSavedIps','[]');}catch(e){}window.SAVED=clean;savedCacheRaw=null;savedCacheList=null;return clean;}
function migrateSavedDevices(){var list=writeSavedDevices(readSavedDevices());refreshSavedLists();return list;}
function writeSavedDevice(dev){var d=asSavedDevice(dev);if(!d)return readSavedDevices();var found=false;var list=readSavedDevices().map(function(x){if(savedDeviceKey(x)===savedDeviceKey(d)){found=true;return mergeSavedDevice(Object.assign({},x),d);}return x;});if(!found)list.push(d);writeSavedDevices(list);refreshSavedLists();return list;}
window.NetvoraSaved={key:SAVED_KEY,read:readSavedDevices,write:writeSavedDevice,migrate:migrateSavedDevices};
function savedSet(){var set={};readSavedDevices().forEach(function(d){if(d.ip)set[d.ip]=true;});if(Array.isArray(window.SAVED))window.SAVED.forEach(function(d){if(d&&d.ip)set[d.ip]=true;});return set;}
function counts(){var c={All:state.devices.length};BRANDS.slice(1).forEach(function(b){c[b]=0;});state.devices.forEach(function(d){c[d.brand]=(c[d.brand]||0)+1;});return c;}
var freeCacheKey='';
function renderFree(){
var freeEl=$('nvFreeIps');if(!freeEl)return;
var key=state.free.length+'|'+(state.freeOpen?1:0)+'|'+(state.free[0]||'')+'|'+(state.free[state.free.length-1]||'');
if(key===freeCacheKey&&freeEl.innerHTML)return;freeCacheKey=key;
if(!state.free.length){freeEl.innerHTML='';return;}
var head='<button type="button" id="nvFreeToggle" style="padding:8px 14px;border-radius:8px;border:1px solid #1f5c36;background:#12351f;color:#d1fae5;cursor:pointer;font-weight:700">Free IPs ('+state.free.length+') '+(state.freeOpen?'\\u25B2 Hide':'\\u25BC Show')+'</button>';
var body=state.freeOpen?('<div style="margin-top:8px;line-height:1.7;max-height:40vh;overflow:auto">'+state.free.slice(0,254).map(function(ip){return '<span style="background:#12351f;border:1px solid #1f5c36;border-radius:6px;padding:1px 6px;margin:1px;display:inline-block;font-size:12px">'+esc(ip)+'</span>';}).join('')+'</div>'):'';
freeEl.innerHTML=head+body;
var tg=$('nvFreeToggle');if(tg)tg.onclick=function(){state.freeOpen=!state.freeOpen;renderFree();};
}
function openDeviceIp(ip){if(!ip)return;var url='http://'+ip;try{if(window.Android&&typeof Android.openUrl==='function'){Android.openUrl(url);return;}}catch(e){}fetch('/api/open-device',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({ip:ip})}).then(function(r){return r.json();}).then(function(j){if(j&&j.ok)msg(ip+' opening in the browser: '+url);else window.open(url,'_blank');}).catch(function(){window.open(url,'_blank');});}
window.openDeviceIp=openDeviceIp;
function renderTable(){
var host=$('nvScanTable');if(!host)return;
var c=counts(),tabs=$('nvBrandTabs');
if(tabs)tabs.innerHTML=BRANDS.map(function(b){var label=b==='All'?'All / Total IP Scan':(b==='UNV'?'UNV (Uniview)':(b==='ZK'?'ZK / ZKTeco':(b==='Other'?'Other / Unknown':b)));return '<button type="button" data-brand="'+b+'" style="padding:7px 12px;border-radius:8px;border:1px solid #35507a;cursor:pointer;'+(state.brand===b?'background:#2563eb;color:#fff;font-weight:700;box-shadow:0 1px 4px rgba(37,99,235,.45);':'background:#eef4fb;color:#123c69;')+'">'+label+' ('+(c[b]||0)+')</button>';}).join(' ');
var rows=filterDevices(state.devices,state.brand,state.query).slice();
rows.sort(function(a,b){if(state.sortKey==='ip')return (ipNum(a.ip)-ipNum(b.ip))*state.sortDir;return String(a[state.sortKey]||'').localeCompare(String(b[state.sortKey]||''))*state.sortDir;});
var totalRows=rows.length;
var rKey=state.brand+'|'+state.query+'|'+state.sortKey+'|'+state.sortDir;
if(rowLimitKey!==rKey){rowLimitKey=rKey;rowLimit=ROW_PAGE;}
rows=rows.slice(0,rowLimit);
var moreHtml=totalRows>rows.length?('<div style="text-align:center;margin:10px 0">Showing '+rows.length+' of '+totalRows+
 '<br><button type="button" id="nvRowsMore" style="margin-top:8px;padding:10px 22px;border-radius:8px;border:0;background:#2563eb;color:#fff;cursor:pointer;font-weight:700">Show More</button></div>'):'';
var saved=savedSet();
var narrow=(window.innerWidth||1024)<760;
function saveBtn(d,idx){return '<label style="display:inline-flex;align-items:center;gap:4px;margin-right:6px"><input type="checkbox" data-select="'+idx+'" style="width:18px;height:18px"></label><button type="button" data-save="'+idx+'" '+(saved[d.ip]?'disabled':'')+' style="padding:8px 16px;border-radius:7px;border:0;cursor:pointer;background:'+(saved[d.ip]?'#14532d':'#2563eb')+';color:#fff;font-weight:700">'+(saved[d.ip]?'Saved':'Save')+'</button>';}
function ipLink(d){return '<a href="http://'+esc(d.ip)+'" data-open-ip="'+esc(d.ip)+'" title="Open in browser: http://'+esc(d.ip)+'" style="color:#0b5ed7;font-weight:700;text-decoration:underline;word-break:break-all">'+esc(d.ip)+'</a>';}
var head='<div style="margin:10px 0"><b>Online devices ('+totalRows+' / '+state.devices.length+')</b>'+(state.free.length?' &nbsp; '+state.free.length+' IPs free':'')+'</div>'
 +(state.devices.length?'<div style="display:flex;gap:8px;flex-wrap:wrap;margin:8px 0">'
  +'<button type="button" id="nvSaveSelected" style="padding:10px 16px;border-radius:8px;border:0;background:#2563eb;color:#fff;cursor:pointer;font-weight:700">Save Selected</button>'
  +'<button type="button" id="nvSaveAllShown" style="padding:10px 16px;border-radius:8px;border:0;background:#0e7490;color:#fff;cursor:pointer;font-weight:700">Save All Shown</button>'
  +'<button type="button" id="nvSaveSiteData" style="padding:10px 16px;border-radius:8px;border:0;background:#15803d;color:#fff;cursor:pointer;font-weight:700">Save Site Data</button></div>':'');
if(narrow){
 var cards=rows.map(function(d){
  var idx=state.devices.indexOf(d);
  function row(k,v){return '<div style="display:flex;gap:8px;padding:4px 0;border-top:1px solid #e2e8f0"><div style="min-width:92px;color:#475569;font-weight:700;font-size:13px">'+k+'</div><div style="flex:1;word-break:break-word">'+v+'</div></div>';}
  return '<div class="nvScanCard" style="background:#ffffff;color:#111827;border:1px solid #22385c;border-radius:12px;padding:12px;margin:0 0 10px;box-sizing:border-box;width:100%">'
   +'<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap"><div style="font-size:17px">'+ipLink(d)+'</div>'+saveBtn(d,idx)+'</div>'
   +row('Brand',esc(d.brand))
   +row('Model',d.model?esc(d.model):'<span style="color:#b45309">Model not found (try SADP/ONVIF)</span>')
   +row('Serial',d.serial?esc(d.serial):'<span style="color:#b45309">Serial not found</span>')
   +row('MAC',esc(d.mac||'—'))
   +row('Type',esc(d.type||'—'))
   +(d.hostname?row('Hostname',esc(d.hostname)):'')
   +row('Ports',esc(d.ports.join(', ')||'—'))
   +row('Status','<span style="color:#15803d;font-weight:700">'+esc(d.status)+'</span>')
   +'</div>';
 }).join('');
 host.innerHTML=head+(cards||'<div style="padding:14px">No devices'+(state.query?' match this search in '+esc(state.brand):' yet - press Scan')+'</div>')+moreHtml;
}else{
 var thead=['ip:IP','brand:Brand','model:Model','serial:Serial Number','mac:MAC Address','type:Type','hostname:Hostname','ports:Ports','status:Status'].map(function(h){var p=h.split(':');return '<th data-sort="'+p[0]+'" style="text-align:left;padding:9px 8px;cursor:pointer;white-space:nowrap;color:#ffffff;font-weight:700;font-size:13px;letter-spacing:.02em">'+p[1]+(state.sortKey===p[0]?(state.sortDir>0?' ^':' v'):'')+'</th>';}).join('')+'<th style="padding:9px 8px;color:#ffffff;font-weight:700">Save</th>';
 var body=rows.map(function(d,rowIdx){var idx=state.devices.indexOf(d);return '<tr style="border-top:1px solid #d7e3ef;background:'+(rowIdx%2?'#f2f7fc':'#ffffff')+'"><td style="padding:8px;white-space:nowrap">'+ipLink(d)+'</td><td style="padding:7px 8px">'+esc(d.brand)+'</td><td style="padding:7px 8px">'+(d.model?esc(d.model):'<span style="color:#b45309">— Model not found (try SADP/ONVIF)</span>')+'</td><td style="padding:7px 8px">'+(d.serial?esc(d.serial):'<span style="color:#b45309">— Serial not found</span>')+'</td><td style="padding:7px 8px;white-space:nowrap">'+esc(d.mac)+'</td><td style="padding:7px 8px">'+esc(d.type)+'</td><td style="padding:7px 8px">'+esc(d.hostname)+'</td><td style="padding:7px 8px">'+esc(d.ports.join(', '))+'</td><td style="padding:7px 8px;color:#4ade80">'+esc(d.status)+'</td><td style="padding:7px 8px">'+saveBtn(d,idx)+'</td></tr>';}).join('');
 host.innerHTML=head+'<div style="overflow:auto;max-height:65vh;border:1px solid #22385c;border-radius:10px"><table style="border-collapse:collapse;width:100%;font-size:14px"><thead><tr style="background:#12233f">'+thead+'</tr></thead><tbody>'+(body||'<tr><td colspan="10" style="padding:14px">No devices'+(state.query?' match this search in '+esc(state.brand):' yet - press Scan')+'</td></tr>')+'</tbody></table></div>'+moreHtml;
}
var rowsMore=$('nvRowsMore');if(rowsMore)rowsMore.onclick=function(){rowLimit+=ROW_PAGE;renderTable();};
host.querySelectorAll('[data-save]').forEach(function(btn){btn.onclick=function(){saveRow(parseInt(btn.getAttribute('data-save'),10),btn);};});
var ssBtn=$('nvSaveSelected');if(ssBtn)ssBtn.onclick=function(){
  var picked=[];host.querySelectorAll('[data-select]').forEach(function(cb){if(cb.checked)picked.push(state.devices[parseInt(cb.getAttribute('data-select'),10)]);});
  if(!picked.length){msg('Tick the devices first, then tap Save Selected.');return;}
  picked.forEach(function(d){if(d)writeSavedDevice(d);});
  msg(picked.length+' device(s) saved in Saved Devices.');renderTable();};
var saBtn=$('nvSaveAllShown');if(saBtn)saBtn.onclick=function(){
  rows.forEach(function(d){writeSavedDevice(d);});
  msg(rows.length+' device(s) saved in Saved Devices.');renderTable();};
var siteBtn=$('nvSaveSiteData');if(siteBtn)siteBtn.onclick=function(){saveScanAsSite();};
host.querySelectorAll('[data-open-ip]').forEach(function(a){a.onclick=function(ev){ev.preventDefault();openDeviceIp(a.getAttribute('data-open-ip'));};});
host.querySelectorAll('[data-sort]').forEach(function(th){th.onclick=function(){var k=th.getAttribute('data-sort');if(state.sortKey===k)state.sortDir*=-1;else{state.sortKey=k;state.sortDir=1;}renderTable();};});
renderFree();
updateHomeCounts();
if(tabs)tabs.querySelectorAll('[data-brand]').forEach(function(btn){btn.onclick=function(){state.brand=btn.getAttribute('data-brand');renderTable();};});
}
function updateHomeCounts(){var t=$('nvHomeTotal'),sv=$('nvHomeSaved');if(t)t.textContent=state.devices.length;if(sv)sv.textContent=readSavedDevices().length;}
var LAST_SITE_KEY='ainview_last_site_name';
function lastSiteName(){try{return localStorage.getItem(LAST_SITE_KEY)||'';}catch(e){return '';}}
function rememberSiteName(name){try{if(name)localStorage.setItem(LAST_SITE_KEY,name);}catch(e){}}

/* In-app dialog (never the native JavaScript prompt). */
function ainvDialog(title,fields,okLabel,onOk,onCancel){
  var old=$('ainvDlg');if(old)old.remove();
  var wrap=document.createElement('div');wrap.id='ainvDlg';
  wrap.setAttribute('style','position:fixed;inset:0;background:rgba(2,10,20,.72);z-index:99999;display:flex;align-items:center;justify-content:center;padding:18px;box-sizing:border-box');
  var box=document.createElement('div');
  box.setAttribute('style','background:#0b2239;color:#eaf4ff;border:1px solid #1f4d3a;border-radius:16px;padding:18px;width:100%;max-width:420px;box-sizing:border-box;font-family:inherit');
  var h='<div style="font-size:18px;font-weight:800;margin-bottom:12px">'+title+'</div>';
  fields.forEach(function(f,i){
    h+='<label style="display:block;font-size:13px;font-weight:700;color:#f5c542;margin:10px 0 5px">'+f.label+'</label>'
      +'<input id="ainvDlgF'+i+'" value="'+String(f.value||'').replace(/"/g,'&quot;')+'" placeholder="'+(f.placeholder||'')+'" '
      +'style="width:100%;box-sizing:border-box;padding:12px;border-radius:10px;border:1px solid #29506e;background:#07182b;color:#fff;font-size:16px">';
  });
  h+='<div style="display:flex;gap:10px;margin-top:16px">'
    +'<button type="button" id="ainvDlgCancel" style="flex:1;padding:13px;border-radius:10px;border:1px solid #29506e;background:#12314d;color:#fff;font-weight:700">Cancel</button>'
    +'<button type="button" id="ainvDlgOk" style="flex:1;padding:13px;border-radius:10px;border:0;background:#1e9e6a;color:#fff;font-weight:800">'+okLabel+'</button></div>';
  box.innerHTML=h;wrap.appendChild(box);document.body.appendChild(wrap);
  function close(){wrap.remove();}
  $('ainvDlgCancel').onclick=function(){close();if(onCancel)onCancel();};
  wrap.onclick=function(ev){if(ev.target===wrap){close();if(onCancel)onCancel();}};
  $('ainvDlgOk').onclick=function(){
    var vals=fields.map(function(f,i){return $('ainvDlgF'+i).value.trim();});
    close();onOk(vals);};
  var first=$('ainvDlgF0');if(first)first.focus();
}
function siteNameInput(){var n=$('nvSiteName');return n?n.value.trim():'';}
function saveScanAsSite(name,silent,idfLocIn){
  if(!state.devices.length){if(!silent)msg('Scan first, then Save Site Data.');return false;}
  name=(name||siteNameInput()||'').trim();
  if(!name&&!silent){
    ainvDialog('Save Site Data',[
      {label:'Site name',value:lastSiteName()||'',placeholder:'e.g. Site A'},
      {label:'IDF location (optional)',value:'',placeholder:'e.g. IDF-1, 4th Floor'}],
      'Save Site Data',function(vals){
        if(!vals[0]){msg('Site name is needed to save site data.');return;}
        try{localStorage.removeItem('ainv_site_ask_declined');}catch(e){}
        saveScanAsSite(vals[0],true,vals[1]);
      },function(){
        try{localStorage.setItem('ainv_site_ask_declined','1');}catch(e){}
        msg('Site not saved. Tap Save Site Data when you want to save it.');
      });
    return false;
  }
  if(!name)return false;
  var entries=state.devices.map(function(d,i){
    return {nvr:'Scan',channel:String(i+1),status:d.status||'Online',ip:d.ip,
      name:d.hostname||'',model:d.model||'',serial:d.serial||'',mac:d.mac||'',brand:d.brand||''};});
  try{
    var all={};try{all=JSON.parse(localStorage.getItem('ainview_nvr_sites_v1')||'{}');}catch(e){all={};}
    if(!all||typeof all!=='object')all={};
    /* match existing site case-insensitively so "Site A" / "site a" merge */
    var key=Object.keys(all).filter(function(k){return k.toLowerCase()===name.toLowerCase();})[0]||name;
    var prev=all[key]||{};
    var byIp={};entries.forEach(function(e){byIp[e.ip]=e;});
    /* collect entries stay; scan fills their missing serial/model/MAC */
    var kept=(prev.entries||[]).filter(function(e){return e.nvr!=='Scan';}).map(function(e){
      var sc=byIp[e.ip];if(!sc)return e;
      var c=Object.assign({},e);
      ['serial','model','mac','brand'].forEach(function(k){if(!c[k]&&sc[k])c[k]=sc[k];});
      if(!c.name&&sc.name)c.name=sc.name;
      return c;});
    var idfs=Array.isArray(prev.idfs)?prev.idfs:[];
    if(idfLocIn&&!idfs.length){
      var idfLoc=idfLocIn;
      if(idfLoc&&idfLoc.trim()){
        var m=idfLoc.trim().match(/^(IDF[- ]?\\d+|MDF[- ]?\\d*)[\\s,\\-:]*(.*)$/i);
        idfs=[{name:m?m[1].toUpperCase().replace(' ','-'):'IDF-1',
          location:m&&m[2]?m[2]:idfLoc.trim(),switchModel:'',switchIp:'',
          ports:'',uplink:'',notes:''}];
      }
    }
    all[key]={name:key,location:prev.location||'',notes:prev.notes||'',idfs:idfs,
      source:prev.source||'scan',collectPending:!!prev.collectPending,
      vaultDevices:prev.vaultDevices||[],savedAt:new Date().toISOString(),
      entries:kept.concat(entries.filter(function(e){
        return !kept.some(function(k){return k.ip===e.ip;});})),
      manualScan:prev.manualScan||null,
      scanDone:true,simulated:false,importedName:prev.importedName||('Scan: '+key),
      lastSnapshot:prev.lastSnapshot||null,lastDiff:prev.lastDiff||null,
      snapshots:prev.snapshots||{}};
    var raw=JSON.stringify(all);
    localStorage.setItem('ainview_nvr_sites_v1',raw);
    if(localStorage.getItem('ainview_nvr_sites_v1')!==raw)throw new Error('storage full');
    rememberSiteName(key);
    var inp=$('nvSiteName');if(inp&&!inp.value.trim())inp.value=key;
    persistScan();
    msg('Site auto-saved: '+key+' ('+all[key].entries.length+' entries, Site Portal). Search "'+key+'" in Site Portal after refresh.');
    return true;
  }catch(e){msg('Site could NOT be saved: device storage is full. Delete old saved sites and try again.');return false;}
}
function autoSaveScan(){
  /* After every scan/discovery: save to the remembered site without
     asking again; first time, ask once (default = last site). */
  if(!state.devices.length)return false;
  var name=siteNameInput()||lastSiteName();
  if(name)return saveScanAsSite(name,true);
  var declined=false;try{declined=localStorage.getItem('ainv_site_ask_declined')==='1';}catch(e){}
  if(declined)return false;
  return saveScanAsSite('',false);
}
window.__nvAutoSaveScan=autoSaveScan;
window.__nvSaveScanAsSite=saveScanAsSite;
function exportCsv(){var rows=[['IP','Brand','Model','Serial Number','MAC Address','Type','Hostname','Ports','Status']];filterDevices(state.devices,state.brand,state.query).forEach(function(d){rows.push([d.ip,d.brand,d.model,d.serial,d.mac,d.type,d.hostname,d.ports.join(' '),d.status]);});var csv=rows.map(function(r){return r.map(function(c){return '"'+String(c==null?'':c).replace(/"/g,'""')+'"';}).join(',');}).join(String.fromCharCode(10));if(window.ainvSaveDownload){ainvSaveDownload('netvora-devices.csv',csv,'text/csv').then(function(r){msg(r.ok?('Exported '+(rows.length-1)+' device(s) to Downloads/'+r.name):r.message);});return;}var a=document.createElement('a');a.href=URL.createObjectURL(new Blob([csv],{type:'text/csv'}));a.download='netvora-devices.csv';a.click();msg('Exported '+ (rows.length-1) +' device(s) to netvora-devices.csv');}
function manualAdd(){
  ainvDialog('Add Device',[
    {label:'Device IP',value:'',placeholder:'e.g. 192.168.1.64'},
    {label:'Device name (optional)',value:'',placeholder:'Hostname'}],
    'Add Device',function(vals){
      var ip=vals[0];
      if(!/^\\d+\\.\\d+\\.\\d+\\.\\d+$/.test(ip)){msg('Enter a valid IP.');return;}
      setDevices([{ip:ip,hostname:vals[1]||'',type:'Device',source:'manual',status:'Manual'}],null);
      msg(ip+' added to the list. Use the Save button to save it in Saved Devices.');
    });
}
function saveRow(idx,btn){
var d=state.devices[idx];if(!d)return;syncGlobals();
var done=function(){writeSavedDevice(d);renderTable();};
if(typeof window.saveDevice==='function'){try{var r=window.saveDevice(idx,'scan',btn);if(r&&r.then)r.then(done);else setTimeout(done,300);return;}catch(e){}}
fetch('/api/devices',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(d)}).then(done).catch(done);
}
function setDevices(list,free){state.devices=mergeDevices([state.devices,list||[]]);if(free)state.free=free;syncGlobals();persistScan();renderTable();}
function msg(t){var el=$('nvScanMsg');if(el)el.textContent=t;}
function applyNet(net){
if(!net||!net.ip)return;
var r=networkRange(net.ip,net.prefix),info=$('nvNetInfo');
if(info)info.textContent='Your device IP: '+net.ip+'  |  Network: '+(net.network||r.network)+'  |  Mask: '+(net.mask||r.mask)+(net.gateway?'  |  Gateway: '+net.gateway:'')+(net.name?'  |  Interface: '+net.name:'');
[['nvStart',net.start||r.start],['nvEnd',net.end||r.end],['sip',net.start||r.start],['eip',net.end||r.end],['cidr',net.network||r.network],['scanStart',net.start||r.start],['scanEnd',net.end||r.end]].forEach(function(p){var el=$(p[0]);if(el)el.value=p[1];});
}
function detectNetwork(){
function ifaceRank(ip){var p=String(ip||'').split('.').map(Number);if(p[0]===192&&p[1]===168)return 0;if(p[0]===10)return 1;if(p[0]===172&&p[1]>=16&&p[1]<=31)return 2;if(p[0]===100&&p[1]>=64&&p[1]<=127)return 9;return 5;}
var done=function(data){var nets=((data&&data.interfaces)||[]).slice().sort(function(a,b){return ifaceRank(a.ip)-ifaceRank(b.ip);});state.nets=nets;var sel=$('nvIface');var prev=state.selectedNet&&state.selectedNet.ip;var chosen=nets.filter(function(n){return n.ip===prev;})[0]||nets[0];state.selectedNet=chosen;if(sel&&nets.length>1){sel.style.display='';sel.innerHTML=nets.map(function(n,i){return '<option value="'+i+'">'+esc(n.name||'Interface')+' - '+esc(n.ip)+' ('+esc(n.network||'')+')</option>';}).join('');sel.value=String(Math.max(0,nets.indexOf(chosen)));sel.onchange=function(){state.selectedNet=nets[parseInt(sel.value,10)];applyNet(state.selectedNet);};}applyNet(chosen);};
try{if(window.Android&&typeof Android.networkInfo==='function'){done(JSON.parse(Android.networkInfo()));return;}}catch(e){}
try{if(window.Bridge&&typeof Bridge.networkInfo==='function'){done(JSON.parse(Bridge.networkInfo()));return;}}catch(e){}
fetch('/api/network').then(function(r){return r.json();}).then(done).catch(function(){var v=($('sip')&&$('sip').value)||($('scanStart')&&$('scanStart').value)||'';if(v)applyNet({ip:v,prefix:24});});
}
function runScan(){
  if(state.scanning)return;
  var mode=state.mode||'current';
  if(mode==='current'&&state.selectedNet){var cn=state.selectedNet;if($('nvStart'))$('nvStart').value=cn.start||$('nvStart').value;if($('nvEnd'))$('nvEnd').value=cn.end||$('nvEnd').value;}
  var start=($('nvStart')||{}).value||'',end=($('nvEnd')||{}).value||'';
  if(!start||!end){msg('Set Start and End IP first (tap Auto-detect).');return;}
  if($('sip'))$('sip').value=start;if($('eip'))$('eip').value=end;if($('scanStart'))$('scanStart').value=start;if($('scanEnd'))$('scanEnd').value=end;
  state.scanning=true;state.freeOpen=false;freeCacheKey='';var sb=$('nvScanBtn');if(sb){sb.disabled=true;sb.textContent='Scanning\\u2026';}state.devices=seedSelfGateway(state.selectedNet,start,end);
  state.free=[];renderTable();
  msg('Scanning '+start+' - '+end+' …');
  var settled=false;
  function finish(found,note){
    if(settled)return;settled=true;state.scanning=false;var b2=$('nvScanBtn');if(b2){b2.disabled=false;b2.textContent='Scan';}
    var online=state.devices.filter(function(d){return d.online!==false;}).length;
    msg((note||('Scan complete: '+online+' device(s) online.'))+(persistScan()?' Saved for next time.':''));autoSaveScan();
    renderTable();syncGlobals();
  }
  window.__nvScanFinish=finish;window.scanProgress=function(done,total,found){msg('Scanning… '+done+'/'+total+' checked, '+found+' found');};
  window.scanError=function(m){if(window.__nvScanWatchdog)clearTimeout(window.__nvScanWatchdog);msg('Scan failed: '+m);};
  window.scanDone=function(found,total){state.scanning=false;var b=$('nvScanBtn');if(b)b.disabled=false;if(window.__nvScanWatchdog)clearTimeout(window.__nvScanWatchdog);finish(found);};
  var watchdog=setTimeout(function(){
    if(!settled)finish(0,'Scan timed out with no result from the scanner service. Check Wi-Fi connection and try again.');
  },120000);
  window.__nvScanWatchdog=watchdog;
  fetch('/api/discover').then(function(r){return r.json();}).then(function(j){
    setDevices(scanPayloadDevices(j),true);renderTable();
  }).catch(function(){});
  if(window.Android&&typeof Android.scanRange==='function'){
    try{Android.scanRange(start, end, 350);}
    catch(e){clearTimeout(watchdog);finish(0,'Native scanner failed to start: '+e.message);}
    return;
  }
  fetch('/api/scan',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({start:start,end:end})})
    .then(function(r){if(!r.ok)throw new Error('HTTP '+r.status);return r.json();})
    .then(function(j){
      clearTimeout(watchdog);
      setDevices(scanPayloadDevices(j),true);
      if(j&&Array.isArray(j.free_ips))state.free=j.free_ips;else if(j&&Array.isArray(j.free_ips))state.free=j.free_ips;else if(j&&Array.isArray(j.free))state.free=j.free;
      finish(state.devices.length);
    })
    .catch(function(e){clearTimeout(watchdog);finish(0,'Desktop scan failed: '+e.message);});
}
function hideOld(){
  var panel=$('nvScanner');
  if(panel&&panel.parentElement){Array.prototype.forEach.call(panel.parentElement.children,function(ch){if(ch!==panel&&ch.id!=='netvoraScanTools')ch.style.display='none';});}
  var ids=['sip','eip','scanTimeout','scanResults','scanStatus','scanBtn','scanStart','scanEnd'];
  ids.forEach(function(id){var n=$(id);if(n){n.style.display='none';}});
  document.querySelectorAll('button').forEach(function(b){
    if(b.closest&&b.closest('#nvScanner'))return;
    var oc=b.getAttribute('onclick')||'';
    if(oc.indexOf('doScan')>=0||oc.indexOf('scanRange')>=0)b.style.display='none';
  });
  document.querySelectorAll('h1,h2,h3,h4').forEach(function(h){
    if(h.closest&&h.closest('#nvScanner'))return;
    if((h.textContent||'').trim()==='IP Scanner'){
      var card=h.closest?h.closest('section,.card,.nv-card,div'):null;
      if(card&&!card.querySelector('#nvScanner'))card.style.display='none';
      h.style.display='none';
    }
  });
  ['sip','eip','scanStart','scanEnd'].forEach(function(id){
    var n=$(id);if(!n)return;
    var card=n.closest?n.closest('section,.card,.nv-card'):null;
    if(card&&!card.querySelector('#nvScanner'))card.style.display='none';
    var lab=n.closest?n.closest('label'):null;if(lab)lab.style.display='none';
  });
}
function buildHomeTiles(){try{document.querySelectorAll('section.page,section.tabpage').forEach(function(s){var p=s.parentNode;while(p&&p!==document.body){if(p.classList&&(p.classList.contains('page')||p.classList.contains('tabpage'))){p.parentNode.appendChild(s);break;}p=p.parentNode;}});}catch(e){}
  if(document.getElementById('nvHome'))return;
  var home=document.getElementById('page-home')||document.getElementById('page-dashboard')||document.getElementById('home');
  if(!home)return;
  var groups=[
    ['Device',[['IP Scanner',['scanner'],'#0b7a55','M12 3v3M12 18v3M3 12h3M18 12h3M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6z'],['SADP / ONVIF',['sadp','onvif','discover'],'#2563eb','M4 8h16v9H4zM12 10a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5z'],['Saved Devices',['devices','saved'],'#7c3aed','M5 4h14v16H5zM8 8h8M8 12h8M8 16h5'],['Batch IP Plan',['batch','ipplan','plan'],'#db2787','M4 5h16M4 12h16M4 19h16M8 3v4M16 10v4M11 17v4']]],
    ['Site',[['Site Vault',['vault'],'#b45309','M6 11V8a6 6 0 1 1 12 0v3M5 11h14v10H5zM12 15v3'],['Site Portal',['nvrcompare'],'#0891b2','M6 3h13v18H6zM9 7h7M9 11h7'],['NVR Camera Passwords',['passwords','nvr','cameras'],'#dc2626','M14 10a4 4 0 1 0-4 4l-6 6v3h3v-3h3v-3l2-2'],['Device Reset',['reset'],'#475569','M4 12a8 8 0 1 1 3 6M4 20v-5h5']]],
    ['Tools',[['Calculator',['calculator','calc','tools'],'#0f766e','M6 3h12v18H6zM9 7h6M9 12h.01M12 12h.01M15 12h.01M9 16h.01M12 16h.01M15 16h.01'],['Ping / Traceroute',['ping','traceroute','tools'],'#4f46e5','M3 12h4l2-6 4 12 2-6h6'],['Wake-on-LAN',['wol','wake','tools'],'#ea580c','M12 3v8M6 6a8 8 0 1 0 12 0'],['Check Update',['update'],'#15803d','M12 4v11M7 11l5 5 5-5M5 21h14']]]
  ];
  var html='<style>#nvHome{max-width:980px;margin:0 auto;padding:6px 2px 18px}.nv-home-group{background:#0d2138;border:1px solid #1e3a5f;color:#e8eefc;border-radius:16px;padding:14px 12px 8px;margin:0 0 14px;box-shadow:0 2px 10px rgba(0,0,0,.35)}.nv-home-group h3{margin:0 0 12px 4px;font-size:15px;color:#f2f7ff}.nv-home-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:8px}.nv-home-tile{border:0;background:none;cursor:pointer;display:flex;flex-direction:column;align-items:center;gap:7px;padding:8px 2px;border-radius:12px;font:inherit}.nv-home-tile:active{background:#17365e}.nv-home-ic{width:52px;height:52px;border-radius:15px;display:flex;align-items:center;justify-content:center}.nv-home-ic svg{width:27px;height:27px;fill:none;stroke:#fff;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}.nv-home-lb{font-size:11.5px;line-height:1.25;color:#dbe7f7;text-align:center}</style>';
  groups.forEach(function(g){
    var tiles='';
    g[1].forEach(function(tile){
      var target=null,tabId=null;
      var tabMap={scanner:'scanTab',sadp:'scanTab',devices:'savedTab',saved:'savedTab',batch:'batchTab',vault:'vaultTab',nvrcompare:'nvrCompareTab',passwords:'nvrTab',reset:'resetTab',calculator:'calcTab',update:'updateTab'};
      tile[1].forEach(function(c){if(!target&&document.getElementById('page-'+c))target=c;});
      if(!target)tile[1].forEach(function(c){if(!tabId&&tabMap[c]&&document.getElementById(tabMap[c]))tabId=tabMap[c];});
      if(tile[0]==='Check Update'&&!target&&!tabId&&typeof window.checkUpdate==='function')target='__update';
      if(!target&&!tabId)return;
      var act=target==='__update'?'checkUpdate()':(target?"go('"+target+"')":"tab('"+tabId+"',document.querySelector('[data-tab="+tabId+"]'))");
      if(tile[0]==='Site Portal')act+=";setTimeout(function(){if(window.__ainvOpenPortal)window.__ainvOpenPortal();},60)";
      tiles+='<button class="nv-home-tile" onclick="'+act+'"><span class="nv-home-ic" style="background:'+tile[2]+'"><svg viewBox="0 0 24 24"><path d="'+tile[3]+'"/></svg></span><span class="nv-home-lb">'+tile[0]+'</span></button>';
    });
    if(tiles)html+='<div class="nv-home-group"><h3>'+g[0]+'</h3><div class="nv-home-grid">'+tiles+'</div></div>';
  });
  if(html.indexOf('nv-home-tile')<0)return;
  var scanAct=document.getElementById('page-scanner')?"go('scanner')":"tab('scanTab',document.querySelector('[data-tab=scanTab]'))";
  var summary='<div class="nv-home-group"><h3>Device Management</h3><div style="display:flex;gap:18px;align-items:center;flex-wrap:wrap;padding:2px 4px 10px"><div>Total Devices<br><b id="nvHomeTotal" style="font-size:26px">0</b></div><div>Saved Devices<br><b id="nvHomeSaved" style="font-size:26px">0</b></div><button type="button" onclick="'+scanAct+'" style="padding:11px 26px;border-radius:9px;border:0;background:#2563eb;color:#fff;font-weight:700;cursor:pointer">Search / Scan</button></div></div>';
  var wrap=document.createElement('div');wrap.id='nvHome';wrap.innerHTML=summary+html;
  home.insertBefore(wrap,home.firstChild);
  Array.prototype.forEach.call(home.children,function(ch){if(ch!==wrap)ch.style.display='none';});
  updateHomeCounts();
}
function init(){
if($('nvScanner'))return;
var anchor=$('sip')||$('scanStart')||$('scanOut')||$('scanResults');if(!anchor)return;
var section=anchor.closest('section')||anchor.closest('[id^="page-"]')||anchor.parentElement;
var panel=document.createElement('div');panel.id='nvScanner';panel.className='card';
panel.innerHTML='<h3>Device Management - IP Scanner</h3><div id="nvNetInfo" style="margin:8px 0;color:#93c5fd">Detecting your network...</div><div style="display:flex;gap:6px;flex-wrap:wrap;margin:8px 0"><button type="button" id="nvModeCurrent" style="padding:8px 14px;border-radius:8px;border:1px solid #35507a;background:#2563eb;color:#fff;cursor:pointer">Current Subnet</button><button type="button" id="nvModeRange" style="padding:8px 14px;border-radius:8px;border:1px solid #35507a;background:#12233f;color:#dbeafe;cursor:pointer">Specified Range</button></div><div id="nvModeNote" style="margin:4px 0 8px;padding:8px 12px;border-radius:8px;background:#e8f4ec;color:#14532d;font-size:14px">Current Subnet: your network range was detected automatically (Start/End are locked).</div><div style="display:flex;gap:8px;flex-wrap:wrap;align-items:end"><label>Interface<br><select id="nvIface" style="display:none;padding:9px;border-radius:8px"></select></label><label>Start IP<br><input id="nvStart" style="padding:9px;border-radius:8px"></label><label>End IP<br><input id="nvEnd" style="padding:9px;border-radius:8px"></label><button type="button" id="nvScanBtn" style="padding:10px 22px;border-radius:8px;border:0;background:#2563eb;color:#fff;cursor:pointer;font-weight:700">Scan</button><button type="button" id="nvDiscoverBtn" style="padding:10px 16px;border-radius:8px;border:0;background:#0e7490;color:#fff;cursor:pointer">Discover SADP / ONVIF</button><button type="button" id="nvManualBtn" style="padding:10px 16px;border-radius:8px;border:0;background:#475569;color:#fff;cursor:pointer">Manually Add</button><button type="button" id="nvExportBtn" style="padding:10px 16px;border-radius:8px;border:0;background:#15803d;color:#fff;cursor:pointer">Export CSV</button></div><div id="nvScanMsg" style="margin:10px 0"></div><div id="nvBrandTabs" style="display:flex;gap:6px;flex-wrap:wrap;margin:10px 0"></div><input id="nvSearch" placeholder="Search by IP / MAC / serial / model / hostname" style="width:100%;padding:10px;border-radius:8px;margin-bottom:6px"><div id="nvScanTable"></div><div id="nvFreeIps" style="margin-top:14px"></div><div id="nvDiscoveryOut" style="margin-top:10px"></div>';
if(section&&section.firstChild)section.insertBefore(panel,section.firstChild);else anchor.parentElement.insertBefore(panel,anchor);
$('nvScanBtn').onclick=runScan;var _sn=$('nvSiteName');if(_sn){_sn.value=lastSiteName();_sn.onchange=function(){rememberSiteName(_sn.value.trim());};}
state.mode='current';
function setMode(m){state.mode=m;var c=$('nvModeCurrent'),r=$('nvModeRange');if(c){c.style.background=m==='current'?'#2563eb':'#12233f';c.style.color=m==='current'?'#fff':'#dbeafe';c.style.fontWeight=m==='current'?'700':'400';c.setAttribute('aria-pressed',m==='current'?'true':'false');}if(r){r.style.background=m==='range'?'#2563eb':'#12233f';r.style.color=m==='range'?'#fff':'#dbeafe';r.style.fontWeight=m==='range'?'700':'400';r.setAttribute('aria-pressed',m==='range'?'true':'false');}var dis=(m==='current');['nvStart','nvEnd'].forEach(function(id){var el=$(id);if(el){el.disabled=dis;el.readOnly=dis;el.style.background=dis?'#e5e7eb':'#ffffff';el.style.color=dis?'#475569':'#111827';el.style.opacity=dis?'0.75':'1';}});var note=$('nvModeNote');if(note){note.textContent=dis?'Current Subnet: your network range was detected automatically (Start/End are locked).':'Specified Range: enter the Start IP and End IP yourself, then press Scan.';note.style.background=dis?'#e8f4ec':'#fff7e6';note.style.color=dis?'#14532d':'#7c4a03';}if(m==='current')detectNetwork();}
if($('nvModeCurrent'))$('nvModeCurrent').onclick=function(){setMode('current');};
if($('nvModeRange'))$('nvModeRange').onclick=function(){setMode('range');};
if($('nvExportBtn'))$('nvExportBtn').onclick=exportCsv;
if($('nvManualBtn'))$('nvManualBtn').onclick=manualAdd;
if($('nvDiscoverBtn'))$('nvDiscoverBtn').onclick=function(){msg('Sending SADP / ONVIF discovery probes...');fetch('/api/discover').then(function(r){return r.json();}).then(function(j){setDevices(scanPayloadDevices(j),null);msg((j&&j.message)||'Discovery complete: '+state.devices.length+' device(s) in the table.');autoSaveScan();}).catch(function(e){msg('Discovery failed: '+e.message);});};
var scanSearchRender=debounce(renderTable,160);
$('nvSearch').addEventListener('input',function(){state.query=this.value;var old=$('search');if(old)old.value=this.value;scanSearchRender();});
hideOld();buildHomeTiles();setMode('current');
var existing=[];
try{if(typeof DEV!=='undefined'&&Array.isArray(DEV))existing=existing.concat(DEV);}catch(e){}
if(Array.isArray(window.DEV))existing=existing.concat(window.DEV);
if(Array.isArray(window.SCAN))existing=existing.concat(window.SCAN);
if(Array.isArray(window.scanResultsData))existing=existing.concat(window.scanResultsData);
var restoredAt=restoreScan();
setDevices(existing,null);
if(state.devices.length)msg('Last scan restored: '+state.devices.length+' device(s)'+(restoredAt?' ('+String(restoredAt).slice(0,16).replace('T',' ')+')':'')+'. Scan again for fresh results.');
window.render=renderTable;window.doScan=runScan;window.doScanRange=runScan;window.startScan=runScan;
window.discover=function(){msg('SADP / ONVIF discovery runs with Scan and merges into the table.');};
window.addScanResult=function(ip,ports,hostname,mac){setDevices([{ip:ip,ports:ports,hostname:hostname,mac:mac,source:'scan'}],null);msg(state.devices.length+' devices online');};
window.scanDone=function(){state.scanning=false;persistScan();msg(state.devices.length+' devices online, '+state.free.length+' IPs free. Saved for next time.');renderTable();autoSaveScan();};
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',function(){setTimeout(function(){migrateSavedDevices();init();},50);});
else setTimeout(function(){migrateSavedDevices();init();},50);
})();

/* AinV Solution v1.5.12.26 Brand/Model/Serial/MAC scan table */

""";
    }
    private static String js3() {
        return "";
    }
    public static String js() {
        return js1() + js2() + js3();
    }
}
