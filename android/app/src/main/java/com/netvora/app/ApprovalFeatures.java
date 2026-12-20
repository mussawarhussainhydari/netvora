package com.netvora.app;

import android.app.Activity;
import android.content.Context;
import android.content.SharedPreferences;
import android.hardware.biometrics.BiometricManager;
import android.hardware.biometrics.BiometricPrompt;
import android.os.Build;
import android.os.CancellationSignal;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyPermanentlyInvalidatedException;
import android.security.keystore.KeyProperties;
import android.util.Base64;
import android.webkit.JavascriptInterface;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.InetAddress;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import java.util.concurrent.Executor;
import java.util.function.Consumer;

import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/**
 * AinV Agent mobile approval (pairing phase, NOT released).
 *
 * Security model:
 * - Pairing uses a short one-time code shown on the laptop (5 min,
 *   max 5 wrong tries); NO token is ever shown or pasted. The agent
 *   returns the approver token once, native-code only, and it is
 *   encrypted with an
 *   Android Keystore AES-GCM key that REQUIRES user authentication
 *   (biometric or device credential) for every decrypt. Only ciphertext
 *   is stored in SharedPreferences. The plain token never reaches JS,
 *   never leaves the phone except as a Bearer header to the laptop agent
 *   over the Tailscale tailnet (100.64.0.0/10 only, enforced here too).
 * - Every approve/deny/revoke first decrypts via BiometricPrompt
 *   CryptoObject, so a stolen unlocked phone still cannot approve
 *   without Mussawar's finger/PIN.
 * - No token, no pairing: JS only sees paired/not-paired and results.
 *
 * Integration: see INTEGRATION.md in this folder.
 */
public final class ApprovalFeatures {
    private static final String PREFS = "ainv_agent_approval";
    private static final String KEY_ALIAS = "ainv_agent_approver_key";
    private static final int AGENT_PORT = 8767;

    private final Activity activity;
    private final Consumer<String> js; // callJs(script) in MainActivity

    public ApprovalFeatures(Activity activity, Consumer<String> js) {
        this.activity = activity;
        this.js = js;
    }

    // ---------- JS bridge (token never crosses this boundary) ----------
    public final class Bridge {
        @JavascriptInterface public boolean agentPaired() { return isPaired(); }
        @JavascriptInterface public String agentHost() { return prefs().getString("host", ""); }
        /** Pair: host = laptop tailnet IP, code = 8-digit laptop code. */
        @JavascriptInterface public void agentPair(String host, String code) {
            pair(host, code);
        }
        @JavascriptInterface public void agentUnpair() { unpair(); }
        @JavascriptInterface public void agentRefresh() { withToken(t -> {
            JSONObject st = http("GET", "/v1/status", t, null);
            JSONObject ap = http("GET", "/v1/approvals", t, null);
            emit("window.AinVAgentData&&AinVAgentData(" + st + "," + ap + ")");
        }); }
        @JavascriptInterface public void agentDecide(String id, boolean approve) {
            withToken(t -> emit("window.AinVAgentResult&&AinVAgentResult("
                + http("POST", "/v1/approvals/" + id + "/" + (approve ? "approve" : "deny"), t, "{}") + ")"));
        }
        @JavascriptInterface public void agentRevoke() {
            withToken(t -> emit("window.AinVAgentResult&&AinVAgentResult("
                + http("POST", "/v1/revoke", t, "{}") + ")"));
        }
    }

    // ---------- pairing ----------
    private SharedPreferences prefs() {
        return activity.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }
    private boolean isPaired() { return prefs().contains("cipher"); }

    private void pair(String host, String code) {
        // Network + biometric: run off the JS thread, prompt on UI thread.
        new Thread(() -> {
            try {
                if (!isTailnetHost(host)) { emitErr("Laptop address must be a Tailscale 100.x address"); return; }
                String digits = code == null ? "" : code.replaceAll("\\D", "");
                if (digits.length() != 8) { emitErr("Enter the 8-digit pairing code"); return; }
                JSONObject body = new JSONObject().put("code", digits);
                JSONObject res = httpRaw(host.trim(), "POST", "/v1/pair", null, body.toString());
                String token = res.optString("approver_token", "");
                if (res.has("error") || token.length() < 32) {
                    emitErr(res.optString("error", "Pairing failed")); return;
                }
                Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
                cipher.init(Cipher.ENCRYPT_MODE, getOrCreateKey());
                authenticate(cipher, authed -> {
                    try {
                        byte[] ct = authed.doFinal(token.getBytes(StandardCharsets.UTF_8));
                        prefs().edit()
                            .putString("host", host.trim())
                            .putString("iv", Base64.encodeToString(authed.getIV(), Base64.NO_WRAP))
                            .putString("cipher", Base64.encodeToString(ct, Base64.NO_WRAP))
                            .apply();
                        emit("window.AinVAgentPaired&&AinVAgentPaired(true)");
                    } catch (Exception e) { emitErr("Pairing failed"); }
                });
            } catch (Exception e) { emitErr("Pairing failed: " + safe(e)); }
        }).start();
    }

