"""What stands round the harvester (used by build_harvester.py): the broken pin, the cradle
that catches a thrown trunk, the trunk itself and the churned rim of the yard.

Coordinates as in foe_kit (Z up, -Y is +Z of the game). The cradle opens toward +Y."""
import math
import os

import bpy
from mathutils import Vector

import foe_kit as F
import build_harvester as H
import harvester_clips as C
from foe_kit import V, BLACK, IRON, STEEL, ORANGE, HAZ, MUD, MUD2, CABLE, Matrix

BARK, PALE, EARTH, MOSS, LEAF = H.BARK, H.PALE, H.EARTH, H.MOSS, H.LEAF
RED = "pbr_painted_metal.red"


def lump(b, c, r, mat, squash=(1.0, 1.0, 0.6), n=8):
    """Like Build.clump, but it may sit below the origin."""
    c = Vector(c)
    pts = []
    for i in range(n):
        z = 1 - 2 * (i + 0.5) / n
        a = i * 2.39996
        q = math.sqrt(1 - z * z)
        k = r * b.rng.uniform(0.65, 1.25)
        pts.append(c + Vector((math.cos(a) * q * squash[0], math.sin(a) * q * squash[1], z * squash[2])) * k)
    b.hull(pts, mat, 0.0)


def splinters(b, c, axis, r, count, length):
    """The pale, torn end of a broken tree."""
    c, ax = Vector(c), Vector(axis).normalized()
    u = ax.orthogonal().normalized()
    w = ax.cross(u)
    for k in range(count):
        a = 2 * math.pi * k / count
        d = u * math.cos(a) + w * math.sin(a)
        e = ax.cross(d) * r * 0.45
        base = c + d * r * 0.72
        tip = base + ax * length * b.rng.uniform(0.3, 1.0) + d * r * b.rng.uniform(-0.3, 0.15)
        b.mesh([base + d * r * 0.25 + e, base + d * r * 0.25 - e, base - d * r * 0.55, tip],
               [(0, 1, 2), (0, 3, 1), (1, 3, 2), (2, 3, 0)], PALE, flat=True)
    b.cyl(c - ax * 0.02, c + ax * 0.02, r * 0.93, PALE, n=9)


def pin():
    b = F.Build("boss_pin", seed=5)
    H.pin_mesh(b, (0, 0, 0), (1, 0, 0), lit=False)
    b.shard((-0.34, -0.10, 0), (-1, 0, 0), 0.17)
    b.on("pin")
    return b


def cradle():
    b = F.Build("wood_cradle", seed=9)
    for y in (-0.72, 0.62):
        for s in (-1, 1):
            yy = y + s * 0.10  # halved over each other where they cross
            foot, top = V(-s * 0.55, yy, 0.05), V(s * 0.82, yy, 2.25)
            b.beam(foot, top, (0, 1, 0), 0.22, 0.25, PALE, 0.02)
            u = (top - foot).normalized()
            splinters(b, top, u, 0.10, 5, 0.08)
            b.beam(top - u * 0.34, top - u * 0.10, (0, 1, 0), 0.245, 0.275, HAZ, 0.006)  # seen from far off
            # steel liner where the trunk strikes, scarred bright
            inner = V(-s * u.z, 0, s * u.x) if False else V(-u.z * s, 0, abs(u.x))
            b.beam(foot.lerp(top, 0.50) + inner * 0.135, foot.lerp(top, 0.80) + inner * 0.135, (0, 1, 0), 0.20, 0.03,
                   STEEL, 0.006)
            # shoe
            b.box((foot.x, yy, 0.09), (0.42, 0.36, 0.18), IRON, 0.02)
            for dx in (-0.15, 0.15):
                b.cyl((foot.x + dx, yy, 0.18), (foot.x + dx, yy, 0.22), 0.028, STEEL, n=6)
        b.cyl((0, y - 0.24, 0.90), (0, y + 0.24, 0.90), 0.07, IRON, n=10, bevel=0.01)
        b.box((0, y, 0.90), (0.34, 0.46, 0.09), BLACK, 0.012)
        b.beam((-1.05, y, 0.10), (1.05, y, 0.10), (0, 1, 0), 0.20, 0.18, PALE, 0.02)  # sill
        for s in (-1, 1):  # braces outward
            b.beam((s * 1.0, y, 0.16), V(s * 0.45, y, 1.55), (0, 1, 0), 0.10, 0.11, PALE, 0.012)
    for x in (-0.86, 0.86):
        b.beam((x, -1.0, 0.24), (x, 0.92, 0.24), (1, 0, 0), 0.18, 0.16, PALE, 0.02)
    b.beam((0, -0.85, 0.72), (0, 0.75, 0.72), (1, 0, 0), 0.20, 0.18, PALE, 0.02)  # under the crossings
    # the hand winch at the back: drum, cable, ratchet and a red crank
    for s in (-1, 1):
        b.slab([(-1.28, 0.10), (-0.92, 0.10), (-1.02, 0.98), (-1.18, 0.98)], s * 0.36 - 0.025, s * 0.36 + 0.025, BLACK)
    b.cyl((-0.42, -1.10, 0.82), (0.52, -1.10, 0.82), 0.045, STEEL, n=8)
    b.cyl((-0.30, -1.10, 0.82), (0.30, -1.10, 0.82), 0.13, CABLE, n=12)
    for x in (-0.31, 0.31):
        b.cyl((x - 0.015, -1.10, 0.82), (x + 0.015, -1.10, 0.82), 0.19, IRON, n=14)
    b.beam((0.52, -1.10, 0.82), (0.52, -1.28, 1.14), (1, 0, 0), 0.04, 0.06, RED, 0.008)
    b.cyl((0.52, -1.28, 1.14), (0.76, -1.28, 1.14), 0.035, RED, n=10, bevel=0.008)
    b.tube([(0.0, -1.00, 0.93), (0.0, -0.82, 1.30), (0.0, -0.74, 0.98)], 0.022, CABLE, 4)
    for p in ((0.7, 0.7), (-0.75, -0.6), (0.2, -0.9)):
        lump(b, (p[0], p[1], 0.04), 0.20, MUD, (1.2, 1.2, 0.45))
    b.on("all")
    return b, 3000


