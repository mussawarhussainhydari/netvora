const fs=require('fs');let JSDOM;
try{({JSDOM}=require('jsdom'))}catch(e){try{({JSDOM}=require('/tmp/nvtest24/node_modules/jsdom'))}catch(e2){console.log('SKIP jsdom');process.exit(0)}}
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
function assert(c,m){if(!c)throw new Error(m);}
(async()=>{
 const dom=new JSDOM('<!DOCTYPE html><html><body><header><img class="brandLogo"></header><main><section id="home"><button>Saved Devices</button></section></main><nav id="mainNav"></nav></body></html>',
  {url:'http://127.0.0.1/',runScripts:'dangerously',pretendToBeVisual:true,beforeParse(w){
    w.scrollTo=()=>{};w.fetch=()=>Promise.resolve({ok:true,json:async()=>({devices:[]})});
    w.speechSynthesis={cancel(){},getVoices:()=>[],speak(){}};w.SpeechSynthesisUtterance=function(t){this.text=t;};
  }});
 const w=dom.window,d=w.document;
 w.eval(fs.readFileSync(__dirname+'/../assistant.js','utf8'));
 await sleep(250);
 const page=d.getElementById('settingsTab');
 assert(page,'settings page missing');
 const txt=page.textContent;
 for(const n of ['Settings','Language','Appearance','Color / Theme','Font color','Accent color','Background','Background pattern','Preview','Dark Black','Display','Font size','Voice','AinV Ai','Check Update','Save Key'])
   assert(txt.includes(n),'missing '+n);
 assert(!txt.includes('Ai Settings'),'Ai Settings still present');
 assert(d.querySelectorAll('[data-ainv-lang="en"]').length===1,'duplicate language');
 assert(d.querySelector('[data-tab="settingsTab"]'),'sidebar/nav Settings missing');
 d.querySelector('[data-ainv-theme="navy"]').click();
 assert(w.localStorage.getItem('ainv_theme')==='navy','theme not persisted');
 assert(d.documentElement.getAttribute('data-ainv-theme')==='navy','theme not applied');
 assert(d.getElementById('ainvThemeStyle').textContent.includes('#1677ff'),'theme css missing');
 d.querySelector('[data-ainv-font="large"]').click();
 assert(w.localStorage.getItem('ainv_font')==='large','font not persisted');
 assert(d.getElementById('ainvThemeStyle').textContent.includes('zoom:1.12'),'font zoom missing');
 d.querySelector('[data-ainv-mode="dark"]').click();
 assert(w.localStorage.getItem('ainv_mode')==='dark','mode not persisted');
 assert(d.documentElement.getAttribute('data-ainv-mode')==='dark','dark not applied');
 assert(!d.querySelector('[data-ainv-lang="roman"]'),'Roman Urdu option must be gone');
 d.querySelector('[data-ainv-lang="en"]').click();await sleep(50);
 assert(w.localStorage.getItem('ainv_lang')==='en','lang must stay English');
 // appearance: font color, accent, bg, pattern, black/light themes, contrast guard
 d.querySelector('[data-ainv-theme="black"]').click();
 assert(w.localStorage.getItem('ainv_theme')==='black','black theme not persisted');
 assert(w.localStorage.getItem('ainv_mode')==='dark','black theme should set dark mode');
 d.querySelector('[data-ainv-theme="light"]').click();
 assert(w.localStorage.getItem('ainv_mode')==='light','light theme should set light mode');
 d.querySelector('[data-ainv-fontcolor="#d4a017"]').click();
 assert(w.localStorage.getItem('ainv_fontcolor')==='#d4a017','font color not persisted');
 assert(d.getElementById('ainvThemeStyle').textContent.includes('color:#d4a017'),'font color css missing');
 const fc=d.getElementById('ainvFontColorCustom');fc.value='#123456';fc.dispatchEvent(new w.Event('input'));
 assert(w.localStorage.getItem('ainv_fontcolor')==='#123456','custom font color not persisted');
 d.querySelector('[data-ainv-accent="#dc2626"]').click();
 assert(w.localStorage.getItem('ainv_accent')==='#dc2626','accent not persisted');
 assert(d.getElementById('ainvThemeStyle').textContent.includes('#dc2626'),'accent css missing');
 const bgc=d.getElementById('ainvBgCustom');bgc.value='#101010';bgc.dispatchEvent(new w.Event('input'));
 assert(w.localStorage.getItem('ainv_bgcolor')==='#101010','bg color not persisted');
 const pat=d.getElementById('ainvPattern');pat.checked=false;pat.dispatchEvent(new w.Event('change'));
 assert(w.localStorage.getItem('ainv_pattern')==='off','pattern off not persisted');
 assert(d.getElementById('ainvThemeStyle').textContent.includes('background-image:none'),'pattern css missing');
 // unreadable combo: dark font on dark bg -> warning shows
 w.AinVAi._test.setDisplay('ainv_fontcolor','#111111');
 assert(d.getElementById('ainvContrastWarn').style.display==='block','contrast warning missing');
 assert(w.AinVAi._test.contrastRatio('#ffffff','#000000')>20,'contrast ratio wrong');
 assert(d.getElementById('ainvPreview'),'preview missing');
 d.getElementById('ainvAppearanceReset').click();
 assert(!w.localStorage.getItem('ainv_fontcolor'),'reset did not clear font color');
 assert(d.documentElement.getAttribute('data-ainv-theme')==='emerald','reset theme not emerald');
 console.log('APP SETTINGS JS OK');
})().catch(e=>{console.error(e);process.exit(1);});
