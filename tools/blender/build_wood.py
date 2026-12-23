"""Builds the plant kit of the old wood: trees with their lighter levels and far pictures, ferns,
brambles, grass, rocks, a stump, a log, a root plate, and every texture they wear (our own work).

Run:  blender -b --factory-startup -P tools/blender/build_wood.py -- <repo root> [--preview DIR] [names...]

Textures go to assets/textures/pbr/pbr_wood_*, models to assets/models/wood_*.glb. Metres, origin at
the foot, Blender +Z is engine +Y. Deterministic: every random number has a fixed seed.
The bark is graded from pbr_bark and the rocks from pbr_rock (CC0, see docs/ASSET_SOURCES.md).
"""
import math
import os
import random
import sys
import tempfile

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector, noise

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_outdoor as bo  # noqa: E402  (pack_glb, arrays, image helpers)

V = Vector
UP = V((0, 0, 1))
TAU = 2 * math.pi
ROOT = TEX = OUT = ""


# ---------------------------------------------------------------- numpy helpers
def srgb(lin):
    lin = np.clip(lin, 0, 1)
    return np.where(lin <= 0.0031308, lin * 12.92, 1.055 * np.power(lin, 1 / 2.4) - 0.055)


def linear(s):
    return np.where(s <= 0.04045, s / 12.92, np.power((s + 0.055) / 1.055, 2.4))


def read_rgb(name):
    im = bpy.data.images.load(os.path.join(TEX, name), check_existing=False)
    w, h = im.size
    a = np.empty(w * h * 4, np.float32)
    im.pixels.foreach_get(a)
    bpy.data.images.remove(im)
    return a.reshape(h, w, 4)


def write_image(a, name):
    """a: HxWx3|4, row 0 = bottom, values as stored (sRGB)."""
    import shutil
    src = bo.save_image(a.astype(np.float32), name.split(".")[0])
    shutil.move(src, os.path.join(TEX, name))


def periodic_noise(h, w, cells, seed):
    """Tiling value noise, 0..1."""
    rng = np.random.default_rng(seed)
    cy, cx = cells if isinstance(cells, tuple) else (cells, cells)
    g = rng.random((cy, cx)).astype(np.float32)
    y, x = np.arange(h) * cy / h, np.arange(w) * cx / w
    y0, x0 = y.astype(int), x.astype(int)
    fy, fx = (y - y0)[:, None], (x - x0)[None, :]
    fy, fx = fy * fy * (3 - 2 * fy), fx * fx * (3 - 2 * fx)
    a = g[y0 % cy][:, x0 % cx] * (1 - fx) + g[y0 % cy][:, (x0 + 1) % cx] * fx
    b = g[(y0 + 1) % cy][:, x0 % cx] * (1 - fx) + g[(y0 + 1) % cy][:, (x0 + 1) % cx] * fx
    return a * (1 - fy) + b * fy


def fbm(h, w, cells, seed, octaves=4):
    out, amp, total = 0.0, 1.0, 0.0
    for o in range(octaves):
        c = (cells[0] << o, cells[1] << o) if isinstance(cells, tuple) else cells << o
        out = out + amp * periodic_noise(h, w, c, seed + o)
        total += amp
        amp *= 0.55
    return out / total


def noise3(p, scale, seed, octaves=4):
    """Value noise over points (N x 3), 0..1."""
    rng = np.random.default_rng(seed)
    table = rng.random(4096).astype(np.float32)
    out, amp, total = 0.0, 1.0, 0.0
    for o in range(octaves):
        q = p * scale * (2 ** o) + 37.1 * o
        i = np.floor(q).astype(np.int64)
        f = q - i
        f = f * f * (3 - 2 * f)
        acc = 0.0
        for dz in (0, 1):
            for dy in (0, 1):
                for dx in (0, 1):
                    h = ((i[:, 0] + dx) * 73856093) ^ ((i[:, 1] + dy) * 19349663) ^ ((i[:, 2] + dz) * 83492791)
                    wt = (f[:, 0] if dx else 1 - f[:, 0]) * (f[:, 1] if dy else 1 - f[:, 1]) * (f[:, 2] if dz else 1 - f[:, 2])
                    acc = acc + table[h % 4096] * wt
        out = out + amp * acc
        total += amp
        amp *= 0.55
    return out / total


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def mix(a, b, k):
    return a + (b - a) * np.asarray(k)[..., None]


