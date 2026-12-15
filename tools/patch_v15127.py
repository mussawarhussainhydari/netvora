import pathlib, re, sys

def read(p):
    return pathlib.Path(p).read_text(encoding='utf-8')

def write(p, t):
    pathlib.Path(p).write_text(t, encoding='utf-8')
    print('patched', p)

def must(c, m):
    if not c:
        raise SystemExit('PATCH FAIL: ' + m)

def sub(t, pat, repl, msg, count=1, flags=0):
    n, c = re.subn(pat, lambda m: (re.sub(r'\\([1-9])', lambda g: m.group(int(g.group(1))) or '', repl).replace('\\n', '\n') if '\\1' in repl else repl), t, count=count, flags=flags)
    must(c >= 1, msg)
    return n

def replace_func(t, sig, new, msg):
    i = t.find(sig)
    must(i >= 0, msg + ' signature not found: ' + sig)
    j = t.find('{', i)
    must(j >= 0, msg + ' no brace')
    depth = 0; k = j; q = None; esc = False
    while k < len(t):
        ch = t[k]
        if q:
            if esc: esc = False
            elif ch == '\\': esc = True
            elif ch == q: q = None
            k += 1; continue
        if ch in '\'"`':
            q = ch; k += 1; continue
        if ch == '/' and k + 1 < len(t) and t[k+1] == '/':
            e = t.find('\n', k); k = len(t) if e < 0 else e; continue
        if ch == '/' and k + 1 < len(t) and t[k+1] == '*':
            e = t.find('*/', k); must(e >= 0, msg + ' comment'); k = e + 2; continue
        if ch == '{': depth += 1
        elif ch == '}':
            depth -= 1
            if depth == 0:
                return t[:i] + new + t[k+1:]
        k += 1
    raise SystemExit('PATCH FAIL: ' + msg + ' unbalanced')

