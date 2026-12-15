import json, os, re

def read(p):
    with open(p, encoding='utf-8') as f: return f.read()
def write(p, s):
    with open(p, 'w', encoding='utf-8') as f: f.write(s)
    print('wrote', p, len(s))
def rep(p, old, new, required=False):
    s = read(p)
    if old in s:
        write(p, s.replace(old, new)); print(' replaced in', p, old[:60]); return True
    print(' NOT FOUND in', p, old[:80])
    if required: raise SystemExit('required pattern missing: ' + p + ' ' + old[:80])
    return False

js = read('scanner_table.js')
# cap large subnets to the /24 slice containing the device IP
js = js.replace('if(size>1024)end=net+254;', 'if(size>1024){var base=Math.floor(n/256)*256;start=base+1;end=base+254;}')
write('scanner_table.js', js)
assert '"""' not in js

# 1) Embed scanner table JS into desktop EXTRA_JS and Android ExtraFeatures
s = read('net_tools.py')
if 'nvScanner' not in s:
    i = s.index('EXTRA_JS')
    j = s.index('\n"""', i)
    s = s[:j] + '\n' + js + s[j:]
    write('net_tools.py', s)
else:
    print('net_tools already has scanner')

java_path = 'android/app/src/main/java/com/netvora/app/ExtraFeatures.java'
s = read(java_path)
if 'nvScanner' not in s:
    j = s.rindex('"""')
    s = s[:j] + js.replace('\\', '\\\\') + '\n' + s[j:]
    write(java_path, s)
else:
    print('ExtraFeatures already has scanner')

# 2) Desktop network auto-detection backend
net_fn = '''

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
            out = subprocess.check_output(['ipconfig', '/all'], text=True, timeout=8, errors='ignore')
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
    nets = list(found.values())
    primary = found.get(primary_ip) or (nets[0] if nets else None)
    return {'interfaces': nets, 'primary': primary}
'''
s = read('net_tools.py')
if 'def network_info' not in s:
    if '\nimport re' not in s and not s.startswith('import re'):
        net_fn = net_fn.replace('import ipaddress, socket, subprocess, sys', 'import ipaddress, re, socket, subprocess, sys')
    write('net_tools.py', s + net_fn)

# 3) app.py: import + /api/network endpoint + DEV sync in late render override
s = read('app.py')
if 'network_info' not in s:
    s2 = re.sub(r'from net_tools import ([^\n]+)', lambda m: 'from net_tools import ' + m.group(1).rstrip() + ', network_info', s, count=1)
    assert s2 != s, 'net_tools import not found'
    s = s2
if '/api/network' not in s:
    anchor = 'u = urlparse(self.path); q = parse_qs(u.query)'
    assert anchor in s, 'urlparse anchor not found'
    s = s.replace(anchor, anchor + '\n        if u.path == "/api/network": return self.send_json(network_info())', 1)
s = s.replace('window.DEV||[]', '(typeof DEV!=="undefined"?DEV:window.DEV)||[]')
s = s.replace('window.DEV || []', '(typeof DEV!=="undefined"?DEV:window.DEV)||[]')
write('app.py', s)

# 4) SADP real model from serial (was defined but never called)
for p in ['nvr_tools.py', 'net_tools.py']:
    if os.path.exists(p):
        s = read(p)
        s2 = s.replace("_tag(txt,'DeviceType') or _tag(txt,'Model')", "model_from_serial(_tag(txt,'SerialNumber') or _tag(txt,'SerialNo'), _tag(txt,'DeviceType') or _tag(txt,'Model'))")
        s2 = s2.replace('_tag(txt,"DeviceType") or _tag(txt,"Model")', 'model_from_serial(_tag(txt,"SerialNumber") or _tag(txt,"SerialNo"), _tag(txt,"DeviceType") or _tag(txt,"Model"))')
        if s2 != s: write(p, s2); print('model_from_serial wired in', p)
        else: print('no SADP model pattern in', p)

