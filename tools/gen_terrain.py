#!/usr/bin/env python3
"""Generates the Surface's valley as ONE piece of rock: assets/models/srf_terr_*.glb.

Run:   python tools/gen_terrain.py [--vox 0.5] [--fast] [--rim]     (numpy, scipy, scikit-image; Blender for the
       triangle reduction: $BLENDER, default D:/blender/blender.exe)
Then:  python tools/gen_grass.py        (turf edges and grass read the new meshes)

Deterministic, no external assets. Everything is authored in WORLD coordinates around the model
origin (400, 0, 0): spawn at vec3(400, 0, 0), scale 1. The triangles are also the colliders (ADR-032).

HOW. The ground is a function F(x, y, z): negative inside rock and soil, positive in the air. It is put
together from the valley's parts (cliff ring, ravine, the raised blocks, talus, fallen boulders) and
roughened where it is steep: beds of rock with their own overhang, the same all round the valley and on
both banks of the ravine, split by upright joints. Marching cubes takes the zero surface, Blender thins it
out, and the turf / soil / rock borders are cut into the triangles as smooth lines.

WHAT MUST STAY (assets/scripts/surface.lua and tools/dev/test_surface.lua count on it; check() below
fails the run otherwise): the tops of the blocks and the routes at their heights (CONTRACT), clear air
where things fly (AIR), a ravine nobody can jump, and no way out of the valley on foot.
"""
import json
import math
import os
import struct
import subprocess
import sys
import tempfile

import numpy as np
from scipy import ndimage

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
MODELS = os.path.join(ROOT, "assets", "models")
BLENDER = os.environ.get("BLENDER", "D:/blender/blender.exe")
OX = 400.0
X0, X1, Z0, Z1, Y0, Y1 = 333.0, 467.0, -67.0, 67.0, -18.6, 37.0
MAP = 0.25  # metres per sample of the 2D maps

# ---- what stands where ------------------------------------------------------------------
# level ground (y = 0): x0, x1, z0, z1
FLAT = [(388.5, 411.5, -10.5, 20.0), (391.0, 413.5, 29.0, 43.0), (396.0, 404.0, 18.0, 32.0), (404.0, 414.5, 18.5, 27.0),
        (377.0, 384.5, -26.0, -17.5), (387.5, 399.0, -31.5, -24.5), (353.0, 367.0, -26.0, -18.0), (357.5, 360.5, -43.0, -36.5),
        (422.0, 434.5, 5.0, 34.0), (380.8, 383.2, 40.8, 42.6), (404.0, 412.0, -21.5, -16.0)]
PATHS = [[(400, 31), (400, 9), (400, -6)], [(400, 12), (393, 15)], [(396, 12), (386, -4), (383, -16), (379, -22)],
         [(386, -10), (397, -22), (398, -28)], [(404, -11), (409, -18.8)], [(410, -10), (412, 3), (411, 14)],
         [(401, 14), (408, 23.2)]]
# raised blocks: name, x0, x1, z0, z1, top
LEDGE, TERRACE, SHELF = (418.0, 452.0, -28.0, -16.0, 4.5), (414.0, 424.0, 8.0, 28.0, 2.5), (433.5, 452.0, 6.0, 33.0, 6.0)
MESA, LOOKOUT = (350.0, 363.1, -33.5, -26.9, 4.5), (384.0, 388.0, -30.0, -26.0, 6.0)
STEPS = [(388.0 + (5 - i) * 1.6, 389.6 + (5 - i) * 1.6, -29.6, -26.4, float(i)) for i in range(1, 6)]
RAMPS = [(409.0, 418.0, -20.0, -17.6, 4.5), (408.0, 414.0, 22.0, 24.4, 2.5)]  # x foot, x top, z0, z1, rise
BRIDGE_Z = (-24.4, -19.6)
# spots whose height a script or a test relies on: x, z, y, tolerance
CONTRACT = [(400, 29, 0, .02), (400, 20, 0, .02), (396, 17.5, 0, .02), (394.5, 13, 0, .02), (394.5, 15, 0, .02), (406, 11.2, 0, .02),
            (400, 4, 0, .02), (379, -28.5, 0, .12), (382, -22, 0, .02), (379.8, -22, 0, .06), (363.8, -22, 0, .06), (360, -36.5, 0, .06),
            (359, -38, 0, .03), (358, -42, 0, .06), (382, 42, 0, .06), (359.8, -30.2, 4.5, .02), (359.0, -31.0, 4.5, .02),
            (386, -28, 6, .02), (388.8, -28, 5, .03), (390.4, -28, 4, .03), (392, -28, 3, .03), (393.6, -28, 2, .03), (395.2, -28, 1, .03),
            (423, -19, 4.5, .02), (431, -26, 4.5, .02), (430, -24.5, 4.5, .02), (440, -23, 4.5, .02), (441, -17.6, 4.5, .06),
            (413.5, -18.8, 2.25, .08), (411, 23.2, 1.25, .08), (416, 25.5, 2.5, .02), (417, 18, 2.5, .02), (423.3, 16, 2.5, .02),
            (415, 25, 2.5, .07), (438, 30, 6, .05), (439.5, 22, 6, .05), (401, -28, None, 0)]
# air that has to be free: x0, x1, y0, y1, z0, z1 (the bell and its lane, the crate's pocket, the belt, the drop into the ravine)
AIR = [(429.6, 432.4, 3.2, 9.0, -43.9, -28.6), (427.0, 436.0, 5.0, 12.0, -42.0, -29.0), (424.6, 427.4, 2.6, 12.0, 13.0, 33.0),
       (424.2, 432.8, 0.7, 4.0, 7.0, 32.0), (370.5, 373.5, -13.0, 6.0, -31.5, -20.0), (366.4, 377.6, -1.6, 4.0, -23.4, -20.6),
       (363.8, 365.4, 0.3, 4.0, -34.0, -25.0), (396.0, 404.0, 0.2, 5.5, 31.6, 41.4), (437.6, 443.4, 4.7, 8.0, -26.4, -19.6),
       (424.0, 433.0, 4.0, 9.0, 7.0, 32.0), (357.3, 360.5, 0.2, 3.0, -39.5, -36.0),
       (415.2, 419.0, -0.2, 3.0, 0.4, 3.6), (419.5, 423.5, -1.2, 2.5, 0.4, 3.6),  # the rail cut
       (424.8, 427.0, -2.4, 0.6, 0.4, 3.6), (428.0, 430.0, -2.9, -0.8, 0.4, 3.6),  # and the tunnel,
       (436.0, 454.0, -4.5, -1.4, 0.4, 3.6)]  # all the way to the far shutter


# the rail cut to the tunnel (assets/scripts/spillway.lua and build_outdoor.py carry the same line):
# height of the rail top along x, at z = CUT_Z. The ramp and its portal stand in the cut; rock is heaped
# over the tunnel's first metres. Keep in step with RAIL in those two files.
CUT_Z = 2.0
RAIL = [(413.5, 0.04), (415.5, -0.21), (430.0, -3.835), (436.0, -4.585)]


def rail(x):
    return np.interp(x, [p[0] for p in RAIL], [p[1] for p in RAIL]).astype(np.float32)


# ---- noise ------------------------------------------------------------------------------
def _h(ix, iy, iz, seed):
    n = (ix.astype(np.uint32) * np.uint32(374761393) + iy.astype(np.uint32) * np.uint32(668265263)
         + iz.astype(np.uint32) * np.uint32(1440662683) + np.uint32(seed * 7919 + 13))
    n = (n ^ (n >> np.uint32(13))) * np.uint32(1274126177)
    n = (n ^ (n >> np.uint32(16))) * np.uint32(2246822519)
    return ((n ^ (n >> np.uint32(15))) & np.uint32(0xFFFFFF)).astype(np.float32) / float(0x1000000)


def noise(x, y, z, seed):  # value noise in [-1, 1]
    ix, iy, iz = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64), np.floor(z).astype(np.int64)
    fx, fy, fz = x - ix, y - iy, z - iz
    fx, fy, fz = (f * f * f * (f * (f * 6 - 15) + 10) for f in (fx, fy, fz))
    out = 0.0
    for i in (0, 1):
        for j in (0, 1):
            for k in (0, 1):
                w = (fx if i else 1 - fx) * (fy if j else 1 - fy) * (fz if k else 1 - fz)
                out = out + w * _h(ix + i, iy + j, iz + k, seed)
    return out * 2 - 1


