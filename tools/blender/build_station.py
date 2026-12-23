"""tools/blender/build_station.py: the cable station at the end of the dam's crest, its cabin, line and pylons.

    blender -b --factory-startup -t 4 -P tools/blender/build_station.py -- assets/models [piece ...]

One local frame for all of it (assets/scripts/ending.lua has the same numbers): x across, +y (engine -Z) the way
the cable runs, z = 0 the terrace, z = DECK the floor of the pier. end_station, end_cable stand at the frame's
origin; end_wheel, end_weight, end_lever, end_lamp, end_cabin, end_cabin_glass, end_door and end_pylon have their
own (axle, top, pivot, hook, middle of the floor, same, same, height of the cable). Our own work, CC0.
"""
import math
import os
import random
import sys

import bpy
from mathutils import Matrix, Vector, noise

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_kit as kit  # noqa: E402

kit.MATS.update({
    "end_iron": ((0.13, 0.135, 0.14), 0.7, 0.4, 1.6, None),      # painted steel, dark and flaking
    "end_rust": ((0.31, 0.14, 0.07), 0.9, 0.2, 1.4, None),
    "end_red": ((0.33, 0.085, 0.05), 0.6, 0.1, 1.7, None),       # the cabin below the windows
    "end_cream": ((0.50, 0.45, 0.33), 0.6, 0.1, 1.7, None),      # and above
    "end_plate": ((0.30, 0.29, 0.28), 0.6, 0.8, 1.0, None),      # worn tread plate
    "end_concrete": ((0.50, 0.49, 0.46), 0.9, 0.0, 2.6, None),
    "end_wood": ((0.36, 0.27, 0.17), 0.8, 0.0, 0.8, None),
    "end_sheet": ((0.27, 0.16, 0.10), 0.8, 0.0, 1.0, None),      # corrugated roof
    "end_cable_steel": ((0.16, 0.16, 0.165), 0.5, 0.8, 0.5, None),
    "end_board": ((0.045, 0.055, 0.05), 0.9, 0.0, 1.0, None),
    "end_chalk": ((0.75, 0.74, 0.70), 1.0, 0.0, 1.0, None),
    "end_glow": ((1.0, 0.90, 0.70), 0.4, 0.0, 1.0, (1.0, 0.72, 0.38)),
    "end_glass": ((0.5, 0.6, 0.6), 0.1, 0.0, 1.0, None),
})
IRON, RUST, RED, CREAM, PLATE, CONC, WOOD, SHEET, STEEL, GLOW = ("end_iron", "end_rust", "end_red", "end_cream", "end_plate", "end_concrete",
                                                                 "end_wood", "end_sheet", "end_cable_steel", "end_glow")
DECK = 1.6
CABLE = 4.3                       # cable over the floor of the deck and of the cabin
CAB = Vector((-2.97, 3.9, DECK))  # the cabin at rest: middle of its floor
WHEEL = Vector((-1.52, -0.5, DECK + CABLE))
RAD = 1.45
SUPPORT = [(-0.5, 5.9), (42, 11.5), (92, 18.5), (142, 25.0), (195, 29.5), (255, 32.0)]  # y, height of the cable: wheel, then pylons
SAG = 0.019                       # of a span


def V(*a):
    return Vector(a)


def rx(d):
    return Matrix.Rotation(math.radians(d), 3, "X")


def ry(d):
    return Matrix.Rotation(math.radians(d), 3, "Y")


def rz(d):
    return Matrix.Rotation(math.radians(d), 3, "Z")


def raw(P, verts, faces, mat, smooth=True):
    me = bpy.data.meshes.new("m")
    me.from_pydata([tuple(v) for v in verts], [], faces)
    ob = bpy.data.objects.new("m", me)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    ob.data.materials.append(kit.material(mat))
    for p in me.polygons:
        p.use_smooth = smooth
    P.parts.append(ob)


def tube(P, pts, r, mat, n=8, close=False):
    pts = [Vector(p) for p in pts]
    verts, faces, u, m = [], [], None, len(pts)
    for i, p in enumerate(pts):
        a, b = (pts[(i + 1) % m], pts[i - 1]) if close else (pts[min(i + 1, m - 1)], pts[max(i - 1, 0)])
        d = (a - b).normalized()
        u = (d.orthogonal() if u is None else (u - d * u.dot(d))).normalized()
        w = d.cross(u)
        verts += [p + (u * math.cos(2 * math.pi * k / n) + w * math.sin(2 * math.pi * k / n)) * r for k in range(n)]
    for i in range(m if close else m - 1):
        j = (i + 1) % m
        faces += [(i * n + k, i * n + (k + 1) % n, j * n + (k + 1) % n, j * n + k) for k in range(n)]
    if not close:
        faces += [tuple(range(n))[::-1], tuple(range(len(verts) - n, len(verts)))]
    raw(P, verts, faces, mat)


def beam(P, a, b, h, w, mat, up=(0, 0, 1)):
    """A rolled I section from a to b, h high, w wide."""
    a, b = Vector(a), Vector(b)
    d = (b - a).normalized()
    u = Vector(up)
    u = (u - d * u.dot(d)).normalized()
    s = d.cross(u)
    R = Matrix((s, d, u)).transposed()
    c, L, t = (a + b) / 2, (b - a).length, 0.016
    P.box(c, (t, L, h - 2 * t), mat, 0, 1, R)
    for k in (-1, 1):
        P.box(c + u * k * (h / 2 - t / 2), (w, L, t), mat, 0.003, 1, R)


