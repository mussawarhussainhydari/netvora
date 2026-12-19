const fs=require('fs'),assert=require('assert');
const s=fs.readFileSync(__dirname+'/../assistant.js','utf8');
// extract fcParseAction and test it standalone (mocked model replies)
const m=s.match(/function fcParseAction\(text\)\{[\s\S]*?\n\}/);
assert(m,'fcParseAction missing');
eval(m[0]);
assert.deepStrictEqual(fcParseAction('{"action":"click","x":10,"y":20}'),
  {action:'click',x:10,y:20});
assert.strictEqual(fcParseAction('koi json nahi'),null);
assert.strictEqual(fcParseAction('{broken'),null);
// panel, STOP, confirm, loop cap, phone honesty, no-key honesty
for(const n of ['id="fcStop"','id="fcStart"','fcConfirm','maxSteps:15',
  'sirf laptop (Windows) par hai','Gemini API key dalo',
  'Password kabhi type mat karo','Mouse tum hilao ge to control tumhara'])
  assert(s.includes(n),'missing: '+n);
console.log('full_control.test.js PASS');