def fbm(x, y, z, seed, octaves=3, gain=0.5):
    total, amp, norm = 0.0, 1.0, 0.0
    for o in range(octaves):
        total = total + amp * noise(x, y, z, seed + 17 * o)
        norm += amp
        amp *= gain
        x, y, z = x * 2.03 + 5.3, y * 2.03 + 1.7, z * 2.03 + 9.1
    return total / norm


def n2(x, z, cell, seed, octaves=2):
    return fbm(x / cell, np.zeros_like(x) + 0.37, z / cell, seed, octaves)


def cells(x, z, layer, cell, seed):
    """Upright joints: per point (a random number of its block, metres to the block's edge)."""
    u, v = x / cell, z / cell
    iu, iv = np.floor(u).astype(np.int64), np.floor(v).astype(np.int64)
    d1 = np.full(x.shape, 9.0, np.float32)
    d2, rnd = d1.copy(), np.zeros_like(d1)
    for i in (-1, 0, 1):
        for j in (-1, 0, 1):
            cu, cv = iu + i, iv + j
            px, pz = cu + 0.15 + 0.7 * _h(cu, layer, cv, seed), cv + 0.15 + 0.7 * _h(cu, layer, cv, seed + 1)
            d = np.hypot(px - u, pz - v)
            near = d < d1
            d2 = np.where(near, d1, np.minimum(d2, d))
            rnd = np.where(near, _h(cu, layer, cv, seed + 2), rnd)
            d1 = np.where(near, d, d1)
    return rnd * 2 - 1, (d2 - d1) * cell * 0.5


