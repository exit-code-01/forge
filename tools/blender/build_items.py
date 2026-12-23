"""Things one picks up, keeps them in, or finds at work: scrap, wire, lenses, a plan tube, a drive coil, a
transport case, a dead body's pack and KEEPER's lock on a glass tube.

Run:  blender -b --factory-startup -P tools/blender/build_items.py -- <out dir> [names...]     (project-authored, CC0)

All: origin at the bottom centre, front toward -Y (engine +Z), real metres. Parts that the game lights are files
of their own with the same origin as their model: itm_heart_legs_glow, itm_pack_lamp, tube_lock_eye.
itm_case_lid's origin is on its hinge: spawn it at CASE_HINGE from the case's origin (0, 0.38, -0.30 in the engine).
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
import build_outdoor as bo  # noqa: E402
from build_outdoor import DARK, METAL, STEEL, RUBBER, RUST, OLIVE  # noqa: E402

BRASS, WHITE, ORANGE, BLACKPAINT = "pbr_metal.brass", "pbr_painted_metal.white", "pbr_painted_metal.orange", "pbr_painted_metal.dark"
COPPER, CLOTH, LEATHER, PAPER = "cable_copper", "pbr_wall_plaster.canvas", "wren_leather", "spl_paper"
CREAM, RED, AMBER = "end_cream", "end_red", "emit_amber"
LENS, BLUE, INK, FOAM, LOCK = "itm_lens", "itm_blueprint", "itm_ink", "itm_foam", "itm_lock"
kit.MATS.update({BRASS: ((0.80, 0.55, 0.25), 0.4, 1.0, 1.0, None), COPPER: ((0.45, 0.20, 0.08), 0.35, 1.0, 1.0, None),
                 CLOTH: ((0.30, 0.31, 0.22), 1.0, 0.0, 1.0, None), LEATHER: ((0.15, 0.078, 0.036), 0.75, 0.0, 1.0, None),
                 PAPER: ((0.62, 0.59, 0.50), 1.0, 0.0, 1.0, None), CREAM: ((0.56, 0.50, 0.37), 0.5, 0.0, 1.7, None),
                 RED: ((0.36, 0.085, 0.05), 0.6, 0.1, 1.7, None), LENS: ((0.30, 0.62, 0.70), 0.05, 0.0, 1.0, None),
                 BLUE: ((0.015, 0.045, 0.16), 0.85, 0.0, 1.0, None), INK: ((0.75, 0.83, 0.92), 0.8, 0.0, 1.0, None),
                 FOAM: ((0.075, 0.078, 0.085), 0.95, 0.0, 1.0, None), LOCK: ((0.66, 0.68, 0.69), 0.28, 0.25, 1.7, None)})
R = lambda axis, deg: Matrix.Rotation(math.radians(deg), 3, axis)
V = Vector


def piece(name):
    p = bo.Prop(name)
    p.hair = 0.00012  # small things: the kit's usual offset would show
    return p


def sweep(p, pts, r, mat, n=8, closed=False):
    """A round bar along a path (parallel transport), ends capped. r may be a list."""
    pts = [V(q) for q in pts]
    m = len(pts)
    rs = r if isinstance(r, list) else [r] * m
    tan = [(pts[(i + 1) % m if closed else min(i + 1, m - 1)] - pts[(i - 1) % m if closed else max(i - 1, 0)]).normalized() for i in range(m)]
    side = tan[0].orthogonal().normalized()
    verts = []
    for i in range(m):
        side = (side - tan[i] * side.dot(tan[i])).normalized()
        up = tan[i].cross(side)
        verts += [pts[i] + (side * math.cos(2 * math.pi * k / n) + up * math.sin(2 * math.pi * k / n)) * rs[i] for k in range(n)]
    faces = []
    for i in range(m if closed else m - 1):
        j = (i + 1) % m
        for k in range(n):
            faces.append((i * n + k, i * n + (k + 1) % n, j * n + (k + 1) % n, j * n + k))
    if not closed:
        faces += [tuple(range(n))[::-1], tuple((m - 1) * n + k for k in range(n))]
    return p.mesh(verts, faces, mat)


def smooth_path(pts, k=6):  # Catmull-Rom
    pts = [V(q) for q in pts]
    q = [pts[0]] + pts + [pts[-1]]
    out = []
    for a, b, c, d in zip(q, q[1:], q[2:], q[3:]):
        for i in range(k):
            t = i / k
            out.append(0.5 * ((2 * b) + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    return out + [pts[-1]]


def prism(p, outline, z0, z1, mat, rot=None, at=(0, 0, 0)):
    """A flat outline [(x, y)...] given thickness, turned and moved."""
    m = Matrix.Translation(V(at)) @ (rot.to_4x4() if rot else Matrix())
    n = len(outline)
    verts = [m @ V((x, y, z)) for z in (z0, z1) for x, y in outline]
    faces = [(i, (i + 1) % n, (i + 1) % n + n, i + n) for i in range(n)] + [tuple(range(n))[::-1], tuple(range(n, 2 * n))]
    return p.mesh(verts, faces, mat)


def gear(p, at, r, teeth, thick, mat, rot=None, bore=0.3):
    outline = []
    for i in range(teeth):
        for f, k in ((0.0, 0.82), (0.18, 1.0), (0.45, 1.0), (0.63, 0.82)):
            a = 2 * math.pi * (i + f) / teeth
            outline.append((r * k * math.cos(a), r * k * math.sin(a)))
    m = Matrix.Translation(V(at)) @ (rot.to_4x4() if rot else Matrix())
    n = len(outline)
    inner = [(r * bore * math.cos(math.atan2(y, x)), r * bore * math.sin(math.atan2(y, x))) for x, y in outline]
    verts = [m @ V((x, y, z)) for loop in (outline, inner) for z in (0, thick) for x, y in loop]
    faces = []
    for i in range(n):
        j = (i + 1) % n
        faces += [(i, j, j + n, i + n), (2 * n + i, 3 * n + i, 3 * n + j, 2 * n + j),
                  (i, 2 * n + i, 2 * n + j, j), (n + i, n + j, 3 * n + j, 3 * n + i)]
    p.mesh(verts, faces, mat)
    p.ring(m @ V((0, 0, thick)), m.to_3x3() @ V((0, 0, 1)), r * (bore + 0.12), r * 0.07, mat, 14, 4)


def bolt(p, at, d, r, length, mat=STEEL):
    at, d = V(at), V(d).normalized()
    p.cyl(at, at + d * r * 0.9, r * 1.8, mat, n=6, bevel=r * 0.18, seg=1)
    p.cyl(at + d * r * 0.9, at + d * (r * 0.9 + length), r * 0.85, mat, n=8)
    for k in range(int(length * 0.55 / (r * 0.55))):
        p.ring(at + d * (r * 0.9 + length * 0.42 + k * r * 0.55), d, r * 0.85, r * 0.16, mat, 8, 3)


def mark(p, c, normal, up, r, worn=False, seed=3):
    """KEEPER's old service mark in enamel: a circle with a small house in it."""
    c, n, u = V(c), V(normal).normalized(), V(up).normalized()
    s = u.cross(n).normalized()  # to the right, seen from the front
    u = n.cross(s)
    at = lambda x, y, lift=0.0: c + s * x + u * y + n * (lift * r)
    rng = random.Random(seed)
    k = 28
    if not worn:
        p.cyl(at(0, 0, -0.10), at(0, 0, 0.04), r, CREAM, n=k, bevel=r * 0.03, seg=1)
    else:  # the enamel has come off on the right
        outline = [(r * math.cos(2 * math.pi * i / k), r * math.sin(2 * math.pi * i / k)) for i in range(k)]
        outline = [(min(x, r * (0.24 + 0.24 * rng.random())), y) for x, y in outline]
        verts = [at(x, y, z) for z in (-0.06, 0.04) for x, y in outline]
        p.mesh(verts, [(i, (i + 1) % k, (i + 1) % k + k, i + k) for i in range(k)] + [tuple(range(k))[::-1], tuple(range(k, 2 * k))], CREAM)
    w = r * (0.048 if worn else 0.075)
    arc = [at(r * 0.82 * math.cos(a), r * 0.82 * math.sin(a), 0.08) for a in (2 * math.pi * i / 36 for i in range(36))]
    if worn:
        sweep(p, arc[8:30], w, RED, 6)
        sweep(p, arc[1:4], w * 0.7, RED, 6)
    else:
        sweep(p, arc, w, RED, 6, closed=True)
    house = [(-0.36, -0.40), (-0.36, 0.08), (-0.50, 0.08), (0.0, 0.50), (0.50, 0.08), (0.36, 0.08), (0.36, -0.40)]
    pts = [at(x * r, y * r, 0.09) for x, y in house]
    for i, (a, b) in enumerate(zip(pts, pts[1:] + pts[:1])):
        if not (worn and i in (3, 4)):
            p.cyl(a, b, w * 0.8, RED, n=6)
    door = [at(x * r, y * r, 0.09) for x, y in ((-0.10, -0.40), (-0.10, -0.12), (0.10, -0.12), (0.10, -0.40))]
    for a, b in zip(door, door[1:]):
        p.cyl(a, b, w * 0.55, RED, n=6)


