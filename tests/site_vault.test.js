/* Synthetic dummy data only. Run: node --test tests/site_vault.test.js */
const test = require('node:test');
const assert = require('node:assert');
const vault = require('../site_vault.js');

const whatsapp = [
  '15/12/2026, 8:01 am - Messages and calls are end-to-end encrypted. No one outside of this chat can read them.',
  '15/12/2026, 8:02 am - Ali: Assalamualaikum, aaj site par kab jana hai?',
  '15/12/2026, 8:03 am - Mussawar: 10 baje, camera bhi check karna hai',
  '15/12/2026, 8:04 am - Ali: Alpha Warehouse',
  'Location: Jebel Ali',
  'NVR IP: 192.168.1.200',
  'Username: admin',
  'Password: DummyPass1',
  '15/12/2026, 8:05 am - Ali: lunch kar liya?',
  '15/12/2026, 8:06 am - Mussawar: Site: Beta Villa',
  'Camera IP: 192.168.1.64 User: admin Pass: DummyPass2',
  'Router IP: 192.168.1.1 Username: admin Password: DummyPass3',
  '15/12/2026, 8:07 am - Ali: theek hai bhai, kal milte hain',
  '15/12/2026, 8:08 am - Mussawar: Site: Alpha Warehouse',
  'NVR IP: 192.168.1.200',
  'Username: admin',
  'Password: DummyPass1'
].join('\n');

test('WhatsApp export: filters unrelated chat, ignores headers, dedupes', () => {
  const entries = vault.parseText(whatsapp);
  assert.strictEqual(entries.length, 3, JSON.stringify(entries, null, 2));
  assert.strictEqual(entries[0].site, 'Alpha Warehouse');
  assert.strictEqual(entries[0].location, 'Jebel Ali');
  assert.strictEqual(entries[0].ip, '192.168.1.200');
  assert.strictEqual(entries[0].username, 'admin');
  assert.strictEqual(entries[0].password, 'DummyPass1');
  assert.strictEqual(entries[1].site, 'Beta Villa');
  assert.strictEqual(entries[1].ip, '192.168.1.64');
  assert.strictEqual(entries[2].deviceType, 'Router/Wi-Fi');
  assert.ok(!JSON.stringify(entries).includes('lunch'));
  assert.ok(!JSON.stringify(entries).includes('Assalamualaikum'));
});

test('bulk paste blocks', () => {
  const entries = vault.parseText([
    'Gamma Shop',
    'IP: 10.0.0.50',
    'User: operator',
    'Password: DummyPass4',
    '',
    'Kal meeting hai, camera wala kaam baad mein hoga'
  ].join('\n'));
  assert.strictEqual(entries.length, 1);
  assert.strictEqual(entries[0].site, 'Gamma Shop');
  assert.strictEqual(entries[0].username, 'operator');
});

test('CSV template columns, quoted cells, example row skipped', () => {
  const csv = [
    'Site Name,Location,Device Type,Device Name,IP Address,Username,Password,Notes',
    'EXAMPLE SITE - delete this row,Dubai,NVR,Main NVR,192.168.1.200,admin,****,Example only',
    '"Delta, Warehouse",Al Quoz,NVR,Main NVR,192.168.2.200,admin,DummyPass5,"Gate, office"'
  ].join('\n');
  const entries = vault.parseCsv(csv);
  assert.strictEqual(entries.length, 1);
  assert.strictEqual(entries[0].site, 'Delta, Warehouse');
  assert.strictEqual(entries[0].notes, 'Gate, office');
});

test('vault encryption round trip, no plaintext, wrong PIN fails', async () => {
  const data = { entries: [{ site: 'Alpha', ip: '192.168.1.200', username: 'admin', password: 'DummyPass1' }] };
  const env = await vault.encryptJson('123456', data, 'netvora-vault');
  assert.ok(!JSON.stringify(env).includes('DummyPass1'));
  assert.ok(!JSON.stringify(env).includes('123456'));
  assert.deepStrictEqual(await vault.decryptJson('123456', env), data);
  await assert.rejects(() => vault.decryptJson('999999', env), /PIN ghalat/);
  const env2 = await vault.encryptJson('123456', data, 'netvora-vault');
  assert.notStrictEqual(env.salt, env2.salt);
  assert.notStrictEqual(env.iv, env2.iv);
  assert.notStrictEqual(env.data, env2.data);
});

