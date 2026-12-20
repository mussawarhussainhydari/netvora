#!/usr/bin/env python3
"""v1.5.12.43: ctrl+n key combo must not crash (ord() eager default bug)."""
import pathlib, sys
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import full_control as fc

# exact laptop bug: keys 'ctrl+n'
a, err = fc.validate_action({"action": "key", "keys": "ctrl+n",
                             "target": "new empty Notepad tab"})
assert not err and a["keys"] == ["ctrl", "n"], (a, err)
assert [fc.key_vk(k) for k in a["keys"]] == [0x11, ord("N")]
# list forms
for raw in (["ctrl", "n"], ["ctrl+n"], "ctrl+shift+s", "enter", "esc", "f5", "alt+tab"):
    a, err = fc.validate_action({"action": "key", "keys": raw})
    assert not err, (raw, err)
    vks = [fc.key_vk(k) for k in a["keys"]]  # must not raise
    assert all(isinstance(v, int) for v in vks)
# every named key + alnum
for k in list(fc._KEYS) + list("abcdefghijklmnopqrstuvwxyz0123456789"):
    assert isinstance(fc.key_vk(k), int), k
# bad key rejected cleanly, no crash
a, err = fc.validate_action({"action": "key", "keys": "ctrl+banana"})
assert err and a is None
try:
    fc.key_vk("banana"); raise AssertionError("should raise")
except ValueError:
    pass
# execute path with injected executor: exact Notepad sentence steps
fc.start("Notepad kholo aur usme ye likho: AinV Ai test OK")
seen = []
r = fc.execute({"action": "key", "keys": "ctrl+n", "target": "new empty Notepad tab"},
               executor=lambda act: seen.append(act) or {"ok": True})
assert r["ok"] and seen[0]["keys"] == ["ctrl", "n"], r
r = fc.execute({"action": "type", "text": "AinV Ai test OK", "target": "typed text"},
               executor=lambda act: {"ok": True})
assert r["ok"] and "AinV Ai test OK" in r["log_entry"], r
fc.stop("test")
print("test_v40_key_combo PASS")