# ---------------------------------------------------------------- what one gathers
def itm_scrap():
    p = piece("itm_scrap")
    # a bent plate with a torn corner and two rivet holes, leaning on the rest
    p.sheet([(-0.17, 0.0), (-0.02, 0.006), (0.04, 0.035), (0.075, 0.11)], ((-0.01, -0.02, 0.008), (1, 0, 0), (0, 0, 1), (0, 1, 0), 0.15), RUST, 0.014)
    for x, y in ((-0.14, 0.01), (-0.14, 0.10), (-0.08, 0.01)):
        p.ring((x, y, 0.028), (0, 0, 1), 0.011, 0.0035, METAL, 8, 3)
    gear(p, (-0.055, -0.045, 0.042), 0.078, 14, 0.026, METAL, R("X", 8) @ R("Y", -6))
    gear(p, (0.105, 0.045, 0.0), 0.052, 10, 0.022, BRASS, R("Z", 20))
    # a hinge, open
    for s, ang, mat in ((-1, 0, STEEL), (1, 38, STEEL)):
        rot = R("Z", -28) @ R("X", ang if s > 0 else 0)
        o = V((0.06, -0.10, 0.012))
        p.box(o + rot @ V((0, s * 0.032, 0)), (0.115, 0.050, 0.008), mat, 0.002, 1, rot)
        for k in (-0.035, 0.03):
            p.cyl(o + rot @ V((k, s * 0.036, 0.002)), o + rot @ V((k, s * 0.036, 0.007)), 0.0085, DARK, n=10)
    for k in range(5):
        rot = R("Z", -28)
        a = V((0.06, -0.10, 0.012)) + rot @ V((-0.058 + k * 0.023, 0, 0))
        p.cyl(a, a + rot @ V((0.021, 0, 0)), 0.0115, METAL if k % 2 else STEEL, n=10)
    bolt(p, (-0.15, -0.085, 0.018), (1, -0.25, 0), 0.010, 0.075)
    bolt(p, (0.135, -0.055, 0.017), (-0.3, -1, 0), 0.009, 0.055, METAL)
    bolt(p, (0.01, 0.03, 0.062), (0.5, -0.4, 0.55), 0.010, 0.060, BRASS)
    for x, y, z in ((0.035, -0.135, 0.005), (-0.10, -0.12, 0.005), (0.155, 0.0, 0.005)):
        p.ring((x, y, z), (0, 0, 1), 0.012, 0.0045, STEEL, 10, 4)
    sweep(p, smooth_path([(-0.15, 0.09, 0.022), (-0.04, 0.115, 0.024), (0.07, 0.10, 0.045), (0.13, 0.02, 0.05)], 4), 0.017, METAL, 8)
    p.ring((-0.15, 0.09, 0.022), (1, 0.23, 0), 0.02, 0.006, STEEL, 10, 4)
    p.box((0.015, -0.005, 0.052), (0.075, 0.052, 0.012), ORANGE, 0.004, 1, R("Z", 35) @ R("Y", -18))
    return p.build()


