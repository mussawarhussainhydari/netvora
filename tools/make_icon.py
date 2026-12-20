#!/usr/bin/env python3
"""Generate the AinV Solution icon from assets/ainview-logo.b64 (CI runs this).

Writes assets/ainview.ico (EXE workflow --icon / --add-data path),
AinV-Solution.ico at repo root (installer SetupIconFile), plus legacy
AinView.ico and netvora.ico
with the same logo so an older EXE workflow that still
references netvora.ico keeps building.
"""
import base64
import io
import pathlib

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
raw = base64.b64decode((ROOT / "assets" / "ainview-logo.b64").read_text())
img = Image.open(io.BytesIO(raw)).convert("RGBA")
sizes = [(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
for rel in ("assets/ainview.ico", "AinV-Solution.ico", "AinView.ico", "netvora.ico"):
    out = ROOT / rel
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, sizes=sizes)
    print(rel, "written")
