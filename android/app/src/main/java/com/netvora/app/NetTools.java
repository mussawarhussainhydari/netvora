package com.netvora.app;

import android.app.Activity;
import android.content.ContentValues;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.os.Environment;
import android.provider.MediaStore;
import android.util.Base64;
import android.widget.Toast;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStreamReader;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.InetAddress;
import java.nio.charset.StandardCharsets;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Original network helper tools used by the WebView bridge. */
public final class NetTools {
    public interface JsCallback {
        void onJs(String script);
    }

    private NetTools() {
    }

    private static void toast(Activity activity, String message) {
        activity.runOnUiThread(() ->
                Toast.makeText(activity, message, Toast.LENGTH_LONG).show());
    }

    public static void saveCsv(Activity activity, String filename, String content) {
        new Thread(() -> {
            String name = filename == null || filename.trim().isEmpty()
                    ? "netvora-scan.csv" : filename.trim();
            if (!name.toLowerCase().endsWith(".csv")) name += ".csv";
            name = name.replaceAll("[^A-Za-z0-9._-]", "_");
            byte[] bytes = (content == null ? "" : content)
                    .getBytes(StandardCharsets.UTF_8);
            try {
                if (Build.VERSION.SDK_INT >= 29) {
                    ContentValues values = new ContentValues();
                    values.put(MediaStore.Downloads.DISPLAY_NAME, name);
                    values.put(MediaStore.Downloads.MIME_TYPE, "text/csv");
                    values.put(MediaStore.Downloads.RELATIVE_PATH,
                            Environment.DIRECTORY_DOWNLOADS);
                    Uri uri = activity.getContentResolver().insert(
                            MediaStore.Downloads.EXTERNAL_CONTENT_URI, values);
                    if (uri == null) throw new IllegalStateException("No download URI");
                    try (OutputStream out = activity.getContentResolver()
                            .openOutputStream(uri)) {
                        if (out == null) throw new IllegalStateException("Cannot open file");
                        out.write(bytes);
                    }
                    toast(activity, "CSV saved to Downloads/" + name);
                } else {
                    File dir = activity.getExternalFilesDir(
                            Environment.DIRECTORY_DOWNLOADS);
                    if (dir == null) dir = activity.getFilesDir();
                    File file = new File(dir, name);
                    try (FileOutputStream out = new FileOutputStream(file)) {
                        out.write(bytes);
                    }
                    toast(activity, "CSV saved to " + file.getAbsolutePath());
                }
            } catch (Exception e) {
                toast(activity, "CSV export failed: " + e.getMessage());
            }
        }, "netvora-csv").start();
    }


