"""Builds the realistic outdoor models (srf_* and spl_*), one GLB per model, in real metres.

Run:  blender -b --factory-startup -P tools/blender/build_outdoor.py -- <source dir> <out dir> [names...]

<source dir> holds Poly Haven (CC0) downloads, one folder per asset id: the 1K glTF
package (<id>/<id>_1k.gltf, .bin, textures/). Needed ids: rock_09 rock_07
namaqualand_boulder_04 boulder_01 rock_moss_set_01 barrel_03 Barrel_01
wooden_crate_02 old_military_crate tree_stump_01 dead_tree_trunk fern_02 shrub_03
weed_plant_02 fir_sapling. The glTF packages of the foliage assets carry no alpha, so
also fetch their 1K PNG "Alpha" maps (https://polyhaven.com/a/<id>) into textures/:
fern_02_alpha_1k.png shrub_03_alpha_1k.png weed_plant_02_alpha_1k.png
fir_sapling_twigs_alpha_1k.png.

Origin is bottom centre, engine +Y up, engine +Z = Blender -Y. Import scale is 1.
Hard-surface models and tree trunks use pbr_* / emit_* names (engine material library).
Models named in TERRAIN are re-shaded from assets/models: normals only.
"""
import json
import math
import os
import random
import random
import struct
import sys
import tempfile

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.kdtree import KDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_fixtures as fx  # noqa: E402
import build_kit as kit  # noqa: E402

DARK, METAL, STEEL, RUBBER = "pbr_painted_metal.dark", "pbr_metal.dark", "pbr_metal", "pbr_rubber"
PAINT, ORANGE, CONC, CORR = "pbr_painted_metal", "pbr_painted_metal.orange", "pbr_floor_concrete", "pbr_corrugated"
OLIVE, RUST, HAZ, DAM, PLATE = "pbr_painted_metal.olive", "pbr_corrugated.rust", "pbr_hazard", "pbr_dam_concrete", "pbr_diamond_plate"
kit.MATS.update({
    OLIVE: ((0.30, 0.33, 0.23), 0.55, 0.1, 1.7, None),
    RUST: ((0.42, 0.20, 0.10), 0.75, 0.1, 1.0, None),
    "pbr_painted_metal.oxide": ((0.34, 0.11, 0.07), 0.6, 0.15, 1.7, None),
    DAM: ((0.78, 0.77, 0.73), 0.9, 0.0, 2.5, None),
    "pbr_bark": ((0.30, 0.23, 0.17), 0.95, 0.0, 1.0, None),
    "srf_lamp_blue": ((0.10, 0.28, 1.0), 0.4, 0.0, 1.0, (0.1, 0.35, 1.0)),
    "pod_glass": ((0.62, 0.74, 0.80), 0.1, 0.0, 1.0, None),
    "pod_mist": ((0.60, 0.66, 0.70), 1.0, 0.0, 1.0, None),
    "shaft_glass": ((0.35, 0.55, 0.62), 0.2, 0.0, 1.0, None),
    "shaft_sleeper": ((0.10, 0.12, 0.13), 0.8, 0.0, 1.0, None),
    "shaft_lamp": ((0.2, 0.7, 0.8), 0.4, 0.0, 1.0, (0.2, 0.8, 1.0)),
    "shaft_lamp_b": ((0.8, 0.5, 0.1), 0.4, 0.0, 1.0, (1.0, 0.5, 0.1)),
    "srf_daylight": ((0.85, 0.92, 1.0), 0.6, 0.0, 1.0, (0.8, 0.9, 1.0)),
    "emit_warm": ((1.0, 0.86, 0.66), 0.4, 0.0, 1.0, (1.0, 0.62, 0.28)),
    "pbr_wood_end": ((0.42, 0.33, 0.24), 0.9, 0.0, 0.6, None),
})

# target sizes in Blender axes (x, depth, height): old bounds x import.ini scale
SIZE = {
    "srf_rock_large_a": (2.35, 3.05, 0.80), "srf_rock_large_c": (3.19, 3.05, 0.96),
    "srf_rock_tall_b": (2.29, 2.31, 2.65), "srf_stone_large_b": (2.30, 3.05, 1.29),
    "srf_stone_tall_a": (2.95, 2.05, 2.99), "srf_stone_small_c": (1.08, 1.08, 0.38),
    "srf_barrel": (0.64, 0.64, 0.93), "srf_barrels": (1.62, 1.47, 1.05),
    "srf_crate": (0.75, 0.75, 0.75), "srf_crate_large": (0.75, 1.50, 0.75),
    "srf_stump_old": (1.07, 1.11, 0.80), "srf_stump_tall": (1.07, 1.11, 2.0),
    "srf_log_large": (3.0, 1.55, 1.18), "srf_plant_flat": (0.81, 0.81, 0.80),
    "srf_bush_a": (1.58, 1.58, 0.98), "srf_bush_detailed": (2.11, 2.11, 1.26),
    "srf_bush_large": (1.68, 1.51, 1.09), "srf_grass_leafs": (0.70, 0.77, 0.43),
    "srf_tree_pine_a": (3.20, 3.15, 6.12), "srf_tree_pine_b": (3.40, 3.55, 7.26),
    "srf_tree_tall": (3.05, 3.35, 6.75), "srf_tree_oak": (4.80, 4.20, 6.83),
    "srf_tree_dead": (4.08, 3.70, 8.94),
}

SRC = ""


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


# ---------------------------------------------------------------- GLB writer for textured models
def pack_glb(path, prims, name):
    """prims: list of (material dict, positions, normals, uvs, indices) in Blender axes, UV origin bottom-left.
    A material is {name, color, rough, metal, images: {base, normal, orm}, mask}."""
    blob = bytearray()
    g = {"asset": {"version": "2.0", "generator": "build_outdoor.py"}, "scene": 0, "scenes": [{"nodes": [0]}],
         "nodes": [{"mesh": 0, "name": name}], "meshes": [{"name": name, "primitives": []}], "materials": [],
         "accessors": [], "bufferViews": [], "buffers": []}
    images = {}

    def view(data, target=None):
        while len(blob) % 4:
            blob.append(0)
        v = {"buffer": 0, "byteOffset": len(blob), "byteLength": len(data)}
        if target:
            v["target"] = target
        blob.extend(data)
        g["bufferViews"].append(v)
        return len(g["bufferViews"]) - 1

    def acc(arr, comp, typ, target, bounds=False):
        a = {"bufferView": view(arr.tobytes(), target), "componentType": comp, "count": len(arr), "type": typ}
        if bounds:
            a["min"], a["max"] = [float(x) for x in arr.min(0)], [float(x) for x in arr.max(0)]
        g["accessors"].append(a)
        return len(g["accessors"]) - 1

    def tex(file):
        if file not in images:
            g.setdefault("images", [])
            g.setdefault("textures", [])
            g.setdefault("samplers", [{"wrapS": 10497, "wrapT": 10497, "magFilter": 9729, "minFilter": 9987}])
            data = open(file, "rb").read()
            mime = "image/png" if file.endswith(".png") else "image/jpeg"
            g["images"].append({"bufferView": view(data), "mimeType": mime})
            g["textures"].append({"source": len(g["images"]) - 1, "sampler": 0})
            images[file] = len(g["textures"]) - 1
        return {"index": images[file]}

    for mat, pos, nor, uv, idx in prims:
        pbr = {"baseColorFactor": [*mat.get("color", (1, 1, 1)), 1.0],
               "metallicFactor": mat.get("metal", 1.0), "roughnessFactor": mat.get("rough", 1.0)}
        m = {"name": mat["name"], "pbrMetallicRoughness": pbr}
        im = mat.get("images")
        if im:
            pbr["baseColorTexture"] = tex(im["base"])
            if im.get("normal"):
                m["normalTexture"] = tex(im["normal"])
            if im.get("orm"):
                pbr["metallicRoughnessTexture"] = tex(im["orm"])
                m["occlusionTexture"] = tex(im["orm"])
        if mat.get("mask"):
            m.update(alphaMode="MASK", alphaCutoff=0.45, doubleSided=True)
        g["materials"].append(m)
        yup = lambda a: np.stack([a[:, 0], a[:, 2], -a[:, 1]], 1).astype(np.float32)
        t = np.stack([uv[:, 0], 1.0 - uv[:, 1]], 1).astype(np.float32)
        big = len(pos) > 65535
        ind = idx.astype(np.uint32 if big else np.uint16)
        g["meshes"][0]["primitives"].append({
            "attributes": {"POSITION": acc(yup(pos), 5126, "VEC3", 34962, True),
                           "NORMAL": acc(yup(nor), 5126, "VEC3", 34962), "TEXCOORD_0": acc(t, 5126, "VEC2", 34962)},
            "indices": acc(ind, 5125 if big else 5123, "SCALAR", 34963), "material": len(g["materials"]) - 1})
    g["buffers"].append({"byteLength": len(blob)})
    js = json.dumps(g, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    blob.extend(b"\0" * (-len(blob) % 4))
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 28 + len(js) + len(blob)))
        f.write(struct.pack("<II", len(js), 0x4E4F534A) + js)
        f.write(struct.pack("<II", len(blob), 0x004E4942) + bytes(blob))


def arrays(corners):
    """corners: iterable of triangles, each three (pos, normal, uv) -> indexed arrays."""
    seen, pos, nor, uv, idx = {}, [], [], [], []
    for tri in corners:
        for p, n, t in tri:
            key = (round(p[0], 5), round(p[1], 5), round(p[2], 5), round(n[0], 3), round(n[1], 3), round(n[2], 3),
                   round(t[0], 5), round(t[1], 5))
            i = seen.get(key)
            if i is None:
                i = seen[key] = len(pos)
                pos.append(p)
                nor.append(n)
                uv.append(t)
            idx.append(i)
    return np.array(pos, dtype=float), np.array(nor, dtype=float), np.array(uv, dtype=float), np.array(idx)


def object_corners(ob):
    me = ob.data
    me.calc_loop_triangles()
    uv = me.uv_layers[0].data
    normals = me.corner_normals
    for t in me.loop_triangles:
        yield [(tuple(me.vertices[me.loops[li].vertex_index].co), tuple(normals[li].vector), tuple(uv[li].uv))
               for li in t.loops]


# ---------------------------------------------------------------- textures
def pixels(path, size, data=False):
    im = bpy.data.images.load(path, check_existing=False)
    if data:
        im.colorspace_settings.name = "Non-Color"
    if im.size[0] != size:
        im.scale(size, size)
    a = np.empty(size * size * 4, dtype=np.float32)
    im.pixels.foreach_get(a)
    bpy.data.images.remove(im)
    return a.reshape(size, size, 4)


def save_image(a, name):
    """a: HxWx3 or HxWx4 floats, row 0 = bottom (Blender order). Returns the file path."""
    h, w = a.shape[:2]
    alpha = a.shape[2] == 4
    path = os.path.join(tempfile.gettempdir(), "forge_outdoor_%d_%s.%s" % (os.getpid(), name, "png" if alpha else "jpg"))
    rgba = np.ones((h, w, 4), dtype=np.float32)
    rgba[..., :a.shape[2]] = a
    im = bpy.data.images.new(name, w, h, alpha=alpha)
    im.pixels.foreach_set(rgba.ravel())
    sc = bpy.context.scene
    sc.view_settings.view_transform = "Standard"
    st = sc.render.image_settings
    st.file_format = "PNG" if alpha else "JPEG"
    st.color_mode = "RGBA" if alpha else "RGB"
    st.quality = 88
    st.compression = 90
    im.filepath_raw = path
    im.file_format = st.file_format
    im.save(filepath=path, quality=88)
    bpy.data.images.remove(im)
    return path


def tex_file(asset, suffix, prefix=None):
    return os.path.join(SRC, asset, "textures", "%s_%s_1k.%s" % (prefix or asset, suffix,
                                                               "png" if suffix == "alpha" else "jpg"))


ROCK_ALBEDO = (0.25, 0.22, 0.19)  # linear mean every rock is graded to: one geology


def grade(rgb, uv):
    """Desaturates an sRGB base colour and moves its linear mean over the mesh (sample points `uv`) to ROCK_ALBEDO."""
    lin = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    lum = lin @ np.array((0.2126, 0.7152, 0.0722), np.float32)
    lin = lum[..., None] * 0.75 + lin * 0.25
    n = rgb.shape[0]
    x, y = (np.floor(uv.T % 1.0 * n)).astype(int).clip(0, n - 1)
    for _ in range(3):  # clipping pulls the mean down, so correct more than once
        lin = np.clip(lin * (np.array(ROCK_ALBEDO) / lin[y, x].mean(0)), 0, 1)
    out = np.where(lin <= 0.0031308, lin * 12.92, 1.055 * lin ** (1 / 2.4) - 0.055)
    for name, a in (("before", rgb), ("after", out)):
        s = a[y, x]
        ln = np.where(s <= 0.04045, s / 12.92, ((s + 0.055) / 1.055) ** 2.4)
        sat = (s.max(1) - s.min(1)) / np.maximum(s.max(1), 1e-4)
        print("GRADE", name, "albedo", np.round(ln.mean(0), 3).tolist(), "saturation", round(float(sat.mean()), 3))
    return out.astype(np.float32)


def area_samples(ob, count=20000):
    """UVs spread over the surface in proportion to area."""
    me = ob.data
    me.calc_loop_triangles()
    uv = me.uv_layers[0].data
    tri = np.array([[tuple(uv[li].uv) for li in t.loops] for t in me.loop_triangles])
    area = np.array([t.area for t in me.loop_triangles])
    rng = np.random.default_rng(1)
    i = rng.choice(len(tri), count, p=area / area.sum())
    r = rng.random((count, 2))
    r = np.where(r.sum(1)[:, None] > 1, 1 - r, r)
    return tri[i, 0] + (tri[i, 1] - tri[i, 0]) * r[:, :1] + (tri[i, 2] - tri[i, 0]) * r[:, 1:]


def ph_material(asset, size, mask=False, tint=(1, 1, 1), min_rough=0.0, samples=None):
    stem = "Barrel_01_explosive" if asset == "Barrel_01" else asset  # its maps are named differently
    file = lambda suffix: tex_file(asset, suffix, stem)
    base = pixels(file("diff"), size)[..., :3]
    base = base * np.array(tint, np.float32)
    if samples is not None:
        base = grade(base, samples)
    if mask:
        al = pixels(file("alpha"), size, True)[..., :1]
        base = np.concatenate([base, al], 2)
    if os.path.exists(file("arm")):
        orm = pixels(file("arm"), size, True)[..., :3]
    else:  # roughness only: occlusion 1, metal 0
        r = pixels(file("rough"), size, True)[..., :1]
        orm = np.concatenate([np.ones_like(r), r, np.zeros_like(r)], 2)
    orm = orm.copy()
    orm[..., 1] = np.maximum(orm[..., 1], min_rough)
    return {"name": asset, "mask": mask, "images": {
        "base": save_image(base, asset + "_diff"),
        "normal": save_image(pixels(file("nor_gl"), size, True)[..., :3], asset + "_nor"),
        "orm": save_image(orm, asset + "_orm")}}


# ---------------------------------------------------------------- Poly Haven meshes
def ph_import(asset, keep=None):
    """Imports the asset, applies transforms, returns the mesh objects (optionally filtered by name)."""
    bpy.ops.object.select_all(action="DESELECT")
    bpy.ops.import_scene.gltf(filepath=os.path.join(SRC, asset, asset + "_1k.gltf"))
    new = list(bpy.context.selected_objects)
    obs = []
    for o in new:
        if o.type != "MESH" or (keep and o.name not in keep):
            continue
        w = o.matrix_world.copy()
        o.data = o.data.copy()
        o.parent = None
        o.data.transform(w)
        o.matrix_world = Matrix()
        obs.append(o)
    for o in new:
        if o not in obs:
            bpy.data.objects.remove(o)
    return obs


def join(obs, name):
    bpy.ops.object.select_all(action="DESELECT")
    for o in obs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = obs[0]
    if len(obs) > 1:
        bpy.ops.object.join()
    ob = bpy.context.active_object
    ob.name = ob.data.name = name
    return ob


def tris(ob):
    ob.data.calc_loop_triangles()
    return len(ob.data.loop_triangles)


def weld(ob, dist=1e-5):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=ob.dimensions.length * dist)
    bm.to_mesh(ob.data)
    bm.free()


def decimate(ob, target):
    weld(ob)
    bpy.context.view_layer.objects.active = ob
    for _ in range(3):
        n = tris(ob)
        if n <= target:
            break
        md = ob.modifiers.new("d", "DECIMATE")
        md.ratio = target / n * 0.99
        md.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=md.name)


def bounds(ob):
    a = np.array([v.co for v in ob.data.vertices])
    return a.min(0), a.max(0)


def fit(ob, size):
    mn, mx = bounds(ob)
    s = [size[k] / max(mx[k] - mn[k], 1e-6) for k in range(3)]
    ob.data.transform(Matrix.Diagonal((*s, 1)) @ Matrix.Translation((-(mn[0] + mx[0]) / 2, -(mn[1] + mx[1]) / 2, -mn[2])))
    ob.data.update()


def shade(ob, angle=55):
    me = ob.data
    me.validate()
    bm = bmesh.new()
    bm.from_mesh(me)
    for f in bm.faces:
        f.smooth = True
    for e in bm.edges:
        e.smooth = not (len(e.link_faces) == 2 and e.calc_face_angle(0) > math.radians(angle))
    bm.to_mesh(me)
    bm.free()
    me.update()


def outward(ob):
    """Make winding consistent and pointing out (closed shells)."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if bm.calc_volume(signed=True) < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
    bm.to_mesh(ob.data)
    bm.free()


def best_turn(ob, size):
    """Turns the mesh by right angles so the fit to `size` distorts it least (prefers upright)."""
    mn, mx = bounds(ob)
    dim = mx - mn
    best = None
    for rx, ry, rz in ((0, 0, 0), (0, 0, 90), (90, 0, 0), (90, 0, 90), (0, 90, 0), (0, 90, 90)):
        m = (Matrix.Rotation(math.radians(rz), 3, "Z") @ Matrix.Rotation(math.radians(ry), 3, "Y")
             @ Matrix.Rotation(math.radians(rx), 3, "X"))
        d = [sum(abs(m[i][j]) * dim[j] for j in range(3)) for i in range(3)]
        s = [size[k] / d[k] for k in range(3)]
        score = max(s) / min(s) * (1.0 if not (rx or ry) else 1.15)
        if best is None or score < best[0]:
            best = (score, m)
    ob.data.transform(best[1].to_4x4())
    ob.data.update()


def write_one(ob, mat, out, name):
    path = os.path.join(out, name + ".glb")
    pack_glb(path, [(mat, *arrays(object_corners(ob)))], name)
    return path


# ---------------------------------------------------------------- rocks
def rock(out, name, asset, part=None, tris_max=2450, seat=0.07):
    reset()
    ob = join(ph_import(asset, part), name)
    decimate(ob, tris_max)
    best_turn(ob, SIZE[name])
    fit(ob, SIZE[name])
    h = SIZE[name][2]
    for v in ob.data.vertices:  # a flat seat instead of a point contact
        v.co.z = max(v.co.z, h * seat)
    fit(ob, SIZE[name])
    outward(ob)
    shade(ob, 60)
    return write_one(ob, ph_material(asset, 1024, min_rough=0.78, samples=area_samples(ob)), out, name)


# ---------------------------------------------------------------- props
def place(ob, at=(0, 0, 0), yaw=0.0, scale=(1, 1, 1), turn=None):
    """Re-centres ob (bottom centre at origin), then scales, turns and moves it."""
    mn, mx = bounds(ob)
    m = Matrix.Translation((-(mn[0] + mx[0]) / 2, -(mn[1] + mx[1]) / 2, -mn[2]))
    ob.data.transform(m)
    ob.data.transform(Matrix.Translation(at) @ Matrix.Rotation(math.radians(yaw), 4, "Z")
                      @ Matrix.Diagonal((*scale, 1)) @ (turn or Matrix()))
    ob.data.update()


def dup(ob):
    d = ob.copy()
    d.data = ob.data.copy()
    bpy.context.collection.objects.link(d)
    return d


def barrel(out):
    reset()
    ob = join(ph_import("barrel_03"), "srf_barrel")
    decimate(ob, 2900)
    fit(ob, SIZE["srf_barrel"])
    shade(ob, 40)
    return write_one(ob, ph_material("barrel_03", 512), out, "srf_barrel")


def barrels(out):
    reset()
    a = join(ph_import("Barrel_01"), "srf_barrels")
    decimate(a, 990)
    s = 1.19
    b, c = dup(a), dup(a)
    place(a, (-0.46, 0.34, 0), 15, (s, s, s))
    place(b, (0.46, 0.20, 0), 130, (s, s, s))
    place(c, (-0.04, -0.42, 0), 250, (s, s, s))
    ob = join([a, b, c], "srf_barrels")
    fit(ob, SIZE["srf_barrels"])
    shade(ob, 40)
    return write_one(ob, ph_material("Barrel_01", 512), out, "srf_barrels")


def crate(out):
    """Four small chests stacked two by two: the source is long and low, the old model a cube."""
    reset()
    a = join(ph_import("wooden_crate_02"), "c")
    decimate(a, 740)
    mn, mx = bounds(a)
    d = mx - mn
    if d[1] > d[0]:
        a.data.transform(Matrix.Rotation(math.radians(90), 4, "Z"))
        d = np.array([d[1], d[0], d[2]])
    s = (0.74 / d[0], 0.37 / d[1], 0.375 / d[2])
    obs = [a, dup(a), dup(a), dup(a)]
    for o, (y, z, yaw) in zip(obs, ((-0.188, 0, 0), (0.188, 0, 180), (-0.182, 0.375, 180), (0.19, 0.375, 0))):
        place(o, (0, y, z), yaw, s)
    ob = join(obs, "srf_crate")
    fit(ob, SIZE["srf_crate"])
    shade(ob, 35)
    return write_one(ob, ph_material("wooden_crate_02", 512), out, "srf_crate")


def crate_large(out):
    reset()
    names = ["old_military_crate_" + n for n in ("a", "lid_a", "latch_a", "loop_a")]
    a = join(ph_import("old_military_crate", names), "c")
    decimate(a, 1480)
    mn, mx = bounds(a)
    d = mx - mn
    s = (1.50 / d[0], 0.75 / d[1], 0.375 / d[2])
    b = dup(a)
    a_turn = Matrix.Rotation(math.radians(90), 4, "Z")
    for o, z, x in ((a, 0.0, 0.0), (b, 0.375, 0.012)):
        place(o, (0, 0, 0), 0, s)
        o.data.transform(Matrix.Translation((x, 0, z)) @ a_turn)
    ob = join([a, b], "srf_crate_large")
    fit(ob, SIZE["srf_crate_large"])
    shade(ob, 35)
    return write_one(ob, ph_material("old_military_crate", 512), out, "srf_crate_large")


def stump_mesh(target):
    """tree_stump_01 sits on a wide soil mound: cut the mound away and settle the rim."""
    ob = join(ph_import("tree_stump_01"), "stump")
    decimate(ob, 9000)
    mn, mx = bounds(ob)
    h = mx[2] - mn[2]
    top = np.array([v.co for v in ob.data.vertices if v.co.z > mx[2] - 0.12 * h])
    cx, cy = top[:, 0].mean(), top[:, 1].mean()
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    cut = 0.43
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if math.hypot(f.calc_center_median().x - cx,
                                                                  f.calc_center_median().y - cy) > cut], context="FACES")
    rimz = np.median([v.co.z for e in bm.edges if e.is_boundary for v in e.verts])
    floor = rimz - 0.02
    for v in bm.verts:
        r = math.hypot(v.co.x - cx, v.co.y - cy)
        w = min(1.0, max(0.0, (r - 0.30) / (cut - 0.33)))
        v.co.z = max(floor, v.co.z * (1 - w) + floor * w)
        v.co.x -= cx
        v.co.y -= cy
    bm.to_mesh(ob.data)
    bm.free()
    decimate(ob, target)
    return ob


def stump_old(out):
    reset()
    ob = stump_mesh(2900)
    fit(ob, SIZE["srf_stump_old"])
    shade(ob, 60)
    return write_one(ob, ph_material("tree_stump_01", 512), out, "srf_stump_old")


def stump_tall(out):
    """The stump as a root foot, with a broken snag (dead_tree_trunk stood on end) rising out of it."""
    reset()
    base = stump_mesh(1500)
    fit(base, (1.07, 1.11, 0.62))
    t = join(ph_import("dead_tree_trunk"), "snag")
    decimate(t, 1400)
    mn, mx = bounds(t)
    d = mx - mn
    place(t, (0, 0, 0), 0, (1.95 / d[0], 0.50 / d[1], 0.50 / d[2]))
    t.data.transform(Matrix.Rotation(math.radians(-90), 4, "Y"))
    mn, mx = bounds(t)
    t.data.transform(Matrix.Translation((-(mn[0] + mx[0]) / 2, -(mn[1] + mx[1]) / 2, 2.0 - mx[2])))
    path = os.path.join(out, "srf_stump_tall.glb")
    for o in (base, t):
        shade(o, 55)
    pack_glb(path, [(ph_material("tree_stump_01", 512), *arrays(object_corners(base))),
                    (ph_material("dead_tree_trunk", 512), *arrays(object_corners(t)))], "srf_stump_tall")
    return path


def log_large(out):
    """A stack of three trunks: one scan is far too thin for the old footprint."""
    reset()
    a = join(ph_import("dead_tree_trunk"), "log")
    decimate(a, 990)
    mn, mx = bounds(a)
    d = mx - mn
    obs = [a, dup(a), dup(a)]
    for i, (o, (y, z, yaw, roll)) in enumerate(zip(obs, ((-0.38, 0, 0, 0), (0.40, 0, 183, 140), (0.02, 0.56, 4, 250)))):
        place(o, (0, 0, 0), 0, (2.9 / d[0], 0.72 / d[1], 0.68 / d[2]))
        o.data.transform(Matrix.Translation((0, 0, -0.34)))
        o.data.transform(Matrix.Translation(((0.0, 0.08, -0.05)[i], y, z + 0.34)) @ Matrix.Rotation(math.radians(yaw), 4, "Z")
                         @ Matrix.Rotation(math.radians(roll), 4, "X"))
    ob = join(obs, "srf_log_large")
    fit(ob, SIZE["srf_log_large"])
    shade(ob, 55)
    return write_one(ob, ph_material("dead_tree_trunk", 512), out, "srf_log_large")


# ---------------------------------------------------------------- plants: rebuild each leaf as a light strip
def islands(ob):
    """Loose parts as lists of (uv, position) samples, one list per leaf."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    uvl = bm.loops.layers.uv.active
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    seen, out = set(), []
    for v0 in bm.verts:
        if v0 in seen:
            continue
        seen.add(v0)
        stack, pts = [v0], []
        while stack:
            v = stack.pop()
            if v.link_loops:
                pts.append((np.array(v.link_loops[0][uvl].uv), np.array(v.co)))
            for e in v.link_edges:
                o = e.other_vert(v)
                if o not in seen:
                    seen.add(o)
                    stack.append(o)
        out.append(pts)
    bm.free()
    return out