# ---------------- Site Vault ----------------
MASKPASS = "function maskPass(p){p=cleanValue(p);if(!p)return '—';var n=Math.min(Math.max(p.length,4),12);var out='';for(var i=0;i<n;i++)out+='•';return out;}\n"
PARSECSV = "function parseCsv(text){var lines=String(text||'').split(String.fromCharCode(10));for(var i=0;i<Math.min(lines.length,10);i++){var cells=lines[i].split(',');var known=cells.map(headerField).filter(Boolean);if(known.length>=2&&(known.indexOf('username')>=0||known.indexOf('password')>=0))return rowsToEntries(lines.map(function(l){return l.split(',');}),'');}return parseCsvOriginal(text);}"+chr(10);PARSECSV2='function csvRowsV2(text){var rows=[],row=[],cell="",q=false,s=String(text||""),DQ=String.fromCharCode(34),NL=String.fromCharCode(10),CR=String.fromCharCode(13);if(s.charCodeAt(0)===0xfeff)s=s.slice(1);for(var i=0;i<s.length;i++){var c=s[i];if(q){if(c===DQ){if(s[i+1]===DQ){cell+=DQ;i++;}else q=false;}else cell+=c;}else if(c===DQ)q=true;else if(c===","){row.push(cell);cell="";}else if(c===NL){row.push(cell);rows.push(row);row=[];cell="";}else if(c!==CR)cell+=c;}if(cell!==""||row.length){row.push(cell);rows.push(row);}return rows.filter(function(r){return r.join("").trim();});}function parseCsv(text){var rows=csvRowsV2(text),hi=-1;for(var i=0;i<Math.min(rows.length,10);i++){var f=rows[i].map(headerField),k=f.filter(Boolean).length;if(k>=2&&(f.indexOf("username")>=0||f.indexOf("password")>=0)){hi=i;break;}}var low=String(text||"").toLowerCase(),user=low.indexOf("password(s)")>=0||low.indexOf("site / location")>=0||low.indexOf("system / device")>=0||low.indexOf("extra notes")>=0;if(hi>0||user)return rowsToEntries(rows);return parseCsvOriginal(text);}';HEADERFIELD = '''function headerField(cell){
  var h=cleanValue(cell).toLowerCase().replace(/[^a-z0-9]+/g,' ').trim();
  if(!h)return '';
  var map={'s no':'','sr no':'','serial':'','serial no':'','no':'','section':'section','area':'section','zone':'section','site':'site','site name':'site','site location':'site','site location name':'site','location':'site','location name':'site','branch':'site','branch name':'site','building':'site','system device':'deviceType','system':'deviceType','device':'deviceType','device type':'deviceType','system type':'deviceType','equipment':'deviceType','device name':'deviceName','name':'deviceName','username':'username','user name':'username','user':'username','login':'username','login id':'username','user id':'username','password':'password','passwords':'password','password s':'password','pass':'password','pwd':'password','extra notes idf ip':'notes','extra notes':'notes','notes':'notes','note':'notes','remarks':'notes','comment':'notes','ip':'ip','ip address':'ip','idf ip':'ip','gateway':'gateway','subnet':'subnet','subnet mask':'subnet','port':'port'};
  if(Object.prototype.hasOwnProperty.call(map,h))return map[h];
  if(h.indexOf('password')>=0||h.indexOf('pwd')>=0)return 'password';
  if(h.indexOf('user')>=0||h.indexOf('login')>=0)return 'username';
  if(h.indexOf('notes')>=0||h.indexOf('remark')>=0||h.indexOf('comment')>=0)return 'notes';
  if(h.indexOf('site')>=0||h.indexOf('location')>=0||h.indexOf('branch')>=0)return 'site';
  if(h.indexOf('section')>=0)return 'section';
  if(h.indexOf('device')>=0||h.indexOf('system')>=0||h.indexOf('equipment')>=0)return 'deviceType';
  if(h.indexOf('gateway')>=0)return 'gateway';
  if(h.indexOf('subnet')>=0)return 'subnet';
  if(h.indexOf('ip')>=0)return 'ip';
  if(h.indexOf('port')>=0)return 'port';
  return '';
}'''
ROWSTO = '''function rowsToEntries(rows,sheetName){
  rows=(rows||[]).filter(function(r){return r&&r.some(function(c){return cleanValue(c).trim()!=='';});});
  if(!rows.length)return [];
  var headerIdx=-1,fields=null;
  for(var i=0;i<Math.min(rows.length,10);i++){
    var f=rows[i].map(headerField);
    var known=f.filter(Boolean);
    if(known.length>=2&&(known.indexOf('username')>=0||known.indexOf('password')>=0||known.indexOf('site')>=0)){headerIdx=i;fields=f;break;}
  }
  var out=[],lastSite='',currentSection='';
  var start=headerIdx>=0?headerIdx+1:0;
  for(var r=start;r<rows.length;r++){
    var row=rows[r],e={site:'',section:'',deviceType:'',deviceName:'',ip:'',username:'',password:'',notes:'',gateway:'',subnet:'',port:''};
    if(fields){fields.forEach(function(fld,idx){if(fld&&e[fld]==='')e[fld]=cleanValue(row[idx]).trim();});}
    else{var pos=['site','deviceType','ip','username','password','notes'];pos.forEach(function(fld,idx){e[fld]=cleanValue(row[idx]).trim();});}
    var known2=row.map(headerField).filter(Boolean);
    if(known2.length>=3&&(known2.indexOf('username')>=0||known2.indexOf('password')>=0))continue;
    var nonEmpty=row.filter(function(c){return cleanValue(c).trim()!=='';}).length;
    if(!e.username&&!e.password&&!e.ip&&!e.deviceType&&nonEmpty<=2&&(e.section||e.site)){
      currentSection=e.section||e.site;continue;
    }
    if(!e.site&&lastSite)e.site=lastSite;
    if(e.site)lastSite=e.site;
    if(!e.section&&currentSection)e.section=currentSection;
    if(!e.site&&e.section)e.site=e.section;
    if(!e.username&&!e.password&&!e.ip)continue; if(/example/i.test(e.site)||e.password==='****')continue;
    if(!e.site)e.site=cleanValue(sheetName)||'Imported';
    var notes=e.notes;
    if(e.section&&notes.indexOf(e.section)<0)notes=e.section+(notes?' · '+notes:'');
    out.push({site:e.site,location:e.section,deviceType:e.deviceType,deviceName:e.deviceName,ip:e.ip,username:e.username,password:e.password,passwords:splitPasswords(e.password),notes:notes,gateway:e.gateway,subnet:e.subnet,port:e.port,source:cleanValue(sheetName)});
  }
  return dedupeEntries(out);
}'''
IMPORTJS = '''var nativeImport={name:'',mime:'',size:0,chunks:[],total:0,mode:'import'};
function showChosenFile(name){var n=el('nvImportName');if(n)n.textContent=name?('Selected file: '+name):'No file chosen';}
function pickFile(){
  if(window.Android&&typeof Android.pickVaultFile==='function'){
    status('Opening file picker…',true);
    try{Android.pickVaultFile('import');return;}catch(e){status('File picker failed: '+e.message,false);return;}
  }
  var inp=el('nvImportFile');if(inp)inp.click();
}
function base64ToBytes(b64){
  var bin=atob(b64),bytes=new Uint8Array(bin.length);
  for(var i=0;i<bin.length;i++)bytes[i]=bin.charCodeAt(i);
  return bytes;
}
function importBytes(name,bytes){
  showChosenFile(name);
  if(bytes&&bytes.length>15*1024*1024){status('File is too large (max 15 MB): '+name,false);return Promise.resolve([]);}
  status('Selected file: '+name+' — reading…',true);
  var buf=bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength);
  var lower=name.toLowerCase();var job=(lower.endsWith('.xlsx')||lower.endsWith('.xlsm'))?parseXlsx(buf):(isZipBuffer(buf)?parseZipImport(buf):Promise.resolve(parseImport(decodeUtf8(bytes),name)));return job.then(function(entries){
    if(!entries||!entries.length){status('No entries found in '+name+'. Check the file has Site / Username / Password columns.',false);return entries;}
    showPreview(entries,name);
    status('Selected file: '+name+' — '+entries.length+' entries found. Review and save.',true);
    return entries;
  }).catch(function(e){status('Import failed for '+name+': '+(e&&e.message?e.message:e),false);return [];});
}
function nativeFileStart(name,mime,size,totalChunks,mode){
  nativeImport={name:name||'selected file',mime:mime||'',size:size||0,chunks:[],total:totalChunks||0,mode:mode||'import'};
  showChosenFile(nativeImport.name);
  status('Selected file: '+nativeImport.name+' — receiving…',true);
}
function nativeFileChunk(index,data){nativeImport.chunks[index]=data;}
function nativeFileDone(){
  try{
    var bytes=base64ToBytes(nativeImport.chunks.join(''));
    return importBytes(nativeImport.name,bytes);
  }catch(e){status('Could not read selected file: '+e.message,false);return Promise.resolve([]);}
}
function nativeFileError(msg){status(msg||'No file was selected.',false);}
function importFile(input){
  var file=input&&input.files&&input.files[0];
  if(!file){showChosenFile('');status('No file was selected.',false);return;}
  showChosenFile(file.name);
  status('Selected file: '+file.name+' — reading…',true);
  readFileBuffer(file).then(function(buf){return importBytes(file.name,new Uint8Array(buf));})
    .catch(function(e){status('Import failed: '+(e&&e.message?e.message:e),false);});
}'''

