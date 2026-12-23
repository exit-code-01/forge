"""tools/blender/build_wood_places.py: the buildings and things of the Hollow Wood (ADR-047).

    blender -b --factory-startup -t 4 -P tools/blender/build_wood_places.py -- assets/models [piece ...]

Each model has its origin on the ground at the middle; its front is Blender +Y (engine -Z, north).
assets/scripts/wood_life.lua puts them in place. Our own work, CC0.
"""
import math
import os
import random
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector, noise

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_kit as kit  # noqa: E402
import build_station as st  # noqa: E402  (its end_ materials and corrugated sheets)

# name -> (preview tint, roughness, metallic, metres per tile, emission)
M = {
    "wp_timber": (0.20, 0.15, 0.10), "wp_floor": (0.34, 0.26, 0.17), "wp_board": (0.30, 0.28, 0.23), "wp_pale": (0.55, 0.42, 0.26),
    "wp_log": (0.25, 0.19, 0.13), "wp_endgrain": (0.55, 0.42, 0.27), "wp_white": (0.62, 0.62, 0.55), "wp_blue": (0.07, 0.15, 0.22),
    "wp_green": (0.11, 0.19, 0.13), "wp_moss": (0.12, 0.17, 0.05), "wp_brick": (0.32, 0.13, 0.08), "wp_glass": (0.5, 0.6, 0.6),
    "wp_pane": (0.45, 0.6, 0.52), "wp_sack": (0.42, 0.34, 0.2), "wp_soil": (0.10, 0.07, 0.05), "wp_cloth_red": (0.26, 0.06, 0.04),
    "wp_cloth_blue": (0.10, 0.13, 0.19), "wp_paper": (0.68, 0.64, 0.5), "wp_stone": (0.33, 0.33, 0.31), "wp_leaf": (0.09, 0.16, 0.04),
    "wp_map": (0.20, 0.26, 0.12), "wp_water": (0.07, 0.16, 0.20),
}
for _n, _t in M.items():
    kit.MATS[_n] = (_t, 0.85, 0.0, {"wp_brick": 1.2, "wp_moss": 1.4, "wp_stone": 1.6, "wp_soil": 1.0, "wp_sack": 0.6, "wp_map": 1.0}.get(_n, 1.0), None)
kit.MATS["wp_bulb"] = ((1.0, 0.8, 0.5), 0.4, 0.0, 1.0, (1.0, 0.65, 0.3))
GRAIN = {"wp_timber", "wp_floor", "wp_board", "wp_pale"}

TIMBER, FLOOR, BOARD, PALE, LOG, END, WHITE, BLUE, GREEN, MOSS, BRICK, GLASS, PANE, SACK, SOIL, REDC, BLUEC, PAPER, STONE, LEAF, MAP, WATER = M
BULB, AMBER, RED_LAMP = "wp_bulb", "emit_amber", "emit_red"
IRON, RUST, RED, CREAM, PLATE, CONC, SHEET, STEEL, BOARDK, CHALK = ("end_iron", "end_rust", "end_red", "end_cream", "end_plate", "end_concrete",
                                                                   "end_sheet", "end_cable_steel", "end_board", "end_chalk")
RUB = "pbr_rubber"


def V(*a):
    return Vector(a)


def rx(d):
    return Matrix.Rotation(math.radians(d), 3, "X")


def ry(d):
    return Matrix.Rotation(math.radians(d), 3, "Y")


def rz(d):
    return Matrix.Rotation(math.radians(d), 3, "Z")


CUBE = [(-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1), (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)]
FACES = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]


class Model(kit.Piece):
    """A kit.Piece made from raw meshes (hundreds of boards are slow through bpy.ops), with wood grain along each part."""

    def __init__(self, name, seed=1):
        super().__init__(name)
        self.r = random.Random(seed)
        self.grain = {}

    def raw(self, verts, faces, mat, smooth=False, bevel=0.0, seg=1):
        me = bpy.data.meshes.new("m")
        me.from_pydata([tuple(v) for v in verts], [], faces)
        ob = bpy.data.objects.new("m", me)
        bpy.context.scene.collection.objects.link(ob)
        ob.data.materials.append(kit.material(mat))
        for p in me.polygons:
            p.use_smooth = smooth or bevel > 0
        if bevel > 0:
            md = ob.modifiers.new("b", "BEVEL")
            md.width, md.segments, md.limit_method, md.angle_limit = bevel, seg, "ANGLE", math.radians(40)
            md.harden_normals = True
        self.parts.append(ob)
        return ob

    def box(self, c, s, mat, bevel=0.006, seg=1, rot=None):
        hair = 0.00063 * (len(self.parts) % 7)  # (as kit: no two faces in one plane)
        s = tuple(v + 2 * hair for v in s)
        R = rot or Matrix.Identity(3)
        c = Vector(c)
        verts = [c + R @ Vector((x * s[0] / 2, y * s[1] / 2, z * s[2] / 2)) for x, y, z in CUBE]
        ob = self.raw(verts, FACES, mat, False, min(bevel, min(s) * 0.4) if bevel > 0 else 0.0, seg)
        if mat in GRAIN:
            a = max(range(3), key=lambda i: s[i])
            self.grain[ob.name] = (R @ Vector([1 if i == a else 0 for i in range(3)]), c, sorted(s)[1])
        return ob

    def cyl(self, a, b, r, mat, r2=None, n=12, bevel=0.0, seg=1, caps=True, smooth=True):
        a, b = Vector(a), Vector(b)
        d = (b - a).normalized()
        u = d.orthogonal().normalized()
        w = d.cross(u)
        r2 = r if r2 is None else r2
        verts = [p + (u * math.cos(2 * math.pi * k / n) + w * math.sin(2 * math.pi * k / n)) * q for p, q in ((a, r), (b, r2)) for k in range(n)]
        faces = [(k, (k + 1) % n, n + (k + 1) % n, n + k) for k in range(n)]
        ob = self.raw(verts, faces, mat, smooth)
        if caps:  # flat ends, their own part so they stay flat
            self.raw(verts, [tuple(range(n))[::-1], tuple(range(n, 2 * n))], END if mat == LOG else mat)
        return ob

    def tube(self, pts, r, mat, n=6, close=False):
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
        return self.raw(verts, faces, mat, True)

    def ring(self, c, axis, R, r, mat, n=24, m=6):
        q = Vector(axis).to_track_quat("Z", "Y").to_matrix()
        return self.tube([Vector(c) + q @ Vector((math.cos(2 * math.pi * i / n) * R, math.sin(2 * math.pi * i / n) * R, 0)) for i in range(n)], r, mat, m, True)

    def quad(self, pts, mat, thick=0.0):
        if not thick:
            return self.raw(pts, [tuple(range(len(pts)))], mat)
        n = (Vector(pts[1]) - Vector(pts[0])).cross(Vector(pts[2]) - Vector(pts[0])).normalized() * thick
        k = len(pts)
        verts = [Vector(p) for p in pts] + [Vector(p) + n for p in pts]
        faces = [tuple(range(k))[::-1], tuple(range(k, 2 * k))] + [(i, (i + 1) % k, k + (i + 1) % k, k + i) for i in range(k)]
        return self.raw(verts, faces, mat)

    def blob(self, c, s, mat, seed=0, rough=0.25, sub=2, smooth=True):
        """A lumpy ball: sacks, soil, stones, moss."""
        import bmesh
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=1.0)
        c = Vector(c)
        verts = []
        for v in bm.verts:
            d = v.co.normalized()
            k = 1.0 + rough * noise.noise(d * 1.7 + Vector((seed * 7.3, 0, 0)))
            verts.append(c + Vector((d.x * s[0], d.y * s[1], d.z * s[2])) * k)
        faces = [tuple(v.index for v in f.verts) for f in bm.faces]
        bm.free()
        return self.raw(verts, faces, mat, smooth)

    def text(self, body, c, size, mat, face=0.0, depth=0.004):
        """Lettering on an upright plate; face = 0 reads from the north (+Y), 180 from the south."""
        cu = bpy.data.curves.new("t", "FONT")
        cu.body, cu.size, cu.align_x, cu.align_y, cu.resolution_u, cu.extrude = body, size, "CENTER", "CENTER", 1, depth / 2
        tmp = bpy.data.objects.new("t", cu)
        bpy.context.scene.collection.objects.link(tmp)
        dg = bpy.context.evaluated_depsgraph_get()
        me = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg))
        bpy.data.objects.remove(tmp)
        me.transform(Matrix.Translation(c) @ (rz(face + 180) @ rx(90)).to_4x4())
        ob = bpy.data.objects.new("m", me)
        bpy.context.scene.collection.objects.link(ob)
        ob.data.materials.clear()
        ob.data.materials.append(kit.material(mat))
        self.parts.append(ob)

    def cable(self, a, b, sag, r, mat=RUB, n=10, m=5):
        a, b = Vector(a), Vector(b)
        self.tube([a.lerp(b, i / n) - V(0, 0, sag * 4 * (i / n) * (1 - i / n)) for i in range(n + 1)], r, mat, m)

    def build(self):
        dg = bpy.context.evaluated_depsgraph_get()
        for ob in self.parts:
            me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg)) if ob.modifiers else ob.data
            ob.modifiers.clear()
            ob.data = me
            kit.box_uv(me)
            g = self.grain.get(ob.name)
            if g:  # the plank picture: grain along u, one of its four boards across
                L, c, width = g
                stripe = self.r.randrange(4)
                shift = self.r.random()
                uv = me.uv_layers[0].data
                for p in me.polygons:
                    w = p.normal.cross(L)
                    w = (L.orthogonal() if w.length < 0.3 else w).normalized()
                    for li in p.loop_indices:
                        d = me.vertices[me.loops[li].vertex_index].co - c
                        uv[li].uv = (d.dot(L) / 1.8 + shift, stripe * 0.25 + 0.125 + max(-0.55, min(0.55, d.dot(w) / width)) * 0.19)
        bpy.ops.object.select_all(action="DESELECT")
        for ob in self.parts:
            ob.select_set(True)
        bpy.context.view_layer.objects.active = self.parts[0]
        bpy.ops.object.join()
        ob = bpy.context.active_object
        ob.name = ob.data.name = self.name
        return ob


# ---- the hall: the upper floor of the cable station, the safehouse -----------------------------------------------------------------
HX, HY, EAVE, RIDGE, FL = 6.0, 4.5, 3.2, 4.2, 0.12


def roof_z(y):
    return EAVE + (RIDGE - EAVE) * (1 - abs(y) / HY)


# openings per wall: (from, to, sill, head, is a door); s runs along x for north/south, along y for the gables
NORTH = [(-4.95, -3.85, 0.75, 2.75, False), (-1.5, 1.5, -1, 2.8, True), (3.85, 4.95, 0.75, 2.75, False)]
SOUTH = [(-4.7, -3.5, 0.75, 2.75, False), (-1.35, -0.15, 0.75, 2.75, False), (1.8, 4.2, -1, 2.55, True), (4.75, 5.55, 0.75, 2.75, False)]
WEST = [(-2.7, -1.5, 0.75, 2.75, False), (0.2, 1.4, 0.75, 2.75, False)]
EAST = [(-2.9, -1.7, 1.25, 2.75, False), (1.6, 2.8, 0.75, 2.75, False)]


def walls():
    """(axis point, along, outward, half length, openings, gable)"""
    return [(V(0, HY, 0), V(1, 0, 0), V(0, 1, 0), HX, NORTH, False), (V(0, -HY, 0), V(1, 0, 0), V(0, -1, 0), HX, SOUTH, False),
            (V(-HX, 0, 0), V(0, 1, 0), V(-1, 0, 0), HY, WEST, True), (V(HX, 0, 0), V(0, 1, 0), V(1, 0, 0), HY, EAST, True)]


def hbox(P, o, a, n, s0, s1, z0, z1, d0, d1, mat, bevel=0.006):
    """A box on a wall: s along it, z up, d outward from the wall line."""
    s0, s1 = sorted((s0, s1))
    c = o + a * (s0 + s1) / 2 + n * (d0 + d1) / 2 + V(0, 0, (z0 + z1) / 2)
    R = Matrix((a, n, V(0, 0, 1))).transposed()
    if R.determinant() < 0:
        R = Matrix((a, -n, V(0, 0, 1))).transposed()
    P.box(c, (s1 - s0, d1 - d0, z1 - z0), mat, bevel, 1, R)


