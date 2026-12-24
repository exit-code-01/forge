"""Small places off the path at the dam, and what lies in sight on the crest (Location 3).

Run:  blender -b --factory-startup -P tools/blender/build_dam_places.py -- <out dir> [names...]     (project-authored, CC0)

Each has its origin at the bottom centre and its front toward -Y (engine +Z); assets/scripts/spillway_places.lua
sets them on the ground. Their triangles are the colliders, so what is small and loose lies close to the ground.
"""
import json
import math
import os
import random
import sys

from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_dam_story as st  # noqa: E402
from build_dam_story import AMBER, CANVAS, HULL, OXIDE, PALE, PAPER, PLANK, POST, Rx, Ry, Rz, WHITE, WOOL, bo, cloth, cup, kit, lantern, tube  # noqa: E402
from build_outdoor import CORR, DAM, DARK, METAL, ORANGE, RUBBER, RUST, STEEL  # noqa: E402

V = Vector
RED = "pbr_painted_metal.red"


def stone(p, x, y, z, sx, sy, sz, r):
    p.box((x, y, z + sz / 2), (sx, sy, sz), "rock_mid", min(sx, sy, sz) * 0.28, 2, Rz(r.uniform(-25, 25)) @ Rx(r.uniform(-6, 6)))


def crate(p, x, y, z, s, turn, mat=PLANK, h=None):
    h, R = h or s, Rz(turn)
    g = lambda a, b, c: V((x, y, z)) + R @ V((a, b, c))
    for k in range(4):
        w = h / 4
        for side in (-1, 1):
            p.box(g(0, side * (s / 2 - 0.012), w * (k + 0.5)), (s, 0.024, w - 0.012), mat, 0.004, 1, R)
            p.box(g(side * (s / 2 - 0.012), 0, w * (k + 0.5)), (0.024, s - 0.05, w - 0.012), mat, 0.004, 1, R)
    for a in (-1, 1):
        for b in (-1, 1):
            p.box(g(a * (s / 2 + 0.006), b * (s / 2 + 0.006), h / 2), (0.05, 0.05, h + 0.02), POST, 0.004, 1, R)
    return g


def flask(p, x, y, z, turn=0):
    p.cyl((x, y, z), (x, y, z + 0.17), 0.045, "pbr_painted_metal.green" if "pbr_painted_metal.green" in kit.MATS else OXIDE, n=16)
    p.cyl((x, y, z + 0.17), (x, y, z + 0.20), 0.045, METAL, r2=0.030, n=16)
    p.cyl((x, y, z + 0.20), (x, y, z + 0.245), 0.032, STEEL, n=14)


def coil(p, x, y, z, R, turns, r, mat):
    for k in range(turns):
        p.ring((x + 0.012 * (k % 3 - 1), y + 0.01 * (k % 2), z + r + k * r * 1.5), (0.03 * (k % 2), 0.02, 1), R - 0.012 * (k % 2), r, mat, 22, 6)


def lookout():  # a plank on two stones at the cliff's edge, a flask still standing on a box
    p, r = bo.Prop("spl_lookout"), random.Random(5)
    stone(p, -0.72, 0, 0, 0.42, 0.46, 0.40, r)
    stone(p, 0.70, 0.02, 0, 0.46, 0.42, 0.40, r)
    p.box((0, 0, 0.43), (2.0, 0.34, 0.05), PLANK, 0.008, 1, Ry(0.8) @ Rz(1.5))
    cloth(p, lambda u, v: (0.42 + 0.44 * u, -0.17 + 0.36 * v, 0.505 + 0.012 * math.sin(5 * u + 3 * v) - (0.30 * max(0, 0.18 - v) / 0.18 if v < 0.18 else 0)), 10, 10, WOOL, 0.035)
    crate(p, -1.42, -0.05, 0, 0.42, 12, h=0.40)
    p.box((-1.42, -0.05, 0.41), (0.46, 0.46, 0.024), PLANK, 0.004, 1, Rz(12))
    flask(p, -1.50, 0.02, 0.422)
    cup(p, -1.34, -0.08, 0.422, METAL)
    lantern(p, 1.30, 0.16, 0.0, "spl_pane")
    p.box((-0.15, 0.02, 0.468), (0.20, 0.15, 0.018), PAPER, 0.003, 1, Rz(18))
    for k in range(7):  # a small cairn beside it
        stone(p, 1.72 + r.uniform(-.05, .05) * (1 - k / 8), 0.30 + r.uniform(-.05, .05), 0.085 * k, 0.34 - 0.034 * k, 0.30 - 0.03 * k, 0.095, r)
    return p.build()