def normal_from_height(h, strength):
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * strength
    dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * strength
    n = np.stack([-dx, -dy, np.ones_like(h)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return n * 0.5 + 0.5


def dilate(a, n):
    """Bleeds colour outward into empty texels so mips keep no dark edge."""
    return bo.dilate(a, n)


# ---------------------------------------------------------------- the leaf atlas
ATLAS = 2048
# tile -> x, y (from bottom), w, h in texels
TILES = {
    "fir_a": (0, 0, 1024, 512), "fir_b": (1024, 0, 1024, 512),
    "tip": (0, 512, 512, 512), "beech_a": (512, 512, 512, 512), "beech_b": (1024, 512, 512, 512), "bramble": (1536, 512, 512, 512),
    "fern_g": (0, 1024, 1024, 256), "fern_b": (0, 1280, 1024, 256), "grass": (1024, 1024, 512, 512), "stem": (1536, 1024, 512, 512),
    "dead": (0, 1536, 1024, 512), "litter": (1024, 1536, 512, 512), "cap": (1536, 1536, 256, 256), "gill": (1536, 1792, 256, 256),
    "tag": (1792, 1536, 256, 256), "fallen": (1792, 1792, 256, 256),
}


class Flat:
    """A tile being modelled: flat shapes in texel units, later and higher ones on top."""

    def __init__(self, seed):
        self.rng = random.Random(seed)
        self.v, self.f, self.c = [], [], []

    def poly(self, pts, z, col):
        k = len(self.v)
        self.v.extend((p[0], p[1], z) for p in pts)
        self.f.append(tuple(range(k, k + len(pts))))
        self.c.append(col)

    def line(self, a, b, w0, w1, z, col):
        a, b = V((a[0], a[1])), V((b[0], b[1]))
        d = b - a
        if d.length < 1e-4:
            return
        s = V((-d.y, d.x)).normalized()
        self.poly([a + s * w0 / 2, a - s * w0 / 2, b - s * w1 / 2, b + s * w1 / 2], z, col)

    def path(self, pts, w0, w1, z, col):
        n = len(pts) - 1
        for i in range(n):
            self.line(pts[i], pts[i + 1], w0 + (w1 - w0) * i / n, w0 + (w1 - w0) * (i + 1) / n, z + i * 1e-3, col)

    def leaf(self, base, angle, length, width, z, col, serrate=0.0):
        d = V((math.cos(angle), math.sin(angle)))
        s = V((-d.y, d.x))
        base = V((base[0], base[1]))
        half = []
        for i in range(1, 8):
            t = i / 8
            r = math.sin(math.pi * t ** 0.85) * width / 2 * (1 + serrate * (i % 2))
            half.append((t, r))
        left = [base + d * (length * t) + s * r for t, r in half]
        right = [base + d * (length * t) - s * r for t, r in half]
        tip = base + d * length
        dark = tuple(x * 0.72 for x in col)
        self.poly([base] + left + [tip], z, col)
        self.poly([tip] + right[::-1] + [base], z, tuple(x * 0.86 for x in col))
        self.line(base, base + d * length * 0.85, width * 0.07, 1.0, z + 0.01, dark)
        for i in (2, 4, 6):
            t, r = half[i - 1]
            for side in (1, -1):
                self.line(base + d * length * (t - 0.14), base + d * length * t + s * side * r * 0.82, 1.6, 0.8, z + 0.012, dark)

    def shade(self, col, k=0.28):
        f = 1 + self.rng.uniform(-k, k)
        return (col[0] * f, col[1] * f, col[2] * f)


def needle_twig(t, start, angle, length, z, col, wood, needle=25.0, step=5.0, curve=0.0):
    """A twig with needles combed to both sides, as a fir holds them."""
    rng = t.rng
    p = V((start[0], start[1]))
    a = angle
    pts = [p]
    n = max(2, int(length / 30))
    for _ in range(n):
        a += curve / n + rng.uniform(-0.05, 0.05)
        p = p + V((math.cos(a), math.sin(a))) * (length / n)
        pts.append(p)
    t.path(pts, max(3.0, length * 0.016), 2.0, z - 0.2, wood)
    for i in range(n):
        seg = pts[i + 1] - pts[i]
        d = seg.normalized()
        count = max(1, int(seg.length / step))
        for k in range(count):
            at = pts[i] + seg * ((k + rng.random() * 0.6) / count)
            along = (i + k / count) / n
            size = needle * (1.0 - 0.45 * along ** 2) * rng.uniform(0.8, 1.15)
            for side in (1, -1):
                turn = math.atan2(d.y, d.x) + side * rng.uniform(0.75, 1.15)
                end = at + V((math.cos(turn), math.sin(turn))) * size
                tone = t.shade(col)
                if rng.random() < 0.035:
                    tone = (0.20, 0.13, 0.035)  # a needle gone rusty
                t.line(at, end, 4.6, 1.6, z + rng.uniform(-0.3, 0.6), tone)
    t.leaf(pts[-1], a, needle * 0.8, 9, z + 0.4, t.shade(col))


FIR_GREEN = (0.034, 0.070, 0.038)
FIR_WOOD = (0.060, 0.040, 0.026)


def bough_tile(seed, w, h, density=1.0, gaps=0.0):
    """A whole bough seen from above, root at the left edge."""
    t = Flat(seed)
    rng = t.rng
    mid = h / 2
    spine = [V((4 + (w - 40) * i / 8, mid + math.sin(i * 0.9 + seed) * h * 0.018)) for i in range(9)]
    t.path(spine, 17, 3, 0.0, FIR_WOOD)
    x = w * 0.035
    side = 1
    while x < w * 0.93:
        k = x / w
        base = (x, mid + math.sin(x / (w - 40) * 8 * 0.9 + seed) * h * 0.018)
        reach = h * 0.50 * (1.0 - 0.72 * k ** 1.5) * rng.uniform(0.75, 1.05) * (0.55 + 0.45 * min(1, k * 4))
        ang = side * rng.uniform(0.72, 1.02)
        if rng.random() > gaps:
            tone = t.shade(FIR_GREEN, 0.18)
            z = rng.uniform(-2, 2)
            needle_twig(t, base, ang, reach, z, tone, FIR_WOOD, curve=-side * 0.30)
            d = V((math.cos(ang), math.sin(ang)))
            for j in range(int(reach / 48 * density)):
                at = V(base) + d * (reach * (0.18 + 0.22 * j) * rng.uniform(0.85, 1.1))
                if (at - V(base)).length < reach * 0.85:
                    for s in (1, -1):
                        needle_twig(t, at, ang + s * rng.uniform(0.7, 1.0), reach * 0.34 * (1 - 0.15 * j), z + 0.5, tone, FIR_WOOD, 20, 5.0)
        side = -side
        x += rng.uniform(17, 27) / density
    needle_twig(t, spine[-2], 0.0, w - spine[-2].x - 24, 2.5, FIR_GREEN, FIR_WOOD)
    for i in range(1, 8):  # needles along the main axis too
        needle_twig(t, spine[i], rng.choice((-1, 1)) * 0.35, w * 0.07, 2.2, t.shade(FIR_GREEN), FIR_WOOD)
    return t


def tip_tile(seed, s):
    """The top of a fir from the side."""
    t = Flat(seed)
    rng = t.rng
    t.line((s / 2, 0), (s / 2, s * 0.92), 16, 3, 0, FIR_WOOD)
    y = s * 0.04
    while y < s * 0.88:
        k = y / s
        reach = s * 0.47 * (1 - k) ** 0.8 + s * 0.04
        for side in (1, -1):
            ang = math.pi / 2 - side * rng.uniform(0.95, 1.35)
            needle_twig(t, (s / 2, y + rng.uniform(-8, 8)), ang, reach * rng.uniform(0.75, 1.0), rng.uniform(-2, 2),
                        t.shade(FIR_GREEN, 0.2), FIR_WOOD, 21, 5.5, curve=side * 0.35)
            if reach > s * 0.2:
                needle_twig(t, (s / 2 + side * reach * 0.4, y + reach * 0.1), ang + side * 0.5, reach * 0.4, 2.5,
                            t.shade(FIR_GREEN, 0.2), FIR_WOOD, 18, 5.5)
        y += rng.uniform(26, 38)
    needle_twig(t, (s / 2, s * 0.80), math.pi / 2, s * 0.17, 3, FIR_GREEN, FIR_WOOD, 20)
    return t


BEECH = ((0.25, 0.135, 0.032), (0.19, 0.090, 0.026), (0.31, 0.200, 0.045), (0.13, 0.066, 0.022), (0.16, 0.135, 0.036))


def beech_tile(seed, s):
    """A flat spray of a beech in autumn, stalk at the left edge."""
    t = Flat(seed)
    rng = t.rng
    wood = (0.055, 0.040, 0.030)
    spine = [V((6, s / 2)), V((s * 0.3, s * 0.52)), V((s * 0.55, s * 0.49)), V((s * 0.82, s * 0.53))]
    t.path(spine, 10, 3, 0, wood)
    twigs = [spine]
    for i in range(1, 4):
        for side in (1, -1):
            a = side * rng.uniform(0.6, 1.0)
            start = spine[i - 1].lerp(spine[i], rng.random())
            length = s * rng.uniform(0.28, 0.40) * (1.1 - i * 0.14)
            d = V((math.cos(a), math.sin(a)))
            pts = [start, start + d * length * 0.55, start + d * length + V((length * 0.12, 0))]
            t.path(pts, 5, 2, 0.1, wood)
            twigs.append(pts)
    for n, pts in enumerate(twigs):
        for i in range(len(pts) - 1):
            seg = pts[i + 1] - pts[i]
            ang = math.atan2(seg.y, seg.x)
            count = max(1, int(seg.length / 30))
            for k in range(count):
                at = pts[i] + seg * ((k + 0.5) / count)
                side = 1 if (k + i) % 2 else -1
                if rng.random() < 0.10:
                    continue
                t.leaf(at, ang + side * rng.uniform(0.5, 1.25), rng.uniform(58, 86), rng.uniform(36, 50),
                       rng.uniform(1, 9), t.shade(rng.choice(BEECH), 0.18), 0.05)
        t.leaf(pts[-1], math.atan2((pts[-1] - pts[-2]).y, (pts[-1] - pts[-2]).x) + rng.uniform(-0.3, 0.3),
               rng.uniform(64, 84), 42, rng.uniform(2, 9), t.shade(rng.choice(BEECH), 0.18), 0.05)
    return t


def frond_tile(seed, w, h, brown):
    t = Flat(seed)
    rng = t.rng
    mid = h / 2
    stalk = (0.10, 0.065, 0.020) if brown else (0.085, 0.085, 0.022)
    t.line((0, mid), (w * 0.95, mid), 11, 2, 5, stalk)
    n = 27
    for i in range(n):
        k = i / n
        x = w * (0.07 + 0.89 * k)
        reach = h * 0.49 * math.sin(math.pi * min(1.0, 0.16 + 0.84 * k ** 0.85)) * rng.uniform(0.85, 1.05) + 6
        for side in (1, -1):
            if brown and rng.random() < 0.10:
                continue
            if brown:
                col = rng.choice(((0.22, 0.105, 0.026), (0.16, 0.070, 0.022), (0.28, 0.16, 0.038), (0.11, 0.052, 0.020)))
            else:
                col = rng.choice(((0.060, 0.130, 0.028), (0.085, 0.150, 0.030), (0.050, 0.105, 0.028)))
                if k > 0.72 and rng.random() < 0.5 or rng.random() < 0.07:
                    col = (0.24, 0.17, 0.030)  # the tips yellow first
            col = t.shade(col, 0.15)
            ang = side * rng.uniform(1.0, 1.18)
            d = V((math.cos(ang), math.sin(ang)))
            perp = V((-d.y, d.x))
            base = V((x + rng.uniform(-3, 3), mid))
            t.line(base, base + d * reach * 0.9, 3.0, 1.0, 3.5, tuple(c * 0.7 for c in col))
            lobes = max(3, int(reach / 13))
            for j in range(lobes):
                at = base + d * (reach * (j + 0.4) / (lobes + 0.4))
                size = 21 * (1 - j / (lobes + 1)) + 7
                for s2 in (1, -1):
                    t.leaf(at, ang + s2 * 1.05, size, size * 0.66, rng.uniform(1, 3) + j * 0.01, col)
            t.leaf(base + d * reach * 0.88, ang, reach * 0.14 + 7, 9, 3, col)
    return t


def bramble_tile(seed, s):
    t = Flat(seed)
    rng = t.rng
    cane = (0.085, 0.030, 0.026)
    for _ in range(5):
        x, y = rng.uniform(s * 0.2, s * 0.8), rng.uniform(s * 0.05, s * 0.25)
        a = rng.uniform(0.7, 2.4)
        pts = [V((x, y))]
        for _i in range(6):
            a += rng.uniform(-0.35, 0.35)
            p = pts[-1] + V((math.cos(a), math.sin(a))) * s * 0.11
            pts.append(V((min(max(p.x, 40), s - 40), min(max(p.y, 20), s - 40))))
        t.path(pts, 8, 3, rng.uniform(0, 1), cane)
        for p in pts[1:]:
            ang = rng.uniform(0, TAU)
            stalk = p + V((math.cos(ang), math.sin(ang))) * 24
            t.line(p, stalk, 3, 2, 2, cane)
            col = rng.choice(((0.030, 0.062, 0.020), (0.040, 0.070, 0.018), (0.034, 0.066, 0.024), (0.052, 0.072, 0.020), (0.030, 0.058, 0.022), (0.075, 0.030, 0.016), (0.090, 0.070, 0.022)))
            for turn, size in ((0.0, 58), (1.15, 44), (-1.15, 44)):
                t.leaf(stalk, ang + turn + rng.uniform(-0.2, 0.2), size * rng.uniform(0.8, 1.15), size * 0.68,
                       rng.uniform(2, 8), t.shade(col, 0.2), 0.14)
            for k in range(3):  # thorns
                t.leaf(p + V((rng.uniform(-18, 18), rng.uniform(-18, 18))), rng.uniform(0, TAU), 9, 4, 1.5, cane)
    return t


def grass_tile(seed, s):
    t = Flat(seed)
    rng = t.rng
    for i in range(150):
        x = rng.gauss(s / 2, s * 0.17)
        if not 30 < x < s - 30:
            continue
        height = s * rng.uniform(0.35, 0.97)
        lean = rng.uniform(-0.45, 0.45) + (x - s / 2) / s * 0.7
        col = rng.choice(((0.072, 0.115, 0.028), (0.095, 0.130, 0.030), (0.055, 0.085, 0.028), (0.21, 0.150, 0.045), (0.29, 0.22, 0.080)))
        col = t.shade(col, 0.2)
        pts = [V((x + lean * height * (k / 5) ** 2 * 0.6, height * (k / 5) * (1 - 0.18 * abs(lean) * (k / 5) ** 2))) for k in range(6)]
        pts = [V((min(max(p.x, 8), s - 8), p.y)) for p in pts]
        t.path(pts, rng.uniform(8, 13), 1.2, rng.uniform(0, 5), col)
    return t


def stem_tile(seed, s):
    """A leafy weed from the side."""
    t = Flat(seed)
    rng = t.rng
    stalk = (0.085, 0.080, 0.025)
    for x0, height in ((0.5, 0.9), (0.34, 0.6), (0.68, 0.7)):
        pts = [V((s * 0.5, 0)), V((s * x0, s * height * 0.55)), V((s * x0 + rng.uniform(-20, 20), s * height * 0.9))]
        t.path(pts, 9, 3, 0, stalk)
        for k in range(7):
            f = 0.2 + 0.8 * k / 7
            p = pts[0].lerp(pts[1], f * 2) if f < 0.5 else pts[1].lerp(pts[2], f * 2 - 1)
            side = 1 if k % 2 else -1
            col = rng.choice(((0.065, 0.125, 0.032), (0.085, 0.13, 0.030), (0.20, 0.17, 0.030)))
            t.leaf(p, math.pi / 2 - side * rng.uniform(0.7, 1.4), rng.uniform(70, 108) * (1.1 - f * 0.4), rng.uniform(38, 52),
                   rng.uniform(1, 6), t.shade(col, 0.2), 0.08)
    return t


def dead_tile(seed, w, h):
    """A dead bough: bare grey twigs, root at the left edge."""
    t = Flat(seed)
    rng = t.rng
    grey = (0.135, 0.120, 0.100)

    def twig(p, a, length, wd, depth):
        pts = [p]
        for _ in range(4):
            a += rng.uniform(-0.28, 0.28)
            p = p + V((math.cos(a), math.sin(a))) * length / 4
            p = V((min(max(p.x, 4), w - 6), min(max(p.y, 8), h - 8)))
            pts.append(p)
        t.path(pts, wd * 1.7, wd * 0.8, depth, t.shade(grey, 0.3))
        if wd > 5:
            for i in range(1, 5):
                twig(pts[i], a + rng.choice((-1, 1)) * rng.uniform(0.6, 1.3), length * rng.uniform(0.28, 0.5), wd * 0.48, depth + 0.1)

    twig(V((0, h / 2)), 0.0, w * 0.96, 22, 0)
    for k in range(4):
        twig(V((w * (0.12 + 0.18 * k), h / 2)), rng.choice((-1, 1)) * rng.uniform(0.5, 0.9), w * 0.26, 9, 0.5)
    for _ in range(50):  # beards of lichen
        p = V((rng.uniform(w * 0.1, w * 0.8), h / 2 + rng.uniform(-h * 0.12, h * 0.12)))
        t.line(p, p + V((rng.uniform(-8, 8), -rng.uniform(10, 34))), 3.5, 0.8, 1.0, t.shade((0.17, 0.21, 0.14), 0.25))
    return t


def litter_tile(seed, s, leaves, spread):
    t = Flat(seed)
    rng = t.rng
    for i in range(leaves):
        r = abs(rng.gauss(0, spread)) * s
        a = rng.uniform(0, TAU)
        p = (s / 2 + math.cos(a) * r, s / 2 + math.sin(a) * r)
        if not (40 < p[0] < s - 40 and 40 < p[1] < s - 40):
            continue
        t.leaf(p, rng.uniform(0, TAU), rng.uniform(34, 58), rng.uniform(22, 34), i * 0.01,
               t.shade(rng.choice(BEECH[:4] + ((0.09, 0.055, 0.025),)), 0.25), 0.05)
    for _ in range(int(14 * spread * 6)):
        p = V((rng.uniform(s * 0.2, s * 0.8), rng.uniform(s * 0.2, s * 0.8)))
        a = rng.uniform(0, TAU)
        t.line(p, p + V((math.cos(a), math.sin(a))) * rng.uniform(40, 110), 4, 2, leaves * 0.005, (0.07, 0.048, 0.028))
    return t


def patch_tile(seed, s, base, spot, n, radial=False):
    """A filled square of one surface (mushroom cap, gills, paper)."""
    t = Flat(seed)
    rng = t.rng
    t.poly([(0, 0), (s, 0), (s, s), (0, s)], 0, base)
    if radial:
        for i in range(70):
            x = s * (i + rng.random() * 0.5) / 70
            t.line((x, 0), (x, s), 2.2, 2.2, 1, t.shade(spot, 0.2))
    else:
        for _ in range(n):
            p = V((rng.uniform(4, s - 4), rng.uniform(4, s - 4)))
            t.leaf(p, rng.uniform(0, TAU), rng.uniform(5, 16), rng.uniform(4, 9), 1, t.shade(spot, 0.3))
    return t


def tag_tile(seed, s):
    t = Flat(seed)
    rng = t.rng
    t.poly([(20, 60), (s - 14, 52), (s - 20, s - 60), (26, s - 52)], 0, (0.55, 0.50, 0.38))
    t.poly([(20, 60), (90, 58), (60, 100), (26, 120)], 0.5, (0.36, 0.30, 0.20))
    for row in range(3):
        x = 50.0
        y = s - 90 - row * 36
        while x < s - 60:
            nx, ny = x + rng.uniform(5, 14), y + rng.uniform(-9, 9)
            t.line((x, y), (nx, ny), 3, 3, 1, (0.05, 0.05, 0.09))
            x = nx + (rng.random() < 0.15) * 12
            y = s - 90 - row * 36 + (ny - y) * 0.3
    return t


def tile_models():
    return {
        "fir_a": bough_tile(3, 1024, 512), "fir_b": bough_tile(8, 1024, 512, 1.15),
        "tip": tip_tile(5, 512), "beech_a": beech_tile(21, 512), "beech_b": beech_tile(34, 512), "bramble": bramble_tile(9, 512),
        "fern_g": frond_tile(4, 1024, 256, False), "fern_b": frond_tile(6, 1024, 256, True), "grass": grass_tile(12, 512),
        "stem": stem_tile(2, 512), "dead": dead_tile(17, 1024, 512), "litter": litter_tile(15, 512, 260, 0.17),
        "cap": patch_tile(1, 256, (0.23, 0.11, 0.035), (0.36, 0.22, 0.09), 150),
        "gill": patch_tile(2, 256, (0.50, 0.42, 0.28), (0.26, 0.20, 0.12), 0, True),
        "tag": tag_tile(3, 256), "fallen": litter_tile(19, 256, 26, 0.2),
    }


def emission_material(name, setup):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    setup(nt, em, out)
    return m


def cycles_setup(samples):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = samples
    sc.cycles.use_denoising = False
    sc.cycles.use_adaptive_sampling = False
    sc.cycles.seed = 1
    sc.cycles.transparent_max_bounces = 96
    sc.cycles.filter_width = 1.3
    sc.view_settings.view_transform = "Standard"
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"


def render_to_array(w, h):
    sc = bpy.context.scene
    sc.render.resolution_x, sc.render.resolution_y = w, h
    path = os.path.join(tempfile.gettempdir(), "forge_wood_%d.png" % os.getpid())
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(path, check_existing=False)
    a = np.empty(w * h * 4, np.float32)
    im.pixels.foreach_get(a)
    bpy.data.images.remove(im)
    os.remove(path)
    return a.reshape(h, w, 4)


def build_leaf_atlas():
    bo.reset()
    cycles_setup(12)
    sc = bpy.context.scene
    sc.render.film_transparent = True

    def setup(nt, em, out):
        at = nt.nodes.new("ShaderNodeAttribute")
        at.attribute_name = "c"
        nt.links.new(at.outputs["Color"], em.inputs["Color"])
        nt.links.new(em.outputs[0], out.inputs[0])

    mat = emission_material("flat", setup)
    atlas = np.zeros((ATLAS, ATLAS, 4), np.float32)
    cam = bpy.data.objects.new("c", bpy.data.cameras.new("c"))
    sc.collection.objects.link(cam)
    cam.data.type = "ORTHO"
    sc.camera = cam
    for name, t in tile_models().items():
        x, y, w, h = TILES[name]
        me = bpy.data.meshes.new(name)
        zs = [p[2] for p in t.v]
        lo, hi = min(zs), max(zs)
        me.from_pydata([(p[0], p[1], p[2] * 0.1) for p in t.v], [], t.f)
        attr = me.color_attributes.new("c", "FLOAT_COLOR", "CORNER")
        cols = []
        for poly, col in zip(t.f, t.c):
            # what lies under is in the shade of what lies over it
            k = 1.0 if name in ("cap", "gill", "tag") else 0.62 + 0.55 * (t.v[poly[0]][2] - lo) / max(hi - lo, 1e-3)
            cols.extend([col[0] * k, col[1] * k, col[2] * k, 1.0] * len(poly))
        attr.data.foreach_set("color", np.array(cols, np.float32))
        me.materials.append(mat)
        ob = bpy.data.objects.new(name, me)
        sc.collection.objects.link(ob)
        cam.data.ortho_scale = max(w, h)
        cam.location = (w / 2, h / 2, 2000)
        cam.data.clip_end = 5000
        a = render_to_array(w, h)
        a[..., 3] = np.clip(a[..., 3] * 1.25, 0, 1)
        atlas[y:y + h, x:x + w] = a
        bpy.data.objects.remove(ob)
    write_image(dilate(atlas, 28), "pbr_wood_leaves.png")


# ---------------------------------------------------------------- the bark atlas
def build_bark():
    """u 0..0.5 living bark (mossy on one side), 0.5..0.75 dead grey wood, 0.75..1 sawn end over splinters."""
    size = 1024
    src = read_rgb("pbr_bark_albedo.jpg")[..., :3]
    bark = linear(src[::1, ::1])
    lum = bark.mean(-1)
    lum = lum / lum.mean()
    grain = lum
    col = np.zeros((size, 2 * size, 3), np.float32)
    height = np.zeros((size, 2 * size), np.float32)
    plates = fbm(size, size, (7, 16), 3)
    base = mix(np.array((0.090, 0.066, 0.048)), np.array((0.150, 0.128, 0.102)), smooth(0.35, 0.7, plates))
    living = base * np.clip(grain, 0.35, 1.9)[..., None] ** 1.25
    lichen = smooth(0.66, 0.78, fbm(size, size, 12, 7, 5))
    living = mix(living, np.array((0.22, 0.25, 0.19)) * (0.6 + 0.4 * grain)[..., None], lichen * 0.7)
    u = np.arange(size)[None, :] / size
    side = np.clip(1.15 - np.abs(u - 0.30) / 0.24, 0, 1)
    moss_noise = fbm(size, size, 6, 11, 5)
    moss = smooth(0.70, 0.90, side * 0.50 + moss_noise * 1.10 - (grain - 1) * 0.10)
    fuzz = fbm(size, size, 96, 13, 2)
    moss_col = mix(np.array((0.022, 0.034, 0.007)), np.array((0.078, 0.098, 0.018)), smooth(0.3, 0.75, fuzz))
    living = mix(living, moss_col, moss)
    col[:, :size] = living
    height[:, :size] = (lum - 1) * (1 - moss) * 1.0 + moss * (0.45 + fuzz * 0.9)

    half = size // 2
    grey_grain = fbm(size, half, (3, 40), 19, 4)
    cracks = smooth(0.62, 0.72, fbm(size, half, (5, 56), 23, 3))
    grey = mix(np.array((0.085, 0.074, 0.060)), np.array((0.165, 0.150, 0.125)), smooth(0.3, 0.7, grey_grain))
    grey = grey * (1 - 0.55 * cracks)[..., None]
    grey = mix(grey, np.array((0.045, 0.062, 0.012)), smooth(0.68, 0.80, fbm(size, half, (7, 4), 29, 5)) * 0.85)
    col[:, size:size + half] = grey
    height[:, size:size + half] = grey_grain * 1.2 - cracks * 1.1

    # splinters below, the sawn face above
    splint = fbm(half, half, (3, 48), 31, 3)
    col[:half, size + half:] = mix(np.array((0.075, 0.050, 0.028)), np.array((0.28, 0.19, 0.095)), smooth(0.3, 0.7, splint))
    height[:half, size + half:] = splint * 1.6
    yy, xx = np.mgrid[0:half, 0:half]
    r = np.hypot(xx - half / 2, yy - half / 2) / (half / 2)
    wob = fbm(half, half, 6, 37, 4)
    rings = 0.5 + 0.5 * np.sin((r + wob * 0.16) * 95)
    end = mix(np.array((0.185, 0.140, 0.085)), np.array((0.085, 0.060, 0.035)), smooth(0.55, 0.9, rings))
    end = end * (0.75 + 0.5 * fbm(half, half, 24, 41, 3))[..., None]
    ang = np.arctan2(yy - half / 2, xx - half / 2)
    check = (np.abs(np.sin(ang * 3.5 + wob * 7)) < 0.035) & (r > 0.25) & (r < 0.95)
    end[check] *= 0.35
    end = mix(end, np.array((0.06, 0.07, 0.035)), smooth(0.45, 0.8, fbm(half, half, 5, 43, 5)) * 0.7)
    end = mix(end, np.array((0.07, 0.052, 0.036)), smooth(0.86, 0.93, r))
    col[half:, size + half:] = end
    height[half:, size + half:] = rings * 0.3
    write_image(srgb(col), "pbr_wood_bark_albedo.jpg")
    write_image(normal_from_height(height, 2.2), "pbr_wood_bark_normal.jpg")


# ---------------------------------------------------------------- meshes
class Mesh:
    """Triangles by material, each three (position, normal, uv)."""

    def __init__(self):
        self.by = {}

    def tris(self, mat):
        return self.by.setdefault(mat, [])

    def count(self):
        return sum(len(t) for t in self.by.values())

    def save(self, name):
        prims = []
        for mat, tl in self.by.items():
            if tl:
                m = {"name": mat, "rough": 0.92, "metal": 0.0, "color": (1.0, 1.0, 1.0)}
                if mat in ("wood_twig", "wood_leaf_low", "wood_far"):
                    m["mask"] = True
                prims.append((m, *bo.arrays(tl)))
        path = os.path.join(OUT, name + ".glb")
        bo.pack_glb(path, prims, name)
        return path


def tri(out, a, b, c):
    """Winds the triangle so its front is where its shading normal is."""
    u, v = V(b[0]) - V(a[0]), V(c[0]) - V(a[0])
    n = u.cross(v)
    if n.length < 1e-9:
        return
    if n.dot(V(a[1]) + V(b[1]) + V(c[1])) < 0:
        b, c = c, b
    out.append((a, b, c))


def tile_uv(name, u, v):
    x, y, w, h = TILES[name]
    pad = 3
    return ((x + pad + u * (w - 2 * pad)) / ATLAS, (y + pad + v * (h - 2 * pad)) / ATLAS)


def crown_normal(p, centre, out_k=0.75, up_k=0.62):
    """Outward from the trunk and up, so the crown shades as one soft shape."""
    h = V((p.x, p.y, 0))
    h = h.normalized() if h.length > 1e-4 else V((0, 0, 0))
    rise = (p.z - centre[0]) / centre[1]  # -1 underside .. 1 top
    n = h * out_k + V((0, 0, max(0.15, up_k + 0.45 * rise)))
    return tuple(n.normalized())


def strip(out, rows, tile, normal, u0=0.0, u1=1.0, v0=0.0, v1=1.0):
    """rows[i][j]: points; i runs along u, j across v."""
    ni, nj = len(rows) - 1, len(rows[0]) - 1
    for i in range(ni):
        for j in range(nj):
            c = [(tuple(rows[a][b]), normal(rows[a][b]), tile_uv(tile, u0 + (u1 - u0) * a / ni, v0 + (v1 - v0) * b / nj))
                 for a, b in ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))]
            tri(out, c[0], c[1], c[2])
            tri(out, c[0], c[2], c[3])


