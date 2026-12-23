#!/usr/bin/env python3
"""Textures for what the dam's crew left behind (numpy, Pillow, scipy; our own, CC0).

Run:  python tools/gen_dam_props.py      writes assets/textures/pbr/pbr_spl_planks_*.jpg, pbr_spl_blanket_*.jpg,
      pbr_spl_marks.png, and assets/models/spl_tally.glb, spl_smear.glb (cards that lie on a wall, facing +Z)
"""
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

from gen_dam_water import ASSETS, Sheet, lumps

PBR = os.path.join(ASSETS, "textures", "pbr")


def save(name, rgb, q=90):
    Image.fromarray((np.clip(rgb, 0, 1) * 255 + .5).astype(np.uint8)).save(os.path.join(PBR, name), quality=q, subsampling=0)


def normal(h, k):
    gx, gy = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * k, (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * k
    n = np.stack([-gx, gy, np.ones_like(h)], -1)
    return n / np.linalg.norm(n, axis=-1, keepdims=True) * .5 + .5


def planks(n=512, boards=4):  # the grain runs along u; four boards a repeat
    r = np.random.default_rng(31)
    grain = np.zeros((n, n))
    for cy, cx, a in ((30, 2, .8), (70, 3, .7), (150, 5, .5), (256, 9, .35)):
        g = np.tile(r.random((cy, cx)), (3, 3))
        g = np.asarray(Image.fromarray((g * 255).astype(np.uint8)).resize((n * 3, n * 3), Image.BICUBIC), float)[n:2 * n, n:2 * n] / 255
        grain += a * (g - .5)
    y = np.mgrid[0:n, 0:n][0] / n * boards
    b, f = np.floor(y).astype(int) % boards, y % 1
    grain = np.stack([np.roll(grain, int(r.integers(n)), 1) for _ in range(boards)])[b, np.arange(n)[:, None], np.arange(n)[None]]
    gap = np.clip(np.minimum(f, 1 - f) / 0.030, 0, 1)
    tone = 0.55 + 0.20 * grain + (r.random(boards)[b] - .5) * 0.16
    rgb = np.stack([tone * 1.08, tone * 0.93, tone * 0.74], -1) * (0.25 + 0.75 * gap)[..., None]
    save("pbr_spl_planks_albedo.jpg", rgb)
    save("pbr_spl_planks_normal.jpg", normal(0.35 * grain + 0.6 * gap ** .5, 3.0), 92)


def blanket(n=512):  # wool, two dark stripes a repeat
    r = np.random.default_rng(33)
    y, x = np.mgrid[0:n, 0:n]
    weave = 0.5 + 0.25 * np.sin(2 * np.pi * x * 64 / n) * np.sign(np.sin(2 * np.pi * y * 64 / n)) + 0.25 * np.sin(2 * np.pi * y * 64 / n)
    fuzz = ndimage.gaussian_filter(r.random((n, n)), 1.2, mode="wrap")
    fuzz = (fuzz - fuzz.mean()) / fuzz.std()
    v = y / n
    stripe = ((np.abs(v - .25) < .035) | (np.abs(v - .34) < .012)).astype(float)
    base = np.array([0.42, 0.40, 0.36]) * (1 - stripe[..., None]) + np.array([0.30, 0.09, 0.07]) * stripe[..., None]
    save("pbr_spl_blanket_albedo.jpg", base * (0.82 + 0.25 * weave + 0.05 * fuzz)[..., None])
    save("pbr_spl_blanket_normal.jpg", normal(weave * .5 + fuzz * .12, 1.3), 92)


def marks():
    r = np.random.default_rng(35)
    W, H = 1024, 512
    im = Image.new("L", (W * 2, H * 2), 0)
    d = ImageDraw.Draw(im)
    left = 47  # days
    for row in range(3):  # left half: tally marks, groups of five
        for g in range(4):
            if left <= 0:
                break
            x0, y0 = 60 + g * 240 + r.uniform(-8, 8), 90 + row * 300 + r.uniform(-10, 10)
            k = min(left, 5)
            left -= k
            for i in range(min(k, 4)):
                x = x0 + i * 40 + r.uniform(-5, 5)
                d.line([(x + r.uniform(-7, 7), y0), (x + r.uniform(-7, 7), y0 + 200 + r.uniform(-16, 16))], fill=int(r.uniform(170, 250)), width=int(r.integers(9, 14)))
            if k == 5:
                d.line([(x0 - 28, y0 + 165 + r.uniform(-12, 12)), (x0 + 150, y0 + 30 + r.uniform(-12, 12))], fill=int(r.uniform(180, 250)), width=11)
    for i in range(26):  # right half: a board painted over with a wide brush, and its drips
        y = 150 + i * 25 + r.uniform(-14, 14)
        x0, x1 = W + 90 + r.uniform(-40, 60), 2 * W - 90 + r.uniform(-60, 40)
        d.line([(x0, y + r.uniform(-20, 20)), (x1, y + r.uniform(-20, 20))], fill=int(r.uniform(190, 255)), width=int(r.integers(26, 46)))
    for _ in range(15):
        x, y0 = r.uniform(W + 120, 2 * W - 120), r.uniform(700, 800)
        d.line([(x, y0), (x + r.uniform(-4, 4), y0 + r.uniform(40, 190))], fill=235, width=int(r.integers(5, 11)))
    a = np.asarray(im.resize((W, H), Image.LANCZOS).filter(ImageFilter.GaussianBlur(0.6)), float) / 255
    a *= np.clip(0.35 + 1.1 * lumps(r, H, W, 60, 120), 0, 1) * np.clip(0.6 + 0.8 * lumps(r, H, W, 12, 20), 0, 1)
    a[:, :6] = a[:, -6:] = 0
    tone = np.where(np.mgrid[0:H, 0:W][1] < W // 2, 0.80, 0.56) + 0.06 * (lumps(r, H, W, 90, 40) - .5)
    px = np.dstack([tone * 1.0, tone * 0.98, tone * 0.93, np.clip(a * 1.25, 0, 1)])
    Image.fromarray((np.clip(px, 0, 1) * 255 + .5).astype(np.uint8), "RGBA").save(os.path.join(PBR, "pbr_spl_marks.png"), optimize=True)
    for name, u0, w, h in (("spl_tally", 0.0, 1.0, 1.0), ("spl_smear", 0.5, 1.0, 1.0)):
        s = Sheet(name, "spl_marks")
        s.patch(lambda u, v: (800 + (u - .5) * w, (v - .5) * h, np.zeros_like(u)), 2, 2, (u0 + .003, u0 + .497, .004, .996))
        s.write()


if __name__ == "__main__":
    planks()
    blanket()
    marks()
