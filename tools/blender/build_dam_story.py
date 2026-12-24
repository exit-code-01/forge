"""What the dam's crew left behind (Location 3): a watch post, a boat half repaired, a cut cable, lamps on a line.

Run:  blender -b --factory-startup -P tools/blender/build_dam_story.py -- <out dir> [names...]     (project-authored, CC0)

The story, without a word of text: they cut the relay to lock KEEPER in, painted over every lamp it could look
through, jammed the gates open so that it could not hold the water back, watched for 47 days, and left in a hurry.

spl_trunk, spl_lines and spl_hut_kit are authored in engine WORLD coordinates around (800, 0, 0). The others have
their origin at the bottom centre and their front toward -Y (engine +Z).
"""
import json
import math
import os
import random
import sys

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_kit as kit  # noqa: E402
import build_dam as bd  # noqa: E402
import build_outdoor as bo  # noqa: E402
from build_outdoor import CORR, DAM, DARK, HAZ, METAL, OLIVE, ORANGE, PAINT, RUBBER, RUST, STEEL  # noqa: E402

POST, PLANK, PALE, HULL, WOOL, CANVAS, OXIDE = "pbr_wood_end", "spl_planks", "spl_planks.new", "spl_planks.blue", "spl_blanket", "pbr_wall_plaster.canvas", bd.OXIDE
WHITE, PAPER, AMBER, BULB = "pbr_painted_metal.white", "spl_paper", "spl_amber_dim", "spl_bulb"
kit.MATS.update({"rock_mid": ((0.47, 0.42, 0.37), 0.95, 0.0, 1.0, None), "spl_marks": ((0.6, 0.6, 0.6), 1.0, 0.0, 1.0, None),
                 PLANK: ((0.40, 0.36, 0.30), 0.9, 0.0, 0.8, None), PALE: ((0.62, 0.50, 0.34), 0.85, 0.0, 0.8, None), HULL: ((0.16, 0.24, 0.27), 0.7, 0.0, 0.8, None),
                 WOOL: ((0.42, 0.40, 0.36), 1.0, 0.0, 0.9, None), CANVAS: ((0.30, 0.31, 0.22), 1.0, 0.0, 1.0, None), PAPER: ((0.62, 0.59, 0.50), 1.0, 0.0, 1.0, None),
                 AMBER: ((0.35, 0.17, 0.03), 0.4, 0.0, 1.0, (0.35, 0.14, 0.01)), BULB: ((1.0, 0.86, 0.66), 0.4, 0.0, 1.0, (1.0, 0.62, 0.28))})
Rz = lambda deg: Matrix.Rotation(math.radians(deg), 3, "Z")
Ry = lambda deg: Matrix.Rotation(math.radians(deg), 3, "Y")
Rx = lambda deg: Matrix.Rotation(math.radians(deg), 3, "X")


def cloth(p, f, nu, nv, mat, thick=0.02):
    """A sheet z = f(u, v) -> point, with a back side."""
    top = [Vector(f(u / nu, v / nv)) for u in range(nu + 1) for v in range(nv + 1)]
    m = len(top)
    faces = []
    for u in range(nu):
        for v in range(nv):
            a, b = u * (nv + 1) + v, (u + 1) * (nv + 1) + v
            faces += [(a, b, b + 1, a + 1), (a + m, a + 1 + m, b + 1 + m, b + m)]
    rim = [v for v in range(nv)] + [u * (nv + 1) + nv for u in range(nu)] + [nu * (nv + 1) + v for v in range(nv, 0, -1)] + [u * (nv + 1) for u in range(nu, 0, -1)]
    for a, b in zip(rim, rim[1:] + rim[:1]):
        faces.append((a, b, b + m, a + m))
    return p.mesh(top + [q - Vector((0, 0, thick)) for q in top], faces, mat)


def tube(p, pts, r, mat, n=8):
    for a, b in zip(pts, pts[1:]):
        p.cyl(a, b, r, mat, n=n)


def sandbags(p, r, x0, x1, y, rows, turn=0.0, base=0.0):
    n = round((x1 - x0) / 0.52)
    for row in range(rows):
        for k in range(n - (row % 2)):
            x = x0 + (k + 0.5 + 0.5 * (row % 2)) * (x1 - x0) / n
            c = Rz(turn) @ Vector((x, y + r.uniform(-.03, .03), base + 0.085 + row * 0.155))
            p.box(c, (0.54, 0.32, 0.17), CANVAS, 0.075, 3, Rz(turn + r.uniform(-7, 7)) @ Rx(r.uniform(-4, 4)))


def chair(p, at, rot):
    at = Vector(at)
    g = lambda x, y, z: at + rot @ Vector((x, y, z))
    for x in (-0.19, 0.19):
        for y in (-0.18, 0.18):
            p.cyl(g(x, y, 0), g(x, y, 0.45 if y < 0 else 0.86), 0.013, DARK, n=8)
    p.box(g(0, 0, 0.455), (0.42, 0.42, 0.025), PLANK, 0.006, 1, rot)
    p.box(g(0, 0.185, 0.72), (0.40, 0.02, 0.20), PLANK, 0.006, 1, rot)