def itm_wire():
    p = piece("itm_wire")
    rng = random.Random(7)
    turns, per = 9, 19
    pts = []
    for i in range(turns * per + 1):
        t = i / per
        a = 2 * math.pi * t
        layer = i // per
        rad = 0.122 + 0.016 * math.sin(layer * 2.4) + 0.004 * math.sin(a * 3 + layer)
        z = 0.012 + 0.0062 * t + 0.006 * math.sin(a * 2 + layer * 1.7)
        pts.append((rad * math.cos(a), rad * math.sin(a), z))
    sweep(p, pts, 0.0062, COPPER, 5)
    end = V(pts[-1])
    sweep(p, smooth_path([end, (0.14, 0.05, 0.085), (0.175, -0.03, 0.05), (0.165, -0.11, 0.006), (0.11, -0.16, 0.006)], 4), 0.0062, COPPER, 5)
    sweep(p, smooth_path([pts[0], (0.11, -0.085, 0.01), (0.02, -0.165, 0.006), (-0.08, -0.16, 0.012), (-0.135, -0.125, 0.04)], 4), 0.0062, COPPER, 5)
    for a in (math.radians(150), math.radians(330), math.radians(55)):  # tied with strips of cloth
        c = V((0.123 * math.cos(a), 0.123 * math.sin(a), 0.040))
        tang = (-math.sin(a), math.cos(a), 0)
        for k in (-1, 0, 1):
            p.ring(c + V(tang) * k * 0.008, tang, 0.035, 0.0055, CLOTH, 10, 4)
        top = c + V((0, 0, 0.038))
        out = V((math.cos(a), math.sin(a), 0))
        for s in (-1, 1):
            sweep(p, smooth_path([top, top + out * 0.02 + V(tang) * s * 0.022 + V((0, 0, 0.012)), top + out * 0.045 + V(tang) * s * 0.035 - V((0, 0, 0.012))], 4),
                  [0.0055] * 4 + [0.0048] * 4 + [0.002], CLOTH, 5)
    return p.build()


def itm_glass():
    p = piece("itm_glass")
    rng = random.Random(12)

    def fragment(at, rot, radius, a0, a1, thick, seed):
        """A broken piece of a thick biconvex lens: the rim is round, the breaks are jagged."""
        r = random.Random(seed)
        n = 9
        rim = [(radius * math.cos(a), radius * math.sin(a)) for a in (math.radians(a0 + (a1 - a0) * i / n) for i in range(n + 1))]
        inner = (radius * 0.10 * math.cos(math.radians((a0 + a1) / 2 + 180)), radius * 0.10 * math.sin(math.radians((a0 + a1) / 2 + 180)))
        jag = lambda a, b: [(a[0] + (b[0] - a[0]) * t + r.uniform(-.007, .007), a[1] + (b[1] - a[1]) * t + r.uniform(-.007, .007)) for t in (0.34, 0.68)]
        outline = rim + jag(rim[-1], inner) + [inner] + jag(inner, rim[0])
        cx = sum(x for x, _ in outline) / len(outline)
        cy = sum(y for _, y in outline) / len(outline)
        k = len(outline)
        m = Matrix.Translation(V(at)) @ rot.to_4x4()
        hz = lambda x, y: thick * 0.5 * max(0.25, 1 - (x * x + y * y) / (radius * radius) * 0.75)
        verts = []
        for side in (-1, 1):
            for x, y in outline:
                verts.append(m @ V((x - cx, y - cy, side * hz(x, y))))
            for x, y in outline:
                qx, qy = (x + cx) / 2, (y + cy) / 2
                verts.append(m @ V((qx - cx, qy - cy, side * hz(qx, qy) * 1.08)))
            verts.append(m @ V((0, 0, side * hz(cx, cy) * 1.1)))
        s = 2 * k + 1
        faces = [(i, (i + 1) % k, (i + 1) % k + s, i + s) for i in range(k)]
        for base in (0, s):
            for i in range(k):
                j = (i + 1) % k
                faces += [(base + i, base + j, base + k + j, base + k + i), (base + k + i, base + k + j, base + 2 * k)]
        p.mesh(verts, faces, LENS)
        sweep(p, [m @ V((x - cx, y - cy, 0)) for x, y in rim], thick * 0.16, BRASS, 6)  # what is left of its mount

    fragment((-0.055, 0.02, 0.115), R("Z", 12) @ R("X", 68), 0.115, 25, 165, 0.036, 1)
    fragment((0.075, -0.025, 0.085), R("Z", -35) @ R("X", 48), 0.095, -20, 115, 0.032, 2)
    fragment((-0.005, -0.085, 0.052), R("Z", 160) @ R("X", -20), 0.080, 40, 170, 0.028, 3)
    # the cloth they are twisted up in: a shallow nest, the corners drawn up and knotted at the back
    nu, nv = 40, 10
    verts, faces = [], []
    for side, lift in ((0, 0.0), (1, 0.006)):
        for i in range(nu):
            a = 2 * math.pi * i / nu
            corner = max(0.0, math.cos(2 * (a - math.radians(45)))) ** 3
            back = max(0.0, math.sin(a)) ** 2
            for j in range(nv + 1):
                t = j / nv
                rad = 0.02 + t * (0.165 + 0.030 * corner + 0.008 * math.sin(7 * a))
                z = 0.004 + lift + 0.050 * t ** 3 + 0.035 * corner * t ** 4 + 0.06 * back * t ** 5 + 0.010 * math.sin(9 * a) * t * t
                verts.append((rad * math.cos(a), rad * math.sin(a) * 0.92, z))
    s = nu * (nv + 1)
    for i in range(nu):
        j = (i + 1) % nu
        for k in range(nv):
            a, b = i * (nv + 1) + k, j * (nv + 1) + k
            faces += [(a, b, b + 1, a + 1), (s + a, s + a + 1, s + b + 1, s + b)]
        faces.append((i * (nv + 1) + nv, j * (nv + 1) + nv, s + j * (nv + 1) + nv, s + i * (nv + 1) + nv))
        faces.append((i * (nv + 1), s + i * (nv + 1), s + j * (nv + 1), j * (nv + 1)))
    p.mesh(verts, faces, CLOTH)
    knot = V((0, 0.165, 0.125))
    p.ring(knot, (0.2, 1, 0.4), 0.020, 0.013, CLOTH, 14, 8)
    for d in ((-0.07, 0.03, 0.02), (0.065, 0.02, -0.01)):
        sweep(p, smooth_path([knot, knot + V(d) * 0.5 + V((0, 0, 0.018)), knot + V(d)], 5), [0.012] * 5 + [0.009] * 5 + [0.002], CLOTH, 6)
    return p.build()


