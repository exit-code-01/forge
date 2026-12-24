"""UNIT-7 dying six ways: the spare body (tools/gen_unit.py) cut into shards, one skinned mesh, six clips.

Run:  blender -b --factory-startup -P tools/blender/build_deaths.py -- [--out file.glb] [--preview dir] [--parts]   (project-authored, CC0)

Every shard belongs to exactly one of the 15 anatomical bones and has its own bone under it, rigidly weighted; the
cut faces are `unit_core`, which the game makes glow. The origin of a clip is the point on the ground (lava surface,
hot slabs, catwalk top) under the body. Hit/HitFlat are a real rigid-body crash baked to the bones; the rest is written here.
Blender coordinates below: Z up, the robot faces -Y, its left is +X.
"""
import math
import os
import random
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import build_kit as kit  # noqa: E402
import gen_unit  # noqa: E402

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = os.path.abspath(args[args.index("--out") + 1]) if "--out" in args else os.path.join(HERE, "..", "..", "assets", "models", "unit_dies.glb")
FPS, J, PARENT, D = 30, gen_unit.J, gen_unit.PARENT, math.radians
CORE = "unit_core"
kit.MATS[CORE] = ((0.95, 0.38, 0.06), 0.6, 0.2, 0.5, (0.9, 0.30, 0.04))
# Voronoi cells per part; some whole primitives (pads, ear housings, the dish) are shards of their own
CELLS = {"hips": 3, "chest": 8, "head": 4, "antenna": 1, "upper_arm.L": 1, "upper_arm.R": 1, "forearm.L": 3, "forearm.R": 3,
         "thigh.L": 2, "thigh.R": 2, "shin.L": 3, "shin.R": 3, "foot.L": 1, "foot.R": 1}
SPECIAL = {  # tag -> (bone, test on a primitive's centre)
    "pad.L": ("upper_arm.L", lambda c: c.z > 1.17 or (abs(c.x) > 0.36 and c.z > 1.08)),
    "pad.R": ("upper_arm.R", lambda c: c.z > 1.17 or (abs(c.x) > 0.36 and c.z > 1.08)),
    "ear.L": ("head", lambda c: c.x > 0.165), "ear.R": ("head", lambda c: c.x < -0.165),
    "dish": ("chest", lambda c: c.y > 0.21 and c.z > 1.15),
}
ORDER = list(J)  # parents come before children


# ---- cutting -----------------------------------------------------------------
def primitives(body):
    """The joined mesh back into its closed shells: (bone, centre, verts, faces as (indices, material, normals))."""
    me = body.data
    normals = [Vector(n.vector) for n in me.corner_normals]
    root = list(range(len(me.vertices)))

    def find(a):
        while root[a] != a:
            root[a] = root[root[a]]
            a = root[a]
        return a

    for e in me.edges:
        root[find(e.vertices[0])] = find(e.vertices[1])
    groups = {}
    for p in me.polygons:
        groups.setdefault(find(p.vertices[0]), []).append(p)
    out = []
    for polys in groups.values():
        ids = {}
        faces = []
        for p in polys:
            faces.append(([ids.setdefault(v, len(ids)) for v in p.vertices], p.material_index, [normals[i] for i in p.loop_indices]))
        verts = [me.vertices[v].co.copy() for v in ids]
        lo = Vector([min(v[i] for v in verts) for i in range(3)])
        hi = Vector([max(v[i] for v in verts) for i in range(3)])
        bone = body.vertex_groups[me.vertices[next(iter(ids))].groups[0].group].name
        out.append((bone, (lo + hi) / 2, verts, faces))
    return out


def seeds(prims, k, rng):
    """k-means over points spread by area on the part's surface: cells of similar size, cuts at odd angles."""
    tris, areas = [], []
    for _, _, verts, faces in prims:
        for idx, _, _ in faces:
            for i in range(1, len(idx) - 1):
                a, b, c = verts[idx[0]], verts[idx[i]], verts[idx[i + 1]]
                tris.append((a, b, c))
                areas.append((b - a).cross(c - a).length)
    pts = []
    for a, b, c in rng.choices(tris, weights=areas, k=700):
        u, v = rng.random(), rng.random()
        if u + v > 1:
            u, v = 1 - u, 1 - v
        pts.append(a + (b - a) * u + (c - a) * v)
    cent = [rng.choice(pts)]
    while len(cent) < k:
        cent.append(max(pts, key=lambda p: min((p - c).length for c in cent) * rng.uniform(0.8, 1.0)))
    for _ in range(6):
        bins = [[] for _ in cent]
        for p in pts:
            bins[min(range(k), key=lambda i: (p - cent[i]).length_squared)].append(p)
        cent = [sum(b, Vector()) / len(b) if b else c for b, c in zip(bins, cent)]
    return [c + Vector([rng.uniform(-0.012, 0.012) for _ in range(3)]) for c in cent]


def to_bm(prim, core):
    _, _, verts, faces = prim
    bm = bmesh.new()
    lay = bm.loops.layers.float_vector.new("kn")  # bisect interpolates it, so the baked bevel normals survive
    vs = [bm.verts.new(v) for v in verts]
    for idx, mat, ns in faces:
        f = bm.faces.new([vs[i] for i in idx])
        f.material_index, f.smooth = mat, True
        for loop, n in zip(f.loops, ns):
            loop[lay] = n
    bm.normal_update()
    return bm


def cut(prim, planes, core):
    """The part of one closed shell inside all the planes, capped with core faces."""
    verts = prim[2]
    for co, no in planes:
        if all((v - co).dot(no) >= -1e-5 for v in verts):
            return None
    bm = to_bm(prim, core)
    lay = bm.loops.layers.float_vector["kn"]
    for co, no in planes:
        if all((v.co - co).dot(no) <= 1e-5 for v in bm.verts):
            continue
        bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=co, plane_no=no, clear_outer=True, dist=1e-5)
        rim = [e for e in bm.edges if e.is_boundary and all(abs((v.co - co).dot(no)) < 1e-4 for v in e.verts)]
        if rim:
            new = bmesh.ops.triangle_fill(bm, edges=rim, use_beauty=True, use_dissolve=True, normal=no)["geom"]
            for f in new:
                if isinstance(f, bmesh.types.BMFace):
                    f.normal_update()
                    if f.normal.dot(no) < 0:
                        f.normal_flip()
                    f.material_index, f.smooth = core, False
                    for loop in f.loops:
                        loop[lay] = no
        if not bm.faces:
            break
    if not bm.faces:
        bm.free()
        return None
    bm.verts.index_update()
    res = ([v.co.copy() for v in bm.verts if v.link_faces], [])
    ids = {v: i for i, v in enumerate(v for v in bm.verts if v.link_faces)}
    for f in bm.faces:
        res[1].append(([ids[l.vert] for l in f.loops], f.material_index,
                       [f.normal.copy() if f.material_index == core else l[lay].normalized() for l in f.loops]))
    bm.free()
    return res