def skiff():  # drawn up on the shingle, left to lie: oars, a rope, water in the bilge
    p = bo.Prop("spl_skiff")
    L, hull = st.boat_hull(p, False)
    for t in (0.10, 0.80):
        q = hull(t, 0.66, 1)
        p.box((-L / 2 + L * t, 0, q.z), (0.30, 2 * q.y - 0.03, 0.03), PLANK, 0.004, 1)
    for s in (-1, 1):  # oars, shipped
        a, b = V((-1.75, 0.20 * s, 0.60)), V((1.35, 0.34 * s, 0.70))
        p.cyl(a, b, 0.022, PALE, n=10)
        p.box(a + (a - b).normalized() * 0.28, (0.62, 0.13, 0.018), PALE, 0.006, 1, Rz(2.5 * s))
        q = hull(0.42, 1.0, s, 0.02)
        p.ring(q + V((0, 0, 0.07)), (1, 0, 0), 0.045, 0.008, STEEL, 14, 5)
    coil(p, 1.35, 0.02, 0.46, 0.17, 5, 0.013, CANVAS)
    pts = [hull(0.98, 1.0, 1) + V((0, 0, 0.02)), V((2.75, -0.10, 0.42)), V((3.15, -0.22, 0.06)), V((3.7, -0.1, 0.03)), V((4.2, -0.35, 0.03))]
    tube(p, pts, 0.014, CANVAS, 6)  # the painter, to a stake
    p.cyl((4.2, -0.35, -0.3), (4.27, -0.36, 0.42), 0.035, POST, n=8)
    p.lathe([(0, 0.0), (0.12, 0.0), (0.14, 0.22), (0.128, 0.22), (0.115, 0.02), (0, 0.02)], METAL, at=(-0.35, 0.1, 0.20), n=18)
    ob = p.build()  # bow up the beach, a little on one side, its keel in the shingle
    ob.data.transform(Matrix.Translation((0, 0, -0.10)) @ Matrix.Rotation(math.radians(-5.5), 4, "Y") @ Matrix.Rotation(math.radians(5), 4, "X"))
    return ob


def wheel(p, at, rot, R):
    g = lambda a, b, c: V(at) + rot @ V((a, b, c))
    n = rot @ V((0, 1, 0))
    p.ring(at, n, R, 0.032, PLANK, 28, 6)
    p.ring(at, n, R + 0.028, 0.012, RUST, 28, 5)
    p.cyl(g(0, -0.09, 0), g(0, 0.09, 0), 0.055, POST, n=12)
    for k in range(10):
        a = math.pi * k / 5
        p.beam(g(0.05 * math.cos(a), 0, 0.05 * math.sin(a)), g(R * math.cos(a), 0, R * math.sin(a)), 0.026, PLANK)


def handcart():  # a hand cart on one wheel; the other lies where it came off, the load beside it
    p, r = bo.Prop("spl_handcart"), random.Random(9)
    tilt = Rx(21) @ Ry(-4)
    o = V((0, 0, 0.60))
    g = lambda a, b, c: o + tilt @ V((a, b, c))
    for k in range(6):
        p.box(g(0, -0.40 + 0.16 * k, 0), (1.55, 0.15, 0.028), PLANK if k != 3 else PALE, 0.004, 1, tilt)
    for s in (-1, 1):
        for k in range(2):
            p.box(g(0, s * 0.485, 0.09 + 0.15 * k), (1.55, 0.024, 0.14), HULL, 0.004, 1, tilt)
        p.beam(g(-0.75, s * 0.42, -0.04), g(1.85, s * 0.34, -0.10), 0.055, PLANK)
        for x in (-0.70, 0.0, 0.70):
            p.box(g(x, s * 0.505, 0.13), (0.045, 0.03, 0.36), RUST, 0.003, 1, tilt)
    p.box(g(-0.77, 0, 0.12), (0.024, 0.95, 0.22), HULL, 0.004, 1, tilt)
    p.cyl(g(0, -0.72, -0.14), g(0, 0.72, -0.14), 0.026, RUST, n=10)
    wheel(p, g(0, -0.62, -0.14), tilt, 0.40)
    wheel(p, (-0.95, 1.05, 0.10), Rx(82) @ Rz(20), 0.40)
    crate(p, 1.05, 1.15, 0.0, 0.46, 31)
    p.box((1.55, 0.75, 0.015), (0.50, 0.44, 0.024), PLANK, 0.004, 1, Rz(-20))
    for k in range(5):  # insulators that rolled out
        x, y = 0.25 + 0.21 * k + r.uniform(-.06, .06), 1.0 + r.uniform(-.25, .25)
        p.lathe([(0.0, 0), (0.045, 0), (0.06, 0.03), (0.035, 0.05), (0.055, 0.08), (0.03, 0.10), (0.02, 0.13), (0, 0.13)], WHITE, (math.cos(k * 2.1), math.sin(k * 2.1), 0.12), (x, y, 0.05), 14)
    return p.build()


