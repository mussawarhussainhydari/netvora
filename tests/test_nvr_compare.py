#!/usr/bin/env python3
"""AinView v1.5.12.52 NVR Compare tests.

Simulated import sample (real .xlsx bytes with sheets NVR 1 / NVR 2 plus a
non-NVR sheet that must be ignored, CSV/paste fallback) + simulated scan
covering Matched Online, IP Changed, On Network Not in NVR,
In NVR Not on Network (missing), Duplicate across 2 NVRs, MAC fallback,
totals, search/filter, CSV export, AinV Ai "nvr compare karo" command,
and 3-copy sync (nvr_compare.js / net_tools.py / NvrCompareFeatures.java,
assistant.js / net_tools.py / AssistantFeatures.java).
Run: python3 tests/test_nvr_compare.py
"""
import json
import os
import subprocess
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def read(rel):
    return open(os.path.join(ROOT, rel), encoding="utf-8", errors="ignore").read()


# --- version: app .30/293, version.json stays on released .29 pre-release ---
import app  # noqa: E402
assert app.VERSION == "1.5.12.52" and app.VERSION_CODE == 314
vj = json.loads(read("version.json"))
assert vj["version"] == "1.5.12.52" and vj["version_code"] == 314, vj
assert "/v1.5.12.52/AinV-Solution.apk" in vj["apk_url"]
assert "/v1.5.12.52/AinV-Solution.exe" in vj["exe_url"]
assert "/v1.5.12.52/AinV-Solution-Setup.exe" in vj["setup_url"]
main = read("android/app/src/main/java/com/netvora/app/MainActivity.java")
assert 'CURRENT_VERSION = "1.5.12.52"' in main and "CURRENT_VERSION_CODE = 314" in main
assert "NvrCompareFeatures.js()" in main
gradle = read("android/app/build.gradle")
assert "versionCode 314" in gradle and 'versionName "1.5.12.52"' in gradle

# --- 3-copy sync ---
nvc = read("nvr_compare.js").strip()
assert nvc in read("net_tools.py"), "nvr_compare.js not verbatim in net_tools.py"
ast = read("assistant.js").strip()
assert ast in read("net_tools.py"), "assistant.js not verbatim in net_tools.py"
for rel in ("nvr_compare.js", "net_tools.py",
            "android/app/src/main/java/com/netvora/app/NvrCompareFeatures.java"):
    text = read(rel)
    for needle in ("NVR Compare", "Matched Online", "IP Changed",
                   "On Network Not in NVR", "In NVR Not on Network", "Duplicate",
                   "SIMULATED DATA", "nvrCompareTab", "data-nvrcompare-tile",
                   "ainview_nvr_compare_v1", "Export CSV"):
        assert needle in text, (rel, needle)
for rel in ("assistant.js", "net_tools.py",
            "android/app/src/main/java/com/netvora/app/AssistantFeatures.java"):
    text = read(rel)
    assert "nvrcompare" in text and "AinViewNvrCompare" in text, rel
    assert "nvr compare" in text, rel


# --- build a real .xlsx sample (SIMULATED DATA) with stdlib only ---
def sheet_xml(rows):
    def col(i):
        s = ""
        i += 1
        while i:
            i, r = divmod(i - 1, 26)
            s = chr(65 + r) + s
        return s
    out = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
           '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>']
    for ri, row in enumerate(rows, 1):
        out.append('<row r="%d">' % ri)
        for ci, val in enumerate(row):
            ref = "%s%d" % (col(ci), ri)
            if isinstance(val, (int, float)):
                out.append('<c r="%s"><v>%s</v></c>' % (ref, val))
            else:
                esc = (str(val).replace("&", "&amp;").replace("<", "&lt;")
                       .replace(">", "&gt;"))
                out.append('<c r="%s" t="inlineStr"><is><t>%s</t></is></c>' % (ref, esc))
        out.append('</row>')
    out.append('</sheetData></worksheet>')
    return "".join(out)


