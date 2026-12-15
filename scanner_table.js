/* Netvora scanner table v1.5.12.6: unified online-device table.
   Root-cause fix: scan() stored results in lexical let DEV, while the
   late render() override read window.DEV (never set) -> always 0/0.
   This module owns the table, syncs DEV/window.DEV/window.SCAN, merges
   IP-scan + SADP + ONVIF (dedupe IP/MAC/serial), parses real model from
   serial, auto-detects the DHCP network, one range area + one Scan
   button, brand tabs with counts, live search inside the brand. */
(function(){
'use strict';
function s(v){return v==null?'':String(v).trim();}
function esc(v){return s(v).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');}
function modelFromSerial(serial,model){
var m=s(model),ser=s(serial).toUpperCase();
if(m&&!/^[0-9]+$/.test(m))return m;
var p=ser.match(/(DS-[A-Z0-9]+(?:-[A-Z][0-9]*)?|IPC-[A-Z0-9-]+|DH-[A-Z0-9-]+|NVR[0-9]+[A-Z0-9-]*|XVR[0-9]+[A-Z0-9-]*|IPC[0-9]+[A-Z0-9-]*|UVC-[A-Z0-9-]+)/);
if(p)return p[1].replace(/-+$/,'');
return m;
}
function portsOf(d){var p=d.ports||d.open_ports||d.openPorts||'';if(Array.isArray(p))return p.map(Number).filter(Boolean);return s(p).split(/[^0-9]+/).map(Number).filter(Boolean);}
var OUI={hikvision:['44:19:b6','c0:56:e3','4c:bd:8f','a4:14:37','bc:ad:28','e0:ca:3c','f8:4d:fc','54:c4:15','d4:e8:53','24:28:fd'],dahua:['3c:ef:8c','a0:bd:1d','4c:11:bf','e0:50:8b','90:02:a9','b4:4c:3b'],unv:['6c:f1:7e','48:ea:63','e4:24:6c'],zk:['00:17:61']};
function brandOf(d){
var t=(s(d.brand)+' '+s(d.vendor)+' '+s(d.source)+' '+s(d.model)+' '+s(d.serial)+' '+s(d.hostname||d.name)+' '+s(d.type)).toLowerCase();
var mac=s(d.mac).toLowerCase().replace(/-/g,':'),ports=portsOf(d);
if(/hikvision|sadp|ds-|ids-|cs-/.test(t))return 'Hikvision';
if(/dahua|dh-|ipc-h|nvr[0-9]|xvr[0-9]/.test(t)||ports.indexOf(37777)>=0)return 'Dahua';
if(/uniview|unv|uvc-|ipc[0-9]{3}/.test(t))return 'UNV';
if(/zkteco|zk|4370/.test(t)||ports.indexOf(4370)>=0)return 'ZK';
for(var b in OUI){for(var i=0;i<OUI[b].length;i++){if(mac.indexOf(OUI[b][i])===0)return b==='unv'?'UNV':(b==='zk'?'ZK':b.charAt(0).toUpperCase()+b.slice(1));}}
return 'Other';
}
function norm(d,source){
if(!d||typeof d!=='object')return null;
var ip=s(d.ip||d.ipv4||d.address||d.host);if(!ip)return null;
var o={ip:ip,type:s(d.type||d.kind||d.device_type),hostname:s(d.hostname||d.name||d.host_name),model:'',serial:s(d.serial||d.serial_number||d.sn),mac:s(d.mac||d.mac_address),ports:portsOf(d),status:s(d.status)||'Online',source:s(d.source)||source||'scan',brand:s(d.brand||d.vendor)};
o.model=modelFromSerial(o.serial,d.model||d.device_model);
if(!o.type)o.type=/nvr|dvr|xvr/i.test(o.model+' '+o.hostname)?'NVR/DVR':(/cam|ipc|ds-2/i.test(o.model+' '+o.hostname)?'Camera':'Device');
o.brand=brandOf(o);return o;
}
function keyOf(d){return [s(d.ip),s(d.mac).toLowerCase(),s(d.serial).toUpperCase()];}
function ipNum(ip){return s(ip).split('.').reduce(function(n,p){return n*256+(parseInt(p,10)||0);},0);}
function ipStr(n){return [24,16,8,0].map(function(sh){return Math.floor(n/Math.pow(2,sh))%256;}).join('.');}
function mergeDevices(lists){
var out=[],seen={};
(lists||[]).forEach(function(list){(list||[]).forEach(function(raw){
var d=norm(raw,raw&&raw.source);if(!d)return;
var keys=keyOf(d),hit=null;
for(var i=0;i<keys.length;i++){if(keys[i]&&seen[keys[i]]){hit=seen[keys[i]];break;}}
if(!hit){out.push(d);hit=d;}else{
['type','hostname','model','serial','mac','status'].forEach(function(f){if(!hit[f]||/^[0-9]+$/.test(hit[f]))hit[f]=d[f]||hit[f];});
d.ports.forEach(function(p){if(hit.ports.indexOf(p)<0)hit.ports.push(p);});
if(d.mac)hit.mac=d.mac;if(hit.source.indexOf(d.source)<0)hit.source+='+'+d.source;
hit.model=modelFromSerial(hit.serial,hit.model);hit.brand=brandOf(hit);
}
keyOf(hit).forEach(function(k){if(k)seen[k]=hit;});
});});
out.sort(function(a,b){return ipNum(a.ip)-ipNum(b.ip);});return out;
}
function networkRange(ip,prefix){
var p=(prefix==null||prefix==='')?24:parseInt(prefix,10);if(isNaN(p)||p<8||p>30)p=24;
var n=ipNum(ip),mask=4294967296-Math.pow(2,32-p),net=Math.floor(n/Math.pow(2,32-p))*Math.pow(2,32-p);
var size=Math.pow(2,32-p),start=net+1,end=net+size-2;
if(size>1024){var base=Math.floor(n/256)*256;start=base+1;end=base+254;}
return {ip:ip,prefix:p,mask:ipStr(mask),network:ipStr(net)+'/'+p,gateway:ipStr(net+1),start:ipStr(start),end:ipStr(end)};
}
function filterDevices(list,brand,query){
var q=s(query).toLowerCase();
return (list||[]).filter(function(d){
if(brand&&brand!=='All'&&d.brand!==brand)return false;
if(!q)return true;
var hay=[d.ip,d.type,d.hostname,d.model,d.serial,d.mac,d.brand,d.ports.join(','),d.status].join(' ').toLowerCase();
return q.split(/ +/).every(function(w){return hay.indexOf(w)>=0;});
});
}
var api={modelFromSerial:modelFromSerial,brandOf:brandOf,mergeDevices:mergeDevices,networkRange:networkRange,filterDevices:filterDevices,norm:norm};
if(typeof module!=='undefined'&&module.exports){module.exports=api;return;}
if(typeof document==='undefined')return;
var BRANDS=['All','Hikvision','Dahua','UNV','ZK','Other'];
var state={devices:[],brand:'All',query:'',sortKey:'ip',sortDir:1,free:[],nets:[],scanning:false};
window.__netvoraScanner=state;window.__netvoraScannerApi=api;
function $(id){return document.getElementById(id);}
function syncGlobals(){window.DEV=state.devices;window.SCAN=state.devices;window.FREE=state.free;try{DEV=state.devices;}catch(e){}try{FREE=state.free;}catch(e){}}
function savedSet(){var set={};try{(window.SAVED||[]).forEach(function(d){if(d&&d.ip)set[d.ip]=1;});}catch(e){}try{JSON.parse(localStorage.getItem('netvoraSavedIps')||'[]').forEach(function(ip){set[ip]=1;});}catch(e){}return set;}
function counts(){var c={All:state.devices.length};BRANDS.slice(1).forEach(function(b){c[b]=0;});state.devices.forEach(function(d){c[d.brand]=(c[d.brand]||0)+1;});return c;}
function renderTable(){
var host=$('nvScanTable');if(!host)return;
var c=counts(),tabs=$('nvBrandTabs');
if(tabs)tabs.innerHTML=BRANDS.map(function(b){var label=b==='All'?'All / Total IP Scan':(b==='UNV'?'UNV (Uniview)':(b==='ZK'?'ZK / ZKTeco':(b==='Other'?'Other / Unknown':b)));return '<button type="button" data-brand="'+b+'" style="padding:7px 12px;border-radius:8px;border:1px solid #35507a;cursor:pointer;'+(state.brand===b?'background:#2563eb;color:#fff;':'background:#12233f;color:#dbeafe;')+'">'+label+' ('+(c[b]||0)+')</button>';}).join(' ');
var rows=filterDevices(state.devices,state.brand,state.query).slice();
rows.sort(function(a,b){if(state.sortKey==='ip')return (ipNum(a.ip)-ipNum(b.ip))*state.sortDir;return String(a[state.sortKey]||'').localeCompare(String(b[state.sortKey]||''))*state.sortDir;});
var saved=savedSet();
var head=['ip:IP','type:Type','hostname:Hostname','model:Model','serial:Serial','mac:MAC','ports:Ports','status:Status'].map(function(h){var p=h.split(':');return '<th data-sort="'+p[0]+'" style="text-align:left;padding:8px;cursor:pointer;white-space:nowrap">'+p[1]+(state.sortKey===p[0]?(state.sortDir>0?' ^':' v'):'')+'</th>';}).join('')+'<th style="padding:8px">Save</th>';
var body=rows.map(function(d){var idx=state.devices.indexOf(d);return '<tr style="border-top:1px solid #22385c"><td style="padding:7px 8px;white-space:nowrap"><b>'+esc(d.ip)+'</b></td><td style="padding:7px 8px">'+esc(d.type)+'</td><td style="padding:7px 8px">'+esc(d.hostname)+'</td><td style="padding:7px 8px">'+esc(d.model)+'</td><td style="padding:7px 8px">'+esc(d.serial)+'</td><td style="padding:7px 8px;white-space:nowrap">'+esc(d.mac)+'</td><td style="padding:7px 8px">'+esc(d.ports.join(', '))+'</td><td style="padding:7px 8px;color:#4ade80">'+esc(d.status)+'</td><td style="padding:7px 8px"><button type="button" data-save="'+idx+'" '+(saved[d.ip]?'disabled':'')+' style="padding:6px 12px;border-radius:7px;border:0;cursor:pointer;background:'+(saved[d.ip]?'#14532d':'#2563eb')+';color:#fff">'+(saved[d.ip]?'Saved':'Save')+'</button></td></tr>';}).join('');
host.innerHTML='<div style="margin:10px 0"><b>Online devices ('+rows.length+' / '+state.devices.length+')</b>'+(state.free.length?' &nbsp; '+state.free.length+' IPs free':'')+'</div><div style="overflow:auto;max-height:65vh;border:1px solid #22385c;border-radius:10px"><table style="border-collapse:collapse;width:100%;font-size:14px"><thead><tr style="background:#12233f">'+head+'</tr></thead><tbody>'+(body||'<tr><td colspan="9" style="padding:14px">No devices'+(state.query?' match this search in '+esc(state.brand):' yet - press Scan')+'</td></tr>')+'</tbody></table></div>';
host.querySelectorAll('[data-save]').forEach(function(btn){btn.onclick=function(){saveRow(parseInt(btn.getAttribute('data-save'),10),btn);};});
host.querySelectorAll('[data-sort]').forEach(function(th){th.onclick=function(){var k=th.getAttribute('data-sort');if(state.sortKey===k)state.sortDir*=-1;else{state.sortKey=k;state.sortDir=1;}renderTable();};});
if(tabs)tabs.querySelectorAll('[data-brand]').forEach(function(btn){btn.onclick=function(){state.brand=btn.getAttribute('data-brand');renderTable();};});
}
function saveRow(idx,btn){
var d=state.devices[idx];if(!d)return;syncGlobals();
var done=function(){try{var a=JSON.parse(localStorage.getItem('netvoraSavedIps')||'[]');if(a.indexOf(d.ip)<0)a.push(d.ip);localStorage.setItem('netvoraSavedIps',JSON.stringify(a));}catch(e){}renderTable();};
if(typeof window.saveDevice==='function'){try{var r=window.saveDevice(idx,'scan',btn);if(r&&r.then)r.then(done);else setTimeout(done,300);return;}catch(e){}}
fetch('/api/devices',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(d)}).then(done).catch(done);
}
function setDevices(list,free){state.devices=mergeDevices([state.devices,list||[]]);if(free)state.free=free;syncGlobals();renderTable();}
function msg(t){var el=$('nvScanMsg');if(el)el.textContent=t;}
function applyNet(net){
if(!net||!net.ip)return;
var r=networkRange(net.ip,net.prefix),info=$('nvNetInfo');
if(info)info.textContent='Your device IP: '+net.ip+'  |  Network: '+(net.network||r.network)+'  |  Mask: '+(net.mask||r.mask)+(net.gateway?'  |  Gateway: '+net.gateway:'')+(net.name?'  |  Interface: '+net.name:'');
[['nvStart',net.start||r.start],['nvEnd',net.end||r.end],['sip',net.start||r.start],['eip',net.end||r.end],['cidr',net.network||r.network],['scanStart',net.start||r.start],['scanEnd',net.end||r.end]].forEach(function(p){var el=$(p[0]);if(el)el.value=p[1];});
}
function detectNetwork(){
var done=function(data){var nets=(data&&data.interfaces)||[];state.nets=nets;var sel=$('nvIface');if(sel&&nets.length>1){sel.style.display='';sel.innerHTML=nets.map(function(n,i){return '<option value="'+i+'">'+esc(n.name||'Interface')+' - '+esc(n.ip)+' ('+esc(n.network||'')+')</option>';}).join('');sel.onchange=function(){applyNet(nets[parseInt(sel.value,10)]);};}applyNet((data&&data.primary)||nets[0]);};
try{if(window.Android&&typeof Android.networkInfo==='function'){done(JSON.parse(Android.networkInfo()));return;}}catch(e){}
try{if(window.Bridge&&typeof Bridge.networkInfo==='function'){done(JSON.parse(Bridge.networkInfo()));return;}}catch(e){}
fetch('/api/network').then(function(r){return r.json();}).then(done).catch(function(){var v=($('sip')&&$('sip').value)||($('scanStart')&&$('scanStart').value)||'';if(v)applyNet({ip:v,prefix:24});});
}
function runScan(){
if(state.scanning)return;state.scanning=true;
var start=($('nvStart')||{}).value||'',end=($('nvEnd')||{}).value||'';
[['sip',start],['eip',end],['scanStart',start],['scanEnd',end]].forEach(function(p){var el=$(p[0]);if(el)el.value=p[1];});
state.devices=[];state.free=[];syncGlobals();renderTable();msg('Scanning '+start+' - '+end+' ...');
var finish=function(){state.scanning=false;msg(state.devices.length+' devices online, '+state.free.length+' IPs free');renderTable();};
var discoverP=fetch('/api/discover',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({start:start,end:end})}).then(function(r){return r.json();}).then(function(d){setDevices(d.devices||d.results||[],null);}).catch(function(){});
if(window.Android&&typeof Android.scanRange==='function'){try{Android.scanRange(start,end);}catch(e){}discoverP.then(function(){setTimeout(finish,500);});setTimeout(function(){if(state.scanning)finish();},120000);return;}
fetch('/api/scan',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({start:start,end:end})}).then(function(r){return r.json();}).then(function(d){setDevices(d.devices||d.results||[],d.free||[]);return discoverP;}).then(finish).catch(function(e){msg('Scan failed: '+e);state.scanning=false;});
}
function hideOld(){
['sip','eip','cidr','scanStart','scanEnd','search','scanOut','scanout','freeout','freeOut','scanBtn','scanStatus','scanResults','sadpOut'].forEach(function(id){var el=$(id);if(el)el.style.display='none';});
document.querySelectorAll('button').forEach(function(b){var oc=b.getAttribute('onclick')||'';if(/doScan|discover|startScan/.test(oc)&&!b.closest('#nvScanner'))b.style.display='none';});
}
function init(){
if($('nvScanner'))return;
var anchor=$('sip')||$('scanStart')||$('scanOut')||$('scanResults');if(!anchor)return;
var section=anchor.closest('section')||anchor.closest('[id^="page-"]')||anchor.parentElement;
var panel=document.createElement('div');panel.id='nvScanner';panel.className='card';
panel.innerHTML='<h3>Device Management - IP Scanner</h3><div id="nvNetInfo" style="margin:8px 0;color:#93c5fd">Detecting your network...</div><div style="display:flex;gap:8px;flex-wrap:wrap;align-items:end"><label>Interface<br><select id="nvIface" style="display:none;padding:9px;border-radius:8px"></select></label><label>Start IP<br><input id="nvStart" style="padding:9px;border-radius:8px"></label><label>End IP<br><input id="nvEnd" style="padding:9px;border-radius:8px"></label><button type="button" id="nvScanBtn" style="padding:10px 22px;border-radius:8px;border:0;background:#2563eb;color:#fff;cursor:pointer;font-weight:700">Scan</button></div><div id="nvScanMsg" style="margin:10px 0"></div><div id="nvBrandTabs" style="display:flex;gap:6px;flex-wrap:wrap;margin:10px 0"></div><input id="nvSearch" placeholder="Search by IP / MAC / serial / model / hostname" style="width:100%;padding:10px;border-radius:8px;margin-bottom:6px"><div id="nvScanTable"></div>';
if(section&&section.firstChild)section.insertBefore(panel,section.firstChild);else anchor.parentElement.insertBefore(panel,anchor);
$('nvScanBtn').onclick=runScan;
$('nvSearch').addEventListener('input',function(){state.query=this.value;var old=$('search');if(old)old.value=this.value;renderTable();});
hideOld();detectNetwork();
var existing=[];
try{if(typeof DEV!=='undefined'&&Array.isArray(DEV))existing=existing.concat(DEV);}catch(e){}
if(Array.isArray(window.DEV))existing=existing.concat(window.DEV);
if(Array.isArray(window.SCAN))existing=existing.concat(window.SCAN);
if(Array.isArray(window.scanResultsData))existing=existing.concat(window.scanResultsData);
setDevices(existing,null);
window.render=renderTable;window.doScan=runScan;window.doScanRange=runScan;window.startScan=runScan;
window.discover=function(){msg('SADP / ONVIF discovery runs with Scan and merges into the table.');};
window.addScanResult=function(ip,ports,hostname,mac){setDevices([{ip:ip,ports:ports,hostname:hostname,mac:mac,source:'scan'}],null);msg(state.devices.length+' devices online');};
window.scanDone=function(){state.scanning=false;msg(state.devices.length+' devices online, '+state.free.length+' IPs free');renderTable();};
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',function(){setTimeout(init,50);});
else setTimeout(init,50);
})();
