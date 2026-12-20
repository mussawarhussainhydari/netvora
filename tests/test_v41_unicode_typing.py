import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import full_control as fc

# .40 laptop bug: "AinV Ai test OK" -> "AinV KKKKKKKKKK"
specs = fc.unicode_input_specs("AinV Ai test OK")
downs = [s for s in specs if not (s[2] & fc.KEYEVENTF_KEYUP)]
typed = "".join(chr(s[0]) for s in downs)
assert typed == "AinV Ai test OK", typed
assert all(s[2] & fc.KEYEVENTF_UNICODE for s in specs), specs
assert all(s[1] == 0 for s in specs)  # wVk khaali, unicode scan hi jaye
assert len(specs) == 2 * len("AinV Ai test OK")
# har down ke baad usi char ka up
for i in range(0, len(specs), 2):
    assert specs[i][0] == specs[i+1][0]
    assert specs[i+1][2] == fc.KEYEVENTF_UNICODE | fc.KEYEVENTF_KEYUP

# space/lowercase/punct/Urdu/emoji
for text in ["hello world", "a b c", "Test: 123!", "سلام", "ok 🙂 done"]:
    d = [s for s in fc.unicode_input_specs(text) if not (s[2] & fc.KEYEVENTF_KEYUP)]
    raw = b"".join(s[0].to_bytes(2, "little") for s in d)
    assert raw.decode("utf-16-le") == text, (text, raw)

# newline = Enter VK, unicode nahi
nl = fc.unicode_input_specs("a\nb")
assert (0, fc._KEYS["enter"], 0) in nl

# .42: clipboard paste PRIMARY, unicode sender chalaya hi nahi jata
pasted = []
r = fc.type_text_win("AinV Ai test OK",
                     sender=lambda t: (_ for _ in ()).throw(AssertionError("unicode")),
                     paster=lambda t: pasted.append(t) or True)
assert r["ok"] and r["method"] == "clipboard" and pasted == ["AinV Ai test OK"], r

# paste fail ho to unicode fallback
r = fc.type_text_win("AinV Ai test OK",
                     sender=lambda t: len(fc.unicode_input_specs(t)),
                     paster=lambda t: False)
assert r["ok"] and r["method"] == "unicode", r

# paste crash ho to bhi unicode
r = fc.type_text_win("hi", sender=lambda t: len(fc.unicode_input_specs(t)),
                     paster=lambda t: 1/0)
assert r["ok"] and r["method"] == "unicode", r

# dono fail to saaf error, jhooti Done nahi
r = fc.type_text_win("hi", sender=lambda t: 0, paster=lambda t: False)
assert not r["ok"], r

import json
v = json.load(open(os.path.join(os.path.dirname(__file__), "..", "version.json")))
assert v["version"] == "1.5.12.44" and v["version_code"] == 306, v
print("test_v41_unicode_typing PASS")