def rail(P, pts, posts, mat=IRON, top=1.06):
    """A pipe railing along points on the floor, posts at every point and `posts` between."""
    pts = [Vector(p) for p in pts]
    for a, b in zip(pts, pts[1:]):
        for z, r in ((top, 0.026), (top * 0.52, 0.018)):
            P.cyl(a + V(0, 0, z), b + V(0, 0, z), r, mat, n=8)
        for i in range(posts + 1):
            p = a.lerp(b, i / posts)
            P.cyl(p, p + V(0, 0, top), 0.022, mat, n=8)
            P.box(p + V(0, 0, 0.012), (0.10, 0.10, 0.022), mat, 0, 1)
    P.cyl(pts[-1], pts[-1] + V(0, 0, top), 0.022, mat, n=8)


def corrugated(P, origin, along, down, length, width, mat, pitch=0.12, amp=0.022):
    """A corrugated sheet: waves run along `along`, `width` the other way."""
    o, a, d = Vector(origin), Vector(along).normalized(), Vector(down).normalized()
    n = a.cross(d).normalized()
    m = max(int(length / (pitch / 4)), 4)
    verts, faces = [], []
    for t in (0.0, 0.006):
        for i in range(m + 1):
            s = length * i / m
            h = amp * math.cos(2 * math.pi * s / pitch)
            verts += [o + a * s + n * (h + t), o + a * s + d * width + n * (h + t)]
    k = 2 * (m + 1)
    for i in range(m):
        j = 2 * i
        faces += [(j, j + 1, j + 3, j + 2), (k + j, k + j + 2, k + j + 3, k + j + 1), (j, j + 2, k + j + 2, k + j), (j + 1, k + j + 1, k + j + 3, j + 3)]
    raw(P, verts, faces, mat)


def cable_at(y):
    for (y0, h0), (y1, h1) in zip(SUPPORT, SUPPORT[1:]):
        if y <= y1:
            k = (y - y0) / (y1 - y0)
            return h0 + (h1 - h0) * k - 4 * SAG * (y1 - y0) * k * (1 - k)
    return SUPPORT[-1][1]