def hall():
    P = Model("wood_hall", 3)
    r = P.r
    # stone footing and sills, then the floor: boards along x, none quite like the next
    for y in (-HY + 0.17, HY - 0.17):
        P.box((0, y, -0.19), (2 * HX - 0.08, 0.3, 0.42), STONE, 0.03)
    for x in (-HX + 0.17, HX - 0.17):
        P.box((x, 0, -0.19), (0.3, 2 * HY - 0.64, 0.42), STONE, 0.03)
    y = -HY + 0.05
    while y < HY - 0.06:
        w = min(r.uniform(0.2, 0.26), HY - 0.05 - y)
        cuts = [-HX + 0.05] + sorted(r.uniform(-4.5, 4.5) for _ in range(1)) + [HX - 0.05]
        for a, b in zip(cuts, cuts[1:]):
            P.box(((a + b) / 2, y + w / 2, FL - 0.03 + r.uniform(-0.003, 0.003)), (b - a - 0.008, w - 0.009, 0.06), FLOOR, 0.004)
        y += w
    P.box((0, 0, 0.0), (2 * HX - 0.3, 2 * HY - 0.3, 0.05), TIMBER, 0)  # (what one sees between the boards)
    # ramps at the doors
    for y0, out, x, w in ((HY - 0.05, 1, 0.0, 3.1), (-HY + 0.05, -1, 3.0, 2.5)):
        for i in range(int(w / 0.31)):
            xa = x - w / 2 + i * w / int(w / 0.31)
            xb = xa + w / int(w / 0.31) - 0.012
            y1 = y0 + out * 1.0
            pts = [(xa, y0, FL - 0.002), (xb, y0, FL - 0.002), (xb, y1, -0.015), (xa, y1, -0.015)]
            P.quad(pts if out < 0 else pts[::-1], FLOOR, 0.05)
        for k in (0.35, 0.68):
            P.box((x, y0 + out * k, FL - (FL + 0.015) * k + 0.008), (w - 0.1, 0.035, 0.016), RUST, 0.003)
    # walls: the frame inside, boards outside
    for o, a, n, L, holes, gable in walls():
        def top(s, gable=gable):
            return roof_z(s) - 0.04 if gable else EAVE + 0.02
        cuts = sorted({-L, L} | {v for h in holes for v in h[:2]} | ({0.0} if gable else set()))
        for c0, c1 in zip(cuts, cuts[1:]):
            k = max(1, round((c1 - c0) / 0.2))
            for i in range(k):
                s0, s1 = c0 + (c1 - c0) * i / k, c0 + (c1 - c0) * (i + 1) / k
                m = (s0 + s1) / 2
                hole = next((h for h in holes if h[0] < m < h[1]), None)
                d = 0.012 * (i % 2) + r.uniform(0, 0.004)
                spans = [(r.uniform(-0.12, -0.04), None)] if not hole else ([(-0.1, hole[2] - 0.0)] if hole[2] > 0 else []) + [(hole[3], None)]
                for z0, z1 in spans:
                    if z1 is None:  # to the roof, the top cut to its slope
                        za, zb = top(s0), top(s1)
                        q = [o + a * s + n * d + V(0, 0, z) for s, z in ((s0 - 0.005, z0), (s1 + 0.005, z0), (s1 + 0.005, zb), (s0 - 0.005, za))]
                        if a.cross(V(0, 0, 1)).dot(n) < 0:
                            q = q[::-1]
                        P.quad(q, BOARD, 0.028)
                    else:
                        hbox(P, o, a, n, s0 - 0.005, s1 + 0.005, z0, z1, d, d + 0.028, BOARD, 0)
        # posts: corners, beside each opening, and where a long stretch needs one
        posts = {-L + 0.1, L - 0.1} | {h[0] - 0.09 for h in holes} | {h[1] + 0.09 for h in holes}
        for s in sorted(posts):
            hbox(P, o, a, n, s - 0.075, s + 0.075, -0.02, (roof_z(s) - 0.12) if gable else EAVE - 0.06, -0.17, -0.005, TIMBER, 0.012)
        hbox(P, o, a, n, -L + 0.1, L - 0.1, EAVE - 0.14, EAVE, -0.19, -0.01, TIMBER, 0.012)  # wall plate
        # rails between the posts, and the sill, broken at the doors
        doors = [h for h in holes if h[4]]
        for z, t in ((FL + 0.06, 0.12), (1.0, 0.09)):
            seg = [-L + 0.17] + [v for h in (doors if z < 0.5 else holes) for v in (h[0] - 0.16, h[1] + 0.16)] + [L - 0.17]
            for s0, s1 in zip(seg[::2], seg[1::2]):
                if s1 - s0 > 0.15:
                    hbox(P, o, a, n, s0, s1, z - t / 2, z + t / 2, -0.11, -0.01, TIMBER, 0.006)
        for s, k in ((-L + 0.2, 1), (L - 0.2, -1)):  # a brace in each corner
            p0, p1 = o + a * s - n * 0.055 + V(0, 0, 2.2), o + a * (s + k * 0.75) - n * 0.055 + V(0, 0, EAVE - 0.1)
            if not any(h[0] - 0.2 < s + k * 0.4 < h[1] + 0.2 for h in holes):
                P.cyl(p0, p1, 0.05, TIMBER, n=4, smooth=False)
        # windows and door jambs: a frame, glazing bars, a sill
        for s0, s1, z0, z1, door in holes:
            zb = FL if door else z0
            for s, k in ((s0, 1), (s1, -1)):
                hbox(P, o, a, n, s - 0.02, s + 0.02, zb, z1, -0.06, 0.075, TIMBER, 0.006)
                hbox(P, o, a, n, s - k * 0.11, s + k * 0.012, zb, z1 + 0.1, 0.045, 0.07, PALE, 0.004)
            hbox(P, o, a, n, s0 - 0.12, s1 + 0.12, z1, z1 + 0.11, 0.045, 0.085, PALE, 0.004)
            hbox(P, o, a, n, s0 - 0.02, s1 + 0.02, z1 - 0.02, z1 + 0.02, -0.06, 0.075, TIMBER, 0.006)
            if door:
                continue
            hbox(P, o, a, n, s0 - 0.1, s1 + 0.1, z0 - 0.05, z0 + 0.015, -0.14, 0.13, PALE, 0.008)
            hbox(P, o, a, n, (s0 + s1) / 2 - 0.022, (s0 + s1) / 2 + 0.022, z0, z1, -0.005, 0.035, WHITE, 0)
            for j in (1, 2):
                z = z0 + (z1 - z0) * j / 3
                hbox(P, o, a, n, s0 + 0.02, s1 - 0.02, z - 0.018, z + 0.018, -0.002, 0.03, WHITE, 0)
            for s in (s0 + 0.03, s1 - 0.03):
                hbox(P, o, a, n, s - 0.025, s + 0.025, z0, z1, -0.004, 0.038, WHITE, 0)
    # the sliding door: two leaves run back on their rail outside the north wall
    hbox(P, V(0, HY, 0), V(1, 0, 0), V(0, 1, 0), -3.35, 3.35, 2.93, 3.01, 0.11, 0.17, RUST)
    for x in (-3.2, -1.7, 1.7, 3.2):
        P.box((x, HY + 0.075, 2.99), (0.06, 0.12, 0.05), IRON, 0.004)
    for s in (-1, 1):
        cx = s * 2.34
        y = HY + 0.14
        for i in range(8):
            P.box((cx - 0.73 + i * 0.2085, y, 1.46), (0.2, 0.035, 2.66), GREEN, 0.004)
        for z in (0.32, 1.45, 2.6):
            P.box((cx, y + 0.032, z), (1.66, 0.03, 0.14), TIMBER, 0.005)
        P.box((cx, y + 0.03, 0.885), (0.12, 0.022, 1.45), TIMBER, 0.004, 1, ry(s * 52))
        for dx in (-0.55, 0.55):
            P.box((cx + dx, y, 2.84), (0.04, 0.05, 0.2), IRON, 0.004)
            P.cyl((cx + dx, y - 0.05, 2.93), (cx + dx, y + 0.04, 2.93), 0.055, IRON, n=10)
        P.ring((cx - s * 0.68, y + 0.06, 1.15), (0, 1, 0), 0.07, 0.012, RUST, 12, 5)
    # roof: rusty sheet on rafters and purlins, tie beams high over one's head
    slope = math.atan2(RIDGE - EAVE, HY)
    for side in (-1, 1):
        d = V(0, side * math.cos(slope), -math.sin(slope))
        ln = 4.98 / math.cos(slope)
        st.corrugated(P, (-HX - 0.35, 0, RIDGE + 0.035), (1, 0, 0), d, 2 * HX + 0.7, ln, SHEET, 0.27, 0.024)
        for i in range(9):
            x = -5.9 + i * 1.475
            mid = V(x, 0, RIDGE - 0.075) + d * ln / 2
            P.box(mid, (0.08, ln - 0.06, 0.13), TIMBER, 0.008, 1, rx(-side * math.degrees(slope)))
        for k in (0.4, 0.98):
            c = V(0, 0, RIDGE - 0.005) + d * ln * k
            P.box(c, (2 * HX + 0.5, 0.09, 0.05), TIMBER, 0.006, 1, rx(-side * math.degrees(slope)))
        for x in (-HX - 0.36, HX + 0.36):  # barge boards
            mid = V(x, 0, RIDGE - 0.02) + d * ln / 2
            P.box(mid, (0.04, ln, 0.17), BOARD, 0.006, 1, rx(-side * math.degrees(slope)))
        P.cyl((-HX - 0.35, side * 5.0, 3.06), (HX + 0.35, side * 5.0, 3.04), 0.055, RUST, n=8)  # gutter
    for x in (-HX - 0.1, HX + 0.1):
        P.tube([(x, HY + 0.5, 3.0), (x, HY + 0.13, 2.7), (x, HY + 0.1, 0.25), (x, HY + 0.35, 0.05)], 0.035, RUST, 8)
    P.box((0, 0, RIDGE - 0.09), (2 * HX + 0.5, 0.07, 0.16), TIMBER, 0.008)
    P.box((0, 0, RIDGE + 0.07), (2 * HX + 0.72, 0.34, 0.035), RUST, 0.008)
    for x in (-5.85, -3.55, 3.55, 5.85):
        P.box((x, 0, EAVE - 0.02), (0.11, 2 * HY - 0.2, 0.14), TIMBER, 0.01)
        P.box((x, 0, (EAVE + RIDGE) / 2 - 0.05), (0.1, 0.1, RIDGE - EAVE - 0.15), TIMBER, 0.008)
    for i in range(10):  # moss and fir litter in the gutter and on the north slope
        x, k = r.uniform(-6, 6), r.uniform(0.55, 1.0)
        y = 4.95 * k
        P.blob((x, y, roof_z(y) + 0.045), (r.uniform(0.08, 0.3), r.uniform(0.05, 0.14), 0.025), MOSS, i, 0.6, 1)

    # ---- what people left: shelves, hooks with coats, a calendar, papers
    def shelf(o, a, n, s0, s1, levels):
        for z in levels:
            hbox(P, o, a, n, s0, s1, z - 0.015, z + 0.015, -0.46, -0.16, PALE, 0.005)
            for s in (s0 + 0.08, s1 - 0.08):
                P.cyl(o + a * s - n * 0.17 + V(0, 0, z - 0.27), o + a * s - n * 0.4 + V(0, 0, z - 0.02), 0.012, IRON, n=6)
            s = s0 + 0.12
            while s < s1 - 0.15:
                c = o + a * s - n * r.uniform(0.26, 0.36) + V(0, 0, z + 0.015)
                k = r.randrange(5)
                if k == 0:  # jar
                    h = r.uniform(0.1, 0.2)
                    P.cyl(c, c + V(0, 0, h), 0.05, GLASS, n=8)
                    P.cyl(c + V(0, 0, h), c + V(0, 0, h + 0.02), 0.043, RUST, n=8)
                elif k == 1:  # tin
                    P.cyl(c, c + V(0, 0, r.uniform(0.09, 0.14)), 0.055, r.choice((RED, BLUE, CREAM)), n=8)
                elif k == 2:  # books
                    for j in range(r.randrange(3, 6)):
                        h = r.uniform(0.18, 0.25)
                        P.box(c + a * j * 0.037 + V(0, 0, h / 2), (0.033, 0.033, h) if a.x == 0 else (0.033, 0.16, h), r.choice((REDC, BLUEC, GREEN, PAPER)), 0.003)
                    s += 0.15
                elif k == 3:  # box
                    P.box(c + V(0, 0, 0.07), (0.22, 0.22, 0.14), r.choice((PALE, BOARD, IRON)), 0.008)
                    s += 0.08
                else:  # mug
                    P.cyl(c, c + V(0, 0, 0.1), 0.042, WHITE, n=8)
                    P.ring(c + a * 0.05 + V(0, 0, 0.05), n, 0.028, 0.007, WHITE, 8, 4)
                s += r.uniform(0.17, 0.28)
    north, south = (V(0, HY, 0), V(1, 0, 0), V(0, 1, 0)), (V(0, -HY, 0), V(1, 0, 0), V(0, -1, 0))
    west, east = (V(-HX, 0, 0), V(0, 1, 0), V(-1, 0, 0)), (V(HX, 0, 0), V(0, 1, 0), V(1, 0, 0))
    shelf(*west, -1.35, 0.05, (1.35, 1.8, 2.25))
    shelf(*west, 1.65, 3.9, (1.55, 2.05))
    shelf(*south, -3.2, -1.65, (1.3, 1.75, 2.2))
    shelf(*north, 1.85, 3.5, (1.9, 2.35))

    def hooks(o, a, n, s0, s1, coats):
        hbox(P, o, a, n, s0, s1, 1.72, 1.82, -0.2, -0.16, PALE, 0.005)
        k = int((s1 - s0) / 0.28)
        for i in range(k):
            c = o + a * (s0 + 0.14 + i * 0.28) - n * 0.2 + V(0, 0, 1.76)
            P.tube([c, c - n * 0.07 + V(0, 0, -0.02), c - n * 0.09 + V(0, 0, 0.035)], 0.008, IRON, 5)
        for i, mat in coats:  # a work coat: shoulders, a body that hangs in folds, two sleeves
            c = o + a * (s0 + 0.14 + i * 0.28) - n * 0.28
            def ring(z, w, d):
                return [c + a * (math.cos(t) * w) + n * (math.sin(t) * d * (1 + 0.25 * math.sin(5 * t))) + V(0, 0, z) for t in (2 * math.pi * j / 12 for j in range(12))]
            lv = [ring(1.76, 0.04, 0.03), ring(1.62, 0.2, 0.07), ring(1.35, 0.19, 0.08), ring(0.92, 0.24, 0.1)]
            verts = [v for l in lv for v in l]
            P.raw(verts, [(j * 12 + i2, j * 12 + (i2 + 1) % 12, (j + 1) * 12 + (i2 + 1) % 12, (j + 1) * 12 + i2) for j in range(3) for i2 in range(12)], mat, True)
            for s in (-1, 1):
                P.tube([c + a * s * 0.17 + V(0, 0, 1.6), c + a * s * 0.26 + V(0, 0, 1.3), c + a * s * 0.25 + V(0, 0, 1.02)], 0.05, mat, 8)
    hooks(*north, -3.55, -1.85, [])  # (the line board hangs under these)
    hooks(*south, 0.05, 1.45, [(1, BLUEC), (3, REDC)])
    for x, y in ((0.35, -4.0), (0.55, -3.98), (1.05, -4.05)):  # boots under them
        P.cyl((x, y, FL), (x, y, FL + 0.28), 0.06, RUB, n=8)
        P.box((x, y + 0.07, FL + 0.045), (0.12, 0.24, 0.09), RUB, 0.025, 2)
    for i in range(9):  # papers on the floor where they fell
        x, y = r.uniform(-5.2, 5.2), r.choice((-1, 1)) * r.uniform(2.6, 3.9)
        P.box((x, y, FL + 0.004 + i * 0.0004), (0.21, 0.29, 0.002), PAPER, 0, 1, rz(r.uniform(0, 180)))
    # a table knocked from its place: a stool on its side, a calendar stopped
    P.box((5.62, 0.35, 1.75), (0.015, 0.34, 0.46), PAPER, 0.002)
    P.box((5.61, 0.35, 1.9), (0.012, 0.3, 0.1), REDC, 0.002)
    c = V(4.9, -3.3, FL + 0.2)
    P.cyl(c, c + V(0.05, 0.02, 0.05) * 0.8, 0.17, PALE, n=14)
    for t in range(3):
        d = V(math.cos(t * 2.1), math.sin(t * 2.1), 0) * 0.11
        P.cyl(c + V(d.x, 0, d.y), c + V(d.x * 1.5 - 0.42, -0.3, d.y * 1.2), 0.018, PALE, n=6)
    # a hanging lamp, dark, over the middle but above all heads
    P.cable((0, 0, RIDGE - 0.15), (0, 0, 3.42), 0, 0.008)
    P.cyl((0, 0, 3.42), (0, 0, 3.24), 0.05, GREEN, r2=0.24, n=16, caps=False)
    P.blob((0, 0, 3.28), (0.055, 0.055, 0.075), GLASS, 0, 0, 2)
    return P.build()


def hall_glass():
    P = Model("wood_hall_glass", 4)
    for o, a, n, L, holes, gable in walls():
        for k, (s0, s1, z0, z1, door) in enumerate(holes):
            if door:
                continue
            top = z1 - 0.01
            if k == 0 and gable:  # one pane is gone
                top = z0 + (z1 - z0) / 3
            hbox(P, o, a, n, s0 + 0.04, s1 - 0.04, z0 + 0.01, top, 0.008, 0.012, GLASS, 0)
    return P.build()


