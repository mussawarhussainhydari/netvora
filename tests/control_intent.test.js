const fs=require('fs'),assert=require('assert');
const s=fs.readFileSync(__dirname+'/../assistant.js','utf8');
// extract norm + parseControlTask standalone
for(const fn of ['norm','extractTypedText','parseControlTask']){
  const m=s.match(new RegExp('function '+fn+'\\([\\s\\S]*?\\n\\}'));
  assert(m,fn+' missing'); eval(m[0]);
}
// Exact bug sentences from Mussawar's laptop (2026-12-20)
let a=parseControlTask(norm('Notepad kholo aur usme ye likho: AinV Ai test OK'),
  'Notepad kholo aur usme ye likho: AinV Ai test OK');
assert(a&&a.kind==='steps','notepad+type must be control steps');
assert.strictEqual(a.steps[0].action,'open_app');
assert.strictEqual(a.steps[0].app,'Notepad');
const typeStep=a.steps.find(x=>x.action==='type');
assert(typeStep,'type step missing');
assert.strictEqual(typeStep.text,'AinV Ai test OK');
assert(a.steps.some(x=>x.action==='key'&&x.keys==='ctrl+n'),'new Notepad tab step missing');
// Exact sentence Sana used on Mussawar's laptop 2026-12-20 (.38 typed wrong text)
let a2=parseControlTask(norm('Notepad kholo aur usme ye likho: AinV Ai test OK. Phir mujhe batao ho gaya.'),
  'Notepad kholo aur usme ye likho: AinV Ai test OK. Phir mujhe batao ho gaya.');
assert.strictEqual(a2.steps.find(x=>x.action==='type').text,'AinV Ai test OK');
// Exact file sentence (.38 created an empty file: no colon after likho)
let b2=parseControlTask(norm('Desktop par ek text file banao jiska naam test.txt ho aur usme likho AinV Ai test OK'),
  'Desktop par ek text file banao jiska naam test.txt ho aur usme likho AinV Ai test OK');
assert(b2&&b2.kind==='file'&&b2.target==='Desktop/test.txt');
assert.strictEqual(b2.content,'AinV Ai test OK');
// Quotes + likho X without colon
assert.strictEqual(extractTypedText('usme likho "Salam Mussawar"'),'Salam Mussawar');
assert.strictEqual(extractTypedText('likho Hello World'),'Hello World');

let b=parseControlTask(norm('Laptop control use karo. Desktop par ek text file banao test.txt'),
  'Laptop control use karo. Desktop par ek text file banao test.txt');
assert(b&&b.kind==='file'&&b.action==='write_file','desktop file must be control file');
assert.strictEqual(b.target,'Desktop/test.txt');

// More device actions
assert.strictEqual(parseControlTask('chrome kholo','Chrome kholo').steps[0].app,'Chrome');
assert.strictEqual(parseControlTask('open notepad','open Notepad').steps[0].app,'Notepad');
assert.strictEqual(parseControlTask('likho salam','likho: Salam').steps[0].text,'Salam');
assert.strictEqual(parseControlTask('click karo save button par','Save button par click karo').kind,'panel');
let f=parseControlTask('notes.txt file banao aur usme likho hello','notes.txt file banao aur usme likho: Hello');
assert(f&&f.content==='Hello','file content parsed');

// Normal questions stay chat (null), never control
for(const q of ['camera offline kyun hota hai','Notepad kaise kholoon batao',
  'bandwidth kitni chahiye 10 camera ke liye','al ghurair ka password batao',
  'site vault ki sites ke site portal bana do','kia hal hai'])
  assert.strictEqual(parseControlTask(norm(q),q),null,'chat question routed to control: '+q);

// Gemini prompt must never claim no system access
assert(s.includes('Kabhi mat kaho ke system access nahi hai'),'prompt rule missing');
assert(s.includes('parseControlTask:parseControlTask'),'test export missing');
console.log('control_intent.test.js PASS');
// v1.5.12.43: key step failure must not stop typing
assert(s.includes("step.action==='key'")&&s.includes('continuing with the next step'),'key-error continue missing');
