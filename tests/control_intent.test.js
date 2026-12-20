const fs=require('fs'),assert=require('assert');
const s=fs.readFileSync(__dirname+'/../assistant.js','utf8');
// extract norm + parseControlTask standalone
for(const fn of ['norm','parseControlTask']){
  const m=s.match(new RegExp('function '+fn+'\\([\\s\\S]*?\\n\\}'));
  assert(m,fn+' missing'); eval(m[0]);
}
// Exact bug sentences from Mussawar's laptop (2026-12-20)
let a=parseControlTask(norm('Notepad kholo aur usme ye likho: AinV Ai test OK'),
  'Notepad kholo aur usme ye likho: AinV Ai test OK');
assert(a&&a.kind==='steps','notepad+type must be control steps');
assert.strictEqual(a.steps[0].action,'open_app');
assert.strictEqual(a.steps[0].app,'Notepad');
assert.strictEqual(a.steps[2].action,'type');
assert.strictEqual(a.steps[2].text,'AinV Ai test OK');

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