    private void unpair() {
        prefs().edit().clear().apply();
        try {
            KeyStore ks = KeyStore.getInstance("AndroidKeyStore");
            ks.load(null); ks.deleteEntry(KEY_ALIAS);
        } catch (Exception ignored) { }
        emit("window.AinVAgentPaired&&AinVAgentPaired(false)");
    }

    // ---------- token use: biometric decrypt, then one API call ----------
    private interface TokenUse { void run(String token) throws Exception; }

    private void withToken(TokenUse use) {
        if (!isPaired()) { emitErr("Not paired"); return; }
        try {
            Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
            byte[] iv = Base64.decode(prefs().getString("iv", ""), Base64.NO_WRAP);
            cipher.init(Cipher.DECRYPT_MODE, getOrCreateKey(), new GCMParameterSpec(128, iv));
            authenticate(cipher, authed -> {
                try {
                    byte[] pt = authed.doFinal(Base64.decode(
                        prefs().getString("cipher", ""), Base64.NO_WRAP));
                    String token = new String(pt, StandardCharsets.UTF_8);
                    new Thread(() -> {
                        try { use.run(token); }
                        catch (Exception e) { emitErr("Agent unreachable: " + safe(e)); }
                    }).start();
                } catch (Exception e) { emitErr("Unlock failed"); }
            });
        } catch (KeyPermanentlyInvalidatedException e) {
            // Fingerprint/PIN changed since pairing: token is gone by design.
            unpair(); emitErr("Biometrics changed - pair again");
        } catch (Exception e) { emitErr("Unlock failed: " + safe(e)); }
    }

