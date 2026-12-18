package com.netvora.app;

/** AinV Ai assistant script, same as assistant.js. */
public final class AssistantFeatures {
    private AssistantFeatures() {}
    public static String js() {
        return """
/* AinV Ai - inbuilt offline assistant for AinView v1.5.12.22 (original code).
   Online brain: Google Gemini API with the user's own free API key,
   stored only on this device and sent only to Google's Gemini endpoint.
   Offline: real app actions (open pages, scan, search saved devices /
   Site Vault masked, calculations), built-in CCTV/network knowledge,
   Roman Urdu spelling aliases, and user-taught answers (seekho:).
   Site Vault passwords are never sent to Gemini; shown in chat only masked, with Show/Copy after vault unlock. */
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
 assistant:{a:'assistant',d:'assistantTab',label:'AinV Ai'},
 aisettings:{a:'aisettings',d:'aisettingsTab',label:'Ai Settings'}
};
function openPage(key){
 var p=PAGES[key];if(!p)return false;
 if(isAndroid){
   if(key==='bandwidth'&&!$('page-bandwidth')&&typeof window.tab==='function'){window.tab('bandwidthTab',document.querySelector('[data-tab=bandwidthTab]'));return true;}
   if(typeof window.go==='function'&&$('page-'+p.a)){window.go(p.a);return true;}
   if(typeof window.tab==='function'&&$(p.d)){window.tab(p.d,document.querySelector('[data-tab='+p.d+']'));return true;}
 }else{
   if(key==='assistant'){var fp=$('assistantTab');if(fp){fp.style.display='block';var inp=$('ainvInput');if(inp)inp.focus();return true;}}
   if(typeof window.tab==='function'&&$(p.d)){window.tab(p.d,document.querySelector('[data-tab='+p.d+']'));return true;}
 }
 return false;
}
/* Voice note: record -> voice bubble -> transcript -> same routing ->
   voice reply bubble (TTS). Passwords kabhi bolay nahi jate. */
var VOICE_REPLY=false, SPEAK_TEXTS={}, SPEAK_SEQ=0;
function fmtDur(sec){sec=Math.max(0,Math.round(sec||0));return Math.floor(sec/60)+':'+('0'+(sec%60)).slice(-2);}
function detectLang(text){
 if(typeof LANG!=='undefined'&&LANG==='en')return 'en-US';
 if(typeof LANG!=='undefined'&&(LANG==='roman'||LANG==='ur'))return 'ur-PK';
 if(/[\\u0600-\\u06FF]/.test(text))return 'ur-PK';
 if(/\\b(hai|karo|kar|ka|ki|ke|mein|nahi|batao|check|slow|laptop|camera|password|site|dhundo|dikhao|kholo|haan|theek|awaz|bolen|sunen|chahiye|kya|aur|bhi)\\b/i.test(text))return 'ur-PK';
 return 'en-US';
}
function spokenText(html){
 var txt=plainText(html).replace(/\\s+/g,' ').trim();
 if(/Password:|••••|Copy Password/.test(txt)){
   return 'Password mil gaya hai. Password chat mein likha hai, Show dabaa kar dekh lein. Main password bolti nahi hun.';
 }
 return txt.replace(/Show|Copy Password|Copy ho gaya/g,'').replace(/\\s+/g,' ').trim().slice(0,600);
}
function speakNow(text){
 if(!text)return;
 var lang=detectLang(text);
 try{
  if(isAndroid&&window.Android&&Android.speakText){Android.speakText(text,lang);return;}
  if(window.speechSynthesis){
    window.speechSynthesis.cancel();
    var u=new SpeechSynthesisUtterance(text);u.lang=lang;u.rate=0.98;
    var vs=window.speechSynthesis.getVoices()||[];
    for(var i=0;i<vs.length;i++){if(vs[i].lang&&vs[i].lang.toLowerCase().indexOf(lang.slice(0,2))===0){u.voice=vs[i];break;}}
    window.speechSynthesis.speak(u);
  }
 }catch(e){}
}
function stopSpeak(){
 try{
  if(isAndroid&&window.Android&&Android.stopSpeak)Android.stopSpeak();
  if(window.speechSynthesis)window.speechSynthesis.cancel();
 }catch(e){}
}
function waveBars(seed){
 var out='',x=seed||7;
 for(var i=0;i<26;i++){x=(x*37+11)%97;var h=6+(x%20);
  out+='<span style="display:inline-block;width:3px;height:'+h+'px;margin-right:2px;border-radius:2px;background:currentColor;opacity:.75;vertical-align:middle"></span>';}
 return out;
}
var PLAY_SVG='<svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M8 5v14l11-7z"/></svg>';
var PAUSE_SVG='<svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><rect x="6" y="5" width="4" height="14"/><rect x="14" y="5" width="4" height="14"/></svg>';
function voiceBubble(opts){
 var log=$('ainvLog');if(!log)return null;
 var mine=!!opts.mine;
 var d=document.createElement('div');
 d.className='ainvVoiceNote';
 d.style.cssText=(mine?'background:rgba(212,175,55,.14);border:1px solid rgba(212,175,55,.35);margin:8px 0 8px 40px;':'background:rgba(14,116,144,.18);border:1px solid rgba(45,212,191,.35);margin:8px 48px 8px 0;')+'border-radius:14px;padding:11px 13px;line-height:1.5';
 var secs=opts.seconds||Math.max(2,Math.round(String(opts.text||'').split(/\\s+/).length/2.4));
 d.innerHTML='<b style="color:'+(mine?'#facc15':'#5eead4')+'">'+(mine?translateText('Aap'):'AinV Ai')+'</b>'
  +'<div style="display:flex;align-items:center;gap:10px;margin-top:4px">'
  +'<button type="button" class="ainvVnPlay" aria-label="Voice note play karein" style="width:42px;height:42px;border-radius:50%;flex:none;display:flex;align-items:center;justify-content:center;cursor:pointer;color:#06231c;background:#5eead4;border:none">'+PLAY_SVG+'</button>'
  +'<span style="flex:1;min-width:0;color:'+(mine?'#facc15':'#5eead4')+';white-space:nowrap;overflow:hidden">'+waveBars(opts.seed)+'</span>'
  +'<span style="font-size:13px;opacity:.85">'+fmtDur(secs)+'</span></div>'
  +(opts.transcript?'<div style="font-size:13px;opacity:.8;margin-top:6px">'+esc(opts.transcript)+'</div>':'');
 log.appendChild(d);log.scrollTop=log.scrollHeight;
 var btn=d.querySelector('.ainvVnPlay'),audio=null,playing=false,timer=null;
 function setPlay(on){playing=on;btn.innerHTML=on?PAUSE_SVG:PLAY_SVG;btn.setAttribute('aria-label',on?'Voice note roken':'Voice note play karein');}
 btn.onclick=function(){
  if(playing){if(audio)audio.pause();stopSpeak();if(timer)clearTimeout(timer);setPlay(false);return;}
  setPlay(true);
  if(opts.audioUrl){
    if(!audio){audio=new Audio(opts.audioUrl);audio.onended=function(){setPlay(false);};}
    audio.currentTime=0;audio.play().catch(function(){setPlay(false);});
  }else{
    speakNow(opts.text||'');
    timer=setTimeout(function(){setPlay(false);},Math.max(1500,secs*1000));
  }
 };
 return {el:d,play:function(){if(!playing)btn.onclick();}};
}
function isInterim(html){return /soch rahi|check kar rahi|Kar rahi hun/.test(plainText(html));}
function say(html){
 html=translateText(html);
 var log=$('ainvLog');if(!log)return;
 var d=document.createElement('div');
 d.style.cssText='background:rgba(14,116,144,.18);border:1px solid rgba(45,212,191,.35);border-radius:14px;padding:11px 13px;margin:8px 48px 8px 0;line-height:1.55';
 var sid='s'+(++SPEAK_SEQ);SPEAK_TEXTS[sid]=spokenText(html);
 d.innerHTML='<b style="color:#5eead4">AinV Ai</b> <button type="button" class="ainvSpeakBtn" data-ainv-speak="'+sid+'" aria-label="Awaz sunen" title="Awaz sunen" style="float:right;width:32px;height:32px;border-radius:50%;cursor:pointer;color:#5eead4;background:rgba(14,116,144,.35);border:1px solid rgba(45,212,191,.55)"><svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M3 9v6h4l5 5V4L7 9H3z"/><path d="M16 8a5 5 0 0 1 0 8" fill="none" stroke="currentColor" stroke-width="2"/></svg></button><br>'+html;
 log.appendChild(d);
 var sb=d.querySelector('[data-ainv-speak]');
 if(sb)sb.onclick=function(){speakNow(SPEAK_TEXTS[sb.getAttribute('data-ainv-speak')]);};
 log.scrollTop=log.scrollHeight;
 if(VOICE_REPLY&&!isInterim(html)){
   VOICE_REPLY=false;
   var vb=voiceBubble({mine:false,text:SPEAK_TEXTS[sid],seed:13});
   if(vb)vb.play();
 }
}
function userSay(text){
 var log=$('ainvLog');if(!log)return;
 var d=document.createElement('div');
 d.style.cssText='background:rgba(212,175,55,.14);border:1px solid rgba(212,175,55,.35);border-radius:14px;padding:11px 13px;margin:8px 0 8px 40px;line-height:1.55';
 d.innerHTML='<b style="color:#facc15">'+translateText('Aap')+'</b><br>'+esc(text);
 log.appendChild(d);log.scrollTop=log.scrollHeight;
}
var CTX={lastMatches:[],lastEntry:null,lastQuery:'',history:[],pendingAction:null};
function plainText(html){var d=document.createElement('div');d.innerHTML=html;return d.textContent||'';}
/* Roman Urdu spelling aliases: user ki boli samjho, har spelling. */
function norm(t){
 t=' '+String(t||'').toLowerCase()+' ';
 t=t.replace(/\\b(dhondo|dhoondo|dhoondho|dhondho)\\b/g,'dhundo');
 t=t.replace(/\\b(dikha do|dikha dein|dikha den)\\b/g,'dikhao');
 t=t.replace(/\\b(kar do|kar dein|kar den|kardo)\\b/g,'karo');
 t=t.replace(/\\b(khol do|khol dein|kholdo)\\b/g,'kholo');
 t=t.replace(/\\b(men|me|mai)\\b/g,'mein');
 t=t.replace(/\\b(bata do|bata dein|btao|btado)\\b/g,'batao');
 t=t.replace(/\\b(kia|kyaa)\\b/g,'kya');
 t=t.replace(/\\b(check kar k|check karke|check kar ke)\\b/g,'check karke');
 t=t.replace(/\\b(app k andar|app ke andar|andar check)\\b/g,'');
 t=t.replace(/\\b(mujhe|mujhy|zara|please|plz)\\b/g,'');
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
 var msg=geminiKey()?(translateText('Online AI on hai')+' (model: '+geminiModel()+'). '+translateText('Key is device par save hai.')):(translateText('Online AI off hai')+': '+translateText('Ai Settings page par apni free Gemini API key dalen.'));
 var el=$('ainvKeyStatus');if(el)el.textContent=msg;
 var st=$('ainvOnlineStatus');if(st){st.textContent=geminiKey()?'● Online':'○ Offline';st.style.color=geminiKey()?'#5eead4':'#facc15';}
}
function offlineContext(){
 return savedDevices().then(function(list){
   return 'Offline data summary (passwords kabhi share nahi hote): saved devices '+list.length+', sikhaye hue jawab '+learnedList().length+'.';
 }).catch(function(){return '';});
}
function geminiCall(model,text,useSearch,ctx){
 var body={
  systemInstruction:{parts:[{text:'Tum AinV Ai ho, AinView app ke andar CCTV, networking aur access control ke assistant. '+(LANG==='en'?'Reply in English.':LANG==='ur'?'Reply in Urdu script.':'Reply in Roman Urdu.')+' Greeting waisa hi do jaisa user ne diya: Hi/Hello ka jawab Hi/Hello, Salam/Assalam-o-Alaikum ka jawab Walaikum Assalam; ghalat greeting kabhi mat do. Short, saaf aur practical jawab do. Pichli baat ka context samjho, sawal ka seedha jawab pehle do. Site par kaam karne wale technician ki madad karo. Password crack ya bypass kabhi mat batao; sirf official reset tareeqa batao. '+ctx}]},
  contents:CTX.history.slice(-6).concat([{role:'user',parts:[{text:text}]}])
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
   return Promise.resolve('Online jawab ke liye Gemini API key chahiye. Sidebar mein Ai Settings page par apni free key dalen (aistudio.google.com/apikey se banti hai, card nahi chahiye). Tab tak offline commands chalte rahenge: "scan karo", "al ghurair ka password batao", "seekho: sawal = jawab".');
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
   if(res.status===400||res.status===401||res.status===403)return 'Gemini API key ghalat ya band lagti hai. Ai Settings page mein key dobara check karke dalen.';
   if(res.status===429)return 'Aaj ki free limit khatam ho gayi hai. Kal dobara try karein, ya AI Studio mein quota check karein.';
   return 'Online AI se jawab nahi aaya (error '+res.status+'). Internet check karke dobara try karein.';
  });
 }).catch(function(){
   return 'Internet tak nahi pohanch saka. Connection check karein; offline commands phir bhi chalte rahenge.';
 });
}
/* Voice note samajhna: transcript pehle, na mile to Gemini audio (apni key). */
function geminiTranscribe(b64,mime){
 if(!b64||!geminiKey())return Promise.resolve('');
 return fetch('https://generativelanguage.googleapis.com/v1beta/models/'+geminiModel()+':generateContent',{
  method:'POST',headers:{'Content-Type':'application/json','x-goog-api-key':geminiKey()},
  body:JSON.stringify({contents:[{role:'user',parts:[{inlineData:{mimeType:mime||'audio/mp4',data:b64}},{text:'Is voice note ko bilkul waisa hi likho jaisa bola gaya hai. Roman Urdu ya English, jo boli gayi ho wahi. Sirf transcript do, koi extra baat nahi.'}]}]})
 }).then(function(r){return r.json();}).then(function(j){
  var c=j&&j.candidates&&j.candidates[0];var parts=c&&c.content&&c.content.parts||[];
  return parts.map(function(x){return x.text||'';}).join('').trim();
 }).catch(function(){return '';});
}
function handleVoiceNote(audioUrl,seconds,transcript,b64,mime){
 transcript=String(transcript||'').trim();
 function go(txt){
  voiceBubble({mine:true,audioUrl:audioUrl,seconds:seconds,transcript:txt,seed:7});
  if(txt){handle(txt,{voice:true});}
  else{
    VOICE_REPLY=true;
    say('Awaz samajh nahi aayi. Dobara voice note bhejen ya likh dein.');
  }
 }
 if(transcript){go(transcript);return;}
 if(b64&&geminiKey()&&navigator.onLine!==false){
   geminiTranscribe(b64,mime).then(go);
 }else go('');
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
 [/reset|bhool gaya|bhool gaye|forgot|lost password|password yaad nahi/, 'Password reset sirf official tareeqay se hota hai:<br><b>Hikvision:</b> SADP/HiTools mein Forgot Password, XML/QR export, supplier ko bhejein, key mile to wahi apply karein.<br><b>Dahua:</b> ConfigTool/DMSS QR ya NVR local Forgot Password flow.<br><b>UNV:</b> EZTools QR/email code.<br>AinView Device Reset page request tayyar kar deta hai. Main password crack ya bypass nahi karti.'],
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
function vaultState(){
 try{return (window.NetvoraVaultUI&&window.NetvoraVaultUI._state)||null;}catch(e){return null;}
}
function prefillVaultSearch(q){
 var inputs=document.querySelectorAll('#nvSearch');
 for(var i=0;i<inputs.length;i++){inputs[i].value=q;}
 if(window.NetvoraVaultUI&&typeof window.NetvoraVaultUI.renderEntries==='function'){
   try{window.NetvoraVaultUI.renderEntries(q);}catch(e){}
 }
}
var VAULT_STOP={site:1,vault:1,mein:1,check:1,karke:1,karo:1,batao:1,password:1,username:1,user:1,kya:1,hai:1,ka:1,ki:1,ke:1,dhundo:1,search:1,find:1,dikhao:1,kholo:1,open:1,app:1,andar:1,nvr:1,dvr:1,camera:1,cam:1,device:1,ip:1,address:1,aur:1,bhi:1,ye:1,wo:1,is:1,us:1,wala:1,wali:1,please:1};
function extractVaultQuery(t){
 return t.split(/\\s+/).filter(function(w){return w&&!VAULT_STOP[w];}).join(' ').trim();
}
function entryHay(e){
 return [e.site,e.location,e.deviceType,e.deviceName,e.username,e.ip,e.notes].filter(Boolean).join(' ').toLowerCase();
}
function vaultMatches(q,t){
 var st=vaultState();if(!st||!st.pin)return null;
 var tokens=q.split(/\\s+/).filter(Boolean);
 var dev=/\\bnvr\\b/.test(t)?'nvr':/\\bdvr\\b/.test(t)?'dvr':/\\b(camera|cam)\\b/.test(t)?'camera':'';
 var scored=[];
 (st.entries||[]).forEach(function(e){
   var hay=entryHay(e),site=String(e.site||'').toLowerCase(),score=0;
   if(q&&site.indexOf(q)>=0)score+=10;
   tokens.forEach(function(tok){if(hay.indexOf(tok)>=0)score+=3;else if(tok.length>3&&hay.indexOf(tok.slice(0,tok.length-1))>=0)score+=1;});
   if(tokens.length&&score===0)return;
   if(dev&&hay.indexOf(dev)>=0)score+=4;
   scored.push({e:e,score:score});
 });
 scored.sort(function(a,b){return b.score-a.score;});
 if(scored.length&&tokens.length){
   var top=scored[0].score;
   scored=scored.filter(function(x){return x.score>=Math.max(3,top-4);});
 }
 return scored.map(function(x){return x.e;});
}
function entryAnswer(e){
 CTX.lastEntry=e;
 var html='<b>'+esc(e.site)+'</b>'+(e.deviceType?' ('+esc(e.deviceType)+')':'')+'<br>';
 if(e.deviceName)html+='Device: '+esc(e.deviceName)+'<br>';
 if(e.location)html+='Location: '+esc(e.location)+'<br>';
 if(e.ip)html+='IP: <b>'+esc(e.ip)+'</b><br>';
 if(e.username)html+='Username: <b>'+esc(e.username)+'</b><br>';
 if(e.password){
   html+='Password: <b class="ainvPw">••••••••</b> '
     +'<button type="button" class="ainvChip" data-ainv-show="1">Show</button>'
     +'<button type="button" class="ainvChip" data-ainv-copy="1">Copy Password</button>';
 }
 return html;
}
function wireEntryButtons(){
 var log=$('ainvLog');if(!log)return;
 var shows=log.querySelectorAll('[data-ainv-show]:not([data-wired])');
 Array.prototype.forEach.call(shows,function(b){
   b.setAttribute('data-wired','1');
   b.onclick=function(){
     var span=b.parentNode.querySelector('.ainvPw');
     if(span&&CTX.lastEntry){var hidden=span.textContent.indexOf('•')>=0;span.textContent=hidden?CTX.lastEntry.password:'••••••••';b.textContent=hidden?'Hide':'Show';}
   };
 });
 var copies=log.querySelectorAll('[data-ainv-copy]:not([data-wired])');
 Array.prototype.forEach.call(copies,function(b){
   b.setAttribute('data-wired','1');
   b.onclick=function(){
     if(!CTX.lastEntry)return;
     var v=CTX.lastEntry.password;
     if(window.Android&&Android.copyText)Android.copyText(v);
     else if(navigator.clipboard&&navigator.clipboard.writeText)navigator.clipboard.writeText(v);
     b.textContent='Copy ho gaya';
   };
 });
}
function vaultLookup(t){
 var q=extractVaultQuery(t);
 CTX.lastQuery=q;
 var st=vaultState();
 if(!st||!st.pin){
   openPage('vault');
   setTimeout(function(){prefillVaultSearch(q);},400);
   return 'Vault locked hai, PIN se kholo phir bataungi. Site Vault khol diya hai'+(q?' aur "'+esc(q)+'" search laga di hai':'')+'. Vault khulne ke baad yahi sawal dobara poochh lena, jawab chat mein dungi.';
 }
 if(!q){
   return 'Kis site ka check karun? Naam batao, maslan: "site vault mein al ghurair dhundo" ya "bcg ka password batao". Vault mein '+(st.entries||[]).length+' entries hain.';
 }
 prefillVaultSearch(q);
 var matches=vaultMatches(q,t)||[];
 CTX.lastMatches=matches;
 if(!matches.length){
   return 'Vault mein "'+esc(q)+'" nahi mila. Naam ki spelling check karo, ya site ka koi aur lafz batao. Vault search mein "'+esc(q)+'" laga diya hai.';
 }
 if(matches.length===1){
   return 'Mil gaya:<br>'+entryAnswer(matches[0]);
 }
 return 'Vault mein "'+esc(q)+'" ki '+matches.length+' entries mili hain, konsi wali?<br>'
   +matches.slice(0,8).map(function(e,i){
     return (i+1)+') <b>'+esc(e.site)+'</b>'+(e.deviceType?' ('+esc(e.deviceType)+')':'')+(e.username?' — '+esc(e.username):'')+(e.ip?' — '+esc(e.ip):'');
   }).join('<br>')
   +'<br>"pehla wala" ya number bol do, usi ka password bata dungi.';
}
function searchVault(q){return vaultLookup('site vault mein '+q+' dhundo');}
function helpText(){
 return 'Main <b>AinV Ai</b> hun. Online hoon to Gemini se soch kar aur search karke jawab deti hun; offline app ka data dhundti hun.<br>&bull; "scan karo"<br>&bull; "saved devices dikhao" ya "192.168.0.169 search karo"<br>&bull; "site vault men al ghurair dhondo" (har spelling chalegi)<br>&bull; "10 camera 4MP bandwidth" / "16 camera 7 din recording disk"<br>&bull; "seekho: gate camera ka IP = 192.168.1.64"<br>&bull; "laptop slow hai check karo" / "chrome open nahi ho raha check karo" (laptop par)<br>&bull; "vlc install karo" / "ye file delete karo" - pehle confirm karungi<br>&bull; Koi bhi CCTV/network sawal online poochhein';
}
/* Laptop control (desktop only): diagnose bina confirm, action confirm ke baad.
   Whitelist actions backend mein hain; Gemini output se kabhi command nahi chalti. */
function laptopPost(path,body){
 return fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body||{})})
  .then(function(r){return r.json();});
}
function laptopOnly(){return 'Ye laptop wala kaam hai Mussawar, phone se nahi hoga. Laptop par AinView khol kar AinV Ai ko yahi bolo, main wahan check karke bata dungi.';}
function fmtDiagnose(d){
 var h='<b>Laptop diagnosis</b><br>';
 if(d.os)h+='System: '+esc(d.os)+'<br>';
 if(d.cpu_pct!=null)h+='CPU load: <b>'+esc(d.cpu_pct)+'%</b> ('+esc(d.cpu_cores)+' cores)<br>';
 else if(d.load)h+='CPU load average: <b>'+esc(d.load.join(', '))+'</b> ('+esc(d.cpu_cores)+' cores)<br>';
 if(d.ram_total_gb)h+='RAM: <b>'+esc(d.ram_total_gb-d.ram_free_gb)+' / '+esc(d.ram_total_gb)+' GB</b> use ('+esc(d.ram_used_pct)+'%)<br>';
 if(d.disk&&d.disk.total_gb)h+='Disk: <b>'+esc(d.disk.free_gb)+' GB free</b> / '+esc(d.disk.total_gb)+' GB ('+esc(d.disk.used_pct)+'% full)<br>';
 if(d.battery_pct)h+='Battery: <b>'+esc(d.battery_pct)+'%</b><br>';
 if(d.startup_count)h+='Startup programs: '+esc(d.startup_count)+'<br>';
 if(d.top&&d.top.length)h+='Sab se zyada load walay program:<br>'+d.top.map(function(p){return '&bull; <b>'+esc(p.name)+'</b> — RAM '+esc(p.ram_mb)+' MB'+(p.cpu_pct?' , CPU '+esc(p.cpu_pct)+'%':'');}).join('<br>')+'<br>';
 if(d.notes&&d.notes.length)h+='<b>Natija:</b> '+esc(d.notes.join(' '));
 return h;
}
function confirmAction(action,target,label){
 CTX.pendingAction={action:action,target:target};
 return label+'<br><b>Kar dun?</b> "haan" bolo to karungi, "nahi" bolo to ruk jaungi.';
}
function laptopRoute(t,text){
 var m;
 if(/\\b(laptop|pc|computer|system)\\b/.test(t)&&/(slow|hang|check|diagnos|error|masla|theek|tez)/.test(t)&&!/install|uninstall|delete/.test(t)){
   if(isAndroid)return laptopOnly();
   say('Laptop check kar rahi hun...');
   laptopPost('/api/laptop/diagnose').then(function(d){say(fmtDiagnose(d));})
    .catch(function(){say('Laptop diagnosis nahi ho saka. AinView dobara khol kar try karo.');});
   return '';
 }
 if(/(network|internet|wifi|wi-fi).*(check|slow|nahi|masla)|check.*(network|internet|wifi)/.test(t)){
   if(isAndroid)return laptopOnly();
   say('Network check kar rahi hun...');
   laptopPost('/api/laptop/network').then(function(d){
     say('<b>Network check</b><br>'+(d.ip?'Laptop IP: <b>'+esc(d.ip)+'</b><br>':'')+(d.gateway?'Gateway: <b>'+esc(d.gateway)+'</b>'+(d.gateway_ms>=0?' ('+esc(d.gateway_ms)+' ms)':' (reply nahi)')+'<br>':'')+(d.ssid?'Wi-Fi: <b>'+esc(d.ssid)+'</b>'+(d.signal?' signal '+esc(d.signal):'')+'<br>':'')+(d.interface?'Interface: '+esc(d.interface)+'<br>':'')+'Internet ping: <b>'+(d.internet_ms>=0?esc(d.internet_ms)+' ms':'reply nahi')+'</b><br>'+esc(d.message||''));
   }).catch(function(){say('Network check nahi ho saka.');});
   return '';
 }
 m=t.match(/^(.+?)\\s+(?:app\\s+)?(?:open nahi ho raha|open nahi hota|nahi khul raha|error aa raha hai|error check karo|check karo)$/);
 if(m&&!/laptop|pc|computer|camera|nvr|site|vault/.test(m[1])){
   if(isAndroid)return laptopOnly();
   var appName=m[1].replace(/\\b(app|software|program)\\b/g,'').trim();
   say(esc(appName)+' check kar rahi hun...');
   laptopPost('/api/laptop/app-check',{name:appName}).then(function(d){say(esc(d.message||'Check ho gaya.'));})
    .catch(function(){say('App check nahi ho saka.');});
   return '';
 }
 m=t.match(/^(.+?)\\s+install\\s+karo$/)||text.match(/install\\s+(?:karo|kar do)\\s*:?\\s*(.+)$/i)||text.match(/^install\\s+(.+)$/i);
""" + """
 if(/install/.test(t)&&!/uninstall/.test(t)&&m){
   if(isAndroid)return laptopOnly();
   var ins=m[1].replace(/\\b(karo|kar do|please)\\b/gi,'').trim();
   if(ins)return confirmAction('install',ins,'<b>'+esc(ins)+'</b> laptop par install karungi (winget se). Windows admin permission mange to Yes dabana hoga.');
 }
 m=t.match(/^(.+?)\\s+uninstall\\s+karo$/)||text.match(/uninstall\\s+(?:karo|kar do)\\s*:?\\s*(.+)$/i)||text.match(/^uninstall\\s+(.+)$/i);
 if(/uninstall/.test(t)&&m){
   if(isAndroid)return laptopOnly();
   var un=m[1].replace(/\\b(karo|kar do|please)\\b/gi,'').trim();
   if(un)return confirmAction('uninstall',un,'<b>'+esc(un)+'</b> laptop se uninstall karungi.');
 }
 m=text.match(/(https?:\\/\\/\\S+)/);
 if(m&&/download/.test(t)){
   if(isAndroid)return laptopOnly();
   return confirmAction('download',m[1],'Ye file laptop ke Downloads folder mein download karungi:<br>'+esc(m[1]));
 }
 m=text.match(/delete\\s+(?:karo|kar do)?\\s*:?\\s*(.+)$/i);
 if(/delete/.test(t)&&m){
   if(isAndroid)return laptopOnly();
   var del=m[1].trim();
   return confirmAction('delete',del,'Ye delete karke Recycle Bin mein bhejungi:<br><b>'+esc(del)+'</b>');
 }
 m=t.match(/^(.+?)\\s+(?:band karo|kill karo|close karo)$/);
 if(m&&!/camera|nvr|vault|chat/.test(m[1])){
   if(isAndroid)return laptopOnly();
   return confirmAction('kill',m[1].trim(),'<b>'+esc(m[1].trim())+'</b> program band karungi. Us mein unsaved kaam ho to wo ja sakta hai.');
 }
 m=text.match(/^(?:open|kholo)\\s+(.+)$/i);
 if(m&&!/vault|scanner|saved|bandwidth|calculator|batch|reset|home|site/.test(t)){
   if(isAndroid)return laptopOnly();
   var op=m[1].trim();
   say(esc(op)+' khol rahi hun...');
   laptopPost('/api/laptop/action',{action:'open',target:op}).then(function(d){say(esc(d.message||'Ho gaya.'));})
    .catch(function(){say('Open nahi ho saka.');});
   return '';
 }
 return null;
}
function handle(raw,opts){
 var text=String(raw||'').trim();if(!text)return;
 if(!(opts&&opts.voice))userSay(text);
 if(opts&&opts.voice)VOICE_REPLY=true;
 var t=norm(text);
 var ip=(t.match(/\\b\\d{1,3}(?:\\.\\d{1,3}){3}\\b/)||[])[0];
 function done(html){say(html);wireEntryButtons();
   if(html.indexOf('Password:')<0&&html.indexOf('vault')<0){
     CTX.history.push({role:'user',parts:[{text:text}]});
     CTX.history.push({role:'model',parts:[{text:plainText(html).slice(0,600)}]});
     CTX.history=CTX.history.slice(-8);
   }
 }
 if(CTX.pendingAction){
   if(/^(haan|ha|yes|kar do|karo|ok|theek hai)\\b/.test(t)){
     var pa=CTX.pendingAction;CTX.pendingAction=null;
     say('Kar rahi hun, thoda intezaar karo...');
     laptopPost('/api/laptop/action',{action:pa.action,target:pa.target,confirm:true})
       .then(function(d){done(esc(d.message||'Ho gaya.'));})
       .catch(function(){done('Kaam nahi ho saka. Laptop par AinView chal raha hai ya nahi check karo.');});
     return;
   }
   if(/^(nahi|na|no|ruk|mat karo|cancel)\\b/.test(t)){CTX.pendingAction=null;done('Theek hai, nahi kiya.');return;}
 }
 var laptopAns=laptopRoute(t,text);
 if(laptopAns!==null){if(laptopAns)done(laptopAns);return;}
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
 var learnedFirst=learnedAnswer(t);
 if(learnedFirst){done(esc(learnedFirst).replace(/\\n/g,'<br>'));return;}
 var pick=t.match(/\\b(pehla|pehli|dusra|dusri|teesra|teesri|chautha|1|2|3|4)\\b.*\\b(wala|wali|number)?\\b/);
 if(CTX.lastMatches.length>1&&/^(pehla|pehli|dusra|dusri|teesra|teesri|chautha|1|2|3|4)\\b/.test(t)){
   var idxMap={pehla:0,pehli:0,dusra:1,dusri:1,teesra:2,teesri:2,chautha:3,'1':0,'2':1,'3':2,'4':3};
   var pi=idxMap[t.split(/\\s+/)[0]];
   if(pi!=null&&CTX.lastMatches[pi]){done(entryAnswer(CTX.lastMatches[pi]));return;}
 }
 if(CTX.lastEntry&&!/reset|bhool|forgot/.test(t)&&/^(aur\\s+)?(username|user|ip|password|location|device)\\b/.test(t)){
   var le=CTX.lastEntry;
   if(/username|user/.test(t)&&le.username){done('<b>'+esc(le.site)+'</b> ka username: <b>'+esc(le.username)+'</b>');return;}
   if(/\\bip\\b/.test(t)&&le.ip){done('<b>'+esc(le.site)+'</b> ka IP: <b>'+esc(le.ip)+'</b>');return;}
   if(/password/.test(t)){done(entryAnswer(le));return;}
 }
 if(/dusra password|doosra password|aur password|baqi entries/.test(t)&&CTX.lastMatches.length>1){
   var others=CTX.lastMatches.filter(function(e){return e!==CTX.lastEntry;});
   if(others.length===1){done(entryAnswer(others[0]));return;}
   if(others.length>1){CTX.lastMatches=others;done('Baqi entries:<br>'+others.map(function(e,i){return (i+1)+') <b>'+esc(e.site)+'</b>'+(e.username?' — '+esc(e.username):'');}).join('<br>')+'<br>Number bol do.');return;}
 }
 var isReset=/reset|bhool gaya|bhool gaye|forgot|lost|yaad nahi/.test(t);
 var vaultIntent=!isReset&&(/vault/.test(t)||((/password|username/.test(t))&&(extractVaultQuery(t).length>1||/batao|kya hai|check/.test(t)))||(/site/.test(t)&&/password|username|ip/.test(t)));
 if(vaultIntent){done(vaultLookup(t));return;}
 if(/password/.test(t)&&!isReset&&/kya hai|batao/.test(t)&&!extractVaultQuery(t)){
   done(CTX.lastEntry?entryAnswer(CTX.lastEntry):'Kis site ka password? Site ka naam batao, maslan: "al ghurair ka password batao". Vault mein dhund kar chat mein jawab dungi.');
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
     searchSaved(gq).then(function(r){done(r+'<br>'+vaultLookup('site vault mein '+gq+' dhundo'));});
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

/* i18n: poora system English default. Language setting se Roman Urdu ya
   Urdu (script, RTL) chuna ja sakta hai; choice device par save hoti hai.
   Device/site data kabhi translate nahi hota - sirf UI labels/phrases. */
var LANG='en';
try{LANG=localStorage.getItem('ainv_lang')||'en';}catch(e){}
if(['en','roman','ur'].indexOf(LANG)<0)LANG='en';
var I18N=[
 ['Home','Home','ہوم'],['IP Scanner','IP Scanner','آئی پی اسکینر'],['Saved Devices','Saved Devices','محفوظ ڈیوائسز'],
 ['Site Vault','Site Vault','سائٹ والٹ'],['Bandwidth / Load','Bandwidth / Load','بینڈوڈتھ / لوڈ'],
 ['Calculator','Calculator','کیلکولیٹر'],['Batch IP Plan','Batch IP Plan','بیچ آئی پی پلان'],
 ['Device Reset','Device Reset','ڈیوائس ری سیٹ'],['NVR Camera Passwords','NVR Camera Passwords','این وی آر کیمرہ پاس ورڈ'],
 ['Site Memory','Site Memory','سائٹ میموری'],['Check Update','Check Update','اپڈیٹ چیک کریں'],
 ['Ai Settings','Ai Settings','اے آئی سیٹنگز'],['Language','Language','زبان'],['Settings','Settings','سیٹنگز'],
 ['Device Management','Device Management','ڈیوائس مینجمنٹ'],['Search','Search','تلاش'],['Scan','Scan','اسکین'],
 ['Save','Save','محفوظ کریں'],['Saved','Saved','محفوظ'],['Already Saved','Already Saved','پہلے سے محفوظ'],
 ['Delete','Delete','حذف کریں'],['Copy Password','Copy Password','پاس ورڈ کاپی کریں'],['Copy User','Copy User','یوزر کاپی کریں'],
 ['Show Password','Show Password','پاس ورڈ دکھائیں'],['Hide Password','Hide Password','پاس ورڈ چھپائیں'],
 ['Show','Show','دکھائیں'],['Hide','Hide','چھپائیں'],['Lock Vault','Lock Vault','والٹ بند کریں'],
 ['Unlock','Unlock','کھولیں'],['Import','Import','درآمد'],['Export CSV','Export CSV','CSV برآمد'],
 ['Free IPs','Free IPs','خالی آئی پی'],['Current Subnet','Current Subnet','موجودہ سب نیٹ'],
 ['Specified Range','Specified Range','مخصوص رینج'],['Start IP','Start IP','شروع آئی پی'],['End IP','End IP','آخر آئی پی'],
 ['Calculate','Calculate','حساب کریں'],['Username','Username','یوزر نام'],['Password','Password','پاس ورڈ'],
 ['Device Type','Device Type','ڈیوائس کی قسم'],['Device name','Device name','ڈیوائس کا نام'],
 ['Location','Location','مقام'],['Online','Online','آن لائن'],['Offline','Offline','آف لائن'],
 ['Message','Message','پیغام'],['You','Aap','آپ'],['Save Key','Key save karo','کی محفوظ کریں'],
 ['Delete Key','Key delete','کی حذف کریں'],['Learned answers','Sikhaye hue jawab','سکھائے ہوئے جواب'],
 ['Online AI (Gemini API key)','Online AI (Gemini API key)','آن لائن اے آئی (Gemini API key)'],
 ['Paste Gemini API key here','Gemini API key yahan paste karein','Gemini API key یہاں پیسٹ کریں'],
 ['Voice note','Voice note','وائس نوٹ'],['Minimize','Minimize','چھوٹا کریں'],['Close','Close','بند کریں'],
 ['Faults','Faults','خرابیاں'],['Channels','Channels','چینلز'],['Cameras','Cameras','کیمرے'],
 ['Add device','Add device','ڈیوائس شامل کریں'],['Clear','Clear','صاف کریں'],['Cancel','Cancel','منسوخ'],
 ['Download Update (APK)','Download Update (APK)','اپڈیٹ ڈاؤن لوڈ (APK)'],
 ['Download Update (EXE)','Download Update (EXE)','اپڈیٹ ڈاؤن لوڈ (EXE)'],
 ['Get work done with AinV Ai','AinV Ai se kaam karwayen','AinV Ai سے کام کروائیں']
];
var PHRASES=[
 ['CCTV, networking aur access ke masle scan, check aur hal karein.','Scan, check and solve CCTV, networking and access problems.','سی سی ٹی وی، نیٹ ورکنگ اور ایکسیس کے مسائل اسکین، چیک اور حل کریں۔'],
 ['Key sirf is device par save hoti hai, chat ya GitHub mein nahi jati.','The key is saved only on this device; it never goes to chat or GitHub.','کی صرف اس ڈیوائس پر محفوظ ہوتی ہے، چیٹ یا GitHub میں نہیں جاتی۔'],
 ['Free key: aistudio.google.com/apikey par Google account se Create API key.','Free key: create an API key with your Google account at aistudio.google.com/apikey.','مفت کی: aistudio.google.com/apikey پر گوگل اکاؤنٹ سے API key بنائیں۔'],
 ['Abhi kuch nahi sikhaya. Maslan likhein:','Nothing taught yet. For example, write:','ابھی کچھ نہیں سکھایا۔ مثال کے طور پر لکھیں:'],
 ['Online AI on hai','Online AI is on','آن لائن اے آئی آن ہے'],
 ['Ai Settings page par apni free Gemini API key dalen.','Add your free Gemini API key on the Ai Settings page.','اے آئی سیٹنگز صفحے پر اپنی مفت Gemini API key ڈالیں۔'],
 ['Online AI off hai','Online AI is off','آن لائن اے آئی بند ہے'],
 ['Key is device par save hai.','Key is saved on this device.','کی اس ڈیوائس پر محفوظ ہے۔'],
 ['Awaz samajh nahi aayi. Dobara try karein ya likh dein.','Could not understand the voice. Try again or type it.','آواز سمجھ نہیں آئی۔ دوبارہ کوشش کریں یا لکھ دیں۔'],
 ['Awaz samajh nahi aayi. Dobara voice note bhejen ya likh dein.','Could not understand the voice. Send the voice note again or type it.','آواز سمجھ نہیں آئی۔ دوبارہ وائس نوٹ بھیجیں یا لکھ دیں۔'],
 ['bhejne ke liye mic dobara dabayen','tap the mic again to send','بھیجنے کے لیے مائیک دوبارہ دبائیں'],
 ['Online soch rahi hun...','Thinking online...','آن لائن سوچ رہی ہوں...'],
 ['Mil gaya:','Found:','مل گیا:'],
 ['Password mil gaya hai. Password chat mein likha hai, Show dabaa kar dekh lein. Main password bolti nahi hun.','Password found. The password is written in chat; tap Show to see it. I never speak passwords.','پاس ورڈ مل گیا ہے۔ پاس ورڈ چیٹ میں لکھا ہے، دکھائیں دبا کر دیکھ لیں۔ میں پاس ورڈ بولتی نہیں ہوں۔'],
 ['Vault locked hai, PIN se kholo phir bataungi.','The vault is locked; unlock it with your PIN and I will tell you.','والٹ بند ہے، PIN سے کھولیں پھر بتاؤں گی۔'],
 ['Site Vault khol diya hai','Opened Site Vault','سائٹ والٹ کھول دیا ہے'],
 ['Saved Devices khol diye hain.','Opened Saved Devices.','محفوظ ڈیوائسز کھول دی ہیں۔'],
 ['Scanner khol diya hai.','Opened the scanner.','اسکینر کھول دیا ہے۔'],
 ['Theek hai, nahi kiya.','Okay, not done.','ٹھیک ہے، نہیں کیا۔'],
 ['Kar dun?','Shall I do it?','کر دوں؟'],
 ['Laptop diagnosis','Laptop diagnosis','لیپ ٹاپ تشخیص'],
 ['Network check','Network check','نیٹ ورک چیک'],
 ['Seekh liya:','Learned:','سیکھ لیا:'],
 ['I am <b>AinV Ai</b>. Type or speak, I will get it done.','I am <b>AinV Ai</b>. Type or speak, I will get it done.','میں <b>AinV Ai</b> ہوں۔ لکھیں یا بولیں، کام کر دوں گی۔']
];
function langIndex(){return LANG==='roman'?1:LANG==='ur'?2:0;}
function translateText(txt){
 if(!txt)return txt;
 var out=txt,li=langIndex(),lip=LANG==='en'?1:LANG==='roman'?0:2;
 PHRASES.forEach(function(row){
   for(var i=0;i<3;i++){if(i!==lip&&row[i]&&out.indexOf(row[i])>=0)out=out.split(row[i]).join(row[lip]);}
 });
 var trimmed=out.trim();
 for(var j=0;j<I18N.length;j++){
   for(var k=0;k<3;k++){
     if(k!==li&&trimmed===I18N[j][k]){out=out.replace(trimmed,I18N[j][li]);return out;}
   }
 }
 return out;
}
function applyLang(root){
 try{
  document.documentElement.lang=LANG==='ur'?'ur':LANG==='roman'?'ur':'en';
  document.documentElement.dir=LANG==='ur'?'rtl':'ltr';
 }catch(e){}
 root=root||document.body;if(!root)return;
 var walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT,null,false);
 var nodes=[];while(walker.nextNode())nodes.push(walker.currentNode);
 nodes.forEach(function(n){
   var p=n.parentNode;if(!p)return;
   var tag=p.tagName;if(tag==='SCRIPT'||tag==='STYLE'||tag==='TEXTAREA')return;
   if(p.closest&&p.closest('#ainvLog'))return;
   var v=translateText(n.nodeValue);
   if(v!==n.nodeValue)n.nodeValue=v;
 });
 Array.prototype.forEach.call(root.querySelectorAll('input[placeholder],textarea[placeholder]'),function(el){
   el.placeholder=translateText(el.placeholder);
 });
 Array.prototype.forEach.call(root.querySelectorAll('[data-ainv-lang]'),function(b){
   b.style.fontWeight=b.getAttribute('data-ainv-lang')===LANG?'800':'400';
   b.style.outline=b.getAttribute('data-ainv-lang')===LANG?'2px solid #5eead4':'none';
 });
}
function setLang(l){
 if(['en','roman','ur'].indexOf(l)<0)return;
 LANG=l;try{localStorage.setItem('ainv_lang',l);}catch(e){}
 applyLang(document.body);keyStatus();
}
function buildUI(){
 if($('ainvAssistant'))return;
 var style=document.createElement('style');
 style.textContent='@keyframes ainvPulse{0%{box-shadow:0 0 0 0 rgba(248,113,113,.7)}70%{box-shadow:0 0 0 14px rgba(248,113,113,0)}100%{box-shadow:0 0 0 0 rgba(248,113,113,0)}}#ainvMic.listening{background:rgba(185,28,28,.85)!important;color:#fff!important;animation:ainvPulse 1.2s infinite}.ainvChip{border:1px solid rgba(45,212,191,.5);background:rgba(14,116,144,.25);color:#e0f2fe;border-radius:999px;padding:8px 13px;margin:4px;cursor:pointer;font-size:14px}.brandLogo{cursor:pointer}.brandLogo:active{transform:scale(.94)}';
 document.head.appendChild(style);
 var section=document.createElement('section');
 section.id=isAndroid?'page-assistant':'assistantTab';
 section.className=isAndroid?'page':'ainvFloat';
 if(!isAndroid)section.style.cssText='display:none;position:fixed;right:18px;bottom:18px;width:min(390px,calc(100vw - 24px));height:min(580px,calc(100vh - 36px));z-index:9999;border-radius:18px;box-shadow:0 18px 50px rgba(0,0,0,.55);border:1px solid rgba(45,212,191,.45);background:#0b1f2a;color:#e6f4f1;overflow:hidden';
 section.innerHTML='<div id="ainvAssistant" style="display:flex;flex-direction:column;height:'+(isAndroid?'calc(100vh - 150px);min-height:420px':'100%')+';padding:6px 10px;box-sizing:border-box">'
  +'<div id="ainvHead" style="display:flex;align-items:center;gap:10px;padding:6px 4px 10px;cursor:'+(isAndroid?'default':'move')+'"><b style="font-size:21px">AinV Ai</b><span id="ainvOnlineStatus" style="font-size:13px"></span><span style="flex:1"></span>'+(isAndroid?'':'<button type="button" id="ainvMin" aria-label="Minimize" title="Minimize" style="width:34px;height:34px;border-radius:50%;border:1px solid rgba(45,212,191,.5);background:transparent;color:#e6f4f1;cursor:pointer;font-size:18px;line-height:1">&#8722;</button><button type="button" id="ainvClose" aria-label="Close" title="Close" style="width:34px;height:34px;border-radius:50%;border:1px solid rgba(45,212,191,.5);background:transparent;color:#e6f4f1;cursor:pointer;font-size:16px;line-height:1">&#10005;</button>')+'</div>'
  +'<div id="ainvLog" style="flex:1;overflow-y:auto;padding:4px 2px"></div>'
  +'<div id="ainvVoiceStatus" style="display:none;font-size:13px;color:#5eead4;padding:6px 4px 0"></div>'
  +'<div style="display:flex;gap:8px;align-items:center;padding-top:10px">'
  +'<input id="ainvInput" placeholder="Message" autocomplete="off" style="flex:1;min-width:0;padding:14px 16px;border-radius:999px;font-size:16px">'
  +'<button type="button" id="ainvMic" aria-label="Voice input" title="Voice input" style="width:50px;height:50px;border-radius:50%;flex:none;display:flex;align-items:center;justify-content:center;color:#5eead4;background:rgba(14,116,144,.35);border:1px solid rgba(45,212,191,.55);cursor:pointer"><svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="9" y="2" width="6" height="12" rx="3" fill="currentColor" stroke="none"></rect><path d="M5 10a7 7 0 0 0 14 0"></path><path d="M12 19v3"></path><path d="M8 22h8"></path></svg></button>'
  +'<button type="button" id="ainvSend" aria-label="Send" title="Send" style="width:50px;height:50px;border-radius:50%;font-size:20px;flex:none">&#10148;</button></div>'
  +'</div>';
 var settings=document.createElement('section');
 settings.id=isAndroid?'page-aisettings':'aisettingsTab';
 settings.className=isAndroid?'page':'tab';
 if(!isAndroid)settings.style.display='none';
 settings.innerHTML='<div class="card" style="padding:16px"><h2 style="margin:4px 0">Ai Settings</h2>'
  +'<h3>Language</h3><div style="display:flex;gap:8px;flex-wrap:wrap;margin:8px 0">'
  +'<button type="button" class="ainvChip" data-ainv-lang="en">English</button>'
  +'<button type="button" class="ainvChip" data-ainv-lang="roman">Roman Urdu</button>'
  +'<button type="button" class="ainvChip" data-ainv-lang="ur">اردو</button></div>'
  +'<h3>Online AI (Gemini API key)</h3>'
  +'<p id="ainvKeyStatus" style="opacity:.85;margin:8px 0"></p>'
  +'<p style="opacity:.75;margin:4px 0">Free key: aistudio.google.com/apikey par Google account se Create API key. Key sirf is device par save hoti hai, chat ya GitHub mein nahi jati.</p>'
  +'<div style="display:flex;gap:8px;flex-wrap:wrap">'
  +'<input id="ainvKey" type="password" autocomplete="off" placeholder="Gemini API key yahan paste karein" style="flex:1;min-width:200px;padding:12px;border-radius:12px">'
  +'<select id="ainvModel" style="padding:12px;border-radius:12px"><option value="gemini-3.5-flash-lite">gemini-3.5-flash-lite (free)</option><option value="gemini-3.8-flash">gemini-3.8-flash</option></select>'
  +'<button type="button" id="ainvKeySave" class="btn">Key save karo</button>'
  +'<button type="button" id="ainvKeyDel" class="btn">Key delete</button></div>'
  +'<h3 style="margin-top:18px">Sikhaye hue jawab</h3><div id="ainvLearned" style="margin:8px 0"></div></div>';
 var main=document.querySelector('main')||document.body;
 main.appendChild(section);main.appendChild(settings);
 /* nav entry */
 if(isAndroid){
   var side=$('sidebar');
   if(side&&!side.querySelector('[data-page=assistant]')){
     var b=document.createElement('button');b.className='nav';b.setAttribute('data-page','assistant');
     b.innerHTML='&#129302; AinV Ai';b.onclick=function(){openPage('assistant');};
     side.appendChild(b);
     var sb=document.createElement('button');sb.className='nav';sb.setAttribute('data-page','aisettings');
     sb.innerHTML='&#9881; Ai Settings';sb.onclick=function(){openPage('aisettings');};
     side.appendChild(sb);
   }
 }else{
   var nav=$('mainNav');
   if(nav&&!nav.querySelector('[data-tab=assistantTab]')){
     var nb=document.createElement('button');nb.setAttribute('data-tab','assistantTab');
     nb.textContent='AinV Ai';nb.onclick=function(){openPage('assistant');};
     nav.appendChild(nb);
     var snb=document.createElement('button');snb.setAttribute('data-tab','aisettingsTab');
     snb.textContent='Ai Settings';snb.onclick=function(){openPage('aisettings');};
     nav.appendChild(snb);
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
 /* Voice note: mic dabao -> record -> voice bubble bhejo -> AinV Ai
    samajh kar voice mein jawab de. Listening/recording state sirf chhota
    inline label hai, chat bubbles kabhi nahi. */
 var voice={recording:false,rec:null,triedEn:false,toastTimer:null,startedAt:0,timer:null,mediaRec:null,chunks:[],stream:null,transcript:'',errShown:false};
 function voiceStatus(msg,sticky){
   var el=$('ainvVoiceStatus');if(!el)return;
   if(voice.toastTimer){clearTimeout(voice.toastTimer);voice.toastTimer=null;}
   if(!msg){el.style.display='none';el.textContent='';return;}
   el.textContent=msg;el.style.display='block';
   if(!sticky)voice.toastTimer=setTimeout(function(){el.style.display='none';},4000);
 }
 function voiceSetRecording(on){
   voice.recording=on;var mic=$('ainvMic');
   if(mic){mic.classList.toggle('listening',on);mic.setAttribute('aria-label',on?'Voice note bhejen':'Voice note record karein');mic.setAttribute('title',on?'Voice note bhejen':'Voice note');}
   if(voice.timer){clearInterval(voice.timer);voice.timer=null;}
   if(on){
     voice.startedAt=Date.now();
     var tick=function(){voiceStatus('Recording '+fmtDur((Date.now()-voice.startedAt)/1000)+' — bhejne ke liye mic dobara dabayen',true);};
     tick();voice.timer=setInterval(tick,500);
   }else voiceStatus('');
 }
 function voiceError(msg){
   if(voice.errShown)return;voice.errShown=true;
   voiceSetRecording(false);
   voiceStatus(msg||'Awaz samajh nahi aayi. Dobara try karein ya likh dein.');
 }
 window.AinVVoice={
   onState:function(st){if(st==='recording')voiceSetRecording(true);else if(st==='stopped')voiceSetRecording(false);},
   onPartial:function(txt){if(txt)voice.transcript=txt;},
   onFinal:function(txt){if(txt)voice.transcript=txt;},
   onError:function(msg){if(!voice.recording)voiceError(msg);},
   onVoiceNote:function(b64,seconds,transcript){
     voiceSetRecording(false);
     var url=b64?('data:audio/mp4;base64,'+b64):null;
     handleVoiceNote(url,seconds,transcript||voice.transcript,b64,'audio/mp4');
     voice.transcript='';
   }
 };
 function desktopTranscribe(){
   var SR=window.SpeechRecognition||window.webkitSpeechRecognition;
   if(!SR)return;
   try{
     var rec=new SR();voice.rec=rec;rec.lang='ur-PK';rec.interimResults=true;rec.maxAlternatives=1;rec.continuous=true;
     rec.onresult=function(e){
       var final='';
       for(var i=0;i<e.results.length;i++){if(e.results[i].isFinal)final+=e.results[i][0].transcript;}
       if(final)voice.transcript=final.trim();
     };
     rec.onerror=function(){};
     rec.start();
   }catch(e){}
 }
 function blobToB64(blob,cb){
   try{var r=new FileReader();r.onload=function(){cb(String(r.result||'').split(',')[1]||'');};r.onerror=function(){cb('');};r.readAsDataURL(blob);}
   catch(e){cb('');}
 }
 function desktopRecordStart(){
   if(!navigator.mediaDevices||!navigator.mediaDevices.getUserMedia||typeof MediaRecorder==='undefined'){
     voiceStatus('Is browser mein voice note record nahi ho sakta. Likha kar command dein.');return;
   }
   navigator.mediaDevices.getUserMedia({audio:true}).then(function(stream){
     voice.stream=stream;voice.chunks=[];voice.transcript='';
     var mime=MediaRecorder.isTypeSupported('audio/webm;codecs=opus')?'audio/webm;codecs=opus':'';
     voice.mediaRec=new MediaRecorder(stream,mime?{mimeType:mime}:undefined);
     voice.mediaRec.ondataavailable=function(e){if(e.data&&e.data.size)voice.chunks.push(e.data);};
     voice.mediaRec.onstop=function(){
       var secs=(Date.now()-voice.startedAt)/1000;
       if(voice.stream)voice.stream.getTracks().forEach(function(tr){tr.stop();});
       if(voice.rec){try{voice.rec.stop();}catch(e){}}
       var blob=new Blob(voice.chunks,{type:voice.mediaRec.mimeType||'audio/webm'});
       var url=URL.createObjectURL(blob);
       var txt=voice.transcript;voice.transcript='';
       setTimeout(function(){
         blobToB64(blob,function(b64){handleVoiceNote(url,secs,txt||voice.transcript,b64,(blob.type||'audio/webm').split(';')[0]);});
       },350);
     };
     voice.mediaRec.start();voiceSetRecording(true);desktopTranscribe();
   }).catch(function(){voiceError('Mic permission band hai. Browser settings mein mic allow karein ya likh dein.');});
 }
 $('ainvMic').onclick=function(){
   stopSpeak();
   if(voice.recording){
     if(isAndroid&&window.Android&&Android.stopVoiceNote){Android.stopVoiceNote();return;}
     if(voice.mediaRec&&voice.mediaRec.state!=='inactive'){voiceSetRecording(false);voice.mediaRec.stop();return;}
     voiceSetRecording(false);return;
   }
   voice.errShown=false;voice.transcript='';
   if(isAndroid&&window.Android&&Android.startVoiceNote){voiceSetRecording(true);Android.startVoiceNote();return;}
   desktopRecordStart();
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
 if(!isAndroid){
   var minimized=false;
   $('ainvMin').onclick=function(){minimized=!minimized;$('ainvLog').style.display=minimized?'none':'';section.style.height=minimized?'auto':'min(580px,calc(100vh - 36px))';};
   $('ainvClose').onclick=function(){section.style.display='none';};
   var drag=null;
   $('ainvHead').addEventListener('mousedown',function(e){if(e.target.tagName==='BUTTON')return;var r=section.getBoundingClientRect();drag={x:e.clientX-r.left,y:e.clientY-r.top};});
   document.addEventListener('mousemove',function(e){if(!drag)return;section.style.left=Math.max(0,e.clientX-drag.x)+'px';section.style.top=Math.max(0,e.clientY-drag.y)+'px';section.style.right='auto';section.style.bottom='auto';});
   document.addEventListener('mouseup',function(){drag=null;});
 }
 Array.prototype.forEach.call(document.querySelectorAll('[data-ainv-lang]'),function(b){
   b.onclick=function(){setLang(b.getAttribute('data-ainv-lang'));};
 });
 keyStatus();renderLearned();applyLang(document.body);
 if(window.MutationObserver&&!window._ainvLangObs){
   var pending=false;
   window._ainvLangObs=new MutationObserver(function(){
     if(pending)return;pending=true;
     setTimeout(function(){pending=false;applyLang(document.body);},250);
   });
   window._ainvLangObs.observe(document.body,{childList:true,subtree:true});
 }
 say('I am <b>AinV Ai</b>. Type or speak, I will get it done.');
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
window.AinVAi={handle:handle,openPage:openPage,_test:{norm:norm,askGemini:askGemini,learnedList:learnedList,learnedAnswer:learnedAnswer,geminiModel:geminiModel,extractVaultQuery:extractVaultQuery,vaultLookup:vaultLookup,ctx:CTX,spokenText:spokenText,detectLang:detectLang,fmtDur:fmtDur,voiceBubble:voiceBubble,handleVoiceNote:handleVoiceNote,setLang:setLang,applyLang:applyLang,getLang:function(){return LANG;},translateText:translateText}};
})();
""";
    }
}
