#!/usr/bin/env python3
"""v1.5.12.51 MQB 4 regression (real site evidence 2026-12-21):
NVR1 DS-7732NI-K4 192.168.2.102 total32 live32, NVR2 192.168.2.101
total30 live29 offline1, firmware V4.1.70, HDD hdd1/hdd3/hdd4 Healthy
7452GB. InputProxy gave IP/name/status only (Serial/Model blank) while
the SADP scan had model/serial/MAC. Collect must merge discovery by IP,
ask remaining cameras deviceInfo, auto-save the site by name with both
NVRs merged (no duplicate), and scan/collect/site must persist after
reopen. Simulated NVR/scan only.
Run: python3 tests/test_v50_mqb4_collect.py
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import nvr_tools  # noqa: E402

SECRET = "nvr-admin-secret"


def read(rel):
    return open(os.path.join(ROOT, rel), encoding="utf-8", errors="ignore").read()


def channels_xml(n, base):
    out = ["<InputProxyChannelList>"]
    for i in range(1, n + 1):
        out.append(
            "<InputProxyChannel><id>%d</id><name>R-C%d</name>"
            "<sourceInputPortDescriptor><ipAddress>192.168.2.%d</ipAddress>"
            "<managePortNo>8000</managePortNo><userName>admin</userName>"
            "<password>cam-secret</password></sourceInputPortDescriptor>"
            "</InputProxyChannel>" % (i, i, base + i))
    out.append("</InputProxyChannelList>")
    return "".join(out)


def status_xml(n, offline=()):
    out = ["<InputProxyChannelStatusList>"]
    for i in range(1, n + 1):
        out.append("<InputProxyChannelStatus><id>%d</id><online>%s</online>"
                   "</InputProxyChannelStatus>"
                   % (i, "false" if i in offline else "true"))
    out.append("</InputProxyChannelStatusList>")
    return "".join(out)


HDD = ("<hddList>" + "".join(
    "<hdd><id>%d</id><hddName>hdd%d</hddName><status>ok</status>"
    "<capacity>7630848</capacity><freeSpace>0</freeSpace></hdd>" % (i, i)
    for i in (1, 3, 4)) + "</hddList>")


def make_get(nvr_ip, n, offline=()):
    def get(url, user, password, timeout=6):
        if url.startswith("http://%s:" % nvr_ip):
            assert password == SECRET
            if url.endswith("/ISAPI/System/deviceInfo"):
                return 200, ("<DeviceInfo><deviceName>NVR</deviceName>"
                             "<model>DS-7732NI-K4</model>"
                             "<serialNumber>DS7732NI%s</serialNumber>"
                             "<firmwareVersion>V4.1.70</firmwareVersion>"
                             "<macAddress>08:A1:89:00:00:01</macAddress>"
                             "</DeviceInfo>" % nvr_ip.split(".")[-1])
            if url.endswith("/channels/status"):
                return 200, status_xml(n, offline)
            if url.endswith("/InputProxy/channels"):
                return 200, channels_xml(n, 150)
            if url.endswith("/Storage/hdd"):
                return 200, HDD
            return 404, ""
        # camera deviceInfo: channel login from the NVR entry
        assert password == "cam-secret", password
        ip = url.split("/")[2]
        return 200, ("<DeviceInfo><model>DS-2CD1023G0E-I</model>"
                     "<serialNumber>DS-2CD1023G0E-I20210419AAWRF%s</serialNumber>"
                     "<firmwareVersion>V5.5.801</firmwareVersion>"
                     "<macAddress>08:A1:89:CE:32:39</macAddress></DeviceInfo>"
                     % ip.split(".")[-1])
    return get


def discovery():
    # SADP scan rows like the real MQB 4 scan, missing channel 32 on purpose
    return {"devices": [
        {"ip": "192.168.2.%d" % (150 + i), "brand": "Hikvision",
         "model": "DS-2CD2523G0-I",
         "serial": "DS-2CD2523G0-IS20210506AAWRF86686%03d" % i,
         "mac": "08-a1-89-e3-25-%02x" % i, "firmware": "V5.5.801"}
        for i in range(1, 32)]}


post = lambda u, a, p, b: (403, "")  # backup search unavailable -> honest N/A
snap1 = nvr_tools.collect_nvr("Hikvision", "192.168.2.102", 80, "admin", SECRET,
                              site="mqb 4", label="NVR 1",
                              http_get=make_get("192.168.2.102", 32),
                              http_post=post, discovery=discovery)
assert snap1["ok"], snap1["message"]
assert len(snap1["channels"]) == 32
assert all(c["status"] == "Online" for c in snap1["channels"])
assert all(c["serial"] and c["model"] and c["mac"] for c in snap1["channels"]), \
    [c for c in snap1["channels"] if not c["serial"] or not c["model"]]
assert snap1["channels"][0]["model"] == "DS-2CD2523G0-I"  # from discovery
assert snap1["channels"][31]["model"] == "DS-2CD1023G0E-I"  # deviceInfo fallback
assert [h["health"] for h in snap1["storage"]] == ["Healthy"] * 3
assert snap1["storage"][0]["capacityGB"] == 7452.0
assert snap1["backupDays"] is None and "not available" in snap1["backupNote"]
blob = json.dumps(snap1)
assert SECRET not in blob and "cam-secret" not in blob

snap2 = nvr_tools.collect_nvr("Hikvision", "192.168.2.101", 80, "admin", SECRET,
                              site="mqb 4", label="NVR 2",
                              http_get=make_get("192.168.2.101", 30, offline=(30,)),
                              http_post=post, discovery=discovery)
assert snap2["ok"] and len(snap2["channels"]) == 30
assert sum(c["status"] == "Online" for c in snap2["channels"]) == 29
assert sum(c["status"] == "Offline" for c in snap2["channels"]) == 1

# --- JS: merge, entries, report, auto-save + persistence wiring ---
node = r"""
const a=require(process.argv[1]);
const snap1=JSON.parse(process.argv[2]), snap2=JSON.parse(process.argv[3]);
const scan=[{ip:'192.168.2.151',serial:'DS-2CD2523G0-IS1',model:'DS-2CD2523G0-I',mac:'08-a1-89-e3-25-3c',brand:'Hikvision'}];
let blank=JSON.parse(JSON.stringify(snap1));
blank.channels.forEach(c=>{c.serial='';c.model='';c.mac='';});
let merged=a.mergeSnapshotWithScan(blank,scan);
if(!merged.channels[0].serial||!merged.channels[0].model||!merged.channels[0].mac)
  throw new Error('JS scan merge failed');
