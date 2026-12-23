"""The HARVESTER, the machine that stands in the Hollow Wood's yard: model, rig and export.
Its clips are in harvester_clips.py, the things round it in harvester_props.py.

    blender -b --factory-startup -P tools/blender/build_harvester.py
    ... -- --preview out_dir [--clips Pull,Throw] [--stills] [--only boss|props]
    (frames are joined into sheets by tools/blender/body_strips.py)

Coordinates as in foe_kit: Z up, facing -Y, its left is +X, metres. All bones point up, so a
pose turn is given about the model's own axes.
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import foe_kit as F  # noqa: E402
from foe_kit import (BLACK, CABLE, GLOW, HAZ, IRON, LENS, MUD, MUD2, OLIVE, ORANGE, RUBBER, RUST,  # noqa: E402
                     STEEL, V, Vector, Matrix, rot, kit)
import body_anim as A  # noqa: E402
import bpy  # noqa: E402

NAME = "boss_harvester"
TRIS = 45000
# (bark, torn wood and earth are the game's own materials, by name)
MOSS, MOSS2, BIRCH, BARK, LEAF, EARTH, PALE = ("har_moss", "har_moss.dark", "har_birch", "pbr_bark", "har_leaf",
                                              "dirt_dark", "har_timber")
kit.MATS.update({
    MOSS: ((0.14, 0.21, 0.06), 1.0, 0.0, 1.0, None),
    MOSS2: ((0.08, 0.13, 0.045), 1.0, 0.0, 1.0, None),
    BIRCH: ((0.62, 0.61, 0.55), 0.8, 0.0, 1.0, None),
    BARK: ((0.14, 0.11, 0.09), 0.95, 0.0, 1.2, None),
    LEAF: ((0.24, 0.34, 0.09), 0.8, 0.0, 1.0, None),
    EARTH: ((0.13, 0.095, 0.06), 1.0, 0.0, 2.5, None),
    PALE: ((0.36, 0.27, 0.16), 0.9, 0.0, 1.2, None),
})

# ---- joints -----------------------------------------------------------------------
TURRET = V(0, 0, 1.90)
BODY = V(0, 0.15, 2.70)
HEAD = V(0, -0.75, 5.95)
HUB = V(0, -1.78, 3.85)
PIN_R = 1.04
PIN_AT = [HUB + V(math.cos(math.radians(a)) * PIN_R, -0.32, math.sin(math.radians(a)) * PIN_R) for a in (90, 210, 330)]
# the great arm, on its right shoulder
SH = V(-2.30, 0.15, 5.35)
L1, L2 = 4.45, 4.15
DROP = V(0, 0, -1.45)  # from the wrist to the middle of the closed claw, claw hanging
WR0 = V(-2.55, -4.90, 3.00)
EL0, WR0 = A.two_bone(SH, WR0, L1, L2, V(0, 0.3, 1))
MUZ0 = WR0 + DROP
JAW = [WR0 + V(0, 0.22, -0.55), WR0 + V(0, -0.22, -0.55)]  # claw.L is the inner jaw, claw.R the outer
# the trimming arm, on a mast on its back
SH2 = V(0.30, 1.05, 6.35)
M1, M2 = 3.45, 3.95
EL20, END20 = A.two_bone(SH2, V(3.4, 2.3, 3.4), M1, M2, V(0, 0, 1))
EXH = {"L": V(0.95, 1.20, 5.75), "R": V(-0.95, 1.20, 5.75)}


def joints():
    J = {"root": (0, 0, 0), "base": (0, 0, 0), "turret": tuple(TURRET), "body": tuple(BODY), "head": tuple(HEAD),
         "hub": tuple(HUB), "pin.1": tuple(PIN_AT[0]), "pin.2": tuple(PIN_AT[1]), "pin.3": tuple(PIN_AT[2]),
         "arm.1": tuple(SH), "arm.2": tuple(EL0), "wrist": tuple(WR0), "claw.L": tuple(JAW[0]),
         "claw.R": tuple(JAW[1]), "muzzle": tuple(MUZ0), "arm2.1": tuple(SH2), "arm2.2": tuple(EL20),
         "exhaust.L": tuple(EXH["L"]), "exhaust.R": tuple(EXH["R"])}
    P = {"base": "root", "turret": "root", "body": "turret", "head": "body", "hub": "body", "pin.1": "body",
         "pin.2": "body", "pin.3": "body", "arm.1": "body", "arm.2": "arm.1", "wrist": "arm.2", "claw.L": "wrist",
         "claw.R": "wrist", "muzzle": "wrist", "arm2.1": "body", "arm2.2": "arm2.1", "exhaust.L": "body",
         "exhaust.R": "body"}
    return J, P


# ---- growth and grime -------------------------------------------------------------
def tetra_cloud(b, pts_sizes, mat):
    """Many little leaves or tufts as one mesh."""
    verts, faces = [], []
    for p, s in pts_sizes:
        k = len(verts)
        a = b.rng.uniform(0, 6.3)
        u = Vector((math.cos(a), math.sin(a), b.rng.uniform(-0.6, 0.6))) * s
        v = u.orthogonal().normalized() * s * 0.6
        w = u.cross(v).normalized() * s * 0.16
        verts += [p + u, p - u * 0.5 + v, p - u * 0.5 - v, p + w]
        faces += [(k, k + 2, k + 1), (k, k + 1, k + 3), (k + 1, k + 2, k + 3), (k + 2, k, k + 3)]
    b.mesh(verts, faces, mat, flat=True)


def moss(b, c, rx, ry, count, thick=0.07):
    """A cushion of moss grown over a flat top: low lumps, more of them in the middle."""
    c = Vector(c)
    for i in range(count):
        dx, dy = b.rng.uniform(-1, 1), b.rng.uniform(-1, 1)
        r = min(rx, ry) * b.rng.uniform(0.22, 0.5)
        p = c + V(dx * (rx - r * 0.6), dy * (ry - r * 0.6), 0)
        pts = []
        for k in range(7):
            a = 2 * math.pi * k / 7
            q = r * b.rng.uniform(0.6, 1.15)
            pts.append(p + V(math.cos(a) * q, math.sin(a) * q, -0.02))
        pts += [p + V(b.rng.uniform(-r, r) * 0.3, b.rng.uniform(-r, r) * 0.3, thick * b.rng.uniform(0.5, 1.2))]
        b.hull(pts, MOSS if i % 3 else MOSS2, 0.0)
    tetra_cloud(b, [(c + V(b.rng.uniform(-rx, rx), b.rng.uniform(-ry, ry), thick * 0.5), b.rng.uniform(0.04, 0.09))
                    for _ in range(count * 2)], MOSS)


def beard(b, a, c, count, length=0.5):
    """Lichen and dead vines hanging from an edge a..c."""
    a, c = Vector(a), Vector(c)
    for i in range(count):
        p = a.lerp(c, (i + b.rng.uniform(0.1, 0.9)) / count)
        n = length * b.rng.uniform(0.3, 1.0)
        w = (c - a).normalized() * b.rng.uniform(0.025, 0.06)
        tip = p + V(b.rng.uniform(-0.08, 0.08), b.rng.uniform(-0.08, 0.08), -n)
        b.mesh([p - w, p + w, tip, p + V(0, 0, -n * 0.4) + w.orthogonal().normalized() * 0.02],
               [(0, 1, 2), (0, 3, 1), (1, 3, 2), (0, 2, 3)], MOSS if i % 2 else MOSS2, flat=True)


def limb(b, pts, r0, r1, mat, n=6):
    """A tapering trunk, root or branch through points."""
    pts = [Vector(p) for p in pts]
    verts, faces = [], []
    side = None
    for i, p in enumerate(pts):
        d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        side = (d.orthogonal() if side is None else side - d * side.dot(d)).normalized()
        w = d.cross(side)
        r = r0 + (r1 - r0) * i / (len(pts) - 1)
        for k in range(n):
            a = 2 * math.pi * k / n
            verts.append(p + (side * math.cos(a) + w * math.sin(a)) * r)
        if i:
            for k in range(n):
                p0, p1 = (i - 1) * n + k, (i - 1) * n + (k + 1) % n
                faces.append((p0, p1, p1 + n, p0 + n))
    faces += [tuple(range(n))[::-1], tuple(range(len(verts) - n, len(verts)))]
    b.mesh(verts, faces, mat)


def birch(b, foot):
    """A young birch that took root in the shoulder."""
    f = Vector(foot)
    path = [f, f + V(0.28, 0.06, 0.45), f + V(0.42, 0.12, 1.15), f + V(0.36, 0.18, 1.95), f + V(0.46, 0.12, 2.75)]
    limb(b, path, 0.15, 0.028, BIRCH, 7)
    for i in (1, 2, 3):  # the dark bars of its bark
        for k in range(3):
            p = path[i].lerp(path[i + 1], (k + 0.35) / 3)
            r = 0.15 - (i + k / 3) * 0.030
            a = b.rng.uniform(0, 6.3)
            out = V(math.cos(a), math.sin(a), 0)
            b.chip(p + out * r, out, max(r * 0.85, 0.035), BARK, (1.4, 0.35))
    twigs = []
    for i, (t, a, n) in enumerate(((1, 0.2, 0.9), (2, 2.4, 1.0), (2, 4.3, 0.8), (3, 0.9, 0.75), (3, 3.4, 0.85),
                                   (4, 1.9, 0.45))):
        p = path[t]
        d = V(math.cos(a), math.sin(a), 0)
        tip = p + d * n + V(0, 0, n * 0.45)
        limb(b, [p, p + d * n * 0.55 + V(0, 0, n * 0.38), tip], 0.040, 0.010, BARK if i % 2 else BIRCH, 4)
        twigs.append(tip)
    twigs.append(path[-1])
    leaves = []
    for tip in twigs:
        for _ in range(46):
            off = V(b.rng.gauss(0, 0.24), b.rng.gauss(0, 0.24), b.rng.gauss(-0.04, 0.17))
            leaves.append((tip + off, b.rng.uniform(0.055, 0.095)))
    tetra_cloud(b, leaves, LEAF)
    for k in range(5):  # roots that grip the casting
        a = k * 1.3 + 0.4
        d = V(math.cos(a), math.sin(a), 0)
        limb(b, [f + V(0, 0, 0.16), f + d * 0.30 + V(0, 0, 0.06), f + d * 0.62 + V(0, 0, -0.03)], 0.065, 0.018, BARK, 5)


def sym(pts):
    return [(s * x, y, z) for s in (-1, 1) for x, y, z in pts]


# ---- base: the outriggers, driven in long ago -------------------------------------
def base(b):
    b.cyl((0, 0, 0.10), (0, 0, 0.85), 1.45, BLACK, n=20, bevel=0.05)
    b.cyl((0, 0, 0.80), (0, 0, 1.65), 1.20, IRON, n=20, bevel=0.04)
    b.cyl((0, 0, 1.60), (0, 0, 1.92), 1.72, IRON, n=28, bevel=0.04)  # the slew ring
    for k in range(20):
        a = k * 2 * math.pi / 20
        p = V(math.cos(a) * 1.60, math.sin(a) * 1.60, 1.60)
        b.cyl(p + V(0, 0, -0.07), p, 0.07, STEEL, n=6)
    for k in range(12):
        a = k * 2 * math.pi / 12
        d = V(math.cos(a), math.sin(a), 0)
        b.box(d * 1.22 + V(0, 0, 1.23), (0.16, 0.16, 0.66), BLACK, 0.02, r=Matrix.Rotation(a, 3, "Z"))
    for sx in (-1, 1):
        for sy in (-1, 1):
            d = V(sx * 0.73, sy * 0.68, 0).normalized()
            side = V(-d.y, d.x, 0)
            a, knee = d * 1.15 + V(0, 0, 1.25), d * 3.05 + V(0, 0, 1.55)
            foot = d * 4.05 + V(0, 0, 0.0)
            b.beam(a, knee, side, 0.62, 0.58, OLIVE, 0.05, w2=0.46, d2=0.46)
            b.beam(a.lerp(knee, 0.45), a.lerp(knee, 0.92), side, 0.56, 0.50, HAZ if sy < 0 else ORANGE, 0.02,
                   w2=0.52, d2=0.50)
            b.pin(knee, side, 0.34, 0.66, BLACK, 5)
            b.beam(knee, d * 3.78 + V(0, 0, 0.55), side, 0.46, 0.46, ORANGE, 0.04, w2=0.38, d2=0.38)
            b.ram(a + V(0, 0, -0.55), a.lerp(knee, 0.80) + V(0, 0, -0.36), 0.15)
            b.ram(knee + V(0, 0, 0.40) - d * 0.25, d * 3.75 + V(0, 0, 0.95), 0.12)
            jack = d * 3.95
            b.cyl(jack + V(0, 0, 0.95), jack + V(0, 0, 1.35), 0.21, BLACK, n=12, bevel=0.02)
            b.cyl(jack + V(0, 0, 0.0), jack + V(0, 0, 1.0), 0.135, STEEL, n=10)
            b.cyl(jack + V(0, 0, 0.02), jack + V(0, 0, 0.24), 0.62, IRON, r2=0.42, n=12, bevel=0.02)
            # the ground it has stood in: heaped earth, moss, roots over the shoe
            mound = []
            for k in range(11):
                q = k * 2 * math.pi / 11
                far = b.rng.uniform(0.85, 1.20)
                mound.append(jack + V(math.cos(q) * far, math.sin(q) * far, -0.03))
                mound.append(jack + V(math.cos(q) * 0.55, math.sin(q) * 0.55, b.rng.uniform(0.26, 0.46)))
            b.hull(mound, EARTH, 0.0)
            for k in range(9):
                q = k * 0.7 + sx
                r = b.rng.uniform(0.16, 0.34)
                b.clump(jack + V(math.cos(q) * 0.72, math.sin(q) * 0.72, 0.22), r, MUD2 if k % 3 else MUD,
                        (1.1, 1.1, 0.8))
            moss(b, jack + V(0, 0, 0.26), 0.55, 0.55, 5, 0.08)
            for k in range(3):
                q = k * 2.1 + sy
                out = V(math.cos(q), math.sin(q), 0)
                limb(b, [jack + out * 1.25 + V(0, 0, 0.0), jack + out * 0.62 + V(0, 0, 0.36),
                         jack + out * 0.16 + V(0, 0, 0.52 + 0.1 * k), jack - out * 0.2 + V(0, 0, 0.62)],
                     0.085, 0.022, BARK, 5)
            moss(b, a.lerp(knee, 0.3) + V(0, 0, 0.30), 0.34, 0.34, 5, 0.07)
            b.chips(a.lerp(knee, 0.62) + side * 0.265, side, d * 0.55, V(0, 0, 0.17), 9, 0.08)
            b.chips(a.lerp(knee, 0.62) - side * 0.265, -side, d * 0.55, V(0, 0, 0.17), 9, 0.08)
    for k in range(14):  # low growth round the foot of it
        a = k * 0.45 + 0.2
        r = 1.6 + (k % 3) * 0.35
        b.clump((math.cos(a) * r, math.sin(a) * r, 0.05), 0.35, EARTH if k % 2 else MOSS2, (1.2, 1.2, 0.5))
    b.on("base")


# ---- turret: deck, counterweight, engine -------------------------------------------
def turret(b):
    b.cyl((0, 0, 1.92), (0, 0, 2.20), 1.66, OLIVE, n=28, bevel=0.05)
    b.hull(sym([(1.55, -0.55, 2.02), (1.75, 0.6, 2.02), (1.55, -0.55, 2.42), (1.75, 0.6, 2.42),
                (1.45, 2.05, 2.02), (1.45, 2.05, 2.60)]), OLIVE, 0.06)
    b.hull(sym([(1.50, 1.90, 1.98), (1.50, 1.90, 2.98), (1.20, 2.75, 2.02), (1.20, 2.75, 2.85)]), ORANGE, 0.10)
    b.box((0, 2.76, 2.45), (2.35, 0.05, 0.55), HAZ, 0.015)
    b.number((0, 2.79, 2.45), (-1, 0, 0), (0, 0, 1), "01", 0.42)
    b.chips((0, 2.755, 2.78), (0, 1, 0.1), (1.1, 0, 0), (0, 0, 0.07), 12, 0.11)
    b.cyl((0, 0.1, 2.15), (0, 0.15, 2.75), 0.82, BLACK, n=18, bevel=0.04)  # the waist
    for z in (2.32, 2.50):
        b.ring((0, 0.12, z), (0, 0, 1), 0.85, 0.07, RUBBER, 22, 5)
    for s in (-1, 1):
        for y in (-0.35, 0.55, 1.45):
            b.tube([(s * 1.55, y, 2.42), (s * 1.57, y, 2.95), (s * 1.57, y + 0.55, 2.98), (s * 1.57, y + 0.7, 2.50)],
                   0.035, IRON)
        for k in range(5):
            b.box((s * 1.665, 0.45 + k * 0.17, 2.22), (0.06, 0.09, 0.30), BLACK, 0.01)
        b.ram((s * 1.15, -0.45, 2.25), (s * 1.05, -0.55, 3.55), 0.17)
        b.tube([(s * 0.7, 0.9, 2.2), (s * 1.3, 0.7, 2.7), (s * 1.35, 0.3, 3.2), (s * 1.2, 0.2, 3.5)], 0.09, RUBBER, 6)
        b.chips((s * 1.60, -0.1, 2.24), (s, -0.1, 0), (0, 0.4, 0), (0, 0, 0.14), 7, 0.09)
    moss(b, (1.05, 2.25, 2.80), 0.5, 0.45, 9, 0.11)
    moss(b, (-1.3, 0.7, 2.43), 0.3, 0.7, 7, 0.09)
    beard(b, (-1.45, 2.70, 2.2), (1.2, 2.70, 2.2), 16, 0.75)
    b.on("turret")


# ---- body: the chest that carries the winch -----------------------------------------
def body(b):
    b.hull(sym([(0.95, -0.95, 2.65), (0.95, 1.25, 2.65), (1.55, -1.30, 3.45), (1.62, 1.55, 3.45),
                (1.85, -1.25, 5.05), (1.85, 1.50, 5.10), (1.25, -0.95, 5.85), (1.25, 1.20, 5.95)]), OLIVE, 0.10)
    # the plate the winch sits in, with its dark recess
    b.cyl((0, -1.22, HUB.z), (0, -1.46, HUB.z), 1.32, BLACK, n=28, bevel=0.04)
    b.ring((0, -1.47, HUB.z), (0, 1, 0), 1.33, 0.09, IRON, 32, 6)
    for k in range(16):
        a = k * 2 * math.pi / 16
        b.cyl((math.cos(a) * 1.33, -1.53, HUB.z + math.sin(a) * 1.33), (math.cos(a) * 1.33, -1.59, HUB.z + math.sin(a) * 1.33),
              0.05, STEEL, n=6)
    b.cyl((0, -1.40, HUB.z), (0, -2.10, HUB.z), 0.20, IRON, n=12)  # the axle
    # the sockets of the three pins: they stay when a pin is gone
    for p in PIN_AT:
        out = Vector((p.x, 0, p.z - HUB.z)).normalized()
        root = V(0, -1.45, HUB.z) + out * 1.22
        b.beam(root, root + V(0, -0.50, 0) - out * 0.02, (out.z, 0, -out.x), 0.46, 0.30, ORANGE, 0.05)
    for s in (-1, 1):
        # side hatches with slats, hazard sill, hoses from the back
        b.box((s * 1.80, 0.25, 4.25), (0.08, 1.45, 1.15), BLACK, 0.03)
        for k in range(6):
            b.box((s * 1.85, 0.25, 3.83 + k * 0.17), (0.07, 1.20, 0.07), IRON, 0.012)
        b.box((s * 1.66, -0.35, 3.30), (0.10, 1.35, 0.22), HAZ, 0.02)
        b.chips((s * 1.85, 0.2, 5.02), (s, 0, 0.1), (0, 1.05, 0), (0, 0, 0.14), 12, 0.11)
        b.chips((s * 1.70, 0.2, 3.62), (s, 0, -0.1), (0, 1.0, 0), (0, 0, 0.12), 9, 0.10)
        b.tube([(s * 0.8, 1.40, 3.0), (s * 1.4, 1.95, 3.6), (s * 1.55, 1.85, 4.6), (s * 1.2, 1.45, 5.3)], 0.11, RUBBER, 6)
        b.tube([(s * 0.5, 1.45, 3.1), (s * 0.9, 2.05, 4.1), (s * 0.7, 1.75, 5.2), (s * 0.45, 1.30, 5.7)], 0.08, RUBBER, 6)
        # rams that lift the cab
        b.ram((s * 0.95, -0.55, 5.35), (s * 0.75, -0.95, 6.10), 0.09)
        # work lamps, one of each pair broken
        b.box((s * 1.48, -1.30, 4.95), (0.34, 0.14, 0.26), BLACK, 0.03)
        b.box((s * 1.48, -1.375, 4.95), (0.26, 0.04, 0.18), LENS, 0.01)
    b.number((1.855, -0.62, 4.62), (0, 1, 0), (0, 0, 1), "01", 0.46)
    b.number((-1.855, -0.62, 4.62), (0, -1, 0), (0, 0, 1), "01", 0.46)
    b.chips((0, -1.13, 5.45), (0, -1, 0.45), (1.1, 0, 0), (0, 0.1, 0.22), 12, 0.11)
    for x, z in ((-1.05, 2.95), (0.85, 2.9), (-0.3, 2.75)):
        b.clump((x, -1.02, z), 0.19, MUD2, (1.3, 0.7, 0.9))
    # the great shoulder on its right
    b.cyl((-1.65, SH.y, SH.z), (-2.06, SH.y, SH.z), 0.70, BLACK, n=20, bevel=0.05)
    b.ring((-2.04, SH.y, SH.z), (1, 0, 0), 0.60, 0.07, IRON, 24, 6)
    b.hull([(-x, y, z) for x, y, z in ((1.45, -0.55, 6.05), (1.45, 0.90, 6.05), (2.45, -0.45, 6.10), (2.45, 0.80, 6.10),
                                       (2.75, -0.45, 5.80), (2.75, 0.80, 5.80), (1.55, -0.55, 5.90), (1.55, 0.90, 5.90))],
           ORANGE, 0.06)
    b.chips((-2.0, 0.17, 6.085), (0, 0, 1), (0.42, 0, 0), (0, 0.6, 0), 9, 0.11)
    # the other shoulder: where the birch took hold
    b.hull([(x, y, z) for x, y, z in ((1.45, -0.75, 5.55), (1.45, 1.00, 5.60), (2.40, -0.65, 5.45), (2.40, 0.95, 5.50),
                                      (2.55, -0.65, 5.05), (2.55, 0.95, 5.10), (1.70, -0.75, 5.0), (1.70, 1.0, 5.05))],
           OLIVE, 0.08)
    moss(b, (1.95, 0.18, 5.54), 0.55, 0.85, 14, 0.14)
    birch(b, (1.95, 0.35, 5.55))
    moss(b, (-0.55, 0.65, 5.93), 0.65, 0.55, 12, 0.12)
    moss(b, (-2.0, 0.45, 6.12), 0.38, 0.4, 6, 0.09)
    beard(b, (2.56, -0.6, 5.05), (2.56, 0.9, 5.08), 12, 0.95)
    beard(b, (-2.72, -0.4, 5.78), (-2.72, 0.75, 5.78), 8, 0.55)
    beard(b, (1.86, -1.0, 3.75), (1.86, 1.2, 3.75), 10, 0.45)
    beard(b, (-1.2, 1.52, 3.6), (1.2, 1.52, 3.6), 14, 0.7)
    # the mast of the trimming arm
    b.beam((0.30, 1.05, 5.55), (0.30, 1.05, 6.25), (1, 0, 0), 0.62, 0.62, BLACK, 0.05, w2=0.45, d2=0.45)
    b.cyl((0.30, 1.05, 6.15), (0.30, 1.05, 6.40), 0.36, IRON, n=16, bevel=0.03)
    b.on("body")


def head(b):
    # neck, then a cab with a brow and one great lamp
    b.cyl((0, -0.55, 5.70), (0, -0.85, 6.05), 0.42, BLACK, n=14, bevel=0.03)
    b.ring((0, -0.68, 5.85), (0, -0.55, 1), 0.44, 0.07, RUBBER, 20, 5)
    b.hull(sym([(0.80, -0.25, 5.98), (0.72, -0.30, 7.15), (0.90, -1.50, 5.95), (0.80, -1.55, 7.00),
                (0.55, -1.80, 6.05), (0.52, -1.80, 6.85)]), ORANGE, 0.09)
    b.hull(sym([(0.86, -0.15, 7.12), (0.90, -1.55, 6.98), (0.62, -2.08, 6.90), (0.60, -2.08, 6.97),
                (0.82, -0.20, 7.28), (0.84, -1.55, 7.14)]), BLACK, 0.03)
    # the eye
    c = V(0, -1.80, 6.45)
    b.cyl(c, c + V(0, -0.14, 0), 0.62, IRON, n=24, bevel=0.03)
    b.ring(tuple(c + V(0, -0.16, 0)), (0, 1, 0), 0.55, 0.08, BLACK, 24, 6)
    b.cyl(c + V(0, -0.10, 0), c + V(0, -0.17, 0), 0.47, GLOW, n=24)
    b.cyl(c + V(0, -0.17, 0), c + V(0, -0.20, 0), 0.10, STEEL, n=10)
    for a in (-50, 50):  # a bent guard over the glass
        d = V(math.sin(math.radians(a)), 0, math.cos(math.radians(a))) * 0.57
        b.tube([c + V(0, -0.14, 0) + d, c + V(d.x * 0.2, -0.33, d.z * 0.2), c + V(0, -0.14, 0) - d], 0.022, IRON)
    for s in (-1, 1):  # the cab's old windows, boarded with rust
        b.box((s * 0.84, -0.92, 6.55), (0.07, 0.75, 0.55), BLACK, 0.02)
        b.box((s * 0.875, -0.92, 6.55), (0.03, 0.62, 0.42), LENS, 0.01)
        b.chips((s * 0.82, -0.9, 6.12), (s, 0, 0), (0, 0.5, 0), (0, 0, 0.08), 7, 0.07)
        b.tube([(s * 0.62, -0.30, 7.2), (s * 0.66, -0.35, 7.42), (s * 0.66, -1.30, 7.36), (s * 0.62, -1.38, 7.14)],
               0.032, IRON)
    b.cyl((0.55, -0.35, 7.2), (0.62, -0.18, 8.0), 0.022, IRON, n=5)  # a whip aerial, bent
    b.cyl((-0.42, -0.60, 7.18), (-0.42, -0.60, 7.34), 0.13, ORANGE, n=10, bevel=0.02)
    moss(b, (0.05, -0.75, 7.25), 0.62, 0.55, 11, 0.10)
    beard(b, (-0.85, -0.22, 6.98), (0.85, -0.22, 6.98), 9, 0.55)
    b.on("head")


def hub(b):
    """The winch drum: flanges, wound cable, spokes one can see turn."""
    y0, y1 = -1.55, -2.02
    b.cyl((0, y0, HUB.z), (0, y0 - 0.09, HUB.z), 0.98, IRON, n=28, bevel=0.02)
    b.cyl((0, y0 - 0.05, HUB.z), (0, y1 + 0.05, HUB.z), 0.62, CABLE, n=22)
    for k in range(6):
        b.ring((0, y0 - 0.13 - k * 0.065, HUB.z), (0, 1, 0), 0.645 + 0.02 * (k % 2), 0.034, CABLE, 24, 4)
    b.cyl((0, y1 + 0.08, HUB.z), (0, y1, HUB.z), 0.90, OLIVE, n=28, bevel=0.02)
    for k in range(3):
        a = math.radians(30 + 120 * k)
        d = V(math.cos(a), 0, math.sin(a))
        mid = V(0, y1 - 0.035, HUB.z) + d * 0.46
        b.box(mid, (0.72, 0.07, 0.19), ORANGE if k else HAZ, 0.02, r=Matrix.Rotation(-a, 3, "Y"))
        b.cyl(V(0, y1, HUB.z) + d * 0.74, V(0, y1 - 0.10, HUB.z) + d * 0.74, 0.085, STEEL, n=8)
    b.cyl((0, y1, HUB.z), (0, y1 - 0.20, HUB.z), 0.30, BLACK, n=16, bevel=0.03)
    b.cyl((0, y1 - 0.18, HUB.z), (0, y1 - 0.27, HUB.z), 0.14, STEEL, n=8, bevel=0.01)
    b.tube([(0.64, -1.75, HUB.z), (0.80, -1.85, HUB.z - 0.55), (0.62, -1.9, HUB.z - 1.1), (0.75, -1.7, HUB.z - 1.55)],
           0.04, CABLE)  # the loose end
    b.on("hub")


def pin_mesh(b, at, out, lit=True):
    """One pin: a thick steel bar from the socket over the drum's rim, orange collar, bright head."""
    at, out = Vector(at), Vector(out).normalized()
    a, c = at + out * 0.30 + V(0, -0.02, 0), at - out * 0.34 + V(0, -0.10, 0)
    b.cyl(a, c, 0.20, STEEL, n=12, bevel=0.02)
    b.cyl(a, a + out * 0.14, 0.31, ORANGE, n=14, bevel=0.025)
    b.cyl(a + out * 0.14, a + out * 0.24, 0.12, STEEL, n=8, bevel=0.015)
    b.cyl(a.lerp(c, 0.30), a.lerp(c, 0.45), 0.195, IRON, n=12, bevel=0.015)
    b.ring(tuple(a + out * 0.30), (0, 1, 0), 0.085, 0.022, STEEL, 12, 5)
    if lit:  # a lamp on its face: what can be hurt is seen from across the yard
        face = at + out * 0.05 + V(0, -0.24, 0)
        b.cyl(face + V(0, 0.10, 0), face, 0.15, BLACK, n=12, bevel=0.015)
        b.cyl(face, face + V(0, -0.02, 0), 0.105, GLOW, n=12)