# ---- furniture --------------------------------------------------------------------------------------------------------------------
def stove():
    P = Model("wood_stove", 5)
    P.box((0, 0, 0.012), (0.95, 0.95, 0.025), STONE, 0.006)
    for x in (-0.28, 0.28):
        for y in (-0.22, 0.22):
            P.tube([(x * 1.18, y * 1.18, 0.02), (x * 1.05, y * 1.05, 0.11), (x, y, 0.2)], 0.028, IRON, 6)
    P.box((0, 0, 0.46), (0.66, 0.52, 0.52), IRON, 0.035, 2)
    P.box((0, 0, 0.735), (0.76, 0.62, 0.035), IRON, 0.01)
    P.box((0, 0, 0.19), (0.7, 0.56, 0.03), IRON, 0.008)
    P.box((0, 0.27, 0.48), (0.4, 0.03, 0.34), RUST, 0.012)          # the door, front
    for i in range(5):
        P.box((-0.12 + i * 0.06, 0.29, 0.47), (0.03, 0.008, 0.17), AMBER, 0.002)  # fire through the bars
    P.box((0, 0.296, 0.47), (0.3, 0.008, 0.02), IRON, 0.002)
    P.tube([(0.15, 0.3, 0.56), (0.15, 0.34, 0.56), (0.15, 0.34, 0.44)], 0.01, STEEL, 6)
    for z in (0.4, 0.58):
        P.cyl((-0.215, 0.29, z - 0.03), (-0.215, 0.29, z + 0.03), 0.014, STEEL, n=8)
    for x in (-0.2, 0.2):
        P.cyl((x, 0, 0.75), (x, 0, 0.765), 0.11, IRON, n=16)
    P.cyl((0, -0.14, 0.73), (0, -0.14, 3.9), 0.085, IRON, n=14)     # flue, out through the roof
    for z in (0.78, 1.7, 2.7, 3.55):
        P.ring((0, -0.14, z), (0, 0, 1), 0.09, 0.012, RUST, 16, 4)
    P.cyl((0, -0.14, 3.9), (0, -0.14, 4.02), 0.16, RUST, r2=0.02, n=14)
    k = V(0.18, 0.05, 0.765)                                         # a kettle left on it
    P.cyl(k, k + V(0, 0, 0.13), 0.1, BLUE, r2=0.085, n=16)
    P.cyl(k + V(0, 0, 0.13), k + V(0, 0, 0.16), 0.055, BLUE, r2=0.02, n=12)
    P.tube([k + V(0.08, 0, 0.05), k + V(0.15, 0, 0.11), k + V(0.19, 0, 0.14)], 0.014, BLUE)
    P.tube([k + V(-0.07, 0, 0.13), k + V(-0.05, 0, 0.22), k + V(0.05, 0, 0.22), k + V(0.07, 0, 0.13)], 0.008, IRON, 5)
    for i in range(9):                                               # split wood beside it
        x, z = -0.62 + (i % 3) * 0.1 + (i // 3) * 0.04, 0.09 + (i // 3) * 0.09
        P.cyl((x - 0.0, -0.3, z), (x + P.r.uniform(-.02, .02), 0.12, z), 0.052, LOG, n=7, smooth=False)
    P.tube([(0.44, 0.1, 0.02), (0.47, -0.2, 0.75)], 0.012, IRON)    # poker
    return P.build()


def chair():
    P = Model("wood_chair", 6)
    for x in (-0.3, 0.3):
        P.box((x, 0.27, 0.32), (0.06, 0.06, 0.64), TIMBER, 0.012)
        P.box((x, -0.3, 0.52), (0.06, 0.07, 1.06), TIMBER, 0.012, 1, rx(8))
        P.box((x * 1.08, 0.0, 0.66), (0.09, 0.66, 0.035), PALE, 0.012, 2)
        P.box((x, 0, 0.18), (0.035, 0.55, 0.05), TIMBER, 0.006)
    for i in range(5):
        P.box((-0.22 + i * 0.11, 0.02, 0.4), (0.1, 0.56, 0.03), PALE, 0.006)
    for i in range(4):
        P.box((-0.195 + i * 0.13, -0.335, 0.74), (0.11, 0.025, 0.55), PALE, 0.008, 1, rx(8))
    P.box((0, -0.385, 1.04), (0.66, 0.05, 0.11), TIMBER, 0.02, 2, rx(8))
    P.box((0, 0.27, 0.36), (0.55, 0.035, 0.08), TIMBER, 0.008)
    P.blob((0, 0.02, 0.455), (0.27, 0.27, 0.06), REDC, 2, 0.15, 3)  # a flattened cushion
    # a blanket thrown over the back
    q = []
    for i in range(13):
        t = i / 12
        y = -0.24 - 0.1 * min(t * 2.2, 1) - (0.12 if t > 0.6 else 0) * min((t - 0.6) * 6, 1)
        z = 0.6 + 0.52 * math.sin(math.pi * min(t / 1.25 + 0.02, 1)) - max(0, t - 0.7) * 0.6
        q.append((y, z))
    for (y0, z0), (y1, z1) in zip(q, q[1:]):
        P.quad([(-0.02, y0, z0), (0.33, y0 + 0.01, z0 - 0.01), (0.33, y1 + 0.01, z1 - 0.01), (-0.02, y1, z1)], BLUEC, 0.014)
    return P.build()


def chest():
    P = Model("wood_chest", 7)
    R, H = 0.52, 0.62
    for z in (0.035, H):  # the two cheeks of a cable drum, lying, boards across
        for i in range(8):
            x = -R + (i + 0.5) * R / 4
            h = math.sqrt(max(R * R - x * x, 0.02))
            P.box((x, 0, z), (R / 4 - 0.008, 2 * h, 0.06), PALE if z > 0.3 else BOARD, 0.008)
    P.cyl((0, 0, 0.06), (0, 0, H - 0.03), 0.37, BOARD, n=28)
    for i in range(14):
        t = i * 2 * math.pi / 14
        P.box((0.378 * math.cos(t), 0.378 * math.sin(t), 0.33), (0.012, 0.12, 0.52), TIMBER, 0.003, 1, rz(math.degrees(t)))
    for z in (0.14, 0.52):
        P.ring((0, 0, z), (0, 0, 1), 0.392, 0.012, RUST, 36, 5)
    P.cyl((0, 0, H + 0.03), (0, 0, H + 0.075), 0.3, IRON, n=32)      # the lid
    P.ring((0, 0, H + 0.075), (0, 0, 1), 0.285, 0.012, RUST, 36, 6)
    P.ring((0, 0, H + 0.085), (0, 0, 1), 0.1, 0.022, STEEL, 28, 8)   # the glass eye
    P.blob((0, 0, H + 0.075), (0.085, 0.085, 0.05), GLASS, 0, 0, 3)
    P.cyl((0, 0, H + 0.077), (0, 0, H + 0.083), 0.035, "emit_cyan", n=16)
    for i in range(6):
        t = i * math.pi / 3
        P.cyl((0.22 * math.cos(t), 0.22 * math.sin(t), H + 0.075), (0.22 * math.cos(t), 0.22 * math.sin(t), H + 0.09), 0.018, STEEL, n=6)
    P.box((0, 0.395, 0.45), (0.1, 0.05, 0.16), IRON, 0.012)          # hasp
    P.ring((0, 0.43, 0.42), (0, 1, 0), 0.028, 0.008, STEEL, 12, 5)
    return P.build()


def board():
    P = Model("wood_board", 8)
    r = P.r
    # hangs against a wall: its back at y = -0.02, the floor at z = 0
    P.box((0, 0, 1.24), (1.42, 0.035, 0.86), BOARDK, 0.004)
    for z, w, h in ((0.79, 1.52, 0.06), (1.69, 1.52, 0.06)):
        P.box((0, 0.015, z), (w, 0.05, h), PALE, 0.01)
    for x in (-0.73, 0.73):
        P.box((x, 0.013, 1.24), (0.06, 0.047, 0.86), PALE, 0.01)
    # the line map: two cables with stations and hung cabins, chalked
    for pts, mat in (([(-0.62, 0.95), (-0.3, 1.1), (0.0, 1.16), (0.34, 1.38), (0.62, 1.45)], CHALK),
                     ([(-0.3, 1.1), (-0.15, 1.34), (-0.42, 1.52)], CHALK), ([(0.0, 1.16), (0.3, 1.02), (0.6, 0.98)], RED)):
        P.tube([(x, 0.027 if mat == RED else 0.022, z) for x, z in pts], 0.006, mat, 5)
        for x, z in pts[::2] + pts[-1:]:
            if mat != RED or x > 0.1:
                P.ring((x, 0.024, z), (0, 1, 0), 0.025, 0.006, mat, 12, 4)
    P.text("THE LINE", (-0.34, 0.022, 1.615), 0.085, CHALK)
    for x, z in ((0.17, 1.27), (-0.22, 1.22)):
        P.box((x, 0.03, z - 0.045), (0.07, 0.012, 0.05), RED, 0.004)
        P.cable((x, 0.03, z - 0.02), (x, 0.028, z), 0, 0.003, CHALK, 2)
    for i, (x, z) in enumerate(((0.45, 1.12), (0.5, 0.93), (-0.55, 1.25))):
        P.box((x, 0.022 + i * 0.001, z), (0.17, 0.004, 0.12), PAPER, 0, 1, ry(r.uniform(-7, 7)))
        P.cyl((x, 0.024, z + 0.05), (x, 0.035, z + 0.05), 0.008, RUST, n=8)
    for i in range(6):  # hooks with keys and tags
        x = -0.55 + i * 0.22
        P.tube([(x, 0.0, 0.73), (x, 0.06, 0.72), (x, 0.065, 0.75)], 0.006, STEEL, 5)
        if i in (0, 2, 3, 5):
            P.ring((x, 0.055, 0.69), (0, 1, 0), 0.028, 0.004, STEEL, 12, 4)
            P.box((x + 0.008, 0.058, 0.63), (0.018, 0.006, 0.09), RUST, 0.002)
            P.box((x - 0.02, 0.05, 0.6), (0.05, 0.005, 0.07), REDC, 0.002, 1, ry(12))
    # the clock, stopped at twenty to three
    c = V(0.45, 0.0, 1.97)
    P.cyl(c + V(0, -0.02, 0), c + V(0, 0.07, 0), 0.19, GREEN, n=32)
    P.ring(c + V(0, 0.075, 0), (0, 1, 0), 0.18, 0.015, STEEL, 32, 6)
    P.cyl(c + V(0, 0.07, 0), c + V(0, 0.074, 0), 0.165, PAPER, n=32)
    for i in range(12):
        t = i * math.pi / 6
        P.box(c + V(0.14 * math.sin(t), 0.077, 0.14 * math.cos(t)), (0.008, 0.002, 0.03), IRON, 0, 1, ry(math.degrees(t)))
    for t, ln, w in ((math.radians(80), 0.09, 0.012), (math.radians(240), 0.135, 0.007)):  # (read from the front, x runs the other way)
        t = -t
        P.box(c + V(ln / 2 * math.sin(t), 0.08 + w * 0.2, ln / 2 * math.cos(t)), (w, 0.003, ln), IRON, 0, 1, ry(math.degrees(t)))
    P.cyl(c + V(0, 0.074, 0), c + V(0, 0.09, 0), 0.012, STEEL, n=8)
    return P.build()


def bench():
    P = Model("wood_bench", 9)
    r = P.r
    for i in range(5):
        P.box((0, -0.28 + i * 0.14, 0.9), (1.9, 0.136, 0.07), PALE, 0.007)
    for x in (-0.86, 0.86):
        for y in (-0.27, 0.27):
            P.box((x, y, 0.435), (0.09, 0.09, 0.87), TIMBER, 0.012)
        P.box((x, 0, 0.2), (0.06, 0.46, 0.08), TIMBER, 0.008)
    P.box((0, 0, 0.22), (1.66, 0.5, 0.035), BOARD, 0.008)
    P.box((0, -0.34, 1.32), (1.9, 0.03, 0.72), BOARD, 0.006)        # tool board behind
    for i, x in enumerate((-0.75, -0.62, -0.5, -0.36)):              # spanners
        ln = 0.3 - i * 0.04
        P.box((x, -0.315, 1.55 - ln / 2), (0.022, 0.012, ln), STEEL, 0.004)
        P.ring((x, -0.315, 1.57), (0, 1, 0), 0.028, 0.009, STEEL, 12, 5)
    P.box((-0.1, -0.31, 1.5), (0.04, 0.025, 0.26), PALE, 0.008)      # hammer
    P.box((-0.1, -0.31, 1.65), (0.14, 0.04, 0.05), IRON, 0.008)
    P.quad([(0.08, -0.31, 1.62), (0.45, -0.31, 1.62), (0.45, -0.31, 1.54), (0.08, -0.31, 1.47)], STEEL, 0.003)  # saw
    P.box((0.04, -0.31, 1.56), (0.09, 0.025, 0.14), TIMBER, 0.02, 2)
    P.ring((0.7, -0.3, 1.45), (0, 1, 0), 0.11, 0.012, RED, 24, 5)    # a coil of cable
    P.ring((0.705, -0.29, 1.43), (0, 1, 0), 0.105, 0.012, RED, 24, 5)
    # vice
    v = V(-0.72, 0.2, 0.935)
    P.box(v + V(0, 0, 0.03), (0.16, 0.2, 0.05), BLUE, 0.01)
    for y in (-0.02, 0.09):
        P.box(v + V(0, y, 0.12), (0.17, 0.045, 0.14), BLUE, 0.012)
        P.box(v + V(0, y + (0.028 if y < 0 else -0.028), 0.17), (0.17, 0.01, 0.035), STEEL, 0.002)
    P.cyl(v + V(0, 0.1, 0.09), v + V(0, 0.22, 0.09), 0.02, STEEL, n=10)
    P.cyl(v + V(-0.09, 0.22, 0.09), v + V(0.09, 0.22, 0.09), 0.008, STEEL, n=8)
    # jointed lamp, lit
    P.cyl((0.78, -0.18, 0.935), (0.78, -0.18, 0.965), 0.09, GREEN, n=16)
    P.tube([(0.78, -0.18, 0.96), (0.86, -0.2, 1.3), (0.62, -0.06, 1.52)], 0.012, IRON)
    P.cyl((0.63, -0.065, 1.53), (0.53, 0.01, 1.4), 0.04, GREEN, r2=0.1, n=16, caps=False)
    P.blob((0.56, -0.01, 1.44), (0.035, 0.035, 0.035), BULB, 0, 0, 2)
    # parts laid out, a tape player
    for i in range(26):
        x, y = r.uniform(-0.45, 0.25), r.uniform(-0.12, 0.22)
        k = r.randrange(3)
        if k == 0:
            P.cyl((x, y, 0.936), (x, y, 0.95 + r.random() * 0.03), r.uniform(0.012, 0.035), r.choice((STEEL, RUST, IRON)), n=8)
        elif k == 1:
            P.ring((x, y, 0.945), (0, 0, 1), r.uniform(0.02, 0.045), 0.007, STEEL, 12, 4)
        else:
            P.box((x, y, 0.945), (r.uniform(0.03, 0.09), r.uniform(0.015, 0.03), 0.018), r.choice((STEEL, RED, CREAM)), 0.003, 1, rz(r.uniform(0, 180)))
    t = V(0.46, 0.06, 0.937)
    P.box(t + V(0, 0, 0.06), (0.36, 0.22, 0.12), CREAM, 0.018, 2)
    for x in (-0.075, 0.075):
        P.cyl(t + V(x, -0.015, 0.12), t + V(x, -0.015, 0.132), 0.052, IRON, n=20)
        P.cyl(t + V(x, -0.015, 0.13), t + V(x, -0.015, 0.138), 0.013, STEEL, n=8)
    for i in range(5):
        P.box(t + V(-0.1 + i * 0.05, 0.095, 0.125), (0.035, 0.035, 0.016), IRON if i else RED, 0.004)
    P.cable(t + V(0.18, 0, 0.05), (0.92, -0.3, 0.95), -0.1, 0.008)
    P.box((-0.3, 0.02, 0.33), (0.42, 0.28, 0.18), RED, 0.02, 2)      # tool box below
    P.tube([(-0.4, 0.02, 0.42), (-0.4, 0.02, 0.47), (-0.2, 0.02, 0.47), (-0.2, 0.02, 0.42)], 0.012, IRON)
    return P.build()


def string():
    P = Model("wood_string", 10)
    pts = []
    for i in range(41):
        x = -4.0 + i * 0.2
        t = (x + 4.0) % 2.0 / 2.0
        pts.append(V(x, 0.02 * math.sin(i * 0.9), 3.42 - 0.22 * 4 * t * (1 - t)))
    P.tube(pts, 0.009, RUB, 4)
    for i in range(1, 40, 2):
        p = pts[i]
        P.cyl(p, p - V(0, 0, 0.045), 0.016, IRON, n=6)
        P.blob(p - V(0, 0, 0.078), (0.027, 0.027, 0.038), BULB, 0, 0, 1)
    for s in (-1, 1):
        P.cable((s * 4.0, 0, 3.42), (s * 5.85, 0, 3.3), 0.03, 0.004, STEEL, 4)
        for x in (s * 2.0, s * 4.0):
            P.cable((x, 0, 3.42), (x, 0, 3.75), 0, 0.003, STEEL, 2)
    return P.build()


def relief():
    P = Model("wood_relief", 11)
    for x in (-0.68, 0.68):
        for y in (-0.68, 0.68):
            P.box((x, y, 0.37), (0.09, 0.09, 0.74), TIMBER, 0.014)
        P.box((x, 0, 0.18), (0.05, 1.3, 0.07), TIMBER, 0.008)
    P.box((0, 0, 0.18), (1.32, 0.05, 0.07), TIMBER, 0.008)
    P.box((0, 0, 0.77), (1.6, 1.6, 0.05), PALE, 0.01)
    for s in (-1, 1):
        P.box((0, s * 0.775, 0.815), (1.6, 0.05, 0.06), TIMBER, 0.012)
        P.box((s * 0.775, 0, 0.815), (0.05, 1.5, 0.06), TIMBER, 0.012)
    N = 30
    lamps = [(-0.46, 0.05), (0.0, 0.18), (0.48, 0.03)]

    def h(x, y):
        v = 0.055 * noise.noise(V(x * 2.4, y * 2.4, 0.3)) + 0.025 * noise.noise(V(x * 6, y * 6, 1.7))
        lake = math.hypot(x + 0.2, y + 0.55)
        hollow = math.hypot(x, y - 0.18)
        v += 0.1 * max(0, y - 0.3) - 0.05 * max(0, 1 - hollow / 0.3) + 0.05 * max(0, abs(x) - 0.55)
        return 0.81 + max(0.008, v + 0.035) if lake > 0.22 else 0.815
    verts = [V(-0.75 + 1.5 * i / N, -0.75 + 1.5 * j / N, h(-0.75 + 1.5 * i / N, -0.75 + 1.5 * j / N)) for j in range(N + 1) for i in range(N + 1)]
    faces = [(j * (N + 1) + i, j * (N + 1) + i + 1, (j + 1) * (N + 1) + i + 1, (j + 1) * (N + 1) + i) for j in range(N) for i in range(N)]
    P.raw(verts, faces, MAP, True)
    P.cyl((-0.2, -0.55, 0.812), (-0.2, -0.55, 0.819), 0.215, WATER, n=28)
    for i in range(150):  # little firs
        x, y = P.r.uniform(-0.7, 0.7), P.r.uniform(-0.7, 0.7)
        if math.hypot(x + 0.2, y + 0.55) > 0.26 and all(math.hypot(x - a, y - b) > 0.08 for a, b in lamps):
            z = h(x, y)
            P.cyl((x, y, z - 0.004), (x, y, z + P.r.uniform(0.03, 0.05)), 0.014, LEAF, r2=0.001, n=5, caps=False, smooth=False)
    S = (0.0, -0.36)  # the station, and three cables to the three lamps
    P.box((S[0], S[1], h(*S) + 0.018), (0.07, 0.055, 0.036), RED, 0.004)
    for x, y in lamps:
        a, b = V(S[0], S[1], h(*S) + 0.045), V(x, y, h(x, y) + 0.1)
        P.cable(a, b, 0.02, 0.0028, STEEL, 10, 4)
        P.cyl((x, y, h(x, y) - 0.005), b, 0.006, IRON, n=6)
        P.cyl(b, b + V(0, 0, 0.028), 0.03, IRON, r2=0.006, n=10, caps=False)
        P.blob(b + V(0, 0, -0.004), (0.017, 0.017, 0.02), AMBER, 0, 0, 1)
    P.box((0, 0.81, 0.775), (0.4, 0.012, 0.045), CREAM, 0.003)
    return P.build()


def sign():
    P = Model("wood_sign", 12)
    P.cyl((0, 0, -0.45), (0, 0, 2.15), 0.05, RUST, n=10)
    P.cyl((0, 0, 2.15), (0, 0, 2.19), 0.06, IRON, n=10)
    P.blob((0, 0, 0.0), (0.2, 0.2, 0.09), STONE, 3, 0.4, 2)
    P.box((0, 0, 1.85), (1.52, 0.03, 0.5), WHITE, 0.012, 2)
    for side, y in ((0, 0.017), (180, -0.017)):
        P.text("END OF THE LINE", (0, y * 1.08, 1.85), 0.145, BLUE, side)
        for z in (1.66, 2.04):
            P.box((0, y, z), (1.42, 0.004, 0.022), BLUE, 0)
    for x in (-0.7, 0.7):
        for z in (1.66, 2.04):
            P.cyl((x, -0.03, z), (x, 0.03, z), 0.018, STEEL, n=8)
    for x, z, w in ((-0.72, 1.62, 0.05), (0.66, 2.07, 0.035), (0.73, 1.63, 0.028), (-0.33, 2.085, 0.022)):  # chips gone to rust
        for y in (-0.019, 0.019):
            P.blob((x, y, z), (w, 0.0035, w * 0.6), RUST, int(x * 90), 0.7, 2, False)
    return P.build()


# ---- KEEPER's lamps ----------------------------------------------------------------------------------------------------------------
def lamp():
    P = Model("wood_lamp", 13)
    P.cyl((0, 0, -0.45), (0, 0, 0.12), 0.34, CONC, n=20)
    P.cyl((0, 0, 0.12), (0, 0, 0.16), 0.19, IRON, n=16)
    for i in range(8):
        t = i * math.pi / 4
        P.cyl((0.15 * math.cos(t), 0.15 * math.sin(t), 0.16), (0.15 * math.cos(t), 0.15 * math.sin(t), 0.2), 0.022, RUST, n=6)
    P.cyl((0, 0, 0.16), (0, 0, 3.6), 0.095, IRON, r2=0.075, n=14)
    P.cyl((0, 0, 3.6), (0, 0, 7.55), 0.07, IRON, r2=0.05, n=12)
    for z in (0.5, 3.6, 5.6):
        P.ring((0, 0, z), (0, 0, 1), 0.095 if z < 1 else 0.075, 0.016, RUST, 16, 5)
    for i in range(3):  # three stays with turnbuckles
        t = math.radians(90 + 120 * i)
        a, b = V(0.06 * math.cos(t), 0.06 * math.sin(t), 5.6), V(2.3 * math.cos(t), 2.3 * math.sin(t), 0.12)
        P.cyl(a, b, 0.009, STEEL, n=5)
        P.cyl(b.lerp(a, 0.1), b.lerp(a, 0.17), 0.025, RUST, n=8)
        P.cyl((b.x, b.y, -0.3), (b.x, b.y, 0.11), 0.09, CONC, n=10)
        P.ring((b.x, b.y, 0.14), (-math.sin(t), math.cos(t), 0), 0.035, 0.01, IRON, 12, 4)
    # the hood: a street lamp's cap, open below, with lids like an eye's on both faces; the eye hangs inside (wood_lamp_eye)
    n = 28
    for k, (mat, off) in enumerate(((GREEN, 0.0), (IRON, -0.022))):
        lv = []
        for z, rr in ((7.68, 0.06), (7.63, 0.3), (7.52, 0.46), (7.38, 0.52)):
            lv.append([V(math.cos(2 * math.pi * i / n) * (rr + off), math.sin(2 * math.pi * i / n) * (rr + off) * 0.8, z + off) for i in range(n)])
        verts = [v for l in lv for v in l]
        faces = [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i)[::(-1 if k == 0 else 1)] for j in range(3) for i in range(n)]
        P.raw(verts, faces, mat, True)
    P.tube([V(math.cos(2 * math.pi * i / n) * 0.515, math.sin(2 * math.pi * i / n) * 0.412, 7.375) for i in range(n)], 0.018, RUST, 5, True)
    P.cyl((0, 0, 7.66), (0, 0, 7.76), 0.09, IRON, r2=0.04, n=12)
    for s in (-1, 1):  # the lower lid, a curved steel lip under the eye, and its arms
        for y in (-0.27, 0.27):
            P.tube([V(-0.46, y * 0.55, 7.34), V(-0.3, y * 0.9, 7.08), V(0, y, 6.96), V(0.3, y * 0.9, 7.08), V(0.46, y * 0.55, 7.34)], 0.022, GREEN, 6)
        P.cyl((s * 0.46, 0, 7.36), (s * 0.06, 0, 6.86), 0.02, IRON, n=8)
    P.cyl((0, 0, 6.86), (0, 0, 6.94), 0.085, IRON, n=12)
    for s in (-1, 1):  # two fog nozzles at head height and above
        P.tube([(s * 0.08, 0, 1.5), (s * 0.3, 0, 1.52), (s * 0.4, 0, 1.6)], 0.035, RUST, 8)
        P.cyl((s * 0.39, 0, 1.59), (s * 0.5, 0, 1.7), 0.04, STEEL, r2=0.085, n=12, caps=False)
        P.ring((s * 0.5, 0, 1.7), (s, 0, 1), 0.085, 0.01, STEEL, 16, 4)
    P.box((0, 0.13, 1.15), (0.2, 0.11, 0.34), GREEN, 0.015, 2)      # the valve box
    P.cyl((0, 0.19, 1.22), (0, 0.2, 1.22), 0.045, PAPER, n=14)
    P.ring((0, 0.2, 1.22), (0, 1, 0), 0.047, 0.008, STEEL, 16, 4)
    P.tube([(0.05, 0.1, 6.9), (0.09, 0.02, 6.0), (0.085, 0.02, 3.6), (0.11, 0.03, 0.6), (0.2, 0.12, 0.2), (0.45, 0.25, 0.05), (1.0, 0.45, 0.025), (1.5, 0.4, 0.0)], 0.022, RUB, 6)
    for z in (1.9, 3.0, 4.3, 5.2, 6.4):
        P.box((0.06, 0.0, z), (0.09, 0.06, 0.03), RUST, 0.004)
    P.box((0, -0.1, 1.85), (0.22, 0.015, 0.14), CREAM, 0.003)       # its number plate
    P.blob((-0.12, 0.22, 0.12), (0.22, 0.2, 0.07), MOSS, 5, 0.6, 2)
    return P.build()