def strip(pts, segs, grow):
    """A bent (segs x 2) card over the whole UV rectangle of one leaf, so the alpha map keeps its outline.
    Rows of (position, uv); positions come from a local linear fit of uv -> position."""
    uv = np.array([p[0] for p in pts])
    pos = np.array([p[1] for p in pts])
    c = uv.mean(0)
    w, vec = np.linalg.eigh(np.cov((uv - c).T))
    ax, side = vec[:, 1], vec[:, 0]
    s, t = (uv - c) @ ax, (uv - c) @ side
    s0, s1, t0, t1 = s.min(), s.max(), t.min(), t.max()
    step = (s1 - s0) / segs
    A = np.stack([np.ones_like(s), s, t], 1)
    mid = pos.mean(0)
    rows = []
    for i in range(segs + 1):
        sv = s0 + step * i
        wt = np.exp(-((s - sv) / max(step, (s1 - s0) * 0.3)) ** 2) + 1e-3
        coef = np.linalg.lstsq(A * wt[:, None], pos * wt[:, None], rcond=None)[0]
        row = []
        for tv in (t0, (t0 + t1) / 2, t1):
            p = np.array([1.0, sv, tv]) @ coef
            row.append((mid + (p - mid) * grow, c + ax * sv + side * tv))
        rows.append(row)
    return rows


def leaf_area(pts):
    uv = np.array([p[0] for p in pts])
    d = uv.max(0) - uv.min(0)
    return float(d[0] * d[1])


def plant(out, name, asset, clumps, segs, lift=0.0, seed=1, grow=1.0, tint=(1, 1, 1), spikes=1.0):
    """clumps: list of (source object name, x, y, yaw, scale, outward lean in degrees)."""
    reset()
    rng = random.Random(seed)
    budget = 1190
    src = {o.name: islands(o) for o in ph_import(asset, [c[0] for c in clumps])}
    leaves = []
    for part, x, y, yaw, sc, lean in clumps:
        m = (Matrix.Translation((x, y, 0)) @ Matrix.Rotation(math.radians(yaw), 4, "Z")
             @ Matrix.Rotation(math.radians(lean), 4, "Y") @ Matrix.Scale(sc, 4))
        allp = np.array([p for isl in src[part] for _, p in isl])
        centre = np.array([(allp[:, 0].min() + allp[:, 0].max()) / 2, (allp[:, 1].min() + allp[:, 1].max()) / 2,
                           allp[:, 2].min()])
        for isl in src[part]:
            if len(isl) < 8 or leaf_area(isl) < 0.002:  # stems and specks
                continue
            u = np.array([p[0] for p in isl])
            ev = np.linalg.eigvalsh(np.cov((u - u.mean(0)).T))
            if ev[1] > 9 * ev[0] and rng.random() > spikes:  # flower spikes: thin them out
                continue
            rows = strip(isl, segs, grow)
            flat = [p - centre for row in rows for p, _ in row]
            foot = min(flat, key=lambda p: math.hypot(p[0], p[1]))
            far = max(flat, key=lambda p: math.hypot(p[0] - foot[0], p[1] - foot[1]))
            d = Vector((far[0] - foot[0], far[1] - foot[1], 0))
            up = Matrix()
            if lift and d.length > 1e-4:
                axis = d.normalized().cross(Vector((0, 0, 1)))
                up = Matrix.Rotation(math.radians(lift * rng.uniform(0.5, 1.4)), 4, axis)
            f = Vector(foot)
            rows = [[(m @ (up @ (Vector(p - centre) - f) + f), uv) for p, uv in row] for row in rows]
            leaves.append((leaf_area(isl) * sc * sc, rows))
    per = segs * 4
    rng.shuffle(leaves)
    leaves.sort(key=lambda l: -l[0] * rng.uniform(0.5, 1.5))
    leaves = leaves[:budget // per]
    pts = np.array([p for _, rows in leaves for row in rows for p, _ in row])
    mn, mx = pts.min(0), pts.max(0)
    size = SIZE[name]
    scale = Vector([size[k] / (mx[k] - mn[k]) for k in range(3)])
    base = Vector(((mn[0] + mx[0]) / 2, (mn[1] + mx[1]) / 2, mn[2]))
    corners = []
    for _, rows in leaves:
        grid = [[((p - base) * 1.0, uv) for p, uv in row] for row in rows]
        grid = [[(Vector((p.x * scale.x, p.y * scale.y, p.z * scale.z)), uv) for p, uv in row] for row in grid]
        flat_n = Vector()
        faces = []
        for i in range(segs):
            for j in range(2):
                q = (grid[i][j], grid[i][j + 1], grid[i + 1][j + 1], grid[i + 1][j])
                for tri in ((q[0], q[1], q[2]), (q[0], q[2], q[3])):
                    n = (tri[1][0] - tri[0][0]).cross(tri[2][0] - tri[0][0])
                    faces.append(tri)
                    flat_n += n if n.z >= 0 else -n
        flat_n.normalize()
        for tri in faces:
            n = (tri[1][0] - tri[0][0]).cross(tri[2][0] - tri[0][0])
            if n.z < 0:
                tri = (tri[0], tri[2], tri[1])
            cs = []
            for p, uv in tri:
                v = (flat_n + Vector((p.x, p.y, 0)) * (0.6 / size[0]) + Vector((0, 0, 0.9))).normalized()
                cs.append((tuple(p), tuple(v), (uv[0], uv[1])))
            corners.append(cs)
    mat = ph_material(asset, 512, mask=True, tint=tint, min_rough=0.85)
    mat["rough"] = 1.0
    path = os.path.join(out, name + ".glb")
    pack_glb(path, [(mat, *arrays(corners))], name)
    return path


def bush(out, name, n, seed):
    rng = random.Random(seed)
    parts = ["shrub_03_a", "shrub_03_b", "shrub_03_c", "shrub_03_d"]
    clumps = []
    for i in range(n):
        a = math.radians(i * 137.5 + rng.uniform(-20, 20))
        r = 0.0 if i == 0 else 0.05 + 0.10 * (i % 3) / 2
        lean = 0.0 if i == 0 else rng.uniform(12, 34)
        clumps.append((parts[i % 3 if i else 0], r * math.cos(a), r * math.sin(a), math.degrees(a), rng.uniform(0.8, 1.15), lean))
    return plant(out, name, "shrub_03", clumps, 1, 0.0, seed, 1.9, (0.62, 0.74, 0.55), 0.05)


def plant_flat(out):
    c = [("fern_02_b", 0, 0, 0, 1.0, 0), ("fern_02_c", 0.05, 0.04, 110, 0.9, 0), ("fern_02_a", -0.03, -0.05, 230, 1.1, 0)]
    return plant(out, "srf_plant_flat", "fern_02", c, 4, 24.0, 3, 1.05, (0.9, 0.95, 0.85))


def grass_leafs(out):
    c = [("weed_plant_02_a_LOD0", 0, 0, 0, 1.0, 0), ("weed_plant_02_b_LOD0", 0.08, 0.07, 130, 1.0, 0),
         ("weed_plant_02_c_LOD0", -0.09, 0.02, 250, 1.1, 0), ("weed_plant_02_d_LOD0", 0.02, -0.10, 40, 1.1, 0),
         ("weed_plant_02_a_LOD0", 0.03, -0.03, 190, 0.7, 0), ("weed_plant_02_b_LOD0", -0.03, 0.04, 300, 0.7, 0)]
    return plant(out, "srf_grass_leafs", "weed_plant_02", c, 4, 32.0, 5, 1.0, (0.75, 0.82, 0.65))


# ---------------------------------------------------------------- foliage atlas
def emit_mat(name, image, alpha=None, gain=1.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    tx = nt.nodes.new("ShaderNodeTexImage")
    tx.image = image
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Position"], sep.inputs[0])
    depth = nt.nodes.new("ShaderNodeMapRange")  # lower layers darker
    depth.inputs[1].default_value, depth.inputs[2].default_value = -0.12, 0.12
    depth.inputs[3].default_value, depth.inputs[4].default_value = 0.62 * gain, 1.12 * gain
    nt.links.new(sep.outputs["Z"], depth.inputs[0])
    mul = nt.nodes.new("ShaderNodeVectorMath")
    mul.operation = "SCALE"
    nt.links.new(tx.outputs["Color"], mul.inputs[0])
    nt.links.new(depth.outputs[0], mul.inputs["Scale"])
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(mul.outputs[0], em.inputs[0])
    if alpha:
        at = nt.nodes.new("ShaderNodeTexImage")
        at.image = alpha
        tr = nt.nodes.new("ShaderNodeBsdfTransparent")
        mix = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(at.outputs["Color"], mix.inputs[0])
        nt.links.new(tr.outputs[0], mix.inputs[1])
        nt.links.new(em.outputs[0], mix.inputs[2])
        nt.links.new(mix.outputs[0], out.inputs[0])
    else:
        nt.links.new(em.outputs[0], out.inputs[0])
    return m


def load(path, data=False):
    im = bpy.data.images.load(path, check_existing=True)
    if data:
        im.colorspace_settings.name = "Non-Color"
    return im


def shoot(objs, size, res=512):
    """Transparent top-down (-Z) render of objs, framed square around the XY rectangle `size`=(cx, cy, w)."""
    sc = bpy.context.scene
    for o in sc.collection.objects:
        o.hide_render = o not in objs
    cam = bpy.data.objects.new("c", bpy.data.cameras.new("c"))
    sc.collection.objects.link(cam)
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = size[2]
    cam.location = (size[0], size[1], 5)
    sc.camera = cam
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 24
    sc.cycles.use_denoising = False
    sc.cycles.transparent_max_bounces = 64
    sc.render.film_transparent = True
    sc.view_settings.view_transform = "Standard"
    sc.render.resolution_x = sc.render.resolution_y = res
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    path = os.path.join(tempfile.gettempdir(), "forge_outdoor_%d_shot.png" % os.getpid())
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(cam)
    a = pixels(path, res)
    os.remove(path)
    return a


def mesh_object(name, verts, faces, uvs, mats, mat_index=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    for m in mats:
        me.materials.append(m)
    layer = me.uv_layers.new(name="UVMap").data
    for p, f in zip(me.polygons, uvs):
        if mat_index:
            p.material_index = mat_index[p.index]
        for li, uv in zip(p.loop_indices, f):
            layer[li].uv = uv
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def frame(ob):
    mn, mx = bounds(ob)
    return ((mn[0] + mx[0]) / 2, (mn[1] + mx[1]) / 2, max(mx[0] - mn[0], mx[1] - mn[1]) * 1.02)


def dilate(a, n=24):
    """Bleeds leaf colour into the empty texels so mips do not pick up black."""
    rgb, al = a[..., :3].copy(), a[..., 3]
    known = al > 0.02
    rgb[~known] = 0
    for _ in range(n):
        acc = np.zeros_like(rgb)
        cnt = np.zeros(al.shape, dtype=np.float32)
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            k = np.roll(known, (dy, dx), (0, 1))
            acc += np.roll(rgb, (dy, dx), (0, 1)) * k[..., None]
            cnt += k
        new = (~known) & (cnt > 0)
        rgb[new] = acc[new] / cnt[new][:, None]
        known |= new
    rgb[~known] = rgb[known].mean(0)
    out = a.copy()
    out[..., :3] = rgb
    return out


def fir_tiles():
    """Two branch sprays and one tree tip, cut out of fir_sapling_a and rendered."""
    ob = ph_import("fir_sapling", ["fir_sapling_a"])[0]
    tw = emit_mat("tw", load(tex_file("fir_sapling", "diff", "fir_sapling_twigs")),
                  load(tex_file("fir_sapling", "alpha", "fir_sapling_twigs"), True), 0.80)
    br = emit_mat("br", load(tex_file("fir_sapling", "diff", "fir_sapling_branches")), None, 0.9)
    names = [m.name for m in ob.data.materials]
    for i, n in enumerate(names):
        ob.data.materials[i] = tw if "twig" in n else br
    me = ob.data
    n = len(me.polygons)
    cen = np.empty(n * 3, np.float32)
    me.polygons.foreach_get("center", cen)
    cen = cen.reshape(n, 3)
    r = np.hypot(cen[:, 0], cen[:, 1])
    az = np.arctan2(cen[:, 1], cen[:, 0])
    z = cen[:, 2]
    h = z.max()

    def subset(keep, matrix):
        d = dup(ob)
        bm = bmesh.new()
        bm.from_mesh(d.data)
        bm.faces.ensure_lookup_table()
        bmesh.ops.delete(bm, geom=[f for f, k in zip(bm.faces, keep) if not k], context="FACES")
        bm.to_mesh(d.data)
        bm.free()
        d.data.transform(matrix)
        d.data.update()
        return d

    # the two wedges with the most needles make the branch sprays
    band = (z > 0.12 * h) & (z < 0.55 * h)
    angles = [a for a in np.linspace(-math.pi, math.pi, 36, endpoint=False)]
    wedge = lambda a: band & (np.abs((az - a + math.pi) % (2 * math.pi) - math.pi) < 0.50) & (r > 0.015)
    order = sorted(angles, key=lambda a: -int(wedge(a).sum()))
    picks = [order[0]]
    picks.append(next(a for a in order if abs((a - picks[0] + math.pi) % (2 * math.pi) - math.pi) > 1.4))
    tiles = []
    for a in picks:
        keep = wedge(a)
        rr = r[keep]
        keep &= r < np.percentile(rr, 99.5)
        d = subset(keep, Matrix.Rotation(-a, 4, "Z"))
        d.data.transform(Matrix.Diagonal((1, 1, 0.35, 1)))
        tiles.append(shoot([d], frame(d)))
        bpy.data.objects.remove(d)
    tip = subset(z > 0.55 * h, Matrix.Rotation(math.radians(-90), 4, "X"))  # side view: height -> +Y
    tip.data.transform(Matrix.Diagonal((1, 1, 0.4, 1)))
    tiles.append(shoot([tip], frame(tip)))
    bpy.data.objects.remove(tip)
    bpy.data.objects.remove(ob)
    return tiles


def oak_tile():
    """A broadleaf sprig cluster composed from shrub_03's leaves."""
    obs = ph_import("shrub_03", ["shrub_03_a"])
    boxes = []
    for isl in islands(obs[0]):
        uv = np.array([p[0] for p in isl])
        mn, mx = uv.min(0), uv.max(0)
        d = mx - mn
        if d[0] * d[1] > 0.012 and 0.6 < d[1] / d[0] < 1.8:
            if not any(np.abs(mn - b[0]).max() < 0.02 for b in boxes):
                boxes.append((mn, mx))
    bpy.data.objects.remove(obs[0])
    leaf = emit_mat("lf", load(tex_file("shrub_03", "diff")), load(tex_file("shrub_03", "alpha"), True), 0.8)
    brown = bpy.data.images.new("twig", 4, 4)
    brown.pixels.foreach_set(np.tile(np.array((0.20, 0.15, 0.09, 1), np.float32), 16))
    wood = emit_mat("tw2", brown)
    rng = random.Random(11)
    verts, faces, uvs, mats = [], [], [], []

    def quad(pts, uv, mat):
        k = len(verts)
        verts.extend(pts)
        faces.append((k, k + 1, k + 2, k + 3))
        uvs.append(uv)
        mats.append(mat)

    root = Vector((0, -0.95, -0.05))
    for stem, (ang, ln) in enumerate(((-52, 1.25), (-18, 1.75), (14, 1.55), (48, 1.30), (-80, 0.8), (80, 0.8))):
        d = Matrix.Rotation(math.radians(ang), 3, "Z") @ Vector((0, 1, 0))
        side = Vector((-d.y, d.x, 0))
        end = root + d * ln
        quad([root - side * 0.018, root + side * 0.018, end + side * 0.006, end - side * 0.006], ((0, 0),) * 4, 1)
        steps = int(ln / 0.24)
        for i in range(steps + 1):
            for s in ((-1, 1) if i < steps else (0,)):
                at = root + d * (ln * (0.28 + 0.72 * i / max(steps, 1)))
                face = Matrix.Rotation(math.radians(ang - s * 55 + rng.uniform(-22, 22)), 3, "Z")
                size = rng.uniform(0.10, 0.14)
                c = at + face @ Vector((0, size * 1.05, 0)) + Vector((0, 0, rng.uniform(-0.1, 0.1)))
                mn, mx = rng.choice(boxes)
                quad([c + face @ Vector(p) * size for p in ((-0.85, -1, 0), (0.85, -1, 0), (0.85, 1, 0), (-0.85, 1, 0))],
                     ((mn[0], mn[1]), (mx[0], mn[1]), (mx[0], mx[1]), (mn[0], mx[1])), 0)
    ob = mesh_object("oak", verts, faces, uvs, [leaf, wood], mats)
    a = shoot([ob], (0, 0, 2.15))
    bpy.data.objects.remove(ob)
    a[..., :3] *= np.array((0.50, 0.68, 0.48), np.float32)
    return a


_atlas = None


def atlas():
    """1K RGBA: bottom-left / bottom-right branch sprays (root at u=0), top-left tree tip, top-right oak."""
    global _atlas
    if _atlas is None:
        reset()
        tiles = fir_tiles() + [oak_tile()]
        a = np.zeros((1024, 1024, 4), np.float32)
        for t, (x, y) in zip(tiles, ((0, 0), (512, 0), (0, 512), (512, 512))):
            t[..., 3] = np.clip(t[..., 3] * 1.5, 0, 1)
            a[y:y + 512, x:x + 512] = dilate(t)
        _atlas = save_image(a, "foliage_atlas")
    return _atlas


# ---------------------------------------------------------------- trees
TILE = {"spray0": (0.0, 0.0), "spray1": (0.5, 0.0), "tip": (0.0, 0.5), "oak": (0.5, 0.5)}


def tile_uv(tile, u, v):
    x, y = TILE[tile]
    return (x + 0.004 + u * 0.492, y + 0.004 + v * 0.492)


class Tree:
    def __init__(self, seed):
        self.rng = random.Random(seed)
        self.bark, self.leaf = [], []  # triangles of (pos, normal, uv)

    def tube(self, pts, radii, sides):
        """Tapered limb through pts; bark UVs about 1 m per tile."""
        rings, along = [], 0.0
        tiles = max(1, round(2 * math.pi * radii[0]))
        side = None
        for i, p in enumerate(pts):
            d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
            if side is None:
                side = d.orthogonal().normalized()
            side = (side - d * side.dot(d)).normalized()
            other = d.cross(side)
            if i:
                along += (p - pts[i - 1]).length
            ring = []
            for k in range(sides + 1):
                a = 2 * math.pi * k / sides
                n = side * math.cos(a) + other * math.sin(a)
                ring.append((tuple(p + n * radii[i]), tuple(n), (k / sides * tiles, along)))
            rings.append(ring)
        for a, b in zip(rings, rings[1:]):
            for k in range(sides):
                self.bark.append((a[k], a[k + 1], b[k + 1]))
                self.bark.append((a[k], b[k + 1], b[k]))
        end = pts[-1] + (pts[-1] - pts[-2]).normalized() * radii[-1]
        last = rings[-1]
        for k in range(sides):
            self.bark.append((last[k], last[k + 1], (tuple(end), last[k][1], last[k][2])))

    def normal(self, p, centre):
        v = Vector((p.x, p.y, 0))
        v = v.normalized() if v.length > 1e-4 else Vector((0, 0, 0))
        rise = max(0.0, (p - Vector((0, 0, centre))).normalized().z)  # never tip the underside down
        n = v * 0.55 + Vector((0, 0, 0.9 + rise * 0.5))
        return tuple(n.normalized())

    def card(self, grid, tile, centre):
        """grid[i][j]: points, i along the branch (u), j across (v)."""
        ni, nj = len(grid) - 1, len(grid[0]) - 1
        for i in range(ni):
            for j in range(nj):
                c = [(tuple(grid[a][b]), self.normal(grid[a][b], centre), tile_uv(tile, a / ni, b / nj))
                     for a, b in ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))]
                for tri in ((c[0], c[1], c[2]), (c[0], c[2], c[3])):
                    # front face on the side the shading normal is on (up / out), else it renders unlit
                    u, v = Vector(tri[1][0]) - Vector(tri[0][0]), Vector(tri[2][0]) - Vector(tri[0][0])
                    if u.cross(v).dot(Vector(tri[0][1])) < 0:
                        tri = (tri[0], tri[2], tri[1])
                    self.leaf.append(tri)

    def branch(self, root, az, length, pitch, droop, centre, width):
        """A conifer bough: a folded spray lying out, plus a narrower one rolled upright under it."""
        rng = self.rng
        out = Vector((math.cos(az), math.sin(az), 0))
        side = Vector((-math.sin(az), math.cos(az), 0))
        pts, p = [root], root.copy()
        for i in range(2):
            a = math.radians(pitch - droop * i)
            p = p + (out * math.cos(a) + Vector((0, 0, math.sin(a)))) * (length / 2)
            pts.append(p.copy())
        tile = rng.choice(("spray0", "spray1"))
        roll = math.radians(rng.uniform(-18, 18))
        across = side * math.cos(roll) + Vector((0, 0, math.sin(roll)))
        w = [width * 0.42, width * 0.55, width * 0.45]
        fold = Vector((0, 0, -length * 0.13))
        self.card([[q - across * w[i] + fold * (i > 0), q + Vector((0, 0, 0.02)), q + across * w[i] + fold * (i > 0)]
                   for i, q in enumerate(pts)], tile, centre)
        up = (Vector((0, 0, 1)) + side * rng.uniform(-0.7, 0.7)).normalized()
        self.card([[pts[i] - up * w[i] * 0.55, pts[i] + up * w[i] * 0.3] for i in (0, 2)],
                  "spray1" if tile == "spray0" else "spray0", centre)

    def cross(self, base, height, width, tile, centre, n=3):
        a0 = self.rng.uniform(0, 3)
        for k in range(n):
            a = a0 + math.pi * k / n
            s = Vector((math.cos(a), math.sin(a), 0)) * width / 2
            # the tip tile has its trunk along +V, so u runs across and v up
            grid = [[base - s, base - s + Vector((0, 0, height))], [base + s, base + s + Vector((0, 0, height))]]
            self.card(grid, tile, centre)

    def save(self, out, name):
        size = SIZE[name]
        allp = np.array([c[0] for t in self.bark + self.leaf for c in t])
        mn, mx = allp.min(0), allp.max(0)
        # trunk stays on the origin, so scale about it
        sx = size[0] / (mx[0] - mn[0])
        sy = size[1] / (mx[1] - mn[1])
        sz = size[2] / mx[2]
        fix = lambda tl: [[((p[0] * sx, p[1] * sy, max(0.0, p[2] * sz)), n, t) for p, n, t in tri] for tri in tl]
        tint, rough = kit.MATS["pbr_bark"][0], kit.MATS["pbr_bark"][1]
        prims = [({"name": "pbr_bark", "color": tint, "rough": rough, "metal": 0.0}, *arrays(fix(self.bark)))]
        if self.leaf:
            prims.append(({"name": "foliage_outdoor", "mask": True, "rough": 0.9, "metal": 0.0,
                           "images": {"base": atlas()}}, *arrays(fix(self.leaf))))
        path = os.path.join(out, name + ".glb")
        pack_glb(path, prims, name)
        return path


def bough(t, root, az, length, pitch, droop, centre):
    """A drooping limb carrying a tip spray and two side sprays; the tip turns up again."""
    rng = t.rng
    pts, p, a = [root], root.copy(), az
    for i, (frac, turn) in enumerate(((0.45, 0.0), (0.33, -droop), (0.22, -droop * 0.35))):
        a += rng.uniform(-0.18, 0.18)
        el = math.radians(pitch + turn)
        p = p + Vector((math.cos(a) * math.cos(el), math.sin(a) * math.cos(el), math.sin(el))) * (length * frac)
        pts.append(p.copy())
    if length > 0.55:
        t.tube(pts[:3], [0.016 + length * 0.012, 0.012 + length * 0.006, 0.006], 3)

    def spray(start, mid, end, width, hang):
        d = (end - start).normalized()
        side = d.cross(Vector((0, 0, 1))).normalized()
        roll = rng.uniform(-0.35, 0.35)
        across = side * math.cos(roll) + Vector((0, 0, math.sin(roll)))
        fold = Vector((0, 0, -width * hang))
        tile = rng.choice(("spray0", "spray1"))
        t.card([[q - across * w + fold * f, q + Vector((0, 0, 0.015)), q + across * w + fold * f]
                for q, w, f in ((start, width * 0.30, 0.3), (mid, width * 0.55, 1.0), (end, width * 0.42, 0.8))], tile, centre)

    tip = pts[3] + (pts[3] - pts[2]) * 0.35
    spray(pts[1].lerp(pts[0], 0.35), pts[2], tip, min(0.95, length * 0.62), rng.uniform(0.12, 0.3))
    d = (tip - pts[1]).normalized()
    t.card([[pts[1] + Vector((0, 0, 0.04)), pts[1] - Vector((0, 0, length * 0.16))],
            [tip + Vector((0, 0, 0.02)), tip - Vector((0, 0, length * 0.10))]], rng.choice(("spray0", "spray1")), centre)
    if length > 0.6:
        for s, frac in ((-1, 0.28), (1, 0.55)):
            start = root.lerp(pts[2], frac)
            dv = Matrix.Rotation(s * rng.uniform(0.6, 1.05), 3, "Z") @ d
            ln = length * rng.uniform(0.34, 0.5)
            end = start + dv * ln + Vector((0, 0, -ln * rng.uniform(0.1, 0.35)))
            spray(start, start.lerp(end, 0.55) + Vector((0, 0, ln * 0.08)), end, ln * 0.78, 0.2)


def conifer(out, name, seed, crown, whorls, per, power, gap, stubs, lean, droop, asym, tiers=()):
    reset()
    atlas()
    t = Tree(seed)
    rng = t.rng
    H = SIZE[name][2]
    radius = (SIZE[name][0] + SIZE[name][1]) / 4 * 1.02
    trunk = lambda z: Vector((lean * math.sin(z / H * 2.6), lean * 0.6 * math.sin(z / H * 4.1), z))
    zs = [0, 0.25, 0.8, H * 0.3, H * 0.5, H * 0.7, H * 0.86, H * 0.97]
    t.tube([trunk(z) for z in zs], [0.28, 0.20, 0.17, 0.13, 0.095, 0.062, 0.035, 0.012], 9)
    z0, z1 = H * crown, H * 0.90
    heavy = rng.uniform(0, 6.283)
    a0 = rng.uniform(0, 6.283)
    for w in range(whorls):
        f = w / (whorls - 1)
        if any(lo <= f <= hi for lo, hi in tiers):  # a clear break in the crown
            continue
        ln = radius * ((1 - f) ** power * 0.86 + 0.14) * rng.uniform(0.78, 1.14)
        a0 += 2.4
        for k in range(per):
            if rng.random() < gap:
                continue
            az = a0 + 6.283 * k / per + rng.uniform(-0.45, 0.45)
            L = ln * rng.uniform(0.62, 1.12) * (1 + asym * math.cos(az - heavy))
            root = trunk(z0 + (z1 - z0) * f + rng.uniform(-0.17, 0.17))
            pitch = -14 * (1 - f) + 34 * f * f + rng.uniform(-10, 8)
            bough(t, root, az, L, pitch, droop * (1 - f * 0.7) * rng.uniform(0.6, 1.35), H * 0.45)
    for i in range(stubs):  # dead lower limbs
        z = rng.uniform(H * 0.1, z0)
        a = rng.uniform(0, 6.283)
        d = Vector((math.cos(a), math.sin(a), rng.uniform(-0.45, 0.0))).normalized()
        p = trunk(z)
        L = rng.uniform(0.3, 0.8)
        t.tube([p, p + d * L * 0.6, p + d * L + Vector((0, 0, -0.08))], [0.03, 0.018, 0.005], 3)
    for z, h, w in ((0.80, 0.20, 0.19), (0.70, 0.19, 0.22)):
        t.cross(trunk(H * z), H * h, H * w, "tip", H * 0.45)
    return t.save(out, name)


def limb(t, start, direction, length, r0, depth, sides, ends):
    rng = t.rng
    pts, d, p = [start], direction.normalized(), start.copy()
    for _ in range(3):
        d = (d + Vector((rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3), rng.uniform(-0.05, 0.28)))).normalized()
        p = p + d * (length / 3)
        pts.append(p.copy())
    t.tube(pts, [r0, r0 * 0.78, r0 * 0.6, r0 * 0.4], sides)
    ends.append(pts[-1])
    if depth <= 0:
        return
    for i in (1, 2, 3):
        a = rng.uniform(0, 6.283)
        side = d.orthogonal().normalized()
        side = Matrix.Rotation(a, 3, d) @ side
        limb(t, pts[i], (d * 0.45 + side * 0.9 + Vector((0, 0, 0.25))), length * rng.uniform(0.45, 0.62),
             r0 * (0.72 - 0.1 * i), depth - 1, max(3, sides - 2), ends)


