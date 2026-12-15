#!/usr/bin/env python3
"""Netvora v2 - CCTV / network / ZK site assistant (laptop + mobile browser).
Run: python app.py  ->  laptop: http://127.0.0.1:8765
Mobile on same Wi-Fi: http://<laptop-IP>:8765
No external packages. Site data stays in site_ai.db next to this file.
Camera passwords are used only for the ONVIF request you start; never saved.
"""
import base64, hashlib, ipaddress, json, os, platform, re, socket, sqlite3
import subprocess, sys, urllib.request, uuid; from nvr_tools import discover_sadp_onvif, nvr_cameras, test_camera_login
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

BASE = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else os.path.dirname(os.path.abspath(__file__))
VERSION = "2.6.2"; EXTRA_JS = ""; ping_ms = lambda host: -1; traceroute_lines = lambda host: []; wake_on_lan = lambda mac, broadcast="": {"message": "Network tools module unavailable in this install; download the latest Netvora.exe."}
try:
    from net_tools import EXTRA_JS, ping_ms, traceroute_lines, wake_on_lan
except Exception:
    pass
DB = os.path.join(BASE, "site_ai.db")
UPDATE_URL = "https://raw.githubusercontent.com/mussawarhussainhydari/netvora/main/version.json"

def db():
    c = sqlite3.connect(DB); c.row_factory = sqlite3.Row
    c.executescript("""
    CREATE TABLE IF NOT EXISTS sites(id INTEGER PRIMARY KEY, name TEXT, location TEXT, notes TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS devices(id INTEGER PRIMARY KEY, site_id INTEGER, name TEXT, type TEXT, brand TEXT, model TEXT, ip TEXT, mac TEXT, location TEXT, status TEXT, notes TEXT, updated TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS faults(id INTEGER PRIMARY KEY, site_id INTEGER, device_id INTEGER, title TEXT, detail TEXT, solution TEXT, status TEXT DEFAULT 'open', created TEXT DEFAULT CURRENT_TIMESTAMP, closed TEXT);
    """)
    return c

def ping(ip):
    cmd = ["ping","-n","1","-w","500",str(ip)] if platform.system()=="Windows" else ["ping","-c","1","-W","1",str(ip)]
    try: return subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3).returncode == 0
    except Exception: return False

def port_open(ip, port):
    try:
        with socket.create_connection((str(ip), port), timeout=0.6): return True
    except Exception: return False

def arp_table():
    """IP -> MAC from the OS ARP cache (filled by the ping sweep)."""
    out = {}
    try:
        txt = subprocess.run(["arp","-a"], capture_output=True, text=True, timeout=5).stdout
        for ip, mac in re.findall(r"(\d+\.\d+\.\d+\.\d+)\s+([0-9a-fA-F]{2}(?:[-:][0-9a-fA-F]{2}){5})", txt):
            out[ip] = mac.replace("-", ":").upper()
    except Exception: pass
    return out

def guess_type(ports, hostname=""):
    h = (hostname or "").lower()
    if 4370 in ports: return "ZK attendance/access"
    # Hostname pehle: mobile/laptop/router ko sirf web/RTSP port ki wajah se camera na kahen
    if any(k in h for k in ("iphone","android","galaxy","redmi","vivo","oppo","realme","huawei","honor","poco","samsung","benco","infinix","tecno","xiaomi","oneplus","pixel","-a26","-a10s","oneplus","-a26","sm-")): return "Mobile"
    if any(k in h for k in ("laptop","desktop","macbook","windows","-pc","pc-","thinkpad","latitude","inspiron")): return "Laptop/PC"
    if any(k in h for k in ("router","gateway","etisalat","archer","tplink","tp-link","hub","ont","modem")): return "Router"
    if any(k in h for k in ("camera","ipc","cam","nvr","dvr","hikvision","dahua","uniview","unv","imou","ezviz","tapo","v380")): return "Camera/NVR"
    if 554 in ports or 37777 in ports or 34567 in ports: return "Camera/NVR"
    if 8000 in ports and (80 in ports or 554 in ports): return "Camera/NVR (possible)"
    if 161 in ports: return "Switch/network"
    if 445 in ports or 22 in ports or 3389 in ports: return "Laptop/PC (possible)"
    if 80 in ports or 443 in ports: return "Web device"
    return "Unknown device"

def scan_hosts(hosts):
    if len(hosts) > 1024:
        raise ValueError("Scan range too large. Zyada se zyada 1024 IPs rakhein.")
    def check(ip):
        if not ping(ip): return None
        ports = [p for p in (80,443,554,8000,37777,4370,161,22,23,34567,445,3389,8899) if port_open(ip,p)]
        try: host = socket.gethostbyaddr(str(ip))[0]
        except Exception: host = ""
        return {"ip":str(ip),"hostname":host,"open_ports":ports,"type":guess_type(ports, host),
                "mac":"","model":"","serial":"","status":"online"}
    with ThreadPoolExecutor(max_workers=64) as ex:
        devices = [r for r in ex.map(check, hosts) if r]
    macs = arp_table()
    for d in devices: d["mac"] = macs.get(d["ip"],"")
    used = {d["ip"] for d in devices}
    free = [str(h) for h in hosts if str(h) not in used]
    return {"devices":devices,"free_ips":free,"used_count":len(devices),"free_count":len(free)}

def scan(cidr):
    net = ipaddress.ip_network(cidr, strict=False)
    return scan_hosts(list(net.hosts()))

def scan_range(start, end):
    a = ipaddress.ip_address(start); b = ipaddress.ip_address(end)
    if int(b) < int(a): raise ValueError("End IP, Start IP se chhoti hai.")
    return scan_hosts([ipaddress.ip_address(i) for i in range(int(a), int(b)+1)])