def patch_vault():
    p='site_vault.js'; t=read(p)
    t=t.replace('1.5.12.6','1.5.12.7')
    if 'function maskPass' not in t:
        t=sub(t,r'var api\s*=\s*\{',MASKPASS+'var api = {','maskPass insert')
    t=sub(t,r'(var api\s*=\s*\{)',r'\1maskPass:maskPass,headerField:headerField,rowsToEntries:rowsToEntries,','api exports') if 'maskPass:maskPass' not in t else t
    t=replace_func(t,'function headerField',HEADERFIELD,'headerField')
    t=replace_func(t,'function rowsToEntries',ROWSTO,'rowsToEntries')
    t=replace_func(t,'async function importFile',IMPORTJS,'importFile')
    # import button + chosen filename, hide native input (desktop pickFile clicks it)
    t=sub(t,r"</label><input id=\"nvImportFile\"[^>]*>",
      '</label><div class="nv-row"><button class="nv-btn" onclick="NetvoraVaultUI.pickFile()">Choose file</button><span class="nv-muted" id="nvImportName">No file chosen</span></div><input id="nvImportFile" type="file" accept=".zip,.txt,.csv,.xlsx,.xlsm" style="display:none" onchange="NetvoraVaultUI.importFile(this)">','import input')
    # remove Manual / Share / Common sections from template
    for a,b in [
      (r"'<div class=\"nv-card\"><h2>Common Username / Password</h2>'.*?.*?(?='<div class=\"nv-card\">)",''),
      (r"'<div class=\"nv-card\"><h2>Colleague Ko Share File Bhejein</h2>'.*?.*?(?='<div class=\"nv-card\">)",''),
      (r"'<div class=\"nv-card\"><h2[^>]*>Manual Entry Add[^<]*</h2>'.*?.*?(?='<div class=\"nv-card\">)",''),
    ]:
        t=sub(t,a,b,'remove section '+a[:40],flags=re.S)
    i=t.find('Share File Kholain');must(i>=0,'share open');a=t.rfind("'<div class=\"nv-card\">",0,i);b=t.find('function renderVault',i);must(a>=0 and b>a,'share bounds');t=t[:a]+"'';"+chr(10)+'  }'+chr(10)+'  '+t[b:]
    if False: t=sub(t,r"'<div class=\"nv-card\"><h2[^>]*>Share File Kholain[^<]*</h2>'.*?(?=\nfunction renderVault)","'';\n",'remove share open',flags=re.S)
    # entry row: drop share checkbox + manual edit button
    t=re.sub(r"'<label[^>]*><input type=\"checkbox\"[^>]*toggleShare[^>]*>.*?</label>' \+",'',t,flags=re.S)
    t=re.sub(r"'<button[^>]*editEntry[^>]*>.*?</button>' \+",'',t)
    t=t.replace('WhatsApp import, manual entry, share file','WhatsApp / Excel import')
    # UI exports
    if 'pickFile:pickFile' not in t:
        idx=t.rfind('importFile:importFile')
        if idx<0: idx=t.rfind('importFile')
        must(idx>=0,'ui export anchor')
        end=t.find(',',idx)
        t=t[:end+1]+'pickFile:pickFile,importBytes:importBytes,nativeFileStart:nativeFileStart,nativeFileChunk:nativeFileChunk,nativeFileDone:nativeFileDone,nativeFileError:nativeFileError,vaultHtml:vaultHtml,showPreview:showPreview,renderVault:renderVault,_state:state,'+t[end+1:]
    for bad in ['nvManualTitle">','Colleague Ko Share','Share File Kholain','Common Username']:
        must(bad not in t,'section still present '+bad)
    t=t.replace('function parseCsv(text)','function parseCsvOriginal(text)',1);t=t.replace('var api = {',PARSECSV+chr(10)+PARSECSV2+chr(10)+'var api = {',1);must('function maskPass' in t and 'maskPass(' in t,'maskPass defined+used')
    write(p,t)

