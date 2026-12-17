#!/usr/bin/env python3
"""v1.5.12.17: duplicates, bandwidth %, IP link, header contrast,
range mode, design, update download button."""
import json, pathlib, subprocess, sys
ROOT=pathlib.Path(__file__).resolve().parent.parent
def read(p): return (ROOT/p).read_text()
scanner_copies=["scanner_table.js","net_tools.py","android/app/src/main/java/com/netvora/app/ExtraFeatures.java"]
bw_copies=["bandwidth.js","net_tools.py","android/app/src/main/java/com/netvora/app/BandwidthFeatures.java"]
for f in scanner_copies:
    s=read(f)
    assert "mergeSavedDevice" in s and "data-open-ip" in s and "openDeviceIp" in s, f
    assert "color:#ffffff;font-weight:700" in s, f+" header contrast"
    assert "nvModeNote" in s and "el.disabled=dis" in s, f+" range mode"
    assert "rowIdx%2" in s, f+" zebra"
for f in bw_copies:
    s=read(f)
    assert "pctRaw" in s and "estimateBasis" in s and "devBrand" in s, f
app=read("app.py")
assert "updDownloadBtn" in app and "/api/update/download" in app and "Download & Install v" in app
assert '"/api/open-device"' in app and "duplicate_prevented" in app
assert "data:image/svg+xml" in app and "table thead th" in app
java=read("android/app/src/main/java/com/netvora/app/MainActivity.java")
assert "downloadBtn" in java and ("Download Update v" in java or "Download & Install v" in java) and "data:image/svg+xml" in java
# bandwidth math via node
out=subprocess.run(["node","-e","""
const b=require('./bandwidth.js');
const assert=require('assert');
assert.equal(b.capacityVerdict(3,1000).percent,0.3);
assert.equal(b.capacityVerdict(950,1000).level,'overload');
assert.equal(b.totalMbps([{model:'IPC-K2E-3H1W'}]).total,3);
assert.equal(b.totalMbps([{model:'a 4MP'},{model:'b 4MP'}]).total,10);
assert.ok(b.estimateBasis({model:'IPC-K2E-3H1W'}).includes('2MP'));
console.log('bw math ok');
"""],cwd=ROOT,capture_output=True,text=True)
assert out.returncode==0, out.stdout+out.stderr
vj=json.loads(read("version.json"))
assert vj["version"]=="1.5.12.17" and vj["version_code"]==279
assert "v1.5.12.17/AinView.exe" in vj["exe_url"] and "v1.5.12.17/AinView.apk" in vj["apk_url"]
print("PASS v1.5.12.17 fixes static + bandwidth math")
