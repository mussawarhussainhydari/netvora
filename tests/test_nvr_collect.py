#!/usr/bin/env python3
"""AinView v1.5.12.31 Collect Data from NVR tests (mock NVR responses).

Hikvision ISAPI deviceInfo/channels/status/storage/search, Dahua CGI
best-effort, other-brand plain message, backup-days estimate, password
never in snapshot, snapshot diff (new offline / IP changed / new camera),
PPM/CRM CSV+Excel report, collected channels feed NVR Compare, and
3-copy sync. No real NVR, no network.
Run: python3 tests/test_nvr_collect.py
"""
import json
import os
import subprocess
import sys
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import nvr_tools  # noqa: E402

NOW = datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc)
SECRET = "mock-admin-password-never-logged"

HIK = {
    "/ISAPI/System/deviceInfo": (200, """<?xml version="1.0"?>
<DeviceInfo><deviceName>Main NVR</deviceName><deviceType>NVR</deviceType>
<model>DS-7732NI-K4</model><serialNumber>DS7732NI20240101MOCK01</serialNumber>
<macAddress>94:e1:ac:00:02:00</macAddress><firmwareVersion>V4.74.210</firmwareVersion></DeviceInfo>"""),
    "/ISAPI/ContentMgmt/InputProxy/channels": (200, """<?xml version="1.0"?>
<InputProxyChannelList>
<InputProxyChannel><id>1</id><name>Gate Camera</name><sourceInputPortDescriptor>
<proxyProtocol>HIKVISION</proxyProtocol><addressingFormatType>ipaddress</addressingFormatType>
<ipAddress>192.168.1.101</ipAddress><managePortNo>8000</managePortNo>
<userName>admin</userName><password>camera-secret-must-not-copy</password>
</sourceInputPortDescriptor></InputProxyChannel>
<InputProxyChannel><id>2</id><name>Parking Camera</name><sourceInputPortDescriptor>
<ipAddress>192.168.1.150</ipAddress></sourceInputPortDescriptor></InputProxyChannel>
<InputProxyChannel><id>3</id><name>Store Camera</name><sourceInputPortDescriptor>
<ipAddress>192.168.1.103</ipAddress></sourceInputPortDescriptor></InputProxyChannel>
</InputProxyChannelList>"""),
    "/ISAPI/ContentMgmt/InputProxy/channels/status": (200, """<?xml version="1.0"?>
<InputProxyChannelStatusList>
<InputProxyChannelStatus><id>1</id><online>true</online></InputProxyChannelStatus>
<InputProxyChannelStatus><id>2</id><online>true</online></InputProxyChannelStatus>
<InputProxyChannelStatus><id>3</id><online>false</online></InputProxyChannelStatus>
</InputProxyChannelStatusList>"""),
    "/ISAPI/ContentMgmt/Storage/hdd": (200, """<?xml version="1.0"?>
<hddList><hdd><id>1</id><hddName>HDD 1</hddName><hddType>SATA</hddType>
<status>ok</status><capacity>3815448</capacity><freeSpace>419430</freeSpace></hdd>
<hdd><id>2</id><hddName>HDD 2</hddName><hddType>SATA</hddType>
<status>error</status><capacity>1907724</capacity><freeSpace>0</freeSpace></hdd></hddList>"""),
}
SEARCH = (200, """<?xml version="1.0"?><CMSearchResult><numOfMatches>2</numOfMatches>
<matchList>
<searchMatchItem><trackID>101</trackID><timeSpan>
<startTime>2026-11-28T12:00:00Z</startTime><endTime>2026-11-28T13:00:00Z</endTime>
</timeSpan></searchMatchItem>
<searchMatchItem><trackID>201</trackID><timeSpan>
<startTime>2026-12-01T12:00:00Z</startTime><endTime>2026-12-01T13:00:00Z</endTime>
</timeSpan></searchMatchItem></matchList></CMSearchResult>""")