def shatter_body(body):
    rng = random.Random(7)
    mats = [m for m in body.data.materials]
    core = len(mats)
    prims = primitives(body)
    groups, special = {}, {}
    for pr in prims:
        tag = next((t for t, (b, test) in SPECIAL.items() if b == pr[0] and test(pr[1])), None)
        (special.setdefault(tag, []) if tag else groups.setdefault(pr[0], [])).append(pr)
    shards = []  # (name, part, tag, verts, faces)
    for bone in ORDER:
        if bone not in groups:
            continue
        k = CELLS[bone]
        cent = seeds(groups[bone], k, rng) if k > 1 else [Vector()]
        for i in range(k):
            planes = [((cent[i] + cent[j]) / 2, (cent[j] - cent[i]).normalized()) for j in range(k) if j != i]
            verts, faces = [], []
            for pr in groups[bone]:
                res = cut(pr, planes, core)
                if res:
                    faces += [([a + len(verts) for a in idx], m, ns) for idx, m, ns in res[1]]
                    verts += res[0]
            if faces:
                shards.append(("s_%s_%d" % (bone, i), bone, "", verts, faces))
    for tag, group in special.items():
        verts, faces = [], []
        for _, _, v, f in group:
            faces += [([a + len(verts) for a in idx], m, ns) for idx, m, ns in f]
            verts += v
        shards.append(("s_" + tag, SPECIAL[tag][0], tag, verts, faces))
    verts, faces = [], []
    for s in shards:
        faces += [([a + len(verts) for a in idx], m, ns) for idx, m, ns in s[4]]
        verts += s[3]
    me = bpy.data.meshes.new("UnitShards")
    me.from_pydata(verts, [], [f[0] for f in faces])
    for m in mats + [kit.material(CORE)]:
        me.materials.append(m)
    me.polygons.foreach_set("material_index", [f[1] for f in faces])
    me.polygons.foreach_set("use_smooth", [f[1] != core for f in faces])
    me.update()
    me.normals_split_custom_set([n for f in faces for n in f[2]])
    kit.box_uv(me)
    bpy.data.objects.remove(body)
    ob = bpy.data.objects.new("Unit", me)
    bpy.context.scene.collection.objects.link(ob)
    at = 0
    for s in shards:
        ob.vertex_groups.new(name=s[0]).add(list(range(at, at + len(s[3]))), 1.0, "REPLACE")
        at += len(s[3])
    me.calc_loop_triangles()
    print("DEATHS triangles %d shards %d joints %d" % (len(me.loop_triangles), len(shards), len(shards) + len(J)))
    return ob, shards


# ---- the skeleton and how poses become keys ------------------------------------
def make_rig(body, shards):
    arm = bpy.data.armatures.new("UnitRig")
    rig = bpy.data.objects.new("UnitRig", arm)
    bpy.context.scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    heads = dict(J)
    heads.update({s: tuple(CENTRE[s]) for s, *_ in shards})
    for name, head in heads.items():
        eb = arm.edit_bones.new(name)
        eb.head, eb.tail, eb.roll = head, (head[0], head[1], head[2] + 0.1), 0.0
    for name, parent in list(PARENT.items()) + [(s[0], s[1]) for s in shards]:
        arm.edit_bones[name].parent = arm.edit_bones[parent]
    bpy.ops.object.mode_set(mode="OBJECT")
    body.parent = rig
    body.modifiers.new("Armature", "ARMATURE").object = rig
    for pb in rig.pose.bones:
        pb.rotation_mode = "QUATERNION"
    return rig


def write_clip(rig, shards, name, length, pose):
    """pose(t) -> (world move of each anatomical bone from rest, world move of each shard from rest)."""
    rest = {b.name: b.matrix_local.copy() for b in rig.data.bones}
    frames = round(length * FPS) + 1
    rig.animation_data_create()
    ad = rig.animation_data
    ad.action = None
    prev = {}
    for f in range(frames):
        d, ds = pose(f / FPS)
        world = dict(d)
        world["root"] = Matrix()
        local = {}
        for b in ORDER:
            local[b] = (world[PARENT[b]] if b in PARENT else Matrix()).inverted() @ world[b]
        for s, part, *_ in shards:
            local[s] = world[part].inverted() @ ds[s] if s in ds else Matrix()
        for b, m in local.items():
            loc, q, sc = (rest[b].inverted() @ m @ rest[b]).decompose()
            if b in prev:
                q.make_compatible(prev[b])
            prev[b] = q
            pb = rig.pose.bones[b]
            pb.location, pb.rotation_quaternion, pb.scale = loc, q, sc
            for path in ("location", "rotation_quaternion", "scale"):
                pb.keyframe_insert(path, frame=f)  # from frame 0, so a clip lasts exactly its length
    act = ad.action
    act.name = name
    track = ad.nla_tracks.new()
    track.name = name
    track.strips.new(name, 0, act)
    track.mute = True
    ad.action = None


def about(p, m):
    return Matrix.Translation(p) @ m @ Matrix.Translation(-Vector(p))


def fk(angles, move=None):
    """angles: bone -> (pitch about X, roll about Y, yaw about Z) in degrees. +pitch tips the top of a bone
    toward the face and swings a hanging limb back; for a hanging left arm -roll lifts it out to the side."""
    d = {"root": Matrix()}
    for b in ORDER[1:]:
        x, y, z = angles.get(b, (0, 0, 0))
        r = Matrix.Rotation(D(z), 4, "Z") @ Matrix.Rotation(D(y), 4, "Y") @ Matrix.Rotation(D(x), 4, "X")
        base = d[PARENT[b]] if b != "hips" else (move or Matrix())
        d[b] = base @ about(J[b], r)
    return d


def follow(shards, d):
    return {s: d[part].copy() for s, part, *_ in shards}


def placed(name, at, rot=None, scale=(1, 1, 1)):
    """A shard's world move that puts its centre at `at`, turned by rot and scaled along the world axes."""
    s = Matrix.Diagonal((*[max(v, 1e-4) for v in scale], 1))
    return Matrix.Translation(at) @ (rot or Quaternion()).to_matrix().to_4x4() @ s @ Matrix.Translation(-CENTRE[name])


def shrink(ds, name, k):
    c = ds[name] @ CENTRE[name]
    ds[name] = about(c, Matrix.Scale(max(k, 1e-4), 4)) @ ds[name]


def zmin(m, pts):
    return float((pts @ np.array(m[2][:3])).min()) + m[2][3]


def clamp(v, a=0.0, b=1.0):
    return max(a, min(b, v))


def ease(v):
    v = clamp(v)
    return v * v * (3 - 2 * v)


def rand_axis(rng):
    return Vector([rng.gauss(0, 1) for _ in range(3)]).normalized()


class Flyer:
    """A loose shard under gravity: it bounces, skids and comes to rest, or falls past the edge."""

    def __init__(self, name, start, move, v, w, ground):
        self.name, self.ground, self.start = name, ground, start
        self.c, self.q = move @ CENTRE[name], move.to_quaternion()
        self.v, self.w = Vector(v), Vector(w)
        self.pts = PTS[name] - np.array(CENTRE[name])
        self.track = [self.matrix()]
        self.thin = Vector(np.linalg.eigh(self.pts.T @ self.pts)[1][:, 0])  # the axis it is flattest along

    def matrix(self):
        return placed(self.name, self.c, self.q)

    def at(self, t):
        n = max(0, round((t - self.start) * FPS))
        while len(self.track) <= n:
            dt = 1.0 / (FPS * 8)
            for _ in range(8):
                self.v.z -= 9.81 * dt
                self.c += self.v * dt
                if self.w.length > 1e-4:
                    self.q = Quaternion(self.w.normalized(), self.w.length * dt) @ self.q
                low = float((self.pts @ np.array(self.q.to_matrix()[2])).min()) + self.c.z
                if low < 0 and self.c.z > -0.05 and self.ground(self.c):
                    self.c.z -= low
                    if self.v.z < 0:
                        self.v.z *= -0.3 if self.v.z < -0.7 else 0.0
                    grip = 1 - 5 * dt
                    self.v.x, self.v.y = self.v.x * grip, self.v.y * grip
                    self.w *= 1 - 9 * dt
                    if self.v.length < 2.0:  # settles onto its flat side, not on a stalk
                        up = self.q @ self.thin
                        flat = up.rotation_difference(Vector((0, 0, 1 if up.z >= 0 else -1)))
                        self.q = Quaternion().slerp(flat, min(1.0, 7 * dt)) @ self.q
            self.track.append(self.matrix())
        return self.track[n]


# ---- Hit / HitFlat: a rigid-body crash ------------------------------------------
BODIES = ["hips", "chest", "head", "upper_arm.L", "forearm.L", "upper_arm.R", "forearm.R",
          "thigh.L", "shin.L", "foot.L", "thigh.R", "shin.R", "foot.R"]
MASS = {"hips": 7, "chest": 16, "head": 5, "upper_arm": 2.5, "forearm": 2.5, "thigh": 3.5, "shin": 3, "foot": 1.8}


