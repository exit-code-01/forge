"""Shared parts of the foresters' builder (build_foes.py): worn-machine geometry, the rig,
clips as curves in model axes, the loose pieces and the preview frames.

Coordinates as everywhere here: Z up, facing -Y, left is +X, metres, degrees. All bones point
up with roll 0, so a pose turn is given about the model's own axes: rot(pitch, yaw, roll),
pitch + is nose down, yaw + is to the machine's left.
"""
import math
import os
import random
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector, noise

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
MODELS = os.path.join(ROOT, "assets", "models")
sys.path.insert(0, HERE)
import build_kit as kit  # noqa: E402
import body_anim as A  # noqa: E402

FPS = 30
rot = A.rot

kit.MATS.update({  # colour, roughness, metallic, metres per texture repeat, emission
    "pbr_painted_metal.olive": ((0.27, 0.30, 0.19), 0.55, 0.1, 1.7, None),
    "dirt": ((0.19, 0.14, 0.09), 0.95, 0.0, 1.0, None),
    "dirt_dark": ((0.10, 0.075, 0.05), 0.95, 0.0, 1.0, None),
    "end_rust": ((0.30, 0.13, 0.055), 0.85, 0.3, 1.1, None),
    "end_chalk": ((0.66, 0.65, 0.57), 1.0, 0.0, 1.0, None),
    "end_wood": ((0.45, 0.30, 0.15), 0.9, 0.0, 0.6, None),
    "bram_cable": ((0.27, 0.26, 0.25), 0.5, 0.9, 0.35, None),
    "bram_lens": ((0.03, 0.035, 0.04), 0.15, 0.0, 1.0, None),
    # ".state": the entity's emissive reaches only this strip, not the whole machine
    "foe_glow.state": ((0.75, 0.82, 0.90), 0.4, 0.0, 1.0, (0.55, 0.66, 0.85)),
})
OLIVE, ORANGE, BLACK = "pbr_painted_metal.olive", "pbr_painted_metal.orange", "pbr_painted_metal.dark"
STEEL, IRON, RUBBER, HAZ = "pbr_metal", "pbr_metal.dark", "pbr_rubber", "pbr_hazard"
MUD, MUD2, RUST, CHALK, WOOD = "dirt", "dirt_dark", "end_rust", "end_chalk", "end_wood"
CABLE, LENS, GLOW = "bram_cable", "bram_lens", "foe_glow.state"


def V(*a):
    return Vector(a)


def mirror_x(p):
    return Vector((-p[0], p[1], p[2]))