def lineman():  # a pole with three insulators, its box open, wires hanging out; a short ladder against it
    p = bo.Prop("spl_lineman")
    p.cyl((0, 0, -0.5), (0.05, 0, 5.4), 0.115, POST, r2=0.085, n=14)
    p.beam((-0.95, 0.02, 4.85), (1.05, 0.02, 4.92), 0.10, POST, 0.09)
    p.beam((-0.55, 0.02, 4.86), (0.03, 0.02, 4.35), 0.035, RUST)
    p.beam((0.62, 0.02, 4.90), (0.04, 0.02, 4.35), 0.035, RUST)
    for x in (-0.85, 0.35, 0.92):
        p.cyl((x, 0.02, 4.92), (x, 0.02, 5.06), 0.012, STEEL, n=8)
        p.lathe([(0.0, 0), (0.05, 0), (0.068, 0.04), (0.04, 0.06), (0.062, 0.10), (0.03, 0.13), (0, 0.13)], WHITE, at=(x, 0.02, 5.02), n=14)
    for x, y, z in ((-0.85, 0.7, 3.1), (0.92, -0.5, 1.9)):  # torn lines
        a = V((x, 0.02, 5.08))
        pts = [a.lerp(V((x * 1.1, y, z)), t) + V((0, 0, -0.7 * math.sin(math.pi * t) * (1 - t))) for t in [k / 8 for k in range(9)]]
        tube(p, pts, 0.010, RUBBER, 5)
    for a in (-1, 1):  # the box
        p.box((a * 0.21, -0.21, 1.42), (0.02, 0.20, 0.62), OXIDE, 0.004, 1)
        p.box((0, -0.21, 1.42 + a * 0.30), (0.44, 0.20, 0.02), OXIDE, 0.004, 1)
    p.box((0, -0.12, 1.42), (0.44, 0.02, 0.62), "spl_dark", 0.0)
    p.box((0.36, -0.44, 1.42), (0.02, 0.42, 0.60), OXIDE, 0.006, 1, Rz(-38))
    for k in range(4):
        x = -0.13 + 0.09 * k
        p.box((x, -0.15, 1.56), (0.06, 0.05, 0.14), WHITE if k % 2 else DARK, 0.006, 1)
        pts = [V((x, -0.17, 1.48)), V((x, -0.25, 1.30)), V((x + 0.03, -0.35, 1.15 - 0.06 * k)), V((x + 0.05 * (k - 1), -0.36, 0.86 - 0.13 * k))]
        tube(p, pts, 0.008, (RED, RUBBER, "pbr_painted_metal.yellow" if "pbr_painted_metal.yellow" in kit.MATS else ORANGE, RUBBER)[k], 5)
    for s in (-1, 1):  # the ladder
        p.beam((0.75 + 0.21 * s, 0.95, 0.0), (0.16 + 0.17 * s, 0.13, 3.1), 0.05, PALE)
    for k in range(9):
        t = (k + 0.7) / 9.6
        c = V((0.75, 0.95, 0)).lerp(V((0.16, 0.13, 3.1)), t)
        w = 0.21 - 0.04 * t
        p.cyl(c + V((-w, 0, 0)), c + V((w, 0, 0)), 0.018, PALE, n=8)
    coil(p, -0.85, -0.45, 0, 0.26, 6, 0.016, RUBBER)
    return p.build()


