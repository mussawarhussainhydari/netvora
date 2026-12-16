import json, os, re, sys

OLD = "1.5.12.8"
NEW = "1.5.12.9"
GUARD = ("try{document.querySelectorAll('section.page,section.tabpage').forEach(function(s){" 
         "var p=s.parentNode;while(p&&p!==document.body){if(p.classList&&(p.classList.contains('page')||p.classList.contains('tabpage'))){" 
         "p.parentNode.appendChild(s);break;}p=p.parentNode;}});}catch(e){}")

def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()

def write(p, s):
    with open(p, "w", encoding="utf-8") as f:
        f.write(s)

def is_page(tag):
    m = re.search(r"id\s*=\s*['\"]([^'\"]+)", tag)
    sid = m.group(1) if m else ""
    m = re.search(r"class\s*=\s*['\"]([^'\"]+)", tag)
    cls = m.group(1) if m else ""
    return sid.startswith("page-") or sid.startswith("tab-") or "page" in cls.split() or "tabpage" in cls.split(), sid, cls

def fix_sections(path):
    src = read(path)
    start = src.find("<main")
    end = src.find("</main>", start)
    if start < 0 or end < 0:
        print(path, "no <main> found, skipped")
        return 0
    seg = src[start:end]
    print(path, "section tags in main:")
    for m in re.finditer(r"<section\b[^>]*>", seg):
        print("  ", m.group(0)[:160])
    out = []
    stack = []
    last = 0
    inserted = 0
    for m in re.finditer(r"<section\b[^>]*>|</section>", seg):
        tag = m.group(0)
        if tag.startswith("</"):
            if stack:
                stack.pop()
            continue
        page, sid, cls = is_page(tag)
        if page and any(p for p, _ in stack):
            out.append(seg[last:m.start()])
            while stack:
                was_page, was_id = stack.pop()
                out.append("</section>")
                inserted += 1
                print(path, "inserted </section> closing", was_id, "before", sid)
                if was_page:
                    break
            last = m.start()
        stack.append((page, sid))
    out.append(seg[last:])
    seg = "".join(out)
    stack = []
    for m in re.finditer(r"<section\b[^>]*>|</section>", seg):
        tag = m.group(0)
        if tag.startswith("</"):
            if stack:
                stack.pop()
        else:
            page, sid, cls = is_page(tag)
            stack.append((page, sid))
    if any(p for p, _ in stack):
        closes = "</section>" * len(stack)
        print(path, "closing", len(stack), "open sections before </main>:", stack)
        seg = seg + closes
        inserted += len(stack)
    if inserted:
        write(path, src[:start] + seg + src[end:])
    print(path, "inserted closes:", inserted)
    return inserted

def inject_guard(path, anchors):
    if not os.path.exists(path):
        print(path, "missing, guard skipped")
        return 0
    src = read(path)
    if "p.parentNode.appendChild(s)" in src:
        print(path, "guard already present")
        return 0
    total = 0
    for anchor in anchors:
        if anchor in src:
            src = src.replace(anchor, anchor + GUARD, 1)
            total += 1
            print(path, "guard injected after", anchor)
    if total:
        write(path, src)
    return total

for p in ["android/app/src/main/java/com/netvora/app/ExtraFeatures.java", "scanner_table.js", "net_tools.py"]:
    if os.path.exists(p):
        names = sorted(set(re.findall(r"function\s+([A-Za-z_$][\w$]*[Ss]can[\w$]*)\s*\(", read(p))))
        print(p, "scan functions:", names)

total = 0
for p in ["android/app/src/main/java/com/netvora/app/MainActivity.java", "app.py", "net_tools.py"]:
    if os.path.exists(p):
        total += fix_sections(p)
print("total inserted section closes:", total)
assert total >= 1, "no missing </section> found - diagnosis wrong, stopping"

for p in ["android/app/src/main/java/com/netvora/app/MainActivity.java", "app.py", "net_tools.py"]:
    if os.path.exists(p):
        s = read(p)
        s2 = s.replace("<div id='homeTiles'></div></div>", "<div id='homeTiles'></div>")
        if s2 != s:
            write(p, s2)
            print(p, "removed stray </div> after homeTiles")

