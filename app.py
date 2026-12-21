#!/usr/bin/env python3
"""AinV Solution - CCTV / network / ZK site assistant.
Windows desktop: AinV-Solution.exe opens its own AinV Solution window (pywebview /
Edge WebView2) - no browser, no localhost page for the user. The HTTP
backend below runs hidden on 127.0.0.1 on a random port and only the
AinV Solution window talks to it. Dev fallback: python app.py --browser
serves http://127.0.0.1:8765 for testing.
Data (site_ai.db + WebView profile with Site Vault localStorage) lives
in %APPDATA%\\AinView on Windows so it survives EXE updates.
Camera passwords are used only for the ONVIF request you start; never saved.
"""
import base64, hashlib, ipaddress, json, os, platform, re, socket, sqlite3
import subprocess, sys, urllib.request, uuid; from nvr_tools import discover_sadp_onvif, nvr_cameras, test_camera_login, collect_nvr
from bandwidth_tools import measured_bitrate, snmp_uplink, online_switch_specs, snmp_mac_table
try:
    import laptop_tools
except Exception:
    laptop_tools = None
try:
    import full_control
except Exception:
    full_control = None
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
import atexit
try:
    import temporary_mode as _temp_mode
except Exception:
    _temp_mode = None
TEMPORARY = bool(_temp_mode and _temp_mode.enabled())
TEMP_DIR = _temp_mode.make_temp_dir() if TEMPORARY else ""
if TEMPORARY:
    atexit.register(lambda: _temp_mode.wipe_temp_dir(TEMP_DIR))

BASE = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else os.path.dirname(os.path.abspath(__file__))
VERSION = "1.5.12.52"
# Display version stays on the 1.5.12.x line; update detection and Android
# install-over use this ever-increasing code (v2.6.1 was 261, v2.6.2 was
# v1.5.12.9 internal versionCode 271
VERSION_CODE = 314
EXTRA_JS = ""; ping_ms = lambda host: -1; traceroute_lines = lambda host: []; wake_on_lan = lambda mac, broadcast="": {"message": "Network tools module unavailable in this install; download the latest AinV-Solution.exe."}
try:
    from net_tools import EXTRA_JS, ping_ms, traceroute_lines, wake_on_lan, network_info
except Exception:
    pass
def _migrate_legacy_data(new_dir, legacy_dir):
    r"""AinV Solution rename: copy %APPDATA%\Netvora data to %APPDATA%\AinView
    once (db + WebView profile/Site Vault). Never deletes the old folder."""
    try:
        if os.path.abspath(new_dir) == os.path.abspath(legacy_dir):
            return
        if os.path.exists(os.path.join(new_dir, "site_ai.db")):
            return
        if not os.path.isdir(legacy_dir):
            return
        import shutil
        os.makedirs(new_dir, exist_ok=True)
        for name in os.listdir(legacy_dir):
            src = os.path.join(legacy_dir, name); dst = os.path.join(new_dir, name)
            if os.path.exists(dst):
                continue
            if os.path.isdir(src):
                shutil.copytree(src, dst)
            else:
                shutil.copy2(src, dst)
    except Exception:
        pass

def _normal_data_dir():
    env = os.environ.get("AINVIEW_DATA_DIR") or os.environ.get("NETVORA_DATA_DIR")
    if env:
        return env
    if getattr(sys, 'frozen', False) and platform.system() == "Windows":
        appdata = os.environ.get("APPDATA") or BASE
        new_dir = os.path.join(appdata, "AinView")
        _migrate_legacy_data(new_dir, os.path.join(appdata, "Netvora"))
        return new_dir
    return BASE

NORMAL_DATA_DIR = _normal_data_dir()
# Temporary Mode: saara data temp folder mein, normal data folder
# (Site Vault / saved / snapshots) bilkul touch nahi hota.
DATA_DIR = TEMP_DIR if TEMPORARY else NORMAL_DATA_DIR
try:
    os.makedirs(DATA_DIR, exist_ok=True)
except Exception:
    DATA_DIR = BASE
DB = os.path.join(DATA_DIR, "site_ai.db")
# One-time migration: copy the old site_ai.db that sat next to the EXE.
try:
    _old_db = os.path.join(BASE, "site_ai.db")
    if not TEMPORARY and DATA_DIR != BASE and os.path.exists(_old_db) and not os.path.exists(DB):
        import shutil; shutil.copy2(_old_db, DB)
except Exception:
    pass
def _temp_pin_hash():
    h = _temp_mode.pin_hash_from_args() if _temp_mode else ""
    if h:
        return h
    try:
        with open(os.path.join(NORMAL_DATA_DIR, "temp_pin.json"), encoding="utf-8") as f:
            return str(json.load(f).get("pin_hash") or "")
    except Exception:
        return ""
TEMP_GATE = _temp_mode.PinGate(_temp_pin_hash()) if (TEMPORARY and _temp_mode) else None
UPDATE_URL = "https://raw.githubusercontent.com/mussawarhussainhydari/netvora/main/version.json"

# --- Phone/laptop sync v1 (same Wi-Fi) ---
# Laptop UI pushes its bundle here (loopback); phone exchanges bundles
# over LAN with a pairing token. Vault inside bundle stays AES-GCM
# encrypted; token/code stored only as SHA-256 hashes.
import secrets as _secrets, time as _time
_SYNC_FILE = os.path.join(NORMAL_DATA_DIR, "sync_state.json")
def _sync_load():
    try:
        with open(_SYNC_FILE, encoding="utf-8") as f: return json.load(f)
    except Exception: return {}
def _sync_save(state):
    tmp=_SYNC_FILE+".tmp"
    with open(tmp,"w",encoding="utf-8") as f: json.dump(state,f)
    try: os.chmod(tmp,0o600)
    except Exception: pass
    os.replace(tmp,_SYNC_FILE)
def _hash(v): return hashlib.sha256(str(v).encode()).hexdigest()
def _lan_ip():
    try:
        sk=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
        sk.connect(("8.8.8.8",80)); ip=sk.getsockname()[0]; sk.close(); return ip
    except Exception: return "127.0.0.1"
def _is_loopback(handler):
    return handler.client_address[0] in ("127.0.0.1","::1")

