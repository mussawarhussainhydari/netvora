#!/usr/bin/env python3
"""v1.5.12.49: AinV Ai "vault ki sites ke site portal bana do" intent +
Site Vault -> Site Portal creation (group by site, no duplicate, no
password copy, NVR Collect pending). Local build; version.json stays .34
until Mussawar approves release."""
import json, os, pathlib, subprocess
ROOT = pathlib.Path(__file__).resolve().parent.parent

js = r"""
const assert=require('assert'),fs=require('fs'),vm=require('vm');
// --- pure grouping (nvr_compare.js) ---
const api=require('./nvr_compare.js');
const vault=[
 {site:'Kojojoom Warehouse (Ras Al Khaimah)',location:'Ras Al Khaimah',deviceType:'NVR',deviceName:'Main',ip:'192.168.1.10',username:'admin',password:'secret1'},
 {site:'kojojoom warehouse (ras al khaimah)',deviceType:'NVR',deviceName:'Server / VMS',ip:'192.168.1.11',username:'admin',password:'secret2'},
 {site:'Dar Al Buteen 1',deviceType:'Camera',deviceName:'Gate',ip:'10.0.0.5',username:'admin',password:'secret3'},
 {site:'Dar Al Buteen 1',deviceType:'Camera',deviceName:'Gate',ip:'10.0.0.5',username:'admin',password:'secret3'},
 {site:'Unknown Site',deviceType:'Camera',username:'x',password:'y'},
 {site:'',deviceType:'Camera'}];
let g=api.groupVaultSites(vault);
assert.equal(g.groups.length,2,'site name se group, case-insensitive');
assert.equal(g.skipped,2);
assert.equal(g.groups[0].devices.length,2);
assert.equal(g.groups[1].devices.length,1,'duplicate device ek dafa');
assert.equal(g.groups[0].passwordCount,2);
let rec=api.vaultSiteRecord(g.groups[0]);
assert.equal(rec.collectPending,true);
assert.equal(rec.source,'site-vault');
assert.ok(!JSON.stringify(rec).includes('secret'),'password plain record mein nahi');
assert.ok(rec.vaultDevices[0].username==='admin'&&rec.vaultDevices[0].ip==='192.168.1.10');
console.log('grouping ok');

// --- AinV Ai intent (assistant.js, DOM stubs like v29 test) ---
const els={};
function mkEl(){return {style:{},classList:{add(){},remove(){},toggle(){}},setAttribute(){},getAttribute(){return null},addEventListener(){},querySelectorAll(){return[]},querySelector(){return null},appendChild(){},insertBefore(){},closest(){return null},textContent:'',innerHTML:'',value:''};}
const sandbox={console,setTimeout,clearTimeout,setInterval,clearInterval,Promise,JSON,Math,Date,RegExp,String,Number,Array,Object,
 fetch:()=>Promise.reject(new Error('offline')),navigator:{},location:{protocol:'https:'},
 localStorage:{getItem:()=>null,setItem(){},removeItem(){}}};
sandbox.window=sandbox;sandbox.self=sandbox;
sandbox.document={getElementById:id=>els[id]||(els[id]=mkEl()),querySelectorAll:()=>[],querySelector:()=>null,
 createElement:()=>mkEl(),addEventListener(){},readyState:'complete',body:mkEl(),documentElement:mkEl()};
let createdWith=null;
sandbox.NetvoraVaultUI={_state:{pin:'1',entries:vault},renderEntries(){}};
sandbox.AinViewNvrCompare={createSitesFromVault:function(entries){createdWith=entries;
  return {created:['Kojojoom Warehouse (Ras Al Khaimah)','Dar Al Buteen 1'],existing:[],skipped:2,passwordsSkipped:4,totalSites:2};}};
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync('assistant.js','utf8'),sandbox);
const T=sandbox.AinVAi._test;
// Mussawar ki exact command
const exact='Site vault men jo bhi sites hai unke site portal bana do site name k hisab se';
assert.equal(T.isVaultPortalCommand(T.norm(exact)),true,'exact command intent');
assert.equal(T.classifyIntent(exact.toLowerCase()),'vault-to-portal');
// variants
assert.equal(T.isVaultPortalCommand('vault se portal banao'),true);
assert.equal(T.isVaultPortalCommand('create site portal entries from the vault'),true);
assert.equal(T.isVaultPortalCommand('make portal sites from site vault'),true);
// regression: password sawal vault search mein hi jaye, portal kholna action nahi
assert.equal(T.isVaultPortalCommand('dar al buteen ka password batao'),false);
assert.equal(T.classifyIntent('bcg sharjah camp password btao'),'site-password');
assert.equal(T.isVaultPortalCommand('site portal kholo'),false);
assert.equal(T.isVaultPortalCommand('portal ka password batao'),false);
// action jawab: count, naam, collect pending, password note; password khud nahi
let ans=T.vaultToPortal();
assert.ok(createdWith===vault,'vault entries action ko gayi');
assert.ok(ans.includes('2 site(s)')&&ans.includes('Kojojoom')&&ans.includes('Dar Al Buteen 1'),ans);
assert.ok(ans.includes('NVR Collect pending'),ans);
assert.ok(ans.includes('Passwords copy nahi kiye'),ans);
assert.ok(!ans.includes('secret'),ans);
console.log('intent ok');
// --- sync: naya data -> portal bane; dobara wahi -> duplicate nahi;
//     existing portal camera details mehfooz, sirf missing bhare ---
const store={};
const sb2={console,setTimeout,clearTimeout,setInterval,clearInterval,Promise,JSON,Math,Date,RegExp,String,Number,Array,Object,
 navigator:{},location:{protocol:'https:'},
 localStorage:{getItem:k=>store[k]||null,setItem:(k,v)=>{store[k]=v;},removeItem:k=>{delete store[k];}}};
sb2.window=sb2;sb2.self=sb2;
const els2={};
sb2.document={getElementById:id=>els2[id]||(els2[id]=mkEl()),querySelectorAll:()=>[],querySelector:()=>null,
 createElement:()=>mkEl(),addEventListener(){},readyState:'complete',body:mkEl(),documentElement:mkEl()};
vm.createContext(sb2);
vm.runInContext(fs.readFileSync('nvr_compare.js','utf8'),sb2);
const P=sb2.AinViewNvrCompare;
assert.ok(P&&P.createSitesFromVault,'portal api');
let r1=P.createSitesFromVault(vault);
assert.equal(r1.created.length,2,'naya data: 2 portal sites bani');
let sites=JSON.parse(store['ainview_nvr_sites_v1']);
assert.ok(sites['Dar Al Buteen 1']&&sites['Dar Al Buteen 1'].collectPending===true);
assert.ok(!JSON.stringify(sites).includes('secret'),'portal record mein password nahi');
// dobara wahi data: duplicate nahi, update bhi nahi
let r2=P.createSitesFromVault(vault);
assert.equal(r2.created.length,0);assert.equal(r2.updated.length,0);
assert.equal(Object.keys(JSON.parse(store['ainview_nvr_sites_v1'])).length,2);
// existing portal camera details (Collect) mehfooz + naya vault device jud jaye
sites=JSON.parse(store['ainview_nvr_sites_v1']);
sites['Dar Al Buteen 1'].entries=[{nvr:'NVR 1',channel:'1',status:'Live',ip:'10.0.0.5',name:'Gate',model:'M1',serial:'SER1'}];
sites['Dar Al Buteen 1'].collectPending=false;
sites['Dar Al Buteen 1'].location='Deira';
store['ainview_nvr_sites_v1']=JSON.stringify(sites);
let r3=P.createSitesFromVault(vault.concat([
 {site:'Dar Al Buteen 1',location:'Dubai',deviceType:'NVR',deviceName:'Main NVR',ip:'10.0.0.2',username:'admin',password:'secret9'}]));
assert.equal(r3.created.length,0);
assert.ok(r3.updated.includes('Dar Al Buteen 1'),'missing device update hua');
sites=JSON.parse(store['ainview_nvr_sites_v1']);
assert.equal(sites['Dar Al Buteen 1'].entries.length,1,'camera details mehfooz');
assert.equal(sites['Dar Al Buteen 1'].entries[0].serial,'SER1');
assert.equal(sites['Dar Al Buteen 1'].location,'Deira','existing location overwrite nahi');
assert.equal(sites['Dar Al Buteen 1'].vaultDevices.length,2);
assert.ok(!JSON.stringify(sites).includes('secret9'));
console.log('sync ok');

// --- chat data parse + add jawab ---
let d=T.parseSiteData('ye data vault mein add kar do: site Dar Al Buteen 1, IP 192.168.1.10, username admin, password abc123');
assert.ok(d&&d.site==='Dar Al Buteen 1'&&d.ip==='192.168.1.10'&&d.username==='admin'&&d.password==='abc123',JSON.stringify(d));
assert.equal(T.isSiteDataAdd('ye data vault mein add kar do: site X, IP 1.2.3.4, username admin','ye data vault mein add kar do site x ip username admin'),true);
assert.equal(T.isSiteDataAdd('dar al buteen ka password batao','dar al buteen ka password batao'),false);

"""
n = subprocess.run(['node', '-e', js], cwd=ROOT, capture_output=True, text=True)
print(n.stdout, n.stderr)
assert n.returncode == 0

