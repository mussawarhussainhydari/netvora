package com.netvora.app;

/**
 * Extra scanner tools injected into the existing WebView page.
 * Original code written for Netvora: CSV export, saved IP ranges,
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

    public static String js() {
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
    '000E8F':'Hanwha','00166C':'Hanwha',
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

/* Why Netvora thinks a device is a camera, router, mobile, etc. */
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
    '<div class="small muted">Background scan keeps running when Netvora is minimized. Results are saved and restored when you return.</div>' +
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
""";
    }
}
