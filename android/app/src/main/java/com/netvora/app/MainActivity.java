package com.netvora.app;

import android.app.Activity;
import android.app.DownloadManager;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.net.Uri;
import android.os.Bundle;
import android.os.Environment;
import android.webkit.JavascriptInterface;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.net.URL;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.atomic.AtomicInteger;

public class MainActivity extends Activity {
    private WebView web;
    private static final String CURRENT_VERSION = "2.6.1";
    private static final String UPDATE_URL = "https://raw.githubusercontent.com/mussawarhussainhydari/netvora/main/version.json";
    private static final String APK_URL = "https://github.com/mussawarhussainhydari/netvora/releases/latest/download/Netvora.apk";

    @Override protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        web = new WebView(this);
        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setDatabaseEnabled(true);
        settings.setCacheMode(WebSettings.LOAD_NO_CACHE);
        settings.setAllowFileAccess(true);
        settings.setAllowContentAccess(true);
        settings.setSupportZoom(false);
        web.clearCache(true);
        web.clearHistory();
        web.clearFormData();
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView view, String url) {
                if (url == null) return false;
                if (url.contains("Netvora.apk") || url.endsWith(".apk")) { downloadApk(url); return true; }
                if (url.startsWith("http://") || url.startsWith("https://")) {
                    if (url.contains("netvora.local")) return false;
                    try { startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url))); } catch (Exception ignored) {}
                    return true;
                }
                return false;
            }
        });
        web.setDownloadListener((url, userAgent, contentDisposition, mimeType, contentLength) -> downloadApk(url));
        web.addJavascriptInterface(new Bridge(), "Android");
        web.loadDataWithBaseURL("https://netvora.local/", html(), "text/html", "UTF-8", null);
        setContentView(web);
    }

    @Override public void onBackPressed() {
        if (web == null) { super.onBackPressed(); return; }
        web.evaluateJavascript("(window.handleBack ? window.handleBack() : 'exit')", value -> {
            if (value == null || value.contains("exit")) finish();
        });
    }

    @Override protected void onDestroy() {
        if (web != null) { web.destroy(); web = null; }
        super.onDestroy();
    }

    private String installedVersion() {
        try {
            PackageInfo info = getPackageManager().getPackageInfo(getPackageName(), 0);
            if (info.versionName != null && !info.versionName.isEmpty()) return info.versionName;
        } catch (Exception ignored) {}
        return CURRENT_VERSION;
    }

    private void toast(final String message) {
        runOnUiThread(() -> Toast.makeText(MainActivity.this, message, Toast.LENGTH_LONG).show());
    }

    private void callJs(final String script) {
        runOnUiThread(() -> { if (web != null) web.evaluateJavascript(script, null); });
    }

    private static String jsEscape(String value) {
        if (value == null) return "";
        return value.replace("\\", "\\\\").replace("'", "\\\'").replace("\n", " ").replace("\r", " ");
    }

    private static int compareVersion(String a, String b) {
        String[] pa = a.replaceAll("[^0-9.]", "").split("\\.");
        String[] pb = b.replaceAll("[^0-9.]", "").split("\\.");
        int length = Math.max(pa.length, pb.length);
        for (int i = 0; i < length; i++) {
            int va = i < pa.length && !pa[i].isEmpty() ? Integer.parseInt(pa[i]) : 0;
            int vb = i < pb.length && !pb[i].isEmpty() ? Integer.parseInt(pb[i]) : 0;
            if (va != vb) return va > vb ? 1 : -1;
        }
        return 0;
    }

    private static String jsonValue(String json, String key) {
        String needle = "\"" + key + "\"";
        int start = json.indexOf(needle);
        if (start < 0) return "";
        int colon = json.indexOf(':', start + needle.length());
        if (colon < 0) return "";
        int quote = json.indexOf('"', colon);
        if (quote < 0) return "";
        StringBuilder out = new StringBuilder();
        for (int i = quote + 1; i < json.length(); i++) {
            char c = json.charAt(i);
            if (c == '\\' && i + 1 < json.length()) { out.append(json.charAt(++i)); continue; }
            if (c == '"') break;
            out.append(c);
        }
        return out.toString();
    }

    private void checkUpdate() {
        new Thread(() -> {
            HttpURLConnection connection = null;
            try {
                connection = (HttpURLConnection) new URL(UPDATE_URL).openConnection();
                connection.setConnectTimeout(10000);
                connection.setReadTimeout(10000);
                connection.setRequestProperty("Cache-Control", "no-cache");
                BufferedReader reader = new BufferedReader(new InputStreamReader(connection.getInputStream()));
                StringBuilder body = new StringBuilder();
                String line;
                while ((line = reader.readLine()) != null) body.append(line);
                reader.close();
                String latest = jsonValue(body.toString(), "version");
                String apk = jsonValue(body.toString(), "apk_url");
                String notes = jsonValue(body.toString(), "notes");
                if (apk.isEmpty()) apk = APK_URL;
                boolean available = !latest.isEmpty() && compareVersion(latest, installedVersion()) > 0;
                callJs("onUpdateResult('" + jsEscape(latest) + "','" + jsEscape(apk) + "','" + jsEscape(notes) + "'," + available + ")");
            } catch (Exception e) {
                callJs("onUpdateError('Could not check for updates. Check your internet connection.')");
            } finally {
                if (connection != null) connection.disconnect();
            }
        }).start();
    }

    private void downloadApk(String url) {
        final String target = (url == null || url.trim().isEmpty()) ? APK_URL : url.trim();
        runOnUiThread(() -> {
            try {
                DownloadManager manager = (DownloadManager) getSystemService(Context.DOWNLOAD_SERVICE);
                if (manager == null) { toast("Download service is not available"); return; }
                DownloadManager.Request request = new DownloadManager.Request(Uri.parse(target));
                request.setTitle("Netvora Update");
                request.setDescription("Downloading Netvora.apk");
                request.setMimeType("application/vnd.android.package-archive");
                request.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
                request.setAllowedOverMetered(true);
                request.setAllowedOverRoaming(true);
                request.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, "Netvora.apk");
                manager.enqueue(request);
                toast("Downloading Netvora update. Open Downloads when it finishes to install.");
            } catch (Exception e) {
                toast("Download failed. Please try again.");
            }
        });
    }

    private static long ipToLong(String ip) {
        String[] parts = ip.trim().split("\\.");
        if (parts.length != 4) return -1;
        long value = 0;
        for (String part : parts) {
            int number;
            try { number = Integer.parseInt(part); } catch (Exception e) { return -1; }
            if (number < 0 || number > 255) return -1;
            value = (value << 8) | number;
        }
        return value;
    }

    private static String longToIp(long value) {
        return ((value >> 24) & 255) + "." + ((value >> 16) & 255) + "." + ((value >> 8) & 255) + "." + (value & 255);
    }

    private void scanRange(final String startIp, final String endIp, final int timeoutMs) {
        new Thread(() -> {
            long start = ipToLong(startIp);
            long end = ipToLong(endIp);
            if (start < 0 || end < 0 || end < start) { callJs("scanDone(0,'Enter a valid Start IP and End IP.')"); return; }
            long totalLong = end - start + 1;
            if (totalLong > 512) { callJs("scanDone(0,'Range is too large. Scan 512 addresses or fewer at a time.')"); return; }
            final int total = (int) totalLong;
            final int timeout = Math.max(150, Math.min(timeoutMs, 3000));
            final int[] ports = {80, 443, 554, 8000, 8080, 37777, 4370, 34567, 8899, 8291, 22, 23, 53, 161, 445, 3389, 5555, 62078};
            ExecutorService pool = Executors.newFixedThreadPool(32);
            List<Future<?>> futures = new ArrayList<>();
            AtomicInteger done = new AtomicInteger();
            AtomicInteger found = new AtomicInteger();
            for (long value = start; value <= end; value++) {
                final String ip = longToIp(value);
                futures.add(pool.submit(() -> {
                    List<Integer> open = new ArrayList<>();
                    boolean reachable = false;
                    try { reachable = InetAddress.getByName(ip).isReachable(timeout); } catch (Exception ignored) {}
                    for (int port : ports) {
                        Socket socket = new Socket();
                        try { socket.connect(new InetSocketAddress(ip, port), timeout); open.add(port); }
                        catch (Exception ignored) {}
                        finally { try { socket.close(); } catch (Exception ignored) {} }
                    }
                    if (reachable || !open.isEmpty()) {
                        found.incrementAndGet();
                        StringBuilder portText = new StringBuilder();
                        for (int i = 0; i < open.size(); i++) { if (i > 0) portText.append(", "); portText.append(open.get(i)); }
                        String hostname = ""; try { String h = InetAddress.getByName(ip).getHostName(); if (h != null && !h.equals(ip)) hostname = h; } catch (Exception ignored) {} callJs("addScanResult('" + ip + "','" + jsEscape(portText.toString()) + "','" + jsEscape(hostname) + "','" + jsEscape(macForIp(ip)) + "')");
                    }
                    int finished = done.incrementAndGet();
                    callJs("updateScanProgress(" + finished + "," + total + ")");
                }));
            }
            for (Future<?> future : futures) { try { future.get(); } catch (Exception ignored) {} }
            pool.shutdown();
            callJs("scanDone(" + found.get() + ",'')");
        }).start();
    }

    private String macForIp(String ip){try{BufferedReader br=new BufferedReader(new InputStreamReader(new java.io.FileInputStream("/proc/net/arp")));String line;while((line=br.readLine())!=null){String[] p=line.trim().split(" +");if(p.length>=4&&p[0].equals(ip)&&p[3].contains(":")&&!p[3].equals("00:00:00:00:00:00")){br.close();return p[3].toUpperCase();}}br.close();}catch(Exception e){}return "";}private String md5(String s){try{java.security.MessageDigest md=java.security.MessageDigest.getInstance("MD5");byte[] d=md.digest(s.getBytes("UTF-8"));StringBuilder sb=new StringBuilder();for(byte b:d)sb.append(String.format("%02x",b));return sb.toString();}catch(Exception e){return "";}}private String headerParam(String h,String name){if(h==null)return "";String k=name+"=\"";int i=h.indexOf(k);if(i>=0){int s=i+k.length();int e=h.indexOf('\"',s);if(e>s)return h.substring(s,e);}k=name+"=";i=h.indexOf(k);if(i>=0){int s=i+k.length();int e=h.indexOf(',',s);if(e<0)e=h.length();return h.substring(s,e).trim();}return "";}private String authHeader;private String[] httpGetAuth(String url,String user,String pass){int code=0;String body="";try{for(int attempt=0;attempt<2;attempt++){HttpURLConnection c=(HttpURLConnection)new URL(url).openConnection();c.setConnectTimeout(6000);c.setReadTimeout(6000);if(attempt==1&&authHeader!=null)c.setRequestProperty("Authorization",authHeader);code=c.getResponseCode();java.io.InputStream in=code>=400?c.getErrorStream():c.getInputStream();StringBuilder sb=new StringBuilder();if(in!=null){BufferedReader br=new BufferedReader(new InputStreamReader(in,"UTF-8"));String l;while((l=br.readLine())!=null)sb.append(l).append((char)10);br.close();}body=sb.toString();if(code==401&&attempt==0){String wa=c.getHeaderField("WWW-Authenticate");if(wa==null||wa.toLowerCase().contains("basic")){authHeader="Basic "+android.util.Base64.encodeToString((user+":"+pass).getBytes("UTF-8"),android.util.Base64.NO_WRAP);}else{String realm=headerParam(wa,"realm");String nonce=headerParam(wa,"nonce");String qop=headerParam(wa,"qop");String opaque=headerParam(wa,"opaque");String uri=new URL(url).getPath();String q=new URL(url).getQuery();if(q!=null)uri=uri+"?"+q;String ha1=md5(user+":"+realm+":"+pass);String ha2=md5("GET:"+uri);String nc="00000001";String cnonce=md5(String.valueOf(System.currentTimeMillis())).substring(0,8);String resp;StringBuilder ah=new StringBuilder();ah.append("Digest username=\"").append(user).append("\", realm=\"").append(realm).append("\", nonce=\"").append(nonce).append("\", uri=\"").append(uri).append("\"");if(qop.length()>0){String qv=qop.contains("auth")?"auth":qop;resp=md5(ha1+":"+nonce+":"+nc+":"+cnonce+":"+qv+":"+ha2);ah.append(", qop=").append(qv).append(", nc=").append(nc).append(", cnonce=\"").append(cnonce).append("\"");}else{resp=md5(ha1+":"+nonce+":"+ha2);}ah.append(", response=\"").append(resp).append("\"");if(opaque.length()>0)ah.append(", opaque=\"").append(opaque).append("\"");authHeader=ah.toString();}continue;}break;}}catch(Exception e){body=String.valueOf(e.getMessage());}return new String[]{String.valueOf(code),body};}private String xmlTag(String xml,String tag){String a="<"+tag+">";String b="</"+tag+">";int i=xml.indexOf(a);if(i<0)return "";int s=i+a.length();int e=xml.indexOf(b,s);if(e<0)return "";return xml.substring(s,e).trim().replace("&amp;","&").replace("&lt;","<").replace("&gt;",">").replace("&quot;","\"");}private void collectUnv(Object o,org.json.JSONArray cams){try{if(o instanceof org.json.JSONObject){org.json.JSONObject j=(org.json.JSONObject)o;String ip=j.optString("IPAddress",j.optString("ipAddress",j.optString("IP","")));if(ip.length()>0){org.json.JSONObject c=new org.json.JSONObject();c.put("channel",cams.length()+1);c.put("ip",ip);c.put("port",80);c.put("username",j.optString("UserName",j.optString("username",j.optString("User","admin"))));c.put("password","");c.put("exposed",false);cams.put(c);}java.util.Iterator<String> it=j.keys();while(it.hasNext())collectUnv(j.get(it.next()),cams);}else if(o instanceof org.json.JSONArray){org.json.JSONArray a=(org.json.JSONArray)o;for(int i=0;i<a.length();i++)collectUnv(a.get(i),cams);}}catch(Exception e){}}private void fetchNvrCamerasNative(final String brand,final String ip,final String port,final String user,final String pass){new Thread(new Runnable(){public void run(){org.json.JSONObject result=new org.json.JSONObject();org.json.JSONArray cams=new org.json.JSONArray();String msg="";try{String base="http://"+ip+":"+port;authHeader=null;if("Hikvision".equals(brand)){String[] r=httpGetAuth(base+"/ISAPI/ContentMgmt/InputProxy/channels",user,pass);if("200".equals(r[0])){String[] blocks=r[1].split("<InputProxyChannel");for(String b:blocks){String cip=xmlTag(b,"ipAddress");if(cip.length()==0)continue;org.json.JSONObject c=new org.json.JSONObject();c.put("channel",xmlTag(b,"id"));c.put("ip",cip);String mp=xmlTag(b,"managePortNo");try{c.put("port",mp.length()>0?Integer.parseInt(mp):80);}catch(Exception e){c.put("port",80);}c.put("username",xmlTag(b,"userName"));String pw=xmlTag(b,"password");c.put("password",pw);c.put("exposed",pw.length()>0);cams.put(c);}msg=cams.length()>0?"Cameras returned by Hikvision ISAPI. Password shown only where the NVR returned it in plaintext.":"Logged in, but no IP camera channels were returned by ISAPI.";}else if("401".equals(r[0]))msg="Login failed. Check NVR username/password and HTTP port.";else msg="Hikvision ISAPI request failed (HTTP "+r[0]+"). Check IP, HTTP port and that ISAPI is enabled.";}else if("Dahua".equals(brand)){String[] r=httpGetAuth(base+"/cgi-bin/configManager.cgi?action=getConfig&name=RemoteDevice",user,pass);if("200".equals(r[0])){java.util.TreeMap<Integer,org.json.JSONObject> map=new java.util.TreeMap<Integer,org.json.JSONObject>();for(String line:r[1].split(String.valueOf((char)10))){int lb=line.indexOf('[');int rb=line.indexOf(']');int eq=line.indexOf('=');if(lb<0||rb<0||eq<0||!line.contains("RemoteDevice"))continue;try{int idx=Integer.parseInt(line.substring(lb+1,rb));String field=line.substring(rb+2,eq);String val=line.substring(eq+1).trim();org.json.JSONObject c=map.get(idx);if(c==null){c=new org.json.JSONObject();c.put("channel",idx+1);c.put("ip","");c.put("port",80);c.put("username","");c.put("password","");c.put("exposed",false);map.put(idx,c);}if(field.equals("Address"))c.put("ip",val);else if(field.equals("UserName"))c.put("username",val);else if(field.equals("Port")){try{c.put("port",Integer.parseInt(val));}catch(Exception e){}}}catch(Exception e){}}for(org.json.JSONObject c:map.values())if(c.optString("ip").length()>0)cams.put(c);msg=cams.length()>0?"Cameras listed from Dahua config. Password not exposed by this NVR.":"Logged in, but no remote cameras were returned. Password not exposed by this NVR.";}else if("401".equals(r[0]))msg="Login failed. Check NVR username/password and HTTP port.";else msg="Dahua API request failed (HTTP "+r[0]+"). Password not exposed by this NVR.";}else if("UNV".equals(brand)){String[] r=httpGetAuth(base+"/LAPI/V1.0/Channel/IPCameraInfo",user,pass);if("200".equals(r[0])){try{collectUnv(new org.json.JSONObject(r[1]),cams);}catch(Exception e){}msg=cams.length()>0?"Cameras listed from UNV LAPI. Password not exposed by this NVR.":"UNV did not return a camera list here. Password not exposed by this NVR. Use EZTools/official export for channel details.";}else if("401".equals(r[0]))msg="Login failed. Check NVR username/password and HTTP port.";else msg="UNV LAPI request failed (HTTP "+r[0]+"). Password not exposed by this NVR.";}else{msg="Other brand: no official API is implemented in this build. Use the manufacturer tool/export. Password not exposed by this NVR.";}result.put("message",msg);result.put("cameras",cams);}catch(Exception e){try{result.put("message","Could not connect to the NVR. Check IP, port, network and admin login.");result.put("cameras",cams);}catch(Exception e2){}}callJs("onNvrCameras("+result.toString().replace("</","<"+(char)92+"/")+")");}}).start();}private void testCameraLoginNative(final String brand,final String ip,final String port,final String user,final String pass,final int index){new Thread(new Runnable(){public void run(){String path="/";if("Hikvision".equals(brand))path="/ISAPI/System/deviceInfo";else if("Dahua".equals(brand))path="/cgi-bin/magicBox.cgi?action=getSystemInfo";else if("UNV".equals(brand))path="/LAPI/V1.0/System/DeviceInfo";authHeader=null;String[] r=httpGetAuth("http://"+ip+":"+port+path,user,pass);boolean ok="200".equals(r[0]);String msg=ok?"camera accepted the login (HTTP 200).":"HTTP "+r[0]+" from camera.";callJs("onCameraTest("+index+","+ok+",'"+jsEscape(msg)+"')");}}).start();}private void discoverDevicesNative(){new Thread(new Runnable(){public void run(){org.json.JSONObject result=new org.json.JSONObject();org.json.JSONArray devices=new org.json.JSONArray();java.util.HashSet<String> seen=new java.util.HashSet<String>();android.net.wifi.WifiManager.MulticastLock lock=null;try{try{android.net.wifi.WifiManager wm=(android.net.wifi.WifiManager)getApplicationContext().getSystemService(WIFI_SERVICE);lock=wm.createMulticastLock("netvora-discovery");lock.setReferenceCounted(false);lock.acquire();}catch(Exception e){}String uuid=java.util.UUID.randomUUID().toString();String sadp="<?xml version=\"1.0\" encoding=\"utf-8\"?><Probe><Uuid>"+uuid+"</Uuid><Types>inquiry</Types></Probe>";probeUdp(37020,sadp,"SADP",devices,seen);String onvif="<s:Envelope xmlns:s=\"http://www.w3.org/2003/05/soap-envelope\" xmlns:a=\"http://schemas.xmlsoap.org/ws/2004/08/addressing\" xmlns:d=\"http://schemas.xmlsoap.org/ws/2005/04/discovery\" xmlns:dn=\"http://www.onvif.org/ver10/network/wsdl\"><s:Header><a:Action>http://schemas.xmlsoap.org/ws/2005/04/discovery/Probe</a:Action><a:MessageID>urn:uuid:"+uuid+"</a:MessageID><a:To>urn:schemas-xmlsoap-org:ws:2005:04:discovery</a:To></s:Header><s:Body><d:Probe><d:Types>dn:NetworkVideoTransmitter</d:Types></d:Probe></s:Body></s:Envelope>";probeUdp(3702,onvif,"ONVIF",devices,seen);result.put("devices",devices);result.put("message",devices.length()>0?"Found "+devices.length()+" device(s) by SADP/ONVIF discovery.":"No SADP/ONVIF devices responded. Check same Wi-Fi/LAN, multicast and that devices are powered.");}catch(Exception e){try{result.put("devices",devices);result.put("message","Discovery failed on this network. Try the IP Scanner range scan.");}catch(Exception e2){}}try{if(lock!=null&&lock.isHeld())lock.release();}catch(Exception e){}callJs("onDiscovery("+result.toString()+")");}}).start();}private void probeUdp(int port,String payload,String source,org.json.JSONArray devices,java.util.HashSet<String> seen){java.net.MulticastSocket socket=null;try{socket=new java.net.MulticastSocket();socket.setSoTimeout(400);byte[] data=payload.getBytes("UTF-8");java.net.InetAddress group=java.net.InetAddress.getByName("239.255.255.250");socket.send(new java.net.DatagramPacket(data,data.length,group,port));long end=System.currentTimeMillis()+3000;byte[] buf=new byte[8192];while(System.currentTimeMillis()<end){try{java.net.DatagramPacket p=new java.net.DatagramPacket(buf,buf.length);socket.receive(p);String body=new String(p.getData(),0,p.getLength(),"UTF-8");String from=p.getAddress().getHostAddress();org.json.JSONObject d=new org.json.JSONObject();d.put("source",source);if("SADP".equals(source)){String ip=xmlTag(body,"IPv4Address");if(ip.length()==0)ip=xmlTag(body,"IPAddress");if(ip.length()==0)ip=from;d.put("ip",ip);String model=xmlTag(body,"DeviceType");if(model.length()==0)model=xmlTag(body,"Model");d.put("model",model);String sn=xmlTag(body,"DeviceSN");if(sn.length()==0)sn=xmlTag(body,"SerialNumber");d.put("serial",sn);d.put("mac",xmlTag(body,"MAC"));String fw=xmlTag(body,"SoftwareVersion");if(fw.length()==0)fw=xmlTag(body,"FirmwareVersion");d.put("firmware",fw);String act=xmlTag(body,"Activated");if(act.length()==0)act=xmlTag(body,"Activation");d.put("activation",act);}else{String x=xmlTag(body,"XAddrs");String ip=from;int hi=x.indexOf("http://");if(hi>=0){String rest=x.substring(hi+7);int slash=rest.indexOf('/');int space=rest.indexOf(' ');int cut=slash<0?space:(space<0?slash:Math.min(slash,space));String host=cut>0?rest.substring(0,cut):rest;int colon=host.indexOf(':');ip=colon>0?host.substring(0,colon):host;}d.put("ip",ip);String scopes=xmlTag(body,"Scopes");String model="";for(String sc:scopes.split(" ")){if(sc.contains("/hardware/"))model=sc.substring(sc.lastIndexOf('/')+1).replace("%20"," ");if(sc.contains("/name/")&&model.length()==0)model=sc.substring(sc.lastIndexOf('/')+1).replace("%20"," ");}d.put("model",model);d.put("serial","");d.put("mac","");d.put("firmware","");d.put("activation","");}String key=source+"|"+d.optString("ip")+"|"+d.optString("serial")+"|"+d.optString("mac");if(!seen.contains(key)){seen.add(key);devices.put(d);}}catch(java.net.SocketTimeoutException e){}}}catch(Exception e){}try{if(socket!=null)socket.close();}catch(Exception e){}}public class Bridge {
        @JavascriptInterface public String getVersion() { return installedVersion(); }
        @JavascriptInterface public void checkUpdate() { MainActivity.this.checkUpdate(); }
        @JavascriptInterface public void downloadUpdate(String url) { downloadApk(url); }
        @JavascriptInterface public void discoverDevices(){discoverDevicesNative();} @JavascriptInterface public void fetchNvrCameras(String brand,String ip,String port,String user,String pass){fetchNvrCamerasNative(brand,ip,port,user,pass);} @JavascriptInterface public void testCameraLogin(String brand,String ip,String port,String user,String pass,int index){testCameraLoginNative(brand,ip,port,user,pass,index);} @JavascriptInterface public void scanRange(String startIp, String endIp, int timeoutMs) { MainActivity.this.scanRange(startIp, endIp, timeoutMs); }
        @JavascriptInterface public void openUrl(String url) {
            try { startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url))); }
            catch (Exception e) { toast("Could not open this device"); }
        }
    }

    private String html() {
        return "<!doctype html><html><head><meta charset='utf-8'>"
            + "<meta name='viewport' content='width=device-width,initial-scale=1,viewport-fit=cover'>"
            + "<title>Netvora</title><style>"
            + "*{box-sizing:border-box}body{margin:0;font-family:Arial,sans-serif;background:#07111f;color:#eef6ff}"
            + "header{position:sticky;top:0;z-index:20;display:flex;align-items:center;gap:12px;padding:14px 16px;background:#0b1b30;border-bottom:1px solid #1d3a5c}"
            + ".burger{width:44px;height:44px;border:0;border-radius:12px;background:#12365e;color:#fff;font-size:24px}"
            + ".brand{font-size:22px;font-weight:800;flex:1}.brand small{display:block;font-size:12px;color:#8fb8dd;font-weight:400}"
            + ".pill{background:#0e7490;border-radius:999px;padding:6px 10px;font-size:13px;font-weight:700}"
            + "#overlay{position:fixed;inset:0;background:rgba(0,0,0,.55);opacity:0;pointer-events:none;transition:opacity .3s ease;z-index:30}"
            + "#overlay.open{opacity:1;pointer-events:auto}"
            + "#sidebar{position:fixed;top:0;left:0;bottom:0;width:82%;max-width:320px;background:#0b1b30;z-index:40;transform:translateX(-105%);transition:transform .32s ease;padding:20px 14px;box-shadow:8px 0 30px rgba(0,0,0,.45);overflow-y:auto}"
            + "#sidebar.open{transform:translateX(0)}"
            + ".sideTitle{font-size:26px;font-weight:800;padding:4px 8px 2px}.sideSub{color:#8fb8dd;padding:0 8px 18px;font-size:13px}"
            + ".nav{display:block;width:100%;text-align:left;border:0;border-radius:14px;background:transparent;color:#eef6ff;padding:15px 14px;font-size:16px;margin:4px 0}"
            + ".nav.active{background:#0e7490;font-weight:700}.nav:active{background:#155e75}"
            + "main{padding:16px;max-width:760px;margin:0 auto}.page{display:none}.page.active{display:block;animation:fade .25s ease}"
            + "@keyframes fade{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:none}}"
            + "h1{font-size:26px;margin:4px 0 8px}h2{font-size:19px;margin:0 0 12px}.muted{color:#9fc0dc;line-height:1.45}"
            + ".card{background:#0d2138;border:1px solid #1d3a5c;border-radius:18px;padding:16px;margin:14px 0}"
            + ".hero{background:linear-gradient(135deg,#0e7490,#12365e);border-radius:20px;padding:20px;margin-bottom:14px}"
            + ".grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}.tile{border:1px solid #1d3a5c;background:#0d2138;color:#fff;border-radius:16px;padding:16px;text-align:left;font-size:16px;font-weight:700;min-height:86px}"
            + ".tile small{display:block;color:#9fc0dc;font-weight:400;margin-top:6px;line-height:1.35}"
            + "label{display:block;color:#b9d6ee;font-size:13px;margin:12px 0 6px}"
            + "input,select,textarea{width:100%;border:1px solid #2b5078;border-radius:12px;background:#07182b;color:#fff;padding:13px;font-size:16px}"
            + "textarea{min-height:96px}.row{display:grid;grid-template-columns:1fr 1fr;gap:12px}"
            + ".btn{width:100%;border:0;border-radius:14px;background:#0891b2;color:#fff;padding:15px;font-size:16px;font-weight:800;margin-top:14px}"
            + ".btn.secondary{background:#12365e}.btn.danger{background:#991b1b;width:auto;padding:9px 12px;margin:0;font-size:14px}"
            + ".btn.small{width:auto;padding:9px 12px;margin:0;font-size:14px}"
            + ".item{background:#0d2138;border:1px solid #1d3a5c;border-radius:16px;padding:14px;margin:10px 0}"
            + ".itemTop{display:flex;justify-content:space-between;gap:10px;align-items:flex-start}.actions{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}"
            + ".statRow{display:grid;grid-template-columns:1fr 1fr 1fr;gap:10px}.stat{background:rgba(255,255,255,.12);border-radius:14px;padding:12px;text-align:center}"
            + ".stat b{display:block;font-size:22px}.stat span{font-size:12px;color:#d6ecff}"
            + ".progressWrap{height:12px;background:#07182b;border-radius:999px;overflow:hidden;margin-top:12px}"
            + "#scanBar{height:100%;width:0;background:#22d3ee;transition:width .25s ease}"
            + ".btn:disabled{opacity:.65}.badge{display:inline-block;background:#164e63;color:#a5f3fc;border-radius:999px;padding:2px 9px;font-size:12px;font-weight:700;margin-left:6px}.result{white-space:pre-wrap;line-height:1.55;background:#07182b;border-radius:12px;padding:13px;margin-top:12px;min-height:20px}"
            + "</style></head><body>"
            + "<header><button class='burger' onclick='openSidebar()'>&#9776;</button>"
            + "<div class='brand'>Netvora<small id='pageTitle'>Home Dashboard</small></div>"
            + "<div class='pill'>v<span class='appVersion'>2.6.1</span></div></header>"
            + "<div id='overlay' onclick='closeSidebar()'></div>"
            + "<aside id='sidebar'><div class='sideTitle'>Netvora</div><div class='sideSub'>CCTV, network and ZK assistant<br>Version <span class='appVersion'>2.6.1</span></div>"
            + "<button class='nav active' data-page='home' onclick=\"go('home')\">&#127968; Home Dashboard</button>"
            + "<button class='nav' data-page='devices' onclick=\"go('devices')\">&#128247; Device Management</button>"
            + "<button class='nav' data-page='scanner' onclick=\"go('scanner')\">&#128269; IP Scanner</button>" + "<button class='nav' data-page='saved' onclick=\"go('saved')\">&#128278; Saved Devices</button>" + "<button class='nav' data-page='nvrpass' onclick=\"go('nvrpass')\">&#128272; NVR Camera Passwords</button>"
            + "<button class='nav' data-page='batch' onclick=\"go('batch')\">&#128203; Batch IP Plan</button>"
            + "<button class='nav' data-page='calculator' onclick=\"go('calculator')\">&#129518; Calculator</button>"
            + "<button class='nav' data-page='memory' onclick=\"go('memory')\">&#128190; Site Memory</button>"
            + "<button class='nav' data-page='update' onclick=\"go('update')\">&#11015; Check Update</button>" + "<button class='nav' data-page='reset' onclick=\"go('reset')\">&#128273; Device Reset</button>"
            + "</aside><main>"
            + "<section id='page-home' class='page active'><div class='hero'><h1>Home Dashboard</h1>"
            + "<p class='muted' style='color:#e0f2fe'>Manage cameras, NVRs, network devices and ZK attendance/access devices from one place.</p>"
            + "<div class='statRow'><div class='stat'><b id='statDevices'>0</b><span>Devices</span></div>"
            + "<div class='stat'><b id='statMemory'>0</b><span>Site notes</span></div>"
            + "<div class='stat'><b class='appVersion'>2.6.1</b><span>Version</span></div></div></div>"
            + "<div class='grid'>"
            + "<button class='tile' onclick=\"go('devices')\">Device Management<small>Add and open saved devices</small></button>"
            + "<button class='tile' onclick=\"go('scanner')\">IP Scanner<small>Scan a Start IP to End IP range</small></button>" + "<button class='tile' onclick=\"go('saved')\">Saved Devices<small>View, search and clean saved devices</small></button>" + "<button class='tile' onclick=\"go('nvrpass')\">NVR Camera Passwords<small>Get camera passwords from NVR</small></button>"
            + "<button class='tile' onclick=\"go('batch')\">Batch IP Plan<small>Create IP lists for projects</small></button>"
            + "<button class='tile' onclick=\"go('calculator')\">Calculator<small>Subnet and storage tools</small></button>"
            + "<button class='tile' onclick=\"go('memory')\">Site Memory<small>Save site notes on this phone</small></button>"
            + "<button class='tile' onclick=\"go('reset')\">Device Reset<small>Official reset request assistant</small></button>" + "<button class='tile' onclick=\"go('update')\">Check Update<small>Download updates inside the app</small></button>"
            + "</div></section>"
            + "<section id='page-devices' class='page'><h1>Device Management</h1><p class='muted'>Saved devices stay on this phone.</p>"
            + "<div class='card'><h2>Add device</h2><label>Device name</label><input id='devName' placeholder='Main Gate Camera'>"
            + "<div class='row'><div><label>IP address</label><input id='devIp' inputmode='decimal' placeholder='192.168.1.64'></div>"
            + "<div><label>Type</label><select id='devType'><option>Camera</option><option>NVR / DVR</option><option>ZK Device</option><option>Switch</option><option>Router</option><option>Other</option></select></div></div>"
            + "<div class='row'><div><label>Username</label><input id='devUser' placeholder='admin'></div>"
            + "<div><label>Password</label><input id='devPass' type='password' placeholder='Password'></div></div>"
            + "<label>Notes</label><textarea id='devNotes' placeholder='Location, model, port, remarks'></textarea>"
            + "<button class='btn' onclick='addDevice()'>Save Device</button></div>"
            + "<label>Search devices</label><input id='devSearch' placeholder='Search name, IP or type' oninput='renderDevices()'>"
            + "<div id='deviceList'></div>" + "<div class='card'><h2>Saved Devices</h2><p class='muted'>Saved devices with type, hostname and open ports. Duplicates are prevented by IP address.</p><label>Search saved devices</label><input id='devSavedSearch' placeholder='Search name, IP, type, hostname or port' oninput='renderSavedDevices()'><button class='btn secondary' onclick='cleanDuplicates()'>Clean Duplicates</button><div id='devSavedList'></div></div></section>"
            + "<section id='page-saved' class='page'><h1>Saved Devices</h1><p class='muted'>Devices saved on this phone, with type, hostname and open ports.</p><div class='card'><label>Search saved devices</label><input id='savedSearch' placeholder='Search name, IP, type, hostname or port' oninput='renderSavedDevices()'><button class='btn secondary' onclick='cleanDuplicates()'>Clean Duplicates</button><div id='savedList'></div></div></section>" + "<section id='page-scanner' class='page'><h1>IP Scanner</h1><p class='muted'>Scan the same Wi-Fi/LAN for cameras, NVRs and ZK devices.</p>"
            + "<div class='card'><div class='row'><div><label>Start IP</label><input id='scanStart' inputmode='decimal' value='192.168.1.1'></div>"
            + "<div><label>End IP</label><input id='scanEnd' inputmode='decimal' value='192.168.1.254'></div></div>"
            + "<label>Timeout per device</label><select id='scanTimeout'><option value='350'>Fast (350 ms)</option><option value='700' selected>Normal (700 ms)</option><option value='1500'>Slow network (1500 ms)</option></select>"
            + "<button class='btn' id='scanBtn' onclick='startScan()'>Start Scan</button>"
            + "<div class='progressWrap'><div id='scanBar'></div></div><p class='muted' id='scanStatus'>Ready.</p></div>"
            + "<div class='card'><h2>SADP / ONVIF Discovery</h2><p class='muted'>Experimental: sends Hikvision SADP (UDP 37020) and ONVIF WS-Discovery (UDP 3702) multicast probes on this Wi-Fi/LAN and lists responding devices with model, serial, MAC, IP and firmware when returned. Test on site; some networks block multicast.</p><button class='btn' onclick='discoverDevices()'>Discover SADP / ONVIF Devices</button><div id='discoveryStatus' class='muted'></div><div id='discoveryResults'></div></div><div id='scanResults'></div></section>"
            + "<section id='page-batch' class='page'><h1>Batch IP Plan</h1><p class='muted'>Generate a clean IP list for cameras or other devices.</p>"
            + "<div class='card'><label>Start IP</label><input id='batchStart' inputmode='decimal' value='192.168.1.101'>"
            + "<div class='row'><div><label>Count</label><input id='batchCount' type='number' value='16' min='1' max='512'></div>"
            + "<div><label>Step</label><input id='batchStep' type='number' value='1' min='1' max='20'></div></div>"
            + "<label>Name prefix</label><input id='batchPrefix' value='Camera'>"
            + "<button class='btn' onclick='makeBatch()'>Generate Plan</button>"
            + "<label>Result</label><textarea id='batchOut' placeholder='Your IP plan will appear here'></textarea>"
            + "<button class='btn secondary' onclick='copyBatch()'>Copy Plan</button></div></section>"
            + "<section id='page-calculator' class='page'><h1>Calculator</h1>"
            + "<div class='card'><h2>Subnet calculator</h2><div class='row'><div><label>IP address</label><input id='calcIp' value='192.168.1.64'></div>"
            + "<div><label>CIDR</label><input id='calcCidr' type='number' value='24' min='0' max='32'></div></div>"
            + "<button class='btn' onclick='calcSubnet()'>Calculate Subnet</button><div class='result' id='subnetOut'>Enter an IP and CIDR.</div></div>"
            + "<div class='card'><h2>CCTV storage calculator</h2><div class='row'><div><label>Cameras</label><input id='storCams' type='number' value='8'></div>"
            + "<div><label>Bitrate per camera (Mbps)</label><input id='storRate' type='number' value='4' step='0.1'></div></div>"
            + "<label>Recording days</label><input id='storDays' type='number' value='30'>"
            + "<button class='btn' onclick='calcStorage()'>Calculate Storage</button><div class='card'><h2>Bandwidth calculator</h2><label>Device type</label><select id='bwType'><option>IPC</option><option>NVR</option><option>DVR</option></select><div class='row'><div><label>Channels</label><input id='bwChannels' type='number' value='8'></div><div><label>Resolution</label><select id='bwRes'><option value='1'>720p (1MP)</option><option value='2' selected>1080p (2MP)</option><option value='3'>3MP</option><option value='4'>4MP</option><option value='5'>5MP</option><option value='8'>4K (8MP)</option></select></div></div><div class='row'><div><label>FPS</label><input id='bwFps' type='number' value='25'></div><div><label>Encoding</label><select id='bwEnc'><option>H.265</option><option>H.264</option></select></div></div><button class='btn' onclick='calcBandwidth()'>Calculate Bandwidth</button><div class='result' id='bwOut'></div></div><div class='card'><h2>Disk calculator</h2><label>Mode</label><select id='diskMode'><option value='space'>Recording Space</option><option value='time'>Recording Time</option></select><div class='row'><div><label>Resolution</label><select id='diskRes'><option value='1'>720p (1MP)</option><option value='2' selected>1080p (2MP)</option><option value='3'>3MP</option><option value='4'>4MP</option><option value='5'>5MP</option><option value='8'>4K (8MP)</option></select></div><div><label>Encoding</label><select id='diskEnc'><option>H.265</option><option>H.264</option></select></div></div><div class='row'><div><label>FPS</label><input id='diskFps' type='number' value='25'></div><div><label>Camera number</label><input id='diskCams' type='number' value='8'></div></div><div class='row'><div><label>Recording days</label><input id='diskDays' type='number' value='30'></div><div><label>HDD size (GB)</label><input id='diskHdd' type='number' value='4000'></div></div><label>Manual bitrate per camera Mbps (0 = auto)</label><input id='diskBitrate' type='number' value='0' step='0.1'><button class='btn' onclick='calcDisk()'>Calculate Disk</button><div class='result' id='diskOut'></div></div><div class='card'><h2>Focal length calculator</h2><label>Sensor size</label><select id='focalSensor'><option value='3.6'>1/4 inch</option><option value='4.8'>1/3 inch</option><option value='5.6' selected>1/2.8 inch</option><option value='5.9'>1/2.7 inch</option><option value='6.4'>1/2 inch</option><option value='7.2'>1/1.8 inch</option></select><div class='row'><div><label>Object distance (m)</label><input id='focalDist' type='number' value='20'></div><div><label>Object / scene width (m)</label><input id='focalWidth' type='number' value='10'></div></div><button class='btn' onclick='calcFocal()'>Calculate Focal Length</button><div class='result' id='focalOut'></div></div><div class='card'><h2>NVR channel calculator</h2><div class='row'><div><label>NVR number</label><input id='nvrCalcNvrs' type='number' value='1'></div><div><label>IPC number</label><input id='nvrCalcIpcs' type='number' value='16'></div></div><div class='row'><div><label>Main stream Mbps</label><input id='nvrCalcMain' type='number' value='4' step='0.1'></div><div><label>Sub stream Mbps</label><input id='nvrCalcSub' type='number' value='0.5' step='0.1'></div></div><button class='btn' onclick='calcNvrChannels()'>Calculate Incoming Bandwidth</button><div class='result' id='nvrCalcOut'></div></div><div class='card'><h2>PoE calculator</h2><div class='row'><div><label>Cameras</label><input id='poeCams' type='number' value='8'></div><div><label>Watts per camera</label><input id='poeWatts' type='number' value='12' step='0.1'></div></div><label>Switch PoE budget (W)</label><input id='poeBudget' type='number' value='120'><button class='btn' onclick='calcPoe()'>Calculate PoE</button><div class='result' id='poeOut'></div></div><div class='result' id='storageOut'>Enter camera details.</div></div></section>"
            + "<section id='page-memory' class='page'><h1>Site Memory</h1><p class='muted'>Keep site details and reminders on this phone.</p>"
            + "<div class='card'><label>Site name</label><input id='memSite' placeholder='Customer / site name'>"
            + "<label>Notes</label><textarea id='memNotes' placeholder='NVR location, network details, pending work'></textarea>"
            + "<button class='btn' onclick='addMemory()'>Save Site Note</button></div><div id='memoryList'></div></section>"
            + "<section id='page-reset' class='page'><h1>Device Reset</h1><div class='card'><p class='muted'>Official reset assistant only. This page does not generate or bypass manufacturer reset keys and does not crack passwords. It prepares a reset request summary to send to your supplier or manufacturer.</p><label>Use saved / scanned device (auto-fill)</label><select id='resetDevicePick' onchange='applyResetDevicePick()'><option value=''>Select saved / scanned device (optional)</option></select><label>Brand *</label><select id='resetBrand'><option value=''>Select brand</option><option>Hikvision</option><option>Dahua</option><option>UNV</option><option>Other</option></select><label>Device IP *</label><input id='resetIp' placeholder='192.168.1.100'><label>Model *</label><input id='resetModel' placeholder='Model'><label>Serial number *</label><input id='resetSerial' placeholder='Serial number'><label>MAC</label><input id='resetMac' placeholder='AA:BB:CC:DD:EE:FF'><label>Site / customer</label><input id='resetSite' placeholder='Site or customer'><label>Contact email</label><input id='resetEmail' type='email' placeholder='you@example.com'><div id='resetStatus' class='muted' style='margin:8px 0'></div><button class='btn' onclick='generateResetRequest()'>Generate Reset Request</button><label>XML request (copy as .xml)</label><textarea id='resetXml' rows='8' readonly></textarea><button class='btn secondary' onclick='copyResetText(0)'>Copy XML</button><label>Text request (copy as .txt / email)</label><textarea id='resetTxt' rows='8' readonly></textarea><button class='btn secondary' onclick='copyResetText(1)'>Copy Text</button></div><div class='card'><h3>Official reset flow</h3><p class='muted'><b>Hikvision:</b> 1) Open SADP or HiTools on a PC on the same network. 2) Select the device and export the reset XML file. 3) Email that XML with this summary to your supplier or Hikvision support. 4) Receive the reset key/code. 5) Apply the key in SADP/HiTools and set a new admin password.</p><p class='muted'><b>Dahua:</b> 1) Open ConfigTool and find the device. 2) Use the official password reset option (QR code / email flow shown by the tool or device). 3) Send the request to the shown email/supplier. 4) Enter the received code in ConfigTool and set a new password.</p><p class='muted'><b>UNV:</b> 1) Open EZTools and find the device. 2) Use the official reset/export option and email the request to your supplier/UNV support, or use the physical reset button on the device as instructed in its manual. 3) Apply the received code in EZTools if provided and set a new password.</p><p class='muted'><b>Other:</b> Contact the supplier/manufacturer with the summary above and follow their official reset process.</p><p class='muted'>If the admin password is known, factory reset should only be done after official device login or official API, with confirmation, because settings and recordings configuration may be lost.</p><label>Received reset key/code (reference only, not saved)</label><input id='resetKey' autocomplete='off' placeholder='Paste received key/code here while applying it in the official tool'><button class='btn secondary' onclick='clearReset()'>Clear Key and Request</button></div></section>" + "<section id='page-nvrpass' class='page'><h1>NVR Camera Passwords</h1><div class='card'><p class='muted'>Enter your NVR admin login. Credentials are used only inside this app to call the NVR official API, are never saved, logged or uploaded, and the password field is cleared after connecting. A camera password is shown only if the NVR API itself returns it in plaintext.</p><label>NVR IP</label><input id='nvrIp' placeholder='192.168.1.100'><label>Brand</label><select id='nvrBrand'><option>Hikvision</option><option>Dahua</option><option>UNV</option><option>Other</option></select><label>HTTP Port</label><input id='nvrPort' value='80' inputmode='numeric'><label>Username</label><input id='nvrUser' value='admin' autocomplete='off'><label>Admin Password</label><input id='nvrPass' type='password' autocomplete='off'><button class='btn' onclick='loadNvrCameras()'>Get Camera Passwords</button><button class='btn secondary' onclick='clearNvr()'>Clear</button><div id='nvrStatus' class='muted'></div><div id='nvrResults'></div></div><div class='card'><h3>Guidance</h3><p class='muted'>Hikvision ISAPI may return camera passwords in plaintext after admin login. Dahua and UNV usually encrypt or do not expose camera passwords, so those cameras show: Password not exposed by this NVR. This app does not brute-force, decrypt, exploit or bypass password reset/security.</p><p class='muted'>IP change / re-add: 1) Open the camera web page and log in with the known camera password. 2) Change the camera IP to a free address on the same subnet as the NVR. 3) In the NVR, delete the old channel entry and re-add the camera with the new IP, username and known password. 4) Use Test Camera Login here when a password was exposed, or test in the NVR channel settings.</p></div></section>" + "<section id='page-update' class='page'><h1>Check Update</h1>"
            + "<div class='card'><p class='muted'>Installed version</p><h2>v<span class='appVersion'>2.6.1</span></h2>"
            + "<div class='result' id='updateStatus'>Tap Check Update to see if a newer Netvora version is available.</div>"
            + "<button class='btn' onclick='checkUpdate()'>Check Update</button>"
            + "<button class='btn secondary' id='downloadBtn' onclick='downloadUpdate()'>Download Update</button>"
            + "<p class='muted'>The APK downloads directly inside Netvora to your Downloads folder. No browser or GitHub page opens.</p></div></section>"
            + "</main><script>"
            + "var currentPage='home';var latestApkUrl='';var scanCount=0;var scanResultsData=[];"
            + "var titles={home:'Home Dashboard',devices:'Device Management',scanner:'IP Scanner',saved:'Saved Devices',batch:'Batch IP Plan',calculator:'Calculator',memory:'Site Memory',update:'Check Update'};"
            + "function el(id){return document.getElementById(id);}"
            + "function esc(s){return String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/\"/g,'&quot;');}"
            + "function openSidebar(){el('sidebar').classList.add('open');el('overlay').classList.add('open');}"
            + "function closeSidebar(){el('sidebar').classList.remove('open');el('overlay').classList.remove('open');}"
            + "function go(page){if(!titles[page]||!el('page-'+page))page='home';currentPage=page;var pages=document.querySelectorAll('.page');for(var i=0;i<pages.length;i++){pages[i].classList.remove('active');}"
            + "el('page-'+page).classList.add('active');var navs=document.querySelectorAll('.nav');for(var j=0;j<navs.length;j++){navs[j].classList.toggle('active',navs[j].getAttribute('data-page')===page);}"
            + "el('pageTitle').textContent=titles[page]||'Netvora';closeSidebar();window.scrollTo(0,0);refreshStats();if(page==='saved'||page==='devices')renderDevices();if(page==='reset')populateResetDevices();}"
            + "function handleBack(){if(el('sidebar').classList.contains('open')){closeSidebar();return 'handled';}if(currentPage!=='home'){go('home');return 'handled';}return 'exit';}"
            + "function load(key){try{return JSON.parse(localStorage.getItem(key)||'[]');}catch(e){return [];}}"
            + "function save(key,value){localStorage.setItem(key,JSON.stringify(value));refreshStats();}"
            + "function refreshStats(){el('statDevices').textContent=getDevices().length;el('statMemory').textContent=load('netvora_memory').length;}"
            + "function parsePorts(p){if(!p)return[];if(Object.prototype.toString.call(p)==='[object Array]')return p;return String(p).split(',').map(function(x){return parseInt(x,10);}).filter(function(x){return !isNaN(x);});}function hasPort(ports,p){return ports.indexOf(p)>=0;}function hostHas(h,words){for(var i=0;i<words.length;i++){if(h.indexOf(words[i])>=0)return true;}return false;}function vendorGuess(hostname,mac){var h=String(hostname||'').toLowerCase();var oui=String(mac||'').toUpperCase().slice(0,8);var map={'50:C7:BF':'TP-Link','44:19:B6':'Hikvision','3C:EF:8C':'Dahua','00:17:61':'ZKTeco','64:09:80':'Xiaomi','28:6C:07':'Xiaomi','F0:18:98':'Apple','00:E0:FC':'Huawei'};if(map[oui])return map[oui];var pairs=[['etisalat','Etisalat'],['archer','TP-Link'],['tp-link','TP-Link'],['tplink','TP-Link'],['tapo','TP-Link'],['imou','Imou / Dahua'],['dahua','Dahua'],['hikvision','Hikvision'],['ezviz','EZVIZ / Hikvision'],['uniview','Uniview'],['v380','V380'],['galaxy','Samsung'],['samsung','Samsung'],['redmi','Xiaomi'],['xiaomi','Xiaomi'],['iphone','Apple'],['huawei','Huawei'],['honor','Honor'],['oppo','OPPO'],['realme','realme'],['oneplus','OnePlus'],['vivo','vivo'],['infinix','Infinix'],['tecno','TECNO'],['pixel','Google'],['benco','Benco'],['zkteco','ZKTeco']];for(var i=0;i<pairs.length;i++)if(h.indexOf(pairs[i][0])>=0)return pairs[i][1];return '';}function macLine(d){var v=d.vendor||vendorGuess(d.hostname,d.mac);var s='';if(d.mac)s+='<div class=muted>MAC: '+esc(d.mac)+'</div>';if(v)s+='<div class=muted>Vendor: '+esc(v)+'</div>';return s;}var nvrCams=[];var nvrBrand='';function loadNvrCameras(){var ip=el('nvrIp').value.trim();var brand=el('nvrBrand').value;var user=el('nvrUser').value.trim();var pass=el('nvrPass').value;var port=el('nvrPort').value.trim()||'80';var st=el('nvrStatus');if(!ip||!user||!pass){st.textContent='Enter NVR IP, username and admin password.';return;}nvrBrand=brand;st.textContent='Connecting to the NVR using its official API...';el('nvrResults').innerHTML='';if(window.Android&&Android.fetchNvrCameras){Android.fetchNvrCameras(brand,ip,port,user,pass);}else{st.textContent='NVR API bridge is not available in this build.';}el('nvrPass').value='';}function clearNvr(){el('nvrPass').value='';nvrCams=[];el('nvrResults').innerHTML='';el('nvrStatus').textContent='Cleared. Credentials were not saved.';}window.onNvrCameras=function(data){var st=el('nvrStatus');var box=el('nvrResults');nvrCams=(data&&data.cameras)||[];st.textContent=(data&&data.message)||'';if(!nvrCams.length){box.innerHTML='';return;}var q=String.fromCharCode(39);var html='';nvrCams.forEach(function(c,i){html+='<div class=item><b>Channel '+esc(c.channel||(i+1))+' - '+esc(c.ip||'')+'</b><div class=muted>Username: '+esc(c.username||'')+'</div><div class=muted>Password: '+(c.exposed?esc(c.password||''):'Password not exposed by this NVR')+'</div>'+(c.ip?'<button class='+q+'btn small'+q+' onclick='+q+'testCam('+i+')'+q+'>Test Camera Login</button>':'')+'<div class=muted id=nvrTest'+i+'></div></div>';});box.innerHTML=html;};function testCam(i){var c=nvrCams[i];if(!c)return;var t=el('nvrTest'+i);if(!c.exposed||!c.password){t.textContent='Password not exposed by this NVR, so a retrieved-password login test is not possible. Use the known camera password on the camera web page.';return;}t.textContent='Testing camera login...';if(window.Android&&Android.testCameraLogin){Android.testCameraLogin(nvrBrand,c.ip,String(c.port||80),c.username||'admin',c.password,i);}else{t.textContent='Test bridge not available.';}}window.onCameraTest=function(i,ok,msg){var t=el('nvrTest'+i);if(t)t.textContent=(ok?'Login OK: ':'Login failed: ')+msg;};function classifyDevice(ip,hostname,portsValue){var h=String(hostname||'').toLowerCase();var ports=parsePorts(portsValue);var web=hasPort(ports,80)||hasPort(ports,443)||hasPort(ports,8080);if(hasPort(ports,4370)||hostHas(h,['zkteco','zk']))return 'ZK';if(hostHas(h,['etisalathub','archer','tp-link','tplink','router','gateway','hub']))return 'Router/Switch';if(hostHas(h,['ipc','cam','imou','hikvision','dahua','uniview','ezviz','tapo','v380','nvr','dvr','camera','ipcam','cctv']))return 'Camera/NVR';if(hostHas(h,['galaxy','redmi','vivo','samsung','benco','iphone','oppo','realme','infinix','tecno','honor','huawei','xiaomi','oneplus','pixel','android'])||/-[a-z][0-9]/.test(h))return 'Mobile';if(hostHas(h,['desktop','laptop','windows','macbook','imac','thinkpad','pc-','-pc'])||h=='pc')return 'Laptop/PC';if(hasPort(ports,554)||hasPort(ports,8000)||hasPort(ports,37777)||hasPort(ports,34567)||hasPort(ports,8899)||hostHas(h,['camera','ipcam','nvr','dvr','hikvision','dahua','cctv']))return 'Camera/NVR';if(hasPort(ports,62078)||hasPort(ports,5555)||hostHas(h,['iphone','android','galaxy','pixel','redmi','mobile','phone','oppo','vivo','realme','oneplus']))return 'Mobile';if(hasPort(ports,3389)||hasPort(ports,445)||hostHas(h,['desktop','laptop','macbook','imac','thinkpad','windows','pc-','-pc']))return 'Laptop/PC';if(hasPort(ports,8291)||hasPort(ports,161)||(hasPort(ports,53)&&web)||(hasPort(ports,23)&&web)||hostHas(h,['router','gateway','switch','mikrotik','tp-link','tplink','netgear','unifi','ubiquiti','cisco','dlink','d-link'])||((String(ip).slice(-2)==='.1'||String(ip).slice(-4)==='.254')&&web))return 'Router/Switch';if(String(ip||'').slice(-2)=='.1')return 'Router/Switch';if(hasPort(ports,22))return 'Laptop/PC';return 'Unknown';}function categoryForType(t){t=String(t||'');if(t.indexOf('Camera')>=0||t.indexOf('NVR')>=0)return 'Camera/NVR';if(t.indexOf('ZK')>=0)return 'ZK';if(t.indexOf('Router')>=0||t.indexOf('Switch')>=0)return 'Router/Switch';if(t.indexOf('Mobile')>=0)return 'Mobile';if(t.indexOf('Laptop')>=0||t.indexOf('PC')>=0)return 'Laptop/PC';return t&&t!=='Other'?t:'Unknown';}function deviceCategory(d){return d.category||categoryForType(d.type);}function normalizeDevices(list){var out=[];var seen={};(list||[]).forEach(function(d){if(!d||!d.ip)return;var ip=String(d.ip).trim();var key=ip.toLowerCase();if(seen[key]){var old=seen[key];['name','type','category','hostname','ports','mac','vendor','user','pass','notes','savedAt'].forEach(function(k){if(!old[k]&&d[k])old[k]=d[k];});return;}d.ip=ip;if(!d.category)d.category=categoryForType(d.type);if(!d.hostname)d.hostname='';if(!d.ports)d.ports='';seen[key]=d;out.push(d);});return out;}function getDevices(){var raw=load('netvora_devices');var clean=normalizeDevices(raw);if(clean.length!==raw.length){try{localStorage.setItem('netvora_devices',JSON.stringify(clean));}catch(e){}}return clean;}function isSaved(ip){var devices=getDevices();for(var i=0;i<devices.length;i++){if(String(devices[i].ip).toLowerCase()===String(ip).toLowerCase())return true;}return false;}function deviceDetails(d){var cat=deviceCategory(d);var html='<div class=\\'muted\\'>Type: '+esc(cat)+(d.type&&d.type!==cat?' ('+esc(d.type)+')':'')+' &bull; '+esc(d.ip)+'</div>';html+='<div class=\\'muted\\'>Hostname: '+esc(d.hostname||'Not available')+'</div>';html+='<div class=\\'muted\\'>Open Ports: '+esc(d.ports||'None detected')+'</div>';html+='';if(d.savedAt)html+='<div class=\\'muted\\'>Saved: '+esc(d.savedAt)+'</div>';return html;}function savedDeviceItem(d){return '<div class=\\'item\\'><div class=\\'itemTop\\'><div><b>'+esc(d.name||d.ip)+'</b><span class=\\'badge\\'>'+esc(deviceCategory(d))+'</span>'+deviceDetails(d)+'</div></div><div class=\\'actions\\'><button class=\\'btn small\\' onclick=\\'openDeviceByIp(\"'+d.ip+'\")\\'>Open</button><button class=\\'btn danger\\' onclick=\\'deleteSavedDevice(\"'+d.ip+'\")\\'>Delete</button></div></div>';}function renderSavedInto(id,searchId){var box=el(id);if(!box)return;var q=el(searchId)?el(searchId).value.trim().toLowerCase():'';var devices=getDevices();var html='';devices.forEach(function(d){var text=((d.name||'')+' '+d.ip+' '+deviceCategory(d)+' '+(d.type||'')+' '+(d.hostname||'')+' '+(d.ports||'')+' '+(d.mac||'')+' '+(d.vendor||'')+' '+(d.notes||'')).toLowerCase();if(q&&text.indexOf(q)<0)return;html+=savedDeviceItem(d);});box.innerHTML=html||'<p class=\\'muted\\'>No saved devices found.</p>';}function renderSavedDevices(){renderSavedInto('savedList','savedSearch');renderSavedInto('devSavedList','devSavedSearch');}function cleanDuplicates(){var raw=load('netvora_devices');var clean=normalizeDevices(raw);var removed=raw.length-clean.length;save('netvora_devices',clean);renderDevices();if(scanResultsData.length)renderScanResults();alert(removed>0?('Duplicate devices removed: '+removed):'No duplicate devices found.');}function deleteSavedDevice(ip){if(!confirm('Delete saved device '+ip+'?'))return;var devices=getDevices().filter(function(d){return String(d.ip).toLowerCase()!==String(ip).toLowerCase();});save('netvora_devices',devices);renderDevices();if(scanResultsData.length)renderScanResults();}function openDeviceByIp(ip){var devices=getDevices();for(var i=0;i<devices.length;i++){if(devices[i].ip===ip){openDevice(i);return;}}}function renderScanResults(){var box=el('scanResults');if(!box)return;var html='';scanResultsData.forEach(function(r){var saved=isSaved(r.ip);html+='<div class=\\'item\\'><div class=\\'itemTop\\'><div><b>'+esc(r.ip)+'</b><span class=\\'badge\\'>'+esc(r.category)+'</span><div class=\\'muted\\'>Type: '+esc(r.category)+'</div><div class=\\'muted\\'>Hostname: '+esc(r.hostname||'Not available')+'</div><div class=\\'muted\\'>Open Ports: '+esc(r.ports||'None detected')+'</div>'+macLine(r)+'</div></div>';html+=saved?'<button class=\\'btn small secondary\\' disabled>Already Saved</button>':'<button class=\\'btn small\\' onclick=\\'saveScanned(\"'+r.ip+'\",this)\\'>Save Device</button>';html+='<button class=\\'btn small secondary\\' onclick=\\'openIp(\"'+r.ip+'\")\\'>Open</button></div>';});box.innerHTML=html;}" + "function addDevice(){var ip=el('devIp').value.trim();if(!ip){alert('Enter an IP address.');return;}if(isSaved(ip)){alert('Already Saved: a device with IP '+ip+' is already saved.');return;}var devices=getDevices();"
            + "devices.unshift({name:el('devName').value.trim()||ip,ip:ip,type:el('devType').value,user:el('devUser').value.trim(),pass:el('devPass').value,notes:el('devNotes').value.trim(),category:categoryForType(el('devType').value),hostname:'',ports:'',savedAt:new Date().toLocaleString()});"
            + "save('netvora_devices',devices);el('devName').value='';el('devIp').value='';el('devUser').value='';el('devPass').value='';el('devNotes').value='';renderDevices();alert('Device saved.');}"
            + "function renderDevices(){var q=(el('devSearch').value||'').toLowerCase();var devices=getDevices();var html='';"
            + "for(var i=0;i<devices.length;i++){var d=devices[i];var text=((d.name||'')+' '+d.ip+' '+deviceCategory(d)+' '+(d.type||'')+' '+(d.hostname||'')+' '+(d.ports||'')+' '+(d.mac||'')+' '+(d.vendor||'')+' '+(d.notes||'')).toLowerCase();if(q&&text.indexOf(q)<0)continue;"
            + "html+='<div class=\\\'item\\\'><div class=\\\'itemTop\\\'><div><b>'+esc(d.name||d.ip)+'</b><span class=\\'badge\\'>'+esc(deviceCategory(d))+'</span><div class=\\\'muted\\\'>'+esc(deviceCategory(d))+' &bull; '+esc(d.ip)+'</div><div class=\\'muted\\'>Hostname: '+esc(d.hostname||'Not available')+'</div><div class=\\'muted\\'>Open Ports: '+esc(d.ports||'None detected')+'</div></div></div>';"
            + "if(d.user)html+='<div class=\\\'muted\\\'>User: '+esc(d.user)+'</div>';if(d.notes)html+='<div class=\\\'muted\\\'>'+esc(d.notes)+'</div>';"
            + "html+='<div class=\\\'actions\\\'><button class=\\\'btn small\\\' onclick=\\\'openDevice('+i+')\\\'>Open</button>';"
            + "html+='<button class=\\\'btn danger\\\' onclick=\\\'deleteDevice('+i+')\\\'>Delete</button></div></div>';}"
            + "el('deviceList').innerHTML=html||'<div class=\\'item muted\\'>No devices saved yet.</div>';refreshStats();renderSavedDevices();}" + "function deleteDevice(i){var devices=getDevices();devices.splice(i,1);save('netvora_devices',devices);renderDevices();}"
            + "function openDevice(i){var d=getDevices()[i];if(d&&window.Android)Android.openUrl('http://'+d.ip);}"
            + "function startScan(){var start=el('scanStart').value.trim();var end=el('scanEnd').value.trim();if(!start||!end){alert('Enter Start IP and End IP.');return;}"
            + "scanCount=0;scanResultsData=[];el('scanResults').innerHTML='';el('scanBar').style.width='0%';el('scanBtn').disabled=true;el('scanBtn').textContent='Scanning...';"
            + "el('scanStatus').textContent='Scanning '+start+' to '+end+' ...';if(window.Android)Android.scanRange(start,end,parseInt(el('scanTimeout').value,10));}"
            + "function addScanResult(ip,ports,hostname,mac){scanCount++;scanResultsData.push({ip:ip,ports:ports||'',hostname:hostname||'',mac:mac||'',vendor:vendorGuess(hostname,mac),category:classifyDevice(ip,hostname||'',ports||'')});renderScanResults();}"
            + "if(false){var oldScanHtml='<b>'+esc(ip)+'</b><div class=\\\'muted\\\'>'+(ports?'Open ports: '+esc(ports):'Reachable on the network')+'</div>'"
            + "+'<div class=\\\'actions\\\'><button class=\\\'btn small\\\' onclick=\\\'saveScanned(\\\"'+ip+'\\\")\\\'>Save Device</button>'"
            + "+'<button class=\\\'btn small secondary\\\' onclick=\\\'openIp(\\\"'+ip+'\\\")\\\'>Open</button></div>';}"
            + "function openIp(ip){if(window.Android)Android.openUrl('http://'+ip);}"
            + "function saveScanned(ip,btn){if(isSaved(ip)){if(btn){btn.textContent='Already Saved';btn.disabled=true;}alert('Already Saved: a device with IP '+ip+' is already saved.');return;}var result={category:'Unknown',hostname:'',ports:''};for(var i=0;i<scanResultsData.length;i++){if(scanResultsData[i].ip===ip)result=scanResultsData[i];}var devices=getDevices();devices.unshift({name:result.hostname||(result.category+' '+ip),ip:ip,type:result.category,category:result.category,hostname:result.hostname||'',ports:result.ports||'',mac:result.mac||'',vendor:result.vendor||'',user:'',pass:'',notes:'Found by IP Scanner',savedAt:new Date().toLocaleString()});save('netvora_devices',devices);renderDevices();if(btn){btn.textContent='Saved';btn.disabled=true;}alert('Saved '+ip+' in Device Management.');}"
            + "function updateScanProgress(done,total){var pct=total?Math.round(done*100/total):0;el('scanBar').style.width=pct+'%';el('scanStatus').textContent='Scanned '+done+' of '+total+' addresses. Found '+scanCount+'.';}"
            + "function scanDone(found,error){el('scanBtn').disabled=false;el('scanBtn').textContent='Start Scan';el('scanBar').style.width='100%';"
            + "el('scanStatus').textContent=error?error:('Scan complete. Found '+found+' device(s).');if(!error&&found===0)el('scanResults').innerHTML='<div class=\\\'item muted\\\'>No devices responded in this range.</div>';}"
            + "function ipParts(ip){var p=ip.trim().split('.');if(p.length!==4)return null;for(var i=0;i<4;i++){p[i]=parseInt(p[i],10);if(isNaN(p[i])||p[i]<0||p[i]>255)return null;}return p;}"
            + "function ipNum(p){return ((p[0]<<24)>>>0)+(p[1]<<16)+(p[2]<<8)+p[3];}"
            + "function numIp(n){return ((n>>>24)&255)+'.'+((n>>>16)&255)+'.'+((n>>>8)&255)+'.'+(n&255);}"
            + "function makeBatch(){var p=ipParts(el('batchStart').value);if(!p){alert('Enter a valid Start IP.');return;}var count=Math.min(512,Math.max(1,parseInt(el('batchCount').value,10)||1));"
            + "var step=Math.max(1,parseInt(el('batchStep').value,10)||1);var prefix=el('batchPrefix').value.trim()||'Device';var base=ipNum(p);var lines=[];"
            + "for(var i=0;i<count;i++){lines.push(prefix+' '+(i+1)+' - '+numIp(base+i*step));}el('batchOut').value=lines.join('\\n');}"
            + "function copyBatch(){el('batchOut').select();try{document.execCommand('copy');alert('IP plan copied.');}catch(e){alert('Select the plan and copy it manually.');}}"
            + "function recBitrate(base,enc,fps){var b=parseFloat(base)||2;var f=parseFloat(fps)||25;var v=b*(f/25);if(enc=='H.264')v=v*1.8;return v;}function calcBandwidth(){var ch=parseFloat(el('bwChannels').value)||0;var per=recBitrate(el('bwRes').value,el('bwEnc').value,el('bwFps').value);var total=per*ch;el('bwOut').textContent=el('bwType').value+': recommended '+per.toFixed(2)+' Mbps per channel, total '+total.toFixed(2)+' Mbps, with 20% headroom '+(total*1.2).toFixed(2)+' Mbps incoming.';}function calcDisk(){var manual=parseFloat(el('diskBitrate').value)||0;var per=manual>0?manual:recBitrate(el('diskRes').value,el('diskEnc').value,el('diskFps').value);var cams=parseFloat(el('diskCams').value)||0;if(el('diskMode').value=='time'){var hdd=parseFloat(el('diskHdd').value)||0;var days=(per*cams)>0?(hdd*1000*8)/(per*cams*86400):0;el('diskOut').textContent='At '+per.toFixed(2)+' Mbps per camera x '+cams+' cameras, '+hdd+' GB records about '+days.toFixed(1)+' days ('+(days*24).toFixed(0)+' hours).';}else{var d=parseFloat(el('diskDays').value)||0;var gb=per*cams*d*86400/8/1000;el('diskOut').textContent='At '+per.toFixed(2)+' Mbps per camera x '+cams+' cameras for '+d+' days: about '+gb.toFixed(0)+' GB ('+(gb/1000).toFixed(2)+' TB). Add 10-20% margin.';}}function calcFocal(){var sensor=parseFloat(el('focalSensor').value)||5.6;var dist=parseFloat(el('focalDist').value)||0;var width=parseFloat(el('focalWidth').value)||0;if(!dist||!width){el('focalOut').textContent='Enter object distance and scene width.';return;}var f=sensor*dist/width;var fov=2*Math.atan(sensor/(2*f))*180/Math.PI;var lenses=[2.8,3.6,4,6,8,12,16,25];var near=lenses[0];for(var i=0;i<lenses.length;i++)if(Math.abs(lenses[i]-f)<Math.abs(near-f))near=lenses[i];el('focalOut').textContent='Focal length about '+f.toFixed(1)+' mm (nearest common lens '+near+' mm), horizontal view about '+fov.toFixed(0)+' degrees.';}function calcNvrChannels(){var nvrs=parseFloat(el('nvrCalcNvrs').value)||1;var ipcs=parseFloat(el('nvrCalcIpcs').value)||0;var main=parseFloat(el('nvrCalcMain').value)||0;var sub=parseFloat(el('nvrCalcSub').value)||0;var total=ipcs*(main+sub);el('nvrCalcOut').textContent='Total incoming bandwidth about '+total.toFixed(2)+' Mbps for '+ipcs+' IPCs, about '+(total/nvrs).toFixed(2)+' Mbps and '+Math.ceil(ipcs/nvrs)+' channels per NVR. Add 20% headroom: '+(total*1.2).toFixed(2)+' Mbps.';}function calcPoe(){var cams=parseFloat(el('poeCams').value)||0;var w=parseFloat(el('poeWatts').value)||0;var budget=parseFloat(el('poeBudget').value)||0;var total=cams*w;el('poeOut').textContent='Total PoE load '+total.toFixed(1)+' W, budget '+budget+' W, remaining '+(budget-total).toFixed(1)+' W - '+(total<=budget?'OK':'OVER BUDGET, use a larger PoE switch or split cameras')+'.';}function xesc(s){return String(s||'').split('&').join('&amp;').split('<').join('&lt;').split('>').join('&gt;');}var resetDeviceOptions=[];var lastDiscoveryResults=[];function setResetStatus(msg,ok){var s=el('resetStatus');if(s)s.innerHTML='<span style=color:'+(ok?'#4ade80':'#f87171')+'>'+esc(msg)+'</span>';}function inferResetBrand(text){var t=String(text||'').toLowerCase();if(t.indexOf('hik')>=0||t.indexOf('ezviz')>=0)return 'Hikvision';if(t.indexOf('dahua')>=0||t.indexOf('imou')>=0)return 'Dahua';if(t.indexOf('uniview')>=0||t.indexOf('unv')>=0)return 'UNV';return '';}function resetTextField(text,label){var t=String(text||'');var i=t.toLowerCase().indexOf(label);if(i<0)return '';var rest=t.slice(i+label.length);while(rest.length&&(rest.charAt(0)===':'||rest.charAt(0)==='='||rest.charAt(0)===' '))rest=rest.slice(1);var end=rest.length;var seps=[';',','];for(var j=0;j<seps.length;j++){var k=rest.indexOf(seps[j]);if(k>=0&&k<end)end=k;}return rest.slice(0,end).trim();}function collectResetDevices(){var out=[];(lastDiscoveryResults||[]).forEach(function(d){out.push({label:'Discovered: '+(d.model||d.source||'Device')+' - '+(d.ip||''),ip:d.ip||'',model:d.model||'',serial:d.serial||'',mac:d.mac||'',brandText:(d.source||'')+' '+(d.model||'')});});(scanResultsData||[]).forEach(function(d){out.push({label:'Scanned: '+(d.category||'Device')+' - '+d.ip,ip:d.ip||'',model:'',serial:'',mac:d.mac||'',brandText:(d.vendor||'')+' '+(d.hostname||'')+' '+(d.category||'')});});getDevices().forEach(function(d){var notes=d.notes||'';out.push({label:'Saved: '+(d.name||d.ip)+' - '+d.ip,ip:d.ip||'',model:resetTextField(notes,'model'),serial:resetTextField(notes,'serial'),mac:d.mac||'',brandText:(d.vendor||'')+' '+(d.hostname||'')+' '+(d.category||'')+' '+(d.type||'')+' '+(d.name||'')+' '+notes});});return out;}function fillResetFromDevice(d,source){if(!d)return;el('resetIp').value=d.ip||'';el('resetModel').value=d.model||'';el('resetSerial').value=d.serial||'';if(d.mac)el('resetMac').value=d.mac;el('resetBrand').value=inferResetBrand(d.brandText||d.label||'');var missing=[];if(!el('resetBrand').value)missing.push('Brand');if(!el('resetIp').value.trim())missing.push('Device IP');if(!el('resetModel').value.trim())missing.push('Model');if(!el('resetSerial').value.trim())missing.push('Serial number');setResetStatus('Auto-filled from '+source+': '+d.label+(missing.length?'. Still required: '+missing.join(', ')+'.':'. All required fields are filled.'),!missing.length);}function populateResetDevices(){resetDeviceOptions=collectResetDevices();var sel=el('resetDevicePick');if(!sel)return;var current=sel.value;var html='<option value=>Select saved / scanned device (optional)</option>';resetDeviceOptions.forEach(function(d,i){html+='<option value='+i+'>'+esc(d.label)+'</option>';});sel.innerHTML=html;if(current!==''&&resetDeviceOptions[Number(current)])sel.value=current;if(!el('resetIp').value.trim()&&resetDeviceOptions.length){sel.value='0';fillResetFromDevice(resetDeviceOptions[0],'your devices');}}function applyResetDevicePick(){var i=el('resetDevicePick').value;if(i==='')return;fillResetFromDevice(resetDeviceOptions[Number(i)],'selected device');}function validateResetRequest(brand,ip,model,serial){var missing=[];if(!brand)missing.push(['Brand','resetBrand']);if(!ip)missing.push(['Device IP','resetIp']);if(!model)missing.push(['Model','resetModel']);if(!serial)missing.push(['Serial number','resetSerial']);if(missing.length){el('resetXml').value='';el('resetTxt').value='';setResetStatus('Please fill required field(s) before generating: '+missing.map(function(m){return m[0];}).join(', ')+'.',false);el(missing[0][1]).focus();return false;}if(!ipParts(ip)){el('resetXml').value='';el('resetTxt').value='';setResetStatus('Please enter a valid Device IP address (for example 192.168.1.64) before generating.',false);el('resetIp').focus();return false;}return true;}function generateResetRequest(){var brand=el('resetBrand').value;var ip=el('resetIp').value.trim();var model=el('resetModel').value.trim();var serial=el('resetSerial').value.trim();var mac=el('resetMac').value.trim();var site=el('resetSite').value.trim();var email=el('resetEmail').value.trim();if(!validateResetRequest(brand,ip,model,serial))return;var date=new Date().toISOString();var nl=String.fromCharCode(10);el('resetXml').value='<?xml version=1.0 encoding=UTF-8?>'+nl+'<ResetRequest>'+nl+'  <Brand>'+xesc(brand)+'</Brand>'+nl+'  <DeviceIP>'+xesc(ip)+'</DeviceIP>'+nl+'  <Model>'+xesc(model)+'</Model>'+nl+'  <SerialNumber>'+xesc(serial)+'</SerialNumber>'+nl+'  <MAC>'+xesc(mac)+'</MAC>'+nl+'  <SiteCustomer>'+xesc(site)+'</SiteCustomer>'+nl+'  <ContactEmail>'+xesc(email)+'</ContactEmail>'+nl+'  <Date>'+date+'</Date>'+nl+'  <Note>Official password reset request. Please provide the manufacturer reset key/code or official reset instructions.</Note>'+nl+'</ResetRequest>';el('resetTxt').value='Netvora Device Reset Request'+nl+'Date: '+date+nl+'Brand: '+brand+nl+'Device IP: '+ip+nl+'Model: '+model+nl+'Serial Number: '+serial+nl+'MAC: '+mac+nl+'Site/Customer: '+site+nl+'Contact Email: '+email+nl+nl+'Please provide the official manufacturer reset key/code or reset instructions for this device. This request was prepared for the supplier/manufacturer official reset process.';setResetStatus('Reset request generated for '+brand+' '+model+' ('+ip+').',true);}function copyResetText(which){var t=el(which==0?'resetXml':'resetTxt');if(!t||!t.value.trim()){setResetStatus('Generate the reset request first, then copy it.',false);return;}t.select();try{document.execCommand('copy');alert('Copied. Paste it into an email or save it as a '+(which==0?'.xml':'.txt')+' file.');}catch(e){alert('Select the text and copy it manually.');}}function clearReset(){el('resetKey').value='';el('resetXml').value='';el('resetTxt').value='';var s=el('resetStatus');if(s)s.innerHTML='';}function discoverDevices(){el('discoveryStatus').textContent='Sending SADP and ONVIF discovery probes...';el('discoveryResults').innerHTML='';if(window.Android&&Android.discoverDevices){Android.discoverDevices();}else{el('discoveryStatus').textContent='Discovery bridge is not available in this build.';}}window.onDiscovery=function(data){var list=(data&&data.devices)||[];lastDiscoveryResults=list;el('discoveryStatus').textContent=(data&&data.message)||'';if(!list.length){el('discoveryResults').innerHTML='';return;}var html='';list.forEach(function(d){html+='<div class=item><b>'+esc(d.source||'')+' - '+esc(d.ip||'')+'</b><div class=muted>Model: '+esc(d.model||'Unknown')+'</div><div class=muted>Serial: '+esc(d.serial||'')+'</div><div class=muted>MAC: '+esc(d.mac||'')+'</div><div class=muted>Firmware: '+esc(d.firmware||'')+'</div><div class=muted>Activation: '+esc(d.activation||'')+'</div></div>';});el('discoveryResults').innerHTML=html;};function calcSubnet(){var p=ipParts(el('calcIp').value);var cidr=parseInt(el('calcCidr').value,10);if(!p||isNaN(cidr)||cidr<0||cidr>32){el('subnetOut').textContent='Enter a valid IP and CIDR from 0 to 32.';return;}"
            + "var mask=cidr===0?0:(4294967295<<(32-cidr))>>>0;var ip=ipNum(p);var network=(ip&mask)>>>0;var broadcast=(network|(~mask>>>0))>>>0;"
            + "var hosts=cidr>=31?Math.pow(2,32-cidr):Math.pow(2,32-cidr)-2;"
            + "el('subnetOut').textContent='Network: '+numIp(network)+'\\nSubnet mask: '+numIp(mask)+'\\nBroadcast: '+numIp(broadcast)+'\\nFirst host: '+numIp(cidr>=31?network:network+1)+'\\nLast host: '+numIp(cidr>=31?broadcast:broadcast-1)+'\\nUsable hosts: '+hosts;}"
            + "function calcStorage(){var cams=parseFloat(el('storCams').value)||0;var rate=parseFloat(el('storRate').value)||0;var days=parseFloat(el('storDays').value)||0;"
            + "var gb=cams*rate*86400*days/8/1000;var tb=gb/1000;el('storageOut').textContent='Estimated storage: '+gb.toFixed(1)+' GB ('+tb.toFixed(2)+' TB)\\nAdd extra space for motion, audio and filesystem overhead.';}"
            + "function addMemory(){var site=el('memSite').value.trim();if(!site){alert('Enter a site name.');return;}var items=load('netvora_memory');"
            + "items.unshift({site:site,notes:el('memNotes').value.trim(),date:new Date().toLocaleString()});save('netvora_memory',items);el('memSite').value='';el('memNotes').value='';renderMemory();}"
            + "function renderMemory(){var items=load('netvora_memory');var html='';for(var i=0;i<items.length;i++){var m=items[i];"
            + "html+='<div class=\\\'item\\\'><div class=\\\'itemTop\\\'><b>'+esc(m.site)+'</b><button class=\\\'btn danger\\\' onclick=\\\'deleteMemory('+i+')\\\'>Delete</button></div>';"
            + "html+='<div class=\\\'muted\\\'>'+esc(m.date||'')+'</div><div class=\\\'muted\\\'>'+esc(m.notes)+'</div></div>';}"
            + "el('memoryList').innerHTML=html||'<div class=\\\'item muted\\\'>No site notes saved yet.</div>';refreshStats();}"
            + "function deleteMemory(i){var items=load('netvora_memory');items.splice(i,1);save('netvora_memory',items);renderMemory();}"
            + "function checkUpdate(){el('updateStatus').textContent='Checking for updates...';if(window.Android)Android.checkUpdate();else el('updateStatus').textContent='Update check is available inside the Netvora app.';}"
            + "function onUpdateResult(latest,apkUrl,notes,available){latestApkUrl=apkUrl||'';"
            + "if(available){el('updateStatus').textContent='Update available: v'+latest+(notes?'\\n'+notes:'')+'\\nTap Download Update to download the APK directly.';}"
            + "else{el('updateStatus').textContent='You are using the latest version'+(latest?' (v'+latest+')':'')+'.';}}"
            + "function onUpdateError(message){el('updateStatus').textContent=message;}"
            + "function downloadUpdate(){el('updateStatus').textContent='Download started. Netvora.apk will save to your Downloads folder.';if(window.Android)Android.downloadUpdate(latestApkUrl||'');}"
            + "(function(){if(window.Android&&Android.getVersion){var v=Android.getVersion();var nodes=document.querySelectorAll('.appVersion');for(var i=0;i<nodes.length;i++)nodes[i].textContent=v;}"
            + "refreshStats();try{getDevices();}catch(e){}refreshStats();try{renderDevices();}catch(e){}try{renderMemory();}catch(e){}refreshStats();document.addEventListener('visibilitychange',function(){if(!document.hidden)refreshStats();});window.addEventListener('pageshow',refreshStats);setTimeout(refreshStats,300);setTimeout(refreshStats,1200);})();"
            + "</script></body></html>";
    }
}