inject_guard("android/app/src/main/java/com/netvora/app/MainActivity.java", ["function go(id){", "function go(id) {", "go=function(id){", "function go(page){"])
inject_guard("app.py", ["function go(id){", "function tab(id,btn){"])
inject_guard("android/app/src/main/java/com/netvora/app/ExtraFeatures.java", ["function buildHomeTiles(){"])
inject_guard("scanner_table.js", ["function buildHomeTiles(){"])
inject_guard("net_tools.py", ["function buildHomeTiles(){"])

nav = "tests/navigation_dom.js"
s = read(nav)
assert "assertVisible" not in s
anchor = "function assert(c,m){if(!c)throw new Error(m);}"
assert anchor in s, "assert anchor not found in navigation_dom.js"
helper = anchor + "\nfunction isVisible(w,el){if(!el)return false;for(let n=el;n&&n.nodeType===1;n=n.parentElement){const st=w.getComputedStyle(n);if(st.display==='none'||st.visibility==='hidden')return false;}return el.textContent.trim().length>0;}\nfunction assertVisible(w,el,label){assert(isVisible(w,el),label+' is not visible (blank page regression)');}"
s = s.replace(anchor, helper, 1)
old = 'assert(sec.classList.contains("active")'
assert old in s
s = s.replace(old, 'assertVisible(w,sec,"page-"+page+" in "+path);\n      ' + old, 1)
block = r'''
    const allPages=[...d.querySelectorAll("section.page,section.tabpage")];
    assert(allPages.length>=5,"expected >=5 pages, got "+allPages.length+" in "+path);
    for(const sec of allPages){const par=sec.parentElement;assert(!par||!(par.classList.contains("page")||par.classList.contains("tabpage")),sec.id+" nested inside another page ("+(par&&par.id)+") in "+path+" - blank page regression");}
    if(typeof w.go==="function"){
      w.go("home");await sleep(150);
      assertVisible(w,d.getElementById("page-home"),"home in "+path);
      assert(d.querySelectorAll("#nvHome").length===1,"home icon sections must be single, got "+d.querySelectorAll("#nvHome").length+" in "+path);
      assertVisible(w,d.getElementById("nvHome"),"home icon sections in "+path);
      const navTargets=new Set();
      d.querySelectorAll("[onclick]").forEach(el=>{const m=(el.getAttribute("onclick")||"").match(/go\(['"]([a-zA-Z0-9_-]+)['"]\)/);if(m)navTargets.add(m[1]);});
      assert(navTargets.size>=5,"expected >=5 nav targets, got "+[...navTargets].join(",")+" in "+path);
      for(const page of navTargets){const sec=d.getElementById("page-"+page);if(!sec)continue;w.go(page);await sleep(70);assertVisible(w,sec,"nav target page-"+page+" in "+path);}
      w.go("scanner");await sleep(200);
      const scanSec=d.getElementById("page-scanner");
      assertVisible(w,scanSec,"scanner in "+path);
      const scanText=scanSec.textContent;
      const scanAll=scanText+" "+[...scanSec.querySelectorAll("input")].map(i=>(i.value||"")+" "+(i.placeholder||"")).join(" ");console.log("scanner text:",scanAll.slice(0,600));assert(/dhcp|network|range|192\.168\./i.test(scanAll),"scanner missing DHCP IP/range in "+path);
      assert([...scanSec.querySelectorAll("input")].some(i=>w.getComputedStyle(i).display!=="none"),"scanner missing visible IP/range input in "+path);
      const scanBtns=[...scanSec.querySelectorAll("button")].filter(b=>isVisible(w,b)&&/^\s*(scan|start scan|scan network)\s*$/i.test(b.textContent));
      assert(scanBtns.length===1,"scanner must have exactly one visible Scan button, got "+scanBtns.length+": "+[...scanSec.querySelectorAll("button")].map(b=>b.textContent.trim()).join("|")+" in "+path);
      assert(/hikvision/i.test(scanText)&&/dahua/i.test(scanText),"scanner missing brand tabs in "+path);
      const tbl=scanSec.querySelector("table");assert(tbl,"scanner missing results table in "+path);assertVisible(w,tbl,"scanner table in "+path);
      assert(scanSec.querySelector("#scanBar")||scanSec.querySelector("progress"),"scanner missing progress bar in "+path);if(typeof w.updateScanProgress==="function"){w.updateScanProgress(128,254);}else if(typeof w.scanProgress==="function"){w.scanProgress(128,254,2);}
      const fake=[{ip:"192.168.1.1",mac:"AA:BB:CC:DD:EE:01",brand:"Gateway",model:"Router",type:"Gateway",name:"Gateway"},{ip:"192.168.1.64",mac:"AA:BB:CC:DD:EE:64",brand:"Hikvision",model:"DS-2CD",type:"Camera",name:"Camera"}];
      let simulated=false;if(typeof w.addScanResult==="function"){w.addScanResult("192.168.1.1","80","Gateway","AA:BB:CC:DD:EE:01");w.addScanResult("192.168.1.64","80,554","Hikvision Camera","AA:BB:CC:DD:EE:64");simulated=true;console.log("simulated scan via addScanResult in",path);}
      for(const fn of ["nvRenderScan","nvRenderResults","renderScanResults","onScanResults","nvScanDone","scanDone","nvShowScan","showScanResults"]){if(typeof w[fn]==="function"){try{w[fn](fake);}catch(e){try{w[fn](JSON.stringify(fake));}catch(e2){}}simulated=true;console.log("simulated scan via",fn,"in",path);break;}}
      if(!simulated){scanBtns[0].click();await sleep(400);}
      await sleep(250);
      const afterText=d.getElementById("page-scanner").textContent;
      assert(afterText.includes("192.168.1.1")&&afterText.includes("192.168.1.64"),"simulated scan did not show gateway+device in "+path+"; scanner text: "+afterText.slice(0,500));
      assertVisible(w,d.getElementById("page-scanner"),"scanner after simulated scan in "+path);
      for(const id of ["deviceSearch","vaultSearch"]){
        const inp=d.getElementById(id);
        if(inp){inp.value="zzz-no-match";inp.dispatchEvent(new w.Event("input",{bubbles:true}));await sleep(90);inp.value="";inp.dispatchEvent(new w.Event("input",{bubbles:true}));await sleep(90);}
        else console.log("note: no",id,"in",path);
      }
      w.go("devices");await sleep(120);assertVisible(w,d.getElementById("page-devices"),"saved devices in "+path);
    } else {
      const tabs=[...d.querySelectorAll("[data-tab],[onclick*='tab(']")];
      assert(tabs.length>=5,"expected >=5 desktop tabs, got "+tabs.length+" in "+path);
      for(const t of tabs){t.click();await sleep(90);const vis=allPages.filter(sec=>isVisible(w,sec));assert(vis.length>=1,"no visible page after desktop tab "+(t.getAttribute("data-tab")||t.textContent.trim())+" in "+path);}
    }
'''
anchor2 = "const searches="
assert anchor2 in s, "searches anchor not found"
s = s.replace(anchor2, block + "    " + anchor2, 1)
write(nav, s)
print("navigation_dom.js regression block added")

