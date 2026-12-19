#!/usr/bin/env python3
"""v1.5.12.31: Excel Live status, scan-se-pehle state, serial-only duplicate."""
import os, subprocess
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
js=r"""
const api=require('./nvr_compare.js');const assert=require('assert');
// Mussawar Excel jaisi entries: Status Live/Offline, same IP alag serial
const entries=[
 {nvr:'NVR 1',channel:'D1',status:'Live',ip:'192.168.1.136',name:'B GF BR-1',model:'M1',serial:'SER-A'},
 {nvr:'NVR 2',channel:'D1',status:'Offline',ip:'192.168.1.136',name:'AFC-6',model:'M2',serial:'SER-B'},
 {nvr:'NVR 2',channel:'D2',status:'Live',ip:'192.168.1.140',name:'Gate',model:'M1',serial:'SER-C'},
 {nvr:'NVR 3',channel:'D2',status:'Live',ip:'192.168.1.141',name:'Gate',model:'M1',serial:'SER-C'},
 {nvr:'NVR 3',channel:'D3',status:'Offline',ip:'192.168.1.150',name:'Blank',model:'',serial:''},
 {nvr:'NVR 1',channel:'D9',status:'Offline',ip:'192.168.1.150',name:'Blank2',model:'',serial:''}];
let r=api.compare(entries,[{ip:'192.168.1.180',serial:'NEW'}],{scanDone:false});
assert.equal(r.totals.nvr,6);assert.equal(r.totals.live,3);assert.equal(r.totals.offline,3);
assert.equal(r.totals.duplicate,1,'sirf same serial duplicate');
assert.equal(r.totals.sameIp,2,'same IP alag category');
assert.equal(r.totals.notOnNetwork,0);assert.equal(r.totals.notInNvr,0);assert.equal(r.totals.ipChanged,0);
assert.equal(r.rows.filter(x=>x.category==='Duplicate')[0].detail,'Reason: Serial Number is the same (SER-C). This camera is in 2 NVRs: NVR 2 Ch D2, NVR 3 Ch D2');
assert.ok(r.rows.filter(x=>x.category==='Same IP').every(x=>x.detail.startsWith('Reason: IP is the same (')));
assert.ok(r.rows.filter(x=>x.category==='Same IP').every(x=>/not a confirmed duplicate/.test(x.detail)));
console.log('v31 fixes ok',JSON.stringify(r.totals));
"""
n=subprocess.run(['node','-e',js],cwd=ROOT,capture_output=True,text=True)
print(n.stdout,n.stderr);assert n.returncode==0
src=open(os.path.join(ROOT,'nvr_compare.js')).read()
for needle in ("state.manualScan=null;state.scanDone=false;","Scan not done yet","'Same IP'"):
    assert needle in src,needle
print('PASS test_nvr_v31_fixes')
