import pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent

def read(p): return (ROOT / p).read_text(errors="ignore")

def test_version_23():
    import json
    d = json.loads(read("version.json"))
    assert d["version"] == "1.5.12.23" and d["version_code"] == 285
    assert "1.5.12.23" in read("app.py")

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

def test_gemini_online_and_learning():
    for f in ("assistant.js","net_tools.py","android/app/src/main/java/com/netvora/app/AssistantFeatures.java"):
        a=read(f)
        assert "gemini-3.5-flash-lite" in a, f
        assert "generativelanguage.googleapis.com" in a, f
        assert "ainv_gemini_key" in a and "ainv_learned" in a, f
        assert "dhondo" in a and "seekho" in a, f
        assert "Kia hal" not in a and "Assalam-o-Alaikum, main" not in a, f
    a=read("assistant.js")
    assert "google_search" in a
    assert "passwords kabhi share nahi" in a



def test_smart_vault_lookup_v20():
    for f in ("assistant.js","net_tools.py","android/app/src/main/java/com/netvora/app/AssistantFeatures.java"):
        a=read(f)
        assert "vaultLookup" in a and "extractVaultQuery" in a, f
        assert "Vault locked hai, PIN se kholo phir bataungi" in a, f
        assert "pehla wala" in a and "Ai Settings" not in a, f
        assert "page-settings" in a and "settingsTab" in a, f
        assert "[/password|reset|bhool/," not in a, f


def test_inapp_update_v20():
    main=read("android/app/src/main/java/com/netvora/app/MainActivity.java")
    assert "canRequestPackageInstalls" in main and "onUpdateProgress" in main
    assert "content://com.netvora.app.fileprovider" in main
    assert "DownloadManager" not in main
    assert "Play Protect" in main
    man=read("android/app/src/main/AndroidManifest.xml")
    assert "REQUEST_INSTALL_PACKAGES" in man and "ApkFileProvider" in man


def test_clean_chat_page_v21():
    for f in ("assistant.js","net_tools.py","android/app/src/main/java/com/netvora/app/AssistantFeatures.java"):
        a=read(f)
        assert 'placeholder="Message"' in a, f
        assert "Online Gemini AI + offline app data" not in a, f
        assert "data-ainv=" not in a, f
        assert "Sikhaye hue jawab</summary>" not in a, f

def test_floating_chat_v21():
    for f in ("assistant.js","net_tools.py","android/app/src/main/java/com/netvora/app/AssistantFeatures.java"):
        a=read(f)
        assert "Type or speak" in a and "Bolen ya likhein" not in a, f
        assert "ainvFloat" in a and "ainvMin" in a and "ainvClose" in a, f
        assert "Voice input" in a and "&#127908;" not in a, f

if __name__ == "__main__":
    test_version_23(); test_no_big_home_logo_no_burger(); test_ainv_ai_everywhere(); test_gemini_online_and_learning()
    test_smart_vault_lookup_v20(); test_inapp_update_v20(); test_clean_chat_page_v21(); test_floating_chat_v21(); print("ainv ai tests pass")