def pins(b):
    for i, p in enumerate(PIN_AT):
        pin_mesh(b, p, (p.x, 0, p.z - HUB.z))
        b.on("pin.%d" % (i + 1))


def seg(b, a, c, side, w, d, mat, w2=None, d2=None, bevel=0.05):
    b.beam(a, c, side, w, d, mat, bevel, w2=w2, d2=d2)


def arm(b):
    side = V(1, 0, 0)
    u1, u2 = (EL0 - SH).normalized(), (WR0 - EL0).normalized()
    up1 = u1.cross(side).normalized()
    if up1.z < 0:
        up1 = -up1
    up2 = u2.cross(side).normalized()
    if up2.z < 0:
        up2 = -up2
    # upper arm: twin plates, orange middle, the glowing strip, two rams over it
    b.pin(SH + V(-0.02, 0, 0), side, 0.56, 0.86, IRON, 5)
    seg(b, SH, EL0, side, 0.62, 0.90, OLIVE, 0.52, 0.66)
    seg(b, SH.lerp(EL0, 0.22), SH.lerp(EL0, 0.78), side, 0.68, 0.62, ORANGE, 0.60, 0.50, 0.03)
    for s in (-1, 1):
        b.box(SH.lerp(EL0, 0.5) + side * s * 0.345, (0.025, 0.09, 2.3), GLOW, 0.004,
              r=Vector((0, 0, 1)).rotation_difference(u1).to_matrix())
        b.chips(SH.lerp(EL0, 0.5) + side * s * 0.335, side * s, u1 * 1.1, up1 * 0.24, 12, 0.10)
        b.tube([SH + side * s * 0.22 - up1 * 0.45, SH.lerp(EL0, 0.35) + side * s * 0.22 - up1 * 0.62,
                SH.lerp(EL0, 0.75) + side * s * 0.20 - up1 * 0.52, EL0 + side * s * 0.2 - up1 * 0.45], 0.075, RUBBER, 6)
    b.ram(SH + up1 * 0.85 + u1 * 0.15, EL0 + up1 * 0.62 - u1 * 0.45, 0.19)
    seg(b, EL0 - u1 * 0.5, EL0 + up1 * 0.68 - u1 * 0.45, side, 0.40, 0.36, BLACK, 0.30, 0.26, 0.03)
    for f in (0.35, 0.62):
        b.ring(tuple(SH.lerp(EL0, f)), tuple(u1), 0.50, 0.05, IRON, 20, 5)
    moss(b, SH.lerp(EL0, 0.16) + up1 * 0.45, 0.28, 0.35, 5, 0.09)
    beard(b, SH.lerp(EL0, 0.3) - up1 * 0.42 + side * 0.3, SH.lerp(EL0, 0.6) - up1 * 0.38 + side * 0.3, 7, 0.7)
    b.on("arm.1")
    # forearm
    b.pin(EL0, side, 0.46, 0.92, BLACK, 5)
    seg(b, EL0, EL0.lerp(WR0, 0.62), side, 0.56, 0.66, ORANGE, 0.48, 0.52)
    seg(b, EL0.lerp(WR0, 0.58), WR0, side, 0.38, 0.40, STEEL, 0.36, 0.38, 0.03)
    b.cyl(EL0.lerp(WR0, 0.56), EL0.lerp(WR0, 0.66), 0.40, IRON, n=16, bevel=0.04)
    b.ram(EL0 + up2 * 0.62 + u2 * 0.1, EL0.lerp(WR0, 0.90) + up2 * 0.42, 0.13)
    for s in (-1, 1):
        b.tube([EL0 + side * s * 0.3 + up2 * 0.4, EL0.lerp(WR0, 0.3) + side * s * 0.38 + up2 * 0.34,
                EL0.lerp(WR0, 0.72) + side * s * 0.30 + up2 * 0.30, WR0 + side * s * 0.26 + up2 * 0.22], 0.062, RUBBER, 6)
        b.chips(EL0.lerp(WR0, 0.3) + side * s * 0.285, side * s, u2 * 0.75, up2 * 0.2, 9, 0.09)
    seg(b, EL0.lerp(WR0, 0.12) - up2 * 0.33, EL0.lerp(WR0, 0.5) - up2 * 0.30, side, 0.44, 0.06, HAZ, 0.40, 0.06, 0.012)
    b.on("arm.2")
    # wrist: a rotator drum and the yoke the jaws hang in
    b.pin(WR0, side, 0.30, 0.70, IRON, 4)
    b.cyl(WR0 + V(0, 0, -0.08), WR0 + V(0, 0, -0.42), 0.36, BLACK, n=18, bevel=0.04)
    b.cyl(WR0 + V(0, 0, -0.40), WR0 + V(0, 0, -0.50), 0.44, ORANGE, n=18, bevel=0.025)
    b.hull([WR0 + V(s * x, y, z) for s in (-1, 1) for x, y, z in (
        (0.70, -0.38, -0.46), (0.70, 0.38, -0.46), (0.62, -0.34, -0.66), (0.62, 0.34, -0.66))], BLACK, 0.04)
    b.on("wrist")
    for j, sy in ((0, 1), (1, -1)):  # inner jaw (+Y) and outer (-Y): a trunk lies across them
        piv = JAW[j]
        b.cyl(piv + V(-0.76, 0, 0), piv + V(0.76, 0, 0), 0.12, STEEL, n=10)
        for x in (-0.58, 0.58):
            pts = [piv + V(x, sy * y, z) for y, z in ((0.0, 0.02), (0.30, -0.24), (0.34, -0.68), (0.19, -1.02),
                                                      (-0.14, -1.17))]
            for i in range(4):
                b.beam(pts[i], pts[i + 1], (1, 0, 0), 0.30 - i * 0.035, 0.44 - i * 0.075, STEEL if i == 3 else IRON,
                       0.02, w2=0.30 - (i + 1) * 0.035, d2=0.44 - (i + 1) * 0.075)
            b.pin(piv + V(x, 0, 0), (1, 0, 0), 0.15, 0.28, BLACK, 4)
            b.ram(WR0 + V(x * 0.8, sy * 0.24, -0.30), pts[1] + V(0, sy * 0.06, 0.02), 0.075)
            b.chips(pts[2] + V(x / abs(x) * 0.09, 0, 0), (x, 0, 0), V(0, 0.08, 0.1), V(0, 0.05, -0.12), 3, 0.06)
            b.clump(pts[3] + V(0, -sy * 0.05, 0.02), 0.11, MUD2)
        b.cyl(piv + V(-0.52, sy * 0.36, -0.60), piv + V(0.52, sy * 0.36, -0.60), 0.07, IRON, n=8)
        b.on("claw.L" if j == 0 else "claw.R")