def dead_tree(out, name="srf_tree_dead"):
    reset()
    t = Tree(29)
    H = SIZE[name][2]
    spine = [Vector(p) for p in ((0, 0, 0), (0, 0, 0.3), (0.05, 0.02, 1.8), (-0.06, 0.08, 3.6), (0.1, -0.03, 5.4),
                                 (0.02, -0.1, 7.0), (0.16, -0.04, 8.3))]
    t.tube(spine, [0.36, 0.25, 0.21, 0.17, 0.12, 0.075, 0.045], 11)
    ends = []
    for z_i, az, L, r in ((2, 0.3, 1.9, 0.095), (3, 2.6, 2.2, 0.10), (3, 4.6, 1.5, 0.08), (4, 1.4, 1.7, 0.075),
                          (4, 3.7, 1.8, 0.07), (5, 5.6, 1.4, 0.05), (5, 2.0, 1.1, 0.045), (6, 0.4, 0.9, 0.035)):
        limb(t, spine[z_i], Vector((math.cos(az), math.sin(az), t.rng.uniform(0.25, 0.8))), L, r, 1, 7, ends)
    for k in range(5):  # root flare
        a = k * 1.26 + 0.3
        d = Vector((math.cos(a), math.sin(a), 0))
        t.tube([Vector((0, 0, 0.5)) + d * 0.1, d * 0.34 + Vector((0, 0, 0.12)), d * 0.6 + Vector((0, 0, 0.02))],
               [0.13, 0.085, 0.02], 5)
    return t.save(out, name)


def oak(out, name="srf_tree_oak"):
    """Short bole, six rising limbs, separate leaf masses with sky between them."""
    reset()
    atlas()
    t = Tree(41)
    rng = t.rng
    spine = [Vector(p) for p in ((0, 0, 0), (0, 0, 0.35), (0.05, 0, 1.4), (-0.03, 0.04, 2.4), (0.04, 0, 3.4), (0.05, 0.02, 4.6))]
    t.tube(spine, [0.40, 0.29, 0.24, 0.21, 0.12, 0.055], 10)
    # leaf masses: centre, half width, half height, fork height on the trunk
    masses = (((-1.75, 0.15, 3.95), 0.85, 0.55, 2.35), ((1.80, -0.25, 4.30), 0.92, 0.62, 2.45),
              ((0.25, 1.45, 4.55), 0.85, 0.60, 2.7), ((-0.35, -1.45, 3.85), 0.80, 0.52, 2.4),
              ((-1.05, 0.25, 5.45), 0.92, 0.62, 3.1), ((1.00, 0.45, 5.65), 0.85, 0.60, 3.3),
              ((0.05, -0.35, 6.25), 0.85, 0.55, 4.4), ((1.15, -1.05, 3.30), 0.55, 0.40, 2.3))
    for centre, rx, rz, fork in masses:
        c = Vector(centre)
        start = Vector((0, 0, fork))
        sweep = c - start
        mid = start + Vector((sweep.x * 0.45, sweep.y * 0.45, sweep.z * 0.30))
        far = start + Vector((sweep.x * 0.78, sweep.y * 0.78, sweep.z * 0.72))
        for v in (mid, far):
            v += Vector((rng.uniform(-0.12, 0.12), rng.uniform(-0.12, 0.12), rng.uniform(-0.06, 0.1)))
        r = 0.05 + rx * 0.055
        t.tube([start, mid, far, c], [r, r * 0.68, r * 0.42, 0.015], 6)
        for i in range(5):  # twigs reaching into the mass
            d = Vector((rng.gauss(0, 1), rng.gauss(0, 1), rng.uniform(-0.3, 1))).normalized()
            e = c + Vector((d.x * rx, d.y * rx, d.z * rz)) * 0.8
            b = far.lerp(c, rng.uniform(0, 0.8))
            t.tube([b, b.lerp(e, 0.55) + Vector((0, 0, 0.07)), e], [0.022, 0.013, 0.004], 3)
        made, want = 0, int(200 * (rx / 0.85) ** 2)
        while made < want:
            d = Vector((rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1))).normalized()
            k = rng.uniform(0.35, 1.0) ** 0.6
            ragged = k * (1.12 + 0.34 * math.sin(d.x * 4.1 + c.z * 3) * math.sin(d.y * 3.7 + d.z * 2.9 + c.x))
            p = c + Vector((d.x * rx, d.y * rx, d.z * rz * 0.9)) * ragged
            n = (d + Vector((0, 0, rng.uniform(0.2, 1.2))) + Vector((rng.uniform(-0.7, 0.7), rng.uniform(-0.7, 0.7), 0))).normalized()
            a = Matrix.Rotation(rng.uniform(0, 6.283), 3, n) @ n.orthogonal().normalized()
            b = n.cross(a)
            h = rng.uniform(0.17, 0.24)
            t.card([[p - a * h - b * h, p - a * h + b * h], [p + a * h - b * h, p + a * h + b * h]], "oak", 4.3)
            made += 1
    for _ in range(170):  # loose sprigs bridging the masses, so they do not read as separate balls
        (a0, rx0, _, _), (a1, rx1, _, _) = rng.sample(masses, 2)
        if (Vector(a0) - Vector(a1)).length > 2.4:
            continue
        p = Vector(a0).lerp(Vector(a1), rng.uniform(0.25, 0.75))
        p += Vector((rng.gauss(0, 0.28), rng.gauss(0, 0.28), rng.gauss(0, 0.22)))
        n = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(0.1, 1.2))).normalized()
        a = Matrix.Rotation(rng.uniform(0, 6.283), 3, n) @ n.orthogonal().normalized()
        b = n.cross(a)
        h = rng.uniform(0.15, 0.21)
        t.card([[p - a * h - b * h, p - a * h + b * h], [p + a * h - b * h, p + a * h + b * h]], "oak", 4.3)
    for i in range(5):  # root flare
        an = i * 1.26 + 0.5
        d = Vector((math.cos(an), math.sin(an), 0))
        t.tube([Vector((0, 0, 0.5)) + d * 0.12, d * 0.40 + Vector((0, 0, 0.12)), d * 0.68 + Vector((0, 0, 0.02))],
               [0.14, 0.09, 0.02], 4)
    return t.save(out, name)


# ---------------------------------------------------------------- hard surface
class Prop(fx.Fixture):
    def beam(self, a, b, w, mat, h=None):
        """Square bar from a to b (12 triangles)."""
        a, b = Vector(a), Vector(b)
        d = b - a
        h = h or w
        rot = d.to_track_quat("Z", "Y").to_matrix()
        return self.box((a + b) / 2, (w, h, d.length), mat, 0.0, 1, rot)

    def mesh(self, verts, faces, mat):
        me = bpy.data.meshes.new("m")
        me.from_pydata(verts, [], faces)
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        for e in bm.edges:
            if len(e.link_faces) == 2 and e.calc_face_angle(0) > math.radians(30):
                e.smooth = False
        bm.to_mesh(me)
        bm.free()
        ob = bpy.data.objects.new("m", me)
        bpy.context.collection.objects.link(ob)
        bpy.context.view_layer.objects.active = ob
        return self._finish(ob, mat, 0, 1)

    def sheet(self, path, along, mat, thick):
        """A bent plate: the 2D polyline `path` given thickness, swept along `along` = (origin, u, v, w, length)."""
        o, u, v, w, length = along
        o, u, v, w = Vector(o), Vector(u), Vector(v), Vector(w)
        pts = [Vector((p[0], p[1])) for p in path]
        offs = []
        for i, p in enumerate(pts):
            d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
            offs.append(p + Vector((-d.y, d.x)) * thick)
        loop = pts + offs[::-1]
        n = len(loop)
        verts = [o + u * p.x + v * p.y + w * (length * k) for k in (0, 1) for p in loop]
        faces = [(i, (i + 1) % n, (i + 1) % n + n, i + n) for i in range(n)]
        m = len(pts)
        for i in range(m - 1):
            j = n - 1 - i
            faces.append((i, i + 1, j - 1, j))
            faces.append((i + n, j + n, j - 1 + n, i + 1 + n))
        return self.mesh(verts, faces, mat)


def corrugation(length, pitch, depth):
    """Trapezoid wave as (along, out) points over [0, length]."""
    n = max(1, round(length / pitch))
    p = length / n
    pts = [(0.0, 0.0)]
    for i in range(n):
        x = i * p
        pts += [(x + p * 0.18, 0.0), (x + p * 0.34, depth), (x + p * 0.70, depth), (x + p * 0.86, 0.0)]
    pts.append((length, 0.0))
    return pts


def generator():
    p = Prop("srf_generator")
    for y in (-0.86, 0.86):  # skids
        p.box((0, y, 0.055), (2.62, 0.16, 0.11), METAL, 0.012, 1)
        for s in (-1, 1):
            p.beam((s * 1.30, y, 0.06), (s * 1.40, y, 0.16), 0.15, METAL, 0.05)
    for x in (-1.0, 0, 1.0):
        p.box((x, 0, 0.09), (0.10, 1.72, 0.08), METAL, 0.0)
    p.box((0, 0, 0.29), (2.45, 1.62, 0.32), DARK, 0.035, 2)  # fuel tank
    p.box((0, 0, 0.47), (2.52, 1.70, 0.04), PLATE, 0.008, 1)
    p.box((-0.32, 0, 0.93), (1.72, 1.52, 0.86), OLIVE, 0.05, 2)  # canopy
    p.box((-0.32, 0, 1.385), (1.80, 1.60, 0.05), OLIVE, 0.018, 1)
    p.box((0.92, 0, 0.94), (0.58, 1.54, 0.90), METAL, 0.03, 2)  # radiator
    p.box((1.215, 0, 0.94), (0.02, 1.34, 0.72), DARK, 0.0)
    for i in range(17):
        p.box((1.235, -0.64 + i * 0.08, 0.94), (0.02, 0.022, 0.72), STEEL, 0.0)
    for z in (0.56, 1.32):
        p.box((1.235, 0, z), (0.05, 1.44, 0.07), METAL, 0.01, 1)
    for x in (-0.82, -0.25):  # access doors with louvres, both sides
        for y, s in ((-0.765, -1), (0.765, 1)):
            p.box((x, y, 0.93), (0.52, 0.016, 0.72), OLIVE, 0.006, 1)
            for i in range(5):
                p.box((x, y + s * 0.014, 0.66 + i * 0.065), (0.36, 0.014, 0.022), DARK, 0.0, 1, Matrix.Rotation(s * -0.6, 3, "X"))
            p.box((x + 0.20, y + s * 0.022, 1.06), (0.04, 0.02, 0.13), STEEL, 0.006, 1)
    p.box((0.33, -0.775, 1.02), (0.42, 0.07, 0.50), DARK, 0.012, 1)  # control panel
    p.box((0.33, -0.815, 1.14), (0.20, 0.012, 0.10), "emit_cyan", 0.0)
    for i, m in enumerate((STEEL, "emit_red", STEEL)):
        p.cyl((0.21 + i * 0.12, -0.81, 0.98), (0.21 + i * 0.12, -0.83, 0.98), 0.026, m, n=10)
    p.cyl((0.33, -0.81, 0.86), (0.33, -0.845, 0.86), 0.04, "pbr_painted_metal.red", n=12)
    p.box((0.33, -0.83, 1.30), (0.50, 0.10, 0.02), METAL, 0.0)
    p.box((0.92, -0.78, 1.10), (0.30, 0.012, 0.16), HAZ, 0.0)
    p.cyl((-0.80, 0.25, 1.49), (0.35, 0.25, 1.49), 0.10, "pbr_corrugated.rust", n=14, bevel=0.02, seg=1)  # silencer
    for x in (-0.65, 0.2):
        p.box((x, 0.25, 1.42), (0.06, 0.16, 0.07), METAL, 0.0)
    p.cyl((-0.80, 0.25, 1.49), (-1.14, 0.25, 1.49), 0.05, RUST, n=10)
    p.cyl((-1.12, 0.25, 1.47), (-1.19, 0.25, 1.60), 0.055, RUST, n=10)
    p.cyl((-0.55, -0.35, 1.41), (-0.55, -0.35, 1.45), 0.08, DARK, n=12, bevel=0.008, seg=1)
    for s in (-1, 1):  # lifting eyes
        p.ring((s * 0.55 - 0.32, -0.55, 1.45), (0, 1, 0), 0.05, 0.014, STEEL, 12, 5)
    p.ring((-1.21, -0.30, 0.92), (1, 0, 0), 0.24, 0.028, RUBBER, 24, 6)  # coiled cable
    p.ring((-1.24, -0.30, 0.91), (1, 0, 0), 0.215, 0.028, RUBBER, 24, 6)
    p.box((-1.21, -0.30, 1.16), (0.10, 0.07, 0.05), METAL, 0.0)
    for a, b in (((-1.22, -0.30, 0.68), (-1.30, -0.1, 0.30)), ((-1.30, -0.1, 0.30), (-1.34, 0.35, 0.06)),
                 ((-1.34, 0.35, 0.06), (-1.18, 0.95, 0.04))):
        p.cyl(a, b, 0.026, RUBBER, n=8)
    p.bolts([(x, -0.80, z) for x in (-1.12, 0.02, 0.56) for z in (0.55, 1.32)], 0.016)
    return p.build()