def cup(p, x, y, z, mat=WHITE, tipped=False):
    if tipped:
        p.cyl((x, y, z + 0.04), (x + 0.085, y + 0.02, z + 0.04), 0.038, mat, n=12)
    else:
        p.lathe([(0, 0), (0.036, 0), (0.040, 0.085), (0.035, 0.085), (0.032, 0.012), (0, 0.012)], mat, at=(x, y, z), n=14)


def lantern(p, x, y, z, lens=BULB):
    p.cyl((x, y, z), (x, y, z + 0.05), 0.075, RUST, n=14)
    p.cyl((x, y, z + 0.05), (x, y, z + 0.17), 0.048, lens, n=12)
    for k in range(4):
        a = math.radians(45 + 90 * k)
        p.cyl((x + .066 * math.cos(a), y + .066 * math.sin(a), z + .04), (x + .066 * math.cos(a), y + .066 * math.sin(a), z + .19), 0.006, DARK, n=6)
    p.lathe([(0.075, 0), (0.05, 0.04), (0.02, 0.06), (0, 0.06)], RUST, at=(x, y, z + 0.185), n=14)
    p.ring((x, y, z + 0.27), (0, 1, 0), 0.05, 0.005, DARK, 14, 5)


def camp():  # 4.6 x 3.4 m lean-to: open in front, a stove, a table, sandbags at the corner. Its triangles are the collider.
    p = bo.Prop("spl_camp")
    r = random.Random(12)
    posts = [(-2.2, 1.5, 2.15), (0.0, 1.5, 2.15), (2.2, 1.5, 2.15), (-2.2, -1.4, 2.66), (2.2, -1.4, 2.66)]
    for x, y, h in posts:
        p.box((x, y, h / 2), (0.12, 0.12, h), POST, 0.012, 1, Rz(r.uniform(-4, 4)))
        p.box((x, y, 0.05), (0.34, 0.34, 0.10), DAM, 0.02, 1)
    p.beam((-2.4, 1.5, 2.14), (2.4, 1.5, 2.14), 0.11, PLANK)
    p.beam((-2.4, -1.4, 2.66), (2.4, -1.4, 2.66), 0.12, PLANK)
    slope = math.degrees(math.atan2(0.52, 2.9))
    for k, (x, dy, rz, mat) in enumerate(((-1.85, 0.0, 1.0, CORR), (-0.80, 0.08, -1.5, RUST), (0.22, -0.05, 0.8, CORR), (1.28, 0.10, 2.2, RUST), (2.12, -0.10, -2.5, CORR))):
        p.box((x, 0.02 + dy, 2.50 + 0.012 * (k % 2)), (1.10, 3.55, 0.022), mat, 0.0, 1, Rz(rz) @ Rx(-slope))
    for k, (x, y) in enumerate(((-1.7, -1.0), (0.4, -0.7), (1.6, 0.6), (-0.7, 0.9))):  # stones that hold the sheets down
        z = 2.43 - (y + 0.0) * 0.18 + 0.14
        p.box((x, y, z), (0.26, 0.20, 0.13), "rock_mid", 0.05, 2, Rz(35 * k))
    z = 0.14
    for k in range(9):  # the back wall: planks, one gone, one hanging
        if k != 5:
            p.box((r.uniform(-.06, .06), 1.585, z + 0.10), (4.62 + r.uniform(-.2, .1), 0.026, 0.205), PLANK if k % 3 else PALE, 0.004, 1, Ry(-9 if k == 6 else r.uniform(-.7, .7)))
        z += 0.222
    cloth(p, lambda u, v: (-2.28 - 0.10 * math.sin(3.1 * u) * math.sin(3.1 * v) - 0.03 * math.sin(17 * u), 1.45 - 2.8 * u, 0.12 + v * (2.05 + 0.48 * u) - 0.02 * math.sin(9 * u)), 14, 8, CANVAS)
    # the pegs by the door: seven, two hats left
    p.box((-0.55, 1.545, 1.72), (2.5, 0.03, 0.10), PALE, 0.006, 1)
    for k in range(7):
        x = -1.6 + 0.35 * k
        p.cyl((x, 1.54, 1.72), (x, 1.44, 1.75), 0.012, STEEL, n=8)
        if k in (1, 4):
            c, m = (x, 1.42, 1.64), ORANGE if k == 1 else WHITE
            p.lathe([(0.175, 0.0), (0.172, 0.02), (0.135, 0.025), (0.130, 0.08), (0.095, 0.135), (0.0, 0.155)], m, (0, -1, 0.25), c, 24)
    # a barrel for a stove, long cold, and its pipe
    x, y = 1.62, 0.92
    p.lathe([(0, 0.13), (0.27, 0.13), (0.285, 0.15), (0.285, 0.38), (0.295, 0.39), (0.285, 0.40), (0.285, 0.64), (0.295, 0.65), (0.285, 0.66), (0.285, 0.84), (0.27, 0.86), (0, 0.86)], RUST, at=(x, y, 0), n=26)
    for k in range(3):
        a = math.radians(30 + 120 * k)
        p.box((x + .2 * math.cos(a), y + .2 * math.sin(a), 0.07), (0.07, 0.07, 0.15), DAM, 0.01, 1)
    p.box((x - 0.05, y - 0.285, 0.36), (0.24, 0.03, 0.20), DARK, 0.01, 1, Rz(-28))
    p.box((x + 0.02, y - 0.272, 0.36), (0.19, 0.02, 0.15), "spl_dark", 0.0)
    p.cyl((x, y + 0.12, 0.84), (x, y + 0.12, 2.95), 0.065, RUST, n=14)
    p.lathe([(0.13, 0), (0.02, 0.08), (0, 0.08)], RUST, at=(x, y + 0.12, 3.02), n=14)
    p.lathe([(0, 0), (0.10, 0), (0.12, 0.05), (0.085, 0.15), (0.06, 0.17), (0.0, 0.18)], STEEL, at=(x - 0.08, y - 0.08, 0.865), n=18)
    p.cyl((x - 0.19, y - 0.13, 0.93), (x - 0.27, y - 0.17, 1.02), 0.016, STEEL, n=8)
    # a table made of a door; one chair stands, one was knocked over
    for tx in (-1.55, -0.25):
        for ty in (-0.05, 0.55):
            p.beam((tx, ty, 0), (tx + 0.10, ty + (0.1 if ty > .2 else -.1), 0.74), 0.05, POST)
        p.beam((tx + 0.05, -0.12, 0.70), (tx + 0.05, 0.62, 0.70), 0.05, PLANK)
    p.box((-0.88, 0.24, 0.765), (2.02, 0.82, 0.045), "pbr_painted_metal.olive", 0.008, 1, Rz(2))
    chair(p, (-1.25, -0.62, 0), Rz(168))
    chair(p, (0.35, -0.55, 0.20), Rz(40) @ Rx(-88))
    p.box((-0.10, 0.36, 0.92), (0.44, 0.24, 0.27), "pbr_painted_metal.olive", 0.02, 2, Rz(-12))  # the wireless, dead
    p.box((-0.12, 0.235, 0.94), (0.34, 0.012, 0.17), DARK, 0.004, 1, Rz(-12))
    for k in range(3):
        p.cyl((-0.23 + 0.1 * k, 0.24 - 0.02 * k, 0.90), (-0.235 + 0.1 * k, 0.215 - 0.02 * k, 0.90), 0.022, STEEL, n=10)
    p.cyl((0.08, 0.40, 1.05), (0.16, 0.44, 1.95), 0.006, STEEL, n=6)
    lantern(p, -1.62, 0.42, 0.79, "spl_pane")
    # crates and the corner of sandbags that faces the rails
    p.box((1.75, -0.45, 0.19), (0.62, 0.42, 0.38), "pbr_painted_metal.olive", 0.02, 2, Rz(12))
    p.box((1.70, -0.42, 0.50), (0.52, 0.36, 0.24), PLANK, 0.012, 1, Rz(-7))
    sandbags(p, r, 0.55, 2.65, -2.05, 5)
    sandbags(p, r, -2.05, -0.55, -2.95, 4, 90)
    sandbags(p, r, -2.7, -1.1, -2.05, 3)
    return p.build()


