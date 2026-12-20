#!/usr/bin/env python3
"""AinV Solution v1.5.12.47: rename from AinView, corner logo, networking
background, data migration. Package ID, data folder and localStorage keys
must stay unchanged so install-over keeps all user data."""
import base64, json, os, pathlib, sys, tempfile
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["AINVIEW_DATA_DIR"] = tempfile.mkdtemp(prefix="ainview-test-")
import app
assert app.VERSION == "1.5.12.47" and app.VERSION_CODE == 309
html = app.HTML.replace("__AINVIEW_LOGO__", app.LOGO_DATA_URI)
assert "<title>AinV Solution</title>" in html
assert "<h1>AinV Solution</h1>" in html and "Version 1.5.12.47" in html
assert "brandLogo" in html and "width:44px;height:44px" in html, "normal-size corner logo"
assert html.count("data:image/webp;base64,") >= 1, "corner logo"
assert "homeBrand><img" not in html, "big home logo removed v18"
assert "SCAN" in html and "DIAGNOSE" in html and "SOLVE" in html
assert "data:image/svg+xml" in html and "background-size:260px 260px" in html, "networking pattern background"
assert "netvora_site_vault_v1" in html and "netvora_devices" in html, "localStorage keys preserved"
assert "AinV Solution" in html.split("<header>")[1].split("</header>")[0], "header shows AinV Solution"
assert ">AinView<" not in html, "old name not shown as a heading"
# data migration: legacy Netvora folder copied, never deleted
with tempfile.TemporaryDirectory() as td:
    legacy = pathlib.Path(td) / "Netvora"; new = pathlib.Path(td) / "AinView"
    (legacy / "webview").mkdir(parents=True)
    (legacy / "site_ai.db").write_bytes(b"db-data")
    (legacy / "webview" / "vault.txt").write_text("vault")
    app._migrate_legacy_data(str(new), str(legacy))
    assert (new / "site_ai.db").read_bytes() == b"db-data"
    assert (new / "webview" / "vault.txt").read_text() == "vault"
    assert (legacy / "site_ai.db").exists(), "legacy folder must not be deleted"
    (new / "site_ai.db").write_bytes(b"newer")
    app._migrate_legacy_data(str(new), str(legacy))
    assert (new / "site_ai.db").read_bytes() == b"newer", "existing AinView data wins"
# android branding + package preserved
main = (ROOT / "android/app/src/main/java/com/netvora/app/MainActivity.java").read_text()
assert "brandLogo" in main and "LogoData.uri()" in main and "data:image/svg+xml" in main
assert 'CURRENT_VERSION = "1.5.12.47"' in main and "CURRENT_VERSION_CODE = 309" in main
manifest = (ROOT / "android/app/src/main/AndroidManifest.xml").read_text()
assert 'android:label="AinV Solution"' in manifest
gradle = (ROOT / "android/app/build.gradle").read_text()
assert 'applicationId "com.netvora.app"' in gradle, "package ID must stay for install-over"
assert "versionCode 309" in gradle and "generateAinVSolutionLogo" in gradle
logo_b64 = (ROOT / "assets/ainview-logo.b64").read_text()
assert base64.b64decode(logo_b64)[:8] == b"\x89PNG\r\n\x1a\n", "icon asset is a PNG"
vj = json.loads((ROOT / "version.json").read_text())
assert vj["name"] == "AinV Solution" and vj["version"] == "1.5.12.47" and vj["version_code"] == 309
assert vj["apk_url"].endswith("/v1.5.12.47/AinV-Solution.apk") and vj["exe_url"].endswith("/v1.5.12.47/AinV-Solution.exe")
assert vj["setup_url"].endswith("/v1.5.12.47/AinV-Solution-Setup.exe")
iss = (ROOT / "installer/AinV-Solution.iss").read_text()
assert 'MyAppName "AinV Solution"' in iss and "AinV-Solution-Setup" in iss
assert r"{userdesktop}\AinV Solution" in iss and r"{userdesktop}\AinV Ai" in iss, "both shortcuts"
assert r"%APPDATA%\AinView" in iss, "data folder name unchanged"
print("PASS AinV Solution branding: name, corner logo, networking background, migration, package preserved")
