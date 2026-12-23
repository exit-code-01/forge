"""Realistic replacements for the game's fixture models (project-authored geometry).

Run:  blender -b --factory-startup -P tools/blender/build_fixtures.py -- <out_dir> [piece ...]
Each piece keeps the bounds, origin and facing of the .obj it replaces, so scripts need no change.
Engine axes: +X = Blender +X, up = Blender +Z, engine -Z (north) = Blender +Y.
".state" parts are the ones the scripts recolour and light up.
"""
import math
import os
import sys

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_kit as kit  # noqa: E402

DARK, STATE, METAL, STEEL, RUBBER = "pbr_painted_metal.dark", "pbr_painted_metal.state", "pbr_metal.dark", "pbr_metal", "pbr_rubber"
kit.MATS.update({
    "emit_core": ((0.35, 0.85, 1.0), 0.1, 0.0, 1.0, (0.3, 0.8, 1.0)),
    "pbr_painted_metal.white": ((0.80, 0.82, 0.84), 0.4, 0.1, 1.0, None),
    "pbr_metal.brass": ((0.80, 0.55, 0.25), 0.35, 1.0, 1.0, None),
    "pbr_wall_plaster": ((0.78, 0.76, 0.72), 0.35, 0.0, 1.0, None),
})


class Fixture(kit.Piece):
    def lathe(self, pts, mat, axis=(0, 0, 1), at=(0, 0, 0), n=40):
        """Surface of revolution from (radius, height) points along axis; ends on the axis close it."""
        verts, faces, rows = [], [], []
        for r, h in pts:
            if r < 1e-5:
                rows.append([len(verts)])
                verts.append((0, 0, h))
            else:
                rows.append(list(range(len(verts), len(verts) + n)))
                verts += [(r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n), h) for i in range(n)]
        for a, b in zip(rows, rows[1:]):
            for i in range(n):
                j = (i + 1) % n
                q = [a[i % len(a)], a[j % len(a)], b[j % len(b)], b[i % len(b)]]
                q = list(dict.fromkeys(q))
                if len(q) > 2:
                    faces.append(q)
        me = bpy.data.meshes.new("lathe")
        me.from_pydata(verts, [], faces)
        me.transform(Matrix.Translation(at) @ Vector(axis).to_track_quat("Z", "Y").to_matrix().to_4x4())
        me.validate()
        ob = bpy.data.objects.new("lathe", me)
        bpy.context.collection.objects.link(ob)
        bpy.context.view_layer.objects.active = ob
        import bmesh
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        for e in bm.edges:  # hard edges where the profile turns
            if len(e.link_faces) == 2 and e.calc_face_angle() > math.radians(35):
                e.smooth = False
        bm.to_mesh(me)
        bm.free()
        return self._finish(ob, mat, 0, 1)


def emitter():  # fires +X
    p = Fixture("emitter")
    p.box((-0.16, 0, 0), (0.68, 0.90, 0.90), DARK, 0.05, 3)
    p.box((-0.16, 0, 0), (0.50, 0.72, 0.905), METAL, 0.02)
    for i in range(5):
        p.box((-0.40 + i * 0.11, 0, 0), (0.035, 0.905, 0.60), STEEL, 0.008)
    p.lathe([(0, 0.16), (0.36, 0.16), (0.36, 0.24), (0.30, 0.28), (0.30, 0.40), (0.33, 0.42), (0.33, 0.50), (0.24, 0.50), (0.21, 0.44), (0, 0.44)], METAL, (1, 0, 0))
    p.lathe([(0, 0.49), (0.12, 0.475), (0.20, 0.45)], STATE, (1, 0, 0))
    p.ring((0.30, 0, 0), (1, 0, 0), 0.335, 0.025, STATE)
    return p.build()