def station():
    P = kit.Piece("end_station")
    r = random.Random(5)
    # the pier: a concrete plinth on the terrace, steel over the edge and the water
    P.box((0, -2.55, 0.62), (3.6, 4.0, 1.76), CONC, 0.03, 2)
    P.box((0, -2.55, 1.545), (3.72, 4.12, 0.11), CONC, 0.02, 1)
    for x in (-1.45, 0.0, 1.45):
        beam(P, (x, -0.7, DECK - 0.175), (x, 6.8, DECK - 0.175), 0.17, 0.11, IRON)
    for y in (0.35, 2.4, 4.5, 6.72):
        beam(P, (-1.8, y, DECK - 0.16), (1.8, y, DECK - 0.16), 0.13, 0.08, IRON)
    y = -0.44
    while y < 6.75:                                 # planks, none quite like the next, one mended
        w = 0.235
        P.box((r.uniform(-.015, .015), y + w / 2, DECK - 0.033 + r.uniform(-.004, .004)), (3.6 + r.uniform(-.05, .05), w - 0.014, 0.062), WOOD, 0.006, 1,
              rz(r.uniform(-0.3, 0.3)))
        y += w
    P.box((-1.02, 3.92, DECK + 0.004), (1.35, 0.98, 0.012), PLATE, 0.003, 1)            # the tread plate before the door
    P.box((-1.80, 3.92, DECK - 0.03), (0.06, 1.25, 0.10), "pbr_hazard", 0.004, 1)
    for x in (-1.45, 1.45):                         # legs down into the water, braced
        for yy in (2.4, 6.5):
            P.cyl((x, yy, -9.0), (x, yy, DECK - 0.25), 0.11, RUST, n=14)
            P.ring((x, yy, -0.15), (0, 0, 1), 0.115, 0.03, RUST, 14, 5)
        P.cyl((x, 2.4, -0.6), (x, 6.5, 1.15), 0.035, RUST, n=8)
        P.cyl((x, 6.5, -0.6), (x, 2.4, 1.15), 0.035, RUST, n=8)
    P.cyl((-1.45, 6.5, -0.6), (1.45, 6.5, 1.15), 0.035, RUST, n=8)
    # steps up from the west, with cheeks and a handrail
    for i in range(7):
        x0 = -1.86 - 0.30 * (7 - i)
        h = 0.2 * (i + 1)
        P.box((x0 + 0.15 + 0.01, -3.2, h / 2 - 0.15), (0.32, 1.8, h + 0.3), CONC, 0.012, 1)
        P.box((x0 + 0.02, -3.2, h - 0.012), (0.05, 1.78, 0.030), RUST, 0.004, 1)
    for yy in (-4.16, -2.24):
        a, b = V(-4.02, yy, 0.0), V(-1.92, yy, 1.4)
        P.cyl(a + V(0, 0, 0.98), b + V(0, 0, 1.24), 0.026, IRON, n=8)
        for k in (0, 0.5, 1):
            p = a.lerp(b, k)
            P.cyl(p - V(0, 0, 0.2), p + V(0, 0, 0.98 + 0.26 * k), 0.022, IRON, n=8)
    # rails: all round, open at the steps and where the cabin stands
    rail(P, [(-1.72, -2.12, DECK), (-1.72, 2.30, DECK)], 3)
    rail(P, [(-1.72, 5.52, DECK), (-1.72, 6.70, DECK), (1.72, 6.70, DECK), (1.72, 0.95, DECK)], 3)
    P.cyl((-1.72, 2.30, DECK + 1.06), (-1.72, 2.30, DECK + 1.10), 0.034, "pbr_hazard", n=8)
    # two portals, and the frame that holds the wheel over the west edge
    top = DECK + CABLE + 0.62
    for yy in (-1.9, 0.9):
        for x in (-1.66, 1.66):
            z0 = DECK - (0.1 if yy < 0 else 0.02)
            beam(P, (x, yy, z0), (x, yy, top), 0.16, 0.15, IRON, (1, 0, 0))
            P.box((x, yy, z0 + 0.035), (0.30, 0.30, 0.035), IRON, 0.004, 1)
            bolts(P, [(x + i * 0.11, yy + j * 0.11, z0 + 0.052) for i in (-1, 1) for j in (-1, 1)])
        beam(P, (-3.35, yy, top + 0.10), (2.05, yy, top + 0.10), 0.20, 0.12, IRON)
        for x, s in ((-1.66, 1), (1.66, -1), (-1.66, -1)):  # knees
            P.cyl((x, yy, top - 0.75), (x + s * 0.75, yy, top + 0.02), 0.030, IRON, n=8)
    for x in (WHEEL.x - 0.16, WHEEL.x + 0.16):
        beam(P, (x, -2.2, top - 0.07), (x, 1.2, top - 0.07), 0.13, 0.07, IRON)
    P.box((WHEEL.x, WHEEL.y, top - 0.04), (0.42, 0.42, 0.22), RUST, 0.02, 2)            # the bearing on its sled
    P.cyl((WHEEL.x, WHEEL.y, WHEEL.z + 0.10), (WHEEL.x, WHEEL.y, top + 0.16), 0.055, STEEL, n=14)
    # the roof: corrugated, a sheet missing at the lake end
    for k in range(6):
        if k == 5:
            continue
        x0 = -3.55 + k * 1.02
        z0 = top + 0.24 + (x0 + 3.55) * 0.09
        corrugated(P, (x0 + r.uniform(-.02, .02), -2.75 + r.uniform(-.06, .06), z0 + 0.012 * (k % 2)), (1, 0, 0.09), (0, 1, 0), 1.08, 4.35, SHEET)
    for yy in (-2.55, -0.5, 1.45):
        P.box((-0.85, yy, top + 0.21 + 2.70 * 0.09 - 0.035), (5.2, 0.06, 0.05), IRON, 0, 1, ry(-math.degrees(math.atan(0.09))))
    # shelter: sheet on the weather side with a gap to look through, the back, a bench
    corrugated(P, (1.80, -4.45, DECK + 2.35), (0, 1, 0), (0, 0, -1), 2.45, 1.05, SHEET)
    corrugated(P, (1.80, -4.45, DECK + 0.98), (0, 1, 0), (0, 0, -1), 2.45, 1.02, SHEET)
    corrugated(P, (1.80, -4.52, DECK + 2.35), (-1, 0, 0), (0, 0, -1), 3.50, 2.38, SHEET)
    for x, yy in ((1.74, -4.44), (-0.05, -4.44), (-1.68, -4.44), (1.74, -2.05)):
        P.box((x, yy, DECK + 1.2), (0.07, 0.07, 2.4), IRON, 0.006, 1)
    for z in (0.30, 1.30, 2.34):
        P.box((0.03, -4.465, DECK + z), (3.46, 0.035, 0.06), IRON, 0, 1)
        P.box((1.755, -3.25, DECK + z), (0.035, 2.35, 0.06), IRON, 0, 1)
    for i in range(4):
        P.box((0.72, -4.24 + i * 0.115, DECK + 0.44), (1.75, 0.098, 0.036), WOOD, 0.006, 1)
    for i in range(2):
        P.box((0.72, -4.36, DECK + 0.70 + i * 0.16), (1.75, 0.032, 0.115), WOOD, 0.006, 1)
    for x in (0.02, 1.42):
        P.box((x, -4.08, DECK + 0.21), (0.05, 0.40, 0.42), IRON, 0.006, 1)
        P.box((x, -4.375, DECK + 0.62), (0.05, 0.035, 0.50), IRON, 0.004, 1)
    # a slate on the back wall: a stroke for everyone carried over. Under the many, apart, two.
    P.box((-0.90, -4.405, DECK + 1.52), (0.86, 0.030, 0.62), WOOD, 0.006, 1)
    P.box((-0.90, -4.388, DECK + 1.52), (0.78, 0.016, 0.54), "end_board", 0.002, 1)
    for g in range(4):
        x0 = -1.235 + g * 0.180
        for i in range(4 if g < 3 else 3):
            P.box((x0 + i * 0.030, -4.378, DECK + 1.645 + r.uniform(-.008, .008)), (0.009, 0.004, 0.17), "end_chalk", 0, 1, ry(r.uniform(-6, 6)))
        if g < 3:
            P.box((x0 + 0.045, -4.3745, DECK + 1.645), (0.009, 0.004, 0.20), "end_chalk", 0, 1, ry(50))
    for x in (-0.70, -0.655):
        P.box((x, -4.378, DECK + 1.385), (0.012, 0.004, 0.18), "end_chalk", 0, 1, ry(r.uniform(-5, 5)))
    # odds and ends: a spool, a grease drum, coiled rope, a hung coat of oilcloth
    c = V(1.18, -2.85, DECK + 0.36)
    P.cyl(c - V(0.26, 0, 0), c + V(0.26, 0, 0), 0.20, STEEL, n=20)
    for i in range(9):
        P.ring(c + V(-0.22 + i * 0.055, 0, 0), (1, 0, 0), 0.225, 0.026, STEEL, 20, 5)
    for s in (-1, 1):
        P.cyl(c + V(s * 0.26, 0, 0), c + V(s * 0.31, 0, 0), 0.355, WOOD, n=22, bevel=0.008, seg=1)
        P.cyl(c + V(s * 0.31, 0, 0), c + V(s * 0.325, 0, 0), 0.08, IRON, n=10)
    P.cyl((-1.30, -1.45, DECK), (-1.30, -1.45, DECK + 0.42), 0.17, RUST, n=20, bevel=0.012, seg=1)
    P.ring((-1.30, -1.45, DECK + 0.14), (0, 0, 1), 0.172, 0.010, RUST, 20, 5)
    P.ring((-1.30, -1.45, DECK + 0.29), (0, 0, 1), 0.172, 0.010, RUST, 20, 5)
    for i in range(4):
        P.ring((1.35, 6.25, DECK + 0.03 + i * 0.042), (0.05 * (i % 2), 0.03, 1), 0.20 - 0.008 * i, 0.023, "bram_rope", 20, 6)
    # the counterweight's guides beside the shelter, and its rope over a sheave to the wheel's sled
    for s in (-1, 1):
        beam(P, (2.68 + s * 0.50, -3.0, -0.2), (2.68 + s * 0.50, -3.0, top - 0.12), 0.12, 0.10, IRON, (1, 0, 0))
    beam(P, (2.05, -3.0, top - 0.05), (3.3, -3.0, top - 0.05), 0.14, 0.10, IRON)
    P.box((2.68, -3.0, 0.02), (1.5, 0.9, 0.24), CONC, 0.02, 1)
    beam(P, (2.68, -3.0, top + 0.01), (1.66, -1.9, top + 0.01), 0.10, 0.08, IRON)
    P.cyl((2.68, -3.04, top - 0.24), (2.68, -2.96, top - 0.24), 0.17, RUST, n=22, bevel=0.008, seg=1)
    P.cyl((2.52, -3.0, top - 0.22), (WHEEL.x + 0.2, WHEEL.y - 0.05, top - 0.12), 0.014, STEEL, n=6)
    # the lever's stand and the arm the lamp hangs from
    P.box((-0.09, 3.26, DECK + 0.03), (0.34, 0.56, 0.05), IRON, 0.008, 1)
    for s in (-1, 1):
        P.box((-0.09 + s * 0.065, 3.26, DECK + 0.17), (0.022, 0.34, 0.26), RUST, 0.008, 1)
    seg = [V(-0.09, 3.26 + 0.34 * math.sin(a), DECK + 0.06 + 0.34 * math.cos(a)) for a in [math.radians(d) for d in range(-42, 43, 7)]]
    tube(P, seg, 0.018, IRON, 6)
    beam(P, (-0.55, 0.9, top - 0.02), (-0.55, 2.85, top - 0.02), 0.12, 0.08, IRON)
    P.cyl((-0.55, 0.95, top - 0.70), (-0.55, 1.75, top - 0.05), 0.024, IRON, n=8)
    P.ring((-0.55, 2.70, top - 0.11), (1, 0, 0), 0.035, 0.010, IRON, 12, 5)
    return P.build()


