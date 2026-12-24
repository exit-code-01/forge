#!/usr/bin/env python3
"""Makes assets/textures/pbr/pbr_title_glow.png: the title's word as light, seen from the front.

The still water of the title's hall mirrors it (engine/shaders/mesh.frag, stillWater): 10.24 m
wide and 1.28 m tall at 200 pixels a metre (kWordArea there), the word's middle at x = 0, its foot
0.14 m above the lower edge. The strokes and their places are those of tools/blender/build_title.py
and assets/scripts/title.lua. Our own work, CC0.

usage: python tools/gen_title_glow.py        needs numpy and Pillow
"""
import pathlib
import re

import numpy as np
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parents[1]
W, H, PER_M = 2048, 256, 200.0
LEFT, FOOT = -5.12, -0.14
NAME, GAP = "SAFEKEEPING", 0.40
WIDE = dict(S=.56, A=.60, F=.52, E=.52, K=.54, P=.56, I=0.0, N=.58, G=.58)
TUBE, CHANNEL = 0.030, 0.063  # half widths in metres

# (the shapes stand in one place only)
source = (ROOT / "tools/blender/build_title.py").read_text(encoding="utf-8")
STROKES = eval(re.search(r"^G = (\{.*?\]\]\})", source, re.S | re.M).group(1))


def rounded(p, radius=0.17, steps=9):
    p = [np.array(q, float) for q in p]
    out = [p[0]]
    for k in range(1, len(p) - 1):
        a, b = p[k - 1] - p[k], p[k + 1] - p[k]
        la, lb = np.hypot(*a), np.hypot(*b)
        r = min(radius, la / 2, lb / 2)
        a, b = a / la, b / lb
        out += [p[k] + a * ((1 - i / steps) ** 2 * r) + b * ((i / steps) ** 2 * r) for i in range(steps + 1)]
    return out + [p[-1]]


x = LEFT + (np.arange(W) + 0.5) / PER_M
y = FOOT + H / PER_M - (np.arange(H) + 0.5) / PER_M
X, Y = np.meshgrid(x, y)
away = np.full((H, W), 9.0)  # metres to the nearest tube's middle
at = -(sum(WIDE[c] + GAP for c in NAME) - GAP) / 2
for c in NAME:
    for stroke in STROKES[c]:
        line = rounded(stroke)
        for a, b in zip(line, line[1:]):
            ax, ay, bx, by = at + a[0], 1 - a[1], at + b[0], 1 - b[1]
            dx, dy = bx - ax, by - ay
            u = np.clip(((X - ax) * dx + (Y - ay) * dy) / max(dx * dx + dy * dy, 1e-12), 0, 1)
            away = np.minimum(away, np.hypot(X - ax - u * dx, Y - ay - u * dy))
    at += WIDE[c] + GAP
light = np.clip((TUBE - away) * PER_M + 0.5, 0, 1)
light = np.maximum(light, 0.10 * np.clip((CHANNEL - away) * PER_M + 0.5, 0, 1))  # its channel is lit by it
srgb = np.where(light <= 0.0031308, light * 12.92, 1.055 * np.maximum(light, 1e-9) ** (1 / 2.4) - 0.055)
Image.fromarray(np.repeat((srgb * 255 + 0.5).astype(np.uint8)[..., None], 3, 2)).save(
    ROOT / "assets/textures/pbr/pbr_title_glow.png", optimize=True)
