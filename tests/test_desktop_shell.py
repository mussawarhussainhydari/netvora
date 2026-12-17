#!/usr/bin/env python3
"""v1.5.12.12: proper desktop shell - own window, no browser."""
import pathlib, sys
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
src = (ROOT / "app.py").read_text()
assert "webbrowser" not in src, "desktop app must never open a browser"
assert "def run_desktop()" in src
assert "webview.create_window" in src and '"Netvora"' in src
assert "private_mode=False" in src and "storage_path" in src, "vault localStorage must persist"
assert "47821" in src and "_single_instance" in src, "single-instance lock"
assert '("127.0.0.1", 0)' in src, "hidden backend on random localhost port, not fixed 8765"
assert "APPDATA" in src and "DATA_DIR" in src, "data in stable user-data dir"
assert "server.shutdown()" in src, "clean shutdown kills backend"
assert (ROOT / "tools" / "make_icon.py").exists(), "CI generates netvora.ico from tools/make_icon.py"
import app
assert app.VERSION == "1.5.12.13" and app.VERSION_CODE == 275
assert app._single_instance() is True
assert app._single_instance() is False, "second launch must not open a second window"
print("PASS desktop shell: own window, no browser, single instance, persistent data dir")
