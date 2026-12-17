#!/usr/bin/env python3
"""Netvora - CCTV / network / ZK site assistant.
Windows desktop: Netvora.exe opens its own Netvora window (pywebview /
Edge WebView2) - no browser, no localhost page for the user. The HTTP
backend below runs hidden on 127.0.0.1 on a random port and only the
Netvora window talks to it. Dev fallback: python app.py --browser
serves http://127.0.0.1:8765 for testing.
Data (site_ai.db + WebView profile with Site Vault localStorage) lives
in %APPDATA%\\Netvora on Windows so it survives EXE updates.
Camera passwords are used only for the ONVIF request you start; never saved.
"""
import base64, hashlib, ipaddress, json, os, platform, re, socket, sqlite3
import subprocess, sys, urllib.request, uuid; from nvr_tools import discover_sadp_onvif, nvr_cameras, test_camera_login
from bandwidth_tools import measured_bitrate, snmp_uplink, online_switch_specs
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

BASE = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else os.path.dirname(os.path.abspath(__file__))
VERSION = "1.5.12.16"
# Display version stays on the 1.5.12.x line; update detection and Android
# install-over use this ever-increasing code (v2.6.1 was 261, v2.6.2 was
# v1.5.12.9 internal versionCode 271
VERSION_CODE = 278
EXTRA_JS = ""; ping_ms = lambda host: -1; traceroute_lines = lambda host: []; wake_on_lan = lambda mac, broadcast="": {"message": "Network tools module unavailable in this install; download the latest Netvora.exe."}
try:
    from net_tools import EXTRA_JS, ping_ms, traceroute_lines, wake_on_lan, network_info
except Exception:
    pass
def _data_dir():
    env = os.environ.get("NETVORA_DATA_DIR")
    if env:
        return env
    if getattr(sys, 'frozen', False) and platform.system() == "Windows":
        return os.path.join(os.environ.get("APPDATA") or BASE, "Netvora")
    return BASE

DATA_DIR = _data_dir()
try:
    os.makedirs(DATA_DIR, exist_ok=True)
except Exception:
    DATA_DIR = BASE
DB = os.path.join(DATA_DIR, "site_ai.db")
# One-time migration: copy the old site_ai.db that sat next to the EXE.
try:
    _old_db = os.path.join(BASE, "site_ai.db")
    if DATA_DIR != BASE and os.path.exists(_old_db) and not os.path.exists(DB):
        import shutil; shutil.copy2(_old_db, DB)
except Exception:
    pass
UPDATE_URL = "https://raw.githubusercontent.com/mussawarhussainhydari/netvora/main/version.json"

def db():
    c = sqlite3.connect(DB); c.row_factory = sqlite3.Row
    c.executescript("""
    CREATE TABLE IF NOT EXISTS sites(id INTEGER PRIMARY KEY, name TEXT, location TEXT, notes TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS devices(id INTEGER PRIMARY KEY, site_id INTEGER, name TEXT, type TEXT, brand TEXT, model TEXT, ip TEXT, mac TEXT, location TEXT, status TEXT, notes TEXT, updated TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS faults(id INTEGER PRIMARY KEY, site_id INTEGER, device_id INTEGER, title TEXT, detail TEXT, solution TEXT, status TEXT DEFAULT 'open', created TEXT DEFAULT CURRENT_TIMESTAMP, closed TEXT);
    """)
    try:
        rows=[dict(r) for r in c.execute("SELECT * FROM devices WHERE ip IS NOT NULL AND ip<>''")]
        by={}
        for r in rows: by.setdefault(str(r["ip"]).lower(),[]).append(r)
        for ip,group in by.items():
            if len(group)<2: continue
            group.sort(key=lambda r: sum(1 for v in r.values() if v not in (None,"")), reverse=True)
            keep=dict(group[0])
            for r in group[1:]:
                for k,v in r.items():
                    if v in (None,""): continue
                    if k=="brand" and keep.get("brand") in (None,"","Other"): keep[k]=v
                    elif k=="model" and len(str(v))>len(str(keep.get("model") or "")): keep[k]=v
                    elif keep.get(k) in (None,""): keep[k]=v
            c.execute("UPDATE devices SET name=?,type=?,brand=?,model=?,mac=?,location=?,status=?,notes=? WHERE id=?",
                (keep.get("name"),keep.get("type"),keep.get("brand"),keep.get("model"),keep.get("mac"),keep.get("location"),keep.get("status"),keep.get("notes"),keep["id"]))
            for r in group[1:]: c.execute("DELETE FROM devices WHERE id=?",(r["id"],))
        c.commit()
    except Exception:
        pass
    return c

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if platform.system() == "Windows" else 0

def ping(ip):
    cmd = ["ping","-n","1","-w","500",str(ip)] if platform.system()=="Windows" else ["ping","-c","1","-W","1",str(ip)]
    # CREATE_NO_WINDOW: without it every ping.exe flashes a console window
    # on Windows (254 hosts = bohat sary popups during scan).
    try: return subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3, creationflags=NO_WINDOW).returncode == 0
    except Exception: return False

def port_open(ip, port):
    try:
        with socket.create_connection((str(ip), port), timeout=0.6): return True
    except Exception: return False

