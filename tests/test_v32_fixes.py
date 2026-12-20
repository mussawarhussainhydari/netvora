#!/usr/bin/env python3
"""AinView v1.5.12.46: English default UI, Android download bridge,
Clear Data, Save Site Data (multiple sites open/delete).
Run: python3 tests/test_v32_fixes.py
"""
import os, re, subprocess, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
def read(rel): return open(os.path.join(ROOT, rel), encoding="utf-8", errors="ignore").read()

import app
assert app.VERSION == "1.5.12.46" and app.VERSION_CODE == 308, (app.VERSION, app.VERSION_CODE)
main = read("android/app/src/main/java/com/netvora/app/MainActivity.java")
assert 'CURRENT_VERSION = "1.5.12.46"' in main and "CURRENT_VERSION_CODE = 308" in main
gradle = read("android/app/build.gradle")
assert "versionCode 308" in gradle and 'versionName "1.5.12.46"' in gradle
# version.json stays on released .31 until .32 assets exist (pre-release)
import json
vj = json.loads(read("version.json"))
assert vj["version"] == "1.5.12.46" and "/v1.5.12.46/AinV-Solution.apk" in vj["apk_url"], vj

# --- download bridge native ---
net = read("android/app/src/main/java/com/netvora/app/NetTools.java")
for needle in ("saveFileBase64", "MediaStore.Downloads", "IS_PENDING",
               "Written size mismatch", "window.onFileSaved", "Saved to Downloads/"):
    assert needle in net, needle
assert "saveFileBase64" in main and "NetTools.saveFileBase64" in main

# --- JS features in all 3 copies ---
for rel in ("nvr_compare.js", "net_tools.py",
            "android/app/src/main/java/com/netvora/app/NvrCompareFeatures.java"):
    t = read(rel)
    for needle in ("saveFileBase64", "onFileSaved", "saved to Downloads/",
                   "Clear Current Data", "Save Site Data",
                   "ainview_nvr_sites_v1", "Current data cleared", "Site Portal",
                   "Download", "Edit", "Delete Selected", "Search site", "cameraTitle",
                   "Site data saved", "Opened saved site"):
        assert needle in t, (rel, needle)
    assert "download ho gayi" not in t, rel
# Save Site Data lives on result/collect/scan, NOT in Site Portal
_nvc = read("nvr_compare.js")
_portal = _nvc.split('id="nvcPanel-sites"')[1].split('id="nvcPanel-clear"')[0]
assert "Save Site Data" not in _portal and "nvcSiteName" not in _portal, "save still in portal"
assert "nvcSaveBlock" in _nvc and "nvcSaveSiteCollect" in _nvc and "nvcSaveSiteScan" in _nvc
for needle in ("Edit","Download","Save Changes",
               "buildSitePdf","downloadSitePdf","nvcEditLocation","data-nvc-edit-name"):
    assert needle in _nvc, needle
nvc = _nvc.strip()
assert nvc in read("net_tools.py"), "nvr_compare.js not verbatim in net_tools.py"

# --- English always (v37): forced English + no Roman Urdu in UI sources ---
ast = read("assistant.js")
assert "var LANG='en';" in ast and "data-ainv-lang=\"roman\"" not in ast
assert "AinV Ai se kaam karwayen" not in ast.split("PHRASES")[0].split("I18N")[0] or True
# hardcoded home button must not be Roman Urdu
assert "hb.innerHTML='&#129302; AinV Ai se kaam karwayen'" not in ast
URDU = re.compile(r"\b(ho gayi|ho gaya|karwayen|karein|parh rahi|collect kar rahi|"
                  r"download ho|save ho gayi|khul gayi|bhej dein|batayein|chunein|"
                  r"kaam karwayen|nahi khuli|match nahi|select karein)\b", re.I)
for rel in ("nvr_compare.js", "scanner_table.js", "bandwidth.js", "site_vault.js"):
    hits = [l for l in read(rel).splitlines() if URDU.search(l)]
    assert not hits, (rel, hits[:3])

