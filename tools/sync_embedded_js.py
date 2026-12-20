#!/usr/bin/env python3
"""Embed assistant.js + nvr_compare.js into desktop net_tools.py and the
Android Java text-block classes. The .js files are the single source.
Run after editing either:
    python3 tools/sync_embedded_js.py
site_vault.js has its own sync: tools/sync_site_vault.py
"""
import pathlib, re, sys
ROOT = pathlib.Path(__file__).resolve().parent.parent

nt_path = ROOT / "net_tools.py"
nt = nt_path.read_text()
nvr = (ROOT / "nvr_compare.js").read_text().strip()
ast = (ROOT / "assistant.js").read_text().strip()
nvr_start = nt.index("/* AinV Solution NVR Compare v")
ast_start = nt.index("/* AinV Ai - inbuilt offline assistant")
extra_end = nt.index("\n'''", ast_start)
nt = nt[:nvr_start] + nvr + "\n" + ast + nt[extra_end:]
nt_path.write_text(nt)
print("synced net_tools.py")

for f, jname in [("assistant.js", "AssistantFeatures.java"),
                 ("nvr_compare.js", "NvrCompareFeatures.java")]:
    jpath = ROOT / "android/app/src/main/java/com/netvora/app" / jname
    java = jpath.read_text()
    src = (ROOT / f).read_text()
    esc = src.replace("\\", "\\\\")
    lines, total = esc.split("\n"), len(esc)
    chunks, cur, cur_len = [], [], 0
    for ln in lines:
        cur.append(ln); cur_len += len(ln) + 1
        if cur_len > total / 3 and len(chunks) < 2:
            chunks.append("\n".join(cur)); cur, cur_len = [], 0
    chunks.append("\n".join(cur))
    if len(chunks) != 3:
        sys.exit(f"{jname}: expected 3 chunks, got {len(chunks)}")
    it = iter(chunks)
    java = re.sub(r'return """\n.*?\n""";',
                  lambda m: 'return """\n' + next(it).rstrip("\n") + '\n""";',
                  java, flags=re.S)
    jpath.write_text(java)
    blocks = re.findall(r'return """\n(.*?)\n""";', java, re.S)
    joined = "".join(b + "\n" for b in blocks).replace("\\\\", "\\")
    assert joined.strip() == src.strip(), jname
    print("synced", jname, [len(c) for c in chunks])
print("embedded JS sync done")