def sstep(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def smax(a, b, k):
    h = np.clip(k - np.abs(a - b), 0, None) / k
    return np.maximum(a, b) + h * h * k * 0.25


def smin(a, b, k):
    return -smax(-a, -b, k)


def rrect(x, z, x0, x1, z0, z1, r=0.0):
    qx, qz = np.abs(x - (x0 + x1) / 2) - (x1 - x0) / 2 + r, np.abs(z - (z0 + z1) / 2) - (z1 - z0) / 2 + r
    return np.hypot(np.maximum(qx, 0), np.maximum(qz, 0)) + np.minimum(np.maximum(qx, qz), 0) - r


def seg(x, z, a, b):
    dx, dz = b[0] - a[0], b[1] - a[1]
    t = np.clip(((x - a[0]) * dx + (z - a[1]) * dz) / (dx * dx + dz * dz), 0, 1)
    return np.hypot(x - a[0] - t * dx, z - a[1] - t * dz)


# ---- strata: one stack of beds for the whole valley, dipping a little to the south-west -----
_r = np.random.default_rng(5)
_r2 = np.random.default_rng(6).uniform(-0.3, 1.0, 10)
_edges = [-24.0]
while _edges[-1] < 46:
    _edges.append(_edges[-1] + float(_r.choice([0.55, 0.9, 1.3, 1.9, 2.8], p=[.18, .24, .26, .2, .12])))
BED = np.array(_edges)
_out = _r.uniform(-1, 1, len(BED) - 1)
_out[1::2] = np.abs(_out[1::2]) * 0.9 + 0.1  # hard beds stand out, soft ones between them are eaten back
_out[0::2] = -np.abs(_out[0::2]) * 0.9
BED_Y = np.stack([BED[:-1] + 0.12, BED[1:] - 0.12], 1).ravel()
BED_V = np.repeat(_out, 2)


def bed_coord(x, y, z):
    return y + 0.045 * (x - 400) - 0.03 * z + 0.9 * n2(x, z, 17.0, 91) + 0.12 * noise(x / 2.1, y / 2.1, z / 2.1, 95)


def rock(x, y, z):
    """How far the rock stands out of the mean wall, about -1 .. 1."""
    b = bed_coord(x, y, z)
    s = np.interp(b, BED_Y, BED_V).astype(np.float32)
    wx, wz = x + 0.9 * noise(x / 3, y / 5, z / 3, 61), z + 0.9 * noise(x / 3, y / 5, z / 3, 62)
    group = np.floor((b + 40) / 5.7).astype(np.int64)
    big, e1 = cells(wx, wz, group, 5.2, 71)
    small, e2 = cells(wx, wz, np.floor((b + 40) / 2.4).astype(np.int64), 2.1, 77)
    crack = 0.75 * np.clip(1 - e1 / 0.5, 0, 1) + 0.30 * np.clip(1 - e2 / 0.35, 0, 1)
    return 0.42 * s + 0.42 * big + 0.20 * small - crack + 0.30 * fbm(x / 2.6, y / 1.9, z / 2.6, 65, 2)


# ---- 2D maps --------------------------------------------------------------------------------
class Maps:
    pass


def centre_line(z):
    """The ravine: middle and half width at the rim, for |z| up to 66."""
    env = sstep((np.abs(z + 22) - 5) / 8)  # straight and exactly 12 m where the bridge crosses
    c = 372 + env * (1.7 * np.sin((z + 22) / 8.5) * np.where(z > -22, 1.0, 0.55) + 1.5 * sstep((z - 2) / 14) * (1 - 0.8 * sstep((z - 26) / 14)))
    w = 6 + env * (0.75 * np.sin(z / 5.3 + 1.0) + 0.5 * np.sin(z / 2.9) + 0.25)
    past = np.clip(np.abs(z) - 43, 0, None)  # beyond the cliffs: a slot that narrows and turns out of sight
    turn = 9.0 * sstep(past / 17)
    c = c + np.where(z > 0, -turn, turn)
    w = w * (1 - 0.42 * sstep(past / 5)) - 3.6 * sstep((past - 9) / 9)
    return c, w


GULLIES = [  # x, z on the wall's foot, half width, depth, talus height, talus reach
    (397.0, -44.0, 3.2, 5.0, 4.0, 6.6), (415.0, -44.0, 2.4, 3.6, 2.6, 4.3), (356.0, 13.0, 3.0, 4.5, 3.4, 5.6), (444.0, -4.0, 3.6, 5.5, 4.3, 7.0),
    (386.0, 44.0, 2.4, 3.6, 2.4, 3.8), (429.0, 44.0, 3.4, 5.0, 4.0, 6.4), (356.0, -12.0, 2.2, 3.0, 2.2, 3.6)]


def build_maps():
    m = Maps()
    xs, zs = np.arange(X0 - 1, X1 + 1.01, MAP), np.arange(Z0 - 1, Z1 + 1.01, MAP)
    x, z = np.meshgrid(xs, zs, indexing="ij")
    x, z = x.astype(np.float32), z.astype(np.float32)
    flat = np.minimum.reduce([np.maximum(rrect(x, z, *r), 0) for r in FLAT])
    path = np.minimum.reduce([seg(x, z, p[i], p[i + 1]) for p in PATHS for i in range(len(p) - 1)])
    m.path = path
    # the ravine
    c, w = centre_line(z)
    calm = sstep((np.maximum(np.abs(z + 22) - 2.4, 0)) / 2.5)  # nothing wanders at the bridge
    east = x > c
    wander = np.where(east, 0.75 * n2(x * 0, z, 4.3, 31) + 0.35 * n2(x * 0, z, 1.7, 33), 0.75 * n2(x * 0, z, 4.7, 37) + 0.35 * n2(x * 0, z, 1.9, 39))
    m.rav = np.abs(x - c) - w - calm * wander  # < 0 in the ravine
    m.calm = calm
    # the cliff ring: a rounded square, pushed in and out by headlands and coves
    r = np.where(x < 400, np.where(z < 0, 3.0, 9.0), 12.0)
    ring = -rrect(x, z, 356, 444, -44, 44, r)
    head = 3.2 * n2(x, z, 13.0, 11, 2) + 1.3 * n2(x, z, 5.0, 13, 2) + 1.1
    # places where the wall may not come in (or has to be where it was)
    lane = 1 - sstep((np.abs(x - 431) - 3.4) / 4.0) * np.where(z < -30, 1, 0) - np.where(z < -30, 0, 1)
    stay = np.zeros_like(x)
    for rect in ((353, 366, -50, -34), (377, 388, 38, 50), (393, 414, 38, 50)):
        stay = np.maximum(stay, 1 - sstep(np.maximum(rrect(x, z, *rect), 0) / 5))
    head = np.where(head < 0.4, head * (1 - stay) + 0.4 * stay, head)
    for gx, gz, gw, gd, _, _ in GULLIES:
        along = np.abs(z - gz) if abs(gx - 400) > abs(gz) else np.abs(x - gx)
        side = np.where(np.abs(x - gx) + np.abs(z - gz) < 24, 1.0, 0.0)
        head = head + side * gd * np.clip(1 - (along / gw) ** 1.6, 0, 1)
    m.ring = ring + head * (1 - lane)  # > 0 in the valley
    m.lane = lane
    # each stretch of the wall has its own benches and its own height
    a, b, e = n2(x, z, 15, 21), n2(x, z, 11, 23), n2(x, z, 19, 25)
    m.h1 = 7.6 + 2.2 * a + 2.0 * lane + 5 * lane
    m.b1 = np.clip(1.6 + 3.4 * b, 0.0, 4.5)
    m.h2 = m.h1 + 5.5 + 2.2 * n2(x, z, 9, 27)
    m.b2 = np.clip(2.2 + 3.6 * n2(x, z, 13, 29), 0.3, 5.0)
    top = 17.0 + 8.5 * e + 3.5 * n2(x, z, 6.5, 28)
    top = top - 6.0 * np.exp(-(((x - 420) / 16) ** 2)) * np.where(z > 20, 1, 0)  # low in the south-east: the sun comes over it
    top = top + 12.0 * sstep(1 - np.hypot(x - 345, z + 40) / 11) + 9.0 * sstep(1 - np.hypot(x - 446, z + 49) / 10)  # two towers
    m.top = np.clip(top, 11.5, 33.0)
    # talus at the feet, cones under the gullies, gentle rises between the routes
    free = sstep((flat - 0.4) / 3.2) * sstep((path - 1.6) / 3.0)
    foot = np.clip(m.ring, 0, None)
    apron = np.clip(1.5 + 1.6 * n2(x, z, 8, 41), 0.25, 3.0)
    talus = np.clip(apron - foot * 0.62, 0, None) * sstep(flat / 1.6 + 0.15 * (flat > 0))
    for gx, gz, _, _, th, reach in GULLIES:
        d = np.hypot(x - gx, z - gz) * (1 + 0.16 * n2(x, z, 2.6, 43))
        talus = np.maximum(talus, np.clip(th * (1 - d / reach), 0, None) * sstep((flat - 0.2) / 1.5))
    rise = free * (np.clip(0.55 + 1.15 * n2(x, z, 16, 45), 0, None) + 0.12 * n2(x, z, 3.7, 47))
    rise = rise * sstep((np.abs(x - 372) - 7.0) / 5) + 0.10 * sstep(flat / 2) * sstep((path - 1.2) / 1.5) * n2(x, z, 3.1, 49)
    m.talus = talus
    rise = np.clip(rise, -0.15, 2.0)
    level = sstep(np.maximum(rrect(x, z, 411.0, 426.0, CUT_Z - 3.0, CUT_Z + 3.0), 0) / 1.5)  # the ground along the cut is level
    rise, talus = rise * level, talus * level
    m.talus = talus
    for rect in (LEDGE, TERRACE, SHELF):  # soil has collected against the blocks
        d = np.maximum(rrect(x, z, *rect[:4]), 0)
        rise = rise + sstep(flat / 1.2) * np.clip(0.55 + 0.5 * n2(x, z, 4, 51) - d * 0.6, 0, None) * sstep((path - 1.4) / 1.5)
    m.g = np.maximum(rise + talus * 0.35, talus).astype(np.float32)
    # the banks have slumped in three places: the rim breaks off and hangs a metre lower
    m.slump = np.full_like(x, 9.0)
    for sx, sz, ln, dp in ((379.6, 1.5, 4.6, 1.7), (364.0, -6.5, 3.6, 1.6), (381.5, 21.0, 5.2, 1.9), (365.6, 27.0, 4.0, 1.5)):
        m.slump = np.minimum(m.slump, np.hypot((x - sx) / dp, (z - sz) / ln) * dp - dp + 0.5 * n2(x, z, 2.2, 53))
    # the raised blocks (2D distance; bulges only where nothing depends on the edge)
    def bulge(seed, amp, hold):
        k = np.ones_like(x)
        for h in hold:
            k = k * sstep(np.maximum(rrect(x, z, *h), 0) / 2.5)
        return amp * k * np.clip(0.45 + 1.1 * n2(x, z, 5.5, seed) + 0.5 * n2(x, z, 2.0, seed + 1), -0.25, 1.4)
    m.ledge = rrect(x, z, *LEDGE[:4], 1.2) - bulge(55, 1.9, [(427.5, 434.5, -31, -27), (408, 419, -20.6, -17.0)])
    m.terrace = rrect(x, z, *TERRACE[:4], 1.0) - bulge(57, 1.5, [(422, 436, 0, 40), (406, 415, 21.4, 25)])
    m.shelf = rrect(x, z, *SHELF[:4], 1.2) - np.minimum(bulge(59, 1.7, [(433.4, 433.6, 5, 34)]), np.where(x < 434.5, 0.15, 9))
    m.shelf = m.shelf + 3.4 * np.clip(n2(x * 0 + 3, z, 3.6, 69) + 0.2, 0, 1) * sstep((436.5 - x) / 2) * sstep((z - 6.5) / 2) * sstep((32.5 - z) / 2)
    m.mesa = rrect(x, z, *MESA[:4], 1.4) - bulge(63, 1.2, [(363.6, 366, -34, -20), (356.8, 361, -40, -34.2)])
    m.look = rrect(x, z, *LOOKOUT[:4], 1.0) - bulge(67, 1.4, [(388.2, 398, -30, -26), (378, 383.2, -34, -22)])
    m.steps = [rrect(x, z, a0 - 0.6, a1, b0 - 0.5 - 0.7 * _r2[i], b1 + 0.5 + 0.7 * _r2[i + 5], 0.9) - 0.9 * np.clip(n2(x, z, 2.1, 101 + i) + 0.2, -0.45, 1) * sstep((np.abs(z + 28) - 0.7) / 0.7)
               for i, (a0, a1, b0, b1, _) in enumerate(STEPS)]
    def swell(t, amp, seed, hold):  # the blocks' tops are level only where something stands
        k = np.minimum.reduce([sstep(np.maximum(rrect(x, z, *h), 0) / 1.6) for h in hold])
        return t + amp * k * (n2(x, z, 5.0, seed) + 0.25)
    m.ledge_t = swell(4.5, 0.75, 121, [(416, 443.8, -28.6, -17.2)])
    m.terrace_t = swell(2.5, 0.30, 123, [(412, 424.5, 13, 27), (408, 420, 20, 26)])
    m.shelf_t = swell(6.0, 1.3, 125, [(435.5, 441.5, 20, 31.5)])
    m.mesa_t = swell(4.5, 0.55, 127, [(357.6, 364, -32.3, -27.6)])
    m.look_t = swell(6.0, 0.3, 129, [(384.6, 389, -29.4, -26.6)])
    m.stone = np.full_like(x, 9.0)  # distance to the nearest fallen boulder on the valley floor
    for bx, by, bz, size in BOULDERS:
        if by is None:
            m.stone = np.minimum(m.stone, np.hypot(x - bx, z - bz) - size)
    for k, v in list(vars(m).items()):
        if isinstance(v, np.ndarray):
            setattr(m, k, v.astype(np.float32))
    return m


def at(a, x, z):
    return ndimage.map_coordinates(a, [(x - X0 + 1) / MAP, (z - Z0 + 1) / MAP], order=1, mode="nearest")


# ---- fallen boulders: x, z, size, seed (they sink into whatever is under them) ---------------
def boulder_list():  # noqa: C901
    r, out = np.random.default_rng(77), []
    for gx, gz, _, _, th, reach in GULLIES:  # on and below each cone
        inward = np.array([400 - gx, 0.0]) if abs(gx - 400) > abs(gz) else np.array([0.0, -gz])
        inward /= np.linalg.norm(inward)
        for _ in range(4):
            a, d = r.uniform(-0.9, 0.9), reach * r.uniform(0.55, 1.25)
            v = np.array([inward[0] * math.cos(a) - inward[1] * math.sin(a), inward[0] * math.sin(a) + inward[1] * math.cos(a)]) * d
            out.append((gx + v[0], gz + v[1], r.uniform(0.35, 1.05)))
    for x, z, s in ((405.5, -39.5, 1.7), (409.0, -40.8, 1.1), (377.6, -41.2, 1.5), (438.5, -12.4, 1.3), (440.6, 1.5, 1.6), (361.0, 40.0, 1.6),
                    (415.5, 41.0, 1.3), (439.8, 38.5, 1.9), (358.4, 5.0, 1.2), (383.5, -34.5, 1.2), (416.0, -31.5, 1.2), (421.0, -30.4, 0.8),
                    (414.5, -2.6, 0.9), (411.9, 29.6, 0.7), (357.8, 24.0, 1.1), (399.8, -17.4, 0.0)):
        out.append((x, z, s))
    keep = []
    for x, z, s in out:
        clear = min(float(np.maximum(rrect(np.array([x]), np.array([z]), *f), 0)[0]) for f in FLAT)
        road = min(float(seg(np.array([x]), np.array([z]), p[i], p[i + 1])[0]) for p in PATHS for i in range(len(p) - 1))
        if s > 0.3 and clear > s * 0.9 and road > s + 0.9:
            keep.append((x, None, z, s))
    for _ in range(46):  # the ravine's bed
        z = r.uniform(-50, 50)
        c, w = centre_line(np.array([z]))
        keep.append((float(c[0]) + r.uniform(-0.85, 0.85) * float(w[0]), -14.6, z, r.uniform(0.5, 1.9)))
    return keep


BOULDERS = boulder_list()


def bed_floor(x, z, rav):
    c, w = centre_line(z)
    off = np.minimum(np.abs(x - c - 1.3 * np.sin(z / 6.0)), 9.0)
    return -15.2 + 0.28 * np.clip(off - 1.6, 0, None) ** 1.35 + 0.35 * n2(x, z, 2.3, 83) + 2.2 * np.clip(n2(x, z, 7.0, 85), 0, 1) * sstep((off - 1.8) / 3)


def field(m, x, y, z, rough=True):
    x, y, z = (np.asarray(v, np.float32) for v in (x, y, z))
    amp_far = sstep((y - 3) / 8)
    n = rock(x, y, z) if rough else np.zeros_like(x)
    lane, rav = at(m.lane, x, z), at(m.rav, x, z)
    # open ground
    g = at(m.g, x, z)
    F = (y - g) * 0.85
    # the cliffs
    h1, h2, b1, b2, top = (at(a, x, z) for a in (m.h1, m.h2, m.b1, m.b2, m.top))
    set_back = 0.13 * np.clip(y, 0, None) + b1 * sstep((y - h1) / 1.1) * (1 - lane) + b2 * sstep((y - h2) / 1.4)
    amp = (0.75 + 1.25 * amp_far) * (1 - lane * (1 - sstep((y - 11) / 3)))
    cliff = smax(at(m.ring, x, z) + set_back - amp * n * sstep((y + 0.3) / 1.2 + 0.4), (y - top) * 0.8 + 0.4 * n * 0, 0.9)
    F = smin(F, cliff, 0.7)
    # the raised blocks: walls lean back a little, their feet stand in rubble
    for name, rect, a, k in (("ledge", LEDGE, 0.95, 0.40), ("terrace", TERRACE, 0.65, 0.35), ("shelf", SHELF, 0.95, 0.40),
                             ("mesa", MESA, 0.85, 0.40), ("look", LOOKOUT, 0.60, 0.32)):
        d, t = at(getattr(m, name), x, z), at(getattr(m, name + "_t"), x, z)
        lean = 0.12 * (t - y) + 0.16 * np.clip(1 - y / 1.1, 0, 1.3) ** 2 - 0.1
        hold = np.where((name == "ledge") & (np.abs(x - 431) < 4.5) & (z < -24), 0.25, 1.0)
        hold = np.where((name == "terrace") & (x > 422.8), 0.45, hold)
        hold = np.where((name == "shelf") & (x < 435.5) & (z > 5) & (z < 34), 0.80, hold)
        F = smin(F, smax(d - lean * hold - a * hold * (n - 0.25), y - t, k), 0.45)
    for d2, (_, _, _, _, t) in zip(m.steps, STEPS):
        d = at(d2, x, z)
        F = smin(F, smax(d - 0.14 * (t - y) - 0.42 * (n - 0.35), y - t, 0.24), 0.10)
    # earth ramps up to the ledge and the terrace
    for x0, x1, z0, z1, t in RAMPS:
        plane = np.clip((x - x0) / (x1 - x0), -0.25, 1) * t
        side = np.maximum(np.maximum(z0 - z, z - z1) - 0.15 - 0.9 * np.clip(noise(x / 2.6, 0 * y, z * 0 + z0, 88), 0, 1), 0)
        slope = plane - side * (0.72 + 0.45 * noise(x / 1.9, 0 * y, z / 1.9, 87)) - 0.05 * side ** 2 + 0.10 * noise(x / 0.9, 0 * y, z / 0.9, 89) * sstep(side / 0.6)
        slope = np.where(x > x1 + 0.4, -9, slope)
        F = np.minimum(F, (y - slope) * 0.8)
    # slumped banks
    s = at(m.slump, x, z)
    c, _ = centre_line(z)
    slip = -0.95 - 0.30 * np.clip(rav * -1.0, -1, 4)
    # the ravine: bites through everything, wider at some depths than others
    depth = np.clip(-y, 0, 20)
    calm = at(m.calm, x, z)
    up = np.clip(y, 0, None)
    wall = rav + 0.10 * depth - 0.55 * sstep(depth / 2.5) * sstep((9 - depth) / 5) * calm - 0.16 * up
    ar = (0.30 + 0.75 * sstep(depth / 1.6) + 0.8 * sstep(up / 4)) * np.maximum(calm, sstep((depth - 1.6) / 1.5))
    void = wall + ar * n * 1.15  # < 0: air
    F = smax(F, -void, 0.55 + 0 * y)
    F = smin(F, smax(s - 0.25 * n - 0.12 * np.clip(slip - y, 0, 9), y - slip, 0.4), 0.3)
    F = smin(F, y - bed_floor(x, z, rav), 1.1)
    # fallen boulders
    for i, (bx, by, bz, size) in enumerate(BOULDERS):
        near = np.flatnonzero((np.abs(x - bx) < size * 1.9) & (np.abs(z - bz) < size * 1.9) & (np.abs(y - (by if by else 0)) < size * 1.9 + 5))
        if len(near) == 0:
            continue
        base = by if by is not None else float(at(m.g, np.array([bx]), np.array([bz]))[0])
        r = np.random.default_rng(1000 + i)
        q = np.stack([x[near] - bx, y[near] - (base + size * 0.28), z[near] - bz])
        R = np.linalg.qr(r.normal(size=(3, 3)))[0]
        R = np.array([[1, 0, 0], [0, 1, 0], [0, 0, 1]]) * 0.55 + R * 0.45
        R = np.linalg.qr(R)[0]
        q = R @ q
        half = size * r.uniform(0.55, 1.0, 3)
        planes = [np.abs(q[k]) - half[k] for k in range(3)]
        d = smax(smax(planes[0], planes[1], size * 0.4), planes[2], size * 0.4)
        for _ in range(4):  # broken corners
            v = r.normal(size=3)
            v /= np.linalg.norm(v)
            d = smax(d, v @ q - size * r.uniform(0.62, 0.85), size * 0.18)
        d = d + 0.10 * size * noise(q[0] / size * 1.7 + i, q[1] / size * 1.7, q[2] / size * 1.7, 200)
        F[near] = smin(F[near], d, 0.18)
    # room for the freight lift's pit under the head-house (its floor boxes close the gap)
    F = np.maximum(F, -np.maximum(rrect(x, z, 398.0, 402.0, 33.5, 39.5), np.maximum(y - 1, -4.6 - y)))
    # the rail cut: rock and earth heaped over the tunnel's first metres (its west face is the portal's),
    # then the ramp's trench and the tunnel's own room. Everything stops short of the arc yard (z > 6).
    heap = np.interp(x, [424.25, 427.0, 431.0, 434.5], [2.55, 2.35, 1.05, -0.6]) - 0.9 * np.clip(np.abs(z - CUT_Z) - 2.3, 0, None)
    heap = heap + 0.30 * n2(x, z, 1.9, 131) + 0.22 * n * sstep((np.abs(z - CUT_Z) - 1.8) / 1.0)
    heap = np.minimum(heap, (6.0 - z) * 1.6 + 0.1)
    heap = np.where((x > 424.25) & (x < 436.0) & (heap > -0.4), heap, -9.0)
    F = np.where(heap > -8, smin(F, np.maximum((y - heap) * 0.8, 424.25 - x), 0.25), F)
    floor = rail(x)
    F = np.maximum(F, -np.maximum(rrect(x, z, 414.6, 424.5, CUT_Z - 1.95, CUT_Z + 1.95), floor - 0.6 - y))
    F = np.maximum(F, -np.maximum(rrect(x, z, 424.2, 456.0, CUT_Z - 2.0, CUT_Z + 2.0), np.maximum(floor - 0.75 - y, y - floor - 3.72)))
    # the arc yard's floor is loose slabs over a glowing bed (tools/gen_crust.py): the ground makes room for it
    F = np.maximum(F, -np.maximum(rrect(x, z, 424.15, 432.85, 6.1, 32.9), np.maximum(y - 0.03, -0.45 - y)))
    # beds for the bridge's two abutments (tools/blender/build_outdoor.py builds them)
    for x0, x1 in ((364.6, 367.4), (376.6, 379.2)):
        F = np.maximum(F, -np.maximum(rrect(x, z, x0, x1, BRIDGE_Z[0] + 0.35, BRIDGE_Z[1] - 0.35), -1.7 - y))
    return F


def sample_grid(m, vox):
    xs, ys, zs = np.arange(X0, X1, vox) + 0.037, np.arange(Y0, Y1, vox) + 0.171, np.arange(Z0, Z1, vox) + 0.053
    F = np.empty((len(xs), len(ys), len(zs)), np.float32)
    Y, Z = np.meshgrid(ys, zs, indexing="ij")
    for i in range(0, len(xs), 6):  # slabs: small arrays, and only the band near the surface is roughened
        block = np.stack([np.full(Y.shape, x) for x in xs[i:i + 6]])
        y, z = np.broadcast_to(Y, block.shape).ravel(), np.broadcast_to(Z, block.shape).ravel()
        x = block.ravel()
        f = field(m, x, y, z, rough=False)
        near = np.abs(f) < 3.6
        f[near] = field(m, x[near], y[near], z[near])
        F[i:i + 6] = f.reshape(block.shape)
    return F, (xs, ys, zs)


# ---- meshes ---------------------------------------------------------------------------------
DECIMATE = """
import bpy, sys, numpy as np
a = sys.argv[sys.argv.index("--") + 1:]
d = np.load(a[0])
v, f = d["v"], d["f"]
me = bpy.data.meshes.new("t")
me.vertices.add(len(v)); me.vertices.foreach_set("co", v.astype(np.float32).ravel())
me.loops.add(len(f) * 3); me.loops.foreach_set("vertex_index", f.astype(np.int32).ravel())
me.polygons.add(len(f)); me.polygons.foreach_set("loop_start", np.arange(0, len(f) * 3, 3, dtype=np.int32))
me.update(); me.validate()
o = bpy.data.objects.new("t", me); bpy.context.collection.objects.link(o)
md = o.modifiers.new("d", "DECIMATE"); md.ratio = float(a[2]) / len(f);
e = o.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
e.calc_loop_triangles()
V = np.empty(len(e.vertices) * 3, np.float32); e.vertices.foreach_get("co", V)
T = np.empty(len(e.loop_triangles) * 3, np.int32); e.loop_triangles.foreach_get("vertices", T)
np.savez(a[1], v=V.reshape(-1, 3), f=T.reshape(-1, 3))
"""


def decimate(v, f, target):  # Blender's edge collapse
    with tempfile.TemporaryDirectory(dir=os.environ.get("FORGE_TMP")) as t:
        a, b, s = (os.path.join(t, n) for n in ("in.npz", "out.npz", "dec.py"))
        np.savez(a, v=v, f=f)
        open(s, "w").write(DECIMATE)
        r = subprocess.run([BLENDER, "-b", "--factory-startup", "-P", s, "--", a, b, str(target)], capture_output=True, text=True)
        if not os.path.exists(b):
            raise SystemExit("blender failed:\n" + r.stdout[-2000:] + r.stderr[-2000:])
        with np.load(b) as d:
            return d["v"].astype(np.float64), d["f"].astype(np.int64)


def face_normals(v, f):
    n = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    a = np.linalg.norm(n, axis=1)
    return n / np.maximum(a, 1e-12)[:, None], a / 2


def split_edges(v, f, tag, marked):
    """Conforming split of the edges in `marked` (a boolean per triangle side i: v[i]-v[i+1])."""
    e = np.sort(np.stack([f, np.roll(f, -1, 1)], -1).reshape(-1, 2), 1)
    key = e[:, 0] * (len(v) + 1) + e[:, 1]
    uniq, inv = np.unique(key, return_inverse=True)
    hot = np.zeros(len(uniq), bool)
    np.logical_or.at(hot, inv, marked.ravel())
    ids = np.full(len(uniq), -1)
    first = np.full(len(uniq), -1)
    first[inv] = np.arange(len(key))
    ids[hot] = len(v) + np.arange(hot.sum())
    mids = v[e[first[hot], 0]], v[e[first[hot], 1]]
    return mids, ids[inv].reshape(-1, 3), hot.sum()


def retriangulate(f, tag, mid):
    out, tags = [], []
    k = (mid >= 0).sum(1)
    out.append(f[k == 0])
    tags.append(tag[k == 0])
    for turn in range(3):
        g, h = np.roll(f, -turn, 1), np.roll(mid, -turn, 1)
        one = (k == 1) & (h[:, 0] >= 0)
        a, b, c, p = g[one, 0], g[one, 1], g[one, 2], h[one, 0]
        out += [np.stack([a, p, c], 1), np.stack([p, b, c], 1)]
        tags += [tag[one]] * 2
        two = (k == 2) & (h[:, 0] >= 0) & (h[:, 1] >= 0)
        a, b, c, p, q = g[two, 0], g[two, 1], g[two, 2], h[two, 0], h[two, 1]
        out += [np.stack([p, b, q], 1), np.stack([a, p, q], 1), np.stack([a, q, c], 1)]
        tags += [tag[two]] * 3
    al = k == 3
    a, b, c, p, q, s = f[al, 0], f[al, 1], f[al, 2], mid[al, 0], mid[al, 1], mid[al, 2]
    out += [np.stack(t, 1) for t in ((a, p, s), (p, b, q), (s, q, c), (p, q, s))]
    tags += [tag[al]] * 4
    return np.concatenate(out), np.concatenate(tags)


def cut(v, f, tag, value, only=None):
    """Cuts triangles along value = 0 and returns which side each triangle is on."""
    side = value > 0
    s = side[f]
    crossing = s != np.roll(s, -1, 1)
    if only is not None:
        crossing &= only[:, None]
    e = np.stack([f, np.roll(f, -1, 1)], -1).reshape(-1, 2)
    e = np.sort(e, 1)
    key = e[:, 0] * (len(v) + 1) + e[:, 1]
    uniq, first, inv = np.unique(key, return_index=True, return_inverse=True)
    hot = np.zeros(len(uniq), bool)
    np.logical_or.at(hot, inv, crossing.ravel())
    a, b = e[first[hot], 0], e[first[hot], 1]
    t = np.clip(value[a] / (value[a] - value[b] + 1e-12), 0.04, 0.96)[:, None]
    ids = np.full(len(uniq), -1)
    ids[hot] = len(v) + np.arange(hot.sum())
    v2 = np.concatenate([v, v[a] + (v[b] - v[a]) * t])
    val2 = np.concatenate([value, np.zeros(len(a))])
    f2, tag2 = retriangulate(f, tag, ids[inv].reshape(-1, 3))
    return v2, f2, tag2, val2[f2].sum(1) > 0


MATS = ["turf", "dry", "soil", "scree", "rock", "rock_deep", "rock_wet", "water"]
TINTS = {"grass_a": (0.33, 0.46, 0.22), "grass_dry": (0.42, 0.48, 0.26), "dirt": (0.55, 0.45, 0.33), "scree": (0.5, 0.46, 0.4), "rock_mid": (0.47, 0.42, 0.37),
         "rock_deep": (0.30, 0.27, 0.25), "rock_wet": (0.13, 0.12, 0.11), "srf_stream": (0.03, 0.06, 0.06)}
SLOT = dict(zip(MATS, TINTS))  # the names in assets/materials/materials.ini


def masks(m, v, up):
    """Signed values in about metres, per vertex: > 0 is turf, bare earth, rubble, dry grass, deep rock, wet rock."""
    x, y, z = v[:, 0].astype(np.float32), v[:, 1].astype(np.float32), v[:, 2].astype(np.float32)
    rav, path, g = at(m.rav, x, z), at(m.path, x, z), at(m.g, x, z)
    blob, fine = n2(x, z, 4.6, 301, 2), n2(x, z, 1.5, 303, 2)
    width = 1.25 + 0.35 * n2(x, z, 3.0, 305)
    road = path - width
    camp = np.hypot(x - 393, z - 15) - 3.0 - 0.6 * fine
    slope = (up - 0.80) * 5.0  # turf holds to about 36 degrees
    bank = -rav  # metres into the ravine; the rim's turf hangs over a little
    in_rav = (rav < 0.9) & (y < 0.6) & (np.abs(z) < 47)
    rim = np.where(in_rav, 0.22 + 0.30 * fine + (y - g) * 2.2, 9.0)
    slumped = in_rav & (y > -3.2) & (y < -0.6)
    rim = np.where(slumped, 0.5 + 0.9 * fine, rim)
    ground = np.minimum.reduce([slope + 0.35 * fine, np.where(y < 0.9, road, 9), np.where(y < 0.9, camp, 9), rim, 2.4 + 2.6 * blob + 0.9 * fine])
    # block tops: islands of turf, thinner toward the edges people use
    tops = np.full(len(x), -9.0, np.float32)
    on_top = np.zeros(len(x), bool)
    for d2, t, bare in ((m.ledge, 4.5, 0.10), (m.terrace, 2.5, 0.55), (m.shelf, 6.0, 0.0), (m.mesa, 4.5, 0.15), (m.look, 6.0, 0.6)):
        inside = (at(d2, x, z) < 0.6) & (y > t - 0.9)  # (tops swell by up to 1.3 m)
        on_top |= inside
        tops = np.where(inside, np.minimum(1.5 * (blob + 0.25 - bare) + 0.5 * fine, slope), tops)
    steps = (at(m.steps[0], x, z) < 0.4) | (np.minimum.reduce([at(s, x, z) for s in m.steps]) < 0.5)
    ground = np.where(steps & (y > 0.25), np.minimum((up - 0.9) * 8, 1.3 * blob - 0.35 + 0.6 * fine), ground)
    ramp = np.zeros(len(x), bool)
    for x0, x1, z0, z1, t in RAMPS:
        r = rrect(x, z, x0 - 0.8, x1 + 0.5, z0, z1)
        mid = np.abs(z - (z0 + z1) / 2 - 0.35 * noise(x / 2.2, x * 0, x * 0, 311)) - 0.62 - 0.30 * fine  # a track worn into it
        mid = np.where((x > x0 - 1.5) & (x < x1 + 1.2) & (r < 3), mid, 9)
        ground = np.minimum(ground, mid)
        tops = np.minimum(tops, mid)
        ramp |= r < 0.6
    turf = np.where(on_top, tops, ground)
    turf = np.where((rav < -0.6) & (y < -3.2), -3.0, turf)
    rubble = (at(m.talus, x, z) - 0.55 - 0.5 * fine) * 1.6
    rubble = np.where((y < g + 0.5) & (y > -0.6), rubble, -3.0)
    turf = np.minimum(turf, np.where(rubble > -2, -rubble * 0.9 + 0.5 * blob, 9))
    turf = np.where((at(m.stone, x, z) < 0.35) & (y > g + 0.14), -1.0, turf)
    # earth: under every turf edge, and the topmost half metre of each cut
    lid = np.where(on_top, 9.0, g)
    crust = np.where((y > lid - 0.95 - 0.5 * fine) & (y < 3.5) & (rav < 1.2) & (np.abs(z) < 47), 0.55 + 0.5 * fine + (y - lid) * 0.9, -3.0)
    soil = np.maximum((up - 0.74 + 0.05 * fine) * 5.0, crust)
    soil = np.where(on_top & ~ramp, np.minimum(np.maximum(1.4 * (n2(x, z, 3.3, 307) - 0.12), turf + 0.35 + 0.3 * fine), (up - 0.52) * 5 + 0.3 * fine), soil)
    soil = np.where(steps & (y > 0.25), np.minimum(np.minimum(soil, 0.9 * fine - 0.1), (up - 0.88) * 8), soil)
    soil = np.where((rav < 0) & (y < -3.0), -3.0, soil)
    soil = np.where((at(m.stone, x, z) < 0.35) & (y > g + 0.22), -1.0, soil)
    soil = np.where((at(m.ring, x, z) < 0.6) & (y > g + 0.5) & ~on_top, np.minimum(soil, turf + 0.25 + 0.3 * fine), soil)  # on a cliff only round its turf
    dry = np.where(n2(x, z, 9.0, 309) * 2.2 - 0.85 + 0.5 * fine > 0, 1.0, -1.0) * np.abs(n2(x, z, 9.0, 309) * 2.2 - 0.85 + 0.5 * fine)
    b = bed_coord(x, y, z)
    in_deep = rav < 1.5
    deep = np.where(in_deep, -5.2 - b + 0.5 * fine, -3.0)
    wet = np.where(in_deep, -11.6 - y + 1.2 * blob + 0.6 * fine, -3.0)
    return turf, soil, rubble, dry, deep, wet


def corner_normals(v, f, sharp=42.0):
    fn, area = face_normals(v, f)
    e = [v[np.roll(f, -1, 1)[:, i]] - v[f[:, i]] for i in range(3)]
    ln = [np.maximum(np.linalg.norm(q, axis=1), 1e-9) for q in e]
    ang = np.stack([np.arccos(np.clip(-(e[i] * e[i - 1]).sum(1) / ln[i] / ln[i - 1], -1, 1)) for i in range(3)], 1)
    order = np.argsort(f.ravel(), kind="stable")
    owner, tri, corner = f.ravel()[order], order // 3, order % 3
    start = np.searchsorted(owner, np.arange(len(v) + 1))
    out, limit = np.empty((len(f), 3, 3)), math.cos(math.radians(sharp))
    for i in range(len(v)):  # each corner averages the faces that turn less than `sharp` from its own
        t, c = tri[start[i]:start[i + 1]], corner[start[i]:start[i + 1]]
        if len(t) == 0:
            continue
        N, w = fn[t], ang[t, c]
        near = (N @ N.T) > limit
        s = (near * w[None]) @ N
        out[t, c] = s / np.maximum(np.linalg.norm(s, axis=1, keepdims=True), 1e-9)
    return out


def write_glb(path, name, v, f, nrm, tag):
    blob, views, accs, prims, mats = bytearray(), [], [], [], []

    def add(a, comp, kind, target, bounds=False):
        while len(blob) % 4:
            blob.append(0)
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": a.nbytes, "target": target})
        blob.extend(a.tobytes())
        accs.append({"bufferView": len(views) - 1, "componentType": comp, "count": len(a), "type": kind})
        if bounds:
            accs[-1]["min"], accs[-1]["max"] = a.min(0).tolist(), a.max(0).tolist()
        return len(accs) - 1
    for k, slot in enumerate(MATS):
        t = np.flatnonzero(tag == k)
        if len(t) == 0:
            continue
        p = v[f[t]].reshape(-1, 3) - [OX, 0, 0]
        n = nrm[t].reshape(-1, 3)
        rows = np.concatenate([p, np.round(n, 3)], 1).astype(np.float32)
        u, inv = np.unique(rows, axis=0, return_inverse=True)
        pos, nor = np.ascontiguousarray(u[:, :3]), np.ascontiguousarray(u[:, 3:])
        uv = np.ascontiguousarray(np.stack([(pos[:, 0] + pos[:, 2]) * 0.25, pos[:, 1] * 0.25], 1))
        idx = inv.ravel().astype(np.uint32 if len(u) > 65535 else np.uint16)
        prims.append({"mode": 4, "material": len(mats), "attributes": {"POSITION": add(pos, 5126, "VEC3", 34962, True), "NORMAL": add(nor, 5126, "VEC3", 34962),
                      "TEXCOORD_0": add(uv, 5126, "VEC2", 34962)}, "indices": add(idx, 5125 if len(u) > 65535 else 5123, "SCALAR", 34963)})
        mats.append({"name": SLOT[slot], "pbrMetallicRoughness": {"baseColorFactor": [*TINTS[SLOT[slot]], 1.0], "metallicFactor": 0.0, "roughnessFactor": 1.0}})
    while len(blob) % 4:
        blob.append(0)
    g = {"asset": {"version": "2.0", "generator": "forge tools/gen_terrain.py"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"name": name, "mesh": 0}],
         "meshes": [{"name": name, "primitives": prims}], "materials": mats, "accessors": accs, "bufferViews": views, "buffers": [{"byteLength": len(blob)}]}
    js = json.dumps(g, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    with open(path, "wb") as o:
        o.write(struct.pack("<III", 0x46546C67, 2, 28 + len(js) + len(blob)) + struct.pack("<II", len(js), 0x4E4F534A) + js
                + struct.pack("<II", len(blob), 0x004E4942) + bytes(blob))
    print(f"  {name:22s} {len(f):6d} triangles, {len(prims)} materials, {(28 + len(js) + len(blob)) // 1024:5d} KB")


# ---- the contract with the scripts ------------------------------------------------------------
class Drop:
    """First triangle under a point, by vertical rays over a grid of buckets."""
    def __init__(self, v, f):
        self.t, self.cells = v[f], {}
        lo, hi = np.floor(self.t.min(1)).astype(int), np.floor(self.t.max(1)).astype(int)
        for i in range(len(f)):
            for a in range(lo[i, 0], hi[i, 0] + 1):
                for b in range(lo[i, 2], hi[i, 2] + 1):
                    self.cells.setdefault((a, b), []).append(i)

    def all(self, x, z):
        out = []
        for i in self.cells.get((math.floor(x), math.floor(z)), ()):
            a, b, c = self.t[i]
            det = (b[2] - c[2]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[2] - c[2])
            if abs(det) < 1e-9:
                continue
            u = ((b[2] - c[2]) * (x - c[0]) + (c[0] - b[0]) * (z - c[2])) / det
            w = ((c[2] - a[2]) * (x - c[0]) + (a[0] - c[0]) * (z - c[2])) / det
            if min(u, w, 1 - u - w) > -1e-6:
                out.append((u * a[1] + w * b[1] + (1 - u - w) * c[1], i))
        return sorted(out, reverse=True)


def check(m, v, f, F, axes, vox):
    bad = []
    drop = Drop(v, f)
    for x, z, y, tol in CONTRACT:
        if y is None:
            continue
        hit = drop.all(x + 0.013, z + 0.017)
        h = hit[0][0] if hit else -99
        if abs(h - y) > tol:
            bad.append(f"height at ({x}, {z}) is {h:.3f}, wanted {y}")
    xs, ys, zs = axes
    for x0, x1, y0, y1, z0, z1 in AIR:
        s = F[np.ix_((xs > x0) & (xs < x1), (ys > y0) & (ys < y1), (zs > z0) & (zs < z1))]
        if (s < 0).any():
            i = np.argwhere(s < 0)[0]
            bad.append(f"rock in the air box {(x0, x1, y0, y1, z0, z1)}: {(s < 0).mean() * 100:.1f} %, e.g. "
                       f"({xs[xs > x0][i[0]]:.1f}, {ys[ys > y0][i[1]]:.1f}, {zs[zs > z0][i[2]]:.1f})")
    # the gap between the banks, and who can walk where: standable cells, joined by steps, falls and jumps
    k = np.searchsorted(ys, -0.6)
    gap = [(np.max(np.diff(np.flatnonzero(np.concatenate([[True], F[(xs > 358) & (xs < 388), k, j] < 0, [True]])))) * vox) for j in range(len(zs)) if abs(zs[j]) < 43]
    print(f"  the ravine is {min(gap):.1f} to {max(gap):.1f} m across, half a metre below the rim")
    if min(gap) < 9.4:
        bad.append(f"the ravine narrows to {min(gap):.1f} m: a sprinting jump carries 7.9 m")
    air = F > 0
    head = air.copy()
    for d in range(1, int(1.7 / vox) + 1):  # 1.8 m of headroom
        head[:, :-d] &= air[:, d:]
    stand = np.zeros_like(air)
    stand[:, 1:] = head[:, 1:] & ~air[:, :-1]
    gx, gy, gz = np.gradient(ndimage.gaussian_filter(F, 0.7), vox)
    up = gy / np.maximum(np.sqrt(gx * gx + gy * gy + gz * gz), 1e-6)
    walk = stand & (up > 0.60)  # 50 degrees is the character's limit (0.64); a little slack
    n = int(round(1.55 / vox))  # a jump
    level = [np.flatnonzero(walk[i, :, j]) for i in range(len(xs)) for j in range(len(zs))]
    ncol, seen, stack = len(zs), {}, []
    si, sj = np.searchsorted(xs, 400.0), np.searchsorted(zs, 25.0)
    stack = [(si, sj, int(level[si * ncol + sj][-1]))]
    seen = set(stack)
    while stack:
        i, j, y = stack.pop()
        for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, 1), (1, -1), (-1, -1)):
            p, q = i + a, j + b
            if 0 <= p < len(xs) and 0 <= q < ncol:
                for h in level[p * ncol + q]:
                    if h - y <= n and (p, q, int(h)) not in seen and ys[h] > -1.6:
                        seen.add((p, q, int(h)))
                        stack.append((p, q, int(h)))
    S = np.array(list(seen))
    P = np.stack([xs[S[:, 0]], ys[S[:, 2]], zs[S[:, 1]]], 1)
    near = lambda x, z, y: bool(((np.abs(P[:, 0] - x) < 1) & (np.abs(P[:, 2] - z) < 1) & (np.abs(P[:, 1] - y) < 0.8)).any())
    for what, x, z, y in (("the ravine's edge", 379, -22, 0), ("the lookout", 386, -28, 6), ("the ledge", 431, -26, 4.5), ("the terrace", 417, 18, 2.5), ("the head-house", 400, 31, 0)):
        if not near(x, z, y):
            bad.append(f"no way on foot to {what}")
    for what, x, z, y in (("the far bank", 360, -36, 0), ("the far bank's south", 360, 10, 0), ("the mesa", 359.8, -30.2, 4.5), ("the ore shelf", 438, 25, 6)):
        if near(x, z, y):
            bad.append(f"{what} can be reached on foot")
    high = P[(P[:, 1] > 6.9)]
    if len(high):
        bad.append(f"a climb out: {len(high)} cells, e.g. {np.round(high[0], 1)} .. {np.round(high[np.argmax(high[:, 1])], 1)}")
    print(f"  {len(P)} cells within reach on foot, the highest at {P[:, 1].max():.1f} m")
    for b in bad:
        print("  BROKEN:", b)
    return not bad


