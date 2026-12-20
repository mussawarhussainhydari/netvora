#!/usr/bin/env python3
"""v1.5.12.40: write_file content actually written+verified; type log shows text."""
import os, pathlib, sys, tempfile
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import laptop_tools, full_control

with tempfile.TemporaryDirectory() as td:
    os.environ["HOME"] = td
    r = laptop_tools.do_action("write_file", "Desktop/test.txt", content="AinV Ai test OK")
    assert r["ok"], r
    p = pathlib.Path(r["path"])
    assert p.read_text(encoding="utf-8") == "AinV Ai test OK"
    assert p.stat().st_size == len("AinV Ai test OK") == r["bytes"] > 0
    assert "AinV Ai test OK" in r["message"] and "bytes" in r["message"]

full_control.start("test")
r = full_control.execute({"action": "type", "text": "AinV Ai test OK", "target": "Notepad"},
                         executor=lambda a: {"ok": True})
assert r["ok"] and "AinV Ai test OK" in r["log_entry"], r
assert "Notepad" not in r["log_entry"], r
full_control.stop("test")
print("test_v39_typing PASS")
