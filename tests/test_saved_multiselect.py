import pathlib
W = pathlib.Path(__file__).resolve().parent.parent
app = (W / "app.py").read_text()
java = (W / "android/app/src/main/java/com/netvora/app/MainActivity.java").read_text()
for n in ["savedSelBar", "toggleSavedSel", "selectAllSaved", "clearSavedSel",
          "copySelectedIps", "exportSelectedCsv", "deleteSelectedSaved",
          "openSelectedIps", "savedSelBox", "Select All ("]:
    assert n in app, f"app.py missing {n}"
    assert n in java, f"MainActivity missing {n}"
# delete sirf confirm ke saath, backend + dono UI
assert '"/api/devices/delete"' in app and "confirm chahiye" in app
assert "confirm:true" in app
assert "selected device delete kar dun" in java
assert "selected device Saved Devices se delete kar dun" in app
# shift range + filtered select-all
assert "shiftKey" in app and "shiftKey" in java
assert "SAVED_FILTERED=list" in app and "savedFiltered.push(d)" in java
print("test_saved_multiselect.py PASS")
