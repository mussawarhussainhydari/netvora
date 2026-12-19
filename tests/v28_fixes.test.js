const fs=require('fs'),assert=require('assert');
const s=fs.readFileSync(__dirname+'/../assistant.js','utf8');
function esc(v){return String(v==null?'':v).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');}
var CTX={history:[]};
// 16 simulated mixed saved devices
const DEV=[];
for(let i=0;i<9;i++)DEV.push({ip:'192.168.1.'+(101+i),name:'Cam '+(i+1),type:'Camera',brand:i<5?'Hikvision':'Dahua',model:'DS-2CD'+i,status:i<7?'Online':'Offline'});
for(let i=0;i<3;i++)DEV.push({ip:'192.168.1.'+(200+i),name:'NVR '+(i+1),type:'NVR',brand:'Hikvision',model:'DS-7732',status:'Online'});
DEV.push({ip:'192.168.1.210',name:'DVR 1',type:'DVR',brand:'Dahua',status:'Offline'});
DEV.push({ip:'192.168.1.220',name:'ZK Gate',type:'ZK',brand:'ZKTeco',status:'Online'});
DEV.push({ip:'192.168.1.1',name:'Router',type:'Router/Switch',brand:'TP-Link',status:'Online'});
DEV.push({ip:'192.168.1.50',name:'Unknown thing',type:'Device',status:''});
assert.strictEqual(DEV.length,16);
function savedDevices(){return Promise.resolve(DEV);}
const seg=s.slice(s.indexOf('function deviceKind'),s.indexOf('function searchSaved'));
eval(seg);
const b=savedBreakdown(DEV);
assert.strictEqual(b.total,16);assert.strictEqual(b.kinds.Camera,9);
assert.strictEqual(b.kinds.NVR,3);assert.strictEqual(b.kinds.DVR,1);
assert.strictEqual(b.brands.Hikvision,8);assert.strictEqual(b.online,12);assert.strictEqual(b.offline,3);
(async()=>{
  const a1=await savedAnswer('total saved device btao');
  assert(a1.includes('Total saved device <b>16</b>'),a1);
  assert(!a1.includes('"batao" nahi mila'));
  const a2=await savedAnswer('un men se camera kitne hen');
  assert(a2.includes('Camera <b>9</b>')&&a2.includes('192.168.1.101'),a2);
  // Gemini mock: 503 then fallback success; 429 chain; all-503 message; all-429 message
  const askSeg=s.slice(s.indexOf('function geminiWait'),s.indexOf('/* Voice note samajhna'));
  let plan=[],calls=[];
  function geminiKey(){return 'test';}
  function geminiModel(){return 'gemini-3.5-flash-lite';}
  function norm(t){return String(t).toLowerCase();}
  function cleanFinalText(t){return t;}
  function offlineContext(){return Promise.resolve('ctx');}
  function geminiCall(model){calls.push(model);const st=plan.shift();
    return Promise.resolve({status:st,json:st===200?{candidates:[{content:{parts:[{text:'Jawab mil gaya, kar dungi.'}]}}]}:{}});}
  eval(askSeg);GEMINI_GAP_MS=0;
  plan=[503,503,200];calls=[];
  let r=await askGemini('sawal');
  assert(r.includes('Jawab mil gaya'),r);assert.strictEqual(calls[2],'gemini-3.8-flash');
  plan=[429,200];calls=[];
  r=await askGemini('sawal');assert(r.includes('Jawab'),r);
  plan=[503,503,503,503,503,503,503,503];r=await askGemini('sawal');
  assert(r.includes('server is waqt busy')&&!r.includes('limit khatam ho gayi'),r);
  plan=[429,429,429];r=await askGemini('sawal');
  assert(r.includes('Free limit'),r);
  // intent + feminine + whatsapp strings
  for(const n of ['savedCountIntent','main kar dungi, main samajh gayi, main sakti hun',
    'ready message likh dungi','gemini-3.6-flash','Filters bana diye hain'])
    assert(s.includes(n),'missing '+n);
  assert(!s.includes('jawab nahi de sakta'));
  // burst: 5 sawal ek saath - queue se ek ek karke, gap ke saath
  GEMINI_GAP_MS=80;GEMINI_LAST=0;
  let active=0,maxActive=0,starts=[];
  geminiCall=function(model){active++;maxActive=Math.max(maxActive,active);starts.push(Date.now());
    return new Promise(res=>setTimeout(()=>{active--;res({status:200,json:{candidates:[{content:{parts:[{text:'ok'}]}}]}});},30));};
  const rs=await Promise.all([askGemini('a'),askGemini('b'),askGemini('c'),askGemini('d'),askGemini('e')]);
  assert(rs.every(x=>x.includes('ok')));
  assert.strictEqual(maxActive,1,'burst mein parallel calls hue');
  for(let i=1;i<starts.length;i++)assert(starts[i]-starts[i-1]>=60,'gap kam hai: '+(starts[i]-starts[i-1]));
  console.log('v28_fixes.test.js PASS (burst queue ok)');
})().catch(e=>{console.error(e);process.exit(1);});
// burst scenario appended check (strings)