def bolts(P, pts, r=0.016, h=0.014):  # standing on a floor
    for x, y, z in pts:
        P.cyl((x, y, z), (x, y, z + h), r, "pbr_metal", n=6)


def wheel():
    P = kit.Piece("end_wheel")
    for z in (-0.045, 0.045):
        P.ring((0, 0, z), (0, 0, 1), RAD - 0.015, 0.036, RUST, 56, 8)
    P.cyl((0, 0, -0.03), (0, 0, 0.03), 0.30, IRON, n=26, bevel=0.01, seg=1)
    P.cyl((0, 0, -0.16), (0, 0, 0.14), 0.13, IRON, n=20, bevel=0.012, seg=2)
    P.ring((0, 0, 0), (0, 0, 1), RAD - 0.075, 0.034, RUST, 56, 6)
    for i in range(8):
        d = rz(45 * i) @ V(1, 0, 0)
        s = rz(90) @ d
        for k in (-1, 1):
            P.cyl(d * 0.24 + s * k * 0.05, d * (RAD - 0.08) + s * k * 0.02, 0.022, RED if i == 0 else RUST, n=7)
    P.cyl((0, 0, -0.20), (0, 0, -0.16), 0.07, "pbr_metal", n=14, bevel=0.006)
    return P.build()


def weight():  # hangs below its origin, the rope's end
    P = kit.Piece("end_weight")
    P.cyl((0, 0, -0.55), (0, 0, 0.0), 0.014, STEEL, n=6)
    P.ring((0, 0, -0.60), (0, 1, 0), 0.055, 0.016, IRON, 16, 6)
    P.box((0, 0, -0.70), (0.86, 0.30, 0.10), IRON, 0.012, 1)
    for i in range(6):
        P.box((0.006 * (i % 2), 0, -0.87 - i * 0.205), (0.80, 0.62, 0.195), RUST if i % 3 else IRON, 0.018, 1)
    for s in (-1, 1):
        P.cyl((s * 0.28, 0, -0.65), (s * 0.28, 0, -2.06), 0.020, STEEL, n=8)
        for z in (-0.85, -1.85):
            P.box((s * 0.435, 0, z), (0.07, 0.16, 0.10), IRON, 0.008, 1)
    return P.build()