def relay_unit():
    p = Prop("srf_relay_unit")
    p.box((0, 0, 0.06), (3.0, 2.0, 0.12), CONC, 0.02, 1)

    def cabinet(x, w, d, h, mat, fins):
        for sx in (-1, 1):
            for sy in (-1, 1):
                p.box((x + sx * (w / 2 - 0.08), sy * (d / 2 - 0.08), 0.20), (0.09, 0.09, 0.18), METAL, 0.0)
        z = 0.28 + h / 2
        p.box((x, 0, z), (w, d, h), mat, 0.035, 2)
        p.box((x, -0.04, 0.28 + h + 0.085), (w + 0.12, d + 0.18, 0.045), mat, 0.012, 1, Matrix.Rotation(0.035, 3, "X"))
        for s in (-1, 1):
            p.box((x + s * w * 0.3, 0, 0.28 + h + 0.035), (0.08, d * 0.7, 0.06), METAL, 0.0)
        fy = -d / 2 - 0.008
        half = w / 2 - 0.035
        for s in (-1, 1):  # double doors
            cx = x + s * half / 2
            p.box((cx, fy, z), (half - 0.02, 0.022, h - 0.10), mat, 0.008, 1)
            p.box((x + s * 0.05, fy - 0.03, z), (0.03, 0.035, 0.22), STEEL, 0.006, 1)
            for hz in (-0.33, 0.33):
                p.cyl((x + s * half, fy - 0.012, z + hz * h - 0.06), (x + s * half, fy - 0.012, z + hz * h + 0.06), 0.018, STEEL, n=8)
            for i in range(5):
                p.box((cx, fy - 0.016, 0.45 + i * 0.05), (half * 0.6, 0.012, 0.018), DARK, 0.0, 1, Matrix.Rotation(0.6, 3, "X"))
        for s in fins:  # cooling fins on a side
            fx_ = x + s * (w / 2 + 0.06)
            for i in range(13):
                p.box((fx_, -d * 0.36 + i * d * 0.06, z), (0.12, 0.022, h * 0.66), METAL, 0.0)
        for i in range(9):  # rear fins
            p.box((x - w * 0.36 + i * w * 0.09, d / 2 + 0.05, z), (0.025, 0.11, h * 0.72), METAL, 0.0)
        for i in range(3):  # glands and cables down into the plinth
            gx = x - 0.22 + i * 0.22
            p.cyl((gx, -d / 2 + 0.16, 0.29), (gx, -d / 2 + 0.16, 0.21), 0.045, STEEL, n=6, bevel=0.006, seg=1)
            p.cyl((gx, -d / 2 + 0.16, 0.22), (gx + 0.05, -d / 2 + 0.02, 0.11), 0.025, RUBBER, n=8)

    cabinet(-0.45, 1.65, 1.45, 1.66, PAINT, (-1,))
    cabinet(0.90, 0.80, 1.30, 1.16, OLIVE, (1,))
    p.box((-0.80, -0.755, 1.62), (0.34, 0.012, 0.18), HAZ, 0.0)
    p.box((0.90, -0.68, 1.22), (0.32, 0.02, 0.12), DARK, 0.004, 1)
    for i, m in enumerate(("emit_cyan", "emit_cyan", "emit_red")):
        p.box((0.82 + i * 0.08, -0.695, 1.22), (0.035, 0.012, 0.035), m, 0.0)
    p.cyl((0.32, 0.2, 1.05), (0.55, 0.2, 1.05), 0.055, RUBBER, n=10)
    p.cyl((0.32, -0.15, 0.75), (0.55, -0.15, 0.75), 0.04, RUBBER, n=8)
    for x, y, top, r in ((-1.05, 0.45, 2.40, 0.018), (-0.20, 0.45, 2.22, 0.014)):
        p.cyl((x, y, 2.0), (x, y, 2.12), 0.05, METAL, n=10)
        p.cyl((x, y, 2.1), (x, y, top - 0.02), r, STEEL, n=6)
        p.cyl((x, y, top - 0.05), (x, y, top), r * 1.8, DARK, n=8)
    p.lathe([(0, 0), (0.13, 0), (0.12, 0.07), (0.06, 0.11), (0, 0.12)], "pbr_painted_metal.white", at=(0.9, 0.2, 1.55), n=16)
    p.box((1.30, -0.80, 0.19), (0.24, 0.22, 0.14), DARK, 0.015, 1)  # junction box
    p.cyl((1.30, -0.69, 0.18), (1.05, -0.55, 0.14), 0.025, RUBBER, n=8)
    return p.build()


def container():
    p = Prop("srf_container")
    W, D, H = 1.75, 3.5, 2.8
    hx, hy = W / 2, D / 2
    for sx in (-1, 1):  # frame
        for sy in (-1, 1):
            p.box((sx * (hx - 0.06), sy * (hy - 0.06), H / 2), (0.11, 0.11, H - 0.12), METAL, 0.012, 1)
            for z in (0.07, H - 0.07):
                p.box((sx * (hx - 0.07), sy * (hy - 0.07), z), (0.14, 0.14, 0.14), DARK, 0.014, 1)
                p.box((sx * (hx - 0.001), sy * (hy - 0.07), z), (0.004, 0.06, 0.07), RUBBER, 0.0)
        for z in (0.20, H - 0.11):
            p.box((sx * (hx - 0.05), 0, z), (0.09, D - 0.2, 0.14), METAL, 0.012, 1)
    for sy in (-1, 1):
        for z in (0.20, H - 0.11):
            p.box((0, sy * (hy - 0.05), z), (W - 0.2, 0.09, 0.14), METAL, 0.012, 1)
    wall = corrugation(D - 0.22, 0.27, 0.035)
    for s in (-1, 1):  # corrugated sides: path u = along Y, v = outward
        p.sheet([(a, b) for a, b in wall], ((s * (hx - 0.06), -hy + 0.11, 0.27), (0, 1, 0), (s, 0, 0), (0, 0, 1), H - 0.45), "pbr_painted_metal.oxide", s * 0.0 + 0.008)
    p.sheet(corrugation(W - 0.22, 0.25, 0.03), ((-hx + 0.11, hy - 0.06, 0.27), (1, 0, 0), (0, 1, 0), (0, 0, 1), H - 0.45), "pbr_painted_metal.oxide", 0.008)
    p.sheet(corrugation(D - 0.22, 0.30, 0.025), ((-hx + 0.09, -hy + 0.11, H - 0.075), (0, 1, 0), (0, 0, 1), (1, 0, 0), W - 0.18), "pbr_painted_metal.oxide", 0.008)
    p.box((0, 0, 0.19), (W - 0.12, D - 0.12, 0.08), DARK, 0.0)
    for s in (-1, 1):  # end doors on -Y
        cx = s * (hx - 0.12) / 2
        p.box((cx, -hy + 0.06, H / 2 + 0.05), (hx - 0.14, 0.05, H - 0.45), OLIVE, 0.01, 1)
        for i in range(3):
            p.box((cx, -hy + 0.032, 0.75 + i * 0.68), (hx - 0.28, 0.016, 0.45), OLIVE, 0.007, 1)
        for off in (-0.17, 0.17):
            rx = cx + off
            p.cyl((rx, -hy + 0.012, 0.16), (rx, -hy + 0.012, H - 0.16), 0.014, STEEL, n=8)
            for z in (0.30, 1.0, 1.85, H - 0.30):
                p.box((rx, -hy + 0.025, z), (0.07, 0.04, 0.05), METAL, 0.0)
            p.box((rx - s * 0.08, -hy + 0.008, 1.22), (0.19, 0.014, 0.035), STEEL, 0.0)
        for z in (0.55, 1.45, 2.35):
            p.box((s * (hx - 0.13), -hy + 0.03, z), (0.05, 0.05, 0.14), METAL, 0.0)
    p.box((-0.44, -hy + 0.02, 2.08), (0.42, 0.008, 0.18), "pbr_painted_metal.white", 0.0)
    for y in (-0.75, 0.75):  # forklift pockets
        p.box((0, y, 0.065), (W - 0.04, 0.42, 0.13), DARK, 0.02, 1)
        for s in (-1, 1):
            p.box((s * (hx - 0.015), y, 0.06), (0.006, 0.30, 0.07), RUBBER, 0.0)
    p.box((hx - 0.012, 0.0, 1.55), (0.012, 0.9, 0.14), HAZ, 0.0)
    return p.build()


def arch_profile(hw, h, chamfer):
    return [(-hw, 0.0), (-hw, h - chamfer), (-hw + chamfer, h), (hw - chamfer, h), (hw, h - chamfer), (hw, 0.0)]


def arch(p, hw, h, chamfer, depth, ribs, shell):
    """Open-ended prefab shell along Y: skin, ribs and base rails."""
    t = 0.12
    path = arch_profile(hw - 0.05, h - 0.05, chamfer)
    p.sheet(path, ((0, -depth / 2 + 0.05, 0), (1, 0, 0), (0, 0, 1), (0, 1, 0), depth - 0.1), shell, -t)
    rib = arch_profile(hw, h, chamfer)
    for i in range(ribs):
        y = -depth / 2 + 0.08 + i * (depth - 0.16) / (ribs - 1)
        for a, b in zip(rib, rib[1:]):
            a3, b3 = Vector((a[0], y, a[1])), Vector((b[0], y, b[1]))
            d = (b3 - a3).normalized()
            inward = Vector((d.z, 0, -d.x)) * 0.04
            rot = Matrix.Rotation(math.atan2(d.x, d.z), 3, "Y")
            p.box((a3 + b3) / 2 + inward, (0.08, 0.16, (b3 - a3).length + 0.02), METAL, 0.012, 1, rot)
    for s in (-1, 1):
        p.box((s * (hw - 0.09), 0, 0.09), (0.18, depth, 0.18), CONC, 0.02, 1)


def shed():
    p = Prop("srf_shed")
    hw, H, D = 4.0, 4.0, 8.0
    arch(p, hw, H, 0.8, D, 6, CORR)
    for i in range(1, 5):  # panel seams and the orange band
        y = -D / 2 + 0.08 + i * (D - 0.16) / 5
        p.box((0, y, H - 0.04), (6.3, 0.03, 0.03), STEEL, 0.0)
    for s in (-1, 1):
        p.box((s * (hw - 0.025), 0, 1.10), (0.03, D - 0.1, 0.55), ORANGE, 0.008, 1)
        for y in (-2.4, 0.0, 2.4):
            p.box((s * (hw - 0.02), y, 2.2), (0.05, 1.05, 0.75), METAL, 0.012, 1)
            p.box((s * (hw + 0.004), y, 2.2), (0.012, 0.90, 0.60), DARK, 0.0)

    def end_wall(y, door):
        inner = [(-3.85, 0.0), (-3.85, 3.15), (-3.15, 3.85), (3.15, 3.85), (3.85, 3.15), (3.85, 0.0)]
        cuts = [-3.85, -1.4, 1.4, 3.85] if door else [-3.85, 3.85]
        top = lambda x: 3.85 if abs(x) <= 3.15 else 3.85 - (abs(x) - 3.15)
        for a, b in zip(cuts, cuts[1:]):
            z0 = 2.4 if door and a == -1.4 else 0.0
            xs = [a] + [x for x in (-3.15, 3.15) if a < x < b] + [b]
            face = [(x, z0) for x in xs] + [(x, top(x)) for x in reversed(xs)]
            n = len(face)
            verts = [(x, y + k * 0.10, z) for k in (0, 1) for x, z in face]
            faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
            faces += [(i, (i + 1) % n, (i + 1) % n + n, i + n) for i in range(n)]
            p.mesh(verts, faces, PAINT)

    front = -D / 2 + 0.40
    end_wall(front, True)
    end_wall(D / 2 - 0.22, False)
    for s in (-1, 1):  # door frame 2.8 x 2.4 around a 2.0 x 2.0 leaf
        p.box((s * 1.20, front + 0.03, 1.2), (0.40, 0.18, 2.4), METAL, 0.025, 2)
    p.box((0, front + 0.03, 2.20), (2.02, 0.18, 0.40), METAL, 0.025, 2)
    p.box((0, front + 0.09, 1.0), (2.0, 0.06, 2.0), OLIVE, 0.01, 1)
    for s in (-1, 1):
        p.box((s * 0.49, front + 0.055, 1.0), (0.88, 0.016, 1.80), OLIVE, 0.008, 1)
        p.box((s * 0.49, front + 0.042, 1.55), (0.45, 0.012, 0.35), DARK, 0.004, 1)
        p.box((s * 0.10, front + 0.03, 1.02), (0.05, 0.05, 0.28), STEEL, 0.008, 1)
        for z in (0.35, 1.0, 1.75):
            p.cyl((s * 0.95, front + 0.04, z - 0.09), (s * 0.95, front + 0.04, z + 0.09), 0.025, STEEL, n=8)
    p.box((0, front + 0.045, 1.0), (0.02, 0.02, 1.98), RUBBER, 0.0)
    p.box((0, front - 0.09, 2.62), (0.90, 0.16, 0.10), DARK, 0.02, 1)
    p.box((0, front - 0.11, 2.555), (0.72, 0.09, 0.03), "emit_white", 0.0)
    p.box((0, -D / 2 + 0.25, 0.04), (2.9, 0.5, 0.08), PLATE, 0.008, 1)
    for x in (-2.55, 2.55):
        p.box((x, front - 0.02, 1.85), (1.25, 0.08, 0.95), METAL, 0.015, 1)
        p.box((x, front - 0.063, 1.85), (1.05, 0.012, 0.75), DARK, 0.0)
        p.box((x, front - 0.075, 1.85), (0.05, 0.02, 0.75), METAL, 0.0)
        p.box((x, front - 0.03, 2.40), (1.40, 0.22, 0.05), CORR, 0.0)
    p.box((1.90, front - 0.07, 1.30), (0.36, 0.14, 0.50), DARK, 0.02, 1)
    p.cyl((1.90, front - 0.05, 1.55), (1.90, front - 0.05, 3.1), 0.03, METAL, n=8)
    p.box((-1.85, front - 0.012, 1.6), (0.38, 0.012, 0.28), HAZ, 0.0)
    for x, y in ((-2.0, 1.2), (1.6, -1.4)):  # roof vents
        p.box((x, y, H - 0.09), (0.70, 0.70, 0.18), METAL, 0.04, 1)
    return p.build()


def module():
    p = Prop("srf_module")
    arch(p, 2.0, 4.0, 0.8, 4.0, 4, PAINT)
    for s in (-1, 1):
        p.box((s * 1.975, 0, 1.0), (0.03, 3.9, 0.55), ORANGE, 0.008, 1)
        for y in (-1.29, 0.0, 1.29):
            p.box((s * 1.82, y, 1.95), (0.05, 0.95, 1.10), DARK, 0.012, 1)
            p.box((s * 1.79, y, 2.82), (0.04, 0.90, 0.08), "emit_white", 0.008, 1)
            p.box((s * 1.97, y, 2.2), (0.04, 0.95, 1.20), METAL, 0.012, 1)
        for z, r in ((3.02, 0.045), (3.15, 0.030)):
            p.cyl((s * 1.62, -1.97, z), (s * 1.62, 1.97, z), r, STEEL, n=8)
        p.box((s * 1.75, 0, 0.05), (0.30, 3.9, 0.06), PLATE, 0.0)
    p.box((0, 0, 3.80), (0.5, 3.9, 0.06), METAL, 0.008, 1)
    return p.build()


def mast():
    p = Prop("srf_mast")
    levels = [0.08, 1.15, 2.15, 3.08, 3.95, 4.77, 5.55, 6.28]
    half = lambda z: 0.62 - (0.62 - 0.22) * z / 6.28
    corner = lambda i, z: Vector((half(z) * (1, -1, -1, 1)[i], half(z) * (1, 1, -1, -1)[i], z))
    for i in range(4):
        c = corner(i, 0.0)
        p.box((math.copysign(0.56, c.x), math.copysign(0.56, c.y), 0.04), (0.28, 0.28, 0.08), CONC, 0.015, 1)
        p.cyl(corner(i, 0.06), corner(i, 6.3), 0.032, STEEL, n=8)
    for k, (a, b) in enumerate(zip(levels, levels[1:])):
        for i in range(4):
            j = (i + 1) % 4
            p.beam(corner(i, b), corner(j, b), 0.028, STEEL)
            p.beam(corner(i, a), corner(j, b), 0.018, METAL)
            p.beam(corner(j, a), corner(i, b), 0.018, METAL)
        for i in (0, 2):
            p.box(corner(i, b), (0.075, 0.075, 0.05), ORANGE if k % 2 else METAL, 0.0)
    p.box((0, 0, 6.31), (0.56, 0.56, 0.04), PLATE, 0.0)
    p.cyl((0, 0, 6.3), (0, 0, 6.82), 0.035, METAL, n=8)
    p.cyl((0.16, 0.16, 6.3), (0.16, 0.16, 7.0), 0.012, STEEL, n=6)
    p.lathe([(0, 0), (0.045, 0.01), (0.04, 0.07), (0, 0.10)], "emit_red", at=(0, 0, 6.82), n=10)
    for a in range(3):  # panel antennas
        ang = math.radians(90 + 120 * a)
        rot = Matrix.Rotation(ang, 3, "Z")
        d = Vector((math.cos(ang), math.sin(ang), 0))
        p.box(d * 0.36 + Vector((0, 0, 5.85)), (0.08, 0.17, 0.62), "pbr_painted_metal.white", 0.018, 1, rot)
        p.beam(d * 0.18 + Vector((0, 0, 5.85)), d * 0.34 + Vector((0, 0, 5.85)), 0.04, METAL)
    for x in (-0.11, 0.11):  # ladder on the -Y face
        p.beam((x, -half(0.2) - 0.05, 0.2), (x, -half(6.2) - 0.05, 6.25), 0.022, STEEL)
    z = 0.45
    while z < 6.2:
        p.beam((-0.11, -half(z) - 0.05, z), (0.11, -half(z) - 0.05, z), 0.016, STEEL)
        z += 0.3
    p.box((0.0, 0.52, 0.85), (0.38, 0.20, 0.48), OLIVE, 0.02, 1)
    p.cyl((0.0, 0.50, 1.05), (0.02, 0.24, 6.2), 0.018, RUBBER, n=6)
    return p.build()


def dish():
    p = Prop("srf_dish")
    p.box((0, 0, 0.09), (1.9, 1.9, 0.18), CONC, 0.03, 1)
    p.cyl((0, 0, 0.18), (0, 0, 0.28), 0.62, METAL, n=20, bevel=0.015, seg=1)
    p.cyl((0, 0, 0.26), (0, 0, 1.80), 0.46, PAINT, 0.30, n=16)
    for k in range(8):
        a = math.radians(45 * k)
        p.bolts([(0.54 * math.cos(a), 0.54 * math.sin(a), 0.29)], 0.028, 0.02)
    p.box((0, -0.45, 0.85), (0.36, 0.18, 0.56), OLIVE, 0.02, 1)
    p.cyl((0, 0, 1.78), (0, 0, 2.02), 0.38, DARK, n=20, bevel=0.015, seg=1)
    for s in (-1, 1):
        p.box((s * 0.44, 0, 2.20), (0.14, 0.34, 0.62), METAL, 0.03, 1)
        p.cyl((s * 0.36, 0, 2.40), (s * 0.60, 0, 2.40), 0.12, DARK, n=14, bevel=0.012, seg=1)
    p.cyl((-0.44, 0, 2.40), (0.44, 0, 2.40), 0.08, STEEL, n=10)
    tilt = math.radians(30)
    axis = Vector((0, math.sin(tilt), math.cos(tilt)))
    c = Vector((0, 0.06, 2.44))  # vertex of the reflector
    R, f = 2.12, 0.52
    prof = [(R * k / 6, f * (k / 6) ** 2) for k in range(7)]
    back = [(r, h - 0.045) for r, h in prof]
    p.lathe(prof, "pbr_painted_metal.white", axis, c, 36)
    p.lathe(back, PAINT, axis, c, 36)
    basis = axis.to_track_quat("Z", "Y").to_matrix()
    local = lambda r, a, h: c + basis @ Vector((r * math.cos(a), r * math.sin(a), h))
    p.ring(c + axis * (f - 0.02), axis, R, 0.035, METAL, 36, 6)
    for k in range(12):  # back ribs
        a = math.radians(30 * k)
        for i in range(3):
            r0, r1 = 0.3 + i * 0.6, 0.3 + (i + 1) * 0.6
            p.beam(local(r0, a, f * (r0 / R) ** 2 - 0.09), local(r1, a, f * (r1 / R) ** 2 - 0.09), 0.05, METAL, 0.07)
    p.cyl(c - axis * 0.34, c - axis * 0.03, 0.34, METAL, n=16, bevel=0.02, seg=1)
    feed = c + axis * 1.45
    for k in range(3):
        a = math.radians(90 + 120 * k)
        p.cyl(local(1.55, a, f * (1.55 / R) ** 2), feed, 0.025, STEEL, n=8)
    p.cyl(feed - axis * 0.16, feed + axis * 0.10, 0.11, DARK, 0.07, n=14)
    p.cyl(feed + axis * 0.10, feed + axis * 0.34, 0.015, STEEL, n=6)
    p.cyl((0.3, -0.2, 0.3), (0.3, -0.34, 2.0), 0.03, RUBBER, n=8)
    return p.build()


def fence(fortified=False):
    p = Prop("srf_fence_fortified" if fortified else "srf_fence")
    post = 0.085 if fortified else 0.065
    mat = DARK if fortified else METAL
    top = 1.36 if fortified else 1.55
    for s in (-1, 1):
        x = s * (0.75 - post / 2)
        p.box((x, 0, top / 2), (post, post, top), mat, 0.008, 1)
        p.box((x, 0, 0.015), (post, 0.13, 0.03), METAL, 0.0)
        if not fortified:
            p.box((x, 0, top - 0.01), (post + 0.012, post + 0.012, 0.02), DARK, 0.004, 1)
    z0, z1 = 0.16, top - 0.08
    inner = 0.75 - post
    for z in (z0, z1):
        p.box((0, 0, z), (2 * inner + 0.02, 0.04, 0.045), mat, 0.006, 1)
    step = 0.085 if fortified else 0.105
    n = int(2 * inner / step)
    for i in range(1, n):
        x = -inner + i * 2 * inner / n
        p.beam((x, 0.008, z0), (x, 0.008, z1), 0.012, STEEL)
    k = 6 if fortified else 5
    for i in range(1, k):
        z = z0 + (z1 - z0) * i / k
        p.beam((-inner, -0.004, z), (inner, -0.004, z), 0.012, STEEL)
    if fortified:
        for s in (-1, 1):  # outriggers for the wire
            x = s * (0.75 - post / 2)
            p.beam((x, 0, top - 0.03), (x, -0.055, 1.53), 0.045, mat)
        for i in range(3):
            y, z = -0.012 - i * 0.022, 1.40 + i * 0.066
            p.beam((-0.75, y, z), (0.75, y, z), 0.008, STEEL)
            for j in range(14):
                x = -0.66 + j * 0.10 + (i % 2) * 0.04
                p.beam((x - 0.018, y - 0.014, z - 0.014), (x + 0.018, y + 0.014, z + 0.014), 0.006, STEEL)
        for a, b in (((-inner, -0.04, z0), (inner, -0.04, z1)),):
            p.beam(a, b, 0.038, mat, 0.022)
        p.box((0.0, -0.062, 0.78), (0.40, 0.012, 0.26), HAZ, 0.0)
    else:
        p.box((0, 0, 1.49), (2 * inner + 0.02, 0.028, 0.03), METAL, 0.004, 1)
    return p.build()


def sign():
    p = Prop("srf_sign")
    p.box((0, -0.035, 0.80), (0.085, 0.085, 1.60), METAL, 0.008, 1)
    p.box((0, -0.035, 1.62), (0.10, 0.10, 0.04), DARK, 0.008, 1)
    p.cyl((0, -0.02, 0), (0, -0.02, 0.09), 0.14, CONC, 0.11, n=12, bevel=0.012, seg=1)
    p.box((0, 0.038, 1.18), (1.16, 0.022, 0.68), "pbr_painted_metal.white", 0.006, 1)
    for z in (0.83, 1.53):
        p.box((0, 0.045, z), (1.20, 0.045, 0.035), DARK, 0.006, 1)
    for s in (-1, 1):
        p.box((s * 0.585, 0.045, 1.18), (0.03, 0.045, 0.69), DARK, 0.006, 1)
    p.box((0, 0.051, 1.44), (1.10, 0.004, 0.10), ORANGE, 0.0)
    for z in (0.98, 1.38):
        p.box((0, 0.015, z), (0.80, 0.024, 0.05), METAL, 0.0)
        p.bolts([(s * 0.30, 0.004, z) for s in (-1, 1)], 0.014)
    for x in (-0.53, 0.53):
        for z in (0.88, 1.48):
            p.cyl((x, 0.048, z), (x, 0.058, z), 0.014, STEEL, n=6)
    return p.build()