# ---- geometry -----------------------------------------------------------------
class Build:
    def __init__(self, name, seed=3):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.context.scene.render.fps = FPS
        self.P = kit.Piece(name)
        self.P.hair = 0.0004
        self.bones = []
        self.rng = random.Random(seed)

    def on(self, bone):
        """Everything added since the last call moves with this bone."""
        self.bones.extend([bone] * (len(self.P.parts) - len(self.bones)))

    def box(self, c, s, mat, bevel=0.006, r=None, seg=1):
        return self.P.box(tuple(c), s, mat, bevel, seg, r)

    def cyl(self, a, b, r, mat, r2=None, n=12, bevel=0.0):
        ob = self.P.cyl(a, b, r, mat, r2, n, bevel, 1)
        ob.data.set_sharp_from_angle(angle=math.radians(40))
        return ob

    def ring(self, c, axis, R, r, mat, n=16, m=6):
        return self.P.ring(tuple(c), tuple(axis), R, r, mat, n, m)

    def mesh(self, verts, faces, mat, bevel=0.0, flat=False):
        me = bpy.data.meshes.new("m")
        me.from_pydata([tuple(v) for v in verts], [], faces)
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(me)
        bm.free()
        ob = bpy.data.objects.new("m", me)
        bpy.context.scene.collection.objects.link(ob)
        bpy.context.view_layer.objects.active = ob
        self.P._finish(ob, mat, bevel, 1)
        me.set_sharp_from_angle(angle=math.radians(10 if flat else 38))
        return ob

    def hull(self, pts, mat, bevel=0.008):
        """The smallest solid round the points: cast housings, hoods, guards."""
        bm = bmesh.new()
        for p in pts:
            bm.verts.new(tuple(p))
        res = bmesh.ops.convex_hull(bm, input=bm.verts)
        bmesh.ops.delete(bm, geom=[v for v in res["geom_interior"] if isinstance(v, bmesh.types.BMVert)],
                         context="VERTS")
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(1), verts=bm.verts, edges=bm.edges)
        verts = [v.co.copy() for v in bm.verts]
        bm.verts.index_update()
        faces = [[v.index for v in f.verts] for f in bm.faces]
        bm.free()
        return self.mesh(verts, faces, mat, bevel)

    def slab(self, profile, x0, x1, mat, bevel=0.006):
        """A side outline [(y, z)...] given thickness across the machine."""
        n = len(profile)
        verts = [(x, y, z) for x in (x0, x1) for y, z in profile]
        faces = [list(range(n)), list(range(2 * n - 1, n - 1, -1))]
        faces += [[i, (i + 1) % n, (i + 1) % n + n, i + n] for i in range(n)]
        return self.mesh(verts, faces, mat, bevel)

    def plate(self, outline, z0, z1, mat, bevel=0.003):
        """A flat outline [(x, y)...] given height: blades, decks."""
        n = len(outline)
        verts = [(x, y, z) for z in (z0, z1) for x, y in outline]
        faces = [list(range(n - 1, -1, -1)), list(range(n, 2 * n))]
        faces += [[i, (i + 1) % n, (i + 1) % n + n, i + n] for i in range(n)]
        return self.mesh(verts, faces, mat, bevel)

    def beam(self, a, b, side, w, d, mat, bevel=0.008, w2=None, d2=None):
        """A tapered box girder from a to b; w across `side`, d in the other direction."""
        a, b, side = Vector(a), Vector(b), Vector(side)
        u = (b - a).normalized()
        s = (side - u * side.dot(u)).normalized()
        t = u.cross(s)
        w2 = w if w2 is None else w2
        d2 = d if d2 is None else d2
        pts = [p + s * i * ww / 2 + t * j * dd / 2
               for p, ww, dd in ((a, w, d), (b, w2, d2)) for i in (-1, 1) for j in (-1, 1)]
        return self.hull(pts, mat, bevel)

    def tube(self, pts, r, mat, n=5):
        """A hose or cable through points (rounded on the way)."""
        pts = [Vector(p) for p in pts]
        line = []
        for i in range(len(pts) - 1):
            p0, p1, p2, p3 = pts[max(i - 1, 0)], pts[i], pts[i + 1], pts[min(i + 2, len(pts) - 1)]
            for k in range(3):
                u = k / 3
                line.append(0.5 * ((2 * p1) + (-p0 + p2) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u * u
                                   + (-p0 + 3 * p1 - 3 * p2 + p3) * u ** 3))
        line.append(pts[-1])
        verts, faces = [], []
        side = None
        for i, p in enumerate(line):
            d = (line[min(i + 1, len(line) - 1)] - line[max(i - 1, 0)]).normalized()
            side = (d.orthogonal() if side is None else side - d * side.dot(d)).normalized()
            w = d.cross(side)
            for k in range(n):
                a = 2 * math.pi * k / n
                verts.append(p + (side * math.cos(a) + w * math.sin(a)) * r)
            if i:
                for k in range(n):
                    p0, p1 = (i - 1) * n + k, (i - 1) * n + (k + 1) % n
                    faces.append((p0, p1, p1 + n, p0 + n))
        faces += [tuple(range(n))[::-1], tuple(range(len(verts) - n, len(verts)))]
        return self.mesh(verts, faces, mat)

    def pin(self, c, axis, r, w, mat=BLACK, bolts=3):
        """A joint: a housing with a steel pin head and bolts on both faces."""
        c, ax = Vector(c), Vector(axis).normalized()
        self.cyl(c - ax * w / 2, c + ax * w / 2, r, mat, n=14, bevel=0.004)
        side = ax.orthogonal().normalized()
        for s in (-1, 1):
            face = c + ax * s * w / 2
            self.cyl(face, face + ax * s * 0.010, r * 0.48, STEEL, n=8)
            for k in range(bolts):
                at = face + (Matrix.Rotation(2 * math.pi * (k + 0.5) / bolts, 3, ax) @ side) * r * 0.74
                self.cyl(at, at + ax * s * 0.006, r * 0.13, IRON, n=5)

    def ram(self, a, b, r, rod_bone=None, body_bone=None, hose=None):
        """A hydraulic cylinder from a (barrel) to b (rod), with clevis eyes. With bones given,
        barrel and rod go to their own side of the joint."""
        a, b = Vector(a), Vector(b)
        d = (b - a).normalized()
        m = a.lerp(b, 0.62)
        self.cyl(a, m, r, BLACK, n=10)
        self.cyl(a.lerp(m, 0.03), a.lerp(m, 0.14), r * 1.18, IRON, n=10)
        self.cyl(m - d * r * 0.9, m + d * r * 0.3, r * 1.22, IRON, n=10)
        self._eye(a, d, r)
        if body_bone:
            self.on(body_bone)
        self.cyl(a.lerp(b, 0.40), b, r * 0.55, STEEL, n=8)
        self._eye(b, d, r)
        if rod_bone:
            self.on(rod_bone)

    def _eye(self, p, d, r):
        ax = d.orthogonal().normalized()
        if abs(ax.x) < 0.3:
            ax = d.cross(ax).normalized()
        self.cyl(p - ax * r * 1.5, p + ax * r * 1.5, r * 0.85, IRON, n=8)
        self.cyl(p - ax * r * 1.75, p + ax * r * 1.75, r * 0.38, STEEL, n=6)

    # ---- wear -----------------------------------------------------------------
    def chip(self, c, normal, size, mat=RUST, stretch=(1.6, 0.8)):
        """A flake of paint gone: a ragged patch just proud of the face."""
        c, n = Vector(c), Vector(normal).normalized()
        u = n.orthogonal().normalized()
        u = Matrix.Rotation(self.rng.uniform(0, math.pi), 3, n) @ u
        v = n.cross(u)
        pts = []
        for k in range(7):
            a = 2 * math.pi * k / 7
            q = size * self.rng.uniform(0.35, 1.0)
            pts.append(c + n * 0.0016 + u * math.cos(a) * q * stretch[0] + v * math.sin(a) * q * stretch[1])
        me = bpy.data.meshes.new("c")
        me.from_pydata([tuple(p) for p in pts], [], [list(range(7))])
        if me.polygons[0].normal.dot(n) < 0:
            me.flip_normals()
        ob = bpy.data.objects.new("c", me)
        bpy.context.scene.collection.objects.link(ob)
        bpy.context.view_layer.objects.active = ob
        self.P.parts.append(ob)
        ob.data.materials.append(kit.material(mat))

    def chips(self, c, normal, along, across, count, size=0.012):
        """Chips scattered over a face: centre, normal, half extents as vectors."""
        c, along, across = Vector(c), Vector(along), Vector(across)
        for i in range(count):
            edge = self.rng.choice((-1, 1)) * self.rng.uniform(0.65, 0.95)
            a, b = self.rng.uniform(-0.9, 0.9), edge
            if i % 3 == 0:
                a, b = edge, self.rng.uniform(-0.9, 0.9)
            self.chip(c + along * a + across * b, normal, size * self.rng.uniform(0.5, 1.3),
                      STEEL if i % 4 == 0 else RUST)

    def clump(self, c, r, mat=MUD, squash=(1.0, 1.0, 0.55)):
        """A lump of caked mud."""
        c = Vector(c)
        pts = []
        for i in range(10):
            z = 1 - 2 * (i + 0.5) / 10
            a = i * 2.39996
            q = math.sqrt(1 - z * z)
            k = r * self.rng.uniform(0.65, 1.25)
            pts.append(c + Vector((math.cos(a) * q * squash[0], math.sin(a) * q * squash[1], z * squash[2])) * k)
        for p in pts:
            p.z = max(p.z, 0.0005)
        self.hull(pts, mat, 0.0)

    def sawdust(self, c, rx, ry, count, size=0.008):
        c = Vector(c)
        for _ in range(count):
            p = c + Vector((self.rng.uniform(-rx, rx), self.rng.uniform(-ry, ry), 0))
            s = size * self.rng.uniform(0.6, 1.5)
            a = self.rng.uniform(0, 6.3)
            u, v = Vector((math.cos(a), math.sin(a), 0)) * s, Vector((-math.sin(a), math.cos(a), 0)) * s * 0.45
            pts = [p + u, p + v, p - u, p - v, p + Vector((0, 0, s * 0.3))]
            self.mesh(pts, [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4), (3, 2, 1, 0)], WOOD, flat=True)

    def number(self, c, right, up, text, h, mat=CHALK):
        """A stencilled number: seven strokes with the stencil's gaps."""
        c, right, up = Vector(c), Vector(right).normalized(), Vector(up).normalized()
        n = right.cross(up)
        seg = {"a": (0, 1, 1), "g": (0, 0, 1), "d": (0, -1, 1), "f": (-1, 0.5, 0), "b": (1, 0.5, 0),
               "e": (-1, -0.5, 0), "c": (1, -0.5, 0)}
        digits = ["abcdef", "bc", "abged", "abgcd", "fgbc", "afgcd", "afgedc", "abc", "abcdefg", "abcdfg"]
        w, t = h * 0.52, h * 0.13
        x = -(len(text) - 1) * w * 0.78
        for ch in text:
            for s in digits[int(ch)]:
                sx, sy, flat = seg[s]
                mid = c + right * (x + sx * w / 2) + up * (sy * h / 2)
                du = right * (w * 0.36) if flat else right * (t / 2)
                dv = up * (t / 2) if flat else up * (h * 0.19)
                pts = [mid - du - dv, mid + du - dv, mid + du + dv, mid - du + dv]
                self.mesh([p + n * 0.0018 for p in pts], [(0, 1, 2, 3)], mat)
                ob = self.P.parts[-1]
                if ob.data.polygons[0].normal.dot(n) < 0:
                    ob.data.flip_normals()
            x += w * 1.56

    def shard(self, c, axis, r, count=6):
        """Torn metal at a break: jagged dark teeth round a dark end."""
        c, ax = Vector(c), Vector(axis).normalized()
        u = ax.orthogonal().normalized()
        v = ax.cross(u)
        self.cyl(c - ax * 0.006, c + ax * 0.006, r, "pbr_painted_metal.dark", n=9)
        for k in range(count):
            a = 2 * math.pi * k / count
            d = u * math.cos(a) + v * math.sin(a)
            side = ax.cross(d) * r * 0.34
            tip = c + d * r * self.rng.uniform(0.75, 1.15) + ax * r * self.rng.uniform(0.25, 0.8)
            base = c + d * r * 0.8
            self.mesh([base + side, base - side, base - d * r * 0.25, tip],
                      [(0, 1, 2), (0, 3, 1), (1, 3, 2), (2, 3, 0)], IRON, flat=True)

    # ---- joining --------------------------------------------------------------
    def bake_parts(self):
        assert len(self.P.parts) == len(self.bones), "parts without a bone: %d" % (len(self.P.parts) - len(self.bones))
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        for ob, bone in zip(self.P.parts, self.bones):
            me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
            ob.modifiers.clear()
            ob.data = me
            ob.vertex_groups.clear()
            ob.vertex_groups.new(name=bone).add(range(len(me.vertices)), 1.0, "REPLACE")