def tube(out, pts, radii, sides, column="bark", flare=None, cap=False):
    """A limb through pts. column picks the part of the bark atlas."""
    u0, span = {"bark": (0.004, 0.492), "grey": (0.503, 0.244), "splint": (0.754, 0.242)}[column]
    rings, along, side = [], 0.0, None
    for i, p in enumerate(pts):
        d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        if side is None:
            side = d.orthogonal().normalized()
        side = (side - d * side.dot(d)).normalized()
        other = d.cross(side)
        if i:
            along += (p - pts[i - 1]).length
        # thin limbs take only part of the width, or the grain is squeezed to stripes
        part = min(1.0, max(0.2, TAU * radii[0] / 1.5))
        ring = []
        for k in range(sides + 1):
            a = TAU * k / sides
            n = side * math.cos(a) + other * math.sin(a)
            r = radii[i] * (flare(i, a) if flare else 1.0)
            v = along / 1.6
            if column == "splint":
                v = min(0.49, along / 3.0)
            ring.append((tuple(p + n * r), tuple(n), (u0 + span * part * k / sides, v)))
        rings.append(ring)
    for a, b in zip(rings, rings[1:]):
        for k in range(sides):
            tri(out, a[k], a[k + 1], b[k + 1])
            tri(out, a[k], b[k + 1], b[k])
    if cap:
        d = (pts[-1] - pts[-2]).normalized()
        end = tuple(pts[-1] + d * radii[-1])
        last = rings[-1]
        for k in range(sides):
            tri(out, last[k], last[k + 1], (end, last[k][1], last[k][2]))


def foot_flare(seed, lobes=5, strength=1.0):
    rng = random.Random(seed)
    phase = rng.uniform(0, TAU)

    def f(i, a):
        buttress = max(0.0, math.cos(a * lobes + phase)) ** 2 + 0.4 * max(0.0, math.cos(a * 2 - phase))
        return 1 + strength * ((0.55 + 1.0 * buttress) if i == 0 else (0.14 + 0.22 * buttress) if i == 1 else 0.0)

    return f


def trunk_path(height, seed, wobble, foot=-0.3):
    rng = random.Random(seed)
    zs = [foot, 0.04, 0.55]
    n = max(3, int(height / 2.4))
    zs += [0.55 + (height - 0.55) * (i / n) for i in range(1, n + 1)]
    ph = rng.uniform(0, TAU)
    pts = []
    for z in zs:
        k = max(z, 0) / height
        pts.append(V((math.sin(k * 3.6 + ph) - math.sin(ph), math.cos(k * 2.7 + ph) - math.cos(ph), 0)) * wobble + V((0, 0, z)))
    return pts, zs


def along_path(pts, zs, z):
    for a, b, za, zb in zip(pts, pts[1:], zs, zs[1:]):
        if za <= z <= zb:
            return a.lerp(b, (z - za) / (zb - za))
    return pts[-1].copy()