def shelter():  # sheets of iron on poles against the rock, a bed roll, a lamp made of a jar; open toward -Y
    p, r = bo.Prop("spl_shelter"), random.Random(3)
    for x in (-1.35, 0.0, 1.35):
        p.beam((x, -0.95, 0), (x + r.uniform(-.05, .05), -0.92, 1.92), 0.08, POST)
        p.beam((x, -1.05, 1.88), (x, 1.05, 1.42), 0.07, POST)
        p.beam((x, 0.92, 0), (x, 0.92, 1.46), 0.07, POST)
    p.beam((-1.50, -0.93, 1.96), (1.50, -0.93, 1.92), 0.08, POST)
    for k in range(4):  # the roof
        x = -1.23 + 0.82 * k
        p.box((x, 0, 1.72 + 0.014 * (k % 2)), (0.88, 2.35, 0.022), CORR if k != 2 else RUST, 0.0, 1, Rx(-12.4) @ Rz(r.uniform(-1.6, 1.6)))
    for k in range(3):  # and the windward side
        p.box((1.40, -0.62 + 0.62 * k, 0.80), (0.022, 0.66, 1.55), CORR if k != 1 else HULL, 0.0, 1, Rx(r.uniform(-2, 2)))
    for k in range(5):  # a floor of boards
        p.box((-0.10, -0.62 + 0.30 * k, 0.05), (2.5, 0.27, 0.035), PLANK if k % 3 else PALE, 0.004, 1, Rz(r.uniform(-1, 1)))
    cloth(p, lambda u, v: (-1.05 + 1.85 * u, 0.02 + 0.66 * v, 0.17 + 0.022 * math.sin(9 * u + 4 * v) + 0.03 * math.sin(math.pi * v)), 16, 8, WOOL, 0.09)
    p.cyl((-1.15, 0.05, 0.24), (-1.15, 0.68, 0.24), 0.115, CANVAS, n=16)
    crate(p, 0.98, -0.45, 0.07, 0.40, -8, h=0.36)
    p.box((0.98, -0.45, 0.44), (0.44, 0.44, 0.022), PLANK, 0.004, 1, Rz(-8))
    lantern(p, 1.06, -0.38, 0.45)
    cup(p, 0.86, -0.52, 0.45, METAL)
    p.box((0.95, -0.60, 0.457), (0.13, 0.10, 0.012), PAPER, 0.002, 1, Rz(30))
    for k in range(6):  # a ring of stones, old ash
        a = k * math.pi / 3
        stone(p, -1.75 + 0.30 * math.cos(a), -1.45 + 0.30 * math.sin(a), -0.02, 0.22, 0.17, 0.15, r)
    p.cyl((-1.75, -1.45, 0.0), (-1.75, -1.45, 0.035), 0.24, "spl_dark", n=14)
    for a, b in (((-1.95, -1.55, 0.05), (-1.58, -1.38, 0.10)), ((-1.70, -1.65, 0.05), (-1.80, -1.25, 0.09))):
        p.cyl(a, b, 0.03, "spl_dark", n=7)
    return p.build()


def rod():  # somebody fished in the race: a crate to sit on, the rod in a fork, a pail
    p, r = bo.Prop("spl_rod"), random.Random(2)
    crate(p, 0, 0.1, 0, 0.42, 14, h=0.38)
    p.box((0, 0.1, 0.39), (0.46, 0.46, 0.024), PLANK, 0.004, 1, Rz(14))
    p.box((0.02, 0.1, 0.415), (0.34, 0.30, 0.03), WOOL, 0.012, 2, Rz(20))
    p.lathe([(0, 0.0), (0.12, 0.0), (0.145, 0.25), (0.132, 0.25), (0.115, 0.02), (0, 0.02)], METAL, at=(0.52, -0.05, 0), n=20)
    p.lathe([(0, 0.12), (0.12, 0.12)], "spl_dark", at=(0.52, -0.05, 0), n=18)
    p.beam((-0.42, -0.48, -0.1), (-0.40, -0.50, 0.55), 0.035, POST)
    for s in (-1, 1):
        p.beam((-0.40, -0.50, 0.52), (-0.40 + 0.09 * s, -0.51, 0.68), 0.022, POST)
    a, b = V((-0.36, 0.35, 0.16)), V((-0.46, -2.45, 1.75))
    pts = [a.lerp(b, t) + V((0, 0, -0.16 * t * t)) for t in (0, 0.35, 0.6, 0.8, 1.0)]
    for k, (q, w) in enumerate(zip(pts, pts[1:])):
        p.cyl(q, w, 0.015 - 0.003 * k, PALE, r2=0.012 - 0.003 * k, n=8)
    p.cyl(a + V((0.03, -0.35, 0.18)), a + V((0.08, -0.35, 0.18)), 0.045, STEEL, n=14)
    tube(p, [pts[-1], pts[-1] + V((-0.02, -0.06, -0.7)), pts[-1] + V((-0.01, -0.10, -1.35))], 0.003, WHITE, 4)
    p.lathe([(0, 0), (0.03, 0.03), (0.022, 0.08), (0, 0.10)], RED, at=pts[-1] + V((-0.01, -0.10, -1.42)), n=10)
    return p.build()