# ---------- ONVIF (device info + IP change, credentials never stored) ----------
def _wsse(user, password):
    nonce = os.urandom(16)
    created = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    digest = base64.b64encode(hashlib.sha1(nonce + created.encode() + password.encode()).digest()).decode()
    return ("<Security xmlns='http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd'>"
            "<UsernameToken><Username>%s</Username>"
            "<Password Type='http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-username-token-profile-1.0#PasswordDigest'>%s</Password>"
            "<Nonce>%s</Nonce><Created xmlns='http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-utility-1.0.xsd'>%s</Created>"
            "</UsernameToken></Security>") % (user, digest, base64.b64encode(nonce).decode(), created)

def onvif_call(ip, body, user="", password=""):
    soap = ("<?xml version='1.0' encoding='utf-8'?>"
            "<Envelope xmlns='http://www.w3.org/2003/05/soap-envelope' "
            "xmlns:tds='http://www.onvif.org/ver10/device/wsdl' xmlns:tt='http://www.onvif.org/ver10/schema'>"
            "<Header>%s</Header><Body>%s</Body></Envelope>") % (_wsse(user,password) if user else "", body)
    last = None
    for path in ("/onvif/device_service", "/onvif/Device", "/onvif/device"):
        try:
            req = urllib.request.Request("http://%s%s" % (ip, path), data=soap.encode(),
                                         headers={"Content-Type":"application/soap+xml; charset=utf-8"})
            with urllib.request.urlopen(req, timeout=6) as r:
                return r.read().decode("utf-8","ignore")
        except Exception as e: last = e
    raise RuntimeError("ONVIF jawab nahi mila (%s). Camera ONVIF on hai? Username/password sahi hai?" % last)

def _tag(xml, name):
    m = re.search(r"<[^:>]*:?%s[^>]*>([^<]+)</" % name, xml)
    return m.group(1).strip() if m else ""

def onvif_info(ip, user, password):
    xml = onvif_call(ip, "<tds:GetDeviceInformation/>", user, password)
    return {"manufacturer":_tag(xml,"Manufacturer"),"model":_tag(xml,"Model"),
            "firmware":_tag(xml,"FirmwareVersion"),"serial":_tag(xml,"SerialNumber"),
            "hardware":_tag(xml,"HardwareId")}

def onvif_set_ip(ip, user, password, new_ip, mask, gateway):
    # find interface token first
    xml = onvif_call(ip, "<tds:GetNetworkInterfaces/>", user, password)
    m = re.search(r'token="([^"]+)"', xml)
    token = m.group(1) if m else "eth0"
    prefix = ipaddress.ip_network("0.0.0.0/%s" % mask).prefixlen if "." in mask else int(mask)
    body = ("<tds:SetNetworkInterfaces><tds:InterfaceToken>%s</tds:InterfaceToken>"
            "<tds:NetworkInterface><tt:Enabled>true</tt:Enabled><tt:IPv4><tt:Enabled>true</tt:Enabled>"
            "<tt:Manual><tt:Address>%s</tt:Address><tt:PrefixLength>%d</tt:PrefixLength></tt:Manual>"
            "<tt:DHCP>false</tt:DHCP></tt:IPv4></tds:NetworkInterface></tds:SetNetworkInterfaces>"
            ) % (token, new_ip, prefix)
    onvif_call(ip, body, user, password)
    if gateway:
        onvif_call(new_ip, "<tds:SetNetworkDefaultGateway><tds:IPv4Address>%s</tds:IPv4Address></tds:SetNetworkDefaultGateway>" % gateway, user, password)
    return {"ok":True,"new_ip":new_ip,"note":"Camera naye IP par restart ho sakta hai. 1 minute baad dobara scan karein."}

def check_update():
    try:
        with urllib.request.urlopen(UPDATE_URL, timeout=8) as r:
            remote = json.loads(r.read().decode())
    except Exception as e:
        return {"current":VERSION,"error":"Update server tak nahi pohncha (internet check karein): %s" % e}
    return {"current":VERSION,"latest":remote.get("version",""),
            "update_available": tuple(int(x) for x in remote.get("version","0").split(".") if x.isdigit()) > tuple(int(x) for x in VERSION.split(".")),
            "download_url":remote.get("download_url",""),"apk_url":remote.get("apk_url",""),"exe_url":remote.get("exe_url",""),"notes":remote.get("notes","")}

def apply_update():
    info = check_update()
    if not info.get("update_available"): return {"ok":False,"error":"Koi naya update nahi hai."}
    url = info["download_url"]
    if not url.startswith("https://raw.githubusercontent.com/mussawarhussainhydari/netvora/"):
        return {"ok":False,"error":"Update link mehfooz nahi laga, roka gaya."}
    with urllib.request.urlopen(url, timeout=20) as r: code = r.read()
    compile(code.decode(), "app.py", "exec")  # syntax check before replacing
    me = os.path.join(BASE, "app.py")
    if os.path.exists(me):
        with open(me + ".backup", "wb") as f: f.write(open(me,"rb").read())
    with open(me, "wb") as f: f.write(code)
    return {"ok":True,"note":"Update ho gaya. Netvora band kar ke dobara Netvora.bat chalain. Site data mehfooz hai."}