# ---------------------------------------------------------------- conifers
def fir_boughs(spec):
    rng = random.Random(spec["seed"])
    z0, z1, H = spec["crown"], spec["height"] - spec["tip"] * 0.7, spec["height"]
    boughs = []
    z = z0
    az = 0.0
    while z < z1:
        k = (z - z0) / (H - z0)
        reach = spec["reach"] * (1 - k) ** spec["taper"] + 0.20
        # a crown that starts high is thin at its own foot
        reach *= spec["ragged"] + (1 - spec["ragged"]) * min(1.0, 0.25 + k * 5)
        n = spec["per"]
        for i in range(n):
            az += TAU / n + rng.uniform(-0.35, 0.35) + 0.04
            L = reach * rng.uniform(0.72, 1.08)
            boughs.append({
                "z": z + rng.uniform(-0.5, 0.5) * spec["step"], "az": az, "len": L,
                "pitch": spec["pitch"][0] + (spec["pitch"][1] - spec["pitch"][0]) * k + rng.uniform(-9, 9),
                "droop": spec["droop"] * rng.uniform(0.6, 1.3), "width": L * spec["width"] * rng.uniform(0.85, 1.15),
                "tile": rng.choice(("fir_a", "fir_b")), "roll": math.radians(rng.uniform(-16, 16)), "side": rng.uniform(-0.6, 0.6),
            })
        az += 1.9
        z += spec["step"]
    return boughs


def fir(spec, light):
    m = Mesh()
    bark, leaf = m.tris("wood_bark"), m.tris("wood_twig")
    H, r0 = spec["height"], spec["radius"]
    pts, zs = trunk_path(H * 0.97, spec["seed"], spec["wobble"])
    radii = [r0 * max(0.08, 1 - 0.9 * max(z, 0) / H) * (1.12 if z < 0.5 else 1) for z in zs]
    if light:
        keep = [i for i in range(len(pts)) if i in (0, 2, len(pts) - 1) or (i > 2 and i % 2 == 0)]
        tube(bark, [pts[i] for i in keep], [radii[i] * (1.3 if i == 0 else 1.0) for i in keep], 6)
    else:
        tube(bark, pts, radii, spec["sides"], flare=foot_flare(spec["seed"]))
    centre = ((spec["crown"] + H) / 2, (H - spec["crown"]) / 2)
    normal = lambda p: crown_normal(p, centre)

    boughs = fir_boughs(spec)
    soft = lambda p: crown_normal(p, centre, 0.82, 0.48)  # the light level's flat cards: its mean as the full one's
    under = lambda p: crown_normal(p, centre, 0.95, 0.16)  # hanging sprays face out more than up: darker
    for n, b in enumerate(boughs):
        if light and n % 2:
            continue
        root = along_path(pts, zs, max(0.0, min(b["z"], H * 0.95)))
        az = b["az"]
        out = V((math.cos(az), math.sin(az), 0))
        side = V((-out.y, out.x, 0))
        across = side * math.cos(b["roll"]) + UP * math.sin(b["roll"])
        L, w = b["len"], b["width"]
        a0, a1 = math.radians(b["pitch"]), math.radians(b["pitch"] - b["droop"])
        p0 = root
        p1 = p0 + (out * math.cos(a0) + UP * math.sin(a0)) * L * 0.55
        p2 = p1 + (out * math.cos(a1) + UP * math.sin(a1)) * L * 0.50
        fold = UP * (-L * 0.11)
        if light:  # fewer, so each much broader
            w2 = w * 1.9
            rows = [[p - across * w2 * s + fold * (s > 0), p + UP * 0.03, p + across * w2 * s + fold * (s > 0)]
                    for p, s in ((p0, 0.30), (p2 + out * L * 0.12, 0.45))]
            strip(leaf, rows, b["tile"], soft)
            up = (UP + side * b["side"]).normalized()
            strip(leaf, [[p0 - up * w * 0.55, p0 + up * w * 0.35], [p2 - up * w * 0.55, p2 + up * w * 0.35]], b["tile"], under, v0=0.18, v1=0.82)
        else:
            rows = [[p - across * w * s + fold * (s > 0.2), p + UP * 0.025, p + across * w * s + fold * (s > 0.2)]
                    for p, s in ((p0, 0.20), (p1, 0.55), (p2, 0.42))]
            strip(leaf, rows, b["tile"], normal)
            up = (UP + side * b["side"]).normalized()
            strip(leaf, [[p - up * w * 0.55, p + up * w * 0.22] for p in (p0, p1, p2)],
                  "fir_b" if b["tile"] == "fir_a" else "fir_a", under, v0=0.15, v1=0.85)
            if L > 0.9 and n % 2 == 0:
                tube(bark, [p0, p1 + UP * -0.02], [0.012 + L * 0.012, 0.006], 3, "grey")

    # the top
    top_base = along_path(pts, zs, H - spec["tip"])
    a0 = random.Random(spec["seed"] + 1).uniform(0, 3)
    for k in range(2 if light else 3):
        a = a0 + math.pi * k / (2 if light else 3)
        s = V((math.cos(a), math.sin(a), 0)) * spec["tip"] * (0.40 if light else 0.34)
        top = V((pts[-1].x, pts[-1].y, H))
        strip(leaf, [[top_base - s, top - s], [top_base + s, top + s]], "tip", normal)

    # dead boughs and stubs below the crown
    rng = random.Random(spec["seed"] + 5)
    for i in range(spec["dead"]):
        z = rng.uniform(spec["dead_from"], spec["crown"] + 0.6)
        az = rng.uniform(0, TAU)
        L = rng.uniform(0.5, 1.5) * spec["dead_len"]
        out = V((math.cos(az), math.sin(az), 0))
        side = V((-out.y, out.x, 0))
        p0 = along_path(pts, zs, z)
        p1 = p0 + out * L * 0.9 + UP * (-L * rng.uniform(0.05, 0.4))
        roll = rng.uniform(0.2, 1.3)
        across = side * math.cos(roll) + UP * math.sin(roll)
        if light and i % 3:
            continue
        w = L * (0.45 if light else 0.30)
        strip(leaf, [[p0 - across * w, p0 + across * w], [p1 - across * w, p1 + across * w]], "dead", lambda p: tuple((out * 0.7 + UP * 0.7).normalized()))
        if not light and i % 2 == 0:
            tube(bark, [p0, p0.lerp(p1, 0.45)], [0.028, 0.008], 3, "grey", cap=False)
    return m


FIRS = {
    "wood_fir_a": dict(seed=3, height=19.0, crown=8.6, tip=2.2, reach=2.75, taper=0.75, per=7, step=0.43, radius=0.30, sides=10, wobble=0.07,
                       pitch=(-18, 28), droop=16, width=0.36, ragged=0.55, dead=34, dead_from=2.2, dead_len=1.0),
    "wood_fir_b": dict(seed=8, height=14.0, crown=4.8, tip=2.0, reach=2.7, taper=0.8, per=7, step=0.42, radius=0.25, sides=9, wobble=0.06,
                       pitch=(-20, 30), droop=14, width=0.40, ragged=0.65, dead=16, dead_from=1.4, dead_len=0.85),
    "wood_fir_young": dict(seed=14, height=4.5, crown=0.18, tip=1.25, reach=1.25, taper=0.85, per=6, step=0.24, radius=0.085, sides=6, wobble=0.025,
                           pitch=(-4, 36), droop=10, width=0.44, ragged=0.85, dead=0, dead_from=0, dead_len=0),
}


# ---------------------------------------------------------------- beech, dead tree, sapling
def beech_plan():
    """Limbs, then sprays of leaves where the limbs end; one plan for both levels."""
    rng = random.Random(29)
    pts, zs = trunk_path(5.2, 29, 0.14)
    limbs = [(pts, [0.40, 0.37, 0.27, 0.23, 0.18][:len(pts)] + [0.17] * max(0, len(pts) - 5), "trunk")]
    spots = []
    for i, (az, up, L, z) in enumerate(((0.3, 0.55, 5.6, 3.6), (1.7, 0.8, 6.0, 4.4), (3.0, 0.45, 5.0, 3.9),
                                        (4.2, 1.0, 6.3, 4.9), (5.3, 0.65, 5.2, 4.6), (2.3, 1.6, 6.6, 5.0), (0.0, 2.4, 6.8, 5.1))):
        d = V((math.cos(az), math.sin(az), up)).normalized()
        start = along_path(pts, zs, z)
        a = start + d * L * 0.38 + V((0, 0, 0.1))
        b = a + (d + V((rng.uniform(-.3, .3), rng.uniform(-.3, .3), 0.25))).normalized() * L * 0.32
        c = b + (d + V((rng.uniform(-.4, .4), rng.uniform(-.4, .4), 0.1))).normalized() * L * 0.24
        limbs.append(([start, a, b, c], [0.15, 0.10, 0.06, 0.025], "limb"))
        spots += [c, c, b]
        for k, p in enumerate((a, b)):
            for s in (1, -1):
                az2 = az + s * rng.uniform(0.6, 1.4)
                d2 = V((math.cos(az2), math.sin(az2), rng.uniform(-0.05, 0.6))).normalized()
                q = p + d2 * L * rng.uniform(0.22, 0.34)
                limbs.append(([p, p.lerp(q, 0.55) + V((0, 0, 0.12)), q], [0.055 - 0.02 * k, 0.03, 0.012], "twig"))
                spots += [q, p.lerp(q, 0.6)]
    leaves = []
    for n in range(330):
        p = spots[n % len(spots)] + V((rng.gauss(0, 0.55), rng.gauss(0, 0.55), rng.gauss(0, 0.36)))
        if p.z < 4.4:
            p.z = 4.4 + rng.random()
        p.z = min(p.z, 12.7)
        leaves.append({"p": p, "yaw": rng.uniform(-0.6, 0.6), "tilt": rng.uniform(-0.75, 0.55), "roll": rng.uniform(-0.8, 0.8),
                       "size": rng.uniform(0.85, 1.35), "tile": rng.choice(("beech_a", "beech_b"))})
    return limbs, leaves


def beech(light):
    m = Mesh()
    bark, leaf = m.tris("wood_bark"), m.tris("wood_twig")
    limbs, leaves = beech_plan()
    for pts, radii, kind in limbs:
        if light:
            if kind == "trunk":
                tube(bark, [pts[0], pts[2], pts[-1]], [radii[0] * 1.2, radii[2], radii[-1]], 6)
            elif kind == "limb":
                tube(bark, [pts[0], pts[1], pts[3]], [radii[0], radii[1], radii[3]], 4)
        else:
            tube(bark, pts, radii, {"trunk": 10, "limb": 6, "twig": 3}[kind], flare=foot_flare(29, 6, 0.9) if kind == "trunk" else None)
    centre = (8.6, 4.0)
    normal = lambda p: crown_normal(p, centre, 0.85, 0.5)
    for n, s in enumerate(leaves):
        if light and n % 3:
            continue
        p = s["p"]
        out = V((p.x, p.y, 0))
        out = out.normalized() if out.length > 0.1 else V((1, 0, 0))
        d = Matrix.Rotation(s["yaw"], 3, "Z") @ out
        d = (d * math.cos(s["tilt"]) + UP * math.sin(s["tilt"])).normalized()
        side = d.cross(UP).normalized()
        side = Matrix.Rotation(s["roll"], 3, d) @ side
        k = s["size"] * (1.75 if light else 1.0)
        a, c = p - d * k * 0.5, p + d * k * 0.5
        w = side * k * 0.5
        mid = p + UP * k * 0.10
        if light:
            strip(leaf, [[a - w, a + w], [c - w, c + w]], s["tile"], normal)
        else:
            strip(leaf, [[a - w, a + w], [mid - w, mid + w], [c - w, c + w]], s["tile"], normal)
    if not light:  # some of it has fallen
        rng = random.Random(31)
        for _ in range(9):
            r, a = rng.uniform(0.6, 3.4), rng.uniform(0, TAU)
            c = V((math.cos(a) * r, math.sin(a) * r, rng.uniform(0.015, 0.04)))
            x = V((math.cos(a * 3), math.sin(a * 3), 0)) * 0.42
            y = V((-x.y, x.x, 0))
            strip(leaf, [[c - x - y, c - x + y], [c + x - y, c + x + y]], "fallen", lambda p: (0.0, 0.0, 1.0))
    return m


