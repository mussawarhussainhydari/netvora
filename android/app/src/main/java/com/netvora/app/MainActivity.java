package com.netvora.app;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.webkit.JavascriptInterface;
import android.webkit.WebView;
import android.webkit.WebViewClient;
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

    public class Bridge {
        @JavascriptInterface public void scanRange(String start, String end) {
            new Thread(() -> {
                List<String> used = new ArrayList<>();
                List<String> free = new ArrayList<>();
                try {
                    long a = ipToLong(start.trim());
                    long b = ipToLong(end.trim());
                    if (b < a || b - a > 1023) {
                        runOnUiThread(() -> web.evaluateJavascript(
                            "scanError('Start/End IP theek likhein, zyada se zyada 1024 IPs')", null));
                        return;
                    }
                    ExecutorService pool = Executors.newFixedThreadPool(64);
                    List<Future<String>> futures = new ArrayList<>();
                    List<String> ips = new ArrayList<>();
                    for (long i = a; i <= b; i++) {
                        final String ip = longToIp(i);
                        ips.add(ip);
                        futures.add(pool.submit(() -> check(ip)));
                    }
                    for (int i = 0; i < futures.size(); i++) {
                        try {
                            String result = futures.get(i).get(4, TimeUnit.SECONDS);
                            if (result != null) used.add(result); else free.add(ips.get(i));
                        } catch (Exception e) { free.add(ips.get(i)); }
                    }
                    pool.shutdownNow();
                } catch (Exception e) {
                    runOnUiThread(() -> web.evaluateJavascript(
                        "scanError('IP format theek nahi, maslan 192.168.1.1')", null));
                    return;
                }
                String js = "showScan(" + used.size() + "," + free.size() + ","
                    + quote(String.join("\n", used)) + "," + quote(String.join(", ", free)) + ")";
                runOnUiThread(() -> web.evaluateJavascript(js, null));
            }).start();
        }


        private volatile String apkUrl = "https://github.com/mussawarhussainhydari/netvora/releases/latest/download/Netvora.apk";
        @JavascriptInterface public void checkUpdate() {
            new Thread(() -> {
                String msg;
                try {
                    HttpURLConnection c = (HttpURLConnection) new URL(
                        "https://raw.githubusercontent.com/mussawarhussainhydari/netvora/main/version.json").openConnection();
                    c.setConnectTimeout(8000); c.setReadTimeout(8000);
                    StringBuilder sb = new StringBuilder(); String line;
                    try (BufferedReader r = new BufferedReader(new InputStreamReader(c.getInputStream()))) {
                        while ((line = r.readLine()) != null) sb.append(line);
                    }
                    String json = sb.toString();
                    java.util.regex.Matcher mv = java.util.regex.Pattern.compile("\"version\"\\s*:\\s*\"([^\"]+)\"").matcher(json);
                    java.util.regex.Matcher ma = java.util.regex.Pattern.compile("\"apk_url\"\\s*:\\s*\"([^\"]+)\"").matcher(json);
                    String latest = mv.find() ? mv.group(1) : "";
                    if (ma.find() && ma.group(1).startsWith("https://github.com/mussawarhussainhydari/netvora/releases/")) apkUrl = ma.group(1);
                    if (latest.isEmpty()) msg = "Update check nahi ho saka, internet check karein.";
                    else if (latest.equals("2.2.0")) msg = "Aap latest version v2.2.0 par hain.";
                    else msg = "Naya update available hai: v" + latest + " (current v2.2.0). Download Update dabayein, APK seedha download hogi.";
                } catch (Exception e) {
                    msg = "Update server tak nahi pohncha, internet check karein.";
                }
                final String m = msg;
                runOnUiThread(() -> web.evaluateJavascript("updateMsg(" + quote(m) + ")", null));
            }).start();
        }
        @JavascriptInterface public void downloadUpdate() {
            runOnUiThread(() -> {
                try { startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(apkUrl))); }
                catch (Exception e) {
                    web.evaluateJavascript("updateMsg('Download open nahi ho saka, internet/browser check karein.')", null);
                }
            });
        }
        private long ipToLong(String ip) {
            String[] p = ip.split("\\.");
            if (p.length != 4) throw new IllegalArgumentException("bad ip");
            long v = 0;
            for (String x : p) {
                int n = Integer.parseInt(x);
                if (n < 0 || n > 255) throw new IllegalArgumentException("bad ip");
                v = (v << 8) + n;
            }
            return v;
        }
        private String longToIp(long v) {
            return ((v >> 24) & 255) + "." + ((v >> 16) & 255) + "." + ((v >> 8) & 255) + "." + (v & 255);
        }
        private String quote(String s) {
            return "'" + s.replace("\\", "\\\\").replace("'", "\\'").replace("\n", "\\n") + "'";
        }
        private String mac(String ip) {
            try {
                for (String line : java.nio.file.Files.readAllLines(java.nio.file.Paths.get("/proc/net/arp"))) {
                    String[] parts = line.trim().split("\\s+");
                    if (parts.length > 3 && parts[0].equals(ip)) return parts[3].toUpperCase();
                }
            } catch (Exception ignored) {}
            return "MAC not available";
        }
        private String guessType(List<Integer> ports, String host) {
            String h = host == null ? "" : host.toLowerCase();
            if (ports.contains(4370)) return "ZK attendance/access";
            if (h.contains("iphone") || h.contains("android") || h.contains("galaxy") || h.contains("redmi")
                    || h.contains("vivo") || h.contains("oppo") || h.contains("realme") || h.contains("-a26")
                    || h.contains("sm-") || h.contains("huawei") || h.contains("honor")) return "Mobile";
            if (h.contains("laptop") || h.contains("desktop") || h.contains("macbook") || h.contains("windows")
                    || h.contains("-pc") || h.contains("thinkpad")) return "Laptop/PC";
            if (h.contains("router") || h.contains("gateway") || h.contains("etisalat") || h.contains("archer")
                    || h.contains("tplink") || h.contains("hub") || h.contains("modem")) return "Router";
            if (h.contains("camera") || h.contains("ipc") || h.contains("nvr") || h.contains("dvr")
                    || h.contains("hikvision") || h.contains("dahua") || h.contains("unv")) return "Camera/NVR";
            if (ports.contains(554) || ports.contains(37777) || ports.contains(34567)) return "Camera/NVR";
            if (ports.contains(8000) && ports.contains(80)) return "Camera/NVR (possible)";
            if (ports.contains(161)) return "Switch/network";
            if (ports.contains(22) || ports.contains(3389)) return "Laptop/PC (possible)";
            if (ports.contains(80) || ports.contains(443)) return "Web device";
            return "Unknown device";
        }
        private String check(String ip) {
            try {
                InetAddress addr = InetAddress.getByName(ip);
                boolean online = addr.isReachable(700);
                List<Integer> ports = new ArrayList<>();
                for (int port : new int[]{80,443,554,8000,37777,34567,4370,161,22,23,3389}) {
                    try (Socket socket = new Socket()) {
                        socket.connect(new InetSocketAddress(ip, port), 350);
                        ports.add(port); online = true;
                    } catch (Exception ignored) {}
                }
                if (!online) return null;
                String host = addr.getCanonicalHostName();
                return ip + "|" + host + "|" + guessType(ports, host) + "|" + ports + "|" + mac(ip)
                    + "|ONVIF details laptop version se milegi";
            } catch (Exception e) { return null; }
        }
    }

    @Override protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        web = new WebView(this);
        web.getSettings().setJavaScriptEnabled(true);
        web.addJavascriptInterface(new Bridge(), "Netvora");
        web.setWebViewClient(new WebViewClient());
        String html = "<html><head><meta name='viewport' content='width=device-width,initial-scale=1'>"
            + "<style>body{font-family:sans-serif;margin:16px;background:#eef2f7}header{background:#123c69;color:white;padding:20px;border-radius:14px}section{background:white;padding:18px;margin:14px 0;border-radius:14px}input{padding:10px;margin:4px;width:42%}button{padding:10px 16px;background:#1677ff;color:white;border:0;border-radius:8px;margin:4px}</style></head><body>"
            + "<header><h1>Netvora</h1><p>CCTV - Network - ZK Attendance / Access Control - v2.2.0</p></header>"
            + "<section><h2>Home Dashboard</h2><p id=stats>Scan ke baad yahan total devices, Camera/NVR, ZK aur free IPs nazar aayengi.</p></section>"
            + "<section><h2>Device Management</h2><p>Start IP aur End IP likh kar exact range scan karein.</p>"
            + "Start IP <input id=sip value='192.168.1.1'><br>End IP <input id=eip value='192.168.1.254'><br>"
            + "<button onclick=startScan()>Scan Range</button><p id=summary>Ready</p>"
            + "<input id=search placeholder='Search IP / MAC / Device / Type' oninput=filterDevices() style='width:92%'>"
            + "<h3>Connected Devices</h3><div id=used>-</div><h3>Free IPs</h3><div id=free>-</div></section>"
            + "<section><h2>Batch IP Plan</h2>Start IP <input id=bstart value='192.168.1.101'> Count <input id=bcount type=number value=32>"
            + "<button onclick=batch()>Plan Banao</button><div id=batchout></div></section>"
            + "<section><h2>Bandwidth &amp; Storage Calculator</h2>Cameras <input id=c type=number value=12> Mbps <input id=m type=number value=3> Days <input id=d type=number value=30>"
            + "<button onclick=calc()>Calculate</button><p id=o></p></section>"
            + "<section><h2>Check Update</h2><p>Current version v2.2.0. Check Update se naya version pata chalega, Download Update se APK seedha download hogi (workflows page nahi khulega). Old app delete karne ki zaroorat nahi.</p>"
            + "<button onclick=\"updateMsg('Checking...');Netvora.checkUpdate()\">Check Update</button>"
            + "<button onclick=\"Netvora.downloadUpdate()\">Download Update</button><p id=updmsg></p></section>"
            + "<section><h2>Site Memory</h2><p>Site, device aur fault history laptop version mein save hoti hai. Mobile sync next step hai.</p></section>"
            + "<script>"
            + "let allDevices=[];"
            + "function startScan(){summary.textContent='Scanning...';used.textContent='-';free.textContent='-';Netvora.scanRange(sip.value,eip.value)}"
            + "function scanError(msg){summary.textContent=msg}"
            + "function updateMsg(msg){updmsg.textContent=msg}"
            + "function showScan(u,f,usedText,freeText){summary.innerHTML='Used IPs: <b>'+u+'</b> &nbsp; Free IPs: <b>'+f+'</b>';"
            + "allDevices=usedText?usedText.split('\\n'):[];renderDevices(allDevices);"
            + "let cam=allDevices.filter(x=>x.includes('Camera')).length;let zk=allDevices.filter(x=>x.includes('ZK')).length;"
            + "stats.innerHTML='Devices: <b>'+u+'</b> | Camera/NVR: <b>'+cam+'</b> | ZK: <b>'+zk+'</b> | Free IPs: <b>'+f+'</b>';"
            + "free.innerHTML=freeText?freeText.split(', ').map(x=>'<span style=\"display:inline-block;background:#e8f5e9;padding:6px;margin:3px;border-radius:6px\">'+x+'</span>').join(''):'-'}"
            + "function renderDevices(list){used.innerHTML=list.length?list.map(x=>{let p=x.split('|');"
            + "return '<div style=\"border:1px solid #ddd;border-radius:10px;padding:12px;margin:8px 0\"><b>IP:</b> '+p[0]+'<br><b>Device:</b> '+p[1]+'<br><b>Type:</b> '+p[2]+'<br><b>Ports:</b> '+p[3]+'<br><b>MAC:</b> '+p[4]+'<br><b>Model/Serial:</b> '+p[5]+'</div>'}).join(''):'No device found'}"
            + "function filterDevices(){let q=search.value.toLowerCase();renderDevices(allDevices.filter(x=>x.toLowerCase().includes(q)))}"
            + "function batch(){let p=bstart.value.split('.').map(Number);let out='';for(let i=0;i<Number(bcount.value);i++){out+='CAM-'+(i+1)+' - '+p[0]+'.'+p[1]+'.'+p[2]+'.'+(p[3]+i)+'<br>'}batchout.innerHTML=out}"
            + "function calc(){let cc=+c.value,mm=+m.value,dd=+d.value,b=cc*mm,gb=mm*10.8*cc*dd;"
            + "o.innerHTML='Bandwidth: <b>'+b.toFixed(1)+' Mbps</b><br>With 20% spare: <b>'+(b*1.2).toFixed(1)+' Mbps</b><br>Storage: <b>'+gb.toFixed(0)+' GB ('+(gb/1000).toFixed(2)+' TB)</b>'}"
            + "</script></body></html>";
        web.loadDataWithBaseURL(null, html, "text/html", "UTF-8", null);
        setContentView(web);
    }
}