# all three embedded copies carry the fix; menu-only button; version bump local
for f in ("assistant.js", "net_tools.py",
          "android/app/src/main/java/com/netvora/app/AssistantFeatures.java"):
    t = (ROOT / f).read_text()
    assert "isVaultPortalCommand" in t and "vaultToPortal" in t, f
for f in ("nvr_compare.js", "net_tools.py",
          "android/app/src/main/java/com/netvora/app/NvrCompareFeatures.java"):
    t = (ROOT / f).read_text()
    assert "createSitesFromVault" in t and "Create from Site Vault" in t, f
    assert "collectPending" in t, f
app = (ROOT / "app.py").read_text()
assert 'VERSION = "1.5.12.49"' in app and "VERSION_CODE = 311" in app
assert "versionCode 311" in (ROOT / "android/app/build.gradle").read_text()
# version.json release pointer NOT changed before approval
vj = json.loads((ROOT / "version.json").read_text())
assert vj["version"] == "1.5.12.49" and vj["version_code"] == 311, vj
vault_js = (ROOT / "site_vault.js").read_text()
for needle in ("syncPortalFromVault", "addEntries", "ensureSiteEntry",
               "renameSiteEntries", "Site Portal synced"):
    assert needle in vault_js, needle
for f in ("app.py", "android/app/src/main/java/com/netvora/app/MainActivity.java"):
    assert "syncPortalFromVault" in (ROOT / f).read_text(), f
print("PASS test_v35_vault_portal")