def dead_tree(light):
    m = Mesh()
    bark, leaf = m.tris("wood_bark"), m.tris("wood_twig")
    rng = random.Random(41)
    sides = 6 if light else 11
    spine = [V(p) for p in ((0, 0, -0.3), (0, 0, 0.05), (0.03, 0.0, 0.7), (-0.04, 0.05, 2.6), (0.05, -0.02, 4.6), (0.02, 0.03, 6.2))]
    radii = [0.34, 0.31, 0.25, 0.21, 0.19, 0.17]
    tube(bark, spine, radii, sides, "grey", flare=None if light else foot_flare(41, 4, 0.8))
    fork = spine[-1]
    for pts, r in (([fork, V((0.42, 0.1, 7.6)), V((0.66, 0.2, 9.2)), V((0.70, 0.22, 10.7))], [0.15, 0.12, 0.095, 0.075]),
                   ([fork, V((-0.45, -0.1, 7.3)), V((-0.92, -0.2, 8.2)), V((-1.0, -0.22, 9.3))], [0.13, 0.095, 0.07, 0.05])):
        tube(bark, pts, r, max(4, sides - 4), "grey")
        # broken: a ragged crown of splinters
        top, n = pts[-1], (pts[-1] - pts[-2]).normalized()
        a, b = n.orthogonal().normalized(), n.cross(n.orthogonal().normalized())
        for k in range(3 if light else 7):
            ang = TAU * k / (3 if light else 7)
            base = top + (a * math.cos(ang) + b * math.sin(ang)) * r[-1] * 0.5
            tube(bark, [base, base + n * rng.uniform(0.15, 0.6) + (a * math.cos(ang) + b * math.sin(ang)) * 0.02], [r[-1] * 0.55, 0.004], 3, "splint")
    stubs = ((2.9, 0.4, 0.65), (3.8, 3.4, 0.4), (4.9, 1.9, 1.5), (5.6, 4.6, 0.9), (7.4, 0.2, 1.1), (8.4, 3.0, 0.7), (6.6, 2.6, 0.5))
    for i, (z, az, L) in enumerate(stubs):
        if light and i in (1, 6):
            continue
        out = V((math.cos(az), math.sin(az), 0))
        base = V((0, 0, z)) if z < 6.2 else V((0.45 if out.x > 0 else -0.6, 0, z))
        mid = base + out * L * 0.65 + UP * L * 0.18
        end = mid + out * L * 0.4 + UP * L * 0.35
        tube(bark, [base, mid, end], [0.075, 0.045, 0.012], 3 if light else 5, "grey", cap=True)
        if L > 0.6:
            side = V((-out.y, out.x, 0)) * L * 0.25 + UP * L * 0.2
            strip(leaf, [[base - side, base + side], [end + out * 0.3 - side, end + out * 0.3 + side]], "dead",
                  lambda p: tuple((out * 0.7 + UP * 0.7).normalized()))
    return m


def sapling():
    m = Mesh()
    bark, leaf = m.tris("wood_bark"), m.tris("wood_twig")
    rng = random.Random(51)
    spine = [V(p) for p in ((0, 0, -0.15), (0.0, 0.01, 0.35), (-0.015, 0.0, 0.8), (0.02, -0.01, 1.22))]
    tube(bark, spine, [0.017, 0.013, 0.009, 0.004], 5)
    tube(bark, [V((0.11, 0.02, -0.25)), V((0.095, 0.02, 0.92))], [0.028, 0.026], 6, "grey", cap=True)
    tube(bark, [V((0.095, 0.02, 0.70)), V((0.0, 0.0, 0.74))], [0.006, 0.006], 3, "splint")
    normal = lambda p: tuple((V((p.x * 2, p.y * 2, 0.8))).normalized())
    for i in range(46):
        z = 0.32 + 0.9 * i / 46
        az = i * 2.4 + rng.uniform(-0.4, 0.4)
        L = (0.36 - 0.20 * i / 46) * rng.uniform(0.8, 1.2)
        out = V((math.cos(az), math.sin(az), 0))
        side = V((-out.y, out.x, 0)) * L * 0.42
        a = along_path(spine, [-0.15, 0.35, 0.8, 1.22], min(z, 1.2))
        b = a + out * L * 0.9 + UP * L * rng.uniform(0.1, 0.6)
        strip(leaf, [[a - side, a + side], [b - side, b + side]], rng.choice(("fir_a", "fir_b")), normal)
    top = spine[-1]
    for a in (0.3, 1.9):
        s = V((math.cos(a), math.sin(a), 0)) * 0.11
        strip(leaf, [[top - s + V((0, 0, -0.2)), top - s + V((0, 0, 0.12))], [top + s + V((0, 0, -0.2)), top + s + V((0, 0, 0.12))]], "tip", normal)
    c = V((0.12, -0.014, 0.66))
    strip(leaf, [[c + V((-0.02, 0, -0.10)), c + V((-0.03, -0.012, 0.01))], [c + V((0.09, -0.015, -0.11)), c + V((0.08, -0.02, 0.0))]],
          "tag", lambda p: tuple(V((0.0, -0.8, 0.6)).normalized()))
    return m


# ---------------------------------------------------------------- small plants
def up_normal(k=0.45, centre=V((0, 0, 0))):
    return lambda p: tuple(V(((p.x - centre.x) * k, (p.y - centre.y) * k, 1.0)).normalized())


def fern():
    m = Mesh()
    leaf = m.tris("wood_leaf_low")
    rng = random.Random(61)
    for i in range(13):
        brown = i in (1, 4, 6, 8, 9)
        young = i >= 10  # a few still stand in the middle
        az = i * TAU / (3.1 if young else 10) + rng.uniform(-0.3, 0.3)
        L = rng.uniform(0.5, 0.62) if young else rng.uniform(0.66, 0.90)
        out = V((math.cos(az), math.sin(az), 0))
        side = V((-out.y, out.x, 0))
        rise = rng.uniform(0.6, 0.95) if brown else rng.uniform(1.15, 1.4)
        if young:
            rise = rng.uniform(1.4, 1.52)
        bend = rise + (rng.uniform(0.6, 0.95) if brown else rng.uniform(0.45, 0.75))
        if young:
            bend = rng.uniform(0.7, 1.2)
        p, rows = V((0, 0, 0.02)), []
        segs = 4
        for s in range(segs + 1):
            t = s / segs
            w = L * (0.20 - 0.03 * t)
            sag = UP * (-w * 0.28)
            rows.append([p - side * w + sag, p.copy(), p + side * w + sag])
            a = rise - bend * ((s + 0.5) / segs) * 1.05
            p = p + (out * math.cos(a) + UP * math.sin(a)) * (L / segs)
            p.z = max(p.z, 0.06)
        strip(leaf, rows, "fern_b" if brown else "fern_g", up_normal(0.4))
    return m


def bramble():
    m = Mesh()
    leaf = m.tris("wood_leaf_low")
    rng = random.Random(71)
    n = lambda p: tuple(V((p.x * 1.1, p.y * 1.1, 0.75)).normalized())
    for i in range(17):  # sprigs along arching canes
        az = rng.uniform(0, TAU)
        out = V((math.cos(az), math.sin(az), 0))
        side = V((-out.y, out.x, 0))
        base = V((rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3), 0.0))
        L, H = rng.uniform(0.5, 0.95), rng.uniform(0.5, 0.95)
        arc = lambda t: base + out * L * t + UP * H * math.sin(math.pi * (0.08 + 0.72 * t))
        for k in range(3):
            c = arc(0.12 + 0.36 * k)
            d = (arc(0.17 + 0.36 * k) - arc(0.07 + 0.36 * k)).normalized()
            x = d * rng.uniform(0.15, 0.20)
            y = (side * math.cos(k * 2.0 + i) + UP * math.sin(k * 2.0 + i)).normalized() * 0.15
            strip(leaf, [[c - x * 1.0 - y, c - x * 1.0 + y], [c + x - y, c + x + y]], "bramble", n)
    for i in range(84):  # the heap itself
        a, r = rng.uniform(0, TAU), rng.uniform(0.0, 0.75)
        c = V((math.cos(a) * r, math.sin(a) * r, rng.uniform(0.15, 0.85) * (1 - 0.45 * r)))
        yaw = rng.uniform(0, TAU)
        x = V((math.cos(yaw), math.sin(yaw), rng.uniform(-0.3, 0.3))) * 0.22
        y = V((-math.sin(yaw), math.cos(yaw), rng.uniform(-0.2, 0.9))) * 0.22
        strip(leaf, [[c - x - y, c - x + y], [c + x - y, c + x + y]], "bramble", n)
    return m


def grass():
    m = Mesh()
    leaf = m.tris("wood_leaf_low")
    rng = random.Random(81)
    for i in range(32):
        a = i * 2.4 + rng.uniform(-0.3, 0.3)
        r = 0.64 * math.sqrt((i + 0.3) / 32) * rng.uniform(0.8, 1.05)
        c = V((math.cos(a) * r + rng.uniform(-0.07, 0.07), math.sin(a) * r + rng.uniform(-0.07, 0.07), -0.015))
        size = rng.choice((0.5, 0.65, 0.8, 1.05, 1.3)) * (1.0 - 0.3 * r)
        yaw = rng.uniform(0, math.pi)
        for k in range(2):
            y = yaw + k * math.pi / 2
            x = V((math.cos(y), math.sin(y), 0))
            lean = V((-x.y, x.x, 0)) * rng.uniform(-0.12, 0.12)
            w, h = 0.17 * size, 0.36 * size
            rows = [[c - x * w, c - x * w + UP * h + lean], [c + x * w, c + x * w + UP * h + lean]]
            strip(leaf, rows, "grass", up_normal(0.15, c), u0=0.08, u1=0.92)
    return m


def mushroom(m, at, size, tilt, rng):
    leaf = m.tris("wood_leaf_low")
    n = 6
    stem = size * rng.uniform(1.1, 1.7)
    top = at + V((tilt[0] * stem, tilt[1] * stem, stem))

    def ring(c, r, tile, v, nz):
        out = []
        for k in range(n + 1):
            a = TAU * k / n
            d = V((math.cos(a), math.sin(a), 0))
            out.append((tuple(c + d * r), tuple((d + UP * nz).normalized()),
                        tile_uv(tile, 0.5 + 0.45 * math.cos(a) * v, 0.5 + 0.45 * math.sin(a) * v)))
        return out

    a, b = ring(at, size * 0.22, "gill", 0.2, 0.2), ring(top, size * 0.17, "gill", 1.0, 0.2)
    rim, crown = ring(top, size * 0.85, "cap", 1.0, 0.5), ring(top + V((0, 0, size * 0.45)), size * 0.45, "cap", 0.5, 1.4)
    tip = (tuple(top + V((0, 0, size * 0.60))), (0.0, 0.0, 1.0), tile_uv("cap", 0.5, 0.5))
    for lo, hi in ((a, b), (rim, crown)):
        for k in range(n):
            tri(leaf, lo[k], lo[k + 1], hi[k + 1])
            tri(leaf, lo[k], hi[k + 1], hi[k])
    for k in range(n):
        tri(leaf, crown[k], crown[k + 1], tip)


def weed():
    m = Mesh()
    leaf = m.tris("wood_leaf_low")
    rng = random.Random(91)
    for i, (x, y, s) in enumerate(((0.0, 0.0, 0.44), (-0.17, 0.14, 0.26), (0.2, -0.12, 0.25))):
        a = i * 1.7
        u = V((math.cos(a), math.sin(a), 0)) * s
        v = V((-u.y, u.x, 0))
        c = V((x, y, 0.012 + i * 0.008))
        strip(leaf, [[c - u - v, c - u + v], [c + u - v, c + u + v]], "litter", lambda p: (0.0, 0.0, 1.0))
    for x, y, size in ((0.16, 0.10, 0.042), (0.20, 0.14, 0.028), (0.13, 0.17, 0.022), (-0.22, -0.11, 0.036), (-0.26, -0.07, 0.022)):
        mushroom(m, V((x, y, 0.0)), size, (rng.uniform(-0.2, 0.2), rng.uniform(-0.2, 0.2)), rng)
    for x, y, h in ((-0.06, 0.03, 0.34), (0.08, -0.21, 0.25), (-0.16, 0.23, 0.22)):
        c = V((x, y, -0.02))
        a0 = rng.uniform(0, 3)
        for k in range(2):
            d = V((math.cos(a0 + k * 1.57), math.sin(a0 + k * 1.57), 0)) * h * 0.5
            strip(leaf, [[c - d, c - d + UP * h], [c + d, c + d + UP * h]], "stem", up_normal(1.2, c))
    return m


# ---------------------------------------------------------------- rocks, stump, log, root: one baked atlas
PROP = 2048
REGIONS = {"wood_rock_big": (0, 0, 1024, 1024), "wood_log": (1024, 0, 1024, 1024), "wood_stump": (0, 1024, 768, 768),
           "wood_root": (768, 1024, 1024, 768), "wood_rock_small": (1536, 1792 - 0, 256, 256)}
REGIONS["wood_rock_small"] = (0, 1792, 512, 256)


