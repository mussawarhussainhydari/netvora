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
    private static final String CURRENT_VERSION = "2.4.0";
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
                        String hostname = ""; try { String h = InetAddress.getByName(ip).getHostName(); if (h != null && !h.equals(ip)) hostname = h; } catch (Exception ignored) {} callJs("addScanResult('" + ip + "','" + jsEscape(portText.toString()) + "','" + jsEscape(hostname) + "')");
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

    public class Bridge {
        @JavascriptInterface public String getVersion() { return installedVersion(); }
        @JavascriptInterface public void checkUpdate() { MainActivity.this.checkUpdate(); }
        @JavascriptInterface public void downloadUpdate(String url) { downloadApk(url); }
        @JavascriptInterface public void scanRange(String startIp, String endIp, int timeoutMs) { MainActivity.this.scanRange(startIp, endIp, timeoutMs); }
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
            + "<div class='pill'>v<span class='appVersion'>2.4.0</span></div></header>"
            + "<div id='overlay' onclick='closeSidebar()'></div>"
            + "<aside id='sidebar'><div class='sideTitle'>Netvora</div><div class='sideSub'>CCTV, network and ZK assistant<br>Version <span class='appVersion'>2.4.0</span></div>"
            + "<button class='nav active' data-page='home' onclick=\"go('home')\">&#127968; Home Dashboard</button>"
            + "<button class='nav' data-page='devices' onclick=\"go('devices')\">&#128247; Device Management</button>"
            + "<button class='nav' data-page='scanner' onclick=\"go('scanner')\">&#128269; IP Scanner</button>" + "<button class='nav' data-page='saved' onclick=\"go('saved')\">&#128278; Saved Devices</button>" + "<button class='nav' data-page='saved' onclick=\"go('saved')\">&#128278; Saved Devices</button>"
            + "<button class='nav' data-page='batch' onclick=\"go('batch')\">&#128203; Batch IP Plan</button>"
            + "<button class='nav' data-page='calculator' onclick=\"go('calculator')\">&#129518; Calculator</button>"
            + "<button class='nav' data-page='memory' onclick=\"go('memory')\">&#128190; Site Memory</button>"
            + "<button class='nav' data-page='update' onclick=\"go('update')\">&#11015; Check Update</button>"
            + "</aside><main>"
            + "<section id='page-home' class='page active'><div class='hero'><h1>Home Dashboard</h1>"
            + "<p class='muted' style='color:#e0f2fe'>Manage cameras, NVRs, network devices and ZK attendance/access devices from one place.</p>"
            + "<div class='statRow'><div class='stat'><b id='statDevices'>0</b><span>Devices</span></div>"
            + "<div class='stat'><b id='statMemory'>0</b><span>Site notes</span></div>"
            + "<div class='stat'><b>2.4.0</b><span>Version</span></div></div></div>"
            + "<div class='grid'>"
            + "<button class='tile' onclick=\"go('devices')\">Device Management<small>Add and open saved devices</small></button>"
            + "<button class='tile' onclick=\"go('scanner')\">IP Scanner<small>Scan a Start IP to End IP range</small></button>" + "<button class='tile' onclick=\"go('saved')\">Saved Devices<small>View, search and clean saved devices</small></button>" + "<button class='tile' onclick=\"go('saved')\">Saved Devices<small>View, search and clean saved devices</small></button>"
            + "<button class='tile' onclick=\"go('batch')\">Batch IP Plan<small>Create IP lists for projects</small></button>"
            + "<button class='tile' onclick=\"go('calculator')\">Calculator<small>Subnet and storage tools</small></button>"
            + "<button class='tile' onclick=\"go('memory')\">Site Memory<small>Save site notes on this phone</small></button>"
            + "<button class='tile' onclick=\"go('update')\">Check Update<small>Download updates inside the app</small></button>"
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
            + "<div id='scanResults'></div></section>"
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
            + "<button class='btn' onclick='calcStorage()'>Calculate Storage</button><div class='result' id='storageOut'>Enter camera details.</div></div></section>"
            + "<section id='page-memory' class='page'><h1>Site Memory</h1><p class='muted'>Keep site details and reminders on this phone.</p>"
            + "<div class='card'><label>Site name</label><input id='memSite' placeholder='Customer / site name'>"
            + "<label>Notes</label><textarea id='memNotes' placeholder='NVR location, network details, pending work'></textarea>"
            + "<button class='btn' onclick='addMemory()'>Save Site Note</button></div><div id='memoryList'></div></section>"
            + "<section id='page-update' class='page'><h1>Check Update</h1>"
            + "<div class='card'><p class='muted'>Installed version</p><h2>v<span class='appVersion'>2.4.0</span></h2>"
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
            + "function go(page){currentPage=page;var pages=document.querySelectorAll('.page');for(var i=0;i<pages.length;i++){pages[i].classList.remove('active');}"
            + "el('page-'+page).classList.add('active');var navs=document.querySelectorAll('.nav');for(var j=0;j<navs.length;j++){navs[j].classList.toggle('active',navs[j].getAttribute('data-page')===page);}"
            + "el('pageTitle').textContent=titles[page]||'Netvora';closeSidebar();window.scrollTo(0,0);refreshStats();if(page==='saved'||page==='devices')renderDevices();}"
            + "function handleBack(){if(el('sidebar').classList.contains('open')){closeSidebar();return 'handled';}if(currentPage!=='home'){go('home');return 'handled';}return 'exit';}"
            + "function load(key){try{return JSON.parse(localStorage.getItem(key)||'[]');}catch(e){return [];}}"
            + "function save(key,value){localStorage.setItem(key,JSON.stringify(value));refreshStats();}"
            + "function refreshStats(){el('statDevices').textContent=getDevices().length;el('statMemory').textContent=load('netvora_memory').length;}"
            + "function parsePorts(p){if(!p)return[];if(Object.prototype.toString.call(p)==='[object Array]')return p;return String(p).split(',').map(function(x){return parseInt(x,10);}).filter(function(x){return !isNaN(x);});}function hasPort(ports,p){return ports.indexOf(p)>=0;}function hostHas(h,words){for(var i=0;i<words.length;i++){if(h.indexOf(words[i])>=0)return true;}return false;}function classifyDevice(ip,hostname,portsValue){var h=String(hostname||'').toLowerCase();var ports=parsePorts(portsValue);var web=hasPort(ports,80)||hasPort(ports,443)||hasPort(ports,8080);if(hasPort(ports,4370)||hostHas(h,['zkteco','zk']))return 'ZK';if(hasPort(ports,554)||hasPort(ports,8000)||hasPort(ports,37777)||hasPort(ports,34567)||hasPort(ports,8899)||hostHas(h,['camera','ipcam','nvr','dvr','hikvision','dahua','cctv']))return 'Camera/NVR';if(hasPort(ports,62078)||hasPort(ports,5555)||hostHas(h,['iphone','android','galaxy','pixel','redmi','mobile','phone','oppo','vivo','realme','oneplus']))return 'Mobile';if(hasPort(ports,3389)||hasPort(ports,445)||hostHas(h,['desktop','laptop','macbook','imac','thinkpad','windows','pc-','-pc']))return 'Laptop/PC';if(hasPort(ports,8291)||hasPort(ports,161)||(hasPort(ports,53)&&web)||(hasPort(ports,23)&&web)||hostHas(h,['router','gateway','switch','mikrotik','tp-link','tplink','netgear','unifi','ubiquiti','cisco','dlink','d-link'])||((String(ip).slice(-2)==='.1'||String(ip).slice(-4)==='.254')&&web))return 'Router/Switch';if(hasPort(ports,22))return 'Laptop/PC';return 'Unknown';}function categoryForType(t){t=String(t||'');if(t.indexOf('Camera')>=0||t.indexOf('NVR')>=0)return 'Camera/NVR';if(t.indexOf('ZK')>=0)return 'ZK';if(t.indexOf('Router')>=0||t.indexOf('Switch')>=0)return 'Router/Switch';if(t.indexOf('Mobile')>=0)return 'Mobile';if(t.indexOf('Laptop')>=0||t.indexOf('PC')>=0)return 'Laptop/PC';return t&&t!=='Other'?t:'Unknown';}function deviceCategory(d){return d.category||categoryForType(d.type);}function normalizeDevices(list){var out=[];var seen={};(list||[]).forEach(function(d){if(!d||!d.ip)return;var ip=String(d.ip).trim();var key=ip.toLowerCase();if(seen[key]){var old=seen[key];['name','type','category','hostname','ports','user','pass','notes','savedAt'].forEach(function(k){if(!old[k]&&d[k])old[k]=d[k];});return;}d.ip=ip;if(!d.category)d.category=categoryForType(d.type);if(!d.hostname)d.hostname='';if(!d.ports)d.ports='';seen[key]=d;out.push(d);});return out;}function getDevices(){var raw=load('netvora_devices');var clean=normalizeDevices(raw);if(clean.length!==raw.length){try{localStorage.setItem('netvora_devices',JSON.stringify(clean));}catch(e){}}return clean;}function isSaved(ip){var devices=getDevices();for(var i=0;i<devices.length;i++){if(String(devices[i].ip).toLowerCase()===String(ip).toLowerCase())return true;}return false;}function deviceDetails(d){var cat=deviceCategory(d);var html='<div class=\\'muted\\'>Type: '+esc(cat)+(d.type&&d.type!==cat?' ('+esc(d.type)+')':'')+' &bull; '+esc(d.ip)+'</div>';html+='<div class=\\'muted\\'>Hostname: '+esc(d.hostname||'Not available')+'</div>';html+='<div class=\\'muted\\'>Open Ports: '+esc(d.ports||'None detected')+'</div>';html+='';if(d.savedAt)html+='<div class=\\'muted\\'>Saved: '+esc(d.savedAt)+'</div>';return html;}function savedDeviceItem(d){return '<div class=\\'item\\'><div class=\\'itemTop\\'><div><b>'+esc(d.name||d.ip)+'</b><span class=\\'badge\\'>'+esc(deviceCategory(d))+'</span>'+deviceDetails(d)+'</div></div><div class=\\'actions\\'><button class=\\'btn small\\' onclick=\\'openDeviceByIp(\"'+d.ip+'\")\\'>Open</button><button class=\\'btn danger\\' onclick=\\'deleteSavedDevice(\"'+d.ip+'\")\\'>Delete</button></div></div>';}function renderSavedInto(id,searchId){var box=el(id);if(!box)return;var q=el(searchId)?el(searchId).value.trim().toLowerCase():'';var devices=getDevices();var html='';devices.forEach(function(d){var text=((d.name||'')+' '+d.ip+' '+deviceCategory(d)+' '+(d.type||'')+' '+(d.hostname||'')+' '+(d.ports||'')).toLowerCase();if(q&&text.indexOf(q)<0)return;html+=savedDeviceItem(d);});box.innerHTML=html||'<p class=\\'muted\\'>No saved devices found.</p>';}function renderSavedDevices(){renderSavedInto('savedList','savedSearch');renderSavedInto('devSavedList','devSavedSearch');}function cleanDuplicates(){var raw=load('netvora_devices');var clean=normalizeDevices(raw);var removed=raw.length-clean.length;save('netvora_devices',clean);renderDevices();if(scanResultsData.length)renderScanResults();alert(removed>0?('Duplicate devices removed: '+removed):'No duplicate devices found.');}function deleteSavedDevice(ip){if(!confirm('Delete saved device '+ip+'?'))return;var devices=getDevices().filter(function(d){return String(d.ip).toLowerCase()!==String(ip).toLowerCase();});save('netvora_devices',devices);renderDevices();if(scanResultsData.length)renderScanResults();}function openDeviceByIp(ip){var devices=getDevices();for(var i=0;i<devices.length;i++){if(devices[i].ip===ip){openDevice(i);return;}}}function renderScanResults(){var box=el('scanResults');if(!box)return;var html='';scanResultsData.forEach(function(r){var saved=isSaved(r.ip);html+='<div class=\\'item\\'><div class=\\'itemTop\\'><div><b>'+esc(r.ip)+'</b><span class=\\'badge\\'>'+esc(r.category)+'</span><div class=\\'muted\\'>Type: '+esc(r.category)+'</div><div class=\\'muted\\'>Hostname: '+esc(r.hostname||'Not available')+'</div><div class=\\'muted\\'>Open Ports: '+esc(r.ports||'None detected')+'</div></div></div>';html+=saved?'<button class=\\'btn small secondary\\' disabled>Already Saved</button>':'<button class=\\'btn small\\' onclick=\\'saveScanned(\"'+r.ip+'\",this)\\'>Save Device</button>';html+='<button class=\\'btn small secondary\\' onclick=\\'openIp(\"'+r.ip+'\")\\'>Open</button></div>';});box.innerHTML=html;}" + "function addDevice(){var ip=el('devIp').value.trim();if(!ip){alert('Enter an IP address.');return;}if(isSaved(ip)){alert('Already Saved: a device with IP '+ip+' is already saved.');return;}var devices=getDevices();"
            + "devices.unshift({name:el('devName').value.trim()||ip,ip:ip,type:el('devType').value,user:el('devUser').value.trim(),pass:el('devPass').value,notes:el('devNotes').value.trim(),category:categoryForType(el('devType').value),hostname:'',ports:'',savedAt:new Date().toLocaleString()});"
            + "save('netvora_devices',devices);el('devName').value='';el('devIp').value='';el('devUser').value='';el('devPass').value='';el('devNotes').value='';renderDevices();alert('Device saved.');}"
            + "function renderDevices(){var q=(el('devSearch').value||'').toLowerCase();var devices=getDevices();var html='';"
            + "for(var i=0;i<devices.length;i++){var d=devices[i];var text=((d.name||'')+' '+d.ip+' '+deviceCategory(d)+' '+(d.type||'')+' '+(d.hostname||'')+' '+(d.ports||'')).toLowerCase();if(q&&text.indexOf(q)<0)continue;"
            + "html+='<div class=\\\'item\\\'><div class=\\\'itemTop\\\'><div><b>'+esc(d.name||d.ip)+'</b><span class=\\'badge\\'>'+esc(deviceCategory(d))+'</span><div class=\\\'muted\\\'>'+esc(deviceCategory(d))+' &bull; '+esc(d.ip)+'</div><div class=\\'muted\\'>Hostname: '+esc(d.hostname||'Not available')+'</div><div class=\\'muted\\'>Open Ports: '+esc(d.ports||'None detected')+'</div></div></div>';"
            + "if(d.user)html+='<div class=\\\'muted\\\'>User: '+esc(d.user)+'</div>';if(d.notes)html+='<div class=\\\'muted\\\'>'+esc(d.notes)+'</div>';"
            + "html+='<div class=\\\'actions\\\'><button class=\\\'btn small\\\' onclick=\\\'openDevice('+i+')\\\'>Open</button>';"
            + "html+='<button class=\\\'btn danger\\\' onclick=\\\'deleteDevice('+i+')\\\'>Delete</button></div></div>';}"
            + "el('deviceList').innerHTML=html||'<div class=\\'item muted\\'>No devices saved yet.</div>';refreshStats();renderSavedDevices();}" + "function deleteDevice(i){var devices=getDevices();devices.splice(i,1);save('netvora_devices',devices);renderDevices();}"
            + "function openDevice(i){var d=getDevices()[i];if(d&&window.Android)Android.openUrl('http://'+d.ip);}"
            + "function startScan(){var start=el('scanStart').value.trim();var end=el('scanEnd').value.trim();if(!start||!end){alert('Enter Start IP and End IP.');return;}"
            + "scanCount=0;scanResultsData=[];el('scanResults').innerHTML='';el('scanBar').style.width='0%';el('scanBtn').disabled=true;el('scanBtn').textContent='Scanning...';"
            + "el('scanStatus').textContent='Scanning '+start+' to '+end+' ...';if(window.Android)Android.scanRange(start,end,parseInt(el('scanTimeout').value,10));}"
            + "function addScanResult(ip,ports,hostname){scanCount++;scanResultsData.push({ip:ip,ports:ports||'',hostname:hostname||'',category:classifyDevice(ip,hostname||'',ports||'')});renderScanResults();}"
            + "if(false){var oldScanHtml='<b>'+esc(ip)+'</b><div class=\\\'muted\\\'>'+(ports?'Open ports: '+esc(ports):'Reachable on the network')+'</div>'"
            + "+'<div class=\\\'actions\\\'><button class=\\\'btn small\\\' onclick=\\\'saveScanned(\\\"'+ip+'\\\")\\\'>Save Device</button>'"
            + "+'<button class=\\\'btn small secondary\\\' onclick=\\\'openIp(\\\"'+ip+'\\\")\\\'>Open</button></div>';}"
            + "function openIp(ip){if(window.Android)Android.openUrl('http://'+ip);}"
            + "function saveScanned(ip,btn){if(isSaved(ip)){if(btn){btn.textContent='Already Saved';btn.disabled=true;}alert('Already Saved: a device with IP '+ip+' is already saved.');return;}var result={category:'Unknown',hostname:'',ports:''};for(var i=0;i<scanResultsData.length;i++){if(scanResultsData[i].ip===ip)result=scanResultsData[i];}var devices=getDevices();devices.unshift({name:result.hostname||(result.category+' '+ip),ip:ip,type:result.category,category:result.category,hostname:result.hostname||'',ports:result.ports||'',user:'',pass:'',notes:'Found by IP Scanner',savedAt:new Date().toLocaleString()});save('netvora_devices',devices);renderDevices();if(btn){btn.textContent='Saved';btn.disabled=true;}alert('Saved '+ip+' in Device Management.');}"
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
            + "function calcSubnet(){var p=ipParts(el('calcIp').value);var cidr=parseInt(el('calcCidr').value,10);if(!p||isNaN(cidr)||cidr<0||cidr>32){el('subnetOut').textContent='Enter a valid IP and CIDR from 0 to 32.';return;}"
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
            + "getDevices();renderDevices();renderMemory();refreshStats();})();"
            + "</script></body></html>";
    }
}
