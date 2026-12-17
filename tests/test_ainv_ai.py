import pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent

def read(p): return (ROOT / p).read_text(errors="ignore")

def test_version_18():
    import json
    d = json.loads(read("version.json"))
    assert d["version"] == "1.5.12.18" and d["version_code"] == 280
    assert "1.5.12.18" in read("app.py")

def test_no_big_home_logo_no_burger():
    app = read("app.py")
    assert "homeBrand><img" not in app
    main = read("android/app/src/main/java/com/netvora/app/MainActivity.java")
    assert "9776" not in main
    assert "homeBrand'><img" not in main
    assert "onclick='openSidebar()'" in main  # corner logo is menu
    extra = read("android/app/src/main/java/com/netvora/app/ExtraFeatures.java")
    assert "104px" not in extra

def test_ainv_ai_everywhere():
    a = read("assistant.js")
    assert "AinV Ai" in a and "AinView Assistant" not in a
    assert "scan" in a and "SpeechRecognition" in a
    assert "AinV Ai" in read("net_tools.py")
    assert "AinV Ai" in read("android/app/src/main/java/com/netvora/app/AssistantFeatures.java")
    assert "AssistantFeatures.js()" in read("android/app/src/main/java/com/netvora/app/MainActivity.java")

if __name__ == "__main__":
    test_version_18(); test_no_big_home_logo_no_burger(); test_ainv_ai_everywhere()
    print("ainv ai tests pass")
