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
  await assert.rejects(() => vault.decryptJson('999999', env), /PIN is wrong/);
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
  await assert.rejects(() => vault.decryptJson('123456', env), /PIN is wrong/);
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
  assert.match(js, /accept=".zip,.txt,.csv/);
});
test("concatenated WhatsApp message with 50 synthetic sites splits per site", () => {
  const devices = ["NVR", "DVR", "VMS", "ACS", "ANPR", "Ezstation", "IVMS", "PC", "Server", "Router"];
  const parts = [];
  for (let i = 1; i <= 50; i++) {
    const device = devices[i % devices.length];
    parts.push("Synthetic Site " + i + " Uname : admin" + i + " Pwd - FakePass" + i + " " + device + " pwd - FakeDevice" + i + " IP - 10.50." + i + ".10 Gateway - 10.50." + i + ".1 Subnet - 255.255.255.0");
  }
  const entries = vault.parseText("12/12/2026, 10:00 am - Tech: " + parts.join(" "));
  assert.strictEqual(entries.length, 50);
  assert.strictEqual(new Set(entries.map(e => e.site)).size, 50);
  const first = entries.find(e => e.site === "Synthetic Site 1");
  assert.strictEqual(first.username, "admin1");
  assert.strictEqual(first.ip, "10.50.1.10");
  assert.deepStrictEqual(first.passwords, ["FakePass1", "FakeDevice1"]);
  assert.match(first.notes, /Gateway: 10\.50\.1\.1/);
  assert.match(first.notes, /Subnet: 255\.255\.255\.0/);
  assert.ok(entries.every(e => e.notes.length < 140));
});
test("concatenated patterns: Cam pwd list, NVR 1, DVR 2 IP password, IDF note", () => {
  const sample = "12/12/2026, 10:00 am - Tech: Alpha Mall Uname : admin Pwd - FakePass1 NVR pwd - FakeNvr1 IP - 10.10.1.10 Gateway - 10.10.1.1 Subnet - 255.255.255.0 IDF - 2nd floor Beta Tower Uname - admin Pwd - FakePass2 Cam pwd - camA/camB/camC IP - 10.10.2.10 Gamma Plaza NVR 1 Uname : operator Pwd - FakePass3 IP - 10.10.3.10 Delta Court DVR 2 - 10.10.4.10 - FakePass4 Epsilon House Uname : admin Pwd - FakePass5 VMS pwd - FakeVms5 IP - 10.10.5.10";
  const entries = vault.parseText(sample);
  assert.strictEqual(entries.length, 5);
  const bySite = Object.fromEntries(entries.map(e => [e.site, e]));
  assert.strictEqual(bySite["Alpha Mall"].location, "IDF 2nd floor");
  assert.match(bySite["Alpha Mall"].notes, /Gateway: 10\.10\.1\.1/);
  assert.deepStrictEqual(bySite["Beta Tower"].passwords, ["FakePass2", "camA", "camB", "camC"]);
  assert.match(bySite["Beta Tower"].deviceType, /Camera/);
  assert.strictEqual(bySite["Gamma Plaza"].deviceName, "NVR 1");
  assert.strictEqual(bySite["Delta Court"].deviceName, "DVR 2");
  assert.strictEqual(bySite["Delta Court"].ip, "10.10.4.10");
  assert.strictEqual(bySite["Delta Court"].password, "FakePass4");
  assert.match(bySite["Epsilon House"].deviceType, /VMS/);
});
function makeZipBuffer(files) {
  const zlib = require("node:zlib");
  const locals = [], centrals = []; let offset = 0;
  for (const [nameText, content] of Object.entries(files)) {
    const name = Buffer.from(nameText), raw = Buffer.from(content), comp = zlib.deflateRawSync(raw);
    const local = Buffer.alloc(30); local.writeUInt32LE(0x04034b50, 0); local.writeUInt16LE(8, 8); local.writeUInt32LE(comp.length, 18); local.writeUInt32LE(raw.length, 22); local.writeUInt16LE(name.length, 26);
    const central = Buffer.alloc(46); central.writeUInt32LE(0x02014b50, 0); central.writeUInt16LE(8, 10); central.writeUInt32LE(comp.length, 20); central.writeUInt32LE(raw.length, 24); central.writeUInt16LE(name.length, 28); central.writeUInt32LE(offset, 42);
    locals.push(local, name, comp); centrals.push(central, name); offset += 30 + name.length + comp.length;
  }
  const cd = Buffer.concat(centrals), eocd = Buffer.alloc(22);
  eocd.writeUInt32LE(0x06054b50, 0); eocd.writeUInt16LE(Object.keys(files).length, 8); eocd.writeUInt16LE(Object.keys(files).length, 10); eocd.writeUInt32LE(cd.length, 12); eocd.writeUInt32LE(offset, 16);
  const zip = Buffer.concat([...locals, cd, eocd]);
  return zip.buffer.slice(zip.byteOffset, zip.byteOffset + zip.byteLength);
}
function syntheticXlsxBuffer() {
  const shared = ["Site", "Device", "Username", "Password", "IP", "Alpha Mall", "NVR", "admin", "FakeXl1", "10.20.1.10", "DVR", "operator", "FakeXl2", "10.20.1.11", "Beta Tower", "Cam", "camA/camB", "10.20.2.10", "Gamma Plaza", "VMS", "10.20.3.10"];
  const cell = (ref, index) => "<c r=\"" + ref + "\" t=\"s\"><v>" + index + "</v></c>";
  const rows = [
    "<row r=\"1\">" + cell("A1", 0) + cell("B1", 1) + cell("C1", 2) + cell("D1", 3) + cell("E1", 4) + "</row>",
    "<row r=\"2\">" + cell("A2", 5) + cell("B2", 6) + cell("C2", 7) + cell("D2", 8) + cell("E2", 9) + "</row>",
    "<row r=\"3\">" + cell("B3", 10) + cell("C3", 11) + cell("D3", 12) + cell("E3", 13) + "</row>",
    "<row r=\"4\">" + cell("A4", 14) + cell("B4", 15) + cell("C4", 11) + cell("D4", 16) + cell("E4", 17) + "</row>",
    "<row r=\"5\">" + cell("A5", 18) + cell("B5", 19) + cell("C5", 7) + "<c r=\"D5\"><v>123456</v></c>" + cell("E5", 20) + "</row>"
  ];
  return makeZipBuffer({
    "[Content_Types].xml": "<?xml version=\"1.0\"?><Types xmlns=\"http://schemas.openxmlformats.org/package/2006/content-types\"></Types>",
    "xl/workbook.xml": "<?xml version=\"1.0\"?><workbook xmlns=\"http://schemas.openxmlformats.org/spreadsheetml/2006/main\" xmlns:r=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships\"><sheets><sheet name=\"Sites\" sheetId=\"1\" r:id=\"rId1\"/></sheets></workbook>",
    "xl/_rels/workbook.xml.rels": "<?xml version=\"1.0\"?><Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\"><Relationship Id=\"rId1\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet\" Target=\"worksheets/sheet1.xml\"/></Relationships>",
    "xl/sharedStrings.xml": "<?xml version=\"1.0\"?><sst xmlns=\"http://schemas.openxmlformats.org/spreadsheetml/2006/main\">" + shared.map(x => "<si><t>" + x + "</t></si>").join("") + "</sst>",
    "xl/worksheets/sheet1.xml": "<?xml version=\"1.0\"?><worksheet xmlns=\"http://schemas.openxmlformats.org/spreadsheetml/2006/main\"><sheetData>" + rows.join("") + "</sheetData></worksheet>"
  });
}
test("Excel xlsx import parses site device username password IP columns", async () => {
  const entries = await vault.parseXlsx(syntheticXlsxBuffer());
  assert.strictEqual(entries.length, 4);
  const alpha = entries.filter(e => e.site === "Alpha Mall");
  assert.strictEqual(alpha.length, 2);
  assert.deepStrictEqual(alpha.map(e => e.deviceType).sort(), ["DVR", "NVR"]);
  const beta = entries.find(e => e.site === "Beta Tower");
  assert.deepStrictEqual(beta.passwords, ["camA", "camB"]);
  assert.strictEqual(beta.ip, "10.20.2.10");
  const gamma = entries.find(e => e.site === "Gamma Plaza");
  assert.strictEqual(gamma.password, "123456");
});
test("ZIP import also reads Excel xlsx inside the ZIP", async () => {
  const xlsx = Buffer.from(syntheticXlsxBuffer());
  const zip = makeZipBuffer({ "sites.xlsx": xlsx, "_chat.txt": "12/12/2026, 10:00 am - Tech: Zeta Site Uname : admin Pwd - FakeZeta IP - 10.20.9.10" });
  const entries = await vault.parseZipImport(zip);
  assert.strictEqual(entries.length, 5);
  assert.ok(entries.some(e => e.site === "Zeta Site"));
  assert.ok(entries.some(e => e.site === "Gamma Plaza"));
});

