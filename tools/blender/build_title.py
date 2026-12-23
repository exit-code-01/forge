"""The letters of the title as glowing tubes in metal channels, one model per letter.

    blender -b --factory-startup -P tools/blender/build_title.py -- assets/models

title_S.glb ... each 1 m tall, its left edge at x = 0, its foot at y = 0, facing +Z (engine). The
tube is material title_tube: dark glass, lit by the game (forge.scene.setEmissive). The shapes
are the strokes of GameUi.cpp's nameGlyphs. Our own work, CC0.
"""
import bpy, math, os, sys
from mathutils import Vector
OUT = sys.argv[sys.argv.index("--") + 1]
G = {"S": [[(.56, 0), (0, 0), (0, .5), (.56, .5), (.56, 1), (0, 1)]], "A": [[(0, 1), (0, 0), (.6, 0), (.6, 1)], [(.17, .6), (.43, .6)]],
     "F": [[(.52, 0), (0, 0), (0, 1)], [(.17, .5), (.44, .5)]], "E": [[(.52, 0), (0, 0), (0, 1), (.52, 1)], [(.17, .5), (.44, .5)]],
     "K": [[(0, 0), (0, 1)], [(.54, 0), (.15, .5), (.54, 1)]], "P": [[(0, 1), (0, 0), (.56, 0), (.56, .56), (.17, .56)]],
     "I": [[(0, 0), (0, 1)]], "N": [[(0, 1), (0, 0), (.58, 0), (.58, 1)]], "G": [[(.58, 0), (0, 0), (0, 1), (.58, 1), (.58, .52), (.3, .52)]]}


def rounded(p, radius=0.17, steps=9):
    out = [Vector(p[0])]
    for k in range(1, len(p) - 1):
        c = Vector(p[k])
        a, b = Vector(p[k - 1]) - c, Vector(p[k + 1]) - c
        r = min(radius, a.length / 2, b.length / 2)
        a, b = a.normalized(), b.normalized()
        out += [c + a * ((1 - i / steps) ** 2 * r) + b * ((i / steps) ** 2 * r) for i in range(steps + 1)]
    return out + [Vector(p[-1])]


def material(name, color, rough, metal):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value, b.inputs["Metallic"].default_value = rough, metal
    return m


def sweep(path, profile, z):
    """A closed profile (sideways, depth) along a flat path; capped."""
    P = [Vector((q.x, 1 - q.y)) for q in path]
    v, f = [], []
    n = len(profile)
    for k, c in enumerate(P):
        t = (P[min(k + 1, len(P) - 1)] - P[max(k - 1, 0)]).normalized()
        side = Vector((-t.y, t.x))
        for s, d in profile:
            q = c + side * s
            v.append((q.x, -(z + d), q.y))  # Blender: front is -Y
        if k:
            for i in range(n):
                a, b = (k - 1) * n + i, (k - 1) * n + (i + 1) % n
                f.append((a, b, b + n, a + n))
    f.append(tuple(range(n - 1, -1, -1)))
    f.append(tuple(range((len(P) - 1) * n, len(P) * n)))
    return v, f


def longer(p, by):  # the channel reaches a little past the tube
    a, b = (p[0] - p[1]).normalized(), (p[-1] - p[-2]).normalized()
    return [p[0] + a * by] + p[1:-1] + [p[-1] + b * by]


tube = [(0.030 * math.cos(2 * math.pi * i / 16), 0.030 * math.sin(2 * math.pi * i / 16)) for i in range(16)]
W, T, D = 0.075, 0.012, 0.115  # channel: half width, wall, depth
channel = [(-W, -D / 2), (W, -D / 2), (W, D / 2), (W - T, D / 2), (W - T, -D / 2 + T), (-W + T, -D / 2 + T), (-W + T, D / 2), (-W, D / 2)]
for name, strokes in G.items():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = [material("title_tube", (.85, .9, .95), .25, 0), material("pbr_painted_metal.dark", (.1, .11, .12), .4, .6)]
    V, F, M, smooth = [], [], [], []
    for s in strokes:
        path = rounded(s)
        for k, (v, f) in enumerate((sweep(path, tube, 0.022), sweep(longer(path, 0.045), channel, 0.0))):
            base = len(V)
            V += v
            F += [tuple(i + base for i in q) for q in f]
            M += [k] * len(f)
            smooth += [k == 0] * len(f)
    me = bpy.data.meshes.new(name)
    me.from_pydata(V, [], F)
    for m in mats:
        me.materials.append(m)
    me.polygons.foreach_set("material_index", M)
    me.polygons.foreach_set("use_smooth", smooth)
    o = bpy.data.objects.new("title_" + name, me)
    bpy.context.scene.collection.objects.link(o)
    bpy.context.view_layer.objects.active = o
    o.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, f"title_{name}.glb"), export_format="GLB", use_selection=True, export_yup=True, export_texcoords=False)
    print("OUT", name, sum(len(q) - 2 for q in F))