# ---------------------------------------------------------------- the two things for the legs
def itm_plan():
    p = piece("itm_plan")
    rt = 0.064
    z = rt + 0.014
    x0, x1 = -0.29, 0.20
    # the tube: a steel shell, open at +x, on two saddle bands
    p.lathe([(0, 0), (rt, 0), (rt, x1 - x0), (rt - 0.006, x1 - x0), (rt - 0.006, 0.006), (0, 0.006)], METAL, (1, 0, 0), (x0, 0, z), 28)
    for x in (x0 + 0.012, x0 + 0.10, x1 - 0.11, x1 - 0.012):
        p.ring((x, 0, z), (1, 0, 0), rt + 0.001, 0.0065, STEEL, 28, 6)
    p.lathe([(0, -0.030), (rt - 0.012, -0.030), (rt + 0.004, -0.012), (rt + 0.004, 0.012), (0, 0.012)], STEEL, (1, 0, 0), (x0, 0, z), 28)
    for x in (x0 + 0.10, x1 - 0.11):
        p.box((x, 0, 0.010), (0.028, 0.11, 0.020), DARK, 0.004, 1)
    p.cyl((x0 + 0.14, 0, z + rt + 0.012), (x1 - 0.15, 0, z + rt + 0.012), 0.008, LEATHER, n=10)  # the carrying strap
    for x in (x0 + 0.14, x1 - 0.15):
        p.cyl((x, 0, z + rt), (x, 0, z + rt + 0.016), 0.010, STEEL, n=8)
    # the cap, swung open on its hinge, its face to the front
    hinge = V((x1 + 0.006, rt + 0.006, z))
    p.cyl(hinge - V((0, 0, 0.022)), hinge + V((0, 0, 0.022)), 0.009, STEEL, n=10)
    n = V((0.45, -0.89, 0.12)).normalized()
    cap = hinge + V((0.066, 0.040, 0.0))
    p.cyl(cap + n * -0.018, cap + n * 0.008, rt + 0.006, STEEL, n=28, bevel=0.004, seg=1)
    p.ring(cap + n * 0.008, n, rt - 0.001, 0.005, METAL, 28, 6)
    p.beam(hinge, cap - (cap - hinge).normalized() * (rt * 0.8) - n * 0.006, 0.020, STEEL, 0.008)
    mark(p, cap + n * 0.012, n, (0, 0, 1), 0.052)
    # the sheet: rolled inside, one end out and unrolling to the ground
    p.lathe([(0, 0), (0.040, 0), (0.040, 0.20), (0.036, 0.20), (0.033, 0.19), (0, 0.19)], BLUE, (1, 0, 0), (x1 - 0.12, 0, z - 0.012), 24)
    for r_ in (0.014, 0.026, 0.040):
        p.ring((x1 + 0.081, 0, z - 0.012), (1, 0, 0), r_, 0.0016, INK, 24, 4)
    path = [(0.015, z - 0.052), (0.075, 0.020), (0.120, 0.006), (0.175, 0.004), (0.225, 0.008)]
    xs = [0.075, 0.13, 0.19, 0.255, 0.325]
    zs = [z - 0.052, 0.020, 0.007, 0.006, 0.014]
    half = 0.082
    verts = [V((x, y, zz + d)) for d in (0.0, 0.003) for x, zz in zip(xs, zs) for y in (-half - 0.012, half - 0.012)]
    k = len(xs)
    faces = []
    for i in range(k - 1):
        a = 2 * i
        faces += [(a, a + 2, a + 3, a + 1), (2 * k + a, 2 * k + a + 1, 2 * k + a + 3, 2 * k + a + 2),
                  (a, 2 * k + a, 2 * k + a + 2, a + 2), (a + 1, a + 3, 2 * k + a + 3, 2 * k + a + 1)]
    faces += [(0, 1, 2 * k + 1, 2 * k), (2 * k - 2, 4 * k - 2, 4 * k - 1, 2 * k - 1)]
    p.mesh(verts, faces, BLUE)

    def on(x, y):  # a point just over the unrolled sheet
        return V((x, y - 0.012, float(__import__("numpy").interp(x, xs, zs)) + 0.0048))

    def stroke(pts, w=0.0017):
        fine = []
        for a, b in zip(pts, pts[1:]):
            fine += [on(a[0] + (b[0] - a[0]) * t / 5, a[1] + (b[1] - a[1]) * t / 5) for t in range(5)]
        sweep(p, fine + [on(*pts[-1])], w, INK, 4)
    stroke([(0.10, -0.068), (0.31, -0.068), (0.31, 0.068), (0.10, 0.068), (0.10, -0.068)])
    stroke([(0.13, -0.045), (0.215, -0.045), (0.215, 0.012), (0.13, 0.012), (0.13, -0.045)])
    stroke([(0.215, -0.018), (0.285, -0.018), (0.285, 0.05)])
    stroke([(0.15, 0.012), (0.175, 0.045), (0.255, 0.045), (0.285, 0.02)])
    for y in (0.030, 0.052):
        stroke([(0.115, y), (0.145, y)], 0.0013)
    ring = [on(0.248 + 0.021 * math.cos(a), -0.040 + 0.021 * math.sin(a)) for a in (2 * math.pi * i / 16 for i in range(16))]
    sweep(p, ring, 0.0015, INK, 4, closed=True)
    return p.build()