def join(objs, name):
    bpy.ops.object.select_all(action="DESELECT")
    for ob in objs:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    ob = bpy.context.active_object
    ob.name = ob.data.name = name
    kit.box_uv(ob.data)
    return ob


def tri_count(me):
    me.calc_loop_triangles()
    return len(me.loop_triangles)


# ---- rig ------------------------------------------------------------------------
def make_rig(name, mesh, joints, parent):
    arm = bpy.data.armatures.new(name)
    rig = bpy.data.objects.new(name, arm)
    bpy.context.scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    for bone, head in joints.items():
        eb = arm.edit_bones.new(bone)
        eb.head, eb.tail, eb.roll = head, (head[0], head[1], head[2] + 0.1), 0.0
    for bone, p in parent.items():
        arm.edit_bones[bone].parent = arm.edit_bones[p]
    bpy.ops.object.mode_set(mode="OBJECT")
    mesh.parent = rig
    mesh.modifiers.new("Armature", "ARMATURE").object = rig
    for pb in rig.pose.bones:
        pb.rotation_mode = "QUATERNION"
    return rig


def set_pose(rig, turns, offsets):
    """turns: bone -> 3x3 about model axes; offsets: bone -> metres in model axes."""
    for pb in rig.pose.bones:
        Rr = rig.data.bones[pb.name].matrix_local.to_3x3()
        R = turns.get(pb.name, Matrix.Identity(3))
        pb.rotation_quaternion = (Rr.inverted() @ R @ Rr).to_quaternion()
        pb.location = Rr.inverted() @ offsets.get(pb.name, Vector())


