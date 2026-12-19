#!/usr/bin/env python3
"""NVR Compare clean section-card UI (Mussawar redesign feedback 2026-12-19).

Cards tap -> detail list; per-NVR cards; 4 option buttons each open one
panel; stacked full-width form fields; no long paragraphs; no wide table.
Run: python3 tests/test_nvr_compare_ui.py
"""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(rel):
    return open(os.path.join(ROOT, rel), encoding="utf-8", errors="ignore").read()


for rel in ("nvr_compare.js", "net_tools.py",
            "android/app/src/main/java/com/netvora/app/NvrCompareFeatures.java"):
    text = read(rel)
    for needle in (
        # clickable summary cards
        "nvc-card", "Total Camera", "data-nvc-kind",
        "'live'", "'offline'", "Duplicate", "IP Changed",
        "Not in NVR", "Not on Network",
        # per-NVR cards
        "nvc-nvr", "nvcPerNvr", "Camera '+g.total",
        "Live '+g.live", "Offline '+g.offline",
        # 4 option buttons + own panels
        "nvcOpt-import", "nvcOpt-collect", "nvcOpt-scan", "nvcOpt-report",
        "nvcPanel-import", "nvcPanel-collect", "nvcPanel-scan", "nvcPanel-report",
        "Import Excel", "Collect from NVR", "Scan Compare", "Total Report Excel",
        # stacked full-width fields + card detail list
        "nvc-field", "nvc-item", "nvcDetailTitle",
        "<span>IP</span>", "<span>Serial</span>", "<span>Model</span>",
    ):
        assert needle in text, (rel, needle)
    # old clutter gone: wide table + long explanation paragraphs
    assert "min-width:920px" not in text, rel
    assert "Match pehle <b>Serial Number</b> se, phir <b>MAC</b>" not in text, rel
    assert "model, serial, firmware, saare channel" not in text, rel
    assert "nvcCategory" not in text, rel

js = read("nvr_compare.js")
# one short subtitle line only
# separate pages: main short, card tap = detail page, options = own pages
for needle in ("nvcView-main", "nvcView-detail", "data-nvc-back",
               "state.page='detail'", "state.page=name", "state.page='main'",
               "nvc-back", "nvc-page-title"):
    assert needle in js, needle
assert "details neeche khul" not in js
assert "scrollIntoView" not in js
# panels: only chosen option open
assert "state.page===name?'block':'none'" in js
# duplicate detail: name once + "This camera is in N NVR mein hai" line, no Copy name
assert "This camera is in '+nvrCount+' NVRs" in js
assert "nvc-dup-line" in js and "it.note" in js
assert "Gate Camera Copy" not in js
assert "cleanCamName" in js
# card tap filters detail + scrolls to it
assert "state.view={kind:b.getAttribute('data-nvc-kind')" in js
# form fields stacked: label block + input width 100%
assert ".nvc-field{display:block" in js
assert ".nvc-field input,.nvc-field select,.nvc-field textarea{display:block;width:100%" in js
# detail is card list, not table
assert "<table" not in js.split("function render()")[1].split("api.render")[0]
# sync copies
assert js.strip() in read("net_tools.py")
java = read("android/app/src/main/java/com/netvora/app/NvrCompareFeatures.java")
blocks = re.findall(r'return """\n(.*?)\n""";', java, re.S)
assert len(blocks) >= 2
recon = "\n".join(b.replace("\\\\", "\\") for b in blocks)
assert recon.strip() == js.strip(), "Java copy not in sync"
for b in blocks:
    assert len(b.encode()) < 64000, "Java string constant too large"

print("PASS test_nvr_compare_ui")
