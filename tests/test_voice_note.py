import pathlib
R=pathlib.Path(__file__).resolve().parent.parent
a=(R/"assistant.js").read_text(); nt=(R/"net_tools.py").read_text()
j=(R/"android/app/src/main/java/com/netvora/app/AssistantFeatures.java").read_text().replace('""";\n    }\n    private static String js2() {\n        return """\n','').replace('""";\n    }\n    private static String js3() {\n        return """\n','').replace('\\\\','\\')
m=(R/"android/app/src/main/java/com/netvora/app/MainActivity.java").read_text()
for src in (a,nt,j):
    assert "handleVoiceNote" in src and "ainvVoiceNote" in src
    assert "Android.startVoiceNote" in src and "Android.stopVoiceNote" in src
    assert "MediaRecorder" in src and "getUserMedia" in src
    assert "geminiTranscribe" in src and "inlineData" in src
    assert "spokenText" in src and "Password chat mein likha hai" in src
    assert "speakText" in src and "speechSynthesis" in src
    assert "Sun rahi hun... bolen." not in src  # purana chat bubble; Live status label theek hai
assert a.strip() in nt and a.strip() in j, "assistant copies out of sync"
# Android native: record + transcript + TTS
assert "android.media.MediaRecorder" in m and "ainv_voice_note.m4a" in m
assert "startVoiceNoteNative" in m and "stopVoiceNoteNative" in m and "deliverVoiceNote" in m
assert "android.speech.tts.TextToSpeech" in m and "speakTextNative" in m
assert "onVoiceNote(" in m
print("voice note ok")