def cache():  # three boxes under a tarpaulin that has slipped off one of them
    p, r = bo.Prop("spl_cache"), random.Random(6)
    crate(p, -0.55, 0.15, 0, 0.72, 4)
    crate(p, 0.28, 0.22, 0, 0.72, -5)
    crate(p, 1.12, -0.10, 0, 0.62, 21)
    crate(p, -0.18, 0.20, 0.73, 0.56, 13)

    def tarp(u, v):
        x, y = -1.30 + 2.02 * u, -0.72 + 1.80 * v
        z = 0.02
        for cx, cy, hx, hy, top in ((-0.55, 0.15, 0.43, 0.43, 0.79), (0.28, 0.22, 0.43, 0.43, 0.79), (-0.18, 0.20, 0.36, 0.36, 1.36)):
            out = math.hypot(max(abs(x - cx) - hx, 0), max(abs(y - cy) - hy, 0))  # it hangs steep from the edges and spreads at the foot
            fall = min(out / (0.13 + 0.09 * top), 1.0)
            z = max(z, top * (1 - fall) ** 0.55 if fall < 0.8 else top * 0.41 * (1 - fall) / 0.2)
        return (x, y, z + 0.02 + 0.018 * math.sin(9 * u + 5 * math.sin(6 * v)) * (1 if z < 0.7 else 0.4))
    cloth(p, tarp, 42, 38, CANVAS, 0.012)
    for x, y in ((-1.12, -0.42), (-1.15, 0.85), (0.60, -0.46)):
        stone(p, x, y, 0.02, 0.26, 0.22, 0.17, r)
    return p.build()