def trunk():
    b = F.Build("wood_trunk_thrown", seed=13)
    path = [V(0.00, -1.78, 0.00), V(0.02, -0.9, 0.02), V(-0.02, 0.1, -0.01), V(0.01, 1.0, 0.02), V(0.0, 1.55, 0.0)]
    H.limb(b, path, 0.205, 0.245, BARK, 11)
    splinters(b, path[0], (0, -1, 0), 0.20, 9, 0.34)
    H.limb(b, [V(0, 1.47, 0), V(0, 1.70, 0), V(0, 1.83, 0)], 0.25, 0.30, BARK, 11)  # the flare
    for k in range(7):  # roots torn out, earth still in them
        a = k * 2 * math.pi / 7 + 0.3
        d = V(math.cos(a), 0, math.sin(a))
        mid = V(0, 1.89, 0) + d * b.rng.uniform(0.30, 0.45)
        tip = mid + d * b.rng.uniform(0.15, 0.32) + V(0, b.rng.uniform(-0.22, 0.22), 0)
        H.limb(b, [V(0, 1.67, 0) + d * 0.12, mid, tip], 0.10, 0.015, BARK, 5)
    for k in range(5):
        a = k * 1.9
        lump(b, (math.cos(a) * 0.20, 1.85, math.sin(a) * 0.20), 0.19, EARTH if k % 2 else MUD2, (1.0, 0.8, 1.0))
    for y, a, n in ((-1.15, 0.7, 0.42), (-0.55, 3.6, 0.30), (0.45, 2.1, 0.52), (1.15, 5.2, 0.24)):
        d = V(math.cos(a), -0.45, math.sin(a)).normalized()
        base = V(0, y, 0) + V(math.cos(a), 0, math.sin(a)) * 0.18
        H.limb(b, [base, base + d * n], 0.065, 0.035, BARK, 5)
        splinters(b, base + d * n, d, 0.035, 4, 0.08)
    for y, a in ((-0.9, 1.4), (0.8, 4.4), (-0.1, 0.2)):  # raw scrapes where the claw took it
        n = V(math.cos(a), 0, math.sin(a))
        b.chip(V(0, y, 0) + n * 0.228, n, 0.09, PALE, (0.5, 2.6))
    b.on("all")
    return b, 1200


