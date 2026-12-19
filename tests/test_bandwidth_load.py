"""Netvora v1.5.12.26 Bandwidth / Load tests.

Math, estimate labelling, switch DB, capacity verdict, online-permission
gate, SNMP BER parsing, and 3-copy sync (bandwidth.js, net_tools.py,
ExtraFeatures.java)."""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

for rel in ["bandwidth.js", "net_tools.py",
            "android/app/src/main/java/com/netvora/app/BandwidthFeatures.java"]:
    text = open(os.path.join(ROOT, rel), encoding="utf-8", errors="ignore").read()
    assert "NetvoraBandwidth" in text, rel
    assert "ESTIMATE (andaza)" in text, rel
    assert "Online specs search karun" in text, rel
    assert "bwSwitchModel" in text, rel

node = subprocess.run(["node", "-e", """
const a=require('./bandwidth.js');
const assert=require('assert');
// estimate by resolution class, NVR itself = 0
assert.equal(a.estimateMbps({type:'Camera',model:'DS-2CD2043 4MP'}),5);
assert.equal(a.estimateMbps({type:'Camera'}),3);
assert.equal(a.estimateMbps({type:'NVR'}),0);
// measured beats estimate, manual beats estimate
assert.deepEqual(a.deviceMbps({type:'Camera',measuredMbps:6.5}),{mbps:6.5,source:'measured',basis:'device se asal encoder bitrate'});
assert.equal(a.deviceMbps({type:'Camera',manualMbps:2}).source,'manual');
assert.equal(a.deviceMbps({type:'Camera'}).source,'estimate');
// totals: 1 measured 6 + 2 estimate 3+5 = 14
const t=a.totalMbps([{type:'Camera',measuredMbps:6},{type:'Camera'},{type:'Camera',model:'4MP'}]);
assert.equal(t.total,14);assert.equal(t.measured,1);assert.equal(t.estimated,2);assert.equal(t.count,3);
// verdict thresholds
assert.equal(a.capacityVerdict(500,1000).level,'ok');
assert.equal(a.capacityVerdict(800,1000).level,'warning');
assert.equal(a.capacityVerdict(950,1000).level,'overload');
assert.equal(a.capacityVerdict(10,0).level,'unknown');
// cameras per uplink at 70% headroom, 4 Mbps each
assert.equal(a.camerasForUplink(1000,4),175);
assert.equal(a.camerasForUplink(100,4),17);
// switch DB lookup + unknown model
const sw=a.lookupSwitch('DS-3E0526P-E');
assert.equal(sw.up,1000);assert.equal(sw.poe,370);
assert.equal(a.lookupSwitch('TL-SG1016PE').cap,32);
assert.equal(a.lookupSwitch('UNKNOWN-XYZ-999'),null);
assert.ok(a.switchCapacityText(sw,4).indexOf('175 camera')>=0);
console.log('bandwidth js ok');
"""], cwd=ROOT, capture_output=True, text=True)
print(node.stdout, node.stderr)
assert node.returncode == 0

import bandwidth_tools as bt

# permission gate: no confirm -> no online search
r = bt.online_switch_specs("DS-3E0526P-E", False)
assert r["error"] == "permission_required", r
r = bt.online_switch_specs("DS-3E0526P-E", None)
assert r["error"] == "permission_required", r
# bad IP handling, no crash
assert "error" in bt.measured_bitrate("999.1.1.1", "Hikvision", "a", "b")
assert "error" in bt.snmp_uplink("bad", "public")
assert "error" in bt.snmp_uplink("192.168.1.1", "")

# SNMP BER: build a fake response and parse counters
def tlv(tag, val):
    return bytes([tag]) + bt._ber_len(len(val)) + val

vb = tlv(0x30, bt._oid_bytes("1.3.6.1.2.1.2.2.1.10.1") +
         tlv(0x41, (123456).to_bytes(3, "big")))
pdu = tlv(0xA2, tlv(0x02, b"\x01") + tlv(0x02, b"\x00") +
          tlv(0x02, b"\x00") + tlv(0x30, vb))
msg = tlv(0x30, tlv(0x02, b"\x01") + tlv(0x04, b"public") + pdu)
parsed = dict(bt._parse_varbinds(msg))
assert parsed["1.3.6.1.2.1.2.2.1.10.1"] == 123456, parsed

# version pins
v = json.load(open(os.path.join(ROOT, "version.json")))
assert v["version"] == "1.5.12.28" and v["version_code"] == 290, v
import app
assert app.VERSION == "1.5.12.29" and app.VERSION_CODE == 291
html = app.HTML.replace("/*netvora-extra-marker*/", app.EXTRA_JS)
assert "NetvoraBandwidth" in html and "Bandwidth / Load" in html
print("bandwidth_load tests ok")