# ---- curves ---------------------------------------------------------------------
def ease(kind, u):
    if kind == "l":
        return u
    if kind == "i":  # a ram or a weight getting going
        return u * u * u
    if kind == "o":  # coming to rest
        return 1 - (1 - u) ** 3
    if kind == "b":  # past the mark and back
        k = 1.9
        return 1 + (k + 1) * (u - 1) ** 3 + k * (u - 1) ** 2
    return u * u * (3 - 2 * u)


def track(t, keys):
    """keys: [(time, value or tuple, ease into this key)], value held outside."""
    if t <= keys[0][0]:
        return keys[0][1]
    for (t0, a, *_), (t1, b, *e) in zip(keys, keys[1:]):
        if t <= t1:
            u = ease(e[0] if e else "s", (t - t0) / (t1 - t0))
            if isinstance(a, tuple):
                return tuple(x + (y - x) * u for x, y in zip(a, b))
            return a + (b - a) * u
    return keys[-1][1]


def shudder(t, t0, amp, hz=11.0, die=13.0):
    """The ring of a hydraulic coming to a stop: two or three frames of it."""
    if t <= t0:
        return 0.0
    return amp * math.sin(2 * math.pi * hz * (t - t0)) * math.exp(-die * (t - t0))


def wave(t, period, phase=0.0):
    return math.sin(2 * math.pi * (t / period + phase))


