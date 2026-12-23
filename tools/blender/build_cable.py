"""The data cable the robot's mind rides to its next body: one tunnel, 260 m, seen only from inside (project-authored, CC0).

Run:  blender -b --factory-startup -P tools/blender/build_cable.py -- <out dir> [names...]

The tunnel is authored in engine coordinates along path(s), s = 0..260 metres (assets/scripts/cable.lua flies the
same formula). cable_sheath: ribbed dark wall and copper threads; cable_fibres: 14 twisted glass fibres (u = metres
along, v = fibre number + round it: the running-light material of mesh.frag); cable_rings: the iris junctions and
the aperture at the end; cable_inlay: their bright lines; cable_end: the white disc, the new eye's lens.
"""
import math
import os
import random
import sys

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_kit as kit  # noqa: E402

# name -> (tint, roughness, metallic, metres per tile, emission); the engine's look is in materials.ini
kit.MATS.update({"cable_sheath": ((0.03, 0.033, 0.04), 0.5, 0.6, 1.0, None), "cable_copper": ((0.55, 0.26, 0.10), 0.35, 1.0, 1.0, None),
                 "cable_glass": ((0.01, 0.012, 0.016), 0.15, 0.0, 1.0, None), "cable_metal": ((0.20, 0.21, 0.23), 0.4, 1.0, 1.0, None),
                 "cable_inlay": ((0.5, 0.5, 0.5), 0.3, 0.0, 1.0, None), "cable_end": ((0.8, 0.8, 0.8), 0.5, 0.0, 1.0, None)})

FROM, TO, DISC = -14.0, 260.0, 262.0
JUNCTIONS = (34.0, 70.0, 106.0, 147.0, 186.0, 222.0)
TAU = 2 * math.pi


def path(s):
    return Vector((9 * math.sin(0.021 * s) + 3 * math.sin(0.067 * s + 1.0) - 3 * math.sin(1.0),
                   6 * math.sin(0.027 * s + 0.6) + 2 * math.cos(0.051 * s) - 6 * math.sin(0.6) - 2, -s))


def frame(s):  # centre, right, up, forward
    t = (path(s + 0.05) - path(s - 0.05)).normalized()
    r = t.cross(Vector((0, 1, 0))).normalized()
    return path(s), r, r.cross(t), t


def smooth(a, b, x):
    k = min(max((x - a) / (b - a), 0.0), 1.0)
    return k * k * (3 - 2 * k)


class Mesh:
    """Vertices in engine coordinates, faces with their UVs and material."""

    def __init__(self):
        self.v, self.f, self.uv, self.m, self.mats = [], [], [], [], []

    def vert(self, p):
        self.v.append((p.x, -p.z, p.y))  # engine -> Blender
        return len(self.v) - 1

    def face(self, idx, uv, mat):
        if mat not in self.mats:
            self.mats.append(mat)
        self.f.append(idx)
        self.uv.append(uv)
        self.m.append(self.mats.index(mat))

    def grid(self, rows, us, vs, mat, inward=False, closed=True):
        """rows[i][j]: points; closed: j goes round. us per row, vs per column (one more than columns if closed)."""
        ids = [[self.vert(p) for p in row] for row in rows]
        n = len(rows[0])
        for i in range(len(rows) - 1):
            for j in range(n if closed else n - 1):
                k = (j + 1) % n
                q = [ids[i][j], ids[i][k], ids[i + 1][k], ids[i + 1][j]]
                uv = [(us[i], vs[j]), (us[i], vs[j + 1]), (us[i + 1], vs[j + 1]), (us[i + 1], vs[j])]
                if inward:
                    q, uv = q[::-1], uv[::-1]
                self.face(q, uv, mat)

    def build(self, name, sharp=32.0):
        me = bpy.data.meshes.new(name)
        me.from_pydata(self.v, [], self.f)
        for n in self.mats:
            me.materials.append(kit.material(n))
        layer = me.uv_layers.new(name="UVMap").data
        for p, uv, m in zip(me.polygons, self.uv, self.m):
            p.material_index = m
            p.use_smooth = True
            for li, (u, v) in zip(p.loop_indices, uv):
                layer[li].uv = (u, 1.0 - v)  # the exporter turns v over again
        bm = bmesh.new()
        bm.from_mesh(me)
        for e in bm.edges:
            if len(e.link_faces) == 2 and e.calc_face_angle(0) > math.radians(sharp):
                e.smooth = False
        bm.to_mesh(me)
        bm.free()
        ob = bpy.data.objects.new(name, me)
        bpy.context.collection.objects.link(ob)
        return ob


def circle(s, radius, n, turn=0.0):
    c, r, u, _ = frame(s)
    return [c + (r * math.cos(turn + TAU * j / n) + u * math.sin(turn + TAU * j / n)) * radius for j in range(n)]


