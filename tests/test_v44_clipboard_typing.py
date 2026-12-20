import os, sys; sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..")); os.chdir(os.path.join(os.path.dirname(__file__), ".."))
import full_control as fc
src = open("full_control.py").read()
# root cause fix: 64-bit handle types
assert "GlobalAlloc.restype = ctypes.c_void_p" in src
assert "GetClipboardData.restype = ctypes.c_void_p" in src
assert "SetClipboardData.restype = ctypes.c_void_p" in src
assert "clipboard verify failed" in src  # read-back verify, no silent fail
assert "MapVirtualKeyW" in src  # Ctrl+V scan codes
# paste ok
r = fc.type_text_win("AinV Ai test OK", paster=lambda t: (True, ""))
assert r["ok"] and r["method"] == "clipboard", r
# paste fail -> VK fallback (unicode garble wala rasta nahi)
specs = fc.vk_input_specs("AinV Ai test OK")
assert specs and len(specs) == 15
expected = sum(4 if sh else 2 for _v, sh in specs)
r = fc.type_text_win("AinV Ai test OK", paster=lambda t: (False, "clipboard write failed"),
                     vk_sender=lambda t: expected,
                     sender=lambda t: 0)
assert r["ok"] and r["method"] == "vk" and r["paste_error"], r
# shift sirf bare harf par
assert fc.vk_input_specs("Aa ") == [(ord("A"), True), (ord("A"), False), (0x20, False)]
assert fc.vk_input_specs("اردو") is None  # non-ASCII unicode fallback
# sab fail -> saaf error + wajah
r = fc.type_text_win("hi", paster=lambda t: (False, "x"), vk_sender=lambda t: 0, sender=lambda t: 0)
assert not r["ok"] and r["paste_error"] == "x", r
print("test_v44_clipboard_typing PASS")
