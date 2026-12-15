
const assert = require('assert');
const api = require('../scanner_table.js');
const t0 = Date.now();
const scan = [];
for (let i = 0; i < 142; i++) {
  scan.push({ip: '192.168.1.' + (10 + i), hostname: 'host-' + i, mac: '00:11:22:33:44:' + String(i).padStart(2, '0'), ports: [80, 554], type: 'Device'});
}
scan[123] = {ip: '192.168.1.133', hostname: 'nvr-main', mac: '44:19:b6:01:02:03', ports: [80, 8000], model: '42515', serial: 'DS-9664NI-I8-20240101AA', source: 'scan'};
const sadp = [];
for (let i = 0; i < 11; i++) {
  sadp.push({ip: '192.168.1.' + (133 + i), source: 'sadp', model: '42515', serial: 'DS-9664NI-I8-SADP' + i, mac: '44:19:b6:aa:bb:' + String(i).padStart(2, '0'), ports: [8000]});
}
sadp.push({ip: '192.168.1.200', source: 'onvif', model: 'IPC-HFW', serial: 'DH-IPC-HFW123', ports: [37777]});
sadp.push({ip: '192.168.1.201', source: 'onvif', model: 'IPC3624', serial: 'UVC-IPC3624', ports: [80]});
sadp.push({ip: '192.168.1.202', source: 'scan', hostname: 'zk-door', ports: [4370]});
const merged = api.mergeDevices([scan, sadp]);
assert.strictEqual(merged.length, 142 + 3, 'dedupe SADP into scan: ' + merged.length);
const exact = api.filterDevices(merged, 'All', '192.168.1.133');
assert.strictEqual(exact.length, 1);
assert.strictEqual(exact[0].model, 'DS-9664NI-I8', 'real model from serial, got ' + exact[0].model);
assert.strictEqual(exact[0].brand, 'Hikvision');
assert.ok(api.filterDevices(merged, 'Hikvision', '').length >= 11);
assert.strictEqual(api.filterDevices(merged, 'Dahua', '192.168.1.133').length, 0, 'search stays inside brand');
assert.strictEqual(api.filterDevices(merged, 'Dahua', '200').length, 1);
assert.strictEqual(api.filterDevices(merged, 'UNV', '').length, 1);
assert.strictEqual(api.filterDevices(merged, 'ZK', '').length, 1);
assert.ok(api.filterDevices(merged, 'All', '44:19:b6').length >= 11, 'search by MAC');
assert.ok(api.filterDevices(merged, 'All', 'DS-9664').length >= 11, 'search by model');
let r = api.networkRange('10.40.254.37', 24);
assert.deepStrictEqual([r.start, r.end, r.network], ['10.40.254.1', '10.40.254.254', '10.40.254.0/24']);
r = api.networkRange('172.16.5.9', 16);
assert.deepStrictEqual([r.start, r.end], ['172.16.5.1', '172.16.5.254']);
r = api.networkRange('192.168.1.50', 24);
assert.strictEqual(r.gateway, '192.168.1.1');
assert.ok(Date.now() - t0 < 2000, 'fast');
console.log('scanner_table.test.js PASS merged=' + merged.length + ' ms=' + (Date.now() - t0));
const test=require('node:test');
// v1.5.12.7 regressions
test('seedSelfGateway always shows gateway and own device', () => {
  const seed = api.seedSelfGateway({ip:'192.168.0.126',gateway:'192.168.0.1'},'192.168.0.1','192.168.0.254');
  assert.deepEqual(seed.map(d=>d.ip), ['192.168.0.1','192.168.0.126']);
});
test('scanPayloadDevices normalizes native and desktop payloads', () => {
  const a = api.scanPayloadDevices({devices:[{ip:'192.168.0.1',ports:[80],hostname:'Gateway'}]});
  assert.equal(a[0].ip,'192.168.0.1');
  const b = api.scanPayloadDevices([{address:'192.168.0.50',name:'Cam'}]);
  assert.equal(b[0].ip,'192.168.0.50'); assert.equal(b[0].hostname,'Cam');
  assert.deepEqual(api.scanPayloadDevices(null), []);
});
