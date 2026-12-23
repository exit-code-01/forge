#!/usr/bin/env python3
"""Makes assets/textures/pbr/pbr_glass.png, the map of the [glass] surface: a used pane.

RGB is the colour of the dirt, alpha how much of it lies there (times `opacity` in
materials.ini). Tiles in both directions. Project-authored, no source images.

usage: python tools/pbr/make_glass.py [size]        needs numpy and Pillow
"""
import pathlib
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

SIZE = int(sys.argv[1]) if len(sys.argv) > 1 else 1024
OUT = pathlib.Path(__file__).resolve().parents[2] / "assets/textures/pbr/pbr_glass.png"
rng = np.random.default_rng(17)


def clouds(cells_x, cells_y, octaves, falloff=0.5):
    """Tiling smooth noise, 0..1."""
    total = np.zeros((SIZE, SIZE))
    weight = 1.0
    for o in range(octaves):
        nx, ny = cells_x << o, cells_y << o
        grid = rng.random((ny, nx))
        y = np.arange(SIZE) * ny / SIZE
        x = np.arange(SIZE) * nx / SIZE
        y0, x0 = y.astype(int), x.astype(int)
        fy, fx = y - y0, x - x0
        fy, fx = (fy * fy * (3 - 2 * fy))[:, None], (fx * fx * (3 - 2 * fx))[None, :]
        y1, x1 = (y0 + 1) % ny, (x0 + 1) % nx
        top = grid[np.ix_(y0, x0)] * (1 - fx) + grid[np.ix_(y0, x1)] * fx
        bottom = grid[np.ix_(y1, x0)] * (1 - fx) + grid[np.ix_(y1, x1)] * fx
        total += weight * (top * (1 - fy) + bottom * fy)
        weight *= falloff
    total -= total.min()
    return total / total.max()


def strokes(count, length, width, blur, bend=0.0, tilt=None):
    """Thin lines that wrap around the edges, 0..1."""
    scale = 2
    layer = Image.new("L", (SIZE * scale, SIZE * scale))
    pen = ImageDraw.Draw(layer)
    for _ in range(count):
        x, y = rng.random(2) * SIZE * scale
        angle = rng.normal(*tilt) if tilt else rng.random() * np.pi
        steps = 24
        step = length * rng.uniform(0.3, 1.0) * SIZE * scale / steps
        points = [(x, y)]
        for _ in range(steps):
            angle += rng.normal(0, bend)
            x, y = x + np.cos(angle) * step, y + np.sin(angle) * step
            points.append((x, y))
        shade = int(rng.uniform(70, 255))
        for ox in (-SIZE * scale, 0, SIZE * scale):
            for oy in (-SIZE * scale, 0, SIZE * scale):
                pen.line([(px + ox, py + oy) for px, py in points], fill=shade, width=width)
    layer = layer.resize((SIZE, SIZE), Image.LANCZOS)
    if blur:
        layer = layer.filter(ImageFilter.GaussianBlur(blur))
    return np.asarray(layer, float) / 255.0


film = clouds(3, 3, 5)                       # old dust, uneven
wiped = clouds(2, 6, 4)                      # broad swipes of a cloth
drips = clouds(48, 2, 3, 0.6) ** 5           # runs, straight down
scratches = strokes(90, 0.35, 2, 0.0, bend=0.02)
swirls = strokes(260, 0.10, 1, 0.0, bend=0.10)  # fine, from wiping
specks = (rng.random((SIZE, SIZE)) > 0.99965).astype(float)
specks = np.asarray(Image.fromarray((specks * 255).astype(np.uint8)).filter(
    ImageFilter.GaussianBlur(0.9)), float) / 255.0 * 5.0

dirt = 0.24 * film**2.2 + 0.22 * wiped**3 + 0.30 * drips
lines = 0.40 * scratches + 0.20 * swirls + 0.35 * np.clip(specks, 0, 1)
alpha = np.clip(0.12 + dirt + lines, 0, 1)
share = np.clip(lines / 0.3, 0, 1)[..., None]  # scratches are whiter than dust
rgb = (1 - share) * np.array([0.90, 0.93, 0.90]) + share * np.array([1.0, 1.0, 1.0])
out = np.concatenate([rgb, alpha[..., None]], axis=2)
OUT.parent.mkdir(parents=True, exist_ok=True)
Image.fromarray((out * 255 + 0.5).astype(np.uint8), "RGBA").save(OUT, optimize=True)
print(OUT.name, SIZE, "alpha", round(alpha.mean(), 3), round(alpha.max(), 3), OUT.stat().st_size // 1024, "KiB")
