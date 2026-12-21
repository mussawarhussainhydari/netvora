// DOM regression: click every tile/sidebar go() entry and verify page opens.
const fs=require("fs");
let JSDOM,VirtualConsole;
try{({JSDOM,VirtualConsole}=require("jsdom"));}catch(e){console.error("jsdom missing");process.exit(2);}
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
function assert(c,m){if(!c)throw new Error(m);}
function isVisible(w,el){if(!el)return false;for(let n=el;n&&n.nodeType===1;n=n.parentElement){const st=w.getComputedStyle(n);if(st.display==='none'||st.visibility==='hidden')return false;}return el.textContent.trim().length>0;}
function assertVisible(w,el,label){assert(isVisible(w,el),label+' is not visible (blank page regression)');}
async function testFile(path){
  const html=fs.readFileSync(path,"utf8");
  const errors=[];
  const vc=new VirtualConsole();
  vc.on("jsdomError",e=>{const m=String(e.detail&&e.detail.message||e.message||e);if(!/Not implemented|Could not parse CSS|scrollTo/.test(m))errors.push(m);});
  vc.on("error",m=>errors.push(String(m)));
  const calls=[];
  const dom=new JSDOM(html,{url:"https://netvora.local/",runScripts:"dangerously",pretendToBeVisual:true,virtualConsole:vc,
    beforeParse(window){
      window.Android=new Proxy({},{get:(t,k)=>{if(k==="then")return undefined;return (...a)=>{calls.push(String(k));return "";};}});
      window.scrollTo=()=>{};window.confirm=()=>false;window.alert=()=>{};window.prompt=()=>null;
      window.fetch=()=>Promise.resolve({ok:true,json:async()=>({sites:[],devices:[],saved:[],results:[],items:[]}),text:async()=>String()});
    }});
  const w=dom.window,d=w.document;
  await sleep(300);
  if(typeof w.go!=="function"&&typeof w.tab==="function"){
    const clickers=[...d.querySelectorAll("[onclick]")].filter(el=>/tab\(/.test(el.getAttribute("onclick")));
    const seen=new Set();
    for(const el of clickers){const m=el.getAttribute("onclick").match(/tab\(\x27([A-Za-z]+)\x27/);if(!m)continue;el.click();await sleep(90);const sec=d.getElementById(m[1]);assert(sec,"missing tab section "+m[1]);assert(sec.style.display!=="none","tab "+m[1]+" did not open in "+path);seen.add(m[1]);}
    assert(seen.size>=6,"too few desktop tabs opened: "+[...seen].join(","));
    console.log(path+": desktop tabs OK "+[...seen].sort().join(","));
    const vaultNavs=[...d.querySelectorAll("nav button")].filter(b=>/Site Vault/.test(b.textContent));
    assert(vaultNavs.length===1,"Site Vault must appear once in sidebar, got "+vaultNavs.length+" in "+path);
    assert(d.querySelectorAll("#nvScanner").length===1,"exactly one scanner panel required in "+path);
    assert(d.querySelectorAll("#nvHome").length===1,"exactly one Home required in "+path);
    assert(d.getElementById("nvHomeTotal"),"home Device Management summary missing in "+path);
    const scanSec=d.getElementById("scanTab");
    const visibleScanText=[...scanSec.querySelectorAll("*")].filter(el=>el.children.length===0&&isVisible(w,el)).map(el=>el.textContent).join(" ");
    assert(!/Ya poora network/.test(visibleScanText),"old duplicate Device Management block still visible in "+path);
    assert(!/Home Dashboard/.test([...d.getElementById("home").querySelectorAll("*")].filter(el=>el.children.length===0&&isVisible(w,el)).map(el=>el.textContent).join(" ")),"old Home Dashboard duplicate still visible in "+path);
    for(const brand of ["Hikvision","Dahua","UNV","ZK","Wisenet","CP Plus"])assert(scanSec.textContent.includes(brand),"scanner missing brand tab "+brand+" in "+path);
    assert(d.getElementById("nvModeCurrent")&&d.getElementById("nvModeRange"),"Current Subnet/Specified Range toggle missing in "+path);
    assert(d.getElementById("nvExportBtn")&&d.getElementById("nvManualBtn"),"Export/Manually Add missing in "+path);
    const fatal=errors.filter(m=>/SyntaxError|is not defined/.test(m));assert(fatal.length===0,"fatal JS errors: "+fatal.join(" | "));
    dom.window.close();return;
  }
  assert(typeof w.go==="function","go() is not defined in "+path);
  assert(w.titles&&typeof w.titles==="object","titles missing in "+path);
  const expected=["home","devices","scanner","saved","nvrpass","batch","calculator","nvrcompare","reset","update","vault"];
  for(const p of expected){assert(d.getElementById("page-"+p),"missing section page-"+p+" in "+path);assert(w.titles[p],"missing title for "+p+" in "+path);}
  const clickers=[...d.querySelectorAll("[onclick]")].filter(el=>/go\(/.test(el.getAttribute("onclick")));
  assert(clickers.length>=expected.length,"too few go() click targets: "+clickers.length);
  const seen=new Set();
  for(const el of clickers){
    const m=el.getAttribute("onclick").match(/go\(\x27([a-z]+)\x27\)/);if(!m)continue;
    const page=m[1];seen.add(page);
    el.click();await sleep(90);
    const sec=d.getElementById("page-"+page);
    assertVisible(w,sec,"page-"+page+" in "+path);
      assert(sec.classList.contains("active"),"click go("+page+") did not activate page-"+page+" in "+path+" errors="+errors.join(" | "));
    const title=d.getElementById("pageTitle");
    if(title)assert(title.textContent===w.titles[page],"title mismatch for "+page+": "+title.textContent);
  }
  if(!seen.has("vault")){
    const vt=[...d.querySelectorAll("button,div,a,li")].filter(el=>/Site Vault/.test(el.textContent)&&typeof el.onclick==="function");
    assert(vt.length>0,"no Site Vault tile/sidebar entry in "+path);
    vt[vt.length-1].click();await sleep(30);
    assert(d.getElementById("page-vault").classList.contains("active"),"Site Vault entry did not open page-vault in "+path);
    seen.add("vault");console.log(path+": Site Vault entry OK");
  }
  for(const p of expected)assert(seen.has(p),"no tile/sidebar entry clicks go("+p+") in "+path);
  console.log(path+": clicked "+clickers.length+" go() entries, pages "+[...seen].sort().join(","));
  w.go("devices");await sleep(20);
  const back=d.getElementById("backBtn");
  if(back){back.click();await sleep(20);assert(d.getElementById("page-home").classList.contains("active"),"back button did not return home in "+path);console.log(path+": back button OK");}
  if(typeof w.handleBack==="function"){
    w.go("devices");await sleep(20);
    const r1=w.handleBack();await sleep(20);
    assert(d.getElementById("page-home").classList.contains("active"),"handleBack did not return home in "+path+" r="+r1);
    const r2=w.handleBack();
    console.log(path+": handleBack OK (subpage->"+r1+", home->"+r2+")");
  }
  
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
      assert(d.querySelectorAll("#nvScanner").length===1,"exactly one scanner panel required in "+path);
      assert([...d.querySelectorAll("#sidebar button,nav button")].filter(b=>/Site Vault/.test(b.textContent)).length===1,"Site Vault must appear once in sidebar in "+path);
      for(const brand of ["Wisenet","CP Plus"])assert(scanText.includes(brand),"scanner missing brand tab "+brand+" in "+path);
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
    const searches=[...d.querySelectorAll("input")].filter(el=>/search/i.test((el.id||"")+(el.placeholder||"")+(el.getAttribute("oninput")||"")));
  for(const el of searches){el.value="192.168";el.dispatchEvent(new w.Event("input",{bubbles:true}));await sleep(10);}
  console.log(path+": search inputs exercised "+searches.length);
  const fatal=errors.filter(m=>/SyntaxError|is not defined|is not a function/.test(m));
  assert(fatal.length===0,"fatal JS errors in "+path+": "+fatal.join(" | "));
  if(errors.length)console.log(path+": non-fatal JS errors: "+errors.slice(0,5).join(" | "));
  dom.window.close();
}
(async()=>{for(const f of process.argv.slice(2))await testFile(f);console.log("DOM NAVIGATION OK");})().catch(e=>{console.error(e.stack||e);process.exit(1);});
process.on("unhandledRejection",e=>console.log("unhandled rejection (network stub): "+(e&&e.message||e)));
