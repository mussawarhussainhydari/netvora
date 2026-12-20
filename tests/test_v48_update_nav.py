"""v1.5.12.49: Check Update at top of sidebar (right after Home),
mobile + laptop, always visible without scrolling."""
import json
import pathlib
import sys

R = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R))
import app  # noqa: E402

assert app.VERSION == "1.5.12.49" and app.VERSION_CODE == 311
vj = json.loads((R / "version.json").read_text())
assert vj["version"] == "1.5.12.49" and vj["version_code"] == 311
assert "/v1.5.12.49/AinV-Solution.apk" in vj["apk_url"]
assert "/v1.5.12.49/AinV-Solution.exe" in vj["exe_url"]
assert "/v1.5.12.49/AinV-Solution-Setup.exe" in vj["setup_url"]

# Laptop: static nav order Home -> Check Update -> Device Management, once only
html = app.HTML
nav = html[html.index("<nav id=mainNav>"):html.index("</nav>")]
assert nav.count("data-tab=updateTab") == 1, nav
assert nav.index("data-tab=home") < nav.index("data-tab=updateTab") < nav.index("data-tab=scanTab"), nav
assert "Check Update" in nav
print("PASS laptop nav: Home -> Check Update -> Device Management")

# Mobile: sidebar order Home Dashboard -> Check Update -> Device Management, once only
main = (R / "android/app/src/main/java/com/netvora/app/MainActivity.java").read_text()
side = main[main.index("<aside id='sidebar'>"):main.index("</aside>")]
assert side.count("data-page='update'") == 1, side
assert side.index("data-page='home'") < side.index("data-page='update'") < side.index("data-page='devices'"), side
assert 'CURRENT_VERSION = "1.5.12.49"' in main and "CURRENT_VERSION_CODE = 311" in main
for fn in ["html1", "html2", "html3", "html4", "html5"]:
    assert f"private String {fn}()" in main, fn
print("PASS mobile sidebar: Home Dashboard -> Check Update -> Device Management, html1-5 intact")

gradle = (R / "android/app/build.gradle").read_text()
assert "versionCode 311" in gradle and 'versionName "1.5.12.49"' in gradle
iss = (R / "installer/AinV-Solution.iss").read_text()
assert '#define MyAppVersion "1.5.12.49"' in iss
print("PASS version sync .48/311: app, MainActivity, gradle, installer, version.json")
print("ALL PASS")