# 5) Android Bridge.networkInfo() via WifiManager/DhcpInfo + interfaces
main_path = 'android/app/src/main/java/com/netvora/app/MainActivity.java'
s = read(main_path)
if 'networkInfo' not in s:
    method = '''
        @JavascriptInterface public String networkInfo() {
            try {
                org.json.JSONArray arr = new org.json.JSONArray();
                org.json.JSONObject primary = null;
                try {
                    android.net.wifi.WifiManager wm = (android.net.wifi.WifiManager) getApplicationContext().getSystemService(android.content.Context.WIFI_SERVICE);
                    android.net.DhcpInfo d = wm.getDhcpInfo();
                    if (d != null && d.ipAddress != 0) {
                        String ip = android.text.format.Formatter.formatIpAddress(d.ipAddress);
                        String gw = android.text.format.Formatter.formatIpAddress(d.gateway);
                        String mask = android.text.format.Formatter.formatIpAddress(d.netmask);
                        int prefix = 24;
                        try { prefix = Integer.bitCount(d.netmask); } catch (Exception e) {}
                        if (prefix < 8 || prefix > 30) prefix = 24;
                        String base = ip.substring(0, ip.lastIndexOf('.'));
                        primary = new org.json.JSONObject();
                        primary.put("name", "Wi-Fi"); primary.put("ip", ip); primary.put("prefix", prefix);
                        primary.put("mask", mask); primary.put("gateway", gw);
                        primary.put("network", base + ".0/" + prefix);
                        primary.put("start", base + ".1"); primary.put("end", base + ".254");
                        arr.put(primary);
                    }
                } catch (Exception e) {}
                try {
                    java.util.Enumeration<java.net.NetworkInterface> ifs = java.net.NetworkInterface.getNetworkInterfaces();
                    while (ifs.hasMoreElements()) {
                        java.net.NetworkInterface ni = ifs.nextElement();
                        if (!ni.isUp() || ni.isLoopback()) continue;
                        for (java.net.InterfaceAddress ia : ni.getInterfaceAddresses()) {
                            if (!(ia.getAddress() instanceof java.net.Inet4Address)) continue;
                            String ip = ia.getAddress().getHostAddress();
                            if (ip == null || ip.startsWith("127.")) continue;
                            boolean dup = false;
                            for (int i = 0; i < arr.length(); i++) if (ip.equals(arr.getJSONObject(i).optString("ip"))) dup = true;
                            if (dup) continue;
                            int prefix = ia.getNetworkPrefixLength();
                            if (prefix < 8 || prefix > 30) prefix = 24;
                            String base = ip.substring(0, ip.lastIndexOf('.'));
                            org.json.JSONObject o = new org.json.JSONObject();
                            o.put("name", ni.getDisplayName()); o.put("ip", ip); o.put("prefix", prefix);
                            o.put("network", base + ".0/" + prefix);
                            o.put("start", base + ".1"); o.put("end", base + ".254");
                            arr.put(o);
                            if (primary == null) primary = o;
                        }
                    }
                } catch (Exception e) {}
                org.json.JSONObject out = new org.json.JSONObject();
                out.put("interfaces", arr);
                if (primary != null) out.put("primary", primary);
                return out.toString();
            } catch (Exception e) { return "{\\"interfaces\\":[]}"; }
        }
'''
    m = re.search(r'public void startScan', s)
    assert m, 'startScan not found in MainActivity'
    # insert before the @JavascriptInterface annotation preceding startScan if present
    start = s.rfind('@JavascriptInterface', 0, m.start())
    if start < 0 or m.start() - start > 80: start = m.start()
    s = s[:start] + method.strip() + '\n        ' + s[start:]
    write(main_path, s)
else:
    print('networkInfo already in MainActivity')

# 6) Version bump everywhere it is asserted
for p in ['version.json', 'app.py', main_path, 'android/app/build.gradle',
          '.github/workflows/build-apk.yml', '.github/workflows/build-exe.yml', 'README.md']:
    if not os.path.exists(p): continue
    s = read(p); s2 = s.replace('1.5.12.5', '1.5.12.6')
    s2 = re.sub(r'(versionCode\s*=?\s*)267\b', r'\g<1>268', s2)
    s2 = re.sub(r'(VERSION_CODE\s*=?\s*)267\b', r'\g<1>268', s2)
    s2 = re.sub(r'(version_code"?\s*[:=]\s*"?)267\b', r'\g<1>268', s2)
    if s2 != s: write(p, s2); print('version bumped', p)
