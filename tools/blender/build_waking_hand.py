"""UNIT-7's glove once more, with fingers that move: for the moment it first looks at its hand.

    blender -b --factory-startup -P tools/blender/build_waking_hand.py -- assets/models

Reads glove.glb (tools/blender/build_kit.py) and writes glove_wakes.glb: the same shape and
materials, its three prongs hung on bones, and one clip, "try": each finger once, then all of
them together. assets/scripts/boot.lua holds it before the eye. Our own work, CC0.
"""
import math, os, sys
import bpy
from mathutils import Matrix, Quaternion, Vector

OUT = sys.argv[sys.argv.index("--") + 1]
FPS = 30
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=os.path.join(OUT, "glove.glb"))
mesh = next(o for o in bpy.data.objects if o.type == "MESH")
mesh.data.transform(mesh.matrix_world)
mesh.parent, mesh.matrix_world = None, Matrix()
for o in [o for o in bpy.data.objects if o is not mesh]:
    bpy.data.objects.remove(o)
bpy.context.view_layer.objects.active = mesh
mesh.select_set(True)

# Which loose piece a vertex belongs to (the import splits hard edges: join by place first).
parent = list(range(len(mesh.data.vertices)))


def root(i):
    while parent[i] != i:
        parent[i] = parent[parent[i]]
        i = parent[i]
    return i


place = {}
for v in mesh.data.vertices:
    key = tuple(round(c, 4) for c in v.co)
    parent[root(v.index)] = root(place.setdefault(key, v.index))
for e in mesh.data.edges:
    parent[root(e.vertices[0])] = root(e.vertices[1])
pieces = {}
for v in mesh.data.vertices:
    pieces.setdefault(root(v.index), []).append(v.index)

low = min(v.co.y for v in mesh.data.vertices)
high = max(v.co.y for v in mesh.data.vertices)
print("glove along y:", round(low, 3), round(high, 3), "pieces:", len(pieces))
groups = {"hand": []}
fingers = []
for ids in pieces.values():
    mid = sum((mesh.data.vertices[i].co for i in ids), Vector()) / len(ids)
    out = math.hypot(mid.x, mid.z)
    if mid.y > high - 0.10 and out > 0.045:
        fingers.append((round(math.degrees(math.atan2(mid.z, mid.x))) % 360, mid, ids))
    else:
        groups["hand"] += ids
angles = sorted({a // 10 for a, _, _ in fingers})
print("finger pieces:", [(a, tuple(round(c, 3) for c in m), len(i)) for a, m, i in fingers])
assert len(fingers) == 6, len(fingers)
bones = {}
for a, mid, ids in fingers:
    n = angles.index(a // 10) + 1
    same = [m.y for b, m, _ in fingers if b // 10 == a // 10]
    name = ("finger." if mid.y == min(same) else "tip.") + str(n)
    groups[name] = ids
    ys = [mesh.data.vertices[i].co.y for i in ids]
    bones[name] = (mid, min(ys))

arm = bpy.data.objects.new("glove_wakes", bpy.data.armatures.new("glove_wakes"))
bpy.context.scene.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode="EDIT")
hand = arm.data.edit_bones.new("hand")
hand.head, hand.tail = (0, 0, 0), (0, 0.2, 0)
for n in (1, 2, 3):
    for kind in ("finger.", "tip."):
        mid, foot = bones[f"{kind}{n}"]
        b = arm.data.edit_bones.new(f"{kind}{n}")
        b.head = (mid.x, foot + 0.006, mid.z)
        b.tail = (mid.x, foot + 0.056, mid.z)
        b.parent = hand if kind == "finger." else arm.data.edit_bones[f"finger.{n}"]
bpy.ops.object.mode_set(mode="OBJECT")
for name, ids in groups.items():
    mesh.vertex_groups.new(name=name).add(ids, 1.0, "REPLACE")
mesh.parent = arm
mesh.modifiers.new("arm", "ARMATURE").object = arm

# ---- the clip: (seconds, degrees outward at the root, at the tip)
KEYS = {}
for n in (1, 2, 3):
    t = 0.12 + 0.24 * (n - 1)
    KEYS[n] = [(0.0, 0, 0), (t, 0, 0), (t + 0.10, 27, 16), (t + 0.17, 24, 13), (t + 0.27, -3, -4), (t + 0.32, 0, 0),
               (1.06, 0, 0), (1.20, 31, 20), (1.38, 29, 18), (1.52, -17, -13), (1.66, -15, -11), (1.86, 0, 0), (1.95, 0, 0)]
arm.animation_data_create()
action = bpy.data.actions.new("try")
arm.animation_data.action = action
for n, keys in KEYS.items():
    for kind, col in (("finger.", 1), ("tip.", 2)):
        pb = arm.pose.bones[f"{kind}{n}"]
        pb.rotation_mode = "QUATERNION"
        mid = bones[f"{kind}{n}"][0]
        outward = Vector((mid.x, 0, mid.z)).normalized()
        axis = Vector((0, 1, 0)).cross(outward)
        rest = pb.bone.matrix_local.to_quaternion()
        for k in keys:
            q = Quaternion(axis, math.radians(k[col]))
            pb.rotation_quaternion = rest.inverted() @ q @ rest
            pb.keyframe_insert("rotation_quaternion", frame=1 + k[0] * FPS)
bpy.context.scene.render.fps = FPS
bpy.context.scene.frame_start, bpy.context.scene.frame_end = 1, 1 + round(1.95 * FPS)
path = os.path.join(OUT, "glove_wakes.glb")
bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", export_yup=True, export_skins=True, export_animations=True,
                          export_animation_mode="ACTIONS", export_force_sampling=True, export_cameras=False,
                          export_lights=False, export_materials="EXPORT", export_texcoords=True)
print("OUT", path, os.path.getsize(path))
