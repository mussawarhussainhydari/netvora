#!/usr/bin/env python3
"""Site AI Assistant MVP: site/device/fault memory + LAN scan.
Run: python app.py  then open http://127.0.0.1:8765
No external packages required. Data stays in site_ai.db next to this file.
"""
import ipaddress, json, os, platform, socket, sqlite3, subprocess, threading
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

BASE = os.path.dirname(os.path.abspath(__file__))
VERSION = "1.3.0"
DB = os.path.join(BASE, "site_ai.db")

def db():
    c = sqlite3.connect(DB); c.row_factory = sqlite3.Row
    c.executescript("""
    CREATE TABLE IF NOT EXISTS sites(id INTEGER PRIMARY KEY, name TEXT, location TEXT, notes TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS devices(id INTEGER PRIMARY KEY, site_id INTEGER, name TEXT, type TEXT, brand TEXT, model TEXT, ip TEXT, mac TEXT, location TEXT, status TEXT, notes TEXT, updated TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS faults(id INTEGER PRIMARY KEY, site_id INTEGER, device_id INTEGER, title TEXT, detail TEXT, solution TEXT, status TEXT DEFAULT 'open', created TEXT DEFAULT CURRENT_TIMESTAMP, closed TEXT);
    """)
    return c

def ping(ip):
    cmd = ["ping", "-n", "1", "-w", "500", str(ip)] if platform.system()=="Windows" else ["ping", "-c", "1", "-W", "1", str(ip)]
    try:
        return subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3).returncode == 0
    except Exception:
        return False

def port_open(ip, port):
    try:
        with socket.create_connection((str(ip), port), timeout=0.6):
            return True
    except Exception:
        return False

def guess_type(open_ports):
    if 4370 in open_ports: return "ZK attendance/access (possible)"
    if 554 in open_ports or 8000 in open_ports or 37777 in open_ports: return "Camera/NVR (possible)"
    if 161 in open_ports: return "Switch/network device (possible)"
    return "Unknown device"

def scan(cidr):
    net = ipaddress.ip_network(cidr, strict=False)
    if net.num_addresses > 1024:
        raise ValueError("Scan range too large. Use /24 or smaller for safety.")
    hosts = list(net.hosts())
    def check(ip):
        if not ping(ip): return None
        ports = [p for p in (80,443,554,8000,37777,4370,161,22,23) if port_open(ip,p)]
        try: host = socket.gethostbyaddr(str(ip))[0]
        except Exception: host = ""
        return {"ip": str(ip), "hostname": host, "open_ports": ports, "type": guess_type(ports), "status": "online"}
    with ThreadPoolExecutor(max_workers=64) as ex:
        return [r for r in ex.map(check, hosts) if r]