v = json.loads(read('version.json'))
v.update({'version': '1.5.12.6', 'version_code': 268, 'versionCode': 268,
          'apk_url': 'https://github.com/mussawarhussainhydari/netvora/releases/download/v1.5.12.6/Netvora.apk',
          'exe_url': 'https://github.com/mussawarhussainhydari/netvora/releases/download/v1.5.12.6/Netvora.exe',
          'notes': 'Fixed Device Management online list staying 0/0 (scan results now populate the table), auto-detect DHCP network/range, one Scan button, brand tabs (All/Hikvision/Dahua/UNV/ZK/Other), SADP/ONVIF merged into table with real model from serial, live search by IP/MAC/serial/model.'})
write('version.json', json.dumps(v, indent=2) + '\n')

# 7) Regression test: simulated 142 scan + 11 SADP, brands, search, DHCP ranges
test_js = '''
const assert = require('assert');
const api = require('../scanner_table.js');
const t0 = Date.now();
const scan = [];
for (let i = 0; i < 142; i++) {
  scan.push({ip: '192.168.1.' + (10 + i), hostname: 'host-' + i, mac: '00:11:22:33:44:' + String(i).padStart(2, '0'), ports: [80, 554], type: 'Device'});
}
scan[123] = {ip: '192.168.1.133', hostname: 'nvr-main', mac: '44:19:b6:01:02:03', ports: [80, 8000], model: '42515', serial: 'DS-9664NI-I8-20240101AA', source: 'scan'};
const sadp = [];
for (let i = 0; i < 11; i++) {
  sadp.push({ip: '192.168.1.' + (133 + i), source: 'sadp', model: '42515', serial: 'DS-9664NI-I8-SADP' + i, mac: '44:19:b6:aa:bb:' + String(i).padStart(2, '0'), ports: [8000]});
}
sadp.push({ip: '192.168.1.200', source: 'onvif', model: 'IPC-HFW', serial: 'DH-IPC-HFW123', ports: [37777]});
sadp.push({ip: '192.168.1.201', source: 'onvif', model: 'IPC3624', serial: 'UVC-IPC3624', ports: [80]});
sadp.push({ip: '192.168.1.202', source: 'scan', hostname: 'zk-door', ports: [4370]});
const merged = api.mergeDevices([scan, sadp]);
assert.strictEqual(merged.length, 142 + 3, 'dedupe SADP into scan: ' + merged.length);
const exact = api.filterDevices(merged, 'All', '192.168.1.133');
assert.strictEqual(exact.length, 1);
assert.strictEqual(exact[0].model, 'DS-9664NI-I8', 'real model from serial, got ' + exact[0].model);
assert.strictEqual(exact[0].brand, 'Hikvision');
assert.ok(api.filterDevices(merged, 'Hikvision', '').length >= 11);
assert.strictEqual(api.filterDevices(merged, 'Dahua', '192.168.1.133').length, 0, 'search stays inside brand');
assert.strictEqual(api.filterDevices(merged, 'Dahua', '200').length, 1);
assert.strictEqual(api.filterDevices(merged, 'UNV', '').length, 1);
assert.strictEqual(api.filterDevices(merged, 'ZK', '').length, 1);
assert.ok(api.filterDevices(merged, 'All', '44:19:b6').length >= 11, 'search by MAC');
assert.ok(api.filterDevices(merged, 'All', 'DS-9664').length >= 11, 'search by model');
let r = api.networkRange('10.40.254.37', 24);
assert.deepStrictEqual([r.start, r.end, r.network], ['10.40.254.1', '10.40.254.254', '10.40.254.0/24']);
r = api.networkRange('172.16.5.9', 16);
assert.deepStrictEqual([r.start, r.end], ['172.16.5.1', '172.16.5.254']);
r = api.networkRange('192.168.1.50', 24);
assert.strictEqual(r.gateway, '192.168.1.1');
assert.ok(Date.now() - t0 < 2000, 'fast');
console.log('scanner_table.test.js PASS merged=' + merged.length + ' ms=' + (Date.now() - t0));
'''
write('tests/scanner_table.test.js', test_js)
print('PATCH DONE')
