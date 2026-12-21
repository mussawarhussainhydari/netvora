#!/usr/bin/env python3
"""v1.5.12.51 IDF locations (Mussawar, 2026-12-21): site data records where
each IDF/switch is kept. Pure report checks + real headless Chrome UI flow:
search by IDF location, Site Detail add/edit/delete, refresh persistence,
scan/collect re-save must not wipe IDF data.
Run: python3 tests/test_v50_idf_location.py
"""
import glob, os, subprocess, sys, tempfile, time, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def read(rel):
    return open(os.path.join(ROOT, rel), encoding="utf-8", errors="ignore").read()

for rel in ("nvr_compare.js", "net_tools.py",
            "android/app/src/main/java/com/netvora/app/NvrCompareFeatures.java"):
    s = read(rel)
    for token in ("IDF Locations", "Add IDF", "Save IDF", "nvcIdfLocCollect",
                  "idfReportRows", "siteMatchesQuery"):
        assert token in s, (rel, token)
for rel in ("scanner_table.js", "net_tools.py",
            "android/app/src/main/java/com/netvora/app/ExtraFeatures.java"):
    assert "IDF location (optional" in read(rel), rel

pure = r"""
const api=require(process.argv[2]);
const idfs=[{name:'IDF-1',location:'Ground Floor electrical room',
  switchModel:'DS-3E1526P-SI',switchIp:'192.168.2.10',ports:'24 PoE, 2 uplink',
  uplink:'GF cameras to NVR 1',notes:'Rack A'},
 {name:'IDF-2',location:'2nd Floor riser room',switchModel:'DS-3E1318P-EI',
  switchIp:'192.168.2.11',ports:'16 PoE',uplink:'2F cameras to NVR 2',notes:''}];
const merged=api.mergeIdfs(idfs,[{name:'IDF-1',location:'Ground Floor electrical room',ports:'24 PoE'}]);
if(merged.length!==2)throw new Error('merge duplicated IDF');
const sheets=api.totalReportSheets([],[],null,{site:'mqb 4',idfs:idfs});
const idfSheet=sheets.find(x=>x.name==='IDF Locations');
if(!idfSheet)throw new Error('no IDF sheet: '+sheets.map(x=>x.name));
const flat=JSON.stringify(idfSheet.rows);
for(const t of ['Ground Floor electrical room','DS-3E1526P-SI','192.168.2.10','GF cameras to NVR 1'])
  if(flat.indexOf(t)<0)throw new Error('IDF sheet missing '+t);
const csv=api.toCsv({rows:[]},idfs);
if(csv.indexOf('IDF Locations')<0||csv.indexOf('2nd Floor riser room')<0)
  throw new Error('CSV IDF section missing');
const snap=api.normalizeSnapshot({ok:true,brand:'Hikvision',site:'mqb 4',nvrName:'NVR 1',
  ip:'192.168.2.102',device:{model:'DS-7732NI-K4'},channels:[],storage:[]});
const ppm=api.ppmReportCsv(snap,null,idfs);
if(ppm.indexOf('IDF Locations')<0||ppm.indexOf('electrical room')<0)
  throw new Error('PPM IDF section missing');
const pdf=Buffer.from(api.buildSitePdfData('mqb 4',
  {entries:[],idfs:idfs,savedAt:'2026-12-21'},{nvrCount:0,duplicate:0,sameIp:0})).toString('latin1');
if(pdf.indexOf('IDF Locations')<0||pdf.indexOf('electrical room')<0)
  throw new Error('PDF IDF page missing');
const xlsx=Buffer.from(api.buildTotalReportXlsx([],[],null,{site:'mqb 4',idfs:idfs})).toString('latin1');
if(xlsx.indexOf('IDF Locations')<0||xlsx.indexOf('electrical room')<0)
  throw new Error('XLSX IDF sheet missing');
console.log('PURE IDF REPORT PASS');
"""
with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
    f.write(pure); pure_js = f.name
