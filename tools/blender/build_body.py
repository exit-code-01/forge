"""tools/blender/build_body.py: the third-person body of the UNIT, with its clips.

Writes assets/models/unit_body.glb, unit_body_strider.glb and unit_body_drum.glb (the other legs) and
assets/scripts/body_clips.lua (what the game needs to know about each clip, measured from the
motion). The look is tools/gen_unit.py's robot with a finer skeleton and the player's glove
(assets/models/glove.glb) for a right forearm; the motion is in body_anim.py and body_moves.py.

    blender -b --factory-startup -P tools/blender/build_body.py
    ... -- --preview out_dir [--clips Run,Strike1]   # also frames for strips (tools/blender/body_strips.py)
    ... -- --only Idle,Run,Strike1                   # a quick build with a few clips
    ... -- --variant stock|strider|drum
"""
import math
import os
import re
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, ".."))
sys.dont_write_bytecode = True
import build_kit as kit  # noqa: E402
import gen_unit as gu  # noqa: E402
import body_anim as A  # noqa: E402
import body_moves  # noqa: E402

FPS = A.FPS
MODELS = os.path.join(ROOT, "assets", "models")
TABLE = os.path.join(ROOT, "assets", "scripts", "body_clips.lua")
GLOVE_SCALE = 0.85
GLOVE_AT = Vector((-0.336, 0.0, 0.83))  # just under the right elbow


def joints(variant):
    J = {"root": (0, 0, 0), "hips": (0, 0, 0.70), "spine": (0, 0, 0.80), "chest": (0, 0, 0.90),
         "head": (0, 0, 1.24), "antenna": (0.10, 0.02, 1.47)}
    P = {"hips": "root", "spine": "hips", "chest": "spine", "head": "chest", "antenna": "head"}
    legs = dict(gu.J)
    if variant == "strider":
        legs.update(gu.STRIDER_J)
    elif variant == "drum":
        legs.update(gu.DRUM_J)
        for n in ("hips", "spine", "chest", "head", "antenna"):
            J[n] = (J[n][0], J[n][1], J[n][2] - gu.DRUM_DROP)
    drop = gu.DRUM_DROP if variant == "drum" else 0.0
    ball = -0.165 if variant == "strider" else -0.10
    for side, s in (("L", 1), ("R", -1)):
        right = side == "R"
        J.update({"shoulder." + side: (s * 0.08, 0, 1.14 - drop), "upper_arm." + side: (s * 0.31, 0, 1.14 - drop),
                  "forearm." + side: (s * 0.33, 0, 0.86 - drop),
                  "hand." + side: (s * 0.336, 0, (0.571 if right else 0.625) - drop),
                  "grip." + side: (s * 0.336, 0, (0.47 if right else 0.50) - drop),
                  "thigh." + side: legs["thigh." + side], "shin." + side: legs["shin." + side],
                  "foot." + side: legs["foot." + side], "toe." + side: (legs["foot." + side][0], ball, 0.004)})
        P.update({"shoulder." + side: "chest", "upper_arm." + side: "shoulder." + side,
                  "forearm." + side: "upper_arm." + side, "hand." + side: "forearm." + side,
                  "grip." + side: "hand." + side, "thigh." + side: "hips", "shin." + side: "thigh." + side,
                  "foot." + side: "shin." + side, "toe." + side: "foot." + side})
    return J, P, ball


# ---- the mesh ---------------------------------------------------------------
def zrange(ob):
    zs = [(ob.matrix_world @ Vector(c)).z for c in ob.bound_box]
    return min(zs), max(zs)