# ---------------- Scanner + Home (3 embedded copies) ----------------
HIDEOLD='''function hideOld(){
  var ids=['sip','eip','scanTimeout','scanResults','scanStatus','scanBtn','scanStart','scanEnd'];
  ids.forEach(function(id){var n=$(id);if(n){n.style.display='none';}});
  document.querySelectorAll('button').forEach(function(b){
    if(b.closest&&b.closest('#nvScanner'))return;
    var oc=b.getAttribute('onclick')||'';
    if(oc.indexOf('doScan')>=0||oc.indexOf('scanRange')>=0)b.style.display='none';
  });
  document.querySelectorAll('h1,h2,h3,h4').forEach(function(h){
    if(h.closest&&h.closest('#nvScanner'))return;
    if((h.textContent||'').trim()==='IP Scanner'){
      var card=h.closest?h.closest('section,.card,.nv-card,div'):null;
      if(card&&!card.querySelector('#nvScanner'))card.style.display='none';
      h.style.display='none';
    }
  });
  ['sip','eip','scanStart','scanEnd'].forEach(function(id){
    var n=$(id);if(!n)return;
    var card=n.closest?n.closest('section,.card,.nv-card'):null;
    if(card&&!card.querySelector('#nvScanner'))card.style.display='none';
    var lab=n.closest?n.closest('label'):null;if(lab)lab.style.display='none';
  });
}'''
SEED='''function ipNumV2(ip){var p=String(ip||'').split('.');if(p.length!==4)return -1;return ((+p[0])*16777216+(+p[1])*65536+(+p[2])*256+(+p[3]))>>>0;}function seedSelfGateway(net,start,end){
  var out=[];if(!net)return out;
  function inRange(ip){var a=ipNumV2(ip),b=ipNumV2(start),c=ipNumV2(end);return a!==null&&b!==null&&c!==null&&a>=Math.min(b,c)&&a<=Math.max(b,c);}
  if(net.gateway&&inRange(net.gateway))out.push({ip:net.gateway,hostname:'Gateway',ports:[],mac:'',online:true,note:'Gateway'});
  if(net.ip&&net.ip!==net.gateway&&inRange(net.ip))out.push({ip:net.ip,hostname:'This device',ports:[],mac:'',online:true,note:'This device'});
  return out;
}
function scanPayloadDevices(payload){
  if(!payload)return [];
  var list=Array.isArray(payload)?payload:(payload.devices||payload.results||[]);
  return list.map(function(d){return {ip:d.ip||d.address||'',hostname:d.hostname||d.name||'',ports:d.ports||[],mac:d.mac||'',online:d.online!==false,note:d.note||''};}).filter(function(d){return d.ip;});
}
'''
RUNSCAN='''function runScan(){
  var start=($('nvStart')||{}).value||'',end=($('nvEnd')||{}).value||'';
  if(!start||!end){msg('Set Start and End IP first (tap Auto-detect).');return;}
  if($('sip'))$('sip').value=start;if($('eip'))$('eip').value=end;if($('scanStart'))$('scanStart').value=start;if($('scanEnd'))$('scanEnd').value=end;
  state.scanning=true;state.devices=seedSelfGateway(state.nets&&state.nets[0],start,end);
  state.free=[];renderTable();
  msg('Scanning '+start+' - '+end+' …');
  var settled=false;
  function finish(found,note){
    if(settled)return;settled=true;
    var online=state.devices.filter(function(d){return d.online!==false;}).length;
    msg(note||('Scan complete: '+online+' device(s) online.'));
    renderTable();syncGlobals();
  }
  window.__nvScanFinish=finish;window.scanDone=function(found,total){state.scanning=false;var b=$('nvScanBtn');if(b)b.disabled=false;if(window.__nvScanWatchdog)clearTimeout(window.__nvScanWatchdog);finish(found);};
  var watchdog=setTimeout(function(){
    if(!settled)finish(0,'Scan timed out with no result from the scanner service. Check Wi-Fi connection and try again.');
  },120000);
  window.__nvScanWatchdog=watchdog;
  fetch('/api/discover').then(function(r){return r.json();}).then(function(j){
    setDevices(scanPayloadDevices(j),true);renderTable();
  }).catch(function(){});
  if(window.Android&&typeof Android.scanRange==='function'){
    try{Android.scanRange(start, end, 350);}
    catch(e){clearTimeout(watchdog);finish(0,'Native scanner failed to start: '+e.message);}
    return;
  }
  fetch('/api/scan',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({start:start,end:end})})
    .then(function(r){if(!r.ok)throw new Error('HTTP '+r.status);return r.json();})
    .then(function(j){
      clearTimeout(watchdog);
      setDevices(scanPayloadDevices(j),true);
      if(j&&Array.isArray(j.free))state.free=j.free;
      finish(state.devices.length);
    })
    .catch(function(e){clearTimeout(watchdog);finish(0,'Desktop scan failed: '+e.message);});
}'''
HOME='''function buildHomeTiles(){
  if(document.getElementById('nvHome'))return;
  var home=document.getElementById('page-home')||document.getElementById('page-dashboard')||document.getElementById('home');
  if(!home)return;
  var groups=[
    ['Device',[['IP Scanner',['scanner'],'#0b7a55','M12 3v3M12 18v3M3 12h3M18 12h3M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6z'],['SADP / ONVIF',['sadp','onvif','discover'],'#2563eb','M4 8h16v9H4zM12 10a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5z'],['Saved Devices',['devices','saved'],'#7c3aed','M5 4h14v16H5zM8 8h8M8 12h8M8 16h5'],['Batch IP Plan',['batch','ipplan','plan'],'#db2777','M4 5h16M4 12h16M4 19h16M8 3v4M16 10v4M11 17v4']]],
    ['Site',[['Site Vault',['vault'],'#b45309','M6 11V8a6 6 0 1 1 12 0v3M5 11h14v10H5zM12 15v3'],['Site Memory',['memory','sites'],'#0891b2','M6 3h13v18H6zM9 7h7M9 11h7'],['NVR Camera Passwords',['passwords','nvr','cameras'],'#dc2626','M14 10a4 4 0 1 0-4 4l-6 6v3h3v-3h3v-3l2-2'],['Device Reset',['reset'],'#475569','M4 12a8 8 0 1 1 3 6M4 20v-5h5']]],
    ['Tools',[['Calculator',['calculator','calc','tools'],'#0f766e','M6 3h12v18H6zM9 7h6M9 12h.01M12 12h.01M15 12h.01M9 16h.01M12 16h.01M15 16h.01'],['Ping / Traceroute',['ping','traceroute','tools'],'#4f46e5','M3 12h4l2-6 4 12 2-6h6'],['Wake-on-LAN',['wol','wake','tools'],'#ea580c','M12 3v8M6 6a8 8 0 1 0 12 0'],['Check Update',['update'],'#15803d','M12 4v11M7 11l5 5 5-5M5 21h14']]]
  ];
  var html='<style>#nvHome{max-width:980px;margin:0 auto;padding:6px 2px 18px}.nv-home-group{background:#fff;border:1px solid #e5e9f0;border-radius:16px;padding:14px 12px 8px;margin:0 0 14px;box-shadow:0 1px 4px rgba(15,23,42,.05)}.nv-home-group h3{margin:0 0 12px 4px;font-size:15px;color:#17233b}.nv-home-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:8px}.nv-home-tile{border:0;background:none;cursor:pointer;display:flex;flex-direction:column;align-items:center;gap:7px;padding:8px 2px;border-radius:12px;font:inherit}.nv-home-tile:active{background:#eef4ff}.nv-home-ic{width:52px;height:52px;border-radius:15px;display:flex;align-items:center;justify-content:center}.nv-home-ic svg{width:27px;height:27px;fill:none;stroke:#fff;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}.nv-home-lb{font-size:11.5px;line-height:1.25;color:#26324a;text-align:center}</style>';
  groups.forEach(function(g){
    var tiles='';
    g[1].forEach(function(tile){
      var target=null;
      tile[1].forEach(function(c){if(!target&&document.getElementById('page-'+c))target=c;});
      if(tile[0]==='Check Update'&&typeof window.checkUpdate==='function')target='__update';
      if(!target)return;
      var act=target==='__update'?'checkUpdate()':"go('"+target+"')";
      tiles+='<button class="nv-home-tile" onclick="'+act+'"><span class="nv-home-ic" style="background:'+tile[2]+'"><svg viewBox="0 0 24 24"><path d="'+tile[3]+'"/></svg></span><span class="nv-home-lb">'+tile[0]+'</span></button>';
    });
    if(tiles)html+='<div class="nv-home-group"><h3>'+g[0]+'</h3><div class="nv-home-grid">'+tiles+'</div></div>';
  });
  if(html.indexOf('nv-home-tile')<0)return;
  var wrap=document.createElement('div');wrap.id='nvHome';wrap.innerHTML=html;
  home.insertBefore(wrap,home.firstChild);
  home.querySelectorAll('.tiles,.tile-grid,.hero').forEach(function(n){if(!n.closest('#nvHome'))n.style.display='none';});
}
'''