def lever():  # upright at rest pose zero; turns about x at its origin (tools/gen_bram.py: LEVER, LONG)
    P = kit.Piece("end_lever")
    P.cyl((-0.09, 0, 0), (0.09, 0, 0), 0.035, "pbr_metal", n=14, bevel=0.005)
    P.box((0, 0, 0.50), (0.030, 0.085, 1.05), IRON, 0.008, 1)
    P.box((0, 0, 0.93), (0.034, 0.070, 0.34), RED, 0.008, 1)
    P.cyl((0, 0, 1.0), (0, 0, 1.30), 0.020, STEEL, n=10)
    P.cyl((0, 0, 1.25), (0, 0, 1.52), 0.027, "pbr_rubber", n=12, bevel=0.008)
    P.cyl((0, 0.045, 0.30), (0, 0.055, 1.18), 0.008, STEEL, n=6)                        # the latch rod
    P.box((0, 0.075, 1.22), (0.016, 0.085, 0.022), STEEL, 0.004, 1)
    P.box((0, 0, 0.345), (0.060, 0.060, 0.090), RUST, 0.008, 1)
    return P.build()


def lamp():  # on its chain, from the hook down
    P = kit.Piece("end_lamp")
    for i in range(17):
        P.ring((0, 0, -0.022 - i * 0.031), (1, 0, 0) if i % 2 else (0, 1, 0), 0.016, 0.0045, IRON, 9, 4)
    P.cyl((0, 0, -0.54), (0, 0, -0.60), 0.030, IRON, n=12, bevel=0.004)
    P.cyl((0, 0, -0.60), (0, 0, -0.67), 0.055, RED, r2=0.045, n=18, bevel=0.004, seg=1)
    P.cyl((0, 0, -0.735), (0, 0, -0.655), 0.270, RED, r2=0.070, n=28, bevel=0.0, seg=1)
    P.cyl((0, 0, -0.742), (0, 0, -0.736), 0.255, CREAM, n=28)
    P.cyl((0, 0, -0.80), (0, 0, -0.72), 0.050, GLOW, r2=0.070, n=18, bevel=0.012, seg=2)
    for k in range(3):
        a = math.pi * k / 3
        tube(P, [V(math.cos(a) * 0.095 * math.sin(t), math.sin(a) * 0.095 * math.sin(t), -0.735 - 0.095 * math.cos(t)) for t in
                 [math.radians(d) for d in range(-90, 91, 18)]], 0.0045, IRON, 5)
    return P.build()


W, L, H = 2.10, 3.00, 2.34        # the cabin
DOOR = 0.98