def ring():
    b = F.Build("wood_yard_ring", seed=21)
    R0, R1 = 21.0, 24.5
    south, north = math.asin(4.5 / 22.0), math.asin(3.5 / 22.0)
    way = math.atan2(22.4, 3.4)  # the path to the mast leaves a little to the east of north
    arcs = ((-math.pi / 2 + south, way - north), (way + north, 3 * math.pi / 2 - south))

    def at(a, r, z):
        return V(math.cos(a) * r, math.sin(a) * r, z)
    for a0, a1 in arcs:
        n = int((a1 - a0) * 22.5 / 1.5)
        rows = []
        for i in range(n + 1):
            a = a0 + (a1 - a0) * i / n
            k = 0.15 if i in (0, n) else b.rng.uniform(0.65, 1.2)
            prof = ((R0 + 0.1, -0.08), (R0 + 0.8, 0.34 * k), (R0 + 1.7 + b.rng.uniform(-0.3, 0.3), 0.85 * k),
                    (R0 + 2.6, 0.45 * k), (R1 - 0.1, -0.08))
            rows.append([at(a, r, z) for r, z in prof])
        verts = [p for row in rows for p in row]
        faces = [(i * 5 + j, i * 5 + j + 1, i * 5 + j + 6, i * 5 + j + 5) for i in range(n) for j in range(4)]
        faces += [(0, 1, 2, 3, 4), tuple(range(n * 5 + 4, n * 5 - 1, -1))]
        b.mesh(verts, faces, EARTH, flat=True)
        length = (a1 - a0) * 22.75
        for i in range(int(length / 4.2)):  # torn stumps
            a = a0 + 0.06 + (a1 - a0 - 0.12) * (i + b.rng.uniform(0.2, 0.8)) / int(length / 4.2)  # clear of the ways in
            r = b.rng.uniform(21.8, 23.6)
            w = b.rng.uniform(0.28, 0.52)
            h = b.rng.uniform(0.7, 1.25)
            lean = V(b.rng.uniform(-0.25, 0.25), b.rng.uniform(-0.25, 0.25), 1).normalized()
            foot = at(a, r, 0.1)
            top = foot + lean * h
            H.limb(b, [foot, foot + lean * h * 0.3, top], w * 1.35, w * 0.85, BARK, 7)
            splinters(b, top, lean, w * 0.82, 4, 0.42)
            for k in range(3):
                q = k * 2.1 + i
                d = V(math.cos(q), math.sin(q), 0)
                H.limb(b, [foot + lean * 0.35, foot + d * w * 2.0 + V(0, 0, 0.30), foot + d * w * 3.4 + V(0, 0, -0.1)],
                       w * 0.45, 0.04, BARK, 3)
        for i in range(int(length / 4.6)):  # split trunks thrown down along the rim
            a = a0 + (a1 - a0) * (i + 0.5) / int(length / 4.6)
            half = b.rng.uniform(1.2, 2.3) / 22.5
            a2, a3 = max(a - half, a0 + 0.05), min(a + half, a1 - 0.05)
            r = b.rng.uniform(21.6, 23.4)
            p, q = at(a2, r + b.rng.uniform(-0.5, 0.5), b.rng.uniform(0.3, 0.8)), at(a3, r + b.rng.uniform(-0.5, 0.5),
                                                                                  b.rng.uniform(0.6, 1.3))
            w = b.rng.uniform(0.18, 0.30)
            H.limb(b, [p, p.lerp(q, 0.5), q], w, w * 0.8, BARK if i % 4 else H.BIRCH, 7)
            splinters(b, q, q - p, w * 0.8, 5, 0.45)
            splinters(b, p, p - q, w, 4, 0.25)
        for i in range(int(length / 2.7)):  # clods, moss
            a = b.rng.uniform(a0, a1)
            r = b.rng.uniform(21.1, 24.0)
            s = b.rng.uniform(0.22, 0.50)
            b.clump(at(a, r, b.rng.uniform(0.15, 0.55)), s, MUD2 if i % 3 == 0 else (MOSS if i % 3 == 1 else EARTH),
                    (1.2, 1.2, 0.8))
    b.on("all")
    return b, 9000


def run(out):
    for make, look, scale in ((lambda: (pin(), 1500), (0, 0, 0), 1.6), (cradle, (0, 0, 1.0), 4.2),
                              (trunk, (0, 0, 0), 5.0), (ring, (0, 0, 0), 54.0)):
        b, limit = make()
        name = b.P.name
        b.bake_parts()
        ob = F.join(list(b.P.parts), name)
        ob.vertex_groups.clear()
        if name == "wood_trunk_thrown":  # it lies down: the grain of the bark runs along it
            uv = ob.data.uv_layers[0].data
            for p in ob.data.polygons:
                if ob.data.materials[p.material_index].name == BARK:
                    for li in p.loop_indices:
                        uv[li].uv = (uv[li].uv.y, uv[li].uv.x)
        co = [v.co for v in ob.data.vertices]
        lo = Vector([min(v[i] for v in co) for i in range(3)])
        hi = Vector([max(v[i] for v in co) for i in range(3)])
        if name in ("boss_pin", "wood_trunk_thrown"):
            mid = (lo + hi) / 2
            if name == "wood_trunk_thrown":
                mid.x = mid.z = 0.0  # the middle of the stem, not of the roots' spread
            ob.data.transform(Matrix.Translation(-mid))
            lo, hi = lo - mid, hi - mid
        tris = F.tri_count(ob.data)
        F.export_static(ob, os.path.join(F.MODELS, name + ".glb"))
        print("PROP %s triangles %d, size %.2f x %.2f x %.2f" % (name, tris, *(hi - lo)))
        assert tris < limit, (name, tris)
        if out:
            scene, cam = C.setup((900, 640))
            views = [("a", V(-0.6, -0.75, 0.45)), ("b", V(0.55, 0.8, 0.35))]
            if name == "wood_yard_ring":
                views = [("top", V(0, -0.02, 1)), ("low", V(0.2, -1, 0.25))]
            for vn, d in views:
                C.shot(scene, cam, d, look, scale, os.path.join(out, "prop_%s_%s.png" % (name, vn)))
