"""tools/gen_wood.py: the Hollow Wood's ground and what grows on it (ADR-047). Plain Python with numpy and Pillow.

Writes assets/worlds/wood/height.png (16-bit), cover.png (shares of forest floor, moss, path in R G B, wetness in A),
scatter.bin (world::Scatter's copies) and assets/scripts/wood_data.lua (places, paths, species order for wood.lua).
640 x 640 m, one sample a metre. World x = CORNER_X + u, z = CORNER_Z + v; north is -z, up the ridge.
Everything comes from the seeds below, so the wood is the same for everybody and tests can rely on it.

    python tools/gen_wood.py [--preview out.png]
"""
import math
import os
import struct
import sys

import numpy as np
from PIL import Image

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
OUT = os.path.join(ROOT, "assets", "worlds", "wood")
CX, CZ = 2000.0, -320.0
N = 641
LOW, HIGH = -20.0, 100.0
rng = np.random.default_rng(20261224)

V, U = np.mgrid[0:N, 0:N].astype(np.float64)


# ---- noise -------------------------------------------------------------------------------------
def value_noise(u, v, cell, seed):
    gx, gz = u / cell, v / cell
    ix, iz = np.floor(gx).astype(np.int64), np.floor(gz).astype(np.int64)
    fx, fz = gx - ix, gz - iz
    fx, fz = fx * fx * fx * (fx * (fx * 6 - 15) + 10), fz * fz * fz * (fz * (fz * 6 - 15) + 10)

    def h(a, b):
        n = (a * 374761393 + b * 668265263 + seed * 974711) & 0xFFFFFFFF
        n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
        return ((n ^ (n >> 16)) & 0xFFFF) / 32767.5 - 1.0
    a = h(ix, iz) * (1 - fx) + h(ix + 1, iz) * fx
    b = h(ix, iz + 1) * (1 - fx) + h(ix + 1, iz + 1) * fx
    return a * (1 - fz) + b * fz


def fbm(u, v, cell, seed, octaves=4, gain=0.5):
    s, a, t = 0.0, 1.0, 0.0
    for o in range(octaves):
        s = s + a * value_noise(u + 17.3 * o, v - 9.1 * o, cell / 2 ** o, seed + o)
        t += a
        a *= gain
    return s / t