def receiver():  # faces -X
    p = Fixture("receiver")
    p.box((0.20, 0, 0), (0.60, 0.90, 0.90), DARK, 0.05, 3)
    p.box((0.20, 0, 0), (0.44, 0.72, 0.905), METAL, 0.02)
    p.lathe([(0.0, 0.08), (0.42, 0.08), (0.42, 0.20), (0.36, 0.24), (0.32, 0.41), (0.27, 0.41), (0.22, 0.26), (0, 0.24)], METAL, (-1, 0, 0))
    p.lathe([(0, 0.34), (0.10, 0.32), (0.18, 0.26)], STATE, (-1, 0, 0))
    p.ring((-0.215, 0, 0), (1, 0, 0), 0.385, 0.028, STATE)
    for a in range(4):
        t = math.radians(45 + 90 * a)
        p.cyl((-0.09, math.cos(t) * 0.52 * 0.78, math.sin(t) * 0.52 * 0.78), (-0.13, math.cos(t) * 0.52 * 0.78, math.sin(t) * 0.52 * 0.78), 0.035, STEEL, n=6, bevel=0.006)
    return p.build()


def bell():  # the dish opens to -Y (engine +Z, toward the thrower)
    p = Fixture("bell")
    prof = [(0.09, -0.50), (0.17, -0.47), (0.24, -0.38), (0.29, -0.24), (0.35, -0.10), (0.44, 0.02), (0.48, 0.08), (0.48, 0.12)]
    inner = [(0.45, 0.12), (0.42, 0.05), (0.32, -0.10), (0.25, -0.24), (0.18, -0.36), (0, -0.40)]
    p.lathe([(0, -0.50)] + prof, STATE, (0, -1, 0))
    p.lathe([(0.48, 0.12)] + inner, "pbr_metal.brass", (0, -1, 0))
    p.ring((0, -0.10, 0), (0, 1, 0), 0.463, 0.017, STEEL, 48)
    p.cyl((0, 0.36, 0), (0, -0.10, 0), 0.022, METAL)
    p.lathe([(0, -0.02), (0.07, 0.0), (0.095, 0.07), (0.07, 0.14), (0, 0.16)], STEEL, (0, -1, 0))
    p.ring((0, 0.40, 0), (0, 1, 0), 0.20, 0.022, METAL, 32)
    return p.build()


def socket():  # cradle; z -0.5 .. -0.09
    p = Fixture("socket")
    p.lathe([(0, -0.50), (0.48, -0.50), (0.49, -0.47), (0.49, -0.36), (0.46, -0.33), (0.38, -0.33), (0.36, -0.38), (0, -0.38)], DARK)
    p.ring((0, 0, -0.335), (0, 0, 1), 0.42, 0.014, STATE, 48)
    p.lathe([(0, -0.375), (0.33, -0.375)], "pbr_diamond_plate", n=32)
    for k in range(4):
        a = math.radians(45 + 90 * k)
        rot = Matrix.Rotation(a, 3, "Z")
        d = Vector((math.cos(a), math.sin(a), 0))
        p.box(d * 0.43 + Vector((0, 0, -0.27)), (0.10, 0.13, 0.20), METAL, 0.014, 3, rot)
        p.box(d * 0.40 + Vector((0, 0, -0.14)), (0.09, 0.10, 0.09), STATE, 0.014, 3, rot)
    return p.build()


def prism():  # cage with a diagonal mirror: a beam travelling -X leaves along engine -Z
    p = Fixture("prism")
    e = 0.455
    for a in (-1, 1):
        for b in (-1, 1):
            p.box((0, a * e, b * e), (0.84, 0.09, 0.09), METAL, 0.015)
            p.box((a * e, 0, b * e), (0.09, 0.84, 0.09), METAL, 0.015)
            p.box((a * e, b * e, 0), (0.09, 0.09, 0.84), METAL, 0.015)
            for c in (-1, 1):
                p.box((a * 0.44, b * 0.44, c * 0.44), (0.12, 0.12, 0.12), STATE, 0.022, 3)
    p.box((0, 0, -0.43), (0.84, 0.84, 0.05), DARK, 0.008)
    rot = Matrix.Rotation(math.radians(-45), 3, "Z")
    p.box((0, 0, 0.0), (1.06, 0.045, 0.82), DARK, 0.006, 2, rot)
    p.box((0, 0, 0.0), (0.98, 0.062, 0.74), "pbr_metal.mirror", 0.004, 1, rot)
    return p.build()