def stock_foot(s, side):
    """gen_unit's treaded foot, cut at the ball so the toes can stay down when the heel lifts."""
    P = gu.P
    x = s * 0.12
    gu.disc((x, 0, 0.082), (1, 0, 0), 0.036, 0.085, gu.JOINT)
    P.box((x, -0.015, 0.048), (0.135, 0.170, 0.046), gu.SHELL, 0.018, 2)
    P.box((x, 0.062, 0.050), (0.095, 0.050, 0.055), gu.JOINT, 0.012, 2)
    P.box((x, -0.007, 0.014), (0.146, 0.186, 0.028), gu.RUBBER, 0.007, 2)
    for i in range(5):
        P.box((x, -0.078 + i * 0.036, 0.004), (0.148, 0.014, 0.008), gu.RUBBER, 0.0)
    gu.on("foot." + side)
    P.box((x, -0.135, 0.044), (0.128, 0.064, 0.038), gu.PLATE, 0.012, 2)
    P.cyl((x - 0.062, -0.103, 0.040), (x + 0.062, -0.103, 0.040), 0.017, gu.JOINT, n=14, bevel=0.003)
    P.box((x, -0.139, 0.014), (0.146, 0.074, 0.028), gu.RUBBER, 0.007, 2)
    for i in range(2):
        P.box((x, -0.150 + i * 0.036, 0.004), (0.148, 0.014, 0.008), gu.RUBBER, 0.0)
    gu.on("toe." + side)


