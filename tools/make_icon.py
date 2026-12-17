#!/usr/bin/env python3
"""Generate AinView.ico from assets/ainview-logo.b64 (CI runs this).

Also writes netvora.ico with the same AinView logo so an older EXE
workflow that still references netvora.ico keeps building.
"""
import base64
import io
import pathlib

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
raw = base64.b64decode((ROOT / "assets" / "ainview-logo.b64").read_text())
img = Image.open(io.BytesIO(raw)).convert("RGBA")
sizes = [(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
for name in ("AinView.ico", "netvora.ico"):
    img.save(ROOT / name, sizes=sizes)
    print(name, "written")
