const fs=require('fs');let JSDOM;try{({JSDOM}=require('jsdom'))}catch(e){console.log('SKIP jsdom not installed');process.exit(0)}
(async()=>{const t0=Date.now();const html=await(await fetch('http://127.0.0.1:8765/')).text();console.log('page fetch ms',Date.now()-t0,'bytes',html.length);
const dom=new JSDOM(html,{url:'http://127.0.0.1:8765/',runScripts:'dangerously',pretendToBeVisual:true,resources:'usable',beforeParse(w){w.fetch=(u,o)=>fetch(new URL(u,'http://127.0.0.1:8765/'),o);w.scrollTo=()=>{}}});const w=dom.window,d=w.document;await new Promise(r=>setTimeout(r,800));
const ids=['home','scanTab','savedTab','nvrTab','resetTab','vaultTab','siteTab','batchTab','calcTab','updateTab'];for(const id of ids){const s=Date.now();w.tab(id);const vis=[...d.querySelectorAll('section.tab')].filter(x=>x.style.display!=='none').map(x=>x.id);console.log('tab',id,Date.now()-s,'ms visible',vis.join(','));if(vis.length!==1||vis[0]!==id)throw new Error('tab mismatch '+id+' '+vis)}
w.tab('scanTab');w.DEV=Array.from({length:82},(_,i)=>({ip:'192.168.1.'+(10+i),type:i%10?'IPC':'NVR',hostname:'cam'+i,model:i%2?'42586':'148023',serial:(i%2?'DS-2CD1321G0E-I':'DS-7732NI-K4')+'20240101AA'+i,mac:'AA:BB:CC:00:00:'+String(i).padStart(2,'0'),ports:[80,554,8000],status:'online',firmware:'V5.7'}));w.FREE=Array.from({length:174},(_,i)=>'192.168.1.'+(100+i));let s=Date.now();w.render();console.log('render 82 cards ms',Date.now()-s,'cards',d.querySelectorAll('.device-card').length,'saveBtns',d.querySelectorAll('.savebtn').length);if(!d.body.textContent.includes('DS-7732NI-K4'))throw new Error('model parse');
s=Date.now();await w.saveDevice(0,'scan',d.querySelector('.savebtn'));console.log('save ms',Date.now()-s,'savedCount',w.SAVED.length);await w.saveDevice(0,'scan',null);console.log('duplicate prevented count',w.SAVED.length);
d.getElementById('search').value='DS-7732';s=Date.now();w.render();console.log('search ms',Date.now()-s,'cards',d.querySelectorAll('#scanOut .device-card').length);d.getElementById('search').value='';w.render();
for(const fn of ['calc','calcBandwidth','calcDisk','calcFocal','calcNvrChannel','calcPoe','batch','validateResetRequest','nvrApplyAll','checkUpdate','exportDevicesCsv','compareSnapshots','pingTool','traceTool','wolTool','exportVault','importVaultFile']){console.log('fn',fn,typeof w[fn])}
try{w.calc()}catch(e){console.log('calc err',e.message)} try{w.batch()}catch(e){console.log('batch err',e.message)} console.log('scanTools inside scanTab',!!d.querySelector('#scanTab #netvoraScanTools, #scanTab .card'));  w.tab("vaultTab"); await new Promise(r=>setTimeout(r,300));
  if (d.getElementById("nvNewPin")) { d.getElementById("nvNewPin").value = "1234"; d.getElementById("nvNewPin2").value = "1234"; await w.NetvoraVaultUI.setPin(); await new Promise(r=>setTimeout(r,300)); }
  const importFile = d.getElementById("nvImportFile");
  if (!importFile || !/\.xlsx/.test(importFile.getAttribute("accept") || "")) throw new Error("vault import does not accept xlsx");
  if (typeof w.NetvoraVault.parseXlsx !== "function") throw new Error("parseXlsx missing");
  d.getElementById("nvPaste").value = "Alpha Mall Uname : admin Pwd - FakePass1 IP - 10.10.1.10 Beta Tower Uname - admin Pwd - FakePass2 Cam pwd - camA/camB IP - 10.10.2.10 Alpha Mall NVR 1 Uname : operator Pwd - FakePass3 IP - 10.10.1.11";
  w.NetvoraVaultUI.importPaste(); await new Promise(r=>setTimeout(r,200));
  const previewText = d.getElementById("nvPreview").textContent;
  if (!/Alpha Mall/.test(previewText) || !/2 entries/.test(previewText) || !/Beta Tower/.test(previewText)) throw new Error("grouped preview missing: " + previewText);
  w.NetvoraVaultUI.previewSearch("Beta"); await new Promise(r=>setTimeout(r,100));
  if (/Alpha Mall/.test(d.getElementById("nvPreviewList").textContent)) throw new Error("preview search did not filter");
  w.NetvoraVaultUI.previewSelectAll(false);
  if (!/2 selected/.test(d.getElementById("nvPreviewCount").textContent)) throw new Error("preview unselect visible failed");
  w.NetvoraVaultUI.previewSearch(""); w.NetvoraVaultUI.previewSelectAll(true);
  if (!/3 selected/.test(d.getElementById("nvPreviewCount").textContent)) throw new Error("preview select all failed");
  console.log('ONLINE UI OK total ms',Date.now()-t0);})().catch(e=>{console.error(e);process.exit(1)});
