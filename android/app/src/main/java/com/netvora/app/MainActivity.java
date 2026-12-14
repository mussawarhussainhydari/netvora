package com.netvora.app;

import android.app.Activity;
import android.app.DownloadManager;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.net.Uri;
import android.os.Bundle;
import android.os.Environment;
import android.webkit.JavascriptInterface;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.InetAddress;
import java.net.URL;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.*;

public class MainActivity extends Activity {
    private WebView web;
    // Fallback only: the installed versionName (build.gradle) is checked first.
    private static final String CURRENT_VERSION = "2.2.0";
    private static final String UPDATE_URL = "https://raw.githubusercontent.com/mussawarhussainhydari/netvora/main/version.json";
    // Direct APK link. Downloading must never open the GitHub workflows/releases page.
    private static final String APK_URL = "https://github.com/mussawarhussainhydari/netvora/releases/download/v2.2.0/Netvora.apk";

    /** Version actually installed inside this app. */
    private String installedVersion() {
        try {
            PackageInfo info = getPackageManager().getPackageInfo(getPackageName(), 0);
            if (info != null && info.versionName != null && !info.versionName.trim().isEmpty()) {
                return info.versionName.trim();
            }
        } catch (Exception ignored) {}
        return CURRENT_VERSION;
    }

    private static int compareVersions(String a, String b) {
        String[] pa = a.replaceAll("[^0-9.]", "").split("\\.");
        String[] pb = b.replaceAll("[^0-9.]", "").split("\\.");
        int len = Math.max(pa.length, pb.length);
        for (int i = 0; i < len; i++) {
            int va = 0, vb = 0;
            try { if (i < pa.length && !pa[i].isEmpty()) va = Integer.parseInt(pa[i]); } catch (Exception ignored) {}
            try { if (i < pb.length && !pb[i].isEmpty()) vb = Integer.parseInt(pb[i]); } catch (Exception ignored) {}
            if (va != vb) return va < vb ? -1 : 1;
        }
        return 0;
    }

    /** Only a direct .apk link may be downloaded; anything else uses the direct release APK. */
    private static String safeApkUrl(String url) {
        if (url != null) {
            String u = url.trim();
            String lower = u.toLowerCase();
            if ((lower.startsWith("https://") || lower.startsWith("http://"))
                    && lower.contains(".apk")
                    && !lower.contains("/actions/")
                    && !lower.contains("/workflows")) {
                return u;
            }
        }
        return APK_URL;
    }

