"""Original AinV Solution network tools for the desktop app.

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
# No console-window popups on Windows for ping/tracert/ipconfig.
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if platform.system().lower().startswith("win") else 0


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
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=4, creationflags=NO_WINDOW).stdout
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
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60, creationflags=NO_WINDOW)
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
  var map = {'4419B6':'Hikvision','C056E3':'Hikvision','54C415':'Hikvision','BCAD28':'Hikvision','3CEF8C':'Dahua','9002A9':'Dahua','A0BD1D':'Dahua','00408C':'Axis','ACCC8E':'Axis','001C27':'Uniview','000E8F':'Wisenet / Hanwha','00166C':'Wisenet / Hanwha','2818FD':'CP Plus','5C3548':'CP Plus','F0F95D':'CP Plus','F82097':'CP Plus','001A07':'Vivotek','001B63':'Apple','3C0754':'Apple','F01898':'Apple','001247':'Samsung','5C3C27':'Samsung','8C7712':'Samsung','640980':'Xiaomi','7811DC':'Xiaomi','00E0FC':'Huawei','4846FB':'Huawei','50C7BF':'TP-Link','54A703':'TP-Link','001A2F':'Cisco','00260B':'Cisco','00156D':'Ubiquiti','0418D6':'Ubiquiti','4C5E0C':'MikroTik','6C3B6B':'MikroTik','001B21':'Intel','001E10':'Dell','001B78':'HP','001E65':'Lenovo','001E8C':'Asus','00146C':'Netgear','001D0F':'D-Link','0017C5':'ZKTeco','001132':'Synology','245EBE':'QNAP','B827EB':'Raspberry Pi','DCA632':'Raspberry Pi','001A11':'Google','001F3B':'Amazon','240AC4':'Espressif','001E73':'Zyxel'};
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
var t=(s(d.model)+' '+s(d.hostname)+' '+s(d.title)+' '+s(d.scopes)+' '+s(d.deviceType)+' '+s(d.type)).toLowerCase().replace(/camera\/nvr( \(possible\))?/g,'');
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
if(!o.type||/^camera\/nvr( \(possible\))?$/i.test(o.type))o.type=categoryOf(o);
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
hit.model=modelFromSerial(hit.serial,hit.model);if(!hit.type||/unknown|web device|^camera\/nvr/i.test(hit.type))hit.type=categoryOf(hit);hit.brand=brandOf(hit);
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
var head='<button type="button" id="nvFreeToggle" style="padding:8px 14px;border-radius:8px;border:1px solid #1f5c36;background:#12351f;color:#d1fae5;cursor:pointer;font-weight:700">Free IPs ('+state.free.length+') '+(state.freeOpen?'\u25B2 Hide':'\u25BC Show')+'</button>';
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
        var m=idfLoc.trim().match(/^(IDF[- ]?\d+|MDF[- ]?\d*)[\s,\-:]*(.*)$/i);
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
      if(!/^\d+\.\d+\.\d+\.\d+$/.test(ip)){msg('Enter a valid IP.');return;}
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
  state.scanning=true;state.freeOpen=false;freeCacheKey='';var sb=$('nvScanBtn');if(sb){sb.disabled=true;sb.textContent='Scanning\u2026';}state.devices=seedSelfGateway(state.selectedNet,start,end);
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

/* AinV Solution Bandwidth / Load v1.5.12.21 (original code).
   Per-camera Mbps (measured only when the device actually answers with
   encoder config; otherwise a clearly labelled ESTIMATE), selected-camera
   total, NVR incoming total, switch uplink load vs capacity, switch model
   capacity from a built-in database, and online spec search ONLY after the
   user taps OK in the permission box (only the model string is sent).
   Credentials are typed by the user in the app, sent only to the device
   itself, never saved. */
(function(){
'use strict';
function s(v){return v==null?'':String(v).trim();}
function esc(v){return s(v).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');}
function num(v,d){var n=parseFloat(v);return isNaN(n)?(d||0):n;}
function r2(v){return Math.round(v*100)/100;}

/* ---- estimate (never presented as measured) ---- */
function estimateMbps(d){
  d=d||{};
  var t=(s(d.type)+' '+s(d.model)+' '+s(d.name)+' '+s(d.hostname)).toLowerCase();
  if(/nvr|dvr|xvr|recorder/.test(t))return 0;
  var mp=0,m=t.match(/([0-9]+(?:[.][0-9]+)?)\s*mp/);
  if(m)mp=num(m[1]);
  else if(/4k|8mp|uhd/.test(t))mp=8;
  else if(/5mp/.test(t))mp=5;
  else if(/4mp/.test(t))mp=4;
  else if(/3mp/.test(t))mp=3;
  else if(/1080|2mp|full ?hd/.test(t))mp=2;
  else if(/720|1mp|1[.]3mp/.test(t))mp=1;
  if(!mp)mp=2; /* unknown camera: assume 2MP class */
  var per={1:1.5,2:3,3:4,4:5,5:6,8:12};
  var keys=[1,2,3,4,5,8],best=2;
  keys.forEach(function(k){if(Math.abs(k-mp)<Math.abs(best-mp))best=k;});
  return per[best];
}
function estimateBasis(d){
  var t=(s(d&&d.type)+' '+s(d&&d.model)+' '+s(d&&d.name)+' '+s(d&&d.hostname)).toLowerCase();
  if(/nvr|dvr|xvr|recorder/.test(t))return 'NVR/DVR - not a camera';
  var mb=estimateMbps(d);
  var cls=mb>=12?'4K/8MP class':(mb>=6?'5MP class':(mb>=5?'4MP class':(mb>=4?'3MP class':(mb>=3?'2MP/1080p class':'1MP/720p class'))));
  return 'estimate: '+cls+' = '+mb+' Mbps (press Measured for the actual value)';
}
function deviceMbps(d){
  if(d&&num(d.measuredMbps)>0)return{mbps:num(d.measuredMbps),source:'measured',basis:'actual encoder bitrate from the device'};
  if(d&&num(d.manualMbps)>0)return{mbps:num(d.manualMbps),source:'manual',basis:'Mbps entered by you'};
  return{mbps:estimateMbps(d),source:'estimate',basis:estimateBasis(d)};
}
function totalMbps(list){
  var t=0,measured=0,estimated=0;
  (list||[]).forEach(function(d){var r=deviceMbps(d);t+=r.mbps;
    if(r.source==='measured')measured++;else estimated++;});
  return{total:r2(t),measured:measured,estimated:estimated,count:(list||[]).length};
}
function capacityVerdict(loadMbps,capacityMbps){
  var cap=num(capacityMbps),load=num(loadMbps);
  if(cap<=0)return{percent:0,level:'unknown',text:'Capacity unknown'};
  var pctRaw=load/cap*100;
  var pct=pctRaw<10?Math.round(pctRaw*10)/10:Math.round(pctRaw);
  if(pctRaw>=90)return{percent:pct,level:'overload',text:'OVERLOAD - cameras may stutter; reduce the load or use a faster uplink'};
  if(pctRaw>=70)return{percent:pct,level:'warning',text:'Warning - the uplink is over 70% full; headroom is low'};
  return{percent:pct,level:'ok',text:'OK - the uplink has room'};
}
function camerasForUplink(capacityMbps,perCamMbps){
  var cap=num(capacityMbps),per=num(perCamMbps)||4;
  if(cap<=0)return 0;
  return Math.floor(cap*0.7/per); /* keep uplink <=70% */
}

/* ---- built-in switch specs (common site models; verify on datasheet) ----
   cap = switching capacity Gbps, up = fastest uplink Mbps,
   poe = PoE budget watts (0 = no PoE / unknown), ports = total ports */
var SWITCH_DB=[
 {match:'ds-3e0105p-e',model:'Hikvision DS-3E0105P-E',cap:1,up:100,poe:35,ports:5},
 {match:'ds-3e0109p-e',model:'Hikvision DS-3E0109P-E',cap:1.8,up:100,poe:58,ports:9},
 {match:'ds-3e0318p-e',model:'Hikvision DS-3E0318P-E',cap:7.2,up:1000,poe:225,ports:18},
 {match:'ds-3e0326p-e',model:'Hikvision DS-3E0326P-E',cap:8.8,up:1000,poe:370,ports:26},
 {match:'ds-3e0510p-e',model:'Hikvision DS-3E0510P-E',cap:20,up:1000,poe:110,ports:10},
 {match:'ds-3e0518p-e',model:'Hikvision DS-3E0518P-E',cap:36,up:1000,poe:225,ports:18},
 {match:'ds-3e0526p-e',model:'Hikvision DS-3E0526P-E',cap:52,up:1000,poe:370,ports:26},
 {match:'ds-3d2228p',model:'Hikvision DS-3D2228P',cap:56,up:1000,poe:370,ports:28},
 {match:'ds-3e1510p',model:'Hikvision DS-3E1510P-EI',cap:20,up:1000,poe:110,ports:10},
 {match:'ds-3e1526p',model:'Hikvision DS-3E1526P-EI',cap:52,up:1000,poe:370,ports:26},
 {match:'pfs3005-4et-36',model:'Dahua PFS3005-4ET-36',cap:1,up:100,poe:36,ports:5},
 {match:'pfs3009-8et-96',model:'Dahua PFS3009-8ET-96',cap:1.8,up:100,poe:96,ports:9},
 {match:'pfs3110-8et-96',model:'Dahua PFS3110-8ET-96',cap:5.6,up:1000,poe:96,ports:10},
 {match:'pfs3218-16et-135',model:'Dahua PFS3218-16ET-135',cap:7.2,up:1000,poe:135,ports:18},
 {match:'pfs3226-24et-240',model:'Dahua PFS3226-24ET-240',cap:8.8,up:1000,poe:240,ports:26},
 {match:'pfs4218-16et-190',model:'Dahua PFS4218-16ET-190',cap:36,up:1000,poe:190,ports:18},
 {match:'pfs4226-24et-360',model:'Dahua PFS4226-24ET-360',cap:52,up:1000,poe:360,ports:26},
 {match:'tl-sg1005p',model:'TP-Link TL-SG1005P',cap:10,up:1000,poe:65,ports:5},
 {match:'tl-sg1008p',model:'TP-Link TL-SG1008P',cap:16,up:1000,poe:64,ports:8},
 {match:'tl-sg1016pe',model:'TP-Link TL-SG1016PE',cap:32,up:1000,poe:150,ports:16},
 {match:'tl-sg1024',model:'TP-Link TL-SG1024',cap:48,up:1000,poe:0,ports:24},
 {match:'tl-sf1009p',model:'TP-Link TL-SF1009P',cap:1.8,up:100,poe:65,ports:9},
 {match:'tl-sf1016',model:'TP-Link TL-SF1016',cap:3.2,up:100,poe:0,ports:16},
 {match:'cbs250-8p',model:'Cisco CBS250-8P',cap:20,up:1000,poe:67,ports:10},
 {match:'cbs250-24p',model:'Cisco CBS250-24P',cap:56,up:1000,poe:195,ports:28},
 {match:'catalyst 2960',model:'Cisco Catalyst 2960',cap:32,up:1000,poe:370,ports:28},
 {match:'gs108p',model:'Netgear GS108P',cap:16,up:1000,poe:53,ports:8},
 {match:'gs316p',model:'Netgear GS316P',cap:32,up:1000,poe:115,ports:16},
 {match:'gs324p',model:'Netgear GS324P',cap:48,up:1000,poe:190,ports:24},
 {match:'rg-es209gc-p',model:'Ruijie RG-ES209GC-P',cap:18,up:1000,poe:120,ports:9},
 {match:'rg-es218gc-p',model:'Ruijie RG-ES218GC-P',cap:36,up:1000,poe:240,ports:18},
 {match:'rg-es226gc-p',model:'Ruijie RG-ES226GC-P',cap:52,up:1000,poe:370,ports:26},
 {match:'nsw2020-10t-p',model:'Uniview NSW2020-10T-POE-IN',cap:20,up:1000,poe:120,ports:10},
 {match:'nsw2020-18t-p',model:'Uniview NSW2020-18T-POE-IN',cap:36,up:1000,poe:240,ports:18},
 {match:'nsw2020-26t-p',model:'Uniview NSW2020-26T-POE-IN',cap:52,up:1000,poe:370,ports:26}
];
function normModel(v){return s(v).toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-+|-+$/g,'');}
function lookupSwitch(model){
  var q=normModel(model);if(!q)return null;
  for(var i=0;i<SWITCH_DB.length;i++){
    var e=SWITCH_DB[i];
    if(q.indexOf(normModel(e.match))>=0||normModel(e.match).indexOf(q)>=0&&q.length>=6)return e;
  }
  return null;
}
function switchCapacityText(e,perCam){
  if(!e)return '';
  var cams=camerasForUplink(e.up,perCam);
  return e.model+': switching capacity '+e.cap+' Gbps, uplink '+(e.up>=1000?(e.up/1000)+' Gbps':e.up+' Mbps')+
    (e.poe?', PoE budget '+e.poe+' W':'')+', ports '+e.ports+
    '. Keeping the uplink at up to 70%, it can handle about '+cams+' cameras ('+(num(perCam)||4)+' Mbps each).';
}

var api={estimateMbps:estimateMbps,deviceMbps:deviceMbps,totalMbps:totalMbps,
  capacityVerdict:capacityVerdict,estimateBasis:estimateBasis,camerasForUplink:camerasForUplink,
  lookupSwitch:lookupSwitch,switchCapacityText:switchCapacityText,SWITCH_DB:SWITCH_DB};
if(typeof module!=='undefined'&&module.exports){module.exports=api;}
if(typeof document==='undefined')return;
window.NetvoraBandwidth=api;

/* ---------------- UI ---------------- */
var state={devices:[],selected:{},switchSpec:null,onlineCache:{}};
try{state.onlineCache=JSON.parse(localStorage.getItem('netvora_switch_specs')||'{}');}catch(e){}
function el(id){return document.getElementById(id);}
function collectDevices(){
  var rows=[],seen={};
  function add(d,src){
    if(!d||!s(d.ip))return;
    var key=s(d.ip);if(seen[key]){var ex=rows.filter(function(x){return x.ip===key;})[0];if(ex){if(!ex.brand||ex.brand==='Other')ex.brand=s(d.brand||d.vendor)||ex.brand;if(!ex.model)ex.model=s(d.model);if(!ex.name)ex.name=s(d.hostname||d.name);if(!ex.type)ex.type=s(d.type||d.category);}return;}seen[key]=1;
    rows.push({ip:s(d.ip),name:s(d.hostname||d.name),type:s(d.type||d.category),
      model:s(d.model),brand:s(d.brand||d.vendor),mac:s(d.mac),source:src,
      measuredMbps:num(d.measuredMbps),manualMbps:num(d.manualMbps)});
  }
  (window.DEV||(typeof DEV!=='undefined'?DEV:[])).forEach(function(d){add(d,'scan');});
  (window.SAVED||[]).forEach(function(d){add(d,'saved');});
  (window.lastDiscoveryDevices||[]).forEach(function(d){add(d,'discovery');});
  state.manual&&state.manual.forEach(function(d){add(d,'manual');});
  /* keep measured/manual values already fetched */
  var old={};state.devices.forEach(function(d){old[d.ip]=d;});
  rows.forEach(function(d){if(old[d.ip]){d.measuredMbps=old[d.ip].measuredMbps;d.manualMbps=old[d.ip].manualMbps;}});
  state.devices=rows;
  return rows;
}
function selectedDevices(){return state.devices.filter(function(d){return state.selected[d.ip];});}
function badge(src){
  if(src==='measured')return '<span style="background:#14532d;color:#bbf7d0;padding:2px 8px;border-radius:8px;font-size:11px">MEASURED</span>';
  if(src==='manual')return '<span style="background:#1e3a5f;color:#bfdbfe;padding:2px 8px;border-radius:8px;font-size:11px">MANUAL</span>';
  return '<span style="background:#713f12;color:#fde68a;padding:2px 8px;border-radius:8px;font-size:11px">ESTIMATE</span>';
}
function renderDevices(){
  var box=el('bwDevices');if(!box)return;
  collectDevices();
  if(!state.devices.length){
    box.innerHTML='<p>No devices yet. First scan in Device Management, or add a manual camera below.</p>';
  }else{
    box.innerHTML=state.devices.map(function(d){
      var r=deviceMbps(d);
      return '<label style="display:flex;gap:8px;align-items:center;padding:7px 8px;border-bottom:1px solid #e2eee7;cursor:pointer">'+
      '<input type="checkbox" class="bwPick" data-ip="'+esc(d.ip)+'" '+(state.selected[d.ip]?'checked':'')+'>'+
      '<span style="flex:1"><b>'+esc(d.ip)+'</b> '+esc(d.name||d.type||'')+' '+esc(d.model||'')+
      '<br><small>'+esc(d.brand||'')+' '+esc(d.type||'')+' ('+esc(d.source)+') - '+esc(r.basis||'')+'</small></span>'+
      '<b>'+r2(r.mbps)+' Mbps</b> '+badge(r.source)+'</label>';
    }).join('');
    Array.prototype.forEach.call(box.querySelectorAll('.bwPick'),function(c){
      c.onchange=function(){state.selected[c.getAttribute('data-ip')]=c.checked;var sel=selectedDevices();if(sel.length===1&&sel[0].brand){var bsel=el('bwBrand');var bb=/dahua|imou/i.test(sel[0].brand+' '+sel[0].model)?'Dahua':(/hikvision/i.test(sel[0].brand)?'Hikvision':(/unv|uniview/i.test(sel[0].brand)?'UNV':null));if(bsel&&bb)bsel.value=bb;}renderTotals();};
    });
  }
  renderTotals();
}
function uplinkCapacity(){
  if(state.switchSpec&&num(state.switchSpec.up)>0)return num(state.switchSpec.up);
  return num(el('bwUplink')&&el('bwUplink').value,1000);
}
function renderTotals(){
  var sel=selectedDevices(),t=totalMbps(sel),out=el('bwTotals');if(!out)return;
  var cap=uplinkCapacity(),v=capacityVerdict(t.total,cap);
  var color=v.level==='ok'?'#16a34a':(v.level==='warning'?'#d97706':'#dc2626');
  var nvrName=el('bwNvr')?s(el('bwNvr').value):'';
  out.innerHTML=
   '<div style="display:flex;gap:16px;flex-wrap:wrap;margin:8px 0">'+
   '<div>Selected cameras<br><b style="font-size:24px">'+t.count+'</b></div>'+
   '<div>Total load<br><b style="font-size:24px">'+t.total+' Mbps</b></div>'+
   '<div>NVR incoming'+(nvrName?' ('+esc(nvrName)+')':'')+'<br><b style="font-size:24px">'+t.total+' Mbps</b></div>'+
   '<div>Uplink capacity<br><b style="font-size:24px">'+(cap>=1000?(cap/1000)+' Gbps':cap+' Mbps')+'</b></div></div>'+
   '<div style="background:#e5e7eb;border-radius:8px;height:16px;overflow:hidden"><div style="height:16px;width:'+Math.min(100,v.percent)+'%;background:'+color+'"></div></div>'+
   '<p><b>'+v.percent+'%</b> uplink load - '+esc(v.text)+'</p>'+
   '<p><small>'+t.measured+' measured, '+t.estimated+' estimate/manual. An estimate is not the actual bitrate - '+
   'for the actual number, enter the camera login and press "Get measured bitrate".</small></p>';
}
function setStatus(msg){var n=el('bwStatus');if(n)n.textContent=msg;}

function postJson(path,body){
  return fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
    .then(function(r){return r.json();});
}
var pending={};
window.__nvBwResult=function(kind,jsonText){
  var data={};try{data=JSON.parse(jsonText);}catch(e){}
  if(pending[kind]){var f=pending[kind];delete pending[kind];f(data);}
};
function nativeCall(kind,fnName,args,path,body){
  return new Promise(function(resolve){
    if(window.Android&&typeof Android[fnName]==='function'){
      pending[kind]=resolve;
      try{Android[fnName].apply(Android,args);}catch(e){resolve({error:String(e)});}
      setTimeout(function(){if(pending[kind]){delete pending[kind];resolve({error:'No reply from the device (timeout).'});}},20000);
    }else{
      postJson(path,body).then(resolve).catch(function(e){resolve({error:'No reply from the backend: '+e.message});});
    }
  });
}
function fetchMeasured(){
  var sel=selectedDevices().filter(function(d){return estimateMbps(d)>0;});
  if(!sel.length){setStatus('First select one or more cameras.');return;}
  var user=s(el('bwUser').value)||'admin',pass=el('bwPass').value,brand=s(el('bwBrand').value);
  if(!pass){setStatus('Enter the camera/NVR password (it will not be saved; it only goes to the device).');return;}
  setStatus('Getting measured bitrate... '+sel.length+' device');
  var done=0,okCount=0;
  sel.forEach(function(d){
    var devBrand=/dahua|imou/i.test((d.brand||'')+' '+(d.model||''))?'Dahua':(/hikvision/i.test(d.brand||'')?'Hikvision':(/unv|uniview/i.test(d.brand||'')?'UNV':brand));
    nativeCall('bitrate:'+d.ip,'fetchBitrate',[d.ip,devBrand,user,pass],'/api/bitrate',
      {ip:d.ip,brand:devBrand,username:user,password:pass}).then(function(r){
      done++;
      if(r&&num(r.mbps)>0){d.measuredMbps=num(r.mbps);okCount++;}
      if(done===sel.length){
        el('bwPass').value='';
        setStatus(okCount+'/'+sel.length+' device(s) returned a measured bitrate.'+
          (okCount<sel.length?' The rest will stay on estimates - check brand/password/ONVIF.':''));
        renderDevices();
      }
    });
  });
}
function checkSwitch(){
  var model=s(el('bwSwitchModel').value);
  var out=el('bwSwitchOut');if(!out)return;
  if(!model){out.innerHTML='<p>Enter the switch model, for example DS-3E0526P-E ya TL-SG1016PE.</p>';return;}
  var spec=lookupSwitch(model)||state.onlineCache[normModel(model)]||null;
  if(spec){
    state.switchSpec=spec;
    var cams=selectedDevices().filter(function(d){return deviceMbps(d).mbps>0;});var per=cams.length?r2(totalMbps(cams).total/cams.length):4;
    out.innerHTML='<p><b>'+esc(switchCapacityText(spec,per||4))+'</b></p>'+
      '<p><small>Source: '+(spec.online?'online search (with your permission)':'AinV Solution built-in database')+
      '. Confirm on the switch datasheet before the final decision.</small></p>';
    renderTotals();return;
  }
  state.switchSpec=null;
  out.innerHTML='<div style="border:1px solid #d97706;border-radius:10px;padding:12px">'+
    '<p><b>'+esc(model)+'</b> details are not in AinV Solution\'s built-in list.</p>'+
    '<p>Search for online specs? Only the model name will go to the internet, no password or site data.</p>'+
    '<button type="button" id="bwOnlineOk" style="padding:10px 18px;border:0;border-radius:8px;background:#16a34a;color:#fff;font-weight:700;cursor:pointer">OK, search online</button> '+
    '<button type="button" id="bwOnlineNo" style="padding:10px 18px;border:0;border-radius:8px;background:#64748b;color:#fff;cursor:pointer">No, leave it</button></div>';
  el('bwOnlineNo').onclick=function(){
    out.innerHTML='<p>OK, no online search was done. Select the uplink capacity yourself below (100 Mbps / 1 Gbps / 10 Gbps).</p>';
    renderTotals();
  };
  el('bwOnlineOk').onclick=function(){
    out.innerHTML='<p>Searching online specs: '+esc(model)+' ...</p>';
    nativeCall('specs','fetchSwitchSpecs',[model],'/api/switch/specs',{model:model,confirm:true})
    .then(function(r){
      if(r&&r.found){
        var spec2={model:r.model||model,cap:num(r.cap),up:num(r.up),poe:num(r.poe),ports:num(r.ports),online:true};
        state.onlineCache[normModel(model)]=spec2;
        try{localStorage.setItem('netvora_switch_specs',JSON.stringify(state.onlineCache));}catch(e){}
        state.switchSpec=spec2;
        out.innerHTML='<p><b>'+esc(switchCapacityText(spec2,4))+'</b></p>'+
          '<p>'+esc(r.summary||'')+'</p>'+
          (r.source?'<p><small>Source: '+esc(r.source)+'</small></p>':'')+
          '<p><small>This is an estimate found online; confirm it on the datasheet.</small></p>';
      }else{
        out.innerHTML='<p>Clear details for this model were not found online either'+(r&&r.error?' ('+esc(r.error)+')':'')+
          '. Select the uplink capacity yourself, or check the model number again.</p>';
      }
      renderTotals();
    });
  };
}
function checkSnmp(){
  var ip=s(el('bwSnmpIp').value),comm=el('bwSnmpComm').value;
  var out=el('bwSnmpOut');if(!out)return;
  if(!el('bwSnmpEnable').checked){out.innerHTML='<p>For the SNMP check, first tick the enable box. The community string is not saved.</p>';return;}
  if(!ip||!comm){out.innerHTML='<p>Enter the switch IP and SNMP community.</p>';return;}
  out.innerHTML='<p>Reading the uplink load via SNMP...</p>';
  nativeCall('snmp','fetchSnmp',[ip,comm],'/api/switch/snmp',{ip:ip,community:comm}).then(function(r){
    el('bwSnmpComm').value='';
    if(r&&r.ok){
      var v=capacityVerdict(Math.max(num(r.inMbps),num(r.outMbps)),num(r.speedMbps)||uplinkCapacity());
      out.innerHTML='<p><b>Measured uplink load:</b> in '+r2(num(r.inMbps))+' Mbps, out '+r2(num(r.outMbps))+
        ' Mbps, port speed '+(num(r.speedMbps)>=1000?(num(r.speedMbps)/1000)+' Gbps':num(r.speedMbps)+' Mbps')+
        ' ('+v.percent+'%) - '+esc(v.text)+'</p>';
    }else{
      out.innerHTML='<p>No SNMP reply'+(r&&r.error?' ('+esc(r.error)+')':'')+
        '. Is the switch managed? Is SNMP on? Is the community correct?</p>';
    }
  });
}
function openBw(){
  if(el('page-bandwidth')&&typeof window.go==='function'){window.go('bandwidth');}
  else if(window.tab){window.tab('bandwidthTab');}
  renderDevices();
}
function buildPage(){
  if(el('bandwidthTab')||el('page-bandwidth'))return;
  var android=!!document.querySelector('aside#sidebar');
  var sec=document.createElement('section');
  if(android){
    if(typeof titles!=='undefined')titles.bandwidth='Bandwidth / Load';
    var side=document.querySelector('aside#sidebar');
    if(side&&!side.querySelector('[data-page="bandwidth"]')){
      var nb=document.createElement('button');
      nb.className='nav';nb.setAttribute('data-page','bandwidth');
      nb.textContent='Bandwidth / Load';nb.onclick=openBw;
      side.appendChild(nb);
    }
    sec.id='page-bandwidth';sec.className='page';
  }else{
    var nav=document.querySelector('nav');
    if(nav&&!nav.querySelector('[data-tab="bandwidthTab"]')){
      var b=document.createElement('button');
      b.setAttribute('data-tab','bandwidthTab');b.textContent='Bandwidth / Load';
      b.onclick=openBw;
      var calc=nav.querySelector('[data-tab="calcTab"]');
      if(calc&&calc.nextSibling)nav.insertBefore(b,calc.nextSibling);else nav.appendChild(b);
    }
    sec.id='bandwidthTab';sec.className='tab';sec.style.display='none';
  }
  sec.innerHTML='<h2>Bandwidth / Load</h2>'+
   '<p>Select cameras: one camera\'s Mbps, the total for all selected, NVR incoming and switch uplink load will show together. '+
   'Where actual data is not available, <b>ESTIMATE</b> will be clearly shown.</p>'+
   '<div style="display:flex;gap:8px;flex-wrap:wrap;margin:8px 0">'+
   '<button type="button" id="bwRefresh">Refresh devices</button>'+
   '<button type="button" id="bwAll">Select all</button>'+
   '<button type="button" id="bwNone">Clear selection</button></div>'+
   '<div id="bwDevices"></div>'+
   '<h3>Add manual camera</h3><p>IP <input id="bwManIp" placeholder="192.168.1.101"> '+
   'Mbps (blank = estimate) <input id="bwManMbps" type="number" style="width:90px"> '+
   '<button type="button" id="bwManAdd">Add</button></p>'+
   '<h3>Measured bitrate (actual)</h3>'+
   '<p>Brand <select id="bwBrand"><option>Hikvision</option><option>Dahua</option><option>ONVIF</option><option>UNV</option></select> '+
   'Username <input id="bwUser" value="admin" style="width:110px"> '+
   'Password <input id="bwPass" type="password"> '+
   '<button type="button" id="bwMeasured">Get measured bitrate</button></p>'+
   '<p><small>The password is not saved; it only goes to the selected device, then the field is cleared.</small></p>'+
   '<h3>Total / NVR / Uplink</h3>'+
   '<p>NVR name/IP (optional) <input id="bwNvr" placeholder="NVR-1 / 192.168.1.200"> '+
   'Uplink <select id="bwUplink"><option value="100">100 Mbps</option>'+
   '<option value="1000" selected>1 Gbps</option><option value="10000">10 Gbps</option></select></p>'+
   '<div id="bwTotals"></div><p id="bwStatus"></p>'+
   '<h3>Switch model capacity</h3>'+
   '<p>Model <input id="bwSwitchModel" placeholder="DS-3E0526P-E / TL-SG1016PE / PFS4226-24ET-360" style="width:280px"> '+
   '<button type="button" id="bwSwitchCheck">Check capacity</button></p>'+
   '<div id="bwSwitchOut"></div>'+
   '<h3>Switch uplink measured load (SNMP)</h3>'+
   '<p><label><input type="checkbox" id="bwSnmpEnable"> Enable SNMP check (managed switch)</label><br>'+
   'Switch IP <input id="bwSnmpIp" placeholder="192.168.1.1"> '+
   'Community <input id="bwSnmpComm" type="password"> '+
   '<button type="button" id="bwSnmpBtn">Read uplink load</button></p>'+
   '<div id="bwSnmpOut"></div>';
  (document.querySelector('main')||document.body).appendChild(sec);
  el('bwRefresh').onclick=renderDevices;
  el('bwAll').onclick=function(){state.devices.forEach(function(d){state.selected[d.ip]=true;});renderDevices();};
  el('bwNone').onclick=function(){state.selected={};renderDevices();};
  el('bwManAdd').onclick=function(){
    var ip=s(el('bwManIp').value);if(!ip){setStatus('Enter the manual camera IP.');return;}
    state.manual=state.manual||[];
    state.manual.push({ip:ip,type:'Camera',manualMbps:num(el('bwManMbps').value)});
    state.selected[ip]=true;renderDevices();
  };
  el('bwMeasured').onclick=fetchMeasured;
  el('bwSwitchCheck').onclick=checkSwitch;
  el('bwSnmpBtn').onclick=checkSnmp;
  el('bwUplink').onchange=renderTotals;
  el('bwNvr').oninput=renderTotals;
  /* Home Tools icon */
  setTimeout(function(){
    var groups=document.querySelectorAll('.nv-home-group');
    for(var i=0;i<groups.length;i++){
      if(/Tools/.test(groups[i].textContent)){
        var grid=groups[i].querySelector('.nv-home-grid');
        if(grid&&!grid.querySelector('[data-bw-tile]')){
          var t=document.createElement('button');
          t.className='nv-home-tile';t.setAttribute('data-bw-tile','1');
          t.innerHTML='<span class="nv-home-ic" style="background:#b45309"><svg viewBox="0 0 24 24"><path d="M4 19V10M10 19V5M16 19v-8M22 19H2"/></svg></span><span class="nv-home-lb">Bandwidth / Load</span>';
          t.onclick=openBw;
          grid.appendChild(t);
        }
        break;
      }
    }
  },600);
  renderDevices();
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',buildPage);
else buildPage();
})();

/* AinV Solution NVR Compare v1.5.12.52 (original code).
   Import an NVR camera list (Excel .xlsx sheets "NVR 1".."NVR 5" with
   columns No | Status | IP | Name | Model | Serial Number, or CSV / pasted
   rows), keep it only on this device (localStorage), and compare it with
   the latest network scan (serial first, MAC fallback, IP only when no
   serial/MAC identity is available on one side).
   Categories: Matched Online, IP Changed, On Network Not in NVR,
   In NVR Not on Network, Duplicate (same SERIAL in 2+ NVR/channel only); Same IP = same IP but
   serial different/blank, not a confirmed duplicate. Before a scan, Live/Offline
   comes from the Excel Status and scan categories stay empty.
   Nothing is uploaded; the Excel file is parsed in the browser/app. */
(function(){
'use strict';
function s(v){return v==null?'':String(v).trim();}
function esc(v){return s(v).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');}
function cleanCamName(v){var n=s(v).replace(/\s*[\(\[-]?\s*copy\s*[\)\]]?\s*$/i,'').trim();return n||s(v);}
function recorderCode(nvr,channel){
  var rn=s(nvr).match(/(\d+)\s*$/),cn=s(channel).match(/(\d+)\s*$/);
  var r=rn?'R'+parseInt(rn[1],10):'';
  var c=cn?'C'+parseInt(cn[1],10):'';
  return (r+(r&&c?' ':'')+c);
}
function cameraTitle(nvr,channel,name){
  var code=recorderCode(nvr,channel),nm=cleanCamName(name);
  return (code?code+' ':'')+(nm||'Camera');
}
function normSerial(v){return s(v).toUpperCase().replace(/[^A-Z0-9]/g,'');}
function normMac(v){
  var h=s(v).toUpperCase().replace(/[^0-9A-F]/g,'');
  if(h.length!==12||/^0+$/.test(h))return '';
  return h.replace(/(..)(?=.)/g,'$1:');
}
function normIp(v){
  var m=s(v).match(/(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})/);
  if(!m)return '';
  for(var i=1;i<=4;i++)if(Number(m[i])>255)return '';
  return m[1]+'.'+m[2]+'.'+m[3]+'.'+m[4];
}
var CATEGORIES=['Matched Online','IP Changed','On Network Not in NVR','In NVR Not on Network','Duplicate','Same IP'];
function normStatus(v){var x=s(v).toLowerCase();if(/empty|free|unadded|not added/.test(x))return 'Empty';if(/^(live|online|on|up|working)$/.test(x)||/online|live/.test(x)&&!/offline/.test(x))return 'Live';if(/offline|off|down|not working/.test(x))return 'Offline';return s(v);}

/* Channel layout: a channel number missing from the list (D34, then D36)
   is an EMPTY channel (nothing added), not offline. Capacity comes from
   collect data when known, else the next standard NVR size (32/48/64...)
   for D-numbered lists: 57 added on a 64ch NVR = 7 empty. */
function chanNum(v){var m=s(v).match(/(\d+)\s*$/);return m?parseInt(m[1],10):0;}
function channelLayout(channels,capacityHint){
  channels=channels||[];
  var byNum={},extras=[],maxNum=0,dStyle=false,added=0;
  channels.forEach(function(c){
    var n=chanNum(c.channel);
    if(/^d\s*\d+$/i.test(s(c.channel)))dStyle=true;
    var has=!!(s(c.ip)||s(c.name)||s(c.serial)||s(c.model)||/^(live|online|offline)$/i.test(s(c.status)));
    if(!n){if(has){extras.push(c);added++;}return;}
    if(n>maxNum)maxNum=n;
    if(has&&!byNum[n]){byNum[n]=c;added++;}
    else if(has){extras.push(c);added++;}
  });
  var cap=parseInt(capacityHint,10)||0;
  if(!cap&&channels.length>added)cap=channels.length; /* collect lists every channel */
  if(!cap){
    if(dStyle){var sizes=[4,8,16,32,48,64,128,256,512,1024];cap=sizes.filter(function(x){return x>=Math.max(maxNum,added);})[0]||maxNum;}
    else cap=maxNum;
  }
  if(cap<maxNum)cap=maxNum;
  var rows=[],live=0,offline=0;
  for(var i=1;i<=cap;i++){
    var c=byNum[i];
    if(!c){rows.push({channel:(dStyle?'D':'')+i,status:'Empty',ip:'',name:'',model:'',serial:'',empty:true});continue;}
    var st=/^(live|online)$/i.test(s(c.status))?'Live':(/offline/i.test(s(c.status))?'Offline':'Unknown');
    if(st==='Live')live++;else if(st==='Offline')offline++;
    rows.push({channel:c.channel,status:st,ip:c.ip||'',name:c.name||'',model:c.model||'',serial:c.serial||'',mac:c.mac||'',idf:c.idf||'',switchName:c.switchName||'',switchPort:c.switchPort||''});
  }
  extras.forEach(function(c){
    var st=/^(live|online)$/i.test(s(c.status))?'Live':(/offline/i.test(s(c.status))?'Offline':'Unknown');
    if(st==='Live')live++;else if(st==='Offline')offline++;
    rows.push({channel:c.channel,status:st,ip:c.ip||'',name:c.name||'',model:c.model||'',serial:c.serial||'',mac:c.mac||'',idf:c.idf||'',switchName:c.switchName||'',switchPort:c.switchPort||''});
  });
  return {capacity:cap,added:added,live:live,offline:offline,empty:cap-Object.keys(byNum).length,rows:rows};
}
function entriesLayout(entries){
  var groups={},order=[];
  (entries||[]).forEach(function(e){var n=s(e.nvr)||'NVR 1';if(!groups[n]){groups[n]=[];order.push(n);}groups[n].push(e);});
  var per={},tot={capacity:0,added:0,live:0,offline:0,empty:0};
  order.sort().forEach(function(n){
    var hint=0;groups[n].forEach(function(e){hint=Math.max(hint,parseInt(e.capacity,10)||0);});
    var L=channelLayout(groups[n],hint);per[n]=L;
    tot.capacity+=L.capacity;tot.added+=L.added;tot.live+=L.live;tot.offline+=L.offline;tot.empty+=L.empty;});
  return {perNvr:per,total:tot};
}


/* ---------------- import parsing (Excel rows / CSV / paste) ---------------- */
function headerField(cell){
  var h=s(cell).toLowerCase().replace(/[^a-z0-9]+/g,' ').trim();
  if(!h)return '';
  var map={'no':'channel','channel':'channel','ch':'channel','s no':'channel','sr no':'channel',
    'status':'status','state':'status','online':'status',
    'ip':'ip','ip address':'ip','camera ip':'ip','host':'ip',
    'name':'name','camera name':'name','device name':'name','camera':'name',
    'model':'model','device model':'model','type':'model',
    'serial number':'serial','serial':'serial','serial no':'serial','sn':'serial','s n':'serial',
    'mac':'mac','mac address':'mac','brand':'brand',
    'nvr':'nvr','nvr name':'nvr','recorder':'nvr','idf':'idf','idf name':'idf',
    'switch':'switchName','switch name':'switchName','switch port':'switchPort','port':'switchPort','port no':'switchPort','capacity':'capacity',
    'total channels':'capacity','channels':'capacity'};
  return map[h]||'';
}
function naClean(v){var x=s(v);return /^(n\/?a|-|--|none|null)$/i.test(x)?'':x;}
function cleanEntry(e,fallbackNvr,idx){
  var out={nvr:s(e.nvr)||s(fallbackNvr)||'NVR 1',
    channel:s(e.channel)||String(idx+1),status:normStatus(e.status),ip:normIp(e.ip),
    name:naClean(e.name),model:naClean(e.model),serial:naClean(e.serial),mac:normMac(e.mac),brand:naClean(e.brand),
    idf:naClean(e.idf),switchName:naClean(e.switchName||e.switch),switchPort:naClean(e.switchPort||e.port),
    capacity:parseInt(e.capacity,10)||0};
  if(out.status==='Empty'&&chanNum(out.channel))return out;
  if(!out.ip&&!normSerial(out.serial)&&!out.mac&&!out.name)return null;
  if(/^(no|channel|status|ip|name|model|serial)/i.test(out.name)&&!out.ip)return null;
  return out;
}
/* rows: array of cell arrays from one sheet / one delimited block. */
function rowsToEntries(rows,sheetName){
  rows=(rows||[]).filter(function(r){return r&&r.some(function(c){return s(c)!=='';});});
  if(!rows.length)return [];
  var headerIdx=-1,fields=null;
  for(var i=0;i<Math.min(rows.length,12);i++){
    var f=rows[i].map(headerField);
    var known=f.filter(Boolean);
    if(known.length>=3&&known.indexOf('ip')>=0&&(known.indexOf('serial')>=0||known.indexOf('name')>=0||known.indexOf('model')>=0)){
      headerIdx=i;fields=f;break;
    }
  }
  var out=[],currentNvr=s(sheetName),perNvr={};
  var start=headerIdx>=0?headerIdx+1:0;
  for(var r=start;r<rows.length;r++){
    var row=rows[r];
    var nonEmpty=row.filter(function(c){return s(c)!=='';});
    if(nonEmpty.length===1&&/^nvr\s*\d+/i.test(s(nonEmpty[0]))){currentNvr=s(nonEmpty[0]);continue;}
    var e={};
    if(fields){
      fields.forEach(function(fld,idx){if(fld&&!e[fld])e[fld]=s(row[idx]);});
    }else{
      /* No | Status | IP | Name | Model | Serial Number (positional) */
      var pos=['channel','status','ip','name','model','serial','mac'];
      pos.forEach(function(fld,idx){e[fld]=s(row[idx]);});
      if(!normIp(e.ip)&&normIp(e.status)){ /* IP-first paste: IP|Name|Model|Serial|MAC */
        e={ip:s(row[0]),name:s(row[1]),model:s(row[2]),serial:s(row[3]),mac:s(row[4])};
      }
    }
    var nvrName=s(e.nvr)||currentNvr||'NVR 1';
    perNvr[nvrName]=(perNvr[nvrName]||0)+1;
    var entry=cleanEntry(e,nvrName,perNvr[nvrName]-1);
    if(entry)out.push(entry);
  }
  return out;
}
function splitDelimitedLine(line){
  var delim='\t';
  if(line.indexOf('\t')<0){
    var counts={',':(line.match(/,/g)||[]).length,';':(line.match(/;/g)||[]).length,'|':(line.match(/\|/g)||[]).length};
    delim=',';[';','|'].forEach(function(d){if(counts[d]>counts[delim])delim=d;});
  }
  if(delim!==',')return line.split(delim).map(function(c){return s(c).replace(/^"|"$/g,'');});
  var out=[],cur='',q=false;
  for(var i=0;i<line.length;i++){
    var ch=line[i];
    if(q){if(ch==='"'){if(line[i+1]==='"'){cur+='"';i++;}else q=false;}else cur+=ch;}
    else if(ch==='"')q=true;
    else if(ch===','){out.push(s(cur));cur='';}
    else cur+=ch;
  }
  out.push(s(cur));
  return out;
}
function parseDelimited(text,defaultNvr){
  var rows=s(text).split(/\r\n|\r|\n/).filter(function(l){return s(l)!=='';}).map(splitDelimitedLine);
  return rowsToEntries(rows,s(defaultNvr)||'NVR 1');
}
/* Manual / simulated scan paste: IP,Serial,MAC,Name,Model (header optional). */
function parseScanText(text){
  var rows=s(text).split(/\r\n|\r|\n/).filter(function(l){return s(l)!=='';}).map(splitDelimitedLine);
  var out=[];
  rows.forEach(function(row){
    var f=row.map(headerField);
    if(f.indexOf('ip')>=0&&f.filter(Boolean).length>=2)return; /* header */
    var d={};
    if(f.filter(Boolean).length>=2){f.forEach(function(fld,idx){if(fld)d[fld]=s(row[idx]);});}
    else{d={ip:s(row[0]),serial:s(row[1]),mac:s(row[2]),name:s(row[3]),model:s(row[4])};}
    var ip=normIp(d.ip);
    if(!ip)return;
    out.push({ip:ip,serial:s(d.serial),mac:normMac(d.mac),name:s(d.name),hostname:s(d.name),
      model:s(d.model),brand:s(d.brand),status:'Online',source:'manual'});
  });
  return out;
}

/* ---------------- minimal .xlsx parser (zip + sheet XML) ---------------- */
function decodeUtf8(bytes){
  var t=new TextDecoder('utf-8').decode(bytes);
  return t.charCodeAt(0)===0xfeff?t.slice(1):t;
}
function inflateRaw(bytes){
  if(typeof DecompressionStream==='undefined')return Promise.reject(new Error('A newer browser/app update is needed to open Excel (DecompressionStream not found). Use CSV/paste.'));
  var stream=new Blob([bytes]).stream().pipeThrough(new DecompressionStream('deflate-raw'));
  return new Response(stream).arrayBuffer().then(function(b){return new Uint8Array(b);});
}
function unzipEntries(buf){
  var bytes=new Uint8Array(buf),view=new DataView(buf);
  if(bytes.length<22||bytes[0]!==0x50||bytes[1]!==0x4b)return Promise.reject(new Error('This does not look like an Excel (.xlsx) file.'));
  var eocd=-1;
  for(var i=bytes.length-22;i>=Math.max(0,bytes.length-65557);i--){
    if(view.getUint32(i,true)===0x06054b50){eocd=i;break;}
  }
  if(eocd<0)return Promise.reject(new Error('Excel file is damaged (zip end record not found).'));
  var count=view.getUint16(eocd+10,true),offset=view.getUint32(eocd+16,true),entries=[];
  for(var n=0;n<count;n++){
    if(view.getUint32(offset,true)!==0x02014b50)break;
    var nameLen=view.getUint16(offset+28,true),extraLen=view.getUint16(offset+30,true),
        commentLen=view.getUint16(offset+32,true);
    entries.push({method:view.getUint16(offset+10,true),
      compSize:view.getUint32(offset+20,true),size:view.getUint32(offset+24,true),
      localOffset:view.getUint32(offset+42,true),
      name:decodeUtf8(bytes.slice(offset+46,offset+46+nameLen))});
    offset+=46+nameLen+extraLen+commentLen;
  }
  function readOne(e){
    if(e.size>20971520)return Promise.reject(new Error('Excel sheet is too large (over 20 MB).'));
    var lo=e.localOffset;
    if(view.getUint32(lo,true)!==0x04034b50)return Promise.reject(new Error('Excel file is damaged.'));
    var start=lo+30+view.getUint16(lo+26,true)+view.getUint16(lo+28,true);
    var data=bytes.slice(start,start+e.compSize);
    if(e.method===0)return Promise.resolve(data);
    if(e.method===8)return inflateRaw(data);
    return Promise.reject(new Error('Excel compression type not supported: '+e.method));
  }
  var chain=Promise.resolve();
  entries.forEach(function(e){chain=chain.then(function(){return readOne(e).then(function(d){e.data=d;});});});
  return chain.then(function(){return entries;});
}
function xmlEntities(v){
  return s(v).replace(/&lt;/g,'<').replace(/&gt;/g,'>').replace(/&quot;/g,'"')
    .replace(/&apos;/g,"'").replace(/&#x([0-9a-fA-F]+);/g,function(m,h){return String.fromCharCode(parseInt(h,16));})
    .replace(/&#(\d+);/g,function(m,d){return String.fromCharCode(parseInt(d,10));})
    .replace(/&amp;/g,'&');
}
function xmlAttr(tag,name){
  var m=new RegExp(name.replace(':','\\:')+'\\s*=\\s*"([^"]*)"').exec(tag)||
        new RegExp(name.replace(':','\\:')+"\\s*=\\s*'([^']*)'").exec(tag);
  return m?xmlEntities(m[1]):'';
}
function sharedStrings(xml){
  var out=[],re=/<si\b[^>]*>([\s\S]*?)<\/si>/g,m;
  while((m=re.exec(xml||''))!==null){
    var parts=[],tre=/<t\b[^>]*>([\s\S]*?)<\/t>/g,t;
    while((t=tre.exec(m[1]))!==null)parts.push(xmlEntities(t[1]));
    out.push(parts.join(''));
  }
  return out;
}
function columnIndex(ref){
  var m=/^[A-Z]+/i.exec(ref||'');
  if(!m)return -1;
  var n=0,letters=m[0].toUpperCase();
  for(var i=0;i<letters.length;i++)n=n*26+(letters.charCodeAt(i)-64);
  return n-1;
}
function sheetRows(xml,shared){
  var rows=[],rowRe=/<row\b[^>]*>([\s\S]*?)<\/row>/g,rm;
  while((rm=rowRe.exec(xml||''))!==null){
    var row=[],cellRe=/<c\b([^>]*?)(?:\/>|>([\s\S]*?)<\/c>)/g,cm;
    while((cm=cellRe.exec(rm[1]))!==null){
      var idx=columnIndex(xmlAttr(cm[1],'r'));
      if(idx<0)idx=row.length;
      var type=xmlAttr(cm[1],'t'),inner=cm[2]||'',value='';
      if(type==='inlineStr'||/<is\b/.test(inner)){
        var parts=[],tre=/<t\b[^>]*>([\s\S]*?)<\/t>/g,t;
        while((t=tre.exec(inner))!==null)parts.push(xmlEntities(t[1]));
        value=parts.join('');
      }else{
        var vm=/<v\b[^>]*>([\s\S]*?)<\/v>/.exec(inner);
        if(vm)value=xmlEntities(vm[1]);
        if(type==='s')value=shared[parseInt(value,10)]||'';
        else if(type==='b')value=value==='1'?'TRUE':'FALSE';
        else if(/^\d+\.0+$/.test(value))value=value.replace(/\.0+$/,'');
      }
      row[idx]=s(value);
    }
    if(row.some(function(c){return s(c)!=='';}))rows.push(row);
  }
  return rows;
}
/* Returns Promise<[{name,rows}]>. */
function parseXlsxSheets(buf){
  return unzipEntries(buf).then(function(zip){
    var byName={};
    zip.forEach(function(e){byName[e.name.toLowerCase()]=e;});
    function textOf(name){var e=byName[name.toLowerCase()];return e?decodeUtf8(e.data):'';}
    var shared=sharedStrings(textOf('xl/sharedStrings.xml'));
    var relMap={},relRe=/<Relationship\b[^>]*>/g,rel,relsXml=textOf('xl/_rels/workbook.xml.rels');
    while((rel=relRe.exec(relsXml))!==null)relMap[xmlAttr(rel[0],'Id')]=xmlAttr(rel[0],'Target');
    var sheets=[],sheetRe=/<sheet\b[^>]*>/g,sm,workbookXml=textOf('xl/workbook.xml');
    while((sm=sheetRe.exec(workbookXml))!==null){
      var target=relMap[xmlAttr(sm[0],'r:id')]||relMap[xmlAttr(sm[0],'id')]||'';
      if(!target)continue;
      target=target.replace(/^\//,'').replace(/^xl\//,'').replace(/^(\.\.\/)+/,'');
      sheets.push({name:xmlAttr(sm[0],'name'),path:'xl/'+target});
    }
    if(!sheets.length){
      sheets=zip.filter(function(e){return /^xl\/worksheets\/[^\/]+\.xml$/i.test(e.name);})
        .sort(function(a,b){return a.name.localeCompare(b.name);})
        .map(function(e){return {name:'',path:e.name};});
    }
    return sheets.map(function(sh){
      return {name:sh.name,rows:sheetRows(textOf(sh.path),shared)};});
  });
}
function dedupeEntries(list){
  var seen={},out=[];
  (list||[]).forEach(function(e){
    var nvrKey=s(e.nvr).toLowerCase().replace(/[^a-z0-9]/g,'');
    var key=nvrKey+'|'+(chanNum(e.channel)||s(e.channel).toLowerCase());
    if(seen[key])return;
    seen[key]=1;out.push(e);
  });
  return out;
}
/* One data set only: "All Cameras" wins, else per-NVR (R1/R2, NVR 1..)
   sheets, else every non-summary sheet. Summary/Offline/Empty/
   Duplicate/IDF sheets are reports, never camera data (importing them
   double-counted a 64-channel site as 133). */
function selectImportSheets(parsed){
  var skip=/summary|overview|total|offline|empty|duplicate|same ip|idf|report|notes/i;
  var usable=parsed.filter(function(x){return x.entries.length&&!skip.test(x.name);});
  var allSheet=usable.filter(function(x){
    return /all\s*(cameras|channels)|camera\s*list|all\s*data/i.test(x.name);});
  if(allSheet.length)return [allSheet[0]];
  var nvrSheets=usable.filter(function(x){
    return /^(r|nvr)\s*\d+$/i.test(s(x.name))||/nvr/i.test(x.name);});
  if(nvrSheets.length)return nvrSheets;
  return usable;
}
function parseXlsxBuffer(buf){
  return parseXlsxSheets(buf).then(function(sheets){
    var parsed=sheets.map(function(sh){
      return {name:sh.name,entries:rowsToEntries(sh.rows,sh.name||'NVR 1')};});
    var use=selectImportSheets(parsed),all=[];
    use.forEach(function(x){all=all.concat(x.entries);});
    all=dedupeEntries(all);
    if(!all.length)throw new Error('No NVR camera list found in Excel. Check sheets "NVR 1".."NVR 5" and columns No | Status | IP | Name | Model | Serial Number.');
    return all;
  });
}

/* ---------------- compare engine ---------------- */
function normDevice(d){
  d=d||{};
  return {ip:normIp(d.ip||d.ipv4||d.address||d.host),serial:s(d.serial||d.serial_number||d.sn),
    mac:normMac(d.mac||d.mac_address),name:s(d.hostname||d.name),model:s(d.model),
    brand:s(d.brand||d.vendor||d.manufacturer),status:s(d.status)||'Online'};
}
function compare(nvrEntries,networkDevices,opts){
  var scanDone=!opts||opts.scanDone!==false;
  var entries=(nvrEntries||[]).map(function(e,i){return cleanEntry(e,e&&e.nvr,i);}).filter(Boolean);
  var devices=scanDone?(networkDevices||[]).map(normDevice).filter(function(d){return d.ip||normSerial(d.serial)||d.mac;}):[];
  var bySerial={},byMac={},byIp={};
  devices.forEach(function(d){
    var ser=normSerial(d.serial);
    if(ser&&!bySerial[ser])bySerial[ser]=d;
    if(d.mac&&!byMac[d.mac])byMac[d.mac]=d;
    if(d.ip&&!byIp[d.ip])byIp[d.ip]=d;
  });
  var rows=[],matchedDevices={};
  function devKey(d){return d.ip+'|'+normSerial(d.serial)+'|'+d.mac;}
  entries.forEach(function(e){
    if(!scanDone)return;
    var ser=normSerial(e.serial),dev=null,matchBy='';
    if(ser&&bySerial[ser]){dev=bySerial[ser];matchBy='serial';}
    else if(e.mac&&byMac[e.mac]){dev=byMac[e.mac];matchBy='MAC';}
    else if(e.ip&&byIp[e.ip]){
      var cand=byIp[e.ip];
      /* IP-only match only when identity is missing on one side; if both
         serials exist and differ it is a different camera on that IP. */
      if((!ser&&!e.mac)||(!normSerial(cand.serial)&&!cand.mac)){dev=cand;matchBy='IP (serial/MAC not found)';}
    }
    if(dev){
      matchedDevices[devKey(dev)]=true;
      var changed=!!(e.ip&&dev.ip&&e.ip!==dev.ip);
      rows.push({category:changed?'IP Changed':'Matched Online',nvr:e.nvr,channel:e.channel,
        name:cleanCamName(e.name||dev.name),model:e.model||dev.model,serial:e.serial||dev.serial,
        mac:dev.mac||e.mac,oldIp:e.ip,newIp:dev.ip,ip:dev.ip,status:e.status||dev.status,
        matchBy:matchBy,
        detail:changed?('IP badal gaya: '+e.ip+' -> '+dev.ip+' ('+e.nvr+' channel '+e.channel+')')
                       :('Online, matched by '+matchBy+' ('+e.nvr+' channel '+e.channel+')')});
    }else{
      rows.push({category:'In NVR Not on Network',nvr:e.nvr,channel:e.channel,name:cleanCamName(e.name),
        model:e.model,serial:e.serial,mac:e.mac,oldIp:e.ip,newIp:'',ip:e.ip,status:e.status,
        matchBy:'',detail:'In the NVR list, not found in the network scan ('+e.nvr+' channel '+e.channel+')'});
    }
  });
  devices.forEach(function(d){
    if(matchedDevices[devKey(d)])return;
    rows.push({category:'On Network Not in NVR',nvr:'',channel:'',name:cleanCamName(d.name),model:d.model,
      serial:d.serial,mac:d.mac,oldIp:'',newIp:d.ip,ip:d.ip,status:d.status,matchBy:'',
      detail:'Online on the network, not in any NVR list'});
  });
  /* Duplicates inside the NVR list: same serial or same IP on 2+ channels. */
  var dupGroups=[];
  function dupScan(keyFn,kind,label){
    var groups={};
    entries.forEach(function(e){
      var k=keyFn(e);
      if(!k)return;
      (groups[k]=groups[k]||[]).push(e);
    });
    Object.keys(groups).forEach(function(k){
      var g=groups[k];
      if(g.length<2)return;
      var where=g.map(function(e){return e.nvr+' Ch '+e.channel;});
      var nvrCount={};g.forEach(function(e){nvrCount[e.nvr]=1;});
      nvrCount=Object.keys(nvrCount).length;
      var wajah='Reason: Serial Number is the same ('+g[0].serial+')';
      var line=wajah+'. '+(nvrCount>1?('This camera is in '+nvrCount+' NVRs: '+where.join(', '))
        :('This camera is in ek hi NVR mein '+g.length+' channels in the same NVR: '+where.join(', ')));
      var camName='';g.forEach(function(e){if(!camName&&s(e.name))camName=cleanCamName(e.name);});
      dupGroups.push({kind:kind,value:kind==='serial'?g[0].serial:g[0].ip,where:where,
        line:line,nvrCount:nvrCount,name:camName,entries:g});
      rows.push({category:'Duplicate',nvr:g.map(function(e){return e.nvr;}).join(' + '),
        channel:g.map(function(e){return e.channel;}).join(' + '),
        name:camName,locations:where.join(', '),nvrCount:nvrCount,
        model:g[0].model,serial:kind==='serial'?g[0].serial:(g[0].serial||''),
        mac:g[0].mac||'',oldIp:kind==='ip'?g[0].ip:'',newIp:'',ip:g[0].ip,status:'',
        matchBy:'serial',matchValue:g[0].serial,detail:line});
    });
  }
  dupScan(function(e){return normSerial(e.serial);},'serial','Serial');
  /* Same IP lekin serial alag ya khali: confirm duplicate NAHI.
     Sirf woh IP groups jahan saare serial ek hi (non-blank) na hon. */
  var sameIpGroups=[];
  (function(){
    var groups={};
    entries.forEach(function(e){if(e.ip)(groups[e.ip]=groups[e.ip]||[]).push(e);});
    Object.keys(groups).forEach(function(ip){
      var g=groups[ip];
      if(g.length<2)return;
      var sers={};g.forEach(function(e){var x=normSerial(e.serial);if(x)sers[x]=1;});
      if(Object.keys(sers).length===1&&g.every(function(e){return normSerial(e.serial);}))return;
      var where=g.map(function(e){return e.nvr+' Ch '+e.channel;});
      var line='Reason: IP is the same ('+ip+'), serial is different or blank — not a confirmed duplicate. '+where.join(', ');
      var camName='';g.forEach(function(e){if(!camName&&s(e.name))camName=cleanCamName(e.name);});
      sameIpGroups.push({kind:'ip',value:ip,where:where,line:line,entries:g});
      rows.push({category:'Same IP',nvr:g.map(function(e){return e.nvr;}).join(' + '),
        channel:g.map(function(e){return e.channel;}).join(' + '),name:camName,
        locations:where.join(', '),model:g[0].model,serial:g[0].serial||'',
        mac:g[0].mac||'',oldIp:ip,newIp:'',ip:ip,status:'',matchBy:'ip',matchValue:ip,detail:line});
    });
  })();
  var totals={network:devices.length,nvr:entries.filter(function(e){return e.status!=='Empty';}).length,capacityTotal:entries.length,matched:0,ipChanged:0,
    notInNvr:0,notOnNetwork:0,duplicate:dupGroups.length,sameIp:sameIpGroups.length,scanDone:scanDone,
    live:entries.filter(function(e){return e.status==='Live';}).length,
    offline:entries.filter(function(e){return e.status==='Offline';}).length,
    empty:entriesLayout(entries).total.empty,capacity:entriesLayout(entries).total.capacity};
  rows.forEach(function(r){
    if(r.category==='Matched Online')totals.matched++;
    else if(r.category==='IP Changed')totals.ipChanged++;
    else if(r.category==='On Network Not in NVR')totals.notInNvr++;
    else if(r.category==='In NVR Not on Network')totals.notOnNetwork++;
  });
  var order={};CATEGORIES.forEach(function(c,i){order[c]=i;});
  rows.sort(function(a,b){return order[a.category]-order[b.category]||
    s(a.nvr).localeCompare(s(b.nvr))||(parseInt(a.channel,10)||0)-(parseInt(b.channel,10)||0)||
    s(a.ip).localeCompare(s(b.ip));});
  return {totals:totals,rows:rows,duplicates:dupGroups,sameIp:sameIpGroups,entries:entries,devices:devices};
}
function summaryText(result){
  if(!result||(!result.totals.nvr&&!result.totals.network)){
    return 'NVR Compare is open. First import the NVR list Excel (NVR 1..5 sheets) or CSV/paste, then it will compare with the latest scan.';
  }
  var t=result.totals;
  if(!t.scanDone)return 'NVR Compare: Total '+t.nvr+' camera, Live '+t.live+', Offline '+t.offline+', Empty channel '+t.empty+
    ', Duplicate (same serial) '+t.duplicate+', Same IP '+t.sameIp+'. Scan not done yet.';
  return 'NVR Compare: '+t.network+' devices on the network, '+t.nvr+
    ' channel. Matched Online '+t.matched+', IP Changed '+t.ipChanged+
    ', On Network Not in NVR '+t.notInNvr+', In NVR Not on Network '+t.notOnNetwork+
    ', Duplicate '+t.duplicate+'. Full list is on the NVR Compare page.';
}
function csvCell(v){
  var x=s(v);
  return /[",\n]/.test(x)?'"'+x.replace(/"/g,'""')+'"':x;
}
/* ---- IDF locations (Mussawar, 2026-12-21): where each IDF/switch sits,
   so on the next visit he knows which room/floor to go to. Stored on the
   site record as rec.idfs[] and preserved by every scan/collect re-save. */
function normalizeIdf(x){
  x=x||{};
  return {name:s(x.name),location:s(x.location),switchModel:s(x.switchModel),
    switchIp:normIp(x.switchIp)||s(x.switchIp),ports:s(x.ports),
    switchQty:parseInt(x.switchQty,10)||0,
    uplink:s(x.uplink),notes:s(x.notes)};
}
function idfList(rec){
  return ((rec&&rec.idfs)||[]).map(normalizeIdf)
    .filter(function(x){return x.name||x.location||x.switchModel||x.switchIp;});
}
function idfKey(x){return (s(x.name)+'|'+s(x.location)).toLowerCase();}
function mergeIdfs(existing,incoming){
  var out=idfList({idfs:existing}),byKey={};
  out.forEach(function(x){byKey[idfKey(x)]=x;});
  idfList({idfs:incoming}).forEach(function(x){
    var k=idfKey(x),old=byKey[k];
    if(old){Object.keys(x).forEach(function(f){if(!old[f]&&x[f])old[f]=x[f];});}
    else{out.push(x);byKey[k]=x;}
  });
  return out;
}
function idfSummaryText(x){
  x=normalizeIdf(x);
  return [x.name,x.location,x.switchModel,x.switchIp,
    x.ports?'Ports '+x.ports:'',x.uplink,x.notes].filter(Boolean).join(' \u2022 ');
}
/* IDF / switch overview (Mussawar, 2026-12-21, Dahua-style overview):
   total IDFs, total switches, port-size quantities (24-port x3), and how
   many cameras sit on each IDF. Camera->IDF is optional (entry.idf);
   unassigned cameras are counted honestly, never guessed. */
function idfPortSize(x){
  x=normalizeIdf(x);
  var m=s(x.ports).match(/(\d+)\s*[- ]?\s*(?:port|poe)/i)||s(x.ports).match(/^\s*(\d+)\s*$/);
  if(m)return parseInt(m[1],10);
  m=s(x.switchModel).match(/(\d+)\s*[- ]?\s*(?:port|poe)/i);
  return m?parseInt(m[1],10):0;
}
function idfSwitchQty(x){
  x=normalizeIdf(x);
  if(x.switchQty>0)return x.switchQty;
  var m=s(x.ports).match(/[x\u00d7]\s*(\d+)/i)||s(x.switchModel).match(/[x\u00d7]\s*(\d+)/i);
  if(m)return parseInt(m[1],10);
  return (x.switchModel||x.switchIp||x.ports)?1:0;
}
function macKey(mac){return s(mac).toLowerCase().replace(/[^0-9a-f]/g,'');}
/* Switch port mapping: match camera MAC -> switch port from a managed
   switch MAC table (SNMP dot1dTpFdb). Unmanaged switches expose no MAC
   table, so ports there stay manual/import only. */
function applyMacTable(entries,table,switchLabel,idfName){
  var byMac={};(table||[]).forEach(function(r){
    var k=macKey(r.mac);if(k&&r.port!=null&&r.port!=='')byMac[k]=r;});
  var matched=0;
  (entries||[]).forEach(function(e){
    var r=byMac[macKey(e.mac)];if(!r)return;
    e.switchPort=String(r.port);
    if(switchLabel)e.switchName=switchLabel;
    if(idfName&&!e.idf)e.idf=idfName;
    matched++;});
  return matched;
}
function idfStats(rec){
  var list=idfList(rec),entries=(rec&&rec.entries)||[];
  var portSizes={},totalSwitches=0,unknownSwitch=0,assigned=0;
  var per=list.map(function(x){
    var qty=idfSwitchQty(x),size=idfPortSize(x);
    totalSwitches+=qty;if(!qty)unknownSwitch++;
    if(size&&qty)portSizes[size]=(portSizes[size]||0)+qty;
    var keys=[s(x.name).toLowerCase(),s(x.location).toLowerCase()].filter(Boolean);
    var cams=entries.filter(function(e){
      return e.status!=='Empty'&&s(e.idf)&&keys.indexOf(s(e.idf).toLowerCase())>=0;});
    assigned+=cams.length;
    return {idf:x,switchQty:qty,portSize:size,cameras:cams.length,
      live:cams.filter(function(e){return /^(live|online)$/i.test(e.status||'');}).length,
      offline:cams.filter(function(e){return /offline/i.test(e.status||'');}).length,
      cameraList:cams,
      portList:cams.filter(function(e){return s(e.switchPort);}).slice()
        .sort(function(a,b){return (parseInt(a.switchPort,10)||0)-(parseInt(b.switchPort,10)||0)||
          String(a.switchPort).localeCompare(String(b.switchPort));})};
  });
  var added=entries.filter(function(e){return e.status!=='Empty';}).length;
  return {totalIdf:list.length,totalSwitches:totalSwitches,
    unknownSwitch:unknownSwitch,portSizes:portSizes,perIdf:per,
    assigned:assigned,unassigned:Math.max(0,added-assigned),added:added};
}
function portSizesText(stats){
  var ks=Object.keys(stats.portSizes).sort(function(a,b){return a-b;});
  return ks.length?ks.map(function(k){return k+'-port x'+stats.portSizes[k];}).join(' \u2022 '):'N/A';
}
/* Dahua-style donut: green Online, red Offline, grey Empty/Idle,
   total channel capacity in the centre. */
function donutSvg(live,offline,empty,capacity){
  var total=Math.max(1,capacity||(live+offline+empty));
  var C=2*Math.PI*34,segs=[[live,'#16a34a'],[offline,'#dc2626'],[empty,'#9ca3af']],off=0,out='';
  segs.forEach(function(seg){
    if(!seg[0])return;
    var len=C*seg[0]/total;
    out+='<circle cx="44" cy="44" r="34" fill="none" stroke="'+seg[1]+
      '" stroke-width="11" stroke-dasharray="'+len.toFixed(1)+' '+(C-len).toFixed(1)+
      '" stroke-dashoffset="'+(-off).toFixed(1)+'"/>';
    off+=len;
  });
  return '<svg class="nvc-donut" viewBox="0 0 88 88" role="img" aria-label="Online '+live+
    ', Offline '+offline+', Empty '+empty+', total '+(capacity||total)+' channels">'+
    '<g transform="rotate(-90 44 44)"><circle cx="44" cy="44" r="34" fill="none" stroke="#e5e7eb" stroke-width="11"/>'+
    out+'</g><text x="44" y="50" text-anchor="middle" class="nvc-donut-num">'+(capacity||total)+'</text></svg>';
}
/* IDF donut like Recorder: centre = total IDF, green = cameras assigned
   to an IDF, grey = cameras not assigned yet. */
function idfDonutSvg(stats){
  stats=stats||{};var assigned=stats.assigned||0,unassigned=stats.unassigned||0;
  var total=Math.max(1,assigned+unassigned),C=2*Math.PI*34,off=0,out='';
  [[assigned,'#16a34a'],[unassigned,'#9ca3af']].forEach(function(seg){
    if(!seg[0])return;var len=C*seg[0]/total;
    out+='<circle cx="44" cy="44" r="34" fill="none" stroke="'+seg[1]+
      '" stroke-width="11" stroke-dasharray="'+len.toFixed(1)+' '+(C-len).toFixed(1)+
      '" stroke-dashoffset="'+(-off).toFixed(1)+'"/>';off+=len;});
  return '<svg class="nvc-donut" viewBox="0 0 88 88" role="img" aria-label="Total IDF '+
    (stats.totalIdf||0)+', cameras on IDF '+assigned+', not assigned '+unassigned+'">'+
    '<g transform="rotate(-90 44 44)"><circle cx="44" cy="44" r="34" fill="none" stroke="#e5e7eb" stroke-width="11"/>'+
    out+'</g><text x="44" y="50" text-anchor="middle" class="nvc-donut-num">'+(stats.totalIdf||0)+'</text></svg>';
}
function recorderLabel(name){
  var m=s(name).match(/(\d+)\s*$/);
  return m?('Recorder '+parseInt(m[1],10)):s(name);
}
function idfReportRows(idfs,site,dateOnly){
  var rows=[['IDF Locations'],['Site: '+(site||'N/A')+'    Date: '+(dateOnly||'')],
    ['IDF','Location','Switch Model','Switch IP','Ports','Cameras / NVR Uplink','Notes']];
  var list=idfList({idfs:idfs});
  if(!list.length)rows.push(['None','No IDF location saved yet','','','','','']);
  list.forEach(function(x){
    rows.push([x.name||'N/A',x.location||'N/A',x.switchModel||'N/A',
      x.switchIp||'N/A',x.ports||'N/A',x.uplink||'N/A',x.notes||'N/A']);
  });
  return rows;
}
function toCsv(result,idfs){
  var lines=['Category,NVR,Channel,Name,Model,Serial Number,MAC,Old IP,New/Network IP,Status,Match By,Detail'];
  ((result&&result.rows)||[]).forEach(function(r){
    lines.push([r.category,r.nvr,r.channel,r.name,r.model,r.serial,r.mac,r.oldIp,
      r.newIp||r.ip,r.status,r.matchBy,r.detail].map(csvCell).join(','));
  });
  var list=idfList({idfs:idfs});
  if(list.length){
    lines.push('','IDF Locations');
    lines.push(['IDF','Location','Switch Model','Switch IP','Ports','Cameras / NVR Uplink','Notes'].map(csvCell).join(','));
    list.forEach(function(x){
      lines.push([x.name,x.location,x.switchModel,x.switchIp,x.ports,x.uplink,x.notes].map(csvCell).join(','));
    });
  }
  return lines.join('\n')+'\n';
}
function filterRows(rows,category,query){
  var q=s(query).toLowerCase();
  return (rows||[]).filter(function(r){
    if(category&&category!=='All'&&r.category!==category)return false;
    if(!q)return true;
    var hay=[r.category,r.nvr,r.channel,r.name,r.model,r.serial,r.mac,r.oldIp,r.newIp,r.ip,r.detail].join(' ').toLowerCase();
    return q.split(/\s+/).every(function(w){return hay.indexOf(w)>=0;});
  });
}
/* Clearly-labelled simulated sample (test/demo only, not site data). */
function simulatedData(){
  var entries=[
    {nvr:'NVR 1',channel:'1',status:'Online',ip:'192.168.1.101',name:'Gate Camera',model:'DS-2CD2043G2-I',serial:'DS2CD2043G2I20240101AA001',mac:''},
    {nvr:'NVR 1',channel:'2',status:'Online',ip:'192.168.1.102',name:'Parking Camera',model:'DS-2CD2143G2-I',serial:'DS2CD2143G2I20240101AA002',mac:''},
    {nvr:'NVR 1',channel:'3',status:'Offline',ip:'192.168.1.103',name:'Store Camera',model:'IPC-HFW2431S',serial:'DHIPC20240101BB003',mac:''},
    {nvr:'NVR 2',channel:'1',status:'Online',ip:'192.168.1.104',name:'Gate Camera',model:'DS-2CD2043G2-I',serial:'DS2CD2043G2I20240101AA001',mac:''},
    {nvr:'NVR 2',channel:'2',status:'Online',ip:'192.168.1.105',name:'Office Camera',model:'IPC3245',serial:'UNV20240101CC005',mac:'6C:F1:7E:00:00:05'}
  ];
  var scan=[
    {ip:'192.168.1.101',serial:'DS2CD2043G2I20240101AA001',mac:'94:E1:AC:00:00:01',name:'Gate Camera',model:'DS-2CD2043G2-I',brand:'Hikvision',status:'Online'},
    {ip:'192.168.1.150',serial:'DS2CD2143G2I20240101AA002',mac:'94:E1:AC:00:00:02',name:'Parking Camera',model:'DS-2CD2143G2-I',brand:'Hikvision',status:'Online'},
    {ip:'192.168.1.105',serial:'',mac:'6C:F1:7E:00:00:05',name:'Office Camera',model:'IPC3245',brand:'UNV',status:'Online'},
    {ip:'192.168.1.180',serial:'DS2CD2387G2L20240101DD009',mac:'94:E1:AC:00:00:09',name:'New Camera',model:'DS-2CD2387G2-L',brand:'Hikvision',status:'Online'}
  ];
  return {entries:entries,scan:scan,simulated:true};
}
/* ---------------- Collect Data from NVR + PPM/CRM report ---------------- */
function normalizeSnapshot(snap){
  snap=snap||{};
  var d=snap.device||{};
  return {ok:!!snap.ok,brand:s(snap.brand),site:s(snap.site),
    nvrName:s(snap.nvrName)||'NVR 1',ip:normIp(snap.ip)||s(snap.ip),
    collectedAt:s(snap.collectedAt)||new Date().toISOString(),
    device:{name:s(d.name),model:s(d.model),serial:s(d.serial),firmware:s(d.firmware),
      mac:normMac(d.mac),type:s(d.type)},
    channels:(snap.channels||[]).map(function(c,i){
      return {channel:s(c.channel)||String(i+1),name:s(c.name),ip:normIp(c.ip)||s(c.ip),
        model:s(c.model),serial:s(c.serial),mac:normMac(c.mac),brand:s(c.brand),firmware:s(c.firmware),
        status:/online/i.test(s(c.status))?'Online':(/offline/i.test(s(c.status))?'Offline':'Unknown')};
    }),
    storage:(snap.storage||[]).map(function(h,i){
      return {id:s(h.id)||String(i+1),name:s(h.name)||('HDD '+(i+1)),type:s(h.type),
        status:s(h.status),health:s(h.health)||s(h.status)||'Unknown',
        capacityGB:Number(h.capacityGB)||0,freeGB:Number(h.freeGB)||0,
        usedPercent:Number(h.usedPercent)||0};
    }),
    capacity:parseInt(snap.capacity||(d.channels),10)||0,
    backupDays:(snap.backupDays==null?null:Number(snap.backupDays)),
    backupNote:s(snap.backupNote),message:s(snap.message),
    warnings:(snap.warnings||[]).map(s),simulated:!!snap.simulated};
}
function snapshotKey(snap){
  snap=normalizeSnapshot(snap);
  return (snap.site||'site').toLowerCase()+'|'+(normSerial(snap.device.serial)||snap.ip||snap.nvrName.toLowerCase());
}
function channelsToEntries(snap){
  snap=normalizeSnapshot(snap);
  return snap.channels.map(function(c){
    return {nvr:snap.nvrName,channel:c.channel,status:c.status,ip:c.ip,name:c.name,
      model:c.model,serial:c.serial,mac:c.mac||'',brand:c.brand||snap.brand,
      idf:c.idf||'',capacity:snap.capacity||0};
  }).filter(function(e){return e.ip||normSerial(e.serial)||e.name;});
}

/* MQB 4 (2026-12-21): Hikvision InputProxy gives IP/name/status only, no
   serial/model. The SADP/ONVIF scan on the same laptop has them, so merge
   scan rows into collected channels by IP before cards/report/save. */
function mergeSnapshotWithScan(snap,devices){
  snap=normalizeSnapshot(snap);
  var byIp={};
  (devices||[]).forEach(function(d){
    var n=normDevice(d);
    if(n.ip&&(n.serial||n.model)&&!byIp[n.ip])byIp[n.ip]=n;
  });
  snap.channels.forEach(function(c){
    var d=byIp[c.ip];if(!d)return;
    if(!c.serial&&d.serial)c.serial=d.serial;
    if(!c.model&&d.model)c.model=d.model;
    if(!c.mac&&d.mac)c.mac=d.mac;
    if(!c.brand&&d.brand)c.brand=d.brand;
  });
  return snap;
}
function channelKey(c){
  return normSerial(c.serial)||('ch'+s(c.channel))||s(c.ip);
}
function compareSnapshots(prev,curr){
  var out={newOffline:[],ipChanged:[],newCameras:[],backOnline:[],removed:[]};
  if(!prev||!curr)return out;
  var p=normalizeSnapshot(prev),c=normalizeSnapshot(curr);
  var prevByKey={},prevByChannel={};
  p.channels.forEach(function(ch){prevByKey[channelKey(ch)]=ch;prevByChannel[s(ch.channel)]=ch;});
  var seen={};
  c.channels.forEach(function(ch){
    var old=prevByKey[channelKey(ch)]||prevByChannel[s(ch.channel)];
    if(!old){out.newCameras.push(ch);return;}
    seen[s(old.channel)]=1;
    if(old.status==='Online'&&ch.status==='Offline')out.newOffline.push(ch);
    if(old.status==='Offline'&&ch.status==='Online')out.backOnline.push(ch);
    if(old.ip&&ch.ip&&old.ip!==ch.ip)out.ipChanged.push({channel:ch.channel,name:ch.name,oldIp:old.ip,newIp:ch.ip});
  });
  p.channels.forEach(function(ch){if(!seen[s(ch.channel)])out.removed.push(ch);});
  return out;
}
function snapshotTotals(snap){
  snap=normalizeSnapshot(snap);
  var online=snap.channels.filter(function(c){return c.status==='Online';}).length;
  var offline=snap.channels.filter(function(c){return c.status==='Offline';}).length;
  var lay=channelLayout(snap.channels,snap.capacity||(snap.device&&snap.device.channels));
  return {total:lay.added,online:online,offline:offline,capacity:lay.capacity,empty:lay.empty,
    unknown:lay.added-online-offline};
}
function ppmReportRows(snap,diff,idfs){
  snap=normalizeSnapshot(snap);
  var t=snapshotTotals(snap);
  var rows=[
    ['PPM / CRM Report',''],
    ['Site',snap.site||'N/A'],
    ['Date',snap.collectedAt],
    ['NVR',snap.nvrName+' ('+snap.ip+')'],
    ['Brand',snap.brand],
    ['NVR Model',snap.device.model||'N/A'],
    ['NVR Serial',snap.device.serial||'N/A'],
    ['Firmware',snap.device.firmware||'N/A'],
    ['Total Cameras',t.total],
    ['Online',t.online],
    ['Offline',t.offline],
    ['Unknown Status',t.unknown],
    ['Backup Days',snap.backupDays==null?'N/A':snap.backupDays],
    ['Backup Note',snap.backupNote||'']
  ];
  snap.storage.forEach(function(h){
    rows.push(['HDD '+h.id+' Health',h.health+' | Capacity '+h.capacityGB+' GB | Free '+h.freeGB+' GB | Used '+h.usedPercent+'%']);
  });
  if(!snap.storage.length)rows.push(['HDD Health','N/A']);
  var idfRows=idfList({idfs:idfs});
  if(idfRows.length){
    rows.push(['',''],['IDF Locations','']);
    idfRows.forEach(function(x){rows.push([x.name||'IDF',idfSummaryText(x)]);});
  }
  rows.push(['',''],['Channel','Name','IP','Brand','Model','Serial Number','MAC','Status']);
  snap.channels.forEach(function(c){
    rows.push([c.channel,c.name,c.ip,c.brand||snap.brand,c.model,c.serial,c.mac,c.status]);
  });
  var offline=snap.channels.filter(function(c){return c.status==='Offline';});
  rows.push(['',''],['Offline List','Channel','Name','IP']);
  if(offline.length)offline.forEach(function(c){rows.push(['',c.channel,c.name,c.ip]);});
  else rows.push(['','None','','']);
  if(diff){
    rows.push(['',''],['Changes Since Previous Snapshot','']);
    rows.push(['New Offline',diff.newOffline.map(function(c){return 'Ch '+c.channel+' '+(c.name||c.ip);}).join('; ')||'None']);
    rows.push(['IP Changed',diff.ipChanged.map(function(c){return 'Ch '+c.channel+' '+c.oldIp+' -> '+c.newIp;}).join('; ')||'None']);
    rows.push(['New Cameras',diff.newCameras.map(function(c){return 'Ch '+c.channel+' '+(c.name||c.ip);}).join('; ')||'None']);
    rows.push(['Back Online',diff.backOnline.map(function(c){return 'Ch '+c.channel+' '+(c.name||c.ip);}).join('; ')||'None']);
  }
  if(snap.simulated)rows.unshift(['SIMULATED DATA','Test sample — not real site data']);
  return rows;
}
function ppmReportCsv(snap,diff,idfs){
  return ppmReportRows(snap,diff,idfs).map(function(r){return r.map(csvCell).join(',');}).join('\n')+'\n';
}
function ppmReportExcel(snap,diff,idfs){
  /* SpreadsheetML (.xls) - opens in Excel, no library needed. */
  function cell(v){
    var x=esc(v);
    return '<Cell><Data ss:Type="'+(typeof v==='number'?'Number':'String')+'">'+x+'</Data></Cell>';
  }
  var rows=ppmReportRows(snap,diff,idfs).map(function(r){
    return '<Row>'+r.map(cell).join('')+'</Row>';
  }).join('');
  return '<?xml version="1.0" encoding="UTF-8"?>\n'+
    '<?mso-application progid="Excel.Sheet"?>\n'+
    '<Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet" '+
    'xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">'+
    '<Worksheet ss:Name="PPM Report"><Table>'+rows+'</Table></Worksheet></Workbook>\n';
}
function snapshotSummary(snap,diff){
  snap=normalizeSnapshot(snap);
  var t=snapshotTotals(snap);
  var hdd=snap.storage.length?snap.storage.map(function(h){
    return h.name+' '+h.health+' ('+h.capacityGB+' GB, free '+h.freeGB+' GB)';}).join('; ')
    :'HDD health not available from API';
  var txt=(snap.site?snap.site+' — ':'')+snap.nvrName+' '+(snap.device.model||snap.brand)+
    ': total '+t.total+' added of '+t.capacity+' channels, online '+t.online+', offline '+t.offline+', empty '+t.empty+
    '. HDD: '+hdd+'. Backup days: '+(snap.backupDays==null?'not available':snap.backupDays)+'.';
  if(diff&&(diff.newOffline.length||diff.ipChanged.length||diff.newCameras.length)){
    txt+=' Pichli snapshot se: new offline '+diff.newOffline.length+
      ', IP changed '+diff.ipChanged.length+', new camera '+diff.newCameras.length+'.';
  }
  return txt;
}
function simulatedCollect(){
  var prev={ok:true,brand:'Hikvision',site:'SIMULATED Site',nvrName:'NVR 1',ip:'192.168.1.200',
    collectedAt:'2026-12-01T10:00:00Z',simulated:true,
    device:{name:'NVR',model:'DS-7732NI-K4',serial:'DS7732NI20240101SIM001',firmware:'V4.74.210',mac:'94:E1:AC:00:02:00',type:'NVR'},
    channels:[
      {channel:'1',name:'Gate Camera',ip:'192.168.1.101',model:'DS-2CD2043G2-I',serial:'DS2CD2043G2I20240101AA001',status:'Online'},
      {channel:'2',name:'Parking Camera',ip:'192.168.1.102',model:'DS-2CD2143G2-I',serial:'DS2CD2143G2I20240101AA002',status:'Online'},
      {channel:'3',name:'Store Camera',ip:'192.168.1.103',model:'IPC-HFW2431S',serial:'DHIPC20240101BB003',status:'Online'}
    ],
    storage:[{id:'1',name:'HDD 1',type:'SATA',status:'ok',health:'Healthy',capacityGB:3726,freeGB:410,usedPercent:89}],
    backupDays:18.5,backupNote:'Estimate (SIMULATED).',message:'',warnings:[]};
  var curr=JSON.parse(JSON.stringify(prev));
  curr.collectedAt=new Date().toISOString();
  curr.channels[1].ip='192.168.1.150';
  curr.channels[2].status='Offline';
  curr.channels.push({channel:'4',name:'Office Camera',ip:'192.168.1.105',model:'IPC3245',serial:'UNV20240101CC005',status:'Online'});
  curr.backupDays=21.5;
  curr.backupNote='Estimate: sab se purani recording mili (SIMULATED).';
  curr.message='SIMULATED collect — test sample, not real NVR data.';
  return {previous:prev,current:curr};
}
/* ---------------- Total Report workbook (.xlsx, real Excel file) ----------------
   Minimal xlsx writer: stored (uncompressed) zip entries + sheet XML with
   inline strings. Same code on laptop + Android, no library. */
var CRC_TABLE=null;
function crc32(bytes){
  if(!CRC_TABLE){
    CRC_TABLE=[];
    for(var n=0;n<256;n++){
      var c=n;
      for(var k=0;k<8;k++)c=(c&1)?(0xEDB88320^(c>>>1)):(c>>>1);
      CRC_TABLE[n]=c>>>0;
    }
  }
  var crc=0xFFFFFFFF;
  for(var i=0;i<bytes.length;i++)crc=CRC_TABLE[(crc^bytes[i])&0xFF]^(crc>>>8);
  return (crc^0xFFFFFFFF)>>>0;
}
function zipStore(files){
  /* files: [{name, data:Uint8Array}] -> Uint8Array zip (stored, no compression) */
  var enc=new TextEncoder(),chunks=[],central=[],offset=0;
  function u16(v){return [v&255,(v>>8)&255];}
  function u32(v){return [v&255,(v>>8)&255,(v>>16)&255,(v>>24)&255];}
  files.forEach(function(f){
    var nameBytes=enc.encode(f.name),crc=crc32(f.data),size=f.data.length;
    var local=new Uint8Array([].concat(u32(0x04034b50),u16(20),u16(0x0800),u16(0),
      u16(0),u16(0x21),u32(crc),u32(size),u32(size),u16(nameBytes.length),u16(0)));
    chunks.push(local,nameBytes,f.data);
    var cen=new Uint8Array([].concat(u32(0x02014b50),u16(20),u16(20),u16(0x0800),u16(0),
      u16(0),u16(0x21),u32(crc),u32(size),u32(size),u16(nameBytes.length),
      u16(0),u16(0),u16(0),u16(0),u32(0),u32(offset)));
    central.push(cen,nameBytes);
    offset+=local.length+nameBytes.length+size;
  });
  var centralSize=central.reduce(function(a,c){return a+c.length;},0);
  var end=new Uint8Array([].concat(u32(0x06054b50),u16(0),u16(0),u16(files.length),
    u16(files.length),u32(centralSize),u32(offset),u16(0)));
  var all=chunks.concat(central,[end]);
  var total=all.reduce(function(a,c){return a+c.length;},0);
  var out=new Uint8Array(total),pos=0;
  all.forEach(function(c){out.set(c,pos);pos+=c.length;});
  return out;
}
function xmlEsc(v){
  return s(v).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')
    .replace(/"/g,'&quot;');
}
function colName(i){
  var name='';i+=1;
  while(i>0){var r=(i-1)%26;name=String.fromCharCode(65+r)+name;i=Math.floor((i-1)/26);}
  return name;
}
var XLSX_STYLES='<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'+
'<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'+
'<fonts count="8">'+
'<font><sz val="11"/><name val="Calibri"/></font>'+
'<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>'+
'<font><b/><sz val="16"/><color rgb="FF0B4F3A"/><name val="Calibri"/></font>'+
'<font><b/><sz val="11"/><name val="Calibri"/></font>'+
'<font><b/><sz val="11"/><color rgb="FF137333"/><name val="Calibri"/></font>'+
'<font><b/><sz val="11"/><color rgb="FFB3261E"/><name val="Calibri"/></font>'+
'<font><sz val="11"/><color rgb="FF444444"/><name val="Calibri"/></font>'+
'<font><b/><sz val="11"/><color rgb="FF92400E"/><name val="Calibri"/></font>'+
'</fonts>'+
'<fills count="11"><fill><patternFill patternType="none"/></fill>'+
'<fill><patternFill patternType="gray125"/></fill>'+
'<fill><patternFill patternType="solid"><fgColor rgb="FF0B6B4F"/><bgColor rgb="FF0B6B4F"/></patternFill></fill>'+
'<fill><patternFill patternType="solid"><fgColor rgb="FFEAF4F0"/><bgColor rgb="FFEAF4F0"/></patternFill></fill>'+
'<fill><patternFill patternType="solid"><fgColor rgb="FFD9EAD3"/><bgColor rgb="FFD9EAD3"/></patternFill></fill>'+
'<fill><patternFill patternType="solid"><fgColor rgb="FFDCFCE7"/><bgColor rgb="FFDCFCE7"/></patternFill></fill>'+
'<fill><patternFill patternType="solid"><fgColor rgb="FFFEE2E2"/><bgColor rgb="FFFEE2E2"/></patternFill></fill>'+
'<fill><patternFill patternType="solid"><fgColor rgb="FFFEF3C7"/><bgColor rgb="FFFEF3C7"/></patternFill></fill>'+
'<fill><patternFill patternType="solid"><fgColor rgb="FFBBF7D0"/><bgColor rgb="FFBBF7D0"/></patternFill></fill>'+
'<fill><patternFill patternType="solid"><fgColor rgb="FFFECACA"/><bgColor rgb="FFFECACA"/></patternFill></fill>'+
'<fill><patternFill patternType="solid"><fgColor rgb="FFFDE68A"/><bgColor rgb="FFFDE68A"/></patternFill></fill>'+
'</fills>'+
'<borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border>'+
'<border><left style="thin"><color rgb="FFB7C9C0"/></left><right style="thin"><color rgb="FFB7C9C0"/></right>'+
'<top style="thin"><color rgb="FFB7C9C0"/></top><bottom style="thin"><color rgb="FFB7C9C0"/></bottom><diagonal/></border></borders>'+
'<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'+
'<cellXfs count="21">'+
'<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'+
'<xf numFmtId="0" fontId="2" fillId="0" borderId="0" xfId="0" applyFont="1"><alignment vertical="center"/></xf>'+
'<xf numFmtId="0" fontId="6" fillId="0" borderId="0" xfId="0" applyFont="1"><alignment vertical="center"/></xf>'+
'<xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>'+
'<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1" applyAlignment="1"><alignment vertical="center"/></xf>'+
'<xf numFmtId="0" fontId="0" fillId="3" borderId="1" xfId="0" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="center"/></xf>'+
'<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>'+
'<xf numFmtId="0" fontId="0" fillId="3" borderId="1" xfId="0" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>'+
'<xf numFmtId="0" fontId="4" fillId="0" borderId="1" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>'+
'<xf numFmtId="0" fontId="5" fillId="0" borderId="1" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>'+
'<xf numFmtId="0" fontId="3" fillId="4" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>'+
'<xf numFmtId="0" fontId="3" fillId="0" borderId="0" xfId="0" applyFont="1"/>'+
'<xf numFmtId="0" fontId="0" fillId="5" borderId="1" xfId="0" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="center"/></xf>'+
'<xf numFmtId="0" fontId="0" fillId="6" borderId="1" xfId="0" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="center"/></xf>'+
'<xf numFmtId="0" fontId="0" fillId="7" borderId="1" xfId="0" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="center"/></xf>'+
'<xf numFmtId="0" fontId="4" fillId="8" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>'+
'<xf numFmtId="0" fontId="5" fillId="9" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>'+
'<xf numFmtId="0" fontId="7" fillId="10" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>'+
'<xf numFmtId="0" fontId="0" fillId="5" borderId="1" xfId="0" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>'+
'<xf numFmtId="0" fontId="0" fillId="6" borderId="1" xfId="0" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>'+
'<xf numFmtId="0" fontId="0" fillId="7" borderId="1" xfId="0" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>'+
'</cellXfs>'+
'<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>';
function sheetXml(sh){
  var rows=sh.rows||[],widths=sh.widths||[],headerRow=(sh.headerRow==null?-1:sh.headerRow);
  var ncols=widths.length;
  rows.forEach(function(r){ncols=Math.max(ncols,(r||[]).length);});
  var out=['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
    '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">',
    '<sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>'];
  if(headerRow>=0){
    out.push('<sheetViews><sheetView workbookViewId="0"><pane ySplit="'+(headerRow+1)+
      '" topLeftCell="A'+(headerRow+2)+'" activePane="bottomLeft" state="frozen"/>'+
      '<selection pane="bottomLeft" activeCell="A'+(headerRow+2)+'" sqref="A'+(headerRow+2)+'"/>'+
      '</sheetView></sheetViews>');
  }
  out.push('<cols>');
  for(var ci=0;ci<ncols;ci++){
    /* Auto-adjust: width from actual content only. The header wraps, so it
       counts at most 10 chars; an empty / N/A column stays narrow. */
    var maxLen=0;
    rows.forEach(function(r,ri){
      if(ri<headerRow)return;
      if(/^(total|grand total)$/i.test(s((r||[])[0])))return; /* total text must not widen columns */
      var len=s((r||[])[ci]).length;
      if(ri===headerRow)len=Math.min(len,10);
      if(len>maxLen)maxLen=len;
    });
    var fit=Math.max(7,Math.min(52,Math.ceil(maxLen*1.12)+2));
    out.push('<col min="'+(ci+1)+'" max="'+(ci+1)+'" width="'+fit+'" customWidth="1"/>');
  }
  out.push('</cols><sheetData>');
  rows.forEach(function(row,ri){
    var ht=ri===0?' ht="20" customHeight="1"':(ri<headerRow?' ht="15" customHeight="1"':(ri===headerRow?' ht="26" customHeight="1"':' ht="15" customHeight="1"'));
    out.push('<row r="'+(ri+1)+'"'+ht+'>');
    var isTotal=headerRow>=0&&ri>headerRow&&/^(total|grand total)$/i.test(s((row||[])[0]));
    var rowSt='';(row||[]).forEach(function(v){if(/^(live|online)$/i.test(s(v)))rowSt='Live';
      else if(/^offline$/i.test(s(v)))rowSt='Offline';else if(/^empty$/i.test(s(v)))rowSt='Empty';});
    var headRow=headerRow>=0?rows[headerRow]:[];
    for(var c=0;c<ncols;c++){
      var val=(row||[])[c];
      var ref=colName(c)+(ri+1),style;
      if(ri===0)style=1;
      else if(ri<headerRow)style=(c===0?11:2);
      else if(ri===headerRow)style=3;
      else if(isTotal)style=10;
      else if(/^(live|online)$/i.test(s(val)))style=15;
      else if(/^offline$/i.test(s(val)))style=16;
      else if(/^empty$/i.test(s(val)))style=17;
      else if(rowSt){
        var center2=(typeof val==='number')||c===0||/^\d{1,3}(\.\d{1,3}){3}$/.test(s(val));
        style=center2?(rowSt==='Live'?18:rowSt==='Offline'?19:20)
                     :(rowSt==='Live'?12:rowSt==='Offline'?13:14);
      }
      else if(/^(live|offline|empty)$/i.test(s(headRow[c]))&&typeof val==='number')
        style=/^live$/i.test(s(headRow[c]))?18:/^offline$/i.test(s(headRow[c]))?19:20;
      else{
        var center=(typeof val==='number')||c===0||/^\d{1,3}(\.\d{1,3}){3}$/.test(s(val));
        style=center?(((ri-headerRow)%2===0)?7:6):(((ri-headerRow)%2===0)?5:4);
      }
      if(val==null||val===''){
        if(ri>=headerRow&&headerRow>=0)out.push('<c r="'+ref+'" s="'+style+'"/>');
        continue;
      }
      if(typeof val==='number'&&isFinite(val)){
        out.push('<c r="'+ref+'" s="'+style+'"><v>'+val+'</v></c>');
      }else{
        out.push('<c r="'+ref+'" s="'+style+'" t="inlineStr"><is><t xml:space="preserve">'+
          xmlEsc(val)+'</t></is></c>');
      }
    }
    out.push('</row>');
  });
  out.push('</sheetData>');
  if(headerRow>=0&&rows.length>headerRow+1){
    out.push('<autoFilter ref="A'+(headerRow+1)+':'+colName(ncols-1)+rows.length+'"/>');
  }
  if(ncols>1){
    var merges=[];
    for(var mi=0;mi<Math.max(headerRow,1);mi++)merges.push('<mergeCell ref="A'+(mi+1)+':'+colName(ncols-1)+(mi+1)+'"/>');
    out.push('<mergeCells count="'+merges.length+'">'+merges.join('')+'</mergeCells>');
  }
  out.push('<pageSetup orientation="landscape" paperSize="9" fitToWidth="1" fitToHeight="0"/>');
  out.push('<pageMargins left="0.35" right="0.35" top="0.5" bottom="0.5" header="0.3" footer="0.3"/>');
  out.push('<headerFooter><oddFooter><C>Page &amp;P of &amp;N</C></oddFooter></headerFooter>');
  out.push('</worksheet>');
  return out.join('');
}
function buildXlsx(sheets){
  /* sheets: [{name, rows:[[cell,...],...]}] -> Uint8Array .xlsx */
  var enc=new TextEncoder();
  var used={},clean=sheets.map(function(sh,i){
    var name=s(sh.name).replace(/[\\\/\?\*\[\]:]/g,' ').trim().slice(0,31)||('Sheet '+(i+1));
    var base=name,n=2;
    while(used[name.toLowerCase()]){name=(base.slice(0,28)+' '+n);n++;}
    used[name.toLowerCase()]=1;
    return {name:name,rows:sh.rows||[],widths:sh.widths||[],headerRow:sh.headerRow};
  });
  var contentTypes='<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'+
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'+
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'+
    '<Default Extension="xml" ContentType="application/xml"/>'+
    '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'+
    clean.map(function(sh,i){
      return '<Override PartName="/xl/worksheets/sheet'+(i+1)+'.xml" '+
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>';
    }).join('')+
    '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>';
  var rels='<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'+
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'+
    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>';
  var workbook='<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'+
    '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '+
    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'+
    clean.map(function(sh,i){
      return '<sheet name="'+xmlEsc(sh.name)+'" sheetId="'+(i+1)+'" r:id="rId'+(i+1)+'"/>';
    }).join('')+'</sheets></workbook>';
  var workbookRels='<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'+
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'+
    clean.map(function(sh,i){
      return '<Relationship Id="rId'+(i+1)+'" '+
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '+
        'Target="worksheets/sheet'+(i+1)+'.xml"/>';
    }).join('')+
    '<Relationship Id="rId'+(clean.length+1)+'" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>';
  var files=[
    {name:'[Content_Types].xml',data:enc.encode(contentTypes)},
    {name:'_rels/.rels',data:enc.encode(rels)},
    {name:'xl/workbook.xml',data:enc.encode(workbook)},
    {name:'xl/_rels/workbook.xml.rels',data:enc.encode(workbookRels)}
  ];
  files.push({name:'xl/styles.xml',data:enc.encode(XLSX_STYLES)});
  clean.forEach(function(sh,i){
    files.push({name:'xl/worksheets/sheet'+(i+1)+'.xml',data:enc.encode(sheetXml(sh))});
  });
  return zipStore(files);
}
/* Total report data: latest snapshot per NVR (collect) and/or imported
   entries grouped by NVR. compareResult rows feed Duplicate/IP-Changed. */
function totalReportSheets(snapshots,entries,compareResult,meta){
  meta=meta||{};
  var snaps=(snapshots||[]).map(normalizeSnapshot).filter(function(x){return x.channels.length||x.device.model;});
  var byNvr={};
  snaps.forEach(function(snap){byNvr[snap.nvrName]=snap;});
  var entryGroups={};
  (entries||[]).forEach(function(e){
    var nvr=s(e.nvr)||'NVR 1';
    (entryGroups[nvr]=entryGroups[nvr]||[]).push(e);
  });
  var nvrNames={};
  Object.keys(byNvr).forEach(function(k){nvrNames[k]=1;});
  Object.keys(entryGroups).forEach(function(k){nvrNames[k]=1;});
  var names=Object.keys(nvrNames).sort();
  var site=meta.site||(snaps[0]&&snaps[0].site)||'';
  var date=meta.date||new Date().toISOString();
  var simulated=!!meta.simulated||snaps.some(function(x){return x.simulated;});
  var dateOnly=s(date).slice(0,10);
  var summary=[];
  summary.push(['AinV Solution — Total Report'+(simulated?'  (SIMULATED DATA — test sample)':'')]);
  summary.push(['Site: '+(site||'N/A')+'    Date: '+dateOnly]);
  summary.push(['NVR','Brand','Model','Serial','Firmware / Version','IP','Channels','Added','Live','Offline','Empty',
     'HDD Health','HDD Capacity (GB)','HDD Free (GB)','Backup Days','Collected At']);
  var sheets=[{name:'Summary',rows:summary,headerRow:2},
    {name:'IDF Locations',rows:idfReportRows(meta.idfs,site,dateOnly),headerRow:2}];
  var offlineRows=[['Offline Cameras'],['Site: '+(site||'N/A')+'    Date: '+dateOnly],
    ['NVR','No','Status','Name','IP','Model','Serial Number']];
  var emptyRows=[['Empty Channels (nothing added)'],['Site: '+(site||'N/A')+'    Date: '+dateOnly],
    ['NVR','No','Status','Name','IP','Model','Serial Number']];
  var offlineSeen={};
  function addOffline(nvr,c){
    var key=nvr+'|'+s(c.channel)+'|'+s(c.ip)+'|'+normSerial(c.serial);
    if(offlineSeen[key])return;offlineSeen[key]=1;
    offlineRows.push([nvr,c.channel,'Offline',c.name||'N/A',c.ip||'N/A',c.model||'N/A',c.serial||'N/A']);
  }
  names.forEach(function(name){
    var snap=byNvr[name];
    var channels,total,online,offline,lay;
    if(snap){
      lay=channelLayout(snap.channels,snap.capacity);
      channels=lay.rows;total=lay.added;online=lay.live;offline=lay.offline;
      var hddHealth=snap.storage.length?snap.storage.map(function(h){
        return h.name+': '+h.health;}).join('; '):'N/A';
      var hddCap=snap.storage.reduce(function(a,h){return a+(h.capacityGB||0);},0);
      var hddFree=snap.storage.reduce(function(a,h){return a+(h.freeGB||0);},0);
      summary.push([name,snap.brand||'N/A',snap.device.model||'N/A',snap.device.serial||'N/A',
        snap.device.firmware||'N/A',snap.ip||'N/A',lay.capacity,total,online,offline,lay.empty,hddHealth,
        snap.storage.length?Math.round(hddCap*10)/10:'N/A',
        snap.storage.length?Math.round(hddFree*10)/10:'N/A',
        snap.backupDays==null?'N/A':snap.backupDays,snap.collectedAt||'N/A']);
    }else{
      lay=channelLayout(entryGroups[name]||[]);
      channels=lay.rows;total=lay.added;online=lay.live;offline=lay.offline;
      summary.push([name,'N/A','N/A','N/A','N/A','N/A',lay.capacity,total,online,offline,lay.empty,
        'N/A','N/A','N/A','N/A','N/A']);
    }
    var rows=[[name+' — Cameras'],
      ['Site: '+(site||'N/A')+'    Date: '+dateOnly+'    Channels: '+lay.capacity+'    Added: '+total+
       '    Live: '+online+'    Offline: '+offline+'    Empty: '+lay.empty],
      ['No','Status','IP','Name','Model','Serial Number','MAC']];
    channels.forEach(function(c){
      rows.push([c.channel,c.status,c.ip||'N/A',c.name||'N/A',c.model||'N/A',c.serial||'N/A',c.mac||'N/A']);
      if(c.status==='Offline')addOffline(name,c);
      if(c.status==='Empty')emptyRows.push([name,c.channel,'Empty','N/A','N/A','N/A','N/A']);
    });
    rows.push(['Total',online+' Live / '+offline+' Offline / '+lay.empty+' Empty','',
      total+' added of '+lay.capacity+' channels','','']);
    sheets.push({name:name,rows:rows,headerRow:2});
  });
  if(compareResult&&compareResult.rows){
    compareResult.rows.forEach(function(r){
      if(r.category==='In NVR Not on Network'){
        addOffline(r.nvr||'',{channel:r.channel,name:r.name,ip:r.oldIp||r.ip,
          model:r.model,serial:r.serial});
      }
    });
  }
  if(offlineRows.length===3)offlineRows.push(['None','','','','','','']);
  offlineRows.push(['Total','','Offline',''+(offlineRows.length-3-(offlineRows[3][0]==='None'?1:0))+' cameras','','','']);
  sheets.push({name:'Offline',rows:offlineRows,headerRow:2});
  if(emptyRows.length===3)emptyRows.push(['None','','','','','','']);
  emptyRows.push(['Total','','Empty',''+(emptyRows.length-3-(emptyRows[3][0]==='None'?1:0))+' channels','','','']);
  sheets.push({name:'Empty Channels',rows:emptyRows,headerRow:2});
  var dupRows=[['Duplicate / IP Changed'],['Site: '+(site||'N/A')+'    Date: '+dateOnly],
    ['Type','NVR / Channel','Name','Old IP','New IP','Serial Number','Detail']];
  if(compareResult&&compareResult.rows){
    compareResult.rows.forEach(function(r){
      if(r.category==='Duplicate'||r.category==='IP Changed'||r.category==='Same IP'){
        dupRows.push([r.category,r.locations||((r.nvr||'')+(r.channel?' / Ch '+r.channel:'')),
          cleanCamName(r.name||'')||'N/A',r.oldIp||'N/A',r.newIp||'N/A',r.serial||'N/A',r.detail||'N/A']);
      }
    });
  }
  if(dupRows.length===3)dupRows.push(['None','','','','','','No Duplicate or IP Changed']);
  sheets.push({name:'Duplicate-IP Changed',rows:dupRows,headerRow:2});
  var gt=0,gl=0,go=0,gc=0,ge=0;
  summary.slice(3).forEach(function(r){gc+=r[6]||0;gt+=r[7]||0;gl+=r[8]||0;go+=r[9]||0;ge+=r[10]||0;});
  summary[1]=['Site: '+(site||'N/A')+'    Date: '+dateOnly+'    Channels: '+gc+'    Added: '+gt+
    '    Live: '+gl+'    Offline: '+go+'    Empty: '+ge+
    '    (Green = Live, Red = Offline, Yellow = Empty channel)'];
  summary.push(['Total','','','','','',gc,gt,gl,go,ge,'','','','','']);
  return sheets;
}
function buildTotalReportXlsx(snapshots,entries,compareResult,meta){
  return buildXlsx(totalReportSheets(snapshots,entries,compareResult,meta));
}

/* ---------------- Site PDF report: proper table grid ----------------
   A4 landscape, emerald header row repeated on every page, alternating
   rows, Live green / Offline red, page numbers, separate page per NVR. */
function pdfEsc2(t){
  return String(t==null?'':t).replace(/[^\x20-\x7E]/g,'-')
    .replace(/\\/g,'\\\\').replace(/\(/g,'\\(').replace(/\)/g,'\\)');
}
function buildSitePdfData(name,rec,sum){
  rec=rec||{};sum=sum||{};
  var entries=(rec.entries||[]).slice();
  var byNvr={};
  entries.forEach(function(e){var n=s(e.nvr)||'NVR 1';(byNvr[n]=byNvr[n]||[]).push(e);});
  var nvrNames=Object.keys(byNvr).sort(function(a,b){
    return (parseInt(a.replace(/\D+/g,''),10)||0)-(parseInt(b.replace(/\D+/g,''),10)||0)||a.localeCompare(b);});
  var date=(rec.savedAt?String(rec.savedAt).slice(0,10):new Date().toISOString().slice(0,10));
  var W=842,H=595,M=36;
  var heads=['No','Status','IP','Name','Model','Serial Number'];
  /* Auto-adjust columns from actual content: empty/N/A columns narrow,
     long serial/name columns wide, scaled to the full table width. */
  function autoCols(allRows,heads2,flex){
    var want=heads2.map(function(h,i){
      var m=Math.min(s(h).length,12);
      allRows.forEach(function(r){m=Math.max(m,s(r[i]).length);});
      return Math.max(34,Math.min(300,m*5.6+12));
    });
    var total=W-2*M,sum=want.reduce(function(a,b){return a+b;},0);
    if(sum<total){
      var flexSum=flex.reduce(function(a,i){return a+want[i];},0)||1;
      flex.forEach(function(i){want[i]+=(total-sum)*want[i]/flexSum;});
    }else if(sum>total){
      want=want.map(function(w){return Math.max(30,w*total/sum);});
      var s2=want.reduce(function(a,b){return a+b;},0);
      want[want.length-1]+=total-s2;
    }
    return want.map(function(w){return Math.round(w);});
  }
  var layouts={};nvrNames.forEach(function(n){layouts[n]=channelLayout(byNvr[n]);});
  var layTot={capacity:0,added:0,live:0,offline:0,empty:0};
  nvrNames.forEach(function(n){var L=layouts[n];layTot.capacity+=L.capacity;layTot.added+=L.added;
    layTot.live+=L.live;layTot.offline+=L.offline;layTot.empty+=L.empty;});
  var allCamRows=entries.map(function(e){
    return [e.nvr+' / '+e.channel,'Offline',e.ip||'N/A',e.name||'N/A',e.model||'N/A',e.serial||'N/A'];});
  var cols=autoCols(allCamRows,heads,[3,4,5]);
  var pages=[];
  function trunc(txt,max){txt=s(txt);return txt.length>max?txt.slice(0,max-1)+'~':txt;}
  function headerBlock(ops,title,sub){
    ops.push('0.043 0.42 0.31 rg 0 '+(H-58)+' '+W+' 58 re f');
    ops.push('1 1 1 rg BT /F2 17 Tf '+M+' '+(H-36)+' Td ('+pdfEsc2(title)+') Tj ET');
    ops.push('BT /F1 10 Tf '+M+' '+(H-51)+' Td ('+pdfEsc2(sub)+') Tj ET');
    ops.push('0 0 0 rg');
  }
  function tablePage(title,sub,rows){
    var perPage=26;
    for(var start=0;start<Math.max(rows.length,1);start+=perPage){
      var ops=[],y=H-84;
      headerBlock(ops,title,sub+(rows.length>perPage?'   (rows '+(start+1)+'-'+Math.min(start+perPage,rows.length)+' of '+rows.length+')':''));
      var x=M;
      ops.push('0.043 0.42 0.31 rg '+M+' '+(y-18)+' '+(W-2*M)+' 18 re f');
      ops.push('1 1 1 rg');
      heads.forEach(function(h,i){
        ops.push('BT /F2 10 Tf '+(x+5)+' '+(y-13)+' Td ('+pdfEsc2(h)+') Tj ET');x+=cols[i];});
      ops.push('0 0 0 rg');
      y-=18;
      var slice=rows.slice(start,start+perPage);
      if(!slice.length)slice=[['N/A','N/A','N/A','No cameras','N/A','N/A']];
      slice.forEach(function(r,ri){
        var rh=15; y-=rh;
        var rowBg=/^live$/i.test(s(r[1]))?'0.863 0.988 0.906 rg':
          /^offline$/i.test(s(r[1]))?'0.996 0.886 0.886 rg':
          /^empty$/i.test(s(r[1]))?'0.996 0.953 0.780 rg':
          (ri%2===1?'0.918 0.957 0.941 rg':'');
        if(rowBg)ops.push(rowBg+' '+M+' '+y+' '+(W-2*M)+' '+rh+' re f');
        var cx=M;
        r.forEach(function(val,i){
          var max=Math.max(4,Math.floor((cols[i]-10)/5.2));
          var col=(i===1&&/^live$/i.test(s(val)))?'0.07 0.45 0.2 rg':
                  (i===1&&/^offline$/i.test(s(val)))?'0.7 0.15 0.12 rg':
                  (i===1&&/^empty$/i.test(s(val)))?'0.57 0.25 0.05 rg':'0 0 0 rg';
          ops.push(col+' BT /F'+(i===1?'2':'1')+' 9.5 Tf '+(cx+5)+' '+(y+4)+' Td ('+
            pdfEsc2(trunc(val,max))+') Tj ET');
          cx+=cols[i];
        });
        ops.push('0.72 0.79 0.75 RG 0.5 w '+M+' '+y+' m '+(W-M)+' '+y+' l S');
      });
      var vx=M;
      cols.forEach(function(cw){ops.push('0.72 0.79 0.75 RG 0.5 w '+vx+' '+(H-102)+' m '+vx+' '+y+' l S');vx+=cw;});
      ops.push('0.72 0.79 0.75 RG 0.5 w '+vx+' '+(H-102)+' m '+vx+' '+y+' l S');
      pages.push(ops);
    }
  }
  /* Summary page */
  var ops=[];
  headerBlock(ops,'AinV Solution Site Report — '+name,
    'Date: '+date+(rec.location?'    Location: '+rec.location:'')+
    '    Channels: '+layTot.capacity+'    Added: '+layTot.added+'    Live: '+layTot.live+
    '    Offline: '+layTot.offline+'    Empty: '+layTot.empty+
    '    NVRs: '+sum.nvrCount+'    Duplicate: '+sum.duplicate+'    Same IP: '+sum.sameIp);
  var y=H-110;
  ops.push('BT /F2 13 Tf '+M+' '+y+' Td (Summary by NVR) Tj ET');y-=26;
  var sheads=['NVR','Channels','Added','Live','Offline','Empty','Notes'];
  function noteFor(L){return L.offline?L.offline+' camera(s) need checking':
    (L.empty?L.empty+' channel(s) empty':'All channels live');}
  var scols=autoCols(nvrNames.map(function(n){
    var L=layouts[n];
    return [n,L.capacity,L.added,L.live,L.offline,L.empty,noteFor(L)];
  }),sheads,[0,6]);
  var x=M;
  ops.push('0.043 0.42 0.31 rg '+M+' '+(y-18)+' '+(W-2*M)+' 18 re f 1 1 1 rg');
  sheads.forEach(function(h,i){ops.push('BT /F2 10 Tf '+(x+5)+' '+(y-13)+' Td ('+pdfEsc2(h)+') Tj ET');x+=scols[i];});
  ops.push('0 0 0 rg');y-=18;
  nvrNames.forEach(function(n,ri){
    var L=layouts[n];
    var rh=17;y-=rh;
    if(ri%2===1)ops.push('0.918 0.957 0.941 rg '+M+' '+y+' '+(W-2*M)+' '+rh+' re f');
    var vals=[n,L.capacity,L.added,L.live,L.offline,L.empty,noteFor(L)];
    var cx=M;
    vals.forEach(function(v,i){
      if(i>=3&&i<=5&&v){var bg=i===3?'0.863 0.988 0.906 rg':i===4?'0.996 0.886 0.886 rg':'0.996 0.953 0.780 rg';
        ops.push(bg+' '+cx+' '+y+' '+scols[i]+' '+rh+' re f');}
      var col=i===3?'0.07 0.45 0.2 rg':(i===4&&L.offline?'0.7 0.15 0.12 rg':
        (i===5&&L.empty?'0.57 0.25 0.05 rg':'0 0 0 rg'));
      ops.push(col+' BT /F'+(i===0?'2':'1')+' 10.5 Tf '+(cx+5)+' '+(y+6)+' Td ('+pdfEsc2(v)+') Tj ET');
      cx+=scols[i];
    });
    ops.push('0.72 0.79 0.75 RG 0.5 w '+M+' '+y+' m '+(W-M)+' '+y+' l S');
  });
  var rh2=19;y-=rh2;
  ops.push('0.85 0.92 0.83 rg '+M+' '+y+' '+(W-2*M)+' '+rh2+' re f');
  ['Total',layTot.capacity,layTot.added,layTot.live,layTot.offline,layTot.empty,'Green = Live, Red = Offline, Yellow = Empty'].forEach(function(v,i){
    var cx=M+scols.slice(0,i).reduce(function(a,b){return a+b;},0);
    ops.push('0 0 0 rg BT /F2 11 Tf '+(cx+5)+' '+(y+7)+' Td ('+pdfEsc2(v)+') Tj ET');
  });
  if(rec.notes)ops.push('BT /F1 10 Tf '+M+' '+(y-28)+' Td (Notes: '+pdfEsc2(trunc(rec.notes,110))+') Tj ET');
  pages.push(ops);
  /* One section per NVR, each starting on its own page */
  nvrNames.forEach(function(n){
    var L=layouts[n];
    var rows=L.rows.map(function(c){
      return [c.channel,c.status,c.ip||'N/A',c.name||'N/A',c.model||'N/A',c.serial||'N/A'];
    });
    tablePage(n+' — Cameras','Site: '+name+'    Date: '+date+'    Channels: '+L.capacity+
      '    Added: '+L.added+'    Live: '+L.live+'    Offline: '+L.offline+'    Empty: '+L.empty,rows);
  });
  /* IDF locations page */
  var idfs=idfList(rec);
  if(idfs.length){
    var iops=[],iy=H-110;
    headerBlock(iops,'IDF Locations','Site: '+name+'    Date: '+date+'    IDF: '+idfs.length);
    idfs.forEach(function(x){
      if(iy<90){pages.push(iops);iops=[];iy=H-110;
        headerBlock(iops,'IDF Locations','Site: '+name+'    Date: '+date);}
      iops.push('BT /F2 13 Tf '+M+' '+iy+' Td ('+pdfEsc2(trunc(x.name||'IDF',60))+
        (x.location?' — '+pdfEsc2(trunc(x.location,60)):'')+') Tj ET');iy-=20;
      [['Switch model',x.switchModel],['Switch IP',x.switchIp],['Ports',x.ports],
       ['Cameras / NVR uplink',x.uplink],['Notes',x.notes]].forEach(function(kv){
        if(!kv[1])return;
        iops.push('BT /F1 11 Tf '+(M+14)+' '+iy+' Td ('+pdfEsc2(kv[0]+': '+trunc(kv[1],95))+') Tj ET');iy-=17;
      });
      iy-=12;
    });
    pages.push(iops);
  }
  /* Offline page */
  var off=entries.filter(function(e){return /offline/i.test(e.status||'');});
  tablePage('Offline Cameras','Site: '+name+'    Date: '+date+'    Offline: '+off.length,
    off.map(function(e){return [e.nvr+' / '+e.channel,'Offline',e.ip||'N/A',e.name||'N/A',e.model||'N/A',e.serial||'N/A'];}));
  var emp=[];nvrNames.forEach(function(n){layouts[n].rows.forEach(function(c){
    if(c.status==='Empty')emp.push([n+' / '+c.channel,'Empty','N/A','N/A','N/A','N/A']);});});
  tablePage('Empty Channels','Site: '+name+'    Date: '+date+'    Empty: '+emp.length,emp);
  /* Assemble PDF with page numbers */
  var objs=[];
  function obj(body){objs.push(body);return objs.length;}
  var fontId=obj('<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>');
  var fontBId=obj('<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>');
  var pageIds=[];
  pages.forEach(function(pageOps,pi){
    var stream=pageOps.join('\n')+'\n0.35 0.35 0.35 rg BT /F1 9 Tf '+(W/2-40)+' 22 Td (Page '+(pi+1)+' of '+pages.length+') Tj ET'+
      '\nBT /F1 9 Tf '+M+' 22 Td (AinV Solution — '+pdfEsc2(name)+') Tj ET';
    var contentId=obj('<< /Length '+stream.length+' >>\nstream\n'+stream+'\nendstream');
    pageIds.push(obj('<< /Type /Page /Parent PAGES_ID /MediaBox [0 0 '+W+' '+H+'] '+
      '/Resources << /Font << /F1 '+fontId+' 0 R /F2 '+fontBId+' 0 R >> >> /Contents '+contentId+' 0 R >>'));
  });
  var pagesId=obj('<< /Type /Pages /Kids ['+pageIds.map(function(id){return id+' 0 R';}).join(' ')+'] /Count '+pageIds.length+' >>');
  var catalogId=obj('<< /Type /Catalog /Pages '+pagesId+' 0 R >>');
  var out='%PDF-1.4\n',offsets=[];
  objs.forEach(function(body,i){
    offsets.push(out.length);
    out+=(i+1)+' 0 obj\n'+body.replace('PAGES_ID',pagesId+' 0 R')+'\nendobj\n';
  });
  var xref=out.length;
  out+='xref\n0 '+(objs.length+1)+'\n0000000000 65535 f \n';
  offsets.forEach(function(o){out+=('0000000000'+o).slice(-10)+' 00000 n \n';});
  out+='trailer\n<< /Size '+(objs.length+1)+' /Root '+catalogId+' 0 R >>\nstartxref\n'+xref+'\n%%EOF';
  return new TextEncoder().encode(out);
}

/* ---- Site Vault -> Site Portal (v1.5.12.35) ----
   Vault entries group by site name; each site becomes a Site Portal entry
   with the vault details that fit (device type/name, IP, username, location).
   Passwords are NEVER copied into the plain portal record or any export:
   they stay in the vault, and can be added later in Site Portal Edit with
   the Portal PIN (PIN-encrypted store). collectPending marks the site so
   NVR Collect on site merges into this same entry instead of a duplicate. */
function vaultSiteKey(name){return s(name).toLowerCase().replace(/\s+/g,' ');}
function cleanVaultCred(v){
  var x=s(v);
  if(!x||x==='-'||/^n\/?a$/i.test(x)||/^none$/i.test(x)||/^null$/i.test(x))return '';
  return x;
}
function groupVaultSites(entries){
  var groups={},order=[],skipped=0;
  (entries||[]).forEach(function(e){
    var name=s(e&&e.site).replace(/\s+/g,' ');
    if(!name||/^unknown site$/i.test(name)){skipped++;return;}
    var key=vaultSiteKey(name);
    if(!groups[key]){
      groups[key]={name:name,location:'',devices:[],deviceKeys:{},passwordCount:0,entryCount:0};
      order.push(key);
    }
    var g=groups[key];g.entryCount++;
    if(!g.location&&s(e.location))g.location=s(e.location);
    var user=cleanVaultCred(e.username||e.user||e.login||e.uname||e.userName);
    var pass=cleanVaultCred(e.password||e.pass||e.pwd||e.passwd);
    if(!pass&&Array.isArray(e.passwords))pass=e.passwords.map(cleanVaultCred).filter(Boolean).join(' / ');
    if(pass)g.passwordCount++;
    var dev={deviceType:s(e.deviceType),deviceName:s(e.deviceName),
      ip:normIp(e.ip)||s(e.ip),username:user};
    if(dev.deviceType||dev.deviceName||dev.ip||dev.username){
      var dk=[dev.deviceType,dev.deviceName,dev.ip,dev.username].join('|').toLowerCase();
      if(!g.deviceKeys[dk]){g.deviceKeys[dk]=1;g.devices.push(dev);}
    }
  });
  return {groups:order.map(function(k){
    var g=groups[k];delete g.deviceKeys;return g;}),skipped:skipped};
}
function vaultSiteRecord(group){
  return {name:group.name,location:group.location||'',
    notes:'Created from Site Vault. NVR Collect pending: collect from the NVR on site to add camera details.',
    source:'site-vault',collectPending:true,
    vaultDevices:group.devices||[],
    savedAt:new Date().toISOString(),entries:[],idfs:[],manualScan:null,scanDone:false,
    simulated:false,importedName:'Site Vault',lastSnapshot:null,lastDiff:null,snapshots:{}};
}

var api={CATEGORIES:CATEGORIES,normSerial:normSerial,normMac:normMac,normIp:normIp,
  rowsToEntries:rowsToEntries,parseDelimited:parseDelimited,parseScanText:parseScanText,
  parseXlsxBuffer:parseXlsxBuffer,compare:compare,summaryText:summaryText,toCsv:toCsv,
  filterRows:filterRows,simulatedData:simulatedData,cleanCamName:cleanCamName,
  normalizeSnapshot:normalizeSnapshot,snapshotKey:snapshotKey,channelsToEntries:channelsToEntries,
  compareSnapshots:compareSnapshots,mergeSnapshotWithScan:mergeSnapshotWithScan,snapshotTotals:snapshotTotals,ppmReportRows:ppmReportRows,
  ppmReportCsv:ppmReportCsv,ppmReportExcel:ppmReportExcel,snapshotSummary:snapshotSummary,
  simulatedCollect:simulatedCollect,crc32:crc32,zipStore:zipStore,buildXlsx:buildXlsx,
  totalReportSheets:totalReportSheets,buildTotalReportXlsx:buildTotalReportXlsx,buildSitePdfData:buildSitePdfData,
  channelLayout:channelLayout,entriesLayout:entriesLayout,
  groupVaultSites:groupVaultSites,vaultSiteRecord:vaultSiteRecord,vaultSiteKey:vaultSiteKey,
  normalizeIdf:normalizeIdf,idfList:idfList,mergeIdfs:mergeIdfs,idfSummaryText:idfSummaryText,idfReportRows:idfReportRows,
  parseXlsxSheets:parseXlsxSheets,dedupeEntries:dedupeEntries,idfRowsToSeed:idfRowsToSeed,
  idfStats:idfStats,applyMacTable:applyMacTable,macKey:macKey,idfPortSize:idfPortSize,idfSwitchQty:idfSwitchQty,donutSvg:donutSvg,idfDonutSvg:idfDonutSvg,
  recorderLabel:recorderLabel,entriesLayout:entriesLayout,portSizesText:portSizesText};
if(typeof module!=='undefined'&&module.exports){module.exports=api;}
if(typeof document==='undefined')return;
window.AinViewNvrCompare=api;
api.createSitesFromVault=createSitesFromVault;
api.syncSitesFromVault=createSitesFromVault;
api.syncSiteToVault=syncSiteToVault;
api.createSitesFromVaultUI=createSitesFromVaultUI;

/* ---------------- UI ---------------- */
var STORE_KEY='ainview_nvr_compare_v1';
var state={entries:[],idfs:[],manualScan:null,scanDone:false,simulated:false,importedName:'',siteName:'',result:null,scanSource:'latest scan',view:{kind:'total',value:''},panel:'',page:'main'};
try{
  var saved=JSON.parse(localStorage.getItem(STORE_KEY)||'null');
  if(saved&&Array.isArray(saved.entries)){
    state.entries=saved.entries;state.manualScan=saved.manualScan||null;state.scanDone=!!saved.scanDone;
    state.simulated=!!saved.simulated;state.importedName=saved.importedName||'';state.siteName=saved.siteName||'';
  }
}catch(e){}
function el(id){return document.getElementById(id);}
function persist(){
  try{localStorage.setItem(STORE_KEY,JSON.stringify({entries:state.entries,
    manualScan:state.manualScan,scanDone:state.scanDone,simulated:state.simulated,importedName:state.importedName,siteName:state.siteName}));}catch(e){}
}
function latestScanDevices(){
  var lists=[];
  if(Array.isArray(window.DEV))lists.push(window.DEV);
  if(Array.isArray(window.SCAN)&&window.SCAN!==window.DEV)lists.push(window.SCAN);
  if(Array.isArray(window.scanResultsData))lists.push(window.scanResultsData);
  if(Array.isArray(window.lastDiscoveryDevices))lists.push(window.lastDiscoveryDevices);
  var seen={},out=[];
  lists.forEach(function(list){list.forEach(function(d){
    var n=normDevice(d);
    if(!n.ip&&!normSerial(n.serial)&&!n.mac)return;
    var k=n.ip+'|'+normSerial(n.serial)+'|'+n.mac;
    if(seen[k]){ /* merge identity from discovery into scan row */
      var ex=seen[k];
      if(!ex.serial&&n.serial)ex.serial=n.serial;
      if(!ex.mac&&n.mac)ex.mac=n.mac;
      if(!ex.model&&n.model)ex.model=n.model;
      if(!ex.name&&n.name)ex.name=n.name;
      return;
    }
    seen[k]=n;out.push(n);
  });});
  /* second pass: same IP rows from different sources merge */
  var byIp={},merged=[];
  out.forEach(function(d){
    if(d.ip&&byIp[d.ip]){
      var ex=byIp[d.ip];
      if(!ex.serial&&d.serial)ex.serial=d.serial;
      if(!ex.mac&&d.mac)ex.mac=d.mac;
      if(!ex.model&&d.model)ex.model=d.model;
      if(!ex.name&&d.name)ex.name=d.name;
      return;
    }
    if(d.ip)byIp[d.ip]=d;
    merged.push(d);
  });
  return merged;
}
function currentScan(){
  if(!state.scanDone)return [];
  if(state.manualScan)return state.manualScan;
  return latestScanDevices();
}
function setStatus(msg,ok){
  var n=el('nvcStatus');
  if(n)n.innerHTML='<span style="color:'+(ok===false?'#f87171':'#22c55e')+'">'+esc(msg)+'</span>';
}
function badge(cat){
  var colors={'Matched Online':'#14532d;color:#bbf7d0','IP Changed':'#713f12;color:#fde68a',
    'On Network Not in NVR':'#1e3a5f;color:#bfdbfe','In NVR Not on Network':'#7f1d1d;color:#fecaca',
    'Duplicate':'#581c87;color:#e9d5ff'};
  return '<span style="background:'+(colors[cat]||'#334155;color:#e2e8f0')+';padding:2px 8px;border-radius:8px;font-size:11px;white-space:nowrap">'+esc(cat)+'</span>';
}
function liveOffline(result,scan){
  var scanDone=state.scanDone&&scan.length;
  /* Live/Offline: compare result after a scan, otherwise the NVR status. */
  var byKey={};
  result.rows.forEach(function(r){
    if(r.nvr&&r.channel)byKey[r.nvr+'|'+r.channel]=r.category;
  });
  var map={};
  state.entries.forEach(function(e){
    var k=e.nvr+'|'+e.channel,cat=byKey[k],st='Unknown';
    if(scanDone&&cat){
      st=(cat==='Matched Online'||cat==='IP Changed')?'Live':'Offline';
    }else if(/^(live|online)$/i.test(e.status||''))st='Live';
    else if(/offline/i.test(e.status||''))st='Offline';
    map[k]=st;
  });
  return map;
}
function detailItems(result,scan){
  var stMap=liveOffline(result,scan),v=state.view;
  if(v.kind==='category'){
    return result.rows.filter(function(r){return r.category===v.value;}).map(function(r){
      return {name:r.name,model:r.model,serial:r.serial,mac:r.mac,
        ip:r.category==='IP Changed'?(r.oldIp+' -> '+r.newIp):(r.newIp||r.ip),
        nvr:r.nvr||'',channel:r.channel||'',where:r.nvr?(r.nvr+(r.channel?' / Ch '+r.channel:'')):'Network',
        note:(r.category==='Duplicate'||r.category==='Same IP')?r.detail:'',matchValue:r.matchValue||'',tag:r.category};
    });
  }
  if(v.kind==='empty'||v.kind==='nvr'||v.kind==='total'){
    var lay=entriesLayout(state.entries),items=[];
    Object.keys(lay.perNvr).sort().forEach(function(n){
      if(v.kind==='nvr'&&n!==v.value)return;
      lay.perNvr[n].rows.forEach(function(c){
        if(c.status!=='Empty')return;
        items.push({name:'Empty channel',model:'',serial:'',mac:'',ip:'',
          nvr:n,channel:c.channel,where:n+' / Ch '+c.channel,tag:'Empty',emptyOnly:true});
      });
    });
    if(v.kind==='empty')return items;
    if(v.kind==='nvr'||v.kind==='total')return detailItemsBase(result,scan).concat(items)
      .sort(function(a,b){return s(a.where).localeCompare(s(b.where),undefined,{numeric:true});});
  }
  return detailItemsBase(result,scan);
}
function detailItemsBase(result,scan){
  var stMap=liveOffline(result,scan),v=state.view;
  var rowByKey={};
  result.rows.forEach(function(r){if(r.nvr&&r.channel)rowByKey[r.nvr+'|'+r.channel]=r;});
  return state.entries.filter(function(e){
    var st=stMap[e.nvr+'|'+e.channel];
    if(v.kind==='live')return st==='Live';
    if(v.kind==='offline')return st==='Offline';
    if(v.kind==='nvr')return e.nvr===v.value;
    return true;
  }).map(function(e){
    var r=rowByKey[e.nvr+'|'+e.channel]||{},st=stMap[e.nvr+'|'+e.channel];
    return {name:e.name||r.name,model:e.model||r.model,serial:e.serial||r.serial,mac:r.mac||e.mac,
      ip:(r.category==='IP Changed')?(r.oldIp+' -> '+r.newIp):(r.newIp||e.ip),
      nvr:e.nvr,channel:e.channel,where:e.nvr+' / Ch '+e.channel,tag:st};
  });
}
function viewTitle(){
  var v=state.view;
  if(v.kind==='total')return 'Total Camera';
  if(v.kind==='live')return 'Live Camera';
  if(v.kind==='offline')return 'Offline Camera';
  if(v.kind==='empty')return 'Empty Channel';
  if(v.kind==='nvr')return v.value+' Camera';
  return v.value;
}
var renderCache={entries:null,scan:null,scanDone:null};
function render(){
  var box=el('nvcResults'),tot=el('nvcTotals'),per=el('nvcPerNvr'),banner=el('nvcSimBanner');
  if(!box)return;
  var scan=currentScan();
  /* compare() over 297 cameras ran on every render/search keystroke;
     reuse it while entries/scan are the same arrays. */
  if(renderCache.entries!==state.entries||renderCache.scan!==scan||
     renderCache.scanDone!==state.scanDone||!state.result){
    state.result=compare(state.entries,scan,{scanDone:state.scanDone});
    renderCache={entries:state.entries,scan:scan,scanDone:state.scanDone};
  }
  var t=state.result.totals,stMap=liveOffline(state.result,scan);
  var live=0,offline=0,perNvr={};
  state.entries.forEach(function(e){
    var st=stMap[e.nvr+'|'+e.channel];
    if(st==='Live')live++;else if(st==='Offline')offline++;
    var g=perNvr[e.nvr]=perNvr[e.nvr]||{total:0,live:0,offline:0};
    if(e.status!=='Empty')g.total++;if(st==='Live')g.live++;else if(st==='Offline')g.offline++;
  });
  if(banner)banner.style.display=state.simulated?'block':'none';
  var saveBlock=el('nvcSaveBlock');
  if(saveBlock)saveBlock.style.display=(state.entries.length||scan.length||lastSnapshot)?'block':'none';
  /* panels: only the selected option is open */
  ['import','collect','scan','report','sites','clear','sitedetail','siteedit'].forEach(function(name){
    var p=el('nvcPanel-'+name);
    if(p)p.style.display=state.page===name?'block':'none';
  });
  /* Site Portal is its own section: title must not say NVR Compare there. */
  var portalPage=(state.page==='sites'||state.page==='sitedetail'||state.page==='siteedit');
  var secTitle=el('nvcSectionTitle');
  if(secTitle)secTitle.textContent=portalPage?'Site Portal':'NVR Compare';
  if(typeof titles!=='undefined')titles.nvrcompare=portalPage?'Site Portal':'NVR Compare';
  var topTitle=el('pageTitle');
  if(topTitle&&typeof currentPage!=='undefined'&&currentPage==='nvrcompare')
    topTitle.textContent=portalPage?'Site Portal':'NVR Compare';
  var mainView=el('nvcView-main'),detailView=el('nvcView-detail');
  if(mainView)mainView.style.display=state.page==='main'?'block':'none';
  if(detailView)detailView.style.display=state.page==='detail'?'block':'none';
  function card(kind,value,label,val,cls){
    var on=state.view.kind===kind&&state.view.value===value;
    return '<button type="button" class="nvc-card '+cls+(on?' nvc-card-on':'')+
      '" data-nvc-kind="'+kind+'" data-nvc-value="'+esc(value)+'">'+
      '<span class="nvc-card-num">'+val+'</span><span class="nvc-card-lb">'+esc(label)+'</span></button>';
  }
  if(tot){
    tot.innerHTML=
      card('total','','Total Camera',entriesLayout(state.entries).total.added,'nvc-c-total')+
      card('live','','Live',live,'nvc-c-live')+
      card('offline','','Offline',offline,'nvc-c-off')+
      card('empty','','Empty Channel',t.empty||0,'nvc-c-empty')+
      card('category','Duplicate','Duplicate',t.duplicate,'nvc-c-dup')+
      card('category','Same IP','Same IP',t.sameIp,'nvc-c-sameip')+
      card('category','IP Changed','IP Changed',state.scanDone?t.ipChanged:'—','nvc-c-ip')+
      card('category','On Network Not in NVR','Not in NVR',state.scanDone?t.notInNvr:'—','nvc-c-net')+
      card('category','In NVR Not on Network','Not on Network',state.scanDone?t.notOnNetwork:'—','nvc-c-miss')+
      (state.scanDone?'':'<p class="nvc-empty" style="grid-column:1/-1;margin:0">Scan not done yet — Live/Offline is from the Excel status.</p>');
  }
  if(per){
    var names=Object.keys(perNvr).sort();
    var layAll=entriesLayout(state.entries);
    per.innerHTML=names.length?names.map(function(name){
      var g=perNvr[name],L=layAll.perNvr[name]||{capacity:g.total,empty:0},on=state.view.kind==='nvr'&&state.view.value===name;
      return '<button type="button" class="nvc-nvr'+(on?' nvc-card-on':'')+
        '" data-nvc-kind="nvr" data-nvc-value="'+esc(name)+'">'+
        '<span class="nvc-nvr-name">'+esc(name)+'</span>'+
        '<span class="nvc-nvr-num">Camera '+g.total+' / '+L.capacity+' ch</span>'+
        '<span class="nvc-nvr-sub">Live '+g.live+' &bull; Offline '+g.offline+' &bull; Empty '+L.empty+'</span></button>';
    }).join(''):'';
  }
  document.querySelectorAll('[data-nvc-kind]').forEach(function(b){
    b.onclick=function(){
      state.view={kind:b.getAttribute('data-nvc-kind'),value:b.getAttribute('data-nvc-value')||''};
      state.page='detail';render();window.scrollTo(0,0);
    };
  });
  var head=el('nvcDetailTitle');
  var q=el('nvcSearch')?s(el('nvcSearch').value).toLowerCase():'';
  var items=detailItems(state.result,scan);
  if(q)items=items.filter(function(it){
    return [cameraTitle(it.nvr,it.channel,it.name),it.name,it.ip,it.serial,it.model,it.where,it.note,it.tag].join(' ').toLowerCase().indexOf(q)>=0;
  });
  if(head)head.textContent=viewTitle()+' ('+items.length+')';
  if(!state.entries.length&&!scan.length){
    box.innerHTML='<p class="nvc-empty">Choose Import Excel or Collect from NVR above.</p>';
    return;
  }
  if(!items.length){box.innerHTML='<p class="nvc-empty">'+(!state.scanDone&&state.view.kind==='category'&&state.view.value!=='Duplicate'&&state.view.value!=='Same IP'?'Scan not done yet. Run Scan Compare first.':'No camera in this section.')+'</p>';return;}
  var cell=function(v){return esc(s(v)||'—');};
  var dKey=state.view.kind+'|'+state.view.value+'|'+q;
  if(detailLimitKey!==dKey){detailLimitKey=dKey;detailLimit=DETAIL_PAGE;}
  var shownItems=items.slice(0,detailLimit);
  box.innerHTML=shownItems.map(function(it){
    var tagCls=it.tag==='Live'?'nvc-tag-live':it.tag==='Empty'?'nvc-tag-empty':(it.tag==='Offline'||it.tag==='In NVR Not on Network')?'nvc-tag-off':
      (it.tag==='Duplicate'||it.tag==='Same IP')?'nvc-tag-dup':'nvc-tag-mid';
    return '<div class="nvc-item'+(it.tag==='Live'?' nvc-item-live':it.tag==='Offline'?' nvc-item-off':it.tag==='Empty'?' nvc-item-empty':'')+'"><div class="nvc-item-top"><b>'+esc(cameraTitle(it.nvr,it.channel,it.name))+'</b>'+
      '<span class="nvc-tag '+tagCls+'">'+esc(it.tag)+'</span></div>'+
      '<div class="nvc-line"><span>IP</span><b>'+cell(it.ip)+'</b></div>'+
      '<div class="nvc-line"><span>Serial</span><b class="nvc-serial">'+cell(it.serial)+'</b></div>'+
      '<div class="nvc-line"><span>Model</span>'+cell(it.model)+'</div>'+
      (it.note?'<div class="nvc-dup-line">'+esc(it.note).replace(it.matchValue?esc(it.matchValue):'\u0000','<mark>'+esc(it.matchValue)+'</mark>')+'</div>'
        :'<div class="nvc-line"><span>NVR</span>'+cell(it.where)+'</div>')+'</div>';
  }).join('')+(items.length>shownItems.length?
    '<p class="nvc-empty" style="text-align:center">Showing '+shownItems.length+' of '+items.length+'</p>'+
    '<button type="button" class="nvc-btn nvc-btn2" id="nvcDetailMore">Show More</button>':'');
  var dMore=el('nvcDetailMore');
  if(dMore)dMore.onclick=function(){detailLimit+=DETAIL_PAGE;render();};
}
api.render=render;
api.summary=function(){return summaryText(compare(state.entries,currentScan(),{scanDone:state.scanDone}));};
api.open=function(){openCompare();return api.summary();};
api.reportSummary=function(){return lastSnapshot?snapshotSummary(lastSnapshot,lastDiff):'';};
function openCompare(){
  var sec=el('page-nvrcompare')||el('nvrCompareTab');
  if(sec&&sec.id==='page-nvrcompare'&&typeof window.Android!=='undefined'&&typeof window.go==='function'){
    window.go('nvrcompare');
  }else if(sec&&typeof window.tab==='function'){
    window.tab(sec.id,document.querySelector('[data-tab="'+sec.id+'"]'));
    if(sec.style.display==='none')sec.style.display='block';
  }else if(sec){
    document.querySelectorAll('section.page,section.tab').forEach(function(x){x.style.display='none';});
    sec.style.display='block';
  }
  state.page='main';render();
}
function importEntries(entries,name){
  if(!entries.length){setStatus('No NVR entry found. Check the columns: No | Status | IP | Name | Model | Serial Number.',false);return;}
  state.entries=entries;state.importedName=name||'';state.simulated=false;state.manualScan=null;state.scanDone=false;state.panel='';state.page='main';state.view={kind:'total',value:''};
  persist();render();
  var nvrs={};entries.forEach(function(e){nvrs[e.nvr]=1;});
  var lay=entriesLayout(entries).total;
  setStatus(lay.capacity+' channels imported ('+Object.keys(nvrs).join(', ')+'): '+lay.added+
    ' added, '+lay.live+' Live, '+lay.offline+' Offline, '+lay.empty+
    ' Empty. The list is saved only on this device.');
}
function readFile(file){
  if(!file)return;
  setStatus('Reading file: '+file.name+' ...');
  var done=function(buf){
    if(/\.xlsx$|\.xlsm$/i.test(file.name)){
      parseXlsxBuffer(buf).then(function(entries){importEntries(entries,file.name);})
        .catch(function(e){setStatus(e.message||'Excel import failed.',false);});
    }else{
      var text=decodeUtf8(new Uint8Array(buf));
      importEntries(parseDelimited(text,el('nvcNvrName')?el('nvcNvrName').value:'NVR 1'),file.name);
    }
  };
  if(file.arrayBuffer){file.arrayBuffer().then(done).catch(function(){setStatus('Could not read the file.',false);});}
  else{
    var r=new FileReader();
    r.onload=function(){done(r.result);};
    r.onerror=function(){setStatus('Could not read the file.',false);};
    r.readAsArrayBuffer(file);
  }
}

/* ---- file download: Android native bridge (verified) / desktop blob ---- */
var dlSeq=0,dlPending={};
function bytesToB64(bytes){
  var bin='',CH=0x8000;
  for(var i=0;i<bytes.length;i+=CH)
    bin+=String.fromCharCode.apply(null,bytes.subarray(i,Math.min(i+CH,bytes.length)));
  return btoa(bin);
}
function blobDownload(filename,bytes,mime){
  try{
    var blob=new Blob([bytes],{type:mime||'application/octet-stream'});
    var a=document.createElement('a');
    a.href=URL.createObjectURL(blob);a.download=filename;
    document.body.appendChild(a);a.click();
    setTimeout(function(){URL.revokeObjectURL(a.href);a.remove();},500);
    return Promise.resolve({ok:true,name:filename,verified:false,
      message:'Download started: '+filename+' (check your Downloads folder)'});
  }catch(e){
    return Promise.resolve({ok:false,name:filename,verified:false,
      message:'Download failed: '+(e&&e.message?e.message:e)});
  }
}
function saveDownload(filename,data,mime){
  /* data: Uint8Array or string. Resolves {ok,name,message,verified}. */
  var bytes=(typeof data==='string')?new TextEncoder().encode(data):data;
  if(window.Android&&typeof Android.saveFileBase64==='function'){
    return new Promise(function(resolve){
      var id='dl'+(++dlSeq)+'_'+Date.now();
      dlPending[id]=resolve;
      window.onFileSaved=function(cbId,ok,name,message){
        var r=dlPending[cbId];if(!r)return;delete dlPending[cbId];
        r({ok:!!ok,name:name||filename,message:message||'',verified:!!ok});
      };
      setTimeout(function(){
        if(dlPending[id]){delete dlPending[id];
          resolve({ok:false,name:filename,verified:false,
            message:'Save timed out. The file was not confirmed in Downloads.'});}
      },30000);
      try{Android.saveFileBase64(id,filename,mime||'application/octet-stream',bytesToB64(bytes));}
      catch(e){delete dlPending[id];
        resolve({ok:false,name:filename,verified:false,message:'Save failed: '+(e&&e.message?e.message:e)});}
    });
  }
  /* Laptop: pywebview/WebView2 silently drops blob a[download] clicks
     ("Download started" but no file, MQB 4 2026-12-21). Save through the
     local server into the real Downloads folder, verified by size. */
  if(window.fetch&&/^https?:$/.test(location.protocol)){
    return fetch('/api/download/save',{method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({filename:filename,base64:bytesToB64(bytes)})})
    .then(function(r){return r.json();})
    .then(function(d){
      if(d&&d.ok&&d.verified)return {ok:true,name:d.name,path:d.path,
        bytes:d.bytes,verified:true,
        message:'Saved to Downloads/'+d.name+' ('+d.bytes+' bytes)'};
      return {ok:false,name:filename,verified:false,
        message:(d&&d.error)||'Save failed. The file was not saved.'};
    })
    .catch(function(){return blobDownload(filename,bytes,mime);});
  }
  return blobDownload(filename,bytes,mime);
}
function reportSaved(res,what){
  if(res.ok&&res.verified){
    setStatus(what+' saved to Downloads/'+res.name+
      (res.bytes?' ('+res.bytes+' bytes)':'')+'.');
    var n=el('nvcStatus');
    if(n&&res.path&&window.fetch){
      var b=document.createElement('button');
      b.type='button';b.className='nvc-tool';b.style.marginLeft='8px';
      b.textContent='Open Downloads Folder';
      b.onclick=function(){fetch('/api/download/open-folder',{method:'POST'})
        .catch(function(){});};
      n.appendChild(b);
    }
  }
  else if(res.ok)setStatus(res.message);
  else setStatus(res.message||(what+' could not be saved.'),false);
}
if(typeof window!=='undefined')window.ainvSaveDownload=saveDownload;
/* ---- clear current data + saved sites ---- */
var SITES_KEY='ainview_nvr_sites_v1';
/* Parsed-sites cache: renderSites used to JSON.parse the whole portal
   (147 sites, some with 297 cameras) on every render and every search
   keystroke. The raw string is compared, so an outside change is still
   picked up; storeSites refreshes the cache. */
var sitesCacheRaw=null,sitesCacheObj=null;
/* IDF seed: imported on-device from a private JSON file (Site Portal
   menu > Import IDF), applied once per site when it has no IDF saved
   yet. Never overwrites an IDF edited on a site visit. Locations
   only - no credentials, and no site data in the public app. */
var IDF_SEED={}; /* private site data is imported on-device, never baked into the public app */
function applyIdfSeed(all){
  var byKey={},changed=false,done={};
  try{done=JSON.parse(localStorage.getItem('ainv_idf_seed_v1')||'{}');}catch(e){}
  Object.keys(all).forEach(function(n){byKey[n.trim().toLowerCase()]=n;});
  var seedData={};try{seedData=JSON.parse(localStorage.getItem('ainv_idf_seed_data_v1')||'{}');}catch(e){}
  var seedAll={};Object.keys(IDF_SEED).forEach(function(k){seedAll[k]=IDF_SEED[k];});
  Object.keys(seedData).forEach(function(k){seedAll[k]=seedData[k];});
  Object.keys(seedAll).forEach(function(site){
    if(done[site.trim().toLowerCase()])return;
    done[site.trim().toLowerCase()]=1;changed=true;
    var name=byKey[site.trim().toLowerCase()];
    if(!name){name=site;all[name]={name:site,entries:[],idfs:[],
      collectPending:true,savedAt:new Date().toISOString()};byKey[site.trim().toLowerCase()]=name;}
    var rec=all[name];
    if(!(rec.idfs||[]).length){
      var seedVal=seedAll[site];
      rec.idfs=Array.isArray(seedVal)?seedVal.map(function(x){
        return {name:x.name||'IDF',location:x.location||'',switchModel:x.switchModel||'',
          switchIp:x.switchIp||'',ports:x.ports||'',uplink:x.uplink||'',
          notes:x.notes||'From earlier site data'};})
        :[{name:'IDF',location:seedVal,switchModel:'',
        switchIp:'',ports:'',uplink:'',notes:'From earlier site data'}];
      changed=true;
    }
  });
  try{localStorage.setItem('ainv_idf_seed_v1',JSON.stringify(done));}catch(e){}
  return changed;
}
function importIdfSeedData(obj){
  var seed=(obj&&obj.idf&&typeof obj.idf==='object')?obj.idf:obj;
  if(!seed||typeof seed!=='object')return 0;
  var clean={};Object.keys(seed).forEach(function(k){
    if(typeof seed[k]==='string'&&seed[k].trim())clean[k.trim()]=seed[k].trim();
    else if(Array.isArray(seed[k])&&seed[k].length)clean[k.trim()]=seed[k];});
  if(!Object.keys(clean).length)return 0;
  try{localStorage.setItem('ainv_idf_seed_data_v1',JSON.stringify(clean));
    localStorage.removeItem('ainv_idf_seed_v1');}catch(e){}
  sitesCacheRaw=null;sitesCacheObj=null;
  var all=loadSites();storeSites(all);
  return Object.keys(clean).length;
}

/* IDF Excel/CSV rows: Site | IDF Name | IDF Location | Switch Model |
   Switch IP | Ports | Cameras / NVR Uplink | Notes */
function idfRowsToSeed(rows){
  rows=(rows||[]).filter(function(r){return r&&r.some(function(c){return s(c)!=='';});});
  var headerIdx=-1,fields=null;
  for(var i=0;i<Math.min(rows.length,12);i++){
    var f=rows[i].map(function(c){
      var h=s(c).toLowerCase().replace(/[^a-z0-9]+/g,' ').trim();
      var map={'site':'site','site name':'site','idf name':'name','idf':'name',
        'idf location':'location','location':'location',
        'switch model':'switchModel','switch ip':'switchIp','ports':'ports',
        'cameras nvr uplink':'uplink','uplink':'uplink','notes':'notes','note':'notes',
        'switch quantity':'switchQty','switch qty':'switchQty','quantity':'switchQty'};
      return map[h]||'';});
    if(f.indexOf('site')>=0&&f.indexOf('location')>=0){headerIdx=i;fields=f;break;}
  }
  if(headerIdx<0)return {};
  var seed={};
  for(var r=headerIdx+1;r<rows.length;r++){
    var e={};
    fields.forEach(function(fld,idx){if(fld&&!e[fld])e[fld]=s(rows[r][idx]);});
    if(!e.site||!e.location)continue;
    (seed[e.site]=seed[e.site]||[]).push({name:e.name||'IDF',location:e.location,
      switchModel:e.switchModel||'',switchIp:e.switchIp||'',ports:e.ports||'',
      uplink:e.uplink||'',notes:e.notes||'',switchQty:parseInt(e.switchQty,10)||0});
  }
  return seed;
}
function importIdfFile(file){
  if(!file)return;
  var done=function(n){
    renderSites();
    setStatus(n?('IDF imported for '+n+' site(s). Open a site in Site Portal to see IDF Locations.')
      :'No IDF data found in that file. Columns: Site | IDF Name | IDF Location | Switch Model | Switch IP | Ports | Notes.',!!n);
  };
  var fail=function(e){setStatus('IDF import failed: '+(e&&e.message?e.message:e),false);};
  if(/\.xlsx$|\.xlsm$/i.test(file.name)){
    file.arrayBuffer().then(parseXlsxSheets).then(function(sheets){
      var seed={};
      sheets.forEach(function(sh){
        var part=idfRowsToSeed(sh.rows);
        Object.keys(part).forEach(function(k){seed[k]=(seed[k]||[]).concat(part[k]);});
      });
      done(importIdfSeedData(seed));
    }).catch(fail);
  }else{
    var reader=new FileReader();
    reader.onload=function(){
      try{
        var text=String(reader.result||'');
        if(/\.json$/i.test(file.name)||/^\s*\{/.test(text))
          done(importIdfSeedData(JSON.parse(text||'{}')));
        else{
          var rows=text.split(/\r\n|\r|\n/).filter(function(l){return s(l)!=='';})
            .map(splitDelimitedLine);
          done(importIdfSeedData(idfRowsToSeed(rows)));
        }
      }catch(e){fail(e);}
    };
    reader.readAsText(file);
  }
}

/* Site Memory merged into Site Portal: notes from the old
   netvora_memory store move into each site's notesList (deduped,
   nothing lost); IDF-looking notes also fill IDF Locations. */
function mergeMemoryNotes(all){
  var mem=[];
  try{mem=JSON.parse(localStorage.getItem('netvora_memory')||'[]');}catch(e){}
  if(!Array.isArray(mem)||!mem.length)return false;
  var byKey={},changed=false;
  Object.keys(all).forEach(function(n){byKey[n.trim().toLowerCase()]=n;});
  mem.forEach(function(m){
    var site=s(m&&m.site),notes=s(m&&m.notes);
    if(!site||!notes)return;
    var name=byKey[site.toLowerCase()];
    if(!name){name=site;all[name]={name:site,entries:[],idfs:[],
      collectPending:true,savedAt:new Date().toISOString()};
      byKey[site.toLowerCase()]=name;changed=true;}
    var rec=all[name];
    rec.notesList=Array.isArray(rec.notesList)?rec.notesList:[];
    var key=notes.toLowerCase().replace(/\s+/g,' ');
    if(!rec.notesList.some(function(x){
      return s(x.notes).toLowerCase().replace(/\s+/g,' ')===key;})){
      rec.notesList.push({notes:notes,date:s(m.date)});changed=true;
    }
    var idfMatch=notes.match(/idf(?:\s*location)?\s*[:\-]?\s*(.+)/i);
    if(idfMatch&&!(rec.idfs||[]).length){
      rec.idfs=[{name:'IDF',location:idfMatch[1].trim(),switchModel:'',
        switchIp:'',ports:'',uplink:'',notes:'From site note'}];
      changed=true;
    }
  });
  return changed;
}
function loadSites(){
  var raw=null;
  try{raw=localStorage.getItem(SITES_KEY);}catch(e){}
  if(raw!==null&&raw===sitesCacheRaw&&sitesCacheObj)return sitesCacheObj;
  try{var o=JSON.parse(raw||'{}');
    sitesCacheObj=(o&&typeof o==='object')?o:{};}catch(e){sitesCacheObj={};}
  sitesCacheRaw=raw;
  try{var ch1=applyIdfSeed(sitesCacheObj),ch2=mergeMemoryNotes(sitesCacheObj);if(ch1||ch2)storeSites(sitesCacheObj);}catch(e){}
  return sitesCacheObj;
}
function rememberLastSite(name){
  try{if(name)localStorage.setItem('ainview_last_site_name',name);}catch(e){}
}
function storeSites(all){
  /* Verify the write: a swallowed quota error used to show "saved" while
     nothing persisted after reopen (MQB 4, 2026-12-21). */
  try{
    var raw=JSON.stringify(all);
    localStorage.setItem(SITES_KEY,raw);
    if(localStorage.getItem(SITES_KEY)!==raw)return false;
    sitesCacheObj=all;sitesCacheRaw=raw;return true;
  }catch(e){sitesCacheRaw=null;sitesCacheObj=null;return false;}
}

function createSitesFromVault(entries){
  /* Sync, not just create: a new vault site makes a portal site; an existing
     portal site only gains missing details (location, vault devices).
     Collected camera entries/notes are never overwritten or deleted. */
  var grouped=groupVaultSites(entries);
  var all=loadSites(),byKey={};
  Object.keys(all).forEach(function(n){byKey[vaultSiteKey(n)]=n;});
  var created=[],updated=[],existing=[],passwordsSkipped=0,changed=false;
  grouped.groups.forEach(function(g){
    passwordsSkipped+=g.passwordCount||0;
    var key=vaultSiteKey(g.name);
    if(byKey[key]){
      var name=byKey[key],rec=all[name],dirty=false;
      existing.push(name);
      if(!rec.location&&g.location){rec.location=g.location;dirty=true;}
      var have={};
      (rec.vaultDevices||[]).forEach(function(d){
        have[[d.deviceType,d.deviceName,d.ip,d.username].join('|').toLowerCase()]=1;});
      (g.devices||[]).forEach(function(d){
        var dk=[d.deviceType,d.deviceName,d.ip,d.username].join('|').toLowerCase();
        if(!have[dk]){rec.vaultDevices=(rec.vaultDevices||[]).concat([d]);have[dk]=1;dirty=true;}
      });
      if(!(rec.entries||[]).length&&!rec.collectPending){rec.collectPending=true;dirty=true;}
      if(dirty){all[name]=rec;updated.push(name);changed=true;}
      return;
    }
    all[g.name]=vaultSiteRecord(g);
    byKey[key]=g.name;created.push(g.name);changed=true;
  });
  if(changed)storeSites(all);
  renderSites();
  return {created:created,updated:updated,existing:existing,skipped:grouped.skipped,
    passwordsSkipped:passwordsSkipped,totalSites:grouped.groups.length};
}
function syncSiteToVault(name,rec,oldName){
  /* Reverse sync (portal -> vault), only what is safe: site name/location.
     Portal PIN passwords are never written to the vault in plain form.
     Skipped silently when the vault is locked. */
  try{
    var ui=window.NetvoraVaultUI,st=ui&&ui._state;
    if(!st||!st.pin||window.__ainviewSyncing)return null;
    window.__ainviewSyncing=true;
    var res=null;
    if(oldName&&vaultSiteKey(oldName)!==vaultSiteKey(name)&&ui.renameSiteEntries){
      res=ui.renameSiteEntries(oldName,name,rec&&rec.location);
    }else if(ui.ensureSiteEntry){
      res=ui.ensureSiteEntry(name,rec&&rec.location);
    }
    window.__ainviewSyncing=false;
    return res;
  }catch(e){window.__ainviewSyncing=false;return null;}
}
function createSitesFromVaultUI(){
  var st=null;
  try{st=window.NetvoraVaultUI&&window.NetvoraVaultUI._state;}catch(e){}
  if(!st||!st.pin){
    setStatus('Site Vault is locked. Unlock Site Vault with your PIN first, then tap Create from Site Vault again.',false);
    return null;
  }
  var res=createSitesFromVault(st.entries||[]);
  setStatus('Site Portal synced from Site Vault: '+res.created.length+' site(s) created, '+
    res.updated.length+' updated, '+(res.existing.length-res.updated.length)+' already up to date.'+
    (res.passwordsSkipped?' Passwords were not copied; add them in Site Portal Edit with your Portal PIN.':''));
  return res;
}
function clearData(){
  state.entries=[];state.manualScan=null;state.scanDone=false;state.simulated=false;
  state.importedName='';state.siteName='';state.page='main';state.view={kind:'total',value:''};
  lastSnapshot=null;lastDiff=null;
  persist();render();renderReportPreview();
  setStatus('Current data cleared. Saved sites were not deleted. Import or collect the next site.');
}

/* ---- Site passwords: PIN-encrypted, separate store, never in reports ---- */
var SITE_PW_KEY='ainview_site_pw_v1';
function loadSitePwStore(){
  try{var o=JSON.parse(localStorage.getItem(SITE_PW_KEY)||'{}');
    return o&&typeof o==='object'?o:{};}catch(e){return {};}
}
function pinKey(pin,salt){
  return crypto.subtle.importKey('raw',new TextEncoder().encode(pin),'PBKDF2',false,['deriveKey'])
    .then(function(base){
      return crypto.subtle.deriveKey(
        {name:'PBKDF2',salt:salt,iterations:100000,hash:'SHA-256'},
        base,{name:'AES-GCM',length:256},false,['encrypt','decrypt']);});
}
function encryptSitePasswords(site,pin,data){
  if(!window.crypto||!crypto.subtle)return Promise.resolve(false);
  var salt=crypto.getRandomValues(new Uint8Array(16));
  var iv=crypto.getRandomValues(new Uint8Array(12));
  return pinKey(pin,salt).then(function(key){
    return crypto.subtle.encrypt({name:'AES-GCM',iv:iv},key,
      new TextEncoder().encode(JSON.stringify(data)));
  }).then(function(buf){
    var all=loadSitePwStore();
    all[site]={salt:b64encode(salt),iv:b64encode(iv),data:b64encode(new Uint8Array(buf))};
    localStorage.setItem(SITE_PW_KEY,JSON.stringify(all));
    return true;
  }).catch(function(){return false;});
}
function decryptSitePasswords(site,pin){
  var rec=loadSitePwStore()[site];
  if(!rec)return Promise.resolve(null);
  if(!window.crypto||!crypto.subtle)return Promise.resolve(null);
  return pinKey(pin,b64decode(rec.salt)).then(function(key){
    return crypto.subtle.decrypt({name:'AES-GCM',iv:b64decode(rec.iv)},key,b64decode(rec.data));
  }).then(function(buf){return JSON.parse(new TextDecoder().decode(buf));})
    .catch(function(){return null;});
}
function hasSitePasswords(site){return !!loadSitePwStore()[site];}
function mergePasswords(oldData,nvrName,nvrUser,nvrPass,camUser,camPass,perCam){
  var d=oldData||{nvr:{},cameras:{},common:{}};
  d.nvr=d.nvr||{};d.cameras=d.cameras||{};d.common=d.common||{};
  if(nvrPass&&nvrName)d.nvr[nvrName]={user:nvrUser||'admin',pass:nvrPass};
  if(camPass)d.common={user:camUser||'admin',pass:camPass};
  if(perCam)Object.keys(perCam).forEach(function(k){
    if(perCam[k].pass)d.cameras[k]={user:perCam[k].user||camUser||'admin',pass:perCam[k].pass};});
  return d;
}
function savePasswordsFromForm(site,nvrName){
  var pinEl=(el('nvcSitePinCollect')&&el('nvcSitePinCollect').value)?el('nvcSitePinCollect'):state.page==='scan'?el('nvcSitePinScan'):el('nvcSitePin');
  var pin=pinEl?s(pinEl.value):'';
  var nvrUser='',nvrPass='',camUser='',camPass='';
  if(el('nvcPass')&&el('nvcPass').value){
    nvrUser=s(el('nvcUser').value);nvrPass=el('nvcPass').value;
    nvrName=s(el('nvcLabel').value)||nvrName;
  }
  var nu=el('nvcNvrPwUser'),np=el('nvcNvrPw'),cu=el('nvcCamPwUser'),cp=el('nvcCamPw');
  if(np&&np.value){nvrUser=s(nu.value);nvrPass=np.value;}
  if(cp&&cp.value){camUser=s(cu.value);camPass=cp.value;}
  var nus=el('nvcNvrPwUserScan'),nps=el('nvcNvrPwScan'),cus=el('nvcCamPwUserScan'),cps=el('nvcCamPwScan');
  if(nps&&nps.value){nvrUser=s(nus.value);nvrPass=nps.value;}
  if(cps&&cps.value){camUser=s(cus.value);camPass=cps.value;}
  if(!nvrPass&&!camPass)return Promise.resolve(true);
  if(!pin){
    setStatus('Enter a Portal PIN to save passwords encrypted. Passwords were not saved.',false);
    return Promise.resolve(false);
  }
  return decryptSitePasswords(site,pin).then(function(old){
    if(hasSitePasswords(site)&&!old){
      setStatus('Wrong Portal PIN. Passwords were not updated.',false);return false;}
    return encryptSitePasswords(site,pin,
      mergePasswords(old,nvrName||'NVR 1',nvrUser,nvrPass,camUser,camPass,null));
  }).then(function(ok){
    if(ok)setStatus('Site data saved: '+site+'. Passwords saved encrypted with your PIN.');
    return ok;
  });
}
function readIdfFormFields(){
  /* Optional IDF fields on the Collect / Scan Compare / Save blocks:
     filled = added to the site, blank = nothing changes. */
  var sets=[['nvcIdfNameCollect','nvcIdfLocCollect','nvcIdfSwitchCollect'],
    ['nvcIdfNameScan','nvcIdfLocScan','nvcIdfSwitchScan'],
    ['nvcIdfNameMain','nvcIdfLocMain','nvcIdfSwitchMain']];
  for(var i=0;i<sets.length;i++){
    var n=el(sets[i][0]),l=el(sets[i][1]),sw=el(sets[i][2]);
    var name=n?s(n.value):'',loc=l?s(l.value):'',swv=sw?s(sw.value):'';
    if(name||loc||swv){
      var out={name:name||'IDF-1',location:loc,switchModel:'',switchIp:'',
        ports:'',uplink:s(el('nvcLabel')?el('nvcLabel').value:'')||'',notes:''};
      if(/^\d+\.\d+\.\d+\.\d+$/.test(swv))out.switchIp=swv;else out.switchModel=swv;
      [n,l,sw].forEach(function(x){if(x)x.value='';});
      return out;
    }
  }
  return null;
}
function currentSiteIdfs(siteName){
  var all=loadSites();
  var name=siteName||state.siteName||'';
  var rec=all[name]||Object.keys(all).filter(function(k){
    return k.toLowerCase()===String(name).toLowerCase();}).map(function(k){return all[k];})[0];
  return rec?idfList(rec):(state.idfs||[]);
}
function saveSite(name){
  name=s(name);
  if(!name){setStatus('Enter a site name first, then tap Save Site Data.',false);return false;}
  if(!state.entries.length&&!lastSnapshot){
    setStatus('No data to save yet. Import Excel or collect from an NVR first.',false);return false;}
  var all=loadSites();
  var prev=all[name]||{};
  var siteSnaps={},allSnaps=loadSnapshots();
  Object.keys(allSnaps).forEach(function(k){
    if(k.toLowerCase().indexOf(name.toLowerCase()+'|')===0)siteSnaps[k]=allSnaps[k].slice(-3);});
  /* Merge with previous scan entries: collect must not wipe scan data,
     scan serial/model fills collect entries missing them (MQB 4). */
  var scanByIp={},collectIps={};
  (prev.entries||[]).forEach(function(e){if(e.nvr==='Scan')scanByIp[e.ip]=e;});
  var mergedEntries=state.entries.map(function(e){
    collectIps[e.ip]=1;var sc=scanByIp[e.ip];if(!sc)return e;
    var c=Object.assign({},e);
    ['serial','model','mac','brand'].forEach(function(k){if(!c[k]&&sc[k])c[k]=sc[k];});
    return c;});
  (prev.entries||[]).forEach(function(e){
    if(e.nvr==='Scan'&&!collectIps[e.ip])mergedEntries.push(e);});
  var formIdf=readIdfFormFields();
  all[name]={name:name,location:prev.location||'',notes:prev.notes||'',
    idfs:mergeIdfs(prev.idfs,formIdf?[formIdf]:[]),
    source:prev.source||'',collectPending:false,vaultDevices:prev.vaultDevices||[],
    savedAt:new Date().toISOString(),entries:mergedEntries,
    manualScan:state.manualScan,scanDone:state.scanDone,simulated:state.simulated,
    importedName:state.importedName,lastSnapshot:lastSnapshot,lastDiff:lastDiff,
    snapshots:siteSnaps};
  if(!storeSites(all)){
    /* Storage full: drop snapshot history, keep the site itself. */
    all[name].snapshots={};all[name].lastDiff=null;
    if(!storeSites(all)){
      setStatus('Site could NOT be saved: device storage is full. Delete old saved sites, then tap Save Site Data again.',false);
      return false;
    }
  }
  state.siteName=name;rememberLastSite(name);persist();renderSites();
  syncSiteToVault(name,all[name]);
  setStatus('Site data saved: '+name+' ('+state.entries.length+' cameras).');
  savePasswordsFromForm(name,(state.entries[0]||{}).nvr||'NVR 1');
  return true;
}
function openSite(name){
  var rec=loadSites()[name];
  if(!rec){setStatus('Saved site not found: '+name,false);return false;}
  state.entries=rec.entries||[];state.manualScan=rec.manualScan||null;
  state.scanDone=!!rec.scanDone;state.simulated=!!rec.simulated;
  state.importedName=rec.importedName||'';state.siteName=name;state.idfs=idfList(rec);
  state.page='main';state.view={kind:'total',value:''};
  lastSnapshot=rec.lastSnapshot||null;lastDiff=rec.lastDiff||null;
  if(rec.snapshots){try{localStorage.setItem(SNAP_KEY,JSON.stringify(rec.snapshots));}catch(e){}}
  persist();render();renderReportPreview();window.scrollTo(0,0);
  setStatus('Opened saved site: '+name+' ('+state.entries.length+' cameras).');
  return true;
}
function deleteSite(name){
  var all=loadSites();if(!all[name])return false;
  delete all[name];storeSites(all);
  var pwAll=loadSitePwStore();delete pwAll[name];
  try{localStorage.setItem(SITE_PW_KEY,JSON.stringify(pwAll));}catch(e){}
  renderSites();
  setStatus('Saved site deleted: '+name+'.');
  return true;
}
function siteSnapshots(rec){
  var snaps=[],all=rec.snapshots||{};
  Object.keys(all).forEach(function(k){
    var list=all[k];
    if(Array.isArray(list)&&list.length)snaps.push(list[list.length-1]);
  });
  if(rec.lastSnapshot&&!snaps.some(function(x){
    return snapshotKey(x)===snapshotKey(rec.lastSnapshot);}))snaps.push(rec.lastSnapshot);
  return snaps;
}
/* Light summary for the Site Portal list only: counts in one pass, no
   full compare() per site. Cached per record; savedAt/entry-count in the
   key so an edit or Collect refreshes it. Detail/report pages still use
   the full siteSummary below. */
var siteListSumCache=(typeof WeakMap!=='undefined')?new WeakMap():null;
function siteListSummary(rec){
  var entries=(rec&&rec.entries)||[];
  var key=String(rec&&rec.savedAt||'')+'|'+entries.length;
  if(siteListSumCache&&rec){
    var hit=siteListSumCache.get(rec);
    if(hit&&hit.key===key)return hit.sum;
  }
  var live=0,offline=0,nvrs={},serials={},ips={},dup=0,sameIp=0;
  entries.forEach(function(e){
    if(/^(live|online)$/i.test(e.status||''))live++;
    else if(/offline/i.test(e.status||''))offline++;
    if(e.nvr)nvrs[e.nvr]=1;
    var sn=normSerial(e.serial);
    if(sn)(serials[sn]=serials[sn]||[]).push(e);
    if(e.ip)(ips[e.ip]=ips[e.ip]||[]).push(e);
  });
  /* Same meaning as compare(): duplicate = same-serial groups,
     sameIp = same-IP groups whose serials are not all one non-blank. */
  Object.keys(serials).forEach(function(k){if(serials[k].length>1)dup++;});
  Object.keys(ips).forEach(function(k){
    var g=ips[k];if(g.length<2)return;
    var sers={};g.forEach(function(e){var x=normSerial(e.serial);if(x)sers[x]=1;});
    if(Object.keys(sers).length===1&&g.every(function(e){return normSerial(e.serial);}))return;
    sameIp++;
  });
  var lay=entriesLayout(entries);
  var sum={total:entries.length,live:live,offline:offline,empty:lay.total.empty,
    duplicate:dup,sameIp:sameIp,nvrCount:Object.keys(nvrs).length};
  if(siteListSumCache&&rec)siteListSumCache.set(rec,{key:key,sum:sum});
  return sum;
}
function siteSummary(rec){
  var entries=rec.entries||[],live=0,offline=0,perNvr={};
  entries.forEach(function(e){
    var st=/^(live|online)$/i.test(e.status||'')?'Live':
      (/offline/i.test(e.status||'')?'Offline':'Unknown');
    if(st==='Live')live++;else if(st==='Offline')offline++;
    var g=perNvr[e.nvr]=perNvr[e.nvr]||{total:0,live:0,offline:0};
    if(e.status!=='Empty')g.total++;if(st==='Live')g.live++;else if(st==='Offline')g.offline++;
  });
  var lay=entriesLayout(entries);
  Object.keys(perNvr).forEach(function(n){var L=lay.perNvr[n];
    perNvr[n].capacity=L.capacity;perNvr[n].added=L.added;perNvr[n].empty=L.empty;});
  var result=compare(entries,rec.manualScan||[],{scanDone:!!rec.scanDone});
  return {total:lay.total.added,live:live,offline:offline,empty:lay.total.empty,
    capacity:lay.total.capacity,perNvr:perNvr,
    duplicate:result.totals.duplicate,sameIp:result.totals.sameIp,
    nvrCount:Object.keys(perNvr).length,result:result};
}

function siteFileBase(name){
  return 'ainview-'+String(name).replace(/[^A-Za-z0-9]+/g,'-').toLowerCase()+
    '-report-'+new Date().toISOString().slice(0,10);
}
function downloadSiteExcel(name){
  var rec=loadSites()[name];
  if(!rec){setStatus('Saved site not found: '+name,false);return;}
  var sum=siteSummary(rec);
  var bytes=buildTotalReportXlsx(siteSnapshots(rec),rec.entries||[],sum.result,
    {site:name,simulated:!!rec.simulated,idfs:idfList(rec)});
  setStatus('Saving site Excel report...');
  saveDownload(siteFileBase(name)+'.xlsx',bytes,
    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    .then(function(res){reportSaved(res,'Site Excel report');});
}
function pdfEscape(t){
  return String(t==null?'':t).replace(/[^\x20-\x7E]/g,'?')
    .replace(/\\/g,'\\\\').replace(/\(/g,'\\(').replace(/\)/g,'\\)');
}
function buildSitePdf(name,rec){return buildSitePdfData(name,rec,siteSummary(rec));}
function downloadSitePdf(name){
  var rec=loadSites()[name];
  if(!rec){setStatus('Saved site not found: '+name,false);return;}
  setStatus('Saving site PDF report...');
  saveDownload(siteFileBase(name)+'.pdf',buildSitePdf(name,rec),'application/pdf')
    .then(function(res){reportSaved(res,'Site PDF report');});
}
function editSite(name){
  siteListScrollY=window.scrollY||window.pageYOffset||0;
  portalSite=name;state.page='siteedit';render();renderSiteEdit();window.scrollTo(0,0);
}
function renderSiteEdit(){
  var box=el('nvcSiteEdit');if(!box)return;
  var rec=loadSites()[portalSite];
  if(!rec){box.innerHTML='<p class="nvc-empty">Site not found.</p>';return;}
  var h='<label class="nvc-field">Site name<input id="nvcEditName" value="'+esc(portalSite)+'"></label>'+
    '<label class="nvc-field">Location<input id="nvcEditLocation" value="'+esc(rec.location||'')+'" placeholder="e.g. Deira, Dubai"></label>'+
    '<label class="nvc-field">Notes<input id="nvcEditNotes" value="'+esc(rec.notes||'')+'" placeholder="Notes"></label>'+
    '<h3 class="nvc-page-title">Cameras ('+(rec.entries||[]).length+')</h3>';
  h+=(rec.entries||[]).map(function(e,i){
    var st=/^(live|online)$/i.test(e.status||'')?'Live':'Offline';
    return '<div class="nvc-item"><div class="nvc-line"><span>NVR</span><b>'+
      esc(cameraTitle(e.nvr,e.channel,e.name))+'</b></div>'+
      '<label class="nvc-field">Camera name<input data-nvc-edit-name="'+i+'" value="'+esc(e.name||'')+'"></label>'+
      '<label class="nvc-field">IP<input data-nvc-edit-ip="'+i+'" value="'+esc(e.ip||'')+'" inputmode="decimal"></label>'+
      '<label class="nvc-field">Status<select data-nvc-edit-status="'+i+'">'+
      '<option'+(st==='Live'?' selected':'')+'>Live</option>'+
      '<option'+(st==='Offline'?' selected':'')+'>Offline</option></select></label>'+
      '<label class="nvc-field">IDF (optional)<input data-nvc-edit-idf="'+i+'" value="'+esc(e.idf||'')+'" placeholder="e.g. IDF-1"></label>'+
      '<label class="nvc-field">Switch (optional)<input data-nvc-edit-switch="'+i+'" value="'+esc(e.switchName||'')+'" placeholder="e.g. IDF-1 switch"></label>'+
      '<label class="nvc-field">Switch Port (optional)<input data-nvc-edit-switchport="'+i+'" value="'+esc(e.switchPort||'')+'" placeholder="e.g. 12"></label>'+
      '<label class="nvc-field">Camera password (blank = keep old)<input type="password" autocomplete="off" data-nvc-edit-pw="'+i+'"></label></div>';
  }).join('');
  h+='<h3 class="nvc-page-title">IDF Locations ('+idfList(rec).length+')</h3>'+
    (idfList(rec).length?idfList(rec).map(function(x){
      return '<div class="nvc-item"><b>'+esc(x.name||'IDF')+'</b><div class="nvc-line"><span>Location</span><b>'+
        esc(x.location||'N/A')+'</b></div></div>';}).join('')
      :'<p class="nvc-empty">No IDF location saved. Add it from Site Details.</p>');
  h+='<h3 class="nvc-page-title">Passwords</h3>'+
    '<label class="nvc-field">Portal PIN (needed to save passwords)<input id="nvcEditPin" type="password" inputmode="numeric" autocomplete="off"></label>'+
    '<label class="nvc-field">NVR username<input id="nvcEditNvrUser" value="admin"></label>'+
    '<label class="nvc-field">NVR password (blank = keep old)<input id="nvcEditNvrPw" type="password" autocomplete="off"></label>'+
    '<label class="nvc-field">Camera username<input id="nvcEditCamUser" value="admin"></label>'+
    '<label class="nvc-field">Camera password, all cameras (blank = keep old)<input id="nvcEditCamPw" type="password" autocomplete="off"></label>';
  h+='<button type="button" class="nvc-btn" id="nvcSaveEdit">Save Changes</button>';
  box.innerHTML=h;
  el('nvcSaveEdit').onclick=saveSiteEdit;
}
function saveSiteEdit(){
  var all=loadSites(),rec=all[portalSite];
  if(!rec){setStatus('Saved site not found: '+portalSite,false);return false;}
  var newName=s(el('nvcEditName').value);
  if(!newName){setStatus('Enter a site name first.',false);return false;}
  if(newName!==portalSite&&all[newName]){
    setStatus('A site with this name already exists: '+newName,false);return false;}
  rec.location=s(el('nvcEditLocation').value);
  rec.notes=s(el('nvcEditNotes').value);
  (rec.entries||[]).forEach(function(e,i){
    var n=el('nvcSiteEdit').querySelector('[data-nvc-edit-name="'+i+'"]');
    var ip=el('nvcSiteEdit').querySelector('[data-nvc-edit-ip="'+i+'"]');
    var st=el('nvcSiteEdit').querySelector('[data-nvc-edit-status="'+i+'"]');
    if(n)e.name=s(n.value);
    if(ip)e.ip=s(ip.value);
    if(st)e.status=st.value;
    var idfEl=el('nvcSiteEdit').querySelector('[data-nvc-edit-idf="'+i+'"]');
    if(idfEl)e.idf=s(idfEl.value);
    var swEl=el('nvcSiteEdit').querySelector('[data-nvc-edit-switch="'+i+'"]');
    if(swEl)e.switchName=s(swEl.value);
    var spEl=el('nvcSiteEdit').querySelector('[data-nvc-edit-switchport="'+i+'"]');
    if(spEl)e.switchPort=s(spEl.value);
  });
  rec.name=newName;rec.savedAt=new Date().toISOString();
  if(newName!==portalSite)delete all[portalSite];
  all[newName]=rec;storeSites(all);
  var oldSite=portalSite;portalSite=newName;
  syncSiteToVault(newName,rec,oldSite);
  var pin=s(el('nvcEditPin').value);
  var nvrPass=el('nvcEditNvrPw').value,camPass=el('nvcEditCamPw').value;
  var perCam={};
  (rec.entries||[]).forEach(function(e,i){
    var pw=el('nvcSiteEdit').querySelector('[data-nvc-edit-pw="'+i+'"]');
    if(pw&&pw.value)perCam[e.nvr+'|'+e.channel]={user:s(el('nvcEditCamUser').value),pass:pw.value};
  });
  if(nvrPass||camPass||Object.keys(perCam).length){
    if(!pin){setStatus('Site updated. Enter Portal PIN to save passwords — passwords not saved.',false);
      openSiteDetail(newName);return true;}
    var firstNvr=(rec.entries[0]||{}).nvr||'NVR 1';
    decryptSitePasswords(oldSite,pin).then(function(old){
      if(hasSitePasswords(oldSite)&&!old){
        setStatus('Site updated. Wrong Portal PIN — passwords not updated.',false);
        openSiteDetail(newName);return;}
      var data=mergePasswords(old,firstNvr,s(el('nvcEditNvrUser').value),nvrPass,
        s(el('nvcEditCamUser').value),camPass,perCam);
      encryptSitePasswords(newName,pin,data).then(function(ok){
        if(newName!==oldSite){var pwAll=loadSitePwStore();delete pwAll[oldSite];
          try{localStorage.setItem(SITE_PW_KEY,JSON.stringify(pwAll));}catch(e){}}
        setStatus(ok?'Site updated: '+newName+'. Passwords saved encrypted.':
          'Site updated. Passwords could not be saved encrypted.',!ok);
        openSiteDetail(newName);
      });
    });
    return true;
  }
  setStatus('Site updated: '+newName+'.');
  openSiteDetail(newName);
  return true;
}
var selectedSites={},siteDownloadOpen=false,siteMenuOpen='',siteMenuDl=false,renameSiteName='';
var siteSelectMode=false,siteTopMenuOpen=false,siteCompareBy='',siteCompareNames=[];
var siteSearchQuery='',siteListScrollY=0;
var SITE_PAGE=30,siteListLimit=SITE_PAGE,siteListLimitQuery=null;
var DETAIL_PAGE=60,detailLimit=DETAIL_PAGE,detailLimitKey=null;
function debounce(fn,ms){var t=null;return function(){var a=arguments,self=this;
  if(t)clearTimeout(t);t=setTimeout(function(){t=null;fn.apply(self,a);},ms||160);};}
function selectedSiteNames(){return Object.keys(selectedSites).filter(function(n){return selectedSites[n];});}
function renameSite(oldName,newName){
  newName=s(newName);
  var all=loadSites();
  if(!all[oldName])return false;
  if(!newName){setStatus('Enter a new site name.',false);return false;}
  if(newName!==oldName&&all[newName]){
    setStatus('A site with this name already exists: '+newName,false);return false;}
  if(newName!==oldName){
    all[newName]=all[oldName];all[newName].name=newName;delete all[oldName];
    storeSites(all);
    var pwAll=loadSitePwStore();
    if(pwAll[oldName]){pwAll[newName]=pwAll[oldName];delete pwAll[oldName];
      try{localStorage.setItem(SITE_PW_KEY,JSON.stringify(pwAll));}catch(e){}}
    if(selectedSites[oldName]){selectedSites[newName]=1;delete selectedSites[oldName];}
    if(state.siteName===oldName)state.siteName=newName;
  }
  renameSiteName='';siteMenuOpen='';renderSites();
  syncSiteToVault(newName,all[newName],oldName);
  setStatus('Site renamed: '+newName+'.');
  return true;
}

function compareSites(names,by){
  var all=loadSites(),field=(by==='serial'?'serial':'model');
  var groups={},perSite={},missingSerial={};
  names.forEach(function(name){
    var rec=all[name]||{},entries=rec.entries||[];
    perSite[name]={total:entries.length,values:{}};
    missingSerial[name]=0;
    entries.forEach(function(e){
      var v=s(e[field]);
      if(!v){if(field==='serial')missingSerial[name]++;return;}
      var key=v.toUpperCase();
      var g=groups[key]=groups[key]||{value:v,total:0,sites:{},places:[]};
      g.total++;g.sites[name]=(g.sites[name]||0)+1;
      perSite[name].values[key]=(perSite[name].values[key]||0)+1;
      g.places.push(name+' '+cameraTitle(e.nvr,e.channel,e.name||'Camera'));
    });
  });
  var rows=Object.keys(groups).map(function(k){
    var g=groups[k],inSites=Object.keys(g.sites);
    return {value:g.value,total:g.total,sites:g.sites,places:g.places,
      duplicate:g.total>1,
      missingIn:names.filter(function(n){return !g.sites[n];})};
  }).sort(function(a,b){return b.total-a.total||a.value.localeCompare(b.value);});
  return {by:field,names:names.slice(),perSite:perSite,rows:rows,
    duplicates:rows.filter(function(r){return r.duplicate;}),
    missing:rows.filter(function(r){return r.missingIn.length&&names.length>1;}),
    missingSerial:missingSerial,
    uniqueValues:rows.length};
}
function renderSiteCompare(){
  if(!siteCompareBy||!siteCompareNames.length)return '';
  var r=compareSites(siteCompareNames,siteCompareBy);
  var label=r.by==='serial'?'Serial Number':'Model';
  var h='<div class="nvc-report" id="nvcSiteCompare"><b>Compare by '+label+'</b>'+
    '<span class="nvc-site-meta">'+esc(r.names.join('  vs  '))+'</span>'+
    '<span class="nvc-site-meta">'+r.uniqueValues+' different '+label.toLowerCase()+'s &bull; '+
    r.duplicates.length+' duplicate &bull; '+r.missing.length+' missing in some site</span>';
  if(r.by==='serial'){
    var ms=r.names.map(function(n){return n+': '+r.missingSerial[n];}).join(' \u2022 ');
    h+='<span class="nvc-site-meta">Cameras with no serial: '+esc(ms)+'</span>';
  }
  h+='<div class="nvc-toolbar nvc-toolbar-compact" style="margin-top:8px">'+
    '<button type="button" class="nvc-tool" id="nvcCompareClose">Close Compare</button></div>';
  function rowHtml(row,tag,tagClass){
    var counts=r.names.map(function(n){return n+': '+(row.sites[n]||0);}).join(' \u2022 ');
    return '<div class="nvc-item"><div class="nvc-item-top"><b>'+esc(row.value)+'</b>'+
      '<span class="nvc-tag '+tagClass+'">'+tag+'</span></div>'+
      '<div class="nvc-line"><span>Total</span>'+row.total+' camera(s)</div>'+
      '<div class="nvc-line"><span>Sites</span>'+esc(counts)+'</div>'+
      (row.missingIn.length&&r.names.length>1?
        '<div class="nvc-line"><span>Missing</span>Not in '+esc(row.missingIn.join(', '))+'</div>':'')+
      (r.by==='serial'&&row.duplicate?
        '<div class="nvc-line"><span>Where</span>'+esc(row.places.join(' ; '))+'</div>':'')+
      '</div>';
  }
  h+='<h3 class="nvc-page-title" style="font-size:17px;margin-top:10px">Duplicate '+label+'s ('+r.duplicates.length+')</h3>';
  h+=r.duplicates.length?r.duplicates.slice(0,50).map(function(row){
    return rowHtml(row,'Duplicate','nvc-tag-dup');}).join(''):
    '<p class="nvc-empty">No duplicate '+label.toLowerCase()+' found.</p>';
  if(r.names.length>1){
    h+='<h3 class="nvc-page-title" style="font-size:17px;margin-top:10px">Missing in Some Site ('+r.missing.length+')</h3>';
    h+=r.missing.length?r.missing.slice(0,50).map(function(row){
      return rowHtml(row,'Missing','nvc-tag-mid');}).join(''):
      '<p class="nvc-empty">Nothing missing: every '+label.toLowerCase()+' is in all selected sites.</p>';
  }
  return h+'</div>';
}
function openSiteCompare(by){
  var sel=selectedSiteNames();
  if(!sel.length){
    siteSelectMode=true;siteTopMenuOpen=false;renderSites();
    setStatus('Select 2 or more sites first, then Compare by '+(by==='serial'?'Serial':'Model')+'.',false);
    return false;
  }
  siteCompareBy=by;siteCompareNames=sel;siteTopMenuOpen=false;renderSites();
  return true;
}
function siteMatchesQuery(name,rec,q){
  if(!q)return true;
  var hay=[name,(rec&&rec.location)||'',(rec&&rec.notes)||'']
    .concat(((rec&&rec.notesList)||[]).map(function(x){return x.notes;}))
    .concat(idfList(rec).map(idfSummaryText)).join(' ').toLowerCase();
  return q.split(/\s+/).every(function(w){return hay.indexOf(w)>=0;});
}
function renderSites(fromSearch){
  var box=el('nvcSitesList');if(!box)return;
  /* Search text lives in siteSearchQuery and action re-renders (menu,
     select, download, delete) keep the scroll position, so the filtered
     list stays where the user left it. Only typing in the search box
     re-renders without restoring scroll. */
  var keepY=fromSearch?null:(window.scrollY||window.pageYOffset||0);
  var searchBox=el('nvcSiteSearch');
  if(searchBox&&searchBox.value!==siteSearchQuery)searchBox.value=siteSearchQuery;
  var q=s(siteSearchQuery).trim().toLowerCase();
  var all=loadSites(),names=Object.keys(all).sort()
    .filter(function(n){return siteMatchesQuery(n,all[n],q);});
  Object.keys(selectedSites).forEach(function(n){if(!all[n])delete selectedSites[n];});
  var sel=selectedSiteNames(),one=sel.length===1?sel[0]:'';
  var h='';
  h+='<div class="nvc-toolbar nvc-toolbar-compact" style="align-items:center">'+
    '<button type="button" class="nvc-tool" id="nvcSiteSelectToggle" aria-pressed="'+(siteSelectMode?'true':'false')+'">'+
    (siteSelectMode?'&#9745; Select: On':'&#9744; Select')+'</button>'+
    '<button type="button" class="nvc-tool" id="nvcImportIdfBtn">Import IDF</button>'+
    (siteSelectMode?'<span class="nvc-site-meta" style="flex:1">'+sel.length+' selected</span>':'<span style="flex:1"></span>')+
    '<span class="nvc-menu-wrap"><button type="button" class="nvc-icon-btn" id="nvcSiteTopMenuBtn" title="More" aria-label="More options">&#8942;</button>'+
    (siteTopMenuOpen?
      '<span class="nvc-menu" id="nvcSiteTopMenu">'+
      '<button type="button" data-nvc-top-act="selectall">Select All</button>'+
      '<button type="button" data-nvc-top-act="unselectall">Unselect All</button>'+
      '<button type="button" data-nvc-top-act="create-from-vault">Create from Site Vault</button>'+
      '<button type="button" data-nvc-top-act="import-idf">Import IDF</button>'+
      '<button type="button" data-nvc-top-act="compare-model">Compare by Model</button>'+
      '<button type="button" data-nvc-top-act="compare-serial">Compare by Serial</button>'+
      '<button type="button" class="nvc-menu-del" data-nvc-top-act="delete-selected"'+(sel.length?'':' disabled style="opacity:.4"')+'>Delete Selected'+(sel.length?' ('+sel.length+')':'')+'</button>'+
      '</span>':'')+
    '</span></div><input type="file" id="nvcIdfFile" accept=".xlsx,.xlsm,.csv,.json,application/json" style="display:none">';
  h+=renderSiteCompare();
  if(renameSiteName&&all[renameSiteName]){
    h+='<div class="nvc-report"><b>Rename site</b>'+
      '<label class="nvc-field">New name<input id="nvcRenameInput" value="'+esc(renameSiteName)+'"></label>'+
      '<div class="nvc-toolbar nvc-toolbar-compact">'+
      '<button type="button" class="nvc-tool" id="nvcRenameSave">Save</button>'+
      '<button type="button" class="nvc-tool" id="nvcRenameCancel">Cancel</button></div></div>';
  }
  if(!names.length){
    h+='<p class="nvc-empty">'+(q?
      'No site found for this search.':'No saved sites yet. Save the current data with a site name.')+'</p>';
    box.innerHTML=h;wireSiteToolbar();
    if(keepY!==null&&window.scrollTo)window.scrollTo(window.scrollX||0,keepY);
    return;
  }
  if(siteListLimitQuery!==q){siteListLimitQuery=q;siteListLimit=SITE_PAGE;}
  var shownNames=names.slice(0,siteListLimit);
  h+=shownNames.map(function(name){
    var r=all[name],sum=siteListSummary(r),when=r.savedAt?String(r.savedAt).slice(0,10):'';
    var menu='';
    if(siteMenuOpen===name){
      menu='<div class="nvc-menu" data-nvc-menu="'+esc(name)+'">'+
        '<button type="button" data-nvc-menu-act="open">Open</button>'+
        '<button type="button" data-nvc-menu-act="rename">Rename</button>'+
        '<button type="button" data-nvc-menu-act="edit">Edit</button>'+
        '<button type="button" data-nvc-menu-act="download">Download &#8250;</button>'+
        (siteMenuDl?
          '<button type="button" class="nvc-menu-sub" data-nvc-menu-act="excel">Excel</button>'+
          '<button type="button" class="nvc-menu-sub" data-nvc-menu-act="pdf">PDF</button>':'')+
        '<button type="button" data-nvc-menu-act="load">Load in Compare</button>'+
        '<button type="button" class="nvc-menu-del" data-nvc-menu-act="delete">Delete</button></div>';
    }
    return '<div class="nvc-site-row'+(selectedSites[name]?' nvc-site-sel':'')+'" data-nvc-site-row="'+esc(name)+'">'+
      (siteSelectMode?'<input type="checkbox" class="nvc-site-check" data-nvc-select-site="'+esc(name)+'"'+(selectedSites[name]?' checked':'')+' aria-label="Select site">':'')+
      '<div class="nvc-site-main"><b>'+esc(name)+'</b>'+
      '<span class="nvc-site-meta">'+sum.total+' cameras &bull; '+sum.nvrCount+' NVR &bull; Live '+sum.live+
      ' &bull; Offline '+sum.offline+' &bull; Empty '+sum.empty+' &bull; Duplicate '+sum.duplicate+'</span>'+
      '<span class="nvc-site-meta">Saved '+esc(when)+(r.location?' &bull; '+esc(r.location):'')+
      (r.collectPending?' &bull; <b>NVR Collect pending</b>':'')+'</span>'+
      (idfList(r).length?'<span class="nvc-site-meta">IDF: '+
        esc(idfList(r).map(function(x){return x.name+(x.location?' — '+x.location:'');}).join(' | '))+'</span>':'')+
      '</div>'+
      '<span class="nvc-menu-wrap"><button type="button" class="nvc-icon-btn" data-nvc-menu-site="'+esc(name)+'" title="More" aria-label="More options">&#8942;</button>'+menu+'</span></div>';
  }).join('');
  if(names.length>shownNames.length){
    h+='<p class="nvc-empty" style="text-align:center">Showing '+shownNames.length+' of '+names.length+' sites</p>'+
      '<button type="button" class="nvc-btn nvc-btn2" id="nvcSitesMore">Show More</button>';
  }
  box.innerHTML=h;
  wireSiteToolbar();
  var moreBtn=el('nvcSitesMore');
  if(moreBtn)moreBtn.onclick=function(){siteListLimit+=SITE_PAGE;renderSites();};
  box.querySelectorAll('[data-nvc-select-site]').forEach(function(c){
    c.onclick=function(ev){ev.stopPropagation();};
    c.onchange=function(){
      var n=c.getAttribute('data-nvc-select-site');
      if(c.checked)selectedSites[n]=1;else delete selectedSites[n];
      siteDownloadOpen=false;renderSites();
    };});
  box.querySelectorAll('[data-nvc-menu-site]').forEach(function(b){
    b.onclick=function(ev){
      ev.stopPropagation();
      var n=b.getAttribute('data-nvc-menu-site');
      siteMenuOpen=(siteMenuOpen===n?'':n);siteMenuDl=false;renderSites();};});
  box.querySelectorAll('[data-nvc-menu]').forEach(function(m){
    var name=m.getAttribute('data-nvc-menu');
    m.querySelectorAll('[data-nvc-menu-act]').forEach(function(b){
      b.onclick=function(ev){
        ev.stopPropagation();
        var act=b.getAttribute('data-nvc-menu-act');
        if(act==='open'){siteMenuOpen='';openSiteDetail(name);}
        else if(act==='rename'){renameSiteName=name;siteMenuOpen='';renderSites();
          var inp=el('nvcRenameInput');if(inp){inp.focus();if(inp.select)inp.select();}}
        else if(act==='edit'){siteMenuOpen='';editSite(name);}
        else if(act==='download'){siteMenuDl=!siteMenuDl;renderSites();}
        else if(act==='excel'){siteMenuOpen='';siteMenuDl=false;downloadSiteExcel(name);renderSites();}
        else if(act==='pdf'){siteMenuOpen='';siteMenuDl=false;downloadSitePdf(name);renderSites();}
        else if(act==='load'){siteMenuOpen='';openSite(name);}
        else if(act==='delete'){
          if(b.getAttribute('data-armed')==='1'){
            siteMenuOpen='';delete selectedSites[name];deleteSite(name);
          }else{b.setAttribute('data-armed','1');b.textContent='Tap again to delete';}}
      };});});
  box.querySelectorAll('[data-nvc-site-row]').forEach(function(row){
    row.onclick=function(){
      var n=row.getAttribute('data-nvc-site-row');
      if(siteSelectMode){
        if(selectedSites[n])delete selectedSites[n];else selectedSites[n]=1;
        renderSites();
      }else openSiteDetail(n);
    };});
  if(keepY!==null&&window.scrollTo)window.scrollTo(window.scrollX||0,keepY);
}
function wireSiteToolbar(){
  var names=Object.keys(loadSites()).sort();
  var q=s(siteSearchQuery).trim().toLowerCase();
  var allSites=loadSites();
  var visible=names.filter(function(n){return siteMatchesQuery(n,allSites[n],q);});
  function selectAll(){siteSelectMode=true;visible.forEach(function(n){selectedSites[n]=1;});renderSites();}
  function unselectAll(){selectedSites={};renderSites();}
  var tg=el('nvcSiteSelectToggle');
  if(tg)tg.onclick=function(){
    siteSelectMode=!siteSelectMode;
    if(!siteSelectMode)selectedSites={};
    siteTopMenuOpen=false;renderSites();};
  var mb=el('nvcSiteTopMenuBtn');
  if(mb)mb.onclick=function(ev){ev.stopPropagation();siteTopMenuOpen=!siteTopMenuOpen;renderSites();};
  var menu=el('nvcSiteTopMenu');
  if(menu)menu.querySelectorAll('[data-nvc-top-act]').forEach(function(b){
    b.onclick=function(ev){
      ev.stopPropagation();
      var act=b.getAttribute('data-nvc-top-act'),sel=selectedSiteNames();
      if(act==='selectall'){siteTopMenuOpen=false;selectAll();}
      else if(act==='unselectall'){siteTopMenuOpen=false;unselectAll();}
      else if(act==='create-from-vault'){siteTopMenuOpen=false;createSitesFromVaultUI();}
      else if(act==='import-idf'){siteTopMenuOpen=false;var f=el('nvcIdfFile');if(f)f.click();}
      else if(act==='compare-model')openSiteCompare('model');
      else if(act==='compare-serial')openSiteCompare('serial');
      else if(act==='delete-selected'){
        if(!sel.length)return;
        if(b.getAttribute('data-armed')==='1'){
          sel.forEach(function(n){deleteSite(n);});
          selectedSites={};siteTopMenuOpen=false;siteCompareBy='';siteCompareNames=[];
          renderSites();
          setStatus('Deleted '+sel.length+' saved site(s).');
        }else{b.setAttribute('data-armed','1');b.textContent='Tap again to delete '+sel.length+' site(s)';}}
    };});
  var idfBtn=el('nvcImportIdfBtn');
  if(idfBtn)idfBtn.onclick=function(){var f=el('nvcIdfFile');if(f)f.click();};
  var idfFile=el('nvcIdfFile');
  if(idfFile)idfFile.onchange=function(){
    var file=idfFile.files&&idfFile.files[0];idfFile.value='';
    importIdfFile(file);};
  var cc=el('nvcCompareClose');
  if(cc)cc.onclick=function(){siteCompareBy='';siteCompareNames=[];renderSites();};
  var rs=el('nvcRenameSave'),rc=el('nvcRenameCancel');
  if(rs)rs.onclick=function(){renameSite(renameSiteName,el('nvcRenameInput').value);};
  if(rc)rc.onclick=function(){renameSiteName='';renderSites();};
}
var portalSite='',portalNvr='',portalSelectMode=false,portalSelected={},portalDlOpen=false;
var idfEditIndex=null,portalIdfOpen=null,portalIdfSectionOpen=false; /* null=closed, 'new'=adding, number=editing */
var pwTarget=null,pwShown=null,pwTimer=null;
function hidePassword(){pwTarget=null;pwShown=null;if(pwTimer)clearTimeout(pwTimer);pwTimer=null;}
function askPassword(kind,key,label){
  pwTarget={kind:kind,key:key,label:label};pwShown=null;renderSiteDetail();
  var pin=el('nvcPwPin');if(pin)pin.focus();
}
function unlockPassword(){
  var pin=s(el('nvcPwPin').value);
  if(!pin){setStatus('Enter your Portal PIN.',false);return;}
  decryptSitePasswords(portalSite,pin).then(function(data){
    if(!data){setStatus('Wrong PIN, or no password saved for this site.',false);return;}
    var found=null;
    if(pwTarget.kind==='nvr')found=(data.nvr||{})[pwTarget.key];
    else found=(data.cameras||{})[pwTarget.key]||data.common;
    if(!found||!found.pass){
      setStatus('No password saved for '+pwTarget.label+'. Edit Site to add it.',false);
      hidePassword();renderSiteDetail();return;}
    pwShown={label:pwTarget.label,user:found.user||'admin',pass:found.pass};
    renderSiteDetail();
    if(pwTimer)clearTimeout(pwTimer);
    pwTimer=setTimeout(function(){hidePassword();renderSiteDetail();},20000);
  });
}
function openSiteDetail(name,nvr){
  siteListScrollY=window.scrollY||window.pageYOffset||0;
  portalSite=name;portalNvr=nvr||'';portalSelectMode=false;portalSelected={};portalDlOpen=false;idfEditIndex=null;portalIdfOpen=null;portalIdfSectionOpen=false;hidePassword();
  state.page='sitedetail';render();renderSiteDetail();window.scrollTo(0,0);
}
function deleteSelectedCameras(){
  var all=loadSites(),rec=all[portalSite];if(!rec)return false;
  var keys=Object.keys(portalSelected).filter(function(k){return portalSelected[k];});
  if(!keys.length)return false;
  rec.entries=(rec.entries||[]).filter(function(e){
    return keys.indexOf(e.nvr+'|'+e.channel)<0;});
  rec.savedAt=new Date().toISOString();
  all[portalSite]=rec;storeSites(all);
  portalSelected={};portalSelectMode=false;
  setStatus('Deleted '+keys.length+' camera(s) from '+portalSite+'.');
  renderSiteDetail();
  return true;
}
function renderIdfSection(rec){
  var list=idfList(rec),stats=idfStats(rec);
  function row(k,v){return '<div class="nvc-line"><span>'+esc(k)+'</span><b>'+esc(v)+'</b></div>';}
  /* IDF overview card like Recorder: donut + legend only upfront.
     Full IDF list/detail stays hidden until View is tapped. */
  var showDetails=portalIdfSectionOpen||idfEditIndex!==null;
  var h='<h3 class="nvc-page-title">IDF / Switches</h3>'+
    '<div class="nvc-ov-grid"><div class="nvc-ov-card">'+
    '<div class="nvc-item-top"><b>IDF</b><span class="nvc-tag nvc-tag-mid">'+stats.totalIdf+' IDF</span></div>'+
    '<div class="nvc-ov-body">'+idfDonutSvg(stats)+
    '<div class="nvc-ov-legend">'+
    '<div><i class="nvc-dot" style="background:#16a34a"></i>Cameras on IDF <b>'+stats.assigned+'</b></div>'+
    '<div><i class="nvc-dot" style="background:#9ca3af"></i>Not assigned <b>'+stats.unassigned+'</b></div>'+
    '<div>Switches <b>'+(stats.totalSwitches||'N/A')+'</b></div>'+
    '<div>Ports <b>'+esc(portSizesText(stats))+'</b></div>'+
    '<div class="nvc-site-meta">Cameras '+stats.assigned+' / '+stats.added+'</div></div></div>'+
    '<button type="button" class="nvc-btn" id="nvcIdfView">'+(showDetails?'Hide':'View')+'</button>'+
    '</div></div>';
  if(!showDetails)return h;
  h+='<div class="nvc-report"><b>IDF Details</b>'+
    (stats.unassigned?'<p class="nvc-empty">'+stats.unassigned+' camera(s) not assigned to an IDF yet (N/A) — assign in Edit Site or import an IDF column.</p>':'')+
    (stats.unknownSwitch?'<p class="nvc-empty">'+stats.unknownSwitch+' IDF(s) have no switch details saved yet.</p>':'');
  if(!list.length)h+='<p class="nvc-empty">No IDF location saved yet. Add where each IDF / switch is kept, for example IDF-1, Ground Floor electrical room.</p>';
  h+=stats.perIdf.map(function(p,i){
    var x=p.idf,open=(portalIdfOpen===i);
    var head='<button type="button" class="nvc-idf-head" data-nvc-idf-open="'+i+'">'+
      '<span><b>'+esc(x.name||'IDF')+'</b>'+
      '<span class="nvc-site-meta">'+esc(x.location||'Location N/A')+' &bull; '+
      (p.switchQty?(p.switchQty+' switch'+(p.switchQty>1?'es':'')+(p.portSize?' &bull; '+p.portSize+'-port':'')):'Switch N/A')+
      ' &bull; Cameras '+p.cameras+'</span></span>'+
      '<span class="nvc-site-arrow">'+(open?'&#9662;':'&#8250;')+'</span></button>';
    if(!open)return '<div class="nvc-item">'+head+'</div>';
    return '<div class="nvc-item">'+head+
      row('Location',x.location||'N/A')+row('Switch',x.switchModel||'N/A')+
      row('Qty',p.switchQty||'N/A')+
      row('Ports',x.ports||(p.portSize?p.portSize+'-port':'N/A'))+
      row('Switch IP',x.switchIp||'N/A')+row('Uplink',x.uplink||'N/A')+
      row('Cameras',p.cameras+' (Online '+p.live+' \u2022 Offline '+p.offline+')')+
      (x.notes?row('Notes',x.notes):'')+
      (p.portList.length?'<b>Switch Ports</b>'+p.portList.map(function(e){
        return '<div class="nvc-line"><span>Port '+esc(e.switchPort)+'</span><b>'+
          esc(recorderCode(e.nvr,e.channel))+' '+esc(cleanCamName(e.name)||'Camera')+
          ' &bull; '+esc(e.ip||'N/A')+' &bull; '+esc(e.status||'')+'</b></div>';}).join('')
        :'<p class="nvc-empty">No switch ports mapped yet. Add Switch Port in Edit Site, import a Port column, or discover below (managed switch only).</p>')+
      '<label class="nvc-field">Switch IP (managed switch)<input id="nvcIdfDiscIp-'+i+'" value="'+esc(x.switchIp||'')+'" placeholder="e.g. 192.168.3.10" inputmode="decimal"></label>'+
      '<label class="nvc-field">SNMP community (not saved)<input id="nvcIdfDiscComm-'+i+'" type="password" autocomplete="off"></label>'+
      '<div class="nvc-toolbar"><button type="button" class="nvc-tool" data-nvc-idf-discover="'+i+'">Discover Ports (SNMP)</button></div>'+
      '<p class="nvc-empty">Auto port discovery needs a managed switch with SNMP on, from the laptop app. Unmanaged switch: port cannot be discovered, add it manually.</p>'+
      (p.cameraList.length?p.cameraList.slice(0,60).map(function(e){
        return '<div class="nvc-line"><span>'+esc(recorderCode(e.nvr,e.channel))+'</span><b>'+
          esc(cleanCamName(e.name)||'Camera')+' \u2022 '+esc(e.ip||'N/A')+' \u2022 '+esc(e.status||'')+'</b></div>';
      }).join('')+(p.cameraList.length>60?'<p class="nvc-empty">+'+(p.cameraList.length-60)+' more cameras</p>':'')
        :'<p class="nvc-empty">No cameras assigned to this IDF yet.</p>')+
      '<div class="nvc-toolbar" style="margin-top:8px">'+
      '<button type="button" class="nvc-tool" data-nvc-idf-edit="'+i+'">Edit</button>'+
      '<button type="button" class="nvc-tool nvc-tool-del" data-nvc-idf-del="'+i+'">Delete</button></div></div>';
  }).join('');
  if(idfEditIndex===null){
    h+='<div class="nvc-toolbar" style="margin-top:8px"><button type="button" class="nvc-tool" id="nvcIdfAdd">Add IDF</button></div>';
  }else{
    var cur=(idfEditIndex==='new')?{name:'IDF-'+(list.length+1),location:'',switchModel:'',switchIp:'',ports:'',switchQty:'',uplink:'',notes:''}:(list[idfEditIndex]||{});
    h+='<label class="nvc-field">IDF name<input id="nvcIdfName" value="'+esc(cur.name||'')+'" placeholder="e.g. IDF-1"></label>'+
      '<label class="nvc-field">Location<input id="nvcIdfLocation" value="'+esc(cur.location||'')+'" placeholder="e.g. Ground Floor electrical room"></label>'+
      '<label class="nvc-field">Switch model<input id="nvcIdfSwitchModel" value="'+esc(cur.switchModel||'')+'" placeholder="e.g. Hikvision DS-3E1526P-SI"></label>'+
      '<label class="nvc-field">Switch IP<input id="nvcIdfSwitchIp" value="'+esc(cur.switchIp||'')+'" placeholder="e.g. 192.168.2.10" inputmode="decimal"></label>'+
      '<label class="nvc-field">Ports<input id="nvcIdfPorts" value="'+esc(cur.ports||'')+'" placeholder="e.g. 24-port"></label>'+
      '<label class="nvc-field">Switch quantity<input id="nvcIdfSwitchQty" type="number" min="0" value="'+esc(cur.switchQty||'')+'" placeholder="e.g. 3"></label>'+
      '<label class="nvc-field">Cameras / NVR uplink<input id="nvcIdfUplink" value="'+esc(cur.uplink||'')+'" placeholder="e.g. GF cameras to NVR 1"></label>'+
      '<label class="nvc-field">Notes<input id="nvcIdfNotes" value="'+esc(cur.notes||'')+'" placeholder="Notes (optional)"></label>'+
      '<div class="nvc-toolbar"><button type="button" class="nvc-tool" id="nvcIdfSave">Save IDF</button>'+
      '<button type="button" class="nvc-tool" id="nvcIdfCancel">Cancel</button></div>';
  }
  return h+'</div>';
}
function saveIdfFromForm(){
  var all=loadSites(),rec=all[portalSite];if(!rec)return false;
  var item=normalizeIdf({name:el('nvcIdfName').value,location:el('nvcIdfLocation').value,
    switchModel:el('nvcIdfSwitchModel').value,switchIp:el('nvcIdfSwitchIp').value,
    ports:el('nvcIdfPorts').value,switchQty:el('nvcIdfSwitchQty')?el('nvcIdfSwitchQty').value:0,
    uplink:el('nvcIdfUplink').value,notes:el('nvcIdfNotes').value});
  if(!item.name&&!item.location){
    setStatus('Enter the IDF name or its location first.',false);return false;}
  var list=idfList(rec);
  if(idfEditIndex==='new'||idfEditIndex==null)list.push(item);
  else list[idfEditIndex]=item;
  rec.idfs=list;rec.savedAt=new Date().toISOString();all[portalSite]=rec;
  if(!storeSites(all)){setStatus('IDF could NOT be saved: device storage is full.',false);return false;}
  idfEditIndex=null;
  setStatus('IDF saved: '+portalSite+' — '+idfSummaryText(item)+'.');
  renderSiteDetail();
  return true;
}
function deleteIdf(index){
  var all=loadSites(),rec=all[portalSite];if(!rec)return false;
  var list=idfList(rec),gone=list[index];
  list.splice(index,1);rec.idfs=list;rec.savedAt=new Date().toISOString();
  all[portalSite]=rec;storeSites(all);idfEditIndex=null;
  setStatus('IDF deleted from '+portalSite+(gone?': '+(gone.name||gone.location):'')+'.');
  renderSiteDetail();
  return true;
}
function wireIdfSection(box){
  var view=el('nvcIdfView');
  if(view)view.onclick=function(){portalIdfSectionOpen=!portalIdfSectionOpen;
    if(!portalIdfSectionOpen){portalIdfOpen=null;idfEditIndex=null;}renderSiteDetail();};
  var add=el('nvcIdfAdd');
  if(add)add.onclick=function(){idfEditIndex='new';renderSiteDetail();
    var n=el('nvcIdfLocation');if(n)n.focus();};
  var sv=el('nvcIdfSave');if(sv)sv.onclick=saveIdfFromForm;
  var cn=el('nvcIdfCancel');
  if(cn)cn.onclick=function(){idfEditIndex=null;renderSiteDetail();};
  box.querySelectorAll('[data-nvc-idf-open]').forEach(function(b){
    b.onclick=function(){var i=parseInt(b.getAttribute('data-nvc-idf-open'),10);
      portalIdfOpen=(portalIdfOpen===i?null:i);renderSiteDetail();};});
  box.querySelectorAll('[data-nvc-idf-discover]').forEach(function(b){
    b.onclick=function(){
      var i=parseInt(b.getAttribute('data-nvc-idf-discover'),10);
      var ip=s(el('nvcIdfDiscIp-'+i).value),comm=el('nvcIdfDiscComm-'+i).value;
      if(!ip||!comm){setStatus('Enter switch IP and SNMP community first.',false);return;}
      b.disabled=true;b.textContent='Reading switch MAC table...';
      fetch('/api/switch/mac-table',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({ip:ip,community:comm})}).then(function(r){return r.json();})
      .then(function(res){
        if(!res||res.error)throw new Error(res&&res.error?res.error:'no reply');
        var all=loadSites(),rec=all[portalSite];if(!rec)throw new Error('site not found');
        var idf=idfList(rec)[i]||{};
        var label=idf.switchModel||idf.name||('Switch '+ip);
        var n=applyMacTable(rec.entries||[],res.entries||[],label,idf.name||'');
        if(idf.switchIp!==ip&&rec.idfs&&rec.idfs[i])rec.idfs[i].switchIp=ip;
        rec.savedAt=new Date().toISOString();all[portalSite]=rec;storeSites(all);
        setStatus(n?('Switch ports mapped: '+n+' camera(s) matched by MAC on '+ip+'.')
          :'Switch MAC table read ('+(res.entries||[]).length+' entries) but no camera MAC matched. Scan/collect first so camera MACs are saved.',!!n);
        renderSiteDetail();
      }).catch(function(e){
        setStatus('Port discovery failed: '+(e&&e.message?e.message:e)+
          '. Managed switch + SNMP on + laptop app on same network needed; unmanaged switch cannot be discovered.',false);
        renderSiteDetail();});
    };});
  box.querySelectorAll('[data-nvc-idf-edit]').forEach(function(b){
    b.onclick=function(){idfEditIndex=parseInt(b.getAttribute('data-nvc-idf-edit'),10);
      renderSiteDetail();};});
  box.querySelectorAll('[data-nvc-idf-del]').forEach(function(b){
    b.onclick=function(){
      if(b.getAttribute('data-armed')==='1')
        deleteIdf(parseInt(b.getAttribute('data-nvc-idf-del'),10));
      else{b.setAttribute('data-armed','1');b.textContent='Tap again to delete';}};});
}

function renderNotesSection(rec){
  var list=Array.isArray(rec.notesList)?rec.notesList:[];
  var h='<div class="nvc-report"><b>Site Notes ('+list.length+')</b>';
  h+=list.length?list.map(function(x,i){
    return '<div class="nvc-item"><div class="nvc-line"><span>Note</span><b>'+esc(x.notes)+'</b></div>'+
      (x.date?'<div class="nvc-line"><span>Date</span>'+esc(x.date)+'</div>':'')+
      '<div class="nvc-toolbar" style="margin:6px 0 0"><button type="button" class="nvc-tool nvc-tool-del" data-nvc-note-del="'+i+'">Delete Note</button></div></div>';
  }).join(''):'<p class="nvc-empty">No site notes yet.</p>';
  h+='<label class="nvc-field">Add note<input id="nvcNewNote" placeholder="e.g. IDF location B1, Ground Floor"></label>'+
     '<button type="button" class="nvc-btn" id="nvcAddNote">Save Note</button></div>';
  return h;
}
function wireNotesSection(box){
  var add=el('nvcAddNote');
  if(add)add.onclick=function(){
    var v=s(el('nvcNewNote').value);if(!v)return;
    var all=loadSites(),rec=all[portalSite];if(!rec)return;
    rec.notesList=Array.isArray(rec.notesList)?rec.notesList:[];
    var key=v.toLowerCase().replace(/\s+/g,' ');
    if(rec.notesList.some(function(x){
      return s(x.notes).toLowerCase().replace(/\s+/g,' ')===key;})){
      setStatus('Already saved (duplicate prevented).');return;}
    rec.notesList.push({notes:v,date:new Date().toLocaleString()});
    var idfMatch=v.match(/idf(?:\s*location)?\s*[:\-]?\s*(.+)/i);
    if(idfMatch&&!(rec.idfs||[]).length)
      rec.idfs=[{name:'IDF',location:idfMatch[1].trim(),switchModel:'',
        switchIp:'',ports:'',uplink:'',notes:'From site note'}];
    storeSites(all);renderSiteDetail();setStatus('Site note saved in Site Portal.');
  };
  box.querySelectorAll('[data-nvc-note-del]').forEach(function(b){
    b.onclick=function(){
      if(b.getAttribute('data-armed')!=='1'){
        b.setAttribute('data-armed','1');b.textContent='Tap again to delete';return;}
      var all=loadSites(),rec=all[portalSite];if(!rec)return;
      (rec.notesList||[]).splice(parseInt(b.getAttribute('data-nvc-note-del'),10),1);
      storeSites(all);renderSiteDetail();
    };});
}
function renderSiteDetail(){
  var box=el('nvcSiteDetail');if(!box)return;
  var rec=loadSites()[portalSite];
  if(!rec){box.innerHTML='<p class="nvc-empty">Site not found.</p>';return;}
  var sum=siteSummary(rec),snaps=siteSnapshots(rec);
  var snapByNvr={};snaps.forEach(function(x){snapByNvr[x.nvrName]=x;});
  var nvrNames=Object.keys(sum.perNvr).sort(function(a,b){
    return a.localeCompare(b,undefined,{numeric:true});});
  if(!portalNvr||nvrNames.indexOf(portalNvr)<0)portalNvr=nvrNames[0]||'';
  function row(k,v){return '<div class="nvc-line"><span>'+esc(k)+'</span><b>'+esc(v)+'</b></div>';}
  var selCount=Object.keys(portalSelected).filter(function(k){return portalSelected[k];}).length;
  var h='<div class="nvc-toolbar nvc-toolbar-compact">'+
    '<button type="button" class="nvc-icon-btn" id="nvcPortalEdit" title="Edit" aria-label="Edit">&#9998;</button>'+
    '<button type="button" class="nvc-icon-btn" id="nvcPortalDl" title="Download" aria-label="Download">&#11015;</button>'+
    '<button type="button" class="nvc-icon-btn" id="nvcPortalLoad" title="Load in Compare" aria-label="Load in Compare">&#8646;</button>'+
    '<button type="button" class="nvc-tool" id="nvcPortalSelect">'+(portalSelectMode?'Cancel Select':'Select')+'</button>'+
    (portalSelectMode?'<button type="button" class="nvc-tool nvc-tool-del" id="nvcPortalDelSel"'+(selCount?'':' disabled')+'>Delete Selected'+(selCount?' ('+selCount+')':'')+'</button>':'')+
    '</div>';
  if(portalDlOpen){
    h+='<div class="nvc-toolbar nvc-dlchoice">'+
      '<button type="button" class="nvc-tool" id="nvcPortalReport">Excel</button>'+
      '<button type="button" class="nvc-tool" id="nvcPortalPdf">PDF</button></div>';
  }
  if(pwTarget&&!pwShown){
    h+='<div class="nvc-report"><b>Show Password — '+esc(pwTarget.label)+'</b>'+
      '<label class="nvc-field">Portal PIN<input id="nvcPwPin" type="password" inputmode="numeric" autocomplete="off"></label>'+
      '<div class="nvc-toolbar"><button type="button" class="nvc-tool" id="nvcPwUnlock">Show</button>'+
      '<button type="button" class="nvc-tool" id="nvcPwCancel">Cancel</button></div></div>';
  }
  if(pwShown){
    h+='<div class="nvc-report"><b>'+esc(pwShown.label)+'</b>'+
      row('Username',pwShown.user)+
      '<div class="nvc-line"><span>Password</span><b id="nvcPwValue">'+esc(pwShown.pass)+'</b></div>'+
      '<div class="nvc-toolbar"><button type="button" class="nvc-tool" id="nvcPwCopy">Copy Password</button>'+
      '<button type="button" class="nvc-tool" id="nvcPwHide">Hide</button></div>'+
      '<p class="nvc-empty">Password hides automatically in 20 seconds.</p></div>';
  }
  h+='<div class="nvc-report"><b>'+esc(portalSite)+'</b>'+
    row('Saved',rec.savedAt?String(rec.savedAt).slice(0,10):'N/A')+
    row('Cameras','Added '+sum.total+' of '+sum.capacity+' channels • Live '+sum.live+' • Offline '+sum.offline+' • Empty '+sum.empty)+
    row('NVRs',sum.nvrCount)+
    row('Duplicate',sum.duplicate+' (Same IP '+sum.sameIp+')')+
    (rec.location?row('Location',rec.location):'')+
    (rec.collectPending?row('Status','Created from Site Vault — NVR Collect pending'):'')+
    (rec.notes?row('Notes',rec.notes):'')+'</div>';
  if(rec.vaultDevices&&rec.vaultDevices.length){
    h+='<div class="nvc-report"><b>Site Vault Devices ('+rec.vaultDevices.length+')</b>'+
      rec.vaultDevices.map(function(d){
        return '<div class="nvc-line"><span>'+esc(d.deviceName||d.deviceType||'Device')+'</span><b>'+
          esc([d.deviceType,d.ip,d.username].filter(Boolean).join(' • ')||'N/A')+'</b></div>';
      }).join('')+
      '<p class="nvc-empty">Passwords stay in Site Vault. Add them here via Edit with your Portal PIN.</p></div>';
  }
  if(!sum.total){
    h+=renderNotesSection(rec);
    h+=renderIdfSection(rec);
    h+='<p class="nvc-empty">No camera details yet. On site, collect from the NVR (Collect Data from NVR), then Save Site Data with this same site name — details merge into this entry.</p>';
    box.innerHTML=h;
    el('nvcPortalEdit').onclick=function(){editSite(portalSite);};
    el('nvcPortalLoad').onclick=function(){openSite(portalSite);};
    el('nvcPortalDl').onclick=function(){portalDlOpen=!portalDlOpen;renderSiteDetail();};
    el('nvcPortalSelect').onclick=function(){portalSelectMode=!portalSelectMode;portalSelected={};renderSiteDetail();};
    var ex0=el('nvcPortalReport'),pf0=el('nvcPortalPdf');
    if(ex0)ex0.onclick=function(){portalDlOpen=false;downloadSiteExcel(portalSite);renderSiteDetail();};
    if(pf0)pf0.onclick=function(){portalDlOpen=false;downloadSitePdf(portalSite);renderSiteDetail();};
    wireNotesSection(box);wireIdfSection(box);
    return;
  }
  /* Dahua-style overview: one card per recorder, donut + counts, View
     opens that recorder's full camera list below. */
  h+='<h3 class="nvc-page-title">Recorders ('+nvrNames.length+')</h3>'+
    '<div class="nvc-ov-grid">'+nvrNames.map(function(name){
      var g=sum.perNvr[name],cap=g.capacity||g.total;
      return '<div class="nvc-ov-card"><div class="nvc-item-top"><b>'+esc(recorderLabel(name))+'</b>'+
        '<span class="nvc-tag nvc-tag-mid">'+esc(name)+'</span></div>'+
        '<div class="nvc-ov-body">'+donutSvg(g.live,g.offline,g.empty||0,cap)+
        '<div class="nvc-ov-legend">'+
        '<div><i class="nvc-dot" style="background:#16a34a"></i>Online <b>'+g.live+'</b></div>'+
        '<div><i class="nvc-dot" style="background:#dc2626"></i>Offline <b>'+g.offline+'</b></div>'+
        '<div><i class="nvc-dot" style="background:#9ca3af"></i>Empty <b>'+(g.empty||0)+'</b></div>'+
        '<div class="nvc-site-meta">Added '+g.total+' / '+cap+' ch</div></div></div>'+
        '<button type="button" class="nvc-btn" data-nvc-rec-view="'+esc(name)+'">View</button></div>';
    }).join('')+'</div>';
  h+=renderIdfSection(rec);
  h+=renderNotesSection(rec);
  /* per-NVR tabs: only the opened NVR cameras show */
  h+='<div class="nvc-tabs">'+nvrNames.map(function(name){
    var g=sum.perNvr[name];
    return '<button type="button" class="nvc-tab'+(name===portalNvr?' nvc-tab-on':'')+
      '" data-nvc-portal-nvr="'+esc(name)+'">'+esc(recorderCode(name,'')||name)+
      '<span>Live '+g.live+' &bull; Off '+g.offline+' &bull; Empty '+(g.empty||0)+'</span></button>';
  }).join('')+'</div>';
  var snap=snapByNvr[portalNvr],g=sum.perNvr[portalNvr]||{total:0,live:0,offline:0,empty:0,capacity:0};
  h+='<div class="nvc-report"><b>'+esc(portalNvr)+'</b>'+
    row('Camera',g.total+' / '+(g.capacity||g.total)+' ch • Live '+g.live+' • Offline '+g.offline+' • Empty '+(g.empty||0))+
    (snap?row('Model',(snap.device.model||snap.brand||'N/A')+(snap.device.firmware?' • FW '+snap.device.firmware:''))+
      row('HDD',(snap.storage&&snap.storage.length?
        snap.storage.map(function(x){return x.name+' '+x.health+' '+x.capacityGB+' GB';}).join('; '):'N/A')+
        ' • Backup '+(snap.backupDays==null?'N/A':snap.backupDays+' days'))
     :row('Model / HDD','N/A — collect from NVR to add'))+
    '<div class="nvc-toolbar" style="margin-top:8px"><button type="button" class="nvc-tool" id="nvcShowNvrPw">Show Password</button></div></div>';
  var lay=entriesLayout(rec.entries||[]);
  var rows=(lay.perNvr[portalNvr]?lay.perNvr[portalNvr].rows:[]);
  h+='<h3 class="nvc-page-title" id="nvcRecListTitle">'+esc(recorderLabel(portalNvr))+' Camera ('+rows.length+')</h3>';
  h+=rows.map(function(c){
    var e=(c.status==='Empty')?null:c;
    var st=c.status;
    var key=portalNvr+'|'+c.channel;
    var title=cameraTitle(portalNvr,c.channel,e?e.name:(st==='Empty'?'Empty':'Camera'));
    return '<div class="nvc-item'+(st==='Live'?' nvc-item-live':st==='Offline'?' nvc-item-off':st==='Empty'?' nvc-item-empty':'')+'">'+
      '<div class="nvc-item-top">'+
      (portalSelectMode&&e?'<input type="checkbox" class="nvc-site-check" data-nvc-select-cam="'+esc(key)+'"'+(portalSelected[key]?' checked':'')+' aria-label="Select camera">':'')+
      '<b>'+esc(title)+'</b>'+
      '<span class="nvc-tag '+(st==='Live'?'nvc-tag-live':st==='Offline'?'nvc-tag-off':st==='Empty'?'nvc-tag-empty':'nvc-tag-mid')+'">'+st+'</span></div>'+
      '<div class="nvc-line"><span>IP</span><b>'+esc(e&&e.ip?e.ip:'N/A')+'</b></div>'+
      '<div class="nvc-line"><span>Serial</span><b class="nvc-serial">'+esc(e&&e.serial?e.serial:'N/A')+'</b></div>'+
      '<div class="nvc-line"><span>Model</span>'+esc(e&&e.model?e.model:'N/A')+'</div>'+
      '<div class="nvc-line"><span>NVR</span>'+esc(portalNvr+' / Ch '+c.channel)+'</div>'+
      '<div class="nvc-line"><span>IDF</span>'+esc(e&&e.idf?e.idf:'N/A')+'</div>'+
      '<div class="nvc-line"><span>Switch</span>'+esc(e&&e.switchName?e.switchName:'N/A')+'</div>'+
      '<div class="nvc-line"><span>Port</span><b>'+esc(e&&e.switchPort?e.switchPort:'N/A')+'</b></div>'+
      (e?'<div class="nvc-toolbar" style="margin:6px 0 0"><button type="button" class="nvc-tool" data-nvc-show-pw="'+esc(key)+'" data-nvc-pw-label="'+esc(title)+'">Show Password</button></div>':'')+
      '</div>';
  }).join('');
  box.innerHTML=h;
  box.querySelectorAll('[data-nvc-portal-nvr]').forEach(function(b){
    b.onclick=function(){
      portalNvr=b.getAttribute('data-nvc-portal-nvr');
      portalSelected={};renderSiteDetail();window.scrollTo(0,0);};});
  box.querySelectorAll('[data-nvc-rec-view]').forEach(function(b){
    b.onclick=function(){portalNvr=b.getAttribute('data-nvc-rec-view');
      portalSelected={};renderSiteDetail();
      var t=el('nvcRecListTitle');if(t&&t.scrollIntoView)t.scrollIntoView();};});
  box.querySelectorAll('[data-nvc-select-cam]').forEach(function(c){
    c.onchange=function(){
      var k=c.getAttribute('data-nvc-select-cam');
      if(c.checked)portalSelected[k]=1;else delete portalSelected[k];
      renderSiteDetail();};});
  el('nvcPortalEdit').onclick=function(){editSite(portalSite);};
  el('nvcPortalLoad').onclick=function(){openSite(portalSite);};
  el('nvcPortalDl').onclick=function(){portalDlOpen=!portalDlOpen;renderSiteDetail();};
  el('nvcPortalSelect').onclick=function(){
    portalSelectMode=!portalSelectMode;portalSelected={};renderSiteDetail();};
  var ds=el('nvcPortalDelSel');
  if(ds)ds.onclick=function(){
    if(ds.getAttribute('data-armed')==='1')deleteSelectedCameras();
    else{ds.setAttribute('data-armed','1');ds.textContent='Tap again to delete';}};
  var snp=el('nvcShowNvrPw');
  if(snp)snp.onclick=function(){askPassword('nvr',portalNvr,portalNvr);};
  box.querySelectorAll('[data-nvc-show-pw]').forEach(function(b){
    b.onclick=function(){askPassword('camera',b.getAttribute('data-nvc-show-pw'),
      b.getAttribute('data-nvc-pw-label'));};});
  var un=el('nvcPwUnlock');if(un)un.onclick=unlockPassword;
  var ca=el('nvcPwCancel');if(ca)ca.onclick=function(){hidePassword();renderSiteDetail();};
  var hd=el('nvcPwHide');if(hd)hd.onclick=function(){hidePassword();renderSiteDetail();};
  var cp=el('nvcPwCopy');
  if(cp)cp.onclick=function(){
    var v=pwShown?pwShown.pass:'';
    if(navigator.clipboard&&navigator.clipboard.writeText)
      navigator.clipboard.writeText(v).then(function(){setStatus('Password copied.');});
    else setStatus('Copy not available here. Long-press the password to copy.',false);
  };
  var ex=el('nvcPortalReport'),pf=el('nvcPortalPdf');
  if(ex)ex.onclick=function(){portalDlOpen=false;downloadSiteExcel(portalSite);renderSiteDetail();};
  if(pf)pf.onclick=function(){portalDlOpen=false;downloadSitePdf(portalSite);renderSiteDetail();};
  wireNotesSection(box);wireIdfSection(box);
}
api.openPortal=function(){openCompare();state.page='sites';render();renderSites();};
window.__ainvOpenPortal=api.openPortal;
api.openSiteDetail=openSiteDetail;api.siteSummary=siteSummary;
api.cameraTitle=cameraTitle;api.recorderCode=recorderCode;api.deleteSelectedCameras=deleteSelectedCameras;api.renderSites=renderSites;api.importIdfFile=importIdfFile;api.idfRowsToSeed=idfRowsToSeed;api.mergeMemoryNotes=mergeMemoryNotes;api.parseXlsxBuffer=parseXlsxBuffer;api.dedupeEntries=dedupeEntries;api.siteListSummary=siteListSummary;api.loadSites=loadSites;api.renderSiteDetail=renderSiteDetail;
api.encryptSitePasswords=encryptSitePasswords;api.decryptSitePasswords=decryptSitePasswords;api.hasSitePasswords=hasSitePasswords;
api.editSite=editSite;api.saveSiteEdit=saveSiteEdit;api.renameSite=renameSite;
api.compareSites=compareSites;api.openSiteCompare=openSiteCompare;
api.selectSites=function(names){selectedSites={};(names||[]).forEach(function(n){selectedSites[n]=1;});siteSelectMode=true;renderSites();};
api.selectedSiteNames=selectedSiteNames;
api.downloadSiteExcel=downloadSiteExcel;api.downloadSitePdf=downloadSitePdf;
api.saveIdfFromForm=saveIdfFromForm;api.deleteIdf=deleteIdf;api.renderIdfSection=renderIdfSection;api.siteMatchesQuery=siteMatchesQuery;api.currentSiteIdfs=currentSiteIdfs;
api.buildSitePdf=buildSitePdf;
api.clearData=clearData;api.saveSite=saveSite;api.openSite=openSite;
api.deleteSite=deleteSite;api.listSites=function(){return Object.keys(loadSites()).sort();};
api.saveDownload=saveDownload;api.state=state;
function exportCsv(){
  var result=compare(state.entries,currentScan(),{scanDone:state.scanDone});
  setStatus('Saving CSV report...');
  saveDownload('ainview-nvr-compare-report.csv',toCsv(result,currentSiteIdfs()),'text/csv')
    .then(function(res){reportSaved(res,'CSV report ('+result.rows.length+' rows)');});
}
/* ---- Collect from NVR UI: snapshot store + encrypted password ---- */
var SNAP_KEY='ainview_nvr_snapshots_v1';
var PW_KEY='ainview_nvc_pw_v1';
var DEVICE_KEY='ainview_nvc_device_key_v1';
var lastSnapshot=null,lastDiff=null;
function loadSnapshots(){
  try{var o=JSON.parse(localStorage.getItem(SNAP_KEY)||'{}');return o&&typeof o==='object'?o:{};}
  catch(e){return {};}
}
function saveSnapshot(snap){
  var all=loadSnapshots(),key=snapshotKey(snap);
  var list=Array.isArray(all[key])?all[key]:[];
  var prev=list.length?list[list.length-1]:null;
  list.push(snap);list=list.slice(-10);all[key]=list;
  try{
    var raw=JSON.stringify(all);localStorage.setItem(SNAP_KEY,raw);
    if(localStorage.getItem(SNAP_KEY)!==raw)throw new Error('full');
  }catch(e){
    /* Storage full: keep only the latest snapshot per NVR. */
    Object.keys(all).forEach(function(k){all[k]=all[k].slice(-1);});
    try{localStorage.setItem(SNAP_KEY,JSON.stringify(all));}catch(e2){}
  }
  return prev;
}
function b64encode(bytes){
  var bin='';bytes.forEach(function(b){bin+=String.fromCharCode(b);});
  return btoa(bin);
}
function b64decode(text){
  var bin=atob(text),out=new Uint8Array(bin.length);
  for(var i=0;i<bin.length;i++)out[i]=bin.charCodeAt(i);
  return out;
}
function deviceCryptoKey(){
  if(!window.crypto||!crypto.subtle)return Promise.resolve(null);
  var raw=null;
  try{raw=localStorage.getItem(DEVICE_KEY);}catch(e){}
  if(!raw){
    raw=b64encode(crypto.getRandomValues(new Uint8Array(32)));
    try{localStorage.setItem(DEVICE_KEY,raw);}catch(e){}
  }
  return crypto.subtle.importKey('raw',b64decode(raw),'AES-GCM',false,['encrypt','decrypt'])
    .catch(function(){return null;});
}
/* The password is saved only on this device, AES-GCM encrypted (device key).
   It never goes to chat, Gemini, logs or the repo. */
function rememberPassword(ip,user,pass){
  if(!pass)return Promise.resolve(false);
  return deviceCryptoKey().then(function(key){
    if(!key)return false;
    var iv=crypto.getRandomValues(new Uint8Array(12));
    return crypto.subtle.encrypt({name:'AES-GCM',iv:iv},key,new TextEncoder().encode(pass))
      .then(function(buf){
        var all={};
        try{all=JSON.parse(localStorage.getItem(PW_KEY)||'{}');}catch(e){}
        all[ip+'|'+user]={iv:b64encode(iv),data:b64encode(new Uint8Array(buf))};
        localStorage.setItem(PW_KEY,JSON.stringify(all));
        return true;
      }).catch(function(){return false;});
  });
}
function forgetPassword(ip,user){
  try{
    var all=JSON.parse(localStorage.getItem(PW_KEY)||'{}');
    delete all[ip+'|'+user];
    localStorage.setItem(PW_KEY,JSON.stringify(all));
  }catch(e){}
}
function recallPassword(ip,user){
  var rec=null;
  try{rec=(JSON.parse(localStorage.getItem(PW_KEY)||'{}'))[ip+'|'+user];}catch(e){}
  if(!rec)return Promise.resolve('');
  return deviceCryptoKey().then(function(key){
    if(!key)return '';
    return crypto.subtle.decrypt({name:'AES-GCM',iv:b64decode(rec.iv)},key,b64decode(rec.data))
      .then(function(buf){return new TextDecoder().decode(buf);})
      .catch(function(){return '';});
  });
}
function renderReportPreview(){
  var box=el('nvcReport');
  if(!box)return;
  if(!lastSnapshot){box.innerHTML='';return;}
  var snap=lastSnapshot,t=snapshotTotals(snap);
  function row(k,v){return '<div class="nvc-line"><span>'+esc(k)+'</span><b>'+esc(v)+'</b></div>';}
  var h='<div class="nvc-report"><b>PPM / CRM Report</b>'+
    (snap.simulated?' <span class="nvc-tag nvc-tag-mid">SIMULATED DATA</span>':'')+
    row('Site',snap.site||'—')+
    row('NVR',snap.nvrName+' '+(snap.device.model||snap.brand)+' ('+snap.ip+')')+
    row('Firmware',snap.device.firmware||'—')+
    row('Camera','Total '+t.total+' • Live '+t.online+' • Offline '+t.offline)+
    row('HDD',snap.storage.length?snap.storage.map(function(x){
      return x.name+' '+x.health+' '+x.capacityGB+' GB';}).join('; '):'N/A')+
    row('Backup days',snap.backupDays==null?'N/A':snap.backupDays);
  var previewIdfs=currentSiteIdfs(snap.site);
  if(previewIdfs.length)h+=row('IDF',previewIdfs.map(idfSummaryText).join(' | '));
  if(lastDiff&&(lastDiff.newOffline.length||lastDiff.ipChanged.length||lastDiff.newCameras.length)){
    h+=row('Change','New offline '+lastDiff.newOffline.length+' • IP changed '+
      lastDiff.ipChanged.length+' • New '+lastDiff.newCameras.length);
  }
  box.innerHTML=h+'</div>';
}
function applySnapshot(snap,prevOverride){
  snap=mergeSnapshotWithScan(snap,latestScanDevices());
  var prev=(prevOverride!==undefined)?prevOverride:saveSnapshot(snap);
  lastSnapshot=snap;
  lastDiff=prev?compareSnapshots(prev,snap):null;
  /* Collected channels feed NVR Compare directly (no Excel needed). */
  var entries=channelsToEntries(snap);
  if(entries.length){
    state.entries=state.entries.filter(function(e){return e.nvr!==snap.nvrName;}).concat(entries);
    state.importedName='Collect: '+snap.nvrName+' ('+snap.ip+')';state.manualScan=null;state.scanDone=false;
    state.simulated=!!snap.simulated;
    state.panel='';state.page='report';state.view={kind:'nvr',value:snap.nvrName};
    persist();
  }
  render();renderReportPreview();
  return snap;
}
function collectRequest(payload){
  if(window.Android&&typeof Android.collectNvr==='function'){
    return new Promise(function(resolve,reject){
      var done=false;
      window.onNvrCollect=function(result){
        if(done)return;done=true;
        try{resolve(typeof result==='string'?JSON.parse(result):result);}
        catch(e){reject(new Error('Could not understand the NVR collect response.'));}
      };
      setTimeout(function(){if(!done){done=true;reject(new Error('NVR collect timed out. Check IP/port/network.'));}},120000);
      try{Android.collectNvr(payload.brand,payload.ip,String(payload.port||80),
        payload.user,payload.password,payload.site||'',payload.label||'');}
      catch(e){if(!done){done=true;reject(e);}}
    });
  }
  return fetch('/api/nvr/collect',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify(payload)}).then(function(r){return r.json();});
}
function doCollect(){
  var brand=el('nvcBrand').value,ip=s(el('nvcIp').value),port=parseInt(el('nvcPort').value,10)||80,
      user=s(el('nvcUser').value),pass=el('nvcPass').value,
      site=s(el('nvcSite').value)||(function(){try{return localStorage.getItem('ainview_last_site_name')||'';}catch(e){return '';}})(),label=s(el('nvcLabel').value)||'NVR 1',
      remember=el('nvcRemember').checked;
  if(!ip||!user||!pass){setStatus('Enter the NVR IP, username and admin password.',false);return;}
  setStatus('Collecting data from NVR ('+brand+' '+ip+')...');
  el('nvcCollectBtn').disabled=true;
  collectRequest({brand:brand,ip:ip,port:port,user:user,password:pass,site:site,label:label})
    .then(function(result){
      el('nvcCollectBtn').disabled=false;
      if(!result||!result.ok){
        setStatus((result&&result.message)||'Collect failed.',false);
        return;
      }
      if(remember){
        rememberPassword(ip,user,pass).then(function(ok){
          if(!ok)setStatus('Data collected, but the password could not be saved encrypted (crypto not available).');
        });
      }else forgetPassword(ip,user);
      var snap=applySnapshot(result);
      var saved=false;
      if(site&&!snap.simulated){
        saved=saveSite(site);
        if(saved)setStatus(snapshotSummary(snap,lastDiff)+' Site saved: '+site+
          ' ('+state.entries.length+' cameras, Site Portal).');
      }
      el('nvcPass').value='';
      if(!saved)setStatus(snapshotSummary(snap,lastDiff)+
        (site?'':' Enter a site name and tap Save Site Data to save this site.'));
    })
    .catch(function(e){
      el('nvcCollectBtn').disabled=false;
      setStatus('Collect failed: '+(e&&e.message?e.message:e),false);
    });
}
function downloadText(filename,text,mime){
  return saveDownload(filename,text,mime||'text/plain');
}
function buildPage(){
  if(el('nvrCompareTab')||el('page-nvrcompare'))return;
  var android=!!document.querySelector('aside#sidebar')&&typeof window.Android!=='undefined';
  var sec=document.createElement('section');
  if(android){
    if(typeof titles!=='undefined')titles.nvrcompare='NVR Compare';
    var side=document.querySelector('aside#sidebar');
    if(side&&!side.querySelector('[data-page="nvrcompare"]')){
      var nb=document.createElement('button');
      nb.className='nav';nb.setAttribute('data-page','nvrcompare');
      nb.textContent='NVR Compare';nb.onclick=openCompare;
      side.appendChild(nb);
    }
    sec.id='page-nvrcompare';sec.className='page';
  }else{
    var nav=document.querySelector('nav');
    if(nav&&!nav.querySelector('[data-tab="nvrCompareTab"]')){
      var b=document.createElement('button');
      b.setAttribute('data-tab','nvrCompareTab');b.textContent='NVR Compare';
      b.onclick=openCompare;
      var anchor=nav.querySelector('[data-tab="nvrTab"]');
      if(anchor&&anchor.nextSibling)nav.insertBefore(b,anchor.nextSibling);else nav.appendChild(b);
    }
    sec.id='nvrCompareTab';sec.className='tab';sec.style.display='none';
  }
  sec.innerHTML='<style>.nvc-wrap{max-width:980px;margin:0 auto}.nvc-sub{margin:2px 0 10px;opacity:.75;font-size:13px}.nvc-opts{display:grid;grid-template-columns:repeat(2,1fr);gap:8px;margin:10px 0}@media(min-width:700px){.nvc-opts{grid-template-columns:repeat(4,1fr)}}.nvc-opt{padding:13px 8px;border-radius:12px;border:1px solid #0e7490;background:#0e7490;color:#fff;font-weight:700;font-size:14px;cursor:pointer}.nvc-opt-on{background:#083344;outline:3px solid #22c55e}.nvc-panel{border:1px solid #cfe3d8;border-radius:14px;padding:14px;margin:8px 0;background:#fff;color:#10231b}.nvc-panel h3{margin:0 0 10px}.nvc-field{display:block;margin:0 0 10px;font-size:13px;font-weight:600}.nvc-field input,.nvc-field select,.nvc-field textarea{display:block;width:100%;box-sizing:border-box;margin-top:4px;padding:11px;border:1px solid #b6c9bd;border-radius:10px;font-size:15px;background:#fff;color:#10231b}.nvc-btn{display:block;width:100%;box-sizing:border-box;padding:13px;margin:8px 0;border:0;border-radius:12px;background:#0e7a4f;color:#fff;font-weight:700;font-size:15px;cursor:pointer}.nvc-btn2{background:#e8f1ec;color:#0e3b2e;border:1px solid #b6c9bd}.nvc-check{display:flex;gap:8px;align-items:center;font-size:13px;margin:8px 0}.nvc-cards{display:grid;grid-template-columns:repeat(2,1fr);gap:8px;margin:12px 0}@media(min-width:700px){.nvc-cards{grid-template-columns:repeat(4,1fr)}}.nvc-card{border:0;border-radius:14px;padding:14px 10px;color:#fff;cursor:pointer;text-align:left}.nvc-card-num{display:block;font-size:28px;font-weight:800;line-height:1.1}.nvc-card-lb{display:block;font-size:13px;font-weight:700;opacity:.95}.nvc-card-on{outline:3px solid #f59e0b;outline-offset:2px}.nvc-c-total{background:#0e3b2e}.nvc-c-live{background:#15803d}.nvc-c-off{background:#b91c1c}.nvc-c-empty{background:#a16207}.nvc-c-dup{background:#7e22ce}.nvc-c-ip{background:#b45309}.nvc-c-net{background:#1d4ed8}.nvc-c-miss{background:#475569}.nvc-c-sameip{background:#0f766e}.nvc-nvrs{display:grid;grid-template-columns:repeat(2,1fr);gap:8px;margin:8px 0}@media(min-width:700px){.nvc-nvrs{grid-template-columns:repeat(3,1fr)}}.nvc-nvr{border:1px solid #b6c9bd;border-radius:14px;padding:12px;background:#f2f8f4;color:#10231b;cursor:pointer;text-align:left}.nvc-nvr-name{display:block;font-weight:800;font-size:16px}.nvc-nvr-num{display:block;font-size:20px;font-weight:800;color:#0e7a4f}.nvc-nvr-sub{display:block;font-size:12px;opacity:.8}.nvc-search{width:100%;box-sizing:border-box;padding:11px;border:1px solid #b6c9bd;border-radius:10px;font-size:15px;margin:6px 0 10px}.nvc-item{border:1px solid #d7e3ef;border-radius:12px;padding:10px 12px;margin:0 0 8px;background:#fff;color:#10231b}.nvc-item-top{display:flex;justify-content:space-between;gap:8px;align-items:center;margin-bottom:4px}.nvc-line{display:flex;gap:10px;padding:2px 0;font-size:13px;word-break:break-all}.nvc-line span{flex:0 0 62px;opacity:.65;font-weight:600}.nvc-serial{word-break:break-all}.nvc-tag{padding:2px 8px;border-radius:8px;font-size:11px;font-weight:700;white-space:nowrap}.nvc-dup-line mark{background:#fde68a;color:#581c87;padding:0 3px;border-radius:3px}.nvc-dup-line{margin-top:6px;padding:8px 10px;border-radius:9px;background:#f3e8ff;color:#581c87;font-size:13px;font-weight:700}.nvc-tag-live{background:#dcfce7;color:#166534}.nvc-tag-off{background:#fee2e2;color:#991b1b}.nvc-tag-empty{background:#fef3c7;color:#92400e}.nvc-item-live{background:#f0fdf4;border-color:#86efac}.nvc-item-off{background:#fef2f2;border-color:#fca5a5}.nvc-item-empty{background:#fffbeb;border-color:#fcd34d}.nvc-tag-dup{background:#f3e8ff;color:#6b21a8}.nvc-tag-mid{background:#fef3c7;color:#92400e}.nvc-empty{opacity:.75}.nvc-back{display:inline-block;padding:10px 16px;margin:0 0 10px;border:1px solid #0e7490;border-radius:10px;background:#fff;color:#0e7490;font-weight:800;font-size:15px;cursor:pointer}.nvc-page-title{margin:0 0 10px;font-size:22px}.nvc-report{border:1px solid #cfe3d8;border-radius:12px;padding:12px;background:#f8fbf9;color:#10231b;margin-top:10px}.nvc-toolbar{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 10px}.nvc-tool{flex:1 1 auto;padding:10px 12px;border:1px solid #b6c9bd;border-radius:10px;background:#e8f1ec;color:#0e3b2e;font-weight:800;font-size:14px;cursor:pointer}.nvc-tool:disabled{opacity:.4;cursor:default}.nvc-tool-del{background:#fee2e2;color:#991b1b;border-color:#fca5a5}.nvc-dlchoice .nvc-tool{background:#0e7a4f;color:#fff;border-color:#0e7a4f}.nvc-site-row{display:flex;gap:10px;align-items:center;border:1px solid #d7e3ef;border-radius:12px;padding:10px 12px;margin:0 0 8px;background:#fff;color:#10231b;cursor:pointer}.nvc-site-sel{outline:2px solid #0e7a4f}.nvc-site-check{width:22px;height:22px;flex:0 0 auto;accent-color:#0e7a4f}.nvc-site-main{flex:1;min-width:0}.nvc-site-main b{display:block;font-size:16px}.nvc-site-meta{display:block;font-size:12px;opacity:.75;margin-top:2px}.nvc-site-arrow{font-size:24px;opacity:.5}.nvc-tabs{display:flex;gap:8px;overflow-x:auto;padding:10px 0 2px}.nvc-tab{flex:0 0 auto;padding:10px 14px;border:1px solid #b6c9bd;border-radius:12px;background:#f2f8f4;color:#10231b;font-weight:800;font-size:16px;cursor:pointer;text-align:left}.nvc-tab span{display:block;font-size:11px;font-weight:600;opacity:.75;margin-top:2px}.nvc-tab-on{background:#0e7a4f;color:#fff;border-color:#0e7a4f}.nvc-icon-btn{flex:0 0 auto;width:38px;height:38px;padding:0;border:1px solid #b6c9bd;border-radius:10px;background:#e8f1ec;color:#0e3b2e;font-size:17px;font-weight:800;cursor:pointer}.nvc-icon-btn:disabled{opacity:.4;cursor:default}.nvc-icon-del{background:#fee2e2;color:#991b1b;border-color:#fca5a5}.nvc-menu-wrap{position:relative;flex:0 0 auto}.nvc-menu{position:absolute;right:0;top:42px;z-index:30;min-width:190px;background:#fff;border:1px solid #b6c9bd;border-radius:12px;box-shadow:0 8px 24px rgba(0,0,0,.18);padding:6px}.nvc-menu button{display:block;width:100%;text-align:left;padding:10px 12px;border:0;border-radius:8px;background:#fff;color:#10231b;font-size:14px;font-weight:700;cursor:pointer}.nvc-menu button:active{background:#e8f1ec}.nvc-menu .nvc-menu-del{color:#991b1b}.nvc-menu .nvc-menu-sub{padding-left:28px;color:#0e7a4f}.nvc-toolbar-compact .nvc-tool{flex:0 0 auto}.nvc-ov-grid{display:grid;grid-template-columns:1fr;gap:10px;margin:0 0 12px}@media(min-width:700px){.nvc-ov-grid{grid-template-columns:repeat(2,1fr)}}.nvc-ov-card{border:1px solid #cfe3d8;border-radius:14px;padding:10px 12px;background:#fff;color:#10231b}.nvc-ov-body{display:flex;gap:12px;align-items:center;margin:4px 0}.nvc-donut{width:72px;height:72px;flex:0 0 auto}.nvc-donut-num{font-size:19px;font-weight:800;fill:#0e7a4f}.nvc-ov-legend{font-size:13px;line-height:1.65}.nvc-dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:6px}.nvc-ov-card .nvc-btn{padding:10px;margin:6px 0 2px;font-size:14px;border-radius:10px}.nvc-ov-stats{display:grid;grid-template-columns:repeat(2,1fr);gap:8px;margin:10px 0}@media(min-width:700px){.nvc-ov-stats{grid-template-columns:repeat(4,1fr)}}.nvc-ov-stat{border:1px solid #d7e3ef;border-radius:12px;padding:10px;background:#fff;text-align:center}.nvc-ov-stat b{display:block;font-size:19px;color:#0e7a4f}.nvc-ov-stat span{font-size:12px;opacity:.75;font-weight:700}.nvc-idf-head{display:flex;width:100%;justify-content:space-between;gap:8px;align-items:center;border:0;background:none;color:#10231b;text-align:left;padding:2px 0;cursor:pointer;font-size:15px}</style><div class="nvc-wrap"><h2 id="nvcSectionTitle">NVR Compare</h2>'+
   '<div id="nvcSimBanner" style="display:none;background:#713f12;color:#fde68a;border-radius:10px;padding:8px 12px;margin:8px 0"><b>SIMULATED DATA</b> — test sample, not real data.</div>'+
   '<p id="nvcStatus"></p>'+
   '<div id="nvcView-main">'+
   '<div class="nvc-opts">'+
   '<button type="button" class="nvc-opt" id="nvcOpt-import">Import Excel</button>'+
   '<button type="button" class="nvc-opt" id="nvcOpt-collect">Collect from NVR</button>'+
   '<button type="button" class="nvc-opt" id="nvcOpt-scan">Scan Compare</button>'+
   '<button type="button" class="nvc-opt" id="nvcOpt-report">Total Report Excel</button>'+
   '<button type="button" class="nvc-opt" id="nvcOpt-sites">Site Portal</button>'+
   '<button type="button" class="nvc-opt" id="nvcOpt-clear">Clear Data</button></div>'+
   '<div class="nvc-cards" id="nvcTotals"></div>'+
   '<div class="nvc-nvrs" id="nvcPerNvr"></div>'+
   '<div class="nvc-panel" id="nvcSaveBlock" style="display:none">'+
   '<label class="nvc-field">Save this result as site<input id="nvcSiteName" placeholder="e.g. Dar Al Buteen"></label>'+
   '<label class="nvc-field">IDF name (optional)<input id="nvcIdfNameMain" placeholder="e.g. IDF-1"></label>'+
   '<label class="nvc-field">IDF location (optional)<input id="nvcIdfLocMain" placeholder="e.g. Ground Floor electrical room"></label>'+
   '<label class="nvc-field">Switch model / IP (optional)<input id="nvcIdfSwitchMain" placeholder="e.g. DS-3E1526P-SI or 192.168.2.10"></label>'+
   '<label class="nvc-field">Portal PIN (to save passwords)<input id="nvcSitePin" type="password" inputmode="numeric" autocomplete="off"></label>'+
   '<label class="nvc-field">NVR username<input id="nvcNvrPwUser" value="admin"></label>'+
   '<label class="nvc-field">NVR password (optional)<input id="nvcNvrPw" type="password" autocomplete="off"></label>'+
   '<label class="nvc-field">Camera username<input id="nvcCamPwUser" value="admin"></label>'+
   '<label class="nvc-field">Camera password, all cameras (optional)<input id="nvcCamPw" type="password" autocomplete="off"></label>'+
   '<button type="button" class="nvc-btn" id="nvcSaveSite">Save Site Data</button></div></div>'+
   '<div class="nvc-panel" id="nvcPanel-import" style="display:none">'+
   '<button type="button" class="nvc-back" data-nvc-back="1">&larr; Back</button><h3 class="nvc-page-title">Import Excel</h3>'+
   '<label class="nvc-field">Excel / CSV file<input type="file" id="nvcFile" accept=".xlsx,.xlsm,.csv,.txt"></label>'+
   '<label class="nvc-field">NVR name (CSV / paste)<input id="nvcNvrName" value="NVR 1"></label>'+
   '<label class="nvc-field">Or paste here<textarea id="nvcPaste" rows="4" placeholder="No,Status,IP,Name,Model,Serial Number"></textarea></label>'+
   '<button type="button" class="nvc-btn" id="nvcImportPaste">Import</button>'+
   '<button type="button" class="nvc-btn nvc-btn2" id="nvcClear">Clear list</button></div>'+
   '<div class="nvc-panel" id="nvcPanel-collect" style="display:none">'+
   '<button type="button" class="nvc-back" data-nvc-back="1">&larr; Back</button><h3 class="nvc-page-title">Collect Data from NVR</h3>'+
   '<label class="nvc-field">Site name<input id="nvcSite" placeholder="Site / customer"></label>'+
   '<label class="nvc-field">NVR name<input id="nvcLabel" value="NVR 1"></label>'+
   '<label class="nvc-field">Brand<select id="nvcBrand"><option>Hikvision</option><option>Dahua</option><option>CP Plus</option><option>UNV</option><option>Other</option></select></label>'+
   '<label class="nvc-field">NVR IP<input id="nvcIp" placeholder="192.168.1.200" inputmode="decimal"></label>'+
   '<label class="nvc-field">Port<input id="nvcPort" value="80" inputmode="numeric"></label>'+
   '<label class="nvc-field">Username<input id="nvcUser" value="admin"></label>'+
   '<label class="nvc-field">Password<input id="nvcPass" type="password" autocomplete="off"></label>'+
   '<label class="nvc-check"><input type="checkbox" id="nvcRemember"> Save password encrypted (only on this device)</label>'+
   '<button type="button" class="nvc-btn" id="nvcCollectBtn">Collect Data from NVR</button>'+
   '<button type="button" class="nvc-btn nvc-btn2" id="nvcSimCollect">Simulated test</button>'+
   '<label class="nvc-field">IDF name (optional)<input id="nvcIdfNameCollect" placeholder="e.g. IDF-1"></label>'+
   '<label class="nvc-field">IDF location (optional)<input id="nvcIdfLocCollect" placeholder="e.g. Ground Floor electrical room"></label>'+
   '<label class="nvc-field">Switch model / IP (optional)<input id="nvcIdfSwitchCollect" placeholder="e.g. DS-3E1526P-SI or 192.168.2.10"></label>'+
   '<label class="nvc-field">Portal PIN (to save NVR password with site)<input id="nvcSitePinCollect" type="password" inputmode="numeric" autocomplete="off"></label>'+
   '<button type="button" class="nvc-btn" id="nvcSaveSiteCollect">Save Site Data</button>'+
   '</div>'+
   '<div class="nvc-panel" id="nvcPanel-scan" style="display:none">'+
   '<button type="button" class="nvc-back" data-nvc-back="1">&larr; Back</button><h3 class="nvc-page-title">Scan Compare</h3>'+
   '<button type="button" class="nvc-btn" id="nvcUseScan">Use latest scan</button>'+
   '<button type="button" class="nvc-btn nvc-btn2" id="nvcSimulated">Simulated sample (test)</button>'+
   '<label class="nvc-field">Manual scan<textarea id="nvcManualScan" rows="4" placeholder="IP,Serial,MAC,Name,Model"></textarea></label>'+
   '<button type="button" class="nvc-btn nvc-btn2" id="nvcUseManual">Use manual scan</button>'+
   '<label class="nvc-field">Save this result as site<input id="nvcSiteNameScan" placeholder="e.g. Dar Al Buteen"></label>'+
   '<label class="nvc-field">IDF name (optional)<input id="nvcIdfNameScan" placeholder="e.g. IDF-1"></label>'+
   '<label class="nvc-field">IDF location (optional)<input id="nvcIdfLocScan" placeholder="e.g. Ground Floor electrical room"></label>'+
   '<label class="nvc-field">Switch model / IP (optional)<input id="nvcIdfSwitchScan" placeholder="e.g. DS-3E1526P-SI or 192.168.2.10"></label>'+
   '<label class="nvc-field">Portal PIN (to save passwords)<input id="nvcSitePinScan" type="password" inputmode="numeric" autocomplete="off"></label>'+
   '<label class="nvc-field">NVR username<input id="nvcNvrPwUserScan" value="admin"></label>'+
   '<label class="nvc-field">NVR password (optional)<input id="nvcNvrPwScan" type="password" autocomplete="off"></label>'+
   '<label class="nvc-field">Camera username<input id="nvcCamPwUserScan" value="admin"></label>'+
   '<label class="nvc-field">Camera password, all cameras (optional)<input id="nvcCamPwScan" type="password" autocomplete="off"></label>'+
   '<button type="button" class="nvc-btn" id="nvcSaveSiteScan">Save Site Data</button></div>'+
   '<div class="nvc-panel" id="nvcPanel-report" style="display:none">'+
   '<button type="button" class="nvc-back" data-nvc-back="1">&larr; Back</button><h3 class="nvc-page-title">Total Report Excel</h3>'+
   '<button type="button" class="nvc-btn" id="nvcTotalReport">Total Report Excel (.xlsx) download</button>'+
   '<button type="button" class="nvc-btn nvc-btn2" id="nvcPpmCsv">PPM/CRM Report CSV</button>'+
   '<button type="button" class="nvc-btn nvc-btn2" id="nvcPpmExcel">PPM/CRM Report Excel</button>'+
   '<button type="button" class="nvc-btn nvc-btn2" id="nvcExport">Export CSV report</button>'+
   '<div id="nvcReport"></div></div>'+
   '<div class="nvc-panel" id="nvcPanel-sites" style="display:none">'+
   '<button type="button" class="nvc-back" data-nvc-back="1">&larr; Back</button><h3 class="nvc-page-title">Site Portal</h3>'+
   '<label class="nvc-field">Search site<input id="nvcSiteSearch" placeholder="Type site name"></label>'+
   '<div id="nvcSitesList"></div></div>'+
   '<div class="nvc-panel" id="nvcPanel-clear" style="display:none">'+
   '<button type="button" class="nvc-back" data-nvc-back="1">&larr; Back</button><h3 class="nvc-page-title">Clear Data</h3>'+
   '<p class="nvc-empty">This clears the current imported / collected / scan data so you can check the next site. Saved sites are not deleted.</p>'+
   '<button type="button" class="nvc-btn" id="nvcClearData" style="background:#b91c1c">Clear Current Data</button></div>'+
   '<div class="nvc-panel" id="nvcPanel-sitedetail" style="display:none">'+
   '<button type="button" class="nvc-back" id="nvcPortalBack">&larr; Back to Site Portal</button>'+
   '<h3 class="nvc-page-title">Site Details</h3><div id="nvcSiteDetail"></div></div>'+
   '<div class="nvc-panel" id="nvcPanel-siteedit" style="display:none">'+
   '<button type="button" class="nvc-back" id="nvcEditBack">&larr; Back to Site Portal</button>'+
   '<h3 class="nvc-page-title">Edit Site</h3><div id="nvcSiteEdit"></div></div>'+
   '<div id="nvcView-detail" style="display:none">'+
   '<button type="button" class="nvc-back" data-nvc-back="1">&larr; Back</button>'+
   '<h3 class="nvc-page-title" id="nvcDetailTitle">Total Camera</h3>'+
   '<input class="nvc-search" id="nvcSearch" placeholder="Search IP / serial / name">'+
   '<div id="nvcResults"></div></div></div>';
  (document.querySelector('main')||document.body).appendChild(sec);
  el('nvcFile').onchange=function(){readFile(this.files&&this.files[0]);this.value='';};
  el('nvcImportPaste').onclick=function(){
    importEntries(parseDelimited(el('nvcPaste').value,el('nvcNvrName').value),'paste');
  };
  el('nvcClear').onclick=function(){clearData();};
  el('nvcUseScan').onclick=function(){
    state.manualScan=null;state.scanDone=true;state.simulated=false;state.panel='';state.page='main';state.view={kind:'total',value:''};persist();render();window.scrollTo(0,0);
    setStatus('Using latest scan: '+latestScanDevices().length+' devices. If the scan is old, run a new scan in Device Management first.');
  };
  el('nvcSimulated').onclick=function(){
    var sim=simulatedData();
    state.entries=sim.entries;state.manualScan=sim.scan;state.scanDone=true;state.simulated=true;
    state.importedName='SIMULATED sample';state.panel='';state.page='main';state.view={kind:'total',value:''};persist();render();window.scrollTo(0,0);
    setStatus('SIMULATED DATA loaded — test sample, not real site data.');
  };
  el('nvcUseManual').onclick=function(){
    var rows=parseScanText(el('nvcManualScan').value);
    if(!rows.length){setStatus('No device found in manual scan. Format: IP,Serial,MAC,Name,Model',false);return;}
    state.manualScan=rows;state.scanDone=true;state.simulated=false;state.panel='';state.page='main';state.view={kind:'total',value:''};persist();render();window.scrollTo(0,0);
    setStatus('Using manual scan: '+rows.length+' devices.');
  };
  el('nvcExport').onclick=exportCsv;
  el('nvcSearch').oninput=debounce(render,160);
  ['import','collect','scan','report','sites','clear'].forEach(function(name){
    el('nvcOpt-'+name).onclick=function(){
      state.page=name;render();if(name==='sites')renderSites();window.scrollTo(0,0);
    };
  });
  el('nvcSaveSite').onclick=function(){
    if(saveSite(el('nvcSiteName').value))el('nvcSiteName').value='';
  };
  el('nvcSaveSiteCollect').onclick=function(){saveSite(el('nvcSite').value);};
  el('nvcSaveSiteScan').onclick=function(){
    if(saveSite(el('nvcSiteNameScan').value))el('nvcSiteNameScan').value='';
  };
  var siteSearchDebounced=debounce(function(){renderSites(true);},160);
  el('nvcSiteSearch').oninput=function(){siteSearchQuery=this.value;siteSearchDebounced();};
  el('nvcEditBack').onclick=function(){
    state.page='sites';render();renderSites();window.scrollTo(0,siteListScrollY||0);
  };
  el('nvcPortalBack').onclick=function(){
    state.page='sites';render();renderSites();window.scrollTo(0,siteListScrollY||0);
  };
  var clearBtn=el('nvcClearData');
  clearBtn.onclick=function(){
    if(clearBtn.getAttribute('data-armed')==='1'){
      clearBtn.removeAttribute('data-armed');clearBtn.textContent='Clear Current Data';
      clearData();
    }else{
      clearBtn.setAttribute('data-armed','1');
      clearBtn.textContent='Tap again to clear current data';
    }
  };
  document.querySelectorAll('[data-nvc-back]').forEach(function(b){
    b.onclick=function(){state.page='main';render();window.scrollTo(0,0);};
  });
  el('nvcCollectBtn').onclick=doCollect;
  el('nvcSimCollect').onclick=function(){
    var sim=simulatedCollect();
    saveSnapshot(sim.previous);
    var snap=applySnapshot(sim.current);
    setStatus('SIMULATED DATA collected — test sample, not real NVR data. '+snapshotSummary(snap,lastDiff));
  };
  el('nvcPpmCsv').onclick=function(){
    if(!lastSnapshot){setStatus('Collect from the NVR first, then the PPM report will export.',false);return;}
    setStatus('Saving PPM/CRM CSV report...');
    downloadText('ainview-ppm-report.csv',ppmReportCsv(lastSnapshot,lastDiff,currentSiteIdfs(lastSnapshot.site)),'text/csv')
      .then(function(res){reportSaved(res,'PPM/CRM CSV report');});
  };
  el('nvcPpmExcel').onclick=function(){
    if(!lastSnapshot){setStatus('Collect from the NVR first, then the PPM report will export.',false);return;}
    setStatus('Saving PPM/CRM Excel report...');
    downloadText('ainview-ppm-report.xls',ppmReportExcel(lastSnapshot,lastDiff,currentSiteIdfs(lastSnapshot.site)),'application/vnd.ms-excel')
      .then(function(res){reportSaved(res,'PPM/CRM Excel report');});
  };
  el('nvcTotalReport').onclick=function(){
    var all=loadSnapshots(),snaps=[];
    Object.keys(all).forEach(function(k){
      var list=all[k];
      if(Array.isArray(list)&&list.length)snaps.push(list[list.length-1]);
    });
    if(lastSnapshot&&!snaps.some(function(x){return snapshotKey(x)===snapshotKey(lastSnapshot);}))
      snaps.push(lastSnapshot);
    if(!snaps.length&&!state.entries.length){
      setStatus('Collect from the NVR or import the NVR list first, then the Total Report will be made.',false);
      return;
    }
    var result=compare(state.entries,currentScan(),{scanDone:state.scanDone});
    var bytes=buildTotalReportXlsx(snaps,state.entries,result,
      {site:lastSnapshot?lastSnapshot.site:(state.siteName||''),simulated:state.simulated,
      idfs:currentSiteIdfs(lastSnapshot?lastSnapshot.site:state.siteName)});
    var fname='ainview-total-report-'+new Date().toISOString().slice(0,10)+'.xlsx';
    setStatus('Saving Total Report Excel...');
    saveDownload(fname,bytes,'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
      .then(function(res){
        if(res.ok&&res.verified)
          setStatus('Total Report Excel saved to Downloads/'+res.name+
            ': Summary + per-NVR sheets + Offline + Duplicate/IP-Changed'+
            (state.simulated?' (SIMULATED DATA)':'')+'.');
        else reportSaved(res,'Total Report Excel');
      });
  };
  var recall=function(){
    recallPassword(s(el('nvcIp').value),s(el('nvcUser').value)).then(function(pw){
      if(pw&&!el('nvcPass').value){el('nvcPass').value=pw;el('nvcRemember').checked=true;}
    });
  };
  el('nvcIp').onchange=recall;el('nvcUser').onchange=recall;
  renderReportPreview();
  /* Home tile (Tools group), retry while home is still building. */
  var tries=0;
  (function addTile(){
    tries++;
    var groups=document.querySelectorAll('.nv-home-group'),done=false;
    for(var i=0;i<groups.length;i++){
      if(/Tools|Device/.test(groups[i].textContent)){
        var grid=groups[i].querySelector('.nv-home-grid');
        if(grid){
          if(!grid.querySelector('[data-nvrcompare-tile]')){
            var t=document.createElement('button');
            t.className='nv-home-tile';t.setAttribute('data-nvrcompare-tile','1');
            t.innerHTML='<span class="nv-home-ic" style="background:#0e7490"><svg viewBox="0 0 24 24"><path d="M8 7h13M8 12h13M8 17h13M3.5 7h.01M3.5 12h.01M3.5 17h.01"/></svg></span><span class="nv-home-lb">NVR Compare</span>';
            t.onclick=openCompare;
            grid.appendChild(t);
          }
          done=true;break;
        }
      }
    }
    if(!done&&tries<6)setTimeout(addTile,500);
  })();
  render();
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',buildPage);
else buildPage();
})();
/* AinV Ai - inbuilt offline assistant for AinV Solution v1.5.12.50 (original code).
   Online brain: Google Gemini API with the user's own free API key,
   stored only on this device and sent only to Google's Gemini endpoint.
   Offline: real app actions (open pages, scan, search saved devices /
   Site Vault masked, calculations), built-in CCTV/network knowledge,
   Roman Urdu spelling aliases, and user-taught answers (seekho:).
   Site Vault passwords are never sent to Gemini; shown in chat only masked, with Show/Copy after vault unlock. */
(function(){
'use strict';
function $(i){return document.getElementById(i);}
function esc(v){return String(v==null?'':v).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');}
var isAndroid=!!$('page-home');
var PAGES={
 home:{a:'home',d:'home',label:'Home'},
 scanner:{a:'scanner',d:'scanTab',label:'IP Scanner'},
 saved:{a:'saved',d:'savedTab',label:'Saved Devices'},
 vault:{a:'vault',d:'vaultTab',label:'Site Vault'},
 bandwidth:{a:'bandwidth',d:'bandwidthTab',label:'Bandwidth / Load'},
 nvrcompare:{a:'nvrcompare',d:'nvrCompareTab',label:'NVR Compare'},
 calculator:{a:'calculator',d:'calcTab',label:'Calculator'},
 batch:{a:'batch',d:'batchTab',label:'Batch IP Plan'},
 reset:{a:'reset',d:'resetTab',label:'Device Reset'},
 nvrpass:{a:'nvrpass',d:'nvrTab',label:'NVR Camera Passwords'},
 memory:{a:'nvrcompare',d:'nvrCompareTab',label:'Site Portal'},
 update:{a:'update',d:'updateTab',label:'Check Update'},
 assistant:{a:'assistant',d:'assistantTab',label:'AinV Ai'},
 settings:{a:'settings',d:'settingsTab',label:'Settings'},
 aisettings:{a:'settings',d:'settingsTab',label:'Settings'}
};
var CUR_PAGE='home',PREV_PAGE='home';
function settingsBack(){
 var st=$('settingsTab');
 if(st&&st.classList.contains('ainvShow')){st.classList.remove('ainvShow');var inp=$('ainvInput');if(inp)inp.focus();return true;}
 var back=(PREV_PAGE&&PREV_PAGE!=='settings'&&PREV_PAGE!=='aisettings')?PREV_PAGE:'home';
 return openPage(back);
}
if(typeof window!=='undefined'){window.AinVSettingsBack=settingsBack;
 document.addEventListener('keydown',function(e){
  if(e.key!=='Escape')return;
  var st=$('settingsTab'),sp=$('page-settings');
  var shown=(st&&(st.classList.contains('ainvShow')||st.style.display==='block'))||(sp&&sp.classList.contains('on'));
  if(shown)settingsBack();
 });}
function openPage(key){
 var p=PAGES[key];if(!p)return false;
 var normKey=(key==='aisettings')?'settings':key;
 if(normKey!==CUR_PAGE){PREV_PAGE=CUR_PAGE;CUR_PAGE=normKey;}
 if(isAndroid){
   if(key==='bandwidth'&&!$('page-bandwidth')&&typeof window.tab==='function'){window.tab('bandwidthTab',document.querySelector('[data-tab=bandwidthTab]'));return true;}
   if(key==='nvrcompare'&&!$('page-nvrcompare')&&typeof window.tab==='function'){window.tab('nvrCompareTab',document.querySelector('[data-tab=nvrCompareTab]'));return true;}
   if(typeof window.go==='function'&&$('page-'+p.a)){window.go(p.a);return true;}
   if(typeof window.tab==='function'&&$(p.d)){window.tab(p.d,document.querySelector('[data-tab='+p.d+']'));return true;}
 }else{
   if(key==='assistant'){var fp=$('assistantTab');if(fp){fp.style.display='block';var inp=$('ainvInput');if(inp)inp.focus();return true;}}
   if(typeof window.tab==='function'&&$(p.d)){window.tab(p.d,document.querySelector('[data-tab='+p.d+']'));return true;}
 }
 return false;
}
/* Voice note: record -> voice bubble -> transcript -> same routing ->
   voice reply bubble (TTS). Passwords kabhi bolay nahi jate. */
var VOICE_REPLY=false, SPEAK_TEXTS={}, SPEAK_SEQ=0;
function fmtDur(sec){sec=Math.max(0,Math.round(sec||0));return Math.floor(sec/60)+':'+('0'+(sec%60)).slice(-2);}
function detectLang(text){
 if(typeof LANG!=='undefined'&&LANG==='en')return 'en-US';
 if(typeof LANG!=='undefined'&&(LANG==='roman'||LANG==='ur'))return 'ur-PK';
 if(/[\u0600-\u06FF]/.test(text))return 'ur-PK';
 if(/\b(hai|karo|kar|ka|ki|ke|mein|nahi|batao|check|slow|laptop|camera|password|site|dhundo|dikhao|kholo|haan|theek|awaz|bolen|sunen|chahiye|kya|aur|bhi)\b/i.test(text))return 'ur-PK';
 return 'en-US';
}
function cleanFinalText(txt){
 txt=String(txt||'');
 try{if(!/salam|assalam/i.test((typeof CTX!=='undefined'&&CTX.lastUserText)||''))txt=txt.replace(/^\s*(walaikum|wa alaikum|waalaikum)[^.!\n]*[.!]?\s*/i,'');}catch(e){}
 txt=txt.replace(/<think>[\s\S]*?<\/think>/gi,' ');
 txt=txt.replace(/^\s*(thinking|thought|reasoning)\s*:[^\n]*\n?/gim,' ');
 txt=txt.replace(/\*\*([^*]+)\*\*/g,'$1').replace(/\*([^*]+)\*/g,'$1');
 txt=txt.replace(/`{1,3}([^`]*)`{1,3}/g,'$1').replace(/^#{1,6}\s*/gm,'');
 txt=txt.replace(/\b(Online soch rahi hun|Thinking online|آن لائن سوچ رہی ہوں|check kar rahi hun|Kar rahi hun|thoda intezaar karo)\b[^.!?\n]*[.!?…]*/gi,' ');
 return txt.replace(/\s+/g,' ').trim();
}
function spokenText(html){
 var txt=cleanFinalText(plainText(html));
 if(/Password:|••••|Copy Password/.test(txt)){
   return 'Password found. The password is written in chat; tap Show to see it. I never speak passwords.';
 }
 return txt.replace(/[\u{1F000}-\u{1FAFF}\u{2600}-\u{27BF}]/gu,' ').replace(/Show|Copy Password|Copy ho gaya|Copied/g,'').replace(/\s+/g,' ').trim().slice(0,600);
}
function voiceOn(){try{return localStorage.getItem('ainv_voice_on')!=='0';}catch(e){return true;}}
var VOICE_CHOICES=['Aoede','Kore','Puck','Charon','Fenrir','Leda','Zephyr','phone-ur'];
function voiceName(){try{var v=localStorage.getItem('ainv_voice_name')||'Aoede';return VOICE_CHOICES.indexOf(v)>=0?v:'Aoede';}catch(e){return 'Aoede';}}
/* Ek waqt mein sirf EK awaz: har nayi playback pehle wali ko rokti hai,
   aur generation token purani (stale) TTS replies ko phenk deta hai taake
   jaldi jaldi tap karne se awazein overlap na hon. */
var PLAY_GEN=0,CURRENT_AUDIO=null,CURRENT_ONSTOP=null,SPEAKING_KEY=null;
function playbackState(){return {gen:PLAY_GEN,speakingKey:SPEAKING_KEY,hasAudio:!!CURRENT_AUDIO};}
function stopAllAudio(){
 PLAY_GEN++;
 if(CURRENT_AUDIO){try{CURRENT_AUDIO.pause();CURRENT_AUDIO.currentTime=0;}catch(e){}CURRENT_AUDIO=null;}
 try{if(isAndroid&&window.Android&&Android.stopSpeak)Android.stopSpeak();}catch(e){}
 try{if(window.speechSynthesis)window.speechSynthesis.cancel();}catch(e){}
 SPEAKING_KEY=null;
 if(CURRENT_ONSTOP){var cb=CURRENT_ONSTOP;CURRENT_ONSTOP=null;try{cb(false);}catch(e){}}
}
function audioUrl(b64,mime){
 var bin=atob(b64),len=bin.length;
 /* Gemini 3.8 TTS tayyar WAV bhejta hai; us par dusra header lagane se shor aata hai.
    Sirf raw PCM ko WAV header mein lapeto. */
 if((mime&&mime.indexOf('wav')>=0)||bin.slice(0,4)==='RIFF'){
  var raw=new Uint8Array(len);for(var k=0;k<len;k++)raw[k]=bin.charCodeAt(k);
  return URL.createObjectURL(new Blob([raw],{type:'audio/wav'}));
 }
 var buf=new ArrayBuffer(44+len),v=new DataView(buf);
 function wstr(o,str){for(var i=0;i<str.length;i++)v.setUint8(o+i,str.charCodeAt(i));}
 wstr(0,'RIFF');v.setUint32(4,36+len,true);wstr(8,'WAVEfmt ');v.setUint32(16,16,true);
 v.setUint16(20,1,true);v.setUint16(22,1,true);v.setUint32(24,24000,true);v.setUint32(28,48000,true);
 v.setUint16(32,2,true);v.setUint16(34,16,true);wstr(36,'data');v.setUint32(40,len,true);
 for(var i=0;i<len;i++)v.setUint8(44+i,bin.charCodeAt(i));
 return URL.createObjectURL(new Blob([buf],{type:'audio/wav'}));
}
function geminiSpeak(text,gen,voice){
 if(!geminiKey()||(typeof navigator!=='undefined'&&navigator.onLine===false))return Promise.resolve(false);
 /* Purana 2.5 preview TTS model 18 Dec 2026 ko band ho raha hai; naya
    gemini-3.8-flash-lite-tts sirf asal alfaaz bolta hai, is liye hidayat
    text mein nahi bhejni warna wo bhi bol di jayegi.
    Voice wohi jo Settings mein select hai, har tap par wohi. */
 return fetch('https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash-lite-tts:generateContent',{
  method:'POST',headers:{'Content-Type':'application/json','x-goog-api-key':geminiKey()},
  body:JSON.stringify({contents:[{parts:[{text:text}]}],generationConfig:{responseModalities:['AUDIO'],speechConfig:{voiceConfig:{prebuiltVoiceConfig:{voiceName:voice}}}}})
 }).then(function(r){return r.json();}).then(function(j){
  if(gen!==PLAY_GEN)return true; /* stale reply: user ne rok diya ya naya tap aa gaya */
  var c=j&&j.candidates&&j.candidates[0];var parts=c&&c.content&&c.content.parts||[];
  for(var i=0;i<parts.length;i++){
   var d=parts[i].inlineData||parts[i].inline_data;
   if(d&&d.data){
    var a=new Audio(audioUrl(d.data,d.mimeType||d.mime_type));
    CURRENT_AUDIO=a;
    a.onended=function(){if(CURRENT_AUDIO===a){CURRENT_AUDIO=null;SPEAKING_KEY=null;if(CURRENT_ONSTOP){var cb=CURRENT_ONSTOP;CURRENT_ONSTOP=null;cb(false);}}};
    return a.play().then(function(){return true;}).catch(function(){if(CURRENT_AUDIO===a)CURRENT_AUDIO=null;return false;});
   }
  }
  return false;
 }).catch(function(){return false;});
}
var VOICE_UNAVAILABLE_NOTED=false;
function voiceUnavailableNote(){
 if(VOICE_UNAVAILABLE_NOTED)return;VOICE_UNAVAILABLE_NOTED=true;
 var log=$('ainvLog');if(!log)return;
 var d=document.createElement('div');
 d.style.cssText='font-size:13px;opacity:.85;margin:6px 48px 6px 0;line-height:1.5';
 d.textContent='Urdu voice is not available on this device, so the voice reply was not played. For online Gemini voice, check your internet and API key; a Hindi voice will not be played as Urdu.';
 log.appendChild(d);log.scrollTop=log.scrollHeight;
}
window.AinVAiVoiceUnavailable=voiceUnavailableNote;
function voiceFailNote(voice){
 var log=$('ainvLog');if(!log)return;
 var d=$('ainvVoiceFailNote');
 if(!d){d=document.createElement('div');d.id='ainvVoiceFailNote';d.style.cssText='font-size:13px;opacity:.85;margin:6px 48px 6px 0;line-height:1.5';log.appendChild(d);}
 d.textContent='The selected voice ('+voice+') could not play right now, so no other voice was played. Check your internet and API key, or select another voice in Settings.';
 log.scrollTop=log.scrollHeight;
}
function speakNow(text,key,onState){
 if(typeof LIVE!=='undefined'&&LIVE.active)stopLive(true);
 text=cleanFinalText(text);
 if(!text||!voiceOn())return;
 key=key||('speak-'+text.slice(0,40));
 /* Wohi button dobara dabao to awaz band (toggle). Dusra button dabao
    to pehli awaz pehle band, phir nayi. Overlap kabhi nahi. */
 if(SPEAKING_KEY===key){stopAllAudio();return;}
 stopAllAudio();
 var gen=PLAY_GEN,voice=voiceName();
 SPEAKING_KEY=key;CURRENT_ONSTOP=onState||null;
 if(onState)onState(true);
 function done(ok){
  if(gen!==PLAY_GEN)return;
  if(!ok){SPEAKING_KEY=null;if(CURRENT_ONSTOP){var cb=CURRENT_ONSTOP;CURRENT_ONSTOP=null;cb(false);}voiceFailNote(voice==='phone-ur'?'Phone Urdu':voice);}
 }
 if(voice==='phone-ur'){done(phoneSpeak(text));return;}
 /* Sirf select ki hui Gemini awaz. Fail ho to saaf message, phone ki
    dusri awaz chup chaap kabhi nahi chalegi. */
 geminiSpeak(text,gen,voice).then(done);
}
function phoneSpeak(text){
 /* Sirf tab jab user ne Settings mein Phone Urdu select kiya ho. */
 if(!text)return false;
 var lang=detectLang(text);
 try{
  if(isAndroid&&window.Android&&Android.speakText){Android.speakText(text,lang);return true;}
  if(window.speechSynthesis){
    var vs=window.speechSynthesis.getVoices()||[],chosen=null;
    for(var i=0;i<vs.length;i++){if(vs[i].lang&&vs[i].lang.toLowerCase().replace('_','-').indexOf(lang.toLowerCase())===0){chosen=vs[i];break;}}
    if(!chosen)for(var j=0;j<vs.length;j++){if(vs[j].lang&&vs[j].lang.toLowerCase().indexOf(lang.slice(0,2))===0){chosen=vs[j];break;}}
    /* Urdu ke liye sirf ur voice; Hindi (hi-IN) kabhi Urdu keh kar nahi. */
    if(lang==='ur-PK'&&!chosen)return false;
    window.speechSynthesis.cancel();
    var u=new SpeechSynthesisUtterance(text);u.lang=lang;u.rate=0.98;
    if(chosen)u.voice=chosen;
    u.onend=function(){if(SPEAKING_KEY){SPEAKING_KEY=null;if(CURRENT_ONSTOP){var cb=CURRENT_ONSTOP;CURRENT_ONSTOP=null;cb(false);}}};
    window.speechSynthesis.speak(u);
    return true;
  }
 }catch(e){}
 return false;
}
function stopSpeak(){stopAllAudio();}

/* Live Voice: Gemini Live API. Official docs (2026-12-18 check):
   current model gemini-live-1 hai; gemini-4-live sirf existing
   integrations ke liye BidiGenerateContent par available hai, is liye
   woh fallback hai. Server messages browser/WebView mein Blob ki
   surat mein aa sakte hain — string-only parse setupComplete ko
   phenk deta tha aur screen 'connect kar rahi hun' par atak jati thi.
   Mic audio live stream, jawab live awaz mein, beech mein bolne par
   jawab ruk jata hai (barge-in). Kaam wali command sun kar app khud
   woh kaam sath sath kar deti hai, live connection band nahi hota.
   Site Vault password kabhi Gemini ko nahi bheja jata, kabhi bola nahi jata. */
var LIVE_MODEL='gemini-live-1',LIVE_FALLBACK_MODEL='gemini-4-live';
var LIVE={active:false,ws:null,stream:null,ctxIn:null,ctxOut:null,proc:null,src:null,
 sources:[],nextTime:0,setupDone:false,triedFallback:false,voice:'',lastCmd:'',lastCmdAt:0,
 inLine:null,outLine:null,inText:'',outText:'',starting:false,nativeMic:false,lastFail:'',lastFailAt:0,micResolve:null,micReject:null,connectTimer:null,model:'',lastClose:''};
function liveStatus(msg,color){
 var el=$('ainvLiveStatus');if(el){el.textContent=msg;el.style.color=color||'#5eead4';}
 var orb=$('ainvLiveOrb');
 if(orb){var speaking=/bol rahi|Speaking/.test(msg);
  orb.style.background=speaking?'#facc15':'#2dd4bf';
  orb.style.boxShadow=speaking?'0 0 0 12px rgba(250,204,21,.25)':'0 0 0 12px rgba(45,212,191,.25)';}
}
function updateLiveBtn(){
 var b=$('ainvLiveBtn');if(!b)return;
 var online=!!geminiKey()&&(typeof navigator==='undefined'||navigator.onLine!==false);
 var state=LIVE.active?'active':(online?'online':'offline');
 b.setAttribute('data-state',state);
 b.classList.toggle('ainvLiveOnline',state==='online');
 b.classList.toggle('ainvLiveActive',state==='active');
 b.classList.toggle('ainvLiveOffline',state==='offline');
 b.setAttribute('aria-label',state==='active'?'Stop Live Voice':'Live Voice');
 b.setAttribute('title',state==='active'?'Live is running - tap to stop':(state==='online'?'Live Voice (online)':'Live Voice (offline - add a Gemini key in Settings)'));
}
function liveLine(who,text){
 var box=$('ainvLiveTranscript');if(!box)return null;
 var d=document.createElement('div');
 d.style.cssText='margin:6px 0;line-height:1.5;font-size:14px';
 d.innerHTML='<b style="color:'+(who==='You'?'#facc15':'#5eead4')+'">'+who+':</b> <span></span>';
 d.querySelector('span').textContent=text;
 box.appendChild(d);box.scrollTop=box.scrollHeight;
 return d.querySelector('span');
}
function liveFail(msg){
 stopLive(true);
 /* Ek hi error bar bar nahi: rapid taps par wohi message dobara nahi
    ayega, aur error saaf bubble mein ayega, plain text mein nahi. */
 var now=Date.now();
 if(msg===LIVE.lastFail&&now-LIVE.lastFailAt<15000)return;
 LIVE.lastFail=msg;LIVE.lastFailAt=now;
 var log=$('ainvLog');
 if(log){var d=document.createElement('div');
  d.className='ainvLiveError';
  d.style.cssText='background:rgba(127,29,29,.28);border:1px solid rgba(248,113,113,.45);border-radius:14px;padding:11px 13px;margin:8px 48px 8px 0;line-height:1.55';
  d.innerHTML='<b style="color:#fca5a5">AinV Ai</b><br><span></span>';
  d.querySelector('span').textContent=msg;
  log.appendChild(d);log.scrollTop=log.scrollHeight;}
}
/* Asal wajah batao, har error ko permission mat kaho. Mussawar ke phone
   par mic ALLOWED tha phir bhi purana code permission ka message deta
   tha kyunke catch har error ko ek hi naam deta tha. */
function liveMicErrorMsg(err){
 var name=(err&&(err.name||err.code))||'';
 var detail=(err&&err.message)?(' ('+err.message+')'):'';
 if(name==='NotAllowedError'||name==='SecurityError'||name==='PERMISSION_DENIED')
  return 'Microphone permission is off. Allow Microphone for AinV Solution in phone Settings and try again.';
 if(name==='NotFoundError'||name==='DevicesNotFoundError'||name==='NO_MIC')
  return 'No microphone was found on this device. Check your headset/mic and try again.';
 if(name==='NotReadableError'||name==='TrackStartError'||name==='MIC_BUSY')
  return 'The mic is busy with another app right now. End the other call/recording and try again.'+detail;
 if(name==='OverconstrainedError'||name==='ConstraintNotSatisfiedError')
  return 'The mic settings are not supported on this device. Please try again.'+detail;
 if(name==='INSECURE_CONTEXT')
  return 'Live Voice needs a secure page. Update the app and try again.';
 if(name==='MIC_TIMEOUT')
  return 'The mic took too long to start. Tap the Live button again.';
 return 'The Live Voice mic could not start'+detail+'. Try again; if the problem continues, send this message to Sana.';
}
function liveSendPcmB64(b64){
 if(!LIVE.active||!LIVE.setupDone||!LIVE.ws||LIVE.ws.readyState!==1)return;
 try{LIVE.ws.send(JSON.stringify({realtimeInput:{audio:{data:b64,mimeType:'audio/pcm;rate=16000'}}}));}catch(err){}
}
/* Android par native mic bridge: WebView getUserMedia kuch phones par
   permission allowed hone ke bawajood fail ho jata hai, is liye phone
   par AudioRecord (16kHz PCM) se asal mic audio aata hai. Laptop par
   browser getUserMedia hi chalta hai. */
window.AinVLiveMic={
 onStarted:function(){if(LIVE.micResolve){var r=LIVE.micResolve;LIVE.micResolve=null;LIVE.micReject=null;r();}},
 onChunk:function(b64){liveSendPcmB64(b64);},
 onError:function(code,detail){
  var err={name:code||'MIC_ERROR',message:detail||''};
  if(LIVE.micReject){var r=LIVE.micReject;LIVE.micResolve=null;LIVE.micReject=null;r(err);}
  else if(LIVE.active)liveFail(liveMicErrorMsg(err));
 }
};
function liveNativeMicAvailable(){
 return !!(window.Android&&typeof Android.startLiveMic==='function');
}
function liveFlushPlayback(){
 LIVE.sources.forEach(function(src){try{src.stop();}catch(e){}});
 LIVE.sources=[];LIVE.nextTime=0;
}
function livePlayChunk(b64){
 try{
  if(!LIVE.ctxOut)LIVE.ctxOut=new (window.AudioContext||window.webkitAudioContext)({sampleRate:24000});
  var bin=atob(b64),n=Math.floor(bin.length/2),buf=LIVE.ctxOut.createBuffer(1,n,24000),ch=buf.getChannelData(0);
  for(var i=0;i<n;i++){var v=bin.charCodeAt(i*2)|(bin.charCodeAt(i*2+1)<<8);if(v>=32768)v-=65536;ch[i]=v/32768;}
  var src=LIVE.ctxOut.createBufferSource();src.buffer=buf;src.connect(LIVE.ctxOut.destination);
  var t=Math.max(LIVE.ctxOut.currentTime,LIVE.nextTime||0);
  src.start(t);LIVE.nextTime=t+buf.duration;LIVE.sources.push(src);
  liveStatus('AinV Ai is speaking... (you can interrupt)','#facc15');
  src.onended=function(){LIVE.sources=LIVE.sources.filter(function(x){return x!==src;});
   if(LIVE.active&&!LIVE.sources.length)liveStatus('Listening, please speak...');};
 }catch(e){}
}
function liveMaybeCommand(text){
 var t=norm(text);
 if(!t||t===LIVE.lastCmd&&Date.now()-LIVE.lastCmdAt<4000)return;
 var isCmd=/\b(scan|kholo|open|saved|vault|dhundo|search|laptop|slow|check karo|bandwidth|calculator|reset|password)\b/.test(t);
 if(!isCmd)return;
 LIVE.lastCmd=t;LIVE.lastCmdAt=Date.now();
 liveLine('Task','Command received: "'+text+'" — the app is doing it alongside; the live connection will stay on.');
 try{handle(text,{live:true});}catch(e){}
}
function liveOnMessage(ev){
 var data=ev&&ev.data;
 if(typeof data!=='string'){
  if(data&&typeof data.text==='function'){data.text().then(function(t){liveOnMessage({data:t});}).catch(function(){});}
  return;}
 var msg;try{msg=JSON.parse(data);}catch(e){return;}
 if(msg.error){var em=(msg.error&&msg.error.message)||JSON.stringify(msg.error);
  liveFail('Live server error ('+LIVE.model+'): '+em);return;}
 if(msg.goAway){liveFail('The Live server asked to close the session (goAway). Tap the Live button again.');return;}
 if(msg.setupComplete){LIVE.setupDone=true;
  if(LIVE.connectTimer){clearTimeout(LIVE.connectTimer);LIVE.connectTimer=null;}
  liveStatus('Live connected ('+LIVE.model+') — listening, please speak...');
  liveLine('AinV Ai','Live is connected. Please speak; I am listening and will do the task alongside.');return;}
 var sc=msg.serverContent;if(!sc)return;
 if(sc.interrupted){liveFlushPlayback();liveStatus('Listening, please speak...');}
 if(sc.inputTranscription&&sc.inputTranscription.text){
  LIVE.inText+=sc.inputTranscription.text;
  if(!LIVE.inLine)LIVE.inLine=liveLine('You','');
  if(LIVE.inLine)LIVE.inLine.textContent=LIVE.inText;
  if(sc.inputTranscription.finished){var said=LIVE.inText.trim();LIVE.inText='';LIVE.inLine=null;if(said)liveMaybeCommand(said);}
 }
 if(sc.outputTranscription&&sc.outputTranscription.text){
  LIVE.outText+=sc.outputTranscription.text;
  if(!LIVE.outLine)LIVE.outLine=liveLine('AinV Ai','');
  if(LIVE.outLine)LIVE.outLine.textContent=LIVE.outText;
 }
 var parts=sc.modelTurn&&sc.modelTurn.parts||[];
 for(var i=0;i<parts.length;i++){
  var d=parts[i].inlineData||parts[i].inline_data;
  if(d&&d.data)livePlayChunk(d.data);
 }
 if(sc.turnComplete){LIVE.outText='';LIVE.outLine=null;
  if(LIVE.active&&!LIVE.sources.length)liveStatus('Listening, please speak...');}
}
function liveConnect(model){
 LIVE.model=model;LIVE.lastClose='';
 liveStatus('Connecting Live... ('+model+')','#facc15');
 var url='wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent?key='+encodeURIComponent(geminiKey());
 var ws;try{ws=new WebSocket(url);}catch(e){liveFail('The Live connection could not start ('+model+'): '+(e&&e.message||e));return;}
 LIVE.ws=ws;LIVE.setupDone=false;
 if(LIVE.connectTimer)clearTimeout(LIVE.connectTimer);
 LIVE.connectTimer=setTimeout(function(){
  if(!LIVE.active||LIVE.setupDone||LIVE.ws!==ws)return;
  try{ws.onclose=null;ws.close();}catch(e){}
  if(!LIVE.triedFallback){LIVE.triedFallback=true;
   liveStatus('The first model is not responding; connecting with the second model...','#facc15');
   liveConnect(LIVE_FALLBACK_MODEL);return;}
  liveFail('Live did not connect: no setupComplete reply from the server within 10 seconds ('+model+'). Check your internet and Gemini API key, including Live API access/quota on the key. Send this message to Sana if the problem continues.');
 },10000);
 ws.onopen=function(){
  liveStatus('Connected to the server; sending Live setup... ('+model+')','#facc15');
  ws.send(JSON.stringify({setup:{model:'models/'+model,
   generationConfig:{responseModalities:['AUDIO'],
    speechConfig:{voiceConfig:{prebuiltVoiceConfig:{voiceName:LIVE.voice}}}},
   systemInstruction:{parts:[{text:'Tum AinV Ai ho, Mussawar ki CCTV/network site assistant. '+(LANG==='en'?'Reply in English, short and clear.':LANG==='ur'?'Reply in Urdu script, short and clear.':'Hamesha smooth Urdu lehje mein Roman Urdu mein jawab do, chhota aur saaf.')+' Walaikum Assalam SIRF tab bolo jab user ne khud salam kiya ho; baghair salam ke kabhi mat bolo. Agar user app ka kaam bole (scan, page kholna, saved device ya site dhundna, laptop check, bandwidth hisaab) to sirf mukhtasar kaho ke kar rahi hun, app khud woh kaam kar degi. Password kabhi mat mango, kabhi mat bolo, kabhi repeat mat karo. Tum larki assistant ho: apne liye hamesha feminine grammar use karo (main kar dungi, main samajh gayi, main sakti hun), kabhi sakta ya karunga mat bolo.'}]},
   inputAudioTranscription:{},outputAudioTranscription:{}}}));
 };
 ws.onmessage=liveOnMessage;
 ws.onerror=function(){LIVE.lastClose='websocket error';};
 ws.onclose=function(ev){
  if(LIVE.ws!==ws||!LIVE.active)return;
  if(LIVE.connectTimer){clearTimeout(LIVE.connectTimer);LIVE.connectTimer=null;}
  var reason=(ev&&ev.reason)?String(ev.reason):'';
  var code=(ev&&ev.code)?ev.code:'';
  var detail='code '+code+(reason?': '+reason:'')+(LIVE.lastClose?' ('+LIVE.lastClose+')':'');
  if(!LIVE.setupDone&&!LIVE.triedFallback){LIVE.triedFallback=true;
   liveStatus('The first model closed ('+detail+'); connecting with the second model...','#facc15');
   liveConnect(LIVE_FALLBACK_MODEL);return;}
  if(LIVE.setupDone)liveFail('The Live connection closed ('+model+', '+detail+'). Tap the Live button again.');
  else liveFail('Live did not connect ('+model+', '+detail+'). This is the actual server reason: check the API key, Live API access/quota and internet. No fake live mode was started.');
 };
}
function liveStartMic(){
 if(liveNativeMicAvailable()){
  LIVE.nativeMic=true;
  return new Promise(function(resolve,reject){
   LIVE.micResolve=resolve;LIVE.micReject=reject;
   setTimeout(function(){
    if(LIVE.micReject){LIVE.micResolve=null;var r=LIVE.micReject;LIVE.micReject=null;
     try{Android.stopLiveMic();}catch(e){}
     r({name:'MIC_TIMEOUT',message:'native mic start timeout'});}
   },10000);
   try{Android.startLiveMic();}
   catch(e){LIVE.micResolve=null;LIVE.micReject=null;reject({name:'MIC_ERROR',message:String(e&&e.message||e)});}
  });
 }
 LIVE.nativeMic=false;
 if(typeof window!=='undefined'&&window.isSecureContext===false)
  return Promise.reject({name:'INSECURE_CONTEXT',message:'page is not secure'});
 return navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true}}).then(function(stream){
  LIVE.stream=stream;
  var AC=window.AudioContext||window.webkitAudioContext;
  LIVE.ctxIn=new AC();
  LIVE.src=LIVE.ctxIn.createMediaStreamSource(stream);
  LIVE.proc=LIVE.ctxIn.createScriptProcessor(4096,1,1);
  LIVE.src.connect(LIVE.proc);LIVE.proc.connect(LIVE.ctxIn.destination);
  LIVE.proc.onaudioprocess=function(e){
   if(!LIVE.active||!LIVE.setupDone||!LIVE.ws||LIVE.ws.readyState!==1)return;
   var input=e.inputBuffer.getChannelData(0),rate=LIVE.ctxIn.sampleRate;
   var ratio=rate/16000,outLen=Math.floor(input.length/ratio),pcm=new Int16Array(outLen);
   for(var i=0;i<outLen;i++){var v=input[Math.floor(i*ratio)];v=Math.max(-1,Math.min(1,v));pcm[i]=v<0?v*32768:v*32767;}
   var bytes=new Uint8Array(pcm.buffer),bin='';
   for(var j=0;j<bytes.length;j+=8192)bin+=String.fromCharCode.apply(null,bytes.subarray(j,j+8192));
   try{LIVE.ws.send(JSON.stringify({realtimeInput:{audio:{data:btoa(bin),mimeType:'audio/pcm;rate=16000'}}}));}catch(err){}
  };
 });
}
function startLive(){
 if(LIVE.active||LIVE.starting)return;
 LIVE.starting=true;
 var lb=$('ainvLiveBtn');if(lb)lb.disabled=true;
 stopAllAudio();
 var panel=$('ainvLivePanel');if(panel)panel.style.display='block';
 var box=$('ainvLiveTranscript');if(box)box.innerHTML='';
 LIVE.inLine=null;LIVE.outLine=null;LIVE.inText='';LIVE.outText='';LIVE.triedFallback=false;
 if(voiceName()==='phone-ur'){liveFail('For Live Voice, select a Gemini voice in Settings (for example Aoede). The Phone Urdu voice cannot run live, and no voice other than the selected one will be used.');return;}
 if(!geminiKey()){liveFail('For Live Voice, add your free Gemini API key in Settings. Live cannot connect without a key.');return;}
 if(typeof WebSocket==='undefined'||(!liveNativeMicAvailable()&&(typeof navigator==='undefined'||!navigator.mediaDevices||!navigator.mediaDevices.getUserMedia))){
  liveFail('Mic/stream for Live Voice is not available on this device. Use the voice note option.');return;}
 LIVE.voice=voiceName();LIVE.active=true;updateLiveBtn();
 liveStatus('Step 1/3: Checking the mic...','#facc15');
 liveStartMic().then(function(){
   LIVE.starting=false;var b=$('ainvLiveBtn');if(b)b.disabled=false;
   if(LIVE.active)liveConnect(LIVE_MODEL);})
 .catch(function(err){liveFail(liveMicErrorMsg(err));});
}
function stopLive(silent){
 var was=LIVE.active;LIVE.active=false;LIVE.setupDone=false;LIVE.starting=false;
 if(LIVE.connectTimer){clearTimeout(LIVE.connectTimer);LIVE.connectTimer=null;}
 LIVE.micResolve=null;LIVE.micReject=null;
 var lb=$('ainvLiveBtn');if(lb)lb.disabled=false;
 if(LIVE.nativeMic){try{Android.stopLiveMic();}catch(e){}LIVE.nativeMic=false;}
 liveFlushPlayback();
 try{if(LIVE.ws){LIVE.ws.onclose=null;LIVE.ws.close();}}catch(e){}LIVE.ws=null;
 try{if(LIVE.proc){LIVE.proc.onaudioprocess=null;LIVE.proc.disconnect();}}catch(e){}LIVE.proc=null;
 try{if(LIVE.src)LIVE.src.disconnect();}catch(e){}LIVE.src=null;
 try{if(LIVE.stream)LIVE.stream.getTracks().forEach(function(t){t.stop();});}catch(e){}LIVE.stream=null;
 try{if(LIVE.ctxIn)LIVE.ctxIn.close();}catch(e){}LIVE.ctxIn=null;
 try{if(LIVE.ctxOut)LIVE.ctxOut.close();}catch(e){}LIVE.ctxOut=null;
 var panel=$('ainvLivePanel');if(panel)panel.style.display='none';
 updateLiveBtn();
 if(was&&!silent)liveLine('AinV Ai','Live is stopped. Both the mic and the connection are off.');
}
function waveBars(seed){
 var out='',x=seed||7;
 for(var i=0;i<26;i++){x=(x*37+11)%97;var h=6+(x%20);
  out+='<span style="display:inline-block;width:3px;height:'+h+'px;margin-right:2px;border-radius:2px;background:currentColor;opacity:.75;vertical-align:middle"></span>';}
 return out;
}
var PLAY_SVG='<svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M8 5v14l11-7z"/></svg>';
var PAUSE_SVG='<svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><rect x="6" y="5" width="4" height="14"/><rect x="14" y="5" width="4" height="14"/></svg>';
function voiceBubble(opts){
 var log=$('ainvLog');if(!log)return null;
 var mine=!!opts.mine;
 var d=document.createElement('div');
 d.className='ainvVoiceNote';
 d.style.cssText=(mine?'background:rgba(212,175,55,.14);border:1px solid rgba(212,175,55,.35);margin:8px 0 8px 40px;':'background:rgba(14,116,144,.18);border:1px solid rgba(45,212,191,.35);margin:8px 48px 8px 0;')+'border-radius:14px;padding:11px 13px;line-height:1.5';
 var secs=opts.seconds||Math.max(2,Math.round(String(opts.text||'').split(/\s+/).length/2.4));
 d.innerHTML='<b style="color:'+(mine?'#facc15':'#5eead4')+'">'+(mine?translateText('You'):'AinV Ai')+'</b>'
  +'<div style="display:flex;align-items:center;gap:10px;margin-top:4px">'
  +'<button type="button" class="ainvVnPlay" aria-label="Play voice note" style="width:42px;height:42px;border-radius:50%;flex:none;display:flex;align-items:center;justify-content:center;cursor:pointer;color:#06231c;background:#5eead4;border:none">'+PLAY_SVG+'</button>'
  +'<span style="flex:1;min-width:0;color:'+(mine?'#facc15':'#5eead4')+';white-space:nowrap;overflow:hidden">'+waveBars(opts.seed)+'</span>'
  +'<span style="font-size:13px;opacity:.85">'+fmtDur(secs)+'</span></div>'
  +(opts.transcript?'<div style="font-size:13px;opacity:.8;margin-top:6px">'+esc(opts.transcript)+'</div>':'');
 log.appendChild(d);log.scrollTop=log.scrollHeight;
 var btn=d.querySelector('.ainvVnPlay'),playing=false,timer=null;
 var bubbleKey='vn-'+(++SPEAK_SEQ);
 function setPlay(on){playing=on;btn.innerHTML=on?PAUSE_SVG:PLAY_SVG;btn.setAttribute('aria-label',on?'Stop voice note':'Play voice note');if(!on&&timer){clearTimeout(timer);timer=null;}}
 btn.onclick=function(){
  if(playing){stopAllAudio();return;}
  if(opts.audioUrl){
    /* Apni recording bhi usi ek playback se: pehle sab band. */
    stopAllAudio();
    var gen=PLAY_GEN,a=new Audio(opts.audioUrl);
    CURRENT_AUDIO=a;SPEAKING_KEY=bubbleKey;CURRENT_ONSTOP=setPlay;setPlay(true);
    a.onended=function(){if(CURRENT_AUDIO===a&&gen===PLAY_GEN)stopAllAudio();};
    a.play().catch(function(){if(gen===PLAY_GEN)stopAllAudio();});
  }else{
    speakNow(opts.text||'',bubbleKey,setPlay);
    timer=setTimeout(function(){if(playing&&SPEAKING_KEY===bubbleKey)stopAllAudio();},Math.max(4000,secs*1000+8000));
  }
 };
 return {el:d,play:function(){if(!playing)btn.onclick();}};
}
function isInterim(html){return /soch rahi|thinking|working on it|checking|opening|check kar rahi|Kar rahi hun|intezaar karo|khol rahi hun/i.test(plainText(html));}
function showTyping(){
 var el=$('ainvTyping');if(!el)return;
 el.style.display='flex';
 var log=$('ainvLog');if(log)log.scrollTop=log.scrollHeight;
}
function hideTyping(){var el=$('ainvTyping');if(el)el.style.display='none';}
function isPasswordCard(html){return /Password:|••••|Copy Password/.test(plainText(html));}
function say(html){
 if(isInterim(html)){showTyping();return;}
 hideTyping();
 html=translateText(html);
 var log=$('ainvLog');if(!log)return;
 var sid='s'+(++SPEAK_SEQ);SPEAK_TEXTS[sid]=spokenText(html);
 /* Ek hi jawab: voice note par sirf voice wala, type par sirf likha hua.
    Password card exception hai: masked card likha rahega, voice sirf
    kahegi card dekho, password kabhi bola nahi jayega. */
 if(VOICE_REPLY&&voiceOn()&&!isPasswordCard(html)){
   var vb=voiceBubble({mine:false,text:SPEAK_TEXTS[sid],seed:13});
   if(vb)vb.play();
   return;
 }
 var d=document.createElement('div');
 d.style.cssText='background:rgba(14,116,144,.18);border:1px solid rgba(45,212,191,.35);border-radius:14px;padding:11px 13px;margin:8px 48px 8px 0;line-height:1.55';
 d.innerHTML='<b style="color:#5eead4">AinV Ai</b><br>'+html
  +'<div style="margin-top:8px"><button type="button" class="ainvSpeakBtn" data-ainv-speak="'+sid+'" aria-label="Listen" title="Listen" style="width:30px;height:30px;border-radius:50%;cursor:pointer;color:#ffffff;background:#047857;border:1px solid #065f46;display:inline-flex;align-items:center;justify-content:center;flex:none;padding:0"><svg width="18" height="18" viewBox="0 0 24 24" fill="#ffffff" style="display:block;flex:none" aria-hidden="true"><path d="M3 9v6h4l5 5V4L7 9H3z"/><path d="M15.5 8.5a5 5 0 0 1 0 7M18 6a8.5 8.5 0 0 1 0 12" fill="none" stroke="#ffffff" stroke-width="2.2" stroke-linecap="round"/></svg></button></div>';
 log.appendChild(d);
 var sb=d.querySelector('[data-ainv-speak]');
 if(sb)sb.onclick=function(){var k=sb.getAttribute('data-ainv-speak');speakNow(SPEAK_TEXTS[k],'speak-'+k,function(on){sb.style.background=on?'#b45309':'#047857';sb.setAttribute('aria-label',on?'Stop voice':'Listen');});};
 log.scrollTop=log.scrollHeight;
 if(VOICE_REPLY&&voiceOn()){
   var pv=voiceBubble({mine:false,text:SPEAK_TEXTS[sid],seed:13});
   if(pv)pv.play();
 }
}
function userSay(text){
 var log=$('ainvLog');if(!log)return;
 var d=document.createElement('div');
 d.style.cssText='background:rgba(212,175,55,.14);border:1px solid rgba(212,175,55,.35);border-radius:14px;padding:11px 13px;margin:8px 0 8px 40px;line-height:1.55';
 d.innerHTML='<b style="color:#facc15">'+translateText('You')+'</b><br>'+esc(text);
 log.appendChild(d);log.scrollTop=log.scrollHeight;
}
var CTX={lastMatches:[],lastEntry:null,lastQuery:'',history:[],pendingAction:null};
function plainText(html){var d=document.createElement('div');d.innerHTML=html;return d.textContent||'';}
/* Roman Urdu spelling aliases: user ki boli samjho, har spelling. */
function norm(t){
 t=' '+String(t||'').toLowerCase()+' ';
 t=t.replace(/\b(dhondo|dhoondo|dhoondho|dhondho)\b/g,'dhundo');
 t=t.replace(/\b(dikha do|dikha dein|dikha den)\b/g,'dikhao');
 t=t.replace(/\b(kar do|kar dein|kar den|kardo)\b/g,'karo');
 t=t.replace(/\b(khol do|khol dein|kholdo)\b/g,'kholo');
 t=t.replace(/\b(men|me|mai)\b/g,'mein');
 t=t.replace(/\b(bata do|bata dein|btao|btado)\b/g,'batao');
 t=t.replace(/\b(kia|kyaa)\b/g,'kya');
 t=t.replace(/\b(check kar k|check karke|check kar ke)\b/g,'check karke');
 t=t.replace(/\b(app k andar|app ke andar|andar check)\b/g,'');
 t=t.replace(/\b(mujhe|mujhy|zara|please|plz)\b/g,'');
 t=t.replace(/\b(chahye|chahiye|chaiye)\b/g,'chahiye');
 t=t.replace(/\b(sikho|seekho|yaad rakho|yad rakho)\b/g,'seekho');
 t=t.replace(/\s+/g,' ');
 return t.trim();
}
/* Seekhna: user ke sikhaye jawab, sirf is device par. */
function learnedList(){try{var d=JSON.parse(localStorage.getItem('ainv_learned')||'[]');return Array.isArray(d)?d:[];}catch(e){return[];}}
function learnedSave(list){try{localStorage.setItem('ainv_learned',JSON.stringify(list));}catch(e){}}
function learnedAnswer(t){
 var list=learnedList();
 for(var i=0;i<list.length;i++){
   var q=norm(list[i].q);
   if(q&&(t===q||t.indexOf(q)>=0||q.indexOf(t)>=0))return list[i].a;
 }
 return null;
}
function renderLearned(){
 var box=$('ainvLearned');if(!box)return;
 var list=learnedList();
 if(!list.length){box.innerHTML='<span style="opacity:.75">Nothing taught yet.</span>';return;}
 box.innerHTML=list.map(function(it,i){
   return '<div style="display:flex;gap:8px;align-items:center;margin:4px 0"><span style="flex:1"><b>'+esc(it.q)+'</b> = '+esc(it.a)+'</span><button type="button" class="ainvChip" data-ainv-del="'+i+'">Delete</button></div>';
 }).join('');
 Array.prototype.forEach.call(box.querySelectorAll('[data-ainv-del]'),function(b){
   b.onclick=function(){var l=learnedList();l.splice(Number(b.getAttribute('data-ainv-del')),1);learnedSave(l);renderLearned();};
 });
}
/* Gemini API: key sirf is device par, sirf Google ko jati hai. */
function geminiKey(){try{return localStorage.getItem('ainv_gemini_key')||'';}catch(e){return '';}}
function geminiModel(){try{return localStorage.getItem('ainv_gemini_model')||'gemini-3.5-flash-lite';}catch(e){return 'gemini-3.5-flash-lite';}}
function keyStatus(){
 var msg=geminiKey()?'Online AI: On ('+geminiModel()+')':'Online AI: Off';
 var el=$('ainvKeyStatus');if(el)el.textContent=msg;
 var st=$('ainvOnlineStatus');if(st){st.textContent=geminiKey()?'● Online':'○ Offline';st.style.color=geminiKey()?'#5eead4':'#facc15';}
 updateLiveBtn();
}
function offlineContext(){
 return savedDevices().then(function(list){
   return 'Offline data summary (passwords are never shared): '+savedBreakdownText(list)+', learned answers '+learnedList().length+'.';
 }).catch(function(){return '';});
}
function geminiCall(model,text,useSearch,ctx){
 var body={
  systemInstruction:{parts:[{text:'Tum AinV Ai ho, AinV Solution app ke andar CCTV, networking aur access control ke assistant. '+(LANG==='en'?'Reply in English.':LANG==='ur'?'Reply in Urdu script.':'Reply in Roman Urdu.')+' GREETING RULE SAKHT: Walaikum Assalam SIRF tab bolo jab user ne khud Assalamu alaikum ya Salam kaha ho. User ne salam nahi kiya to Walaikum Assalam bilkul mat bolo. Hal poochhe to jawab seedha Main theek hun Mussawar se do, baghair salam ke. Hi/Hello ka jawab Hi/Hello. Jawab chhota do: pehli line mein seedha jawab, phir zaroorat ho to 2-3 line detail. Lamba lecture mat do. Site par kaam karne wale technician ki madad karo. Password crack ya bypass kabhi mat batao; sirf official reset tareeqa batao. Tum larki assistant ho: apne liye hamesha feminine grammar use karo (main kar dungi, main samajh gayi, main sakti hun), kabhi sakta ya karunga mat bolo. Saved devices ke sawal par offline summary ke asal numbers use karo, ye mat kaho ke breakdown nahi hai. LAPTOP CONTROL SAKHT RULE: Tum AinV Ai ho aur laptop par tumhare paas asal Full Control hai: app kholna, type karna, click karna, Desktop par text file banana, delete/install/download confirm ke baad karna. Kabhi mat kaho ke system access nahi hai, main app nahi khol sakti, ya main sirf chat hun. Device action wali request app ka control engine khud chalata hai; agar koi kaam waqai mumkin nahi to saaf wajah batao aur qareebi mumkin kaam pesh karo. JHOOTA WAADA SAKHT MANA: Tum sirf text jawab de rahi ho, tum khud koi download, install, browser ya file action nahi chala rahi. Kabhi mat bolo "main download kar rahi hun", "install kar dungi", "browser khol kar shuru kar dun?" ya aisi confirmation mat mango jis par haan sun kar kuch na ho. Download/install/delete/send wali request aye to sirf ye bolo ke chat mein saaf likho jaise "install VLC", phir app ka system confirm karke asal action karega. '+ctx}]},
  contents:CTX.history.slice(-4).concat([{role:'user',parts:[{text:text}]}])
 };
 if(useSearch)body.tools=[{google_search:{}}];
 return fetch('https://generativelanguage.googleapis.com/v1beta/models/'+model+':generateContent',{
  method:'POST',
  headers:{'Content-Type':'application/json','x-goog-api-key':geminiKey()},
  body:JSON.stringify(body)
 }).then(function(r){
   return r.json().catch(function(){return {};}).then(function(j){return {status:r.status,json:j};});
 });
}
function geminiWait(ms){return new Promise(function(r){setTimeout(r,ms);});}
/* Quota guard: ek waqt mein ek hi Gemini request, aur do requeston ke
   beech kam az kam 2.5 second ka gap - per-minute limit burst se bachta hai.
   App-data sawal (saved/vault/scan) pehle hi offline jawab dete hain,
   Gemini sirf asal online sawal par call hoti hai. */
var GEMINI_QUEUE=Promise.resolve(),GEMINI_LAST=0,GEMINI_GAP_MS=2500;
function geminiQueued(fn){
 var run=GEMINI_QUEUE.then(function(){
   var wait=Math.max(0,GEMINI_GAP_MS-(Date.now()-GEMINI_LAST));
   return geminiWait(wait).then(function(){GEMINI_LAST=Date.now();return fn();});
 });
 GEMINI_QUEUE=run.then(function(){},function(){});
 return run;
}
/* Gemini kabhi "download kar rahi hun" jaisa jhoota waada kare to woh
   jawab user tak nahi jata; asal action wali hidayat jati hai. */
function falsePromise(out){
 var s=String(out||'').toLowerCase();
 return /(download|install)\s+(kar\s+rahi|kar\s+dungi|karke|kar\s+deti|shuru\s+kar)/.test(s)
  ||/browser\s+khol\s+kar[^.]{0,80}(download|install)/.test(s)
  ||/(main|mein)\s+abhi[^.]{0,60}(download|install)/.test(s);
}
function askGemini(text){
 if(!geminiKey()){
   return Promise.resolve('A Gemini API key is needed for online replies. Add your free key on the Settings page in the sidebar (create it at aistudio.google.com/apikey; no card needed). Until then, offline commands will keep working: "scan", "show the al ghurair password", "seekho: question = answer".');
 }
 if(typeof navigator!=='undefined'&&navigator.onLine===false){
   return Promise.resolve('There is no internet, so the online AI cannot reply. Try offline commands, or turn the internet on and ask again.');
 }
 var useSearch=/\b(search|latest|news|price|qeemat|firmware)\b/.test(norm(text));
 return offlineContext().then(function(ctx){
  /* Free models (checked 2026-12-19, teeno free tier): selected pehle,
     phir baqi. 429 ek model ki limit hoti hai, doosra model chal sakta hai.
     503 server busy hai, limit khatam nahi - retry + fallback. */
  var chain=[];[geminiModel(),'gemini-3.5-flash-lite','gemini-3.8-flash','gemini-3.6-flash'].forEach(function(m){if(chain.indexOf(m)<0)chain.push(m);});
  var saw429=false,saw503=false,lastStatus=0;
  function attempt(i,retried){
   if(i>=chain.length){
     if(saw429&&!saw503)return 'The free limit is full right now, Mussawar; all free models are busy or at their limit. Wait a minute and ask again; it is usually the per-minute limit. Offline work (scan, saved, vault) will still work.';
     if(saw503)return 'The Google server is busy right now (503); this is not the limit ending. I also tried another free model. Ask again after a short while; offline work will still work.';
     return 'No reply came from the online AI (error '+lastStatus+'). Check your internet and try again.';
   }
   var model=chain[i];GEMINI_LAST=Date.now();
   return geminiCall(model,text,useSearch,ctx).then(function(res){
    lastStatus=res.status;
    if(res.status===200){
      var c=res.json&&res.json.candidates&&res.json.candidates[0];
      var parts=c&&c.content&&c.content.parts||[];
      var out=cleanFinalText(parts.filter(function(x){return !x.thought;}).map(function(x){return x.text||'';}).join(''));
      if(out&&falsePromise(out))return 'Mussawar, ye kaam main sirf bol kar nahi karungi. Chat mein saaf likho jaise <b>"install VLC"</b> - phir main confirm karke asal install karungi, aur na ho to saaf bataungi.';
      if(out)return esc(out).replace(/\n/g,'<br>');
      return attempt(i+1,false);
    }
    if((res.status===400||res.status===404)&&useSearch){
      useSearch=false;return attempt(i,false);
    }
    if(res.status===404)return attempt(i+1,false);
    if(res.status===429){saw429=true;return attempt(i+1,false);}
    if(res.status===503||res.status===500||res.status===502){
      saw503=true;
      if(!retried)return geminiWait(1200).then(function(){return attempt(i,true);});
      return attempt(i+1,false);
    }
    if(res.status===400||res.status===401||res.status===403)return 'The Gemini API key looks wrong or disabled. Check and re-enter the key on the Settings page.';
    return attempt(i+1,false);
   }).catch(function(){
     lastStatus=0;
     if(!retried)return geminiWait(1000).then(function(){return attempt(i,true);});
     return attempt(i+1,false);
   });
  }
  return geminiQueued(function(){return attempt(0,false);});
 }).catch(function(){
   return 'Could not reach the internet. Check your connection; offline commands will still keep working.';
 });
}
/* Voice note samajhna: transcript pehle, na mile to Gemini audio (apni key). */
function geminiTranscribe(b64,mime){
 if(!b64||!geminiKey())return Promise.resolve('');
 return fetch('https://generativelanguage.googleapis.com/v1beta/models/'+geminiModel()+':generateContent',{
  method:'POST',headers:{'Content-Type':'application/json','x-goog-api-key':geminiKey()},
  body:JSON.stringify({contents:[{role:'user',parts:[{inlineData:{mimeType:mime||'audio/mp4',data:b64}},{text:'Is voice note ko bilkul waisa hi likho jaisa bola gaya hai. Roman Urdu ya English, jo boli gayi ho wahi. Sirf transcript do, koi extra baat nahi.'}]}]})
 }).then(function(r){return r.json();}).then(function(j){
  var c=j&&j.candidates&&j.candidates[0];var parts=c&&c.content&&c.content.parts||[];
  return cleanFinalText(parts.filter(function(x){return !x.thought;}).map(function(x){return x.text||'';}).join(''));
 }).catch(function(){return '';});
}
function handleVoiceNote(audioUrl,seconds,transcript,b64,mime){
 transcript=String(transcript||'').trim();
 function go(txt){
  voiceBubble({mine:true,audioUrl:audioUrl,seconds:seconds,transcript:txt,seed:7});
  if(txt){handle(txt,{voice:true});}
  else{
    VOICE_REPLY=true;
    say('Could not understand the voice. Send the voice note again or type it.');
  }
 }
 if(transcript){go(transcript);return;}
 if(b64&&geminiKey()&&navigator.onLine!==false){
   geminiTranscribe(b64,mime).then(go);
 }else go('');
}
function numAfter(t,re,dflt){var m=t.match(re);return m?parseFloat(m[1]):dflt;}
function calcAnswer(t){
 var cams=numAfter(t,/(\d+(?:\.\d+)?)\s*(?:camera|cam|ipc)/,0);
 var mp=numAfter(t,/(\d+(?:\.\d+)?)\s*mp/,0);
 var days=numAfter(t,/(\d+(?:\.\d+)?)\s*(?:din|day|days)/,0);
 var watts=numAfter(t,/(\d+(?:\.\d+)?)\s*(?:watt|w\b)/,0);
 if(/poe/.test(t)&&cams){
   var w=watts||8,total=cams*w;
   return 'PoE calculation: '+cams+' cameras x '+w+'W = <b>'+total.toFixed(0)+'W</b> total load. The switch PoE budget should be higher than this (for example '+(Math.ceil(total*1.25/10)*10)+'W or more), otherwise some cameras may turn off.';
 }
 if(!cams)return null;
 var per=mp>=8?12:mp>=4?5:mp>=2?3:4;
 if(/h\.?264/.test(t))per=Math.round(per*1.8*10)/10;
 var totalMbps=cams*per;
 var out='Estimated bitrate for '+cams+' cameras'+(mp?' ('+mp+'MP)':'')+': <b>'+per+' Mbps</b> per camera, total <b>'+totalMbps+' Mbps</b> NVR incoming. With 20% headroom, the uplink should have at least <b>'+Math.ceil(totalMbps*1.2)+' Mbps</b> free.';
 if(days||/disk|recording|storage|hdd|tb/.test(t)){
   var d=days||7,gb=totalMbps*d*86400/8/1000;
   out+='<br>For '+d+' days of recording you need about <b>'+gb.toFixed(0)+' GB ('+(gb/1000).toFixed(2)+' TB)</b> of disk. Allow a 10-20% margin: '+(gb*1.15/1000).toFixed(2)+' TB.';
 }
 out+='<br><span style="opacity:.8">This is an ESTIMATE; confirm the actual Mbps from the camera Video settings / NVR channel bitrate.</span>';
 return out;
}
var KB=[
 [/offline|band ho|nahi chal|no video|signal nahi/, 'Camera offline checks, in this order:<br>1) Check the port light on the PoE switch and the camera power.<br>2) Test the cable/connector; try another port.<br>3) Ping the IP; no reply means an IP conflict or a cable problem.<br>4) Recheck the IP, username, password and protocol (ONVIF/manufacturer) on the NVR channel.<br>5) Scan with AinV Solution to see whether the camera appears on the network.'],
 [/stutter|ruk ruk|slow|lag|freeze/, 'A stuttering camera is usually bandwidth/uplink load. Add up the Mbps of every camera; stuttering happens when the total is over 70% of uplink capacity. Changing the VLAN/IP series does not create bandwidth - the path must be widened: a separate uplink, the NVR on the core switch, 10G or LACP. Check the total on the AinV Solution Bandwidth / Load page.'],
 [/vlan|trunk|guest/, 'A VLAN means separate networks inside one switch. If the AP has both office and guest SSIDs, keep the port as <b>Trunk</b> so both VLANs travel separately on one cable. To stop guests reaching the cameras, always add an inter-VLAN block rule on the router/firewall; a VLAN alone is not security. Three VLANs do not need three uplinks; one trunk uplink carries them all.'],
 [/poe|power.*camera|camera.*power/, 'With PoE, check two things: per-port watts (a normal camera is 6-12W, PTZ more) and the switch total PoE budget. If the total load exceeds the budget, some ports turn off. For example, write "16 camera poe" and I will calculate it.'],
 [/ip conflict|duplicate ip|same ip/, 'Signs of an IP conflict: the camera comes and goes, and ping reply times change. Fix: scan to find the duplicate IP, give every camera a static IP or DHCP reservation, and keep a record of the range. AinV Solution Batch IP Plan can make a clean plan.'],
 [/recording nahi|record nahi|not recording|playback/, 'If the NVR is not recording, check: HDD status/health and format, whether the recording schedule is on, channel recording enabled, correct date/time, and the overwrite setting when the disk is full. Confirm live view first, then playback.'],
 [/reset|bhool gaya|bhool gaye|forgot|lost password|password yaad nahi/, 'Password reset is done only through the official process:<br><b>Hikvision:</b> Forgot Password in SADP/HiTools, export the XML/QR, send it to the supplier, and apply the key you receive.<br><b>Dahua:</b> ConfigTool/DMSS QR or the NVR local Forgot Password flow.<br><b>UNV:</b> EZTools QR/email code.<br>The AinV Solution Device Reset page prepares the request. I do not crack or bypass passwords.'],
 [/subnet|usable ip|kitne ip|24/, 'A /24 subnet has 256 addresses: .0 network, .255 broadcast, and the gateway is usually .1. About <b>253 IPs</b> are left for cameras. 300 cameras will not fit in one /24; you need another subnet or a /23.'],
 [/bitrate|mbps.*camera|camera.*mbps/, 'Ways to see a camera Mbps: the NVR channel bitrate/throughput screen, Max Bitrate in the camera web page Video settings (CBR stays fixed, VBR changes with the scene), or managed switch port statistics. Estimate: 2MP 2-4 Mbps, 4MP 4-6 Mbps, 4K 8-16 Mbps.']
];
function savedDevices(){
 try{var d=JSON.parse(localStorage.getItem('netvora_devices')||'[]');if(Array.isArray(d)&&d.length)return Promise.resolve(d);}catch(e){}
 try{var s=JSON.parse(localStorage.getItem('netvora_saved')||'[]');if(Array.isArray(s)&&s.length)return Promise.resolve(s);}catch(e){}
 if(!isAndroid&&window.fetch)return fetch('/api/all').then(function(r){return r.json();}).then(function(j){return j.devices||[];}).catch(function(){return [];});
 return Promise.resolve([]);
}
function deviceKind(d){
 var t=((d.type||'')+' '+(d.category||'')+' '+(d.model||'')+' '+(d.name||'')+' '+(d.hostname||'')).toLowerCase();
 if(/\bnvr\b|network video/.test(t))return 'NVR';
 if(/\b(dvr|xvr)\b/.test(t))return 'DVR';
 if(/camera|ipc|ipcam|cctv/.test(t))return 'Camera';
 if(/zkteco|\bzk\b|attendance|access/.test(t))return 'ZK';
 if(/router|switch|gateway/.test(t))return 'Router/Switch';
 if(/mobile|phone/.test(t))return 'Mobile';
 if(/laptop|desktop|\bpc\b/.test(t))return 'Laptop/PC';
 return 'Other';
}
function deviceBrand(d){
 var b=String(d.brand||d.vendor||'').trim();if(b)return b;
 var t=((d.model||'')+' '+(d.name||'')+' '+(d.hostname||'')+' '+(d.type||'')).toLowerCase();
 var pairs=[['hikvision','Hikvision'],['dahua','Dahua'],['imou','Dahua'],['uniview','UNV'],['unv','UNV'],['wisenet','Wisenet'],['hanwha','Wisenet'],['cp plus','CP Plus'],['cpplus','CP Plus'],['zkteco','ZKTeco'],['ezviz','EZVIZ']];
 for(var i=0;i<pairs.length;i++)if(t.indexOf(pairs[i][0])>=0)return pairs[i][1];
 return 'Unknown brand';
}
function savedBreakdown(list){
 var kinds={},brands={},online=0,offline=0;
 (list||[]).forEach(function(d){
   var k=deviceKind(d);kinds[k]=(kinds[k]||0)+1;
   var b=deviceBrand(d);brands[b]=(brands[b]||0)+1;
   var st=String(d.status||'').toLowerCase();
   if(/online|up|reachable/.test(st))online++;else if(/offline|down|unreachable/.test(st))offline++;
 });
 return {total:(list||[]).length,kinds:kinds,brands:brands,online:online,offline:offline};
}
function savedBreakdownText(list){
 var b=savedBreakdown(list);
 function part(o){return Object.keys(o).sort(function(x,y){return o[y]-o[x];}).map(function(k){return k+' '+o[k];}).join(', ');}
 return 'saved devices total '+b.total+(b.total?' ('+part(b.kinds)+'; brand: '+part(b.brands)+')':'');
}
function savedAnswer(t){
 return savedDevices().then(function(list){
  CTX.lastSaved=list;
  var b=savedBreakdown(list);
  if(!b.total)return 'There are no devices in Saved Devices yet, Mussawar. Scan and tap Save, then I will count and tell you.';
  function part(o){return Object.keys(o).sort(function(x,y){return o[y]-o[x];}).map(function(k){return k+' <b>'+o[k]+'</b>';}).join(', ');}
  var want=/\bnvr\b/.test(t)?'NVR':/\b(dvr|xvr)\b/.test(t)?'DVR':/camera|cam\b/.test(t)?'Camera':'';
  var brandWant='';Object.keys(b.brands).forEach(function(br){if(t.indexOf(br.toLowerCase())>=0)brandWant=br;});
  var head='Total saved devices: <b>'+b.total+'</b>, Mussawar.<br>Type: '+part(b.kinds)+'.<br>Brand: '+part(b.brands)+'.';
  if(b.online||b.offline)head+='<br>Online <b>'+b.online+'</b>, Offline <b>'+b.offline+'</b>.';
  var match=list.filter(function(d){return (!want||deviceKind(d)===want)&&(!brandWant||deviceBrand(d)===brandWant);});
  if((want||brandWant)&&match.length){
    head+='<br><br>'+(want||brandWant)+' matching <b>'+match.length+'</b>:<br>'+match.slice(0,16).map(function(d){
      return '&bull; <b>'+esc(d.name||d.hostname||d.ip||'Device')+'</b> '+esc(d.ip||'')+' '+esc(deviceBrand(d))+(d.model?' '+esc(d.model):'');
    }).join('<br>');
  }
  head+='<br>Filters are also set on the Saved Devices page: All / Camera / NVR / DVR / Brand / Online / Offline, with search.';
  return head;
 });
}
function searchSaved(q){
 return savedDevices().then(function(list){
  var hits=list.filter(function(d){return JSON.stringify(d).toLowerCase().indexOf(q)>=0;});
  if(!hits.length)return '"'+esc(q)+'" was not found in Saved Devices. Total saved: '+list.length+'.';
  return 'Found '+hits.length+' in Saved Devices:<br>'+hits.slice(0,8).map(function(d){
   return '&bull; <b>'+esc(d.name||d.ip||'Device')+'</b> '+esc(d.ip||'')+' '+esc(d.brand||d.type||'')+(d.mac?' MAC '+esc(d.mac):'');
  }).join('<br>');
 });
}
function vaultState(){
 try{return (window.NetvoraVaultUI&&window.NetvoraVaultUI._state)||null;}catch(e){return null;}
}
function prefillVaultSearch(q){
 var inputs=document.querySelectorAll('#nvVaultSearch');
 for(var i=0;i<inputs.length;i++){inputs[i].value=q;}
 if(window.NetvoraVaultUI&&typeof window.NetvoraVaultUI.renderEntries==='function'){
   try{window.NetvoraVaultUI.renderEntries(q);}catch(e){}
 }
}
var VAULT_STOP={site:1,vault:1,mein:1,men:1,main:1,check:1,karke:1,karo:1,kar:1,k:1,batao:1,btao:1,bata:1,password:1,pasword:1,passward:1,pwd:1,pass:1,username:1,user:1,uname:1,kya:1,kia:1,hai:1,hen:1,hain:1,ka:1,ki:1,ke:1,dhundo:1,dhondo:1,search:1,find:1,dikhao:1,kholo:1,open:1,app:1,andar:1,nvr:1,dvr:1,camera:1,cam:1,device:1,ip:1,address:1,aur:1,or:1,bhi:1,ye:1,wo:1,is:1,us:1,wala:1,wali:1,wale:1,please:1,mujhe:1,mere:1,mera:1,chahiye:1,do:1,de:1,dedo:1,show:1,tell:1,give:1,what:1,the:1,of:1,for:1,login:1,detail:1,details:1,info:1};
function extractVaultQuery(t){
 return t.split(/\s+/).filter(function(w){return w&&w.length>1&&!VAULT_STOP[w];}).join(' ').trim();
}
function cleanCred(v){
 var s=String(v==null?'':v).trim();
 if(!s||s==='-'||s==='—'||s==='–'||/^n\/?a$/i.test(s)||/^none$/i.test(s)||/^null$/i.test(s))return '';
 return s;
}
function entryUser(e){return cleanCred(e.username||e.user||e.login||e.uname||e.userName);}
function entryPass(e){
 var p=cleanCred(e.password||e.pass||e.pwd||e.passwd);
 if(p)return p;
 if(Array.isArray(e.passwords))return e.passwords.map(cleanCred).filter(Boolean).join(' / ');
 return '';
}
function entryHay(e){
 return [e.site,e.location,e.deviceType,e.deviceName,entryUser(e),e.ip,e.notes].filter(Boolean).join(' ').toLowerCase();
}
function vaultMatches(q,t){
 var st=vaultState();if(!st||!st.pin)return null;
 var tokens=q.split(/\s+/).filter(Boolean);
 var dev=/\bnvr\b/.test(t)?'nvr':/\bdvr\b/.test(t)?'dvr':/\b(camera|cam)\b/.test(t)?'camera':'';
 var scored=[];
 (st.entries||[]).forEach(function(e){
   var hay=entryHay(e),site=String(e.site||'').toLowerCase(),score=0,hit=0;
   if(q&&site===q)score+=100;
   else if(q&&site.indexOf(q)>=0)score+=50;
   tokens.forEach(function(tok){
     if(site.split(/[^a-z0-9]+/).indexOf(tok)>=0){score+=12;hit++;}
     else if(hay.indexOf(tok)>=0){score+=5;hit++;}
   });
   if(tokens.length&&hit===0)return;
   if(tokens.length>1&&hit<tokens.length&&score<50)return;
   if(dev&&hay.indexOf(dev)>=0)score+=4;
   scored.push({e:e,score:score});
 });
 scored.sort(function(x,y){return y.score-x.score;});
 if(scored.length>1){
   var top=scored[0].score;
   if(top>=50)scored=scored.filter(function(x){return x.score>=top-10;});
 }
 return scored.slice(0,8).map(function(x){return x.e;});
}
function entryAnswer(e){
 CTX.lastEntry=e;
 var user=entryUser(e),pass=entryPass(e);
 var html='<b>'+esc(e.site)+'</b>'+(e.deviceType?' ('+esc(e.deviceType)+')':'')+'<br>';
 if(e.deviceName)html+='Device: '+esc(e.deviceName)+'<br>';
 if(e.location)html+='Location: '+esc(e.location)+'<br>';
 if(e.ip)html+='IP: <b>'+esc(e.ip)+'</b><br>';
 if(user)html+='Username: <b>'+esc(user)+'</b><br>';
 if(pass){
   html+='Password: <b class="ainvPw">••••••••</b> '
     +'<button type="button" class="ainvChip" data-ainv-show="1">Show</button>'
     +'<button type="button" class="ainvChip" data-ainv-copy="1">Copy Password</button>';
 }
 if(!user&&!pass)html+='No username/password is saved in this entry, Mussawar. Open this entry in Site Vault, enter the username/password and save it, then I will tell you here.';
 else if(!pass)html+='No password is saved in this entry.';
 else if(!user)html+='<br>No username is saved in this entry.';
 return html;
}
function wireEntryButtons(){
 var log=$('ainvLog');if(!log)return;
 var shows=log.querySelectorAll('[data-ainv-show]:not([data-wired])');
 Array.prototype.forEach.call(shows,function(b){
   b.setAttribute('data-wired','1');
   b.onclick=function(){
     var span=b.parentNode.querySelector('.ainvPw');
     if(span&&CTX.lastEntry){var hidden=span.textContent.indexOf('•')>=0;span.textContent=hidden?entryPass(CTX.lastEntry):'••••••••';b.textContent=hidden?'Hide':'Show';}
   };
 });
 var copies=log.querySelectorAll('[data-ainv-copy]:not([data-wired])');
 Array.prototype.forEach.call(copies,function(b){
   b.setAttribute('data-wired','1');
   b.onclick=function(){
     if(!CTX.lastEntry)return;
     var v=entryPass(CTX.lastEntry);
     if(window.Android&&Android.copyText)Android.copyText(v);
     else if(navigator.clipboard&&navigator.clipboard.writeText)navigator.clipboard.writeText(v);
     b.textContent='Copied';
   };
 });
}
function vaultLookup(t){
 var q=extractVaultQuery(t);
 CTX.lastQuery=q;
 var st=vaultState();
 if(!st||!st.pin){
   openPage('vault');
   setTimeout(function(){prefillVaultSearch(q);},400);
   return 'The vault is locked; unlock it with your PIN and I will tell you. Opened Site Vault'+(q?' and set the search to "'+esc(q)+'"':'')+'. After the vault opens, ask the same question again and I will answer in chat.';
 }
 if(!q){
   return 'Which site should I check? Tell me the name, for example: "bcg sharjah camp password". There are '+(st.entries||[]).length+' entries in the vault.';
 }
 prefillVaultSearch(q);
 var matches=vaultMatches(q,t)||[];
 CTX.lastMatches=matches;
 if(!matches.length){
   var near=(st.entries||[]).filter(function(e){return String(e.site||'').toLowerCase().indexOf(q.split(' ')[0])>=0;}).slice(0,5);
   return '"'+esc(q)+'" was not found in the vault, Mussawar.'+(near.length?'<br>Nearby names are:<br>'+near.map(function(e){return '&bull; <b>'+esc(e.site)+'</b>'+(e.deviceType?' ('+esc(e.deviceType)+')':'');}).join('<br>')+'<br>Which of these sites is it? Tell me the name.':' Please give the site name a little more clearly.');
 }
 if(matches.length===1){
   return 'Found:<br>'+entryAnswer(matches[0]);
 }
 return 'Found '+matches.length+' entries for "'+esc(q)+'" in the vault. Which one?<br>'
   +matches.map(function(e,i){
     var u=entryUser(e);
     return (i+1)+') <b>'+esc(e.site)+'</b>'+(e.deviceType?' ('+esc(e.deviceType)+')':'')+(u?' — '+esc(u):'')+(e.ip?' — '+esc(e.ip):'');
   }).join('<br>')
   +'<br>Say "first one" or the number, and I will tell you that password.';
}
function searchVault(q){return vaultLookup('site vault mein '+q+' dhundo');}

/* Vault -> Site Portal command (v1.5.12.35): "Site vault men jo bhi sites
   hai unke site portal bana do site name k hisab se" is an ACTION, not a
   vault search. Roman Urdu + English forms; a password question that only
   mentions the portal (no bana/create/make) still goes to vault search. */
function isVaultPortalCommand(t){
 t=' '+String(t||'').toLowerCase()+' ';
 if(!/\bportal\b/.test(t))return false;
 if(/\b(bana|banao|banado|banaein|create|make|generate)\b/.test(t))return true;
 if(/\b(vault|sites?)\b/.test(t)&&/\b(add|shamil)\b/.test(t))return true;
 return false;
}
function vaultToPortal(){
 var st=vaultState();
 if(!st||!st.pin){
   openPage('vault');
   return 'Site Vault band hai, Mussawar. Pehle PIN se vault kholo, phir yehi bolo — main vault ki saari sites ke Site Portal bana dungi. Site Vault khol diya hai.';
 }
 var api=window.AinViewNvrCompare;
 if(!api||typeof api.createSitesFromVault!=='function'){
   return 'Site Portal wala hissa abhi load nahi hua, Mussawar. App band kar ke dobara kholo, phir yehi bolo.';
 }
 var res=api.createSitesFromVault(st.entries||[]);
 var h='Ho gaya, Mussawar. Site Vault se <b>'+res.created.length+' site(s)</b> Site Portal mein bana di hain';
 if(res.updated&&res.updated.length)h+=', <b>'+res.updated.length+' site(s)</b> ki missing details update kar di hain (purani camera details waisi ki waisi hain)';
 var upToDate=res.existing.length-((res.updated||[]).length);
 if(upToDate>0)h+=', aur <b>'+upToDate+' site(s)</b> pehle se Site Portal mein thi, duplicate nahi bana';
 h+='.';
 if(res.created.length){
   h+='<br>Nayi sites:<br>'+res.created.slice(0,10).map(function(n){return '&bull; <b>'+esc(n)+'</b>';}).join('<br>');
   if(res.created.length>10)h+='<br>... aur '+(res.created.length-10)+' aur. Poori list Site Portal mein hai.';
 }
 if(res.skipped)h+='<br>'+res.skipped+' entry bina site name ke thi, wo chhor di.';
 h+='<br>Har site par vault wali details (device, IP, username, location) add kar di hain aur <b>NVR Collect pending</b> ka nishan laga diya hai — site par ja kar NVR se Collect kar ke Save Site Data usi naam se karna, camera details usi entry mein merge ho jayengi.';
 if(res.passwordsSkipped)h+='<br>Passwords copy nahi kiye — wo Site Vault mein hi mehfooz hain. Portal mein password chahiye to Site Portal mein site khol kar Edit mein Portal PIN ke saath add karna, wahan PIN-encrypted save hota hai.';
 return h;
}


/* Chat mein site data dena (v1.5.12.35): "ye data vault mein add kar do:
   site X, IP ..., username ..., password ..." -> Site Vault mein add, aur
   vault save ke saath Site Portal khud sync (site bane ya update ho).
   Password jawab mein repeat nahi hota, Gemini history mein nahi jata. */
function parseSiteData(text){
 var raw=String(text||'');
 function grab(re){var m=raw.match(re);return m?m[1].trim().replace(/[,;]+$/,''):'';}
 var site=grab(/\bsite(?:\s*name)?\s*[:=\-]\s*([^\n,;]+)/i)
   ||grab(/\bsite\s+(?:ka\s+naam|name)\s+(?:hai\s+)?([^\n,;]+)/i)
   ||grab(/\bsite\s+([A-Za-z0-9][^\n,;]{0,60}?)(?:,|;|\s+ip\b|\s+username\b)/i);
 var ip=(raw.match(/\b\d{1,3}(?:\.\d{1,3}){3}\b/)||[])[0]||'';
 var user=grab(/\b(?:username|user\s*name|user|login)\s*[:=\-]?\s*([A-Za-z0-9._@\-]+)/i);
 var pass=grab(/\b(?:password|pasword|passward|pwd|pass)\s*[:=\-]\s*(\S+)/i)
   ||grab(/\b(?:password|pasword|pwd)\s+(?:hai\s+)?(\S+)/i);
 var device=grab(/\b(?:device|nvr|dvr|camera|cam)\s*(?:name|no\.?)?\s*[:=\-]\s*([^\n,;]+)/i);
 var location=grab(/\b(?:location|address|jagah)\s*[:=\-]\s*([^\n,;]+)/i);
 if(!site)return null;
 var type=/\bnvr\b/i.test(raw)?'NVR':/\bdvr\b/i.test(raw)?'DVR':/\b(camera|cam)\b/i.test(raw)?'Camera':'';
 return {site:site,location:location,deviceType:type,deviceName:device||type,
   ip:ip,username:user,password:pass};
}
function isSiteDataAdd(text,t){
 if(!parseSiteData(text))return false;
 var d=parseSiteData(text);
 if(!d.ip&&!d.username&&!d.password)return false;
 return /\b(add|save|shamil|rakh|likh)\b/.test(t)||/\b(vault|portal)\b/.test(t)
   ||/site\s*[:=\-]/.test(String(text).toLowerCase());
}
function addSiteDataFromChat(text){
 var d=parseSiteData(text);
 if(!d)return 'Site ka naam saaf nahi mila, Mussawar. Is tarah likho: "vault mein add kar do: site Dar Al Buteen 1, IP 192.168.1.10, username admin, password ..." — password yahan chat mein likha to vault mein encrypted save hoga, main jawab mein repeat nahi karungi.';
 var st=vaultState(),ui=window.NetvoraVaultUI;
 if(!st||!st.pin||!ui||typeof ui.addEntries!=='function'){
   openPage('vault');
   return 'Site Vault band hai, Mussawar. Pehle PIN se vault kholo, phir yehi data dobara bhejo — main vault mein add kar ke Site Portal bhi sync kar dungi. Data maine kahin plain save nahi kiya. Site Vault khol diya hai.';
 }
 return ui.addEntries([d]).then(function(r){
   var sync=r.sync||{};
   var h='Ho gaya, Mussawar. <b>'+esc(d.site)+'</b> ka data ';
   h+=r.added?'Site Vault mein add kar diya hai (encrypted).':'pehle se Site Vault mein tha, duplicate nahi banaya.';
   if((sync.created||[]).indexOf(d.site)>=0)h+='<br>Site Portal mein <b>'+esc(d.site)+'</b> ki site bhi bana di hai, NVR Collect pending ke nishan ke saath.';
   else if((sync.updated||[]).indexOf(d.site)>=0)h+='<br>Site Portal mein <b>'+esc(d.site)+'</b> pehle se thi, uski missing details update kar di hain — purani camera details waisi ki waisi hain.';
   else h+='<br>Site Portal sync ho gaya hai, alag se site nahi banani padegi.';
   h+='<br>Password vault mein encrypted hai; portal ke plain record mein copy nahi kiya.';
   return h;
 }).catch(function(){return 'Data add nahi ho saka, Mussawar. Vault khula hai ya nahi check kar ke dobara bhejo.';});
}

function helpText(){
 return 'I am <b>AinV Ai</b>. When online, I think and search with Gemini to answer; offline, I search the app data.<br>&bull; "scan"<br>&bull; "show saved devices" or "search 192.168.0.169"<br>&bull; "show the al ghurair password" (Roman Urdu spellings also work)<br>&bull; "vault ki sites ke site portal bana do" - Site Portal entries from Site Vault<br>&bull; "nvr compare" - NVR list vs network scan<br>&bull; "10 camera 4MP bandwidth" / "16 camera 7 days recording disk"<br>&bull; "seekho: gate camera ka IP = 192.168.1.64"<br>&bull; "laptop is slow, check it" (on the laptop)<br>&bull; "full control: open Notepad and type Salam" (control by looking at the laptop screen)<br>&bull; "install vlc" / "delete this file" - I will confirm first<br>&bull; Ask any CCTV/network question online';
}
/* Laptop control (desktop only): diagnose bina confirm, action confirm ke baad.
   Whitelist actions backend mein hain; Gemini output se kabhi command nahi chalti. */
function laptopPost(path,body){
 return fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body||{})})
  .then(function(r){return r.json();});
}
function laptopOnly(){return 'This is a laptop task, Mussawar; it cannot be done from the phone. Open AinV Solution on the laptop and tell AinV Ai the same thing, and I will check and tell you there.';}
function fmtDiagnose(d){
 var h='<b>Laptop diagnosis</b><br>';
 if(d.os)h+='System: '+esc(d.os)+'<br>';
 if(d.cpu_pct!=null)h+='CPU load: <b>'+esc(d.cpu_pct)+'%</b> ('+esc(d.cpu_cores)+' cores)<br>';
 else if(d.load)h+='CPU load average: <b>'+esc(d.load.join(', '))+'</b> ('+esc(d.cpu_cores)+' cores)<br>';
 if(d.ram_total_gb)h+='RAM: <b>'+esc(d.ram_total_gb-d.ram_free_gb)+' / '+esc(d.ram_total_gb)+' GB</b> used ('+esc(d.ram_used_pct)+'%)<br>';
 if(d.disk&&d.disk.total_gb)h+='Disk: <b>'+esc(d.disk.free_gb)+' GB free</b> / '+esc(d.disk.total_gb)+' GB ('+esc(d.disk.used_pct)+'% full)<br>';
 if(d.battery_pct)h+='Battery: <b>'+esc(d.battery_pct)+'%</b><br>';
 if(d.startup_count)h+='Startup programs: '+esc(d.startup_count)+'<br>';
 if(d.top&&d.top.length)h+='Top programs by load:<br>'+d.top.map(function(p){return '&bull; <b>'+esc(p.name)+'</b> — RAM '+esc(p.ram_mb)+' MB'+(p.cpu_pct?' , CPU '+esc(p.cpu_pct)+'%':'');}).join('<br>')+'<br>';
 if(d.notes&&d.notes.length)h+='<b>Result:</b> '+esc(d.notes.join(' '));
 return h;
}
function confirmAction(action,target,label,extra){
 CTX.pendingAction={action:action,target:target,extra:extra||null};
 return label+'<br><b>Shall I do it?</b> Say "yes" and I will do it; say "no" and I will stop.';
}
/* Known software: official download page + winget name. Download/install
   request par AinV Ai sirf bolti nahi: confirm ke baad asal action hota
   hai (winget install, na ho to official page browser mein). Jo software
   is list mein nahi, us par bhi winget try hota hai aur fail saaf bataya
   jata hai - kabhi jhoota "kar rahi hun" nahi. */
var OFFICIAL_APPS={
 'vlc':{name:'VLC media player',url:'https://www.videolan.org/vlc/download-windows.html'},
 'vlc media player':{name:'VLC media player',url:'https://www.videolan.org/vlc/download-windows.html'},
 'chrome':{name:'Google Chrome',url:'https://www.google.com/chrome/'},
 'google chrome':{name:'Google Chrome',url:'https://www.google.com/chrome/'},
 'firefox':{name:'Mozilla Firefox',url:'https://www.mozilla.org/firefox/download/'},
 '7zip':{name:'7-Zip',url:'https://www.7-zip.org/download.html'},
 '7 zip':{name:'7-Zip',url:'https://www.7-zip.org/download.html'},
 'notepad++':{name:'Notepad++',url:'https://notepad-plus-plus.org/downloads/'},
 'obs':{name:'OBS Studio',url:'https://obsproject.com/download'},
 'obs studio':{name:'OBS Studio',url:'https://obsproject.com/download'},
 'zoom':{name:'Zoom',url:'https://zoom.us/download'},
 'anydesk':{name:'AnyDesk',url:'https://anydesk.com/download'},
 'teamviewer':{name:'TeamViewer',url:'https://www.teamviewer.com/download/windows/'},
 'winrar':{name:'WinRAR',url:'https://www.rarlab.com/download.htm'},
 'vs code':{name:'Visual Studio Code',url:'https://code.visualstudio.com/download'},
 'visual studio code':{name:'Visual Studio Code',url:'https://code.visualstudio.com/download'},
 'python':{name:'Python',url:'https://www.python.org/downloads/windows/'},
 'git':{name:'Git',url:'https://git-scm.com/download/win'},
 'whatsapp':{name:'WhatsApp',url:'https://www.whatsapp.com/download'},
 'telegram':{name:'Telegram Desktop',url:'https://desktop.telegram.org/'}
};
function cleanAppName(s){
 return String(s||'').toLowerCase()
  .replace(/\b(download|install|setup|software|app|program|karke|kar ke|karna hai|karna|karo|kar do|kar dena|kar dein|kar den|kardo|kar|chahiye|laga do|lagao|laga|laptop|computer|pc|par|pe|mein|ka|ki|ke|ko|se|aur|phir|abhi|please|plz|zara|mujhe|mujhy|ek|the|a|an|official|latest|new|version|windows)\b/g,' ')
  .replace(/[^a-z0-9+ ]/g,' ').replace(/\s+/g,' ').trim();
}
/* Download/install intent har boli mein pakdo, taake ye Gemini chat mein
   ja kar sirf waada na ban jaye. Sawal (kaise/how) intent nahi hai. */
function parseInstallIntent(t){
 if(/uninstall/.test(t))return null;
 if(/(kaise|how to|tareeqa|tarika|kyun|why)\b/.test(t))return null;
 var wantsInstall=/\binstall\b/.test(t)||/\blaga (do|dena|dein)\b/.test(t);
 var wantsDownload=/\bdownload\b/.test(t)||/\bsetup\b/.test(t);
 if(!wantsInstall&&!wantsDownload)return null;
 if(!wantsInstall&&wantsDownload&&!/(karo|kar do|kar dena|kar dein|chahiye|setup)/.test(t))return null;
 var name=cleanAppName(t);
 if(!name||name.length<2)return {name:'',known:null,wantsInstall:wantsInstall};
 return {name:name,known:OFFICIAL_APPS[name]||null,wantsInstall:wantsInstall};
}
/* Control intent: device action wali request Gemini chat se PEHLE yahan
   pakdi jati hai. Aam app/file kaam deterministic steps se chalta hai
   (Gemini key ke baghair bhi); screen-click wala kaam Full Control panel
   mein auto-start hota hai. Sawal (kaise/kyun/batao) control nahi hai. */
function extractTypedText(s){
 var str=String(s||'').trim();
 var q=str.match(/["\u201c]([^"\u201d]+)["\u201d]/)||str.match(/'([^']+)'/);
 if(q)return q[1].trim();
 var m=str.match(/(?:likho|likh do|type karo|type kar do|type|write|content)\s*[:\-]\s*(.+)$/i)
   ||str.match(/(?:likho|likh do|type karo|type kar do|write)\s+(?:ye\s+)?(.+)$/i)
   ||str.match(/(?:usme|us mein|isme)\s+(.+?)\s+(?:likho|likh do|write)\b/i);
 var txt=m?m[1].trim():'';
 txt=txt.replace(/\s*[.。]?\s*(?:phir|fir|then|aur phir)\s+(?:mujhe\s+)?(?:batao|bata do|batana|tell me).*$/i,'');
 txt=txt.replace(/\s*[.。]?\s*(?:mujhe\s+)?(?:batao|bata do)\s+(?:ho gaya|done).*$/i,'');
 return txt.replace(/[\s.]+$/,'').trim();
}
function parseControlTask(t,text){
 var raw=String(text||'').trim();
 var s=raw.replace(/^(?:laptop\s+control|full\s*control(?:\s*mode)?|jarvis|control)\s*(?:use\s+karo|karo|kar\s+do|use\s+kar\s+ke)?\s*[:.\-]?\s*/i,'').trim();
 var st=norm(s);
 if(!s)return null;
 if(/vault|site portal|saved devices|scanner page|bandwidth|calculator|batch ip|nvr compare|password bata|password kya/.test(st))return null;
 if(/^(kaise|kyun|kya|kia|how|why|what)\b/.test(st)&&!/kholo|banao|likho|delete|install|download|band karo|click/.test(st))return null;
 if(/(kaise|how to|tareeqa|tarika)\b/.test(st)&&/(kholo|banao|likho|delete|install)/.test(st))return null;
 var m,content='';
 /* Desktop/file banana: "Desktop par ek text file banao test.txt",
    "test.txt file banao aur usme likho: Salam" */
 m=s.match(/([\w\-]+\.(?:txt|md|csv|log|json))\b/i);
 if(m&&/(banao|bana do|create|make|likho|write)/.test(st)){
   content=extractTypedText(s);
   var fname=m[1].trim().replace(/^(?:ek|a|the|text|file)\s+/i,'');
   var where=/documents/.test(st)?'Documents/':(/downloads/.test(st)?'Downloads/':'Desktop/');
   return {kind:'file',action:'write_file',target:where+fname,content:content.trim(),
     label:'Create '+fname+' on the '+where.replace('/','')};
 }
 if(/(folder|directory)\s+(banao|bana do|create|make)|(?:banao|create|make)\s+(?:ek\s+|a\s+)?(?:folder|directory)/.test(st)){
   m=s.match(/(?:folder|directory)\s+(?:banao|bana do|create|make)?\s*[:\-]?\s*([\w .\-]+)$/i)
     ||s.match(/(?:banao|create|make)\s+(?:ek\s+|a\s+)?(?:folder|directory)\s+([\w .\-]+)$/i);
   if(m)return {kind:'file',action:'mkdir',target:'Desktop/'+m[1].trim(),content:'',
     label:'Create folder '+m[1].trim()+' on the Desktop'};
 }
 /* App kholo + type: "Notepad kholo aur usme ye likho: AinV Ai test OK" */
 m=s.match(/^(.+?)\s+(?:kholo|open karo|open kar do|chalao|start karo)\b\s*(?:aur|and)?\s*(?:usme|us mein|isme|in it)?\s*(?:ye\s+)?(?:likho|type karo|type|write)\s*[:\-]?\s*(.+)$/i)
   ||s.match(/^(?:open|kholo)\s+(.+?)\s+(?:aur|and)\s+(?:usme\s+|ye\s+)?(?:likho|type|write)\s*[:\-]?\s*(.+)$/i);
 if(m){var typed=extractTypedText(s)||m[2].trim().replace(/[\s.]+$/,'');
   var steps=[{action:'open_app',app:m[1].trim(),target:m[1].trim()},{action:'wait'}];
   if(/notepad/i.test(m[1]))steps.push({action:'key',keys:'ctrl+n',target:'new empty Notepad tab'},{action:'wait'});
   steps.push({action:'type',text:typed,target:'typed text'});
   return {kind:'steps',label:'Open '+m[1].trim()+' and type: '+typed,steps:steps};}
 /* Sirf type: "likho: Salam" / "type karo Salam" */
 m=s.match(/^(?:likho|type karo|type kar do|type|write)\s*[:\-]\s*(.+)$/i)
   ||s.match(/^(?:likho|type karo|type kar do)\s+(.+)$/i);
 if(m)return {kind:'steps',label:'Type on the laptop',
   steps:[{action:'type',text:extractTypedText(s)||m[1].trim(),target:'typed text'}]};
 /* App kholo: "Notepad kholo", "Chrome open karo", "open Notepad" */
 m=s.match(/^(.+?)\s+(?:kholo|open karo|open kar do|chalao|start karo)$/i)
   ||s.match(/^(?:open|kholo|launch)\s+(.+)$/i);
 if(m&&!/nahi|error|page|vault|scanner|saved|home|site|settings/.test(norm(m[1])))
   return {kind:'steps',label:'Open '+m[1].trim(),
     steps:[{action:'open_app',app:m[1].trim(),target:m[1].trim()}]};
 /* Click/screen wala kaam: Full Control vision engine */
 if(/(click karo|click kar do|screen par|button dabao|dabao|scroll karo|right click|double click)/.test(st))
   return {kind:'panel',task:s};
 return null;
}
function runControlSteps(task){
 say(fcPanelHtml(task.label));
 setTimeout(function(){
   fcWire();
   if(isAndroid)return;
   FC.task=task.label;FC.steps=0;FC.running=true;
   fcState('Running...');
   fcLog('Starting: '+task.label);
   laptopPost('/api/laptop/fc/start',{task:task.label}).then(function(){
     var chain=Promise.resolve();
     task.steps.forEach(function(step){
       chain=chain.then(function(){
         if(!FC.running)return null;
         if(step.action==='wait'){
           fcLog('Waiting for the app to open...');
           return new Promise(function(res){setTimeout(res,1200);});
         }
         fcLog('Doing: '+step.action+' '+(step.target||step.app||''));
         return laptopPost('/api/laptop/fc/action',{action:step,confirm:false})
           .then(function(r){
             if(r.need_confirm){
               return fcConfirm(r.action||step).then(function(yes){
                 if(!yes){fcLog('You said no, so I did not do it.');fcStop('not confirmed');return null;}
                 return laptopPost('/api/laptop/fc/action',{action:step,confirm:true});
               });
             }
             return r;
           }).then(function(r){
             if(!r)return null;
             if(!r.ok&&step.action==='key'){fcLog('Problem: '+(r.message||'key failed')+' - continuing with the next step.');return null;}
             if(!r.ok)throw new Error(r.message||'The action failed.');
             FC.steps++;fcLog('Done: '+(r.log_entry||r.message||''));
           });
       });
     });
     return chain.then(function(){
       if(FC.running){fcLog('Done: '+task.label);fcStop('done');say('Done, Mussawar: '+esc(task.label)+'.');}
     });
   }).catch(function(e){
     fcLog('Problem: '+(e&&e.message||e));fcStop('error');
     say('The control task could not be done: '+esc(e&&e.message||e));
   });
 },50);
 return '';
}
function laptopRoute(t,text){
 var fcAns=fcRoute(t,text);
 if(fcAns!==null)return fcAns;
 var ctl=parseControlTask(t,text);
 if(ctl){
   if(isAndroid)return laptopOnly();
   if(ctl.kind==='panel'){
     say(fcPanelHtml(ctl.task));
     setTimeout(function(){fcWire();fcStart(ctl.task);},50);
     return '';
   }
   if(ctl.kind==='file'){
     say('Working on it...');
     laptopPost('/api/laptop/action',{action:ctl.action,target:ctl.target,content:ctl.content})
       .then(function(d){say(esc(d.message||'Done.'));})
       .catch(function(){say('The file could not be created. Check whether AinV Solution is running on the laptop.');});
     return '';
   }
   return runControlSteps(ctl);
 }
 var m;
 if(/\b(laptop|pc|computer|system)\b/.test(t)&&/(slow|hang|check|diagnos|error|masla|theek|tez)/.test(t)&&!/install|uninstall|delete/.test(t)){
   if(isAndroid)return laptopOnly();
   say('Checking the laptop...');
   laptopPost('/api/laptop/diagnose').then(function(d){say(fmtDiagnose(d));})
    .catch(function(){say('Laptop diagnosis could not be done. Reopen AinV Solution and try again.');});
   return '';
 }
 if(/(network|internet|wifi|wi-fi).*(check|slow|nahi|masla)|check.*(network|internet|wifi)/.test(t)){
   if(isAndroid)return laptopOnly();
   say('Checking the network...');
   laptopPost('/api/laptop/network').then(function(d){
     say('<b>Network check</b><br>'+(d.ip?'Laptop IP: <b>'+esc(d.ip)+'</b><br>':'')+(d.gateway?'Gateway: <b>'+esc(d.gateway)+'</b>'+(d.gateway_ms>=0?' ('+esc(d.gateway_ms)+' ms)':' (no reply)')+'<br>':'')+(d.ssid?'Wi-Fi: <b>'+esc(d.ssid)+'</b>'+(d.signal?' signal '+esc(d.signal):'')+'<br>':'')+(d.interface?'Interface: '+esc(d.interface)+'<br>':'')+'Internet ping: <b>'+(d.internet_ms>=0?esc(d.internet_ms)+' ms':'no reply')+'</b><br>'+esc(d.message||''));
   }).catch(function(){say('Network check could not be done.');});
   return '';
 }
 m=t.match(/^(.+?)\s+(?:app\s+)?(?:open nahi ho raha|open nahi hota|nahi khul raha|error aa raha hai|error check karo|check karo)$/);
 if(m&&!/laptop|pc|computer|camera|nvr|site|vault/.test(m[1])){
   if(isAndroid)return laptopOnly();
   var appName=m[1].replace(/\b(app|software|program)\b/g,'').trim();
   say('Checking '+esc(appName)+'...');
   laptopPost('/api/laptop/app-check',{name:appName}).then(function(d){say(esc(d.message||'Check done.'));})
    .catch(function(){say('App check could not be done.');});
   return '';
 }
 var inst=parseInstallIntent(t);
 if(inst){
   if(isAndroid)return laptopOnly();
   if(!inst.name)return 'Which software, Mussawar? Tell me the clear name, for example: "install VLC". I will confirm first, then really install it - I will not just say it.';
   if(inst.known&&!inst.wantsInstall)
     return confirmAction('open_url',inst.known.url,'I will open the official <b>'+esc(inst.known.name)+'</b> download page in the browser:<br>'+esc(inst.known.url));
   if(inst.known)
     return confirmAction('install_app',inst.known.name,'I will install <b>'+esc(inst.known.name)+'</b> on the laptop. If auto install does not work, I will open its official download page in the browser instead. If Windows asks for admin permission, you will need to tap Yes.',{url:inst.known.url});
   return confirmAction('install',inst.name,'I will try to install <b>'+esc(inst.name)+'</b> on the laptop (via winget). If it does not install, I will tell you clearly - I will not just say it is done. If Windows asks for admin permission, you will need to tap Yes.');
 }
 m=t.match(/^(.+?)\s+uninstall\s+karo$/)||text.match(/uninstall\s+(?:karo|kar do)\s*:?\s*(.+)$/i)||text.match(/^uninstall\s+(.+)$/i);
 if(/uninstall/.test(t)&&m){
   if(isAndroid)return laptopOnly();
   var un=m[1].replace(/\b(karo|kar do|please)\b/gi,'').trim();
   if(un)return confirmAction('uninstall',un,'I will uninstall <b>'+esc(un)+'</b> from the laptop.');
 }
 m=text.match(/(https?:\/\/\S+)/);
 if(m&&/download/.test(t)){
   if(isAndroid)return laptopOnly();
   return confirmAction('download',m[1],'I will download this file to the laptop Downloads folder:<br>'+esc(m[1]));
 }
 if(/download/.test(t)&&/(karo|kar do|download)/.test(t)&&!m){
   if(isAndroid)return laptopOnly();
   return 'Download karne ke liye software ka naam ya file ka link bhejo, Mussawar, jaise "install VLC". Naam mile to main confirm karke asal install/download karungi, sirf bolungi nahi.';
 }
 m=text.match(/delete\s+(?:karo|kar do)?\s*:?\s*(.+)$/i)
   ||text.match(/^(.+?)\s+(?:file\s+)?(?:delete|hata)\s*(?:karo|kar do|do)$/i)
   ||text.match(/(?:desktop|downloads|documents)\s+(?:par\s+|se\s+)?(?:se\s+)?([\w .\-]+\.\w+)\s+(?:delete|hata)/i);
 if(/(delete|hata do|hatao)/.test(t)&&m){
   if(isAndroid)return laptopOnly();
   var del=m[1].trim().replace(/^(?:file|desktop se|downloads se)\s+/i,'');
   return confirmAction('delete',del,'I will delete this and send it to the Recycle Bin:<br><b>'+esc(del)+'</b>');
 }
 m=t.match(/^(.+?)\s+(?:band karo|kill karo|close karo)$/);
 if(m&&!/camera|nvr|vault|chat/.test(m[1])){
   if(isAndroid)return laptopOnly();
   return confirmAction('kill',m[1].trim(),'I will close the <b>'+esc(m[1].trim())+'</b> program. Any unsaved work in it may be lost.');
 }
 m=text.match(/^(?:open|kholo)\s+(.+)$/i);
 if(m&&!/vault|scanner|saved|bandwidth|calculator|batch|reset|home|site/.test(t)){
   if(isAndroid)return laptopOnly();
   var op=m[1].trim();
   say('Opening '+esc(op)+'...');
   laptopPost('/api/laptop/action',{action:'open',target:op}).then(function(d){say(esc(d.message||'Done.'));})
    .catch(function(){say('Could not open it.');});
   return '';
 }
 return null;
}
/* Full Control mode (Phase 1, laptop/Windows): screen dekh kar ek action.
   Screenshot Gemini vision ko user ki apni key se jata hai; Site Vault
   password kabhi nahi bheje jate. Model sirf EK action JSON deta hai,
   backend whitelist se chalata hai. STOP hamesha samne, hassas kaam
   (delete/send/payment/install) par pehle user ki haan. */
var FC={running:false,task:'',steps:0,maxSteps:15,pending:null,seq:0};
function fcLog(msg){
 var el=$('fcLog');if(!el)return;
 var d=document.createElement('div');d.textContent=msg;el.appendChild(d);
 el.scrollTop=el.scrollHeight;
}
function fcPanelHtml(task){
 return '<b>Full Control Mode</b> (laptop)<br>'
 +'<span style="opacity:.85">I will look at the screen and control the mouse/keyboard. '
 +'If a password or anything private is on screen, close it first, because a screenshot will go to Gemini. '
 +'Before delete/send/payment/install I will stop and ask for your approval. If you move the mouse, control is yours and I will stop.</span><br>'
 +'<input id="fcTask" value="'+esc(task||'')+'" placeholder="Type the task, for example: open Notepad and type Salam" style="width:100%;box-sizing:border-box;margin:8px 0;padding:9px;border-radius:8px">'
 +'<button type="button" id="fcStart" style="background:#047857;color:#fff;border:0;border-radius:8px;padding:9px 16px;font-weight:700">Start</button> '
 +'<button type="button" id="fcStop" style="background:#b91c1c;color:#fff;border:0;border-radius:8px;padding:9px 16px;font-weight:700">STOP</button> '
 +'<span id="fcState" style="opacity:.85"></span>'
 +'<div id="fcLog" style="margin-top:8px;max-height:180px;overflow:auto;font-size:.92em;line-height:1.5"></div>'
 +'<div id="fcConfirm"></div>';
}
function fcWire(){
 var s=$('fcStart'),st=$('fcStop');if(!s||!st)return;
 s.onclick=function(){fcStart(($('fcTask')||{}).value||'');};
 st.onclick=function(){fcStop('STOP button');};
}
function fcState(t){var el=$('fcState');if(el)el.textContent=t;}
function fcStop(why){
 FC.running=false;FC.pending=null;
 var c=$('fcConfirm');if(c)c.innerHTML='';
 fcState('Stopped.');
 fcLog('STOP: '+(why||'user'));
 if(!isAndroid)laptopPost('/api/laptop/fc/stop',{reason:why||'user'}).catch(function(){});
}
function fcParseAction(text){
 var m=String(text||'').match(/\{[\s\S]*\}/);
 if(!m)return null;
 try{return JSON.parse(m[0]);}catch(e){return null;}
}
function fcGeminiAction(shot){
 var prompt='Tum AinV Ai Full Control ho. User ka kaam: "'+FC.task+'". '+(LANG==='en'?'Write done/ask messages in English. ':'')
  +'Screenshot dekho aur sirf EK agla action JSON mein do, koi extra text nahi. '
  +'Coordinates x,y 0 se 1000 ke darmiyan (0,0 upar-left, 1000,1000 neeche-right). '
  +'Allowed action: click, double_click, right_click, type, key, scroll, open_app, wait, done, ask. '
  +'Format: {"action":"click","x":500,"y":500,"target":"button ka naam","reason":"kyun"} '
  +'type ke liye {"action":"type","text":"...","target":"kahan likhna hai"} '
  +'key ke liye {"action":"key","keys":"ctrl+s"} scroll {"action":"scroll","x":500,"y":500,"amount":-5} '
  +'open_app {"action":"open_app","app":"notepad"} kaam ho jaye to {"action":"done","message":"..."} '
  +'samajh na aye ya password/private screen ho to {"action":"ask","message":"..."} '
  +'Delete/send/payment/install wala step ho to target mein saaf likho, system pehle user se haan lega. '
  +'Password kabhi type mat karo, kabhi mango mat.';
 return fetch('https://generativelanguage.googleapis.com/v1beta/models/'+geminiModel()+':generateContent',{
  method:'POST',headers:{'Content-Type':'application/json','x-goog-api-key':geminiKey()},
  body:JSON.stringify({contents:[{role:'user',parts:[
   {inlineData:{mimeType:shot.mime||'image/png',data:shot.image}},
   {text:prompt}]}]})
 }).then(function(r){return r.json().then(function(j){return {status:r.status,json:j};});})
 .then(function(res){
  if(res.status!==200)throw new Error('Gemini error '+res.status+' (check key/quota/internet)');
  var c=res.json&&res.json.candidates&&res.json.candidates[0];
  var parts=c&&c.content&&c.content.parts||[];
  var out=parts.filter(function(x){return !x.thought;}).map(function(x){return x.text||'';}).join('');
  var a=fcParseAction(out);
  if(!a)throw new Error('The model action was not understood; stopping.');
  return a;
 });
}
function fcConfirm(action){
 return new Promise(function(resolve){
  var box=$('fcConfirm');if(!box){resolve(false);return;}
  box.innerHTML='<div style="margin-top:8px"><b>Shall I do it?</b> '+esc(action.target||action.reason||action.action)
   +'<br><button type="button" id="fcYes" style="background:#047857;color:#fff;border:0;border-radius:8px;padding:8px 14px;font-weight:700">Yes, do it</button> '
   +'<button type="button" id="fcNo" style="background:#374151;color:#fff;border:0;border-radius:8px;padding:8px 14px;font-weight:700">No, stop</button></div>';
  $('fcYes').onclick=function(){box.innerHTML='';resolve(true);};
  $('fcNo').onclick=function(){box.innerHTML='';resolve(false);};
 });
}
function fcStep(){
 if(!FC.running)return Promise.resolve();
 if(FC.steps>=FC.maxSteps){fcLog('Step limit reached; stopping.');fcStop('step limit');return Promise.resolve();}
 fcState('Looking at the screen... step '+(FC.steps+1)+'/'+FC.maxSteps);
 return laptopPost('/api/laptop/fc/screenshot').then(function(shot){
  if(!FC.running)return null;
  if(!shot.ok)throw new Error(shot.message||'Screenshot not received.');
  return fcGeminiAction(shot);
 }).then(function(action){
  if(!action||!FC.running)return null;
  fcLog('Thinking: '+(action.action||'')+' '+(action.target||action.app||action.message||''));
  if(action.action==='done'){fcLog('Done: '+(action.message||''));fcStop('done');return null;}
  if(action.action==='ask'){fcLog('Stopping to ask: '+(action.message||'not understood'));fcStop('ask');return null;}
  return laptopPost('/api/laptop/fc/action',{action:action,confirm:false}).then(function(r){
   if(r.need_confirm){
    return fcConfirm(r.action||action).then(function(yes){
     if(!yes||!FC.running){fcLog('You said no, so I did not do it.');fcStop('not confirmed');return null;}
     return laptopPost('/api/laptop/fc/action',{action:action,confirm:true});
    });
   }
   return r;
  });
 }).then(function(r){
  if(!r||!FC.running)return null;
  if(r.stopped){fcLog(r.message||'Stopped.');FC.running=false;fcState('Stopped.');return null;}
  if(!r.ok)throw new Error(r.message||'The action failed.');
  FC.steps++;
  fcLog('Done: '+(r.log_entry||r.message||''));
  return new Promise(function(res){setTimeout(res,700);}).then(fcStep);
 }).catch(function(e){
  fcLog('Problem: '+(e&&e.message||e));
  fcStop('error');
 });
}
function fcStart(task){
 task=String(task||'').trim();
 if(isAndroid){say(laptopOnly());return;}
 if(!task){fcLog('Type the task first, then tap Start.');return;}
 if(!geminiKey()){fcLog('For Full Control, add your free Gemini API key in Settings. Without a key I cannot understand the screen, and I will not run fake control.');return;}
 if(typeof navigator!=='undefined'&&navigator.onLine===false){fcLog('There is no internet; Full Control runs with online Gemini. Turn the internet on and try again.');return;}
 FC.task=task;FC.steps=0;FC.running=true;
 fcState('Running...');
 fcLog('Starting: '+task);
 laptopPost('/api/laptop/fc/start',{task:task}).then(function(){return fcStep();})
  .catch(function(){fcLog('Could not reach the laptop backend. Reopen AinV Solution and try again.');FC.running=false;});
}
function fcRoute(t,text){
 var m=text.match(/full\s*control\s*(?:mode)?\s*:?\s*(.*)$/i)
  ||text.match(/screen\s+dekh\s+kar\s+(.+)$/i)
  ||text.match(/laptop\s+control\s+karo\s*:?\s*(.*)$/i);
 if(!m&&!/full control|jarvis/.test(t))return null;
 if(isAndroid)return 'In this phase Full Control is only on the laptop (Windows), Mussawar; I will not run fake control on the phone. Open AinV Solution on the laptop and tell AinV Ai: "full control: open Notepad and type Salam". Phone control will come in a later phase within Android limits.';
 var task=(m&&m[1]||'').trim();
 /* Deterministic kaam (Notepad/file) bina Gemini vision ke; baqi panel
    mein auto-start, user ko alag se Start nahi dabana padta. */
 var ctl=task?parseControlTask(norm(task),task):null;
 if(ctl&&ctl.kind==='steps')return runControlSteps(ctl);
 if(ctl&&ctl.kind==='file'){
   say('Working on it...');
   laptopPost('/api/laptop/action',{action:ctl.action,target:ctl.target,content:ctl.content})
     .then(function(d){say(esc(d.message||'Done.'));})
     .catch(function(){say('The file could not be created.');});
   return '';
 }
 say(fcPanelHtml(task));
 setTimeout(function(){fcWire();if(task)fcStart(task);},50);
 return '';
}
/* Password reset workflow: official manufacturer process only.
   AinV Solution request file tayyar karta hai, label photo attach hoti hai,
   email draft banta hai - send user apni email se khud karta hai.
   Asal SADP/EZTool challenge file device khud banata hai; AinV Solution
   usay fake nahi karta, file mein saaf likha hota hai. */
var RESET_SEQ=0;
function resetBrandOf(t){
 if(t.indexOf('hik')>=0||t.indexOf('ezviz')>=0)return 'Hikvision';
 if(t.indexOf('dahua')>=0||t.indexOf('imou')>=0)return 'Dahua';
 if(t.indexOf('unv')>=0||t.indexOf('uniview')>=0)return 'UNV';
 if(t.indexOf('wisenet')>=0||t.indexOf('hanwha')>=0||t.indexOf('samsung')>=0)return 'Wisenet / Hanwha';
 if(t.indexOf('cp plus')>=0||t.indexOf('cpplus')>=0)return 'CP Plus';
 return '';
}
function resetNote(brand,type){
 if(brand==='Hikvision')return 'Note: This is the AinV Solution reset request summary, NOT the SADP/HiTools challenge XML. The real challenge XML/QR is exported from the device in SADP/HiTools (Forgot Password > Export). Attach that exported file or QR screenshot with this request if you have it. Do not reboot the device or re-export after exporting; the reply key is commonly valid about 48 hours.';
 if(brand==='Dahua')return type==='NVR'||type==='DVR'?'Note: Dahua NVR/DVR reset is mainly the local GUI Forgot Password flow (security questions, QR scan with DMSS, reserved email). ConfigTool XML export is documented for IPC and is model/firmware dependent for NVR. This file is the AinV Solution request summary for Dahua support/distributor, not a ConfigTool challenge file.':'Note: For Dahua IPC, ConfigTool Password Reset can export the real XML challenge file; attach that exported XML with this request if you have it. This file is the AinV Solution request summary, not a ConfigTool challenge file. Do not close ConfigTool or reboot the camera after exporting until the result file is imported.';
 if(brand==='UNV')return 'Note: UNV reset is via device Forgot Password QR (EZView/UNV Link, code to linked email) or the official Uniview Product Password Reset form. This file has the form fields ready: serial, model, system date. Attach the QR screenshot from the Forgot Password page if you have it.';
 if(brand==='Wisenet / Hanwha')return 'Note: Wisenet/Hanwha lost-password recovery is usually the physical reset button per model manual, or Hanwha Vision support/supplier with proof of ownership. This file is the AinV Solution request summary for support.';
 if(brand==='CP Plus')return 'Note: CP Plus recovery is the on-screen Forgot Password flow (QR/security question/email) or physical reset button per model manual, otherwise CP Plus support/supplier with proof of purchase. This file is the AinV Solution request summary for support.';
 return 'Note: Official manufacturer/supplier reset process only. This file is the AinV Solution request summary.';
}
function resetFile(d){
 var nl=String.fromCharCode(10),date=d.date||new Date().toISOString();
 var xml='<?xml version="1.0" encoding="UTF-8"?>'+nl
  +'<AinVSolutionPasswordResetRequest>'+nl
  +'  <Brand>'+esc(d.brand)+'</Brand>'+nl
  +'  <DeviceType>'+esc(d.type)+'</DeviceType>'+nl
  +'  <Model>'+esc(d.model)+'</Model>'+nl
  +'  <SerialNumber>'+esc(d.serial)+'</SerialNumber>'+nl
  +'  <DeviceIP>'+esc(d.ip)+'</DeviceIP>'+nl
  +'  <MAC>'+esc(d.mac||'')+'</MAC>'+nl
  +'  <SiteCustomer>'+esc(d.site||'')+'</SiteCustomer>'+nl
  +'  <DeviceSystemDateTime>'+esc(d.deviceDate||'')+'</DeviceSystemDateTime>'+nl
  +'  <RequestDate>'+esc(date)+'</RequestDate>'+nl
  +'  <AuthorizedSite>yes - device owner/client authorized</AuthorizedSite>'+nl
  +'  <LabelPhotoAttached>'+(d.label?'yes':'no')+'</LabelPhotoAttached>'+nl
  +'  <Request>Please provide the official manufacturer reset key/code or official reset instructions for this device.</Request>'+nl
  +'  <Important>'+esc(resetNote(d.brand,d.type))+'</Important>'+nl
  +'</AinVSolutionPasswordResetRequest>'+nl;
 var name=(d.brand||'device').toLowerCase().replace(/[^a-z0-9]+/g,'-')+'-reset-request-'+(d.serial||'device').replace(/[^A-Za-z0-9-]+/g,'')+'.xml';
 return {name:name,content:xml};
}
function resetEmailDraft(d){
 var nl=String.fromCharCode(10);
 var subject='Password Reset Request - '+d.brand+' '+d.type+' '+d.model+' (S/N '+d.serial+')';
 var body='Dear '+d.brand+' Support Team,'+nl+nl
  +'I am the authorized technician for this site and request the official password reset key/code or reset instructions for the device below.'+nl+nl
  +'Brand: '+d.brand+nl+'Device type: '+d.type+nl+'Model: '+d.model+nl
  +'Serial number: '+d.serial+nl+'Device IP: '+d.ip+nl
  +(d.mac?'MAC: '+d.mac+nl:'')+(d.site?'Site/customer: '+d.site+nl:'')
  +(d.deviceDate?'Device system date/time: '+d.deviceDate+nl:'')
  +nl+'Attached: (1) reset request file from AinV Solution'+(d.label?', (2) photo of the device label':'')+'.'+nl
  +resetNote(d.brand,d.type)+nl+nl
  +'Please advise the official reset process. Thank you.'+nl;
 return {to:d.supportEmail||'',subject:subject,body:body};
}
function resetApplyGuide(brand,type){
 if(brand==='Hikvision')return 'Once you have the key, select the same device in SADP/HiTools, go to Forgot Password > Input Key (or Import encrypted XML), paste the key, set a new strong password and Confirm. The device must not have been rebooted after exporting. After the reset, export the GUID and set the reserved email and security questions.';
 if(brand==='Dahua')return (type==='NVR'||type==='DVR')?'Enter the code in the NVR local GUI Forgot Password, set a new strong password, and set the reserved email and security questions. Then check every channel: cameras with a different password may go offline; update their password in the NVR channel settings.':'Import result.xml in ConfigTool (or enter the web/DMSS code), set a new strong password and Finish. Set the reserved email so next time it can be done by QR.';
 if(brand==='UNV')return 'Enter the security code / temporary password on the device Forgot Password page, log in, set a new strong password, and bind the linked email.';
 if(brand==='Wisenet / Hanwha')return 'Follow the support instructions, or reset with the physical reset button as per the model manual, activate again and set a new admin password.';
 if(brand==='CP Plus')return 'Enter the support code in the on-screen Forgot Password, or use the reset button as per the manual, then activate, set a new strong password and add it to the recorder again.';
 return 'Apply the key/code following the manufacturer support official instructions and set a new strong password.';
}
function resetAttr(s){return esc(s).split('"').join('&quot;');}
function resetCardHtml(prefill){
 var id='rst'+(++RESET_SEQ);
 var brands=['Hikvision','Dahua','UNV','Wisenet / Hanwha','CP Plus','Other'];
 var types=['Camera (IPC)','NVR','DVR'];
 var inp='style="width:100%;box-sizing:border-box;margin:3px 0 8px;padding:9px;border-radius:8px"';
 var h='<div style="max-height:62vh;overflow-y:auto;padding-right:4px"><b>Password Reset — official process</b><br>'
  +'Confirm the details and I will prepare the request file and email draft. You will send it yourself from your own email.<br>'
  +'<label>Brand<select id="'+id+'Brand" '+inp+'>'+brands.map(function(b){return '<option'+(b===prefill.brand?' selected':'')+'>'+b+'</option>';}).join('')+'</select></label>'
  +'<label>Device type<select id="'+id+'Type" '+inp+'>'+types.map(function(b){return '<option'+(b===prefill.type?' selected':'')+'>'+b+'</option>';}).join('')+'</select></label>'
  +'<label>Model<input id="'+id+'Model" value="'+resetAttr(prefill.model||'')+'" placeholder="DS-2CD2143G2-I" '+inp+'></label>'
  +'<label>Serial number<input id="'+id+'Serial" value="'+resetAttr(prefill.serial||'')+'" placeholder="Serial written on the label" '+inp+'></label>'
  +'<label>Device IP<input id="'+id+'Ip" value="'+resetAttr(prefill.ip||'')+'" placeholder="192.168.1.64" '+inp+'></label>'
  +'<label>Site / customer<input id="'+id+'Site" value="'+resetAttr(prefill.site||'')+'" '+inp+'></label>'
  +'<label>Support / distributor email<input id="'+id+'Email" placeholder="Supplier or brand support email" '+inp+'></label>'
  +'<label>Camera/NVR label photo<input id="'+id+'Label" type="file" accept="image/*" capture="environment" '+inp+'></label>'
  +'<div id="'+id+'LabelPrev"></div>'
  +'<label style="display:block;margin:6px 0"><input id="'+id+'Auth" type="checkbox"> This device belongs to an authorized site (mine or my client).</label>'
  +'<button type="button" id="'+id+'File" class="ainvChip" style="color:#5eead4;background:rgba(14,116,144,.35)">1. Create request file</button> '
  +'<button type="button" id="'+id+'Draft" class="ainvChip" style="color:#5eead4;background:rgba(14,116,144,.35)">2. View email draft</button> '
  +'<button type="button" id="'+id+'Mail" class="ainvChip" style="color:#5eead4;background:rgba(14,116,144,.35)">3. Open email app</button>'
  +'<div id="'+id+'Out" style="margin-top:8px"></div>'
  +'<hr><b>When you get the key/code</b><br><label>Reset key/code (will not be saved)<input id="'+id+'Key" '+inp+'></label>'
  +'<button type="button" id="'+id+'Apply" class="ainvChip" style="color:#5eead4;background:rgba(14,116,144,.35)">How to apply the key</button>'
  +'<div id="'+id+'ApplyOut" style="margin-top:8px"></div>';
 setTimeout(function(){wireResetCard(id);},60);
 return h+'</div>';
}
function wireResetCard(id){
 function v(s){var e=$(id+s);return e?String(e.value||'').trim():'';}
 function data(){
  var lab=$(id+'Label');
  return {brand:v('Brand'),type:v('Type').indexOf('NVR')===0?'NVR':(v('Type').indexOf('DVR')===0?'DVR':'Camera (IPC)'),
   model:v('Model'),serial:v('Serial'),ip:v('Ip'),site:v('Site'),supportEmail:v('Email'),
   label:!!(lab&&lab.files&&lab.files[0])};
 }
 function check(){
  var d=data(),miss=[];
  if(!d.model)miss.push('Model');if(!d.serial)miss.push('Serial number');if(!d.ip)miss.push('Device IP');
  var auth=$(id+'Auth');
  if(!auth||!auth.checked)miss.push('Authorized site confirmation');
  if(miss.length){$(id+'Out').innerHTML='Please fill these first: <b>'+esc(miss.join(', '))+'</b>';return null;}
  return d;
 }
 var lab=$(id+'Label');
 if(lab)lab.onchange=function(){
  var f=lab.files&&lab.files[0],p=$(id+'LabelPrev');
  if(f&&p)p.innerHTML='<img alt="Label photo" style="max-width:100%;border-radius:10px" src="'+URL.createObjectURL(f)+'"><br>Label photo attached: '+esc(f.name);
 };
 var bf=$(id+'File');
 if(bf)bf.onclick=function(){
  var d=check();if(!d)return;
  var f=resetFile(d);
  var a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([f.content],{type:'application/xml'}));
  a.download=f.name;document.body.appendChild(a);a.click();a.remove();
  $(id+'Out').innerHTML='Request file created: <b>'+esc(f.name)+'</b> (downloaded).<br>'+esc(resetNote(d.brand,d.type));
 };
 var bd=$(id+'Draft');
 if(bd)bd.onclick=function(){
  var d=check();if(!d)return;
  var e=resetEmailDraft(d),f=resetFile(d);
  $(id+'Out').innerHTML='<b>Email draft</b><br>To: '+esc(e.to||'(enter the support/distributor email above)')
   +'<br>Subject: '+esc(e.subject)+'<br>Attach: '+esc(f.name)+(d.label?' + label photo':' (label photo not attached yet)')
   +'<pre style="white-space:pre-wrap;background:rgba(0,0,0,.25);padding:9px;border-radius:8px">'+esc(e.body)+'</pre>';
 };
 var bm=$(id+'Mail');
 if(bm)bm.onclick=function(){
  var d=check();if(!d)return;
  if(!d.supportEmail){$(id+'Out').innerHTML='Enter the support/distributor email above, then the email app will open.';return;}
  var e=resetEmailDraft(d);
  window.location.href='mailto:'+encodeURIComponent(e.to)+'?subject='+encodeURIComponent(e.subject)+'&body='+encodeURIComponent(e.body);
  $(id+'Out').innerHTML='The email app is opening. There, <b>attach the request file and label photo</b> and tap Send — the email app does not attach them itself.';
 };
 var ba=$(id+'Apply');
 if(ba)ba.onclick=function(){
  var d=data(),k=v('Key');
  if(!k){$(id+'ApplyOut').innerHTML='First paste the key/code from support here.';return;}
  $(id+'ApplyOut').innerHTML=esc(resetApplyGuide(d.brand,d.type))+'<br>The key was not saved here.';
  var ke=$(id+'Key');if(ke)ke.value='';
 };
}
function resetPrefill(t,ip){
 var p={brand:resetBrandOf(t),type:/nvr/.test(t)?'NVR':(/dvr/.test(t)?'DVR':'Camera (IPC)'),ip:ip||'',model:'',serial:'',site:''};
 var rb=$('resetBrand'),ri=$('resetIp'),rm=$('resetModel'),rs=$('resetSerial'),rt=$('resetSite');
 if(rb&&rb.value&&!p.brand)p.brand=rb.value;
 if(ri&&ri.value&&!p.ip)p.ip=ri.value;
 if(rm&&rm.value)p.model=rm.value;
 if(rs&&rs.value)p.serial=rs.value;
 if(rt&&rt.value)p.site=rt.value;
 return p;
}
/* Answer pipeline: 1 intent samjho 2 query saaf karo 3 offline data search+ranking+exact verify
   4 data mein jawab hai to wahi do (Gemini ko mat bhejo, password kabhi nahi)
   5 nahi mila to saaf bolo + qareebi naam 6 general sawal Gemini, seedha jawab pehle,
   feminine grammar, salam sirf jab user ne salam kiya ho. */
function classifyIntent(t){
 t=String(t||'').toLowerCase();
 if(/^(assalam|salam|asalam)/.test(t))return 'greeting-salam';
 if(/^(kia hal|kya hal|kaise ho|kaisi ho|how are you)/.test(t))return 'greeting';
 if(parseControlTask(t,t))return 'laptop-control';
 if(/full control|jarvis|laptop control/.test(t))return 'laptop-control';
 if(isVaultPortalCommand(t))return 'vault-to-portal';
 if(/password|username|vault/.test(t)&&extractVaultQuery(t))return 'site-password';
 if(/(total|kitne|kitni|count)/.test(t)&&/(saved|device|camera|nvr|dvr)/.test(t))return 'device-count';
 if(/camera kitne|kitne camera/.test(t))return 'device-count';
 if(/scan|saved|dhundo|search/.test(t))return 'device-search';
 return 'general';
}
function handle(raw,opts){CTX.lastUserText=String(raw||'');
 var text=String(raw||'').trim();if(!text)return;
 if(!(opts&&opts.voice))userSay(text);
 VOICE_REPLY=!!(opts&&opts.voice);
 var t=norm(text);
 var ip=(t.match(/\b\d{1,3}(?:\.\d{1,3}){3}\b/)||[])[0];
 function done(html){say(html);wireEntryButtons();
   if(html.indexOf('Password:')<0&&html.indexOf('vault')<0){
     CTX.history.push({role:'user',parts:[{text:text}]});
     CTX.history.push({role:'model',parts:[{text:plainText(html).slice(0,600)}]});
     CTX.history=CTX.history.slice(-8);
   }
 }
 if(CTX.pendingAction){
   if(/^(haan|ha|yes|kar do|karo|ok|theek hai)\b/.test(t)){
     var pa=CTX.pendingAction;CTX.pendingAction=null;
     say('Working on it, please wait...');
     if(pa.action==='install_app'){
       /* Asal action: pehle winget install; na ho to official download
          page browser mein kholo aur saaf batao ke auto install nahi hua. */
       laptopPost('/api/laptop/action',{action:'install',target:pa.target,confirm:true})
        .then(function(d){
          if(d&&d.ok){done(esc(d.message||'Installed.'));return null;}
          var why=(d&&d.message)||'Auto install did not work.';
          return laptopPost('/api/laptop/action',{action:'open_url',target:(pa.extra&&pa.extra.url)||'',confirm:true})
           .then(function(o){
             done('Auto install nahi hua, Mussawar: '+esc(why)+'<br>'+(o&&o.ok?esc(o.message):'Official page bhi nahi khula: '+esc((o&&o.message)||'unknown error')));
           });
        })
        .catch(function(){done('The install could not be done. Check whether AinV Solution is running on the laptop.');});
       return;
     }
     laptopPost('/api/laptop/action',{action:pa.action,target:pa.target,confirm:true})
       .then(function(d){done(esc(d.message||'Done.'));})
       .catch(function(){done('The task could not be done. Check whether AinV Solution is running on the laptop.');});
     return;
   }
   if(/^(nahi|na|no|ruk|mat karo|cancel)\b/.test(t)){CTX.pendingAction=null;done('Okay, not done.');return;}
 }
 var laptopAns=laptopRoute(t,text);
 if(laptopAns!==null){if(laptopAns)done(laptopAns);return;}
 if(/^(help|madad|kya kar sakti|commands?)\b/.test(t)||t==='?'){done(helpText());return;}
 if(/^(assalam|salam|asalam)/.test(t)&&t.length<40){done('Walaikum Assalam, Mussawar! I am fine. Tell me, what do you need?');return;}
 if(/^(kia hal|kya hal|kaise ho|kaisi ho|how are you|hal batao)/.test(t)){done('I am fine, Mussawar. Tell me, what is the work on site?');return;}
 if(/^(hi|hello|hey)\b/.test(t)&&t.length<20){done('Hi Mussawar! Tell me, what do you need?');return;}
 var teach=text.match(/^(?:seekho|sikho|yaad rakho|yad rakho)\s*:?\s*(.+?)\s*=\s*(.+)$/i);
 if(teach){
   var list=learnedList();
   var qk=norm(teach[1]);
   list=list.filter(function(it){return norm(it.q)!==qk;});
   list.push({q:teach[1].trim(),a:teach[2].trim()});
   learnedSave(list);renderLearned();
   done('Learned: <b>'+esc(teach[1].trim())+'</b> = '+esc(teach[2].trim())+'<br>When you ask this, I will give this answer. It is saved only on this device.');
   return;
 }
 if(/sikhaya|sikhaye|learned|yaad kya/.test(t)){
   var ll=learnedList();
   done(ll.length?('Learned answers:<br>'+ll.map(function(it){return '&bull; <b>'+esc(it.q)+'</b> = '+esc(it.a);}).join('<br>')):'Nothing taught yet. For example: seekho: gate camera ka IP = 192.168.1.64');
   return;
 }
 var learnedFirst=learnedAnswer(t);
 if(learnedFirst){done(esc(learnedFirst).replace(/\n/g,'<br>'));return;}
 var pick=t.match(/\b(pehla|pehli|dusra|dusri|teesra|teesri|chautha|1|2|3|4)\b.*\b(wala|wali|number)?\b/);
 if(CTX.lastMatches.length>1&&/^(pehla|pehli|dusra|dusri|teesra|teesri|chautha|1|2|3|4)\b/.test(t)){
   var idxMap={pehla:0,pehli:0,dusra:1,dusri:1,teesra:2,teesri:2,chautha:3,'1':0,'2':1,'3':2,'4':3};
   var pi=idxMap[t.split(/\s+/)[0]];
   if(pi!=null&&CTX.lastMatches[pi]){done(entryAnswer(CTX.lastMatches[pi]));return;}
 }
 if(CTX.lastEntry&&!/reset|bhool|forgot/.test(t)&&/^(aur\s+)?(username|user|ip|password|location|device)\b/.test(t)){
   var le=CTX.lastEntry;
   if(/username|user/.test(t)&&le.username){done('<b>'+esc(le.site)+'</b> username: <b>'+esc(le.username)+'</b>');return;}
   if(/\bip\b/.test(t)&&le.ip){done('<b>'+esc(le.site)+'</b> IP: <b>'+esc(le.ip)+'</b>');return;}
   if(/password/.test(t)){done(entryAnswer(le));return;}
 }
 if(/dusra password|doosra password|aur password|baqi entries/.test(t)&&CTX.lastMatches.length>1){
   var others=CTX.lastMatches.filter(function(e){return e!==CTX.lastEntry;});
   if(others.length===1){done(entryAnswer(others[0]));return;}
   if(others.length>1){CTX.lastMatches=others;done('Remaining entries:<br>'+others.map(function(e,i){return (i+1)+') <b>'+esc(e.site)+'</b>'+(e.username?' — '+esc(e.username):'');}).join('<br>')+'<br>Say the number.');return;}
 }
 var isReset=/reset|bhool gaya|bhool gaye|forgot|lost|yaad nahi/.test(t);
 if(isReset&&/password|camera|nvr|dvr|device/.test(t)&&!/page|kholo|open/.test(t)){
   VOICE_REPLY=false;
   done(resetCardHtml(resetPrefill(t,ip)));
   return;
 }
 if(isVaultPortalCommand(t)){done(vaultToPortal());return;}
 if(isSiteDataAdd(text,t)){
   var addAns=addSiteDataFromChat(text);
   if(addAns&&typeof addAns.then==='function')addAns.then(done);else done(addAns);
   return;
 }
 var vaultIntent=!isReset&&(/vault/.test(t)||((/password|username/.test(t))&&(extractVaultQuery(t).length>1||/batao|kya hai|check/.test(t)))||(/site/.test(t)&&/password|username|ip/.test(t)));
 if(vaultIntent){done(vaultLookup(t));return;}
 if(/password/.test(t)&&!isReset&&/kya hai|batao/.test(t)&&!extractVaultQuery(t)){
   done(CTX.lastEntry?entryAnswer(CTX.lastEntry):'Password for which site? Tell me the site name, for example: "show the al ghurair password". I will search the vault and answer in chat.');
   return;
 }
 if(/nvr\s*collect|collect\s*data|ppm\s*report|crm\s*report/.test(t)){
   openPage('nvrcompare');
   var nvcRep=(window.AinViewNvrCompare&&AinViewNvrCompare.reportSummary)?AinViewNvrCompare.reportSummary():'';
   done(nvcRep?esc(nvcRep):'Opened NVR Compare. Enter the NVR IP, username and password in the Collect Data from NVR form — do not write the password in chat, only in the form. After collecting, the PPM/CRM report can be exported from there.');
   return;
 }
 if(/nvr\s*compare|compare\s*karo|compare\s*kar|nvr.*compare|compare.*nvr/.test(t)){
   var nvcSummary='';
   if(window.AinViewNvrCompare&&AinViewNvrCompare.open){nvcSummary=AinViewNvrCompare.open();}
   else openPage('nvrcompare');
   done(nvcSummary?esc(nvcSummary):'Opened NVR Compare. Import the NVR list and compare it with the latest scan.');
   return;
 }
 if(/scan/.test(t)&&!/saved|vault/.test(t)){
   openPage('scanner');
   setTimeout(function(){
     var btn=$('nvScanBtn');
     if(btn){btn.click();say('Opened the scanner and started the scan. Results will appear on this page.');}
     else say('Opened the scanner. Check the range and tap Scan.');
   },450);
   return;
 }
 if(ip&&/(search|dhundo|find|saved|dikhao)/.test(t)){searchSaved(ip).then(done);return;}
 if(/whatsapp/.test(t)&&/(type|bhejo|send|likho|msg|message)/.test(t)){
   done('I cannot type/send a WhatsApp message myself, Mussawar; Android does not allow it. Tell me what you want to say and I will write a ready message for you to copy and send.');
   return;
 }
 if(/filter/.test(t)&&/(saved|device|search|app)/.test(t)){
   openPage('saved');
   savedAnswer(t).then(function(r){done('Filters are set, Mussawar, and Saved Devices is open.<br>'+r);});
   return;
 }
 var savedCountIntent=(/(saved|device)/.test(t)&&/(total|kitne|kitni|count|breakdown|camera|nvr|dvr|brand|online|offline)/.test(t))||(/^(un men se|unme se|in men se|inme se)/.test(t)&&/(camera|nvr|dvr|kitne|kitni)/.test(t))||(/camera kitne|kitne camera|nvr kitne|kitne nvr/.test(t));
 if(savedCountIntent){savedAnswer(t).then(done);return;}
 if(/saved/.test(t)){
   var q2=t.replace(/.*saved(?:\s+devices?)?\s*/,'').replace(/\b(dikhao|search karo|search|dhundo|kholo|open|btao|batao|bata|total|kitne|kitni|hen|hain|hai|device|devices)\b/g,'').trim();
   if(q2&&q2.length>1){searchSaved(q2).then(done);}
   else{openPage('saved');savedAnswer(t).then(done);}
   return;
 }
 if(/(dhundo|search karo)$/.test(t)||/\bdhundo\b/.test(t)){
   var gq=t.replace(/\b(dhundo|search karo|search|find)\b/g,'').trim();
   if(gq&&gq.length>1){
     searchSaved(gq).then(function(r){done(r+'<br>'+vaultLookup('site vault mein '+gq+' dhundo'));});
     return;
   }
 }
 var calc=calcAnswer(t);
 if(calc&&(/(bandwidth|mbps|disk|recording|storage|poe|tb|gb)/.test(t))){done(calc);return;}
 var pageMap=[[/nvr compare|compare/,'nvrcompare'],[/bandwidth|load/,'bandwidth'],[/calculator|calc/,'calculator'],[/batch|ip plan/,'batch'],[/reset/,'reset'],[/nvr.*password|camera password/,'nvrpass'],[/site portal|site memory|memory/,'memory'],[/update/,'update'],[/vault/,'vault'],[/scanner|scan page/,'scanner'],[/home/,'home']];
 for(var i=0;i<pageMap.length;i++){
   if(pageMap[i][0].test(t)&&/(kholo|open|dikhao|jao|page|check)/.test(t)){
     var key=pageMap[i][1];
     if(openPage(key)){done(PAGES[key].label+' opened.');return;}
   }
 }
 var learned=learnedAnswer(t);
 if(learned){done(esc(learned).replace(/\n/g,'<br>'));return;}
 for(var j=0;j<KB.length;j++){if(KB[j][0].test(t)){done(KB[j][1]);return;}}
 say('Thinking online...');
 askGemini(text).then(done);
}

/* i18n: poora system English default. Language setting se Roman Urdu ya
   Urdu (script, RTL) chuna ja sakta hai; choice device par save hoti hai.
   Device/site data kabhi translate nahi hota - sirf UI labels/phrases. */
/* App words are always English (Mussawar's rule). Old saved Roman Urdu /
   Urdu choices and synced prefs must never bring Urdu UI text back. */
var LANG='en';
try{localStorage.setItem('ainv_lang','en');}catch(e){}
var I18N=[
 ['Home','Home','ہوم'],['IP Scanner','IP Scanner','آئی پی اسکینر'],['Saved Devices','Saved Devices','محفوظ ڈیوائسز'],
 ['Site Vault','Site Vault','سائٹ والٹ'],['Bandwidth / Load','Bandwidth / Load','بینڈوڈتھ / لوڈ'],['NVR Compare','NVR Compare','این وی آر موازنہ'],
 ['Calculator','Calculator','کیلکولیٹر'],['Batch IP Plan','Batch IP Plan','بیچ آئی پی پلان'],
 ['Device Reset','Device Reset','ڈیوائس ری سیٹ'],['NVR Camera Passwords','NVR Camera Passwords','این وی آر کیمرہ پاس ورڈ'],
 ['Site Portal','Site Portal','سائٹ پورٹل'],['Check Update','Check Update','اپڈیٹ چیک کریں'],
 ['Language','Language','زبان'],['Settings','Settings','سیٹنگز'],['Color / Theme','Color / Theme','رنگ / تھیم'],
 ['Display','Display','ڈسپلے'],['Font size','Font size','فونٹ سائز'],['Small','Small','چھوٹا'],['Normal','Normal','عام'],['Large','Large','بڑا'],
 ['Dark','Dark','ڈارک'],['Light','Light','لائٹ'],['Emerald','Emerald','زمرد'],['Navy','Navy','نیوی'],['Teal','Teal','ٹیل'],['Purple','Purple','جامنی'],
 ['Voice replies','Voice replies','وائس جواب'],['Appearance','Appearance','ظاہری شکل'],['Font color','Font color','فونٹ رنگ'],['Accent color','Accent color','نمایاں رنگ'],['Background','Background','پس منظر'],['Background pattern','Background pattern','پس منظر پیٹرن'],['Auto','Auto','خودکار'],['White','White','سفید'],['Black','Black','کالا'],['Gold','Gold','سنہری'],['Green','Green','سبز'],['Blue','Blue','نیلا'],['Custom','Custom','اپنی پسند'],['Dark Black','Dark Black','گہرا کالا'],['Preview','Preview','جھلک'],['Reset appearance','Reset appearance','ظاہری شکل اصل پر'],['AinV Ai','AinV Ai','AinV Ai'],['Update','Update','اپڈیٹ'],
 ['Device Management','Device Management','ڈیوائس مینجمنٹ'],['Search','Search','تلاش'],['Scan','Scan','اسکین'],
 ['Save','Save','محفوظ کریں'],['Saved','Saved','محفوظ'],['Already Saved','Already Saved','پہلے سے محفوظ'],
 ['Delete','Delete','حذف کریں'],['Copy Password','Copy Password','پاس ورڈ کاپی کریں'],['Copy User','Copy User','یوزر کاپی کریں'],
 ['Show Password','Show Password','پاس ورڈ دکھائیں'],['Hide Password','Hide Password','پاس ورڈ چھپائیں'],
 ['Show','Show','دکھائیں'],['Hide','Hide','چھپائیں'],['Lock Vault','Lock Vault','والٹ بند کریں'],
 ['Unlock','Unlock','کھولیں'],['Import','Import','درآمد'],['Export CSV','Export CSV','CSV برآمد'],
 ['Free IPs','Free IPs','خالی آئی پی'],['Current Subnet','Current Subnet','موجودہ سب نیٹ'],
 ['Specified Range','Specified Range','مخصوص رینج'],['Start IP','Start IP','شروع آئی پی'],['End IP','End IP','آخر آئی پی'],
 ['Calculate','Calculate','حساب کریں'],['Username','Username','یوزر نام'],['Password','Password','پاس ورڈ'],
 ['Device Type','Device Type','ڈیوائس کی قسم'],['Device name','Device name','ڈیوائس کا نام'],
 ['Location','Location','مقام'],['Online','Online','آن لائن'],['Offline','Offline','آف لائن'],
 ['Message','Message','پیغام'],['You','Aap','آپ'],['Save Key','Key save karo','کی محفوظ کریں'],
 ['Delete Key','Key delete','کی حذف کریں'],['Learned answers','Sikhaye hue jawab','سکھائے ہوئے جواب'],
 ['Online AI (Gemini API key)','Online AI (Gemini API key)','آن لائن اے آئی (Gemini API key)'],
 ['Paste Gemini API key here','Gemini API key yahan paste karein','Gemini API key یہاں پیسٹ کریں'],
 ['Voice note','Voice note','وائس نوٹ'],['Minimize','Minimize','چھوٹا کریں'],['Close','Close','بند کریں'],
 ['Faults','Faults','خرابیاں'],['Channels','Channels','چینلز'],['Cameras','Cameras','کیمرے'],
 ['Add device','Add device','ڈیوائس شامل کریں'],['Clear','Clear','صاف کریں'],['Cancel','Cancel','منسوخ'],
 ['Download Update (APK)','Download Update (APK)','اپڈیٹ ڈاؤن لوڈ (APK)'],
 ['Download Update (EXE)','Download Update (EXE)','اپڈیٹ ڈاؤن لوڈ (EXE)'],
 ['Get work done with AinV Ai','AinV Ai se kaam karwayen','AinV Ai سے کام کروائیں']
];
var PHRASES=[
 ['CCTV, networking aur access ke masle scan, check aur hal karein.','Scan, check and solve CCTV, networking and access problems.','سی سی ٹی وی، نیٹ ورکنگ اور ایکسیس کے مسائل اسکین، چیک اور حل کریں۔'],
 ['Key sirf is device par save hoti hai, chat ya GitHub mein nahi jati.','The key is saved only on this device; it never goes to chat or GitHub.','کی صرف اس ڈیوائس پر محفوظ ہوتی ہے، چیٹ یا GitHub میں نہیں جاتی۔'],
 ['Free key: aistudio.google.com/apikey par Google account se Create API key.','Free key: create an API key with your Google account at aistudio.google.com/apikey.','مفت کی: aistudio.google.com/apikey پر گوگل اکاؤنٹ سے API key بنائیں۔'],
 ['Abhi kuch nahi sikhaya. Maslan likhein:','Nothing taught yet. For example, write:','ابھی کچھ نہیں سکھایا۔ مثال کے طور پر لکھیں:'],
 ['Online AI on hai','Online AI is on','آن لائن اے آئی آن ہے'],
 ['Settings page par apni free Gemini API key dalen.','Add your free Gemini API key on the Settings page.','سیٹنگز صفحے پر اپنی مفت Gemini API key ڈالیں۔'],
 ['Online AI off hai','Online AI is off','آن لائن اے آئی بند ہے'],
 ['Key is device par save hai.','Key is saved on this device.','کی اس ڈیوائس پر محفوظ ہے۔'],
 ['Awaz samajh nahi aayi. Dobara try karein ya likh dein.','Could not understand the voice. Try again or type it.','آواز سمجھ نہیں آئی۔ دوبارہ کوشش کریں یا لکھ دیں۔'],
 ['Awaz samajh nahi aayi. Dobara voice note bhejen ya likh dein.','Could not understand the voice. Send the voice note again or type it.','آواز سمجھ نہیں آئی۔ دوبارہ وائس نوٹ بھیجیں یا لکھ دیں۔'],
 ['bhejne ke liye mic dobara dabayen','tap the mic again to send','بھیجنے کے لیے مائیک دوبارہ دبائیں'],
 ['Online soch rahi hun...','Thinking online...','آن لائن سوچ رہی ہوں...'],
 ['Mil gaya:','Found:','مل گیا:'],
 ['Password mil gaya hai. Password chat mein likha hai, Show dabaa kar dekh lein. Main password bolti nahi hun.','Password found. The password is written in chat; tap Show to see it. I never speak passwords.','پاس ورڈ مل گیا ہے۔ پاس ورڈ چیٹ میں لکھا ہے، دکھائیں دبا کر دیکھ لیں۔ میں پاس ورڈ بولتی نہیں ہوں۔'],
 ['Vault locked hai, PIN se kholo phir bataungi.','The vault is locked; unlock it with your PIN and I will tell you.','والٹ بند ہے، PIN سے کھولیں پھر بتاؤں گی۔'],
 ['Site Vault khol diya hai','Opened Site Vault','سائٹ والٹ کھول دیا ہے'],
 ['Saved Devices khol diye hain.','Opened Saved Devices.','محفوظ ڈیوائسز کھول دی ہیں۔'],
 ['Scanner khol diya hai.','Opened the scanner.','اسکینر کھول دیا ہے۔'],
 ['Theek hai, nahi kiya.','Okay, not done.','ٹھیک ہے، نہیں کیا۔'],
 ['Kar dun?','Shall I do it?','کر دوں؟'],
 ['Laptop diagnosis','Laptop diagnosis','لیپ ٹاپ تشخیص'],
 ['Network check','Network check','نیٹ ورک چیک'],
 ['Seekh liya:','Learned:','سیکھ لیا:'],
 ['I am <b>AinV Ai</b>. Type or speak, I will get it done.','I am <b>AinV Ai</b>. Type or speak, I will get it done.','میں <b>AinV Ai</b> ہوں۔ لکھیں یا بولیں، کام کر دوں گی۔']
];
function langIndex(){return LANG==='roman'?1:LANG==='ur'?2:0;}
function translateText(txt){
 if(!txt)return txt;
 var out=txt,li=langIndex(),lip=LANG==='en'?1:LANG==='roman'?0:2;
 PHRASES.forEach(function(row){
   for(var i=0;i<3;i++){if(i!==lip&&row[i]&&out.indexOf(row[i])>=0)out=out.split(row[i]).join(row[lip]);}
 });
 var trimmed=out.trim();
 for(var j=0;j<I18N.length;j++){
   for(var k=0;k<3;k++){
     if(k!==li&&trimmed===I18N[j][k]){out=out.replace(trimmed,I18N[j][li]);return out;}
   }
 }
 return out;
}
function applyLang(root){
 try{
  document.documentElement.lang=LANG==='ur'?'ur':LANG==='roman'?'ur':'en';
  document.documentElement.dir=LANG==='ur'?'rtl':'ltr';
 }catch(e){}
 root=root||document.body;if(!root)return;
 var walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT,null,false);
 var nodes=[];while(walker.nextNode())nodes.push(walker.currentNode);
 nodes.forEach(function(n){
   var p=n.parentNode;if(!p)return;
   var tag=p.tagName;if(tag==='SCRIPT'||tag==='STYLE'||tag==='TEXTAREA')return;
   if(p.closest&&p.closest('#ainvLog'))return;
   var v=translateText(n.nodeValue);
   if(v!==n.nodeValue)n.nodeValue=v;
 });
 Array.prototype.forEach.call(root.querySelectorAll('input[placeholder],textarea[placeholder]'),function(el){
   el.placeholder=translateText(el.placeholder);
 });
 Array.prototype.forEach.call(root.querySelectorAll('[data-ainv-lang]'),function(b){
   b.style.fontWeight=b.getAttribute('data-ainv-lang')===LANG?'800':'400';
   b.style.outline=b.getAttribute('data-ainv-lang')===LANG?'2px solid #5eead4':'none';
 });
}
function setLang(l){
 LANG='en';try{localStorage.setItem('ainv_lang','en');}catch(e){}
 applyLang(document.body);keyStatus();
}
/* App Settings: language, color/theme, display, voice, AinV Ai, update.
   Sab choices device par save, live apply. */
var THEMES={emerald:{accent:'#0e7a55',dark:'#0e3b2e',soft:'#e7f0ea'},navy:{accent:'#1677ff',dark:'#123c69',soft:'#e8eef7'},teal:{accent:'#0e7490',dark:'#083344',soft:'#e6f4f7'},purple:{accent:'#7c3aed',dark:'#3b1470',soft:'#f1eafd'},black:{accent:'#d4a017',dark:'#000000',soft:'#101010'},light:{accent:'#0e7a55',dark:'#5b7a6e',soft:'#ffffff'}};
function getSetting(k,d){try{return localStorage.getItem(k)||d;}catch(e){return d;}}
function hexRgb(h){h=String(h||'').replace('#','');if(h.length===3)h=h[0]+h[0]+h[1]+h[1]+h[2]+h[2];if(!/^[0-9a-fA-F]{6}$/.test(h))return null;return[parseInt(h.slice(0,2),16),parseInt(h.slice(2,4),16),parseInt(h.slice(4,6),16)];}
function lum(h){var c=hexRgb(h);if(!c)return 0;function f(v){v=v/255;return v<=0.03928?v/12.92:Math.pow((v+0.055)/1.055,2.4);}return 0.2126*f(c[0])+0.7152*f(c[1])+0.0722*f(c[2]);}
function contrastRatio(a,b){var x=lum(a),y=lum(b);if(x<y){var t=x;x=y;y=t;}return (x+0.05)/(y+0.05);}
function appearance(){
 var theme=getSetting('ainv_theme','emerald');if(!THEMES[theme])theme='emerald';
 var mode=getSetting('ainv_mode',theme==='black'?'dark':'light');if(mode!=='dark')mode='light';
 var font=getSetting('ainv_font','normal');if(['small','normal','large'].indexOf(font)<0)font='normal';
 var accent=getSetting('ainv_accent','auto');if(accent!=='auto'&&!hexRgb(accent))accent='auto';
 var fontColor=getSetting('ainv_fontcolor','auto');if(fontColor!=='auto'&&!hexRgb(fontColor))fontColor='auto';
 var bg=getSetting('ainv_bgcolor','auto');if(bg!=='auto'&&!hexRgb(bg))bg='auto';
 var pattern=getSetting('ainv_pattern','on')!=='off';
 var t=THEMES[theme];
 return{theme:theme,mode:mode,font:font,accent:accent==='auto'?t.accent:accent,accentSel:accent,
  fontColor:fontColor,bg:bg,pattern:pattern,dark:t.dark,soft:t.soft,
  effBg:bg!=='auto'?bg:(mode==='dark'?'#12242f':t.soft),
  effFont:fontColor!=='auto'?fontColor:(mode==='dark'?'#e6f4f1':'#10231c')};
}
function applyDisplay(){
 var a=appearance(),theme=a.theme,mode=a.mode,font=a.font;
 document.documentElement.setAttribute('data-ainv-theme',theme);
 document.documentElement.setAttribute('data-ainv-mode',mode);
 document.documentElement.setAttribute('data-ainv-font',font);
 document.documentElement.setAttribute('data-ainv-fontcolor',a.fontColor);
 document.documentElement.setAttribute('data-ainv-accent',a.accentSel);
 document.documentElement.setAttribute('data-ainv-pattern',a.pattern?'on':'off');
 var st=document.getElementById('ainvThemeStyle');
 if(!st){st=document.createElement('style');st.id='ainvThemeStyle';document.head.appendChild(st);}
 var zoom=font==='small'?0.92:font==='large'?1.12:1;
 var fc=a.fontColor!=='auto'?'body,.card,section.tab,section.page,.ainvChip,h1,h2,h3,h4,p,label,li,td,th{color:'+a.fontColor+'!important}input,select,textarea{color:'+a.fontColor+'!important}':'';
 st.textContent='body{zoom:'+zoom+'}'
  +'header{background:linear-gradient(90deg,'+a.dark+','+a.accent+')!important}'
  +'.btn,button.btn{background:'+a.accent+'!important;color:#fff!important}'
  +'nav button.on,.nav.on,#sidebar .nav.on{background:'+a.accent+'!important;color:#fff!important}'
  +'a{color:'+a.accent+'}'
  +(mode==='dark'?'body{background-color:#0b1620!important;color:#e6f4f1!important}.card,section.tab,section.page{background:#12242f!important;color:#e6f4f1!important}input,select,textarea{background:#0b1f2a!important;color:#e6f4f1!important;border-color:rgba(255,255,255,.25)!important}.muted{color:#b7c9c4!important}h1,h2,h3,h4{color:#e6f4f1!important}':'body{background-color:'+a.soft+'}')
  +(a.bg!=='auto'?'body{background-color:'+a.bg+'!important}':'')
  +(a.pattern?'':'body{background-image:none!important}')
  +fc;
 function mark(attr,val){Array.prototype.forEach.call(document.querySelectorAll('['+attr+']'),function(b){
   var on=b.getAttribute(attr)===val;
   b.style.outline=on?'3px solid '+a.accent:'1px solid rgba(128,128,128,.4)';b.style.fontWeight=on?'800':'400';});}
 mark('data-ainv-theme',theme);mark('data-ainv-mode',mode);mark('data-ainv-font',font);
 mark('data-ainv-fontcolor',a.fontColor);mark('data-ainv-accent',a.accentSel);mark('data-ainv-bgcolor',a.bg);
 var pat=document.getElementById('ainvPattern');if(pat)pat.checked=a.pattern;
 var pv=document.getElementById('ainvPreview');
 if(pv){pv.style.background=a.effBg;pv.style.color=a.effFont;pv.style.border='2px solid '+a.accent;
  var pb=document.getElementById('ainvPreviewBtn');if(pb){pb.style.background=a.accent;pb.style.color='#fff';}}
 var warn=document.getElementById('ainvContrastWarn');
 if(warn){var r=contrastRatio(a.effFont,a.effBg);
  warn.textContent=r<3?'Warning: this font/background color will be hard to read (contrast '+r.toFixed(1)+'). Change the font color or background.':'';
  warn.style.display=r<3?'block':'none';}
}
function setDisplay(key,val){try{localStorage.setItem(key,val);}catch(e){}applyDisplay();}
function buildUI(){
 if($('ainvAssistant'))return;
 var style=document.createElement('style');
 style.textContent='@keyframes ainvLiveBlink{0%,100%{box-shadow:-7px 0 16px rgba(66,133,244,.65),7px 0 16px rgba(234,67,53,.55),0 7px 16px rgba(52,168,83,.55),0 -7px 16px rgba(251,188,5,.55)}50%{box-shadow:-4px 0 8px rgba(66,133,244,.25),4px 0 8px rgba(234,67,53,.20),0 4px 8px rgba(52,168,83,.20),0 -4px 8px rgba(251,188,5,.20)}}@keyframes ainvLiveActivePulse{0%,100%{box-shadow:-9px 0 22px rgba(66,133,244,.90),9px 0 22px rgba(234,67,53,.80),0 9px 22px rgba(52,168,83,.80),0 -9px 22px rgba(251,188,5,.80)}50%{box-shadow:-5px 0 12px rgba(66,133,244,.45),5px 0 12px rgba(234,67,53,.40),0 5px 12px rgba(52,168,83,.40),0 -5px 12px rgba(251,188,5,.40)}}#ainvLiveBtn.ainvLiveOnline{animation:ainvLiveBlink 1.8s ease-in-out infinite}#ainvLiveBtn.ainvLiveActive{animation:ainvLiveActivePulse 1.1s ease-in-out infinite;background:#ffffff!important}#ainvLiveBtn.ainvLiveOffline{opacity:.45;filter:grayscale(.9);box-shadow:none!important}@keyframes ainvPulse{0%{box-shadow:0 0 0 0 rgba(248,113,113,.7)}70%{box-shadow:0 0 0 14px rgba(248,113,113,0)}100%{box-shadow:0 0 0 0 rgba(248,113,113,0)}}#ainvMic.listening{background:rgba(185,28,28,.85)!important;color:#fff!important;animation:ainvPulse 1.2s infinite}.ainvChip{border:1px solid rgba(14,116,144,.55);background:rgba(14,116,144,.14);color:#0b3b2e;font-weight:600;border-radius:999px;padding:8px 13px;margin:4px;cursor:pointer;font-size:14px}.brandLogo{cursor:pointer}.brandLogo:active{transform:scale(.94)}';
 document.head.appendChild(style);
 var section=document.createElement('section');
 section.id=isAndroid?'page-assistant':'assistantTab';
 section.className=isAndroid?'page':'ainvFloat';
 if(!isAndroid)section.style.cssText='display:none;position:fixed;right:18px;bottom:18px;width:min(390px,calc(100vw - 24px));height:min(580px,calc(100vh - 36px));z-index:9999;border-radius:18px;box-shadow:0 18px 50px rgba(0,0,0,.55);border:1px solid rgba(45,212,191,.45);background:#0b1f2a;color:#e6f4f1;overflow:hidden';
 section.innerHTML='<div id="ainvAssistant" style="display:flex;flex-direction:column;height:'+(isAndroid?'calc(100vh - 150px);min-height:420px':'100%')+';padding:6px 10px;box-sizing:border-box">'
  +'<div id="ainvHead" style="display:flex;align-items:center;gap:10px;padding:6px 4px 10px;cursor:'+(isAndroid?'default':'move')+'"><b style="font-size:21px">AinV Ai</b><span id="ainvOnlineStatus" style="font-size:13px"></span><span style="flex:1"></span>'+(isAndroid?'':'<button type="button" id="ainvMin" aria-label="Minimize" title="Minimize" style="width:34px;height:34px;border-radius:50%;border:1px solid rgba(45,212,191,.5);background:transparent;color:#e6f4f1;cursor:pointer;font-size:18px;line-height:1">&#8722;</button><button type="button" id="ainvClose" aria-label="Close" title="Close" style="width:34px;height:34px;border-radius:50%;border:1px solid rgba(45,212,191,.5);background:transparent;color:#e6f4f1;cursor:pointer;font-size:16px;line-height:1">&#10005;</button>')+'</div>'
  +'<div id="ainvLivePanel" style="display:none;border:1px solid rgba(248,113,113,.5);border-radius:14px;padding:12px;margin:0 2px 8px;background:rgba(185,28,28,.10)">'
  +'<div style="display:flex;align-items:center;gap:12px"><span id="ainvLiveOrb" style="width:22px;height:22px;border-radius:50%;background:#2dd4bf;box-shadow:0 0 0 12px rgba(45,212,191,.25);flex:none"></span><b>Live Voice</b><span id="ainvLiveStatus" style="font-size:13px;color:#5eead4">Off</span><span style="flex:1"></span><button type="button" id="ainvLiveEnd" style="padding:9px 16px;border-radius:999px;border:none;background:#b91c1c;color:#fff;font-weight:700;cursor:pointer">End</button></div>'
  +'<div id="ainvLiveTranscript" style="max-height:180px;overflow-y:auto;margin-top:10px"></div></div>'
  +'<div id="ainvLog" style="flex:1;overflow-y:auto;padding:4px 2px"></div>'
  +'<div id="ainvTyping" aria-label="Typing" style="display:none;align-items:center;gap:5px;padding:8px 6px 2px"><span style="width:8px;height:8px;border-radius:50%;background:#5eead4;opacity:.45"></span><span style="width:8px;height:8px;border-radius:50%;background:#5eead4;opacity:.7"></span><span style="width:8px;height:8px;border-radius:50%;background:#5eead4"></span></div>'
  +'<div id="ainvVoiceStatus" style="display:none;font-size:13px;color:#5eead4;padding:6px 4px 0"></div>'
  +'<div style="display:flex;gap:6px;align-items:center;padding-top:10px">'
  +'<button type="button" id="ainvLiveBtn" aria-label="Live Voice" title="Live Voice" style="width:56px;height:50px;border-radius:999px;flex:none;display:flex;align-items:center;justify-content:center;cursor:pointer;border:1px solid rgba(0,0,0,.06);background:#ffffff;box-shadow:-7px 0 16px rgba(66,133,244,.65),7px 0 16px rgba(234,67,53,.55),0 7px 16px rgba(52,168,83,.55),0 -7px 16px rgba(251,188,5,.55)"><svg width="38" height="38" viewBox="0 0 32 32" fill="none" aria-hidden="true"><g fill="#111111"><rect x="7.5" y="13" width="3.4" height="9" rx="1.7"/><rect x="13.8" y="9.5" width="3.4" height="15.5" rx="1.7"/><rect x="20.1" y="15.5" width="3.4" height="6.5" rx="1.7"/></g><path d="M26 2.2l1.25 3.55L30.8 7l-3.55 1.25L26 11.8l-1.25-3.55L21.2 7l3.55-1.25z" fill="#111111"/></svg></button>'
  +'<input id="ainvInput" placeholder="Message" autocomplete="off" style="flex:1;min-width:0;padding:14px 16px;border-radius:999px;font-size:16px">'
  +'<button type="button" id="ainvMic" aria-label="Voice input" title="Voice input" style="width:50px;height:50px;border-radius:50%;flex:none;display:flex;align-items:center;justify-content:center;color:#5eead4;background:rgba(14,116,144,.35);border:1px solid rgba(45,212,191,.55);cursor:pointer"><svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="9" y="2" width="6" height="12" rx="3" fill="currentColor" stroke="none"></rect><path d="M5 10a7 7 0 0 0 14 0"></path><path d="M12 19v3"></path><path d="M8 22h8"></path></svg></button>'
  +'<button type="button" id="ainvSend" aria-label="Send" title="Send" style="width:50px;height:50px;border-radius:50%;font-size:20px;flex:none">&#10148;</button></div>'
  +'</div>';
 var settings=document.createElement('section');
 settings.id=isAndroid?'page-settings':'settingsTab';
 settings.className=isAndroid?'page':'tab';
 if(!isAndroid)settings.style.display='none';
 settings.innerHTML='<div class="card" style="padding:16px;max-width:640px;margin:0 auto;border-radius:18px">'
  +'<div style="display:flex;align-items:center;gap:10px;margin-bottom:4px"><button type="button" id="ainvSettingsBack" class="ainvChip" style="font-weight:700">&#8592; Back</button><h2 style="margin:4px 0">Settings</h2></div>'
  +'<h3>Language</h3><div style="display:flex;gap:8px;flex-wrap:wrap;margin:8px 0">'
  +'<button type="button" class="ainvChip" data-ainv-lang="en">English</button></div>'
  +'<h3>Appearance</h3><h4 style="margin:10px 0 2px">Color / Theme</h4><div style="display:flex;gap:8px;flex-wrap:wrap;margin:8px 0">'
  +'<button type="button" class="ainvChip" data-ainv-theme="emerald"><span style="display:inline-block;width:14px;height:14px;border-radius:50%;background:#0e7a55;border:1px solid rgba(128,128,128,.6);vertical-align:-2px"></span> Emerald</button>'
  +'<button type="button" class="ainvChip" data-ainv-theme="navy"><span style="display:inline-block;width:14px;height:14px;border-radius:50%;background:#1677ff;border:1px solid rgba(128,128,128,.6);vertical-align:-2px"></span> Navy</button>'
  +'<button type="button" class="ainvChip" data-ainv-theme="teal"><span style="display:inline-block;width:14px;height:14px;border-radius:50%;background:#0e7490;border:1px solid rgba(128,128,128,.6);vertical-align:-2px"></span> Teal</button>'
  +'<button type="button" class="ainvChip" data-ainv-theme="purple"><span style="display:inline-block;width:14px;height:14px;border-radius:50%;background:#7c3aed;border:1px solid rgba(128,128,128,.6);vertical-align:-2px"></span> Purple</button>'
  +'<button type="button" class="ainvChip" data-ainv-theme="black"><span style="display:inline-block;width:14px;height:14px;border-radius:50%;background:#000000;border:1px solid rgba(128,128,128,.6);vertical-align:-2px"></span> Dark Black</button>'
  +'<button type="button" class="ainvChip" data-ainv-theme="light"><span style="display:inline-block;width:14px;height:14px;border-radius:50%;background:#ffffff;border:1px solid rgba(128,128,128,.6);vertical-align:-2px"></span> Light</button>'
  +'</div><h4 style="margin:10px 0 2px">Font color</h4><div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:8px 0">'
  +'<button type="button" class="ainvChip" data-ainv-fontcolor="auto">Auto</button>'
  +'<button type="button" class="ainvChip" data-ainv-fontcolor="#ffffff"><span style="display:inline-block;width:14px;height:14px;border-radius:50%;background:#ffffff;border:1px solid rgba(128,128,128,.6);vertical-align:-2px"></span> White</button>'
  +'<button type="button" class="ainvChip" data-ainv-fontcolor="#000000"><span style="display:inline-block;width:14px;height:14px;border-radius:50%;background:#000000;border:1px solid rgba(128,128,128,.6);vertical-align:-2px"></span> Black</button>'
  +'<button type="button" class="ainvChip" data-ainv-fontcolor="#d4a017"><span style="display:inline-block;width:14px;height:14px;border-radius:50%;background:#d4a017;border:1px solid rgba(128,128,128,.6);vertical-align:-2px"></span> Gold</button>'
  +'<button type="button" class="ainvChip" data-ainv-fontcolor="#16a34a"><span style="display:inline-block;width:14px;height:14px;border-radius:50%;background:#16a34a;border:1px solid rgba(128,128,128,.6);vertical-align:-2px"></span> Green</button>'
  +'<button type="button" class="ainvChip" data-ainv-fontcolor="#2563eb"><span style="display:inline-block;width:14px;height:14px;border-radius:50%;background:#2563eb;border:1px solid rgba(128,128,128,.6);vertical-align:-2px"></span> Blue</button>'
  +'<label style="display:flex;gap:6px;align-items:center">Custom <input type="color" id="ainvFontColorCustom" value="#0e7a55" style="width:44px;height:36px;padding:2px;border-radius:10px"></label></div>'
  +'<h4 style="margin:10px 0 2px">Accent color</h4><div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:8px 0">'
  +'<button type="button" class="ainvChip" data-ainv-accent="auto">Auto</button>'
  +'<button type="button" class="ainvChip" data-ainv-accent="#0e7a55"><span style="display:inline-block;width:14px;height:14px;border-radius:50%;background:#0e7a55;border:1px solid rgba(128,128,128,.6);vertical-align:-2px"></span> Green</button>'
  +'<button type="button" class="ainvChip" data-ainv-accent="#1677ff"><span style="display:inline-block;width:14px;height:14px;border-radius:50%;background:#1677ff;border:1px solid rgba(128,128,128,.6);vertical-align:-2px"></span> Blue</button>'
  +'<button type="button" class="ainvChip" data-ainv-accent="#d4a017"><span style="display:inline-block;width:14px;height:14px;border-radius:50%;background:#d4a017;border:1px solid rgba(128,128,128,.6);vertical-align:-2px"></span> Gold</button>'
  +'<button type="button" class="ainvChip" data-ainv-accent="#dc2626"><span style="display:inline-block;width:14px;height:14px;border-radius:50%;background:#dc2626;border:1px solid rgba(128,128,128,.6);vertical-align:-2px"></span> Red</button>'
  +'<button type="button" class="ainvChip" data-ainv-accent="#7c3aed"><span style="display:inline-block;width:14px;height:14px;border-radius:50%;background:#7c3aed;border:1px solid rgba(128,128,128,.6);vertical-align:-2px"></span> Purple</button>'
  +'<label style="display:flex;gap:6px;align-items:center">Custom <input type="color" id="ainvAccentCustom" value="#0e7a55" style="width:44px;height:36px;padding:2px;border-radius:10px"></label></div>'
  +'<h4 style="margin:10px 0 2px">Background</h4><div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:8px 0">'
  +'<button type="button" class="ainvChip" data-ainv-bgcolor="auto">Auto</button>'
  +'<label style="display:flex;gap:6px;align-items:center">Custom <input type="color" id="ainvBgCustom" value="#e7f0ea" style="width:44px;height:36px;padding:2px;border-radius:10px"></label>'
  +'<label style="display:flex;gap:6px;align-items:center"><input type="checkbox" id="ainvPattern" checked> Background pattern</label></div>'
  +'<h4 style="margin:10px 0 2px">Display</h4><div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:8px 0"><span>Font size</span>'
  +'<button type="button" class="ainvChip" data-ainv-font="small">Small</button>'
  +'<button type="button" class="ainvChip" data-ainv-font="normal">Normal</button>'
  +'<button type="button" class="ainvChip" data-ainv-font="large">Large</button>'
  +'<span style="margin-left:10px"></span>'
  +'<button type="button" class="ainvChip" data-ainv-mode="light">Light</button>'
  +'<button type="button" class="ainvChip" data-ainv-mode="dark">Dark</button>'
  +'</div>'
  +'<div id="ainvPreview" style="border-radius:14px;padding:14px;margin:10px 0"><b>Preview</b><div>AinV Solution — IP Scanner, Saved Devices, Site Vault</div><button type="button" id="ainvPreviewBtn" class="btn" style="margin-top:8px">Scan</button></div>'
  +'<p id="ainvContrastWarn" style="display:none;color:#b45309;font-weight:700;margin:6px 0"></p>'
  +'<div style="margin:8px 0"><button type="button" id="ainvAppearanceReset" class="ainvChip">Reset appearance</button></div>'
  +'<h3 style="margin-top:18px">Voice</h3><div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:8px 0">'
  +'<label style="display:flex;gap:6px;align-items:center"><input type="checkbox" id="ainvVoiceOn" checked> Voice replies</label>'
  +'<label style="font-weight:700">Select voice</label>'
  +'<select id="ainvVoiceName" style="padding:12px;border-radius:12px"><option value="Aoede">Aoede (smooth Urdu, default)</option><option value="Kore">Kore</option><option value="Puck">Puck</option><option value="Charon">Charon</option><option value="Fenrir">Fenrir</option><option value="Leda">Leda</option><option value="Zephyr">Zephyr</option><option value="phone-ur">Phone Urdu voice (offline)</option></select>'
  +'<button type="button" id="ainvVoicePreview" class="ainvChip">Test voice</button></div>'
  +'<h3 style="margin-top:18px">Online AI</h3>'
  +'<p id="ainvKeyStatus" style="opacity:.85;margin:8px 0"></p>'
  +'<p style="opacity:.75;margin:4px 0;font-size:13px">Free key: aistudio.google.com/apikey</p>'
  +'<div style="display:flex;gap:8px;flex-wrap:wrap">'
  +'<input id="ainvKey" type="password" autocomplete="off" placeholder="Paste Gemini API key here" style="flex:1;min-width:200px;padding:12px;border-radius:12px">'
  +'<select id="ainvModel" style="padding:12px;border-radius:12px"><option value="gemini-3.5-flash-lite">gemini-3.5-flash-lite (free)</option><option value="gemini-3.8-flash">gemini-3.8-flash</option></select>'
  +'<button type="button" id="ainvKeySave" class="btn">Save Key</button>'
  +'<button type="button" id="ainvKeyDel" class="btn">Delete Key</button></div>'
  +'<h3 style="margin-top:18px">Update</h3><div style="margin:8px 0"><button type="button" id="ainvCheckUpdate" class="btn">Check Update</button></div>'
  +'<h3 style="margin-top:18px">Learned answers</h3><div id="ainvLearned" style="margin:8px 0"></div></div>';
 var main=document.querySelector('main')||document.body;
 main.appendChild(section);main.appendChild(settings);
 var backBtn=$('ainvSettingsBack');if(backBtn)backBtn.onclick=function(){settingsBack();};
 /* nav entry */
 if(isAndroid){
   var side=$('sidebar');
   if(side&&!side.querySelector('[data-page=assistant]')){
     var b=document.createElement('button');b.className='nav';b.setAttribute('data-page','assistant');
     b.innerHTML='&#129302; AinV Ai';b.onclick=function(){openPage('assistant');};
     side.appendChild(b);
     var sb=document.createElement('button');sb.className='nav';sb.setAttribute('data-page','settings');
     sb.innerHTML='&#9881; Settings';sb.onclick=function(){openPage('settings');};
     side.appendChild(sb);
   }
 }else{
   var nav=$('mainNav');
   if(nav&&!nav.querySelector('[data-tab=assistantTab]')){
     var nb=document.createElement('button');nb.setAttribute('data-tab','assistantTab');
     nb.textContent='AinV Ai';nb.onclick=function(){openPage('assistant');};
     nav.appendChild(nb);
     var snb=document.createElement('button');snb.setAttribute('data-tab','settingsTab');
     snb.textContent='Settings';snb.onclick=function(){openPage('settings');};
     nav.appendChild(snb);
   }
 }
 /* home entry chip */
 var home=$(isAndroid?'page-home':'home');
 if(home&&!$('ainvHomeBtn')){
   var hb=document.createElement('button');hb.id='ainvHomeBtn';hb.type='button';hb.className='ainvChip';
   hb.style.cssText+='font-size:16px;padding:12px 18px;margin:10px 4px;color:#06231c;background:rgba(94,234,212,.35);font-weight:700';
   hb.innerHTML='&#129302; '+translateText('Get work done with AinV Ai');
   hb.onclick=function(){openPage('assistant');};
   home.insertBefore(hb,home.firstChild);
 }
 Array.prototype.forEach.call(section.querySelectorAll('[data-ainv]'),function(ch){
   ch.onclick=function(){handle(ch.getAttribute('data-ainv'));};
 });
 function send(){var v=$('ainvInput').value;$('ainvInput').value='';handle(v);}
 $('ainvSend').onclick=send;
 var lvb=$('ainvLiveBtn');if(lvb)lvb.onclick=function(){if(LIVE.active)stopLive(false);else startLive();};
 updateLiveBtn();
 if(typeof window!=='undefined'&&window.addEventListener){window.addEventListener('online',updateLiveBtn);window.addEventListener('offline',updateLiveBtn);}
 var lve=$('ainvLiveEnd');if(lve)lve.onclick=function(){stopLive(false);};
 $('ainvInput').addEventListener('keydown',function(e){if(e.key==='Enter')send();});
 /* Voice note: mic dabao -> record -> voice bubble bhejo -> AinV Ai
    samajh kar voice mein jawab de. Listening/recording state sirf chhota
    inline label hai, chat bubbles kabhi nahi. */
 var voice={recording:false,rec:null,triedEn:false,toastTimer:null,startedAt:0,timer:null,mediaRec:null,chunks:[],stream:null,transcript:'',errShown:false};
 function voiceStatus(msg,sticky){
   var el=$('ainvVoiceStatus');if(!el)return;
   if(voice.toastTimer){clearTimeout(voice.toastTimer);voice.toastTimer=null;}
   if(!msg){el.style.display='none';el.textContent='';return;}
   el.textContent=msg;el.style.display='block';
   if(!sticky)voice.toastTimer=setTimeout(function(){el.style.display='none';},4000);
 }
 function voiceSetRecording(on){
   voice.recording=on;var mic=$('ainvMic');
   if(mic){mic.classList.toggle('listening',on);mic.setAttribute('aria-label',on?'Send voice note':'Record voice note');mic.setAttribute('title',on?'Send voice note':'Voice note');}
   if(voice.timer){clearInterval(voice.timer);voice.timer=null;}
   if(on){
     voice.startedAt=Date.now();
     var tick=function(){voiceStatus('Recording '+fmtDur((Date.now()-voice.startedAt)/1000)+' — tap the mic again to send',true);};
     tick();voice.timer=setInterval(tick,500);
   }else voiceStatus('');
 }
 function voiceError(msg){
   if(voice.errShown)return;voice.errShown=true;
   voiceSetRecording(false);
   voiceStatus(msg||'Could not understand the voice. Try again or type it.');
 }
 window.AinVVoice={
   onState:function(st){if(st==='recording')voiceSetRecording(true);else if(st==='stopped')voiceSetRecording(false);},
   onPartial:function(txt){if(txt)voice.transcript=txt;},
   onFinal:function(txt){if(txt)voice.transcript=txt;},
   onError:function(msg){if(!voice.recording)voiceError(msg);},
   onVoiceNote:function(b64,seconds,transcript){
     voiceSetRecording(false);
     var url=b64?('data:audio/mp4;base64,'+b64):null;
     handleVoiceNote(url,seconds,transcript||voice.transcript,b64,'audio/mp4');
     voice.transcript='';
   }
 };
 function desktopTranscribe(){
   var SR=window.SpeechRecognition||window.webkitSpeechRecognition;
   if(!SR)return;
   try{
     var rec=new SR();voice.rec=rec;rec.lang='ur-PK';rec.interimResults=true;rec.maxAlternatives=1;rec.continuous=true;
     rec.onresult=function(e){
       var final='';
       for(var i=0;i<e.results.length;i++){if(e.results[i].isFinal)final+=e.results[i][0].transcript;}
       if(final)voice.transcript=final.trim();
     };
     rec.onerror=function(){};
     rec.start();
   }catch(e){}
 }
 function blobToB64(blob,cb){
   try{var r=new FileReader();r.onload=function(){cb(String(r.result||'').split(',')[1]||'');};r.onerror=function(){cb('');};r.readAsDataURL(blob);}
   catch(e){cb('');}
 }
 function desktopRecordStart(){
   if(!navigator.mediaDevices||!navigator.mediaDevices.getUserMedia||typeof MediaRecorder==='undefined'){
     voiceStatus('Voice notes cannot be recorded in this browser. Type the command instead.');return;
   }
   navigator.mediaDevices.getUserMedia({audio:true}).then(function(stream){
     voice.stream=stream;voice.chunks=[];voice.transcript='';
     var mime=MediaRecorder.isTypeSupported('audio/webm;codecs=opus')?'audio/webm;codecs=opus':'';
     voice.mediaRec=new MediaRecorder(stream,mime?{mimeType:mime}:undefined);
     voice.mediaRec.ondataavailable=function(e){if(e.data&&e.data.size)voice.chunks.push(e.data);};
     voice.mediaRec.onstop=function(){
       var secs=(Date.now()-voice.startedAt)/1000;
       if(voice.stream)voice.stream.getTracks().forEach(function(tr){tr.stop();});
       if(voice.rec){try{voice.rec.stop();}catch(e){}}
       var blob=new Blob(voice.chunks,{type:voice.mediaRec.mimeType||'audio/webm'});
       var url=URL.createObjectURL(blob);
       var txt=voice.transcript;voice.transcript='';
       setTimeout(function(){
         blobToB64(blob,function(b64){handleVoiceNote(url,secs,txt||voice.transcript,b64,(blob.type||'audio/webm').split(';')[0]);});
       },350);
     };
     voice.mediaRec.start();voiceSetRecording(true);desktopTranscribe();
   }).catch(function(){voiceError('Microphone permission is off. Allow the mic in browser settings or type instead.');});
 }
 $('ainvMic').onclick=function(){
   stopSpeak();
   if(voice.recording){
     if(isAndroid&&window.Android&&Android.stopVoiceNote){Android.stopVoiceNote();return;}
     if(voice.mediaRec&&voice.mediaRec.state!=='inactive'){voiceSetRecording(false);voice.mediaRec.stop();return;}
     voiceSetRecording(false);return;
   }
   voice.errShown=false;voice.transcript='';
   if(isAndroid&&window.Android&&Android.startVoiceNote){voiceSetRecording(true);Android.startVoiceNote();return;}
   desktopRecordStart();
 };
 var modelSel=$('ainvModel');if(modelSel)modelSel.value=geminiModel();
 $('ainvKeySave').onclick=function(){
   var v=$('ainvKey').value.trim();
   if(!v){say('Paste the key first, then tap Save.');return;}
   try{localStorage.setItem('ainv_gemini_key',v);localStorage.setItem('ainv_gemini_model',$('ainvModel').value);}catch(e){}
   $('ainvKey').value='';keyStatus();
   say('Key saved, on this device only. Now ask any question and I will answer online.');
 };
 $('ainvKeyDel').onclick=function(){
   try{localStorage.removeItem('ainv_gemini_key');}catch(e){}
   $('ainvKey').value='';keyStatus();say('Key deleted. Online AI is off; offline commands will keep working.');
 };
 if(!isAndroid){
   var minimized=false;
   $('ainvMin').onclick=function(){minimized=!minimized;$('ainvLog').style.display=minimized?'none':'';section.style.height=minimized?'auto':'min(580px,calc(100vh - 36px))';};
   $('ainvClose').onclick=function(){section.style.display='none';};
   var drag=null;
   $('ainvHead').addEventListener('mousedown',function(e){if(e.target.tagName==='BUTTON')return;var r=section.getBoundingClientRect();drag={x:e.clientX-r.left,y:e.clientY-r.top};});
   document.addEventListener('mousemove',function(e){if(!drag)return;section.style.left=Math.max(0,e.clientX-drag.x)+'px';section.style.top=Math.max(0,e.clientY-drag.y)+'px';section.style.right='auto';section.style.bottom='auto';});
   document.addEventListener('mouseup',function(){drag=null;});
 }
 Array.prototype.forEach.call(document.querySelectorAll('[data-ainv-lang]'),function(b){
   b.onclick=function(){setLang(b.getAttribute('data-ainv-lang'));};
 });
 Array.prototype.forEach.call(document.querySelectorAll('[data-ainv-theme]'),function(b){
   b.onclick=function(){setDisplay('ainv_theme',b.getAttribute('data-ainv-theme'));};
 });
 Array.prototype.forEach.call(document.querySelectorAll('[data-ainv-mode]'),function(b){
   b.onclick=function(){setDisplay('ainv_mode',b.getAttribute('data-ainv-mode'));};
 });
 Array.prototype.forEach.call(document.querySelectorAll('[data-ainv-font]'),function(b){
   b.onclick=function(){setDisplay('ainv_font',b.getAttribute('data-ainv-font'));};
 });
 Array.prototype.forEach.call(document.querySelectorAll('[data-ainv-theme]'),function(b){
   var oldClick=b.onclick;b.onclick=function(){var v=b.getAttribute('data-ainv-theme');
     if(v==='black')setDisplay('ainv_mode','dark');if(v==='light')setDisplay('ainv_mode','light');
     setDisplay('ainv_theme',v);};
 });
 [['data-ainv-fontcolor','ainv_fontcolor'],['data-ainv-accent','ainv_accent'],['data-ainv-bgcolor','ainv_bgcolor']].forEach(function(pair){
   Array.prototype.forEach.call(document.querySelectorAll('['+pair[0]+']'),function(b){
     b.onclick=function(){setDisplay(pair[1],b.getAttribute(pair[0]));};
   });
 });
 [['ainvFontColorCustom','ainv_fontcolor'],['ainvAccentCustom','ainv_accent'],['ainvBgCustom','ainv_bgcolor']].forEach(function(pair){
   var el=$(pair[0]);if(el)el.oninput=function(){setDisplay(pair[1],el.value);};
 });
 var pat=$('ainvPattern');if(pat)pat.onchange=function(){setDisplay('ainv_pattern',pat.checked?'on':'off');};
 var rst=$('ainvAppearanceReset');
 if(rst)rst.onclick=function(){['ainv_theme','ainv_mode','ainv_font','ainv_fontcolor','ainv_accent','ainv_bgcolor','ainv_pattern'].forEach(function(k){try{localStorage.removeItem(k);}catch(e){}});applyDisplay();};

 var upd=$('ainvCheckUpdate');
 if(upd)upd.onclick=function(){if(typeof window.checkUpdate==='function'){openPage('update');window.checkUpdate();}else openPage('update');};
 applyDisplay();
 keyStatus();renderLearned();applyLang(document.body);
 if(window.MutationObserver&&!window._ainvLangObs){
   var pending=false;
   window._ainvLangObs=new MutationObserver(function(){
     if(pending)return;pending=true;
     setTimeout(function(){pending=false;applyLang(document.body);},250);
   });
   window._ainvLangObs.observe(document.body,{childList:true,subtree:true});
 }
 var von=$('ainvVoiceOn'),vnm=$('ainvVoiceName');
 if(von){von.checked=voiceOn();von.onchange=function(){try{localStorage.setItem('ainv_voice_on',von.checked?'1':'0');}catch(e){}};}
 if(vnm){vnm.value=voiceName();vnm.onchange=function(){stopAllAudio();try{localStorage.setItem('ainv_voice_name',vnm.value);}catch(e){}};}
 var vpv=$('ainvVoicePreview');
 if(vpv)vpv.onclick=function(){speakNow('Hello Mussawar, I am AinV Ai. This is the selected voice.','voice-preview',function(on){vpv.textContent=on?'Stop voice':'Test voice';});};
 say('I am <b>AinV Ai</b>. Type or speak, I will get it done.');
}
function wireLogoMenu(){
 var logo=document.querySelector('header .brandLogo')||document.querySelector('.brandLogo');
 if(!logo||logo.getAttribute('data-ainv-menu'))return;
 logo.setAttribute('data-ainv-menu','1');
 logo.setAttribute('role','button');
 logo.setAttribute('aria-label','Open menu');
 logo.setAttribute('title','Menu');
 logo.style.cursor='pointer';
 logo.onclick=function(){
   if(isAndroid&&typeof window.openSidebar==='function'){window.openSidebar();return;}
   var nav=$('mainNav');
   if(nav){nav.style.display=(nav.style.display==='none')?'':'none';}
 };
}
function init(){buildUI();wireLogoMenu();}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',function(){setTimeout(init,80);});
else setTimeout(init,80);
window.AinVAi={handle:handle,openPage:openPage,_test:{norm:norm,askGemini:askGemini,learnedList:learnedList,learnedAnswer:learnedAnswer,geminiModel:geminiModel,extractVaultQuery:extractVaultQuery,vaultLookup:vaultLookup,isVaultPortalCommand:isVaultPortalCommand,vaultToPortal:vaultToPortal,parseSiteData:parseSiteData,isSiteDataAdd:isSiteDataAdd,addSiteDataFromChat:addSiteDataFromChat,vaultMatches:vaultMatches,classifyIntent:classifyIntent,parseControlTask:parseControlTask,savedBreakdownText:savedBreakdownText,entryAnswer:entryAnswer,entryUser:entryUser,entryPass:entryPass,ctx:CTX,spokenText:spokenText,cleanFinalText:cleanFinalText,showTyping:showTyping,hideTyping:hideTyping,isInterim:isInterim,voiceOn:voiceOn,voiceName:voiceName,geminiSpeak:geminiSpeak,speakNow:speakNow,stopAllAudio:stopAllAudio,playbackState:playbackState,VOICE_CHOICES:VOICE_CHOICES,startLive:startLive,stopLive:stopLive,liveMicErrorMsg:liveMicErrorMsg,liveFail:liveFail,liveState:function(){return {active:LIVE.active,setupDone:LIVE.setupDone,voice:LIVE.voice,model:LIVE_MODEL};},liveOnMessage:liveOnMessage,detectLang:detectLang,fmtDur:fmtDur,voiceBubble:voiceBubble,handleVoiceNote:handleVoiceNote,setLang:setLang,applyLang:applyLang,applyDisplay:applyDisplay,setDisplay:setDisplay,appearance:appearance,contrastRatio:contrastRatio,getLang:function(){return LANG;},translateText:translateText,resetFile:resetFile,resetEmailDraft:resetEmailDraft,resetNote:resetNote,resetApplyGuide:resetApplyGuide,resetBrandOf:resetBrandOf}};
})();
/* AinV Solution phone-laptop sync v1.5.12.51
   Same Wi-Fi only in v1: laptop serves /api/sync/* on LAN port 8765,
   pairing code shown on laptop, token stored hashed on laptop.
   Vault travels only as its AES-GCM envelope; PIN is entered on the
   receiving device to merge entries. Gemini key never syncs. */
(function(){
'use strict';
var SYNC_KEYS={sites:'ainview_nvr_sites_v1',vault:'netvora_site_vault_v1',
 devices:'netvora_saved',devices2:'netvora_devices',lastSite:'ainview_last_site_name',
 learned:'ainv_learned',memory:'netvora_memory',lang:'ainv_lang',voice:'ainv_voice_name',voiceOn:'ainv_voice_on',
 scan:'ainview_last_scan_v1',pair:'ainv_sync_pair',meta:'ainv_sync_meta'};
function parse(v,f){try{return JSON.parse(v)||f}catch(e){return f}}
function norm(s){return String(s||'').trim().toLowerCase().replace(/\s+/g,' ')}
function blank(v){return v===undefined||v===null||v===''}
function fillMerge(a,b,newerB){var out={},k;for(k in a)out[k]=a[k];
 for(k in b){if(blank(out[k])&&!blank(b[k]))out[k]=b[k];
  else if(newerB&&!blank(b[k])&&typeof b[k]!=='object')out[k]=b[k];}return out}
function entryId(e){return norm(e.serial)||norm(e.mac)||
 (norm(e.ip)+'|'+norm(e.nvr||e.recorder)+'|'+norm(e.channel))}
function mergeEntries(a,b,newerB){var map={},order=[];
 (a||[]).concat(b||[]).forEach(function(e,i){if(!e)return;var id=entryId(e);
  if(!map[id]){map[id]=e;order.push(id)}
  else map[id]=fillMerge(map[id],e,newerB&&i>=(a||[]).length)}); 
 return order.map(function(id){return map[id]})}
function mergeIdfs(a,b){var map={},order=[];
 (a||[]).concat(b||[]).forEach(function(x){if(!x)return;
  var id=norm(x.name)+'|'+norm(x.location);
  if(!map[id]){map[id]=x;order.push(id)}else map[id]=fillMerge(map[id],x,false)});
 return order.map(function(id){return map[id]})}
function mergeSites(a,b){var out={},keys={};
 [a||{},b||{}].forEach(function(src,si){Object.keys(src).forEach(function(name){
  var k=norm(name),rec=src[name]||{};
  if(!keys[k]){keys[k]=name;out[name]=JSON.parse(JSON.stringify(rec));return}
  var cur=out[keys[k]],newerB=String(rec.savedAt||'')>String(cur.savedAt||'');
  var merged=fillMerge(cur,rec,newerB);
  merged.entries=mergeEntries(cur.entries,rec.entries,newerB);
  merged.idfs=mergeIdfs(cur.idfs,rec.idfs);
  merged.savedAt=newerB?rec.savedAt:cur.savedAt;
  merged.name=cur.name||rec.name||keys[k];out[keys[k]]=merged})});
 return out}
function mergeDevices(a,b){return mergeEntries(a,b,false)}
function mergeLearned(a,b){var seen={},out=[];
 (a||[]).concat(b||[]).forEach(function(x){var k=norm(typeof x==='string'?x:(x&&x.q));
  if(k&&!seen[k]){seen[k]=1;out.push(x)}});return out}
function memTime(d){var m=String(d||'').match(/(\d{1,2})\/(\d{1,2})\/(\d{4})[^0-9]*(\d{1,2}):(\d{2})(?::(\d{2}))?\s*(AM|PM)?/i);if(m){var h=+m[4]%12;if(/pm/i.test(m[7]||''))h+=12;return new Date(+m[3],+m[2]-1,+m[1],h,+m[5],+(m[6]||0)).getTime()}var t=Date.parse(d||'');return isNaN(t)?null:t}
function memoryKey(m){return norm(m&&m.site)+'|'+norm(m&&m.notes)}
function dedupeMemory(list){var map={},order=[];
 (list||[]).forEach(function(m){if(!m||!norm(m.site))return;var k=memoryKey(m);
  if(!map[k]){map[k]=m;order.push(k)}
  else{var cur=memTime(map[k].date),nxt=memTime(m.date);
   if(nxt!==null&&(cur===null||nxt<cur))map[k]=m}});
 return order.map(function(k){return map[k]})}
function mergeMemory(a,b){return dedupeMemory((a||[]).concat(b||[]))}
function buildBundle(store){
 store=store||(typeof localStorage!=='undefined'?localStorage:null);
 function g(k){return store?store.getItem(k):null}
 return {format:'ainv-sync',v:1,exportedAt:new Date().toISOString(),
  sites:parse(g(SYNC_KEYS.sites),{}),
  vault:parse(g(SYNC_KEYS.vault),null),
  devices:mergeDevices(parse(g(SYNC_KEYS.devices),[]),parse(g(SYNC_KEYS.devices2),[])),
  learned:parse(g(SYNC_KEYS.learned),[]),
  memory:dedupeMemory(parse(g(SYNC_KEYS.memory),[])),
  settings:{lang:g(SYNC_KEYS.lang)||'',voice:g(SYNC_KEYS.voice)||'',
   voiceOn:g(SYNC_KEYS.voiceOn)||'',lastSite:g(SYNC_KEYS.lastSite)||''}}}
/* Pure merge of two bundles. Vault: newer envelope wins unless a PIN is
   supplied and window.NetvoraVault can decrypt both, then entries merge. */
async function mergeBundles(local,remote,pin){
 var out={format:'ainv-sync',v:1,exportedAt:new Date().toISOString(),
  sites:mergeSites(local.sites,remote.sites),
  devices:mergeDevices(local.devices,remote.devices),
  learned:mergeLearned(local.learned,remote.learned),
  memory:mergeMemory(local.memory,remote.memory),
  settings:fillMerge(local.settings||{},remote.settings||{},false),
  vault:null,vaultNote:''};
 var lv=local.vault,rv=remote.vault;
 if(!lv)out.vault=rv;else if(!rv)out.vault=lv;
 else if(JSON.stringify(lv)===JSON.stringify(rv))out.vault=lv;
 else if(pin&&typeof window!=='undefined'&&window.NetvoraVault){
  var a=await window.NetvoraVault.decryptJson(pin,lv);
  var b=await window.NetvoraVault.decryptJson(pin,rv);
  var entries=window.NetvoraVault.dedupeEntries(
   (a.entries||[]).concat(b.entries||[]));
  out.vault=await window.NetvoraVault.encryptJson(pin,{entries:entries},'netvora-vault');
  out.vaultNote='Vault entries merged: '+entries.length;
 }else{
  /* First sync safety: never overwrite either vault. Mobile entries
     typed on site must merge into laptop, not replace it. */
  out.vault=lv;
  out.vaultNote='Vaults differ; nothing overwritten. Enter Vault PIN and Sync again to merge all entries both ways.';
 }
 return out}
function applyBundle(bundle,store){
 store=store||localStorage;
 store.setItem(SYNC_KEYS.sites,JSON.stringify(bundle.sites||{}));
 store.setItem(SYNC_KEYS.devices,JSON.stringify(bundle.devices||[]));
 store.setItem(SYNC_KEYS.learned,JSON.stringify(bundle.learned||[]));
 store.setItem(SYNC_KEYS.memory,JSON.stringify(dedupeMemory(bundle.memory||[])));
 if(bundle.vault)store.setItem(SYNC_KEYS.vault,JSON.stringify(bundle.vault));
 var s=bundle.settings||{};
 if(s.lang)store.setItem(SYNC_KEYS.lang,s.lang);
 if(s.voice)store.setItem(SYNC_KEYS.voice,s.voice);
 if(s.voiceOn)store.setItem(SYNC_KEYS.voiceOn,s.voiceOn);
 if(s.lastSite)store.setItem(SYNC_KEYS.lastSite,s.lastSite);
 store.setItem(SYNC_KEYS.meta,JSON.stringify({lastSynced:new Date().toISOString()}));
 return {sites:Object.keys(bundle.sites||{}).length,
  devices:(bundle.devices||[]).length,vault:!!bundle.vault}}
var api={buildBundle:buildBundle,mergeBundles:mergeBundles,applyBundle:applyBundle,
 mergeSites:mergeSites,mergeDevices:mergeDevices,mergeMemory:mergeMemory,dedupeMemory:dedupeMemory,SYNC_KEYS:SYNC_KEYS};
if(typeof window!=='undefined')window.AinVSync=api;
if(typeof module!=='undefined'&&module.exports)module.exports=api;
if(typeof document==='undefined')return;
/* ---- UI ---- */
function el(id){return document.getElementById(id)}
function esc(s){return String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;')}
function status(m){var n=el('syncStatus');if(n)n.textContent=m}
function pair(){return parse(localStorage.getItem(SYNC_KEYS.pair),null)}
function lastSynced(){var m=parse(localStorage.getItem(SYNC_KEYS.meta),{});
 return m.lastSynced?('Last synced: '+new Date(m.lastSynced).toLocaleString()):'Not synced yet'}
function isLaptop(){return /127\.0\.0\.1|localhost/.test(location.hostname)}
async function jpost(url,body){var r=await fetch(url,{method:'POST',
 headers:{'Content-Type':'application/json'},body:JSON.stringify(body||{})});
 var d=await r.json().catch(function(){return{}});
 if(!r.ok)throw new Error(d.error||('HTTP '+r.status));return d}
async function laptopSync(pin){
 await jpost('/api/sync/push',{bundle:buildBundle()});
 var pulled=await jpost('/api/sync/pull',{});
 if(pulled.bundle){
  var merged=await mergeBundles(buildBundle(),pulled.bundle,pin);
  applyBundle(merged);
  await jpost('/api/sync/push',{bundle:merged});
  status('Synced. '+(merged.vaultNote||'')+' '+lastSynced());
 }else status('Laptop data ready. Now press Sync Now on phone (same Wi-Fi). '+lastSynced());
 renderSync()}
async function phoneSync(pin){
 var p=pair();if(!p||!p.ip||!p.token)throw new Error('Pair with laptop first.');
 var base='http://'+p.ip+':8765';
 var d=await jpost(base+'/api/sync/exchange',{token:p.token,bundle:buildBundle()});
 if(d.bundle){var merged=await mergeBundles(buildBundle(),d.bundle,pin);
  applyBundle(merged);
  await jpost(base+'/api/sync/exchange',{token:p.token,bundle:merged});
  status('Synced with laptop. '+(merged.vaultNote||'')+' '+lastSynced());
 }else status('Sent to laptop. Open AinV Solution on laptop and press Sync Now, then sync phone again.');
 renderSync()}
async function syncNow(){
 var pin=(el('syncPin')||{}).value||'';
 status('Syncing...');
 try{await (isLaptop()?laptopSync(pin):phoneSync(pin))}
 catch(e){status('Sync failed: '+e.message+' (phone and laptop must be on same Wi-Fi, laptop app open)')}
 if(el('syncPin'))el('syncPin').value=''}
async function pairStart(){
 try{var d=await jpost('/api/sync/pair-start',{});
  status('Pairing code: '+d.code+'  Laptop IP: '+d.ip+'  (valid 5 minutes). Enter both on phone.');
  var n=el('syncPairCode');if(n)n.textContent=d.code+'  ·  '+d.ip;
 }catch(e){status('Pairing failed: '+e.message)}}
async function pairPhone(){
 var ip=(el('syncIp')||{}).value.trim(),code=(el('syncCode')||{}).value.trim();
 try{var d=await jpost('http://'+ip+':8765/api/sync/pair',{code:code});
  localStorage.setItem(SYNC_KEYS.pair,JSON.stringify({ip:ip,token:d.token}));
  status('Paired with laptop '+ip+'. Now press Sync Now.');renderSync();
 }catch(e){status('Pairing failed: '+e.message)}}
function renderSync(){
 var n=el('syncLast');if(n)n.textContent=lastSynced()+
  (pair()&&pair().ip?(' · Paired laptop: '+pair().ip):'');
}
function buildSyncUI(){
 if(el('syncTab'))return;
 var sec=document.createElement('section');
 sec.id='syncTab';sec.className='tab';sec.style.display='none';
 sec.innerHTML='<h2>Sync Phone / Laptop</h2>'+
 '<p>Same Wi-Fi sync: sites, site notes, Site Vault (encrypted), IDF locations, saved devices and settings. '+
 'Passwords travel only inside the encrypted vault. Gemini key never syncs.</p>'+
 '<p id=syncLast></p><p id=syncStatus></p>'+
 (isLaptop()
  ?'<button class=btn onclick="AinVSyncUI.pairStart()">Show Pairing Code</button> '+
   '<b id=syncPairCode></b><br><br>'
  :'<input id=syncIp placeholder="Laptop IP e.g. 192.168.1.50"> '+
   '<input id=syncCode placeholder="Pairing code" inputmode=numeric> '+
   '<button class=btn onclick="AinVSyncUI.pairPhone()">Pair</button><br><br>')+
 '<input id=syncPin type=password placeholder="Vault PIN (only to merge vault entries)"> '+
 '<button class=btn onclick="AinVSyncUI.syncNow()">Sync Now</button>'+
 '<p>Auto-sync runs on open when paired and on the same Wi-Fi. Internet sync needs your own server or encrypted Drive file (later).</p>';
 document.body.appendChild(sec);
 var nav=el('mainNav')||el('sidebar');
 if(nav){var b=document.createElement('button');
  b.textContent='Sync';b.setAttribute('data-tab','syncTab');
  b.onclick=function(){
   document.querySelectorAll('section.tab').forEach(function(s){s.style.display='none';s.classList.remove('on')});
   sec.style.display='block';sec.classList.add('on');renderSync()};
  nav.appendChild(b)}
 renderSync();
 if(location.hash==='#sync')b&&b.click();
 /* auto-sync on open, quiet */
 setTimeout(function(){if(!isLaptop()&&pair())syncNow().catch(function(){});
  if(isLaptop())laptopSync('').catch(function(){})},4000);
 setInterval(function(){if(isLaptop())laptopSync('').catch(function(){})},60000);
}
window.AinVSyncUI={syncNow:syncNow,pairStart:pairStart,pairPhone:pairPhone};
if(document.readyState==='loading')
 document.addEventListener('DOMContentLoaded',function(){setTimeout(buildSyncUI,300)});
else setTimeout(buildSyncUI,300);
})();
'''


def network_info():
    """Enumerate local IPv4 interfaces (DHCP) for scanner auto-range."""
    import ipaddress, socket, subprocess, sys
    found = {}
    def add(name, ip, prefix=24, gateway=''):
        try:
            if not ip or ip.startswith('127.') or ip.startswith('169.254.'):
                return
            net = ipaddress.ip_network(ip + '/' + str(prefix), strict=False)
            hosts = list(net.hosts())
            start, end = str(hosts[0]), str(hosts[-1])
            if net.num_addresses > 1024:
                base = ip.rsplit('.', 1)[0]
                start, end = base + '.1', base + '.254'
            found[ip] = {'name': name or 'Interface', 'ip': ip, 'prefix': int(prefix),
                         'mask': str(net.netmask), 'network': str(net),
                         'gateway': gateway or str(hosts[0]), 'start': start, 'end': end}
        except Exception:
            pass
    try:
        if sys.platform.startswith('win'):
            out = subprocess.check_output(['ipconfig', '/all'], text=True, timeout=8, errors='ignore', creationflags=NO_WINDOW)
            name, ip, mask, gw = '', '', '', ''
            for line in out.splitlines():
                t = line.strip()
                if t and not line.startswith(' ') and ':' in t:
                    if ip: add(name, ip, ipaddress.ip_network('0.0.0.0/' + mask).prefixlen if mask else 24, gw)
                    name, ip, mask, gw = t.rstrip(':'), '', '', ''
                elif 'IPv4 Address' in t or 'IP Address' in t:
                    ip = t.split(':')[-1].strip().replace('(Preferred)', '').strip()
                elif 'Subnet Mask' in t:
                    mask = t.split(':')[-1].strip()
                elif 'Default Gateway' in t:
                    gw = t.split(':')[-1].strip()
            if ip: add(name, ip, ipaddress.ip_network('0.0.0.0/' + mask).prefixlen if mask else 24, gw)
        else:
            out = subprocess.check_output(['ip', '-o', '-4', 'addr', 'show'], text=True, timeout=8, errors='ignore')
            for line in out.splitlines():
                m = re.search(r'\d+: (\S+) inet ([0-9.]+)/(\d+)', line)
                if m: add(m.group(1), m.group(2), int(m.group(3)))
    except Exception:
        pass
    primary_ip = ''
    try:
        sk = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sk.connect(('8.8.8.8', 80)); primary_ip = sk.getsockname()[0]; sk.close()
    except Exception:
        pass
    if primary_ip and primary_ip not in found:
        add('Default', primary_ip, 24)
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            add('Local', info[4][0], 24)
    except Exception:
        pass
    def _rank(info):
        o = [int(x) for x in info['ip'].split('.')]
        if o[0] == 192 and o[1] == 168: return 0
        if o[0] == 10: return 1
        if o[0] == 172 and 16 <= o[1] <= 31: return 2
        if o[0] == 100 and 64 <= o[1] <= 127: return 9  # CGNAT/virtual last
        return 5
    nets = sorted(found.values(), key=_rank)
    primary = nets[0] if nets else None
    return {'interfaces': nets, 'primary': primary}