for p in ["android/app/build.gradle", "android/app/src/main/java/com/netvora/app/MainActivity.java",
          "app.py", "net_tools.py", "tests/test_update_version.py",
          ".github/workflows/build-apk.yml", ".github/workflows/build-exe.yml", "README.md"]:
    if not os.path.exists(p):
        continue
    s = read(p)
    s2 = s.replace(OLD, NEW)
    s2 = re.sub(r"(versionCode\s+)270\b", r"\g<1>271", s2)
    s2 = re.sub(r"(VERSION_CODE\s*=\s*)270\b", r"\g<1>271", s2)
    s2 = re.sub(r"(version_code\"?\s*[:=]\s*)270\b", r"\g<1>271", s2); s2 = s2.replace(", 271, True", ", 272, True").replace("270", "271") if p.startswith("tests/") else s2
    if s2 != s:
        write(p, s2)
        print(p, "version bumped")

vj = json.loads(read("version.json"))
for k in list(vj.keys()):
    v = vj[k]
    if isinstance(v, str):
        vj[k] = v.replace(OLD, NEW)
    if k in ("version_code", "versionCode"):
        vj[k] = 271
vj["version"] = NEW
vj["notes"] = ("v1.5.12.9: URGENT fix for blank pages in v1.5.12.8. The home grid removal "
               "dropped the home section closing tag, nesting every other page inside Home, "
               "so IP Scanner, Device Management, Batch IP Plan, Calculator, Site Memory and "
               "Device Reset opened blank. Restored page structure, added a runtime guard and "
               "visibility regression tests tapping every nav target. Permanent signing unchanged.")
write("version.json", json.dumps(vj, indent=2) + "\n")
print("version.json:", vj)
print("PATCH OK")
