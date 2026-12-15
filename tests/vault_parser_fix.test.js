
const assert = require('assert');
const vault = require('../site_vault.js');
// Concatenated chat: real site, then device-only parenthetical entries inherit it.
const chat = [
  'Alpha Mall NVR admin FakePass1 192.168.1.10',
  '(Biostar) bioadmin FakePass2 192.168.1.11',
  '(ivms) vmsadmin FakePass3 192.168.1.12',
  '(ANPR sw) anpradmin FakePass4 192.168.1.13',
  '(Ssm Security user) ssmadmin FakePass5 192.168.1.14',
  'Beta Tower (NVR) admin FakePass6 192.168.1.20'
].join(' ');
let list = vault.fixVaultEntries([
  {site:'Alpha Mall', deviceType:'Device', username:'admin', password:'FakePass1', ip:'192.168.1.10'},
  {site:'(NVR)', deviceType:'Device', username:'admin', password:'FakePass2', ip:'192.168.1.11'},
  {site:'(Biostar)', deviceType:'Device', username:'bioadmin', password:'FakePass3', ip:'192.168.1.12'},
  {site:'(ivms)', deviceType:'Device', username:'vmsadmin', password:'FakePass4', ip:'192.168.1.13'},
  {site:'(ANPR sw)', deviceType:'Device', username:'anpradmin', password:'FakePass5', ip:'192.168.1.14'},
  {site:'(Ssm Security user)', deviceType:'Device', username:'ssmadmin', password:'FakePass6', ip:'192.168.1.15'},
  {site:'Access Control Device details', deviceType:'Device', username:'acadmin', password:'FakePass7', ip:'192.168.1.16'},
  {site:'A block server room', deviceType:'Device', username:'srvadmin', password:'FakePass8', ip:'192.168.1.17'},
  {site:'Beta Tower', deviceType:'Device', username:'admin', password:'FakePass9', ip:'not-an-ip'},
  {site:'Gamma Plaza', deviceType:'Device', username:'NVR admin office', password:'FakePass10', ip:'gammaadmin'}
]);
assert.strictEqual(list.length, 10);
assert.ok(list.slice(1, 8).every(e => e.site === 'Alpha Mall'), JSON.stringify(list));
assert.deepStrictEqual(list.slice(1, 8).map(e => e.deviceType),
  ['NVR','Access Control (Biostar)','VMS (iVMS)','ANPR','ACS','Access Control','Server/PC']);
assert.strictEqual(list[8].ip, '', 'invalid IP blanked');
assert.strictEqual(list[9].username, 'gammaadmin', 'username recovered from IP field');
assert.strictEqual(list[9].ip, '');
assert.strictEqual(list[9].deviceType, 'NVR');
// Excel-like rows: headers and section headings must not become entries.
const rows = [
  ['Category','Site','Device Type','Username','Password','IP'],
  ['General Admin Master Passwords','','','','',''],
  ['CCTV','Alpha Mall','NVR','admin','FakePass1','192.168.1.10'],
  ['Alphabetical Sections (A-Z)','24','','','',''],
  ['Category','Site','Device Type','Username','Password','IP'],
  ['Access','Alpha Mall','(Biostar)','bioadmin','FakePass2','192.168.1.11'],
  ['Access','(ivms)','Device','vmsadmin','FakePass3','192.168.1.12']
];
const fromRows = vault.fixVaultEntries(vault.rowsToEntries(rows));
assert.ok(!fromRows.some(e => /Category|Alphabetical|General Admin/.test(e.site)), JSON.stringify(fromRows));
assert.ok(!fromRows.some(e => e.username === 'Username' || e.username === '24'), JSON.stringify(fromRows));
assert.ok(fromRows.length >= 2, JSON.stringify(fromRows));
const parsed = vault.parseText(chat);
assert.ok(Array.isArray(parsed));
console.log('vault_parser_fix.test.js PASS entries=' + list.length + ' rows=' + fromRows.length);