def cabin():
    P = kit.Piece("end_cabin")
    # floor: tread plate on a frame, two skids
    P.box((0, 0, -0.035), (W - 0.11, L - 0.11, 0.07), PLATE, 0.006, 1)
    P.box((0, 0, -0.115), (W, L, 0.10), IRON, 0.03, 2)
    for s in (-1, 1):
        P.box((s * 0.72, 0, -0.195), (0.09, L - 0.5, 0.07), RUST, 0.02, 1)
    for y in (-0.72, 0.05, 0.80):                   # where feet have polished it
        P.box((0.35 - 0.2 * y, y, 0.0025), (0.92, 0.56, 0.006), "pbr_metal.dark", 0.002, 1, rz(9 * y))

    def panel(c, s, z0, z1, mat, inner=CREAM):      # outer skin and lining
        n = V(*c).normalized()
        P.box((c[0], c[1], (z0 + z1) / 2), (s[0], s[1], z1 - z0), mat, 0.008, 1)
        off = n * -0.030
        P.box((c[0] + off.x, c[1] + off.y, (z0 + z1) / 2), (max(s[0] - 0.03, 0.018), max(s[1] - 0.03, 0.018), z1 - z0 - 0.04), inner, 0.004, 1)

    r = 0.16                                        # corner radius
    lo, hi = 0.86, 1.98                             # sill and head of the windows
    for sy in (-1, 1):
        for z0, z1, m in ((-0.06, lo, RED), (hi, H, CREAM)):
            panel((0, sy * (L / 2 - 0.02), 0), (W - 2 * r + 0.02, 0.036), z0, z1, m)
    for z0, z1, m in ((-0.06, lo, RED), (hi, H, CREAM)):
        panel((-(W / 2 - 0.02), 0, 0), (0.036, L - 2 * r + 0.02), z0, z1, m)
        for sy in (-1, 1):                          # the door side in two halves
            a, b = DOOR / 2, L / 2 - r + 0.01
            if z0 > 1:
                continue
            panel((W / 2 - 0.02, sy * (a + b) / 2, 0), (0.036, b - a), z0, z1, m)
    panel((W / 2 - 0.02, 0, 0), (0.036, L - 2 * r + 0.02), 2.06, H, CREAM)
    for sx in (-1, 1):                              # corners: quarter rounds, full height
        for sy in (-1, 1):
            c = V(sx * (W / 2 - r), sy * (L / 2 - r), 0)
            for z0, z1, m in ((-0.06, lo, RED), (lo, hi, IRON), (hi, H, CREAM)):
                verts, faces, n = [], [], 6
                rr = r if m != IRON else r - 0.012
                for rad in (rr, rr - 0.045):
                    for i in range(n + 1):
                        a = math.pi / 2 * i / n
                        d = V(sx * math.cos(a), sy * math.sin(a), 0) * rad
                        verts += [c + d + V(0, 0, z0), c + d + V(0, 0, z1)]
                k = 2 * (n + 1)
                for i in range(n):
                    q = 2 * i
                    fs = [(q, q + 2, q + 3, q + 1), (k + q, k + q + 1, k + q + 3, k + q + 2), (q + 1, q + 3, k + q + 3, k + q + 1), (q, k + q, k + q + 2, q + 2)]
                    faces += fs if sx * sy > 0 else [f[::-1] for f in fs]
                raw(P, verts, faces, m)
    # belts under and over the glass, mullions
    for z, h in ((lo, 0.055), (hi, 0.055)):
        for sy in (-1, 1):
            P.box((0, sy * (L / 2 - 0.022), z), (W - 2 * r + 0.04, 0.060, h), IRON, 0.008, 1)
        P.box((-(W / 2 - 0.022), 0, z), (0.060, L - 2 * r + 0.04, h), IRON, 0.008, 1)
        for sy in (-1, 1):
            a, b = DOOR / 2, L / 2 - r + 0.02
            P.box((W / 2 - 0.022, sy * (a + b) / 2, z), (0.060, b - a, h), IRON, 0.008, 1)
    for y in (-0.46, 0.46):
        P.box((-(W / 2 - 0.022), y, (lo + hi) / 2), (0.045, 0.045, hi - lo), IRON, 0.006, 1)
    P.box((0, -(L / 2 - 0.022), (lo + hi) / 2), (0.045, 0.045, hi - lo), IRON, 0.006, 1)
    for sy in (-1, 1):                              # the door's posts, its rail over the opening
        P.box((W / 2 - 0.028, sy * (DOOR / 2 + 0.012), 1.03), (0.066, 0.045, 2.10), IRON, 0.006, 1)
    P.box((W / 2 + 0.018, -0.50, 2.115), (0.030, 2.05, 0.045), IRON, 0.004, 1)
    P.box((W / 2 + 0.014, -0.50, 0.012), (0.020, 2.00, 0.022), IRON, 0.003, 1)
    P.box((W / 2 - 0.02, 0, 0.006), (0.09, DOOR - 0.02, 0.014), "pbr_hazard", 0.003, 1)
    # roof: a shallow vault with a gutter lip, three ribs
    n, verts, faces = 14, [], []
    for t in (0.0, -0.04):
        for y in (-L / 2 - 0.05, L / 2 + 0.05):
            for i in range(n + 1):
                x = (W / 2 + 0.05) * (2 * i / n - 1)
                verts.append(V(x, y, H + t + 0.20 * (1 - (x / (W / 2 + 0.05)) ** 2) + 0.02))
    m = n + 1
    for i in range(n):
        faces += [(i, i + 1, m + i + 1, m + i), (2 * m + i, 3 * m + i, 3 * m + i + 1, 2 * m + i + 1), (i, 2 * m + i, 2 * m + i + 1, i + 1),
                  (m + i, m + i + 1, 3 * m + i + 1, 3 * m + i)]
    faces += [(0, m, 3 * m, 2 * m), (n, 2 * m + n, 3 * m + n, m + n)]
    raw(P, verts, faces, CREAM)
    for sy in (-1, 1):                              # gables under the vault
        verts = [V((W / 2 - 0.02) * (2 * i / n - 1), sy * (L / 2 - 0.02), H - 0.03) for i in range(m)] + \
                [V((W / 2 - 0.02) * (2 * i / n - 1), sy * (L / 2 - 0.02), H - 0.01 + 0.20 * (1 - (2 * i / n - 1) ** 2)) for i in range(m)]
        fs = [(i, i + 1, m + i + 1, m + i) for i in range(n)]
        raw(P, verts, [f if sy < 0 else f[::-1] for f in fs], CREAM)
        raw(P, [v - V(0, sy * 0.012, 0) for v in verts], [f[::-1] if sy < 0 else f for f in fs], CREAM)
    for y in (-1.05, 0.0, 1.05):
        tube(P, [V(x, y, H + 0.035 + 0.20 * (1 - (x / (W / 2 + 0.05)) ** 2)) for x in [(W / 2 + 0.05) * (2 * i / 12 - 1) for i in range(13)]], 0.022, RED, 7)
    for s in (-1, 1):
        P.box((s * (W / 2 + 0.052), 0, H + 0.005), (0.035, L + 0.13, 0.055), RED, 0.008, 1)
    P.box((0, 0, H - 0.012), (W - 0.12, L - 0.12, 0.02), CREAM, 0, 1)                   # ceiling
    # inside: a bench at the back, hand rails under the glass, straps, the lamp
    for i in range(4):
        P.box((-0.16, -L / 2 + 0.135 + i * 0.098, 0.43), (1.55, 0.084, 0.030), WOOD, 0.005, 1)
    for x in (-0.82, 0.48):
        P.box((x, -L / 2 + 0.27, 0.21), (0.04, 0.34, 0.41), IRON, 0.005, 1)
    P.cyl((-(W / 2 - 0.115), -L / 2 + 0.35, 0.98), (-(W / 2 - 0.115), L / 2 - 0.35, 0.98), 0.020, "pbr_metal.brass", n=10)
    P.cyl((-(W / 2 - 0.35), L / 2 - 0.115, 0.98), ((W / 2 - 0.35), L / 2 - 0.115, 0.98), 0.020, "pbr_metal.brass", n=10)
    for y in (-0.8, 0.0, 0.8):
        P.cyl((-(W / 2 - 0.05), y, 0.98), (-(W / 2 - 0.125), y, 0.98), 0.013, IRON, n=7)
    for x in (-0.5, 0.0, 0.5):
        P.cyl((x, L / 2 - 0.05, 0.98), (x, L / 2 - 0.125, 0.98), 0.013, IRON, n=7)
    for s in (-1, 1):
        P.cyl((s * 0.52, -1.25, 2.14), (s * 0.52, 1.25, 2.14), 0.014, IRON, n=7)
        for y in (-0.55, 0.15, 0.85):
            tube(P, [V(s * 0.52, y, 2.14), V(s * 0.52, y - 0.035, 2.02), V(s * 0.52, y - 0.055, 1.90), V(s * 0.52, y, 1.87), V(s * 0.52, y + 0.055, 1.90),
                     V(s * 0.52, y + 0.035, 2.02), V(s * 0.52, y, 2.13)], 0.009, "bram_rope", 5)
    P.cyl((0, 0.10, H - 0.02), (0, 0.10, H - 0.06), 0.115, IRON, n=20, bevel=0.006, seg=1)
    P.cyl((0, 0.10, H - 0.15), (0, 0.10, H - 0.06), 0.060, GLOW, r2=0.085, n=18, bevel=0.018, seg=2)
    for k in range(3):
        a = math.pi * k / 3
        tube(P, [V(math.cos(a) * 0.105 * math.sin(t), 0.10 + math.sin(a) * 0.105 * math.sin(t), H - 0.055 - 0.115 * math.cos(t)) for t in
                 [math.radians(d) for d in range(-90, 91, 18)]], 0.005, IRON, 5)
    # the hanger: two bars up from the roof to a carriage with four wheels on the cable
    P.box((0, 0, H + 0.24), (0.34, 1.30, 0.09), IRON, 0.02, 1)
    tube(P, [V(0, -0.55, H + 0.25), V(0.02, -0.40, H + 0.75), V(0.15, -0.20, H + 1.35), V(0.17, -0.10, CABLE + 0.10)], 0.040, RUST, 10)
    tube(P, [V(0, 0.55, H + 0.25), V(0.02, 0.40, H + 0.75), V(0.15, 0.20, H + 1.35), V(0.17, 0.10, CABLE + 0.10)], 0.040, RUST, 10)
    P.cyl((0.07, -0.33, H + 0.95), (0.07, 0.33, H + 0.95), 0.022, IRON, n=8)
    P.box((0.155, 0, CABLE + 0.10), (0.05, 1.10, 0.13), IRON, 0.015, 1)
    for y in (-0.44, -0.16, 0.16, 0.44):
        P.cyl((-0.035, y, CABLE + 0.105), (0.035, y, CABLE + 0.105), 0.088, STEEL, n=18, bevel=0.006, seg=1)
        P.cyl((-0.05, y, CABLE + 0.105), (0.15, y, CABLE + 0.105), 0.020, "pbr_metal", n=8)
    P.box((0.07, 0, CABLE - 0.02), (0.18, 0.14, 0.10), RED, 0.012, 1)                   # the grip on the cable
    return P.build()


