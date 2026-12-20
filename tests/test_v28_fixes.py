import pathlib
root=pathlib.Path(__file__).parent.parent
app=(root/"app.py").read_text(); main=(root/"android/app/src/main/java/com/netvora/app/MainActivity.java").read_text()
for n in ["savedTypeFilter","savedBrandFilter","savedStatusFilter","All Types","savedKind"]:
    assert n in app, "app.py missing "+n
    assert n in main, "MainActivity missing "+n
assert 'VERSION = "1.5.12.47"' in app and "VERSION_CODE = 309" in app
assert "versionCode 309" in (root/"android/app/build.gradle").read_text()
# version.json stays on .27 assets until .28 release exists (no 404 update)
vj=(root/"version.json").read_text(); assert "v1.5.12.47/AinV-Solution.apk" in vj
print("test_v28_fixes.py PASS")
