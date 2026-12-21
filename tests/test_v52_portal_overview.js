/* .52 Site Portal overview (Dahua-style): recorder donut counts,
   IDF/switch totals, port-size quantities, camera->IDF assignment. */
const assert=require('assert');
const api=require(__dirname+'/../nvr_compare.js');
// Large-site sample: 512ch recorder, 231 added, 204 online, 27 offline, 281 idle
const entries=[];
for(let i=1;i<=231;i++)entries.push({nvr:'NVR 1',channel:String(i),
  name:'R1-C'+i+'-CAM',ip:'192.168.3.'+(i%250+1),model:'IPC',serial:'S'+i,
  status:i<=204?'Live':'Offline',capacity:512,
  idf:i<=96?'IDF-1':(i<=160?'IDF-2':'')});
const lay=api.entriesLayout(entries);
assert.deepStrictEqual([lay.total.capacity,lay.total.added,lay.total.live,
  lay.total.offline,lay.total.empty],[512,231,204,27,281],'famco counts');
assert.strictEqual(api.recorderLabel('NVR 1'),'Recorder 1');
const donut=api.donutSvg(204,27,281,512);
assert(donut.includes('>512</text>')&&donut.includes('#16a34a')&&
  donut.includes('#dc2626')&&donut.includes('#9ca3af'),'donut segments');
const rec={entries:entries,idfs:[
  {name:'IDF-1',location:'GF electrical room',switchModel:'DS-3E1526P-SI',
   switchIp:'192.168.3.10',ports:'24-port',switchQty:3},
  {name:'IDF-2',location:'1F telephone room',switchModel:'PoE switch',
   ports:'16-port',switchQty:2},
  {name:'IDF-3',location:'Roof',switchModel:'',ports:''}]};
const st=api.idfStats(rec);
assert.strictEqual(st.totalIdf,3);
assert.strictEqual(st.totalSwitches,5,'3+2 switches');
assert.deepStrictEqual(st.portSizes,{24:3,16:2});
assert.strictEqual(api.portSizesText(st),'16-port x2 \u2022 24-port x3');
assert.strictEqual(st.perIdf[0].cameras,96);
assert.strictEqual(st.perIdf[1].cameras,64);
assert.strictEqual(st.perIdf[2].cameras,0);
assert.strictEqual(st.assigned,160);
assert.strictEqual(st.unassigned,71,'honest unassigned');
assert.strictEqual(st.unknownSwitch,1);
// qty/port parsing from free text
assert.strictEqual(api.idfSwitchQty({ports:'24-port x3'}),3);
assert.strictEqual(api.idfPortSize({ports:'24 PoE, 2 uplink'}),24);
assert.strictEqual(api.idfSwitchQty({name:'IDF-9',location:'GF'}),0,'no switch = unknown, not invented');
// import keeps idf + capacity columns
const rows=[['No','Status','IP','Name','Model','Serial Number','IDF','Capacity'],
  ['1','Live','192.168.3.5','Gate','IPC','S1','IDF-1','512']];
const imp=api.rowsToEntries(rows,'NVR 1');
assert.strictEqual(imp[0].idf,'IDF-1');assert.strictEqual(imp[0].capacity,512);
// MQB4 regression counts still hold via layout
const mqb=[];for(let i=1;i<=32;i++)mqb.push({nvr:'NVR 1',channel:'D'+i,status:'Live',ip:'192.168.2.'+i,name:'C'+i});
for(let i=1;i<=30;i++)mqb.push({nvr:'NVR 2',channel:'D'+i,status:i===2?'Offline':'Live',ip:'192.168.2.'+(100+i),name:'C'+i});
const ml=api.entriesLayout(mqb).total;
assert.deepStrictEqual([ml.capacity,ml.added,ml.live,ml.offline,ml.empty],[64,62,61,1,2]);
console.log('PASS test_v52_portal_overview');
// IDF donut: centre total IDF, assigned green / unassigned grey; details hidden until View
const idfDonut=api.idfDonutSvg(st);
assert(idfDonut.includes('>3</text>')&&idfDonut.includes('#16a34a')&&idfDonut.includes('#9ca3af'),'idf donut');
const src=require('fs').readFileSync(__dirname+'/../nvr_compare.js','utf8');
assert(src.includes('id="nvcIdfView"')&&src.includes('portalIdfSectionOpen=false'),'idf view toggle, hidden upfront');
assert(src.includes("if(!showDetails)return h;"),'idf details not rendered upfront');
console.log('PASS idf donut + view-hidden');
// switch port mapping: import Port column, MAC-table match, per-port list
const imp2=api.rowsToEntries([['No','Status','IP','Name','Model','Serial','MAC','IDF','Switch','Switch Port'],
 ['1','Live','192.168.3.5','Gate','IPC','S1','AA:BB:CC:DD:EE:01','IDF-1','SW1','12']],'NVR 1');
assert.strictEqual(imp2[0].switchName,'SW1');assert.strictEqual(imp2[0].switchPort,'12');
const cams=[{nvr:'NVR 1',channel:'1',status:'Live',mac:'aa-bb-cc-dd-ee-01',idf:''},
 {nvr:'NVR 1',channel:'2',status:'Live',mac:'AA:BB:CC:DD:EE:02',idf:'IDF-1',switchPort:'3'}];
assert.strictEqual(api.applyMacTable(cams,[{mac:'AABBCCDDEE01',port:'Gi1/0/12'}],'SW1','IDF-1'),1);
assert.strictEqual(cams[0].switchPort,'Gi1/0/12');assert.strictEqual(cams[0].switchName,'SW1');
assert.strictEqual(cams[0].idf,'IDF-1');assert.strictEqual(cams[1].switchPort,'3','unmatched untouched');
const pst=api.idfStats({entries:cams,idfs:[{name:'IDF-1',location:'GF',ports:'24-port'}]});
assert.strictEqual(pst.perIdf[0].portList.length,2,'per-port list');
console.log('PASS switch port mapping');
// Section title: Site Portal pages must not say NVR Compare
assert(src.includes('id="nvcSectionTitle"'),'section title id');
assert(src.includes("portalPage?'Site Portal':'NVR Compare'"),'dynamic section title');
assert(src.includes("state.page==='sitedetail'"),'site detail is portal page');
console.log('PASS section title Site Portal vs NVR Compare');
