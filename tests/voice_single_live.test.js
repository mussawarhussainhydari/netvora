// v1.5.12.25: single playback, selected voice only, Live Voice session.
const fs=require('fs');let JSDOM;
try{({JSDOM}=require('jsdom'))}catch(e){try{({JSDOM}=require('/tmp/nvtest24/node_modules/jsdom'))}catch(e2){try{({JSDOM}=require('/tmp/nvtest24/node_modules/jsdom'))}catch(e3){console.log('SKIP jsdom');process.exit(0)}}}
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
function assert(c,m){if(!c)throw new Error(m);}
(async()=>{
 const audios=[],fetches=[],spoken=[],sockets=[];let trackStopped=false;
 const wavB64=Buffer.from('RIFFxxxxWAVEfmt ').toString('base64');
 const dom=new JSDOM('<!DOCTYPE html><html><body><header><img class="brandLogo"></header><main><section id="home"></section><section id="scanTab"></section></main><nav id="mainNav"></nav></body></html>',
  {url:'http://127.0.0.1/',runScripts:'dangerously',pretendToBeVisual:true,beforeParse(w){
    w.scrollTo=()=>{};
    w.fetch=(url,opts)=>{fetches.push({url,body:opts&&opts.body});
      return new Promise(res=>setTimeout(()=>res({ok:true,json:async()=>({candidates:[{content:{parts:[{inlineData:{data:wavB64,mimeType:'audio/wav'}}]}}]})}),60));};
    w.speechSynthesis={cancel(){},getVoices:()=>[{lang:'ur-PK',name:'Urdu'}],speak(u){spoken.push(u.text);}};
    w.SpeechSynthesisUtterance=function(t){this.text=t;};
    w.URL.createObjectURL=()=>'blob:mock';
    w.Audio=function(src){this.src=src;this.playing=false;this.currentTime=5;
      this.play=()=>{this.playing=true;return Promise.resolve();};
      this.pause=()=>{this.playing=false;};audios.push(this);};
    w.WebSocket=function(url){this.url=url;this.readyState=0;this.sent=[];sockets.push(this);
      setTimeout(()=>{this.readyState=1;if(this.onopen)this.onopen();},10);};
    w.WebSocket.prototype.send=function(m){this.sent.push(m);};
    w.WebSocket.prototype.close=function(){this.readyState=3;if(this.onclose)this.onclose();};
    Object.defineProperty(w.navigator,'mediaDevices',{value:{getUserMedia:()=>Promise.resolve({getTracks:()=>[ {stop(){trackStopped=true;}} ]})}});
    w.AudioContext=function(){this.sampleRate=48000;this.currentTime=0;this.destination={};
      this.createMediaStreamSource=()=>({connect(){},disconnect(){}});
      this.createScriptProcessor=()=>({connect(){},disconnect(){}});
      this.createBuffer=(c,n,r)=>({duration:n/r,getChannelData:()=>new Float32Array(n)});
      this.createBufferSource=()=>({connect(){},start(){},stop(){}});
      this.close=()=>Promise.resolve();};
  }});
 const w=dom.window,d=w.document;
 w.localStorage.setItem('ainv_gemini_key','test-key-not-real');
 w.localStorage.setItem('ainv_voice_name','Kore');
 w.eval(fs.readFileSync(__dirname+'/../assistant.js','utf8'));
 await sleep(250);
 const T=w.AinVAi._test;
 assert(T.voiceName()==='Kore','selected voice not Kore');
 const liveBtn=d.getElementById('ainvLiveBtn');
 assert(liveBtn,'Live Voice button missing');
 // White pill waveform-bars+sparkle icon (Mussawar reference) LEFT of message box, rainbow glow blink online.
 const inp=d.getElementById('ainvInput');
 assert(liveBtn.parentNode===inp.parentNode,'live button not in input row');
 assert(liveBtn.compareDocumentPosition(inp)&4,'live button not left of message input');
 assert(liveBtn.style.borderRadius==='999px','live button not pill');
 assert(liveBtn.style.background.includes('255, 255, 255')||liveBtn.style.background.includes('#ffffff'),'live button not white: '+liveBtn.style.background);
 assert(liveBtn.querySelectorAll('svg rect').length===3,'waveform bars svg missing');
 assert(!liveBtn.querySelector('svg circle'),'network nodes must not be in live icon');
 assert(liveBtn.querySelector('svg path'),'sparkle svg missing');
 assert(!liveBtn.textContent.includes('Live Voice'),'big live bar text still present');
 assert(liveBtn.getAttribute('data-state')==='online'&&liveBtn.classList.contains('ainvLiveOnline'),'online blink state missing: '+liveBtn.getAttribute('data-state'));
 assert(d.getElementById('ainvVoicePreview'),'voice preview button missing');
 const sel=d.getElementById('ainvVoiceName');
 assert(sel&&sel.value==='Kore','settings picker not showing Kore: '+(sel&&sel.value));
 assert([...sel.options].some(o=>o.value==='phone-ur'),'phone Urdu option missing');

 // Rapid speaker taps: 3 taps same key = start, stop, start -> ONE audio.
 T.speakNow('Assalam-o-Alaikum, ye test hai.','speak-1');
 T.speakNow('Assalam-o-Alaikum, ye test hai.','speak-1');
 T.speakNow('Assalam-o-Alaikum, ye test hai.','speak-1');
 await sleep(200);
 const playing=audios.filter(a=>a.playing);
 assert(playing.length===1,'overlap! playing audios='+playing.length+' total='+audios.length);
 assert(spoken.length===0,'phone fallback voice played silently');
 const ttsFetches=fetches.filter(f=>String(f.url).includes('tts'));
 assert(ttsFetches.length>=1&&ttsFetches.every(f=>f.body.includes('"voiceName":"Kore"')),'voice param not consistently Kore: '+JSON.stringify(ttsFetches.map(f=>f.body)));
 // Tap again while playing = stop.
 T.speakNow('Assalam-o-Alaikum, ye test hai.','speak-1');
 await sleep(30);
 assert(audios.filter(a=>a.playing).length===0,'toggle stop failed');
 assert(T.playbackState().speakingKey===null,'speakingKey not cleared');

 // Selected voice fails (no key) -> plain message, NO other voice.
 w.localStorage.removeItem('ainv_gemini_key');
 T.speakNow('Ye jawab sunao.','speak-2');
 await sleep(120);
 assert(spoken.length===0,'different voice played on failure');
 assert(d.getElementById('ainvVoiceFailNote')&&d.getElementById('ainvVoiceFailNote').textContent.includes('Kore'),'fail message missing');
 w.localStorage.setItem('ainv_gemini_key','test-key-not-real');

 // Live Voice session with mocked stream.
 d.getElementById('ainvLiveBtn').click();
 await sleep(120);
 assert(sockets.length===1,'live socket not opened');
 const setup=JSON.parse(sockets[0].sent[0]);
 assert(setup.setup.model==='models/gemini-4-live','live model wrong: '+setup.setup.model);
 assert(setup.setup.generationConfig.speechConfig.voiceConfig.prebuiltVoiceConfig.voiceName==='Kore','live voice not selected Kore');
 assert(d.getElementById('ainvLivePanel').style.display==='block','live panel not shown');
 assert(liveBtn.getAttribute('data-state')==='active'&&liveBtn.classList.contains('ainvLiveActive'),'live active red state missing');
 sockets[0].onmessage({data:JSON.stringify({setupComplete:{}})});
 assert(T.liveState().setupDone===true,'setupComplete not handled');
 assert(d.getElementById('ainvLiveStatus').textContent.includes('connected'),'connected status missing');
 // Spoken work command executes alongside, session stays live.
 sockets[0].onmessage({data:JSON.stringify({serverContent:{inputTranscription:{text:'scanner kholo',finished:true}}})});
 await sleep(80);
 assert(T.liveState().active===true,'live dropped after work command');
 assert(d.getElementById('ainvLiveTranscript').textContent.includes('scanner kholo'),'live transcript missing command');
 // Streamed reply audio + transcript, then barge-in interrupt.
 const pcm=Buffer.alloc(4800).toString('base64');
 sockets[0].onmessage({data:JSON.stringify({serverContent:{outputTranscription:{text:'Scanner khol diya hai.'},modelTurn:{parts:[{inlineData:{data:pcm,mimeType:'audio/pcm;rate=24000'}}]}}})});
 assert(d.getElementById('ainvLiveTranscript').textContent.includes('Scanner khol diya'),'output transcript missing');
 sockets[0].onmessage({data:JSON.stringify({serverContent:{interrupted:true}})});
 // Speaker tap stops live (single audio rule vice versa).
 T.speakNow('Live ke baad ye sunao.','speak-3');
 await sleep(150);
 assert(T.liveState().active===false,'speaker did not stop live');
 assert(trackStopped===true,'mic track not stopped');
 assert(d.getElementById('ainvLivePanel').style.display==='none','live panel not hidden after stop');
 assert(liveBtn.getAttribute('data-state')==='online','blink state not restored after live stop');
 // Tapping round icon again while live ends the session (toggle).
 liveBtn.click(); await sleep(120);
 assert(T.liveState().active===true,'live did not restart on icon tap');
 liveBtn.click(); await sleep(60);
 assert(T.liveState().active===false,'icon tap did not end live');
 assert(d.getElementById('ainvLivePanel').style.display==='none','panel not hidden after icon toggle end');
 // No key = offline, muted, no blink.
 d.getElementById('ainvKeyDel').click(); await sleep(30);
 assert(liveBtn.getAttribute('data-state')==='offline'&&liveBtn.classList.contains('ainvLiveOffline')&&!liveBtn.classList.contains('ainvLiveOnline'),'offline muted state missing: '+liveBtn.getAttribute('data-state'));
 console.log('voice single playback + live ok');
})().catch(e=>{console.error(e);process.exit(1);});