def turbine():
    p = Prop("spl_turbine")
    n = 48
    p.lathe([(2.45, 0.16), (2.66, 0.16), (2.70, 0.22), (2.70, 0.30), (2.62, 0.34), (2.62, 1.12), (2.70, 1.16),
             (2.70, 1.24), (2.66, 1.28), (2.45, 1.28), (2.42, 1.16), (2.42, 0.30), (2.45, 0.16)], METAL, n=n)
    for k in range(12):
        a = math.radians(30 * k + 15)
        rot = Matrix.Rotation(a, 3, "Z")
        d = Vector((math.cos(a), math.sin(a), 0))
        p.box(d * 2.635 + Vector((0, 0, 0.73)), (0.09, 0.16, 0.80), ORANGE if k % 3 == 0 else DARK, 0.02, 1, rot)
    for k in range(32):
        a = math.radians(11.25 * k)
        for r, z in ((2.62, 1.29),):
            p.cyl((r * math.cos(a), r * math.sin(a), z - 0.02), (r * math.cos(a), r * math.sin(a), z + 0.035), 0.035, STEEL, n=6)
    for k in range(11):  # twisted blades
        a0 = 2 * math.pi * k / 11
        verts, faces = [], []
        ni, nj = 7, 3
        for t_ in (0.0, 0.035):
            for i in range(ni):
                u = i / (ni - 1)
                r = 0.55 + u * 1.88
                for j in range(nj):
                    v = j / (nj - 1) - 0.5
                    pitch = math.radians(46 - 26 * u)
                    wide = 0.62 + 0.30 * u
                    ang = a0 + v * wide * math.cos(pitch) / max(r, 0.9) + 0.22 * u * u
                    z = 0.74 + v * wide * math.sin(pitch) + 0.09 * (v * v - 0.1) + t_
                    verts.append((r * math.cos(ang), r * math.sin(ang), z))
        m = ni * nj
        for i in range(ni - 1):
            for j in range(nj - 1):
                q = (i * nj + j, i * nj + j + 1, (i + 1) * nj + j + 1, (i + 1) * nj + j)
                faces.append(q)
                faces.append(tuple(x + m for x in reversed(q)))
        rim = ([j for j in range(nj)] + [i * nj + nj - 1 for i in range(1, ni)]
               + [(ni - 1) * nj + j for j in range(nj - 2, -1, -1)] + [i * nj for i in range(ni - 2, 0, -1)])
        for a, b in zip(rim, rim[1:] + rim[:1]):
            faces.append((a, b, b + m, a + m))
        p.mesh(verts, faces, STEEL)
    p.lathe([(0, 0.0), (0.34, 0.04), (0.50, 0.20), (0.66, 0.42), (0.66, 1.00), (0.55, 1.12), (0.44, 1.18), (0.42, 1.30), (0, 1.30)], DARK, n=32)
    for k in range(10):
        a = math.radians(36 * k)
        p.cyl((0.34 * math.cos(a), 0.34 * math.sin(a), 1.30), (0.34 * math.cos(a), 0.34 * math.sin(a), 1.36), 0.035, STEEL, n=6)
    p.lathe([(0.22, 1.30), (0.22, 1.92), (0.30, 1.94), (0.30, 2.18), (0.22, 2.20), (0.22, 2.55), (0.27, 2.56), (0.27, 2.68), (0.22, 2.70), (0, 2.70)], METAL, n=24)
    p.lathe([(0.305, 1.98), (0.315, 1.98), (0.315, 2.14), (0.305, 2.14)], ORANGE, n=24)
    return p.build()


def pier():
    p = Prop("spl_pier")
    p.box((0, 0, 0.25), (1.16, 1.16, 0.50), DAM, 0.07, 2)
    p.box((0, 0, 0.62), (1.02, 1.02, 0.26), DAM, 0.08, 1)
    z = 0.74
    for h in (1.20, 1.20, 1.20, 1.14):  # pour lifts with a shallow joint between
        p.box((0, 0, z + h / 2), (0.92, 0.92, h - 0.012), DAM, 0.075, 2)
        p.box((0, 0, z + h), (0.86, 0.86, 0.03), DAM, 0.0)
        for s in (-1, 1):
            for x in (-0.24, 0.24):
                for dz in (0.28, 0.92):
                    p.cyl((x, s * 0.455, z + dz * h / 1.2), (x, s * 0.463, z + dz * h / 1.2), 0.028, "pbr_painted_metal.dark", n=8)
                    p.cyl((s * 0.455, x, z + dz * h / 1.2), (s * 0.463, x, z + dz * h / 1.2), 0.028, "pbr_painted_metal.dark", n=8)
        z += h
    p.box((0, 0, 5.56), (1.02, 1.02, 0.18), DAM, 0.06, 1)
    p.box((0, 0, 5.82), (1.16, 1.16, 0.36), DAM, 0.045, 2)
    p.box((0, 0, 1.45), (0.945, 0.945, 0.12), "pbr_corrugated.rust", 0.076, 2)  # steel band at the water line
    return p.build()


def lamp_post():  # 4.1 m yard lamp; the arm reaches toward -Y (engine +Z)
    p = Prop("spl_lamp_post")
    p.box((0, 0, 0.09), (0.52, 0.52, 0.18), DAM, 0.03, 2)
    p.box((0, 0, 0.20), (0.30, 0.30, 0.04), METAL, 0.006, 1)
    for x in (-0.11, 0.11):
        for y in (-0.11, 0.11):
            p.cyl((x, y, 0.22), (x, y, 0.25), 0.018, STEEL, n=6)
    p.cyl((0, 0, 0.2), (0, 0, 3.9), 0.062, DARK, r2=0.048, n=16)
    p.box((0, -0.075, 1.15), (0.16, 0.05, 0.34), PAINT, 0.012, 2)
    p.box((0, -0.103, 1.18), (0.11, 0.008, 0.16), HAZ, 0.0)
    p.cyl((0, -0.06, 0.24), (0, -0.075, 1.0), 0.014, RUBBER, n=8)
    p.beam((0, 0.02, 3.55), (0, -0.62, 3.92), 0.045, DARK)
    p.beam((0, 0.05, 3.9), (0, -0.86, 3.98), 0.055, DARK)
    p.box((0, -0.80, 3.96), (0.44, 0.62, 0.11), DARK, 0.03, 3)
    p.box((0, -0.80, 3.90), (0.36, 0.52, 0.02), "emit_warm", 0.004, 1)
    for i in range(5):
        p.box((0, -1.02 + i * 0.11, 4.03), (0.40, 0.018, 0.045), DARK, 0.0)
    return p.build()


def railing():  # 2 m of guard rail, 1.05 m high, feet on both ends
    p = Prop("spl_railing")
    for x in (-0.97, 0.0, 0.97):
        p.box((x, 0, 0.012), (0.12, 0.12, 0.024), METAL, 0.004, 1)
        p.cyl((x, 0, 0.02), (x, 0, 1.03), 0.024, "pbr_painted_metal.oxide", n=12)
    p.cyl((-1.0, 0, 1.03), (1.0, 0, 1.03), 0.027, "pbr_painted_metal.oxide", n=12)
    p.cyl((-1.0, 0, 0.56), (1.0, 0, 0.56), 0.019, "pbr_painted_metal.oxide", n=10)
    p.box((0, 0, 0.09), (2.0, 0.012, 0.14), "pbr_painted_metal.oxide", 0.0)
    return p.build()


def buttress():  # 5.6 m pilaster for the dam's walls; its back is the plane y = 0, it stands out toward -Y (engine +Z)
    p = Prop("spl_buttress")
    p.box((0, -0.19, 0.20), (1.16, 0.46, 0.40), DAM, 0.045, 2)
    z = 0.40
    for h, d in ((1.60, 0.36), (1.60, 0.33), (1.52, 0.30)):  # pour lifts, each set back a little
        p.box((0, -d / 2 + 0.02, z + h / 2), (0.92, d, h - 0.014), DAM, 0.05, 2)
        p.box((0, -d / 2 + 0.05, z + h), (0.84, d - 0.06, 0.03), DAM, 0.0)
        for x in (-0.24, 0.24):
            for dz in (0.35, 1.2):
                p.cyl((x, -d + 0.03, z + dz), (x, -d + 0.012, z + dz), 0.026, DARK, n=8)
        z += h
    p.box((0, -0.19, z + 0.24), (1.10, 0.44, 0.48), DAM, 0.045, 2)
    p.box((0, -0.375, 2.6), (0.10, 0.03, 4.0), STEEL, 0.0)  # earthing strap
    for i in range(5):
        p.box((0, -0.385, 0.9 + i * 0.85), (0.17, 0.03, 0.04), METAL, 0.0)
    return p.build()


def drains():  # wall pipes, 4.6 m high, with a valve; back plane y = 0, toward -Y (engine +Z)
    p = Prop("spl_drains")
    for x, r, mat, top in ((-0.34, 0.11, RUST, 4.6), (0.0, 0.075, PAINT, 4.6), (0.26, 0.05, "pbr_painted_metal.oxide", 3.3)):
        y = -0.10 - r
        p.cyl((x, y, 0.42 if r < 0.1 else 0.30), (x, y, top), r, mat, n=18)
        for z in (0.9, 2.2, 3.5):
            if z < top - 0.2:
                p.cyl((x, y, z - 0.035), (x, y, z + 0.035), r + 0.028, METAL, n=18)
        for z in (1.5, 2.9, 4.2):
            if z < top:
                p.box((x, y / 2, z), (2 * r + 0.06, -y + r, 0.05), STEEL, 0.004, 1)
    p.cyl((-0.34, -0.21, 0.34), (-0.34, -0.50, 0.20), 0.11, RUST, n=18)  # the spout
    p.cyl((-0.34, -0.47, 0.215), (-0.34, -0.53, 0.185), 0.135, METAL, n=18)
    p.cyl((0.0, -0.175, 0.42), (0.26, -0.15, 0.42), 0.05, PAINT, n=12)
    p.cyl((0.26, -0.15, 3.3), (0.0, -0.175, 3.42), 0.05, "pbr_painted_metal.oxide", n=12)
    p.cyl((0.0, -0.17, 1.22), (0.0, -0.40, 1.22), 0.022, STEEL, n=10)
    p.ring((0.0, -0.40, 1.22), (0, 1, 0), 0.15, 0.016, "pbr_painted_metal.red", 24, 8)
    for i in range(3):
        a = math.radians(60 * i)
        p.beam((-0.15 * math.cos(a), -0.40, 1.22 - 0.15 * math.sin(a)), (0.15 * math.cos(a), -0.40, 1.22 + 0.15 * math.sin(a)), 0.016, "pbr_painted_metal.red")
    return p.build()


def tower():  # the relay tower over surface.lua's leg, deck and mast boxes: 3.6 m between legs, 30.6 m tall
    p = Prop("srf_tower")
    H, L = 24.0, 1.8
    corner = lambda i, z: Vector((L * (1, -1, -1, 1)[i], L * (1, 1, -1, -1)[i], z))
    for i in range(4):
        c = corner(i, 0)
        sx, sy = math.copysign(1, c.x), math.copysign(1, c.y)
        p.box((c.x, c.y, 0.17), (0.95, 0.95, 0.34), DAM, 0.05, 2)
        p.box((c.x, c.y, 0.36), (0.66, 0.66, 0.05), METAL, 0.008, 1)
        for bx in (-0.26, 0.26):
            for by in (-0.26, 0.26):
                p.cyl((c.x + bx, c.y + by, 0.38), (c.x + bx, c.y + by, 0.45), 0.030, STEEL, n=6)
        # an H section: two flanges and a web, spliced every 6 m
        p.box((c.x + sx * 0.19, c.y, H / 2 + 0.2), (0.045, 0.40, H - 0.4), PAINT, 0.004, 1)
        p.box((c.x - sx * 0.19, c.y, H / 2 + 0.2), (0.045, 0.40, H - 0.4), PAINT, 0.004, 1)
        p.box((c.x, c.y, H / 2 + 0.2), (0.36, 0.035, H - 0.4), PAINT, 0.0)
        for z in (6.0, 12.0, 18.0):
            for s in (-1, 1):
                p.box((c.x + s * 0.222, c.y, z), (0.022, 0.42, 0.62), METAL, 0.004, 1)
                for bz in (-0.22, -0.07, 0.08, 0.23):
                    for by in (-0.13, 0.13):
                        p.cyl((c.x + s * 0.23, c.y + by, z + bz), (c.x + s * 0.252, c.y + by, z + bz), 0.020, STEEL, n=6)
    bays = [4.3, 7.75, 11.9, 15.75, 19.9, 23.7]
    for k, (z0, z1) in enumerate(zip(bays, bays[1:])):
        for i in range(4):
            j = (i + 1) % 4
            a0, b0, a1, b1 = corner(i, z0), corner(j, z0), corner(i, z1), corner(j, z1)
            p.beam(a0, b0, 0.13, PAINT, 0.09)
            p.beam(a0, b1, 0.085, METAL, 0.05)
            p.beam(b0, a1, 0.085, METAL, 0.05)
            m = (a0 + b1) / 2
            p.box(m, (0.22, 0.22, 0.22), METAL, 0.0)
    for z in (8.3, 16.3, 24.5):  # guard rails on the decks and the top
        r = 2.02 if z < 24 else 2.30
        for i in range(4):
            u, v = Vector((r * (1, -1, -1, 1)[i], r * (1, 1, -1, -1)[i], z)), Vector((r * (-1, -1, 1, 1)[i], r * (1, -1, -1, 1)[i], z))
            for h in (0.55, 1.05):
                p.beam(u + Vector((0, 0, h)), v + Vector((0, 0, h)), 0.045, ORANGE)
            p.beam(u + Vector((0, 0, 0.09)), v + Vector((0, 0, 0.09)), 0.02, ORANGE, 0.16)
            for t in (0.0, 0.33, 0.67):
                q = u.lerp(v, t)
                p.beam(q, q + Vector((0, 0, 1.05)), 0.05, ORANGE)
    # a caged ladder on the +Y side (engine -Z, away from the gate)
    y = 2.32
    for x in (-0.24, 0.24):
        p.beam((x, y, 2.6), (x, y, 24.4), 0.05, STEEL)
    for i in range(62):
        p.cyl((-0.24, y, 2.75 + i * 0.35), (0.24, y, 2.75 + i * 0.35), 0.016, STEEL, n=6)
    for i in range(19):
        z, pts = 4.6 + i * 1.05, []
        for k in range(7):
            t = math.pi * k / 6
            pts.append(Vector((0.40 * math.cos(t), y + 0.05 + 0.62 * math.sin(t), z)))
        for u, v in zip(pts, pts[1:]):
            p.beam(u, v, 0.045, METAL, 0.010)
    for k in (1, 3, 5):
        t = math.pi * k / 6
        x, yy = 0.40 * math.cos(t), y + 0.05 + 0.62 * math.sin(t)
        p.beam((x, yy, 4.6), (x, yy, 23.5), 0.040, METAL, 0.010)
    for z in (6.0, 12.0, 18.0, 23.0):
        for x in (-0.24, 0.24):
            p.beam((x, 1.8, z), (x, y, z), 0.05, METAL)
    # microwave drums toward the valley (-Y, engine +Z), and side ones
    for x, z, r, dy in ((-0.75, 21.4, 0.98, 0.0), (1.05, 20.6, 0.62, 0.0), (1.10, 22.4, 0.62, 0.0)):
        p.cyl((x, -2.02, z), (x, -2.52, z), r, "pbr_painted_metal.white", n=36, bevel=0.03, seg=2)
        p.cyl((x, -2.52, z), (x, -2.56, z), r * 0.93, PLATE, n=36, bevel=0.01, seg=1)
        p.ring((x, -2.10, z), (0, 1, 0), r, 0.03, METAL, 36, 8)
        p.beam((x, -1.8, z + 0.25), (x, -2.05, z + 0.25), 0.10, METAL)
        p.beam((x, -1.8, z - 0.25), (x, -2.05, z - 0.25), 0.10, METAL)
    # cable tray up one leg
    p.box((1.45, -1.62, 13.0), (0.26, 0.05, 21.0), STEEL, 0.0)
    for x in (1.36, 1.42, 1.48, 1.54):
        p.cyl((x, -1.66, 2.5), (x, -1.66, 23.5), 0.018, RUBBER, n=8)
    # the mast: a slim lattice with whips
    q = lambda i, z: Vector((0.20 * math.cos(2.0944 * i), 0.20 * math.sin(2.0944 * i), z))
    for i in range(3):
        p.cyl(q(i, 24.5), q(i, 30.3), 0.028, ORANGE, n=8)
        for k in range(9):
            z = 24.7 + k * 0.62
            p.beam(q(i, z), q((i + 1) % 3, z + 0.62), 0.022, STEEL)
            p.beam(q(i, z), q((i + 1) % 3, z), 0.022, STEEL)
    for i, h in enumerate((2.6, 3.3, 2.1)):
        x, yy = 1.7 * math.cos(2.1 * i + 0.4), 1.7 * math.sin(2.1 * i + 0.4)
        p.cyl((x, yy, 24.5), (x, yy, 24.5 + h), 0.022, "pbr_painted_metal.white", r2=0.010, n=8)
        p.cyl((x, yy, 24.5), (x, yy, 24.8), 0.06, METAL, n=12)
    for x, yy in ((-1.2, 0.9), (0.9, -1.1)):
        p.box((x, yy, 24.95), (0.85, 0.60, 0.90), OLIVE, 0.03, 2)
        p.box((x, yy - 0.305, 24.98), (0.62, 0.02, 0.62), METAL, 0.006, 1)
    return p.build()


def gantry():  # a beam across the gorge (12.8 m, along x) with hoist and hook, and the guide poles under it; y 0 = water line
    p = Prop("spl_gantry")
    Z = 5.25
    p.box((0, 0, Z + 0.20), (12.8, 0.30, 0.045), ORANGE, 0.004, 1)
    p.box((0, 0, Z - 0.20), (12.8, 0.30, 0.045), ORANGE, 0.004, 1)
    p.box((0, 0, Z), (12.8, 0.035, 0.38), ORANGE, 0.0)
    for k in range(13):  # stiffeners
        p.box((-6.0 + k, 0, Z), (0.03, 0.26, 0.36), ORANGE, 0.0)
    for s in (-1, 1):  # wall brackets
        p.box((s * 5.85, 0, Z - 0.45), (0.12, 0.62, 1.30), METAL, 0.01, 1)
        p.beam((s * 5.8, 0, Z - 1.0), (s * 4.7, 0, Z - 0.24), 0.14, METAL)
        for y in (-0.22, 0.22):
            for z in (Z - 0.95, Z - 0.45, Z + 0.05):
                p.cyl((s * 5.79, y, z), (s * 5.74, y, z), 0.035, STEEL, n=6)
    p.box((0, 0, Z - 0.34), (0.70, 0.46, 0.26), DARK, 0.03, 2)  # hoist trolley and motor
    p.cyl((0.35, 0, Z - 0.36), (0.72, 0, Z - 0.36), 0.15, PAINT, n=24, bevel=0.012)
    p.cyl((-0.35, 0, Z - 0.36), (-0.52, 0, Z - 0.36), 0.18, DARK, n=24, bevel=0.012)
    for x in (-0.09, 0.09):  # the fall: two strands down to the hook block
        for k in range(21):
            z = Z - 0.50 - k * 0.075
            p.ring((x, 0, z), (1, 0, 0) if k % 2 else (0, 1, 0), 0.030, 0.010, STEEL, 12, 5)
    zh = 2.96  # the open hook holds the dock's ring at 2.76
    p.box((0, 0, zh + 0.16), (0.34, 0.16, 0.30), ORANGE, 0.03, 2)
    p.cyl((-0.10, 0, zh + 0.20), (0.10, 0, zh + 0.20), 0.13, METAL, n=22)
    for k in range(9):  # the hook itself
        a0, a1 = math.radians(90 - k * 28), math.radians(90 - (k + 1) * 28)
        c = Vector((0, 0, zh - 0.14))
        p.cyl(c + Vector((0.115 * math.cos(a0), 0, 0.115 * math.sin(a0))), c + Vector((0.115 * math.cos(a1), 0, 0.115 * math.sin(a1))), 0.036 - 0.002 * k, STEEL, n=10)
    for s in (-1, 1):  # guide poles, banded near the water
        p.cyl((s * 1.50, 0, -4.2), (s * 1.50, 0, Z - 0.22), 0.085, STEEL, n=18)
        for k in range(4):
            p.cyl((s * 1.50, 0, 0.45 + k * 0.34), (s * 1.50, 0, 0.62 + k * 0.34), 0.089, "pbr_painted_metal.red" if k % 2 else "pbr_painted_metal.white", n=18)
        p.box((s * 1.50, 0, Z - 0.27), (0.30, 0.30, 0.06), METAL, 0.01, 1)
    return p.build()


POD_SHARDS = 26


def arc(p, r, z, a0, a1, w, mat, n=22):  # a flat steel band on a circle; angle 0 is the front (+Y)
    for k in range(n):
        u, v = (math.radians(a0 + (a1 - a0) * (k + j) / n) for j in (0, 1))
        p.beam((r * math.sin(u), r * math.cos(u), z), (r * math.sin(v), r * math.cos(v), z), 0.035, mat, w)


def pod():  # a tube one stands in: foot, back, head piece. Front is +Y (engine -Z), the wall is behind
    p = Prop("kit_pod")
    p.cyl((0, 0, 0), (0, 0, 0.10), 0.64, DARK, n=44, bevel=0.02, seg=2)
    p.cyl((0, 0, 0.10), (0, 0, 0.15), 0.56, METAL, n=44, bevel=0.01)
    p.cyl((0, 0, 0.15), (0, 0, 0.158), 0.42, "pbr_diamond_plate", n=36)
    p.cyl((0, 0, 2.46), (0, 0, 2.86), 0.62, DARK, n=44, bevel=0.03, seg=2)
    p.cyl((0, 0, 2.42), (0, 0, 2.46), 0.56, METAL, n=44, bevel=0.01)
    p.cyl((0, 0, 2.86), (0, 0, 2.98), 0.30, METAL, n=28, bevel=0.02, seg=2)
    p.box((0, -0.50, 1.28), (0.46, 0.20, 2.30), DARK, 0.03, 2)
    p.box((0, -0.385, 1.28), (0.26, 0.05, 2.10), METAL, 0.01, 1)
    for z in (0.55, 0.95, 1.35, 2.05):  # ribs of the back
        p.box((0, -0.37, z), (0.40, 0.045, 0.055), STEEL, 0.008, 1)
    p.box((0, -0.335, 1.66), (0.24, 0.06, 0.30), RUBBER, 0.025, 2)
    for s in (-1, 1):
        p.cyl((s * 0.545, -0.12, 0.15), (s * 0.545, -0.12, 2.42), 0.032, STEEL, n=14)
        p.box((s * 0.50, -0.30, 1.28), (0.06, 0.22, 2.26), METAL, 0.012, 1)
        for z in (0.86, 1.30):  # open clamps
            for k in range(5):
                a0, a1 = math.radians(200 + k * 24), math.radians(224 + k * 24)
                c = Vector((s * 0.20, -0.22, z))
                e = lambda a: c + Vector((s * 0.10 * math.cos(a), 0.10 * math.sin(a) + 0.02, 0))
                p.beam(e(a0), e(a1), 0.022, STEEL, 0.05)
        for k in range(3):  # hoses from the head piece to the wall
            x = s * (0.18 + 0.13 * k)
            q = [Vector((x, -0.30, 2.84)), Vector((x, -0.42, 3.02 + 0.03 * k)), Vector((x * 1.04, -0.58, 3.02 + 0.03 * k)), Vector((x * 1.06, -0.66, 2.80))]
            for a, b in zip(q, q[1:]):
                p.cyl(a, b, 0.028 - 0.004 * k, RUBBER, n=10)
    for k in range(10):  # bolts round the foot
        a = math.radians(36 * k + 18)
        p.cyl((0.60 * math.sin(a), 0.60 * math.cos(a), 0.10), (0.60 * math.sin(a), 0.60 * math.cos(a), 0.118), 0.018, STEEL, n=6)
    p.box((0, 0.605, 2.66), (0.30, 0.05, 0.27), METAL, 0.012, 2)  # plate for the number
    return p.build()