class Clip:
    def __init__(self, name, length, fn, loop=False):
        self.name, self.len, self.fn, self.loop = name, length, fn, loop
        self.frames = round(length * FPS)

    def pose(self, t):
        """fn gives {bone: (pitch, yaw, roll[, dx, dy, dz])}."""
        turns, offs = {}, {}
        for bone, v in self.fn(t).items():
            turns[bone] = rot(v[0], v[1], v[2])
            if len(v) > 3:
                offs[bone] = Vector(v[3:6])
        return turns, offs


def write_clips(rig, clips, frozen):
    """Every bone keyed on every frame; `frozen` bones (the legs) stay in rest pose."""
    for clip in clips:
        rig.animation_data_create()
        ad = rig.animation_data
        ad.action = None
        prev = {}
        for f in range(clip.frames + 1):
            turns, offs = clip.pose(0.0 if clip.loop and f == clip.frames else f / FPS)
            assert not set(turns) & set(frozen), "a clip keys a leg"
            set_pose(rig, turns, offs)
            for pb in rig.pose.bones:
                q = pb.rotation_quaternion.copy()
                if pb.name in prev:
                    q.make_compatible(prev[pb.name])
                    pb.rotation_quaternion = q
                prev[pb.name] = q
                pb.keyframe_insert("rotation_quaternion", frame=f)
                pb.keyframe_insert("location", frame=f)
        act = ad.action
        act.name = clip.name
        trk = ad.nla_tracks.new()
        trk.name = clip.name
        trk.strips.new(clip.name, 0, act)
        trk.mute = True
        ad.action = None
    set_pose(rig, {}, {})
    bpy.context.scene.frame_set(0)


