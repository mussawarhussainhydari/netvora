package com.netvora.app;

/** AinV Ai offline assistant script, same as assistant.js. */
public final class AssistantFeatures {
    private AssistantFeatures() {}
    public static String js() {
        return """
/* AinV Ai - inbuilt offline assistant for AinView v1.5.12.19 (original code).
   Online brain: Google Gemini API with the user's own free API key,
   stored only on this device and sent only to Google's Gemini endpoint.
   Offline: real app actions (open pages, scan, search saved devices /
   Site Vault masked, calculations), built-in CCTV/network knowledge,
   Roman Urdu spelling aliases, and user-taught answers (seekho:).
   Site Vault passwords are never sent to Gemini or shown in chat. */
(function(){
'use strict';
function $(i){return document.getElementById(i);}
function esc(v){return String(v==null?'':v).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');}
var isAndroid=!!$('page-home');
var PAGES={
 home:{a:'home',d:'home',label:'Home'},
 scanner:{a:'scanner',d:'scanTab',label:'IP Scanner'},
 saved:{a:'saved',d:'savedTab',label:'Saved Devices'},
 vault:{a:'vault',d:'vaultTab',label:'Site Vault'},
 bandwidth:{a:'bandwidth',d:'bandwidthTab',label:'Bandwidth / Load'},
 calculator:{a:'calculator',d:'calcTab',label:'Calculator'},
 batch:{a:'batch',d:'batchTab',label:'Batch IP Plan'},
 reset:{a:'reset',d:'resetTab',label:'Device Reset'},
 nvrpass:{a:'nvrpass',d:'nvrTab',label:'NVR Camera Passwords'},
 memory:{a:'memory',d:'siteTab',label:'Site Memory'},
 update:{a:'update',d:'updateTab',label:'Check Update'},
 assistant:{a:'assistant',d:'assistantTab',label:'AinV Ai'}
};
function openPage(key){
 var p=PAGES[key];if(!p)return false;
 if(isAndroid){
   if(key==='bandwidth'&&!$('page-bandwidth')&&typeof window.tab==='function'){window.tab('bandwidthTab',document.querySelector('[data-tab=bandwidthTab]'));return true;}
   if(typeof window.go==='function'&&$('page-'+p.a)){window.go(p.a);return true;}
   if(typeof window.tab==='function'&&$(p.d)){window.tab(p.d,document.querySelector('[data-tab='+p.d+']'));return true;}
 }else{
   if(typeof window.tab==='function'&&$(p.d)){window.tab(p.d,document.querySelector('[data-tab='+p.d+']'));return true;}
 }
 return false;
}
function say(html){
 var log=$('ainvLog');if(!log)return;
 var d=document.createElement('div');
 d.style.cssText='background:rgba(14,116,144,.18);border:1px solid rgba(45,212,191,.35);border-radius:14px;padding:11px 13px;margin:8px 0;line-height:1.55';
 d.innerHTML='<b style="color:#5eead4">AinV Ai</b><br>'+html;
 log.appendChild(d);log.scrollTop=log.scrollHeight;
}
function userSay(text){
 var log=$('ainvLog');if(!log)return;
 var d=document.createElement('div');
 d.style.cssText='background:rgba(212,175,55,.14);border:1px solid rgba(212,175,55,.35);border-radius:14px;padding:11px 13px;margin:8px 0 8px 40px;line-height:1.55';
 d.innerHTML='<b style="color:#facc15">Aap</b><br>'+esc(text);
 log.appendChild(d);log.scrollTop=log.scrollHeight;
}
/* Roman Urdu spelling aliases: user ki boli samjho, har spelling. */
function norm(t){
 t=' '+String(t||'').toLowerCase()+' ';
 t=t.replace(/\\b(dhondo|dhoondo|dhoondho|dhondho)\\b/g,'dhundo');
 t=t.replace(/\\b(dikha do|dikha dein|dikha den)\\b/g,'dikhao');
 t=t.replace(/\\b(kar do|kar dein|kar den|kardo)\\b/g,'karo');
 t=t.replace(/\\b(khol do|khol dein|kholdo)\\b/g,'kholo');
 t=t.replace(/\\b(men|me|mai)\\b/g,'mein');
 t=t.replace(/\\b(bata do|bata dein)\\b/g,'batao');
 t=t.replace(/\\b(chahye|chahiye|chaiye)\\b/g,'chahiye');
 t=t.replace(/\\b(sikho|seekho|yaad rakho|yad rakho)\\b/g,'seekho');
 t=t.replace(/\\s+/g,' ');
 return t.trim();
}
/* Seekhna: user ke sikhaye jawab, sirf is device par. */
function learnedList(){try{var d=JSON.parse(localStorage.getItem('ainv_learned')||'[]');return Array.isArray(d)?d:[];}catch(e){return[];}}
function learnedSave(list){try{localStorage.setItem('ainv_learned',JSON.stringify(list));}catch(e){}}
function learnedAnswer(t){
 var list=learnedList();
 for(var i=0;i<list.length;i++){
   var q=norm(list[i].q);
   if(q&&(t===q||t.indexOf(q)>=0||q.indexOf(t)>=0))return list[i].a;
 }
 return null;
}
function renderLearned(){
 var box=$('ainvLearned');if(!box)return;
 var list=learnedList();
 if(!list.length){box.innerHTML='<span style="opacity:.75">Abhi kuch nahi sikhaya. Maslan likhein: seekho: gate camera ka IP = 192.168.1.64</span>';return;}
 box.innerHTML=list.map(function(it,i){
   return '<div style="display:flex;gap:8px;align-items:center;margin:4px 0"><span style="flex:1"><b>'+esc(it.q)+'</b> = '+esc(it.a)+'</span><button type="button" class="ainvChip" data-ainv-del="'+i+'">Delete</button></div>';
 }).join('');
 Array.prototype.forEach.call(box.querySelectorAll('[data-ainv-del]'),function(b){
   b.onclick=function(){var l=learnedList();l.splice(Number(b.getAttribute('data-ainv-del')),1);learnedSave(l);renderLearned();};
 });
}
/* Gemini API: key sirf is device par, sirf Google ko jati hai. */
function geminiKey(){try{return localStorage.getItem('ainv_gemini_key')||'';}catch(e){return '';}}
function geminiModel(){try{return localStorage.getItem('ainv_gemini_model')||'gemini-3.5-flash-lite';}catch(e){return 'gemini-3.5-flash-lite';}}
function keyStatus(){
 var el=$('ainvKeyStatus');if(!el)return;
 el.textContent=geminiKey()?('Online AI on hai (model: '+geminiModel()+'). Key is device par save hai.'):'Online AI off hai: neeche apni free Gemini API key dalen.';
}
function offlineContext(){
 return savedDevices().then(function(list){
   return 'Offline data summary (passwords kabhi share nahi hote): saved devices '+list.length+', sikhaye hue jawab '+learnedList().length+'.';
 }).catch(function(){return '';});
}
function geminiCall(model,text,useSearch,ctx){
 var body={
  systemInstruction:{parts:[{text:'Tum AinV Ai ho, AinView app ke andar CCTV, networking aur access control ke assistant. Hamesha Roman Urdu mein short, saaf aur practical jawab do. Site par kaam karne wale technician ki madad karo. Password crack ya bypass kabhi mat batao; sirf official reset tareeqa batao. '+ctx}]},
  contents:[{role:'user',parts:[{text:text}]}]
 };
 if(useSearch)body.tools=[{google_search:{}}];
 return fetch('https://generativelanguage.googleapis.com/v1beta/models/'+model+':generateContent',{
  method:'POST',
  headers:{'Content-Type':'application/json','x-goog-api-key':geminiKey()},
  body:JSON.stringify(body)
 }).then(function(r){
   return r.json().catch(function(){return {};}).then(function(j){return {status:r.status,json:j};});
 });
}
function askGemini(text){
 if(!geminiKey()){
   return Promise.resolve('Online jawab ke liye Gemini API key chahiye. Neeche settings mein apni free key dalen (aistudio.google.com/apikey se banti hai, card nahi chahiye). Tab tak offline commands chalte rahenge: "scan karo", "site vault mein ... dhundo", "seekho: sawal = jawab".');
 }
 if(typeof navigator!=='undefined'&&navigator.onLine===false){
   return Promise.resolve('Internet nahi hai, is liye online AI jawab nahi de sakta. Offline commands try karein, ya internet on karke dobara poochhein.');
 }
 var useSearch=/search|latest|naya|new|price|qeemat|news|online|model|firmware|update/.test(norm(text));
 return offlineContext().then(function(ctx){
  var model=geminiModel();
  return geminiCall(model,text,useSearch,ctx).then(function(res){
   if((res.status===400||res.status===404)&&useSearch)return geminiCall(model,text,false,ctx);
   if(res.status===404&&model!=='gemini-3.8-flash')return geminiCall('gemini-3.8-flash',text,false,ctx);
   return res;
  }).then(function(res){
   if(res.status===200){
     var c=res.json&&res.json.candidates&&res.json.candidates[0];
     var parts=c&&c.content&&c.content.parts||[];
     var out=parts.map(function(x){return x.text||'';}).join('').trim();
     if(out)return esc(out).replace(/\\n/g,'<br>');
     return 'Gemini se khaali jawab aaya. Dobara try karein.';
   }
   if(res.status===400||res.status===401||res.status===403)return 'Gemini API key ghalat ya band lagti hai. Settings mein key dobara check karke dalen.';
   if(res.status===429)return 'Aaj ki free limit khatam ho gayi hai. Kal dobara try karein, ya AI Studio mein quota check karein.';
   return 'Online AI se jawab nahi aaya (error '+res.status+'). Internet check karke dobara try karein.';
  });
 }).catch(function(){
   return 'Internet tak nahi pohanch saka. Connection check karein; offline commands phir bhi chalte rahenge.';
 });
}
function numAfter(t,re,dflt){var m=t.match(re);return m?parseFloat(m[1]):dflt;}
function calcAnswer(t){
 var cams=numAfter(t,/(\\d+(?:\\.\\d+)?)\\s*(?:camera|cam|ipc)/,0);
 var mp=numAfter(t,/(\\d+(?:\\.\\d+)?)\\s*mp/,0);
 var days=numAfter(t,/(\\d+(?:\\.\\d+)?)\\s*(?:din|day|days)/,0);
 var watts=numAfter(t,/(\\d+(?:\\.\\d+)?)\\s*(?:watt|w\\b)/,0);
 if(/poe/.test(t)&&cams){
   var w=watts||8,total=cams*w;
   return 'PoE hisaab: '+cams+' camera x '+w+'W = <b>'+total.toFixed(0)+'W</b> total load. Switch ka PoE budget is se zyada hona chahiye (maslan '+(Math.ceil(total*1.25/10)*10)+'W ya bara), warna kuch camera band ho sakte hain.';
 }
 if(!cams)return null;
 var per=mp>=8?12:mp>=4?5:mp>=2?3:4;
 if(/h\\.?264/.test(t))per=Math.round(per*1.8*10)/10;
 var totalMbps=cams*per;
 var out=cams+' camera'+(mp?' ('+mp+'MP)':'')+' ka andaza bitrate <b>'+per+' Mbps</b> per camera, total <b>'+totalMbps+' Mbps</b> NVR incoming. 20% headroom ke saath uplink kam az kam <b>'+Math.ceil(totalMbps*1.2)+' Mbps</b> free hona chahiye.';
 if(days||/disk|recording|storage|hdd|tb/.test(t)){
   var d=days||7,gb=totalMbps*d*86400/8/1000;
   out+='<br>'+d+' din recording ke liye takreeban <b>'+gb.toFixed(0)+' GB ('+(gb/1000).toFixed(2)+' TB)</b> disk chahiye. 10-20% margin mila kar '+(gb*1.15/1000).toFixed(2)+' TB rakhein.';
 }
 out+='<br><span style="opacity:.8">Ye ESTIMATE hai; asal Mbps camera ki Video settings / NVR channel bitrate se confirm hota hai.</span>';
 return out;
}
var KB=[
 [/offline|band ho|nahi chal|no video|signal nahi/, 'Camera offline check, is tartib se:<br>1) PoE switch par port light aur camera ki power check karein.<br>2) Cable/connector test karein, doosri port par laga kar dekhein.<br>3) IP ping karein; reply na aaye to IP conflict ya cable masla hai.<br>4) NVR channel par IP, username, password aur protocol (ONVIF/manufacturer) dobara check karein.<br>5) AinView se scan karke dekhein camera network par nazar aata hai ya nahi.'],
 [/stutter|ruk ruk|slow|lag|freeze/, 'Camera ruk ruk kar chalna aam tor par bandwidth/uplink load hai. Har camera ka Mbps jama karein; total uplink capacity ke 70% se zyada ho to stutter hota hai. VLAN/IP series badalne se bandwidth nahi banti - rasta chaura karna padta hai: alag uplink, NVR core switch par, 10G ya LACP. AinView Bandwidth / Load page par total check karein.'],
 [/vlan|trunk|guest/, 'VLAN matlab ek switch ke andar alag alag network. AP par office + guest dono SSID hon to port <b>Trunk</b> rakhein taake dono VLAN ek cable par alag alag jayen. Guest ko camera tak rokne ke liye router/firewall par inter-VLAN block rule zaroor lagayen; sirf VLAN security nahi hai. Teen VLAN ke liye teen uplink nahi chahiye, ek trunk uplink sab le jata hai.'],
 [/poe|power.*camera|camera.*power/, 'PoE mein do cheezein dekhein: per-port watt (aam camera 6-12W, PTZ zyada) aur switch ka total PoE budget. Total load budget se zyada ho to kuch port band ho jate hain. Maslan likhein: "16 camera poe" to main hisaab kar dungi.'],
 [/ip conflict|duplicate ip|same ip/, 'IP conflict ki nishani: camera kabhi aata hai kabhi jata hai, ping reply time badalta hai. Hal: scan karke duplicate IP dhundein, har camera ko static IP ya DHCP reservation dein, aur range ka record rakhein. AinView Batch IP Plan se saaf plan ban sakta hai.'],
 [/recording nahi|record nahi|not recording|playback/, 'NVR recording na kare to check karein: HDD status/health aur format, recording schedule on hai ya nahi, channel recording enable, date/time sahi, aur disk full par overwrite setting. Pehle live view confirm karein, phir playback.'],
 [/password|reset|bhool/, 'Password reset sirf official tareeqay se hota hai:<br><b>Hikvision:</b> SADP/HiTools mein Forgot Password, XML/QR export, supplier ko bhejein, key mile to wahi apply karein.<br><b>Dahua:</b> ConfigTool/DMSS QR ya NVR local Forgot Password flow.<br><b>UNV:</b> EZTools QR/email code.<br>AinView Device Reset page request tayyar kar deta hai. Main password crack ya bypass nahi karti.'],
 [/subnet|usable ip|kitne ip|24/, '/24 subnet mein 256 address hote hain: .0 network, .255 broadcast, gateway aam tor par .1. Camera ke liye takreeban <b>253 IP</b> bachte hain. 300 camera ek /24 mein nahi aayenge; doosra subnet ya /23 chahiye.'],
 [/bitrate|mbps.*camera|camera.*mbps/, 'Camera ka Mbps dekhne ke tareeqay: NVR channel bitrate/throughput screen, camera web page Video settings mein Max Bitrate (CBR fixed rehta hai, VBR scene ke hisaab se badalta hai), ya managed switch port statistics. Andaza: 2MP 2-4 Mbps, 4MP 4-6 Mbps, 4K 8-16 Mbps.']
];
function savedDevices(){
 try{var d=JSON.parse(localStorage.getItem('netvora_devices')||'[]');if(Array.isArray(d)&&d.length)return Promise.resolve(d);}catch(e){}
 try{var s=JSON.parse(localStorage.getItem('netvora_saved')||'[]');if(Array.isArray(s)&&s.length)return Promise.resolve(s);}catch(e){}
 if(!isAndroid&&window.fetch)return fetch('/api/all').then(function(r){return r.json();}).then(function(j){return j.devices||[];}).catch(function(){return [];});
 return Promise.resolve([]);
}
function searchSaved(q){
 return savedDevices().then(function(list){
  var hits=list.filter(function(d){return JSON.stringify(d).toLowerCase().indexOf(q)>=0;});
  if(!hits.length)return 'Saved Devices mein "'+esc(q)+'" nahi mila. Total saved: '+list.length+'.';
  return 'Saved Devices mein '+hits.length+' mila:<br>'+hits.slice(0,8).map(function(d){
   return '&bull; <b>'+esc(d.name||d.ip||'Device')+'</b> '+esc(d.ip||'')+' '+esc(d.brand||d.type||'')+(d.mac?' MAC '+esc(d.mac):'');
  }).join('<br>');
 });
}
function searchVault(q){
 openPage('vault');
 setTimeout(function(){
  if(window.NetvoraVaultUI&&typeof window.NetvoraVaultUI.renderEntries==='function'){
    window.NetvoraVaultUI.renderEntries(q);
  }
  var inputs=document.querySelectorAll('#nvSearch');
  for(var i=0;i<inputs.length;i++){
    if(inputs[i].placeholder&&/site/i.test(inputs[i].placeholder)){
      inputs[i].value=q;inputs[i].dispatchEvent(new Event('input',{bubbles:true}));
    }
  }
 },350);
 return 'Site Vault khol diya hai aur "'+esc(q)+'" search laga di hai. Password wahan mask rahega; dekhna ho to vault mein PIN se unlock karke khud Show dabayen. Main chat mein password nahi dikhati.';
}
function helpText(){
 return 'Main <b>AinV Ai</b> hun. Online hoon to Gemini se soch kar aur search karke jawab deti hun; offline app ka data dhundti hun.<br>&bull; "scan karo"<br>&bull; "saved devices dikhao" ya "192.168.0.169 search karo"<br>&bull; "site vault men al ghurair dhondo" (har spelling chalegi)<br>&bull; "10 camera 4MP bandwidth" / "16 camera 7 din recording disk"<br>&bull; "seekho: gate camera ka IP = 192.168.1.64"<br>&bull; Koi bhi CCTV/network sawal online poochhein';
}
function handle(raw){
 var text=String(raw||'').trim();if(!text)return;
 userSay(text);
 var t=norm(text);
 var ip=(t.match(/\\b\\d{1,3}(?:\\.\\d{1,3}){3}\\b/)||[])[0];
 function done(html){say(html);}
 if(/^(help|madad|kya kar sakti|commands?)\\b/.test(t)||t==='?'){done(helpText());return;}
 var teach=text.match(/^(?:seekho|sikho|yaad rakho|yad rakho)\\s*:?\\s*(.+?)\\s*=\\s*(.+)$/i);
 if(teach){
   var list=learnedList();
   var qk=norm(teach[1]);
   list=list.filter(function(it){return norm(it.q)!==qk;});
   list.push({q:teach[1].trim(),a:teach[2].trim()});
   learnedSave(list);renderLearned();
   done('Seekh liya: <b>'+esc(teach[1].trim())+'</b> = '+esc(teach[2].trim())+'<br>Ab jab ye poochhenge, yahi jawab dungi. Ye sirf is device par save hai.');
   return;
 }
 if(/sikhaya|sikhaye|learned|yaad kya/.test(t)){
   var ll=learnedList();
   done(ll.length?('Sikhaye hue jawab:<br>'+ll.map(function(it){return '&bull; <b>'+esc(it.q)+'</b> = '+esc(it.a);}).join('<br>')):'Abhi kuch nahi sikhaya. Maslan: seekho: gate camera ka IP = 192.168.1.64');
   return;
 }
 if(/scan/.test(t)&&!/saved|vault/.test(t)){
   openPage('scanner');
   setTimeout(function(){
     var btn=$('nvScanBtn');
     if(btn){btn.click();say('Scanner khol kar scan shuru kar diya hai. Result isi page par aayega.');}
     else say('Scanner khol diya hai. Range check karke Scan dabayen.');
   },450);
   return;
 }
 if(/vault/.test(t)&&/(dhundo|search|find|dikhao|kholo|open)/.test(t)){
   var q=t.replace(/.*vault\\s*(?:mein)?\\s*/,'').replace(/\\b(dhundo|search karo|search|find|dikhao|kholo|open karo|open)\\b/g,'').trim();
   done(searchVault(q||text));return;
 }
 if(ip&&/(search|dhundo|find|saved|dikhao)/.test(t)){searchSaved(ip).then(done);return;}
 if(/saved/.test(t)){
   var q2=t.replace(/.*saved(?:\\s+devices?)?\\s*/,'').replace(/\\b(dikhao|search karo|search|dhundo|kholo|open)\\b/g,'').trim();
   if(q2&&q2.length>1){searchSaved(q2).then(done);}
   else{openPage('saved');done('Saved Devices khol diye hain.');}
   return;
 }
 if(/(dhundo|search karo)$/.test(t)||/\\bdhundo\\b/.test(t)){
   var gq=t.replace(/\\b(dhundo|search karo|search|find)\\b/g,'').trim();
   if(gq&&gq.length>1){
     searchSaved(gq).then(function(r){done(r+'<br>'+searchVault(gq));});
     return;
   }
 }
 var calc=calcAnswer(t);
 if(calc&&(/(bandwidth|mbps|disk|recording|storage|poe|tb|gb)/.test(t))){done(calc);return;}
 var pageMap=[[/bandwidth|load/,'bandwidth'],[/calculator|calc/,'calculator'],[/batch|ip plan/,'batch'],[/reset/,'reset'],[/nvr.*password|camera password/,'nvrpass'],[/site memory|memory/,'memory'],[/update/,'update'],[/vault/,'vault'],[/scanner|scan page/,'scanner'],[/home/,'home']];
 for(var i=0;i<pageMap.length;i++){
   if(pageMap[i][0].test(t)&&/(kholo|open|dikhao|jao|page|check)/.test(t)){
     var key=pageMap[i][1];
     if(openPage(key)){done(PAGES[key].label+' khol diya hai.');return;}
   }
 }
 var learned=learnedAnswer(t);
 if(learned){done(esc(learned).replace(/\\n/g,'<br>'));return;}
 for(var j=0;j<KB.length;j++){if(KB[j][0].test(t)){done(KB[j][1]);return;}}
 say('Online soch rahi hun...');
 askGemini(text).then(done);
}
function buildUI(){
 if($('ainvAssistant'))return;
 var style=document.createElement('style');
 style.textContent='.ainvChip{border:1px solid rgba(45,212,191,.5);background:rgba(14,116,144,.25);color:#e0f2fe;border-radius:999px;padding:8px 13px;margin:4px;cursor:pointer;font-size:14px}.brandLogo{cursor:pointer}.brandLogo:active{transform:scale(.94)}';
 document.head.appendChild(style);
 var section=document.createElement('section');
 section.id=isAndroid?'page-assistant':'assistantTab';
 section.className=isAndroid?'page':'tab';
 if(!isAndroid)section.style.display='none';
 section.innerHTML='<div class="card" id="ainvAssistant" style="padding:16px">'
  +'<h2 style="margin:4px 0">AinV Ai</h2>'
  +'<p style="opacity:.85;margin:4px 0 10px">Online Gemini AI + offline app data. Bol kar ya likh kar kaam karwayen: scan, search, calculation, CCTV/network sawal.</p>'
  +'<div id="ainvLog" style="max-height:46vh;overflow-y:auto;padding-right:4px"></div>'
  +'<div style="margin:8px 0">'
  +['Scan karo','Saved devices dikhao','10 camera 4MP bandwidth','Camera offline hai kya check karun','Update check karo'].map(function(c){
     return '<button type="button" class="ainvChip" data-ainv="'+esc(c)+'">'+esc(c)+'</button>';}).join('')
  +'</div>'
  +'<div style="display:flex;gap:8px;flex-wrap:wrap">'
  +'<input id="ainvInput" placeholder="Maslan: scan karo / 16 camera 7 din disk" style="flex:1;min-width:200px;padding:12px;border-radius:12px">'
  +'<button type="button" id="ainvMic" class="btn" title="Bol kar likhein">&#127908;</button>'
  +'<button type="button" id="ainvSend" class="btn">Bhejein</button></div>'
  +'<details style="margin-top:14px"><summary style="cursor:pointer;font-weight:700">Online AI settings (Gemini API key)</summary>'
  +'<p id="ainvKeyStatus" style="opacity:.85;margin:8px 0"></p>'
  +'<p style="opacity:.75;margin:4px 0">Free key: aistudio.google.com/apikey par Google account se Create API key. Key sirf is device par save hoti hai, chat ya GitHub mein nahi jati.</p>'
  +'<div style="display:flex;gap:8px;flex-wrap:wrap">'
  +'<input id="ainvKey" type="password" autocomplete="off" placeholder="Gemini API key yahan paste karein" style="flex:1;min-width:200px;padding:12px;border-radius:12px">'
  +'<select id="ainvModel" style="padding:12px;border-radius:12px"><option value="gemini-3.5-flash-lite">gemini-3.5-flash-lite (free)</option><option value="gemini-3.8-flash">gemini-3.8-flash</option></select>'
  +'<button type="button" id="ainvKeySave" class="btn">Key save karo</button>'
  +'<button type="button" id="ainvKeyDel" class="btn">Key delete</button></div></details>'
  +'<details style="margin-top:10px"><summary style="cursor:pointer;font-weight:700">Sikhaye hue jawab</summary>'
  +'<div id="ainvLearned" style="margin:8px 0"></div></details>'
  +'</div>';
 var main=document.querySelector('main')||document.body;
 main.appendChild(section);
 /* nav entry */
 if(isAndroid){
   var side=$('sidebar');
   if(side&&!side.querySelector('[data-page=assistant]')){
     var b=document.createElement('button');b.className='nav';b.setAttribute('data-page','assistant');
     b.innerHTML='&#129302; AinV Ai';b.onclick=function(){openPage('assistant');};
     side.appendChild(b);
   }
 }else{
   var nav=$('mainNav');
   if(nav&&!nav.querySelector('[data-tab=assistantTab]')){
     var nb=document.createElement('button');nb.setAttribute('data-tab','assistantTab');
     nb.textContent='AinV Ai';nb.onclick=function(){openPage('assistant');};
     nav.appendChild(nb);
   }
 }
 /* home entry chip */
 var home=$(isAndroid?'page-home':'home');
 if(home&&!$('ainvHomeBtn')){
   var hb=document.createElement('button');hb.id='ainvHomeBtn';hb.type='button';hb.className='ainvChip';
   hb.style.cssText+='font-size:16px;padding:12px 18px;margin:10px 4px;color:#06231c;background:rgba(94,234,212,.35);font-weight:700';
   hb.innerHTML='&#129302; AinV Ai se kaam karwayen';
   hb.onclick=function(){openPage('assistant');};
   home.insertBefore(hb,home.firstChild);
 }
 Array.prototype.forEach.call(section.querySelectorAll('[data-ainv]'),function(ch){
   ch.onclick=function(){handle(ch.getAttribute('data-ainv'));};
 });
 function send(){var v=$('ainvInput').value;$('ainvInput').value='';handle(v);}
 $('ainvSend').onclick=send;
 $('ainvInput').addEventListener('keydown',function(e){if(e.key==='Enter')send();});
 $('ainvMic').onclick=function(){
   var SR=window.SpeechRecognition||window.webkitSpeechRecognition;
   if(!SR){say('Is device/browser mein voice typing available nahi hai. Likha kar command dein, main wahi kaam kar dungi.');return;}
   try{
     var rec=new SR();rec.lang='ur-PK';rec.interimResults=false;
     rec.onresult=function(e){var txt=e.results[0][0].transcript;$('ainvInput').value=txt;handle(txt);};
     rec.onerror=function(){say('Awaz samajh nahi aayi. Dobara bolen ya likh dein.');};
     rec.start();say('Sun rahi hun... bolen.');
   }catch(e){say('Mic shuru nahi hua. Likha kar command dein.');}
 };
 var modelSel=$('ainvModel');if(modelSel)modelSel.value=geminiModel();
 $('ainvKeySave').onclick=function(){
   var v=$('ainvKey').value.trim();
   if(!v){say('Pehle key paste karein, phir save dabayen.');return;}
   try{localStorage.setItem('ainv_gemini_key',v);localStorage.setItem('ainv_gemini_model',$('ainvModel').value);}catch(e){}
   $('ainvKey').value='';keyStatus();
   say('Key save ho gayi, sirf is device par. Ab koi bhi sawal poochhein, online jawab dungi.');
 };
 $('ainvKeyDel').onclick=function(){
   try{localStorage.removeItem('ainv_gemini_key');}catch(e){}
   $('ainvKey').value='';keyStatus();say('Key delete ho gayi. Online AI band hai, offline commands chalte rahenge.');
 };
 keyStatus();renderLearned();
 say('Main <b>AinV Ai</b> hun. Online sawal, scan, search, calculation - bolen ya likhein. Help ke liye "help" likhein.');
}
function wireLogoMenu(){
 var logo=document.querySelector('header .brandLogo')||document.querySelector('.brandLogo');
 if(!logo||logo.getAttribute('data-ainv-menu'))return;
 logo.setAttribute('data-ainv-menu','1');
 logo.setAttribute('role','button');
 logo.setAttribute('aria-label','Menu kholen');
 logo.setAttribute('title','Menu');
 logo.style.cursor='pointer';
 logo.onclick=function(){
   if(isAndroid&&typeof window.openSidebar==='function'){window.openSidebar();return;}
   var nav=$('mainNav');
   if(nav){nav.style.display=(nav.style.display==='none')?'':'none';}
 };
}
function init(){buildUI();wireLogoMenu();}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',function(){setTimeout(init,80);});
else setTimeout(init,80);
window.AinVAi={handle:handle,openPage:openPage,_test:{norm:norm,askGemini:askGemini,learnedList:learnedList,learnedAnswer:learnedAnswer,geminiModel:geminiModel}};
})();
""";
    }
}
