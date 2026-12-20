import os, pathlib, sys, tempfile, threading
from http.server import HTTPServer, SimpleHTTPRequestHandler
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import laptop_tools as lt

def test_diagnose():
    d = lt.diagnose()
    assert d["cpu_cores"] >= 1 and d["disk"]["total_gb"] > 0 and d["notes"]
    assert isinstance(d["top"], list)

def test_network():
    d = lt.network_check()
    assert "message" in d

def test_app_check():
    d = lt.app_check("python3")
    assert "message" in d
    assert lt.app_check("bad;rm -rf")["ok"] is False

def test_confirm_required():
    for a in ("install", "uninstall", "delete", "kill"):
        r = lt.do_action(a, "vlc", confirm=False)
        assert r["ok"] is False and r.get("need_confirm"), a
    assert lt.do_action("format", "c:", confirm=True)["ok"] is False

def test_delete_temp_only():
    with tempfile.NamedTemporaryFile(delete=False, suffix=".txt") as f:
        f.write(b"x"); path = f.name
    r = lt.do_action("delete", path, confirm=True)
    assert r["ok"] and not os.path.exists(path), r
    assert lt.do_action("delete", "/etc/passwd", confirm=True)["ok"] is False
    assert lt.do_action("delete", os.path.expanduser("~"), confirm=True)["ok"] is False

def test_download_local():
    with tempfile.TemporaryDirectory() as td:
        pathlib.Path(td, "ainv-test.txt").write_text("hello")
        cwd = os.getcwd(); os.chdir(td)
        srv = HTTPServer(("127.0.0.1", 0), SimpleHTTPRequestHandler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            url = "http://127.0.0.1:%d/ainv-test.txt" % srv.server_address[1]
            r = lt.do_action("download", url, confirm=True)
            assert r["ok"] and pathlib.Path(r["path"]).read_text() == "hello", r
            pathlib.Path(r["path"]).unlink()
        finally:
            srv.shutdown(); os.chdir(cwd)
    assert lt.do_action("download", "file:///etc/passwd", confirm=True)["ok"] is False

def test_kill_system_refused():
    assert lt.do_action("kill", "explorer", confirm=True)["ok"] is False

def test_assistant_routing_everywhere():
    for f in ("assistant.js", "net_tools.py",
              "android/app/src/main/java/com/netvora/app/AssistantFeatures.java"):
        a = (ROOT / f).read_text(errors="ignore")
        assert "laptopRoute" in a and "pendingAction" in a and "Kar dun?" in a, f
        assert "laptop is slow" in a and "Recycle Bin" in a, f
        assert "1.5.12.37" in a, f

if __name__ == "__main__":
    test_diagnose(); test_network(); test_app_check(); test_confirm_required()
    test_delete_temp_only(); test_download_local(); test_kill_system_refused()
    test_assistant_routing_everywhere()
    print("laptop control tests pass")
