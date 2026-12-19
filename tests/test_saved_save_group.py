import json, os, pathlib, subprocess, sys, tempfile, time, urllib.request

W = pathlib.Path(__file__).resolve().parent.parent
app = (W / "app.py").read_text()
java = (W / "android/app/src/main/java/com/netvora/app/MainActivity.java").read_text()
for n in ["Save Selected", "saveSelectedBtn", "openSaveSelected", "confirmSaveSelected",
          "saveGroupNamed", "savedGroupName", "savedGroupFilter", "savedGroupsBar",
          "openSavedGroup", "saveSelPanel", "Site / group ka naam", "scanSelBox",
          "toggleScanSel", "confirmSaveScanSelected", "mein save ho gaye",
          "ainview_saved_groups"]:
    assert n in app, f"app.py missing {n}"
    assert n in java, f"MainActivity missing {n}"
assert '"/api/groups"' in app and "device_groups" in app

# live backend: group save persists, devices upserted, /api/all returns group
env = dict(os.environ, AINVIEW_DATA_DIR=tempfile.mkdtemp(prefix="ainview-group-test-"))
proc = subprocess.Popen([sys.executable, "app.py", "--browser"], cwd=W, env=env,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
def call(path, payload=None):
    req = urllib.request.Request("http://127.0.0.1:8765" + path,
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.loads(r.read())
try:
    for _ in range(50):
        try:
            call("/api/version"); break
        except Exception:
            time.sleep(0.2)
    rows = [{"ip": "192.168.1.101", "name": "Cam 1", "type": "Camera", "brand": "Hikvision"},
            {"ip": "192.168.1.102", "name": "Cam 2", "type": "Camera", "brand": "Hikvision"},
            {"ip": "192.168.1.200", "name": "NVR", "type": "NVR", "brand": "Dahua"}]
    r = call("/api/groups", {"name": "Dar Al Buteen", "devices": rows})
    assert r["ok"] and r["count"] == 3 and r["name"] == "Dar Al Buteen", r
    data = call("/api/all")
    ips={d["ip"] for d in data["devices"]}; assert {"192.168.1.101","192.168.1.102","192.168.1.200"} <= ips, ips
    assert data["groups"] and data["groups"][0]["name"] == "Dar Al Buteen", data.get("groups")
    assert data["groups"][0]["ips"] == ["192.168.1.101", "192.168.1.102", "192.168.1.200"]
    # same name again = update, not duplicate; already-saved devices still groupable
    r = call("/api/groups", {"name": "dar al buteen", "devices": rows[:2]})
    assert r["count"] == 2
    data = call("/api/all")
    assert len(data["groups"]) == 1 and len(data["groups"][0]["ips"]) == 2
    # delete prunes group
    call("/api/devices/delete", {"ips": ["192.168.1.101"], "confirm": True})
    data = call("/api/all")
    assert data["groups"][0]["ips"] == ["192.168.1.102"], data["groups"]
finally:
    proc.terminate()
print("test_saved_save_group.py PASS")