def sheath():
    m = Mesh()
    flare = lambda s: smooth(226.0, DISC, s) ** 1.5 * 5.4
    # ribs: a raised band every 2.8 m, the wall between it a little further out
    stations, s = [], FROM
    while s < DISC - 0.1:
        for off, r in ((0.0, 2.98), (0.20, 2.80), (0.55, 2.80), (0.75, 2.98)):
            if s + off < DISC - 0.1:
                stations.append((s + off, r))
        s += 2.8
    stations.append((DISC, 2.98))
    n = 22
    m.grid([circle(s, r + flare(s), n) for s, r in stations], [s / 1.7 for s, _ in stations],
           [TAU * 2.9 * j / n / 1.7 for j in range(n + 1)], "cable_sheath", inward=True)
    c = m.vert(path(FROM))  # the dead end behind the start
    ring = [m.vert(p) for p in circle(FROM, 3.0, n)]
    for j in range(n):
        m.face([c, ring[j], ring[(j + 1) % n]], [(0, 0), (1, 0), (1, 1)], "cable_sheath")
    rng = random.Random(7)
    for i in range(9):  # copper threads wound the other way, between wall and fibres
        a0, turn, rad = TAU * (i + rng.random() * 0.5) / 9, -TAU / rng.uniform(40, 55), rng.uniform(2.55, 2.72)
        ss = [FROM + 2.2 * k for k in range(int((TO - FROM) / 2.2) + 1)]
        rows = []
        for s in ss:
            c, r, u, t = frame(s)
            a = a0 + turn * s
            out = r * math.cos(a) + u * math.sin(a)
            side = t.cross(out)
            at = c + out * (rad + flare(s) * 0.9)
            rows.append([at - out * 0.035, at + side * 0.035, at + out * 0.035, at - side * 0.035])
        m.grid(rows, [s / 1.7 for s in ss], [j * 0.1 for j in range(5)], "cable_copper")
    lathe(m, DISC, ((0.0, 0.0), (0.0, 8.6)), 48, "cable_sheath")  # the dark behind the lens (cable_end glows whole)
    return m.build("cable_sheath")


def fibres():
    m = Mesh()
    rng = random.Random(3)
    count, sides = 14, 12
    radii = [0.25, 0.38, 0.29, 0.34, 0.26, 0.40, 0.27, 0.36, 0.30, 0.25, 0.39, 0.28, 0.33, 0.31]
    total = sum(radii)
    at = 0.0
    for i, rf in enumerate(radii):
        a0 = TAU * (at + rf / 2) / total
        at += rf
        wob, ph = rng.uniform(0.02, 0.09), rng.uniform(0, TAU)
        ss = [FROM + 2.2 * k for k in range(int((TO - FROM) / 2.2) + 1)]
        rows = []
        for s in ss:
            c, r, u, t = frame(s)
            a = a0 + TAU * s / 70.0
            out = r * math.cos(a) + u * math.sin(a)
            side = t.cross(out)
            spread = smooth(228.0, TO + 6.0, s)
            dist = 2.03 + rf + wob * math.sin(0.11 * s + ph) + spread ** 1.3 * (3.4 + (i % 3) * 0.9)
            p = c + out * dist
            thin = rf * (1.0 - 0.35 * spread)
            rows.append([p + (out * math.cos(TAU * j / sides) + side * math.sin(TAU * j / sides)) * thin for j in range(sides)])
        # v: the fibre's number, plus 0.02..0.98 round it (never the next number)
        m.grid(rows, ss, [i + 0.02 + 0.96 * j / sides for j in range(sides + 1)], "cable_glass")
    return m.build("cable_fibres", 60.0)


def lathe(m, s, profile, n, mat, turn=0.0):
    """profile: (metres along the tunnel from s, radius), round the axis at s."""
    c, r, u, t = frame(s)
    rows = [[c + t * ds + (r * math.cos(turn + TAU * j / n) + u * math.sin(turn + TAU * j / n)) * rad for j in range(n)] for ds, rad in profile]
    m.grid(rows, [k * 0.3 for k in range(len(profile))], [j / n for j in range(n + 1)], mat)


def block(m, s, a, rad, size, mat, skew=0.0):
    """A box on the circle at s: size = (radial, round, along)."""
    c, r, u, t = frame(s)
    out = r * math.cos(a) + u * math.sin(a)
    side = t.cross(out)
    mid = c + out * rad
    sx, sy, sz = (v / 2 for v in size)
    ids = [m.vert(mid + out * (i * sx) + side * (j * sy + i * skew) + t * (k * sz)) for i in (-1, 1) for j in (-1, 1) for k in (-1, 1)]
    for q in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)):
        m.face([ids[i] for i in q], [(0, 0), (1, 0), (1, 1), (0, 1)], mat)