    /** Save a report file to Downloads and verify the written size.
        Callback JS: window.onFileSaved(id, ok, name, message). */
    public static void saveFileBase64(Activity activity, String id, String filename,
                                      String mime, String base64, JsCallback callback) {
        new Thread(() -> {
            String name = filename == null || filename.trim().isEmpty()
                    ? "ainview-report.xlsx" : filename.trim();
            name = name.replaceAll("[^A-Za-z0-9._-]", "_");
            String type = mime == null || mime.trim().isEmpty()
                    ? "application/octet-stream" : mime.trim();
            boolean ok = false;
            String message;
            try {
                byte[] bytes = Base64.decode(base64 == null ? "" : base64, Base64.DEFAULT);
                if (bytes.length == 0) throw new IllegalStateException("Empty file");
                long written;
                if (Build.VERSION.SDK_INT >= 29) {
                    ContentValues values = new ContentValues();
                    values.put(MediaStore.Downloads.DISPLAY_NAME, name);
                    values.put(MediaStore.Downloads.MIME_TYPE, type);
                    values.put(MediaStore.Downloads.RELATIVE_PATH,
                            Environment.DIRECTORY_DOWNLOADS);
                    values.put(MediaStore.Downloads.IS_PENDING, 1);
                    Uri uri = activity.getContentResolver().insert(
                            MediaStore.Downloads.EXTERNAL_CONTENT_URI, values);
                    if (uri == null) throw new IllegalStateException("No download URI");
                    try (OutputStream out = activity.getContentResolver()
                            .openOutputStream(uri)) {
                        if (out == null) throw new IllegalStateException("Cannot open file");
                        out.write(bytes);
                        out.flush();
                    }
                    written = 0;
                    try (InputStream in = activity.getContentResolver()
                            .openInputStream(uri)) {
                        if (in == null) throw new IllegalStateException("Cannot verify file");
                        byte[] buf = new byte[8192];
                        int n;
                        while ((n = in.read(buf)) > 0) written += n;
                    }
                    if (written != bytes.length)
                        throw new IllegalStateException("Written size mismatch");
                    ContentValues done = new ContentValues();
                    done.put(MediaStore.Downloads.IS_PENDING, 0);
                    activity.getContentResolver().update(uri, done, null, null);
                } else {
                    File dir = activity.getExternalFilesDir(
                            Environment.DIRECTORY_DOWNLOADS);
                    if (dir == null) dir = activity.getFilesDir();
                    if (!dir.exists()) dir.mkdirs();
                    File file = new File(dir, name);
                    try (FileOutputStream out = new FileOutputStream(file)) {
                        out.write(bytes);
                        out.flush();
                    }
                    written = file.length();
                    if (written != bytes.length)
                        throw new IllegalStateException("Written size mismatch");
                }
                ok = true;
                message = "Saved to Downloads/" + name + " (" + written + " bytes)";
                toast(activity, message);
            } catch (Exception e) {
                message = "Save failed: " + e.getMessage();
                toast(activity, message);
            }
            if (callback != null) {
                callback.onJs("window.onFileSaved&&window.onFileSaved('"
                        + ScanService.jsEscape(id == null ? "" : id) + "'," + ok + ",'"
                        + ScanService.jsEscape(name) + "','"
                        + ScanService.jsEscape(message) + "')");
            }
        }, "ainview-save-file").start();
    }

    public static void wakeOnLan(Activity activity, String mac, String broadcast,
                                 JsCallback callback) {
        new Thread(() -> {
            String message;
            try {
                byte[] macBytes = parseMac(mac);
                byte[] packet = new byte[102];
                for (int i = 0; i < 6; i++) packet[i] = (byte) 0xff;
                for (int i = 0; i < 16; i++) {
                    System.arraycopy(macBytes, 0, packet, 6 + i * 6, 6);
                }
                String target = broadcast == null || broadcast.trim().isEmpty()
                        ? "255.255.255.255" : broadcast.trim();
                try (DatagramSocket socket = new DatagramSocket()) {
                    socket.setBroadcast(true);
                    InetAddress address = InetAddress.getByName(target);
                    for (int port : new int[]{9, 7}) {
                        socket.send(new DatagramPacket(packet, packet.length,
                                address, port));
                    }
                }
                message = "Wake-on-LAN magic packet sent to " + mac
                        + " via " + target + " (ports 9 and 7).";
            } catch (Exception e) {
                message = "Wake-on-LAN failed: " + e.getMessage();
            }
            if (callback != null) {
                callback.onJs("onToolResult('wol','"
                        + ScanService.jsEscape(message) + "')");
            }
            toast(activity, message);
        }, "netvora-wol").start();
    }

    private static byte[] parseMac(String mac) {
        if (mac == null) throw new IllegalArgumentException("Enter a MAC address");
        String hex = mac.replaceAll("[^0-9A-Fa-f]", "");
        if (hex.length() != 12) {
            throw new IllegalArgumentException("Enter a valid MAC address");
        }
        byte[] bytes = new byte[6];
        for (int i = 0; i < 6; i++) {
            bytes[i] = (byte) Integer.parseInt(hex.substring(i * 2, i * 2 + 2), 16);
        }
        return bytes;
    }

    public static void pingHost(String host, int seq, JsCallback callback) {
        new Thread(() -> {
            double ms = pingOnce(host, -1);
            if (callback != null) {
                callback.onJs("onPingResult(" + seq + "," + ms + ",'"
                        + ScanService.jsEscape(host == null ? "" : host.trim())
                        + "')");
            }
        }, "netvora-ping").start();
    }

