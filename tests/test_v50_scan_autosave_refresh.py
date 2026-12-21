#!/usr/bin/env python3
"""v1.5.12.50 scan auto-save + refresh (Mussawar, 2026-12-21): after a
scan, data auto-saves to the remembered site (mqb 4); after page
refresh, Site Portal search by site name shows scan+collect merged.
Real headless Chrome against the real app server.
Run: python3 tests/test_v50_scan_autosave_refresh.py
"""
import glob, os, subprocess, sys, tempfile, time, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def read(rel):
    return open(os.path.join(ROOT, rel), encoding="utf-8", errors="ignore").read()

for rel in ("scanner_table.js", "net_tools.py",
            "android/app/src/main/java/com/netvora/app/ExtraFeatures.java"):
    s = read(rel)
    assert "autoSaveScan" in s and "ainview_last_site_name" in s and "nvSiteName" in s, rel
for rel in ("nvr_compare.js", "net_tools.py",
            "android/app/src/main/java/com/netvora/app/NvrCompareFeatures.java"):
    assert "rememberLastSite" in read(rel), rel

chrome = glob.glob(os.path.expanduser(
    "~/.cache/ms-playwright/chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell"))
if not chrome:
    print("SKIP: headless chrome not found"); sys.exit(0)

node_script = r"""
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
  let targets;
  for(let i=0;i<50;i++){try{targets=await(await fetch('http://127.0.0.1:9223/json')).json();break;}catch(e){await sleep(200);}}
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
      throw new Error(JSON.stringify(d.result.exceptionDetails).slice(0,500));
    return d.result.result.value;};
  await send('Page.enable');await send('Runtime.enable');
  await send('Page.navigate',{url:'http://127.0.0.1:8765/'});
  await sleep(3500);
  // seed a collect entry (serial blank, like MQB 4) + remembered site
  await ev(`localStorage.setItem('ainview_last_site_name','mqb 4');
    localStorage.setItem('ainview_nvr_sites_v1',JSON.stringify({'mqb 4':{name:'mqb 4',
      entries:[{nvr:'NVR 1',channel:'1',status:'Live',ip:'192.168.2.186',
        name:'R1-C1-FRNT LOBBY',model:'',serial:'',mac:''}],snapshots:{}}}));'seeded'`);
  // simulate finished scan, then auto-save (what scan finish calls)
  const saved=await ev(`(function(){
    var st=window.__netvoraScanner;
    st.devices=[{ip:'192.168.2.186',brand:'Hikvision',model:'DS-2CD2523G0-I',
      serial:'DS-2CD2523G0-IS20210506AAWRF86686297',mac:'08-a1-89-e3-25-3c',
      type:'Camera (IPC)',hostname:'',ports:[80],status:'Online'},
     {ip:'192.168.2.101',brand:'Hikvision',model:'DS-7732NI-K4',
      serial:'NVR2SERIAL',mac:'08-a1-89-00-00-01',type:'NVR',hostname:'',
      ports:[80],status:'Online'}];
    var inp=document.getElementById('nvSiteName');if(inp)inp.value='mqb 4';
    return window.__nvAutoSaveScan();})()`);
  if(saved!==true)throw new Error('autoSaveScan returned '+saved);
  const before=await ev(`localStorage.getItem('ainview_nvr_sites_v1')`);
  const site=JSON.parse(before)['mqb 4'];
  if(!site)throw new Error('site not saved');
  const collect=site.entries.find(e=>e.nvr==='NVR 1');
  if(!collect||collect.serial.indexOf('AAWRF86686297')<0)
    throw new Error('collect entry not enriched: '+JSON.stringify(collect));
  if(!site.entries.some(e=>e.nvr==='Scan'&&e.ip==='192.168.2.101'))
    throw new Error('scan entries missing');
  console.log('auto-saved entries:',site.entries.length);
  // REFRESH
  await send('Page.reload');await sleep(3500);
  const restored=await ev(`(function(){var o=JSON.parse(localStorage.getItem('ainview_last_scan_v1')||'null');
    return !!(o&&o.devices&&o.devices.length>=2&&window.__netvoraScanner.devices.length>=2);})()`);
  console.log('last scan restored after refresh:',restored);
  if(!restored)throw new Error('scan not restored after refresh');
  // open NVR Compare -> Site Portal search "mqb 4"
  await ev(`(function(){var b=document.querySelector('[data-tab="nvrCompareTab"]');
    if(b)b.click();return !!b;})()`);
  await sleep(1200);
  const found=await ev(`(function(){
    var box=document.getElementById('nvcSiteSearch');
    if(!box)return 'no search box';
    box.value='mqb 4';box.dispatchEvent(new Event('input',{bubbles:true}));
    return 'typed';})()`);
  await sleep(800);
  const list=await ev(`(document.getElementById('nvcSitesList')||{}).innerText||''`);
  console.log('portal list after refresh+search:',JSON.stringify(list.slice(0,300)));
  if(list.toLowerCase().indexOf('mqb 4')<0)throw new Error('mqb 4 not in portal after refresh');
  // open the site, merged serial must show
  await ev(`(function(){var rows=document.querySelectorAll('#nvcSitesList .nvc-site-row');
    for(var i=0;i<rows.length;i++)if(rows[i].innerText.toLowerCase().indexOf('mqb 4')>=0){rows[i].click();return 'opened';}
    return 'no row';})()`);
  await sleep(1000);
  const detail=await ev(`document.body.innerText`);
  if(detail.indexOf('AAWRF86686297')<0&&detail.indexOf('DS-2CD2523G0-I')<0)
    throw new Error('merged serial/model not in site detail');
  console.log('merged serial/model visible in site detail after refresh: true');
  ws.close();console.log('REFRESH TEST PASS');
})().catch(e=>{console.error('FAIL',e.message);process.exit(1);});
"""
srv = subprocess.Popen([sys.executable, "app.py", "--browser"], cwd=ROOT,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
profile = tempfile.mkdtemp(prefix="ainv-chrome-")
chrp = subprocess.Popen([chrome[0], "--headless", "--disable-gpu", "--no-sandbox",
                         "--remote-debugging-port=9223",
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
    assert r.returncode == 0 and "REFRESH TEST PASS" in r.stdout
finally:
    chrp.terminate(); srv.terminate()
print("test_v50_scan_autosave_refresh PASS")