def camp_small():  # what gives way under a foot: blankets, cards, a cup, papers
    p = bo.Prop("spl_camp_small")
    r = random.Random(3)
    for k, (x, y, a) in enumerate(((-1.35, 1.10, 91), (0.35, 1.12, 88))):  # two beds along the back wall
        p.box((x, y, 0.06), (0.70, 1.62, 0.11), CANVAS, 0.04, 2, Rz(a))
        rot = Rz(a)
        s = 5.0 + k

        def f(u, v, rot=rot, x=x, y=y, s=s):
            q = Vector(((u - .5) * 0.84 + 0.05 * math.sin(s * v + 2), (v - .62) * 1.25, 0))
            z = 0.145 + 0.045 * abs(math.sin(s * u * 2 + 5 * v)) + 0.05 * abs(math.sin(9 * v + s * u)) * (1 - v) - 0.10 * max(0, abs(u - .5) - .40) * 9
            return Vector((x, y, z)) + rot @ q
        cloth(p, f, 16, 18, WOOL, 0.015)
        p.box(Vector((x, y, 0.16)) + rot @ Vector((0.02, 0.62, 0)), (0.46, 0.26, 0.12), CANVAS, 0.055, 3, Rz(a + 8))
    cloth(p, lambda u, v: (0.95 + 0.75 * u + 0.05 * math.sin(8 * v), -1.15 + 0.62 * v + 0.05 * math.sin(6 * u), 0.03 + 0.055 * abs(math.sin(7 * u + 4 * v)) + 0.04 * abs(math.sin(11 * v))), 14, 12, WOOL, 0.015)
    cup(p, -1.18, 0.12, 0.79)
    cup(p, -0.62, 0.50, 0.79, "pbr_painted_metal.olive")
    cup(p, 0.02, -0.98, 0.0, tipped=True)
    for k in range(9):  # a hand of cards nobody finished
        p.box((-0.98 + 0.085 * (k % 5) + r.uniform(-.02, .02), 0.06 + 0.14 * (k // 5) + r.uniform(-.02, .02), 0.7905 + 0.0011 * k), (0.058, 0.088, 0.0008), PAPER, 0.0, 1, Rz(r.uniform(-60, 60)))
    p.box((-1.42, 0.10, 0.7905), (0.42, 0.30, 0.0012), PAPER, 0.0, 1, Rz(9))
    for k in range(6):
        p.box((r.uniform(-1.8, 1.9), r.uniform(-1.7, 0.3), 0.004 + 0.0012 * k), (0.21, 0.29, 0.0012), PAPER, 0.0, 1, Rz(r.uniform(0, 180)))
    for k in range(14):  # tins and firewood by the stove
        p.cyl((1.05 + r.uniform(-.1, .1), 0.75 + r.uniform(-.25, .3), 0.04 + 0.05 * (k % 3)), (1.38 + r.uniform(-.1, .1), 0.8 + r.uniform(-.25, .3), 0.04 + 0.05 * (k % 3)), 0.027, "pbr_wood_end", n=7)
    for x, y in ((2.05, 0.35), (2.13, 0.24), (1.98, 0.20)):
        p.cyl((x, y, 0), (x, y, 0.11), 0.042, STEEL, n=14)
    return p.build()


def boat_hull(p, holed):
    """A clinker hull, bow toward +X, with rails, ribs, keel and two thwarts: the length and hull(t, s, side, out)."""
    L, B, D = 4.7, 0.86, 0.66
    n, strakes = 18, 7

    def hull(t, s, side, out=0.0):  # t 0 stern .. 1 bow, s 0 keel .. 1 gunwale
        w = B * (0.80 + 0.20 * math.sin(math.pi * min(t / 0.62, 1.0) * 0.5 + 0.0)) * (1 - max(0, (t - 0.45) / 0.55) ** 2.3)
        a = s * math.pi / 2
        z = 0.10 + D * (1 - math.cos(a) ** 1.35) * 0.86 + 0.24 * max(0, t - 0.5) ** 2 * 2.2 * (0.35 + s) + 0.05 * (1 - t) ** 3
        y = side * (max(w, 0.012) * math.sin(a) ** 0.72 + out)
        return Vector((-L / 2 + L * t + 0.16 * max(0, t - 0.8) * s * 5 * 0.4, y, z))
    for side in (-1, 1):
        for k in range(strakes):
            s0, s1 = k / strakes, (k + 1.18) / strakes
            runs = [(0.0, 1.0, HULL)]
            if holed and side < 0 and 2 <= k <= 5:  # the hole, toward the viewer
                runs = [(0.0, 0.30 + 0.03 * (k % 2), HULL), (0.66 - 0.04 * (k % 3), 1.0, HULL)]
                if k == 2:
                    runs.append((0.27, 0.72, PALE))
                if k == 3:
                    runs.append((0.25, 0.58, PALE))
            for t0, t1, mat in runs:
                m = max(2, round(n * (t1 - t0)))
                e = 0.019 if mat == PALE else 0.0
                V, F = [], []
                for i in range(m + 1):
                    t = t0 + (t1 - t0) * i / m
                    for s, o in ((s0, 0.018 + e), (min(s1, 1.0), 0.004 + e), (min(s1, 1.0), -0.014 + e), (s0, -0.004 + e)):
                        V.append(hull(t, s, side, o))
                for i in range(m):
                    for c in range(4):
                        a, b = i * 4 + c, i * 4 + (c + 1) % 4
                        F.append((a, a + 4, b + 4, b))
                F += [(0, 1, 2, 3), tuple(m * 4 + c for c in (3, 2, 1, 0))]
                p.mesh(V, F, mat)
        rail = [hull(i / 14, 1.0, side, 0.02) + Vector((0, 0, 0.01)) for i in range(15)]
        for a, b in zip(rail, rail[1:]):
            p.beam(a, b, 0.045, PLANK, 0.05)
    for k in range(9):  # ribs
        t = 0.08 + 0.098 * k
        for side in (-1, 1):
            pts = [hull(t, s, side, -0.03) for s in (0.03, 0.2, 0.4, 0.6, 0.8, 0.98)]
            for a, b in zip(pts, pts[1:]):
                p.beam(a, b, 0.032, PLANK, 0.04)
    p.beam(Vector((-L / 2, 0, 0.09)), Vector((L * 0.30, 0, 0.10)), 0.07, PLANK, 0.10)
    p.beam(Vector((L * 0.30, 0, 0.10)), hull(1.0, 0.9, 1) * 1.0, 0.07, PLANK, 0.09)
    V = [hull(0.0, s / 6, side) for side in (-1, 1) for s in range(7)]
    p.mesh(V + [v + Vector((-0.035, 0, 0)) for v in V], [tuple(range(6, -1, -1)) + tuple(range(7, 14)), tuple(range(14, 21)) + tuple(range(27, 20, -1))]
           + [(13, 6, 20, 27)], HULL)
    for t in (0.22, 0.52):
        w = hull(t, 0.72, 1).y
        z = hull(t, 0.72, 1).z
        p.box((-L / 2 + L * t, 0, z), (0.24, 2 * w - 0.03, 0.03), PLANK, 0.004, 1)
    return L, hull


def boat():  # 4.7 m, on blocks: old blue strakes, bare ribs where the hole was, new planks begun
    p = bo.Prop("spl_boat")
    L, hull = boat_hull(p, True)
    for x in (-1.45, 0.75):  # blocks and shores
        p.box((x, 0, 0.0), (0.26, 0.60, 0.17), "pbr_wood_end", 0.012, 1)
        for side in (-1, 1):
            p.beam((x, side * 1.12, 0.0), (x, side * 0.74, 0.58), 0.06, POST)
    for t in (0.30, 0.55):  # clamps on the new planks
        q = hull(t, 0.45, -1, 0.05)
        p.box(q, (0.05, 0.16, 0.05), DARK, 0.004, 1)
        p.cyl(q + Vector((0, -0.06, 0)), q + Vector((0, -0.17, 0)), 0.012, STEEL, n=8)
        p.cyl(q + Vector((-0.05, -0.17, 0)), q + Vector((0.05, -0.17, 0)), 0.009, STEEL, n=6)
    # the plank pile and a trestle with a board still in the saw
    for k in range(6):
        p.box((-0.55 + 0.05 * (k % 2), -2.0 + 0.19 * (k % 3), 0.035 + 0.045 * (k // 3)), (2.6 - 0.2 * (k % 2), 0.17, 0.035), PALE, 0.004, 1, Rz(2 - k))
    for x in (1.05, 2.05):
        for s in (-1, 1):
            p.beam((x, -1.75 + 0.30 * s, 0), (x, -1.75 + 0.05 * s, 0.68), 0.05, POST)
        p.beam((x, -2.05, 0.68), (x, -1.45, 0.68), 0.07, PLANK)
    p.box((1.45, -1.74, 0.735), (2.1, 0.18, 0.035), PALE, 0.004, 1, Rz(3))
    p.box((2.02, -1.72, 0.86), (0.52, 0.012, 0.15), STEEL, 0.0, 1, Rz(93) @ Rx(0) @ Ry(22))
    p.box((1.98, -1.98, 0.99), (0.13, 0.03, 0.12), PLANK, 0.02, 2, Rz(93))
    # a pot of tar, a tool box, both open
    p.lathe([(0, 0.01), (0.13, 0.01), (0.15, 0.24), (0.135, 0.24), (0.125, 0.16), (0, 0.16)], DARK, at=(0.35, -1.35, 0), n=18)
    p.cyl((0.33, -1.33, 0.12), (0.48, -1.40, 0.42), 0.014, PLANK, n=8)
    for s in (-1, 1):
        p.box((-1.95, -1.35 + s * 0.11, 0.10), (0.50, 0.015, 0.18), OXIDE, 0.004, 1)
        p.box((-1.95 + s * 0.245, -1.35, 0.10), (0.015, 0.22, 0.18), OXIDE, 0.004, 1)
    p.box((-1.95, -1.35, 0.02), (0.49, 0.22, 0.02), OXIDE, 0.0)
    p.cyl((-2.17, -1.35, 0.24), (-1.73, -1.35, 0.24), 0.014, STEEL, n=8)
    p.beam((-2.08, -1.32, 0.10), (-1.80, -1.40, 0.13), 0.03, PLANK)
    return p.build()


def signal():  # a warning post: three amber lamps, once KEEPER's; the paint on them is spl_smear
    p = bo.Prop("spl_signal")
    p.box((0, 0, 0.10), (0.50, 0.50, 0.20), DAM, 0.03, 1)
    for x in (-0.42, 0.42):
        p.cyl((x, 0, 0.1 if abs(x) < .2 else 1.02), (x, 0, 2.55), 0.028, DARK, n=10)
    p.cyl((0, 0, 0.15), (0, 0, 1.3), 0.055, DARK, n=12)
    p.beam((-0.46, 0, 1.06), (0.46, 0, 1.06), 0.06, DARK)
    p.box((0, 0, 1.82), (1.10, 0.09, 1.36), PAINT, 0.02, 2)
    p.box((0, -0.05, 1.82), (0.98, 0.012, 1.24), HAZ, 0.0)
    p.box((0, -0.058, 1.82), (0.86, 0.012, 1.12), DARK, 0.0)
    for k in range(3):
        z = 2.18 - 0.36 * k
        p.lathe([(0.155, 0), (0.155, 0.10), (0.135, 0.10), (0.13, 0.03)], METAL, (0, -1, 0), (0, -0.06, z), 24)
        p.lathe([(0.13, 0.03), (0.10, 0.055), (0, 0.07)], AMBER, (0, -1, 0), (0, -0.06, z), 24)
        p.box((0, -0.20, z + 0.155), (0.33, 0.24, 0.014), DARK, 0.0)
    return p.build()


def world(name):
    p = bd.Dam(name)
    return p


def trunk():  # the relay's trunk cable: out of the rock by the tunnel, over the paving, cut two metres short of its box
    p = world("spl_trunk")
    E = bd.E

    def run(pts, r=0.10):
        P = [Vector(E(*q)) for q in pts]
        out = []
        for i in range(len(P) - 1):
            a, b, c, d = P[max(i - 1, 0)], P[i], P[i + 1], P[min(i + 2, len(P) - 1)]
            m = max(2, round((c - b).length / 0.45))
            for k in range(m):
                t = k / m
                out.append(0.5 * ((2 * b) + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
        out.append(P[-1])
        tube(p, out, r, RUBBER, 12)
        for q, e in zip(out[4::9], out[5::9]):
            d = (e - q).normalized()
            p.cyl(q - d * 0.05, q + d * 0.05, r + 0.012, METAL, n=12)
        return out
    a = run([(759.6, 2.0, 27.6), (760.9, 1.75, 27.5), (761.9, 1.16, 27.3), (764.5, 1.11, 26.7), (769.0, 1.11, 27.2), (773.5, 1.11, 26.6), (777.2, 1.11, 27.1), (778.6, 1.16, 27.0), (779.1, 1.30, 26.9)])
    b = run([(781.0, 1.24, 27.5), (781.7, 1.13, 27.2), (783.2, 1.11, 26.8), (784.1, 1.22, 26.9), (784.4, 1.55, 26.9)])
    for end, back in ((a[-1], a[-2]), (b[0], b[1])):  # frayed copper
        d = (end - back).normalized()
        for k in range(9):
            t = 2 * math.pi * k / 9
            side = Vector((math.cos(t), 0.3 * math.sin(t), math.sin(t)))
            p.cyl(end + side * 0.055, end + d * 0.14 + side * 0.12, 0.010, "pbr_metal.brass", n=6)
    # the block it was cut on, and the axe
    p.ebox(779.55, 780.45, 0.99, 1.36, 26.75, 27.35, "pbr_wood_end", 0.03, 1)
    p.beam(E(780.0, 1.40, 27.05), E(780.42, 2.02, 27.02), 0.035, POST, 0.045)
    p.box(E(779.98, 1.42, 27.05), (0.24, 0.035, 0.15), STEEL, 0.008, 1, Ry(35))
    # its box: door open, lamps dead
    p.ebox(784.0, 785.3, 0.98, 1.16, 26.55, 27.25, DAM, 0.03, 1)
    p.ebox(784.1, 785.2, 1.14, 2.55, 26.62, 27.12, PAINT, 0.03, 2)
    p.ebox(784.2, 785.1, 1.3, 2.4, 27.10, 27.13, "spl_dark", 0.0)
    p.box(E(785.55, 1.86, 27.55), (0.92, 0.03, 1.20), PAINT, 0.01, 1, Rz(-52))
    for k in range(5):
        p.ebox(784.28 + k * 0.17, 784.38 + k * 0.17, 1.55, 2.2 - 0.08 * (k % 2), 27.11, 27.18, METAL if k % 2 else OXIDE, 0.0)
    for k in range(3):
        p.cyl(E(784.35 + 0.3 * k, 2.62, 26.87), E(784.35 + 0.3 * k, 2.54, 26.87), 0.06, AMBER, n=14)
    return p.build()


LINES = [((786.0, 4.75, 26.2), (800.5, 5.2, 21.8)), ((800.5, 5.2, 21.8), (814.0, 4.75, 26.2)), ((800.5, 5.2, 21.8), (815.3, 3.75, 18.3)), ((819.3, 3.75, 15.5), (832.8, 4.75, 14.0))]


def strings():  # lamps on a line, from post to post; some still burn
    p = world("spl_lines")
    E = bd.E
    r = random.Random(8)
    for a, b in LINES:
        A, B = Vector(E(*a)), Vector(E(*b))
        L = (B - A).length
        n = max(6, round(L / 1.2))
        at = lambda t: A + (B - A) * t - Vector((0, 0, 0.055 * L * 4 * t * (1 - t)))
        pts = [at(k / n) for k in range(n + 1)]
        tube(p, pts, 0.011, RUBBER, 5)
        m = max(2, round(L / 2.1))
        for k in range(1, m):
            q = at(k / m)
            p.cyl(q, q - Vector((0, 0, 0.09)), 0.024, DARK, n=8)
            if r.random() < 0.90:
                p.lathe([(0, 0), (0.030, 0.015), (0.044, 0.055), (0.030, 0.095), (0.0, 0.10)], BULB if r.random() < 0.66 else "spl_pane", at=q - Vector((0, 0, 0.185)), n=10)
    for x, z in ((815.3, 18.3), (819.3, 15.5)):  # two poles beside the camp
        p.ebox(x - 0.20, x + 0.20, 0.98, 1.12, z - 0.20, z + 0.20, DAM, 0.03, 1)
        p.cyl(E(x, 1.0, z), E(x, 3.95, z), 0.045, POST, r2=0.035, n=10)
    x, z = 800.5, 21.8  # a mast in the middle, made of a rail
    p.ebox(x - 0.34, x + 0.34, 0.98, 1.24, z - 0.34, z + 0.34, DAM, 0.04, 1)
    p.ebox(x - 0.055, x + 0.055, 1.2, 5.35, z - 0.055, z + 0.055, OXIDE, 0.006)
    p.beam(E(x - 0.45, 5.2, z), E(x + 0.45, 5.2, z), 0.06, OXIDE)
    for s in (-1, 1):
        p.beam(E(x + s * 0.62, 1.05, z), E(x + s * 0.05, 2.1, z), 0.05, OXIDE)
    return p.build()


def hut_kit():  # the last watch: in the hut on the crest (build_dam.py: x 803.9 .. 807.8, floor y 9.06)
    p = world("spl_hut_kit")
    E, F = bd.E, 9.062
    zc = bd.back(805.8)
    n, s = zc - 1.76, zc + 1.21  # inner walls
    B = Vector(E(805.8, F, 0))
    # a spyglass on a stand at the window over the lake
    c = Vector(E(806.0, F, n + 0.62))
    for k in range(3):
        a = math.radians(90 + 120 * k)
        p.beam(c + Vector((0.34 * math.cos(a), 0.34 * math.sin(a), 0)), c + Vector((0, 0, 1.18)), 0.026, POST)
    p.cyl(c + Vector((0, -0.24, 1.27)), c + Vector((0, 0.34, 1.21)), 0.038, "pbr_metal.brass", n=14)
    p.cyl(c + Vector((0, 0.10, 1.234)), c + Vector((0, 0.42, 1.20)), 0.050, DARK, n=14)
    chair(p, Vector(E(806.75, F, n + 0.95)), Rz(200))
    # a bed of crates, a blanket thrown back
    for k in range(3):
        p.box(Vector(E(804.55, F + 0.17, n + 0.42 + 0.63 * k)), (0.72, 0.60, 0.34), PLANK, 0.012, 1, Rz(k * 2 - 2))
    o = Vector(E(804.55, F, n + 1.05))
    cloth(p, lambda u, v: o + Vector(((u - .5) * 0.86, (v - .42) * 1.5, 0.375 + 0.05 * abs(math.sin(9 * v + 4 * u)) + 0.03 * abs(math.sin(13 * u + 3 * v)) - 1.3 * max(0, abs(u - .5) - .42))), 14, 18, WOOL, 0.015)
    p.box(o + Vector((0.02, 0.78, 0.42)), (0.42, 0.26, 0.12), CANVAS, 0.05, 3, Rz(-9))
    # a small stove, a crate for a table with the lantern that still burns
    q = Vector(E(807.2, F, s - 0.55))
    p.lathe([(0, 0.10), (0.17, 0.10), (0.18, 0.12), (0.18, 0.55), (0.17, 0.58), (0, 0.58)], RUST, at=q, n=20)
    p.cyl(q + Vector((0.0, 0.0, 0.58)), q + Vector((0, 0, 2.5)), 0.045, RUST, n=12)
    for k in range(3):
        a = math.radians(120 * k)
        p.cyl(q + Vector((.13 * math.cos(a), .13 * math.sin(a), 0)), q + Vector((.13 * math.cos(a), .13 * math.sin(a), 0.12)), 0.012, DARK, n=6)
    t = Vector(E(807.22, F, n + 0.55))
    p.box(t + Vector((0, 0, 0.27)), (0.50, 0.62, 0.54), PLANK, 0.012, 1)
    lantern(p, t.x + 0.06, t.y + 0.10, t.z + 0.545)
    cup(p, t.x - 0.10, t.y - 0.16, t.z + 0.545)
    return p.build()


def tube_shed():  # round a glass tube (kit_pod, 1.28 m across) that KEEPER kept here: they boarded it up. Its triangles are the collider.
    p = bo.Prop("spl_tube_shed")
    r = random.Random(31)
    p.box((0, 0.02, 0.012), (2.10, 1.70, 0.05), DAM, 0.02, 1)
    for x, y, h in ((-0.98, 0.76, 3.28), (0.98, 0.76, 3.28), (-0.98, -0.74, 3.62), (0.98, -0.74, 3.62)):
        p.box((x, y, h / 2), (0.12, 0.12, h), POST, 0.012, 1, Rz(r.uniform(-4, 4)))
    p.beam((-1.15, 0.76, 3.30), (1.15, 0.76, 3.30), 0.10, PLANK)
    p.beam((-1.15, -0.74, 3.64), (1.15, -0.74, 3.64), 0.11, PLANK)
    for k, (x, dy, rz, mat) in enumerate(((-0.72, 0.0, 1.5, RUST), (0.28, 0.06, -1.2, CORR), (0.95, -0.05, 2.0, RUST))):
        p.box((x, 0.02 + dy, 3.565 + 0.014 * (k % 2)), (1.06, 1.95, 0.022), mat, 0.0, 1, Rz(rz) @ Rx(-12.8))
    for side in (-1, 1):  # the cheeks: old boards, some gone
        z, k = 0.16, 0
        while z < 3.15:
            if (side, k) not in ((-1, 6), (1, 3), (1, 4), (1, 9)):
                p.box((side * 1.055, 0.01, z), (0.028, r.uniform(1.62, 1.78), 0.185), HULL if r.random() < 0.2 else PLANK, 0.005, 1, Rx(r.uniform(-1.6, 1.6)))
            z, k = z + 0.215, k + 1
    for k in range(5):  # behind: only as far up as one sees past the glass
        p.box((r.uniform(-.04, .04), 0.835, 0.55 + 0.52 * k), (2.0, 0.026, 0.20), PLANK, 0.005, 1, Ry(r.uniform(-2, 2)))
    # what was nailed across the front: two boards still up there, the rest pulled off and thrown aside
    p.box((0.02, -0.815, 3.36), (2.16, 0.030, 0.20), PLANK, 0.005, 1, Ry(2.0))
    p.box((-0.30, -0.850, 3.14), (1.55, 0.030, 0.17), PALE, 0.005, 1, Ry(-9.0))
    for x, z in ((-0.96, 3.33), (0.96, 3.40), (-0.95, 3.24)):
        p.cyl((x, -0.85, z), (x, -0.875, z), 0.010, DARK, n=6)
    for x, y, ln, lean, rz, mat in ((1.27, -0.35, 2.05, 9, 4, PLANK), (1.31, -0.10, 1.80, 11, -7, HULL), (1.29, 0.22, 2.20, 8, 2, PLANK)):
        c = Vector((x + 0.10, y, ln / 2 * math.cos(math.radians(lean)) + 0.02))
        p.box(c, (0.030, 0.185, ln), mat, 0.005, 1, Rz(rz) @ Ry(-lean))
    for x, y, rz, ln, mat in ((-1.55, -0.95, 24, 1.7, PLANK), (-1.40, -1.15, -38, 1.2, PALE)):
        p.box((x, y, 0.045 if mat == PLANK else 0.078), (ln, 0.185, 0.030), mat, 0.005, 1, Rz(rz))
        for q in (-0.42, 0.42):  # their nails point up
            at = Vector((x, y, 0.06)) + Rz(rz) @ Vector((q * ln, 0.03, 0))
            p.cyl(at, at + Vector((0.004, 0, 0.07)), 0.004, DARK, n=5)
    # KEEPER's lamp over it, painted out; its cable came out of the rock and ends at a box that hangs open
    p.box((0, -0.70, 3.475), (0.34, 0.10, 0.17), METAL, 0.02, 2)
    p.cyl((0, -0.75, 3.475), (0, -0.79, 3.475), 0.062, AMBER, n=20)
    p.box((0.01, -0.794, 3.485), (0.115, 0.008, 0.085), DARK, 0.003, 1, Ry(14))
    p.box((-0.86, 0.60, 1.42), (0.13, 0.30, 0.44), METAL, 0.015, 2)
    p.box((-0.72, 0.42, 1.42), (0.20, 0.014, 0.40), METAL, 0.004, 1, Rz(-32))
    for k in range(4):
        z = 1.29 + 0.085 * k
        p.cyl((-0.795, 0.54, z), (-0.775, 0.54, z), 0.022, RUST if k % 2 else STEEL, n=10)
    tube(p, [(-0.86, 0.60, 1.20), (-0.87, 0.62, 0.70), (-0.86, 0.66, 0.20), (-0.80, 0.70, 0.07)], 0.030, RUBBER, 10)
    tube(p, [(-0.86, 0.62, 1.64), (-0.87, 0.68, 2.30), (-0.84, 0.74, 3.05), (-0.60, 0.92, 3.22)], 0.030, RUBBER, 10)
    return p.build()


ALL = {"spl_tube_shed": tube_shed, "spl_camp": camp, "spl_camp_small": camp_small, "spl_boat": boat, "spl_signal": signal, "spl_trunk": trunk, "spl_lines": strings, "spl_hut_kit": hut_kit}


if __name__ == "__main__" and "--" in sys.argv:
    argv = sys.argv[sys.argv.index("--") + 1:]
    for name in argv[1:] or ALL:
        bo.reset()
        ob = ALL[name]()
        kit.export(ob, os.path.join(argv[0], name + ".glb"))
        ob.data.calc_loop_triangles()
        print("OUT", json.dumps([name, len(ob.data.loop_triangles)]), flush=True)
