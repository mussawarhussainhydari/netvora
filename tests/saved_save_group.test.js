const fs=require('fs'),assert=require('assert');
const app=fs.readFileSync(__dirname+'/../app.py','utf8');
const java=fs.readFileSync(__dirname+'/../android/app/src/main/java/com/netvora/app/MainActivity.java','utf8');
for(const n of ['Save Selected','saveSelectedBtn','openSaveSelected','confirmSaveSelected','saveGroupNamed',
  'savedGroupName','savedGroupFilter','savedGroupsBar','openSavedGroup','saveSelPanel','Site / group name',
  'scanSelBox','toggleScanSel','confirmSaveScanSelected','device(s) saved in'])
  {assert(app.includes(n),'app.py missing '+n);assert(java.includes(n),'MainActivity missing '+n);}
assert(app.includes('"/api/groups"')&&app.includes('device_groups'),'groups backend missing');
assert(app.includes('ainview_saved_groups')&&java.includes('ainview_saved_groups'),'groups persistence missing');
// laptop logic asal code se
let alerts=[],calls=[];
global.window=global;global.alert=m=>alerts.push(m);
global.document={createElement:()=>({style:{},click(){},remove(){},select(){}}),body:{appendChild(){}},execCommand(){return true},
  getElementById:id=>id==='savedGroupName'?{value:'Dar Al Buteen',focus(){}}:id==='scanGroupName'?{value:'Scan Site',focus(){}}:null};
global.navigator={};global.URL={createObjectURL:()=>'blob:x',revokeObjectURL(){}};
global.Blob=function(){};global.confirm=()=>true;
let store={};global.localStorage={setItem(k,v){store[k]=v},getItem(k){return store[k]||null}};
global.fetch=(u,o)=>{calls.push([u,JSON.parse(o.body)]);return Promise.resolve({ok:true,json:()=>Promise.resolve({ok:true,name:JSON.parse(o.body).name,ips:JSON.parse(o.body).devices.map(d=>d.ip)})})};
global.esc=v=>String(v==null?'':v).replace(/"/g,'&quot;');
global.deviceLabel=d=>d.name||d.ip;global.modelFromSerial=(s,m)=>m||'';
let renders=0;global.renderSaved=()=>{renders++};global.render=()=>{};
const seg=app.slice(app.indexOf('/*SAVED_SELECT_START*/'),app.indexOf('/*SAVED_SELECT_END*/'));
eval(seg);
const scanSeg=app.slice(app.indexOf('window.SCAN_SEL='),app.indexOf('function deviceCard'));
eval(scanSeg);
window.SAVED=[];for(let i=0;i<16;i++)window.SAVED.push({ip:'192.168.1.'+(101+i),name:'Cam '+(i+1),type:i<10?'Camera':'NVR',brand:'Hikvision',status:'Online'});
window.SAVED_FILTERED=window.SAVED.slice();
// select se pehle Save button nahi, select ke baad foran aata hai
let bar0=savedSelToolbar(window.SAVED_FILTERED);
assert(!bar0.includes('Save Selected'),'Save button select se pehle nahi hona chahiye');
toggleSavedSel('192.168.1.101',{},0);toggleSavedSel('192.168.1.102',{},1);toggleSavedSel('192.168.1.103',{},2);
let bar=savedSelToolbar(window.SAVED_FILTERED);
assert(bar.includes('3 selected')&&bar.includes('💾 Save Selected')&&bar.includes('saveSelectedBtn'),bar);
openSaveSelected();
bar=savedSelToolbar(window.SAVED_FILTERED);
assert(bar.includes('saveSelPanel')&&bar.includes('savedGroupName')&&bar.includes('>Save</button>'),bar);
(async()=>{
  await confirmSaveSelected();
  assert(calls.some(([u,b])=>u==='/api/groups'&&b.name==='Dar Al Buteen'&&b.devices.length===3),'backend group save');
  assert.strictEqual(window.SAVED_GROUPS.length,1);assert.strictEqual(window.SAVED_GROUPS[0].ips.length,3);
  assert(window.SAVED_SAVE_MSG.includes('3 device')&&window.SAVED_SAVE_MSG.includes('Dar Al Buteen'),window.SAVED_SAVE_MSG);
  assert(JSON.parse(store['ainview_saved_groups'])[0].name==='Dar Al Buteen','local persist');
  bar=savedSelToolbar(window.SAVED_FILTERED);
  assert(bar.includes('savedSaveMsg')&&bar.includes('device(s) saved in'),bar);
  let gbar=savedGroupsBar();
  assert(gbar.includes('Dar Al Buteen (3)')&&gbar.includes('openSavedGroup(0)'),gbar);
  // group dobara kholo: selection wapas
  clearSavedSel();assert.strictEqual(savedSelCount(),0);
  openSavedGroup(0);assert.strictEqual(savedSelCount(),3,'group reopen selects devices');
  // scan selection save: naye device bhi Saved mein aa jayen
  global.DEV=[{ip:'10.0.0.5',name:'ScanCam',type:'Camera'},{ip:'10.0.0.6',name:'ScanNVR',type:'NVR'}];
  window.SCAN_SEL={'10.0.0.5':1,'10.0.0.6':1};
  await confirmSaveScanSelected();
  assert(calls.some(([u,b])=>u==='/api/groups'&&b.name==='Scan Site'&&b.devices.length===2),'scan group save');
  assert(window.SAVED.some(d=>d.ip==='10.0.0.5'),'scan device saved mein aya');
  assert.strictEqual(window.SAVED_GROUPS.length,2);
  console.log('saved_save_group.test.js PASS');
})().catch(e=>{console.error(e);process.exit(1);});