def smooth(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


# ---- places (local metres) ------------------------------------------------------------------------
P = {  # name: (u, v, flat radius, soft edge)
    "station": (322, 508, 20, 22), "mill": (142, 338, 26, 22), "hollow": (312, 306, 15, 20), "nursery": (500, 330, 32, 20),
    "gate": (322, 172, 11, 34), "yard": (324, 132, 24, 16), "mast": (330, 92, 9, 12), "lookout": (222, 430, 7, 12),
    "boot": (372, 432, 3, 6), "till": (118, 366, 9, 10), "cabin_lake": (250, 560, 6, 10), "cabin_wood": (268, 262, 7, 10), "moth": (532, 306, 7, 10),
}
LAMPS = {"mill": (160, 312), "hollow": (312, 298), "nursery": (506, 292)}


def curve(points, step=3.0):  # Catmull-Rom through the points, evenly walked
    pts = [np.array(p, float) for p in points]
    pts = [2 * pts[0] - pts[1]] + pts + [2 * pts[-1] - pts[-2]]
    out = []
    for i in range(1, len(pts) - 2):
        a, b, c, d = pts[i - 1:i + 3]
        n = max(int(np.linalg.norm(c - b) / step), 2)
        for k in range(n):
            t = k / n
            out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    out.append(pts[-2])
    return np.array(out)


PATHS = {
    "s_fork": [(322, 500), (318, 474), (326, 450), (330, 432)],
    "fork_hollow": [(330, 432), (316, 408), (322, 380), (306, 352), (311, 320)],
    # the lamps' loop: from the fork round and back to it, some 150 m
    "loop": [(330, 432), (350, 424), (372, 430), (390, 414), (386, 390), (362, 380), (342, 394), (332, 414), (330, 432)],
    "s_mill": [(318, 474), (280, 462), (246, 440), (216, 418), (184, 392), (160, 360), (146, 344)],
    "s_nursery": [(326, 488), (366, 480), (410, 456), (444, 420), (468, 384), (486, 350)],
    "mill_hollow": [(152, 330), (190, 322), (226, 336), (262, 318), (298, 312)],
    "hollow_nursery": [(326, 306), (362, 296), (398, 312), (436, 306), (470, 322)],
    "mill_gate": [(150, 322), (164, 288), (196, 254), (238, 226), (282, 198), (314, 180)],
    "nursery_gate": [(492, 312), (474, 276), (436, 244), (398, 220), (358, 194), (330, 180)],
    "hollow_gate": [(312, 294), (322, 262), (308, 234), (320, 204), (322, 184)],
    "gate_mast": [(322, 176), (324, 150), (326, 120), (330, 98)],
}
STREAM = [(246, 189), (252, 200), (262, 236), (286, 270), (300, 288), (296, 324), (276, 358), (258, 396), (262, 436), (246, 478), (232, 520), (226, 560), (222, 600)]


def nearest(points, reach):
    """Distance of every sample to a walked line, up to `reach`, and how far along it."""
    d = np.full((N, N), 1e9)
    along = np.zeros((N, N))
    s = 0.0
    for a, b in zip(points[:-1], points[1:]):
        lo, hi = np.minimum(a, b) - reach, np.maximum(a, b) + reach
        u0, u1 = max(int(lo[0]), 0), min(int(hi[0]) + 2, N)
        v0, v1 = max(int(lo[1]), 0), min(int(hi[1]) + 2, N)
        l = float(np.linalg.norm(b - a))
        if u0 < u1 and v0 < v1:
            uu, vv = U[v0:v1, u0:u1], V[v0:v1, u0:u1]
            t = np.clip(((uu - a[0]) * (b[0] - a[0]) + (vv - a[1]) * (b[1] - a[1])) / max(l * l, 1e-9), 0, 1)
            dd = np.hypot(uu - a[0] - t * (b[0] - a[0]), vv - a[1] - t * (b[1] - a[1]))
            better = dd < d[v0:v1, u0:u1]
            d[v0:v1, u0:u1][better] = dd[better]
            along[v0:v1, u0:u1][better] = (s + t * l)[better]
        s += l
    return d, along


def blur(a, r):
    k = np.ones(2 * r + 1) / (2 * r + 1)
    for _ in range(2):
        a = np.apply_along_axis(lambda m: np.convolve(np.pad(m, r, "edge"), k, "valid"), 0, a)
        a = np.apply_along_axis(lambda m: np.convolve(np.pad(m, r, "edge"), k, "valid"), 1, a)
    return a


# ---- the ground --------------------------------------------------------------------------------------
warp_u = U + 14 * fbm(U, V, 90, 5, 2)
warp_v = V + 14 * fbm(U, V, 90, 9, 2)
H = 5.5 * fbm(warp_u, warp_v, 120, 1, 3) + 2.0 * fbm(U, V, 34, 2, 3) + 0.35 * fbm(U, V, 9, 3, 2)
# the hollow in the middle, the ridge in the north, hills all round that nobody climbs, the lake in the south-west
H += 5.0  # the land lies over the lake
H -= 8.5 * np.exp(-(((U - 300) / 95) ** 2 + ((V - 306) / 78) ** 2))
H += 30.0 * smooth((214 - V) / 150)
ru, rv = np.maximum(80 - U, U - 560), np.maximum(84 - V, (V - 596) * smooth((U - 440) / 60) - 60 * smooth((500 - U) / 60))
rim = np.where((ru > 0) & (rv > 0), np.hypot(np.maximum(ru, 0), np.maximum(rv, 0)), np.maximum(ru, rv))
H += 34.0 * smooth(rim / 78) * (1 + 0.35 * fbm(U, V, 60, 21, 3))
lake = smooth((V - 548 + 0.18 * (U - 300) + 16 * fbm(U, V, 70, 31, 2)) / 42) * smooth((470 - U) / 60)
H = H * (1 - lake) + (-12.0) * lake
WATER = -6.6

# cliffs: one below the ridge, broken only by the gate; one all round, where the walk ends
edge = 5 * fbm(U, V, 38, 71, 2) + 1.5 * fbm(U, V, 9, 73, 2)
notch = smooth((14.5 - np.abs(U - 322)) / 5.0)
H += (9.0 + 2.0 * fbm(U, V, 50, 75, 2)) * smooth((178 + edge * (1 - notch) - V) / 4.5) * (1 - notch) * smooth((V - 70) / 30)
H += 10.0 * smooth((rim - 12 - edge) / 5.0) * (1 - lake)
stream = curve(STREAM)
sd, salong = nearest(stream, 40)
bed_h = blur(H, 10)
bed = np.array([bed_h[int(p[1]), int(p[0])] for p in stream])
for i in range(1, len(bed)):  # water runs downhill only
    bed[i] = min(bed[i], bed[i - 1] - 0.02)
bed = np.maximum(bed - 1.5, WATER - 1.0)
length = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(stream, axis=0), axis=1))])
bed_at = np.interp(salong, length, bed)
k = smooth((11.0 - sd) / 8.5)
H = H * (1 - k) + np.minimum(H, bed_at + 0.10 * np.clip(sd - 1.5, 0, None) ** 1.35) * k