class Prop:
    """Triangle soup with a 'kind' per triangle that decides how it is painted."""

    def __init__(self):
        self.tris = []  # (positions 3x3, normals 3x3, kind)

    def mesh(self, verts, faces, kind, smooth_shade=True, crease=62):
        bm = bmesh.new()
        vs = [bm.verts.new(v) for v in verts]
        for f in faces:
            bm.faces.new([vs[i] for i in f])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
        bm.normal_update()
        for f in bm.faces:
            p = [tuple(l.vert.co) for l in f.loops]
            if smooth_shade:
                n = []
                for l in f.loops:
                    acc = V((0, 0, 0))
                    for g in l.vert.link_faces:
                        if g.normal.angle(f.normal, 0.0) < math.radians(crease):
                            acc += g.normal
                    n.append(tuple(acc.normalized()))
            else:
                n = [tuple(f.normal)] * 3
            self.tris.append((p, n, kind))
        bm.free()

    def limb(self, pts, radii, sides, kind, end_kind=None, start_kind=None, jag=0.0, seed=0, bumps=0.0):
        rng = random.Random(seed)
        verts, rings, side = [], [], None
        for i, p in enumerate(pts):
            d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
            if side is None:
                side = d.orthogonal().normalized()
            side = (side - d * side.dot(d)).normalized()
            other = d.cross(side)
            ring = []
            for k in range(sides):
                a = TAU * k / sides
                r = radii[i] * (1 + bumps * (noise.noise(V((a * 2.0, i * 1.7, seed))) ))
                q = p + (side * math.cos(a) + other * math.sin(a)) * r
                if jag and i == len(pts) - 1:
                    q += d * rng.uniform(-jag, jag)
                ring.append(len(verts))
                verts.append(q)
            rings.append(ring)
        self.mesh(verts, [(a[k], a[(k + 1) % sides], b[(k + 1) % sides], b[k]) for a, b in zip(rings, rings[1:]) for k in range(sides)], kind)
        for ring, p, ek, outward in ((rings[-1], pts[-1], end_kind, 1), (rings[0], pts[0], start_kind, -1)):
            if ek:
                d = (pts[-1] - pts[-2]).normalized() if outward > 0 else (pts[0] - pts[1]).normalized()
                c = p - d * (jag if outward > 0 else 0.0)
                vs = [verts[i] for i in ring] + [c]
                self.mesh(vs, [(k, (k + 1) % sides, sides) for k in range(sides)], ek, False)


def rock_prop(width, height, subdiv, seed):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=1.0)
    rng = random.Random(seed)
    cuts = [(V((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-0.3, 1))).normalized(), rng.uniform(0.62, 0.86)) for _ in range(11)]
    for v in bm.verts:
        d = v.co.normalized()
        r = 1.0 + 0.36 * noise.noise(d * 1.4 + V((seed, 0, 0))) + 0.18 * noise.noise(d * 3.3 + V((0, seed, 0))) + 0.08 * noise.noise(d * 7.5 + V((0, 0, seed)))
        p = d * r
        for n, k in cuts:  # flat broken faces
            over = p.dot(n) - k
            if over > 0:
                p -= n * over * 0.88
        v.co = p
    lo = V(min(v.co[i] for v in bm.verts) for i in range(3))
    hi = V(max(v.co[i] for v in bm.verts) for i in range(3))
    for v in bm.verts:
        v.co.x = (v.co.x - (lo.x + hi.x) / 2) / (hi.x - lo.x) * width
        v.co.y = (v.co.y - (lo.y + hi.y) / 2) / (hi.y - lo.y) * width * 0.82
        v.co.z = (v.co.z - lo.z) / (hi.z - lo.z) * (height + 0.3 * width / 2.2) - 0.3 * width / 2.2
    bm.verts.index_update()
    p = Prop()
    p.mesh([v.co.copy() for v in bm.verts], [[v.index for v in f.verts] for f in bm.faces], "rock", crease=38)
    bm.free()
    return p


def stump_prop():
    p = Prop()
    sides = 22
    verts, rings = [], []
    rng = random.Random(101)
    flare = foot_flare(101, 5, 1.0)
    for i, (z, r) in enumerate(((-0.3, 0.33), (0.02, 0.30), (0.20, 0.275), (0.46, 0.265), (0.68, 0.26))):
        ring = []
        for k in range(sides):
            a = TAU * k / sides
            rr = r * flare(i, a) * (1 + 0.05 * noise.noise(V((a * 5, z * 3, 0))))
            zz = z + (0.045 * math.cos(a) + rng.uniform(-0.012, 0.012) if i == 4 else 0.0)
            ring.append(len(verts))
            verts.append(V((math.cos(a) * rr, math.sin(a) * rr, zz)))
        rings.append(ring)
    p.mesh(verts, [(a[k], a[(k + 1) % sides], b[(k + 1) % sides], b[k]) for a, b in zip(rings, rings[1:]) for k in range(sides)], "bark")
    top = [verts[i] for i in rings[-1]] + [V((0, 0, 0.67))]
    p.mesh(top, [(k, (k + 1) % sides, sides) for k in range(sides)], "sawn", False)
    # the hinge left standing where it tore
    for a, h in ((2.9, 0.10), (3.15, 0.15), (3.4, 0.07)):
        b = V((math.cos(a) * 0.21, math.sin(a) * 0.21, 0.62))
        p.limb([b, b + V((0, 0, h + 0.05))], [0.045, 0.006], 4, "splint")
    for i, a in enumerate((0.4, 2.0, 3.6, 5.1)):
        d = V((math.cos(a), math.sin(a), 0))
        p.limb([d * 0.27 + UP * 0.10, d * 0.52 + UP * 0.0, d * 0.76 + UP * -0.14], [0.09, 0.055, 0.02], 7, "bark", seed=i)
    return p


def log_prop():
    p = Prop()
    n = 11
    pts = [V((-2.0 + 4.0 * i / n, 0.05 * math.sin(i * 0.8), 0.22 - 0.025 * math.sin(i * 0.5))) for i in range(n + 1)]
    radii = [0.30 - 0.07 * i / n for i in range(n + 1)]
    p.limb(pts, radii, 16, "bark", end_kind="splint", start_kind="sawn", jag=0.16, seed=111, bumps=0.16)
    rng = random.Random(112)
    for k in range(8):  # the broken end stands out in splinters
        a = TAU * k / 8
        b = pts[-1] + V((-0.1, math.cos(a) * 0.15, math.sin(a) * 0.15))
        p.limb([b, b + V((rng.uniform(0.18, 0.55), rng.uniform(-0.04, 0.04), rng.uniform(-0.04, 0.04)))], [0.07, 0.004], 4, "splint")
    for i, a, L in ((3, 0.9, 0.35), (6, 2.5, 0.22), (8, 1.4, 0.55), (5, -0.4, 0.3)):
        d = V((0.25, math.cos(a), math.sin(a))).normalized()
        b = pts[i] + d * radii[i] * 0.7
        p.limb([b, b + d * L], [0.075, 0.035], 7, "bark", end_kind="splint", jag=0.04, seed=i)
    return p


def root_prop():
    """The plate of a fallen tree: soil stood on edge, roots out of it."""
    p = Prop()
    rng = random.Random(121)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0)
    for v in bm.verts:
        d = v.co.normalized()
        k = 1 + 0.30 * noise.noise(d * 2.1) + 0.16 * noise.noise(d * 5.0)
        v.co = V((d.x * 0.92 * k, d.y * 0.20 * (1 + 0.9 * noise.noise(d * 3.7 + V((4, 0, 0)))), d.z * 0.88 * k + 0.45))
        v.co.y += (v.co.z - 0.4) * 0.28  # it leans back
        v.co.z = max(v.co.z, -0.3)
    bm.verts.index_update()
    p.mesh([v.co.copy() for v in bm.verts], [[v.index for v in f.verts] for f in bm.faces], "soil", False)
    bm.free()
    for i in range(15):
        a = TAU * i / 15 + rng.uniform(-0.2, 0.2)
        d = V((math.cos(a), 0, math.sin(a)))
        front = -1 if i % 4 else 1
        c = V((0, front * 0.14, 0.45))
        mid = c + d * rng.uniform(0.5, 0.75) + V((0, front * rng.uniform(0.03, 0.16), rng.uniform(-0.08, 0.08)))
        end = mid + d * rng.uniform(0.2, 0.5) + V((rng.uniform(-0.2, 0.2), front * rng.uniform(0.0, 0.25), rng.uniform(-0.3, 0.05)))
        for q in (mid, end):
            q.z = max(q.z, -0.28)
        r = rng.uniform(0.045, 0.10)
        p.limb([c, mid, end], [r * 1.3, r * 0.65, 0.008], 6, "root", seed=i)
    p.limb([V((0, 0.05, 0.45)), V((0, 0.55, 0.36)), V((0.02, 0.95, 0.24))], [0.27, 0.24, 0.22], 12, "bark", end_kind="splint", jag=0.1, seed=9)
    return p


def unwrap(prop):
    """Smart projection by Blender, returns the uvs (0..1) per triangle."""
    verts, faces = [], []
    for pos, _, _ in prop.tris:
        k = len(verts)
        verts.extend(pos)
        faces.append((k, k + 1, k + 2))
    me = bpy.data.meshes.new("u")
    me.from_pydata(verts, [], faces)
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bm.to_mesh(me)
    bm.free()
    assert len(me.polygons) == len(prop.tris)
    ob = bpy.data.objects.new("u", me)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    me.uv_layers.new(name="UVMap")
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(70), island_margin=0.012)
    bpy.ops.object.mode_set(mode="OBJECT")
    uv = me.uv_layers[0].data
    out = []
    for poly, (pos, _, _) in zip(me.polygons, prop.tris):
        # match corners by position: the mesh may have turned the loop order
        cos = [me.vertices[me.loops[li].vertex_index].co for li in poly.loop_indices]
        lis = list(poly.loop_indices)
        row = []
        for p in pos:
            j = min(range(3), key=lambda i: (cos[i] - V(p)).length_squared)
            row.append(tuple(uv[lis[j]].uv))
        out.append(row)
    bpy.data.objects.remove(ob)
    return out


def paint(kind, p, n, rock, moss_amount):
    """p, n: N x 3 world points and normals of texels. Returns linear colour and height."""
    N = len(p)
    if kind == "rock":
        w = np.abs(n) ** 4
        w /= w.sum(1, keepdims=True)
        col = 0.0
        s = rock.shape[0]
        for axis, (a, b) in enumerate(((1, 2), (0, 2), (0, 1))):
            iu = ((p[:, a] / 1.3 % 1) * s).astype(int) % s
            iv = ((p[:, b] / 1.3 % 1) * s).astype(int) % s
            col = col + rock[iv, iu] * w[:, axis:axis + 1]
        lum = col.mean(1)
        mot = noise3(p, 3.0, 5)
        col = mix(np.array((0.060, 0.057, 0.048)), np.array((0.175, 0.160, 0.130)), smooth(0.3, 0.7, mot))
        col = col * np.clip(lum / lum.mean(), 0.5, 1.6)[:, None] ** 0.55
        col = mix(col, np.array((0.19, 0.22, 0.165)), smooth(0.66, 0.73, noise3(p, 6.5, 9, 5)) * 0.8)
        height = lum / lum.mean() * 0.6 + noise3(p, 9, 3) * 0.6
    elif kind == "soil":
        big = noise3(p, 4.0, 13)
        col = mix(np.array((0.028, 0.017, 0.009)), np.array((0.125, 0.078, 0.040)), smooth(0.3, 0.75, big))
        stones = smooth(0.70, 0.76, noise3(p, 11, 17, 3))
        col = mix(col, np.array((0.20, 0.17, 0.12)), stones)
        col = col * (0.6 + 0.8 * noise3(p, 30, 19, 2))[:, None]
        height = big * 2 + stones + noise3(p, 30, 19, 2)
        moss_amount = moss_amount * 0.6
    elif kind == "sawn":
        cx = p[:, 0] if np.ptp(p[:, 0]) > np.ptp(p[:, 1]) * 0.5 else p[:, 1]
        cy = p[:, 1] if np.ptp(p[:, 2]) < np.ptp(p[:, 1]) * 0.5 else p[:, 2]
        cx, cy = cx - (cx.min() + cx.max()) / 2, cy - (cy.min() + cy.max()) / 2
        r = np.hypot(cx, cy)
        rad = np.percentile(r, 99)
        rings = 0.5 + 0.5 * np.sin((r + noise3(p, 9, 21) * 0.045) * 330)
        col = mix(np.array((0.21, 0.155, 0.090)), np.array((0.095, 0.065, 0.036)), smooth(0.5, 0.9, rings))
        col = col * (0.6 + 0.8 * noise3(p, 14, 23))[:, None]
        crack = (np.abs(np.sin(np.arctan2(cy, cx) * 3 + noise3(p, 7, 25) * 8)) < 0.05) & (r > rad * 0.2)
        col[crack] *= 0.3
        col = mix(col, np.array((0.06, 0.045, 0.030)), smooth(rad * 0.86, rad * 0.94, r))
        height = rings * 0.4 - crack * 1.0
        moss_amount = moss_amount * 0.22
    elif kind == "splint":
        g = noise3(p * np.array((3.0, 28.0, 28.0), np.float32) if np.ptp(p[:, 0]) > 0.3 else p * np.array((28.0, 28.0, 3.0), np.float32), 1.0, 27, 3)
        col = mix(np.array((0.075, 0.048, 0.026)), np.array((0.30, 0.205, 0.105)), smooth(0.3, 0.7, g))
        height = g * 2
        moss_amount = moss_amount * 0.4
    else:  # bark and roots
        stretch = np.array((9.0, 48.0, 48.0) if np.ptp(p[:, 0]) > 2.5 else (46.0, 46.0, 10.0), np.float32)
        g = noise3(p * stretch, 1.0, 31, 4)
        furrow = smooth(0.28, 0.60, g)
        col = mix(np.array((0.048, 0.034, 0.022)), np.array((0.100, 0.076, 0.052)), furrow)
        col = col * (0.7 + 0.6 * noise3(p, 8, 33))[:, None]
        if kind == "root":
            col = mix(col, np.array((0.12, 0.075, 0.038)), smooth(0.45, 0.7, noise3(p, 3, 35)))
            moss_amount = moss_amount * 0.45
        height = furrow * 1.6 + noise3(p, 25, 37, 2) * 0.5
    moss = noise3(p, 2.6, 41, 5) * 1.5 - 0.75 + noise3(p, 17, 43, 3) * 0.55 - 0.275
    moss = smooth(0.38, 0.62, n[:, 2] * 0.75 + moss * 1.25 + n[:, 1] * 0.10) * moss_amount
    fuzz = noise3(p, 55, 45, 2)
    green = mix(np.array((0.016, 0.026, 0.005)), np.array((0.078, 0.098, 0.018)), smooth(0.3, 0.72, fuzz * 0.6 + noise3(p, 7, 47) * 0.4))
    col = mix(col, green, moss)
    height = height * (1 - moss) + moss * (1.4 + fuzz * 1.4)
    # the underside and the foot are darker and damp
    col = col * (0.55 + 0.45 * smooth(-0.05, 0.35, p[:, 2]))[:, None]
    return col, height


