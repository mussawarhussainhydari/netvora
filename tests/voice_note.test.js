// Voice note in/out: record -> voice bubble -> transcript routing -> voice reply.
const fs=require('fs');let JSDOM;
try{({JSDOM}=require('jsdom'))}catch(e){try{({JSDOM}=require('/tmp/nvtest24/node_modules/jsdom'))}catch(e2){console.log('SKIP jsdom');process.exit(0)}}
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
function assert(c,m){if(!c)throw new Error(m);}
(async()=>{
 const spoken=[];
 const dom=new JSDOM('<!DOCTYPE html><html><body><header><img class="brandLogo"></header><main><section id="home"></section></main><nav id="mainNav"></nav></body></html>',
  {url:'http://127.0.0.1/',runScripts:'dangerously',pretendToBeVisual:true,beforeParse(w){
    w.scrollTo=()=>{};w.fetch=()=>Promise.resolve({ok:true,json:async()=>({devices:[]})});
    w.speechSynthesis={cancel(){},getVoices:()=>[],speak(u){spoken.push(u.text);}};
    w.SpeechSynthesisUtterance=function(t){this.text=t;};
    w.URL.createObjectURL=()=>'blob:mock-voice';
    w.MediaRecorder=function(stream){this.state='inactive';this.mimeType='audio/webm';};
    w.MediaRecorder.isTypeSupported=()=>true;
    w.MediaRecorder.prototype.start=function(){this.state='recording';};
    w.MediaRecorder.prototype.stop=function(){this.state='inactive';if(this.ondataavailable)this.ondataavailable({data:new w.Blob(['x'],{type:'audio/webm'})});if(this.onstop)this.onstop();};
    Object.defineProperty(w.navigator,'mediaDevices',{value:{getUserMedia:()=>Promise.resolve({getTracks:()=>[ {stop(){}} ]})}});
    w.SpeechRecognition=function(){this.start=()=>{setTimeout(()=>{if(this.onresult)this.onresult({resultIndex:0,results:[Object.assign([{transcript:'laptop slow hai check karo'}],{isFinal:true})]});},10);};this.stop=()=>{};};
    w.Audio=function(){this.play=()=>Promise.resolve();this.pause=()=>{};};
  }});
 const w=dom.window,d=w.document;
 w.localStorage.setItem('ainv_voice_name','phone-ur');
 w.eval(fs.readFileSync(__dirname+'/../assistant.js','utf8'));
 await sleep(250);
 assert(d.getElementById('ainvMic'),'mic missing');
 const T=w.AinVAi._test;
 // password kabhi bola nahi jata
 const sp=T.spokenText('Mil gaya:<br><b>Al Ghurair</b><br>Password: <b>••••••••</b> Show Copy Password');
 assert(!sp.includes('••••')&&sp.includes('chat mein likha hai'),'password spoken guard failed: '+sp);
 T.setLang('roman');assert(T.detectLang('laptop slow hai check karo')==='ur-PK','lang ur');
 T.setLang('en');assert(T.detectLang('how are you')==='en-US','lang en');
 assert(T.fmtDur(65)==='1:05','fmtDur');
 // voice note in -> voice reply out
 T.handleVoiceNote('blob:mock-voice',4,'10 camera 4MP bandwidth','','');
 await sleep(100);
 let bubbles=d.querySelectorAll('.ainvVoiceNote');
 assert(bubbles.length===2,'expected user+ai voice bubbles, got '+bubbles.length);
 assert(d.getElementById('ainvLog').textContent.includes('10 camera 4MP bandwidth'),'transcript under bubble missing');
 // ek hi jawab: voice par sirf voice bubble, likha jawab nahi
 assert(!d.getElementById('ainvLog').textContent.includes('50 Mbps'),'voice answer also written (double answer)');
 assert(spoken.length>=1&&spoken[spoken.length-1].includes('50'),'voice reply not spoken: '+JSON.stringify(spoken));
 // typed input: text reply only, no new voice bubble, speaker button neeche
 w.AinVAi.handle('10 camera 4MP bandwidth');
 await sleep(100);
 assert(d.querySelectorAll('.ainvVoiceNote').length===2,'typed input made voice bubble');
 assert(d.getElementById('ainvLog').textContent.includes('50 Mbps'),'typed answer text missing');
 const spk=d.querySelectorAll('.ainvSpeakBtn');
 assert(spk.length>=1,'speaker button missing on typed answer');
 const before=spoken.length;
 spk[spk.length-1].click();
 await sleep(100);
 assert(spoken.length>before&&spoken[spoken.length-1].includes('50'),'speaker click did not read answer: '+JSON.stringify(spoken));
 // mic record flow (desktop mock)
 d.getElementById('ainvMic').click();
 await sleep(80);
 assert(d.getElementById('ainvVoiceStatus').textContent.includes('Recording'),'recording status missing');
 d.getElementById('ainvMic').click();
 await sleep(700);
 bubbles=d.querySelectorAll('.ainvVoiceNote');
 assert(bubbles.length>=3,'recorded voice note bubble missing, got '+bubbles.length);
 assert(!d.getElementById('ainvLog').textContent.includes('Sun rahi hun'),'repeat listening bubble present');
 console.log('VOICE NOTE OK spoken=',JSON.stringify(spoken));
})().catch(e=>{console.error(e);process.exit(1);});
