"""Original Netvora network tools for the desktop app.

Provides Wake-on-LAN, ping timing and traceroute helpers plus the extra
scanner JavaScript (CSV export, saved IP ranges, device-type confidence
reasons, site snapshot compare, offline MAC vendors, ping graph and an
RTSP helper) injected into the desktop page by app.py.
"""
import platform
import re
import shutil
import socket
import subprocess

_HOST_RE = re.compile(r"^[A-Za-z0-9._-]{1,253}$")


def ping_ms(host):
    """Return one ping round-trip time in ms, or -1 for no reply."""
    host = str(host or "").strip()
    if not _HOST_RE.match(host):
        return -1
    if platform.system().lower().startswith("win"):
        cmd = ["ping", "-n", "1", "-w", "1000", host]
    else:
        cmd = ["ping", "-c", "1", "-W", "1", host]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=4).stdout
    except Exception:
        return -1
    match = re.search(r"time[=<]([0-9.]+)\s*ms", out or "")
    return float(match.group(1)) if match else -1


def traceroute_lines(host):
    """Return traceroute output lines for host (max 20 hops)."""
    host = str(host or "").strip()
    if not _HOST_RE.match(host):
        return ["Enter a valid host or IP."]
    if platform.system().lower().startswith("win"):
        cmd = ["tracert", "-d", "-h", "20", "-w", "1000", host]
    elif shutil.which("traceroute"):
        cmd = ["traceroute", "-n", "-m", "20", "-w", "1", host]
    elif shutil.which("tracepath"):
        cmd = ["tracepath", "-n", "-m", "20", host]
    else:
        return ["Traceroute is not available on this system."]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        text = (result.stdout or "") + (result.stderr or "")
    except subprocess.TimeoutExpired as exc:
        text = (exc.stdout or b"").decode(errors="ignore") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        text += "\nTraceroute timed out."
    except Exception as exc:
        return ["Traceroute failed: %s" % exc]
    lines = [line.rstrip() for line in text.splitlines() if line.strip()]
    return lines[:40] or ["No route found."]


def wake_on_lan(mac, broadcast=""):
    """Send a Wake-on-LAN magic packet; returns a JSON-ready dict."""
    hex_mac = re.sub(r"[^0-9A-Fa-f]", "", str(mac or ""))
    if len(hex_mac) != 12:
        return {"message": "Wake-on-LAN failed: enter a valid MAC address."}
    target = str(broadcast or "").strip() or "255.255.255.255"
    packet = bytes.fromhex("ff" * 6 + hex_mac * 16)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            for port in (9, 7):
                sock.sendto(packet, (target, port))
    except Exception as exc:
        return {"message": "Wake-on-LAN failed: %s" % exc}
    return {"message": "Wake-on-LAN magic packet sent to %s via %s (ports 9 and 7)." % (mac, target)}


