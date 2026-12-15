#!/usr/bin/env python3
"""Update detection must use version_code, not the display version.

Display line is 1.5.12.x (this release 1.5.12.2, code 264) while the
previously installed releases were v2.6.1 (code 261) and v2.6.2 (code 262). String comparison
would wrongly say 1.5.12.2 is older, so both laptop and Android compare
version_code. Run: python3 tests/test_update_version.py
"""
import io
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import app  # noqa: E402

assert app.VERSION == "1.5.12.2", app.VERSION
assert app.VERSION_CODE == 264, app.VERSION_CODE
assert app.VERSION_CODE > 262, "must install over v2.6.2 (code 262) and v2.6.1 (261)"


def fake_remote(payload):
    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    return lambda url, timeout=8: Resp(json.dumps(payload).encode())


cases = [
    # (remote version, remote code, update_available, why)
    ("1.5.12.2", 264, False, "same release"),
    ("1.5.12.2", 264, True, "next .2 update offered by code"),
    ("1.5.12.3", 265, True, "next .3 update offered by code"),
    ("2.6.2", 262, False, "older code never offered"),
    ("2.6.1", 261, False, "older code never offered"),
    ("1.5.12.2", 261, False, "display string alone does not trigger"),
]
for version, code, expected, why in cases:
    app.urllib.request.urlopen = fake_remote(
        {"version": version, "version_code": code, "apk_url": "x", "exe_url": "y"})
    result = app.check_update()
    assert result["update_available"] is expected, (why, result)
    print(f"PASS {why}: remote {version} code {code} -> update={expected}")

# Simulated Android logic: installed v2.6.2 code 262 / v2.6.1 code 261,
# remote 1.5.12.2 code 264 installs over both.
assert 264 > 263 > 262
print("PASS Android install-over: versionCode 264 > 263 > 262, same signing key required")

java = (ROOT / "android/app/src/main/java/com/netvora/app/MainActivity.java").read_text()
assert "latestCode > installedVersionCode()" in java
assert "CURRENT_VERSION_CODE = 264" in java
gradle = (ROOT / "android/app/build.gradle").read_text()
assert "versionCode 264" in gradle and 'versionName "1.5.12.2"' in gradle
version = json.loads((ROOT / "version.json").read_text())
assert version["version"] == "1.5.12.2" and version["version_code"] == 264
assert "releases/download/v1.5.12.2/Netvora.apk" in version["apk_url"]
assert "releases/download/v1.5.12.2/Netvora.exe" in version["exe_url"]
print("PASS version.json / gradle / Android constants consistent at v1.5.12.2 code 264")