    /** Download the APK directly inside the app via Android DownloadManager. */
    private void downloadApk(String url) {
        final String apkUrl = safeApkUrl(url);
        runOnUiThread(() -> {
            try {
                DownloadManager manager = (DownloadManager) getSystemService(DOWNLOAD_SERVICE);
                if (manager == null) throw new IllegalStateException("DownloadManager unavailable");
                DownloadManager.Request request = new DownloadManager.Request(Uri.parse(apkUrl));
                request.setTitle("Netvora update");
                request.setDescription("Downloading Netvora.apk");
                request.setMimeType("application/vnd.android.package-archive");
                request.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
                request.setAllowedNetworkTypes(DownloadManager.Request.NETWORK_WIFI | DownloadManager.Request.NETWORK_MOBILE);
                request.setAllowedOverRoaming(true);
                request.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, "Netvora.apk");
                manager.enqueue(request);
                Toast.makeText(this, "Netvora update download ho raha hai. Notification / Downloads check karein.", Toast.LENGTH_LONG).show();
            } catch (Exception e) {
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(apkUrl)));
                } catch (Exception ignored) {
                    Toast.makeText(this, "Download start nahi ho saka. Internet check karein.", Toast.LENGTH_LONG).show();
                }
            }
        });
    }

    @Override
    public void onBackPressed() {
        if (web != null && web.canGoBack()) {
            web.goBack();
        } else {
            super.onBackPressed();
        }
    }

    public class Bridge {
        @JavascriptInterface public void scanRange(String start, String end) {
            new Thread(() -> {
                List<String> used = new ArrayList<>();
                List<String> free = new ArrayList<>();
                try {
                    long a = ipToLong(start.trim());
                    long b = ipToLong(end.trim());
                    if (b < a || b - a > 1023) {
                        runOnUiThread(() -> web.evaluateJavascript("scanError('Start/End IP theek likhein, zyada se zyada 1024 IPs')", null));
                        return;
                    }
                    ExecutorService pool = Executors.newFixedThreadPool(80);
                    List<Future<?>> futures = new ArrayList<>();
                    for (long ip = a; ip <= b; ip++) {
                        final long current = ip;
                        futures.add(pool.submit(() -> {
                            String ipText = longToIp(current);
                            boolean alive = false;
                            try { alive = InetAddress.getByName(ipText).isReachable(350); } catch (Exception ignored) {}
                            if (!alive) alive = tcpOpen(ipText, 80, 250) || tcpOpen(ipText, 443, 250) || tcpOpen(ipText, 554, 250) || tcpOpen(ipText, 8000, 250) || tcpOpen(ipText, 4370, 250);
                            synchronized (used) { if (alive) used.add(ipText); else free.add(ipText); }
                            return null;
                        }));
                    }
                    for (Future<?> f : futures) { try { f.get(); } catch (Exception ignored) {} }
                    pool.shutdown();
                    used.sort((x, y) -> Long.compare(ipToLong(x), ipToLong(y)));
                    free.sort((x, y) -> Long.compare(ipToLong(x), ipToLong(y)));
                    String js = "scanResult('" + String.join(",", used) + "','" + String.join(",", free) + "')";
                    runOnUiThread(() -> web.evaluateJavascript(js, null));
                } catch (Exception e) {
                    runOnUiThread(() -> web.evaluateJavascript("scanError('Scan error: IP range check karein')", null));
                }
            }).start();
        }
        private boolean tcpOpen(String ip, int port, int timeout) {
            try (Socket s = new Socket()) { s.connect(new InetSocketAddress(ip, port), timeout); return true; }
            catch (Exception e) { return false; }
        }
        private long ipToLong(String ip) {
            String[] p = ip.split("\\."); long r = 0;
            for (String x : p) r = (r << 8) + Long.parseLong(x);
            return r;
        }
        private String longToIp(long ip) {
            return ((ip >> 24) & 255) + "." + ((ip >> 16) & 255) + "." + ((ip >> 8) & 255) + "." + (ip & 255);
        }
        @JavascriptInterface public void openExternal(String url) {
            try { startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url))); } catch (Exception ignored) {}
        }
        @JavascriptInterface public void shareText(String text) {
            try {
                Intent i = new Intent(Intent.ACTION_SEND);
                i.setType("text/plain");
                i.putExtra(Intent.EXTRA_TEXT, text);
                startActivity(Intent.createChooser(i, "Share"));
            } catch (Exception ignored) {}
        }
        @JavascriptInterface public String getAppVersion() { return installedVersion(); }
        @JavascriptInterface public void checkUpdate() {
            new Thread(() -> {
                String current = installedVersion();
                try {
                    HttpURLConnection c = (HttpURLConnection) new URL(UPDATE_URL + "?t=" + System.currentTimeMillis()).openConnection();
                    c.setConnectTimeout(8000); c.setReadTimeout(8000);
                    c.setRequestProperty("Cache-Control", "no-cache");
                    BufferedReader br = new BufferedReader(new InputStreamReader(c.getInputStream()));
                    StringBuilder sb = new StringBuilder(); String line;
                    while ((line = br.readLine()) != null) sb.append(line);
                    br.close();
                    String json = sb.toString();
                    String latest = jsonValue(json, "version");
                    String apk = safeApkUrl(jsonValue(json, "apk_url"));
                    String notes = jsonValue(json, "notes");
                    runOnUiThread(() -> {
                        android.app.AlertDialog.Builder b = new android.app.AlertDialog.Builder(MainActivity.this);
                        b.setTitle("Netvora Update");
                        if (latest != null && compareVersions(latest, current) > 0) {
                            b.setMessage("New version available: v" + latest + "\nCurrent version: v" + current + "\n\n" + (notes == null ? "" : notes) + "\n\nDownload Update dabane se APK direct download hoga.");
                            b.setPositiveButton("Download Update", (d, w) -> downloadApk(apk));
                            b.setNegativeButton("Later", null);
                        } else {
                            b.setMessage("Aap ka Netvora up to date hai.\nCurrent version: v" + current + "\nLatest version: v" + (latest == null ? current : latest));
                            b.setPositiveButton("OK", null);
                            b.setNegativeButton("Download APK", (d, w) -> downloadApk(apk));
                        }
                        b.show();
                    });
                } catch (Exception e) {
                    runOnUiThread(() -> new android.app.AlertDialog.Builder(MainActivity.this).setTitle("Netvora Update").setMessage("Update check nahi ho saka. Internet check karein.\nCurrent version: v" + current).setPositiveButton("OK", null).setNegativeButton("Download APK", (d, w) -> downloadApk(APK_URL)).show());
                }
            }).start();
        }
        @JavascriptInterface public void downloadUpdate() {
            downloadApk(APK_URL);
        }
        private String jsonValue(String json, String key) {
            try {
                String pattern = "\"" + key + "\"";
                int i = json.indexOf(pattern); if (i < 0) return null;
                int colon = json.indexOf(':', i + pattern.length());
                int q1 = json.indexOf('"', colon + 1);
                int q2 = json.indexOf('"', q1 + 1);
                if (q1 < 0 || q2 < 0) return null;
                return json.substring(q1 + 1, q2);
            } catch (Exception e) { return null; }
        }
    }

    @Override protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        web = new WebView(this);
        web.getSettings().setJavaScriptEnabled(true);
        web.getSettings().setDomStorageEnabled(true);
        web.getSettings().setAllowFileAccess(true);
        web.addJavascriptInterface(new Bridge(), "AndroidBridge");
        web.setDownloadListener((url, userAgent, contentDisposition, mimeType, contentLength) -> downloadApk(url));
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView v, android.webkit.WebResourceRequest r) {
                String url = r.getUrl().toString();
                String lower = url.toLowerCase();
                if (lower.contains(".apk") || lower.contains("/releases/download/") || lower.contains("/actions/") || lower.contains("/workflows")) {
                    downloadApk(url);
                    return true;
                }
                if (url.startsWith("https://wa.me/") || url.startsWith("tel:") || url.startsWith("mailto:")) {
                    try { startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url))); } catch (Exception ignored) {}
                    return true;
                }
                return false;
            }
        });
        setContentView(web);
        web.loadDataWithBaseURL("file:///android_asset/", HTML, "text/html", "UTF-8", null);
    }

    private static final String HTML =
