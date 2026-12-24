"""Builds the Spillway's concrete and steel (Location 3), one GLB per model, in real metres.

Run:  blender -b --factory-startup -P tools/blender/build_dam.py -- <out dir> [names...]      (project-authored, CC0)

spl_dam, spl_dam_works and spl_hall are authored in engine WORLD coordinates around (800, 0, 0): spawn them
there, scale 1. The dam is an arch: its crest bends SAG metres toward the lake in the middle (x 800) and the
downstream face leans back to meet it, so at the foot it is still the plane z = -28 that spillway.lua's
sub-areas end at, and near the abutments it is where the old straight wall was. `face(x, y)` is that surface;
tools/gen_dam_water.py uses the same formula for stains and water. The rest have their origin at the bottom centre.
"""
import json
import math
import os
import random
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_kit as kit  # noqa: E402
import build_outdoor as bo  # noqa: E402
from build_outdoor import CORR, DAM, DARK, HAZ, METAL, ORANGE, PAINT, PLATE, RUBBER, RUST, STEEL  # noqa: E402

WET, OXIDE = "spl_concrete_wet", "pbr_painted_metal.oxide"
kit.MATS.update({WET: ((0.34, 0.35, 0.34), 0.45, 0.0, 2.5, None), "spl_dark": ((0.03, 0.03, 0.035), 0.9, 0.0, 1.0, None),
                 "spl_pane": ((0.05, 0.06, 0.07), 0.25, 0.0, 1.0, None)})
SAG = 2.4
SILL, HEAD, HALF = 6.35, 8.05, 2.2  # the gate openings: bottom, top, half width
GATES = [774.0, 789.0, 800.0, 811.0]
JAMMED = (789.0, 800.0)  # these two stand half open and pour


def sag(x):
    return SAG * max(0.0, 1.0 - ((x - 800.0) / 37.0) ** 2)


def lean(y):
    return min(max((y - 0.5) / 8.0, 0.0), 1.0) ** 1.3


def face(x, y):
    return -28.0 - sag(x) * lean(y)


def back(x):  # the lake side
    return -34.6 - sag(x)


def E(x, y, z):  # engine world -> Blender, around x 800
    return Vector((x - 800.0, -z, y))