    private SecretKey getOrCreateKey() throws Exception {
        KeyStore ks = KeyStore.getInstance("AndroidKeyStore");
        ks.load(null);
        if (ks.containsAlias(KEY_ALIAS)) {
            return ((KeyStore.SecretKeyEntry) ks.getEntry(KEY_ALIAS, null)).getSecretKey();
        }
        KeyGenerator gen = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore");
        KeyGenParameterSpec.Builder b = new KeyGenParameterSpec.Builder(KEY_ALIAS,
                KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
            .setKeySize(256)
            .setUserAuthenticationRequired(true)
            .setInvalidatedByBiometricEnrollment(true);
        if (Build.VERSION.SDK_INT >= 30) {
            b.setUserAuthenticationParameters(0,
                KeyProperties.AUTH_BIOMETRIC_STRONG | KeyProperties.AUTH_DEVICE_CREDENTIAL);
        } else {
            // API 24-29: validity window 0 = auth for every use (CryptoObject).
            b.setUserAuthenticationValidityDurationSeconds(-1);
        }
        gen.init(b.build());
        return gen.generateKey();
    }

    private void authenticate(Cipher cipher, Consumer<Cipher> ok) {
        activity.runOnUiThread(() -> {
            if (Build.VERSION.SDK_INT < 28) { emitErr("Android 9+ required for approval"); return; }
            Executor exec = activity.getMainExecutor();
            BiometricPrompt.Builder b = new BiometricPrompt.Builder(activity)
                .setTitle("AinV Agent")
                .setSubtitle("Confirm it is you");
            if (Build.VERSION.SDK_INT >= 30) {
                b.setAllowedAuthenticators(BiometricManager.Authenticators.BIOMETRIC_STRONG
                    | BiometricManager.Authenticators.DEVICE_CREDENTIAL);
            } else {
                b.setDeviceCredentialAllowed(true);
            }
            b.build().authenticate(new BiometricPrompt.CryptoObject(cipher),
                new CancellationSignal(), exec,
                new BiometricPrompt.AuthenticationCallback() {
                    @Override public void onAuthenticationSucceeded(
                            BiometricPrompt.AuthenticationResult r) {
                        ok.accept(r.getCryptoObject().getCipher());
                    }
                    @Override public void onAuthenticationError(int code, CharSequence msg) {
                        emitErr("Authentication cancelled");
                    }
                });
        });
    }

    // ---------- agent HTTP (tailnet only) ----------
    static boolean isTailnetHost(String host) {
        try {
            byte[] a = InetAddress.getByName(host.trim()).getAddress();
            if (a.length != 4) return false;
            int first = a[0] & 0xFF, second = a[1] & 0xFF;
            return first == 100 && second >= 64 && second <= 127; // 100.64.0.0/10
        } catch (Exception e) { return false; }
    }

    private JSONObject http(String method, String path, String token, String body) throws Exception {
        return httpRaw(prefs().getString("host", ""), method, path, token, body);
    }

    private JSONObject httpRaw(String host, String method, String path,
                               String token, String body) throws Exception {
        if (!isTailnetHost(host)) throw new IllegalStateException("host not on tailnet");
        HttpURLConnection c = (HttpURLConnection)
            new URL("http://" + host + ":" + AGENT_PORT + path).openConnection();
        c.setRequestMethod(method);
        c.setConnectTimeout(8000); c.setReadTimeout(15000);
        if (token != null) c.setRequestProperty("Authorization", "Bearer " + token);
        if (body != null) {
            c.setDoOutput(true);
            c.setRequestProperty("Content-Type", "application/json");
            try (OutputStream os = c.getOutputStream()) {
                os.write(body.getBytes(StandardCharsets.UTF_8));
            }
        }
        int code = c.getResponseCode();
        BufferedReader r = new BufferedReader(new InputStreamReader(
            code < 400 ? c.getInputStream() : c.getErrorStream(), StandardCharsets.UTF_8));
        StringBuilder sb = new StringBuilder(); String line;
        while ((line = r.readLine()) != null) sb.append(line);
        JSONObject obj = sb.length() == 0 ? new JSONObject() : new JSONObject(sb.toString());
        obj.put("_http", code);
        return obj;
    }

    private void emit(String script) { activity.runOnUiThread(() -> js.accept(script)); }
    private void emitErr(String msg) {
        emit("window.AinVAgentError&&AinVAgentError(" + JSONObject.quote(msg) + ")");
    }
    private static String safe(Exception e) {
        String m = e.getMessage();
        return m == null ? e.getClass().getSimpleName() : m.replaceAll("[^A-Za-z0-9 .:_-]", "");
    }

    /** Approval screen script (English only, button names only). */
    public static String js() { return APPROVAL_JS; }
    private static final String APPROVAL_JS = """
(function(){
'use strict';
function $(i){return document.getElementById(i);}
function esc(v){return String(v==null?'':v).replace(/&/g,'&amp;').replace(/</g,'&lt;');}
var B=(typeof Android!=='undefined'&&Android.agentPaired)?Android:null;
function mins(exp){var s=Math.max(0,exp-Math.floor(Date.now()/1000));
  return Math.floor(s/60)+':'+('0'+(s%60)).slice(-2);}
window.AinVAgentError=function(m){var e=$('agentMsg');if(e)e.textContent=m;};
window.AinVAgentPaired=function(ok){render();var e=$('agentMsg');
  if(e)e.textContent=ok?'Paired':'Not paired';};
window.AinVAgentResult=function(r){var e=$('agentMsg');
  if(e)e.textContent=r&&r.error?r.error:('Done: '+(r.status||'ok'));
  if(B)B.agentRefresh();};
window.AinVAgentData=function(st,ap){
  var s=$('agentStatus'),l=$('agentPending');if(!s)return;
  s.innerHTML='<div class="card">Agent: <b>'+(st.error?'Offline':'Online')+'</b>'
    +' &nbsp; Dry-run: <b>'+(st.dry_run?'ON':'OFF')+'</b>'
    +' &nbsp; Kill switch: <b>'+(st.kill_switch?'ON':'Off')+'</b></div>';
  var p=(ap&&ap.pending)||[];
  l.innerHTML=p.length?p.map(function(x){
    return '<div class="card"><b>'+esc(x.summary)+'</b>'
      +'<div>Expires in '+mins(x.expires)+'</div>'
      +'<button class="btn danger" onclick="AinVAgentDecide(\\''+x.id+'\\',false)">Deny</button> '
      +'<button class="btn ok" onclick="AinVAgentDecide(\\''+x.id+'\\',true)">Approve</button></div>';
  }).join(''):'<div class="card">No pending requests</div>';
};
window.AinVAgentDecide=function(id,ok){if(B)B.agentDecide(id,ok);};
window.AinVAgentPair=function(){if(!B)return;
  B.agentPair($('agentHost').value.trim(),$('agentCode').value.trim());
  $('agentCode').value='';};
window.AinVAgentRevoke=function(){
  if(confirm('Revoke all laptop access?'))B.agentRevoke();};
function render(){
  var root=$('page-agent');if(!root)return;
  var paired=B&&B.agentPaired();
  root.innerHTML='<h2>Laptop Approval</h2><div id="agentMsg"></div>'
    +(paired
      ? '<div id="agentStatus"></div><div id="agentPending"></div>'
        +'<button class="btn" onclick="Android.agentRefresh()">Refresh</button> '
        +'<button class="btn danger" onclick="AinVAgentRevoke()">Revoke Access</button> '
        +'<button class="btn" onclick="Android.agentUnpair()">Unpair</button>'
      : '<div class="card"><input id="agentHost" placeholder="Laptop Tailscale IP (100.x.x.x)">'
        +'<input id="agentCode" inputmode="numeric" autocomplete="one-time-code" placeholder="Pairing code (8 digits)">'
        +'<button class="btn ok" onclick="AinVAgentPair()">Pair</button></div>');
  if(paired)B.agentRefresh();
}
window.AinVAgentRender=render;
document.addEventListener('DOMContentLoaded',render);
})();
""";
}