def patch_scanner(path, escape=False):
    t=read(path)
    def E(s): return s.replace('\\','\\\\') if escape else s
    if 'function seedSelfGateway' not in t:
        t=sub(t,r'var api\s*=\s*\{',E(SEED)+'var api = {',path+' seed insert')
        t=sub(t,r'(networkRange\s*:\s*networkRange)',r'\1,seedSelfGateway:seedSelfGateway,scanPayloadDevices:scanPayloadDevices',path+' api export')
    t=replace_func(t,'function hideOld',E(HIDEOLD),path+' hideOld')
    t=t.replace('async function runScan','function runScan');t=replace_func(t,'function runScan',E(RUNSCAN),path+' runScan')
    if 'function buildHomeTiles' not in t:
        t=sub(t,r'function init\s*\(',E(HOME)+'function init(',path+' home insert')
        t=sub(t,r'hideOld\(\);','hideOld();buildHomeTiles();',path+' home call')
    if 'window.scanProgress' not in t:
        t=sub(t,r'(window\.scanDone\s*=\s*function)',
          E("window.scanProgress=function(done,total,found){msg('Scanning… '+done+'/'+total+' checked, '+found+' found');};\n  window.scanError=function(m){if(window.__nvScanWatchdog)clearTimeout(window.__nvScanWatchdog);msg('Scan failed: '+m);};\n  ")+r'\1',path+' scan callbacks')
    _unused=(r"window\.scanDone\s*=\s*function\(\)\{.*?\};",E("window.scanDone=function(found,total){if(window.__nvScanWatchdog)clearTimeout(window.__nvScanWatchdog);renderTable();syncGlobals();if(window.__nvScanFinish)window.__nvScanFinish(found);else msg('Scan complete.');};")) if False else t
    t=t.replace('1.5.12.6','1.5.12.7')
    must('Android.scanRange(start, end, 350)' in t,path+' scanRange args')
    write(path,t)

# ---------------- Android ----------------
JAVA_HELPERS='''    private void evalJs(String script) {
        runOnUiThread(() -> { try { web.evaluateJavascript(script, null); } catch (Exception ignored) {} });
    }
    private String jsQuote(String s) { return org.json.JSONObject.quote(s == null ? "" : s); }
    private void readVaultFile(android.net.Uri uri, String mode) {
        new Thread(() -> {
            String name = "selected file"; long size = -1;
            try {
                try (android.database.Cursor c = getContentResolver().query(uri, null, null, null, null)) {
                    if (c != null && c.moveToFirst()) {
                        int ni = c.getColumnIndex(android.provider.OpenableColumns.DISPLAY_NAME);
                        int si = c.getColumnIndex(android.provider.OpenableColumns.SIZE);
                        if (ni >= 0 && !c.isNull(ni)) name = c.getString(ni);
                        if (si >= 0 && !c.isNull(si)) size = c.getLong(si);
                    }
                }
                if (name == null || name.isEmpty()) {
                    String seg = uri.getLastPathSegment();
                    name = seg == null ? "selected file" : seg.substring(seg.lastIndexOf('/') + 1);
                }
                final long MAX = 15L * 1024 * 1024;
                if (size > MAX) {
                    evalJs("NetvoraVaultUI.nativeFileError(" + jsQuote("File is too large (max 15 MB): " + name) + ")");
                    return;
                }
                java.io.ByteArrayOutputStream out = new java.io.ByteArrayOutputStream();
                try (java.io.InputStream in = getContentResolver().openInputStream(uri)) {
                    if (in == null) throw new java.io.IOException("Could not open file");
                    byte[] buf = new byte[8192]; int n;
                    while ((n = in.read(buf)) > 0) {
                        out.write(buf, 0, n);
                        if (out.size() > MAX) {
                            evalJs("NetvoraVaultUI.nativeFileError(" + jsQuote("File is too large (max 15 MB): " + name) + ")");
                            return;
                        }
                    }
                }
                byte[] data = out.toByteArray();
                String mime = getContentResolver().getType(uri);
                int chunk = 128 * 1024;
                int total = Math.max(1, (data.length + chunk - 1) / chunk);
                evalJs("NetvoraVaultUI.nativeFileStart(" + jsQuote(name) + "," + jsQuote(mime) + "," + data.length + "," + total + "," + jsQuote(mode) + ")");
                for (int i = 0; i < total; i++) {
                    int from = i * chunk, len = Math.min(chunk, data.length - from);
                    String b64 = len <= 0 ? "" : android.util.Base64.encodeToString(data, from, len, android.util.Base64.NO_WRAP);
                    evalJs("NetvoraVaultUI.nativeFileChunk(" + i + "," + jsQuote(b64) + ")");
                }
                evalJs("NetvoraVaultUI.nativeFileDone()");
            } catch (Exception e) {
                evalJs("NetvoraVaultUI.nativeFileError(" + jsQuote("Could not read selected file: " + e.getMessage()) + ")");
            }
        }).start();
    }
'''
CHOOSER='''public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, WebChromeClient.FileChooserParams params) {
            if (filePathCallback != null) filePathCallback.onReceiveValue(null);
            filePathCallback = callback;
            Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
            intent.addCategory(Intent.CATEGORY_OPENABLE); intent.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, false);
            intent.setType("*/*");
            String[] types = params != null ? params.getAcceptTypes() : null;
            java.util.ArrayList<String> mimes = new java.util.ArrayList<>();
            if (types != null) for (String ty : types) {
                if (ty == null || ty.trim().isEmpty()) continue;
                String x = ty.trim().toLowerCase(java.util.Locale.US);
                if (x.equals(".zip")) mimes.add("application/zip");
                else if (x.equals(".txt")) mimes.add("text/plain");
                else if (x.equals(".csv")) { mimes.add("text/csv"); mimes.add("text/comma-separated-values"); }
                else if (x.equals(".xlsx") || x.equals(".xlsm")) mimes.add("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet");
                else if (x.contains("/")) mimes.add(x);
            }
            if (!mimes.isEmpty()) { mimes.add("application/octet-stream"); intent.putExtra(Intent.EXTRA_MIME_TYPES, mimes.toArray(new String[0])); }
            try { startActivityForResult(intent, REQUEST_CHOOSER_CHOOSER); }
            catch (Exception e) { filePathCallback = null; callback.onReceiveValue(null); }
            return true;
        }'''
