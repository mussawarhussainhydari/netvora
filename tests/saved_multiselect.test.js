const fs=require('fs'),assert=require('assert');
const app=fs.readFileSync(__dirname+'/../app.py','utf8');
const java=fs.readFileSync(__dirname+'/../android/app/src/main/java/com/netvora/app/MainActivity.java','utf8');
// dono platform par feature maujood
for(const n of ['savedSelBar','toggleSavedSel','selectAllSaved','clearSavedSel','copySelectedIps',
  'exportSelectedCsv','deleteSelectedSaved','openSelectedIps','selected</b>','Select All ('])
  {assert(app.includes(n),'app.py missing '+n);assert(java.includes(n),'MainActivity missing '+n);}
assert(app.includes('/api/devices/delete')&&app.includes('selected device(s) from Saved Devices'),'delete endpoint/confirm missing');
assert(app.includes('Shift+click = range select'));
// laptop selection logic asal code se chala kar
let alerts=[],opened=[];
global.window=global;global.alert=m=>alerts.push(m);
global.document={createElement:()=>({style:{},click(){},remove(){},select(){}}),body:{appendChild(){}},execCommand(){return true}};
global.navigator={};global.URL={createObjectURL:()=>'blob:x',revokeObjectURL(){}};
global.Blob=function(){};global.fetch=(u,o)=>{opened.push([u,o]);return Promise.resolve({ok:true});};
global.localStorage={setItem(){},getItem:()=>'[]'};
global.esc=v=>String(v==null?'':v);
global.deviceLabel=d=>d.name||d.ip;global.modelFromSerial=(s,m)=>m||'';
let renders=0;global.renderSaved=()=>{renders++};global.render=()=>{};
const seg=app.slice(app.indexOf('/*SAVED_SELECT_START*/'),app.indexOf('/*SAVED_SELECT_END*/'));
eval(seg.replace('function renderSaved','function _unused'));
window.SAVED=[];for(let i=0;i<16;i++)window.SAVED.push({ip:'192.168.1.'+(101+i),name:'Cam '+(i+1),type:i<10?'Camera':'NVR',brand:'Hikvision',model:'DS-2CD',status:'Online'});
window.SAVED_FILTERED=window.SAVED.slice(0,10); // Camera filter laga hua
toggleSavedSel('192.168.1.101',{},0);
toggleSavedSel('192.168.1.104',{shiftKey:true},3); // shift range 0..3
assert.strictEqual(savedSelCount(),4,'shift range select');
selectAllSaved(); // sirf filtered 10
assert.strictEqual(savedSelCount(),10,'select all filtered only');
let bar=savedSelToolbar(window.SAVED_FILTERED);
assert(bar.includes('10 selected')&&bar.includes('Delete Selected')&&bar.includes('Export CSV'),bar);
let csv=savedCsv(selectedSaved());
assert(csv.startsWith('IP,Name,Type')&&csv.split('\n').length===11,'csv rows');
copySelectedIps();assert(alerts.some(a=>a.includes('10 IP(s) copied')),alerts.join());
clearSavedSel();assert.strictEqual(savedSelCount(),0);
toggleSavedSel('192.168.1.101',{},0);toggleSavedSel('192.168.1.102',{},1);
global.confirm=()=>false;
deleteSelectedSaved().then(async()=>{
  assert.strictEqual(window.SAVED.length,16,'confirm ke baghair delete nahi');
  global.confirm=()=>true;
  await deleteSelectedSaved();
  assert.strictEqual(window.SAVED.length,14,'confirm ke baad 2 delete');
  assert(opened.some(([u,o])=>u==='/api/devices/delete'&&JSON.parse(o.body).confirm===true),'backend delete confirm');
  console.log('saved_multiselect.test.js PASS');
}).catch(e=>{console.error(e);process.exit(1);});
