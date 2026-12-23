"""Builds the realistic facility kit (project-authored geometry) and exports one GLB per piece.

Run:  blender -b --factory-startup -P tools/blender/build_kit.py -- <out_dir> [piece ...]
Units are metres. Pieces face Blender -Y (engine +Z); Blender +Z is engine +Y.
Material names (pbr_*) are keys into the engine's material library; the glTF
base colour factor is the tint. UVs are world-scaled box projections, so every
piece shares one texel density. Unit pieces (door, crate) are built at real
size, then squashed into +-0.5 bounds because the scripts scale them back up.
"""
import math
import os
import sys

import bpy
from mathutils import Matrix, Vector

# name -> (tint rgb, roughness, metallic, metres per texture tile, emission rgb)
MATS = {
    "pbr_wall_plaster": ((0.62, 0.64, 0.66), 0.7, 0.0, 2.0, None),
    "pbr_wall_plaster.suit": ((0.16, 0.19, 0.23), 0.85, 0.0, 0.5, None),
    "pbr_painted_metal": ((0.50, 0.55, 0.60), 0.45, 0.1, 1.7, None),
    "pbr_painted_metal.orange": ((0.90, 0.33, 0.06), 0.45, 0.1, 1.7, None),
    # ".state" parts take the entity's texture name (red locked, green open...); this tint is the fallback
    "pbr_painted_metal.state": ((0.90, 0.33, 0.06), 0.45, 0.1, 1.7, None),
    "pbr_floor_concrete": ((0.95, 0.97, 1.0), 1.0, 0.0, 2.5, None),
    "pbr_painted_metal.red": ((0.62, 0.07, 0.05), 0.45, 0.1, 1.7, None),
    "pbr_painted_metal.dark": ((0.10, 0.115, 0.13), 0.5, 0.2, 1.7, None),
    "pbr_metal": ((0.62, 0.64, 0.66), 0.4, 1.0, 1.0, None),
    "pbr_metal.dark": ((0.22, 0.23, 0.25), 0.45, 1.0, 1.0, None),
    "pbr_diamond_plate": ((0.75, 0.75, 0.76), 0.5, 0.8, 1.0, None),
    "pbr_corrugated": ((0.30, 0.33, 0.36), 0.7, 0.0, 1.0, None),
    "pbr_rubber": ((0.55, 0.55, 0.57), 0.8, 0.0, 0.6, None),
    "pbr_hazard": ((1.0, 1.0, 1.0), 0.6, 0.0, 0.8, None),
    "emit_white": ((1.0, 1.0, 1.0), 0.4, 0.0, 1.0, (1.0, 0.93, 0.82)),
    "emit_amber": ((1.0, 0.6, 0.2), 0.4, 0.0, 1.0, (1.0, 0.45, 0.08)),
    "emit_dial": ((0.9, 0.88, 0.8), 0.5, 0.0, 1.0, (0.20, 0.19, 0.16)),
    "emit_cyan": ((0.3, 0.9, 1.0), 0.4, 0.0, 1.0, (0.25, 0.85, 1.0)),
    "emit_red": ((1.0, 0.15, 0.1), 0.4, 0.0, 1.0, (1.0, 0.12, 0.06)),
}


