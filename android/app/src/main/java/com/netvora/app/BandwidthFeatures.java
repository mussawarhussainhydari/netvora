package com.netvora.app;

/**
 * Bandwidth / Load script (v1.5.12.21), kept in its own class so no single
 * Java string constant exceeds the 64 KB class-file limit.
 * Same script as bandwidth.js / desktop net_tools.py. Java text block:
 * JS backslash escapes are doubled in this file.
 */
public final class BandwidthFeatures {
    private BandwidthFeatures() {
    }

    public static String js() {
        return """
/* AinView Bandwidth / Load v1.5.12.21 (original code).
   Per-camera Mbps (measured only when the device actually answers with
   encoder config; otherwise a clearly labelled ESTIMATE), selected-camera
   total, NVR incoming total, switch uplink load vs capacity, switch model
   capacity from a built-in database, and online spec search ONLY after the
   user taps OK in the permission box (only the model string is sent).
   Credentials are typed by the user in the app, sent only to the device
   itself, never saved. */
(function(){
'use strict';
function s(v){return v==null?'':String(v).trim();}
function esc(v){return s(v).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');}
function num(v,d){var n=parseFloat(v);return isNaN(n)?(d||0):n;}
function r2(v){return Math.round(v*100)/100;}

/* ---- estimate (never presented as measured) ---- */
function estimateMbps(d){
  d=d||{};
  var t=(s(d.type)+' '+s(d.model)+' '+s(d.name)+' '+s(d.hostname)).toLowerCase();
  if(/nvr|dvr|xvr|recorder/.test(t))return 0;
  var mp=0,m=t.match(/([0-9]+(?:[.][0-9]+)?)\\s*mp/);
  if(m)mp=num(m[1]);
  else if(/4k|8mp|uhd/.test(t))mp=8;
  else if(/5mp/.test(t))mp=5;
  else if(/4mp/.test(t))mp=4;
  else if(/3mp/.test(t))mp=3;
  else if(/1080|2mp|full ?hd/.test(t))mp=2;
  else if(/720|1mp|1[.]3mp/.test(t))mp=1;
  if(!mp)mp=2; /* unknown camera: assume 2MP class */
  var per={1:1.5,2:3,3:4,4:5,5:6,8:12};
  var keys=[1,2,3,4,5,8],best=2;
  keys.forEach(function(k){if(Math.abs(k-mp)<Math.abs(best-mp))best=k;});
  return per[best];
}
function estimateBasis(d){
  var t=(s(d&&d.type)+' '+s(d&&d.model)+' '+s(d&&d.name)+' '+s(d&&d.hostname)).toLowerCase();
  if(/nvr|dvr|xvr|recorder/.test(t))return 'NVR/DVR - camera nahi';
  var mb=estimateMbps(d);
  var cls=mb>=12?'4K/8MP class':(mb>=6?'5MP class':(mb>=5?'4MP class':(mb>=4?'3MP class':(mb>=3?'2MP/1080p class':'1MP/720p class'))));
  return 'andaza: '+cls+' = '+mb+' Mbps (asal ke liye Measured dabayein)';
}
function deviceMbps(d){
  if(d&&num(d.measuredMbps)>0)return{mbps:num(d.measuredMbps),source:'measured',basis:'device se asal encoder bitrate'};
  if(d&&num(d.manualMbps)>0)return{mbps:num(d.manualMbps),source:'manual',basis:'aapka likha hua Mbps'};
  return{mbps:estimateMbps(d),source:'estimate',basis:estimateBasis(d)};
}
function totalMbps(list){
  var t=0,measured=0,estimated=0;
  (list||[]).forEach(function(d){var r=deviceMbps(d);t+=r.mbps;
    if(r.source==='measured')measured++;else estimated++;});
  return{total:r2(t),measured:measured,estimated:estimated,count:(list||[]).length};
}
function capacityVerdict(loadMbps,capacityMbps){
  var cap=num(capacityMbps),load=num(loadMbps);
  if(cap<=0)return{percent:0,level:'unknown',text:'Capacity maloom nahi'};
  var pctRaw=load/cap*100;
  var pct=pctRaw<10?Math.round(pctRaw*10)/10:Math.round(pctRaw);
  if(pctRaw>=90)return{percent:pct,level:'overload',text:'OVERLOAD - camera ruk ruk kar chal sakte hain, load kam karein ya uplink tez karein'};
  if(pctRaw>=70)return{percent:pct,level:'warning',text:'Warning - uplink 70% se zyada bhara hai, headroom kam hai'};
  return{percent:pct,level:'ok',text:'OK - uplink par jagah hai'};
}
function camerasForUplink(capacityMbps,perCamMbps){
  var cap=num(capacityMbps),per=num(perCamMbps)||4;
  if(cap<=0)return 0;
  return Math.floor(cap*0.7/per); /* keep uplink <=70% */
}

/* ---- built-in switch specs (common site models; verify on datasheet) ----
   cap = switching capacity Gbps, up = fastest uplink Mbps,
   poe = PoE budget watts (0 = no PoE / unknown), ports = total ports */
var SWITCH_DB=[
 {match:'ds-3e0105p-e',model:'Hikvision DS-3E0105P-E',cap:1,up:100,poe:35,ports:5},
 {match:'ds-3e0109p-e',model:'Hikvision DS-3E0109P-E',cap:1.8,up:100,poe:58,ports:9},
 {match:'ds-3e0318p-e',model:'Hikvision DS-3E0318P-E',cap:7.2,up:1000,poe:225,ports:18},
 {match:'ds-3e0326p-e',model:'Hikvision DS-3E0326P-E',cap:8.8,up:1000,poe:370,ports:26},
 {match:'ds-3e0510p-e',model:'Hikvision DS-3E0510P-E',cap:20,up:1000,poe:110,ports:10},
 {match:'ds-3e0518p-e',model:'Hikvision DS-3E0518P-E',cap:36,up:1000,poe:225,ports:18},
 {match:'ds-3e0526p-e',model:'Hikvision DS-3E0526P-E',cap:52,up:1000,poe:370,ports:26},
 {match:'ds-3d2228p',model:'Hikvision DS-3D2228P',cap:56,up:1000,poe:370,ports:28},
 {match:'ds-3e1510p',model:'Hikvision DS-3E1510P-EI',cap:20,up:1000,poe:110,ports:10},
 {match:'ds-3e1526p',model:'Hikvision DS-3E1526P-EI',cap:52,up:1000,poe:370,ports:26},
 {match:'pfs3005-4et-36',model:'Dahua PFS3005-4ET-36',cap:1,up:100,poe:36,ports:5},
 {match:'pfs3009-8et-96',model:'Dahua PFS3009-8ET-96',cap:1.8,up:100,poe:96,ports:9},
 {match:'pfs3110-8et-96',model:'Dahua PFS3110-8ET-96',cap:5.6,up:1000,poe:96,ports:10},
 {match:'pfs3218-16et-135',model:'Dahua PFS3218-16ET-135',cap:7.2,up:1000,poe:135,ports:18},
 {match:'pfs3226-24et-240',model:'Dahua PFS3226-24ET-240',cap:8.8,up:1000,poe:240,ports:26},
 {match:'pfs4218-16et-190',model:'Dahua PFS4218-16ET-190',cap:36,up:1000,poe:190,ports:18},
 {match:'pfs4226-24et-360',model:'Dahua PFS4226-24ET-360',cap:52,up:1000,poe:360,ports:26},
 {match:'tl-sg1005p',model:'TP-Link TL-SG1005P',cap:10,up:1000,poe:65,ports:5},
 {match:'tl-sg1008p',model:'TP-Link TL-SG1008P',cap:16,up:1000,poe:64,ports:8},
 {match:'tl-sg1016pe',model:'TP-Link TL-SG1016PE',cap:32,up:1000,poe:150,ports:16},
 {match:'tl-sg1024',model:'TP-Link TL-SG1024',cap:48,up:1000,poe:0,ports:24},
 {match:'tl-sf1009p',model:'TP-Link TL-SF1009P',cap:1.8,up:100,poe:65,ports:9},
 {match:'tl-sf1016',model:'TP-Link TL-SF1016',cap:3.2,up:100,poe:0,ports:16},
 {match:'cbs250-8p',model:'Cisco CBS250-8P',cap:20,up:1000,poe:67,ports:10},
 {match:'cbs250-24p',model:'Cisco CBS250-24P',cap:56,up:1000,poe:195,ports:28},
 {match:'catalyst 2960',model:'Cisco Catalyst 2960',cap:32,up:1000,poe:370,ports:28},
 {match:'gs108p',model:'Netgear GS108P',cap:16,up:1000,poe:53,ports:8},
 {match:'gs316p',model:'Netgear GS316P',cap:32,up:1000,poe:115,ports:16},
 {match:'gs324p',model:'Netgear GS324P',cap:48,up:1000,poe:190,ports:24},
 {match:'rg-es209gc-p',model:'Ruijie RG-ES209GC-P',cap:18,up:1000,poe:120,ports:9},
 {match:'rg-es218gc-p',model:'Ruijie RG-ES218GC-P',cap:36,up:1000,poe:240,ports:18},
 {match:'rg-es226gc-p',model:'Ruijie RG-ES226GC-P',cap:52,up:1000,poe:370,ports:26},
 {match:'nsw2020-10t-p',model:'Uniview NSW2020-10T-POE-IN',cap:20,up:1000,poe:120,ports:10},
 {match:'nsw2020-18t-p',model:'Uniview NSW2020-18T-POE-IN',cap:36,up:1000,poe:240,ports:18},
 {match:'nsw2020-26t-p',model:'Uniview NSW2020-26T-POE-IN',cap:52,up:1000,poe:370,ports:26}
];
function normModel(v){return s(v).toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-+|-+$/g,'');}
function lookupSwitch(model){
  var q=normModel(model);if(!q)return null;
  for(var i=0;i<SWITCH_DB.length;i++){
    var e=SWITCH_DB[i];
    if(q.indexOf(normModel(e.match))>=0||normModel(e.match).indexOf(q)>=0&&q.length>=6)return e;
  }
  return null;
}
function switchCapacityText(e,perCam){
  if(!e)return '';
  var cams=camerasForUplink(e.up,perCam);
  return e.model+': switching capacity '+e.cap+' Gbps, uplink '+(e.up>=1000?(e.up/1000)+' Gbps':e.up+' Mbps')+
    (e.poe?', PoE budget '+e.poe+' W':'')+', ports '+e.ports+
    '. Uplink 70% tak rakhein to lagbhag '+cams+' camera ('+(num(perCam)||4)+' Mbps each) bardasht kar sakta hai.';
}

var api={estimateMbps:estimateMbps,deviceMbps:deviceMbps,totalMbps:totalMbps,
  capacityVerdict:capacityVerdict,estimateBasis:estimateBasis,camerasForUplink:camerasForUplink,
  lookupSwitch:lookupSwitch,switchCapacityText:switchCapacityText,SWITCH_DB:SWITCH_DB};
if(typeof module!=='undefined'&&module.exports){module.exports=api;}
if(typeof document==='undefined')return;
window.NetvoraBandwidth=api;

/* ---------------- UI ---------------- */
var state={devices:[],selected:{},switchSpec:null,onlineCache:{}};
try{state.onlineCache=JSON.parse(localStorage.getItem('netvora_switch_specs')||'{}');}catch(e){}
function el(id){return document.getElementById(id);}
function collectDevices(){
  var rows=[],seen={};
  function add(d,src){
    if(!d||!s(d.ip))return;
    var key=s(d.ip);if(seen[key]){var ex=rows.filter(function(x){return x.ip===key;})[0];if(ex){if(!ex.brand||ex.brand==='Other')ex.brand=s(d.brand||d.vendor)||ex.brand;if(!ex.model)ex.model=s(d.model);if(!ex.name)ex.name=s(d.hostname||d.name);if(!ex.type)ex.type=s(d.type||d.category);}return;}seen[key]=1;
    rows.push({ip:s(d.ip),name:s(d.hostname||d.name),type:s(d.type||d.category),
      model:s(d.model),brand:s(d.brand||d.vendor),mac:s(d.mac),source:src,
      measuredMbps:num(d.measuredMbps),manualMbps:num(d.manualMbps)});
  }
  (window.DEV||(typeof DEV!=='undefined'?DEV:[])).forEach(function(d){add(d,'scan');});
  (window.SAVED||[]).forEach(function(d){add(d,'saved');});
  (window.lastDiscoveryDevices||[]).forEach(function(d){add(d,'discovery');});
  state.manual&&state.manual.forEach(function(d){add(d,'manual');});
  /* keep measured/manual values already fetched */
  var old={};state.devices.forEach(function(d){old[d.ip]=d;});
  rows.forEach(function(d){if(old[d.ip]){d.measuredMbps=old[d.ip].measuredMbps;d.manualMbps=old[d.ip].manualMbps;}});
  state.devices=rows;
  return rows;
}
function selectedDevices(){return state.devices.filter(function(d){return state.selected[d.ip];});}
function badge(src){
  if(src==='measured')return '<span style="background:#14532d;color:#bbf7d0;padding:2px 8px;border-radius:8px;font-size:11px">MEASURED</span>';
  if(src==='manual')return '<span style="background:#1e3a5f;color:#bfdbfe;padding:2px 8px;border-radius:8px;font-size:11px">MANUAL</span>';
  return '<span style="background:#713f12;color:#fde68a;padding:2px 8px;border-radius:8px;font-size:11px">ESTIMATE (andaza)</span>';
}
function renderDevices(){
  var box=el('bwDevices');if(!box)return;
  collectDevices();
  if(!state.devices.length){
    box.innerHTML='<p>Abhi koi device nahi. Pehle Device Management mein scan karein, ya neeche manual camera add karein.</p>';
  }else{
    box.innerHTML=state.devices.map(function(d){
      var r=deviceMbps(d);
      return '<label style="display:flex;gap:8px;align-items:center;padding:7px 8px;border-bottom:1px solid #e2eee7;cursor:pointer">'+
      '<input type="checkbox" class="bwPick" data-ip="'+esc(d.ip)+'" '+(state.selected[d.ip]?'checked':'')+'>'+
      '<span style="flex:1"><b>'+esc(d.ip)+'</b> '+esc(d.name||d.type||'')+' '+esc(d.model||'')+
      '<br><small>'+esc(d.brand||'')+' '+esc(d.type||'')+' ('+esc(d.source)+') - '+esc(r.basis||'')+'</small></span>'+
      '<b>'+r2(r.mbps)+' Mbps</b> '+badge(r.source)+'</label>';
    }).join('');
    Array.prototype.forEach.call(box.querySelectorAll('.bwPick'),function(c){
      c.onchange=function(){state.selected[c.getAttribute('data-ip')]=c.checked;var sel=selectedDevices();if(sel.length===1&&sel[0].brand){var bsel=el('bwBrand');var bb=/dahua|imou/i.test(sel[0].brand+' '+sel[0].model)?'Dahua':(/hikvision/i.test(sel[0].brand)?'Hikvision':(/unv|uniview/i.test(sel[0].brand)?'UNV':null));if(bsel&&bb)bsel.value=bb;}renderTotals();};
    });
  }
  renderTotals();
}
function uplinkCapacity(){
  if(state.switchSpec&&num(state.switchSpec.up)>0)return num(state.switchSpec.up);
  return num(el('bwUplink')&&el('bwUplink').value,1000);
}
function renderTotals(){
  var sel=selectedDevices(),t=totalMbps(sel),out=el('bwTotals');if(!out)return;
  var cap=uplinkCapacity(),v=capacityVerdict(t.total,cap);
  var color=v.level==='ok'?'#16a34a':(v.level==='warning'?'#d97706':'#dc2626');
  var nvrName=el('bwNvr')?s(el('bwNvr').value):'';
  out.innerHTML=
   '<div style="display:flex;gap:16px;flex-wrap:wrap;margin:8px 0">'+
   '<div>Selected camera<br><b style="font-size:24px">'+t.count+'</b></div>'+
   '<div>Total load<br><b style="font-size:24px">'+t.total+' Mbps</b></div>'+
   '<div>NVR incoming'+(nvrName?' ('+esc(nvrName)+')':'')+'<br><b style="font-size:24px">'+t.total+' Mbps</b></div>'+
   '<div>Uplink capacity<br><b style="font-size:24px">'+(cap>=1000?(cap/1000)+' Gbps':cap+' Mbps')+'</b></div></div>'+
   '<div style="background:#e5e7eb;border-radius:8px;height:16px;overflow:hidden"><div style="height:16px;width:'+Math.min(100,v.percent)+'%;background:'+color+'"></div></div>'+
   '<p><b>'+v.percent+'%</b> uplink load - '+esc(v.text)+'</p>'+
   '<p><small>'+t.measured+' measured, '+t.estimated+' estimate/manual. Estimate asal bitrate nahi hai - '+
   'asal number ke liye camera login de kar "Measured bitrate lo" dabayein.</small></p>';
}
function setStatus(msg){var n=el('bwStatus');if(n)n.textContent=msg;}

function postJson(path,body){
  return fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
    .then(function(r){return r.json();});
}
var pending={};
window.__nvBwResult=function(kind,jsonText){
  var data={};try{data=JSON.parse(jsonText);}catch(e){}
  if(pending[kind]){var f=pending[kind];delete pending[kind];f(data);}
};
function nativeCall(kind,fnName,args,path,body){
  return new Promise(function(resolve){
    if(window.Android&&typeof Android[fnName]==='function'){
      pending[kind]=resolve;
      try{Android[fnName].apply(Android,args);}catch(e){resolve({error:String(e)});}
      setTimeout(function(){if(pending[kind]){delete pending[kind];resolve({error:'Device se jawab nahi aaya (timeout).'});}},20000);
    }else{
      postJson(path,body).then(resolve).catch(function(e){resolve({error:'Backend se jawab nahi aaya: '+e.message});});
    }
  });
}
function fetchMeasured(){
  var sel=selectedDevices().filter(function(d){return estimateMbps(d)>0;});
  if(!sel.length){setStatus('Pehle ek ya zyada camera select karein.');return;}
  var user=s(el('bwUser').value)||'admin',pass=el('bwPass').value,brand=s(el('bwBrand').value);
  if(!pass){setStatus('Camera/NVR ka password likhein (save nahi hoga, sirf device ko jayega).');return;}
  setStatus('Measured bitrate le raha hun... '+sel.length+' device');
  var done=0,okCount=0;
  sel.forEach(function(d){
    var devBrand=/dahua|imou/i.test((d.brand||'')+' '+(d.model||''))?'Dahua':(/hikvision/i.test(d.brand||'')?'Hikvision':(/unv|uniview/i.test(d.brand||'')?'UNV':brand));
    nativeCall('bitrate:'+d.ip,'fetchBitrate',[d.ip,devBrand,user,pass],'/api/bitrate',
      {ip:d.ip,brand:devBrand,username:user,password:pass}).then(function(r){
      done++;
      if(r&&num(r.mbps)>0){d.measuredMbps=num(r.mbps);okCount++;}
      if(done===sel.length){
        el('bwPass').value='';
        setStatus(okCount+'/'+sel.length+' device se measured bitrate mila.'+
          (okCount<sel.length?' Baaki par estimate hi rahega - brand/password/ONVIF check karein.':''));
        renderDevices();
      }
    });
  });
}
function checkSwitch(){
  var model=s(el('bwSwitchModel').value);
  var out=el('bwSwitchOut');if(!out)return;
  if(!model){out.innerHTML='<p>Switch ka model likhein, maslan DS-3E0526P-E ya TL-SG1016PE.</p>';return;}
  var spec=lookupSwitch(model)||state.onlineCache[normModel(model)]||null;
  if(spec){
    state.switchSpec=spec;
    var cams=selectedDevices().filter(function(d){return deviceMbps(d).mbps>0;});var per=cams.length?r2(totalMbps(cams).total/cams.length):4;
    out.innerHTML='<p><b>'+esc(switchCapacityText(spec,per||4))+'</b></p>'+
      '<p><small>Source: '+(spec.online?'online search (aapki ijazat se)':'AinView built-in database')+
      '. Final faislay se pehle switch datasheet se confirm kar lein.</small></p>';
    renderTotals();return;
  }
  state.switchSpec=null;
  out.innerHTML='<div style="border:1px solid #d97706;border-radius:10px;padding:12px">'+
    '<p><b>'+esc(model)+'</b> ki details AinView ki built-in list mein nahi hain.</p>'+
    '<p>Online specs search karun? Sirf model ka naam internet par jayega, koi password ya site data nahi.</p>'+
    '<button type="button" id="bwOnlineOk" style="padding:10px 18px;border:0;border-radius:8px;background:#16a34a;color:#fff;font-weight:700;cursor:pointer">OK, online search karo</button> '+
    '<button type="button" id="bwOnlineNo" style="padding:10px 18px;border:0;border-radius:8px;background:#64748b;color:#fff;cursor:pointer">Nahi, rehne do</button></div>';
  el('bwOnlineNo').onclick=function(){
    out.innerHTML='<p>Theek hai, online search nahi kiya. Uplink capacity neeche khud select kar lein (100 Mbps / 1 Gbps / 10 Gbps).</p>';
    renderTotals();
  };
  el('bwOnlineOk').onclick=function(){
    out.innerHTML='<p>Online specs search kar raha hun: '+esc(model)+' ...</p>';
    nativeCall('specs','fetchSwitchSpecs',[model],'/api/switch/specs',{model:model,confirm:true})
    .then(function(r){
      if(r&&r.found){
        var spec2={model:r.model||model,cap:num(r.cap),up:num(r.up),poe:num(r.poe),ports:num(r.ports),online:true};
        state.onlineCache[normModel(model)]=spec2;
        try{localStorage.setItem('netvora_switch_specs',JSON.stringify(state.onlineCache));}catch(e){}
        state.switchSpec=spec2;
        out.innerHTML='<p><b>'+esc(switchCapacityText(spec2,4))+'</b></p>'+
          '<p>'+esc(r.summary||'')+'</p>'+
          (r.source?'<p><small>Source: '+esc(r.source)+'</small></p>':'')+
          '<p><small>Online mila hua andaza hai, datasheet se confirm kar lein.</small></p>';
      }else{
        out.innerHTML='<p>Online bhi is model ki saaf details nahi mil sakin'+(r&&r.error?' ('+esc(r.error)+')':'')+
          '. Uplink capacity khud select kar lein, ya model number dobara check karein.</p>';
      }
      renderTotals();
    });
  };
}
function checkSnmp(){
  var ip=s(el('bwSnmpIp').value),comm=el('bwSnmpComm').value;
  var out=el('bwSnmpOut');if(!out)return;
  if(!el('bwSnmpEnable').checked){out.innerHTML='<p>SNMP check ke liye pehle enable wala tick lagayein. Community string save nahi hoti.</p>';return;}
  if(!ip||!comm){out.innerHTML='<p>Switch IP aur SNMP community likhein.</p>';return;}
  out.innerHTML='<p>SNMP se uplink load parh raha hun...</p>';
  nativeCall('snmp','fetchSnmp',[ip,comm],'/api/switch/snmp',{ip:ip,community:comm}).then(function(r){
    el('bwSnmpComm').value='';
    if(r&&r.ok){
      var v=capacityVerdict(Math.max(num(r.inMbps),num(r.outMbps)),num(r.speedMbps)||uplinkCapacity());
      out.innerHTML='<p><b>Measured uplink load:</b> in '+r2(num(r.inMbps))+' Mbps, out '+r2(num(r.outMbps))+
        ' Mbps, port speed '+(num(r.speedMbps)>=1000?(num(r.speedMbps)/1000)+' Gbps':num(r.speedMbps)+' Mbps')+
        ' ('+v.percent+'%) - '+esc(v.text)+'</p>';
    }else{
      out.innerHTML='<p>SNMP jawab nahi mila'+(r&&r.error?' ('+esc(r.error)+')':'')+
        '. Switch managed hai? SNMP on hai? Community sahi hai?</p>';
    }
  });
}
function openBw(){
  if(el('page-bandwidth')&&typeof window.go==='function'){window.go('bandwidth');}
  else if(window.tab){window.tab('bandwidthTab');}
  renderDevices();
}
function buildPage(){
  if(el('bandwidthTab')||el('page-bandwidth'))return;
  var android=!!document.querySelector('aside#sidebar');
  var sec=document.createElement('section');
  if(android){
    if(typeof titles!=='undefined')titles.bandwidth='Bandwidth / Load';
    var side=document.querySelector('aside#sidebar');
    if(side&&!side.querySelector('[data-page="bandwidth"]')){
      var nb=document.createElement('button');
      nb.className='nav';nb.setAttribute('data-page','bandwidth');
      nb.textContent='Bandwidth / Load';nb.onclick=openBw;
      side.appendChild(nb);
    }
    sec.id='page-bandwidth';sec.className='page';
  }else{
    var nav=document.querySelector('nav');
    if(nav&&!nav.querySelector('[data-tab="bandwidthTab"]')){
      var b=document.createElement('button');
      b.setAttribute('data-tab','bandwidthTab');b.textContent='Bandwidth / Load';
      b.onclick=openBw;
      var calc=nav.querySelector('[data-tab="calcTab"]');
      if(calc&&calc.nextSibling)nav.insertBefore(b,calc.nextSibling);else nav.appendChild(b);
    }
    sec.id='bandwidthTab';sec.className='tab';sec.style.display='none';
  }
  sec.innerHTML='<h2>Bandwidth / Load</h2>'+
   '<p>Camera select karein: ek camera ka Mbps, saare selected ka total, NVR incoming aur switch uplink load ek saath dikhega. '+
   'Jahan asal data na mile wahan <b>ESTIMATE (andaza)</b> saaf likha hoga.</p>'+
   '<div style="display:flex;gap:8px;flex-wrap:wrap;margin:8px 0">'+
   '<button type="button" id="bwRefresh">Devices refresh</button>'+
   '<button type="button" id="bwAll">Sab select</button>'+
   '<button type="button" id="bwNone">Selection saaf</button></div>'+
   '<div id="bwDevices"></div>'+
   '<h3>Manual camera add</h3><p>IP <input id="bwManIp" placeholder="192.168.1.101"> '+
   'Mbps (khali = estimate) <input id="bwManMbps" type="number" style="width:90px"> '+
   '<button type="button" id="bwManAdd">Add</button></p>'+
   '<h3>Measured bitrate (asal)</h3>'+
   '<p>Brand <select id="bwBrand"><option>Hikvision</option><option>Dahua</option><option>ONVIF</option><option>UNV</option></select> '+
   'Username <input id="bwUser" value="admin" style="width:110px"> '+
   'Password <input id="bwPass" type="password"> '+
   '<button type="button" id="bwMeasured">Measured bitrate lo</button></p>'+
   '<p><small>Password save nahi hota, sirf selected device ko jata hai, phir field saaf ho jata hai.</small></p>'+
   '<h3>Total / NVR / Uplink</h3>'+
   '<p>NVR naam/IP (optional) <input id="bwNvr" placeholder="NVR-1 / 192.168.1.200"> '+
   'Uplink <select id="bwUplink"><option value="100">100 Mbps</option>'+
   '<option value="1000" selected>1 Gbps</option><option value="10000">10 Gbps</option></select></p>'+
   '<div id="bwTotals"></div><p id="bwStatus"></p>'+
   '<h3>Switch model capacity</h3>'+
   '<p>Model <input id="bwSwitchModel" placeholder="DS-3E0526P-E / TL-SG1016PE / PFS4226-24ET-360" style="width:280px"> '+
   '<button type="button" id="bwSwitchCheck">Capacity check</button></p>'+
   '<div id="bwSwitchOut"></div>'+
   '<h3>Switch uplink measured load (SNMP)</h3>'+
   '<p><label><input type="checkbox" id="bwSnmpEnable"> SNMP check enable (managed switch)</label><br>'+
   'Switch IP <input id="bwSnmpIp" placeholder="192.168.1.1"> '+
   'Community <input id="bwSnmpComm" type="password"> '+
   '<button type="button" id="bwSnmpBtn">Uplink load parho</button></p>'+
   '<div id="bwSnmpOut"></div>';
  (document.querySelector('main')||document.body).appendChild(sec);
  el('bwRefresh').onclick=renderDevices;
  el('bwAll').onclick=function(){state.devices.forEach(function(d){state.selected[d.ip]=true;});renderDevices();};
  el('bwNone').onclick=function(){state.selected={};renderDevices();};
  el('bwManAdd').onclick=function(){
    var ip=s(el('bwManIp').value);if(!ip){setStatus('Manual camera ki IP likhein.');return;}
    state.manual=state.manual||[];
    state.manual.push({ip:ip,type:'Camera',manualMbps:num(el('bwManMbps').value)});
    state.selected[ip]=true;renderDevices();
  };
  el('bwMeasured').onclick=fetchMeasured;
  el('bwSwitchCheck').onclick=checkSwitch;
  el('bwSnmpBtn').onclick=checkSnmp;
  el('bwUplink').onchange=renderTotals;
  el('bwNvr').oninput=renderTotals;
  /* Home Tools icon */
  setTimeout(function(){
    var groups=document.querySelectorAll('.nv-home-group');
    for(var i=0;i<groups.length;i++){
      if(/Tools/.test(groups[i].textContent)){
        var grid=groups[i].querySelector('.nv-home-grid');
        if(grid&&!grid.querySelector('[data-bw-tile]')){
          var t=document.createElement('button');
          t.className='nv-home-tile';t.setAttribute('data-bw-tile','1');
          t.innerHTML='<span class="nv-home-ic" style="background:#b45309"><svg viewBox="0 0 24 24"><path d="M4 19V10M10 19V5M16 19v-8M22 19H2"/></svg></span><span class="nv-home-lb">Bandwidth / Load</span>';
          t.onclick=openBw;
          grid.appendChild(t);
        }
        break;
      }
    }
  },600);
  renderDevices();
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',buildPage);
else buildPage();
})();

""";
    }
}