def export_skinned(path):
    bpy.ops.export_scene.gltf(
        filepath=os.path.normpath(path), export_format="GLB", export_yup=True, export_apply=False,
        export_skins=True, export_animations=True, export_animation_mode="NLA_TRACKS",
        export_force_sampling=True, export_frame_range=False, export_cameras=False, export_lights=False,
        export_optimize_animation_size=False, export_materials="EXPORT", export_normals=True, export_texcoords=True)


def export_static(ob, path):
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.export_scene.gltf(filepath=os.path.normpath(path), export_format="GLB", use_selection=True,
                              export_yup=True, export_apply=False, export_animations=False, export_tangents=False)


# ---- pieces -----------------------------------------------------------------------
def make_piece(b, name, bones, shards):
    """A loose piece from the parts of some bones (baked), exported with its origin in the middle.
    Returns (centre in model space, half extents, triangles)."""
    copies = []
    for ob, bone in zip(b.P.parts, b.bones):
        if bone in bones:
            c = ob.copy()
            c.data = ob.data.copy()
            bpy.context.scene.collection.objects.link(c)
            copies.append(c)
    mark = len(b.P.parts)
    for c, axis, r in shards:
        b.shard(c, axis, r)
    torn = b.P.parts[mark:]
    del b.P.parts[mark:]
    dg = bpy.context.evaluated_depsgraph_get()
    for ob in torn:
        me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
        ob.modifiers.clear()
        ob.data = me
    ob = join(copies + torn, name)
    ob.vertex_groups.clear()
    co = [v.co for v in ob.data.vertices]
    lo = Vector([min(v[i] for v in co) for i in range(3)])
    hi = Vector([max(v[i] for v in co) for i in range(3)])
    mid = (lo + hi) / 2
    ob.data.transform(Matrix.Translation(-mid))
    export_static(ob, os.path.join(MODELS, name + ".glb"))
    tris = tri_count(ob.data)
    bpy.data.objects.remove(ob)
    return mid, (hi - lo) / 2, tris


def extent(b, bones):
    """Centre and half extents of what some bones carry (baked parts)."""
    co = [v.co for ob, bone in zip(b.P.parts, b.bones) if bone in bones for v in ob.data.vertices]
    lo = Vector([min(v[i] for v in co) for i in range(3)])
    hi = Vector([max(v[i] for v in co) for i in range(3)])
    return (lo + hi) / 2, (hi - lo) / 2


def parts_row(node, model, node_at, mid, half, density):
    """One entry of foe_parts.lua, in the game's axes (Blender x, z, -y)."""
    d = mid - Vector(node_at)
    return ('        { node = "%s", model = "%s", offset = vec3(%.3f, %.3f, %.3f), half = vec3(%.3f, %.3f, %.3f), '
            'density = %d },\n' % (node, model, d.x, d.z, -d.y, half.x, half.z, half.y, density))