    /** Returns round-trip ms, or -1 when there is no reply. */
    private static double pingOnce(String host, int ttl) {
        if (host == null || host.trim().isEmpty()) return -1;
        String target = host.trim();
        if (!target.matches("[A-Za-z0-9._-]{1,253}")) return -1;
        try {
            ProcessBuilder builder = ttl > 0
                    ? new ProcessBuilder("/system/bin/ping", "-c", "1", "-W", "1",
                    "-t", String.valueOf(ttl), target)
                    : new ProcessBuilder("/system/bin/ping", "-c", "1", "-W", "1",
                    target);
            builder.redirectErrorStream(true);
            Process process = builder.start();
            StringBuilder output = new StringBuilder();
            try (BufferedReader reader = new BufferedReader(
                    new InputStreamReader(process.getInputStream()))) {
                String line;
                while ((line = reader.readLine()) != null) {
                    output.append(line).append('\n');
                }
            }
            process.waitFor();
            Matcher matcher = Pattern.compile("time[=<]([0-9.]+)\\s*ms")
                    .matcher(output);
            if (matcher.find()) return Double.parseDouble(matcher.group(1));
        } catch (Exception ignored) {
        }
        return -1;
    }

    public static void tracerouteHost(String host, JsCallback callback) {
        new Thread(() -> {
            String target = host == null ? "" : host.trim();
            String targetIp = target;
            try {
                targetIp = InetAddress.getByName(target).getHostAddress();
            } catch (Exception ignored) {
            }
            for (int ttl = 1; ttl <= 20; ttl++) {
                String hopIp = "*";
                double ms = -1;
                boolean reached = false;
                if (target.matches("[A-Za-z0-9._-]{1,253}")) {
                    try {
                        ProcessBuilder builder = new ProcessBuilder(
                                "/system/bin/ping", "-c", "1", "-W", "1",
                                "-t", String.valueOf(ttl), target);
                        builder.redirectErrorStream(true);
                        Process process = builder.start();
                        StringBuilder output = new StringBuilder();
                        try (BufferedReader reader = new BufferedReader(
                                new InputStreamReader(process.getInputStream()))) {
                            String line;
                            while ((line = reader.readLine()) != null) {
                                output.append(line).append('\n');
                            }
                        }
                        process.waitFor();
                        Matcher from = Pattern.compile(
                                "[Ff]rom\\s+([0-9]+\\.[0-9]+\\.[0-9]+\\.[0-9]+)")
                                .matcher(output);
                        if (from.find()) hopIp = from.group(1);
                        Matcher time = Pattern.compile("time[=<]([0-9.]+)\\s*ms")
                                .matcher(output);
                        if (time.find()) {
                            ms = Double.parseDouble(time.group(1));
                            if ("*".equals(hopIp)) hopIp = targetIp;
                            reached = true;
                        }
                    } catch (Exception ignored) {
                    }
                }
                boolean done = reached || ttl == 20;
                if (callback != null) {
                    callback.onJs("onTracerouteLine(" + ttl + ",'"
                            + ScanService.jsEscape(hopIp) + "'," + ms + ","
                            + done + ")");
                }
                if (done) break;
            }
        }, "netvora-traceroute").start();
    }

    public static void openRtsp(Activity activity, String url) {
        activity.runOnUiThread(() -> {
            String target = url == null ? "" : url.trim();
            if (!target.toLowerCase().startsWith("rtsp://")) {
                Toast.makeText(activity, "Enter an rtsp:// stream URL",
                        Toast.LENGTH_LONG).show();
                return;
            }
            try {
                Intent intent = new Intent(Intent.ACTION_VIEW, Uri.parse(target));
                intent.setDataAndType(Uri.parse(target), "video/*");
                activity.startActivity(intent);
            } catch (Exception e) {
                try {
                    Intent intent = new Intent(Intent.ACTION_VIEW, Uri.parse(target));
                    activity.startActivity(intent);
                } catch (Exception ignored) {
                    Toast.makeText(activity,
                            "No RTSP player found. Install VLC, then try again.",
                            Toast.LENGTH_LONG).show();
                }
            }
        });
    }
}