def crash(cfg):
    """Returns bone -> list of world moves, one per clip frame."""
    main = bpy.context.scene
    sc = bpy.data.scenes.new("sim")
    bpy.context.window.scene = sc
    sc.render.fps = FPS
    frames = round(2.2 * FPS) + 1
    sc.frame_start, sc.frame_end = 1, frames
    bpy.ops.rigidbody.world_add()
    world = sc.rigidbody_world
    world.substeps_per_frame, world.solver_iterations = 24, 40
    world.point_cache.frame_start, world.point_cache.frame_end = 1, frames

    def solid(name, verts, origin, kind):
        me = bpy.data.meshes.new(name)
        bm = bmesh.new()
        for v in verts:
            bm.verts.new(Vector(v) - origin)
        hull = bmesh.ops.convex_hull(bm, input=bm.verts)
        bmesh.ops.delete(bm, geom=list({g for g in hull["geom_interior"] if isinstance(g, bmesh.types.BMVert)}), context="VERTS")
        bm.to_mesh(me)
        bm.free()
        ob = bpy.data.objects.new(name, me)
        sc.collection.objects.link(ob)
        ob.location = origin
        bpy.context.view_layer.objects.active = ob
        bpy.ops.object.select_all(action="DESELECT")
        ob.select_set(True)
        bpy.ops.rigidbody.object_add(type=kind)
        rb = ob.rigid_body
        rb.collision_shape = "CONVEX_HULL"
        rb.use_margin, rb.collision_margin = True, 0.003
        rb.friction, rb.restitution = cfg["friction"], cfg["bounce"]
        return ob

    sx, sy = cfg["ground"]
    floor = [(x, y, z) for x in (-sx, sx) for y in (-sy, sy) for z in (-0.4, 0.0)]
    solid("ground", floor, Vector((0, 0, -0.2)), "PASSIVE")
    start = fk(cfg["pose"])
    lean = about((0, 0, 0.9), Matrix.Rotation(D(cfg["lean"][1]), 4, "Y") @ Matrix.Rotation(D(cfg["lean"][0]), 4, "X"))
    start = {b: lean @ m for b, m in start.items()}
    low = min(zmin(start[b], PART_PTS[b]) for b in BODIES)
    vel = Vector(cfg["vel"])
    lift = Matrix.Translation((-vel.x * 0.1, -vel.y * 0.1, -low + 11 * 0.1))  # contact 0.10 s in
    objs, centre = {}, {}
    for b in BODIES:
        centre[b] = Vector((PART_PTS[b].min(0) + PART_PTS[b].max(0)) / 2)
        first = lift @ start[b]
        pts = [first @ Vector(p) for p in PART_PTS[b]]
        ob = solid(b, [start[b].to_quaternion() @ Vector(p - np.array(centre[b])) + first @ centre[b] for p in PART_PTS[b]], first @ centre[b], "ACTIVE")
        del pts
        rb = ob.rigid_body
        rb.mass = MASS[b.split(".")[0]]
        rb.linear_damping, rb.angular_damping, rb.use_deactivation = 0.05, 0.25, False
        # the frame after contact the body starts to lose speed, or the hulls ping off like billiard balls
        rb.keyframe_insert("linear_damping", frame=5)
        rb.linear_damping = cfg["drag"].get(b, cfg["drag"][""])
        rb.keyframe_insert("linear_damping", frame=7)
        kick, spin = Vector(cfg["kick"].get(b, (0, 0, 0))), Vector(cfg["spin"].get(b, (0, 0, 0)))
        ob.rotation_mode = "QUATERNION"
        base = first.to_quaternion()
        for f in (1, 2, 3):  # driven by hand, then let go: the solver takes over the speed
            t = (f - 1) / FPS
            turn = Quaternion(spin.normalized(), spin.length * (t - 2 / FPS)) if spin.length else Quaternion()
            ob.location = first @ centre[b] + (vel + kick) * t
            ob.rotation_quaternion = turn
            # the hull was built already posed, so its rest rotation is identity
            ob.keyframe_insert("location", frame=f)
            ob.keyframe_insert("rotation_quaternion", frame=f)
        rb.kinematic = True
        rb.keyframe_insert("kinematic", frame=3)
        rb.kinematic = False
        rb.keyframe_insert("kinematic", frame=4)
        objs[b] = (ob, base)
    pairs = [("hips", "chest"), ("chest", "head"), ("chest", "upper_arm.L"), ("upper_arm.L", "forearm.L"),
             ("chest", "upper_arm.R"), ("upper_arm.R", "forearm.R"), ("hips", "thigh.L"), ("thigh.L", "shin.L"),
             ("shin.L", "foot.L"), ("hips", "thigh.R"), ("thigh.R", "shin.R"), ("shin.R", "foot.R")]
    for a, b in pairs:
        e = bpy.data.objects.new("j_" + b, None)
        sc.collection.objects.link(e)
        e.location = lift @ start[b] @ Vector(J[b])
        bpy.context.view_layer.objects.active = e
        bpy.ops.object.select_all(action="DESELECT")
        e.select_set(True)
        bpy.ops.rigidbody.constraint_add(type="GENERIC" if b == "chest" else "POINT")
        con = e.rigid_body_constraint
        con.object1, con.object2 = objs[a][0], objs[b][0]
        con.disable_collisions = True
        if b == "chest":  # the waist holds, with some give
            for ax in "xyz":
                setattr(con, "use_limit_lin_" + ax, True)
                setattr(con, "limit_lin_%s_lower" % ax, 0.0)
                setattr(con, "limit_lin_%s_upper" % ax, 0.0)
                setattr(con, "use_limit_ang_" + ax, True)
                setattr(con, "limit_ang_%s_lower" % ax, D(-28))
                setattr(con, "limit_ang_%s_upper" % ax, D(28))
        if b in cfg["tear"]:
            con.use_breaking, con.breaking_threshold = True, cfg["tear"][b]
    out = {b: [] for b in BODIES}
    for f in range(1, frames + 1):
        sc.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get()
        for b, (ob, base) in objs.items():
            mw = ob.evaluated_get(dg).matrix_world
            move = mw @ Matrix.Translation(-(lift @ start[b] @ centre[b])) @ lift @ start[b]
            out[b].append(move.copy())
    bpy.context.window.scene = main
    for ob in list(sc.collection.objects):
        bpy.data.objects.remove(ob)
    bpy.data.scenes.remove(sc)
    return out


def hit_clip(shards, cfg):
    rng = random.Random(cfg["seed"])
    moves = crash(cfg)
    moves["antenna"] = moves["head"]
    sx, sy = cfg["ground"]
    on_floor = lambda c: abs(c.x) < sx and abs(c.y) < sy
    crack = {s: (CENTRE[s] - PART_CENTRE[p]).normalized() * rng.uniform(0.004, 0.016) for s, p, *_ in shards}
    loose = {}
    hit = 4  # first frame after contact
    for name, (delay, v) in cfg["loose"].items():
        part = next(p for s, p, *_ in shards if s == name)
        f = hit + delay
        carry = (moves[part][f] @ CENTRE[name] - moves[part][f - 1] @ CENTRE[name]) * FPS * 0.5
        carry.z = abs(carry.z) * 0.2
        loose[name] = Flyer(name, f / FPS, moves[part][f], carry + Vector(v), rand_axis(rng) * rng.uniform(5, 14), on_floor)

    def pose(t):
        i = min(round(t * FPS), len(moves["hips"]) - 1)
        d = {b: moves[b][i] for b in moves}
        ds = follow(shards, d)
        for s, part, *_ in shards:
            if s in loose and t >= loose[s].start:
                ds[s] = loose[s].at(t)
            elif i >= hit and CELLS.get(part, 1) > 1:  # the shells split and stay split
                k = clamp((i - hit + 1) / 2)
                ds[s] = d[part] @ Matrix.Translation(crack[s] * k)
            z = (ds[s] @ CENTRE[s]).z
            if z < -7:
                shrink(ds, s, 1 - (-7 - z) / 2.0)
                ds[s] = Matrix.Translation((0, 0, max(0.0, -9 - z))) @ ds[s]
        return d, ds

    return pose


