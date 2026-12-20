package com.netvora.app;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.ServiceInfo;
import android.net.wifi.WifiManager;
import android.os.Build;
import android.os.IBinder;
import android.os.PowerManager;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.FileReader;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * Foreground service that owns IP scanning and SADP/ONVIF discovery so a
 * scan keeps running when AinV Solution is minimized or the screen is off.
 *
 * Results and progress are written to SharedPreferences as they arrive, so
 * MainActivity can restore them whenever the user returns (including after
 * the activity, or the whole process, was recreated). A persistent
 * notification shows progress and a Stop action while a scan runs, and a
 * completion notification reports how many devices were found.
 */
public class ScanService extends Service {
    public static final String ACTION_IP_SCAN = "com.netvora.app.action.IP_SCAN";
    public static final String ACTION_DISCOVERY = "com.netvora.app.action.DISCOVERY";
    public static final String ACTION_STOP = "com.netvora.app.action.STOP_SCAN";
    public static final String EXTRA_START_IP = "start_ip";
    public static final String EXTRA_END_IP = "end_ip";
    public static final String EXTRA_TIMEOUT_MS = "timeout_ms";

    public static final String PREFS = "netvora_scan";
    private static final String CHANNEL_PROGRESS = "netvora_scan_progress";
    private static final String CHANNEL_DONE = "netvora_scan_done";
    private static final int NOTIF_PROGRESS = 1001;
    private static final int NOTIF_DONE = 1002;
    private static final long WAKE_LOCK_MS = 2L * 60L * 60L * 1000L;

    /** Receives JavaScript snippets to evaluate in the WebView, if present. */
    public interface Listener {
        void onJs(String script);
    }

    private static volatile Listener listener;
    private static volatile boolean uiForeground;
    private static volatile boolean scanRunning;

    public static void setListener(Listener value) {
        listener = value;
    }

    public static void setUiForeground(boolean value) {
        uiForeground = value;
    }

    public static boolean isScanRunning() {
        return scanRunning;
    }

    private final AtomicBoolean cancelled = new AtomicBoolean(false);
    private final AtomicBoolean finished = new AtomicBoolean(false);
    private final AtomicInteger doneCount = new AtomicInteger(0);
    private final AtomicInteger foundCount = new AtomicInteger(0);
    private final List<DatagramSocket> openSockets =
            Collections.synchronizedList(new ArrayList<>());

    private String type = "ip";
    private String rangeLabel = "";
    private String statusMessage = "";
    private long scanId;
    private int total;
    private JSONArray results = new JSONArray();
    private JSONObject discoveryResult;
    private ExecutorService pool;
    private Thread worker;
    private PowerManager.WakeLock wakeLock;
    private WifiManager.MulticastLock multicastLock;
    private long lastNotificationMs;

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public void onCreate() {
        super.onCreate();
        createChannels();
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent == null) {
            // Restarted by the system without the original scan parameters:
            // there is nothing safe to resume, and saved results remain.
            stopSelf();
            return START_NOT_STICKY;
        }
        String action = intent.getAction();
        if (ACTION_STOP.equals(action)) {
            requestStop();
            return START_NOT_STICKY;
        }
        if (scanRunning) {
            // One scan at a time; the running scan keeps its notification.
            return START_STICKY;
        }

        type = ACTION_DISCOVERY.equals(action) ? "discovery" : "ip";
        final String startIp = intent.getStringExtra(EXTRA_START_IP);
        final String endIp = intent.getStringExtra(EXTRA_END_IP);
        final int timeoutMs = intent.getIntExtra(EXTRA_TIMEOUT_MS, 400);
        rangeLabel = "discovery".equals(type)
                ? "SADP / ONVIF discovery"
                : safe(startIp) + " - " + safe(endIp);
        scanId = System.currentTimeMillis();
        total = 0;
        results = new JSONArray();
        discoveryResult = null;
        statusMessage = "";
        doneCount.set(0);
        foundCount.set(0);
        cancelled.set(false);
        finished.set(false);
        scanRunning = true;