def arm2(b):
    u1, u2 = (EL20 - SH2).normalized(), (END20 - EL20).normalized()
    flat = V(u1.x, u1.y, 0).normalized()
    side = V(-flat.y, flat.x, 0)
    b.pin(SH2, side, 0.30, 0.56, BLACK, 4)
    seg(b, SH2, EL20, side, 0.32, 0.46, OLIVE, 0.28, 0.36, 0.03)
    seg(b, SH2.lerp(EL20, 0.25), SH2.lerp(EL20, 0.75), side, 0.36, 0.30, ORANGE, 0.32, 0.26, 0.02)
    up = u1.cross(side).normalized()
    if up.z < 0:
        up = -up
    b.ram(SH2 + up * 0.45 + u1 * 0.1, EL20 + up * 0.30 - u1 * 0.35, 0.09)
    b.tube([SH2 - up * 0.28, SH2.lerp(EL20, 0.4) - up * 0.40, SH2.lerp(EL20, 0.8) - up * 0.32, EL20 - up * 0.25],
           0.05, RUBBER)
    b.on("arm2.1")
    up = u2.cross(side).normalized()
    if up.y < 0:
        up = -up
    b.pin(EL20, side, 0.24, 0.52, ORANGE, 4)
    seg(b, EL20, END20 - u2 * 0.55, side, 0.26, 0.34, ORANGE, 0.20, 0.24, 0.025)
    b.ram(EL20 + up * 0.34 + u2 * 0.1, EL20.lerp(END20, 0.65) + up * 0.22, 0.065)
    seg(b, EL20.lerp(END20, 0.15) - up * 0.17, EL20.lerp(END20, 0.55) - up * 0.15, side, 0.22, 0.04, HAZ, 0.2, 0.04,
        0.01)
    # the saw: motor box, a toothed disc in the plane of the arm and its swing, a guard
    hubp = END20
    normal = u2.cross(side).normalized()
    b.hull([hubp - u2 * d + side * s * w + normal * t * h for d, w, h in ((0.75, 0.18, 0.18), (0.15, 0.24, 0.16))
            for s in (-1, 1) for t in (-1, 1)], BLACK, 0.03)
    b.cyl(hubp - normal * 0.19, hubp + normal * 0.19, 0.17, IRON, n=14, bevel=0.02)
    b.cyl(hubp - normal * 0.025, hubp + normal * 0.025, 0.74, STEEL, n=28)
    for k in range(20):
        a = 2 * math.pi * k / 20
        d = u2 * math.cos(a) + side * math.sin(a)
        e = normal.cross(d)
        base_ = hubp + d * 0.72
        b.mesh([base_ - e * 0.08 + normal * 0.03, base_ - e * 0.08 - normal * 0.03, base_ + e * 0.08,
                base_ + d * 0.19 + e * 0.05], [(0, 1, 2), (0, 3, 1), (1, 3, 2), (0, 2, 3)], IRON, flat=True)
    b.ring(tuple(hubp), tuple(normal), 0.30, 0.03, IRON, 20, 5)
    # the eye the chain is made fast to
    b.ring(tuple(hubp - u2 * 0.62 + normal * 0.24), tuple(side), 0.14, 0.045, IRON, 14, 6)
    b.on("arm2.2")