HIT = {
    "seed": 3, "ground": (6.0, 0.45), "friction": 0.9, "bounce": 0.3, "drag": {"": 0.25, "hips": 0.85, "chest": 0.85, "upper_arm.L": 0.7, "forearm.R": 0.5}, "vel": (0.5, 0.0, -11.0), "lean": (-2, 24),
    "pose": {"chest": (6, 0, 8), "head": (14, 8, -12), "upper_arm.L": (-35, -105, 0), "forearm.L": (-50, -15, 0),
             "upper_arm.R": (25, 75, 0), "forearm.R": (-75, 10, 0), "thigh.L": (-55, -16, 0), "shin.L": (60, 0, 0),
             "thigh.R": (10, 12, 0), "shin.R": (35, 0, 0), "foot.R": (20, 0, 0)},
    "kick": {"hips": (0.0, -0.7, 0.0), "chest": (0.0, -0.9, 0.0), "head": (0.4, -1.6, 2.0), "upper_arm.R": (-0.8, 1.7, 1.0), "forearm.R": (-0.6, 2.2, 1.5),
             "forearm.L": (0.9, -2.3, 2.5), "thigh.L": (0.3, -1.3, 0.5), "shin.L": (0.3, -1.8, 0.8), "foot.L": (0.3, -2.0, 1.0)},
    "spin": {"head": (5, 3, 0), "forearm.L": (0, 6, 3), "upper_arm.R": (4, 0, 2), "thigh.L": (3, 1, 0)},
    "tear": {"head": 2.0, "upper_arm.R": 2.0, "forearm.L": 2.0, "thigh.L": 3.0},
    "loose": {"s_pad.L": (0, (1.2, -1.8, 3.2)), "s_ear.R": (1, (-1.0, 1.4, 3.8)), "s_dish": (0, (2.0, 0.5, 2.6)),
              "s_chest_1": (1, (-1.5, -1.0, 2.8)), "s_antenna_0": (2, (0.6, 1.6, 3.0))},
}
FLAT = {
    "seed": 11, "ground": (12.0, 12.0), "friction": 0.6, "bounce": 0.35, "drag": {"": 0.4}, "vel": (-1.6, -1.3, -11.0), "lean": (20, -16),
    "pose": {"chest": (-8, 0, -10), "head": (-10, -10, 15), "upper_arm.L": (30, -90, 0), "forearm.L": (-60, 0, 0),
             "upper_arm.R": (-60, 95, 0), "forearm.R": (-35, 0, 0), "thigh.L": (15, -14, 0), "shin.L": (40, 0, 0),
             "thigh.R": (-60, 14, 0), "shin.R": (70, 0, 0)},
    "kick": {"head": (-1.4, -1.8, 2.0), "upper_arm.L": (2.2, -0.4, 1.5), "forearm.L": (2.6, -0.5, 2.0),
             "forearm.R": (-2.4, 0.8, 2.0), "thigh.R": (-1.2, 1.6, 0.5), "shin.R": (-1.5, 2.0, 1.0), "foot.R": (-1.7, 2.2, 1.0)},
    "spin": {"head": (4, -5, 0), "upper_arm.L": (0, -5, 2), "forearm.R": (5, 4, 0), "thigh.R": (-3, 0, 2)},
    "tear": {"head": 2.0, "upper_arm.L": 2.0, "forearm.R": 2.0, "thigh.R": 3.0},
    "loose": {"s_pad.R": (0, (-0.8, -0.3, 2.6)), "s_ear.L": (1, (1.3, -0.9, 2.2)), "s_dish": (0, (0.2, 1.6, 1.4)),
              "s_chest_3": (1, (1.4, 0.5, 2.0)), "s_antenna_0": (2, (-0.6, 0.6, 2.8))},
}


# ---- Shatter: turns over in mid-air, cracks, bursts -----------------------------
def shatter_clip(shards):
    rng = random.Random(5)
    mid = Vector((0, 0.0, 1.0))
    crack = {s: ((CENTRE[s] - PART_CENTRE[p]).normalized() * 0.7 + (CENTRE[s] - mid).normalized() * 0.5).normalized()
             * rng.uniform(0.004, 0.008) for s, p, *_ in shards}
    lag = {s: rng.uniform(0, 0.05) for s, *_ in shards}

    def before(t):
        k = ease(t / 0.85)
        angles = {"chest": (-9 * k, 0, 6 * k), "head": (-20 * k, 6 * k, -8 * k),
                  "upper_arm.L": (-30 * k, -12 - 42 * k, 0), "forearm.L": (-12 - 28 * k, 0, 0),
                  "upper_arm.R": (-48 * k, 10 + 24 * k, 0), "forearm.R": (-10 - 45 * k, 0, 0),
                  "thigh.L": (-34 * k, -6 * k, 0), "shin.L": (48 * k, 0, 0), "foot.L": (18 * k, 0, 0),
                  "thigh.R": (-8 * k, 5 * k, 0), "shin.R": (30 * k, 0, 0), "foot.R": (25 * k, 0, 0),
                  "antenna": (14 * k, 0, 0)}
        return fk(angles, about(mid, Matrix.Rotation(D(-34 * k), 4, "X")))

    base = before(0.8)
    centre = base["chest"] @ Vector((0, 0.02, 1.02))
    fly = {}
    for s, part, *_ in shards:
        p0 = base[part] @ (CENTRE[s] + crack[s])
        out = (p0 - centre).normalized() + rand_axis(rng) * 0.3
        fly[s] = (p0, out.normalized() * rng.uniform(3.0, 7.0), rand_axis(rng), rng.uniform(5, 15),
                  rng.uniform(1.40, 1.75), rng.uniform(0.3, 0.55))

    def pose(t):
        d = before(min(t, 0.8))
        ds = follow(shards, d)
        for s, part, *_ in shards:
            if t <= 0.8:  # hairlines open in jumps
                k = max(0.0, t - 0.55 - lag[s])
                k = 0.0 if k <= 0 else min(1.0, 0.45 + math.floor(k / 0.067) * 0.2)
                ds[s] = d[part] @ Matrix.Translation(crack[s] * k)
                continue
            p0, v, axis, rate, s0, dur = fly[s]
            tau, drag = t - 0.8, 2.3
            run = (1 - math.exp(-drag * tau)) / drag
            at = p0 + v * run + Vector((0, 0, -1.6 * tau * tau))
            q = Quaternion(axis, rate * (1 - math.exp(-1.2 * tau)) / 1.2) @ d[part].to_quaternion()
            k = 1 - clamp((t - s0) / min(dur, 2.17 - s0))
            ds[s] = placed(s, at, q, (k, k, k))
        return d, ds

    return pose


