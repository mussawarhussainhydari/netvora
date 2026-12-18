import pathlib, subprocess
ROOT = pathlib.Path(__file__).resolve().parent.parent
def read(p): return (ROOT / p).read_text(errors="ignore")

def test_reset_workflow_three_copies():
    a = read("assistant.js")
    for f in ("net_tools.py", "android/app/src/main/java/com/netvora/app/AssistantFeatures.java"):
        assert a.strip() in read(f).replace('""";\n    }\n    private static String js2() {\n        return """\n','').replace('""";\n    }\n    private static String js3() {\n        return """\n','').replace('\\\\u','\\u'), f
    for needle in ("resetCardHtml", "resetFile", "resetEmailDraft", "label ki photo",
                   "NOT the SADP/HiTools challenge XML", "mailto:",
                   "Authorized site confirm", "Key apply karne ka tareeqa"):
        assert needle in a, needle
    # no invented support addresses, no key generation/bypass
    assert "support@hikvision" not in a and "support@dahua" not in a
    assert "generateKey" not in a and "bypass" not in a.split("resetCardHtml")[1].split("function handle")[0]

def test_reset_workflow_node():
    r = subprocess.run(["node", "tests/reset_workflow.test.js"], cwd=ROOT,
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