def pod_glass():  # the sliding front: 210 degrees of glass between two steel bands
    p = Prop("kit_pod_glass")
    n, r = 30, 0.545
    q = [(r * math.sin(math.radians(-105 + 210 * k / n)), r * math.cos(math.radians(-105 + 210 * k / n))) for k in range(n + 1)]
    p.mesh([Vector((x, y, z)) for z in (0.20, 2.40) for x, y in q], [(k, k + 1, n + 2 + k, n + 1 + k) for k in range(n)], "pod_glass")
    for z in (0.19, 2.40):
        arc(p, r, z, -105, 105, 0.045, STEEL)
    return p.build()


def pod_glass_broken():  # what is left of one
    p = Prop("kit_pod_glass_broken")
    rnd, n, r = random.Random(3), POD_SHARDS, 0.545
    for low in (True, False):
        for k in range(n):
            a0, a1 = (math.radians(-105 + 210 * (k + j) / n) for j in (0, 1))
            mid = abs(k - n * 0.5) / n
            t0, t1 = (0.10 + rnd.random() * 0.35 + (0.9 if low else 0.6) * mid for _ in (0, 1))
            z, s = (0.20, 1) if low else (2.40, -1)
            v = [Vector((r * math.sin(a), r * math.cos(a), h)) for a, h in ((a0, z), (a1, z), (a1, z + s * t1), (a0, z + s * t0))]
            p.mesh(v, [(0, 1, 2, 3)], "pod_glass")
    arc(p, r, 0.19, -105, 105, 0.045, STEEL)
    arc(p, r, 2.40, -105, 105, 0.045, STEEL)
    return p.build()


def pod_mist():  # what stands between the glass and whoever is in there
    p = Prop("kit_pod_mist")
    n, r = 28, 0.44
    q = [(r * math.sin(2 * math.pi * k / n), r * math.cos(2 * math.pi * k / n)) for k in range(n)]
    p.mesh([Vector((x, y, z)) for z in (0.17, 2.41) for x, y in q], [(k, (k + 1) % n, n + (k + 1) % n, n + k) for k in range(n)], "pod_mist")
    return p.build()


def pod_ring():  # the light round the foot and under the head; its colour is set by the game
    p = Prop("kit_pod_ring")
    for z in (0.175, 2.395):
        arc(p, 0.49, z, -180, 180, 0.02, "pbr_painted_metal.state", 40)
    return p.build()


def pod_number(k):
    def make():
        p = Prop("kit_pod_n%d" % k)
        w, h, y = 0.055, 0.075, 0.634
        seg = {"a": ((-w, h), (w, h)), "b": ((w, h), (w, 0)), "c": ((w, 0), (w, -h)), "d": ((-w, -h), (w, -h)),
               "e": ((-w, 0), (-w, -h)), "f": ((-w, h), (-w, 0)), "g": ((-w, 0), (w, 0))}
        # (seen from the front, +X is on the left)
        for s in {1: "bc", 2: "abged", 3: "abgcd", 4: "fgbc", 5: "afgcd", 6: "afgedc", 7: "abc"}[k]:
            (x0, z0), (x1, z1) = seg[s]
            p.beam((-x0, y, 2.66 + z0), (-x1, y, 2.66 + z1), 0.018, "pbr_painted_metal.white", 0.006)
        return p.build()
    return make


def shaft_cell():  # 2.4 x 2.6 m of shaft wall with two sleepers behind glass; front is +Y, y 0 is the wall's face
    p = Prop("kit_shaft_cell")
    p.box((0, -0.35, 1.3), (2.4, 0.10, 2.6), DARK, 0.0)
    for z in (0.06, 2.54):
        p.box((0, -0.10, z), (2.4, 0.46, 0.12), METAL, 0.012, 1)
    for x in (-1.16, 0.0, 1.16):
        p.box((x, -0.12, 1.3), (0.08, 0.42, 2.36), METAL, 0.01, 1)
    for s in (-1, 1):
        x = s * 0.58
        p.cyl((x, -0.10, 0.12), (x, -0.10, 0.26), 0.40, DARK, n=20, bevel=0.012)
        p.cyl((x, -0.10, 2.28), (x, -0.10, 2.48), 0.40, DARK, n=20, bevel=0.012)
        n, r = 14, 0.36
        q = [(x + r * math.sin(math.radians(-90 + 180 * k / n)), -0.10 + r * math.cos(math.radians(-90 + 180 * k / n))) for k in range(n + 1)]
        p.mesh([Vector((a, b, z)) for z in (0.26, 2.28) for a, b in q], [(k, k + 1, n + 2 + k, n + 1 + k) for k in range(n)], "shaft_glass")
        # whoever sleeps in there: a shape, no more
        p.cyl((x, -0.16, 0.30), (x, -0.16, 0.98), 0.13, "shaft_sleeper", n=10)
        p.cyl((x, -0.16, 0.95), (x, -0.16, 1.55), 0.19, "shaft_sleeper", n=12, bevel=0.06)
        p.cyl((x, -0.15, 1.62), (x, -0.15, 1.86), 0.105, "shaft_sleeper", n=12, bevel=0.05)
        p.box((x, 0.10, 2.40), (0.16, 0.03, 0.05), "shaft_lamp" if s < 0 else "shaft_lamp_b", 0.0)
        p.box((x + 0.24, 0.10, 2.40), (0.04, 0.02, 0.04), "shaft_lamp_b", 0.0)
        for k in range(2):
            p.cyl((x - 0.20 + 0.10 * k, -0.02, 2.50), (x - 0.20 + 0.10 * k, -0.02, 2.62), 0.025, RUBBER, n=8)
    p.cyl((-1.2, 0.10, 2.50), (1.2, 0.10, 2.50), 0.035, ORANGE, n=10)
    return p.build()


def shaft_walk():  # 5 m of catwalk across the shaft, along x
    p = Prop("kit_shaft_walk")
    for s in (-1, 1):
        p.box((0, s * 0.42, 0), (5.0, 0.06, 0.16), METAL, 0.0)
        p.cyl((-2.5, s * 0.42, 0.98), (2.5, s * 0.42, 0.98), 0.022, STEEL, n=8)
        p.cyl((-2.5, s * 0.42, 0.52), (2.5, s * 0.42, 0.52), 0.014, STEEL, n=6)
        for k in range(5):
            p.cyl((-2.4 + 1.2 * k, s * 0.42, 0.05), (-2.4 + 1.2 * k, s * 0.42, 0.98), 0.018, STEEL, n=6)
    for k in range(25):
        p.box((-2.4 + 0.2 * k, 0, 0.05), (0.03, 0.80, 0.03), STEEL, 0.0)
    return p.build()


def spark_mark():  # where the drone would go: a flat ring with four ticks, its foot at z = 0
    p = Prop("spark_mark")
    arc(p, 0.44, 0.02, -180, 180, 0.03, "pbr_painted_metal.state", 36)
    for k in range(4):
        a = math.radians(90 * k)
        p.box((0.56 * math.sin(a), 0.56 * math.cos(a), 0.02), (0.05, 0.05, 0.03), "pbr_painted_metal.state", 0.0)
    return p.build()


def shaft_eye():  # what looks after them: a lamp on a rail carriage
    p = Prop("kit_shaft_eye")
    p.box((0, -0.16, 0), (0.46, 0.20, 0.34), DARK, 0.03, 2)
    p.cyl((0, -0.06, 0), (0, 0.20, 0), 0.13, METAL, n=22, bevel=0.015)
    p.cyl((0, 0.20, 0), (0, 0.215, 0), 0.105, "pbr_painted_metal.state", n=22)
    for s in (-1, 1):
        p.cyl((s * 0.28, -0.16, -0.12), (s * 0.28, -0.16, 0.12), 0.05, STEEL, n=12)
        p.cyl((s * 0.16, -0.12, -0.16), (s * 0.22, 0.14, -0.34), 0.022, STEEL, n=8)
    return p.build()


def dock():  # floating dock 2.6 x 2.2 m, deck at z = 0.15 (the collider is 0.3 thick around 0), sleeves for the guide poles
    p = Prop("spl_dock")
    for y in (-0.74, 0.74):  # steel floats
        p.cyl((-1.24, y, -0.22), (1.24, y, -0.22), 0.27, PAINT, n=26, bevel=0.03, seg=2)
        for x in (-0.8, 0.0, 0.8):
            p.ring((x, y, -0.22), (1, 0, 0), 0.272, 0.016, METAL, 28, 6)
    for x in (-1.1, 0.0, 1.1):
        p.box((x, 0, 0.02), (0.10, 2.1, 0.10), METAL, 0.01, 1)
    p.box((0, 0, 0.118), (2.46, 2.06, 0.05), "pbr_diamond_plate", 0.005, 1)
    for s in (-1, 1):
        p.box((0, s * 1.06, 0.075), (2.6, 0.08, 0.17), ORANGE, 0.015, 2)
        p.box((s * 1.26, 0, 0.075), (0.08, 2.04, 0.17), ORANGE, 0.015, 2)
        p.box((0, s * 0.90, 0.147), (2.30, 0.16, 0.006), HAZ, 0.0)
        p.cyl((s * 1.50, 0, -0.10), (s * 1.50, 0, 0.17), 0.135, DARK, n=22, bevel=0.01)  # sleeve and its arm
        p.box((s * 1.36, 0, 0.03), (0.20, 0.34, 0.12), DARK, 0.01, 1)
        for t in (-1, 1):  # rubber fenders, cleats
            p.cyl((t * 0.85, s * 1.125, -0.16), (t * 0.85, s * 1.125, 0.12), 0.055, RUBBER, n=14, bevel=0.01)
            p.box((s * 1.02, t * 0.62, 0.17), (0.07, 0.22, 0.035), STEEL, 0.01, 2)
    for a in (-1, 1):  # low lifting lugs, flat enough to step over
        p.beam((a * 0.16, 0, 0.145), (0, 0, 0.215), 0.035, STEEL)
    p.ring((0, 0, 0.21), (0, 1, 0), 0.05, 0.014, STEEL, 18, 6)
    return p.build()


def striker():  # the plate beside a hook, 1 m across, facing -Y (engine +Z); its rod goes up to the beam. To unit bounds
    p = Prop("spl_striker")
    p.cyl((0, -0.02, 0), (0, 0.05, 0), 0.50, "pbr_painted_metal.state", n=40, bevel=0.018, seg=2)
    p.ring((0, -0.03, 0), (0, 1, 0), 0.47, 0.030, METAL, 40, 8)
    p.cyl((0, -0.055, 0), (0, -0.02, 0), 0.20, "pbr_painted_metal.white", n=30, bevel=0.008)
    p.cyl((0, -0.075, 0), (0, -0.05, 0), 0.085, "pbr_painted_metal.state", n=24, bevel=0.006)
    p.cyl((0, 0.05, 0), (0, 0.12, 0), 0.12, METAL, n=20)
    p.box((0, 0.10, 0.33), (0.10, 0.045, 0.62), METAL, 0.01, 1)
    return p.build((1.0, 0.24, 1.0))


def tunnel():  # 6 m of rail tunnel along x; inside 3.3 wide, 3.6 high; the rail top is z = 0
    p = Prop("spl_tunnel")
    R, W, H, L = 1.65, 1.65, 1.95, 6.0
    prof = [Vector((0, -W, -0.32)), Vector((0, -W, H))] + [Vector((0, -R * math.cos(math.pi * k / 12), H + R * math.sin(math.pi * k / 12))) for k in range(1, 12)] + [Vector((0, W, H)), Vector((0, W, -0.32))]
    ex = Vector((L / 2, 0, 0))
    for u, v in zip(prof, prof[1:]):
        p.mesh([u - ex, v - ex, v + ex, u + ex], [(0, 1, 2, 3)], DAM)
    p.mesh([Vector((-L / 2, -W, -0.24)), Vector((L / 2, -W, -0.24)), Vector((L / 2, W, -0.24)), Vector((-L / 2, W, -0.24))], [(0, 1, 2, 3)], DAM)
    for x in (-L / 2 + 0.25, L / 2 - 2.75):  # steel ribs every 3 m
        for u, v in zip(prof, prof[1:]):
            m = (u + v) / 2
            n = Vector((0, -m.y, H - max(m.z, 0.0) if m.z > H else 0)).normalized()
            p.beam(u + n * 0.04 + Vector((x, 0, 0)), v + n * 0.04 + Vector((x, 0, 0)), 0.16, METAL, 0.10)
    for k in range(10):  # sleepers and rails
        p.box((-L / 2 + 0.3 + k * 0.6, 0, -0.19), (0.24, 2.4, 0.12), DAM, 0.012, 1)
    for s in (-1, 1):
        p.box((0, s * 1.0, -0.035), (L, 0.07, 0.07), STEEL, 0.0)
        p.box((0, s * 1.0, -0.11), (L, 0.13, 0.03), METAL, 0.0)
    for z, r in ((1.35, 0.035), (1.48, 0.022), (1.56, 0.022), (2.35, 0.065)):  # cables, a pipe
        p.cyl((-L / 2, W - 0.10, z), (L / 2, W - 0.10, z), r, RUBBER if r < 0.05 else ORANGE, n=10)
    for x in (-1.6, 1.6):
        p.box((x, W - 0.05, 1.6), (0.06, 0.10, 0.62), METAL, 0.0)
    p.box((0, -W + 0.09, 2.15), (0.95, 0.12, 0.20), DARK, 0.02, 2)  # the lamp: one per segment, left side
    p.box((0, -W + 0.155, 2.15), (0.82, 0.02, 0.12), "emit_warm", 0.004, 1)
    return p.build()


def portal():  # the tunnel's mouth in a rock face; the face is x = 0, the opening looks toward +x
    p = Prop("spl_portal")
    for s in (-1, 1):
        p.box((0.25, s * 2.02, 1.05), (1.3, 0.72, 3.5), DAM, 0.06, 2)
        p.box((0.92, s * 2.02, 2.95), (0.05, 0.46, 0.40), HAZ, 0.0)
        p.box((0.30, s * 2.02, 2.92), (1.5, 0.90, 0.26), DAM, 0.05, 2)
    for k in range(13):  # arch stones
        a = math.pi * k / 12
        p.box((0.22, -2.02 * math.cos(a), 1.95 + 1.0 + 1.35 * math.sin(a)), (1.25, 0.62, 0.62), DAM, 0.05, 2, Matrix.Rotation(-(a - math.pi / 2), 3, "X"))
    p.box((0.22, 0, 4.80), (1.35, 5.4, 0.42), DAM, 0.06, 2)
    p.box((0.88, 0, 4.36), (0.05, 1.5, 0.34), PAINT, 0.01, 1)
    p.box((0.91, 0, 4.36), (0.02, 1.36, 0.22), DARK, 0.0)
    for s in (-1, 1):
        p.box((0.98, s * 1.35, 3.6), (0.20, 0.26, 0.20), DARK, 0.03, 2)
        p.box((1.085, s * 1.35, 3.6), (0.02, 0.18, 0.12), "emit_warm", 0.0)
    return p.build()


# The Surface's end of the rail tunnel. The rail's height along the line, x in world metres
# (the same line as in tools/gen_terrain.py and assets/scripts/spillway.lua).
RAIL = [(413.5, 0.04), (415.5, -0.21), (430.0, -3.835), (436.0, -4.585)]


def rail_at(x):
    return float(np.interp(x, [a for a, _ in RAIL], [b for _, b in RAIL]))


def valley_cut():  # rails from the yard, the ramp with its retaining walls, the portal's inner collar; origin x = 413
    p = Prop("spl_valley_cut")

    def run(x0, x1, y0, y1, lo, hi, mat, step=0.5):  # a bar along the line: lo/hi are heights as functions of x
        xs = sorted({x0, x1, *[a for a, _ in RAIL if x0 < a < x1], *np.arange(x0 + step, x1, step).tolist()})
        for a, b in zip(xs, xs[1:]):
            v = [Vector((x - 413.0, y, z)) for x in (a, b) for y, z in ((y0, lo(x)), (y1, lo(x)), (y1, hi(x)), (y0, hi(x)))]
            faces = [(0, 3, 7, 4), (1, 5, 6, 2), (3, 2, 6, 7), (0, 4, 5, 1)]
            if a == x0:
                faces.append((0, 1, 2, 3))
            if b == x1:
                faces.append((4, 7, 6, 5))
            p.mesh(v, faces, mat)

    def off(d):
        return lambda x: rail_at(x) + d

    def flat(z):
        return lambda x: z

    run(413.0, 424.3, -1.8, 1.8, off(-0.6), off(-0.055), DAM)  # the ramp's floor
    for s in (-1, 1):
        run(402.0, 424.3, s * 1.0 - 0.035, s * 1.0 + 0.035, off(-0.07), off(0.0), STEEL)
        run(402.0, 424.3, s * 1.0 - 0.07, s * 1.0 + 0.07, off(-0.10), off(-0.07), METAL)
        run(414.6, 423.6, s * 1.60 - 0.09, s * 1.60 + 0.09, off(-0.07), off(-0.035), DARK)  # drain grates
    x = 402.35
    while x < 424.0:
        tilt = math.atan((rail_at(x + 0.1) - rail_at(x - 0.1)) / 0.2)
        p.box((x - 413.0, 0, rail_at(x) - 0.078), (0.24, 2.4, 0.13), METAL if x < 413.4 else DAM, 0.012, 1,
              Matrix.Rotation(-tilt, 3, "Y"))
        x += 0.6
    p.box((402.05 - 413.0, 0, 0.18), (0.28, 2.3, 0.34), DARK, 0.05, 2)  # the buffer stop
    p.box((402.20 - 413.0, 0, 0.24), (0.04, 2.1, 0.16), HAZ, 0.0)

    for s in (-1, 1):
        def band(a, b):
            return (min(s * a, s * b), max(s * a, s * b))
        run(414.0, 423.5, *band(1.86, 2.22), off(-0.7), flat(0.14), DARK)  # behind the joints
        x = 414.0
        while x < 423.4:  # cast panels, a joint between them
            run(x + 0.015, min(x + 2.4, 423.5) - 0.015, *band(1.72, 2.18), off(-0.65), flat(0.14), DAM)
            x += 2.4
        run(413.9, 423.45, *band(1.64, 2.30), flat(0.14), flat(0.27), DAM)  # the coping
        run(414.0, 423.45, *band(1.70, 1.74), off(-0.07), off(0.16), DARK)  # a damp plinth
        for x in (415.0, 416.7, 418.4, 420.1, 421.8, 423.3):  # the fence on the coping
            p.box((x - 413.0, s * 1.98, 0.70), (0.07, 0.07, 0.90), METAL, 0.01, 1)
            p.box((x - 413.0, s * 1.98, 0.285), (0.18, 0.18, 0.03), DARK, 0.0)
        for z in (0.72, 1.14):
            p.cyl((2.0, s * 1.98, z), (10.35, s * 1.98, z), 0.028, ORANGE, n=10)
        p.cyl((2.0, s * 1.98, 1.14), (1.45, s * 1.98, 0.30), 0.028, ORANGE, n=10)
        for x in (416.4, 418.8, 421.2):  # weep holes
            p.box((x - 413.0, s * 1.715, rail_at(x) + 0.35), (0.12, 0.02, 0.09), DARK, 0.0)

    # the collar: closes the gap between the portal's arch and the tunnel's own, behind the gate
    x, base = 424.34 - 413.0, rail_at(424.34)
    R, H = 1.66, 2.02
    inner = [(-R, -0.6)] + [(-R * math.cos(math.pi * k / 16), H + R * math.sin(math.pi * k / 16)) for k in range(17)] + [(R, -0.6)]
    outer = [(-2.25, -0.6)] + [(-2.25 if k < 5 else (2.25 if k > 11 else -2.25 + 4.5 * (k - 4) / 8), 4.5 if 4 <= k <= 12 else H + (4.5 - H) * min(k, 16 - k) / 4) for k in range(17)] + [(2.25, -0.6)]
    for i in range(len(inner) - 1):
        q = [inner[i], inner[i + 1], outer[i + 1], outer[i]]
        v = [Vector((x + d, y, base + z)) for d in (0.0, 0.16) for y, z in q]
        p.mesh(v, [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1)], DAM)
    g, gz = 423.62 - 413.0, rail_at(423.62)  # fixed bars over the gate, up into the arch
    for k in range(-11, 12):
        y = k * 0.14
        top = min(3.9, 2.95 + math.sqrt(max(1.66 ** 2 - y * y, 0.0)) * 0.75)
        p.cyl((g, y, gz + 3.08), (g, y, gz + top), 0.018, METAL, n=8)
    p.box((g, 0, gz + 3.10), (0.10, 3.42, 0.10), DARK, 0.02, 2)
    return p.build()


def tunnel_gate():  # one leaf of the portal's gate: origin at the hinge's foot, the leaf toward +y
    p = Prop("spl_tgate")
    W = 1.63
    for y in (0.04, W - 0.04):
        p.box((0, y, 1.53), (0.09, 0.08, 2.98), DARK, 0.015, 2)
    for z in (0.10, 1.05, 2.96):
        p.box((0, W / 2, z), (0.08, W, 0.09), DARK, 0.015, 2)
    for k in range(1, 11):
        p.cyl((0, 0.04 + k * 0.141, 0.10), (0, 0.04 + k * 0.141, 2.96), 0.020, METAL, n=10)
    p.box((-0.052, W / 2, 1.05), (0.012, W - 0.16, 0.20), HAZ, 0.0)
    for z in (0.45, 2.55):
        p.cyl((0, 0.0, z - 0.14), (0, 0.0, z + 0.14), 0.05, STEEL, n=14)
    return p.build()


def shutter():  # the tunnel's roller shutter, hanging from its origin (scaled upward into the drum to open)
    p = Prop("spl_shutter")
    for k in range(24):
        z = -0.08 - k * 0.16
        p.box((0, 0, z), (0.07, 3.36, 0.152), METAL if k % 2 else DARK, 0.018, 1)
    p.box((0, 0, -3.91), (0.14, 3.38, 0.16), HAZ, 0.012, 1)
    return p.build()


def shutter_frame():  # its guides and drum; origin on the rail
    p = Prop("spl_shutter_frame")
    for s in (-1, 1):
        for x in (-0.11, 0.11):
            p.box((x, s * 1.62, 1.62), (0.07, 0.14, 3.72), DARK, 0.01, 1)
        p.box((0.155, s * 1.60, 2.25), (0.03, 0.10, 0.16), "emit_amber", 0.004, 1)
        p.box((-0.155, s * 1.60, 2.25), (0.03, 0.10, 0.16), "emit_amber", 0.004, 1)
    p.box((0, 0, 3.68), (0.42, 3.4, 0.40), METAL, 0.05, 2)
    return p.build()


