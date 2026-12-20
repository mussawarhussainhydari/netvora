import json, subprocess, sys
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
assert vj["version"] == "1.5.12.34" and vj["versionCode"] == 296, vj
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
