"""v1.5.12.49: Settings Back/Esc, compact windows, English-only Settings.

Mussawar's laptop screenshots (2026-12-20): standalone AinV Ai Settings
had no way back, the window was too big, and Settings still showed Roman
Urdu explanation lines. Rule: proper English, button names only.
"""
import json
import os
import re

ROOT = os.path.join(os.path.dirname(__file__), "..")


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8", errors="replace") as f:
        return f.read()


def test_version_37_local_version_json_released():
    app = read("app.py")
    assert 'VERSION = "1.5.12.49"' in app
    assert "VERSION_CODE = 311" in app
    gradle = read("android", "app", "build.gradle")
    assert "versionCode 311" in gradle and 'versionName "1.5.12.49"' in gradle
    # Local build only: version.json stays on the released .37/298 until
    # Mussawar approves the release.
    vj = json.loads(read("version.json"))
    assert vj["version"] == "1.5.12.49" and vj["version_code"] == 311


def test_settings_back_button_and_esc():
    js = read("assistant.js")
    assert 'id="ainvSettingsBack"' in js and "Back" in js
    assert "function settingsBack()" in js
    assert "window.AinVSettingsBack=settingsBack" in js
    assert "e.key!=='Escape'" in js  # Esc leaves Settings too
    # Back from standalone Settings returns to chat (removes overlay).
    assert "classList.remove('ainvShow')" in js
    # Page history so Back returns where the user came from.
    assert "PREV_PAGE" in js and "CUR_PAGE" in js


def test_settings_sections_english_button_names_only():
    js = read("assistant.js")
    for section in ("Language", "Appearance", "Voice", "Online AI", "Update"):
        assert ">%s<" % section in js or ">%s</h3>" % section in js, section
    # Voice section comes before Online AI.
    assert js.index(">Voice</h3>") < js.index(">Online AI</h3>")
    # No Roman Urdu UI strings / explanation paragraphs in Settings.
    for bad in ("Awaz select karein", "Awaz test karein",
                "Sirf select ki hui awaz", "alag app",
                "Windows ke saath", "band ho tab bhi",
                "Only the selected voice will play",
                "AinV Ai (separate app)",
                "Start AinV Ai automatically with Windows"):
        assert bad not in js, bad
    app = read("app.py")
    for bad in ("Awaz select karein", "alag app", "band ho tab",
                "I keep running even when AinV Solution is closed",
                "AinV Ai has its own Desktop/Start shortcut",
                "Start AinV Ai automatically with Windows (default: off)"):
        assert bad not in app, bad
    # Startup section: short English label only.
    assert ">Startup</h3>" in app and "Start with Windows" in app
    # Short key status line, no paragraph.
    assert "'Online AI: On ('" in js and "'Online AI: Off'" in js


def test_compact_windows_with_saved_size():
    ai = read("ainv_ai.py")
    assert 'load_window_state("ainv-ai", 420, 640)' in ai
    assert "min_size=(360, 480)" in ai
    assert 'watch_window_state("ainv-ai", _window)' in ai
    app = read("app.py")
    assert 'load_window_state("ainview", 1100, 760)' in app
    assert "width=1280, height=840" not in app
    assert "def load_window_state" in app and "def save_window_state" in app
    assert "window-state.json" in app


def test_embedded_copies_synced_and_boundaries():
    js = read("assistant.js")
    net = read("net_tools.py")
    assert 'id="ainvSettingsBack"' in net
    main = read("android", "app", "src", "main", "java", "com",
                "netvora", "app", "MainActivity.java")
    for i in range(1, 6):
        assert "String html%d" % i in main, "html%d boundary missing" % i
    # Back button reached the Android embedded copy too.
    java_dir = os.path.join(ROOT, "android", "app", "src", "main", "java",
                            "com", "netvora", "app")
    blob = ""
    for name in os.listdir(java_dir):
        if name.endswith(".java"):
            blob += read("android", "app", "src", "main", "java", "com",
                         "netvora", "app", name)
    assert "ainvSettingsBack" in blob


def test_no_roman_urdu_settings_strings_anywhere():
    # UI-string scan over the Settings-building sources.
    pattern = re.compile(
        r"(Awaz select|Awaz test|alag app|khud shuru|band ho tab|"
        r"Sirf select ki hui awaz chalegi|Windows ke saath AinV)")
    for name in ("assistant.js", "app.py", "ainv_ai.py", "net_tools.py"):
        assert not pattern.search(read(name)), name


if __name__ == "__main__":
    for _name, _fn in sorted(list(globals().items())):
        if _name.startswith("test_") and callable(_fn):
            _fn()
            print("PASS", _name)
    print("v37 settings/back tests PASS")