# ---- Melt: into the lava ---------------------------------------------------------
def melt_clip(shards):
    rng = random.Random(9)

    def body(t):
        sink = -0.45 - 0.55 * ease(t / 1.75) - 0.10 * clamp((t - 1.75) / 1.0)
        k = ease(t / 0.34)  # the arms fly up at once, then claw
        a, b = math.sin(t * 9.0), math.sin(t * 13.7 + 1.0)
        angles = {"hips": (2 * a, 3 * b, 0), "chest": (-10 * k + 3 * b, 4 * a, 7 * math.sin(t * 5)),
                  "head": (-30 * k + 5 * a, 7 * b, 10 * math.sin(t * 4.1)),
                  "upper_arm.R": (-20 * k + 8 * b, 163 * k + 7 * a, 0), "forearm.R": (-25 + 16 * a, 8 * b, 0),
                  "upper_arm.L": (-55 * k + 12 * a, -112 * k - 10 * b, 0), "forearm.L": (-45 + 22 * b, -20 * k, 0),
                  "antenna": (8 * b, 10 * a, 0)}
        return fk(angles, Matrix.Translation((0.02 * a * k, 0, sink)))

    last = ("s_head", "s_ear", "s_antenna", "s_upper_arm.R", "s_forearm.R", "s_pad.R")
    zs = [CENTRE[s].z for s, *_ in shards]
    plan = {}
    for s, part, *_ in shards:
        height = (CENTRE[s].z - min(zs)) / (max(zs) - min(zs))
        if s.startswith(last):
            tb, dur = rng.uniform(1.98, 2.22), rng.uniform(0.42, 0.52)
        else:
            tb, dur = 0.45 + 1.45 * height + rng.uniform(-0.12, 0.18), rng.uniform(0.5, 0.75)
        tm = None
        for f in range(round(2.8 * FPS) + 1):  # when does it touch the lava
            if (body(f / FPS)[part] @ CENTRE[s]).z < 0.05:
                tm = f / FPS
                break
        melts = tm is not None and tm < tb
        t0 = tm if melts else tb
        move = body(t0)[part]
        out = move @ CENTRE[s]
        plan[s] = (melts, t0, min(dur, 2.77 - t0), move.to_quaternion(), out, rand_axis(rng), rng.uniform(0, 6.3), rng.uniform(1.4, 1.9))

    def pose(t):
        d = body(t)
        ds = follow(shards, d)
        for s, part, *_ in shards:
            melts, t0, dur, q0, p0, axis, phase, wide = plan[s]
            if t < t0:
                continue
            tau = t - t0
            k = clamp(tau / dur)
            gone = 1 - ease((k - 0.45) / 0.55)
            if melts:  # sags onto the surface, spreads into a puddle, is swallowed
                sag = ease(k / 0.6)
                if p0.z < -0.12:
                    ds[s] = placed(s, p0 + Vector((0, 0, -0.1 * k)), q0, (1 - k,) * 3)
                    continue
                out = Vector((p0.x, p0.y, 0)).normalized() if Vector((p0.x, p0.y)).length > 0.02 else Vector((1, 0, 0))
                at = p0 + out * 0.12 * sag
                at.z = p0.z + (0.018 - p0.z) * ease(k / 0.25)
                ds[s] = placed(s, at, q0.slerp(Quaternion(), sag * 0.6),
                               ((1 + (wide - 1) * sag) * gone, (1 + (wide - 1) * sag) * gone, (1 - 0.84 * sag) * gone))
            else:  # breaks loose and rises like a cinder
                sway = Vector((math.sin(tau * 6 + phase) * 0.07, math.cos(tau * 5 + phase) * 0.06, 0)) * min(1.0, tau * 3)
                out = Vector((p0.x, p0.y, 0)) * 0.55 * ease(tau * 1.8)
                jump = Vector((0, 0, 0.10 * min(1.0, tau * 8) + 0.28 * tau + 0.18 * tau * tau))
                q = Quaternion(axis, tau * 2.6) @ q0
                size = 1 - ease(k)
                ds[s] = placed(s, p0 + out + sway + jump, q, (size, size, size))
        return d, ds

    return pose


# ---- Short: electrocuted ----------------------------------------------------------
ARMS = ("upper_arm.L", "forearm.L", "upper_arm.R", "forearm.R")


def short_clip(shards):
    rng = random.Random(23)
    stiff = {"chest": (-19, 0, 0), "head": (-27, 0, 0), "upper_arm.L": (14, -34, 0), "forearm.L": (-4, -6, 0),
             "upper_arm.R": (14, 34, 0), "forearm.R": (-4, 6, 0), "thigh.L": (-3, -4, 0), "thigh.R": (-3, 4, 0),
             "shin.L": (6, 0, 0), "shin.R": (6, 0, 0), "antenna": (25, 0, 0)}
    keys = [(0.0, {}, 0.0), (0.07, stiff, 0.02), (0.15, {b: (v[0] * 1.15, v[1] * 1.1, v[2]) for b, v in stiff.items()}, 0.03)]
    t = 0.15
    side = 1
    while t < 1.17:
        t += rng.choice((0.045, 0.067, 0.067, 0.10, 0.13))
        side = -side if rng.random() < 0.8 else side
        u = lambda a, b: rng.uniform(a, b)
        p = {"chest": (u(-24, 17), u(-10, 10), side * u(4, 22)), "head": (u(-38, 32), side * u(-22, 22), u(-35, 35)),
             "upper_arm.L": (u(-65, 25), -u(15, 75), 0), "forearm.L": (-u(10, 85), u(-20, 20), 0),
             "upper_arm.R": (u(-65, 25), u(15, 75), 0), "forearm.R": (-u(10, 85), u(-20, 20), 0),
             "thigh.L": (-u(0, 24), -u(2, 9), 0), "shin.L": (u(4, 42), 0, 0),
             "thigh.R": (-u(0, 24), u(2, 9), 0), "shin.R": (u(4, 42), 0, 0), "antenna": (u(-35, 35), u(-35, 35), 0)}
        keys.append((t, p, rng.choice((0, 0, 0, 0.035, 0.075))))
    limp = keys[-1][1]
    kneel = {"chest": (14, 3, 5), "head": (30, -8, 10), "upper_arm.L": (-6, -9, 0), "forearm.L": (-14, 0, 0),
             "upper_arm.R": (-10, 8, 0), "forearm.R": (-20, 0, 0), "thigh.L": (-22, -6, 0), "shin.L": (112, 0, 0),
             "thigh.R": (-16, 7, 0), "shin.R": (106, 0, 0), "foot.L": (70, 0, 0), "foot.R": (64, 0, 0)}  # toes trail
    kt, kk = 1.35, 1.64  # power gone, knees on the floor

    def sample(t):
        if t >= keys[-1][0]:
            a, b, f = limp, limp, 0.0
            dz = 0.0
        else:
            i = next(i for i in range(len(keys) - 1) if keys[i + 1][0] > t)
            (t0, a, z0), (t1, b, z1) = keys[i], keys[i + 1]
            f = clamp((t - t0) / (t1 - t0) * 1.1)  # snaps over, barely holds
            dz = z0 + (z1 - z0) * f
        bones = set(a) | set(b)
        return {n: tuple(x + (y - x) * f for x, y in zip(a.get(n, (0, 0, 0)), b.get(n, (0, 0, 0)))) for n in bones}, dz

    def lowest(d, bones):
        return min(zmin(d[b], PART_PTS[b]) for b in bones)

    def body(t):
        dz = 0.0
        if t <= kt:
            angles, dz = sample(t)
            if 0.15 < t < 1.25:
                for n, v in list(angles.items()):
                    angles[n] = tuple(a + rng_t(t, n, i) * 3.5 for i, a in enumerate(v))
        else:
            start, _ = sample(kt)
            f = clamp((t - kt) / (kk - kt)) ** 1.8  # nothing holds it: it drops
            angles = {n: tuple(x + (y - x) * f for x, y in zip(start.get(n, (0, 0, 0)), kneel.get(n, (0, 0, 0)))) for n in set(start) | set(kneel)}
        tip = 0.0
        if t > kk - 0.06:
            tip = 82 * clamp((t - kk + 0.06) / 0.34) ** 2
            if t > 1.92:
                tip = 82 - 6 * math.sin(clamp((t - 1.92) / 0.14) * math.pi)
            flat = clamp(tip / 82)
            for side in ("L", "R"):
                th = angles["thigh." + side]
                sh = 90 - tip - th[0]  # the shin stays where it lies
                angles["shin." + side] = (angles["shin." + side][0] * (1 - flat) + sh * flat, 0, 0)
                angles["foot." + side] = (angles["foot." + side][0] * (1 - flat) + 86 * flat, 0, 0)  # instep on the floor
            angles["chest"] = (14 - 20 * flat, 3, 5)
            angles["head"] = (30 - 62 * ease((t - 1.86) / 0.16), -8 - 14 * flat, 10 + 35 * ease((t - 1.9) / 0.2))
        twitch = math.sin(clamp((t - 2.0) / 0.12) * math.pi)
        if twitch > 0:
            angles["head"] = (angles["head"][0] - 16 * twitch, angles["head"][1], angles["head"][2] - 9 * twitch)
            angles["shin.R"] = (angles["shin.R"][0] - 14 * twitch, 0, 0)
        d = fk(angles)
        if tip:
            knee = (d["shin.L"] @ Vector(J["shin.L"]) + d["shin.R"] @ Vector(J["shin.R"])) / 2
            tipm = about((0, knee.y, knee.z), Matrix.Rotation(D(tip), 4, "X"))
            d = fk(angles, tipm)
        core = [b for b in BODIES if b not in ARMS]
        down = Matrix.Translation((0, 0, -lowest(d, core) + dz))
        d = {b: down @ m for b, m in d.items()}
        d["root"] = Matrix()
        if t > kt:  # the arms hang, trail, and are pushed out in front as the floor arrives
            for side, sign, late in (("L", -1, 0.0), ("R", 1, 0.05)):
                up, fore = "upper_arm." + side, "forearm." + side
                want = clamp((t - kt - late) / 0.25)
                give = ease((t - kt) / 0.2)
                swing = -68 * ease((t - 1.90 - late) / 0.22) - 6 * twitch * (side == "L")  # world angle, 0 = straight down
                for _ in range(80):
                    rel = angles[up][0] * (1 - want) + (swing - tip - angles["chest"][0]) * want
                    a2 = dict(angles)
                    a2[up] = (rel, angles[up][1] * (1 - give) + sign * (9 + 14 * clamp(tip / 82)) * give, 0)
                    a2[fore] = (angles[fore][0] * (1 - clamp(tip / 60)), angles[fore][1] * (1 - give), 0)
                    e = fk(a2, tipm if tip else None)
                    e = {b: down @ m for b, m in e.items()}
                    if zmin(e[up], PART_PTS[up]) > -0.004 and zmin(e[fore], PART_PTS[fore]) > -0.004 or swing < -112:
                        break
                    swing -= 1.5
                d[up], d[fore] = e[up], e[fore]
        return d

    def rng_t(t, name, i):
        return random.Random("%s%d%d" % (name, i, round(t * FPS))).uniform(-1, 1)

    pops = {}
    for name, when, v in (("s_pad.L", 0.47, (2.0, -0.6, 2.6)), ("s_ear.R", 0.80, (-2.2, -0.4, 2.0)), ("s_antenna_0", 1.07, (0.7, 0.9, 2.8))):
        part = next(p for s, p, *_ in shards if s == name)
        pops[name] = Flyer(name, when, body(when)[part], v, rand_axis(rng) * 11, lambda c: True)

    def pose(t):
        d = body(t)
        ds = follow(shards, d)
        for s, fl in pops.items():
            if t >= fl.start:
                ds[s] = fl.at(t)
        return d, ds

    return pose