HTML = r"""<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>
<title>Netvora</title>
<style>
body{font-family:Arial,sans-serif;margin:0;background:#eef2f7;color:#17202a}
header{background:#123c69;color:#fff;padding:18px}header h1{margin:0}header p{margin:4px 0;opacity:.85}
nav{display:flex;flex-wrap:wrap;gap:6px;padding:10px;background:#dbe6f3;position:sticky;top:0}
nav button{background:#fff;color:#123c69}nav button.on{background:#1677ff;color:#fff}
section{background:#fff;margin:14px;padding:16px;border-radius:14px;box-shadow:0 2px 8px #0001}
input,select,textarea{padding:10px;margin:4px;border:1px solid #bbb;border-radius:8px;max-width:92%}
button{padding:10px 16px;border:0;border-radius:8px;background:#1677ff;color:#fff;cursor:pointer}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:12px}
.card{border:1px solid #d5dee9;border-radius:12px;padding:12px}.card h3{margin:0 0 6px}
.row{display:flex;justify-content:space-between;border-bottom:1px solid #eef;padding:4px 0;font-size:14px}
.row b{color:#456}.free{display:flex;flex-wrap:wrap;gap:6px}.free span{background:#e7f6ec;border:1px solid #bfe3cc;padding:4px 8px;border-radius:8px;font-size:13px}
.stat{display:inline-block;background:#123c69;color:#fff;border-radius:12px;padding:14px 18px;margin:6px;text-align:center}
.stat b{font-size:26px;display:block}.msg{font-weight:bold}
</style>
<header><h1>Netvora</h1><p>CCTV &bull; Network &bull; ZK Attendance / Access &bull; Version 2.6.2</p>
<button onclick=checkUpdate()>Check Update</button> <button id=updBtn style=display:none onclick=applyUpdate()>Update Now</button>
<span id=updmsg></span></header>
<nav>
<button class=on onclick="tab('home',this)">Home</button>
<button onclick="tab('scanTab',this)">Device Management</button>
<button onclick="tab('batchTab',this)">Batch IP Plan</button>
<button onclick="tab('siteTab',this)">Site Memory</button>
<button onclick="tab('calcTab',this)">Calculator</button><button onclick="tab('nvrTab',this)">NVR Camera Passwords</button><button onclick="tab('resetTab',this)">Device Reset</button>
</nav>

<section id=home class=tab><h2>Home Dashboard</h2>
<div id=stats><span class=stat><b>-</b>Devices</span></div>
<p>Pehle <b>Device Management</b> mein network scan karein, phir yahan total devices, cameras/NVR, ZK aur free IPs nazar aayengi.</p>
<p>Mobile se link: mobile ko same Wi-Fi par rakhein aur browser mein laptop ka IP <b>:8765</b> ke saath kholein, maslan <b>http://192.168.1.50:8765</b></p></section>

<section id=scanTab class=tab style=display:none><h2>Device Management</h2>
Start IP <input id=sip value='192.168.1.1'> End IP <input id=eip value='192.168.1.254'><button onclick=doScanRange()>Scan Range</button><br>
Ya poora network: <input id=cidr value='192.168.1.0/24'><button onclick=doScan()>Scan Network</button> <span class=msg id=scanmsg>Ready</span><br>
<input id=search placeholder='Search IP / MAC / Serial / Model / Device' oninput=render() style='width:92%'>
<div class=card><h3>SADP / ONVIF Discovery</h3><p class=muted>Experimental: sends Hikvision SADP (UDP 37020) and ONVIF WS-Discovery (UDP 3702) multicast probes and lists responding devices with model, serial, MAC, IP and firmware when returned. Allow Netvora through Windows Firewall on Private network. Test on site; some networks block multicast.</p><button class=btn onclick='discoverDevices()'>Discover SADP / ONVIF Devices</button><div id=discoveryOut></div></div><div id=scanOut></div><h3>Free IPs</h3><div class=free id=freeout></div></section>

<section id=batchTab class=tab style=display:none><h2>Batch IP Plan</h2>
<p>Camera IPs ka plan banain (maslan 32 cameras ke liye .101 se .132), phir CSV download kar ke site par use karein.</p>
Start IP <input id=bstart value='192.168.1.101'> Count <input id=bcount type=number value=32>
Name prefix <input id=bname value='CAM-'><button onclick=batch()>Plan Banao</button>
<button onclick=batchCsv()>CSV Download</button><div id=batchout></div></section>

<section id=siteTab class=tab style=display:none><h2>Site Memory</h2>
<input id=sname placeholder='Site name'><input id=sloc placeholder='Location'><button onclick=addSite()>Save Site</button> <span class=msg id=smsg></span>
<h3>Fault Note</h3><input id=ftitle placeholder='Fault (maslan CAM-12 offline)' style='width:60%'>
<input id=fsol placeholder='Solution' style='width:60%'><button onclick=addFault()>Save Fault</button>
<button onclick=loadAll()>Refresh</button><div id=all></div></section>

<section id=calcTab class=tab style=display:none><h2>Bandwidth, Storage &amp; PoE Calculator</h2>
Cameras <input id=cams type=number value=12> Mbps each <input id=mbps type=number value=3>
Days <input id=days type=number value=15> Watts/camera <input id=watts type=number value=12>
<button onclick=calc()>Calculate</button><p id=calcout></p><div class=card><h3>Bandwidth Calculator</h3>Device <select id=bwType><option>IPC</option><option>NVR</option><option>DVR</option></select> Channels <input id=bwCh type=number value=16> Resolution <select id=bwRes><option value=1>720p</option><option value=2 selected>1080p</option><option value=3>3MP</option><option value=4>4MP</option><option value=5>5MP</option><option value=8>4K</option></select> FPS <input id=bwFps type=number value=25> Encoding <select id=bwEnc><option value=1>H.265</option><option value=1.8>H.264</option></select><button onclick=calcBandwidth()>Calculate</button><p id=bwOut></p></div><div class=card><h3>Disk Calculator</h3>Mode <select id=diskMode><option value=space>Recording Space</option><option value=time>Recording Time</option></select> Resolution <select id=diskRes><option value=1>720p</option><option value=2 selected>1080p</option><option value=4>4MP</option><option value=8>4K</option></select> Encoding <select id=diskEnc><option value=1>H.265</option><option value=1.8>H.264</option></select> FPS <input id=diskFps type=number value=25> Cameras <input id=diskCams type=number value=16> Days <input id=diskDays type=number value=30> HDD GB <input id=diskHdd type=number value=4000> Bitrate Mbps (0=auto) <input id=diskBitrate type=number value=0><button onclick=calcDisk()>Calculate</button><p id=diskOut></p></div><div class=card><h3>Focal Length Calculator</h3>Sensor <select id=focalSensor><option value=3.6>1/4 inch</option><option value=4.8 selected>1/3 inch</option><option value=5.6>1/2.8 inch</option><option value=5.9>1/2.7 inch</option><option value=6.4>1/2 inch</option><option value=7.2>1/1.8 inch</option></select> Object distance (m) <input id=focalDist type=number value=10> Object/scene width (m) <input id=focalWidth type=number value=5><button onclick=calcFocal()>Calculate</button><p id=focalOut></p></div><div class=card><h3>NVR Channel Calculator</h3>NVR number <input id=nvrNum type=number value=1> IPC number <input id=nvrIpc type=number value=16> Main Mbps <input id=nvrMain type=number value=4> Sub Mbps <input id=nvrSub type=number value=1><button onclick=calcNvrChannels()>Calculate</button><p id=nvrChOut></p></div><div class=card><h3>PoE Calculator</h3>Cameras <input id=poeCams type=number value=16> Watts/camera <input id=poeWatts type=number value=12> Switch budget W <input id=poeBudget type=number value=250><button onclick=calcPoe()>Calculate</button><p id=poeOut></p></div></section>

<section id=nvrTab class=tab style=display:none><h2>NVR Camera Passwords</h2><p>Enter NVR admin details here only. Credentials are not saved, logged or uploaded; password field is cleared after connecting. Password is shown only if the NVR official API returns it in plaintext (Hikvision may). Dahua/UNV: Password not exposed by this NVR. No brute-force, decrypt, exploit or bypass.</p>IP <input id=nvrIp placeholder='192.168.1.100'> Brand <select id=nvrBrand><option>Hikvision</option><option>Dahua</option><option>UNV</option><option>Other</option></select> Port <input id=nvrPort type=number value=80> Username <input id=nvrUser value=admin> Password <input id=nvrPass type=password><button onclick=loadNvrCameras()>Connect and List Cameras</button><button onclick=clearNvr()>Clear</button><p id=nvrStatus></p><div id=nvrResults></div><h3>IP change / re-add guidance</h3><p>Note channel, camera IP, username and known password. Change camera IP in manufacturer tool or camera web page, then in NVR delete offline channel and re-add with new IP, same username/password, protocol and port. Test login before saving.</p></section><section id=resetTab class=tab style=display:none><h2>Device Reset Assistant</h2><p>Official reset only. Netvora does not generate reset keys, crack passwords or bypass security.</p>Brand <select id=resetBrand><option>Hikvision</option><option>Dahua</option><option>UNV</option><option>Other</option></select> Device IP <input id=resetIp> Model <input id=resetModel> Serial <input id=resetSerial> MAC <input id=resetMac> Site/customer <input id=resetSite> Contact email <input id=resetEmail><button onclick=generateResetRequest()>Generate Reset Request</button><h3>XML request (.xml)</h3><textarea id=resetXml rows=10 style='width:95%'></textarea><button onclick=copyResetText('resetXml')>Copy XML</button><h3>Text request (.txt)</h3><textarea id=resetTxt rows=10 style='width:95%'></textarea><button onclick=copyResetText('resetTxt')>Copy Text</button><h3>Official steps</h3><p>Hikvision: SADP/HiTools select device, Forgot Password, export XML, email supplier/manufacturer with site proof, receive key/code, apply in SADP/HiTools, set new password.</p><p>Dahua IPC: ConfigTool/DMSS QR or Forgot Password, scan QR, email supplier/manufacturer with XML/details, receive code, apply in official tool. Dahua NVR: mainly local GUI Forgot Password flow / supplier support.</p><p>UNV: EZTools, QR/email or official form, or physical reset button if model supports it; apply received code in EZTools.</p><p>Other: supplier/manufacturer official support with serial/MAC/site proof.</p>Received reset key/code (reference only, not saved) <input id=resetKey style='width:60%'><button onclick=clearReset()>Clear Key and Request</button><p>If admin password is known, factory reset only via official device login/API with confirmation.</p></section><script>
let DEV=[],FREE=[];
async function j(u,o){let r=await fetch(u,o);return r.json()}
function esc(x){return String(x??'').replace(/[&<>\"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]))}
function tab(id,btn){if(id==='resetTab'&&typeof populateResetDevices==='function')populateResetDevices();document.querySelectorAll('.tab').forEach(x=>x.style.display='none');document.getElementById(id).style.display='block';
document.querySelectorAll('nav button').forEach(b=>b.classList.remove('on'));btn.classList.add('on');if(id=='siteTab')loadAll()}
async function checkUpdate(){updmsg.textContent='Checking...';let d=await j('/api/update/check');
if(d.error){updmsg.textContent=d.error;return}
updmsg.textContent=d.update_available?('Update available: v'+d.latest+' (current v'+d.current+')'):('Aap latest version v'+d.current+' par hain ✓');
updBtn.style.display=d.update_available?'inline-block':'none'}
async function applyUpdate(){if(!confirm('Update install karun? Site data mehfooz rahega.'))return;
let d=await j('/api/update/apply',{method:'POST'});updmsg.textContent=d.note||d.error||'Done'}
async function doScanRange(){scanmsg.textContent='Scanning range, please wait...';let d=await j('/api/scan?start='+encodeURIComponent(sip.value)+'&end='+encodeURIComponent(eip.value));
if(d.error){scanmsg.textContent=d.error;return}DEV=d.devices;FREE=d.free_ips;
scanmsg.textContent=d.used_count+' devices online, '+d.free_count+' IPs free';render();stats()}
async function doScan(){scanmsg.textContent='Scanning, please wait...';let d=await j('/api/scan?cidr='+encodeURIComponent(cidr.value));
if(d.error){scanmsg.textContent=d.error;return}DEV=d.devices;FREE=d.free_ips;
scanmsg.textContent=d.used_count+' devices online, '+d.free_count+' IPs free';render();stats()}
function stats(){let cam=DEV.filter(d=>d.type.includes('Camera')).length,zk=DEV.filter(d=>d.type.includes('ZK')).length;
document.getElementById('stats').innerHTML=
`<span class=stat><b>${DEV.length}</b>Devices</span><span class=stat><b>${cam}</b>Camera/NVR</span>`+
`<span class=stat><b>${zk}</b>ZK</span><span class=stat><b>${FREE.length}</b>Free IPs</span>`}
function render(){let q=search.value.toLowerCase();
let list=DEV.filter(d=>JSON.stringify(d).toLowerCase().includes(q));
scanout.innerHTML='<div class=cards>'+list.map(d=>`<div class=card><h3>${esc(d.hostname||d.type)}</h3>
<div class=row><b>IP Address</b><span>${esc(d.ip)}</span></div>
<div class=row><b>Device Type</b><span>${esc(d.type)}</span></div>
<div class=row><b>MAC Address</b><span>${esc(d.mac||'-')}</span></div>
<div class=row><b>Model</b><span id='m-${d.ip}'>${esc(d.model||'-')}</span></div>
<div class=row><b>Serial</b><span id='s-${d.ip}'>${esc(d.serial||'-')}</span></div>
<div class=row><b>Open Ports</b><span>${esc(d.open_ports.join(', ')||'-')}</span></div>
<div class=row><b>Status</b><span style='color:green;font-weight:bold'>Online</span></div>
<p><button onclick="onvifInfo('${d.ip}')">ONVIF Details</button>
<button onclick="editIp('${d.ip}')">Edit IP</button>
<button onclick="saveDevice('${d.ip}')">Site Mein Save</button></p></div>`).join('')+'</div>';
freeout.innerHTML=FREE.map(ip=>`<span>${ip}</span>`).join('')}
async function creds(){let u=prompt('Camera username (save nahi hoga):','admin');if(u===null)return null;
let p=prompt('Camera password (save nahi hoga):');if(p===null)return null;return{username:u,password:p}}
async function onvifInfo(ip){let c=await creds();if(!c)return;scanmsg.textContent='ONVIF details le rahi hun...';
let d=await j('/api/onvif/info',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({ip,...c})});
if(d.error){alert(d.error);return}
let dev=DEV.find(x=>x.ip==ip);dev.model=(d.manufacturer+' '+d.model).trim();dev.serial=d.serial;render();
scanmsg.textContent=ip+': '+dev.model+' | Serial '+d.serial+' | Firmware '+d.firmware}
async function editIp(ip){let c=await creds();if(!c)return;
let nip=prompt('Nayi IP likhein (free IPs mein se):');if(!nip)return;
if(FREE.length&&!FREE.includes(nip)&&!confirm(nip+' free list mein nahi hai. Phir bhi change karun?'))return;
let gw=prompt('Gateway IP:','192.168.1.1');let mask=prompt('Subnet mask:','255.255.255.0');
if(!confirm(ip+' ko '+nip+' kar dun? Camera restart ho sakta hai.'))return;
scanmsg.textContent='IP change kar rahi hun...';
let d=await j('/api/onvif/set-ip',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({ip,new_ip:nip,gateway:gw,mask,...c})});
alert(d.note||d.error||'Done');scanmsg.textContent=d.note||d.error}
async function saveDevice(ip){let d=DEV.find(x=>x.ip==ip);try{let all=await j('/api/all');if((all.devices||[]).some(x=>x.ip===ip)){scanmsg.textContent=ip+' already saved in Site Memory (duplicate prevented)';return;}}catch(e){}
let r=await j('/api/devices',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({name:d.hostname,type:d.type,model:d.model,ip:d.ip,mac:d.mac,status:'online',notes:'Serial: '+(d.serial||'')})});
scanmsg.textContent=r.ok?ip+' site memory mein save ho gaya ✓':'Save error'}
let PLAN=[];
function batch(){let parts=bstart.value.split('.').map(Number);PLAN=[];
for(let i=0;i<Number(bcount.value);i++){let ip=parts.slice(0,3).join('.')+'.'+(parts[3]+i);
PLAN.push({name:bname.value+(i+1),ip})} 
batchout.innerHTML='<table>'+PLAN.map(p=>`<tr><td>${esc(p.name)}</td><td>${p.ip}</td></tr>`).join('')+'</table>'}
function batchCsv(){if(!PLAN.length)batch();let csv='Name,IP\n'+PLAN.map(p=>p.name+','+p.ip).join('\n');
let a=document.createElement('a');a.href=URL.createObjectURL(new Blob([csv],{type:'text/csv'}));a.download='netvora-ip-plan.csv';a.click()}
async function addSite(){let d=await j('/api/sites',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({name:sname.value,location:sloc.value})});smsg.textContent=d.ok?'Site saved ✓':'Error';loadAll()}
async function addFault(){let d=await j('/api/faults',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({title:ftitle.value,solution:fsol.value})});smsg.textContent=d.ok?'Fault saved ✓':'Error';loadAll()}
async function loadAll(){let d=await j('/api/all');
all.innerHTML='<h3>Sites</h3>'+d.sites.map(s=>`<p><b>${esc(s.name)}</b> - ${esc(s.location||'')}</p>`).join('')+
'<h3>Saved Devices</h3>'+d.devices.map(x=>`<p>${esc(x.ip)} | ${esc(x.type||'')} | ${esc(x.model||'')} | ${esc(x.mac||'')}</p>`).join('')+
'<h3>Faults</h3>'+d.faults.map(f=>`<p><b>${esc(f.title)}</b> - ${esc(f.solution||'')} (${esc(f.status)})</p>`).join('')}
function $(i){return document.getElementById(i);}async function api(u,b){return j(u,b?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)}:undefined);}let nvrCams=[];let nvrBrand=''; async function discoverDevices(){$('discoveryOut').innerHTML='<p class=muted>Sending SADP and ONVIF discovery probes...</p>';try{let r=await api('/api/discover');discoveryDevices=r.devices||[];let h='<p class=muted>'+esc(r.message||'')+'</p>';(r.devices||[]).forEach(d=>{h+=`<div class=item><b>${esc(d.source)} - ${esc(d.ip)}</b><div class=muted>Model: ${esc(d.model||'Unknown')}</div><div class=muted>Serial: ${esc(d.serial||'')}</div><div class=muted>MAC: ${esc(d.mac||'')}</div><div class=muted>Firmware: ${esc(d.firmware||'')}</div><div class=muted>Activation: ${esc(d.activation||'')}</div></div>`});$('discoveryOut').innerHTML=h;}catch(e){$('discoveryOut').innerHTML='<p class=muted>Discovery failed: '+esc(e.message)+'</p>';}} async function loadNvrCameras(){let ip=$('nvrIp').value.trim(),brand=$('nvrBrand').value,user=$('nvrUser').value.trim(),pass=$('nvrPass').value,port=+$('nvrPort').value||80;if(!ip||!user||!pass){$('nvrOut').innerHTML='<p class=muted>Enter NVR IP, username and admin password.</p>';return;}nvrBrand=brand;$('nvrOut').innerHTML='<p class=muted>Connecting to the NVR using its official API...</p>';try{let r=await api('/api/nvr/cameras',{brand,ip,port,user,password:pass});nvrCams=r.cameras||[];let h='<p class=muted>'+esc(r.message||'')+'</p>';nvrCams.forEach((c,i)=>{h+=`<div class=item><b>Channel ${esc(c.channel||i+1)} - ${esc(c.ip||'')}</b><div class=muted>Username: ${esc(c.username||'')}</div><div class=muted>Password: ${c.exposed?esc(c.password||''):'Password not exposed by this NVR'}</div>${c.ip?`<button class='btn small' onclick='testCam(${i})'>Test Camera Login</button>`:''}<div class=muted id=nvrTest${i}></div></div>`});$('nvrOut').innerHTML=h;}catch(e){$('nvrOut').innerHTML='<p class=muted>Failed: '+esc(e.message)+'</p>';}$('nvrPass').value='';} function clearNvr(){$('nvrPass').value='';nvrCams=[];$('nvrOut').innerHTML='<p class=muted>Cleared. Credentials were not saved.</p>';} async function testCam(i){let c=nvrCams[i];if(!c)return;let el=$('nvrTest'+i);if(!c.exposed||!c.password){el.textContent='Password not exposed by this NVR, so a retrieved-password login test is not possible. Use the known camera password on the camera web page.';return;}el.textContent='Testing camera login...';try{let r=await api('/api/nvr/test',{brand:nvrBrand,ip:c.ip,port:c.port||80,user:c.username||'admin',password:c.password});el.textContent=(r.ok?'Login OK: ':'Login failed: ')+r.message;}catch(e){el.textContent='Login failed: '+e.message;}} function xesc(s){return String(s||'').split('&').join('&amp;').split('<').join('&lt;').split('>').join('&gt;');} let resetDeviceOptions=[];let discoveryDevices=[];function setResetStatus(msg,ok){let s=$('resetStatus');if(s)s.innerHTML='<span style=color:'+(ok?'#4ade80':'#f87171')+'>'+esc(msg)+'</span>';}function inferResetBrand(text){let t=String(text||'').toLowerCase();if(t.indexOf('hik')>=0||t.indexOf('ezviz')>=0)return 'Hikvision';if(t.indexOf('dahua')>=0||t.indexOf('imou')>=0)return 'Dahua';if(t.indexOf('uniview')>=0||t.indexOf('unv')>=0)return 'UNV';return '';}function resetTextField(text,label){let t=String(text||'');let i=t.toLowerCase().indexOf(label);if(i<0)return '';let rest=t.slice(i+label.length);while(rest.length&&(rest.charAt(0)===':'||rest.charAt(0)==='='||rest.charAt(0)===' '))rest=rest.slice(1);let end=rest.length;[';',','].forEach(function(sep){let k=rest.indexOf(sep);if(k>=0&&k<end)end=k;});return rest.slice(0,end).trim();}function fillResetFromDevice(d,source){if(!d)return;$('resetIp').value=d.ip||'';$('resetModel').value=d.model||'';$('resetSerial').value=d.serial||'';if(d.mac)$('resetMac').value=d.mac;$('resetBrand').value=inferResetBrand(d.brandText||d.label||'');let missing=[];if(!$('resetBrand').value)missing.push('Brand');if(!$('resetIp').value.trim())missing.push('Device IP');if(!$('resetModel').value.trim())missing.push('Model');if(!$('resetSerial').value.trim())missing.push('Serial number');setResetStatus('Auto-filled from '+source+': '+d.label+(missing.length?'. Still required: '+missing.join(', ')+'.':'. All required fields are filled.'),!missing.length);}async function populateResetDevices(){let saved=[];try{let d=await j('/api/all');saved=d.devices||[];}catch(e){}resetDeviceOptions=[];(discoveryDevices||[]).forEach(function(d){resetDeviceOptions.push({label:'Discovered: '+(d.model||d.source||'Device')+' - '+(d.ip||''),ip:d.ip||'',model:d.model||'',serial:d.serial||'',mac:d.mac||'',brandText:(d.brand||'')+' '+(d.source||'')+' '+(d.model||'')});});(DEV||[]).forEach(function(d){resetDeviceOptions.push({label:'Scanned: '+(d.type||'Device')+' - '+d.ip,ip:d.ip||'',model:d.model||'',serial:d.serial||'',mac:d.mac||'',brandText:(d.hostname||'')+' '+(d.type||'')+' '+(d.model||'')});});saved.forEach(function(d){resetDeviceOptions.push({label:'Saved: '+(d.name||d.ip)+' - '+d.ip,ip:d.ip||'',model:d.model||'',serial:resetTextField(d.notes||'','serial'),mac:d.mac||'',brandText:(d.brand||'')+' '+(d.type||'')+' '+(d.name||'')+' '+(d.notes||'')});});let sel=$('resetDevicePick');if(!sel)return;let current=sel.value;let html='<option value=>Select saved / scanned device (optional)</option>';resetDeviceOptions.forEach(function(d,i){html+='<option value='+i+'>'+esc(d.label)+'</option>';});sel.innerHTML=html;if(current!==''&&resetDeviceOptions[Number(current)])sel.value=current;if(!$('resetIp').value.trim()&&resetDeviceOptions.length){sel.value='0';fillResetFromDevice(resetDeviceOptions[0],'your devices');}}function applyResetDevicePick(){let i=$('resetDevicePick').value;if(i==='')return;fillResetFromDevice(resetDeviceOptions[Number(i)],'selected device');}function validResetIp(ip){let p=String(ip||'').split('.');return p.length===4&&p.every(function(x){return x!==''&&Number(x)>=0&&Number(x)<=255;});}function validateResetRequest(brand,ip,model,serial){let missing=[];if(!brand)missing.push(['Brand','resetBrand']);if(!ip)missing.push(['Device IP','resetIp']);if(!model)missing.push(['Model','resetModel']);if(!serial)missing.push(['Serial number','resetSerial']);if(missing.length){$('resetXml').value='';$('resetTxt').value='';setResetStatus('Please fill required field(s) before generating: '+missing.map(function(m){return m[0];}).join(', ')+'.',false);$(missing[0][1]).focus();return false;}if(!validResetIp(ip)){$('resetXml').value='';$('resetTxt').value='';setResetStatus('Please enter a valid Device IP address (for example 192.168.1.64) before generating.',false);$('resetIp').focus();return false;}return true;}function generateResetRequest(){let brand=$('resetBrand').value,ip=$('resetIp').value.trim(),model=$('resetModel').value.trim(),serial=$('resetSerial').value.trim(),mac=$('resetMac').value.trim(),site=$('resetSite').value.trim(),email=$('resetEmail').value.trim(),date=new Date().toISOString(),nl=String.fromCharCode(10);$('resetXml').value='<?xml version="1.0" encoding="UTF-8"?>'+nl+'<ResetRequest>'+nl+'  <Brand>'+xesc(brand)+'</Brand>'+nl+'  <DeviceIP>'+xesc(ip)+'</DeviceIP>'+nl+'  <Model>'+xesc(model)+'</Model>'+nl+'  <SerialNumber>'+xesc(serial)+'</SerialNumber>'+nl+'  <MAC>'+xesc(mac)+'</MAC>'+nl+'  <SiteCustomer>'+xesc(site)+'</SiteCustomer>'+nl+'  <ContactEmail>'+xesc(email)+'</ContactEmail>'+nl+'  <Date>'+date+'</Date>'+nl+'  <Note>Official password reset request. Please provide the manufacturer reset key/code or official reset instructions.</Note>'+nl+'</ResetRequest>';$('resetTxt').value='Netvora Device Reset Request'+nl+'Date: '+date+nl+'Brand: '+brand+nl+'Device IP: '+ip+nl+'Model: '+model+nl+'Serial Number: '+serial+nl+'MAC: '+mac+nl+'Site/Customer: '+site+nl+'Contact Email: '+email+nl+nl+'Please provide the official manufacturer reset key/code or reset instructions for this device. This request was prepared for the supplier/manufacturer official reset process.';} function copyResetText(which){let t=$(which===0||which==='resetXml'?'resetXml':'resetTxt');if(!t||!t.value.trim()){setResetStatus('Generate the reset request first, then copy it.',false);return;}t.select();try{document.execCommand('copy');alert('Copied. Paste it into an email or save it as a '+(which==0?'.xml':'.txt')+' file.');}catch(e){alert('Select the text and copy it manually.');}} function clearReset(){$('resetKey').value='';$('resetXml').value='';$('resetTxt').value='';let s=$('resetStatus');if(s)s.innerHTML='';} function recBitrate(base,enc,fps){let v=(parseFloat(base)||2)*((parseFloat(fps)||25)/25);if(enc=='H.264')v*=1.8;return v;} function calcBandwidth(){let ch=parseFloat($('bwChannels').value)||0,per=recBitrate($('bwRes').value,$('bwEnc').value,$('bwFps').value),total=per*ch;$('bwOut').textContent=$('bwType').value+': recommended '+per.toFixed(2)+' Mbps per channel, total '+total.toFixed(2)+' Mbps, with 20% headroom '+(total*1.2).toFixed(2)+' Mbps incoming.';} function calcDisk(){let manual=parseFloat($('diskBitrate').value)||0,per=manual>0?manual:recBitrate($('diskRes').value,$('diskEnc').value,$('diskFps').value),cams=parseFloat($('diskCams').value)||0;if($('diskMode').value=='time'){let hdd=parseFloat($('diskHdd').value)||0,days=(per*cams)>0?(hdd*1000*8)/(per*cams*86400):0;$('diskOut').textContent='At '+per.toFixed(2)+' Mbps per camera x '+cams+' cameras, '+hdd+' GB records about '+days.toFixed(1)+' days ('+(days*24).toFixed(0)+' hours).';}else{let d=parseFloat($('diskDays').value)||0,gb=per*cams*d*86400/8/1000;$('diskOut').textContent='At '+per.toFixed(2)+' Mbps per camera x '+cams+' cameras for '+d+' days: about '+gb.toFixed(0)+' GB ('+(gb/1000).toFixed(2)+' TB). Add 10-20% margin.';}} function calcFocal(){let sensor=parseFloat($('focalSensor').value)||5.6,dist=parseFloat($('focalDist').value)||0,width=parseFloat($('focalWidth').value)||0;if(!dist||!width){$('focalOut').textContent='Enter object distance and scene width.';return;}let f=sensor*dist/width,fov=2*Math.atan(sensor/(2*f))*180/Math.PI,lenses=[2.8,3.6,4,6,8,12,16,25],near=lenses[0];lenses.forEach(x=>{if(Math.abs(x-f)<Math.abs(near-f))near=x;});$('focalOut').textContent='Focal length about '+f.toFixed(1)+' mm (nearest common lens '+near+' mm), horizontal view about '+fov.toFixed(0)+' degrees.';} function calcNvrChannels(){let nvrs=parseFloat($('nvrCalcNvrs').value)||1,ipcs=parseFloat($('nvrCalcIpcs').value)||0,total=ipcs*((parseFloat($('nvrCalcMain').value)||0)+(parseFloat($('nvrCalcSub').value)||0));$('nvrCalcOut').textContent='Total incoming bandwidth about '+total.toFixed(2)+' Mbps for '+ipcs+' IPCs, about '+(total/nvrs).toFixed(2)+' Mbps and '+Math.ceil(ipcs/nvrs)+' channels per NVR. Add 20% headroom: '+(total*1.2).toFixed(2)+' Mbps.';} function calcPoe(){let total=(parseFloat($('poeCams').value)||0)*(parseFloat($('poeWatts').value)||0),budget=parseFloat($('poeBudget').value)||0;$('poeOut').textContent='Total PoE load '+total.toFixed(1)+' W, budget '+budget+' W, remaining '+(budget-total).toFixed(1)+' W - '+(total<=budget?'OK':'OVER BUDGET, use a larger PoE switch or split cameras')+'.';} function calc(){let c=+cams.value,m=+mbps.value,d=+days.value,w=+watts.value;
let bw=c*m,spare=bw*1.2,gb=m*10.8*c*d,poe=c*w;
calcout.innerHTML=`Total bandwidth: <b>${bw} Mbps</b> (20% spare ke saath <b>${spare.toFixed(1)} Mbps</b>)<br>`+
`Storage ${d} din: <b>${Math.round(gb).toLocaleString()} GB</b> (lagbhag ${(gb/1000).toFixed(1)} TB) - is se bara disk lein<br>`+
`PoE total: <b>${poe} W</b> - switch is se zyada watts wala lein`}
checkUpdate();/*netvora-extra-marker*/
</script>"""

