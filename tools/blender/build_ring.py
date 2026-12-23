"""tools/blender/build_ring.py: writes assets/models/wood_ring.glb, the painted steel ring the hook takes.

Origin in the middle of the ring, facing -Y (glTF +Z); the bolted plate is behind it.

    blender -b --factory-startup -P tools/blender/build_ring.py [-- --preview out_dir]
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import bpy  # noqa: E402
import foe_kit as F  # noqa: E402
from foe_kit import BLACK, IRON, RUST, STEEL, V, kit  # noqa: E402

NAME = "wood_ring"
YELLOW = "pbr_painted_metal.yellow"
kit.MATS.update({YELLOW: ((0.86, 0.58, 0.07), 0.5, 0.1, 1.7, None)})
R, r = 0.225, 0.025  # 0.5 m across, the bar 5 cm thick
MAJOR, MINOR = 24, 8
BACK = 0.15          # the plate's face, behind the ring


def ring(b):
    """Bands of yellow and black, the bottom rubbed to bare steel by what has hung on it."""
    def at(i, k):
        a, c = 2 * math.pi * i / MAJOR, 2 * math.pi * k / MINOR
        q = R + r * math.cos(c)
        return V(q * math.sin(a), r * math.sin(c), -q * math.cos(a))  # i = 0 is the bottom
    bands = {}
    for i in range(MAJOR):
        mat = STEEL if i in (0, MAJOR - 1) else (YELLOW if ((i + 1) // 3) % 2 else BLACK)
        bands.setdefault(mat, []).append(i)
    for mat, segs in bands.items():
        verts, faces = [], []
        for i in segs:
            base = len(verts)
            verts += [at(i + j, k) for j in (0, 1) for k in range(MINOR)]
            faces += [(base + k, base + MINOR + k, base + MINOR + (k + 1) % MINOR, base + (k + 1) % MINOR)
                      for k in range(MINOR)]
        me = bpy.data.meshes.new("r")
        me.from_pydata(verts, [], faces)
        ob = bpy.data.objects.new("r", me)
        bpy.context.scene.collection.objects.link(ob)
        for p in me.polygons:
            p.use_smooth = True
        ob.data.materials.append(kit.material(mat))
        b.P.parts.append(ob)
    # paint gone, on the face and the outer edge
    for n in range(18):
        a = b.rng.uniform(0.3, 2 * math.pi - 0.3)
        c = b.rng.uniform(math.pi * 1.15, math.pi * 1.85) if n % 3 else b.rng.uniform(-0.3, 0.3)
        radial = V(math.sin(a), 0, -math.cos(a))
        normal = radial * math.cos(c) + V(0, math.sin(c), 0)
        b.chip(radial * R + normal * r * 0.99, normal, b.rng.uniform(0.006, 0.012), RUST if n % 4 else STEEL,
               (1.4, 0.7))


def bracket(b):
    b.box((0, BACK + 0.014, 0.0), (0.24, 0.028, 0.15), IRON, 0.008)
    for x in (-0.088, 0.088):
        for z in (-0.047, 0.047):
            b.cyl((x, BACK, z), (x, BACK - 0.014, z), 0.017, STEEL, n=6)
    for s in (-1, 1):  # two flat arms out to collars round the ring's sides: the middle stays open
        a, c = V(s * 0.085, BACK + 0.004, 0), V(s * R, 0.018, 0)
        b.beam(a, c, (0, 0, 1), 0.052, 0.024, BLACK, 0.004)
        b.cyl((s * R, 0, -0.034), (s * R, 0, 0.034), r + 0.009, BLACK, n=10)
    for x, z in ((-0.04, 0.03), (0.055, -0.035)):
        b.chip((x, BACK - 0.0003, z), (0, -1, 0), 0.022, RUST)


def main(out):
    b = F.Build(NAME, seed=9)
    b.P.hair = 0.0
    ring(b)
    bracket(b)
    b.on("root")
    b.bake_parts()
    ob = F.join(list(b.P.parts), NAME)
    ob.vertex_groups.clear()
    n = F.tri_count(ob.data)
    path = os.path.join(F.MODELS, NAME + ".glb")
    F.export_static(ob, path)
    co = [v.co for v in ob.data.vertices]
    print("RING triangles %d bytes %d" % (n, os.path.getsize(path)),
          "bounds", [(round(min(v[i] for v in co), 3), round(max(v[i] for v in co), 3)) for i in range(3)])
    assert n < 800
    if out:
        scene = bpy.context.scene
        scene.render.engine = "BLENDER_WORKBENCH"
        sh = scene.display.shading
        sh.light, sh.color_type, sh.show_cavity = "STUDIO", "MATERIAL", True
        for m in ob.data.materials:
            m.diffuse_color = (*kit.MATS[m.name][0], 1.0)
        scene.render.film_transparent = True
        cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
        scene.collection.objects.link(cam)
        scene.camera = cam
        cam.data.type = "ORTHO"
        F.stills(ob, out, NAME, (0, 0.05, 0), 0.72, (500, 500))


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    main(os.path.abspath(args[args.index("--preview") + 1]) if "--preview" in args else None)
