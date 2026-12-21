package com.netvora.app;

/**
 * NVR Compare script (v1.5.12.35), kept in its own class so no single
 * Java string constant exceeds the 64 KB class-file limit.
 * Same script as nvr_compare.js / desktop net_tools.py.
 * Java text block: JS backslash escapes are doubled in this file.
 */
public final class NvrCompareFeatures {
    private NvrCompareFeatures() {
    }

    public static String js() { return js1() + js2() + js3() + js4() + js5(); }
    private static String js1() {
        return """
/* AinV Solution NVR Compare v1.5.12.52 (original code).
   Import an NVR camera list (Excel .xlsx sheets "NVR 1".."NVR 5" with
   columns No | Status | IP | Name | Model | Serial Number, or CSV / pasted
   rows), keep it only on this device (localStorage), and compare it with
   the latest network scan (serial first, MAC fallback, IP only when no
   serial/MAC identity is available on one side).
   Categories: Matched Online, IP Changed, On Network Not in NVR,
   In NVR Not on Network, Duplicate (same SERIAL in 2+ NVR/channel only); Same IP = same IP but
   serial different/blank, not a confirmed duplicate. Before a scan, Live/Offline
   comes from the Excel Status and scan categories stay empty.
   Nothing is uploaded; the Excel file is parsed in the browser/app. */
(function(){
'use strict';
function s(v){return v==null?'':String(v).trim();}
function esc(v){return s(v).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');}
function cleanCamName(v){var n=s(v).replace(/\\s*[\\(\\[-]?\\s*copy\\s*[\\)\\]]?\\s*$/i,'').trim();return n||s(v);}
function recorderCode(nvr,channel){
  var rn=s(nvr).match(/(\\d+)\\s*$/),cn=s(channel).match(/(\\d+)\\s*$/);
  var r=rn?'R'+parseInt(rn[1],10):'';
  var c=cn?'C'+parseInt(cn[1],10):'';
  return (r+(r&&c?' ':'')+c);
}
function cameraTitle(nvr,channel,name){
  var code=recorderCode(nvr,channel),nm=cleanCamName(name);
  return (code?code+' ':'')+(nm||'Camera');
}
function normSerial(v){return s(v).toUpperCase().replace(/[^A-Z0-9]/g,'');}
function normMac(v){
  var h=s(v).toUpperCase().replace(/[^0-9A-F]/g,'');
  if(h.length!==12||/^0+$/.test(h))return '';
  return h.replace(/(..)(?=.)/g,'$1:');
}
function normIp(v){
  var m=s(v).match(/(\\d{1,3})\\.(\\d{1,3})\\.(\\d{1,3})\\.(\\d{1,3})/);
  if(!m)return '';
  for(var i=1;i<=4;i++)if(Number(m[i])>255)return '';
  return m[1]+'.'+m[2]+'.'+m[3]+'.'+m[4];
}
var CATEGORIES=['Matched Online','IP Changed','On Network Not in NVR','In NVR Not on Network','Duplicate','Same IP'];
function normStatus(v){var x=s(v).toLowerCase();if(/empty|free|unadded|not added/.test(x))return 'Empty';if(/^(live|online|on|up|working)$/.test(x)||/online|live/.test(x)&&!/offline/.test(x))return 'Live';if(/offline|off|down|not working/.test(x))return 'Offline';return s(v);}

/* Channel layout: a channel number missing from the list (D34, then D36)
   is an EMPTY channel (nothing added), not offline. Capacity comes from
   collect data when known, else the next standard NVR size (32/48/64...)
   for D-numbered lists: 57 added on a 64ch NVR = 7 empty. */
function chanNum(v){var m=s(v).match(/(\\d+)\\s*$/);return m?parseInt(m[1],10):0;}
function channelLayout(channels,capacityHint){
  channels=channels||[];
  var byNum={},extras=[],maxNum=0,dStyle=false,added=0;
  channels.forEach(function(c){
    var n=chanNum(c.channel);
    if(/^d\\s*\\d+$/i.test(s(c.channel)))dStyle=true;
    var has=!!(s(c.ip)||s(c.name)||s(c.serial)||s(c.model)||/^(live|online|offline)$/i.test(s(c.status)));
    if(!n){if(has){extras.push(c);added++;}return;}
    if(n>maxNum)maxNum=n;
    if(has&&!byNum[n]){byNum[n]=c;added++;}
    else if(has){extras.push(c);added++;}
  });
  var cap=parseInt(capacityHint,10)||0;
  if(!cap&&channels.length>added)cap=channels.length; /* collect lists every channel */
  if(!cap){
    if(dStyle){var sizes=[4,8,16,32,48,64,128,256,512,1024];cap=sizes.filter(function(x){return x>=Math.max(maxNum,added);})[0]||maxNum;}
    else cap=maxNum;
  }
  if(cap<maxNum)cap=maxNum;
  var rows=[],live=0,offline=0;
  for(var i=1;i<=cap;i++){
    var c=byNum[i];
    if(!c){rows.push({channel:(dStyle?'D':'')+i,status:'Empty',ip:'',name:'',model:'',serial:'',empty:true});continue;}
    var st=/^(live|online)$/i.test(s(c.status))?'Live':(/offline/i.test(s(c.status))?'Offline':'Unknown');
    if(st==='Live')live++;else if(st==='Offline')offline++;
    rows.push({channel:c.channel,status:st,ip:c.ip||'',name:c.name||'',model:c.model||'',serial:c.serial||'',mac:c.mac||'',idf:c.idf||'',switchName:c.switchName||'',switchPort:c.switchPort||''});
  }
  extras.forEach(function(c){
    var st=/^(live|online)$/i.test(s(c.status))?'Live':(/offline/i.test(s(c.status))?'Offline':'Unknown');
    if(st==='Live')live++;else if(st==='Offline')offline++;
    rows.push({channel:c.channel,status:st,ip:c.ip||'',name:c.name||'',model:c.model||'',serial:c.serial||'',mac:c.mac||'',idf:c.idf||'',switchName:c.switchName||'',switchPort:c.switchPort||''});
  });
  return {capacity:cap,added:added,live:live,offline:offline,empty:cap-Object.keys(byNum).length,rows:rows};
}
function entriesLayout(entries){
  var groups={},order=[];
  (entries||[]).forEach(function(e){var n=s(e.nvr)||'NVR 1';if(!groups[n]){groups[n]=[];order.push(n);}groups[n].push(e);});
  var per={},tot={capacity:0,added:0,live:0,offline:0,empty:0};
  order.sort().forEach(function(n){
    var hint=0;groups[n].forEach(function(e){hint=Math.max(hint,parseInt(e.capacity,10)||0);});
    var L=channelLayout(groups[n],hint);per[n]=L;
    tot.capacity+=L.capacity;tot.added+=L.added;tot.live+=L.live;tot.offline+=L.offline;tot.empty+=L.empty;});
  return {perNvr:per,total:tot};
}


/* ---------------- import parsing (Excel rows / CSV / paste) ---------------- */
function headerField(cell){
  var h=s(cell).toLowerCase().replace(/[^a-z0-9]+/g,' ').trim();
  if(!h)return '';
  var map={'no':'channel','channel':'channel','ch':'channel','s no':'channel','sr no':'channel',
    'status':'status','state':'status','online':'status',
    'ip':'ip','ip address':'ip','camera ip':'ip','host':'ip',
    'name':'name','camera name':'name','device name':'name','camera':'name',
    'model':'model','device model':'model','type':'model',
    'serial number':'serial','serial':'serial','serial no':'serial','sn':'serial','s n':'serial',
    'mac':'mac','mac address':'mac','brand':'brand',
    'nvr':'nvr','nvr name':'nvr','recorder':'nvr','idf':'idf','idf name':'idf',
    'switch':'switchName','switch name':'switchName','switch port':'switchPort','port':'switchPort','port no':'switchPort','capacity':'capacity',
    'total channels':'capacity','channels':'capacity'};
  return map[h]||'';
}
function naClean(v){var x=s(v);return /^(n\\/?a|-|--|none|null)$/i.test(x)?'':x;}
function cleanEntry(e,fallbackNvr,idx){
  var out={nvr:s(e.nvr)||s(fallbackNvr)||'NVR 1',
    channel:s(e.channel)||String(idx+1),status:normStatus(e.status),ip:normIp(e.ip),
    name:naClean(e.name),model:naClean(e.model),serial:naClean(e.serial),mac:normMac(e.mac),brand:naClean(e.brand),
    idf:naClean(e.idf),switchName:naClean(e.switchName||e.switch),switchPort:naClean(e.switchPort||e.port),
    capacity:parseInt(e.capacity,10)||0};
  if(out.status==='Empty'&&chanNum(out.channel))return out;
  if(!out.ip&&!normSerial(out.serial)&&!out.mac&&!out.name)return null;
  if(/^(no|channel|status|ip|name|model|serial)/i.test(out.name)&&!out.ip)return null;
  return out;
}
/* rows: array of cell arrays from one sheet / one delimited block. */
function rowsToEntries(rows,sheetName){
  rows=(rows||[]).filter(function(r){return r&&r.some(function(c){return s(c)!=='';});});
  if(!rows.length)return [];
  var headerIdx=-1,fields=null;
  for(var i=0;i<Math.min(rows.length,12);i++){
    var f=rows[i].map(headerField);
    var known=f.filter(Boolean);
    if(known.length>=3&&known.indexOf('ip')>=0&&(known.indexOf('serial')>=0||known.indexOf('name')>=0||known.indexOf('model')>=0)){
      headerIdx=i;fields=f;break;
    }
  }
  var out=[],currentNvr=s(sheetName),perNvr={};
  var start=headerIdx>=0?headerIdx+1:0;
  for(var r=start;r<rows.length;r++){
    var row=rows[r];
    var nonEmpty=row.filter(function(c){return s(c)!=='';});
    if(nonEmpty.length===1&&/^nvr\\s*\\d+/i.test(s(nonEmpty[0]))){currentNvr=s(nonEmpty[0]);continue;}
    var e={};
    if(fields){
      fields.forEach(function(fld,idx){if(fld&&!e[fld])e[fld]=s(row[idx]);});
    }else{
      /* No | Status | IP | Name | Model | Serial Number (positional) */
      var pos=['channel','status','ip','name','model','serial','mac'];
      pos.forEach(function(fld,idx){e[fld]=s(row[idx]);});
      if(!normIp(e.ip)&&normIp(e.status)){ /* IP-first paste: IP|Name|Model|Serial|MAC */
        e={ip:s(row[0]),name:s(row[1]),model:s(row[2]),serial:s(row[3]),mac:s(row[4])};
      }
    }
    var nvrName=s(e.nvr)||currentNvr||'NVR 1';
    perNvr[nvrName]=(perNvr[nvrName]||0)+1;
    var entry=cleanEntry(e,nvrName,perNvr[nvrName]-1);
    if(entry)out.push(entry);
  }
  return out;
}
function splitDelimitedLine(line){
  var delim='\\t';
  if(line.indexOf('\\t')<0){
    var counts={',':(line.match(/,/g)||[]).length,';':(line.match(/;/g)||[]).length,'|':(line.match(/\\|/g)||[]).length};
    delim=',';[';','|'].forEach(function(d){if(counts[d]>counts[delim])delim=d;});
  }
  if(delim!==',')return line.split(delim).map(function(c){return s(c).replace(/^"|"$/g,'');});
  var out=[],cur='',q=false;
  for(var i=0;i<line.length;i++){
    var ch=line[i];
    if(q){if(ch==='"'){if(line[i+1]==='"'){cur+='"';i++;}else q=false;}else cur+=ch;}
    else if(ch==='"')q=true;
    else if(ch===','){out.push(s(cur));cur='';}
    else cur+=ch;
  }
  out.push(s(cur));
  return out;
}
function parseDelimited(text,defaultNvr){
  var rows=s(text).split(/\\r\\n|\\r|\\n/).filter(function(l){return s(l)!=='';}).map(splitDelimitedLine);
  return rowsToEntries(rows,s(defaultNvr)||'NVR 1');
}
/* Manual / simulated scan paste: IP,Serial,MAC,Name,Model (header optional). */
function parseScanText(text){
  var rows=s(text).split(/\\r\\n|\\r|\\n/).filter(function(l){return s(l)!=='';}).map(splitDelimitedLine);
  var out=[];
  rows.forEach(function(row){
    var f=row.map(headerField);
    if(f.indexOf('ip')>=0&&f.filter(Boolean).length>=2)return; /* header */
    var d={};
    if(f.filter(Boolean).length>=2){f.forEach(function(fld,idx){if(fld)d[fld]=s(row[idx]);});}
    else{d={ip:s(row[0]),serial:s(row[1]),mac:s(row[2]),name:s(row[3]),model:s(row[4])};}
    var ip=normIp(d.ip);
    if(!ip)return;
    out.push({ip:ip,serial:s(d.serial),mac:normMac(d.mac),name:s(d.name),hostname:s(d.name),
      model:s(d.model),brand:s(d.brand),status:'Online',source:'manual'});
  });
  return out;
}

/* ---------------- minimal .xlsx parser (zip + sheet XML) ---------------- */
function decodeUtf8(bytes){
  var t=new TextDecoder('utf-8').decode(bytes);
  return t.charCodeAt(0)===0xfeff?t.slice(1):t;
}
function inflateRaw(bytes){
  if(typeof DecompressionStream==='undefined')return Promise.reject(new Error('A newer browser/app update is needed to open Excel (DecompressionStream not found). Use CSV/paste.'));
  var stream=new Blob([bytes]).stream().pipeThrough(new DecompressionStream('deflate-raw'));
  return new Response(stream).arrayBuffer().then(function(b){return new Uint8Array(b);});
}
function unzipEntries(buf){
  var bytes=new Uint8Array(buf),view=new DataView(buf);
  if(bytes.length<22||bytes[0]!==0x50||bytes[1]!==0x4b)return Promise.reject(new Error('This does not look like an Excel (.xlsx) file.'));
  var eocd=-1;
  for(var i=bytes.length-22;i>=Math.max(0,bytes.length-65557);i--){
    if(view.getUint32(i,true)===0x06054b50){eocd=i;break;}
  }
  if(eocd<0)return Promise.reject(new Error('Excel file is damaged (zip end record not found).'));
  var count=view.getUint16(eocd+10,true),offset=view.getUint32(eocd+16,true),entries=[];
  for(var n=0;n<count;n++){
    if(view.getUint32(offset,true)!==0x02014b50)break;
    var nameLen=view.getUint16(offset+28,true),extraLen=view.getUint16(offset+30,true),
        commentLen=view.getUint16(offset+32,true);
    entries.push({method:view.getUint16(offset+10,true),
      compSize:view.getUint32(offset+20,true),size:view.getUint32(offset+24,true),
      localOffset:view.getUint32(offset+42,true),
      name:decodeUtf8(bytes.slice(offset+46,offset+46+nameLen))});
    offset+=46+nameLen+extraLen+commentLen;
  }
  function readOne(e){
    if(e.size>20971520)return Promise.reject(new Error('Excel sheet is too large (over 20 MB).'));
    var lo=e.localOffset;
    if(view.getUint32(lo,true)!==0x04034b50)return Promise.reject(new Error('Excel file is damaged.'));
    var start=lo+30+view.getUint16(lo+26,true)+view.getUint16(lo+28,true);
    var data=bytes.slice(start,start+e.compSize);
    if(e.method===0)return Promise.resolve(data);
    if(e.method===8)return inflateRaw(data);
    return Promise.reject(new Error('Excel compression type not supported: '+e.method));
  }
  var chain=Promise.resolve();
  entries.forEach(function(e){chain=chain.then(function(){return readOne(e).then(function(d){e.data=d;});});});
  return chain.then(function(){return entries;});
}
function xmlEntities(v){
  return s(v).replace(/&lt;/g,'<').replace(/&gt;/g,'>').replace(/&quot;/g,'"')
    .replace(/&apos;/g,"'").replace(/&#x([0-9a-fA-F]+);/g,function(m,h){return String.fromCharCode(parseInt(h,16));})
    .replace(/&#(\\d+);/g,function(m,d){return String.fromCharCode(parseInt(d,10));})
    .replace(/&amp;/g,'&');
}
function xmlAttr(tag,name){
  var m=new RegExp(name.replace(':','\\\\:')+'\\\\s*=\\\\s*"([^"]*)"').exec(tag)||
        new RegExp(name.replace(':','\\\\:')+"\\\\s*=\\\\s*'([^']*)'").exec(tag);
  return m?xmlEntities(m[1]):'';
}
function sharedStrings(xml){
  var out=[],re=/<si\\b[^>]*>([\\s\\S]*?)<\\/si>/g,m;
  while((m=re.exec(xml||''))!==null){
    var parts=[],tre=/<t\\b[^>]*>([\\s\\S]*?)<\\/t>/g,t;
    while((t=tre.exec(m[1]))!==null)parts.push(xmlEntities(t[1]));
    out.push(parts.join(''));
  }
  return out;
}
function columnIndex(ref){
  var m=/^[A-Z]+/i.exec(ref||'');
  if(!m)return -1;
  var n=0,letters=m[0].toUpperCase();
  for(var i=0;i<letters.length;i++)n=n*26+(letters.charCodeAt(i)-64);
  return n-1;
}
function sheetRows(xml,shared){
  var rows=[],rowRe=/<row\\b[^>]*>([\\s\\S]*?)<\\/row>/g,rm;
  while((rm=rowRe.exec(xml||''))!==null){
    var row=[],cellRe=/<c\\b([^>]*?)(?:\\/>|>([\\s\\S]*?)<\\/c>)/g,cm;
    while((cm=cellRe.exec(rm[1]))!==null){
      var idx=columnIndex(xmlAttr(cm[1],'r'));
      if(idx<0)idx=row.length;
      var type=xmlAttr(cm[1],'t'),inner=cm[2]||'',value='';
      if(type==='inlineStr'||/<is\\b/.test(inner)){
        var parts=[],tre=/<t\\b[^>]*>([\\s\\S]*?)<\\/t>/g,t;
        while((t=tre.exec(inner))!==null)parts.push(xmlEntities(t[1]));
        value=parts.join('');
      }else{
        var vm=/<v\\b[^>]*>([\\s\\S]*?)<\\/v>/.exec(inner);
        if(vm)value=xmlEntities(vm[1]);
        if(type==='s')value=shared[parseInt(value,10)]||'';
        else if(type==='b')value=value==='1'?'TRUE':'FALSE';
        else if(/^\\d+\\.0+$/.test(value))value=value.replace(/\\.0+$/,'');
      }
      row[idx]=s(value);
    }
    if(row.some(function(c){return s(c)!=='';}))rows.push(row);
  }
  return rows;
}
/* Returns Promise<[{name,rows}]>. */
function parseXlsxSheets(buf){
  return unzipEntries(buf).then(function(zip){
    var byName={};
    zip.forEach(function(e){byName[e.name.toLowerCase()]=e;});
    function textOf(name){var e=byName[name.toLowerCase()];return e?decodeUtf8(e.data):'';}
    var shared=sharedStrings(textOf('xl/sharedStrings.xml'));
    var relMap={},relRe=/<Relationship\\b[^>]*>/g,rel,relsXml=textOf('xl/_rels/workbook.xml.rels');
    while((rel=relRe.exec(relsXml))!==null)relMap[xmlAttr(rel[0],'Id')]=xmlAttr(rel[0],'Target');
    var sheets=[],sheetRe=/<sheet\\b[^>]*>/g,sm,workbookXml=textOf('xl/workbook.xml');
    while((sm=sheetRe.exec(workbookXml))!==null){
      var target=relMap[xmlAttr(sm[0],'r:id')]||relMap[xmlAttr(sm[0],'id')]||'';
      if(!target)continue;
      target=target.replace(/^\\//,'').replace(/^xl\\//,'').replace(/^(\\.\\.\\/)+/,'');
      sheets.push({name:xmlAttr(sm[0],'name'),path:'xl/'+target});
    }
    if(!sheets.length){
      sheets=zip.filter(function(e){return /^xl\\/worksheets\\/[^\\/]+\\.xml$/i.test(e.name);})
        .sort(function(a,b){return a.name.localeCompare(b.name);})
        .map(function(e){return {name:'',path:e.name};});
    }
    return sheets.map(function(sh){
      return {name:sh.name,rows:sheetRows(textOf(sh.path),shared)};});
  });
}
function dedupeEntries(list){
  var seen={},out=[];
  (list||[]).forEach(function(e){
    var nvrKey=s(e.nvr).toLowerCase().replace(/[^a-z0-9]/g,'');
    var key=nvrKey+'|'+(chanNum(e.channel)||s(e.channel).toLowerCase());
    if(seen[key])return;
    seen[key]=1;out.push(e);
  });
  return out;
}
/* One data set only: "All Cameras" wins, else per-NVR (R1/R2, NVR 1..)
   sheets, else every non-summary sheet. Summary/Offline/Empty/
   Duplicate/IDF sheets are reports, never camera data (importing them
   double-counted a 64-channel site as 133). */
function selectImportSheets(parsed){
  var skip=/summary|overview|total|offline|empty|duplicate|same ip|idf|report|notes/i;
  var usable=parsed.filter(function(x){return x.entries.length&&!skip.test(x.name);});
  var allSheet=usable.filter(function(x){
    return /all\\s*(cameras|channels)|camera\\s*list|all\\s*data/i.test(x.name);});
  if(allSheet.length)return [allSheet[0]];
  var nvrSheets=usable.filter(function(x){
    return /^(r|nvr)\\s*\\d+$/i.test(s(x.name))||/nvr/i.test(x.name);});
  if(nvrSheets.length)return nvrSheets;
  return usable;
}
function parseXlsxBuffer(buf){
  return parseXlsxSheets(buf).then(function(sheets){
    var parsed=sheets.map(function(sh){
      return {name:sh.name,entries:rowsToEntries(sh.rows,sh.name||'NVR 1')};});
    var use=selectImportSheets(parsed),all=[];
    use.forEach(function(x){all=all.concat(x.entries);});
    all=dedupeEntries(all);
    if(!all.length)throw new Error('No NVR camera list found in Excel. Check sheets "NVR 1".."NVR 5" and columns No | Status | IP | Name | Model | Serial Number.');
    return all;
  });
}

/* ---------------- compare engine ---------------- */
function normDevice(d){
  d=d||{};
  return {ip:normIp(d.ip||d.ipv4||d.address||d.host),serial:s(d.serial||d.serial_number||d.sn),
    mac:normMac(d.mac||d.mac_address),name:s(d.hostname||d.name),model:s(d.model),
    brand:s(d.brand||d.vendor||d.manufacturer),status:s(d.status)||'Online'};
}
function compare(nvrEntries,networkDevices,opts){
  var scanDone=!opts||opts.scanDone!==false;
  var entries=(nvrEntries||[]).map(function(e,i){return cleanEntry(e,e&&e.nvr,i);}).filter(Boolean);
  var devices=scanDone?(networkDevices||[]).map(normDevice).filter(function(d){return d.ip||normSerial(d.serial)||d.mac;}):[];
  var bySerial={},byMac={},byIp={};
  devices.forEach(function(d){
    var ser=normSerial(d.serial);
    if(ser&&!bySerial[ser])bySerial[ser]=d;
    if(d.mac&&!byMac[d.mac])byMac[d.mac]=d;
    if(d.ip&&!byIp[d.ip])byIp[d.ip]=d;
  });
  var rows=[],matchedDevices={};
  function devKey(d){return d.ip+'|'+normSerial(d.serial)+'|'+d.mac;}
  entries.forEach(function(e){
    if(!scanDone)return;
    var ser=normSerial(e.serial),dev=null,matchBy='';
    if(ser&&bySerial[ser]){dev=bySerial[ser];matchBy='serial';}
    else if(e.mac&&byMac[e.mac]){dev=byMac[e.mac];matchBy='MAC';}
    else if(e.ip&&byIp[e.ip]){
      var cand=byIp[e.ip];
      /* IP-only match only when identity is missing on one side; if both
         serials exist and differ it is a different camera on that IP. */
      if((!ser&&!e.mac)||(!normSerial(cand.serial)&&!cand.mac)){dev=cand;matchBy='IP (serial/MAC not found)';}
    }
    if(dev){
      matchedDevices[devKey(dev)]=true;
      var changed=!!(e.ip&&dev.ip&&e.ip!==dev.ip);
      rows.push({category:changed?'IP Changed':'Matched Online',nvr:e.nvr,channel:e.channel,
        name:cleanCamName(e.name||dev.name),model:e.model||dev.model,serial:e.serial||dev.serial,
        mac:dev.mac||e.mac,oldIp:e.ip,newIp:dev.ip,ip:dev.ip,status:e.status||dev.status,
        matchBy:matchBy,
        detail:changed?('IP badal gaya: '+e.ip+' -> '+dev.ip+' ('+e.nvr+' channel '+e.channel+')')
                       :('Online, matched by '+matchBy+' ('+e.nvr+' channel '+e.channel+')')});
    }else{
      rows.push({category:'In NVR Not on Network',nvr:e.nvr,channel:e.channel,name:cleanCamName(e.name),
        model:e.model,serial:e.serial,mac:e.mac,oldIp:e.ip,newIp:'',ip:e.ip,status:e.status,
        matchBy:'',detail:'In the NVR list, not found in the network scan ('+e.nvr+' channel '+e.channel+')'});
    }
  });
  devices.forEach(function(d){
    if(matchedDevices[devKey(d)])return;
    rows.push({category:'On Network Not in NVR',nvr:'',channel:'',name:cleanCamName(d.name),model:d.model,
      serial:d.serial,mac:d.mac,oldIp:'',newIp:d.ip,ip:d.ip,status:d.status,matchBy:'',
      detail:'Online on the network, not in any NVR list'});
  });
  /* Duplicates inside the NVR list: same serial or same IP on 2+ channels. */
  var dupGroups=[];
  function dupScan(keyFn,kind,label){
    var groups={};
    entries.forEach(function(e){
      var k=keyFn(e);
      if(!k)return;
      (groups[k]=groups[k]||[]).push(e);
    });
    Object.keys(groups).forEach(function(k){
      var g=groups[k];
      if(g.length<2)return;
      var where=g.map(function(e){return e.nvr+' Ch '+e.channel;});
      var nvrCount={};g.forEach(function(e){nvrCount[e.nvr]=1;});
      nvrCount=Object.keys(nvrCount).length;
      var wajah='Reason: Serial Number is the same ('+g[0].serial+')';
      var line=wajah+'. '+(nvrCount>1?('This camera is in '+nvrCount+' NVRs: '+where.join(', '))
        :('This camera is in ek hi NVR mein '+g.length+' channels in the same NVR: '+where.join(', ')));
      var camName='';g.forEach(function(e){if(!camName&&s(e.name))camName=cleanCamName(e.name);});
      dupGroups.push({kind:kind,value:kind==='serial'?g[0].serial:g[0].ip,where:where,
        line:line,nvrCount:nvrCount,name:camName,entries:g});
      rows.push({category:'Duplicate',nvr:g.map(function(e){return e.nvr;}).join(' + '),
        channel:g.map(function(e){return e.channel;}).join(' + '),
        name:camName,locations:where.join(', '),nvrCount:nvrCount,
        model:g[0].model,serial:kind==='serial'?g[0].serial:(g[0].serial||''),
        mac:g[0].mac||'',oldIp:kind==='ip'?g[0].ip:'',newIp:'',ip:g[0].ip,status:'',
        matchBy:'serial',matchValue:g[0].serial,detail:line});
    });
  }
  dupScan(function(e){return normSerial(e.serial);},'serial','Serial');
  /* Same IP lekin serial alag ya khali: confirm duplicate NAHI.
     Sirf woh IP groups jahan saare serial ek hi (non-blank) na hon. */
  var sameIpGroups=[];
  (function(){
    var groups={};
    entries.forEach(function(e){if(e.ip)(groups[e.ip]=groups[e.ip]||[]).push(e);});
    Object.keys(groups).forEach(function(ip){
      var g=groups[ip];
      if(g.length<2)return;
      var sers={};g.forEach(function(e){var x=normSerial(e.serial);if(x)sers[x]=1;});
      if(Object.keys(sers).length===1&&g.every(function(e){return normSerial(e.serial);}))return;
      var where=g.map(function(e){return e.nvr+' Ch '+e.channel;});
      var line='Reason: IP is the same ('+ip+'), serial is different or blank — not a confirmed duplicate. '+where.join(', ');
      var camName='';g.forEach(function(e){if(!camName&&s(e.name))camName=cleanCamName(e.name);});
      sameIpGroups.push({kind:'ip',value:ip,where:where,line:line,entries:g});
      rows.push({category:'Same IP',nvr:g.map(function(e){return e.nvr;}).join(' + '),
        channel:g.map(function(e){return e.channel;}).join(' + '),name:camName,
        locations:where.join(', '),model:g[0].model,serial:g[0].serial||'',
        mac:g[0].mac||'',oldIp:ip,newIp:'',ip:ip,status:'',matchBy:'ip',matchValue:ip,detail:line});
    });
  })();
  var totals={network:devices.length,nvr:entries.filter(function(e){return e.status!=='Empty';}).length,capacityTotal:entries.length,matched:0,ipChanged:0,
    notInNvr:0,notOnNetwork:0,duplicate:dupGroups.length,sameIp:sameIpGroups.length,scanDone:scanDone,
    live:entries.filter(function(e){return e.status==='Live';}).length,
    offline:entries.filter(function(e){return e.status==='Offline';}).length,
    empty:entriesLayout(entries).total.empty,capacity:entriesLayout(entries).total.capacity};
  rows.forEach(function(r){
    if(r.category==='Matched Online')totals.matched++;
    else if(r.category==='IP Changed')totals.ipChanged++;
    else if(r.category==='On Network Not in NVR')totals.notInNvr++;
    else if(r.category==='In NVR Not on Network')totals.notOnNetwork++;
  });
  var order={};CATEGORIES.forEach(function(c,i){order[c]=i;});
  rows.sort(function(a,b){return order[a.category]-order[b.category]||
    s(a.nvr).localeCompare(s(b.nvr))||(parseInt(a.channel,10)||0)-(parseInt(b.channel,10)||0)||
    s(a.ip).localeCompare(s(b.ip));});
  return {totals:totals,rows:rows,duplicates:dupGroups,sameIp:sameIpGroups,entries:entries,devices:devices};
}
function summaryText(result){
  if(!result||(!result.totals.nvr&&!result.totals.network)){
    return 'NVR Compare is open. First import the NVR list Excel (NVR 1..5 sheets) or CSV/paste, then it will compare with the latest scan.';
  }
  var t=result.totals;
  if(!t.scanDone)return 'NVR Compare: Total '+t.nvr+' camera, Live '+t.live+', Offline '+t.offline+', Empty channel '+t.empty+
    ', Duplicate (same serial) '+t.duplicate+', Same IP '+t.sameIp+'. Scan not done yet.';
  return 'NVR Compare: '+t.network+' devices on the network, '+t.nvr+
    ' channel. Matched Online '+t.matched+', IP Changed '+t.ipChanged+
    ', On Network Not in NVR '+t.notInNvr+', In NVR Not on Network '+t.notOnNetwork+
    ', Duplicate '+t.duplicate+'. Full list is on the NVR Compare page.';
}
function csvCell(v){
  var x=s(v);
  return /[",\\n]/.test(x)?'"'+x.replace(/"/g,'""')+'"':x;
}
/* ---- IDF locations (Mussawar, 2026-12-21): where each IDF/switch sits,
   so on the next visit he knows which room/floor to go to. Stored on the
   site record as rec.idfs[] and preserved by every scan/collect re-save. */
function normalizeIdf(x){
  x=x||{};
  return {name:s(x.name),location:s(x.location),switchModel:s(x.switchModel),
    switchIp:normIp(x.switchIp)||s(x.switchIp),ports:s(x.ports),
    switchQty:parseInt(x.switchQty,10)||0,
    uplink:s(x.uplink),notes:s(x.notes)};
}
function idfList(rec){
  return ((rec&&rec.idfs)||[]).map(normalizeIdf)
    .filter(function(x){return x.name||x.location||x.switchModel||x.switchIp;});
}
function idfKey(x){return (s(x.name)+'|'+s(x.location)).toLowerCase();}
function mergeIdfs(existing,incoming){
  var out=idfList({idfs:existing}),byKey={};
  out.forEach(function(x){byKey[idfKey(x)]=x;});
  idfList({idfs:incoming}).forEach(function(x){
    var k=idfKey(x),old=byKey[k];
    if(old){Object.keys(x).forEach(function(f){if(!old[f]&&x[f])old[f]=x[f];});}
    else{out.push(x);byKey[k]=x;}
  });
  return out;
}
function idfSummaryText(x){
  x=normalizeIdf(x);
  return [x.name,x.location,x.switchModel,x.switchIp,
    x.ports?'Ports '+x.ports:'',x.uplink,x.notes].filter(Boolean).join(' \\u2022 ');
}
/* IDF / switch overview (Mussawar, 2026-12-21, Dahua-style overview):
   total IDFs, total switches, port-size quantities (24-port x3), and how
   many cameras sit on each IDF. Camera->IDF is optional (entry.idf);
   unassigned cameras are counted honestly, never guessed. */
function idfPortSize(x){
  x=normalizeIdf(x);
  var m=s(x.ports).match(/(\\d+)\\s*[- ]?\\s*(?:port|poe)/i)||s(x.ports).match(/^\\s*(\\d+)\\s*$/);
  if(m)return parseInt(m[1],10);
  m=s(x.switchModel).match(/(\\d+)\\s*[- ]?\\s*(?:port|poe)/i);
  return m?parseInt(m[1],10):0;
}
function idfSwitchQty(x){
  x=normalizeIdf(x);
  if(x.switchQty>0)return x.switchQty;
  var m=s(x.ports).match(/[x\\u00d7]\\s*(\\d+)/i)||s(x.switchModel).match(/[x\\u00d7]\\s*(\\d+)/i);
  if(m)return parseInt(m[1],10);
  return (x.switchModel||x.switchIp||x.ports)?1:0;
}
function macKey(mac){return s(mac).toLowerCase().replace(/[^0-9a-f]/g,'');}
/* Switch port mapping: match camera MAC -> switch port from a managed
   switch MAC table (SNMP dot1dTpFdb). Unmanaged switches expose no MAC
   table, so ports there stay manual/import only. */
function applyMacTable(entries,table,switchLabel,idfName){
  var byMac={};(table||[]).forEach(function(r){
    var k=macKey(r.mac);if(k&&r.port!=null&&r.port!=='')byMac[k]=r;});
  var matched=0;
  (entries||[]).forEach(function(e){
    var r=byMac[macKey(e.mac)];if(!r)return;
    e.switchPort=String(r.port);
    if(switchLabel)e.switchName=switchLabel;
    if(idfName&&!e.idf)e.idf=idfName;
    matched++;});
  return matched;
}
function idfStats(rec){
  var list=idfList(rec),entries=(rec&&rec.entries)||[];
  var portSizes={},totalSwitches=0,unknownSwitch=0,assigned=0;
  var per=list.map(function(x){
    var qty=idfSwitchQty(x),size=idfPortSize(x);
    totalSwitches+=qty;if(!qty)unknownSwitch++;
    if(size&&qty)portSizes[size]=(portSizes[size]||0)+qty;
    var keys=[s(x.name).toLowerCase(),s(x.location).toLowerCase()].filter(Boolean);
    var cams=entries.filter(function(e){
      return e.status!=='Empty'&&s(e.idf)&&keys.indexOf(s(e.idf).toLowerCase())>=0;});
    assigned+=cams.length;
    return {idf:x,switchQty:qty,portSize:size,cameras:cams.length,
      live:cams.filter(function(e){return /^(live|online)$/i.test(e.status||'');}).length,
      offline:cams.filter(function(e){return /offline/i.test(e.status||'');}).length,
      cameraList:cams,
      portList:cams.filter(function(e){return s(e.switchPort);}).slice()
        .sort(function(a,b){return (parseInt(a.switchPort,10)||0)-(parseInt(b.switchPort,10)||0)||
          String(a.switchPort).localeCompare(String(b.switchPort));})};
  });
  var added=entries.filter(function(e){return e.status!=='Empty';}).length;
  return {totalIdf:list.length,totalSwitches:totalSwitches,
    unknownSwitch:unknownSwitch,portSizes:portSizes,perIdf:per,
    assigned:assigned,unassigned:Math.max(0,added-assigned),added:added};
}
function portSizesText(stats){
  var ks=Object.keys(stats.portSizes).sort(function(a,b){return a-b;});
  return ks.length?ks.map(function(k){return k+'-port x'+stats.portSizes[k];}).join(' \\u2022 '):'N/A';
}
/* Dahua-style donut: green Online, red Offline, grey Empty/Idle,
   total channel capacity in the centre. */
function donutSvg(live,offline,empty,capacity){
  var total=Math.max(1,capacity||(live+offline+empty));
  var C=2*Math.PI*34,segs=[[live,'#16a34a'],[offline,'#dc2626'],[empty,'#9ca3af']],off=0,out='';
  segs.forEach(function(seg){
    if(!seg[0])return;
    var len=C*seg[0]/total;
    out+='<circle cx="44" cy="44" r="34" fill="none" stroke="'+seg[1]+
      '" stroke-width="11" stroke-dasharray="'+len.toFixed(1)+' '+(C-len).toFixed(1)+
      '" stroke-dashoffset="'+(-off).toFixed(1)+'"/>';
    off+=len;
  });
  return '<svg class="nvc-donut" viewBox="0 0 88 88" role="img" aria-label="Online '+live+
    ', Offline '+offline+', Empty '+empty+', total '+(capacity||total)+' channels">'+
    '<g transform="rotate(-90 44 44)"><circle cx="44" cy="44" r="34" fill="none" stroke="#e5e7eb" stroke-width="11"/>'+
    out+'</g><text x="44" y="50" text-anchor="middle" class="nvc-donut-num">'+(capacity||total)+'</text></svg>';
}
/* IDF donut like Recorder: centre = total IDF, green = cameras assigned
   to an IDF, grey = cameras not assigned yet. */
function idfDonutSvg(stats){
  stats=stats||{};var assigned=stats.assigned||0,unassigned=stats.unassigned||0;
  var total=Math.max(1,assigned+unassigned),C=2*Math.PI*34,off=0,out='';
  [[assigned,'#16a34a'],[unassigned,'#9ca3af']].forEach(function(seg){
    if(!seg[0])return;var len=C*seg[0]/total;
    out+='<circle cx="44" cy="44" r="34" fill="none" stroke="'+seg[1]+
      '" stroke-width="11" stroke-dasharray="'+len.toFixed(1)+' '+(C-len).toFixed(1)+
      '" stroke-dashoffset="'+(-off).toFixed(1)+'"/>';off+=len;});
  return '<svg class="nvc-donut" viewBox="0 0 88 88" role="img" aria-label="Total IDF '+
    (stats.totalIdf||0)+', cameras on IDF '+assigned+', not assigned '+unassigned+'">'+
    '<g transform="rotate(-90 44 44)"><circle cx="44" cy="44" r="34" fill="none" stroke="#e5e7eb" stroke-width="11"/>'+
    out+'</g><text x="44" y="50" text-anchor="middle" class="nvc-donut-num">'+(stats.totalIdf||0)+'</text></svg>';
}
function recorderLabel(name){
  var m=s(name).match(/(\\d+)\\s*$/);
  return m?('Recorder '+parseInt(m[1],10)):s(name);
}
function idfReportRows(idfs,site,dateOnly){
  var rows=[['IDF Locations'],['Site: '+(site||'N/A')+'    Date: '+(dateOnly||'')],
    ['IDF','Location','Switch Model','Switch IP','Ports','Cameras / NVR Uplink','Notes']];
  var list=idfList({idfs:idfs});
  if(!list.length)rows.push(['None','No IDF location saved yet','','','','','']);
  list.forEach(function(x){
    rows.push([x.name||'N/A',x.location||'N/A',x.switchModel||'N/A',
      x.switchIp||'N/A',x.ports||'N/A',x.uplink||'N/A',x.notes||'N/A']);
  });
  return rows;
}
function toCsv(result,idfs){
  var lines=['Category,NVR,Channel,Name,Model,Serial Number,MAC,Old IP,New/Network IP,Status,Match By,Detail'];
  ((result&&result.rows)||[]).forEach(function(r){
    lines.push([r.category,r.nvr,r.channel,r.name,r.model,r.serial,r.mac,r.oldIp,
      r.newIp||r.ip,r.status,r.matchBy,r.detail].map(csvCell).join(','));
  });
  var list=idfList({idfs:idfs});
  if(list.length){
    lines.push('','IDF Locations');
    lines.push(['IDF','Location','Switch Model','Switch IP','Ports','Cameras / NVR Uplink','Notes'].map(csvCell).join(','));
    list.forEach(function(x){
      lines.push([x.name,x.location,x.switchModel,x.switchIp,x.ports,x.uplink,x.notes].map(csvCell).join(','));
    });
  }
  return lines.join('\\n')+'\\n';
}
function filterRows(rows,category,query){
  var q=s(query).toLowerCase();
  return (rows||[]).filter(function(r){
    if(category&&category!=='All'&&r.category!==category)return false;
    if(!q)return true;
    var hay=[r.category,r.nvr,r.channel,r.name,r.model,r.serial,r.mac,r.oldIp,r.newIp,r.ip,r.detail].join(' ').toLowerCase();
    return q.split(/\\s+/).every(function(w){return hay.indexOf(w)>=0;});
  });
}
/* Clearly-labelled simulated sample (test/demo only, not site data). */
function simulatedData(){
  var entries=[
    {nvr:'NVR 1',channel:'1',status:'Online',ip:'192.168.1.101',name:'Gate Camera',model:'DS-2CD2043G2-I',serial:'DS2CD2043G2I20240101AA001',mac:''},
    {nvr:'NVR 1',channel:'2',status:'Online',ip:'192.168.1.102',name:'Parking Camera',model:'DS-2CD2143G2-I',serial:'DS2CD2143G2I20240101AA002',mac:''},
    {nvr:'NVR 1',channel:'3',status:'Offline',ip:'192.168.1.103',name:'Store Camera',model:'IPC-HFW2431S',serial:'DHIPC20240101BB003',mac:''},
    {nvr:'NVR 2',channel:'1',status:'Online',ip:'192.168.1.104',name:'Gate Camera',model:'DS-2CD2043G2-I',serial:'DS2CD2043G2I20240101AA001',mac:''},
    {nvr:'NVR 2',channel:'2',status:'Online',ip:'192.168.1.105',name:'Office Camera',model:'IPC3245',serial:'UNV20240101CC005',mac:'6C:F1:7E:00:00:05'}
  ];
  var scan=[
    {ip:'192.168.1.101',serial:'DS2CD2043G2I20240101AA001',mac:'94:E1:AC:00:00:01',name:'Gate Camera',model:'DS-2CD2043G2-I',brand:'Hikvision',status:'Online'},
    {ip:'192.168.1.150',serial:'DS2CD2143G2I20240101AA002',mac:'94:E1:AC:00:00:02',name:'Parking Camera',model:'DS-2CD2143G2-I',brand:'Hikvision',status:'Online'},
    {ip:'192.168.1.105',serial:'',mac:'6C:F1:7E:00:00:05',name:'Office Camera',model:'IPC3245',brand:'UNV',status:'Online'},
    {ip:'192.168.1.180',serial:'DS2CD2387G2L20240101DD009',mac:'94:E1:AC:00:00:09',name:'New Camera',model:'DS-2CD2387G2-L',brand:'Hikvision',status:'Online'}
  ];
  return {entries:entries,scan:scan,simulated:true};
}
/* ---------------- Collect Data from NVR + PPM/CRM report ---------------- */
function normalizeSnapshot(snap){
  snap=snap||{};
  var d=snap.device||{};
  return {ok:!!snap.ok,brand:s(snap.brand),site:s(snap.site),
    nvrName:s(snap.nvrName)||'NVR 1',ip:normIp(snap.ip)||s(snap.ip),
    collectedAt:s(snap.collectedAt)||new Date().toISOString(),
    device:{name:s(d.name),model:s(d.model),serial:s(d.serial),firmware:s(d.firmware),
      mac:normMac(d.mac),type:s(d.type)},
    channels:(snap.channels||[]).map(function(c,i){
      return {channel:s(c.channel)||String(i+1),name:s(c.name),ip:normIp(c.ip)||s(c.ip),
        model:s(c.model),serial:s(c.serial),mac:normMac(c.mac),brand:s(c.brand),firmware:s(c.firmware),
        status:/online/i.test(s(c.status))?'Online':(/offline/i.test(s(c.status))?'Offline':'Unknown')};
    }),
    storage:(snap.storage||[]).map(function(h,i){
      return {id:s(h.id)||String(i+1),name:s(h.name)||('HDD '+(i+1)),type:s(h.type),
        status:s(h.status),health:s(h.health)||s(h.status)||'Unknown',
        capacityGB:Number(h.capacityGB)||0,freeGB:Number(h.freeGB)||0,
        usedPercent:Number(h.usedPercent)||0};
    }),
    capacity:parseInt(snap.capacity||(d.channels),10)||0,
    backupDays:(snap.backupDays==null?null:Number(snap.backupDays)),
    backupNote:s(snap.backupNote),message:s(snap.message),
    warnings:(snap.warnings||[]).map(s),simulated:!!snap.simulated};
}
function snapshotKey(snap){
  snap=normalizeSnapshot(snap);
  return (snap.site||'site').toLowerCase()+'|'+(normSerial(snap.device.serial)||snap.ip||snap.nvrName.toLowerCase());
}
function channelsToEntries(snap){
  snap=normalizeSnapshot(snap);
  return snap.channels.map(function(c){
    return {nvr:snap.nvrName,channel:c.channel,status:c.status,ip:c.ip,name:c.name,
      model:c.model,serial:c.serial,mac:c.mac||'',brand:c.brand||snap.brand,
      idf:c.idf||'',capacity:snap.capacity||0};
  }).filter(function(e){return e.ip||normSerial(e.serial)||e.name;});
}

/* MQB 4 (2026-12-21): Hikvision InputProxy gives IP/name/status only, no
   serial/model. The SADP/ONVIF scan on the same laptop has them, so merge
   scan rows into collected channels by IP before cards/report/save. */
function mergeSnapshotWithScan(snap,devices){
  snap=normalizeSnapshot(snap);
  var byIp={};
  (devices||[]).forEach(function(d){
    var n=normDevice(d);
    if(n.ip&&(n.serial||n.model)&&!byIp[n.ip])byIp[n.ip]=n;
  });
  snap.channels.forEach(function(c){
    var d=byIp[c.ip];if(!d)return;
    if(!c.serial&&d.serial)c.serial=d.serial;
    if(!c.model&&d.model)c.model=d.model;
    if(!c.mac&&d.mac)c.mac=d.mac;
    if(!c.brand&&d.brand)c.brand=d.brand;
  });
  return snap;
}
function channelKey(c){
  return normSerial(c.serial)||('ch'+s(c.channel))||s(c.ip);
}
function compareSnapshots(prev,curr){
  var out={newOffline:[],ipChanged:[],newCameras:[],backOnline:[],removed:[]};
  if(!prev||!curr)return out;
  var p=normalizeSnapshot(prev),c=normalizeSnapshot(curr);
  var prevByKey={},prevByChannel={};
  p.channels.forEach(function(ch){prevByKey[channelKey(ch)]=ch;prevByChannel[s(ch.channel)]=ch;});
  var seen={};
  c.channels.forEach(function(ch){
    var old=prevByKey[channelKey(ch)]||prevByChannel[s(ch.channel)];
    if(!old){out.newCameras.push(ch);return;}
    seen[s(old.channel)]=1;
    if(old.status==='Online'&&ch.status==='Offline')out.newOffline.push(ch);
    if(old.status==='Offline'&&ch.status==='Online')out.backOnline.push(ch);
    if(old.ip&&ch.ip&&old.ip!==ch.ip)out.ipChanged.push({channel:ch.channel,name:ch.name,oldIp:old.ip,newIp:ch.ip});
  });
  p.channels.forEach(function(ch){if(!seen[s(ch.channel)])out.removed.push(ch);});
  return out;
}
function snapshotTotals(snap){
  snap=normalizeSnapshot(snap);
  var online=snap.channels.filter(function(c){return c.status==='Online';}).length;
  var offline=snap.channels.filter(function(c){return c.status==='Offline';}).length;
  var lay=channelLayout(snap.channels,snap.capacity||(snap.device&&snap.device.channels));
  return {total:lay.added,online:online,offline:offline,capacity:lay.capacity,empty:lay.empty,
    unknown:lay.added-online-offline};
}
function ppmReportRows(snap,diff,idfs){
  snap=normalizeSnapshot(snap);
  var t=snapshotTotals(snap);
  var rows=[
    ['PPM / CRM Report',''],
    ['Site',snap.site||'N/A'],
    ['Date',snap.collectedAt],
    ['NVR',snap.nvrName+' ('+snap.ip+')'],
    ['Brand',snap.brand],
    ['NVR Model',snap.device.model||'N/A'],
    ['NVR Serial',snap.device.serial||'N/A'],
    ['Firmware',snap.device.firmware||'N/A'],
    ['Total Cameras',t.total],
    ['Online',t.online],
    ['Offline',t.offline],
    ['Unknown Status',t.unknown],
    ['Backup Days',snap.backupDays==null?'N/A':snap.backupDays],
    ['Backup Note',snap.backupNote||'']
  ];
  snap.storage.forEach(function(h){
    rows.push(['HDD '+h.id+' Health',h.health+' | Capacity '+h.capacityGB+' GB | Free '+h.freeGB+' GB | Used '+h.usedPercent+'%']);
  });
  if(!snap.storage.length)rows.push(['HDD Health','N/A']);
  var idfRows=idfList({idfs:idfs});
  if(idfRows.length){
    rows.push(['',''],['IDF Locations','']);
    idfRows.forEach(function(x){rows.push([x.name||'IDF',idfSummaryText(x)]);});
  }
  rows.push(['',''],['Channel','Name','IP','Brand','Model','Serial Number','MAC','Status']);
  snap.channels.forEach(function(c){
    rows.push([c.channel,c.name,c.ip,c.brand||snap.brand,c.model,c.serial,c.mac,c.status]);
  });
  var offline=snap.channels.filter(function(c){return c.status==='Offline';});
  rows.push(['',''],['Offline List','Channel','Name','IP']);
  if(offline.length)offline.forEach(function(c){rows.push(['',c.channel,c.name,c.ip]);});
  else rows.push(['','None','','']);
  if(diff){
    rows.push(['',''],['Changes Since Previous Snapshot','']);
    rows.push(['New Offline',diff.newOffline.map(function(c){return 'Ch '+c.channel+' '+(c.name||c.ip);}).join('; ')||'None']);
    rows.push(['IP Changed',diff.ipChanged.map(function(c){return 'Ch '+c.channel+' '+c.oldIp+' -> '+c.newIp;}).join('; ')||'None']);
    rows.push(['New Cameras',diff.newCameras.map(function(c){return 'Ch '+c.channel+' '+(c.name||c.ip);}).join('; ')||'None']);
    rows.push(['Back Online',diff.backOnline.map(function(c){return 'Ch '+c.channel+' '+(c.name||c.ip);}).join('; ')||'None']);
""";
    }
    private static String js2() {
        return """
  }
  if(snap.simulated)rows.unshift(['SIMULATED DATA','Test sample — not real site data']);
  return rows;
}
function ppmReportCsv(snap,diff,idfs){
  return ppmReportRows(snap,diff,idfs).map(function(r){return r.map(csvCell).join(',');}).join('\\n')+'\\n';
}
function ppmReportExcel(snap,diff,idfs){
  /* SpreadsheetML (.xls) - opens in Excel, no library needed. */
  function cell(v){
    var x=esc(v);
    return '<Cell><Data ss:Type="'+(typeof v==='number'?'Number':'String')+'">'+x+'</Data></Cell>';
  }
  var rows=ppmReportRows(snap,diff,idfs).map(function(r){
    return '<Row>'+r.map(cell).join('')+'</Row>';
  }).join('');
  return '<?xml version="1.0" encoding="UTF-8"?>\\n'+
    '<?mso-application progid="Excel.Sheet"?>\\n'+
    '<Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet" '+
    'xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">'+
    '<Worksheet ss:Name="PPM Report"><Table>'+rows+'</Table></Worksheet></Workbook>\\n';
}
function snapshotSummary(snap,diff){
  snap=normalizeSnapshot(snap);
  var t=snapshotTotals(snap);
  var hdd=snap.storage.length?snap.storage.map(function(h){
    return h.name+' '+h.health+' ('+h.capacityGB+' GB, free '+h.freeGB+' GB)';}).join('; ')
    :'HDD health not available from API';
  var txt=(snap.site?snap.site+' — ':'')+snap.nvrName+' '+(snap.device.model||snap.brand)+
    ': total '+t.total+' added of '+t.capacity+' channels, online '+t.online+', offline '+t.offline+', empty '+t.empty+
    '. HDD: '+hdd+'. Backup days: '+(snap.backupDays==null?'not available':snap.backupDays)+'.';
  if(diff&&(diff.newOffline.length||diff.ipChanged.length||diff.newCameras.length)){
    txt+=' Pichli snapshot se: new offline '+diff.newOffline.length+
      ', IP changed '+diff.ipChanged.length+', new camera '+diff.newCameras.length+'.';
  }
  return txt;
}
function simulatedCollect(){
  var prev={ok:true,brand:'Hikvision',site:'SIMULATED Site',nvrName:'NVR 1',ip:'192.168.1.200',
    collectedAt:'2026-12-01T10:00:00Z',simulated:true,
    device:{name:'NVR',model:'DS-7732NI-K4',serial:'DS7732NI20240101SIM001',firmware:'V4.74.210',mac:'94:E1:AC:00:02:00',type:'NVR'},
    channels:[
      {channel:'1',name:'Gate Camera',ip:'192.168.1.101',model:'DS-2CD2043G2-I',serial:'DS2CD2043G2I20240101AA001',status:'Online'},
      {channel:'2',name:'Parking Camera',ip:'192.168.1.102',model:'DS-2CD2143G2-I',serial:'DS2CD2143G2I20240101AA002',status:'Online'},
      {channel:'3',name:'Store Camera',ip:'192.168.1.103',model:'IPC-HFW2431S',serial:'DHIPC20240101BB003',status:'Online'}
    ],
    storage:[{id:'1',name:'HDD 1',type:'SATA',status:'ok',health:'Healthy',capacityGB:3726,freeGB:410,usedPercent:89}],
    backupDays:18.5,backupNote:'Estimate (SIMULATED).',message:'',warnings:[]};
  var curr=JSON.parse(JSON.stringify(prev));
  curr.collectedAt=new Date().toISOString();
  curr.channels[1].ip='192.168.1.150';
  curr.channels[2].status='Offline';
  curr.channels.push({channel:'4',name:'Office Camera',ip:'192.168.1.105',model:'IPC3245',serial:'UNV20240101CC005',status:'Online'});
  curr.backupDays=21.5;
  curr.backupNote='Estimate: sab se purani recording mili (SIMULATED).';
  curr.message='SIMULATED collect — test sample, not real NVR data.';
  return {previous:prev,current:curr};
}
/* ---------------- Total Report workbook (.xlsx, real Excel file) ----------------
   Minimal xlsx writer: stored (uncompressed) zip entries + sheet XML with
   inline strings. Same code on laptop + Android, no library. */
var CRC_TABLE=null;
function crc32(bytes){
  if(!CRC_TABLE){
    CRC_TABLE=[];
    for(var n=0;n<256;n++){
      var c=n;
      for(var k=0;k<8;k++)c=(c&1)?(0xEDB88320^(c>>>1)):(c>>>1);
      CRC_TABLE[n]=c>>>0;
    }
  }
  var crc=0xFFFFFFFF;
  for(var i=0;i<bytes.length;i++)crc=CRC_TABLE[(crc^bytes[i])&0xFF]^(crc>>>8);
  return (crc^0xFFFFFFFF)>>>0;
}
function zipStore(files){
  /* files: [{name, data:Uint8Array}] -> Uint8Array zip (stored, no compression) */
  var enc=new TextEncoder(),chunks=[],central=[],offset=0;
  function u16(v){return [v&255,(v>>8)&255];}
  function u32(v){return [v&255,(v>>8)&255,(v>>16)&255,(v>>24)&255];}
  files.forEach(function(f){
    var nameBytes=enc.encode(f.name),crc=crc32(f.data),size=f.data.length;
    var local=new Uint8Array([].concat(u32(0x04034b50),u16(20),u16(0x0800),u16(0),
      u16(0),u16(0x21),u32(crc),u32(size),u32(size),u16(nameBytes.length),u16(0)));
    chunks.push(local,nameBytes,f.data);
    var cen=new Uint8Array([].concat(u32(0x02014b50),u16(20),u16(20),u16(0x0800),u16(0),
      u16(0),u16(0x21),u32(crc),u32(size),u32(size),u16(nameBytes.length),
      u16(0),u16(0),u16(0),u16(0),u32(0),u32(offset)));
    central.push(cen,nameBytes);
    offset+=local.length+nameBytes.length+size;
  });
  var centralSize=central.reduce(function(a,c){return a+c.length;},0);
  var end=new Uint8Array([].concat(u32(0x06054b50),u16(0),u16(0),u16(files.length),
    u16(files.length),u32(centralSize),u32(offset),u16(0)));
  var all=chunks.concat(central,[end]);
  var total=all.reduce(function(a,c){return a+c.length;},0);
  var out=new Uint8Array(total),pos=0;
  all.forEach(function(c){out.set(c,pos);pos+=c.length;});
  return out;
}
function xmlEsc(v){
  return s(v).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')
    .replace(/"/g,'&quot;');
}
function colName(i){
  var name='';i+=1;
  while(i>0){var r=(i-1)%26;name=String.fromCharCode(65+r)+name;i=Math.floor((i-1)/26);}
  return name;
}
var XLSX_STYLES='<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'+
'<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'+
'<fonts count="8">'+
'<font><sz val="11"/><name val="Calibri"/></font>'+
'<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>'+
'<font><b/><sz val="16"/><color rgb="FF0B4F3A"/><name val="Calibri"/></font>'+
'<font><b/><sz val="11"/><name val="Calibri"/></font>'+
'<font><b/><sz val="11"/><color rgb="FF137333"/><name val="Calibri"/></font>'+
'<font><b/><sz val="11"/><color rgb="FFB3261E"/><name val="Calibri"/></font>'+
'<font><sz val="11"/><color rgb="FF444444"/><name val="Calibri"/></font>'+
'<font><b/><sz val="11"/><color rgb="FF92400E"/><name val="Calibri"/></font>'+
'</fonts>'+
'<fills count="11"><fill><patternFill patternType="none"/></fill>'+
'<fill><patternFill patternType="gray125"/></fill>'+
'<fill><patternFill patternType="solid"><fgColor rgb="FF0B6B4F"/><bgColor rgb="FF0B6B4F"/></patternFill></fill>'+
'<fill><patternFill patternType="solid"><fgColor rgb="FFEAF4F0"/><bgColor rgb="FFEAF4F0"/></patternFill></fill>'+
'<fill><patternFill patternType="solid"><fgColor rgb="FFD9EAD3"/><bgColor rgb="FFD9EAD3"/></patternFill></fill>'+
'<fill><patternFill patternType="solid"><fgColor rgb="FFDCFCE7"/><bgColor rgb="FFDCFCE7"/></patternFill></fill>'+
'<fill><patternFill patternType="solid"><fgColor rgb="FFFEE2E2"/><bgColor rgb="FFFEE2E2"/></patternFill></fill>'+
'<fill><patternFill patternType="solid"><fgColor rgb="FFFEF3C7"/><bgColor rgb="FFFEF3C7"/></patternFill></fill>'+
'<fill><patternFill patternType="solid"><fgColor rgb="FFBBF7D0"/><bgColor rgb="FFBBF7D0"/></patternFill></fill>'+
'<fill><patternFill patternType="solid"><fgColor rgb="FFFECACA"/><bgColor rgb="FFFECACA"/></patternFill></fill>'+
'<fill><patternFill patternType="solid"><fgColor rgb="FFFDE68A"/><bgColor rgb="FFFDE68A"/></patternFill></fill>'+
'</fills>'+
'<borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border>'+
'<border><left style="thin"><color rgb="FFB7C9C0"/></left><right style="thin"><color rgb="FFB7C9C0"/></right>'+
'<top style="thin"><color rgb="FFB7C9C0"/></top><bottom style="thin"><color rgb="FFB7C9C0"/></bottom><diagonal/></border></borders>'+
'<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'+
'<cellXfs count="21">'+
'<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'+
'<xf numFmtId="0" fontId="2" fillId="0" borderId="0" xfId="0" applyFont="1"><alignment vertical="center"/></xf>'+
'<xf numFmtId="0" fontId="6" fillId="0" borderId="0" xfId="0" applyFont="1"><alignment vertical="center"/></xf>'+
'<xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>'+
'<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1" applyAlignment="1"><alignment vertical="center"/></xf>'+
'<xf numFmtId="0" fontId="0" fillId="3" borderId="1" xfId="0" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="center"/></xf>'+
'<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>'+
'<xf numFmtId="0" fontId="0" fillId="3" borderId="1" xfId="0" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>'+
'<xf numFmtId="0" fontId="4" fillId="0" borderId="1" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>'+
'<xf numFmtId="0" fontId="5" fillId="0" borderId="1" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>'+
'<xf numFmtId="0" fontId="3" fillId="4" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>'+
'<xf numFmtId="0" fontId="3" fillId="0" borderId="0" xfId="0" applyFont="1"/>'+
'<xf numFmtId="0" fontId="0" fillId="5" borderId="1" xfId="0" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="center"/></xf>'+
'<xf numFmtId="0" fontId="0" fillId="6" borderId="1" xfId="0" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="center"/></xf>'+
'<xf numFmtId="0" fontId="0" fillId="7" borderId="1" xfId="0" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="center"/></xf>'+
'<xf numFmtId="0" fontId="4" fillId="8" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>'+
'<xf numFmtId="0" fontId="5" fillId="9" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>'+
'<xf numFmtId="0" fontId="7" fillId="10" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>'+
'<xf numFmtId="0" fontId="0" fillId="5" borderId="1" xfId="0" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>'+
'<xf numFmtId="0" fontId="0" fillId="6" borderId="1" xfId="0" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>'+
'<xf numFmtId="0" fontId="0" fillId="7" borderId="1" xfId="0" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>'+
'</cellXfs>'+
'<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>';
function sheetXml(sh){
  var rows=sh.rows||[],widths=sh.widths||[],headerRow=(sh.headerRow==null?-1:sh.headerRow);
  var ncols=widths.length;
  rows.forEach(function(r){ncols=Math.max(ncols,(r||[]).length);});
  var out=['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
    '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">',
    '<sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>'];
  if(headerRow>=0){
    out.push('<sheetViews><sheetView workbookViewId="0"><pane ySplit="'+(headerRow+1)+
      '" topLeftCell="A'+(headerRow+2)+'" activePane="bottomLeft" state="frozen"/>'+
      '<selection pane="bottomLeft" activeCell="A'+(headerRow+2)+'" sqref="A'+(headerRow+2)+'"/>'+
      '</sheetView></sheetViews>');
  }
  out.push('<cols>');
  for(var ci=0;ci<ncols;ci++){
    /* Auto-adjust: width from actual content only. The header wraps, so it
       counts at most 10 chars; an empty / N/A column stays narrow. */
    var maxLen=0;
    rows.forEach(function(r,ri){
      if(ri<headerRow)return;
      if(/^(total|grand total)$/i.test(s((r||[])[0])))return; /* total text must not widen columns */
      var len=s((r||[])[ci]).length;
      if(ri===headerRow)len=Math.min(len,10);
      if(len>maxLen)maxLen=len;
    });
    var fit=Math.max(7,Math.min(52,Math.ceil(maxLen*1.12)+2));
    out.push('<col min="'+(ci+1)+'" max="'+(ci+1)+'" width="'+fit+'" customWidth="1"/>');
  }
  out.push('</cols><sheetData>');
  rows.forEach(function(row,ri){
    var ht=ri===0?' ht="20" customHeight="1"':(ri<headerRow?' ht="15" customHeight="1"':(ri===headerRow?' ht="26" customHeight="1"':' ht="15" customHeight="1"'));
    out.push('<row r="'+(ri+1)+'"'+ht+'>');
    var isTotal=headerRow>=0&&ri>headerRow&&/^(total|grand total)$/i.test(s((row||[])[0]));
    var rowSt='';(row||[]).forEach(function(v){if(/^(live|online)$/i.test(s(v)))rowSt='Live';
      else if(/^offline$/i.test(s(v)))rowSt='Offline';else if(/^empty$/i.test(s(v)))rowSt='Empty';});
    var headRow=headerRow>=0?rows[headerRow]:[];
    for(var c=0;c<ncols;c++){
      var val=(row||[])[c];
      var ref=colName(c)+(ri+1),style;
      if(ri===0)style=1;
      else if(ri<headerRow)style=(c===0?11:2);
      else if(ri===headerRow)style=3;
      else if(isTotal)style=10;
      else if(/^(live|online)$/i.test(s(val)))style=15;
      else if(/^offline$/i.test(s(val)))style=16;
      else if(/^empty$/i.test(s(val)))style=17;
      else if(rowSt){
        var center2=(typeof val==='number')||c===0||/^\\d{1,3}(\\.\\d{1,3}){3}$/.test(s(val));
        style=center2?(rowSt==='Live'?18:rowSt==='Offline'?19:20)
                     :(rowSt==='Live'?12:rowSt==='Offline'?13:14);
      }
      else if(/^(live|offline|empty)$/i.test(s(headRow[c]))&&typeof val==='number')
        style=/^live$/i.test(s(headRow[c]))?18:/^offline$/i.test(s(headRow[c]))?19:20;
      else{
        var center=(typeof val==='number')||c===0||/^\\d{1,3}(\\.\\d{1,3}){3}$/.test(s(val));
        style=center?(((ri-headerRow)%2===0)?7:6):(((ri-headerRow)%2===0)?5:4);
      }
      if(val==null||val===''){
        if(ri>=headerRow&&headerRow>=0)out.push('<c r="'+ref+'" s="'+style+'"/>');
        continue;
      }
      if(typeof val==='number'&&isFinite(val)){
        out.push('<c r="'+ref+'" s="'+style+'"><v>'+val+'</v></c>');
      }else{
        out.push('<c r="'+ref+'" s="'+style+'" t="inlineStr"><is><t xml:space="preserve">'+
          xmlEsc(val)+'</t></is></c>');
      }
    }
    out.push('</row>');
  });
  out.push('</sheetData>');
  if(headerRow>=0&&rows.length>headerRow+1){
    out.push('<autoFilter ref="A'+(headerRow+1)+':'+colName(ncols-1)+rows.length+'"/>');
  }
  if(ncols>1){
    var merges=[];
    for(var mi=0;mi<Math.max(headerRow,1);mi++)merges.push('<mergeCell ref="A'+(mi+1)+':'+colName(ncols-1)+(mi+1)+'"/>');
    out.push('<mergeCells count="'+merges.length+'">'+merges.join('')+'</mergeCells>');
  }
  out.push('<pageSetup orientation="landscape" paperSize="9" fitToWidth="1" fitToHeight="0"/>');
  out.push('<pageMargins left="0.35" right="0.35" top="0.5" bottom="0.5" header="0.3" footer="0.3"/>');
  out.push('<headerFooter><oddFooter><C>Page &amp;P of &amp;N</C></oddFooter></headerFooter>');
  out.push('</worksheet>');
  return out.join('');
}
function buildXlsx(sheets){
  /* sheets: [{name, rows:[[cell,...],...]}] -> Uint8Array .xlsx */
  var enc=new TextEncoder();
  var used={},clean=sheets.map(function(sh,i){
    var name=s(sh.name).replace(/[\\\\\\/\\?\\*\\[\\]:]/g,' ').trim().slice(0,31)||('Sheet '+(i+1));
    var base=name,n=2;
    while(used[name.toLowerCase()]){name=(base.slice(0,28)+' '+n);n++;}
    used[name.toLowerCase()]=1;
    return {name:name,rows:sh.rows||[],widths:sh.widths||[],headerRow:sh.headerRow};
  });
  var contentTypes='<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'+
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'+
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'+
    '<Default Extension="xml" ContentType="application/xml"/>'+
    '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'+
    clean.map(function(sh,i){
      return '<Override PartName="/xl/worksheets/sheet'+(i+1)+'.xml" '+
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>';
    }).join('')+
    '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>';
  var rels='<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'+
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'+
    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>';
  var workbook='<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'+
    '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '+
    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'+
    clean.map(function(sh,i){
      return '<sheet name="'+xmlEsc(sh.name)+'" sheetId="'+(i+1)+'" r:id="rId'+(i+1)+'"/>';
    }).join('')+'</sheets></workbook>';
  var workbookRels='<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'+
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'+
    clean.map(function(sh,i){
      return '<Relationship Id="rId'+(i+1)+'" '+
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '+
        'Target="worksheets/sheet'+(i+1)+'.xml"/>';
    }).join('')+
    '<Relationship Id="rId'+(clean.length+1)+'" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>';
  var files=[
    {name:'[Content_Types].xml',data:enc.encode(contentTypes)},
    {name:'_rels/.rels',data:enc.encode(rels)},
    {name:'xl/workbook.xml',data:enc.encode(workbook)},
    {name:'xl/_rels/workbook.xml.rels',data:enc.encode(workbookRels)}
  ];
  files.push({name:'xl/styles.xml',data:enc.encode(XLSX_STYLES)});
  clean.forEach(function(sh,i){
    files.push({name:'xl/worksheets/sheet'+(i+1)+'.xml',data:enc.encode(sheetXml(sh))});
  });
  return zipStore(files);
}
/* Total report data: latest snapshot per NVR (collect) and/or imported
   entries grouped by NVR. compareResult rows feed Duplicate/IP-Changed. */
function totalReportSheets(snapshots,entries,compareResult,meta){
  meta=meta||{};
  var snaps=(snapshots||[]).map(normalizeSnapshot).filter(function(x){return x.channels.length||x.device.model;});
  var byNvr={};
  snaps.forEach(function(snap){byNvr[snap.nvrName]=snap;});
  var entryGroups={};
  (entries||[]).forEach(function(e){
    var nvr=s(e.nvr)||'NVR 1';
    (entryGroups[nvr]=entryGroups[nvr]||[]).push(e);
  });
  var nvrNames={};
  Object.keys(byNvr).forEach(function(k){nvrNames[k]=1;});
  Object.keys(entryGroups).forEach(function(k){nvrNames[k]=1;});
  var names=Object.keys(nvrNames).sort();
  var site=meta.site||(snaps[0]&&snaps[0].site)||'';
  var date=meta.date||new Date().toISOString();
  var simulated=!!meta.simulated||snaps.some(function(x){return x.simulated;});
  var dateOnly=s(date).slice(0,10);
  var summary=[];
  summary.push(['AinV Solution — Total Report'+(simulated?'  (SIMULATED DATA — test sample)':'')]);
  summary.push(['Site: '+(site||'N/A')+'    Date: '+dateOnly]);
  summary.push(['NVR','Brand','Model','Serial','Firmware / Version','IP','Channels','Added','Live','Offline','Empty',
     'HDD Health','HDD Capacity (GB)','HDD Free (GB)','Backup Days','Collected At']);
  var sheets=[{name:'Summary',rows:summary,headerRow:2},
    {name:'IDF Locations',rows:idfReportRows(meta.idfs,site,dateOnly),headerRow:2}];
  var offlineRows=[['Offline Cameras'],['Site: '+(site||'N/A')+'    Date: '+dateOnly],
    ['NVR','No','Status','Name','IP','Model','Serial Number']];
  var emptyRows=[['Empty Channels (nothing added)'],['Site: '+(site||'N/A')+'    Date: '+dateOnly],
    ['NVR','No','Status','Name','IP','Model','Serial Number']];
  var offlineSeen={};
  function addOffline(nvr,c){
    var key=nvr+'|'+s(c.channel)+'|'+s(c.ip)+'|'+normSerial(c.serial);
    if(offlineSeen[key])return;offlineSeen[key]=1;
    offlineRows.push([nvr,c.channel,'Offline',c.name||'N/A',c.ip||'N/A',c.model||'N/A',c.serial||'N/A']);
  }
  names.forEach(function(name){
    var snap=byNvr[name];
    var channels,total,online,offline,lay;
    if(snap){
      lay=channelLayout(snap.channels,snap.capacity);
      channels=lay.rows;total=lay.added;online=lay.live;offline=lay.offline;
      var hddHealth=snap.storage.length?snap.storage.map(function(h){
        return h.name+': '+h.health;}).join('; '):'N/A';
      var hddCap=snap.storage.reduce(function(a,h){return a+(h.capacityGB||0);},0);
      var hddFree=snap.storage.reduce(function(a,h){return a+(h.freeGB||0);},0);
      summary.push([name,snap.brand||'N/A',snap.device.model||'N/A',snap.device.serial||'N/A',
        snap.device.firmware||'N/A',snap.ip||'N/A',lay.capacity,total,online,offline,lay.empty,hddHealth,
        snap.storage.length?Math.round(hddCap*10)/10:'N/A',
        snap.storage.length?Math.round(hddFree*10)/10:'N/A',
        snap.backupDays==null?'N/A':snap.backupDays,snap.collectedAt||'N/A']);
    }else{
      lay=channelLayout(entryGroups[name]||[]);
      channels=lay.rows;total=lay.added;online=lay.live;offline=lay.offline;
      summary.push([name,'N/A','N/A','N/A','N/A','N/A',lay.capacity,total,online,offline,lay.empty,
        'N/A','N/A','N/A','N/A','N/A']);
    }
    var rows=[[name+' — Cameras'],
      ['Site: '+(site||'N/A')+'    Date: '+dateOnly+'    Channels: '+lay.capacity+'    Added: '+total+
       '    Live: '+online+'    Offline: '+offline+'    Empty: '+lay.empty],
      ['No','Status','IP','Name','Model','Serial Number','MAC']];
    channels.forEach(function(c){
      rows.push([c.channel,c.status,c.ip||'N/A',c.name||'N/A',c.model||'N/A',c.serial||'N/A',c.mac||'N/A']);
      if(c.status==='Offline')addOffline(name,c);
      if(c.status==='Empty')emptyRows.push([name,c.channel,'Empty','N/A','N/A','N/A','N/A']);
    });
    rows.push(['Total',online+' Live / '+offline+' Offline / '+lay.empty+' Empty','',
      total+' added of '+lay.capacity+' channels','','']);
    sheets.push({name:name,rows:rows,headerRow:2});
  });
  if(compareResult&&compareResult.rows){
    compareResult.rows.forEach(function(r){
      if(r.category==='In NVR Not on Network'){
        addOffline(r.nvr||'',{channel:r.channel,name:r.name,ip:r.oldIp||r.ip,
          model:r.model,serial:r.serial});
      }
    });
  }
  if(offlineRows.length===3)offlineRows.push(['None','','','','','','']);
  offlineRows.push(['Total','','Offline',''+(offlineRows.length-3-(offlineRows[3][0]==='None'?1:0))+' cameras','','','']);
  sheets.push({name:'Offline',rows:offlineRows,headerRow:2});
  if(emptyRows.length===3)emptyRows.push(['None','','','','','','']);
  emptyRows.push(['Total','','Empty',''+(emptyRows.length-3-(emptyRows[3][0]==='None'?1:0))+' channels','','','']);
  sheets.push({name:'Empty Channels',rows:emptyRows,headerRow:2});
  var dupRows=[['Duplicate / IP Changed'],['Site: '+(site||'N/A')+'    Date: '+dateOnly],
    ['Type','NVR / Channel','Name','Old IP','New IP','Serial Number','Detail']];
  if(compareResult&&compareResult.rows){
    compareResult.rows.forEach(function(r){
      if(r.category==='Duplicate'||r.category==='IP Changed'||r.category==='Same IP'){
        dupRows.push([r.category,r.locations||((r.nvr||'')+(r.channel?' / Ch '+r.channel:'')),
          cleanCamName(r.name||'')||'N/A',r.oldIp||'N/A',r.newIp||'N/A',r.serial||'N/A',r.detail||'N/A']);
      }
    });
  }
  if(dupRows.length===3)dupRows.push(['None','','','','','','No Duplicate or IP Changed']);
  sheets.push({name:'Duplicate-IP Changed',rows:dupRows,headerRow:2});
  var gt=0,gl=0,go=0,gc=0,ge=0;
  summary.slice(3).forEach(function(r){gc+=r[6]||0;gt+=r[7]||0;gl+=r[8]||0;go+=r[9]||0;ge+=r[10]||0;});
  summary[1]=['Site: '+(site||'N/A')+'    Date: '+dateOnly+'    Channels: '+gc+'    Added: '+gt+
    '    Live: '+gl+'    Offline: '+go+'    Empty: '+ge+
    '    (Green = Live, Red = Offline, Yellow = Empty channel)'];
  summary.push(['Total','','','','','',gc,gt,gl,go,ge,'','','','','']);
  return sheets;
}
function buildTotalReportXlsx(snapshots,entries,compareResult,meta){
  return buildXlsx(totalReportSheets(snapshots,entries,compareResult,meta));
}

/* ---------------- Site PDF report: proper table grid ----------------
   A4 landscape, emerald header row repeated on every page, alternating
   rows, Live green / Offline red, page numbers, separate page per NVR. */
function pdfEsc2(t){
  return String(t==null?'':t).replace(/[^\\x20-\\x7E]/g,'-')
    .replace(/\\\\/g,'\\\\\\\\').replace(/\\(/g,'\\\\(').replace(/\\)/g,'\\\\)');
}
function buildSitePdfData(name,rec,sum){
  rec=rec||{};sum=sum||{};
  var entries=(rec.entries||[]).slice();
  var byNvr={};
  entries.forEach(function(e){var n=s(e.nvr)||'NVR 1';(byNvr[n]=byNvr[n]||[]).push(e);});
  var nvrNames=Object.keys(byNvr).sort(function(a,b){
    return (parseInt(a.replace(/\\D+/g,''),10)||0)-(parseInt(b.replace(/\\D+/g,''),10)||0)||a.localeCompare(b);});
  var date=(rec.savedAt?String(rec.savedAt).slice(0,10):new Date().toISOString().slice(0,10));
  var W=842,H=595,M=36;
  var heads=['No','Status','IP','Name','Model','Serial Number'];
  /* Auto-adjust columns from actual content: empty/N/A columns narrow,
     long serial/name columns wide, scaled to the full table width. */
  function autoCols(allRows,heads2,flex){
    var want=heads2.map(function(h,i){
      var m=Math.min(s(h).length,12);
      allRows.forEach(function(r){m=Math.max(m,s(r[i]).length);});
      return Math.max(34,Math.min(300,m*5.6+12));
    });
    var total=W-2*M,sum=want.reduce(function(a,b){return a+b;},0);
    if(sum<total){
      var flexSum=flex.reduce(function(a,i){return a+want[i];},0)||1;
      flex.forEach(function(i){want[i]+=(total-sum)*want[i]/flexSum;});
    }else if(sum>total){
      want=want.map(function(w){return Math.max(30,w*total/sum);});
      var s2=want.reduce(function(a,b){return a+b;},0);
      want[want.length-1]+=total-s2;
    }
    return want.map(function(w){return Math.round(w);});
  }
  var layouts={};nvrNames.forEach(function(n){layouts[n]=channelLayout(byNvr[n]);});
  var layTot={capacity:0,added:0,live:0,offline:0,empty:0};
  nvrNames.forEach(function(n){var L=layouts[n];layTot.capacity+=L.capacity;layTot.added+=L.added;
    layTot.live+=L.live;layTot.offline+=L.offline;layTot.empty+=L.empty;});
  var allCamRows=entries.map(function(e){
    return [e.nvr+' / '+e.channel,'Offline',e.ip||'N/A',e.name||'N/A',e.model||'N/A',e.serial||'N/A'];});
  var cols=autoCols(allCamRows,heads,[3,4,5]);
  var pages=[];
  function trunc(txt,max){txt=s(txt);return txt.length>max?txt.slice(0,max-1)+'~':txt;}
  function headerBlock(ops,title,sub){
    ops.push('0.043 0.42 0.31 rg 0 '+(H-58)+' '+W+' 58 re f');
    ops.push('1 1 1 rg BT /F2 17 Tf '+M+' '+(H-36)+' Td ('+pdfEsc2(title)+') Tj ET');
    ops.push('BT /F1 10 Tf '+M+' '+(H-51)+' Td ('+pdfEsc2(sub)+') Tj ET');
    ops.push('0 0 0 rg');
  }
  function tablePage(title,sub,rows){
    var perPage=26;
    for(var start=0;start<Math.max(rows.length,1);start+=perPage){
      var ops=[],y=H-84;
      headerBlock(ops,title,sub+(rows.length>perPage?'   (rows '+(start+1)+'-'+Math.min(start+perPage,rows.length)+' of '+rows.length+')':''));
      var x=M;
      ops.push('0.043 0.42 0.31 rg '+M+' '+(y-18)+' '+(W-2*M)+' 18 re f');
      ops.push('1 1 1 rg');
      heads.forEach(function(h,i){
        ops.push('BT /F2 10 Tf '+(x+5)+' '+(y-13)+' Td ('+pdfEsc2(h)+') Tj ET');x+=cols[i];});
      ops.push('0 0 0 rg');
      y-=18;
      var slice=rows.slice(start,start+perPage);
      if(!slice.length)slice=[['N/A','N/A','N/A','No cameras','N/A','N/A']];
      slice.forEach(function(r,ri){
        var rh=15; y-=rh;
        var rowBg=/^live$/i.test(s(r[1]))?'0.863 0.988 0.906 rg':
          /^offline$/i.test(s(r[1]))?'0.996 0.886 0.886 rg':
          /^empty$/i.test(s(r[1]))?'0.996 0.953 0.780 rg':
          (ri%2===1?'0.918 0.957 0.941 rg':'');
        if(rowBg)ops.push(rowBg+' '+M+' '+y+' '+(W-2*M)+' '+rh+' re f');
        var cx=M;
        r.forEach(function(val,i){
          var max=Math.max(4,Math.floor((cols[i]-10)/5.2));
          var col=(i===1&&/^live$/i.test(s(val)))?'0.07 0.45 0.2 rg':
                  (i===1&&/^offline$/i.test(s(val)))?'0.7 0.15 0.12 rg':
                  (i===1&&/^empty$/i.test(s(val)))?'0.57 0.25 0.05 rg':'0 0 0 rg';
          ops.push(col+' BT /F'+(i===1?'2':'1')+' 9.5 Tf '+(cx+5)+' '+(y+4)+' Td ('+
            pdfEsc2(trunc(val,max))+') Tj ET');
          cx+=cols[i];
        });
        ops.push('0.72 0.79 0.75 RG 0.5 w '+M+' '+y+' m '+(W-M)+' '+y+' l S');
      });
      var vx=M;
      cols.forEach(function(cw){ops.push('0.72 0.79 0.75 RG 0.5 w '+vx+' '+(H-102)+' m '+vx+' '+y+' l S');vx+=cw;});
      ops.push('0.72 0.79 0.75 RG 0.5 w '+vx+' '+(H-102)+' m '+vx+' '+y+' l S');
      pages.push(ops);
    }
  }
  /* Summary page */
  var ops=[];
  headerBlock(ops,'AinV Solution Site Report — '+name,
    'Date: '+date+(rec.location?'    Location: '+rec.location:'')+
    '    Channels: '+layTot.capacity+'    Added: '+layTot.added+'    Live: '+layTot.live+
    '    Offline: '+layTot.offline+'    Empty: '+layTot.empty+
    '    NVRs: '+sum.nvrCount+'    Duplicate: '+sum.duplicate+'    Same IP: '+sum.sameIp);
  var y=H-110;
  ops.push('BT /F2 13 Tf '+M+' '+y+' Td (Summary by NVR) Tj ET');y-=26;
  var sheads=['NVR','Channels','Added','Live','Offline','Empty','Notes'];
  function noteFor(L){return L.offline?L.offline+' camera(s) need checking':
    (L.empty?L.empty+' channel(s) empty':'All channels live');}
  var scols=autoCols(nvrNames.map(function(n){
    var L=layouts[n];
    return [n,L.capacity,L.added,L.live,L.offline,L.empty,noteFor(L)];
  }),sheads,[0,6]);
  var x=M;
  ops.push('0.043 0.42 0.31 rg '+M+' '+(y-18)+' '+(W-2*M)+' 18 re f 1 1 1 rg');
  sheads.forEach(function(h,i){ops.push('BT /F2 10 Tf '+(x+5)+' '+(y-13)+' Td ('+pdfEsc2(h)+') Tj ET');x+=scols[i];});
  ops.push('0 0 0 rg');y-=18;
  nvrNames.forEach(function(n,ri){
    var L=layouts[n];
    var rh=17;y-=rh;
    if(ri%2===1)ops.push('0.918 0.957 0.941 rg '+M+' '+y+' '+(W-2*M)+' '+rh+' re f');
    var vals=[n,L.capacity,L.added,L.live,L.offline,L.empty,noteFor(L)];
    var cx=M;
    vals.forEach(function(v,i){
      if(i>=3&&i<=5&&v){var bg=i===3?'0.863 0.988 0.906 rg':i===4?'0.996 0.886 0.886 rg':'0.996 0.953 0.780 rg';
        ops.push(bg+' '+cx+' '+y+' '+scols[i]+' '+rh+' re f');}
      var col=i===3?'0.07 0.45 0.2 rg':(i===4&&L.offline?'0.7 0.15 0.12 rg':
        (i===5&&L.empty?'0.57 0.25 0.05 rg':'0 0 0 rg'));
      ops.push(col+' BT /F'+(i===0?'2':'1')+' 10.5 Tf '+(cx+5)+' '+(y+6)+' Td ('+pdfEsc2(v)+') Tj ET');
      cx+=scols[i];
    });
    ops.push('0.72 0.79 0.75 RG 0.5 w '+M+' '+y+' m '+(W-M)+' '+y+' l S');
  });
  var rh2=19;y-=rh2;
  ops.push('0.85 0.92 0.83 rg '+M+' '+y+' '+(W-2*M)+' '+rh2+' re f');
  ['Total',layTot.capacity,layTot.added,layTot.live,layTot.offline,layTot.empty,'Green = Live, Red = Offline, Yellow = Empty'].forEach(function(v,i){
    var cx=M+scols.slice(0,i).reduce(function(a,b){return a+b;},0);
    ops.push('0 0 0 rg BT /F2 11 Tf '+(cx+5)+' '+(y+7)+' Td ('+pdfEsc2(v)+') Tj ET');
  });
  if(rec.notes)ops.push('BT /F1 10 Tf '+M+' '+(y-28)+' Td (Notes: '+pdfEsc2(trunc(rec.notes,110))+') Tj ET');
  pages.push(ops);
  /* One section per NVR, each starting on its own page */
  nvrNames.forEach(function(n){
    var L=layouts[n];
    var rows=L.rows.map(function(c){
      return [c.channel,c.status,c.ip||'N/A',c.name||'N/A',c.model||'N/A',c.serial||'N/A'];
    });
    tablePage(n+' — Cameras','Site: '+name+'    Date: '+date+'    Channels: '+L.capacity+
      '    Added: '+L.added+'    Live: '+L.live+'    Offline: '+L.offline+'    Empty: '+L.empty,rows);
  });
  /* IDF locations page */
  var idfs=idfList(rec);
  if(idfs.length){
    var iops=[],iy=H-110;
    headerBlock(iops,'IDF Locations','Site: '+name+'    Date: '+date+'    IDF: '+idfs.length);
    idfs.forEach(function(x){
      if(iy<90){pages.push(iops);iops=[];iy=H-110;
        headerBlock(iops,'IDF Locations','Site: '+name+'    Date: '+date);}
      iops.push('BT /F2 13 Tf '+M+' '+iy+' Td ('+pdfEsc2(trunc(x.name||'IDF',60))+
        (x.location?' — '+pdfEsc2(trunc(x.location,60)):'')+') Tj ET');iy-=20;
      [['Switch model',x.switchModel],['Switch IP',x.switchIp],['Ports',x.ports],
       ['Cameras / NVR uplink',x.uplink],['Notes',x.notes]].forEach(function(kv){
        if(!kv[1])return;
        iops.push('BT /F1 11 Tf '+(M+14)+' '+iy+' Td ('+pdfEsc2(kv[0]+': '+trunc(kv[1],95))+') Tj ET');iy-=17;
      });
      iy-=12;
    });
    pages.push(iops);
  }
  /* Offline page */
  var off=entries.filter(function(e){return /offline/i.test(e.status||'');});
  tablePage('Offline Cameras','Site: '+name+'    Date: '+date+'    Offline: '+off.length,
    off.map(function(e){return [e.nvr+' / '+e.channel,'Offline',e.ip||'N/A',e.name||'N/A',e.model||'N/A',e.serial||'N/A'];}));
  var emp=[];nvrNames.forEach(function(n){layouts[n].rows.forEach(function(c){
    if(c.status==='Empty')emp.push([n+' / '+c.channel,'Empty','N/A','N/A','N/A','N/A']);});});
  tablePage('Empty Channels','Site: '+name+'    Date: '+date+'    Empty: '+emp.length,emp);
  /* Assemble PDF with page numbers */
  var objs=[];
  function obj(body){objs.push(body);return objs.length;}
  var fontId=obj('<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>');
  var fontBId=obj('<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>');
  var pageIds=[];
  pages.forEach(function(pageOps,pi){
    var stream=pageOps.join('\\n')+'\\n0.35 0.35 0.35 rg BT /F1 9 Tf '+(W/2-40)+' 22 Td (Page '+(pi+1)+' of '+pages.length+') Tj ET'+
      '\\nBT /F1 9 Tf '+M+' 22 Td (AinV Solution — '+pdfEsc2(name)+') Tj ET';
    var contentId=obj('<< /Length '+stream.length+' >>\\nstream\\n'+stream+'\\nendstream');
    pageIds.push(obj('<< /Type /Page /Parent PAGES_ID /MediaBox [0 0 '+W+' '+H+'] '+
      '/Resources << /Font << /F1 '+fontId+' 0 R /F2 '+fontBId+' 0 R >> >> /Contents '+contentId+' 0 R >>'));
  });
  var pagesId=obj('<< /Type /Pages /Kids ['+pageIds.map(function(id){return id+' 0 R';}).join(' ')+'] /Count '+pageIds.length+' >>');
  var catalogId=obj('<< /Type /Catalog /Pages '+pagesId+' 0 R >>');
  var out='%PDF-1.4\\n',offsets=[];
  objs.forEach(function(body,i){
    offsets.push(out.length);
    out+=(i+1)+' 0 obj\\n'+body.replace('PAGES_ID',pagesId+' 0 R')+'\\nendobj\\n';
  });
  var xref=out.length;
  out+='xref\\n0 '+(objs.length+1)+'\\n0000000000 65535 f \\n';
  offsets.forEach(function(o){out+=('0000000000'+o).slice(-10)+' 00000 n \\n';});
  out+='trailer\\n<< /Size '+(objs.length+1)+' /Root '+catalogId+' 0 R >>\\nstartxref\\n'+xref+'\\n%%EOF';
  return new TextEncoder().encode(out);
}

/* ---- Site Vault -> Site Portal (v1.5.12.35) ----
   Vault entries group by site name; each site becomes a Site Portal entry
   with the vault details that fit (device type/name, IP, username, location).
   Passwords are NEVER copied into the plain portal record or any export:
   they stay in the vault, and can be added later in Site Portal Edit with
   the Portal PIN (PIN-encrypted store). collectPending marks the site so
   NVR Collect on site merges into this same entry instead of a duplicate. */
function vaultSiteKey(name){return s(name).toLowerCase().replace(/\\s+/g,' ');}
function cleanVaultCred(v){
  var x=s(v);
  if(!x||x==='-'||/^n\\/?a$/i.test(x)||/^none$/i.test(x)||/^null$/i.test(x))return '';
  return x;
}
function groupVaultSites(entries){
  var groups={},order=[],skipped=0;
  (entries||[]).forEach(function(e){
    var name=s(e&&e.site).replace(/\\s+/g,' ');
    if(!name||/^unknown site$/i.test(name)){skipped++;return;}
    var key=vaultSiteKey(name);
    if(!groups[key]){
      groups[key]={name:name,location:'',devices:[],deviceKeys:{},passwordCount:0,entryCount:0};
      order.push(key);
    }
    var g=groups[key];g.entryCount++;
    if(!g.location&&s(e.location))g.location=s(e.location);
    var user=cleanVaultCred(e.username||e.user||e.login||e.uname||e.userName);
    var pass=cleanVaultCred(e.password||e.pass||e.pwd||e.passwd);
    if(!pass&&Array.isArray(e.passwords))pass=e.passwords.map(cleanVaultCred).filter(Boolean).join(' / ');
    if(pass)g.passwordCount++;
    var dev={deviceType:s(e.deviceType),deviceName:s(e.deviceName),
      ip:normIp(e.ip)||s(e.ip),username:user};
    if(dev.deviceType||dev.deviceName||dev.ip||dev.username){
      var dk=[dev.deviceType,dev.deviceName,dev.ip,dev.username].join('|').toLowerCase();
      if(!g.deviceKeys[dk]){g.deviceKeys[dk]=1;g.devices.push(dev);}
    }
  });
  return {groups:order.map(function(k){
    var g=groups[k];delete g.deviceKeys;return g;}),skipped:skipped};
}
function vaultSiteRecord(group){
  return {name:group.name,location:group.location||'',
    notes:'Created from Site Vault. NVR Collect pending: collect from the NVR on site to add camera details.',
    source:'site-vault',collectPending:true,
    vaultDevices:group.devices||[],
    savedAt:new Date().toISOString(),entries:[],idfs:[],manualScan:null,scanDone:false,
    simulated:false,importedName:'Site Vault',lastSnapshot:null,lastDiff:null,snapshots:{}};
}

var api={CATEGORIES:CATEGORIES,normSerial:normSerial,normMac:normMac,normIp:normIp,
  rowsToEntries:rowsToEntries,parseDelimited:parseDelimited,parseScanText:parseScanText,
  parseXlsxBuffer:parseXlsxBuffer,compare:compare,summaryText:summaryText,toCsv:toCsv,
  filterRows:filterRows,simulatedData:simulatedData,cleanCamName:cleanCamName,
  normalizeSnapshot:normalizeSnapshot,snapshotKey:snapshotKey,channelsToEntries:channelsToEntries,
  compareSnapshots:compareSnapshots,mergeSnapshotWithScan:mergeSnapshotWithScan,snapshotTotals:snapshotTotals,ppmReportRows:ppmReportRows,
  ppmReportCsv:ppmReportCsv,ppmReportExcel:ppmReportExcel,snapshotSummary:snapshotSummary,
  simulatedCollect:simulatedCollect,crc32:crc32,zipStore:zipStore,buildXlsx:buildXlsx,
  totalReportSheets:totalReportSheets,buildTotalReportXlsx:buildTotalReportXlsx,buildSitePdfData:buildSitePdfData,
  channelLayout:channelLayout,entriesLayout:entriesLayout,
  groupVaultSites:groupVaultSites,vaultSiteRecord:vaultSiteRecord,vaultSiteKey:vaultSiteKey,
  normalizeIdf:normalizeIdf,idfList:idfList,mergeIdfs:mergeIdfs,idfSummaryText:idfSummaryText,idfReportRows:idfReportRows,
  parseXlsxSheets:parseXlsxSheets,dedupeEntries:dedupeEntries,idfRowsToSeed:idfRowsToSeed,
  idfStats:idfStats,applyMacTable:applyMacTable,macKey:macKey,idfPortSize:idfPortSize,idfSwitchQty:idfSwitchQty,donutSvg:donutSvg,idfDonutSvg:idfDonutSvg,
  recorderLabel:recorderLabel,entriesLayout:entriesLayout,portSizesText:portSizesText};
if(typeof module!=='undefined'&&module.exports){module.exports=api;}
if(typeof document==='undefined')return;
window.AinViewNvrCompare=api;
api.createSitesFromVault=createSitesFromVault;
api.syncSitesFromVault=createSitesFromVault;
api.syncSiteToVault=syncSiteToVault;
api.createSitesFromVaultUI=createSitesFromVaultUI;

/* ---------------- UI ---------------- */
var STORE_KEY='ainview_nvr_compare_v1';
var state={entries:[],idfs:[],manualScan:null,scanDone:false,simulated:false,importedName:'',siteName:'',result:null,scanSource:'latest scan',view:{kind:'total',value:''},panel:'',page:'main'};
try{
  var saved=JSON.parse(localStorage.getItem(STORE_KEY)||'null');
  if(saved&&Array.isArray(saved.entries)){
    state.entries=saved.entries;state.manualScan=saved.manualScan||null;state.scanDone=!!saved.scanDone;
    state.simulated=!!saved.simulated;state.importedName=saved.importedName||'';state.siteName=saved.siteName||'';
  }
}catch(e){}
function el(id){return document.getElementById(id);}
function persist(){
  try{localStorage.setItem(STORE_KEY,JSON.stringify({entries:state.entries,
    manualScan:state.manualScan,scanDone:state.scanDone,simulated:state.simulated,importedName:state.importedName,siteName:state.siteName}));}catch(e){}
}
function latestScanDevices(){
  var lists=[];
  if(Array.isArray(window.DEV))lists.push(window.DEV);
  if(Array.isArray(window.SCAN)&&window.SCAN!==window.DEV)lists.push(window.SCAN);
  if(Array.isArray(window.scanResultsData))lists.push(window.scanResultsData);
  if(Array.isArray(window.lastDiscoveryDevices))lists.push(window.lastDiscoveryDevices);
  var seen={},out=[];
  lists.forEach(function(list){list.forEach(function(d){
    var n=normDevice(d);
    if(!n.ip&&!normSerial(n.serial)&&!n.mac)return;
    var k=n.ip+'|'+normSerial(n.serial)+'|'+n.mac;
    if(seen[k]){ /* merge identity from discovery into scan row */
      var ex=seen[k];
      if(!ex.serial&&n.serial)ex.serial=n.serial;
      if(!ex.mac&&n.mac)ex.mac=n.mac;
      if(!ex.model&&n.model)ex.model=n.model;
      if(!ex.name&&n.name)ex.name=n.name;
      return;
    }
    seen[k]=n;out.push(n);
  });});
  /* second pass: same IP rows from different sources merge */
  var byIp={},merged=[];
  out.forEach(function(d){
    if(d.ip&&byIp[d.ip]){
      var ex=byIp[d.ip];
      if(!ex.serial&&d.serial)ex.serial=d.serial;
      if(!ex.mac&&d.mac)ex.mac=d.mac;
      if(!ex.model&&d.model)ex.model=d.model;
      if(!ex.name&&d.name)ex.name=d.name;
""";
    }
    private static String js3() {
        return """
      return;
    }
    if(d.ip)byIp[d.ip]=d;
    merged.push(d);
  });
  return merged;
}
function currentScan(){
  if(!state.scanDone)return [];
  if(state.manualScan)return state.manualScan;
  return latestScanDevices();
}
function setStatus(msg,ok){
  var n=el('nvcStatus');
  if(n)n.innerHTML='<span style="color:'+(ok===false?'#f87171':'#22c55e')+'">'+esc(msg)+'</span>';
}
function badge(cat){
  var colors={'Matched Online':'#14532d;color:#bbf7d0','IP Changed':'#713f12;color:#fde68a',
    'On Network Not in NVR':'#1e3a5f;color:#bfdbfe','In NVR Not on Network':'#7f1d1d;color:#fecaca',
    'Duplicate':'#581c87;color:#e9d5ff'};
  return '<span style="background:'+(colors[cat]||'#334155;color:#e2e8f0')+';padding:2px 8px;border-radius:8px;font-size:11px;white-space:nowrap">'+esc(cat)+'</span>';
}
function liveOffline(result,scan){
  var scanDone=state.scanDone&&scan.length;
  /* Live/Offline: compare result after a scan, otherwise the NVR status. */
  var byKey={};
  result.rows.forEach(function(r){
    if(r.nvr&&r.channel)byKey[r.nvr+'|'+r.channel]=r.category;
  });
  var map={};
  state.entries.forEach(function(e){
    var k=e.nvr+'|'+e.channel,cat=byKey[k],st='Unknown';
    if(scanDone&&cat){
      st=(cat==='Matched Online'||cat==='IP Changed')?'Live':'Offline';
    }else if(/^(live|online)$/i.test(e.status||''))st='Live';
    else if(/offline/i.test(e.status||''))st='Offline';
    map[k]=st;
  });
  return map;
}
function detailItems(result,scan){
  var stMap=liveOffline(result,scan),v=state.view;
  if(v.kind==='category'){
    return result.rows.filter(function(r){return r.category===v.value;}).map(function(r){
      return {name:r.name,model:r.model,serial:r.serial,mac:r.mac,
        ip:r.category==='IP Changed'?(r.oldIp+' -> '+r.newIp):(r.newIp||r.ip),
        nvr:r.nvr||'',channel:r.channel||'',where:r.nvr?(r.nvr+(r.channel?' / Ch '+r.channel:'')):'Network',
        note:(r.category==='Duplicate'||r.category==='Same IP')?r.detail:'',matchValue:r.matchValue||'',tag:r.category};
    });
  }
  if(v.kind==='empty'||v.kind==='nvr'||v.kind==='total'){
    var lay=entriesLayout(state.entries),items=[];
    Object.keys(lay.perNvr).sort().forEach(function(n){
      if(v.kind==='nvr'&&n!==v.value)return;
      lay.perNvr[n].rows.forEach(function(c){
        if(c.status!=='Empty')return;
        items.push({name:'Empty channel',model:'',serial:'',mac:'',ip:'',
          nvr:n,channel:c.channel,where:n+' / Ch '+c.channel,tag:'Empty',emptyOnly:true});
      });
    });
    if(v.kind==='empty')return items;
    if(v.kind==='nvr'||v.kind==='total')return detailItemsBase(result,scan).concat(items)
      .sort(function(a,b){return s(a.where).localeCompare(s(b.where),undefined,{numeric:true});});
  }
  return detailItemsBase(result,scan);
}
function detailItemsBase(result,scan){
  var stMap=liveOffline(result,scan),v=state.view;
  var rowByKey={};
  result.rows.forEach(function(r){if(r.nvr&&r.channel)rowByKey[r.nvr+'|'+r.channel]=r;});
  return state.entries.filter(function(e){
    var st=stMap[e.nvr+'|'+e.channel];
    if(v.kind==='live')return st==='Live';
    if(v.kind==='offline')return st==='Offline';
    if(v.kind==='nvr')return e.nvr===v.value;
    return true;
  }).map(function(e){
    var r=rowByKey[e.nvr+'|'+e.channel]||{},st=stMap[e.nvr+'|'+e.channel];
    return {name:e.name||r.name,model:e.model||r.model,serial:e.serial||r.serial,mac:r.mac||e.mac,
      ip:(r.category==='IP Changed')?(r.oldIp+' -> '+r.newIp):(r.newIp||e.ip),
      nvr:e.nvr,channel:e.channel,where:e.nvr+' / Ch '+e.channel,tag:st};
  });
}
function viewTitle(){
  var v=state.view;
  if(v.kind==='total')return 'Total Camera';
  if(v.kind==='live')return 'Live Camera';
  if(v.kind==='offline')return 'Offline Camera';
  if(v.kind==='empty')return 'Empty Channel';
  if(v.kind==='nvr')return v.value+' Camera';
  return v.value;
}
var renderCache={entries:null,scan:null,scanDone:null};
function render(){
  var box=el('nvcResults'),tot=el('nvcTotals'),per=el('nvcPerNvr'),banner=el('nvcSimBanner');
  if(!box)return;
  var scan=currentScan();
  /* compare() over 297 cameras ran on every render/search keystroke;
     reuse it while entries/scan are the same arrays. */
  if(renderCache.entries!==state.entries||renderCache.scan!==scan||
     renderCache.scanDone!==state.scanDone||!state.result){
    state.result=compare(state.entries,scan,{scanDone:state.scanDone});
    renderCache={entries:state.entries,scan:scan,scanDone:state.scanDone};
  }
  var t=state.result.totals,stMap=liveOffline(state.result,scan);
  var live=0,offline=0,perNvr={};
  state.entries.forEach(function(e){
    var st=stMap[e.nvr+'|'+e.channel];
    if(st==='Live')live++;else if(st==='Offline')offline++;
    var g=perNvr[e.nvr]=perNvr[e.nvr]||{total:0,live:0,offline:0};
    if(e.status!=='Empty')g.total++;if(st==='Live')g.live++;else if(st==='Offline')g.offline++;
  });
  if(banner)banner.style.display=state.simulated?'block':'none';
  var saveBlock=el('nvcSaveBlock');
  if(saveBlock)saveBlock.style.display=(state.entries.length||scan.length||lastSnapshot)?'block':'none';
  /* panels: only the selected option is open */
  ['import','collect','scan','report','sites','clear','sitedetail','siteedit'].forEach(function(name){
    var p=el('nvcPanel-'+name);
    if(p)p.style.display=state.page===name?'block':'none';
  });
  /* Site Portal is its own section: title must not say NVR Compare there. */
  var portalPage=(state.page==='sites'||state.page==='sitedetail'||state.page==='siteedit');
  var secTitle=el('nvcSectionTitle');
  if(secTitle)secTitle.textContent=portalPage?'Site Portal':'NVR Compare';
  if(typeof titles!=='undefined')titles.nvrcompare=portalPage?'Site Portal':'NVR Compare';
  var topTitle=el('pageTitle');
  if(topTitle&&typeof currentPage!=='undefined'&&currentPage==='nvrcompare')
    topTitle.textContent=portalPage?'Site Portal':'NVR Compare';
  var mainView=el('nvcView-main'),detailView=el('nvcView-detail');
  if(mainView)mainView.style.display=state.page==='main'?'block':'none';
  if(detailView)detailView.style.display=state.page==='detail'?'block':'none';
  function card(kind,value,label,val,cls){
    var on=state.view.kind===kind&&state.view.value===value;
    return '<button type="button" class="nvc-card '+cls+(on?' nvc-card-on':'')+
      '" data-nvc-kind="'+kind+'" data-nvc-value="'+esc(value)+'">'+
      '<span class="nvc-card-num">'+val+'</span><span class="nvc-card-lb">'+esc(label)+'</span></button>';
  }
  if(tot){
    tot.innerHTML=
      card('total','','Total Camera',entriesLayout(state.entries).total.added,'nvc-c-total')+
      card('live','','Live',live,'nvc-c-live')+
      card('offline','','Offline',offline,'nvc-c-off')+
      card('empty','','Empty Channel',t.empty||0,'nvc-c-empty')+
      card('category','Duplicate','Duplicate',t.duplicate,'nvc-c-dup')+
      card('category','Same IP','Same IP',t.sameIp,'nvc-c-sameip')+
      card('category','IP Changed','IP Changed',state.scanDone?t.ipChanged:'—','nvc-c-ip')+
      card('category','On Network Not in NVR','Not in NVR',state.scanDone?t.notInNvr:'—','nvc-c-net')+
      card('category','In NVR Not on Network','Not on Network',state.scanDone?t.notOnNetwork:'—','nvc-c-miss')+
      (state.scanDone?'':'<p class="nvc-empty" style="grid-column:1/-1;margin:0">Scan not done yet — Live/Offline is from the Excel status.</p>');
  }
  if(per){
    var names=Object.keys(perNvr).sort();
    var layAll=entriesLayout(state.entries);
    per.innerHTML=names.length?names.map(function(name){
      var g=perNvr[name],L=layAll.perNvr[name]||{capacity:g.total,empty:0},on=state.view.kind==='nvr'&&state.view.value===name;
      return '<button type="button" class="nvc-nvr'+(on?' nvc-card-on':'')+
        '" data-nvc-kind="nvr" data-nvc-value="'+esc(name)+'">'+
        '<span class="nvc-nvr-name">'+esc(name)+'</span>'+
        '<span class="nvc-nvr-num">Camera '+g.total+' / '+L.capacity+' ch</span>'+
        '<span class="nvc-nvr-sub">Live '+g.live+' &bull; Offline '+g.offline+' &bull; Empty '+L.empty+'</span></button>';
    }).join(''):'';
  }
  document.querySelectorAll('[data-nvc-kind]').forEach(function(b){
    b.onclick=function(){
      state.view={kind:b.getAttribute('data-nvc-kind'),value:b.getAttribute('data-nvc-value')||''};
      state.page='detail';render();window.scrollTo(0,0);
    };
  });
  var head=el('nvcDetailTitle');
  var q=el('nvcSearch')?s(el('nvcSearch').value).toLowerCase():'';
  var items=detailItems(state.result,scan);
  if(q)items=items.filter(function(it){
    return [cameraTitle(it.nvr,it.channel,it.name),it.name,it.ip,it.serial,it.model,it.where,it.note,it.tag].join(' ').toLowerCase().indexOf(q)>=0;
  });
  if(head)head.textContent=viewTitle()+' ('+items.length+')';
  if(!state.entries.length&&!scan.length){
    box.innerHTML='<p class="nvc-empty">Choose Import Excel or Collect from NVR above.</p>';
    return;
  }
  if(!items.length){box.innerHTML='<p class="nvc-empty">'+(!state.scanDone&&state.view.kind==='category'&&state.view.value!=='Duplicate'&&state.view.value!=='Same IP'?'Scan not done yet. Run Scan Compare first.':'No camera in this section.')+'</p>';return;}
  var cell=function(v){return esc(s(v)||'—');};
  var dKey=state.view.kind+'|'+state.view.value+'|'+q;
  if(detailLimitKey!==dKey){detailLimitKey=dKey;detailLimit=DETAIL_PAGE;}
  var shownItems=items.slice(0,detailLimit);
  box.innerHTML=shownItems.map(function(it){
    var tagCls=it.tag==='Live'?'nvc-tag-live':it.tag==='Empty'?'nvc-tag-empty':(it.tag==='Offline'||it.tag==='In NVR Not on Network')?'nvc-tag-off':
      (it.tag==='Duplicate'||it.tag==='Same IP')?'nvc-tag-dup':'nvc-tag-mid';
    return '<div class="nvc-item'+(it.tag==='Live'?' nvc-item-live':it.tag==='Offline'?' nvc-item-off':it.tag==='Empty'?' nvc-item-empty':'')+'"><div class="nvc-item-top"><b>'+esc(cameraTitle(it.nvr,it.channel,it.name))+'</b>'+
      '<span class="nvc-tag '+tagCls+'">'+esc(it.tag)+'</span></div>'+
      '<div class="nvc-line"><span>IP</span><b>'+cell(it.ip)+'</b></div>'+
      '<div class="nvc-line"><span>Serial</span><b class="nvc-serial">'+cell(it.serial)+'</b></div>'+
      '<div class="nvc-line"><span>Model</span>'+cell(it.model)+'</div>'+
      (it.note?'<div class="nvc-dup-line">'+esc(it.note).replace(it.matchValue?esc(it.matchValue):'\\u0000','<mark>'+esc(it.matchValue)+'</mark>')+'</div>'
        :'<div class="nvc-line"><span>NVR</span>'+cell(it.where)+'</div>')+'</div>';
  }).join('')+(items.length>shownItems.length?
    '<p class="nvc-empty" style="text-align:center">Showing '+shownItems.length+' of '+items.length+'</p>'+
    '<button type="button" class="nvc-btn nvc-btn2" id="nvcDetailMore">Show More</button>':'');
  var dMore=el('nvcDetailMore');
  if(dMore)dMore.onclick=function(){detailLimit+=DETAIL_PAGE;render();};
}
api.render=render;
api.summary=function(){return summaryText(compare(state.entries,currentScan(),{scanDone:state.scanDone}));};
api.open=function(){openCompare();return api.summary();};
api.reportSummary=function(){return lastSnapshot?snapshotSummary(lastSnapshot,lastDiff):'';};
function openCompare(){
  var sec=el('page-nvrcompare')||el('nvrCompareTab');
  if(sec&&sec.id==='page-nvrcompare'&&typeof window.Android!=='undefined'&&typeof window.go==='function'){
    window.go('nvrcompare');
  }else if(sec&&typeof window.tab==='function'){
    window.tab(sec.id,document.querySelector('[data-tab="'+sec.id+'"]'));
    if(sec.style.display==='none')sec.style.display='block';
  }else if(sec){
    document.querySelectorAll('section.page,section.tab').forEach(function(x){x.style.display='none';});
    sec.style.display='block';
  }
  state.page='main';render();
}
function importEntries(entries,name){
  if(!entries.length){setStatus('No NVR entry found. Check the columns: No | Status | IP | Name | Model | Serial Number.',false);return;}
  state.entries=entries;state.importedName=name||'';state.simulated=false;state.manualScan=null;state.scanDone=false;state.panel='';state.page='main';state.view={kind:'total',value:''};
  persist();render();
  var nvrs={};entries.forEach(function(e){nvrs[e.nvr]=1;});
  var lay=entriesLayout(entries).total;
  setStatus(lay.capacity+' channels imported ('+Object.keys(nvrs).join(', ')+'): '+lay.added+
    ' added, '+lay.live+' Live, '+lay.offline+' Offline, '+lay.empty+
    ' Empty. The list is saved only on this device.');
}
function readFile(file){
  if(!file)return;
  setStatus('Reading file: '+file.name+' ...');
  var done=function(buf){
    if(/\\.xlsx$|\\.xlsm$/i.test(file.name)){
      parseXlsxBuffer(buf).then(function(entries){importEntries(entries,file.name);})
        .catch(function(e){setStatus(e.message||'Excel import failed.',false);});
    }else{
      var text=decodeUtf8(new Uint8Array(buf));
      importEntries(parseDelimited(text,el('nvcNvrName')?el('nvcNvrName').value:'NVR 1'),file.name);
    }
  };
  if(file.arrayBuffer){file.arrayBuffer().then(done).catch(function(){setStatus('Could not read the file.',false);});}
  else{
    var r=new FileReader();
    r.onload=function(){done(r.result);};
    r.onerror=function(){setStatus('Could not read the file.',false);};
    r.readAsArrayBuffer(file);
  }
}

/* ---- file download: Android native bridge (verified) / desktop blob ---- */
var dlSeq=0,dlPending={};
function bytesToB64(bytes){
  var bin='',CH=0x8000;
  for(var i=0;i<bytes.length;i+=CH)
    bin+=String.fromCharCode.apply(null,bytes.subarray(i,Math.min(i+CH,bytes.length)));
  return btoa(bin);
}
function blobDownload(filename,bytes,mime){
  try{
    var blob=new Blob([bytes],{type:mime||'application/octet-stream'});
    var a=document.createElement('a');
    a.href=URL.createObjectURL(blob);a.download=filename;
    document.body.appendChild(a);a.click();
    setTimeout(function(){URL.revokeObjectURL(a.href);a.remove();},500);
    return Promise.resolve({ok:true,name:filename,verified:false,
      message:'Download started: '+filename+' (check your Downloads folder)'});
  }catch(e){
    return Promise.resolve({ok:false,name:filename,verified:false,
      message:'Download failed: '+(e&&e.message?e.message:e)});
  }
}
function saveDownload(filename,data,mime){
  /* data: Uint8Array or string. Resolves {ok,name,message,verified}. */
  var bytes=(typeof data==='string')?new TextEncoder().encode(data):data;
  if(window.Android&&typeof Android.saveFileBase64==='function'){
    return new Promise(function(resolve){
      var id='dl'+(++dlSeq)+'_'+Date.now();
      dlPending[id]=resolve;
      window.onFileSaved=function(cbId,ok,name,message){
        var r=dlPending[cbId];if(!r)return;delete dlPending[cbId];
        r({ok:!!ok,name:name||filename,message:message||'',verified:!!ok});
      };
      setTimeout(function(){
        if(dlPending[id]){delete dlPending[id];
          resolve({ok:false,name:filename,verified:false,
            message:'Save timed out. The file was not confirmed in Downloads.'});}
      },30000);
      try{Android.saveFileBase64(id,filename,mime||'application/octet-stream',bytesToB64(bytes));}
      catch(e){delete dlPending[id];
        resolve({ok:false,name:filename,verified:false,message:'Save failed: '+(e&&e.message?e.message:e)});}
    });
  }
  /* Laptop: pywebview/WebView2 silently drops blob a[download] clicks
     ("Download started" but no file, MQB 4 2026-12-21). Save through the
     local server into the real Downloads folder, verified by size. */
  if(window.fetch&&/^https?:$/.test(location.protocol)){
    return fetch('/api/download/save',{method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({filename:filename,base64:bytesToB64(bytes)})})
    .then(function(r){return r.json();})
    .then(function(d){
      if(d&&d.ok&&d.verified)return {ok:true,name:d.name,path:d.path,
        bytes:d.bytes,verified:true,
        message:'Saved to Downloads/'+d.name+' ('+d.bytes+' bytes)'};
      return {ok:false,name:filename,verified:false,
        message:(d&&d.error)||'Save failed. The file was not saved.'};
    })
    .catch(function(){return blobDownload(filename,bytes,mime);});
  }
  return blobDownload(filename,bytes,mime);
}
function reportSaved(res,what){
  if(res.ok&&res.verified){
    setStatus(what+' saved to Downloads/'+res.name+
      (res.bytes?' ('+res.bytes+' bytes)':'')+'.');
    var n=el('nvcStatus');
    if(n&&res.path&&window.fetch){
      var b=document.createElement('button');
      b.type='button';b.className='nvc-tool';b.style.marginLeft='8px';
      b.textContent='Open Downloads Folder';
      b.onclick=function(){fetch('/api/download/open-folder',{method:'POST'})
        .catch(function(){});};
      n.appendChild(b);
    }
  }
  else if(res.ok)setStatus(res.message);
  else setStatus(res.message||(what+' could not be saved.'),false);
}
if(typeof window!=='undefined')window.ainvSaveDownload=saveDownload;
/* ---- clear current data + saved sites ---- */
var SITES_KEY='ainview_nvr_sites_v1';
/* Parsed-sites cache: renderSites used to JSON.parse the whole portal
   (147 sites, some with 297 cameras) on every render and every search
   keystroke. The raw string is compared, so an outside change is still
   picked up; storeSites refreshes the cache. */
var sitesCacheRaw=null,sitesCacheObj=null;
/* IDF seed: imported on-device from a private JSON file (Site Portal
   menu > Import IDF), applied once per site when it has no IDF saved
   yet. Never overwrites an IDF edited on a site visit. Locations
   only - no credentials, and no site data in the public app. */
var IDF_SEED={}; /* private site data is imported on-device, never baked into the public app */
function applyIdfSeed(all){
  var byKey={},changed=false,done={};
  try{done=JSON.parse(localStorage.getItem('ainv_idf_seed_v1')||'{}');}catch(e){}
  Object.keys(all).forEach(function(n){byKey[n.trim().toLowerCase()]=n;});
  var seedData={};try{seedData=JSON.parse(localStorage.getItem('ainv_idf_seed_data_v1')||'{}');}catch(e){}
  var seedAll={};Object.keys(IDF_SEED).forEach(function(k){seedAll[k]=IDF_SEED[k];});
  Object.keys(seedData).forEach(function(k){seedAll[k]=seedData[k];});
  Object.keys(seedAll).forEach(function(site){
    if(done[site.trim().toLowerCase()])return;
    done[site.trim().toLowerCase()]=1;changed=true;
    var name=byKey[site.trim().toLowerCase()];
    if(!name){name=site;all[name]={name:site,entries:[],idfs:[],
      collectPending:true,savedAt:new Date().toISOString()};byKey[site.trim().toLowerCase()]=name;}
    var rec=all[name];
    if(!(rec.idfs||[]).length){
      var seedVal=seedAll[site];
      rec.idfs=Array.isArray(seedVal)?seedVal.map(function(x){
        return {name:x.name||'IDF',location:x.location||'',switchModel:x.switchModel||'',
          switchIp:x.switchIp||'',ports:x.ports||'',uplink:x.uplink||'',
          notes:x.notes||'From earlier site data'};})
        :[{name:'IDF',location:seedVal,switchModel:'',
        switchIp:'',ports:'',uplink:'',notes:'From earlier site data'}];
      changed=true;
    }
  });
  try{localStorage.setItem('ainv_idf_seed_v1',JSON.stringify(done));}catch(e){}
  return changed;
}
function importIdfSeedData(obj){
  var seed=(obj&&obj.idf&&typeof obj.idf==='object')?obj.idf:obj;
  if(!seed||typeof seed!=='object')return 0;
  var clean={};Object.keys(seed).forEach(function(k){
    if(typeof seed[k]==='string'&&seed[k].trim())clean[k.trim()]=seed[k].trim();
    else if(Array.isArray(seed[k])&&seed[k].length)clean[k.trim()]=seed[k];});
  if(!Object.keys(clean).length)return 0;
  try{localStorage.setItem('ainv_idf_seed_data_v1',JSON.stringify(clean));
    localStorage.removeItem('ainv_idf_seed_v1');}catch(e){}
  sitesCacheRaw=null;sitesCacheObj=null;
  var all=loadSites();storeSites(all);
  return Object.keys(clean).length;
}

/* IDF Excel/CSV rows: Site | IDF Name | IDF Location | Switch Model |
   Switch IP | Ports | Cameras / NVR Uplink | Notes */
function idfRowsToSeed(rows){
  rows=(rows||[]).filter(function(r){return r&&r.some(function(c){return s(c)!=='';});});
  var headerIdx=-1,fields=null;
  for(var i=0;i<Math.min(rows.length,12);i++){
    var f=rows[i].map(function(c){
      var h=s(c).toLowerCase().replace(/[^a-z0-9]+/g,' ').trim();
      var map={'site':'site','site name':'site','idf name':'name','idf':'name',
        'idf location':'location','location':'location',
        'switch model':'switchModel','switch ip':'switchIp','ports':'ports',
        'cameras nvr uplink':'uplink','uplink':'uplink','notes':'notes','note':'notes',
        'switch quantity':'switchQty','switch qty':'switchQty','quantity':'switchQty'};
      return map[h]||'';});
    if(f.indexOf('site')>=0&&f.indexOf('location')>=0){headerIdx=i;fields=f;break;}
  }
  if(headerIdx<0)return {};
  var seed={};
  for(var r=headerIdx+1;r<rows.length;r++){
    var e={};
    fields.forEach(function(fld,idx){if(fld&&!e[fld])e[fld]=s(rows[r][idx]);});
    if(!e.site||!e.location)continue;
    (seed[e.site]=seed[e.site]||[]).push({name:e.name||'IDF',location:e.location,
      switchModel:e.switchModel||'',switchIp:e.switchIp||'',ports:e.ports||'',
      uplink:e.uplink||'',notes:e.notes||'',switchQty:parseInt(e.switchQty,10)||0});
  }
  return seed;
}
function importIdfFile(file){
  if(!file)return;
  var done=function(n){
    renderSites();
    setStatus(n?('IDF imported for '+n+' site(s). Open a site in Site Portal to see IDF Locations.')
      :'No IDF data found in that file. Columns: Site | IDF Name | IDF Location | Switch Model | Switch IP | Ports | Notes.',!!n);
  };
  var fail=function(e){setStatus('IDF import failed: '+(e&&e.message?e.message:e),false);};
  if(/\\.xlsx$|\\.xlsm$/i.test(file.name)){
    file.arrayBuffer().then(parseXlsxSheets).then(function(sheets){
      var seed={};
      sheets.forEach(function(sh){
        var part=idfRowsToSeed(sh.rows);
        Object.keys(part).forEach(function(k){seed[k]=(seed[k]||[]).concat(part[k]);});
      });
      done(importIdfSeedData(seed));
    }).catch(fail);
  }else{
    var reader=new FileReader();
    reader.onload=function(){
      try{
        var text=String(reader.result||'');
        if(/\\.json$/i.test(file.name)||/^\\s*\\{/.test(text))
          done(importIdfSeedData(JSON.parse(text||'{}')));
        else{
          var rows=text.split(/\\r\\n|\\r|\\n/).filter(function(l){return s(l)!=='';})
            .map(splitDelimitedLine);
          done(importIdfSeedData(idfRowsToSeed(rows)));
        }
      }catch(e){fail(e);}
    };
    reader.readAsText(file);
  }
}

/* Site Memory merged into Site Portal: notes from the old
   netvora_memory store move into each site's notesList (deduped,
   nothing lost); IDF-looking notes also fill IDF Locations. */
function mergeMemoryNotes(all){
  var mem=[];
  try{mem=JSON.parse(localStorage.getItem('netvora_memory')||'[]');}catch(e){}
  if(!Array.isArray(mem)||!mem.length)return false;
  var byKey={},changed=false;
  Object.keys(all).forEach(function(n){byKey[n.trim().toLowerCase()]=n;});
  mem.forEach(function(m){
    var site=s(m&&m.site),notes=s(m&&m.notes);
    if(!site||!notes)return;
    var name=byKey[site.toLowerCase()];
    if(!name){name=site;all[name]={name:site,entries:[],idfs:[],
      collectPending:true,savedAt:new Date().toISOString()};
      byKey[site.toLowerCase()]=name;changed=true;}
    var rec=all[name];
    rec.notesList=Array.isArray(rec.notesList)?rec.notesList:[];
    var key=notes.toLowerCase().replace(/\\s+/g,' ');
    if(!rec.notesList.some(function(x){
      return s(x.notes).toLowerCase().replace(/\\s+/g,' ')===key;})){
      rec.notesList.push({notes:notes,date:s(m.date)});changed=true;
    }
    var idfMatch=notes.match(/idf(?:\\s*location)?\\s*[:\\-]?\\s*(.+)/i);
    if(idfMatch&&!(rec.idfs||[]).length){
      rec.idfs=[{name:'IDF',location:idfMatch[1].trim(),switchModel:'',
        switchIp:'',ports:'',uplink:'',notes:'From site note'}];
      changed=true;
    }
  });
  return changed;
}
function loadSites(){
  var raw=null;
  try{raw=localStorage.getItem(SITES_KEY);}catch(e){}
  if(raw!==null&&raw===sitesCacheRaw&&sitesCacheObj)return sitesCacheObj;
  try{var o=JSON.parse(raw||'{}');
    sitesCacheObj=(o&&typeof o==='object')?o:{};}catch(e){sitesCacheObj={};}
  sitesCacheRaw=raw;
  try{var ch1=applyIdfSeed(sitesCacheObj),ch2=mergeMemoryNotes(sitesCacheObj);if(ch1||ch2)storeSites(sitesCacheObj);}catch(e){}
  return sitesCacheObj;
}
function rememberLastSite(name){
  try{if(name)localStorage.setItem('ainview_last_site_name',name);}catch(e){}
}
function storeSites(all){
  /* Verify the write: a swallowed quota error used to show "saved" while
     nothing persisted after reopen (MQB 4, 2026-12-21). */
  try{
    var raw=JSON.stringify(all);
    localStorage.setItem(SITES_KEY,raw);
    if(localStorage.getItem(SITES_KEY)!==raw)return false;
    sitesCacheObj=all;sitesCacheRaw=raw;return true;
  }catch(e){sitesCacheRaw=null;sitesCacheObj=null;return false;}
}

function createSitesFromVault(entries){
  /* Sync, not just create: a new vault site makes a portal site; an existing
     portal site only gains missing details (location, vault devices).
     Collected camera entries/notes are never overwritten or deleted. */
  var grouped=groupVaultSites(entries);
  var all=loadSites(),byKey={};
  Object.keys(all).forEach(function(n){byKey[vaultSiteKey(n)]=n;});
  var created=[],updated=[],existing=[],passwordsSkipped=0,changed=false;
  grouped.groups.forEach(function(g){
    passwordsSkipped+=g.passwordCount||0;
    var key=vaultSiteKey(g.name);
    if(byKey[key]){
      var name=byKey[key],rec=all[name],dirty=false;
      existing.push(name);
      if(!rec.location&&g.location){rec.location=g.location;dirty=true;}
      var have={};
      (rec.vaultDevices||[]).forEach(function(d){
        have[[d.deviceType,d.deviceName,d.ip,d.username].join('|').toLowerCase()]=1;});
      (g.devices||[]).forEach(function(d){
        var dk=[d.deviceType,d.deviceName,d.ip,d.username].join('|').toLowerCase();
        if(!have[dk]){rec.vaultDevices=(rec.vaultDevices||[]).concat([d]);have[dk]=1;dirty=true;}
      });
      if(!(rec.entries||[]).length&&!rec.collectPending){rec.collectPending=true;dirty=true;}
      if(dirty){all[name]=rec;updated.push(name);changed=true;}
      return;
    }
    all[g.name]=vaultSiteRecord(g);
    byKey[key]=g.name;created.push(g.name);changed=true;
  });
  if(changed)storeSites(all);
  renderSites();
  return {created:created,updated:updated,existing:existing,skipped:grouped.skipped,
    passwordsSkipped:passwordsSkipped,totalSites:grouped.groups.length};
}
function syncSiteToVault(name,rec,oldName){
  /* Reverse sync (portal -> vault), only what is safe: site name/location.
     Portal PIN passwords are never written to the vault in plain form.
     Skipped silently when the vault is locked. */
  try{
    var ui=window.NetvoraVaultUI,st=ui&&ui._state;
    if(!st||!st.pin||window.__ainviewSyncing)return null;
    window.__ainviewSyncing=true;
    var res=null;
    if(oldName&&vaultSiteKey(oldName)!==vaultSiteKey(name)&&ui.renameSiteEntries){
      res=ui.renameSiteEntries(oldName,name,rec&&rec.location);
    }else if(ui.ensureSiteEntry){
      res=ui.ensureSiteEntry(name,rec&&rec.location);
    }
    window.__ainviewSyncing=false;
    return res;
  }catch(e){window.__ainviewSyncing=false;return null;}
}
function createSitesFromVaultUI(){
  var st=null;
  try{st=window.NetvoraVaultUI&&window.NetvoraVaultUI._state;}catch(e){}
  if(!st||!st.pin){
    setStatus('Site Vault is locked. Unlock Site Vault with your PIN first, then tap Create from Site Vault again.',false);
    return null;
  }
  var res=createSitesFromVault(st.entries||[]);
  setStatus('Site Portal synced from Site Vault: '+res.created.length+' site(s) created, '+
    res.updated.length+' updated, '+(res.existing.length-res.updated.length)+' already up to date.'+
    (res.passwordsSkipped?' Passwords were not copied; add them in Site Portal Edit with your Portal PIN.':''));
  return res;
}
function clearData(){
  state.entries=[];state.manualScan=null;state.scanDone=false;state.simulated=false;
  state.importedName='';state.siteName='';state.page='main';state.view={kind:'total',value:''};
  lastSnapshot=null;lastDiff=null;
  persist();render();renderReportPreview();
  setStatus('Current data cleared. Saved sites were not deleted. Import or collect the next site.');
}

/* ---- Site passwords: PIN-encrypted, separate store, never in reports ---- */
var SITE_PW_KEY='ainview_site_pw_v1';
function loadSitePwStore(){
  try{var o=JSON.parse(localStorage.getItem(SITE_PW_KEY)||'{}');
    return o&&typeof o==='object'?o:{};}catch(e){return {};}
}
function pinKey(pin,salt){
  return crypto.subtle.importKey('raw',new TextEncoder().encode(pin),'PBKDF2',false,['deriveKey'])
    .then(function(base){
      return crypto.subtle.deriveKey(
        {name:'PBKDF2',salt:salt,iterations:100000,hash:'SHA-256'},
        base,{name:'AES-GCM',length:256},false,['encrypt','decrypt']);});
}
function encryptSitePasswords(site,pin,data){
  if(!window.crypto||!crypto.subtle)return Promise.resolve(false);
  var salt=crypto.getRandomValues(new Uint8Array(16));
  var iv=crypto.getRandomValues(new Uint8Array(12));
  return pinKey(pin,salt).then(function(key){
    return crypto.subtle.encrypt({name:'AES-GCM',iv:iv},key,
      new TextEncoder().encode(JSON.stringify(data)));
  }).then(function(buf){
    var all=loadSitePwStore();
    all[site]={salt:b64encode(salt),iv:b64encode(iv),data:b64encode(new Uint8Array(buf))};
    localStorage.setItem(SITE_PW_KEY,JSON.stringify(all));
    return true;
  }).catch(function(){return false;});
}
function decryptSitePasswords(site,pin){
  var rec=loadSitePwStore()[site];
  if(!rec)return Promise.resolve(null);
  if(!window.crypto||!crypto.subtle)return Promise.resolve(null);
  return pinKey(pin,b64decode(rec.salt)).then(function(key){
    return crypto.subtle.decrypt({name:'AES-GCM',iv:b64decode(rec.iv)},key,b64decode(rec.data));
  }).then(function(buf){return JSON.parse(new TextDecoder().decode(buf));})
    .catch(function(){return null;});
}
function hasSitePasswords(site){return !!loadSitePwStore()[site];}
function mergePasswords(oldData,nvrName,nvrUser,nvrPass,camUser,camPass,perCam){
  var d=oldData||{nvr:{},cameras:{},common:{}};
  d.nvr=d.nvr||{};d.cameras=d.cameras||{};d.common=d.common||{};
  if(nvrPass&&nvrName)d.nvr[nvrName]={user:nvrUser||'admin',pass:nvrPass};
  if(camPass)d.common={user:camUser||'admin',pass:camPass};
  if(perCam)Object.keys(perCam).forEach(function(k){
    if(perCam[k].pass)d.cameras[k]={user:perCam[k].user||camUser||'admin',pass:perCam[k].pass};});
  return d;
}
function savePasswordsFromForm(site,nvrName){
  var pinEl=(el('nvcSitePinCollect')&&el('nvcSitePinCollect').value)?el('nvcSitePinCollect'):state.page==='scan'?el('nvcSitePinScan'):el('nvcSitePin');
  var pin=pinEl?s(pinEl.value):'';
  var nvrUser='',nvrPass='',camUser='',camPass='';
  if(el('nvcPass')&&el('nvcPass').value){
    nvrUser=s(el('nvcUser').value);nvrPass=el('nvcPass').value;
    nvrName=s(el('nvcLabel').value)||nvrName;
  }
  var nu=el('nvcNvrPwUser'),np=el('nvcNvrPw'),cu=el('nvcCamPwUser'),cp=el('nvcCamPw');
  if(np&&np.value){nvrUser=s(nu.value);nvrPass=np.value;}
  if(cp&&cp.value){camUser=s(cu.value);camPass=cp.value;}
  var nus=el('nvcNvrPwUserScan'),nps=el('nvcNvrPwScan'),cus=el('nvcCamPwUserScan'),cps=el('nvcCamPwScan');
  if(nps&&nps.value){nvrUser=s(nus.value);nvrPass=nps.value;}
  if(cps&&cps.value){camUser=s(cus.value);camPass=cps.value;}
  if(!nvrPass&&!camPass)return Promise.resolve(true);
  if(!pin){
    setStatus('Enter a Portal PIN to save passwords encrypted. Passwords were not saved.',false);
    return Promise.resolve(false);
  }
  return decryptSitePasswords(site,pin).then(function(old){
    if(hasSitePasswords(site)&&!old){
      setStatus('Wrong Portal PIN. Passwords were not updated.',false);return false;}
    return encryptSitePasswords(site,pin,
      mergePasswords(old,nvrName||'NVR 1',nvrUser,nvrPass,camUser,camPass,null));
  }).then(function(ok){
    if(ok)setStatus('Site data saved: '+site+'. Passwords saved encrypted with your PIN.');
    return ok;
  });
}
function readIdfFormFields(){
  /* Optional IDF fields on the Collect / Scan Compare / Save blocks:
     filled = added to the site, blank = nothing changes. */
  var sets=[['nvcIdfNameCollect','nvcIdfLocCollect','nvcIdfSwitchCollect'],
    ['nvcIdfNameScan','nvcIdfLocScan','nvcIdfSwitchScan'],
    ['nvcIdfNameMain','nvcIdfLocMain','nvcIdfSwitchMain']];
  for(var i=0;i<sets.length;i++){
    var n=el(sets[i][0]),l=el(sets[i][1]),sw=el(sets[i][2]);
    var name=n?s(n.value):'',loc=l?s(l.value):'',swv=sw?s(sw.value):'';
    if(name||loc||swv){
      var out={name:name||'IDF-1',location:loc,switchModel:'',switchIp:'',
        ports:'',uplink:s(el('nvcLabel')?el('nvcLabel').value:'')||'',notes:''};
      if(/^\\d+\\.\\d+\\.\\d+\\.\\d+$/.test(swv))out.switchIp=swv;else out.switchModel=swv;
      [n,l,sw].forEach(function(x){if(x)x.value='';});
      return out;
    }
  }
  return null;
}
function currentSiteIdfs(siteName){
  var all=loadSites();
  var name=siteName||state.siteName||'';
  var rec=all[name]||Object.keys(all).filter(function(k){
    return k.toLowerCase()===String(name).toLowerCase();}).map(function(k){return all[k];})[0];
  return rec?idfList(rec):(state.idfs||[]);
}
function saveSite(name){
  name=s(name);
  if(!name){setStatus('Enter a site name first, then tap Save Site Data.',false);return false;}
  if(!state.entries.length&&!lastSnapshot){
    setStatus('No data to save yet. Import Excel or collect from an NVR first.',false);return false;}
  var all=loadSites();
  var prev=all[name]||{};
  var siteSnaps={},allSnaps=loadSnapshots();
  Object.keys(allSnaps).forEach(function(k){
    if(k.toLowerCase().indexOf(name.toLowerCase()+'|')===0)siteSnaps[k]=allSnaps[k].slice(-3);});
  /* Merge with previous scan entries: collect must not wipe scan data,
     scan serial/model fills collect entries missing them (MQB 4). */
  var scanByIp={},collectIps={};
  (prev.entries||[]).forEach(function(e){if(e.nvr==='Scan')scanByIp[e.ip]=e;});
  var mergedEntries=state.entries.map(function(e){
    collectIps[e.ip]=1;var sc=scanByIp[e.ip];if(!sc)return e;
    var c=Object.assign({},e);
    ['serial','model','mac','brand'].forEach(function(k){if(!c[k]&&sc[k])c[k]=sc[k];});
    return c;});
  (prev.entries||[]).forEach(function(e){
    if(e.nvr==='Scan'&&!collectIps[e.ip])mergedEntries.push(e);});
  var formIdf=readIdfFormFields();
  all[name]={name:name,location:prev.location||'',notes:prev.notes||'',
    idfs:mergeIdfs(prev.idfs,formIdf?[formIdf]:[]),
    source:prev.source||'',collectPending:false,vaultDevices:prev.vaultDevices||[],
    savedAt:new Date().toISOString(),entries:mergedEntries,
    manualScan:state.manualScan,scanDone:state.scanDone,simulated:state.simulated,
    importedName:state.importedName,lastSnapshot:lastSnapshot,lastDiff:lastDiff,
    snapshots:siteSnaps};
  if(!storeSites(all)){
    /* Storage full: drop snapshot history, keep the site itself. */
    all[name].snapshots={};all[name].lastDiff=null;
    if(!storeSites(all)){
      setStatus('Site could NOT be saved: device storage is full. Delete old saved sites, then tap Save Site Data again.',false);
      return false;
    }
  }
  state.siteName=name;rememberLastSite(name);persist();renderSites();
  syncSiteToVault(name,all[name]);
  setStatus('Site data saved: '+name+' ('+state.entries.length+' cameras).');
  savePasswordsFromForm(name,(state.entries[0]||{}).nvr||'NVR 1');
  return true;
}
function openSite(name){
  var rec=loadSites()[name];
  if(!rec){setStatus('Saved site not found: '+name,false);return false;}
  state.entries=rec.entries||[];state.manualScan=rec.manualScan||null;
  state.scanDone=!!rec.scanDone;state.simulated=!!rec.simulated;
  state.importedName=rec.importedName||'';state.siteName=name;state.idfs=idfList(rec);
  state.page='main';state.view={kind:'total',value:''};
  lastSnapshot=rec.lastSnapshot||null;lastDiff=rec.lastDiff||null;
  if(rec.snapshots){try{localStorage.setItem(SNAP_KEY,JSON.stringify(rec.snapshots));}catch(e){}}
  persist();render();renderReportPreview();window.scrollTo(0,0);
  setStatus('Opened saved site: '+name+' ('+state.entries.length+' cameras).');
  return true;
}
function deleteSite(name){
  var all=loadSites();if(!all[name])return false;
  delete all[name];storeSites(all);
  var pwAll=loadSitePwStore();delete pwAll[name];
  try{localStorage.setItem(SITE_PW_KEY,JSON.stringify(pwAll));}catch(e){}
  renderSites();
  setStatus('Saved site deleted: '+name+'.');
  return true;
}
function siteSnapshots(rec){
  var snaps=[],all=rec.snapshots||{};
  Object.keys(all).forEach(function(k){
    var list=all[k];
    if(Array.isArray(list)&&list.length)snaps.push(list[list.length-1]);
  });
  if(rec.lastSnapshot&&!snaps.some(function(x){
    return snapshotKey(x)===snapshotKey(rec.lastSnapshot);}))snaps.push(rec.lastSnapshot);
  return snaps;
}
/* Light summary for the Site Portal list only: counts in one pass, no
   full compare() per site. Cached per record; savedAt/entry-count in the
   key so an edit or Collect refreshes it. Detail/report pages still use
   the full siteSummary below. */
var siteListSumCache=(typeof WeakMap!=='undefined')?new WeakMap():null;
function siteListSummary(rec){
  var entries=(rec&&rec.entries)||[];
  var key=String(rec&&rec.savedAt||'')+'|'+entries.length;
  if(siteListSumCache&&rec){
    var hit=siteListSumCache.get(rec);
    if(hit&&hit.key===key)return hit.sum;
  }
  var live=0,offline=0,nvrs={},serials={},ips={},dup=0,sameIp=0;
  entries.forEach(function(e){
    if(/^(live|online)$/i.test(e.status||''))live++;
    else if(/offline/i.test(e.status||''))offline++;
    if(e.nvr)nvrs[e.nvr]=1;
    var sn=normSerial(e.serial);
    if(sn)(serials[sn]=serials[sn]||[]).push(e);
    if(e.ip)(ips[e.ip]=ips[e.ip]||[]).push(e);
  });
  /* Same meaning as compare(): duplicate = same-serial groups,
     sameIp = same-IP groups whose serials are not all one non-blank. */
  Object.keys(serials).forEach(function(k){if(serials[k].length>1)dup++;});
  Object.keys(ips).forEach(function(k){
    var g=ips[k];if(g.length<2)return;
    var sers={};g.forEach(function(e){var x=normSerial(e.serial);if(x)sers[x]=1;});
    if(Object.keys(sers).length===1&&g.every(function(e){return normSerial(e.serial);}))return;
    sameIp++;
  });
  var lay=entriesLayout(entries);
  var sum={total:entries.length,live:live,offline:offline,empty:lay.total.empty,
    duplicate:dup,sameIp:sameIp,nvrCount:Object.keys(nvrs).length};
  if(siteListSumCache&&rec)siteListSumCache.set(rec,{key:key,sum:sum});
  return sum;
}
function siteSummary(rec){
  var entries=rec.entries||[],live=0,offline=0,perNvr={};
  entries.forEach(function(e){
    var st=/^(live|online)$/i.test(e.status||'')?'Live':
      (/offline/i.test(e.status||'')?'Offline':'Unknown');
    if(st==='Live')live++;else if(st==='Offline')offline++;
    var g=perNvr[e.nvr]=perNvr[e.nvr]||{total:0,live:0,offline:0};
    if(e.status!=='Empty')g.total++;if(st==='Live')g.live++;else if(st==='Offline')g.offline++;
  });
  var lay=entriesLayout(entries);
  Object.keys(perNvr).forEach(function(n){var L=lay.perNvr[n];
    perNvr[n].capacity=L.capacity;perNvr[n].added=L.added;perNvr[n].empty=L.empty;});
  var result=compare(entries,rec.manualScan||[],{scanDone:!!rec.scanDone});
  return {total:lay.total.added,live:live,offline:offline,empty:lay.total.empty,
    capacity:lay.total.capacity,perNvr:perNvr,
    duplicate:result.totals.duplicate,sameIp:result.totals.sameIp,
    nvrCount:Object.keys(perNvr).length,result:result};
}

function siteFileBase(name){
  return 'ainview-'+String(name).replace(/[^A-Za-z0-9]+/g,'-').toLowerCase()+
    '-report-'+new Date().toISOString().slice(0,10);
}
function downloadSiteExcel(name){
  var rec=loadSites()[name];
  if(!rec){setStatus('Saved site not found: '+name,false);return;}
  var sum=siteSummary(rec);
  var bytes=buildTotalReportXlsx(siteSnapshots(rec),rec.entries||[],sum.result,
    {site:name,simulated:!!rec.simulated,idfs:idfList(rec)});
  setStatus('Saving site Excel report...');
  saveDownload(siteFileBase(name)+'.xlsx',bytes,
    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    .then(function(res){reportSaved(res,'Site Excel report');});
}
function pdfEscape(t){
  return String(t==null?'':t).replace(/[^\\x20-\\x7E]/g,'?')
    .replace(/\\\\/g,'\\\\\\\\').replace(/\\(/g,'\\\\(').replace(/\\)/g,'\\\\)');
}
function buildSitePdf(name,rec){return buildSitePdfData(name,rec,siteSummary(rec));}
function downloadSitePdf(name){
  var rec=loadSites()[name];
  if(!rec){setStatus('Saved site not found: '+name,false);return;}
  setStatus('Saving site PDF report...');
  saveDownload(siteFileBase(name)+'.pdf',buildSitePdf(name,rec),'application/pdf')
    .then(function(res){reportSaved(res,'Site PDF report');});
}
function editSite(name){
  siteListScrollY=window.scrollY||window.pageYOffset||0;
  portalSite=name;state.page='siteedit';render();renderSiteEdit();window.scrollTo(0,0);
}
function renderSiteEdit(){
  var box=el('nvcSiteEdit');if(!box)return;
  var rec=loadSites()[portalSite];
  if(!rec){box.innerHTML='<p class="nvc-empty">Site not found.</p>';return;}
  var h='<label class="nvc-field">Site name<input id="nvcEditName" value="'+esc(portalSite)+'"></label>'+
    '<label class="nvc-field">Location<input id="nvcEditLocation" value="'+esc(rec.location||'')+'" placeholder="e.g. Deira, Dubai"></label>'+
    '<label class="nvc-field">Notes<input id="nvcEditNotes" value="'+esc(rec.notes||'')+'" placeholder="Notes"></label>'+
    '<h3 class="nvc-page-title">Cameras ('+(rec.entries||[]).length+')</h3>';
""";
    }
    private static String js4() {
        return """
  h+=(rec.entries||[]).map(function(e,i){
    var st=/^(live|online)$/i.test(e.status||'')?'Live':'Offline';
    return '<div class="nvc-item"><div class="nvc-line"><span>NVR</span><b>'+
      esc(cameraTitle(e.nvr,e.channel,e.name))+'</b></div>'+
      '<label class="nvc-field">Camera name<input data-nvc-edit-name="'+i+'" value="'+esc(e.name||'')+'"></label>'+
      '<label class="nvc-field">IP<input data-nvc-edit-ip="'+i+'" value="'+esc(e.ip||'')+'" inputmode="decimal"></label>'+
      '<label class="nvc-field">Status<select data-nvc-edit-status="'+i+'">'+
      '<option'+(st==='Live'?' selected':'')+'>Live</option>'+
      '<option'+(st==='Offline'?' selected':'')+'>Offline</option></select></label>'+
      '<label class="nvc-field">IDF (optional)<input data-nvc-edit-idf="'+i+'" value="'+esc(e.idf||'')+'" placeholder="e.g. IDF-1"></label>'+
      '<label class="nvc-field">Switch (optional)<input data-nvc-edit-switch="'+i+'" value="'+esc(e.switchName||'')+'" placeholder="e.g. IDF-1 switch"></label>'+
      '<label class="nvc-field">Switch Port (optional)<input data-nvc-edit-switchport="'+i+'" value="'+esc(e.switchPort||'')+'" placeholder="e.g. 12"></label>'+
      '<label class="nvc-field">Camera password (blank = keep old)<input type="password" autocomplete="off" data-nvc-edit-pw="'+i+'"></label></div>';
  }).join('');
  h+='<h3 class="nvc-page-title">IDF Locations ('+idfList(rec).length+')</h3>'+
    (idfList(rec).length?idfList(rec).map(function(x){
      return '<div class="nvc-item"><b>'+esc(x.name||'IDF')+'</b><div class="nvc-line"><span>Location</span><b>'+
        esc(x.location||'N/A')+'</b></div></div>';}).join('')
      :'<p class="nvc-empty">No IDF location saved. Add it from Site Details.</p>');
  h+='<h3 class="nvc-page-title">Passwords</h3>'+
    '<label class="nvc-field">Portal PIN (needed to save passwords)<input id="nvcEditPin" type="password" inputmode="numeric" autocomplete="off"></label>'+
    '<label class="nvc-field">NVR username<input id="nvcEditNvrUser" value="admin"></label>'+
    '<label class="nvc-field">NVR password (blank = keep old)<input id="nvcEditNvrPw" type="password" autocomplete="off"></label>'+
    '<label class="nvc-field">Camera username<input id="nvcEditCamUser" value="admin"></label>'+
    '<label class="nvc-field">Camera password, all cameras (blank = keep old)<input id="nvcEditCamPw" type="password" autocomplete="off"></label>';
  h+='<button type="button" class="nvc-btn" id="nvcSaveEdit">Save Changes</button>';
  box.innerHTML=h;
  el('nvcSaveEdit').onclick=saveSiteEdit;
}
function saveSiteEdit(){
  var all=loadSites(),rec=all[portalSite];
  if(!rec){setStatus('Saved site not found: '+portalSite,false);return false;}
  var newName=s(el('nvcEditName').value);
  if(!newName){setStatus('Enter a site name first.',false);return false;}
  if(newName!==portalSite&&all[newName]){
    setStatus('A site with this name already exists: '+newName,false);return false;}
  rec.location=s(el('nvcEditLocation').value);
  rec.notes=s(el('nvcEditNotes').value);
  (rec.entries||[]).forEach(function(e,i){
    var n=el('nvcSiteEdit').querySelector('[data-nvc-edit-name="'+i+'"]');
    var ip=el('nvcSiteEdit').querySelector('[data-nvc-edit-ip="'+i+'"]');
    var st=el('nvcSiteEdit').querySelector('[data-nvc-edit-status="'+i+'"]');
    if(n)e.name=s(n.value);
    if(ip)e.ip=s(ip.value);
    if(st)e.status=st.value;
    var idfEl=el('nvcSiteEdit').querySelector('[data-nvc-edit-idf="'+i+'"]');
    if(idfEl)e.idf=s(idfEl.value);
    var swEl=el('nvcSiteEdit').querySelector('[data-nvc-edit-switch="'+i+'"]');
    if(swEl)e.switchName=s(swEl.value);
    var spEl=el('nvcSiteEdit').querySelector('[data-nvc-edit-switchport="'+i+'"]');
    if(spEl)e.switchPort=s(spEl.value);
  });
  rec.name=newName;rec.savedAt=new Date().toISOString();
  if(newName!==portalSite)delete all[portalSite];
  all[newName]=rec;storeSites(all);
  var oldSite=portalSite;portalSite=newName;
  syncSiteToVault(newName,rec,oldSite);
  var pin=s(el('nvcEditPin').value);
  var nvrPass=el('nvcEditNvrPw').value,camPass=el('nvcEditCamPw').value;
  var perCam={};
  (rec.entries||[]).forEach(function(e,i){
    var pw=el('nvcSiteEdit').querySelector('[data-nvc-edit-pw="'+i+'"]');
    if(pw&&pw.value)perCam[e.nvr+'|'+e.channel]={user:s(el('nvcEditCamUser').value),pass:pw.value};
  });
  if(nvrPass||camPass||Object.keys(perCam).length){
    if(!pin){setStatus('Site updated. Enter Portal PIN to save passwords — passwords not saved.',false);
      openSiteDetail(newName);return true;}
    var firstNvr=(rec.entries[0]||{}).nvr||'NVR 1';
    decryptSitePasswords(oldSite,pin).then(function(old){
      if(hasSitePasswords(oldSite)&&!old){
        setStatus('Site updated. Wrong Portal PIN — passwords not updated.',false);
        openSiteDetail(newName);return;}
      var data=mergePasswords(old,firstNvr,s(el('nvcEditNvrUser').value),nvrPass,
        s(el('nvcEditCamUser').value),camPass,perCam);
      encryptSitePasswords(newName,pin,data).then(function(ok){
        if(newName!==oldSite){var pwAll=loadSitePwStore();delete pwAll[oldSite];
          try{localStorage.setItem(SITE_PW_KEY,JSON.stringify(pwAll));}catch(e){}}
        setStatus(ok?'Site updated: '+newName+'. Passwords saved encrypted.':
          'Site updated. Passwords could not be saved encrypted.',!ok);
        openSiteDetail(newName);
      });
    });
    return true;
  }
  setStatus('Site updated: '+newName+'.');
  openSiteDetail(newName);
  return true;
}
var selectedSites={},siteDownloadOpen=false,siteMenuOpen='',siteMenuDl=false,renameSiteName='';
var siteSelectMode=false,siteTopMenuOpen=false,siteCompareBy='',siteCompareNames=[];
var siteSearchQuery='',siteListScrollY=0;
var SITE_PAGE=30,siteListLimit=SITE_PAGE,siteListLimitQuery=null;
var DETAIL_PAGE=60,detailLimit=DETAIL_PAGE,detailLimitKey=null;
function debounce(fn,ms){var t=null;return function(){var a=arguments,self=this;
  if(t)clearTimeout(t);t=setTimeout(function(){t=null;fn.apply(self,a);},ms||160);};}
function selectedSiteNames(){return Object.keys(selectedSites).filter(function(n){return selectedSites[n];});}
function renameSite(oldName,newName){
  newName=s(newName);
  var all=loadSites();
  if(!all[oldName])return false;
  if(!newName){setStatus('Enter a new site name.',false);return false;}
  if(newName!==oldName&&all[newName]){
    setStatus('A site with this name already exists: '+newName,false);return false;}
  if(newName!==oldName){
    all[newName]=all[oldName];all[newName].name=newName;delete all[oldName];
    storeSites(all);
    var pwAll=loadSitePwStore();
    if(pwAll[oldName]){pwAll[newName]=pwAll[oldName];delete pwAll[oldName];
      try{localStorage.setItem(SITE_PW_KEY,JSON.stringify(pwAll));}catch(e){}}
    if(selectedSites[oldName]){selectedSites[newName]=1;delete selectedSites[oldName];}
    if(state.siteName===oldName)state.siteName=newName;
  }
  renameSiteName='';siteMenuOpen='';renderSites();
  syncSiteToVault(newName,all[newName],oldName);
  setStatus('Site renamed: '+newName+'.');
  return true;
}

function compareSites(names,by){
  var all=loadSites(),field=(by==='serial'?'serial':'model');
  var groups={},perSite={},missingSerial={};
  names.forEach(function(name){
    var rec=all[name]||{},entries=rec.entries||[];
    perSite[name]={total:entries.length,values:{}};
    missingSerial[name]=0;
    entries.forEach(function(e){
      var v=s(e[field]);
      if(!v){if(field==='serial')missingSerial[name]++;return;}
      var key=v.toUpperCase();
      var g=groups[key]=groups[key]||{value:v,total:0,sites:{},places:[]};
      g.total++;g.sites[name]=(g.sites[name]||0)+1;
      perSite[name].values[key]=(perSite[name].values[key]||0)+1;
      g.places.push(name+' '+cameraTitle(e.nvr,e.channel,e.name||'Camera'));
    });
  });
  var rows=Object.keys(groups).map(function(k){
    var g=groups[k],inSites=Object.keys(g.sites);
    return {value:g.value,total:g.total,sites:g.sites,places:g.places,
      duplicate:g.total>1,
      missingIn:names.filter(function(n){return !g.sites[n];})};
  }).sort(function(a,b){return b.total-a.total||a.value.localeCompare(b.value);});
  return {by:field,names:names.slice(),perSite:perSite,rows:rows,
    duplicates:rows.filter(function(r){return r.duplicate;}),
    missing:rows.filter(function(r){return r.missingIn.length&&names.length>1;}),
    missingSerial:missingSerial,
    uniqueValues:rows.length};
}
function renderSiteCompare(){
  if(!siteCompareBy||!siteCompareNames.length)return '';
  var r=compareSites(siteCompareNames,siteCompareBy);
  var label=r.by==='serial'?'Serial Number':'Model';
  var h='<div class="nvc-report" id="nvcSiteCompare"><b>Compare by '+label+'</b>'+
    '<span class="nvc-site-meta">'+esc(r.names.join('  vs  '))+'</span>'+
    '<span class="nvc-site-meta">'+r.uniqueValues+' different '+label.toLowerCase()+'s &bull; '+
    r.duplicates.length+' duplicate &bull; '+r.missing.length+' missing in some site</span>';
  if(r.by==='serial'){
    var ms=r.names.map(function(n){return n+': '+r.missingSerial[n];}).join(' \\u2022 ');
    h+='<span class="nvc-site-meta">Cameras with no serial: '+esc(ms)+'</span>';
  }
  h+='<div class="nvc-toolbar nvc-toolbar-compact" style="margin-top:8px">'+
    '<button type="button" class="nvc-tool" id="nvcCompareClose">Close Compare</button></div>';
  function rowHtml(row,tag,tagClass){
    var counts=r.names.map(function(n){return n+': '+(row.sites[n]||0);}).join(' \\u2022 ');
    return '<div class="nvc-item"><div class="nvc-item-top"><b>'+esc(row.value)+'</b>'+
      '<span class="nvc-tag '+tagClass+'">'+tag+'</span></div>'+
      '<div class="nvc-line"><span>Total</span>'+row.total+' camera(s)</div>'+
      '<div class="nvc-line"><span>Sites</span>'+esc(counts)+'</div>'+
      (row.missingIn.length&&r.names.length>1?
        '<div class="nvc-line"><span>Missing</span>Not in '+esc(row.missingIn.join(', '))+'</div>':'')+
      (r.by==='serial'&&row.duplicate?
        '<div class="nvc-line"><span>Where</span>'+esc(row.places.join(' ; '))+'</div>':'')+
      '</div>';
  }
  h+='<h3 class="nvc-page-title" style="font-size:17px;margin-top:10px">Duplicate '+label+'s ('+r.duplicates.length+')</h3>';
  h+=r.duplicates.length?r.duplicates.slice(0,50).map(function(row){
    return rowHtml(row,'Duplicate','nvc-tag-dup');}).join(''):
    '<p class="nvc-empty">No duplicate '+label.toLowerCase()+' found.</p>';
  if(r.names.length>1){
    h+='<h3 class="nvc-page-title" style="font-size:17px;margin-top:10px">Missing in Some Site ('+r.missing.length+')</h3>';
    h+=r.missing.length?r.missing.slice(0,50).map(function(row){
      return rowHtml(row,'Missing','nvc-tag-mid');}).join(''):
      '<p class="nvc-empty">Nothing missing: every '+label.toLowerCase()+' is in all selected sites.</p>';
  }
  return h+'</div>';
}
function openSiteCompare(by){
  var sel=selectedSiteNames();
  if(!sel.length){
    siteSelectMode=true;siteTopMenuOpen=false;renderSites();
    setStatus('Select 2 or more sites first, then Compare by '+(by==='serial'?'Serial':'Model')+'.',false);
    return false;
  }
  siteCompareBy=by;siteCompareNames=sel;siteTopMenuOpen=false;renderSites();
  return true;
}
function siteMatchesQuery(name,rec,q){
  if(!q)return true;
  var hay=[name,(rec&&rec.location)||'',(rec&&rec.notes)||'']
    .concat(((rec&&rec.notesList)||[]).map(function(x){return x.notes;}))
    .concat(idfList(rec).map(idfSummaryText)).join(' ').toLowerCase();
  return q.split(/\\s+/).every(function(w){return hay.indexOf(w)>=0;});
}
function renderSites(fromSearch){
  var box=el('nvcSitesList');if(!box)return;
  /* Search text lives in siteSearchQuery and action re-renders (menu,
     select, download, delete) keep the scroll position, so the filtered
     list stays where the user left it. Only typing in the search box
     re-renders without restoring scroll. */
  var keepY=fromSearch?null:(window.scrollY||window.pageYOffset||0);
  var searchBox=el('nvcSiteSearch');
  if(searchBox&&searchBox.value!==siteSearchQuery)searchBox.value=siteSearchQuery;
  var q=s(siteSearchQuery).trim().toLowerCase();
  var all=loadSites(),names=Object.keys(all).sort()
    .filter(function(n){return siteMatchesQuery(n,all[n],q);});
  Object.keys(selectedSites).forEach(function(n){if(!all[n])delete selectedSites[n];});
  var sel=selectedSiteNames(),one=sel.length===1?sel[0]:'';
  var h='';
  h+='<div class="nvc-toolbar nvc-toolbar-compact" style="align-items:center">'+
    '<button type="button" class="nvc-tool" id="nvcSiteSelectToggle" aria-pressed="'+(siteSelectMode?'true':'false')+'">'+
    (siteSelectMode?'&#9745; Select: On':'&#9744; Select')+'</button>'+
    '<button type="button" class="nvc-tool" id="nvcImportIdfBtn">Import IDF</button>'+
    (siteSelectMode?'<span class="nvc-site-meta" style="flex:1">'+sel.length+' selected</span>':'<span style="flex:1"></span>')+
    '<span class="nvc-menu-wrap"><button type="button" class="nvc-icon-btn" id="nvcSiteTopMenuBtn" title="More" aria-label="More options">&#8942;</button>'+
    (siteTopMenuOpen?
      '<span class="nvc-menu" id="nvcSiteTopMenu">'+
      '<button type="button" data-nvc-top-act="selectall">Select All</button>'+
      '<button type="button" data-nvc-top-act="unselectall">Unselect All</button>'+
      '<button type="button" data-nvc-top-act="create-from-vault">Create from Site Vault</button>'+
      '<button type="button" data-nvc-top-act="import-idf">Import IDF</button>'+
      '<button type="button" data-nvc-top-act="compare-model">Compare by Model</button>'+
      '<button type="button" data-nvc-top-act="compare-serial">Compare by Serial</button>'+
      '<button type="button" class="nvc-menu-del" data-nvc-top-act="delete-selected"'+(sel.length?'':' disabled style="opacity:.4"')+'>Delete Selected'+(sel.length?' ('+sel.length+')':'')+'</button>'+
      '</span>':'')+
    '</span></div><input type="file" id="nvcIdfFile" accept=".xlsx,.xlsm,.csv,.json,application/json" style="display:none">';
  h+=renderSiteCompare();
  if(renameSiteName&&all[renameSiteName]){
    h+='<div class="nvc-report"><b>Rename site</b>'+
      '<label class="nvc-field">New name<input id="nvcRenameInput" value="'+esc(renameSiteName)+'"></label>'+
      '<div class="nvc-toolbar nvc-toolbar-compact">'+
      '<button type="button" class="nvc-tool" id="nvcRenameSave">Save</button>'+
      '<button type="button" class="nvc-tool" id="nvcRenameCancel">Cancel</button></div></div>';
  }
  if(!names.length){
    h+='<p class="nvc-empty">'+(q?
      'No site found for this search.':'No saved sites yet. Save the current data with a site name.')+'</p>';
    box.innerHTML=h;wireSiteToolbar();
    if(keepY!==null&&window.scrollTo)window.scrollTo(window.scrollX||0,keepY);
    return;
  }
  if(siteListLimitQuery!==q){siteListLimitQuery=q;siteListLimit=SITE_PAGE;}
  var shownNames=names.slice(0,siteListLimit);
  h+=shownNames.map(function(name){
    var r=all[name],sum=siteListSummary(r),when=r.savedAt?String(r.savedAt).slice(0,10):'';
    var menu='';
    if(siteMenuOpen===name){
      menu='<div class="nvc-menu" data-nvc-menu="'+esc(name)+'">'+
        '<button type="button" data-nvc-menu-act="open">Open</button>'+
        '<button type="button" data-nvc-menu-act="rename">Rename</button>'+
        '<button type="button" data-nvc-menu-act="edit">Edit</button>'+
        '<button type="button" data-nvc-menu-act="download">Download &#8250;</button>'+
        (siteMenuDl?
          '<button type="button" class="nvc-menu-sub" data-nvc-menu-act="excel">Excel</button>'+
          '<button type="button" class="nvc-menu-sub" data-nvc-menu-act="pdf">PDF</button>':'')+
        '<button type="button" data-nvc-menu-act="load">Load in Compare</button>'+
        '<button type="button" class="nvc-menu-del" data-nvc-menu-act="delete">Delete</button></div>';
    }
    return '<div class="nvc-site-row'+(selectedSites[name]?' nvc-site-sel':'')+'" data-nvc-site-row="'+esc(name)+'">'+
      (siteSelectMode?'<input type="checkbox" class="nvc-site-check" data-nvc-select-site="'+esc(name)+'"'+(selectedSites[name]?' checked':'')+' aria-label="Select site">':'')+
      '<div class="nvc-site-main"><b>'+esc(name)+'</b>'+
      '<span class="nvc-site-meta">'+sum.total+' cameras &bull; '+sum.nvrCount+' NVR &bull; Live '+sum.live+
      ' &bull; Offline '+sum.offline+' &bull; Empty '+sum.empty+' &bull; Duplicate '+sum.duplicate+'</span>'+
      '<span class="nvc-site-meta">Saved '+esc(when)+(r.location?' &bull; '+esc(r.location):'')+
      (r.collectPending?' &bull; <b>NVR Collect pending</b>':'')+'</span>'+
      (idfList(r).length?'<span class="nvc-site-meta">IDF: '+
        esc(idfList(r).map(function(x){return x.name+(x.location?' — '+x.location:'');}).join(' | '))+'</span>':'')+
      '</div>'+
      '<span class="nvc-menu-wrap"><button type="button" class="nvc-icon-btn" data-nvc-menu-site="'+esc(name)+'" title="More" aria-label="More options">&#8942;</button>'+menu+'</span></div>';
  }).join('');
  if(names.length>shownNames.length){
    h+='<p class="nvc-empty" style="text-align:center">Showing '+shownNames.length+' of '+names.length+' sites</p>'+
      '<button type="button" class="nvc-btn nvc-btn2" id="nvcSitesMore">Show More</button>';
  }
  box.innerHTML=h;
  wireSiteToolbar();
  var moreBtn=el('nvcSitesMore');
  if(moreBtn)moreBtn.onclick=function(){siteListLimit+=SITE_PAGE;renderSites();};
  box.querySelectorAll('[data-nvc-select-site]').forEach(function(c){
    c.onclick=function(ev){ev.stopPropagation();};
    c.onchange=function(){
      var n=c.getAttribute('data-nvc-select-site');
      if(c.checked)selectedSites[n]=1;else delete selectedSites[n];
      siteDownloadOpen=false;renderSites();
    };});
  box.querySelectorAll('[data-nvc-menu-site]').forEach(function(b){
    b.onclick=function(ev){
      ev.stopPropagation();
      var n=b.getAttribute('data-nvc-menu-site');
      siteMenuOpen=(siteMenuOpen===n?'':n);siteMenuDl=false;renderSites();};});
  box.querySelectorAll('[data-nvc-menu]').forEach(function(m){
    var name=m.getAttribute('data-nvc-menu');
    m.querySelectorAll('[data-nvc-menu-act]').forEach(function(b){
      b.onclick=function(ev){
        ev.stopPropagation();
        var act=b.getAttribute('data-nvc-menu-act');
        if(act==='open'){siteMenuOpen='';openSiteDetail(name);}
        else if(act==='rename'){renameSiteName=name;siteMenuOpen='';renderSites();
          var inp=el('nvcRenameInput');if(inp){inp.focus();if(inp.select)inp.select();}}
        else if(act==='edit'){siteMenuOpen='';editSite(name);}
        else if(act==='download'){siteMenuDl=!siteMenuDl;renderSites();}
        else if(act==='excel'){siteMenuOpen='';siteMenuDl=false;downloadSiteExcel(name);renderSites();}
        else if(act==='pdf'){siteMenuOpen='';siteMenuDl=false;downloadSitePdf(name);renderSites();}
        else if(act==='load'){siteMenuOpen='';openSite(name);}
        else if(act==='delete'){
          if(b.getAttribute('data-armed')==='1'){
            siteMenuOpen='';delete selectedSites[name];deleteSite(name);
          }else{b.setAttribute('data-armed','1');b.textContent='Tap again to delete';}}
      };});});
  box.querySelectorAll('[data-nvc-site-row]').forEach(function(row){
    row.onclick=function(){
      var n=row.getAttribute('data-nvc-site-row');
      if(siteSelectMode){
        if(selectedSites[n])delete selectedSites[n];else selectedSites[n]=1;
        renderSites();
      }else openSiteDetail(n);
    };});
  if(keepY!==null&&window.scrollTo)window.scrollTo(window.scrollX||0,keepY);
}
function wireSiteToolbar(){
  var names=Object.keys(loadSites()).sort();
  var q=s(siteSearchQuery).trim().toLowerCase();
  var allSites=loadSites();
  var visible=names.filter(function(n){return siteMatchesQuery(n,allSites[n],q);});
  function selectAll(){siteSelectMode=true;visible.forEach(function(n){selectedSites[n]=1;});renderSites();}
  function unselectAll(){selectedSites={};renderSites();}
  var tg=el('nvcSiteSelectToggle');
  if(tg)tg.onclick=function(){
    siteSelectMode=!siteSelectMode;
    if(!siteSelectMode)selectedSites={};
    siteTopMenuOpen=false;renderSites();};
  var mb=el('nvcSiteTopMenuBtn');
  if(mb)mb.onclick=function(ev){ev.stopPropagation();siteTopMenuOpen=!siteTopMenuOpen;renderSites();};
  var menu=el('nvcSiteTopMenu');
  if(menu)menu.querySelectorAll('[data-nvc-top-act]').forEach(function(b){
    b.onclick=function(ev){
      ev.stopPropagation();
      var act=b.getAttribute('data-nvc-top-act'),sel=selectedSiteNames();
      if(act==='selectall'){siteTopMenuOpen=false;selectAll();}
      else if(act==='unselectall'){siteTopMenuOpen=false;unselectAll();}
      else if(act==='create-from-vault'){siteTopMenuOpen=false;createSitesFromVaultUI();}
      else if(act==='import-idf'){siteTopMenuOpen=false;var f=el('nvcIdfFile');if(f)f.click();}
      else if(act==='compare-model')openSiteCompare('model');
      else if(act==='compare-serial')openSiteCompare('serial');
      else if(act==='delete-selected'){
        if(!sel.length)return;
        if(b.getAttribute('data-armed')==='1'){
          sel.forEach(function(n){deleteSite(n);});
          selectedSites={};siteTopMenuOpen=false;siteCompareBy='';siteCompareNames=[];
          renderSites();
          setStatus('Deleted '+sel.length+' saved site(s).');
        }else{b.setAttribute('data-armed','1');b.textContent='Tap again to delete '+sel.length+' site(s)';}}
    };});
  var idfBtn=el('nvcImportIdfBtn');
  if(idfBtn)idfBtn.onclick=function(){var f=el('nvcIdfFile');if(f)f.click();};
  var idfFile=el('nvcIdfFile');
  if(idfFile)idfFile.onchange=function(){
    var file=idfFile.files&&idfFile.files[0];idfFile.value='';
    importIdfFile(file);};
  var cc=el('nvcCompareClose');
  if(cc)cc.onclick=function(){siteCompareBy='';siteCompareNames=[];renderSites();};
  var rs=el('nvcRenameSave'),rc=el('nvcRenameCancel');
  if(rs)rs.onclick=function(){renameSite(renameSiteName,el('nvcRenameInput').value);};
  if(rc)rc.onclick=function(){renameSiteName='';renderSites();};
}
var portalSite='',portalNvr='',portalSelectMode=false,portalSelected={},portalDlOpen=false;
var idfEditIndex=null,portalIdfOpen=null,portalIdfSectionOpen=false; /* null=closed, 'new'=adding, number=editing */
var pwTarget=null,pwShown=null,pwTimer=null;
function hidePassword(){pwTarget=null;pwShown=null;if(pwTimer)clearTimeout(pwTimer);pwTimer=null;}
function askPassword(kind,key,label){
  pwTarget={kind:kind,key:key,label:label};pwShown=null;renderSiteDetail();
  var pin=el('nvcPwPin');if(pin)pin.focus();
}
function unlockPassword(){
  var pin=s(el('nvcPwPin').value);
  if(!pin){setStatus('Enter your Portal PIN.',false);return;}
  decryptSitePasswords(portalSite,pin).then(function(data){
    if(!data){setStatus('Wrong PIN, or no password saved for this site.',false);return;}
    var found=null;
    if(pwTarget.kind==='nvr')found=(data.nvr||{})[pwTarget.key];
    else found=(data.cameras||{})[pwTarget.key]||data.common;
    if(!found||!found.pass){
      setStatus('No password saved for '+pwTarget.label+'. Edit Site to add it.',false);
      hidePassword();renderSiteDetail();return;}
    pwShown={label:pwTarget.label,user:found.user||'admin',pass:found.pass};
    renderSiteDetail();
    if(pwTimer)clearTimeout(pwTimer);
    pwTimer=setTimeout(function(){hidePassword();renderSiteDetail();},20000);
  });
}
function openSiteDetail(name,nvr){
  siteListScrollY=window.scrollY||window.pageYOffset||0;
  portalSite=name;portalNvr=nvr||'';portalSelectMode=false;portalSelected={};portalDlOpen=false;idfEditIndex=null;portalIdfOpen=null;portalIdfSectionOpen=false;hidePassword();
  state.page='sitedetail';render();renderSiteDetail();window.scrollTo(0,0);
}
function deleteSelectedCameras(){
  var all=loadSites(),rec=all[portalSite];if(!rec)return false;
  var keys=Object.keys(portalSelected).filter(function(k){return portalSelected[k];});
  if(!keys.length)return false;
  rec.entries=(rec.entries||[]).filter(function(e){
    return keys.indexOf(e.nvr+'|'+e.channel)<0;});
  rec.savedAt=new Date().toISOString();
  all[portalSite]=rec;storeSites(all);
  portalSelected={};portalSelectMode=false;
  setStatus('Deleted '+keys.length+' camera(s) from '+portalSite+'.');
  renderSiteDetail();
  return true;
}
function renderIdfSection(rec){
  var list=idfList(rec),stats=idfStats(rec);
  function row(k,v){return '<div class="nvc-line"><span>'+esc(k)+'</span><b>'+esc(v)+'</b></div>';}
  /* IDF overview card like Recorder: donut + legend only upfront.
     Full IDF list/detail stays hidden until View is tapped. */
  var showDetails=portalIdfSectionOpen||idfEditIndex!==null;
  var h='<h3 class="nvc-page-title">IDF / Switches</h3>'+
    '<div class="nvc-ov-grid"><div class="nvc-ov-card">'+
    '<div class="nvc-item-top"><b>IDF</b><span class="nvc-tag nvc-tag-mid">'+stats.totalIdf+' IDF</span></div>'+
    '<div class="nvc-ov-body">'+idfDonutSvg(stats)+
    '<div class="nvc-ov-legend">'+
    '<div><i class="nvc-dot" style="background:#16a34a"></i>Cameras on IDF <b>'+stats.assigned+'</b></div>'+
    '<div><i class="nvc-dot" style="background:#9ca3af"></i>Not assigned <b>'+stats.unassigned+'</b></div>'+
    '<div>Switches <b>'+(stats.totalSwitches||'N/A')+'</b></div>'+
    '<div>Ports <b>'+esc(portSizesText(stats))+'</b></div>'+
    '<div class="nvc-site-meta">Cameras '+stats.assigned+' / '+stats.added+'</div></div></div>'+
    '<button type="button" class="nvc-btn" id="nvcIdfView">'+(showDetails?'Hide':'View')+'</button>'+
    '</div></div>';
  if(!showDetails)return h;
  h+='<div class="nvc-report"><b>IDF Details</b>'+
    (stats.unassigned?'<p class="nvc-empty">'+stats.unassigned+' camera(s) not assigned to an IDF yet (N/A) — assign in Edit Site or import an IDF column.</p>':'')+
    (stats.unknownSwitch?'<p class="nvc-empty">'+stats.unknownSwitch+' IDF(s) have no switch details saved yet.</p>':'');
  if(!list.length)h+='<p class="nvc-empty">No IDF location saved yet. Add where each IDF / switch is kept, for example IDF-1, Ground Floor electrical room.</p>';
  h+=stats.perIdf.map(function(p,i){
    var x=p.idf,open=(portalIdfOpen===i);
    var head='<button type="button" class="nvc-idf-head" data-nvc-idf-open="'+i+'">'+
      '<span><b>'+esc(x.name||'IDF')+'</b>'+
      '<span class="nvc-site-meta">'+esc(x.location||'Location N/A')+' &bull; '+
      (p.switchQty?(p.switchQty+' switch'+(p.switchQty>1?'es':'')+(p.portSize?' &bull; '+p.portSize+'-port':'')):'Switch N/A')+
      ' &bull; Cameras '+p.cameras+'</span></span>'+
      '<span class="nvc-site-arrow">'+(open?'&#9662;':'&#8250;')+'</span></button>';
    if(!open)return '<div class="nvc-item">'+head+'</div>';
    return '<div class="nvc-item">'+head+
      row('Location',x.location||'N/A')+row('Switch',x.switchModel||'N/A')+
      row('Qty',p.switchQty||'N/A')+
      row('Ports',x.ports||(p.portSize?p.portSize+'-port':'N/A'))+
      row('Switch IP',x.switchIp||'N/A')+row('Uplink',x.uplink||'N/A')+
      row('Cameras',p.cameras+' (Online '+p.live+' \\u2022 Offline '+p.offline+')')+
      (x.notes?row('Notes',x.notes):'')+
      (p.portList.length?'<b>Switch Ports</b>'+p.portList.map(function(e){
        return '<div class="nvc-line"><span>Port '+esc(e.switchPort)+'</span><b>'+
          esc(recorderCode(e.nvr,e.channel))+' '+esc(cleanCamName(e.name)||'Camera')+
          ' &bull; '+esc(e.ip||'N/A')+' &bull; '+esc(e.status||'')+'</b></div>';}).join('')
        :'<p class="nvc-empty">No switch ports mapped yet. Add Switch Port in Edit Site, import a Port column, or discover below (managed switch only).</p>')+
      '<label class="nvc-field">Switch IP (managed switch)<input id="nvcIdfDiscIp-'+i+'" value="'+esc(x.switchIp||'')+'" placeholder="e.g. 192.168.3.10" inputmode="decimal"></label>'+
      '<label class="nvc-field">SNMP community (not saved)<input id="nvcIdfDiscComm-'+i+'" type="password" autocomplete="off"></label>'+
      '<div class="nvc-toolbar"><button type="button" class="nvc-tool" data-nvc-idf-discover="'+i+'">Discover Ports (SNMP)</button></div>'+
      '<p class="nvc-empty">Auto port discovery needs a managed switch with SNMP on, from the laptop app. Unmanaged switch: port cannot be discovered, add it manually.</p>'+
      (p.cameraList.length?p.cameraList.slice(0,60).map(function(e){
        return '<div class="nvc-line"><span>'+esc(recorderCode(e.nvr,e.channel))+'</span><b>'+
          esc(cleanCamName(e.name)||'Camera')+' \\u2022 '+esc(e.ip||'N/A')+' \\u2022 '+esc(e.status||'')+'</b></div>';
      }).join('')+(p.cameraList.length>60?'<p class="nvc-empty">+'+(p.cameraList.length-60)+' more cameras</p>':'')
        :'<p class="nvc-empty">No cameras assigned to this IDF yet.</p>')+
      '<div class="nvc-toolbar" style="margin-top:8px">'+
      '<button type="button" class="nvc-tool" data-nvc-idf-edit="'+i+'">Edit</button>'+
      '<button type="button" class="nvc-tool nvc-tool-del" data-nvc-idf-del="'+i+'">Delete</button></div></div>';
  }).join('');
  if(idfEditIndex===null){
    h+='<div class="nvc-toolbar" style="margin-top:8px"><button type="button" class="nvc-tool" id="nvcIdfAdd">Add IDF</button></div>';
  }else{
    var cur=(idfEditIndex==='new')?{name:'IDF-'+(list.length+1),location:'',switchModel:'',switchIp:'',ports:'',switchQty:'',uplink:'',notes:''}:(list[idfEditIndex]||{});
    h+='<label class="nvc-field">IDF name<input id="nvcIdfName" value="'+esc(cur.name||'')+'" placeholder="e.g. IDF-1"></label>'+
      '<label class="nvc-field">Location<input id="nvcIdfLocation" value="'+esc(cur.location||'')+'" placeholder="e.g. Ground Floor electrical room"></label>'+
      '<label class="nvc-field">Switch model<input id="nvcIdfSwitchModel" value="'+esc(cur.switchModel||'')+'" placeholder="e.g. Hikvision DS-3E1526P-SI"></label>'+
      '<label class="nvc-field">Switch IP<input id="nvcIdfSwitchIp" value="'+esc(cur.switchIp||'')+'" placeholder="e.g. 192.168.2.10" inputmode="decimal"></label>'+
      '<label class="nvc-field">Ports<input id="nvcIdfPorts" value="'+esc(cur.ports||'')+'" placeholder="e.g. 24-port"></label>'+
      '<label class="nvc-field">Switch quantity<input id="nvcIdfSwitchQty" type="number" min="0" value="'+esc(cur.switchQty||'')+'" placeholder="e.g. 3"></label>'+
      '<label class="nvc-field">Cameras / NVR uplink<input id="nvcIdfUplink" value="'+esc(cur.uplink||'')+'" placeholder="e.g. GF cameras to NVR 1"></label>'+
      '<label class="nvc-field">Notes<input id="nvcIdfNotes" value="'+esc(cur.notes||'')+'" placeholder="Notes (optional)"></label>'+
      '<div class="nvc-toolbar"><button type="button" class="nvc-tool" id="nvcIdfSave">Save IDF</button>'+
      '<button type="button" class="nvc-tool" id="nvcIdfCancel">Cancel</button></div>';
  }
  return h+'</div>';
}
function saveIdfFromForm(){
  var all=loadSites(),rec=all[portalSite];if(!rec)return false;
  var item=normalizeIdf({name:el('nvcIdfName').value,location:el('nvcIdfLocation').value,
    switchModel:el('nvcIdfSwitchModel').value,switchIp:el('nvcIdfSwitchIp').value,
    ports:el('nvcIdfPorts').value,switchQty:el('nvcIdfSwitchQty')?el('nvcIdfSwitchQty').value:0,
    uplink:el('nvcIdfUplink').value,notes:el('nvcIdfNotes').value});
  if(!item.name&&!item.location){
    setStatus('Enter the IDF name or its location first.',false);return false;}
  var list=idfList(rec);
  if(idfEditIndex==='new'||idfEditIndex==null)list.push(item);
  else list[idfEditIndex]=item;
  rec.idfs=list;rec.savedAt=new Date().toISOString();all[portalSite]=rec;
  if(!storeSites(all)){setStatus('IDF could NOT be saved: device storage is full.',false);return false;}
  idfEditIndex=null;
  setStatus('IDF saved: '+portalSite+' — '+idfSummaryText(item)+'.');
  renderSiteDetail();
  return true;
}
function deleteIdf(index){
  var all=loadSites(),rec=all[portalSite];if(!rec)return false;
  var list=idfList(rec),gone=list[index];
  list.splice(index,1);rec.idfs=list;rec.savedAt=new Date().toISOString();
  all[portalSite]=rec;storeSites(all);idfEditIndex=null;
  setStatus('IDF deleted from '+portalSite+(gone?': '+(gone.name||gone.location):'')+'.');
  renderSiteDetail();
  return true;
}
function wireIdfSection(box){
  var view=el('nvcIdfView');
  if(view)view.onclick=function(){portalIdfSectionOpen=!portalIdfSectionOpen;
    if(!portalIdfSectionOpen){portalIdfOpen=null;idfEditIndex=null;}renderSiteDetail();};
  var add=el('nvcIdfAdd');
  if(add)add.onclick=function(){idfEditIndex='new';renderSiteDetail();
    var n=el('nvcIdfLocation');if(n)n.focus();};
  var sv=el('nvcIdfSave');if(sv)sv.onclick=saveIdfFromForm;
  var cn=el('nvcIdfCancel');
  if(cn)cn.onclick=function(){idfEditIndex=null;renderSiteDetail();};
  box.querySelectorAll('[data-nvc-idf-open]').forEach(function(b){
    b.onclick=function(){var i=parseInt(b.getAttribute('data-nvc-idf-open'),10);
      portalIdfOpen=(portalIdfOpen===i?null:i);renderSiteDetail();};});
  box.querySelectorAll('[data-nvc-idf-discover]').forEach(function(b){
    b.onclick=function(){
      var i=parseInt(b.getAttribute('data-nvc-idf-discover'),10);
      var ip=s(el('nvcIdfDiscIp-'+i).value),comm=el('nvcIdfDiscComm-'+i).value;
      if(!ip||!comm){setStatus('Enter switch IP and SNMP community first.',false);return;}
      b.disabled=true;b.textContent='Reading switch MAC table...';
      fetch('/api/switch/mac-table',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({ip:ip,community:comm})}).then(function(r){return r.json();})
      .then(function(res){
        if(!res||res.error)throw new Error(res&&res.error?res.error:'no reply');
        var all=loadSites(),rec=all[portalSite];if(!rec)throw new Error('site not found');
        var idf=idfList(rec)[i]||{};
        var label=idf.switchModel||idf.name||('Switch '+ip);
        var n=applyMacTable(rec.entries||[],res.entries||[],label,idf.name||'');
        if(idf.switchIp!==ip&&rec.idfs&&rec.idfs[i])rec.idfs[i].switchIp=ip;
        rec.savedAt=new Date().toISOString();all[portalSite]=rec;storeSites(all);
        setStatus(n?('Switch ports mapped: '+n+' camera(s) matched by MAC on '+ip+'.')
          :'Switch MAC table read ('+(res.entries||[]).length+' entries) but no camera MAC matched. Scan/collect first so camera MACs are saved.',!!n);
        renderSiteDetail();
      }).catch(function(e){
        setStatus('Port discovery failed: '+(e&&e.message?e.message:e)+
          '. Managed switch + SNMP on + laptop app on same network needed; unmanaged switch cannot be discovered.',false);
        renderSiteDetail();});
    };});
  box.querySelectorAll('[data-nvc-idf-edit]').forEach(function(b){
    b.onclick=function(){idfEditIndex=parseInt(b.getAttribute('data-nvc-idf-edit'),10);
      renderSiteDetail();};});
  box.querySelectorAll('[data-nvc-idf-del]').forEach(function(b){
    b.onclick=function(){
      if(b.getAttribute('data-armed')==='1')
        deleteIdf(parseInt(b.getAttribute('data-nvc-idf-del'),10));
      else{b.setAttribute('data-armed','1');b.textContent='Tap again to delete';}};});
}

function renderNotesSection(rec){
  var list=Array.isArray(rec.notesList)?rec.notesList:[];
  var h='<div class="nvc-report"><b>Site Notes ('+list.length+')</b>';
  h+=list.length?list.map(function(x,i){
    return '<div class="nvc-item"><div class="nvc-line"><span>Note</span><b>'+esc(x.notes)+'</b></div>'+
      (x.date?'<div class="nvc-line"><span>Date</span>'+esc(x.date)+'</div>':'')+
      '<div class="nvc-toolbar" style="margin:6px 0 0"><button type="button" class="nvc-tool nvc-tool-del" data-nvc-note-del="'+i+'">Delete Note</button></div></div>';
  }).join(''):'<p class="nvc-empty">No site notes yet.</p>';
  h+='<label class="nvc-field">Add note<input id="nvcNewNote" placeholder="e.g. IDF location B1, Ground Floor"></label>'+
     '<button type="button" class="nvc-btn" id="nvcAddNote">Save Note</button></div>';
  return h;
}
function wireNotesSection(box){
  var add=el('nvcAddNote');
  if(add)add.onclick=function(){
    var v=s(el('nvcNewNote').value);if(!v)return;
    var all=loadSites(),rec=all[portalSite];if(!rec)return;
    rec.notesList=Array.isArray(rec.notesList)?rec.notesList:[];
    var key=v.toLowerCase().replace(/\\s+/g,' ');
    if(rec.notesList.some(function(x){
      return s(x.notes).toLowerCase().replace(/\\s+/g,' ')===key;})){
      setStatus('Already saved (duplicate prevented).');return;}
    rec.notesList.push({notes:v,date:new Date().toLocaleString()});
    var idfMatch=v.match(/idf(?:\\s*location)?\\s*[:\\-]?\\s*(.+)/i);
    if(idfMatch&&!(rec.idfs||[]).length)
      rec.idfs=[{name:'IDF',location:idfMatch[1].trim(),switchModel:'',
        switchIp:'',ports:'',uplink:'',notes:'From site note'}];
    storeSites(all);renderSiteDetail();setStatus('Site note saved in Site Portal.');
  };
  box.querySelectorAll('[data-nvc-note-del]').forEach(function(b){
    b.onclick=function(){
      if(b.getAttribute('data-armed')!=='1'){
        b.setAttribute('data-armed','1');b.textContent='Tap again to delete';return;}
      var all=loadSites(),rec=all[portalSite];if(!rec)return;
      (rec.notesList||[]).splice(parseInt(b.getAttribute('data-nvc-note-del'),10),1);
      storeSites(all);renderSiteDetail();
    };});
}
function renderSiteDetail(){
  var box=el('nvcSiteDetail');if(!box)return;
  var rec=loadSites()[portalSite];
  if(!rec){box.innerHTML='<p class="nvc-empty">Site not found.</p>';return;}
  var sum=siteSummary(rec),snaps=siteSnapshots(rec);
  var snapByNvr={};snaps.forEach(function(x){snapByNvr[x.nvrName]=x;});
  var nvrNames=Object.keys(sum.perNvr).sort(function(a,b){
    return a.localeCompare(b,undefined,{numeric:true});});
  if(!portalNvr||nvrNames.indexOf(portalNvr)<0)portalNvr=nvrNames[0]||'';
  function row(k,v){return '<div class="nvc-line"><span>'+esc(k)+'</span><b>'+esc(v)+'</b></div>';}
  var selCount=Object.keys(portalSelected).filter(function(k){return portalSelected[k];}).length;
  var h='<div class="nvc-toolbar nvc-toolbar-compact">'+
    '<button type="button" class="nvc-icon-btn" id="nvcPortalEdit" title="Edit" aria-label="Edit">&#9998;</button>'+
    '<button type="button" class="nvc-icon-btn" id="nvcPortalDl" title="Download" aria-label="Download">&#11015;</button>'+
    '<button type="button" class="nvc-icon-btn" id="nvcPortalLoad" title="Load in Compare" aria-label="Load in Compare">&#8646;</button>'+
    '<button type="button" class="nvc-tool" id="nvcPortalSelect">'+(portalSelectMode?'Cancel Select':'Select')+'</button>'+
    (portalSelectMode?'<button type="button" class="nvc-tool nvc-tool-del" id="nvcPortalDelSel"'+(selCount?'':' disabled')+'>Delete Selected'+(selCount?' ('+selCount+')':'')+'</button>':'')+
    '</div>';
  if(portalDlOpen){
    h+='<div class="nvc-toolbar nvc-dlchoice">'+
      '<button type="button" class="nvc-tool" id="nvcPortalReport">Excel</button>'+
      '<button type="button" class="nvc-tool" id="nvcPortalPdf">PDF</button></div>';
  }
  if(pwTarget&&!pwShown){
    h+='<div class="nvc-report"><b>Show Password — '+esc(pwTarget.label)+'</b>'+
      '<label class="nvc-field">Portal PIN<input id="nvcPwPin" type="password" inputmode="numeric" autocomplete="off"></label>'+
      '<div class="nvc-toolbar"><button type="button" class="nvc-tool" id="nvcPwUnlock">Show</button>'+
      '<button type="button" class="nvc-tool" id="nvcPwCancel">Cancel</button></div></div>';
  }
  if(pwShown){
    h+='<div class="nvc-report"><b>'+esc(pwShown.label)+'</b>'+
      row('Username',pwShown.user)+
      '<div class="nvc-line"><span>Password</span><b id="nvcPwValue">'+esc(pwShown.pass)+'</b></div>'+
      '<div class="nvc-toolbar"><button type="button" class="nvc-tool" id="nvcPwCopy">Copy Password</button>'+
      '<button type="button" class="nvc-tool" id="nvcPwHide">Hide</button></div>'+
      '<p class="nvc-empty">Password hides automatically in 20 seconds.</p></div>';
  }
  h+='<div class="nvc-report"><b>'+esc(portalSite)+'</b>'+
    row('Saved',rec.savedAt?String(rec.savedAt).slice(0,10):'N/A')+
    row('Cameras','Added '+sum.total+' of '+sum.capacity+' channels • Live '+sum.live+' • Offline '+sum.offline+' • Empty '+sum.empty)+
    row('NVRs',sum.nvrCount)+
    row('Duplicate',sum.duplicate+' (Same IP '+sum.sameIp+')')+
    (rec.location?row('Location',rec.location):'')+
    (rec.collectPending?row('Status','Created from Site Vault — NVR Collect pending'):'')+
    (rec.notes?row('Notes',rec.notes):'')+'</div>';
  if(rec.vaultDevices&&rec.vaultDevices.length){
    h+='<div class="nvc-report"><b>Site Vault Devices ('+rec.vaultDevices.length+')</b>'+
      rec.vaultDevices.map(function(d){
        return '<div class="nvc-line"><span>'+esc(d.deviceName||d.deviceType||'Device')+'</span><b>'+
          esc([d.deviceType,d.ip,d.username].filter(Boolean).join(' • ')||'N/A')+'</b></div>';
      }).join('')+
      '<p class="nvc-empty">Passwords stay in Site Vault. Add them here via Edit with your Portal PIN.</p></div>';
  }
  if(!sum.total){
    h+=renderNotesSection(rec);
    h+=renderIdfSection(rec);
    h+='<p class="nvc-empty">No camera details yet. On site, collect from the NVR (Collect Data from NVR), then Save Site Data with this same site name — details merge into this entry.</p>';
    box.innerHTML=h;
    el('nvcPortalEdit').onclick=function(){editSite(portalSite);};
    el('nvcPortalLoad').onclick=function(){openSite(portalSite);};
    el('nvcPortalDl').onclick=function(){portalDlOpen=!portalDlOpen;renderSiteDetail();};
    el('nvcPortalSelect').onclick=function(){portalSelectMode=!portalSelectMode;portalSelected={};renderSiteDetail();};
    var ex0=el('nvcPortalReport'),pf0=el('nvcPortalPdf');
    if(ex0)ex0.onclick=function(){portalDlOpen=false;downloadSiteExcel(portalSite);renderSiteDetail();};
""";
    }
    private static String js5() {
        return """
    if(pf0)pf0.onclick=function(){portalDlOpen=false;downloadSitePdf(portalSite);renderSiteDetail();};
    wireNotesSection(box);wireIdfSection(box);
    return;
  }
  /* Dahua-style overview: one card per recorder, donut + counts, View
     opens that recorder's full camera list below. */
  h+='<h3 class="nvc-page-title">Recorders ('+nvrNames.length+')</h3>'+
    '<div class="nvc-ov-grid">'+nvrNames.map(function(name){
      var g=sum.perNvr[name],cap=g.capacity||g.total;
      return '<div class="nvc-ov-card"><div class="nvc-item-top"><b>'+esc(recorderLabel(name))+'</b>'+
        '<span class="nvc-tag nvc-tag-mid">'+esc(name)+'</span></div>'+
        '<div class="nvc-ov-body">'+donutSvg(g.live,g.offline,g.empty||0,cap)+
        '<div class="nvc-ov-legend">'+
        '<div><i class="nvc-dot" style="background:#16a34a"></i>Online <b>'+g.live+'</b></div>'+
        '<div><i class="nvc-dot" style="background:#dc2626"></i>Offline <b>'+g.offline+'</b></div>'+
        '<div><i class="nvc-dot" style="background:#9ca3af"></i>Empty <b>'+(g.empty||0)+'</b></div>'+
        '<div class="nvc-site-meta">Added '+g.total+' / '+cap+' ch</div></div></div>'+
        '<button type="button" class="nvc-btn" data-nvc-rec-view="'+esc(name)+'">View</button></div>';
    }).join('')+'</div>';
  h+=renderIdfSection(rec);
  h+=renderNotesSection(rec);
  /* per-NVR tabs: only the opened NVR cameras show */
  h+='<div class="nvc-tabs">'+nvrNames.map(function(name){
    var g=sum.perNvr[name];
    return '<button type="button" class="nvc-tab'+(name===portalNvr?' nvc-tab-on':'')+
      '" data-nvc-portal-nvr="'+esc(name)+'">'+esc(recorderCode(name,'')||name)+
      '<span>Live '+g.live+' &bull; Off '+g.offline+' &bull; Empty '+(g.empty||0)+'</span></button>';
  }).join('')+'</div>';
  var snap=snapByNvr[portalNvr],g=sum.perNvr[portalNvr]||{total:0,live:0,offline:0,empty:0,capacity:0};
  h+='<div class="nvc-report"><b>'+esc(portalNvr)+'</b>'+
    row('Camera',g.total+' / '+(g.capacity||g.total)+' ch • Live '+g.live+' • Offline '+g.offline+' • Empty '+(g.empty||0))+
    (snap?row('Model',(snap.device.model||snap.brand||'N/A')+(snap.device.firmware?' • FW '+snap.device.firmware:''))+
      row('HDD',(snap.storage&&snap.storage.length?
        snap.storage.map(function(x){return x.name+' '+x.health+' '+x.capacityGB+' GB';}).join('; '):'N/A')+
        ' • Backup '+(snap.backupDays==null?'N/A':snap.backupDays+' days'))
     :row('Model / HDD','N/A — collect from NVR to add'))+
    '<div class="nvc-toolbar" style="margin-top:8px"><button type="button" class="nvc-tool" id="nvcShowNvrPw">Show Password</button></div></div>';
  var lay=entriesLayout(rec.entries||[]);
  var rows=(lay.perNvr[portalNvr]?lay.perNvr[portalNvr].rows:[]);
  h+='<h3 class="nvc-page-title" id="nvcRecListTitle">'+esc(recorderLabel(portalNvr))+' Camera ('+rows.length+')</h3>';
  h+=rows.map(function(c){
    var e=(c.status==='Empty')?null:c;
    var st=c.status;
    var key=portalNvr+'|'+c.channel;
    var title=cameraTitle(portalNvr,c.channel,e?e.name:(st==='Empty'?'Empty':'Camera'));
    return '<div class="nvc-item'+(st==='Live'?' nvc-item-live':st==='Offline'?' nvc-item-off':st==='Empty'?' nvc-item-empty':'')+'">'+
      '<div class="nvc-item-top">'+
      (portalSelectMode&&e?'<input type="checkbox" class="nvc-site-check" data-nvc-select-cam="'+esc(key)+'"'+(portalSelected[key]?' checked':'')+' aria-label="Select camera">':'')+
      '<b>'+esc(title)+'</b>'+
      '<span class="nvc-tag '+(st==='Live'?'nvc-tag-live':st==='Offline'?'nvc-tag-off':st==='Empty'?'nvc-tag-empty':'nvc-tag-mid')+'">'+st+'</span></div>'+
      '<div class="nvc-line"><span>IP</span><b>'+esc(e&&e.ip?e.ip:'N/A')+'</b></div>'+
      '<div class="nvc-line"><span>Serial</span><b class="nvc-serial">'+esc(e&&e.serial?e.serial:'N/A')+'</b></div>'+
      '<div class="nvc-line"><span>Model</span>'+esc(e&&e.model?e.model:'N/A')+'</div>'+
      '<div class="nvc-line"><span>NVR</span>'+esc(portalNvr+' / Ch '+c.channel)+'</div>'+
      '<div class="nvc-line"><span>IDF</span>'+esc(e&&e.idf?e.idf:'N/A')+'</div>'+
      '<div class="nvc-line"><span>Switch</span>'+esc(e&&e.switchName?e.switchName:'N/A')+'</div>'+
      '<div class="nvc-line"><span>Port</span><b>'+esc(e&&e.switchPort?e.switchPort:'N/A')+'</b></div>'+
      (e?'<div class="nvc-toolbar" style="margin:6px 0 0"><button type="button" class="nvc-tool" data-nvc-show-pw="'+esc(key)+'" data-nvc-pw-label="'+esc(title)+'">Show Password</button></div>':'')+
      '</div>';
  }).join('');
  box.innerHTML=h;
  box.querySelectorAll('[data-nvc-portal-nvr]').forEach(function(b){
    b.onclick=function(){
      portalNvr=b.getAttribute('data-nvc-portal-nvr');
      portalSelected={};renderSiteDetail();window.scrollTo(0,0);};});
  box.querySelectorAll('[data-nvc-rec-view]').forEach(function(b){
    b.onclick=function(){portalNvr=b.getAttribute('data-nvc-rec-view');
      portalSelected={};renderSiteDetail();
      var t=el('nvcRecListTitle');if(t&&t.scrollIntoView)t.scrollIntoView();};});
  box.querySelectorAll('[data-nvc-select-cam]').forEach(function(c){
    c.onchange=function(){
      var k=c.getAttribute('data-nvc-select-cam');
      if(c.checked)portalSelected[k]=1;else delete portalSelected[k];
      renderSiteDetail();};});
  el('nvcPortalEdit').onclick=function(){editSite(portalSite);};
  el('nvcPortalLoad').onclick=function(){openSite(portalSite);};
  el('nvcPortalDl').onclick=function(){portalDlOpen=!portalDlOpen;renderSiteDetail();};
  el('nvcPortalSelect').onclick=function(){
    portalSelectMode=!portalSelectMode;portalSelected={};renderSiteDetail();};
  var ds=el('nvcPortalDelSel');
  if(ds)ds.onclick=function(){
    if(ds.getAttribute('data-armed')==='1')deleteSelectedCameras();
    else{ds.setAttribute('data-armed','1');ds.textContent='Tap again to delete';}};
  var snp=el('nvcShowNvrPw');
  if(snp)snp.onclick=function(){askPassword('nvr',portalNvr,portalNvr);};
  box.querySelectorAll('[data-nvc-show-pw]').forEach(function(b){
    b.onclick=function(){askPassword('camera',b.getAttribute('data-nvc-show-pw'),
      b.getAttribute('data-nvc-pw-label'));};});
  var un=el('nvcPwUnlock');if(un)un.onclick=unlockPassword;
  var ca=el('nvcPwCancel');if(ca)ca.onclick=function(){hidePassword();renderSiteDetail();};
  var hd=el('nvcPwHide');if(hd)hd.onclick=function(){hidePassword();renderSiteDetail();};
  var cp=el('nvcPwCopy');
  if(cp)cp.onclick=function(){
    var v=pwShown?pwShown.pass:'';
    if(navigator.clipboard&&navigator.clipboard.writeText)
      navigator.clipboard.writeText(v).then(function(){setStatus('Password copied.');});
    else setStatus('Copy not available here. Long-press the password to copy.',false);
  };
  var ex=el('nvcPortalReport'),pf=el('nvcPortalPdf');
  if(ex)ex.onclick=function(){portalDlOpen=false;downloadSiteExcel(portalSite);renderSiteDetail();};
  if(pf)pf.onclick=function(){portalDlOpen=false;downloadSitePdf(portalSite);renderSiteDetail();};
  wireNotesSection(box);wireIdfSection(box);
}
api.openPortal=function(){openCompare();state.page='sites';render();renderSites();};
window.__ainvOpenPortal=api.openPortal;
api.openSiteDetail=openSiteDetail;api.siteSummary=siteSummary;
api.cameraTitle=cameraTitle;api.recorderCode=recorderCode;api.deleteSelectedCameras=deleteSelectedCameras;api.renderSites=renderSites;api.importIdfFile=importIdfFile;api.idfRowsToSeed=idfRowsToSeed;api.mergeMemoryNotes=mergeMemoryNotes;api.parseXlsxBuffer=parseXlsxBuffer;api.dedupeEntries=dedupeEntries;api.siteListSummary=siteListSummary;api.loadSites=loadSites;api.renderSiteDetail=renderSiteDetail;
api.encryptSitePasswords=encryptSitePasswords;api.decryptSitePasswords=decryptSitePasswords;api.hasSitePasswords=hasSitePasswords;
api.editSite=editSite;api.saveSiteEdit=saveSiteEdit;api.renameSite=renameSite;
api.compareSites=compareSites;api.openSiteCompare=openSiteCompare;
api.selectSites=function(names){selectedSites={};(names||[]).forEach(function(n){selectedSites[n]=1;});siteSelectMode=true;renderSites();};
api.selectedSiteNames=selectedSiteNames;
api.downloadSiteExcel=downloadSiteExcel;api.downloadSitePdf=downloadSitePdf;
api.saveIdfFromForm=saveIdfFromForm;api.deleteIdf=deleteIdf;api.renderIdfSection=renderIdfSection;api.siteMatchesQuery=siteMatchesQuery;api.currentSiteIdfs=currentSiteIdfs;
api.buildSitePdf=buildSitePdf;
api.clearData=clearData;api.saveSite=saveSite;api.openSite=openSite;
api.deleteSite=deleteSite;api.listSites=function(){return Object.keys(loadSites()).sort();};
api.saveDownload=saveDownload;api.state=state;
function exportCsv(){
  var result=compare(state.entries,currentScan(),{scanDone:state.scanDone});
  setStatus('Saving CSV report...');
  saveDownload('ainview-nvr-compare-report.csv',toCsv(result,currentSiteIdfs()),'text/csv')
    .then(function(res){reportSaved(res,'CSV report ('+result.rows.length+' rows)');});
}
/* ---- Collect from NVR UI: snapshot store + encrypted password ---- */
var SNAP_KEY='ainview_nvr_snapshots_v1';
var PW_KEY='ainview_nvc_pw_v1';
var DEVICE_KEY='ainview_nvc_device_key_v1';
var lastSnapshot=null,lastDiff=null;
function loadSnapshots(){
  try{var o=JSON.parse(localStorage.getItem(SNAP_KEY)||'{}');return o&&typeof o==='object'?o:{};}
  catch(e){return {};}
}
function saveSnapshot(snap){
  var all=loadSnapshots(),key=snapshotKey(snap);
  var list=Array.isArray(all[key])?all[key]:[];
  var prev=list.length?list[list.length-1]:null;
  list.push(snap);list=list.slice(-10);all[key]=list;
  try{
    var raw=JSON.stringify(all);localStorage.setItem(SNAP_KEY,raw);
    if(localStorage.getItem(SNAP_KEY)!==raw)throw new Error('full');
  }catch(e){
    /* Storage full: keep only the latest snapshot per NVR. */
    Object.keys(all).forEach(function(k){all[k]=all[k].slice(-1);});
    try{localStorage.setItem(SNAP_KEY,JSON.stringify(all));}catch(e2){}
  }
  return prev;
}
function b64encode(bytes){
  var bin='';bytes.forEach(function(b){bin+=String.fromCharCode(b);});
  return btoa(bin);
}
function b64decode(text){
  var bin=atob(text),out=new Uint8Array(bin.length);
  for(var i=0;i<bin.length;i++)out[i]=bin.charCodeAt(i);
  return out;
}
function deviceCryptoKey(){
  if(!window.crypto||!crypto.subtle)return Promise.resolve(null);
  var raw=null;
  try{raw=localStorage.getItem(DEVICE_KEY);}catch(e){}
  if(!raw){
    raw=b64encode(crypto.getRandomValues(new Uint8Array(32)));
    try{localStorage.setItem(DEVICE_KEY,raw);}catch(e){}
  }
  return crypto.subtle.importKey('raw',b64decode(raw),'AES-GCM',false,['encrypt','decrypt'])
    .catch(function(){return null;});
}
/* The password is saved only on this device, AES-GCM encrypted (device key).
   It never goes to chat, Gemini, logs or the repo. */
function rememberPassword(ip,user,pass){
  if(!pass)return Promise.resolve(false);
  return deviceCryptoKey().then(function(key){
    if(!key)return false;
    var iv=crypto.getRandomValues(new Uint8Array(12));
    return crypto.subtle.encrypt({name:'AES-GCM',iv:iv},key,new TextEncoder().encode(pass))
      .then(function(buf){
        var all={};
        try{all=JSON.parse(localStorage.getItem(PW_KEY)||'{}');}catch(e){}
        all[ip+'|'+user]={iv:b64encode(iv),data:b64encode(new Uint8Array(buf))};
        localStorage.setItem(PW_KEY,JSON.stringify(all));
        return true;
      }).catch(function(){return false;});
  });
}
function forgetPassword(ip,user){
  try{
    var all=JSON.parse(localStorage.getItem(PW_KEY)||'{}');
    delete all[ip+'|'+user];
    localStorage.setItem(PW_KEY,JSON.stringify(all));
  }catch(e){}
}
function recallPassword(ip,user){
  var rec=null;
  try{rec=(JSON.parse(localStorage.getItem(PW_KEY)||'{}'))[ip+'|'+user];}catch(e){}
  if(!rec)return Promise.resolve('');
  return deviceCryptoKey().then(function(key){
    if(!key)return '';
    return crypto.subtle.decrypt({name:'AES-GCM',iv:b64decode(rec.iv)},key,b64decode(rec.data))
      .then(function(buf){return new TextDecoder().decode(buf);})
      .catch(function(){return '';});
  });
}
function renderReportPreview(){
  var box=el('nvcReport');
  if(!box)return;
  if(!lastSnapshot){box.innerHTML='';return;}
  var snap=lastSnapshot,t=snapshotTotals(snap);
  function row(k,v){return '<div class="nvc-line"><span>'+esc(k)+'</span><b>'+esc(v)+'</b></div>';}
  var h='<div class="nvc-report"><b>PPM / CRM Report</b>'+
    (snap.simulated?' <span class="nvc-tag nvc-tag-mid">SIMULATED DATA</span>':'')+
    row('Site',snap.site||'—')+
    row('NVR',snap.nvrName+' '+(snap.device.model||snap.brand)+' ('+snap.ip+')')+
    row('Firmware',snap.device.firmware||'—')+
    row('Camera','Total '+t.total+' • Live '+t.online+' • Offline '+t.offline)+
    row('HDD',snap.storage.length?snap.storage.map(function(x){
      return x.name+' '+x.health+' '+x.capacityGB+' GB';}).join('; '):'N/A')+
    row('Backup days',snap.backupDays==null?'N/A':snap.backupDays);
  var previewIdfs=currentSiteIdfs(snap.site);
  if(previewIdfs.length)h+=row('IDF',previewIdfs.map(idfSummaryText).join(' | '));
  if(lastDiff&&(lastDiff.newOffline.length||lastDiff.ipChanged.length||lastDiff.newCameras.length)){
    h+=row('Change','New offline '+lastDiff.newOffline.length+' • IP changed '+
      lastDiff.ipChanged.length+' • New '+lastDiff.newCameras.length);
  }
  box.innerHTML=h+'</div>';
}
function applySnapshot(snap,prevOverride){
  snap=mergeSnapshotWithScan(snap,latestScanDevices());
  var prev=(prevOverride!==undefined)?prevOverride:saveSnapshot(snap);
  lastSnapshot=snap;
  lastDiff=prev?compareSnapshots(prev,snap):null;
  /* Collected channels feed NVR Compare directly (no Excel needed). */
  var entries=channelsToEntries(snap);
  if(entries.length){
    state.entries=state.entries.filter(function(e){return e.nvr!==snap.nvrName;}).concat(entries);
    state.importedName='Collect: '+snap.nvrName+' ('+snap.ip+')';state.manualScan=null;state.scanDone=false;
    state.simulated=!!snap.simulated;
    state.panel='';state.page='report';state.view={kind:'nvr',value:snap.nvrName};
    persist();
  }
  render();renderReportPreview();
  return snap;
}
function collectRequest(payload){
  if(window.Android&&typeof Android.collectNvr==='function'){
    return new Promise(function(resolve,reject){
      var done=false;
      window.onNvrCollect=function(result){
        if(done)return;done=true;
        try{resolve(typeof result==='string'?JSON.parse(result):result);}
        catch(e){reject(new Error('Could not understand the NVR collect response.'));}
      };
      setTimeout(function(){if(!done){done=true;reject(new Error('NVR collect timed out. Check IP/port/network.'));}},120000);
      try{Android.collectNvr(payload.brand,payload.ip,String(payload.port||80),
        payload.user,payload.password,payload.site||'',payload.label||'');}
      catch(e){if(!done){done=true;reject(e);}}
    });
  }
  return fetch('/api/nvr/collect',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify(payload)}).then(function(r){return r.json();});
}
function doCollect(){
  var brand=el('nvcBrand').value,ip=s(el('nvcIp').value),port=parseInt(el('nvcPort').value,10)||80,
      user=s(el('nvcUser').value),pass=el('nvcPass').value,
      site=s(el('nvcSite').value)||(function(){try{return localStorage.getItem('ainview_last_site_name')||'';}catch(e){return '';}})(),label=s(el('nvcLabel').value)||'NVR 1',
      remember=el('nvcRemember').checked;
  if(!ip||!user||!pass){setStatus('Enter the NVR IP, username and admin password.',false);return;}
  setStatus('Collecting data from NVR ('+brand+' '+ip+')...');
  el('nvcCollectBtn').disabled=true;
  collectRequest({brand:brand,ip:ip,port:port,user:user,password:pass,site:site,label:label})
    .then(function(result){
      el('nvcCollectBtn').disabled=false;
      if(!result||!result.ok){
        setStatus((result&&result.message)||'Collect failed.',false);
        return;
      }
      if(remember){
        rememberPassword(ip,user,pass).then(function(ok){
          if(!ok)setStatus('Data collected, but the password could not be saved encrypted (crypto not available).');
        });
      }else forgetPassword(ip,user);
      var snap=applySnapshot(result);
      var saved=false;
      if(site&&!snap.simulated){
        saved=saveSite(site);
        if(saved)setStatus(snapshotSummary(snap,lastDiff)+' Site saved: '+site+
          ' ('+state.entries.length+' cameras, Site Portal).');
      }
      el('nvcPass').value='';
      if(!saved)setStatus(snapshotSummary(snap,lastDiff)+
        (site?'':' Enter a site name and tap Save Site Data to save this site.'));
    })
    .catch(function(e){
      el('nvcCollectBtn').disabled=false;
      setStatus('Collect failed: '+(e&&e.message?e.message:e),false);
    });
}
function downloadText(filename,text,mime){
  return saveDownload(filename,text,mime||'text/plain');
}
function buildPage(){
  if(el('nvrCompareTab')||el('page-nvrcompare'))return;
  var android=!!document.querySelector('aside#sidebar')&&typeof window.Android!=='undefined';
  var sec=document.createElement('section');
  if(android){
    if(typeof titles!=='undefined')titles.nvrcompare='NVR Compare';
    var side=document.querySelector('aside#sidebar');
    if(side&&!side.querySelector('[data-page="nvrcompare"]')){
      var nb=document.createElement('button');
      nb.className='nav';nb.setAttribute('data-page','nvrcompare');
      nb.textContent='NVR Compare';nb.onclick=openCompare;
      side.appendChild(nb);
    }
    sec.id='page-nvrcompare';sec.className='page';
  }else{
    var nav=document.querySelector('nav');
    if(nav&&!nav.querySelector('[data-tab="nvrCompareTab"]')){
      var b=document.createElement('button');
      b.setAttribute('data-tab','nvrCompareTab');b.textContent='NVR Compare';
      b.onclick=openCompare;
      var anchor=nav.querySelector('[data-tab="nvrTab"]');
      if(anchor&&anchor.nextSibling)nav.insertBefore(b,anchor.nextSibling);else nav.appendChild(b);
    }
    sec.id='nvrCompareTab';sec.className='tab';sec.style.display='none';
  }
  sec.innerHTML='<style>.nvc-wrap{max-width:980px;margin:0 auto}.nvc-sub{margin:2px 0 10px;opacity:.75;font-size:13px}.nvc-opts{display:grid;grid-template-columns:repeat(2,1fr);gap:8px;margin:10px 0}@media(min-width:700px){.nvc-opts{grid-template-columns:repeat(4,1fr)}}.nvc-opt{padding:13px 8px;border-radius:12px;border:1px solid #0e7490;background:#0e7490;color:#fff;font-weight:700;font-size:14px;cursor:pointer}.nvc-opt-on{background:#083344;outline:3px solid #22c55e}.nvc-panel{border:1px solid #cfe3d8;border-radius:14px;padding:14px;margin:8px 0;background:#fff;color:#10231b}.nvc-panel h3{margin:0 0 10px}.nvc-field{display:block;margin:0 0 10px;font-size:13px;font-weight:600}.nvc-field input,.nvc-field select,.nvc-field textarea{display:block;width:100%;box-sizing:border-box;margin-top:4px;padding:11px;border:1px solid #b6c9bd;border-radius:10px;font-size:15px;background:#fff;color:#10231b}.nvc-btn{display:block;width:100%;box-sizing:border-box;padding:13px;margin:8px 0;border:0;border-radius:12px;background:#0e7a4f;color:#fff;font-weight:700;font-size:15px;cursor:pointer}.nvc-btn2{background:#e8f1ec;color:#0e3b2e;border:1px solid #b6c9bd}.nvc-check{display:flex;gap:8px;align-items:center;font-size:13px;margin:8px 0}.nvc-cards{display:grid;grid-template-columns:repeat(2,1fr);gap:8px;margin:12px 0}@media(min-width:700px){.nvc-cards{grid-template-columns:repeat(4,1fr)}}.nvc-card{border:0;border-radius:14px;padding:14px 10px;color:#fff;cursor:pointer;text-align:left}.nvc-card-num{display:block;font-size:28px;font-weight:800;line-height:1.1}.nvc-card-lb{display:block;font-size:13px;font-weight:700;opacity:.95}.nvc-card-on{outline:3px solid #f59e0b;outline-offset:2px}.nvc-c-total{background:#0e3b2e}.nvc-c-live{background:#15803d}.nvc-c-off{background:#b91c1c}.nvc-c-empty{background:#a16207}.nvc-c-dup{background:#7e22ce}.nvc-c-ip{background:#b45309}.nvc-c-net{background:#1d4ed8}.nvc-c-miss{background:#475569}.nvc-c-sameip{background:#0f766e}.nvc-nvrs{display:grid;grid-template-columns:repeat(2,1fr);gap:8px;margin:8px 0}@media(min-width:700px){.nvc-nvrs{grid-template-columns:repeat(3,1fr)}}.nvc-nvr{border:1px solid #b6c9bd;border-radius:14px;padding:12px;background:#f2f8f4;color:#10231b;cursor:pointer;text-align:left}.nvc-nvr-name{display:block;font-weight:800;font-size:16px}.nvc-nvr-num{display:block;font-size:20px;font-weight:800;color:#0e7a4f}.nvc-nvr-sub{display:block;font-size:12px;opacity:.8}.nvc-search{width:100%;box-sizing:border-box;padding:11px;border:1px solid #b6c9bd;border-radius:10px;font-size:15px;margin:6px 0 10px}.nvc-item{border:1px solid #d7e3ef;border-radius:12px;padding:10px 12px;margin:0 0 8px;background:#fff;color:#10231b}.nvc-item-top{display:flex;justify-content:space-between;gap:8px;align-items:center;margin-bottom:4px}.nvc-line{display:flex;gap:10px;padding:2px 0;font-size:13px;word-break:break-all}.nvc-line span{flex:0 0 62px;opacity:.65;font-weight:600}.nvc-serial{word-break:break-all}.nvc-tag{padding:2px 8px;border-radius:8px;font-size:11px;font-weight:700;white-space:nowrap}.nvc-dup-line mark{background:#fde68a;color:#581c87;padding:0 3px;border-radius:3px}.nvc-dup-line{margin-top:6px;padding:8px 10px;border-radius:9px;background:#f3e8ff;color:#581c87;font-size:13px;font-weight:700}.nvc-tag-live{background:#dcfce7;color:#166534}.nvc-tag-off{background:#fee2e2;color:#991b1b}.nvc-tag-empty{background:#fef3c7;color:#92400e}.nvc-item-live{background:#f0fdf4;border-color:#86efac}.nvc-item-off{background:#fef2f2;border-color:#fca5a5}.nvc-item-empty{background:#fffbeb;border-color:#fcd34d}.nvc-tag-dup{background:#f3e8ff;color:#6b21a8}.nvc-tag-mid{background:#fef3c7;color:#92400e}.nvc-empty{opacity:.75}.nvc-back{display:inline-block;padding:10px 16px;margin:0 0 10px;border:1px solid #0e7490;border-radius:10px;background:#fff;color:#0e7490;font-weight:800;font-size:15px;cursor:pointer}.nvc-page-title{margin:0 0 10px;font-size:22px}.nvc-report{border:1px solid #cfe3d8;border-radius:12px;padding:12px;background:#f8fbf9;color:#10231b;margin-top:10px}.nvc-toolbar{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 10px}.nvc-tool{flex:1 1 auto;padding:10px 12px;border:1px solid #b6c9bd;border-radius:10px;background:#e8f1ec;color:#0e3b2e;font-weight:800;font-size:14px;cursor:pointer}.nvc-tool:disabled{opacity:.4;cursor:default}.nvc-tool-del{background:#fee2e2;color:#991b1b;border-color:#fca5a5}.nvc-dlchoice .nvc-tool{background:#0e7a4f;color:#fff;border-color:#0e7a4f}.nvc-site-row{display:flex;gap:10px;align-items:center;border:1px solid #d7e3ef;border-radius:12px;padding:10px 12px;margin:0 0 8px;background:#fff;color:#10231b;cursor:pointer}.nvc-site-sel{outline:2px solid #0e7a4f}.nvc-site-check{width:22px;height:22px;flex:0 0 auto;accent-color:#0e7a4f}.nvc-site-main{flex:1;min-width:0}.nvc-site-main b{display:block;font-size:16px}.nvc-site-meta{display:block;font-size:12px;opacity:.75;margin-top:2px}.nvc-site-arrow{font-size:24px;opacity:.5}.nvc-tabs{display:flex;gap:8px;overflow-x:auto;padding:10px 0 2px}.nvc-tab{flex:0 0 auto;padding:10px 14px;border:1px solid #b6c9bd;border-radius:12px;background:#f2f8f4;color:#10231b;font-weight:800;font-size:16px;cursor:pointer;text-align:left}.nvc-tab span{display:block;font-size:11px;font-weight:600;opacity:.75;margin-top:2px}.nvc-tab-on{background:#0e7a4f;color:#fff;border-color:#0e7a4f}.nvc-icon-btn{flex:0 0 auto;width:38px;height:38px;padding:0;border:1px solid #b6c9bd;border-radius:10px;background:#e8f1ec;color:#0e3b2e;font-size:17px;font-weight:800;cursor:pointer}.nvc-icon-btn:disabled{opacity:.4;cursor:default}.nvc-icon-del{background:#fee2e2;color:#991b1b;border-color:#fca5a5}.nvc-menu-wrap{position:relative;flex:0 0 auto}.nvc-menu{position:absolute;right:0;top:42px;z-index:30;min-width:190px;background:#fff;border:1px solid #b6c9bd;border-radius:12px;box-shadow:0 8px 24px rgba(0,0,0,.18);padding:6px}.nvc-menu button{display:block;width:100%;text-align:left;padding:10px 12px;border:0;border-radius:8px;background:#fff;color:#10231b;font-size:14px;font-weight:700;cursor:pointer}.nvc-menu button:active{background:#e8f1ec}.nvc-menu .nvc-menu-del{color:#991b1b}.nvc-menu .nvc-menu-sub{padding-left:28px;color:#0e7a4f}.nvc-toolbar-compact .nvc-tool{flex:0 0 auto}.nvc-ov-grid{display:grid;grid-template-columns:1fr;gap:10px;margin:0 0 12px}@media(min-width:700px){.nvc-ov-grid{grid-template-columns:repeat(2,1fr)}}.nvc-ov-card{border:1px solid #cfe3d8;border-radius:14px;padding:10px 12px;background:#fff;color:#10231b}.nvc-ov-body{display:flex;gap:12px;align-items:center;margin:4px 0}.nvc-donut{width:72px;height:72px;flex:0 0 auto}.nvc-donut-num{font-size:19px;font-weight:800;fill:#0e7a4f}.nvc-ov-legend{font-size:13px;line-height:1.65}.nvc-dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:6px}.nvc-ov-card .nvc-btn{padding:10px;margin:6px 0 2px;font-size:14px;border-radius:10px}.nvc-ov-stats{display:grid;grid-template-columns:repeat(2,1fr);gap:8px;margin:10px 0}@media(min-width:700px){.nvc-ov-stats{grid-template-columns:repeat(4,1fr)}}.nvc-ov-stat{border:1px solid #d7e3ef;border-radius:12px;padding:10px;background:#fff;text-align:center}.nvc-ov-stat b{display:block;font-size:19px;color:#0e7a4f}.nvc-ov-stat span{font-size:12px;opacity:.75;font-weight:700}.nvc-idf-head{display:flex;width:100%;justify-content:space-between;gap:8px;align-items:center;border:0;background:none;color:#10231b;text-align:left;padding:2px 0;cursor:pointer;font-size:15px}</style><div class="nvc-wrap"><h2 id="nvcSectionTitle">NVR Compare</h2>'+
   '<div id="nvcSimBanner" style="display:none;background:#713f12;color:#fde68a;border-radius:10px;padding:8px 12px;margin:8px 0"><b>SIMULATED DATA</b> — test sample, not real data.</div>'+
   '<p id="nvcStatus"></p>'+
   '<div id="nvcView-main">'+
   '<div class="nvc-opts">'+
   '<button type="button" class="nvc-opt" id="nvcOpt-import">Import Excel</button>'+
   '<button type="button" class="nvc-opt" id="nvcOpt-collect">Collect from NVR</button>'+
   '<button type="button" class="nvc-opt" id="nvcOpt-scan">Scan Compare</button>'+
   '<button type="button" class="nvc-opt" id="nvcOpt-report">Total Report Excel</button>'+
   '<button type="button" class="nvc-opt" id="nvcOpt-sites">Site Portal</button>'+
   '<button type="button" class="nvc-opt" id="nvcOpt-clear">Clear Data</button></div>'+
   '<div class="nvc-cards" id="nvcTotals"></div>'+
   '<div class="nvc-nvrs" id="nvcPerNvr"></div>'+
   '<div class="nvc-panel" id="nvcSaveBlock" style="display:none">'+
   '<label class="nvc-field">Save this result as site<input id="nvcSiteName" placeholder="e.g. Dar Al Buteen"></label>'+
   '<label class="nvc-field">IDF name (optional)<input id="nvcIdfNameMain" placeholder="e.g. IDF-1"></label>'+
   '<label class="nvc-field">IDF location (optional)<input id="nvcIdfLocMain" placeholder="e.g. Ground Floor electrical room"></label>'+
   '<label class="nvc-field">Switch model / IP (optional)<input id="nvcIdfSwitchMain" placeholder="e.g. DS-3E1526P-SI or 192.168.2.10"></label>'+
   '<label class="nvc-field">Portal PIN (to save passwords)<input id="nvcSitePin" type="password" inputmode="numeric" autocomplete="off"></label>'+
   '<label class="nvc-field">NVR username<input id="nvcNvrPwUser" value="admin"></label>'+
   '<label class="nvc-field">NVR password (optional)<input id="nvcNvrPw" type="password" autocomplete="off"></label>'+
   '<label class="nvc-field">Camera username<input id="nvcCamPwUser" value="admin"></label>'+
   '<label class="nvc-field">Camera password, all cameras (optional)<input id="nvcCamPw" type="password" autocomplete="off"></label>'+
   '<button type="button" class="nvc-btn" id="nvcSaveSite">Save Site Data</button></div></div>'+
   '<div class="nvc-panel" id="nvcPanel-import" style="display:none">'+
   '<button type="button" class="nvc-back" data-nvc-back="1">&larr; Back</button><h3 class="nvc-page-title">Import Excel</h3>'+
   '<label class="nvc-field">Excel / CSV file<input type="file" id="nvcFile" accept=".xlsx,.xlsm,.csv,.txt"></label>'+
   '<label class="nvc-field">NVR name (CSV / paste)<input id="nvcNvrName" value="NVR 1"></label>'+
   '<label class="nvc-field">Or paste here<textarea id="nvcPaste" rows="4" placeholder="No,Status,IP,Name,Model,Serial Number"></textarea></label>'+
   '<button type="button" class="nvc-btn" id="nvcImportPaste">Import</button>'+
   '<button type="button" class="nvc-btn nvc-btn2" id="nvcClear">Clear list</button></div>'+
   '<div class="nvc-panel" id="nvcPanel-collect" style="display:none">'+
   '<button type="button" class="nvc-back" data-nvc-back="1">&larr; Back</button><h3 class="nvc-page-title">Collect Data from NVR</h3>'+
   '<label class="nvc-field">Site name<input id="nvcSite" placeholder="Site / customer"></label>'+
   '<label class="nvc-field">NVR name<input id="nvcLabel" value="NVR 1"></label>'+
   '<label class="nvc-field">Brand<select id="nvcBrand"><option>Hikvision</option><option>Dahua</option><option>CP Plus</option><option>UNV</option><option>Other</option></select></label>'+
   '<label class="nvc-field">NVR IP<input id="nvcIp" placeholder="192.168.1.200" inputmode="decimal"></label>'+
   '<label class="nvc-field">Port<input id="nvcPort" value="80" inputmode="numeric"></label>'+
   '<label class="nvc-field">Username<input id="nvcUser" value="admin"></label>'+
   '<label class="nvc-field">Password<input id="nvcPass" type="password" autocomplete="off"></label>'+
   '<label class="nvc-check"><input type="checkbox" id="nvcRemember"> Save password encrypted (only on this device)</label>'+
   '<button type="button" class="nvc-btn" id="nvcCollectBtn">Collect Data from NVR</button>'+
   '<button type="button" class="nvc-btn nvc-btn2" id="nvcSimCollect">Simulated test</button>'+
   '<label class="nvc-field">IDF name (optional)<input id="nvcIdfNameCollect" placeholder="e.g. IDF-1"></label>'+
   '<label class="nvc-field">IDF location (optional)<input id="nvcIdfLocCollect" placeholder="e.g. Ground Floor electrical room"></label>'+
   '<label class="nvc-field">Switch model / IP (optional)<input id="nvcIdfSwitchCollect" placeholder="e.g. DS-3E1526P-SI or 192.168.2.10"></label>'+
   '<label class="nvc-field">Portal PIN (to save NVR password with site)<input id="nvcSitePinCollect" type="password" inputmode="numeric" autocomplete="off"></label>'+
   '<button type="button" class="nvc-btn" id="nvcSaveSiteCollect">Save Site Data</button>'+
   '</div>'+
   '<div class="nvc-panel" id="nvcPanel-scan" style="display:none">'+
   '<button type="button" class="nvc-back" data-nvc-back="1">&larr; Back</button><h3 class="nvc-page-title">Scan Compare</h3>'+
   '<button type="button" class="nvc-btn" id="nvcUseScan">Use latest scan</button>'+
   '<button type="button" class="nvc-btn nvc-btn2" id="nvcSimulated">Simulated sample (test)</button>'+
   '<label class="nvc-field">Manual scan<textarea id="nvcManualScan" rows="4" placeholder="IP,Serial,MAC,Name,Model"></textarea></label>'+
   '<button type="button" class="nvc-btn nvc-btn2" id="nvcUseManual">Use manual scan</button>'+
   '<label class="nvc-field">Save this result as site<input id="nvcSiteNameScan" placeholder="e.g. Dar Al Buteen"></label>'+
   '<label class="nvc-field">IDF name (optional)<input id="nvcIdfNameScan" placeholder="e.g. IDF-1"></label>'+
   '<label class="nvc-field">IDF location (optional)<input id="nvcIdfLocScan" placeholder="e.g. Ground Floor electrical room"></label>'+
   '<label class="nvc-field">Switch model / IP (optional)<input id="nvcIdfSwitchScan" placeholder="e.g. DS-3E1526P-SI or 192.168.2.10"></label>'+
   '<label class="nvc-field">Portal PIN (to save passwords)<input id="nvcSitePinScan" type="password" inputmode="numeric" autocomplete="off"></label>'+
   '<label class="nvc-field">NVR username<input id="nvcNvrPwUserScan" value="admin"></label>'+
   '<label class="nvc-field">NVR password (optional)<input id="nvcNvrPwScan" type="password" autocomplete="off"></label>'+
   '<label class="nvc-field">Camera username<input id="nvcCamPwUserScan" value="admin"></label>'+
   '<label class="nvc-field">Camera password, all cameras (optional)<input id="nvcCamPwScan" type="password" autocomplete="off"></label>'+
   '<button type="button" class="nvc-btn" id="nvcSaveSiteScan">Save Site Data</button></div>'+
   '<div class="nvc-panel" id="nvcPanel-report" style="display:none">'+
   '<button type="button" class="nvc-back" data-nvc-back="1">&larr; Back</button><h3 class="nvc-page-title">Total Report Excel</h3>'+
   '<button type="button" class="nvc-btn" id="nvcTotalReport">Total Report Excel (.xlsx) download</button>'+
   '<button type="button" class="nvc-btn nvc-btn2" id="nvcPpmCsv">PPM/CRM Report CSV</button>'+
   '<button type="button" class="nvc-btn nvc-btn2" id="nvcPpmExcel">PPM/CRM Report Excel</button>'+
   '<button type="button" class="nvc-btn nvc-btn2" id="nvcExport">Export CSV report</button>'+
   '<div id="nvcReport"></div></div>'+
   '<div class="nvc-panel" id="nvcPanel-sites" style="display:none">'+
   '<button type="button" class="nvc-back" data-nvc-back="1">&larr; Back</button><h3 class="nvc-page-title">Site Portal</h3>'+
   '<label class="nvc-field">Search site<input id="nvcSiteSearch" placeholder="Type site name"></label>'+
   '<div id="nvcSitesList"></div></div>'+
   '<div class="nvc-panel" id="nvcPanel-clear" style="display:none">'+
   '<button type="button" class="nvc-back" data-nvc-back="1">&larr; Back</button><h3 class="nvc-page-title">Clear Data</h3>'+
   '<p class="nvc-empty">This clears the current imported / collected / scan data so you can check the next site. Saved sites are not deleted.</p>'+
   '<button type="button" class="nvc-btn" id="nvcClearData" style="background:#b91c1c">Clear Current Data</button></div>'+
   '<div class="nvc-panel" id="nvcPanel-sitedetail" style="display:none">'+
   '<button type="button" class="nvc-back" id="nvcPortalBack">&larr; Back to Site Portal</button>'+
   '<h3 class="nvc-page-title">Site Details</h3><div id="nvcSiteDetail"></div></div>'+
   '<div class="nvc-panel" id="nvcPanel-siteedit" style="display:none">'+
   '<button type="button" class="nvc-back" id="nvcEditBack">&larr; Back to Site Portal</button>'+
   '<h3 class="nvc-page-title">Edit Site</h3><div id="nvcSiteEdit"></div></div>'+
   '<div id="nvcView-detail" style="display:none">'+
   '<button type="button" class="nvc-back" data-nvc-back="1">&larr; Back</button>'+
   '<h3 class="nvc-page-title" id="nvcDetailTitle">Total Camera</h3>'+
   '<input class="nvc-search" id="nvcSearch" placeholder="Search IP / serial / name">'+
   '<div id="nvcResults"></div></div></div>';
  (document.querySelector('main')||document.body).appendChild(sec);
  el('nvcFile').onchange=function(){readFile(this.files&&this.files[0]);this.value='';};
  el('nvcImportPaste').onclick=function(){
    importEntries(parseDelimited(el('nvcPaste').value,el('nvcNvrName').value),'paste');
  };
  el('nvcClear').onclick=function(){clearData();};
  el('nvcUseScan').onclick=function(){
    state.manualScan=null;state.scanDone=true;state.simulated=false;state.panel='';state.page='main';state.view={kind:'total',value:''};persist();render();window.scrollTo(0,0);
    setStatus('Using latest scan: '+latestScanDevices().length+' devices. If the scan is old, run a new scan in Device Management first.');
  };
  el('nvcSimulated').onclick=function(){
    var sim=simulatedData();
    state.entries=sim.entries;state.manualScan=sim.scan;state.scanDone=true;state.simulated=true;
    state.importedName='SIMULATED sample';state.panel='';state.page='main';state.view={kind:'total',value:''};persist();render();window.scrollTo(0,0);
    setStatus('SIMULATED DATA loaded — test sample, not real site data.');
  };
  el('nvcUseManual').onclick=function(){
    var rows=parseScanText(el('nvcManualScan').value);
    if(!rows.length){setStatus('No device found in manual scan. Format: IP,Serial,MAC,Name,Model',false);return;}
    state.manualScan=rows;state.scanDone=true;state.simulated=false;state.panel='';state.page='main';state.view={kind:'total',value:''};persist();render();window.scrollTo(0,0);
    setStatus('Using manual scan: '+rows.length+' devices.');
  };
  el('nvcExport').onclick=exportCsv;
  el('nvcSearch').oninput=debounce(render,160);
  ['import','collect','scan','report','sites','clear'].forEach(function(name){
    el('nvcOpt-'+name).onclick=function(){
      state.page=name;render();if(name==='sites')renderSites();window.scrollTo(0,0);
    };
  });
  el('nvcSaveSite').onclick=function(){
    if(saveSite(el('nvcSiteName').value))el('nvcSiteName').value='';
  };
  el('nvcSaveSiteCollect').onclick=function(){saveSite(el('nvcSite').value);};
  el('nvcSaveSiteScan').onclick=function(){
    if(saveSite(el('nvcSiteNameScan').value))el('nvcSiteNameScan').value='';
  };
  var siteSearchDebounced=debounce(function(){renderSites(true);},160);
  el('nvcSiteSearch').oninput=function(){siteSearchQuery=this.value;siteSearchDebounced();};
  el('nvcEditBack').onclick=function(){
    state.page='sites';render();renderSites();window.scrollTo(0,siteListScrollY||0);
  };
  el('nvcPortalBack').onclick=function(){
    state.page='sites';render();renderSites();window.scrollTo(0,siteListScrollY||0);
  };
  var clearBtn=el('nvcClearData');
  clearBtn.onclick=function(){
    if(clearBtn.getAttribute('data-armed')==='1'){
      clearBtn.removeAttribute('data-armed');clearBtn.textContent='Clear Current Data';
      clearData();
    }else{
      clearBtn.setAttribute('data-armed','1');
      clearBtn.textContent='Tap again to clear current data';
    }
  };
  document.querySelectorAll('[data-nvc-back]').forEach(function(b){
    b.onclick=function(){state.page='main';render();window.scrollTo(0,0);};
  });
  el('nvcCollectBtn').onclick=doCollect;
  el('nvcSimCollect').onclick=function(){
    var sim=simulatedCollect();
    saveSnapshot(sim.previous);
    var snap=applySnapshot(sim.current);
    setStatus('SIMULATED DATA collected — test sample, not real NVR data. '+snapshotSummary(snap,lastDiff));
  };
  el('nvcPpmCsv').onclick=function(){
    if(!lastSnapshot){setStatus('Collect from the NVR first, then the PPM report will export.',false);return;}
    setStatus('Saving PPM/CRM CSV report...');
    downloadText('ainview-ppm-report.csv',ppmReportCsv(lastSnapshot,lastDiff,currentSiteIdfs(lastSnapshot.site)),'text/csv')
      .then(function(res){reportSaved(res,'PPM/CRM CSV report');});
  };
  el('nvcPpmExcel').onclick=function(){
    if(!lastSnapshot){setStatus('Collect from the NVR first, then the PPM report will export.',false);return;}
    setStatus('Saving PPM/CRM Excel report...');
    downloadText('ainview-ppm-report.xls',ppmReportExcel(lastSnapshot,lastDiff,currentSiteIdfs(lastSnapshot.site)),'application/vnd.ms-excel')
      .then(function(res){reportSaved(res,'PPM/CRM Excel report');});
  };
  el('nvcTotalReport').onclick=function(){
    var all=loadSnapshots(),snaps=[];
    Object.keys(all).forEach(function(k){
      var list=all[k];
      if(Array.isArray(list)&&list.length)snaps.push(list[list.length-1]);
    });
    if(lastSnapshot&&!snaps.some(function(x){return snapshotKey(x)===snapshotKey(lastSnapshot);}))
      snaps.push(lastSnapshot);
    if(!snaps.length&&!state.entries.length){
      setStatus('Collect from the NVR or import the NVR list first, then the Total Report will be made.',false);
      return;
    }
    var result=compare(state.entries,currentScan(),{scanDone:state.scanDone});
    var bytes=buildTotalReportXlsx(snaps,state.entries,result,
      {site:lastSnapshot?lastSnapshot.site:(state.siteName||''),simulated:state.simulated,
      idfs:currentSiteIdfs(lastSnapshot?lastSnapshot.site:state.siteName)});
    var fname='ainview-total-report-'+new Date().toISOString().slice(0,10)+'.xlsx';
    setStatus('Saving Total Report Excel...');
    saveDownload(fname,bytes,'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
      .then(function(res){
        if(res.ok&&res.verified)
          setStatus('Total Report Excel saved to Downloads/'+res.name+
            ': Summary + per-NVR sheets + Offline + Duplicate/IP-Changed'+
            (state.simulated?' (SIMULATED DATA)':'')+'.');
        else reportSaved(res,'Total Report Excel');
      });
  };
  var recall=function(){
    recallPassword(s(el('nvcIp').value),s(el('nvcUser').value)).then(function(pw){
      if(pw&&!el('nvcPass').value){el('nvcPass').value=pw;el('nvcRemember').checked=true;}
    });
  };
  el('nvcIp').onchange=recall;el('nvcUser').onchange=recall;
  renderReportPreview();
  /* Home tile (Tools group), retry while home is still building. */
  var tries=0;
  (function addTile(){
    tries++;
    var groups=document.querySelectorAll('.nv-home-group'),done=false;
    for(var i=0;i<groups.length;i++){
      if(/Tools|Device/.test(groups[i].textContent)){
        var grid=groups[i].querySelector('.nv-home-grid');
        if(grid){
          if(!grid.querySelector('[data-nvrcompare-tile]')){
            var t=document.createElement('button');
            t.className='nv-home-tile';t.setAttribute('data-nvrcompare-tile','1');
            t.innerHTML='<span class="nv-home-ic" style="background:#0e7490"><svg viewBox="0 0 24 24"><path d="M8 7h13M8 12h13M8 17h13M3.5 7h.01M3.5 12h.01M3.5 17h.01"/></svg></span><span class="nv-home-lb">NVR Compare</span>';
            t.onclick=openCompare;
            grid.appendChild(t);
          }
          done=true;break;
        }
      }
    }
    if(!done&&tries<6)setTimeout(addTile,500);
  })();
  render();
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',buildPage);
else buildPage();
})();
""";
    }
}
