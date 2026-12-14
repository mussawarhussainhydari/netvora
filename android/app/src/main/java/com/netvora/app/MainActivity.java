package com.netvora.app;

import android.app.Activity;
import android.os.Bundle;
import android.webkit.JavascriptInterface;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.*;

public class MainActivity extends Activity {
    private WebView web;

    public class Bridge {
        @JavascriptInterface public void scan(String base) {
            new Thread(() -> {
                List<String> used = new ArrayList<>();
                List<String> free = new ArrayList<>();
                ExecutorService pool = Executors.newFixedThreadPool(64);
                List<Future<String>> futures = new ArrayList<>();
                for (int i = 1; i <= 254; i++) {
                    final String ip = base + "." + i;
                    futures.add(pool.submit(() -> check(ip)));
                }
                for (int i = 0; i < futures.size(); i++) {
                    String ip = base + "." + (i + 1);
                    try {
                        String result = futures.get(i).get(3, TimeUnit.SECONDS);
                        if (result != null) used.add(result); else free.add(ip);
                    } catch (Exception e) { free.add(ip); }
                }
                pool.shutdownNow();
                String js = "showScan(" + used.size() + "," + free.size() + ","
                    + quote(String.join("\\n", used)) + "," + quote(String.join(", ", free)) + ")";
                runOnUiThread(() -> web.evaluateJavascript(js, null));
            }).start();
        }
        private String quote(String s) { return "'" + s.replace("\\", "\\\\").replace("'", "\\'").replace("\n", "\\n") + "'"; }
        private String mac(String ip) {
            try {
                for (String line : java.nio.file.Files.readAllLines(java.nio.file.Paths.get("/proc/net/arp"))) {
                    String[] parts = line.trim().split("\\s+");
                    if (parts.length > 3 && parts[0].equals(ip)) return parts[3];
                }
            } catch (Exception ignored) {}
            return "MAC not available";
        }
        private String check(String ip) {
            try {
                InetAddress addr = InetAddress.getByName(ip);
                boolean online = addr.isReachable(700);
                List<Integer> ports = new ArrayList<>();
                for (int port : new int[]{80,443,554,8000,37777,4370,161,22,23}) {
                    try (Socket socket = new Socket()) {
                        socket.connect(new InetSocketAddress(ip, port), 350);
                        ports.add(port); online = true;
                    } catch (Exception ignored) {}
                }
                if (!online) return null;
                String host = addr.getCanonicalHostName();
                String type = ports.contains(4370) ? "ZK attendance/access" :
                    (ports.contains(554) || ports.contains(8000) || ports.contains(37777)) ? "Camera/NVR" :
                    ports.contains(161) ? "Switch/network" : "Unknown device";
                return ip + "|" + host + "|" + type + "|" + ports + "|" + mac(ip) + "|ONVIF check pending";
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
            + "<style>body{font-family:sans-serif;margin:16px;background:#eef2f7}header{background:#123c69;color:white;padding:20px;border-radius:14px}section{background:white;padding:18px;margin:14px 0;border-radius:14px}input{padding:10px;margin:4px;width:42%}button{padding:10px 16px;background:#1677ff;color:white;border:0;border-radius:8px}pre{white-space:pre-wrap;background:#f3f6fa;padding:12px;border-radius:8px}</style></head><body>"
            + "<header><h1>Netvora</h1><p>CCTV • Network • ZK Attendance / Access Control</p></header>"
            + "<section><h2>Home Dashboard<br>Device Management<br>Batch IP Plan<br>Start IP<br>End IP<br>Network Scan</h2><p>Wi-Fi network ka base IP likhein, maslan 192.168.1</p><input id=base value='192.168.1'><button onclick=startScan()>Scan Network</button><p id=summary>Ready</p><input id=search placeholder='Search IP / MAC / Serial / Device' oninput=filterDevices() style='width:92%'><h3>Connected Devices</h3><div id=used>-</div><h3>Free IPs</h3><div id=free>-</div></section>"
            + "<section><h2>Bandwidth & Storage Calculator</h2><input id=c type=number value=8><input id=m type=number value=4><input id=d type=number value=30><button onclick=calc()>Calculate</button><p id=o></p></section>"
            + "<section><h2>Check Update</h2><button onclick=\"window.open('https://github.com/mussawarhussainhydari/netvora/actions')\">Download Update</button><h2>Site Memory</h2><p>Site, device and fault history sync next update mein aayega.</p></section>"
            + "<script>function startScan(){summary.textContent='Scanning...';used.textContent='-';free.textContent='-';Netvora.scan(base.value)}"
            + "let allDevices=[];"
            + "function showScan(u,f,usedText,freeText){summary.innerHTML='Used IPs: <b>'+u+'</b> &nbsp; Free IPs: <b>'+f+'</b>';allDevices=usedText?usedText.split(/\\n|\n/):[];renderDevices(allDevices);free.innerHTML=freeText.split(', ').map(x=>'<span style=\"display:inline-block;background:#e8f5e9;padding:6px;margin:3px;border-radius:6px\">'+x+'</span>').join('')}"
            + "function renderDevices(list){used.innerHTML=list.length?list.map(x=>{let p=x.split('|');return '<div class=device style=\"border:1px solid #ddd;border-radius:10px;padding:12px;margin:8px 0\"><b>IP:</b> '+p[0]+'<br><b>Device:</b> '+p[1]+'<br><b>Type:</b> '+p[2]+'<br><b>Ports:</b> '+p[3]+'<br><b>MAC:</b> '+p[4]+'<br><b>Model/Serial:</b> '+p[5]+'<br><button onclick=editIp(\''+p[0]+'\')>Edit IP</button></div>'}).join(''):'No device found'}"
            + "function editIp(ip){let n=prompt('Camera ki new IP likhein',ip);if(n)alert('IP edit request: '+ip+' -> '+n+'\nCamera username/password aur ONVIF permission ke baad ye change apply hoga.')} function filterDevices(){let q=search.value.toLowerCase();renderDevices(allDevices.filter(x=>x.toLowerCase().includes(q)))}""
            + "function calc(){let c=+document.getElementById('c').value,m=+document.getElementById('m').value,d=+document.getElementById('d').value,b=c*m,gb=m*10.8*c*d;o.innerHTML='Bandwidth: <b>'+b.toFixed(1)+' Mbps</b><br>With 20% spare: <b>'+(b*1.2).toFixed(1)+' Mbps</b><br>Storage: <b>'+gb.toFixed(0)+' GB ('+(gb/1000).toFixed(2)+' TB)</b>'}</script>"
            + "</body></html>";
        web.loadDataWithBaseURL(null, html, "text/html", "UTF-8", null);
        setContentView(web);
    }
}