class H(BaseHTTPRequestHandler):
    def send_json(self, obj, code=200):
        b = json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        u = urlparse(self.path); q = parse_qs(u.query)
        if u.path == "/":
            b = (HTML.replace("/*netvora-extra-marker*/", EXTRA_JS)).encode(); self.send_response(200)
            self.send_header("Content-Type","text/html; charset=utf-8")
            self.send_header("Content-Length",str(len(b))); self.end_headers(); self.wfile.write(b); return
        if u.path == "/api/version": self.send_json({"name":"Netvora","version":VERSION}); return
        if u.path in ("/api/discover","/api/update/check"): self.send_json(discover_sadp_onvif() if u.path=="/api/discover" else check_update()); return
        if u.path == "/api/scan":
            try:
                if q.get("start") and q.get("end"): self.send_json(scan_range(q["start"][0], q["end"][0]))
                else: self.send_json(scan(q.get("cidr",["192.168.1.0/24"])[0]))
            except Exception as e: self.send_json({"error":str(e)},400)
            return
        if u.path == "/api/ping":
            self.send_json({"ms": ping_ms(q.get("host", [""])[0])}); return
        if u.path == "/api/traceroute":
            self.send_json({"lines": traceroute_lines(q.get("host", [""])[0])}); return
        if u.path == "/api/all":
            c = db(); data = {t:[dict(r) for r in c.execute("SELECT * FROM %s ORDER BY id DESC" % t)]
                              for t in ("sites","devices","faults")}; c.close()
            self.send_json(data); return
        self.send_json({"error":"not found"},404)
    def do_POST(self):
        u = urlparse(self.path); n = int(self.headers.get("Content-Length",0))
        raw = self.rfile.read(n) if n else b"{}"
        try: data = json.loads(raw or b"{}")
        except Exception: data = {}
        try:
            if u.path in ("/api/nvr/cameras","/api/nvr/test","/api/update/apply"): self.send_json(nvr_cameras(data.get('brand'),data.get('ip'),data.get('port'),data.get('username'),data.get('password')) if u.path=="/api/nvr/cameras" else test_camera_login(data.get('brand'),data.get('ip'),data.get('port'),data.get('username'),data.get('password')) if u.path=="/api/nvr/test" else apply_update()); return
            if u.path == "/api/wol":
            self.send_json(wake_on_lan(data.get("mac", ""), data.get("broadcast", ""))); return
        if u.path == "/api/onvif/info":
                self.send_json(onvif_info(data["ip"], data.get("username",""), data.get("password",""))); return
            if u.path == "/api/onvif/set-ip":
                self.send_json(onvif_set_ip(data["ip"], data.get("username",""), data.get("password",""),
                                            data["new_ip"], data.get("mask","255.255.255.0"), data.get("gateway",""))); return
        except Exception as e:
            self.send_json({"error":str(e)},400); return
        c = db()
        try:
            if u.path == "/api/sites":
                cur = c.execute("INSERT INTO sites(name,location,notes) VALUES(?,?,?)",
                                (data.get("name"),data.get("location"),data.get("notes")))
            elif u.path == "/api/devices":
                cur = c.execute("INSERT INTO devices(site_id,name,type,brand,model,ip,mac,location,status,notes) VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (data.get("site_id"),data.get("name"),data.get("type"),data.get("brand"),data.get("model"),
                     data.get("ip"),data.get("mac"),data.get("location"),data.get("status"),data.get("notes")))
            elif u.path == "/api/faults":
                cur = c.execute("INSERT INTO faults(site_id,device_id,title,detail,solution,status) VALUES(?,?,?,?,?,?)",
                    (data.get("site_id"),data.get("device_id"),data.get("title"),data.get("detail"),
                     data.get("solution"),data.get("status","open")))
            else:
                self.send_json({"error":"not found"},404); return
            c.commit(); self.send_json({"ok":True,"id":cur.lastrowid})
        finally: c.close()
    def log_message(self,*a): pass

if __name__ == "__main__":
    db().close()
    print("Netvora v%s" % VERSION)
    print("Laptop par:  http://127.0.0.1:8765")
    print("Mobile par (same Wi-Fi): laptop ke IP ke saath :8765 kholein")
    ThreadingHTTPServer(("0.0.0.0",8765), H).serve_forever()