def battery():
    p = Fixture("battery")
    p.lathe([(0, -0.50), (0.46, -0.50), (0.49, -0.47), (0.49, -0.36), (0.46, -0.33), (0.40, -0.33)], METAL)
    p.lathe([(0.40, -0.34), (0.40, 0.22)], STATE)
    for z in (-0.20, -0.06, 0.08):
        p.ring((0, 0, z), (0, 0, 1), 0.405, 0.022, STEEL, 40)
    for k in range(4):
        a = math.radians(45 + 90 * k)
        p.box((math.cos(a) * 0.42, math.sin(a) * 0.42, -0.06), (0.07, 0.07, 0.56), DARK, 0.014, 2, Matrix.Rotation(a, 3, "Z"))
    p.lathe([(0.40, 0.21), (0.46, 0.21), (0.49, 0.24), (0.49, 0.34), (0.44, 0.38), (0.36, 0.38), (0.34, 0.32), (0, 0.32)], METAL)
    p.lathe([(0.16, 0.32), (0.16, 0.42), (0.13, 0.45), (0, 0.45)], STATE)
    for s in (-1, 1):
        p.box((s * 0.27, 0, 0.40), (0.05, 0.10, 0.19), STEEL, 0.012)
    p.box((0, 0, 0.475), (0.59, 0.10, 0.05), RUBBER, 0.016, 3)
    return p.build()


def core():  # hidden collectible: a lit crystal in a gyro ring
    p = Fixture("core")
    p.lathe([(0, 0.46), (0.17, 0.06), (0.19, 0.0), (0.17, -0.06), (0, -0.46)], STATE, n=6)
    p.ring((0, 0, 0), (0, 0, 1), 0.44, 0.032, STEEL, 48)
    p.ring((0, 0, 0), (0.55, 0, 1), 0.36, 0.018, METAL, 48)
    for k in range(3):
        a = math.radians(120 * k)
        p.box((math.cos(a) * 0.45, math.sin(a) * 0.45, 0), (0.09, 0.09, 0.10), DARK, 0.016, 2, Matrix.Rotation(a, 3, "Z"))
    return p.build()


def drone_body():  # front +Y; the lit eye is a separate entity 0.22 ahead
    p = Fixture("drone_body")
    p.lathe([(0, 0.105), (0.05, 0.10), (0.105, 0.075), (0.135, 0.03), (0.140, 0.0)], STATE)
    p.lathe([(0.140, 0.0), (0.140, -0.02), (0.120, -0.06), (0.07, -0.095), (0, -0.10)], DARK)
    p.ring((0, 0, -0.004), (0, 0, 1), 0.141, 0.007, METAL, 48)
    p.lathe([(0.055, 0.13), (0.072, 0.13), (0.078, 0.155), (0.078, 0.185), (0.066, 0.20), (0.060, 0.19), (0.050, 0.165), (0, 0.16)], METAL, (0, 1, 0), (0, 0, 0))
    for s in (-1, 1):  # ducted side fans on short arms
        c = (s * 0.195, -0.01, 0.0)
        p.cyl((s * 0.12, -0.01, 0), (s * 0.150, -0.01, 0), 0.020, METAL)
        p.lathe([(0.048, -0.032), (0.055, -0.032), (0.055, 0.032), (0.050, 0.038), (0.044, 0.030), (0.042, -0.026), (0.048, -0.032)], STATE, (0, 0, 1), c, 32)
        p.cyl((c[0], c[1], -0.012), (c[0], c[1], 0.014), 0.012, STEEL)
        for b in range(5):
            a = math.radians(72 * b)
            p.box((c[0] + math.cos(a) * 0.026, c[1] + math.sin(a) * 0.026, 0), (0.034, 0.012, 0.003), DARK, 0.0, 1, Matrix.Rotation(a, 3, "Z") @ Matrix.Rotation(math.radians(20), 3, "X"))
    p.box((0, -0.13, 0.02), (0.07, 0.10, 0.05), DARK, 0.010, 3)
    p.cyl((0, -0.172, 0.02), (0, -0.196, 0.02), 0.018, METAL, 0.013)
    p.cyl((0.035, -0.11, 0.05), (0.045, -0.13, 0.245), 0.0035, STEEL, n=8)
    p.lathe([(0, -0.008), (0.007, 0), (0, 0.008)], STATE, (0, 0, 1), (0.0455, -0.131, 0.250), 12)
    return p.build()