flat = np.zeros((N, N))
for name, (u, v, r, soft) in P.items():
    d = np.hypot(U - u, V - v) + 2.5 * fbm(U, V, 14, 77, 2)
    k = smooth((r + soft - d) / soft)
    level = float(bed_h[v - 3:v + 4, u - 3:u + 4].mean())
    if name == "station":
        level = max(level, 1.2)
    H = H * (1 - k) + (level + 0.06 * fbm(U, V, 5, 13, 2)) * k
    flat = np.maximum(flat, smooth((r + 0.35 * soft - d) / (0.35 * soft)))

walked = {n: curve(p) for n, p in PATHS.items()}
pd = np.full((N, N), 1e9)
soft_h = blur(H, 5)
for n, p in walked.items():
    d, along = nearest(p, 14)
    hs = np.array([soft_h[int(round(q[1])), int(round(q[0]))] for q in p])
    ks = np.ones(9) / 9
    hs = np.convolve(np.pad(hs, 4, "edge"), ks, "valid")
    L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
    k = smooth((6.5 - d) / 5.0)
    H = H * (1 - k) + (np.interp(along, L, hs) - 0.10 * smooth((1.6 - d) / 1.2)) * k
    pd = np.minimum(pd, d)
# where a path crosses the stream there is a ford: stones, shallow
ford = smooth((5 - sd) / 3) * smooth((3.0 - pd) / 2.0)

H = np.clip(H, LOW + 0.5, HIGH - 0.5)
gu, gv = np.gradient(H)[1], np.gradient(H)[0]
slope = np.hypot(gu, gv)

# ---- what covers it -------------------------------------------------------------------------------------
patch = fbm(U, V, 26, 41, 3)
inner_ground = rim < 6
light = np.zeros((N, N))  # clearings
for name, r in (("station", 30), ("mill", 30), ("nursery", 40), ("yard", 26), ("lookout", 14), ("till", 15), ("gate", 14), ("mast", 14), ("boot", 4), ("cabin_lake", 12), ("cabin_wood", 10), ("moth", 12), ("hollow", 13)):
    u, v = P[name][:2]
    light = np.maximum(light, smooth((r + 7 - np.hypot(U - u, V - v) - 5 * patch) / 7))
glade = smooth((fbm(U, V, 58, 51, 2) - 0.34) / 0.12)
light = np.maximum(light, glade * smooth((rim * -1) / 20))
path = smooth((1.75 + 0.5 * patch - pd) / 0.9)
shore = smooth((3.0 - np.abs(H - WATER)) / 2.0) * lake
mud = np.clip(np.maximum(path, 0.9 * smooth((3.2 - sd) / 1.6)), 0, 1)
mud = np.maximum(mud, np.maximum(0.8 * shore, 0.75 * flat * smooth((patch + 0.25) / 0.3)))
rock = smooth((slope - 0.62) / 0.25)
moss = np.clip(0.75 * light + 0.55 * smooth((patch - 0.05) / 0.35) + 0.5 * smooth((9 - sd) / 6), 0, 1)
r_mud = mud * (1 - rock)
r_moss = moss * (1 - r_mud) * (1 - rock)
r_floor = np.clip(1 - rock - r_mud - r_moss, 0, 1)
wet = np.clip(np.maximum(smooth((4 - sd) / 3), shore), 0, 1)

# ---- what grows ---------------------------------------------------------------------------------------------
SPECIES = ["fir_a", "fir_b", "fir_young", "beech", "dead", "sapling", "fern", "bush", "rock_big", "rock_small", "stump", "log", "grass", "weed", "root"]
S = {n: i for i, n in enumerate(SPECIES)}
copies = []


def pick(a, u, v):
    return a[np.clip(np.round(v).astype(int), 0, N - 1), np.clip(np.round(u).astype(int), 0, N - 1)]


def sow(name, spacing, chance, scale, sink=0.0, jitter=0.42, lo=4, hi=636, yaw=None):
    g = np.arange(lo, hi, spacing)
    u, v = np.meshgrid(g, g)
    u = (u + rng.uniform(-jitter, jitter, u.shape) * spacing).ravel()
    v = (v + rng.uniform(-jitter, jitter, v.shape) * spacing).ravel()
    keep = rng.random(u.size) < pick(chance, u, v)
    u, v = u[keep], v[keep]
    s = rng.uniform(scale[0], scale[1], u.size)
    y = rng.uniform(0, 2 * math.pi, u.size) if yaw is None else np.full(u.size, yaw)
    t = rng.integers(0, 65536, u.size)
    copies.append((S[name], u, v, y, s, np.full(u.size, sink), t))
    return u, v