def arp_table():
    """IP -> MAC from the OS ARP cache (filled by the ping sweep)."""
    out = {}
    try:
        txt = subprocess.run(["arp","-a"], capture_output=True, text=True, timeout=5, creationflags=NO_WINDOW).stdout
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
    with ThreadPoolExecutor(max_workers=32) as ex:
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
    try:
        remote_code = int(remote.get("version_code") or 0)
    except (TypeError, ValueError):
        remote_code = 0
    if remote_code:
        update_available = remote_code > VERSION_CODE
    else:
        update_available = tuple(int(x) for x in remote.get("version","0").split(".") if x.isdigit()) > tuple(int(x) for x in VERSION.split("."))
    return {"current":VERSION,"current_code":VERSION_CODE,"latest":remote.get("version",""),
            "latest_code":remote_code,"update_available":update_available,
            "download_url":remote.get("download_url",""),"apk_url":remote.get("apk_url",""),"exe_url":remote.get("exe_url",""),"setup_url":remote.get("setup_url",""),"notes":remote.get("notes","")}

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
header{position:fixed;left:0;top:0;width:238px;height:70px;box-sizing:border-box;padding:14px 16px;background:#0b2e25;color:#fff;z-index:20}header h1{font-size:24px;margin:0}nav{position:fixed;left:0;top:70px;bottom:0;width:238px;box-sizing:border-box;padding:10px;background:#0e3b2e;display:flex;flex-direction:column;gap:6px;overflow-y:auto;z-index:20}nav button{background:transparent;color:#d7f0e5;border:0;border-radius:10px;padding:11px 12px;text-align:left;cursor:pointer;font-size:15px}nav button:hover{background:#155843}nav button.on{background:#18a058;color:#fff;font-weight:700}section{max-width:1180px;margin:16px 16px 16px 254px}.tab{display:none}.tab.on{display:block}.device-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:12px}.device-card{background:#fff;border:1px solid #cfe3d8;border-radius:14px;padding:14px;box-shadow:0 1px 4px rgba(0,0,0,.06)}.device-card h4{margin:0 0 6px;font-size:18px}.device-card p{margin:3px 0;color:#334}.savebtn{background:#18a058;color:#fff;border:0;border-radius:9px;padding:9px 14px;cursor:pointer;margin-top:8px}.savebtn.saved{background:#64748b;cursor:default}.toolbar{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:10px 0}.toolbar input{flex:1;min-width:220px;padding:10px;border:1px solid #b9d2c4;border-radius:10px}@media(max-width:820px){header{position:static;width:auto;height:auto}nav{position:static;width:auto;flex-direction:row;flex-wrap:wrap}nav button{flex:1 1 42%}section{margin:10px}}/* v1.5.12.16 professional design: subtle pattern, clear contrast */
body{background-color:#eef3f8;background-image:radial-gradient(rgba(18,60,105,.07) 1px,transparent 1.4px),linear-gradient(135deg,#eef3f8 0%,#e7f0ea 55%,#eef3f8 100%);background-size:22px 22px,100% 100%;font-size:15.5px;line-height:1.45}
header{background:linear-gradient(160deg,#0b2e25,#0e4d38);box-shadow:2px 0 14px rgba(0,0,0,.18)}
nav{background:linear-gradient(180deg,#0e3b2e,#0a2c22)}
nav button{font-size:15px;border:1px solid transparent}
nav button.on{background:linear-gradient(90deg,#18a058,#0f7a44);box-shadow:0 2px 8px rgba(24,160,88,.4)}
section{background:rgba(255,255,255,.96);border:1px solid #d7e3ef;border-radius:16px;box-shadow:0 4px 18px rgba(18,60,105,.10);padding:20px}
h2{color:#0b2e25;margin-top:2px}h3{color:#123c69}
button{font-weight:600;border-radius:9px;box-shadow:0 1px 4px rgba(0,0,0,.15)}
button:disabled{opacity:.55;cursor:default;box-shadow:none}
input,select,textarea{font-size:15px;background:#fff}
input:disabled{background:#e5e7eb;color:#475569}
table{font-size:14.5px}
table thead th{background:#123c69!important;color:#ffffff!important;font-weight:700;padding:9px 8px;text-align:left}
table tbody tr:nth-child(even){background:#f2f7fc}
table tbody tr:hover{background:#e8f1fb}
a{color:#0b5ed7}
.card{border-color:#d7e3ef;box-shadow:0 2px 8px rgba(18,60,105,.07)}
</style>
<header><h1>Netvora</h1><div>Version 1.5.12.16</div></header><nav id=mainNav><button data-tab=home class=on onclick="tab('home',this)">Home</button><button data-tab=scanTab onclick="tab('scanTab',this)">Device Management / IP Scanner</button><button data-tab=savedTab onclick="tab('savedTab',this)">Saved Devices</button><button data-tab=nvrTab onclick="tab('nvrTab',this)">NVR Camera Passwords</button><button data-tab=resetTab onclick="tab('resetTab',this)">Device Reset</button><button data-tab=vaultTab onclick="tab('vaultTab',this)">Site Vault</button><button data-tab=siteTab onclick="tab('siteTab',this)">Site Memory</button><button data-tab=batchTab onclick="tab('batchTab',this)">Batch IP Plan</button><button data-tab=calcTab onclick="tab('calcTab',this)">Calculator</button><button data-tab=updateTab onclick="tab('updateTab',this)">Check Update</button></nav>

<section id=home class="tab on"><h2>Home Dashboard</h2>
<div id=stats><span class=stat><b>-</b>Devices</span></div>
<p>Pehle <b>Device Management</b> mein network scan karein, phir yahan total devices, cameras/NVR, ZK aur free IPs nazar aayengi.</p>
<p>Ye Netvora desktop software hai - browser ki zaroorat nahi. Data is laptop par mehfooz rehta hai aur update ke baad bhi rehta hai. <b>Note:</b> purane browser version mein save Site Vault entries khud-ba-khud yahan nahi aati - Site Vault mein apni Excel/CSV file ek dafa import kar lein.</p></section>

<section id=scanTab class=tab style=display:none><h2>Device Management</h2>
Start IP <input id=sip value='192.168.1.1'> End IP <input id=eip value='192.168.1.254'><button onclick=doScanRange()>Scan Range</button><br>
Ya poora network: <input id=cidr value='192.168.1.0/24'><button onclick=doScan()>Scan Network</button> <span class=msg id=scanmsg>Ready</span><br>
<input id=search placeholder='Search IP / MAC / Serial / Model / Device' oninput=render() style='width:92%'>
<div class=card><h3>SADP / ONVIF Discovery</h3><p class=muted>Experimental: sends Hikvision SADP (UDP 37020) and ONVIF WS-Discovery (UDP 3702) multicast probes and lists responding devices with model, serial, MAC, IP and firmware when returned. Allow Netvora through Windows Firewall on Private network. Test on site; some networks block multicast.</p><button class=btn onclick='discoverDevices()'>Discover SADP / ONVIF Devices</button><div id=discoveryOut></div></div><div id=scanOut></div><h3>Free IPs</h3><div class=free id=freeout></div></section>

<section id=savedTab class=tab style=display:none><h2>Saved Devices</h2><div class=toolbar><input id=savedSearch placeholder="Search saved IP / MAC / serial / model" oninput=renderSaved()><button class=btn onclick=loadSaved()>Refresh</button></div><div id=savedOut></div></section><section id=updateTab class=tab style=display:none><h2>Check Update</h2><p>Current version: <b>1.5.12.16</b></p><button class=btn id=updBtn onclick=checkUpdate()>Check Update</button> <button class=btn id=updDownloadBtn onclick=downloadUpdateExe() style="display:none;background:#18a058">Download Update (EXE)</button> <span id=updmsg class=muted></span><div id=updOut></div></section><section id=batchTab class=tab style=display:none><h2>Batch IP Plan</h2>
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

<section id=nvrTab class=tab style=display:none><h2>NVR Camera Passwords</h2><p>Enter NVR admin details here only. Credentials are not saved, logged or uploaded; password field is cleared after connecting. Password is shown only if the NVR official API returns it in plaintext (Hikvision may). Dahua/UNV/Wisenet/Hanwha/CP Plus: Password not exposed by this NVR. No brute-force, decrypt, exploit or bypass.</p>IP <input id=nvrIp placeholder='192.168.1.100'> Brand <select id=nvrBrand><option>Hikvision</option><option>Dahua</option><option>UNV</option><option>Wisenet / Hanwha</option><option>CP Plus</option><option>Other</option></select> Port <input id=nvrPort type=number value=80> Username <input id=nvrUser value=admin> Password <input id=nvrPass type=password><button onclick=loadNvrCameras()>Connect and List Cameras</button><button onclick=clearNvr()>Clear</button><p id=nvrStatus></p><div id=nvrResults></div><h3>IP change / re-add guidance</h3><p>Note channel, camera IP, username and known password. Change camera IP in manufacturer tool or camera web page, then in NVR delete offline channel and re-add with new IP, same username/password, protocol and port. Test login before saving.</p></section><section id=resetTab class=tab style=display:none><h2>Device Reset Assistant</h2><p>Official reset only. Netvora does not generate reset keys, crack passwords or bypass security.</p>Brand <select id=resetBrand><option>Hikvision</option><option>Dahua</option><option>UNV</option><option>Wisenet / Hanwha</option><option>CP Plus</option><option>Other</option></select> Device IP <input id=resetIp> Model <input id=resetModel> Serial <input id=resetSerial> MAC <input id=resetMac> Site/customer <input id=resetSite> Contact email <input id=resetEmail><button onclick=generateResetRequest()>Generate Reset Request</button><h3>XML request (.xml)</h3><textarea id=resetXml rows=10 style='width:95%'></textarea><button onclick=copyResetText('resetXml')>Copy XML</button><h3>Text request (.txt)</h3><textarea id=resetTxt rows=10 style='width:95%'></textarea><button onclick=copyResetText('resetTxt')>Copy Text</button><h3>Official steps</h3><p>Hikvision: SADP/HiTools select device, Forgot Password, export XML, email supplier/manufacturer with site proof, receive key/code, apply in SADP/HiTools, set new password.</p><p>Dahua IPC: ConfigTool/DMSS QR or Forgot Password, scan QR, email supplier/manufacturer with XML/details, receive code, apply in official tool. Dahua NVR: mainly local GUI Forgot Password flow / supplier support.</p><p>UNV: EZTools, QR/email or official form, or physical reset button if model supports it; apply received code in EZTools.</p><p class='muted'><b>Wisenet / Hanwha:</b> Wisenet is the Hanwha Vision brand (formerly Samsung Techwin). 1) Confirm model, serial and IP in Wisenet Device Manager, SSM or Wisenet Viewer on the same network. 2) If the admin password is lost, follow the model manual for the physical reset button (often inside the dome or on the rear panel): with power on, hold reset until the device restarts (many models about 5 seconds; some require holding reset while reconnecting power), then activate again and set a new admin password. Exact timing and button location vary by model. 3) If there is no accessible reset button or reset fails, send the reset summary to Hanwha Vision support or the supplier with proof of ownership. Do not use unofficial reset tools.</p><p class='muted'><b>CP Plus:</b> 1) Confirm model and serial, and try the official CP Plus app or tools (for example gCMOB) on the same network. 2) Many CP Plus cameras and recorders support the on-screen Forgot Password flow (QR code, security question or email) when shown, or a physical reset button held for about 10 seconds with power on; always check the model manual first. 3) If the device stays locked, send the reset summary to CP Plus support or the Aditya Infotech supplier with proof of purchase for the official unlock process. After reset, activate again, set a strong password and re-add the camera to the recorder.</p><p>Other: supplier/manufacturer official support with serial/MAC/site proof.</p>Received reset key/code (reference only, not saved) <input id=resetKey style='width:60%'><button onclick=clearReset()>Clear Key and Request</button><p>If admin password is known, factory reset only via official device login/API with confirmation.</p></section><script>
let DEV=[],FREE=[];
async function j(u,o){let r=await fetch(u,o);return r.json()}
function esc(x){return String(x??'').replace(/[&<>\"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]))}
function tab(id,btn){try{document.querySelectorAll('section.page,section.tabpage').forEach(function(s){var p=s.parentNode;while(p&&p!==document.body){if(p.classList&&(p.classList.contains('page')||p.classList.contains('tabpage'))){p.parentNode.appendChild(s);break;}p=p.parentNode;}});}catch(e){}if(id==='resetTab'&&typeof populateResetDevices==='function')populateResetDevices();document.querySelectorAll('.tab').forEach(x=>x.style.display='none');document.getElementById(id).style.display='block';
document.querySelectorAll('nav button').forEach(b=>b.classList.remove('on'));btn.classList.add('on');if(id=='siteTab')loadAll()}
let NV_UPDATE_EXE='';
async function checkUpdate(){updmsg.textContent='Checking...';let d=await j('/api/update/check');
if(d.error){updmsg.textContent=d.error;return}
NV_UPDATE_EXE=d.setup_url||d.exe_url||'';
updmsg.textContent=d.update_available?('Update available: v'+d.latest+' (current v'+d.current+') - Download button dabayein'):('Aap latest version v'+d.current+' par hain \u2713');
let db=document.getElementById('updDownloadBtn');if(db){db.style.display=d.update_available?'inline-block':'none';db.textContent='Download & Install v'+d.latest;}}
async function downloadUpdateExe(){let db=document.getElementById('updDownloadBtn');if(db)db.disabled=true;updmsg.textContent='Update download ho raha hai, phir install ho kar Netvora dobara khulega...';
try{let d=await j('/api/update/download',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({url:NV_UPDATE_EXE})});
updmsg.textContent=d.ok?(d.installing?'Download complete, installer chal raha hai - Netvora band ho kar nayi version mein dobara khulega. Data mehfooz hai.':('Download complete: '+d.path+' ('+Math.round(d.bytes/1024)+' KB).')):('Download nahi hua: '+(d.error||'unknown'));}catch(e){updmsg.textContent='Download nahi hua: '+e.message}
if(db)db.disabled=false}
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
function $(i){return document.getElementById(i);}async function api(u,b){return j(u,b?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)}:undefined);}let nvrCams=[];let nvrBrand=''; async function discoverDevices(){$('discoveryOut').innerHTML='<p class=muted>Sending SADP and ONVIF discovery probes...</p>';try{let r=await api('/api/discover');discoveryDevices=r.devices||[];let h='<p class=muted>'+esc(r.message||'')+'</p>';(r.devices||[]).forEach(d=>{h+=`<div class=item><b>${esc(d.source)} - ${esc(d.ip)}</b><div class=muted>Model: ${esc(d.model||'Unknown')}</div><div class=muted>Serial: ${esc(d.serial||'')}</div><div class=muted>MAC: ${esc(d.mac||'')}</div><div class=muted>Firmware: ${esc(d.firmware||'')}</div><div class=muted>Activation: ${esc(d.activation||'')}</div></div>`});$('discoveryOut').innerHTML=h;}catch(e){$('discoveryOut').innerHTML='<p class=muted>Discovery failed: '+esc(e.message)+'</p>';}} async function loadNvrCameras(){let ip=$('nvrIp').value.trim(),brand=$('nvrBrand').value,user=$('nvrUser').value.trim(),pass=$('nvrPass').value,port=+$('nvrPort').value||80;if(!ip||!user||!pass){$('nvrOut').innerHTML='<p class=muted>Enter NVR IP, username and admin password.</p>';return;}nvrBrand=brand;$('nvrOut').innerHTML='<p class=muted>Connecting to the NVR using its official API...</p>';try{let r=await api('/api/nvr/cameras',{brand,ip,port,user,password:pass});nvrCams=r.cameras||[];let h='<p class=muted>'+esc(r.message||'')+'</p>';nvrCams.forEach((c,i)=>{h+=`<div class=item><b>Channel ${esc(c.channel||i+1)} - ${esc(c.ip||'')}</b><div class=muted>Username: ${esc(c.username||'')}</div><div class=muted>Password: ${c.exposed?esc(c.password||''):'Password not exposed by this NVR'}</div>${c.ip?`<button class='btn small' onclick='testCam(${i})'>Test Camera Login</button>`:''}<div class=muted id=nvrTest${i}></div></div>`});$('nvrOut').innerHTML=h;}catch(e){$('nvrOut').innerHTML='<p class=muted>Failed: '+esc(e.message)+'</p>';}$('nvrPass').value='';} function clearNvr(){$('nvrPass').value='';nvrCams=[];$('nvrOut').innerHTML='<p class=muted>Cleared. Credentials were not saved.</p>';} async function testCam(i){let c=nvrCams[i];if(!c)return;let el=$('nvrTest'+i);if(!c.exposed||!c.password){el.textContent='Password not exposed by this NVR, so a retrieved-password login test is not possible. Use the known camera password on the camera web page.';return;}el.textContent='Testing camera login...';try{let r=await api('/api/nvr/test',{brand:nvrBrand,ip:c.ip,port:c.port||80,user:c.username||'admin',password:c.password});el.textContent=(r.ok?'Login OK: ':'Login failed: ')+r.message;}catch(e){el.textContent='Login failed: '+e.message;}} function xesc(s){return String(s||'').split('&').join('&amp;').split('<').join('&lt;').split('>').join('&gt;');} let resetDeviceOptions=[];let discoveryDevices=[];function setResetStatus(msg,ok){let s=$('resetStatus');if(s)s.innerHTML='<span style=color:'+(ok?'#4ade80':'#f87171')+'>'+esc(msg)+'</span>';}function inferResetBrand(text){let t=String(text||'').toLowerCase();if(/wisenet|hanwha|samsung techwin|(^|[^a-z0-9])(qnd|qnv|xnd|xnv|snp|snd|snv|pnd|pnv|tnd|tnv|lnd|lnv|hrx|xrn|qrn|prn|wrn)-/.test(t))return 'Wisenet / Hanwha';if(/cp[ -]?plus|cpplus|aditya infotech|(^|[^a-z0-9])cp-[a-z]/.test(t))return 'CP Plus';if(t.indexOf('hik')>=0||t.indexOf('ezviz')>=0)return 'Hikvision';if(t.indexOf('dahua')>=0||t.indexOf('imou')>=0)return 'Dahua';if(t.indexOf('uniview')>=0||t.indexOf('unv')>=0)return 'UNV';return '';}function resetTextField(text,label){let t=String(text||'');let i=t.toLowerCase().indexOf(label);if(i<0)return '';let rest=t.slice(i+label.length);while(rest.length&&(rest.charAt(0)===':'||rest.charAt(0)==='='||rest.charAt(0)===' '))rest=rest.slice(1);let end=rest.length;[';',','].forEach(function(sep){let k=rest.indexOf(sep);if(k>=0&&k<end)end=k;});return rest.slice(0,end).trim();}function fillResetFromDevice(d,source){if(!d)return;$('resetIp').value=d.ip||'';$('resetModel').value=d.model||'';$('resetSerial').value=d.serial||'';if(d.mac)$('resetMac').value=d.mac;$('resetBrand').value=inferResetBrand(d.brandText||d.label||'');let missing=[];if(!$('resetBrand').value)missing.push('Brand');if(!$('resetIp').value.trim())missing.push('Device IP');if(!$('resetModel').value.trim())missing.push('Model');if(!$('resetSerial').value.trim())missing.push('Serial number');setResetStatus('Auto-filled from '+source+': '+d.label+(missing.length?'. Still required: '+missing.join(', ')+'.':'. All required fields are filled.'),!missing.length);}async function populateResetDevices(){let saved=[];try{let d=await j('/api/all');saved=d.devices||[];}catch(e){}resetDeviceOptions=[];(discoveryDevices||[]).forEach(function(d){resetDeviceOptions.push({label:'Discovered: '+(d.model||d.source||'Device')+' - '+(d.ip||''),ip:d.ip||'',model:d.model||'',serial:d.serial||'',mac:d.mac||'',brandText:(d.brand||'')+' '+(d.source||'')+' '+(d.model||'')});});(DEV||[]).forEach(function(d){resetDeviceOptions.push({label:'Scanned: '+(d.type||'Device')+' - '+d.ip,ip:d.ip||'',model:d.model||'',serial:d.serial||'',mac:d.mac||'',brandText:(d.hostname||'')+' '+(d.type||'')+' '+(d.model||'')});});saved.forEach(function(d){resetDeviceOptions.push({label:'Saved: '+(d.name||d.ip)+' - '+d.ip,ip:d.ip||'',model:d.model||'',serial:resetTextField(d.notes||'','serial'),mac:d.mac||'',brandText:(d.brand||'')+' '+(d.type||'')+' '+(d.name||'')+' '+(d.notes||'')});});let sel=$('resetDevicePick');if(!sel)return;let current=sel.value;let html='<option value=>Select saved / scanned device (optional)</option>';resetDeviceOptions.forEach(function(d,i){html+='<option value='+i+'>'+esc(d.label)+'</option>';});sel.innerHTML=html;if(current!==''&&resetDeviceOptions[Number(current)])sel.value=current;if(!$('resetIp').value.trim()&&resetDeviceOptions.length){sel.value='0';fillResetFromDevice(resetDeviceOptions[0],'your devices');}}function applyResetDevicePick(){let i=$('resetDevicePick').value;if(i==='')return;fillResetFromDevice(resetDeviceOptions[Number(i)],'selected device');}function validResetIp(ip){let p=String(ip||'').split('.');return p.length===4&&p.every(function(x){return x!==''&&Number(x)>=0&&Number(x)<=255;});}function validateResetRequest(brand,ip,model,serial){let missing=[];if(!brand)missing.push(['Brand','resetBrand']);if(!ip)missing.push(['Device IP','resetIp']);if(!model)missing.push(['Model','resetModel']);if(!serial)missing.push(['Serial number','resetSerial']);if(missing.length){$('resetXml').value='';$('resetTxt').value='';setResetStatus('Please fill required field(s) before generating: '+missing.map(function(m){return m[0];}).join(', ')+'.',false);$(missing[0][1]).focus();return false;}if(!validResetIp(ip)){$('resetXml').value='';$('resetTxt').value='';setResetStatus('Please enter a valid Device IP address (for example 192.168.1.64) before generating.',false);$('resetIp').focus();return false;}return true;}function generateResetRequest(){let brand=$('resetBrand').value,ip=$('resetIp').value.trim(),model=$('resetModel').value.trim(),serial=$('resetSerial').value.trim(),mac=$('resetMac').value.trim(),site=$('resetSite').value.trim(),email=$('resetEmail').value.trim(),date=new Date().toISOString(),nl=String.fromCharCode(10);$('resetXml').value='<?xml version="1.0" encoding="UTF-8"?>'+nl+'<ResetRequest>'+nl+'  <Brand>'+xesc(brand)+'</Brand>'+nl+'  <DeviceIP>'+xesc(ip)+'</DeviceIP>'+nl+'  <Model>'+xesc(model)+'</Model>'+nl+'  <SerialNumber>'+xesc(serial)+'</SerialNumber>'+nl+'  <MAC>'+xesc(mac)+'</MAC>'+nl+'  <SiteCustomer>'+xesc(site)+'</SiteCustomer>'+nl+'  <ContactEmail>'+xesc(email)+'</ContactEmail>'+nl+'  <Date>'+date+'</Date>'+nl+'  <Note>Official password reset request. Please provide the manufacturer reset key/code or official reset instructions.</Note>'+nl+'</ResetRequest>';$('resetTxt').value='Netvora Device Reset Request'+nl+'Date: '+date+nl+'Brand: '+brand+nl+'Device IP: '+ip+nl+'Model: '+model+nl+'Serial Number: '+serial+nl+'MAC: '+mac+nl+'Site/Customer: '+site+nl+'Contact Email: '+email+nl+nl+'Please provide the official manufacturer reset key/code or reset instructions for this device. This request was prepared for the supplier/manufacturer official reset process.';} function copyResetText(which){let t=$(which===0||which==='resetXml'?'resetXml':'resetTxt');if(!t||!t.value.trim()){setResetStatus('Generate the reset request first, then copy it.',false);return;}t.select();try{document.execCommand('copy');alert('Copied. Paste it into an email or save it as a '+(which==0?'.xml':'.txt')+' file.');}catch(e){alert('Select the text and copy it manually.');}} function clearReset(){$('resetKey').value='';$('resetXml').value='';$('resetTxt').value='';let s=$('resetStatus');if(s)s.innerHTML='';} function recBitrate(base,enc,fps){let v=(parseFloat(base)||2)*((parseFloat(fps)||25)/25);if(enc=='H.264')v*=1.8;return v;} function calcBandwidth(){let ch=parseFloat($('bwChannels').value)||0,per=recBitrate($('bwRes').value,$('bwEnc').value,$('bwFps').value),total=per*ch;$('bwOut').textContent=$('bwType').value+': recommended '+per.toFixed(2)+' Mbps per channel, total '+total.toFixed(2)+' Mbps, with 20% headroom '+(total*1.2).toFixed(2)+' Mbps incoming.';} function calcDisk(){let manual=parseFloat($('diskBitrate').value)||0,per=manual>0?manual:recBitrate($('diskRes').value,$('diskEnc').value,$('diskFps').value),cams=parseFloat($('diskCams').value)||0;if($('diskMode').value=='time'){let hdd=parseFloat($('diskHdd').value)||0,days=(per*cams)>0?(hdd*1000*8)/(per*cams*86400):0;$('diskOut').textContent='At '+per.toFixed(2)+' Mbps per camera x '+cams+' cameras, '+hdd+' GB records about '+days.toFixed(1)+' days ('+(days*24).toFixed(0)+' hours).';}else{let d=parseFloat($('diskDays').value)||0,gb=per*cams*d*86400/8/1000;$('diskOut').textContent='At '+per.toFixed(2)+' Mbps per camera x '+cams+' cameras for '+d+' days: about '+gb.toFixed(0)+' GB ('+(gb/1000).toFixed(2)+' TB). Add 10-20% margin.';}} function calcFocal(){let sensor=parseFloat($('focalSensor').value)||5.6,dist=parseFloat($('focalDist').value)||0,width=parseFloat($('focalWidth').value)||0;if(!dist||!width){$('focalOut').textContent='Enter object distance and scene width.';return;}let f=sensor*dist/width,fov=2*Math.atan(sensor/(2*f))*180/Math.PI,lenses=[2.8,3.6,4,6,8,12,16,25],near=lenses[0];lenses.forEach(x=>{if(Math.abs(x-f)<Math.abs(near-f))near=x;});$('focalOut').textContent='Focal length about '+f.toFixed(1)+' mm (nearest common lens '+near+' mm), horizontal view about '+fov.toFixed(0)+' degrees.';} function calcNvrChannels(){let nvrs=parseFloat($('nvrCalcNvrs').value)||1,ipcs=parseFloat($('nvrCalcIpcs').value)||0,total=ipcs*((parseFloat($('nvrCalcMain').value)||0)+(parseFloat($('nvrCalcSub').value)||0));$('nvrCalcOut').textContent='Total incoming bandwidth about '+total.toFixed(2)+' Mbps for '+ipcs+' IPCs, about '+(total/nvrs).toFixed(2)+' Mbps and '+Math.ceil(ipcs/nvrs)+' channels per NVR. Add 20% headroom: '+(total*1.2).toFixed(2)+' Mbps.';} function calcPoe(){let total=(parseFloat($('poeCams').value)||0)*(parseFloat($('poeWatts').value)||0),budget=parseFloat($('poeBudget').value)||0;$('poeOut').textContent='Total PoE load '+total.toFixed(1)+' W, budget '+budget+' W, remaining '+(budget-total).toFixed(1)+' W - '+(total<=budget?'OK':'OVER BUDGET, use a larger PoE switch or split cameras')+'.';} function calc(){let c=+cams.value,m=+mbps.value,d=+days.value,w=+watts.value;
let bw=c*m,spare=bw*1.2,gb=m*10.8*c*d,poe=c*w;
calcout.innerHTML=`Total bandwidth: <b>${bw} Mbps</b> (20% spare ke saath <b>${spare.toFixed(1)} Mbps</b>)<br>`+
`Storage ${d} din: <b>${Math.round(gb).toLocaleString()} GB</b> (lagbhag ${(gb/1000).toFixed(1)} TB) - is se bara disk lein<br>`+
`PoE total: <b>${poe} W</b> - switch is se zyada watts wala lein`}
checkUpdate();</script><script>/*netvora-extra-marker*/
</script><script>/*SITE_VAULT_START*/
/* Netvora Site Vault v1.5.12.7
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
    if (typeof DecompressionStream === "undefined") throw new Error("ZIP kholne ke liye app update / naya browser chahiye.");
    var stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("deflate-raw"));
    return new Uint8Array(await new Response(stream).arrayBuffer());
  }
  async function unzipEntries(buf) {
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
    for (var ei = 0; ei < entries.length; ei++) entries[ei].data = await readZipEntry(bytes, view, entries[ei]);
  return entries;
}
async function readZipEntry(bytes, view, e) {
  if (e.size > 20971520) throw new Error("Chat file bohat bari hai (20 MB se zyada).");
  var lo = e.localOffset;
  if (view.getUint32(lo, true) !== 0x04034b50) throw new Error("ZIP file kharab hai.");
  var start = lo + 30 + view.getUint16(lo + 26, true) + view.getUint16(lo + 28, true);
  var data = bytes.slice(start, start + e.compSize);
  var raw = e.method === 0 ? data : (e.method === 8 ? await inflateRaw(data) : null);
  if (!raw) throw new Error("ZIP compression type support nahi: " + e.method);
  return raw;
}
async function extractZipText(buf) {
  var entries = await unzipEntries(buf);
  var texts = entries.filter(function (e) { return /\.(txt|csv)$/i.test(e.name) && e.name.indexOf("__MACOSX") !== 0; });
    if (!texts.length) throw new Error("ZIP ke andar chat .txt file nahi mili. WhatsApp export ZIP select karein.");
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
  if (!all.length) throw new Error("Excel file me site entries nahi mile. Columns check karein: Site, Device, Username, Password, IP.");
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
  if (!all.length) throw new Error("ZIP me site entries nahi mile. WhatsApp chat .txt, CSV ya Excel .xlsx file check karein.");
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
      username: e.username || '', password: (Array.isArray(e.passwords) && e.passwords.length ? e.passwords : splitPasswords(e.password || "")).join(" / "), passwords: Array.isArray(e.passwords) && e.passwords.length ? e.passwords.slice() : splitPasswords(e.password || ""), notes: e.notes || '',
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
    reader.onerror = function () { reject(new Error("File parh nahi sakti.")); };
    reader.readAsArrayBuffer(file);
  });
}
function importPaste() {
    var text = el('nvPaste').value;
    if (!text.trim()) { status('Pehle WhatsApp chat se copy kiya hua data paste karein.', false); return; }
    showPreview(parseImport(text, ''), 'pasted data');
  }
  function showPreview(entries, sourceName) {
  state.preview = entries || [];
  state.previewSelected = {};
  state.preview.forEach(function (e, i) { state.previewSelected[i] = true; });
  state.previewSearch = "";
  state.previewSource = sourceName || "";
  renderPreview();
  status(state.preview.length + " entries mili" + (sourceName ? " (" + sourceName + ")" : "") + ". Site names check kar ke save karein.", true);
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
    var rows = previewVisibleIndexes().map(function(i) { var e = state.preview[i];
      return '<tr><td><input type="checkbox" id="nvPrev' + i + '"' + (state.previewSelected[i] ? ' checked' : '') + ' onchange="NetvoraVaultUI.previewToggle(' + i + ',this.checked)"></td>' +
        '<td><input id="nvPrevSite' + i + '" value="' + esc(e.site || '') + '" style="min-width:130px"></td>' +
        '<td>' + esc(e.deviceType || 'Device') + '</td><td>' + esc(e.username || '') + '</td>' +
        '<td>' + esc(e.ip || '') + '</td><td>' + esc(maskPass(e.password)) + '</td></tr>';
    }).join('');
    return '<div style="overflow:auto"><table style="border-collapse:collapse;width:100%">' +
      '<thead><tr><th></th><th style="text-align:left">Site</th><th style="text-align:left">Device Type</th>' +
      '<th style="text-align:left">Username</th><th style="text-align:left">IP</th>' +
      '<th style="text-align:left">Password</th></tr></thead><tbody>' + rows + '</tbody></table></div>';
  }
  function renderPreview() {
  var box = el("nvPreview");
  if (!state.preview.length) { box.innerHTML = ""; return; }
  var siteCount = {};
  state.preview.forEach(function (e) { siteCount[(e.site || "Unknown Site").toLowerCase()] = true; });
  box.innerHTML = "<h3>Import Preview (" + state.preview.length + " entries, " + Object.keys(siteCount).length + " sites)</h3>" +
    "<div class=\"nv-muted\">Source: " + esc(state.previewSource || "Paste") + " \u00b7 <span id=\"nvPreviewCount\">" + previewSelectedCount() + " selected</span></div>" +
    "<label>Search preview</label><input id=\"nvPreviewSearch\" placeholder=\"Site, device, IP ya username search karein\" value=\"" + esc(state.previewSearch) + "\" oninput=\"NetvoraVaultUI.previewSearch(this.value)\">" +
    "<div class=\"nv-actions\"><button onclick=\"NetvoraVaultUI.previewSelectAll(true)\">Select all</button><button onclick=\"NetvoraVaultUI.previewSelectAll(false)\">Unselect all</button></div>" +
    "<div id=\"nvPreviewList\">" + previewListHtml() + "</div>" +
    "<div class=\"nv-actions\"><button class=\"nv-primary\" onclick=\"NetvoraVaultUI.savePreview()\">Selected entries save karein</button>" +
    "<button onclick=\"NetvoraVaultUI.clearPreview()\">Cancel</button></div>";
}
function renderPreviewList() {
  var list = el("nvPreviewList");
  if (list) list.innerHTML = previewListHtml();
  var count = el("nvPreviewCount");
  if (count) count.textContent = previewSelectedCount() + " selected";
}
function previewSearch(value) {
  syncPreviewInputs();
  state.previewSearch = value || "";
  renderPreviewList();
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
      status(added + ' entries save ho gayi' + (skipped ? ', ' + skipped + ' duplicate skip ho gayi' : '') + '.', true);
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
  function renderEntries(queryOverride) {
    var box = el('nvEntries');
    if (!box) return;
    var q = (typeof queryOverride === 'string' ? queryOverride : ((document.querySelectorAll('#nvSearch')[0] || {}).value || '')).trim().toLowerCase();
    var sites = {};
    var html = '';
    state.entries.forEach(function (e, i) {
      if (!entryMatches(e, q)) return;
      if (!sites[e.site]) {
        sites[e.site] = 1;
        html += '<div class="nv-sitehead"><b>' + esc(e.site) + '</b>' 
      }
      html += entryHtml(e, i, false);
    });
    box.innerHTML = html || '<div class="nv-item nv-muted">No matching sites found. Koi entry nahi mili. Upar se WhatsApp chat import karein ya manual add karein.</div>';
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
      '<label>Search site / location / IP / device</label><input id="nvSearch" placeholder="Maslan: site name ya 192.168.1.64" oninput="NetvoraVaultUI.renderEntries(this.value)">' +
      '<div id="nvEntries"></div></div>' +

      '<div class="nv-card"><h2>WhatsApp Chat / CSV Import</h2>' +
      '<p class="nv-muted">WhatsApp mein us chat ko <b>Export chat → Without media</b> kar ke .txt file yahan select karein, ' +
      'ya messages copy kar ke neeche paste kar dein. CSV template file bhi chalegi.</p>' +
      '<label>WhatsApp ZIP / chat .txt / CSV / Excel .xlsx file</label><div class="nv-row"><button class="nv-btn" onclick="NetvoraVaultUI.pickFile()">Choose file</button><span class="nv-muted" id="nvImportName">No file chosen</span></div><input id="nvImportFile" type="file" accept=".zip,.txt,.csv,.xlsx,.xlsm" style="display:none" onchange="NetvoraVaultUI.importFile(this)">' +
      '<label>Ya data paste karein</label><textarea id="nvPaste" placeholder="WhatsApp messages yahan paste karein"></textarea>' +
      '<button class="nv-btn" onclick="NetvoraVaultUI.importPaste()">Paste Data Se Entries Nikalein</button>' +
      '<div id="nvPreview"></div></div>' +

      '<div class="nv-card"><h2>Vault PIN Change Karein</h2>' +
      '<label>Naya PIN</label><input id="nvChangePin" type="password" autocomplete="new-password">' +
      '<label>Naya PIN dobara</label><input id="nvChangePin2" type="password" autocomplete="new-password">' +
      '<button class="nv-btn nv-secondary" onclick="NetvoraVaultUI.changePin()">PIN Change Karein</button></div>' +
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
    setPin: setPin, unlock: unlock, lock: function () { lockVault('Vault lock ho gaya.'); },
    deleteVault: deleteVault, changePin: changePin,
    importFile: importFile,pickFile:pickFile,importBytes:importBytes,nativeFileStart:nativeFileStart,nativeFileChunk:nativeFileChunk,nativeFileDone:nativeFileDone,nativeFileError:nativeFileError,vaultHtml:vaultHtml,showPreview:showPreview,renderVault:renderVault,_state:state, importPaste: importPaste, savePreview: savePreview, previewSearch: previewSearch, previewSelectAll: previewSelectAll, previewToggle: previewToggle, previewSite: previewSite,
    clearPreview: function () { state.preview = []; state.previewSelected = {}; state.previewSearch = ""; state.previewSource = ""; renderPreview(); },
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

/*SITE_VAULT_END*/
window.SAVED=[];
function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
function modelFromSerial(serial,model){model=String(model||'').trim();if(model&&!/^\d+$/.test(model))return model;let s=String(serial||'').trim().toUpperCase();let m=s.match(/^([A-Z]{2,4}-[A-Z0-9]+(?:-[A-Z0-9]+)?)/);if(!m)return model;let v=m[1];v=v.replace(/(20\d{2}(0[1-9]|1[0-2])([0-2]\d|3[01])).*$/,'');v=v.replace(/([A-Z]\d)\d{6,}$/,'$1');return v}
window.modelFromSerial=modelFromSerial;
function tab(id,btn){let target=document.getElementById(id);if(!target){id='home';target=document.getElementById('home');}if(target&&target.parentNode!==document.body)document.body.appendChild(target);document.querySelectorAll('section.tab').forEach(s=>{let on=s.id===id;s.classList.toggle('on',on);s.style.display=on?'block':'none'});document.querySelectorAll('nav button').forEach(b=>b.classList.toggle('on',b.dataset.tab===id));window.scrollTo(0,0);if(id==='home'&&typeof updateHomeCounts==='function')try{updateHomeCounts()}catch(e){}if(id==='savedTab')loadSaved();if(id==='resetTab'&&typeof populateResetDevices==='function')populateResetDevices()}
function devKey(d){return String(d.mac||d.serial||d.ip||'').toLowerCase()}
function isSaved(d){let k=devKey(d);return (window.SAVED||[]).some(x=>devKey(x)===k||(d.ip&&x.ip===d.ip))}
function deviceLabel(d){let h=String(d.hostname||d.name||'').trim();if(h&&h!==d.ip)return h;if(String(d.ip||'').endsWith('.1'))return 'Gateway';return d.type||'Device'}
function deviceCard(d,i,src){let model=modelFromSerial(d.serial,d.model);let saved=isSaved(d);let rows=[['Hostname',deviceLabel(d)],['Type',d.type||d.device_type],['Brand',d.brand],['Model',model],['Serial',d.serial],['MAC',d.mac],['Ports',(d.ports||d.open_ports||[]).join(', ')||d.port],['Status',d.status||d.activation||'online']].filter(r=>r[1]&&String(r[1]).trim()&&String(r[1]).trim()!=='-');return `<article class=device-card><h4>${esc(d.ip||'No IP')} <small>${esc(deviceLabel(d))}</small></h4>`+rows.map(r=>`<p><b>${r[0]}:</b> ${esc(r[1])}</p>`).join('')+`<button class="savebtn${saved?' saved':''}" ${saved?'disabled':''} onclick="saveDevice(${i},'${src}',this)">${saved?'Saved':'Save'}</button></article>`}
function render(){let q=(document.getElementById('search')?.value||'').toLowerCase();let list=((typeof DEV!=="undefined"?DEV:window.DEV)||[]).map((d,i)=>[d,i]).filter(([d])=>!q||JSON.stringify(d).toLowerCase().includes(q));let out=document.getElementById('scanOut');if(out)out.innerHTML='<h3>Online devices ('+list.length+' / '+((typeof DEV!=="undefined"?DEV:window.DEV)||[]).length+')</h3><div class=device-grid>'+list.map(([d,i])=>deviceCard(d,i,'scan')).join('')+'</div>';let f=document.getElementById('freeOut');if(f)f.innerHTML='<h3>Free IPs ('+(window.FREE||[]).length+')</h3><p>'+(window.FREE||[]).map(esc).join(', ')+'</p>'}
async function saveDevice(i,src,btn){let d=(src==='sadp'?window.SADP:window.DEV)[i];if(!d||isSaved(d))return;let payload={...d,model:modelFromSerial(d.serial,d.model)};try{let r=await fetch('/api/devices',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});if(!r.ok)throw new Error(r.status)}catch(e){let all=[].concat(JSON.parse(localStorage.getItem('netvora_devices')||'[]'),JSON.parse(localStorage.getItem('netvora_saved')||'[]'),JSON.parse(localStorage.getItem('netvoraSavedIps')||'[]').map(function(ip){return typeof ip==='string'?{ip:ip,name:ip,type:'Device'}:ip;}));if(!all.some(x=>devKey(x)===devKey(payload)))all.push(payload);localStorage.setItem('netvora_saved',JSON.stringify(all))}window.SAVED.push(payload);if(btn){btn.textContent='Saved';btn.disabled=true;btn.classList.add('saved')}render();if(src==='sadp'&&typeof renderDiscovery==='function')renderDiscovery()}
async function loadSaved(){try{let r=await fetch('/api/all');let j=await r.json();window.SAVED=j.saved?.devices||j.saved||j.devices||[]}catch(e){window.SAVED=[].concat(JSON.parse(localStorage.getItem('netvora_devices')||'[]'),JSON.parse(localStorage.getItem('netvora_saved')||'[]'),JSON.parse(localStorage.getItem('netvoraSavedIps')||'[]').map(function(ip){return typeof ip==='string'?{ip:ip,name:ip,type:'Device'}:ip;}))}let local=[].concat(JSON.parse(localStorage.getItem('netvora_devices')||'[]'),JSON.parse(localStorage.getItem('netvora_saved')||'[]'),JSON.parse(localStorage.getItem('netvoraSavedIps')||'[]').map(function(ip){return typeof ip==='string'?{ip:ip,name:ip,type:'Device'}:ip;}));local.forEach(d=>{if(!window.SAVED.some(x=>x.ip===d.ip))window.SAVED.push(d)});
let _seen={},_clean=[];(window.SAVED||[]).forEach(d=>{if(!d||!d.ip)return;let k=String(d.ip).toLowerCase();if(_seen[k]){let o=_seen[k];Object.keys(d).forEach(f=>{let v=d[f];if(v==null||v===''||(Array.isArray(v)&&!v.length))return;if(f==='brand'&&(o.brand==='Other'||!o.brand)){o.brand=v;return;}if(f==='model'&&String(v).length>String(o.model||'').length){o.model=v;return;}if(!o[f]||(Array.isArray(o[f])&&!o[f].length))o[f]=v;});}else{_seen[k]=d;_clean.push(d);}});
window.SAVED=_clean;try{localStorage.setItem('netvora_devices',JSON.stringify(_clean));localStorage.setItem('netvora_saved','[]');localStorage.setItem('netvoraSavedIps','[]');}catch(e){}
renderSaved();render()}
function renderSaved(){let q=(document.getElementById('savedSearch')?.value||'').toLowerCase();let list=(window.SAVED||[]).filter(d=>!q||JSON.stringify(d).toLowerCase().includes(q));let out=document.getElementById('savedOut');if(!out)return;let cell=v=>esc(v&&String(v).trim()?v:'—');out.innerHTML='<p>'+list.length+' saved device(s)</p>'+(list.length?'<div style="overflow:auto;border:1px solid #cfe3d8;border-radius:10px"><table style="border-collapse:collapse;width:100%;font-size:14px"><thead><tr style="background:#0e3b2e;color:#fff"><th style="text-align:left;padding:8px">IP</th><th style="text-align:left;padding:8px">Name</th><th style="text-align:left;padding:8px">Type</th><th style="text-align:left;padding:8px">Brand</th><th style="text-align:left;padding:8px">Model</th><th style="text-align:left;padding:8px">Serial</th><th style="text-align:left;padding:8px">MAC</th><th style="text-align:left;padding:8px">Ports</th><th style="text-align:left;padding:8px">Status</th></tr></thead><tbody>'+list.map((d,ri)=>'<tr style="border-top:1px solid #d7e3ef;background:'+(ri%2?'#f2f7fc':'#ffffff')+'"><td style="padding:8px"><a href="http://'+cell(d.ip)+'" data-open-ip="'+cell(d.ip)+'" title="Browser mein kholein" style="color:#0b5ed7;font-weight:700;text-decoration:underline">'+cell(d.ip)+'</a></td><td style="padding:7px 8px">'+cell(deviceLabel(d))+'</td><td style="padding:7px 8px">'+cell(d.type)+'</td><td style="padding:7px 8px">'+cell(d.brand)+'</td><td style="padding:7px 8px">'+cell(modelFromSerial(d.serial,d.model))+'</td><td style="padding:7px 8px">'+cell(d.serial)+'</td><td style="padding:7px 8px">'+cell(d.mac)+'</td><td style="padding:7px 8px">'+cell((d.ports||d.open_ports||[]).join(', '))+'</td><td style="padding:7px 8px">'+cell(d.status||'Saved')+'</td></tr>').join('')+'</tbody></table></div>':'<p>No saved devices yet. Scan kar ke Save dabayein.</p>')}
document.addEventListener('click',e=>{let a=e.target.closest?e.target.closest('[data-open-ip]'):null;if(a&&a.closest('#savedOut')){e.preventDefault();let ip=a.getAttribute('data-open-ip');fetch('/api/open-device',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({ip:ip})}).catch(()=>window.open('http://'+ip,'_blank'));}});
document.addEventListener('DOMContentLoaded',()=>{let scan=document.getElementById('scanTab');let out=document.getElementById('scanOut'),free=document.getElementById('freeOut');let sadp=[...scan.querySelectorAll('.card')].find(c=>/SADP|Discovery/i.test(c.textContent));if(sadp&&out){scan.insertBefore(out,sadp);if(free)scan.insertBefore(free,sadp)}let tools=document.getElementById('netvoraScanTools');if(tools&&scan&&!scan.contains(tools))scan.appendChild(tools);document.querySelectorAll('body > .card, body > section:not(.tab)').forEach(el=>{if(scan&&/Scan tools|confidence/i.test(el.textContent))scan.appendChild(el)});let seen={};document.querySelectorAll('nav button').forEach(b=>{let k=(b.dataset.tab||b.dataset.page||'')+'|'+b.textContent.trim().replace(/^[^A-Za-z]+/,'');let txt=b.textContent.trim().replace(/^[^A-Za-z]+/,'');if(seen[k]||seen['txt:'+txt])b.remove();seen[k]=1;seen['txt:'+txt]=1});tab('home');loadSaved()});
</script>"""

class H(BaseHTTPRequestHandler):
    def send_json(self, obj, code=200):
        b = json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        u = urlparse(self.path); q = parse_qs(u.query)
        if u.path == "/api/network": return self.send_json(network_info())
        if u.path == "/":
            b = (HTML.replace("/*netvora-extra-marker*/", EXTRA_JS)).encode(); self.send_response(200)
            self.send_header("Content-Type","text/html; charset=utf-8")
            self.send_header("Cache-Control","no-store")  # WebView must never serve a stale UI after update
            self.send_header("Content-Length",str(len(b))); self.end_headers(); self.wfile.write(b); return
        if u.path == "/api/version": self.send_json({"name":"Netvora","version":VERSION,"version_code":VERSION_CODE}); return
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
            if u.path == "/api/scan":
                if data.get("start") and data.get("end"): self.send_json(scan_range(data["start"], data["end"]))
                else: self.send_json(scan(data.get("cidr","192.168.1.0/24")))
                return
            if u.path in ("/api/nvr/cameras","/api/nvr/test","/api/update/apply"): self.send_json(nvr_cameras(data.get('brand'),data.get('ip'),data.get('port'),data.get('username'),data.get('password')) if u.path=="/api/nvr/cameras" else test_camera_login(data.get('brand'),data.get('ip'),data.get('port'),data.get('username'),data.get('password')) if u.path=="/api/nvr/test" else apply_update()); return
            if u.path == "/api/bitrate":
                self.send_json(measured_bitrate(data.get("ip"), data.get("brand"),
                    data.get("username",""), data.get("password",""), onvif_call)); return
            if u.path == "/api/switch/snmp":
                self.send_json(snmp_uplink(data.get("ip"), data.get("community",""))); return
            if u.path == "/api/switch/specs":
                self.send_json(online_switch_specs(data.get("model"), data.get("confirm") is True)); return
            if u.path == "/api/open-device":
                ip = str(data.get("ip","")).strip()
                try: ipaddress.IPv4Address(ip)
                except Exception: self.send_json({"error":"valid IP nahi"},400); return
                import webbrowser; webbrowser.open("http://" + ip)
                self.send_json({"ok":True,"url":"http://" + ip}); return
            if u.path == "/api/update/download":
                info = check_update(); url = str(data.get("url") or info.get("exe_url") or "")
                if not url.startswith("https://github.com/mussawarhussainhydari/netvora/releases/download/"):
                    self.send_json({"error":"Update link mehfooz nahi laga, roka gaya."},400); return
                dest_dir = os.path.join(os.path.expanduser("~"), "Downloads")
                os.makedirs(dest_dir, exist_ok=True)
                is_setup = url.endswith("Netvora-Setup.exe")
                dest = os.path.join(dest_dir, "Netvora-Setup-v%s.exe" % (info.get("latest") or "update") if is_setup else "Netvora-v%s.exe" % (info.get("latest") or "update"))
                total = 0
                with urllib.request.urlopen(url, timeout=60) as r, open(dest + ".part","wb") as f:
                    while True:
                        chunk = r.read(65536)
                        if not chunk: break
                        f.write(chunk); total += len(chunk)
                os.replace(dest + ".part", dest)
                if is_setup and platform.system() == "Windows":
                    # Launch installer silently; it replaces the installed
                    # app, keeps %APPDATA%\Netvora data, and relaunches.
                    subprocess.Popen([dest, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"],
                                     creationflags=NO_WINDOW)
                    self.send_json({"ok":True,"path":dest,"bytes":total,"installing":True})
                    import threading as _t
                    _t.Timer(2.0, lambda: os._exit(0)).start()
                    return
                self.send_json({"ok":True,"path":dest,"bytes":total}); return
            if u.path == "/api/wol": self.send_json(wake_on_lan(data.get("mac", ""), data.get("broadcast", ""))); return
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
                existing = c.execute("SELECT id FROM devices WHERE lower(ip)=lower(?)", (str(data.get("ip") or ""),)).fetchone() if data.get("ip") else None
                if existing:
                    c.execute("UPDATE devices SET name=COALESCE(NULLIF(?,''),name),type=COALESCE(NULLIF(?,''),type),brand=CASE WHEN ? NOT IN ('','Other') THEN ? ELSE brand END,model=CASE WHEN length(COALESCE(?,''))>length(COALESCE(model,'')) THEN ? ELSE model END,mac=COALESCE(NULLIF(?,''),mac),status=COALESCE(NULLIF(?,''),status) WHERE id=?",
                        (data.get("name"),data.get("type"),data.get("brand") or "",data.get("brand"),data.get("model"),data.get("model"),data.get("mac"),data.get("status"),existing[0]))
                    c.commit(); self.send_json({"ok":True,"id":existing[0],"duplicate_prevented":True}); return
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

_instance_lock = None

def _single_instance():
    """True if we are the first Netvora; else focus the open window."""
    global _instance_lock
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", 47821)); s.listen(1)
    except OSError:
        s.close()
        if platform.system() == "Windows":
            try:
                import ctypes
                hwnd = ctypes.windll.user32.FindWindowW(None, "Netvora")
                if hwnd:
                    ctypes.windll.user32.ShowWindow(hwnd, 9)  # SW_RESTORE
                    ctypes.windll.user32.SetForegroundWindow(hwnd)
            except Exception:
                pass
        return False
    _instance_lock = s
    return True

def run_desktop():
    """Proper desktop app: own window, own taskbar icon, no browser."""
    import threading
    if not _single_instance():
        return
    db().close()
    server = ThreadingHTTPServer(("127.0.0.1", 0), H)  # random free port
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        import webview
    except Exception:
        # WebView2/pywebview unavailable: tell the user plainly instead of
        # silently opening a browser.
        msg = ("Netvora desktop window nahi khul saki. Microsoft Edge "
               "WebView2 Runtime install kar ke dobara chalayein: "
               "https://developer.microsoft.com/microsoft-edge/webview2/")
        if platform.system() == "Windows":
            try:
                import ctypes
                ctypes.windll.user32.MessageBoxW(0, msg, "Netvora", 0x10)
            except Exception:
                print(msg)
        else:
            print(msg)
        server.shutdown()
        return
    webview.create_window(
        "Netvora", "http://127.0.0.1:%d/" % port,
        width=1280, height=840, min_size=(900, 600))
    try:
        webview.start(private_mode=False,
                      storage_path=os.path.join(DATA_DIR, "webview"))
    finally:
        server.shutdown()  # clean shutdown kills the hidden backend

if __name__ == "__main__":
    if "--browser" in sys.argv:
        db().close()
        print("Netvora v%s (dev browser mode)" % VERSION)
        print("Laptop par:  http://127.0.0.1:8765")
        ThreadingHTTPServer(("127.0.0.1", 8765), H).serve_forever()
    else:
        run_desktop()