def trolley():  # the gate hoist's travelling trolley: it has jumped its rail and lies on its side, its chain run out
    p, r = bo.Prop("spl_trolley"), random.Random(11)
    R = Ry(64) @ Rz(0)
    o = V((0, 0, 0.62))
    g = lambda a, b, c: o + R @ V((a, b, c))
    for s in (-1, 1):  # two cheeks with a wheel at each end
        p.box(g(0, s * 0.34, 0), (1.30, 0.035, 0.34), ORANGE, 0.012, 1, R)
        for x in (-0.46, 0.46):
            c = g(x, s * 0.34, 0.10)
            n = R @ V((0, s, 0))
            p.cyl(c - n * 0.09, c - n * 0.02, 0.17, STEEL, n=22)
            p.cyl(c - n * 0.12, c - n * 0.09, 0.205, STEEL, n=22)
            p.cyl(c, c + n * 0.05, 0.05, DARK, n=10)
    for x in (-0.55, 0.55):
        p.cyl(g(x, -0.34, -0.10), g(x, 0.34, -0.10), 0.035, STEEL, n=12)
    p.cyl(g(0, -0.30, -0.02), g(0, 0.30, -0.02), 0.155, ORANGE, n=22)  # the drum
    for k in range(9):
        p.ring(g(0, -0.24 + 0.055 * k, -0.02), R @ V((0, 1, 0)), 0.165, 0.016, RUST, 20, 5)
    p.cyl(g(0, 0.36, -0.02), g(0, 0.70, -0.02), 0.13, OXIDE, n=20)  # the motor
    for k in range(6):
        p.cyl(g(0, 0.42 + 0.045 * k, -0.02), g(0, 0.435 + 0.045 * k, -0.02), 0.150, OXIDE, n=20)
    pts = [g(0.16, 0.05, -0.05), V((0.15, -0.55, 0.42)), V((0.05, -0.80, 0.06)), V((-0.30, -1.02, 0.03)), V((-0.72, -0.92, 0.03)), V((-0.98, -1.18, 0.03)), V((-1.35, -1.12, 0.03)), V((-1.62, -1.38, 0.03))]
    n = 0
    for a, b in zip(pts, pts[1:]):  # its chain, link by link
        d = b - a
        for k in range(max(1, round(d.length / 0.058))):
            c = a + d * (k + 0.5) / max(1, round(d.length / 0.058))
            side = d.cross(V((0, 0, 1))).normalized() if n % 2 else V((0, 0, 1))
            p.ring(c, side if side.length else V((0, 0, 1)), 0.030, 0.0085, STEEL, 9, 4)
            n += 1
    h = pts[-1] + V((-0.10, -0.02, 0.03))  # the hook
    for k in range(9):
        a0, a1 = math.radians(-60 + 32 * k), math.radians(-60 + 32 * (k + 1))
        p.cyl(h + V((0.09 * math.cos(a0) - 0.06, 0.09 * math.sin(a0), 0)), h + V((0.09 * math.cos(a1) - 0.06, 0.09 * math.sin(a1), 0)), 0.024 - 0.0012 * k, RED, n=8)
    for x, y, q in ((0.95, -0.72, 0.13), (1.22, -0.35, 0.09), (-0.55, -0.45, 0.07)):  # gears off the shaft
        p.cyl((x, y, 0.0), (x, y, 0.045), q, STEEL, n=20)
        p.cyl((x, y, 0.045), (x, y, 0.07), q * 0.35, DARK, n=12)
        for k in range(14):
            a = 2 * math.pi * k / 14
            p.box((x + q * 1.04 * math.cos(a), y + q * 1.04 * math.sin(a), 0.022), (0.03, 0.022, 0.044), STEEL, 0.0, 1, Rz(math.degrees(a)))
    for k in range(10):
        a, d = r.uniform(0, 6.28), r.uniform(0.8, 1.5)
        p.cyl((d * math.cos(a), -0.3 + d * 0.7 * math.sin(a), 0), (d * math.cos(a), -0.3 + d * 0.7 * math.sin(a), 0.022), 0.022, DARK, n=6)
    p.cyl((0.55, -0.55, 0.002), (0.55, -0.55, 0.006), 0.42, "spl_dark", n=22)  # what ran out of the gear box
    return p.build()


def chest():  # a fitter's chest, lid up, two drawers out, his things on a cloth in front
    p = bo.Prop("spl_chest")
    w, d, h = 0.92, 0.46, 0.62
    for s in (-1, 1):
        p.box((s * (w / 2 - 0.012), 0, 0.10 + h / 2), (0.024, d, h), RED, 0.006, 1)
        p.box((s * (w / 2 - 0.10), 0, 0.05), (0.07, d - 0.06, 0.10), DARK, 0.006, 1)
    p.box((0, d / 2 - 0.012, 0.10 + h / 2), (w, 0.024, h), RED, 0.006, 1)
    p.box((0, 0, 0.115), (w - 0.03, d - 0.03, 0.024), RED, 0.0)
    p.box((0, 0, 0.55), (w - 0.05, d - 0.05, 0.02), DARK, 0.0)  # the tray
    for k, out in enumerate((0.0, 0.20, 0.0, 0.11)):
        z = 0.17 + 0.105 * k - 0.0
        y = -d / 2 - out
        p.box((0, y + 0.010, z + 0.045), (w - 0.06, 0.022, 0.092), RED, 0.005, 1)
        p.box((0, y - 0.012, z + 0.060), (0.30, 0.018, 0.018), STEEL, 0.004, 1)
        if out:
            p.box((0, y + 0.02 + out / 2 + 0.02, z + 0.01), (w - 0.08, out + 0.04, 0.012), DARK, 0.0)
            for s in (-1, 1):
                p.box((s * (w / 2 - 0.045), y + 0.02 + out / 2 + 0.02, z + 0.045), (0.010, out + 0.04, 0.075), DARK, 0.0)
    lid = Rx(72)
    c = V((0, d / 2, 0.10 + h))
    p.box(c + lid @ V((0, -d / 2, 0.015)), (w, d, 0.030), RED, 0.008, 1, lid)
    p.box(c + lid @ V((0, -d + 0.01, -0.02)), (w, 0.02, 0.07), RED, 0.004, 1, lid)
    for k in range(5):  # in the tray
        p.cyl((-0.34 + 0.13 * k, -0.13, 0.575), (-0.30 + 0.13 * k, 0.12, 0.575), 0.014, (STEEL, ORANGE, STEEL, RED, STEEL)[k], n=8)
    cloth(p, lambda u, v: (-0.62 + 1.15 * u, -1.05 + 0.62 * v, 0.022 + 0.008 * math.sin(8 * u) * math.sin(7 * v)), 10, 6, CANVAS, 0.012)
    for k in range(6):  # spanners, by size
        x, l = -0.48 + 0.16 * k, 0.34 - 0.035 * k
        p.box((x, -0.74, 0.042), (0.022, l, 0.012), STEEL, 0.0)
        for s in (-1, 1):
            p.cyl((x, -0.74 + s * l / 2, 0.034), (x, -0.74 + s * l / 2, 0.050), 0.028 - 0.002 * k, STEEL, n=10)
    p.cyl((0.72, -0.35, 0), (0.72, -0.35, 0.21), 0.07, "pbr_painted_metal.yellow" if "pbr_painted_metal.yellow" in kit.MATS else ORANGE, n=16)  # an oil can
    p.cyl((0.72, -0.35, 0.21), (0.72, -0.35, 0.27), 0.07, STEEL, r2=0.015, n=16)
    p.cyl((0.72, -0.35, 0.27), (0.66, -0.47, 0.40), 0.010, STEEL, n=8)
    return p.build()