r = subprocess.run(["node", pure_js, os.path.join(ROOT, "nvr_compare.js")],
                   capture_output=True, text=True, timeout=60)
print(r.stdout); print(r.stderr, file=sys.stderr)
assert r.returncode == 0 and "PURE IDF REPORT PASS" in r.stdout

chrome = glob.glob(os.path.expanduser(
    "~/.cache/ms-playwright/chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell"))
if not chrome:
    print("SKIP: headless chrome not found"); sys.exit(0)

node_script = r"""
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
  let targets;
  for(let i=0;i<50;i++){try{targets=await(await fetch('http://127.0.0.1:9224/json')).json();break;}catch(e){await sleep(200);}}
  const page=targets.find(t=>t.type==='page');
  const ws=new WebSocket(page.webSocketDebuggerUrl);
  await new Promise(r=>ws.onopen=r);
  let id=0;const pending={};
  ws.onmessage=m=>{const d=JSON.parse(m.data);if(d.id&&pending[d.id]){pending[d.id](d);delete pending[d.id];}};
  const send=(method,params)=>new Promise(r=>{const i=++id;pending[i]=r;
    ws.send(JSON.stringify({id:i,method,params:params||{}}));});
  const ev=async expr=>{const d=await send('Runtime.evaluate',
    {expression:expr,returnByValue:true,awaitPromise:true});
    if(d.result&&d.result.exceptionDetails)
      throw new Error(JSON.stringify(d.result.exceptionDetails).slice(0,600));
    return d.result.result.value;};
  await send('Page.enable');await send('Runtime.enable');
  await send('Page.navigate',{url:'http://127.0.0.1:8765/'});
  await sleep(3500);
  await ev(`localStorage.setItem('ainview_last_site_name','mqb 4');
    localStorage.setItem('ainview_nvr_sites_v1',JSON.stringify({'mqb 4':{name:'mqb 4',
      entries:[{nvr:'NVR 1',channel:'1',status:'Live',ip:'192.168.2.186',
        name:'R1-C1-FRNT LOBBY',model:'DS-2CD2523G0-I',serial:'S1',mac:''}],
      idfs:[{name:'IDF-1',location:'Ground Floor electrical room',
        switchModel:'DS-3E1526P-SI',switchIp:'192.168.2.10',ports:'24 PoE, 2 uplink',
        uplink:'GF cameras to NVR 1',notes:'Rack A'}],snapshots:{}}}));'seeded'`);
  await send('Page.reload');await sleep(3500);
  // search by IDF location words, not site name
  await ev(`(function(){var b=document.querySelector('[data-tab="nvrCompareTab"]');
    if(b)b.click();var o=document.getElementById('nvcOpt-sites');if(o)o.click();return 'open';})()`);
  await sleep(1000);
  await ev(`(function(){var box=document.getElementById('nvcSiteSearch');
    box.value='electrical room';box.dispatchEvent(new Event('input',{bubbles:true}));return 'typed';})()`);
  await sleep(900);
  const list=await ev(`(document.getElementById('nvcSitesList')||{}).innerText||''`);
  console.log('search by IDF location:',JSON.stringify(list.slice(0,260)));
  if(list.toLowerCase().indexOf('mqb 4')<0||list.indexOf('IDF-1')<0)
    throw new Error('IDF search did not show site');
  await ev(`(function(){var row=document.querySelector('#nvcSitesList .nvc-site-row');
    if(row)row.click();return !!row;})()`);
  await sleep(1000);
  let detail=await ev(`(document.getElementById('nvcSiteDetail')||{}).innerText||''`);
  for(const t of ['IDF Locations (1)','Ground Floor electrical room','DS-3E1526P-SI','192.168.2.10','Add IDF'])
    if(detail.indexOf(t)<0)throw new Error('detail missing '+t+': '+detail.slice(0,300));
  // ADD IDF-2 through the UI form
  await ev(`document.getElementById('nvcIdfAdd').click();'add'`);
  await sleep(400);
  await ev(`(function(){
    document.getElementById('nvcIdfLocation').value='2nd Floor riser room';
    document.getElementById('nvcIdfSwitchModel').value='DS-3E1318P-EI';
    document.getElementById('nvcIdfSwitchIp').value='192.168.2.11';
    document.getElementById('nvcIdfPorts').value='16 PoE';
    document.getElementById('nvcIdfUplink').value='2F cameras to NVR 2';
    document.getElementById('nvcIdfSave').click();return 'saved';})()`);
  await sleep(600);
  detail=await ev(`(document.getElementById('nvcSiteDetail')||{}).innerText||''`);
  if(detail.indexOf('IDF Locations (2)')<0||detail.indexOf('2nd Floor riser room')<0)
    throw new Error('add IDF failed: '+detail.slice(0,300));
  // EDIT IDF-2 location
  await ev(`document.querySelector('[data-nvc-idf-edit="1"]').click();'edit'`);
  await sleep(400);
  await ev(`(function(){document.getElementById('nvcIdfLocation').value='2nd Floor electrical room';
    document.getElementById('nvcIdfSave').click();return 'edited';})()`);
  await sleep(600);
  // scan re-save (silent auto-save) must NOT wipe IDF data
  const scanKept=await ev(`(function(){
    var st=window.__netvoraScanner;
    st.devices=[{ip:'192.168.2.186',brand:'Hikvision',model:'DS-2CD2523G0-I',
      serial:'S1',mac:'08-a1-89-e3-25-3c',type:'Camera (IPC)',hostname:'',
      ports:[80],status:'Online'}];
    var inp=document.getElementById('nvSiteName');if(inp)inp.value='mqb 4';
    var ok=window.__nvAutoSaveScan();
    var site=JSON.parse(localStorage.getItem('ainview_nvr_sites_v1'))['mqb 4'];
    return ok&&site.idfs&&site.idfs.length===2&&
      site.idfs[1].location==='2nd Floor electrical room';})()`);
  if(!scanKept)throw new Error('scan re-save wiped IDF data');
  // DELETE IDF-2 (two taps)
  await ev(`(function(){var b=document.querySelector('[data-nvc-idf-del="1"]');
    b.click();b.click();return 'deleted';})()`);
  await sleep(600);
  detail=await ev(`(document.getElementById('nvcSiteDetail')||{}).innerText||''`);
  if(detail.indexOf('IDF Locations (1)')<0||detail.indexOf('2nd Floor')>=0)
    throw new Error('delete IDF failed: '+detail.slice(0,300));
  // REFRESH: IDF-1 still there
  await send('Page.reload');await sleep(3500);
  const after=await ev(`(function(){
    var site=JSON.parse(localStorage.getItem('ainview_nvr_sites_v1'))['mqb 4'];
    return site&&site.idfs&&site.idfs.length===1&&
      site.idfs[0].location==='Ground Floor electrical room';})()`);
  if(!after)throw new Error('IDF data lost after refresh');
  ws.close();console.log('IDF UI TEST PASS');
})().catch(e=>{console.error('FAIL',e.message);process.exit(1);});
"""
srv = subprocess.Popen([sys.executable, "app.py", "--browser"], cwd=ROOT,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
profile = tempfile.mkdtemp(prefix="ainv-chrome-")
chrp = subprocess.Popen([chrome[0], "--headless", "--disable-gpu", "--no-sandbox",
                         "--remote-debugging-port=9224",
                         "--user-data-dir=" + profile, "about:blank"],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    for _ in range(50):
        try:
            urllib.request.urlopen("http://127.0.0.1:8765/", timeout=2); break
        except Exception:
            time.sleep(0.2)
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
        f.write(node_script); js = f.name
    r = subprocess.run(["node", js], capture_output=True, text=True, timeout=90)
    print(r.stdout); print(r.stderr, file=sys.stderr)
    assert r.returncode == 0 and "IDF UI TEST PASS" in r.stdout
finally:
    chrp.terminate(); srv.terminate()
print("test_v50_idf_location PASS")