def lamp_eye():
    P = Model("wood_lamp_eye", 14)
    z = 7.2
    P.blob((0, 0, z), (0.2, 0.17, 0.2), AMBER, 0, 0, 3)
    for s in (-1, 1):  # an iris ring and a slit of a pupil on either face
        P.ring((0, s * 0.172, z), (0, 1, 0), 0.085, 0.014, IRON, 24, 6)
        P.blob((0, s * 0.172, z), (0.026, 0.012, 0.075), IRON, 0, 0, 2)
    P.ring((0, 0, z), (0, 0, 1), 0.202, 0.012, IRON, 28, 5)
    P.cyl((0, 0, z + 0.19), (0, 0, 7.55), 0.02, IRON, n=8)
    return P.build()


def fuse():
    P = Model("wood_fuse", 15)
    P.cyl((0, 0, -0.45), (0, 0, 0.75), 0.05, RUST, n=10)
    P.box((0, 0, 0.91), (0.4, 0.2, 0.46), GREEN, 0.018, 2)
    P.quad([(-0.23, -0.13, 1.14), (-0.23, 0.15, 1.17), (0.23, 0.15, 1.17), (0.23, -0.13, 1.14)][::-1], RUST, 0.012)  # rain lid
    P.box((0, 0.105, 0.9), (0.34, 0.012, 0.38), CREAM, 0.004)
    for x in (-0.12, 0.12):
        for z in (0.74, 1.06):
            P.cyl((x * 1.2, 0.1, z), (x * 1.2, 0.12, z), 0.012, STEEL, n=8)
    # the big red handle, up
    P.cyl((0.03, 0.11, 0.86), (0.03, 0.17, 0.86), 0.055, IRON, n=14)
    P.tube([(0.03, 0.16, 0.86), (0.03, 0.22, 0.98), (0.03, 0.24, 1.09)], 0.022, RED, 8)
    P.cyl((-0.05, 0.24, 1.09), (0.11, 0.24, 1.09), 0.03, RED, n=12)
    P.text("FUSE", (-0.04, 0.114, 0.76), 0.06, IRON)
    for i in range(3):
        P.cyl((-0.11 + i * 0.045, 0.11, 1.03), (-0.11 + i * 0.045, 0.125, 1.03), 0.016, RED_LAMP if i == 0 else IRON, n=10)
    P.tube([(-0.12, -0.02, 0.69), (-0.14, -0.05, 0.3), (-0.2, -0.05, 0.05), (-0.5, -0.1, 0.01)], 0.022, RUB, 6)
    P.blob((0.02, 0, 0.02), (0.16, 0.16, 0.07), STONE, 8, 0.4, 1)
    return P.build()


# ---- the gate between the two rock faces -------------------------------------------------------------------------------------------
def gate():
    P = Model("wood_gate", 16)
    r = P.r
    for s in (-1, 1):
        for y in (-0.36, 0.36):  # a leaf slides between the two posts of each side
            st.beam(P, (s * 4.32, y, -0.4), (s * 4.32, y, 5.0), 0.34, 0.22, IRON, up=(1, 0, 0))
            P.box((s * 4.32, y, 0.05), (0.56, 0.36, 0.12), CONC, 0.02)
            for z in (0.5, 1.6, 2.7, 3.8, 4.7):
                P.bolts([(s * 4.32 + dx, y + (0.11 if y > 0 else -0.11) + (0.008 if y > 0 else 0), z + dz) for dx in (-0.1, 0.1) for dz in (-0.07, 0.07)], 0.018, 0.012, RUST)
        for z in (0.12, 4.75):
            P.box((s * 4.32, 0, z), (0.2, 0.54, 0.12), IRON, 0.008)
        P.box((s * 4.75, 0, 2.3), (0.55, 0.5, 5.4), CONC, 0.05, 2)  # the footing let into the rock
        P.tube([(s * 4.3, 0.5, 4.9), (s * 4.72, 0.45, 3.2), (s * 4.95, 0.3, 3.0)], 0.03, RUST, 6)
    for y in (-0.36, 0.36):  # the lintel: two girders, the track between
        st.beam(P, (-4.75, y, 4.86), (4.75, y, 4.86), 0.34, 0.2, IRON)
    P.box((0, 0, 4.74), (9.0, 0.06, 0.07), STEEL, 0.006)
    for i in range(13):
        x = -4.2 + i * 0.7
        P.box((x, 0, 5.056), (0.1, 0.86, 0.05), RUST, 0.008)
    P.box((0, 0.48, 4.86), (8.6, 0.015, 0.22), "pbr_hazard", 0.003)
    # three great bolts, drawn up: a housing, a pin thick as an arm, the yellowed number
    for i, x in enumerate((-2.6, 0.0, 2.6)):
        for y in (-0.56, 0.56):
            P.box((x, y, 4.93), (0.5, 0.2, 0.44), GREEN, 0.03, 2)
            P.cyl((x, y, 4.5), (x, y, 4.69), 0.085, STEEL, n=16)
            P.cyl((x, y, 4.66), (x, y, 4.72), 0.13, IRON, n=16)
            P.cyl((x, y, 5.15), (x, y, 5.34), 0.1, RUST, n=14)
            for dx in (-0.18, 0.18):
                P.cyl((x + dx, y, 5.14), (x + dx, y, 5.17), 0.026, STEEL, n=6)
            P.text(str(i + 1), (x, y * 1.19, 4.93), 0.22, CREAM, 0 if y > 0 else 180)
    # the cable drum on top, its cable down to the track
    d = V(3.55, 0, 5.42)
    for y in (-0.3, 0.3):
        P.cyl(d + V(0, y - 0.025, 0), d + V(0, y + 0.025, 0), 0.34, RUST, n=28)
        for t in range(6):
            a = t * math.pi / 3
            P.box(d + V(0.17 * math.cos(a), y * 1.11, 0.17 * math.sin(a)), (0.3, 0.02, 0.04), IRON, 0.004, 1, ry(-math.degrees(a)))
        P.box(d + V(0, y * 1.35, -0.2), (0.14, 0.07, 0.42), IRON, 0.008)
    for i in range(7):
        P.ring(d + V(0, -0.22 + i * 0.07, 0), (0, 1, 0), 0.2, 0.03, STEEL, 18, 4)
    P.cyl(d + V(0, -0.48, 0), d + V(0, 0.48, 0), 0.055, STEEL, n=12)
    P.tube([d + V(-0.2, 0.1, 0), d + V(-0.23, 0.1, -0.35), (3.1, 0.05, 4.78)], 0.018, STEEL, 6)
    for i, (x, t) in enumerate(((-4.3, "HOLD"), (4.3, ""))):
        if t:
            P.box((x, 0.5, 1.7), (0.42, 0.02, 0.32), CREAM, 0.008)
            P.text("GATE\nCLOSED", (x, 0.514, 1.7), 0.08, BLUE)
        else:  # the signal box beside it
            P.box((x, 0.52, 1.35), (0.34, 0.14, 0.46), RED, 0.02, 2)
            P.cyl((x, 0.59, 1.45), (x, 0.61, 1.45), 0.05, AMBER, n=14)
    P.box((0, 0, -0.04), (8.7, 0.34, 0.1), CONC, 0.015)             # the sill, and its guide
    # the saddle falls away beside the road: a concrete footing under all of it, and the rock the portal is let into
    P.box((0, 0, -1.95), (10.2, 0.8, 3.7), CONC, 0.05)
    for s in (-1, 1):
        P.box((s * 4.75, 0, -1.9), (0.9, 1.1, 3.9), CONC, 0.06)
        for k, (x, y, z, sx, sy, sz) in enumerate(((6.3, 0.2, 0.2, 1.9, 1.5, 3.9), (8.2, -0.3, -0.9, 2.3, 1.9, 4.4), (6.9, -0.9, -2.2, 1.8, 1.6, 2.8), (10.4, 0.4, -2.0, 2.4, 1.7, 3.6))):
            rock = P.blob((s * x, y * s, z), (sx, sy, sz), STONE, 11 * k + s, 0.42, 3, False)
            top = max((v.co for v in rock.data.vertices), key=lambda v: v.z).copy()
            P.blob(top - V(0, 0, 0.14), (sx * 0.26, sy * 0.26, 0.24), MOSS, k + s, 0.5, 2)
    P.box((0, 0, 0.012), (8.7, 0.05, 0.02), STEEL, 0.004)
    for i in range(30):
        s = r.choice((-1, 1))
        P.blob((s * r.uniform(4.1, 4.9), r.uniform(-0.55, 0.55), r.uniform(0.0, 0.25)), (r.uniform(0.12, 0.3), r.uniform(0.1, 0.25), r.uniform(0.05, 0.14)), MOSS, i, 0.6, 1)
    return P.build()