class Dam(bo.Prop):
    def raw(self, verts, faces, mat, sharp=30):
        """Triangles or quads exactly as wound (counter-clockwise from outside, engine coordinates)."""
        me = bpy.data.meshes.new("r")
        me.from_pydata([E(*v) for v in verts], [], faces)
        bm = bmesh.new()
        bm.from_mesh(me)
        for e in bm.edges:
            if len(e.link_faces) == 2 and e.calc_face_angle(0) > math.radians(sharp):
                e.smooth = False
        bm.to_mesh(me)
        bm.free()
        ob = bpy.data.objects.new("r", me)
        bpy.context.collection.objects.link(ob)
        bpy.context.view_layer.objects.active = ob
        return self._finish(ob, mat, 0, 1)

    def ebox(self, x0, x1, y0, y1, z0, z1, mat, bevel=0.02, seg=1):
        return self.box(E((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), (x1 - x0, z1 - z0, y1 - y0), mat, bevel, seg)

    def along(self, f, x0, x1, step, y0, y1, d0, d1, mat, bevel=0.02, gap=0.0):
        """Boxes end to end along the curve z = f(x), from d0 to d1 metres in front of it (+z)."""
        n = max(1, round((x1 - x0) / step))
        for i in range(n):
            a, b = x0 + (x1 - x0) * i / n, x0 + (x1 - x0) * (i + 1) / n
            za, zb = f(a), f(b)
            t = math.atan2(-(zb - za), b - a)
            mid = E((a + b) / 2, (y0 + y1) / 2, (za + zb) / 2)
            rot = Matrix.Rotation(t, 3, "Z")
            self.box(mid + rot @ Vector((0, -(d0 + d1) / 2, 0)), (math.hypot(b - a, zb - za) + 0.02 - gap, d1 - d0, y1 - y0), mat, bevel, 1, rot)


def grid(p, xs, ys, f, mat, skip=lambda x, y: False, flip=False):
    verts = [(x, y, f(x, y)) for x in xs for y in ys]
    m = len(ys)
    faces = []
    for i in range(len(xs) - 1):
        for j in range(m - 1):
            if skip((xs[i] + xs[i + 1]) / 2, (ys[j] + ys[j + 1]) / 2):
                continue
            q = (i * m + j, (i + 1) * m + j, (i + 1) * m + j + 1, i * m + j + 1)
            faces.append(q[::-1] if flip else q)
    return p.raw(verts, faces, mat)


def lines(cuts, x0, x1, step, w):
    """Grid lines: an even spacing, and three lines round every joint in `cuts`."""
    out = set()
    edges = [x0] + sorted(c for c in cuts if x0 < c < x1) + [x1]
    for a, b in zip(edges, edges[1:]):
        n = max(1, round((b - a) / step))
        out |= {round(a + (b - a) * i / n, 4) for i in range(n + 1)}
    for c in cuts:
        if x0 < c < x1:
            out |= {round(c - w, 4), round(c + w, 4)}
    return sorted(out)


JOINTS = [768.0, 780.5, 794.4, 805.6, 817.0, 826.5, 834.0]
LIFTS = [-2.4, -0.6, 1.2, 2.8, 4.4, 5.9, 8.4]


# ---- the breach: between x 822 and 830.5 the crest has broken away. The lake runs over what is left of its own
# side and falls into the shaft of an old penstock (POOL: its water down there). On the valley side a crew has driven
# sheet piles, so that it does not come through the hall's roof.
BREACH = (822.0, 830.5)  # above POOL + 4 nothing comes in further than this
POOL = 4.3
BITE = ([0.25, 0.0, 0.6, 0.35, 0.95, 0.2, 0.55, 0.05, 0.4], [0.1, 0.7, 0.3, 0.0, 0.45, 0.9, 0.15, 0.5, 0.2])
RAGS = [k / 24 for k in range(25)]  # across the crest, valley side to lake side
CUT_L, CUT_R = 820.02, 832.0  # the last whole columns of the deck


def bite(side, t):
    """The broken edge of the deck at t across it; side 0 the west end, 1 the east."""
    x = float(np.interp(t, np.linspace(0, 1, len(BITE[side])), BITE[side])) + (0.07 * abs(math.sin(31.0 * t + side)))
    return BREACH[0] - x if side == 0 else BREACH[1] + x


def crown(t):  # the deck's height across, as the whole deck has it (five facets)
    return float(np.interp(t, [j / 5 for j in range(6)], [9.0 + 0.035 * math.sin(math.pi * j / 5) - 0.035 for j in range(6)]))


def toward(p, q, want, mat):
    """Faces q (indices into p, engine coordinates) wound so that they look along `want`."""
    a, b, c = (Vector(p[i]) for i in q[:3])
    return q if (b - a).cross(c - a).dot(Vector(want)) > 0 else q[::-1]


def patch(p, rows, want, mat, sharp=30):
    """A surface through rows of engine points."""
    m = len(rows[0])
    pts = [v for row in rows for v in row]
    faces = [toward(pts, (i * m + j, (i + 1) * m + j, (i + 1) * m + j + 1, i * m + j + 1), want, mat)
             for i in range(len(rows) - 1) for j in range(m - 1)]
    return p.raw(pts, faces, mat, sharp)


def breach(p, surf):
    """What is left round the gap (spl_dam, so all of it is solid); surf(x, y) is the valley face."""
    r = random.Random(77)
    for side, inward in ((0, -1.0), (1, 1.0)):  # inward: from the gap into the whole dam
        x_cut = CUT_L if side == 0 else CUT_R
        edge = [bite(side, t) for t in RAGS]
        zz = lambda x, t: face(x, 9.0) + 0.30 + (back(x) - face(x, 9.0) - 0.30) * t
        # the deck, out to its torn edge
        patch(p, [[(x, crown(t), zz(x, t)) for x, t in zip(edge, RAGS)], [(x_cut, crown(t), zz(x_cut, t)) for t in RAGS]], (0, 1, 0), DAM)
        # the broken end: the deck slab's lip, a hollow under it, the older lifts below, rubble at the water's bed
        bands = [(2.6, -0.10), (3.4, -0.45), (4.1, 0.05), (4.9, 0.30), (5.6, -0.15), (6.3, -0.10), (6.95, -0.40), (7.35, 0.05), (7.75, 0.45), (7.95, -0.05), (8.30, 0.02), (8.45, 0.10), (8.52, 0.42), (8.64, 0.38), (8.68, 0.02), (None, 0.0)]
        rows = []
        for y, off in bands:
            row = []
            for k, t in enumerate(RAGS):
                top = y is None
                yy = crown(t) if top else y + (r.uniform(-0.07, 0.07) if y < 8.4 else 0.0)
                d = 0.0 if top else off + r.uniform(-0.14, 0.14)
                if not top and yy > 8.45:
                    d = max(d, 0.0)  # above the water nothing reaches into the gap
                x = edge[k] + inward * d
                z0 = face(x, 9.0) + 0.30 if yy > 8.66 else face(x, yy) - 0.06
                row.append((x, yy, z0 + (back(x) + 0.04 - z0) * t))
            rows.append(row)
        patch(p, rows[:10], (-inward, 0, 0), WET, 25)
        patch(p, rows[9:], (-inward, 0, 0), DAM, 25)
        for y, t, reach, w in ((8.20, 0.22, 0.55, 1.3), (7.85, 0.66, 0.85, 1.8), (8.28, 0.83, 0.35, 0.8)):  # slab ends that stick out, under 8.45
            x = bite(side, t) - inward * (reach - 0.45)
            z = face(x, 9.0) + (back(x) - face(x, 9.0)) * t
            tilt = Matrix.Rotation(inward * math.radians(r.uniform(-9, -3)), 3, "Y") @ Matrix.Rotation(math.radians(r.uniform(-12, 12)), 3, "Z")
            p.box(E(x, y - 0.06, z), (0.9, w, 0.16), DAM, 0.025, 1, tilt)
        # the lake's face, out to the break
        a = x_cut if side == 0 else bite(side, 1.0)
        b = bite(side, 1.0) if side == 0 else x_cut
        xs = [a + (b - a) * i / 4 for i in range(5)]
        patch(p, [[(x, y, back(x)) for y in (3.0, 5.0, 6.6, 7.6, 8.3, 8.62)] + [(x, crown(1.0), back(x))] for x in xs], (0, 0, -1), DAM)
    # the shaft's valley side: the inside of the face, wet, up to where it broke
    x0, x1 = 820.3, 832.3
    n = 44
    rows = [[] for _ in range(9)]
    for i in range(n + 1):
        x = x0 + (x1 - x0) * i / n
        top = 8.75 - 0.14 * abs(math.sin(x * 4.7) * math.sin(x * 1.9 + 1.0))
        z = surf(x, 8.62)
        prof = [(8.62, z), (top, z - 0.02), (top - 0.95, z - 0.38)] + [(y, face(x, y) - 0.42 - 0.10 * math.sin(x * 2.3 + y * 1.7) - r.uniform(0, 0.07)) for y in (7.45, 7.0, 6.3, 5.2, 4.0, 2.6)]  # (broken off slanting: nobody walks round the gap along it)
        for row, (y, zz_) in zip(rows, prof):
            row.append((x, y, zz_))
    patch(p, rows[0:2], (0, 0, 1), DAM)
    patch(p, rows[1:3], (0, 1, 0), DAM)
    patch(p, rows[2:], (0, 0, -1), WET, 35)
    # the lake's side: a broken sill under the water that runs over it, and the wall it falls down along
    rows = [[] for _ in range(8)]
    for i in range(n + 1):
        x = x0 + (x1 - x0) * i / n
        lip = back(x)
        rough = 0.16 * math.sin(x * 2.9) + 0.10 * math.sin(x * 6.1 + 1.3)
        prof = [(2.6, lip + 1.45), (4.2, lip + 1.30 + r.uniform(-0.08, 0.08)), (5.8, lip + 1.12 + r.uniform(-0.12, 0.12)), (7.2, lip + 0.98 + r.uniform(-0.12, 0.12)),
                (7.86 + rough, lip + 0.72), (8.04 + rough, lip + 0.15), (7.7, lip - 0.20), (5.0, lip - 0.30)]
        for row, (y, z) in zip(rows, prof):
            row.append((x, y, z))
    patch(p, rows[0:5], (0, 0, 1), WET, 25)
    patch(p, rows[4:6], (0, 1, 0), WET, 25)
    patch(p, rows[5:], (0, 0.3, -1), WET, 25)
    # its bed, and what lies on it
    nx, nz = 22, 12
    bed = []
    for i in range(nx + 1):
        x = x0 + (x1 - x0) * i / nx
        a, b = face(x, 3.0) - 0.30, back(x) + 1.35
        bed.append([(x, 3.1 + r.uniform(-0.2, 0.2), a + (b - a) * j / nz) for j in range(nz + 1)])
    patch(p, bed, (0, 1, 0), WET, 25)
    for k in range(26):  # lumps, just breaking the water
        side = k % 2
        x = (BREACH[0] + r.uniform(-0.5, 1.5)) if side == 0 else (BREACH[1] - r.uniform(-0.5, 1.5))
        size = r.uniform(0.4, 1.05)
        rot = Matrix.Rotation(r.uniform(0, 3.14), 3, "Z") @ Matrix.Rotation(r.uniform(-0.7, 0.7), 3, "X")
        z = face(x, 4.0) + (back(x) + 1.4 - face(x, 4.0)) * r.uniform(0.12, 0.92)
        p.box(E(x, POOL - 0.30 + r.uniform(-0.2, 0.28), z), (size, size * r.uniform(0.6, 1.1), size * r.uniform(0.35, 0.6)), DAM if k % 3 else WET, 0.05, 1, rot)
    # a whole piece of the deck, kerb and all, has slid down the east wall and leans there
    tilt = Matrix.Rotation(math.radians(-64), 3, "Y") @ Matrix.Rotation(math.radians(6), 3, "Z")
    mid = E(829.9, 5.35, face(829.9, 9.0) - 2.3)
    p.box(mid, (3.9, 2.7, 0.30), DAM, 0.05, 1, tilt)
    p.box(mid + tilt @ Vector((0, 1.18, 0.19)), (3.8, 0.34, 0.12), DAM, 0.03, 1, tilt)
    # a length of the lake parapet hangs from the west end, its foot in the falling water
    hang = Matrix.Rotation(math.radians(56), 3, "Y") @ Matrix.Rotation(math.radians(4), 3, "Z")
    x = BREACH[0] + 0.35
    p.box(E(x, 7.45, back(x) + 0.42), (1.75, 0.34, 0.90), DAM, 0.04, 1, hang)
    p.box(E(x, 7.45, back(x) + 0.42) + hang @ Vector((-0.05, 0, 0.50)), (1.55, 0.46, 0.13), DAM, 0.03, 1, hang)
    # the penstock's mouth: where all of it goes
    z = face(826.2, 4.9) - 0.50
    p.cyl(E(826.2, 4.75, z - 0.02), E(826.2, 4.75, z + 0.05), 1.18, "spl_dark", n=36)
    p.ring(E(826.2, 4.75, z - 0.10), (0, 1, 0), 1.24, 0.10, OXIDE, 40, 8)
    p.ring(E(826.2, 4.75, z - 0.02), (0, 1, 0), 1.40, 0.07, RUST, 40, 6)
    for k in range(16):
        a = 2 * math.pi * k / 16
        c = E(826.2 + 1.36 * math.cos(a), 4.75 + 1.36 * math.sin(a), z - 0.08)
        p.cyl(c, c + Vector((0, 0.09, 0)), 0.045, OXIDE, n=6)
    for k in range(5):  # what is left of its rack
        x = 825.4 + k * 0.40
        h = math.sqrt(max(1.18 ** 2 - (x - 826.2) ** 2, 0))
        if k != 2:
            p.cyl(E(x, 4.75 - h, z - 0.07), E(x + (0.12 if k == 3 else 0), 4.75 + h * (0.35 if k == 3 else 1), z - (0.30 if k == 3 else 0.07)), 0.026, RUST, n=6)
    # sheet piles on the valley side: driven in a row, no two quite as deep; two beams hold them together
    line = lambda x: face(x, 9.0) + 0.02
    w, m = 0.50, 21
    left = 820.85
    for k in range(m):
        a = left + k * w
        top = 11.86 + r.uniform(-0.05, 0.22)
        lean_ = r.uniform(-0.012, 0.012)
        pts = [(0.0, 0.0), (0.07, 0.20), (0.25, 0.20), (0.32, 0.0), (0.50, 0.0)]
        for back_, off in ((False, 0.0), (True, 0.016)):
            v = [(a + px + lean_ * (y - 7.0), y, line(a + px) + pz - off) for px, pz in pts for y in (6.7, top)]
            q = [(2 * i, 2 * i + 2, 2 * i + 3, 2 * i + 1) for i in range(len(pts) - 1)]
            p.raw(v, [f[::-1] for f in q] if back_ else q, RUST if (k * 7) % 5 else OXIDE, 20)
        cap = [(a + px + lean_ * (top - 7.0), top, line(a + px) + pz) for px, pz in pts]
        for (u0, y0, z0), (u1, y1, z1) in zip(cap, cap[1:]):  # their edge, seen from above
            p.raw([(u0, y0, z0), (u1, y1, z1), (u1, y1, z1 - 0.016), (u0, y0, z0 - 0.016)], [(0, 1, 2, 3)], RUST)
    for y in (9.55, 11.15):
        p.along(line, left - 0.05, left + m * w + 0.05, 3.5, y - 0.10, y + 0.10, -0.20, -0.02, OXIDE, 0.01)
        for k in range(0, m, 2):
            x = left + k * w + 0.41
            p.cyl(E(x, y, line(x) - 0.24), E(x, y, line(x) + 0.05), 0.030, STEEL, n=6)
    # the crack the face is weeping from
    crack = [(826.55, 8.73), (826.38, 8.45), (826.52, 8.20), (826.30, 7.95), (826.42, 7.66), (826.28, 7.42)]
    for (ax, ay), (bx, by) in zip(crack, crack[1:]):
        w = 0.012 + 0.018 * (ay - 7.4) / 1.3
        patch(p, [[(ax - w, ay, surf(ax - w, ay) + 0.022), (ax + w, ay, surf(ax + w, ay) + 0.022)],
                  [(bx - w, by, surf(bx - w, by) + 0.022), (bx + w, by, surf(bx + w, by) + 0.022)]], (0, 0, 1), "spl_dark")
    stain = [(8.20, 0.05, 0.04), (7.70, 0.16, 0.20), (7.00, 0.24, 0.42), (6.10, 0.30, 0.40), (5.20, 0.16, 0.22), (4.30, 0.05, 0.06)]
    patch(p, [[(826.4 - a + (a + b) * k / 4, y, surf(826.4 - a + (a + b) * k / 4, y) + 0.015) for k in range(5)] for y, a, b in stain], (0, 0, 1), WET)


def rebar(p):
    """Bent steel out of both broken ends (spl_dam_works)."""
    r = random.Random(5)
    for side, inward in ((0, -1.0), (1, 1.0)):
        for k in range(19):
            t = (k + 0.5 + r.uniform(-0.25, 0.25)) / 19
            y = (8.76, 8.14, 7.72)[k % 3]
            x = bite(side, t) + inward * 0.25
            z = face(x, 9.0) + (back(x) - face(x, 9.0)) * t
            out = -inward * r.uniform(0.35, 0.60 if y > 8.45 else 1.0)
            a = E(x, y, z)
            b = E(x + out * 0.8, y + r.uniform(-0.04, 0.06), z + r.uniform(-0.08, 0.08))
            c = E(x + out, y - r.uniform(0.05, 0.45), z + r.uniform(-0.25, 0.25))
            p.cyl(a, b, 0.014, RUST, n=6)
            p.cyl(b, c, 0.014, RUST, n=6)


def dam():
    p = Dam("spl_dam")
    r = random.Random(4)
    step = {c: r.uniform(-0.03, 0.03) for c in range(12)}

    def front(x, y):
        k = sum(1 for j in JOINTS if x > j)
        z = face(x, y) + step[k] + 0.012 * math.sin(x * 1.9 + y * 0.7)
        if min(abs(x - j) for j in JOINTS) < 1e-3:
            z -= 0.05
        if min(abs(y - j) for j in LIFTS) < 1e-3:
            z -= 0.025
        return z
    edges = [v for g in GATES for v in (g - HALF, g + HALF)]
    xs = sorted(set(lines(JOINTS, 760.0, 840.0, 2.0, 0.045)) | set(edges))
    ys = sorted(set(lines(LIFTS, -4.0, 8.62, 1.2, 0.03)) | {SILL, HEAD})
    hole = lambda x, y: any(abs(x - g) < HALF for g in GATES) and SILL < y < HEAD
    grid(p, xs, ys, front, DAM, hole)

    def surf(x, y):  # the face as meshed: between its grid lines
        i = min(max(int(np.searchsorted(xs, x)), 1), len(xs) - 1)
        j = min(max(int(np.searchsorted(ys, y)), 1), len(ys) - 1)
        u, v = (x - xs[i - 1]) / (xs[i] - xs[i - 1]), (y - ys[j - 1]) / (ys[j] - ys[j - 1])
        return ((front(xs[i - 1], ys[j - 1]) * (1 - u) + front(xs[i], ys[j - 1]) * u) * (1 - v)
                + (front(xs[i - 1], ys[j]) * (1 - u) + front(xs[i], ys[j]) * u) * v)
    breach(p, surf)
    for g in GATES:  # the openings: sill, head, cheeks
        a, b, deep = g - HALF, g + HALF, -31.0
        for q, m in (([(a, SILL, front(a, SILL) + 0.0), (b, SILL, front(b, SILL)), (b, SILL + 0.04, deep), (a, SILL + 0.04, deep)], WET if g in JAMMED else DAM),
                     ([(a, HEAD, deep), (b, HEAD, deep), (b, HEAD, front(b, HEAD)), (a, HEAD, front(a, HEAD))], DAM),
                     ([(a, SILL, front(a, SILL)), (a, SILL, deep), (a, HEAD, deep), (a, HEAD, front(a, HEAD))], DAM),
                     ([(b, SILL, deep), (b, SILL, front(b, SILL)), (b, HEAD, front(b, HEAD)), (b, HEAD, deep)], DAM)):
            p.raw(q, [(0, 1, 2, 3)], m)
        for s in (a - 0.32, b + 0.32):  # piers beside it
            z = face(s, SILL - 0.6)
            p.ebox(s - 0.30, s + 0.30, SILL - 1.0, 8.60, z - 1.6, z + 0.34, DAM, 0.05, 1)
        z = face(g, SILL)
        p.ebox(a - 0.02, b + 0.02, SILL - 0.34, SILL - 0.03, z - 0.5, z + 0.42, WET if g in JAMMED else DAM, 0.05, 1)  # the lip
    # cornice, deck, lake side
    lip = lambda x: face(x, 9.0)
    for y0, y1, d1, bevel, ends in ((8.56, 8.97, 0.36, 0.04, (821.55, 830.75)), (8.34, 8.56, 0.18, 0.03, (821.15, 831.35))):  # the cornice, gone in the gap
        p.along(lip, 760.0, 820.0, 4.0, y0, y1, -0.9, d1, DAM, bevel)
        p.along(lip, 832.0, 840.0, 4.0, y0, y1, -0.9, d1, DAM, bevel)
        p.along(lip, 820.0, ends[0], 4.0, y0, y1, -0.9, d1, DAM, bevel)
        p.along(lip, ends[1], 832.0, 4.0, y0, y1, -0.9, d1, DAM, bevel)
    dx = lines([764 + 8 * k for k in range(1, 9)], 760.0, 840.0, 4.0, 0.02)
    n = 5
    verts, faces = [], []
    dx = [x for x in dx if x <= CUT_L + 1e-3 or x >= CUT_R - 1e-3]
    for x in dx:
        joint = min(abs(x - (764 + 8 * k)) for k in range(1, 9)) < 1e-3
        for j in range(n + 1):
            z0, z1 = face(x, 9.0) + 0.30, back(x)
            verts.append((x, 9.0 - (0.03 if joint else 0.0) + 0.035 * math.sin(math.pi * j / n) - 0.035, z0 + (z1 - z0) * j / n))
    for i in range(len(dx) - 1):
        if dx[i] <= CUT_L + 1e-3 and dx[i + 1] >= CUT_R - 1e-3:
            continue
        for j in range(n):
            faces.append((i * (n + 1) + j, (i + 1) * (n + 1) + j, (i + 1) * (n + 1) + j + 1, i * (n + 1) + j + 1))
    p.raw(verts, faces, DAM)
    bx = [x for x in xs[::2] + [840.0] if x <= CUT_L + 1e-3 or x >= CUT_R - 1e-3]
    bx = sorted(set(bx) | {CUT_L, CUT_R})
    grid(p, bx, [6.6, 7.6, 8.3, 8.62, 8.98], lambda x, y: back(x), DAM, lambda x, y: CUT_L < x < CUT_R, flip=True)
    # parapets: low on the valley side (steel rails over it are in spl_dam_works), chest-high toward the lake
    w = (840.0 - 764.2) / 19  # the parapet's lengths
    for y0, y1, d0, d1, bevel, gap, ends in ((8.98, 9.42, -0.02, 0.28, 0.03, 0.04, (821.35, 830.95)), (9.40, 9.50, -0.07, 0.33, 0.025, 0.02, (820.75, 831.45))):
        p.along(lip, 764.2, 764.2 + 14 * w, w, y0, y1, d0, d1, DAM, bevel, gap)
        p.along(lip, 764.2 + 17 * w, 840.0, w, y0, y1, d0, d1, DAM, bevel, gap)
        p.along(lip, 764.2 + 14 * w, ends[0], 4.0, y0, y1, d0, d1, DAM, bevel, gap)
        p.along(lip, ends[1], 764.2 + 17 * w, 4.0, y0, y1, d0, d1, DAM, bevel, gap)
    hut0, hut1 = 803.9, 807.8
    q = (840.0 - hut1) / 8
    for a, b, c in ((760.0, hut0, hut0), (hut1, hut1 + 3 * q, 821.45), (831.15, hut1 + 6 * q, hut1 + 6 * q), (hut1 + 6 * q, 840.0, 840.0)):
        p.along(back, a, b, 4.0, 8.9, 9.86, 0.0, 0.34, DAM, 0.03, 0.05)
        p.along(back, a, b, 4.0, 9.84, 10.0, -0.07, 0.41, DAM, 0.03, 0.03)
    p.along(back, hut1 + 3 * q, 821.45, 4.0, 8.9, 9.86, 0.0, 0.34, DAM, 0.03, 0.02)  # the torn stubs
    p.along(back, hut1 + 3 * q, 820.85, 4.0, 9.84, 10.0, -0.07, 0.41, DAM, 0.03, 0.02)
    for x, z in ((764.35, face(764.35, 9) + 0.12), (839.8, face(839.8, 9) + 0.12), (839.8, back(839.8) + 0.17), (760.3, back(760.3) + 0.17)):  # end posts
        p.ebox(x - 0.32, x + 0.32, 8.7, 10.25, z - 0.32, z + 0.32, DAM, 0.05, 2)
        p.ebox(x - 0.40, x + 0.40, 10.2, 10.38, z - 0.40, z + 0.40, DAM, 0.05, 2)
    # both ends run on into the rock: no way round them into the lake
    for x0, x1, z0, z1 in ((755.6, 760.1, -34.62, -34.24), (839.75, 840.30, -36.70, -34.90)):
        p.ebox(x0, x1, 7.6, 9.86, z0, z1, DAM, 0.04, 1)
        p.ebox(x0 - 0.05, x1 + 0.05, 9.84, 10.0, z0 - 0.07, z1 + 0.07, DAM, 0.03, 1)
    for g in GATES:  # piers under the hoist houses, their lake-side pair stands in the water
        z = back(g) + 0.62
        for s in (-1, 1):
            p.ebox(g + s * 2.3 - 0.24, g + s * 2.3 + 0.24, 8.9, 13.05, z + 0.55, z + 1.0, DAM, 0.05, 1)
            p.ebox(g + s * 2.3 - 0.30, g + s * 2.3 + 0.30, 6.0, 13.05, z - 1.75, z - 1.2, DAM, 0.05, 1)
            p.ebox(g + s * 2.3 - 0.20, g + s * 2.3 + 0.20, 12.45, 13.02, z - 1.3, z + 0.7, DAM, 0.03, 1)
    # what the middle gate pours runs into a trench at the dam's foot, and out through the culvert
    for z0, z1 in ((-27.98, -27.72), (-26.72, -26.46)):
        p.ebox(795.2, 804.8, 0.94, 1.07, z0, z1, DAM, 0.02, 1)
    for x0, x1 in ((795.2, 795.46), (804.54, 804.8)):
        p.ebox(x0, x1, 0.94, 1.07, -27.8, -26.6, DAM, 0.02, 1)
    p.ebox(795.4, 804.6, 0.99, 1.012, -27.75, -26.7, "spl_dark", 0.0)
    # three steps up from the hall's roof to the crest: whoever has jumped down there gets back
    for k, (h, d) in enumerate(((8.05, 1.75), (8.60, 1.20), (9.05, 0.65))):
        z = face(817.2, 9.0) + 0.2
        p.ebox(816.4, 818.0, 7.4, h, z, z + d, DAM, 0.04, 1)
    # the terrace's edge over the lake: rubble masonry, broken toward the end
    x, k = 840.2, 0
    while x < 862.6:
        w = r.uniform(0.9, 1.7)
        h = r.uniform(0.62, 0.95) if x < 855 else r.uniform(0.2, 0.7)
        p.ebox(x, x + w - 0.03, 8.4, 9.0 + h, -36.85 + r.uniform(-.05, .05), -36.35 + r.uniform(-.05, .05), DAM, 0.07, 2)
        x += w
        k += 1
    # the crest hut, half over the water: the watch post
    zc = back(805.8)
    z0, z1 = zc - 2.0, zc + 1.45
    p.ebox(hut0 + 0.35, hut1 - 0.35, 3.0, 8.7, z0 + 0.2, zc + 0.1, DAM, 0.05, 1)  # its pier
    p.ebox(hut0, hut1, 8.6, 9.06, z0 - 0.1, z1, DAM, 0.03, 1)
    t = 0.24
    p.ebox(hut0, hut0 + t, 9.02, 11.6, z0, z1, DAM, 0.02, 1)
    p.ebox(hut1 - t, hut1, 9.02, 10.0, z0, z1, DAM, 0.02, 1)  # a long window east
    p.ebox(hut1 - t, hut1, 11.0, 11.6, z0, z1, DAM, 0.02, 1)
    p.ebox(hut1 - t, hut1, 9.9, 11.1, z0, z0 + 0.5, DAM, 0.02, 1)
    p.ebox(hut1 - t, hut1, 9.9, 11.1, z1 - 0.5, z1, DAM, 0.02, 1)
    p.ebox(hut0 + t, hut1 - t, 9.02, 10.0, z0, z0 + t, DAM, 0.02, 1)  # and north, over the lake
    p.ebox(hut0 + t, hut1 - t, 11.0, 11.6, z0, z0 + t, DAM, 0.02, 1)
    p.ebox(hut0 + t, hut0 + 1.0, 9.9, 11.1, z0, z0 + t, DAM, 0.02, 1)
    p.ebox(hut1 - 1.0, hut1 - t, 9.9, 11.1, z0, z0 + t, DAM, 0.02, 1)
    p.ebox(hut0 + t, hut0 + 0.95, 9.02, 11.6, z1 - t, z1, DAM, 0.02, 1)  # the doorway is x 804.85 .. 806.05
    p.ebox(hut0 + 2.15, hut1 - t, 9.02, 10.1, z1 - t, z1, DAM, 0.02, 1)
    p.ebox(hut0 + 2.15, hut0 + 2.45, 10.0, 11.6, z1 - t, z1, DAM, 0.02, 1)
    p.ebox(hut0 + 0.9, hut1 - t, 11.05, 11.6, z1 - t, z1, DAM, 0.02, 1)
    p.ebox(hut0 - 0.3, hut1 + 0.3, 11.58, 11.80, z0 - 0.3, z1 + 0.45, DAM, 0.05, 2)
    p.ebox(hut0 - 0.12, hut1 + 0.12, 11.78, 11.92, z0 - 0.12, z1 + 0.2, RUBBER, 0.03, 1)
    # coping and end piers of the chamber's walls (the walls are boxes in spillway.lua)
    p.ebox(763.9, 766.12, 9.56, 9.80, -28.0, -5.75, DAM, 0.05, 2)
    p.ebox(781.88, 784.12, 5.56, 5.78, -28.0, -5.75, DAM, 0.05, 2)
    for x0, x1, y in ((763.72, 766.28, 9.62), (781.72, 784.28, 5.62)):
        p.ebox(x0, x1, 0.9, 1.5, -6.6, -5.62, DAM, 0.06, 2)
        p.ebox(x0 + 0.1, x1 - 0.1, 1.45, y, -6.5, -5.72, DAM, 0.05, 2)
        for k in range(1, int(y / 1.6) + 1):
            if 0.9 + k * 1.6 > y:
                break
            p.ebox(x0 + 0.13, x1 - 0.13, 0.9 + k * 1.6 - 0.02, 0.9 + k * 1.6 + 0.02, -6.45, -5.70, "spl_dark", 0.0)
        p.ebox(x0, x1, y - 0.02, y + 0.34, -6.62, -5.60, DAM, 0.06, 2)
    for z in SLOTS:  # footings of the dock beams in the rock
        for x0, x1 in ((792.7, 794.10), (805.90, 807.3)):
            p.ebox(x0, x1, 3.95, 5.80, z - 0.52, z + 0.52, DAM, 0.07, 2)
        if z != SLOTS[0]:  # on the fall's side the rock is gone: these two stand on piers in the water
            p.ebox(793.05, 794.02, -4.0, 4.0, z - 0.33, z + 0.33, DAM, 0.06, 1)
            p.ebox(792.95, 794.08, -0.35, 0.28, z - 0.40, z + 0.40, WET, 0.05, 1)
    return p.build()


SLOTS = [-7.75, -10.6, -13.45]


def rail(p, pts, posts, h=1.0, mat=OXIDE):
    for a, b in zip(pts, pts[1:]):
        for y, r in ((h, 0.026), (h * 0.54, 0.018)):
            p.cyl(E(a[0], a[1] + y, a[2]), E(b[0], b[1] + y, b[2]), r, mat, n=8)
    for x, y, z in posts:
        p.cyl(E(x, y, z), E(x, y + h, z), 0.024, mat, n=8)


def works():
    p = Dam("spl_dam_works")
    for g0, g1 in zip(GATES, GATES[1:]):  # a walkway links the hoist houses
        z0, z1 = back(g0) + 0.62, back(g1) + 0.62
        a, b = (g0 + 2.4, 13.22, z0 + 0.35), (g1 - 2.4, 13.22, z1 + 0.35)
        p.beam(E(*a), E(*b), 0.06, PLATE, 0.8)
        for s in (-0.38, 0.38):
            u, v = (a[0], a[1], a[2] + s), (b[0], b[1], b[2] + s)
            n = max(2, round((v[0] - u[0]) / 1.8))
            rail(p, [u, v], [tuple(u[i] + (v[i] - u[i]) * k / n for i in range(3)) for k in range(n + 1)], 1.0)
    r = random.Random(9)
    for g in GATES:
        jam = g in JAMMED
        up = 0.62 if jam else 0.0
        zg = -30.86
        p.ebox(g - HALF, g + HALF, SILL + 0.05 + up, HEAD + 0.1 + up * 0.2, zg - 0.10, zg, RUST, 0.0)
        for k in range(4):  # ribs and girders of the leaf
            y = SILL + 0.16 + up + k * 0.46
            if y < HEAD - 0.05:
                p.ebox(g - HALF, g + HALF, y - 0.05, y + 0.05, zg - 0.02, zg + 0.20, OXIDE, 0.0)
        for k in range(5):
            x = g - HALF + 0.35 + k * 0.92
            p.ebox(x - 0.04, x + 0.04, SILL + 0.06 + up, HEAD, zg - 0.02, zg + 0.13, OXIDE, 0.0)
        for s in (-1, 1):  # guides
            p.ebox(g + s * (HALF - 0.07) - 0.07, g + s * (HALF - 0.07) + 0.07, SILL, HEAD, zg - 0.05, zg + 0.32, METAL, 0.0)
        if jam:  # someone drove timber under it so that it could not close
            for x, w, a in ((g - 1.45, 0.30, 5), (g + 0.35, 0.26, -7), (g + 1.55, 0.34, 3)):
                rot = Matrix.Rotation(math.radians(a), 3, "Y")
                p.box(E(x, SILL + 0.36, zg + 0.18), (w, 0.9, 0.58), "pbr_wood_end", 0.03, 1, rot)
            p.beam(E(g - 0.7, SILL + 0.10, zg + 0.75), E(g - 0.35, HEAD - 0.15, zg + 0.16), 0.16, "pbr_wood_end")
        # the hoist on the crest: a portal over the lake-side parapet, gearbox, stems
        z = back(g) + 0.62
        for s in (-1, 1):
            p.ebox(g + s * 1.9 - 0.24, g + s * 1.9 + 0.24, 8.98, 9.10, z - 0.21, z + 0.21, METAL, 0.01)
            p.ebox(g + s * 1.9 - 0.13, g + s * 1.9 + 0.13, 9.05, 11.9, z - 0.13, z + 0.13, ORANGE, 0.015)
            p.beam(E(g + s * 1.86, 11.1, z), E(g + s * 1.1, 11.85, z), 0.09, ORANGE)
            p.cyl(E(g + s * 1.2, 8.4, z - 0.92), E(g + s * 1.2, 12.1 + (0.5 if jam else 0), z - 0.92), 0.045, STEEL, n=8)
            p.ebox(g + s * 1.2 - 0.16, g + s * 1.2 + 0.16, 11.72, 12.0, z - 1.08, z - 0.60, DARK, 0.02)
        p.ebox(g - 2.15, g + 2.15, 11.82, 12.02, z - 0.16, z + 0.16, ORANGE, 0.01)
        # the hoist house on top: what one sees of the dam from below
        for q in (z - 1.5, z + 0.9):
            p.ebox(g - 2.5, g + 2.5, 13.02, 13.22, q - 0.11, q + 0.11, METAL, 0.0)
        p.ebox(g - 2.45, g + 2.45, 13.20, 15.05, z - 1.55, z + 0.95, CORR, 0.0)
        for x in (g - 2.45, g, g + 2.45):
            p.ebox(x - 0.06, x + 0.06, 13.18, 15.10, z - 1.60, z + 1.00, DARK, 0.0)
        for x in (g - 1.25, g + 1.25):
            p.ebox(x - 0.62, x + 0.62, 13.95, 14.65, z + 0.90, z + 0.985, "spl_pane", 0.0)
            p.ebox(x - 0.70, x + 0.70, 13.86, 13.95, z + 0.90, z + 1.02, DARK, 0.0)
        p.sheet([(-1.65, -0.25), (0, 0.42), (1.65, -0.25)], (E(g - 2.65, 15.20, z - 0.30), (0, 1, 0), (0, 0, 1), (1, 0, 0), 5.3), RUST, 0.06)
        p.ebox(g - 0.42, g + 0.42, 11.98, 12.52, z - 0.55, z + 0.30, PAINT, 0.05, 2)
        p.cyl(E(g + 0.42, 12.25, z - 0.1), E(g + 0.98, 12.25, z - 0.1), 0.19, DARK, n=16)
        p.cyl(E(g - 1.25, 11.95 + 0.17, z - 0.84), E(g + 1.25, 12.12, z - 0.84), 0.035, STEEL, n=8)
        p.ring(E(g - 0.55, 10.35, z + 0.22), (0, 1, 0), 0.24, 0.018, OXIDE, 20, 6)  # the hand wheel, on a pedestal
        p.ebox(g - 0.67, g - 0.43, 8.98, 10.5, z - 0.02, z + 0.18, PAINT, 0.02)
    for k in range(46):  # the trench's grate
        x = 795.55 + k * 0.2
        p.ebox(x - 0.016, x + 0.016, 1.012, 1.055, -27.74, -26.70, METAL, 0.0)
    # rails over the valley-side parapet
    f = lambda x: face(x, 9.0) + 0.13
    xs = [764.9 + 2.075 * k for k in range(37)]
    for part, stop in (([x for x in xs if x < 820.8], 820.8), ([x for x in xs if x > 831.5], 831.5)):
        ends = sorted({x for x in xs[::3] if x in part} | {stop})  # the old rail's own joints
        rail(p, [(x, 9.5, f(x)) for x in ends], [(x, 9.45, f(x)) for x in part], 0.62)
    rebar(p)
    # catwalks across the back of the chamber and the gorge
    for x0, x1 in ((766.1, 781.9), (794.6, 797.4), (802.6, 805.4)):  # (the middle one has been torn away by the water)
        y = 5.35 if x0 > 780 else 5.45
        w = lambda x: face(x, y - 0.4) + 0.08
        n = round((x1 - x0) / 1.6)
        p.along(w, x0, x1, 3.2, y - 0.05, y, 0.04, 0.95, PLATE, 0.0)
        for k in range(n + 1):
            x = x0 + 0.12 + (x1 - x0 - 0.24) * k / n
            p.beam(E(x, y - 0.10, w(x)), E(x, y - 0.10, w(x) + 0.98), 0.08, METAL)
            p.beam(E(x, y - 0.95, w(x) - 0.02), E(x, y - 0.12, w(x) + 0.86), 0.06, METAL)
        pts = [x0 + 0.12 + (x1 - x0 - 0.24) * k / n for k in range(n + 1)]
        rail(p, [(x, y, w(x) + 0.92) for x in pts[::2]] + ([(pts[-1], y, w(pts[-1]) + 0.92)] if n % 2 else []), [(x, y, w(x) + 0.92) for x in pts], 1.02)
    # a ladder from the catwalk down to the chamber's far shore, a cable tray, drain spouts
    for x in (767.3, 767.75):
        p.cyl(E(x, 1.0, face(767.5, 1) + 0.22), E(x, 6.5, face(767.5, 5.4) + 0.24), 0.022, OXIDE, n=8)
    for k in range(17):
        p.cyl(E(767.3, 1.25 + k * 0.30, face(767.5, 1.2) + 0.225), E(767.75, 1.25 + k * 0.30, face(767.5, 1.2) + 0.225), 0.014, OXIDE, n=6)
    p.along(lambda x: face(x, 8.2), 764.5, 771.5, 3.5, 8.12, 8.24, 0.02, 0.26, METAL, 0.0)
    p.along(lambda x: face(x, 8.2), 776.5, 786.5, 3.4, 8.12, 8.24, 0.02, 0.26, METAL, 0.0)
    for x in (769.6, 778.8, 796.4, 803.6, 819.5, 829.0):
        z = face(x, 7.9)
        p.cyl(E(x, 7.9, z - 0.15), E(x, 7.82, z + 0.26), 0.07, RUST, n=10)
    # aerial and lamp on the hut
    p.cyl(E(804.4, 11.9, -38.4), E(804.4, 15.2, -38.4), 0.03, STEEL, n=8)
    for k in range(4):
        p.cyl(E(803.9 + 0.06 * k, 13.4 + k * 0.45, -38.4), E(804.9 - 0.06 * k, 13.4 + k * 0.45, -38.4), 0.012, STEEL, n=6)
    p.ebox(805.3, 805.6, 11.25, 11.45, -35.5, -35.2, DARK, 0.02)
    return p.build()


WINDOWS = [817.2, 820.9, 829.1, 832.6, 836.1]


def hall():  # the turbine hall's street front (plane z = -6) and its roof edge
    p = Dam("spl_hall")
    p.ebox(813.8, 823.0, 0.92, 1.62, -6.2, -5.62, DAM, 0.06, 2)  # plinth, open at the door
    p.ebox(827.0, 840.2, 0.92, 1.62, -6.2, -5.62, DAM, 0.06, 2)
    for x in (814.6, 819.05, 822.6, 827.4, 830.85, 834.35, 839.2):
        p.ebox(x - 0.36, x + 0.36, 1.58, 6.85, -6.1, -5.70, DAM, 0.04, 1)
        for y in (2.9, 4.3, 5.7):
            p.ebox(x - 0.34, x + 0.34, y - 0.018, y + 0.018, -6.05, -5.685, "spl_dark", 0.0)
        p.ebox(x - 0.44, x + 0.44, 6.60, 6.90, -6.1, -5.60, DAM, 0.04, 1)
    p.ebox(813.7, 840.3, 6.88, 7.22, -6.3, -5.52, DAM, 0.05, 2)
    p.ebox(813.6, 840.4, 7.18, 7.46, -6.4, -5.38, DAM, 0.05, 2)
    p.ebox(813.7, 840.3, 7.42, 8.05, -6.35, -6.0, DAM, 0.04, 1)
    p.ebox(813.6, 840.4, 8.02, 8.18, -6.42, -5.92, DAM, 0.04, 1)
    for x in WINDOWS:  # tall steel windows; the panes are spl_hall_panes
        p.ebox(x - 1.02, x + 1.02, 3.06, 3.24, -6.02, -5.72, DAM, 0.03, 1)
        for s in (-1, 1):
            p.ebox(x + s * 0.95 - 0.06, x + s * 0.95 + 0.06, 3.22, 6.12, -6.02, -5.86, DARK, 0.0)
        p.ebox(x - 1.0, x + 1.0, 6.06, 6.20, -6.02, -5.86, DARK, 0.0)
        for k in range(1, 4):
            p.ebox(x - 0.95 + k * 0.475 - 0.022, x - 0.95 + k * 0.475 + 0.022, 3.22, 6.10, -6.02, -5.90, DARK, 0.0)
        for k in range(1, 5):
            p.ebox(x - 0.93, x + 0.93, 3.22 + k * 0.575 - 0.018, 3.22 + k * 0.575 + 0.018, -6.02, -5.905, DARK, 0.0)
    # the door: a steel frame, a canopy, the rail of the sliding leaf that stands open
    for s in (-1, 1):
        p.ebox(825 + s * 2.10 - 0.13, 825 + s * 2.10 + 0.13, 0.98, 4.35, -7.1, -5.72, OXIDE, 0.02)
    p.ebox(822.7, 827.3, 4.18, 4.44, -7.1, -5.72, OXIDE, 0.02)
    p.ebox(822.2, 827.8, 4.86, 4.96, -6.0, -4.55, CORR, 0.0)
    for s in (-1, 1):
        p.beam(E(825 + s * 2.5, 4.84, -4.7), E(825 + s * 2.5, 5.75, -5.72), 0.06, DARK)
        p.beam(E(825 + s * 2.5, 4.83, -5.75), E(825 + s * 2.5, 4.83, -4.6), 0.07, DARK)
    # the roof: a ridge of glass, two cowls, a chimney-thin mast with insulators
    p.ebox(816.0, 838.0, 7.45, 8.0, -19.6, -14.4, DAM, 0.04, 1)
    p.mesh([E(816.2, 7.98, -19.4), E(837.8, 7.98, -19.4), E(837.8, 7.98, -14.6), E(816.2, 7.98, -14.6), E(816.2, 9.3, -17.0), E(837.8, 9.3, -17.0)],
           [(0, 1, 5, 4), (2, 3, 4, 5), (1, 2, 5), (3, 0, 4), (0, 3, 2, 1)], "spl_pane")
    for k in range(13):
        x = 816.2 + k * 1.8
        for a, b in ((-19.45, -17.0), (-14.55, -17.0)):
            p.beam(E(x, 8.0, a), E(x, 9.33, b), 0.07, DARK)
    p.ebox(816.0, 838.0, 9.26, 9.38, -17.1, -16.9, DARK, 0.0)
    for x in (818.6, 835.2):
        z = -9.6
        p.cyl(E(x, 7.4, z), E(x, 8.7, z), 0.42, RUST, n=20)
        p.lathe([(0.42, 0), (0.80, 0.18), (0.80, 0.42), (0.30, 0.72), (0, 0.76)], RUST, at=E(x, 8.7, z), n=20)
    for k in range(3):
        x = 829.0 + k * 1.3
        p.cyl(E(x, 7.4, -7.4), E(x, 8.25, -7.4), 0.05, METAL, n=8)
        p.lathe([(0.05, 0), (0.13, 0.03), (0.05, 0.10), (0.13, 0.13), (0.05, 0.20), (0.13, 0.23), (0.05, 0.30), (0.03, 0.42), (0, 0.42)], "pbr_painted_metal.white", at=E(x, 8.2, -7.4), n=12)
    # where the roof meets the dam: a strip of lead over the joint; and a fence toward the terrace and the far crest
    p.along(lambda x: face(x, 7.4), 813.7, 840.1, 2.2, 7.03, 7.56, -0.10, 1.75, STEEL, 0.02)  # (over the ceiling, not in it)
    # bars with arms and barbed wire on top: from the skylight one could jump the bars alone. Along the roof's end, and
    # along the dam as far as the sheet piles, where the kerb is a jump high
    def bars(a, b, lean):
        a, b, lean = Vector(a), Vector(b), Vector(lean)
        at = lambda t, y, out=0.0: E(a.x + (b.x - a.x) * t + lean.x * out, y, a.y + (b.y - a.y) * t + lean.y * out)
        length = (b - a).length
        n = max(1, round(length / 2.17))
        for k in range(n + 1):
            p.cyl(at(k / n, 7.4), at(k / n, 10.35), 0.035, OXIDE, n=8)
            p.beam(at(k / n, 10.30), at(k / n, 11.55, 0.32), 0.05, OXIDE)
        for y in (7.75, 9.95):
            p.beam(at(0, y), at(1, y), 0.05, OXIDE)
        m = round(length / 0.158)
        for k in range(m):
            t = (k + 0.5) / m
            p.beam(at(t, 7.62), at(t, 10.22 + 0.05 * (k % 2)), 0.022, OXIDE)
        for i in range(5):
            y, out = 10.50 + 0.25 * i, 0.05 + 0.064 * i
            line = [at(k / (4 * n), y - 0.05 * math.sin((k % 4) / 4 * math.pi), out) for k in range(4 * n + 1)]
            for q, w in zip(line, line[1:]):
                p.beam(q, w, 0.016, RUST)
            for k in range(round(length / 0.25)):
                c = at((k + 0.4) * 0.25 / length, y, out)
                p.beam(c + Vector((-0.04, -0.02, -0.03)), c + Vector((0.04, 0.02, 0.03)), 0.010, RUST)
    bars((839.90, -28.2), (839.90, -5.30), (-1, 0))
    bars((831.35, -27.75), (839.90, -27.75), (0, 1))
    bars((831.35, -29.10), (831.35, -27.75), (-1, 0))
    # downpipes
    for x in (823.05 - 0.9, 837.7):
        p.cyl(E(x, 1.3, -5.60), E(x, 6.9, -5.60), 0.07, RUST, n=10)
        for y in (2.0, 3.8, 5.6):
            p.cyl(E(x, y - 0.03, -5.60), E(x, y + 0.03, -5.60), 0.095, METAL, n=10)
    return p.build()


def panes():
    p = Dam("spl_hall_panes")
    for x in WINDOWS:
        p.ebox(x - 0.93, x + 0.93, 3.22, 6.08, -6.0, -5.955, "spl_pane", 0.0)
    return p.build()


def board():  # the hall's gauge board, 4.4 m wide; its back is the plane y = 0, it faces -Y (engine +Z)
    p = Dam("spl_gauge_board")
    p.box((0, -0.10, 0.10), (4.5, 0.30, 0.20), DAM, 0.03, 1)
    p.box((0, -0.14, 1.22), (4.4, 0.28, 2.04), PAINT, 0.03, 2)
    p.box((0, -0.29, 1.62), (4.16, 0.02, 1.06), DARK, 0.004, 1)
    for k in range(3):
        x = -1.35 + 1.35 * k
        p.lathe([(0.40, 0.0), (0.42, 0.02), (0.42, 0.07), (0.36, 0.08), (0.35, 0.03)], METAL, (0, -1, 0), (x, -0.30, 1.66), 36)
        p.lathe([(0.355, 0.02), (0, 0.02)], "emit_dial", (0, -1, 0), (x, -0.30, 1.66), 36)
        for i in range(11):
            a = math.radians(225 - 27 * i)
            d = Vector((math.cos(a), 0, math.sin(a)))
            rot = Matrix.Rotation(-a + math.pi / 2, 3, "Y")
            p.box(Vector((x, -0.326, 1.66)) + d * 0.295, (0.012, 0.006, 0.075 if i % 5 == 0 else 0.045), DARK if i < 9 else OXIDE, 0.0, 1, rot)
    for k in range(9):  # switches and a lever
        x = -1.92 + 0.30 * k
        p.box((x, -0.30, 0.78), (0.11, 0.05, 0.15), DARK, 0.008, 1)
        p.cyl((x, -0.32, 0.78), (x, -0.40, 0.78 + (0.05 if k % 3 else -0.05)), 0.014, STEEL, n=8)
    p.box((1.45, -0.31, 0.72), (0.34, 0.06, 0.48), DARK, 0.01, 1)
    p.beam((1.45, -0.34, 0.60), (1.45, -0.62, 0.92), 0.035, STEEL)
    p.cyl((1.38, -0.62, 0.92), (1.52, -0.62, 0.92), 0.03, "pbr_painted_metal.red", n=10)
    for x in (-1.9, -1.5, 1.8, 2.0):
        p.cyl((x, -0.12, 2.2), (x, -0.12, 4.9), 0.035, METAL, n=10)
    return p.build()


def needle():  # turns round its origin
    p = Dam("spl_needle")
    p.box((0, -0.006, 0.105), (0.020, 0.008, 0.33), "pbr_painted_metal.red", 0.0)
    p.cyl((0, 0.0, 0), (0, -0.02, 0), 0.032, DARK, n=14)
    return p.build()


def pendant():  # a factory lamp on a rod; origin at the ceiling
    p = Dam("spl_pendant")
    p.cyl((0, 0, 0.02), (0, 0, -0.95), 0.018, DARK, n=8)
    p.cyl((0, 0, 0.0), (0, 0, -0.05), 0.09, METAL, n=14)
    p.lathe([(0.0, -0.90), (0.07, -0.90), (0.09, -1.04), (0.20, -1.12), (0.44, -1.30), (0.45, -1.33), (0.42, -1.32), (0.19, -1.15), (0.0, -1.12)], PAINT, n=28)
    return p.build()


def bulb():
    p = Dam("spl_pendant_bulb")
    p.lathe([(0.0, -1.13), (0.10, -1.15), (0.17, -1.24), (0.13, -1.34), (0.0, -1.38)], "spl_pane", n=20)
    return p.build()


ALL = {"spl_gauge_board": board, "spl_needle": needle, "spl_pendant": pendant, "spl_pendant_bulb": bulb, "spl_dam": dam, "spl_dam_works": works, "spl_hall": hall, "spl_hall_panes": panes}


def main(out, names):
    os.makedirs(out, exist_ok=True)
    for name in names or ALL:
        bo.reset()
        ob = ALL[name]()
        kit.export(ob, os.path.join(out, name + ".glb"))
        ob.data.calc_loop_triangles()
        print("OUT", json.dumps([name, len(ob.data.loop_triangles), [m.name for m in ob.data.materials]]), flush=True)


if __name__ == "__main__" and "--" in sys.argv:
    argv = sys.argv[sys.argv.index("--") + 1:]
    main(argv[0], argv[1:])