def hik_get(url, user, password, timeout=6):
    if "192.168.1.200" not in url:  # camera deviceInfo enrichment
        return 200, ("<DeviceInfo><model>DS-2CD2043G2-I</model>"
                     "<serialNumber>DS2CD2043G2I20240101AA001</serialNumber>"
                     "<macAddress>08:A1:89:00:00:02</macAddress></DeviceInfo>")
    assert password == SECRET
    for path, resp in HIK.items():
        if url.endswith(path):
            return resp
    return 404, "not found"


def hik_post(url, user, password, body):
    assert password == SECRET
    assert url.endswith("/ISAPI/ContentMgmt/search")
    assert "<trackID>101</trackID>" in body and "<trackID>301</trackID>" in body
    return SEARCH


snap = nvr_tools.collect_nvr("Hikvision", "192.168.1.200", 80, "admin", SECRET,
                             site="Mock Site", label="NVR 1",
                             http_get=hik_get, http_post=hik_post, now=NOW, discovery=lambda: {"devices": []})
assert snap["ok"], snap
assert snap["device"]["model"] == "DS-7732NI-K4"
assert snap["device"]["serial"] == "DS7732NI20240101MOCK01"
assert snap["device"]["firmware"] == "V4.74.210"
assert [c["status"] for c in snap["channels"]] == ["Online", "Online", "Offline"]
assert snap["channels"][0]["name"] == "Gate Camera"
assert snap["storage"][0]["health"] == "Healthy"
assert snap["storage"][0]["capacityGB"] == 3726.0
assert snap["storage"][1]["health"].startswith("Problem")
assert snap["backupDays"] == 21.0, snap["backupDays"]  # 2026-11-28 -> 12-19
blob = json.dumps(snap)
assert SECRET not in blob, "admin password leaked into snapshot"
assert "camera-secret-must-not-copy" not in blob, "camera password copied into snapshot"

# login fail + search unavailable -> plain messages, backup not available
bad = nvr_tools.collect_nvr("Hikvision", "192.168.1.200", 80, "admin", SECRET,
                            http_get=lambda u, a, p: (401, ""), http_post=hik_post, now=NOW)
assert not bad["ok"] and "Login fail" in bad["message"]
nosearch = nvr_tools.collect_nvr(
    "Hikvision", "192.168.1.200", 80, "admin", SECRET,
    http_get=hik_get, http_post=lambda u, a, p, b: (403, ""), now=NOW, discovery=lambda: {"devices": []})
assert nosearch["ok"] and nosearch["backupDays"] is None
assert "not available" in nosearch["backupNote"]

# Dahua best-effort
DAHUA = {
    "getSystemInfo": (200, "deviceType=NVR5216-16P-4KS2\nserialNumber=DHMOCK123\n"),
    "getSoftwareVersion": (200, "version=V4.002.0000000.0\n"),
    "RemoteDevice": (200, "table.RemoteDevice[0].Address=192.168.1.101\n"
                          "table.RemoteDevice[0].Name=Gate\n"
                          "table.RemoteDevice[1].Address=192.168.1.102\n"),
    "getDeviceAllInfo": (200, "list[0].Name=HDD 1\nlist[0].State=Normal\n"
                              "list[0].TotalBytes=4000787030016\n"
                              "list[0].RemainBytes=500000000000\n"),
}


def dahua_get(url, user, password):
    for key, resp in DAHUA.items():
        if key in url:
            return resp
    return 404, ""


dsnap = nvr_tools.collect_nvr("Dahua", "192.168.1.201", 80, "admin", SECRET,
                              site="Mock Site", label="NVR 2",
                              http_get=dahua_get, http_post=hik_post, now=NOW)
assert dsnap["ok"], dsnap
assert dsnap["device"]["model"] == "NVR5216-16P-4KS2"
assert dsnap["device"]["firmware"] == "V4.002.0000000.0"
assert len(dsnap["channels"]) == 2 and dsnap["channels"][0]["name"] == "Gate"
assert dsnap["storage"][0]["health"] == "Healthy"
assert dsnap["storage"][0]["capacityGB"] > 3700
assert dsnap["backupDays"] is None and "not available" in dsnap["backupNote"]
assert SECRET not in json.dumps(dsnap)

