"""Regression: scan must not flash console windows on Windows, and tab()
must never blank the app. v1.5.12.13 user video: bohat sary popups during
scan = ping.exe console windows (no CREATE_NO_WINDOW) + window ghosting."""
import pathlib
root = pathlib.Path(__file__).resolve().parent.parent
app = (root / "app.py").read_text()
nt = (root / "net_tools.py").read_text()
assert "CREATE_NO_WINDOW" in app and "creationflags=NO_WINDOW" in app
assert app.count("creationflags=NO_WINDOW") >= 2, "ping + arp"
assert "CREATE_NO_WINDOW" in nt and nt.count("creationflags=NO_WINDOW") >= 3, "ping_ms+traceroute+ipconfig"
assert "max_workers=32" in app
# tab() guard: missing section falls back to home instead of hiding all
assert "if(!target){id='home'" in app
assert 'Cache-Control","no-store"' in app
print("PASS no console popups / tab guard / no-store")
