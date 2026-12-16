import json, os, re, subprocess, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def read(p):
    with open(os.path.join(ROOT, p), encoding='utf-8') as f: return f.read()
def write(p, s):
    with open(os.path.join(ROOT, p), 'w', encoding='utf-8', newline='\n') as f: f.write(s)
def rep(p, old, new, required=True, count=0):
    s = read(p); n = s.count(old)
    if n == 0:
        print(('MISSING ' if required else 'skip ') + p + ': ' + old[:90])
        if required: raise SystemExit('Required anchor missing in ' + p + ': ' + old[:120])
        return 0
    s = s.replace(old, new, count) if count else s.replace(old, new)
    write(p, s); print('patched', p, n, old[:60]); return n
def rep1(p, old, new, required=True): return rep(p, old, new, required, 1)
def rep_any(p, pairs, required=True):
    for old, new in pairs:
        if old in read(p): return rep(p, old, new, required)
    print('MISSING any', p, [o[:60] for o, n in pairs])
    if required: raise SystemExit('Required anchor missing in ' + p)
    return 0

WISE_JS = "if(mac.indexOf('00:0e:8f')===0||mac.indexOf('00:16:6c')===0||/wisenet|hanwha|samsung techwin|(^|[^a-z0-9])(snp|snd|snv|qnd|qnv|xnd|xnv|pnd|pnv|tnd|tnv|lnd|lnv|hrx|xrn|qrn|prn|wrn|spc|srd|shr|sdn|scd|scb|sco|scv|snb|snz|xnb|xnz|qnb|pnb|tnb)-?[a-z0-9]/.test(t)||(/samsung/.test(t)&&!/galaxy|phone|android|tablet/.test(t)))return 'Wisenet / Hanwha';"
CP_JS = "if(['28:18:fd','5c:35:48','f0:f9:5d','f8:20:97'].some(function(p){return mac.indexOf(p)===0;})||/cp[ -]?plus|cpplus|aditya infotech|(^|[^a-z0-9])cp-[a-z][a-z0-9-]*/.test(t))return 'CP Plus';"
SCANNER_FILES = ['scanner_table.js', 'net_tools.py', 'android/app/src/main/java/com/netvora/app/ExtraFeatures.java']
for p in SCANNER_FILES:
    rep(p, "'ZK','Other']", "'ZK','Wisenet / Hanwha','CP Plus','Other']")
    rep_any(p, [("zk:['00:17:61']}", "zk:['00:17:61'],'Wisenet / Hanwha':['00:0e:8f','00:16:6c'],'CP Plus':['28:18:fd','5c:35:48','f0:f9:5d','f8:20:97']}"), ("zk:['00:17:61','00:1b:10']}", "zk:['00:17:61','00:1b:10'],'Wisenet / Hanwha':['00:0e:8f','00:16:6c'],'CP Plus':['28:18:fd','5c:35:48','f0:f9:5d','f8:20:97']}")])
    rep1(p, 's(d.type)).toLowerCase()', "s(d.type)+' '+s(d.manufacturer)+' '+s(d.title)+' '+s(d.httpTitle)+' '+s(d.banner)+' '+s(d.scopes)+' '+s(d.onvif)).toLowerCase()")
    rep_any(p, [('brand:s(d.brand||d.vendor)}', 'brand:s(d.brand||d.vendor||d.manufacturer),manufacturer:s(d.manufacturer),title:s(d.title||d.httpTitle),banner:s(d.banner),scopes:s(d.scopes),onvif:s(d.onvif)}'), ('brand:s(d.brand)||s(d.vendor)}', 'brand:s(d.brand)||s(d.vendor)||s(d.manufacturer),manufacturer:s(d.manufacturer),title:s(d.title)||s(d.httpTitle),banner:s(d.banner),scopes:s(d.scopes),onvif:s(d.onvif)}')], required=False)
    rep1(p, 'if(/hikvision', WISE_JS + CP_JS + 'if(/hikvision')
    rep(p, 'b.charAt(0).toUpperCase()+b.slice(1)', "(b.indexOf(' ')>=0?b:b.charAt(0).toUpperCase()+b.slice(1))", required=False)
    rep(p, "'000E8F':'Hanwha'", "'000E8F':'Wisenet / Hanwha','00166C':'Wisenet / Hanwha','2818FD':'CP Plus','5C3548':'CP Plus','F0F95D':'CP Plus','F82097':'CP Plus'", required=False)
    rep(p, ",'00166C':'Samsung'", '', required=False)
    rep1(p, "if(h.indexOf('hik')>=0", "if(/wisenet|hanwha|samsung techwin|qnd-|xnd-|snp-|qnv-|xnv-|hrx-|xrn-/.test(h))return 'Wisenet / Hanwha';if(/cp[ -]?plus|cpplus|aditya|(^|[^a-z0-9])cp-/.test(h))return 'CP Plus';if(h.indexOf('hik')>=0", required=False)
    rep(p, "vendor==='Hanwha'", "(vendor==='Hanwha'||vendor==='Wisenet / Hanwha'||vendor==='CP Plus')", required=False)