        acquireLocks();
        saveState("running", true);
        try {
            Notification notification = buildProgressNotification();
            if (Build.VERSION.SDK_INT >= 29) {
                startForeground(NOTIF_PROGRESS, notification,
                        ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
            } else {
                startForeground(NOTIF_PROGRESS, notification);
            }
        } catch (Exception e) {
            finish("error", "Could not start the background scan service: "
                    + safe(e.getMessage()));
            return START_NOT_STICKY;
        }

        worker = new Thread(() -> {
            String error = null;
            try {
                if ("discovery".equals(type)) {
                    error = runDiscovery();
                } else {
                    error = runIpScan(startIp, endIp, timeoutMs);
                }
            } catch (Exception e) {
                error = safe(e.getMessage());
            }
            if (cancelled.get()) {
                finish("stopped", "discovery".equals(type)
                        ? "Discovery stopped." : "Scan stopped.");
            } else if (error != null && !error.isEmpty()) {
                finish("error", error);
            } else {
                finish("complete", "");
            }
        }, "netvora-scan-service");
        worker.start();
        return START_STICKY;
    }

    @Override
    public void onDestroy() {
        if (scanRunning && !finished.get()) {
            cancelled.set(true);
            closeOpenSockets();
            if (pool != null) pool.shutdownNow();
        }
        releaseLocks();
        super.onDestroy();
    }

    private void requestStop() {
        if (!scanRunning) {
            stopSelf();
            return;
        }
        cancelled.set(true);
        closeOpenSockets();
        if (pool != null) pool.shutdownNow();
        if (worker != null) worker.interrupt();
        updateProgressNotification(true);
    }

    // ------------------------------------------------------------------ IP scan