def fence(name, seed, down=False):  # 3 m of an old fence: concrete posts with bent heads, wire between; origin at the first post
    p, r = bo.Prop(name), random.Random(seed)
    lean = V((r.uniform(-.03, .03), r.uniform(-.05, .05), 0))
    p.box((0, 0, 1.05), (0.13, 0.13, 2.7), DAM, 0.012, 1, Rx(r.uniform(-2, 2)) @ Ry(r.uniform(-1.5, 1.5)))
    p.beam((0, 0, 2.36), (0, -0.34, 2.72), 0.10, DAM)
    lines = [(0.0, 0.22 + 0.27 * k) for k in range(8)] + [(-0.12, 2.50), (-0.24, 2.62), (-0.33, 2.72)]
    for i, (y, z) in enumerate(lines):
        sag = r.uniform(0.02, 0.07) if not (down and i in (2, 5)) else 0.45
        n = 12
        pts = [V((3.0 * k / n, y, z - sag * math.sin(math.pi * k / n))) + lean * math.sin(math.pi * k / n) for k in range(n + 1)]
        for a, b in zip(pts, pts[1:]):
            p.beam(a, b, 0.0095, RUST)
        for k in range(22):
            t = (k + r.uniform(.2, .8)) / 22
            c = V((3.0 * t, y, z - sag * math.sin(math.pi * t))) + lean * math.sin(math.pi * t)
            p.beam(c + V((-0.02, -0.02, 0.022)), c + V((0.02, 0.02, -0.022)), 0.007, RUST)
    for k in range(1, 6):  # upright wires that keep them apart
        x = 0.5 * k + r.uniform(-.06, .06)
        p.beam((x, 0, 0.12), (x + r.uniform(-.03, .03), 0, 2.16), 0.0075, RUST)
    if seed == 1:  # a plate that has lost its writing
        p.box((1.55, -0.02, 1.42), (0.56, 0.006, 0.40), WHITE, 0.0, 1, Ry(5))
        p.box((1.55, -0.026, 1.42), (0.48, 0.006, 0.07), RED, 0.0, 1, Ry(5))
    return p.build()


ALL = {"spl_lookout": lookout, "spl_skiff": skiff, "spl_handcart": handcart, "spl_lineman": lineman, "spl_shelter": shelter, "spl_rod": rod, "spl_cache": cache,
       "spl_trolley": trolley, "spl_chest": chest, "spl_fence_a": lambda: fence("spl_fence_a", 1), "spl_fence_b": lambda: fence("spl_fence_b", 2, True)}


if __name__ == "__main__" and "--" in sys.argv:
    argv = sys.argv[sys.argv.index("--") + 1:]
    for name in argv[1:] or ALL:
        bo.reset()
        ob = ALL[name]()
        kit.export(ob, os.path.join(argv[0], name + ".glb"))
        ob.data.calc_loop_triangles()
        print("OUT", json.dumps([name, len(ob.data.loop_triangles), [m.name for m in ob.data.materials]]), flush=True)
