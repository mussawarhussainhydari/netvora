// Thinking status: no chat bubble, never spoken; typing dots only.
const fs=require('fs');let JSDOM;
try{({JSDOM}=require('jsdom'))}catch(e){try{({JSDOM}=require('/tmp/nvtest24/node_modules/jsdom'))}catch(e2){console.log('SKIP jsdom');process.exit(0)}}
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
function assert(c,m){if(!c)throw new Error(m);}
(async()=>{
 const spoken=[];
 const dom=new JSDOM('<!DOCTYPE html><html><body><main><section id="home"></section></main></body></html>',
  {url:'http://127.0.0.1/',runScripts:'dangerously',pretendToBeVisual:true,beforeParse(w){
    w.scrollTo=()=>{};
    w.fetch=(url)=>{ if(String(url).includes('generativelanguage')) return new Promise(res=>setTimeout(()=>res({status:200,json:async()=>({candidates:[{content:{parts:[{thought:true,text:'thinking secret trace'},{text:'**Final jawab** hai.'}]}}]})}),60));
      return Promise.resolve({ok:true,json:async()=>({devices:[]})}); };
    w.speechSynthesis={cancel(){},getVoices:()=>[],speak(u){spoken.push(u.text);}};
    w.SpeechSynthesisUtterance=function(t){this.text=t;};
    w.Audio=function(){this.play=()=>Promise.resolve();this.pause=()=>{};};
  }});
 const w=dom.window,d=w.document;
 w.localStorage.setItem('ainv_voice_name','phone-ur');
 w.eval(fs.readFileSync(__dirname+'/../assistant.js','utf8'));
 await sleep(250);
 const T=w.AinVAi._test;
 w.localStorage.setItem('ainv_gemini_key','test-key');
 assert(T.spokenText('Online soch rahi hun... **Asal jawab**')==='Asal jawab','spokenText status/markdown strip failed');
 assert(T.isInterim('Thinking online...'),'isInterim thinking');
 T.handleVoiceNote('blob:mock',3,'aj ka mosam kaisa hai','','');
 await sleep(20);
 const typing=d.getElementById('ainvTyping');
 assert(typing&&typing.style.display==='flex','typing dots not shown during thinking');
 let logText=d.getElementById('ainvLog').textContent;
 assert(!/soch rahi|Thinking/i.test(logText),'thinking bubble in chat: '+logText);
 await sleep(250);
 logText=d.getElementById('ainvLog').textContent;
 assert(!logText.includes('Final jawab'),'voice answer also written (double answer)');
 assert(!logText.includes('thinking secret')&&!/soch rahi/i.test(logText),'thought leaked to chat');
 assert(typing.style.display==='none','typing dots not removed');
 assert(spoken.length>=1,'voice reply not spoken');
 const last=spoken[spoken.length-1];
 assert(last.includes('Final jawab')&&!/thinking|soch rahi|\*\*/i.test(last),'voice spoke thinking/markdown: '+last);
 // second reply in same voice turn must also be voice, not typed-only
 const before=d.querySelectorAll('.ainvVoiceNote').length;
 w.AinVAi.handle('10 camera 4MP bandwidth',{voice:true});
 await sleep(150);
 assert(d.querySelectorAll('.ainvVoiceNote').length>before,'second voice reply missing (typed only)');
 assert(d.getElementById('ainvVoiceOn')&&d.getElementById('ainvVoiceName'),'voice settings missing');
 console.log('THINKING FIX OK spoken=',JSON.stringify(spoken));
})().catch(e=>{console.error(e);process.exit(1);});