def bake_props():
    rock = linear(read_rgb("pbr_rock_albedo.jpg")[..., :3])
    albedo = np.zeros((PROP, PROP, 4), np.float32)
    heights = np.zeros((PROP, PROP), np.float32)
    builds = {"wood_rock_big": rock_prop(2.2, 1.15, 4, 7), "wood_rock_small": rock_prop(0.7, 0.40, 3, 4),
              "wood_stump": stump_prop(), "wood_log": log_prop(), "wood_root": root_prop()}
    meshes = {}
    for name, prop in builds.items():
        bo.reset()
        uvs = unwrap(prop)
        rx, ry, rw, rh = REGIONS[name]
        pad = 6
        by_kind = {}
        out = Mesh()
        tl = out.tris("wood_moss_rock")
        for (pos, nor, kind), uv in zip(prop.tris, uvs):
            t = [((rx + pad + u * (rw - 2 * pad)) / PROP, (ry + pad + v * (rh - 2 * pad)) / PROP) for u, v in uv]
            tl.append(tuple((pos[i], nor[i], t[i]) for i in range(3)))
            # rasterise: which texels, and where on the model each one is
            a = np.array(t) * PROP
            x0, y0 = np.floor(a.min(0) - 1).astype(int)
            x1, y1 = np.ceil(a.max(0) + 1).astype(int)
            xs, ys = np.meshgrid(np.arange(max(x0, rx), min(x1, rx + rw)) + 0.5, np.arange(max(y0, ry), min(y1, ry + rh)) + 0.5)
            d = (a[1, 1] - a[2, 1]) * (a[0, 0] - a[2, 0]) + (a[2, 0] - a[1, 0]) * (a[0, 1] - a[2, 1])
            if abs(d) < 1e-6:
                continue
            l0 = ((a[1, 1] - a[2, 1]) * (xs - a[2, 0]) + (a[2, 0] - a[1, 0]) * (ys - a[2, 1])) / d
            l1 = ((a[2, 1] - a[0, 1]) * (xs - a[2, 0]) + (a[0, 0] - a[2, 0]) * (ys - a[2, 1])) / d
            l2 = 1 - l0 - l1
            # a texel's width beyond the edge, so that seams do not show
            eps = -1.2 / math.sqrt(abs(d))
            keep = (l0 >= eps) & (l1 >= eps) & (l2 >= eps)
            if not keep.any():
                continue
            lam = np.stack([l0[keep], l1[keep], l2[keep]], 1)
            p = (lam @ np.array(pos)).astype(np.float32)
            n = (lam @ np.array(nor)).astype(np.float32)
            by_kind.setdefault(kind, []).append((xs[keep].astype(int), ys[keep].astype(int), p, n))
        for kind, parts in by_kind.items():
            x, y, p, n = (np.concatenate([q[i] for q in parts]) for i in range(4))
            n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6)
            moss = 0.55 if name == "wood_rock_small" else 1.0
            if kind in ("sawn", "splint"):  # each cut face has its own middle
                col, h = np.zeros((len(p), 3)), np.zeros(len(p))
                groups = [np.ones(len(p), bool)]
                if name == "wood_log" and kind == "splint":
                    groups = [p[:, 0] > 1.4, p[:, 0] <= 1.4]
                for g in groups:
                    if g.any():
                        col[g], h[g] = paint(kind, p[g], n[g], rock, moss)
            else:
                col, h = paint(kind, p, n, rock, moss)
            albedo[y, x, :3] = srgb(col)
            albedo[y, x, 3] = 1
            heights[y, x] = h
        meshes[name] = out
    write_image(dilate(albedo, 10)[..., :3], "pbr_wood_props_albedo.jpg")
    filled = dilate(np.dstack([np.repeat(heights[..., None], 3, 2), albedo[..., 3]]), 6)[..., 0]
    write_image(normal_from_height(filled, 0.8), "pbr_wood_props_normal.jpg")
    for name, out in meshes.items():
        out.save(name)
    return meshes


# ---------------------------------------------------------------- showing what was built
SUN = V((0.55, -0.45, 0.70)).normalized()
TEXTURE_OF = {"wood_twig": "pbr_wood_leaves.png", "wood_leaf_low": "pbr_wood_leaves.png", "wood_bark": "pbr_wood_bark_albedo.jpg",
              "wood_far": "pbr_wood_far.png", "wood_moss_rock": "pbr_wood_props_albedo.jpg"}
_mats = {}


def preview_material(name, lit):
    """Lambert on the file's own normals, both sides alike: what the engine does with back_normals = keep."""
    key = (name, lit)
    if key in _mats:
        return _mats[key]
    cut = {"wood_twig": 0.45, "wood_leaf_low": 0.45, "wood_far": 0.4}.get(name)

    def setup(nt, em, out):
        tx = nt.nodes.new("ShaderNodeTexImage")
        tx.image = bpy.data.images.load(os.path.join(TEX, TEXTURE_OF[name]), check_existing=True)
        colour = tx.outputs["Color"]
        if lit:
            at = nt.nodes.new("ShaderNodeAttribute")
            at.attribute_name = "n"
            turn = nt.nodes.new("ShaderNodeVectorTransform")
            turn.vector_type, turn.convert_from, turn.convert_to = "NORMAL", "OBJECT", "WORLD"
            nt.links.new(at.outputs["Vector"], turn.inputs[0])
            dot = nt.nodes.new("ShaderNodeVectorMath")
            dot.operation = "DOT_PRODUCT"
            nt.links.new(turn.outputs[0], dot.inputs[0])
            dot.inputs[1].default_value = SUN
            cl = nt.nodes.new("ShaderNodeClamp")
            nt.links.new(dot.outputs["Value"], cl.inputs[0])
            light = nt.nodes.new("ShaderNodeVectorMath")
            light.operation = "MULTIPLY_ADD"
            nt.links.new(cl.outputs[0], light.inputs[0])
            light.inputs[1].default_value = (1.65, 1.40, 1.05)
            light.inputs[2].default_value = (0.55, 0.62, 0.70)
            mul = nt.nodes.new("ShaderNodeVectorMath")
            mul.operation = "MULTIPLY"
            nt.links.new(colour, mul.inputs[0])
            nt.links.new(light.outputs[0], mul.inputs[1])
            colour = mul.outputs[0]
        nt.links.new(colour, em.inputs["Color"])
        if cut:
            gt = nt.nodes.new("ShaderNodeMath")
            gt.operation = "GREATER_THAN"
            gt.inputs[1].default_value = cut
            nt.links.new(tx.outputs["Alpha"], gt.inputs[0])
            tr = nt.nodes.new("ShaderNodeBsdfTransparent")
            mx = nt.nodes.new("ShaderNodeMixShader")
            nt.links.new(gt.outputs[0], mx.inputs[0])
            nt.links.new(tr.outputs[0], mx.inputs[1])
            nt.links.new(em.outputs[0], mx.inputs[2])
            nt.links.new(mx.outputs[0], out.inputs[0])
        else:
            nt.links.new(em.outputs[0], out.inputs[0])

    _mats[key] = emission_material(name + ("_lit" if lit else "_flat"), setup)
    return _mats[key]


def blender_object(name, mesh, lit=True, skip=()):
    verts, faces, uvs, normals, slots, mats = [], [], [], [], [], []
    for mat, tl in mesh.by.items():
        if not tl:
            continue
        slot = len(mats)
        mats.append(preview_material(mat, lit))
        for t in tl:
            if t[0][2] in skip:
                continue
            k = len(verts)
            verts.extend(c[0] for c in t)
            normals.extend(c[1] for c in t)
            uvs.extend(c[2] for c in t)
            faces.append((k, k + 1, k + 2))
            slots.append(slot)
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    for m in mats:
        me.materials.append(m)
    me.uv_layers.new(name="UVMap").data.foreach_set("uv", np.array(uvs, np.float32).ravel())
    me.attributes.new("n", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", np.array(normals, np.float32).ravel())
    me.polygons.foreach_set("material_index", np.array(slots, np.int32))
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def camera(loc, target, ortho=None, lens=30):
    sc = bpy.context.scene
    cam = sc.camera
    if cam is None:
        cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
        sc.collection.objects.link(cam)
        sc.camera = cam
    cam.location = loc
    cam.rotation_euler = (V(target) - V(loc)).to_track_quat("-Z", "Y").to_euler()
    cam.data.clip_end = 2000
    cam.data.type = "ORTHO" if ortho else "PERSP"
    if ortho:
        cam.data.ortho_scale = ortho
    else:
        cam.data.lens = lens


# ---------------------------------------------------------------- far pictures
# two crossed cards look narrower from between them, so the firs' are drawn a little wide
FAR_WIDE = {"wood_fir_a": 1.13, "wood_fir_b": 1.11, "wood_fir_young": 1.13}
FAR = {"wood_fir_a": 2, "wood_fir_b": 2, "wood_fir_young": 2, "wood_beech": 3, "wood_dead": 2}


def build_far(meshes):
    bo.reset()
    _mats.clear()
    cycles_setup(12)
    bpy.context.scene.render.film_transparent = True
    shots = []  # (name, view, angle, width m, lo z, hi z, image)
    for name, views in FAR.items():
        ob = blender_object(name, meshes[name], lit=False, skip=[])
        # the fallen leaves lie on the ground and are no part of the standing picture
        co = np.array([v.co for v in ob.data.vertices])
        if name == "wood_beech":
            bm = bmesh.new()
            bm.from_mesh(ob.data)
            bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.calc_center_median().z < 0.08 and f.calc_center_median().xy.length > 0.55], context="FACES")
            bm.to_mesh(ob.data)
            bm.free()
            co = np.array([v.co for v in ob.data.vertices])
        hi = float(co[:, 2].max())
        for k in range(views):
            a = math.pi * k / views
            right = V((math.cos(a), math.sin(a), 0))
            fwd = V((-math.sin(a), math.cos(a), 0))
            u = co @ np.array(right)
            half = float(np.abs(u).max()) * 1.02
            ph = 512
            pw = max(64, min(512, int(math.ceil(ph * 2 * half / hi / 4)) * 4))
            camera(V((0, 0, hi / 2)) - fwd * 100, V((0, 0, hi / 2)), ortho=max(hi, 2 * half))
            a_img = render_to_array(pw, ph) if True else None
            shots.append([name, k, a, 2 * half, 0.0, hi, a_img])
        bpy.data.objects.remove(ob)
    return shots


