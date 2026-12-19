const fs=require('fs'),assert=require('assert'),vm=require('vm');
const src=fs.readFileSync('assistant.js','utf8');
// minimal DOM stubs
const els={};
function mkEl(){return {style:{},classList:{add(){},remove(){},toggle(){}},setAttribute(){},getAttribute(){return null},addEventListener(){},querySelectorAll(){return[]},querySelector(){return null},appendChild(){},insertBefore(){},closest(){return null},textContent:'',innerHTML:'',value:''};}
const entries=[
 {site:'BCG Sharjah Camp',deviceType:'Camera',username:'-',password:'-'},
 {site:'BCG Camp',deviceType:'Access Control',username:'',password:''},
 {site:'AG Cars Bike Workshop',deviceType:'Main',username:'admin',password:'x1'},
 {site:'AG Cars Corporate Office',deviceType:'Main',username:'admin',password:'x2'},
 {site:'AG Foods Poultry Farm - RAK',deviceType:'Camera',username:'admin',password:'x3'},
 {site:'AG Mankhool 262',deviceType:'Access Control',username:'bosch',password:'x4'},
 {site:'Dar Al Buteen 1',deviceType:'Camera',user:'admin',pass:'dummy-pass'},
];
for(let i=0;i<30;i++)entries.push({site:'Site '+i+' Karachi Camp',deviceType:'Camera',username:'admin',password:'p'+i});
const sandbox={console,setTimeout,clearTimeout,setInterval,clearInterval,Promise,JSON,Math,Date,RegExp,String,Number,Array,Object,fetch:()=>Promise.reject(new Error('offline')),navigator:{},location:{protocol:'https:'},localStorage:{getItem:()=>null,setItem(){},removeItem(){}}};
sandbox.window=sandbox;sandbox.self=sandbox;
sandbox.document={getElementById:id=>els[id]||(els[id]=mkEl()),querySelectorAll:()=>[],querySelector:()=>null,createElement:()=>mkEl(),addEventListener(){},readyState:'complete',body:mkEl(),documentElement:mkEl()};
sandbox.NetvoraVaultUI={_state:{pin:'1',entries},renderEntries(){}};
vm.createContext(sandbox);vm.runInContext(src,sandbox);
const T=sandbox.AinVAi._test;
// query parsing strips command words
assert.strictEqual(T.extractVaultQuery('bcg sharjah k pasword kar'),'bcg sharjah');
assert.strictEqual(T.extractVaultQuery('bcg sharjah camp password btao'),'bcg sharjah camp');
// exact site direct, no irrelevant AG entries
let ans=T.vaultLookup('bcg sharjah camp password btao');
assert.ok(ans.includes('BCG Sharjah Camp'),ans);
assert.ok(!ans.includes('AG Cars'),ans);
assert.ok(ans.includes('No username/password is saved in this entry'),ans);
assert.ok(!ans.includes('Copy Password'),ans);
assert.ok(!ans.includes('Username: <b>-'),ans);
// garbled query still relevant only, max 8
let m=T.vaultMatches('bcg sharjah','bcg sharjah k pasword kar');
assert.ok(m.length>=1&&m.length<=8,m.length);
assert.ok(m.every(e=>/bcg|sharjah/i.test(e.site)),JSON.stringify(m.map(e=>e.site)));
// alias user/pass fields show
ans=T.vaultLookup('dar al buteen password batao');
assert.ok(ans.includes('admin')&&ans.includes('Copy Password'),ans);
assert.strictEqual(T.entryPass({pwd:'abc'}),'abc');
assert.strictEqual(T.entryUser({login:'root'}),'root');
assert.strictEqual(T.entryPass({password:'-'}),'');
// greeting: no salam unless user said salam
T.ctx.lastUserText='Kia hal hai';
assert.ok(!/walaikum/i.test(T.cleanFinalText('Walaikum Assalam! Main theek hun.')));
T.ctx.lastUserText='Assalamu alaikum';
assert.ok(/walaikum/i.test(T.cleanFinalText('Walaikum Assalam! Main theek hun.')));
// scanner mobile cards present in all copies
for(const f of ['scanner_table.js','net_tools.py','android/app/src/main/java/com/netvora/app/ExtraFeatures.java']){
  const t=fs.readFileSync(f,'utf8');assert.ok(t.includes('nvScanCard'),f);
}
for(const f of ['assistant.js','net_tools.py','android/app/src/main/java/com/netvora/app/AssistantFeatures.java']){
  const t=fs.readFileSync(f,'utf8');assert.ok(t.includes('No username/password is saved in this entry'),f);assert.ok(t.includes('GREETING RULE SAKHT'),f);
}
console.log('v29_fixes PASS');
// answer pipeline intents (ulty-seedhe cases)
assert.strictEqual(T.classifyIntent('bcg sharjah camp password btao'),'site-password');
assert.strictEqual(T.classifyIntent('un men se camera kitne hen'),'device-count');
assert.strictEqual(T.classifyIntent('total saved device btao'),'device-count');
assert.strictEqual(T.classifyIntent('kia hal hai'),'greeting');
assert.strictEqual(T.classifyIntent('assalamu alaikum'),'greeting-salam');
let bt=T.savedBreakdownText([{type:'Camera',brand:'Hikvision'},{type:'Camera',brand:'Dahua'},{type:'NVR',brand:'Hikvision'}]);
assert.ok(/3/.test(bt)&&/Camera 2/.test(bt),bt);
let nf=T.vaultLookup('bcg xyz password btao');
assert.ok(nf.includes('was not found')&&nf.includes('Nearby names'),nf);
console.log('pipeline PASS');