    private String runIpScan(String startIp, String endIp, int timeoutMs) {
        long start = ipToLong(startIp);
        long end = ipToLong(endIp);
        if (start < 0 || end < 0 || end < start) {
            return "Enter a valid Start IP and End IP.";
        }
        long count = end - start + 1;
        if (count > 512) {
            return "Range is too large. Scan 512 addresses or fewer at a time.";
        }
        total = (int) count;
        final int timeout = Math.max(40, Math.min(3000, timeoutMs));
        final int[] ports = {80, 443, 554, 8000, 8080, 37777, 4370, 34567,
                8899, 8291, 22, 23, 53, 161, 445, 3389, 5555, 62078};
        saveState("running", false);
        updateProgressNotification(true);
        emitJs("updateScanProgress(0," + total + ")");

        pool = Executors.newFixedThreadPool(32);
        CountDownLatch latch = new CountDownLatch(total);
        for (long value = start; value <= end; value++) {
            final String ip = longToIp(value);
            pool.execute(() -> {
                try {
                    if (!cancelled.get()) {
                        probeIp(ip, ports, timeout);
                    }
                } catch (Exception ignored) {
                } finally {
                    int done = doneCount.incrementAndGet();
                    emitJs("updateScanProgress(" + done + "," + total + ")");
                    if (done % 4 == 0 || done == total) {
                        saveState("running", false);
                        updateProgressNotification(false);
                    }
                    latch.countDown();
                }
            });
        }
        pool.shutdown();
        try {
            while (!cancelled.get() && !latch.await(500, TimeUnit.MILLISECONDS)) {
                // Keep waiting; the foreground service and wake lock keep
                // this scan alive while the app is in the background.
            }
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
        if (cancelled.get()) {
            pool.shutdownNow();
        }
        return null;
    }

    private void probeIp(String ip, int[] ports, int timeout) {
        boolean reachable = false;
        try {
            reachable = InetAddress.getByName(ip).isReachable(timeout);
        } catch (Exception ignored) {
        }
        StringBuilder open = new StringBuilder();
        for (int port : ports) {
            if (cancelled.get()) return;
            Socket socket = new Socket();
            try {
                socket.connect(new InetSocketAddress(ip, port), timeout);
                if (open.length() > 0) open.append(", ");
                open.append(port);
            } catch (Exception ignored) {
            } finally {
                try { socket.close(); } catch (Exception ignored) { }
            }
        }
        if (!reachable && open.length() == 0) return;
        String hostname = "";
        try {
            String name = InetAddress.getByName(ip).getHostName();
            if (name != null && !name.equals(ip)) hostname = name;
        } catch (Exception ignored) {
        }
        String mac = macForIp(ip);
        String portText = open.toString();
        synchronized (results) {
            try {
                JSONObject item = new JSONObject();
                item.put("ip", ip);
                item.put("ports", portText);
                item.put("hostname", hostname);
                item.put("mac", mac);
                results.put(item);
            } catch (Exception ignored) {
            }
        }
        foundCount.incrementAndGet();
        saveState("running", true);
        updateProgressNotification(false);
        emitJs("addScanResult('" + jsEscape(ip) + "','" + jsEscape(portText)
                + "','" + jsEscape(hostname) + "','" + jsEscape(mac) + "')");
    }

    // ------------------------------------------------------- SADP / ONVIF discovery

    private String runDiscovery() {
        JSONArray devices = new JSONArray();
        discoveryResult = new JSONObject();
        try {
            discoveryResult.put("devices", devices);
            discoveryResult.put("message", "");
        } catch (Exception ignored) {
        }
        total = 0;
        saveState("running", true);
        updateProgressNotification(true);
        Set<String> seen = new HashSet<>();

        String sadp = "<?xml version=\"1.0\" encoding=\"UTF-8\"?>"
                + "<Probe><Uuid>" + java.util.UUID.randomUUID() + "</Uuid>"
                + "<Types>inquiry</Types></Probe>";
        runDiscoveryProbe(37020, sadp.getBytes(java.nio.charset.StandardCharsets.UTF_8),
                "SADP", devices, seen);

        if (!cancelled.get()) {
            String uuid = java.util.UUID.randomUUID().toString();
            String onvif = "<?xml version=\"1.0\" encoding=\"UTF-8\"?>"
                    + "<e:Envelope xmlns:e=\"http://www.w3.org/2003/05/soap-envelope\" "
                    + "xmlns:w=\"http://schemas.xmlsoap.org/ws/2004/08/addressing\" "
                    + "xmlns:d=\"http://schemas.xmlsoap.org/ws/2005/04/discovery\" "
                    + "xmlns:dn=\"http://www.onvif.org/ver10/network/wsdl\">"
                    + "<e:Header><w:MessageID>uuid:" + uuid + "</w:MessageID>"
                    + "<w:To>urn:schemas-xmlsoap-org:ws:2005:04:discovery</w:To>"
                    + "<w:Action>http://schemas.xmlsoap.org/ws/2005/04/discovery/Probe</w:Action>"
                    + "</e:Header><e:Body><d:Probe><d:Types>dn:NetworkVideoTransmitter</d:Types>"
                    + "</d:Probe></e:Body></e:Envelope>";
            runDiscoveryProbe(3702,
                    onvif.getBytes(java.nio.charset.StandardCharsets.UTF_8),
                    "ONVIF", devices, seen);
        }

        synchronized (results) {
            results = devices;
        }
        foundCount.set(devices.length());
        try {
            discoveryResult.put("devices", devices);
            discoveryResult.put("message", cancelled.get()
                    ? "Discovery stopped."
                    : devices.length() == 0
                    ? "No SADP/ONVIF devices replied. Make sure the phone and devices are on the same Wi-Fi/LAN."
                    : "");
        } catch (Exception ignored) {
        }
        return null;
    }

    private void runDiscoveryProbe(int port, byte[] payload, String source,
                                   JSONArray devices, Set<String> seen) {
        DatagramSocket socket = null;
        try {
            socket = new java.net.MulticastSocket();
            openSockets.add(socket);
            socket.setBroadcast(true);
            socket.setSoTimeout(400);
            InetAddress[] targets = {
                    InetAddress.getByName("239.255.255.250"),
                    InetAddress.getByName("255.255.255.255")
            };
            for (InetAddress target : targets) {
                try {
                    socket.send(new DatagramPacket(payload, payload.length, target, port));
                } catch (Exception ignored) {
                }
            }
            long endAt = System.currentTimeMillis() + 3000;
            byte[] buffer = new byte[8192];
            while (!cancelled.get() && System.currentTimeMillis() < endAt) {
                DatagramPacket packet = new DatagramPacket(buffer, buffer.length);
                try {
                    socket.receive(packet);
                } catch (Exception timeout) {
                    continue;
                }
                String xml = new String(packet.getData(), 0, packet.getLength(),
                        java.nio.charset.StandardCharsets.UTF_8);
                String senderIp = packet.getAddress() != null
                        ? packet.getAddress().getHostAddress() : "";
                JSONObject device = parseDiscoveryDevice(xml, senderIp, source);
                if (device == null) continue;
                String key = device.optString("ip") + "|" + device.optString("mac")
                        + "|" + source;
                synchronized (seen) {
                    if (!seen.add(key)) continue;
                }
                synchronized (devices) {
                    devices.put(device);
                }
                synchronized (results) {
                    results = devices;
                }
                foundCount.set(devices.length());
                saveState("running", true);
                updateProgressNotification(false);
            }
        } catch (Exception ignored) {
        } finally {
            if (socket != null) {
                openSockets.remove(socket);
                try { socket.close(); } catch (Exception ignored) { }
            }
        }
    }

    private JSONObject parseDiscoveryDevice(String xml, String senderIp, String source) {
        try {
            String ip = firstNonEmpty(parseTag(xml, "IPv4Address"),
                    ipFromXAddrs(parseTag(xml, "XAddrs")), senderIp);
            if (ip == null || ip.isEmpty() || !isPrivateIp(ip)) return null;
            JSONObject device = new JSONObject();
            device.put("source", source);
            device.put("ip", ip);
            device.put("mac", parseTag(xml, "MAC"));
            device.put("model", modelFromSerial(device.optString("serial"), firstNonEmpty(parseTag(xml, "DeviceType"), parseTag(xml, "DeviceDescription"))));
            device.put("serial", firstNonEmpty(parseTag(xml, "DeviceSN"),
                    parseTag(xml, "SerialNumber")));
            device.put("firmware", firstNonEmpty(parseTag(xml, "SoftwareVersion"),
                    parseTag(xml, "FirmwareVersion")));
            device.put("activation", parseTag(xml, "Activated"));
            device.put("name", firstNonEmpty(parseTag(xml, "DeviceName"),
                    scopeValue(xml, "name")));
            return device;
        } catch (Exception e) {
            return null;
        }
    }

    // ------------------------------------------------------------------ finishing

    private void finish(String status, String message) {
        if (!finished.compareAndSet(false, true)) return;
        statusMessage = message == null ? "" : message;
        scanRunning = false;
        if ("discovery".equals(type)) {
            if (discoveryResult == null) {
                discoveryResult = new JSONObject();
                try {
                    discoveryResult.put("devices", results);
                    discoveryResult.put("message", statusMessage);
                } catch (Exception ignored) {
                }
            } else if (!statusMessage.isEmpty()) {
                try {
                    if (discoveryResult.optString("message").isEmpty()) {
                        discoveryResult.put("message", statusMessage);
                    }
                } catch (Exception ignored) {
                }
            }
            emitJs("onDiscovery(" + discoveryResult.toString().replace("</", "<" + (char) 92 + "/") + ")");
        } else {
            emitJs("updateScanProgress(" + doneCount.get() + "," + total + ");"
                    + "scanDone(" + foundCount.get() + ",'"
                    + jsEscape(statusMessage) + "')");
        }
        saveState(status, true);
        showCompletionNotification(status);
        releaseLocks();
        try {
            stopForeground(true);
        } catch (Exception ignored) {
        }
        stopSelf();
    }

    private void saveState(String status, boolean sync) {
        try {
            SharedPreferences.Editor editor =
                    getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit();
            editor.putString("type", type);
            editor.putString("status", status);
            editor.putLong("scan_id", scanId);
            editor.putInt("done", doneCount.get());
            editor.putInt("total", total);
            editor.putInt("found", foundCount.get());
            editor.putString("range", rangeLabel);
            editor.putString("message", statusMessage);
            editor.putLong("updated", System.currentTimeMillis());
            synchronized (results) {
                editor.putString("results", results.toString());
            }
            if (discoveryResult != null) {
                editor.putString("discovery_json", discoveryResult.toString());
            }
            if (sync) {
                editor.commit();
            } else {
                editor.apply();
            }
        } catch (Exception ignored) {
        }
    }

    private void emitJs(String script) {
        Listener current = listener;
        if (current != null) {
            try {
                current.onJs(script);
            } catch (Exception ignored) {
            }
        }
    }

    // ------------------------------------------------------------------ notifications

    private void createChannels() {
        if (Build.VERSION.SDK_INT < 26) return;
        NotificationManager manager =
                (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
        if (manager == null) return;
        NotificationChannel progress = new NotificationChannel(CHANNEL_PROGRESS,
                "Background scans", NotificationManager.IMPORTANCE_LOW);
        progress.setDescription("Shows AinV Solution scan progress while the app is in the background");
        manager.createNotificationChannel(progress);
        NotificationChannel done = new NotificationChannel(CHANNEL_DONE,
                "Scan results", NotificationManager.IMPORTANCE_DEFAULT);
        done.setDescription("Tells you when an AinV Solution scan has finished");
        manager.createNotificationChannel(done);
    }

    private PendingIntent openAppIntent() {
        Intent intent = new Intent(this, MainActivity.class);
        intent.setFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP
                | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        return PendingIntent.getActivity(this, 1, intent,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    private Notification buildProgressNotification() {
        boolean discovery = "discovery".equals(type);
        String title = cancelled.get()
                ? "Stopping AinV Solution scan..."
                : discovery ? "AinV Solution discovery running"
                : "AinV Solution IP scan running";
        String text;
        if (discovery) {
            text = "Searching SADP / ONVIF - found " + foundCount.get()
                    + " device(s). Tap to open AinV Solution.";
        } else if (total > 0) {
            int percent = (int) Math.round(100.0 * doneCount.get() / total);
            text = rangeLabel + " - " + percent + "% (" + doneCount.get()
                    + "/" + total + "), found " + foundCount.get() + " device(s)";
        } else {
            text = rangeLabel + " - starting...";
        }
        Notification.Builder builder = Build.VERSION.SDK_INT >= 26
                ? new Notification.Builder(this, CHANNEL_PROGRESS)
                : new Notification.Builder(this);
        builder.setSmallIcon(android.R.drawable.stat_notify_sync)
                .setContentTitle(title)
                .setContentText(text)
                .setStyle(new Notification.BigTextStyle().bigText(text))
                .setContentIntent(openAppIntent())
                .setOngoing(true)
                .setOnlyAlertOnce(true)
                .setCategory(Notification.CATEGORY_SERVICE)
                .setVisibility(Notification.VISIBILITY_PUBLIC);
        if (!discovery && total > 0) {
            builder.setProgress(total, doneCount.get(), false);
        } else {
            builder.setProgress(0, 0, true);
        }
        if (!cancelled.get()) {
            Intent stop = new Intent(this, ScanService.class);
            stop.setAction(ACTION_STOP);
            PendingIntent stopIntent = PendingIntent.getService(this, 2, stop,
                    PendingIntent.FLAG_UPDATE_CURRENT
                            | PendingIntent.FLAG_IMMUTABLE);
            builder.addAction(android.R.drawable.ic_media_pause, "Stop", stopIntent);
        }
        return builder.build();
    }

    private void updateProgressNotification(boolean force) {
        if (!scanRunning) return;
        long now = System.currentTimeMillis();
        if (!force && now - lastNotificationMs < 700) return;
        lastNotificationMs = now;
        NotificationManager manager =
                (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
        if (manager != null) {
            try {
                manager.notify(NOTIF_PROGRESS, buildProgressNotification());
            } catch (Exception ignored) {
            }
        }
    }

    private void showCompletionNotification(String status) {
        // The in-app status already reports the result when AinV Solution is open;
        // the notification matters when the user has moved on to other apps.
        if (uiForeground) return;
        String title;
        String text;
        int found = foundCount.get();
        String foundText = "Found " + found + " device(s)"
                + (rangeLabel.isEmpty() ? "" : " - " + rangeLabel)
                + ". Tap to view results.";
        if ("complete".equals(status)) {
            title = "discovery".equals(type)
                    ? "AinV Solution discovery complete" : "AinV Solution scan complete";
            text = foundText;
        } else if ("stopped".equals(status)) {
            title = "AinV Solution scan stopped";
            text = foundText;
        } else {
            title = "AinV Solution scan could not finish";
            text = statusMessage.isEmpty() ? foundText : statusMessage;
        }
        Notification.Builder builder = Build.VERSION.SDK_INT >= 26
                ? new Notification.Builder(this, CHANNEL_DONE)
                : new Notification.Builder(this);
        builder.setSmallIcon(android.R.drawable.stat_sys_download_done)
                .setContentTitle(title)
                .setContentText(text)
                .setStyle(new Notification.BigTextStyle().bigText(text))
                .setContentIntent(openAppIntent())
                .setAutoCancel(true)
                .setCategory(Notification.CATEGORY_STATUS)
                .setVisibility(Notification.VISIBILITY_PUBLIC);
        if (Build.VERSION.SDK_INT < 26) {
            builder.setPriority(Notification.PRIORITY_DEFAULT);
        }
        NotificationManager manager =
                (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
        if (manager != null) {
            try {
                manager.notify(NOTIF_DONE, builder.build());
            } catch (Exception ignored) {
            }
        }
    }

    // ------------------------------------------------------------------ locks & helpers

    private void acquireLocks() {
        try {
            PowerManager power =
                    (PowerManager) getSystemService(Context.POWER_SERVICE);
            if (power != null) {
                wakeLock = power.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK,
                        "netvora:scan");
                wakeLock.setReferenceCounted(false);
                wakeLock.acquire(WAKE_LOCK_MS);
            }
        } catch (Exception ignored) {
        }
        if ("discovery".equals(type)) {
            try {
                WifiManager wifi = (WifiManager) getApplicationContext()
                        .getSystemService(Context.WIFI_SERVICE);
                if (wifi != null) {
                    multicastLock = wifi.createMulticastLock("netvora-discovery");
                    multicastLock.setReferenceCounted(false);
                    multicastLock.acquire();
                }
            } catch (Exception ignored) {
            }
        }
    }

    private void releaseLocks() {
        try {
            if (multicastLock != null && multicastLock.isHeld()) {
                multicastLock.release();
            }
        } catch (Exception ignored) {
        }
        multicastLock = null;
        try {
            if (wakeLock != null && wakeLock.isHeld()) {
                wakeLock.release();
            }
        } catch (Exception ignored) {
        }
        wakeLock = null;
    }

    private void closeOpenSockets() {
        synchronized (openSockets) {
            for (DatagramSocket socket : openSockets) {
                try { socket.close(); } catch (Exception ignored) { }
            }
            openSockets.clear();
        }
    }

    private static String safe(String value) {
        return value == null ? "" : value;
    }

    static String jsEscape(String value) {
        if (value == null) return "";
        return value.replace("\\", "\\\\")
                .replace("'", "\\'")
                .replace("\n", "\\n")
                .replace("\r", "\\r");
    }

    private static long ipToLong(String ip) {
        if (ip == null) return -1;
        String[] parts = ip.trim().split("\\.");
        if (parts.length != 4) return -1;
        long value = 0;
        for (String part : parts) {
            try {
                int octet = Integer.parseInt(part.trim());
                if (octet < 0 || octet > 255) return -1;
                value = (value << 8) | octet;
            } catch (Exception e) {
                return -1;
            }
        }
        return value;
    }

    private static String longToIp(long value) {
        return ((value >> 24) & 255) + "." + ((value >> 16) & 255) + "."
                + ((value >> 8) & 255) + "." + (value & 255);
    }

    private static String macForIp(String ip) {
        try (BufferedReader reader = new BufferedReader(new FileReader("/proc/net/arp"))) {
            String line;
            while ((line = reader.readLine()) != null) {
                String[] parts = line.trim().split("\\s+");
                if (parts.length >= 4 && parts[0].equals(ip)
                        && parts[3].contains(":")
                        && !"00:00:00:00:00:00".equals(parts[3])) {
                    return parts[3].toUpperCase();
                }
            }
        } catch (Exception ignored) {
        }
        return "";
    }

    static String modelFromSerial(String serial,String model){model=model==null?"":model.trim();if(!model.isEmpty()&&!model.matches("\\d+"))return model;String s=serial==null?"":serial.trim().toUpperCase();java.util.regex.Matcher m=java.util.regex.Pattern.compile("^([A-Z]{2,4}-[A-Z0-9]+(?:-[A-Z0-9]+)?)").matcher(s);if(!m.find())return model;String v=m.group(1);v=v.replaceAll("(20\\d{2}(0[1-9]|1[0-2])([0-2]\\d|3[01])).*$","");v=v.replaceAll("([A-Z]\\d)\\d{6,}$","$1");return v;}
    private static String parseTag(String xml, String tag) {
        try {
            java.util.regex.Matcher matcher = java.util.regex.Pattern.compile(
                    "<(?:[^:>]+:)?" + tag + "[^>]*>([^<]+)</(?:[^:>]+:)?"
                            + tag + ">").matcher(xml);
            if (matcher.find()) return matcher.group(1).trim();
        } catch (Exception ignored) {
        }
        return "";
    }

    private static String scopeValue(String xml, String key) {
        try {
            java.util.regex.Matcher matcher = java.util.regex.Pattern.compile(
                    "onvif://www\\.onvif\\.org/" + key + "/([^\\s<]+)")
                    .matcher(xml);
            if (matcher.find()) {
                return java.net.URLDecoder.decode(matcher.group(1), "UTF-8");
            }
        } catch (Exception ignored) {
        }
        return "";
    }

    private static String ipFromXAddrs(String xaddrs) {
        if (xaddrs == null) return "";
        java.util.regex.Matcher matcher = java.util.regex.Pattern.compile(
                "(\\d{1,3}\\.\\d{1,3}\\.\\d{1,3}\\.\\d{1,3})").matcher(xaddrs);
        return matcher.find() ? matcher.group(1) : "";
    }

    private static String firstNonEmpty(String... values) {
        for (String value : values) {
            if (value != null && !value.trim().isEmpty()) return value.trim();
        }
        return "";
    }

    private static boolean isPrivateIp(String ip) {
        if (ip == null) return false;
        if (ip.startsWith("10.") || ip.startsWith("192.168.")) return true;
        if (ip.startsWith("172.")) {
            String[] parts = ip.split("\\.");
            if (parts.length == 4) {
                try {
                    int second = Integer.parseInt(parts[1]);
                    return second >= 16 && second <= 31;
                } catch (Exception ignored) {
                }
            }
        }
        return false;
    }
}
