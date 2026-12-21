#!/usr/bin/env python3
"""Verify site_vault.js is embedded verbatim in app.py and MainActivity.java,
and that existing pages/version wiring are still present. No network, no data."""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
vault = (ROOT / "site_vault.js").read_text(encoding="utf-8")
app = (ROOT / "app.py").read_text(encoding="utf-8")
java = (ROOT / "android/app/src/main/java/com/netvora/app/MainActivity.java").read_text(encoding="utf-8")
gradle = (ROOT / "android/app/build.gradle").read_text(encoding="utf-8")
version = (ROOT / "version.json").read_text(encoding="utf-8")

failures = []


def check(name, ok):
    print(("PASS " if ok else "FAIL ") + name)
    if not ok:
        failures.append(name)


m = re.search(r"/\*SITE_VAULT_START\*/\n(.*?)\n/\*SITE_VAULT_END\*/", app, re.S)
check("app.py embeds site_vault.js verbatim", bool(m) and m.group(1) == vault.rstrip("\n") or bool(m) and m.group(1).strip() == vault.strip())

jm = re.search(r"/\*SITE_VAULT_START\*/(.*?)/\*SITE_VAULT_END\*/", java, re.S)
lines = []
if jm:
    for raw in jm.group(1).splitlines():
        lm = re.match(r'\s*(?:\+|return) "(.*)\\n";?$', raw)
        if lm:
            lines.append(lm.group(1).replace('\\"', '"').replace("\\\\", "\\"))
check("MainActivity.java embeds site_vault.js verbatim", "\n".join(lines).strip() == vault.strip())

for token in ["Device Management", "Saved Devices", "NVR Camera Passwords", "Device Reset",
              "Calculator", "Check Update", "Site Vault", "Start IP", "End IP"]:
    check(f"Android UI still has {token}", token in java)
for token in ["Device Management", "Site Memory", "NVR Camera Passwords", "Device Reset",
              "Calculator", "Check Update", "Site Vault", "Start IP", "End IP", "SADP / ONVIF"]:
    check(f"Laptop UI still has {token}", token in app)

# v36 perf: LOAD_NO_CACHE + embedded HTML keep old UI from persisting;
# wiping cache/history on every start only slowed startup, so it is gone.
check("Android no-cache preserved", "LOAD_NO_CACHE" in java and "clearCache(true)" not in java)
check("Android back button preserved", "handleBack" in java and "onBackPressed" in java)
check("Android direct APK update preserved", "downloadApk" in java and "canRequestPackageInstalls" in java)
check("version 1.5.12.50 in app.py", 'VERSION = "1.5.12.50"' in app)
check("version 1.5.12.50 in MainActivity", 'CURRENT_VERSION = "1.5.12.50"' in java)
check("versionCode 312 / versionName 1.5.12.50", "versionCode 312" in gradle and 'versionName "1.5.12.50"' in gradle)
check("version.json 1.5.12.50 + v1.5.12.50 urls", '"version":"1.5.12.50"' in version and "releases/download/v1.5.12.50/AinV-Solution.apk" in version
      and "releases/download/v1.5.12.50/AinV-Solution.exe" in version)
check("no plaintext export offered", "plain password file is never exported" in vault)

sys.exit(1 if failures else 0)
