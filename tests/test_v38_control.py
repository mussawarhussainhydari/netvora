import os, pathlib, sys, tempfile
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import laptop_tools

def main():
    with tempfile.TemporaryDirectory() as home:
        os.environ["HOME"] = home
        os.makedirs(os.path.join(home, "Desktop"))
        # write_file on Desktop (bare name + Desktop/ prefix)
        r = laptop_tools.do_action("write_file", "Desktop/test.txt", content="AinV Ai test OK")
        assert r["ok"], r
        assert open(r["path"]).read() == "AinV Ai test OK"
        r = laptop_tools.do_action("write_file", "notes.txt", content="hi")
        assert r["ok"] and "Desktop" in r["path"], r
        # non-text refused, outside user folders refused
        assert not laptop_tools.do_action("write_file", "Desktop/x.exe", content="x")["ok"]
        assert not laptop_tools.do_action("write_file", "/etc/x.txt", content="x")["ok"]
        # mkdir
        r = laptop_tools.do_action("mkdir", "Desktop/SiteFiles")
        assert r["ok"] and os.path.isdir(r["path"]), r
        # delete needs confirm, bare name resolves on Desktop
        assert laptop_tools.do_action("delete", "test.txt").get("need_confirm")
    # installer English only
    iss = (ROOT / "installer/AinV-Solution.iss").read_text()
    for urdu in ("banayein", "chalain", "tray mein"):
        assert urdu not in iss, urdu
    for en in ("Create desktop shortcuts", "Launch AinV Solution", "Launch AinV Ai"):
        assert en in iss, en
    # version .38/300
    assert '"1.5.12.49"' in (ROOT / "version.json").read_text()
    assert "versionCode 311" in (ROOT / "android/app/build.gradle").read_text()
    print("test_v38_control PASS")

if __name__ == "__main__":
    main()
