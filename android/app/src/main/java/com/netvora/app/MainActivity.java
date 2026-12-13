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
                return ip + " | " + host + " | " + type + " | Ports: " + ports;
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
            + "<section><h2>Network Scan</h2><p>Wi-Fi network ka base IP likhein, maslan 192.168.1</p><input id=base value='192.168.1'><button onclick=startScan()>Scan Network</button><p id=summary>Ready</p><h3>Connected Devices</h3><pre id=used>-</pre><h3>Free IPs</h3><pre id=free>-</pre></section>"
            + "<section><h2>Bandwidth & Storage Calculator</h2><input id=c type=number value=8><input id=m type=number value=4><input id=d type=number value=30><button onclick=calc()>Calculate</button><p id=o></p></section>"
            + "<section><h2>Site Memory</h2><p>Site, device and fault history sync next update mein aayega.</p></section>"
            + "<script>function startScan(){summary.textContent='Scanning...';used.textContent='-';free.textContent='-';Netvora.scan(base.value)}"
            + "function showScan(u,f,usedText,freeText){summary.innerHTML='Used IPs: <b>'+u+'</b> &nbsp; Free IPs: <b>'+f+'</b>';used.textContent=usedText||'No device found';free.textContent=freeText}"
            + "function calc(){let c=+document.getElementById('c').value,m=+document.getElementById('m').value,d=+document.getElementById('d').value,b=c*m,gb=m*10.8*c*d;o.innerHTML='Bandwidth: <b>'+b.toFixed(1)+' Mbps</b><br>With 20% spare: <b>'+(b*1.2).toFixed(1)+' Mbps</b><br>Storage: <b>'+gb.toFixed(0)+' GB ('+(gb/1000).toFixed(2)+' TB)</b>'}</script>"
            + "</body></html>";
        web.loadDataWithBaseURL(null, html, "text/html", "UTF-8", null);
        setContentView(web);
    }
}
