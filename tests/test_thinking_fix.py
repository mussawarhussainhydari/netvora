import pathlib
R=pathlib.Path(__file__).resolve().parent.parent
a=(R/"assistant.js").read_text(); nt=(R/"net_tools.py").read_text()
j=(R/"android/app/src/main/java/com/netvora/app/AssistantFeatures.java").read_text().replace('""";\n    }\n    private static String js2() {\n        return """\n','').replace('""";\n    }\n    private static String js3() {\n        return """\n','').replace('\\\\u','\\u')
for src in (a,nt,j):
    assert "ainvTyping" in src and "showTyping" in src and "hideTyping" in src
    assert "cleanFinalText" in src and "!x.thought" in src
    assert "if(isInterim(html)){showTyping();return;}" in src
assert a.strip() in nt and a.strip() in j, "assistant copies out of sync"
print("thinking fix ok")
