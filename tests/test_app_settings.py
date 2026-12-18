from pathlib import Path
R=Path(__file__).resolve().parent.parent
def read(f): return (R/f).read_text()
def test_settings_page():
    for f in ("assistant.js","net_tools.py","android/app/src/main/java/com/netvora/app/AssistantFeatures.java"):
        a=read(f)
        assert "Ai Settings" not in a, f
        for needle in ("page-settings","settingsTab","Color / Theme","data-ainv-theme","data-ainv-font","data-ainv-mode",
                       "ainv_theme","ainv_font","ainv_mode","ainvCheckUpdate","applyDisplay","setDisplay",
                       "Appearance","Font color","Accent color","Background pattern","Dark Black","data-ainv-fontcolor",
                       "data-ainv-accent","ainv_fontcolor","ainv_accent","ainv_bgcolor","ainv_pattern","ainvPreview","contrastRatio"):
            assert needle in a,(f,needle)
        # language buttons exactly once (in Settings)
        assert a.count('data-ainv-lang="en"')==1, f
if __name__=="__main__":
    test_settings_page(); print("APP SETTINGS OK")