def cabin_glass():
    P = kit.Piece("end_cabin_glass")
    r, lo, hi = 0.16, 0.885, 1.955
    G = "end_glass"

    def pane(c, s):
        P.box(c, s, G, 0, 1)
    z, h = (lo + hi) / 2, hi - lo
    pane((0, L / 2 - 0.022, z), (W - 2 * r, 0.008, h))
    for sx in (-1, 1):
        pane((sx * (W / 2 - r) / 2 + sx * 0.006, -(L / 2 - 0.022), z), (W / 2 - r - 0.03, 0.008, h))
    e = L / 2 - r
    for y0, y1 in ((-e, -0.485), (-0.435, 0.435), (0.485, e)):
        pane((-(W / 2 - 0.022), (y0 + y1) / 2, z), (0.008, y1 - y0, h))
    for sy in (-1, 1):
        a = DOOR / 2 + 0.035
        pane((W / 2 - 0.022, sy * (a + e) / 2, z), (0.008, e - a, h))
    return P.build()


def door():  # shut; it slides back (-y) along its rail
    P = kit.Piece("end_door")
    x = W / 2 + 0.034
    P.box((x, 0, 0.46), (0.030, DOOR + 0.06, 0.86), RED, 0.008, 1)
    P.box((x, 0, 2.02), (0.030, DOOR + 0.06, 0.12), CREAM, 0.008, 1)
    for s in (-1, 1):
        P.box((x, s * (DOOR / 2 - 0.02), 1.42), (0.030, 0.095, 1.10), CREAM, 0.008, 1)
    P.box((x + 0.003, 0, 0.90), (0.050, DOOR + 0.03, 0.05), IRON, 0.006, 1)
    for s in (-1, 1):
        P.box((x + 0.012, s * 0.30, 0.46), (0.020, 0.030, 0.70), IRON, 0.004, 1)
        P.cyl((x - 0.012, s * 0.36, 2.115), (x + 0.012, s * 0.36, 2.115), 0.034, "pbr_metal", n=12)
        P.box((x + 0.012, s * 0.36, 2.07), (0.012, 0.045, 0.10), IRON, 0.003, 1)
    for k in (-1, 1):
        P.cyl((x + k * 0.045, 0.40, 1.00), (x + k * 0.045, 0.40, 1.28), 0.013, "pbr_metal.brass", n=8)
        for z in (1.01, 1.27):
            P.cyl((x, 0.40, z), (x + k * 0.05, 0.40, z), 0.011, "pbr_metal.brass", n=7)
    return P.build()


