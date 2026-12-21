package com.netvora.app;

import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.content.ActivityNotFoundException;
import android.content.pm.PackageInfo;
import android.net.Uri;
import android.os.Bundle;
import android.os.Environment;
import android.webkit.JavascriptInterface;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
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
    private ApprovalFeatures approval; private ApprovalFeatures.Bridge approvalBridge;
    private WebView web; private Intent pendingScanIntent; private boolean pageReady;
    private ValueCallback<Uri[]> filePathCallback;
    private String pendingSaveContent;
    private java.io.File pendingInstallApk;
    private static final int REQUEST_CHOOSER_CHOOSER = 7101;
    private static final int REQUEST_RECORD_AUDIO = 2841;
    private android.speech.SpeechRecognizer speechRecognizer;
    private boolean voiceTriedEnglish;
    // Voice note: MediaRecorder audio + SpeechRecognizer transcript saath,
    // reply Android TextToSpeech se. Audio sirf device par rehta hai.
    private android.media.MediaRecorder voiceRecorder;
    private java.io.File voiceNoteFile;
    private long voiceNoteStartedAt;
    private boolean voiceNoteMode;
    private String voiceNoteTranscript = "";
    private boolean voiceNoteDeliverPending;
    private android.speech.tts.TextToSpeech tts;
    private boolean ttsReady;
    private String pendingSpeakText;
    private String pendingSpeakLang;
    private android.webkit.PermissionRequest pendingMicRequest;
    // Live Voice native mic: WebView getUserMedia kuch phones par mic
    // permission ALLOWED hone ke bawajood fail ho jata hai (manifest mein
    // MODIFY_AUDIO_SETTINGS bhi missing tha), is liye phone par asal mic
    // AudioRecord 16kHz PCM se JS ko stream hota hai.
    private android.media.AudioRecord liveMicRecord;
    private Thread liveMicThread;
    private volatile boolean liveMicRunning;
    private boolean pendingLiveMic;
    private final android.os.Handler voiceHandler = new android.os.Handler(android.os.Looper.getMainLooper());
    private Runnable voiceTimeout;
    private static final int VAULT_FILE_REQUEST = 1002;
    private String vaultFileMode = "import";
    private static final int REQUEST_SAVE_FILE = 7102;
    private static final String CURRENT_VERSION = "1.5.12.52";
    // Display version stays on the 1.5.12.x line; Android install-over and
    // update detection use this ever-increasing code (v2.6.1 was 261, v2.6.2
    // was 262, v1.5.12.1 was 263, v1.5.12.3 was 265, v1.5.12.4 was 266, this v1.5.12.9 is 270).
    private static final long CURRENT_VERSION_CODE = 314;
    private static final String UPDATE_URL = "https://raw.githubusercontent.com/mussawarhussainhydari/netvora/main/version.json";
    private static final String APK_URL = "https://github.com/mussawarhussainhydari/netvora/releases/latest/download/AinV-Solution.apk";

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
        settings.setLoadsImagesAutomatically(true);
        // Hardware-accelerated rendering for smooth scrolling of big lists.
        web.setLayerType(android.view.View.LAYER_TYPE_HARDWARE, null);
        // No clearCache()/clearHistory() on every start: the page HTML is
        // embedded in the APK and LOAD_NO_CACHE is set above, so an old UI
        // cannot persist, and wiping the cache each launch only slowed
        // startup down.
        web.setWebViewClient(new WebViewClient() {
            @Override public void onPageFinished(WebView view, String url) { pageReady = true; restoreScanState(); } @Override public boolean shouldOverrideUrlLoading(WebView view, String url) {
                if (url == null) return false;
                if (url.contains("AinV-Solution.apk") || url.endsWith(".apk")) { downloadApk(url); return true; }
                if (url.startsWith("http://") || url.startsWith("https://")) {
                    if (url.contains("netvora.local")) return false;
                    try { startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url))); } catch (Exception ignored) {}
                    return true;
                }
                return false;
            }
        });
        web.setDownloadListener((url, userAgent, contentDisposition, mimeType, contentLength) -> downloadApk(url));
        web.setWebChromeClient(new WebChromeClient() {
            @Override public void onPermissionRequest(android.webkit.PermissionRequest request) {
                runOnUiThread(() -> {
                    boolean mic = false;
                    for (String r : request.getResources()) if (android.webkit.PermissionRequest.RESOURCE_AUDIO_CAPTURE.equals(r)) mic = true;
                    if (!mic) { request.deny(); return; }
                    if (checkSelfPermission("android.permission.RECORD_AUDIO") == android.content.pm.PackageManager.PERMISSION_GRANTED) {
                        request.grant(new String[]{android.webkit.PermissionRequest.RESOURCE_AUDIO_CAPTURE});
                    } else {
                        pendingMicRequest = request;
                        requestPermissions(new String[]{"android.permission.RECORD_AUDIO"}, REQUEST_RECORD_AUDIO);
                    }
                });
            }
            @Override public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, WebChromeClient.FileChooserParams params) {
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
        }
        });
        web.addJavascriptInterface(new Bridge(), "Android");
        approval = new ApprovalFeatures(this, script -> callJs(script)); approvalBridge = approval.new Bridge();
        web.loadDataWithBaseURL("https://netvora.local/", html(), "text/html", "UTF-8", null);
        setContentView(web); ScanService.setListener(script -> callJs(script));
    }
    private Intent buildFileChooserIntent() {
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("*/*");
        intent.putExtra(Intent.EXTRA_MIME_TYPES, new String[] {
            "application/zip", "application/x-zip-compressed",
            "text/plain", "text/csv", "text/comma-separated-values", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "application/vnd.ms-excel.sheet.macroEnabled.12",
            "application/json", "application/octet-stream"});
        intent.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, false);
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        return Intent.createChooser(intent, "Select a WhatsApp ZIP / TXT / CSV / .netvora file");
    }


    @Override protected void onResume() { super.onResume(); if (web != null) web.onResume(); ScanService.setUiForeground(true); ScanService.setListener(script -> callJs(script)); if (pageReady) restoreScanState(); if (pendingInstallApk != null && canInstallPackages()) { java.io.File f = pendingInstallApk; pendingInstallApk = null; launchInstaller(f); } } @Override protected void onPause() { ScanService.setUiForeground(false); stopLiveMicNative(); if (web != null) web.onPause(); super.onPause(); } @Override public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) { super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode == REQUEST_RECORD_AUDIO) {
            boolean granted = grantResults.length > 0 && grantResults[0] == android.content.pm.PackageManager.PERMISSION_GRANTED;
            if (pendingMicRequest != null) {
                android.webkit.PermissionRequest pr = pendingMicRequest; pendingMicRequest = null;
                if (granted) pr.grant(new String[]{android.webkit.PermissionRequest.RESOURCE_AUDIO_CAPTURE}); else pr.deny();
                return;
            }
            if (granted) { if (pendingLiveMic) { pendingLiveMic = false; startLiveMicNative(); } else if (pendingVoiceNote) { pendingVoiceNote = false; startVoiceNoteNative(); } else startVoiceNative("ur-PK"); }
            else if (pendingLiveMic) { pendingLiveMic = false; liveMicJsError("PERMISSION_DENIED", "RECORD_AUDIO denied"); } else callJs("window.AinVVoice&&AinVVoice.onError('Mic permission is off. Allow the mic for AinV Solution in Settings, or type instead.')");
            return;
        } if (requestCode == 262 && pendingScanIntent != null) { Intent intent = pendingScanIntent; pendingScanIntent = null; boolean granted = grantResults.length > 0 && grantResults[0] == android.content.pm.PackageManager.PERMISSION_GRANTED; if (!granted) Toast.makeText(this, "Notifications are off. The scan will still run in the background, but its progress notification may be hidden.", Toast.LENGTH_LONG).show(); launchScanService(intent); } } private void startIpScanService(String startIp, String endIp, int timeoutMs) { Intent intent = new Intent(this, ScanService.class); intent.setAction(ScanService.ACTION_IP_SCAN); intent.putExtra(ScanService.EXTRA_START_IP, startIp); intent.putExtra(ScanService.EXTRA_END_IP, endIp); intent.putExtra(ScanService.EXTRA_TIMEOUT_MS, timeoutMs); startScanService(intent); } private void startDiscoveryService() { Intent intent = new Intent(this, ScanService.class); intent.setAction(ScanService.ACTION_DISCOVERY); startScanService(intent); } private void startScanService(final Intent intent) { runOnUiThread(() -> { if (ScanService.isScanRunning()) { Toast.makeText(this, "A scan is already running in the background.", Toast.LENGTH_LONG).show(); restoreScanState(); return; } if (android.os.Build.VERSION.SDK_INT >= 33 && checkSelfPermission("android.permission.POST_NOTIFICATIONS") != android.content.pm.PackageManager.PERMISSION_GRANTED) { pendingScanIntent = intent; requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"}, 262); return; } launchScanService(intent); }); } private void launchScanService(Intent intent) { try { if (android.os.Build.VERSION.SDK_INT >= 26) startForegroundService(intent); else startService(intent); } catch (Exception e) { Toast.makeText(this, "Could not start background scan: " + e.getMessage(), Toast.LENGTH_LONG).show(); if (ScanService.ACTION_DISCOVERY.equals(intent.getAction())) callJs("onDiscovery({devices:[],message:'Could not start background discovery.'})"); else callJs("scanDone(0,'Could not start background scan.')"); } } private void restoreScanState() { try { android.content.SharedPreferences prefs = getSharedPreferences(ScanService.PREFS, Context.MODE_PRIVATE); String type = prefs.getString("type", ""); String status = prefs.getString("status", ""); if (type == null || type.isEmpty() || status == null || status.isEmpty()) return; int done = prefs.getInt("done", 0); int total = prefs.getInt("total", 0); int found = prefs.getInt("found", 0); String message = prefs.getString("message", ""); if ("discovery".equals(type)) { String json = prefs.getString("discovery_json", ""); if (json != null && !json.isEmpty()) { callJs("onDiscovery(" + json.replace("</", "<" + (char) 92 + "/") + ")"); } if ("running".equals(status)) { callJs("(function(){var s=document.getElementById('discoveryStatus');if(s)s.textContent='Discovery running in background - found " + found + " device(s) so far...';var bs=document.querySelectorAll('button');for(var i=0;i<bs.length;i++){if(bs[i].textContent.indexOf('Discover')>=0){bs[i].disabled=true;}}})()"); } return; } org.json.JSONArray results = new org.json.JSONArray(prefs.getString("results", "[]")); StringBuilder script = new StringBuilder(); for (int i = 0; i < results.length(); i++) { org.json.JSONObject item = results.optJSONObject(i); if (item == null) continue; script.append("addScanResult('").append(ScanService.jsEscape(item.optString("ip"))).append("','").append(ScanService.jsEscape(item.optString("ports"))).append("','").append(ScanService.jsEscape(item.optString("hostname"))).append("','").append(ScanService.jsEscape(item.optString("mac"))).append("');"); } script.append("updateScanProgress(").append(done).append(",").append(total).append(");"); if ("running".equals(status)) { script.append("(function(){var s=document.getElementById('scanStatus');if(s)s.textContent='Scan running in background - ").append(done).append("/").append(total).append(" checked, found ").append(found).append(" device(s)...';var bs=document.querySelectorAll('button');for(var i=0;i<bs.length;i++){if(bs[i].textContent.indexOf('Start IP Scan')>=0){bs[i].disabled=true;bs[i].textContent='Scanning...';}}})();"); } else { script.append("scanDone(").append(found).append(",'").append(ScanService.jsEscape(message == null ? "" : message)).append("');"); } callJs(script.toString()); } catch (Exception ignored) { } } 
    private void voiceJs(String fn, String arg) {
        callJs("window.AinVVoice&&AinVVoice." + fn + "(" + jsQuote(arg) + ")");
    }
    private void stopVoiceNative() {
        if (voiceTimeout != null) { voiceHandler.removeCallbacks(voiceTimeout); voiceTimeout = null; }
        runOnUiThread(() -> {
            try { if (speechRecognizer != null) { speechRecognizer.stopListening(); speechRecognizer.destroy(); speechRecognizer = null; } } catch (Exception ignored) {}
            voiceJs("onState", "stopped");
        });
    }
    private void startVoiceNative(String lang) {
        runOnUiThread(() -> {
            if (!android.speech.SpeechRecognizer.isRecognitionAvailable(this)) {
                voiceJs("onError", "Voice typing is not available on this phone. Type your command instead.");
                return;
            }
            try {
                if (speechRecognizer != null) { speechRecognizer.destroy(); speechRecognizer = null; }
                speechRecognizer = android.speech.SpeechRecognizer.createSpeechRecognizer(this);
                speechRecognizer.setRecognitionListener(new android.speech.RecognitionListener() {
                    public void onReadyForSpeech(Bundle p) { if (!voiceNoteMode) voiceJs("onState", "listening"); }
                    public void onBeginningOfSpeech() {}
                    public void onRmsChanged(float rms) {}
                    public void onBufferReceived(byte[] b) {}
                    public void onEndOfSpeech() {}
                    public void onError(int error) {
                        if (voiceTimeout != null) { voiceHandler.removeCallbacks(voiceTimeout); voiceTimeout = null; }
                        boolean langErr = error == android.speech.SpeechRecognizer.ERROR_LANGUAGE_NOT_SUPPORTED
                            || error == android.speech.SpeechRecognizer.ERROR_LANGUAGE_UNAVAILABLE
                            || error == android.speech.SpeechRecognizer.ERROR_NO_MATCH;
                        if (voiceNoteMode) {
                            if (langErr && !voiceTriedEnglish && "ur-PK".equals(lang) && !voiceNoteDeliverPending) {
                                voiceTriedEnglish = true;
                                startVoiceNative("en-US");
                            }
                            return;
                        }
                        if (langErr && !voiceTriedEnglish && "ur-PK".equals(lang)) {
                            voiceTriedEnglish = true;
                            startVoiceNative("en-US");
                            return;
                        }
                        String msg;
                        if (error == android.speech.SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS)
                            msg = "Mic permission is off. Allow the mic for AinV Solution in Settings, or type instead.";
                        else if (error == android.speech.SpeechRecognizer.ERROR_SPEECH_TIMEOUT || error == android.speech.SpeechRecognizer.ERROR_NO_MATCH)
                            msg = "I could not understand that. Try again or type instead.";
                        else if (error == android.speech.SpeechRecognizer.ERROR_NETWORK || error == android.speech.SpeechRecognizer.ERROR_NETWORK_TIMEOUT)
                            msg = "Voice needs internet. Check your internet or type instead.";
                        else msg = "I could not understand that. Try again or type instead.";
                        voiceJs("onError", msg);
                    }
                    public void onResults(Bundle results) {
                        if (voiceTimeout != null) { voiceHandler.removeCallbacks(voiceTimeout); voiceTimeout = null; }
                        java.util.ArrayList<String> list = results.getStringArrayList(android.speech.SpeechRecognizer.RESULTS_RECOGNITION);
                        String txt = (list != null && !list.isEmpty()) ? list.get(0) : "";
                        if (voiceNoteMode) {
                            if (txt != null && !txt.trim().isEmpty()) voiceNoteTranscript = txt.trim();
                            if (voiceNoteDeliverPending) {
                                double secs = Math.max(0.5, (System.currentTimeMillis() - voiceNoteStartedAt) / 1000.0);
                                deliverVoiceNote(secs);
                            }
                            return;
                        }
                        if (txt == null || txt.trim().isEmpty()) voiceJs("onError", "I could not understand that. Try again or type instead.");
                        else voiceJs("onFinal", txt.trim());
                    }
                    public void onPartialResults(Bundle partial) {
                        java.util.ArrayList<String> list = partial.getStringArrayList(android.speech.SpeechRecognizer.RESULTS_RECOGNITION);
                        if (list != null && !list.isEmpty() && list.get(0) != null) {
                            if (voiceNoteMode) voiceNoteTranscript = list.get(0);
                            else voiceJs("onPartial", list.get(0));
                        }
                    }
                    public void onEvent(int type, Bundle p) {}
                });
                Intent intent = new Intent(android.speech.RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
                intent.putExtra(android.speech.RecognizerIntent.EXTRA_LANGUAGE_MODEL, android.speech.RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
                intent.putExtra(android.speech.RecognizerIntent.EXTRA_LANGUAGE, lang);
                intent.putExtra(android.speech.RecognizerIntent.EXTRA_LANGUAGE_PREFERENCE, lang);
                intent.putExtra(android.speech.RecognizerIntent.EXTRA_PARTIAL_RESULTS, true);
                intent.putExtra(android.speech.RecognizerIntent.EXTRA_MAX_RESULTS, 1);
                if (!voiceNoteMode) voiceJs("onState", "listening");
                speechRecognizer.startListening(intent);
                if (voiceTimeout != null) voiceHandler.removeCallbacks(voiceTimeout);
                voiceTimeout = () -> { if (voiceNoteMode) stopVoiceNoteNative(); else stopVoiceNative(); };
                voiceHandler.postDelayed(voiceTimeout, voiceNoteMode ? 60000 : 15000);
            } catch (Exception e) {
                voiceJs("onError", "The mic did not start. Type your command instead.");
            }
        });
    }
    private void liveMicJsError(String code, String detail) {
        callJs("window.AinVLiveMic&&AinVLiveMic.onError(" + jsQuote(code) + "," + jsQuote(detail == null ? "" : detail) + ")");
    }
    private void requestLiveMic() {
        if (checkSelfPermission("android.permission.RECORD_AUDIO") != android.content.pm.PackageManager.PERMISSION_GRANTED) {
            pendingLiveMic = true;
            requestPermissions(new String[]{"android.permission.RECORD_AUDIO"}, REQUEST_RECORD_AUDIO);
        } else startLiveMicNative();
    }
    private void startLiveMicNative() {
        stopLiveMicNative();
        final int sampleRate = 16000;
        int minBuf = android.media.AudioRecord.getMinBufferSize(sampleRate,
            android.media.AudioFormat.CHANNEL_IN_MONO, android.media.AudioFormat.ENCODING_PCM_16BIT);
        if (minBuf <= 0) { liveMicJsError("NO_MIC", "AudioRecord buffer not available"); return; }
        final int bufSize = Math.max(minBuf, 6400);
        android.media.AudioRecord rec;
        try {
            rec = new android.media.AudioRecord(
                android.media.MediaRecorder.AudioSource.VOICE_COMMUNICATION,
                sampleRate, android.media.AudioFormat.CHANNEL_IN_MONO,
                android.media.AudioFormat.ENCODING_PCM_16BIT, bufSize);
        } catch (Exception e) { liveMicJsError("MIC_BUSY", String.valueOf(e.getMessage())); return; }
        if (rec.getState() != android.media.AudioRecord.STATE_INITIALIZED) {
            try { rec.release(); } catch (Exception ignored) {}
            liveMicJsError("MIC_BUSY", "the mic did not initialize; another app may be using it");
            return;
        }
        liveMicRecord = rec;
        liveMicRunning = true;
        liveMicThread = new Thread(() -> {
            byte[] chunk = new byte[3200]; // 100ms of 16kHz mono PCM16
            try {
                rec.startRecording();
                if (rec.getRecordingState() != android.media.AudioRecord.RECORDSTATE_RECORDING) {
                    liveMicJsError("MIC_BUSY", "mic recording did not start");
                    return;
                }
                callJs("window.AinVLiveMic&&AinVLiveMic.onStarted()");
                while (liveMicRunning) {
                    int n = rec.read(chunk, 0, chunk.length);
                    if (n > 0) {
                        String b64 = android.util.Base64.encodeToString(chunk, 0, n, android.util.Base64.NO_WRAP);
                        callJs("window.AinVLiveMic&&AinVLiveMic.onChunk('" + b64 + "')");
                    } else if (n < 0) {
                        if (liveMicRunning) liveMicJsError("MIC_ERROR", "AudioRecord read error " + n);
                        break;
                    }
                }
            } catch (Exception e) {
                if (liveMicRunning) liveMicJsError("MIC_ERROR", String.valueOf(e.getMessage()));
            } finally {
                try { rec.stop(); } catch (Exception ignored) {}
                try { rec.release(); } catch (Exception ignored) {}
                if (liveMicRecord == rec) liveMicRecord = null;
            }
        }, "ainv-live-mic");
        liveMicThread.start();
    }
    private void stopLiveMicNative() {
        liveMicRunning = false;
        android.media.AudioRecord rec = liveMicRecord;
        if (rec != null) { try { rec.stop(); } catch (Exception ignored) {} }
    }
    private void requestVoice() {
        voiceTriedEnglish = false;
        if (checkSelfPermission("android.permission.RECORD_AUDIO") != android.content.pm.PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{"android.permission.RECORD_AUDIO"}, REQUEST_RECORD_AUDIO);
        } else startVoiceNative("ur-PK");
    }
    private void requestVoiceNote() {
        voiceTriedEnglish = false;
        if (checkSelfPermission("android.permission.RECORD_AUDIO") != android.content.pm.PackageManager.PERMISSION_GRANTED) {
            pendingVoiceNote = true;
            requestPermissions(new String[]{"android.permission.RECORD_AUDIO"}, REQUEST_RECORD_AUDIO);
        } else startVoiceNoteNative();
    }
    private boolean pendingVoiceNote;
    private void startVoiceNoteNative() {
        runOnUiThread(() -> {
            try {
                voiceNoteMode = true;
                voiceNoteTranscript = "";
                voiceNoteDeliverPending = false;
                voiceNoteFile = new java.io.File(getCacheDir(), "ainv_voice_note.m4a");
                if (voiceRecorder != null) { try { voiceRecorder.release(); } catch (Exception ignored) {} }
                voiceRecorder = new android.media.MediaRecorder();
                voiceRecorder.setAudioSource(android.media.MediaRecorder.AudioSource.MIC);
                voiceRecorder.setOutputFormat(android.media.MediaRecorder.OutputFormat.MPEG_4);
                voiceRecorder.setAudioEncoder(android.media.MediaRecorder.AudioEncoder.AAC);
                voiceRecorder.setAudioEncodingBitRate(64000);
                voiceRecorder.setAudioSamplingRate(44100);
                voiceRecorder.setOutputFile(voiceNoteFile.getAbsolutePath());
                voiceRecorder.prepare();
                voiceRecorder.start();
                voiceNoteStartedAt = System.currentTimeMillis();
                callJs("window.AinVVoice&&AinVVoice.onState('recording')");
                startVoiceNative("ur-PK");
            } catch (Exception e) {
                voiceNoteMode = false;
                voiceJs("onError", "Voice note recording did not start. Type your command instead.");
            }
        });
    }
    private void stopVoiceNoteNative() {
        runOnUiThread(() -> {
            if (!voiceNoteMode) return;
            voiceNoteDeliverPending = true;
            final double seconds = Math.max(0.5, (System.currentTimeMillis() - voiceNoteStartedAt) / 1000.0);
            try { if (voiceRecorder != null) { voiceRecorder.stop(); voiceRecorder.release(); voiceRecorder = null; } } catch (Exception ignored) {}
            try { if (speechRecognizer != null) speechRecognizer.stopListening(); } catch (Exception ignored) {}
            // Transcript ka thoda intezaar, phir audio + transcript JS ko do.
            voiceHandler.postDelayed(() -> deliverVoiceNote(seconds), 1400);
        });
    }
    private void deliverVoiceNote(double seconds) {
        if (!voiceNoteDeliverPending) return;
        voiceNoteDeliverPending = false;
        voiceNoteMode = false;
        String b64 = "";
        try {
            if (voiceNoteFile != null && voiceNoteFile.exists()) {
                byte[] bytes = java.nio.file.Files.readAllBytes(voiceNoteFile.toPath());
                b64 = android.util.Base64.encodeToString(bytes, android.util.Base64.NO_WRAP);
            }
        } catch (Exception ignored) {}
        final String audio = b64;
        final String txt = voiceNoteTranscript == null ? "" : voiceNoteTranscript.trim();
        callJs("window.AinVVoice&&AinVVoice.onVoiceNote(" + jsQuote(audio) + "," + seconds + "," + jsQuote(txt) + ")");
    }
    private void speakTextNative(final String text, final String lang) {
        runOnUiThread(() -> {
            try {
                if (tts == null) {
                    pendingSpeakText = text; pendingSpeakLang = lang;
                    tts = new android.speech.tts.TextToSpeech(this, status -> {
                        ttsReady = status == android.speech.tts.TextToSpeech.SUCCESS;
                        if (ttsReady && pendingSpeakText != null) {
                            String t = pendingSpeakText, l = pendingSpeakLang;
                            pendingSpeakText = null;
                            speakTextNative(t, l);
                        }
                    });
                    return;
                }
                if (!ttsReady) { pendingSpeakText = text; pendingSpeakLang = lang; return; }
                java.util.Locale loc = "ur-PK".equals(lang) ? new java.util.Locale("ur", "PK") : java.util.Locale.US;
                int r = tts.setLanguage(loc);
                if ((r == android.speech.tts.TextToSpeech.LANG_MISSING_DATA || r == android.speech.tts.TextToSpeech.LANG_NOT_SUPPORTED)
                        && "ur-PK".equals(lang)) {
                    // Urdu voice nahi hai: Hindi/English accent mein Urdu nahi bolna.
                    runOnUiThread(() -> web.evaluateJavascript(
                        "window.AinVAiVoiceUnavailable&&window.AinVAiVoiceUnavailable()", null));
                    return;
                }
                tts.speak(text, android.speech.tts.TextToSpeech.QUEUE_FLUSH, null, "ainv_reply");
            } catch (Exception ignored) {}
        });
    }
    private void stopSpeakNative() {
        runOnUiThread(() -> { pendingSpeakText = null; pendingSpeakLang = null; try { if (tts != null) tts.stop(); } catch (Exception ignored) {} });
    }
    private void evalJs(String script) {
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
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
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
    }

    private void saveTextFileNative(final String filename, final String content) {
        runOnUiThread(() -> {
            pendingSaveContent = content;
            Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT);
            intent.addCategory(Intent.CATEGORY_OPENABLE);
            intent.setType("application/octet-stream");
            intent.putExtra(Intent.EXTRA_TITLE,
                    (filename == null || filename.trim().isEmpty()) ? "AinV-Solution-sites.netvora" : filename.trim());
            try {
                startActivityForResult(intent, REQUEST_SAVE_FILE);
            } catch (Exception e) {
                pendingSaveContent = null;
                toast("Could not open the save location");
            }
        });
    }

    private void copyTextNative(final String text) {
        runOnUiThread(() -> {
            try {
                ClipboardManager clipboard = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
                if (clipboard != null) clipboard.setPrimaryClip(ClipData.newPlainText("AinV Solution", text == null ? "" : text));
            } catch (Exception ignored) {}
        });
    }

    @Override public void onBackPressed() {
        if (web == null) { super.onBackPressed(); return; }
        web.evaluateJavascript("(window.handleBack ? window.handleBack() : 'exit')", value -> {
            if (value == null || value.contains("exit")) finish();
        });
    }

    @Override protected void onDestroy() { ScanService.setListener(null); ScanService.setUiForeground(false);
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

    private long installedVersionCode() {
        try {
            PackageInfo info = getPackageManager().getPackageInfo(getPackageName(), 0);
            if (android.os.Build.VERSION.SDK_INT >= 28) return info.getLongVersionCode();
            return info.versionCode;
        } catch (Exception ignored) {}
        return CURRENT_VERSION_CODE;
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

    private static long jsonLongValue(String json, String key) {
        String needle = "\"" + key + "\"";
        int start = json.indexOf(needle);
        if (start < 0) return 0;
        int colon = json.indexOf(':', start + needle.length());
        if (colon < 0) return 0;
        int i = colon + 1;
        while (i < json.length() && (json.charAt(i) == ' ' || json.charAt(i) == '\t')) i++;
        int j = i;
        while (j < json.length() && Character.isDigit(json.charAt(j))) j++;
        if (j == i) return 0;
        try { return Long.parseLong(json.substring(i, j)); } catch (Exception e) { return 0; }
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
                long latestCode = jsonLongValue(body.toString(), "version_code");
                boolean available = latestCode > 0
                        ? latestCode > installedVersionCode()
                        : (!latest.isEmpty() && compareVersion(latest, installedVersion()) > 0);
                callJs("onUpdateResult('" + jsEscape(latest) + "','" + jsEscape(apk) + "','" + jsEscape(notes) + "'," + available + ")");
            } catch (Exception e) {
                callJs("onUpdateError('Could not check for updates. Check your internet connection.')");
            } finally {
                if (connection != null) connection.disconnect();
            }
        }).start();
    }

    private boolean canInstallPackages() {
        return android.os.Build.VERSION.SDK_INT < 26 || getPackageManager().canRequestPackageInstalls();
    }

    private void launchInstaller(java.io.File apk) {
        try {
            Uri uri = Uri.parse("content://com.netvora.app.fileprovider/updates/AinV-Solution.apk");
            Intent intent = new Intent(Intent.ACTION_VIEW);
            intent.setDataAndType(uri, "application/vnd.android.package-archive");
            intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK);
            grantUriPermission("com.android.packageinstaller", uri, Intent.FLAG_GRANT_READ_URI_PERMISSION);
            startActivity(intent);
            callJs("onUpdateProgress(100,'The installer has opened. If Android asks, tap Install.')");
        } catch (Exception e) {
            toast("The installer did not open: " + e.getMessage());
            callJs("onUpdateError('The installer did not open. Tap Download Update again.')");
        }
    }

    private void installDownloadedApk(java.io.File apk) {
        if (!canInstallPackages()) {
            pendingInstallApk = apk;
            callJs("onUpdateProgress(100,'Download complete. Android needs permission the first time: allow AinV Solution in the Settings screen that opens, then come back - the installer will open by itself.')");
            toast("Allow install permission for AinV Solution in Settings");
            try {
                Intent intent = new Intent(android.provider.Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                        Uri.parse("package:" + getPackageName()));
                startActivity(intent);
            } catch (Exception e) {
                try { startActivity(new Intent(android.provider.Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES)); }
                catch (Exception ignored) {}
            }
            return;
        }
        launchInstaller(apk);
    }

    private void downloadApk(String url) {
        final String target = (url == null || url.trim().isEmpty()) ? APK_URL : url.trim();
        callJs("onUpdateProgress(0,'Downloading the update inside the app...')");
        new Thread(() -> {
            HttpURLConnection connection = null;
            try {
                connection = (HttpURLConnection) new URL(target).openConnection();
                connection.setConnectTimeout(15000);
                connection.setReadTimeout(30000);
                connection.setInstanceFollowRedirects(true);
                int code = connection.getResponseCode();
                if (code < 200 || code >= 300) throw new java.io.IOException("HTTP " + code);
                long total = connection.getContentLengthLong();
                java.io.File dir = new java.io.File(getCacheDir(), "updates");
                if (!dir.exists()) dir.mkdirs();
                java.io.File out = new java.io.File(dir, "AinV-Solution.apk");
                java.io.File tmp = new java.io.File(dir, "AinV-Solution.apk.part");
                long done = 0; int lastPct = -1;
                try (java.io.InputStream in = connection.getInputStream();
                     java.io.FileOutputStream fos = new java.io.FileOutputStream(tmp)) {
                    byte[] buf = new byte[65536]; int n;
                    while ((n = in.read(buf)) > 0) {
                        fos.write(buf, 0, n); done += n;
                        int pct = total > 0 ? (int) (done * 100 / total) : -1;
                        if (pct != lastPct) {
                            lastPct = pct;
                            callJs("onUpdateProgress(" + Math.max(pct, 0) + ",'Downloading update: " + Math.max(pct, 0) + "%')");
                        }
                    }
                }
                if (done < 100000) throw new java.io.IOException("incomplete download (" + done + " bytes)");
                if (out.exists()) out.delete();
                if (!tmp.renameTo(out)) throw new java.io.IOException("the file could not be saved");
                runOnUiThread(() -> installDownloadedApk(out));
            } catch (Exception e) {
                callJs("onUpdateError('Update download failed: " + jsEscape(String.valueOf(e.getMessage())) + "')");
            } finally {
                if (connection != null) connection.disconnect();
            }
        }).start();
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

    private void scanRange(String start, String end, int timeoutMs) {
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
        try { String[] p = ip.trim().split("\\."); if (p.length != 4) return -1;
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
                String[] p = line.trim().split("\\s+");
                if (p.length >= 4 && p[3].contains(":") && !p[3].equals("00:00:00:00:00:00")) map.put(p[0], p[3]);
            }
        } catch (Exception ignored) {}
        return map;
    }

    private String macForIp(String ip){try{BufferedReader br=new BufferedReader(new InputStreamReader(new java.io.FileInputStream("/proc/net/arp")));String line;while((line=br.readLine())!=null){String[] p=line.trim().split(" +");if(p.length>=4&&p[0].equals(ip)&&p[3].contains(":")&&!p[3].equals("00:00:00:00:00:00")){br.close();return p[3].toUpperCase();}}br.close();}catch(Exception e){}return "";}private String md5(String s){try{java.security.MessageDigest md=java.security.MessageDigest.getInstance("MD5");byte[] d=md.digest(s.getBytes("UTF-8"));StringBuilder sb=new StringBuilder();for(byte b:d)sb.append(String.format("%02x",b));return sb.toString();}catch(Exception e){return "";}}private String headerParam(String h,String name){if(h==null)return "";String k=name+"=\"";int i=h.indexOf(k);if(i>=0){int s=i+k.length();int e=h.indexOf('\"',s);if(e>s)return h.substring(s,e);}k=name+"=";i=h.indexOf(k);if(i>=0){int s=i+k.length();int e=h.indexOf(',',s);if(e<0)e=h.length();return h.substring(s,e).trim();}return "";}private String authHeader;private String[] httpGetAuth(String url,String user,String pass){int code=0;String body="";try{for(int attempt=0;attempt<2;attempt++){HttpURLConnection c=(HttpURLConnection)new URL(url).openConnection();c.setConnectTimeout(6000);c.setReadTimeout(6000);if(attempt==1&&authHeader!=null)c.setRequestProperty("Authorization",authHeader);code=c.getResponseCode();java.io.InputStream in=code>=400?c.getErrorStream():c.getInputStream();StringBuilder sb=new StringBuilder();if(in!=null){BufferedReader br=new BufferedReader(new InputStreamReader(in,"UTF-8"));String l;while((l=br.readLine())!=null)sb.append(l).append((char)10);br.close();}body=sb.toString();if(code==401&&attempt==0){String wa=c.getHeaderField("WWW-Authenticate");if(wa==null||wa.toLowerCase().contains("basic")){authHeader="Basic "+android.util.Base64.encodeToString((user+":"+pass).getBytes("UTF-8"),android.util.Base64.NO_WRAP);}else{String realm=headerParam(wa,"realm");String nonce=headerParam(wa,"nonce");String qop=headerParam(wa,"qop");String opaque=headerParam(wa,"opaque");String uri=new URL(url).getPath();String q=new URL(url).getQuery();if(q!=null)uri=uri+"?"+q;String ha1=md5(user+":"+realm+":"+pass);String ha2=md5("GET:"+uri);String nc="00000001";String cnonce=md5(String.valueOf(System.currentTimeMillis())).substring(0,8);String resp;StringBuilder ah=new StringBuilder();ah.append("Digest username=\"").append(user).append("\", realm=\"").append(realm).append("\", nonce=\"").append(nonce).append("\", uri=\"").append(uri).append("\"");if(qop.length()>0){String qv=qop.contains("auth")?"auth":qop;resp=md5(ha1+":"+nonce+":"+nc+":"+cnonce+":"+qv+":"+ha2);ah.append(", qop=").append(qv).append(", nc=").append(nc).append(", cnonce=\"").append(cnonce).append("\"");}else{resp=md5(ha1+":"+nonce+":"+ha2);}ah.append(", response=\"").append(resp).append("\"");if(opaque.length()>0)ah.append(", opaque=\"").append(opaque).append("\"");authHeader=ah.toString();}continue;}break;}}catch(Exception e){body=String.valueOf(e.getMessage());}return new String[]{String.valueOf(code),body};}private String xmlTag(String xml,String tag){String a="<"+tag+">";String b="</"+tag+">";int i=xml.indexOf(a);if(i<0)return "";int s=i+a.length();int e=xml.indexOf(b,s);if(e<0)return "";return xml.substring(s,e).trim().replace("&amp;","&").replace("&lt;","<").replace("&gt;",">").replace("&quot;","\"");}private void collectUnv(Object o,org.json.JSONArray cams){try{if(o instanceof org.json.JSONObject){org.json.JSONObject j=(org.json.JSONObject)o;String ip=j.optString("IPAddress",j.optString("ipAddress",j.optString("IP","")));if(ip.length()>0){org.json.JSONObject c=new org.json.JSONObject();c.put("channel",cams.length()+1);c.put("ip",ip);c.put("port",80);c.put("username",j.optString("UserName",j.optString("username",j.optString("User","admin"))));c.put("password","");c.put("exposed",false);cams.put(c);}java.util.Iterator<String> it=j.keys();while(it.hasNext())collectUnv(j.get(it.next()),cams);}else if(o instanceof org.json.JSONArray){org.json.JSONArray a=(org.json.JSONArray)o;for(int i=0;i<a.length();i++)collectUnv(a.get(i),cams);}}catch(Exception e){}}private void fetchNvrCamerasNative(final String brand,final String ip,final String port,final String user,final String pass){new Thread(new Runnable(){public void run(){org.json.JSONObject result=new org.json.JSONObject();org.json.JSONArray cams=new org.json.JSONArray();String msg="";try{String base="http://"+ip+":"+port;authHeader=null;if("Hikvision".equals(brand)){String[] r=httpGetAuth(base+"/ISAPI/ContentMgmt/InputProxy/channels",user,pass);if("200".equals(r[0])){String[] blocks=r[1].split("<InputProxyChannel");for(String b:blocks){String cip=xmlTag(b,"ipAddress");if(cip.length()==0)continue;org.json.JSONObject c=new org.json.JSONObject();c.put("channel",xmlTag(b,"id"));c.put("ip",cip);String mp=xmlTag(b,"managePortNo");try{c.put("port",mp.length()>0?Integer.parseInt(mp):80);}catch(Exception e){c.put("port",80);}c.put("username",xmlTag(b,"userName"));String pw=xmlTag(b,"password");c.put("password",pw);c.put("exposed",pw.length()>0);cams.put(c);}msg=cams.length()>0?"Cameras returned by Hikvision ISAPI. Password shown only where the NVR returned it in plaintext.":"Logged in, but no IP camera channels were returned by ISAPI.";}else if("401".equals(r[0]))msg="Login failed. Check NVR username/password and HTTP port.";else msg="Hikvision ISAPI request failed (HTTP "+r[0]+"). Check IP, HTTP port and that ISAPI is enabled.";}else if("Dahua".equals(brand)){String[] r=httpGetAuth(base+"/cgi-bin/configManager.cgi?action=getConfig&name=RemoteDevice",user,pass);if("200".equals(r[0])){java.util.TreeMap<Integer,org.json.JSONObject> map=new java.util.TreeMap<Integer,org.json.JSONObject>();for(String line:r[1].split(String.valueOf((char)10))){int lb=line.indexOf('[');int rb=line.indexOf(']');int eq=line.indexOf('=');if(lb<0||rb<0||eq<0||!line.contains("RemoteDevice"))continue;try{int idx=Integer.parseInt(line.substring(lb+1,rb));String field=line.substring(rb+2,eq);String val=line.substring(eq+1).trim();org.json.JSONObject c=map.get(idx);if(c==null){c=new org.json.JSONObject();c.put("channel",idx+1);c.put("ip","");c.put("port",80);c.put("username","");c.put("password","");c.put("exposed",false);map.put(idx,c);}if(field.equals("Address"))c.put("ip",val);else if(field.equals("UserName"))c.put("username",val);else if(field.equals("Port")){try{c.put("port",Integer.parseInt(val));}catch(Exception e){}}}catch(Exception e){}}for(org.json.JSONObject c:map.values())if(c.optString("ip").length()>0)cams.put(c);msg=cams.length()>0?"Cameras listed from Dahua config. Password not exposed by this NVR.":"Logged in, but no remote cameras were returned. Password not exposed by this NVR.";}else if("401".equals(r[0]))msg="Login failed. Check NVR username/password and HTTP port.";else msg="Dahua API request failed (HTTP "+r[0]+"). Password not exposed by this NVR.";}else if("UNV".equals(brand)){String[] r=httpGetAuth(base+"/LAPI/V1.0/Channel/IPCameraInfo",user,pass);if("200".equals(r[0])){try{collectUnv(new org.json.JSONObject(r[1]),cams);}catch(Exception e){}msg=cams.length()>0?"Cameras listed from UNV LAPI. Password not exposed by this NVR.":"UNV did not return a camera list here. Password not exposed by this NVR. Use EZTools/official export for channel details.";}else if("401".equals(r[0]))msg="Login failed. Check NVR username/password and HTTP port.";else msg="UNV LAPI request failed (HTTP "+r[0]+"). Password not exposed by this NVR.";}else{msg="Other brand: no official API is implemented in this build. Use the manufacturer tool/export. Password not exposed by this NVR.";}result.put("message",msg);result.put("cameras",cams);}catch(Exception e){try{result.put("message","Could not connect to the NVR. Check IP, port, network and admin login.");result.put("cameras",cams);}catch(Exception e2){}}callJs("onNvrCameras("+result.toString().replace("</","<"+(char)92+"/")+")");}}).start();}private void testCameraLoginNative(final String brand,final String ip,final String port,final String user,final String pass,final int index){new Thread(new Runnable(){public void run(){String path="/";if("Hikvision".equals(brand))path="/ISAPI/System/deviceInfo";else if("Dahua".equals(brand))path="/cgi-bin/magicBox.cgi?action=getSystemInfo";else if("UNV".equals(brand))path="/LAPI/V1.0/System/DeviceInfo";authHeader=null;String[] r=httpGetAuth("http://"+ip+":"+port+path,user,pass);boolean ok="200".equals(r[0]);String msg=ok?"camera accepted the login (HTTP 200).":"HTTP "+r[0]+" from camera.";callJs("onCameraTest("+index+","+ok+",'"+jsEscape(msg)+"')");}}).start();}private void discoverDevicesNative(){new Thread(new Runnable(){public void run(){org.json.JSONObject result=new org.json.JSONObject();org.json.JSONArray devices=new org.json.JSONArray();java.util.HashSet<String> seen=new java.util.HashSet<String>();android.net.wifi.WifiManager.MulticastLock lock=null;try{try{android.net.wifi.WifiManager wm=(android.net.wifi.WifiManager)getApplicationContext().getSystemService(WIFI_SERVICE);lock=wm.createMulticastLock("netvora-discovery");lock.setReferenceCounted(false);lock.acquire();}catch(Exception e){}String uuid=java.util.UUID.randomUUID().toString();String sadp="<?xml version=\"1.0\" encoding=\"utf-8\"?><Probe><Uuid>"+uuid+"</Uuid><Types>inquiry</Types></Probe>";probeUdp(37020,sadp,"SADP",devices,seen);String onvif="<s:Envelope xmlns:s=\"http://www.w3.org/2003/05/soap-envelope\" xmlns:a=\"http://schemas.xmlsoap.org/ws/2004/08/addressing\" xmlns:d=\"http://schemas.xmlsoap.org/ws/2005/04/discovery\" xmlns:dn=\"http://www.onvif.org/ver10/network/wsdl\"><s:Header><a:Action>http://schemas.xmlsoap.org/ws/2005/04/discovery/Probe</a:Action><a:MessageID>urn:uuid:"+uuid+"</a:MessageID><a:To>urn:schemas-xmlsoap-org:ws:2005:04:discovery</a:To></s:Header><s:Body><d:Probe><d:Types>dn:NetworkVideoTransmitter</d:Types></d:Probe></s:Body></s:Envelope>";probeUdp(3702,onvif,"ONVIF",devices,seen);result.put("devices",devices);result.put("message",devices.length()>0?"Found "+devices.length()+" device(s) by SADP/ONVIF discovery.":"No SADP/ONVIF devices responded. Check same Wi-Fi/LAN, multicast and that devices are powered.");}catch(Exception e){try{result.put("devices",devices);result.put("message","Discovery failed on this network. Try the IP Scanner range scan.");}catch(Exception e2){}}try{if(lock!=null&&lock.isHeld())lock.release();}catch(Exception e){}callJs("onDiscovery("+result.toString()+")");}}).start();}private void probeUdp(int port,String payload,String source,org.json.JSONArray devices,java.util.HashSet<String> seen){java.net.MulticastSocket socket=null;try{socket=new java.net.MulticastSocket();socket.setSoTimeout(400);byte[] data=payload.getBytes("UTF-8");java.net.InetAddress group=java.net.InetAddress.getByName("239.255.255.250");socket.send(new java.net.DatagramPacket(data,data.length,group,port));long end=System.currentTimeMillis()+3000;byte[] buf=new byte[8192];while(System.currentTimeMillis()<end){try{java.net.DatagramPacket p=new java.net.DatagramPacket(buf,buf.length);socket.receive(p);String body=new String(p.getData(),0,p.getLength(),"UTF-8");String from=p.getAddress().getHostAddress();org.json.JSONObject d=new org.json.JSONObject();d.put("source",source);if("SADP".equals(source)){String ip=xmlTag(body,"IPv4Address");if(ip.length()==0)ip=xmlTag(body,"IPAddress");if(ip.length()==0)ip=from;d.put("ip",ip);String model=xmlTag(body,"DeviceType");if(model.length()==0)model=xmlTag(body,"Model");d.put("model",model);String sn=xmlTag(body,"DeviceSN");if(sn.length()==0)sn=xmlTag(body,"SerialNumber");d.put("serial",sn);d.put("mac",xmlTag(body,"MAC"));String fw=xmlTag(body,"SoftwareVersion");if(fw.length()==0)fw=xmlTag(body,"FirmwareVersion");d.put("firmware",fw);String act=xmlTag(body,"Activated");if(act.length()==0)act=xmlTag(body,"Activation");d.put("activation",act);}else{String x=xmlTag(body,"XAddrs");String ip=from;int hi=x.indexOf("http://");if(hi>=0){String rest=x.substring(hi+7);int slash=rest.indexOf('/');int space=rest.indexOf(' ');int cut=slash<0?space:(space<0?slash:Math.min(slash,space));String host=cut>0?rest.substring(0,cut):rest;int colon=host.indexOf(':');ip=colon>0?host.substring(0,colon):host;}d.put("ip",ip);String scopes=xmlTag(body,"Scopes");String model="";for(String sc:scopes.split(" ")){if(sc.contains("/hardware/"))model=sc.substring(sc.lastIndexOf('/')+1).replace("%20"," ");if(sc.contains("/name/")&&model.length()==0)model=sc.substring(sc.lastIndexOf('/')+1).replace("%20"," ");}d.put("model",model);d.put("serial","");d.put("mac","");d.put("firmware","");d.put("activation","");}String key=source+"|"+d.optString("ip")+"|"+d.optString("serial")+"|"+d.optString("mac");if(!seen.contains(key)){seen.add(key);devices.put(d);}}catch(java.net.SocketTimeoutException e){}}}catch(Exception e){}try{if(socket!=null)socket.close();}catch(Exception e){}}
    /* Collect Data from NVR (v1.5.12.51). Password used only for these
       requests: never saved, never logged, never returned to JS.
       Camera passwords an NVR might return are not copied out. */
    private String[] httpAuth(String method,String url,String user,String pass,String body){
        int code=0;String resp="";
        try{
            for(int attempt=0;attempt<2;attempt++){
                HttpURLConnection c=(HttpURLConnection)new URL(url).openConnection();
                c.setConnectTimeout(6000);c.setReadTimeout(10000);c.setRequestMethod(method);
                if(attempt==1&&authHeader!=null)c.setRequestProperty("Authorization",authHeader);
                if(body!=null){
                    c.setDoOutput(true);
                    c.setRequestProperty("Content-Type","application/xml");
                    java.io.OutputStream os=c.getOutputStream();
                    os.write(body.getBytes("UTF-8"));os.close();
                }
                code=c.getResponseCode();
                java.io.InputStream in=code>=400?c.getErrorStream():c.getInputStream();
                StringBuilder sb=new StringBuilder();
                if(in!=null){
                    BufferedReader br=new BufferedReader(new InputStreamReader(in,"UTF-8"));
                    String l;while((l=br.readLine())!=null)sb.append(l).append((char)10);
                    br.close();
                }
                resp=sb.toString();
                if(code==401&&attempt==0){
                    String wa=c.getHeaderField("WWW-Authenticate");
                    if(wa==null||wa.toLowerCase().contains("basic")){
                        authHeader="Basic "+android.util.Base64.encodeToString((user+":"+pass).getBytes("UTF-8"),android.util.Base64.NO_WRAP);
                    }else{
                        String realm=headerParam(wa,"realm"),nonce=headerParam(wa,"nonce");
                        String qop=headerParam(wa,"qop"),opaque=headerParam(wa,"opaque");
                        String uri=new URL(url).getPath();String q=new URL(url).getQuery();
                        if(q!=null)uri=uri+"?"+q;
                        String ha1=md5(user+":"+realm+":"+pass),ha2=md5(method+":"+uri);
                        String nc="00000001",cnonce=md5(String.valueOf(System.currentTimeMillis())).substring(0,8);
                        String response=qop.length()>0?md5(ha1+":"+nonce+":"+nc+":"+cnonce+":"+qop+":"+ha2)
                                                       :md5(ha1+":"+nonce+":"+ha2);
                        StringBuilder ah=new StringBuilder();
                        ah.append("Digest username=\"").append(user).append("\", realm=\"").append(realm)
                          .append("\", nonce=\"").append(nonce).append("\", uri=\"").append(uri).append("\"");
                        if(qop.length()>0)ah.append(", qop=").append(qop).append(", nc=").append(nc)
                                             .append(", cnonce=\"").append(cnonce).append("\"");
                        ah.append(", response=\"").append(response).append("\"");
                        if(opaque.length()>0)ah.append(", opaque=\"").append(opaque).append("\"");
                        authHeader=ah.toString();
                    }
                    continue;
                }
                break;
            }
        }catch(Exception e){resp=String.valueOf(e.getMessage());}
        return new String[]{String.valueOf(code),resp};
    }
    private java.util.List<String> xmlBlocks(String xml,String tag){
        java.util.List<String> out=new java.util.ArrayList<>();
        if(xml==null)return out;
        java.util.regex.Matcher m=java.util.regex.Pattern
            .compile("<"+tag+"\\b[^>]*>(.*?)</"+tag+">",java.util.regex.Pattern.DOTALL|java.util.regex.Pattern.CASE_INSENSITIVE)
            .matcher(xml);
        while(m.find())out.add(m.group(1));
        return out;
    }
    private double numOr0(String v){try{return Double.parseDouble(v.trim());}catch(Exception e){return 0;}}
    private String hddHealth(String status){
        String s=status==null?"":status.trim().toLowerCase();
        if(s.equals("ok")||s.equals("normal")||s.equals("healthy")||s.equals("good")||s.equals("online"))return "Healthy";
        if(s.equals("error")||s.equals("abnormal")||s.equals("bad")||s.equals("failed")||s.equals("fault")||s.equals("offline")||s.equals("unformatted"))return "Problem ("+status+")";
        return status==null||status.length()==0?"Unknown":status;
    }

    /* MQB 4 (2026-12-21): InputProxy channels have no serial/model.
       Merge SADP discovery by IP, then ask each remaining camera
       /ISAPI/System/deviceInfo (channel login if the NVR gave one,
       else NVR admin). Passwords are removed before returning. */
    private void enrichChannelsNative(org.json.JSONArray channels,String brand,String user,String pass){
        try{
            boolean missing=false;
            for(int i=0;i<channels.length();i++){org.json.JSONObject c=channels.getJSONObject(i);
                if(c.optString("ip").length()>0&&(c.optString("serial").length()==0||c.optString("model").length()==0))missing=true;}
            if(missing){
                org.json.JSONArray devices=new org.json.JSONArray();
                android.net.wifi.WifiManager.MulticastLock lock=null;
                try{android.net.wifi.WifiManager wm=(android.net.wifi.WifiManager)getApplicationContext().getSystemService(WIFI_SERVICE);
                    lock=wm.createMulticastLock("ainv-collect-discovery");lock.setReferenceCounted(false);lock.acquire();}catch(Exception e){}
                String uuid=java.util.UUID.randomUUID().toString();
                probeUdp(37020,"<?xml version=\"1.0\" encoding=\"utf-8\"?><Probe><Uuid>"+uuid+"</Uuid><Types>inquiry</Types></Probe>",
                    "SADP",devices,new java.util.HashSet<String>());
                try{if(lock!=null&&lock.isHeld())lock.release();}catch(Exception e){}
                java.util.Map<String,org.json.JSONObject> byIp=new java.util.HashMap<>();
                for(int i=0;i<devices.length();i++){org.json.JSONObject d=devices.getJSONObject(i);
                    if(d.optString("serial").length()>0||d.optString("model").length()>0)byIp.put(d.optString("ip"),d);}
                for(int i=0;i<channels.length();i++){org.json.JSONObject c=channels.getJSONObject(i);
                    org.json.JSONObject d=byIp.get(c.optString("ip"));if(d==null)continue;
                    if(c.optString("serial").length()==0)c.put("serial",d.optString("serial"));
                    if(c.optString("model").length()==0)c.put("model",d.optString("model"));
                    if(c.optString("mac").length()==0)c.put("mac",d.optString("mac").toUpperCase());
                    if(c.optString("brand").length()==0)c.put("brand","Hikvision");
                    if(c.optString("firmware").length()==0)c.put("firmware",d.optString("firmware"));}
            }
            if("Hikvision".equals(brand)){
                long deadline=System.currentTimeMillis()+25000;
                for(int i=0;i<channels.length()&&System.currentTimeMillis()<deadline;i++){
                    org.json.JSONObject c=channels.getJSONObject(i);
                    if(c.optString("ip").length()==0||"Offline".equals(c.optString("status")))continue;
                    if(c.optString("serial").length()>0&&c.optString("model").length()>0)continue;
                    String cu=c.optString("_user");if(cu.length()==0)cu=user;
                    String cp=c.optString("_pass");if(cp.length()==0)cp=pass;
                    authHeader=null;
                    String[] r=httpAuth("GET","http://"+c.optString("ip")+"/ISAPI/System/deviceInfo",cu,cp,null);
                    if(!"200".equals(r[0]))continue;
                    if(c.optString("serial").length()==0)c.put("serial",xmlTag(r[1],"serialNumber"));
                    if(c.optString("model").length()==0)c.put("model",xmlTag(r[1],"model"));
                    if(c.optString("mac").length()==0)c.put("mac",xmlTag(r[1],"macAddress").toUpperCase());
                    if(c.optString("firmware").length()==0)c.put("firmware",xmlTag(r[1],"firmwareVersion"));
                    if(c.optString("brand").length()==0)c.put("brand","Hikvision");
                }
            }
            for(int i=0;i<channels.length();i++){org.json.JSONObject c=channels.getJSONObject(i);
                c.remove("_user");c.remove("_pass");}
        }catch(Exception e){}
    }
    private void collectNvrNative(final String brand,final String ip,final String port,
                                  final String user,final String pass,
                                  final String site,final String label){
        new Thread(new Runnable(){public void run(){
            org.json.JSONObject snap=new org.json.JSONObject();
            try{
                String base="http://"+ip+":"+(port==null||port.length()==0?"80":port);
                java.text.SimpleDateFormat iso=new java.text.SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'",java.util.Locale.US);
                iso.setTimeZone(java.util.TimeZone.getTimeZone("UTC"));
                snap.put("ok",false);snap.put("brand",brand);snap.put("site",site==null?"":site);
                snap.put("nvrName",label==null||label.length()==0?"NVR 1":label);
                snap.put("ip",ip);snap.put("collectedAt",iso.format(new java.util.Date()));
                snap.put("channels",new org.json.JSONArray());
                snap.put("storage",new org.json.JSONArray());
                snap.put("backupDays",org.json.JSONObject.NULL);
                snap.put("backupNote","Backup days not available from the API.");
                snap.put("warnings",new org.json.JSONArray());
                org.json.JSONObject device=new org.json.JSONObject();
                device.put("name","");device.put("model","");device.put("serial","");
                device.put("firmware","");device.put("mac","");device.put("type","");
                snap.put("device",device);
                authHeader=null;
                if("Hikvision".equals(brand)){
                    String[] r=httpAuth("GET",base+"/ISAPI/System/deviceInfo",user,pass,null);
                    if("401".equals(r[0])){snap.put("message","Login failed. Check the NVR username/password and HTTP port.");}
                    else if(!"200".equals(r[0])){snap.put("message","Hikvision ISAPI is not responding (HTTP "+r[0]+"). Check the IP, HTTP port and that ISAPI is enabled.");}
                    else{
                        device.put("name",xmlTag(r[1],"deviceName"));
                        device.put("model",xmlTag(r[1],"model"));
                        device.put("serial",xmlTag(r[1],"serialNumber"));
                        device.put("firmware",xmlTag(r[1],"firmwareVersion"));
                        device.put("mac",xmlTag(r[1],"macAddress").toUpperCase());
                        device.put("type",xmlTag(r[1],"deviceType"));
                        String[] ch=httpAuth("GET",base+"/ISAPI/ContentMgmt/InputProxy/channels",user,pass,null);
                        String[] st=httpAuth("GET",base+"/ISAPI/ContentMgmt/InputProxy/channels/status",user,pass,null);
                        java.util.Map<String,String> status=new java.util.HashMap<>();
                        if("200".equals(st[0])){
                            for(String b:xmlBlocks(st[1],"InputProxyChannelStatus")){
                                String on=xmlTag(b,"online").toLowerCase();
                                status.put(xmlTag(b,"id"),
                                    on.equals("true")||on.equals("1")?"Online":
                                    on.equals("false")||on.equals("0")?"Offline":"Unknown");
                            }
                        }else snap.getJSONArray("warnings").put("Channel status API HTTP "+st[0]+", online/offline will stay Unknown.");
                        org.json.JSONArray channels=new org.json.JSONArray();
                        if("200".equals(ch[0])){
                            for(String b:xmlBlocks(ch[1],"InputProxyChannel")){
                                String cid=xmlTag(b,"id"),cip=xmlTag(b,"ipAddress");
                                if(cid.length()==0&&cip.length()==0)continue;
                                org.json.JSONObject c=new org.json.JSONObject();
                                c.put("channel",cid.length()==0?String.valueOf(channels.length()+1):cid);
                                c.put("name",xmlTag(b,"name"));c.put("ip",cip);
                                c.put("model",xmlTag(b,"model"));c.put("serial",xmlTag(b,"serialNumber"));
                                c.put("mac",xmlTag(b,"macAddress").toUpperCase());c.put("brand","");c.put("firmware","");
                                c.put("_user",xmlTag(b,"userName"));c.put("_pass",xmlTag(b,"password"));
                                c.put("status",status.containsKey(cid)?status.get(cid):"Unknown");
                                channels.put(c);
                            }
                        }else snap.getJSONArray("warnings").put("Channels API HTTP "+ch[0]);
                        enrichChannelsNative(channels,brand,user,pass);
                        snap.put("channels",channels);
                        String[] hd=httpAuth("GET",base+"/ISAPI/ContentMgmt/Storage/hdd",user,pass,null);
                        org.json.JSONArray storage=new org.json.JSONArray();
                        if("200".equals(hd[0])){
                            for(String b:xmlBlocks(hd[1],"hdd")){
                                double capMb=numOr0(xmlTag(b,"capacity")),freeMb=numOr0(xmlTag(b,"freeSpace"));
                                String hstatus=xmlTag(b,"status");
                                if(capMb==0&&hstatus.length()==0)continue;
                                org.json.JSONObject h=new org.json.JSONObject();
                                h.put("id",xmlTag(b,"id"));
                                String hn=xmlTag(b,"hddName");
                                h.put("name",hn.length()==0?"HDD "+xmlTag(b,"id"):hn);
                                h.put("type",xmlTag(b,"hddType"));h.put("status",hstatus);
                                h.put("health",hddHealth(hstatus));
                                h.put("capacityGB",Math.round(capMb/102.4)/10.0);
                                h.put("freeGB",Math.round(freeMb/102.4)/10.0);
                                h.put("usedPercent",capMb>0?Math.round((1-freeMb/capMb)*100):0);
                                storage.put(h);
                            }
                        }
                        snap.put("storage",storage);
                        if(storage.length()==0)snap.getJSONArray("warnings").put("HDD health/capacity not available from the API (HTTP "+hd[0]+").");
                        StringBuilder tracks=new StringBuilder();
                        for(int i=0;i<Math.min(channels.length(),32);i++){
                            String cid=channels.getJSONObject(i).optString("channel");
                            try{tracks.append("<trackID>").append(Integer.parseInt(cid)*100+1).append("</trackID>");}
                            catch(Exception ignored){}
                        }
                        if(tracks.length()==0)tracks.append("<trackID>101</trackID>");
                        String endIso=iso.format(new java.util.Date());
                        String searchBody="<?xml version=\"1.0\" encoding=\"UTF-8\"?>"
                            +"<CMSearchDescription><searchID>"+java.util.UUID.randomUUID()+"</searchID>"
                            +"<trackIDList>"+tracks+"</trackIDList>"
                            +"<timeSpanList><timeSpan><startTime>2020-01-01T00:00:00Z</startTime>"
                            +"<endTime>"+endIso+"</endTime></timeSpan></timeSpanList>"
                            +"<maxResults>5</maxResults><searchResultPostion>0</searchResultPostion>"
                            +"<metadataList><metadataDescriptor>//recordType.meta.std-cgi.com</metadataDescriptor></metadataList>"
                            +"</CMSearchDescription>";
                        String[] sr=httpAuth("POST",base+"/ISAPI/ContentMgmt/search",user,pass,searchBody);
                        String earliest="";
                        if("200".equals(sr[0])){
                            java.util.regex.Matcher m=java.util.regex.Pattern
                                .compile("<startTime>([^<]+)</startTime>").matcher(sr[1]);
                            while(m.find()){String t=m.group(1).trim();
                                if(earliest.length()==0||t.compareTo(earliest)<0)earliest=t;}
                        }
                        boolean gotDays=false;
                        if(earliest.length()>0){
                            try{
                                String clean=earliest.replaceAll("([+-]\\d{2}):(\\d{2})$","$1$2");
                                java.text.SimpleDateFormat[] fmts={
                                    new java.text.SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ssXXX",java.util.Locale.US),
                                    new java.text.SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'",java.util.Locale.US),
                                    new java.text.SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss",java.util.Locale.US)};
                                java.util.Date start=null;
                                for(java.text.SimpleDateFormat f:fmts){
                                    f.setTimeZone(java.util.TimeZone.getTimeZone("UTC"));
                                    try{start=f.parse(clean);break;}catch(Exception ignored){}
                                }
                                if(start!=null){
                                    double days=(System.currentTimeMillis()-start.getTime())/86400000.0;
                                    if(days>=0){
                                        double rounded=Math.round(days*10)/10.0;
                                        snap.put("backupDays",rounded);
                                        snap.put("backupNote","Estimate: oldest recording found "+earliest+", about "+rounded+" days of backup.");
                                        gotDays=true;
                                    }
                                }
                            }catch(Exception ignored){}
                        }
                        if(!gotDays)snap.put("backupNote","Backup days not available from the API (recording search HTTP "+sr[0]+" / no old recording found).");
                        snap.put("ok",true);
                        snap.put("message","Data collected from NVR: "+channels.length()+" channels, "+storage.length()+" HDD.");
                    }
                }else if("Dahua".equals(brand)||"CP Plus".equals(brand)){
                    String[] r=httpAuth("GET",base+"/cgi-bin/magicBox.cgi?action=getSystemInfo",user,pass,null);
                    if("401".equals(r[0])){snap.put("message","Login failed. Check the NVR username/password and HTTP port.");}
                    else if(!"200".equals(r[0])){snap.put("message","Dahua CGI is not responding (HTTP "+r[0]+"). Check the IP and HTTP port.");}
                    else{
                        java.util.Map<String,String> info=new java.util.HashMap<>();
                        for(String line:r[1].split("\n")){
                            int eq=line.indexOf('=');
                            if(eq>0)info.put(line.substring(0,eq).trim(),line.substring(eq+1).trim());
                        }
                        device.put("name",info.containsKey("deviceName")?info.get("deviceName"):"");
                        device.put("model",info.containsKey("deviceType")?info.get("deviceType"):"");
                        device.put("serial",info.containsKey("serialNumber")?info.get("serialNumber"):"");
                        device.put("firmware",info.containsKey("version")?info.get("version"):"");
                        device.put("type",device.optString("model"));
                        String[] vr=httpAuth("GET",base+"/cgi-bin/magicBox.cgi?action=getSoftwareVersion",user,pass,null);
                        if("200".equals(vr[0])){
                            for(String line:vr[1].split("\n")){
                                if(line.startsWith("version="))device.put("firmware",line.substring(8).trim());
                            }
                        }
                        String[] cfg=httpAuth("GET",base+"/cgi-bin/configManager.cgi?action=getConfig&name=RemoteDevice",user,pass,null);
                        java.util.TreeMap<Integer,org.json.JSONObject> map=new java.util.TreeMap<>();
                        if("200".equals(cfg[0])){
                            for(String line:cfg[1].split("\n")){
                                int lb=line.indexOf('['),rb=line.indexOf(']'),eq=line.indexOf('=');
                                if(lb<0||rb<0||eq<0||!line.contains("RemoteDevice"))continue;
                                try{
                                    int idx=Integer.parseInt(line.substring(lb+1,rb));
                                    String field=line.substring(rb+2,eq),val=line.substring(eq+1).trim();
                                    org.json.JSONObject c=map.get(idx);
                                    if(c==null){c=new org.json.JSONObject();
                                        c.put("channel",String.valueOf(idx+1));c.put("name","");
                                        c.put("ip","");c.put("model","");c.put("serial","");
                                        c.put("status","Unknown");map.put(idx,c);}
                                    if(field.equals("Address"))c.put("ip",val);
                                    else if(field.equals("Name")||field.equals("DeviceName"))c.put("name",val);
                                }catch(Exception ignored){}
                            }
                        }
                        org.json.JSONArray channels=new org.json.JSONArray();
                        for(org.json.JSONObject c:map.values())
                            if(c.optString("ip").length()>0)channels.put(c);
                        enrichChannelsNative(channels,brand,user,pass);
                        snap.put("channels",channels);
                        String[] hd=httpAuth("GET",base+"/cgi-bin/storageDevice.cgi?action=getDeviceAllInfo",user,pass,null);
                        org.json.JSONArray storage=new org.json.JSONArray();
                        if("200".equals(hd[0])){
                            java.util.TreeMap<Integer,java.util.Map<String,String>> groups=new java.util.TreeMap<>();
                            java.util.regex.Pattern pat=java.util.regex.Pattern.compile(
                                "(?:list|table\\.StorageDevice|StorageDevice)\\[(\\d+)\\]\\.(?:Detail\\[0\\]\\.)?(\\w+)=(.*)",
                                java.util.regex.Pattern.CASE_INSENSITIVE);
                            for(String line:hd[1].split("\n")){
                                java.util.regex.Matcher m=pat.matcher(line.trim());
                                if(m.matches()){
                                    int idx=Integer.parseInt(m.group(1));
                                    java.util.Map<String,String> g=groups.get(idx);
                                    if(g==null){g=new java.util.HashMap<>();groups.put(idx,g);}
                                    g.put(m.group(2).toLowerCase(),m.group(3).trim());
                                }
                            }
                            for(java.util.Map.Entry<Integer,java.util.Map<String,String>> e:groups.entrySet()){
                                java.util.Map<String,String> g=e.getValue();
                                double cap=numOr0(g.containsKey("totalbytes")?g.get("totalbytes"):
                                    g.containsKey("capacity")?g.get("capacity"):
                                    g.containsKey("totalspace")?g.get("totalspace"):"");
                                double free=numOr0(g.containsKey("remainbytes")?g.get("remainbytes"):
                                    g.containsKey("freespace")?g.get("freespace"):
                                    g.containsKey("remainspace")?g.get("remainspace"):"");
                                String hstatus=g.containsKey("state")?g.get("state"):
                                    g.containsKey("status")?g.get("status"):
                                    g.containsKey("health")?g.get("health"):"";
                                if(cap==0&&hstatus.length()==0)continue;
                                double div=cap>100000?1073741824.0:1.0;
                                org.json.JSONObject h=new org.json.JSONObject();
                                h.put("id",String.valueOf(e.getKey()+1));
                                h.put("name",g.containsKey("name")?g.get("name"):"HDD "+(e.getKey()+1));
                                h.put("type",g.containsKey("type")?g.get("type"):"");
                                h.put("status",hstatus);h.put("health",hddHealth(hstatus));
                                h.put("capacityGB",Math.round(cap/div*10)/10.0);
                                h.put("freeGB",Math.round(free/div*10)/10.0);
                                h.put("usedPercent",cap>0?Math.round((1-free/cap)*100):0);
                                storage.put(h);
                            }
                        }
                        snap.put("storage",storage);
                        if(storage.length()==0)snap.getJSONArray("warnings").put("HDD health/capacity not available from the Dahua API (HTTP "+hd[0]+").");
                        snap.put("backupNote","Backup days not available from the Dahua API (best-effort collect).");
                        snap.put("ok",true);
                        snap.put("message","Data collected from NVR (best-effort): "+channels.length()+" channels, "+storage.length()+" HDD.");
                    }
                }else{
                    snap.put("message",(brand==null||brand.length()==0?"This brand":brand)
                        +" direct Collect is not available yet. Hikvision ISAPI and Dahua CGI are supported; "
                        +"for this brand use Excel/CSV import or the manufacturer tool.");
                }
            }catch(Exception e){
                try{snap.put("ok",false);
                    snap.put("message","Could not connect to the NVR. Check the IP, port, network and admin login.");
                }catch(Exception ignored){}
            }
            callJs("window.onNvrCollect && onNvrCollect("+snap.toString().replace("</","<"+(char)92+"/")+")");
        }}).start();
    }

    /* Bandwidth / Load native helpers (v1.5.12.21). Credentials used once for
       the device request, never saved. Online specs only called from JS after
       the user taps OK in the permission box; only the model string is sent. */
    private void bwResult(String kind, org.json.JSONObject r){
        callJs("window.__nvBwResult && __nvBwResult("+jsQuote(kind)+","+jsQuote(r.toString())+")");
    }
    private void fetchBitrateNative(final String ip,final String brand,final String user,final String pass){
        new Thread(new Runnable(){public void run(){
            org.json.JSONObject r=new org.json.JSONObject();
            try{
                String b=brand==null?"":brand.toLowerCase();authHeader=null;
                if(b.contains("hik")||b.contains("unv")||b.isEmpty()){
                    String[] x=httpGetAuth("http://"+ip+"/ISAPI/Streaming/channels",user,pass);
                    java.util.regex.Matcher m=java.util.regex.Pattern.compile("<videoMaxBitRate>([0-9]+)</videoMaxBitRate>").matcher(x[1]);
                    int best=0;while(m.find())best=Math.max(best,Integer.parseInt(m.group(1)));
                    if("200".equals(x[0])&&best>0){r.put("ok",true);r.put("mbps",best/1000.0);r.put("source","ISAPI encoder config");bwResult("bitrate:"+ip,r);return;}
                }
                if(b.contains("dahua")||b.isEmpty()){
                    authHeader=null;
                    String[] x=httpGetAuth("http://"+ip+"/cgi-bin/configManager.cgi?action=getConfig&name=Encode",user,pass);
                    java.util.regex.Matcher m=java.util.regex.Pattern.compile("MainFormat\\[[0-9]+\\]\\.Video\\.BitRate=([0-9]+)").matcher(x[1]);
                    int best=0;while(m.find())best=Math.max(best,Integer.parseInt(m.group(1)));
                    if("200".equals(x[0])&&best>0){r.put("ok",true);r.put("mbps",best/1000.0);r.put("source","Dahua Encode config");bwResult("bitrate:"+ip,r);return;}
                }
                r.put("error","Measured bitrate not available (check brand/password/ONVIF).");
            }catch(Exception e){try{r.put("error","Measured bitrate not available: "+e.getMessage());}catch(Exception e2){}}
            bwResult("bitrate:"+ip,r);
        }}).start();
    }
    private void fetchSwitchSpecsNative(final String model){
        new Thread(new Runnable(){public void run(){
            org.json.JSONObject r=new org.json.JSONObject();
            try{
                String q=java.net.URLEncoder.encode(model+" switch specifications switching capacity PoE budget uplink","UTF-8");
                HttpURLConnection c=(HttpURLConnection)new URL("https://html.duckduckgo.com/html/?q="+q).openConnection();
                c.setConnectTimeout(10000);c.setReadTimeout(10000);
                c.setRequestProperty("User-Agent","Mozilla/5.0 AinV Solution");
                StringBuilder sb=new StringBuilder();
                BufferedReader br=new BufferedReader(new InputStreamReader(c.getInputStream(),"UTF-8"));
                String l;while((l=br.readLine())!=null)sb.append(l);br.close();
                String page=sb.toString();
                java.util.regex.Matcher m=java.util.regex.Pattern.compile("class=\"result__snippet\"[^>]*>(.*?)</a>",java.util.regex.Pattern.DOTALL).matcher(page);
                StringBuilder texts=new StringBuilder();String first="";
                while(m.find()){String txt=m.group(1).replaceAll("<[^>]+>"," ").replace("&amp;","&").replaceAll("\\s+"," ").trim();
                    if(first.isEmpty())first=txt;texts.append(txt).append(" ");}
                if(first.isEmpty()){r.put("found",false);r.put("error","empty search result");}
                else{
                    String j=texts.toString();double cap=0;int poe=0;int up=1000;
                    java.util.regex.Matcher cm=java.util.regex.Pattern.compile("switching capacity[^0-9]{0,20}([0-9]+(?:\\.[0-9]+)?)\\s*Gbps",java.util.regex.Pattern.CASE_INSENSITIVE).matcher(j);
                    if(cm.find())cap=Double.parseDouble(cm.group(1));
                    java.util.regex.Matcher pm=java.util.regex.Pattern.compile("PoE[^0-9]{0,30}([0-9]{2,4})\\s*W",java.util.regex.Pattern.CASE_INSENSITIVE).matcher(j);
                    if(pm.find())poe=Integer.parseInt(pm.group(1));
                    if(java.util.regex.Pattern.compile("10\\s*G(bps|igabit|E SFP)",java.util.regex.Pattern.CASE_INSENSITIVE).matcher(j).find())up=10000;
                    r.put("found",true);r.put("model",model);r.put("cap",cap);r.put("up",up);
                    r.put("poe",poe);r.put("ports",0);
                    r.put("summary",first.length()>400?first.substring(0,400):first);
                    r.put("source","DuckDuckGo search: "+model);
                }
            }catch(Exception e){try{r.put("found",false);r.put("error","no internet ("+e.getMessage()+")");}catch(Exception e2){}}
            bwResult("specs",r);
        }}).start();
    }
    private byte[] berLen(int n){if(n<128)return new byte[]{(byte)n};
        int bytes=(Integer.toBinaryString(n).length()+7)/8;byte[] out=new byte[bytes+1];
        out[0]=(byte)(0x80|bytes);for(int i=bytes;i>=1;i--){out[i]=(byte)(n&0xFF);n>>=8;}return out;}
    private byte[] tlv(int tag,byte[] val){byte[] len=berLen(val.length);
        byte[] out=new byte[1+len.length+val.length];out[0]=(byte)tag;
        System.arraycopy(len,0,out,1,len.length);System.arraycopy(val,0,out,1+len.length,val.length);return out;}
    private byte[] oidTlv(String oid){String[] p=oid.split("\\.");java.io.ByteArrayOutputStream o=new java.io.ByteArrayOutputStream();
        o.write(Integer.parseInt(p[0])*40+Integer.parseInt(p[1]));
        for(int i=2;i<p.length;i++){int v=Integer.parseInt(p[i]);java.util.ArrayList<Integer> chunk=new java.util.ArrayList<Integer>();
            chunk.add(v&0x7F);v>>=7;while(v>0){chunk.add(0,0x80|(v&0x7F));v>>=7;}
            for(int x:chunk)o.write(x);}
        return tlv(0x06,o.toByteArray());}
    private java.util.HashMap<String,Long> snmpGet(String ip,String community,java.util.ArrayList<String> oids) throws Exception{
        java.io.ByteArrayOutputStream vb=new java.io.ByteArrayOutputStream();
        for(String oid:oids){java.io.ByteArrayOutputStream one=new java.io.ByteArrayOutputStream();
            one.write(oidTlv(oid));one.write(new byte[]{0x05,0x00});vb.write(tlv(0x30,one.toByteArray()));}
        java.io.ByteArrayOutputStream pdu=new java.io.ByteArrayOutputStream();
        int reqId=(int)(System.currentTimeMillis()&0x7FFFFFFF);
        pdu.write(tlv(0x02,new byte[]{(byte)(reqId>>24),(byte)(reqId>>16),(byte)(reqId>>8),(byte)reqId}));
        pdu.write(tlv(0x02,new byte[]{0}));pdu.write(tlv(0x02,new byte[]{0}));
        pdu.write(tlv(0x30,vb.toByteArray()));
        java.io.ByteArrayOutputStream msg=new java.io.ByteArrayOutputStream();
        msg.write(tlv(0x02,new byte[]{1}));msg.write(tlv(0x04,community.getBytes("UTF-8")));
        msg.write(tlv(0xA0,pdu.toByteArray()));
        byte[] packet=tlv(0x30,msg.toByteArray());
        java.net.DatagramSocket sock=new java.net.DatagramSocket();sock.setSoTimeout(3000);
        try{
            sock.send(new java.net.DatagramPacket(packet,packet.length,java.net.InetAddress.getByName(ip),161));
            byte[] buf=new byte[8192];java.net.DatagramPacket resp=new java.net.DatagramPacket(buf,buf.length);
            sock.receive(resp);
            return parseSnmp(buf,resp.getLength());
        }finally{sock.close();}
    }
    private int[] readTlv(byte[] d,int i){int tag=d[i]&0xFF;i++;int ln=d[i]&0xFF;i++;
        if((ln&0x80)!=0){int n=ln&0x7F;ln=0;for(int k=0;k<n;k++)ln=(ln<<8)|(d[i++]&0xFF);}
        return new int[]{tag,i,ln};}
    private java.util.HashMap<String,Long> parseSnmp(byte[] d,int len){
        java.util.HashMap<String,Long> out=new java.util.HashMap<String,Long>();
        int[] h=readTlv(d,0);int i=h[1];
        int[] v=readTlv(d,i);i=v[1]+v[2];
        int[] c=readTlv(d,i);i=c[1]+c[2];
        int[] pdu=readTlv(d,i);int j=pdu[1];
        for(int k=0;k<3;k++){int[] x=readTlv(d,j);j=x[1]+x[2];}
        int[] list=readTlv(d,j);int k=list[1];int end=k+list[2];
        while(k<end){
            int[] vb=readTlv(d,k);int m=vb[1];k=vb[1]+vb[2];
            int[] oidT=readTlv(d,m);int os=oidT[1];int oe=os+oidT[2];
            String oid=(d[os]&0xFF)/40+"."+(d[os]&0xFF)%40;long acc=0;
            for(int x=os+1;x<oe;x++){acc=(acc<<7)|(d[x]&0x7F);if((d[x]&0x80)==0){oid+="."+acc;acc=0;}}
            int[] val=readTlv(d,oe);
            if(val[0]==0x02||val[0]==0x41||val[0]==0x42||val[0]==0x43||val[0]==0x46){
                long num=0;for(int x=0;x<val[2];x++)num=(num<<8)|(d[val[1]+x]&0xFF);
                out.put(oid,num);
            }
        }
        return out;
    }
    private void fetchSnmpNative(final String ip,final String community){
        new Thread(new Runnable(){public void run(){
            org.json.JSONObject r=new org.json.JSONObject();
            try{
                java.util.ArrayList<String> oids=new java.util.ArrayList<String>();
                for(int idx=1;idx<=8;idx++){
                    oids.add("1.3.6.1.2.1.2.2.1.10."+idx);
                    oids.add("1.3.6.1.2.1.2.2.1.16."+idx);
                    oids.add("1.3.6.1.2.1.2.2.1.5."+idx);
                }
                java.util.HashMap<String,Long> first=snmpGet(ip,community,oids);
                Thread.sleep(1000);
                java.util.HashMap<String,Long> second=snmpGet(ip,community,oids);
                double bestTotal=-1,bestIn=0,bestOut=0,bestSpeed=0;
                for(int idx=1;idx<=8;idx++){
                    Long a=first.get("1.3.6.1.2.1.2.2.1.10."+idx);
                    Long b=second.get("1.3.6.1.2.1.2.2.1.10."+idx);
                    if(a==null||b==null)continue;
                    long din=(b-a)&0xFFFFFFFFL;
                    Long ao=first.get("1.3.6.1.2.1.2.2.1.16."+idx);
                    Long bo=second.get("1.3.6.1.2.1.2.2.1.16."+idx);
                    long dout=(ao==null||bo==null)?0:((bo-ao)&0xFFFFFFFFL);
                    if(din+dout>bestTotal){bestTotal=din+dout;bestIn=din*8/1e6;bestOut=dout*8/1e6;
                        Long sp=second.get("1.3.6.1.2.1.2.2.1.5."+idx);
                        bestSpeed=sp==null?0:sp/1e6;}
                }
                if(bestTotal<0)r.put("error","SNMP interface counters not found.");
                else{r.put("ok",true);r.put("inMbps",bestIn);r.put("outMbps",bestOut);r.put("speedMbps",bestSpeed);}
            }catch(Exception e){try{r.put("error","No SNMP reply ("+e.getMessage()+")");}catch(Exception e2){}}
            bwResult("snmp",r);
        }}).start();
    }
public class Bridge {
        @JavascriptInterface public boolean agentPaired() { return approvalBridge.agentPaired(); }
        @JavascriptInterface public String agentHost() { return approvalBridge.agentHost(); }
        @JavascriptInterface public void agentPair(String host, String token) { approvalBridge.agentPair(host, token); }
        @JavascriptInterface public void agentUnpair() { approvalBridge.agentUnpair(); }
        @JavascriptInterface public void agentRefresh() { approvalBridge.agentRefresh(); }
        @JavascriptInterface public void agentDecide(String id, boolean approve) { approvalBridge.agentDecide(id, approve); }
        @JavascriptInterface public void agentRevoke() { approvalBridge.agentRevoke(); }
        @JavascriptInterface public void startVoice() { MainActivity.this.requestVoice(); }
        @JavascriptInterface public void startLiveMic() { MainActivity.this.requestLiveMic(); }
        @JavascriptInterface public void stopLiveMic() { MainActivity.this.stopLiveMicNative(); }
        @JavascriptInterface public void stopVoice() { MainActivity.this.stopVoiceNative(); }
        @JavascriptInterface public void startVoiceNote() { MainActivity.this.requestVoiceNote(); }
        @JavascriptInterface public void stopVoiceNote() { MainActivity.this.stopVoiceNoteNative(); }
        @JavascriptInterface public void speakText(String text, String lang) { MainActivity.this.speakTextNative(text, lang); }
        @JavascriptInterface public void stopSpeak() { MainActivity.this.stopSpeakNative(); }
        @JavascriptInterface public String getVersion() { return installedVersion(); }
        @JavascriptInterface public void checkUpdate() { MainActivity.this.checkUpdate(); }
        @JavascriptInterface public void downloadUpdate(String url) { downloadApk(url); }
        @JavascriptInterface public void discoverDevices(){MainActivity.this.startDiscoveryService();} @JavascriptInterface public void stopScan(){Intent intent=new Intent(MainActivity.this,ScanService.class);intent.setAction(ScanService.ACTION_STOP);startService(intent);} @JavascriptInterface public void exportCsv(String filename,String content){NetTools.saveCsv(MainActivity.this,filename,content);} @JavascriptInterface public void wakeOnLan(String mac,String broadcast){NetTools.wakeOnLan(MainActivity.this,mac,broadcast,script->MainActivity.this.callJs(script));} @JavascriptInterface public void pingHost(String host,int seq){NetTools.pingHost(host,seq,script->MainActivity.this.callJs(script));} @JavascriptInterface public void tracerouteHost(String host){NetTools.tracerouteHost(host,script->MainActivity.this.callJs(script));} @JavascriptInterface public void openRtsp(String url){NetTools.openRtsp(MainActivity.this,url);} @JavascriptInterface public void fetchNvrCameras(String brand,String ip,String port,String user,String pass){fetchNvrCamerasNative(brand,ip,port,user,pass);} @JavascriptInterface public void collectNvr(String brand,String ip,String port,String user,String pass,String site,String label){collectNvrNative(brand,ip,port,user,pass,site,label);} @JavascriptInterface public void testCameraLogin(String brand,String ip,String port,String user,String pass,int index){testCameraLoginNative(brand,ip,port,user,pass,index);} @JavascriptInterface public void fetchBitrate(String ip,String brand,String user,String pass){fetchBitrateNative(ip,brand,user,pass);} @JavascriptInterface public void fetchSwitchSpecs(String model){fetchSwitchSpecsNative(model);} @JavascriptInterface public void fetchSnmp(String ip,String community){fetchSnmpNative(ip,community);} @JavascriptInterface public String networkInfo() {
            try {
                org.json.JSONArray arr = new org.json.JSONArray();
                org.json.JSONObject primary = null;
                try {
                    android.net.wifi.WifiManager wm = (android.net.wifi.WifiManager) getApplicationContext().getSystemService(android.content.Context.WIFI_SERVICE);
                    android.net.DhcpInfo d = wm.getDhcpInfo();
                    if (d != null && d.ipAddress != 0) {
                        String ip = android.text.format.Formatter.formatIpAddress(d.ipAddress);
                        String gw = android.text.format.Formatter.formatIpAddress(d.gateway);
                        String mask = android.text.format.Formatter.formatIpAddress(d.netmask);
                        int prefix = 24;
                        try { prefix = Integer.bitCount(d.netmask); } catch (Exception e) {}
                        if (prefix < 8 || prefix > 30) prefix = 24;
                        String base = ip.substring(0, ip.lastIndexOf('.'));
                        primary = new org.json.JSONObject();
                        primary.put("name", "Wi-Fi"); primary.put("ip", ip); primary.put("prefix", prefix);
                        primary.put("mask", mask); primary.put("gateway", gw);
                        primary.put("network", base + ".0/" + prefix);
                        primary.put("start", base + ".1"); primary.put("end", base + ".254");
                        arr.put(primary);
                    }
                } catch (Exception e) {}
                try {
                    java.util.Enumeration<java.net.NetworkInterface> ifs = java.net.NetworkInterface.getNetworkInterfaces();
                    while (ifs.hasMoreElements()) {
                        java.net.NetworkInterface ni = ifs.nextElement();
                        if (!ni.isUp() || ni.isLoopback()) continue;
                        for (java.net.InterfaceAddress ia : ni.getInterfaceAddresses()) {
                            if (!(ia.getAddress() instanceof java.net.Inet4Address)) continue;
                            String ip = ia.getAddress().getHostAddress();
                            if (ip == null || ip.startsWith("127.")) continue;
                            boolean dup = false;
                            for (int i = 0; i < arr.length(); i++) if (ip.equals(arr.getJSONObject(i).optString("ip"))) dup = true;
                            if (dup) continue;
                            int prefix = ia.getNetworkPrefixLength();
                            if (prefix < 8 || prefix > 30) prefix = 24;
                            String base = ip.substring(0, ip.lastIndexOf('.'));
                            org.json.JSONObject o = new org.json.JSONObject();
                            o.put("name", ni.getDisplayName()); o.put("ip", ip); o.put("prefix", prefix);
                            o.put("network", base + ".0/" + prefix);
                            o.put("start", base + ".1"); o.put("end", base + ".254");
                            arr.put(o);
                            if (primary == null) primary = o;
                        }
                    }
                } catch (Exception e) {}
                org.json.JSONObject out = new org.json.JSONObject();
                out.put("interfaces", arr);
                if (primary != null) out.put("primary", primary);
                return out.toString();
            } catch (Exception e) { return "{\"interfaces\":[]}"; }
        }
        @JavascriptInterface public void pickVaultFile(String mode) {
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
        @JavascriptInterface public void scanRange(String startIp, String endIp, int timeoutMs) { MainActivity.this.startIpScanService(startIp, endIp, timeoutMs); }
        @JavascriptInterface public void copyText(String text) { copyTextNative(text); }
        @JavascriptInterface public void saveTextFile(String filename, String content) {
            saveTextFileNative(filename, content);
        }
        @JavascriptInterface public void saveFileBase64(String id, String filename,
                String mime, String base64) {
            NetTools.saveFileBase64(MainActivity.this, id, filename, mime, base64,
                    script -> MainActivity.this.callJs(script));
        }
        @JavascriptInterface public void openUrl(String url) {
            try { startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url))); }
            catch (Exception e) { toast("Could not open this device"); }
        }
    }

    private String html() { return html1()+html2()+html3()+html4()+html5()
            + "<style>html{font-size:14px}body{font-family:'Segoe UI',Roboto,Arial,sans-serif;-webkit-font-smoothing:antialiased;text-rendering:optimizeLegibility;letter-spacing:.1px;line-height:1.45}.nav{font-size:14.5px;padding:12px 13px}.brand{font-size:20px}h2{font-size:19px}button,input,select,textarea{font-family:inherit;font-size:13.5px}</style>"
            + "<script>" + ApprovalFeatures.js() + "</script>"
            + "<script>(function(){function build(){var main=document.querySelector('main');var side=document.getElementById('sidebar');if(!main||document.getElementById('page-agent'))return;var sec=document.createElement('section');sec.id='page-agent';sec.className='page';main.appendChild(sec);if(typeof titles!=='undefined')titles.agent='Laptop Approval';if(side&&!side.querySelector('[data-page=agent]')){var b=document.createElement('button');b.className='nav';b.setAttribute('data-page','agent');b.textContent='Laptop Approval';b.onclick=function(){go('agent');if(window.AinVAgentRender)AinVAgentRender();};side.appendChild(b);}if(window.AinVAgentRender)AinVAgentRender();}if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',build);else build();})();</script>"; }
    private String html1() {
        return "<!doctype html><html><head><meta charset='utf-8'>"
            + "<meta name='viewport' content='width=device-width,initial-scale=1,viewport-fit=cover'>"
            + "<title>AinV Solution</title><style>"
            + "*{box-sizing:border-box}body{margin:0;font-family:Arial,sans-serif;background-color:#07111f;background-image:url('data:image/svg+xml,%3Csvg%20xmlns%3D%27http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%27%20width%3D%27260%27%20height%3D%27260%27%20viewBox%3D%270%200%20260%20260%27%3E%3Cg%20fill%3D%27none%27%20stroke%3D%27rgba%2845%2C212%2C191%2C0.20%29%27%20stroke-width%3D%271.4%27%3E%3Cpath%20d%3D%27M0%2052%20H84%20L112%2080%20H196%20L224%2052%20H260%27%2F%3E%3Cpath%20d%3D%27M0%20188%20H64%20L96%20156%20H168%20L200%20188%20H260%27%2F%3E%3Cpath%20d%3D%27M52%200%20V72%20L84%20104%20V260%27%2F%3E%3Cpath%20d%3D%27M208%200%20V88%20L176%20120%20V260%27%2F%3E%3Cpath%20d%3D%27M112%2080%20L140%20108%20L196%2080%27%2F%3E%3Cpath%20d%3D%27M96%20156%20L128%20188%20L168%20156%27%2F%3E%3Ccircle%20cx%3D%27140%27%20cy%3D%27108%27%20r%3D%2726%27%2F%3E%3Ccircle%20cx%3D%27128%27%20cy%3D%27188%27%20r%3D%2718%27%2F%3E%3C%2Fg%3E%3Cg%20fill%3D%27rgba%28212%2C175%2C55%2C0.55%29%27%3E%3Ccircle%20cx%3D%2784%27%20cy%3D%2752%27%20r%3D%274%27%2F%3E%3Ccircle%20cx%3D%27196%27%20cy%3D%2780%27%20r%3D%274%27%2F%3E%3Ccircle%20cx%3D%27140%27%20cy%3D%27108%27%20r%3D%275%27%2F%3E%3Ccircle%20cx%3D%2764%27%20cy%3D%27188%27%20r%3D%274%27%2F%3E%3Ccircle%20cx%3D%27168%27%20cy%3D%27156%27%20r%3D%274%27%2F%3E%3Ccircle%20cx%3D%27128%27%20cy%3D%27188%27%20r%3D%274%27%2F%3E%3Ccircle%20cx%3D%2752%27%20cy%3D%27104%27%20r%3D%273.5%27%2F%3E%3Ccircle%20cx%3D%27208%27%20cy%3D%2788%27%20r%3D%273.5%27%2F%3E%3Ccircle%20cx%3D%27224%27%20cy%3D%2752%27%20r%3D%273.5%27%2F%3E%3Ccircle%20cx%3D%27200%27%20cy%3D%27188%27%20r%3D%273.5%27%2F%3E%3C%2Fg%3E%3C%2Fsvg%3E'),linear-gradient(160deg,#04150f,#07271e);background-size:260px 260px,100% 100%;color:#eef6ff;font-size:15.5px;line-height:1.45}"
            + "table thead th{background:#123c69!important;color:#fff!important;font-weight:700;padding:9px 8px;text-align:left}table tbody tr:nth-child(even){background:rgba(147,197,253,.07)}a{color:#7dd3fc}header{position:sticky;top:0;z-index:20;display:flex;align-items:center;gap:12px;padding:14px 16px;background:#0b1b30;border-bottom:1px solid #1d3a5c}"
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
            + ".brandLogo{width:42px;height:42px;border-radius:50%;object-fit:cover;flex:0 0 auto;border:2px solid rgba(212,175,55,.9);background:#06231c}.sideLogo{width:76px;height:76px;border-radius:50%;object-fit:cover;border:2px solid rgba(212,175,55,.9);margin:2px 8px 8px}.homeBrand{display:flex;align-items:center;gap:14px}.homeBrand img{width:92px;height:92px;border-radius:50%;object-fit:cover;border:3px solid rgba(212,175,55,.9)}.homeBrand .tag{letter-spacing:.2em;font-weight:700;color:#5eead4;font-size:12px}</style></head><body>"
            + "<header>"
            + "<img class='brandLogo' src='" + LogoData.uri() + "' alt='AinV Solution logo' role='button' aria-label='Open menu' title='Menu' style='cursor:pointer' onclick='openSidebar()'>"
            + "<div class='brand'>AinV Solution<small id='pageTitle'>Home Dashboard</small></div>"
            + "<div class='pill'>v<span class='appVersion'>1.5.12.52</span></div></header>"
            + "<div id='overlay' onclick='closeSidebar()'></div>"
            + "<aside id='sidebar'><img class='sideLogo' src='" + LogoData.uri() + "' alt='AinV Solution logo'><div class='sideTitle'>AinV Solution</div><div class='sideSub'>CCTV, network and ZK assistant<br>Version <span class='appVersion'>1.5.12.52</span></div>"
            + "<button class='nav active' data-page='home' onclick=\"go('home')\">&#127968; Home Dashboard</button>"
            + "<button class='nav' data-page='update' onclick=\"go('update')\">&#11015; Check Update</button>"
            + "<button class='nav' data-page='devices' onclick=\"go('devices')\">&#128247; Device Management</button>"
            + "<button class='nav' data-page='scanner' onclick=\"go('scanner')\">&#128269; IP Scanner</button>" + "<button class='nav' data-page='saved' onclick=\"go('saved')\">&#128278; Saved Devices</button>" + "<button class='nav' data-page='nvrpass' onclick=\"go('nvrpass')\">&#128272; NVR Camera Passwords</button>"
            + "<button class='nav' data-page='batch' onclick=\"go('batch')\">&#128203; Batch IP Plan</button>"
            + "<button class='nav' data-page='calculator' onclick=\"go('calculator')\">&#129518; Calculator</button>"
            + "<button class='nav' data-page='nvrcompare' onclick=\"go('nvrcompare');setTimeout(function(){if(window.__ainvOpenPortal)window.__ainvOpenPortal();},60)\">&#128190; Site Portal</button>"
            + "<button class='nav' data-page='reset' onclick=\"go('reset')\">&#128274; Device Reset</button>"
            + "</aside><main>"
            + "<section id='page-home' class='page active'><div class='hero'><div class='homeBrand'><div><h1>AinV Solution</h1><div class='tag'>SCAN &bull; DIAGNOSE &bull; SOLVE</div></div></div><h1>Home Dashboard</h1>"
            + "<p class='muted' style='color:#e0f2fe'>Manage cameras, NVRs, network devices and ZK attendance/access devices from one place.</p>"
            + "<div class='statRow'><div class='stat'><b id='statDevices'>0</b><span>Devices</span></div>"
            + "<div class='stat'><b id='statMemory'>0</b><span>Site notes</span></div>"
            + "<div class='stat'><b class='appVersion'>1.5.12.51</b><span>Version</span></div></div></div>"
            + "</section><section id='page-devices' class='page'><h1>Device Management</h1><p class='muted'>Saved devices stay on this phone.</p>"
            + "<div class='card'><h2>Add device</h2><label>Device name</label><input id='devName' placeholder='Main Gate Camera'>"
            + "<div class='row'><div><label>IP address</label><input id='devIp' inputmode='decimal' placeholder='192.168.1.64'></div>"
            + "<div><label>Type</label><select id='devType'><option>Camera</option><option>NVR / DVR</option><option>ZK Device</option><option>Switch</option><option>Router</option><option>Other</option></select></div></div>"
            + "<div class='row'><div><label>Username</label><input id='devUser' placeholder='admin'></div>"
            + "<div><label>Password</label><input id='devPass' type='password' placeholder='Password'></div></div>"
            + "<label>Notes</label><textarea id='devNotes' placeholder='Location, model, port, remarks'></textarea>"
            + "<button class='btn' onclick='addDevice()'>Save Device</button></div>"
            + "<label>Search devices</label><input id='devSearch' placeholder='Search name, IP or type' oninput='renderDevices()'>"
            + "<div id='deviceList'></div>" + "<div class='card'><h2>Saved Devices</h2><p class='muted'>Saved devices with type, hostname and open ports. Duplicates are prevented by IP address.</p><label>Search saved devices</label><input id='devSavedSearch' placeholder='Search name, IP, type, hostname or port' oninput='renderSavedDevices()'><button class='btn secondary' onclick='cleanDuplicates()'>Clean Duplicates</button><div id='devSavedList'></div></div></section>"
            + "<section id='page-saved' class='page'><h1>Saved Devices</h1><p class='muted'>Devices saved on this phone, with type, hostname and open ports.</p><div class='card'><label>Search saved devices</label><input id='savedSearch' placeholder='Search name, IP, type, hostname or port' oninput='renderSavedDevices()'><select id='savedTypeFilter' onchange='renderSavedDevices()'><option value=''>All Types</option><option>Camera</option><option>NVR</option><option>DVR</option><option>ZK</option><option>Router/Switch</option><option>Other</option></select><select id='savedBrandFilter' onchange='renderSavedDevices()'><option value=''>All Brands</option></select><select id='savedStatusFilter' onchange='renderSavedDevices()'><option value=''>Online + Offline</option><option value='online'>Online</option><option value='offline'>Offline</option></select><select id='savedGroupFilter' onchange='renderSavedDevices()'><option value=''>All Groups / Sites</option></select><button class='btn secondary' onclick='cleanDuplicates()'>Clean Duplicates</button><div id='savedList'></div></div></section>" + "<section id='page-scanner' class='page'><h1>IP Scanner</h1><p class='muted'>Scan the same Wi-Fi/LAN for cameras, NVRs and ZK devices.</p>"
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
            + "<section id='page-memory' class='page'><h1>Site Portal</h1><p class='muted'>Site notes now live in Site Portal site details.</p>"
            + "<div class='card'><label>Site name</label><input id='memSite' placeholder='Customer / site name'>"
            + "<label>Notes</label><textarea id='memNotes' placeholder='NVR location, network details, pending work'></textarea>"
            + "<button class='btn' id='memSaveBtn' onclick='addMemory()'>Save Site Note</button> <button class='btn' onclick='cleanMemoryDuplicates()'>Clean Duplicates</button><div id='memMsg' class='muted'></div></div><div id='memoryList'></div></section>"
            + "<section id='page-reset' class='page'><h1>Device Reset</h1><div class='card'><p class='muted'>Official reset assistant only. This page does not generate or bypass manufacturer reset keys and does not crack passwords. It prepares a reset request summary to send to your supplier or manufacturer.</p><label>Use saved / scanned device (auto-fill)</label><select id='resetDevicePick' onchange='applyResetDevicePick()'><option value=''>Select saved / scanned device (optional)</option></select><label>Brand *</label><select id='resetBrand'><option value=''>Select brand</option><option>Hikvision</option><option>Dahua</option><option>UNV</option><option>Wisenet / Hanwha</option><option>CP Plus</option><option>Other</option></select><label>Device IP *</label><input id='resetIp' placeholder='192.168.1.100'><label>Model *</label><input id='resetModel' placeholder='Model'><label>Serial number *</label><input id='resetSerial' placeholder='Serial number'><label>MAC</label><input id='resetMac' placeholder='AA:BB:CC:DD:EE:FF'><label>Site / customer</label><input id='resetSite' placeholder='Site or customer'><label>Contact email</label><input id='resetEmail' type='email' placeholder='you@example.com'><div id='resetStatus' class='muted' style='margin:8px 0'></div><button class='btn' onclick='generateResetRequest()'>Generate Reset Request</button><label>XML request (copy as .xml)</label><textarea id='resetXml' rows='8' readonly></textarea><button class='btn secondary' onclick='copyResetText(0)'>Copy XML</button><label>Text request (copy as .txt / email)</label><textarea id='resetTxt' rows='8' readonly></textarea><button class='btn secondary' onclick='copyResetText(1)'>Copy Text</button></div><div class='card'><h3>Official reset flow</h3><p class='muted'><b>Hikvision:</b> 1) Open SADP or HiTools on a PC on the same network. 2) Select the device and export the reset XML file. 3) Email that XML with this summary to your supplier or Hikvision support. 4) Receive the reset key/code. 5) Apply the key in SADP/HiTools and set a new admin password.</p><p class='muted'><b>Dahua:</b> 1) Open ConfigTool and find the device. 2) Use the official password reset option (QR code / email flow shown by the tool or device). 3) Send the request to the shown email/supplier. 4) Enter the received code in ConfigTool and set a new password.</p><p class='muted'><b>UNV:</b> 1) Open EZTools and find the device. 2) Use the official reset/export option and email the request to your supplier/UNV support, or use the physical reset button on the device as instructed in its manual. 3) Apply the received code in EZTools if provided and set a new password.</p><p class='muted'><b>Wisenet / Hanwha:</b> Wisenet is the Hanwha Vision brand (formerly Samsung Techwin). 1) Confirm model, serial and IP in Wisenet Device Manager, SSM or Wisenet Viewer on the same network. 2) If the admin password is lost, follow the model manual for the physical reset button (often inside the dome or on the rear panel): with power on, hold reset until the device restarts (many models about 5 seconds; some require holding reset while reconnecting power), then activate again and set a new admin password. Exact timing and button location vary by model. 3) If there is no accessible reset button or reset fails, send the reset summary to Hanwha Vision support or the supplier with proof of ownership. Do not use unofficial reset tools.</p><p class='muted'><b>CP Plus:</b> 1) Confirm model and serial, and try the official CP Plus app or tools (for example gCMOB) on the same network. 2) Many CP Plus cameras and recorders support the on-screen Forgot Password flow (QR code, security question or email) when shown, or a physical reset button held for about 10 seconds with power on; always check the model manual first. 3) If the device stays locked, send the reset summary to CP Plus support or the Aditya Infotech supplier with proof of purchase for the official unlock process. After reset, activate again, set a strong password and re-add the camera to the recorder.</p><p class='muted'><b>Other:</b> Contact the supplier/manufacturer with the summary above and follow their official reset process.</p><p class='muted'>If the admin password is known, factory reset should only be done after official device login or official API, with confirmation, because settings and recordings configuration may be lost.</p><label>Received reset key/code (reference only, not saved)</label><input id='resetKey' autocomplete='off' placeholder='Paste received key/code here while applying it in the official tool'><button class='btn secondary' onclick='clearReset()'>Clear Key and Request</button></div></section>" + "<section id='page-nvrpass' class='page'><h1>NVR Camera Passwords</h1><div class='card'><p class='muted'>Enter your NVR admin login. Credentials are used only inside this app to call the NVR official API, are never saved, logged or uploaded, and the password field is cleared after connecting. A camera password is shown only if the NVR API itself returns it in plaintext.</p><label>NVR IP</label><input id='nvrIp' placeholder='192.168.1.100'><label>Brand</label><select id='nvrBrand'><option>Hikvision</option><option>Dahua</option><option>UNV</option><option>Wisenet / Hanwha</option><option>CP Plus</option><option>Other</option></select><label>HTTP Port</label><input id='nvrPort' value='80' inputmode='numeric'><label>Username</label><input id='nvrUser' value='admin' autocomplete='off'><label>Admin Password</label><input id='nvrPass' type='password' autocomplete='off'><button class='btn' onclick='loadNvrCameras()'>Get Camera Passwords</button><button class='btn secondary' onclick='clearNvr()'>Clear</button><div id='nvrStatus' class='muted'></div><div id='nvrResults'></div></div><div class='card'><h3>Guidance</h3><p class='muted'>Hikvision ISAPI may return camera passwords in plaintext after admin login. Dahua, UNV, Wisenet / Hanwha and CP Plus usually encrypt or do not expose camera passwords, so those cameras show: Password not exposed by this NVR. This app does not brute-force, decrypt, exploit or bypass password reset/security.</p><p class='muted'>IP change / re-add: 1) Open the camera web page and log in with the known camera password. 2) Change the camera IP to a free address on the same subnet as the NVR. 3) In the NVR, delete the old channel entry and re-add the camera with the new IP, username and known password. 4) Use Test Camera Login here when a password was exposed, or test in the NVR channel settings.</p></div></section>" + "<section id='page-update' class='page'><h1>Check Update</h1>"
            + "<div class='card'><p class='muted'>Installed version</p><h2>v<span class='appVersion'>1.5.12.52</span></h2>"
            + "<div class='result' id='updateStatus'>Tap Check Update to see if a newer AinV Solution version is available.</div>"
            + "<button class='btn' onclick='checkUpdate()'>Check Update</button>"
            + "<button class='btn secondary' id='downloadBtn' onclick='downloadUpdate()' style='display:none'>Download Update (APK)</button>"
            + "<p class='muted'>The update downloads inside the app; the browser does not open. Because of Android security, the Install confirmation and the first-time unknown-apps permission are required; the Play Protect scan is also Android's, and the app cannot bypass it.</p></div></section>"
            + "</main><script>"
            + "var currentPage='home';var latestApkUrl='';var scanCount=0;var scanResultsData=[];"
            + "var titles={home:'Home Dashboard',devices:'Device Management',scanner:'IP Scanner',saved:'Saved Devices',batch:'Batch IP Plan',calculator:'Calculator',memory:'Site Portal',update:'Check Update'};"
            + "function el(id){return document.getElementById(id);}"
            + "function esc(s){return String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/\"/g,'&quot;');}"
            + "function openSidebar(){el('sidebar').classList.add('open');el('overlay').classList.add('open');}"
            + "function closeSidebar(){el('sidebar').classList.remove('open');el('overlay').classList.remove('open');}"
            + "function go(page){try{document.querySelectorAll('section.page,section.tabpage').forEach(function(s){var p=s.parentNode;while(p&&p!==document.body){if(p.classList&&(p.classList.contains('page')||p.classList.contains('tabpage'))){p.parentNode.appendChild(s);break;}p=p.parentNode;}});}catch(e){}if(!titles[page]||!el('page-'+page))page='home';currentPage=page;var pages=document.querySelectorAll('.page');for(var i=0;i<pages.length;i++){pages[i].classList.remove('active');}"
            + "el('page-'+page).classList.add('active');var navs=document.querySelectorAll('.nav');for(var j=0;j<navs.length;j++){navs[j].classList.toggle('active',navs[j].getAttribute('data-page')===page);}"
            + "el('pageTitle').textContent=titles[page]||'AinV Solution';closeSidebar();window.scrollTo(0,0);refreshStats();if(page==='saved'||page==='devices')renderDevices();if(page==='reset')populateResetDevices();}"
            + "function handleBack(){if(el('sidebar').classList.contains('open')){closeSidebar();return 'handled';}if(currentPage!=='home'){go('home');return 'handled';}return 'exit';}"
            + "function load(key){try{return JSON.parse(localStorage.getItem(key)||'[]');}catch(e){return [];}}"
            + "function save(key,value){localStorage.setItem(key,JSON.stringify(value));refreshStats();}"
            + "function refreshStats(){el('statDevices').textContent=getDevices().length;el('statMemory').textContent=load('netvora_memory').length;}"
            + "function parsePorts(p){if(!p)return[];if(Object.prototype.toString.call(p)==='[object Array]')return p;return String(p).split(',').map(function(x){return parseInt(x,10);}).filter(function(x){return !isNaN(x);});}function hasPort(ports,p){return ports.indexOf(p)>=0;}function hostHas(h,words){for(var i=0;i<words.length;i++){if(h.indexOf(words[i])>=0)return true;}return false;}function vendorGuess(hostname,mac){var h=String(hostname||'').toLowerCase();var oui=String(mac||'').toUpperCase().slice(0,8);var map={'50:C7:BF':'TP-Link','44:19:B6':'Hikvision','3C:EF:8C':'Dahua','00:17:61':'ZKTeco','64:09:80':'Xiaomi','28:6C:07':'Xiaomi','F0:18:98':'Apple','00:E0:FC':'Huawei'};if(map[oui])return map[oui];var pairs=[['etisalat','Etisalat'],['archer','TP-Link'],['tp-link','TP-Link'],['tplink','TP-Link'],['tapo','TP-Link'],['imou','Imou / Dahua'],['dahua','Dahua'],['hikvision','Hikvision'],['ezviz','EZVIZ / Hikvision'],['uniview','Uniview'],['v380','V380'],['galaxy','Samsung'],['wisenet','Wisenet / Hanwha'],['hanwha','Wisenet / Hanwha'],['samsung techwin','Wisenet / Hanwha'],['cp plus','CP Plus'],['cpplus','CP Plus'],['cp-','CP Plus'],['qnd-','Wisenet / Hanwha'],['xnd-','Wisenet / Hanwha'],['snp-','Wisenet / Hanwha'],['qnv-','Wisenet / Hanwha'],['xnv-','Wisenet / Hanwha'],['samsung','Samsung'],['redmi','Xiaomi'],['xiaomi','Xiaomi'],['iphone','Apple'],['huawei','Huawei'],['honor','Honor'],['oppo','OPPO'],['realme','realme'],['oneplus','OnePlus'],['vivo','vivo'],['infinix','Infinix'],['tecno','TECNO'],['pixel','Google'],['benco','Benco'],['zkteco','ZKTeco']];for(var i=0;i<pairs.length;i++)if(h.indexOf(pairs[i][0])>=0)return pairs[i][1];return '';}function macLine(d){var v=d.vendor||vendorGuess(d.hostname,d.mac);var s='';if(d.mac)s+='<div class=muted>MAC: '+esc(d.mac)+'</div>';if(v)s+='<div class=muted>Vendor: '+esc(v)+'</div>';return s;}var nvrCams=[];var nvrBrand='';function loadNvrCameras(){var ip=el('nvrIp').value.trim();var brand=el('nvrBrand').value;var user=el('nvrUser').value.trim();var pass=el('nvrPass').value;var port=el('nvrPort').value.trim()||'80';var st=el('nvrStatus');if(!ip||!user||!pass){st.textContent='Enter NVR IP, username and admin password.';return;}nvrBrand=brand;st.textContent='Connecting to the NVR using its official API...';el('nvrResults').innerHTML='';if(window.Android&&Android.fetchNvrCameras){Android.fetchNvrCameras(brand,ip,port,user,pass);}else{st.textContent='NVR API bridge is not available in this build.';}el('nvrPass').value='';}function clearNvr(){el('nvrPass').value='';nvrCams=[];el('nvrResults').innerHTML='';el('nvrStatus').textContent='Cleared. Credentials were not saved.';}window.onNvrCameras=function(data){var st=el('nvrStatus');var box=el('nvrResults');nvrCams=(data&&data.cameras)||[];st.textContent=(data&&data.message)||'';if(!nvrCams.length){box.innerHTML='';return;}var q=String.fromCharCode(39);var html='';nvrCams.forEach(function(c,i){html+='<div class=item><b>Channel '+esc(c.channel||(i+1))+' - '+esc(c.ip||'')+'</b><div class=muted>Username: '+esc(c.username||'')+'</div><div class=muted>Password: '+(c.exposed?esc(c.password||''):'Password not exposed by this NVR')+'</div>'+(c.ip?'<button class='+q+'btn small'+q+' onclick='+q+'testCam('+i+')'+q+'>Test Camera Login</button>':'')+'<div class=muted id=nvrTest'+i+'></div></div>';});box.innerHTML=html;};function testCam(i){var c=nvrCams[i];if(!c)return;var t=el('nvrTest'+i);if(!c.exposed||!c.password){t.textContent='Password not exposed by this NVR, so a retrieved-password login test is not possible. Use the known camera password on the camera web page.';return;}t.textContent='Testing camera login...';if(window.Android&&Android.testCameraLogin){Android.testCameraLogin(nvrBrand,c.ip,String(c.port||80),c.username||'admin',c.password,i);}else{t.textContent='Test bridge not available.';}}window.onCameraTest=function(i,ok,msg){var t=el('nvrTest'+i);if(t)t.textContent=(ok?'Login OK: ':'Login failed: ')+msg;};function classifyDevice(ip,hostname,portsValue){var h=String(hostname||'').toLowerCase();var ports=parsePorts(portsValue);var web=hasPort(ports,80)||hasPort(ports,443)||hasPort(ports,8080);if(hasPort(ports,4370)||hostHas(h,['zkteco','zk']))return 'ZK';if(hostHas(h,['etisalathub','archer','tp-link','tplink','router','gateway','hub']))return 'Router/Switch';if(hostHas(h,['ipc','cam','imou','hikvision','dahua','uniview','wisenet','hanwha','cp plus','cpplus','cp-','ezviz','tapo','v380','nvr','dvr','camera','ipcam','cctv']))return 'Camera/NVR';if(hostHas(h,['galaxy','redmi','vivo','samsung','benco','iphone','oppo','realme','infinix','tecno','honor','huawei','xiaomi','oneplus','pixel','android'])||/-[a-z][0-9]/.test(h))return 'Mobile';if(hostHas(h,['desktop','laptop','windows','macbook','imac','thinkpad','pc-','-pc'])||h=='pc')return 'Laptop/PC';if(hasPort(ports,554)||hasPort(ports,8000)||hasPort(ports,37777)||hasPort(ports,34567)||hasPort(ports,8899)||hostHas(h,['camera','ipcam','nvr','dvr','hikvision','dahua','cctv']))return 'Camera/NVR';if(hasPort(ports,62078)||hasPort(ports,5555)||hostHas(h,['iphone','android','galaxy','pixel','redmi','mobile','phone','oppo','vivo','realme','oneplus']))return 'Mobile';if(hasPort(ports,3389)||hasPort(ports,445)||hostHas(h,['desktop','laptop','macbook','imac','thinkpad','windows','pc-','-pc']))return 'Laptop/PC';if(hasPort(ports,8291)||hasPort(ports,161)||(hasPort(ports,53)&&web)||(hasPort(ports,23)&&web)||hostHas(h,['router','gateway','switch','mikrotik','tp-link','tplink','netgear','unifi','ubiquiti','cisco','dlink','d-link'])||((String(ip).slice(-2)==='.1'||String(ip).slice(-4)==='.254')&&web))return 'Router/Switch';if(String(ip||'').slice(-2)=='.1')return 'Router/Switch';if(hasPort(ports,22))return 'Laptop/PC';return 'Unknown';}function categoryForType(t){t=String(t||'');if(t.indexOf('Camera')>=0||t.indexOf('NVR')>=0)return 'Camera/NVR';if(t.indexOf('ZK')>=0)return 'ZK';if(t.indexOf('Router')>=0||t.indexOf('Switch')>=0)return 'Router/Switch';if(t.indexOf('Mobile')>=0)return 'Mobile';if(t.indexOf('Laptop')>=0||t.indexOf('PC')>=0)return 'Laptop/PC';return t&&t!=='Other'?t:'Unknown';}function deviceCategory(d){return d.category||categoryForType(d.type);}function normalizeDevices(list){var out=[];var seen={};(list||[]).forEach(function(d){if(!d||!d.ip)return;var ip=String(d.ip).trim();var key=ip.toLowerCase();if(seen[key]){var old=seen[key];['name','type','category','hostname','ports','mac','vendor','user','pass','notes','savedAt'].forEach(function(k){if(!old[k]&&d[k])old[k]=d[k];});return;}d.ip=ip;if(!d.category)d.category=categoryForType(d.type);if(!d.hostname)d.hostname='';if(!d.ports)d.ports='';seen[key]=d;out.push(d);});return out;}function getDevices(){var raw=load('netvora_devices');var clean=normalizeDevices(raw);if(clean.length!==raw.length){try{localStorage.setItem('netvora_devices',JSON.stringify(clean));}catch(e){}}return clean;}function isSaved(ip){var devices=getDevices();for(var i=0;i<devices.length;i++){if(String(devices[i].ip).toLowerCase()===String(ip).toLowerCase())return true;}return false;}function deviceDetails(d){var cat=deviceCategory(d);var html='<div class=\\'muted\\'>Type: '+esc(cat)+(d.type&&d.type!==cat?' ('+esc(d.type)+')':'')+' &bull; '+esc(d.ip)+'</div>';html+='<div class=\\'muted\\'>Hostname: '+esc(d.hostname||'Not available')+'</div>';html+='<div class=\\'muted\\'>Open Ports: '+esc(d.ports||'None detected')+'</div>';html+='';if(d.savedAt)html+='<div class=\\'muted\\'>Saved: '+esc(d.savedAt)+'</div>';return html;}var savedSel={};var savedFiltered=[];var savedLastIdx=-1;function savedSelKey(d){return String((d&&d.ip)||'').toLowerCase();}function selectedSaved(){return getDevices().filter(function(d){return savedSel[savedSelKey(d)];});}function toggleSavedSel(ip,ev,idx){var k=String(ip||'').toLowerCase();var on=!savedSel[k];if(ev&&ev.shiftKey&&savedLastIdx>=0&&typeof idx==='number'){var a=Math.min(savedLastIdx,idx),b=Math.max(savedLastIdx,idx);for(var i=a;i<=b;i++){var d=savedFiltered[i];if(d){if(on)savedSel[savedSelKey(d)]=1;else delete savedSel[savedSelKey(d)];}}}else{if(on)savedSel[k]=1;else delete savedSel[k];}if(typeof idx==='number')savedLastIdx=idx;renderSavedDevices();}function selectAllSaved(){savedFiltered.forEach(function(d){savedSel[savedSelKey(d)]=1;});renderSavedDevices();}function clearSavedSel(){savedSel={};savedLastIdx=-1;renderSavedDevices();}"
            + "var savedSaveOpen=false;var savedSaveMsg='';var savedSaveName='';var scanSel={};var scanSaveOpen=false;"
            + "function savedGroups(){var g=load('ainview_saved_groups');return Array.isArray(g)?g:[];}"
            + "function saveGroupNamed(name,rows){name=String(name||'').trim()||'Saved Group';var ips=[];rows.forEach(function(d){if(d&&d.ip&&ips.indexOf(d.ip)<0)ips.push(d.ip);});"
            + " var devices=getDevices();rows.forEach(function(d){if(d&&d.ip&&!devices.some(function(x){return String(x.ip).toLowerCase()===String(d.ip).toLowerCase();}))devices.push(d);});save('netvora_devices',devices);"
            + " var gs=savedGroups().filter(function(g){return String(g.name||'').toLowerCase()!==name.toLowerCase();});gs.unshift({name:name,ips:ips});save('ainview_saved_groups',gs);"
            + " return {name:name,count:ips.length};}"
            + "function saveSelPanelHtml(inputId,confirmCall){return '<div class=\\'saveSelPanel\\' style=\\'display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:8px 0;padding:10px;border:2px solid #18a058;border-radius:10px;background:#ecfdf5\\'><b>Save Selected:</b><input id=\\''+inputId+'\\' placeholder=\\'Site / group name (for example Dar Al Buteen)\\' value=\\''+esc(savedSaveName)+'\\' oninput=\\'savedSaveName=this.value\\' style=\\'flex:1;min-width:180px;padding:10px;border-radius:8px\\'><button class=\\'btn\\' style=\\'background:#18a058;color:#fff;font-weight:800;padding:12px 24px\\' onclick=\\''+confirmCall+'\\'>Save</button><button class=\\'btn secondary\\' onclick=\\'savedSaveOpen=false;scanSaveOpen=false;renderSavedDevices();if(scanResultsData.length)renderScanResults();\\'>Cancel</button></div>';}"
            + "function openSaveSelected(){if(!selectedSaved().length){alert('First select a device.');return;}savedSaveOpen=true;savedSaveMsg='';renderSavedDevices();}"
            + "function confirmSaveSelected(cid){var rows=selectedSaved();if(!rows.length){alert('First select a device.');return;}var inp=el('savedGroupName-'+cid);var r=saveGroupNamed(inp?inp.value:savedSaveName,rows);savedSaveOpen=false;savedSaveName='';savedSaveMsg='✓ '+r.count+' device(s) saved in \"'+r.name+'\".';renderDevices();}"
            + "function openSavedGroup(i){var g=savedGroups()[i];if(!g)return;var sel=el('savedGroupFilter');if(sel)sel.value=g.name;savedSel={};(g.ips||[]).forEach(function(ip){savedSel[String(ip).toLowerCase()]=1;});savedSaveMsg='Group \"'+g.name+'\" opened: '+(g.ips||[]).length+' devices.';renderSavedDevices();}"
            + "function savedGroupsBar(){var gs=savedGroups();if(!gs.length)return '';var h='<div class=\\'savedGroupsBar\\' style=\\'display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:6px 0\\'><b>Saved Groups:</b>';gs.forEach(function(g,i){h+='<button class=\\'btn small\\' onclick=\\'openSavedGroup('+i+')\\'>'+esc(g.name)+' ('+(g.ips||[]).length+')</button>';});h+='<button class=\\'btn small secondary\\' onclick=\\'var s=el(\"savedGroupFilter\");if(s)s.value=\"\";renderSavedDevices();\\'>All Devices</button></div>';return h;}"
            + "function scanSelRows(){return scanResultsData.filter(function(r){return scanSel[String(r.ip||'').toLowerCase()];});}"
            + "function toggleScanSel(ip){var k=String(ip||'').toLowerCase();if(scanSel[k])delete scanSel[k];else scanSel[k]=1;renderScanResults();}"
            + "function openSaveScanSelected(){if(!scanSelRows().length){alert('First select a device.');return;}scanSaveOpen=true;savedSaveMsg='';renderScanResults();}"
            + "function confirmSaveScanSelected(){var rows=scanSelRows();if(!rows.length){alert('First select a device.');return;}var inp=el('scanGroupName');var r=saveGroupNamed(inp?inp.value:savedSaveName,rows);scanSaveOpen=false;savedSaveName='';savedSaveMsg='✓ '+r.count+' device(s) saved in \"'+r.name+'\".';renderDevices();renderScanResults();}"
            + "function copySelectedIps(){var ips=selectedSaved().map(function(d){return d.ip;});if(!ips.length){alert('First select a device.');return;}var t=ips.join(String.fromCharCode(10));function fb(){var ta=document.createElement('textarea');ta.value=t;document.body.appendChild(ta);ta.select();try{document.execCommand('copy');}catch(e){}ta.remove();}if(navigator.clipboard&&navigator.clipboard.writeText)navigator.clipboard.writeText(t).catch(fb);else fb();alert(ips.length+' IP(s) copied.');}function exportSelectedCsv(){var rows=selectedSaved();if(!rows.length){alert('First select a device.');return;}function q(v){return String.fromCharCode(34)+String(v==null?'':v).split(String.fromCharCode(34)).join(String.fromCharCode(34,34))+String.fromCharCode(34);}var lines=['IP,Name,Type,Brand,Model,Serial,MAC,Ports,Status'];rows.forEach(function(d){lines.push([d.ip,d.name||'',deviceCategory(d),d.brand||d.vendor||'',d.model||'',d.serial||'',d.mac||'',d.ports||'',d.status||'Saved'].map(q).join(','));});var csv=lines.join(String.fromCharCode(10));try{var blob=new Blob([csv],{type:'text/csv'});var a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='ainview-selected-devices.csv';document.body.appendChild(a);a.click();a.remove();}catch(e){}alert(rows.length+' device ki CSV tayyar hai. Agar download na ho to Copy IPs use karein.');}function openSelectedIps(){var rows=selectedSaved();if(!rows.length){alert('First select a device.');return;}if(rows.length>5&&!confirm(rows.length+' device pages will open. OK?'))return;rows.forEach(function(d){openIp(d.ip);});}function deleteSelectedSaved(){var rows=selectedSaved();if(!rows.length){alert('First select a device.');return;}if(!confirm(rows.length+' selected device delete kar dun? Ye wapas nahi ayenge.'))return;var ips=rows.map(function(d){return String(d.ip).toLowerCase();});save('netvora_devices',getDevices().filter(function(d){return ips.indexOf(String(d.ip).toLowerCase())<0;}));savedSel={};savedLastIdx=-1;renderDevices();if(scanResultsData.length)renderScanResults();alert(rows.length+' device(s) deleted.');}function savedSelToolbar(cid){var n=selectedSaved().length;var dis=n?'':' disabled';return '<div class=\\'savedSelBar\\' style=\\'display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:8px 0\\'><button class=\\'btn small\\' onclick=\\'selectAllSaved()\\'>Select All ('+savedFiltered.length+' shown)</button><button class=\\'btn small secondary\\' onclick=\\'clearSavedSel()\\''+dis+'>Clear</button><b class=\\'savedSelCount\\'>'+n+' selected</b>'+(n?'<button class=\\'btn\\' id=\\'saveSelectedBtn\\' style=\\'background:#18a058;color:#fff;font-weight:800;padding:12px 24px\\' onclick=\\'openSaveSelected()\\'>💾 Save Selected</button>':'')+'<button class=\\'btn small\\' onclick=\\'copySelectedIps()\\''+dis+'>Copy IPs</button><button class=\\'btn small\\' onclick=\\'exportSelectedCsv()\\''+dis+'>Export CSV</button><button class=\\'btn small\\' onclick=\\'openSelectedIps()\\''+dis+'>Open IPs</button><button class=\\'btn small danger\\' onclick=\\'deleteSelectedSaved()\\''+dis+'>Delete Selected</button></div>'+(savedSaveMsg?'<p class=\\'savedSaveMsg\\' style=\\'color:#15803d;font-weight:700\\'>'+esc(savedSaveMsg)+'</p>':'')+(n&&savedSaveOpen?saveSelPanelHtml('savedGroupName-'+cid,'confirmSaveSelected(\"'+cid+'\")'):'');}function savedDeviceItem(d,idx){var sel=savedSel[savedSelKey(d)];return '<div class=\\'item\\' style=\\''+(sel?'outline:2px solid #22c55e;':'')+'\\'><label style=\\'display:flex;gap:8px;align-items:center\\'><input type=\\'checkbox\\' class=\\'savedSelBox\\' '+(sel?'checked ':'')+'onclick=\\'toggleSavedSel(\"'+d.ip+'\",event,'+idx+')\\' style=\\'width:22px;height:22px\\'> Select</label><div class=\\'itemTop\\'><div><b>'+esc(d.name||d.ip)+'</b><span class=\\'badge\\'>'+esc(deviceCategory(d))+'</span>'+deviceDetails(d)+'</div></div><div class=\\'actions\\'><button class=\\'btn small\\' onclick=\\'openDeviceByIp(\"'+d.ip+'\")\\'>Open</button><button class=\\'btn danger\\' onclick=\\'deleteSavedDevice(\"'+d.ip+'\")\\'>Delete</button></div></div>';}function savedKind(d){var t=((d.type||'')+' '+(d.category||'')+' '+(d.model||'')+' '+(d.name||'')+' '+(d.hostname||'')).toLowerCase();if(/\\bnvr\\b/.test(t))return 'NVR';if(/\\b(dvr|xvr)\\b/.test(t))return 'DVR';if(/camera|ipc|ipcam|cctv/.test(t))return 'Camera';if(/zkteco|\\bzk\\b/.test(t))return 'ZK';if(/router|switch|gateway/.test(t))return 'Router/Switch';return 'Other';}function renderSavedInto(id,searchId){var box=el(id);if(!box)return;var q=el(searchId)?el(searchId).value.trim().toLowerCase():'';var tf=el('savedTypeFilter')?el('savedTypeFilter').value:'';var bf=el('savedBrandFilter')?el('savedBrandFilter').value:'';var sf=el('savedStatusFilter')?el('savedStatusFilter').value:'';var gsel=el('savedGroupFilter');var gf=gsel?gsel.value:'';if(gsel){gsel.innerHTML=\"<option value=''>All Groups / Sites</option>\"+savedGroups().map(function(g){return \"<option\"+(g.name===gf?\" selected\":\"\")+\">\"+esc(g.name)+\"</option>\";}).join('');gf=gsel.value;}var gips=null;if(gf){gips={};savedGroups().forEach(function(g){if(g.name===gf)(g.ips||[]).forEach(function(ip){gips[String(ip).toLowerCase()]=1;});});}var devices=getDevices();var bsel=el('savedBrandFilter');if(bsel){var brands={};devices.forEach(function(d){var b=d.brand||d.vendor;if(b)brands[b]=1;});var cur=bsel.value;bsel.innerHTML='<option value=\\'\\'>All Brands</option>'+Object.keys(brands).sort().map(function(b){return '<option'+(b===cur?' selected':'')+'>'+esc(b)+'</option>';}).join('');bf=bsel.value;}var shown=0;var html='';savedFiltered=[];devices.forEach(function(d){if(gips&&!gips[String(d.ip||'').toLowerCase()])return;if(tf&&savedKind(d)!==tf)return;if(bf&&(d.brand||d.vendor||'')!==bf)return;var st=String(d.status||'').toLowerCase();if(sf==='online'&&!/online|up|reachable/.test(st))return;if(sf==='offline'&&!/offline|down|unreachable/.test(st))return;var text=((d.name||'')+' '+d.ip+' '+deviceCategory(d)+' '+(d.type||'')+' '+(d.hostname||'')+' '+(d.ports||'')+' '+(d.mac||'')+' '+(d.vendor||'')+' '+(d.notes||'')).toLowerCase();if(q&&text.indexOf(q)<0)return;savedFiltered.push(d);html+=savedDeviceItem(d,savedFiltered.length-1);shown++;});box.innerHTML='<p class=\\'muted\\'>'+shown+' / '+devices.length+' saved device(s)</p>'+savedGroupsBar()+savedSelToolbar(id)+(html||'<p class=\\'muted\\'>No saved devices found.</p>');}function renderSavedDevices(){renderSavedInto('savedList','savedSearch');renderSavedInto('devSavedList','devSavedSearch');}function cleanDuplicates(){var raw=load('netvora_devices');var clean=normalizeDevices(raw);var removed=raw.length-clean.length;save('netvora_devices',clean);renderDevices();if(scanResultsData.length)renderScanResults();alert(removed>0?('Duplicate devices removed: '+removed):'No duplicate devices found.');}function deleteSavedDevice(ip){if(!confirm('Delete saved device '+ip+'?'))return;var devices=getDevices().filter(function(d){return String(d.ip).toLowerCase()!==String(ip).toLowerCase();});save('netvora_devices',devices);renderDevices();if(scanResultsData.length)renderScanResults();}function openDeviceByIp(ip){var devices=getDevices();for(var i=0;i<devices.length;i++){if(devices[i].ip===ip){openDevice(i);return;}}}function renderScanResults(){var box=el('scanResults');if(!box)return;var sn=scanSelRows().length;var html=(sn?'<div class=\\'scanSelBar\\' style=\\'display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:8px 0\\'><b>'+sn+' selected</b><button class=\\'btn\\' id=\\'saveScanSelectedBtn\\' style=\\'background:#18a058;color:#fff;font-weight:800;padding:12px 24px\\' onclick=\\'openSaveScanSelected()\\'>💾 Save Selected</button><button class=\\'btn secondary\\' onclick=\\'scanSel={};renderScanResults();\\'>Clear</button></div>':'')+(savedSaveMsg?'<p class=\\'savedSaveMsg\\' style=\\'color:#15803d;font-weight:700\\'>'+esc(savedSaveMsg)+'</p>':'')+(sn&&scanSaveOpen?saveSelPanelHtml('scanGroupName','confirmSaveScanSelected()'):'');scanResultsData.forEach(function(r){var saved=isSaved(r.ip);html+='<div class=\\'item\\'><label style=\\'display:flex;gap:8px;align-items:center;font-weight:700\\'><input type=\\'checkbox\\' class=\\'scanSelBox\\' '+(scanSel[String(r.ip||'').toLowerCase()]?'checked ':'')+'onclick=\\'toggleScanSel(\"'+r.ip+'\")\\' style=\\'width:22px;height:22px\\'> Select</label><div class=\\'itemTop\\'><div><b>'+esc(r.ip)+'</b><span class=\\'badge\\'>'+esc(r.category)+'</span><div class=\\'muted\\'>Type: '+esc(r.category)+'</div><div class=\\'muted\\'>Hostname: '+esc(r.hostname||'Not available')+'</div><div class=\\'muted\\'>Open Ports: '+esc(r.ports||'None detected')+'</div>'+macLine(r)+'</div></div>';html+=saved?'<button class=\\'btn small secondary\\' disabled>Already Saved</button>':'<button class=\\'btn small\\' onclick=\\'saveScanned(\"'+r.ip+'\",this)\\'>Save Device</button>';html+='<button class=\\'btn small secondary\\' onclick=\\'openIp(\"'+r.ip+'\")\\'>Open</button></div>';});box.innerHTML=html;}" + "function addDevice(){var ip=el('devIp').value.trim();if(!ip){alert('Enter an IP address.');return;}if(isSaved(ip)){alert('Already Saved: a device with IP '+ip+' is already saved.');return;}var devices=getDevices();"
            + "devices.unshift({name:el('devName').value.trim()||ip,ip:ip,type:el('devType').value,user:el('devUser').value.trim(),pass:el('devPass').value,notes:el('devNotes').value.trim(),category:categoryForType(el('devType').value),hostname:'',ports:'',savedAt:new Date().toLocaleString()});"
            + "save('netvora_devices',devices);el('devName').value='';el('devIp').value='';el('devUser').value='';el('devPass').value='';el('devNotes').value='';renderDevices();alert('Device saved.');}"
            + "function renderDevices(){var q=(el('devSearch').value||'').toLowerCase();var devices=getDevices();var html='';"
            + "for(var i=0;i<devices.length;i++){var d=devices[i];var text=((d.name||'')+' '+d.ip+' '+deviceCategory(d)+' '+(d.type||'')+' '+(d.hostname||'')+' '+(d.ports||'')+' '+(d.mac||'')+' '+(d.vendor||'')+' '+(d.notes||'')).toLowerCase();if(q&&text.indexOf(q)<0)continue;"
            + "html+='<div class=\\\'item\\\'><div class=\\\'itemTop\\\'><div><b>'+esc(d.name||d.ip)+'</b><span class=\\'badge\\'>'+esc(deviceCategory(d))+'</span><div class=\\\'muted\\\'>'+esc(deviceCategory(d))+' &bull; '+esc(d.ip)+'</div><div class=\\'muted\\'>Hostname: '+esc(d.hostname||'Not available')+'</div><div class=\\'muted\\'>Open Ports: '+esc(d.ports||'None detected')+'</div></div></div>';";
    }
    private String html2() {
        return "if(d.user)html+='<div class=\\\'muted\\\'>User: '+esc(d.user)+'</div>';if(d.notes)html+='<div class=\\\'muted\\\'>'+esc(d.notes)+'</div>';"
            + "html+='<div class=\\\'actions\\\'><button class=\\\'btn small\\\' onclick=\\\'openDevice('+i+')\\\'>Open</button>';"
            + "html+='<button class=\\\'btn danger\\\' onclick=\\\'deleteDevice('+i+')\\\'>Delete</button></div></div>';}"
            + "el('deviceList').innerHTML=html||'<div class=\\'item muted\\'>No devices saved yet.</div>';refreshStats();renderSavedDevices();}" + "function deleteDevice(i){var devices=getDevices();devices.splice(i,1);save('netvora_devices',devices);renderDevices();}"
            + "function openDevice(i){var d=getDevices()[i];if(d&&window.Android)Android.openUrl('http://'+d.ip);}"
            + "function startScan(){var start=el('scanStart').value.trim();var end=el('scanEnd').value.trim();if(!start||!end){alert('Enter Start IP and End IP.');return;}"
            + "scanCount=0;scanResultsData=[];el('scanResults').innerHTML='';el('scanBar').style.width='0%';el('scanBtn').disabled=true;el('scanBtn').textContent='Scanning...';"
            + "el('scanStatus').textContent='Scanning '+start+' to '+end+' ...';if(window.Android)Android.scanRange(start,end,parseInt(el('scanTimeout').value,10));}"
            + "function addScanResult(ip,ports,hostname,mac){if(scanResultsData.some(function(r){return r.ip===ip;}))return;scanCount++;scanResultsData.push({ip:ip,ports:ports||'',hostname:hostname||'',mac:mac||'',vendor:vendorGuess(hostname,mac),category:classifyDevice(ip,hostname||'',ports||'')});renderScanResults();}"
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
            + "function recBitrate(base,enc,fps){var b=parseFloat(base)||2;var f=parseFloat(fps)||25;var v=b*(f/25);if(enc=='H.264')v=v*1.8;return v;}function calcBandwidth(){var ch=parseFloat(el('bwChannels').value)||0;var per=recBitrate(el('bwRes').value,el('bwEnc').value,el('bwFps').value);var total=per*ch;el('bwOut').textContent=el('bwType').value+': recommended '+per.toFixed(2)+' Mbps per channel, total '+total.toFixed(2)+' Mbps, with 20% headroom '+(total*1.2).toFixed(2)+' Mbps incoming.';}function calcDisk(){var manual=parseFloat(el('diskBitrate').value)||0;var per=manual>0?manual:recBitrate(el('diskRes').value,el('diskEnc').value,el('diskFps').value);var cams=parseFloat(el('diskCams').value)||0;if(el('diskMode').value=='time'){var hdd=parseFloat(el('diskHdd').value)||0;var days=(per*cams)>0?(hdd*1000*8)/(per*cams*86400):0;el('diskOut').textContent='At '+per.toFixed(2)+' Mbps per camera x '+cams+' cameras, '+hdd+' GB records about '+days.toFixed(1)+' days ('+(days*24).toFixed(0)+' hours).';}else{var d=parseFloat(el('diskDays').value)||0;var gb=per*cams*d*86400/8/1000;el('diskOut').textContent='At '+per.toFixed(2)+' Mbps per camera x '+cams+' cameras for '+d+' days: about '+gb.toFixed(0)+' GB ('+(gb/1000).toFixed(2)+' TB). Add 10-20% margin.';}}function calcFocal(){var sensor=parseFloat(el('focalSensor').value)||5.6;var dist=parseFloat(el('focalDist').value)||0;var width=parseFloat(el('focalWidth').value)||0;if(!dist||!width){el('focalOut').textContent='Enter object distance and scene width.';return;}var f=sensor*dist/width;var fov=2*Math.atan(sensor/(2*f))*180/Math.PI;var lenses=[2.8,3.6,4,6,8,12,16,25];var near=lenses[0];for(var i=0;i<lenses.length;i++)if(Math.abs(lenses[i]-f)<Math.abs(near-f))near=lenses[i];el('focalOut').textContent='Focal length about '+f.toFixed(1)+' mm (nearest common lens '+near+' mm), horizontal view about '+fov.toFixed(0)+' degrees.';}function calcNvrChannels(){var nvrs=parseFloat(el('nvrCalcNvrs').value)||1;var ipcs=parseFloat(el('nvrCalcIpcs').value)||0;var main=parseFloat(el('nvrCalcMain').value)||0;var sub=parseFloat(el('nvrCalcSub').value)||0;var total=ipcs*(main+sub);el('nvrCalcOut').textContent='Total incoming bandwidth about '+total.toFixed(2)+' Mbps for '+ipcs+' IPCs, about '+(total/nvrs).toFixed(2)+' Mbps and '+Math.ceil(ipcs/nvrs)+' channels per NVR. Add 20% headroom: '+(total*1.2).toFixed(2)+' Mbps.';}function calcPoe(){var cams=parseFloat(el('poeCams').value)||0;var w=parseFloat(el('poeWatts').value)||0;var budget=parseFloat(el('poeBudget').value)||0;var total=cams*w;el('poeOut').textContent='Total PoE load '+total.toFixed(1)+' W, budget '+budget+' W, remaining '+(budget-total).toFixed(1)+' W - '+(total<=budget?'OK':'OVER BUDGET, use a larger PoE switch or split cameras')+'.';}function xesc(s){return String(s||'').split('&').join('&amp;').split('<').join('&lt;').split('>').join('&gt;');}var resetDeviceOptions=[];var lastDiscoveryResults=[];function setResetStatus(msg,ok){var s=el('resetStatus');if(s)s.innerHTML='<span style=color:'+(ok?'#4ade80':'#f87171')+'>'+esc(msg)+'</span>';}function inferResetBrand(text){var t=String(text||'').toLowerCase();if(/wisenet|hanwha|samsung techwin|(^|[^a-z0-9])(qnd|qnv|xnd|xnv|snp|snd|snv|pnd|pnv|tnd|tnv|lnd|lnv|hrx|xrn|qrn|prn|wrn)-/.test(t))return 'Wisenet / Hanwha';if(/cp[ -]?plus|cpplus|aditya infotech|(^|[^a-z0-9])cp-[a-z]/.test(t))return 'CP Plus';if(t.indexOf('hik')>=0||t.indexOf('ezviz')>=0)return 'Hikvision';if(t.indexOf('dahua')>=0||t.indexOf('imou')>=0)return 'Dahua';if(t.indexOf('uniview')>=0||t.indexOf('unv')>=0)return 'UNV';return '';}function resetTextField(text,label){var t=String(text||'');var i=t.toLowerCase().indexOf(label);if(i<0)return '';var rest=t.slice(i+label.length);while(rest.length&&(rest.charAt(0)===':'||rest.charAt(0)==='='||rest.charAt(0)===' '))rest=rest.slice(1);var end=rest.length;var seps=[';',','];for(var j=0;j<seps.length;j++){var k=rest.indexOf(seps[j]);if(k>=0&&k<end)end=k;}return rest.slice(0,end).trim();}function collectResetDevices(){var out=[];(lastDiscoveryResults||[]).forEach(function(d){out.push({label:'Discovered: '+(d.model||d.source||'Device')+' - '+(d.ip||''),ip:d.ip||'',model:d.model||'',serial:d.serial||'',mac:d.mac||'',brandText:(d.source||'')+' '+(d.model||'')});});(scanResultsData||[]).forEach(function(d){out.push({label:'Scanned: '+(d.category||'Device')+' - '+d.ip,ip:d.ip||'',model:'',serial:'',mac:d.mac||'',brandText:(d.vendor||'')+' '+(d.hostname||'')+' '+(d.category||'')});});getDevices().forEach(function(d){var notes=d.notes||'';out.push({label:'Saved: '+(d.name||d.ip)+' - '+d.ip,ip:d.ip||'',model:resetTextField(notes,'model'),serial:resetTextField(notes,'serial'),mac:d.mac||'',brandText:(d.vendor||'')+' '+(d.hostname||'')+' '+(d.category||'')+' '+(d.type||'')+' '+(d.name||'')+' '+notes});});return out;}function fillResetFromDevice(d,source){if(!d)return;el('resetIp').value=d.ip||'';el('resetModel').value=d.model||'';el('resetSerial').value=d.serial||'';if(d.mac)el('resetMac').value=d.mac;el('resetBrand').value=inferResetBrand(d.brandText||d.label||'');var missing=[];if(!el('resetBrand').value)missing.push('Brand');if(!el('resetIp').value.trim())missing.push('Device IP');if(!el('resetModel').value.trim())missing.push('Model');if(!el('resetSerial').value.trim())missing.push('Serial number');setResetStatus('Auto-filled from '+source+': '+d.label+(missing.length?'. Still required: '+missing.join(', ')+'.':'. All required fields are filled.'),!missing.length);}function populateResetDevices(){resetDeviceOptions=collectResetDevices();var sel=el('resetDevicePick');if(!sel)return;var current=sel.value;var html='<option value=>Select saved / scanned device (optional)</option>';resetDeviceOptions.forEach(function(d,i){html+='<option value='+i+'>'+esc(d.label)+'</option>';});sel.innerHTML=html;if(current!==''&&resetDeviceOptions[Number(current)])sel.value=current;if(!el('resetIp').value.trim()&&resetDeviceOptions.length){sel.value='0';fillResetFromDevice(resetDeviceOptions[0],'your devices');}}function applyResetDevicePick(){var i=el('resetDevicePick').value;if(i==='')return;fillResetFromDevice(resetDeviceOptions[Number(i)],'selected device');}function validateResetRequest(brand,ip,model,serial){var missing=[];if(!brand)missing.push(['Brand','resetBrand']);if(!ip)missing.push(['Device IP','resetIp']);if(!model)missing.push(['Model','resetModel']);if(!serial)missing.push(['Serial number','resetSerial']);if(missing.length){el('resetXml').value='';el('resetTxt').value='';setResetStatus('Please fill required field(s) before generating: '+missing.map(function(m){return m[0];}).join(', ')+'.',false);el(missing[0][1]).focus();return false;}if(!ipParts(ip)){el('resetXml').value='';el('resetTxt').value='';setResetStatus('Please enter a valid Device IP address (for example 192.168.1.64) before generating.',false);el('resetIp').focus();return false;}return true;}function generateResetRequest(){var brand=el('resetBrand').value;var ip=el('resetIp').value.trim();var model=el('resetModel').value.trim();var serial=el('resetSerial').value.trim();var mac=el('resetMac').value.trim();var site=el('resetSite').value.trim();var email=el('resetEmail').value.trim();if(!validateResetRequest(brand,ip,model,serial))return;var date=new Date().toISOString();var nl=String.fromCharCode(10);el('resetXml').value='<?xml version=1.0 encoding=UTF-8?>'+nl+'<ResetRequest>'+nl+'  <Brand>'+xesc(brand)+'</Brand>'+nl+'  <DeviceIP>'+xesc(ip)+'</DeviceIP>'+nl+'  <Model>'+xesc(model)+'</Model>'+nl+'  <SerialNumber>'+xesc(serial)+'</SerialNumber>'+nl+'  <MAC>'+xesc(mac)+'</MAC>'+nl+'  <SiteCustomer>'+xesc(site)+'</SiteCustomer>'+nl+'  <ContactEmail>'+xesc(email)+'</ContactEmail>'+nl+'  <Date>'+date+'</Date>'+nl+'  <Note>Official password reset request. Please provide the manufacturer reset key/code or official reset instructions.</Note>'+nl+'</ResetRequest>';el('resetTxt').value='AinV Solution Device Reset Request'+nl+'Date: '+date+nl+'Brand: '+brand+nl+'Device IP: '+ip+nl+'Model: '+model+nl+'Serial Number: '+serial+nl+'MAC: '+mac+nl+'Site/Customer: '+site+nl+'Contact Email: '+email+nl+nl+'Please provide the official manufacturer reset key/code or reset instructions for this device. This request was prepared for the supplier/manufacturer official reset process.';setResetStatus('Reset request generated for '+brand+' '+model+' ('+ip+').',true);}function copyResetText(which){var t=el(which==0?'resetXml':'resetTxt');if(!t||!t.value.trim()){setResetStatus('Generate the reset request first, then copy it.',false);return;}t.select();try{document.execCommand('copy');alert('Copied. Paste it into an email or save it as a '+(which==0?'.xml':'.txt')+' file.');}catch(e){alert('Select the text and copy it manually.');}}function clearReset(){el('resetKey').value='';el('resetXml').value='';el('resetTxt').value='';var s=el('resetStatus');if(s)s.innerHTML='';}function discoverDevices(){el('discoveryStatus').textContent='Sending SADP and ONVIF discovery probes...';el('discoveryResults').innerHTML='';if(window.Android&&Android.discoverDevices){Android.discoverDevices();}else{el('discoveryStatus').textContent='Discovery bridge is not available in this build.';}}window.onDiscovery=function(data){var list=(data&&data.devices)||[];lastDiscoveryResults=list;el('discoveryStatus').textContent=(data&&data.message)||'';if(!list.length){el('discoveryResults').innerHTML='';return;}var html='';list.forEach(function(d){html+='<div class=item><b>'+esc(d.source||'')+' - '+esc(d.ip||'')+'</b><div class=muted>Model: '+esc(d.model||'Unknown')+'</div><div class=muted>Serial: '+esc(d.serial||'')+'</div><div class=muted>MAC: '+esc(d.mac||'')+'</div><div class=muted>Firmware: '+esc(d.firmware||'')+'</div><div class=muted>Activation: '+esc(d.activation||'')+'</div></div>';});el('discoveryResults').innerHTML=html;};function calcSubnet(){var p=ipParts(el('calcIp').value);var cidr=parseInt(el('calcCidr').value,10);if(!p||isNaN(cidr)||cidr<0||cidr>32){el('subnetOut').textContent='Enter a valid IP and CIDR from 0 to 32.';return;}"
            + "var mask=cidr===0?0:(4294967295<<(32-cidr))>>>0;var ip=ipNum(p);var network=(ip&mask)>>>0;var broadcast=(network|(~mask>>>0))>>>0;"
            + "var hosts=cidr>=31?Math.pow(2,32-cidr):Math.pow(2,32-cidr)-2;"
            + "el('subnetOut').textContent='Network: '+numIp(network)+'\\nSubnet mask: '+numIp(mask)+'\\nBroadcast: '+numIp(broadcast)+'\\nFirst host: '+numIp(cidr>=31?network:network+1)+'\\nLast host: '+numIp(cidr>=31?broadcast:broadcast-1)+'\\nUsable hosts: '+hosts;}"
            + "function calcStorage(){var cams=parseFloat(el('storCams').value)||0;var rate=parseFloat(el('storRate').value)||0;var days=parseFloat(el('storDays').value)||0;"
            + "var gb=cams*rate*86400*days/8/1000;var tb=gb/1000;el('storageOut').textContent='Estimated storage: '+gb.toFixed(1)+' GB ('+tb.toFixed(2)+' TB)\\nAdd extra space for motion, audio and filesystem overhead.';}"
            + "function memTime(d){var m=String(d||'').match(/(\\d{1,2})\\/(\\d{1,2})\\/(\\d{4})[^0-9]*(\\d{1,2}):(\\d{2})(?::(\\d{2}))?\\s*(AM|PM)?/i);if(m){var h=+m[4]%12;if(/pm/i.test(m[7]||''))h+=12;return new Date(+m[3],+m[2]-1,+m[1],h,+m[5],+(m[6]||0)).getTime();}var t=Date.parse(d||'');return isNaN(t)?null:t;}"
            + "function memKey(m){return String(m.site||'').trim().toLowerCase().replace(/\\s+/g,' ')+'|'+String(m.notes||'').trim().toLowerCase().replace(/\\s+/g,' ');}"
            + "function dedupeMemoryItems(items){var map={},order=[];(items||[]).forEach(function(m){if(!m||!String(m.site||'').trim())return;var k=memKey(m);if(!map[k]){map[k]=m;order.push(k);}else{var cur=memTime(map[k].date),nxt=memTime(m.date);if(nxt!==null&&(cur===null||nxt<cur))map[k]=m;}});return order.map(function(k){return map[k];});}"
            + "function cleanMemoryDuplicates(){var items=load('netvora_memory');var clean=dedupeMemoryItems(items);save('netvora_memory',clean);var removed=items.length-clean.length;el('memMsg').textContent=removed?('Removed '+removed+' duplicate note(s).'):'No duplicates found.';renderMemory();}"
            + "var memSaving=false;function addMemory(){if(memSaving)return;var site=el('memSite').value.trim();if(!site){alert('Enter a site name.');return;}var notes=el('memNotes').value.trim();var items=dedupeMemoryItems(load('netvora_memory'));var key=memKey({site:site,notes:notes});if(items.some(function(m){return memKey(m)===key;})){save('netvora_memory',items);el('memMsg').textContent='Already saved (duplicate prevented).';renderMemory();return;}memSaving=true;var btn=el('memSaveBtn');if(btn)btn.disabled=true;items.unshift({site:site,notes:notes,date:new Date().toLocaleString()});save('netvora_memory',items);el('memSite').value='';el('memNotes').value='';el('memMsg').textContent='Site note saved.';renderMemory();setTimeout(function(){memSaving=false;if(btn)btn.disabled=false;},800);}"
            + "function renderMemory(){var raw=load('netvora_memory');var items=dedupeMemoryItems(raw);if(items.length!==raw.length)save('netvora_memory',items);var html='';for(var i=0;i<items.length;i++){var m=items[i];"
            + "html+='<div class=\\\'item\\\'><div class=\\\'itemTop\\\'><b>'+esc(m.site)+'</b><button class=\\\'btn danger\\\' onclick=\\\'deleteMemory('+i+')\\\'>Delete</button></div>';"
            + "html+='<div class=\\\'muted\\\'>'+esc(m.date||'')+'</div><div class=\\\'muted\\\'>'+esc(m.notes)+'</div></div>';}"
            + "el('memoryList').innerHTML=html||'<div class=\\\'item muted\\\'>No site notes saved yet.</div>';refreshStats();}"
            + "function deleteMemory(i){var items=dedupeMemoryItems(load('netvora_memory'));items.splice(i,1);save('netvora_memory',items);renderMemory();}"
            + "function checkUpdate(){el('updateStatus').textContent='Checking for updates...';if(window.Android)Android.checkUpdate();else el('updateStatus').textContent='Update check is available inside the AinV Solution app.';}"
            + "function onUpdateProgress(pct,msg){el('updateStatus').textContent=msg+' ('+pct+'%)';} function onUpdateResult(latest,apkUrl,notes,available){latestApkUrl=apkUrl||'';var db=el('downloadBtn');if(db){db.style.display=available?'inline-block':'none';db.textContent='Download Update v'+latest+' (APK)';}"
            + "if(available){el('updateStatus').textContent='Update available: v'+latest+(notes?'\\n'+notes:'')+'\\nTap Download Update to download the APK directly.';}"
            + "else{el('updateStatus').textContent='You are using the latest version'+(latest?' (v'+latest+')':'')+'.';}}"
            + "function onUpdateError(message){el('updateStatus').textContent=message;}"
            + "function downloadUpdate(){el('updateStatus').textContent='Downloading the update inside the app...';if(window.Android)Android.downloadUpdate(latestApkUrl||'');}"
            + "(function(){if(window.Android&&Android.getVersion){var v=Android.getVersion();var nodes=document.querySelectorAll('.appVersion');for(var i=0;i<nodes.length;i++)nodes[i].textContent=v;}"
            + "refreshStats();try{getDevices();}catch(e){}refreshStats();try{renderDevices();}catch(e){}try{renderMemory();}catch(e){}refreshStats();document.addEventListener('visibilitychange',function(){if(!document.hidden)refreshStats();});window.addEventListener('pageshow',refreshStats);setTimeout(refreshStats,300);setTimeout(refreshStats,1200);})();"
            + "</script><script>" + ExtraFeatures.js() + "</script><script>" + BandwidthFeatures.js() + "</script><script>" + NvrCompareFeatures.js() + "</script><script>" + AssistantFeatures.js() + "</script>"
            + "<script>" /*SITE_VAULT_START*/
            + "/* AinV Solution Site Vault v1.5.12.7\n"
            + "   Local-only encrypted site credentials.\n"
            + "   - Vault and share files: AES-GCM-256, key derived with PBKDF2-SHA256.\n"
            + "   - PIN and plaintext passwords are never written to localStorage or files.\n"
            + "   - Import parsing happens entirely on this device. Nothing is uploaded.\n"
            + "   This file is the source; tools/sync_site_vault.py embeds it into\n"
            + "   app.py (laptop) and MainActivity.java (Android). */\n"
            + "(function () {\n"
            + "  'use strict';\n"
            + "\n"
            + "  var VAULT_KEY = 'netvora_site_vault_v1';\n"
            + "  var ITERATIONS = 210000;\n"
            + "  var AUTO_LOCK_MS = 5 * 60 * 1000;\n"
            + "\n"
            + "  /* ---------------- pure helpers (also used by tests) ---------------- */\n"
            + "\n"
            + "  function b64encode(bytes) {\n"
            + "    var bin = '';\n"
            + "    var arr = new Uint8Array(bytes);\n"
            + "    for (var i = 0; i < arr.length; i += 0x8000) {\n"
            + "      bin += String.fromCharCode.apply(null, arr.subarray(i, i + 0x8000));\n"
            + "    }\n"
            + "    return btoa(bin);\n"
            + "  }\n"
            + "  function b64decode(text) {\n"
            + "    var bin = atob(String(text || ''));\n"
            + "    var arr = new Uint8Array(bin.length);\n"
            + "    for (var i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);\n"
            + "    return arr;\n"
            + "  }\n"
            + "  function subtle() {\n"
            + "    if (typeof crypto !== 'undefined' && crypto.subtle) return crypto.subtle;\n"
            + "    throw new Error('Secure crypto is not available here. On the laptop open http://127.0.0.1:8765 (not the LAN IP), or use the AinV Solution Android app.');\n"
            + "  }\n"
            + "  function randomBytes(n) {\n"
            + "    var arr = new Uint8Array(n);\n"
            + "    crypto.getRandomValues(arr);\n"
            + "    return arr;\n"
            + "  }\n"
            + "  async function deriveKey(pin, salt, iterations) {\n"
            + "    var base = await subtle().importKey('raw', new TextEncoder().encode(String(pin)), 'PBKDF2', false, ['deriveKey']);\n"
            + "    return subtle().deriveKey(\n"
            + "      { name: 'PBKDF2', salt: salt, iterations: iterations || ITERATIONS, hash: 'SHA-256' },\n"
            + "      base, { name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt']);\n"
            + "  }\n"
            + "  async function encryptJson(pin, obj, format) {\n"
            + "    if (!pin || String(pin).length < 4) throw new Error('Use a PIN of at least 4 characters.');\n"
            + "    var salt = randomBytes(16);\n"
            + "    var iv = randomBytes(12);\n"
            + "    var key = await deriveKey(pin, salt, ITERATIONS);\n"
            + "    var data = await subtle().encrypt({ name: 'AES-GCM', iv: iv }, key,\n"
            + "      new TextEncoder().encode(JSON.stringify(obj)));\n"
            + "    return {\n"
            + "      format: format || 'netvora-vault', v: 1, kdf: 'PBKDF2-SHA256',\n"
            + "      iterations: ITERATIONS, cipher: 'AES-GCM-256',\n"
            + "      salt: b64encode(salt), iv: b64encode(iv), data: b64encode(data),\n"
            + "      createdAt: new Date().toISOString()\n"
            + "    };\n"
            + "  }\n"
            + "  async function decryptJson(pin, envelope) {\n"
            + "    if (!envelope || !envelope.salt || !envelope.iv || !envelope.data) {\n"
            + "      throw new Error('This does not look like an AinV Solution vault/share file.');\n"
            + "    }\n"
            + "    var key = await deriveKey(pin, b64decode(envelope.salt), envelope.iterations || ITERATIONS);\n"
            + "    var plain;\n"
            + "    try {\n"
            + "      plain = await subtle().decrypt({ name: 'AES-GCM', iv: b64decode(envelope.iv) }, key, b64decode(envelope.data));\n"
            + "    } catch (e) {\n"
            + "      throw new Error('The PIN is wrong or the file is damaged.');\n"
            + "    }\n"
            + "    return JSON.parse(new TextDecoder().decode(plain));\n"
            + "  }\n"
            + "\n"
            + "  function cleanValue(v) {\n"
            + "    v = stripWhatsAppHeader(String(v || \"\").split(String.fromCharCode(10))[0]);\n"
            + "    if (/^\\[?\\d{1,2}[\\/.\\-]\\d{1,2}([\\/.\\-]\\d{2,4})?[,\\s]+\\d{1,2}:\\d{2}/.test(String(v).trim())) return \"\";\n"
            + "    return String(v == null ? '' : v).trim().replace(/^[\"']|[\"']$/g, '').replace(/[,;]+$/, '').trim();\n"
            + "  }\n"
            + "  function validIp(ip) {\n"
            + "    var p = String(ip || '').split('.');\n"
            + "    return p.length === 4 && p.every(function (x) { return /^\\d{1,3}$/.test(x) && Number(x) <= 255; });\n"
            + "  }\n"
            + "  function findIps(text) {\n"
            + "    var out = [];\n"
            + "    var re = /\\b(?:\\d{1,3}\\.){3}\\d{1,3}\\b/g;\n"
            + "    var m;\n"
            + "    while ((m = re.exec(String(text || ''))) !== null) {\n"
            + "      if (validIp(m[0]) && out.indexOf(m[0]) < 0) out.push(m[0]);\n"
            + "    }\n"
            + "    return out;\n"
            + "  }\n"
            + "  function entryKey(e) {\n"
            + "    return [e.site, e.ip, e.username, e.password, e.deviceName]\n"
            + "      .map(function (x) { return String(x || '').trim().toLowerCase(); }).join('|');\n"
            + "  }\n"
            + "  function dedupeEntries(entries) {\n"
            + "    var seen = {}, out = [];\n"
            + "    (entries || []).forEach(function (e) {\n"
            + "      var k = entryKey(e);\n"
            + "      if (!seen[k]) { seen[k] = 1; out.push(e); }\n"
            + "    });\n"
            + "    return out;\n"
            + "  }\n"
            + "  function inferDeviceType(text) {\n"
            + "    var t = String(text || '').toLowerCase();\n"
            + "    if (/(^|[^a-z])nvr([^a-z]|$)/.test(typeof x!=='undefined'?x:t)) return 'NVR';\n"
            + "    if (/\\bdvr\\b/.test(t)) return 'DVR';\n"
            + "    if (/router|gateway|ont|modem|wi-?fi|ssid/.test(t)) return 'Router/Wi-Fi';\n"
            + "    if (/switch/.test(t)) return 'Switch';\n"
            + "    if (/\\bzk\\b|zkteco|attendance|access control/.test(t)) return 'ZK Device';\n"
            + "    if (/\\bvms\\b/.test(t)) return \"VMS\";\n"
            + "  if (/\\bacs\\b|access control/.test(t)) return \"ACS\";\n"
            + "  if (/\\banpr\\b/.test(t)) return \"ANPR\";\n"
            + "  if (/ezstation/.test(t)) return \"EzStation\";\n"
            + "  if (/ivms/.test(t)) return \"iVMS\";\n"
            + "  if (/\\bpc\\b|computer/.test(t)) return \"PC\";\n"
            + "  if (/server/.test(t)) return \"Server\";\n"
            + "  if (/camera|ipc|\\bcam\\b|hikvision|dahua|unv|uniview|imou|ezviz/.test(t)) return 'Camera';\n"
            + "    return '';\n"
            + "  }\n"
            + "\n"
            + "  var LABELS = [\n"
            + "    ['site', /^(site|customer|client|project|shop|branch|company)\\s*(name)?\\s*[:=\\-]\\s*(.+)$/i],\n"
            + "    ['location', /^(location|address|area|city)\\s*[:=\\-]\\s*(.+)$/i],\n"
            + "    ['deviceName', /^(device|camera|nvr|dvr|router|switch)\\s*(name|no\\.?|number)?\\s*[:=\\-]\\s*(.+)$/i],\n"
            + "    ['ip', /^(ip|ip address|address ip|host)\\s*[:=\\-]\\s*(.+)$/i],\n"
            + "    ['username', /^(user\\s*name|username|user|login|id|admin user)\\s*[:=\\-]\\s*(.+)$/i],\n"
            + "    ['password', /^(wi-?fi\\s*)?(password|pass|pwd|pin code|admin password)\\s*[:=\\-]\\s*(.+)$/i],\n"
            + "    ['notes', /^(notes?|remarks?|detail|details)\\s*[:=\\-]\\s*(.+)$/i]\n"
            + "  ];\n"
            + "  function parseLabelSegments(line) {\n"
            + "    /* Handles \"User: admin Pass: xyz IP: 192.168.1.64\" on one line. */\n"
            + "    var re = /(site|customer|client|project|location|address|device|camera|nvr|dvr|router|switch|ip(?:\\s*address)?|user\\s*name|username|user|login|id|wi-?fi\\s*password|password|pass|pwd|notes?|remarks?)\\s*[:=]\\s*/gi;\n"
            + "    var hits = [], m;\n"
            + "    while ((m = re.exec(line)) !== null) hits.push({ label: m[1].toLowerCase(), start: m.index, valueStart: re.lastIndex });\n"
            + "    if (hits.length < 2) return null;\n"
            + "    var fields = {};\n"
            + "    hits.forEach(function (h, i) {\n"
            + "      var end = i + 1 < hits.length ? hits[i + 1].start : line.length;\n"
            + "      var value = cleanValue(line.slice(h.valueStart, end));\n"
            + "      if (/^(site|customer|client|project)$/.test(h.label)) fields.site = value;\n"
            + "      else if (/^(location|address)$/.test(h.label)) fields.location = value;\n"
            + "      else if (/^(device|camera|nvr|dvr|router|switch)$/.test(h.label)) fields.deviceName = value;\n"
            + "      else if (/^ip/.test(h.label)) fields.ip = (findIps(value)[0] || value);\n"
            + "      else if (/^(user|login|id)/.test(h.label)) fields.username = value.split(/\\s+/)[0];\n"
            + "      else if (/(password|pass|pwd)$/.test(h.label)) fields.password = value;\n"
            + "      else fields.notes = value;\n"
            + "    });\n"
            + "    return fields;\n"
            + "  }\n"
            + "  function applyLine(entry, line) {\n"
            + "    var seg = parseLabelSegments(line);\n"
            + "    if (seg) {\n"
            + "      Object.keys(seg).forEach(function (k) { if (seg[k]) entry[k] = seg[k]; });\n"
            + "      return true;\n"
            + "    }\n"
            + "    for (var i = 0; i < LABELS.length; i++) {\n"
            + "      var m = line.match(LABELS[i][1]);\n"
            + "      if (m) {\n"
            + "        var field = LABELS[i][0];\n"
            + "        var value = cleanValue(m[m.length - 1]);\n"
            + "        if (field === 'ip') value = findIps(value)[0] || value;\n"
            + "        if (field === 'username') value = value.split(/\\s+/)[0];\n"
            + "        if (value) entry[field] = value;\n"
            + "        return true;\n"
            + "      }\n"
            + "    }\n"
            + "    return false;\n"
            + "  }\n"
            + "  function isCredentialBlock(text, entry) {\n"
            + "    if (isWhatsAppSystemText(text)) return false;\n"
            + "    var t = String(text || '').toLowerCase();\n"
            + "    var hasKeyword = /\\b(nvr|dvr|camera|ipc|cam|router|switch|site|hikvision|dahua|unv|uniview|wi-?fi|ssid|zkteco)\\b/.test(t);\n"
            + "    if (entry.password && (entry.ip || entry.username || entry.site || hasKeyword)) return true;\n"
            + "    if (entry.username && entry.ip) return true;\n"
            + "    if (entry.ip && hasKeyword && (entry.username || entry.password)) return true;\n"
            + "    return false;\n"
            + "  }\n"
            + "  var WA_DATE = \"(?:\\\\d{4}-\\\\d{1,2}-\\\\d{1,2}|\\\\d{1,2}[\\\\/.\\\\-]\\\\d{1,2}(?:[\\\\/.\\\\-]\\\\d{2,4})?)\";\n"
            + "  var WA_TIME = \"\\\\d{1,2}:\\\\d{2}(?::\\\\d{2})?\\\\s*(?:[AaPp]\\\\.?[Mm]\\\\.?)?\";\n"
            + "  var WA_PRE = \"^[\\\\u200e\\\\u200f\\\\ufeff\\\\s]*\";\n"
            + "  var headerRes = [\n"
            + "    new RegExp(WA_PRE + \"\\\\[\\\\s*\" + WA_DATE + \"[,\\\\s]+\" + WA_TIME + \"\\\\s*\\\\]\\\\s*[^:\\\\n]{1,80}?:\\\\s?(.*)$\"),\n"
            + "    new RegExp(WA_PRE + WA_DATE + \"[,\\\\s]+\" + WA_TIME + \"\\\\s*[-\\\\u2013\\\\u2014]\\\\s*[^:\\\\n]{1,80}?:\\\\s?(.*)$\"),\n"
            + "    /^\\s*\\[(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\\s+\\d{1,2},?\\s+\\d{4}[,\\s]+\\d{1,2}:\\d{2}(?::\\d{2})?\\s*(?:[AaPp]\\.?[Mm]\\.?)?\\]\\s*[^:\\n]{1,80}?:\\s?(.*)$/i,\n"
            + "    new RegExp(WA_PRE + \"\\\\[\\\\s*\" + WA_DATE + \"[,\\\\s]+\" + WA_TIME + \"\\\\s*\\\\]\\\\s*(.*)$\"),\n"
            + "    new RegExp(WA_PRE + WA_DATE + \"[,\\\\s]+\" + WA_TIME + \"\\\\s*[-\\\\u2013\\\\u2014]\\\\s*(.*)$\")\n"
            + "  ];\n"
            + "  function stripWhatsAppHeader(line) {\n"
            + "    var t = String(line == null ? \"\" : line);\n"
            + "    for (var i = 0; i < headerRes.length; i++) { var m = t.match(headerRes[i]); if (m) return m[1]; }\n"
            + "    return t;\n"
            + "  }\n"
            + "  function isWhatsAppSystemText(t) {\n"
            + "    return /end-to-end encrypted|messages and calls are|created group|added you|security code changed|media omitted|this message was deleted|you deleted this message/i.test(String(t || \"\"));\n"
            + "  }\n"
            + "  function splitMessages(text) {\n"
            + "    var lines = String(text || '').replace(/\\r\\n?/g, '\\n').split('\\n');\n"
            + "    var messages = [], current = null, sawHeader = false;\n"
            + "    lines.forEach(function (line) {\n"
        + siteVaultSeparator()
            + "      var matched = null;\n"
            + "      for (var i = 0; i < headerRes.length; i++) {\n"
            + "        matched = line.match(headerRes[i]);\n"
            + "        if (matched) break;\n"
            + "      }\n"
            + "      if (matched) {\n"
            + "        sawHeader = true;\n"
            + "        current = [matched[1] || ''];\n"
            + "        messages.push(current);\n"
            + "      } else if (current) {\n"
            + "        current.push(line);\n"
            + "      } else {\n"
            + "        current = [line];\n"
            + "        messages.push(current);\n"
            + "      }\n"
            + "    });\n"
            + "    if (!sawHeader) {\n"
            + "      /* Pasted text: split on blank lines, keep line groups together. */\n"
            + "      return String(text || '').replace(/\\r\\n?/g, '\\n').split(/\\n\\s*\\n/)\n"
            + "        .map(function (b) { return b.split('\\n'); })\n"
            + "        .filter(function (b) { return b.join('').trim(); });\n"
            + "    }\n"
            + "    return messages;\n"
            + "  }\n"
            + "    var DEVICE_WORDS = \"NVR|DVR|XVR|HVR|VMS|ACS|ANPR|EZSTATION|IVMS|CAMERA|CAM|CCTV|PC|SERVER|ROUTER|SWITCH|FIREWALL|BIOMETRIC|ATTENDANCE|ACCESS\\\\s+CONTROL|INTERCOM|ALARM|RECORDER|WIFI|UPS|PRINTER|GATE\";\n"
            + "  var IP_SRC = \"\\\\d{1,3}(?:\\\\.\\\\d{1,3}){3}\";\n"
            + "  function canonicalDevice(raw) {\n"
            + "    var d = cleanValue(raw).toUpperCase().replace(/\\s+/g, \" \");\n"
            + "    if (d === \"ROUTER/WI-FI\" || d === \"ROUTER/WIFI\") return \"Router/Wi-Fi\";\n"
            + "    if (d === \"ROUTER\") return \"Router/Wi-Fi\";\n"
            + "    if (d === \"SWITCH\") return \"Switch / Network\";\n"
            + "    if (d === \"GATE\") return \"Gate / Barrier\";\n"
            + "    if (d.indexOf(\"/\") >= 0) return d.split(\"/\").map(function (part) { return canonicalDevice(part); }).join(\"/\");\n"
            + "    if (d === \"CAMERA\" || d === \"CAM\") return \"Camera\";\n"
            + "    if (d === \"WIFI\" || d === \"WI-FI\") return \"Wi-Fi\";\n"
            + "    if (d === \"EZSTATION\") return \"EzStation\";\n"
            + "    if (d === \"IVMS\") return \"iVMS\";\n"
            + "    if (d === \"ACCESS CONTROL\") return \"ACS\";\n"
            + "    if (/^(NVR|DVR|XVR|HVR|VMS|ACS|ANPR|CCTV|UPS|PC)$/.test(d)) return d;\n"
            + "    return d.charAt(0) + d.slice(1).toLowerCase();\n"
            + "  }\n"
            + "  function splitPasswords(value) {\n"
            + "    var out = [];\n"
            + "    String(value == null ? \"\" : value).split(/[\\u2022\\u00b7|]/).forEach(function (part) {\n"
            + "      part.split(/\\s*\\/\\s*/).forEach(function (piece) {\n"
            + "        piece.split(/\\s*[,;]\\s*/).forEach(function (token) {\n"
            + "          var p = cleanValue(token).replace(/^[\"\\u0027\\(\\[]+/, \"\").replace(/[\"\\u0027\\)\\].,;:]+$/, \"\");\n"
            + "          if (p && !/^(uname|username|pwd|password|ip|gateway|subnet)$/i.test(p) && out.indexOf(p) < 0) out.push(p);\n"
            + "        });\n"
            + "      });\n"
            + "    });\n"
            + "    return out;\n"
            + "  }\n"
            + "  function addPasswords(entry, values) {\n"
            + "    if (!entry.passwords) entry.passwords = entry.password ? splitPasswords(entry.password) : [];\n"
            + "    (values || []).forEach(function (p) { if (p && entry.passwords.indexOf(p) < 0) entry.passwords.push(p); });\n"
            + "    entry.password = entry.passwords.join(\" / \");\n"
            + "  }\n"
            + "  function addNote(entry, note) {\n"
            + "    var n = cleanValue(note);\n"
            + "    if (!n || n === entry.site) return;\n"
            + "    var lines = entry.notes ? entry.notes.split(\"\\n\") : [];\n"
            + "    if (lines.indexOf(n) < 0) lines.push(n);\n"
            + "    entry.notes = lines.join(\"\\n\");\n"
            + "  }\n"
            + "  function setDevice(entry, deviceType, deviceName) {\n"
            + "    if (!deviceType && !deviceName) return;\n"
            + "    var type = deviceType ? canonicalDevice(deviceType) : \"\";\n"
            + "    var name = cleanValue(deviceName) || type;\n"
            + "    if (!entry.deviceType) { entry.deviceType = type || name; entry.deviceName = name; return; }\n"
            + "    var types = entry.deviceType.split(\" / \");\n"
            + "    if (type && types.indexOf(type) < 0) entry.deviceType += \" / \" + type;\n"
            + "    if (name && entry.deviceName.split(\" / \").indexOf(name) < 0) {\n"
            + "      entry.deviceName = entry.deviceName && entry.deviceName !== type ? entry.deviceName + \" / \" + name : name;\n"
            + "    }\n"
            + "  }\n"
            + "  function cleanSiteCandidate(raw) {\n"
            + "    var s = cleanValue(raw).replace(/^[\\u2022\\u00b7\\-*#>|\\s]+/, \"\").replace(/^\\d{1,4}[.)]\\s+/, \"\");\n"
            + "    s = s.replace(/^(site(?:\\s+name)?|branch(?:\\s+name)?)\\s*[:\\-\\u2013\\u2014]\\s*/i, \"\");\n"
            + "    s = s.replace(/[\\s:\\-\\u2013\\u2014,;|]+$/, \"\").trim();\n"
            + "    if (!s || s.length < 2 || !/[A-Za-z]/.test(s)) return \"\";\n"
            + "    if (/^(uname|username|user|pwd|password|pass|ip|gateway|subnet|mask|dns|idf|mdf|note|notes|remark|device|location|address)\\b/i.test(s)) return \"\";\n"
            + "    if (new RegExp(\"^\" + IP_SRC + \"$\").test(s)) return \"\";\n"
            + "    return s;\n"
            + "  }\n"
            + "  function extractCandidateInfo(raw) {\n"
            + "    var text = cleanValue(raw), notes = [], location = \"\";\n"
            + "    text = text.replace(/\\b(gateway|gw|subnet(?:\\s*mask)?|mask|dns)\\s*(?:[:=]|[-\\u2013\\u2014])?\\s*(\\d{1,3}(?:\\.\\d{1,3}){3}(?:\\s*\\/\\s*\\d{1,2})?|\\/\\d{1,2})/gi, function (m, label, value) {\n"
            + "      notes.push(cleanValue(label) + \": \" + cleanValue(value).replace(/\\s+/g, \"\")); return \" \";\n"
            + "    });\n"
            + "    text = text.replace(/\\b(idf|mdf)(?:\\s+location)?\\s*(?:[:=]|[-\\u2013\\u2014])?\\s*((?:\\d+(?:st|nd|rd|th)?\\s+(?:floor|level)|ground\\s+floor|basement|mezzanine|(?:room|block|building|wing|rack|cabinet|gate|entrance|floor|level)\\s+\\S+|[A-Za-z]+\\s+(?:building|block|wing|floor))(?:\\s*[,\\/]\\s*(?:\\d+(?:st|nd|rd|th)?\\s+(?:floor|level)|(?:room|block|building|wing|rack|cabinet)\\s+\\S+))?)?/gi, function (m, label, value) {\n"
            + "      location = cleanValue(label.toUpperCase() + \" \" + (value || \"\")); notes.push(location); return \" \";\n"
            + "    });\n"
            + "    text = cleanValue(text).replace(/^[\\u2022\\u00b7\\-*#>|\\s]+/, \"\").replace(/[\\s:\\-\\u2013\\u2014,;|]+$/, \"\");\n"
            + "    var deviceType = \"\", deviceName = \"\";\n"
            + "    var tail = new RegExp(\"\\\\b(\" + DEVICE_WORDS + \")(?:\\\\s*[-#]?\\\\s*(\\\\d{1,3}))?\\\\s*[:\\\\-\\\\u2013\\\\u2014]?\\\\s*$\", \"i\").exec(text);\n"
            + "    if (tail) {\n"
            + "      deviceType = canonicalDevice(tail[1]);\n"
            + "      deviceName = deviceType + (tail[2] ? \" \" + tail[2] : \"\");\n"
            + "      text = cleanValue(text.slice(0, tail.index)).replace(/[\\s:\\-\\u2013\\u2014,;|]+$/, \"\");\n"
            + "    } else {\n"
            + "      var head = new RegExp(\"^(\" + DEVICE_WORDS + \")(?:\\\\s*[-#]?\\\\s*(\\\\d{1,3}))?\\\\s*[:\\\\-\\\\u2013\\\\u2014]?\\\\s+(.+)$\", \"i\").exec(text);\n"
            + "      if (head && /^(NVR|DVR|XVR|HVR|VMS|ACS|ANPR|EZSTATION|IVMS|CAMERA|CAM|PC|SERVER|ROUTER)$/i.test(head[1]) && head[3].split(/\\s+/).length <= 6) {\n"
            + "        deviceType = canonicalDevice(head[1]);\n"
            + "        deviceName = deviceType + (head[2] ? \" \" + head[2] : \"\");\n"
            + "        text = cleanValue(head[3]);\n"
            + "      }\n"
            + "    }\n"
            + "    var site = cleanSiteCandidate(text);\n"
            + "    if (site && site.split(/\\s+/).length > 8) {\n"
            + "      notes.push(site);\n"
            + "      site = cleanSiteCandidate(site.split(/\\s+/).slice(-6).join(\" \").replace(/^(and|the|at|in|on|for)\\s+/i, \"\"));\n"
            + "    }\n"
            + "    return { site: site, deviceType: deviceType, deviceName: deviceName, notes: notes, location: location };\n"
            + "  }\n"
            + "  function analyzePrefix(prefix) {\n"
            + "    var raw = String(prefix || \"\").replace(/\\u00a0/g, \" \");\n"
            + "    var lines = raw.split(/\\r?\\n/).map(function (line) { return cleanValue(line); }).filter(function (line) { return line && !/^[\\u2022\\u00b7\\-*#>|]+$/.test(line); });\n"
            + "    var earlierNotes = [], candidate = \"\";\n"
            + "    if (lines.length > 1) {\n"
            + "      candidate = lines[lines.length - 1];\n"
            + "      earlierNotes = lines.slice(0, -1);\n"
            + "      var probe = extractCandidateInfo(candidate);\n"
            + "      if (!probe.site && earlierNotes.length) {\n"
            + "        var prevInfo = extractCandidateInfo(earlierNotes[earlierNotes.length - 1]);\n"
            + "        if (prevInfo.site) {\n"
            + "          candidate = earlierNotes.pop();\n"
            + "          if (probe.deviceType) candidate += \" \" + probe.deviceName;\n"
            + "          probe.notes.forEach(function (n) { earlierNotes.push(n); });\n"
            + "        }\n"
            + "      }\n"
            + "    } else {\n"
            + "      candidate = lines.length ? lines[0] : \"\";\n"
            + "    }\n"
            + "    var info = extractCandidateInfo(candidate);\n"
            + "    info.earlierNotes = earlierNotes.map(function (line) { return cleanValue(line); }).filter(Boolean);\n"
            + "    return info;\n"
            + "  }\n"
            + "  function collectAnchors(text) {\n"
            + "    var anchors = [];\n"
            + "    function add(type, regex, map) {\n"
            + "      var m; regex.lastIndex = 0;\n"
            + "      while ((m = regex.exec(text)) !== null) {\n"
            + "        if (!m[0]) { regex.lastIndex++; continue; }\n"
            + "        var a = map(m);\n"
            + "        if (a) { a.type = type; a.start = m.index; a.end = a.endOverride || (m.index + m[0].length); anchors.push(a); }\n"
            + "      }\n"
            + "    }\n"
            + "    var pwdVal = \"[^\\\\s,;|]+(?:\\\\s*[\\u2022\\u00b7|]\\\\s*(?!(?:uname|username|pwd|password|ip|gateway|subnet|idf|mdf)\\\\b)[^\\\\s,;|]+|\\\\s*\\\\/\\\\s*(?!(?:uname|username|pwd|password|ip|gateway|subnet|idf|mdf)\\\\b)[^\\\\s,;|]+)*\";\n"
            + "    add(\"user\", new RegExp(\"\\\\b(?:u\\\\s*name|user\\\\s*name|username|user\\\\s*id|login\\\\s*id|login|user)\\\\s*(?:[:=]|[-\\u2013\\u2014])\\\\s*([^\\\\s,;|]+)|\\\\b(?:uname|username|u\\\\s*name)\\\\s+([A-Za-z][A-Za-z0-9._@-]*)\", \"gi\"), function (m) {\n"
            + "      var v = cleanValue(m[1] || m[2]).replace(/[.)\\]]+$/, \"\");\n"
            + "      if (!v || /^(pwd|password|ip|gateway|subnet|idf|mdf)$/i.test(v)) return null;\n"
            + "      var parts = v.split(\"/\");\n"
            + "      return { username: parts[0], passwords: splitPasswords(parts.slice(1).join(\"/\")) };\n"
            + "    });\n"
            + "    add(\"devicePwd\", new RegExp(\"\\\\b(\" + DEVICE_WORDS + \")(?:\\\\s*[-#]?\\\\s*(\\\\d{1,3}))?\\\\s*(?:pwd|password|passwd|pass)(?:\\\\s*(?:[:=]|[-\\u2013\\u2014])\\\\s*|\\\\s+)(\" + pwdVal + \")\", \"gi\"), function (m) {\n"
            + "      var pw = splitPasswords(m[3]);\n"
            + "      if (!pw.length || /^(is|the|and)$/i.test(pw[0])) return null;\n"
            + "      var type = canonicalDevice(m[1]);\n"
            + "      return { deviceType: type, deviceName: type + (m[2] ? \" \" + m[2] : \"\"), passwords: pw };\n"
            + "    });\n"
            + "    add(\"deviceIpPass\", new RegExp(\"\\\\b(\" + DEVICE_WORDS + \")(?:\\\\s*[-#]?\\\\s*(\\\\d{1,3}))?\\\\s*(?:[-\\u2013\\u2014:]\\\\s*)?(?:ip\\\\s*(?:[:=]|[-\\u2013\\u2014])\\\\s*)?(\" + IP_SRC + \")(?:\\\\s*[:\\\\/]\\\\s*\\\\d{1,5})?\\\\s*[-\\u2013\\u2014:]\\\\s*(\" + pwdVal + \")\", \"gi\"), function (m) {\n"
            + "      var type = canonicalDevice(m[1]);\n"
            + "      return { deviceType: type, deviceName: type + (m[2] ? \" \" + m[2] : \"\"), ip: m[3], passwords: splitPasswords(m[4]) };\n"
            + "    });\n"
            + "    add(\"deviceIp\", new RegExp(\"\\\\b(\" + DEVICE_WORDS + \")(?:\\\\s*[-#]?\\\\s*(\\\\d{1,3}))?(?:\\\\s*[-\\u2013\\u2014:]\\\\s*(?:ip\\\\s*(?:[:=]|[-\\u2013\\u2014])\\\\s*)?|\\\\s+ip\\\\s*(?:[:=]|[-\\u2013\\u2014])\\\\s*|\\\\s+)(\" + IP_SRC + \")\", \"gi\"), function (m) {\n"
            + "      var type = canonicalDevice(m[1]);\n"
            + "      return { deviceType: type, deviceName: type + (m[2] ? \" \" + m[2] : \"\"), ip: m[3] };\n"
            + "    });\n"
            + "    add(\"pwd\", new RegExp(\"\\\\b(?:pwd|password|passwd|pass)\\\\s*(?:[:=]|[-\\u2013\\u2014])\\\\s*(\" + pwdVal + \")|\\\\b(?:pwd|password)\\\\s+([^\\\\s,;|]+)\", \"gi\"), function (m) {\n"
            + "      var pw = splitPasswords(m[1] || m[2]);\n"
            + "      if (!pw.length || /^(is|the|and)$/i.test(pw[0])) return null;\n"
            + "      return { passwords: pw };\n"
            + "    });\n"
            + "    add(\"ip\", new RegExp(\"\\\\b(?:ip(?:\\\\s*address)?|host(?:\\\\s*address)?)\\\\s*(?:[:=]|[-\\u2013\\u2014])\\\\s*(\" + IP_SRC + \")\", \"gi\"), function (m) { return { ip: m[1] }; });\n"
            + "    add(\"note\", new RegExp(\"\\\\b(gateway|gw|subnet\\\\s*mask|subnet|mask|dns(?:\\\\s*server)?)\\\\s*(?:[:=]|[-\\u2013\\u2014])?\\\\s*(\" + IP_SRC + \"(?:\\\\s*\\\\/\\\\s*\\\\d{1,2})?|\\\\/\\\\d{1,2})\", \"gi\"), function (m) {\n"
            + "      return { label: cleanValue(m[1]), value: cleanValue(m[2]).replace(/\\s+/g, \"\") };\n"
            + "    });\n"
            + "    add(\"note\", /\\b(port)\\s*(?:[:=]|[-\\u2013\\u2014])\\s*(\\d{1,5})/gi, function (m) { return { label: \"Port\", value: m[2] }; });\n"
            + "    function noteValue(start) {\n"
            + "      var rest = text.slice(start);\n"
            + "      var line = rest.split(\"\\n\")[0];\n"
            + "      if (!/\\b(uname|username|pwd|password)\\b/i.test(line)) return { value: cleanValue(line).replace(/[,;]+$/, \"\"), end: start + line.length };\n"
            + "      var tokens = [], tm, tokenRe = /\\S+/g;\n"
            + "      while ((tm = tokenRe.exec(line)) !== null) tokens.push({ text: tm[0], index: tm.index });\n"
            + "      var used = 0;\n"
            + "      for (var i = 0; i < tokens.length && used < 8; i++) {\n"
            + "        var tok = tokens[i].text.replace(/[,;]+$/, \"\");\n"
            + "        if (/^(uname|username|pwd|password|ip|gateway|subnet|idf|mdf)$/i.test(tok)) break;\n"
            + "        var next = i + 1 < tokens.length ? tokens[i + 1].text.replace(/[,;]+$/, \"\") : \"\";\n"
            + "        var locWord = /^(floor|level|room|block|building|wing|rack|cabinet|gate|entrance|basement|mezzanine|ground|street|road|avenue|near|opposite|beside|and|the|at|in|on|\\d+(st|nd|rd|th)?|[A-Za-z]|\\d+)$/i.test(tok);\n"
            + "        var nextLoc = /^(floor|level|room|block|building|wing|rack|cabinet|gate|entrance|street|road|avenue)$/i.test(next);\n"
            + "        if (used >= 2 && /^[A-Z]/.test(tok) && !locWord && !nextLoc) break;\n"
            + "        if (used >= 1 && !locWord && !nextLoc && !/^[a-z]/.test(tok) && !/^\\d/.test(tok)) break;\n"
            + "        used++;\n"
            + "      }\n"
            + "      if (!used) used = Math.min(1, tokens.length);\n"
            + "      var endTok = tokens[used - 1];\n"
            + "      return { value: cleanValue(line.slice(0, endTok.index + endTok.text.length)).replace(/[,;]+$/, \"\"), end: start + endTok.index + endTok.text.length };\n"
            + "    }\n"
        + siteVaultSeparator()
            + "    add(\"note\", /\\b(idf|mdf|location|note|notes|remark|remarks|address)\\s*(?:[:=]|[-\\u2013\\u2014])\\s*/gi, function (m) {\n"
            + "      var nv = noteValue(m.index + m[0].length);\n"
            + "      if (!nv.value) return null;\n"
            + "      return { label: cleanValue(m[1]), value: nv.value, endOverride: nv.end };\n"
            + "    });\n"
            + "    add(\"siteLabel\", /\\b(site(?:\\s*name)?|branch(?:\\s*name)?)\\s*(?:[:=]|[-\\u2013\\u2014])\\s*/gi, function () { return {}; });\n"
            + "    add(\"deviceLabel\", new RegExp(\"\\\\b(device(?:\\\\s*type|\\\\s*name)?|type)\\\\s*(?:[:=]|[-\\u2013\\u2014])\\\\s*((?:\" + DEVICE_WORDS + \")(?:\\\\s*[-#]?\\\\s*\\\\d{1,3})?(?:\\\\s*\\\\/\\\\s*[A-Za-z][A-Za-z0-9-]*)?|[A-Za-z][A-Za-z0-9-]*(?:\\\\s+[A-Za-z][A-Za-z0-9-]*){0,2})\", \"gi\"), function (m) {\n"
            + "      var info = extractCandidateInfo(m[2]);\n"
            + "      if (m[2].indexOf(\"/\") >= 0) return { deviceType: canonicalDevice(m[2]), deviceName: cleanValue(m[2]) }; return { deviceType: info.deviceType || cleanValue(m[2]), deviceName: info.deviceName || cleanValue(m[2]) };\n"
            + "    });\n"
            + "    add(\"bareIp\", new RegExp(\"\\\\b(\" + IP_SRC + \")\\\\b\", \"g\"), function (m) {\n"
            + "      var ok = m[1].split(\".\").every(function (o) { return Number(o) <= 255; });\n"
            + "      return ok ? { ip: m[1] } : null;\n"
            + "    });\n"
            + "    var priority = { deviceIpPass: 1, devicePwd: 2, user: 3, note: 4, ip: 5, deviceIp: 6, pwd: 7, deviceLabel: 8, siteLabel: 9, bareIp: 10 };\n"
            + "    anchors.sort(function (a, b) { return a.start - b.start || priority[a.type] - priority[b.type] || (b.end - b.start) - (a.end - a.start); });\n"
            + "    var kept = [], lastEnd = -1;\n"
            + "    anchors.forEach(function (a) { if (a.start >= lastEnd) { kept.push(a); lastEnd = a.end; } });\n"
            + "    return kept;\n"
            + "  }\n"
            + "  function parseConcatenated(text, context) {\n"
            + "    var anchors = collectAnchors(text);\n"
            + "    var strong = anchors.filter(function (a) { return a.type === \"user\" || a.type === \"devicePwd\" || a.type === \"deviceIpPass\"; });\n"
            + "    if (!strong.length) return null;\n"
            + "    var entries = [], current = null, lastEnd = 0;\n"
            + "    var pendingSite = \"\", pendingDevice = null, pendingNotes = [], pendingLocation = \"\";\n"
            + "    function newEntry(site, info) {\n"
            + "      var entry = { site: site || pendingSite || (current ? current.site : (context && context.site ? context.site : \"\")), location: pendingLocation || (context && context.location ? context.location : \"\"), deviceType: \"\", deviceName: \"\", ip: \"\", username: \"\", password: \"\", passwords: [], notes: \"\" };\n"
            + "      entries.push(entry); current = entry;\n"
            + "      if (pendingDevice) setDevice(entry, pendingDevice.deviceType, pendingDevice.deviceName);\n"
            + "      if (info) { setDevice(entry, info.deviceType, info.deviceName); (info.notes || []).forEach(function (n) { addNote(entry, n); }); if (info.location && !entry.location) entry.location = info.location; }\n"
            + "      pendingNotes.forEach(function (n) { addNote(entry, n); });\n"
            + "      pendingSite = \"\"; pendingDevice = null; pendingNotes = []; pendingLocation = \"\";\n"
            + "      return entry;\n"
            + "    }\n"
            + "    function attachEarlier(info, entry) {\n"
            + "      (info.earlierNotes || []).forEach(function (line) {\n"
            + "        var lineInfo = extractCandidateInfo(line);\n"
            + "        if (lineInfo.notes.length && !lineInfo.site) lineInfo.notes.forEach(function (n) { addNote(entry, n); });\n"
            + "        else addNote(entry, line);\n"
            + "        if (lineInfo.location && !entry.location) entry.location = lineInfo.location;\n"
            + "      });\n"
            + "    }\n"
            + "    anchors.forEach(function (anchor) {\n"
            + "      var prefix = text.slice(lastEnd, anchor.start);\n"
            + "      var slash = /^\\s*\\/\\s*(\\S+)\\s*/.exec(prefix);\n"
            + "      if (slash && current && !current.password && anchor.type !== \"user\") {\n"
            + "        addPasswords(current, splitPasswords(slash[1]));\n"
            + "        prefix = prefix.slice(slash[0].length);\n"
            + "      }\n"
            + "      var info = analyzePrefix(prefix);\n"
            + "      var siteCandidate = info.site || \"\";\n"
            + "      if (anchor.type === \"siteLabel\") {\n"
            + "        if (current) attachEarlier(info, current);\n"
            + "        if (siteCandidate) pendingNotes.push(siteCandidate);\n"
            + "      } else if (anchor.type === \"note\") {\n"
            + "        var noteText = anchor.label + \": \" + anchor.value;\n"
            + "        var isLocation = /^(idf|mdf|location)$/i.test(anchor.label);\n"
            + "        if (siteCandidate && (!current || siteCandidate.toLowerCase() !== current.site.toLowerCase())) {\n"
            + "          pendingSite = siteCandidate;\n"
            + "          if (info.deviceType) pendingDevice = info;\n"
            + "          pendingNotes.push(noteText);\n"
            + "          if (isLocation) pendingLocation = anchor.label.toUpperCase() === \"LOCATION\" ? anchor.value : anchor.label.toUpperCase() + \" \" + anchor.value;\n"
            + "          if (current) attachEarlier(info, current);\n"
            + "        } else if (current) {\n"
            + "          attachEarlier(info, current);\n"
            + "          addNote(current, noteText);\n"
            + "          if (isLocation && !current.location) current.location = /^(idf|mdf)$/i.test(anchor.label) ? anchor.label.toUpperCase() + \" \" + anchor.value : anchor.value;\n"
            + "        } else {\n"
            + "          pendingNotes.push(noteText);\n"
            + "          if (isLocation) pendingLocation = /^(idf|mdf)$/i.test(anchor.label) ? anchor.label.toUpperCase() + \" \" + anchor.value : anchor.value;\n"
            + "        }\n"
            + "      } else if (anchor.type === \"deviceLabel\") {\n"
            + "        if (siteCandidate) pendingSite = siteCandidate;\n"
            + "        if (current && !current.username && !current.password && !siteCandidate) setDevice(current, anchor.deviceType, anchor.deviceName);\n"
            + "        else pendingDevice = anchor;\n"
            + "        if (current) attachEarlier(info, current);\n"
            + "      } else if (anchor.type === \"user\") {\n"
            + "        var entry;\n"
            + "        if (current && !current.username && !siteCandidate && !pendingSite) {\n"
            + "          entry = current;\n"
            + "          attachEarlier(info, entry);\n"
            + "          setDevice(entry, info.deviceType, info.deviceName);\n"
            + "          (info.notes || []).forEach(function (n) { addNote(entry, n); });\n"
            + "          if (info.location && !entry.location) entry.location = info.location;\n"
            + "        } else {\n"
            + "          var previous = current;\n"
            + "          entry = newEntry(siteCandidate, info);\n"
            + "          if (previous && info.earlierNotes.length) attachEarlier(info, previous);\n"
            + "          else attachEarlier(info, entry);\n"
            + "        }\n"
            + "        entry.username = anchor.username;\n"
            + "        if (anchor.passwords && anchor.passwords.length) addPasswords(entry, anchor.passwords);\n"
            + "      } else if (anchor.type === \"devicePwd\" || anchor.type === \"pwd\") {\n"
            + "        var target;\n"
            + "        if (siteCandidate || !current || pendingSite) {\n"
            + "          var prev2 = current;\n"
            + "          target = newEntry(siteCandidate, info);\n"
            + "          if (prev2 && info.earlierNotes.length) attachEarlier(info, prev2); else attachEarlier(info, target);\n"
            + "        } else {\n";
    }
    private String html3() {
            return "          target = current;\n"
            + "          attachEarlier(info, target);\n"
            + "          setDevice(target, info.deviceType, info.deviceName);\n"
            + "          (info.notes || []).forEach(function (n) { addNote(target, n); });\n"
            + "          if (info.location && !target.location) target.location = info.location;\n"
            + "        }\n"
            + "        if (anchor.type === \"devicePwd\") {\n"
            + "          var hadPassword = !!target.password;\n"
            + "          setDevice(target, anchor.deviceType, anchor.deviceName);\n"
            + "          addPasswords(target, anchor.passwords);\n"
            + "          if (hadPassword) addNote(target, anchor.deviceName + \" password: \" + anchor.passwords.join(\" / \"));\n"
            + "        } else {\n"
            + "          addPasswords(target, anchor.passwords);\n"
            + "        }\n"
            + "      } else if (anchor.type === \"deviceIpPass\" || anchor.type === \"deviceIp\") {\n"
            + "        var target2;\n"
            + "        var attach = current && !siteCandidate && !pendingSite && !current.ip && (anchor.type === \"deviceIp\" || !current.password);\n"
            + "        if (attach) {\n"
            + "          target2 = current;\n"
            + "          attachEarlier(info, target2);\n"
            + "          (info.notes || []).forEach(function (n) { addNote(target2, n); });\n"
            + "        } else {\n"
            + "          var prev3 = current;\n"
            + "          target2 = newEntry(siteCandidate, info);\n"
            + "          if (prev3 && info.earlierNotes.length) attachEarlier(info, prev3); else attachEarlier(info, target2);\n"
            + "        }\n"
            + "        setDevice(target2, anchor.deviceType, anchor.deviceName);\n"
            + "        if (anchor.ip) target2.ip = anchor.ip;\n"
            + "        if (anchor.passwords) addPasswords(target2, anchor.passwords);\n"
            + "      } else if (anchor.type === \"ip\" || anchor.type === \"bareIp\") {\n"
            + "        if (siteCandidate && (!current || current.ip || siteCandidate.toLowerCase() !== current.site.toLowerCase())) {\n"
            + "          var prev4 = current;\n"
            + "          var ipEntry = newEntry(siteCandidate, info);\n"
            + "          if (prev4 && info.earlierNotes.length) attachEarlier(info, prev4); else attachEarlier(info, ipEntry);\n"
            + "          ipEntry.ip = anchor.ip;\n"
            + "        } else if (!current) {\n"
            + "          var firstIp = newEntry(siteCandidate, info);\n"
            + "          attachEarlier(info, firstIp);\n"
            + "          firstIp.ip = anchor.ip;\n"
            + "        } else {\n"
            + "          attachEarlier(info, current);\n"
            + "          setDevice(current, info.deviceType, info.deviceName);\n"
            + "          (info.notes || []).forEach(function (n) { addNote(current, n); });\n"
            + "          if (!current.ip) current.ip = anchor.ip;\n"
            + "          else if (current.ip !== anchor.ip) addNote(current, \"Additional IP: \" + anchor.ip);\n"
            + "        }\n"
            + "      }\n"
            + "      lastEnd = anchor.end;\n"
            + "    });\n"
            + "    var trailing = text.slice(lastEnd);\n"
            + "    var trailSlash = /^\\s*\\/\\s*(\\S+)\\s*/.exec(trailing);\n"
            + "    if (trailSlash && current && !current.password) { addPasswords(current, splitPasswords(trailSlash[1])); trailing = trailing.slice(trailSlash[0].length); }\n"
            + "    if (current && cleanValue(trailing)) {\n"
            + "      var trailInfo = analyzePrefix(trailing);\n"
            + "      attachEarlier(trailInfo, current);\n"
            + "      (trailInfo.notes || []).forEach(function (n) { addNote(current, n); });\n"
            + "      if (trailInfo.location && !current.location) current.location = trailInfo.location;\n"
            + "      if (trailInfo.site && trailInfo.site.toLowerCase() !== current.site.toLowerCase()) addNote(current, trailInfo.site);\n"
            + "      if (trailInfo.deviceType) setDevice(current, trailInfo.deviceType, trailInfo.deviceName);\n"
            + "    }\n"
            + "    var result = entries.filter(function (e) { return e.username || e.password || e.ip; });\n"
            + "    result.forEach(function (e) {\n"
            + "      if (!e.site) e.site = \"Imported Site\";\n"
            + "      if (!e.deviceType && e.deviceName) e.deviceType = inferDeviceType(e.deviceName);\n"
            + "      if (!e.passwords) e.passwords = splitPasswords(e.password);\n"
            + "      e.password = e.passwords.join(\" / \");\n"
            + "    });\n"
            + "    return result.length ? result : null;\n"
            + "  }\n"
            + "function parseBlock(lines, context) {\n"
            + "  var concatEntries = parseConcatenated(lines.join(\"\\n\"), context || {});\n"
            + "  if (concatEntries && concatEntries.length) { if (context) { context.site = concatEntries[concatEntries.length - 1].site; context.location = concatEntries[concatEntries.length - 1].location || context.location || \"\"; } return concatEntries; }\n"
            + "    var entries = [];\n"
            + "    var entry = { site: context.site || '', location: context.location || '', deviceType: '', deviceName: '', ip: '', username: '', password: '', notes: '' };\n"
            + "    var heading = '';\n"
            + "    var sawLabel = false;\n"
            + "    function flush() {\n"
            + "      var text = lines.join('\\n');\n"
            + "      if (!entry.ip) {\n"
            + "        var ips = findIps(text);\n"
            + "        if (ips.length === 1) entry.ip = ips[0];\n"
            + "      }\n"
            + "      if (!entry.site && heading) entry.site = heading;\n"
            + "      if (!entry.deviceType) entry.deviceType = inferDeviceType((entry.deviceName || '') + ' ' + text);\n"
            + "      if (isCredentialBlock(text, entry)) {\n"
            + "        entries.push({\n"
            + "          site: entry.site || 'Unknown Site', location: entry.location || '',\n"
            + "          deviceType: entry.deviceType || '', deviceName: entry.deviceName || '',\n"
            + "          ip: entry.ip || '', username: entry.username || '',\n"
            + "          password: entry.password || '', notes: entry.notes || ''\n"
            + "        });\n"
            + "      }\n"
            + "    }\n"
            + "    lines.forEach(function (raw) {\n"
            + "      var line = String(raw || '').trim();\n"
            + "      if (!line) return;\n"
            + "      if (/^(messages and calls are end-to-end encrypted|<media omitted>|image omitted|video omitted|audio omitted|document omitted|sticker omitted|gif omitted|this message was deleted|you deleted this message)/i.test(line)) return;\n"
            + "      var probe = { site: '', location: '', deviceName: '', ip: '', username: '', password: '', notes: '' };\n"
            + "      var wasLabel = applyLine(probe, line);\n"
            + "      var startsNewDevice = wasLabel && ((probe.ip && entry.ip && probe.ip !== entry.ip) ||\n"
        + siteVaultSeparator()
            + "        (probe.deviceName && entry.deviceName && probe.deviceName !== entry.deviceName && (entry.ip || entry.password)));\n"
            + "      if (startsNewDevice) {\n"
            + "        var keepSite = entry.site, keepLoc = entry.location;\n"
            + "        flush();\n"
            + "        entry = { site: keepSite, location: keepLoc, deviceType: '', deviceName: '', ip: '', username: '', password: '', notes: '' };\n"
            + "      }\n"
            + "      if (wasLabel) {\n"
            + "        sawLabel = true;\n"
            + "        Object.keys(probe).forEach(function (k) { if (probe[k]) entry[k] = probe[k]; });\n"
            + "      } else {\n"
            + "        var ips = findIps(line);\n"
            + "        if (ips.length && !entry.ip && line.length < 80) entry.ip = ips[0];\n"
            + "        else if (!sawLabel && !heading && line.length >= 2 && line.length <= 70 &&\n"
            + "                 !/[.!?]$/.test(line) && line.split(/\\s+/).length <= 8) {\n"
            + "          heading = cleanValue(line.replace(/^[-*#\\s]+/, ''));\n"
            + "        } else if (entry.password || entry.username) {\n"
            + "          entry.notes = (entry.notes ? entry.notes + ' ' : '') + line;\n"
            + "        }\n"
            + "      }\n"
            + "    });\n"
            + "    flush();\n"
            + "    if (entries.length) {\n"
            + "      context.site = entries[entries.length - 1].site;\n"
            + "      context.location = entries[entries.length - 1].location || context.location || '';\n"
            + "    } else if (heading && /\\b(site|customer|shop|branch|project)\\b/i.test(heading)) {\n"
            + "      context.site = heading.replace(/^(site|customer|shop|branch|project)\\s*[:\\-]?\\s*/i, '');\n"
            + "    }\n"
            + "    return entries;\n"
            + "  }\n"
            + "  function parseText(text) {\n"
            + "    var context = { site: '', location: '' };\n"
            + "    var out = [];\n"
            + "    splitMessages(text).forEach(function (lines) {\n"
            + "      out = out.concat(parseBlock(lines, context));\n"
            + "    });\n"
            + "    out.sort(function (a, b) { var x = String(a.site || \"\").toLowerCase(), y = String(b.site || \"\").toLowerCase(); if (x < y) return -1; if (x > y) return 1; return String(a.deviceType || \"\").localeCompare(String(b.deviceType || \"\")); });\n"
            + "    return dedupeEntries(out);\n"
            + "  }\n"
            + "  function parseCsvOriginal(text) {\n"
            + "    var rows = [], row = [], cell = '', quoted = false;\n"
            + "    var s = String(text || '').replace(/^\\uFEFF/, '');\n"
            + "    for (var i = 0; i < s.length; i++) {\n"
            + "      var c = s[i];\n"
            + "      if (quoted) {\n"
            + "        if (c === '\"') {\n"
            + "          if (s[i + 1] === '\"') { cell += '\"'; i++; } else quoted = false;\n"
            + "        } else cell += c;\n"
            + "      } else if (c === '\"') quoted = true;\n"
            + "      else if (c === ',') { row.push(cell); cell = ''; }\n"
            + "      else if (c === '\\n') { row.push(cell); rows.push(row); row = []; cell = ''; }\n"
            + "      else if (c !== '\\r') cell += c;\n"
            + "    }\n"
            + "    if (cell !== '' || row.length) { row.push(cell); rows.push(row); }\n"
            + "    rows = rows.filter(function (r) { return r.join('').trim(); });\n"
            + "    if (!rows.length) return [];\n"
            + "    var head = rows[0].map(function (h) { return h.trim().toLowerCase(); });\n"
            + "    function idx(names) {\n"
            + "      for (var j = 0; j < names.length; j++) {\n"
            + "        var k = head.indexOf(names[j]);\n"
            + "        if (k >= 0) return k;\n"
            + "      }\n"
            + "      return -1;\n"
            + "    }\n"
            + "    var col = {\n"
            + "      site: idx(['site name', 'site', 'customer', 'client', 'project']),\n"
            + "      location: idx(['location', 'address', 'area', 'city']),\n"
            + "      deviceType: idx(['device type', 'type']),\n"
            + "      deviceName: idx(['device name', 'device', 'camera', 'name']),\n"
            + "      ip: idx(['ip address', 'ip', 'host']),\n"
            + "      username: idx(['username', 'user name', 'user', 'login', 'id']),\n"
            + "      password: idx(['password', 'pass', 'pwd']),\n"
            + "      notes: idx(['notes', 'note', 'remarks'])\n"
            + "    };\n"
            + "    if (col.site < 0 && col.ip < 0 && col.password < 0) return parseText(text);\n"
            + "    var out = [];\n"
            + "    rows.slice(1).forEach(function (r) {\n"
            + "      function get(k) { return col[k] >= 0 ? cleanValue(r[col[k]] || '') : ''; }\n"
            + "      var e = {\n"
            + "        site: get('site') || 'Unknown Site', location: get('location'),\n"
            + "        deviceType: get('deviceType'), deviceName: get('deviceName'),\n"
            + "        ip: findIps(get('ip'))[0] || get('ip'), username: get('username'),\n"
            + "        password: get('password'), notes: get('notes')\n"
            + "      };\n"
            + "      if (/^example site/i.test(e.site)) return;\n"
            + "      if (e.site !== 'Unknown Site' || e.ip || e.username || e.password) out.push(e);\n"
            + "    });\n"
            + "    return dedupeEntries(out);\n"
            + "  }\n"
            + "  function parseImport(text, filename) {\n"
            + "    if (/\\.csv$/i.test(filename || '') || /^[^,\\n]*(site name|ip address|username|password)[^,\\n]*,/im.test(String(text || '').split('\\n')[0] || '')) {\n"
            + "      return parseCsv(text);\n"
            + "    }\n"
            + "    return parseText(text);\n"
            + "  }\n"
            + "\n"
            + "  function isZipBuffer(buf) {\n"
            + "    var b = new Uint8Array(buf);\n"
            + "    return b.length > 4 && b[0] === 0x50 && b[1] === 0x4b && (b[2] === 3 || b[2] === 5 || b[2] === 7);\n"
            + "  }\n"
            + "  function decodeUtf8(bytes) {\n"
            + "    var t = new TextDecoder(\"utf-8\").decode(bytes);\n"
            + "    return t.charCodeAt(0) === 0xfeff ? t.slice(1) : t;\n"
            + "  }\n"
            + "  async function inflateRaw(bytes) {\n"
            + "    if (typeof DecompressionStream === \"undefined\") throw new Error(\"To open ZIP files, update the app / use a newer browser.\");\n"
            + "    var stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream(\"deflate-raw\"));\n"
            + "    return new Uint8Array(await new Response(stream).arrayBuffer());\n"
            + "  }\n"
            + "  async function unzipEntries(buf) {\n"
            + "    if (!isZipBuffer(buf)) throw new Error(\"This does not look like a ZIP file.\");\n"
            + "    var view = new DataView(buf); var bytes = new Uint8Array(buf);\n"
            + "    var eocd = -1;\n"
            + "    for (var i = buf.byteLength - 22; i >= Math.max(0, buf.byteLength - 65557); i--) {\n"
            + "      if (view.getUint32(i, true) === 0x06054b50) { eocd = i; break; }\n"
            + "    }\n"
            + "    if (eocd < 0) throw new Error(\"The ZIP file is damaged (end record not found).\");\n"
            + "    var count = view.getUint16(eocd + 10, true);\n"
            + "    var offset = view.getUint32(eocd + 16, true);\n"
            + "    var entries = [];\n"
            + "    for (var n = 0; n < count; n++) {\n"
            + "      if (view.getUint32(offset, true) !== 0x02014b50) break;\n"
            + "      var method = view.getUint16(offset + 10, true);\n"
            + "      var compSize = view.getUint32(offset + 20, true);\n"
            + "      var size = view.getUint32(offset + 24, true);\n"
            + "      var nameLen = view.getUint16(offset + 28, true);\n"
            + "      var extraLen = view.getUint16(offset + 30, true);\n"
            + "      var commentLen = view.getUint16(offset + 32, true);\n"
            + "      var localOffset = view.getUint32(offset + 42, true);\n"
            + "      var name = decodeUtf8(bytes.slice(offset + 46, offset + 46 + nameLen));\n"
            + "      entries.push({ name: name, method: method, compSize: compSize, size: size, localOffset: localOffset });\n"
            + "      offset += 46 + nameLen + extraLen + commentLen;\n"
            + "    }\n"
            + "    for (var ei = 0; ei < entries.length; ei++) entries[ei].data = await readZipEntry(bytes, view, entries[ei]);\n"
            + "  return entries;\n"
            + "}\n"
            + "async function readZipEntry(bytes, view, e) {\n"
            + "  if (e.size > 20971520) throw new Error(\"The chat file is too large (over 20 MB).\");\n"
            + "  var lo = e.localOffset;\n"
            + "  if (view.getUint32(lo, true) !== 0x04034b50) throw new Error(\"The ZIP file is damaged.\");\n"
            + "  var start = lo + 30 + view.getUint16(lo + 26, true) + view.getUint16(lo + 28, true);\n"
            + "  var data = bytes.slice(start, start + e.compSize);\n"
            + "  var raw = e.method === 0 ? data : (e.method === 8 ? await inflateRaw(data) : null);\n"
            + "  if (!raw) throw new Error(\"Unsupported ZIP compression type: \" + e.method);\n"
            + "  return raw;\n"
            + "}\n"
            + "async function extractZipText(buf) {\n"
            + "  var entries = await unzipEntries(buf);\n"
            + "  var texts = entries.filter(function (e) { return /\\.(txt|csv)$/i.test(e.name) && e.name.indexOf(\"__MACOSX\") !== 0; });\n"
            + "    if (!texts.length) throw new Error(\"No chat .txt file found inside the ZIP. Select a WhatsApp export ZIP.\");\n"
            + "    texts.sort(function (a, b) {\n"
            + "      var score = function (e) { return /_chat\\.txt$/i.test(e.name) ? 0 : (/whatsapp.*\\.txt$/i.test(e.name) ? 1 : 2); };\n"
            + "      return score(a) - score(b) || b.size - a.size;\n"
            + "    });\n"
            + "    var chosen = texts[0].name.toLowerCase().indexOf(\"_chat\") >= 0 || texts.length === 1 ? [texts[0]] : texts;\n"
            + "    var parts = [];\n"
            + "    for (var c = 0; c < chosen.length; c++) parts.push(decodeUtf8(chosen[c].data));\n"
            + "  return parts.join(String.fromCharCode(10));\n"
            + "  }\n"
            + "  function decodeXmlEntities(s) {\n"
            + "  return String(s || \"\").replace(/&lt;/g, \"<\").replace(/&gt;/g, \">\").replace(/&quot;/g, \"\\\"\").replace(/&apos;/g, \"\\u0027\").replace(/&#x([0-9a-fA-F]+);/g, function (m, h) { return String.fromCharCode(parseInt(h, 16)); }).replace(/&#(\\d+);/g, function (m, d) { return String.fromCharCode(parseInt(d, 10)); }).replace(/&amp;/g, \"&\");\n"
            + "}\n"
            + "function xmlAttr(tag, name) {\n"
            + "  var escaped = name.replace(/:/g, \"\\\\:\");\n"
            + "  var m = new RegExp(escaped + \"\\\\s*=\\\\s*\\\"([^\\\"]*)\\\"\").exec(tag) || new RegExp(escaped + \"\\\\s*=\\\\s*\\\\u0027([^\\\\u0027]*)\\\\u0027\").exec(tag);\n"
            + "  return m ? decodeXmlEntities(m[1]) : \"\";\n"
            + "}\n"
            + "function parseSharedStrings(xml) {\n"
            + "  var out = [];\n"
            + "  if (!xml) return out;\n"
            + "  var re = /<si\\b[^>]*>([\\s\\S]*?)<\\/si>/g, m;\n"
            + "  while ((m = re.exec(xml)) !== null) {\n"
            + "    var parts = [], tre = /<t\\b[^>]*>([\\s\\S]*?)<\\/t>/g, t;\n"
            + "    while ((t = tre.exec(m[1])) !== null) parts.push(decodeXmlEntities(t[1]));\n"
            + "    out.push(parts.join(\"\"));\n"
            + "  }\n"
            + "  return out;\n"
            + "}\n"
            + "function columnIndex(ref) {\n"
            + "  var letters = /^[A-Z]+/i.exec(ref || \"\");\n"
            + "  if (!letters) return -1;\n"
            + "  var n = 0, s = letters[0].toUpperCase();\n"
            + "  for (var i = 0; i < s.length; i++) n = n * 26 + (s.charCodeAt(i) - 64);\n"
            + "  return n - 1;\n"
            + "}\n"
            + "function parseSheetRows(xml, shared) {\n"
            + "  var rows = [];\n"
            + "  var rowRe = /<row\\b[^>]*>([\\s\\S]*?)<\\/row>/g, rm;\n"
            + "  while ((rm = rowRe.exec(xml || \"\")) !== null) {\n"
            + "    var row = [], cellRe = /<c\\b([^>]*?)(?:\\/>|>([\\s\\S]*?)<\\/c>)/g, cm;\n"
            + "    while ((cm = cellRe.exec(rm[1])) !== null) {\n"
            + "      var attrs = cm[1], inner = cm[2] || \"\";\n"
            + "      var idx = columnIndex(xmlAttr(attrs, \"r\"));\n"
            + "      if (idx < 0) idx = row.length;\n"
            + "      var type = xmlAttr(attrs, \"t\"), value = \"\";\n"
            + "      if (type === \"inlineStr\" || /<is\\b/.test(inner)) {\n"
            + "        var parts = [], tre = /<t\\b[^>]*>([\\s\\S]*?)<\\/t>/g, t;\n"
            + "        while ((t = tre.exec(inner)) !== null) parts.push(decodeXmlEntities(t[1]));\n"
            + "        value = parts.join(\"\");\n"
            + "      } else {\n"
            + "        var vm = /<v\\b[^>]*>([\\s\\S]*?)<\\/v>/.exec(inner);\n"
        + siteVaultSeparator()
            + "        if (vm) value = decodeXmlEntities(vm[1]);\n"
            + "        if (type === \"s\") value = shared[parseInt(value, 10)] || \"\";\n"
            + "        else if (type === \"b\") value = value === \"1\" ? \"TRUE\" : \"FALSE\";\n"
            + "        else if (/^\\d+\\.0+$/.test(value)) value = value.replace(/\\.0+$/, \"\");\n"
            + "      }\n"
            + "      row[idx] = String(value == null ? \"\" : value).trim();\n"
            + "    }\n"
            + "    if (row.some(function (c) { return cleanValue(c); })) rows.push(row);\n"
            + "  }\n"
            + "  return rows;\n"
            + "}\n"
            + "function headerField(cell){\n"
            + "  var h=cleanValue(cell).toLowerCase().replace(/[^a-z0-9]+/g,' ').trim();\n"
            + "  if(!h)return '';\n"
            + "  var map={'s no':'','sr no':'','serial':'','serial no':'','no':'','section':'section','area':'section','zone':'section','site':'site','site name':'site','site location':'site','site location name':'site','location':'site','location name':'site','branch':'site','branch name':'site','building':'site','system device':'deviceType','system':'deviceType','device':'deviceType','device type':'deviceType','system type':'deviceType','equipment':'deviceType','device name':'deviceName','name':'deviceName','username':'username','user name':'username','user':'username','login':'username','login id':'username','user id':'username','password':'password','passwords':'password','password s':'password','pass':'password','pwd':'password','extra notes idf ip':'notes','extra notes':'notes','notes':'notes','note':'notes','remarks':'notes','comment':'notes','ip':'ip','ip address':'ip','idf ip':'ip','gateway':'gateway','subnet':'subnet','subnet mask':'subnet','port':'port'};\n"
            + "  if(Object.prototype.hasOwnProperty.call(map,h))return map[h];\n"
            + "  if(h.indexOf('password')>=0||h.indexOf('pwd')>=0)return 'password';\n"
            + "  if(h.indexOf('user')>=0||h.indexOf('login')>=0)return 'username';\n"
            + "  if(h.indexOf('notes')>=0||h.indexOf('remark')>=0||h.indexOf('comment')>=0)return 'notes';\n"
            + "  if(h.indexOf('site')>=0||h.indexOf('location')>=0||h.indexOf('branch')>=0)return 'site';\n"
            + "  if(h.indexOf('section')>=0)return 'section';\n"
            + "  if(h.indexOf('device')>=0||h.indexOf('system')>=0||h.indexOf('equipment')>=0)return 'deviceType';\n"
            + "  if(h.indexOf('gateway')>=0)return 'gateway';\n"
            + "  if(h.indexOf('subnet')>=0)return 'subnet';\n"
            + "  if(h.indexOf('ip')>=0)return 'ip';\n"
            + "  if(h.indexOf('port')>=0)return 'port';\n"
            + "  return '';\n"
            + "}\n"
            + "function rowsToEntries(rows,sheetName){\n"
            + "  rows=(rows||[]).filter(function(r){return r&&r.some(function(c){return cleanValue(c).trim()!=='';});});\n"
            + "  if(!rows.length)return [];\n"
            + "  var headerIdx=-1,fields=null;\n"
            + "  for(var i=0;i<Math.min(rows.length,10);i++){\n"
            + "    var f=rows[i].map(headerField);\n"
            + "    var known=f.filter(Boolean);\n"
            + "    if(known.length>=2&&(known.indexOf('username')>=0||known.indexOf('password')>=0||known.indexOf('site')>=0)){headerIdx=i;fields=f;break;}\n"
            + "  }\n"
            + "  var out=[],lastSite='',currentSection='';\n"
            + "  var start=headerIdx>=0?headerIdx+1:0;\n"
            + "  for(var r=start;r<rows.length;r++){\n"
            + "    var row=rows[r],e={site:'',section:'',deviceType:'',deviceName:'',ip:'',username:'',password:'',notes:'',gateway:'',subnet:'',port:''};\n"
            + "    if(fields){fields.forEach(function(fld,idx){if(fld&&e[fld]==='')e[fld]=cleanValue(row[idx]).trim();});}\n"
            + "    else{var pos=['site','deviceType','ip','username','password','notes'];pos.forEach(function(fld,idx){e[fld]=cleanValue(row[idx]).trim();});}\n"
            + "    var known2=row.map(headerField).filter(Boolean);\n"
            + "    if(known2.length>=3&&(known2.indexOf('username')>=0||known2.indexOf('password')>=0))continue;\n"
            + "    var nonEmpty=row.filter(function(c){return cleanValue(c).trim()!=='';}).length;\n"
            + "    if(!e.username&&!e.password&&!e.ip&&!e.deviceType&&nonEmpty<=2&&(e.section||e.site)){\n"
            + "      currentSection=e.section||e.site;continue;\n"
            + "    }\n"
            + "    if(!e.site&&lastSite)e.site=lastSite;\n"
            + "    if(e.site)lastSite=e.site;\n"
            + "    if(!e.section&&currentSection)e.section=currentSection;\n"
            + "    if(!e.site&&e.section)e.site=e.section;\n"
            + "    if(!e.username&&!e.password&&!e.ip)continue; if(/example/i.test(e.site)||e.password==='****')continue;\n"
            + "    if(!e.site)e.site=cleanValue(sheetName)||'Imported';\n"
            + "    var notes=e.notes;\n"
            + "    if(e.section&&notes.indexOf(e.section)<0)notes=e.section+(notes?' · '+notes:'');\n"
            + "    out.push({site:e.site,location:e.section,deviceType:e.deviceType,deviceName:e.deviceName,ip:e.ip,username:e.username,password:e.password,passwords:splitPasswords(e.password),notes:notes,gateway:e.gateway,subnet:e.subnet,port:e.port,source:cleanValue(sheetName)});\n"
            + "  }\n"
            + "  return dedupeEntries(out);\n"
            + "}\n"
            + "async function parseXlsx(buf) {\n"
            + "  var zipEntries = await unzipEntries(buf);\n"
            + "  var byName = {};\n"
            + "  zipEntries.forEach(function (e) { byName[e.name.toLowerCase()] = e; });\n"
            + "  function textOf(name) { var e = byName[name.toLowerCase()]; return e ? decodeUtf8(e.data) : \"\"; }\n"
            + "  var shared = parseSharedStrings(textOf(\"xl/sharedStrings.xml\"));\n"
            + "  var relMap = {}, relsXml = textOf(\"xl/_rels/workbook.xml.rels\");\n"
            + "  var relRe = /<Relationship\\b[^>]*>/g, rel;\n"
            + "  while ((rel = relRe.exec(relsXml)) !== null) relMap[xmlAttr(rel[0], \"Id\")] = xmlAttr(rel[0], \"Target\");\n"
            + "  var sheets = [], workbookXml = textOf(\"xl/workbook.xml\");\n"
            + "  var sheetRe = /<sheet\\b[^>]*>/g, sm;\n"
            + "  while ((sm = sheetRe.exec(workbookXml)) !== null) {\n"
            + "    var target = relMap[xmlAttr(sm[0], \"r:id\")] || relMap[xmlAttr(sm[0], \"id\")] || \"\";\n"
            + "    if (!target) continue;\n"
            + "    target = target.replace(/^\\//, \"\").replace(/^xl\\//, \"\");\n"
            + "    if (target.indexOf(\"../\") === 0) target = target.replace(/^(\\.\\.\\/)+/, \"\");\n"
            + "    sheets.push({ name: xmlAttr(sm[0], \"name\"), path: \"xl/\" + target });\n"
            + "  }\n"
            + "  if (!sheets.length) {\n"
            + "    sheets = zipEntries.filter(function (e) { return /^xl\\/worksheets\\/[^\\/]+\\.xml$/i.test(e.name); }).sort(function (a, b) { return a.name.localeCompare(b.name); }).map(function (e) { return { name: \"\", path: e.name }; });\n"
            + "  }\n"
            + "  var all = [];\n"
            + "  sheets.forEach(function (sheet) {\n"
            + "    var xml = textOf(sheet.path);\n"
            + "    if (xml) all = all.concat(rowsToEntries(parseSheetRows(xml, shared), sheet.name));\n"
            + "  });\n"
            + "  if (!all.length) throw new Error(\"No site entries found in the Excel file. Check the columns: Site, Device, Username, Password, IP.\");\n"
            + "  all = dedupeEntries(all);\n"
            + "  all.sort(function (a, b) { return a.site.localeCompare(b.site) || a.deviceType.localeCompare(b.deviceType); });\n"
            + "  return all;\n"
            + "}\n"
            + "async function parseZipImport(buf) {\n"
            + "  var zipEntries = await unzipEntries(buf);\n"
            + "  var all = [];\n"
            + "  for (var i = 0; i < zipEntries.length; i++) {\n"
            + "    var e = zipEntries[i];\n"
            + "    if (/\\.xlsx$/i.test(e.name) || /\\.xlsm$/i.test(e.name)) {\n"
            + "      var data = e.data;\n"
            + "      all = all.concat(await parseXlsx(data.buffer.slice(data.byteOffset, data.byteOffset + data.byteLength)));\n"
            + "    }\n"
            + "  }\n"
            + "  var hasText = zipEntries.some(function (e) { return /\\.(txt|csv)$/i.test(e.name) || /chat/i.test(e.name); });\n"
            + "  if (hasText) {\n"
            + "    var text = await extractZipText(buf);\n"
            + "    if (cleanValue(text)) all = all.concat(parseImport(text, \"chat.txt\"));\n"
            + "  }\n"
            + "  if (!all.length) throw new Error(\"No site entries found in the ZIP. Check the WhatsApp chat .txt, CSV or Excel .xlsx file.\");\n"
            + "  all = dedupeEntries(all);\n"
            + "  all.sort(function (a, b) { return a.site.localeCompare(b.site) || a.deviceType.localeCompare(b.deviceType); });\n"
            + "  return all;\n"
            + "}\n"
            + "\n"
            + "  function deviceTypeFromText(t) {\n"
            + "    var x = String(t || '').toLowerCase();\n"
            + "    if (/biostar|bio-star/.test(x)) return 'Access Control (Biostar)';\n"
            + "    if (/ivms|i-vms/.test(x)) return 'VMS (iVMS)';\n"
            + "    if (/anpr/.test(x)) return 'ANPR';\n"
            + "    if (/ssm|smartpss|security user/.test(x)) return 'ACS';\n"
            + "    if (/access control|acs|door|biometric|fingerprint|zkteco|zk/.test(x)) return 'Access Control';\n"
            + "    if (/(^|[^a-z])nvr([^a-z]|$)/.test(typeof x!=='undefined'?x:t)) return 'NVR';\n"
            + "    if (/dvr/.test(x)) return 'DVR';\n"
            + "    if (/xvr/.test(x)) return 'XVR';\n"
            + "    if (/vms|cms|hikcentral|milestone|genetec/.test(x)) return 'VMS';\n"
            + "    if (/camera|ipc|ptz/.test(x)) return 'Camera';\n"
            + "    if (/server|pc|computer|workstation/.test(x)) return 'Server/PC';\n"
            + "    if (/router|switch|firewall|gateway/.test(x)) return 'Network';\n"
            + "    return '';\n"
            + "  }\n"
            + "  function isHeaderOrSection(t) {\n"
            + "    var x = String(t || '').trim().toLowerCase();\n"
            + "    if (!x) return true;\n"
            + "    if (/^(category|site|site name|device|device type|type|username|user name|user|password|pass|ip|ip address|address|host|notes?|description|location|name|s\\.?\\s?no|serial|model)$/.test(x)) return true;\n"
            + "    if (/alphabetical sections|general admin|master passwords?|admin master|section\\s*\\(?[a-z]\\s*-\\s*[a-z]\\)?/.test(x)) return true;\n"
            + "    return false;\n"
            + "  }\n"
            + "  function fakeSiteType(site) {\n"
            + "    var raw = String(site || '').trim();\n"
            + "    var inner = raw.replace(/^\\(|\\)$/g, '').trim();\n"
            + "    if (/^\\(.*\\)$/.test(raw)) return deviceTypeFromText(inner) || 'Device';\n"
            + "    if (/access control device details/i.test(raw)) return 'Access Control';\n"
            + "    if (/server room/i.test(raw)) return 'Server/PC';\n"
            + "    if (isHeaderOrSection(raw)) return 'Section';\n"
            + "    if (/^(nvr|dvr|xvr|biostar|ivms|anpr( sw)?|acs|access control|vms|camera|server room)$/i.test(inner)) return deviceTypeFromText(inner);\n"
            + "    return '';\n"
            + "  }\n"
            + "  function validIp(v) {\n"
            + "    var m = String(v || '').trim().match(/^(\\d{1,3})\\.(\\d{1,3})\\.(\\d{1,3})\\.(\\d{1,3})(:\\d+)?$/);\n"
            + "    if (!m) return '';\n"
            + "    for (var i = 1; i <= 4; i++) if (Number(m[i]) > 255) return '';\n"
            + "    return m[1] + '.' + m[2] + '.' + m[3] + '.' + m[4];\n"
            + "  }\n"
            + "  function fixVaultEntries(list) {\n"
            + "    var out = [], lastSite = '', category = '';\n"
            + "    (list || []).forEach(function(e) {\n"
            + "      if (!e) return;\n"
            + "      var site = String(e.site || '').trim();\n"
            + "      var user = String(e.username || '').trim();\n"
            + "      var pass = String(e.password || '').trim();\n"
            + "      var ipRaw = String(e.ip || '').trim();\n"
            + "      if (isHeaderOrSection(site) && (isHeaderOrSection(user) || /^\\d+$/.test(user) || !pass)) {\n"
            + "        if (!isHeaderOrSection(site) || /alphabetical|general admin|master/i.test(site)) category = site;\n"
            + "        if (/alphabetical|general admin|master/i.test(site)) category = site;\n"
            + "        return;\n"
            + "      }\n"
            + "      if (/^(username|user|password|ip|ip address)$/i.test(user) && /^(password|username|ip)$/i.test(pass)) return;\n"
            + "      var fake = fakeSiteType(site);\n"
            + "      var dtype = String(e.deviceType || '').trim();\n"
            + "      if (fake && fake !== 'Section') {\n"
            + "        if (!dtype || /^device$/i.test(dtype)) dtype = fake;\n"
            + "        site = lastSite;\n"
            + "      } else if (fake === 'Section') {\n"
            + "        category = String(e.site || '').trim();\n"
            + "        return;\n"
            + "      }\n"
            + "      var paren = String(e.site || '').match(/\\(([^)]+)\\)/);\n"
            + "      if (paren) {\n"
            + "        var pt = deviceTypeFromText(paren[1]);\n"
            + "        if (pt && (!dtype || /^device$/i.test(dtype))) dtype = pt;\n"
            + "        if (site) site = site.replace(/\\s*\\([^)]+\\)\\s*/g, ' ').trim() || lastSite;\n"
            + "      }\n"
            + "      if (!dtype || /^device$/i.test(dtype)) dtype = deviceTypeFromText(site + ' ' + user + ' ' + (e.notes || '')) || dtype || 'Device';\n"
            + "      var ip = validIp(ipRaw);\n"
            + "      if (!ip && ipRaw) {\n"
            + "        if (/\\s/.test(user) || deviceTypeFromText(user)) {\n"
            + "          var ut = deviceTypeFromText(user);\n"
            + "          if (ut && (!dtype || /^device$/i.test(dtype))) dtype = ut;\n"
            + "          user = ipRaw;\n"
            + "        } else if (!user) user = ipRaw;\n"
            + "        ip = '';\n"
            + "      }\n"
            + "      if (site && !fakeSiteType(site)) lastSite = site;\n"
            + "      if (!site) site = lastSite;\n"
            + "      e.site = site; e.username = user; e.password = pass; e.ip = ip; e.deviceType = dtype;\n"
            + "      if (category && !e.category) e.category = category;\n"
            + "      if (e.site || e.username || e.password || e.ip) out.push(e);\n"
            + "    });\n"
            + "    return out;\n"
            + "  }\n"
            + "\n";
    }
    private String html4() {
            return "  function maskPass(p){p=cleanValue(p);if(!p)return '—';var n=Math.min(Math.max(p.length,4),12);var out='';for(var i=0;i<n;i++)out+='•';return out;}\n"
            + "function parseCsv(text){var lines=String(text||'').split(String.fromCharCode(10));for(var i=0;i<Math.min(lines.length,10);i++){var cells=lines[i].split(',');var known=cells.map(headerField).filter(Boolean);if(known.length>=2&&(known.indexOf('username')>=0||known.indexOf('password')>=0))return rowsToEntries(lines.map(function(l){return l.split(',');}),'');}return parseCsvOriginal(text);}\n"
            + "\n"
            + "function csvRowsV2(text){var rows=[],row=[],cell=\"\",q=false,s=String(text||\"\"),DQ=String.fromCharCode(34),NL=String.fromCharCode(10),CR=String.fromCharCode(13);if(s.charCodeAt(0)===0xfeff)s=s.slice(1);for(var i=0;i<s.length;i++){var c=s[i];if(q){if(c===DQ){if(s[i+1]===DQ){cell+=DQ;i++;}else q=false;}else cell+=c;}else if(c===DQ)q=true;else if(c===\",\"){row.push(cell);cell=\"\";}else if(c===NL){row.push(cell);rows.push(row);row=[];cell=\"\";}else if(c!==CR)cell+=c;}if(cell!==\"\"||row.length){row.push(cell);rows.push(row);}return rows.filter(function(r){return r.join(\"\").trim();});}function parseCsv(text){var rows=csvRowsV2(text),hi=-1;for(var i=0;i<Math.min(rows.length,10);i++){var f=rows[i].map(headerField),k=f.filter(Boolean).length;if(k>=2&&(f.indexOf(\"username\")>=0||f.indexOf(\"password\")>=0)){hi=i;break;}}var low=String(text||\"\").toLowerCase(),user=low.indexOf(\"password(s)\")>=0||low.indexOf(\"site / location\")>=0||low.indexOf(\"system / device\")>=0||low.indexOf(\"extra notes\")>=0;if(hi>0||user)return rowsToEntries(rows);return parseCsvOriginal(text);}\n"
            + "var api = {maskPass:maskPass,headerField:headerField,rowsToEntries:rowsToEntries,\n"
            + "    encryptJson: encryptJson, decryptJson: decryptJson,\n"
            + "    parseText: parseText, rowsToEntries: rowsToEntries, fixVaultEntries: fixVaultEntries, parseCsv: parseCsv, parseImport: parseImport, stripWhatsAppHeader: stripWhatsAppHeader, extractZipText: extractZipText, parseXlsx: parseXlsx, parseZipImport: parseZipImport, parseConcatenated: parseConcatenated, rowsToEntries: rowsToEntries, isZipBuffer: isZipBuffer,\n"
            + "    dedupeEntries: dedupeEntries, entryKey: entryKey, validIp: validIp,\n"
            + "    ITERATIONS: ITERATIONS\n"
            + "  };\n"
            + "  if (typeof window !== 'undefined') window.NetvoraVault = api;\n"
            + "  if (typeof module !== 'undefined' && module.exports) module.exports = api;\n"
            + "  if (typeof document === 'undefined' || !document.body) return;\n"
            + "\n"
            + "  /* ---------------- UI ---------------- */\n"
            + "\n"
            + "  var state = {\n"
            + "    pin: null, entries: [], preview: [], shared: [], sharedSearch: '', searchQuery: '',\n"
            + "    shown: {}, lockTimer: null, editingId: null\n"
            + "  };\n"
            + "  function el(id) { return document.getElementById(id); }\n"
            + "  function esc(s) {\n"
            + "    return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')\n"
            + "      .replace(/>/g, '&gt;').replace(/\"/g, '&quot;').replace(/'/g, '&#39;');\n"
            + "  }\n"
            + "  function uid() {\n"
            + "    return 'v' + Date.now().toString(36) + Math.random().toString(36).slice(2, 9);\n"
            + "  }\n"
            + "  function status(msg, ok) {\n"
            + "    var n = el('nvStatus');\n"
            + "    if (n) n.innerHTML = '<span style=\"color:' + (ok === false ? '#f87171' : '#22c55e') + '\">' + esc(msg) + '</span>';\n"
            + "  }\n"
            + "  function touchLockTimer() {\n"
            + "    if (state.lockTimer) clearTimeout(state.lockTimer);\n"
            + "    if (state.pin) state.lockTimer = setTimeout(function () { lockVault('Auto-lock: 5 minutes have passed.'); }, AUTO_LOCK_MS);\n"
            + "  }\n"
            + "  function storedEnvelope() {\n"
            + "    try {\n"
            + "      var raw = localStorage.getItem(VAULT_KEY);\n"
            + "      return raw ? JSON.parse(raw) : null;\n"
            + "    } catch (e) { return null; }\n"
            + "  }\n"
            + "  function syncPortalFromVault() {\n"
            + "    /* Every vault save (manual add, Excel/CSV import, shared import, edit)\n"
            + "       also syncs Site Portal: portal site is created or missing details are\n"
            + "       filled, so sites never have to be made twice. Merge-only in the\n"
            + "       portal; collected camera data is never overwritten. Passwords are\n"
            + "       not copied to the portal plain record. */\n"
            + "    try {\n"
            + "      var api = window.AinViewNvrCompare;\n"
            + "      if (api && api.createSitesFromVault && !window.__ainviewSyncing) {\n"
            + "        window.__ainviewLastVaultSync = api.createSitesFromVault(state.entries);\n"
            + "        return window.__ainviewLastVaultSync;\n"
            + "      }\n"
            + "    } catch (e) {}\n"
            + "    return null;\n"
            + "  }\n"
            + "  function syncStatusText() {\n"
            + "    var r = window.__ainviewLastVaultSync;\n"
            + "    if (!r) return '';\n"
            + "    return ' Site Portal synced: ' + r.created.length + ' site(s) created, ' +\n"
            + "      r.updated.length + ' updated.';\n"
            + "  }\n"
            + "  async function persist() {\n"
            + "    if (!state.pin) throw new Error('The vault is locked.');\n"
            + "    var env = await encryptJson(state.pin, { entries: state.entries }, 'netvora-vault');\n"
            + "    localStorage.setItem(VAULT_KEY, JSON.stringify(env));\n"
            + "    touchLockTimer();\n"
            + "    syncPortalFromVault();\n"
            + "  }\n"
            + "  async function addEntries(newEntries) {\n"
            + "    if (!state.pin) throw new Error('The vault is locked.');\n"
            + "    var existing = {};\n"
            + "    state.entries.forEach(function (e) { existing[entryKey(e)] = 1; });\n"
            + "    var added = 0, skipped = 0;\n"
            + "    (newEntries || []).forEach(function (raw) {\n"
            + "      var e = normalizeEntry(Object.assign({}, raw, { id: uid(), updatedAt: new Date().toISOString() }));\n"
            + "      if (!e.site || /^unknown site$/i.test(e.site)) { skipped++; return; }\n"
            + "      if (existing[entryKey(e)]) { skipped++; return; }\n"
            + "      existing[entryKey(e)] = 1;\n"
            + "      state.entries.push(e);\n"
            + "      added++;\n"
            + "    });\n"
            + "    if (added) await persist(); else syncPortalFromVault();\n"
            + "    renderEntries();\n"
            + "    return { added: added, skipped: skipped, sync: window.__ainviewLastVaultSync || null };\n"
            + "  }\n"
            + "  function siteKeyOf(name) { return String(name || '').trim().toLowerCase().replace(/\\s+/g, ' '); }\n"
            + "  async function ensureSiteEntry(name, location) {\n"
            + "    /* Portal -> vault: make sure the site exists in the vault (name/location\n"
            + "       only, no password). Existing vault entries are left untouched except\n"
            + "       an empty location is filled. */\n"
            + "    if (!state.pin || !name) return null;\n"
            + "    var key = siteKeyOf(name), found = null, dirty = false;\n"
            + "    state.entries.forEach(function (e) {\n"
            + "      if (siteKeyOf(e.site) === key) {\n"
            + "        found = e;\n"
            + "        if (!e.location && location) { e.location = location; dirty = true; }\n"
            + "      }\n"
            + "    });\n"
            + "    if (!found) {\n"
            + "      state.entries.push(normalizeEntry({ site: name, location: location || '',\n"
            + "        notes: 'Created from Site Portal. Add username/password here in Site Vault.',\n"
            + "        updatedAt: new Date().toISOString() }));\n"
            + "      dirty = true;\n"
            + "    }\n"
            + "    if (dirty) await persist();\n"
            + "    return { created: !found, updated: dirty && !!found };\n"
            + "  }\n"
            + "  async function renameSiteEntries(oldName, newName, location) {\n"
            + "    if (!state.pin || !oldName || !newName) return null;\n"
            + "    var key = siteKeyOf(oldName), changed = 0;\n"
            + "    state.entries.forEach(function (e) {\n"
            + "      if (siteKeyOf(e.site) === key) {\n"
            + "        e.site = newName;\n"
            + "        if (!e.location && location) e.location = location;\n"
            + "        changed++;\n"
            + "      }\n"
            + "    });\n"
            + "    if (changed) { await persist(); return { renamed: changed }; }\n"
            + "    return ensureSiteEntry(newName, location);\n"
            + "  }\n"
            + "  function lockVault(msg) {\n"
            + "    state.pin = null; state.entries = []; state.preview = []; state.shown = {}; state.editingId = null; state.searchQuery = ''; state.sharedSearch = '';\n"
            + "    var _sb = el('nvVaultSearch'); if (_sb) _sb.value = '';\n"
            + "    if (state.lockTimer) clearTimeout(state.lockTimer);\n"
            + "    renderVault();\n"
            + "    if (msg) status(msg, true);\n"
            + "  }\n"
            + "  async function setPin() {\n"
            + "    var pin = el('nvNewPin').value, pin2 = el('nvNewPin2').value;\n"
            + "    if (!pin || pin.length < 4) { status('Use a PIN of at least 4 characters. 6 digits is better.', false); return; }\n"
            + "    if (pin !== pin2) { status('The two PINs do not match.', false); return; }\n"
            + "    state.pin = pin; state.entries = [];\n"
            + "    try {\n"
            + "      await persist();\n"
            + "      el('nvNewPin').value = ''; el('nvNewPin2').value = '';\n"
            + "      renderVault();\n"
            + "      status('Site Vault created. Remember your PIN — if you forget it, the data cannot be recovered.', true);\n"
            + "    } catch (e) { state.pin = null; status(e.message, false); }\n"
            + "  }\n"
            + "  async function unlock() {\n"
            + "    var pin = el('nvPin').value;\n"
            + "    var env = storedEnvelope();\n"
            + "    if (!env) { status('Set a PIN first.', false); return; }\n"
            + "    try {\n"
            + "      var data = await decryptJson(pin, env);\n"
            + "      state.pin = pin;\n"
            + "      state.entries = (data.entries || []).map(normalizeEntry);\n"
            + "      el('nvPin').value = '';\n"
            + "      touchLockTimer();\n"
            + "      renderVault();\n"
            + "      status('Vault unlocked. ' + state.entries.length + ' entries.', true);\n"
            + "    } catch (e) { status(e.message, false); }\n"
            + "  }\n"
            + "  function normalizeEntry(e) {\n"
            + "    return {\n"
            + "      id: e.id || uid(), site: e.site || 'Unknown Site', location: e.location || '',\n"
            + "      deviceType: e.deviceType || '', deviceName: e.deviceName || '', ip: e.ip || '',\n"
            + "      username: e.username || '', password: (Array.isArray(e.passwords) && e.passwords.length ? e.passwords : splitPasswords(e.password || \"\")).join(\" / \"), passwords: Array.isArray(e.passwords) && e.passwords.length ? e.passwords.slice() : splitPasswords(e.password || \"\"), notes: e.notes || '',\n"
            + "      updatedAt: e.updatedAt || ''\n"
            + "    };\n"
            + "  }\n"
            + "  function deleteVault() {\n"
            + "    if (!confirm('Delete the whole Site Vault? All saved site details will be lost.')) return;\n"
            + "    if (!confirm('Are you sure? This cannot be undone.')) return;\n"
            + "    localStorage.removeItem(VAULT_KEY);\n"
            + "    lockVault('Site Vault deleted. You can now set a new PIN.');\n"
            + "  }\n"
            + "  async function changePin() {\n"
            + "    var pin = el('nvChangePin').value, pin2 = el('nvChangePin2').value;\n"
            + "    if (!pin || pin.length < 4) { status('Use a new PIN of at least 4 characters.', false); return; }\n"
            + "    if (pin !== pin2) { status('The two new PINs do not match.', false); return; }\n"
            + "    var old = state.pin;\n"
            + "    state.pin = pin;\n"
            + "    try {\n"
            + "      await persist();\n"
            + "      el('nvChangePin').value = ''; el('nvChangePin2').value = '';\n"
            + "      status('Vault PIN changed.', true);\n"
            + "    } catch (e) { state.pin = old; status(e.message, false); }\n"
            + "  }\n"
            + "\n"
            + "    function readFile(file) {\n"
            + "      return new Promise(function (resolve, reject) {\n"
            + "        var reader = new FileReader();\n"
            + "        reader.onload = async function () {\n"
            + "          try {\n"
            + "            var buf = reader.result;\n"
            + "            if (isZipBuffer(buf)) resolve(await extractZipText(buf));\n"
            + "            else resolve(decodeUtf8(new Uint8Array(buf)));\n"
            + "          } catch (e) { reject(e); }\n"
            + "        };\n"
            + "        reader.onerror = function () { reject(new Error(\"Could not read the file.\")); };\n"
            + "        reader.readAsArrayBuffer(file);\n"
            + "      });\n"
            + "    }\n"
            + "  var nativeImport={name:'',mime:'',size:0,chunks:[],total:0,mode:'import'};\n"
            + "function showChosenFile(name){var n=el('nvImportName');if(n)n.textContent=name?('Selected file: '+name):'No file chosen';}\n"
            + "function pickFile(){\n"
            + "  if(window.Android&&typeof Android.pickVaultFile==='function'){\n"
        + siteVaultSeparator()
            + "    status('Opening file picker…',true);\n"
            + "    try{Android.pickVaultFile('import');return;}catch(e){status('File picker failed: '+e.message,false);return;}\n"
            + "  }\n"
            + "  var inp=el('nvImportFile');if(inp)inp.click();\n"
            + "}\n"
            + "function base64ToBytes(b64){\n"
            + "  var bin=atob(b64),bytes=new Uint8Array(bin.length);\n"
            + "  for(var i=0;i<bin.length;i++)bytes[i]=bin.charCodeAt(i);\n"
            + "  return bytes;\n"
            + "}\n"
            + "function importBytes(name,bytes){\n"
            + "  showChosenFile(name);\n"
            + "  if(bytes&&bytes.length>15*1024*1024){status('File is too large (max 15 MB): '+name,false);return Promise.resolve([]);}\n"
            + "  status('Selected file: '+name+' — reading…',true);\n"
            + "  var buf=bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength);\n"
            + "  var lower=name.toLowerCase();var job=(lower.endsWith('.xlsx')||lower.endsWith('.xlsm'))?parseXlsx(buf):(isZipBuffer(buf)?parseZipImport(buf):Promise.resolve(parseImport(decodeUtf8(bytes),name)));return job.then(function(entries){\n"
            + "    if(!entries||!entries.length){status('No entries found in '+name+'. Check the file has Site / Username / Password columns.',false);return entries;}\n"
            + "    showPreview(entries,name);\n"
            + "    status('Selected file: '+name+' — '+entries.length+' entries found. Review and save.',true);\n"
            + "    return entries;\n"
            + "  }).catch(function(e){status('Import failed for '+name+': '+(e&&e.message?e.message:e),false);return [];});\n"
            + "}\n"
            + "function nativeFileStart(name,mime,size,totalChunks,mode){\n"
            + "  nativeImport={name:name||'selected file',mime:mime||'',size:size||0,chunks:[],total:totalChunks||0,mode:mode||'import'};\n"
            + "  showChosenFile(nativeImport.name);\n"
            + "  status('Selected file: '+nativeImport.name+' — receiving…',true);\n"
            + "}\n"
            + "function nativeFileChunk(index,data){nativeImport.chunks[index]=data;}\n"
            + "function nativeFileDone(){\n"
            + "  try{\n"
            + "    var bytes=base64ToBytes(nativeImport.chunks.join(''));\n"
            + "    return importBytes(nativeImport.name,bytes);\n"
            + "  }catch(e){status('Could not read selected file: '+e.message,false);return Promise.resolve([]);}\n"
            + "}\n"
            + "function nativeFileError(msg){status(msg||'No file was selected.',false);}\n"
            + "function importFile(input){\n"
            + "  var file=input&&input.files&&input.files[0];\n"
            + "  if(!file){showChosenFile('');status('No file was selected.',false);return;}\n"
            + "  showChosenFile(file.name);\n"
            + "  status('Selected file: '+file.name+' — reading…',true);\n"
            + "  readFileBuffer(file).then(function(buf){return importBytes(file.name,new Uint8Array(buf));})\n"
            + "    .catch(function(e){status('Import failed: '+(e&&e.message?e.message:e),false);});\n"
            + "}\n"
            + "function readFileBuffer(file) {\n"
            + "  return new Promise(function (resolve, reject) {\n"
            + "    var reader = new FileReader();\n"
            + "    reader.onload = function () { resolve(reader.result); };\n"
            + "    reader.onerror = function () { reject(new Error(\"Could not read the file.\")); };\n"
            + "    reader.readAsArrayBuffer(file);\n"
            + "  });\n"
            + "}\n"
            + "function importPaste() {\n"
            + "    var text = el('nvPaste').value;\n"
            + "    if (!text.trim()) { status('First paste the data copied from the WhatsApp chat.', false); return; }\n"
            + "    showPreview(parseImport(text, ''), 'pasted data');\n"
            + "  }\n"
            + "  function showPreview(entries, sourceName) {\n"
            + "  state.preview = entries || [];\n"
            + "  state.previewSelected = {};\n"
            + "  state.preview.forEach(function (e, i) { state.previewSelected[i] = true; });\n"
            + "  state.previewSearch = \"\";\n"
            + "  state.previewSource = sourceName || \"\";\n"
            + "  renderPreview();\n"
            + "  status(state.preview.length + \" entries found\" + (sourceName ? \" (\" + sourceName + \")\" : \"\") + \". Check the site names, then save.\", true);\n"
            + "}\n"
            + "function syncPreviewInputs() {\n"
            + "  state.preview.forEach(function (e, i) {\n"
            + "    var siteInput = el(\"nvPrevSite\" + i);\n"
            + "    if (siteInput && siteInput.value) e.site = siteInput.value.trim();\n"
            + "    var check = el(\"nvPrev\" + i);\n"
            + "    if (check) state.previewSelected[i] = !!check.checked;\n"
            + "  });\n"
            + "}\n"
            + "function previewVisibleIndexes() {\n"
            + "  var q = cleanValue(state.previewSearch).toLowerCase();\n"
            + "  var indexes = [];\n"
            + "  state.preview.forEach(function (e, i) {\n"
            + "    if (!q || [e.site, e.location, e.deviceType, e.deviceName, e.ip, e.username, e.notes].join(\" \").toLowerCase().indexOf(q) >= 0) indexes.push(i);\n"
            + "  });\n"
            + "  return indexes;\n"
            + "}\n"
            + "function previewSelectedCount() {\n"
            + "  return state.preview.filter(function (e, i) { return state.previewSelected[i]; }).length;\n"
            + "}\n"
            + "function previewListHtml() {\n"
            + "    var q = cleanValue(state.previewSearch).toLowerCase();\n"
            + "    if (previewLimitQuery !== q) { previewLimitQuery = q; previewLimit = PREVIEW_PAGE; }\n"
            + "    var visible = previewVisibleIndexes();\n"
            + "    var rows = visible.slice(0, previewLimit).map(function(i) { var e = state.preview[i];\n"
            + "      return '<tr><td><input type=\"checkbox\" id=\"nvPrev' + i + '\"' + (state.previewSelected[i] ? ' checked' : '') + ' onchange=\"NetvoraVaultUI.previewToggle(' + i + ',this.checked)\"></td>' +\n"
            + "        '<td><input id=\"nvPrevSite' + i + '\" value=\"' + esc(e.site || '') + '\" style=\"min-width:130px\"></td>' +\n"
            + "        '<td>' + esc(e.deviceType || 'Device') + '</td><td>' + esc(e.username || '') + '</td>' +\n"
            + "        '<td>' + esc(e.ip || '') + '</td><td>' + esc(maskPass(e.password)) + '</td></tr>';\n"
            + "    }).join('');\n"
            + "    var more = visible.length > previewLimit\n"
            + "      ? '<div class=\"nv-muted\" style=\"text-align:center;margin:8px 0\">Showing ' +\n"
            + "        Math.min(previewLimit, visible.length) + ' of ' + visible.length + ' entries</div>' +\n"
            + "        '<div class=\"nv-actions\"><button type=\"button\" onclick=\"NetvoraVaultUI.showMorePreview()\">Show More</button></div>'\n"
            + "      : '';\n"
            + "    return '<div style=\"overflow:auto\"><table style=\"border-collapse:collapse;width:100%\">' +\n"
            + "      '<thead><tr><th></th><th style=\"text-align:left\">Site</th><th style=\"text-align:left\">Device Type</th>' +\n"
            + "      '<th style=\"text-align:left\">Username</th><th style=\"text-align:left\">IP</th>' +\n"
            + "      '<th style=\"text-align:left\">Password</th></tr></thead><tbody>' + rows + '</tbody></table></div>' + more;\n"
            + "  }\n"
            + "  function renderPreview() {\n"
            + "  var box = el(\"nvPreview\");\n"
            + "  if (!state.preview.length) { box.innerHTML = \"\"; return; }\n"
            + "  var siteCount = {};\n"
            + "  state.preview.forEach(function (e) { siteCount[(e.site || \"Unknown Site\").toLowerCase()] = true; });\n"
            + "  box.innerHTML = \"<h3>Import Preview (\" + state.preview.length + \" entries, \" + Object.keys(siteCount).length + \" sites)</h3>\" +\n"
            + "    \"<div class=\\\"nv-muted\\\">Source: \" + esc(state.previewSource || \"Paste\") + \" \\u00b7 <span id=\\\"nvPreviewCount\\\">\" + previewSelectedCount() + \" selected</span></div>\" +\n"
            + "    \"<label>Search preview</label><input id=\\\"nvPreviewSearch\\\" placeholder=\\\"Search site, device, IP or username\\\" value=\\\"\" + esc(state.previewSearch) + \"\\\" oninput=\\\"NetvoraVaultUI.previewSearch(this.value)\\\">\" +\n"
            + "    \"<div class=\\\"nv-actions\\\"><button onclick=\\\"NetvoraVaultUI.previewSelectAll(true)\\\">Select all</button><button onclick=\\\"NetvoraVaultUI.previewSelectAll(false)\\\">Unselect all</button></div>\" +\n"
            + "    \"<div id=\\\"nvPreviewList\\\">\" + previewListHtml() + \"</div>\" +\n"
            + "    \"<div class=\\\"nv-actions\\\"><button class=\\\"nv-primary\\\" onclick=\\\"NetvoraVaultUI.savePreview()\\\">Save selected entries</button>\" +\n"
            + "    \"<button onclick=\\\"NetvoraVaultUI.clearPreview()\\\">Cancel</button></div>\";\n"
            + "}\n"
            + "function renderPreviewList() {\n"
            + "  var list = el(\"nvPreviewList\");\n"
            + "  if (list) list.innerHTML = previewListHtml();\n"
            + "  var count = el(\"nvPreviewCount\");\n"
            + "  if (count) count.textContent = previewSelectedCount() + \" selected\";\n"
            + "}\n"
            + "var previewSearchRender = null;\n"
            + "function previewSearch(value) {\n"
            + "  syncPreviewInputs();\n"
            + "  state.previewSearch = value || \"\";\n"
            + "  if (!previewSearchRender) previewSearchRender = debounce(renderPreviewList, 160);\n"
            + "  previewSearchRender();\n"
            + "}\n"
            + "function previewSelectAll(selected) {\n"
            + "  syncPreviewInputs();\n"
            + "  previewVisibleIndexes().forEach(function (i) { state.previewSelected[i] = !!selected; });\n"
            + "  renderPreviewList();\n"
            + "}\n"
            + "function previewToggle(index, checked) {\n"
            + "  state.previewSelected[index] = !!checked;\n"
            + "  var count = el(\"nvPreviewCount\");\n"
            + "  if (count) count.textContent = previewSelectedCount() + \" selected\";\n"
            + "}\n"
            + "function previewSite(index, value) {\n"
            + "  if (state.preview[index]) state.preview[index].site = cleanValue(value) || state.preview[index].site;\n"
            + "}\n"
            + "async function savePreview() {\n"
            + "    var existing = {};\n"
            + "    state.entries.forEach(function (e) { existing[entryKey(e)] = 1; });\n"
            + "    var added = 0, skipped = 0;\n"
            + "    syncPreviewInputs();\n"
            + "  state.preview.forEach(function (e, i) {\n"
            + "    if (!state.previewSelected[i]) return;\n"
            + "    e.site = (e.site || \"Unknown Site\").trim() || \"Unknown Site\";\n"
            + "      if (existing[entryKey(e)]) { skipped++; return; }\n"
            + "      existing[entryKey(e)] = 1;\n"
            + "      e.updatedAt = new Date().toISOString();\n"
            + "      state.entries.push(e);\n"
            + "      added++;\n"
            + "    });\n"
            + "    try {\n"
            + "      await persist();\n"
            + "      state.preview = [];\n"
            + "      el('nvPaste').value = '';\n"
            + "      renderVault();\n"
            + "      status(added + ' entries saved' + (skipped ? ', ' + skipped + ' duplicates skipped' : '') + '.' + syncStatusText(), true);\n"
            + "    } catch (e) { status(e.message, false); }\n"
            + "  }\n"
            + "\n"
            + "  function entryMatches(e, q) {\n"
            + "  if (!q) return true;\n"
            + "  var haystack = [e.site, e.location, e.device, e.deviceName, e.name, e.username, e.user, e.ip, e.host, e.url, e.type, e.category, e.brand, e.model, e.port, e.notes]\n"
            + "    .filter(Boolean).join(' ').toLowerCase();\n"
            + "  return String(q).toLowerCase().split(/\\s+/).filter(Boolean).every(function(token) { return haystack.indexOf(token) >= 0; });\n"
            + "}\n"
            + "  function entryHtml(e, i, sharedView) {\n"
            + "    var key = (sharedView ? 's' : 'v') + i;\n"
            + "    var shown = !!state.shown[key];\n"
            + "    var html = '<div class=\"nv-item\"><div class=\"nv-top\"><div><b>' + esc(e.site) + '</b>' +\n"
            + "      (e.deviceType ? '<span class=\"nv-badge\">' + esc(e.deviceType) + '</span>' : '') +\n"
            + "      '<div class=\"nv-muted\">' + esc(e.deviceName || '') + (e.location ? ' • ' + esc(e.location) : '') + '</div></div>';\n"
            + "    \n"
            + "    html += '</div>';\n"
            + "    if (e.ip) html += '<div class=\"nv-row\"><span>IP</span><b>' + esc(e.ip) + '</b></div>';\n"
            + "    if (e.username) html += '<div class=\"nv-row\"><span>Username</span><b>' + esc(e.username) + '</b></div>';\n"
            + "    if (e.password) html += '<div class=\"nv-row\"><span>Password</span><b>' + esc(shown ? e.password : '••••••••') + '</b></div>';\n"
            + "    if (e.notes) html += '<div class=\"nv-muted\">' + esc(e.notes) + '</div>';\n"
            + "    html += '<div class=\"nv-actions\">';\n"
            + "    if (e.ip) html += '<button class=\"nv-btn nv-small\" onclick=\"NetvoraVaultUI.copyValue(\\'' + key + '\\',\\'ip\\')\">Copy IP</button>';\n"
            + "    if (e.username) html += '<button class=\"nv-btn nv-small\" onclick=\"NetvoraVaultUI.copyValue(\\'' + key + '\\',\\'username\\')\">Copy User</button>';\n"
            + "    if (e.password) {\n"
            + "      html += '<button class=\"nv-btn nv-small\" onclick=\"NetvoraVaultUI.toggleShow(\\'' + key + '\\')\">' + (shown ? 'Hide' : 'Show') + ' Password</button>' +\n"
            + "        '<button class=\"nv-btn nv-small\" onclick=\"NetvoraVaultUI.copyValue(\\'' + key + '\\',\\'password\\')\">Copy Password</button>';\n"
            + "    }\n"
            + "    if (!sharedView) {\n"
            + "      html += \n"
            + "        '<button class=\"nv-btn nv-small nv-danger\" onclick=\"NetvoraVaultUI.deleteEntry(' + i + ')\">Delete</button>';\n"
            + "    }\n"
            + "    return html + '</div></div>';\n"
            + "  }\n"
            + "  /* Big lists render in pages: 174 vault cards at once made scrolling\n"
            + "     and every Show Password re-render heavy on the phone. */\n"
            + "  var ENTRY_PAGE = 40, entryLimit = ENTRY_PAGE, entryLimitQuery = null;\n"
        + siteVaultSeparator()
            + "  var PREVIEW_PAGE = 60, previewLimit = PREVIEW_PAGE, previewLimitQuery = null;\n"
            + "  function debounce(fn, ms) {\n"
            + "    var t = null;\n"
            + "    return function () {\n"
            + "      var a = arguments, self = this;\n"
            + "      if (t) clearTimeout(t);\n"
            + "      t = setTimeout(function () { t = null; fn.apply(self, a); }, ms || 160);\n"
            + "    };\n"
            + "  }\n"
            + "  var searchEntriesDebounced = debounce(function (value) { renderEntries(value); }, 160);\n"
            + "  function searchEntries(value) {\n"
            + "    /* Keep the typed text in state at once; render after a short pause\n"
            + "       so each keystroke does not rebuild the whole list. */\n"
            + "    state.searchQuery = value;\n"
            + "    searchEntriesDebounced(value);\n"
            + "  }\n"
            + "  function showMoreEntries() { entryLimit += ENTRY_PAGE; renderEntries(); }\n"
            + "  function showMorePreview() { syncPreviewInputs(); previewLimit += PREVIEW_PAGE; renderPreviewList(); }\n"
            + "\n"
            + "  function renderEntries(queryOverride) {\n"
            + "    var box = el('nvEntries');\n"
            + "    if (!box) return;\n"
            + "    /* The search text lives in state, never re-read from the DOM: the IP\n"
            + "       scanner panel also had an input with id \"nvSearch\" earlier in the\n"
            + "       page, so reading it here returned the scanner's empty box and the\n"
            + "       filtered vault list reset to everything on Show Password. */\n"
            + "    var fromSearch = typeof queryOverride === 'string';\n"
            + "    if (fromSearch) state.searchQuery = queryOverride;\n"
            + "    var q = String(state.searchQuery || '').trim().toLowerCase();\n"
            + "    var searchBox = el('nvVaultSearch');\n"
            + "    if (searchBox && searchBox.value !== state.searchQuery) searchBox.value = state.searchQuery;\n"
            + "    var keepY = fromSearch ? null : (window.scrollY || window.pageYOffset || 0);\n"
            + "    if (entryLimitQuery !== q) { entryLimitQuery = q; entryLimit = ENTRY_PAGE; }\n"
            + "    var sites = {};\n"
            + "    var html = '';\n"
            + "    var matched = 0, shown = 0;\n"
            + "    state.entries.forEach(function (e, i) {\n"
            + "      if (!entryMatches(e, q)) return;\n"
            + "      matched++;\n"
            + "      if (shown >= entryLimit) return;\n"
            + "      shown++;\n"
            + "      if (!sites[e.site]) {\n"
            + "        sites[e.site] = 1;\n"
            + "        html += '<div class=\"nv-sitehead\"><b>' + esc(e.site) + '</b>'\n"
            + "      }\n"
            + "      html += entryHtml(e, i, false);\n"
            + "    });\n"
            + "    if (matched > shown) {\n"
            + "      html += '<div class=\"nv-item nv-muted\" style=\"text-align:center\">Showing ' + shown +\n"
            + "        ' of ' + matched + ' entries</div>' +\n"
            + "        '<div class=\"nv-actions\"><button type=\"button\" onclick=\"NetvoraVaultUI.showMoreEntries()\">Show More</button></div>';\n"
            + "    }\n"
            + "    box.innerHTML = html || '<div class=\"nv-item nv-muted\">No matching sites found. No entry found. Import a WhatsApp chat above or add one manually.</div>';\n"
            + "    var count = el('nvCount');\n"
            + "    if (count) count.textContent = state.entries.length + ' entries';\n"
            + "    if (keepY !== null && window.scrollTo) window.scrollTo(window.scrollX || 0, keepY);\n"
            + "  }\n"
            + "  function renderShared() {\n"
            + "    var box = el('nvSharedEntries');\n"
            + "    if (!box) return;\n"
            + "    var q = String(state.sharedSearch || '').trim().toLowerCase();\n"
            + "    var html = '';\n"
            + "    var sharedShown = 0;\n"
            + "    state.shared.forEach(function (e, i) {\n"
            + "      if (sharedShown < ENTRY_PAGE && entryMatches(e, q)) { sharedShown++; html += entryHtml(e, i, true); }\n"
            + "    });\n"
            + "    box.innerHTML = state.shared.length\n"
            + "      ? (html || '<div class=\"nv-item nv-muted\">No entry found for this search.</div>')\n"
            + "      : '';\n"
            + "    var wrap = el('nvSharedWrap');\n"
            + "    if (wrap) wrap.style.display = state.shared.length ? 'block' : 'none';\n"
            + "  }\n"
            + "  function copyText(text, label) {\n"
            + "    function done() { status(label + ' copied.', true); }\n"
            + "    if (window.Android && Android.copyText) { Android.copyText(text); done(); return; }\n"
            + "    if (navigator.clipboard && navigator.clipboard.writeText) {\n"
            + "      navigator.clipboard.writeText(text).then(done, function () { fallbackCopy(text, done); });\n"
            + "    } else fallbackCopy(text, done);\n"
            + "  }\n"
            + "  function fallbackCopy(text, done) {\n"
            + "    var ta = document.createElement('textarea');\n"
            + "    ta.value = text;\n"
            + "    ta.style.position = 'fixed'; ta.style.top = '0'; ta.style.left = '0'; ta.style.opacity = '0';\n"
            + "    ta.setAttribute('readonly', '');\n"
            + "    document.body.appendChild(ta);\n"
            + "    if (ta.focus) ta.focus({ preventScroll: true });\n"
            + "    ta.select();\n"
            + "    try { document.execCommand('copy'); done(); }\n"
            + "    catch (e) { status('Copy failed. Tap Show and type it yourself.', false); }\n"
            + "    document.body.removeChild(ta);\n"
            + "  }\n"
            + "\n"
            + "  function fillManual(e) {\n"
            + "    el('nvMSite').value = e ? e.site : '';\n"
            + "    el('nvMLocation').value = e ? e.location : '';\n"
            + "    el('nvMType').value = e ? e.deviceType : '';\n"
            + "    el('nvMDevice').value = e ? e.deviceName : '';\n"
            + "    el('nvMIp').value = e ? e.ip : '';\n"
            + "    el('nvMUser').value = e ? e.username : '';\n"
            + "    el('nvMPass').value = e ? e.password : '';\n";
    }
    private String html5() {
            return "    el('nvMNotes').value = e ? e.notes : '';\n"
            + "    el('nvManualTitle').textContent = e ? 'Edit Entry' : 'Add Manual Entry';\n"
            + "  }\n"
            + "  async function saveManual() {\n"
            + "    var e = normalizeEntry({\n"
            + "      id: state.editingId || uid(),\n"
            + "      site: el('nvMSite').value.trim(), location: el('nvMLocation').value.trim(),\n"
            + "      deviceType: el('nvMType').value.trim(), deviceName: el('nvMDevice').value.trim(),\n"
            + "      ip: el('nvMIp').value.trim(), username: el('nvMUser').value.trim(),\n"
            + "      password: el('nvMPass').value, notes: el('nvMNotes').value.trim(),\n"
            + "      updatedAt: new Date().toISOString()\n"
            + "    });\n"
            + "    if (!e.site) { status('Enter the site name.', false); return; }\n"
            + "    if (e.ip && !validIp(e.ip)) { status('The IP address is not valid.', false); return; }\n"
            + "    if (state.editingId) {\n"
            + "      state.entries = state.entries.map(function (x) { return x.id === state.editingId ? e : x; });\n"
            + "    } else {\n"
            + "      var dup = state.entries.some(function (x) { return entryKey(x) === entryKey(e); });\n"
            + "      if (dup) { status('This entry is already in the vault (duplicate).', false); return; }\n"
            + "      state.entries.push(e);\n"
            + "    }\n"
            + "    state.editingId = null;\n"
            + "    try {\n"
            + "      await persist();\n"
            + "      fillManual(null);\n"
            + "      renderEntries();\n"
            + "      status('Entry saved.' + syncStatusText(), true);\n"
            + "    } catch (err) { status(err.message, false); }\n"
            + "  }\n"
            + "  async function deleteEntry(i) {\n"
            + "    var e = state.entries[i];\n"
            + "    if (!e) return;\n"
            + "    if (!confirm(e.site + (e.ip ? ' (' + e.ip + ')' : '') + ' — delete this entry?')) return;\n"
            + "    state.entries.splice(i, 1);\n"
            + "    try {\n"
            + "      await persist();\n"
            + "      renderEntries();\n"
            + "      status('Entry deleted.', true);\n"
            + "    } catch (err) { status(err.message, false); }\n"
            + "  }\n"
            + "  function selectedIndexes() {\n"
            + "    var out = [];\n"
            + "    var checks = document.querySelectorAll('.nv-share-check');\n"
            + "    for (var i = 0; i < checks.length; i++) if (checks[i].checked) out.push(Number(checks[i].value));\n"
            + "    return out;\n"
            + "  }\n"
            + "  async function applyCommon() {\n"
            + "    var idx = selectedIndexes();\n"
            + "    var user = el('nvCommonUser').value.trim();\n"
            + "    var pass = el('nvCommonPass').value;\n"
            + "    if (!idx.length) { status('First select the Share checkbox for the entries, then apply the common username/password.', false); return; }\n"
            + "    if (!user && !pass) { status('Enter a common username or password.', false); return; }\n"
            + "    if (!confirm(idx.length + ' selected entries: apply common ' + (user ? 'username ' : '') + (pass ? 'password' : '') + ' to them?')) return;\n"
            + "    idx.forEach(function (i) {\n"
            + "      if (user) state.entries[i].username = user;\n"
            + "      if (pass) state.entries[i].password = pass;\n"
            + "      state.entries[i].updatedAt = new Date().toISOString();\n"
            + "    });\n"
            + "    el('nvCommonPass').value = '';\n"
            + "    try {\n"
            + "      await persist();\n"
            + "      renderEntries();\n"
            + "      status(idx.length + ' entries updated.', true);\n"
            + "    } catch (e) { status(e.message, false); }\n"
            + "  }\n"
            + "  function downloadText(filename, text) {\n"
            + "    if (window.Android && Android.saveTextFile) {\n"
            + "      Android.saveTextFile(filename, text);\n"
            + "      status('Choose where to save the share file. Then send that file to your colleague and tell them the PIN separately.', true);\n"
            + "      return;\n"
            + "    }\n"
            + "    var a = document.createElement('a');\n"
            + "    a.href = URL.createObjectURL(new Blob([text], { type: 'application/json' }));\n"
            + "    a.download = filename;\n"
            + "    document.body.appendChild(a);\n"
            + "    a.click();\n"
            + "    setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 500);\n"
            + "    status('Encrypted share file downloaded. Send the file to your colleague and tell them the PIN separately.', true);\n"
            + "  }\n"
            + "  async function exportShare() {\n"
            + "    var idx = selectedIndexes();\n"
            + "    if (!idx.length) { status('First select a site/entries to share.', false); return; }\n"
            + "    var pin = el('nvSharePin').value, pin2 = el('nvSharePin2').value;\n"
            + "    if (!pin || pin.length < 4) { status('Use a share PIN of at least 4 characters.', false); return; }\n"
            + "    if (pin !== pin2) { status('The two share PINs do not match.', false); return; }\n"
            + "    var entries = idx.map(function (i) { return state.entries[i]; });\n"
            + "    try {\n"
            + "      var env = await encryptJson(pin, { entries: entries }, 'netvora-share');\n"
            + "      el('nvSharePin').value = ''; el('nvSharePin2').value = '';\n"
            + "      var sitePart = entries.length && entries.every(function (e) { return e.site === entries[0].site; })\n"
            + "        ? entries[0].site.replace(/[^A-Za-z0-9]+/g, '-').replace(/^-|-$/g, '') : 'selected-sites';\n"
            + "      downloadText('AinV-Solution-' + (sitePart || 'sites') + '.netvora', JSON.stringify(env, null, 2));\n"
            + "    } catch (e) { status(e.message, false); }\n"
            + "  }\n"
            + "  async function openShareFile(input) {\n"
            + "    if (!input.files || !input.files[0]) return;\n"
            + "    state.pendingShareFile = input.files[0];\n"
            + "    status('Share file selected. Now enter its PIN and press Open.', true);\n"
            + "    input.value = '';\n"
            + "  }\n"
        + siteVaultSeparator()
            + "  async function openShare() {\n"
            + "    if (!state.pendingShareFile) { status('First select a .netvora share file.', false); return; }\n"
            + "    var pin = el('nvOpenSharePin').value;\n"
            + "    try {\n"
            + "      var text = await readFile(state.pendingShareFile);\n"
            + "      var env = JSON.parse(text);\n"
            + "      if (env.format !== 'netvora-share') throw new Error('This is not an AinV Solution share file.');\n"
            + "      var data = await decryptJson(pin, env);\n"
            + "      state.shared = (data.entries || []).map(normalizeEntry);\n"
            + "      el('nvOpenSharePin').value = '';\n"
            + "      renderShared();\n"
            + "      status('Share file opened. ' + state.shared.length + ' entries. You can search by site/IP.', true);\n"
            + "    } catch (e) { status(e.message, false); }\n"
            + "  }\n"
            + "  async function importShared() {\n"
            + "    if (!state.pin) { status('To save into your vault, first unlock it with your vault PIN.', false); return; }\n"
            + "    var existing = {};\n"
            + "    state.entries.forEach(function (e) { existing[entryKey(e)] = 1; });\n"
            + "    var added = 0;\n"
            + "    state.shared.forEach(function (e) {\n"
            + "      if (!existing[entryKey(e)]) {\n"
            + "        existing[entryKey(e)] = 1;\n"
            + "        state.entries.push(normalizeEntry(Object.assign({}, e, { id: uid() })));\n"
            + "        added++;\n"
            + "      }\n"
            + "    });\n"
            + "    try {\n"
            + "      await persist();\n"
            + "      renderEntries();\n"
            + "      status(added + ' shared entries saved to your vault.' + syncStatusText(), true);\n"
            + "    } catch (e) { status(e.message, false); }\n"
            + "  }\n"
            + "\n"
            + "  function vaultHtml() {\n"
            + "    return '<div class=\"nv-card\"><p class=\"nv-muted\">Site usernames/passwords are saved <b>encrypted</b> only on this device. ' +\n"
            + "      'WhatsApp chat files and copy-paste data are read here inside the app — nothing is uploaded anywhere. ' +\n"
            + "      'Other chats are ignored. A plain password file is never exported.</p><p id=\"nvStatus\"></p></div>' +\n"
            + "\n"
            + "      '<div id=\"nvLocked\">' +\n"
            + "      '<div class=\"nv-card\" id=\"nvSetPinCard\"><h2>First time: Set Vault PIN</h2>' +\n"
            + "      '<label>New PIN (6 digits is better)</label><input id=\"nvNewPin\" type=\"password\" autocomplete=\"new-password\">' +\n"
            + "      '<label>Enter PIN again</label><input id=\"nvNewPin2\" type=\"password\" autocomplete=\"new-password\">' +\n"
            + "      '<button class=\"nv-btn\" onclick=\"NetvoraVaultUI.setPin()\">Set PIN and Create Vault</button>' +\n"
            + "      '<p class=\"nv-muted\">If you forget the PIN, the vault data cannot be recovered.</p></div>' +\n"
            + "      '<div class=\"nv-card\" id=\"nvUnlockCard\"><h2>Unlock Vault</h2>' +\n"
            + "      '<label>PIN</label><input id=\"nvPin\" type=\"password\" autocomplete=\"current-password\">' +\n"
            + "      '<button class=\"nv-btn\" onclick=\"NetvoraVaultUI.unlock()\">Unlock</button>' +\n"
            + "      '<button class=\"nv-btn nv-danger\" onclick=\"NetvoraVaultUI.deleteVault()\">Forgot PIN? Delete Vault</button></div></div>' +\n"
            + "\n"
            + "      '<div id=\"nvUnlocked\" style=\"display:none\">' +\n"
            + "      '<div class=\"nv-card\"><div class=\"nv-top\"><h2>Site Vault</h2><span id=\"nvCount\" class=\"nv-badge\"></span></div>' +\n"
            + "      '<button class=\"nv-btn nv-secondary\" onclick=\"NetvoraVaultUI.lock()\">Lock Vault</button>' +\n"
            + "      '<label>Search site / location / IP / device</label><input id=\"nvVaultSearch\" placeholder=\"For example: site name or 192.168.1.64\" oninput=\"NetvoraVaultUI.searchEntries(this.value)\">' +\n"
            + "      '<div id=\"nvEntries\"></div></div>' +\n"
            + "\n"
            + "      '<div class=\"nv-card\"><h2>WhatsApp Chat / CSV Import</h2>' +\n"
            + "      '<p class=\"nv-muted\">In WhatsApp, use <b>Export chat → Without media</b> for that chat, then select the .txt file here, ' +\n"
            + "      'or copy the messages and paste them below. A CSV template file also works.</p>' +\n"
            + "      '<label>WhatsApp ZIP / chat .txt / CSV / Excel .xlsx file</label><div class=\"nv-row\"><button class=\"nv-btn\" onclick=\"NetvoraVaultUI.pickFile()\">Choose file</button><span class=\"nv-muted\" id=\"nvImportName\">No file chosen</span></div><input id=\"nvImportFile\" type=\"file\" accept=\".zip,.txt,.csv,.xlsx,.xlsm\" style=\"display:none\" onchange=\"NetvoraVaultUI.importFile(this)\">' +\n"
            + "      '<label>Or paste data</label><textarea id=\"nvPaste\" placeholder=\"Paste WhatsApp messages here\"></textarea>' +\n"
            + "      '<button class=\"nv-btn\" onclick=\"NetvoraVaultUI.importPaste()\">Extract Entries from Pasted Data</button>' +\n"
            + "      '<div id=\"nvPreview\"></div></div>' +\n"
            + "\n"
            + "      '<div class=\"nv-card\"><h2>Change Vault PIN</h2>' +\n"
            + "      '<label>New PIN</label><input id=\"nvChangePin\" type=\"password\" autocomplete=\"new-password\">' +\n"
            + "      '<label>New PIN again</label><input id=\"nvChangePin2\" type=\"password\" autocomplete=\"new-password\">' +\n"
            + "      '<button class=\"nv-btn nv-secondary\" onclick=\"NetvoraVaultUI.changePin()\">Change PIN</button></div>' +\n"
            + "      '</div>' +\n"
            + "\n"
            + "      '';\n"
            + "  }\n"
            + "  function renderVault() {\n"
            + "    var locked = el('nvLocked'), unlocked = el('nvUnlocked');\n"
            + "    if (!locked || !unlocked) return;\n"
            + "    var hasVault = !!storedEnvelope();\n"
            + "    el('nvSetPinCard').style.display = hasVault ? 'none' : 'block';\n"
            + "    el('nvUnlockCard').style.display = hasVault ? 'block' : 'none';\n"
            + "    locked.style.display = state.pin ? 'none' : 'block';\n"
            + "    unlocked.style.display = state.pin ? 'block' : 'none';\n"
            + "    if (state.pin) { renderEntries(); renderPreview(); }\n"
            + "    renderShared();\n"
            + "  }\n"
            + "  function injectStyle() {\n"
            + "    if (el('nvStyle')) return;\n"
            + "    var style = document.createElement('style');\n"
            + "    style.id = 'nvStyle';\n"
            + "    style.textContent =\n"
            + "      '.nv-card{border:1px solid rgba(120,150,180,.45);border-radius:16px;padding:16px;margin:14px 0}' +\n"
            + "      '.nv-muted{opacity:.78;line-height:1.45}.nv-item{border:1px solid rgba(120,150,180,.4);border-radius:14px;padding:13px;margin:10px 0}.nv-preview-group{margin:18px 0 4px;font-size:1.05em}' +\n"
            + "      '.nv-top{display:flex;justify-content:space-between;gap:10px;align-items:flex-start;flex-wrap:wrap}' +\n"
            + "      '.nv-row{display:flex;justify-content:space-between;gap:12px;padding:4px 0}.nv-actions{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}' +\n"
            + "      '.nv-btn{border:0;border-radius:12px;background:#0891b2;color:#fff;padding:13px 16px;font-size:15px;font-weight:700;margin-top:12px;cursor:pointer}' +\n"
            + "      '.nv-btn.nv-secondary{background:#33506e}.nv-btn.nv-danger{background:#991b1b}.nv-btn.nv-small{padding:9px 12px;margin:0;font-size:14px}' +\n"
            + "      '.nv-badge{display:inline-block;background:#164e63;color:#cffafe;border-radius:999px;padding:2px 9px;font-size:12px;font-weight:700;margin-left:7px}' +\n"
            + "      '.nv-check{display:inline-flex;gap:7px;align-items:center;font-weight:700}.nv-check input{width:auto}' +\n"
            + "      '.nv-sitehead{display:flex;justify-content:space-between;gap:10px;align-items:center;margin:16px 0 4px;flex-wrap:wrap}';\n"
            + "    document.head.appendChild(style);\n"
            + "  }\n"
            + "  function init() {\n"
            + "    if (el('page-vault') || el('vaultTab')) { renderVault(); return; }\n"
            + "    injectStyle();\n"
            + "    var sidebar = el('sidebar');\n"
            + "    if (sidebar) {\n"
            + "      var nav = sidebar.querySelector('[data-page=\"vault\"]') || document.createElement('button');\n"
            + "      nav.className = 'nav';\n"
            + "      nav.setAttribute('data-page', 'vault');\n"
            + "      nav.innerHTML = '&#128272; Site Vault';\n"
            + "      nav.onclick = function () { if (window.go) window.go('vault'); };\n"
            + "      if (!nav.parentNode) sidebar.appendChild(nav);\n"
            + "      if (window.titles) {\n"
            + "        window.titles.vault = 'Site Vault';\n"
            + "        if (!window.titles.reset) window.titles.reset = 'Device Reset';\n"
            + "        if (!window.titles.nvrpass) window.titles.nvrpass = 'NVR Camera Passwords';\n"
            + "      }\n"
            + "      var grid = document.querySelector('.grid');\n"
            + "      if (grid) {\n"
            + "        var tile = document.createElement('button');\n"
            + "        tile.className = 'tile';\n"
            + "        tile.innerHTML = 'Site Vault<small>Encrypted site passwords, WhatsApp import and share file</small>';\n"
            + "        tile.onclick = function () { if (window.go) window.go('vault'); };\n"
            + "        grid.appendChild(tile);\n"
            + "      }\n"
            + "      var section = document.createElement('section');\n"
            + "      section.id = 'page-vault';\n"
            + "      section.className = 'page';\n"
            + "      section.innerHTML = '<h1>Site Vault</h1>' + vaultHtml();\n"
            + "      document.querySelector('main').appendChild(section);\n"
            + "    } else {\n"
            + "      var navBar = document.querySelector('nav');\n"
            + "      if (!navBar) return;\n"
            + "      var btn = navBar.querySelector('[data-tab=\"vaultTab\"]');\n"
            + "      if (!btn) {\n"
            + "        btn = document.createElement('button');\n"
            + "        btn.textContent = 'Site Vault';\n"
            + "        navBar.appendChild(btn);\n"
            + "      }\n"
            + "      btn.setAttribute('data-tab', 'vaultTab');\n"
            + "      btn.onclick = function () { if (window.tab) window.tab('vaultTab', btn); };\n"
            + "      var tabSection = document.createElement('section');\n"
            + "      tabSection.id = 'vaultTab';\n"
            + "      tabSection.className = 'tab';\n"
            + "      tabSection.style.display = 'none';\n"
            + "      tabSection.innerHTML = '<h2>Site Vault</h2>' + vaultHtml();\n"
            + "      var firstTab = document.querySelector('section.tab');\n"
            + "      if (firstTab && firstTab.parentNode) firstTab.parentNode.appendChild(tabSection);\n"
            + "      else document.body.appendChild(tabSection);\n"
            + "    }\n"
            + "    renderVault();\n"
            + "  }\n"
            + "\n"
            + "  window.NetvoraVaultUI = {\n"
            + "    setPin: setPin, unlock: unlock, lock: function () { lockVault('Vault locked.'); },\n"
            + "    deleteVault: deleteVault, changePin: changePin,\n"
            + "    importFile: importFile,pickFile:pickFile,importBytes:importBytes,nativeFileStart:nativeFileStart,nativeFileChunk:nativeFileChunk,nativeFileDone:nativeFileDone,nativeFileError:nativeFileError,vaultHtml:vaultHtml,showPreview:showPreview,renderVault:renderVault,_state:state, importPaste: importPaste, savePreview: savePreview, previewSearch: previewSearch, previewSelectAll: previewSelectAll, previewToggle: previewToggle, previewSite: previewSite,\n"
            + "    clearPreview: function () { state.preview = []; state.previewSelected = {}; state.previewSearch = \"\"; state.previewSource = \"\"; renderPreview(); },\n"
            + "    renderEntries: renderEntries, renderShared: renderShared, searchEntries: searchEntries, showMoreEntries: showMoreEntries, showMorePreview: showMorePreview,\n"
            + "    toggleShow: function (key) { state.shown[key] = !state.shown[key]; renderEntries(); renderShared(); touchLockTimer(); },\n"
            + "    copyValue: function (key, field) {\n"
            + "      var sharedView = key.charAt(0) === 's';\n"
            + "      var entry = (sharedView ? state.shared : state.entries)[Number(key.slice(1))];\n"
            + "      if (entry && entry[field]) copyText(entry[field], field === 'ip' ? 'IP' : field === 'username' ? 'Username' : 'Password');\n"
            + "      touchLockTimer();\n"
            + "    },\n"
            + "    editEntry: function (i) {\n"
            + "      var e = state.entries[i];\n"
            + "      if (!e) return;\n"
            + "      state.editingId = e.id;\n"
            + "      fillManual(e);\n"
            + "      el('nvMSite').scrollIntoView({ behavior: 'smooth', block: 'center' });\n"
            + "    },\n"
            + "    cancelEdit: function () { state.editingId = null; fillManual(null); },\n"
            + "    saveManual: saveManual, deleteEntry: deleteEntry, applyCommon: applyCommon,\n"
            + "    addEntries: addEntries, ensureSiteEntry: ensureSiteEntry, renameSiteEntries: renameSiteEntries, syncPortalFromVault: syncPortalFromVault,\n"
            + "    exportShare: exportShare, openShareFile: openShareFile, openShare: openShare,\n"
            + "    importShared: importShared,\n"
            + "    selectSite: function (btn) {\n"
            + "      var site = btn.getAttribute('data-site');\n"
            + "      var checks = document.querySelectorAll('.nv-share-check');\n"
            + "      for (var i = 0; i < checks.length; i++) {\n"
            + "        if (checks[i].getAttribute('data-site') === site) checks[i].checked = true;\n"
            + "      }\n"
            + "      status(site + ' entries selected for sharing.', true);\n"
            + "    }\n"
            + "  };\n"
            + "\n"
            + "  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);\n"
            + "  else init();\n"
            + "})();\n"
            + "\n"
            /*SITE_VAULT_END*/ + "</script>"
            + "</body></html>";
    }
    private static String siteVaultSeparator() { return ""; }

}
