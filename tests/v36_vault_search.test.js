/* v1.5.12.39 regression: Site Vault search must survive Show Password.
   Bug: the IP scanner panel also used id="nvSearch" earlier in the page,
   and renderEntries() re-read the first #nvSearch (the scanner's empty
   box), so Show Password reset the filtered list to every entry and the
   result "disappeared". Simulated data only.
   Run: node --test tests/v36_vault_search.test.js */
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function fakeEl(id) {
  return { id, innerHTML: '', textContent: '', value: '', style: {},
    setAttribute() {}, appendChild() {}, querySelectorAll: () => [] };
}

function loadVault() {
  const els = {};
  ['page-vault', 'nvLocked', 'nvUnlocked', 'nvSetPinCard', 'nvUnlockCard',
   'nvEntries', 'nvCount', 'nvVaultSearch', 'nvStatus', 'nvPreview',
   'nvSharedEntries', 'nvSharedWrap'].forEach(id => { els[id] = fakeEl(id); });
  const scannerSearch = fakeEl('nvSearch'); // scanner panel, empty, earlier in DOM
  const scrollCalls = [];
  const sandbox = {
    console, setTimeout, clearTimeout, TextEncoder, TextDecoder,
    localStorage: { getItem: () => null, setItem() {}, removeItem() {} },
    navigator: {},
    document: {
      readyState: 'complete',
      body: fakeEl('body'),
      head: fakeEl('head'),
      getElementById: id => els[id] || null,
      querySelector: () => null,
      querySelectorAll: sel => (sel === '#nvSearch' ? [scannerSearch] : []),
      createElement: () => fakeEl('created'),
      addEventListener() {},
    },
  };
  sandbox.window = sandbox;
  sandbox.window.scrollY = 640;
  sandbox.window.scrollX = 0;
  sandbox.window.scrollTo = (x, y) => { scrollCalls.push([x, y]); sandbox.window.scrollY = y; };
  vm.createContext(sandbox);
  vm.runInContext(fs.readFileSync(path.join(__dirname, '..', 'site_vault.js'), 'utf8'), sandbox);
  return { ui: sandbox.window.NetvoraVaultUI, els, scrollCalls, sandbox };
}

test('search -> Show Password keeps query, filtered results and scroll', () => {
  const { ui, els, scrollCalls } = loadVault();
  const st = ui._state;
  st.pin = '0000';
  st.entries = [
    { id: '1', site: 'Alpha Camp', deviceType: 'NVR', username: 'admin', password: 'DummyAlpha1', ip: '10.0.0.10', location: '', deviceName: '', notes: '' },
    { id: '2', site: 'Beta Tower', deviceType: 'Camera', username: 'admin', password: 'DummyBeta1', ip: '10.0.0.20', location: '', deviceName: '', notes: '' },
    { id: '3', site: 'Alpha Camp', deviceType: 'Camera', username: 'admin', password: 'DummyAlpha2', ip: '10.0.0.11', location: '', deviceName: '', notes: '' },
  ];
  ui.renderEntries('Alpha');
  assert.ok(els.nvEntries.innerHTML.includes('Alpha Camp'));
  assert.ok(!els.nvEntries.innerHTML.includes('Beta Tower'), 'filtered out before toggle');
  assert.ok(!els.nvEntries.innerHTML.includes('DummyAlpha1'), 'password hidden before toggle');

  ui.toggleShow('v0'); // Show Password, no query argument (the bug path)
  assert.strictEqual(st.searchQuery, 'Alpha', 'query kept in state');
  assert.strictEqual(els.nvVaultSearch.value, 'Alpha', 'search box still shows query');
  assert.ok(els.nvEntries.innerHTML.includes('DummyAlpha1'), 'password shown in place');
  assert.ok(els.nvEntries.innerHTML.includes('Hide Password'));
  assert.ok(!els.nvEntries.innerHTML.includes('Beta Tower'),
    'results must stay filtered, not reset to all entries');
  assert.deepStrictEqual(scrollCalls[scrollCalls.length - 1], [0, 640],
    'scroll position restored after re-render');

  ui.toggleShow('v0'); // Hide again
  assert.ok(!els.nvEntries.innerHTML.includes('DummyAlpha1'));
  assert.ok(!els.nvEntries.innerHTML.includes('Beta Tower'));
  assert.strictEqual(els.nvVaultSearch.value, 'Alpha');

  ui.renderEntries(''); // only the user clearing the box resets the search
  assert.ok(els.nvEntries.innerHTML.includes('Beta Tower'));
  if (st.lockTimer) clearTimeout(st.lockTimer);
});
