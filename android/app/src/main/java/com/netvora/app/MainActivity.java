package com.netvora.app;
import android.app.Activity;
import android.os.Bundle;
import android.webkit.WebView;
import android.webkit.WebViewClient;
public class MainActivity extends Activity {
    @Override protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        WebView web = new WebView(this);
        web.getSettings().setJavaScriptEnabled(true);
        web.setWebViewClient(new WebViewClient());
        String html = "<html><head><meta name='viewport' content='width=device-width,initial-scale=1'>"
            + "<style>body{font-family:sans-serif;margin:20px;background:#eef2f7}header{background:#123c69;color:white;padding:20px;border-radius:14px}section{background:white;padding:18px;margin:14px 0;border-radius:14px}input{padding:10px;margin:4px;width:42%}button{padding:10px 16px;background:#1677ff;color:white;border:0;border-radius:8px}</style></head><body>"
            + "<header><h1>Netvora</h1><p>CCTV Network ZK Attendance / Access Control</p></header>"
            + "<section><h2>Bandwidth and Storage Calculator</h2><input id=c type=number value=8 placeholder=Cameras><input id=m type=number value=4 placeholder='Mbps each'><input id=d type=number value=30 placeholder=Days><button onclick=calc()>Calculate</button><p id=o></p></section>"
            + "<section><h2>Site Memory</h2><p>Site, device and fault history will sync with the laptop version in the next update.</p></section>"
            + "<script>function calc(){let c=+document.getElementById('c').value,m=+document.getElementById('m').value,d=+document.getElementById('d').value,b=c*m,gb=m*10.8*c*d;document.getElementById('o').innerHTML='Bandwidth: <b>'+b.toFixed(1)+' Mbps</b><br>With 20% spare: <b>'+(b*1.2).toFixed(1)+' Mbps</b><br>Storage: <b>'+gb.toFixed(0)+' GB ('+(gb/1000).toFixed(2)+' TB)</b>'}</script>"
            + "</body></html>";
        web.loadDataWithBaseURL(null, html, "text/html", "UTF-8", null);
        setContentView(web);
    }
}