ACTRESULT='''protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == VAULT_FILE_REQUEST) {
            Uri uri = null;
            if (resultCode == RESULT_OK && data != null) {
                uri = data.getData();
                if (uri == null && data.getClipData() != null && data.getClipData().getItemCount() > 0)
                    uri = data.getClipData().getItemAt(0).getUri();
            }
            if (uri != null) readVaultFile(uri, vaultFileMode);
            else evalJs("NetvoraVaultUI.nativeFileError('No file was selected.')");
            return;
        }
        if (requestCode == REQUEST_SAVE_FILE) { if (resultCode == RESULT_OK && data != null && data.getData() != null && pendingSaveContent != null) { try (java.io.OutputStream os = getContentResolver().openOutputStream(data.getData())) { if (os != null) os.write(pendingSaveContent.getBytes(java.nio.charset.StandardCharsets.UTF_8)); } catch (Exception ignored) {} } pendingSaveContent = null; return; } if (requestCode != REQUEST_CHOOSER_CHOOSER || filePathCallback == null) return;
        if (requestCode != REQUEST_CHOOSER_CHOOSER || filePathCallback == null) return; Uri[] results = null;
        if (resultCode == RESULT_OK && data != null) {
            if (data.getClipData() != null && data.getClipData().getItemCount() > 0) {
                results = new Uri[data.getClipData().getItemCount()];
                for (int i = 0; i < results.length; i++) results[i] = data.getClipData().getItemAt(i).getUri();
            } else if (data.getData() != null) {
                results = new Uri[]{data.getData()};
            }
        }
        filePathCallback.onReceiveValue(results);
        filePathCallback = null;
    }'''
SCANJAVA='''private void scanRange(String start, String end, int timeoutMs) {
        final int timeout = Math.max(150, Math.min(800, timeoutMs <= 0 ? 350 : timeoutMs));
        new Thread(() -> {
            try {
                long a = ipToLongV2(start), b = ipToLongV2(end);
                if (a < 0 || b < 0) { evalJs("window.scanError&&scanError('Invalid Start/End IP')"); return; }
                if (a > b) { long t = a; a = b; b = t; }
                long count = b - a + 1;
                if (count > 1024) { evalJs("window.scanError&&scanError('Range too large (max 1024 addresses)')"); return; }
                String selfIp = "", gateway = "";
                try {
                    android.net.wifi.WifiManager wm = (android.net.wifi.WifiManager) getApplicationContext().getSystemService(WIFI_SERVICE);
                    if (wm != null) {
                        android.net.DhcpInfo d = wm.getDhcpInfo();
                        if (d != null) { selfIp = intToIpV2(d.ipAddress); gateway = intToIpV2(d.gateway); }
                    }
                } catch (Exception ignored) {}
                java.util.Map<String,String> arp = readArpV2();
                java.util.concurrent.ExecutorService pool = java.util.concurrent.Executors.newFixedThreadPool(48);
                java.util.concurrent.atomic.AtomicInteger done = new java.util.concurrent.atomic.AtomicInteger();
                java.util.concurrent.atomic.AtomicInteger found = new java.util.concurrent.atomic.AtomicInteger();
                java.util.List<java.util.concurrent.Future<?>> futures = new java.util.ArrayList<>();
                final long fa = a, fb = b; final String fSelf = selfIp, fGw = gateway;
                for (long ipNum = fa; ipNum <= fb; ipNum++) {
                    final String ip = longToIpV2(ipNum);
                    futures.add(pool.submit(() -> {
                        java.util.List<Integer> open = new java.util.ArrayList<>();
                        boolean alive = ip.equals(fSelf) || ip.equals(fGw) || arp.containsKey(ip);
                        if (probeHostV2(ip, timeout, open)) alive = true;
                        if (alive) {
                            found.incrementAndGet();
                            StringBuilder ports = new StringBuilder();
                            for (int i = 0; i < open.size(); i++) { if (i > 0) ports.append(','); ports.append(open.get(i)); }
                            String host = ip.equals(fGw) ? "Gateway" : (ip.equals(fSelf) ? "This device" : "");
                            if (host.isEmpty()) { try { host = java.net.InetAddress.getByName(ip).getCanonicalHostName(); if (host.equals(ip)) host = ""; } catch (Exception ignored) {} }
                            evalJs("window.addScanResult&&addScanResult(" + jsQuote(ip) + "," + jsQuote(ports.toString()) + "," + jsQuote(host) + "," + jsQuote(arp.getOrDefault(ip, "")) + ")");
                        }
                        int d = done.incrementAndGet();
                        if (d % 8 == 0 || d == (int) count)
                            evalJs("window.scanProgress&&scanProgress(" + d + "," + count + "," + found.get() + ")");
                    }));
                }
                for (java.util.concurrent.Future<?> f : futures) { try { f.get(); } catch (Exception ignored) {} }
                pool.shutdown();
                evalJs("window.scanDone&&scanDone(" + found.get() + "," + count + ")");
            } catch (Exception e) {
                evalJs("window.scanError&&scanError(" + jsQuote("Scanner service failed: " + e.getMessage()) + ")");
            }
        }).start();
    }
    private boolean probeHostV2(String ip, int timeout, java.util.List<Integer> open) {
        boolean alive = false;
        try { if (java.net.InetAddress.getByName(ip).isReachable(timeout)) alive = true; } catch (Exception ignored) {}
        int[] ports = {80,443,554,8000,8080,8443,37777,34567,23,22,21,3389,5900,1883,502,161};
        for (int port : ports) {
            try (java.net.Socket s = new java.net.Socket()) {
                s.connect(new java.net.InetSocketAddress(ip, port), timeout);
                open.add(port); alive = true;
            } catch (java.net.ConnectException refused) {
                alive = true;
            } catch (Exception ignored) {}
        }
        return alive;
    }
    private long ipToLongV2(String ip) {
        try { String[] p = ip.trim().split("\\\\."); if (p.length != 4) return -1;
            long v = 0; for (String x : p) { int n = Integer.parseInt(x); if (n < 0 || n > 255) return -1; v = (v << 8) | n; } return v;
        } catch (Exception e) { return -1; }
    }
    private String longToIpV2(long v) { return ((v >> 24) & 255) + "." + ((v >> 16) & 255) + "." + ((v >> 8) & 255) + "." + (v & 255); }
    private String intToIpV2(int v) { return (v & 255) + "." + ((v >> 8) & 255) + "." + ((v >> 16) & 255) + "." + ((v >> 24) & 255); }
    private java.util.Map<String,String> readArpV2() {
        java.util.Map<String,String> map = new java.util.HashMap<>();
        try (java.io.BufferedReader br = new java.io.BufferedReader(new java.io.FileReader("/proc/net/arp"))) {
            String line; br.readLine();
            while ((line = br.readLine()) != null) {
                String[] p = line.trim().split("\\\\s+");
                if (p.length >= 4 && p[3].contains(":") && !p[3].equals("00:00:00:00:00:00")) map.put(p[0], p[3]);
            }
        } catch (Exception ignored) {}
        return map;
    }'''