rep('net_tools.py', '"000E8F":"Hanwha Techwin",', '"000E8F":"Hanwha Techwin","00166C":"Hanwha Techwin","2818FD":"CP Plus (Aditya Infotech)","5C3548":"CP Plus (Aditya Infotech)","F0F95D":"CP Plus (Aditya Infotech)","F82097":"CP Plus (Aditya Infotech)",', required=False)

MAIN = 'android/app/src/main/java/com/netvora/app/MainActivity.java'
rep(MAIN, "'CC:07:AB':'Samsung'", "'00:0E:8F':'Wisenet / Hanwha','00:16:6C':'Wisenet / Hanwha','28:18:FD':'CP Plus','5C:35:48':'CP Plus','F0:F9:5D':'CP Plus','F8:20:97':'CP Plus','CC:07:AB':'Samsung'", required=False)
rep(MAIN, "['samsung','Samsung']", "['wisenet','Wisenet / Hanwha'],['hanwha','Wisenet / Hanwha'],['samsung techwin','Wisenet / Hanwha'],['cp plus','CP Plus'],['cpplus','CP Plus'],['cp-','CP Plus'],['qnd-','Wisenet / Hanwha'],['xnd-','Wisenet / Hanwha'],['snp-','Wisenet / Hanwha'],['qnv-','Wisenet / Hanwha'],['xnv-','Wisenet / Hanwha'],['samsung','Samsung']", required=False)
rep(MAIN, "'hikvision','dahua','uniview'", "'hikvision','dahua','uniview','wisenet','hanwha','cp plus','cpplus','cp-'", required=False)
rep(MAIN, "vendor==='Hanwha'", "(vendor==='Hanwha'||vendor==='Wisenet / Hanwha'||vendor==='CP Plus')", required=False)
rep(MAIN, 'brand.equals("Dahua")', '(brand.equals("Dahua")||brand.equals("CP Plus"))', required=False)

GUIDE = ("<p class='muted'><b>Wisenet / Hanwha:</b> Wisenet is the Hanwha Vision brand (formerly Samsung Techwin). "
 "1) Confirm model, serial and IP in Wisenet Device Manager, SSM or Wisenet Viewer on the same network. "
 "2) If the admin password is lost, follow the model manual for the physical reset button (often inside the dome or on the rear panel): with power on, hold reset until the device restarts (many models about 5 seconds; some require holding reset while reconnecting power), then activate again and set a new admin password. Exact timing and button location vary by model. "
 "3) If there is no accessible reset button or reset fails, send the reset summary to Hanwha Vision support or the supplier with proof of ownership. Do not use unofficial reset tools.</p>"
 "<p class='muted'><b>CP Plus:</b> 1) Confirm model and serial, and try the official CP Plus app or tools (for example gCMOB) on the same network. "
 "2) Many CP Plus cameras and recorders support the on-screen Forgot Password flow (QR code, security question or email) when shown, or a physical reset button held for about 10 seconds with power on; always check the model manual first. "
 "3) If the device stays locked, send the reset summary to CP Plus support or the Aditya Infotech supplier with proof of purchase for the official unlock process. After reset, activate again, set a strong password and re-add the camera to the recorder.</p>")
