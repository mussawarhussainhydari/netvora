#!/usr/bin/env python3
"""Embed site_vault.js into app.py (laptop) and MainActivity.java (Android).

site_vault.js is the single source. Run after editing it:
    python3 tools/sync_site_vault.py
Markers must already exist in both target files.
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
VAULT = (ROOT / "site_vault.js").read_text(encoding="utf-8")
if "</script" in VAULT.lower():
    sys.exit("site_vault.js must not contain a closing script tag")
if '"""' in VAULT:
    sys.exit('site_vault.js must not contain triple double quotes')


def replace_between(path, start, end, body):
    text = path.read_text(encoding="utf-8")
    pattern = re.compile(re.escape(start) + r".*?" + re.escape(end), re.S)
    if not pattern.search(text):
        sys.exit(f"markers not found in {path}")
    path.write_text(pattern.sub(lambda _: start + body + end, text, count=1), encoding="utf-8")
    print(f"synced {path.relative_to(ROOT)}")


# Laptop: raw triple-quoted HTML string, JS goes in verbatim.
replace_between(
    ROOT / "app.py",
    "<script>/*SITE_VAULT_START*/",
    "/*SITE_VAULT_END*/",
    "\n" + VAULT + "\n",
)

# Android: one Java string literal per JS line. A non-constant separator call every 200 lines keeps the concatenated HTML string under the Java 64KB constant limit.
java_lines = []
# The vault JS spans html2()..html5() in MainActivity. Insert the method
# boundaries here, inside the synced region, or every sync deletes them
# and the Android build fails (html3/html4/html5 missing) — the .32/.35 bug.
boundary = 3
for index, line in enumerate(VAULT.split("\n")):
    if index and index % 500 == 0 and boundary <= 5:
        java_lines[-1] = java_lines[-1] + ";"
        java_lines.append("    }")
        java_lines.append(f"    private String html{boundary}() {{")
        boundary += 1
        escaped = line.replace("\\", "\\\\").replace('"', '\\"')
        java_lines.append(f'            return "{escaped}\\n"')
        continue
    if index and index % 200 == 0:
        java_lines.append("        + siteVaultSeparator()")
    escaped = line.replace("\\", "\\\\").replace('"', '\\"')
    java_lines.append(f'            + "{escaped}\\n"')
if boundary != 6:
    sys.exit(f"expected html3/html4/html5 boundaries, inserted up to html{boundary - 1}")
java_body = "\n" + "\n".join(java_lines) + "\n            "
replace_between(
    ROOT / "android/app/src/main/java/com/netvora/app/MainActivity.java",
    '            + "<script>" /*SITE_VAULT_START*/',
    '/*SITE_VAULT_END*/ + "</script>"',
    java_body,
)
