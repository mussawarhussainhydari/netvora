#!/usr/bin/env python3
"""v1.5.12.46: R1 C1 camera titles, per-NVR tabs, select/delete, compact site list."""
import os, subprocess, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def read(rel): return open(os.path.join(ROOT, rel), encoding="utf-8", errors="ignore").read()

import sys; sys.path.insert(0, ROOT)
import app
assert app.VERSION == "1.5.12.46" and app.VERSION_CODE == 308
assert 'versionCode 308' in read("android/app/build.gradle")
import json
vj = json.loads(read("version.json"))
assert vj["version"] == "1.5.12.46", "version.json released .37"

js = read("nvr_compare.js")
for needle in ("cameraTitle", "recorderCode", "nvc-site-row", "data-nvc-select-site",
               "Show Password", "Portal PIN", "ainview_site_pw_v1", "PBKDF2",
               "Copy Password", "hides automatically", "nvcEditNvrPw", "nvcSitePin",
               "nvcSiteSelectToggle", "nvcSiteTopMenuBtn", "data-nvc-top-act",
               "Select All", "Unselect All", "Delete Selected",
               "Compare by Model", "Compare by Serial", "compareSites",
               "data-nvc-menu-site", "data-nvc-menu-act",
               "renameSite", "nvcRenameInput", "nvc-icon-btn", "nvc-menu",
               "nvc-tabs", "data-nvc-portal-nvr", "nvcPortalSelect",
               "Delete Selected", "data-nvc-select-cam", "deleteSelectedCameras"):
    assert needle in js, needle
# big per-site buttons gone from list
assert "Open Site Portal</button>" not in js
assert "data-nvc-xlsx-site" not in js and "data-nvc-pdf-site" not in js
# 3 copies sync
assert js.strip() in read("net_tools.py"), "net_tools.py not verbatim"
java = read("android/app/src/main/java/com/netvora/app/NvrCompareFeatures.java")
parts = java.split('return """\n')
bodies = [p.split('\n""";')[0] for p in parts[1:]]
assert "\n".join(bodies).replace("\\\\", "\\").strip() == js.strip(), "Java copy out of sync"