def drone_eye():
    p = Fixture("drone_eye")
    p.lathe([(0.049, -0.028), (0.050, -0.01), (0.044, 0.012), (0.028, 0.030), (0, 0.038)], STATE, (0, 1, 0), n=32)
    return p.build()


def tesla():  # built 0.7 x 0.7 x 2.4, then to unit bounds
    p = Fixture("tesla")
    p.box((0, 0, -1.14), (0.70, 0.70, 0.12), DARK, 0.014, 3)
    p.lathe([(0.30, -1.08), (0.30, -1.0), (0.24, -0.94), (0.16, -0.92), (0.13, -0.92)], METAL)
    prof = [(0.12, -0.92)]
    for i in range(9):
        z = -0.88 + i * 0.16
        prof += [(0.12, z), (0.20, z + 0.035), (0.205, z + 0.055), (0.12, z + 0.09)]
    p.lathe(prof + [(0.12, 0.62)], "pbr_wall_plaster", n=36)
    for i in range(3):
        p.ring((0, 0, 0.66 + i * 0.045), (0, 0, 1), 0.15, 0.020, "pbr_metal.brass", 36)
    p.cyl((0, 0, 0.60), (0, 0, 0.90), 0.06, METAL)
    p.ring((0, 0, 0.86), (0, 0, 1), 0.27, 0.055, STEEL, 48, 14)
    p.lathe([(0, 0.88), (0.10, 0.90), (0.155, 0.98), (0.165, 1.04), (0.14, 1.12), (0.08, 1.18), (0, 1.20)], STATE)
    for k in range(4):
        a = math.radians(45 + 90 * k)
        p.cyl((math.cos(a) * 0.38, math.sin(a) * 0.38, -1.09), (math.cos(a) * 0.38, math.sin(a) * 0.38, -1.06), 0.03, STEEL, n=6, bevel=0.004)
    return p.build((0.7, 0.7, 2.4))


def lamp():  # caged work lamp
    p = Fixture("lamp")
    p.lathe([(0, 0.50), (0.13, 0.50), (0.15, 0.44), (0.15, 0.36), (0.30, 0.28), (0.47, 0.16), (0.49, 0.08), (0.44, 0.08), (0.28, 0.20), (0, 0.24)], DARK)
    p.lathe([(0, 0.18), (0.22, 0.14), (0.30, 0.02), (0.30, -0.22), (0.22, -0.36), (0, -0.42)], STATE)
    for k in range(6):
        a = math.radians(60 * k)
        c, s = math.cos(a), math.sin(a)
        p.cyl((c * 0.44, s * 0.44, 0.10), (c * 0.40, s * 0.40, -0.34), 0.016, STEEL, n=8)
        p.cyl((c * 0.40, s * 0.40, -0.34), (c * 0.10, s * 0.10, -0.485), 0.016, STEEL, n=8)
    for r, z in ((0.43, -0.02), (0.405, -0.30)):
        p.ring((0, 0, z), (0, 0, 1), r, 0.016, STEEL, 36, 8)
    p.cyl((0, 0, -0.47), (0, 0, -0.50), 0.11, STEEL, n=16)
    return p.build()


