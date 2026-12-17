package com.netvora.app;

/** AinV Ai offline assistant script, same as assistant.js. */
public final class AssistantFeatures {
    private AssistantFeatures() {}
    public static String js() {
        return """
/* AinV Ai - inbuilt offline assistant for AinView v1.5.12.18 (original code).
   Rule-based command engine: performs real app actions (open pages, scan,
   search saved devices / Site Vault masked, calculations) and answers
   CCTV/network questions from a built-in knowledge base. No API key,
   no online AI, works offline on site. */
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
  var inp=$('nvSearch');
  if(inp){inp.value=q;inp.dispatchEvent(new Event('input',{bubbles:true}));}
 },350);
 return 'Site Vault khol diya hai aur "'+esc(q)+'" search laga di hai. Password wahan mask rahega; dekhna ho to vault mein PIN se unlock karke khud Show dabayen. Main chat mein password nahi dikhati.';
}
function helpText(){
 return 'Main <b>AinV Ai</b> hun, AinView ke andar offline assistant. Aise bol/likhein:<br>&bull; "scan karo"<br>&bull; "saved devices dikhao" ya "192.168.0.169 search karo"<br>&bull; "site vault mein Dar Al Buteen dhundo"<br>&bull; "10 camera 4MP bandwidth" / "16 camera 7 din recording disk"<br>&bull; "bandwidth page kholo" / "calculator kholo" / "update check karo"<br>&bull; "camera offline hai kya check karun"';
}
function handle(raw){
 var text=String(raw||'').trim();if(!text)return;
 userSay(text);
 var t=text.toLowerCase();
 var ip=(t.match(/\\b\\d{1,3}(?:\\.\\d{1,3}){3}\\b/)||[])[0];
 function done(html){say(html);}
 if(/^(help|madad|kya kar sakti|commands?)\\b/.test(t)||t==='?'){done(helpText());return;}
 if(/scan/.test(t)&&!/saved|vault/.test(t)){
   openPage('scanner');
   setTimeout(function(){
     var btn=$('nvScanBtn');
     if(btn){btn.click();say('Scanner khol kar scan shuru kar diya hai. Result isi page par aayega.');}
     else say('Scanner khol diya hai. Range check karke Scan dabayen.');
   },450);
   return;
 }
 if(/vault|site.*password|password.*site/.test(t)&&/(dhundo|search|find|dikhao|kholo|open)/.test(t)){
   var q=t.replace(/.*(?:vault|site vault)(?:\\s+mein|\\s+me)?\\s*/,'').replace(/\\b(dhundo|search karo|search|find|dikhao|kholo|open karo|open)\\b/g,'').trim();
   done(searchVault(q||text));return;
 }
 if(ip&&/(search|dhundo|find|saved|dikhao)/.test(t)){searchSaved(ip).then(done);return;}
 if(/saved/.test(t)){
   var q2=t.replace(/.*saved(?:\\s+devices?)?\\s*/,'').replace(/\\b(dikhao|search karo|search|dhundo|kholo|open)\\b/g,'').trim();
   if(q2&&q2.length>1){searchSaved(q2).then(done);}
   else{openPage('saved');done('Saved Devices khol diye hain.');}
   return;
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
 for(var j=0;j<KB.length;j++){if(KB[j][0].test(t)){done(KB[j][1]);return;}}
 done('Ye command samajh nahi aayi, main guess nahi karungi.<br>'+helpText());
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
  +'<p style="opacity:.85;margin:4px 0 10px">Offline inbuilt assistant. Bol kar ya likh kar kaam karwayen: scan, search, calculation, page kholna, CCTV/network sawal.</p>'
  +'<div id="ainvLog" style="max-height:46vh;overflow-y:auto;padding-right:4px"></div>'
  +'<div style="margin:8px 0">'
  +['Scan karo','Saved devices dikhao','10 camera 4MP bandwidth','Camera offline hai kya check karun','Update check karo'].map(function(c){
     return '<button type="button" class="ainvChip" data-ainv="'+esc(c)+'">'+esc(c)+'</button>';}).join('')
  +'</div>'
  +'<div style="display:flex;gap:8px;flex-wrap:wrap">'
  +'<input id="ainvInput" placeholder="Maslan: scan karo / 16 camera 7 din disk" style="flex:1;min-width:200px;padding:12px;border-radius:12px">'
  +'<button type="button" id="ainvMic" class="btn" title="Bol kar likhein">&#127908;</button>'
  +'<button type="button" id="ainvSend" class="btn">Bhejein</button></div></div>';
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
 say('Assalam-o-Alaikum, main <b>AinV Ai</b> hun. "scan karo" bolen, ya neeche chips dabayen. Help ke liye "help" likhein.');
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
window.AinVAi={handle:handle,openPage:openPage};
})();

""";
    }
}