# DOM behaviour in Node with a stub
harness = r'''
const fs=require('fs');
let store={};
global.localStorage={getItem:k=>store[k]||null,setItem:(k,v)=>{store[k]=String(v);},removeItem:k=>{delete store[k];}};
let els={};
function mkEl(id){return {id,innerHTML:'',textContent:'',value:'',style:{},disabled:false,
  querySelectorAll:()=>[],querySelector:()=>null,getAttribute:()=>null,setAttribute:()=>{},removeAttribute:()=>{}};}
global.document={readyState:'complete',querySelector:()=>null,querySelectorAll:()=>[],
  getElementById:id=>els[id]||(els[id]=mkEl(id)),createElement:()=>mkEl('x'),body:{appendChild:()=>{}}};
global.window=global; global.addEventListener=()=>{}; window.scrollTo=()=>{};
const entries=[];
for(let r=1;r<=5;r++)for(let c=1;c<=4;c++)
  entries.push({nvr:'NVR '+r,channel:'D'+c,name:(r===1&&c===1)?'Parking':'Cam '+r+'-'+c,
    ip:'192.168.1.'+(r*10+c),model:'DS-2CD',serial:'SER'+r+c,status:c===4?'Offline':'Live'});
store['ainview_nvr_sites_v1']=JSON.stringify({
  'Nv':{name:'Nv',savedAt:'2026-12-20T00:00:00Z',entries:entries},
  'Aa':{name:'Aa',savedAt:'2026-12-20T00:00:00Z',entries:entries.slice(0,8)}});
eval(fs.readFileSync(process.argv[2],'utf8'));
const api=window.AinViewNvrCompare||global.AinViewNvrCompare;
if(!api)throw new Error('api missing: '+Object.keys(global).filter(k=>/ain/i.test(k)));
if(api.cameraTitle('NVR 1','D1','Parking')!=='R1 C1 Parking')throw new Error('title '+api.cameraTitle('NVR 1','D1','Parking'));
if(api.cameraTitle('NVR 5','D60','Gate')!=='R5 C60 Gate')throw new Error('title5');
api.openSiteDetail('Nv');
let html=els['nvcSiteDetail'].innerHTML;
if(!html.includes('R1 C1 Parking'))throw new Error('detail R1C1 missing');
if(html.includes('R5 C1'))throw new Error('other NVR cameras shown by default');
if(!html.includes('nvc-tabs'))throw new Error('tabs missing');
api.openSiteDetail('Nv','NVR 5');
html=els['nvcSiteDetail'].innerHTML;
if(!html.includes('R5 C1'))throw new Error('R5 cameras missing');
if(html.includes('R1 C1 Parking'))throw new Error('R1 shown in R5 tab');
api.renderSites();
let list=els['nvcSitesList'].innerHTML;
if(list.includes('Open Site Portal'))throw new Error('big buttons still in list');
if(!list.includes('nvc-site-row')||!list.includes('data-nvc-menu-site'))throw new Error('compact list/menu missing');
if(list.includes('data-nvc-edit-site'))throw new Error('separate row edit button still present');
if(!list.includes('nvcSiteSelectToggle')||!list.includes('nvcSiteTopMenuBtn'))throw new Error('top select/menu missing');
if(list.includes('data-nvc-select-site'))throw new Error('checkbox shown before Select toggle');
if(list.includes('>Edit</button>')||list.includes('>Download</button>')||list.includes('>Delete</button>'))throw new Error('full-name buttons still in list');
if(!api.renameSite('Aa','Bb'))throw new Error('rename failed');
if(!api.listSites().includes('Bb')||api.listSites().includes('Aa'))throw new Error('rename not stored');
if(api.renameSite('Bb','Nv'))throw new Error('rename to existing allowed');
api.selectSites(['Nv','Bb']);
list=els['nvcSitesList'].innerHTML;
if(!list.includes('data-nvc-select-site'))throw new Error('checkbox missing in select mode');
if(list.includes('nvcSiteSelectAll')||list.includes('nvcSiteUnselectAll'))throw new Error('duplicate outer select all/unselect buttons present');
if(list.includes('Select All')||list.includes('Unselect All'))throw new Error('select all/unselect shown outside top menu');
if(!list.includes('2 selected'))throw new Error('selected count missing');
const cmpM=api.compareSites(['Nv','Bb'],'model');
if(!cmpM.duplicates.length)throw new Error('model duplicates missing');
const cmpS=api.compareSites(['Nv','Bb'],'serial');
if(!cmpS.duplicates.length||!cmpS.duplicates[0].places.length)throw new Error('serial duplicates missing');
if(!api.openSiteCompare('serial'))throw new Error('open compare failed');
list=els['nvcSitesList'].innerHTML;
if(!list.includes('Compare by Serial Number')||!list.includes('Duplicate'))throw new Error('compare view missing');
(async()=>{
  const ok=await api.encryptSitePasswords('Nv','1234',
    {nvr:{'NVR 1':{user:'admin',pass:'NvrPass@1'}},common:{user:'admin',pass:'CamPass@2'},cameras:{}});
  if(!ok)throw new Error('encrypt failed');
  const raw=store['ainview_site_pw_v1']||'';
  if(raw.includes('NvrPass@1')||raw.includes('CamPass@2'))throw new Error('plain password in store');
  if((store['ainview_nvr_sites_v1']||'').includes('NvrPass@1'))throw new Error('password in site record');
  const wrong=await api.decryptSitePasswords('Nv','9999');
  if(wrong)throw new Error('wrong PIN decrypted');
  const data=await api.decryptSitePasswords('Nv','1234');
  if(!data||data.nvr['NVR 1'].pass!=='NvrPass@1')throw new Error('decrypt mismatch');
  console.log('DOM_OK');
})().catch(e=>{console.error(e);process.exit(1);});
'''
# find api export name
import re
m = re.search(r"window\.(\w+)=api|global\.(\w+)=api|(\w+)=api;", js)
print("api export:", m.group(0) if m else None)
with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
    f.write(harness); hp = f.name
r = subprocess.run(["node", hp, os.path.join(ROOT, "nvr_compare.js")],
                   capture_output=True, text=True)
print(r.stdout, r.stderr)
assert "DOM_OK" in r.stdout
print("PASS test_v34_ui")