def exhausts(b):
    for s, key in ((1, "L"), (-1, "R")):
        p = EXH[key]
        top = p + V(s * 0.18, 0.28, 1.45)
        b.tube([p + V(0, 0, -0.25), p + V(s * 0.05, 0.12, 0.45), p + V(s * 0.15, 0.25, 1.0), top], 0.22, RUST, n=10)
        b.cyl(top + V(0, 0, -0.30), top + V(s * 0.01, 0.01, 0.12), 0.27, IRON, n=14, bevel=0.03)
        b.cyl(top + V(0, 0, 0.115), top + V(s * 0.01, 0.01, 0.125), 0.19, BLACK, n=14)
        b.ring(tuple(p + V(s * 0.03, 0.08, 0.30)), (0, 0.25, 1), 0.245, 0.04, IRON, 18, 5)
        b.ring(tuple(p + V(s * 0.13, 0.22, 0.90)), (s * 0.15, 0.2, 1), 0.245, 0.04, IRON, 18, 5)
        b.on("exhaust." + key)


def build():
    b = F.Build(NAME, seed=57)
    J, P = joints()
    base(b)
    turret(b)
    body(b)
    head(b)
    hub(b)
    pins(b)
    arm(b)
    arm2(b)
    exhausts(b)
    return b, J, P