# ---- preview ----------------------------------------------------------------------
def plant_legs(rig, clip, t, legs):
    """For the preview only: the pose of the clip with the feet kept on the ground, as the game
    keeps them. legs: [(upper, lower, foot)] parented to body."""
    turns, offs = clip.pose(t)
    bones = rig.data.bones
    Rb = turns.get("body", Matrix.Identity(3))
    at = bones["body"].head_local + offs.get("body", Vector())
    for upper, lower, foot in legs:
        hip0, knee0, ank0 = (bones[n].head_local.copy() for n in (upper, lower, foot))
        hip = at + Rb @ (hip0 - bones["body"].head_local)
        pole0 = knee0 - (hip0 + ank0) / 2
        knee, end = A.two_bone(hip, ank0, (knee0 - hip0).length, (ank0 - knee0).length, Rb @ pole0)
        n0 = (knee0 - hip0).cross(ank0 - knee0).normalized()
        n1 = (knee - hip).cross(end - knee).normalized()
        Wu = A.turn_between(knee0 - hip0, n0, knee - hip, n1)
        Wl = A.turn_between(ank0 - knee0, n0, end - knee, n1)
        turns[upper] = Rb.inverted() @ Wu
        turns[lower] = Wu.inverted() @ Wl
        turns[foot] = Wl.inverted()
    set_pose(rig, turns, offs)


def preview(rig, mesh, clips, legs, out, look, scale, views=None):
    """Eight frames per clip from the side and from three quarters (body_strips.py joins them)."""
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    sh = scene.display.shading
    sh.light, sh.color_type, sh.show_cavity = "STUDIO", "MATERIAL", True
    scene.display.render_aa = "5"
    for m in mesh.data.materials:
        if m.name in kit.MATS:
            m.diffuse_color = (*kit.MATS[m.name][0], 1.0)
    scene.render.resolution_x, scene.render.resolution_y = 260, 320
    scene.render.film_transparent = True
    for x in range(-6, 7):
        me = bpy.data.meshes.new("t")
        y = x * 0.25
        me.from_pydata([(-0.6, y, -0.004), (0.6, y, -0.004), (0.6, y + 0.012, -0.004), (-0.6, y + 0.012, -0.004)],
                       [], [(0, 1, 2, 3)])
        mat = bpy.data.materials.new("t")
        mat.diffuse_color = (0.75, 0.45, 0.1, 1)
        me.materials.append(mat)
        scene.collection.objects.link(bpy.data.objects.new("t", me))
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    scene.collection.objects.link(cam)
    scene.camera = cam
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = scale
    views = views or {"side": V(-1, 0, 0.12), "quarter": V(-0.6, -0.75, 0.38)}
    for clip in clips:
        rig.animation_data.action = None
        for i in range(8):
            t = clip.len * i / (8 if clip.loop else 7)
            plant_legs(rig, clip, t, legs)
            bpy.context.view_layer.update()
            for vn, d in views.items():
                d = d.normalized()
                cam.location = Vector(look) + d * 8
                cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
                scene.render.filepath = os.path.join(out, "%s__%s__%d.png" % (clip.name, vn, i))
                bpy.ops.render.render(write_still=True)
    set_pose(rig, {}, {})


def stills(mesh, out, name, look, scale, size=(800, 700)):
    """A few large views of the model in rest pose, to judge its look."""
    scene = bpy.context.scene
    scene.render.resolution_x, scene.render.resolution_y = size
    cam = scene.camera
    cam.data.ortho_scale = scale
    for vn, d in (("front34", V(-0.6, -0.75, 0.45)), ("back34", V(0.7, 0.7, 0.55)), ("side", V(-1, 0, 0.02)),
                  ("top", V(0, -0.05, 1))):
        d = d.normalized()
        cam.location = Vector(look) + d * 8
        cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = os.path.join(out, "%s_%s.png" % (name, vn))
        bpy.ops.render.render(write_still=True)