# ---- Scorch: struck by an arc in mid-jump, down onto hot slabs that take the body --------
def scorch_clip(shards):
    rng = random.Random(41)
    air = {"chest": (6, 0, 0), "thigh.L": (-28, -4, 0), "shin.L": (46, 0, 0), "thigh.R": (-12, 4, 0), "shin.R": (22, 0, 0),
           "upper_arm.L": (-30, -28, 0), "forearm.L": (-30, 0, 0), "upper_arm.R": (-48, 22, 0), "forearm.R": (-25, 0, 0)}
    stiff = {"chest": (-23, 0, 0), "head": (-32, 0, 0), "upper_arm.L": (18, -46, 0), "forearm.L": (-2, -8, 0),
             "upper_arm.R": (18, 46, 0), "forearm.R": (-2, 8, 0), "thigh.L": (8, -6, 0), "thigh.R": (8, 6, 0),
             "shin.L": (8, 0, 0), "shin.R": (8, 0, 0), "foot.L": (20, 0, 0), "foot.R": (20, 0, 0), "antenna": (28, 0, 0)}
    keys = [(0.0, air), (0.07, stiff), (0.12, {b: (v[0] * 1.12, v[1] * 1.1, v[2]) for b, v in stiff.items()})]
    t, side = 0.12, 1
    while t < 0.76:
        t += rng.choice((0.045, 0.05, 0.067, 0.07))
        side = -side
        u = lambda a, b: rng.uniform(a, b)
        leg = 1.0 if t > 0.34 else 0.3  # locked straight until they meet the floor
        keys.append((t, {"chest": (u(-28, 16), u(-12, 12), side * u(8, 24)), "head": (u(-40, 30), side * u(-24, 24), side * u(8, 36)),
                         "upper_arm.L": (u(-55, 20), -u(25, 80), 0), "forearm.L": (-u(5, 75), u(-18, 18), 0),
                         "upper_arm.R": (u(-55, 20), u(25, 80), 0), "forearm.R": (-u(5, 75), u(-18, 18), 0),
                         "thigh.L": (-u(0, 18) * leg, -u(4, 10), 0), "shin.L": (u(4, 30) * leg, 0, 0),
                         "thigh.R": (-u(0, 18) * leg, u(4, 10), 0), "shin.R": (u(4, 30) * leg, 0, 0),
                         "antenna": (u(-40, 40), u(-40, 40), 0)}))
    limp = keys[-1][1]
    kneel = {"chest": (14, 4, -6), "head": (30, 8, -10), "upper_arm.L": (-6, -20, 0), "forearm.L": (-20, 0, 0),
             "upper_arm.R": (-12, 8, 0), "forearm.R": (-10, 0, 0), "thigh.L": (-22, -8, 0), "shin.L": (112, 0, 0),
             "thigh.R": (-16, 9, 0), "shin.R": (106, 0, 0), "foot.L": (70, 0, 0), "foot.R": (64, 0, 0)}
    kt, kk = 0.80, 1.08  # power gone, knees on the floor

    def mix(a, b, f):
        return {n: tuple(x + (y - x) * f for x, y in zip(a.get(n, (0, 0, 0)), b.get(n, (0, 0, 0)))) for n in set(a) | set(b)}

    def sample(t):
        if t >= keys[-1][0]:
            return dict(limp)
        i = next(i for i in range(len(keys) - 1) if keys[i + 1][0] > t)
        (t0, a), (t1, b) = keys[i], keys[i + 1]
        return mix(a, b, clamp((t - t0) / (t1 - t0) * 1.1))

    def height(t):  # of the feet over the slabs
        u = max(0.0, t - 0.10)
        h = max(0.0, 0.70 - 1.575 * u - 4.9 * u * u)
        if 0.36 < t < kt:  # rebounds off stiff legs, then small hops
            h += 0.06 * max(0.0, math.sin((t - 0.36) / 0.11 * math.pi)) if t < 0.47 else 0.028 * max(0.0, math.sin(t * 37))
        return h

    def body(t):
        if t <= kt:
            angles = sample(t)
            hit = math.sin(clamp((t - 0.34) / 0.13) * math.pi)  # the landing drives the knees and the back
            for n, k in (("shin.L", 18), ("shin.R", 22), ("thigh.L", -10), ("thigh.R", -12), ("chest", 14), ("head", 18)):
                v = angles.get(n, (0, 0, 0))
                angles[n] = (v[0] + k * hit, v[1], v[2])
        else:
            angles = mix(sample(kt), kneel, clamp((t - kt) / (kk - kt)) ** 1.7)
        tip = 0.0
        if t > kk - 0.06:
            tip = 84 * clamp((t - kk + 0.06) / 0.33) ** 2
            flat = tip / 84
            for s in ("L", "R"):
                sh = 90 - tip - angles["thigh." + s][0]
                angles["shin." + s] = (angles["shin." + s][0] * (1 - flat) + sh * flat, 0, 0)
                angles["foot." + s] = (angles.get("foot." + s, (0, 0, 0))[0] * (1 - flat) + 86 * flat, 0, 0)
            angles["chest"] = (14 - 21 * flat, 4, -6)
            drop = ease((t - 1.32) / 0.18)
            angles["head"] = (30 - 60 * drop, 8 + 8 * drop, -10 - 22 * drop)
        d = fk(angles)
        tipm = None
        if tip:
            knee = (d["shin.L"] @ Vector(J["shin.L"]) + d["shin.R"] @ Vector(J["shin.R"])) / 2
            tipm = about((0, knee.y, knee.z), Matrix.Rotation(D(tip), 4, "X"))
            d = fk(angles, tipm)
        core = [b for b in BODIES if b not in ARMS]
        down = Matrix.Translation((0, 0, height(t) - min(zmin(d[b], PART_PTS[b]) for b in core)))
        d = {b: down @ m for b, m in d.items()}
        d["root"] = Matrix()
        if t > kt:  # arms trail; the right one is thrown out ahead, the left folds under the shoulder
            for s, sign, late, reach, roll, bend in (("L", -1, 0.0, -35, 34, 45), ("R", 1, 0.07, -102, 10, 0)):
                up, fore = "upper_arm." + s, "forearm." + s
                want = clamp((t - kt - late) / 0.25)
                give = ease((t - kt) / 0.2)
                swing = reach * ease((t - 1.30 - late) / 0.24)
                for _ in range(90):
                    a2 = dict(angles)
                    a2[up] = (angles[up][0] * (1 - want) + (swing - tip - angles["chest"][0]) * want,
                              angles[up][1] * (1 - give) + sign * roll * give, 0)
                    a2[fore] = (angles[fore][0] * (1 - clamp(tip / 60)), -sign * bend * clamp(tip / 84), 0)
                    e = {b: down @ m for b, m in fk(a2, tipm).items()}
                    if zmin(e[up], PART_PTS[up]) > -0.004 and zmin(e[fore], PART_PTS[fore]) > -0.004 or swing < -115:
                        break
                    swing -= 1.5
                d[up], d[fore] = e[up], e[fore]
        return d

    pops = {}
    for name, when, v in (("s_pad.R", 0.40, (-1.6, -0.5, 1.6)), ("s_ear.L", 0.60, (1.5, -0.3, 1.8))):
        part = next(p for s, p, *_ in shards if s == name)
        pops[name] = Flyer(name, when, body(when)[part], v, rand_axis(rng) * 10, lambda c: True)

    # where the joints melt through, the limbs drift apart
    apart = {"upper_arm.L": (0.06, 0), "forearm.L": (0.11, -0.03), "upper_arm.R": (-0.06, 0), "forearm.R": (-0.10, -0.07),
             "thigh.L": (0.04, 0.03), "shin.L": (0.08, 0.08), "foot.L": (0.11, 0.12),
             "thigh.R": (-0.04, 0.02), "shin.R": (-0.09, 0.07), "foot.R": (-0.13, 0.10), "head": (0.02, -0.05)}

    def settled(t):
        d = body(t)
        sink = Matrix.Translation((0, 0, -0.27 * ease((t - 1.40) / 1.55)))
        q = ease((t - 1.65) / 1.35)
        out = {b: Matrix.Translation((*[v * q for v in apart.get(b, (0, 0))], 0)) @ sink @ m for b, m in d.items()}
        out["root"] = Matrix()
        return out

    def move_of(d, s, part, t):
        return pops[s].at(t) if s in pops and t >= pops[s].start else d[part]

    def heights(m, s):
        z = PTS[s] @ np.array(m[2][:3]) + m[2][3]
        return float(z.min()), float(z.max())

    lying = body(3.0)
    tops = {s: heights(move_of(lying, s, p, 3.0), s)[1] for s, p, *_ in shards}
    # what still shows at the end: the back of the chest and the back of the head
    keep = {s: 0.15 for s in sorted((s for s, p, *_ in shards if p == "chest" and s != "s_dish"), key=tops.get)[-4:]}
    keep.update({s: 0.13 for s in sorted((s for s, p, *_ in shards if p == "head" and "ear" not in s), key=tops.get)[-3:]})
    spare = sorted((s for s, p, *_ in shards if p in ("chest", "hips") and s not in keep and s != "s_dish"), key=tops.get)[-2:]
    loose = ["s_dish", "s_antenna_0", "s_ear.R", "s_pad.L"] + spare
    plan = {}
    for s, part, *_ in shards:
        low = heights(move_of(lying, s, part, 3.0), s)[0]
        onset = 1.36 + 0.8 * clamp(low / 0.22) + rng.uniform(0, 0.12)  # the underside goes first
        if s in pops:
            onset = 1.6 + rng.uniform(0, 0.3)
        slide = None
        if s in loose:
            c = lying[part] @ CENTRE[s]
            away = Vector((c.x + rng.uniform(-0.1, 0.1), c.y - (lying["chest"] @ Vector(J["chest"])).y, 0)).normalized()
            start = rng.uniform(1.55, 2.0)
            slide = (start, away * rng.uniform(0.16, 0.30), Vector((0, 0, 1)).cross(away), D(rng.uniform(65, 115)))
            onset = max(onset, start + 0.5)
        plan[s] = (onset, keep.get(s), rng.uniform(0.004, 0.028), slide, rng.uniform(1.35, 1.6))

    def pose(t):
        d = settled(t)
        ds = {}
        for s, part, *_ in shards:
            onset, stay, flat_top, slide, wide = plan[s]
            move = move_of(d, s, part, t)
            if slide and t > slide[0]:
                start, away, axis, angle = slide
                q = clamp((t - start) / (2.95 - start))
                q = q * q * (3 - 2 * q) * q ** 0.3  # creeps, then goes
                c = move @ CENTRE[s]
                move = Matrix.Translation(away * q) @ about(c, Matrix.Rotation(angle * q, 4, axis)) @ move
                lo = heights(move, s)[0]
                move = Matrix.Translation((0, 0, min(0.0, (lo * (1 - q) - 0.035 * q) - lo))) @ move
            m = ease((t - onset) / (2.97 - onset)) ** 0.7  # gives early, then oozes
            if m > 0:  # sags: thinner along whichever of its own axes is upright, wider along the other two
                up = move.to_3x3().transposed() @ Vector((0, 0, 1))
                ax = max(range(3), key=lambda i: abs(up[i]))
                k, w = (1 - 0.25 * m, 1 + 0.08 * m) if stay else (1 - 0.82 * m, 1 + (wide - 1) * m)
                sc = Matrix.Diagonal((*[k if i == ax else w for i in range(3)], 1))
                lo = heights(move, s)[0]
                move = move @ about(CENTRE[s], sc)
                new_lo, top = heights(move, s)
                dz = lo - new_lo  # the underside stays put and the top comes down to it
                goal = stay if stay else flat_top
                if top + dz > goal:
                    dz += (goal - top - dz) * m
                elif stay:  # what is meant to show must not go under
                    dz = max(dz, min(0.0, goal - top))
                move = Matrix.Translation((0, 0, dz)) @ move
            ds[s] = move
        return d, ds

    return pose