HEADER = ["No", "Status", "IP", "Name", "Model", "Serial Number"]
SHEETS = {
    "NVR 1": [HEADER,
              [1, "Online", "192.168.1.101", "Gate Camera", "DS-2CD2043G2-I", "SER-GATE-001"],
              [2, "Online", "192.168.1.102", "Parking Camera", "DS-2CD2143G2-I", "SER-PARK-002"],
              [3, "Offline", "192.168.1.103", "Store Camera", "IPC-HFW2431S", "SER-STORE-003"]],
    "NVR 2": [["Site camera list (title row above header)"], HEADER,
              [1, "Online", "192.168.1.104", "Gate Camera Copy", "DS-2CD2043G2-I", "SER-GATE-001"],
              [2, "Online", "192.168.1.105", "Office Camera", "IPC3245", "SER-OFFICE-005"]],
    "Notes": [["ignore", "this", "sheet"]],
}

tmp = tempfile.mkdtemp(prefix="ainview-nvc-")
xlsx_path = os.path.join(tmp, "nvr-list-simulated.xlsx")
names = list(SHEETS)
with zipfile.ZipFile(xlsx_path, "w", zipfile.ZIP_DEFLATED) as z:
    z.writestr("[Content_Types].xml",
               '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
               '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
               '<Default Extension="xml" ContentType="application/xml"/>'
               '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
               + "".join('<Override PartName="/xl/worksheets/sheet%d.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' % (i + 1)
                         for i in range(len(names))) + "</Types>")
    z.writestr("_rels/.rels",
               '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
               '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
    z.writestr("xl/workbook.xml",
               '<?xml version="1.0"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
               'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
               + "".join('<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (n, i + 1, i + 1)
                         for i, n in enumerate(names)) + "</sheets></workbook>")
    z.writestr("xl/_rels/workbook.xml.rels",
               '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
               + "".join('<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet%d.xml"/>' % (i + 1, i + 1)
                         for i in range(len(names))) + "</Relationships>")
    for i, n in enumerate(names):
        z.writestr("xl/worksheets/sheet%d.xml" % (i + 1), sheet_xml(SHEETS[n]))

node_script = r"""
const fs=require('fs'),assert=require('assert'),vm=require('vm');
const a=require('./nvr_compare.js');
(async()=>{
  // --- Excel import: NVR 1 + NVR 2 sheets, Notes sheet ignored ---
  const buf=fs.readFileSync(process.argv[1]);
  const entries=await a.parseXlsxBuffer(buf.buffer.slice(buf.byteOffset,buf.byteOffset+buf.byteLength));
  assert.equal(entries.length,5,JSON.stringify(entries));
  assert.deepEqual(entries.map(e=>e.nvr+'/'+e.channel),
    ['NVR 1/1','NVR 1/2','NVR 1/3','NVR 2/1','NVR 2/2']);
  assert.equal(entries[0].ip,'192.168.1.101');
  assert.equal(entries[0].serial,'SER-GATE-001');
  assert.equal(entries[4].name,'Office Camera');

  // --- CSV / paste fallback (header + positional + NVR section line) ---
  const csv=a.parseDelimited('No,Status,IP,Name,Model,Serial Number\n1,Online,10.0.0.5,Gate,DS-2CD,SER-X1','NVR 3');
  assert.equal(csv.length,1);assert.equal(csv[0].nvr,'NVR 3');assert.equal(csv[0].serial,'SER-X1');
  const paste=a.parseDelimited('NVR 4\n1\tOnline\t10.0.0.6\tYard\tIPC-HFW\tSER-X2');
  assert.equal(paste.length,1);assert.equal(paste[0].nvr,'NVR 4');assert.equal(paste[0].ip,'10.0.0.6');

  // --- simulated scan: matched, IP-changed, MAC fallback, not-in-NVR ---
  // Office entry gets a MAC (CSV-style) to prove MAC fallback when the
  // scan has no serial for it.
  entries[4].mac='6C:F1:7E:00:00:05';
  const scan=[
    {ip:'192.168.1.101',serial:'SER-GATE-001',mac:'94:E1:AC:00:00:01',name:'Gate Camera',model:'DS-2CD2043G2-I',status:'Online'},
    {ip:'192.168.1.150',serial:'SER-PARK-002',mac:'94:E1:AC:00:00:02',name:'Parking Camera',model:'DS-2CD2143G2-I',status:'Online'},
    {ip:'192.168.1.105',serial:'',mac:'6c-f1-7e-00-00-05',name:'Office Camera',model:'IPC3245',status:'Online'},
    {ip:'192.168.1.180',serial:'SER-NEW-009',mac:'94:E1:AC:00:00:09',name:'New Camera',model:'DS-2CD2387G2-L',status:'Online'}
  ];
  const r=a.compare(entries,scan);
  assert.deepEqual(r.totals,{network:4,nvr:5,capacityTotal:5,matched:2,ipChanged:2,notInNvr:1,notOnNetwork:1,duplicate:1,sameIp:0,scanDone:true,live:4,offline:1,empty:0,capacity:5},
    JSON.stringify(r.totals));
  const byCat={};r.rows.forEach(x=>{(byCat[x.category]=byCat[x.category]||[]).push(x);});
  // IP Changed shows old -> new with NVR/channel
  const park=byCat['IP Changed'].find(x=>x.serial==='SER-PARK-002');
  assert.ok(park&&park.oldIp==='192.168.1.102'&&park.newIp==='192.168.1.150',JSON.stringify(park));
  assert.ok(park.detail.includes('192.168.1.102 -> 192.168.1.150'));
  assert.ok(park.detail.includes('NVR 1 channel 2'));
  // Duplicate: same serial in 2 NVRs, where listed
  assert.equal(r.duplicates.length,1);
  assert.equal(r.duplicates[0].kind,'serial');
  assert.deepEqual(r.duplicates[0].where,['NVR 1 Ch 1','NVR 2 Ch 1']);
  // Duplicate detail: name once (no "Copy", no joined names), clear NVR line
  const dup=byCat['Duplicate'][0];
  assert.equal(dup.name,'Gate Camera',JSON.stringify(dup));
  assert.equal(dup.detail,'Reason: Serial Number is the same (SER-GATE-001). This camera is in 2 NVRs: NVR 1 Ch 1, NVR 2 Ch 1');
  assert.equal(dup.nvrCount,2);
  assert.ok(!JSON.stringify(dup).includes('Copy'),JSON.stringify(dup));
  // dynamic count: same serial in 3 NVRs
  const r3=a.compare([
    {nvr:'NVR 1',channel:'1',ip:'10.0.0.1',name:'Gate Camera',model:'M',serial:'SER-DUP'},
    {nvr:'NVR 2',channel:'5',ip:'10.0.0.2',name:'Gate Camera Copy',model:'M',serial:'SER-DUP'},
    {nvr:'NVR 4',channel:'9',ip:'10.0.0.3',name:'Gate Camera (Copy)',model:'M',serial:'SER-DUP'}
  ],[]);
  const dup3=r3.rows.find(x=>x.category==='Duplicate');
  assert.equal(dup3.name,'Gate Camera');
  assert.equal(dup3.detail,'Reason: Serial Number is the same (SER-DUP). This camera is in 3 NVRs: NVR 1 Ch 1, NVR 2 Ch 5, NVR 4 Ch 9');
  // Total Report Duplicate sheet: name once + same line
  const sheets=a.totalReportSheets([],entries,r,{});
  const dupSheet=sheets.find(x=>x.name==='Duplicate-IP Changed');
  const dupRow=dupSheet.rows.find(x=>x[0]==='Duplicate');
  assert.equal(dupRow[1],'NVR 1 Ch 1, NVR 2 Ch 1',JSON.stringify(dupRow));
  assert.equal(dupRow[2],'Gate Camera');
  assert.equal(dupRow[6],'Reason: Serial Number is the same (SER-GATE-001). This camera is in 2 NVRs: NVR 1 Ch 1, NVR 2 Ch 1');
  // Missing + not-in-NVR
  assert.equal(byCat['In NVR Not on Network'][0].serial,'SER-STORE-003');
  assert.equal(byCat['On Network Not in NVR'][0].ip,'192.168.1.180');
  // MAC fallback match
  const office=byCat['Matched Online'].find(x=>x.name==='Office Camera');
  assert.ok(office&&office.matchBy==='MAC',JSON.stringify(office));
  // summary + CSV export + filter/search
  const sum=a.summaryText(r);
  assert.ok(sum.includes('Matched Online 2')&&sum.includes('IP Changed 2')&&sum.includes('Duplicate 1'),sum);
  const csvOut=a.toCsv(r);
  assert.ok(csvOut.startsWith('Category,NVR,Channel,Name,Model,Serial Number,MAC,Old IP,New/Network IP'));
  assert.ok(csvOut.includes('IP Changed,NVR 1,2,Parking Camera'));
  assert.ok(csvOut.includes('Duplicate,NVR 1 + NVR 2,1 + 1,Gate Camera'));
  assert.ok(csvOut.includes('Reason: Serial Number is the same (SER-GATE-001). This camera is in 2 NVRs: NVR 1 Ch 1, NVR 2 Ch 1'));
  assert.ok(!csvOut.includes('Copy'),csvOut);
  assert.equal(a.filterRows(r.rows,'IP Changed','').length,2);
  assert.equal(a.filterRows(r.rows,'All','SER-STORE').length,1);
  assert.equal(a.filterRows(r.rows,'All','192.168.1.180').length,1);
  // manual scan paste
  const man=a.parseScanText('IP,Serial,MAC,Name,Model\n10.0.0.9,SER-M1,94:E1:AC:00:00:19,Manual Cam,DS-2CD');
  assert.equal(man.length,1);assert.equal(man[0].serial,'SER-M1');
  // simulated sample is labelled and covers every category
  const sim=a.simulatedData();assert.equal(sim.simulated,true);
  const sr=a.compare(sim.entries,sim.scan);
  a.CATEGORIES.filter(c=>c!=='Same IP').forEach(c=>assert.ok(sr.rows.some(x=>x.category===c),'sim missing '+c));

  // --- AinV Ai command "nvr compare karo" opens section + summary ---
  const els={};
  function mkEl(){return {style:{},classList:{add(){},remove(){},toggle(){}},setAttribute(){},
    getAttribute(){return null;},addEventListener(){},querySelectorAll(){return[];},
    querySelector(){return null;},appendChild(c){this.children.push(c);},insertBefore(){},closest(){return null;},
    textContent:'',innerHTML:'',value:'',children:[],scrollTop:0,scrollHeight:0};}
  const sandbox={console,setTimeout,clearTimeout,setInterval,clearInterval,Promise,JSON,Math,
    Date,RegExp,String,Number,Array,Object,fetch:()=>Promise.reject(new Error('offline')),
    navigator:{},location:{protocol:'https:'},
    localStorage:{getItem:()=>null,setItem(){},removeItem(){}}};
  sandbox.window=sandbox;sandbox.self=sandbox;
  sandbox.document={getElementById:id=>els[id]||(els[id]=mkEl()),querySelectorAll:()=>[],
    querySelector:()=>null,createElement:()=>mkEl(),addEventListener(){},
    readyState:'complete',body:mkEl(),documentElement:mkEl()};
  let opened=0;
  sandbox.AinViewNvrCompare={open(){opened++;return 'NVR Compare: 4 devices on the network, 5 channel. Matched Online 2, IP Changed 2, On Network Not in NVR 1, In NVR Not on Network 1, Duplicate 1.';}};
  vm.createContext(sandbox);
  vm.runInContext(fs.readFileSync('assistant.js','utf8'),sandbox);
  sandbox.AinVAi.handle('nvr compare karo');
  assert.equal(opened,1,'AinV Ai did not open NVR Compare');
  const log=((els.ainvLog&&els.ainvLog.children)||[]).map(c=>c.innerHTML||'').join(' ');
  assert.ok(log.includes('Matched Online 2')&&log.includes('Duplicate 1'),
    'summary not in chat: '+log.slice(0,300));
  console.log('nvr compare js ok');
})().catch(e=>{console.error(e);process.exit(1);});
"""
node = subprocess.run(["node", "-e", node_script, xlsx_path],
                      cwd=ROOT, capture_output=True, text=True, timeout=60)
assert node.returncode == 0, node.stdout + node.stderr
print(node.stdout.strip())
print("PASS test_nvr_compare")