def limit(x, z):  # how high one is meant to get, place by place (gen_rim.py)
    L = np.full_like(x, 4.0)
    box = lambda r, grow: (x > r[0] - grow) & (x < r[1] + grow) & (z > r[2] - grow) & (z < r[3] + grow)
    for r, up in ((LEDGE, 5.9), (TERRACE, 3.9), (SHELF, 7.8), (MESA, 5.6), (LOOKOUT, 7.0)):
        L = np.where(box(r, 1.6), np.maximum(L, up), L)
    return np.where(box((388.0, 397.0, -31.0, -25.0), 0.5), np.maximum(L, 6.4), L)


def rim(F, axes, vox):
    import gen_rim
    xs, ys, zs = axes
    X, Z = np.meshgrid(xs.astype(np.float32), zs.astype(np.float32), indexing="ij")
    B = F.copy()
    B[np.ix_((xs > 395.6) & (xs < 404.4), ys < 5.0, (zs > 31.6) & (zs < 41.4))] = -1  # the head-house
    seeds = ((400, 25), (382, -22), (360, -20), (431, -26), (417, 18), (438, 25), (359.8, -30.2))
    # nothing before the bell (things are thrown at it), nor where the ravine goes on through the wall: one falls in there
    out = lambda x, y, z: 425 < x < 437 and z < -40 or y < -0.8 or 361 < x < 385 and abs(z) > 47
    gen_rim.rim(F, B, axes, vox, limit(X, Z), np.full_like(X, -0.75), seeds, seeds, skip=out,
                path=os.path.join(ROOT, "assets", "scripts", "surface_rim.lua"), var="SURFACE_RIM", by="tools/gen_terrain.py", what="valley")


