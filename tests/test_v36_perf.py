"""v1.5.12.51 smoothness: big lists render in pages, search is debounced,
portal list uses a cached light summary, unused permission removed,
hardware acceleration on. Simulated data only.
Run: python3 tests/test_v36_perf.py"""
import pathlib, subprocess, tempfile

R = pathlib.Path(__file__).resolve().parent.parent
def read(rel): return (R / rel).read_text(encoding="utf-8", errors="ignore")

nvr, vault, scanner = read("nvr_compare.js"), read("site_vault.js"), read("scanner_table.js")
manifest = read("android/app/src/main/AndroidManifest.xml")
main = read("android/app/src/main/java/com/netvora/app/MainActivity.java")

# Pagination + debounce + caches present in sources
for needle in ("SITE_PAGE=30", "siteListLimit", "Show More", "siteListSummary",
               "sitesCacheRaw", "debounce(render,160)", "DETAIL_PAGE=60",
               "renderCache"):
    assert needle in nvr, needle
for needle in ("ENTRY_PAGE = 40", "showMoreEntries", "searchEntries",
               "PREVIEW_PAGE = 60", "showMorePreview"):
    assert needle in vault, needle
for needle in ("ROW_PAGE=80", "nvRowsMore", "scanSearchRender", "savedCacheRaw"):
    assert needle in scanner, needle

# Manifest: unused permission gone, dangerous ones absent, HW accel on
assert "ACCESS_NETWORK_STATE" not in manifest
for bad in ("READ_SMS", "READ_CONTACTS", "SYSTEM_ALERT_WINDOW",
            "BIND_ACCESSIBILITY_SERVICE", "READ_EXTERNAL_STORAGE",
            "MANAGE_EXTERNAL_STORAGE", "QUERY_ALL_PACKAGES"):
    assert bad not in manifest, bad
assert 'android:hardwareAccelerated="true"' in manifest
assert "LAYER_TYPE_HARDWARE" in main
assert "web.clearCache(true)" not in main  # startup wipe removed, LOAD_NO_CACHE stays
assert "LOAD_NO_CACHE" in main

# Embedded copies synced
assert nvr.strip() in read("net_tools.py")
assert vault.strip() in read("app.py")
core = scanner.strip()
brand = "/* AinV Solution v1.5.12.26 Brand/Model/Serial/MAC scan table */"
core = core[:core.rindex(brand)].rstrip()
assert core in read("net_tools.py"), "scanner copy in net_tools.py stale"
import re
java = read("android/app/src/main/java/com/netvora/app/ExtraFeatures.java")
blocks = re.findall(r'return """\n(.*?)\n""";', java, re.S)
assert core in "\n".join(blocks).replace("\\\\", "\\"), "scanner copy in ExtraFeatures stale"
for i in range(1, 6):
    assert f"html{i}()" in main, f"html{i} boundary missing"

# Behaviour: 147 sites render 30 rows; light summary == full summary counts;
# vault renders 40 of 174 cards.
harness = r"""
const fs=require('fs');const ROOT=process.argv[2];
let store={};
global.localStorage={getItem:k=>k in store?store[k]:null,setItem:(k,v)=>{store[k]=String(v);},removeItem:k=>{delete store[k];}};
let els={};
function mkEl(id){return {id,innerHTML:'',textContent:'',value:'',style:{},disabled:false,children:[],
 querySelectorAll:()=>[],querySelector:()=>null,getAttribute:()=>null,setAttribute:()=>{},removeAttribute:()=>{},
 appendChild(c){this.children.push(c);return c;},addEventListener(){},classList:{add(){},remove(){},toggle(){}}};}
global.document={readyState:'complete',querySelector:()=>null,querySelectorAll:()=>[],
 getElementById:id=>els[id]||(els[id]=mkEl(id)),createElement:()=>mkEl('x'),body:mkEl('body'),head:mkEl('head'),addEventListener(){}};
global.window=global;global.addEventListener=()=>{};window.scrollTo=()=>{};window.scrollY=0;window.innerWidth=412;
const sites={};
for(let s=0;s<147;s++){const n=s===0?297:8,entries=[];
 for(let c=0;c<n;c++)entries.push({nvr:'NVR '+(1+c%5),channel:'D'+(1+c%64),name:'Cam '+(c+1),
  ip:'192.168.'+(c%10)+'.'+(10+c%200),model:'DS-2CD',serial:c<4?'DUP'+(c%2):'SER'+s+'-'+c,
  status:c%4?'Live':'Offline'});
 sites['Site '+String(s).padStart(3,'0')]={name:'Site '+s,savedAt:'2026-12-20T00:00:00Z',entries,collectPending:s>0};}
store['ainview_nvr_sites_v1']=JSON.stringify(sites);
eval(fs.readFileSync(ROOT+'/nvr_compare.js','utf8'));
const api=window.AinViewNvrCompare;
api.renderSites();
let html=els['nvcSitesList'].innerHTML;
let rows=(html.match(/data-nvc-site-row=/g)||[]).length;
if(rows!==30)throw new Error('portal rows '+rows+' != 30');
if(!html.includes('Showing 30 of 147 sites'))throw new Error('showing count missing');
if(!html.includes('Show More'))throw new Error('Show More missing');
// light summary must agree with full summary on counts shown in the list
const rec=api.loadSites()['Site 000'];
const light=api.siteListSummary(rec),full=api.siteSummary(rec);
for(const k of ['total','live','offline','empty','duplicate','nvrCount'])
  if(light[k]!==full[k])throw new Error(k+' light '+light[k]+' full '+full[k]);
// loadSites cache: same object until store changes
if(api.loadSites()!==api.loadSites())throw new Error('loadSites not cached');
eval(fs.readFileSync(ROOT+'/site_vault.js','utf8'));
const ui=window.NetvoraVaultUI,st=ui._state;
st.entries=[];
for(let i=0;i<174;i++)st.entries.push({id:String(i),site:'Site '+String(i%147).padStart(3,'0'),
 deviceType:'Camera',username:'admin',password:'Dummy'+i,ip:'10.0.0.'+(i%250),location:'',deviceName:'',notes:''});
ui.renderEntries('');
html=els['nvEntries'].innerHTML;
let cards=(html.match(/nv-item/g)||[]).length;
if(cards>42)throw new Error('vault cards '+cards+' > page');
if(!html.includes('Showing 40 of 174 entries'))throw new Error('vault showing count missing');
ui.showMoreEntries();
html=els['nvEntries'].innerHTML;
if(!html.includes('Showing 80 of 174 entries'))throw new Error('vault show more failed');
// search still filters and resets the page
ui.renderEntries('Site 001');
html=els['nvEntries'].innerHTML;
if(html.includes('Showing'))throw new Error('filtered list should not paginate');
if(st.lockTimer)clearTimeout(st.lockTimer);
console.log('perf harness OK');
"""
with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
    f.write(harness); path = f.name
out = subprocess.run(["node", path, str(R)], capture_output=True, text=True)
assert out.returncode == 0, out.stdout + out.stderr
assert "perf harness OK" in out.stdout
print("test_v36_perf OK")