def pack_far(shots, gains):
    """Shelves of 512 px rows; writes the atlas and returns the far meshes."""
    width = 2048
    x = y = 0
    places = []
    for s in shots:
        w = s[6].shape[1]
        if x + w + 8 > width:
            x, y = 0, y + 520
        places.append((x + 4, y + 4))
        x += w + 8
    height = 1024 if y + 520 <= 1024 else 2048
    atlas = np.zeros((height, width, 4), np.float32)
    for (px, py), s in zip(places, shots):
        img = s[6].copy()
        g = gains.get(s[0], np.ones(3))
        img[..., :3] = srgb(linear(img[..., :3]) * g)
        if s[0] == "wood_beech":  # its many small holes close up in a small picture
            img[..., 3] *= 0.82
        atlas[py:py + img.shape[0], px:px + img.shape[1]] = img
    write_image(dilate(atlas, 24), "pbr_wood_far.png")
    meshes = {}
    for (px, py), (name, k, a, wide, lo, hi, img) in zip(places, shots):
        m = meshes.setdefault(name, Mesh())
        right = V((math.cos(a), math.sin(a), 0))
        pw, ph = img.shape[1], img.shape[0]
        span = max(hi, wide)  # the ortho frame the picture was taken with
        metres = span / max(pw, ph)
        halfw = pw * metres / 2
        zlo = hi / 2 - ph * metres / 2
        uv = lambda u, v: ((px + u * pw) / width, (py + (v - zlo) / metres) / height)
        bottom = -0.25
        cols = [-halfw, 0.0, halfw]
        for c0, c1 in zip(cols, cols[1:]):
            corners = []
            for u, v in ((c0, max(bottom, zlo)), (c1, max(bottom, zlo)), (c1, hi), (c0, hi)):
                nor = (right * (u / halfw) * 0.9 + UP * 0.8).normalized()
                corners.append((tuple(right * u * FAR_WIDE.get(name, 1.0) + UP * v), tuple(nor), uv(u / (2 * halfw) + 0.5, v)))
            tl = m.tris("wood_far")
            tl.append((corners[0], corners[1], corners[2]))
            tl.append((corners[0], corners[2], corners[3]))
    for name, m in meshes.items():
        m.save(name + "_far")
    return meshes


def measure(mesh, hi_width, az):
    """Lit render of one level from the side: silhouette size and mean colour."""
    bo.reset()
    _mats.clear()
    cycles_setup(8)
    bpy.context.scene.render.film_transparent = True
    hi, span = hi_width
    ob = blender_object("m", mesh, skip=[])
    fwd = V((-math.sin(az), math.cos(az), 0))
    camera(V((0, 0, hi / 2)) - fwd * 100, V((0, 0, hi / 2)), ortho=span)
    img = render_to_array(256, 256)
    al = img[..., 3]
    mask = al > 0.5
    col = (linear(img[..., :3]) * al[..., None]).sum((0, 1)) / al.sum()
    metres = span / 256
    above = int((0.35 / metres) + 128 - hi / 2 / metres)  # leave out what lies on the ground
    above = max(0, above)
    ys, xs = np.nonzero(mask[above:])
    # widths as the 1..99 % extent, so that one leaf does not decide
    w = (np.percentile(xs, 99.5) - np.percentile(xs, 0.5)) * metres
    h = (np.percentile(ys, 99.8) - np.percentile(ys, 0.0) + above) * metres - 0.35 + 0.35
    return float(w), float(h), col, float(mask.sum()) * metres * metres


def compare(levels):
    """levels: {name: [full, light, far]}. Returns per-name rows and the far gains that match colour."""
    report, gains = {}, {}
    for name, ms in levels.items():
        co = np.array([c[0] for tl in ms[0].by.values() for t in tl for c in t if c[0][2] > 0.1])
        hi = float(co[:, 2].max())
        span = max(hi, 2 * float(np.abs(co[:, :2]).max())) * 1.05
        rows = []
        for m in ms:
            acc = [measure(m, (hi, span), az) for az in (0.0, math.pi / 4, math.pi / 2, 2.4, 3.9)]
            rows.append([np.mean([a[i] for a in acc], axis=0) for i in range(4)])
        report[name] = rows
        gains[name] = rows[0][2] / np.maximum(rows[2][2], 1e-4)
    return report, gains


def print_report(report):
    for name, rows in report.items():
        f = rows[0]
        for label, r in zip(("light", "far"), rows[1:]):
            print("MATCH %-15s %-5s width %+5.1f%% height %+5.1f%% colour %s cover %+5.1f%%" % (
                name, label, 100 * (r[0] / f[0] - 1), 100 * (r[1] / f[1] - 1),
                " ".join("%+5.1f%%" % v for v in 100 * (r[2] / f[2] - 1)), 100 * (r[3] / f[3] - 1)))


def figure():
    """A 1.55 m figure for scale."""
    m = Mesh()
    t = m.tris("wood_bark")
    tube(t, [V((0, 0, 0)), V((0, 0, 0.8)), V((0, 0, 1.3))], [0.11, 0.16, 0.14], 10, "splint", cap=True)
    tube(t, [V((0, 0, 1.33)), V((0, 0, 1.45)), V((0, 0, 1.55))], [0.09, 0.11, 0.05], 10, "splint", cap=True)
    return m


def scene_for_preview(samples=16):
    bo.reset()
    _mats.clear()
    cycles_setup(samples)
    sc = bpy.context.scene
    sc.render.film_transparent = False
    world = bpy.data.worlds.new("w")
    sc.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.45, 0.47, 0.47, 1)


def ground(size=300):
    def setup(nt, em, out):
        no = nt.nodes.new("ShaderNodeTexNoise")
        no.inputs["Scale"].default_value = 0.6
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        nt.links.new(geo.outputs["Position"], no.inputs["Vector"])
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[1].position = 0.4, 0.62
        ramp.color_ramp.elements[0].color = (0.10, 0.065, 0.030, 1)
        ramp.color_ramp.elements[1].color = (0.075, 0.095, 0.028, 1)
        nt.links.new(no.outputs["Fac"], ramp.inputs[0])
        nt.links.new(ramp.outputs[0], em.inputs[0])
        nt.links.new(em.outputs[0], out.inputs[0])

    me = bpy.data.meshes.new("g")
    s = size / 2
    me.from_pydata([(-s, -s, -0.001), (s, -s, -0.001), (s, s, -0.001), (-s, s, -0.001)], [], [(0, 1, 2, 3)])
    me.materials.append(emission_material("ground", setup))
    bpy.context.scene.collection.objects.link(bpy.data.objects.new("g", me))


def shot(path, w, h):
    sc = bpy.context.scene
    sc.render.resolution_x, sc.render.resolution_y = w, h
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)


def put(ob, at, yaw=0.0, scale=1.0):
    d = ob.copy()
    bpy.context.scene.collection.objects.link(d)
    d.location, d.rotation_euler.z, d.scale = at, yaw, (scale,) * 3
    return d


def previews(out, models, what):
    os.makedirs(out, exist_ok=True)
    if "solo" in what:
        scene_for_preview()
        ground()
        trees = [n for n in FAR if n in models]
        x = 0.0
        fig = blender_object("fig", figure())
        for n in trees:
            ob = blender_object(n, models[n])
            ob.location.x = x
            put(fig, (x + 2.2, 0, 0))
            x += 9.0
        fig.location = (-4, 0, 0)
        mid = (x - 9) / 2
        camera((mid, -100, 9.6), (mid, 0, 9.6), ortho=46)
        shot(os.path.join(out, "trees.png"), 1700, 780)
        scene_for_preview()
        ground()
        small = ["wood_sapling", "wood_fern", "wood_bush", "wood_grass", "wood_weed", "wood_rock_small", "wood_stump", "wood_rock_big", "wood_log", "wood_root"]
        places = {"wood_sapling": (-4.4, 0), "wood_fern": (-2.9, 0), "wood_bush": (-1.0, 0.2), "wood_grass": (1.2, -0.4), "wood_weed": (2.9, -0.5),
                  "wood_rock_small": (4.3, -0.3), "wood_stump": (-3.6, 3.4), "wood_rock_big": (-0.8, 3.8), "wood_log": (2.8, 3.0), "wood_root": (4.6, 4.6)}
        for n in small:
            if n in models:
                ob = blender_object(n, models[n])
                ob.location = (*places[n], 0)
        fig = blender_object("fig", figure())
        fig.location = (-5.6, 1.5, 0)
        camera((0, -9.0, 4.6), (0, 1.2, 0.35), lens=34)
        shot(os.path.join(out, "small.png"), 1600, 850)
        camera((-2.2, -2.6, 1.7), (-2.2, 0.8, 0.2), lens=32)
        shot(os.path.join(out, "close.png"), 1200, 800)
    if "levels" in what:
        # each level at the screen size it has in the game at its switch, side by side
        for name in FAR:
            if name not in models:
                continue
            scene_for_preview()
            fig = blender_object("fig", figure())
            hi = max(c[0][2] for tl in models[name].by.values() for t in tl for c in t)
            span = hi * 1.1
            for i, suffix in enumerate(("", "_l1", "_far")):
                if name + suffix in models:
                    ob = blender_object(name + suffix, models[name + suffix])
                    ob.location = ((i - 1) * span * 0.55, 0, 0)
            fig.location = (span * 0.9, 0, 0)
            camera((0, -200, hi / 2), (0, 0, hi / 2), ortho=span * 1.9)
            shot(os.path.join(out, name + "_levels.png"), 950, 540)
    if "grove" in what:
        scene_for_preview(12)
        ground()
        obs = {n: blender_object(n, m) for n, m in models.items() if not n.endswith(("_l1", "_far"))}
        for o in obs.values():
            o.location = (0, -500, 0)
        far = {n: blender_object(n, m) for n, m in models.items() if n.endswith(("_l1", "_far"))}
        for o in far.values():
            o.location = (0, -500, 0)
        rng = random.Random(5)
        placed = [(0.0, 0.0)]

        def scatter(names, count, rmin, rmax, clear, scale=(0.85, 1.15), path=1.4):
            done = tries = 0
            while done < count and tries < count * 30:
                tries += 1
                x, y = rng.uniform(-rmax * 0.8, rmax * 0.8), rng.uniform(rmin, rmax)
                if abs(x - math.sin(y * 0.12) * 1.5) < path or any(math.hypot(x - px, y - py) < clear for px, py in placed):
                    continue
                if clear > 0.5:
                    placed.append((x, y))
                n = rng.choice(names)
                d = math.hypot(x, y)
                src = obs.get(n)
                if d > 78 and n + "_far" in far:
                    src = far[n + "_far"]
                elif d > 30 and n + "_l1" in far:
                    src = far[n + "_l1"]
                if src:
                    put(src, (x, y, 0), rng.uniform(0, TAU), rng.uniform(*scale))
                    done += 1

        scatter(["wood_fir_a", "wood_fir_a", "wood_fir_b", "wood_fir_b", "wood_beech", "wood_dead", "wood_fir_young"], 34, 5, 40, 3.2)
        scatter(["wood_fir_a", "wood_fir_b", "wood_beech"], 110, 34, 110, 3.0)
        scatter(["wood_rock_big", "wood_log", "wood_stump", "wood_root", "wood_rock_small"], 12, 3, 24, 1.6)
        scatter(["wood_sapling"], 5, 4, 16, 0.8)
        scatter(["wood_bush"], 14, 4, 40, 0.9)
        scatter(["wood_fern"], 190, -1, 34, 0.0, path=1.0)
        scatter(["wood_grass"], 260, -2, 30, 0.0, path=0.45)
        scatter(["wood_weed"], 110, -1, 18, 0.0, path=0.2)
        camera((0, -3.5, 1.65), (0.2, 12, 3.0), lens=24)
        shot(os.path.join(out, "grove.png"), 1600, 900)


# ---------------------------------------------------------------- all of it
def load_models():
    """The meshes, rebuilt in memory (the props come from their last bake)."""
    models = {}
    for name, spec in FIRS.items():
        models[name], models[name + "_l1"] = fir(spec, False), fir(spec, True)
    models["wood_beech"], models["wood_beech_l1"] = beech(False), beech(True)
    models["wood_dead"], models["wood_dead_l1"] = dead_tree(False), dead_tree(True)
    models["wood_sapling"] = sapling()
    models["wood_fern"] = fern()
    models["wood_bush"] = bramble()
    models["wood_grass"] = grass()
    models["wood_weed"] = weed()
    return models


def main():
    global ROOT, TEX, OUT
    args = sys.argv[sys.argv.index("--") + 1:]
    ROOT = os.path.abspath(args[0])
    TEX = os.path.join(ROOT, "assets", "textures", "pbr")
    OUT = os.path.join(ROOT, "assets", "models")
    preview = what = None
    if "--preview" in args:
        i = args.index("--preview")
        preview = os.path.abspath(args[i + 1])
        what = args[i + 2].split(",") if len(args) > i + 2 else ["solo", "levels", "grove"]
    build_leaf_atlas()
    bo.reset()
    build_bark()
    props = bake_props()
    bo.reset()
    models = load_models()
    for name, m in models.items():
        m.save(name)
    shots = build_far(models)
    far = pack_far(shots, {})
    levels = {n: [models[n], models[n + "_l1"], far[n]] for n in FAR}
    report, gains = compare(levels)
    bo.reset()
    far = pack_far(shots, gains)
    levels = {n: [models[n], models[n + "_l1"], far[n]] for n in FAR}
    report, _ = compare(levels)
    print_report(report)
    models.update(props)
    models.update({n + "_far": m for n, m in far.items()})
    for name, m in sorted(models.items()):
        print("MODEL %-20s tris %5d  %4d KB" % (name, m.count(), os.path.getsize(os.path.join(OUT, name + ".glb")) // 1024))
    if preview:
        previews(preview, models, what)


if __name__ == "__main__":
    main()