COIL_Z = 0.098


def _slot_arc(p, x, r, rr, mat, gap, n=20, tilt=35.0):
    """A turn of winding round the x axis, open toward the front and up by 2*gap degrees."""
    mid = 180.0 + tilt  # angle from +y toward +z: 180 is the front (-y)
    a0, a1 = mid + gap, mid + 360 - gap
    pts = [(x, r * math.cos(math.radians(a0 + (a1 - a0) * i / n)), COIL_Z - r * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]
    return sweep(p, pts, rr, mat, 5)


def _slot_point(r, tilt=35.0):
    a = math.radians(180 + tilt)
    return V((0, r * math.cos(a), COIL_Z - r * math.sin(a)))


def itm_heart_legs():
    p = piece("itm_heart_legs")
    # the core and its machined ends
    p.cyl((-0.11, 0, COIL_Z), (0.11, 0, COIL_Z), 0.040, BLACKPAINT, n=24, bevel=0.003)
    for s in (-1, 1):
        p.lathe([(0, 0.082), (0.068, 0.082), (0.072, 0.088), (0.072, 0.098), (0.058, 0.104), (0.040, 0.104), (0.036, 0.110), (0, 0.110)],
                STEEL, (s, 0, 0), (0, 0, COIL_Z), 30)
        for k in range(6):
            a = 2 * math.pi * k / 6 + 0.3
            c = V((s * 0.103, 0.049 * math.cos(a), COIL_Z + 0.049 * math.sin(a)))
            p.cyl(c, c + V((s * 0.008, 0, 0)), 0.0075, METAL, n=6, bevel=0.0012, seg=1)
        p.cyl((s * 0.110, 0, COIL_Z), (s * 0.126, 0, COIL_Z), 0.018, BRASS, n=16, bevel=0.002)
    for k in range(13):  # the winding, two layers, open along a slot
        x = -0.072 + k * 0.012
        _slot_arc(p, x, 0.056, 0.0058, COPPER, 17)
    for k in range(12):
        x = -0.066 + k * 0.012
        _slot_arc(p, x, 0.047, 0.0055, COPPER, 20, 22)
    for k in (-1, 0, 1):  # binding straps and the two edges of the slot
        _slot_arc(p, k * 0.050, 0.0625, 0.0028, STEEL, 17)
    for da in (-19, 19):
        q = _slot_point(0.059, 35 + da)
        p.cyl(q + V((-0.082, 0, 0)), q + V((0.082, 0, 0)), 0.0045, STEEL, n=8)
    # the cradle: a padded tray with two shaped rests
    p.box((0, 0, 0.008), (0.29, 0.17, 0.016), DARK, 0.005, 1)
    for x in (-0.093, 0.093):
        outline = [(-0.072, 0.0), (0.072, 0.0), (0.072, 0.060)] + [(0.074 * math.cos(a), COIL_Z - 0.016 - 0.074 * math.sin(a)) for a in (math.radians(20 + 140 * i / 10) for i in range(11))][::1] + [(-0.072, 0.060)]
        prism(p, outline, -0.014, 0.014, FOAM, Matrix(((0, 0, 1), (1, 0, 0), (0, 1, 0))), (x, 0, 0.016))
    for y in (-0.078, 0.078):
        p.box((0, y, 0.022), (0.29, 0.012, 0.016), OLIVE, 0.003, 1)
    sweep(p, smooth_path([(0.126, 0, COIL_Z), (0.148, -0.02, 0.07), (0.135, -0.065, 0.022), (0.06, -0.072, 0.020)], 6), 0.0065, RUBBER, 8)
    return p.build()


def itm_heart_legs_glow():
    p = piece("itm_heart_legs_glow")
    for dx, w in ((0, 0.160),):
        for da in (-9, 0, 9):
            q = _slot_point(0.0445, 35 + da)
            p.cyl(q + V((-w / 2, 0, 0)), q + V((w / 2, 0, 0)), 0.0062, AMBER, n=8)
    return p.build()


# ---------------------------------------------------------------- the case they lie in
CW, CD, CH, LH = 1.10, 0.60, 0.38, 0.17
TUBE_AT, COIL_AT = (-0.155, 0.02), (0.33, 0.0)  # centres of the two recesses (Blender x, y)
RECESS = [(TUBE_AT[0] - 0.335, TUBE_AT[0] + 0.335, TUBE_AT[1] - 0.105, TUBE_AT[1] + 0.105),
          (COIL_AT[0] - 0.155, COIL_AT[0] + 0.155, COIL_AT[1] - 0.095, COIL_AT[1] + 0.095)]


def _corners(p, z0, z1, dy=0.0):
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = sx * (CW / 2 - 0.028), sy * (CD / 2 - 0.028) + dy
            p.box((x, y, (z0 + z1) / 2), (0.066, 0.066, z1 - z0), BLACKPAINT, 0.012, 2)
            p.bolts([(x, y - 0.033 if sy < 0 else y + 0.041, z) for z in (z0 + 0.03, z1 - 0.03)], 0.008)


def itm_case():
    p = piece("itm_case")
    t = 0.028
    for x in (-0.40, 0.40):
        p.box((x, 0, 0.015), (0.09, CD - 0.04, 0.030), RUBBER, 0.006, 1)
    p.box((0, 0, 0.045), (CW - 0.04, CD - 0.04, 0.035), OLIVE, 0.008, 1)
    for s in (-1, 1):
        p.box((0, s * (CD / 2 - t / 2 - 0.008), (0.03 + CH) / 2), (CW - 0.04, t, CH - 0.03), OLIVE, 0.008, 2)
        p.box((s * (CW / 2 - t / 2 - 0.008), 0, (0.03 + CH) / 2), (t, CD - 0.075, CH - 0.035), OLIVE, 0.008, 2)
    for z in (0.11, 0.30):  # pressed ribs round it
        for s in (-1, 1):
            p.box((0, s * (CD / 2 - 0.006), z), (CW - 0.13, 0.012, 0.030), OLIVE, 0.004, 1)
            p.box((s * (CW / 2 - 0.006), 0, z), (0.012, CD - 0.13, 0.030), OLIVE, 0.004, 1)
    for s in (-1, 1):  # the rim the lid closes on
        p.box((0, s * (CD / 2 - 0.024), CH - 0.012), (CW - 0.05, 0.048, 0.022), STEEL, 0.003, 1)
        p.box((s * (CW / 2 - 0.024), 0, CH - 0.012), (0.048, CD - 0.09, 0.022), STEEL, 0.003, 1)
    _corners(p, 0.028, CH)
    for x in (-0.30, 0.30):  # latches, hanging open
        p.box((x, -CD / 2 - 0.006, CH - 0.05), (0.085, 0.020, 0.052), STEEL, 0.004, 1)
        p.box((x, -CD / 2 - 0.022, CH - 0.105), (0.055, 0.010, 0.075), METAL, 0.003, 1, R("X", -12))
        p.cyl((x - 0.04, -CD / 2 - 0.016, CH - 0.07), (x + 0.04, -CD / 2 - 0.016, CH - 0.07), 0.007, DARK, n=8)
    for s in (-1, 1):  # handles at the ends
        x = s * (CW / 2 + 0.012)
        for y in (-0.085, 0.085):
            p.box((x - s * 0.01, y, 0.225), (0.022, 0.035, 0.05), METAL, 0.004, 1)
        sweep(p, [(x, -0.085, 0.225), (x + s * 0.022, -0.075, 0.175), (x + s * 0.022, 0.075, 0.175), (x, 0.085, 0.225)], 0.012, RUBBER, 8)
    for x in (-0.42, 0.0, 0.42):  # hinge knuckles at the back
        p.cyl((x - 0.05, CD / 2, CH), (x + 0.05, CD / 2, CH), 0.012, STEEL, n=12, bevel=0.002)
    # the foam: a floor under each recess, the rest up to 6 cm under the rim
    top = CH - 0.035
    for x0, x1, y0, y1 in RECESS:
        p.box(((x0 + x1) / 2, (y0 + y1) / 2, top - 0.125), (x1 - x0, y1 - y0, 0.03), FOAM, 0.0)
    ix, iy = CW / 2 - 0.045, CD / 2 - 0.045
    xs = sorted({-ix, ix} | {v for r_ in RECESS for v in r_[:2]})
    ys = sorted({-iy, iy} | {v for r_ in RECESS for v in r_[2:]})
    for a, b in zip(xs, xs[1:]):
        for c, d in zip(ys, ys[1:]):
            if not any(x0 < (a + b) / 2 < x1 and y0 < (c + d) / 2 < y1 for x0, x1, y0, y1 in RECESS):
                p.box(((a + b) / 2, (c + d) / 2, (0.06 + top) / 2), (b - a, d - c, top - 0.06), FOAM, 0.0)
    p.box((-0.33, -CD / 2 - 0.002, 0.20), (0.17, 0.006, 0.065), CREAM, 0.001, 1)  # an old label, its writing gone
    return p.build()


def itm_case_lid():
    """Closed, it lies from its hinge (the origin) toward the front."""
    p = piece("itm_case_lid")
    cy = -CD / 2
    t = 0.028
    p.box((0, cy, LH - 0.028), (CW - 0.04, CD - 0.04, 0.040), OLIVE, 0.012, 2)
    for s in (-1, 1):
        p.box((0, cy + s * (CD / 2 - t / 2 - 0.008), (LH - 0.02) / 2), (CW - 0.04, t, LH - 0.025), OLIVE, 0.008, 2)
        p.box((s * (CW / 2 - t / 2 - 0.008), cy, (LH - 0.02) / 2), (t, CD - 0.075, LH - 0.03), OLIVE, 0.008, 2)
        p.box((0, cy + s * (CD / 2 - 0.024), 0.012), (CW - 0.05, 0.048, 0.022), STEEL, 0.003, 1)
        p.box((s * (CW / 2 - 0.024), cy, 0.012), (0.048, CD - 0.09, 0.022), STEEL, 0.003, 1)
    _corners(p, 0.0, LH - 0.006, cy)
    for y in (-0.185, 0.185):  # ribs on top, leaving the mark's place free
        for x in (-0.31, 0.31):
            p.box((x, cy + y, LH - 0.008), (0.34, 0.040, 0.016), OLIVE, 0.005, 1)
    p.box((0, cy, 0.075), (CW - 0.12, CD - 0.12, 0.05), FOAM, 0.012, 1)
    for x in (-0.42, 0.0, 0.42):
        p.cyl((x - 0.11, 0, 0.0), (x - 0.052, 0, 0.0), 0.012, STEEL, n=12, bevel=0.002)
        p.cyl((x + 0.052, 0, 0.0), (x + 0.11, 0, 0.0), 0.012, STEEL, n=12, bevel=0.002)
    for x in (-0.30, 0.30):
        p.box((x, -CD - 0.006, 0.035), (0.070, 0.018, 0.040), STEEL, 0.004, 1)
    mark(p, (0, cy, LH - 0.006), (0, 0, 1), (0, 1, 0), 0.165, worn=True)
    rng = random.Random(5)
    for k in range(7):  # scratched across
        x, y = rng.uniform(0.0, 0.13), rng.uniform(-0.11, 0.11)
        p.box((x, cy + y, LH - 0.0055), (rng.uniform(0.07, 0.18), 0.004, 0.003), STEEL, 0.0, 1, R("Z", 28 + rng.uniform(-8, 8)))
    return p.build()


# ---------------------------------------------------------------- what a dead body leaves
LAMP_AT = V((0.155, -0.125, 0.085))


def itm_pack():
    p = piece("itm_pack")
    p.box((0, 0, 0.095), (0.34, 0.24, 0.17), CLOTH, 0.070, 4)
    p.box((0, 0.008, 0.185), (0.30, 0.20, 0.06), LEATHER, 0.028, 3)  # the flap
    p.box((0, -0.118, 0.135), (0.27, 0.024, 0.085), LEATHER, 0.010, 2)
    for x in (-0.085, 0.085):  # two straps right round, buckled in front
        loop = [(x, -0.10, 0.008), (x, -0.133, 0.075), (x, -0.135, 0.135), (x, -0.105, 0.20), (x, -0.05, 0.223), (x, 0.06, 0.223), (x, 0.112, 0.20),
                (x, 0.130, 0.11), (x, 0.11, 0.015)]
        path = smooth_path(loop, 4)
        for dx in (-0.011, 0.0, 0.011):
            sweep(p, [q + V((dx, 0, 0)) for q in path], 0.0065, BLACKPAINT, 6)
        p.ring((x, -0.146, 0.105), (0, 1, 0), 0.022, 0.0045, STEEL, 4, 6)
        p.box((x, -0.147, 0.105), (0.006, 0.008, 0.030), STEEL, 0.001, 1)
    plate = R("Z", 14) @ R("X", -4)  # a plate of scrap, lashed on top
    p.box((-0.02, 0.01, 0.233), (0.19, 0.135, 0.012), RUST, 0.003, 1, plate)
    for x in (-0.075, 0.075):
        for y in (-0.048, 0.048):
            q = V((-0.02, 0.01, 0.239)) + plate @ V((x, y, 0))
            p.cyl(q, q + V((0, 0, 0.007)), 0.008, STEEL, n=8)
    gear(p, (0.095, 0.055, 0.213), 0.042, 9, 0.016, BRASS, R("X", -14) @ R("Y", 20))
    for k in range(5):  # a hank of wire on the side
        c = V((-0.180 - 0.004 * k, -0.005 + 0.003 * math.sin(k * 2), 0.092))
        p.ring(c, (1, 0.08 * math.sin(k * 3), 0), 0.052 + 0.004 * math.sin(k * 5), 0.0046, COPPER, 26, 5)
    sweep(p, smooth_path([(-0.19, -0.005, 0.145), (-0.12, -0.02, 0.215), (-0.06, -0.085, 0.212), (-0.045, -0.155, 0.13), (-0.02, -0.185, 0.006)], 7), 0.0046, COPPER, 6)
    # the lamp's cage (its lens is itm_pack_lamp)
    x, y, z = LAMP_AT
    p.box((x, y + 0.028, z), (0.050, 0.030, 0.080), DARK, 0.008, 2)
    for dz, r_ in ((-0.030, 0.027), (0.030, 0.027)):
        p.cyl((x, y, z + dz - 0.006), (x, y, z + dz + 0.006), r_, METAL, n=16, bevel=0.003)
    for k in range(4):
        a = math.radians(45 + 90 * k)
        p.cyl((x + 0.024 * math.cos(a), y + 0.024 * math.sin(a), z - 0.03), (x + 0.024 * math.cos(a), y + 0.024 * math.sin(a), z + 0.03), 0.003, METAL, n=6)
    p.ring((x, y, z + 0.047), (0, 1, 0), 0.014, 0.0035, STEEL, 12, 5)
    return p.build()


def itm_pack_lamp():
    p = piece("itm_pack_lamp")
    p.lathe([(0, -0.028), (0.014, -0.026), (0.019, -0.010), (0.019, 0.010), (0.014, 0.026), (0, 0.028)], AMBER, (0, 0, 1), LAMP_AT, 16)
    return p.build()


# ---------------------------------------------------------------- KEEPER's lock
BX = -0.30  # the lock's box; the opened bay with the cradle stands to its right
BAY = (0.02, 0.62)
EYE_AT = V((BX, -0.158, 0.50))


def tube_lock():
    p = piece("tube_lock")
    p.hair = 0.0004
    # the box: too well made for the place
    p.box((BX, 0, 0.02), (0.54, 0.33, 0.04), METAL, 0.008, 2)
    p.box((BX, 0, 0.37), (0.50, 0.30, 0.66), LOCK, 0.045, 5)
    p.box((BX, -0.150, 0.50), (0.30, 0.012, 0.22), LOCK, 0.005, 2)
    p.box((BX, -0.1515, 0.24), (0.40, 0.006, 0.004), DARK, 0.0)
    p.box((BX, -0.1515, 0.66), (0.40, 0.006, 0.004), DARK, 0.0)
    for x in (-0.19, 0.19):
        for z in (0.09, 0.65):
            p.cyl((BX + x, -0.150, z), (BX + x, -0.154, z), 0.008, STEEL, n=12)
    for k in range(6):
        p.box((BX - 0.251, 0, 0.14 + k * 0.022), (0.004, 0.17, 0.007), DARK, 0.0)
    # the eye's socket
    p.lathe([(0.085, 0.0), (0.085, 0.016), (0.072, 0.022), (0.056, 0.014), (0.052, 0.006), (0, 0.006)], STEEL, (0, -1, 0), (BX, -0.150, 0.50), 36)
    p.lathe([(0.050, 0.006), (0.046, 0.016), (0, 0.016)], DARK, (0, -1, 0), (BX, -0.150, 0.50), 36)
    # two clamp jaws on the cable's way through: below on the front face, above on the front face
    cable_y = -0.205
    for z0, z1 in ((0.10, 0.19), (0.66, 0.73)):
        zc = (z0 + z1) / 2
        p.box((BX, -0.162, zc), (0.16, 0.030, z1 - z0), METAL, 0.008, 2)
        for s in (-1, 1):
            jaw = [(s * 0.012, -0.020), (s * 0.075, -0.020), (s * 0.085, 0.055), (s * 0.050, 0.062), (s * 0.040, 0.020)]
            jaw += [(s * 0.030 * math.cos(a), 0.022 + 0.030 * math.sin(a) * 0.9) for a in (math.radians(40), math.radians(75))] if False else []
            jaw += [(s * 0.028, 0.040), (s * 0.014, 0.022)]
            prism(p, [(x, -y) for x, y in jaw], z0 + 0.008, z1 - 0.008, STEEL, None, (BX, -0.170, 0))
            p.cyl((BX + s * 0.060, -0.168, z0 + 0.002), (BX + s * 0.060, -0.168, z1 - 0.002), 0.011, BRASS, n=12, bevel=0.002)
        for dz in (-0.022, 0.022):
            p.ring((BX, cable_y, zc + dz), (0, 0, 1), 0.030, 0.006, METAL, 20, 6)
    sweep(p, smooth_path([(BX - 0.16, -0.10, 0.012), (BX - 0.06, -0.225, 0.015), (BX, cable_y, 0.06), (BX, cable_y, 0.20), (BX, -0.19, 0.30),
                          (BX - 0.10, -0.175, 0.36), (BX - 0.16, -0.175, 0.50), (BX - 0.09, -0.19, 0.61), (BX, cable_y, 0.66), (BX, cable_y, 0.76),
                          (BX, -0.14, 0.86), (BX, 0.04, 0.90)], 6), 0.022, RUBBER, 10)
    # beside it, its side opened: a tray, a back wall, the lid hanging open, two bare ends on insulators
    bx0, bx1 = BAY
    bc = (bx0 + bx1) / 2
    p.box((bc, 0.0, 0.025), (bx1 - bx0, 0.58, 0.05), METAL, 0.008, 1)
    p.box((bc, -0.0, 0.058), (0.53, 0.53, 0.016), RUBBER, 0.003, 1)
    for x in (bc - 0.275, bc + 0.275):
        p.box((x, 0, 0.11), (0.018, 0.56, 0.12), LOCK, 0.006, 2)
    p.box((bc, 0.285, 0.40), (bx1 - bx0, 0.020, 0.70), LOCK, 0.007, 2)
    for x in (bc - 0.275, bc + 0.275):  # the cradle's upright guides
        p.box((x, 0.265, 0.45), (0.018, 0.030, 0.58), STEEL, 0.003, 1)
    door = R("Z", 68)
    hinge = V((bx1 + 0.005, -0.28, 0.40))
    p.box(hinge + door @ V((0, -0.14, 0)), (0.016, 0.28, 0.66), LOCK, 0.005, 2, door)
    for z in (-0.22, 0.22):
        p.cyl(hinge + V((0, 0, z - 0.05)), hinge + V((0, 0, z + 0.05)), 0.012, STEEL, n=10)
    for x, mat in ((bc - 0.14, ORANGE), (bc + 0.14, BLACKPAINT)):  # the insulators over the battery's place, bare ends on them
        z = 0.775
        p.box((x, 0.250, z), (0.09, 0.07, 0.025), DARK, 0.004, 1)
        for k in range(3):
            p.lathe([(0, 0), (0.030, 0), (0.034, 0.008), (0.022, 0.018), (0, 0.018)], WHITE, (0, -1, 0), (x, 0.245 - 0.022 * k, z + 0.035), 16)
        p.box((x, 0.265, z + 0.025), (0.03, 0.03, 0.05), DARK, 0.002, 1)
        end = V((x, 0.135, z + 0.035))
        sweep(p, smooth_path([(bx0 - 0.05 + (x - bc) * 0.1, 0.16, z + 0.09), (x - 0.06, 0.24, z + 0.11), (x, 0.245, z + 0.075), (x, 0.19, z + 0.035)], 6), 0.015, mat, 8)
        p.cyl((x, 0.19, z + 0.035), end, 0.011, COPPER, n=8)
        for a in range(5):
            d = V((math.cos(a * 1.26) * 0.022, -0.035, math.sin(a * 1.26) * 0.022))
            p.cyl(end, end + d, 0.0035, COPPER, n=5)
    return p.build()


def tube_lock_eye():
    p = piece("tube_lock_eye")
    p.lathe([(0.042, 0.016), (0.034, 0.026), (0.018, 0.034), (0, 0.036)], AMBER, (0, -1, 0), (BX, -0.150, 0.50), 36)
    return p.build()


ALL = {f.__name__: f for f in (itm_scrap, itm_wire, itm_glass, itm_plan, itm_heart_legs, itm_heart_legs_glow, itm_case, itm_case_lid,
                               itm_pack, itm_pack_lamp, tube_lock, tube_lock_eye)}


def main(out, names):
    os.makedirs(out, exist_ok=True)
    for name in names or ALL:
        bo.reset()
        ob = ALL[name]()
        kit.export(ob, os.path.join(out, name + ".glb"))
        ob.data.calc_loop_triangles()
        lo = [min(v.co[i] for v in ob.data.vertices) for i in range(3)]
        hi = [max(v.co[i] for v in ob.data.vertices) for i in range(3)]
        print("OUT", json.dumps([name, len(ob.data.loop_triangles), "x %.3f..%.3f" % (lo[0], hi[0]), "up %.3f..%.3f" % (lo[2], hi[2]),
                                 "front %.3f..%.3f" % (-hi[1], -lo[1])]), flush=True)


if __name__ == "__main__" and "--" in sys.argv:
    argv = sys.argv[sys.argv.index("--") + 1:]
    main(argv[0], argv[1:])
