#!/usr/bin/env python3
"""The Surface's signs: one system, three numbered feeds (ADR-038).

Run from the repo root:  python tools/gen_srf_signs.py      (needs numpy and Pillow 10.1+; deterministic)
Writes assets/textures/pbr/pbr_srf_signs.png and one quad per board, facing -Z, to be spawned at the same place and
yaw as what carries it:
  srf_sign_map            the camp's board: where the three feeds run (on srf_sign)
  srf_sign_feed_1..3      what stands at each site (on srf_sign)
  srf_sign_plate_1..3     0.26 m number plates for poles and cabinets, origin in the middle
  srf_sign_bench          the panel over the junction bench, 5.2 x 0.86 m, origin in the middle
The letters are Aileron, the CC0 font Pillow carries.
"""
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from gen_grass import PBR, noise, write_glb

W, H = 2048, 1024
PAPER, INK, YELLOW, GREY = (206, 203, 190), (34, 35, 36), (226, 168, 22), (120, 122, 120)
FEEDS = [("1", "RAVINE"), ("2", "NORTH SHED"), ("3", "ORE BELT")]


def text(d, xy, s, size, fill=INK, anchor="mm", bold=1):
    d.text(xy, s, font=ImageFont.load_default(size), fill=fill, anchor=anchor, stroke_width=bold, stroke_fill=fill)


def roundel(d, x, y, r, n):
    d.ellipse((x - r, y - r, x + r, y + r), fill=YELLOW, outline=INK, width=max(3, r // 9))
    text(d, (x, y + r * 0.04), n, int(r * 1.35), bold=max(2, r // 22))


def board_map(d, x, y, w, h):
    d.rectangle((x, y, x + w, y + h), fill=PAPER)
    d.rectangle((x, y, x + w, y + 92), fill=INK)
    text(d, (x + 30, y + 48), "RELAY 7", 62, PAPER, "lm", 2)
    text(d, (x + w - 30, y + 50), "POWER FEEDS", 40, YELLOW, "rm")
    c = (x + 520, y + 420)
    ends = [(x + 170, y + 250), (x + 800, y + 190), (x + 880, y + 440)]
    bends = [[(x + 330, y + 420), (x + 330, y + 250)], [(x + 600, y + 420), (x + 600, y + 190)], [(x + 700, y + 440)]]
    d.line([(x + 95, y + 120), (x + 80, y + 230), (x + 104, y + 330), (x + 84, y + 440), (x + 100, y + h - 12)], fill=GREY, width=26)
    text(d, (x + 58, y + 520), "", 20)
    for e, b in zip(ends, bends):
        d.line([c, *b, e], fill=INK, width=10, joint="curve")
        for q in b:
            d.ellipse((q[0] - 9, q[1] - 9, q[0] + 9, q[1] + 9), fill=INK)
    d.rectangle((c[0] - 92, c[1] - 36, c[0] + 92, c[1] + 36), fill=YELLOW, outline=INK, width=6)
    text(d, (c[0], c[1] + 1), "BENCH", 40)
    for (n, name), e, dy in zip(FEEDS, ends, (72, 72, 72)):
        roundel(d, *e, 40, n)
        text(d, (e[0], e[1] + dy), name, 34)
    text(d, (x + 520, y + 508), "ONE CELL FROM EACH FEED", 30)


def board_feed(d, x, y, w, h, n, name):
    d.rectangle((x, y, x + w, y + h), fill=PAPER)
    d.rectangle((x, y + h - 52, x + w, y + h), fill=INK)
    roundel(d, x + 104, y + 118, 78, n)
    text(d, (x + 206, y + 78), "FEED " + n, 62, INK, "lm", 2)
    text(d, (x + 208, y + 152), name, 44 if len(name) < 9 else 38, INK, "lm")
    text(d, (x + w / 2, y + h - 26), "RELAY 7  -  CELL TO BENCH", 27, PAPER)


def board_bench(d, x, y, w, h):
    d.rectangle((x, y, x + w, y + h), fill=PAPER)
    for i, (n, name) in enumerate(FEEDS):
        a, b = x + w * i / 3, x + w * (i + 1) / 3
        if i:
            d.line((a, y + 30, a, y + h - 30), fill=INK, width=8)
        roundel(d, a + 120, y + h / 2, 84, n)
        text(d, (a + 232, y + h / 2 - 42), "FEED " + n, 78, INK, "lm", 2)
        text(d, (a + 234, y + h / 2 + 48), name, 52, INK, "lm")
    d.rectangle((x + 6, y + 6, x + w - 6, y + h - 6), outline=INK, width=8)


def wear(im):
    a = np.asarray(im, np.float32)
    yy, xx = np.mgrid[0:H // 8, 0:W // 8]
    big = np.array([[noise(x, y, 14, 3) for x in range(W // 8)] for y in range(H // 8)], np.float32)
    small = np.array([[noise(x, y, 3.1, 5) for x in range(W // 8)] for y in range(H // 8)], np.float32)
    up = lambda q: np.asarray(Image.fromarray(q).resize((W, H), Image.BICUBIC))[..., None]
    grain = np.random.default_rng(4).random((H, W, 1), np.float32)
    dirt = np.clip(up(0.6 * big + 0.4 * small) * 1.5 - 0.35, 0, 1)
    a = a * (0.80 + 0.14 * grain - 0.30 * dirt * np.array([0.7, 0.9, 1.1]))
    chip = np.clip((up(0.45 * big + 0.55 * small) + (grain - 0.5) * 0.16 - 0.735) * 14, 0, 1)
    return Image.fromarray(np.clip(a * (1 - chip) + np.array([92, 60, 40]) * chip, 0, 255).astype(np.uint8))


def quad(name, px, size, at=(0, 0, 0)):
    x, y, w, h = px
    a, b = size[0] / 2, size[1] / 2
    u0, u1, v0, v1 = (x + 2) / W, (x + w - 2) / W, (y + 2) / H, (y + h - 2) / H
    pos = np.array([(a, -b, 0), (-a, -b, 0), (-a, b, 0), (a, b, 0)], np.float32) + np.array(at, np.float32)
    write_glb(name, "srf_signs", pos, [(0, 0, -1)] * 4, [(u0, v1), (u1, v1), (u1, v0), (u0, v0)], [(0, 1, 2), (0, 2, 3)], (0.7, 0.7, 0.65))


def main():
    im = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(im)
    board_map(d, 0, 0, 1024, 576)
    quad("srf_sign_map", (0, 0, 1024, 576), (1.12, 0.63), (0, 1.18, -0.056))
    spots = [(1024, 0), (1536, 0), (1024, 288)]
    for (n, name), (x, y) in zip(FEEDS, spots):
        board_feed(d, x, y, 512, 288, n, name)
        quad("srf_sign_feed_" + n, (x, y, 512, 288), (1.12, 0.63), (0, 1.18, -0.056))
        k = int(n) - 1
        px = (1540 + k * 168, 292, 164, 164)
        d.rectangle((px[0], px[1], px[0] + px[2], px[1] + px[3]), fill=PAPER)
        roundel(d, px[0] + 82, px[1] + 82, 70, n)
        quad("srf_sign_plate_" + n, px, (0.26, 0.26))
    board_bench(d, 0, 584, 2048, 338)
    quad("srf_sign_bench", (0, 584, 2048, 338), (5.2, 0.86))
    wear(im).save(PBR + "pbr_srf_signs.png", optimize=True)


if __name__ == "__main__":
    main()