def railcar():  # work car along x, 3.4 x 2.6 m deck at z = 0.15 (the collider box is 0.3 thick around 0)
    p = Prop("spl_railcar")
    p.box((0, 0, 0.0), (3.4, 2.5, 0.16), METAL, 0.02, 2)
    p.box((0, 0, 0.125), (3.3, 2.4, 0.05), "pbr_diamond_plate", 0.006, 1)
    for s in (-1, 1):
        p.box((0, s * 1.25, 0.05), (3.44, 0.10, 0.24), "pbr_painted_metal.orange", 0.02, 2)
        p.box((s * 1.70, 0, 0.05), (0.10, 2.5, 0.24), HAZ, 0.0)
        p.box((s * 1.82, 0, -0.02), (0.18, 0.5, 0.16), DARK, 0.03, 2)
        for x in (-1.05, 1.05):
            p.cyl((x, s * 1.04, -0.20), (x, s * 0.94, -0.20), 0.20, STEEL, n=28, bevel=0.012)
            p.cyl((x, s * 0.94, -0.20), (x, s * 0.90, -0.20), 0.235, STEEL, n=28)
            p.box((x, s * 1.12, -0.13), (0.34, 0.08, 0.20), DARK, 0.02, 2)
        for x in (-1.55, -0.52, 0.52, 1.55):  # side rails
            p.cyl((x, s * 1.18, 0.15), (x, s * 1.18, 1.12), 0.024, "pbr_painted_metal.orange", n=10)
        for z in (0.62, 1.12):
            p.cyl((-1.55, s * 1.18, z), (1.55, s * 1.18, z), 0.024, "pbr_painted_metal.orange", n=10)
    for y in (-1.04, 1.04):
        p.cyl((y, -1.04, -0.20), (y, 1.04, -0.20), 0.045, METAL, n=12)
    p.box((1.38, 0, 0.62), (0.36, 1.1, 0.94), PAINT, 0.05, 3)  # the driver's desk, a head lamp in front
    p.box((1.30, 0, 1.12), (0.44, 1.14, 0.06), DARK, 0.015, 2)
    for k in range(4):
        p.cyl((1.22, -0.36 + k * 0.24, 1.15), (1.22, -0.36 + k * 0.24, 1.18), 0.03, "emit_amber" if k == 1 else STEEL, n=12)
    p.cyl((1.56, 0, 0.72), (1.66, 0, 0.72), 0.17, DARK, n=28, bevel=0.01)
    p.cyl((1.655, 0, 0.72), (1.67, 0, 0.72), 0.14, "emit_warm", n=28)
    p.box((-1.30, 0.62, 0.42), (0.52, 0.8, 0.52), OLIVE, 0.03, 2)
    return p.build()


def bars(p, items, mat):
    """Many square bars (a, b, width, height) as one mesh: gratings."""
    verts, faces = [], []
    for a, b, w, h in items:
        a, b = Vector(a), Vector(b)
        d = (b - a).normalized()
        u = Vector((-d.y, d.x, 0)) * w / 2
        k, up = len(verts), Vector((0, 0, h / 2))
        for q in (a, b):
            verts += [q - u - up, q + u - up, q + u + up, q - u + up]
        faces += [(k, k + 1, k + 2, k + 3), (k + 7, k + 6, k + 5, k + 4)]
        faces += [(k + i, k + 4 + i, k + 4 + (i + 1) % 4, k + (i + 1) % 4) for i in range(4)]
    return p.mesh(verts, faces, mat)


def bridge_section(name, L, half, tip):
    """One telescoping half of the ravine bridge: a pony truss on either side of a grating deck.
    Origin: middle of the section, on top of the deck; it runs along x, the free end is +x."""
    p = Prop(name)
    n = 5
    bay = L / n
    low, high = -0.52, 1.03 if tip else 1.10
    for s in (-1, 1):
        y = s * half
        p.box((0, y, low), (L, 0.11, 0.15), PAINT, 0.012, 1)
        p.box((0, y, high), (L, 0.10, 0.09), PAINT, 0.016, 2)
        p.box((0, y, -0.10), (L, 0.07, 0.20), PAINT, 0.008, 1)
        p.box((0, y - s * 0.045, 0.075), (L, 0.012, 0.15), HAZ, 0.0)  # toe board
        p.cyl((-L / 2, y - s * 0.03, 0.56), (L / 2, y - s * 0.03, 0.56), 0.018, STEEL, n=8)
        for i in range(n + 1):
            x = -L / 2 + min(max(i * bay, 0.06), L - 0.06)
            p.beam((x, y, low), (x, y, high), 0.075, PAINT, 0.085)
            for z, h in ((low + 0.05, 0.30), (high - 0.05, 0.24)):
                p.box((x, y + s * 0.055, z), (0.34 if 0 < i < n else 0.22, 0.014, h), METAL, 0.0)
                for bx in (-0.10, 0.0, 0.10):
                    for bz in (-0.07, 0.07):
                        p.cyl((x + bx * (1 if 0 < i < n else 0.6), y + s * 0.060, z + bz), (x + bx * (1 if 0 < i < n else 0.6), y + s * 0.074, z + bz), 0.014, STEEL, n=6)
            if i < n:
                a, b = -L / 2 + i * bay, -L / 2 + (i + 1) * bay
                p.beam((a, y, low if i % 2 else high), (b, y, high if i % 2 else low), 0.055, PAINT, 0.055)
    for i in range(n + 1):
        x = -L / 2 + min(max(i * bay, 0.07), L - 0.07)
        p.box((x, 0, -0.19), (0.10, 2 * half, 0.15), "pbr_painted_metal.oxide", 0.0)
        if i < n:
            a, b = x, x + bay * 0.96
            p.beam((a, -half, low), (b, half, low), 0.05, METAL, 0.03)
            p.beam((a, half, low), (b, -half, low), 0.05, METAL, 0.03)
    for y in (-half * 0.5, 0, half * 0.5):
        p.box((0, y, -0.075), (L, 0.05, 0.09), "pbr_painted_metal.oxide", 0.0)
    w = half - 0.10
    k = int(2 * w / 0.062)
    items = [((-L / 2, -w + 2 * w * i / k, -0.016), (L / 2, -w + 2 * w * i / k, -0.016), 0.012, 0.032) for i in range(k + 1)]
    m = int(L / 0.17)
    items += [((-L / 2 + (i + 0.5) * L / m, -w, -0.008), (-L / 2 + (i + 0.5) * L / m, w, -0.008), 0.010, 0.012) for i in range(m)]
    bars(p, items, STEEL)
    if tip:
        x = L / 2
        p.box((x - 0.05, 0, -0.17), (0.10, 2 * half + 0.1, 0.34), PAINT, 0.012, 1)
        p.box((x - 0.16, 0, 0.004), (0.30, 2 * half - 0.12, 0.010), HAZ, 0.0)  # the nose: hazard plate
        p.box((x + 0.004, 0, -0.10), (0.010, 2 * half, 0.17), HAZ, 0.0)
        for s in (-1, 1):
            y = s * half
            p.cyl((x - 0.02, s * half * 0.62, -0.26), (x + 0.05, s * half * 0.62, -0.26), 0.07, RUBBER, n=16, bevel=0.012, seg=1)
            p.beam((x - 0.06, y, low), (x - 0.06, y, high + 0.12), 0.11, PAINT)
            p.box((x - 0.06, y, high + 0.14), (0.15, 0.15, 0.03), DARK, 0.006, 1)
            p.cyl((x - 0.06, y, high + 0.155), (x - 0.06, y, high + 0.26), 0.045, "srf_lamp_blue", n=14, bevel=0.02, seg=2)
            p.cyl((x - 0.06, y, high + 0.148), (x - 0.06, y, high + 0.185), 0.058, DARK, n=14)
    else:
        for s in (-1, 1):  # the rack the drive pinion runs on, and rollers the tip section rides on
            p.box((0, s * (half + 0.055), 0.30), (L, 0.035, 0.07), METAL, 0.0)
            for i in range(3):
                x = L / 2 - 0.35 - i * 0.55
                p.cyl((x, s * (half - 0.17), -0.36), (x, s * (half - 0.05), -0.36), 0.075, STEEL, n=16, bevel=0.01, seg=1)
        p.box((L / 2 - 0.05, 0, 0.005), (0.10, 2 * half - 0.22, 0.012), HAZ, 0.0)
    return p.build()


def bridge_west():
    """West bank: concrete seat, runway with guide rollers, drive, control mast. Origin: the rim, ground level;
    the bank lies toward -x, north is +y."""
    p = Prop("srf_bridge_west")
    p.box((-0.62, 0, -1.18), (1.56, 3.9, 1.00), DAM, 0.03, 2)
    for s in (-1, 1):
        p.box((-0.62, s * 1.72, -0.80), (1.56, 0.50, 1.72), DAM, 0.03, 2)
        p.box((-4.05, s * 1.72, -0.06), (5.4, 0.42, 0.28), DAM, 0.025, 2)
        for x in (-6.2, -5.0, -3.8, -2.6, -1.4, -0.3):
            z = 0.08 if x < -1.35 else 0.06
            p.box((x, s * 1.72, z + 0.012), (0.34, 0.30, 0.024), METAL, 0.004, 1)
            p.box((x, s * 1.64, z + 0.13), (0.16, 0.07, 0.24), PAINT, 0.008, 1)
            p.box((x, s * 1.56, z + 0.245), (0.20, 0.24, 0.03), PAINT, 0.006, 1)
            p.cyl((x, s * 1.42, z + 0.13), (x, s * 1.42, z + 0.235), 0.075, STEEL, n=18, bevel=0.01, seg=1)
            for bx in (-0.12, 0.12):
                p.cyl((x + bx, s * 1.82, z + 0.02), (x + bx, s * 1.82, z + 0.05), 0.018, STEEL, n=6)
        # buffers at the far end of the runway
        p.box((-6.66, s * 1.22, 0.28), (0.14, 0.20, 0.80), PAINT, 0.01, 1)
        p.beam((-7.15, s * 1.22, 0.0), (-6.70, s * 1.22, 0.55), 0.09, PAINT)
        p.box((-6.66, s * 1.22, 0.60), (0.16, 0.22, 0.14), HAZ, 0.0)
        p.cyl((-6.60, s * 1.22, 0.40), (-6.46, s * 1.22, 0.40), 0.075, RUBBER, n=16, bevel=0.015, seg=1)
        for z in (-0.95, -1.35):  # weep holes and stains on the seat's face
            p.cyl((0.15, s * 0.8, z), (0.175, s * 0.8, z), 0.045, DARK, n=12)
    p.box((0.165, 0, -0.71), (0.02, 3.4, 0.07), METAL, 0.0)
    p.box((-1.06, 0, -0.024), (1.16, 2.26, 0.024), PLATE, 0.0)  # the sill people step over; the deck slides across it
    for x in (-1.5, -0.62):
        p.box((x, 0, -0.38), (0.10, 2.2, 0.68), METAL, 0.0)
    # the drive on the south side
    p.box((-2.3, -2.42, 0.06), (1.7, 0.95, 0.16), DAM, 0.02, 1)
    p.box((-2.0, -2.30, 0.42), (0.55, 0.50, 0.58), PAINT, 0.03, 2)
    p.cyl((-2.32, -2.30, 0.44), (-3.02, -2.30, 0.44), 0.21, OLIVE, n=24, bevel=0.02, seg=2)
    for i in range(7):
        p.cyl((-2.42 - i * 0.075, -2.30, 0.44), (-2.45 - i * 0.075, -2.30, 0.44), 0.232, OLIVE, n=24)
    p.box((-2.7, -2.30, 0.18), (0.55, 0.36, 0.10), METAL, 0.0)
    p.box((-2.62, -2.30, 0.70), (0.22, 0.22, 0.12), DARK, 0.012, 1)
    p.cyl((-2.0, -2.05, 0.33), (-2.0, -1.50, 0.33), 0.05, STEEL, n=14)
    p.box((-2.0, -1.72, 0.33), (0.16, 0.14, 0.30), METAL, 0.01, 1)
    p.box((-2.0, -1.44, 0.33), (0.36, 0.10, 0.36), "pbr_painted_metal.orange", 0.02, 2)  # pinion guard
    # the control mast on the north side: cabinet, blue lens, a beacon on top (its lamp is lit by the script)
    x, y = -0.75, 2.30
    p.box((x, y, 0.05), (0.55, 0.55, 0.16), DAM, 0.02, 1)
    p.box((x, y, 1.35), (0.10, 0.10, 2.6), PAINT, 0.01, 1)
    p.box((x, y - 0.16, 1.25), (0.55, 0.22, 0.80), DARK, 0.018, 2)
    p.box((x, y - 0.275, 1.25), (0.47, 0.014, 0.70), PAINT, 0.004, 1)
    p.box((x, y - 0.286, 1.44), (0.26, 0.012, 0.10), "srf_lamp_blue", 0.004, 1)
    for i, m in enumerate(("pbr_painted_metal.white", ORANGE, DARK)):
        p.cyl((x - 0.12 + i * 0.12, y - 0.28, 1.20), (x - 0.12 + i * 0.12, y - 0.315, 1.20), 0.026, m, n=14)
    p.box((x, y - 0.285, 1.00), (0.30, 0.008, 0.12), HAZ, 0.0)
    p.box((x, y, 2.66), (0.20, 0.20, 0.04), DARK, 0.006, 1)
    for a in (0.0, 1.57, 3.14, 4.71):
        p.beam((x + 0.085 * math.cos(a), y + 0.085 * math.sin(a), 2.68), (x + 0.085 * math.cos(a), y + 0.085 * math.sin(a), 2.90), 0.014, STEEL)
    p.cyl((x, y, 2.90), (x, y, 2.93), 0.11, DARK, n=16)
    p.cyl((x + 0.02, y - 0.02, 0.10), (x + 0.02, y - 0.10, 0.86), 0.022, RUBBER, n=8)
    return p.build()


def bridge_east():  # near bank: the seat the nose comes down on. Origin: the rim, ground level; the bank is +x
    p = Prop("srf_bridge_east")
    p.box((0.62, 0, -0.84), (1.20, 3.9, 1.66), DAM, 0.035, 2)
    p.box((0.05, 0, -0.62), (0.16, 2.9, 0.16), METAL, 0.01, 1)
    for y in (-1.1, 0, 1.1):
        p.box((-0.02, y, -0.80), (0.12, 0.22, 0.30), METAL, 0.01, 1)
    p.box((0.07, 0, -0.006), (0.16, 3.6, 0.03), HAZ, 0.0)
    p.box((0.72, 0, -0.004), (1.10, 2.30, 0.016), PLATE, 0.0)
    for s in (-1, 1):
        y = s * 1.50
        p.box((0.32, y, 0.02), (0.30, 0.30, 0.03), METAL, 0.004, 1)
        p.box((0.32, y, 0.58), (0.13, 0.13, 1.14), PAINT, 0.012, 1)
        p.box((0.32, y, 0.86), (0.14, 0.14, 0.16), HAZ, 0.0)
        p.box((0.32, y, 1.165), (0.17, 0.17, 0.03), DARK, 0.006, 1)
        p.cyl((0.32, y, 1.18), (0.32, y, 1.27), 0.05, "srf_lamp_blue", n=14, bevel=0.02, seg=2)
        for z in (0.55, 1.05):  # a short guard rail back from the edge
            p.cyl((0.32, y, z), (1.35, y + s * 0.22, z), 0.022, PAINT, n=10)
        p.cyl((1.35, y + s * 0.22, 0.0), (1.35, y + s * 0.22, 1.05), 0.026, PAINT, n=10)
    return p.build()


def lamp_lens():  # a signal lamp's glass, 0.17 m high; the script gives it its light
    p = Prop("srf_lamp_lens")
    p.cyl((0, 0, 0), (0, 0, 0.02), 0.085, DARK, n=16)
    p.lathe([(0.066, 0.02), (0.070, 0.05), (0.066, 0.11), (0.048, 0.145), (0.0, 0.158)], "pbr_painted_metal.white", n=16)
    return p.build()


def pole():  # carries a power feed: steel tube, cross arm along x, insulators 5.05 m up at x = +-0.42
    p = Prop("srf_pole")
    p.box((0, 0, 0.10), (0.46, 0.46, 0.32), DAM, 0.03, 2)
    p.box((0, 0, 0.27), (0.26, 0.26, 0.025), METAL, 0.004, 1)
    for a in (0.8, 2.37, 3.94, 5.51):
        p.cyl((0.13 * math.cos(a), 0.13 * math.sin(a), 0.27), (0.13 * math.cos(a), 0.13 * math.sin(a), 0.315), 0.014, STEEL, n=6)
    p.cyl((0, 0, 0.2), (0, 0, 2.7), 0.070, PAINT, r2=0.062, n=14)
    p.cyl((0, 0, 2.66), (0, 0, 5.0), 0.052, PAINT, r2=0.044, n=14)
    p.cyl((0, 0, 2.62), (0, 0, 2.72), 0.078, METAL, n=14)
    p.box((0, 0, 4.82), (1.10, 0.075, 0.085), PAINT, 0.008, 1)
    for s in (-1, 1):
        p.beam((s * 0.42, 0.0, 4.80), (0, 0, 4.40), 0.035, METAL, 0.012)
        p.cyl((s * 0.42, 0, 4.86), (s * 0.42, 0, 4.90), 0.016, STEEL, n=8)
        for i, r in enumerate((0.052, 0.046, 0.040)):
            p.cyl((s * 0.42, 0, 4.895 + i * 0.045), (s * 0.42, 0, 4.93 + i * 0.045), r, "pbr_painted_metal.white", r2=r * 0.7, n=14)
    p.box((0, -0.105, 3.12), (0.16, 0.13, 0.22), DARK, 0.012, 2)  # the lamp's box; its lens sits on top
    p.box((0, -0.10, 2.05), (0.30, 0.02, 0.30), METAL, 0.004, 1)  # number plate
    p.box((0, -0.06, 2.05), (0.10, 0.08, 0.06), METAL, 0.0)
    p.cyl((0.075, 0, 0.3), (0.062, 0, 3.1), 0.016, RUBBER, n=8)
    for z in (0.9, 1.6, 2.4):
        p.cyl((0, 0, z), (0, 0, z + 0.03), 0.082, STEEL, n=14)
    return p.build()


def feeder():  # where a feed starts: the cabinet the cell belongs to, its cradle empty. Front toward -Y (engine +Z)
    p = Prop("srf_feeder")
    p.box((0, 0, 0.05), (1.10, 0.66, 0.22), DAM, 0.025, 2)
    p.box((0, 0.02, 0.86), (0.92, 0.46, 1.40), OLIVE, 0.022, 2)
    p.box((0, 0.02, 1.58), (0.99, 0.56, 0.05), DARK, 0.012, 1)
    p.box((-0.205, -0.215, 0.72), (0.43, 0.018, 1.02), OLIVE, 0.006, 1)
    for i in range(6):
        p.box((-0.205, -0.226, 0.36 + i * 0.045), (0.30, 0.012, 0.018), DARK, 0.0)
    p.box((-0.03, -0.235, 0.80), (0.022, 0.03, 0.18), STEEL, 0.004, 1)
    # the open cradle: a dark recess with a yellow ring and two clamps
    p.box((0.225, -0.212, 0.72), (0.40, 0.012, 1.02), DARK, 0.0)
    p.ring((0.225, -0.226, 0.42), (0, 1, 0), 0.135, 0.018, "pbr_painted_metal.orange", 24, 8)
    p.ring((0.225, -0.226, 1.02), (0, 1, 0), 0.135, 0.018, "pbr_painted_metal.orange", 24, 8)
    for z in (0.42, 1.02):
        p.cyl((0.225, -0.21, z), (0.225, -0.25, z), 0.05, "pbr_metal.brass", n=16)
    for s in (-1, 1):
        p.box((0.225 + s * 0.17, -0.25, 0.72), (0.03, 0.08, 0.30), METAL, 0.006, 1)
    p.box((-0.205, -0.232, 1.40), (0.30, 0.02, 0.30), METAL, 0.004, 1)  # number plate
    p.box((0.225, -0.225, 1.40), (0.40, 0.012, 0.10), HAZ, 0.0)
    p.box((0.30, 0.02, 1.64), (0.16, 0.16, 0.08), DARK, 0.01, 1)  # lamp foot
    p.cyl((0, 0.02, 1.58), (0, 0.02, 1.68), 0.05, METAL, n=14)
    p.cyl((-0.35, 0.30, 0.10), (-0.35, 0.30, 1.30), 0.030, STEEL, n=10)
    return p.build()


def bench_frame():  # carries the panel over the junction bench; origin on the ground under its middle, front toward -Y
    p = Prop("srf_bench_frame")
    for s in (-1, 1):
        p.box((s * 2.68, 0, 0.05), (0.36, 0.36, 0.20), DAM, 0.02, 1)
        p.box((s * 2.68, 0, 1.62), (0.10, 0.10, 3.14), PAINT, 0.008, 1)
        p.beam((s * 2.68, 0.0, 1.55), (s * 2.20, 0.0, 2.03), 0.05, PAINT)
    for z in (2.04, 2.98):
        p.box((0, 0, z), (5.36, 0.07, 0.07), PAINT, 0.006, 1)
    p.box((0, -0.02, 2.51), (5.28, 0.03, 0.90), METAL, 0.0)
    for s in (-1, 1):
        p.box((s * 2.62, -0.045, 2.51), (0.045, 0.045, 0.92), DARK, 0.006, 1)
    for z in (2.06, 2.96):
        p.box((0, -0.045, z), (5.28, 0.045, 0.045), DARK, 0.006, 1)
    for x in (-1.733, 0, 1.733):
        p.box((x, -0.02, 3.06), (0.24, 0.20, 0.10), DARK, 0.012, 1)  # the feeds' lamps sit here
        p.cyl((x + 0.72, 0, 3.0), (x + 0.72, 0, 3.22), 0.05, "pbr_painted_metal.white", r2=0.035, n=14)
        p.cyl((x, 0.05, 2.0), (x * 1.04, 0.05, 0.9), 0.028, RUBBER, n=8)
    p.box((0, 0.10, 2.51), (0.9, 0.16, 0.5), DARK, 0.02, 1)
    return p.build()


