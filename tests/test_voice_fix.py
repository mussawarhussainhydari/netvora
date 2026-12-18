import pathlib
R=pathlib.Path(__file__).resolve().parent.parent
a=(R/"assistant.js").read_text(); nt=(R/"net_tools.py").read_text()
j=(R/"android/app/src/main/java/com/netvora/app/AssistantFeatures.java").read_text()
m=(R/"android/app/src/main/java/com/netvora/app/MainActivity.java").read_text()
mf=(R/"android/app/src/main/AndroidManifest.xml").read_text()
for src in (a,nt,j):
    assert "Sun rahi hun... bolen." not in src  # purana chat bubble; Live status label theek hai
    assert "AinVVoice" in src and "ainvVoiceStatus" in src and "Recording " in src
    assert "Android.startVoice" in src and "interimResults=true" in src
    assert "Assalam-o-Alaikum ka jawab Walaikum Assalam" in src
    assert "Hi/Hello ka jawab Hi/Hello" in src
assert "RECORD_AUDIO" in mf and "RecognitionService" in mf
assert "SpeechRecognizer.createSpeechRecognizer" in m
assert 'startVoiceNative("ur-PK")' in m and 'startVoiceNative("en-US")' in m
assert "onPartialResults" in m and "REQUEST_RECORD_AUDIO" in m
assert "postDelayed(voiceTimeout, voiceNoteMode ? 60000 : 15000)" in m
print("voice fix ok")
