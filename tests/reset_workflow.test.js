// AinV Ai password-reset workflow: file per brand, email draft, no password anywhere.
const fs=require('fs');let JSDOM;
try{({JSDOM}=require('jsdom'))}catch(e){try{({JSDOM}=require('/tmp/nvtest24/node_modules/jsdom'))}catch(e2){console.log('SKIP jsdom');process.exit(0)}}
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
function assert(c,m){if(!c)throw new Error(m);}
(async()=>{
 const dom=new JSDOM('<!DOCTYPE html><html><body><header><img class="brandLogo"></header><main></main><nav id="mainNav"></nav></body></html>',
  {url:'http://127.0.0.1/',runScripts:'dangerously',pretendToBeVisual:true,beforeParse(w){
    w.scrollTo=()=>{};w.fetch=()=>Promise.resolve({ok:true,json:async()=>({devices:[]})});
    w.speechSynthesis={cancel(){},getVoices:()=>[],speak(){}};
    w.SpeechSynthesisUtterance=function(t){this.text=t;};
    w.URL.createObjectURL=()=>'blob:mock';
    w.Audio=function(){this.play=()=>Promise.resolve();this.pause=()=>{};};
  }});
 const w=dom.window,d=w.document;
 w.eval(fs.readFileSync(__dirname+'/../assistant.js','utf8'));
 await sleep(250);
 const T=w.AinVAi._test;
 const base={model:'DS-2CD2143G2-I',serial:'DS2CD2143ABC123',ip:'192.168.1.64',site:'Test Site',label:true,supportEmail:'support@example.com'};
 for(const [brand,type,needle] of [
   ['Hikvision','Camera (IPC)','NOT the SADP/HiTools challenge XML'],
   ['Dahua','Camera (IPC)','ConfigTool Password Reset can export'],
   ['Dahua','NVR','local GUI Forgot Password'],
   ['UNV','NVR','Product Password Reset form'],
   ['Wisenet / Hanwha','Camera (IPC)','physical reset button'],
   ['CP Plus','NVR','Forgot Password flow']]){
   const f=T.resetFile(Object.assign({},base,{brand,type}));
   assert(f.name.endsWith('.xml')&&f.content.includes(brand)&&f.content.includes(base.serial),brand+' file');
   assert(f.content.includes(needle),brand+' honest note: '+f.content);
   assert(!/password\s*[:=]\s*\S+/i.test(f.content.replace('PasswordResetRequest','')),brand+' file has password value');
   const e=T.resetEmailDraft(Object.assign({},base,{brand,type}));
   assert(e.subject.includes(base.serial)&&e.body.includes('label')&&e.to==='support@example.com',brand+' draft');
   assert(!e.body.includes('••••'),'draft masked password leaked');
 }
 assert(T.resetBrandOf('hikvision nvr')==='Hikvision','brand hik');
 assert(T.resetBrandOf('dahua camera')==='Dahua','brand dahua');
 // chat command opens workflow card prefilled
 w.AinVAi.handle('is hikvision nvr ka password reset karo 192.168.1.64');
 await sleep(150);
 const log=d.getElementById('ainvLog');
 assert(log.textContent.includes('Password Reset'),'card missing');
 assert(log.textContent.includes('Request file banao')&&log.textContent.includes('Email draft dekho'),'card buttons');
 assert(log.textContent.includes('label ki photo'),'label photo field');
 const brandSel=log.querySelector('select');assert(brandSel&&brandSel.value==='Hikvision','brand prefill '+ (brandSel&&brandSel.value));
 const ipIn=[...log.querySelectorAll('input')].find(i=>i.value==='192.168.1.64');
 assert(ipIn,'ip prefill');
 console.log('reset_workflow.test.js PASS');
})().catch(e=>{console.error(e);process.exit(1);});
