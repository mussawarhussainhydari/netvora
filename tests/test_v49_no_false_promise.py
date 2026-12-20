"""v1.5.12.49: AinV Ai jhoota download/install waada nahi karegi.
- Download/install intent har boli mein deterministic route pakde (Gemini nahi)
- Confirm ke baad asal action: winget install, fail par official page
- Gemini prompt + jawab filter: "kar rahi hun" wala waada user tak nahi
- Standalone AinV Ai window: version pill + asal Check Update button
- Backend open_url sirf official domains, confirm lazmi
"""
import json
import pathlib
import subprocess
import sys

R = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R))
import app  # noqa: E402
import laptop_tools as lt  # noqa: E402

assert app.VERSION == "1.5.12.49" and app.VERSION_CODE == 311
vj = json.loads((R / "version.json").read_text())
assert vj["version"] == "1.5.12.49" and vj["version_code"] == 311
assert "/v1.5.12.49/AinV-Solution.apk" in vj["apk_url"]

# Teeno JS copies mein fix maujood
for f in ("assistant.js", "net_tools.py",
          "android/app/src/main/java/com/netvora/app/AssistantFeatures.java"):
    a = (R / f).read_text(errors="ignore")
    for needle in ("parseInstallIntent", "OFFICIAL_APPS", "install_app",
                   "falsePromise", "JHOOTA WAADA SAKHT MANA",
                   "https://www.videolan.org/vlc/download-windows.html",
                   "1.5.12.49"):
        assert needle in a, (f, needle)
print("PASS fix in all 3 JS copies")

# Intent parsing asal node se: har boli pakdi jaye, sawal na pakda jaye
js = r"""
const fs=require('fs');
const src=fs.readFileSync(process.argv[1],'utf8');
function grab(name){const i=src.indexOf('function '+name);let d=0,j=src.indexOf('{',i);
 for(let k=j;k<src.length;k++){if(src[k]==='{')d++;if(src[k]==='}'){d--;if(!d)return src.slice(i,k+1);}}}
eval(grab('norm'));
const oi=src.indexOf('var OFFICIAL_APPS=');eval(src.slice(oi,src.indexOf('};',oi)+2));
eval(grab('cleanAppName'));eval(grab('parseInstallIntent'));eval(grab('falsePromise'));
const cases=[
 ['VLC download karke install kar do','vlc',true,true],
 ['vlc install karna hai','vlc',true,true],
 ['install VLC','vlc',true,true],
 ['VLC ka setup download karo','vlc',true,false],
 ['mujhe chrome chahiye download karke install kardo','google chrome',true,true],
 ['anydesk laga do','anydesk',true,true],
 ['zoom download karo','zoom',true,false],
 ['hikvision sadp install karo','hikvision sadp',false,true],
];
for(const [q,name,known,inst] of cases){
 const r=parseInstallIntent(norm(q));
 if(!r||r.name!==name&&!(r.known&&r.known.name.toLowerCase()===name)||!!r.known!==known||r.wantsInstall!==inst){
   console.error('FAIL',q,JSON.stringify(r));process.exit(1);}
}
for(const q of ['vlc install kaise karte hain','vlc kya hai','camera offline hai']){
 if(parseInstallIntent(norm(q))){console.error('FAIL question routed',q);process.exit(1);}
}
if(!falsePromise('Yes Mussawar, main abhi VLC download karke install kar deti hun.'))process.exit(1);
if(!falsePromise('kya main browser khol kar VLC ka official setup download karna shuru kar dun?'))process.exit(1);
if(falsePromise('VLC ek free media player hai.'))process.exit(1);
console.log('PASS intent parsing + false-promise filter');
"""
r = subprocess.run(["node", "-e", js, str(R / "assistant.js")],
                   capture_output=True, text=True)
assert r.returncode == 0, r.stdout + r.stderr
print(r.stdout.strip())

# Backend open_url: confirm lazmi, sirf official https domains
assert lt.do_action("open_url", "https://www.videolan.org/vlc/",
                    confirm=False).get("need_confirm")
for bad in ("https://evil.example.com/vlc.exe", "http://www.videolan.org/",
            "https://videolan.org.evil.com/", "file:///etc/passwd"):
    assert lt.do_action("open_url", bad, confirm=True)["ok"] is False, bad
print("PASS backend open_url allowlist + confirm")

# Standalone AinV Ai: version pill + Check Update asal backend check se
src = (R / "app.py").read_text()
ai = src[src.index("AI_ONLY_JS"):]
for needle in ("ainvAiVersion", "ainvAiCheckUpdate", "ainvAiUpdateBar",
               "/api/version", "/api/update/check", "/api/update/download",
               "Check Update", "latest version"):
    assert needle in ai, needle
main = (R / "android/app/src/main/java/com/netvora/app/MainActivity.java").read_text()
for fn in ("html1", "html2", "html3", "html4", "html5"):
    assert f"private String {fn}()" in main, fn
print("PASS standalone version + Check Update, html1-5 intact")
print("ALL PASS")