HTML = """<!doctype html><meta charset=utf-8><title>Site AI Assistant</title>
<style>body{font-family:Arial;margin:20px;background:#eef2f7;color:#17202a}header{background:#123c69;color:white;padding:20px;border-radius:14px}section{background:white;padding:18px;margin:14px 0;border-radius:14px;box-shadow:0 2px 8px #0001}input,select,textarea{padding:10px;margin:4px;border:1px solid #bbb;border-radius:8px}button{padding:10px 16px;border:0;border-radius:8px;background:#1677ff;color:white;cursor:pointer}table{width:100%;border-collapse:collapse}th,td{padding:9px;border-bottom:1px solid #ddd;text-align:left}.ok{color:green;font-weight:bold}.msg{font-weight:bold}</style>
<header><h1>Site AI Assistant</h1><p>CCTV • Network • ZK Attendance / Access Control • Version 1.3.0</p><button onclick=checkUpdate()>Check Update</button> <span id=updmsg></span></header>
<nav style='margin:14px 0'><button onclick=showTab('sitesTab')>Sites</button> <button onclick=showTab('scanTab')>Network Scan</button> <button onclick=showTab('calcTab')>Calculator</button> <button onclick=showTab('savedTab')>Devices & Faults</button></nav><section id=sitesTab class=tab><h2>1. Add Site</h2><input id=sname placeholder='Site name'><input id=sloc placeholder='Location'><button onclick=addSite()>Save Site</button> <span class=msg id=smsg></span></section>
<section id=scanTab class=tab style='display:none'><h2>2. Network Scan</h2><input id=cidr value='192.168.1.0/24'><button onclick=scan()>Scan Network</button> <span class=msg id=scanmsg>Ready</span><div id=scanout></div></section>
<section id=calcTab class=tab style='display:none'><h2>3. Bandwidth & Storage Calculator</h2><input id=cams type=number value=8 placeholder='Cameras'><input id=mbps type=number value=4 placeholder='Mbps each'><input id=days type=number value=30 placeholder='Days'><button onclick=calc()>Calculate</button><p id=calcout></p></section>
<section id=savedTab class=tab style='display:none'><h2>4. Saved Sites, Devices & Faults</h2><button onclick=loadAll()>Refresh</button><div id=all></div></section>
<script>
async function checkUpdate(){let d=await j('/api/version');updmsg.textContent='Current version: '+d.version+'. Update system ready.'}
function showTab(id){document.querySelectorAll('.tab').forEach(x=>x.style.display='none');document.getElementById(id).style.display='block';if(id=='savedTab')loadAll()}
async function j(u,o){let r=await fetch(u,o);return r.json()}
function esc(x){return String(x??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]))}
async function addSite(){let d=await j('/api/sites',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:sname.value,location:sloc.value})});smsg.textContent=d.ok?'Site saved ✓':'Error';loadAll()}
async function scan(){scanmsg.textContent='Scanning, please wait...';scanout.innerHTML='';let d=await j('/api/scan?cidr='+encodeURIComponent(cidr.value));if(d.error){scanmsg.textContent=d.error;return}scanmsg.textContent=d.devices.length+' devices found';let h='<table><tr><th>IP Address</th><th>Device Name</th><th>Possible Type</th><th>Open Ports</th><th>Status</th></tr>';for(let x of d.devices)h+=`<tr><td>${esc(x.ip)}</td><td>${esc(x.hostname||'-')}</td><td>${esc(x.type)}</td><td>${esc(x.open_ports.join(', ')||'-')}</td><td class=ok>Online</td></tr>`;scanout.innerHTML=h+'</table>'}
function calc(){let c=+cams.value,m=+mbps.value,d=+days.value,b=c*m,spare=b*1.2,gb=m*10.8*c*d;calcout.innerHTML=`Total bandwidth: <b>${b.toFixed(1)} Mbps</b> &nbsp; With 20% spare: <b>${spare.toFixed(1)} Mbps</b><br>Storage needed: <b>${gb.toFixed(0)} GB (${(gb/1000).toFixed(2)} TB)</b>`}
async function loadAll(){let d=await j('/api/all');let h='<h3>Sites</h3>';h+=d.sites.length?'<table><tr><th>ID</th><th>Site</th><th>Location</th></tr>'+d.sites.map(x=>`<tr><td>${x.id}</td><td>${esc(x.name)}</td><td>${esc(x.location)}</td></tr>`).join('')+'</table>':'<p>No sites saved yet.</p>';h+='<h3>Devices</h3>'+(d.devices.length?'<table><tr><th>Name</th><th>Type</th><th>IP</th><th>Status</th></tr>'+d.devices.map(x=>`<tr><td>${esc(x.name)}</td><td>${esc(x.type)}</td><td>${esc(x.ip)}</td><td>${esc(x.status)}</td></tr>`).join('')+'</table>':'<p>No devices saved yet.</p>');h+='<h3>Fault History</h3>'+(d.faults.length?'<table><tr><th>Fault</th><th>Detail</th><th>Solution</th><th>Status</th></tr>'+d.faults.map(x=>`<tr><td>${esc(x.title)}</td><td>${esc(x.detail)}</td><td>${esc(x.solution)}</td><td>${esc(x.status)}</td></tr>`).join('')+'</table>':'<p>No faults saved yet.</p>');all.innerHTML=h}
loadAll();
</script>"""

class H(BaseHTTPRequestHandler):
    def send_json(self, obj, code=200):
        b=json.dumps(obj,ensure_ascii=False).encode(); self.send_response(code)
        self.send_header("Content-Type","application/json"); self.send_header("Content-Length",str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        u=urlparse(self.path); q=parse_qs(u.query)
        if u.path=="/":
            b=HTML.encode(); self.send_response(200); self.send_header("Content-Type","text/html; charset=utf-8"); self.send_header("Content-Length",str(len(b))); self.end_headers(); self.wfile.write(b); return
        if u.path=="/api/version":
            self.send_json({"name":"Site AI Assistant","version":VERSION}); return
        if u.path=="/api/scan":
            try: self.send_json({"devices":scan(q.get("cidr",["192.168.1.0/24"])[0])})
            except Exception as e: self.send_json({"error":str(e)},400)
            return
        if u.path=="/api/all":
            c=db(); data={t:[dict(r) for r in c.execute(f"SELECT * FROM {t} ORDER BY id DESC")] for t in ("sites","devices","faults")}; c.close(); self.send_json(data); return
        self.send_json({"error":"not found"},404)
    def do_POST(self):
        u=urlparse(self.path); n=int(self.headers.get("Content-Length",0)); data=json.loads(self.rfile.read(n) or b"{}")
        c=db()
        try:
            if u.path=="/api/sites":
                cur=c.execute("INSERT INTO sites(name,location,notes) VALUES(?,?,?)",(data.get("name"),data.get("location"),data.get("notes")))
            elif u.path=="/api/devices":
                cur=c.execute("INSERT INTO devices(site_id,name,type,brand,model,ip,mac,location,status,notes) VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (data.get("site_id"),data.get("name"),data.get("type"),data.get("brand"),data.get("model"),data.get("ip"),data.get("mac"),data.get("location"),data.get("status"),data.get("notes")))
            elif u.path=="/api/faults":
                cur=c.execute("INSERT INTO faults(site_id,device_id,title,detail,solution,status) VALUES(?,?,?,?,?,?)",
                    (data.get("site_id"),data.get("device_id"),data.get("title"),data.get("detail"),data.get("solution"),data.get("status","open")))
            else:
                self.send_json({"error":"not found"},404); return
            c.commit(); self.send_json({"ok":True,"id":cur.lastrowid})
        finally: c.close()
    def log_message(self,*a): pass

if __name__=="__main__":
    db().close(); print("Site AI Assistant: http://127.0.0.1:8765"); ThreadingHTTPServer(("127.0.0.1",8765),H).serve_forever()