for p in ['app.py', MAIN]:
    rep(p, '<option>UNV</option><option>Other</option>', '<option>UNV</option><option>Wisenet / Hanwha</option><option>CP Plus</option><option>Other</option>')
    rep1(p, "function inferResetBrand(text){let t=String(text||'').toLowerCase();", "function inferResetBrand(text){let t=String(text||'').toLowerCase();if(/wisenet|hanwha|samsung techwin|(^|[^a-z0-9])(qnd|qnv|xnd|xnv|snp|snd|snv|pnd|pnv|tnd|tnv|lnd|lnv|hrx|xrn|qrn|prn|wrn)-/.test(t))return 'Wisenet / Hanwha';if(/cp[ -]?plus|cpplus|aditya infotech|(^|[^a-z0-9])cp-[a-z]/.test(t))return 'CP Plus';", required=False); rep1(p, "function inferResetBrand(text){var t=String(text||'').toLowerCase();", "function inferResetBrand(text){var t=String(text||'').toLowerCase();if(/wisenet|hanwha|samsung techwin|(^|[^a-z0-9])(qnd|qnv|xnd|xnv|snp|snd|snv|pnd|pnv|tnd|tnv|lnd|lnv|hrx|xrn|qrn|prn|wrn)-/.test(t))return 'Wisenet / Hanwha';if(/cp[ -]?plus|cpplus|aditya infotech|(^|[^a-z0-9])cp-[a-z]/.test(t))return 'CP Plus';", required=False)
    rep_any(p, [("<p>Other:", GUIDE + "<p>Other:"), ("<p class='muted'><b>Other:</b>", GUIDE + "<p class='muted'><b>Other:</b>")])
    rep_any(p, [('Dahua/UNV: Password not exposed', 'Dahua/UNV/Wisenet/Hanwha/CP Plus: Password not exposed'), ('Dahua and UNV usually encrypt', 'Dahua, UNV, Wisenet / Hanwha and CP Plus usually encrypt')], required=False)

rep('nvr_tools.py', """            model = ''
            for sc in _tag(body, 'Scopes').split():
                if '/hardware/' in sc or '/name/' in sc and not model:
                    model = sc.rsplit('/', 1)[-1].replace('%20', ' ')
            d = {'source': source, 'ip': ip, 'model': model, 'serial': '', 'mac': '', 'firmware': '', 'activation': ''}""",
"""            model = ''
            manufacturer = ''
            dev_name = ''
            scopes = _tag(body, 'Scopes')
            for sc in scopes.split():
                if '/hardware/' in sc and not model:
                    model = sc.rsplit('/', 1)[-1].replace('%20', ' ').replace('_', ' ')
                elif '/manufacturer/' in sc and not manufacturer:
                    manufacturer = sc.rsplit('/', 1)[-1].replace('%20', ' ').replace('_', ' ')
                elif '/name/' in sc and not dev_name:
                    dev_name = sc.rsplit('/', 1)[-1].replace('%20', ' ').replace('_', ' ')
            d = {'source': source, 'ip': ip, 'model': model, 'serial': '', 'mac': '', 'firmware': '', 'activation': '', 'manufacturer': manufacturer, 'brand': manufacturer, 'vendor': manufacturer, 'hostname': dev_name, 'scopes': scopes}""", required=False)
rep('nvr_tools.py', "elif brand == 'Dahua':", "elif brand in ('Dahua', 'CP Plus'):", required=False)
rep('nvr_tools.py', "msg = ('Cameras listed from Dahua config.", "msg = (f'Cameras listed from {brand} config.", required=False)
rep('nvr_tools.py', "msg = f'Dahua API request failed", "msg = f'{brand} API request failed", required=False)
rep('nvr_tools.py', "msg = ('Other brand: no official API implemented for this brand. Use the vendor tool/export. Password not exposed by this NVR.')", "msg = (f'{brand}: no official camera-password API is implemented in this build. Use the manufacturer tool or export (Wisenet Device Manager or SSM for Wisenet / Hanwha; CP Plus official tools for CP Plus). Password not exposed by this NVR.')", required=False)