test('share file round trip with separate PIN', async () => {
  const data = { entries: [{ site: 'Beta Villa', ip: '192.168.1.64', username: 'admin', password: 'DummyPass2' }] };
  const env = await vault.encryptJson('654321', data, 'netvora-share');
  assert.strictEqual(env.format, 'netvora-share');
  assert.ok(!JSON.stringify(env).includes('DummyPass2'));
  assert.deepStrictEqual(await vault.decryptJson('654321', env), data);
  await assert.rejects(() => vault.decryptJson('123456', env), /PIN ghalat/);
});

test('search fields are present on parsed entries', () => {
  const entries = vault.parseText(whatsapp);
  const q = 'beta';
  const found = entries.filter(e => [e.site, e.location, e.deviceType, e.deviceName, e.ip, e.username]
    .join(' ').toLowerCase().includes(q));
  assert.strictEqual(found.length, 2);
  assert.ok(entries.some(e => e.ip === '192.168.1.64'));
});

test('WhatsApp copy-paste without year: site is clean, sender/date stripped', () => {
  const t = [
    "[12/11, 7:04 AM] Iqbal Hani: Barwa City",
    "NVR", "IP: 192.168.1.10", "User: admin", "Password: Fake123",
    "[12/11, 7:05 AM] Iqbal Hani: hello bhai, kal ana hai",
    "12/11, 7:06 AM - Iqbal Hani: Site: Pearl Tower",
    "Camera", "IP: 192.168.1.11 User: admin Password: Fake456",
    "[12/11, 7:07 AM] Messages are end-to-end encrypted."
  ].join(String.fromCharCode(10));
  const entries = vault.parseImport(t);
  assert.strictEqual(entries.length, 2);
  assert.deepStrictEqual(entries.map(e => e.site), ["Barwa City", "Pearl Tower"]);
  assert.deepStrictEqual(entries.map(e => e.deviceType), ["NVR", "Camera"]);
  assert.ok(entries.every(e => !/Iqbal|12\/11|7:0/.test(e.site)));
});

test('WhatsApp ZIP export: chat txt inside zip is extracted and parsed', async () => {
  const zlib = require("node:zlib");
  const chat = "[12/11, 7:04 AM] Iqbal Hani: Barwa City" + String.fromCharCode(10) + "NVR Password: Fake123 IP: 192.168.1.10 User: admin";
  const name = Buffer.from("_chat.txt"); const raw = Buffer.from(chat);
  const comp = zlib.deflateRawSync(raw);
  const local = Buffer.alloc(30); local.writeUInt32LE(0x04034b50, 0); local.writeUInt16LE(8, 8); local.writeUInt32LE(comp.length, 18); local.writeUInt32LE(raw.length, 22); local.writeUInt16LE(name.length, 26);
  const central = Buffer.alloc(46); central.writeUInt32LE(0x02014b50, 0); central.writeUInt16LE(8, 10); central.writeUInt32LE(comp.length, 20); central.writeUInt32LE(raw.length, 24); central.writeUInt16LE(name.length, 28);
  const cdOffset = 30 + name.length + comp.length;
  const eocd = Buffer.alloc(22); eocd.writeUInt32LE(0x06054b50, 0); eocd.writeUInt16LE(1, 10); eocd.writeUInt32LE(46 + name.length, 12); eocd.writeUInt32LE(cdOffset, 16);
  const zip = Buffer.concat([local, name, comp, central, name, eocd]);
  const buf = zip.buffer.slice(zip.byteOffset, zip.byteOffset + zip.byteLength);
  assert.strictEqual(vault.isZipBuffer(buf), true);
  const text = await vault.extractZipText(buf);
  const entries = vault.parseImport(text);
  assert.strictEqual(entries.length, 1);
  assert.strictEqual(entries[0].site, "Barwa City");
  assert.strictEqual(entries[0].deviceType, "NVR");
});

test('Android WebView file chooser and file inputs accept zip/txt/csv/netvora', () => {
  const fs = require("node:fs");
  const java = fs.readFileSync("android/app/src/main/java/com/netvora/app/MainActivity.java", "utf8");
  const js = fs.readFileSync("site_vault.js", "utf8");
  assert.match(java, /onShowFileChooser/);
  assert.match(java, /ACTION_OPEN_DOCUMENT/);
  assert.match(java, /EXTRA_ALLOW_MULTIPLE, false/);
  assert.match(java, /getClipData/);
  assert.match(java, /onReceiveValue\(null\)/);
  assert.doesNotMatch(java, /params\.createIntent\(\)/);
  assert.match(js, /accept=".zip,.txt,.csv/);
  assert.match(js, /accept=".netvora,.zip,.txt,.csv/);
});