EXTRA_JS = r'''
window.lastDiscoveryDevices = window.lastDiscoveryDevices || [];
var netvoraPingTimer = null;
var netvoraPingValues = [];
function netvoraEl(id) { return document.getElementById(id); }
function netvoraMacHex(mac) { return String(mac || '').replace(/[^0-9A-Fa-f]/g, '').toUpperCase(); }
function netvoraRandomizedMac(mac) {
  var hex = netvoraMacHex(mac);
  return hex.length >= 2 && (parseInt(hex.substring(0, 2), 16) & 2) !== 0;
}
function vendorGuess(hostname, mac) {
  var h = String(hostname || '').toLowerCase();
  var oui = netvoraMacHex(mac).substring(0, 6);
  var map = {'4419B6':'Hikvision','C056E3':'Hikvision','54C415':'Hikvision','BCAD28':'Hikvision','3CEF8C':'Dahua','9002A9':'Dahua','A0BD1D':'Dahua','00408C':'Axis','ACCC8E':'Axis','001C27':'Uniview','000E8F':'Hanwha','001A07':'Vivotek','001B63':'Apple','3C0754':'Apple','F01898':'Apple','001247':'Samsung','5C3C27':'Samsung','8C7712':'Samsung','640980':'Xiaomi','7811DC':'Xiaomi','00E0FC':'Huawei','4846FB':'Huawei','50C7BF':'TP-Link','54A703':'TP-Link','001A2F':'Cisco','00260B':'Cisco','00156D':'Ubiquiti','0418D6':'Ubiquiti','4C5E0C':'MikroTik','6C3B6B':'MikroTik','001B21':'Intel','001E10':'Dell','001B78':'HP','001E65':'Lenovo','001E8C':'Asus','00146C':'Netgear','001D0F':'D-Link','0017C5':'ZKTeco','001132':'Synology','245EBE':'QNAP','B827EB':'Raspberry Pi','DCA632':'Raspberry Pi','001A11':'Google','001F3B':'Amazon','240AC4':'Espressif','001E73':'Zyxel'};
  if (map[oui]) return map[oui];
  if (h.indexOf('hik') >= 0 || h.indexOf('nvr') >= 0 || h.indexOf('dvr') >= 0) return 'Hikvision / CCTV';
  if (h.indexOf('dahua') >= 0) return 'Dahua';
  if (h.indexOf('iphone') >= 0 || h.indexOf('ipad') >= 0) return 'Apple';
  if (h.indexOf('galaxy') >= 0 || h.indexOf('samsung') >= 0) return 'Samsung';
  if (h.indexOf('android') >= 0) return 'Android';
  if (netvoraRandomizedMac(mac)) return 'Private/randomized MAC';
  return '';
}
function classifyDetailed(ip, hostname, ports, mac) {
  var h = String(hostname || '').toLowerCase();
  var p = Array.isArray(ports) ? ports.join(',') : String(ports || '');
  var vendor = vendorGuess(hostname, mac);
  function has(port) { return (',' + p.replace(/ /g, '') + ',').indexOf(',' + port + ',') >= 0; }
  if (has(554)) return {confidence:'High', reason:'RTSP port 554 is open, which cameras/NVRs use for video streams'};
  if (has(37777) || has(34567) || has(8899)) return {confidence:'High', reason:'CCTV service port (' + p + ') is open, typical of Dahua/XM cameras and DVRs'};
  if (vendor === 'Hikvision' || vendor === 'Dahua' || vendor === 'Axis' || vendor === 'Uniview' || vendor === 'Hanwha') return {confidence:'High', reason:'MAC vendor is ' + vendor + ', a CCTV manufacturer'};
  if (h.indexOf('hik') >= 0 || h.indexOf('dahua') >= 0 || h.indexOf('camera') >= 0 || h.indexOf('ipc') >= 0 || h.indexOf('nvr') >= 0 || h.indexOf('dvr') >= 0) return {confidence:'High', reason:'Hostname "' + hostname + '" names a camera/recorder'};
  if (has(8291)) return {confidence:'High', reason:'MikroTik WinBox port 8291 is open'};
  if (vendor === 'MikroTik' || vendor === 'Ubiquiti' || vendor === 'Cisco') return {confidence:'High', reason:'MAC vendor is ' + vendor + ', a network-equipment maker'};
  if (h.indexOf('router') >= 0 || h.indexOf('gateway') >= 0 || h.indexOf('mikrotik') >= 0 || h.indexOf('tplink') >= 0) return {confidence:'High', reason:'Hostname "' + hostname + '" names a router/gateway'};
  if (has(4370)) return {confidence:'High', reason:'ZK attendance/access port 4370 is open'};
  if (has(62078)) return {confidence:'High', reason:'Apple mobile sync port 62078 is open (iPhone/iPad)'};
  if (h.indexOf('iphone') >= 0 || h.indexOf('android') >= 0 || h.indexOf('galaxy') >= 0 || h.indexOf('pixel') >= 0 || h.indexOf('phone') >= 0) return {confidence:'High', reason:'Hostname "' + hostname + '" names a mobile phone'};
  if (has(5555)) return {confidence:'Medium', reason:'Port 5555 is open, often Android debug/media services'};
  if (has(53) && (has(80) || has(443))) return {confidence:'Medium', reason:'DNS (53) plus web admin ports are open, typical of a router'};
  if (has(3389)) return {confidence:'High', reason:'Windows Remote Desktop port 3389 is open'};
  if (has(22) || has(445)) return {confidence:'Medium', reason:'SSH/SMB ports (' + p + ') are open, typical of a computer or NAS'};
  if (has(161)) return {confidence:'Medium', reason:'SNMP port 161 is open, typical of managed network equipment'};
  if (has(8000) || has(8080)) return {confidence:'Medium', reason:'Web/service port ' + p + ' is open; cameras and NVRs often expose a web interface here'};
  if (has(80) || has(443)) return {confidence:'Low', reason:'Only a web interface (' + p + ') answered, which many device types have'};
  if (netvoraRandomizedMac(mac)) return {confidence:'Low', reason:'Private/randomized MAC address and no identifying ports; phones commonly do this for privacy'};
  if (vendor) return {confidence:'Low', reason:'MAC vendor is ' + vendor + ', but no identifying ports answered'};
  return {confidence:'Low', reason:'Device replied to ping only; no identifying ports, hostname or MAC vendor'};
}
function netvoraAllDevices() {
  var rows = [];
  (typeof DEV !== 'undefined' ? DEV : []).forEach(function(r) {
    var ports = Array.isArray(r.open_ports) ? r.open_ports.join(', ') : (r.open_ports || r.ports || '');
    var detail = classifyDetailed(r.ip, r.hostname, ports, r.mac);
    rows.push({source:'IP scan', ip:r.ip || '', name:r.hostname || '', category:r.type || r.category || '', confidence:detail.confidence, reason:detail.reason, ports:ports, mac:r.mac || '', vendor:r.vendor || vendorGuess(r.hostname, r.mac), model:r.model || '', serial:r.serial || '', firmware:r.firmware || ''});
  });
  var discovered = (typeof discoveryDevices !== 'undefined' && discoveryDevices.length) ? discoveryDevices : (window.lastDiscoveryDevices || []);
  discovered.forEach(function(d) {
    rows.push({source:d.source || 'Discovery', ip:d.ip || '', name:d.name || '', category:'Camera / NVR', confidence:'High', reason:'Replied directly to ' + (d.source || 'SADP/ONVIF') + ' discovery probe', ports:'', mac:d.mac || '', vendor:vendorGuess(d.name, d.mac), model:d.model || '', serial:d.serial || '', firmware:d.firmware || ''});
  });
  return rows;
}
function exportScanCsv() {
  var rows = netvoraAllDevices();
  if (!rows.length) { alert('Nothing to export yet. Run an IP scan or discovery first.'); return; }
  var cols = ['source','ip','name','category','confidence','reason','ports','mac','vendor','model','serial','firmware'];
  function cell(v) { return '"' + String(v == null ? '' : v).replace(/"/g, '""') + '"'; }
  var csv = cols.join(',') + '\n';
  rows.forEach(function(r) { csv += cols.map(function(c) { return cell(r[c]); }).join(',') + '\n'; });
  var now = new Date();
  var filename = 'netvora-scan-' + now.getFullYear() + '-' + String(now.getMonth() + 1).padStart(2, '0') + '-' + String(now.getDate()).padStart(2, '0') + '.csv';
  var a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([csv], {type:'text/csv'}));
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  setTimeout(function() { URL.revokeObjectURL(a.href); a.remove(); }, 500);
}
function netvoraLoadRanges() { try { return JSON.parse(localStorage.getItem('netvora_saved_ranges') || '[]'); } catch (e) { return []; } }
function refreshSavedRanges() {
  var select = netvoraEl('savedRangeSelect');
  if (!select) return;
  select.innerHTML = '<option value="">Saved IP ranges...</option>' + netvoraLoadRanges().map(function(r, i) {
    return '<option value="' + i + '">' + esc(r.name) + ' (' + esc(r.start) + ' - ' + esc(r.end) + ')</option>';
  }).join('');
}
function saveCurrentRange() {
  var start = netvoraEl('sip').value.trim(), end = netvoraEl('eip').value.trim();
  if (!start || !end) { alert('Enter a Start IP and End IP first.'); return; }
  var name = netvoraEl('savedRangeName').value.trim() || (start + ' - ' + end);
  var ranges = netvoraLoadRanges().filter(function(r) { return !(r.start === start && r.end === end); });
  ranges.unshift({name:name, start:start, end:end});
  localStorage.setItem('netvora_saved_ranges', JSON.stringify(ranges.slice(0, 30)));
  netvoraEl('savedRangeName').value = '';
  refreshSavedRanges();
  alert('Saved range: ' + name);
}
function loadSavedRange() {
  var ranges = netvoraLoadRanges(), index = parseInt(netvoraEl('savedRangeSelect').value, 10);
  if (isNaN(index) || !ranges[index]) return;
  netvoraEl('sip').value = ranges[index].start;
  netvoraEl('eip').value = ranges[index].end;
}
function deleteSavedRange() {
  var ranges = netvoraLoadRanges(), index = parseInt(netvoraEl('savedRangeSelect').value, 10);
  if (isNaN(index) || !ranges[index]) { alert('Choose a saved range first.'); return; }
  ranges.splice(index, 1);
  localStorage.setItem('netvora_saved_ranges', JSON.stringify(ranges));
  refreshSavedRanges();
}
function netvoraSnapshotDevices() {
  var byKey = {};
  netvoraAllDevices().forEach(function(r) {
    var key = netvoraMacHex(r.mac) || r.ip;
    if (key && !byKey[key]) byKey[key] = r;
  });
  return Object.keys(byKey).map(function(k) { return byKey[k]; });
}
function saveSiteSnapshot() {
  var devices = netvoraSnapshotDevices();
  if (!devices.length) { alert('Nothing to save yet. Run a scan or discovery first.'); return; }
  var snapshot = {time:new Date().toISOString(), devices:devices};
  localStorage.setItem('netvora_site_snapshot', JSON.stringify(snapshot));
  netvoraEl('snapshotResult').innerHTML = 'Snapshot saved: ' + devices.length + ' device(s) at ' + esc(new Date(snapshot.time).toLocaleString()) + '. Next visit, scan again and tap Compare.';
}
function compareSiteSnapshot() {
  var raw = localStorage.getItem('netvora_site_snapshot');
  if (!raw) { alert('No snapshot saved yet. Scan, then tap Save snapshot.'); return; }
  var previous = JSON.parse(raw), current = netvoraSnapshotDevices();
  if (!current.length) { alert('Run a scan or discovery first, then compare.'); return; }
  function keyOf(d) { return netvoraMacHex(d.mac) || d.ip; }
  var prevByKey = {}, curByKey = {};
  (previous.devices || []).forEach(function(d) { prevByKey[keyOf(d)] = d; });
  current.forEach(function(d) { curByKey[keyOf(d)] = d; });
  var added = [], missing = [], changed = [];
  current.forEach(function(d) {
    var old = prevByKey[keyOf(d)];
    if (!old) added.push(d);
    else if (old.ip !== d.ip || (old.ports || '') !== (d.ports || '') || (old.category || '') !== (d.category || '')) changed.push({old:old, now:d});
  });
  (previous.devices || []).forEach(function(d) { if (!curByKey[keyOf(d)]) missing.push(d); });
  function line(d) { return '<div>' + esc(d.ip) + ' - ' + esc(d.category || d.model || 'Device') + (d.mac ? ' - ' + esc(d.mac) : '') + (d.vendor ? ' (' + esc(d.vendor) + ')' : '') + '</div>'; }
  var html = '<b>Snapshot compare</b> previous ' + esc(new Date(previous.time).toLocaleString()) + ' (' + (previous.devices || []).length + ') vs current (' + current.length + ')';
  html += '<div style="margin-top:6px"><b>New (' + added.length + ')</b></div>' + (added.length ? added.map(line).join('') : '<div>None</div>');
  html += '<div style="margin-top:6px"><b>Missing (' + missing.length + ')</b></div>' + (missing.length ? missing.map(line).join('') : '<div>None</div>');
  html += '<div style="margin-top:6px"><b>Changed (' + changed.length + ')</b></div>' + (changed.length ? changed.map(function(c) { return '<div>' + esc(c.old.ip) + ' -&gt; ' + esc(c.now.ip) + ' - ' + esc(c.now.category || '') + ' - ports ' + esc(c.old.ports || '-') + ' -&gt; ' + esc(c.now.ports || '-') + '</div>'; }).join('') : '<div>None</div>');
  netvoraEl('snapshotResult').innerHTML = html;
}
function refreshConfidenceList() {
  var box = netvoraEl('confidenceList');
  if (!box) return;
  var rows = netvoraAllDevices();
  box.innerHTML = rows.length ? rows.map(function(r) {
    return '<div><b>' + esc(r.ip) + '</b> ' + esc(r.category) + ' - Confidence: ' + esc(r.confidence) + ' - ' + esc(r.reason) + (r.vendor ? ' - Vendor: ' + esc(r.vendor) : '') + '</div>';
  }).join('') : 'Run a scan or discovery to see why each device was classified.';
}
function onToolResult(kind, message) { var box = netvoraEl('toolResult'); if (box) box.textContent = message; }
function sendWakeOnLan() {
  var mac = netvoraEl('wolMac').value.trim(), broadcast = netvoraEl('wolBroadcast').value.trim();
  if (!mac) { alert('Enter the device MAC address.'); return; }
  fetch('/api/wol', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({mac:mac, broadcast:broadcast})})
    .then(function(r) { return r.json(); })
    .then(function(d) { onToolResult('wol', d.message || 'Wake-on-LAN sent.'); })
    .catch(function(e) { onToolResult('wol', 'Wake-on-LAN failed: ' + e); });
}
function togglePingGraph() {
  if (netvoraPingTimer) { clearInterval(netvoraPingTimer); netvoraPingTimer = null; netvoraEl('pingToggle').textContent = 'Start ping graph'; return; }
  var host = netvoraEl('pingHost').value.trim();
  if (!host) { alert('Enter a host or IP to ping.'); return; }
  netvoraPingValues = [];
  netvoraEl('pingToggle').textContent = 'Stop ping graph';
  function tick() {
    fetch('/api/ping?host=' + encodeURIComponent(host))
      .then(function(r) { return r.json(); })
      .then(function(d) { onPingResult(d.ms, host); })
      .catch(function() { onPingResult(-1, host); });
  }
  tick();
  netvoraPingTimer = setInterval(tick, 1000);
}
function onPingResult(ms, host) {
  netvoraPingValues.push(ms);
  if (netvoraPingValues.length > 60) netvoraPingValues.shift();
  var ok = netvoraPingValues.filter(function(v) { return v >= 0; });
  var loss = netvoraPingValues.length ? Math.round(100 * (netvoraPingValues.length - ok.length) / netvoraPingValues.length) : 0;
  netvoraEl('pingStats').textContent = host + ': ' + (ok.length ? 'last ' + (ms >= 0 ? ms.toFixed(1) + ' ms' : 'timeout') + ' - min ' + Math.min.apply(null, ok).toFixed(1) + ' - avg ' + (ok.reduce(function(a, b) { return a + b; }, 0) / ok.length).toFixed(1) + ' - max ' + Math.max.apply(null, ok).toFixed(1) + ' ms - loss ' + loss + '%' : 'no replies yet - loss ' + loss + '%');
  drawPingGraph();
}
function drawPingGraph() {
  var canvas = netvoraEl('pingCanvas');
  if (!canvas || !canvas.getContext) return;
  var width = canvas.clientWidth || 320;
  canvas.width = width; canvas.height = 110;
  var ctx = canvas.getContext('2d');
  ctx.clearRect(0, 0, width, 110);
  ctx.strokeStyle = '#cbd5e1'; ctx.beginPath(); ctx.moveTo(0, 100); ctx.lineTo(width, 100); ctx.stroke();
  var ok = netvoraPingValues.filter(function(v) { return v >= 0; });
  var max = Math.max(50, ok.length ? Math.max.apply(null, ok) : 50);
  ctx.strokeStyle = '#0f766e'; ctx.lineWidth = 2; ctx.beginPath();
  var started = false;
  netvoraPingValues.forEach(function(v, i) {
    var x = netvoraPingValues.length <= 1 ? 0 : i * (width - 4) / (netvoraPingValues.length - 1) + 2;
    if (v < 0) { ctx.fillStyle = '#dc2626'; ctx.fillRect(x - 2, 96, 4, 8); started = false; return; }
    var y = 100 - (v / max) * 90;
    if (!started) { ctx.moveTo(x, y); started = true; } else ctx.lineTo(x, y);
  });
  ctx.stroke();
  ctx.fillStyle = '#64748b'; ctx.font = '11px sans-serif'; ctx.fillText(max.toFixed(0) + ' ms', 4, 12);
}
function runTraceroute() {
  var host = netvoraEl('pingHost').value.trim();
  if (!host) { alert('Enter a host or IP first (same field as ping).'); return; }
  netvoraEl('tracerouteResult').textContent = 'Traceroute to ' + host + '...';
  fetch('/api/traceroute?host=' + encodeURIComponent(host))
    .then(function(r) { return r.json(); })
    .then(function(d) { netvoraEl('tracerouteResult').textContent = (d.lines || []).join('\n') || d.message || 'No route found.'; })
    .catch(function(e) { netvoraEl('tracerouteResult').textContent = 'Traceroute failed: ' + e; });
}
function openRtspStream() {
  var url = netvoraEl('rtspUrl').value.trim();
  if (!url) { alert('Enter an rtsp:// stream URL.'); return; }
  onToolResult('rtsp', 'Desktop browsers cannot play RTSP directly. Copy the URL into VLC (Media > Open Network Stream). In-app RTSP live view is planned for a later release.');
}
function copyRtspStream() {
  var url = netvoraEl('rtspUrl').value.trim();
  if (!url) { alert('Enter an rtsp:// stream URL.'); return; }
  if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(url).then(function() { onToolResult('rtsp', 'RTSP URL copied.'); });
  else { netvoraEl('rtspUrl').select(); document.execCommand('copy'); onToolResult('rtsp', 'RTSP URL copied.'); }
}
function initExtraFeatures() {
  if (netvoraEl('netvoraExtraTools')) return;
  var anchor = netvoraEl('sip');
  if (!anchor) return;
  var card = document.createElement('div');
  card.className = 'card';
  card.id = 'netvoraExtraTools';
  card.innerHTML =
    '<h3>Scan tools</h3>' +
    '<div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:10px"><button class="btn" onclick="exportScanCsv()">Export CSV</button><button class="btn secondary" onclick="refreshConfidenceList()">Refresh confidence reasons</button></div>' +
    '<div id="confidenceList" style="margin-top:8px;font-size:13px">Run a scan or discovery to see why each device was classified.</div>' +
    '<label>Saved IP ranges</label>' +
    '<div style="display:flex;flex-wrap:wrap;gap:8px"><select id="savedRangeSelect" onchange="loadSavedRange()" style="flex:1;min-width:180px"></select><button class="btn secondary" onclick="deleteSavedRange()">Delete</button></div>' +
    '<div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:8px"><input id="savedRangeName" placeholder="Range name (optional)" style="flex:1;min-width:160px"><button class="btn secondary" onclick="saveCurrentRange()">Save current range</button></div>' +
    '<label>Site snapshot</label>' +
    '<div style="font-size:13px">Save today\'s devices, then compare on the next visit to see new, missing and changed devices.</div>' +
    '<div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:8px"><button class="btn secondary" onclick="saveSiteSnapshot()">Save snapshot</button><button class="btn secondary" onclick="compareSiteSnapshot()">Compare with snapshot</button></div>' +
    '<div id="snapshotResult" style="margin-top:8px;font-size:13px"></div>' +
    '<label>Wake-on-LAN</label>' +
    '<div style="display:flex;flex-wrap:wrap;gap:8px"><input id="wolMac" placeholder="MAC e.g. AA:BB:CC:DD:EE:FF" style="flex:1;min-width:180px"><input id="wolBroadcast" placeholder="Broadcast (optional)" style="flex:1;min-width:150px"><button class="btn secondary" onclick="sendWakeOnLan()">Wake</button></div>' +
    '<label>Ping graph / traceroute</label>' +
    '<div style="display:flex;flex-wrap:wrap;gap:8px"><input id="pingHost" placeholder="Host or IP e.g. 192.168.1.1" style="flex:1;min-width:180px"><button id="pingToggle" class="btn secondary" onclick="togglePingGraph()">Start ping graph</button><button class="btn secondary" onclick="runTraceroute()">Traceroute</button></div>' +
    '<canvas id="pingCanvas" style="width:100%;height:110px;margin-top:8px;background:#f8fafc;border-radius:8px"></canvas>' +
    '<div id="pingStats" style="font-size:13px">Ping graph idle.</div>' +
    '<pre id="tracerouteResult" style="white-space:pre-wrap;background:#f8fafc;border-radius:8px;padding:8px;min-height:24px"></pre>' +
    '<label>RTSP stream</label>' +
    '<div style="font-size:13px">Copy a camera RTSP URL into VLC. In-app live view is planned for a later release.</div>' +
    '<div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:8px"><input id="rtspUrl" placeholder="rtsp://user:pass@192.168.1.64:554/Streaming/Channels/101" style="flex:1;min-width:220px"><button class="btn secondary" onclick="openRtspStream()">Open in player</button><button class="btn secondary" onclick="copyRtspStream()">Copy URL</button></div>' +
    '<div id="toolResult" style="margin-top:8px;font-size:13px"></div>';
  var host = anchor.closest ? (anchor.closest('.card') || anchor.parentNode) : anchor.parentNode;
  if (host && host.parentNode) {(document.getElementById('scanTab')||host).appendChild(card);card.id='netvoraScanTools';}
  else document.body.appendChild(card);
  refreshSavedRanges();
  setInterval(refreshConfidenceList, 3000);
}
initExtraFeatures();
'''
