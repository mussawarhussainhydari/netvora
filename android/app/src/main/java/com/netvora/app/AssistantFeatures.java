package com.netvora.app;

/**
 * AinV Ai assistant script (v1.5.12.35), kept in its own class so no single
 * Java string constant exceeds the 64 KB class-file limit.
 * Same script as assistant.js / desktop net_tools.py.
 * Java text block: JS backslash escapes are doubled in this file.
 */
public final class AssistantFeatures {
    private AssistantFeatures() {
    }

    public static String js() { return js1() + js2() + js3() + js4(); }
    private static String js1() {
        return """
/* AinV Ai - inbuilt offline assistant for AinV Solution v1.5.12.50 (original code).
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
 nvrcompare:{a:'nvrcompare',d:'nvrCompareTab',label:'NVR Compare'},
 calculator:{a:'calculator',d:'calcTab',label:'Calculator'},
 batch:{a:'batch',d:'batchTab',label:'Batch IP Plan'},
 reset:{a:'reset',d:'resetTab',label:'Device Reset'},
 nvrpass:{a:'nvrpass',d:'nvrTab',label:'NVR Camera Passwords'},
 memory:{a:'nvrcompare',d:'nvrCompareTab',label:'Site Portal'},
 update:{a:'update',d:'updateTab',label:'Check Update'},
 assistant:{a:'assistant',d:'assistantTab',label:'AinV Ai'},
 settings:{a:'settings',d:'settingsTab',label:'Settings'},
 aisettings:{a:'settings',d:'settingsTab',label:'Settings'}
};
var CUR_PAGE='home',PREV_PAGE='home';
function settingsBack(){
 var st=$('settingsTab');
 if(st&&st.classList.contains('ainvShow')){st.classList.remove('ainvShow');var inp=$('ainvInput');if(inp)inp.focus();return true;}
 var back=(PREV_PAGE&&PREV_PAGE!=='settings'&&PREV_PAGE!=='aisettings')?PREV_PAGE:'home';
 return openPage(back);
}
if(typeof window!=='undefined'){window.AinVSettingsBack=settingsBack;
 document.addEventListener('keydown',function(e){
  if(e.key!=='Escape')return;
  var st=$('settingsTab'),sp=$('page-settings');
  var shown=(st&&(st.classList.contains('ainvShow')||st.style.display==='block'))||(sp&&sp.classList.contains('on'));
  if(shown)settingsBack();
 });}
function openPage(key){
 var p=PAGES[key];if(!p)return false;
 var normKey=(key==='aisettings')?'settings':key;
 if(normKey!==CUR_PAGE){PREV_PAGE=CUR_PAGE;CUR_PAGE=normKey;}
 if(isAndroid){
   if(key==='bandwidth'&&!$('page-bandwidth')&&typeof window.tab==='function'){window.tab('bandwidthTab',document.querySelector('[data-tab=bandwidthTab]'));return true;}
   if(key==='nvrcompare'&&!$('page-nvrcompare')&&typeof window.tab==='function'){window.tab('nvrCompareTab',document.querySelector('[data-tab=nvrCompareTab]'));return true;}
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
function cleanFinalText(txt){
 txt=String(txt||'');
 try{if(!/salam|assalam/i.test((typeof CTX!=='undefined'&&CTX.lastUserText)||''))txt=txt.replace(/^\\s*(walaikum|wa alaikum|waalaikum)[^.!\\n]*[.!]?\\s*/i,'');}catch(e){}
 txt=txt.replace(/<think>[\\s\\S]*?<\\/think>/gi,' ');
 txt=txt.replace(/^\\s*(thinking|thought|reasoning)\\s*:[^\\n]*\\n?/gim,' ');
 txt=txt.replace(/\\*\\*([^*]+)\\*\\*/g,'$1').replace(/\\*([^*]+)\\*/g,'$1');
 txt=txt.replace(/`{1,3}([^`]*)`{1,3}/g,'$1').replace(/^#{1,6}\\s*/gm,'');
 txt=txt.replace(/\\b(Online soch rahi hun|Thinking online|آن لائن سوچ رہی ہوں|check kar rahi hun|Kar rahi hun|thoda intezaar karo)\\b[^.!?\\n]*[.!?…]*/gi,' ');
 return txt.replace(/\\s+/g,' ').trim();
}
function spokenText(html){
 var txt=cleanFinalText(plainText(html));
 if(/Password:|••••|Copy Password/.test(txt)){
   return 'Password found. The password is written in chat; tap Show to see it. I never speak passwords.';
 }
 return txt.replace(/[\\u{1F000}-\\u{1FAFF}\\u{2600}-\\u{27BF}]/gu,' ').replace(/Show|Copy Password|Copy ho gaya|Copied/g,'').replace(/\\s+/g,' ').trim().slice(0,600);
}
function voiceOn(){try{return localStorage.getItem('ainv_voice_on')!=='0';}catch(e){return true;}}
var VOICE_CHOICES=['Aoede','Kore','Puck','Charon','Fenrir','Leda','Zephyr','phone-ur'];
function voiceName(){try{var v=localStorage.getItem('ainv_voice_name')||'Aoede';return VOICE_CHOICES.indexOf(v)>=0?v:'Aoede';}catch(e){return 'Aoede';}}
/* Ek waqt mein sirf EK awaz: har nayi playback pehle wali ko rokti hai,
   aur generation token purani (stale) TTS replies ko phenk deta hai taake
   jaldi jaldi tap karne se awazein overlap na hon. */
var PLAY_GEN=0,CURRENT_AUDIO=null,CURRENT_ONSTOP=null,SPEAKING_KEY=null;
function playbackState(){return {gen:PLAY_GEN,speakingKey:SPEAKING_KEY,hasAudio:!!CURRENT_AUDIO};}
function stopAllAudio(){
 PLAY_GEN++;
 if(CURRENT_AUDIO){try{CURRENT_AUDIO.pause();CURRENT_AUDIO.currentTime=0;}catch(e){}CURRENT_AUDIO=null;}
 try{if(isAndroid&&window.Android&&Android.stopSpeak)Android.stopSpeak();}catch(e){}
 try{if(window.speechSynthesis)window.speechSynthesis.cancel();}catch(e){}
 SPEAKING_KEY=null;
 if(CURRENT_ONSTOP){var cb=CURRENT_ONSTOP;CURRENT_ONSTOP=null;try{cb(false);}catch(e){}}
}
function audioUrl(b64,mime){
 var bin=atob(b64),len=bin.length;
 /* Gemini 3.8 TTS tayyar WAV bhejta hai; us par dusra header lagane se shor aata hai.
    Sirf raw PCM ko WAV header mein lapeto. */
 if((mime&&mime.indexOf('wav')>=0)||bin.slice(0,4)==='RIFF'){
  var raw=new Uint8Array(len);for(var k=0;k<len;k++)raw[k]=bin.charCodeAt(k);
  return URL.createObjectURL(new Blob([raw],{type:'audio/wav'}));
 }
 var buf=new ArrayBuffer(44+len),v=new DataView(buf);
 function wstr(o,str){for(var i=0;i<str.length;i++)v.setUint8(o+i,str.charCodeAt(i));}
 wstr(0,'RIFF');v.setUint32(4,36+len,true);wstr(8,'WAVEfmt ');v.setUint32(16,16,true);
 v.setUint16(20,1,true);v.setUint16(22,1,true);v.setUint32(24,24000,true);v.setUint32(28,48000,true);
 v.setUint16(32,2,true);v.setUint16(34,16,true);wstr(36,'data');v.setUint32(40,len,true);
 for(var i=0;i<len;i++)v.setUint8(44+i,bin.charCodeAt(i));
 return URL.createObjectURL(new Blob([buf],{type:'audio/wav'}));
}
function geminiSpeak(text,gen,voice){
 if(!geminiKey()||(typeof navigator!=='undefined'&&navigator.onLine===false))return Promise.resolve(false);
 /* Purana 2.5 preview TTS model 18 Dec 2026 ko band ho raha hai; naya
    gemini-3.8-flash-lite-tts sirf asal alfaaz bolta hai, is liye hidayat
    text mein nahi bhejni warna wo bhi bol di jayegi.
    Voice wohi jo Settings mein select hai, har tap par wohi. */
 return fetch('https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash-lite-tts:generateContent',{
  method:'POST',headers:{'Content-Type':'application/json','x-goog-api-key':geminiKey()},
  body:JSON.stringify({contents:[{parts:[{text:text}]}],generationConfig:{responseModalities:['AUDIO'],speechConfig:{voiceConfig:{prebuiltVoiceConfig:{voiceName:voice}}}}})
 }).then(function(r){return r.json();}).then(function(j){
  if(gen!==PLAY_GEN)return true; /* stale reply: user ne rok diya ya naya tap aa gaya */
  var c=j&&j.candidates&&j.candidates[0];var parts=c&&c.content&&c.content.parts||[];
  for(var i=0;i<parts.length;i++){
   var d=parts[i].inlineData||parts[i].inline_data;
   if(d&&d.data){
    var a=new Audio(audioUrl(d.data,d.mimeType||d.mime_type));
    CURRENT_AUDIO=a;
    a.onended=function(){if(CURRENT_AUDIO===a){CURRENT_AUDIO=null;SPEAKING_KEY=null;if(CURRENT_ONSTOP){var cb=CURRENT_ONSTOP;CURRENT_ONSTOP=null;cb(false);}}};
    return a.play().then(function(){return true;}).catch(function(){if(CURRENT_AUDIO===a)CURRENT_AUDIO=null;return false;});
   }
  }
  return false;
 }).catch(function(){return false;});
}
var VOICE_UNAVAILABLE_NOTED=false;
function voiceUnavailableNote(){
 if(VOICE_UNAVAILABLE_NOTED)return;VOICE_UNAVAILABLE_NOTED=true;
 var log=$('ainvLog');if(!log)return;
 var d=document.createElement('div');
 d.style.cssText='font-size:13px;opacity:.85;margin:6px 48px 6px 0;line-height:1.5';
 d.textContent='Urdu voice is not available on this device, so the voice reply was not played. For online Gemini voice, check your internet and API key; a Hindi voice will not be played as Urdu.';
 log.appendChild(d);log.scrollTop=log.scrollHeight;
}
window.AinVAiVoiceUnavailable=voiceUnavailableNote;
function voiceFailNote(voice){
 var log=$('ainvLog');if(!log)return;
 var d=$('ainvVoiceFailNote');
 if(!d){d=document.createElement('div');d.id='ainvVoiceFailNote';d.style.cssText='font-size:13px;opacity:.85;margin:6px 48px 6px 0;line-height:1.5';log.appendChild(d);}
 d.textContent='The selected voice ('+voice+') could not play right now, so no other voice was played. Check your internet and API key, or select another voice in Settings.';
 log.scrollTop=log.scrollHeight;
}
function speakNow(text,key,onState){
 if(typeof LIVE!=='undefined'&&LIVE.active)stopLive(true);
 text=cleanFinalText(text);
 if(!text||!voiceOn())return;
 key=key||('speak-'+text.slice(0,40));
 /* Wohi button dobara dabao to awaz band (toggle). Dusra button dabao
    to pehli awaz pehle band, phir nayi. Overlap kabhi nahi. */
 if(SPEAKING_KEY===key){stopAllAudio();return;}
 stopAllAudio();
 var gen=PLAY_GEN,voice=voiceName();
 SPEAKING_KEY=key;CURRENT_ONSTOP=onState||null;
 if(onState)onState(true);
 function done(ok){
  if(gen!==PLAY_GEN)return;
  if(!ok){SPEAKING_KEY=null;if(CURRENT_ONSTOP){var cb=CURRENT_ONSTOP;CURRENT_ONSTOP=null;cb(false);}voiceFailNote(voice==='phone-ur'?'Phone Urdu':voice);}
 }
 if(voice==='phone-ur'){done(phoneSpeak(text));return;}
 /* Sirf select ki hui Gemini awaz. Fail ho to saaf message, phone ki
    dusri awaz chup chaap kabhi nahi chalegi. */
 geminiSpeak(text,gen,voice).then(done);
}
function phoneSpeak(text){
 /* Sirf tab jab user ne Settings mein Phone Urdu select kiya ho. */
 if(!text)return false;
 var lang=detectLang(text);
 try{
  if(isAndroid&&window.Android&&Android.speakText){Android.speakText(text,lang);return true;}
  if(window.speechSynthesis){
    var vs=window.speechSynthesis.getVoices()||[],chosen=null;
    for(var i=0;i<vs.length;i++){if(vs[i].lang&&vs[i].lang.toLowerCase().replace('_','-').indexOf(lang.toLowerCase())===0){chosen=vs[i];break;}}
    if(!chosen)for(var j=0;j<vs.length;j++){if(vs[j].lang&&vs[j].lang.toLowerCase().indexOf(lang.slice(0,2))===0){chosen=vs[j];break;}}
    /* Urdu ke liye sirf ur voice; Hindi (hi-IN) kabhi Urdu keh kar nahi. */
    if(lang==='ur-PK'&&!chosen)return false;
    window.speechSynthesis.cancel();
    var u=new SpeechSynthesisUtterance(text);u.lang=lang;u.rate=0.98;
    if(chosen)u.voice=chosen;
    u.onend=function(){if(SPEAKING_KEY){SPEAKING_KEY=null;if(CURRENT_ONSTOP){var cb=CURRENT_ONSTOP;CURRENT_ONSTOP=null;cb(false);}}};
    window.speechSynthesis.speak(u);
    return true;
  }
 }catch(e){}
 return false;
}
function stopSpeak(){stopAllAudio();}

/* Live Voice: Gemini Live API. Official docs (2026-12-18 check):
   current model gemini-live-1 hai; gemini-4-live sirf existing
   integrations ke liye BidiGenerateContent par available hai, is liye
   woh fallback hai. Server messages browser/WebView mein Blob ki
   surat mein aa sakte hain — string-only parse setupComplete ko
   phenk deta tha aur screen 'connect kar rahi hun' par atak jati thi.
   Mic audio live stream, jawab live awaz mein, beech mein bolne par
   jawab ruk jata hai (barge-in). Kaam wali command sun kar app khud
   woh kaam sath sath kar deti hai, live connection band nahi hota.
   Site Vault password kabhi Gemini ko nahi bheja jata, kabhi bola nahi jata. */
var LIVE_MODEL='gemini-live-1',LIVE_FALLBACK_MODEL='gemini-4-live';
var LIVE={active:false,ws:null,stream:null,ctxIn:null,ctxOut:null,proc:null,src:null,
 sources:[],nextTime:0,setupDone:false,triedFallback:false,voice:'',lastCmd:'',lastCmdAt:0,
 inLine:null,outLine:null,inText:'',outText:'',starting:false,nativeMic:false,lastFail:'',lastFailAt:0,micResolve:null,micReject:null,connectTimer:null,model:'',lastClose:''};
function liveStatus(msg,color){
 var el=$('ainvLiveStatus');if(el){el.textContent=msg;el.style.color=color||'#5eead4';}
 var orb=$('ainvLiveOrb');
 if(orb){var speaking=/bol rahi|Speaking/.test(msg);
  orb.style.background=speaking?'#facc15':'#2dd4bf';
  orb.style.boxShadow=speaking?'0 0 0 12px rgba(250,204,21,.25)':'0 0 0 12px rgba(45,212,191,.25)';}
}
function updateLiveBtn(){
 var b=$('ainvLiveBtn');if(!b)return;
 var online=!!geminiKey()&&(typeof navigator==='undefined'||navigator.onLine!==false);
 var state=LIVE.active?'active':(online?'online':'offline');
 b.setAttribute('data-state',state);
 b.classList.toggle('ainvLiveOnline',state==='online');
 b.classList.toggle('ainvLiveActive',state==='active');
 b.classList.toggle('ainvLiveOffline',state==='offline');
 b.setAttribute('aria-label',state==='active'?'Stop Live Voice':'Live Voice');
 b.setAttribute('title',state==='active'?'Live is running - tap to stop':(state==='online'?'Live Voice (online)':'Live Voice (offline - add a Gemini key in Settings)'));
}
function liveLine(who,text){
 var box=$('ainvLiveTranscript');if(!box)return null;
 var d=document.createElement('div');
 d.style.cssText='margin:6px 0;line-height:1.5;font-size:14px';
 d.innerHTML='<b style="color:'+(who==='You'?'#facc15':'#5eead4')+'">'+who+':</b> <span></span>';
 d.querySelector('span').textContent=text;
 box.appendChild(d);box.scrollTop=box.scrollHeight;
 return d.querySelector('span');
}
function liveFail(msg){
 stopLive(true);
 /* Ek hi error bar bar nahi: rapid taps par wohi message dobara nahi
    ayega, aur error saaf bubble mein ayega, plain text mein nahi. */
 var now=Date.now();
 if(msg===LIVE.lastFail&&now-LIVE.lastFailAt<15000)return;
 LIVE.lastFail=msg;LIVE.lastFailAt=now;
 var log=$('ainvLog');
 if(log){var d=document.createElement('div');
  d.className='ainvLiveError';
  d.style.cssText='background:rgba(127,29,29,.28);border:1px solid rgba(248,113,113,.45);border-radius:14px;padding:11px 13px;margin:8px 48px 8px 0;line-height:1.55';
  d.innerHTML='<b style="color:#fca5a5">AinV Ai</b><br><span></span>';
  d.querySelector('span').textContent=msg;
  log.appendChild(d);log.scrollTop=log.scrollHeight;}
}
/* Asal wajah batao, har error ko permission mat kaho. Mussawar ke phone
   par mic ALLOWED tha phir bhi purana code permission ka message deta
   tha kyunke catch har error ko ek hi naam deta tha. */
function liveMicErrorMsg(err){
 var name=(err&&(err.name||err.code))||'';
 var detail=(err&&err.message)?(' ('+err.message+')'):'';
 if(name==='NotAllowedError'||name==='SecurityError'||name==='PERMISSION_DENIED')
  return 'Microphone permission is off. Allow Microphone for AinV Solution in phone Settings and try again.';
 if(name==='NotFoundError'||name==='DevicesNotFoundError'||name==='NO_MIC')
  return 'No microphone was found on this device. Check your headset/mic and try again.';
 if(name==='NotReadableError'||name==='TrackStartError'||name==='MIC_BUSY')
  return 'The mic is busy with another app right now. End the other call/recording and try again.'+detail;
 if(name==='OverconstrainedError'||name==='ConstraintNotSatisfiedError')
  return 'The mic settings are not supported on this device. Please try again.'+detail;
 if(name==='INSECURE_CONTEXT')
  return 'Live Voice needs a secure page. Update the app and try again.';
 if(name==='MIC_TIMEOUT')
  return 'The mic took too long to start. Tap the Live button again.';
 return 'The Live Voice mic could not start'+detail+'. Try again; if the problem continues, send this message to Sana.';
}
function liveSendPcmB64(b64){
 if(!LIVE.active||!LIVE.setupDone||!LIVE.ws||LIVE.ws.readyState!==1)return;
 try{LIVE.ws.send(JSON.stringify({realtimeInput:{audio:{data:b64,mimeType:'audio/pcm;rate=16000'}}}));}catch(err){}
}
/* Android par native mic bridge: WebView getUserMedia kuch phones par
   permission allowed hone ke bawajood fail ho jata hai, is liye phone
   par AudioRecord (16kHz PCM) se asal mic audio aata hai. Laptop par
   browser getUserMedia hi chalta hai. */
window.AinVLiveMic={
 onStarted:function(){if(LIVE.micResolve){var r=LIVE.micResolve;LIVE.micResolve=null;LIVE.micReject=null;r();}},
 onChunk:function(b64){liveSendPcmB64(b64);},
 onError:function(code,detail){
  var err={name:code||'MIC_ERROR',message:detail||''};
  if(LIVE.micReject){var r=LIVE.micReject;LIVE.micResolve=null;LIVE.micReject=null;r(err);}
  else if(LIVE.active)liveFail(liveMicErrorMsg(err));
 }
};
function liveNativeMicAvailable(){
 return !!(window.Android&&typeof Android.startLiveMic==='function');
}
function liveFlushPlayback(){
 LIVE.sources.forEach(function(src){try{src.stop();}catch(e){}});
 LIVE.sources=[];LIVE.nextTime=0;
}
function livePlayChunk(b64){
 try{
  if(!LIVE.ctxOut)LIVE.ctxOut=new (window.AudioContext||window.webkitAudioContext)({sampleRate:24000});
  var bin=atob(b64),n=Math.floor(bin.length/2),buf=LIVE.ctxOut.createBuffer(1,n,24000),ch=buf.getChannelData(0);
  for(var i=0;i<n;i++){var v=bin.charCodeAt(i*2)|(bin.charCodeAt(i*2+1)<<8);if(v>=32768)v-=65536;ch[i]=v/32768;}
  var src=LIVE.ctxOut.createBufferSource();src.buffer=buf;src.connect(LIVE.ctxOut.destination);
  var t=Math.max(LIVE.ctxOut.currentTime,LIVE.nextTime||0);
  src.start(t);LIVE.nextTime=t+buf.duration;LIVE.sources.push(src);
  liveStatus('AinV Ai is speaking... (you can interrupt)','#facc15');
  src.onended=function(){LIVE.sources=LIVE.sources.filter(function(x){return x!==src;});
   if(LIVE.active&&!LIVE.sources.length)liveStatus('Listening, please speak...');};
 }catch(e){}
}
function liveMaybeCommand(text){
 var t=norm(text);
 if(!t||t===LIVE.lastCmd&&Date.now()-LIVE.lastCmdAt<4000)return;
 var isCmd=/\\b(scan|kholo|open|saved|vault|dhundo|search|laptop|slow|check karo|bandwidth|calculator|reset|password)\\b/.test(t);
 if(!isCmd)return;
 LIVE.lastCmd=t;LIVE.lastCmdAt=Date.now();
 liveLine('Task','Command received: "'+text+'" — the app is doing it alongside; the live connection will stay on.');
 try{handle(text,{live:true});}catch(e){}
}
function liveOnMessage(ev){
 var data=ev&&ev.data;
 if(typeof data!=='string'){
  if(data&&typeof data.text==='function'){data.text().then(function(t){liveOnMessage({data:t});}).catch(function(){});}
  return;}
 var msg;try{msg=JSON.parse(data);}catch(e){return;}
 if(msg.error){var em=(msg.error&&msg.error.message)||JSON.stringify(msg.error);
  liveFail('Live server error ('+LIVE.model+'): '+em);return;}
 if(msg.goAway){liveFail('The Live server asked to close the session (goAway). Tap the Live button again.');return;}
 if(msg.setupComplete){LIVE.setupDone=true;
  if(LIVE.connectTimer){clearTimeout(LIVE.connectTimer);LIVE.connectTimer=null;}
  liveStatus('Live connected ('+LIVE.model+') — listening, please speak...');
  liveLine('AinV Ai','Live is connected. Please speak; I am listening and will do the task alongside.');return;}
 var sc=msg.serverContent;if(!sc)return;
 if(sc.interrupted){liveFlushPlayback();liveStatus('Listening, please speak...');}
 if(sc.inputTranscription&&sc.inputTranscription.text){
  LIVE.inText+=sc.inputTranscription.text;
  if(!LIVE.inLine)LIVE.inLine=liveLine('You','');
  if(LIVE.inLine)LIVE.inLine.textContent=LIVE.inText;
  if(sc.inputTranscription.finished){var said=LIVE.inText.trim();LIVE.inText='';LIVE.inLine=null;if(said)liveMaybeCommand(said);}
 }
 if(sc.outputTranscription&&sc.outputTranscription.text){
  LIVE.outText+=sc.outputTranscription.text;
  if(!LIVE.outLine)LIVE.outLine=liveLine('AinV Ai','');
  if(LIVE.outLine)LIVE.outLine.textContent=LIVE.outText;
 }
 var parts=sc.modelTurn&&sc.modelTurn.parts||[];
 for(var i=0;i<parts.length;i++){
  var d=parts[i].inlineData||parts[i].inline_data;
  if(d&&d.data)livePlayChunk(d.data);
 }
 if(sc.turnComplete){LIVE.outText='';LIVE.outLine=null;
  if(LIVE.active&&!LIVE.sources.length)liveStatus('Listening, please speak...');}
}
function liveConnect(model){
 LIVE.model=model;LIVE.lastClose='';
 liveStatus('Connecting Live... ('+model+')','#facc15');
 var url='wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent?key='+encodeURIComponent(geminiKey());
 var ws;try{ws=new WebSocket(url);}catch(e){liveFail('The Live connection could not start ('+model+'): '+(e&&e.message||e));return;}
 LIVE.ws=ws;LIVE.setupDone=false;
 if(LIVE.connectTimer)clearTimeout(LIVE.connectTimer);
 LIVE.connectTimer=setTimeout(function(){
  if(!LIVE.active||LIVE.setupDone||LIVE.ws!==ws)return;
  try{ws.onclose=null;ws.close();}catch(e){}
  if(!LIVE.triedFallback){LIVE.triedFallback=true;
   liveStatus('The first model is not responding; connecting with the second model...','#facc15');
   liveConnect(LIVE_FALLBACK_MODEL);return;}
  liveFail('Live did not connect: no setupComplete reply from the server within 10 seconds ('+model+'). Check your internet and Gemini API key, including Live API access/quota on the key. Send this message to Sana if the problem continues.');
 },10000);
 ws.onopen=function(){
  liveStatus('Connected to the server; sending Live setup... ('+model+')','#facc15');
  ws.send(JSON.stringify({setup:{model:'models/'+model,
   generationConfig:{responseModalities:['AUDIO'],
    speechConfig:{voiceConfig:{prebuiltVoiceConfig:{voiceName:LIVE.voice}}}},
   systemInstruction:{parts:[{text:'Tum AinV Ai ho, Mussawar ki CCTV/network site assistant. '+(LANG==='en'?'Reply in English, short and clear.':LANG==='ur'?'Reply in Urdu script, short and clear.':'Hamesha smooth Urdu lehje mein Roman Urdu mein jawab do, chhota aur saaf.')+' Walaikum Assalam SIRF tab bolo jab user ne khud salam kiya ho; baghair salam ke kabhi mat bolo. Agar user app ka kaam bole (scan, page kholna, saved device ya site dhundna, laptop check, bandwidth hisaab) to sirf mukhtasar kaho ke kar rahi hun, app khud woh kaam kar degi. Password kabhi mat mango, kabhi mat bolo, kabhi repeat mat karo. Tum larki assistant ho: apne liye hamesha feminine grammar use karo (main kar dungi, main samajh gayi, main sakti hun), kabhi sakta ya karunga mat bolo.'}]},
   inputAudioTranscription:{},outputAudioTranscription:{}}}));
 };
 ws.onmessage=liveOnMessage;
 ws.onerror=function(){LIVE.lastClose='websocket error';};
 ws.onclose=function(ev){
  if(LIVE.ws!==ws||!LIVE.active)return;
  if(LIVE.connectTimer){clearTimeout(LIVE.connectTimer);LIVE.connectTimer=null;}
  var reason=(ev&&ev.reason)?String(ev.reason):'';
  var code=(ev&&ev.code)?ev.code:'';
  var detail='code '+code+(reason?': '+reason:'')+(LIVE.lastClose?' ('+LIVE.lastClose+')':'');
  if(!LIVE.setupDone&&!LIVE.triedFallback){LIVE.triedFallback=true;
   liveStatus('The first model closed ('+detail+'); connecting with the second model...','#facc15');
   liveConnect(LIVE_FALLBACK_MODEL);return;}
  if(LIVE.setupDone)liveFail('The Live connection closed ('+model+', '+detail+'). Tap the Live button again.');
  else liveFail('Live did not connect ('+model+', '+detail+'). This is the actual server reason: check the API key, Live API access/quota and internet. No fake live mode was started.');
 };
}
function liveStartMic(){
 if(liveNativeMicAvailable()){
  LIVE.nativeMic=true;
  return new Promise(function(resolve,reject){
   LIVE.micResolve=resolve;LIVE.micReject=reject;
   setTimeout(function(){
    if(LIVE.micReject){LIVE.micResolve=null;var r=LIVE.micReject;LIVE.micReject=null;
     try{Android.stopLiveMic();}catch(e){}
     r({name:'MIC_TIMEOUT',message:'native mic start timeout'});}
   },10000);
   try{Android.startLiveMic();}
   catch(e){LIVE.micResolve=null;LIVE.micReject=null;reject({name:'MIC_ERROR',message:String(e&&e.message||e)});}
  });
 }
 LIVE.nativeMic=false;
 if(typeof window!=='undefined'&&window.isSecureContext===false)
  return Promise.reject({name:'INSECURE_CONTEXT',message:'page is not secure'});
 return navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true}}).then(function(stream){
  LIVE.stream=stream;
  var AC=window.AudioContext||window.webkitAudioContext;
  LIVE.ctxIn=new AC();
  LIVE.src=LIVE.ctxIn.createMediaStreamSource(stream);
  LIVE.proc=LIVE.ctxIn.createScriptProcessor(4096,1,1);
  LIVE.src.connect(LIVE.proc);LIVE.proc.connect(LIVE.ctxIn.destination);
  LIVE.proc.onaudioprocess=function(e){
   if(!LIVE.active||!LIVE.setupDone||!LIVE.ws||LIVE.ws.readyState!==1)return;
   var input=e.inputBuffer.getChannelData(0),rate=LIVE.ctxIn.sampleRate;
   var ratio=rate/16000,outLen=Math.floor(input.length/ratio),pcm=new Int16Array(outLen);
   for(var i=0;i<outLen;i++){var v=input[Math.floor(i*ratio)];v=Math.max(-1,Math.min(1,v));pcm[i]=v<0?v*32768:v*32767;}
   var bytes=new Uint8Array(pcm.buffer),bin='';
   for(var j=0;j<bytes.length;j+=8192)bin+=String.fromCharCode.apply(null,bytes.subarray(j,j+8192));
   try{LIVE.ws.send(JSON.stringify({realtimeInput:{audio:{data:btoa(bin),mimeType:'audio/pcm;rate=16000'}}}));}catch(err){}
  };
 });
}
function startLive(){
 if(LIVE.active||LIVE.starting)return;
 LIVE.starting=true;
 var lb=$('ainvLiveBtn');if(lb)lb.disabled=true;
 stopAllAudio();
 var panel=$('ainvLivePanel');if(panel)panel.style.display='block';
 var box=$('ainvLiveTranscript');if(box)box.innerHTML='';
 LIVE.inLine=null;LIVE.outLine=null;LIVE.inText='';LIVE.outText='';LIVE.triedFallback=false;
 if(voiceName()==='phone-ur'){liveFail('For Live Voice, select a Gemini voice in Settings (for example Aoede). The Phone Urdu voice cannot run live, and no voice other than the selected one will be used.');return;}
 if(!geminiKey()){liveFail('For Live Voice, add your free Gemini API key in Settings. Live cannot connect without a key.');return;}
 if(typeof WebSocket==='undefined'||(!liveNativeMicAvailable()&&(typeof navigator==='undefined'||!navigator.mediaDevices||!navigator.mediaDevices.getUserMedia))){
  liveFail('Mic/stream for Live Voice is not available on this device. Use the voice note option.');return;}
 LIVE.voice=voiceName();LIVE.active=true;updateLiveBtn();
 liveStatus('Step 1/3: Checking the mic...','#facc15');
 liveStartMic().then(function(){
   LIVE.starting=false;var b=$('ainvLiveBtn');if(b)b.disabled=false;
   if(LIVE.active)liveConnect(LIVE_MODEL);})
 .catch(function(err){liveFail(liveMicErrorMsg(err));});
}
function stopLive(silent){
 var was=LIVE.active;LIVE.active=false;LIVE.setupDone=false;LIVE.starting=false;
 if(LIVE.connectTimer){clearTimeout(LIVE.connectTimer);LIVE.connectTimer=null;}
 LIVE.micResolve=null;LIVE.micReject=null;
 var lb=$('ainvLiveBtn');if(lb)lb.disabled=false;
 if(LIVE.nativeMic){try{Android.stopLiveMic();}catch(e){}LIVE.nativeMic=false;}
 liveFlushPlayback();
 try{if(LIVE.ws){LIVE.ws.onclose=null;LIVE.ws.close();}}catch(e){}LIVE.ws=null;
 try{if(LIVE.proc){LIVE.proc.onaudioprocess=null;LIVE.proc.disconnect();}}catch(e){}LIVE.proc=null;
 try{if(LIVE.src)LIVE.src.disconnect();}catch(e){}LIVE.src=null;
 try{if(LIVE.stream)LIVE.stream.getTracks().forEach(function(t){t.stop();});}catch(e){}LIVE.stream=null;
 try{if(LIVE.ctxIn)LIVE.ctxIn.close();}catch(e){}LIVE.ctxIn=null;
 try{if(LIVE.ctxOut)LIVE.ctxOut.close();}catch(e){}LIVE.ctxOut=null;
 var panel=$('ainvLivePanel');if(panel)panel.style.display='none';
 updateLiveBtn();
 if(was&&!silent)liveLine('AinV Ai','Live is stopped. Both the mic and the connection are off.');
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
 d.innerHTML='<b style="color:'+(mine?'#facc15':'#5eead4')+'">'+(mine?translateText('You'):'AinV Ai')+'</b>'
  +'<div style="display:flex;align-items:center;gap:10px;margin-top:4px">'
  +'<button type="button" class="ainvVnPlay" aria-label="Play voice note" style="width:42px;height:42px;border-radius:50%;flex:none;display:flex;align-items:center;justify-content:center;cursor:pointer;color:#06231c;background:#5eead4;border:none">'+PLAY_SVG+'</button>'
  +'<span style="flex:1;min-width:0;color:'+(mine?'#facc15':'#5eead4')+';white-space:nowrap;overflow:hidden">'+waveBars(opts.seed)+'</span>'
  +'<span style="font-size:13px;opacity:.85">'+fmtDur(secs)+'</span></div>'
  +(opts.transcript?'<div style="font-size:13px;opacity:.8;margin-top:6px">'+esc(opts.transcript)+'</div>':'');
 log.appendChild(d);log.scrollTop=log.scrollHeight;
 var btn=d.querySelector('.ainvVnPlay'),playing=false,timer=null;
 var bubbleKey='vn-'+(++SPEAK_SEQ);
 function setPlay(on){playing=on;btn.innerHTML=on?PAUSE_SVG:PLAY_SVG;btn.setAttribute('aria-label',on?'Stop voice note':'Play voice note');if(!on&&timer){clearTimeout(timer);timer=null;}}
 btn.onclick=function(){
  if(playing){stopAllAudio();return;}
  if(opts.audioUrl){
    /* Apni recording bhi usi ek playback se: pehle sab band. */
    stopAllAudio();
    var gen=PLAY_GEN,a=new Audio(opts.audioUrl);
    CURRENT_AUDIO=a;SPEAKING_KEY=bubbleKey;CURRENT_ONSTOP=setPlay;setPlay(true);
    a.onended=function(){if(CURRENT_AUDIO===a&&gen===PLAY_GEN)stopAllAudio();};
    a.play().catch(function(){if(gen===PLAY_GEN)stopAllAudio();});
  }else{
    speakNow(opts.text||'',bubbleKey,setPlay);
    timer=setTimeout(function(){if(playing&&SPEAKING_KEY===bubbleKey)stopAllAudio();},Math.max(4000,secs*1000+8000));
  }
 };
 return {el:d,play:function(){if(!playing)btn.onclick();}};
}
function isInterim(html){return /soch rahi|thinking|working on it|checking|opening|check kar rahi|Kar rahi hun|intezaar karo|khol rahi hun/i.test(plainText(html));}
function showTyping(){
 var el=$('ainvTyping');if(!el)return;
 el.style.display='flex';
 var log=$('ainvLog');if(log)log.scrollTop=log.scrollHeight;
}
function hideTyping(){var el=$('ainvTyping');if(el)el.style.display='none';}
function isPasswordCard(html){return /Password:|••••|Copy Password/.test(plainText(html));}
function say(html){
 if(isInterim(html)){showTyping();return;}
 hideTyping();
 html=translateText(html);
 var log=$('ainvLog');if(!log)return;
 var sid='s'+(++SPEAK_SEQ);SPEAK_TEXTS[sid]=spokenText(html);
 /* Ek hi jawab: voice note par sirf voice wala, type par sirf likha hua.
    Password card exception hai: masked card likha rahega, voice sirf
    kahegi card dekho, password kabhi bola nahi jayega. */
 if(VOICE_REPLY&&voiceOn()&&!isPasswordCard(html)){
   var vb=voiceBubble({mine:false,text:SPEAK_TEXTS[sid],seed:13});
   if(vb)vb.play();
   return;
 }
 var d=document.createElement('div');
 d.style.cssText='background:rgba(14,116,144,.18);border:1px solid rgba(45,212,191,.35);border-radius:14px;padding:11px 13px;margin:8px 48px 8px 0;line-height:1.55';
 d.innerHTML='<b style="color:#5eead4">AinV Ai</b><br>'+html
  +'<div style="margin-top:8px"><button type="button" class="ainvSpeakBtn" data-ainv-speak="'+sid+'" aria-label="Listen" title="Listen" style="width:30px;height:30px;border-radius:50%;cursor:pointer;color:#ffffff;background:#047857;border:1px solid #065f46;display:inline-flex;align-items:center;justify-content:center;flex:none;padding:0"><svg width="18" height="18" viewBox="0 0 24 24" fill="#ffffff" style="display:block;flex:none" aria-hidden="true"><path d="M3 9v6h4l5 5V4L7 9H3z"/><path d="M15.5 8.5a5 5 0 0 1 0 7M18 6a8.5 8.5 0 0 1 0 12" fill="none" stroke="#ffffff" stroke-width="2.2" stroke-linecap="round"/></svg></button></div>';
 log.appendChild(d);
 var sb=d.querySelector('[data-ainv-speak]');
 if(sb)sb.onclick=function(){var k=sb.getAttribute('data-ainv-speak');speakNow(SPEAK_TEXTS[k],'speak-'+k,function(on){sb.style.background=on?'#b45309':'#047857';sb.setAttribute('aria-label',on?'Stop voice':'Listen');});};
 log.scrollTop=log.scrollHeight;
 if(VOICE_REPLY&&voiceOn()){
   var pv=voiceBubble({mine:false,text:SPEAK_TEXTS[sid],seed:13});
   if(pv)pv.play();
 }
}
function userSay(text){
 var log=$('ainvLog');if(!log)return;
 var d=document.createElement('div');
 d.style.cssText='background:rgba(212,175,55,.14);border:1px solid rgba(212,175,55,.35);border-radius:14px;padding:11px 13px;margin:8px 0 8px 40px;line-height:1.55';
 d.innerHTML='<b style="color:#facc15">'+translateText('You')+'</b><br>'+esc(text);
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
 if(!list.length){box.innerHTML='<span style="opacity:.75">Nothing taught yet.</span>';return;}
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
 var msg=geminiKey()?'Online AI: On ('+geminiModel()+')':'Online AI: Off';
 var el=$('ainvKeyStatus');if(el)el.textContent=msg;
 var st=$('ainvOnlineStatus');if(st){st.textContent=geminiKey()?'● Online':'○ Offline';st.style.color=geminiKey()?'#5eead4':'#facc15';}
 updateLiveBtn();
}
function offlineContext(){
 return savedDevices().then(function(list){
   return 'Offline data summary (passwords are never shared): '+savedBreakdownText(list)+', learned answers '+learnedList().length+'.';
 }).catch(function(){return '';});
}
function geminiCall(model,text,useSearch,ctx){
 var body={
  systemInstruction:{parts:[{text:'Tum AinV Ai ho, AinV Solution app ke andar CCTV, networking aur access control ke assistant. '+(LANG==='en'?'Reply in English.':LANG==='ur'?'Reply in Urdu script.':'Reply in Roman Urdu.')+' GREETING RULE SAKHT: Walaikum Assalam SIRF tab bolo jab user ne khud Assalamu alaikum ya Salam kaha ho. User ne salam nahi kiya to Walaikum Assalam bilkul mat bolo. Hal poochhe to jawab seedha Main theek hun Mussawar se do, baghair salam ke. Hi/Hello ka jawab Hi/Hello. Jawab chhota do: pehli line mein seedha jawab, phir zaroorat ho to 2-3 line detail. Lamba lecture mat do. Site par kaam karne wale technician ki madad karo. Password crack ya bypass kabhi mat batao; sirf official reset tareeqa batao. Tum larki assistant ho: apne liye hamesha feminine grammar use karo (main kar dungi, main samajh gayi, main sakti hun), kabhi sakta ya karunga mat bolo. Saved devices ke sawal par offline summary ke asal numbers use karo, ye mat kaho ke breakdown nahi hai. LAPTOP CONTROL SAKHT RULE: Tum AinV Ai ho aur laptop par tumhare paas asal Full Control hai: app kholna, type karna, click karna, Desktop par text file banana, delete/install/download confirm ke baad karna. Kabhi mat kaho ke system access nahi hai, main app nahi khol sakti, ya main sirf chat hun. Device action wali request app ka control engine khud chalata hai; agar koi kaam waqai mumkin nahi to saaf wajah batao aur qareebi mumkin kaam pesh karo. JHOOTA WAADA SAKHT MANA: Tum sirf text jawab de rahi ho, tum khud koi download, install, browser ya file action nahi chala rahi. Kabhi mat bolo "main download kar rahi hun", "install kar dungi", "browser khol kar shuru kar dun?" ya aisi confirmation mat mango jis par haan sun kar kuch na ho. Download/install/delete/send wali request aye to sirf ye bolo ke chat mein saaf likho jaise "install VLC", phir app ka system confirm karke asal action karega. '+ctx}]},
  contents:CTX.history.slice(-4).concat([{role:'user',parts:[{text:text}]}])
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
function geminiWait(ms){return new Promise(function(r){setTimeout(r,ms);});}
/* Quota guard: ek waqt mein ek hi Gemini request, aur do requeston ke
   beech kam az kam 2.5 second ka gap - per-minute limit burst se bachta hai.
   App-data sawal (saved/vault/scan) pehle hi offline jawab dete hain,
   Gemini sirf asal online sawal par call hoti hai. */
var GEMINI_QUEUE=Promise.resolve(),GEMINI_LAST=0,GEMINI_GAP_MS=2500;
function geminiQueued(fn){
 var run=GEMINI_QUEUE.then(function(){
   var wait=Math.max(0,GEMINI_GAP_MS-(Date.now()-GEMINI_LAST));
   return geminiWait(wait).then(function(){GEMINI_LAST=Date.now();return fn();});
 });
 GEMINI_QUEUE=run.then(function(){},function(){});
 return run;
}
/* Gemini kabhi "download kar rahi hun" jaisa jhoota waada kare to woh
   jawab user tak nahi jata; asal action wali hidayat jati hai. */
function falsePromise(out){
 var s=String(out||'').toLowerCase();
 return /(download|install)\\s+(kar\\s+rahi|kar\\s+dungi|karke|kar\\s+deti|shuru\\s+kar)/.test(s)
  ||/browser\\s+khol\\s+kar[^.]{0,80}(download|install)/.test(s)
  ||/(main|mein)\\s+abhi[^.]{0,60}(download|install)/.test(s);
}
function askGemini(text){
 if(!geminiKey()){
   return Promise.resolve('A Gemini API key is needed for online replies. Add your free key on the Settings page in the sidebar (create it at aistudio.google.com/apikey; no card needed). Until then, offline commands will keep working: "scan", "show the al ghurair password", "seekho: question = answer".');
 }
 if(typeof navigator!=='undefined'&&navigator.onLine===false){
   return Promise.resolve('There is no internet, so the online AI cannot reply. Try offline commands, or turn the internet on and ask again.');
 }
 var useSearch=/\\b(search|latest|news|price|qeemat|firmware)\\b/.test(norm(text));
 return offlineContext().then(function(ctx){
  /* Free models (checked 2026-12-19, teeno free tier): selected pehle,
     phir baqi. 429 ek model ki limit hoti hai, doosra model chal sakta hai.
     503 server busy hai, limit khatam nahi - retry + fallback. */
  var chain=[];[geminiModel(),'gemini-3.5-flash-lite','gemini-3.8-flash','gemini-3.6-flash'].forEach(function(m){if(chain.indexOf(m)<0)chain.push(m);});
  var saw429=false,saw503=false,lastStatus=0;
  function attempt(i,retried){
   if(i>=chain.length){
     if(saw429&&!saw503)return 'The free limit is full right now, Mussawar; all free models are busy or at their limit. Wait a minute and ask again; it is usually the per-minute limit. Offline work (scan, saved, vault) will still work.';
     if(saw503)return 'The Google server is busy right now (503); this is not the limit ending. I also tried another free model. Ask again after a short while; offline work will still work.';
     return 'No reply came from the online AI (error '+lastStatus+'). Check your internet and try again.';
   }
   var model=chain[i];GEMINI_LAST=Date.now();
   return geminiCall(model,text,useSearch,ctx).then(function(res){
    lastStatus=res.status;
    if(res.status===200){
      var c=res.json&&res.json.candidates&&res.json.candidates[0];
      var parts=c&&c.content&&c.content.parts||[];
""";
    }
    private static String js2() {
        return """
      var out=cleanFinalText(parts.filter(function(x){return !x.thought;}).map(function(x){return x.text||'';}).join(''));
      if(out&&falsePromise(out))return 'Mussawar, ye kaam main sirf bol kar nahi karungi. Chat mein saaf likho jaise <b>"install VLC"</b> - phir main confirm karke asal install karungi, aur na ho to saaf bataungi.';
      if(out)return esc(out).replace(/\\n/g,'<br>');
      return attempt(i+1,false);
    }
    if((res.status===400||res.status===404)&&useSearch){
      useSearch=false;return attempt(i,false);
    }
    if(res.status===404)return attempt(i+1,false);
    if(res.status===429){saw429=true;return attempt(i+1,false);}
    if(res.status===503||res.status===500||res.status===502){
      saw503=true;
      if(!retried)return geminiWait(1200).then(function(){return attempt(i,true);});
      return attempt(i+1,false);
    }
    if(res.status===400||res.status===401||res.status===403)return 'The Gemini API key looks wrong or disabled. Check and re-enter the key on the Settings page.';
    return attempt(i+1,false);
   }).catch(function(){
     lastStatus=0;
     if(!retried)return geminiWait(1000).then(function(){return attempt(i,true);});
     return attempt(i+1,false);
   });
  }
  return geminiQueued(function(){return attempt(0,false);});
 }).catch(function(){
   return 'Could not reach the internet. Check your connection; offline commands will still keep working.';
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
  return cleanFinalText(parts.filter(function(x){return !x.thought;}).map(function(x){return x.text||'';}).join(''));
 }).catch(function(){return '';});
}
function handleVoiceNote(audioUrl,seconds,transcript,b64,mime){
 transcript=String(transcript||'').trim();
 function go(txt){
  voiceBubble({mine:true,audioUrl:audioUrl,seconds:seconds,transcript:txt,seed:7});
  if(txt){handle(txt,{voice:true});}
  else{
    VOICE_REPLY=true;
    say('Could not understand the voice. Send the voice note again or type it.');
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
   return 'PoE calculation: '+cams+' cameras x '+w+'W = <b>'+total.toFixed(0)+'W</b> total load. The switch PoE budget should be higher than this (for example '+(Math.ceil(total*1.25/10)*10)+'W or more), otherwise some cameras may turn off.';
 }
 if(!cams)return null;
 var per=mp>=8?12:mp>=4?5:mp>=2?3:4;
 if(/h\\.?264/.test(t))per=Math.round(per*1.8*10)/10;
 var totalMbps=cams*per;
 var out='Estimated bitrate for '+cams+' cameras'+(mp?' ('+mp+'MP)':'')+': <b>'+per+' Mbps</b> per camera, total <b>'+totalMbps+' Mbps</b> NVR incoming. With 20% headroom, the uplink should have at least <b>'+Math.ceil(totalMbps*1.2)+' Mbps</b> free.';
 if(days||/disk|recording|storage|hdd|tb/.test(t)){
   var d=days||7,gb=totalMbps*d*86400/8/1000;
   out+='<br>For '+d+' days of recording you need about <b>'+gb.toFixed(0)+' GB ('+(gb/1000).toFixed(2)+' TB)</b> of disk. Allow a 10-20% margin: '+(gb*1.15/1000).toFixed(2)+' TB.';
 }
 out+='<br><span style="opacity:.8">This is an ESTIMATE; confirm the actual Mbps from the camera Video settings / NVR channel bitrate.</span>';
 return out;
}
var KB=[
 [/offline|band ho|nahi chal|no video|signal nahi/, 'Camera offline checks, in this order:<br>1) Check the port light on the PoE switch and the camera power.<br>2) Test the cable/connector; try another port.<br>3) Ping the IP; no reply means an IP conflict or a cable problem.<br>4) Recheck the IP, username, password and protocol (ONVIF/manufacturer) on the NVR channel.<br>5) Scan with AinV Solution to see whether the camera appears on the network.'],
 [/stutter|ruk ruk|slow|lag|freeze/, 'A stuttering camera is usually bandwidth/uplink load. Add up the Mbps of every camera; stuttering happens when the total is over 70% of uplink capacity. Changing the VLAN/IP series does not create bandwidth - the path must be widened: a separate uplink, the NVR on the core switch, 10G or LACP. Check the total on the AinV Solution Bandwidth / Load page.'],
 [/vlan|trunk|guest/, 'A VLAN means separate networks inside one switch. If the AP has both office and guest SSIDs, keep the port as <b>Trunk</b> so both VLANs travel separately on one cable. To stop guests reaching the cameras, always add an inter-VLAN block rule on the router/firewall; a VLAN alone is not security. Three VLANs do not need three uplinks; one trunk uplink carries them all.'],
 [/poe|power.*camera|camera.*power/, 'With PoE, check two things: per-port watts (a normal camera is 6-12W, PTZ more) and the switch total PoE budget. If the total load exceeds the budget, some ports turn off. For example, write "16 camera poe" and I will calculate it.'],
 [/ip conflict|duplicate ip|same ip/, 'Signs of an IP conflict: the camera comes and goes, and ping reply times change. Fix: scan to find the duplicate IP, give every camera a static IP or DHCP reservation, and keep a record of the range. AinV Solution Batch IP Plan can make a clean plan.'],
 [/recording nahi|record nahi|not recording|playback/, 'If the NVR is not recording, check: HDD status/health and format, whether the recording schedule is on, channel recording enabled, correct date/time, and the overwrite setting when the disk is full. Confirm live view first, then playback.'],
 [/reset|bhool gaya|bhool gaye|forgot|lost password|password yaad nahi/, 'Password reset is done only through the official process:<br><b>Hikvision:</b> Forgot Password in SADP/HiTools, export the XML/QR, send it to the supplier, and apply the key you receive.<br><b>Dahua:</b> ConfigTool/DMSS QR or the NVR local Forgot Password flow.<br><b>UNV:</b> EZTools QR/email code.<br>The AinV Solution Device Reset page prepares the request. I do not crack or bypass passwords.'],
 [/subnet|usable ip|kitne ip|24/, 'A /24 subnet has 256 addresses: .0 network, .255 broadcast, and the gateway is usually .1. About <b>253 IPs</b> are left for cameras. 300 cameras will not fit in one /24; you need another subnet or a /23.'],
 [/bitrate|mbps.*camera|camera.*mbps/, 'Ways to see a camera Mbps: the NVR channel bitrate/throughput screen, Max Bitrate in the camera web page Video settings (CBR stays fixed, VBR changes with the scene), or managed switch port statistics. Estimate: 2MP 2-4 Mbps, 4MP 4-6 Mbps, 4K 8-16 Mbps.']
];
function savedDevices(){
 try{var d=JSON.parse(localStorage.getItem('netvora_devices')||'[]');if(Array.isArray(d)&&d.length)return Promise.resolve(d);}catch(e){}
 try{var s=JSON.parse(localStorage.getItem('netvora_saved')||'[]');if(Array.isArray(s)&&s.length)return Promise.resolve(s);}catch(e){}
 if(!isAndroid&&window.fetch)return fetch('/api/all').then(function(r){return r.json();}).then(function(j){return j.devices||[];}).catch(function(){return [];});
 return Promise.resolve([]);
}
function deviceKind(d){
 var t=((d.type||'')+' '+(d.category||'')+' '+(d.model||'')+' '+(d.name||'')+' '+(d.hostname||'')).toLowerCase();
 if(/\\bnvr\\b|network video/.test(t))return 'NVR';
 if(/\\b(dvr|xvr)\\b/.test(t))return 'DVR';
 if(/camera|ipc|ipcam|cctv/.test(t))return 'Camera';
 if(/zkteco|\\bzk\\b|attendance|access/.test(t))return 'ZK';
 if(/router|switch|gateway/.test(t))return 'Router/Switch';
 if(/mobile|phone/.test(t))return 'Mobile';
 if(/laptop|desktop|\\bpc\\b/.test(t))return 'Laptop/PC';
 return 'Other';
}
function deviceBrand(d){
 var b=String(d.brand||d.vendor||'').trim();if(b)return b;
 var t=((d.model||'')+' '+(d.name||'')+' '+(d.hostname||'')+' '+(d.type||'')).toLowerCase();
 var pairs=[['hikvision','Hikvision'],['dahua','Dahua'],['imou','Dahua'],['uniview','UNV'],['unv','UNV'],['wisenet','Wisenet'],['hanwha','Wisenet'],['cp plus','CP Plus'],['cpplus','CP Plus'],['zkteco','ZKTeco'],['ezviz','EZVIZ']];
 for(var i=0;i<pairs.length;i++)if(t.indexOf(pairs[i][0])>=0)return pairs[i][1];
 return 'Unknown brand';
}
function savedBreakdown(list){
 var kinds={},brands={},online=0,offline=0;
 (list||[]).forEach(function(d){
   var k=deviceKind(d);kinds[k]=(kinds[k]||0)+1;
   var b=deviceBrand(d);brands[b]=(brands[b]||0)+1;
   var st=String(d.status||'').toLowerCase();
   if(/online|up|reachable/.test(st))online++;else if(/offline|down|unreachable/.test(st))offline++;
 });
 return {total:(list||[]).length,kinds:kinds,brands:brands,online:online,offline:offline};
}
function savedBreakdownText(list){
 var b=savedBreakdown(list);
 function part(o){return Object.keys(o).sort(function(x,y){return o[y]-o[x];}).map(function(k){return k+' '+o[k];}).join(', ');}
 return 'saved devices total '+b.total+(b.total?' ('+part(b.kinds)+'; brand: '+part(b.brands)+')':'');
}
function savedAnswer(t){
 return savedDevices().then(function(list){
  CTX.lastSaved=list;
  var b=savedBreakdown(list);
  if(!b.total)return 'There are no devices in Saved Devices yet, Mussawar. Scan and tap Save, then I will count and tell you.';
  function part(o){return Object.keys(o).sort(function(x,y){return o[y]-o[x];}).map(function(k){return k+' <b>'+o[k]+'</b>';}).join(', ');}
  var want=/\\bnvr\\b/.test(t)?'NVR':/\\b(dvr|xvr)\\b/.test(t)?'DVR':/camera|cam\\b/.test(t)?'Camera':'';
  var brandWant='';Object.keys(b.brands).forEach(function(br){if(t.indexOf(br.toLowerCase())>=0)brandWant=br;});
  var head='Total saved devices: <b>'+b.total+'</b>, Mussawar.<br>Type: '+part(b.kinds)+'.<br>Brand: '+part(b.brands)+'.';
  if(b.online||b.offline)head+='<br>Online <b>'+b.online+'</b>, Offline <b>'+b.offline+'</b>.';
  var match=list.filter(function(d){return (!want||deviceKind(d)===want)&&(!brandWant||deviceBrand(d)===brandWant);});
  if((want||brandWant)&&match.length){
    head+='<br><br>'+(want||brandWant)+' matching <b>'+match.length+'</b>:<br>'+match.slice(0,16).map(function(d){
      return '&bull; <b>'+esc(d.name||d.hostname||d.ip||'Device')+'</b> '+esc(d.ip||'')+' '+esc(deviceBrand(d))+(d.model?' '+esc(d.model):'');
    }).join('<br>');
  }
  head+='<br>Filters are also set on the Saved Devices page: All / Camera / NVR / DVR / Brand / Online / Offline, with search.';
  return head;
 });
}
function searchSaved(q){
 return savedDevices().then(function(list){
  var hits=list.filter(function(d){return JSON.stringify(d).toLowerCase().indexOf(q)>=0;});
  if(!hits.length)return '"'+esc(q)+'" was not found in Saved Devices. Total saved: '+list.length+'.';
  return 'Found '+hits.length+' in Saved Devices:<br>'+hits.slice(0,8).map(function(d){
   return '&bull; <b>'+esc(d.name||d.ip||'Device')+'</b> '+esc(d.ip||'')+' '+esc(d.brand||d.type||'')+(d.mac?' MAC '+esc(d.mac):'');
  }).join('<br>');
 });
}
function vaultState(){
 try{return (window.NetvoraVaultUI&&window.NetvoraVaultUI._state)||null;}catch(e){return null;}
}
function prefillVaultSearch(q){
 var inputs=document.querySelectorAll('#nvVaultSearch');
 for(var i=0;i<inputs.length;i++){inputs[i].value=q;}
 if(window.NetvoraVaultUI&&typeof window.NetvoraVaultUI.renderEntries==='function'){
   try{window.NetvoraVaultUI.renderEntries(q);}catch(e){}
 }
}
var VAULT_STOP={site:1,vault:1,mein:1,men:1,main:1,check:1,karke:1,karo:1,kar:1,k:1,batao:1,btao:1,bata:1,password:1,pasword:1,passward:1,pwd:1,pass:1,username:1,user:1,uname:1,kya:1,kia:1,hai:1,hen:1,hain:1,ka:1,ki:1,ke:1,dhundo:1,dhondo:1,search:1,find:1,dikhao:1,kholo:1,open:1,app:1,andar:1,nvr:1,dvr:1,camera:1,cam:1,device:1,ip:1,address:1,aur:1,or:1,bhi:1,ye:1,wo:1,is:1,us:1,wala:1,wali:1,wale:1,please:1,mujhe:1,mere:1,mera:1,chahiye:1,do:1,de:1,dedo:1,show:1,tell:1,give:1,what:1,the:1,of:1,for:1,login:1,detail:1,details:1,info:1};
function extractVaultQuery(t){
 return t.split(/\\s+/).filter(function(w){return w&&w.length>1&&!VAULT_STOP[w];}).join(' ').trim();
}
function cleanCred(v){
 var s=String(v==null?'':v).trim();
 if(!s||s==='-'||s==='—'||s==='–'||/^n\\/?a$/i.test(s)||/^none$/i.test(s)||/^null$/i.test(s))return '';
 return s;
}
function entryUser(e){return cleanCred(e.username||e.user||e.login||e.uname||e.userName);}
function entryPass(e){
 var p=cleanCred(e.password||e.pass||e.pwd||e.passwd);
 if(p)return p;
 if(Array.isArray(e.passwords))return e.passwords.map(cleanCred).filter(Boolean).join(' / ');
 return '';
}
function entryHay(e){
 return [e.site,e.location,e.deviceType,e.deviceName,entryUser(e),e.ip,e.notes].filter(Boolean).join(' ').toLowerCase();
}
function vaultMatches(q,t){
 var st=vaultState();if(!st||!st.pin)return null;
 var tokens=q.split(/\\s+/).filter(Boolean);
 var dev=/\\bnvr\\b/.test(t)?'nvr':/\\bdvr\\b/.test(t)?'dvr':/\\b(camera|cam)\\b/.test(t)?'camera':'';
 var scored=[];
 (st.entries||[]).forEach(function(e){
   var hay=entryHay(e),site=String(e.site||'').toLowerCase(),score=0,hit=0;
   if(q&&site===q)score+=100;
   else if(q&&site.indexOf(q)>=0)score+=50;
   tokens.forEach(function(tok){
     if(site.split(/[^a-z0-9]+/).indexOf(tok)>=0){score+=12;hit++;}
     else if(hay.indexOf(tok)>=0){score+=5;hit++;}
   });
   if(tokens.length&&hit===0)return;
   if(tokens.length>1&&hit<tokens.length&&score<50)return;
   if(dev&&hay.indexOf(dev)>=0)score+=4;
   scored.push({e:e,score:score});
 });
 scored.sort(function(x,y){return y.score-x.score;});
 if(scored.length>1){
   var top=scored[0].score;
   if(top>=50)scored=scored.filter(function(x){return x.score>=top-10;});
 }
 return scored.slice(0,8).map(function(x){return x.e;});
}
function entryAnswer(e){
 CTX.lastEntry=e;
 var user=entryUser(e),pass=entryPass(e);
 var html='<b>'+esc(e.site)+'</b>'+(e.deviceType?' ('+esc(e.deviceType)+')':'')+'<br>';
 if(e.deviceName)html+='Device: '+esc(e.deviceName)+'<br>';
 if(e.location)html+='Location: '+esc(e.location)+'<br>';
 if(e.ip)html+='IP: <b>'+esc(e.ip)+'</b><br>';
 if(user)html+='Username: <b>'+esc(user)+'</b><br>';
 if(pass){
   html+='Password: <b class="ainvPw">••••••••</b> '
     +'<button type="button" class="ainvChip" data-ainv-show="1">Show</button>'
     +'<button type="button" class="ainvChip" data-ainv-copy="1">Copy Password</button>';
 }
 if(!user&&!pass)html+='No username/password is saved in this entry, Mussawar. Open this entry in Site Vault, enter the username/password and save it, then I will tell you here.';
 else if(!pass)html+='No password is saved in this entry.';
 else if(!user)html+='<br>No username is saved in this entry.';
 return html;
}
function wireEntryButtons(){
 var log=$('ainvLog');if(!log)return;
 var shows=log.querySelectorAll('[data-ainv-show]:not([data-wired])');
 Array.prototype.forEach.call(shows,function(b){
   b.setAttribute('data-wired','1');
   b.onclick=function(){
     var span=b.parentNode.querySelector('.ainvPw');
     if(span&&CTX.lastEntry){var hidden=span.textContent.indexOf('•')>=0;span.textContent=hidden?entryPass(CTX.lastEntry):'••••••••';b.textContent=hidden?'Hide':'Show';}
   };
 });
 var copies=log.querySelectorAll('[data-ainv-copy]:not([data-wired])');
 Array.prototype.forEach.call(copies,function(b){
   b.setAttribute('data-wired','1');
   b.onclick=function(){
     if(!CTX.lastEntry)return;
     var v=entryPass(CTX.lastEntry);
     if(window.Android&&Android.copyText)Android.copyText(v);
     else if(navigator.clipboard&&navigator.clipboard.writeText)navigator.clipboard.writeText(v);
     b.textContent='Copied';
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
   return 'The vault is locked; unlock it with your PIN and I will tell you. Opened Site Vault'+(q?' and set the search to "'+esc(q)+'"':'')+'. After the vault opens, ask the same question again and I will answer in chat.';
 }
 if(!q){
   return 'Which site should I check? Tell me the name, for example: "bcg sharjah camp password". There are '+(st.entries||[]).length+' entries in the vault.';
 }
 prefillVaultSearch(q);
 var matches=vaultMatches(q,t)||[];
 CTX.lastMatches=matches;
 if(!matches.length){
   var near=(st.entries||[]).filter(function(e){return String(e.site||'').toLowerCase().indexOf(q.split(' ')[0])>=0;}).slice(0,5);
   return '"'+esc(q)+'" was not found in the vault, Mussawar.'+(near.length?'<br>Nearby names are:<br>'+near.map(function(e){return '&bull; <b>'+esc(e.site)+'</b>'+(e.deviceType?' ('+esc(e.deviceType)+')':'');}).join('<br>')+'<br>Which of these sites is it? Tell me the name.':' Please give the site name a little more clearly.');
 }
 if(matches.length===1){
   return 'Found:<br>'+entryAnswer(matches[0]);
 }
 return 'Found '+matches.length+' entries for "'+esc(q)+'" in the vault. Which one?<br>'
   +matches.map(function(e,i){
     var u=entryUser(e);
     return (i+1)+') <b>'+esc(e.site)+'</b>'+(e.deviceType?' ('+esc(e.deviceType)+')':'')+(u?' — '+esc(u):'')+(e.ip?' — '+esc(e.ip):'');
   }).join('<br>')
   +'<br>Say "first one" or the number, and I will tell you that password.';
}
function searchVault(q){return vaultLookup('site vault mein '+q+' dhundo');}

/* Vault -> Site Portal command (v1.5.12.35): "Site vault men jo bhi sites
   hai unke site portal bana do site name k hisab se" is an ACTION, not a
   vault search. Roman Urdu + English forms; a password question that only
   mentions the portal (no bana/create/make) still goes to vault search. */
function isVaultPortalCommand(t){
 t=' '+String(t||'').toLowerCase()+' ';
 if(!/\\bportal\\b/.test(t))return false;
 if(/\\b(bana|banao|banado|banaein|create|make|generate)\\b/.test(t))return true;
 if(/\\b(vault|sites?)\\b/.test(t)&&/\\b(add|shamil)\\b/.test(t))return true;
 return false;
}
function vaultToPortal(){
 var st=vaultState();
 if(!st||!st.pin){
   openPage('vault');
   return 'Site Vault band hai, Mussawar. Pehle PIN se vault kholo, phir yehi bolo — main vault ki saari sites ke Site Portal bana dungi. Site Vault khol diya hai.';
 }
 var api=window.AinViewNvrCompare;
 if(!api||typeof api.createSitesFromVault!=='function'){
   return 'Site Portal wala hissa abhi load nahi hua, Mussawar. App band kar ke dobara kholo, phir yehi bolo.';
 }
 var res=api.createSitesFromVault(st.entries||[]);
 var h='Ho gaya, Mussawar. Site Vault se <b>'+res.created.length+' site(s)</b> Site Portal mein bana di hain';
 if(res.updated&&res.updated.length)h+=', <b>'+res.updated.length+' site(s)</b> ki missing details update kar di hain (purani camera details waisi ki waisi hain)';
 var upToDate=res.existing.length-((res.updated||[]).length);
 if(upToDate>0)h+=', aur <b>'+upToDate+' site(s)</b> pehle se Site Portal mein thi, duplicate nahi bana';
 h+='.';
 if(res.created.length){
   h+='<br>Nayi sites:<br>'+res.created.slice(0,10).map(function(n){return '&bull; <b>'+esc(n)+'</b>';}).join('<br>');
   if(res.created.length>10)h+='<br>... aur '+(res.created.length-10)+' aur. Poori list Site Portal mein hai.';
 }
 if(res.skipped)h+='<br>'+res.skipped+' entry bina site name ke thi, wo chhor di.';
 h+='<br>Har site par vault wali details (device, IP, username, location) add kar di hain aur <b>NVR Collect pending</b> ka nishan laga diya hai — site par ja kar NVR se Collect kar ke Save Site Data usi naam se karna, camera details usi entry mein merge ho jayengi.';
 if(res.passwordsSkipped)h+='<br>Passwords copy nahi kiye — wo Site Vault mein hi mehfooz hain. Portal mein password chahiye to Site Portal mein site khol kar Edit mein Portal PIN ke saath add karna, wahan PIN-encrypted save hota hai.';
 return h;
}


/* Chat mein site data dena (v1.5.12.35): "ye data vault mein add kar do:
   site X, IP ..., username ..., password ..." -> Site Vault mein add, aur
   vault save ke saath Site Portal khud sync (site bane ya update ho).
   Password jawab mein repeat nahi hota, Gemini history mein nahi jata. */
function parseSiteData(text){
 var raw=String(text||'');
 function grab(re){var m=raw.match(re);return m?m[1].trim().replace(/[,;]+$/,''):'';}
 var site=grab(/\\bsite(?:\\s*name)?\\s*[:=\\-]\\s*([^\\n,;]+)/i)
   ||grab(/\\bsite\\s+(?:ka\\s+naam|name)\\s+(?:hai\\s+)?([^\\n,;]+)/i)
   ||grab(/\\bsite\\s+([A-Za-z0-9][^\\n,;]{0,60}?)(?:,|;|\\s+ip\\b|\\s+username\\b)/i);
 var ip=(raw.match(/\\b\\d{1,3}(?:\\.\\d{1,3}){3}\\b/)||[])[0]||'';
 var user=grab(/\\b(?:username|user\\s*name|user|login)\\s*[:=\\-]?\\s*([A-Za-z0-9._@\\-]+)/i);
 var pass=grab(/\\b(?:password|pasword|passward|pwd|pass)\\s*[:=\\-]\\s*(\\S+)/i)
   ||grab(/\\b(?:password|pasword|pwd)\\s+(?:hai\\s+)?(\\S+)/i);
 var device=grab(/\\b(?:device|nvr|dvr|camera|cam)\\s*(?:name|no\\.?)?\\s*[:=\\-]\\s*([^\\n,;]+)/i);
 var location=grab(/\\b(?:location|address|jagah)\\s*[:=\\-]\\s*([^\\n,;]+)/i);
 if(!site)return null;
 var type=/\\bnvr\\b/i.test(raw)?'NVR':/\\bdvr\\b/i.test(raw)?'DVR':/\\b(camera|cam)\\b/i.test(raw)?'Camera':'';
 return {site:site,location:location,deviceType:type,deviceName:device||type,
   ip:ip,username:user,password:pass};
}
function isSiteDataAdd(text,t){
 if(!parseSiteData(text))return false;
 var d=parseSiteData(text);
 if(!d.ip&&!d.username&&!d.password)return false;
 return /\\b(add|save|shamil|rakh|likh)\\b/.test(t)||/\\b(vault|portal)\\b/.test(t)
   ||/site\\s*[:=\\-]/.test(String(text).toLowerCase());
}
function addSiteDataFromChat(text){
 var d=parseSiteData(text);
 if(!d)return 'Site ka naam saaf nahi mila, Mussawar. Is tarah likho: "vault mein add kar do: site Dar Al Buteen 1, IP 192.168.1.10, username admin, password ..." — password yahan chat mein likha to vault mein encrypted save hoga, main jawab mein repeat nahi karungi.';
 var st=vaultState(),ui=window.NetvoraVaultUI;
 if(!st||!st.pin||!ui||typeof ui.addEntries!=='function'){
   openPage('vault');
   return 'Site Vault band hai, Mussawar. Pehle PIN se vault kholo, phir yehi data dobara bhejo — main vault mein add kar ke Site Portal bhi sync kar dungi. Data maine kahin plain save nahi kiya. Site Vault khol diya hai.';
 }
 return ui.addEntries([d]).then(function(r){
   var sync=r.sync||{};
   var h='Ho gaya, Mussawar. <b>'+esc(d.site)+'</b> ka data ';
   h+=r.added?'Site Vault mein add kar diya hai (encrypted).':'pehle se Site Vault mein tha, duplicate nahi banaya.';
   if((sync.created||[]).indexOf(d.site)>=0)h+='<br>Site Portal mein <b>'+esc(d.site)+'</b> ki site bhi bana di hai, NVR Collect pending ke nishan ke saath.';
   else if((sync.updated||[]).indexOf(d.site)>=0)h+='<br>Site Portal mein <b>'+esc(d.site)+'</b> pehle se thi, uski missing details update kar di hain — purani camera details waisi ki waisi hain.';
   else h+='<br>Site Portal sync ho gaya hai, alag se site nahi banani padegi.';
   h+='<br>Password vault mein encrypted hai; portal ke plain record mein copy nahi kiya.';
   return h;
 }).catch(function(){return 'Data add nahi ho saka, Mussawar. Vault khula hai ya nahi check kar ke dobara bhejo.';});
}

function helpText(){
 return 'I am <b>AinV Ai</b>. When online, I think and search with Gemini to answer; offline, I search the app data.<br>&bull; "scan"<br>&bull; "show saved devices" or "search 192.168.0.169"<br>&bull; "show the al ghurair password" (Roman Urdu spellings also work)<br>&bull; "vault ki sites ke site portal bana do" - Site Portal entries from Site Vault<br>&bull; "nvr compare" - NVR list vs network scan<br>&bull; "10 camera 4MP bandwidth" / "16 camera 7 days recording disk"<br>&bull; "seekho: gate camera ka IP = 192.168.1.64"<br>&bull; "laptop is slow, check it" (on the laptop)<br>&bull; "full control: open Notepad and type Salam" (control by looking at the laptop screen)<br>&bull; "install vlc" / "delete this file" - I will confirm first<br>&bull; Ask any CCTV/network question online';
}
/* Laptop control (desktop only): diagnose bina confirm, action confirm ke baad.
   Whitelist actions backend mein hain; Gemini output se kabhi command nahi chalti. */
function laptopPost(path,body){
 return fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body||{})})
  .then(function(r){return r.json();});
}
function laptopOnly(){return 'This is a laptop task, Mussawar; it cannot be done from the phone. Open AinV Solution on the laptop and tell AinV Ai the same thing, and I will check and tell you there.';}
function fmtDiagnose(d){
 var h='<b>Laptop diagnosis</b><br>';
 if(d.os)h+='System: '+esc(d.os)+'<br>';
 if(d.cpu_pct!=null)h+='CPU load: <b>'+esc(d.cpu_pct)+'%</b> ('+esc(d.cpu_cores)+' cores)<br>';
 else if(d.load)h+='CPU load average: <b>'+esc(d.load.join(', '))+'</b> ('+esc(d.cpu_cores)+' cores)<br>';
 if(d.ram_total_gb)h+='RAM: <b>'+esc(d.ram_total_gb-d.ram_free_gb)+' / '+esc(d.ram_total_gb)+' GB</b> used ('+esc(d.ram_used_pct)+'%)<br>';
 if(d.disk&&d.disk.total_gb)h+='Disk: <b>'+esc(d.disk.free_gb)+' GB free</b> / '+esc(d.disk.total_gb)+' GB ('+esc(d.disk.used_pct)+'% full)<br>';
 if(d.battery_pct)h+='Battery: <b>'+esc(d.battery_pct)+'%</b><br>';
 if(d.startup_count)h+='Startup programs: '+esc(d.startup_count)+'<br>';
 if(d.top&&d.top.length)h+='Top programs by load:<br>'+d.top.map(function(p){return '&bull; <b>'+esc(p.name)+'</b> — RAM '+esc(p.ram_mb)+' MB'+(p.cpu_pct?' , CPU '+esc(p.cpu_pct)+'%':'');}).join('<br>')+'<br>';
 if(d.notes&&d.notes.length)h+='<b>Result:</b> '+esc(d.notes.join(' '));
 return h;
}
function confirmAction(action,target,label,extra){
 CTX.pendingAction={action:action,target:target,extra:extra||null};
 return label+'<br><b>Shall I do it?</b> Say "yes" and I will do it; say "no" and I will stop.';
}
/* Known software: official download page + winget name. Download/install
   request par AinV Ai sirf bolti nahi: confirm ke baad asal action hota
   hai (winget install, na ho to official page browser mein). Jo software
   is list mein nahi, us par bhi winget try hota hai aur fail saaf bataya
   jata hai - kabhi jhoota "kar rahi hun" nahi. */
var OFFICIAL_APPS={
 'vlc':{name:'VLC media player',url:'https://www.videolan.org/vlc/download-windows.html'},
 'vlc media player':{name:'VLC media player',url:'https://www.videolan.org/vlc/download-windows.html'},
 'chrome':{name:'Google Chrome',url:'https://www.google.com/chrome/'},
 'google chrome':{name:'Google Chrome',url:'https://www.google.com/chrome/'},
 'firefox':{name:'Mozilla Firefox',url:'https://www.mozilla.org/firefox/download/'},
 '7zip':{name:'7-Zip',url:'https://www.7-zip.org/download.html'},
 '7 zip':{name:'7-Zip',url:'https://www.7-zip.org/download.html'},
 'notepad++':{name:'Notepad++',url:'https://notepad-plus-plus.org/downloads/'},
 'obs':{name:'OBS Studio',url:'https://obsproject.com/download'},
 'obs studio':{name:'OBS Studio',url:'https://obsproject.com/download'},
 'zoom':{name:'Zoom',url:'https://zoom.us/download'},
 'anydesk':{name:'AnyDesk',url:'https://anydesk.com/download'},
 'teamviewer':{name:'TeamViewer',url:'https://www.teamviewer.com/download/windows/'},
 'winrar':{name:'WinRAR',url:'https://www.rarlab.com/download.htm'},
 'vs code':{name:'Visual Studio Code',url:'https://code.visualstudio.com/download'},
 'visual studio code':{name:'Visual Studio Code',url:'https://code.visualstudio.com/download'},
 'python':{name:'Python',url:'https://www.python.org/downloads/windows/'},
 'git':{name:'Git',url:'https://git-scm.com/download/win'},
 'whatsapp':{name:'WhatsApp',url:'https://www.whatsapp.com/download'},
 'telegram':{name:'Telegram Desktop',url:'https://desktop.telegram.org/'}
};
function cleanAppName(s){
 return String(s||'').toLowerCase()
  .replace(/\\b(download|install|setup|software|app|program|karke|kar ke|karna hai|karna|karo|kar do|kar dena|kar dein|kar den|kardo|kar|chahiye|laga do|lagao|laga|laptop|computer|pc|par|pe|mein|ka|ki|ke|ko|se|aur|phir|abhi|please|plz|zara|mujhe|mujhy|ek|the|a|an|official|latest|new|version|windows)\\b/g,' ')
  .replace(/[^a-z0-9+ ]/g,' ').replace(/\\s+/g,' ').trim();
}
/* Download/install intent har boli mein pakdo, taake ye Gemini chat mein
   ja kar sirf waada na ban jaye. Sawal (kaise/how) intent nahi hai. */
function parseInstallIntent(t){
 if(/uninstall/.test(t))return null;
 if(/(kaise|how to|tareeqa|tarika|kyun|why)\\b/.test(t))return null;
 var wantsInstall=/\\binstall\\b/.test(t)||/\\blaga (do|dena|dein)\\b/.test(t);
 var wantsDownload=/\\bdownload\\b/.test(t)||/\\bsetup\\b/.test(t);
 if(!wantsInstall&&!wantsDownload)return null;
 if(!wantsInstall&&wantsDownload&&!/(karo|kar do|kar dena|kar dein|chahiye|setup)/.test(t))return null;
 var name=cleanAppName(t);
 if(!name||name.length<2)return {name:'',known:null,wantsInstall:wantsInstall};
 return {name:name,known:OFFICIAL_APPS[name]||null,wantsInstall:wantsInstall};
}
/* Control intent: device action wali request Gemini chat se PEHLE yahan
   pakdi jati hai. Aam app/file kaam deterministic steps se chalta hai
   (Gemini key ke baghair bhi); screen-click wala kaam Full Control panel
   mein auto-start hota hai. Sawal (kaise/kyun/batao) control nahi hai. */
function extractTypedText(s){
 var str=String(s||'').trim();
 var q=str.match(/["\\u201c]([^"\\u201d]+)["\\u201d]/)||str.match(/'([^']+)'/);
 if(q)return q[1].trim();
 var m=str.match(/(?:likho|likh do|type karo|type kar do|type|write|content)\\s*[:\\-]\\s*(.+)$/i)
   ||str.match(/(?:likho|likh do|type karo|type kar do|write)\\s+(?:ye\\s+)?(.+)$/i)
   ||str.match(/(?:usme|us mein|isme)\\s+(.+?)\\s+(?:likho|likh do|write)\\b/i);
 var txt=m?m[1].trim():'';
 txt=txt.replace(/\\s*[.。]?\\s*(?:phir|fir|then|aur phir)\\s+(?:mujhe\\s+)?(?:batao|bata do|batana|tell me).*$/i,'');
 txt=txt.replace(/\\s*[.。]?\\s*(?:mujhe\\s+)?(?:batao|bata do)\\s+(?:ho gaya|done).*$/i,'');
 return txt.replace(/[\\s.]+$/,'').trim();
}
function parseControlTask(t,text){
 var raw=String(text||'').trim();
 var s=raw.replace(/^(?:laptop\\s+control|full\\s*control(?:\\s*mode)?|jarvis|control)\\s*(?:use\\s+karo|karo|kar\\s+do|use\\s+kar\\s+ke)?\\s*[:.\\-]?\\s*/i,'').trim();
 var st=norm(s);
 if(!s)return null;
 if(/vault|site portal|saved devices|scanner page|bandwidth|calculator|batch ip|nvr compare|password bata|password kya/.test(st))return null;
 if(/^(kaise|kyun|kya|kia|how|why|what)\\b/.test(st)&&!/kholo|banao|likho|delete|install|download|band karo|click/.test(st))return null;
 if(/(kaise|how to|tareeqa|tarika)\\b/.test(st)&&/(kholo|banao|likho|delete|install)/.test(st))return null;
 var m,content='';
 /* Desktop/file banana: "Desktop par ek text file banao test.txt",
    "test.txt file banao aur usme likho: Salam" */
 m=s.match(/([\\w\\-]+\\.(?:txt|md|csv|log|json))\\b/i);
 if(m&&/(banao|bana do|create|make|likho|write)/.test(st)){
   content=extractTypedText(s);
   var fname=m[1].trim().replace(/^(?:ek|a|the|text|file)\\s+/i,'');
   var where=/documents/.test(st)?'Documents/':(/downloads/.test(st)?'Downloads/':'Desktop/');
   return {kind:'file',action:'write_file',target:where+fname,content:content.trim(),
     label:'Create '+fname+' on the '+where.replace('/','')};
 }
 if(/(folder|directory)\\s+(banao|bana do|create|make)|(?:banao|create|make)\\s+(?:ek\\s+|a\\s+)?(?:folder|directory)/.test(st)){
   m=s.match(/(?:folder|directory)\\s+(?:banao|bana do|create|make)?\\s*[:\\-]?\\s*([\\w .\\-]+)$/i)
     ||s.match(/(?:banao|create|make)\\s+(?:ek\\s+|a\\s+)?(?:folder|directory)\\s+([\\w .\\-]+)$/i);
   if(m)return {kind:'file',action:'mkdir',target:'Desktop/'+m[1].trim(),content:'',
     label:'Create folder '+m[1].trim()+' on the Desktop'};
 }
 /* App kholo + type: "Notepad kholo aur usme ye likho: AinV Ai test OK" */
 m=s.match(/^(.+?)\\s+(?:kholo|open karo|open kar do|chalao|start karo)\\b\\s*(?:aur|and)?\\s*(?:usme|us mein|isme|in it)?\\s*(?:ye\\s+)?(?:likho|type karo|type|write)\\s*[:\\-]?\\s*(.+)$/i)
   ||s.match(/^(?:open|kholo)\\s+(.+?)\\s+(?:aur|and)\\s+(?:usme\\s+|ye\\s+)?(?:likho|type|write)\\s*[:\\-]?\\s*(.+)$/i);
 if(m){var typed=extractTypedText(s)||m[2].trim().replace(/[\\s.]+$/,'');
   var steps=[{action:'open_app',app:m[1].trim(),target:m[1].trim()},{action:'wait'}];
   if(/notepad/i.test(m[1]))steps.push({action:'key',keys:'ctrl+n',target:'new empty Notepad tab'},{action:'wait'});
   steps.push({action:'type',text:typed,target:'typed text'});
   return {kind:'steps',label:'Open '+m[1].trim()+' and type: '+typed,steps:steps};}
 /* Sirf type: "likho: Salam" / "type karo Salam" */
 m=s.match(/^(?:likho|type karo|type kar do|type|write)\\s*[:\\-]\\s*(.+)$/i)
   ||s.match(/^(?:likho|type karo|type kar do)\\s+(.+)$/i);
 if(m)return {kind:'steps',label:'Type on the laptop',
   steps:[{action:'type',text:extractTypedText(s)||m[1].trim(),target:'typed text'}]};
 /* App kholo: "Notepad kholo", "Chrome open karo", "open Notepad" */
 m=s.match(/^(.+?)\\s+(?:kholo|open karo|open kar do|chalao|start karo)$/i)
   ||s.match(/^(?:open|kholo|launch)\\s+(.+)$/i);
 if(m&&!/nahi|error|page|vault|scanner|saved|home|site|settings/.test(norm(m[1])))
   return {kind:'steps',label:'Open '+m[1].trim(),
     steps:[{action:'open_app',app:m[1].trim(),target:m[1].trim()}]};
 /* Click/screen wala kaam: Full Control vision engine */
 if(/(click karo|click kar do|screen par|button dabao|dabao|scroll karo|right click|double click)/.test(st))
   return {kind:'panel',task:s};
 return null;
}
function runControlSteps(task){
 say(fcPanelHtml(task.label));
 setTimeout(function(){
   fcWire();
   if(isAndroid)return;
   FC.task=task.label;FC.steps=0;FC.running=true;
   fcState('Running...');
   fcLog('Starting: '+task.label);
   laptopPost('/api/laptop/fc/start',{task:task.label}).then(function(){
     var chain=Promise.resolve();
     task.steps.forEach(function(step){
       chain=chain.then(function(){
         if(!FC.running)return null;
         if(step.action==='wait'){
           fcLog('Waiting for the app to open...');
           return new Promise(function(res){setTimeout(res,1200);});
         }
         fcLog('Doing: '+step.action+' '+(step.target||step.app||''));
         return laptopPost('/api/laptop/fc/action',{action:step,confirm:false})
           .then(function(r){
             if(r.need_confirm){
               return fcConfirm(r.action||step).then(function(yes){
                 if(!yes){fcLog('You said no, so I did not do it.');fcStop('not confirmed');return null;}
                 return laptopPost('/api/laptop/fc/action',{action:step,confirm:true});
               });
             }
             return r;
           }).then(function(r){
             if(!r)return null;
             if(!r.ok&&step.action==='key'){fcLog('Problem: '+(r.message||'key failed')+' - continuing with the next step.');return null;}
             if(!r.ok)throw new Error(r.message||'The action failed.');
             FC.steps++;fcLog('Done: '+(r.log_entry||r.message||''));
           });
       });
     });
     return chain.then(function(){
       if(FC.running){fcLog('Done: '+task.label);fcStop('done');say('Done, Mussawar: '+esc(task.label)+'.');}
     });
   }).catch(function(e){
     fcLog('Problem: '+(e&&e.message||e));fcStop('error');
     say('The control task could not be done: '+esc(e&&e.message||e));
   });
 },50);
 return '';
}
function laptopRoute(t,text){
 var fcAns=fcRoute(t,text);
 if(fcAns!==null)return fcAns;
 var ctl=parseControlTask(t,text);
 if(ctl){
   if(isAndroid)return laptopOnly();
   if(ctl.kind==='panel'){
     say(fcPanelHtml(ctl.task));
     setTimeout(function(){fcWire();fcStart(ctl.task);},50);
     return '';
   }
   if(ctl.kind==='file'){
     say('Working on it...');
     laptopPost('/api/laptop/action',{action:ctl.action,target:ctl.target,content:ctl.content})
       .then(function(d){say(esc(d.message||'Done.'));})
       .catch(function(){say('The file could not be created. Check whether AinV Solution is running on the laptop.');});
     return '';
   }
   return runControlSteps(ctl);
 }
 var m;
 if(/\\b(laptop|pc|computer|system)\\b/.test(t)&&/(slow|hang|check|diagnos|error|masla|theek|tez)/.test(t)&&!/install|uninstall|delete/.test(t)){
   if(isAndroid)return laptopOnly();
   say('Checking the laptop...');
   laptopPost('/api/laptop/diagnose').then(function(d){say(fmtDiagnose(d));})
    .catch(function(){say('Laptop diagnosis could not be done. Reopen AinV Solution and try again.');});
   return '';
 }
 if(/(network|internet|wifi|wi-fi).*(check|slow|nahi|masla)|check.*(network|internet|wifi)/.test(t)){
   if(isAndroid)return laptopOnly();
   say('Checking the network...');
   laptopPost('/api/laptop/network').then(function(d){
     say('<b>Network check</b><br>'+(d.ip?'Laptop IP: <b>'+esc(d.ip)+'</b><br>':'')+(d.gateway?'Gateway: <b>'+esc(d.gateway)+'</b>'+(d.gateway_ms>=0?' ('+esc(d.gateway_ms)+' ms)':' (no reply)')+'<br>':'')+(d.ssid?'Wi-Fi: <b>'+esc(d.ssid)+'</b>'+(d.signal?' signal '+esc(d.signal):'')+'<br>':'')+(d.interface?'Interface: '+esc(d.interface)+'<br>':'')+'Internet ping: <b>'+(d.internet_ms>=0?esc(d.internet_ms)+' ms':'no reply')+'</b><br>'+esc(d.message||''));
   }).catch(function(){say('Network check could not be done.');});
   return '';
 }
 m=t.match(/^(.+?)\\s+(?:app\\s+)?(?:open nahi ho raha|open nahi hota|nahi khul raha|error aa raha hai|error check karo|check karo)$/);
 if(m&&!/laptop|pc|computer|camera|nvr|site|vault/.test(m[1])){
   if(isAndroid)return laptopOnly();
   var appName=m[1].replace(/\\b(app|software|program)\\b/g,'').trim();
   say('Checking '+esc(appName)+'...');
   laptopPost('/api/laptop/app-check',{name:appName}).then(function(d){say(esc(d.message||'Check done.'));})
    .catch(function(){say('App check could not be done.');});
   return '';
 }
 var inst=parseInstallIntent(t);
 if(inst){
   if(isAndroid)return laptopOnly();
   if(!inst.name)return 'Which software, Mussawar? Tell me the clear name, for example: "install VLC". I will confirm first, then really install it - I will not just say it.';
   if(inst.known&&!inst.wantsInstall)
     return confirmAction('open_url',inst.known.url,'I will open the official <b>'+esc(inst.known.name)+'</b> download page in the browser:<br>'+esc(inst.known.url));
   if(inst.known)
     return confirmAction('install_app',inst.known.name,'I will install <b>'+esc(inst.known.name)+'</b> on the laptop. If auto install does not work, I will open its official download page in the browser instead. If Windows asks for admin permission, you will need to tap Yes.',{url:inst.known.url});
   return confirmAction('install',inst.name,'I will try to install <b>'+esc(inst.name)+'</b> on the laptop (via winget). If it does not install, I will tell you clearly - I will not just say it is done. If Windows asks for admin permission, you will need to tap Yes.');
 }
 m=t.match(/^(.+?)\\s+uninstall\\s+karo$/)||text.match(/uninstall\\s+(?:karo|kar do)\\s*:?\\s*(.+)$/i)||text.match(/^uninstall\\s+(.+)$/i);
 if(/uninstall/.test(t)&&m){
   if(isAndroid)return laptopOnly();
   var un=m[1].replace(/\\b(karo|kar do|please)\\b/gi,'').trim();
   if(un)return confirmAction('uninstall',un,'I will uninstall <b>'+esc(un)+'</b> from the laptop.');
 }
 m=text.match(/(https?:\\/\\/\\S+)/);
 if(m&&/download/.test(t)){
   if(isAndroid)return laptopOnly();
   return confirmAction('download',m[1],'I will download this file to the laptop Downloads folder:<br>'+esc(m[1]));
 }
 if(/download/.test(t)&&/(karo|kar do|download)/.test(t)&&!m){
   if(isAndroid)return laptopOnly();
   return 'Download karne ke liye software ka naam ya file ka link bhejo, Mussawar, jaise "install VLC". Naam mile to main confirm karke asal install/download karungi, sirf bolungi nahi.';
 }
 m=text.match(/delete\\s+(?:karo|kar do)?\\s*:?\\s*(.+)$/i)
   ||text.match(/^(.+?)\\s+(?:file\\s+)?(?:delete|hata)\\s*(?:karo|kar do|do)$/i)
   ||text.match(/(?:desktop|downloads|documents)\\s+(?:par\\s+|se\\s+)?(?:se\\s+)?([\\w .\\-]+\\.\\w+)\\s+(?:delete|hata)/i);
 if(/(delete|hata do|hatao)/.test(t)&&m){
   if(isAndroid)return laptopOnly();
   var del=m[1].trim().replace(/^(?:file|desktop se|downloads se)\\s+/i,'');
   return confirmAction('delete',del,'I will delete this and send it to the Recycle Bin:<br><b>'+esc(del)+'</b>');
 }
 m=t.match(/^(.+?)\\s+(?:band karo|kill karo|close karo)$/);
 if(m&&!/camera|nvr|vault|chat/.test(m[1])){
   if(isAndroid)return laptopOnly();
   return confirmAction('kill',m[1].trim(),'I will close the <b>'+esc(m[1].trim())+'</b> program. Any unsaved work in it may be lost.');
 }
 m=text.match(/^(?:open|kholo)\\s+(.+)$/i);
 if(m&&!/vault|scanner|saved|bandwidth|calculator|batch|reset|home|site/.test(t)){
   if(isAndroid)return laptopOnly();
   var op=m[1].trim();
   say('Opening '+esc(op)+'...');
   laptopPost('/api/laptop/action',{action:'open',target:op}).then(function(d){say(esc(d.message||'Done.'));})
    .catch(function(){say('Could not open it.');});
   return '';
 }
 return null;
}
/* Full Control mode (Phase 1, laptop/Windows): screen dekh kar ek action.
   Screenshot Gemini vision ko user ki apni key se jata hai; Site Vault
   password kabhi nahi bheje jate. Model sirf EK action JSON deta hai,
   backend whitelist se chalata hai. STOP hamesha samne, hassas kaam
   (delete/send/payment/install) par pehle user ki haan. */
var FC={running:false,task:'',steps:0,maxSteps:15,pending:null,seq:0};
function fcLog(msg){
 var el=$('fcLog');if(!el)return;
 var d=document.createElement('div');d.textContent=msg;el.appendChild(d);
 el.scrollTop=el.scrollHeight;
}
function fcPanelHtml(task){
 return '<b>Full Control Mode</b> (laptop)<br>'
 +'<span style="opacity:.85">I will look at the screen and control the mouse/keyboard. '
 +'If a password or anything private is on screen, close it first, because a screenshot will go to Gemini. '
 +'Before delete/send/payment/install I will stop and ask for your approval. If you move the mouse, control is yours and I will stop.</span><br>'
 +'<input id="fcTask" value="'+esc(task||'')+'" placeholder="Type the task, for example: open Notepad and type Salam" style="width:100%;box-sizing:border-box;margin:8px 0;padding:9px;border-radius:8px">'
 +'<button type="button" id="fcStart" style="background:#047857;color:#fff;border:0;border-radius:8px;padding:9px 16px;font-weight:700">Start</button> '
""";
    }
    private static String js3() {
        return """
 +'<button type="button" id="fcStop" style="background:#b91c1c;color:#fff;border:0;border-radius:8px;padding:9px 16px;font-weight:700">STOP</button> '
 +'<span id="fcState" style="opacity:.85"></span>'
 +'<div id="fcLog" style="margin-top:8px;max-height:180px;overflow:auto;font-size:.92em;line-height:1.5"></div>'
 +'<div id="fcConfirm"></div>';
}
function fcWire(){
 var s=$('fcStart'),st=$('fcStop');if(!s||!st)return;
 s.onclick=function(){fcStart(($('fcTask')||{}).value||'');};
 st.onclick=function(){fcStop('STOP button');};
}
function fcState(t){var el=$('fcState');if(el)el.textContent=t;}
function fcStop(why){
 FC.running=false;FC.pending=null;
 var c=$('fcConfirm');if(c)c.innerHTML='';
 fcState('Stopped.');
 fcLog('STOP: '+(why||'user'));
 if(!isAndroid)laptopPost('/api/laptop/fc/stop',{reason:why||'user'}).catch(function(){});
}
function fcParseAction(text){
 var m=String(text||'').match(/\\{[\\s\\S]*\\}/);
 if(!m)return null;
 try{return JSON.parse(m[0]);}catch(e){return null;}
}
function fcGeminiAction(shot){
 var prompt='Tum AinV Ai Full Control ho. User ka kaam: "'+FC.task+'". '+(LANG==='en'?'Write done/ask messages in English. ':'')
  +'Screenshot dekho aur sirf EK agla action JSON mein do, koi extra text nahi. '
  +'Coordinates x,y 0 se 1000 ke darmiyan (0,0 upar-left, 1000,1000 neeche-right). '
  +'Allowed action: click, double_click, right_click, type, key, scroll, open_app, wait, done, ask. '
  +'Format: {"action":"click","x":500,"y":500,"target":"button ka naam","reason":"kyun"} '
  +'type ke liye {"action":"type","text":"...","target":"kahan likhna hai"} '
  +'key ke liye {"action":"key","keys":"ctrl+s"} scroll {"action":"scroll","x":500,"y":500,"amount":-5} '
  +'open_app {"action":"open_app","app":"notepad"} kaam ho jaye to {"action":"done","message":"..."} '
  +'samajh na aye ya password/private screen ho to {"action":"ask","message":"..."} '
  +'Delete/send/payment/install wala step ho to target mein saaf likho, system pehle user se haan lega. '
  +'Password kabhi type mat karo, kabhi mango mat.';
 return fetch('https://generativelanguage.googleapis.com/v1beta/models/'+geminiModel()+':generateContent',{
  method:'POST',headers:{'Content-Type':'application/json','x-goog-api-key':geminiKey()},
  body:JSON.stringify({contents:[{role:'user',parts:[
   {inlineData:{mimeType:shot.mime||'image/png',data:shot.image}},
   {text:prompt}]}]})
 }).then(function(r){return r.json().then(function(j){return {status:r.status,json:j};});})
 .then(function(res){
  if(res.status!==200)throw new Error('Gemini error '+res.status+' (check key/quota/internet)');
  var c=res.json&&res.json.candidates&&res.json.candidates[0];
  var parts=c&&c.content&&c.content.parts||[];
  var out=parts.filter(function(x){return !x.thought;}).map(function(x){return x.text||'';}).join('');
  var a=fcParseAction(out);
  if(!a)throw new Error('The model action was not understood; stopping.');
  return a;
 });
}
function fcConfirm(action){
 return new Promise(function(resolve){
  var box=$('fcConfirm');if(!box){resolve(false);return;}
  box.innerHTML='<div style="margin-top:8px"><b>Shall I do it?</b> '+esc(action.target||action.reason||action.action)
   +'<br><button type="button" id="fcYes" style="background:#047857;color:#fff;border:0;border-radius:8px;padding:8px 14px;font-weight:700">Yes, do it</button> '
   +'<button type="button" id="fcNo" style="background:#374151;color:#fff;border:0;border-radius:8px;padding:8px 14px;font-weight:700">No, stop</button></div>';
  $('fcYes').onclick=function(){box.innerHTML='';resolve(true);};
  $('fcNo').onclick=function(){box.innerHTML='';resolve(false);};
 });
}
function fcStep(){
 if(!FC.running)return Promise.resolve();
 if(FC.steps>=FC.maxSteps){fcLog('Step limit reached; stopping.');fcStop('step limit');return Promise.resolve();}
 fcState('Looking at the screen... step '+(FC.steps+1)+'/'+FC.maxSteps);
 return laptopPost('/api/laptop/fc/screenshot').then(function(shot){
  if(!FC.running)return null;
  if(!shot.ok)throw new Error(shot.message||'Screenshot not received.');
  return fcGeminiAction(shot);
 }).then(function(action){
  if(!action||!FC.running)return null;
  fcLog('Thinking: '+(action.action||'')+' '+(action.target||action.app||action.message||''));
  if(action.action==='done'){fcLog('Done: '+(action.message||''));fcStop('done');return null;}
  if(action.action==='ask'){fcLog('Stopping to ask: '+(action.message||'not understood'));fcStop('ask');return null;}
  return laptopPost('/api/laptop/fc/action',{action:action,confirm:false}).then(function(r){
   if(r.need_confirm){
    return fcConfirm(r.action||action).then(function(yes){
     if(!yes||!FC.running){fcLog('You said no, so I did not do it.');fcStop('not confirmed');return null;}
     return laptopPost('/api/laptop/fc/action',{action:action,confirm:true});
    });
   }
   return r;
  });
 }).then(function(r){
  if(!r||!FC.running)return null;
  if(r.stopped){fcLog(r.message||'Stopped.');FC.running=false;fcState('Stopped.');return null;}
  if(!r.ok)throw new Error(r.message||'The action failed.');
  FC.steps++;
  fcLog('Done: '+(r.log_entry||r.message||''));
  return new Promise(function(res){setTimeout(res,700);}).then(fcStep);
 }).catch(function(e){
  fcLog('Problem: '+(e&&e.message||e));
  fcStop('error');
 });
}
function fcStart(task){
 task=String(task||'').trim();
 if(isAndroid){say(laptopOnly());return;}
 if(!task){fcLog('Type the task first, then tap Start.');return;}
 if(!geminiKey()){fcLog('For Full Control, add your free Gemini API key in Settings. Without a key I cannot understand the screen, and I will not run fake control.');return;}
 if(typeof navigator!=='undefined'&&navigator.onLine===false){fcLog('There is no internet; Full Control runs with online Gemini. Turn the internet on and try again.');return;}
 FC.task=task;FC.steps=0;FC.running=true;
 fcState('Running...');
 fcLog('Starting: '+task);
 laptopPost('/api/laptop/fc/start',{task:task}).then(function(){return fcStep();})
  .catch(function(){fcLog('Could not reach the laptop backend. Reopen AinV Solution and try again.');FC.running=false;});
}
function fcRoute(t,text){
 var m=text.match(/full\\s*control\\s*(?:mode)?\\s*:?\\s*(.*)$/i)
  ||text.match(/screen\\s+dekh\\s+kar\\s+(.+)$/i)
  ||text.match(/laptop\\s+control\\s+karo\\s*:?\\s*(.*)$/i);
 if(!m&&!/full control|jarvis/.test(t))return null;
 if(isAndroid)return 'In this phase Full Control is only on the laptop (Windows), Mussawar; I will not run fake control on the phone. Open AinV Solution on the laptop and tell AinV Ai: "full control: open Notepad and type Salam". Phone control will come in a later phase within Android limits.';
 var task=(m&&m[1]||'').trim();
 /* Deterministic kaam (Notepad/file) bina Gemini vision ke; baqi panel
    mein auto-start, user ko alag se Start nahi dabana padta. */
 var ctl=task?parseControlTask(norm(task),task):null;
 if(ctl&&ctl.kind==='steps')return runControlSteps(ctl);
 if(ctl&&ctl.kind==='file'){
   say('Working on it...');
   laptopPost('/api/laptop/action',{action:ctl.action,target:ctl.target,content:ctl.content})
     .then(function(d){say(esc(d.message||'Done.'));})
     .catch(function(){say('The file could not be created.');});
   return '';
 }
 say(fcPanelHtml(task));
 setTimeout(function(){fcWire();if(task)fcStart(task);},50);
 return '';
}
/* Password reset workflow: official manufacturer process only.
   AinV Solution request file tayyar karta hai, label photo attach hoti hai,
   email draft banta hai - send user apni email se khud karta hai.
   Asal SADP/EZTool challenge file device khud banata hai; AinV Solution
   usay fake nahi karta, file mein saaf likha hota hai. */
var RESET_SEQ=0;
function resetBrandOf(t){
 if(t.indexOf('hik')>=0||t.indexOf('ezviz')>=0)return 'Hikvision';
 if(t.indexOf('dahua')>=0||t.indexOf('imou')>=0)return 'Dahua';
 if(t.indexOf('unv')>=0||t.indexOf('uniview')>=0)return 'UNV';
 if(t.indexOf('wisenet')>=0||t.indexOf('hanwha')>=0||t.indexOf('samsung')>=0)return 'Wisenet / Hanwha';
 if(t.indexOf('cp plus')>=0||t.indexOf('cpplus')>=0)return 'CP Plus';
 return '';
}
function resetNote(brand,type){
 if(brand==='Hikvision')return 'Note: This is the AinV Solution reset request summary, NOT the SADP/HiTools challenge XML. The real challenge XML/QR is exported from the device in SADP/HiTools (Forgot Password > Export). Attach that exported file or QR screenshot with this request if you have it. Do not reboot the device or re-export after exporting; the reply key is commonly valid about 48 hours.';
 if(brand==='Dahua')return type==='NVR'||type==='DVR'?'Note: Dahua NVR/DVR reset is mainly the local GUI Forgot Password flow (security questions, QR scan with DMSS, reserved email). ConfigTool XML export is documented for IPC and is model/firmware dependent for NVR. This file is the AinV Solution request summary for Dahua support/distributor, not a ConfigTool challenge file.':'Note: For Dahua IPC, ConfigTool Password Reset can export the real XML challenge file; attach that exported XML with this request if you have it. This file is the AinV Solution request summary, not a ConfigTool challenge file. Do not close ConfigTool or reboot the camera after exporting until the result file is imported.';
 if(brand==='UNV')return 'Note: UNV reset is via device Forgot Password QR (EZView/UNV Link, code to linked email) or the official Uniview Product Password Reset form. This file has the form fields ready: serial, model, system date. Attach the QR screenshot from the Forgot Password page if you have it.';
 if(brand==='Wisenet / Hanwha')return 'Note: Wisenet/Hanwha lost-password recovery is usually the physical reset button per model manual, or Hanwha Vision support/supplier with proof of ownership. This file is the AinV Solution request summary for support.';
 if(brand==='CP Plus')return 'Note: CP Plus recovery is the on-screen Forgot Password flow (QR/security question/email) or physical reset button per model manual, otherwise CP Plus support/supplier with proof of purchase. This file is the AinV Solution request summary for support.';
 return 'Note: Official manufacturer/supplier reset process only. This file is the AinV Solution request summary.';
}
function resetFile(d){
 var nl=String.fromCharCode(10),date=d.date||new Date().toISOString();
 var xml='<?xml version="1.0" encoding="UTF-8"?>'+nl
  +'<AinVSolutionPasswordResetRequest>'+nl
  +'  <Brand>'+esc(d.brand)+'</Brand>'+nl
  +'  <DeviceType>'+esc(d.type)+'</DeviceType>'+nl
  +'  <Model>'+esc(d.model)+'</Model>'+nl
  +'  <SerialNumber>'+esc(d.serial)+'</SerialNumber>'+nl
  +'  <DeviceIP>'+esc(d.ip)+'</DeviceIP>'+nl
  +'  <MAC>'+esc(d.mac||'')+'</MAC>'+nl
  +'  <SiteCustomer>'+esc(d.site||'')+'</SiteCustomer>'+nl
  +'  <DeviceSystemDateTime>'+esc(d.deviceDate||'')+'</DeviceSystemDateTime>'+nl
  +'  <RequestDate>'+esc(date)+'</RequestDate>'+nl
  +'  <AuthorizedSite>yes - device owner/client authorized</AuthorizedSite>'+nl
  +'  <LabelPhotoAttached>'+(d.label?'yes':'no')+'</LabelPhotoAttached>'+nl
  +'  <Request>Please provide the official manufacturer reset key/code or official reset instructions for this device.</Request>'+nl
  +'  <Important>'+esc(resetNote(d.brand,d.type))+'</Important>'+nl
  +'</AinVSolutionPasswordResetRequest>'+nl;
 var name=(d.brand||'device').toLowerCase().replace(/[^a-z0-9]+/g,'-')+'-reset-request-'+(d.serial||'device').replace(/[^A-Za-z0-9-]+/g,'')+'.xml';
 return {name:name,content:xml};
}
function resetEmailDraft(d){
 var nl=String.fromCharCode(10);
 var subject='Password Reset Request - '+d.brand+' '+d.type+' '+d.model+' (S/N '+d.serial+')';
 var body='Dear '+d.brand+' Support Team,'+nl+nl
  +'I am the authorized technician for this site and request the official password reset key/code or reset instructions for the device below.'+nl+nl
  +'Brand: '+d.brand+nl+'Device type: '+d.type+nl+'Model: '+d.model+nl
  +'Serial number: '+d.serial+nl+'Device IP: '+d.ip+nl
  +(d.mac?'MAC: '+d.mac+nl:'')+(d.site?'Site/customer: '+d.site+nl:'')
  +(d.deviceDate?'Device system date/time: '+d.deviceDate+nl:'')
  +nl+'Attached: (1) reset request file from AinV Solution'+(d.label?', (2) photo of the device label':'')+'.'+nl
  +resetNote(d.brand,d.type)+nl+nl
  +'Please advise the official reset process. Thank you.'+nl;
 return {to:d.supportEmail||'',subject:subject,body:body};
}
function resetApplyGuide(brand,type){
 if(brand==='Hikvision')return 'Once you have the key, select the same device in SADP/HiTools, go to Forgot Password > Input Key (or Import encrypted XML), paste the key, set a new strong password and Confirm. The device must not have been rebooted after exporting. After the reset, export the GUID and set the reserved email and security questions.';
 if(brand==='Dahua')return (type==='NVR'||type==='DVR')?'Enter the code in the NVR local GUI Forgot Password, set a new strong password, and set the reserved email and security questions. Then check every channel: cameras with a different password may go offline; update their password in the NVR channel settings.':'Import result.xml in ConfigTool (or enter the web/DMSS code), set a new strong password and Finish. Set the reserved email so next time it can be done by QR.';
 if(brand==='UNV')return 'Enter the security code / temporary password on the device Forgot Password page, log in, set a new strong password, and bind the linked email.';
 if(brand==='Wisenet / Hanwha')return 'Follow the support instructions, or reset with the physical reset button as per the model manual, activate again and set a new admin password.';
 if(brand==='CP Plus')return 'Enter the support code in the on-screen Forgot Password, or use the reset button as per the manual, then activate, set a new strong password and add it to the recorder again.';
 return 'Apply the key/code following the manufacturer support official instructions and set a new strong password.';
}
function resetAttr(s){return esc(s).split('"').join('&quot;');}
function resetCardHtml(prefill){
 var id='rst'+(++RESET_SEQ);
 var brands=['Hikvision','Dahua','UNV','Wisenet / Hanwha','CP Plus','Other'];
 var types=['Camera (IPC)','NVR','DVR'];
 var inp='style="width:100%;box-sizing:border-box;margin:3px 0 8px;padding:9px;border-radius:8px"';
 var h='<div style="max-height:62vh;overflow-y:auto;padding-right:4px"><b>Password Reset — official process</b><br>'
  +'Confirm the details and I will prepare the request file and email draft. You will send it yourself from your own email.<br>'
  +'<label>Brand<select id="'+id+'Brand" '+inp+'>'+brands.map(function(b){return '<option'+(b===prefill.brand?' selected':'')+'>'+b+'</option>';}).join('')+'</select></label>'
  +'<label>Device type<select id="'+id+'Type" '+inp+'>'+types.map(function(b){return '<option'+(b===prefill.type?' selected':'')+'>'+b+'</option>';}).join('')+'</select></label>'
  +'<label>Model<input id="'+id+'Model" value="'+resetAttr(prefill.model||'')+'" placeholder="DS-2CD2143G2-I" '+inp+'></label>'
  +'<label>Serial number<input id="'+id+'Serial" value="'+resetAttr(prefill.serial||'')+'" placeholder="Serial written on the label" '+inp+'></label>'
  +'<label>Device IP<input id="'+id+'Ip" value="'+resetAttr(prefill.ip||'')+'" placeholder="192.168.1.64" '+inp+'></label>'
  +'<label>Site / customer<input id="'+id+'Site" value="'+resetAttr(prefill.site||'')+'" '+inp+'></label>'
  +'<label>Support / distributor email<input id="'+id+'Email" placeholder="Supplier or brand support email" '+inp+'></label>'
  +'<label>Camera/NVR label photo<input id="'+id+'Label" type="file" accept="image/*" capture="environment" '+inp+'></label>'
  +'<div id="'+id+'LabelPrev"></div>'
  +'<label style="display:block;margin:6px 0"><input id="'+id+'Auth" type="checkbox"> This device belongs to an authorized site (mine or my client).</label>'
  +'<button type="button" id="'+id+'File" class="ainvChip" style="color:#5eead4;background:rgba(14,116,144,.35)">1. Create request file</button> '
  +'<button type="button" id="'+id+'Draft" class="ainvChip" style="color:#5eead4;background:rgba(14,116,144,.35)">2. View email draft</button> '
  +'<button type="button" id="'+id+'Mail" class="ainvChip" style="color:#5eead4;background:rgba(14,116,144,.35)">3. Open email app</button>'
  +'<div id="'+id+'Out" style="margin-top:8px"></div>'
  +'<hr><b>When you get the key/code</b><br><label>Reset key/code (will not be saved)<input id="'+id+'Key" '+inp+'></label>'
  +'<button type="button" id="'+id+'Apply" class="ainvChip" style="color:#5eead4;background:rgba(14,116,144,.35)">How to apply the key</button>'
  +'<div id="'+id+'ApplyOut" style="margin-top:8px"></div>';
 setTimeout(function(){wireResetCard(id);},60);
 return h+'</div>';
}
function wireResetCard(id){
 function v(s){var e=$(id+s);return e?String(e.value||'').trim():'';}
 function data(){
  var lab=$(id+'Label');
  return {brand:v('Brand'),type:v('Type').indexOf('NVR')===0?'NVR':(v('Type').indexOf('DVR')===0?'DVR':'Camera (IPC)'),
   model:v('Model'),serial:v('Serial'),ip:v('Ip'),site:v('Site'),supportEmail:v('Email'),
   label:!!(lab&&lab.files&&lab.files[0])};
 }
 function check(){
  var d=data(),miss=[];
  if(!d.model)miss.push('Model');if(!d.serial)miss.push('Serial number');if(!d.ip)miss.push('Device IP');
  var auth=$(id+'Auth');
  if(!auth||!auth.checked)miss.push('Authorized site confirmation');
  if(miss.length){$(id+'Out').innerHTML='Please fill these first: <b>'+esc(miss.join(', '))+'</b>';return null;}
  return d;
 }
 var lab=$(id+'Label');
 if(lab)lab.onchange=function(){
  var f=lab.files&&lab.files[0],p=$(id+'LabelPrev');
  if(f&&p)p.innerHTML='<img alt="Label photo" style="max-width:100%;border-radius:10px" src="'+URL.createObjectURL(f)+'"><br>Label photo attached: '+esc(f.name);
 };
 var bf=$(id+'File');
 if(bf)bf.onclick=function(){
  var d=check();if(!d)return;
  var f=resetFile(d);
  var a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([f.content],{type:'application/xml'}));
  a.download=f.name;document.body.appendChild(a);a.click();a.remove();
  $(id+'Out').innerHTML='Request file created: <b>'+esc(f.name)+'</b> (downloaded).<br>'+esc(resetNote(d.brand,d.type));
 };
 var bd=$(id+'Draft');
 if(bd)bd.onclick=function(){
  var d=check();if(!d)return;
  var e=resetEmailDraft(d),f=resetFile(d);
  $(id+'Out').innerHTML='<b>Email draft</b><br>To: '+esc(e.to||'(enter the support/distributor email above)')
   +'<br>Subject: '+esc(e.subject)+'<br>Attach: '+esc(f.name)+(d.label?' + label photo':' (label photo not attached yet)')
   +'<pre style="white-space:pre-wrap;background:rgba(0,0,0,.25);padding:9px;border-radius:8px">'+esc(e.body)+'</pre>';
 };
 var bm=$(id+'Mail');
 if(bm)bm.onclick=function(){
  var d=check();if(!d)return;
  if(!d.supportEmail){$(id+'Out').innerHTML='Enter the support/distributor email above, then the email app will open.';return;}
  var e=resetEmailDraft(d);
  window.location.href='mailto:'+encodeURIComponent(e.to)+'?subject='+encodeURIComponent(e.subject)+'&body='+encodeURIComponent(e.body);
  $(id+'Out').innerHTML='The email app is opening. There, <b>attach the request file and label photo</b> and tap Send — the email app does not attach them itself.';
 };
 var ba=$(id+'Apply');
 if(ba)ba.onclick=function(){
  var d=data(),k=v('Key');
  if(!k){$(id+'ApplyOut').innerHTML='First paste the key/code from support here.';return;}
  $(id+'ApplyOut').innerHTML=esc(resetApplyGuide(d.brand,d.type))+'<br>The key was not saved here.';
  var ke=$(id+'Key');if(ke)ke.value='';
 };
}
function resetPrefill(t,ip){
 var p={brand:resetBrandOf(t),type:/nvr/.test(t)?'NVR':(/dvr/.test(t)?'DVR':'Camera (IPC)'),ip:ip||'',model:'',serial:'',site:''};
 var rb=$('resetBrand'),ri=$('resetIp'),rm=$('resetModel'),rs=$('resetSerial'),rt=$('resetSite');
 if(rb&&rb.value&&!p.brand)p.brand=rb.value;
 if(ri&&ri.value&&!p.ip)p.ip=ri.value;
 if(rm&&rm.value)p.model=rm.value;
 if(rs&&rs.value)p.serial=rs.value;
 if(rt&&rt.value)p.site=rt.value;
 return p;
}
/* Answer pipeline: 1 intent samjho 2 query saaf karo 3 offline data search+ranking+exact verify
   4 data mein jawab hai to wahi do (Gemini ko mat bhejo, password kabhi nahi)
   5 nahi mila to saaf bolo + qareebi naam 6 general sawal Gemini, seedha jawab pehle,
   feminine grammar, salam sirf jab user ne salam kiya ho. */
function classifyIntent(t){
 t=String(t||'').toLowerCase();
 if(/^(assalam|salam|asalam)/.test(t))return 'greeting-salam';
 if(/^(kia hal|kya hal|kaise ho|kaisi ho|how are you)/.test(t))return 'greeting';
 if(parseControlTask(t,t))return 'laptop-control';
 if(/full control|jarvis|laptop control/.test(t))return 'laptop-control';
 if(isVaultPortalCommand(t))return 'vault-to-portal';
 if(/password|username|vault/.test(t)&&extractVaultQuery(t))return 'site-password';
 if(/(total|kitne|kitni|count)/.test(t)&&/(saved|device|camera|nvr|dvr)/.test(t))return 'device-count';
 if(/camera kitne|kitne camera/.test(t))return 'device-count';
 if(/scan|saved|dhundo|search/.test(t))return 'device-search';
 return 'general';
}
function handle(raw,opts){CTX.lastUserText=String(raw||'');
 var text=String(raw||'').trim();if(!text)return;
 if(!(opts&&opts.voice))userSay(text);
 VOICE_REPLY=!!(opts&&opts.voice);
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
     say('Working on it, please wait...');
     if(pa.action==='install_app'){
       /* Asal action: pehle winget install; na ho to official download
          page browser mein kholo aur saaf batao ke auto install nahi hua. */
       laptopPost('/api/laptop/action',{action:'install',target:pa.target,confirm:true})
        .then(function(d){
          if(d&&d.ok){done(esc(d.message||'Installed.'));return null;}
          var why=(d&&d.message)||'Auto install did not work.';
          return laptopPost('/api/laptop/action',{action:'open_url',target:(pa.extra&&pa.extra.url)||'',confirm:true})
           .then(function(o){
             done('Auto install nahi hua, Mussawar: '+esc(why)+'<br>'+(o&&o.ok?esc(o.message):'Official page bhi nahi khula: '+esc((o&&o.message)||'unknown error')));
           });
        })
        .catch(function(){done('The install could not be done. Check whether AinV Solution is running on the laptop.');});
       return;
     }
     laptopPost('/api/laptop/action',{action:pa.action,target:pa.target,confirm:true})
       .then(function(d){done(esc(d.message||'Done.'));})
       .catch(function(){done('The task could not be done. Check whether AinV Solution is running on the laptop.');});
     return;
   }
   if(/^(nahi|na|no|ruk|mat karo|cancel)\\b/.test(t)){CTX.pendingAction=null;done('Okay, not done.');return;}
 }
 var laptopAns=laptopRoute(t,text);
 if(laptopAns!==null){if(laptopAns)done(laptopAns);return;}
 if(/^(help|madad|kya kar sakti|commands?)\\b/.test(t)||t==='?'){done(helpText());return;}
 if(/^(assalam|salam|asalam)/.test(t)&&t.length<40){done('Walaikum Assalam, Mussawar! I am fine. Tell me, what do you need?');return;}
 if(/^(kia hal|kya hal|kaise ho|kaisi ho|how are you|hal batao)/.test(t)){done('I am fine, Mussawar. Tell me, what is the work on site?');return;}
 if(/^(hi|hello|hey)\\b/.test(t)&&t.length<20){done('Hi Mussawar! Tell me, what do you need?');return;}
 var teach=text.match(/^(?:seekho|sikho|yaad rakho|yad rakho)\\s*:?\\s*(.+?)\\s*=\\s*(.+)$/i);
 if(teach){
   var list=learnedList();
   var qk=norm(teach[1]);
   list=list.filter(function(it){return norm(it.q)!==qk;});
   list.push({q:teach[1].trim(),a:teach[2].trim()});
   learnedSave(list);renderLearned();
   done('Learned: <b>'+esc(teach[1].trim())+'</b> = '+esc(teach[2].trim())+'<br>When you ask this, I will give this answer. It is saved only on this device.');
   return;
 }
 if(/sikhaya|sikhaye|learned|yaad kya/.test(t)){
   var ll=learnedList();
   done(ll.length?('Learned answers:<br>'+ll.map(function(it){return '&bull; <b>'+esc(it.q)+'</b> = '+esc(it.a);}).join('<br>')):'Nothing taught yet. For example: seekho: gate camera ka IP = 192.168.1.64');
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
   if(/username|user/.test(t)&&le.username){done('<b>'+esc(le.site)+'</b> username: <b>'+esc(le.username)+'</b>');return;}
   if(/\\bip\\b/.test(t)&&le.ip){done('<b>'+esc(le.site)+'</b> IP: <b>'+esc(le.ip)+'</b>');return;}
   if(/password/.test(t)){done(entryAnswer(le));return;}
 }
 if(/dusra password|doosra password|aur password|baqi entries/.test(t)&&CTX.lastMatches.length>1){
   var others=CTX.lastMatches.filter(function(e){return e!==CTX.lastEntry;});
   if(others.length===1){done(entryAnswer(others[0]));return;}
   if(others.length>1){CTX.lastMatches=others;done('Remaining entries:<br>'+others.map(function(e,i){return (i+1)+') <b>'+esc(e.site)+'</b>'+(e.username?' — '+esc(e.username):'');}).join('<br>')+'<br>Say the number.');return;}
 }
 var isReset=/reset|bhool gaya|bhool gaye|forgot|lost|yaad nahi/.test(t);
 if(isReset&&/password|camera|nvr|dvr|device/.test(t)&&!/page|kholo|open/.test(t)){
   VOICE_REPLY=false;
   done(resetCardHtml(resetPrefill(t,ip)));
   return;
 }
 if(isVaultPortalCommand(t)){done(vaultToPortal());return;}
 if(isSiteDataAdd(text,t)){
   var addAns=addSiteDataFromChat(text);
   if(addAns&&typeof addAns.then==='function')addAns.then(done);else done(addAns);
   return;
 }
 var vaultIntent=!isReset&&(/vault/.test(t)||((/password|username/.test(t))&&(extractVaultQuery(t).length>1||/batao|kya hai|check/.test(t)))||(/site/.test(t)&&/password|username|ip/.test(t)));
 if(vaultIntent){done(vaultLookup(t));return;}
 if(/password/.test(t)&&!isReset&&/kya hai|batao/.test(t)&&!extractVaultQuery(t)){
   done(CTX.lastEntry?entryAnswer(CTX.lastEntry):'Password for which site? Tell me the site name, for example: "show the al ghurair password". I will search the vault and answer in chat.');
   return;
 }
 if(/nvr\\s*collect|collect\\s*data|ppm\\s*report|crm\\s*report/.test(t)){
   openPage('nvrcompare');
   var nvcRep=(window.AinViewNvrCompare&&AinViewNvrCompare.reportSummary)?AinViewNvrCompare.reportSummary():'';
   done(nvcRep?esc(nvcRep):'Opened NVR Compare. Enter the NVR IP, username and password in the Collect Data from NVR form — do not write the password in chat, only in the form. After collecting, the PPM/CRM report can be exported from there.');
   return;
 }
 if(/nvr\\s*compare|compare\\s*karo|compare\\s*kar|nvr.*compare|compare.*nvr/.test(t)){
   var nvcSummary='';
   if(window.AinViewNvrCompare&&AinViewNvrCompare.open){nvcSummary=AinViewNvrCompare.open();}
   else openPage('nvrcompare');
   done(nvcSummary?esc(nvcSummary):'Opened NVR Compare. Import the NVR list and compare it with the latest scan.');
   return;
 }
 if(/scan/.test(t)&&!/saved|vault/.test(t)){
   openPage('scanner');
   setTimeout(function(){
     var btn=$('nvScanBtn');
     if(btn){btn.click();say('Opened the scanner and started the scan. Results will appear on this page.');}
     else say('Opened the scanner. Check the range and tap Scan.');
   },450);
   return;
 }
 if(ip&&/(search|dhundo|find|saved|dikhao)/.test(t)){searchSaved(ip).then(done);return;}
 if(/whatsapp/.test(t)&&/(type|bhejo|send|likho|msg|message)/.test(t)){
   done('I cannot type/send a WhatsApp message myself, Mussawar; Android does not allow it. Tell me what you want to say and I will write a ready message for you to copy and send.');
   return;
 }
 if(/filter/.test(t)&&/(saved|device|search|app)/.test(t)){
   openPage('saved');
   savedAnswer(t).then(function(r){done('Filters are set, Mussawar, and Saved Devices is open.<br>'+r);});
   return;
 }
 var savedCountIntent=(/(saved|device)/.test(t)&&/(total|kitne|kitni|count|breakdown|camera|nvr|dvr|brand|online|offline)/.test(t))||(/^(un men se|unme se|in men se|inme se)/.test(t)&&/(camera|nvr|dvr|kitne|kitni)/.test(t))||(/camera kitne|kitne camera|nvr kitne|kitne nvr/.test(t));
 if(savedCountIntent){savedAnswer(t).then(done);return;}
 if(/saved/.test(t)){
   var q2=t.replace(/.*saved(?:\\s+devices?)?\\s*/,'').replace(/\\b(dikhao|search karo|search|dhundo|kholo|open|btao|batao|bata|total|kitne|kitni|hen|hain|hai|device|devices)\\b/g,'').trim();
   if(q2&&q2.length>1){searchSaved(q2).then(done);}
   else{openPage('saved');savedAnswer(t).then(done);}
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
 var pageMap=[[/nvr compare|compare/,'nvrcompare'],[/bandwidth|load/,'bandwidth'],[/calculator|calc/,'calculator'],[/batch|ip plan/,'batch'],[/reset/,'reset'],[/nvr.*password|camera password/,'nvrpass'],[/site portal|site memory|memory/,'memory'],[/update/,'update'],[/vault/,'vault'],[/scanner|scan page/,'scanner'],[/home/,'home']];
 for(var i=0;i<pageMap.length;i++){
   if(pageMap[i][0].test(t)&&/(kholo|open|dikhao|jao|page|check)/.test(t)){
     var key=pageMap[i][1];
     if(openPage(key)){done(PAGES[key].label+' opened.');return;}
   }
 }
 var learned=learnedAnswer(t);
 if(learned){done(esc(learned).replace(/\\n/g,'<br>'));return;}
 for(var j=0;j<KB.length;j++){if(KB[j][0].test(t)){done(KB[j][1]);return;}}
 say('Thinking online...');
 askGemini(text).then(done);
}

/* i18n: poora system English default. Language setting se Roman Urdu ya
   Urdu (script, RTL) chuna ja sakta hai; choice device par save hoti hai.
   Device/site data kabhi translate nahi hota - sirf UI labels/phrases. */
/* App words are always English (Mussawar's rule). Old saved Roman Urdu /
   Urdu choices and synced prefs must never bring Urdu UI text back. */
var LANG='en';
try{localStorage.setItem('ainv_lang','en');}catch(e){}
var I18N=[
 ['Home','Home','ہوم'],['IP Scanner','IP Scanner','آئی پی اسکینر'],['Saved Devices','Saved Devices','محفوظ ڈیوائسز'],
 ['Site Vault','Site Vault','سائٹ والٹ'],['Bandwidth / Load','Bandwidth / Load','بینڈوڈتھ / لوڈ'],['NVR Compare','NVR Compare','این وی آر موازنہ'],
 ['Calculator','Calculator','کیلکولیٹر'],['Batch IP Plan','Batch IP Plan','بیچ آئی پی پلان'],
 ['Device Reset','Device Reset','ڈیوائس ری سیٹ'],['NVR Camera Passwords','NVR Camera Passwords','این وی آر کیمرہ پاس ورڈ'],
 ['Site Portal','Site Portal','سائٹ پورٹل'],['Check Update','Check Update','اپڈیٹ چیک کریں'],
 ['Language','Language','زبان'],['Settings','Settings','سیٹنگز'],['Color / Theme','Color / Theme','رنگ / تھیم'],
 ['Display','Display','ڈسپلے'],['Font size','Font size','فونٹ سائز'],['Small','Small','چھوٹا'],['Normal','Normal','عام'],['Large','Large','بڑا'],
 ['Dark','Dark','ڈارک'],['Light','Light','لائٹ'],['Emerald','Emerald','زمرد'],['Navy','Navy','نیوی'],['Teal','Teal','ٹیل'],['Purple','Purple','جامنی'],
 ['Voice replies','Voice replies','وائس جواب'],['Appearance','Appearance','ظاہری شکل'],['Font color','Font color','فونٹ رنگ'],['Accent color','Accent color','نمایاں رنگ'],['Background','Background','پس منظر'],['Background pattern','Background pattern','پس منظر پیٹرن'],['Auto','Auto','خودکار'],['White','White','سفید'],['Black','Black','کالا'],['Gold','Gold','سنہری'],['Green','Green','سبز'],['Blue','Blue','نیلا'],['Custom','Custom','اپنی پسند'],['Dark Black','Dark Black','گہرا کالا'],['Preview','Preview','جھلک'],['Reset appearance','Reset appearance','ظاہری شکل اصل پر'],['AinV Ai','AinV Ai','AinV Ai'],['Update','Update','اپڈیٹ'],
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
 ['Settings page par apni free Gemini API key dalen.','Add your free Gemini API key on the Settings page.','سیٹنگز صفحے پر اپنی مفت Gemini API key ڈالیں۔'],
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
 LANG='en';try{localStorage.setItem('ainv_lang','en');}catch(e){}
 applyLang(document.body);keyStatus();
}
/* App Settings: language, color/theme, display, voice, AinV Ai, update.
   Sab choices device par save, live apply. */
var THEMES={emerald:{accent:'#0e7a55',dark:'#0e3b2e',soft:'#e7f0ea'},navy:{accent:'#1677ff',dark:'#123c69',soft:'#e8eef7'},teal:{accent:'#0e7490',dark:'#083344',soft:'#e6f4f7'},purple:{accent:'#7c3aed',dark:'#3b1470',soft:'#f1eafd'},black:{accent:'#d4a017',dark:'#000000',soft:'#101010'},light:{accent:'#0e7a55',dark:'#5b7a6e',soft:'#ffffff'}};
function getSetting(k,d){try{return localStorage.getItem(k)||d;}catch(e){return d;}}
function hexRgb(h){h=String(h||'').replace('#','');if(h.length===3)h=h[0]+h[0]+h[1]+h[1]+h[2]+h[2];if(!/^[0-9a-fA-F]{6}$/.test(h))return null;return[parseInt(h.slice(0,2),16),parseInt(h.slice(2,4),16),parseInt(h.slice(4,6),16)];}
function lum(h){var c=hexRgb(h);if(!c)return 0;function f(v){v=v/255;return v<=0.03928?v/12.92:Math.pow((v+0.055)/1.055,2.4);}return 0.2126*f(c[0])+0.7152*f(c[1])+0.0722*f(c[2]);}
function contrastRatio(a,b){var x=lum(a),y=lum(b);if(x<y){var t=x;x=y;y=t;}return (x+0.05)/(y+0.05);}
function appearance(){
 var theme=getSetting('ainv_theme','emerald');if(!THEMES[theme])theme='emerald';
 var mode=getSetting('ainv_mode',theme==='black'?'dark':'light');if(mode!=='dark')mode='light';
 var font=getSetting('ainv_font','normal');if(['small','normal','large'].indexOf(font)<0)font='normal';
 var accent=getSetting('ainv_accent','auto');if(accent!=='auto'&&!hexRgb(accent))accent='auto';
 var fontColor=getSetting('ainv_fontcolor','auto');if(fontColor!=='auto'&&!hexRgb(fontColor))fontColor='auto';
 var bg=getSetting('ainv_bgcolor','auto');if(bg!=='auto'&&!hexRgb(bg))bg='auto';
 var pattern=getSetting('ainv_pattern','on')!=='off';
 var t=THEMES[theme];
 return{theme:theme,mode:mode,font:font,accent:accent==='auto'?t.accent:accent,accentSel:accent,
  fontColor:fontColor,bg:bg,pattern:pattern,dark:t.dark,soft:t.soft,
  effBg:bg!=='auto'?bg:(mode==='dark'?'#12242f':t.soft),
  effFont:fontColor!=='auto'?fontColor:(mode==='dark'?'#e6f4f1':'#10231c')};
}
function applyDisplay(){
 var a=appearance(),theme=a.theme,mode=a.mode,font=a.font;
 document.documentElement.setAttribute('data-ainv-theme',theme);
 document.documentElement.setAttribute('data-ainv-mode',mode);
 document.documentElement.setAttribute('data-ainv-font',font);
 document.documentElement.setAttribute('data-ainv-fontcolor',a.fontColor);
 document.documentElement.setAttribute('data-ainv-accent',a.accentSel);
 document.documentElement.setAttribute('data-ainv-pattern',a.pattern?'on':'off');
 var st=document.getElementById('ainvThemeStyle');
 if(!st){st=document.createElement('style');st.id='ainvThemeStyle';document.head.appendChild(st);}
 var zoom=font==='small'?0.92:font==='large'?1.12:1;
 var fc=a.fontColor!=='auto'?'body,.card,section.tab,section.page,.ainvChip,h1,h2,h3,h4,p,label,li,td,th{color:'+a.fontColor+'!important}input,select,textarea{color:'+a.fontColor+'!important}':'';
 st.textContent='body{zoom:'+zoom+'}'
  +'header{background:linear-gradient(90deg,'+a.dark+','+a.accent+')!important}'
  +'.btn,button.btn{background:'+a.accent+'!important;color:#fff!important}'
  +'nav button.on,.nav.on,#sidebar .nav.on{background:'+a.accent+'!important;color:#fff!important}'
  +'a{color:'+a.accent+'}'
  +(mode==='dark'?'body{background-color:#0b1620!important;color:#e6f4f1!important}.card,section.tab,section.page{background:#12242f!important;color:#e6f4f1!important}input,select,textarea{background:#0b1f2a!important;color:#e6f4f1!important;border-color:rgba(255,255,255,.25)!important}.muted{color:#b7c9c4!important}h1,h2,h3,h4{color:#e6f4f1!important}':'body{background-color:'+a.soft+'}')
""";
    }
    private static String js4() {
        return """
  +(a.bg!=='auto'?'body{background-color:'+a.bg+'!important}':'')
  +(a.pattern?'':'body{background-image:none!important}')
  +fc;
 function mark(attr,val){Array.prototype.forEach.call(document.querySelectorAll('['+attr+']'),function(b){
   var on=b.getAttribute(attr)===val;
   b.style.outline=on?'3px solid '+a.accent:'1px solid rgba(128,128,128,.4)';b.style.fontWeight=on?'800':'400';});}
 mark('data-ainv-theme',theme);mark('data-ainv-mode',mode);mark('data-ainv-font',font);
 mark('data-ainv-fontcolor',a.fontColor);mark('data-ainv-accent',a.accentSel);mark('data-ainv-bgcolor',a.bg);
 var pat=document.getElementById('ainvPattern');if(pat)pat.checked=a.pattern;
 var pv=document.getElementById('ainvPreview');
 if(pv){pv.style.background=a.effBg;pv.style.color=a.effFont;pv.style.border='2px solid '+a.accent;
  var pb=document.getElementById('ainvPreviewBtn');if(pb){pb.style.background=a.accent;pb.style.color='#fff';}}
 var warn=document.getElementById('ainvContrastWarn');
 if(warn){var r=contrastRatio(a.effFont,a.effBg);
  warn.textContent=r<3?'Warning: this font/background color will be hard to read (contrast '+r.toFixed(1)+'). Change the font color or background.':'';
  warn.style.display=r<3?'block':'none';}
}
function setDisplay(key,val){try{localStorage.setItem(key,val);}catch(e){}applyDisplay();}
function buildUI(){
 if($('ainvAssistant'))return;
 var style=document.createElement('style');
 style.textContent='@keyframes ainvLiveBlink{0%,100%{box-shadow:-7px 0 16px rgba(66,133,244,.65),7px 0 16px rgba(234,67,53,.55),0 7px 16px rgba(52,168,83,.55),0 -7px 16px rgba(251,188,5,.55)}50%{box-shadow:-4px 0 8px rgba(66,133,244,.25),4px 0 8px rgba(234,67,53,.20),0 4px 8px rgba(52,168,83,.20),0 -4px 8px rgba(251,188,5,.20)}}@keyframes ainvLiveActivePulse{0%,100%{box-shadow:-9px 0 22px rgba(66,133,244,.90),9px 0 22px rgba(234,67,53,.80),0 9px 22px rgba(52,168,83,.80),0 -9px 22px rgba(251,188,5,.80)}50%{box-shadow:-5px 0 12px rgba(66,133,244,.45),5px 0 12px rgba(234,67,53,.40),0 5px 12px rgba(52,168,83,.40),0 -5px 12px rgba(251,188,5,.40)}}#ainvLiveBtn.ainvLiveOnline{animation:ainvLiveBlink 1.8s ease-in-out infinite}#ainvLiveBtn.ainvLiveActive{animation:ainvLiveActivePulse 1.1s ease-in-out infinite;background:#ffffff!important}#ainvLiveBtn.ainvLiveOffline{opacity:.45;filter:grayscale(.9);box-shadow:none!important}@keyframes ainvPulse{0%{box-shadow:0 0 0 0 rgba(248,113,113,.7)}70%{box-shadow:0 0 0 14px rgba(248,113,113,0)}100%{box-shadow:0 0 0 0 rgba(248,113,113,0)}}#ainvMic.listening{background:rgba(185,28,28,.85)!important;color:#fff!important;animation:ainvPulse 1.2s infinite}.ainvChip{border:1px solid rgba(14,116,144,.55);background:rgba(14,116,144,.14);color:#0b3b2e;font-weight:600;border-radius:999px;padding:8px 13px;margin:4px;cursor:pointer;font-size:14px}.brandLogo{cursor:pointer}.brandLogo:active{transform:scale(.94)}';
 document.head.appendChild(style);
 var section=document.createElement('section');
 section.id=isAndroid?'page-assistant':'assistantTab';
 section.className=isAndroid?'page':'ainvFloat';
 if(!isAndroid)section.style.cssText='display:none;position:fixed;right:18px;bottom:18px;width:min(390px,calc(100vw - 24px));height:min(580px,calc(100vh - 36px));z-index:9999;border-radius:18px;box-shadow:0 18px 50px rgba(0,0,0,.55);border:1px solid rgba(45,212,191,.45);background:#0b1f2a;color:#e6f4f1;overflow:hidden';
 section.innerHTML='<div id="ainvAssistant" style="display:flex;flex-direction:column;height:'+(isAndroid?'calc(100vh - 150px);min-height:420px':'100%')+';padding:6px 10px;box-sizing:border-box">'
  +'<div id="ainvHead" style="display:flex;align-items:center;gap:10px;padding:6px 4px 10px;cursor:'+(isAndroid?'default':'move')+'"><b style="font-size:21px">AinV Ai</b><span id="ainvOnlineStatus" style="font-size:13px"></span><span style="flex:1"></span>'+(isAndroid?'':'<button type="button" id="ainvMin" aria-label="Minimize" title="Minimize" style="width:34px;height:34px;border-radius:50%;border:1px solid rgba(45,212,191,.5);background:transparent;color:#e6f4f1;cursor:pointer;font-size:18px;line-height:1">&#8722;</button><button type="button" id="ainvClose" aria-label="Close" title="Close" style="width:34px;height:34px;border-radius:50%;border:1px solid rgba(45,212,191,.5);background:transparent;color:#e6f4f1;cursor:pointer;font-size:16px;line-height:1">&#10005;</button>')+'</div>'
  +'<div id="ainvLivePanel" style="display:none;border:1px solid rgba(248,113,113,.5);border-radius:14px;padding:12px;margin:0 2px 8px;background:rgba(185,28,28,.10)">'
  +'<div style="display:flex;align-items:center;gap:12px"><span id="ainvLiveOrb" style="width:22px;height:22px;border-radius:50%;background:#2dd4bf;box-shadow:0 0 0 12px rgba(45,212,191,.25);flex:none"></span><b>Live Voice</b><span id="ainvLiveStatus" style="font-size:13px;color:#5eead4">Off</span><span style="flex:1"></span><button type="button" id="ainvLiveEnd" style="padding:9px 16px;border-radius:999px;border:none;background:#b91c1c;color:#fff;font-weight:700;cursor:pointer">End</button></div>'
  +'<div id="ainvLiveTranscript" style="max-height:180px;overflow-y:auto;margin-top:10px"></div></div>'
  +'<div id="ainvLog" style="flex:1;overflow-y:auto;padding:4px 2px"></div>'
  +'<div id="ainvTyping" aria-label="Typing" style="display:none;align-items:center;gap:5px;padding:8px 6px 2px"><span style="width:8px;height:8px;border-radius:50%;background:#5eead4;opacity:.45"></span><span style="width:8px;height:8px;border-radius:50%;background:#5eead4;opacity:.7"></span><span style="width:8px;height:8px;border-radius:50%;background:#5eead4"></span></div>'
  +'<div id="ainvVoiceStatus" style="display:none;font-size:13px;color:#5eead4;padding:6px 4px 0"></div>'
  +'<div style="display:flex;gap:6px;align-items:center;padding-top:10px">'
  +'<button type="button" id="ainvLiveBtn" aria-label="Live Voice" title="Live Voice" style="width:56px;height:50px;border-radius:999px;flex:none;display:flex;align-items:center;justify-content:center;cursor:pointer;border:1px solid rgba(0,0,0,.06);background:#ffffff;box-shadow:-7px 0 16px rgba(66,133,244,.65),7px 0 16px rgba(234,67,53,.55),0 7px 16px rgba(52,168,83,.55),0 -7px 16px rgba(251,188,5,.55)"><svg width="38" height="38" viewBox="0 0 32 32" fill="none" aria-hidden="true"><g fill="#111111"><rect x="7.5" y="13" width="3.4" height="9" rx="1.7"/><rect x="13.8" y="9.5" width="3.4" height="15.5" rx="1.7"/><rect x="20.1" y="15.5" width="3.4" height="6.5" rx="1.7"/></g><path d="M26 2.2l1.25 3.55L30.8 7l-3.55 1.25L26 11.8l-1.25-3.55L21.2 7l3.55-1.25z" fill="#111111"/></svg></button>'
  +'<input id="ainvInput" placeholder="Message" autocomplete="off" style="flex:1;min-width:0;padding:14px 16px;border-radius:999px;font-size:16px">'
  +'<button type="button" id="ainvMic" aria-label="Voice input" title="Voice input" style="width:50px;height:50px;border-radius:50%;flex:none;display:flex;align-items:center;justify-content:center;color:#5eead4;background:rgba(14,116,144,.35);border:1px solid rgba(45,212,191,.55);cursor:pointer"><svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="9" y="2" width="6" height="12" rx="3" fill="currentColor" stroke="none"></rect><path d="M5 10a7 7 0 0 0 14 0"></path><path d="M12 19v3"></path><path d="M8 22h8"></path></svg></button>'
  +'<button type="button" id="ainvSend" aria-label="Send" title="Send" style="width:50px;height:50px;border-radius:50%;font-size:20px;flex:none">&#10148;</button></div>'
  +'</div>';
 var settings=document.createElement('section');
 settings.id=isAndroid?'page-settings':'settingsTab';
 settings.className=isAndroid?'page':'tab';
 if(!isAndroid)settings.style.display='none';
 settings.innerHTML='<div class="card" style="padding:16px;max-width:640px;margin:0 auto;border-radius:18px">'
  +'<div style="display:flex;align-items:center;gap:10px;margin-bottom:4px"><button type="button" id="ainvSettingsBack" class="ainvChip" style="font-weight:700">&#8592; Back</button><h2 style="margin:4px 0">Settings</h2></div>'
  +'<h3>Language</h3><div style="display:flex;gap:8px;flex-wrap:wrap;margin:8px 0">'
  +'<button type="button" class="ainvChip" data-ainv-lang="en">English</button></div>'
  +'<h3>Appearance</h3><h4 style="margin:10px 0 2px">Color / Theme</h4><div style="display:flex;gap:8px;flex-wrap:wrap;margin:8px 0">'
  +'<button type="button" class="ainvChip" data-ainv-theme="emerald"><span style="display:inline-block;width:14px;height:14px;border-radius:50%;background:#0e7a55;border:1px solid rgba(128,128,128,.6);vertical-align:-2px"></span> Emerald</button>'
  +'<button type="button" class="ainvChip" data-ainv-theme="navy"><span style="display:inline-block;width:14px;height:14px;border-radius:50%;background:#1677ff;border:1px solid rgba(128,128,128,.6);vertical-align:-2px"></span> Navy</button>'
  +'<button type="button" class="ainvChip" data-ainv-theme="teal"><span style="display:inline-block;width:14px;height:14px;border-radius:50%;background:#0e7490;border:1px solid rgba(128,128,128,.6);vertical-align:-2px"></span> Teal</button>'
  +'<button type="button" class="ainvChip" data-ainv-theme="purple"><span style="display:inline-block;width:14px;height:14px;border-radius:50%;background:#7c3aed;border:1px solid rgba(128,128,128,.6);vertical-align:-2px"></span> Purple</button>'
  +'<button type="button" class="ainvChip" data-ainv-theme="black"><span style="display:inline-block;width:14px;height:14px;border-radius:50%;background:#000000;border:1px solid rgba(128,128,128,.6);vertical-align:-2px"></span> Dark Black</button>'
  +'<button type="button" class="ainvChip" data-ainv-theme="light"><span style="display:inline-block;width:14px;height:14px;border-radius:50%;background:#ffffff;border:1px solid rgba(128,128,128,.6);vertical-align:-2px"></span> Light</button>'
  +'</div><h4 style="margin:10px 0 2px">Font color</h4><div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:8px 0">'
  +'<button type="button" class="ainvChip" data-ainv-fontcolor="auto">Auto</button>'
  +'<button type="button" class="ainvChip" data-ainv-fontcolor="#ffffff"><span style="display:inline-block;width:14px;height:14px;border-radius:50%;background:#ffffff;border:1px solid rgba(128,128,128,.6);vertical-align:-2px"></span> White</button>'
  +'<button type="button" class="ainvChip" data-ainv-fontcolor="#000000"><span style="display:inline-block;width:14px;height:14px;border-radius:50%;background:#000000;border:1px solid rgba(128,128,128,.6);vertical-align:-2px"></span> Black</button>'
  +'<button type="button" class="ainvChip" data-ainv-fontcolor="#d4a017"><span style="display:inline-block;width:14px;height:14px;border-radius:50%;background:#d4a017;border:1px solid rgba(128,128,128,.6);vertical-align:-2px"></span> Gold</button>'
  +'<button type="button" class="ainvChip" data-ainv-fontcolor="#16a34a"><span style="display:inline-block;width:14px;height:14px;border-radius:50%;background:#16a34a;border:1px solid rgba(128,128,128,.6);vertical-align:-2px"></span> Green</button>'
  +'<button type="button" class="ainvChip" data-ainv-fontcolor="#2563eb"><span style="display:inline-block;width:14px;height:14px;border-radius:50%;background:#2563eb;border:1px solid rgba(128,128,128,.6);vertical-align:-2px"></span> Blue</button>'
  +'<label style="display:flex;gap:6px;align-items:center">Custom <input type="color" id="ainvFontColorCustom" value="#0e7a55" style="width:44px;height:36px;padding:2px;border-radius:10px"></label></div>'
  +'<h4 style="margin:10px 0 2px">Accent color</h4><div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:8px 0">'
  +'<button type="button" class="ainvChip" data-ainv-accent="auto">Auto</button>'
  +'<button type="button" class="ainvChip" data-ainv-accent="#0e7a55"><span style="display:inline-block;width:14px;height:14px;border-radius:50%;background:#0e7a55;border:1px solid rgba(128,128,128,.6);vertical-align:-2px"></span> Green</button>'
  +'<button type="button" class="ainvChip" data-ainv-accent="#1677ff"><span style="display:inline-block;width:14px;height:14px;border-radius:50%;background:#1677ff;border:1px solid rgba(128,128,128,.6);vertical-align:-2px"></span> Blue</button>'
  +'<button type="button" class="ainvChip" data-ainv-accent="#d4a017"><span style="display:inline-block;width:14px;height:14px;border-radius:50%;background:#d4a017;border:1px solid rgba(128,128,128,.6);vertical-align:-2px"></span> Gold</button>'
  +'<button type="button" class="ainvChip" data-ainv-accent="#dc2626"><span style="display:inline-block;width:14px;height:14px;border-radius:50%;background:#dc2626;border:1px solid rgba(128,128,128,.6);vertical-align:-2px"></span> Red</button>'
  +'<button type="button" class="ainvChip" data-ainv-accent="#7c3aed"><span style="display:inline-block;width:14px;height:14px;border-radius:50%;background:#7c3aed;border:1px solid rgba(128,128,128,.6);vertical-align:-2px"></span> Purple</button>'
  +'<label style="display:flex;gap:6px;align-items:center">Custom <input type="color" id="ainvAccentCustom" value="#0e7a55" style="width:44px;height:36px;padding:2px;border-radius:10px"></label></div>'
  +'<h4 style="margin:10px 0 2px">Background</h4><div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:8px 0">'
  +'<button type="button" class="ainvChip" data-ainv-bgcolor="auto">Auto</button>'
  +'<label style="display:flex;gap:6px;align-items:center">Custom <input type="color" id="ainvBgCustom" value="#e7f0ea" style="width:44px;height:36px;padding:2px;border-radius:10px"></label>'
  +'<label style="display:flex;gap:6px;align-items:center"><input type="checkbox" id="ainvPattern" checked> Background pattern</label></div>'
  +'<h4 style="margin:10px 0 2px">Display</h4><div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:8px 0"><span>Font size</span>'
  +'<button type="button" class="ainvChip" data-ainv-font="small">Small</button>'
  +'<button type="button" class="ainvChip" data-ainv-font="normal">Normal</button>'
  +'<button type="button" class="ainvChip" data-ainv-font="large">Large</button>'
  +'<span style="margin-left:10px"></span>'
  +'<button type="button" class="ainvChip" data-ainv-mode="light">Light</button>'
  +'<button type="button" class="ainvChip" data-ainv-mode="dark">Dark</button>'
  +'</div>'
  +'<div id="ainvPreview" style="border-radius:14px;padding:14px;margin:10px 0"><b>Preview</b><div>AinV Solution — IP Scanner, Saved Devices, Site Vault</div><button type="button" id="ainvPreviewBtn" class="btn" style="margin-top:8px">Scan</button></div>'
  +'<p id="ainvContrastWarn" style="display:none;color:#b45309;font-weight:700;margin:6px 0"></p>'
  +'<div style="margin:8px 0"><button type="button" id="ainvAppearanceReset" class="ainvChip">Reset appearance</button></div>'
  +'<h3 style="margin-top:18px">Voice</h3><div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:8px 0">'
  +'<label style="display:flex;gap:6px;align-items:center"><input type="checkbox" id="ainvVoiceOn" checked> Voice replies</label>'
  +'<label style="font-weight:700">Select voice</label>'
  +'<select id="ainvVoiceName" style="padding:12px;border-radius:12px"><option value="Aoede">Aoede (smooth Urdu, default)</option><option value="Kore">Kore</option><option value="Puck">Puck</option><option value="Charon">Charon</option><option value="Fenrir">Fenrir</option><option value="Leda">Leda</option><option value="Zephyr">Zephyr</option><option value="phone-ur">Phone Urdu voice (offline)</option></select>'
  +'<button type="button" id="ainvVoicePreview" class="ainvChip">Test voice</button></div>'
  +'<h3 style="margin-top:18px">Online AI</h3>'
  +'<p id="ainvKeyStatus" style="opacity:.85;margin:8px 0"></p>'
  +'<p style="opacity:.75;margin:4px 0;font-size:13px">Free key: aistudio.google.com/apikey</p>'
  +'<div style="display:flex;gap:8px;flex-wrap:wrap">'
  +'<input id="ainvKey" type="password" autocomplete="off" placeholder="Paste Gemini API key here" style="flex:1;min-width:200px;padding:12px;border-radius:12px">'
  +'<select id="ainvModel" style="padding:12px;border-radius:12px"><option value="gemini-3.5-flash-lite">gemini-3.5-flash-lite (free)</option><option value="gemini-3.8-flash">gemini-3.8-flash</option></select>'
  +'<button type="button" id="ainvKeySave" class="btn">Save Key</button>'
  +'<button type="button" id="ainvKeyDel" class="btn">Delete Key</button></div>'
  +'<h3 style="margin-top:18px">Update</h3><div style="margin:8px 0"><button type="button" id="ainvCheckUpdate" class="btn">Check Update</button></div>'
  +'<h3 style="margin-top:18px">Learned answers</h3><div id="ainvLearned" style="margin:8px 0"></div></div>';
 var main=document.querySelector('main')||document.body;
 main.appendChild(section);main.appendChild(settings);
 var backBtn=$('ainvSettingsBack');if(backBtn)backBtn.onclick=function(){settingsBack();};
 /* nav entry */
 if(isAndroid){
   var side=$('sidebar');
   if(side&&!side.querySelector('[data-page=assistant]')){
     var b=document.createElement('button');b.className='nav';b.setAttribute('data-page','assistant');
     b.innerHTML='&#129302; AinV Ai';b.onclick=function(){openPage('assistant');};
     side.appendChild(b);
     var sb=document.createElement('button');sb.className='nav';sb.setAttribute('data-page','settings');
     sb.innerHTML='&#9881; Settings';sb.onclick=function(){openPage('settings');};
     side.appendChild(sb);
   }
 }else{
   var nav=$('mainNav');
   if(nav&&!nav.querySelector('[data-tab=assistantTab]')){
     var nb=document.createElement('button');nb.setAttribute('data-tab','assistantTab');
     nb.textContent='AinV Ai';nb.onclick=function(){openPage('assistant');};
     nav.appendChild(nb);
     var snb=document.createElement('button');snb.setAttribute('data-tab','settingsTab');
     snb.textContent='Settings';snb.onclick=function(){openPage('settings');};
     nav.appendChild(snb);
   }
 }
 /* home entry chip */
 var home=$(isAndroid?'page-home':'home');
 if(home&&!$('ainvHomeBtn')){
   var hb=document.createElement('button');hb.id='ainvHomeBtn';hb.type='button';hb.className='ainvChip';
   hb.style.cssText+='font-size:16px;padding:12px 18px;margin:10px 4px;color:#06231c;background:rgba(94,234,212,.35);font-weight:700';
   hb.innerHTML='&#129302; '+translateText('Get work done with AinV Ai');
   hb.onclick=function(){openPage('assistant');};
   home.insertBefore(hb,home.firstChild);
 }
 Array.prototype.forEach.call(section.querySelectorAll('[data-ainv]'),function(ch){
   ch.onclick=function(){handle(ch.getAttribute('data-ainv'));};
 });
 function send(){var v=$('ainvInput').value;$('ainvInput').value='';handle(v);}
 $('ainvSend').onclick=send;
 var lvb=$('ainvLiveBtn');if(lvb)lvb.onclick=function(){if(LIVE.active)stopLive(false);else startLive();};
 updateLiveBtn();
 if(typeof window!=='undefined'&&window.addEventListener){window.addEventListener('online',updateLiveBtn);window.addEventListener('offline',updateLiveBtn);}
 var lve=$('ainvLiveEnd');if(lve)lve.onclick=function(){stopLive(false);};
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
   if(mic){mic.classList.toggle('listening',on);mic.setAttribute('aria-label',on?'Send voice note':'Record voice note');mic.setAttribute('title',on?'Send voice note':'Voice note');}
   if(voice.timer){clearInterval(voice.timer);voice.timer=null;}
   if(on){
     voice.startedAt=Date.now();
     var tick=function(){voiceStatus('Recording '+fmtDur((Date.now()-voice.startedAt)/1000)+' — tap the mic again to send',true);};
     tick();voice.timer=setInterval(tick,500);
   }else voiceStatus('');
 }
 function voiceError(msg){
   if(voice.errShown)return;voice.errShown=true;
   voiceSetRecording(false);
   voiceStatus(msg||'Could not understand the voice. Try again or type it.');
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
     voiceStatus('Voice notes cannot be recorded in this browser. Type the command instead.');return;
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
   }).catch(function(){voiceError('Microphone permission is off. Allow the mic in browser settings or type instead.');});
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
   if(!v){say('Paste the key first, then tap Save.');return;}
   try{localStorage.setItem('ainv_gemini_key',v);localStorage.setItem('ainv_gemini_model',$('ainvModel').value);}catch(e){}
   $('ainvKey').value='';keyStatus();
   say('Key saved, on this device only. Now ask any question and I will answer online.');
 };
 $('ainvKeyDel').onclick=function(){
   try{localStorage.removeItem('ainv_gemini_key');}catch(e){}
   $('ainvKey').value='';keyStatus();say('Key deleted. Online AI is off; offline commands will keep working.');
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
 Array.prototype.forEach.call(document.querySelectorAll('[data-ainv-theme]'),function(b){
   b.onclick=function(){setDisplay('ainv_theme',b.getAttribute('data-ainv-theme'));};
 });
 Array.prototype.forEach.call(document.querySelectorAll('[data-ainv-mode]'),function(b){
   b.onclick=function(){setDisplay('ainv_mode',b.getAttribute('data-ainv-mode'));};
 });
 Array.prototype.forEach.call(document.querySelectorAll('[data-ainv-font]'),function(b){
   b.onclick=function(){setDisplay('ainv_font',b.getAttribute('data-ainv-font'));};
 });
 Array.prototype.forEach.call(document.querySelectorAll('[data-ainv-theme]'),function(b){
   var oldClick=b.onclick;b.onclick=function(){var v=b.getAttribute('data-ainv-theme');
     if(v==='black')setDisplay('ainv_mode','dark');if(v==='light')setDisplay('ainv_mode','light');
     setDisplay('ainv_theme',v);};
 });
 [['data-ainv-fontcolor','ainv_fontcolor'],['data-ainv-accent','ainv_accent'],['data-ainv-bgcolor','ainv_bgcolor']].forEach(function(pair){
   Array.prototype.forEach.call(document.querySelectorAll('['+pair[0]+']'),function(b){
     b.onclick=function(){setDisplay(pair[1],b.getAttribute(pair[0]));};
   });
 });
 [['ainvFontColorCustom','ainv_fontcolor'],['ainvAccentCustom','ainv_accent'],['ainvBgCustom','ainv_bgcolor']].forEach(function(pair){
   var el=$(pair[0]);if(el)el.oninput=function(){setDisplay(pair[1],el.value);};
 });
 var pat=$('ainvPattern');if(pat)pat.onchange=function(){setDisplay('ainv_pattern',pat.checked?'on':'off');};
 var rst=$('ainvAppearanceReset');
 if(rst)rst.onclick=function(){['ainv_theme','ainv_mode','ainv_font','ainv_fontcolor','ainv_accent','ainv_bgcolor','ainv_pattern'].forEach(function(k){try{localStorage.removeItem(k);}catch(e){}});applyDisplay();};

 var upd=$('ainvCheckUpdate');
 if(upd)upd.onclick=function(){if(typeof window.checkUpdate==='function'){openPage('update');window.checkUpdate();}else openPage('update');};
 applyDisplay();
 keyStatus();renderLearned();applyLang(document.body);
 if(window.MutationObserver&&!window._ainvLangObs){
   var pending=false;
   window._ainvLangObs=new MutationObserver(function(){
     if(pending)return;pending=true;
     setTimeout(function(){pending=false;applyLang(document.body);},250);
   });
   window._ainvLangObs.observe(document.body,{childList:true,subtree:true});
 }
 var von=$('ainvVoiceOn'),vnm=$('ainvVoiceName');
 if(von){von.checked=voiceOn();von.onchange=function(){try{localStorage.setItem('ainv_voice_on',von.checked?'1':'0');}catch(e){}};}
 if(vnm){vnm.value=voiceName();vnm.onchange=function(){stopAllAudio();try{localStorage.setItem('ainv_voice_name',vnm.value);}catch(e){}};}
 var vpv=$('ainvVoicePreview');
 if(vpv)vpv.onclick=function(){speakNow('Hello Mussawar, I am AinV Ai. This is the selected voice.','voice-preview',function(on){vpv.textContent=on?'Stop voice':'Test voice';});};
 say('I am <b>AinV Ai</b>. Type or speak, I will get it done.');
}
function wireLogoMenu(){
 var logo=document.querySelector('header .brandLogo')||document.querySelector('.brandLogo');
 if(!logo||logo.getAttribute('data-ainv-menu'))return;
 logo.setAttribute('data-ainv-menu','1');
 logo.setAttribute('role','button');
 logo.setAttribute('aria-label','Open menu');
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
window.AinVAi={handle:handle,openPage:openPage,_test:{norm:norm,askGemini:askGemini,learnedList:learnedList,learnedAnswer:learnedAnswer,geminiModel:geminiModel,extractVaultQuery:extractVaultQuery,vaultLookup:vaultLookup,isVaultPortalCommand:isVaultPortalCommand,vaultToPortal:vaultToPortal,parseSiteData:parseSiteData,isSiteDataAdd:isSiteDataAdd,addSiteDataFromChat:addSiteDataFromChat,vaultMatches:vaultMatches,classifyIntent:classifyIntent,parseControlTask:parseControlTask,savedBreakdownText:savedBreakdownText,entryAnswer:entryAnswer,entryUser:entryUser,entryPass:entryPass,ctx:CTX,spokenText:spokenText,cleanFinalText:cleanFinalText,showTyping:showTyping,hideTyping:hideTyping,isInterim:isInterim,voiceOn:voiceOn,voiceName:voiceName,geminiSpeak:geminiSpeak,speakNow:speakNow,stopAllAudio:stopAllAudio,playbackState:playbackState,VOICE_CHOICES:VOICE_CHOICES,startLive:startLive,stopLive:stopLive,liveMicErrorMsg:liveMicErrorMsg,liveFail:liveFail,liveState:function(){return {active:LIVE.active,setupDone:LIVE.setupDone,voice:LIVE.voice,model:LIVE_MODEL};},liveOnMessage:liveOnMessage,detectLang:detectLang,fmtDur:fmtDur,voiceBubble:voiceBubble,handleVoiceNote:handleVoiceNote,setLang:setLang,applyLang:applyLang,applyDisplay:applyDisplay,setDisplay:setDisplay,appearance:appearance,contrastRatio:contrastRatio,getLang:function(){return LANG;},translateText:translateText,resetFile:resetFile,resetEmailDraft:resetEmailDraft,resetNote:resetNote,resetApplyGuide:resetApplyGuide,resetBrandOf:resetBrandOf}};
})();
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
function norm(s){return String(s||'').trim().toLowerCase().replace(/\\s+/g,' ')}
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
function memTime(d){var m=String(d||'').match(/(\\d{1,2})\\/(\\d{1,2})\\/(\\d{4})[^0-9]*(\\d{1,2}):(\\d{2})(?::(\\d{2}))?\\s*(AM|PM)?/i);if(m){var h=+m[4]%12;if(/pm/i.test(m[7]||''))h+=12;return new Date(+m[3],+m[2]-1,+m[1],h,+m[5],+(m[6]||0)).getTime()}var t=Date.parse(d||'');return isNaN(t)?null:t}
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
function isLaptop(){return /127\\.0\\.0\\.1|localhost/.test(location.hostname)}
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
 '<p>Same Wi-Fi sync: sites, site notes, Site Vault (encrypted), IDF locations, saved devices and settings. '+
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
""";
    }
}
