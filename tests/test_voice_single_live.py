import pathlib
R = pathlib.Path(__file__).resolve().parent.parent
a = (R/"assistant.js").read_text(); nt = (R/"net_tools.py").read_text()
j = (R/"android/app/src/main/java/com/netvora/app/AssistantFeatures.java").read_text()
m = (R/"android/app/src/main/java/com/netvora/app/MainActivity.java").read_text()
for src in (a, nt, j):
    # single playback + generation token + toggle
    assert "stopAllAudio" in src and "PLAY_GEN" in src and "SPEAKING_KEY===key" in src
    assert "gen!==PLAY_GEN" in src  # stale TTS replies dropped
    assert "speakFallback" not in src  # no silent different-voice fallback
    assert "voiceFailNote" in src and "koi dusri awaz nahi sunai" in src
    # settings voice selection incl. phone Urdu + preview
    assert 'value="phone-ur"' in src and "ainvVoicePreview" in src and "Awaz test karein" in src
    assert "VOICE_CHOICES" in src
    # Live Voice
    assert "ainvLiveBtn" in src and "ainvLivePanel" in src and "ainvLiveEnd" in src
    # white pill waveform-bars+sparkle icon (reference) left of message box, rainbow glow blink online / muted offline / strong glow active
    assert "ainvLiveBlink" in src and "ainvLiveOnline" in src and "ainvLiveOffline" in src and "ainvLiveActive" in src
    assert "background:#ffffff" in src and "border-radius:999px" in src  # white pill
    assert "rgba(66,133,244" in src and "rgba(234,67,53" in src and "rgba(52,168,83" in src and "rgba(251,188,5" in src  # rainbow glow
    assert '<rect x="13.8" y="9.5" width="3.4" height="15.5" rx="1.7"/>' in src  # tall middle waveform bar, black on white
    assert '<circle cx="15" cy="17" r="3"/>' not in src  # no network nodes in live icon
    assert "updateLiveBtn" in src and "data-state" in src
    assert src.index('id="ainvLiveBtn"') < src.index('id="ainvInput"')  # left of message box
    assert "&#9679; Live Voice</button>" not in src  # big top bar removed
    assert "if(LIVE.active)stopLive(false);else startLive();" in src  # icon toggles live
    assert "gemini-live-1" in src and "gemini-4-live" in src and "BidiGenerateContent" in src
    assert "inputAudioTranscription" in src and "outputAudioTranscription" in src
    assert "interrupted" in src and "liveFlushPlayback" in src  # barge-in
    assert "voiceName:LIVE.voice" in src  # selected voice only in Live
    assert "Password kabhi mat mango" in src
assert "onPermissionRequest" in m and "RESOURCE_AUDIO_CAPTURE" in m
assert "pendingSpeakText = null; pendingSpeakLang = null" in m  # stop drops queued TTS
print("voice single playback + live static ok")

# v1.5.12.26 Live mic fix: native Android mic + honest errors + dedupe
man = (R/"android/app/src/main/AndroidManifest.xml").read_text()
assert "MODIFY_AUDIO_SETTINGS" in man  # WebView capture ke liye lazmi, missing tha
for src in (a, nt, j):
    assert "liveMicErrorMsg" in src and "NotReadableError" in src and "NotFoundError" in src
    assert "Mic permission nahi mili" not in src  # har error ko permission nahi kehna
    assert "ainvLiveError" in src and "lastFail" in src  # ek saaf bubble, dedupe
    assert "LIVE.starting" in src  # rapid taps guard
    assert "AinVLiveMic" in src and "Android.startLiveMic" in src and "audio/pcm;rate=16000" in src
assert "AudioRecord" in m and "VOICE_COMMUNICATION" in m and "16000" in m
assert "startLiveMic" in m and "stopLiveMic" in m and "pendingLiveMic" in m
assert "byte[3200]" in m  # 100ms PCM16 chunk
assert "PERMISSION_DENIED" in m and "MIC_BUSY" in m and "NO_MIC" in m
print("live mic fix static ok")