def door_glass():
    P = kit.Piece("end_door_glass")
    P.box((W / 2 + 0.034, 0, 1.43), (0.008, DOOR - 0.13, 1.06), "end_glass", 0, 1)
    return P.build()


def pylon():  # origin: the middle between the two strands, at the height of the cable
    P = kit.Piece("end_pylon")
    foot, deep = 1.9, 46.0

    def leg(sx, sy, z):
        k = max(0.0, -z - 6.0) / (deep - 6.0)      # straight past the cabin, then spreading; nearer the empty strand
        return V(0.36 + sx * (0.24 + (foot - 0.24) * k), sy * (0.34 + (foot - 0.34) * k), z)
    for sx in (-1, 1):
        for sy in (-1, 1):
            P.cyl(leg(sx, sy, -deep), leg(sx, sy, 0.9), 0.095, RUST, r2=0.060, n=8)
    z = 0.4
    while z > -deep + 3:
        d = 1.5 + 2.2 * (-z / deep)
        for sx, sy, tx, ty in ((-1, -1, 1, -1), (1, -1, 1, 1), (1, 1, -1, 1), (-1, 1, -1, -1)):
            P.cyl(leg(sx, sy, z), leg(tx, ty, z - d), 0.030, RUST, n=5)
            P.cyl(leg(tx, ty, z), leg(sx, sy, z - d), 0.030, RUST, n=5)
            P.cyl(leg(sx, sy, z), leg(tx, ty, z), 0.034, IRON, n=5)
        z -= d
    beam(P, (-2.15, 0, 0.50), (2.15, 0, 0.50), 0.26, 0.16, IRON)
    for s in (-1, 1):
        P.cyl((0.36 + s * 0.15, 0, 1.20), (s * 2.05, 0, 0.60), 0.030, RUST, n=6)
        x = s * RAD
        P.box((x - 0.16, 0, 0.20), (0.05, 0.10, 0.62), IRON, 0.01, 1)                   # hung from the arm, clear of the hanger
        P.box((x - 0.16, 0, -0.105), (0.05, 1.7, 0.09), IRON, 0.01, 1)
        for y in (-0.70, -0.24, 0.24, 0.70):
            P.cyl((x - 0.17, y, -0.125), (x + 0.03, y, -0.125), 0.105, RUST, n=14, bevel=0.006, seg=1)
    P.cyl((0.36, 0, 0.6), (0.36, 0, 1.55), 0.030, RUST, n=6)
    return P.build()


def cable():
    P = kit.Piece("end_cable")
    ys = [WHEEL.y]
    for (y0, _), (y1, _) in zip(SUPPORT, SUPPORT[1:]):
        n = 14
        ys += [y0 + (y1 - y0) * (i + 1) / n for i in range(n)]
    for x in (WHEEL.x - RAD, WHEEL.x + RAD):
        tube(P, [V(x, y, cable_at(y)) for y in ys], 0.027, STEEL, 6)
    tube(P, [V(WHEEL.x + RAD * math.cos(a), WHEEL.y - RAD * math.sin(a), WHEEL.z) for a in [math.pi * i / 24 for i in range(25)]], 0.027, STEEL, 6)
    return P.build()


PIECES = {"end_station": station, "end_wheel": wheel, "end_weight": weight, "end_lever": lever, "end_lamp": lamp, "end_cabin": cabin,
          "end_cabin_glass": cabin_glass, "end_door": door, "end_door_glass": door_glass, "end_pylon": pylon, "end_cable": cable}
kit.MATS.setdefault("bram_rope", ((0.40, 0.31, 0.19), 0.9, 0.0, 0.3, None))
kit.MATS.setdefault("pbr_metal.brass", ((0.80, 0.55, 0.25), 0.4, 1.0, 1.0, None))

if __name__ == "__main__" and "--" in sys.argv:
    argv = sys.argv[sys.argv.index("--") + 1:]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    keep = []
    for name in argv[1:] or PIECES:
        ob = PIECES[name]()
        ob.data.calc_loop_triangles()
        path = os.path.join(argv[0], name + ".glb")
        kit.export(ob, path)
        print("END", name, len(ob.data.loop_triangles), "triangles", os.path.getsize(path) // 1024, "KB", [round(v, 2) for v in ob.dimensions])
        ob.hide_set(True)
        keep.append(ob)
