import pathlib
R = pathlib.Path(__file__).resolve().parent.parent
srcs = [
    (R / "assistant.js").read_text(),
    (R / "net_tools.py").read_text(),
    (R / "android/app/src/main/java/com/netvora/app/AssistantFeatures.java").read_text(),
]
for src in srcs:
    # Old preview TTS model shuts down 2026-12-18; never ship it again.
    assert "gemini-2.5-flash-preview-tts" not in src
    assert "gemini-2.5-pro-preview-tts" not in src
    assert "gemini-3.1-flash-tts-preview" not in src
    assert "models/gemini-3.8-flash-lite-tts:generateContent" in src
    # 3.8 reads the transcript word for word: no style instruction in the text.
    assert "Say this in smooth" not in src
    assert "parts:[{text:text}]" in src
    # 3.8 returns a finished WAV: pass RIFF through, wrap only raw PCM.
    assert "bin.slice(0,4)==='RIFF'" in src
    assert "audioUrl(d.data,d.mimeType||d.mime_type)" in src
    # Aoede tested best for Urdu/Roman Urdu/mixed lines; Kore stays selectable.
    assert "||'Aoede'" in src
    assert '<option value="Aoede">Aoede (smooth Urdu, default)</option><option value="Kore">Kore</option>' in src
    # Emojis are stripped before speaking so they are not read as syllables.
    assert "1F000" in src
print("tts model migration ok")