"<!doctype html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>" +
"<style>body{font-family:Arial,sans-serif;background:#f4f6fb;color:#172033;margin:0;padding:18px}.card{background:#fff;border-radius:16px;padding:18px;margin:14px 0;box-shadow:0 4px 18px #0001}h1{color:#1457d9}button{background:#1457d9;color:#fff;border:0;border-radius:10px;padding:12px 16px;font-weight:bold;margin:6px 6px 6px 0}input{width:100%;box-sizing:border-box;padding:12px;border:1px solid #ccd;border-radius:10px;margin:6px 0}.result{white-space:pre-wrap;background:#f8fafc;border-radius:10px;padding:12px;min-height:40px}.muted{color:#667}</style></head><body>" +
"<h1>Netvora</h1><p class='muted'>CCTV, network aur ZK attendance/access control assistant.</p>" +
"<div class='card' id='appupdate'><h2>App Update</h2><p class='muted'>Current app version: v2.2.0</p>" +
"<p>Check Update app ke andar installed version check karega. Download Update direct Netvora.apk download karega, GitHub workflows page nahi khulega.</p>" +
"<button onclick='checkUpdate()'>Check Update</button><button onclick='downloadUpdate()'>Download Update</button></div>" +
"<div class='card'><h2>IP Scanner</h2><p class='muted'>Start aur end IP likh kar used/free IPs check karein.</p>" +
"<input id='start' placeholder='Start IP e.g. 192.168.1.1'><input id='end' placeholder='End IP e.g. 192.168.1.254'>" +
"<button onclick='scan()'>Scan IPs</button><div id='scanOut' class='result'>Result yahan aayega.</div></div>" +
"<div class='card'><h2>Quick Help</h2><p>Hikvision, Dahua, Uniview, TP-Link, ZKTeco aur networking sawal Netvora web app mein pooch sakte hain.</p>" +
"<button onclick=\"openExternal('https://mussawarhussainhydari.github.io/netvora/')\">Open Netvora Web</button>" +
"<button onclick=\"shareText('Netvora - CCTV, network and ZK assistant')\">Share App</button></div>" +
"<script>" +
"function checkUpdate(){if(window.AndroidBridge&&AndroidBridge.checkUpdate){AndroidBridge.checkUpdate()}else{alert('Update check sirf Android app mein available hai.')}}" +
"function downloadUpdate(){if(window.AndroidBridge&&AndroidBridge.downloadUpdate){AndroidBridge.downloadUpdate()}else{alert('APK download sirf Android app mein available hai.')}}" +
"function openExternal(u){if(window.AndroidBridge&&AndroidBridge.openExternal){AndroidBridge.openExternal(u)}else{window.open(u,'_blank')}}" +
"function shareText(t){if(window.AndroidBridge&&AndroidBridge.shareText){AndroidBridge.shareText(t)}else if(navigator.share){navigator.share({text:t})}else{alert(t)}}" +
"function scan(){var s=document.getElementById('start').value.trim(),e=document.getElementById('end').value.trim();document.getElementById('scanOut').textContent='Scanning...';if(window.AndroidBridge&&AndroidBridge.scanRange){AndroidBridge.scanRange(s,e)}else{document.getElementById('scanOut').textContent='IP scan sirf Android app mein available hai.'}}" +
"function scanResult(used,free){document.getElementById('scanOut').textContent='Used IPs:\\n'+(used?used.split(',').join('\\n'):'None')+'\\n\\nFree IPs:\\n'+(free?free.split(',').join('\\n'):'None')}" +
"function scanError(m){document.getElementById('scanOut').textContent=m}" +
"</script></body></html>";
}