# ---- preview sheets ----------------------------------------------------------------
def preview(out_dir, rig, body):
    scene = bpy.context.scene
    os.makedirs(out_dir, exist_ok=True)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    scene.collection.objects.link(cam)
    scene.camera = cam
    cam.data.lens = 40
    scene.render.engine = "BLENDER_WORKBENCH"
    sh = scene.display.shading
    sh.light, sh.color_type, sh.show_cavity, sh.show_backface_culling = "STUDIO", "MATERIAL", True, True
    for m in body.data.materials:
        m.diffuse_color = (*kit.MATS[m.name][0], 1.0)
    W, H = 384, 420
    scene.render.resolution_x, scene.render.resolution_y = W, H
    scene.render.film_transparent = False
    scene.world = bpy.data.worlds.new("w")
    scene.world.color = (0.16, 0.18, 0.21)
    sh.background_type = "WORLD"

    def slab(sx, sy, colour):
        me = bpy.data.meshes.new("g")
        me.from_pydata([(x, y, -0.001) for x, y in ((-sx, -sy), (sx, -sy), (sx, sy), (-sx, sy))], [], [(0, 1, 2, 3)])
        mat = bpy.data.materials.new("g")
        mat.diffuse_color = (*colour, 1)
        me.materials.append(mat)
        ob = bpy.data.objects.new("g", me)
        scene.collection.objects.link(ob)
        return ob

    shots = {  # ground, camera target height, times
        "Hit": (slab(3, 0.45, (0.10, 0.11, 0.12)), 0.45, (0.0, 0.07, 0.13, 0.2, 0.33, 0.5, 0.73, 1.0, 1.5, 2.2)),
        "HitFlat": (slab(5, 5, (0.22, 0.22, 0.22)), 0.45, (0.0, 0.07, 0.13, 0.2, 0.33, 0.5, 0.73, 1.0, 1.5, 2.2)),
        "Shatter": (None, 0.95, (0.0, 0.4, 0.67, 0.8, 0.87, 0.97, 1.17, 1.5, 1.8, 2.2)),
        "Melt": (slab(5, 5, (0.85, 0.20, 0.02)), 0.5, (0.0, 0.3, 0.7, 1.0, 1.3, 1.6, 1.9, 2.2, 2.5, 2.8)),
        "Short": (slab(5, 5, (0.22, 0.22, 0.22)), 0.7, (0.0, 0.13, 0.5, 0.83, 1.13, 1.45, 1.6, 1.78, 1.93, 2.2)),
        "Scorch": (slab(5, 5, (0.30, 0.09, 0.015)), 0.5, (0.0, 0.1, 0.4, 0.67, 1.05, 1.35, 1.65, 2.1, 2.55, 3.0)),
    }
    only = args[args.index("--only") + 1].split(",") if "--only" in args else shots
    for name in only:
        ground, look, times = shots[name]
        for g, *_ in shots.values():
            if g:
                g.hide_render = g is not ground
        target = Vector((0, 0, look))
        cam.location = target + Vector((0.58, -0.76, 0.30)).normalized() * 3.5
        cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
        rig.animation_data.action = bpy.data.actions[name]
        rig.animation_data.action_slot = bpy.data.actions[name].slots[0]
        sheet = np.zeros((H * 2, W * 5, 4), np.float32)
        for i, t in enumerate(times):
            scene.frame_set(round(t * FPS))
            path = os.path.join(out_dir, "frame.png")
            scene.render.filepath = path
            bpy.ops.render.render(write_still=True)
            img = bpy.data.images.load(path)
            px = np.empty(W * H * 4, np.float32)
            img.pixels.foreach_get(px)
            row, col = 1 - i // 5, i % 5  # images are stored bottom up
            sheet[row * H:(row + 1) * H, col * W:(col + 1) * W] = px.reshape(H, W, 4)
            sheet[row * H:(row + 1) * H, col * W:col * W + 2] = (1, 1, 1, 1)
            bpy.data.images.remove(img)
        sheet[H - 1:H + 1] = (1, 1, 1, 1)
        out = bpy.data.images.new(name, W * 5, H * 2, alpha=True)
        out.pixels.foreach_set(sheet.ravel())
        out.filepath_raw, out.file_format = os.path.join(out_dir, "deaths_%s.png" % name), "PNG"
        out.save()
    os.remove(os.path.join(out_dir, "frame.png"))
    rig.animation_data.action = None
    for ob in [cam] + [g for g, *_ in shots.values() if g]:  # none of this belongs in the file
        bpy.data.objects.remove(ob)


