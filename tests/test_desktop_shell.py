#!/usr/bin/env python3
"""v1.5.12.12: proper desktop shell - own window, no browser."""
import pathlib, sys
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
src = (ROOT / "app.py").read_text()
# App itself is own-window; webbrowser is allowed ONLY for the explicit
# user-requested "open device IP in browser" action (/api/open-device).
assert src.count("webbrowser.open") == 1 and '"/api/open-device"' in src, "browser only for explicit device-IP open"
assert "def run_desktop()" in src
assert "webview.create_window" in src and '"AinV Solution"' in src
assert "private_mode=TEMPORARY" in src and "storage_path" in src, "normal mode mein vault persist, temp mode mein private"
assert "47821" in src and "_single_instance" in src, "single-instance lock"
assert '("127.0.0.1", 0)' in src, "hidden backend on random localhost port, not fixed 8765"
assert "APPDATA" in src and "DATA_DIR" in src, "data in stable user-data dir"
assert "server.shutdown()" in src, "clean shutdown kills backend"
assert (ROOT / "tools" / "make_icon.py").exists(), "CI generates netvora.ico from tools/make_icon.py"
import app
assert app.VERSION == "1.5.12.47" and app.VERSION_CODE == 309
assert app._single_instance() is True
assert app._single_instance() is False, "second launch must not open a second window"
print("PASS desktop shell: own window (browser only on explicit IP click), single instance, persistent data dir")
