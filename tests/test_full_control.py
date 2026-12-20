import pathlib, sys
R = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R))
import full_control as fc

# version
assert 'VERSION = "1.5.12.38"' in (R/"app.py").read_text()
assert "VERSION_CODE = 300" in (R/"app.py").read_text()
assert "versionCode 300" in (R/"android/app/build.gradle").read_text()

# whitelist + clamp
a, err = fc.validate_action({"action": "click", "x": 5000, "y": -5, "target": "OK"}, 1920, 1080)
assert not err and a["x"] == 1919 and a["y"] == 0, a
a, err = fc.validate_action({"action": "shell", "cmd": "del /q *"})
assert a is None and "allowed" in err
a, err = fc.validate_action({"action": "key", "keys": "ctrl+alt+delete"})
assert not err, err
a, err = fc.validate_action({"action": "key", "keys": "win+r"})
assert not err
a, err = fc.validate_action({"action": "open_app", "app": "notepad; rm -rf"})
assert a is None
a, err = fc.validate_action({"action": "type", "text": "Salam", "target": "Notepad"})
assert not err and not a["dangerous"]
a, err = fc.validate_action({"action": "click", "x": 1, "y": 1, "target": "Delete button"})
assert a["dangerous"]

# execute with mock executor: confirm gate, log, steps, stop
done = []
fc.start("test")
r = fc.execute({"action": "click", "x": 500, "y": 500, "target": "Delete"},
               executor=lambda a: done.append(a) or {"ok": True})
assert r["need_confirm"] and not done, r
r = fc.execute({"action": "click", "x": 500, "y": 500, "target": "Delete"},
               confirm=True, executor=lambda a: done.append(a) or {"ok": True})
assert r["ok"] and len(done) == 1 and r["steps"] == 1, r
r = fc.execute({"action": "done", "message": "ho gaya"},
               executor=lambda a: {"ok": True})
assert r["done"]
r = fc.execute({"action": "click", "x": 1, "y": 1},
               executor=lambda a: {"ok": True})
assert r["stopped"], r

# step limit
fc.start("limit")
for i in range(fc.MAX_STEPS):
    r = fc.execute({"action": "wait"}, executor=lambda a: {"ok": True})
    assert r["ok"], r
r = fc.execute({"action": "wait"}, executor=lambda a: {"ok": True})
assert r["stopped"]

# screenshot off-Windows is honest; no fake control
if not fc.IS_WIN:
    assert not fc.capture_screenshot()["ok"]

# JS copies in sync + safety strings, no vault password to Gemini
for f in ("assistant.js", "net_tools.py",
          "android/app/src/main/java/com/netvora/app/AssistantFeatures.java"):
    s = (R/f).read_text()
    for needle in ("fcPanelHtml", "fcStop", "STOP", "fcConfirm",
                   "Full Control is only on the laptop",
                   "password kabhi nahi bheje"):
        assert needle in s, (f, needle)
    assert "1.5.12.38" in s or "ainvSettingsBack" in s, f
print("test_full_control PASS")