vj = json.loads(read('version.json'))
vj.update({'version': '1.5.12.10', 'versionCode': 272, 'notes': 'Wisenet/Hanwha (Samsung Techwin) and CP Plus brand support: scanner tabs/filters, MAC OUI + hostname/model + ONVIF/HTTP detection, Device Reset guidance and NVR Camera Passwords options.'})
write('version.json', json.dumps(vj, indent=2) + '\n')
rep_any('app.py', [("VERSION = '1.5.12.9'", "VERSION = '1.5.12.10'"), ("VERSION='1.5.12.9'", "VERSION='1.5.12.10'"), ('VERSION = "1.5.12.9"', 'VERSION = "1.5.12.10"')])
rep_any('app.py', [('VERSION_CODE = 271', 'VERSION_CODE = 272'), ('VERSION_CODE=271', 'VERSION_CODE=272')])
rep(MAIN, '"1.5.12.9"', '"1.5.12.10"', required=False)
rep(MAIN, 'CURRENT_VERSION_CODE = 271', 'CURRENT_VERSION_CODE = 272', required=False)
rep('android/app/build.gradle', 'versionCode 271', 'versionCode 272')
rep('android/app/build.gradle', 'versionName "1.5.12.9"', 'versionName "1.5.12.10"')
for wf in ['.github/workflows/build-apk.yml', '.github/workflows/build-exe.yml']:
    rep(wf, '1.5.12.9', '1.5.12.10', required=False)
    rep(wf, '== 271', '== 272', required=False)
    rep(wf, 'versionCode 271', 'versionCode 272', required=False)
rep('.github/workflows/build-apk.yml', 'Network scanner brand tabs and Device Reset page fixes.', 'Added Wisenet/Hanwha (Samsung Techwin) and CP Plus brands: scanner tabs/filters, MAC OUI, hostname/model, ONVIF and HTTP detection, Device Reset official guidance, and NVR Camera Passwords options.', required=False)
rep('.github/workflows/build-exe.yml', 'Network scanner brand tabs and Device Reset page fixes.', 'Added Wisenet/Hanwha (Samsung Techwin) and CP Plus brands: scanner tabs/filters, MAC OUI, hostname/model, ONVIF and HTTP detection, Device Reset official guidance, and NVR Camera Passwords options.', required=False)
readme = read('README.md')
if 'v1.5.12.10' not in readme:
    readme = readme.replace('## v1.5.12.9', '## v1.5.12.10\n- Added Wisenet / Hanwha (Hanwha Vision, formerly Samsung Techwin) and CP Plus (Aditya Infotech) camera brands: scanner brand tabs/filters beside Hikvision, Dahua, UNV and ZK; detection by MAC OUI, hostname/model keywords, ONVIF scopes/manufacturer and HTTP title/banner; Device Reset brand list with official reset guidance; NVR Camera Passwords brand options.\n\n## v1.5.12.9', 1)
    write('README.md', readme)

