#!/usr/bin/env python3
"""Generate netvora.ico (CI runs this; no binary icon in repo)."""
from PIL import Image, ImageDraw, ImageFont
img = Image.new('RGBA', (256, 256), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.rounded_rectangle([8, 8, 248, 248], radius=48, fill=(11, 46, 37, 255))
d.rounded_rectangle([8, 8, 248, 248], radius=48, outline=(24, 160, 88, 255), width=10)
try:
    f = ImageFont.truetype('arialbd.ttf', 150)
except Exception:
    try:
        f = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 150)
    except Exception:
        f = ImageFont.load_default()
d.text((128, 128), 'N', font=f, fill=(255, 255, 255, 255), anchor='mm')
img.save('netvora.ico', sizes=[(16,16),(32,32),(48,48),(64,64),(128,128),(256,256)])
print('netvora.ico written')
