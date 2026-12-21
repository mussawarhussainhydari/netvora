/* AinV Solution phone-laptop sync v1.5.12.51
   Same Wi-Fi only in v1: laptop serves /api/sync/* on LAN port 8765,
   pairing code shown on laptop, token stored hashed on laptop.
   Vault travels only as its AES-GCM envelope; PIN is entered on the
   receiving device to merge entries. Gemini key never syncs. */
(function(){
'use strict';
var SYNC_KEYS={sites:'ainview_nvr_sites_v1',vault:'netvora_site_vault_v1',
 devices:'netvora_saved',devices2:'netvora_devices',lastSite:'ainview_last_site_name',
 learned:'ainv_learned',memory:'netvora_memory',lang:'ainv_lang',voice:'ainv_voice_name',voiceOn:'ainv_voice_on',
 scan:'ainview_last_scan_v1',pair:'ainv_sync_pair',meta:'ainv_sync_meta'};
function parse(v,f){try{return JSON.parse(v)||f}catch(e){return f}}
function norm(s){return String(s||'').trim().toLowerCase().replace(/\s+/g,' ')}
function blank(v){return v===undefined||v===null||v===''}
function fillMerge(a,b,newerB){var out={},k;for(k in a)out[k]=a[k];
 for(k in b){if(blank(out[k])&&!blank(b[k]))out[k]=b[k];
  else if(newerB&&!blank(b[k])&&typeof b[k]!=='object')out[k]=b[k];}return out}
function entryId(e){return norm(e.serial)||norm(e.mac)||
 (norm(e.ip)+'|'+norm(e.nvr||e.recorder)+'|'+norm(e.channel))}
function mergeEntries(a,b,newerB){var map={},order=[];
 (a||[]).concat(b||[]).forEach(function(e,i){if(!e)return;var id=entryId(e);
  if(!map[id]){map[id]=e;order.push(id)}
  else map[id]=fillMerge(map[id],e,newerB&&i>=(a||[]).length)}); 
 return order.map(function(id){return map[id]})}
function mergeIdfs(a,b){var map={},order=[];
 (a||[]).concat(b||[]).forEach(function(x){if(!x)return;
  var id=norm(x.name)+'|'+norm(x.location);
  if(!map[id]){map[id]=x;order.push(id)}else map[id]=fillMerge(map[id],x,false)});
 return order.map(function(id){return map[id]})}
function mergeSites(a,b){var out={},keys={};
 [a||{},b||{}].forEach(function(src,si){Object.keys(src).forEach(function(name){
  var k=norm(name),rec=src[name]||{};
  if(!keys[k]){keys[k]=name;out[name]=JSON.parse(JSON.stringify(rec));return}
  var cur=out[keys[k]],newerB=String(rec.savedAt||'')>String(cur.savedAt||'');
  var merged=fillMerge(cur,rec,newerB);
  merged.entries=mergeEntries(cur.entries,rec.entries,newerB);
  merged.idfs=mergeIdfs(cur.idfs,rec.idfs);
  merged.savedAt=newerB?rec.savedAt:cur.savedAt;
  merged.name=cur.name||rec.name||keys[k];out[keys[k]]=merged})});
 return out}
function mergeDevices(a,b){return mergeEntries(a,b,false)}
function mergeLearned(a,b){var seen={},out=[];
 (a||[]).concat(b||[]).forEach(function(x){var k=norm(typeof x==='string'?x:(x&&x.q));
  if(k&&!seen[k]){seen[k]=1;out.push(x)}});return out}
function memTime(d){var m=String(d||'').match(/(\d{1,2})\/(\d{1,2})\/(\d{4})[^0-9]*(\d{1,2}):(\d{2})(?::(\d{2}))?\s*(AM|PM)?/i);if(m){var h=+m[4]%12;if(/pm/i.test(m[7]||''))h+=12;return new Date(+m[3],+m[2]-1,+m[1],h,+m[5],+(m[6]||0)).getTime()}var t=Date.parse(d||'');return isNaN(t)?null:t}
function memoryKey(m){return norm(m&&m.site)+'|'+norm(m&&m.notes)}
function dedupeMemory(list){var map={},order=[];
 (list||[]).forEach(function(m){if(!m||!norm(m.site))return;var k=memoryKey(m);
  if(!map[k]){map[k]=m;order.push(k)}
  else{var cur=memTime(map[k].date),nxt=memTime(m.date);
   if(nxt!==null&&(cur===null||nxt<cur))map[k]=m}});
 return order.map(function(k){return map[k]})}
function mergeMemory(a,b){return dedupeMemory((a||[]).concat(b||[]))}
function buildBundle(store){
 store=store||(typeof localStorage!=='undefined'?localStorage:null);
 function g(k){return store?store.getItem(k):null}
 return {format:'ainv-sync',v:1,exportedAt:new Date().toISOString(),
  sites:parse(g(SYNC_KEYS.sites),{}),
  vault:parse(g(SYNC_KEYS.vault),null),
  devices:mergeDevices(parse(g(SYNC_KEYS.devices),[]),parse(g(SYNC_KEYS.devices2),[])),
  learned:parse(g(SYNC_KEYS.learned),[]),
  memory:dedupeMemory(parse(g(SYNC_KEYS.memory),[])),
  settings:{lang:g(SYNC_KEYS.lang)||'',voice:g(SYNC_KEYS.voice)||'',
   voiceOn:g(SYNC_KEYS.voiceOn)||'',lastSite:g(SYNC_KEYS.lastSite)||''}}}
/* Pure merge of two bundles. Vault: newer envelope wins unless a PIN is
   supplied and window.NetvoraVault can decrypt both, then entries merge. */
async function mergeBundles(local,remote,pin){
 var out={format:'ainv-sync',v:1,exportedAt:new Date().toISOString(),
  sites:mergeSites(local.sites,remote.sites),
  devices:mergeDevices(local.devices,remote.devices),
  learned:mergeLearned(local.learned,remote.learned),
  memory:mergeMemory(local.memory,remote.memory),
  settings:fillMerge(local.settings||{},remote.settings||{},false),
  vault:null,vaultNote:''};
 var lv=local.vault,rv=remote.vault;
 if(!lv)out.vault=rv;else if(!rv)out.vault=lv;
 else if(JSON.stringify(lv)===JSON.stringify(rv))out.vault=lv;
 else if(pin&&typeof window!=='undefined'&&window.NetvoraVault){
  var a=await window.NetvoraVault.decryptJson(pin,lv);
  var b=await window.NetvoraVault.decryptJson(pin,rv);
  var entries=window.NetvoraVault.dedupeEntries(
   (a.entries||[]).concat(b.entries||[]));
  out.vault=await window.NetvoraVault.encryptJson(pin,{entries:entries},'netvora-vault');
  out.vaultNote='Vault entries merged: '+entries.length;
 }else{
  /* First sync safety: never overwrite either vault. Mobile entries
     typed on site must merge into laptop, not replace it. */
  out.vault=lv;
  out.vaultNote='Vaults differ; nothing overwritten. Enter Vault PIN and Sync again to merge all entries both ways.';
 }
 return out}
function applyBundle(bundle,store){
 store=store||localStorage;
 store.setItem(SYNC_KEYS.sites,JSON.stringify(bundle.sites||{}));
 store.setItem(SYNC_KEYS.devices,JSON.stringify(bundle.devices||[]));
 store.setItem(SYNC_KEYS.learned,JSON.stringify(bundle.learned||[]));
 store.setItem(SYNC_KEYS.memory,JSON.stringify(dedupeMemory(bundle.memory||[])));
 if(bundle.vault)store.setItem(SYNC_KEYS.vault,JSON.stringify(bundle.vault));
 var s=bundle.settings||{};
 if(s.lang)store.setItem(SYNC_KEYS.lang,s.lang);
 if(s.voice)store.setItem(SYNC_KEYS.voice,s.voice);
 if(s.voiceOn)store.setItem(SYNC_KEYS.voiceOn,s.voiceOn);
 if(s.lastSite)store.setItem(SYNC_KEYS.lastSite,s.lastSite);
 store.setItem(SYNC_KEYS.meta,JSON.stringify({lastSynced:new Date().toISOString()}));
 return {sites:Object.keys(bundle.sites||{}).length,
  devices:(bundle.devices||[]).length,vault:!!bundle.vault}}
var api={buildBundle:buildBundle,mergeBundles:mergeBundles,applyBundle:applyBundle,
 mergeSites:mergeSites,mergeDevices:mergeDevices,mergeMemory:mergeMemory,dedupeMemory:dedupeMemory,SYNC_KEYS:SYNC_KEYS};
if(typeof window!=='undefined')window.AinVSync=api;
if(typeof module!=='undefined'&&module.exports)module.exports=api;
if(typeof document==='undefined')return;
/* ---- UI ---- */
function el(id){return document.getElementById(id)}
function esc(s){return String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;')}
function status(m){var n=el('syncStatus');if(n)n.textContent=m}
function pair(){return parse(localStorage.getItem(SYNC_KEYS.pair),null)}
function lastSynced(){var m=parse(localStorage.getItem(SYNC_KEYS.meta),{});
 return m.lastSynced?('Last synced: '+new Date(m.lastSynced).toLocaleString()):'Not synced yet'}
function isLaptop(){return /127\.0\.0\.1|localhost/.test(location.hostname)}
async function jpost(url,body){var r=await fetch(url,{method:'POST',
 headers:{'Content-Type':'application/json'},body:JSON.stringify(body||{})});
 var d=await r.json().catch(function(){return{}});
 if(!r.ok)throw new Error(d.error||('HTTP '+r.status));return d}
async function laptopSync(pin){
 await jpost('/api/sync/push',{bundle:buildBundle()});
 var pulled=await jpost('/api/sync/pull',{});
 if(pulled.bundle){
  var merged=await mergeBundles(buildBundle(),pulled.bundle,pin);
  applyBundle(merged);
  await jpost('/api/sync/push',{bundle:merged});
  status('Synced. '+(merged.vaultNote||'')+' '+lastSynced());
 }else status('Laptop data ready. Now press Sync Now on phone (same Wi-Fi). '+lastSynced());
 renderSync()}
async function phoneSync(pin){
 var p=pair();if(!p||!p.ip||!p.token)throw new Error('Pair with laptop first.');
 var base='http://'+p.ip+':8765';
 var d=await jpost(base+'/api/sync/exchange',{token:p.token,bundle:buildBundle()});
 if(d.bundle){var merged=await mergeBundles(buildBundle(),d.bundle,pin);
  applyBundle(merged);
  await jpost(base+'/api/sync/exchange',{token:p.token,bundle:merged});
  status('Synced with laptop. '+(merged.vaultNote||'')+' '+lastSynced());
 }else status('Sent to laptop. Open AinV Solution on laptop and press Sync Now, then sync phone again.');
 renderSync()}
async function syncNow(){
 var pin=(el('syncPin')||{}).value||'';
 status('Syncing...');
 try{await (isLaptop()?laptopSync(pin):phoneSync(pin))}
 catch(e){status('Sync failed: '+e.message+' (phone and laptop must be on same Wi-Fi, laptop app open)')}
 if(el('syncPin'))el('syncPin').value=''}
async function pairStart(){
 try{var d=await jpost('/api/sync/pair-start',{});
  status('Pairing code: '+d.code+'  Laptop IP: '+d.ip+'  (valid 5 minutes). Enter both on phone.');
  var n=el('syncPairCode');if(n)n.textContent=d.code+'  ·  '+d.ip;
 }catch(e){status('Pairing failed: '+e.message)}}
async function pairPhone(){
 var ip=(el('syncIp')||{}).value.trim(),code=(el('syncCode')||{}).value.trim();
 try{var d=await jpost('http://'+ip+':8765/api/sync/pair',{code:code});
  localStorage.setItem(SYNC_KEYS.pair,JSON.stringify({ip:ip,token:d.token}));
  status('Paired with laptop '+ip+'. Now press Sync Now.');renderSync();
 }catch(e){status('Pairing failed: '+e.message)}}
function renderSync(){
 var n=el('syncLast');if(n)n.textContent=lastSynced()+
  (pair()&&pair().ip?(' · Paired laptop: '+pair().ip):'');
}
function buildSyncUI(){
 if(el('syncTab'))return;
 var sec=document.createElement('section');
 sec.id='syncTab';sec.className='tab';sec.style.display='none';
 sec.innerHTML='<h2>Sync Phone / Laptop</h2>'+
 '<p>Same Wi-Fi sync: sites, Site Memory notes, Site Vault (encrypted), IDF locations, saved devices and settings. '+
 'Passwords travel only inside the encrypted vault. Gemini key never syncs.</p>'+
 '<p id=syncLast></p><p id=syncStatus></p>'+
 (isLaptop()
  ?'<button class=btn onclick="AinVSyncUI.pairStart()">Show Pairing Code</button> '+
   '<b id=syncPairCode></b><br><br>'
  :'<input id=syncIp placeholder="Laptop IP e.g. 192.168.1.50"> '+
   '<input id=syncCode placeholder="Pairing code" inputmode=numeric> '+
   '<button class=btn onclick="AinVSyncUI.pairPhone()">Pair</button><br><br>')+
 '<input id=syncPin type=password placeholder="Vault PIN (only to merge vault entries)"> '+
 '<button class=btn onclick="AinVSyncUI.syncNow()">Sync Now</button>'+
 '<p>Auto-sync runs on open when paired and on the same Wi-Fi. Internet sync needs your own server or encrypted Drive file (later).</p>';
 document.body.appendChild(sec);
 var nav=el('mainNav')||el('sidebar');
 if(nav){var b=document.createElement('button');
  b.textContent='Sync';b.setAttribute('data-tab','syncTab');
  b.onclick=function(){
   document.querySelectorAll('section.tab').forEach(function(s){s.style.display='none';s.classList.remove('on')});
   sec.style.display='block';sec.classList.add('on');renderSync()};
  nav.appendChild(b)}
 renderSync();
 if(location.hash==='#sync')b&&b.click();
 /* auto-sync on open, quiet */
 setTimeout(function(){if(!isLaptop()&&pair())syncNow().catch(function(){});
  if(isLaptop())laptopSync('').catch(function(){})},4000);
 setInterval(function(){if(isLaptop())laptopSync('').catch(function(){})},60000);
}
window.AinVSyncUI={syncNow:syncNow,pairStart:pairStart,pairPhone:pairPhone};
if(document.readyState==='loading')
 document.addEventListener('DOMContentLoaded',function(){setTimeout(buildSyncUI,300)});
else setTimeout(buildSyncUI,300);
})();