TEST = '''import json, subprocess, sys
def read(p):
    with open(p, encoding="utf-8") as f: return f.read()
for p in ["scanner_table.js", "net_tools.py", "android/app/src/main/java/com/netvora/app/ExtraFeatures.java"]:
    s = read(p)
    assert "Wisenet / Hanwha" in s and "CP Plus" in s, p
    assert "28:18:fd" in s.lower() and "00:0e:8f" in s.lower(), p
for p in ["app.py", "android/app/src/main/java/com/netvora/app/MainActivity.java"]:
    s = read(p)
    assert "<option>Wisenet / Hanwha</option><option>CP Plus</option>" in s, p
    assert "Hanwha Vision brand (formerly Samsung Techwin)" in s, p
    assert "Aditya Infotech supplier" in s, p
vj = json.load(open("version.json", encoding="utf-8"))
assert vj["version"] == "1.5.12.10" and vj["versionCode"] == 272, vj
js = """
const api = require("./scanner_table.js");
const devices = [
 {ip:"192.168.1.11", hostname:"Wisenet", model:"QND-6012R", mac:"00:0e:8f:11:22:33", ports:[80,554]},
 {ip:"192.168.1.12", hostname:"hanwha-nvr", model:"HRX-1635", mac:"00:16:6c:11:22:33", ports:[80]},
 {ip:"192.168.1.13", hostname:"samsung-techwin", model:"SNP-5430", mac:"", ports:[80]},
 {ip:"192.168.1.14", hostname:"camera14", model:"", mac:"00:0e:8f:44:55:66", ports:[37777]},
 {ip:"192.168.1.21", hostname:"CP Plus", model:"CP-UNC-TA41L3", mac:"28:18:fd:11:22:33", ports:[80,37777]},
 {ip:"192.168.1.22", hostname:"cp-uvr", model:"CP-UVR-1601", mac:"", ports:[37777]},
 {ip:"192.168.1.23", hostname:"camera23", model:"", mac:"5c:35:48:44:55:66", ports:[37777]},
 {ip:"192.168.1.24", hostname:"", model:"", manufacturer:"Hanwha Vision", scopes:"onvif://www.onvif.org/manufacturer/Hanwha", ports:[80]},
 {ip:"192.168.1.25", hostname:"", model:"", title:"CP Plus Web Service", ports:[80]},
 {ip:"192.168.1.31", hostname:"hikvision", model:"DS-2CD2043", mac:"44:19:b6:11:22:33", ports:[8000]},
 {ip:"192.168.1.32", hostname:"dahua", model:"IPC-HDW", mac:"3c:ef:8c:11:22:33", ports:[37777]},
 {ip:"192.168.1.33", hostname:"uniview", model:"IPC2122", mac:"6c:f1:7e:11:22:33", ports:[80]},
 {ip:"192.168.1.34", hostname:"zkteco", model:"ZK", mac:"00:17:61:11:22:33", ports:[4370]}
];
const want = {"Wisenet / Hanwha":5, "CP Plus":4, "Hikvision":1, "Dahua":1, "UNV":1, "ZK":1};
for (const [brand, n] of Object.entries(want)) {
  const got = api.filterDevices(devices.map(d=>api.norm(d)), brand, "").length;
  if (got !== n) { console.error(brand, "expected", n, "got", got, devices.map(d => api.brandOf ? api.brandOf(d) : "?")); process.exit(1); }
}
if (api.BRANDS && (!api.BRANDS.includes("Wisenet / Hanwha") || !api.BRANDS.includes("CP Plus"))) process.exit(2);
console.log("brand simulation ok", want);
"""
r = subprocess.run(["node", "-e", js], capture_output=True, text=True)
print(r.stdout); print(r.stderr, file=sys.stderr)
assert r.returncode == 0
print("Wisenet/Hanwha + CP Plus brand tests passed")
'''
write('tests/test_brands_wisenet_cpplus.py', TEST)

for cmd in [[sys.executable, '-m', 'py_compile', 'app.py', 'net_tools.py', 'nvr_tools.py', 'tests/test_brands_wisenet_cpplus.py'],
            [sys.executable, 'tests/check_navigation.py'],
            ['node', 'tests/scanner_table.test.js'],
            [sys.executable, 'tests/test_brands_wisenet_cpplus.py']]:
    print('RUN', ' '.join(cmd), flush=True)
    subprocess.run(cmd, cwd=ROOT, check=True)
for p in ['tools/apply_brands_151210.py', '.github/workflows/apply-brands.yml']:
    try: os.remove(os.path.join(ROOT, p))
    except FileNotFoundError: pass
print('APPLY OK v1.5.12.10/272')

_s=read('nvr_tools.py')
_s2=re.sub(r"model = ''\n\s+for sc in _tag\(body, 'Scopes'\)\.split\(\):\n\s+if '/hardware/' in sc[^\n]*\n\s+model = sc\.rsplit\('/', 1\)\[-1\]\.replace\('%20', ' '\)\n\s+d = \{'source': source, 'ip': ip, 'model': model, 'serial': '', 'mac': '', 'firmware': '', 'activation': ''\}", "model = ''\n            manufacturer = ''\n            dev_name = ''\n            scopes = _tag(body, 'Scopes')\n            for sc in scopes.split():\n                if '/hardware/' in sc and not model:\n                    model = sc.rsplit('/', 1)[-1].replace('%20', ' ').replace('_', ' ')\n                elif '/manufacturer/' in sc and not manufacturer:\n                    manufacturer = sc.rsplit('/', 1)[-1].replace('%20', ' ').replace('_', ' ')\n                elif '/name/' in sc and not dev_name:\n                    dev_name = sc.rsplit('/', 1)[-1].replace('%20', ' ').replace('_', ' ')\n            d = {'source': source, 'ip': ip, 'model': model, 'serial': '', 'mac': '', 'firmware': '', 'activation': '', 'manufacturer': manufacturer, 'brand': manufacturer, 'vendor': manufacturer, 'hostname': dev_name, 'scopes': scopes}", _s)
print('onvif regex patched', _s2!=_s)
write('nvr_tools.py', _s2)
import py_compile; py_compile.compile(os.path.join(ROOT,'nvr_tools.py'), doraise=True)
