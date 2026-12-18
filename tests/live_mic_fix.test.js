// v1.5.12.25: Live mic error classification, dedupe, native bridge chunks.
const fs=require('fs');let JSDOM;
try{({JSDOM}=require('jsdom'))}catch(e){try{({JSDOM}=require('/tmp/nvtest24/node_modules/jsdom'))}catch(e2){console.log('SKIP jsdom');process.exit(0)}}
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
function assert(c,m){if(!c)throw new Error(m);}
function makeDom(extra){
 const sockets=[];
 const dom=new JSDOM('<!DOCTYPE html><html><body><header><img class="brandLogo"></header><main><section id="home"></section><section id="scanTab"></section></main><nav id="mainNav"></nav></body></html>',
  {url:'https://netvora.local/',runScripts:'dangerously',pretendToBeVisual:true,beforeParse(w){
    w.scrollTo=()=>{};
    w.fetch=()=>Promise.resolve({ok:true,json:async()=>({candidates:[{content:{parts:[{text:'ok'}]}}]})});
    w.speechSynthesis={cancel(){},getVoices:()=>[],speak(){}};
    w.SpeechSynthesisUtterance=function(t){this.text=t;};
    w.URL.createObjectURL=()=>'blob:mock';
    w.Audio=function(){this.play=()=>Promise.resolve();this.pause=()=>{};};
    w.WebSocket=function(url){this.url=url;this.readyState=0;this.sent=[];sockets.push(this);
      setTimeout(()=>{this.readyState=1;if(this.onopen)this.onopen();},10);};
    w.WebSocket.prototype.send=function(m){this.sent.push(m);};
    w.WebSocket.prototype.close=function(){this.readyState=3;if(this.onclose)this.onclose();};
    w.AudioContext=function(){this.sampleRate=48000;this.currentTime=0;this.destination={};
      this.createMediaStreamSource=()=>({connect(){},disconnect(){}});
      this.createScriptProcessor=()=>({connect(){},disconnect(){}});
      this.createBuffer=(c,n,r)=>({duration:n/r,getChannelData:()=>new Float32Array(n)});
      this.createBufferSource=()=>({connect(){},start(){},stop(){}});
      this.close=()=>Promise.resolve();};
    if(extra)extra(w);
  }});
 dom.window.localStorage.setItem('ainv_gemini_key','test-key-not-real');
 dom.window.localStorage.setItem('ainv_voice_name','Aoede');
 dom.window.eval(fs.readFileSync(__dirname+'/../assistant.js','utf8'));
 return {w:dom.window,d:dom.window.document,sockets};
}
(async()=>{
 // 1) Error classification: har error permission nahi hai.
 let {w,d,sockets}=makeDom(w=>{
   Object.defineProperty(w.navigator,'mediaDevices',{value:{getUserMedia:()=>Promise.reject({name:'NotReadableError',message:'mic busy'})}});
 });
 await sleep(200);
 const T=w.AinVAi._test;
 assert(T.liveMicErrorMsg({name:'NotAllowedError'}).includes('permission band'),'permission msg');
 assert(T.liveMicErrorMsg({name:'NotFoundError'}).includes('microphone nahi mila'),'no mic msg');
 assert(T.liveMicErrorMsg({name:'NotReadableError',message:'x'}).includes('busy'),'busy msg');
 assert(!T.liveMicErrorMsg({name:'NotReadableError'}).includes('Settings mein AinView ko Microphone allow'),'busy ko permission kaha');
 assert(T.liveMicErrorMsg({name:'MIC_TIMEOUT'}).includes('dair'),'timeout msg');
 // Rapid taps: ek hi error bubble, teen nahi.
 const btn=d.getElementById('ainvLiveBtn');
 btn.click();btn.click();btn.click();
 await sleep(150);
 let errs=d.querySelectorAll('.ainvLiveError');
 assert(errs.length===1,'error bubbles='+errs.length);
 assert(errs[0].textContent.includes('busy'),'bubble mein asal wajah nahi: '+errs[0].textContent);
 assert(T.liveState().active===false,'live active reh gaya');
 btn.click(); await sleep(150);
 assert(d.querySelectorAll('.ainvLiveError').length===1,'dedupe fail, dobara wohi error');
 // 2) Native Android bridge: chunks Live websocket ko jate hain.
 let nativeStarted=false,nativeStopped=false;
 ({w,d,sockets}=makeDom(w=>{
   w.Android={startLiveMic(){nativeStarted=true;setTimeout(()=>w.AinVLiveMic.onStarted(),20);},
              stopLiveMic(){nativeStopped=true;}};
   // WebView getUserMedia fail hone par bhi native path chalna chahiye.
   Object.defineProperty(w.navigator,'mediaDevices',{value:{getUserMedia:()=>Promise.reject({name:'NotAllowedError'})}});
 }));
 await sleep(200);
 const T2=w.AinVAi._test;
 d.getElementById('ainvLiveBtn').click();
 await sleep(200);
 assert(nativeStarted,'native mic start nahi hua');
 assert(sockets.length===1,'live websocket nahi bana');
 sockets[0].onmessage({data:JSON.stringify({setupComplete:{}})});
 const pcm16=Buffer.alloc(3200,7).toString('base64'); // 100ms 16kHz PCM16
 w.AinVLiveMic.onChunk(pcm16);
 const sent=sockets[0].sent.map(x=>JSON.parse(x)).filter(x=>x.realtimeInput);
 assert(sent.length===1&&sent[0].realtimeInput.audio.data===pcm16,'native chunk websocket ko nahi gaya');
 assert(sent[0].realtimeInput.audio.mimeType==='audio/pcm;rate=16000','chunk mime galat');
 T2.stopLive(false); await sleep(50);
 assert(nativeStopped,'native mic stop nahi hua');
 assert(d.querySelectorAll('.ainvLiveError').length===0,'native path par error bubble aya');
 // 3) Native permission denied: saaf ek bubble.
 ({w,d,sockets}=makeDom(w=>{
   w.Android={startLiveMic(){setTimeout(()=>w.AinVLiveMic.onError('PERMISSION_DENIED','RECORD_AUDIO denied'),20);},
              stopLiveMic(){}};
 }));
 await sleep(200);
 d.getElementById('ainvLiveBtn').click(); await sleep(200);
 errs=d.querySelectorAll('.ainvLiveError');
 assert(errs.length===1&&errs[0].textContent.includes('permission band'),'native permission bubble galat');
 console.log('live mic fix ok');
})().catch(e=>{console.error(e);process.exit(1);});
