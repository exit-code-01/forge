#!/usr/bin/env python3
"""Stencilled room numbers for the facility (ADR-038).

Run from the repo root:  python tools/gen_signs.py      (needs numpy and Pillow 10.1+; deterministic)
Writes assets/textures/pbr/pbr_stencils.png (one worn paint stencil per room, holes in alpha) and
assets/models/kit_sign_01..17.glb (a 1.35 m quad each, facing +Z, origin in its centre).
The letters are Aileron, the CC0 font Pillow carries.
"""
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from gen_grass import PBR, noise, write_glb

SECTORS = [(4, "STORAGE"), (10, "REACTOR WING"), (14, "LAUNCH PASS"), (17, "ASSEMBLY")]
CELL, COLS, ROWS, SIZE = 400, 5, 4, 1.35


def stencil(n):
    im = Image.new("L", (CELL * 2, CELL * 2), 0)
    d = ImageDraw.Draw(im)
    big, small = ImageFont.load_default(560), ImageFont.load_default(74)
    d.text((CELL, 330), f"{n:02d}", font=big, fill=255, anchor="mm", stroke_width=10, stroke_fill=255)
    for x in (CELL - 163, CELL + 163):  # the bridges a cut stencil needs
        d.rectangle((x - 9, 0, x + 9, 610), fill=0)
    d.rectangle((90, 622, 710, 634), fill=255)
    label = next(s for last, s in SECTORS if n <= last)
    d.text((CELL, 690), "  ".join(label), font=ImageFont.load_default(74 if len(label) < 9 else 52), fill=255, anchor="mm", stroke_width=2, stroke_fill=255)
    a = np.asarray(im.resize((CELL, CELL), Image.LANCZOS), np.float32) / 255
    wear = np.array([[0.62 * noise(x, y, 46, n) + 0.38 * noise(x, y, 7, n + 40) for x in range(0, CELL, 5)] for y in range(0, CELL, 5)], np.float32)
    wear = np.asarray(Image.fromarray(wear).resize((CELL, CELL), Image.BILINEAR))
    grain = np.random.default_rng(n).random((CELL, CELL))
    return a * np.clip((wear - 0.27) * 9 + (grain - 0.5) * 0.9, 0, 1)


def main():
    alpha = np.zeros((CELL * ROWS, CELL * COLS), np.float32)
    for n in range(1, 18):
        r, c = divmod(n - 1, COLS)
        alpha[r * CELL:(r + 1) * CELL, c * CELL:(c + 1) * CELL] = stencil(n)
        u0, u1, v0, v1 = c / COLS, (c + 1) / COLS, r / ROWS, (r + 1) / ROWS
        h = SIZE / 2
        write_glb(f"kit_sign_{n:02d}", "stencil", np.array([(-h, -h, 0), (h, -h, 0), (h, h, 0), (-h, h, 0)], np.float32), [(0, 0, 1)] * 4,
                  [(u0, v1), (u1, v1), (u1, v0), (u0, v0)], [(0, 1, 2), (0, 2, 3)], (0.72, 0.72, 0.68), mask=True)
    rgb = np.full((*alpha.shape, 3), 226, np.uint8)
    Image.fromarray(np.dstack([rgb, (alpha * 255).astype(np.uint8)]), "RGBA").save(PBR + "pbr_stencils.png", optimize=True)


if __name__ == "__main__":
    main()