PIECES = ["srf_terr_ramps", "srf_terr_ravine", "srf_terr_ground", "srf_terr_outcrops", "srf_terr_cliffs", "srf_terr_cliffs_e", "srf_terr_cliffs_s", "srf_terr_cliffs_w"]


def main():
    vox = float(sys.argv[sys.argv.index("--vox") + 1]) if "--vox" in sys.argv else 0.5
    target = int(sys.argv[sys.argv.index("--tris") + 1]) if "--tris" in sys.argv else 80000
    from skimage import measure
    m = build_maps()
    F, axes = sample_grid(m, vox)
    print("grid", F.shape)
    if "--rim" in sys.argv:  # only the colliders round it
        return rim(F, axes, vox)
    v, f, _, _ = measure.marching_cubes(F, 0.0, spacing=(vox,) * 3, gradient_direction="ascent")
    v = v.astype(np.float64) + [axes[0][0], axes[1][0], axes[2][0]]
    f = f.astype(np.int64)
    # only what hangs together with the valley: no floating crumbs, no caves inside the rock
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    n, lab = connected_components(coo_matrix((np.ones(len(f) * 2), (np.r_[f[:, 0], f[:, 1]], np.r_[f[:, 1], f[:, 2]])), shape=(len(v),) * 2), directed=False)
    f = f[lab[f[:, 0]] == np.bincount(lab).argmax()]
    ring = at(m.ring, v[:, 0].astype(np.float32), v[:, 2].astype(np.float32))
    top = at(m.top, v[:, 0].astype(np.float32), v[:, 2].astype(np.float32))
    c = ring[f].max(1)
    f = f[(c > -15.5) | (v[f][:, :, 1].min(1) < 6)]  # the plateau behind the rim is never seen
    used = np.unique(f)
    remap = np.full(len(v), -1)
    remap[used] = np.arange(len(used))
    v, f, ring = v[used], remap[f], ring[used]
    if face_normals(v, f)[0][:, 1].sum() < 0:
        f = f[:, ::-1]
    print("marching cubes:", len(f), "triangles")
    v, f = decimate(v, f, target)
    thin = len(f)
    # finer triangles where a border between materials will run, then cut along it
    S = ndimage.gaussian_filter(F, 0.9)
    grad = [ndimage.sobel(S, axis=a) for a in range(3)]
    lo = np.array([a[0] for a in axes])

    def upness(p):
        q = ((p - lo) / vox).T
        g = np.stack([ndimage.map_coordinates(a, q, order=1, mode="nearest") for a in grad])
        return g[1] / np.maximum(np.linalg.norm(g, axis=0), 1e-6)
    tag = np.zeros(len(f), int)
    for limit in (9.0, 4.5, 2.6, 2.0):  # the level floor came out of the reduction in very large pieces
        ln = np.linalg.norm(v[np.roll(f, -1, 1)] - v[f], axis=2)
        floor = (face_normals(v, f)[0][:, 1] > 0.75) & (v[f][:, :, 1].mean(1) > -3) & (v[f][:, :, 1].mean(1) < 7)
        (p, q), ids, k = split_edges(v, f, tag, (ln > limit) & floor[:, None])
        v = np.concatenate([v, (p + q) / 2])
        f, tag = retriangulate(f, tag, ids)
    for limit in (3.0, 1.7, 1.15):
        val = np.stack(masks(m, v, upness(v))[:3], 1)
        s = val > 0
        t = s[f]
        mixed = ((t.any(1) & ~t.all(1)).any(1)) & (v[f][:, :, 1].min(1) < 7)
        ln = np.linalg.norm(v[np.roll(f, -1, 1)] - v[f], axis=2)
        (p, q), ids, k = split_edges(v, f, tag, (ln > limit) & mixed[:, None])
        v = np.concatenate([v, (p + q) / 2])
        f, tag = retriangulate(f, tag, ids)
    kind = np.full(len(f), MATS.index("rock"))
    vals = lambda: masks(m, v, upness(v))
    v, f, kind, on = cut(v, f, kind, vals()[1])
    kind[on] = MATS.index("soil")
    v, f, kind, on = cut(v, f, kind, vals()[2])
    kind[on & (kind != MATS.index("rock"))] = MATS.index("scree")
    v, f, kind, on = cut(v, f, kind, vals()[0])
    kind[on] = MATS.index("turf")
    v, f, kind, on = cut(v, f, kind, vals()[3], kind == MATS.index("turf"))
    kind[on & (kind == MATS.index("turf"))] = MATS.index("dry")
    for which, name in ((4, "rock_deep"), (5, "rock_wet")):
        v, f, kind, on = cut(v, f, kind, vals()[which], (v[f][:, :, 1].min(1) < -3) & (kind >= MATS.index("rock")))
        kind[on & (kind >= MATS.index("rock"))] = MATS.index(name)
    fn, area = face_normals(v, f)
    ok = area > 1e-5
    f, kind, fn = f[ok], kind[ok], fn[ok]
    print("after the cuts:", len(f), "from", thin, {a: int((kind == i).sum()) for i, a in enumerate(MATS)})
    good = check(m, v, f, F, axes, vox)
    rim(F, axes, vox)
    nrm = corner_normals(v, f)
    # pieces: small enough to be culled, and the ramps grip better than the rest
    q = v[f].mean(1)
    rav, rg = at(m.rav, q[:, 0].astype(np.float32), q[:, 2].astype(np.float32)), at(m.ring, q[:, 0].astype(np.float32), q[:, 2].astype(np.float32))
    piece = np.full(len(f), PIECES.index("srf_terr_ground"))
    block = np.minimum.reduce([at(a, q[:, 0].astype(np.float32), q[:, 2].astype(np.float32)) for a in (m.ledge, m.terrace, m.shelf, m.mesa, m.look, *m.steps)])
    piece[(block < 1.2) & (q[:, 1] > 0.25)] = PIECES.index("srf_terr_outcrops")
    cliff = (rg < 1.0) & ((block > 0.5) | (q[:, 1] > 6.6)) & ((q[:, 1] > 1.2) | (rg < -0.8))
    sector = np.where(np.abs(q[:, 0] - 400) > np.abs(q[:, 2]), np.where(q[:, 0] > 400, 1, 3), np.where(q[:, 2] > 0, 2, 0))
    piece[cliff] = PIECES.index("srf_terr_cliffs") + sector[cliff]
    piece[(rav < 0.8) & (q[:, 1] < -0.35)] = PIECES.index("srf_terr_ravine")
    for x0, x1, z0, z1, t in RAMPS:
        on = (q[:, 0] > x0 - 0.5) & (q[:, 0] < x1 + 0.2) & (q[:, 2] > z0 - 1) & (q[:, 2] < z1 + 1) & (fn[:, 1] > 0.6) & (q[:, 1] < t + 0.1)
        piece[on] = PIECES.index("srf_terr_ramps")
    out = os.environ.get("FORGE_TERRAIN_OUT", MODELS)
    os.makedirs(out, exist_ok=True)
    for i, name in enumerate(PIECES):
        t = piece == i
        write_glb(os.path.join(out, name + ".glb"), name, v, f[t], nrm[t], kind[t])
    # the stream: a level strip that the ravine's bed and boulders rise through
    sz = np.arange(-58, 58.1, 1.0)
    c, w = centre_line(sz)
    sv = np.concatenate([np.stack([c + 1.3 * np.sin(sz / 6.0) + side * 3.4, np.full(len(sz), -14.98), sz], 1) for side in (-1, 1)])
    i = np.arange(len(sz) - 1)
    sf = np.concatenate([np.stack([i, i + 1, i + len(sz)], 1), np.stack([i + 1, i + 1 + len(sz), i + len(sz)], 1)])
    write_glb(os.path.join(out, "srf_stream.glb"), "srf_stream", sv, sf, np.tile([0.0, 1.0, 0.0], (len(sf), 3, 1)), np.full(len(sf), MATS.index("water")))
    print("CHECKS OK" if good else "CHECKS FAILED")
    sys.exit(0 if good else 1)


if __name__ == "__main__":
    main()