dry = (H > WATER + 0.5)
clear = np.clip(1 - light, 0, 1) * smooth((pd - 2.6) / 1.4) * smooth((sd - 3.6) / 2.0) * dry * (slope < 0.9)
inner = smooth(-rim / 6)
grove = 0.5 + 0.5 * fbm(U, V, 70, 61, 2)
sow("fir_a", 7.4, clear * (0.45 + 0.45 * grove), (0.78, 1.18), 0.25)
sow("fir_b", 7.0, clear * (0.20 + 0.40 * (1 - grove)), (0.75, 1.2), 0.2)
sow("fir_young", 8.5, np.clip(clear * 0.30 + 0.10 * light * smooth((pd - 4) / 2) * smooth((0.5 - flat) / 0.3) * dry, 0, 1), (0.6, 1.3), 0.1)
sow("beech", 15.0, clear * smooth((0.55 - grove) / 0.2) * 0.75 * inner, (0.8, 1.2), 0.15)
hollow = np.exp(-(((U - 305) / 70) ** 2 + ((V - 300) / 55) ** 2))
sow("dead", 11.0, np.clip(clear * (0.04 + 0.75 * hollow), 0, 1) * inner, (0.8, 1.35), 0.2)
near = inner * dry * smooth((pd - 1.6) / 0.8) * smooth((sd - 2.4) / 1.0)
sow("fern", 2.6, near * np.clip(0.42 * (1 - light) + 0.10, 0, 1) * smooth((patch + 0.35) / 0.4) * (slope < 0.8), (0.8, 1.7), 0.02)
sow("bush", 6.8, near * (0.18 + 0.25 * smooth(light * (1 - light) * 4)), (0.7, 1.5), 0.05)
sow("weed", 4.2, near * 0.45 * smooth((moss - 0.15) / 0.3), (0.8, 1.6), 0.0)
sow("grass", 1.5, near * np.clip(0.95 * smooth((r_moss - 0.25) / 0.3) * (0.35 + 0.65 * light) + 0.10 * light + 0.02, 0, 1) * smooth((0.75 - flat) / 0.4), (0.9, 1.7), 0.02)
sow("rock_big", 21.0, np.clip(inner * dry * smooth((pd - 3.5) / 2) * (0.10 + 0.8 * rock + 0.35 * smooth((9 - sd) / 5)) * (1 - 0.8 * flat), 0, 1), (0.7, 2.0), 0.35)
sow("rock_small", 8.0, np.clip(inner * (0.05 + 0.9 * smooth((3.6 - sd) / 2) + 0.4 * rock) * (1 - 0.8 * flat) + 0.9 * ford, 0, 1), (0.6, 1.5), 0.10)
sow("stump", 17.0, near * np.clip(0.10 + 0.55 * smooth((60 - np.hypot(U - 142, V - 338)) / 30), 0, 1) * smooth((pd - 3) / 1.5) * smooth((0.6 - flat) / 0.4), (0.8, 1.4), 0.08)
sow("log", 27.0, near * 0.30 * smooth((pd - 4.5) / 2) * (slope < 0.35) * (1 - light), (1.0, 2.0), 0.10)
sow("root", 19.0, clear * inner * 0.3, (0.8, 1.4), 0.05)
rows = []  # the nursery: young trees in lines
for r in range(-3, 4):
    for c in range(-7, 8):
        u, v = 508 + c * 3.1, 336 + r * 5.6
        if abs(r) < 1 and abs(c) < 3:
            continue
        if rng.random() < 0.88 and pd[int(v), int(u)] > 2.2:
            rows.append((u + rng.uniform(-0.2, 0.2), v + rng.uniform(-0.2, 0.2)))
rows = np.array(rows)
copies.append((S["sapling"], rows[:, 0], rows[:, 1], rng.uniform(0, 6.28, len(rows)), rng.uniform(0.75, 1.25, len(rows)), np.zeros(len(rows)), rng.integers(0, 65536, len(rows))))