def gate_leaf():
    P = Model("wood_gate_leaf", 17)
    r = P.r
    W, H = 3.96, 4.4
    for i in range(19):  # ribbed sheet in the frame, both faces the same
        x = -W / 2 + 0.14 + i * (W - 0.28) / 18
        P.box((x, 0, H / 2 + 0.03), ((W - 0.28) / 18 + 0.012, 0.05 + (i % 2) * 0.035, H - 0.3), GREEN, 0.008)
    for x in (-W / 2 + 0.09, W / 2 - 0.09):
        P.box((x, 0, H / 2 + 0.03), (0.18, 0.2, H - 0.06), IRON, 0.012)
    for z in (0.15, 1.55, 2.95, H - 0.1):
        P.box((0, 0, z), (W, 0.22, 0.18), IRON, 0.014)
        for y in (-0.112, 0.112):
            for i in range(9):
                x = -1.8 + i * 0.45
                P.cyl((x, y, z), (x, y * 1.12, z), 0.022, RUST, n=5, smooth=False)
    for y in (-0.085, 0.085):
        for z0, z1 in ((0.24, 1.46), (1.64, 2.86), (3.04, 4.2)):
            a, b = V(-1.8, y, z0), V(1.8, y, z1)
            d = b - a
            P.box((a + b) / 2, (d.length, 0.035, 0.1), RUST, 0.006, 1, ry(-math.degrees(math.atan2(d.z, d.x))))
    P.box((W / 2 + 0.006, 0, H / 2), (0.028, 0.1, H - 0.1), RUB, 0.006)   # the seal where the two leaves meet
    for x in (-1.5, 1.5):  # hangers and rollers
        for y in (-0.05, 0.05):
            P.box((x, y, H + 0.12), (0.12, 0.025, 0.3), IRON, 0.006)
        P.cyl((x, -0.085, H + 0.26), (x, 0.085, H + 0.26), 0.1, STEEL, n=16)
    for z in (1.55, 2.95):  # keepers for the bolts, at the meeting edge
        for y in (-0.15, 0.15):
            P.box((1.66, y, z), (0.3, 0.09, 0.24), IRON, 0.02, 2)
    for y, face in ((0.135, 0), (-0.135, 180)):
        P.box((0, y * 0.97, 2.25), (1.3, 0.012, 0.56), CREAM, 0.006)
        P.text("FOREST WORKS\nNO WAY THROUGH", (0, y * 1.05, 2.25), 0.12, BLUE, face)
        for i in range(5):
            P.blob((r.uniform(-1.8, 1.8), y * 0.75, r.uniform(0.2, 0.55)), (r.uniform(0.07, 0.2), 0.006, r.uniform(0.05, 0.13)), RUST, i, 0.8, 2, False)
    return P.build()


# ---- the mill: the saw hall, the log deck, the flume ---------------------------------------------------------------------------------
def brick_texture(path):
    """Old brick in lime mortar, 1.2 m a tile: 5 bricks by 16 courses."""
    W = 512
    rng = np.random.default_rng(21)
    y, x = np.mgrid[0:W, 0:W]
    course = y // 32
    xx = (x + (course % 2) * 51) % W
    col = (xx * 5) // W
    joint = (y % 32 < 4) | ((xx * 5) % W < 20)
    tone = rng.uniform(0.7, 1.15, (16, 5))[course, col]
    grime = rng.uniform(0.0, 1.0, (32, 32)).repeat(16, 0).repeat(16, 1)
    for k in (1, 2, 4, 8):
        grime = (grime + np.roll(grime, k, 0) + np.roll(grime, k, 1)) / 3
    img = np.zeros((W, W, 4), np.float32)
    img[..., :3] = np.array((0.46, 0.21, 0.13)) * tone[..., None]
    img[joint, :3] = (0.52, 0.49, 0.43)
    img[..., :3] *= (0.72 + 0.55 * grime + rng.uniform(-0.07, 0.07, (W, W)))[..., None]
    img[..., 3] = 1
    bi = bpy.data.images.new("brick", W, W, alpha=True)
    bi.pixels.foreach_set(np.clip(img[::-1], 0, 1).ravel())
    bi.filepath_raw, bi.file_format = path, "JPEG"
    bi.save()


def log_(P, a, b, r, seed=0, n=12):
    """A felled trunk: bark, a little crooked, pale sawn ends with their rings."""
    a, b = Vector(a), Vector(b)
    d = (b - a).normalized()
    u = d.orthogonal().normalized()
    w = d.cross(u)
    rnd = random.Random(seed)
    m = 5
    verts = []
    for i in range(m + 1):
        p = a.lerp(b, i / m) + (u * rnd.uniform(-1, 1) + w * rnd.uniform(-1, 1)) * r * (0.08 if 0 < i < m else 0)
        k = r * (1.0 - 0.14 * i / m)
        verts += [p + (u * math.cos(2 * math.pi * j / n) + w * math.sin(2 * math.pi * j / n)) * k * rnd.uniform(0.93, 1.07) for j in range(n)]
    P.raw(verts, [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j) for i in range(m) for j in range(n)], LOG, True)
    for ring, centre, out in ((verts[:n], a, -d), (verts[-n:], b, d)):
        P.raw(ring, [tuple(range(n))[::(1 if out == d else -1)]], END)
        for q in (0.35, 0.68):
            P.ring(centre + out * 0.002, out, r * q * 0.9, 0.006, LOG, n, 3)


