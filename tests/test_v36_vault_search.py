"""v1.5.12.38: Site Vault search survives Show/Hide/Copy/Delete, Site Portal
search/scroll survive menu actions, embedded copies synced, html3/4/5
method boundaries present after sync (the .32/.35 Android build bug).
Run: python3 tests/test_v36_vault_search.py"""
import pathlib

R = pathlib.Path(__file__).resolve().parent.parent
vault = (R / "site_vault.js").read_text()
assistant = (R / "assistant.js").read_text()
nvr = (R / "nvr_compare.js").read_text()
app = (R / "app.py").read_text()
net = (R / "net_tools.py").read_text()
main = (R / "android/app/src/main/java/com/netvora/app/MainActivity.java").read_text()
ast_java = (R / "android/app/src/main/java/com/netvora/app/AssistantFeatures.java").read_text()
nvr_java = (R / "android/app/src/main/java/com/netvora/app/NvrCompareFeatures.java").read_text()
gradle = (R / "android/app/build.gradle").read_text()

# Root cause: vault search must not share the scanner's #nvSearch id, and
# renderEntries must use state, never re-read the first #nvSearch in DOM.
assert 'id="nvVaultSearch"' in vault
assert 'id="nvSearch"' not in vault
assert "querySelectorAll('#nvSearch')" not in vault
assert "state.searchQuery" in vault
assert "if (fromSearch) state.searchQuery = queryOverride;" in vault
assert "window.scrollTo(window.scrollX || 0, keepY)" in vault
assert "#nvVaultSearch" in assistant and "querySelectorAll('#nvSearch')" not in assistant

# Site Portal: query in state, scroll preserved, Back restores list scroll.
assert "siteSearchQuery" in nvr and "siteListScrollY" in nvr
# debounced render, query still stored in state on every keystroke
assert "siteSearchQuery=this.value;siteSearchDebounced()" in nvr
assert "window.scrollTo(0,siteListScrollY||0)" in nvr

# Embedded copies carry the fix.
for name, text in [("app.py", app), ("MainActivity.java", main)]:
    assert "nvVaultSearch" in text, name
    assert "state.searchQuery" in text, name
for name, text in [("net_tools.py", net), ("NvrCompareFeatures.java", nvr_java)]:
    assert "siteSearchQuery" in text, name
assert "nvVaultSearch" in net and "nvVaultSearch" in ast_java

# Android html method boundaries survive the vault sync.
for m in ["html1", "html2", "html3", "html4", "html5"]:
    assert f"private String {m}()" in main, m
sync = (R / "tools/sync_site_vault.py").read_text()
assert "private String html{boundary}()" in sync

# Version: app .36/298, version.json released .37/298.
assert 'VERSION = "1.5.12.38"' in app and "VERSION_CODE = 300" in app
assert 'CURRENT_VERSION = "1.5.12.38"' in main and "CURRENT_VERSION_CODE = 300" in main
assert "versionCode 300" in gradle and 'versionName "1.5.12.38"' in gradle
vj = (R / "version.json").read_text()
assert '"version": "1.5.12.38"' in vj and '"version_code": 300' in vj

print("PASS v36 vault/portal search state, embedded sync, html boundaries, version")
