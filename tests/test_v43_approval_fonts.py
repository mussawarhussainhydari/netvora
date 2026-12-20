import pathlib, json
W=pathlib.Path(__file__).resolve().parent.parent
def read(p): return (W/p).read_text(errors="ignore")
def test_version():
    assert 'VERSION = "1.5.12.49"' in read("app.py")
    assert "VERSION_CODE = 311" in read("app.py")
    v=json.loads(read("version.json")); assert v["version"]=="1.5.12.49" and v["version_code"]==311
    g=read("android/app/build.gradle"); assert "versionCode 311" in g and '"1.5.12.49"' in g
def test_approval_integrated():
    ma=read("android/app/src/main/java/com/netvora/app/MainActivity.java")
    for h in ["html1()","html2()","html3()","html4()","html5()"]: assert f"private String {h}" in ma
    assert "ApprovalFeatures.js()" in ma and "page-agent" in ma and "Laptop Approval" in ma
    assert "agentDecide" in ma and "agentRevoke" in ma
    assert "USE_BIOMETRIC" in read("android/app/src/main/AndroidManifest.xml")
    assert (W/"android/app/src/main/java/com/netvora/app/ApprovalFeatures.java").exists()
def test_fonts_smaller_smooth():
    ma=read("android/app/src/main/java/com/netvora/app/MainActivity.java")
    assert "antialiased" in ma and "font-size:14px" in ma and "Segoe UI" in ma
    assert "antialiased" in read("app.py")
def test_clipboard_typing_kept():
    src=read("full_control.py")+read("ainv_ai.py")+read("app.py")
    assert "clipboard" in src.lower()