def mill():
    P = Model("wood_mill", 22)
    r = P.r
    X, Y, H, R = 10.0, 5.5, 4.3, 6.2
    slope = math.atan2(R - H, Y)

    def rz_(y):
        return H + (R - H) * (1 - abs(y) / Y)
    # posts on stone pads, the plates, trusses every 4 m
    for x in (-X + 0.15, -6.0, -2.0, 2.0, 6.0, X - 0.15):
        for y in (-Y + 0.15, Y - 0.15):
            P.box((x, y, -0.2), (0.55, 0.55, 0.46), STONE, 0.04)
            P.box((x, y, H / 2 + 0.01), (0.24, 0.24, H - 0.02), TIMBER, 0.02)
            for s in (-1, 1):
                if abs(x + s * 0.8) < X:
                    P.cyl((x, y, H - 0.95), (x + s * 0.85, y, H - 0.14), 0.07, TIMBER, n=4, smooth=False)
        P.box((x, 0, H - 0.02), (0.18, 2 * Y - 0.1, 0.22), TIMBER, 0.015)
        P.box((x, 0, (H + R) / 2), (0.14, 0.14, R - H - 0.1), TIMBER, 0.01)
        for side in (-1, 1):
            d = V(0, side * math.cos(slope), -math.sin(slope))
            ln = (Y + 0.5) / math.cos(slope)
            P.box(V(x, 0, R - 0.05) + d * ln / 2, (0.14, ln, 0.18), TIMBER, 0.012, 1, rx(-side * math.degrees(slope)))
            P.cyl((x, 0, H + 0.1), (x, side * Y * 0.5, rz_(Y * 0.5) - 0.1), 0.055, TIMBER, n=4, smooth=False)
    for y in (-Y + 0.15, Y - 0.15):
        P.box((0, y, H + 0.1), (2 * X + 0.1, 0.2, 0.2), TIMBER, 0.015)
    P.box((0, 0, R - 0.02), (2 * X + 1.0, 0.12, 0.2), TIMBER, 0.012)
    # the roof: sheets, with the skylight's half fallen in
    for side in (-1, 1):
        d = V(0, side * math.cos(slope), -math.sin(slope))
        ln = (Y + 0.6) / math.cos(slope)
        rot = rx(-side * math.degrees(slope))
        for k in (0.22, 0.52, 0.8, 0.98):
            P.box(V(0, 0, R + 0.07) + d * ln * k, (2 * X + 0.9, 0.11, 0.07), TIMBER, 0.008, 1, rot)
        if side > 0:
            st.corrugated(P, (-X - 0.5, 0, R + 0.135), (1, 0, 0), d, 2 * X + 1.0, ln, SHEET, 0.3, 0.028)
        else:  # south slope: the long light in the middle
            st.corrugated(P, (-X - 0.5, 0, R + 0.135), (1, 0, 0), d, 6.5, ln, SHEET, 0.3, 0.028)
            st.corrugated(P, (4.0, 0, R + 0.135), (1, 0, 0), d, 6.5, ln, SHEET, 0.3, 0.028)
            for e0, e1 in ((0.0, 0.18), (0.82, 1.0)):
                st.corrugated(P, V(-4.0, 0, R + 0.135) + d * ln * e0, (1, 0, 0), d, 8.0, ln * (e1 - e0), SHEET, 0.3, 0.028)
            for i in range(9):  # glazing bars, the ones over the gap still carry bits of glass
                x = -4.0 + i
                if i not in (5, 6):
                    P.box(V(x, 0, R + 0.14) + d * ln * 0.5, (0.05, ln * 0.64, 0.05), RUST, 0.004, 1, rot)
                else:
                    P.tube([V(x, 0, R + 0.14) + d * ln * 0.18, V(x + 0.2, 0, R - 0.2) + d * ln * 0.4, V(x + 0.5, 0, R - 1.0) + d * ln * 0.55], 0.03, RUST, 5)
                if i < 4:
                    P.box(V(x + 0.5, 0, R + 0.14) + d * ln * 0.5, (0.96, ln * 0.62, 0.008), GLASS, 0, 1, rot)
    # what fell: a frame of the skylight and a sheet, on the floor
    P.box((0.6, -3.4, 0.55), (2.6, 0.08, 0.1), RUST, 0.006, 1, ry(18))
    P.box((0.9, -2.6, 0.4), (0.09, 1.9, 0.09), RUST, 0.006, 1, rx(-20))
    st.corrugated(P, (1.0, -4.2, 0.16), (1, 0.25, 0.08), (-0.25, 1, 0.05), 1.9, 1.5, SHEET, 0.3, 0.028)
    # boarding: the north side below, and the east gable
    x = -X + 0.3
    while x < X - 0.3:
        if not -2.2 < x < 2.2:
            h = 1.3 if r.random() > 0.12 else r.uniform(0.3, 0.9)
            P.box((x, Y - 0.02, h / 2 - 0.05), (0.21, 0.035, h + 0.1), BOARD, 0)
        x += 0.22
    y = -Y + 0.2
    while y < Y - 0.1:
        P.box((X, y, H / 2 + 0.6), (0.035, 0.225, H - 1.4), BOARD, 0)
        P.box((X - 0.012, y, (H + rz_(y)) / 2 + 0.02), (0.03, 0.215, rz_(y) - H), BOARD, 0)
        y += 0.22
    P.box((X - 0.05, 0, 1.3), (0.08, 2 * Y - 0.4, 0.16), TIMBER, 0.01)
    # the rails and the carriage with the log still on it
    for y in (0.35, 1.55):
        P.box((-0.8, y, 0.11), (15.0, 0.07, 0.1), STEEL, 0.01)
    for i in range(16):
        P.box((-8.0 + i, 0.95, 0.02), (0.2, 1.7, 0.1), TIMBER, 0.012)
    cx = -3.6
    P.box((cx, 0.95, 0.5), (4.2, 1.5, 0.18), IRON, 0.02)
    for x in (cx - 1.8, cx + 1.8):
        for y in (0.35, 1.55):
            P.cyl((x, y - 0.06, 0.31), (x, y + 0.06, 0.31), 0.16, RUST, n=16)
    for x in (cx - 1.5, cx, cx + 1.5):  # head blocks and dogs
        P.box((x, 0.95, 0.66), (0.22, 1.6, 0.14), GREEN, 0.015)
        P.box((x, 1.62, 1.0), (0.16, 0.14, 0.62), GREEN, 0.02)
        P.tube([(x, 1.57, 1.3), (x, 1.3, 1.38), (x, 1.24, 1.25)], 0.028, IRON)
    log_(P, (cx - 2.2, 1.12, 1.12), (cx + 2.0, 1.12, 1.12), 0.42, 3, 16)
    # the blade, 1.4 m, in the middle, on its arbor; belt to a wheel, a guard hung over it
    c = V(0.9, 0.2, 0.72)
    teeth = 44
    verts = []
    for s in (-0.012, 0.012):
        for i in range(teeth * 2):
            a = i * math.pi / teeth
            rr = 0.7 if i % 2 == 0 else 0.645
            verts.append(c + V(math.cos(a - (0.05 if i % 2 == 0 else 0)) * rr, s, math.sin(a - (0.05 if i % 2 == 0 else 0)) * rr))
    n = teeth * 2
    P.raw(verts, [tuple(range(n)), tuple(range(n, 2 * n))[::-1]] + [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)], STEEL)
    P.ring(c, (0, 1, 0), 0.42, 0.006, RUST, 40, 4)
    for s in (-1, 1):
        P.cyl(c + V(0, s * 0.012, 0), c + V(0, s * 0.05, 0), 0.16, IRON, n=20)
        P.bolts([(c.x + 0.1 * math.cos(i * 1.57), c.y + s * 0.05, c.z + 0.1 * math.sin(i * 1.57)) for i in range(4)], 0.02, 0.02 if s > 0 else -0.02, RUST)
    P.cyl(c + V(0, -1.6, 0), c + V(0, 0.08, 0), 0.055, STEEL, n=12)
    for y in (-0.35, -1.25):
        P.box((0.9, y, 0.34), (0.5, 0.22, 0.74), IRON, 0.03)
        P.box((0.9, y, 0.72), (0.24, 0.24, 0.16), GREEN, 0.03, 2)
    P.cyl((0.9, -1.55, 0.72), (0.9, -1.75, 0.72), 0.34, RUST, n=24)
    for dz in (0.34, -0.34):
        P.cable((0.9, -1.65, 0.72 + dz), (3.6, -1.65, 0.72 + dz * 1.4), 0.04, 0.03, RUB, 8, 4)
    P.cyl((3.6, -1.55, 0.72), (3.6, -1.75, 0.72), 0.48, RUST, n=24)
    P.box((3.6, -1.2, 0.4), (1.3, 0.75, 0.9), GREEN, 0.06, 2)
    P.cyl((3.6, -1.6, 0.72), (3.6, -1.3, 0.72), 0.08, STEEL, n=10)
    P.tube([(0.9 + math.cos(a) * 0.8, 0.2, 0.72 + math.sin(a) * 0.8) for a in (0.6, 1.0, 1.4, 1.8, 2.2, 2.5)], 0.05, RED, 8)
    P.tube([(1.0, 0.2, 1.52), (1.0, 0.2, 2.2), (1.0, -0.6, 2.4), (1.0, -0.6, H - 0.1)], 0.045, RED, 8)
    P.box((2.0, -0.55, 1.15), (0.34, 0.18, 0.46), CREAM, 0.02)  # the switch box, its lever down
    P.box((2.0, -0.55, 0.55), (0.08, 0.08, 0.9), IRON, 0.008)
    P.tube([(2.0, -0.45, 1.18), (2.0, -0.33, 1.05)], 0.018, RED, 8)
    # sawn planks in stacks with stickers, offcuts, sawdust, tools left lying
    for sx, sy, k in ((6.6, -3.0, 7), (-7.2, -3.4, 4)):
        for i in range(k):
            for j in range(5):
                if i == k - 1 and j > 2:
                    continue
                P.box((sx + r.uniform(-.05, .05), sy - 0.62 + j * 0.3, 0.16 + i * 0.13), (3.0, 0.27, 0.07), PALE, 0.004)
            for x in (-1.2, 0.0, 1.2):
                P.box((sx + x, sy, 0.085 + i * 0.13), (0.07, 1.55, 0.05), TIMBER, 0)
    for i, (x, y, s) in enumerate(((1.6, 1.0, 0.7), (-0.5, -0.4, 0.45), (7.8, 3.9, 0.9), (-8.4, 3.8, 0.6))):
        P.blob((x, y, -0.03), (s, s * 0.8, s * 0.32), SACK, i, 0.3, 2)
    for i in range(26):
        x, y = r.uniform(-9, 9), r.choice((r.uniform(2.3, 4.8), r.uniform(-4.8, -1.9)))
        P.box((x, y, 0.035 + i * 0.0045), (r.uniform(0.2, 0.9), r.uniform(0.07, 0.16), 0.045), r.choice((PALE, BOARD)), 0.004, 1, rz(r.uniform(0, 180)))
    P.cyl((5.0, 3.6, 0.0), (5.0, 3.6, 0.6), 0.34, LOG, n=12)                     # a block with the axe in it
    P.box((5.03, 3.6, 0.7), (0.19, 0.05, 0.12), IRON, 0.012, 1, ry(-20))
    P.tube([(5.08, 3.6, 0.73), (5.55, 3.62, 1.05)], 0.022, PALE, 8)
    P.box((-9.3, 1.6, 2.0), (0.04, 1.3, 0.7), CREAM, 0.008)
    P.text("MIND THE BLADE", (-9.27, 1.6, 2.12), 0.12, RED, -90)
    P.text("COUNT YOUR FINGERS", (-9.27, 1.6, 1.86), 0.085, BLUE, -90)
    # the chimney, 14 m, at the north-east corner, outside
    cx, cy = X + 0.95, Y - 0.6
    P.box((cx, cy, 0.3), (1.7, 1.7, 1.5), BRICK, 0.02)
    P.box((cx, cy, 1.1), (1.85, 1.85, 0.14), CONC, 0.02)
    lv = [(1.15, 0.68), (5.0, 0.6), (9.0, 0.52), (13.4, 0.44)]
    for (z0, r0), (z1, r1) in zip(lv, lv[1:]):
        v = [V(cx + sx * rr, cy + sy * rr, z) for z, rr in ((z0, r0), (z1, r1)) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        for i in range(4):
            P.raw([v[i], v[(i + 1) % 4], v[4 + (i + 1) % 4], v[4 + i]], [(0, 1, 2, 3)], BRICK)
        P.box((cx, cy, z1), (2 * r1 + 0.1, 2 * r1 + 0.1, 0.09), RUST, 0.006)
    for z, rr in ((13.55, 0.54), (13.75, 0.58), (14.0, 0.5)):
        for sx, sy, a, b in ((0, 1, 2 * rr, 0.16), (0, -1, 2 * rr, 0.16), (1, 0, 0.16, 2 * rr - 0.32), (-1, 0, 0.16, 2 * rr - 0.32)):
            P.box((cx + sx * (rr - 0.08), cy + sy * (rr - 0.08), z - 0.02), (a, b, 0.2), BRICK, 0.012)
    P.tube([(X - 0.2, cy, 1.6), (cx - 0.4, cy, 1.6), (cx - 0.4, cy, 2.6)], 0.16, RUST, 10)
    return P.build()


def deck():
    P = Model("wood_deck", 23)
    r = P.r
    # three sloping skids, low end to the north (+Y)
    def top(y):
        return 1.25 - (y + 3.0) / 6.0 * 0.85
    a = math.degrees(math.atan2(0.85, 6.0))
    for x in (-3.0, 0.0, 3.0):
        P.box((x, 0, top(0) - 0.11), (0.24, 6.1, 0.22), TIMBER, 0.02, 1, rx(-a))
        P.box((x, 0, top(0) + 0.008), (0.12, 6.0, 0.016), RUST, 0.004, 1, rx(-a))
        for y in (-2.8, 0.0, 2.8):
            P.box((x, y, (top(y) - 0.2 - 0.4) / 2), (0.24, 0.24, top(y) - 0.2 + 0.4), TIMBER, 0.02)
        P.cyl((x, -2.8, 0.05), (x, 0.0, top(0) - 0.25), 0.05, TIMBER, n=4, smooth=False)
        P.box((x, 2.92, top(2.92) + 0.16), (0.2, 0.18, 0.34), IRON, 0.02)       # the stops
    for y in (-2.8, 2.8):
        P.cyl((-3.0, y, 0.12), (3.0, y, 0.12), 0.07, TIMBER, n=8)
    # twelve logs: seven on the skids, five on them
    rad = [r.uniform(0.34, 0.4) for _ in range(12)]
    y = 2.83
    spots = []
    for i in range(7):
        y -= rad[i]
        spots.append((y, top(y) + rad[i], rad[i]))
        y -= rad[i] + 0.015
    for i in range(5):
        (y0, z0, r0), (y1, z1, r1) = spots[i], spots[i + 1]
        spots.append(((y0 + y1) / 2, (z0 + z1) / 2 + 0.6, rad[7 + i] - 0.02))
    for i, (y, z, rr) in enumerate(spots):
        x = r.uniform(-0.25, 0.25)
        log_(P, (x - 3.9, y, z), (x + 3.9, y, z), rr, 40 + i, 11)
    for x in (-3.0, 3.0):  # the chock and its rope pin
        P.box((x + 0.3, 2.99, top(2.99) + 0.2), (0.32, 0.2, 0.36), PALE, 0.03, 1, rx(-24))
        P.ring((x + 0.3, 3.12, top(3) + 0.22), (0, 1, 0), 0.07, 0.014, IRON, 12, 5)
    P.cable((-2.7, 3.12, top(3) + 0.22), (3.3, 3.12, top(3) + 0.22), 0.3, 0.018, SACK, 12, 5)
    P.box((0.3, 3.25, 0.95), (0.42, 0.02, 0.3), CREAM, 0.006)
    P.text("CHOCK\nSTAYS IN", (0.3, 3.264, 0.95), 0.085, RED)
    return P.build()


def flume():
    P = Model("wood_flume", 24)
    r = P.r
    L = 24.0

    def h(x):
        return 2.9 - (x + 12) / L * 0.9
    a = math.degrees(math.atan2(0.9, L))
    for k in range(6):  # trough in 4 m lengths, the fifth sagged and split
        x0, x1 = -12 + 4 * k, -8 + 4 * k
        xm = (x0 + x1) / 2
        drop, roll = (0.28, 16) if k == 4 else (0.0, r.uniform(-1.2, 1.2))
        R = ry(a + (3 if k == 4 else 0)) @ rx(roll)
        c = V(xm, 0, h(xm) - drop)
        P.box(c + R @ V(0, 0, 0), (4.0, 0.72, 0.05), BOARD, 0.006, 1, R)
        for s in (-1, 1):
            for j, z in enumerate((0.14, 0.34)):
                P.box(c + R @ V(0, s * 0.385, z), (3.98, 0.05, 0.19), BOARD, 0.006, 1, R)
            for x in (-1.5, 0.0, 1.5):
                P.box(c + R @ V(x, s * 0.43, 0.2), (0.07, 0.045, 0.52), TIMBER, 0.006, 1, R)
        for x in (-1.5, 0.0, 1.5):
            P.box(c + R @ V(x, 0, -0.06), (0.09, 0.98, 0.07), TIMBER, 0.006, 1, R)
        P.box(c + R @ V(0, 0, 0.032), (3.9, 0.4, 0.014), MOSS, 0.004, 1, R)
        for s in (-1, 1):
            P.box((xm, s * 0.3, h(xm) - 0.19), (4.05, 0.11, 0.16), TIMBER, 0.012, 1, ry(a))
    for k in range(7):  # trestles
        x = -11.85 + k * 3.95
        z = h(x) - 0.3
        for s in (-1, 1):
            P.box((x, s * 0.75, -0.18), (0.4, 0.4, 0.36), STONE, 0.04)
            P.cyl((x, s * 0.78, -0.05), (x, s * 0.32, z), 0.09, LOG, n=8)
        P.box((x, 0, z), (0.16, 1.05, 0.16), TIMBER, 0.015)
        P.cyl((x + 0.08, -0.7, 0.3), (x + 0.08, 0.42, z - 0.25), 0.04, TIMBER, n=4, smooth=False)
        P.cyl((x - 0.08, 0.7, 0.3), (x - 0.08, -0.42, z - 0.25), 0.04, TIMBER, n=4, smooth=False)
    for i in range(30):
        x = r.uniform(-12, 12)
        P.blob((x, r.choice((-1, 1)) * 0.41, h(x) + r.uniform(0.0, 0.35)), (r.uniform(0.1, 0.25), 0.03, r.uniform(0.04, 0.12)), MOSS, i, 0.6, 1)
    log_(P, (6.6, 0.05, h(8) - 0.02), (9.0, -0.1, h(8) - 0.38), 0.17, 8, 9)  # one stuck where it broke
    return P.build()


# ---- the nursery: glasshouses, the potting shed, soil ----------------------------------------------------------------------------------
GW, GL, GE, GR = 3.5, 8.0, 2.3, 3.5


def gh_roof(x):
    return GE + (GR - GE) * (1 - abs(x) / GW)


def gh_panes():
    """Every pane of one glasshouse as 4 corners; the frame is laid on the same lines."""
    out = []
    n = 14
    ys = [-GL + 2 * GL * i / n for i in range(n + 1)]
    for y0, y1 in zip(ys, ys[1:]):
        for s in (-1, 1):
            out.append([(s * GW, y0, 0.62), (s * GW, y1, 0.62), (s * GW, y1, 1.46), (s * GW, y0, 1.46)])
            out.append([(s * GW, y0, 1.46), (s * GW, y1, 1.46), (s * GW, y1, GE), (s * GW, y0, GE)])
            for a, b in ((0.0, 0.5), (0.5, 1.0)):
                out.append([(s * GW * (1 - a), y0, gh_roof(GW * (1 - a))), (s * GW * (1 - a), y1, gh_roof(GW * (1 - a))),
                            (s * GW * (1 - b), y1, gh_roof(GW * (1 - b))), (s * GW * (1 - b), y0, gh_roof(GW * (1 - b)))])
    xs = [-GW + 2 * GW * i / 8 for i in range(9)]
    for x0, x1 in zip(xs, xs[1:]):
        for y in (-GL, GL):
            door = y > 0 and abs((x0 + x1) / 2) < 0.9
            z0 = 2.15 if door else 0.62
            out.append([(x0, y, z0), (x1, y, z0), (x1, y, min(gh_roof(x1), 2.25)), (x0, y, min(gh_roof(x0), 2.25))])
            out.append([(x0, y, 2.25), (x1, y, 2.25), (x1, y, gh_roof(x1)), (x0, y, gh_roof(x0))])
    return [q for q in out if max(p[2] for p in q) - min(p[2] for p in q) > 0.05]


def glasshouse():
    P = Model("wood_glasshouse", 25)
    r = P.r
    n = 14

    def bar(a, b, t=0.045, mat=WHITE):
        a, b = V(*a), V(*b)
        d = b - a
        P.box((a + b) / 2, (t, t, d.length), mat, 0, 1, d.to_track_quat("Z", "Y").to_matrix())
    # low brick wall all round, the door in the north end
    for s in (-1, 1):
        P.box((s * GW, 0, 0.11), (0.2, 2 * GL + 0.2, 0.96), BRICK, 0.012)
        P.box((s * GW, 0, 0.605), (0.26, 2 * GL + 0.26, 0.05), CONC, 0.008)
        P.box((s * (GW + 0.9) / 2, GL, 0.11), (GW - 0.98, 0.19, 0.96), BRICK, 0.012)
        P.box((s * (GW + 0.9) / 2, GL, 0.605), (GW - 0.96, 0.25, 0.05), CONC, 0.008)
    P.box((0, -GL, 0.11), (2 * GW - 0.2, 0.19, 0.96), BRICK, 0.012)
    P.box((0, -GL, 0.605), (2 * GW - 0.22, 0.25, 0.05), CONC, 0.008)
    for i in range(n + 1):
        y = -GL + 2 * GL * i / n
        for s in (-1, 1):
            bar((s * GW, y, 0.62), (s * GW, y, GE))
            bar((s * GW, y, GE), (0, y, GR), 0.045, WHITE if (i * 7 + s) % 5 else RUST)
        if i % 3 == 0:
            bar((-GW, y, GE), (GW, y, GE), 0.035, RUST)
    for s in (-1, 1):
        for z in (1.46, GE):
            bar((s * GW, -GL, z), (s * GW, GL, z), 0.055)
        bar((s * GW / 2, -GL, gh_roof(GW / 2)), (s * GW / 2, GL, gh_roof(GW / 2)), 0.04)
    bar((0, -GL, GR), (0, GL, GR), 0.09)
    for y in (-GL, GL):
        for i in range(9):
            x = -GW + 2 * GW * i / 8
            if y > 0 and abs(x) < 0.8:
                bar((x, y, 2.25), (x, y, gh_roof(x)))
            else:
                bar((x, y, 0.62), (x, y, gh_roof(x)))
        for s in (-1, 1):
            bar((s * GW, y, GE - 0.05), (s * 0.9 if y > 0 else 0, y, GE - 0.05))
    for x in (-0.9, 0.9):
        bar((x, GL, -0.05), (x, GL, 2.2), 0.08)
    bar((-0.9, GL, 2.18), (0.9, GL, 2.18), 0.08)
    # its door, left open inward
    hinge, d = V(0.86, GL - 0.02, 0), V(-math.cos(math.radians(100)), -math.sin(math.radians(100)), 0)
    d.x = abs(d.x)
    for u in (0.0, 1.65):
        bar(tuple(hinge + d * u + V(0, 0, 0.05)), tuple(hinge + d * u + V(0, 0, 2.1)), 0.07)
    for z in (0.08, 0.9, 2.08):
        bar(tuple(hinge + V(0, 0, z)), tuple(hinge + d * 1.65 + V(0, 0, z)), 0.07)
    P.quad([hinge + V(0, 0, 0.1), hinge + d * 1.63 + V(0, 0, 0.1), hinge + d * 1.63 + V(0, 0, 0.87), hinge + V(0, 0, 0.87)], WHITE, 0.012)
    # brick path, staging with pots along both sides, a heating pipe
    for i in range(52):
        for j in range(3):
            P.box((-0.42 + j * 0.42 + (i % 2) * 0.05, -GL + 0.3 + i * 0.3, 0.0), (0.4, 0.28, 0.04), BRICK, 0)
    for s in (-1, 1):
        for y0, y1 in ((-7.6, -2.8), (-2.3, 2.3), (2.8, 6.0 if s > 0 else 7.6)):
            for k in (-0.34, -0.11, 0.11, 0.34):
                P.box((s * 2.55 + k, (y0 + y1) / 2, 0.82), (0.2, y1 - y0, 0.035), BOARD, 0)
            for y in (y0 + 0.15, (y0 + y1) / 2, y1 - 0.15):
                for dx in (-0.38, 0.38):
                    P.box((s * 2.55 + dx, y, 0.4), (0.07, 0.07, 0.82), RUST, 0)
                P.box((s * 2.55, y, 0.77), (0.86, 0.06, 0.06), RUST, 0)
            y = y0 + 0.25
            while y < y1 - 0.2:
                x, rr = s * 2.55 + r.uniform(-0.25, 0.25), r.uniform(0.07, 0.13)
                if r.random() < 0.82:
                    P.cyl((x, y, 0.84), (x, y, 0.84 + rr * 1.8), rr * 0.68, BRICK, r2=rr, n=8, caps=False)
                    P.cyl((x, y, 0.84 + rr * 1.55), (x, y, 0.84 + rr * 1.6), rr * 0.93, SOIL, n=8)
                    if r.random() < 0.45:  # what nobody watered, and what came up by itself
                        for t in range(r.randrange(3, 7)):
                            a = r.uniform(0, 6.3)
                            h = r.uniform(0.12, 0.5)
                            b = V(x, y, 0.84 + rr * 1.6)
                            tip = b + V(math.cos(a) * h * 0.5, math.sin(a) * h * 0.5, h)
                            side = V(-math.sin(a), math.cos(a), 0) * 0.035
                            P.raw([b, b.lerp(tip, 0.55) + side, tip, b.lerp(tip, 0.55) - side], [(0, 1, 2, 3), (3, 2, 1, 0)], LEAF if t % 3 else SACK)
                else:  # a pot fallen over
                    P.cyl((x, y, 0.84 + rr), (x + rr * 1.8, y, 0.84 + rr * 0.7), rr, BRICK, r2=rr * 0.68, n=8, caps=False)
                y += r.uniform(0.24, 0.5)
        P.cyl((s * 3.25, -GL + 0.3, 0.3), (s * 3.25, GL - 0.3, 0.3), 0.055, RUST, n=8)
    P.cyl((1.9, 7.0, -0.05), (1.9, 7.0, 0.85), 0.36, GREEN, n=16, caps=False)   # water butt and can
    P.cyl((1.9, 7.0, 0.68), (1.9, 7.0, 0.69), 0.34, WATER, n=16)
    for z in (0.15, 0.65):
        P.ring((1.9, 7.0, z), (0, 0, 1), 0.365, 0.014, RUST, 20, 4)
    P.cyl((-1.3, 4.4, 0.02), (-1.3, 4.4, 0.3), 0.14, BLUE, n=12)
    P.tube([(-1.18, 4.4, 0.08), (-0.9, 4.4, 0.34)], 0.022, BLUE)
    P.tube([(-1.42, 4.4, 0.28), (-1.4, 4.4, 0.44), (-1.2, 4.4, 0.42), (-1.2, 4.4, 0.3)], 0.012, IRON, 5)
    for i in range(14):
        P.blob((r.choice((-1, 1)) * r.uniform(2.6, 3.3), r.uniform(-7.5, 7.5), 0.02), (r.uniform(0.2, 0.5), r.uniform(0.2, 0.5), r.uniform(0.06, 0.2)), MOSS, i, 0.7, 1)
    return P.build()


def glasshouse_panes():
    P = Model("wood_glasshouse_panes", 26)
    r = P.r
    for q in gh_panes():
        k = r.random()
        if k < 0.17:
            continue
        q = [V(*p) for p in q]
        if k < 0.27:  # broken: a jagged corner of it left
            q = [q[0], q[1], q[1].lerp(q[2], r.uniform(0.15, 0.7)), q[0].lerp(q[2], r.uniform(0.2, 0.45)), q[0].lerp(q[3], r.uniform(0.3, 0.8))]
        P.raw(q, [tuple(range(len(q)))], PANE)
    return P.build()


def sack(P, c, s, seed, mat=SACK, open_top=False):
    """A filled sack: square in the belly, slumped, pinched flat at a sewn top or rolled open."""
    rnd = random.Random(seed)
    c = V(*c)
    w, d, h = s[0], s[1], s[2] * 2.0
    n = 20
    turn = rz(rnd.uniform(-25, 25))
    lean = V(rnd.uniform(-0.04, 0.04), rnd.uniform(-0.04, 0.04), 0)
    shape = [(0.0, 0.82, 0.82), (0.06, 1.02, 1.04), (0.28, 1.08, 1.12), (0.55, 0.98, 0.98), (0.78, 0.9, 0.82)]
    shape += [(0.88, 0.84, 0.74)] if open_top else [(0.9, 0.9, 0.45), (1.0, 0.98, 0.07)]
    verts = []
    for z, kx, ky in shape:
        for i in range(n):
            t = 2 * math.pi * i / n
            x, y = (math.copysign(abs(f) ** 0.6, f) for f in (math.cos(t), math.sin(t)))
            k = 1.0 + 0.07 * noise.noise(V(math.cos(t) * 2, math.sin(t) * 2, z * 3 + seed))
            verts.append(c + turn @ V(x * w * kx * k, y * d * ky * k, z * h * (1 + 0.03 * math.sin(3 * t + seed))) + lean * z)
    m = len(shape)
    P.raw(verts, [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for j in range(m - 1) for i in range(n)] + [tuple(range(n))[::-1]], mat, True)
    last = verts[-n:]
    if open_top:  # the mouth rolled down, dark soil in it
        P.tube(last, 0.028, mat, 6, True)
        top = c + V(0, 0, 0.84 * h) + lean
        P.raw([top + (v - top) * 0.97 - V(0, 0, 0.02) for v in last] + [top + V(0.02, -0.01, 0.06)], [(i, (i + 1) % n, n) for i in range(n)], SOIL)
    else:
        P.raw(last, [tuple(range(n))], mat)
        P.tube([last[i] + V(0, 0, 0.006) for i in (5, 0, 15)], 0.007, TIMBER, 4)


def potting():
    P = Model("wood_potting", 27)
    r = P.r
    X, Y = 4.5, 3.0

    zf, zb = 2.9, 2.35  # open to the south (-Y), the roof falls to the back
    for x in (-X + 0.1, -1.5, 1.5, X - 0.1):
        P.box((x, -Y + 0.1, zf / 2 - 0.2), (0.16, 0.16, zf + 0.34), TIMBER, 0.015)
        P.box((x, Y - 0.1, zb / 2 - 0.2), (0.16, 0.16, zb + 0.34), TIMBER, 0.015)
        d = V(0, 2 * Y + 0.7, zb - zf - 0.06)
        P.box((x, 0, (zf + zb) / 2 + 0.05), (0.1, d.length, 0.13), TIMBER, 0.01, 1, rx(math.degrees(math.atan2(d.z, d.y))))
    P.box((0, -Y + 0.1, zf - 0.02), (2 * X, 0.14, 0.16), TIMBER, 0.012)
    d = V(0, 1, (zb - zf) / (2 * Y - 0.2)).normalized()
    st.corrugated(P, V(-X - 0.25, 0, (zf + zb) / 2 + 0.135) - d * 3.4, (1, 0, 0), d, 2 * X + 0.5, 6.85, SHEET, 0.26, 0.024)
    x = -X + 0.1
    while x < X - 0.05:  # back and side walls
        P.box((x, Y, zb / 2 - 0.08 + r.uniform(-0.02, 0.02)), (0.205, 0.035, zb + 0.14), BOARD, 0)
        x += 0.21
    for s in (-1, 1):
        y = -Y + 0.9
        while y < Y - 0.05:
            h = zf + (zb - zf) * (y + Y) / (2 * Y)
            P.box((s * X, y, h / 2 - 0.08), (0.035, 0.205, h + 0.1), BOARD, 0)
            y += 0.21
    for i in range(int(2 * Y / 0.3)):
        P.box((0, -Y + 0.15 + i * 0.3, 0.0), (2 * X - 0.15, 0.285, 0.05), FLOOR, 0.004)
    # the long potting table under the back wall, soil and pots on it, seed trays
    for k in range(3):
        P.box((-1.0, Y - 0.22 - k * 0.24, 0.9), (5.0, 0.23, 0.05), PALE, 0.006)
    for x in (-3.4, -1.0, 1.4):
        for y in (Y - 0.15, Y - 0.75):
            P.box((x, y, 0.44), (0.09, 0.09, 0.88), TIMBER, 0.01)
    P.blob((-2.4, Y - 0.45, 0.91), (0.55, 0.3, 0.14), SOIL, 3, 0.35, 3)
    for i in range(5):
        x = -1.3 + i * 0.5
        P.box((x, Y - 0.45, 0.955), (0.42, 0.56, 0.05), r.choice((BOARD, RUST)), 0.006)
        P.box((x, Y - 0.45, 0.985), (0.36, 0.5, 0.016), SOIL, 0)
        for a in range(3):
            for b in range(4):
                if r.random() < 0.4:
                    P.cyl((x - 0.1 + a * 0.1, Y - 0.63 + b * 0.12, 0.99), (x - 0.1 + a * 0.1 + r.uniform(-.03, .03), Y - 0.63 + b * 0.12, 1.03 + r.random() * 0.05), 0.004, SACK, r2=0.012, n=4)
    for i in range(6):
        P.cyl((1.3, Y - 0.35, 0.93 + i * 0.05), (1.3, Y - 0.35, 1.08 + i * 0.05), 0.07, BRICK, r2=0.1, n=10, caps=False)
    P.box((-0.2, Y - 0.72, 0.945), (0.26, 0.1, 0.02), STEEL, 0.004, 1, rz(25))     # a trowel
    P.tube([(-0.32, Y - 0.78, 0.95), (-0.5, Y - 0.86, 0.955)], 0.02, TIMBER, 8)
    # two shelves over it: jars of seed with paper labels
    for z in (1.45, 1.85):
        P.box((-1.0, Y - 0.17, z), (5.0, 0.28, 0.035), PALE, 0.005)
        x = -3.35
        while x < 1.3:
            h = r.uniform(0.12, 0.22)
            if r.random() < 0.7:
                P.cyl((x, Y - 0.18, z + 0.018), (x, Y - 0.18, z + 0.018 + h), 0.06, GLASS, n=8)
                P.cyl((x, Y - 0.18, z + 0.018 + h), (x, Y - 0.18, z + 0.04 + h), 0.05, RUST, n=8)
                P.box((x, Y - 0.243, z + 0.018 + h * 0.5), (0.07, 0.004, 0.05), PAPER, 0)
            else:
                P.box((x, Y - 0.18, z + 0.09), (0.14, 0.2, 0.14), r.choice((CREAM, GREEN, BLUE)), 0.008)
            x += r.uniform(0.2, 0.4)
    # sacks in the corner, tools on the east wall, a barrow
    for i, (x, y, s) in enumerate(((3.6, 2.3, 0.34), (2.9, 2.5, 0.3), (3.8, 1.5, 0.28), (3.0, 1.8, 0.26))):
        sack(P, (x, y, 0.0), (s, s * 0.82, s * 1.15), 50 + i)
    P.blob((2.3, 2.0, 0.09), (0.42, 0.28, 0.1), SACK, 9, 0.2, 2)
    for i, y in enumerate((-1.3, -0.75, -0.2)):
        x = X - 0.06
        P.tube([(x, y, 0.45), (x, y, 1.85)], 0.022, PALE, 8)
        if i == 0:
            P.box((x, y, 0.32), (0.02, 0.2, 0.28), RUST, 0.006)
        elif i == 1:
            P.box((x, y, 0.45), (0.03, 0.36, 0.05), IRON, 0.006)
            for k in range(7):
                P.cyl((x, y - 0.165 + k * 0.055, 0.45), (x - 0.06, y - 0.165 + k * 0.055, 0.34), 0.008, IRON, n=5)
        else:
            P.ring((x, y, 0.34), (1, 0, 0), 0.11, 0.014, RUST, 14, 5)
    b = V(-3.5, -1.2, 0)
    P.quad([b + V(-0.3, -0.45, 0.62), b + V(0.3, -0.45, 0.62), b + V(0.22, -0.3, 0.34), b + V(-0.22, -0.3, 0.34)], GREEN, 0.018)
    P.quad([b + V(-0.22, -0.3, 0.34), b + V(0.22, -0.3, 0.34), b + V(0.22, 0.25, 0.34), b + V(-0.22, 0.25, 0.34)], GREEN, 0.018)
    P.quad([b + V(-0.22, 0.25, 0.34), b + V(0.22, 0.25, 0.34), b + V(0.3, 0.4, 0.62), b + V(-0.3, 0.4, 0.62)], GREEN, 0.018)
    for s in (-1, 1):
        P.quad([b + V(s * 0.3, -0.45, 0.62), b + V(s * 0.22, -0.3, 0.34), b + V(s * 0.22, 0.25, 0.34), b + V(s * 0.3, 0.4, 0.62)], GREEN, 0.018)
        P.tube([b + V(s * 0.24, -0.62, 0.2), b + V(s * 0.2, -0.2, 0.3), b + V(s * 0.2, 0.75, 0.62)], 0.018, IRON, 6)
        P.tube([b + V(s * 0.2, 0.2, 0.42), b + V(s * 0.24, 0.3, 0.0)], 0.018, IRON, 6)
    P.ring(b + V(0, -0.6, 0.19), (1, 0, 0), 0.15, 0.04, RUB, 20, 8)
    P.box((0.2, Y - 0.04, 2.12), (1.5, 0.02, 0.26), CREAM, 0.006)
    P.text("SOW THIN  -  WATER EARLY", (0.2, Y - 0.052, 2.12), 0.09, GREEN, 180)
    return P.build()


def soil():
    P = Model("wood_soil", 28)
    sack(P, (0, 0, -0.02), (0.27, 0.23, 0.3), 60, SACK, True)
    for i in range(7):
        P.blob((P.r.uniform(-0.3, 0.4), P.r.uniform(0.15, 0.4), 0.01), (0.07, 0.06, 0.035), SOIL, i, 0.5, 1)
    P.box((0, 0.225, 0.3), (0.2, 0.012, 0.13), PAPER, 0.004)
    P.text("SOIL", (0, 0.234, 0.3), 0.065, TIMBER)
    return P.build()


# ---- the mast, the boot, the high seat -----------------------------------------------------------------------------------------------
def mast():
    P = Model("wood_mast", 29)
    H = 34.0

    def half(z):
        return 1.1 - 0.82 * z / H
    corners = ((-1, -1), (1, -1), (1, 1), (-1, 1))

    def pt(i, z):
        sx, sy = corners[i]
        return V(sx * half(z), sy * half(z), z)
    for sx, sy in corners:
        P.box((sx * 1.1, sy * 1.1, -0.15), (0.6, 0.6, 0.6), CONC, 0.04)
    z, zs = 0.0, [0.1]
    while zs[-1] < H - 1.0:
        zs.append(min(H, zs[-1] + max(0.95, 2.3 - 1.35 * zs[-1] / H)))
    zs[-1] = H
    for i in range(4):
        P.cyl(pt(i, 0.05), pt(i, H), 0.055, IRON, r2=0.04, n=8)
    for k, (z0, z1) in enumerate(zip(zs, zs[1:])):
        mat = IRON if int(z0 / 5) % 2 else RUST
        for i in range(4):
            j = (i + 1) % 4
            P.cyl(pt(i, z1), pt(j, z1), 0.022, mat, n=4, caps=False, smooth=False)
            a, b = (i, j) if k % 2 else (j, i)
            P.cyl(pt(a, z0), pt(b, z1), 0.018, mat, n=4, caps=False, smooth=False)
    # the ladder up the south face
    for s in (-0.22, 0.22):
        P.cyl((s, -half(0) - 0.06, 0.4), (s, -half(H) - 0.06, H), 0.022, STEEL, n=6)
    z = 0.6
    while z < H - 0.2:
        P.cyl((-0.22, -half(z) - 0.06, z), (0.22, -half(z) - 0.06, z), 0.012, STEEL, n=5, caps=False)
        z += 0.32
    for z in (4.0, 12.0, 20.0, 28.0):
        P.cyl((0, -half(z) - 0.06, z), (0, -half(z), z), 0.02, IRON, n=6)
    # a platform and what it carries
    for z in (26.0, H):
        h = half(z) + 0.45
        P.box((0, 0, z), (2 * h, 2 * h, 0.05), PLATE, 0.008)
        for i in range(4):
            a, b = V(corners[i][0] * h, corners[i][1] * h, z), V(corners[(i + 1) % 4][0] * h, corners[(i + 1) % 4][1] * h, z)
            P.cyl(a, a + V(0, 0, 0.9), 0.022, IRON, n=6)
            P.cyl(a + V(0, 0, 0.9), b + V(0, 0, 0.9), 0.022, IRON, n=6)
    for i, a in enumerate((0.4, 2.3, 4.2)):
        d = V(math.cos(a), math.sin(a), 0)
        c = d * 0.85 + V(0, 0, 27.0 + i * 0.3)
        P.cyl(c - d * 0.12, c + d * 0.06, 0.12, CREAM, r2=0.5, n=20)
        P.cyl(c + d * 0.06, c + d * 0.07, 0.5, CREAM, n=20)
        P.cyl(d * 0.3 + V(0, 0, c.z), c, 0.035, IRON, n=6)
    for i in range(3):
        a = i * 2.1 + 0.6
        P.box((math.cos(a) * 0.62, math.sin(a) * 0.62, 32.3), (0.09, 0.2, 1.5), CREAM, 0.03, 1, rz(math.degrees(a)))
        P.cyl((math.cos(a) * 0.3, math.sin(a) * 0.3, 32.3), (math.cos(a) * 0.6, math.sin(a) * 0.6, 32.3), 0.025, IRON, n=6)
    P.cyl((0, 0, H), (0, 0, H + 0.45), 0.09, IRON, n=10)
    P.blob((0, 0, H + 0.6), (0.17, 0.17, 0.21), RED_LAMP, 0, 0, 2)
    P.cyl((0, 0, H + 0.8), (0, 0, H + 0.86), 0.12, IRON, n=10)
    P.cyl((0.25, 0.25, H), (0.25, 0.25, H + 2.4), 0.012, STEEL, n=5)
    # the box at its foot, on the south side, and the fat plug
    P.box((0.0, -2.1, 0.75), (0.8, 0.42, 1.0), GREEN, 0.04, 2)
    P.box((0.0, -2.1, 0.1), (0.9, 0.55, 0.36), CONC, 0.02)
    P.quad([(-0.46, -2.4, 1.27), (0.46, -2.4, 1.27), (0.46, -1.86, 1.34), (-0.46, -1.86, 1.34)], RUST, 0.014)
    P.cyl((0.14, -2.31, 0.85), (0.14, -2.37, 0.85), 0.12, IRON, n=16)
    P.cyl((0.14, -2.37, 0.85), (0.14, -2.5, 0.85), 0.085, RED, n=14)
    P.tube([(0.14, -2.5, 0.85), (0.14, -2.66, 0.8), (0.25, -2.7, 0.3), (0.5, -2.55, 0.04), (1.2, -2.0, 0.03), (1.4, -0.8, 0.03), (0.95, -0.9, 0.4), (0.9, -0.9, 3.0)], 0.04, RUB, 8)
    for i in range(3):
        P.cyl((-0.25 + i * 0.1, -2.31, 1.08), (-0.25 + i * 0.1, -2.33, 1.08), 0.028, AMBER if i == 1 else IRON, n=10)
    P.box((-0.16, -2.313, 0.68), (0.36, 0.008, 0.22), CREAM, 0.004)
    P.text("MAST 7\nDO NOT UNPLUG", (-0.16, -2.32, 0.68), 0.045, RED, 180)
    return P.build()


def boot():
    P = Model("wood_boot", 30)
    P.tube([(0, 0, -0.45), (0.02, 0.01, 0.6), (-0.03, 0.0, 1.4), (0.01, -0.02, 2.05), (-0.02, 0, 2.3)], 0.07, LOG, 9)
    P.tube([(0, 0, 1.75), (0.2, 0, 1.92), (0.46, 0.02, 1.98), (0.66, 0.02, 2.14)], 0.032, LOG, 7)
    P.tube([(0.32, 0.0, 1.96), (0.4, 0.05, 2.16)], 0.014, LOG, 5)
    P.tube([(-0.02, 0, 1.2), (-0.24, -0.06, 1.33)], 0.022, LOG, 6)
    c = V(0.46, 0.02, 1.98)
    P.ring(c, (1, 0, 0), 0.04, 0.006, SACK, 12, 4)
    top = V(0.47, 0.02, 1.68)
    P.tube([c + V(0, 0.035, 0), c.lerp(top, 0.5) + V(0, 0.03, 0), top + V(0.0, 0.085, 0)], 0.006, SACK, 4)
    P.tube([c - V(0, 0.035, 0), c.lerp(top, 0.5) - V(0, 0.02, 0), top + V(0.0, -0.085, 0)], 0.006, SACK, 4)

    def loop(z, dx, w, d):
        return [V(0.47 + dx + math.cos(t) * w, 0.02 + math.sin(t) * d, z) for t in (2 * math.pi * j / 16 for j in range(16))]
    lv = [loop(1.69, 0, 0.09, 0.085), loop(1.55, 0.0, 0.078, 0.07), loop(1.41, 0.01, 0.068, 0.062), loop(1.34, 0.05, 0.11, 0.066), loop(1.29, 0.075, 0.135, 0.07), loop(1.27, 0.075, 0.128, 0.064)]
    verts = [v for l in lv for v in l]
    P.raw(verts, [(j * 16 + i, (j + 1) * 16 + i, (j + 1) * 16 + (i + 1) % 16, j * 16 + (i + 1) % 16) for j in range(5) for i in range(16)] + [tuple(range(80, 96))[::-1]], GREEN, True)
    P.ring((0.47, 0.02, 1.69), (0, 0, 1), 0.088, 0.012, RUB, 18, 5)
    P.box((0.545, 0.02, 1.258), (0.26, 0.145, 0.028), RUB, 0.012, 2)
    for i in range(9):
        P.blob((P.r.uniform(-0.25, 0.25), P.r.uniform(-0.25, 0.25), 0.0), (0.12, 0.11, 0.05), MOSS if i % 2 else STONE, i, 0.5, 1)
    return P.build()


def lookout():
    P = Model("wood_lookout", 31)
    r = P.r
    for sx in (-1, 1):
        for sy in (-1, 1):
            P.cyl((sx * 1.25, sy * 1.25, -0.45), (sx * 0.85, sy * 0.85, 3.4), 0.1, LOG, n=9)
            P.cyl((sx * 0.85, sy * 0.85, 3.4), (sx * 0.85, sy * 0.85, 4.6), 0.07, LOG, n=8)
    for i, (a, b) in enumerate((((-1, -1), (1, -1)), ((1, -1), (1, 1)), ((1, 1), (-1, 1)), ((-1, 1), (-1, -1)))):
        def at(q, z):
            k = 1.25 - 0.4 * (z + 0.45) / 3.85
            return V(q[0] * k, q[1] * k, z)
        P.cyl(at(a, 0.4), at(b, 2.1), 0.05, LOG, n=6)
        if i % 2:
            P.cyl(at(b, 0.4), at(a, 2.1), 0.05, LOG, n=6)
        P.cyl(at(a, 2.25), at(b, 2.25), 0.055, LOG, n=6)
    for i in range(10):
        P.box((0, -0.99 + i * 0.22, 3.38), (2.06, 0.21, 0.05), BOARD, 0.004)
    for s in (-1, 1):
        x = s * 0.95
        for i in range(10):
            P.box((x, -0.86 + i * 0.19, 3.83 + r.uniform(-0.02, 0.02)), (0.035, 0.18, 0.84), BOARD, 0)
    for i in range(10):
        P.box((-0.86 + i * 0.19, 0.95, 3.83 + r.uniform(-0.02, 0.02)), (0.18, 0.035, 0.84), BOARD, 0)
    for i in range(3):
        P.box((-0.66 + i * 0.2 if i < 2 else 0.66, -0.95, 3.83), (0.18, 0.035, 0.84), BOARD, 0)
    P.box((0, 0.5, 3.82), (1.6, 0.34, 0.05), PALE, 0.008)
    for x in (-0.7, 0.7):
        P.box((x, 0.5, 3.6), (0.07, 0.3, 0.4), TIMBER, 0.006)
    d = V(0, 1, -0.2).normalized()
    st.corrugated(P, V(-1.2, -1.2, 4.78), (1, 0, 0), d, 2.4, 2.45, SHEET, 0.22, 0.022)
    for y in (-0.85, 0.85):
        P.box((0, y, 4.55 - (y + 0.85) * 0.2), (2.1, 0.08, 0.08), TIMBER, 0.008)
    # the ladder: its lower rungs gone
    for s in (-0.28, 0.28):
        P.cyl((s, -1.75, -0.2), (s, -1.02, 3.5), 0.042, PALE, n=7)
    for i in range(10):
        z = 0.35 + i * 0.32
        y = -1.75 + 0.73 * (z + 0.2) / 3.7
        if i in (0, 1, 3):
            if i == 1:
                P.cyl((-0.28, y, z), (-0.06, y, z - 0.09), 0.026, PALE, n=6)
            continue
        P.cyl((-0.31, y, z), (0.31, y, z), 0.026, PALE, n=6)
    P.cyl((-0.42, -1.7, 0.06), (0.2, -1.9, 0.04), 0.026, PALE, n=6)
    P.box((0.55, 0.45, 3.9), (0.18, 0.14, 0.12), GREEN, 0.02)            # a tin left up there
    return P.build()


# ---- small things of the two stuck cabins --------------------------------------------------------------------------------------------
def basket():
    P = Model("wood_basket", 32)
    r = P.r
    h, H = 0.65, 0.7
    for i in range(6):
        P.box((-h + 0.11 + i * 0.216, 0, 0.04), (0.205, 2 * h - 0.04, 0.05), BOARD, 0.006)
    for a in (0, 1):
        for s in (-1, 1):
            def p(u, z, o=0.0):
                return V(u, s * (h + o), z) if a == 0 else V(s * (h + o), u, z)
            for k, z in enumerate((0.14, 0.33, 0.52)):
                sz = (2 * h - 0.02, 0.04, 0.15) if a == 0 else (0.04, 2 * h - 0.1, 0.15)
                P.box(p(0, z, -0.01 * a), sz, PALE if (k + a + s) % 3 == 0 else BOARD, 0.008)
            P.tube([p(-h, H - 0.02), p(h, H - 0.02)], 0.028, RUST, 8)
            for u in (-0.3, 0.3):
                P.box(p(u, H / 2, 0.028), (0.05, 0.012, H) if a == 0 else (0.012, 0.05, H), IRON, 0.003)
    for sx in (-1, 1):
        for sy in (-1, 1):
            P.box((sx * h, sy * h, H / 2 - 0.02), (0.08, 0.08, H + 0.04), IRON, 0.012)
            P.ring((sx * h, sy * h, H + 0.04), (sy, -sx, 0), 0.04, 0.011, STEEL, 12, 5)
    # its hanger ropes, unhooked, lie over the rim
    P.tube([(h, h, H + 0.04), (h + 0.14, h - 0.2, 0.45), (h + 0.25, h - 0.1, 0.03), (h + 0.55, h - 0.5, 0.02)], 0.014, STEEL, 5)
    P.box((0, h + 0.035, 0.34), (0.5, 0.012, 0.2), CREAM, 0.005)
    P.text("3 STONES", (0, h + 0.046, 0.34), 0.09, RED)
    return P.build()


def ballast():
    import bmesh
    P = Model("wood_ballast", 33)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2.0)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges, cuts=5, use_grid_fill=True)
    verts = []
    for v in bm.verts:
        p = v.co
        q = p.lerp(p.normalized() * 1.35, 0.42)
        k = 1.0 + 0.11 * noise.noise(p * 1.4) + 0.05 * noise.noise(p * 4.0 + V(3, 0, 0))
        q = q * k * 0.47
        verts.append(V(*(max(-0.5, min(0.5, c)) for c in q)))
    faces = [tuple(v.index for v in f.verts) for f in bm.faces]
    bm.free()
    P.raw(verts, faces, STONE, False)
    top = max(v.z for v in verts if abs(v.x) < 0.15 and abs(v.y) < 0.15)
    P.cyl((0, 0, top - 0.04), (0, 0, top + 0.03), 0.09, IRON, n=12)
    P.ring((0, 0, top + 0.11), (0, 1, 0), 0.11, 0.028, RUST, 20, 7)
    for s in (-1, 1):
        P.blob((s * 0.2, 0.14 * s, 0.4), (0.19, 0.17, 0.08), MOSS, s + 3, 0.6, 2)
    return P.build()