def console():  # 1.4 x 0.8 x 1.2 real size; the sloped panel faces +Y (engine -Z)
    p = Fixture("console")
    p.box((0, -0.06, -0.13), (1.40, 0.68, 0.94), DARK, 0.018, 3)
    p.box((0, -0.27, 0.42), (1.40, 0.26, 0.36), DARK, 0.018, 3)
    tilt = Matrix.Rotation(math.radians(-45), 3, "X")
    p.box((0, 0.10, 0.38), (1.36, 0.60, 0.05), METAL, 0.010, 2, tilt)
    n = tilt @ Vector((0, 0, 1))
    up = tilt @ Vector((0, 1, 0))
    c = Vector((0, 0.10, 0.38)) + n * 0.027
    p.box(c + Vector((-0.30, 0, 0)), (0.60, 0.42, 0.012), "emit_cyan", 0.004, 1, tilt)
    for i in range(4):
        for j in range(3):
            p.box(c + Vector((0.12 + i * 0.13, 0, 0)) + up * (-0.14 + j * 0.14), (0.085, 0.085, 0.035), STATE if (i + j) % 3 == 0 else RUBBER, 0.010, 2, tilt)
    for s in (-1, 1):
        p.box((s * 0.45, 0.295, -0.20), (0.40, 0.030, 0.60), "pbr_painted_metal", 0.010, 3)
    p.box((0, 0.300, -0.20), (0.40, 0.030, 0.60), STATE, 0.010, 3)
    p.box((0, 0.0, -0.575), (1.36, 0.78, 0.05), RUBBER, 0.010)
    return p.build((1.4, 0.8, 1.2))


def srf_tent():  # 3.2 x 3.2 x 1.9 m canvas ridge tent, open flap toward -Y (engine +Z), to unit bounds
    p = Fixture("srf_tent")
    c = "pbr_wall_plaster.canvas"
    w, h, d, eave = 1.55, 1.86, 1.52, 0.55
    n = 14  # the roof sags between ridge and eave, and between the poles
    for s in (-1, 1):
        verts, faces = [], []
        for j in range(n + 1):
            y = -d + 2 * d * j / n
            for i in range(9):
                t = i / 8
                sag = 0.07 * math.sin(math.pi * t) * (0.6 + 0.4 * math.sin(math.pi * j / n * 2) ** 2)
                verts.append((s * (0.02 + t * w), y, h + (eave - h) * t - sag))
            verts.append((s * (w - 0.05), y, 0.0))
        k = 10
        for j in range(n):
            for i in range(k - 1):
                a = j * k + i
                faces.append((a, a + 1, a + k + 1, a + k) if s > 0 else (a, a + k, a + k + 1, a + 1))
        me = bpy.data.meshes.new("roof")
        me.from_pydata(verts, [], faces)
        ob = bpy.data.objects.new("roof", me)
        bpy.context.collection.objects.link(ob)
        so = ob.modifiers.new("s", "SOLIDIFY")
        so.thickness = 0.02
        p._finish(ob, c, 0, 1)
    def gable(y, open_half):
        for s in (-1, 1):
            x0 = open_half
            top = h - (h - eave) * (x0 / w) - 0.03
            v = [(s * x0, y, 0.0), (s * (w - 0.06), y, 0.0), (s * (w - 0.02), y, eave - 0.05), (s * x0, y, top)]
            f = [(0, 1, 2, 3)] if s > 0 else [(3, 2, 1, 0)]
            me = bpy.data.meshes.new("gable")
            me.from_pydata(v, [], f)
            ob = bpy.data.objects.new("gable", me)
            bpy.context.collection.objects.link(ob)
            so = ob.modifiers.new("s", "SOLIDIFY")
            so.thickness = 0.02
            p._finish(ob, c, 0, 1)
    gable(d - 0.05, 0.001)
    gable(-d + 0.05, 0.42)
    for y in (-d, d):
        p.cyl((0, y, 0), (0, y, h + 0.02), 0.022, METAL)
        p.cyl((0, y, h - 0.02), (0, y * 1.04, 0.02), 0.006, RUBBER, n=6)
        for s in (-1, 1):
            p.cyl((s * w, y, 0), (s * w, y, eave + 0.03), 0.018, METAL)
    p.cyl((0, -d, h), (0, d, h), 0.022, METAL)
    p.box((0, 0, 0.012), (2.9, 2.9, 0.024), RUBBER, 0.004)
    p.cyl((-0.45, -d + 0.03, 0.05), (-0.43, -d + 0.03, 1.15), 0.05, c, n=12)  # rolled flaps
    p.cyl((0.45, -d + 0.03, 0.05), (0.43, -d + 0.03, 1.15), 0.05, c, n=12)
    ob = p.build()
    ob.data.transform(Matrix.Translation((0, 0, -0.95)))
    ob.data.transform(Matrix.Diagonal((1 / 3.2, 1 / 3.2, 1 / 1.9, 1)))
    return ob


