import re

def read(p):
    with open(p, encoding='utf-8') as f: return f.read()
def write(p, s):
    with open(p, 'w', encoding='utf-8') as f: f.write(s)
    print('wrote', p, len(s))

s = read('site_vault.js')
s = s.replace('1.5.12.5', '1.5.12.6')

fix_js = '''
  function deviceTypeFromText(t) {
    var x = String(t || '').toLowerCase();
    if (/biostar|bio-star/.test(x)) return 'Access Control (Biostar)';
    if (/ivms|i-vms/.test(x)) return 'VMS (iVMS)';
    if (/anpr/.test(x)) return 'ANPR';
    if (/ssm|smartpss|security user/.test(x)) return 'ACS';
    if (/access control|acs|door|biometric|fingerprint|zkteco|zk\b/.test(x)) return 'Access Control';
    if (/\bnvr\b|network video recorder/.test(x)) return 'NVR';
    if (/\bdvr\b/.test(x)) return 'DVR';
    if (/\bxvr\b/.test(x)) return 'XVR';
    if (/vms|cms|hikcentral|milestone|genetec/.test(x)) return 'VMS';
    if (/camera|ipc|ptz/.test(x)) return 'Camera';
    if (/server|pc|computer|workstation/.test(x)) return 'Server/PC';
    if (/router|switch|firewall|gateway/.test(x)) return 'Network';
    return '';
  }
  function isHeaderOrSection(t) {
    var x = String(t || '').trim().toLowerCase();
    if (!x) return true;
    if (/^(category|site|site name|device|device type|type|username|user name|user|password|pass|ip|ip address|address|host|notes?|description|location|name|s\.?\s?no|serial|model)$/.test(x)) return true;
    if (/alphabetical sections|general admin|master passwords?|admin master|section\s*\(?[a-z]\s*-\s*[a-z]\)?/.test(x)) return true;
    return false;
  }
  function fakeSiteType(site) {
    var raw = String(site || '').trim();
    var inner = raw.replace(/^\(|\)$/g, '').trim();
    if (/^\(.*\)$/.test(raw)) return deviceTypeFromText(inner) || 'Device';
    if (/access control device details/i.test(raw)) return 'Access Control';
    if (/^(a|b|c|d|e|f|g|h|main|ground|first|second)?\s*block\b.*(server room|room|floor)?$/i.test(raw) && /server room|block/i.test(raw)) return 'Server/PC';
    if (isHeaderOrSection(raw)) return 'Section';
    if (/^(nvr|dvr|xvr|biostar|ivms|anpr( sw)?|acs|access control|vms|camera|server room)$/i.test(inner)) return deviceTypeFromText(inner);
    return '';
  }
  function validIp(v) {
    var m = String(v || '').trim().match(/^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})(:\d+)?$/);
    if (!m) return '';
    for (var i = 1; i <= 4; i++) if (Number(m[i]) > 255) return '';
    return m[1] + '.' + m[2] + '.' + m[3] + '.' + m[4];
  }
  function fixVaultEntries(list) {
    var out = [], lastSite = '', category = '';
    (list || []).forEach(function(e) {
      if (!e) return;
      var site = String(e.site || '').trim();
      var user = String(e.username || '').trim();
      var pass = String(e.password || '').trim();
      var ipRaw = String(e.ip || '').trim();
      if (isHeaderOrSection(site) && (isHeaderOrSection(user) || /^\d+$/.test(user) || !pass)) {
        if (!isHeaderOrSection(site) || /alphabetical|general admin|master/i.test(site)) category = site;
        if (/alphabetical|general admin|master/i.test(site)) category = site;
        return;
      }
      if (/^(username|user|password|ip|ip address)$/i.test(user) && /^(password|username|ip)$/i.test(pass)) return;
      var fake = fakeSiteType(site);
      var dtype = String(e.deviceType || '').trim();
      if (fake && fake !== 'Section') {
        if (!dtype || /^device$/i.test(dtype)) dtype = fake;
        site = lastSite;
      } else if (fake === 'Section') {
        category = String(e.site || '').trim();
        return;
      }
      var paren = String(e.site || '').match(/\(([^)]+)\)/);
      if (paren) {
        var pt = deviceTypeFromText(paren[1]);
        if (pt && (!dtype || /^device$/i.test(dtype))) dtype = pt;
        if (site) site = site.replace(/\s*\([^)]+\)\s*/g, ' ').trim() || lastSite;
      }
      if (!dtype || /^device$/i.test(dtype)) dtype = deviceTypeFromText(site + ' ' + user + ' ' + (e.notes || '')) || dtype || 'Device';
      var ip = validIp(ipRaw);
      if (!ip && ipRaw) {
        if (/\s/.test(user) || deviceTypeFromText(user)) {
          var ut = deviceTypeFromText(user);
          if (ut && (!dtype || /^device$/i.test(dtype))) dtype = ut;
          user = ipRaw;
        } else if (!user) user = ipRaw;
        ip = '';
      }
      if (site && !fakeSiteType(site)) lastSite = site;
      if (!site) site = lastSite;
      e.site = site; e.username = user; e.password = pass; e.ip = ip; e.deviceType = dtype;
      if (category && !e.category) e.category = category;
      if (e.site || e.username || e.password || e.ip) out.push(e);
    });
    return out;
  }
'''
if 'fixVaultEntries' not in s:
    assert 'var api = {' in s
    s = s.replace('var api = {', fix_js + '\n  var api = {', 1)
    s = s.replace('return dedupeEntries(entries);', 'return dedupeEntries(fixVaultEntries(entries));')
    s = s.replace('return dedupeEntries(all);', 'return dedupeEntries(fixVaultEntries(all));')
    s = s.replace('parseText: parseText,', 'parseText: parseText, rowsToEntries: rowsToEntries, fixVaultEntries: fixVaultEntries,')

preview = '''function previewListHtml() {
    var rows = state.preview.map(function(e, i) {
      return '<tr><td><input type="checkbox" id="nvPrev' + i + '" checked></td>' +
        '<td><input id="nvPrevSite' + i + '" value="' + esc(e.site || '') + '" style="min-width:130px"></td>' +
        '<td>' + esc(e.deviceType || 'Device') + '</td><td>' + esc(e.username || '') + '</td>' +
        '<td>' + esc(e.ip || '') + '</td><td>' + esc(maskPass(e.password)) + '</td></tr>';
    }).join('');
    return '<div style="overflow:auto"><table style="border-collapse:collapse;width:100%">' +
      '<thead><tr><th></th><th style="text-align:left">Site</th><th style="text-align:left">Device Type</th>' +
      '<th style="text-align:left">Username</th><th style="text-align:left">IP</th>' +
      '<th style="text-align:left">Password</th></tr></thead><tbody>' + rows + '</tbody></table></div>';
  }
  '''
if 'Device Type</th>' not in s:
    s2 = re.sub(r'function previewListHtml\(\) \{.*?function renderPreview\(\)', preview + 'function renderPreview()', s, count=1, flags=re.S)
    assert s2 != s, 'previewListHtml not replaced'
    s = s2
write('site_vault.js', s)

test_js = '''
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
'''
write('tests/vault_parser_fix.test.js', test_js)
print('VAULT PATCH DONE')
