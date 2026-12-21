#!/usr/bin/env python3
"""v1.5.12.50 download regression (MQB 4, 2026-12-21): laptop pywebview
silently dropped blob a[download] clicks, UI said "Download started"
but no file was saved. Desktop save now goes through POST
/api/download/save into the real Downloads folder, size-verified.
This test actually downloads Total Report XLSX + PPM CSV + compare CSV
through the server and opens the saved files.
Run: python3 tests/test_v50_download.py
"""
import base64, io, json, os, subprocess, sys, tempfile, time, urllib.request, zipfile
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def read(rel):
    return open(os.path.join(ROOT, rel), encoding="utf-8", errors="ignore").read()

# JS copies must use the verified server save, not blob-only
for rel in ("nvr_compare.js", "net_tools.py",
            "android/app/src/main/java/com/netvora/app/NvrCompareFeatures.java"):
    assert "/api/download/save" in read(rel), rel
    assert "Open Downloads Folder" in read(rel), rel
for rel in ("scanner_table.js", "net_tools.py",
            "android/app/src/main/java/com/netvora/app/ExtraFeatures.java"):
    assert "ainvSaveDownload('netvora-devices.csv'" in read(rel), rel
assert 'webview.settings["ALLOW_DOWNLOADS"] = True' in read("app.py")
# Android bridge stays verified-size MediaStore save
net = read("android/app/src/main/java/com/netvora/app/NetTools.java")
assert "Written size mismatch" in net and "MediaStore.Downloads" in net

# Build real report bytes with the app's own JS (simulated MQB 4 snapshot)
node = r"""
const api=require(process.argv[1]);
const cam=(ch,ip)=>({channel:ch,ip:ip,name:'R1-C'+ch+'-GF',status:'Live',
  model:'DS-2CD2523G0-I',serial:'DS-2CD2523G0-IS20210506AAWRF86686297',
  mac:'08-a1-89-e3-25-3c',brand:'Hikvision'});
const snap={ok:true,brand:'Hikvision',site:'mqb 4',nvrName:'NVR 1',ip:'192.168.2.102',
  collectedAt:new Date().toISOString(),
  device:{name:'NVR 1',model:'DS-7732NI-K4',serial:'NVR-SERIAL-1',firmware:'V4.1.70',type:'NVR'},
  channels:[cam(1,'192.168.2.186'),cam(2,'192.168.2.190')],
  storage:[{id:'1',name:'hdd1',health:'Healthy',capacityGB:7452,freeGB:0}],
  backupDays:null,backupNote:'',warnings:[]};
snap.cameras=snap.channels;
const xlsx=api.buildTotalReportXlsx([snap],snap.cameras,null,{site:'mqb 4'});
process.stdout.write(JSON.stringify({
  xlsx:Buffer.from(xlsx).toString('base64'),
  ppm:api.ppmReportCsv(snap,null),
  cmp:api.toCsv(api.compare(snap.cameras,[],{}))}));
"""
out = subprocess.run(["node", "-e", node, os.path.join(ROOT, "nvr_compare.js")],
                     capture_output=True, text=True, timeout=60)
assert out.returncode == 0, out.stderr
data = json.loads(out.stdout)

tmp = tempfile.mkdtemp(prefix="ainv-dl-")
env = dict(os.environ, AINV_DOWNLOADS_DIR=tmp)
srv = subprocess.Popen([sys.executable, "app.py", "--browser"], cwd=ROOT, env=env,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    for _ in range(50):
        try:
            urllib.request.urlopen("http://127.0.0.1:8765/", timeout=2); break
        except Exception:
            time.sleep(0.2)
    def save(name, raw):
        body = json.dumps({"filename": name,
                           "base64": base64.b64encode(raw).decode()}).encode()
        req = urllib.request.Request("http://127.0.0.1:8765/api/download/save",
            data=body, headers={"Content-Type": "application/json"})
        return json.load(urllib.request.urlopen(req, timeout=10))
    xlsx_raw = base64.b64decode(data["xlsx"])
    r1 = save("ainview-total-report-2026-12-21.xlsx", xlsx_raw)
    r2 = save("ainview-ppm-report.csv", data["ppm"].encode())
    r3 = save("ainview-nvr-compare-report.csv", data["cmp"].encode())
    r4 = save("ainview-total-report-2026-12-21.xlsx", xlsx_raw)  # no overwrite
    for r, raw in ((r1, xlsx_raw), (r2, data["ppm"].encode()), (r3, data["cmp"].encode())):
        assert r["ok"] and r["verified"], r
        assert os.path.isfile(r["path"]) and os.path.getsize(r["path"]) == len(raw) == r["bytes"], r
    assert r4["name"].endswith("(1).xlsx"), r4
    # open the saved XLSX: readable zip, serial/model inside
    z = zipfile.ZipFile(r1["path"])
    assert z.testzip() is None
    blob = b"".join(z.read(n) for n in z.namelist() if n.endswith(".xml")).decode("utf-8", "ignore")
    for needle in ("DS-2CD2523G0-I", "AAWRF86686297", "Serial", "Model", "mqb 4"):
        assert needle in blob, needle
    ppm = open(r2["path"], encoding="utf-8").read()
    assert "mqb 4" in ppm and "DS-7732NI-K4" in ppm, ppm[:300]
    cmp_csv = open(r3["path"], encoding="utf-8").read()
    assert "192.168.2.186" in cmp_csv and "AAWRF86686297" in cmp_csv, cmp_csv[:300]
    # empty file refused, not fake success
    try:
        save("empty.csv", b""); assert False, "empty accepted"
    except urllib.error.HTTPError as e:
        assert e.code == 400
    print("saved:", r1["name"], r1["bytes"], "|", r2["name"], r2["bytes"],
          "|", r3["name"], r3["bytes"], "| dup:", r4["name"])
finally:
    srv.terminate()
print("test_v50_download PASS")