def material(name):
    m = bpy.data.materials.get(name)
    if m:
        return m
    tint, rough, metal, _, emit = MATS[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (*tint, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = 1.0
    return m


def box_uv(me):  # projected from the closest axis, in metres per the material's repeat
    while me.uv_layers:
        me.uv_layers.remove(me.uv_layers[0])
    uv = me.uv_layers.new(name="UVMap").data
    for p in me.polygons:
        k = 1.0 / MATS[me.materials[p.material_index].name][3]
        n = p.normal
        ax = max(range(3), key=lambda i: abs(n[i]))
        for li in p.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            if ax == 0:
                u, v = (co.y if n.x > 0 else -co.y), co.z
            elif ax == 1:
                u, v = (co.x if n.y < 0 else -co.x), co.z
            else:
                u, v = co.x, (co.y if n.z > 0 else -co.y)
            uv[li].uv = (u * k, v * k)


class Piece:
    hair = 0.00063  # see box(); 0 for a model made before there was one

    def __init__(self, name):
        self.name, self.parts = name, []

    def _finish(self, ob, mat, bevel, seg):
        ob.data.materials.clear()
        ob.data.materials.append(material(mat))
        for p in ob.data.polygons:
            p.use_smooth = True
        if bevel > 0:
            md = ob.modifiers.new("b", "BEVEL")
            md.width, md.segments, md.limit_method, md.angle_limit = bevel, seg, "ANGLE", math.radians(40)
            md.harden_normals = True
        w = ob.modifiers.new("w", "WEIGHTED_NORMAL")
        w.keep_sharp = True
        self.parts.append(ob)
        return ob

    def box(self, c, s, mat, bevel=0.006, seg=2, rot=None):
        # Parts often end in the same plane, and two faces in one plane flicker (tools/check_coplanar.py):
        # each part is a hair larger than the one before, 0 to 3.8 mm.
        hair = self.hair * (len(self.parts) % 7)
        s = tuple(v + 2 * hair if v > 0 else v for v in s)
        bpy.ops.mesh.primitive_cube_add(size=1)
        ob = bpy.context.active_object
        ob.data.transform(Matrix.Diagonal((*s, 1)))
        ob.data.transform(Matrix.Translation(c) @ (rot.to_4x4() if rot else Matrix()))
        return self._finish(ob, mat, min(bevel, min(s) * 0.45), seg)

    def cyl(self, a, b, r, mat, r2=None, n=20, bevel=0.0, seg=2):
        a, b = Vector(a), Vector(b)
        d = b - a
        bpy.ops.mesh.primitive_cone_add(vertices=n, radius1=r, radius2=r if r2 is None else r2, depth=d.length)
        ob = bpy.context.active_object
        ob.data.transform(Matrix.Translation((a + b) / 2) @ d.to_track_quat("Z", "Y").to_matrix().to_4x4())
        return self._finish(ob, mat, bevel, seg)

    def ring(self, c, axis, R, r, mat, n=40, m=10):
        bpy.ops.mesh.primitive_torus_add(major_radius=R, minor_radius=r, major_segments=n, minor_segments=m)
        ob = bpy.context.active_object
        ob.data.transform(Matrix.Translation(c) @ Vector(axis).to_track_quat("Z", "Y").to_matrix().to_4x4())
        return self._finish(ob, mat, 0, 1)

    def bolts(self, pts, r=0.012, h=0.008, mat="pbr_metal"):
        for x, y, z in pts:  # hex heads on a -Y facing surface
            self.cyl((x, y, z), (x, y - h, z), r, mat, n=6, bevel=0.002, seg=1)

    def build(self, unit=None):
        dg = bpy.context.evaluated_depsgraph_get()
        for ob in self.parts:  # bake modifiers, keeping their normals
            me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
            ob.modifiers.clear()
            ob.data = me
        bpy.ops.object.select_all(action="DESELECT")
        for ob in self.parts:
            ob.select_set(True)
        bpy.context.view_layer.objects.active = self.parts[0]
        bpy.ops.object.join()
        ob = bpy.context.active_object
        ob.name = ob.data.name = self.name
        me = ob.data
        box_uv(me)
        if unit:
            me.transform(Matrix.Diagonal((1 / unit[0], 1 / unit[1], 1 / unit[2], 1)))
        return ob


# ---- walls: 2 m wide, 3.4 m high, origin at the floor on the wall face; nothing sticks out past 8 cm
def _wall_base(p):
    p.box((0, -0.030, 0.09), (2.0, 0.060, 0.18), "pbr_rubber", 0.012)
    for s in (-1, 1):
        x = s * 0.5
        p.box((x, -0.020, 0.655), (0.975, 0.040, 0.87), "pbr_painted_metal", 0.012, 3)
        p.box((x, -0.044, 0.655), (0.80, 0.012, 0.69), "pbr_painted_metal", 0.005)
        p.bolts([(x + i * 0.445, -0.040, 0.655 + j * 0.39) for i in (-1, 1) for j in (-1, 1)])
    p.box((0, -0.034, 1.15), (2.0, 0.068, 0.085), "pbr_metal.dark", 0.010)
    p.box((0, -0.069, 1.15), (2.0, 0.004, 0.022), "pbr_painted_metal.orange", 0.001, 1)
    for s in (-1, 1):
        p.box((s * 0.965, -0.024, 2.17), (0.07, 0.048, 1.95), "pbr_metal.dark", 0.008)
        p.bolts([(s * 0.965, -0.048, z) for z in (1.35, 2.1, 2.95)], 0.010)
    p.box((0, -0.036, 3.27), (2.0, 0.072, 0.26), "pbr_painted_metal.dark", 0.012)


def wall_a():
    p = Piece("kit_wall_a")
    _wall_base(p)
    for z, r in ((3.06, 0.022), (2.99, 0.016), (2.945, 0.016)):
        p.cyl((-1.0, -0.040, z), (1.0, -0.040, z), r, "pbr_metal", n=14)
    for x in (-0.6, 0.6):
        p.box((x, -0.034, 3.0), (0.045, 0.066, 0.20), "pbr_metal.dark", 0.005)
    return p.build()


def wall_narrow():
    p = Piece("kit_wall_narrow")  # 1 m wide filler for short runs
    p.box((0, -0.030, 0.09), (1.0, 0.060, 0.18), "pbr_rubber", 0.012)
    p.box((0, -0.020, 0.655), (0.975, 0.040, 0.87), "pbr_painted_metal", 0.012, 3)
    p.box((0, -0.044, 0.655), (0.80, 0.012, 0.69), "pbr_painted_metal", 0.005)
    p.bolts([(i * 0.445, -0.040, 0.655 + j * 0.39) for i in (-1, 1) for j in (-1, 1)])
    p.box((0, -0.034, 1.15), (1.0, 0.068, 0.085), "pbr_metal.dark", 0.010)
    p.box((0, -0.069, 1.15), (1.0, 0.004, 0.022), "pbr_painted_metal.orange", 0.001, 1)
    for s in (-1, 1):
        p.box((s * 0.465, -0.024, 2.17), (0.07, 0.048, 1.95), "pbr_metal.dark", 0.008)
    p.box((0, -0.036, 3.27), (1.0, 0.072, 0.26), "pbr_painted_metal.dark", 0.012)
    return p.build()


def wall_b():
    p = Piece("kit_wall_b")
    _wall_base(p)
    p.box((0, -0.018, 2.15), (1.50, 0.036, 1.10), "pbr_painted_metal", 0.012, 3)
    p.box((0, -0.030, 2.15), (1.22, 0.030, 0.82), "pbr_painted_metal.dark", 0.006)
    from mathutils import Euler
    for i in range(9):
        p.box((0, -0.050, 1.81 + i * 0.085), (1.14, 0.050, 0.008), "pbr_metal", 0.002, 1, Euler((math.radians(38), 0, 0)).to_matrix())
    p.bolts([(i * 0.69, -0.036, 2.15 + j * 0.49) for i in (-1, 1) for j in (-1, 0, 1)])
    return p.build()


def wall_light():
    p = Piece("kit_wall_light")
    _wall_base(p)
    p.box((0, -0.026, 2.15), (0.34, 0.052, 1.60), "pbr_painted_metal.dark", 0.014, 3)
    p.box((0, -0.054, 2.15), (0.09, 0.014, 1.36), "emit_white", 0.005)
    for s in (-1, 1):
        p.box((s * 0.075, -0.060, 2.15), (0.018, 0.034, 1.44), "pbr_metal", 0.004)
    p.bolts([(i * 0.135, -0.052, 2.15 + j * 0.74) for i in (-1, 1) for j in (-1, 1)], 0.010)
    return p.build()


# ---- ceiling: 2 x 2 m, origin at the panel's underside, structure hangs down 0.26 m
def ceiling():
    p = Piece("kit_ceiling")
    p.box((0, 0, 0.04), (2.0, 2.0, 0.08), "pbr_corrugated", 0.0)
    for y in (-0.93, 0.93):
        p.box((0, y, -0.02), (2.0, 0.14, 0.02), "pbr_painted_metal.dark", 0.004)
        p.box((0, y, -0.12), (2.0, 0.018, 0.20), "pbr_painted_metal.dark", 0.0)
        p.box((0, y, -0.23), (2.0, 0.14, 0.02), "pbr_painted_metal.dark", 0.004)
    p.cyl((-1, 0.45, -0.12), (1, 0.45, -0.12), 0.055, "pbr_metal", n=18)
    p.cyl((-1, 0.62, -0.09), (1, 0.62, -0.09), 0.025, "pbr_painted_metal.orange", n=14)
    p.box((0, 0.52, -0.03), (0.05, 0.34, 0.06), "pbr_metal.dark", 0.004)
    p.ring((0, 0.45, -0.12), (1, 0, 0), 0.060, 0.010, "pbr_metal.dark", 24, 8)
    return p.build()


def ceiling_light():
    p = Piece("kit_ceiling_light")
    p.box((0, 0, 0.0), (1.50, 0.34, 0.09), "pbr_painted_metal.dark", 0.016, 3)
    p.box((0, 0, -0.047), (1.38, 0.20, 0.012), "emit_white", 0.004)
    for s in (-1, 1):
        p.box((0, s * 0.13, -0.055), (1.44, 0.022, 0.034), "pbr_metal", 0.004)
        p.cyl((s * 0.6, 0, 0.04), (s * 0.6, 0, 0.42), 0.010, "pbr_metal", n=10)
    return p.build()


def skylight():
    p = Piece("kit_skylight")  # 2 x 2 m open grille; the sun shines through the gaps
    for s in (-1, 1):
        p.box((s * 0.95, 0, -0.04), (0.10, 2.0, 0.24), "pbr_painted_metal.dark", 0.010)
        p.box((0, s * 0.95, -0.04), (1.8, 0.10, 0.24), "pbr_painted_metal.dark", 0.010)
    for i in (-1, 0, 1):
        p.box((i * 0.45, 0, 0.0), (0.045, 1.8, 0.10), "pbr_metal.dark", 0.006)
    p.box((0, 0, 0.0), (1.8, 0.045, 0.08), "pbr_metal.dark", 0.006)
    return p.build()


# ---- door frame for a 2.2 x 2.5 m opening, wrapped round a 0.4 m thick wall (centred on it)
def door_frame():
    p = Piece("kit_door_frame")
    for s in (-1, 1):
        p.box((s * 1.20, 0, 1.33), (0.24, 0.56, 2.66), "pbr_painted_metal.dark", 0.020, 3)
        for f in (-1, 1):
            p.box((s * 1.20, f * 0.283, 1.33), (0.13, 0.016, 2.30), "pbr_metal", 0.005)
            p.box((s * 1.20, f * 0.293, 1.95), (0.035, 0.010, 0.60), "emit_white", 0.003, 1)
    p.box((0, 0, 2.66), (2.64, 0.58, 0.30), "pbr_painted_metal.dark", 0.020, 3)
    for f in (-1, 1):
        p.box((0, f * 0.294, 2.66), (1.90, 0.014, 0.16), "pbr_hazard", 0.004, 1)
        for x in (-1.1, 1.1):
            p.cyl((x, f * 0.285, 2.66), (x, f * 0.305, 2.66), 0.035, "pbr_metal", n=6, bevel=0.004)
    p.box((0, 0, 0.008), (2.2, 0.58, 0.016), "pbr_diamond_plate", 0.004, 1)
    return p.build()


def door():
    p = Piece("door")  # real size 2.2 x 0.32 x 2.5 -> unit
    p.box((0, 0, 0), (2.2, 0.20, 2.5), "pbr_painted_metal.dark", 0.010)
    for f in (-1, 1):
        for s in (-1, 1):
            x = s * 0.545
            p.box((x, f * 0.115, 0.62), (1.05, 0.05, 1.18), "pbr_painted_metal.state", 0.022, 3)
            p.box((x, f * 0.115, -0.66), (1.05, 0.05, 1.12), "pbr_painted_metal.state", 0.022, 3)
            p.box((x, f * 0.142, 0.62), (0.74, 0.022, 0.84), "pbr_painted_metal.state", 0.010)
            p.box((x, f * 0.140, -0.98), (0.96, 0.018, 0.34), "pbr_hazard", 0.004, 1)
        p.box((0, f * 0.135, -0.02), (2.12, 0.05, 0.12), "pbr_metal.dark", 0.010)
        p.box((0, f * 0.140, -0.02), (0.34, 0.064, 0.30), "pbr_metal", 0.016, 3)  # stands proud of the crossbar
        p.box((0, f * 0.173, -0.02), (0.18, 0.006, 0.05), "emit_red", 0.002, 1)
    return p.build((2.2, 0.32, 2.5))


# ---- cargo crate, 0.8 m real size -> unit; reads the same from all six sides
def crate():
    p = Piece("crate")
    p.box((0, 0, 0), (0.72, 0.72, 0.72), "pbr_painted_metal.state", 0.010)
    h = 0.4
    for a in (-1, 1):
        for b in (-1, 1):
            e = h - 0.035
            p.box((0, a * e, b * e), (0.66, 0.07, 0.07), "pbr_metal.dark", 0.010)
            p.box((a * e, 0, b * e), (0.07, 0.66, 0.07), "pbr_metal.dark", 0.010)
            p.box((a * e, b * e, 0), (0.07, 0.07, 0.66), "pbr_metal.dark", 0.010)
            for c in (-1, 1):
                q = h - 0.055
                p.box((a * q, b * q, c * q), (0.11, 0.11, 0.11), "pbr_rubber", 0.016, 3)
    for s in (-1, 1):
        for off, sz in (((s * 0.372, 0, 0), (0.024, 0.44, 0.44)), ((0, s * 0.372, 0), (0.44, 0.024, 0.44)), ((0, 0, s * 0.372), (0.44, 0.44, 0.024))):
            p.box(off, sz, "pbr_painted_metal.state", 0.010)
        p.box((0, s * 0.386, 0.10), (0.24, 0.018, 0.035), "pbr_metal", 0.006)
        p.box((s * 0.386, 0, 0.10), (0.018, 0.24, 0.035), "pbr_metal", 0.006)
    return p.build((0.8, 0.8, 0.8))


# ---- gravity gauntlet viewmodel: points along Blender +Y (engine -Z), 0.07 behind to 0.41 ahead
def glove():
    p = Piece("glove")
    p.cyl((0, -0.07, 0), (0, 0.05, 0), 0.066, "pbr_rubber", 0.060, 36, 0.006)
    # the suit sleeve runs back past the camera, so the cuff never shows an open end
    p.cyl((0, -0.62, -0.02), (0, -0.05, 0), 0.078, "pbr_wall_plaster.suit", 0.056, 36)
    for i, y in enumerate((-0.11, -0.17, -0.24, -0.32)):
        p.ring((0, y, -0.001 * i), (0, 1, 0), 0.0585 + 0.0022 * i, 0.0045, "pbr_wall_plaster.suit", 36, 8)
    p.ring((0, -0.078, 0), (0, 1, 0), 0.0635, 0.006, "pbr_metal", 36, 8)
    p.cyl((0, 0.04, 0), (0, 0.24, 0), 0.055, "pbr_painted_metal.dark", 0.050, 36, 0.006)
    for y in (-0.045, -0.02, 0.005):
        p.ring((0, y, 0), (0, 1, 0), 0.0655, 0.005, "pbr_rubber", 36, 8)
    for k in range(3):  # three armour shells round the forearm
        a = math.radians(90 + k * 120)
        rot = Matrix.Rotation(a - math.radians(90), 3, "Y").transposed()
        c = Vector((math.cos(a) * 0.058, 0.14, math.sin(a) * 0.058))
        p.box(c, (0.074, 0.17, 0.020), "pbr_painted_metal.state", 0.008, 3, rot)
        p.box(c * 1.0 + Vector((math.cos(a) * 0.012, 0.0, math.sin(a) * 0.012)), (0.030, 0.11, 0.008), "pbr_metal.dark", 0.003, 2, rot)
    p.cyl((0, 0.235, 0), (0, 0.285, 0), 0.062, "pbr_metal", 0.068, 40, 0.005)
    p.ring((0, 0.262, 0), (0, 1, 0), 0.0665, 0.0055, "emit_cyan", 48, 10)
    p.cyl((0, 0.280, 0), (0, 0.315, 0), 0.050, "pbr_metal.dark", 0.036, 36, 0.004)
    p.cyl((0, 0.312, 0), (0, 0.322, 0), 0.027, "emit_cyan", 0.022, 32, 0.002)
    for k in range(3):  # prongs that frame the emitter
        a = math.radians(30 + k * 120)
        d = Vector((math.cos(a), 0, math.sin(a)))
        rot = Matrix.Rotation(a - math.radians(90), 3, "Y").transposed()
        p.box(d * 0.060 + Vector((0, 0.320, 0)), (0.024, 0.080, 0.018), "pbr_metal", 0.005, 3, rot)
        p.box(d * 0.053 + Vector((0, 0.378, 0)), (0.018, 0.060, 0.013), "pbr_painted_metal.state", 0.004, 3, rot)
    for s in (-1, 1):
        p.cyl((s * 0.050, 0.02, 0.040), (s * 0.052, 0.25, 0.038), 0.0065, "pbr_rubber", n=12)
    return p.build()


# ---- floor: 2 x 2 m slabs whose bevelled joints catch the light; the top sits 6 mm over the collider
def floor_tile():
    p = Piece("kit_floor_tile")
    p.box((0, 0, -0.012), (1.992, 1.992, 0.036), "pbr_floor_concrete", 0.007, 2)
    return p.build()


def floor_hazard():
    p = Piece("kit_floor_hazard")  # painted threshold strip, 2 x 0.3 m
    p.box((0, 0, 0.0065), (2.0, 0.30, 0.004), "pbr_hazard", 0.0)
    return p.build()


def floor_grate():
    p = Piece("kit_floor_grate")  # drain channel, 2 x 0.4 m
    p.box((0, 0, 0.004), (2.0, 0.36, 0.006), "pbr_rubber", 0.0)
    for s in (-1, 1):
        p.box((0, s * 0.18, 0.010), (2.0, 0.04, 0.020), "pbr_metal.dark", 0.004)
    for i in range(25):
        p.box((-0.96 + i * 0.08, 0, 0.012), (0.022, 0.33, 0.012), "pbr_metal", 0.003, 1)
    return p.build()


# ---- pressure plate, real size 1.4 x 1.4 x 0.1 -> unit
def plate():
    p = Piece("plate")
    p.box((0, 0, -0.015), (1.4, 1.4, 0.07), "pbr_metal.dark", 0.012)
    p.box((0, 0, 0.026), (1.22, 1.22, 0.036), "pbr_painted_metal.state", 0.012, 3)
    p.box((0, 0, 0.043), (0.96, 0.96, 0.008), "pbr_diamond_plate", 0.003, 1)
    for x in (-1, 1):
        for y in (-1, 1):
            p.cyl((x * 0.645, y * 0.645, 0.018), (x * 0.645, y * 0.645, 0.030), 0.024, "pbr_metal", n=6, bevel=0.003)
    p.parts[-1].data.update()
    return p.build((1.4, 1.4, 0.1))


# ---- moving platforms, pedestals, rail and floor markers: unit bounds, the ".state" parts take the colour
def platform():  # real size 2.6 x 2.4 x 0.3
    p = Piece("kit_platform")
    for s in (-1, 1):
        p.box((s * 1.25, 0, 0), (0.10, 2.4, 0.30), "pbr_painted_metal.state", 0.012, 3)
        p.box((0, s * 1.15, 0), (2.4, 0.10, 0.30), "pbr_painted_metal.state", 0.012, 3)
        p.box((s * 0.62, 0, -0.04), (0.10, 2.2, 0.16), "pbr_metal.dark", 0.008)
    p.box((0, 0, 0.110), (2.42, 2.22, 0.05), "pbr_diamond_plate", 0.004, 1)
    p.box((0, 0, 0.138), (2.44, 0.14, 0.006), "pbr_hazard", 0.0)
    for x in (-1, 1):
        for y in (-1, 1):
            p.box((x * 1.218, y * 1.118, 0.0), (0.18, 0.18, 0.312), "pbr_metal.dark", 0.012, 2)
            p.cyl((x * 1.21, y * 1.11, 0.148), (x * 1.21, y * 1.11, 0.150), 0.03, "pbr_metal", n=6)
    return p.build((2.6, 2.4, 0.30))


def pedestal():  # 1 x 1 x 1
    p = Piece("kit_pedestal")
    p.box((0, 0, -0.44), (1.0, 1.0, 0.12), "pbr_metal.dark", 0.014, 3)
    p.box((0, 0, 0.0), (0.86, 0.86, 0.80), "pbr_painted_metal", 0.016, 3)
    p.box((0, 0, 0.45), (1.0, 1.0, 0.10), "pbr_metal.dark", 0.014, 3)
    p.box((0, 0, 0.500), (0.84, 0.84, 0.008), "pbr_diamond_plate", 0.0)
    for s in (-1, 1):
        for a in (0, 1):
            c = (s * 0.436, 0, 0.0) if a else (0, s * 0.436, 0.0)
            d = (0.014, 0.60, 0.52) if a else (0.60, 0.014, 0.52)
            p.box(c, d, "pbr_painted_metal.dark", 0.006)
        for t in (-1, 1):
            p.box((s * 0.44, t * 0.44, 0), (0.09, 0.09, 0.80), "pbr_metal.dark", 0.010)
    return p.build()


def rail():  # firing rail, real size 7.0 x 0.3 x 1.1
    p = Piece("kit_rail")
    p.box((0, 0, -0.51), (7.0, 0.28, 0.08), "pbr_metal.dark", 0.012)
    p.box((0, 0, 0.50), (7.0, 0.30, 0.10), "pbr_painted_metal.orange", 0.020, 3)
    for i in range(6):
        x = -3.4 + i * 1.36
        p.box((x, 0, 0), (0.10, 0.18, 0.96), "pbr_metal.dark", 0.012)
        if i < 5:
            p.box((x + 0.68, 0, -0.02), (1.18, 0.05, 0.80), "pbr_painted_metal", 0.012, 3)
            p.box((x + 0.68, 0, -0.02), (0.98, 0.075, 0.60), "pbr_painted_metal.dark", 0.008)
    return p.build((7.0, 0.3, 1.1))


def pad():  # floor marker, real size 1.2 x 1.2 x 0.06
    p = Piece("kit_pad")
    p.box((0, 0, -0.008), (1.2, 1.2, 0.044), "pbr_metal.dark", 0.010)
    p.box((0, 0, 0.018), (1.06, 1.06, 0.012), "pbr_painted_metal.dark", 0.004)
    p.ring((0, 0, 0.020), (0, 0, 1), 0.40, 0.018, "pbr_painted_metal.state", 48, 8)
    for k in range(4):
        a = math.radians(45 + 90 * k)
        p.box((math.cos(a) * 0.62, math.sin(a) * 0.62, 0.022), (0.20, 0.06, 0.014), "pbr_painted_metal.state", 0.003, 1,
              Matrix.Rotation(a, 3, "Z"))
    p.cyl((0, 0, 0.018), (0, 0, 0.028), 0.10, "pbr_painted_metal.state", n=32, bevel=0.003)
    return p.build((1.2, 1.2, 0.06))


def cabinet():  # control cabinet, 0.9 x 0.36 x 2.0; its back is the wall face, it stands out toward -Y (engine +Z)
    p = Piece("kit_cabinet")
    p.box((0, -0.18, 0.05), (0.86, 0.32, 0.10), "pbr_painted_metal.dark", 0.008)
    p.box((0, -0.18, 1.04), (0.90, 0.36, 1.88), "pbr_painted_metal", 0.022, 3)
    p.box((0, -0.18, 1.99), (0.94, 0.40, 0.05), "pbr_painted_metal.dark", 0.012)
    for s in (-1, 1):
        p.box((s * 0.215, -0.366, 1.02), (0.415, 0.020, 1.72), "pbr_painted_metal", 0.010, 3)
        for i in range(6):
            p.box((s * 0.215, -0.380, 0.30 + i * 0.045), (0.28, 0.012, 0.014), "pbr_painted_metal.dark", 0.0)
        p.box((s * 0.045, -0.385, 1.05), (0.022, 0.030, 0.17), "pbr_metal", 0.005)
        for z in (0.35, 1.0, 1.65):
            p.cyl((s * 0.435, -0.372, z - 0.05), (s * 0.435, -0.372, z + 0.05), 0.012, "pbr_metal.dark", n=10)
    p.box((-0.215, -0.380, 1.58), (0.27, 0.016, 0.17), "pbr_painted_metal.dark", 0.006)
    p.box((0.215, -0.380, 1.62), (0.20, 0.012, 0.11), "pbr_hazard", 0.0)
    for i in range(3):
        p.cyl((-0.30 + i * 0.085, -0.388, 1.58), (-0.30 + i * 0.085, -0.398, 1.58), 0.020, "pbr_metal", n=14)
        p.cyl((-0.30 + i * 0.085, -0.396, 1.58), (-0.30 + i * 0.085, -0.404, 1.58), 0.013, "emit_amber", n=12)
    for x in (-0.28, -0.14, 0.02):  # conduits up the wall
        p.cyl((x, -0.10, 2.0), (x, -0.10, 3.42), 0.026, "pbr_metal", n=14)
        p.cyl((x, -0.10, 2.01), (x, -0.10, 2.06), 0.040, "pbr_metal.dark", n=14)
        p.box((x, -0.06, 2.85), (0.09, 0.10, 0.03), "pbr_metal.dark", 0.004)
    return p.build()


def riser():  # pipes from floor to ceiling, 0.8 wide; back on the wall face, toward -Y (engine +Z)
    p = Piece("kit_riser")
    p.box((0, -0.17, 0.06), (0.84, 0.34, 0.12), "pbr_floor_concrete", 0.018, 2)
    for x, r, mat in ((-0.26, 0.105, "pbr_painted_metal"), (0.04, 0.075, "pbr_metal"), (0.27, 0.060, "pbr_painted_metal.orange")):
        y = -0.06 - r
        p.cyl((x, y, 0.10), (x, y, 3.42), r, mat, n=22)
        for z in (0.16, 1.62, 3.05):
            p.cyl((x, y, z - 0.03), (x, y, z + 0.03), r + 0.030, "pbr_metal.dark", n=22)
            for k in range(6):
                a = math.radians(60 * k + 15)
                p.cyl((x + math.cos(a) * (r + 0.016), y + math.sin(a) * (r + 0.016), z - 0.042), (x + math.cos(a) * (r + 0.016), y + math.sin(a) * (r + 0.016), z + 0.042), 0.008, "pbr_metal", n=6)
    for z in (0.95, 2.35):
        p.box((0, -0.030, z), (0.86, 0.05, 0.06), "pbr_metal.dark", 0.008)
    p.cyl((0.04, -0.20, 1.18), (0.04, -0.33, 1.18), 0.016, "pbr_metal", n=10)
    p.ring((0.04, -0.33, 1.18), (0, 1, 0), 0.105, 0.012, "pbr_painted_metal.orange", 28, 8)
    for k in range(3):
        a = math.radians(60 * k)
        p.cyl((0.04 - 0.105 * math.cos(a), -0.33, 1.18 - 0.105 * math.sin(a)), (0.04 + 0.105 * math.cos(a), -0.33, 1.18 + 0.105 * math.sin(a)), 0.008, "pbr_painted_metal.orange", n=8)
    p.cyl((-0.26, -0.27, 1.38), (-0.26, -0.29, 1.38), 0.060, "pbr_metal.dark", n=24)  # a gauge
    p.cyl((-0.26, -0.288, 1.38), (-0.26, -0.294, 1.38), 0.050, "emit_dial", n=24)
    p.box((-0.253, -0.297, 1.392), (0.006, 0.002, 0.045), "pbr_painted_metal.dark", 0.0)
    return p.build()


PIECES = dict(cabinet=cabinet, riser=riser, platform=platform, pedestal=pedestal, rail=rail, pad=pad, wall_a=wall_a, wall_narrow=wall_narrow, wall_b=wall_b, wall_light=wall_light, ceiling=ceiling, ceiling_light=ceiling_light,
              skylight=skylight, door_frame=door_frame, door=door, crate=crate, glove=glove,
              floor_tile=floor_tile, floor_hazard=floor_hazard, floor_grate=floor_grate, plate=plate)


def export(ob, path):
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_yup=True,
                              export_apply=False, export_tangents=False, export_animations=False)


def main(out, names):
    os.makedirs(out, exist_ok=True)
    rows = []
    for i, n in enumerate(names or PIECES):
        ob = PIECES[n]()
        ob.data.calc_loop_triangles()
        path = os.path.join(out, ob.name + ".glb")
        export(ob, path)
        rows.append({"piece": ob.name, "tris": len(ob.data.loop_triangles), "kb": os.path.getsize(path) // 1024,
                     "dims": [round(v, 3) for v in ob.dimensions]})
        ob.location = ((i % 5) * 3.2, (i // 5) * 4.0, 0)  # lay out for a look in the viewport
    return rows


if __name__ == "__main__" and "--" in sys.argv:
    argv = sys.argv[sys.argv.index("--") + 1:]
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete()
    for r in main(argv[0], argv[1:]):
        print("KIT", r)
