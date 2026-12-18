// v1.5.12.26: Live Blob setupComplete, close-reason surfacing, scanner identify.
const fs=require('fs');let JSDOM;
try{({JSDOM}=require('jsdom'))}catch(e){try{({JSDOM}=require('/tmp/nvtest24/node_modules/jsdom'))}catch(e2){console.log('SKIP jsdom');process.exit(0)}}
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
function assert(c,m){if(!c)throw new Error(m);}
// Scanner simulated devices (pure API, no DOM needed)
const api=require('../scanner_table.js');
let rows=api.mergeDevices([[
 {ip:'192.168.1.30',mac:'F8:4D:FC:36:BE:80',ports:[80,554,8000],type:'Camera/NVR'},
 {ip:'192.168.1.22',mac:'94:E1:AC:52:18:BB',ports:[80,554,8000],type:'Camera/NVR'},
 {ip:'192.168.1.64',mac:'94:E1:AC:00:00:01',ports:[80,554,8000],type:'Camera/NVR'},
 {ip:'192.168.1.99',mac:'00:11:22:33:44:55',ports:[80],type:''},
 {ip:'192.168.1.70',mac:'3C:EF:8C:11:22:33',ports:[80,554,37777],type:'Camera/NVR',model:'DH-IPC-HFW2431S-S-S2',serial:'7K0A1B2C3D4E5F6'},
 {ip:'192.168.1.71',mac:'6C:F1:7E:11:22:33',ports:[80,554],type:'Camera/NVR',model:'IPC2322LB-ADZK-G',serial:'210235C0NRC123456789'},
],[
 {ip:'192.168.1.30',source:'SADP',model:'DS-2CD2143G2-I',serial:'DS-2CD2143G2-I20240101AAWR1234567',mac:'F8:4D:FC:36:BE:80',brand:'Hikvision'},
 {ip:'192.168.1.64',source:'SADP',model:'DS-7632NI-K2',serial:'DS-7632NI-K220240101AAWR7654321',mac:'94:E1:AC:00:00:01',brand:'Hikvision'},
]]);
let byIp={};rows.forEach(r=>byIp[r.ip]=r);
assert(byIp['192.168.1.30'].brand==='Hikvision'&&byIp['192.168.1.30'].type==='Camera (IPC)'&&byIp['192.168.1.30'].model.includes('DS-2CD'),'hik IPC row wrong '+JSON.stringify(byIp['192.168.1.30']));
assert(byIp['192.168.1.22'].brand==='Hikvision','94:E1:AC must be Hikvision, got '+byIp['192.168.1.22'].brand);
assert(byIp['192.168.1.22'].type==='Unknown type (Camera/NVR?)','unknown category must be plain, got '+byIp['192.168.1.22'].type);
assert(byIp['192.168.1.64'].brand==='Hikvision'&&byIp['192.168.1.64'].type==='NVR','hik NVR row wrong '+JSON.stringify(byIp['192.168.1.64']));
assert(byIp['192.168.1.99'].brand==='Other','unknown brand wrong');
assert(byIp['192.168.1.70'].brand==='Dahua'&&byIp['192.168.1.70'].model==='DH-IPC-HFW2431S-S-S2','dahua model must show as-is '+JSON.stringify(byIp['192.168.1.70']));
assert(byIp['192.168.1.71'].brand==='UNV'&&byIp['192.168.1.71'].model==='IPC2322LB-ADZK-G','unv model must show as-is '+JSON.stringify(byIp['192.168.1.71']));
console.log('scanner identify ok');
(async()=>{
 const sockets=[];
 const dom=new JSDOM('<!DOCTYPE html><html><body><header><img class="brandLogo"></header><main><section id="home"></section><section id="scanTab"></section></main><nav id="mainNav"></nav></body></html>',
  {url:'http://127.0.0.1/',runScripts:'dangerously',pretendToBeVisual:true,beforeParse(w){
    w.scrollTo=()=>{};w.fetch=()=>Promise.resolve({ok:true,json:async()=>({candidates:[]})});
    w.speechSynthesis={cancel(){},getVoices:()=>[],speak(){}};
    w.SpeechSynthesisUtterance=function(t){this.text=t;};
    w.URL.createObjectURL=()=>'blob:mock';
    w.Audio=function(){this.play=()=>Promise.resolve();this.pause=()=>{};};
    w.WebSocket=function(url){this.url=url;this.readyState=0;this.sent=[];sockets.push(this);
      setTimeout(()=>{this.readyState=1;if(this.onopen)this.onopen();},10);};
    w.WebSocket.prototype.send=function(m){this.sent.push(m);};
    w.WebSocket.prototype.close=function(){this.readyState=3;};
    Object.defineProperty(w.navigator,'mediaDevices',{value:{getUserMedia:()=>Promise.resolve({getTracks:()=>[ {stop(){}} ]})}});
    w.AudioContext=function(){this.sampleRate=48000;this.currentTime=0;this.destination={};
      this.createMediaStreamSource=()=>({connect(){},disconnect(){}});
      this.createScriptProcessor=()=>({connect(){},disconnect(){}});
      this.createBuffer=(c,n,r)=>({duration:n/r,getChannelData:()=>new Float32Array(n)});
      this.createBufferSource=()=>({connect(){},start(){},stop(){}});
      this.close=()=>Promise.resolve();};
  }});
 const w=dom.window,d=w.document;
 w.localStorage.setItem('ainv_gemini_key','test-key-not-real');
 w.eval(fs.readFileSync(__dirname+'/../assistant.js','utf8'));
 await sleep(250);
 const T=w.AinVAi._test;
 d.getElementById('ainvLiveBtn').click();await sleep(120);
 assert(sockets.length===1,'socket not opened');
 assert(JSON.parse(sockets[0].sent[0]).setup.model==='models/gemini-live-1','primary model not gemini-live-1');
 // Server sends Blob frame (WebView) — setupComplete must still land.
 sockets[0].onmessage({data:new w.Blob([JSON.stringify({setupComplete:{}})],{type:'application/json'})});
 await sleep(60);
 assert(T.liveState().setupDone===true,'Blob setupComplete dropped (stuck connecting bug)');
 assert(d.getElementById('ainvLiveStatus').textContent.includes('connected'),'connected status missing');
 d.getElementById('ainvLiveEnd').click();await sleep(40);
 // Close with real reason on both models -> one bubble with reason, not stuck.
 d.getElementById('ainvLiveBtn').click();await sleep(120);
 assert(sockets.length===2,'second session socket missing');
 sockets[1].onclose({code:1008,reason:'API key not valid. Please pass a valid API key.'});
 await sleep(120);
 assert(sockets.length===3,'fallback socket not tried');
 assert(JSON.parse(sockets[2].sent[0]).setup.model==='models/gemini-4-live','fallback model wrong');
 sockets[2].onclose({code:1008,reason:'API key not valid. Please pass a valid API key.'});
 await sleep(60);
 const errs=d.querySelectorAll('.ainvLiveError');
 assert(errs.length===1,'expected one error bubble, got '+errs.length);
 assert(errs[0].textContent.includes('1008')&&errs[0].textContent.includes('API key not valid'),'real server reason not shown: '+errs[0].textContent);
 assert(T.liveState().active===false,'live still active after failure');
 console.log('live connect fix ok');
})().catch(e=>{console.error(e);process.exit(1);});
