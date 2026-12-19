#!/usr/bin/env python3
"""v1.5.12.12 regression: desktop scanner POSTs JSON to /api/scan.

v1.5.12.9 laptop showed 'Desktop scan failed: HTTP 404' because the
server only implemented GET /api/scan. Assert POST route exists and
returns 200 with devices/free_ips for a tiny localhost range.
"""
import json, pathlib, sys, threading, urllib.request
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import app
from http.server import ThreadingHTTPServer
assert app.VERSION == "1.5.12.32" and app.VERSION_CODE == 294
srv = ThreadingHTTPServer(("127.0.0.1", 0), app.H)
port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
try:
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}/api/scan",
        data=json.dumps({"start": "127.0.0.1", "end": "127.0.0.1"}).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        assert r.status == 200, r.status
        data = json.loads(r.read())
    assert "devices" in data and "free_ips" in data, data
    print("PASS POST /api/scan 200 devices=", len(data["devices"]), "free=", len(data["free_ips"]))
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/version", timeout=10) as r:
        v = json.loads(r.read())
    assert v["version"] == "1.5.12.32" and v["version_code"] == 294, v
    print("PASS /api/version", v)
finally:
    srv.shutdown()
