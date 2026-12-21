import json, os, subprocess, sys, tempfile, threading, urllib.request, urllib.error
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# JS merge/conflict/encryption tests via node
js=r'''
const sync=require(process.cwd()+'/sync.js'); const vault=require(process.cwd()+'/site_vault.js');
global.window={NetvoraVault:vault};
(async()=>{
 const assert=require('assert');
 const laptop={sites:{'mqb 4':{name:'mqb 4',savedAt:'2026-12-21T10:00:00Z',
   entries:[{ip:'192.168.2.186',serial:'S1',model:'',channel:1,nvr:'NVR 1'}],
   idfs:[{name:'IDF-1',location:'4th floor'}]}},
  devices:[{ip:'192.168.2.102',serial:'N1'}],learned:[{q:'a'}],
  settings:{lang:'ur'},vault:null};
 const phone={sites:{'MQB 4':{name:'MQB 4',savedAt:'2026-12-21T09:00:00Z',
   entries:[{ip:'192.168.2.186',serial:'S1',model:'DS-2CD2523G0-I',mac:'08-a1',channel:1,nvr:'NVR 1'},
            {ip:'192.168.2.187',serial:'S2',model:'DS-X',channel:2,nvr:'NVR 1'}],idfs:[]},
   'Dar Al Buteen':{name:'Dar Al Buteen',savedAt:'2026-12-20T00:00:00Z',entries:[],idfs:[]}},
  devices:[{ip:'192.168.2.102',serial:'N1',model:'DS-7732NI-K4'}],learned:[{q:'a'},{q:'b'}],
  settings:{voice:'Aoede'},vault:null};
 let m=await sync.mergeBundles(laptop,phone,'');
 assert.strictEqual(Object.keys(m.sites).length,2,'site dedupe by name');
 const site=m.sites['mqb 4'];
 assert.strictEqual(site.entries.length,2,'entry dedupe');
 assert.strictEqual(site.entries[0].model,'DS-2CD2523G0-I','blank filled from phone');
 assert.strictEqual(site.idfs[0].location,'4th floor','IDF kept');
 assert.strictEqual(m.devices.length,1); assert.strictEqual(m.devices[0].model,'DS-7732NI-K4');
 assert.strictEqual(m.learned.length,2);
 // vault encryption merge with PIN; no plain password in bundle
 const v1=await vault.encryptJson('1234',{entries:[{site:'MQB 4',ip:'192.168.2.102',username:'admin',password:'SecretPass1'}]},'netvora-vault');
 const v2=await vault.encryptJson('1234',{entries:[{site:'MQB 4',ip:'192.168.2.101',username:'admin',password:'SecretPass2'}]},'netvora-vault');
 laptop.vault=v1; phone.vault=v2;
 assert(!JSON.stringify(laptop).includes('SecretPass1'),'plain password leaked');
 let m2=await sync.mergeBundles(laptop,phone,'1234');
 const dec=await vault.decryptJson('1234',m2.vault);
 assert.strictEqual(dec.entries.length,2,'vault entries merged');
 let m3=await sync.mergeBundles(laptop,phone,'');
 assert(m3.vaultNote.includes('nothing overwritten'),'no-PIN vault note'); assert.strictEqual(m3.vault, laptop.vault,'local vault not overwritten');
 // Gemini key never in bundle
 const store={_:{ainv_gemini_key:'KEY123',ainview_nvr_sites_v1:'{}'},
  getItem(k){return this._[k]||null},setItem(k,v){this._[k]=v}};
 assert(!JSON.stringify(sync.buildBundle(store)).includes('KEY123'),'gemini key leaked');
 console.log('JS sync tests PASS');
})().catch(e=>{console.error(e);process.exit(1)});
'''
open('/tmp/sync_test.js','w').write(js)
r=subprocess.run(['node','/tmp/sync_test.js'],cwd=ROOT,capture_output=True,text=True)
print(r.stdout,r.stderr); assert r.returncode==0
# Server pairing/exchange + LAN guard logic (loopback client)
os.environ['AINVIEW_DATA_DIR']=tempfile.mkdtemp()
sys.path.insert(0,ROOT)
import app
from http.server import ThreadingHTTPServer
srv=ThreadingHTTPServer(('127.0.0.1',0),app.H); port=srv.server_address[1]
threading.Thread(target=srv.serve_forever,daemon=True).start()
def post(path,body):
    req=urllib.request.Request(f'http://127.0.0.1:{port}{path}',
      data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
    try:
        with urllib.request.urlopen(req) as resp: return resp.status,json.load(resp)
    except urllib.error.HTTPError as e: return e.code,json.load(e)
st,d=post('/api/sync/pair-start',{}); assert st==200 and len(d['code'])==6,d
st,d2=post('/api/sync/pair',{'code':'000000' if d['code']!='000000' else '111111'})
assert st==401,d2
st,d2=post('/api/sync/pair',{'code':d['code']}); assert st==200 and d2['token']
post('/api/sync/push',{'bundle':{'sites':{'mqb 4':{}}}})
st,d3=post('/api/sync/exchange',{'token':d2['token'],'bundle':{'sites':{'phone site':{}}}})
assert st==200 and 'mqb 4' in d3['bundle']['sites'],d3
st,d4=post('/api/sync/pull',{}); assert 'phone site' in d4['bundle']['sites']
st,_=post('/api/sync/exchange',{'token':'wrong','bundle':{}}); assert st==401
# state file holds hashes only, no code/token plain
raw=open(app._SYNC_FILE).read()
assert d['code'] not in raw and d2['token'] not in raw
srv.shutdown(); print('Server sync tests PASS')
