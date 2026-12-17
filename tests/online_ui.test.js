const fs=require('fs');let JSDOM;try{({JSDOM}=require('jsdom'))}catch(e){console.log('SKIP jsdom not installed');process.exit(0)}
(async()=>{const t0=Date.now();const html=await(await fetch('http://127.0.0.1:8765/')).text();console.log('page fetch ms',Date.now()-t0,'bytes',html.length);
const dom=new JSDOM(html,{url:'http://127.0.0.1:8765/',runScripts:'dangerously',pretendToBeVisual:true,resources:'usable',beforeParse(w){w.fetch=(u,o)=>fetch(new URL(u,'http://127.0.0.1:8765/'),o);w.scrollTo=()=>{}}});const w=dom.window,d=w.document;await new Promise(r=>setTimeout(r,800));
const ids=['home','scanTab','savedTab','nvrTab','resetTab','vaultTab','siteTab','batchTab','calcTab','updateTab'];for(const id of ids){const s=Date.now();w.tab(id);const vis=[...d.querySelectorAll('section.tab')].filter(x=>x.style.display!=='none').map(x=>x.id);console.log('tab',id,Date.now()-s,'ms visible',vis.join(','));if(vis.length!==1||vis[0]!==id)throw new Error('tab mismatch '+id+' '+vis)}
w.tab('scanTab');
for(let i=0;i<82;i++){w.addScanResult('192.168.1.'+(10+i),'80,554,8000','cam'+i,'AA:BB:CC:00:00:'+String(i).padStart(2,'0'));}
let s=Date.now();w.render();console.log('render table ms',Date.now()-s,'rows',d.querySelectorAll('#nvScanTable tbody tr').length);
if(d.querySelectorAll('#nvScanTable tbody tr').length<82)throw new Error('scanner table rows missing');
if(!d.getElementById('nvScanTable').textContent.includes('192.168.1.10'))throw new Error('scanner table IP missing');
// save-then-search round trip
const saveBtn=d.querySelector('#nvScanTable [data-save]:not([disabled])');if(!saveBtn)throw new Error('no Save button in scanner table');
saveBtn.click();await new Promise(r=>setTimeout(r,600));
w.tab('savedTab');await new Promise(r=>setTimeout(r,600));
const savedText=d.getElementById('savedOut').textContent;console.log('savedOut:',savedText.slice(0,200));
if(!savedText.includes('192.168.1.'))throw new Error('saved device not found after save');
d.getElementById('savedSearch').value='192.168.1.10';w.renderSaved();
if(!d.getElementById('savedOut').textContent.includes('192.168.1.10'))throw new Error('saved search by IP failed');
d.getElementById('savedSearch').value='';w.renderSaved();
w.tab('scanTab');
d.getElementById('nvSearch').value='cam1';d.getElementById('nvSearch').dispatchEvent(new w.Event('input',{bubbles:true}));
console.log('scanner search rows',d.querySelectorAll('#nvScanTable tbody tr').length);
d.getElementById('nvSearch').value='';d.getElementById('nvSearch').dispatchEvent(new w.Event('input',{bubbles:true}));
for(const fn of ['calc','calcBandwidth','calcDisk','calcFocal','calcNvrChannel','calcPoe','batch','validateResetRequest','nvrApplyAll','checkUpdate','exportDevicesCsv','compareSnapshots','pingTool','traceTool','wolTool','exportVault','importVaultFile']){console.log('fn',fn,typeof w[fn])}
try{w.calc()}catch(e){console.log('calc err',e.message)} try{w.batch()}catch(e){console.log('batch err',e.message)} console.log('scanTools inside scanTab',!!d.querySelector('#scanTab #netvoraScanTools, #scanTab .card'));  w.tab("vaultTab"); await new Promise(r=>setTimeout(r,300));
  if (d.getElementById("nvNewPin")) { d.getElementById("nvNewPin").value = "1234"; d.getElementById("nvNewPin2").value = "1234"; await w.NetvoraVaultUI.setPin(); await new Promise(r=>setTimeout(r,300)); }
  const importFile = d.getElementById("nvImportFile");
  if (!importFile || !/\.xlsx/.test(importFile.getAttribute("accept") || "")) throw new Error("vault import does not accept xlsx");
  if (typeof w.NetvoraVault.parseXlsx !== "function") throw new Error("parseXlsx missing");
  d.getElementById("nvPaste").value = "Alpha Mall Uname : admin Pwd - FakePass1 IP - 10.10.1.10 Beta Tower Uname - admin Pwd - FakePass2 Cam pwd - camA/camB IP - 10.10.2.10 Alpha Mall NVR 1 Uname : operator Pwd - FakePass3 IP - 10.10.1.11";
  w.NetvoraVaultUI.importPaste(); await new Promise(r=>setTimeout(r,200));
  const previewText = d.getElementById("nvPreview").textContent + ' ' + [...d.querySelectorAll('#nvPreview input')].map(i=>i.value).join(' ');
  if (!/Alpha Mall/.test(previewText) || !/3 entries/.test(previewText) || !/Beta Tower/.test(previewText)) throw new Error("grouped preview missing: " + previewText);
  w.NetvoraVaultUI.previewSearch("Beta"); await new Promise(r=>setTimeout(r,100));
  if (/Alpha Mall/.test(d.getElementById("nvPreviewList").textContent + [...d.querySelectorAll('#nvPreviewList input')].map(i=>i.value).join(' '))) throw new Error("preview search did not filter");
  w.NetvoraVaultUI.previewSelectAll(false);
  if (!/2 selected/.test(d.getElementById("nvPreviewCount").textContent)) throw new Error("preview unselect visible failed");
  w.NetvoraVaultUI.previewSearch(""); w.NetvoraVaultUI.previewSelectAll(true);
  if (!/3 selected/.test(d.getElementById("nvPreviewCount").textContent)) throw new Error("preview select all failed");
  console.log('ONLINE UI OK total ms',Date.now()-t0);})().catch(e=>{console.error(e);process.exit(1)});