def lift_shaft():
    """The freight lift's shaft above its landing. Origin: the landing's floor under the platform's middle; the shaft is
    drawn from 3.4 m up. Its walls stand well back from the platform (2.1 x 4.1 m), so there is room for what lifts it."""
    p = Prop("srf_shaft")
    hx, hy, z0, z1 = 1.95, 2.85, 3.4, 13.4
    h, c = z1 - z0, (z0 + z1) / 2
    for s in (-1, 1):
        p.box((s * (hx + 0.1), 0, c), (0.2, 2 * hy + 0.4, h), DAM, 0.0)
        p.box((0, s * (hy + 0.1), c), (2 * hx, 0.2, h), DAM, 0.0)
        p.box((s * (hx + 1.1) / 2, 0, z0 + 0.05), (hx - 1.1, 2 * hy, 0.10), DAM, 0.0)
        p.box((0, s * (hy + 2.1) / 2, z0 + 0.05), (2.2, hy - 2.1, 0.10), DAM, 0.0)
        p.box((s * 1.13, 0, z0 + 0.12), (0.05, 4.3, 0.16), HAZ, 0.0)
        p.box((0, s * 2.14, z0 + 0.12), (2.3, 0.05, 0.16), HAZ, 0.0)
        # guide rail: a T section on brackets, one on either side of the platform
        p.box((s * 1.24, 0, c), (0.10, 0.02, h), STEEL, 0.0)
        p.box((s * 1.30, 0, c), (0.02, 0.14, h), STEEL, 0.0)
        for y in (-1.9, 1.9):  # hoist ropes
            p.cyl((s * 1.17, y, z0), (s * 1.17, y, z1 - 0.9), 0.014, METAL, n=6)
            p.cyl((s * 1.17, y + 0.06, z0), (s * 1.17, y + 0.06, z1 - 0.9), 0.014, METAL, n=6)
    n = 5
    for i in range(n + 1):  # steel frames every 2 m
        z = min(z0 + 0.35 + i * 1.95, z1 - 0.1)
        for s in (-1, 1):
            p.box((s * (hx - 0.05), 0, z), (0.10, 2 * hy, 0.16), PAINT, 0.0)
            p.box((s * (hx - 0.11), 0, z), (0.02, 2 * hy, 0.22), PAINT, 0.0)
            p.box((0, s * (hy - 0.05), z), (2 * hx, 0.10, 0.16), PAINT, 0.0)
            p.beam((s * (hx - 0.1), 0.0, z), (s * 1.303, 0.0, z), 0.07, METAL)
            p.beam((s * (hx - 0.1), 0.45, z), (s * 1.306, 0.05, z), 0.045, METAL)
            p.beam((s * (hx - 0.1), -0.45, z), (s * 1.306, -0.05, z), 0.045, METAL)
            for y in (-0.55, 0.55):
                p.box((s * (hx - 0.125), y, z), (0.02, 0.10, 0.10), METAL, 0.0)
    # west: cable tray and a loom; north and south walls: pipes, a ladder
    x = -hx + 0.09
    p.box((x, -1.55, c), (0.05, 0.62, h), METAL, 0.0)
    for k, (r, m) in enumerate(((0.035, RUBBER), (0.028, RUBBER), (0.04, "pbr_painted_metal.orange"), (0.028, RUBBER), (0.035, RUBBER), (0.022, "pbr_painted_metal.white"))):
        p.cyl((x + 0.06, -1.80 + k * 0.10, z0), (x + 0.06, -1.80 + k * 0.10, z1), r, m, n=8)
    for i in range(9):
        p.box((x + 0.10, -1.55, z0 + 0.6 + i * 1.1), (0.05, 0.64, 0.04), STEEL, 0.0)
    for k, (xx, r, m) in enumerate(((-1.2, 0.09, RUST), (-0.92, 0.06, PAINT), (-0.74, 0.045, "pbr_painted_metal.oxide"))):
        p.cyl((xx, hy - 0.14, z0), (xx, hy - 0.14, z1), r, m, n=12)
        for i in range(5):
            p.cyl((xx, hy - 0.14, z0 + 1.0 + i * 1.95), (xx, hy - 0.14, z0 + 1.06 + i * 1.95), r + 0.025, METAL, n=12)
    for xx in (0.75, 1.20):
        p.box((xx, hy - 0.22, c), (0.05, 0.03, h), STEEL, 0.0)
    for i in range(int(h / 0.32)):
        p.cyl((0.75, hy - 0.22, z0 + 0.2 + i * 0.32), (1.20, hy - 0.22, z0 + 0.2 + i * 0.32), 0.014, STEEL, n=6)
    for y in (1.70, 1.80):  # its ropes run through it, the full height of the shaft
        p.cyl((hx - 0.24, y, z0), (hx - 0.24, y, z1 - 0.7), 0.014, METAL, n=6)
    # the counterweight's guides on the east side
    for y in (1.05, 2.45):
        p.box((hx - 0.24, y, c), (0.10, 0.05, h), STEEL, 0.0)
    # lamps: caged, one per frame, changing sides; surface.lua puts a light at each (LAMPS there)
    for i in range(5):
        z, s = z0 + 1.15 + i * 1.95, 1 if i % 2 else -1
        y = -s * 0.95
        p.box((s * (hx - 0.05), y, z), (0.10, 0.30, 0.42), DARK, 0.015, 1)
        p.box((s * (hx - 0.115), y, z), (0.04, 0.20, 0.32), "emit_warm", 0.01, 1)
        for q in (-0.09, 0.0, 0.09):
            p.box((s * (hx - 0.15), y, z + q), (0.012, 0.26, 0.012), STEEL, 0.0)
        p.box((s * (hx - 0.05), y + 0.62, z - 0.35), (0.10, 0.34, 0.50), PAINT, 0.012, 1)  # a junction box beside it
        p.cyl((s * (hx - 0.05), y + 0.62, z - 0.6), (s * (hx - 0.05), y + 0.62, z - 1.75), 0.016, RUBBER, n=6)
    # the head: beams that carry the sheaves, a motor, a grating, and daylight above it
    for y in (-1.9, 1.9):
        p.box((0, y + 0.16, z1 - 0.62), (2 * hx, 0.10, 0.26), PAINT, 0.0)
        p.box((0, y - 0.16, z1 - 0.62), (2 * hx, 0.10, 0.26), PAINT, 0.0)
    p.cyl((-1.75, 0.35, z1 - 0.45), (-1.05, 0.35, z1 - 0.45), 0.20, OLIVE, n=18)
    p.box((-0.8, 0.35, z1 - 0.45), (0.45, 0.42, 0.45), PAINT, 0.02, 1)
    bars(p, [((-hx + 0.007 + i * 0.13, -hy, z1 - 0.18), (-hx + 0.007 + i * 0.13, hy, z1 - 0.18), 0.02, 0.05) for i in range(1, 30)], METAL)
    p.box((0, 0, z1 + 0.05), (2 * hx, 2 * hy, 0.02), "srf_daylight", 0.0)
    return p.build()


def sheave():  # turns while the lift moves; axis along x
    p = Prop("srf_sheave")
    for x in (-0.05, 0.05):
        p.ring((x, 0, 0), (1, 0, 0), 0.40, 0.030, PAINT, 28, 8)
    p.ring((0, 0, 0), (1, 0, 0), 0.375, 0.030, METAL, 28, 8)
    for i in range(3):
        a = math.pi * i / 3
        p.beam((0, -0.37 * math.cos(a), -0.37 * math.sin(a)), (0, 0.37 * math.cos(a), 0.37 * math.sin(a)), 0.05, PAINT)
    p.cyl((-0.10, 0, 0), (0.10, 0, 0), 0.075, METAL, n=16)
    return p.build()


def counterweight():  # goes down as the platform goes up; 1.3 m along y, origin in its middle
    p = Prop("srf_counterweight")
    p.box((0, 0, 0.86), (0.16, 1.30, 0.10), PAINT, 0.0)
    p.box((0, 0, -0.86), (0.16, 1.30, 0.10), PAINT, 0.0)
    for y in (-0.62, 0.62):
        p.box((0, y, 0), (0.12, 0.05, 1.7), PAINT, 0.0)
    for i in range(9):
        p.box((0, 0, -0.70 + i * 0.155), (0.13, 1.16, 0.140), "pbr_corrugated.rust" if i % 4 == 1 else METAL, 0.012, 1)
    p.box((-0.075, 0, 0.0), (0.01, 0.5, 0.16), HAZ, 0.0)
    return p.build()


def yard_door():  # one leaf of the head-house's sliding door: 2.04 x 3.42 m, hangs from a rail; origin bottom middle
    p = Prop("srf_yard_door")
    w, h = 2.04, 3.42
    p.box((0, 0, h / 2), (w, 0.05, h - 0.04), PAINT, 0.0)
    for x in (-w / 2 + 0.05, w / 2 - 0.05):
        p.box((x, 0, h / 2), (0.10, 0.10, h), DARK, 0.008, 1)
    for z in (0.06, 1.05, 2.25, h - 0.06):
        p.box((0, 0, z), (w, 0.10, 0.12), DARK, 0.008, 1)
    for i in range(7):
        x = -w / 2 + 0.22 + i * 0.267
        for z0, z1 in ((0.14, 0.97), (2.33, h - 0.14)):
            for s in (-1, 1):
                p.box((x, s * 0.032, (z0 + z1) / 2), (0.07, 0.02, z1 - z0), PAINT, 0.0)
    for s in (-1, 1):
        p.box((0, s * 0.040, 1.14), (w - 0.2, 0.012, 0.10), HAZ, 0.0)
        p.box((0, s * 0.040, 1.72), (1.10, 0.02, 0.70), DARK, 0.01, 1)
        p.box((0, s * 0.048, 1.72), (0.98, 0.012, 0.58), "srf_daylight", 0.0)  # a pane of dirty glass with the day behind it
        p.box((0, s * 0.058, 1.72), (0.03, 0.012, 0.58), DARK, 0.0)
    for x in (-0.7, 0.7):  # hangers
        p.box((x, 0, h + 0.05), (0.08, 0.03, 0.20), METAL, 0.0)
        p.cyl((x, -0.05, h + 0.13), (x, 0.05, h + 0.13), 0.06, STEEL, n=14)
    return p.build()


def roots(name, seed):  # tree roots a bank has let go of: they come out of the soil at the origin and hang toward -Y (engine +Z)
    p, r = Prop(name), random.Random(seed)
    for k in range(13):
        x, y, z = r.uniform(-0.65, 0.65), r.uniform(0.10, 0.25), r.uniform(-0.12, 0.10)
        q, d = Vector((x, y, z)), Vector((r.uniform(-0.5, 0.5), -1.0, r.uniform(-0.1, 0.35))).normalized()
        thick, n, step = r.uniform(0.012, 0.040) * (1.6 if k < 3 else 1), 11, r.uniform(0.09, 0.17)
        verts, faces = [], []
        for i in range(n):
            rad = thick * (1 - 0.88 * i / (n - 1))
            side = d.cross(Vector((0, 0, 1)) if abs(d.z) < 0.9 else Vector((1, 0, 0))).normalized()
            up = side.cross(d)
            for j in range(5):
                a = 2 * math.pi * j / 5
                verts.append(q + side * (math.cos(a) * rad) + up * (math.sin(a) * rad))
            if i:
                b = 5 * (i - 1)
                faces += [(b + j, b + (j + 1) % 5, b + 5 + (j + 1) % 5, b + 5 + j) for j in range(5)]
            q = q + d * step
            d = (d + Vector((r.uniform(-0.35, 0.35), r.uniform(-0.12, 0.22), -0.42 + r.uniform(-0.25, 0.25)))).normalized()
        p.mesh(verts, faces, "pbr_bark")
    return p.build()


HARD = {f.__name__: f for f in (generator, relay_unit, container, shed, module, mast, dish, fence, sign)}


def hard(fn):
    def run(out):
        reset()
        ob = fn()
        path = os.path.join(out, ob.name + ".glb")
        kit.export(ob, path)
        return path
    return run


ALL = {
    "srf_rock_large_a": lambda o: rock(o, "srf_rock_large_a", "rock_09"),
    "srf_rock_large_c": lambda o: rock(o, "srf_rock_large_c", "rock_07"),
    "srf_rock_tall_b": lambda o: rock(o, "srf_rock_tall_b", "namaqualand_boulder_04"),
    "srf_stone_large_b": lambda o: rock(o, "srf_stone_large_b", "boulder_01"),
    "srf_stone_tall_a": lambda o: rock(o, "srf_stone_tall_a", "rock_moss_set_01", ["rock_moss_set_01_rock01"], seat=0.17),
    "srf_stone_small_c": lambda o: rock(o, "srf_stone_small_c", "rock_moss_set_01", ["rock_moss_set_01_rock06"], 1500),
    "srf_barrel": barrel, "srf_barrels": barrels, "srf_crate": crate, "srf_crate_large": crate_large,
    "srf_stump_old": stump_old, "srf_stump_tall": stump_tall, "srf_log_large": log_large,
    "srf_plant_flat": plant_flat,
    "srf_bush_a": lambda o: bush(o, "srf_bush_a", 12, 7),
    "srf_bush_detailed": lambda o: bush(o, "srf_bush_detailed", 14, 13),
    "srf_bush_large": lambda o: bush(o, "srf_bush_large", 13, 23),
    "srf_grass_leafs": grass_leafs,
    "srf_tree_pine_a": lambda o: conifer(o, "srf_tree_pine_a", 3, 0.11, 23, 7, 0.85, 0.08, 5, 0.02, 24, 0.06),
    "srf_tree_pine_b": lambda o: conifer(o, "srf_tree_pine_b", 8, 0.34, 19, 7, 0.42, 0.20, 16, 0.10, 18, 0.20),
    "srf_tree_tall": lambda o: conifer(o, "srf_tree_tall", 17, 0.19, 23, 7, 0.55, 0.10, 8, 0.06, 32, 0.16,
                                       ((0.20, 0.27), (0.56, 0.62))),
    "srf_tree_oak": oak, "srf_tree_dead": dead_tree,
    **{"srf_" + n: hard(f) for n, f in HARD.items() if n != "fence"},
    "srf_fence": hard(fence), "srf_fence_fortified": hard(lambda: fence(True)),
    "spl_turbine": hard(turbine), "spl_pier": hard(pier),
    "kit_shaft_cell": hard(shaft_cell), "kit_shaft_walk": hard(shaft_walk), "kit_shaft_eye": hard(shaft_eye), "spark_mark": hard(spark_mark),
    "kit_pod": hard(pod), "kit_pod_glass": hard(pod_glass), "kit_pod_glass_broken": hard(pod_glass_broken), "kit_pod_mist": hard(pod_mist), "kit_pod_ring": hard(pod_ring),
    **{"kit_pod_n%d" % k: hard(pod_number(k)) for k in range(1, 8)},
    "spl_gantry": hard(gantry), "spl_dock": hard(dock), "spl_striker": hard(striker), "spl_tunnel": hard(tunnel), "spl_portal": hard(portal), "spl_railcar": hard(railcar),
    "spl_valley_cut": hard(valley_cut), "spl_tgate": hard(tunnel_gate), "spl_shutter": hard(shutter), "spl_shutter_frame": hard(shutter_frame),
    "srf_shaft": hard(lift_shaft), "srf_sheave": hard(sheave), "srf_counterweight": hard(counterweight), "srf_yard_door": hard(yard_door),
    "srf_lamp_lens": hard(lamp_lens), "srf_pole": hard(pole), "srf_feeder": hard(feeder), "srf_bench_frame": hard(bench_frame),
    "srf_roots_a": hard(lambda: roots("srf_roots_a", 4)), "srf_roots_b": hard(lambda: roots("srf_roots_b", 11)),
    "srf_bridge_a": hard(lambda: bridge_section("srf_bridge_a", 6.6, 1.25, False)),
    "srf_bridge_b": hard(lambda: bridge_section("srf_bridge_b", 6.4, 1.10, True)),
    "srf_bridge_west": hard(bridge_west), "srf_bridge_east": hard(bridge_east),
    "srf_tower": hard(tower), "spl_lamp_post": hard(lamp_post), "spl_railing": hard(railing), "spl_buttress": hard(buttress), "spl_drains": hard(drains),
}


TERRAIN = ()  # (tools/gen_terrain.py and gen_dam_rock.py shade their srf_terr_* and spl_terr_* themselves)
SMOOTH_ALL = ()


def read_glb(path):
    b = open(path, "rb").read()
    n = struct.unpack_from("<I", b, 12)[0]
    return json.loads(b[20:20 + n]), b[28 + n:]


def accessor(g, data, i):
    a = g["accessors"][i]
    v = g["bufferViews"][a["bufferView"]]
    comp = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
    dtype = {5121: np.uint8, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}[a["componentType"]]
    size = comp * np.dtype(dtype).itemsize
    start, stride = v.get("byteOffset", 0) + a.get("byteOffset", 0), v.get("byteStride", size)
    raw = np.frombuffer(data, np.uint8, offset=start, count=stride * (a["count"] - 1) + size)
    raw = np.stack([raw[k * stride:k * stride + size] for k in range(a["count"])])
    return np.frombuffer(raw.tobytes(), dtype).reshape(a["count"], comp)


def smooth_normals(corner_pos, sharp):
    """corner_pos: (triangles, 3, 3). Faces around a point share a normal across edges flatter than `sharp` degrees."""
    cross = np.cross(corner_pos[:, 1] - corner_pos[:, 0], corner_pos[:, 2] - corner_pos[:, 0]).astype(float)
    length = np.linalg.norm(cross, axis=1)
    face = cross / np.maximum(length, 1e-12)[:, None]
    ids = {}
    vid = np.array([[ids.setdefault(tuple(np.round(p, 4)), len(ids)) for p in tri] for tri in corner_pos])
    around = [[] for _ in ids]
    for f, tri in enumerate(vid):
        for c, v in enumerate(tri):
            around[v].append((f, c))
    limit = math.cos(math.radians(sharp))
    out = np.zeros_like(corner_pos, dtype=float)
    for v, fan in enumerate(around):
        parent = list(range(len(fan)))

        def find(i):
            while parent[i] != i:
                i = parent[i]
            return i

        edges = {}
        for i, (f, c) in enumerate(fan):
            for other in (vid[f][(c + 1) % 3], vid[f][(c + 2) % 3]):
                for j in edges.get(other, ()):
                    if sharp >= 180 or face[f] @ face[fan[j][0]] >= limit:
                        parent[find(i)] = find(j)
                edges.setdefault(other, []).append(i)
        total = {}
        for i, (f, c) in enumerate(fan):
            a = corner_pos[f][(c + 1) % 3] - corner_pos[f][c]
            b = corner_pos[f][(c + 2) % 3] - corner_pos[f][c]
            d = np.linalg.norm(a) * np.linalg.norm(b)
            w = math.acos(max(-1.0, min(1.0, float(a @ b) / d))) if d > 1e-12 and length[f] > 1e-12 else 0.0
            total[find(i)] = total.get(find(i), 0) + face[f] * w
        for i, (f, c) in enumerate(fan):
            n = total[find(i)]
            m = np.linalg.norm(n)
            out[f, c] = n / m if m > 1e-9 else (face[f] if length[f] > 1e-12 else (0, 1, 0))
    return out


def terrain(out, name):
    """Re-shades a collider mesh from assets/models: same triangles and positions, new normals, shared vertices."""
    src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "assets", "models", name + ".glb")
    g, data = read_glb(src)
    prims = g["meshes"][0]["primitives"]
    old = []
    for p in prims:
        attrs = {k: accessor(g, data, i) for k, i in p["attributes"].items()}
        old.append((attrs, accessor(g, data, p["indices"]).ravel().astype(np.int64)))
    corner = np.concatenate([a["POSITION"][i].reshape(-1, 3, 3) for a, i in old])
    normals = smooth_normals(corner, 180 if name in SMOOTH_ALL else 50).astype(np.float32)
    # keep the side the source was lit from, whatever the winding says
    source = np.concatenate([a["NORMAL"][i].reshape(-1, 3, 3) for a, i in old])
    normals[(normals * source).sum(2).mean(1) < 0] *= -1
    blob, views, accs, at = bytearray(), [], [], 0

    def add(arr, comp, typ, target, bounds=False):
        while len(blob) % 4:
            blob.append(0)
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": arr.nbytes, "target": target})
        blob.extend(arr.tobytes())
        a = {"bufferView": len(views) - 1, "componentType": comp, "count": len(arr), "type": typ}
        if bounds:
            a["min"], a["max"] = arr.min(0).tolist(), arr.max(0).tolist()
        accs.append(a)
        return len(accs) - 1

    for p, (attrs, ind) in zip(prims, old):
        n = len(ind) // 3
        keys = [k for k in attrs if k != "NORMAL"]
        cols = {k: attrs[k][ind] for k in keys}
        cols["NORMAL"] = normals[at:at + n].reshape(-1, 3)
        at += n
        seen, first, new = {}, [], []
        rows = [b"".join(cols[k][c].tobytes() for k in cols) for c in range(len(ind))]
        for c, row in enumerate(rows):
            if row not in seen:
                seen[row] = len(first)
                first.append(c)
            new.append(seen[row])
        big = len(first) > 65535
        new = np.array(new, np.uint32 if big else np.uint16)
        for k in cols:
            v = np.ascontiguousarray(cols[k][first])
            assert v.dtype == np.float32, "unexpected attribute type"
            p["attributes"][k] = add(v, 5126, "VEC%d" % v.shape[1], 34962, k == "POSITION")
        p["indices"] = add(new, 5125 if big else 5123, "SCALAR", 34963)
        # the collider must not move: identical corners, identical order
        assert np.array_equal(cols["POSITION"][first][new.astype(np.int64)], attrs["POSITION"][ind])
    g["accessors"], g["bufferViews"], g["buffers"] = accs, views, [{"byteLength": len(blob)}]
    js = json.dumps(g, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    blob.extend(b"\0" * (-len(blob) % 4))
    path = os.path.join(out, name + ".glb")
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 28 + len(js) + len(blob)))
        f.write(struct.pack("<II", len(js), 0x4E4F534A) + js)
        f.write(struct.pack("<II", len(blob), 0x004E4942) + bytes(blob))
    g2, d2 = read_glb(path)  # and verify what actually landed on disk
    for q, (attrs, ind) in zip(g2["meshes"][0]["primitives"], old):
        a = accessor(g2, d2, q["attributes"]["POSITION"])[accessor(g2, d2, q["indices"]).ravel().astype(np.int64)]
        assert np.array_equal(a, attrs["POSITION"][ind])
    print("TERRAIN", name, "positions and triangle order identical;", len(corner), "tris; vertices",
          sum(len(a["POSITION"]) for a, _ in old), "->",
          sum(g2["accessors"][q["attributes"]["POSITION"]]["count"] for q in g2["meshes"][0]["primitives"]))
    return path


ALL.update({n: (lambda o, n=n: terrain(o, n)) for n in TERRAIN})


def report(path):
    b = open(path, "rb").read()
    n = struct.unpack_from("<I", b, 12)[0]
    g = json.loads(b[20:20 + n])
    t = sum(g["accessors"][p["indices"]]["count"] // 3 for m in g["meshes"] for p in m["primitives"])
    pos = [g["accessors"][p["attributes"]["POSITION"]] for m in g["meshes"] for p in m["primitives"]]
    mn = [min(a["min"][k] for a in pos) for k in range(3)]
    mx = [max(a["max"][k] for a in pos) for k in range(3)]
    texs = []
    for im in g.get("images", []):
        v = g["bufferViews"][im["bufferView"]]
        d = b[28 + n + v.get("byteOffset", 0):][:v["byteLength"]]
        if d[:4] == b"\x89PNG":
            texs.append(struct.unpack(">I", d[16:20])[0])
        else:
            i = 2
            while d[i + 1] not in (0xC0, 0xC1, 0xC2):
                i += 2 + struct.unpack(">H", d[i + 2:i + 4])[0]
            texs.append(struct.unpack(">H", d[i + 7:i + 9])[0])
    return {"name": os.path.basename(path)[:-4], "tris": t, "kb": len(b) // 1024, "tex": texs,
            "size": [round(mx[k] - mn[k], 2) for k in range(3)], "min_y": round(mn[1], 3)}


def main(src, out, names):
    global SRC
    SRC = os.path.abspath(src)
    out = os.path.abspath(out)
    os.makedirs(out, exist_ok=True)
    for name in names or ALL:
        print("OUT", json.dumps(report(ALL[name](out))), flush=True)


if __name__ == "__main__" and "--" in sys.argv:
    argv = sys.argv[sys.argv.index("--") + 1:]
    main(argv[0], argv[1], argv[2:])