def patch_android():
    p='android/app/src/main/java/com/netvora/app/MainActivity.java'; t=read(p)
    if 'VAULT_FILE_REQUEST' not in t:
        t=sub(t,r'(REQUEST_CHOOSER_CHOOSER\s*=\s*\d+\s*;)',r'\1\n    private static final int VAULT_FILE_REQUEST = 1002;\n    private String vaultFileMode = "import";','vault request const')
    if 'void pickVaultFile' not in t:
        bridge='''@JavascriptInterface public void pickVaultFile(String mode) {
            vaultFileMode = mode == null ? "import" : mode;
            runOnUiThread(() -> {
                Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
                intent.addCategory(Intent.CATEGORY_OPENABLE); intent.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, false);
                intent.setType("*/*");
                intent.putExtra(Intent.EXTRA_MIME_TYPES, new String[]{"application/zip","text/plain","text/csv","text/comma-separated-values","application/vnd.openxmlformats-officedocument.spreadsheetml.sheet","application/octet-stream","*/*"});
                try { startActivityForResult(intent, VAULT_FILE_REQUEST); }
                catch (Exception e) { evalJs("NetvoraVaultUI.nativeFileError(" + jsQuote("Could not open file picker: " + e.getMessage()) + ")"); }
            });
        }
        @JavascriptInterface public void scanRange(String start, String end) { scanRange(start, end, 350); }
        '''
        t=sub(t,r'(@JavascriptInterface\s+public void scanRange\s*\(String)',bridge+r'\1','bridge pickVaultFile')
    if 'readVaultFile' not in t:
        t=sub(t,r'(protected void onActivityResult)',JAVA_HELPERS+r'    \1','java helpers')
    t=replace_func(t,'public boolean onShowFileChooser',CHOOSER,'onShowFileChooser')
    t=replace_func(t,'protected void onActivityResult',ACTRESULT,'onActivityResult')
    # replace private scanRange implementation (not bridge overloads)
    m=re.search(r'private void scanRange\s*\([^)]*int[^)]*\)',t)
    must(m,'private scanRange')
    t=replace_func(t,t[m.start():m.end()],SCANJAVA,'scanRange java')
    write(p,t)