def fallen():
    P = Model("wood_fallen", 34)
    r = P.r
    log_(P, (-2.3, 0, 0.33), (2.4, 0.05, 0.3), 0.37, 70, 18)
    # the torn root end: a flare and roots into the air
    for i in range(11):
        a = i * 2 * math.pi / 11 + r.uniform(-0.2, 0.2)
        d = V(0, math.cos(a), math.sin(a))
        p0 = V(-2.15, 0, 0.33) + d * 0.22
        p1 = V(-2.55 - r.random() * 0.2, 0, 0.33) + d * r.uniform(0.42, 0.7)
        p2 = p1 + d * r.uniform(0.15, 0.4) + V(-r.random() * 0.25, 0, 0)
        for q in (p1, p2):
            q.z = max(q.z, -0.05)
        P.cyl(p0, p1, 0.12, LOG, r2=0.055, n=7)
        P.cyl(p1, p2, 0.055, LOG, r2=0.012, n=6)
    for i in range(14):  # splinters at the break
        a, q = r.uniform(0, 6.3), r.uniform(0, 0.24)
        b = V(2.36, math.cos(a) * q, 0.3 + math.sin(a) * q)
        P.cyl(b, b + V(r.uniform(0.1, 0.42), r.uniform(-0.04, 0.04), r.uniform(-0.04, 0.04)), 0.05, END, r2=0.004, n=5)
    for x, a, ln in ((-0.4, 1.1, 0.55), (0.9, 2.2, 0.4), (1.6, 0.7, 0.7)):
        d = V(0.35, math.cos(a), math.sin(a)).normalized()
        P.cyl(V(x, 0, 0.32) + d * 0.25, V(x, 0, 0.32) + d * (0.34 + ln), 0.06, LOG, r2=0.02, n=7)
    for i in range(16):
        x = r.uniform(-1.9, 1.9)
        P.blob((x, r.uniform(-0.15, 0.15), 0.3 + 0.35), (r.uniform(0.15, 0.4), r.uniform(0.1, 0.22), 0.05), MOSS, i, 0.6, 2)
    return P.build()


