// i18n: app words always English (Mussawar's rule); old Roman Urdu/Urdu choices never come back.
const fs=require('fs');let JSDOM;
try{({JSDOM}=require('jsdom'))}catch(e){try{({JSDOM}=require('/tmp/nvtest24/node_modules/jsdom'))}catch(e2){console.log('SKIP jsdom');process.exit(0)}}
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
function assert(c,m){if(!c)throw new Error(m);}
(async()=>{
 const dom=new JSDOM('<!DOCTYPE html><html><body><header><img class="brandLogo"></header><main><section id="home"><button>Saved Devices</button><button>Site Vault</button></section></main><nav id="mainNav"></nav></body></html>',
  {url:'http://127.0.0.1/',runScripts:'dangerously',pretendToBeVisual:true,beforeParse(w){
    w.scrollTo=()=>{};w.fetch=()=>Promise.resolve({ok:true,json:async()=>({devices:[]})});
    w.speechSynthesis={cancel(){},getVoices:()=>[],speak(){}};w.SpeechSynthesisUtterance=function(t){this.text=t;};
  }});
 const w=dom.window,d=w.document;
 w.eval(fs.readFileSync(__dirname+'/../assistant.js','utf8'));
 await sleep(250);
 const T=w.AinVAi._test;
 assert(T.getLang()==='en','default not English: '+T.getLang());
 assert(d.body.textContent.includes('Save Key'),'English Save Key missing');
 assert(!d.body.textContent.includes('Key save karo'),'Roman string leaked in English UI');
 assert(d.querySelector('[data-ainv-lang="en"]'),'English language button missing');
 assert(!d.querySelector('[data-ainv-lang="roman"]'),'Roman Urdu option must be gone');
 assert(!d.querySelector('[data-ainv-lang="ur"]'),'Urdu option must be gone');
 T.setLang('roman');await sleep(50);
 assert(T.getLang()==='en','language must stay English');
 assert(!d.body.textContent.includes('Key save karo'),'Roman string leaked');
 assert(w.localStorage.getItem('ainv_lang')==='en','lang must persist as English');
 T.setLang('ur');await sleep(50);
 assert(T.getLang()==='en'&&d.documentElement.dir==='ltr','Urdu must not apply');
 T.setLang('en');await sleep(50);
 assert(d.documentElement.dir==='ltr'&&d.body.textContent.includes('Saved Devices'),'back to English failed');
 assert(T.detectLang('laptop slow hai')==='en-US','TTS lang en');
 console.log('I18N OK');
})().catch(e=>{console.error(e);process.exit(1);});