# ---------------- Tests append ----------------
VAULT_TESTS='''
// v1.5.12.7 regressions
test('maskPass is defined and masks', () => {
  assert.equal(typeof vault.maskPass, 'function');
  assert.ok(vault.maskPass('secret123').includes('•'));
  assert.ok(!vault.maskPass('secret123').includes('secret'));
  assert.equal(vault.maskPass(''), '—');
});
test('headerField maps user Excel columns', () => {
  assert.equal(vault.headerField('S.No'), '');
  assert.equal(vault.headerField('Section'), 'section');
  assert.equal(vault.headerField('Site / Location Name'), 'site');
  assert.equal(vault.headerField('System / Device'), 'deviceType');
  assert.equal(vault.headerField('Username'), 'username');
  assert.equal(vault.headerField('Password(s)'), 'password');
  assert.equal(vault.headerField('Extra Notes / IDF / IP'), 'notes');
});
test('rowsToEntries finds header after title rows and skips section rows', () => {
  const rows = [
    ['ABC Company - Site Password List'],
    ['Confidential - do not share'],
    [''],
    ['S.No','Section','Site / Location Name','System / Device','Username','Password(s)','Extra Notes / IDF / IP'],
    ['','Main Building','','','','',''],
    ['1','Main Building','Gate 1','NVR','admin','FakePass1','IDF-2 192.168.1.10'],
    ['2','Main Building','Gate 1','Camera','operator','FakePass2',''],
    ['','Annex','','','','',''],
    ['3','Annex','Office','Access Control','zkadmin','FakePass3','Panel near door'],
  ];
  const entries = vault.rowsToEntries(rows, 'Sheet1');
  assert.equal(entries.length, 3);
  assert.equal(entries[0].site, 'Gate 1');
  assert.equal(entries[0].username, 'admin');
  assert.equal(entries[0].password, 'FakePass1');
  assert.ok(entries[0].notes.includes('Main Building'));
  assert.equal(entries[2].site, 'Office');
});
test('vault page renders entries and masked preview without ReferenceError', async () => {
  const els = {};
  const mk = () => ({ style:{}, innerHTML:'', textContent:'', value:'', classList:{add(){},remove(){}}, appendChild(){}, querySelectorAll:()=>[], querySelector:()=>null });
  global.document = { readyState:'complete', body:mk(), head:mk(), createElement:mk,
    getElementById:(id)=>els[id]||(els[id]=mk()), querySelector:()=>null, querySelectorAll:()=>[] };
  global.window = global;
  global.localStorage = { _:{}, getItem(k){return this._[k]||null;}, setItem(k,v){this._[k]=v;}, removeItem(k){delete this._[k];} };
  delete require.cache[require.resolve('../site_vault.js')];
  require('../site_vault.js');
  const ui = global.NetvoraVaultUI;
  assert.ok(ui, 'NetvoraVaultUI exported');
  const html = ui.vaultHtml();
  for (const gone of ['Manual Entry Add','Colleague Ko Share','Share File Kholain','Common Username']) assert.ok(!html.includes(gone), gone+' removed');
  assert.ok(html.includes('nvImportName'));
  ui._state.pin = '1234';
  ui._state.entries = [{id:'1',site:'Gate 1',deviceType:'NVR',username:'admin',password:'FakePass1',ip:'192.168.1.10',notes:''}];
  ui.renderVault();
  assert.ok(els.nvEntries.innerHTML.includes('Gate 1'));
  assert.ok(!els.nvEntries.innerHTML.includes('FakePass1'));
  ui.showPreview(ui._state.entries, 'test.xlsx');
  assert.ok(els.nvPreview.innerHTML.includes('•'));
  assert.ok(!els.nvPreview.innerHTML.includes('FakePass1'));
  // simulated native bridge file delivery (CSV, chunked base64)
  const csv = 'Title row\\nS.No,Section,Site / Location Name,System / Device,Username,Password(s),Extra Notes / IDF / IP\\n1,Main,Gate 2,NVR,admin,FakePass9,note\\n';
  const b64 = Buffer.from(csv).toString('base64');
  ui.nativeFileStart('sites.csv','text/csv',csv.length,2,'import');
  ui.nativeFileChunk(0, b64.slice(0, 40));
  ui.nativeFileChunk(1, b64.slice(40));
  await ui.nativeFileDone();
  assert.ok(els.nvImportName.textContent.includes('sites.csv'));
  assert.equal(ui._state.preview.length, 1);
  assert.equal(ui._state.preview[0].site, 'Gate 2');
  delete global.document; delete global.localStorage;
});
'''
SCANNER_TESTS='''const test=require('node:test');
// v1.5.12.7 regressions
test('seedSelfGateway always shows gateway and own device', () => {
  const seed = scanner.seedSelfGateway({ip:'192.168.0.126',gateway:'192.168.0.1'},'192.168.0.1','192.168.0.254');
  assert.deepEqual(seed.map(d=>d.ip), ['192.168.0.1','192.168.0.126']);
});
test('scanPayloadDevices normalizes native and desktop payloads', () => {
  const a = scanner.scanPayloadDevices({devices:[{ip:'192.168.0.1',ports:[80],hostname:'Gateway'}]});
  assert.equal(a[0].ip,'192.168.0.1');
  const b = scanner.scanPayloadDevices([{address:'192.168.0.50',name:'Cam'}]);
  assert.equal(b[0].ip,'192.168.0.50'); assert.equal(b[0].hostname,'Cam');
  assert.deepEqual(scanner.scanPayloadDevices(null), []);
});
'''

def append_tests():
    p='tests/site_vault.test.js'; t=read(p); t=t.replace(r'accept=".netvora,.zip,.txt,.csv',r'accept=".zip,.txt,.csv')
    if 'maskPass is defined' not in t: write(p,t+VAULT_TESTS)
    p='tests/scanner_table.test.js'; t=read(p)
    # find the module variable name used for scanner_table
    m=re.search(r"const\s+(\w+)\s*=\s*require\(['\"]\.\./scanner_table",t)
    name=m.group(1) if m else 'scanner'
    if 'seedSelfGateway always' not in t: write(p,t+SCANNER_TESTS.replace('scanner.',name+'.'))

def bump_versions():
    for p in ['version.json','app.py','net_tools.py','android/app/build.gradle','README.md','tests/check_embedded_vault.py','tests/check_navigation.py','android/app/src/main/java/com/netvora/app/MainActivity.java','android/app/src/main/java/com/netvora/app/ExtraFeatures.java']:
        try: t=read(p)
        except Exception: continue
        n=t.replace('1.5.12.6','1.5.12.7')
        n=re.sub(r'(versionCode\s+)268\b',r'\g<1>269',n)
        n=re.sub(r'("version_code"\s*:\s*)268\b',r'\g<1>269',n)
        n=re.sub(r'("code"\s*:\s*)268\b',r'\g<1>269',n)
        if n!=t: write(p,n)
    v=read('version.json')
    must('1.5.12.7' in v and '269' in v,'version.json bump')
    g=read('android/app/build.gradle')
    must('269' in g and '1.5.12.7' in g,'gradle bump')

patch_vault()
patch_scanner('scanner_table.js')
patch_scanner('net_tools.py',escape=True)
patch_scanner('android/app/src/main/java/com/netvora/app/ExtraFeatures.java',escape=True)
patch_android()
append_tests()
bump_versions()
print('ALL PATCHES OK')