rec = np.dtype([("sp", "<u2"), ("tint", "<u2"), ("x", "<f4"), ("z", "<f4"), ("yaw", "<f4"), ("scale", "<f4"), ("sink", "<f4")])
parts = []
for sp, u, v, y, s, k, t in copies:
    a = np.zeros(len(u), rec)
    a["sp"], a["tint"], a["x"], a["z"], a["yaw"], a["scale"], a["sink"] = sp, t, u, v, y, s, k
    parts.append(a)
all_copies = np.concatenate(parts)

os.makedirs(OUT, exist_ok=True)
h16 = np.round((H - LOW) / (HIGH - LOW) * 65535).astype(np.uint16)
Image.fromarray(h16).save(os.path.join(OUT, "height.png"))
cover = np.stack([r_floor, r_moss, r_mud, wet], -1)
Image.fromarray(np.round(cover * 255).astype(np.uint8), "RGBA").save(os.path.join(OUT, "cover.png"), optimize=True)
with open(os.path.join(OUT, "scatter.bin"), "wb") as f:
    f.write(b"FSC1" + struct.pack("<I", len(all_copies)) + all_copies.tobytes())


# ---- for the scripts ------------------------------------------------------------------------------------------
def at(u, v):
    return "vec3(%.2f, %.2f, %.2f)" % (CX + u, H[int(round(v)), int(round(u))], CZ + v)


with open(os.path.join(ROOT, "assets", "scripts", "wood_data.lua"), "w", newline="\n") as f:
    f.write("-- GENERATED by tools/gen_wood.py: do not edit. Places of the Hollow Wood on its ground, paths, species in scatter.bin's order.\n")
    f.write("WOOD_DATA = {\n    corner = vec3(%.1f, 0, %.1f), size = %d, low = %.1f, high = %.1f, water = %.2f,\n" % (CX, CZ, N - 1, LOW, HIGH, WATER))
    f.write("    species = { %s },\n" % ", ".join('"%s"' % s for s in SPECIES))
    f.write("    places = {\n" + "".join("        %s = %s,\n" % (n, at(u, v)) for n, (u, v, _, _) in P.items()) + "    },\n")
    f.write("    lamps = {\n" + "".join("        %s = %s,\n" % (n, at(u, v)) for n, (u, v) in LAMPS.items()) + "    },\n")
    f.write("    paths = {\n")
    for n, p in walked.items():
        f.write("        %s = { %s },\n" % (n, ", ".join("{ %.1f, %.1f }" % (CX + q[0], CZ + q[1]) for q in p[::2].tolist() + [p[-1].tolist()])))
    f.write("    },\n    stream = { %s },\n}\n" % ", ".join("{ %.1f, %.2f, %.1f }" % (CX + q[0], b, CZ + q[1]) for q, b in zip(stream[::2], bed[::2])))
print("wood: %d copies:" % len(all_copies), ", ".join("%s %d" % (n, int((all_copies["sp"] == i).sum())) for n, i in S.items()))
print("heights %.1f .. %.1f; steepest walked %.2f" % (H.min(), H.max(), slope[pd < 1.5].max()))

if "--preview" in sys.argv:
    shade = np.clip(0.75 - 0.9 * (gu * 0.6 + gv * 0.5), 0.2, 1.4)[..., None]
    col = r_floor[..., None] * [92, 74, 52] + r_moss[..., None] * [86, 110, 52] + r_mud[..., None] * [120, 100, 76] + rock[..., None] * [130, 130, 128]
    col = np.where((H < WATER)[..., None], [50, 80, 100], col * shade)
    img = np.clip(col, 0, 255).astype(np.uint8)
    for sp, c in (("fir_a", (20, 50, 28)), ("fir_b", (28, 62, 34)), ("dead", (170, 160, 150)), ("beech", (110, 130, 40)), ("sapling", (60, 160, 70)), ("rock_big", (200, 200, 200))):
        m = all_copies[all_copies["sp"] == S[sp]]
        img[np.clip(m["z"].astype(int), 0, N - 1), np.clip(m["x"].astype(int), 0, N - 1)] = c
    im = Image.fromarray(img).resize((N * 2, N * 2), Image.NEAREST)
    from PIL import ImageDraw
    d = ImageDraw.Draw(im)
    for n, (u, v, r, _) in P.items():
        d.ellipse([2 * (u - r), 2 * (v - r), 2 * (u + r), 2 * (v + r)], outline=(255, 230, 90))
        d.text((2 * u + 4, 2 * v), n, fill=(255, 255, 255))
    for n, (u, v) in LAMPS.items():
        d.ellipse([2 * u - 5, 2 * v - 5, 2 * u + 5, 2 * v + 5], fill=(255, 150, 30))
    im.save(sys.argv[sys.argv.index("--preview") + 1])