def add_glove():
    """The first-person glove (without its suit sleeve) as the right forearm and hand."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=os.path.join(MODELS, "glove.glb"))
    new = [o for o in bpy.data.objects if o not in before]
    mesh = next(o for o in new if o.type == "MESH")
    mesh.data.transform(mesh.matrix_world)
    mesh.parent = None
    mesh.matrix_world = Matrix()
    for o in new:
        if o is not mesh:
            bpy.data.objects.remove(o)
    for i, m in enumerate(mesh.data.materials):
        base = re.sub(r"\.\d{3}$", "", m.name)
        if base != m.name and base in bpy.data.materials:
            mesh.data.materials[i] = bpy.data.materials[base]
    bpy.ops.object.select_all(action="DESELECT")
    mesh.select_set(True)
    bpy.context.view_layer.objects.active = mesh
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.remove_doubles(threshold=1e-5)
    bpy.ops.mesh.separate(type="LOOSE")
    bpy.ops.object.mode_set(mode="OBJECT")
    parts = [o for o in bpy.context.selected_objects if o.type == "MESH"]
    # the glove points +Y with its top +Z; hung on the arm it points down and its top faces forward
    R = Matrix(((-1, 0, 0), (0, 0, -1), (0, -1, 0)))
    place = Matrix.Translation(GLOVE_AT) @ (R * GLOVE_SCALE).to_4x4() @ Matrix.Translation((0, 0.07, 0))
    tags = {"forearm.R": [], "hand.R": []}
    for o in parts:
        ys = [v.co.y for v in o.data.vertices]
        lo, mid = min(ys), (min(ys) + max(ys)) / 2
        if lo < -0.1 or mid < -0.09:  # the sleeve and its folds
            bpy.data.objects.remove(o)
            continue
        o.data.transform(place)
        tags["hand.R" if mid >= 0.232 else "forearm.R"].append(o)
    return tags


def make_join(variant):
    original = gu.join

    def join():
        bpy.context.view_layer.update()
        parts, tags = [], []
        for ob, bone in zip(gu.P.parts, gu.bones, strict=True):
            lo, hi = zrange(ob)
            if bone == "chest" and hi <= 0.912:
                bone = "spine"
            if bone == "forearm.L" and hi <= 0.647:
                bone = "hand.L"
            if (bone == "forearm.R" and lo < 0.79) or (variant == "stock" and bone.startswith("foot.")):
                bpy.data.objects.remove(ob)
                continue
            parts.append(ob)
            tags.append(bone)
        gu.P.parts[:] = parts
        gu.bones[:] = tags
        if variant == "stock":
            for s, side in ((1, "L"), (-1, "R")):
                stock_foot(s, side)
        for bone, obs in add_glove().items():
            gu.P.parts.extend(obs)
            gu.on(bone)
        body = original()
        body.name = body.data.name = "UnitBody"
        return body
    return join, original


def build_mesh(variant):
    saved = dict(gu.J)
    gu.join, original = make_join(variant)
    try:
        body = gu.build(variant, toes=variant == "drum")
    finally:
        gu.join = original
        gu.J.clear()
        gu.J.update(saved)
    return body


def make_rig(mesh, J, parent):
    arm = bpy.data.armatures.new("UnitBodyRig")
    rig = bpy.data.objects.new("UnitBodyRig", arm)
    bpy.context.scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    for name, head in J.items():
        eb = arm.edit_bones.new(name)
        eb.head, eb.tail, eb.roll = head, (head[0], head[1], head[2] + 0.1), 0.0
    for name, p in parent.items():
        arm.edit_bones[name].parent = arm.edit_bones[p]
    bpy.ops.object.mode_set(mode="OBJECT")
    mesh.parent = rig
    mesh.modifiers.new("Armature", "ARMATURE").object = rig
    for pb in rig.pose.bones:
        pb.rotation_mode = "QUATERNION"
    return rig


# ---- baking -----------------------------------------------------------------
def pelvis_fixes(body, clip, controls):
    """The correction of every frame, smoothed so it never shows as a jerk."""
    need = [A.pelvis_fix(body, c) for c in controls]
    n = len(need) - 1 if clip.loop else len(need)

    def at(seq, i):
        return seq[i % n] if clip.loop else seq[min(n - 1, max(0, i))]
    weights = (1, 2, 3, 2, 1)
    soft = [sum((at(need, i + k - 2) * w for k, w in enumerate(weights)), Vector()) / 9 for i in range(n)]
    # never less than a frame needs on its own
    out = [Vector([a if abs(a) > abs(b) else b for a, b in zip(at(need, i), soft[i])]) for i in range(n)]
    return out + [out[0]] if clip.loop else out


def bake(body, clip):
    times = [i / FPS for i in range(clip.frames + 1)]
    controls = [clip.fn(t) for t in times]
    if clip.loop:
        controls[-1] = controls[0]
    fixes = pelvis_fixes(body, clip, controls)
    frames, infos = [], []
    for c, d in zip(controls, fixes):
        M, R, info = A.solve(body, c, d)
        frames.append((M, R))
        infos.append(info)
    A.antenna_overlap(body, frames, clip.loop)
    return controls, frames, infos


def write_action(rig, name, frames):
    rest = {b.name: b.matrix_local.copy() for b in rig.data.bones}
    parents = {b.name: b.parent.name if b.parent else None for b in rig.data.bones}
    rig.animation_data_create()
    ad = rig.animation_data
    ad.action = None
    prev = {}
    for f, (M, _) in enumerate(frames):
        for b, m in M.items():
            p = parents[b]
            local = (M[p].inverted() @ m) if p else m
            loc, q, _s = (rest[b].inverted() @ local @ rest[b]).decompose()
            if b in prev:
                q.make_compatible(prev[b])
            prev[b] = q
            pb = rig.pose.bones[b]
            pb.rotation_quaternion = q
            pb.keyframe_insert("rotation_quaternion", frame=f)
            pb.location = loc if b in ("root", "hips") else (0, 0, 0)
            pb.keyframe_insert("location", frame=f)
    act = ad.action
    act.name = name
    track = ad.nla_tracks.new()
    track.name = name
    track.strips.new(name, 0, act)
    track.mute = True
    ad.action = None
    return act


# ---- measuring --------------------------------------------------------------
def bone_verts(mesh):
    names = [g.name for g in mesh.vertex_groups]
    out = {}
    for v in mesh.data.vertices:
        out.setdefault(names[v.groups[0].group], []).append((*v.co, 1.0))
    return {k: np.array(v) for k, v in out.items()}


def lowest(verts, M, only=None):
    z = 10.0
    for b, v in verts.items():
        if only is None or b in only:
            z = min(z, float((v @ np.array(M[b])[2]).min()))
    return z


def measure(body, verts, clip, controls, frames, infos):
    J = body.J
    n = len(frames)
    r = {"height": 0.0, "slide": 0.0, "floor": 0.0, "loop": 0.0, "jump": 0.0, "turn": 0.0, "miss": 0.0, "short": 0.0}
    vel = Vector((clip.vel[0], clip.vel[1], 0))
    speeds = []
    for side, k in (("L", 0), ("R", 1)):
        ankle = J["foot." + side]
        sole = {"heel": Vector((ankle.x, ankle.y + 0, 0)), "ball": Vector((ankle.x, body.ball, 0))}
        sole["heel"].y = body.heel
        start = {}
        prev = None
        for i in range(n):
            f = controls[i]["foot" + side]
            down = f[2] <= 0.0015
            if clip.planted:
                down = clip.planted((i / FPS / clip.len) % 1.0)[k]
            if not down:
                start, prev = {}, None
                continue
            M = frames[i][0]
            r["height"] = max(r["height"], abs(lowest(verts, M, ("foot." + side, "toe." + side))))
            r["short"] = max(r["short"], infos[i]["short" + side])
            pts = {}
            if f[3] >= -0.5:
                pts["ball"] = M["toe." + side] @ sole["ball"] + vel * (i / FPS)
            if f[3] <= 0.5:
                pts["heel"] = M["foot." + side] @ sole["heel"] + vel * (i / FPS)
            for key in list(start):
                if key not in pts:
                    del start[key]
            for key, p in pts.items():
                if key not in start:
                    start[key] = p
                d = p - start[key]
                d.z = 0
                r["slide"] = max(r["slide"], d.length)
                if prev and key in prev and clip.loop:
                    step = (p - vel * (i / FPS)) - (prev[key] - vel * ((i - 1) / FPS))
                    speeds.append(math.hypot(step.x, step.y) * FPS)
            prev = pts
    for i in range(n):
        M = frames[i][0]
        if lowest(verts, M) < r["floor"]:
            r["floor"] = lowest(verts, M)
            r["floorat"] = "%s@%d" % (min(verts, key=lambda b: lowest(verts, M, (b,))), i)
        for s in "LR":
            if infos[i]["miss" + s] > r["miss"]:
                r["miss"], r["missat"] = infos[i]["miss" + s], "%s@%d" % (s, i)
        if i:
            P = frames[i - 1][0]
            for b in M:
                a, c = M[b] @ J[b], P[b] @ J[b]
                a, c = a - M["root"].translation, c - P["root"].translation
                if (a - c).length > r["jump"]:
                    r["jump"], r["jumpat"] = (a - c).length, "%s@%d" % (b, i)
                if b != "antenna":
                    q = M[b].to_quaternion().rotation_difference(P[b].to_quaternion())
                    ang = q.angle if q.angle <= math.pi else 2 * math.pi - q.angle
                    if math.degrees(ang) > r["turn"]:
                        r["turn"], r["turnat"] = math.degrees(ang), "%s@%d" % (b, i)
    if clip.loop:
        a, b = frames[0][0], frames[-1][0]
        r["loop"] = max((a[k] @ J[k] - b[k] @ J[k]).length for k in a)
    if speeds:
        r["speed"] = float(np.median(speeds))
    return r


def table_row(body, clip, frames, infos, m):
    row = {"len": round(clip.len, 3)}
    if clip.loop:
        row["loop"] = "true"
    if "speed" in clip.meta:
        row["speed"] = round(m["speed"], 2)
    end = frames[-1][0]["root"].translation
    if math.hypot(end.x, end.y) > 0.01 and not clip.loop:
        row["travel"] = round(math.hypot(end.x, end.y), 2)
    side = clip.meta.get("hit_hand")
    if side:
        g = [infos[i]["grip" + side] for i in range(len(frames))]
        speed = [(g[i] - g[i - 1]).length * FPS if i else 0.0 for i in range(len(g))]
        # the blow is in the first two thirds; the way back can be fast too
        window = max(2, int(len(g) * 0.72))
        peak = max(range(window), key=lambda i: speed[i])
        lo = peak
        while lo > 1 and speed[lo - 1] >= 0.6 * speed[peak]:
            lo -= 1
        shoulder = [frames[i][0]["upper_arm." + side] @ body.J["upper_arm." + side] for i in range(len(g))]
        far = peak
        while far + 1 < len(g) and (-(g[far + 1] - frames[far + 1][0]["root"].translation).y
                                    > -(g[far] - frames[far][0]["root"].translation).y + 0.004):
            far += 1
        rel = g[far] - frames[far][0]["root"].translation
        lo = max(1, min(lo, far - 1))  # never thinner than two frames: the game must not miss it
        row["hit"] = "{%.3f, %.3f}" % ((lo - 1) / FPS, far / FPS)
        row["reach"] = round(-rel.y, 2)
        row["hand"] = '"hand.%s"' % side
        m["hit"] = "hit %s reach %.2f height %.2f arm %.2f peak %.1f m/s" % (
            row["hit"], -rel.y, rel.z, (g[far] - shoulder[far]).length, speed[peak])
    if "cut" in clip.meta:
        row["cut"] = round(clip.meta["cut"], 3)
    return row


def write_table(rows):
    order = ("len", "loop", "speed", "travel", "hit", "reach", "hand", "cut")
    with open(TABLE, "w", newline="\n") as f:
        f.write("-- GENERATED by tools/blender/build_body.py: do not edit; change the motion there and build again.\n"
                "-- Clips of assets/models/unit_body.glb and unit_body_strider.glb. Seconds and metres.\n"
                "-- speed: ground speed at which the planted feet do not slide. travel: distance the root bone moves.\n"
                "-- hit = {from, to}: while the blow can land; reach: how far ahead of the root the palm is then.\n"
                "-- cut: from this time the next move may start.\n"
                "BODY_CLIPS = {\n")
        for name, row in rows:
            f.write("    %s = { %s },\n" % (name, ", ".join("%s = %s" % (k, row[k]) for k in order if k in row)))
        f.write("}\n")


# ---- preview frames ---------------------------------------------------------
def preview(rig, mesh, clips, baked, out):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "MATERIAL"
    scene.display.shading.show_cavity = True
    scene.display.render_aa = "5"
    for m in mesh.data.materials:
        base = re.sub(r"\.\d{3}$", "", m.name)
        if base in kit.MATS:
            m.diffuse_color = (*kit.MATS[base][0], 1.0)
    scene.render.resolution_x, scene.render.resolution_y = 260, 320
    scene.render.film_transparent = True

    def bar(name, size, at, colour):
        me = bpy.data.meshes.new(name)
        x, y, z = (s / 2 for s in size)
        me.from_pydata([(i * x, j * y, k * z) for i in (-1, 1) for j in (-1, 1) for k in (-1, 1)], [],
                       [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
        mat = bpy.data.materials.new(name)
        mat.diffuse_color = (*colour, 1)
        me.materials.append(mat)
        ob = bpy.data.objects.new(name, me)
        ob.location = at
        scene.collection.objects.link(ob)
        return ob
    bar("ground", (1.0, 8.0, 0.006), (0, -1.0, -0.004), (0.05, 0.05, 0.06))
    for i in range(-10, 8):
        bar("tick%d" % i, (1.02, 0.015, 0.012), (0, i * 0.5, -0.004), (0.8, 0.5, 0.1))
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    scene.collection.objects.link(cam)
    scene.camera = cam
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = 2.25
    views = {"side": Vector((-1, 0, 0.06)), "quarter": Vector((-0.62, -0.75, 0.30))}
    for clip in clips:
        act = bpy.data.actions[clip.name]
        rig.animation_data.action = act
        if act.slots:
            rig.animation_data.action_slot = act.slots[0]
        frames = baked[clip.name][1]
        count = 8
        span = clip.frames if clip.loop else clip.frames
        picks = [round(i * span / (count if clip.loop else count - 1)) for i in range(count)]
        for vn, d in views.items():
            d = d.normalized()
            for i, f in enumerate(picks):
                scene.frame_set(f)
                root = frames[f][0]["root"].translation
                look = Vector((root.x, root.y - 0.08, 0.86))
                cam.location = look + d * 6
                cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
                scene.render.filepath = os.path.join(out, "%s__%s__%d.png" % (clip.name, vn, i))
                bpy.ops.render.render(write_still=True)
    rig.animation_data.action = None


# ---- main -------------------------------------------------------------------
def export(path):
    bpy.ops.export_scene.gltf(
        filepath=os.path.normpath(path), export_format="GLB", export_yup=True, export_apply=False,
        export_skins=True, export_animations=True, export_animation_mode="NLA_TRACKS",
        export_force_sampling=True, export_frame_range=False, export_cameras=False, export_lights=False,
        export_optimize_animation_size=False, export_materials="EXPORT", export_normals=True, export_texcoords=True)


def run(variant, only, prev_dir, prev_clips):
    mesh = build_mesh(variant)
    bpy.context.scene.render.fps = FPS
    J, parent, ball = joints(variant)
    body = A.Body(J, parent, {"strider": 0.10, "drum": 0.095}.get(variant, 0.086), ball, 0.0)
    body.drop = gu.DRUM_DROP if variant == "drum" else 0.0
    rig = make_rig(mesh, J, parent)
    mesh.data.calc_loop_triangles()
    tris = len(mesh.data.loop_triangles)
    print("BODY %s triangles %d bones %d" % (variant, tris, len(J)))
    assert tris < 45000
    clips = [c for c in body_moves.all_clips(body) if not only or c.name in only]
    verts = bone_verts(mesh)
    rows, baked = [], {}
    for clip in clips:
        controls, frames, infos = bake(body, clip)
        baked[clip.name] = (controls, frames, infos)
        write_action(rig, clip.name, frames)
        m = measure(body, verts, clip, controls, frames, infos)
        rows.append((clip.name, table_row(body, clip, frames, infos, m)))
        print("M %-7s %-11s len %.3f height %.1fcm slide %.1fcm floor %.1fcm loop %.2fcm jump %.0fcm turn %.0fdeg "
              "handmiss %.0fcm legshort %.1fcm %s %s" % (
                  variant, clip.name, clip.len, m["height"] * 100, m["slide"] * 100, m["floor"] * 100, m["loop"] * 100,
                  m["jump"] * 100, m["turn"], m["miss"] * 100, m["short"] * 100,
                  ("speed %.2f " % m["speed"] if "speed" in clip.meta else "") + "[turn %s floor %s miss %s]" % (m.get("turnat"), m.get("floorat"), m.get("missat")), m.get("hit", "")))
    for pb in rig.pose.bones:
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.location = (0, 0, 0)
    bpy.context.scene.frame_set(0)
    path = os.path.join(MODELS, "unit_body.glb" if variant == "stock" else "unit_body_%s.glb" % variant)
    export(path)
    print("BODY written %s %d bytes, %d clips" % (os.path.basename(path), os.path.getsize(path), len(clips)))
    if variant == "stock" and not only:  # a quick build must not shorten the game's table
        write_table(rows)
    if prev_dir:
        preview(rig, mesh, [c for c in clips if not prev_clips or c.name in prev_clips], baked, prev_dir)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []

    def arg(name, default=None):
        return args[args.index(name) + 1] if name in args else default
    only = set(arg("--only", "").split(",")) - {""}
    shown = set(arg("--clips", "").split(",")) - {""}
    out = arg("--preview")
    variant = arg("--variant")
    for v in ([variant] if variant else ["stock", "strider", "drum"]):
        run(v, only, os.path.abspath(out) if out and v == (variant or "stock") else None, shown)