def iris(m, s, r0, r1, blades, turn):
    """Overlapping curved blades round the opening."""
    c, r, u, t = frame(s)
    for b in range(blades):
        a0 = turn + TAU * b / blades
        rows = []
        for k in range(5):
            f = k / 4
            rad = r1 + (r0 - r1) * f
            a = a0 + f * 0.75
            w = (TAU / blades) * (1.05 - 0.8 * f)
            off = t * (-0.10 + 0.16 * (b % 2) + 0.05 * f)
            rows.append([c + off + (r * math.cos(a + w * e) + u * math.sin(a + w * e)) * rad for e in (0.0, 0.5, 1.0)])
        m.grid(rows, [k * 0.25 for k in range(5)], [0, 0.5, 1], "cable_metal", closed=False)


def rings():
    m = Mesh()
    iris(m, 259.0, 6.0, 8.4, 9, 0.2)  # the lens' own aperture, black against it
    for i, s in enumerate(JUNCTIONS):
        turn = 0.37 * i
        lathe(m, s, ((-0.55, 3.0), (-0.55, 2.30), (-0.40, 2.12), (-0.40, 1.98), (-0.62, 1.90), (-0.62, 1.74), (-0.45, 1.66),
                     (0.45, 1.66), (0.62, 1.78), (0.55, 3.0)), 48, "cable_metal")
        iris(m, s, 1.34, 1.72, 11, turn)
        lathe(m, s - 0.64, ((0.0, 2.02), (-0.06, 2.10), (-0.06, 2.20), (0.0, 2.28)), 48, "cable_metal")  # a raised collar
        for k in range(12):
            a = turn + TAU * k / 12
            block(m, s, a, 2.40, (0.62, 0.34, 1.35), "cable_metal", 0.05)
            block(m, s - 0.72, a + TAU / 24, 2.55, (0.16, 0.16, 0.18), "cable_metal")
    for k in range(10):  # the aperture before the lens
        a = TAU * k / 10
        block(m, 255.0, a, 7.0, (3.2, 0.5, 0.5), "cable_metal", 1.3)
    lathe(m, 255.0, ((-0.4, 8.6), (-0.4, 6.4), (0.0, 6.1), (0.4, 6.4), (0.4, 8.6)), 56, "cable_metal")
    return m.build("cable_rings")


def inlay():
    m = Mesh()

    def band(s, radius, thick, n=56):
        lathe(m, s, ((0.0, radius + thick), (-thick, radius), (0.0, radius - thick), (thick, radius), (0.0, radius + thick)), n, "cable_inlay")

    for i, s in enumerate(JUNCTIONS):
        band(s - 0.63, 1.82, 0.028)
        band(s - 0.56, 2.72, 0.02, 48)
        for k in range(12):  # short bars up the clamps
            block(m, s - 0.70, 0.37 * i + TAU * k / 12, 2.40, (0.36, 0.05, 0.05), "cable_inlay")
    rng = random.Random(11)
    s = FROM + 0.55 + 0.1
    while s < 226.0:  # small marks on the ribs, seen between the fibres: they count off the speed
        for k in range(4):
            block(m, s + 0.3, TAU * (k + rng.random()) / 4, 2.76, (0.04, rng.uniform(0.25, 0.8), 0.07), "cable_inlay")
        s += 2.8
    band(254.5, 6.2, 0.07)
    band(DISC - 0.5, 4.4, 0.04)
    return m.build("cable_inlay", 80.0)


def end():
    m = Mesh()
    n = 56
    c = m.vert(path(DISC - 0.3))
    ring = [m.vert(p) for p in circle(DISC - 0.3, 2.5, n)]
    for j in range(n):  # facing back up the tunnel
        m.face([c, ring[(j + 1) % n], ring[j]], [(0.5, 0.5), (1, 0.5), (0.5, 1)], "cable_end")
    for r0, r1 in ((3.5, 3.72), (5.3, 5.4)):  # the lens' elements, dark between them
        lathe(m, DISC - 0.3, ((0.0, r0), (0.0, r1)), n, "cable_end")
    return m.build("cable_end")


PIECES = dict(cable_sheath=sheath, cable_fibres=fibres, cable_rings=rings, cable_inlay=inlay, cable_end=end)


def main(out, names):
    os.makedirs(out, exist_ok=True)
    total = 0
    for n in names or PIECES:
        ob = PIECES[n]()
        ob.data.calc_loop_triangles()
        tris = len(ob.data.loop_triangles)
        total += tris
        p = os.path.join(out, n + ".glb")
        kit.export(ob, p)
        print("CABLE", n, "tris", tris, "kb", os.path.getsize(p) // 1024)
    print("CABLE total tris", total)


if __name__ == "__main__" and "--" in sys.argv:
    argv = sys.argv[sys.argv.index("--") + 1:]
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete()
    main(argv[0], argv[1:])
