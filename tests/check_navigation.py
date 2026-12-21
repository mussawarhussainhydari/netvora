#!/usr/bin/env python3
# Regression: embedded pages must parse and navigate (v1.5.12.1 dead tiles).
# ExtraFeatures.js() sits inside the main script block; its Java text block
# turned JS backslash-n/quote into a literal newline/unescaped quote, so
# the block failed to parse and go() was undefined. Rebuild Android HTML
# exactly as Java would, syntax-check scripts, verify go() targets, and
# click tiles in a DOM when jsdom is available.
import os, re, subprocess, sys, tempfile
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAIN=os.path.join(ROOT,"android/app/src/main/java/com/netvora/app/MainActivity.java")
EXTRA=os.path.join(ROOT,"android/app/src/main/java/com/netvora/app/ExtraFeatures.java")
ESC={"n":"\n","t":"\t","r":"\r","b":"\b","f":"\f","s":" ",chr(39):chr(39),chr(34):chr(34),chr(92):chr(92)}
def java_unescape(s):
    out=[];i=0
    while i<len(s):
        c=s[i]
        if c!=chr(92): out.append(c);i+=1;continue
        n=s[i+1]
        if n=="u":
            j=i+1
            while s[j]=="u": j+=1
            out.append(chr(int(s[j:j+4],16)));i=j+4
        elif n in ESC: out.append(ESC[n]);i+=2
        elif n=="\n": i+=2
        else: raise ValueError("illegal Java escape "+n)
    return "".join(out)
def extra_js(path=EXTRA):
    # Feature js() = js1()+js2()+js3() text blocks (split for the
    # Java 64KB string limit); concatenate every block in order.
    src=open(path,encoding="utf-8").read()
    parts=[]
    for m in re.finditer(r"return \"\"\"\n",src):
        rest=src[m.end():]
        end=re.search(r"\n([ \t]*)\"\"\";",rest); assert end
        indent=end.group(1); body=rest[:end.start()]
        lines=[ln[len(indent):] if ln.startswith(indent) else ln.lstrip() for ln in body.split("\n")]
        parts.append(java_unescape("\n".join(lines)+"\n"))
    assert parts
    return "".join(parts)
def android_html():
    src=open(MAIN,encoding="utf-8").read()
    version=re.search(r"CURRENT_VERSION\s*=\s*\"([^\"]+)\"",src).group(1)
    code=re.search(r"CURRENT_VERSION_CODE\s*=\s*(\d+)",src).group(1)
    start=src.index("private String html()")
    end=src.index("</body></html>",start)
    body=src[start:end+16]
    out=[];i=0
    while i<len(body):
        if body.startswith("/*",i): i=body.index("*/",i)+2
        elif body.startswith("//",i): i=body.index("\n",i)+1
        elif body[i]==chr(34):
            j=i+1;buf=[]
            while body[j]!=chr(34):
                if body[j]==chr(92): buf.append(body[j:j+2]);j+=2
                else: buf.append(body[j]);j+=1
            out.append(java_unescape("".join(buf)));i=j+1
        elif body.startswith("ExtraFeatures.js()",i): out.append(extra_js());i+=18
        elif body.startswith("BandwidthFeatures.js()",i): out.append(extra_js(os.path.join(ROOT,"android/app/src/main/java/com/netvora/app/BandwidthFeatures.java")));i+=22
        elif body.startswith("NvrCompareFeatures.js()",i): out.append(extra_js(os.path.join(ROOT,"android/app/src/main/java/com/netvora/app/NvrCompareFeatures.java")));i+=23
        elif body.startswith("AssistantFeatures.js()",i): out.append(extra_js(os.path.join(ROOT,"android/app/src/main/java/com/netvora/app/AssistantFeatures.java")));i+=22
        elif body.startswith("LogoData.uri()",i): out.append("data:image/webp;base64,LOGO");i+=14
        elif body.startswith("CURRENT_VERSION_CODE",i): out.append(code);i+=20
        elif body.startswith("CURRENT_VERSION",i): out.append(version);i+=15
        else: i+=1
    return "".join(out)
def check_html(name,html,tmp):
    blocks=re.findall(r"<script>(.*?)</script>",html,re.S)
    assert blocks, name+": no script blocks"
    for idx,js in enumerate(blocks):
        p=os.path.join(tmp,name+"-"+str(idx)+".js")
        open(p,"w",encoding="utf-8").write(js)
        r=subprocess.run(["node","--check",p],capture_output=True,text=True)
        assert r.returncode==0, name+" script "+str(idx)+" syntax error: "+r.stderr
    pages=set(re.findall(r"go\(chr(39)([a-z]+)chr(39)\)".replace("chr(39)",chr(39)),html))
    # page-nvrcompare is created at runtime by nvr_compare.js (sec.id=...)
    dynamic={"nvrcompare"}
    for page in sorted(pages):
        if page in dynamic: continue
        assert (chr(34)+"page-"+page+chr(34) in html) or (chr(39)+"page-"+page+chr(39) in html), name+": missing page-"+page
    print(name+": "+str(len(blocks))+" script blocks parse, go targets "+str(sorted(pages)))
def main():
    tmp=tempfile.mkdtemp(prefix="netvora-nav-")
    ahtml=android_html()
    open(os.path.join(tmp,"android.html"),"w",encoding="utf-8").write(ahtml)
    check_html("android",ahtml,tmp)
    sys.path.insert(0,ROOT)
    import app as desktop
    open(os.path.join(tmp,"desktop.html"),"w",encoding="utf-8").write(desktop.HTML.replace("/*netvora-extra-marker*/",desktop.EXTRA_JS))
    check_html("desktop",desktop.HTML.replace("/*netvora-extra-marker*/",desktop.EXTRA_JS),tmp)
    dom=os.path.join(ROOT,"tests","navigation_dom.js")
    r=subprocess.run(["node",dom,os.path.join(tmp,"android.html"),os.path.join(tmp,"desktop.html")],capture_output=True,text=True)
    sys.stdout.write(r.stdout);sys.stderr.write(r.stderr)
    if r.returncode==2: print("DOM click test skipped (jsdom missing)")
    else: assert r.returncode==0, "DOM navigation test failed"
    print("NAVIGATION CHECK PASSED")
if __name__=="__main__": main()