PIECES = dict(hall=hall, hall_glass=hall_glass, stove=stove, chair=chair, chest=chest, board=board, bench=bench, string=string, relief=relief, sign=sign,
              lamp=lamp, lamp_eye=lamp_eye, fuse=fuse, gate=gate, gate_leaf=gate_leaf, mill=mill, deck=deck, flume=flume, glasshouse=glasshouse,
              glasshouse_panes=glasshouse_panes, potting=potting, soil=soil, mast=mast, boot=boot, lookout=lookout, basket=basket, ballast=ballast, fallen=fallen)

def main(out, names):
    os.makedirs(out, exist_ok=True)
    if not names or "mill" in names:
        brick_texture(os.path.abspath(os.path.join(out, "..", "textures", "pbr", "pbr_wp_brick.jpg")))
    for n in names or PIECES:
        ob = PIECES[n]()
        ob.data.calc_loop_triangles()
        path = os.path.join(out, ob.name + ".glb")
        kit.export(ob, path)
        print("WP", ob.name, len(ob.data.loop_triangles), "tris", os.path.getsize(path) // 1024, "kb", [round(v, 2) for v in ob.dimensions])
        bpy.data.objects.remove(ob)


if __name__ == "__main__" and "--" in sys.argv:
    argv = sys.argv[sys.argv.index("--") + 1:]
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete()
    main(argv[0], argv[1:])
