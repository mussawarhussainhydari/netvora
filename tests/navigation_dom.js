// DOM regression: click every tile/sidebar go() entry and verify page opens.
const fs=require("fs");
let JSDOM,VirtualConsole;
try{({JSDOM,VirtualConsole}=require("jsdom"));}catch(e){console.error("jsdom missing");process.exit(2);}
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
function assert(c,m){if(!c)throw new Error(m);}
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
    for(const el of clickers){const m=el.getAttribute("onclick").match(/tab\(\x27([A-Za-z]+)\x27/);if(!m)continue;el.click();await sleep(20);const sec=d.getElementById(m[1]);assert(sec,"missing tab section "+m[1]);assert(sec.style.display!=="none","tab "+m[1]+" did not open in "+path);seen.add(m[1]);}
    assert(seen.size>=6,"too few desktop tabs opened: "+[...seen].join(","));
    console.log(path+": desktop tabs OK "+[...seen].sort().join(","));
    const fatal=errors.filter(m=>/SyntaxError|is not defined/.test(m));assert(fatal.length===0,"fatal JS errors: "+fatal.join(" | "));
    dom.window.close();return;
  }
  assert(typeof w.go==="function","go() is not defined in "+path);
  assert(w.titles&&typeof w.titles==="object","titles missing in "+path);
  const expected=["home","devices","scanner","saved","nvrpass","batch","calculator","memory","reset","update","vault"];
  for(const p of expected){assert(d.getElementById("page-"+p),"missing section page-"+p+" in "+path);assert(w.titles[p],"missing title for "+p+" in "+path);}
  const clickers=[...d.querySelectorAll("[onclick]")].filter(el=>/go\(/.test(el.getAttribute("onclick")));
  assert(clickers.length>=expected.length,"too few go() click targets: "+clickers.length);
  const seen=new Set();
  for(const el of clickers){
    const m=el.getAttribute("onclick").match(/go\(\x27([a-z]+)\x27\)/);if(!m)continue;
    const page=m[1];seen.add(page);
    el.click();await sleep(20);
    const sec=d.getElementById("page-"+page);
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