# ---- build ---------------------------------------------------------------------------
body = gen_unit.build()
body, SHARDS = shatter_body(body)
CENTRE, PTS, part_verts = {}, {}, {}
for name, part, _, verts, _ in SHARDS:
    a = np.array(verts)
    PTS[name] = a
    CENTRE[name] = Vector((a.min(0) + a.max(0)) / 2)
    if name not in ("s_dish", "s_antenna_0"):  # they would inflate the collision hulls
        part_verts.setdefault(part, []).append(a)
part_verts["antenna"] = [PTS["s_antenna_0"]]
PART_PTS = {b: np.concatenate(v) for b, v in part_verts.items()}
PART_CENTRE = {b: Vector((p.min(0) + p.max(0)) / 2) for b, p in PART_PTS.items()}


def write_parts(out_dir, table):
    """What is left lying about: one loose thing per limb (and pads, ears, dish), its origin in its middle."""
    density = {"hips": 900, "chest": 700, "head": 700}
    groups = {}
    for name, part, tag, verts, faces in SHARDS:
        node = name if tag else part  # (a pad flies off by its own bone)
        groups.setdefault(node, []).append((verts, faces))
    rows, mats = [], list(body.data.materials)
    for node, group in groups.items():
        verts, faces = [], []
        for vs, fs in group:
            faces += [([a + len(verts) for a in idx], m, ns) for idx, m, ns in fs]
            verts += vs
        a = np.array(verts)
        lo, hi = a.min(0), a.max(0)
        mid, half = Vector((lo + hi) / 2), (hi - lo) / 2
        me = bpy.data.meshes.new("part")
        me.from_pydata([Vector(v) - mid for v in verts], [], [f[0] for f in faces])
        for m in mats:
            me.materials.append(m)
        me.polygons.foreach_set("material_index", [f[1] for f in faces])
        me.polygons.foreach_set("use_smooth", [f[1] != len(mats) - 1 for f in faces])
        me.update()
        me.normals_split_custom_set([n for f in faces for n in f[2]])
        kit.box_uv(me)
        ob = bpy.data.objects.new("part", me)
        bpy.context.scene.collection.objects.link(ob)
        model = "unit_p_" + node.replace("s_", "").replace(".", "_").lower()
        kit.export(ob, os.path.join(out_dir, model + ".glb"))
        bpy.data.objects.remove(ob)
        head = CENTRE[node] if node in CENTRE else Vector(J[node])
        d = mid - head
        half = np.maximum(half * 0.92, 0.02)  # (a little smaller than it looks: heaps lie closer)
        rows.append('    { node = "%s", model = "%s", offset = vec3(%.3f, %.3f, %.3f), half = vec3(%.3f, %.3f, %.3f), density = %d },\n'
                    % (node, model, d.x, d.z, -d.y, half[0], half[2], half[1], density.get(node, 1100)))
    with open(table, "w", encoding="utf-8", newline="\n") as f:
        f.write("-- GENERATED by tools/blender/build_deaths.py --parts: do not edit.\n"
                "-- What a dead UNIT-7 comes apart into (see foe_parts.lua): node, middle from it, half extents. Metres.\n"
                "UNIT_PARTS = {\n" + "".join(rows) + "}\n")
    print("DEATHS parts", len(rows))


if "--parts" in args:
    root = os.path.abspath(os.path.join(HERE, "..", ".."))
    write_parts(os.path.join(root, "assets", "models"), os.path.join(root, "assets", "scripts", "unit_parts.lua"))
    sys.exit(0)
rig = make_rig(body, SHARDS)
CLIPS = (("Hit", 2.2, lambda: hit_clip(SHARDS, HIT)), ("HitFlat", 2.2, lambda: hit_clip(SHARDS, FLAT)),
         ("Shatter", 2.2, lambda: shatter_clip(SHARDS)), ("Melt", 2.8, lambda: melt_clip(SHARDS)),
         ("Short", 2.2, lambda: short_clip(SHARDS)), ("Scorch", 3.0, lambda: scorch_clip(SHARDS)))
for name, length, make in CLIPS:
    write_clip(rig, SHARDS, name, length, make())
    print("DEATHS clip", name, length)
if "--preview" in args:
    preview(os.path.abspath(args[args.index("--preview") + 1]), rig, body)
for pb in rig.pose.bones:
    pb.location, pb.rotation_quaternion, pb.scale = (0, 0, 0), (1, 0, 0, 0), (1, 1, 1)
bpy.context.scene.frame_set(0)
bpy.ops.export_scene.gltf(
    filepath=os.path.normpath(OUT), export_format="GLB", export_yup=True, export_apply=False,
    export_skins=True, export_animations=True, export_animation_mode="NLA_TRACKS",
    export_force_sampling=True, export_frame_range=False, export_cameras=False, export_lights=False,
    export_materials="EXPORT", export_normals=True, export_texcoords=True)
print("DEATHS written:", os.path.normpath(OUT), os.path.getsize(OUT), "bytes")