kit.MATS["pbr_wall_plaster.canvas"] = ((0.30, 0.31, 0.22), 0.95, 0.0, 0.8, None)
kit.MATS["pbr_metal.mirror"] = ((0.92, 0.94, 0.97), 0.08, 1.0, 1.0, None)
PIECES = dict(emitter=emitter, receiver=receiver, bell=bell, socket=socket, prism=prism, battery=battery, core=core,
              drone_body=drone_body, drone_eye=drone_eye, tesla=tesla, lamp=lamp, console=console, srf_tent=srf_tent)


def bench(name, L, D, H):  # a steel plinth for sockets: doors all round, tread plate on top, to unit bounds
    p = Fixture(name)
    p.box((0, 0, -H / 2 + 0.05), (L - 0.08, D - 0.08, 0.10), RUBBER, 0.010)
    p.box((0, 0, 0.02), (L - 0.05, D - 0.05, H - 0.16), DARK, 0.015, 3)
    p.box((0, 0, H / 2 - 0.03), (L, D, 0.06), DARK, 0.014, 3)
    p.box((0, 0, H / 2 - 0.004), (L - 0.16, D - 0.16, 0.012), "pbr_diamond_plate", 0.003, 1)
    for ax, long, other in ((0, L, D), (1, D, L)):
        n = max(1, round(long / 0.95))
        w = (long - 0.10) / n
        for s in (-1, 1):
            rot = Matrix.Rotation(0 if (ax == 0 and s < 0) else math.pi if ax == 0 else s * math.pi / 2, 3, "Z")
            for k in range(n):
                t = -long / 2 + 0.05 + (k + 0.5) * w
                at = Vector((t, s * (other / 2 - 0.022), 0.01)) if ax == 0 else Vector((s * (other / 2 - 0.022), t, 0.01))
                out = rot @ Vector((0, -1, 0))
                p.box(at, (w - 0.05, 0.022, H - 0.24), "pbr_painted_metal", 0.008, 2, rot)
                side = rot @ Vector((1, 0, 0))
                for i in range(4):
                    p.box(at + out * 0.012 + Vector((0, 0, -0.10 + i * 0.045)), (w * 0.45, 0.006, 0.014), DARK, 0.0, 1, rot)
                p.box(at + out * 0.018 + side * (w * 0.36) + Vector((0, 0, 0.12)), (0.035, 0.020, 0.10), STEEL, 0.004, 1, rot)
                if k == n // 2:
                    p.box(at + out * 0.013 + side * (-w * 0.18) + Vector((0, 0, 0.17)), (min(0.26, w * 0.4), 0.004, 0.09), "pbr_hazard", 0.0, 1, rot)
    return p.build((L, D, H))