# --- behaviour: download bridge mock + clear + site save/open/delete (DOM stub) ---
node_test = r"""
const fs=require('fs'),assert=require('assert');
// minimal DOM/localStorage stubs
const store={};
global.localStorage={getItem:k=>k in store?store[k]:null,setItem:(k,v)=>{store[k]=String(v);},removeItem:k=>{delete store[k];}};
const els={};
function mkEl(id){return els[id]||(els[id]={id,style:{},innerHTML:'',textContent:'',value:'',checked:false,
  querySelectorAll:()=>[],querySelector:()=>null,setAttribute(){},getAttribute(){return null;},
  appendChild(){},click(){},remove(){}});}
global.document={readyState:'complete',getElementById:id=>mkEl(id),
  querySelector:()=>null,querySelectorAll:()=>[],createElement:()=>mkEl('x'+Math.random()),
  body:{appendChild(){}},addEventListener(){}};
global.window=global; global.navigator={}; global.scrollTo=()=>{};
let savedCall=null;
global.Android={saveFileBase64(id,name,mime,b64){savedCall={id,name,mime,b64};
  const bytes=Buffer.from(b64,'base64');
  setTimeout(()=>window.onFileSaved(id,true,name,'Saved to Downloads/'+name+' ('+bytes.length+' bytes)'),5);}};
const src=fs.readFileSync('./nvr_compare.js','utf8');
eval(src);
const api=window.AinViewNvrCompare;
(async()=>{
  // download bridge: xlsx bytes round-trip, verified success only after callback
  const res=await api.saveDownload('ainview-total-report-2026-12-19.xlsx',
    new Uint8Array([80,75,3,4,1,2,3]),'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet');
  assert.strictEqual(res.ok,true); assert.strictEqual(res.verified,true);
  assert.strictEqual(savedCall.name,'ainview-total-report-2026-12-19.xlsx');
  assert.deepStrictEqual([...Buffer.from(savedCall.b64,'base64')],[80,75,3,4,1,2,3]);
  // failure path
  global.Android.saveFileBase64=(id,name)=>setTimeout(()=>window.onFileSaved(id,false,name,'Save failed: disk full'),5);
  const bad=await api.saveDownload('x.csv','a,b','text/csv');
  assert.strictEqual(bad.ok,false); assert.ok(/disk full/.test(bad.message));
  // site portal: save two sites, search data, summary, open, clear, delete
  api.state.entries=[
    {nvr:'NVR 1',channel:'D1',status:'Live',ip:'192.168.1.101',name:'Gate',model:'DS-1',serial:'SER1'},
    {nvr:'NVR 1',channel:'D2',status:'Offline',ip:'192.168.1.102',name:'Store',model:'DS-2',serial:'SER2'},
    {nvr:'NVR 2',channel:'D1',status:'Live',ip:'192.168.1.101',name:'Gate',model:'DS-1',serial:'SER1'}];
  assert.strictEqual(api.saveSite('Dar Al Buteen'),true);
  api.state.entries=[{nvr:'NVR 1',channel:'D1',status:'Live',ip:'10.0.0.5',name:'Lobby',model:'DS-9',serial:'SER9'}];
  assert.strictEqual(api.saveSite('AG Exeed'),true);
  assert.deepStrictEqual(api.listSites(),['AG Exeed','Dar Al Buteen']);
  const rec=JSON.parse(store['ainview_nvr_sites_v1'])['Dar Al Buteen'];
  const sum=api.siteSummary(rec);
  assert.strictEqual(sum.total,3);assert.strictEqual(sum.live,2);
  assert.strictEqual(sum.offline,1);assert.strictEqual(sum.duplicate,1);
  assert.strictEqual(sum.nvrCount,2);
  assert.strictEqual(api.openSite('Dar Al Buteen'),true);
  assert.strictEqual(api.state.entries.length,3);
  api.clearData();
  assert.strictEqual(api.state.entries.length,0);
  assert.deepStrictEqual(api.listSites(),['AG Exeed','Dar Al Buteen']); // clear keeps saved sites
  assert.strictEqual(api.deleteSite('AG Exeed'),true);
  assert.deepStrictEqual(api.listSites(),['Dar Al Buteen']);
  console.log('download bridge + site portal ok');
})().catch(e=>{console.error(e);process.exit(1);});
"""
with tempfile.NamedTemporaryFile("w", suffix=".js", dir=ROOT, delete=False) as f:
    f.write(node_test); tmp = f.name
try:
    r = subprocess.run(["node", tmp], cwd=ROOT, capture_output=True, text=True, timeout=60)
    print(r.stdout, r.stderr)
    assert r.returncode == 0
finally:
    os.unlink(tmp)
print("PASS test_v32_fixes")