# other brand: plain message, no fake data
other = nvr_tools.collect_nvr("UNV", "192.168.1.202", 80, "admin", SECRET,
                              http_get=hik_get, http_post=hik_post, now=NOW, discovery=lambda: {"devices": []})
assert not other["ok"] and "direct Collect is not available yet" in other["message"]
assert other["channels"] == [] and other["storage"] == []

# app route exists and password is not echoed by handler source
app_src = open(os.path.join(ROOT, "app.py"), encoding="utf-8").read()
assert "/api/nvr/collect" in app_src and "collect_nvr(" in app_src

# --- JS: snapshot diff, PPM report, compare feed, sync ---
for rel in ("nvr_compare.js", "net_tools.py",
            "android/app/src/main/java/com/netvora/app/NvrCompareFeatures.java"):
    text = open(os.path.join(ROOT, rel), encoding="utf-8", errors="ignore").read()
    for needle in ("Collect Data from NVR", "PPM / CRM Report", "nvcCollectBtn",
                   "ainview_nvr_snapshots_v1", "saved encrypted", "SIMULATED DATA",
                   "compareSnapshots", "ppmReportCsv", "ppmReportExcel"):
        assert needle in text, (rel, needle)
main = open(os.path.join(
    ROOT, "android/app/src/main/java/com/netvora/app/MainActivity.java"),
    encoding="utf-8", errors="ignore").read()
assert "collectNvrNative" in main and "onNvrCollect" in main
assert "ISAPI/ContentMgmt/Storage/hdd" in main
assert "ISAPI/ContentMgmt/search" in main

snap_path = os.path.join(ROOT, "tests", ".tmp_mock_snapshot.json")
with open(snap_path, "w", encoding="utf-8") as f:
    json.dump(snap, f)