def make_rig(mesh, J, parent):
    arm_ = bpy.data.armatures.new(NAME + "Rig")
    rig = bpy.data.objects.new(NAME + "Rig", arm_)
    bpy.context.scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    for bone, head_ in J.items():
        eb = arm_.edit_bones.new(bone)
        eb.head, eb.tail = head_, (head_[0], head_[1], head_[2] + 0.3)
        # the muzzle's +Z (in the game) runs along what the claw holds: across the machine
        eb.roll = math.radians(90) if bone == "muzzle" else 0.0
    for bone, p in parent.items():
        arm_.edit_bones[bone].parent = arm_.edit_bones[p]
    bpy.ops.object.mode_set(mode="OBJECT")
    mesh.parent = rig
    mesh.modifiers.new("Armature", "ARMATURE").object = rig
    for pb in rig.pose.bones:
        pb.rotation_mode = "QUATERNION"
    return rig


def run_boss(out, shown, want_stills):
    import harvester_clips as C
    b, J, parent = build()
    b.bake_parts()
    mesh = F.join(list(b.P.parts), NAME)
    tris = F.tri_count(mesh.data)
    co = [v.co for v in mesh.data.vertices]
    size = [(min(v[i] for v in co), max(v[i] for v in co)) for i in range(3)]
    rig = make_rig(mesh, J, parent)
    clips = C.clips(shown)
    F.write_clips(rig, clips, [])
    path = os.path.join(F.MODELS, NAME + ".glb")
    F.export_skinned(path)
    print("BOSS %s triangles %d bones %d, x %.2f..%.2f y %.2f..%.2f z %.3f..%.2f, %d bytes, clips %s"
          % (NAME, tris, len(J), *size[0], *size[1], *size[2], os.path.getsize(path),
             ",".join(c.name for c in clips)))
    assert tris < TRIS
    if out:
        C.preview(rig, mesh, clips, out, want_stills)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []

    def arg(name, default=None):
        return args[args.index(name) + 1] if name in args else default
    out = arg("--preview")
    out = os.path.abspath(out) if out else None
    shown = [c for c in arg("--clips", "").split(",") if c]
    only = arg("--only", "")
    if only != "props":
        run_boss(out, shown, "--stills" in args)
    if only != "boss" and os.path.exists(os.path.join(F.HERE, "harvester_props.py")):
        import harvester_props as P
        P.run(out)