def db():
    c = sqlite3.connect(DB); c.row_factory = sqlite3.Row
    c.executescript("""
    CREATE TABLE IF NOT EXISTS sites(id INTEGER PRIMARY KEY, name TEXT, location TEXT, notes TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS devices(id INTEGER PRIMARY KEY, site_id INTEGER, name TEXT, type TEXT, brand TEXT, model TEXT, ip TEXT, mac TEXT, location TEXT, status TEXT, notes TEXT, updated TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS faults(id INTEGER PRIMARY KEY, site_id INTEGER, device_id INTEGER, title TEXT, detail TEXT, solution TEXT, status TEXT DEFAULT 'open', created TEXT DEFAULT CURRENT_TIMESTAMP, closed TEXT);
    CREATE TABLE IF NOT EXISTS device_groups(id INTEGER PRIMARY KEY, name TEXT, ips TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP, updated TEXT DEFAULT CURRENT_TIMESTAMP);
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

HIK_OUI = {"44:19:B6","C0:56:E3","4C:BD:8F","A4:14:37","BC:AD:28","E0:CA:3C","F8:4D:FC","54:C4:15","D4:E8:53","24:28:FD","94:E1:AC","18:68:CB","28:57:BE","44:47:CC","98:8B:0A","B4:A3:82","BC:BA:C2","C4:2F:90","FC:9F:FD","00:BC:99","04:03:12","08:3B:C1","10:12:FB","3C:1B:F8","08:54:11","08:A1:89","08:CC:81"}
OUI_BRAND = {o: "Hikvision" for o in HIK_OUI}
OUI_BRAND.update({"3C:EF:8C":"Dahua","A0:BD:1D":"Dahua","4C:11:BF":"Dahua","E0:50:8B":"Dahua","90:02:A9":"Dahua","B4:4C:3B":"Dahua","6C:F1:7E":"UNV","48:EA:63":"UNV","E4:24:6C":"UNV","00:17:61":"ZK","00:0E:8F":"Wisenet / Hanwha","00:16:6C":"Wisenet / Hanwha","28:18:FD":"CP Plus","5C:35:48":"CP Plus","F0:F9:5D":"CP Plus","F8:20:97":"CP Plus"})

def http_probe(ip):
    """No-credential web title/server hint for brand/model. Never sends a password."""
    try:
        req = urllib.request.Request("http://%s/" % ip, headers={"User-Agent": "AinV Solution"})
        with urllib.request.urlopen(req, timeout=1.5) as r:
            body = r.read(65536).decode("utf-8", "ignore")
            server = r.headers.get("Server", "") or ""
    except Exception as e:
        body = ""
        server = ""
        hdrs = getattr(e, "headers", None)
        if hdrs:
            try: server = hdrs.get("Server", "") or ""
            except Exception: pass
        try:
            body = e.read(65536).decode("utf-8", "ignore")
        except Exception:
            pass
    m = re.search(r"<title[^>]*>([^<]{1,120})</title>", body or "", re.I)
    title = re.sub(r"\s+", " ", m.group(1)).strip() if m else ""
    return title, server

def identify_device(d):
    mac = (d.get("mac") or "").upper().replace("-", ":")
    ports = d.get("open_ports") or []
    text = " ".join(str(d.get(k) or "") for k in ("hostname","model","title","banner","scopes","deviceType")).lower()
    brand = OUI_BRAND.get(mac[:8], "")
    if not brand:
        if "hikvision" in text or "ds-" in text or (8000 in ports and (554 in ports or 80 in ports)): brand = "Hikvision"
        elif "dahua" in text or 37777 in ports: brand = "Dahua"
        elif "uniview" in text or "unv" in text: brand = "UNV"
        elif "wisenet" in text or "hanwha" in text: brand = "Wisenet / Hanwha"
        elif "cp plus" in text or "cpplus" in text: brand = "CP Plus"
        elif 4370 in ports: brand = "ZK"
    d["brand"] = brand or d.get("brand") or "Other"
    if re.search(r"nvr|network video recorder|ds-7[6-9]|ds-8[6-9]|ds-9[0-9]", text): d["type"] = "NVR"
    elif re.search(r"dvr|xvr|digital video recorder|ds-7[0-3]", text): d["type"] = "DVR/XVR"
    elif re.search(r"ipcamera|ip camera|ipc[-0-9]|ds-2c|ds-2d|ds-2p|cs-|camera", text): d["type"] = "Camera (IPC)"
    elif d.get("type") in ("Camera/NVR", "Camera/NVR (possible)", "", None):
        d["type"] = "Unknown type (Camera/NVR?)" if (554 in ports or 8000 in ports or 37777 in ports) else guess_type(ports, d.get("hostname",""))
    return d

def scan_hosts(hosts):
    if len(hosts) > 1024:
        raise ValueError("Scan range too large. Keep it to at most 1024 IPs.")
    def check(ip):
        if not ping(ip): return None
        ports = [p for p in (80,443,554,8000,37777,4370,161,22,23,34567,445,3389,8899) if port_open(ip,p)]
        try: host = socket.gethostbyaddr(str(ip))[0]
        except Exception: host = ""
        return {"ip":str(ip),"hostname":host,"open_ports":ports,"type":guess_type(ports, host),
                "mac":"","model":"","serial":"","status":"online","brand":"","title":"","banner":""}
    with ThreadPoolExecutor(max_workers=32) as ex:
        devices = [r for r in ex.map(check, hosts) if r]
    macs = arp_table()
    for d in devices: d["mac"] = macs.get(d["ip"],"")
    def probe(d):
        if 80 in (d.get("open_ports") or []):
            title, server = http_probe(d["ip"])
            d["title"] = title; d["banner"] = server
        return identify_device(d)
    with ThreadPoolExecutor(max_workers=16) as ex:
        devices = list(ex.map(probe, devices))
    used = {d["ip"] for d in devices}
    free = [str(h) for h in hosts if str(h) not in used]
    return {"devices":devices,"free_ips":free,"used_count":len(devices),"free_count":len(free)}

def scan(cidr):
    net = ipaddress.ip_network(cidr, strict=False)
    return scan_hosts(list(net.hosts()))

def scan_range(start, end):
    a = ipaddress.ip_address(start); b = ipaddress.ip_address(end)
    if int(b) < int(a): raise ValueError("End IP is smaller than Start IP.")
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
    raise RuntimeError("No ONVIF reply (%s). Is ONVIF on in the camera? Are the username/password correct?" % last)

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
    return {"ok":True,"new_ip":new_ip,"note":"The camera may restart on the new IP. Scan again after 1 minute."}

def check_update():
    try:
        with urllib.request.urlopen(UPDATE_URL, timeout=8) as r:
            remote = json.loads(r.read().decode())
    except Exception as e:
        return {"current":VERSION,"error":"Could not reach the update server (check your internet): %s" % e}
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
    if not info.get("update_available"): return {"ok":False,"error":"No new update is available."}
    url = info["download_url"]
    if not url.startswith("https://raw.githubusercontent.com/mussawarhussainhydari/netvora/"):
        return {"ok":False,"error":"The update link did not look safe, so it was blocked."}
    with urllib.request.urlopen(url, timeout=20) as r: code = r.read()
    compile(code.decode(), "app.py", "exec")  # syntax check before replacing
    me = os.path.join(BASE, "app.py")
    if os.path.exists(me):
        with open(me + ".backup", "wb") as f: f.write(open(me,"rb").read())
    with open(me, "wb") as f: f.write(code)
    return {"ok":True,"note":"Update done. Close AinV Solution and run AinV-Solution.bat again. Your site data is safe."}

LOGO_DATA_URI = "data:image/webp;base64," + (
    "UklGRipsAABXRUJQVlA4IB5sAABwOQGdASqAAYABPo06lkelIyIhMNc76KARiWpu372JlK3ulrj31f7J+kryT3vfSMo/bt2R5vb9"
    "v/P/Y33Xf0v/dewJ/XvLN/dD3gfuf6hv2+9Z//serr/H+od/jP+v1pfoS/uv6y//u9mL+5f9j93Pa0////d9wD//+2n/AP//q/vn"
    "X8X/0vCf86+4/4PC17M8zfuY/b/yPt2/v++v9b/pfQI9vf73fSbpf+f1CPez8D/zf8r68f5nmh/Af7f2AfML/zeFr+M/6vsCf0z/"
    "PesT/s/uL6Kv2z/j+wl+xvp5f/////C/94P///4PiG/c3//qdqlo238gc7dcwhZ2s6z9fTcvHHiDojGCqUX0t0sZFVJUtG2/kSVL"
    "kQiQpua//WlRf///8qqBNgaC6dvk/nUX5AnF8iSLeZtO3tZ0dxJh0kvvkl0P1RTYpOC8Po8UO2/ejz/R54v//+AACl3fXir3B7er"
    "fnM6jXz7o6rrcB0IyzFRJtK2Z2/uUkKh1sRma/pRg/hwZbuBmXL0LPxb0UxJ0ZRmjJcv3xcYMqrua52ooT59i5jli/ZhNjWk/8HD"
    "su2lKO4CMu+7VAEY+9ANNEkOEn7+4J7xxsyfk5+W03/pu7zZANFU7w6rYYzVKubV87FDtsRHMttAwPy9tUSjhyEQJ6qwC7WrjW8+"
    "zyW32jMW/zkZVoPyg+EgHHbnrR4ihw2/SxlUliUo76QcUUjBGBdPU8/GjKRTH3UqjjRECQ7gNRGXM7mxWmNJ1Wlnb7JOu2kIlO5N"
    "NvEIgloX8ERlbHrl2MHl/1Uf5HbzIWrPLWE7GMColKIn2fdnDJkJyddV+mLVqpUcukRLnIiamIFmrNcsdWldr2VbGympPPZq5R7f"
    "NHg+Bkut/4bwwFE6EBPmWliK1K7TJqWlpWtvDTaTJAQQF4Y2wVKnkdWOdJKMJj+80BmWKp7E0IlFZTFRJ8LAuJ/V7QT9fPkZqB2S"
    "utgpTskD+4e86dbiexL79gpfbabvLK3JRp1HT7xj8xJzDRZ39AC3FMIM4CSahwoE7+8YxhTauOfNsZMvZtTmraWm+jbq19QJ8zDe"
    "gLOoPK5McYtMt1Wx2s7Og4L2ySKpXfTv52QjIiarm+bmX/90cPy2te6LHsU4a/hsbx9gZVZKnwCpLGdtPO2zQQR1LeXnLjJyO1A3"
    "prjU+o2G5ALPtLpTjfoQXWyRO9+2tRnscIWi2Ce2xcbjKMJBlrs9KNaixypI6nNs4l8YKQWog4TOEE6ZT41J9x1+5+x7nzcEFW3s"
    "GGrgp7PDk3ej5I1KO7Wuz3WGBCE1eNnhp7ZTjzj8tDB4Sjoj57JWDBg8bAFogXWM5bJP8jpfPMLZpiznW7o8p9ZBUaM1cisjuXli"
    "ixcAIqBUgYrBHGshoUXGeAdnBoPwj+KcWOVFcnUPHvCNsZjuoU9vphmXTf6FWAtLnC6MgipzzlmdP/Ud/PpEjQAt82FiMC6OHlr1"
    "vDqv4cdw6NjlnT37q7bS1xAdXAxPVbEXAIheNdXSLeiReHJ+SwIFT82zi09ny034qB4maf9TjWfYKwtoGqMP/A8QAx4YE4rX47yC"
    "IgojNR3HJ9+z3WI/ySDzK2Jkhvh3lzKWf+ohAT9q4uTm2VjmZrzN2ALehNZXgTixTtKCR6CS8JR/4/uZ8SAEk+YmfRysWG9iXVS5"
    "ySZ44KyjlGdKVKpuCVMp4E6YiP6Pip20ylQGrvjgdI5u/pD8r6zsKAOIg9nEPWYr6pDhmbXaZ9R8GrfJvc+J3yzWkTaSZy39dLBY"
    "FnX7x6Qw3GZV0PytURnnffTiDHbac18tmPUYnpxZjKu5CGQ8Omw+bPTK23LmXF8JnIT9LOTCJJ5m4K5f/cSfhNedi+S1jn06aqKX"
    "VOy2v+ACz+lo+tjQcP2mEz1I+yn6sEUuEE2qUJJSRB7vWUdYzzZMzKOTCG0kRR8qg8uKqxvDUTFkdsi+SB/+uywAsRjZDX9YCG8W"
    "FvB9Fxez3nJnqRT3pxCsWzWScLy98Z4DcXHBRQWgBptVjPpwbaqqwDfbMclvx8/kBepN0Ej0c3B2h2tiXurWoS5tlnai1m358E3u"
    "ulGoEpE1RDCWXSMAG8LaG/4MQyxdAWP/y2Ms7mccx1wOl9shY/eAf86D9+9q4u8J7ALIdAcrXyPpFS0DVV8S0teHe+x989YM1ahj"
    "+Gxuj7rtbi0DmOO3ADKJrH2V5ugWDyzz5E+iLLXv7+OBR1snV5qKkrXWb+IDC7mvA5Cbn2Et7yYqGY6rxVkG7VBERpDibkW1a/dt"
    "rD8XZYiH8cUTtXLTWlstg1BBT1mRKI7QCujDycuxZPzR90dwp6J1uwNpMocM5YYet4pd3O75oDtVWa6SIgdsGVCgEWOTex/UUFGr"
    "4qyDhMM5vceOl/9Zxrnp/z7/krgimfIncHCsGKLTcEq/7UtCN8/RmRmVjg57P2No4ul3K7Wt8pegp/ODKXuED+2PmxUG9Z+gwoaL"
    "1ymlajmsTcHeXLO+a5ti4j177yjQ/oc2tn/BDQJ6SNDLzbDxQUQZt4mR/f89hjlvf28rh9satn5UC+J/RWk3xjlcbS3ZN6tgOLzM"
    "W2YQDu5DXwn9DicKTm1lTQzr5g5T34WrFXiiu2aEDSMlWBuneUzH70RH6oCSG8cMdRmXJc0hyUra7C9dxZKq1yhPcAxpGBaLnXKK"
    "xTekYxnMEHPWr3D763fKkVv+tx8EUPNs7aKqk5xOymwFBCSnWX/6b/8L3Fzu4zHydyXxfVa9VkkWuMTUIDIJNy0/dA8a2hZpVXOu"
    "QDMbJNs4ktCHOzITSRG0sHcLkpGdORZq4AuFrFq11UV0r15WPcY5yqJ12z3KsQeY/CsCD1jal3876VNL9IPcOCg0NW28rci7CHkY"
    "lxnrKL7qJLPCcTrDespLMY4Ugygzy40SaqLuUXO1CF5PB54jF2c0M0Ae/TekHFqpMrXXV0gKQ0AvIiOolSEazZu/ZaTa8cNsmtAI"
    "rojw4fQ39HAtDxPujMmh0v6PpMhhMPPHG3yST/F+vHV9OmJuIUFbVcaoc8L2ijxTAl0l70TRZe4GIVf1TnKMmP88DXVAmUnxTEhv"
    "LgPK36Ba1ZONBUTFPy3O6eJYmVP3dog845LzuGQythrB/73DLTEQgfnQtrr96f98742LrVEeLKDti3G4TC0qcOGrlI613oFbdnWI"
    "9PhYdBB3ftHFA//yvtgrB0vxqOB9dWLhfXMu6XJ7hcP8SZhFqsNKcPIkqktYQedMnxjqdp22N9geF28XwUXRiC+JOlZuYMvUcCfs"
    "bwMDPTFcUO9+lJvgn/6PI1+lp2mSpfqlo238yrE3GkO3I8/b3TwHJ4bW+WYc8NdtPM1gaHr9bHf7h4oIAAD+/K0VBUqFtGdYJTpl"
    "zQ52gO3x/8+2y48z3RFO8ghf+Xw3//TEG6qbSE6lfZZktKIT/vRT4syLt+zs/0BFIDJ/c4XJoaA2ynpRBu2YFPOFUwZBDVkZtgtI"
    "t3ffZiJNXy3qFEwLpTHzI1b/zfidYW5J7Ww8xtCQZdocrYcjcwTwn5xPdVCsz5iQdNFS+libfp3P2gaccy17AqH7f2wiWBEwdJWz"
    "vluCtIEs+giPQGLlFgAFMaJ7y7XDzU+gfxHB9m4wIkN0ep2VGNWFbtnmfc7ZAxx+/S6ce7twXc5+818l/OUlEw+bu3+1GTFBI5EN"
    "3kKiMeBqq0+Pow+3Pp/b7cwcO6tA7If1lN/eIHNUVARACOL3Mcwf2ayWWqIAABRJNs3lXgRfv1+1z++pW9msPsZgDzp2C8tuaanz"
    "ox3OYC16/DfnteiOp1mXNKQyiyaa9HVYiIcfBzOkC+7MBXPpM9UbRa3n291bBR2o182aWszBrUyb4g2vIm32sJQ7YkyI8gq/N13r"
    "YtS0Qos4nYPohUxHns+flmKNKQEwZmnG24ppJ8l+tWWYaiiH4RUJLRTsqbtcQ0YpNtOOXfwhzaG2H5M1g0Urm5htkhy5RYUzbY58"
    "oc1a2YhmS6spzOPYgSWrB+xj44GBvVcixT/Hg69SjHV/UnHnrCk9LhY4R6ipIqtErai8lome3uyAzS+VvqXG4ZsTr/Z7igeuNaR4"
    "w1Fw1YfJVWoBTKwXIw7w60MjOaaWfxt4BacRBFfETDPR5ZecbFDMMAGhqfuXikc4fxHrA4wcqr3i4nAEWMsb9NINmN+BurgXrsgc"
    "wvZo2qIuhk3BLNNhX9MHoRtR6L/kEljTpO5eoOpyDREm6jaMZK9b+VlFve3Oshx1lDnwcW7NDJJdveAUPZkR+kcz641r//waVZXw"
    "qWX5ib4M/fXXoRfdyNzFnSNvV9Vu6NHIw54K1RD1xiMdbl4Hcbf3tRf4lOfv8UWR9ePGsvvVFJ2gpBlmhzCHFemPTobcrVdzYDyu"
    "OWgmdeYnl7g30FuVeRUW5f/FVgSrp3zI+k5edYidvkN26dbTFN/LlW0LujVD+onfH8x+Z08RJQqdBidKeBfexVGoU+6F+APSq4NM"
    "CEBOgdjAXT3/GxsnteQUy10OUAar9eEy/fMsuyc0zvMGviZcjyOnrvIrpIsJu7yBL/KHD0OCyreB+Ou+ln9C7xeB7miSpAJ9Go7w"
    "4P3J9I3SfCjcmp5ZpGxq7/efbwcYwfo2odhD+SP2Lf70yoUrudIWW4q17TCzXjDkXTNUmib5Rnku+d1Xv+ySWy8Vui8odpxFYQAW"
    "DnU/w2Ie8AsjwiMHX3T/wrUtgaNRbNmVBX66O/YHye7Mqi153D6QMZm5xuBIrnWI7QQniVnI5bhrAkymRnxj4DP+iROjB0+bfuqN"
    "os6tu/HuAGiWfOQvIE9mMwGJzp9b7Ts4o2t5XR9QiF/kFMaUBrH0a6e9A1uAAWLBa9V3ncW6EN4HY1CegbqbEKvxvRsXCnxXVUlZ"
    "8F+HT9vlrXzk81oJRakBjrkozYd4JC5/PifzNWHY2C7mpwj34IQC93+iJmZgT5UVdMp9vzSWbnxauzmDKUISkj4/jHArXWx79qOS"
    "bfNrFpjSUdup2YdFHKRzHsGRk8LTpETWu0KfDxzl4l3ZgR1lmeAQy6prxRsm702S/79jzm14NMyPVrPzkSFcteDvWthSHLEAbE/B"
    "gsiVRSAX8NGnJQTKRAePIHWzSHq2Tdp3xqHN6E02d4b1T6SsXAyLz5KWfEHHvPGnDjT14IhF31yt9VN23Ho9/PvbaCPqHi3WSrCc"
    "KaPxRrNzyGQBGmkbX6TiBzoGt8MKejKAL4ybNfbfJCuLCVqLdqjwF0qFOHHvDqfq65JJ/G02ndBvUJhbV+tCQivXCnQtYvB+QNH+"
    "vaYPIRqBli+wE8syN/SfIGbEd0g3UCTAbZo7KEP+U43obBCLgwAzmCYNJ0XL7hS/557L5WSY5q1f4evCrzwERmdT6ttFVDdeDtFT"
    "eqy8OQQrJMbz4PVj9pmrccbcVpqP0xarTMNIegFeSCruTGPuWbuCJeRoZg4gGYeqqfe5LQtOIiOGYw81lgjqlvbvUiLsikBK8teC"
    "AFQTbdPEYD08O7BbGKWJhVCwz/74hBqeN49G3BK+ug+vohkNy9kdvPHdzXCWfVQ2w4taoLwiuJvdBo9WaEDDkPoHlADaK2pVfEGr"
    "e90GFoNYQ6xwPHM3VXKHy9P2u1bKQfpmYeout1llnwKDgWClWuuWotO6rdjSEiiSK8SsNZSGqqejUSxNYPaO/soZ0tPIUbVb17Jn"
    "TmVAmrCfAqrwd3tw5rtrH3RtXbtek+iIw3qtaCXLJkiFdlvS96O/JoDw4NrhJJF7iZQAU0U4TSn8vswJLB4yy+Gqete5VgRpAwhM"
    "cI5OwaeYA5qTe5noZGzu9xUMaT9egnZzerLobOtMGOAkdX3R28qxYPABg9SRKV4b49rDr4XM2czs3Q60GOGpOgWIlkYUquFkmm1m"
    "1mykOojx64vidRndwHPK63AZ6FrnZSo3KHQxCD3w7BxI4dq3f+WynIQyJPuTpvHlBL39QrumGZtp+XKZL0EmuDxGvP/wxvD97XPY"
    "+L4cDeNTSYPwjJceyCx6uKaExmbo1Mfir2S7lGZVx3Lw7OW74rMdJsg2u7PoPAZt2DI20gVx0lOqHByn6ZvslY+tq1THUqwqNxfr"
    "n1OZtz7kEr0pDfjrEgoEGgk59S8l9/CSyTgBT2AIYfhUDeaCNH1nVAccFL1U3+eA7bwAu7Jwy7hiRYghkK9jOQXzUKKvdw/mL96j"
    "SFuxWy0qHtjR1TsnY3y7mozcvY/32rnqNLOmE2KsRuCRyvCaFkHkZTgD18F50sbPX+6zBB2lm2Lw2c5SuUcvOoZg0jsZR1n83r5+"
    "qOsRl17oecAXchW1J+dfg5ZmFsT7j6QnpEfmcEKk/Q91Q1bL49NH+wIQW+LxGjZRi09p5PjDYMl8wW073soC7JaEGzU0YvAjAhq9"
    "Y3tdRmrh58EYseDIiBw062jx9AWZlTQLyUpfj+1BRPvHIaGZyIRF+LMiz8tjXH9tRSQaHw4TYPA0GY92zdAwHNHh/MujQyygzEgB"
    "s3qPFh8/DL9YlBay9CbUVj3aMGAo7i5Guam6wmM7VLixfripBPmA58RJaHW2yEfcFYg1DZVAgrpckWy4mKER3lVUsMLoUWhETNKo"
    "FCI2cUXMNdzZVs0TKjKyxZSRTU9QcK4ZmfOAY1YnF48xwqpB60rp8GykxiUxsP4YVUQNdg8JLrkKda8Dx87Qm48iC52UBAwwjOCr"
    "dvB86cpLAjtbkoIvfgp5xxoXSR7shLBj6CIGhG8BFyAP/5b6lk48AwrpLNt5kyezCXIl3xeGQv2xHqZekoG2TbsJQ+W6KkjA4qZI"
    "Si9+zWCpj2cfjgG+GiBD6mn/PJy8Lc19RHAzJXOVqogqi32+1dRzprONEo7zxmgoF4Bm+3SNY3VLgDBkcYabnc8baLSbxmBMBIfL"
    "LfCh0FMYTCoIXptiLYORmKt2sAkXMguuz4IWhy9T5nicRwnPPoGlOB+JnbHrihA3C99vov6VXi5OfXUp93tv5pLuKhtft+v0N5HA"
    "0PJFArECnVukZTxo9iPAZKyd8fppBHaIRRcA9FVmVaaN1wUQrrrmELDaicQfNhVIY6gk5JIue6b2uF/zo5OtFkgfvalEATacagRL"
    "9AjOAZgn6SlPwLDdI6QEG9vvEKrKduFLuCViTUWZUg7+vrpCZb4c9q3jAEyyQG+NqJghfE/3mlRnv+/iWeD2lt/+XHAr7hkWG8yi"
    "jW2ZEPv+27xrr6aR0mLx9U5Ym8tcyZQ4/CtjanOAaSCwrAXXs+nNtDeQIgnb/wQ9pNPgCrOf9iIp70psyteoUy+PnBuouN2EWgQa"
    "eSwvbeYPRfkJt5flNutn4PYQiSFJm2j/pv57qHbphjAbAXAP/gpXm4l7RE+vHAgF795PibJqMrChxUFfzSkth9ePpXRk2903Xcdd"
    "fytqcwpq4Hc/9iiNncXhHo8ZHjyPm0R777ZQpF6FkwLdkOh3kibjlWdY7W1eP09gvG+BrD5MPv2j1yD94Z2ioDVKnbQGP5eNqlRD"
    "diumVIUXRvx6LvXpzQwgj3DPzbfayTEjLdpq1wmw8m8ergrsGCoEa3Tf/c1Wgj0tM9AkNJ+moN0FFY13cB4t0gbaRIXZFpWsLNQ4"
    "g31EHBLAsyQ4hB5wa+adCUVyBTDN72iKuNNQesb5EB/hJcrn/5dj30oeTOUs4Fcg2N0utg/JfC/khMKJp+aHLe7/xJQMwvj/9/Yj"
    "nt6hBj41t7JA+SEkFEHqxwPTOpVpqIuVf1tNAHpCmQ/ltLkuuB6PIW0Uvg193JJljMPLbROlheKWjqs600oMfscYRX3jJnnTGIMv"
    "wuXt6tRD3FJL4BMmdANpTE86DU+zmn5mHViPdnPNFSySCuJrL9ayL4Sujp5Y7nLy9R6JOSUvFbZN/thLvVhIQasqQiNqG/ZpQTB5"
    "2oWOdl369N4swJj5s6e0z92LniTdG3tiPmdIBPxAbVN40QCPMalgyFXHxwQY0GcCzmgdNXdBbTJLjM21JXbTzE0rPbdFyZkx1y7y"
    "zx8T5imKQXAUoHJf0LhAFy+8WN6l9X/oYGYMq3aP//QkrBjoyFMFUSV8E7D7Q3d6BzSlA3NbFrYNf0XnB0sR7zcVwJr8U0F8E7Fh"
    "JituCueW0B2rntV1GcCyr8bRoO0QLe1U0coHbDvlZ/nb8aW+yvJRxkmErho0vDIcSVvIYeAeQ1OPEJxPM08D6SaYlexLi7hLEDhV"
    "uvWgp62NZAyOPdtXMKK2QCwmZzBZO+wJJSmyX53W6+swHlfbTbYUMuK2mEkRxAKudfbTu4AUq1K+Uq647JQCxRjgPpfnJsRGQrI8"
    "h/R5AEZZpbgRdA8XcfpJELaQH4wobEBS8/Ih1LhQ+jKuAcx6c/flLxI7mTMgcPcxU3cKKPaSYyiigZzzIQqaOXyhiuNk1beLZaaZ"
    "l9ezVlp1a/E3YDKES+f/M3E/LP46ZHD//eun+vXMXfv7J14Ec+N/vS0quQOfrGRvktj0wVO3CztTyS5dlc3NdeuZSaOOQxc7NSfo"
    "H7nPahxary9tIxZdSPM2F7k5oYQ9AC8I7Jy6s0+j5NufrJbF4Sslo+ylxwdpbPjY0lYJwOb8eamJxKTZ23LncF5RcCtwvl2j//br"
    "PNbRZutQcn97m4HBAmQ7IGzxJVk7PuW4Z7CvCDtQwy08rPU/u2bbzPJoGUU2Q+jsu0ZEqnPpFDEnKD2q53ZS/EXRQkpM6ymfXGg1"
    "uscPI9lRUWrCck2WJ35zwxTnBEuQqUzNI60NEGtUstFQikL0a424okseAaiGG2uB92do0YukXxkXEN9RP1tbX8WM1t3MS/fi1ani"
    "EEW7+JCPPtX4H8Q2ejNUuZsma5KQx/kf834WxjU/tDMX2mUnMzYdoj62o2teO2Cf3N/oM2vsn0uVL6d/CES4ZtOQO/XzuFWKl+3U"
    "IHDhFEs+SXY25FC/iq5DiaxOBgAM8MmKLd9VAP1LyNqj0E3HrL98O7SO0GrylHSfvszCkRD3YbPxcFOVG2O0eK0IeYXb+AwLFBon"
    "DtZj2W4R8VjgO+OYc+6JJKnCklfyR7OlJm8q8aoSVlXH2idUd8Nip+AdEHAT5qIw5LdSG6OZbmezlORZDgsOR/MlwBpFPgkoORJx"
    "WgPuQuOTBp9gf8ZgTf3vWh0GvtRuA1GInKjVcoJ70MhDKI+XmXhdL8KOTih1pShP5uxUu7iGgLLEXllelZ7RsAlRhLl69wqHiMQE"
    "Ix2O2UhNwBqEBZVFtN6KW6DlZjKKw0UyeLdYnyACSAIeuACfQM0xWmBc32AdBgPO+d7xjeUMstw9OyaNHXTUDxWJ5oGfZfJQXFbE"
    "gRAdtHuM2h936iEsf6MV669cReJ4JfUUNn7RqIKyP9L/Q88SGaKcgvtBiD55mZQQOKcHzg8tE+tV27CX+UlQztRGhHaOhezujFvE"
    "GW4sh7Qezo4Ajjm0ODzFdBc9WKIEpH7d8OCDrsD4+vdUN3XLEkFCL6NE1DjkGC7yjMKQOW2CeIrgFqPqfJcHZyrNb4iYZudmFlVe"
    "PAbWp1viTOAifXhdSEY32GakMye4RX6t0o5HmbLbOREX1+UGqoziMi/RfStb4LHMBus+0Tn1sQsEpO20RjMXo+30AL7pGL9yyePc"
    "JyDOJCuLfSEcRtmeAjAEtfMmXMUZLjhyHQSoyp8qFmyWGdSxeBmYbG/SWWct6SQ23EAio6TUry8I5QXGKy8TfCwX9iTivQin04df"
    "WOAl/KYC/4QiytRppQY41CaDvkjrvMiIQs0VB2dtcDuRGAAUcSaieKLLSOzpDSKMDryLFbAJ8RgjZl9Mr8U/65i4BZdktjiRsHv3"
    "oFR2FCGh3eR8dlw8mFuPHKI3qd4sIDZFGSK3nAMu1qQqfNq3IEjRu946C6m/LBNwC/AzQZGjVoXULZrNhyhJ/SpCdEcmQcBihiCI"
    "80QFKLdn+2GuOcrbuTOHTm0dqWk5ZzeNcMIIpVAntAEd1rGrIXmJpEsiR5pTQwntw+zcQOQXoCHdw/Ohi1F1pwcGsDNdlgRoKDoa"
    "JthWZqkA2FBy4JIDR8/L4AzQFsBQ9cvtbN0sLB1a5EMv9VRjpuVxHag7pNynOMVjokkpLSRAmAR+la+g0YlIEOChaG0yytPDqERM"
    "9lrskY+rGAsrEAyNdChPhGptZZdANvvkNS8bCFzSeZtQkdtJoqF0pO+CCrez7J/UnocaxXGv8VpC3aQZBC0ki/eBYS+4rO9O0cs2"
    "3mkJCOQcNYzx9saCQ2TjV+xeeAj4dHO65qpHjzoQ4F4Rwiausnzvph2vKeRSIpsX4ypJuzCtQA0D/natsSoFWJFQUSnb4F+S5fhp"
    "N1iD3dttPOW9E/3iLIk2VR214TmdS4uBIC9uBtSJPB8KG+aMpisWIY+xb8NKnfOWtArspd9OxrSV0w7nlqOXYQww0+pMderoW76q"
    "AgfUlUpoGj4euycIZTBOCfM3E+VHgMm1JfLidZwqKvWTfkGhDkxeN5EczXtM6wfXTfCo9MGmNv1MCH7LAAYNbMrvUEuJp3JUQ4ew"
    "de2VdS9dC7VOHJvJqy4JrUVg/F0aa7ot8zyHyqC3RJajO9XcW0h+LIWtaCCUFWfbkmNQBRQBSHCeHv7UBhgTAQS6kEaKw0g8Wl5U"
    "l5yCQUK1JtRGbVXui76Axwyk+Vgk0pV75xRhdaEjxb8osAt3zublii0MP/Pc3LFNUvpoYA1Qr3jCUUrZghCznaVdvNTguyO1oTHl"
    "vkrux/SeVPWghAU15bOp/9FMmLhnPUJnD/i8tNXQ0IkRsb3Mb5sHLiDM/ZTd4RiyR+QcBmVKu28FztcB3TgaJDEx7XXS7lmbl6oc"
    "4klOhh4HFytZpEkQ7I54XCJwoCRTv+ZzODuImQ7qwlcsv9KMxMQEz76Pmm3aN1c1uC9MfxzuDrzN36IyYUSwK14BNU/+hqeJV58v"
    "PAo5HJ/7l6Upo35QxWXlLu/Evb7kig0l+Bannuw6XcL0xzL8tc3t3p3Z0uhisThHn3LBxPGsIkROAQF30tHRt4amWCx4wxwKHeBz"
    "cjCTgBVZ4MX8b6mOe0R3L3X0ow471iGwc8z34Ozu/THRfQWWKOFQdYlJok5Lg8RSCEckyx1tbD+E71k78AVsEt+eY2fl790R1cMu"
    "/RIhwHltPXNUcFvKXQbmn1Qe6jueHHnmNN14liSvqv0Lg9rjGDWloMUXXefZH7Hf/EIZzLBjQq1Q66UfexHlIvAppF+STDtNwd0G"
    "bgcHYN/MC9Oeddz9mNhaSV4SFpXDM9AXKVG8RqU3xbM1i6FqVykR44mzNOvPbDfz2icJ/goWhDZrbJhcuOSmAt/0Mr3hehNvdj9u"
    "d7xwUHf2jA2RKH7NUJADEyFPxMg3GTLvTv03v7XSvKa/qXeW0sLoBWvLXlvt1GTT8Ua6KOlsfZHsGcLs4zcIcETzmxk2FxkRvIsg"
    "6ybXV6BCedoAJi4SiTUxUiPxnTx9gAxQ/S1/O05aXb+iN0Ms0K5kQ6Uafdr5JncsOqa4kyg/SGzTFAip0Pz5siqY2SZ/SkvqQXmJ"
    "6z2JpjuLJ+c/GYDhJJ+Kn89vb2tcuy+/fBlQd7GC6xu919JpT4i1asPmn5h0kvBQromEymznuTKRJ+f7LGOyVwPAzF90jHaCvrMM"
    "dGShV0XGFCptZpweWtLxjav/XVKmVwcq6+hW15f/lhz6NBICr262bAoUTT7n05BY1PdHZHjngxY9WEZP89BDmSrtK5TyOzgTRHMh"
    "bFfxvLd2STUYtnUhnba/yC5Nntqo4jRJ2BjRUwNPyhDcckTNiGTQjGiX4N7wiUVw3/q8Romp5uBZnARn42VKblvPJzHb+OFcIjcg"
    "cxlHJB4v6An40RUh9uhNb7d5AoFhIT4Ul24g2+3eWHdJqZSTrUiNS2n7dOlCvrbhQR/VXJi/KxmvDIp9dhM2qfknuOzzrKaWLikE"
    "mZM7iW3J7qfh13rsjUozAbMDbBF65U8V+udHRT+X/juqa1QDTAcMJPiYVLCh1lzAlY4ukguoPdjGw/aN2L3k+AkJXlkdg1cAcgwh"
    "K4IZKLNJHv2z2JN51IDvzvzjZwouR7xZIsPCVr2czAZboTPOsUFV6AFn1TWxj8NWwGBpCPSQhkGkmwxRmWHS93chCesjwcASI+nn"
    "4mB1/hhIpJIHDHwQCECNSukp5ukp5HNNw+ap1vttkdtmG8pPGePB7Mfw1Ahggrf+9yGNSWQsGQH5Y5dNkBDPiLvAKqD7Xcx2a/dE"
    "/u0Nab1KltQDSRazAWBXxKYPVdTVsZZtp1MfIgI7rZUR5NkYeWIeZoAbUeqJz5xIFLM6bCih5e/B8TW7Sh9ey9NMxgoclXUP2P1d"
    "PPqOQZYpQauo5ryR/fo1ZgzazNyQeXSEhtUoUvv1rWYK6YELHIenjlPUg7KbT/Dz6mAiUmiqhk6PzBbeWhYMpaEyQr+JdXy7IoxB"
    "CDkJn78afPb00agSIzlx3qfueFaF1AV3B+CXg4PAvbK8SZoaUZaEar934qMGoMQkPs0Fhi2DeqRNWpdlXOpPVUzK04BTCpBYkdfa"
    "Ge7wzZx3vleEY9A01jguw1eeh+Muqv8UcoLKh73Fl2vjijqk8QJWVGQtgzyOCjLTItj2If4KaEWqxGJ3mLCCaEsQjORWQRDk3CpB"
    "fhkuiScfrEdJoJAZNwMFnrJ7SEI+ZOpaa4DT4D6YgajGfTA2CEV3vv6vI6YpC7UdtK3RyOF4Fuzak4yooY5DmxwjFs3o/5TSJLSt"
    "sN7lXvGJPK2OGaCR4Qp8sIJcVucs4aMcFR0TCpTmgIfinXwVvSiLwSUX9ZCnkKXEJeBzzFDhqHfwYyXGB/2QcQ2bY/wZ1+h+qZRy"
    "CRfh5S55Xir7XmBzfIQ2QrCwXKa3ik7NB0FEmZ7iG2LeKbeN5ntZMNqUiztKVqw2ouHJ8fePRVRyco3L2TWCbcSKlPbKQIqwfy85"
    "Ta75IMSf8xXctd3imQsYegIOvkcjbcFxA9Y6HfOKGbF1yTbeZGeY+1pM1JSXaEgl46Ja4M6inNNhid+dwbFHrlU1sDkyS48zBnQe"
    "08sgxBeLCmT7vLATRZQFSdddyVkApzW8lgFmPk+fJnncjktHdtFL+Rv92w2WfI9S7zxDRGEXP/wbDA0zfES2YcjjR2meDuywIPui"
    "i8uwsH2rL2qfw26DMrGyDUGmfKZmro0K1A2CM4Ev1JA6/NjqIGoqR7uahUiNf+E9EEornuQIXO5QNBGP8rNbpwlNyIAYt/yzxRU/"
    "5DdLhQXU2vm8SErczauyAmjXfvNogLIhTrjrbNiAtv9ypiPXzQPQKDIyfiOWE3GTlbiwTY4JODwGBdkpDB2Bw3bpfraXU5kX5t+B"
    "K9t5VMdsSDVsK5J97qWFyMUNqBANS+RIzZWzwPJsAPWy42VM9KftfZUhxTJ7x2Fi8bKhnqL6JMZWDM29raPn5AVaAs1pZJc1K9mC"
    "kOTUm2il4wzSMyAWhnDl3aG3Fmza8MjWD8Lom8ajPPDeRBPa2jomyvv2Yy6Sas9NuFOJLP2EGQUVSwJilp0SFnYfe3MKx0ze5uHP"
    "fWjksJi5kZ9eR84/5j7Zr+lpZfo9CMxSIDpuSR96M9bdVXDy1cJJxTfeyj3qRh1klP916go+JGUTEg/6BYB837RcNAP/jz8KHrhL"
    "ZHxUQ20L+93eIi1RCevH9z/9QgJOBpMxsXwNVKRwhOPBmYFeAdN1Qy9EMEalBxak2BlhUN0UwGs+AE+ZDzw8lW1ybjYMR/Yu/kCd"
    "8xWG4yTsbslghZqqM1szL+ES1yV9tUa0Z2gQshkK+f4fqGAKUhL2hIcHI5RPI7QKZiQIfZigZt0N8ikaPOEvhojLFRYBiOkS/BuS"
    "ql64O1B0QvuAZBTwljCxTaqOnLPRWiDMRbGb8wfk+pS2mjXuyKF2fBQUIilL8JkekPG1s4p1B+RC16OsApOiLgAhMsslhkdh99C6"
    "qL3wP2AMpVAKIAvISeAkEs463AH58V4srR4f7WsiXluXfBTrA0CYYdJqidFQv+4YaRBhnUiV/orWs3cHsYXrDke2QOJ0kwEY0Io4"
    "UVjr/4DVIq+z7EfedgwdCFXx2jyrH3P7nr8AxxSndRx2PhjdBU4HKmhAcRKm3HVGvtvbEtB/R9yGy2aVGKTVV1FDQ4R8in86sLBh"
    "UxdgENk8lor/Lej3xXKI+Yz5EbqCu+M7MpXzopnonmdEmx+43b8DgyzoUNcWyiyuGonXrPA4BQWtWsk9Bkbs4kqc9pBUMshhEbSi"
    "Ydq/mEawWxKJQu4FBKJT5HBUWav2HeLBrWnBFso44xgWWklFsVKHhD0FHr4WCzIjs28WUXd9cGiON+V+hq1Iw0BZEmgmNaPpOKwP"
    "jWnxutySvIHh1wSERJ8ddNRtkisbzL0u4QuEhsqmBIBOplzHa9ReYKyjAABpz084OxffmYnH3GDnIkNCsi1onEaAK4TGN73P0MV+"
    "gnp2HKPHUyPEnQosiBplOhT1jgNpZ6drdoehsOkro4Ki94FkWJ3vDbHf0UTFW1PRroaWhDLg+kp2mTUUfaStRLI1DnJpGBoDiyRI"
    "zDKTNyrur/ncXWtePJp/utoxxMJx4qwdMBcoDZExoyDExoSCUdkE9sq/grzmP5sXwUR0wI4fpSbFyZ/oGGDWk6JQXkArXM7C77iK"
    "S7foNfFBu+Ng94TbL5SWLnf5H+b0Dgm25WYJFpcqlJygXfc04AYyXwNZBljZ6pYMjpvEhoPCHkYmYg/F/mYxaUKtdLLGR0LUDQ53"
    "p2WYk3x1a+AIH3n3Pisqnl/z4mndme92llQsUuQBbKMFVysyCcTvo0SBqDAi/Ma0x9Dwurfj8un687t7z6aF9LQwYVzOIgxnAoft"
    "UtAmiVBG2mYdIA10nu5EPPROY8NrIKAtm7yl+h+UOzVDDlv9jZROaR2mIeG4eii9DMCyc02VobNbLUPDCAxqlW681qK6BU9MBxNn"
    "NgPmBofqdVLRKHqhpUobsNfAOXxtYKTlAadm7bstB8scsRg2yJOOw93xgscOSCEoTecGMBpSr/Lkb5Xqk15XZCtmrxR5n363/WZQ"
    "kTGVoJ+zy6VNxlhcVfyGvI1l+Ek4sS1RRXVkpwRsXK5pSTIYIcpXUqv1ySvDyVaHb/Z/cd7u38xNgRGtyNv2OXH9RUbbeojbkp6h"
    "Ve2+7MUXVTk6NxCQDxfGMl4XLrxL4sSYMtOAa52WdZo6VTQHBQ3KKH/vwGFTB3nOEnfhmKYVlJ8xUtWtDZHOn2scxxpcG3U7DGpH"
    "9SbKXtShVBFmug3wimDJmzX+W8IfnMJmJLiivB7nPcqh+kmQYxFWIUMjiBWgEt9kay9lpahFIgk/jUbnWXtYrF1NjfTybXL2rlQ4"
    "RK4tD5rdWtvPA6F7ukCQB3US4bqA1HNET9GqXQGaWH8JeT3YTMo/a3SSe+sR/ZtYUEll9n1i5XFysEGr+bCvKAfjs0ZKR874fMoV"
    "zyzwvmVZQby8QiH5bJJls1Caa1QNN5ajSW/Nd3+qBDk2l+D4bvcjl7t68w0xNVfoPvfyPeOui/pbsXc34j3n4L/7IalBlla4seiG"
    "hveUopd6quOT6+4q+nW9eqlkXGIk16kWTMMxz840lk5gNSlEzCrtPJcI/5lP4mH3ULRP1wHoWABx4noXF9U7UZBCPe83PT650OHQ"
    "7STxmOHHrOTkA01MuKiAlANYA4Xr5bNa099i2gVfkEw2U8P3xaoyCketbO10ew6H4jByZHvDF+jEf2xQs4GR0O0+Zvfh8ObtxtRu"
    "tvgwdk6P6IW0Pgm8qsriuKRTrQCjWHomzwLaZVcLFtCG4z9HJ2g00WsHM+U8lx/aj+iZI5LJq9JjygW49qBntxWTXHhxc6bahbOI"
    "grkXIdVi68KF8uCc5UXGBuzABZLaS+19yEF/yt5Im8e0LGUfdAfIXFZS8/HuKqpo+stb33Zn5e0oTRVXam+SHPsDSJst3BlR7RZE"
    "RJ/NIJ+zfJBkXOJdMYgvqwd7Vtsc9EuCqiTLOgaYQcdsXw+lBWOXuh7ub9f4sICEh2b4F83dYX5dg9IgrrGaMdodwRVo1JBgd7Be"
    "xM9k4M41EXqymqtKOMGgJFiX2mDCiD43zyhkNycJdEyf0cE0QsHrEfHjMklmcFxTD21Z1vs9MAWcAPttfi95zLJmFCKYiJXzYl58"
    "1z/4Me1ng7R7qYSSoYEF36uuQlfHQF2+t7NDGJRj7+8Yd05nLdRCbF6wsvIILrzGyHKk/KI6i7YDuP7Ib9bvTzAOSft3dMi6CwY8"
    "gkLCmT2mynnDMpKKkr8TA98hCa+9O9JwkZDIFJKp1qmYSRZJUTF9MWURg46XbwcZPn3Ljx+Hft0g9rT+ATEXmieUVXE/JYoscEZw"
    "DcwOLJ5KNdA3cWeJz2njjIPC6BmAe12lyiImL9dY6ifoaI7eCfsOKlT2eL1cZO+b+NM1yabTYzYz/L5rn3idRpkiTtoDKr1/93Et"
    "2LgC8RdGdI+En0W8Q4jlAr5xpXLe55bspjXg+G3nAte5JqXhPlCkcEaEWTdTNZt1X4P/84pn+ouOJzOLjjhfPhgsvo6EiGtwIaPw"
    "ix3vl5fAwHu211GyawPB74S3N6dZdFkvr11o1ZRF6Bk3goUfNN2KmgqRywGn1J5g7Em5GQLSFLsC/JynlupjSGQlRBo1N0eI6X0o"
    "zfOse4+7LUPyAfdZS5c3YaZ3p9TEYyPlUGyupCu+7CQJWXR6re2c+OtDTgJu+g1pVjHNUfyhD9ZMDTTmuk5WI9KKcza9dywJGMYa"
    "ihbcQV7J5kvTgvgb2Lx9miNQEBo/E6asZyA+FmkfpFM/c/PQ+pP4fjw6ApQLBRCzCjWRfEVDwVdc7zkfjpJ4Z4AII+4EC1Ye1ku6"
    "oRsVbFu4CTLPAsDL1r83sHoRWKSTmZtPncN3WIx6Qqt8OtIO4ujeBVjsb5N1VqBpfdRbni1LTWeR78Mg4bkBHdW134xQYuDNjuS1"
    "YeFf48Osd+vG5xp0GIo0HK3I5nOfi987wgfy7FnY8NlJ0kOq0AjYCYoxCX6ku81ZFlbgps1wPXvEUzb0sw36HJimEYY9iHppL7Ks"
    "28ZUqswp7+LeNLXjEYrtykj9Rp4sTQCeTuzWotwK4+xzNV0RSWs9qn6swfnex7vJsBSfvoflRtjv0tVy7vdNm4wYl3gEI86euGbi"
    "EdCjk4KEOeyiH/PaxVqmaXdyK0ST95rpihznDmcorLCgk1Ey2Piwqf/1b98RKsHePGgBVdcrBH0g47UASuWKebhVdAk602goal45"
    "kNtG2gpuil8N57afkvPFUMcOyDYtmvShGhbJy0D1hDH4EbjP/LvhAYlW3z5YHfEkxWtm5hCQ+nCWdkQZTuKXXEyiMiY91TEqQ1FM"
    "dU2NH4M/AAGZx4AfFm6TGKjCpkscSgbdr0D+cWyTe/Hu76DN4btxWplqO+SYwiuR3fy5UBCh/RMfivmzXb5ZwAG5a8EjgwQj/fFU"
    "TvPDyKAgk2/X7ZohcA+MUsuILnamLeBB5DNVWlQQmdiZNvgN9hvkqBk3scNXNXV4vQZbGkJ3xmEtL2dT8RSt+E5Sa4p4Ywpx7jm0"
    "/1fEde3aZpSKoe5DvoisTLfnMNi7EhAzfepjCSr3tBLm6agbQP4tFfcF4ZjzhUWZX0/UyQyTQCmfiYBnMI3bXPnvNhScBSFh+66V"
    "0Aa2QHj7bSF7Ts5kUodiSjANyXneL1QJjdcrcdIuXJhIiasdKOB9qaz4T22zPrFl/kaceNz8xRxiRf0eB0hmbQAnA9t8XG70UeWd"
    "fbecJHQ/zB9Axz55U+6wID/rCHW7mi+Fqot3T9oyMyon20cYiik0tuJbD8jTGutOFzb3hLnCs592mSA4szUStdzwe+ZP2z1277Lk"
    "50YdusweH7iLCwBrLDSbZn8YETO5vdDwgzxEK+l5MfKRrtOk1wFxjWb6tvlLbM3q9J8p4cOI++N1OnV+E0uXX6l9kG8koZyW91YE"
    "ufY73D3Sa4Yx0xP/+9TEe+dMY++KIVjmg3Qoi6BOfjCEtFVZm53KO5jKZ4g3PwCmLc02CteBNAMznNmFNZ0gb1aI0J0jl3Kon0tJ"
    "VJrnRNxB2WBk5dxqDfXCd34w2d62vCYwgyZmzacqFYVdbdQ3b3HZGG8Rc2THORULsPPmSj7eP7BWHSWYD8HhbetnNnYbsDtyo1xR"
    "2TeG7o2+lyrlsBzyPXCrjphYD72/41xoR4usveBCNFjyoukcx1gTSDfI2mrVimWdikXOOgoNUziR1mZbIltmP0Mb7cFwhHr3dAr3"
    "JMJQzL/65A8XF2sPrkYgDFnxBg8POGJM/yaFecJTiC+ecP08h0MbroV8oBg23C6j3fo9zsyK3nY0kcHIQyMIPO9teVn4uCJYF1DZ"
    "xjjXO3/WTj5Tn6cRIaoH2l6FsD5MEjoEeum5My+HlSom96coHfo73l6r8pZjfiVomGqpEmnYztHbtrGqHiONKjwcXsfimM3XsN2B"
    "5DTTcPB1pxqDxW2PAk6MfmkMrYZzjwNLpWID8d8xZcIgC1iprVIB1P9S7Qk/BZMIS67PV3+sk7E0L+QBcMl39MaHWiJY9O8avZTW"
    "MB4RsXuqZtChcicdTN1ZLn9ddqX4rLC7DlM+sGDuYNKRyMpUFu2yHOfT66Ayk39A8Uu7nSSb63gS+t2f33oCv/s0lz6MOC+66EEK"
    "0C36fNpqhmSrVZoKV5kkcWeVg5JWEoA83UCGIGC2DZLQZY5jN2kuC7sAEfXIPavybXw3XBtQagaBSwwQsDqcGuinY/VDPdV0zafK"
    "0CEwQhiVw5RS1lBssCWMYqcVvygEMbf7d0peyJrMCzWGKQewW20fcl/Fowb3tuFmTL6mBy19WXmPgxL17K8GjveWMDbvMgrrI/na"
    "TbSSXnBzgV8oU96+GqNkhtX/ZOdOoY/Hpp3kQ98tlVaF6q9nRYOvOZCkFFp9SlK1m6xZV1tCoszlq4lHqA2kpeQ1cCZiO78rIYqU"
    "kgjHuiaVw2+rrXUlZGYExY+qVH59e98JjCUdIZl8LWrjkMdVLlB3hazfjixhQ73BgfGcXeoLnTDywzOomgQgITtgD1XK0l1F3Oen"
    "nscx0xYxpWS5cMGP8t92R4HJUArZTsOo42WY4GEvreQva/Ah08QdcvkqfXjtD6jdi4zsjzsR+V+6m0bcMLSxCnm5LNGjLuslkHRm"
    "CNanqIqNw6tysm1znoUGAAKWesndJSZPWyJSbtdEiAxKa7l+oi5718hRtEbKu8WGwgCb4DaZNu4ZKPgaMlFoDtoEWA/tzkwJTOVW"
    "ZXUVxvJILVxNpKwwwHJD8GECdUe4AIZ9M1oaP4pGCBXuq4A38UvqSah4xJjGp/Ej8e2/vMtNY6UVU8wfX0U8z/GT8+z/mHhNct8w"
    "nTT18QutwCsICS6I7pzD4/wLzplnXAdtKC9NDM8XOlapE2y1csyhIB9hnk1S2xpILUN6Fumaqil5BJEMvThRIPdKMIizJ7bDztg9"
    "t50M7M4CWJD5wObs78l/w20UOdTH5f3oIeBwKVqM6S78qt8JhgmIzb8lxka6dOkv9N3WqhHGbl6WXPy98zZrWrib880M5U/nCtp9"
    "+ZK7TVvylIEFlSRwLSAninXyyfcvikUAJzTN8KXjwQHfkGw4nbinS9BnucmpbE1KIVGgMuASL6eOtu8pAVGJ3l3lB+3tEZ8xhVcM"
    "O9pTrjP7n3bJnHf4oO6nTsfGunFPQPT8C//5UPihzno/p2rQtk8UifEqpsTC2/g4L97m6+K7gwbD7wSQR6o+ODWMCsM2+Vh48Xku"
    "Lj4ZU3Ri3TLxDMoMxXGzt77ZhKk+CpquQRSZvFkadglnwzAyAEhchddeXTOEMqk5yMAPPQ7WGMbUzC4TxV1uod4lGe4o5yS7oIsD"
    "h0tDlEe9BwTTtxSRHHYmxQDOMtbDomNbsRSKyjPtWneLRM+NlW/9yt4v9oQ/snCBK5pu5w9+CGBeY+1eIt3nkt4zOj95JuTPQDVp"
    "hmWfN/070uZ7aQjNnyuPd367HOi4UaqBxNz9Trt4EUq8RLLe2HXDJ4uyaB7LnE+bz6OedozLJ9Kg9aQi3b9vjcNGyLLGgKH3LrP4"
    "VXzh8mkCDE/R9woFAh/zfZKP+kViTQvJ5qaoHFwWk05Bj8rrkc5MubotxaFttxdyw0zXgUoXy38AJFyvu+4rVLvF6TEGtbMd4B36"
    "1sqa5HMw7X954sh1qbGK8Yxn8whG4kXgykR45BQVtIhR1CVAdY/Ou15wKdXwa4fH7b6Qt5/JbPETvChGmL5Kdz2ZX7TKF+oKnRX6"
    "sADrSO+59Eb+ZHhw9uGZcD0Nxr/QMHsSZbTvDOui+jlr5YCdqdNx4d7c/J1VTHeHLJp7inpMdyF3f86prN2xtHxgTYOaLCh8KNdq"
    "AZ9RvSXmOBvzvyp2h/OZB8R3TEhU5aryqh+FgbeU4+QZALBlw63mgnS4Z0Q+D5EMtvs8bySVcADY6VLUSI5hXVMJw9k6XTHokBvD"
    "UsLs4Pn3cxo0/ANASDd9ND+Au3BSbjRcSafKjP+ru068patkfk75ET/9MOFK9Ccy9dxNwpF2TgzsQem4WnyE2J7I9ansSP1RtAPa"
    "IqZ4zi1pIY9dElsmMuJunky/+O+KUbry0gKcqbXfIdKYLb4ZnM/Z8DxmlLpFCdnmfpuY223b4KYT4SAd1a0MfoBx3ZbekAwwFNWO"
    "8JqqPs4JgV1c6BRsD+n2Sl/aPR2Qkq629dB7P9AVzOVxyZl4us2zu4tIF+d1Wax1Mc5olGlJRV8HDNxwlSvBEiXY5x+3A1cSZZBU"
    "X1yfmc52L9A1g4U11rWdsa12EgbOn0NGx8wOv3+VButytIZSBniZRco9vv0DoM5Rt1e8pXRauPNAtzL0lTnHMUfIaJlAWEeu+nRF"
    "i1VwkvsB74NUODaCbqKesUFl2lgxgv4aS/RNmRjaYg4WMotrN/fGrueJgJpwaXohw+OSednTG9P3y4fjVIhoOZdqB5D8HPpbq/ip"
    "DNpE25GvUq4rdjy/0e8ktgBUbHT/eXE+UCEgT43JrIdDYPzoisRarA8S0v0CdMJnGMZcEqFmHrp6zl5f/KkiGQX8TYqSpdrnMFKH"
    "xk5/8sXsK7iTDO5z5zHNsA29XzTx/b5hppHhq9ujYDHcEU7rojr7zTKdIT2wWepUrzUgjMgpHFunjfk+2YEPsCX8PWOJT3JDpU6T"
    "y2rzILwx4yhTmoI82twjJhHiPBFcbg5SXPZ/EyCPJ6sdNnZcaK2HFDg/5Unm/DpGvicoz8106nsCy804IHCuJko2qBBWduN8jx7+"
    "fx1iFc5hxULynky245888aNusCowCl0oLJLbTU/wLw+Nf0ni/1t/qzYUSKr4c9tRc631Sb2id7C8AvxIvYYEPwKzlBxMGuyGWiCJ"
    "W97LONOEN41zERkxUQ5ivINQ86lvG5DBvxHUYdss7jasURiT6fjPWF8aF9AlXyg//0SzWlUD7n6JPNdwPAP1wvKd9X6+La9e+2j0"
    "g5w0GfPBFf9lImLDsJzh/uW9q2zM5bKQtoe4WU6DcTnWffp7oEspPyVv7GBLX3gSZYne4ZiCPhUVvfUub+hRT3K2GZXYf1TABHE/"
    "Ovn9QBj2VWLG3JOfa38x020MEd7XA+RMSwjXFaxXr/TgOSUomTVooN/S76YwnKoEcj6gqhpnnfOOeZYAiNwvWgJsDQ53yjkrasdc"
    "UEC8J08Kqrim1excTGIykpNuvQqyPgEl1Ht2vTzYx79TlPXSrZVVr/H7+62b/OJm80aRmfVEhoXcr0m+rTg5PM00IDEjdN8yjYk1"
    "LnXNuyrZDTCbASDngdXrvnlhVYqC6Bs6xsQvG5KDyRPqoR5gXHcGbZEyOlK8RkF11KyAeSf5WBHcHml1EJajDS8HMD3kGyCb9d+V"
    "fYsvSTQ79Wll5jPkK95ZqRkL4DhSTuhmHrFQ/y1kOErfZB1DpHOiYgL3/3qLaNjqbQ1ELtvK9eNzcoWQ7mb65KkL2yQxxxgQ3DO1"
    "+YOZf2Z5yD9q2y/n0cEovE16pBBELlyemmbvVHC5heMCMQ6zXIvCXjFFoOP2dFhIkBz8iA6MvzaWZjljZXI6CCHBNRseNcf40CfP"
    "80rsIBaazQTiHfAg+9+sjg2ImE1jh4rQ6cdl2wh++XBHoHzjlLaTgXmhVipNIYoU0WyxHcatjeerhD5kczynBu8uQZjE7bmXZXgu"
    "g1opd7yI7bfJoZKNxi6z9GzzpZGKhx+dLccvuzDbI74G7xX7YCHijGM01E5xLMIUQP3zBjkD5VGYTlrI7ohgXEqErDqXjeuMOUAQ"
    "xjxnw9JLBb9uh1tbuKahv4Un8/HI2gXZne1qUkRnWMySZPfdX7HHXAP5rkrWZvQ+qDGYP9ZxT3bwx+/Xlz59bLeOyaP/bQcbbdbe"
    "NdMwYgnyDvnDi1i73bgGYzLhQdJWPLCpw5rGdq20qPAC3rIc9XuGLC2oZckm9/HrTyizK0n0dkTOtgMbhKLc1TGc4LtKsOT/ukLK"
    "I8y9zaUnoAVnyzeyO8p9VmAfCGrxGlmpRGOFyJEBeGy7ov5ygczi8RanCDXVMgx8erIEY7u0ACnJy6KZwJIDBsKFgxOoUo8TEx5J"
    "tsDdD4Rq1nSWjDUtQGQhymF882+evORvYAGjldzLktkacMLyu9hiv2aysTnXUMPl/e0PXs/GVGFL9aTUq7xlSvREP0EFW1Skn69P"
    "eYTy2lHYVS+MhcUgWZbbuynaZ/lyfHvVkrgcGdNA/8P/ogDbUbTZLF+MsVdARvN/l2bD/wXUbi3JuX75BG8/0Xqfxy5jI6djg3Kp"
    "PAcTWmc8HZElcy7bT5U26uSf8cM/G8w3MAPaff//29tXb2woKsLQxpuAAaBeJcKo6q9/LE2VjGI7t3DyHE1TabqxMrC3DDuEsPJx"
    "K8P25lpItay7WLaY6xEdoeZVK0S9u6+HK3whTfu7iFHXu0JA+Gt72OgQ1rMF5JLwShE3yD1uVHid0RcUfk+SR3C5kbUG/VLYdLHx"
    "SOfLcoC6v6XsSWX5yeO1XCVo7aTfN14u7zOarJCuJAgjRny48AdgTZSZ3K0Wu+IN1rIZkM5BhP/7AreGAFz9pMKCNVdq35aY7l/C"
    "7VghlCjhMtSuCQjf0Sznv5A31GasjXXqXiSMBKlLrZWBKiK2ZR/2FdPfnnqist8HXpDD5NVbBhaEClXpM6IACGst9YMluTkXkwVJ"
    "bNEQB7Qrtp8KH2rgBBYvYED3i9hf56AAFZ4lacazlndeRi07a1jt7d7DTZACObpTK8LfxRcBQ7U9Eq7MU6XqZuOngD+kX7nr2uSN"
    "ZPQ+/EaWXIbijzE2VPBw9x3zuqZGl7bK7kN+cPx+vay7jIbLYjZeUpcHwmCvG1Js5Lt9ArgE8vIguV5fu2mQX20bQMFXGn5peQbF"
    "EfnzBdBXZZpqWiZYVnRbbx2+PLKT3P+31qh62dJbL3/OunpmDwjzLqvzvK5buQwtH8dAO6iWIjptoL1N+tX/Gpx3XwDBQkS2LFNi"
    "vDZSCweN5AKZHg5ubKWa9rM5LCQ3mw1p1q1tv2qXW1S7JJxRZDeYv+PQIJtGyevUPsT4zDkHN6A6SZUXtnt/+7Sd2A6qdW3h6QUR"
    "4Dr1WHDr3yjjWg4CNibaX1d5WC5X/LBQIwz4RfRmY8tWfqUofXGrqKwnAQMt6Xrno+35Xq3B+UCvPsLWhDmPq4Y6/FXgnoWFsnmW"
    "MdwI+q5oMsvOfd563hgy47MlR06XpLy+dp29pGR9O1CH2v09gxmQ+sIkhFznhoubXpFLos0gjkpGR9cY2bbF1hPFhsRRsGLN+kh4"
    "+2Pb7trcSvcjDrRaIScgo6wMl7GYFIYCYAQwWksG24K9ZEPGDgqHIB03+UthKNDbdwIdO7/yhtWKb3Y3fI9tNRZYygAmkzaNfF2z"
    "4mUIxCMzRXkfenAhqriR4scWnMoEG2UjOX2jlVSxam8IDAXZqgicK+7iYNh0dMokYIr5MKNhs+99ycv5J9hHbGJk5NGtQYOMACOW"
    "t7ZJiftstYGsnCVgTP7P1m0ZngMFz8LUOp1YgjzKb2G9ZaxhEiCdpFv/GI9rrkHYa3WtUKpD0g9lb+0PpX+UQkAwzw3NQd3jJI57"
    "W7EbAioYz2ZVV3L7uTDWFqicgc0jg1Lo0Lp6WEPnafRp2RiOK+pafHqpiIKPCDptD65fXn/bgAddsJdmJc2AFfznW/YnhSYbB79B"
    "TSmydOpxYD8r+6MVlcQZrt6TSYQxtBOvQfXdFZRDsEqM+De43s3PHiqru4b/8tPb7duBp3LBpexGDL37OFDjSjMy6/y9K0R5RqKw"
    "3O9nIV6kb4mr/y2VuPRuIfhKNjknnzlCcLa971oIoJMTKsZMaeCRk3AgvBbBrbKJxOGjwrsr+C5v1Rp3yd/ErZGJrN7d5gKaP0NU"
    "QIqVwB5MPY2tLqLgOFgWwKv7cfE49mRrd7FfnivqQPNBHU+UAQdJmyA40ibYMLQfCWmsGBtvwTV/8ZQxD1Z6J2TKkYJgvEuo+Lrh"
    "kvRaxoykydIpYBg9lVOG98SN2Xs/K1HV72EiD02epENxAPUSmF7VXU220KgVvG5b1xgp8263x4jjAa+/j3KETvDiEBVSs+HbrLDB"
    "hfArely2/gikN86ijldySzG91WGzER5uWa2jTeD77jVrxB7iSvz4q+uMPlfPOcVbDVunTXbsFIuLBg4M/PaP02X/r0fo+6jKbC+f"
    "toHSOIaoItUKMiMxrh6BkEAT1N7wh3SCbXCCZp60SeW7Lqunt/4mhfF2YnaJNJwkjoOhsAjv0LdzjGYQ4kirJORbwr2iafs1OBqH"
    "0hOtwrsxSeoxZycDf1zZN2GDTpyiq3aP6mbKc4oT2QxggOWjeZmwCTTHTSp4p2c2TJ83gSYj4M/DAgZjnvt0luoCHKQtrsm0UEuE"
    "SOYYnU2IgOe7I49Tr/M8IzphX/bztML8bRMRLWu8MGg/UzVkYz3808PoLOxlTRbNH6UkjngNkfNzBrCr6jrat2G9m9+ojjdWm/HR"
    "YysUIg9oHSr0i+AOD7t5r3pL2kq5xPEVClnrY70OiEbb1+2EiiDRtEZ6cDtUwOWET2z8ZUA59HZ6V6Ea2x9TMJwt6Oel1SfITOX9"
    "dR/RiEOCgklkxMgc25Z8573Qt1izgXE+eXqboj3grFd/Kb0cKm372AOEUKFwKmXJTv8ZvpwIWL3W/dwU8Vy2kF8gu5w6lLaIx7jc"
    "70S0vMHUSgPmLBOaSMUVS14MH/ScqfOnWfnBbolU8XyyW2MsCFUIji68uRb3chqHETMAgux1Yhgp95Gq9nmMCLEHreAL5xMhImPp"
    "7Uj9Kw2inH3ik4qik+3EnTNYdES0CUpozEpA6ESNRXnSXwW4BGPaewjOtARPkMUs4e/7BTqsvb256nB4nG4h+xEdULLItBbB0XUV"
    "XXFJRrE1ci/ad1o9/VQfpBJnSCDz6GQxZsCGFg4QBhB5eqctf/XCyvIyq0YYFpRiVuKV2M0zMVlIePv32yJoeZuF8mMeJ7Bd7t7e"
    "v9nqvUKcNp0jvHwzR/OXb3YQYPZdwUZBRCqRHK/sOc6c/hFRxxOF6JqiTOW7uzQMVbdDUF0dX8ygwMLmzxwDWKC1sfWmUUDIV/Lp"
    "OTjkfmXabGGEsDBbPju7zVTRI4l7FdPd1Rd4sTYNgq0U70T0PzCdzla17afdez5DkFnANGJhMntasUx5s8eL9+sJ3hTdwsGuiUaM"
    "qAFc1P9vc6FPCoAX28mYWKIZymnIOQki/CK2KIgw4QBsDp/il5Cvw9R0+PTp8akjM5htk4rgctQJM1fCdPzecgVzOY9+SKRBQGMZ"
    "66yDVkX/Rui7O92qwzy2y4Fy7eIzWB/QXiUDI2cUYieHLShCAdoytNESXPYRYN6Z+ySFVloPQl1duFfBeurt8PxeBfpSp6Z/QHTb"
    "DnSP3pEw+H1EnSmzZtrL8CNSLX5pAlpAhgygEzadM0KkWMgyocWJ4/Y5AglNDfJR2shUKQxtc67rJXfWJgGbyG+TR95YGV7NX84/"
    "HX+u8w1AOXPLt/rQxxGmJZtTzC0lxaRI6Axg4Wet8W6GaARA9EYrmZp3Mj6XMUol5Agj6Yd/r6RHKCHdL4/cqfMH7b+lKbjLTpzo"
    "5VYUoCr6dFwrSShsFEvjD5Q3DZwIqr0V9j3iJVIERRt90Ee0v3ieUAiy1w4ChtXTkkXcbEdH5JHKabWDum4DvMs+pSqykdjzrz0e"
    "F4r5+5+MUMhfE/r0P2Xca3L5M/5DQ9OcuACrBpcTNAzSOcY4yOts/L105VQ/bFjrHv6VkTqAXKRAfiS9jeDJ6VN83Ybe9XYGhTUj"
    "H8Oa7rzEpThkNye58MAC06XNNf+QcMa/fl8HoSPndmckjSCL5IQOJr7AZ/vCuHKx6he+4DdacY+SlDR5xavk9XuZ97NkHSPE3AtF"
    "Y++s4K5uO8QgGDVnSydTYSyxZmRJI0T0gMukFE8iVXEN7JXFoV1M2zUXQUI3zE2vJKfRa3TzG0BbbkXKpKZmXLtxcH0WNV85Yyh7"
    "7+mHFoPGLeDP6ymb1wxo7aDzYn9gfTl2UJuMxmmhgi7rDIeMICXUWAc0dGtrkc6p2dT+WoW4CEoDi/X86ZI8mwfG4b+4zUZZrJz6"
    "1tLQJFvc2B1cADkY1H55x8xv3wY0eCY5vXhJzI98Z0pKVHzm3ZHUsMQ4k6IyaHgi5RyE10pAFOPvRYAMHuOeF1Rg0BgRzimSuoi+"
    "Zmx+cGhVNH9UAQHkMK9t12MOwKbq9GdMu7h48a7RCTpshBj+F++PFK/YBDD1KOr27m4SQFpO3qkvWBmHFK67/Si+G9gjDyjDM8IV"
    "N20Qiy41oAK1M4q2oNQWVyUVNgFaBgVWsXoiJG8SNE86wFo87Zt26tYHDHVT+GjZFHuDyE1Ba8hKRhlTJ82Scz3zrqufxAKRvXV6"
    "79VRUAosMUb0pxMi4sw6FjBaH1xvFo/q3tpj1L/aTYq4yVFrmcGf5EEZ74gCdD5pYOVtQ46zp4FT1GOWGQnbfRog5GKKVE2dmqe7"
    "JGDMbs1J5JZfZwT0W9RKVYs5Tvtihztor+YJnz2o3FCjPNN/2s7ULj/O8ochbbge5V38dPZ2ElfwLE3CKT0alG0LxkKnrBioNvdC"
    "53Txg30BPuZNxJZRpH3+uuOXOp+B0JGvm46L3dzXz492i9ehn4XNynOgrraxB4qMTcGeqQvFXzM2GcpCS9D79NQu2teXAqxAWaat"
    "zTDGInMhxX+YjgBc+fVxTnMeXbTm5cv2c0J584WMVi/ZxBuVNOoQAbGtwU6KTFYntMboihzl77cL7cQ81z/4e/UrsWYnnOvF4YL6"
    "rfpf94S2FoGEb67FtatQlu+1m/A7+8haW/sjv6zoBO/FG4qhLqo4Xs/nLtH/WVG8QmOtFaU0RJmn3JOr1m2dSmGxCj61D17GcTv5"
    "awIc1HeyvSNbj/HEa+LrSpQI0+dC6FsKCDjv2FXkRa0chM+qJmk3GJY6xjZ/73tRojM7c/1hT3883OXOrKagNX+mbFVNwPy0N5z4"
    "5JoHNqHdI/K/kLFqbfX6psYyZt/kHyYt7aRRYcWn6+JaHXnFHRReSrhMCy2Zg4Bgvje1wojnp61UHkvd5WRPe5FPESyrFgSzOUD+"
    "noyFp4MBi88fFguFVBGmgRtexSKme2/8kK0kHSiurmhYUV729sioqF5EGXrIAneF64n9OFAKCKR1IFySqcFdsQScW7Ml1g2j02DW"
    "SVI8H4cg7ajgPPKBnKWr8tnovjEGTXQF971pDmLT0R5OnTYhiBiQ89O1oChFEowwET6qKGMb9ohKdzInO4IfqjUvpL3fWuDV4B4v"
    "5vY8iru0UxEzuU48hkUIdQ0vj7NPdBgrPu8+Xgao0M+JpwjLDKFc8O3Z4/vvkei9XW5uZtJpYFTIUlthcIK+96rLKa0np42nHLRt"
    "M+iCeqsbomvVw1zkz759dmp6P32/KFnoXhzrpgsoHznopXrkntqPog3ue759dhV9a8mW165m5AN2w1XOeelDeuHoa0Lqv8Ldq95N"
    "Y/zas3J+H6CORAK46fLa1U5I5ls/F4LmJm+dXrAnqNGNCPTecErYDnGo+3FefG5O5JTH+S15ECpzLuINnKXy4+8PGN5k9082dEWQ"
    "Bq6l/ZGJUZYCM/uBpymdPJTN18CwTDiTszeoouERSbddfmhd9iFms6IpTUGpSLQWihca4uhBIxxN0atkKrTiM1s+MZnrZOlGSzll"
    "Y3RqMDq9ObLOfU1BVqlOS86ASpgS7gteAbDCOdZo8lwEAVUB9Wg1xRsFgdFtHUSBxxJ37F2WtiejoSg/0kGcQnZezsdjjG7eOZFw"
    "a1qHRnSJyYnkUbIv6hvXdxNXLzCSuNKY3yJo2Q0wIi2BbOToHPaTHP51ePKf6NeffKdkDW0Y2tRi1OaShNu2QRGu63Xj/jIytcOB"
    "iISYOBPvsJ+mznYYe/9iEdtmtcJUCQv/owyfoBBcx4lm3slP10t7aQ+u6QkS3fTp6IXVBRIw61+EgmQblwTavdds5e9h2mNEGobk"
    "dbWfE6YdlCbHTEbXVu9MMbGAgCSWxwxPyu4FztTcaq7oc2F+JJ4kgkvRqrtM0UbIhK4KGClPUVQGzCYYyRy2bQYqQJOGblpU1iQH"
    "/2wcdCb185KMyqEFobRfcTQoWlAOiqlyFQYqOwqYYtwD3iGPETYj8VRWdTnxzdORutN53PobxWp9x30WNwbUBBlAmhkBaTqcyixu"
    "LbgBjvMRLkWSgIu0e98qFPAttKRd//vvl5YJHj4BW0anwEEpDU48qoF4ZoDe7ODeYMv7mfH39qVA/dIW1IcrGMmQO+HgZHG79/xi"
    "lr525XSc71mEwoYjTHii6TjfjccX28QinNi0MuG8rxUGe5zGuupEM4yO0stU0xdw+r5BACQs5rUS4wZ+qC5fJFtdz8k95hwNnW4f"
    "lMupGlDifJWk9Cb4dBG1wYdbj0Lem/Q+Z0260EI5IVEJV1HBRlSNM1bJAOs3l2RuNlAsw9gdQHuirKwrHFUS0ZL0mnvNPrNgCH6q"
    "JMm+sNGbNaDYmZSQHxmLQ4hF7Z7Cpt+7Jt3lBO7gIiF7YSZRP+3G0ixD0aNG5C1K3Gg6nNHkI2bVmPBSwTeA+G2c70fmS8YNODqw"
    "ulXFOoGEf2VN913876WCMYBT3nDYFknAkYsiDRgWTSfe9QQU4pf0drZx7TD1F4eM2UAZfXYjP/gF6tFKnnKlj4b9yJQKVfW2lNbp"
    "7Ttvh8TCgPh2WyyPEHnwLBc+/TdbAAhdqOVBMrqs+BH96ts1JL+1b8nwOMFim3vc6GT5a9vCz6WioxLnDHHZeoc8+/SLiQy18cA4"
    "tyICIBYRON686kpxRLnMHEw/WYGbcNwbZsRxKCTDT1On9wphG/9+jZ9IDSjq3hdvHtPa0UpEzVM0uirvtymCiYm8PpmeAwm4wfYJ"
    "Gr96k+Ez6vDv0sPy9gK8n1NIYc9U1aWgifejY7lbSEjynAWbnZ+6jMxYA+PQo8qqPiQcSQ0o5loK7lJsRklX4XyWeEeHhALaXIcA"
    "jszPWPPXph9obsgdfIC1LnE4n4m1MdnjnDjCXEn6AXq2wvMAEPqTKez7erbB5cTkQ5qJr+L7YSHb1B49cqrvmoXnHd6mTfKB+0fc"
    "rFK2lXe5cbRWzuK74jUDfQOMpBwETxnbu6HgZSwSy27TTC0FB6zAI1p+ogjfxx5oeYlW6gxjykR1ok5EIy1ECPqEHWSrlT9SdGkY"
    "FnQggDNJdRjixsRk2OgXy8+ZPH4qNR/wAfmB4VhcXRwq1WSdzkpISRaBc3/oQbdFmUu5LxPtPIm5uMWivhR0PcWkoaYSZMXdCIl5"
    "GGaXPDsDB5FbHlyWzaQmR7droHMPp6sqfCriRPT7RwmTY03JTKT8cW9z4b2nqy5sszqkHTVKovxIAnIrLxYqwKlA5hU4gXsfIROF"
    "ktKzJ5YDVI2aMQ1f22/jqgeOOXHKmDQHUdY8OyVnaspWoN3A9r/5dOml2XYemkYuc58C82Uayl0DshFyfHjiFy1UvbnGt5C8noS+"
    "ZOPlXMC5eEoKa560tjwstbyzYW89oandI9EfKDWP5nNXv+Vg4IoAl7ECjyvRTsIOtcz5iWGqZXQcLcDXFSMl+/yoi/FBK2pCfX0i"
    "Xdf+qT5OqHEmqeIQv5hoSKxyzC01JRCZZ9N7xLUV84qfgRuTzrqdlkz2ANO3yiYvYPMdPMVrbHyPjmYkGRLPviW3nesZxyKEwWgo"
    "pXILIDVucfhxQXUX9nkPdOQx/vY67x4VHp3u8ejcrfKzidV4s5KQliluasM6c3c/MvNR3dxM6Ibo+T4yHa3i8fVXFqFcdh3BfTqy"
    "yVedf0q1u+HwxODCmvlZziP5X9ozOSsHlwU+oPOnH3CMWfjEMCu+VN5qh4bf+PgtRkh86zr4hSaYFy54M8+uNrs7NLlxl1Wbc9rA"
    "qyuaHohwsR4dGiVA7QyrwPn3twM4/dElEwEA14u3f/ZXcjYB29mHvJtAcTZulWz9B9vNX7HdMqBrwvrXZo4yEcykv/0dA21Wwq3W"
    "LZRvvlO48tn5RAW/V2epMMM+IEnxr/TiQh44jEMFK6AtzvaMqSLLViqH3age/924tVgE8kmLoxBQXS2iDRVqvPXiZJ+VJsLZtmln"
    "dTCvjOPmFJ8kQBookLitMABbtvTZYJxvvk6HlFHe4y9rHpbjNiq0fv9Uy16EqHX52cEHUEUb1TW5qSWqGyjg3OV72o0x1HpxmSFu"
    "FIJ4G35aPBPURMf72/GpIhnjaUjR3HlXut/nv/DzbgRJ2937FBgJUERveYWmBFrCN2xDHqQ2+p8pfLp14RFxNxXJNApmIfB7T8PP"
    "tRp2ZntkfkLX5HA8atf9Gyqw5GdQrO+pyvrs5Kut9BiYLzuQqKvsygRYu1YoIVs6s9XwsBi4AAZuNDMWK3KuRhiK+TeINujdk2Vj"
    "WHkoNOXU3H2gDOUWUy2Hmw3MXV1KsNubeIe0TTN9Rb+VerfgASniQSkRofkHE/HaehfPfjKWc+0BoCV6P0wtUppgBowWgiJglidO"
    "b/qQhf+s4qi3wOSm/W3utNlFhpz6KkHO1qzFQnV2gWbDTnKJ9wqvpwEewBdVpalgnV3cCe5yBevpPn8MqzmZt2eI1ONOZJ5tXJYE"
    "KylpXPxOdwHjKHiWssndmVLwYVlkshO/e7VcIpJdjlHnv74+VcFBRtqT05n2/+klj+t6FlLAPf32aJazB17gieAD39s976A53Uvi"
    "x3jHhd1AGgqw1dWR8w9HqbB10c06LGcNilNuBfd69GOZItYw1XH0Ol6Z3U7NSwsOr8WHxNl0whx3dLnt1X5OXbs8sZTr3WjZou06"
    "Z7lpJriOwYAYndYv8k9KGki6/gGMR3KerVI6KFxjL5gT/RYj49QOT5QFZiMPViLLtBm5SE+lD7TfL41TrBs/pEQIuyLmCWfN4X+4"
    "8NzYtd0kM2ssVNOaDpSji6QXkQz7PCcAN3gTF0cJmNZHYjQh8T6oAqpQJnypSQnuRN0ZPotjGviswIn4MsOAIe0MN1W+gaCaxpP3"
    "VEPVQSh6tOApFZOt4kdTeLyXeY9TrhfC3ZaIUYV8JfJ91Kdtu5fmujRMycgQFaH1W1XXVSWDK88ez1+r7N0VTvsWAazkrgPt+z4A"
    "8nVMr6hmVgHw1ds2/xOH7J2Bnd7z5igrG5yf9DwGSk8k5+0EMft+IqYdX/tg/GPSsfCVbbw0RTskZtMZ9x3/5bSCPfijFhNpfV9a"
    "p9PmzUXR/povGFY3mXn45O1v2JORVOcEMQEI9ZZDosFOEgLKJ2VGQNzgTjjwHK7PnodasNBrcBEzsij42czQR1EgVFpmvLX2vJ1s"
    "KVOYnQMfkwBv9r/lxMc9NhT3+07FdW8XccXCll/xsK2OQYCNCRONJDXxBAq7TGM2FlnRjHY+ZngjCT0T1Kab+MtyWBVUnuaJjXf2"
    "S7ubDfn/R2PuMMnN4AIWgV4LeyAUBbYOa1JJfaWo0p6bijOiOwInh5VHRVBYx9rYMc3L2FArrzMIJ9hk7u6cF+y+TSxUhBbwiv+z"
    "EJKb844kXqDOxNLmEQz7JLBL23y+5bnbdCaYv269d9YLehq6+lkSkkpOHlwXtnhsFSQN1tLHkziH0WyvO+0s/kYwa7Kj8uyx83FR"
    "I2tJ4oa8KZ4E6xuyPMgJ1AxrZHqMjvkugVUrOQMI322QfeCfNgsEx1fItf4A+a0PVjuxLdt7E2yw+9IXMvqE7XgilsadFTf9VrTl"
    "Cu+suQsfFpywLcIa4Y7OImLjE+UsJQPPkbYtlhH2SyLJcMvS0Pzz8kRobfcSrTW41aQ2r/MnSsl9vxeEUMrEuI0wskr/OEvG0+Dy"
    "HxL4vO2d6dfhJrfEQXLMLM4N8BuMRiSD0i2lodr6wy+s9VMMS/gkfFtd1ISy80cV4YsvdRb5OwfxqN/CPdFlwVdtXZxFDKsBP0He"
    "p3kAI7FtZj4jWUJ2n/DkQjItPB0hUF2+7+A4y+mHwb0Os87hM0zvfBswGLRtwQ1bo72zOR/coAXEhESkcS1mVPOV5JbXLZzipCR7"
    "/WO0HDFqG7qKzihIPi36/9V9QAIT7/ed0kRJGnjYWRAzseEQdYNYx8uqA7jm47cIsAGC8UJ7Fd94Ne3K3gdg883aLzGZgOT9st32"
    "ALDOe8zSyD0NhZRvxSpLjwEFtr6oEoVQgdBpfSHPQI1xNVjgCU+oHW3uSdwl19xgH4OqxoCrHOE9BG4lx0BR02EpNJtUWjGcyGJC"
    "cbah242U9olWlXWCwGY2auoO99MR6s8n4d30pfZMrGOXQJufhF7w7VARtfB+XRZ0hqwtECe4EgJMRrhA8I3SNbFzkTA+/EbM1JnJ"
    "nM4OKczfewf+ksLpnKIQRKugt5M/bi8BoYD1fnN8WGC/OF6dQbguqTl9BZM2jlbeWtds6mbOjAPB3PDfRkwaFEoWJrJVhmggfoAz"
    "5I1NpST/FMsfrVQ/xMDcBdkAPShb3O+X7BNIvW9Pc/Aj7U5Rg5TNskva+MioVKUomPxgaitn+7nbFM8Ihk7fkv2+pPaAtbyIounQ"
    "ACykAXerjwpf/OWC55x+lCsQ9oJ65I2tj/TqVjFDu62ICBLg25C/ylnQBxD5o1b0BAmQu4VPlAOKIKY5TDy0/TbNTkPBIyXJJDrF"
    "FRlQ43s4PMSXYTxSyAR9IA4ecMT+PxjFghFWyAj783NuGHQXh6Vpk6yL3gbuIcPF5E/8q3QllZcjJfllvxSAj1s4zGU3+Ma1Tygb"
    "rUHiMlhLWKFZ/SNDdbjb/TnfQhDxmG9I2wZ5YM6iMyYi3fbUQyqb6kEB98uesZvPdjGL3o7aSmQUDlc1Cxg+Y10peRXPimRigLsI"
    "oZqllhgiD9AXfJpsvBXC31qXCW5GCnpWRYCOSdjjJuBD/7pJKsdk8zpcPYTTr7RF4M58ApbY7iM4QPYdTNY+7kbKPqF6Q66kOSpw"
    "ijUBCnFjqfsDgd0VzzSj8XlaSkRkZy/lUJApNsUAGQ9rxeAszhbtNO0OnIcm+s/TOY1r2IqIFFrGvPuB7WF3+sDOFEEYX+N0pCRH"
    "E1IAsvG8csNw+oTv5DcL7YxrshUrUDPVXy7oxSDjOQOw9nimo4sCHTgJvJmkjJTJ4yuajOrSCubbMSW0FczVfswshXcE7L/7zr0E"
    "FeoDRsFejJNa1R4UY7fD+LXL1y6enT2g7wvsilSoKJwi+9rXB9bMCUw4COW6NW+0QIL5eWKJIbjn/Kj8xgfNgYA++HIm+LZAnhuC"
    "ubbKcQcO9/PHrfFJ4KLjKNQn/s7RKlgBLt3CdXBSeIR5Z5OukTYeXp20vXDoqvRG0ictGXgj5lKVu16TTaBxxnHlObrWOxtoWGfy"
    "fUHJ7A9xLqWzyH8VUeGllTrA7OfvUq6dwJCDmNaE3hhU1ZbLZRJ/gwf+o9UUL32ij9ij44/6YLnQ/1U6hKtA3CRdZKp9fVaGyHqp"
    "XHnB162lkHcl6zUbGikY3zVkCSb11cLmocsqcbQ+YOhgYjfWg96pmXY0JeqKfWPb8eVzgTnFYBI9LmN/+A7m6LJixwmBDKgM6utW"
    "f35edJNKWsSf5ZeiVRZAh7eu5/e9iElHlIXi+9SMUlETNetZIC3gaGvqF+c6F6ptJK1aCxPhAGaFWi0Bs9TpEAm5YBlQV3GsDgSW"
    "vUSVwB2qtemeMQUautCAsXU2HOsj7T3jsLNS9WtVj23JW//qg608s4yjjEpVEA6qrPMpTt8QfQ4e4El7X3gd9zOhTk7PoNCmtDpy"
    "6mFWXDcQntAntzjzfyEu066F0PY4P0kRt2g8BaqUnyC/eU/4OMWL8Bra2vVySjDU7Q5iliovOwaBC71uO1QM5k8zOaVEwiSc+KJK"
    "XFc5trOCalsWWnxaRVqJfoqBoCK6TMrSZ3EyYPcFmceQo4sdtarSpryGv/c3nCElQ/dQcZbM+XI3SQsgyJe87LOnEB960iOUkIxk"
    "23vYAAAzwBKBgHoRMMdm70ZfHSfCMf5HnufP38D3IuwdMqg8iNs86bas8fza33161CIcGXtSXBwKxte2ais7cQrQ3jkuaMW+6E6j"
    "K6zQOSR2Ns2AbQPW93/Br7tYJSl/8yjm0wdOFHAUGI1YxmcGAR4/s6svv4Y15/Hss1V7EfH+SbtDkmnnhgKNJ3rpOA2ew4DsNq7H"
    "LrPleXCST/ygEsBc/gpHXnWxsOwhI5M2Z8GFC5YOmwu0F9cLVOeotIAHqskF/EdZBxvVz7+9sGdZdlikpyqPSoNu04juvkiJoLvh"
    "3+oUuZqjCgjz/ivusVW6J52OBPfmvtwk/X5A3lP8mugs1fkz/CYTtGkGhp1wQmOje2F618eDieXqxVVeu26u8be4Usj7wPJY3W5D"
    "G8UnDvNd3tpcCydrcbvwqZ9mmMiZ1hBfwgCQ9p/Z98+LuaEwFd+fGBzLwxChm4SnVuGWwLcIM8fxcit/ZHhrElzIDtCf2Xrmh7ag"
    "7HJ8U0KFJ2kMJh/NwHOLf3bsvcNQSfZx77up5DuEs5qSUmf1373S2AKpYYtcL6BgufgQmduXJayH7sud1RjMEyVweN8hJsS0Nwh0"
    "+Hh3wA5Rw3KYs+VFPMLWKTlTlQukQGBTo2fsA5nH8sPzOGBDUGevKUjQFLQV3IKvTknwL7PQT5jHLX2lfnW7eToDOf8f3x1N9C0s"
    "qvF2CHn6M/BWNnc9ieaisaMiJjXPSoA9qcleMcZXyZIrM28lPVHdaM9jLzWHqQzoB+5OT0e7AsWp1DflLZchoRtzefxFpHlgPYpo"
    "i8IMfU4mBE2jaxNhGug3xx3iP7ApD+urxKxuCVx6P0dZcVn0dVpa2m3PpWyAnxaLGpaJdh9loemAwCrdJMHUOFT1DkBXPO59zT8w"
    "PrHMVxtcd7EKk5izg/WQcLQCwvHdpiA+SglIonBQfEOwa1FcyWtGTBIZq+/1ukpP69ZZQaMTaMZKu+JKG8v+mdHb3a57ibzpYhR+"
    "ZBR6zKgevOqDJedBEFAjftHQilzwWDmCd1nDIRIjFc7h1rHlmTyGY6Mwx3JhnIIruEdsWgsSaXBrlKsHWCnU9b1Q9Qenb4IGjcxs"
    "Wjr7Sh1iHPEXGbqAyZfuWl2h3mFtHtcHZxYOIM/dulpk/bt/qWg49Zq0TyBW9KfeN2IrmHqLw2UQ9nx96EbA7UQAHvKzyz9knBa3"
    "ma+I4jE7HSXtm+A65NKdAAAB53QDzt21r4QR0ItEgKF70B3TazX+AQn3TzW+1mGzCV5yu3Pmpg4cEfP/dqrk0GyDnZFKDntifPts"
    "cwnseHaM68jUnOij0Xwq7N1fh1+Hi8appMSNOUy69VjYVZyOGHPRV/xHHZjWF8gHm7sBT0uGdHzeFbBM9pXEwqTGveNvN/qllu+P"
    "tEXcDDl1hHsj2UvwwZIahuczlaKHg0WrNlf4DT8uBtvLFCk7nz6dYn8qdQ1qg7Ym/ct/ZhsCXeLB9t+A89qAx6g27g2UwUjLOjrO"
    "Qj6lYwOGms0BcA3eaCyy0EODB+tSEultAL3f3TkkLzqg0Gp0WhDlYuUH279MctVy7Eteg/h9IRtObrOaP2bDSLCswwUXhHdlRvuS"
    "cM/ItL/7eZd52WOm55zCnx8elosVyToL49r0My6MA3oojEHRlZ3otv9pGFreITGOeD0EgbKcc/0w0cMXo/fv1JqkdEWyW1ATAVXO"
    "zxidP1hfzdxREqaKiu2IG3zhG7XtjRz3ynXKFo38i3pWOADZnJFUCH1/i0vxt5ZaBL3GPu7U4C8WF1PcoQgQLor6uc1imD/C4m8J"
    "38K3A+Js2Rh2p/SerEg359NLsanQLGE1do+gKAoH4xKkHaLeQoFh75YNz4Bkce9NwK3/Q0ypNP6sfNs9PB60d2pVGOOW6y7P8a3V"
    "hvN58gVLNibF3obf8W/GH7PpqdsjkFEUL2FG2A03IFNtBBFpKGIaHFJYqwaeyN6jMSocHkzhF59RFSFvg5TPPtKIe+SvfLim7nxh"
    "1nWz+GZQdQ7WtpKlGfzQNLBD8PxCHe6mBCye72hfZH94mIK7xaOj9JqZtsVzmiyZ7kgwCCBBjAdso41RdX+DGnBMN6er4FsGKVkx"
    "Qah9hrufXacoaR+s87VQoEbg9AR/MYJZDW3c5CXAAzyMsE19JMzvAy37IhG3rknI+ZguCHhj9p4HPY3z3lNFHnrAAofLGQgk2vpy"
    "Qfeqv//0yfdAAACNYAF7o9VdBfcYkW9IyzWoqGTZfqnzbu78BklvA5UzXniLJFGvGS9LLIE6dPx52qmiVZaMWR2mi4/uyOLI7V5X"
    "gFyIXEBWsdOMBZkqqiu1liJJAJmODYo522nFQ8q4Iu9Qje2+gWY9p6oQ+DavsP559kbZzoqrEgC4keYUwnPK7Kv3JG+fnCx7B1CL"
    "A0noVudmlnMbCouV9K5g/yHRuqRWl0RA6iats0t6zebA/xf6qVmRLACDBY5E+J3XPC4PlKNMsFTRFLZC2y9RINrHzjDLSkmnqLNi"
    "t+aUlRVMXpbSUsOx2jrhYB44xzmfVbhQAIKwCUAxOgl/xNUFO51/k6066WnpeCbbwUGJFUR//rddtgZezAe9GQ+tHMm4bQSqvpDl"
    "hz4twbGQfBXL3uUpVBbB/bH7cKAAAAA="
)

HTML = r"""<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>
<title>AinV Solution</title>
<style>
body{font-family:'Segoe UI',Roboto,Arial,sans-serif;font-size:14px;-webkit-font-smoothing:antialiased;text-rendering:optimizeLegibility;letter-spacing:.1px;line-height:1.45;margin:0;background:#eef2f7;color:#17202a}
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
header{position:fixed;left:0;top:0;width:238px;height:70px;box-sizing:border-box;padding:14px 16px;background:#0b2e25;color:#fff;z-index:20}header h1{font-size:24px;margin:0}nav{position:fixed;left:0;top:70px;bottom:0;width:238px;box-sizing:border-box;padding:10px;background:#0e3b2e;display:flex;flex-direction:column;gap:6px;overflow-y:auto;z-index:20}nav button{background:transparent;color:#d7f0e5;border:0;border-radius:10px;padding:11px 12px;text-align:left;cursor:pointer;font-size:15px}nav button:hover{background:#155843}nav button.on{background:#18a058;color:#fff;font-weight:700}section{max-width:1180px;margin:16px 16px 16px 254px}.tab{display:none}.tab.on{display:block}.device-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:12px}.device-card{background:#fff;border:1px solid #cfe3d8;border-radius:14px;padding:14px;box-shadow:0 1px 4px rgba(0,0,0,.06)}.device-card h4{margin:0 0 6px;font-size:18px}.device-card p{margin:3px 0;color:#334}.savebtn{background:#18a058;color:#fff;border:0;border-radius:9px;padding:9px 14px;cursor:pointer;margin-top:8px}.savebtn.saved{background:#64748b;cursor:default}.toolbar{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:10px 0}.toolbar input{flex:1;min-width:220px;padding:10px;border:1px solid #b9d2c4;border-radius:10px}@media(max-width:820px){header{position:static;width:auto;height:auto}nav{position:static;width:auto;flex-direction:row;flex-wrap:wrap}nav button{flex:1 1 42%}section{margin:10px}}/* v1.5.12.21 professional design: subtle pattern, clear contrast */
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

/* AinV Solution v1.5.12.21: networking circuit/nodes background + corner logo */
body{background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%27http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%27%20width%3D%27260%27%20height%3D%27260%27%20viewBox%3D%270%200%20260%20260%27%3E%3Cg%20fill%3D%27none%27%20stroke%3D%27rgba%2814%2C116%2C144%2C0.16%29%27%20stroke-width%3D%271.4%27%3E%3Cpath%20d%3D%27M0%2052%20H84%20L112%2080%20H196%20L224%2052%20H260%27%2F%3E%3Cpath%20d%3D%27M0%20188%20H64%20L96%20156%20H168%20L200%20188%20H260%27%2F%3E%3Cpath%20d%3D%27M52%200%20V72%20L84%20104%20V260%27%2F%3E%3Cpath%20d%3D%27M208%200%20V88%20L176%20120%20V260%27%2F%3E%3Cpath%20d%3D%27M112%2080%20L140%20108%20L196%2080%27%2F%3E%3Cpath%20d%3D%27M96%20156%20L128%20188%20L168%20156%27%2F%3E%3Ccircle%20cx%3D%27140%27%20cy%3D%27108%27%20r%3D%2726%27%2F%3E%3Ccircle%20cx%3D%27128%27%20cy%3D%27188%27%20r%3D%2718%27%2F%3E%3C%2Fg%3E%3Cg%20fill%3D%27rgba%2814%2C116%2C144%2C0.35%29%27%3E%3Ccircle%20cx%3D%2784%27%20cy%3D%2752%27%20r%3D%274%27%2F%3E%3Ccircle%20cx%3D%27196%27%20cy%3D%2780%27%20r%3D%274%27%2F%3E%3Ccircle%20cx%3D%27140%27%20cy%3D%27108%27%20r%3D%275%27%2F%3E%3Ccircle%20cx%3D%2764%27%20cy%3D%27188%27%20r%3D%274%27%2F%3E%3Ccircle%20cx%3D%27168%27%20cy%3D%27156%27%20r%3D%274%27%2F%3E%3Ccircle%20cx%3D%27128%27%20cy%3D%27188%27%20r%3D%274%27%2F%3E%3Ccircle%20cx%3D%2752%27%20cy%3D%27104%27%20r%3D%273.5%27%2F%3E%3Ccircle%20cx%3D%27208%27%20cy%3D%2788%27%20r%3D%273.5%27%2F%3E%3Ccircle%20cx%3D%27224%27%20cy%3D%2752%27%20r%3D%273.5%27%2F%3E%3Ccircle%20cx%3D%27200%27%20cy%3D%27188%27%20r%3D%273.5%27%2F%3E%3C%2Fg%3E%3C%2Fsvg%3E"),linear-gradient(135deg,#e8f0ec 0%,#eef3f8 55%,#e6efe9 100%);background-size:260px 260px,100% 100%}
header{display:flex;align-items:center;gap:10px;padding:10px 14px;height:96px}nav{top:96px}
.brandLogo{width:44px;height:44px;border-radius:50%;object-fit:cover;flex:0 0 auto;border:2px solid rgba(212,175,55,.85);background:#06231c}
header h1{font-size:23px;line-height:1.05}.brandSub{font-size:9.5px;letter-spacing:.07em;white-space:nowrap;color:#cfe8da;text-transform:uppercase}
.homeBrand{display:flex;align-items:center;gap:16px;flex-wrap:wrap}.homeBrand img{width:118px;height:118px;border-radius:50%;object-fit:cover;border:3px solid rgba(212,175,55,.9);box-shadow:0 8px 24px rgba(6,35,28,.28)}
.homeBrand h2{font-size:34px;margin:0;color:#0b2e25}.homeBrand .tag{letter-spacing:.22em;font-weight:700;color:#0e7490;font-size:13px}
@media(max-width:820px){.homeBrand img{width:88px;height:88px}}
</style>
<header><img class=brandLogo src="__AINVIEW_LOGO__" alt="AinV Solution logo" role=button aria-label="Open menu" title=Menu style="cursor:pointer"><div><h1>AinV Solution</h1><div class=brandSub>Scan &bull; Diagnose &bull; Solve</div><div>Version 1.5.12.52</div></div></header><nav id=mainNav><button data-tab=home class=on onclick="tab('home',this)">Home</button><button data-tab=updateTab onclick="tab('updateTab',this)">&#11015; Check Update</button><button data-tab=scanTab onclick="tab('scanTab',this)">Device Management / IP Scanner</button><button data-tab=savedTab onclick="tab('savedTab',this)">Saved Devices</button><button data-tab=nvrTab onclick="tab('nvrTab',this)">NVR Camera Passwords</button><button data-tab=resetTab onclick="tab('resetTab',this)">Device Reset</button><button data-tab=vaultTab onclick="tab('vaultTab',this)">Site Vault</button><button data-tab=siteTab onclick="tab('siteTab',this)">Site Portal</button><button data-tab=batchTab onclick="tab('batchTab',this)">Batch IP Plan</button><button data-tab=calcTab onclick="tab('calcTab',this)">Calculator</button></nav>

<section id=home class="tab on"><div class=homeBrand><div><h2>AinV Solution</h2><div class=tag>SCAN &bull; DIAGNOSE &bull; SOLVE</div><p>Scan, check and fix CCTV, networking and access problems.</p></div></div><h2>Home Dashboard</h2>
<div id=stats><span class=stat><b>-</b>Devices</span></div>
<p>First scan the network in <b>Device Management</b>, then total devices, cameras/NVR, ZK and free IPs will appear here.</p>
<p>This is AinV Solution desktop software - no browser needed. Data stays safe on this laptop, including after updates. <b>Note:</b> Site Vault entries saved in the old browser version do not appear here automatically - import your Excel/CSV file once in Site Vault.</p></section>

<section id=scanTab class=tab style=display:none><h2>Device Management</h2>
Start IP <input id=sip value='192.168.1.1'> End IP <input id=eip value='192.168.1.254'><button onclick=doScanRange()>Scan Range</button><br>
Or the whole network: <input id=cidr value='192.168.1.0/24'><button onclick=doScan()>Scan Network</button> <span class=msg id=scanmsg>Ready</span><br>
<input id=search placeholder='Search IP / MAC / Serial / Model / Device' oninput=render() style='width:92%'>
<div class=card><h3>SADP / ONVIF Discovery</h3><p class=muted>Experimental: sends Hikvision SADP (UDP 37020) and ONVIF WS-Discovery (UDP 3702) multicast probes and lists responding devices with model, serial, MAC, IP and firmware when returned. Allow AinV Solution through Windows Firewall on Private network. Test on site; some networks block multicast.</p><button class=btn onclick='discoverDevices()'>Discover SADP / ONVIF Devices</button><div id=discoveryOut></div></div><div id=scanOut></div><h3>Free IPs</h3><div class=free id=freeout></div></section>

<section id=savedTab class=tab style=display:none><h2>Saved Devices</h2><div class=toolbar><input id=savedSearch placeholder="Search saved IP / MAC / serial / model" oninput=renderSaved()><select id=savedTypeFilter onchange=renderSaved()><option value="">All Types</option><option>Camera</option><option>NVR</option><option>DVR</option><option>ZK</option><option>Router/Switch</option><option>Other</option></select><select id=savedBrandFilter onchange=renderSaved()><option value="">All Brands</option></select><select id=savedStatusFilter onchange=renderSaved()><option value="">Online + Offline</option><option value=online>Online</option><option value=offline>Offline</option></select><select id=savedGroupFilter onchange=renderSaved()><option value="">All Groups / Sites</option></select><button class=btn onclick=loadSaved()>Refresh</button></div><div id=savedOut></div></section><section id=updateTab class=tab style=display:none><h2>Check Update</h2><p>Current version: <b>1.5.12.52</b></p><button class=btn id=updBtn onclick=checkUpdate()>Check Update</button> <button class=btn id=updDownloadBtn onclick=downloadUpdateExe() style="display:none;background:#18a058">Download Update (EXE)</button> <span id=updmsg class=muted></span><div id=updOut></div></section><section id=batchTab class=tab style=display:none><h2>Batch IP Plan</h2>
<p>Plan camera IPs (for example .101 to .132 for 32 cameras), then download the CSV and use it on site.</p>
Start IP <input id=bstart value='192.168.1.101'> Count <input id=bcount type=number value=32>
Name prefix <input id=bname value='CAM-'><button onclick=batch()>Make Plan</button>
<button onclick=batchCsv()>CSV Download</button><div id=batchout></div></section>

<section id=siteTab class=tab style=display:none><h2>Site Portal</h2><p class=muted>Sites, site notes, IDF locations and faults — all site details here.</p>
<input id=sname placeholder='Site name'><input id=sloc placeholder='Location'><button onclick=addSite()>Save Site</button> <span class=msg id=smsg></span>
<h3>Fault Note</h3><input id=ftitle placeholder='Fault (for example CAM-12 offline)' style='width:60%'>
<input id=fsol placeholder='Solution' style='width:60%'><button onclick=addFault()>Save Fault</button>
<button onclick=loadAll()>Refresh</button><div id=all></div></section>

<section id=calcTab class=tab style=display:none><h2>Bandwidth, Storage &amp; PoE Calculator</h2>
Cameras <input id=cams type=number value=12> Mbps each <input id=mbps type=number value=3>
Days <input id=days type=number value=15> Watts/camera <input id=watts type=number value=12>
<button onclick=calc()>Calculate</button><p id=calcout></p><div class=card><h3>Bandwidth Calculator</h3>Device <select id=bwType><option>IPC</option><option>NVR</option><option>DVR</option></select> Channels <input id=bwCh type=number value=16> Resolution <select id=bwRes><option value=1>720p</option><option value=2 selected>1080p</option><option value=3>3MP</option><option value=4>4MP</option><option value=5>5MP</option><option value=8>4K</option></select> FPS <input id=bwFps type=number value=25> Encoding <select id=bwEnc><option value=1>H.265</option><option value=1.8>H.264</option></select><button onclick=calcBandwidth()>Calculate</button><p id=bwOut></p></div><div class=card><h3>Disk Calculator</h3>Mode <select id=diskMode><option value=space>Recording Space</option><option value=time>Recording Time</option></select> Resolution <select id=diskRes><option value=1>720p</option><option value=2 selected>1080p</option><option value=4>4MP</option><option value=8>4K</option></select> Encoding <select id=diskEnc><option value=1>H.265</option><option value=1.8>H.264</option></select> FPS <input id=diskFps type=number value=25> Cameras <input id=diskCams type=number value=16> Days <input id=diskDays type=number value=30> HDD GB <input id=diskHdd type=number value=4000> Bitrate Mbps (0=auto) <input id=diskBitrate type=number value=0><button onclick=calcDisk()>Calculate</button><p id=diskOut></p></div><div class=card><h3>Focal Length Calculator</h3>Sensor <select id=focalSensor><option value=3.6>1/4 inch</option><option value=4.8 selected>1/3 inch</option><option value=5.6>1/2.8 inch</option><option value=5.9>1/2.7 inch</option><option value=6.4>1/2 inch</option><option value=7.2>1/1.8 inch</option></select> Object distance (m) <input id=focalDist type=number value=10> Object/scene width (m) <input id=focalWidth type=number value=5><button onclick=calcFocal()>Calculate</button><p id=focalOut></p></div><div class=card><h3>NVR Channel Calculator</h3>NVR number <input id=nvrNum type=number value=1> IPC number <input id=nvrIpc type=number value=16> Main Mbps <input id=nvrMain type=number value=4> Sub Mbps <input id=nvrSub type=number value=1><button onclick=calcNvrChannels()>Calculate</button><p id=nvrChOut></p></div><div class=card><h3>PoE Calculator</h3>Cameras <input id=poeCams type=number value=16> Watts/camera <input id=poeWatts type=number value=12> Switch budget W <input id=poeBudget type=number value=250><button onclick=calcPoe()>Calculate</button><p id=poeOut></p></div></section>

<section id=nvrTab class=tab style=display:none><h2>NVR Camera Passwords</h2><p>Enter NVR admin details here only. Credentials are not saved, logged or uploaded; password field is cleared after connecting. Password is shown only if the NVR official API returns it in plaintext (Hikvision may). Dahua/UNV/Wisenet/Hanwha/CP Plus: Password not exposed by this NVR. No brute-force, decrypt, exploit or bypass.</p>IP <input id=nvrIp placeholder='192.168.1.100'> Brand <select id=nvrBrand><option>Hikvision</option><option>Dahua</option><option>UNV</option><option>Wisenet / Hanwha</option><option>CP Plus</option><option>Other</option></select> Port <input id=nvrPort type=number value=80> Username <input id=nvrUser value=admin> Password <input id=nvrPass type=password><button onclick=loadNvrCameras()>Connect and List Cameras</button><button onclick=clearNvr()>Clear</button><p id=nvrStatus></p><div id=nvrResults></div><h3>IP change / re-add guidance</h3><p>Note channel, camera IP, username and known password. Change camera IP in manufacturer tool or camera web page, then in NVR delete offline channel and re-add with new IP, same username/password, protocol and port. Test login before saving.</p></section><section id=resetTab class=tab style=display:none><h2>Device Reset Assistant</h2><p>Official reset only. AinV Solution does not generate reset keys, crack passwords or bypass security.</p>Brand <select id=resetBrand><option>Hikvision</option><option>Dahua</option><option>UNV</option><option>Wisenet / Hanwha</option><option>CP Plus</option><option>Other</option></select> Device IP <input id=resetIp> Model <input id=resetModel> Serial <input id=resetSerial> MAC <input id=resetMac> Site/customer <input id=resetSite> Contact email <input id=resetEmail><button onclick=generateResetRequest()>Generate Reset Request</button><h3>XML request (.xml)</h3><textarea id=resetXml rows=10 style='width:95%'></textarea><button onclick=copyResetText('resetXml')>Copy XML</button><h3>Text request (.txt)</h3><textarea id=resetTxt rows=10 style='width:95%'></textarea><button onclick=copyResetText('resetTxt')>Copy Text</button><h3>Official steps</h3><p>Hikvision: SADP/HiTools select device, Forgot Password, export XML, email supplier/manufacturer with site proof, receive key/code, apply in SADP/HiTools, set new password.</p><p>Dahua IPC: ConfigTool/DMSS QR or Forgot Password, scan QR, email supplier/manufacturer with XML/details, receive code, apply in official tool. Dahua NVR: mainly local GUI Forgot Password flow / supplier support.</p><p>UNV: EZTools, QR/email or official form, or physical reset button if model supports it; apply received code in EZTools.</p><p class='muted'><b>Wisenet / Hanwha:</b> Wisenet is the Hanwha Vision brand (formerly Samsung Techwin). 1) Confirm model, serial and IP in Wisenet Device Manager, SSM or Wisenet Viewer on the same network. 2) If the admin password is lost, follow the model manual for the physical reset button (often inside the dome or on the rear panel): with power on, hold reset until the device restarts (many models about 5 seconds; some require holding reset while reconnecting power), then activate again and set a new admin password. Exact timing and button location vary by model. 3) If there is no accessible reset button or reset fails, send the reset summary to Hanwha Vision support or the supplier with proof of ownership. Do not use unofficial reset tools.</p><p class='muted'><b>CP Plus:</b> 1) Confirm model and serial, and try the official CP Plus app or tools (for example gCMOB) on the same network. 2) Many CP Plus cameras and recorders support the on-screen Forgot Password flow (QR code, security question or email) when shown, or a physical reset button held for about 10 seconds with power on; always check the model manual first. 3) If the device stays locked, send the reset summary to CP Plus support or the Aditya Infotech supplier with proof of purchase for the official unlock process. After reset, activate again, set a strong password and re-add the camera to the recorder.</p><p>Other: supplier/manufacturer official support with serial/MAC/site proof.</p>Received reset key/code (reference only, not saved) <input id=resetKey style='width:60%'><button onclick=clearReset()>Clear Key and Request</button><p>If admin password is known, factory reset only via official device login/API with confirmation.</p></section><script>
let DEV=[],FREE=[];
async function j(u,o){let r=await fetch(u,o);return r.json()}
function esc(x){return String(x??'').replace(/[&<>\"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]))}
function tab(id,btn){try{document.querySelectorAll('section.page,section.tabpage').forEach(function(s){var p=s.parentNode;while(p&&p!==document.body){if(p.classList&&(p.classList.contains('page')||p.classList.contains('tabpage'))){p.parentNode.appendChild(s);break;}p=p.parentNode;}});}catch(e){}if(id==='resetTab'&&typeof populateResetDevices==='function')populateResetDevices();document.querySelectorAll('.tab').forEach(x=>x.style.display='none');document.getElementById(id).style.display='block';
document.querySelectorAll('nav button').forEach(b=>b.classList.remove('on'));btn.classList.add('on');if(id=='siteTab')loadAll()}
let NV_UPDATE_EXE='';
async function checkUpdate(){updmsg.textContent='Checking...';let d=await j('/api/update/check');
if(d.error){updmsg.textContent=d.error;return}
NV_UPDATE_EXE=d.setup_url||d.exe_url||'';
updmsg.textContent=d.update_available?('Update available: v'+d.latest+' (current v'+d.current+') - press the Download button'):('You are on the latest version v'+d.current+' \u2713');
let db=document.getElementById('updDownloadBtn');if(db){db.style.display=d.update_available?'inline-block':'none';db.textContent='Download & Install v'+d.latest;}}
async function downloadUpdateExe(){let db=document.getElementById('updDownloadBtn');if(db)db.disabled=true;updmsg.textContent='Downloading the update; AinV Solution will install it and reopen...';
try{let d=await j('/api/update/download',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({url:NV_UPDATE_EXE})});
updmsg.textContent=d.ok?(d.installing?'Download complete, the installer is running - AinV Solution will close and reopen as the new version. Your data is safe.':('Download complete: '+d.path+' ('+Math.round(d.bytes/1024)+' KB).')):('Download failed: '+(d.error||'unknown'));}catch(e){updmsg.textContent='Download failed: '+e.message}
if(db)db.disabled=false}
async function applyUpdate(){if(!confirm('Install the update? Your site data will stay safe.'))return;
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
<button onclick="saveDevice('${d.ip}')">Save to Site</button></p></div>`).join('')+'</div>';
freeout.innerHTML=FREE.map(ip=>`<span>${ip}</span>`).join('')}
function ainvAsk(title,fields,okLabel){return new Promise(function(resolve){
let old=document.getElementById('ainvDlg');if(old)old.remove();
let wrap=document.createElement('div');wrap.id='ainvDlg';
wrap.style.cssText='position:fixed;inset:0;background:rgba(2,10,20,.72);z-index:99999;display:flex;align-items:center;justify-content:center;padding:18px;box-sizing:border-box';
let box=document.createElement('div');
box.style.cssText='background:#0b2239;color:#eaf4ff;border:1px solid #1f4d3a;border-radius:16px;padding:18px;width:100%;max-width:420px;box-sizing:border-box';
let h='<div style="font-size:18px;font-weight:800;margin-bottom:12px">'+title+'</div>';
fields.forEach(function(f,i){h+='<label style="display:block;font-size:13px;font-weight:700;color:#f5c542;margin:10px 0 5px">'+f.label+'</label>'
+'<input id="ainvDlgF'+i+'" type="'+(f.type||'text')+'" value="'+(f.value||'')+'" placeholder="'+(f.placeholder||'')+'" style="width:100%;box-sizing:border-box;padding:12px;border-radius:10px;border:1px solid #29506e;background:#07182b;color:#fff;font-size:16px">';});
h+='<div style="display:flex;gap:10px;margin-top:16px"><button id="ainvDlgCancel" style="flex:1;padding:13px;border-radius:10px;border:1px solid #29506e;background:#12314d;color:#fff;font-weight:700">Cancel</button>'
+'<button id="ainvDlgOk" style="flex:1;padding:13px;border-radius:10px;border:0;background:#1e9e6a;color:#fff;font-weight:800">'+okLabel+'</button></div>';
box.innerHTML=h;wrap.appendChild(box);document.body.appendChild(wrap);
document.getElementById('ainvDlgCancel').onclick=function(){wrap.remove();resolve(null);};
document.getElementById('ainvDlgOk').onclick=function(){
let vals=fields.map(function(f,i){return document.getElementById('ainvDlgF'+i).value.trim();});
wrap.remove();resolve(vals);};
let first=document.getElementById('ainvDlgF0');if(first)first.focus();});}
async function creds(){let v=await ainvAsk('Camera Login',[
{label:'Camera username (will not be saved)',value:'admin'},
{label:'Camera password (will not be saved)',type:'password'}],'Connect');
if(!v)return null;return{username:v[0],password:v[1]}}
async function onvifInfo(ip){let c=await creds();if(!c)return;scanmsg.textContent='Getting ONVIF details...';
let d=await j('/api/onvif/info',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({ip,...c})});
if(d.error){alert(d.error);return}
let dev=DEV.find(x=>x.ip==ip);dev.model=(d.manufacturer+' '+d.model).trim();dev.serial=d.serial;render();
scanmsg.textContent=ip+': '+dev.model+' | Serial '+d.serial+' | Firmware '+d.firmware}
async function editIp(ip){let c=await creds();if(!c)return;
let v=await ainvAsk('Change Camera IP',[
{label:'New IP (from the free IPs)',placeholder:'e.g. 192.168.1.64'},
{label:'Gateway IP',value:'192.168.1.1'},
{label:'Subnet mask',value:'255.255.255.0'}],'Change IP');
if(!v||!v[0])return;let nip=v[0],gw=v[1],mask=v[2];
if(FREE.length&&!FREE.includes(nip)&&!confirm(nip+' is not in the free list. Change it anyway?'))return;
if(!confirm('Change '+ip+' to '+nip+'? The camera may restart.'))return;
scanmsg.textContent='Changing the IP...';
let d=await j('/api/onvif/set-ip',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({ip,new_ip:nip,gateway:gw,mask,...c})});
alert(d.note||d.error||'Done');scanmsg.textContent=d.note||d.error}
async function saveDevice(ip){let d=DEV.find(x=>x.ip==ip);try{let all=await j('/api/all');if((all.devices||[]).some(x=>x.ip===ip)){scanmsg.textContent=ip+' already saved in Site Portal (duplicate prevented)';return;}}catch(e){}
let r=await j('/api/devices',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({name:d.hostname,type:d.type,model:d.model,ip:d.ip,mac:d.mac,status:'online',notes:'Serial: '+(d.serial||'')})});
scanmsg.textContent=r.ok?ip+' saved to Site Portal ✓':'Save error'}
let PLAN=[];
function batch(){let parts=bstart.value.split('.').map(Number);PLAN=[];
for(let i=0;i<Number(bcount.value);i++){let ip=parts.slice(0,3).join('.')+'.'+(parts[3]+i);
PLAN.push({name:bname.value+(i+1),ip})} 
batchout.innerHTML='<table>'+PLAN.map(p=>`<tr><td>${esc(p.name)}</td><td>${p.ip}</td></tr>`).join('')+'</table>'}
function batchCsv(){if(!PLAN.length)batch();let csv='Name,IP\n'+PLAN.map(p=>p.name+','+p.ip).join('\n');
if(window.ainvSaveDownload){ainvSaveDownload('netvora-ip-plan.csv',csv,'text/csv').then(r=>{batchout.innerHTML+='<p>'+(r.ok?'Saved to Downloads/'+r.name:r.message)+'</p>'});return}let a=document.createElement('a');a.href=URL.createObjectURL(new Blob([csv],{type:'text/csv'}));a.download='netvora-ip-plan.csv';a.click()}
let siteSaving=false;async function addSite(){if(siteSaving)return;siteSaving=true;try{let all=await j('/api/all');if((all.sites||[]).some(x=>String(x.name||'').trim().toLowerCase()===sname.value.trim().toLowerCase()&&String(x.location||'').trim().toLowerCase()===sloc.value.trim().toLowerCase())){smsg.textContent='Already saved (duplicate prevented)';siteSaving=false;return}}catch(e){}let d=await j('/api/sites',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({name:sname.value,location:sloc.value})});smsg.textContent=d.ok?'Site saved ✓':'Error';siteSaving=false;loadAll()}
async function addFault(){let d=await j('/api/faults',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({title:ftitle.value,solution:fsol.value})});smsg.textContent=d.ok?'Fault saved ✓':'Error';loadAll()}
function memTime(d){let m=String(d||'').match(/(\d{1,2})\/(\d{1,2})\/(\d{4})[^0-9]*(\d{1,2}):(\d{2})(?::(\d{2}))?\s*(AM|PM)?/i);if(m){let h=+m[4]%12;if(/pm/i.test(m[7]||''))h+=12;return new Date(+m[3],+m[2]-1,+m[1],h,+m[5],+(m[6]||0)).getTime()}let t=Date.parse(d||'');return isNaN(t)?null:t}
function dedupeMemoryNotes(list){let map={},order=[];(list||[]).forEach(m=>{if(!m||!String(m.site||'').trim())return;let k=String(m.site).trim().toLowerCase().replace(/\s+/g,' ')+'|'+String(m.notes||'').trim().toLowerCase().replace(/\s+/g,' ');if(!map[k]){map[k]=m;order.push(k)}else{let cur=memTime(map[k].date),nxt=memTime(m.date);if(nxt!==null&&(cur===null||nxt<cur))map[k]=m}});return order.map(k=>map[k])}
async function loadAll(){let d=await j('/api/all');let memRaw=[];try{memRaw=JSON.parse(localStorage.getItem('netvora_memory')||'[]')}catch(e){}let mem=dedupeMemoryNotes(memRaw);if(mem.length!==memRaw.length)localStorage.setItem('netvora_memory',JSON.stringify(mem));d.memoryNotes=mem;
all.innerHTML='<h3>Sites</h3>'+d.sites.map(s=>`<p><b>${esc(s.name)}</b> - ${esc(s.location||'')}</p>`).join('')+
'<h3>Saved Devices</h3>'+d.devices.map(x=>`<p>${esc(x.ip)} | ${esc(x.type||'')} | ${esc(x.model||'')} | ${esc(x.mac||'')}</p>`).join('')+
'<h3>Site Notes</h3>'+(d.memoryNotes||[]).map(m=>`<p><b>${esc(m.site)}</b> - ${esc(m.notes||'')} (${esc(m.date||'')})</p>`).join('')+
'<h3>Faults</h3>'+d.faults.map(f=>`<p><b>${esc(f.title)}</b> - ${esc(f.solution||'')} (${esc(f.status)})</p>`).join('')}
function $(i){return document.getElementById(i);}async function api(u,b){return j(u,b?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)}:undefined);}let nvrCams=[];let nvrBrand=''; async function discoverDevices(){$('discoveryOut').innerHTML='<p class=muted>Sending SADP and ONVIF discovery probes...</p>';try{let r=await api('/api/discover');discoveryDevices=r.devices||[];let h='<p class=muted>'+esc(r.message||'')+'</p>';(r.devices||[]).forEach(d=>{h+=`<div class=item><b>${esc(d.source)} - ${esc(d.ip)}</b><div class=muted>Model: ${esc(d.model||'Unknown')}</div><div class=muted>Serial: ${esc(d.serial||'')}</div><div class=muted>MAC: ${esc(d.mac||'')}</div><div class=muted>Firmware: ${esc(d.firmware||'')}</div><div class=muted>Activation: ${esc(d.activation||'')}</div></div>`});$('discoveryOut').innerHTML=h;}catch(e){$('discoveryOut').innerHTML='<p class=muted>Discovery failed: '+esc(e.message)+'</p>';}} async function loadNvrCameras(){let ip=$('nvrIp').value.trim(),brand=$('nvrBrand').value,user=$('nvrUser').value.trim(),pass=$('nvrPass').value,port=+$('nvrPort').value||80;if(!ip||!user||!pass){$('nvrOut').innerHTML='<p class=muted>Enter NVR IP, username and admin password.</p>';return;}nvrBrand=brand;$('nvrOut').innerHTML='<p class=muted>Connecting to the NVR using its official API...</p>';try{let r=await api('/api/nvr/cameras',{brand,ip,port,user,password:pass});nvrCams=r.cameras||[];let h='<p class=muted>'+esc(r.message||'')+'</p>';nvrCams.forEach((c,i)=>{h+=`<div class=item><b>Channel ${esc(c.channel||i+1)} - ${esc(c.ip||'')}</b><div class=muted>Username: ${esc(c.username||'')}</div><div class=muted>Password: ${c.exposed?esc(c.password||''):'Password not exposed by this NVR'}</div>${c.ip?`<button class='btn small' onclick='testCam(${i})'>Test Camera Login</button>`:''}<div class=muted id=nvrTest${i}></div></div>`});$('nvrOut').innerHTML=h;}catch(e){$('nvrOut').innerHTML='<p class=muted>Failed: '+esc(e.message)+'</p>';}$('nvrPass').value='';} function clearNvr(){$('nvrPass').value='';nvrCams=[];$('nvrOut').innerHTML='<p class=muted>Cleared. Credentials were not saved.</p>';} async function testCam(i){let c=nvrCams[i];if(!c)return;let el=$('nvrTest'+i);if(!c.exposed||!c.password){el.textContent='Password not exposed by this NVR, so a retrieved-password login test is not possible. Use the known camera password on the camera web page.';return;}el.textContent='Testing camera login...';try{let r=await api('/api/nvr/test',{brand:nvrBrand,ip:c.ip,port:c.port||80,user:c.username||'admin',password:c.password});el.textContent=(r.ok?'Login OK: ':'Login failed: ')+r.message;}catch(e){el.textContent='Login failed: '+e.message;}} function xesc(s){return String(s||'').split('&').join('&amp;').split('<').join('&lt;').split('>').join('&gt;');} let resetDeviceOptions=[];let discoveryDevices=[];function setResetStatus(msg,ok){let s=$('resetStatus');if(s)s.innerHTML='<span style=color:'+(ok?'#4ade80':'#f87171')+'>'+esc(msg)+'</span>';}function inferResetBrand(text){let t=String(text||'').toLowerCase();if(/wisenet|hanwha|samsung techwin|(^|[^a-z0-9])(qnd|qnv|xnd|xnv|snp|snd|snv|pnd|pnv|tnd|tnv|lnd|lnv|hrx|xrn|qrn|prn|wrn)-/.test(t))return 'Wisenet / Hanwha';if(/cp[ -]?plus|cpplus|aditya infotech|(^|[^a-z0-9])cp-[a-z]/.test(t))return 'CP Plus';if(t.indexOf('hik')>=0||t.indexOf('ezviz')>=0)return 'Hikvision';if(t.indexOf('dahua')>=0||t.indexOf('imou')>=0)return 'Dahua';if(t.indexOf('uniview')>=0||t.indexOf('unv')>=0)return 'UNV';return '';}function resetTextField(text,label){let t=String(text||'');let i=t.toLowerCase().indexOf(label);if(i<0)return '';let rest=t.slice(i+label.length);while(rest.length&&(rest.charAt(0)===':'||rest.charAt(0)==='='||rest.charAt(0)===' '))rest=rest.slice(1);let end=rest.length;[';',','].forEach(function(sep){let k=rest.indexOf(sep);if(k>=0&&k<end)end=k;});return rest.slice(0,end).trim();}function fillResetFromDevice(d,source){if(!d)return;$('resetIp').value=d.ip||'';$('resetModel').value=d.model||'';$('resetSerial').value=d.serial||'';if(d.mac)$('resetMac').value=d.mac;$('resetBrand').value=inferResetBrand(d.brandText||d.label||'');let missing=[];if(!$('resetBrand').value)missing.push('Brand');if(!$('resetIp').value.trim())missing.push('Device IP');if(!$('resetModel').value.trim())missing.push('Model');if(!$('resetSerial').value.trim())missing.push('Serial number');setResetStatus('Auto-filled from '+source+': '+d.label+(missing.length?'. Still required: '+missing.join(', ')+'.':'. All required fields are filled.'),!missing.length);}async function populateResetDevices(){let saved=[];try{let d=await j('/api/all');saved=d.devices||[];}catch(e){}resetDeviceOptions=[];(discoveryDevices||[]).forEach(function(d){resetDeviceOptions.push({label:'Discovered: '+(d.model||d.source||'Device')+' - '+(d.ip||''),ip:d.ip||'',model:d.model||'',serial:d.serial||'',mac:d.mac||'',brandText:(d.brand||'')+' '+(d.source||'')+' '+(d.model||'')});});(DEV||[]).forEach(function(d){resetDeviceOptions.push({label:'Scanned: '+(d.type||'Device')+' - '+d.ip,ip:d.ip||'',model:d.model||'',serial:d.serial||'',mac:d.mac||'',brandText:(d.hostname||'')+' '+(d.type||'')+' '+(d.model||'')});});saved.forEach(function(d){resetDeviceOptions.push({label:'Saved: '+(d.name||d.ip)+' - '+d.ip,ip:d.ip||'',model:d.model||'',serial:resetTextField(d.notes||'','serial'),mac:d.mac||'',brandText:(d.brand||'')+' '+(d.type||'')+' '+(d.name||'')+' '+(d.notes||'')});});let sel=$('resetDevicePick');if(!sel)return;let current=sel.value;let html='<option value=>Select saved / scanned device (optional)</option>';resetDeviceOptions.forEach(function(d,i){html+='<option value='+i+'>'+esc(d.label)+'</option>';});sel.innerHTML=html;if(current!==''&&resetDeviceOptions[Number(current)])sel.value=current;if(!$('resetIp').value.trim()&&resetDeviceOptions.length){sel.value='0';fillResetFromDevice(resetDeviceOptions[0],'your devices');}}function applyResetDevicePick(){let i=$('resetDevicePick').value;if(i==='')return;fillResetFromDevice(resetDeviceOptions[Number(i)],'selected device');}function validResetIp(ip){let p=String(ip||'').split('.');return p.length===4&&p.every(function(x){return x!==''&&Number(x)>=0&&Number(x)<=255;});}function validateResetRequest(brand,ip,model,serial){let missing=[];if(!brand)missing.push(['Brand','resetBrand']);if(!ip)missing.push(['Device IP','resetIp']);if(!model)missing.push(['Model','resetModel']);if(!serial)missing.push(['Serial number','resetSerial']);if(missing.length){$('resetXml').value='';$('resetTxt').value='';setResetStatus('Please fill required field(s) before generating: '+missing.map(function(m){return m[0];}).join(', ')+'.',false);$(missing[0][1]).focus();return false;}if(!validResetIp(ip)){$('resetXml').value='';$('resetTxt').value='';setResetStatus('Please enter a valid Device IP address (for example 192.168.1.64) before generating.',false);$('resetIp').focus();return false;}return true;}function generateResetRequest(){let brand=$('resetBrand').value,ip=$('resetIp').value.trim(),model=$('resetModel').value.trim(),serial=$('resetSerial').value.trim(),mac=$('resetMac').value.trim(),site=$('resetSite').value.trim(),email=$('resetEmail').value.trim(),date=new Date().toISOString(),nl=String.fromCharCode(10);$('resetXml').value='<?xml version="1.0" encoding="UTF-8"?>'+nl+'<ResetRequest>'+nl+'  <Brand>'+xesc(brand)+'</Brand>'+nl+'  <DeviceIP>'+xesc(ip)+'</DeviceIP>'+nl+'  <Model>'+xesc(model)+'</Model>'+nl+'  <SerialNumber>'+xesc(serial)+'</SerialNumber>'+nl+'  <MAC>'+xesc(mac)+'</MAC>'+nl+'  <SiteCustomer>'+xesc(site)+'</SiteCustomer>'+nl+'  <ContactEmail>'+xesc(email)+'</ContactEmail>'+nl+'  <Date>'+date+'</Date>'+nl+'  <Note>Official password reset request. Please provide the manufacturer reset key/code or official reset instructions.</Note>'+nl+'</ResetRequest>';$('resetTxt').value='AinV Solution Device Reset Request'+nl+'Date: '+date+nl+'Brand: '+brand+nl+'Device IP: '+ip+nl+'Model: '+model+nl+'Serial Number: '+serial+nl+'MAC: '+mac+nl+'Site/Customer: '+site+nl+'Contact Email: '+email+nl+nl+'Please provide the official manufacturer reset key/code or reset instructions for this devices. This request was prepared for the supplier/manufacturer official reset process.';} function copyResetText(which){let t=$(which===0||which==='resetXml'?'resetXml':'resetTxt');if(!t||!t.value.trim()){setResetStatus('Generate the reset request first, then copy it.',false);return;}t.select();try{document.execCommand('copy');alert('Copied. Paste it into an email or save it as a '+(which==0?'.xml':'.txt')+' file.');}catch(e){alert('Select the text and copy it manually.');}} function clearReset(){$('resetKey').value='';$('resetXml').value='';$('resetTxt').value='';let s=$('resetStatus');if(s)s.innerHTML='';} function recBitrate(base,enc,fps){let v=(parseFloat(base)||2)*((parseFloat(fps)||25)/25);if(enc=='H.264')v*=1.8;return v;} function calcBandwidth(){let ch=parseFloat($('bwChannels').value)||0,per=recBitrate($('bwRes').value,$('bwEnc').value,$('bwFps').value),total=per*ch;$('bwOut').textContent=$('bwType').value+': recommended '+per.toFixed(2)+' Mbps per channel, total '+total.toFixed(2)+' Mbps, with 20% headroom '+(total*1.2).toFixed(2)+' Mbps incoming.';} function calcDisk(){let manual=parseFloat($('diskBitrate').value)||0,per=manual>0?manual:recBitrate($('diskRes').value,$('diskEnc').value,$('diskFps').value),cams=parseFloat($('diskCams').value)||0;if($('diskMode').value=='time'){let hdd=parseFloat($('diskHdd').value)||0,days=(per*cams)>0?(hdd*1000*8)/(per*cams*86400):0;$('diskOut').textContent='At '+per.toFixed(2)+' Mbps per camera x '+cams+' cameras, '+hdd+' GB records about '+days.toFixed(1)+' days ('+(days*24).toFixed(0)+' hours).';}else{let d=parseFloat($('diskDays').value)||0,gb=per*cams*d*86400/8/1000;$('diskOut').textContent='At '+per.toFixed(2)+' Mbps per camera x '+cams+' cameras for '+d+' days: about '+gb.toFixed(0)+' GB ('+(gb/1000).toFixed(2)+' TB). Add 10-20% margin.';}} function calcFocal(){let sensor=parseFloat($('focalSensor').value)||5.6,dist=parseFloat($('focalDist').value)||0,width=parseFloat($('focalWidth').value)||0;if(!dist||!width){$('focalOut').textContent='Enter object distance and scene width.';return;}let f=sensor*dist/width,fov=2*Math.atan(sensor/(2*f))*180/Math.PI,lenses=[2.8,3.6,4,6,8,12,16,25],near=lenses[0];lenses.forEach(x=>{if(Math.abs(x-f)<Math.abs(near-f))near=x;});$('focalOut').textContent='Focal length about '+f.toFixed(1)+' mm (nearest common lens '+near+' mm), horizontal view about '+fov.toFixed(0)+' degrees.';} function calcNvrChannels(){let nvrs=parseFloat($('nvrCalcNvrs').value)||1,ipcs=parseFloat($('nvrCalcIpcs').value)||0,total=ipcs*((parseFloat($('nvrCalcMain').value)||0)+(parseFloat($('nvrCalcSub').value)||0));$('nvrCalcOut').textContent='Total incoming bandwidth about '+total.toFixed(2)+' Mbps for '+ipcs+' IPCs, about '+(total/nvrs).toFixed(2)+' Mbps and '+Math.ceil(ipcs/nvrs)+' channels per NVR. Add 20% headroom: '+(total*1.2).toFixed(2)+' Mbps.';} function calcPoe(){let total=(parseFloat($('poeCams').value)||0)*(parseFloat($('poeWatts').value)||0),budget=parseFloat($('poeBudget').value)||0;$('poeOut').textContent='Total PoE load '+total.toFixed(1)+' W, budget '+budget+' W, remaining '+(budget-total).toFixed(1)+' W - '+(total<=budget?'OK':'OVER BUDGET, use a larger PoE switch or split cameras')+'.';} function calc(){let c=+cams.value,m=+mbps.value,d=+days.value,w=+watts.value;
let bw=c*m,spare=bw*1.2,gb=m*10.8*c*d,poe=c*w;
calcout.innerHTML=`Total bandwidth: <b>${bw} Mbps</b> (with 20% spare: <b>${spare.toFixed(1)} Mbps</b>)<br>`+
`Storage for ${d} days: <b>${Math.round(gb).toLocaleString()} GB</b> (about ${(gb/1000).toFixed(1)} TB) - use a larger disk than this<br>`+
`PoE total: <b>${poe} W</b> - use a switch with more watts than this`}
checkUpdate();</script><script>/*netvora-extra-marker*/
</script><script>/*SITE_VAULT_START*/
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

/*SITE_VAULT_END*/
window.SAVED=[];
function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
function modelFromSerial(serial,model){model=String(model||'').trim();if(model&&!/^\d+$/.test(model))return model;let s=String(serial||'').trim().toUpperCase();let m=s.match(/^([A-Z]{2,4}-[A-Z0-9]+(?:-[A-Z0-9]+)?)/);if(!m)return model;let v=m[1];v=v.replace(/(20\d{2}(0[1-9]|1[0-2])([0-2]\d|3[01])).*$/,'');v=v.replace(/([A-Z]\d)\d{6,}$/,'$1');return v}
window.modelFromSerial=modelFromSerial;
function tab(id,btn){let target=document.getElementById(id);if(!target){id='home';target=document.getElementById('home');}if(target&&target.parentNode!==document.body)document.body.appendChild(target);document.querySelectorAll('section.tab').forEach(s=>{let on=s.id===id;s.classList.toggle('on',on);s.style.display=on?'block':'none'});document.querySelectorAll('nav button').forEach(b=>b.classList.toggle('on',b.dataset.tab===id));window.scrollTo(0,0);if(id==='home'&&typeof updateHomeCounts==='function')try{updateHomeCounts()}catch(e){}if(id==='savedTab')loadSaved();if(id==='resetTab'&&typeof populateResetDevices==='function')populateResetDevices()}
function devKey(d){return String(d.mac||d.serial||d.ip||'').toLowerCase()}
function isSaved(d){let k=devKey(d);return (window.SAVED||[]).some(x=>devKey(x)===k||(d.ip&&x.ip===d.ip))}
function deviceLabel(d){let h=String(d.hostname||d.name||'').trim();if(h&&h!==d.ip)return h;if(String(d.ip||'').endsWith('.1'))return 'Gateway';return d.type||'Device'}
window.SCAN_SEL=window.SCAN_SEL||{};window.SCAN_SAVE_OPEN=false;
function scanSelRows(){return ((typeof DEV!=="undefined"?DEV:window.DEV)||[]).filter(d=>window.SCAN_SEL[String(d.ip||'').toLowerCase()])}
function toggleScanSel(ip){let k=String(ip||'').toLowerCase();if(window.SCAN_SEL[k])delete window.SCAN_SEL[k];else window.SCAN_SEL[k]=1;render()}
function openSaveScanSelected(){if(!scanSelRows().length){alert('First select a device.');return}window.SCAN_SAVE_OPEN=true;window.SAVED_SAVE_OPEN=true;render();let i=document.getElementById('scanGroupName');if(i)i.focus()}
async function confirmSaveScanSelected(){let rows=scanSelRows();if(!rows.length){alert('First select a device.');return}
 let name=(document.getElementById('scanGroupName')?.value||window.SAVED_SAVE_NAME||'').trim();
 let r=await saveGroupNamed(name,rows);window.SCAN_SAVE_OPEN=false;window.SAVED_SAVE_OPEN=false;window.SAVED_SAVE_NAME='';
 window.SAVED_SAVE_MSG='✓ '+r.count+' device(s) saved in "'+r.name+'".';render();if(typeof renderSaved==='function')renderSaved()}
function deviceCard(d,i,src){let model=modelFromSerial(d.serial,d.model);let saved=isSaved(d);let rows=[['Hostname',deviceLabel(d)],['Type',d.type||d.device_type],['Brand',d.brand],['Model',model],['Serial',d.serial],['MAC',d.mac],['Ports',(d.ports||d.open_ports||[]).join(', ')||d.port],['Status',d.status||d.activation||'online']].filter(r=>r[1]&&String(r[1]).trim()&&String(r[1]).trim()!=='-');let selBox=(src==='scan')?`<label style="display:flex;gap:8px;align-items:center;font-weight:700"><input type=checkbox class=scanSelBox ${window.SCAN_SEL[String(d.ip||'').toLowerCase()]?'checked':''} onclick="toggleScanSel('${esc(d.ip)}')" style="width:22px;height:22px"> Select</label>`:'';
return `<article class=device-card>${selBox}<h4>${esc(d.ip||'No IP')} <small>${esc(deviceLabel(d))}</small></h4>`+rows.map(r=>`<p><b>${r[0]}:</b> ${esc(r[1])}</p>`).join('')+`<button class="savebtn${saved?' saved':''}" ${saved?'disabled':''} onclick="saveDevice(${i},'${src}',this)">${saved?'Saved':'Save'}</button></article>`}
function render(){let q=(document.getElementById('search')?.value||'').toLowerCase();let list=((typeof DEV!=="undefined"?DEV:window.DEV)||[]).map((d,i)=>[d,i]).filter(([d])=>!q||JSON.stringify(d).toLowerCase().includes(q));let out=document.getElementById('scanOut');if(out){let sn=scanSelRows().length;out.innerHTML='<h3>Online devices ('+list.length+' / '+((typeof DEV!=="undefined"?DEV:window.DEV)||[]).length+')</h3>'
 +(sn?'<div class="scanSelBar" style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:8px 0"><b>'+sn+' selected</b><button class=btn id=saveScanSelectedBtn style="background:#18a058;color:#fff;font-weight:800;padding:10px 22px" onclick=openSaveScanSelected()>💾 Save Selected</button><button class=btn onclick="window.SCAN_SEL={};render()">Clear</button></div>':'')
 +(window.SAVED_SAVE_MSG?'<p class="savedSaveMsg" style="color:#15803d;font-weight:700">'+esc(window.SAVED_SAVE_MSG)+'</p>':'')
 +(sn&&window.SCAN_SAVE_OPEN?saveSelPanelHtml('scanGroupName','confirmSaveScanSelected'):'')
 +'<div class=device-grid>'+list.map(([d,i])=>deviceCard(d,i,'scan')).join('')+'</div>'}let f=document.getElementById('freeOut');if(f)f.innerHTML='<h3>Free IPs ('+(window.FREE||[]).length+')</h3><p>'+(window.FREE||[]).map(esc).join(', ')+'</p>'}
async function saveDevice(i,src,btn){let d=(src==='sadp'?window.SADP:window.DEV)[i];if(!d||isSaved(d))return;let payload={...d,model:modelFromSerial(d.serial,d.model)};try{let r=await fetch('/api/devices',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});if(!r.ok)throw new Error(r.status)}catch(e){let all=[].concat(JSON.parse(localStorage.getItem('netvora_devices')||'[]'),JSON.parse(localStorage.getItem('netvora_saved')||'[]'),JSON.parse(localStorage.getItem('netvoraSavedIps')||'[]').map(function(ip){return typeof ip==='string'?{ip:ip,name:ip,type:'Device'}:ip;}));if(!all.some(x=>devKey(x)===devKey(payload)))all.push(payload);localStorage.setItem('netvora_saved',JSON.stringify(all))}window.SAVED.push(payload);if(btn){btn.textContent='Saved';btn.disabled=true;btn.classList.add('saved')}render();if(src==='sadp'&&typeof renderDiscovery==='function')renderDiscovery()}
async function loadSaved(){try{let r=await fetch('/api/all');let j=await r.json();window.SAVED=j.saved?.devices||j.saved||j.devices||[];if(j.groups)window.SAVED_GROUPS=j.groups}catch(e){window.SAVED=[].concat(JSON.parse(localStorage.getItem('netvora_devices')||'[]'),JSON.parse(localStorage.getItem('netvora_saved')||'[]'),JSON.parse(localStorage.getItem('netvoraSavedIps')||'[]').map(function(ip){return typeof ip==='string'?{ip:ip,name:ip,type:'Device'}:ip;}))}let local=[].concat(JSON.parse(localStorage.getItem('netvora_devices')||'[]'),JSON.parse(localStorage.getItem('netvora_saved')||'[]'),JSON.parse(localStorage.getItem('netvoraSavedIps')||'[]').map(function(ip){return typeof ip==='string'?{ip:ip,name:ip,type:'Device'}:ip;}));local.forEach(d=>{if(!window.SAVED.some(x=>x.ip===d.ip))window.SAVED.push(d)});
let _seen={},_clean=[];(window.SAVED||[]).forEach(d=>{if(!d||!d.ip)return;let k=String(d.ip).toLowerCase();if(_seen[k]){let o=_seen[k];Object.keys(d).forEach(f=>{let v=d[f];if(v==null||v===''||(Array.isArray(v)&&!v.length))return;if(f==='brand'&&(o.brand==='Other'||!o.brand)){o.brand=v;return;}if(f==='model'&&String(v).length>String(o.model||'').length){o.model=v;return;}if(!o[f]||(Array.isArray(o[f])&&!o[f].length))o[f]=v;});}else{_seen[k]=d;_clean.push(d);}});
window.SAVED=_clean;try{localStorage.setItem('netvora_devices',JSON.stringify(_clean));localStorage.setItem('netvora_saved','[]');localStorage.setItem('netvoraSavedIps','[]');}catch(e){}
renderSaved();render()}
function savedKind(d){let t=((d.type||'')+' '+(d.category||'')+' '+(d.model||'')+' '+(d.name||'')+' '+(d.hostname||'')).toLowerCase();if(/\bnvr\b/.test(t))return 'NVR';if(/\b(dvr|xvr)\b/.test(t))return 'DVR';if(/camera|ipc|ipcam|cctv/.test(t))return 'Camera';if(/zkteco|\bzk\b/.test(t))return 'ZK';if(/router|switch|gateway/.test(t))return 'Router/Switch';return 'Other';}
/*SAVED_SELECT_START*/
window.SAVED_SEL=window.SAVED_SEL||{};window.SAVED_FILTERED=[];window.SAVED_LAST_IDX=-1;
window.SAVED_GROUPS=window.SAVED_GROUPS||[];window.SAVED_SAVE_OPEN=false;window.SAVED_SAVE_MSG='';window.SAVED_SAVE_NAME='';
try{let _lg=JSON.parse(localStorage.getItem('ainview_saved_groups')||'[]');if(Array.isArray(_lg)&&_lg.length&&!window.SAVED_GROUPS.length)window.SAVED_GROUPS=_lg}catch(e){}
function persistSavedGroups(){try{localStorage.setItem('ainview_saved_groups',JSON.stringify(window.SAVED_GROUPS||[]))}catch(e){}}
async function saveGroupNamed(name,rows){name=String(name||'').trim()||'Saved Group';let ips=[];rows.forEach(d=>{if(d&&d.ip&&ips.indexOf(d.ip)<0)ips.push(d.ip)});
 try{let r=await fetch('/api/groups',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:name,devices:rows})});if(r.ok){let j=await r.json();if(j&&j.name)name=j.name;if(j&&j.ips)ips=j.ips}}catch(e){}
 window.SAVED_GROUPS=(window.SAVED_GROUPS||[]).filter(g=>String(g.name||'').toLowerCase()!==name.toLowerCase());
 window.SAVED_GROUPS.unshift({name:name,ips:ips});persistSavedGroups();
 rows.forEach(d=>{if(d&&d.ip&&!(window.SAVED||[]).some(x=>String(x.ip).toLowerCase()===String(d.ip).toLowerCase()))window.SAVED.push(d)});
 return {name:name,count:ips.length}}
function saveSelPanelHtml(inputId,confirmFn){return '<div class="saveSelPanel" style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:8px 0;padding:10px;border:2px solid #18a058;border-radius:10px;background:#ecfdf5">'
 +'<b>Save Selected:</b><input id='+inputId+' placeholder="Site / group name (for example Dar Al Buteen)" value="'+esc(window.SAVED_SAVE_NAME||'')+'" oninput="window.SAVED_SAVE_NAME=this.value" style="flex:1;min-width:200px;padding:9px;border-radius:8px;border:1px solid #94a3b8">'
 +'<button class=btn style="background:#18a058;color:#fff;font-weight:800;padding:10px 22px" onclick='+confirmFn+'()>Save</button>'
 +'<button class=btn onclick="window.SAVED_SAVE_OPEN=false;renderSaved();if(typeof render===\'function\')render()">Cancel</button></div>'}
function openSaveSelected(){if(!selectedSaved().length){alert('First select a device.');return}window.SAVED_SAVE_OPEN=true;window.SAVED_SAVE_MSG='';renderSaved();let i=document.getElementById('savedGroupName');if(i)i.focus()}
async function confirmSaveSelected(){let rows=selectedSaved();if(!rows.length){alert('First select a device.');return}
 let name=(document.getElementById('savedGroupName')?.value||window.SAVED_SAVE_NAME||'').trim();
 let r=await saveGroupNamed(name,rows);window.SAVED_SAVE_OPEN=false;window.SAVED_SAVE_NAME='';
 window.SAVED_SAVE_MSG='✓ '+r.count+' device(s) saved in "'+r.name+'".';renderSaved()}
function openSavedGroup(i){let g=(window.SAVED_GROUPS||[])[i];if(!g)return;let sel=document.getElementById('savedGroupFilter');if(sel)sel.value=g.name;
 window.SAVED_SEL={};(g.ips||[]).forEach(ip=>{window.SAVED_SEL[String(ip).toLowerCase()]=1});window.SAVED_SAVE_MSG='Group "'+g.name+'" opened: '+(g.ips||[]).length+' devices.';renderSaved()}
function savedGroupsBar(){let gs=window.SAVED_GROUPS||[];if(!gs.length)return '';
 return '<div class="savedGroupsBar" style="display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:6px 0"><b>Saved Groups:</b>'
 +gs.map((g,i)=>'<button class=btn onclick=openSavedGroup('+i+')>'+esc(g.name)+' ('+(g.ips||[]).length+')</button>').join('')
 +'<button class=btn onclick="let s=document.getElementById(\'savedGroupFilter\');if(s)s.value=\'\';renderSaved()">All Devices</button></div>'}
function savedSelKey(d){return String((d&&d.ip)||'').toLowerCase()}
function selectedSaved(){return (window.SAVED||[]).filter(d=>window.SAVED_SEL[savedSelKey(d)])}
function savedSelCount(){return selectedSaved().length}
function toggleSavedSel(ip,ev,idx){let k=String(ip||'').toLowerCase();let on=!window.SAVED_SEL[k];
 if(ev&&ev.shiftKey&&window.SAVED_LAST_IDX>=0&&typeof idx==='number'){let a=Math.min(window.SAVED_LAST_IDX,idx),b=Math.max(window.SAVED_LAST_IDX,idx);
  for(let i=a;i<=b;i++){let d=window.SAVED_FILTERED[i];if(d){if(on)window.SAVED_SEL[savedSelKey(d)]=1;else delete window.SAVED_SEL[savedSelKey(d)]}}}
 else{if(on)window.SAVED_SEL[k]=1;else delete window.SAVED_SEL[k]}
 if(typeof idx==='number')window.SAVED_LAST_IDX=idx;renderSaved()}
function selectAllSaved(){(window.SAVED_FILTERED||[]).forEach(d=>{window.SAVED_SEL[savedSelKey(d)]=1});renderSaved()}
function clearSavedSel(){window.SAVED_SEL={};window.SAVED_LAST_IDX=-1;renderSaved()}
function savedSelToolbar(list){let n=savedSelCount();let dis=n?'':' disabled';
 return '<div class="savedSelBar" style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:8px 0">'
 +'<button class=btn onclick=selectAllSaved()>Select All ('+list.length+' shown)</button>'
 +'<button class=btn onclick=clearSavedSel()'+dis+'>Clear</button>'
 +'<b class=savedSelCount>'+n+' selected</b>'
 +(n?'<button class=btn id=saveSelectedBtn style="background:#18a058;color:#fff;font-weight:800;padding:10px 22px" onclick=openSaveSelected()>💾 Save Selected</button>':'')
 +'<button class=btn onclick=copySelectedIps()'+dis+'>Copy IPs</button>'
 +'<button class=btn onclick=exportSelectedCsv()'+dis+'>Export CSV</button>'
 +'<button class=btn onclick=openSelectedIps()'+dis+'>Open IPs</button>'
 +'<button class=btn style="background:#b91c1c;color:#fff" onclick=deleteSelectedSaved()'+dis+'>Delete Selected</button>'
 +'<span class=muted>Shift+click = range select</span></div>'
 +(window.SAVED_SAVE_MSG?'<p class="savedSaveMsg" style="color:#15803d;font-weight:700">'+esc(window.SAVED_SAVE_MSG)+'</p>':'')
 +(n&&window.SAVED_SAVE_OPEN?saveSelPanelHtml('savedGroupName','confirmSaveSelected'):'')}
function copyTextFallback(t){let ta=document.createElement('textarea');ta.value=t;document.body.appendChild(ta);ta.select();try{document.execCommand('copy')}catch(e){}ta.remove()}
function copySelectedIps(){let ips=selectedSaved().map(d=>d.ip);if(!ips.length){alert('First select a device.');return}
 let t=ips.join('\n');if(navigator.clipboard&&navigator.clipboard.writeText)navigator.clipboard.writeText(t).catch(()=>copyTextFallback(t));else copyTextFallback(t);
 alert(ips.length+' IP(s) copied.')}
function savedCsv(rows){let q=v=>'"'+String(v==null?'':v).replace(/"/g,'""')+'"';
 let head=['IP','Name','Type','Brand','Model','Serial','MAC','Ports','Status'];
 return head.join(',')+'\n'+rows.map(d=>[d.ip,deviceLabel(d),d.type||'',d.brand||d.vendor||'',modelFromSerial(d.serial,d.model),d.serial||'',d.mac||'',(d.ports||d.open_ports||[]).join(' ')||d.port||'',d.status||'Saved'].map(q).join(',')).join('\n')}
function exportSelectedCsv(){let rows=selectedSaved();if(!rows.length){alert('First select a device.');return}
 let csv='\ufeff'+savedCsv(rows);
 if(window.ainvSaveDownload){ainvSaveDownload('ainview-selected-devices.csv',csv,'text/csv').then(r=>alert(r.ok?('Saved to Downloads/'+r.name+' ('+rows.length+' devices)'):r.message));return}
 let blob=new Blob([csv],{type:'text/csv'});let a=document.createElement('a');
 a.href=URL.createObjectURL(blob);a.download='ainview-selected-devices.csv';document.body.appendChild(a);a.click();a.remove();
 setTimeout(()=>URL.revokeObjectURL(a.href),2000)}
function openSelectedIps(){let rows=selectedSaved();if(!rows.length){alert('First select a device.');return}
 if(rows.length>5&&!confirm(rows.length+' device pages will open. OK?'))return;
 rows.forEach(d=>{fetch('/api/open-device',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({ip:d.ip})}).catch(()=>window.open('http://'+d.ip,'_blank'))})}
async function deleteSelectedSaved(){let rows=selectedSaved();if(!rows.length){alert('First select a device.');return}
 if(!confirm('Delete '+rows.length+' selected device(s) from Saved Devices? This cannot be undone.'))return;
 let ips=rows.map(d=>String(d.ip).toLowerCase());
 try{await fetch('/api/devices/delete',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({ips:ips,confirm:true})})}catch(e){}
 window.SAVED=(window.SAVED||[]).filter(d=>ips.indexOf(savedSelKey(d))<0);
 try{localStorage.setItem('netvora_devices',JSON.stringify(window.SAVED))}catch(e){}
 window.SAVED_SEL={};window.SAVED_LAST_IDX=-1;renderSaved();if(typeof render==='function')render();
 alert(rows.length+' device(s) deleted.')}
/*SAVED_SELECT_END*/
function renderSaved(){let q=(document.getElementById('savedSearch')?.value||'').toLowerCase();let tf=document.getElementById('savedTypeFilter')?.value||'';let bf=document.getElementById('savedBrandFilter')?.value||'';let sf=document.getElementById('savedStatusFilter')?.value||'';let gsel=document.getElementById('savedGroupFilter');let gf=gsel?gsel.value:'';
if(gsel){gsel.innerHTML='<option value="">All Groups / Sites</option>'+(window.SAVED_GROUPS||[]).map(g=>'<option'+(g.name===gf?' selected':'')+'>'+esc(g.name)+'</option>').join('');gf=gsel.value;}
let gips=null;if(gf){let g=(window.SAVED_GROUPS||[]).find(x=>x.name===gf);gips={};(g&&g.ips||[]).forEach(ip=>{gips[String(ip).toLowerCase()]=1});}let bsel=document.getElementById('savedBrandFilter');if(bsel){let brands=[...new Set((window.SAVED||[]).map(d=>d.brand||d.vendor).filter(Boolean))].sort();let cur=bsel.value;bsel.innerHTML='<option value="">All Brands</option>'+brands.map(b=>'<option'+(b===cur?' selected':'')+'>'+esc(b)+'</option>').join('');bf=bsel.value;}let list=(window.SAVED||[]).filter(d=>{if(gips&&!gips[String(d.ip||'').toLowerCase()])return false;if(q&&!JSON.stringify(d).toLowerCase().includes(q))return false;if(tf&&savedKind(d)!==tf)return false;if(bf&&(d.brand||d.vendor||'')!==bf)return false;let st=String(d.status||'').toLowerCase();if(sf==='online'&&!/online|up|reachable/.test(st))return false;if(sf==='offline'&&!/offline|down|unreachable/.test(st))return false;return true;});window.SAVED_FILTERED=list;let out=document.getElementById('savedOut');if(!out)return;let cell=v=>esc(v&&String(v).trim()?v:'—');out.innerHTML='<p>'+list.length+' / '+(window.SAVED||[]).length+' saved device(s)</p>'+savedGroupsBar()+savedSelToolbar(list)+(list.length?'<div style="overflow:auto;border:1px solid #cfe3d8;border-radius:10px"><table style="border-collapse:collapse;width:100%;font-size:14px"><thead><tr style="background:#0e3b2e;color:#fff"><th style="text-align:left;padding:8px"><input type=checkbox title="Select all shown" onclick=selectAllSaved()></th><th style="text-align:left;padding:8px">IP</th><th style="text-align:left;padding:8px">Name</th><th style="text-align:left;padding:8px">Type</th><th style="text-align:left;padding:8px">Brand</th><th style="text-align:left;padding:8px">Model</th><th style="text-align:left;padding:8px">Serial</th><th style="text-align:left;padding:8px">MAC</th><th style="text-align:left;padding:8px">Ports</th><th style="text-align:left;padding:8px">Status</th></tr></thead><tbody>'+list.map((d,ri)=>'<tr style="border-top:1px solid #d7e3ef;background:'+(window.SAVED_SEL[savedSelKey(d)]?'#d1fae5':(ri%2?'#f2f7fc':'#ffffff'))+'"><td style="padding:8px"><input type=checkbox class=savedSelBox data-ip="'+esc(d.ip)+'" '+(window.SAVED_SEL[savedSelKey(d)]?'checked ':'')+'onclick="toggleSavedSel(\''+esc(d.ip)+'\',event,'+ri+')"></td><td style="padding:8px"><a href="http://'+cell(d.ip)+'" data-open-ip="'+cell(d.ip)+'" title="Browser mein kholein" style="color:#0b5ed7;font-weight:700;text-decoration:underline">'+cell(d.ip)+'</a></td><td style="padding:7px 8px">'+cell(deviceLabel(d))+'</td><td style="padding:7px 8px">'+cell(d.type)+'</td><td style="padding:7px 8px">'+cell(d.brand)+'</td><td style="padding:7px 8px">'+cell(modelFromSerial(d.serial,d.model))+'</td><td style="padding:7px 8px">'+cell(d.serial)+'</td><td style="padding:7px 8px">'+cell(d.mac)+'</td><td style="padding:7px 8px">'+cell((d.ports||d.open_ports||[]).join(', '))+'</td><td style="padding:7px 8px">'+cell(d.status||'Saved')+'</td></tr>').join('')+'</tbody></table></div>':'<p>No saved devices yet. Scan kar ke Save dabayein.</p>')}
document.addEventListener('click',e=>{let a=e.target.closest?e.target.closest('[data-open-ip]'):null;if(a&&a.closest('#savedOut')){e.preventDefault();let ip=a.getAttribute('data-open-ip');fetch('/api/open-device',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({ip:ip})}).catch(()=>window.open('http://'+ip,'_blank'));}});
document.addEventListener('DOMContentLoaded',()=>{let scan=document.getElementById('scanTab');let out=document.getElementById('scanOut'),free=document.getElementById('freeOut');let sadp=[...scan.querySelectorAll('.card')].find(c=>/SADP|Discovery/i.test(c.textContent));if(sadp&&out){scan.insertBefore(out,sadp);if(free)scan.insertBefore(free,sadp)}let tools=document.getElementById('netvoraScanTools');if(tools&&scan&&!scan.contains(tools))scan.appendChild(tools);document.querySelectorAll('body > .card, body > section:not(.tab)').forEach(el=>{if(scan&&/Scan tools|confidence/i.test(el.textContent))scan.appendChild(el)});let seen={};document.querySelectorAll('nav button').forEach(b=>{let k=(b.dataset.tab||b.dataset.page||'')+'|'+b.textContent.trim().replace(/^[^A-Za-z]+/,'');let txt=b.textContent.trim().replace(/^[^A-Za-z]+/,'');if(seen[k]||seen['txt:'+txt])b.remove();seen[k]=1;seen['txt:'+txt]=1});tab('home');loadSaved()});
</script>"""


# --- AinV Ai standalone: shared data between AinV Solution and AinV Ai windows ---
# Both apps are separate processes (closing one never kills the other) but
# share %APPDATA%\AinView: same DB, and these prefs (Gemini key, learned
# answers, language/voice, ENCRYPTED Site Vault envelope only - never a
# plaintext password) sync through this file so either window sees the same.
SHARED_PREF_KEYS = {"ainv_gemini_key","ainv_gemini_model","ainv_lang",
    "ainv_learned","ainv_voice_name","ainv_voice_on","netvora_site_vault_v1"}
def _shared_prefs_path(): return os.path.join(DATA_DIR, "shared_prefs.json")
def shared_prefs_get():
    try:
        with open(_shared_prefs_path(), encoding="utf-8") as f: d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception: return {}
def shared_prefs_set(items):
    cur = shared_prefs_get(); changed = False
    for k, rec in (items or {}).items():
        if k not in SHARED_PREF_KEYS or not isinstance(rec, dict): continue
        v, t = rec.get("v"), rec.get("t") or 0
        if not isinstance(v, str) or len(v) > 2000000: continue
        if k == "netvora_site_vault_v1" and v and "netvora" not in v and "cipher" not in v and "salt" not in v:
            continue  # only the encrypted envelope may sync, never plaintext
        old = cur.get(k) or {}
        if t >= (old.get("t") or 0) and old.get("v") != v:
            cur[k] = {"v": v, "t": t}; changed = True
    if changed:
        tmp = _shared_prefs_path() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f: json.dump(cur, f)
        try: os.chmod(tmp, 0o600)
        except Exception: pass
        os.replace(tmp, _shared_prefs_path())
    return cur

def ai_startup_status():
    """Start-with-Windows for AinV Ai only. Default OFF: no registry entry
    exists until Mussawar turns the Settings toggle on himself."""
    if platform.system() != "Windows":
        return {"ok": True, "enabled": False, "supported": False,
                "message": "Start with Windows is only available on a Windows laptop."}
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Run") as k:
            val, _ = winreg.QueryValueEx(k, "AinV Ai")
        return {"ok": True, "enabled": bool(val), "supported": True}
    except FileNotFoundError:
        return {"ok": True, "enabled": False, "supported": True}
    except Exception as e:
        return {"ok": False, "enabled": False, "supported": True, "message": str(e)}

def ai_startup_set(enabled):
    if platform.system() != "Windows":
        return {"ok": False, "enabled": False, "supported": False,
                "message": "Start with Windows is only available on a Windows laptop."}
    try:
        import winreg
        exe = sys.executable if getattr(sys, "frozen", False) else ""
        ai_exe = os.path.join(os.path.dirname(exe), "AinV-Ai.exe") if exe else ""
        cmd = '"%s"' % ai_exe if ai_exe and os.path.exists(ai_exe) else (
            '"%s" --ai' % exe if exe else '"%s" "%s" --ai' % (sys.executable, os.path.abspath(__file__)))
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Run") as k:
            if enabled: winreg.SetValueEx(k, "AinV Ai", 0, winreg.REG_SZ, cmd)
            else:
                try: winreg.DeleteValue(k, "AinV Ai")
                except FileNotFoundError: pass
        return {"ok": True, "enabled": bool(enabled), "supported": True}
    except Exception as e:
        return {"ok": False, "enabled": False, "supported": True, "message": str(e)}


STANDALONE_JS = """<script>
/* AinV Ai standalone sync + Start-with-Windows toggle (laptop only).
   Shared prefs: Gemini key/learned/language/voice + encrypted vault
   envelope sync between AinV Solution and AinV Ai windows via local backend. */
(function(){
 var KEYS=['ainv_gemini_key','ainv_gemini_model','ainv_learned','ainv_voice_name','ainv_voice_on','netvora_site_vault_v1'];
 var snap={};
 function localPrefs(){var o={};KEYS.forEach(function(k){try{var v=localStorage.getItem(k);if(v!=null)o[k]=v;}catch(e){}});return o;}
 function sync(){
  fetch('/api/shared-prefs').then(function(r){return r.json();}).then(function(d){
   var remote=d.prefs||{}, local=localPrefs(), push={}, now=Date.now();
   KEYS.forEach(function(k){
    var rv=remote[k]?remote[k].v:undefined, lv=local[k];
    if(rv!==undefined && snap[k]===undefined && lv!==rv){
      try{localStorage.setItem(k,rv);}catch(e){} snap[k]=rv;
    } else if(lv!==undefined && lv!==rv && snap[k]!==lv){
      push[k]={v:lv,t:now}; snap[k]=lv;
    } else if(lv!==undefined){ snap[k]=lv; }
   });
   if(Object.keys(push).length)fetch('/api/shared-prefs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({prefs:push})}).catch(function(){});
  }).catch(function(){});
 }
 sync(); setInterval(sync,4000);
 function addToggle(){
  var st=document.getElementById('settingsTab');
  if(!st||document.getElementById('ainvStartupToggle'))return;
  var card=st.querySelector('.card')||st;
  var div=document.createElement('div');
  div.innerHTML='<h3 style="margin-top:18px">Startup</h3>'
   +'<label style="display:flex;gap:6px;align-items:center;margin:8px 0"><input type="checkbox" id="ainvStartupToggle"> Start with Windows</label>'
   +'<p id="ainvStartupMsg" style="opacity:.75;margin:4px 0"></p>';
  card.appendChild(div);
  var cb=document.getElementById('ainvStartupToggle'), msg=document.getElementById('ainvStartupMsg');
  fetch('/api/ai/startup').then(function(r){return r.json();}).then(function(d){
    cb.checked=!!d.enabled; if(!d.supported){cb.disabled=true;msg.textContent=d.message||'';}
  }).catch(function(){});
  cb.onchange=function(){
    fetch('/api/ai/startup',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({enabled:cb.checked})})
     .then(function(r){return r.json();}).then(function(d){
       cb.checked=!!d.enabled;
       msg.textContent=d.ok?(d.enabled?'On':'Off'):(d.message||'Failed.');
     }).catch(function(){msg.textContent='Failed. Try again.';});
  };
 }
 var tries=0, iv=setInterval(function(){addToggle();if(document.getElementById('ainvStartupToggle')||++tries>20)clearInterval(iv);},500);
})();
</script>"""

AI_ONLY_JS = """<script>
/* Standalone AinV Ai window: sirf Ai, poori window. AinV Solution ke pages
   is window mein nahi dikhte; data/key/vault wohi shared hai. */
(function(){
 var st=document.createElement('style');
 st.textContent='header,nav,#mainNav{display:none!important}'
  +'body{margin:0;background:#0b1f2a!important}'
  +'section.tab{display:none!important}'
  +'#assistantTab{display:block!important;position:fixed!important;inset:0!important;width:100vw!important;height:100vh!important;right:auto!important;bottom:auto!important;border-radius:0!important;border:none!important;margin:0!important;max-width:none!important;padding:0!important;box-sizing:border-box}'
  +'#settingsTab{margin:0!important;max-width:none!important}'
  +'#settingsTab.ainvShow{display:block!important;position:fixed!important;inset:0!important;z-index:10001;overflow-y:auto;background:#0b1f2a;padding:18px 12px;box-sizing:border-box}'
  +'#settingsTab.ainvShow .card{max-width:560px;margin:0 auto;border-radius:18px;background:#12242f!important;color:#e6f4f1!important}'
  +'#settingsTab.ainvShow h2,#settingsTab.ainvShow h3,#settingsTab.ainvShow h4,#settingsTab.ainvShow label,#settingsTab.ainvShow p{color:#e6f4f1!important}'
  +'#settingsTab.ainvShow .ainvChip{color:#e6f4f1!important}'
  +'#settingsTab.ainvShow input,#settingsTab.ainvShow select{background:#0b1f2a!important;color:#e6f4f1!important;border:1px solid rgba(255,255,255,.25)!important}'
  +'#ainvMin,#ainvClose{display:none!important}'
  +'#ainvHead{flex-wrap:wrap}#ainvAssistant{height:100vh!important;box-sizing:border-box}';
 document.head.appendChild(st);
 function boot(){
  var a=document.getElementById('assistantTab');
  if(!a){setTimeout(boot,300);return;}
  a.style.display='block';
  var head=document.getElementById('ainvHead');
  if(head&&!document.getElementById('ainvStandaloneSettings')){
    var b=document.createElement('button');b.id='ainvStandaloneSettings';b.type='button';
    b.textContent='\u2699 Settings';
    b.style.cssText='padding:8px 14px;border-radius:999px;border:1px solid rgba(45,212,191,.5);background:transparent;color:#e6f4f1;cursor:pointer';
    b.onclick=function(){var s=document.getElementById('settingsTab');if(s)s.classList.toggle('ainvShow');};
    document.addEventListener('keydown',function(e){if(e.key==='Escape'){var s=document.getElementById('settingsTab');if(s&&s.classList.contains('ainvShow')){s.classList.remove('ainvShow');var i=document.getElementById('ainvInput');if(i)i.focus();}}});
    head.appendChild(b);
    /* Version saaf dikhe + Check Update asal check kare (backend
       /api/update/check, update mile to wahi download/install flow). */
    var pill=document.createElement('span');pill.id='ainvAiVersion';
    pill.textContent='Version ...';
    pill.style.cssText='padding:8px 12px;border-radius:999px;border:1px solid rgba(212,175,55,.55);color:#facc15;font-weight:700';
    head.appendChild(pill);
    fetch('/api/version').then(function(r){return r.json();}).then(function(d){
      pill.textContent='Version '+(d.version||'?');
    }).catch(function(){pill.textContent='Version ?';});
    var ub=document.createElement('button');ub.id='ainvAiCheckUpdate';ub.type='button';
    ub.textContent='\\u2b07 Check Update';
    ub.style.cssText='padding:8px 14px;border-radius:999px;border:1px solid rgba(45,212,191,.5);background:transparent;color:#e6f4f1;cursor:pointer';
    head.appendChild(ub);
    var bar=document.createElement('div');bar.id='ainvAiUpdateBar';
    bar.style.cssText='display:none;padding:8px 14px;color:#e6f4f1;background:rgba(4,120,87,.25);border-bottom:1px solid rgba(45,212,191,.4);font-size:14px';
    head.parentNode.insertBefore(bar,head.nextSibling);
    var installUrl='';
    ub.onclick=function(){
      bar.style.display='block';bar.textContent='Checking for update...';ub.disabled=true;
      fetch('/api/update/check').then(function(r){return r.json();}).then(function(d){
        ub.disabled=false;
        if(d.error){bar.textContent='Update check failed: '+d.error;return;}
        if(!d.update_available){bar.textContent='You are on the latest version v'+d.current+' \\u2713';return;}
        installUrl=d.setup_url||d.exe_url||'';
        bar.innerHTML='';
        var msg=document.createElement('span');
        msg.textContent='Update available: v'+d.latest+' (current v'+d.current+') ';
        var ib=document.createElement('button');ib.type='button';ib.id='ainvAiInstallUpdate';
        ib.textContent='Download & Install v'+d.latest;
        ib.style.cssText='padding:6px 14px;border-radius:999px;border:0;background:#18a058;color:#fff;font-weight:700;cursor:pointer';
        ib.onclick=function(){
          ib.disabled=true;msg.textContent='Downloading the update; AinV Solution will install it and reopen... ';
          fetch('/api/update/download',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({url:installUrl})})
           .then(function(r){return r.json();}).then(function(x){
             msg.textContent=x.ok?(x.installing?'Download complete, the installer is running - the app will close and reopen as the new version. Your data is safe.':('Download complete: '+x.path)):('Download failed: '+(x.error||'unknown'));
             ib.disabled=false;
           }).catch(function(e){msg.textContent='Download failed: '+e.message;ib.disabled=false;});
        };
        bar.appendChild(msg);bar.appendChild(ib);
      }).catch(function(e){ub.disabled=false;bar.textContent='Update check failed: '+e.message;});
    };
  }
  var inp=document.getElementById('ainvInput');if(inp)inp.focus();
 }
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',boot);else boot();
})();
</script>"""


# --- Temporary Mode UI (desktop) ---
# TEMP_JS sab se pehle chalta hai: localStorage/sessionStorage ko memory
# wale nakli store se badal deta hai, taake normal Site Vault / saved data
# temp session mein parha bhi na jaye aur kuch save bhi na ho. Banner,
# PIN lock screen aur band-karke-delete button bhi yahi deta hai.
TEMP_JS = r"""<script>
window.AINVIEW_TEMPORARY=true;
(function(){
 function memStore(){var m={};return{getItem:function(k){return k in m?m[k]:null;},
  setItem:function(k,v){m[String(k)]=String(v);},removeItem:function(k){delete m[k];},
  clear:function(){m={};},key:function(i){return Object.keys(m)[i]||null;},
  get length(){return Object.keys(m).length;}};}
 ['localStorage','sessionStorage'].forEach(function(name){
  try{Object.defineProperty(window,name,{value:memStore(),configurable:true});}catch(e){}
 });
 function el(tag,css,text){var e=document.createElement(tag);if(css)e.style.cssText=css;
  if(text)e.textContent=text;return e;}
 function post(url,body){return fetch(url,{method:'POST',
  headers:{'Content-Type':'application/json'},body:JSON.stringify(body||{})})
  .then(function(r){return r.json();});}
 var overlay=null;
 function showLock(pinSet){
  if(overlay)overlay.remove();
  overlay=el('div','position:fixed;inset:0;z-index:100000;background:#06231c;'+
   'display:flex;align-items:center;justify-content:center;padding:20px');
  var box=el('div','background:#fff;border-radius:16px;padding:28px;max-width:380px;width:100%;text-align:center');
  box.appendChild(el('h2','margin:0 0 6px;color:#0b2e25','AinV Solution Temporary Mode'));
  box.appendChild(el('p','color:#475569;margin:0 0 16px',
   pinSet?'Enter the PIN. The software will not open without it.'
         :'First time: set your PIN. This PIN is only for this session and ends when you close.'));
  var pin=el('input','width:100%;box-sizing:border-box;padding:12px;font-size:20px;text-align:center;border:1px solid #bbb;border-radius:10px');
  pin.type='password';pin.inputMode='numeric';pin.placeholder='PIN';pin.autocomplete='off';
  box.appendChild(pin);
  var pin2=null;
  if(!pinSet){pin2=el('input',pin.style.cssText);pin2.type='password';
   pin2.inputMode='numeric';pin2.placeholder='Enter PIN again';pin2.autocomplete='off';
   pin2.style.marginTop='10px';box.appendChild(pin2);}
  var msg=el('p','color:#b91c1c;min-height:20px;margin:10px 0 0','');
  var btn=el('button','width:100%;padding:13px;margin-top:12px;border:0;border-radius:10px;'+
   'background:#0f7a44;color:#fff;font-size:17px;font-weight:700;cursor:pointer',
   pinSet?'Open':'Set PIN and open');
  btn.onclick=function(){
   var req=pinSet?post('/api/temp/unlock',{pin:pin.value})
                  :post('/api/temp/set-pin',{pin:pin.value,confirm:pin2.value});
   req.then(function(d){if(d.ok){overlay.remove();overlay=null;location.reload();}
    else msg.textContent=d.error||'Wrong PIN.';})
   .catch(function(){msg.textContent='No reply received, please try again.';});
  };
  pin.addEventListener('keydown',function(e){if(e.key==='Enter')btn.click();});
  box.appendChild(msg);box.appendChild(btn);
  box.appendChild(el('p','color:#64748b;font-size:13px;margin:14px 0 0',
   'Temporary Mode — all data will be deleted on close.'));
  overlay.appendChild(box);document.body.appendChild(overlay);pin.focus();
 }
 function banner(){
  var b=el('div','position:fixed;top:0;left:0;right:0;z-index:99999;background:#92400e;'+
   'color:#fff;padding:9px 14px;display:flex;gap:10px;align-items:center;flex-wrap:wrap;'+
   'font-weight:700;font-size:14px');
  b.appendChild(el('span','flex:1;min-width:220px',
   'Temporary Mode — data will be deleted on close. Nothing is saved.'));
  function mk(label,fn){var x=el('button','padding:7px 13px;border:0;border-radius:999px;'+
   'background:#fff;color:#92400e;font-weight:700;cursor:pointer',label);
   x.onclick=fn;b.appendChild(x);return x;}
  mk('Lock',function(){post('/api/temp/lock').then(function(){showLock(true);});});
  mk('Close and delete data',function(){
   if(!confirm('Close AinV Solution? All data from this session will be deleted.'))return;
   post('/api/temp/exit',{delete_file:false}).then(function(){
    document.body.innerHTML='<p style="padding:40px;font-size:18px">Closed. Data has been deleted.</p>';});});
  mk('Close and delete the file too',function(){
   if(!confirm('Close AinV Solution and delete the AinV Solution file from this laptop too?'))return;
   post('/api/temp/exit',{delete_file:true}).then(function(d){
    document.body.innerHTML='<p style="padding:40px;font-size:18px">Closed. Data has been deleted. '+
     ((d&&d.message)||'')+'</p>';});});
  document.body.appendChild(b);
  document.body.style.paddingTop='52px';
  var st=document.createElement('style');
  st.textContent='header,nav{margin-top:46px}';
  document.head.appendChild(st);
 }
 function disableRemember(){
  document.querySelectorAll('input[type=checkbox]').forEach(function(c){
   if(/remember/i.test(c.id||'')){c.checked=false;c.disabled=true;
    var lab=c.closest('label');if(lab&&!/Temporary/.test(lab.textContent))
     lab.appendChild(document.createTextNode(' (disabled in Temporary Mode)'));}});
 }
 document.addEventListener('click',function(e){
  var a=e.target.closest?e.target.closest('a[download]'):null;
  if(a&&!confirm('This file will stay in this laptop\'s Downloads folder. Download it anyway?'))
   e.preventDefault();
 },true);
 function boot(){
  banner();disableRemember();setInterval(disableRemember,1500);
  fetch('/api/temp/status').then(function(r){return r.json();}).then(function(d){
   if(!d.unlocked)showLock(!!d.pin_set);}).catch(function(){});
 }
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',boot);
 else boot();
})();
</script>"""

# Normal mode: Home/Settings card - PIN set + Temporary Mode chalane ka tareeqa.
TEMP_CARD_JS = r"""<script>
(function(){
 function boot(){
  if(window.AINVIEW_TEMPORARY||document.getElementById('tempModeCard'))return;
  var host=document.getElementById('settingsTab')||document.getElementById('home');
  if(!host)return;
  var card=document.createElement('div');card.id='tempModeCard';
  card.style.cssText='border:1px solid #d7e3ef;border-radius:14px;padding:16px;margin:14px 0;background:#fff';
  card.innerHTML='<h3 style="margin:0 0 6px">Temporary Mode</h3>'+
   '<p style="color:#475569;margin:0 0 10px">To run it on a colleague\'s laptop over AnyDesk: '+
   'Send the AinV Solution file there and run <b>AinV-Solution.exe --temporary</b>. A PIN will be required, nothing will be saved, '+
   'data will be deleted on close.</p>'+
   '<input id=tempPin1 type=password inputmode=numeric placeholder="Temporary PIN" autocomplete=off> '+
   '<input id=tempPin2 type=password inputmode=numeric placeholder="PIN again" autocomplete=off> '+
   '<button class=btn id=tempPinSave>Set PIN</button> <span id=tempPinMsg></span>';
  host.appendChild(card);
  document.getElementById('tempPinSave').onclick=function(){
   fetch('/api/temp/pin-config',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({pin:document.getElementById('tempPin1').value,
     confirm:document.getElementById('tempPin2').value})})
   .then(function(r){return r.json();}).then(function(d){
    document.getElementById('tempPinMsg').textContent=d.ok?
     'PIN set. This PIN will be used in Temporary Mode.':(d.error||'PIN could not be set.');
    document.getElementById('tempPin1').value='';document.getElementById('tempPin2').value='';});
  };
 }
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',boot);
 else boot();
})();
</script>"""


class H(BaseHTTPRequestHandler):
    def send_json(self, obj, code=200):
        b = json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(b))); self.end_headers(); self.wfile.write(b)
    def _temp_blocked(self, path):
        if not TEMPORARY or (TEMP_GATE and TEMP_GATE.unlocked):
            return False
        return path not in ("/", "/ai", "/api/version", "/api/temp/status")
    def do_GET(self):
        u = urlparse(self.path); q = parse_qs(u.query)
        if not _is_loopback(self):
            self.send_json({"ok":False,"error":"Not allowed from network."},403); return
        if u.path == "/api/temp/status":
            self.send_json(TEMP_GATE.status() if TEMP_GATE else {"temporary": False}); return
        if self._temp_blocked(u.path):
            self.send_json({"ok": False, "locked": True, "error": "Temporary Mode is locked with a PIN."}, 423); return
        if u.path == "/api/network": return self.send_json(network_info())
        if u.path == "/api/shared-prefs": self.send_json({"prefs": shared_prefs_get()}); return
        if u.path == "/api/ai/startup": self.send_json(ai_startup_status()); return
        if u.path in ("/", "/ai"):
            html = HTML.replace("/*netvora-extra-marker*/", EXTRA_JS).replace("__AINVIEW_LOGO__", LOGO_DATA_URI)
            if TEMPORARY:
                # Storage shim baaki saari script se pehle chale.
                html = html.replace("<meta charset=utf-8>", "<meta charset=utf-8>" + TEMP_JS, 1)
            else:
                html = html + TEMP_CARD_JS
            html = html + STANDALONE_JS
            if u.path == "/ai":
                html = html.replace("<title>AinV Solution</title>", "<title>AinV Ai</title>")
                html = html + AI_ONLY_JS
            b = html.encode(); self.send_response(200)
            self.send_header("Content-Type","text/html; charset=utf-8")
            self.send_header("Cache-Control","no-store")  # WebView must never serve a stale UI after update
            self.send_header("Content-Length",str(len(b))); self.end_headers(); self.wfile.write(b); return
        if u.path == "/api/version": self.send_json({"name":"AinV Solution","version":VERSION,"version_code":VERSION_CODE}); return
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
                              for t in ("sites","devices","faults")}
            data["groups"] = []
            for r in c.execute("SELECT * FROM device_groups ORDER BY id DESC"):
                g = dict(r)
                try: g["ips"] = json.loads(g.get("ips") or "[]")
                except Exception: g["ips"] = []
                data["groups"].append(g)
            c.close()
            self.send_json(data); return
        self.send_json({"error":"not found"},404)
    def do_POST(self):
        u = urlparse(self.path); n = int(self.headers.get("Content-Length",0))
        raw = self.rfile.read(n) if n else b"{}"
        try: data = json.loads(raw or b"{}")
        except Exception: data = {}
        # LAN clients may ONLY use sync pairing/exchange; everything else
        # stays loopback-only as before.
        if not _is_loopback(self) and u.path not in ("/api/sync/pair","/api/sync/exchange"):
            self.send_json({"ok":False,"error":"Not allowed from network."},403); return
        if u.path.startswith("/api/sync/"):
            if TEMPORARY:
                self.send_json({"ok":False,"error":"Sync is disabled in Temporary Mode."},400); return
            state=_sync_load()
            if u.path=="/api/sync/pair-start":
                if not _is_loopback(self):
                    self.send_json({"ok":False,"error":"Pairing code is shown on the laptop only."},403); return
                code="%06d" % _secrets.randbelow(1000000)
                state["code_hash"]=_hash(code); state["code_exp"]=_time.time()+300
                _sync_save(state)
                self.send_json({"ok":True,"code":code,"ip":_lan_ip()}); return
            if u.path=="/api/sync/pair":
                if _time.time()>float(state.get("code_exp") or 0) or _hash(data.get("code",""))!=state.get("code_hash"):
                    self.send_json({"ok":False,"error":"Pairing code is wrong or expired."},401); return
                token=_secrets.token_urlsafe(32)
                state["token_hash"]=_hash(token); state.pop("code_hash",None)
                _sync_save(state); self.send_json({"ok":True,"token":token}); return
            if u.path in ("/api/sync/push","/api/sync/pull"):
                if not _is_loopback(self):
                    self.send_json({"ok":False,"error":"Laptop only."},403); return
                if u.path=="/api/sync/push":
                    state["laptop_bundle"]=data.get("bundle"); _sync_save(state)
                    self.send_json({"ok":True}); return
                self.send_json({"ok":True,"bundle":state.get("phone_bundle")}); return
            if u.path=="/api/sync/exchange":
                if not state.get("token_hash") or _hash(data.get("token",""))!=state.get("token_hash"):
                    self.send_json({"ok":False,"error":"Not paired. Pair with the laptop first."},401); return
                if data.get("bundle") is not None:
                    state["phone_bundle"]=data.get("bundle"); _sync_save(state)
                self.send_json({"ok":True,"bundle":state.get("laptop_bundle")}); return
            self.send_json({"ok":False,"error":"not found"},404); return
        if u.path in ("/api/temp/set-pin", "/api/temp/unlock", "/api/temp/lock", "/api/temp/exit"):
            if not TEMPORARY or TEMP_GATE is None:
                self.send_json({"ok": False, "error": "Temporary Mode is not running."}, 400); return
            if u.path == "/api/temp/set-pin":
                self.send_json(TEMP_GATE.set_pin(data.get("pin"), data.get("confirm"))); return
            if u.path == "/api/temp/unlock":
                self.send_json(TEMP_GATE.unlock(data.get("pin"))); return
            if self._temp_blocked(u.path):
                self.send_json({"ok": False, "locked": True, "error": "Unlock with the PIN first."}, 423); return
            if u.path == "/api/temp/lock":
                self.send_json(TEMP_GATE.lock()); return
            msg = ""
            if data.get("delete_file"):
                exe = sys.executable if getattr(sys, "frozen", False) else ""
                msg = _temp_mode.launch_delete_helper(exe).get("message", "") if exe else \
                    "The running file cannot delete itself; close it and delete the file yourself."
            _temp_mode.wipe_temp_dir(TEMP_DIR)
            self.send_json({"ok": True, "message": msg})
            import threading as _t
            _t.Timer(0.6, lambda: os._exit(0)).start()
            return
        if u.path == "/api/temp/pin-config":
            if TEMPORARY:
                self.send_json({"ok": False, "error": "Set the PIN in normal mode."}, 400); return
            if str(data.get("pin")) != str(data.get("confirm")):
                self.send_json({"ok": False, "error": "Enter the same PIN both times."}); return
            try:
                rec = {"pin_hash": _temp_mode.hash_pin(data.get("pin"))}
            except Exception as e:
                self.send_json({"ok": False, "error": str(e)}); return
            path = os.path.join(NORMAL_DATA_DIR, "temp_pin.json")
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f: json.dump(rec, f)
            try: os.chmod(tmp, 0o600)
            except Exception: pass
            os.replace(tmp, path)
            self.send_json({"ok": True}); return
        if self._temp_blocked(u.path):
            self.send_json({"ok": False, "locked": True, "error": "Temporary Mode is locked with a PIN."}, 423); return
        if TEMPORARY and u.path in ("/api/update/download", "/api/update/apply", "/api/ai/startup"):
            self.send_json({"ok": False, "error": "Update/startup is disabled in Temporary Mode."}, 400); return
        if TEMPORARY and u.path == "/api/shared-prefs":
            self.send_json({"ok": True, "prefs": {}}); return
        try:
            if u.path == "/api/scan":
                if data.get("start") and data.get("end"): self.send_json(scan_range(data["start"], data["end"]))
                else: self.send_json(scan(data.get("cidr","192.168.1.0/24")))
                return
            if u.path == "/api/nvr/collect":
                # Password goes only to the NVR; never logged or echoed back.
                self.send_json(collect_nvr(data.get('brand'),data.get('ip'),data.get('port'),data.get('user') or data.get('username'),data.get('password'),site=data.get('site',''),label=data.get('label',''))); return
            if u.path in ("/api/nvr/cameras","/api/nvr/test","/api/update/apply"): self.send_json(nvr_cameras(data.get('brand'),data.get('ip'),data.get('port'),data.get('username'),data.get('password')) if u.path=="/api/nvr/cameras" else test_camera_login(data.get('brand'),data.get('ip'),data.get('port'),data.get('username'),data.get('password')) if u.path=="/api/nvr/test" else apply_update()); return
            if u.path == "/api/bitrate":
                self.send_json(measured_bitrate(data.get("ip"), data.get("brand"),
                    data.get("username",""), data.get("password",""), onvif_call)); return
            if u.path == "/api/switch/snmp":
                self.send_json(snmp_uplink(data.get("ip"), data.get("community",""))); return
            if u.path == "/api/switch/mac-table":
                self.send_json(snmp_mac_table(data.get("ip"), data.get("community",""))); return
            if u.path == "/api/switch/specs":
                self.send_json(online_switch_specs(data.get("model"), data.get("confirm") is True)); return
            if u.path == "/api/open-device":
                ip = str(data.get("ip","")).strip()
                try: ipaddress.IPv4Address(ip)
                except Exception: self.send_json({"error":"not a valid IP"},400); return
                import webbrowser; webbrowser.open("http://" + ip)
                self.send_json({"ok":True,"url":"http://" + ip}); return
            if u.path == "/api/download/save":
                # Desktop window (pywebview/WebView2) silently drops blob
                # a[download] clicks, so reports said "Download started"
                # but no file existed (MQB 4, 2026-12-21). Save server-side
                # into the real Downloads folder and verify size.
                import base64 as _b64, re as _re
                name = _re.sub(r"[^A-Za-z0-9._-]", "_",
                               os.path.basename(str(data.get("filename") or "ainview-report.xlsx")))
                if not name or name in (".", ".."): name = "ainview-report.xlsx"
                try:
                    raw = _b64.b64decode(str(data.get("base64") or ""), validate=True)
                except Exception:
                    self.send_json({"ok":False,"error":"File data was not readable."},400); return
                if not raw:
                    self.send_json({"ok":False,"error":"File was empty, nothing saved."},400); return
                if len(raw) > 64*1024*1024:
                    self.send_json({"ok":False,"error":"File too large to save."},400); return
                dest_dir = os.environ.get("AINV_DOWNLOADS_DIR") or os.path.join(os.path.expanduser("~"), "Downloads")
                os.makedirs(dest_dir, exist_ok=True)
                stem, ext = os.path.splitext(name); dest = os.path.join(dest_dir, name); n = 1
                while os.path.exists(dest):
                    dest = os.path.join(dest_dir, "%s (%d)%s" % (stem, n, ext)); n += 1
                with open(dest + ".part", "wb") as f: f.write(raw)
                if os.path.getsize(dest + ".part") != len(raw):
                    os.remove(dest + ".part")
                    self.send_json({"ok":False,"error":"Save could not be verified."},500); return
                os.replace(dest + ".part", dest)
                self.send_json({"ok":True,"verified":True,"name":os.path.basename(dest),
                                "path":dest,"bytes":os.path.getsize(dest)}); return
            if u.path == "/api/download/open-folder":
                dest_dir = os.environ.get("AINV_DOWNLOADS_DIR") or os.path.join(os.path.expanduser("~"), "Downloads")
                os.makedirs(dest_dir, exist_ok=True)
                try:
                    if platform.system() == "Windows": os.startfile(dest_dir)
                    elif platform.system() == "Darwin": subprocess.Popen(["open", dest_dir])
                    else: subprocess.Popen(["xdg-open", dest_dir])
                    self.send_json({"ok":True,"path":dest_dir})
                except Exception as e:
                    self.send_json({"ok":False,"error":str(e)},500)
                return
            if u.path == "/api/update/download":
                info = check_update(); url = str(data.get("url") or info.get("exe_url") or "")
                if not url.startswith("https://github.com/mussawarhussainhydari/netvora/releases/download/"):
                    self.send_json({"error":"The update link did not look safe, so it was blocked."},400); return
                dest_dir = os.path.join(os.path.expanduser("~"), "Downloads")
                os.makedirs(dest_dir, exist_ok=True)
                is_setup = url.endswith("AinV-Solution-Setup.exe") or url.endswith("AinView-Setup.exe")
                dest = os.path.join(dest_dir, "AinV-Solution-Setup-v%s.exe" % (info.get("latest") or "update") if is_setup else "AinV-Solution-v%s.exe" % (info.get("latest") or "update"))
                total = 0
                with urllib.request.urlopen(url, timeout=60) as r, open(dest + ".part","wb") as f:
                    while True:
                        chunk = r.read(65536)
                        if not chunk: break
                        f.write(chunk); total += len(chunk)
                os.replace(dest + ".part", dest)
                if is_setup and platform.system() == "Windows":
                    # Launch installer silently; it replaces the installed
                    # app, keeps %APPDATA%\AinView data, and relaunches.
                    subprocess.Popen([dest, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"],
                                     creationflags=NO_WINDOW)
                    self.send_json({"ok":True,"path":dest,"bytes":total,"installing":True})
                    import threading as _t
                    _t.Timer(2.0, lambda: os._exit(0)).start()
                    return
                self.send_json({"ok":True,"path":dest,"bytes":total}); return
            if u.path.startswith("/api/laptop/"):
                if laptop_tools is None:
                    self.send_json({"ok":False,"message":"Laptop control is not available in this install; download the latest AinV-Solution.exe."}); return
                if u.path == "/api/laptop/diagnose": self.send_json(laptop_tools.diagnose()); return
                if u.path == "/api/laptop/app-check": self.send_json(laptop_tools.app_check(data.get("name",""))); return
                if u.path == "/api/laptop/network": self.send_json(laptop_tools.network_check()); return
                if u.path == "/api/laptop/action":
                    self.send_json(laptop_tools.do_action(data.get("action",""), data.get("target",""), data.get("confirm") is True, data.get("content",""))); return
                if u.path.startswith("/api/laptop/fc/"):
                    if full_control is None:
                        self.send_json({"ok":False,"message":"Full Control is not available in this install; download the latest AinV-Solution.exe."}); return
                    if u.path == "/api/laptop/fc/start": self.send_json(full_control.start(data.get("task",""))); return
                    if u.path == "/api/laptop/fc/stop": self.send_json(full_control.stop(data.get("reason","user"))); return
                    if u.path == "/api/laptop/fc/status": self.send_json(full_control.status()); return
                    if u.path == "/api/laptop/fc/screenshot": self.send_json(full_control.capture_screenshot()); return
                    if u.path == "/api/laptop/fc/action":
                        self.send_json(full_control.execute(data.get("action") or {}, data.get("confirm") is True)); return
                self.send_json({"error":"not found"},404); return
            if u.path == "/api/groups":
                # Save Selected: named group/site list of devices, persisted.
                # Devices are upserted into Saved Devices too (scan selection
                # becomes saved), already-saved devices can still be grouped.
                name = str(data.get("name") or "").strip()[:80] or "Saved Group"
                rows = [d for d in (data.get("devices") or []) if isinstance(d, dict) and d.get("ip")]
                if not rows:
                    self.send_json({"ok":False,"error":"first select a device"},400); return
                c = db()
                try:
                    ips = []
                    for d in rows:
                        ip = str(d["ip"]).strip()
                        if ip.lower() not in [x.lower() for x in ips]: ips.append(ip)
                        ex = c.execute("SELECT id FROM devices WHERE lower(ip)=lower(?)", (ip,)).fetchone()
                        if ex:
                            c.execute("UPDATE devices SET name=COALESCE(NULLIF(?,''),name),type=COALESCE(NULLIF(?,''),type),brand=CASE WHEN ? NOT IN ('','Other') THEN ? ELSE brand END,model=CASE WHEN length(COALESCE(?,''))>length(COALESCE(model,'')) THEN ? ELSE model END,mac=COALESCE(NULLIF(?,''),mac),status=COALESCE(NULLIF(?,''),status) WHERE id=?",
                                (d.get("name"),d.get("type"),d.get("brand") or "",d.get("brand"),d.get("model"),d.get("model"),d.get("mac"),d.get("status"),ex[0]))
                        else:
                            c.execute("INSERT INTO devices(site_id,name,type,brand,model,ip,mac,location,status,notes) VALUES(?,?,?,?,?,?,?,?,?,?)",
                                (d.get("site_id"),d.get("name") or d.get("hostname"),d.get("type"),d.get("brand"),d.get("model"),ip,d.get("mac"),d.get("location"),d.get("status") or "Saved",d.get("notes")))
                    g = c.execute("SELECT id FROM device_groups WHERE lower(name)=lower(?)", (name,)).fetchone()
                    if g:
                        c.execute("UPDATE device_groups SET ips=?,updated=CURRENT_TIMESTAMP WHERE id=?", (json.dumps(ips), g[0])); gid = g[0]
                    else:
                        gid = c.execute("INSERT INTO device_groups(name,ips) VALUES(?,?)", (name, json.dumps(ips))).lastrowid
                    c.commit()
                finally: c.close()
                self.send_json({"ok":True,"id":gid,"name":name,"count":len(ips),"ips":ips}); return
            if u.path == "/api/devices/delete":
                # Multi-select delete: only with explicit confirm from UI.
                if data.get("confirm") is not True:
                    self.send_json({"ok":False,"error":"confirmation required"},400); return
                ips = [str(x).strip() for x in (data.get("ips") or []) if str(x).strip()]
                c = db(); deleted = 0
                try:
                    for ip in ips:
                        cur = c.execute("DELETE FROM devices WHERE lower(ip)=lower(?)", (ip,))
                        deleted += cur.rowcount or 0
                    low = [x.lower() for x in ips]
                    for gr in c.execute("SELECT id,ips FROM device_groups").fetchall():
                        try: gips = json.loads(gr[1] or "[]")
                        except Exception: gips = []
                        kept = [x for x in gips if str(x).lower() not in low]
                        if len(kept) != len(gips):
                            c.execute("UPDATE device_groups SET ips=? WHERE id=?", (json.dumps(kept), gr[0]))
                    c.commit()
                finally: c.close()
                self.send_json({"ok":True,"deleted":deleted}); return
            if u.path == "/api/shared-prefs":
                self.send_json({"ok": True, "prefs": shared_prefs_set(data.get("prefs") or {})}); return
            if u.path == "/api/ai/startup":
                self.send_json(ai_startup_set(data.get("enabled") is True)); return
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
    """True if we are the first AinV Solution; else focus the open window."""
    global _instance_lock
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", 47825 if TEMPORARY else 47821)); s.listen(1)
    except OSError:
        s.close()
        if platform.system() == "Windows":
            try:
                import ctypes
                hwnd = ctypes.windll.user32.FindWindowW(None, "AinV Solution")
                if hwnd:
                    ctypes.windll.user32.ShowWindow(hwnd, 9)  # SW_RESTORE
                    ctypes.windll.user32.SetForegroundWindow(hwnd)
            except Exception:
                pass
        return False
    _instance_lock = s
    return True

def load_window_state(name, width, height):
    """Saved window size/position (per window name), else the default.
    Compact popup-like defaults; the user can resize/maximize freely."""
    state = {"width": width, "height": height}
    try:
        import json
        with open(os.path.join(DATA_DIR, "window-state.json")) as f:
            saved = (json.load(f) or {}).get(name) or {}
        for k in ("width", "height", "x", "y"):
            if isinstance(saved.get(k), int) and saved[k] > 0:
                state[k] = saved[k]
    except Exception:
        pass
    return state

def save_window_state(name, window):
    try:
        import json
        path = os.path.join(DATA_DIR, "window-state.json")
        data = {}
        try:
            with open(path) as f: data = json.load(f) or {}
        except Exception:
            pass
        data[name] = {"width": int(window.width), "height": int(window.height),
                      "x": int(window.x), "y": int(window.y)}
        with open(path, "w") as f: json.dump(data, f)
    except Exception:
        pass

def watch_window_state(name, window):
    def _save(*_args): save_window_state(name, window)
    try:
        window.events.resized += _save
        window.events.moved += _save
    except Exception:
        pass

def run_desktop():
    """Proper desktop app: own window, own taskbar icon, no browser."""
    import threading
    if not _single_instance():
        return
    db().close()
    # Fixed port: localStorage (scan results, collected sites, vault) is
    # per-origin, so a random port every launch lost everything on reopen
    # (2026-12-21). Fall back to a free port only if 8765 is busy.
    try:
        server = ThreadingHTTPServer(("0.0.0.0", 8765), H)
    except OSError:
        server = ThreadingHTTPServer(("127.0.0.1", 0), H)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        import webview
    except Exception:
        # WebView2/pywebview unavailable: tell the user plainly instead of
        # silently opening a browser.
        msg = ("The AinV Solution desktop window could not open. Microsoft Edge "
               "WebView2 Runtime is needed - install it and run AinV Solution again: "
               "https://developer.microsoft.com/microsoft-edge/webview2/")
        if platform.system() == "Windows":
            try:
                import ctypes
                ctypes.windll.user32.MessageBoxW(0, msg, "AinV Solution", 0x10)
            except Exception:
                print(msg)
        else:
            print(msg)
        server.shutdown()
        return
    _ws = load_window_state("ainview", 1100, 760)
    _win = webview.create_window(
        "AinV Solution", "http://127.0.0.1:%d/" % port,
        width=_ws["width"], height=_ws["height"],
        x=_ws.get("x"), y=_ws.get("y"), min_size=(800, 540))
    watch_window_state("ainview", _win)
    try: webview.settings["ALLOW_DOWNLOADS"] = True
    except Exception: pass
    try:
        webview.start(private_mode=TEMPORARY,
                      storage_path=os.path.join(DATA_DIR, "webview"))
    finally:
        server.shutdown()  # clean shutdown kills the hidden backend
        if TEMPORARY:
            _temp_mode.wipe_temp_dir(TEMP_DIR)

if __name__ == "__main__":
    _exe_name = os.path.basename(sys.argv[0]).lower() if sys.argv else ""
    if "--ai" in sys.argv or "ainv-ai" in _exe_name or "ainv_ai" in _exe_name:
        import ainv_ai; ainv_ai.run()
    elif "--browser" in sys.argv:
        db().close()
        print("AinV Solution v%s (dev browser mode)" % VERSION)
        print("On the laptop:  http://127.0.0.1:8765")
        try:
            ThreadingHTTPServer(("0.0.0.0", 8765), H).serve_forever()
        finally:
            if TEMPORARY:
                _temp_mode.wipe_temp_dir(TEMP_DIR)
    else:
        run_desktop()
