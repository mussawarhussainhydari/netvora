#!/usr/bin/env python3
"""Temporary Mode: PIN gate, no-save (normal data untouched), wipe."""
import json, os, subprocess, sys, tempfile, time, urllib.request, urllib.error

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import temporary_mode as tm

def req(path, body=None):
    r = urllib.request.Request("http://127.0.0.1:8765" + path,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=5) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")

def wait_up():
    for _ in range(60):
        try:
            code, _ = req("/api/temp/status")
            if code == 200:
                return True
        except Exception:
            pass
        time.sleep(0.25)
    return False

# unit: hash kabhi plain nahi, galat PIN band, wipe sirf apna folder
h = tm.hash_pin("2468")
assert "2468" not in h and tm.verify_pin("2468", h) and not tm.verify_pin("1111", h)
assert tm.enabled(["--temporary"], {}) and not tm.enabled([], {})
keep = tempfile.mkdtemp(prefix="keep-")
assert tm.wipe_temp_dir(keep) is False and os.path.isdir(keep)
bat = tm.delete_helper_bat(r"C:\Users\x\Downloads\AinV-Solution.exe")
assert "del /f /q" in bat and "AinV-Solution.exe" in bat and "%~f0" in bat

normal = tempfile.mkdtemp(prefix="ainview-normal-")
sentinel = os.path.join(normal, "keep.txt")
open(sentinel, "wb").write(b"NORMAL-DATA")
env = dict(os.environ, AINVIEW_DATA_DIR=normal)
proc = subprocess.Popen([sys.executable, "app.py", "--browser", "--temporary"],
                        cwd=ROOT, env=env, stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT, text=True)
try:
    assert wait_up(), "temp server nahi utha"
    code, st = req("/api/temp/status")
    assert st == {"temporary": True, "pin_set": False, "unlocked": False}, st
    code, d = req("/api/all")
    assert code == 423 and d.get("locked"), (code, d)  # PIN baghair API band
    code, d = req("/api/temp/set-pin", {"pin": "2468", "confirm": "9999"})
    assert not d["ok"]
    code, d = req("/api/temp/set-pin", {"pin": "2468", "confirm": "2468"})
    assert d["ok"], d
    code, d = req("/api/devices", {"name": "Temp Cam", "ip": "192.168.9.9"})
    assert d.get("ok"), d  # session mein save, lekin temp DB mein
    code, d = req("/api/shared-prefs", {"prefs": {"ainv_gemini_key": {"v": "x", "t": 1}}})
    assert d.get("prefs") == {}, d
    code, d = req("/api/update/download", {})
    assert code == 400, (code, d)
    code, d = req("/api/temp/lock", {})
    assert d["ok"]
    code, d = req("/api/all")
    assert code == 423
    code, d = req("/api/temp/unlock", {"pin": "0000"})
    assert not d["ok"], "galat PIN khul gaya"
    code, d = req("/api/temp/unlock", {"pin": "2468"})
    assert d["ok"], d
    # normal data bilkul untouched: sentinel waisa hi, koi nayi file nahi
    assert open(sentinel, "rb").read() == b"NORMAL-DATA"
    assert os.listdir(normal) == ["keep.txt"], os.listdir(normal)
    html = urllib.request.urlopen("http://127.0.0.1:8765/", timeout=5).read().decode()
    assert "AINVIEW_TEMPORARY" in html and "Temporary Mode" in html
    assert html.index("AINVIEW_TEMPORARY") < html.index("<style>")  # storage shim sab se pehle
    code, d = req("/api/temp/exit", {"delete_file": False})
    assert d["ok"]
    proc.wait(timeout=10)
finally:
    if proc.poll() is None:
        proc.kill()

# normal mode: status temporary false, PIN config hash file (plain nahi)
proc = subprocess.Popen([sys.executable, "app.py", "--browser"],
                        cwd=ROOT, env=env, stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT, text=True)
try:
    assert wait_up()
    code, st = req("/api/temp/status")
    assert st == {"temporary": False}, st
    code, d = req("/api/temp/pin-config", {"pin": "1357", "confirm": "1357"})
    assert d["ok"], d
    saved = open(os.path.join(normal, "temp_pin.json"), encoding="utf-8").read()
    assert "1357" not in saved and "pbkdf2$" in saved
    html = urllib.request.urlopen("http://127.0.0.1:8765/", timeout=5).read().decode()
    assert "tempModeCard" in html and "AINVIEW_TEMPORARY=true" not in html
finally:
    proc.kill()

print("test_temporary_mode PASS")
