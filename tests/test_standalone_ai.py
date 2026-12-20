import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["AINVIEW_DATA_DIR"] = tempfile.mkdtemp()
import app, ainv_ai
# shared prefs: allowlist, encrypted vault only, newest wins
app.shared_prefs_set({"ainv_gemini_key": {"v": "TESTKEY", "t": 1},
                      "evil": {"v": "x", "t": 9},
                      "netvora_site_vault_v1": {"v": "plaintext-password", "t": 9}})
p = app.shared_prefs_get()
assert p["ainv_gemini_key"]["v"] == "TESTKEY" and "evil" not in p
assert "netvora_site_vault_v1" not in p, "plaintext vault must not sync"
app.shared_prefs_set({"netvora_site_vault_v1": {"v": json.dumps({"format":"netvora-vault","salt":"s","cipher":"c"}), "t": 2}})
assert "netvora_site_vault_v1" in app.shared_prefs_get()
app.shared_prefs_set({"ainv_gemini_key": {"v": "OLD", "t": 0}})
assert app.shared_prefs_get()["ainv_gemini_key"]["v"] == "TESTKEY"
# startup default off / unsupported off-Windows
st = app.ai_startup_status(); assert st["enabled"] is False
# separate single-instance ports: dono sath chal sakte hain
assert ainv_ai.AI_INSTANCE_PORT != 47821
src = open(os.path.join(os.path.dirname(__file__), "..", "ainv_ai.py")).read()
for needle in ("Open AinV Ai", "Quit AinV Ai", "RegisterHotKey", "/ai", "webview-ai"):
    assert needle in src, needle
iss = open(os.path.join(os.path.dirname(__file__), "..", "installer", "AinV-Solution.iss")).read()
assert "AinV-Ai.exe" in iss and "{userdesktop}\\AinV Ai" in iss and "{group}\\AinV Ai" in iss
assert "ainvStartupToggle" in app.STANDALONE_JS and "Start with Windows" in app.STANDALONE_JS
assert "assistantTab" in app.AI_ONLY_JS
print("test_standalone_ai PASS")