let entries=a.channelsToEntries(snap1).concat(a.channelsToEntries(snap2));
if(entries.length!==62)throw new Error('entries '+entries.length);
if(entries.some(e=>!e.serial||!e.model))throw new Error('entry serial/model blank');
let sheets=a.totalReportSheets([snap1,snap2],entries,null,{site:'mqb 4'});
let nvr1=sheets.find(s=>s.name==='NVR 1'), nvr2=sheets.find(s=>s.name==='NVR 2');
if(!nvr1||!nvr2)throw new Error('per-NVR sheets missing');
if(!JSON.stringify(nvr1.rows).includes('DS-2CD2523G0-I'))throw new Error('report model missing');
if(!nvr1.rows[2].includes('MAC'))throw new Error('report MAC column missing');
let ppm=a.ppmReportRows(snap1,null);
if(!JSON.stringify(ppm).includes('Serial Number'))throw new Error('ppm serial missing');
console.log('JS merge/report OK', entries.length);
"""
out = subprocess.run(["node", "-e", node, os.path.join(ROOT, "nvr_compare.js"),
                      json.dumps(snap1), json.dumps(snap2)],
                     capture_output=True, text=True, timeout=60)
assert out.returncode == 0, out.stdout + out.stderr
print(out.stdout.strip())

for rel in ("nvr_compare.js", "net_tools.py",
            "android/app/src/main/java/com/netvora/app/NvrCompareFeatures.java"):
    text = read(rel)
    for needle in ("mergeSnapshotWithScan", "Site saved: ", "saveSite(site)",
                   "device storage is full", "localStorage.getItem(SITES_KEY)!==raw"):
        assert needle in text, (rel, needle)
for rel in ("scanner_table.js", "net_tools.py",
            "android/app/src/main/java/com/netvora/app/ExtraFeatures.java"):
    text = read(rel)
    for needle in ("ainview_last_scan_v1", "persistScan", "restoreScan",
                   "Last scan restored", "Save Selected", "Save Site Data",
                   "saveScanAsSite"):
        assert needle in text, (rel, needle)
main = read("android/app/src/main/java/com/netvora/app/MainActivity.java")
assert "enrichChannelsNative" in main and "setDomStorageEnabled(true)" in main
assert 'CURRENT_VERSION = "1.5.12.51"' in main and "CURRENT_VERSION_CODE = 313" in main
print("PASS v50 MQB4 collect serial/model merge + auto-save + scan persistence wiring")
