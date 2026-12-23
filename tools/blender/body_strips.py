"""Joins the preview frames of build_body.py into one picture per clip (side above, three quarters below).

    python tools/blender/body_strips.py <frames dir> <out dir> [rows per sheet]
"""
import os
import sys

from PIL import Image, ImageDraw

src, out = sys.argv[1], sys.argv[2]
per = int(sys.argv[3]) if len(sys.argv) > 3 else 1
os.makedirs(out, exist_ok=True)
names = []
for f in sorted(os.listdir(src)):
    name = f.split("__")[0]
    if f.endswith(".png") and "__" in f and name not in names:
        names.append(name)
sheets = []
for name in names:
    strip = Image.new("RGBA", (260 * 8, 640), (150, 156, 165, 255))
    for r, view in enumerate(("side", "quarter")):
        for i in range(8):
            im = Image.open(os.path.join(src, "%s__%s__%d.png" % (name, view, i))).convert("RGBA")
            strip.alpha_composite(im, (260 * i, 320 * r))
    d = ImageDraw.Draw(strip)
    d.text((6, 6), name, fill=(0, 0, 0, 255))
    for i in range(1, 8):
        d.line((260 * i, 0, 260 * i, 640), fill=(110, 116, 125, 255))
    sheets.append(strip)
for k in range(0, len(sheets), per):
    page = Image.new("RGB", (260 * 8, 640 * len(sheets[k:k + per])))
    for j, s in enumerate(sheets[k:k + per]):
        page.paste(s.convert("RGB"), (0, 640 * j))
    path = os.path.join(out, "%s.png" % names[k])
    page.save(path)
    print(path)