def srf_junction():
    return bench("srf_junction", 5.6, 1.0, 0.8)


def spl_winch_base():
    return bench("spl_winch_base", 2.8, 4.0, 0.8)


def spl_winch_drum():  # 0.5 x 0.5 x 3.4, turning about its long axis (engine Z), to unit bounds
    p = Fixture("spl_winch_drum")
    p.cyl((0, -1.7, 0), (0, 1.7, 0), 0.045, STEEL, n=16)
    p.cyl((0, -1.42, 0), (0, 1.42, 0), 0.150, METAL, n=28)
    for y in (-1.46, 0.0, 1.46):
        p.cyl((0, y - 0.03, 0), (0, y + 0.03, 0), 0.25, STATE, n=36, bevel=0.008)
        for k in range(6):
            a = math.radians(60 * k + 15)
            for s in (-1, 1):
                p.cyl((0.20 * math.cos(a), y + s * 0.03, 0.20 * math.sin(a)), (0.20 * math.cos(a), y + s * 0.042, 0.20 * math.sin(a)), 0.014, STEEL, n=6)
    for k in range(34):  # wound cable
        y = -1.36 + k * 0.082
        if abs(y) > 0.07:
            p.ring((0, y, 0), (0, 1, 0), 0.168, 0.036, "pbr_metal.dark", 20, 5)
    return p.build((0.5, 3.4, 0.5))


def spl_winch_frame():  # bearings, motor and gearbox around the drum; origin on the plinth's top under its middle
    p = Fixture("spl_winch_frame")
    for y in (-1.62, 1.62):
        p.box((0, y, 0.02), (0.62, 0.20, 0.04), METAL, 0.006)
        for s in (-1, 1):
            p.box((s * 0.15, y, 0.36), (0.07, 0.12, 0.74), DARK, 0.008, 2, Matrix.Rotation(math.radians(s * -20), 3, "Y"))
        p.cyl((0, y - 0.09, 0.70), (0, y + 0.09, 0.70), 0.105, "pbr_painted_metal.orange", n=24, bevel=0.010)
        p.cyl((0, y - 0.10, 0.70), (0, y + 0.10, 0.70), 0.055, STEEL, n=16)
    p.box((0.50, 1.20, 0.30), (0.42, 0.52, 0.54), "pbr_painted_metal", 0.030, 3)
    p.cyl((0.50, 0.94, 0.32), (0.50, 0.30, 0.32), 0.17, "pbr_painted_metal.orange", n=28, bevel=0.016)
    for k in range(12):
        a = math.radians(30 * k)
        p.box((0.50 + 0.178 * math.cos(a), 0.62, 0.32 + 0.178 * math.sin(a)), (0.012, 0.54, 0.030), DARK, 0.0, 1, Matrix.Rotation(-a, 3, "Y"))
    p.cyl((0.50, 0.30, 0.32), (0.50, 0.24, 0.32), 0.15, DARK, n=28, bevel=0.010)
    p.box((0.50, 0.62, 0.07), (0.34, 0.50, 0.14), DARK, 0.010)
    p.box((0.26, 1.42, 0.52), (0.52, 0.07, 0.46), DARK, 0.020, 3)
    return p.build()



PIECES.update(srf_junction=srf_junction, spl_winch_base=spl_winch_base, spl_winch_drum=spl_winch_drum, spl_winch_frame=spl_winch_frame)


def main(out, names):
    kit.PIECES = PIECES
    return kit.main(out, names)


if __name__ == "__main__" and "--" in sys.argv:
    argv = sys.argv[sys.argv.index("--") + 1:]
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete()
    for r in main(argv[0], argv[1:]):
        print("KIT", r)