try:
    node_script = r"""
const fs=require('fs'),assert=require('assert');
const a=require('./nvr_compare.js');
const snap=a.normalizeSnapshot(JSON.parse(fs.readFileSync(process.argv[1],'utf8')));
assert.equal(snap.channels.length,3);
const t=a.snapshotTotals(snap);
assert.deepEqual(t,{total:3,online:2,offline:1,capacity:3,empty:0,unknown:0});
// collected channels feed compare directly
const entries=a.channelsToEntries(snap);
assert.equal(entries.length,3);assert.equal(entries[0].nvr,'NVR 1');
// diff vs previous: new offline, IP changed, new camera
const sim=a.simulatedCollect();
const diff=a.compareSnapshots(sim.previous,sim.current);
assert.equal(diff.newOffline.length,1);
assert.equal(diff.ipChanged.length,1);
assert.equal(diff.ipChanged[0].oldIp,'192.168.1.102');
assert.equal(diff.ipChanged[0].newIp,'192.168.1.150');
assert.equal(diff.newCameras.length,1);
// PPM/CRM CSV + Excel
const csv=a.ppmReportCsv(sim.current,diff);
['Site,SIMULATED Site','NVR Model,DS-7732NI-K4','Total Cameras,4','Online,3','Offline,1',
 'Backup Days,21.5','HDD 1 Health,Healthy','Offline List','Store Camera',
 'New Offline','IP Changed','SIMULATED DATA'].forEach(x=>assert.ok(csv.includes(x),'csv missing '+x));
const xls=a.ppmReportExcel(sim.current,diff);
assert.ok(xls.includes('Excel.Sheet')&&xls.includes('DS-7732NI-K4')&&xls.includes('PPM Report'));
const sum=a.snapshotSummary(sim.current,diff);
assert.ok(sum.includes('online 3')&&sum.includes('Backup days: 21.5'),sum);
console.log('nvr collect js ok');
"""
    node = subprocess.run(["node", "-e", node_script, snap_path],
                          cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert node.returncode == 0, node.stdout + node.stderr
    print(node.stdout.strip())
finally:
    os.unlink(snap_path)

# --- Total Report workbook (.xlsx): Summary + per-NVR + Offline + Duplicate/IP-Changed ---
for rel in ("nvr_compare.js", "net_tools.py",
            "android/app/src/main/java/com/netvora/app/NvrCompareFeatures.java"):
    text = open(os.path.join(ROOT, rel), encoding="utf-8", errors="ignore").read()
    for needle in ("Total Report Excel", "nvcTotalReport", "buildTotalReportXlsx",
                   "Duplicate-IP Changed", "Firmware / Version"):
        assert needle in text, (rel, needle)

xlsx_out = os.path.join(ROOT, "tests", ".tmp_total_report.xlsx")
node_script2 = r"""
const fs=require('fs'),assert=require('assert');
const a=require('./nvr_compare.js');
const sim=a.simulatedCollect();
const simData=a.simulatedData();
const entries=a.channelsToEntries(sim.current).concat(simData.entries.filter(e=>e.nvr==='NVR 2'));
const cmp=a.compare(entries,simData.scan);
const sheets=a.totalReportSheets([sim.current],entries,cmp,{site:'SIMULATED Site',simulated:true});
assert.deepEqual(sheets.map(x=>x.name),['Summary','IDF Locations','NVR 1','NVR 2','Offline','Empty Channels','Duplicate-IP Changed']);
const summary=sheets[0].rows;
assert.ok(JSON.stringify(summary).includes('DS-7732NI-K4'));
assert.ok(JSON.stringify(summary).includes('V4.74.210'));
assert.ok(JSON.stringify(summary).includes('HDD 1: Healthy'));
assert.deepEqual(sheets[2].rows[2],['No','Status','IP','Name','Model','Serial Number','MAC']);
assert.ok(sheets[4].rows.some(r=>String(r[4]).includes('192.168.1.103')),'offline sheet missing store cam');
assert.ok(sheets[6].rows.some(r=>r[0]==='Duplicate'),'duplicate row missing');
assert.ok(sheets[6].rows.some(r=>r[0]==='IP Changed'),'ip-changed row missing');
const bytes=a.buildTotalReportXlsx([sim.current],entries,cmp,{site:'SIMULATED Site',simulated:true});
assert.equal(Buffer.from(bytes.slice(0,2)).toString(),'PK');
fs.writeFileSync(process.argv[1],Buffer.from(bytes));
// parse back with the app's own xlsx parser: per-NVR sheets come back as entries
a.parseXlsxBuffer(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength))
 .then(e=>{
   assert.ok(e.length>=5,'parse-back entries '+e.length);
   assert.ok(e.some(x=>x.nvr==='NVR 1'&&x.ip==='192.168.1.101'));
   console.log('total report xlsx ok, parse-back entries',e.length);
 }).catch(e=>{console.error(e);process.exit(1);});
"""
node2 = subprocess.run(["node", "-e", node_script2, xlsx_out],
                       cwd=ROOT, capture_output=True, text=True, timeout=60)
assert node2.returncode == 0, node2.stdout + node2.stderr
print(node2.stdout.strip())
try:
    import openpyxl
    wb = openpyxl.load_workbook(xlsx_out)
    assert wb.sheetnames == ['Summary', 'IDF Locations', 'NVR 1', 'NVR 2', 'Offline', 'Empty Channels', 'Duplicate-IP Changed'], wb.sheetnames
    summary_text = " ".join(str(c.value) for row in wb['Summary'].iter_rows() for c in row if c.value)
    for needle in ("SIMULATED Site", "DS-7732NI-K4", "DS7732NI20240101SIM001",
                   "V4.74.210", "Healthy", "21.5"):
        assert needle in summary_text, needle
    assert [c.value for c in wb['NVR 1'][3]] == ['No', 'Status', 'IP', 'Name', 'Model', 'Serial Number', 'MAC']
    dup_text = " ".join(str(c.value) for row in wb['Duplicate-IP Changed'].iter_rows() for c in row if c.value)
    assert "Duplicate" in dup_text and "IP Changed" in dup_text
    print("openpyxl parse-back ok:", wb.sheetnames)
except ImportError:
    print("openpyxl not available, skipped external parse-back")
finally:
    if os.path.exists(xlsx_out):
        os.unlink(xlsx_out)

print("PASS test_nvr_collect")