// v1.5.12.7 regressions
test('maskPass is defined and masks', () => {
  assert.equal(typeof vault.maskPass, 'function');
  assert.ok(vault.maskPass('secret123').includes('•'));
  assert.ok(!vault.maskPass('secret123').includes('secret'));
  assert.equal(vault.maskPass(''), '—');
});
test('headerField maps user Excel columns', () => {
  assert.equal(vault.headerField('S.No'), '');
  assert.equal(vault.headerField('Section'), 'section');
  assert.equal(vault.headerField('Site / Location Name'), 'site');
  assert.equal(vault.headerField('System / Device'), 'deviceType');
  assert.equal(vault.headerField('Username'), 'username');
  assert.equal(vault.headerField('Password(s)'), 'password');
  assert.equal(vault.headerField('Extra Notes / IDF / IP'), 'notes');
});
test('rowsToEntries finds header after title rows and skips section rows', () => {
  const rows = [
    ['ABC Company - Site Password List'],
    ['Confidential - do not share'],
    [''],
    ['S.No','Section','Site / Location Name','System / Device','Username','Password(s)','Extra Notes / IDF / IP'],
    ['','Main Building','','','','',''],
    ['1','Main Building','Gate 1','NVR','admin','FakePass1','IDF-2 192.168.1.10'],
    ['2','Main Building','Gate 1','Camera','operator','FakePass2',''],
    ['','Annex','','','','',''],
    ['3','Annex','Office','Access Control','zkadmin','FakePass3','Panel near door'],
  ];
  const entries = vault.rowsToEntries(rows, 'Sheet1');
  assert.equal(entries.length, 3);
  assert.equal(entries[0].site, 'Gate 1');
  assert.equal(entries[0].username, 'admin');
  assert.equal(entries[0].password, 'FakePass1');
  assert.ok(entries[0].notes.includes('Main Building'));
  assert.equal(entries[2].site, 'Office');
});
test('vault page renders entries and masked preview without ReferenceError', async () => {
  const els = {};
  const mk = () => ({ style:{}, innerHTML:'', textContent:'', value:'', classList:{add(){},remove(){}}, appendChild(){}, querySelectorAll:()=>[], querySelector:()=>null });
  global.document = { readyState:'complete', body:mk(), head:mk(), createElement:mk,
    getElementById:(id)=>els[id]||(els[id]=mk()), querySelector:()=>null, querySelectorAll:()=>[] };
  global.window = global;
  global.localStorage = { _:{}, getItem(k){return this._[k]||null;}, setItem(k,v){this._[k]=v;}, removeItem(k){delete this._[k];} };
  delete require.cache[require.resolve('../site_vault.js')];
  require('../site_vault.js');
  const ui = global.NetvoraVaultUI;
  assert.ok(ui, 'NetvoraVaultUI exported');
  const html = ui.vaultHtml();
  for (const gone of ['Manual Entry Add','Colleague Ko Share','Share File Kholain','Common Username']) assert.ok(!html.includes(gone), gone+' removed');
  assert.ok(html.includes('nvImportName'));
  ui._state.pin = '1234';
  ui._state.entries = [{id:'1',site:'Gate 1',deviceType:'NVR',username:'admin',password:'FakePass1',ip:'192.168.1.10',notes:''}];
  ui.renderVault();
  assert.ok(els.nvEntries.innerHTML.includes('Gate 1'));
  assert.ok(!els.nvEntries.innerHTML.includes('FakePass1'));
  ui.showPreview(ui._state.entries, 'test.xlsx');
  assert.ok(els.nvPreview.innerHTML.includes('•'));
  assert.ok(!els.nvPreview.innerHTML.includes('FakePass1'));
  // simulated native bridge file delivery (CSV, chunked base64)
  const csv = 'Title row\nS.No,Section,Site / Location Name,System / Device,Username,Password(s),Extra Notes / IDF / IP\n1,Main,Gate 2,NVR,admin,FakePass9,note\n';
  const b64 = Buffer.from(csv).toString('base64');
  ui.nativeFileStart('sites.csv','text/csv',csv.length,2,'import');
  ui.nativeFileChunk(0, b64.slice(0, 40));
  ui.nativeFileChunk(1, b64.slice(40));
  await ui.nativeFileDone();
  assert.ok(els.nvImportName.textContent.includes('sites.csv'));
  assert.equal(ui._state.preview.length, 1);
  assert.equal(ui._state.preview[0].site, 'Gate 2');
  delete global.document; delete global.localStorage;
});
