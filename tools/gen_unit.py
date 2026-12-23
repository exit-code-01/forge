"""tools/gen_unit.py: builds assets/models/kit_unit.glb, the clean first body of the UNIT series (the spare in the tubes).

The same robot the surface relay keeper was first drawn as: a stocky unit with a
visor head, antenna, back-mounted dish and jointed limbs, in worn painted plate
over bare joints. Rigid skinning (each part follows one bone), 15 joints, three
clips: Idle (loop), Interact, Cheer. Parts are built with the kit's helpers
(tools/blender/build_kit.py); material names match assets/materials/materials.ini.

Run headless from the repo root:
    blender -b --factory-startup -P tools/gen_unit.py
    blender -b --factory-startup -P tools/gen_unit.py -- --preview out_dir   # also PNG stills
    ... -- --out file.glb                                                    # write elsewhere
Blender 4.4+ (written against 5.3). Authored facing -Y (glTF +Z), 1.55 m tall.

The spare body with the legs it is given later (assets/models/unit_strider.glb, and the legs alone as
strider_legs.glb):    ... -- --strider [--preview out_dir]
The same body on Bram's legs (assets/models/unit_drum.glb):    ... -- --drum [--preview out_dir]

Importing it builds nothing: build() returns the joined mesh with one vertex group
per bone (J, PARENT give the skeleton), which tools/blender/build_deaths.py breaks up.
"""
import math
import os
import sys

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "blender"))
import build_kit as kit  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "models", "kit_unit.glb")
FPS = 30

kit.MATS.update({  # colour, roughness, metallic, metres per texture repeat, emission
    "wren_shell": ((0.80, 0.50, 0.12), 0.5, 0.1, 1.7, None),    # weathered relay yellow
    "wren_plate": ((0.78, 0.76, 0.70), 0.5, 0.1, 1.7, None),    # off-white panels
    "wren_joint": ((0.30, 0.31, 0.34), 0.45, 1.0, 1.0, None),   # dark metal
    "wren_teal": ((0.06, 0.40, 0.43), 0.5, 0.1, 1.7, None),     # accents
    "wren_visor": ((0.012, 0.014, 0.018), 0.08, 0.0, 1.0, None),
    "wren_glow": ((0.45, 0.95, 1.00), 0.4, 0.0, 1.0, (0.30, 0.90, 1.0)),  # eyes, chest light
})
SHELL, PLATE, JOINT, TEAL, VISOR, GLOW = "wren_shell", "wren_plate", "wren_joint", "wren_teal", "wren_visor", "wren_glow"
STEEL, RUBBER, HAZ = "pbr_metal", "pbr_rubber", "pbr_hazard"
P = None  # the kit piece being built
bones = []  # the bone each of P.parts follows


def on(bone):  # everything added since the last call belongs to this bone
    bones.extend([bone] * (len(P.parts) - len(bones)))


# ---- joints (Blender Z up, facing -Y) -------------------------------------
J = {
    "root": (0, 0, 0), "hips": (0, 0, 0.70), "chest": (0, 0, 0.86), "head": (0, 0, 1.24),
    "antenna": (0.10, 0.02, 1.50),
    "upper_arm.L": (0.31, 0, 1.14), "forearm.L": (0.33, 0, 0.86),
    "upper_arm.R": (-0.31, 0, 1.14), "forearm.R": (-0.33, 0, 0.86),
    "thigh.L": (0.12, 0, 0.68), "shin.L": (0.12, 0, 0.38), "foot.L": (0.12, 0, 0.08),
    "thigh.R": (-0.12, 0, 0.68), "shin.R": (-0.12, 0, 0.38), "foot.R": (-0.12, 0, 0.08),
}
PARENT = {
    "hips": "root", "chest": "hips", "head": "chest", "antenna": "head",
    "upper_arm.L": "chest", "forearm.L": "upper_arm.L", "upper_arm.R": "chest", "forearm.R": "upper_arm.R",
    "thigh.L": "hips", "shin.L": "thigh.L", "foot.L": "shin.L",
    "thigh.R": "hips", "shin.R": "thigh.R", "foot.R": "shin.R",
}

def rx(deg):
    return Matrix.Rotation(math.radians(deg), 3, "X")


def bellows(a, b, r, n, mat=RUBBER):  # a ribbed sleeve between two points
    a, b = Vector(a), Vector(b)
    P.cyl(a, b, r * 0.80, mat, n=20)
    for i in range(n):
        P.ring(a.lerp(b, (i + 0.5) / n), b - a, r * 0.84, r * 0.17, mat, 20, 6)


def disc(c, axis, r, w, mat, cap=STEEL):  # a joint housing with a bolted cap on both sides
    c, ax = Vector(c), Vector(axis).normalized()
    P.cyl(c - ax * w / 2, c + ax * w / 2, r, mat, n=22, bevel=0.006, seg=1)
    for s in (-1, 1):
        P.cyl(c + ax * s * w / 2, c + ax * s * (w / 2 + 0.008), r * 0.62, cap, n=16, bevel=0.003, seg=1)
        side = ax.orthogonal().normalized()
        for k in range(5):
            d = side.copy()
            d.rotate(Matrix.Rotation(math.radians(72 * k), 3, ax))
            at = c + d * r * 0.80 + ax * s * w / 2
            P.cyl(at, at + ax * s * 0.006, 0.007, STEEL, n=6)


def piston(a, b, r=0.012):
    a, b = Vector(a), Vector(b)
    m = a.lerp(b, 0.55)
    P.cyl(a, m, r * 1.55, JOINT, n=12)
    P.cyl(m, b, r * 0.85, STEEL, n=10)
    for e in (a, b):
        P.cyl(e - Vector((r * 1.5, 0, 0)), e + Vector((r * 1.5, 0, 0)), r * 1.5, JOINT, n=10)



# ---- the other legs: longer in the shin, the middle joint turned back, of a finer (and a soldier's) make -----
STRIDER_J = {  # the same hips; the knee stands forward, the hock high behind, the blade comes down and forward
    "thigh.L": (0.12, 0, 0.68), "shin.L": (0.128, -0.105, 0.500), "foot.L": (0.128, 0.110, 0.245),
    "thigh.R": (-0.12, 0, 0.68), "shin.R": (-0.128, -0.105, 0.500), "foot.R": (-0.128, 0.110, 0.245),
}
CERAMIC, BLACK, AMBER, OLIVE = "unit_ceramic", "pbr_painted_metal.dark", "emit_amber", "pbr_painted_metal.olive"
kit.MATS.update({CERAMIC: ((0.83, 0.84, 0.82), 0.22, 0.05, 1.7, None), BLACK: ((0.10, 0.115, 0.13), 0.5, 0.2, 1.7, None),
                 AMBER: ((1.0, 0.6, 0.2), 0.4, 0.0, 1.0, (1.0, 0.45, 0.08)), OLIVE: ((0.30, 0.33, 0.23), 0.55, 0.1, 1.7, None)})


def solid(verts, faces, mat, bevel=0.0):
    """A closed mesh from points, hard where it turns."""
    import bmesh
    me = bpy.data.meshes.new("s")
    me.from_pydata(verts, [], faces)
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for e in bm.edges:
        if len(e.link_faces) == 2 and e.calc_face_angle(0) > math.radians(38):
            e.smooth = False
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("s", me)
    bpy.context.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    return P._finish(ob, mat, bevel, 2)


def armour(a, b, out, widths, depths, mat=CERAMIC, thick=0.009, wrap=1.15, n=10):
    """A plate curved round the axis a-b on the side `out`: half widths and stand-off along it."""
    a, b = Vector(a), Vector(b)
    d = (b - a).normalized()
    out = Vector(out)
    out = (out - d * out.dot(d)).normalized()
    side = d.cross(out)
    rows = len(widths)
    verts = []
    for shell, shrink in enumerate((0.0, thick)):
        for i in range(rows):
            c = a.lerp(b, i / (rows - 1))
            for k in range(n + 1):
                t = (k / n * 2 - 1) * wrap
                verts.append(c + out * (math.cos(t) * depths[i] - shrink) + side * (math.sin(t) / math.sin(min(wrap, 1.5708)) * (widths[i] - shrink)))
    m, per = n + 1, rows * (n + 1)
    faces = []
    for i in range(rows - 1):
        for k in range(n):
            q = i * m + k
            faces += [(q, q + 1, q + m + 1, q + m), (per + q, per + q + m, per + q + m + 1, per + q + 1)]
        for k in (0, n):
            q = i * m + k
            faces.append((q, q + m, per + q + m, per + q))
    for i in (0, rows - 1):
        for k in range(n):
            q = i * m + k
            faces.append((q, per + q, per + q + 1, q + 1))
    solid(verts, faces, mat)


def blade(profile, x, thick, mat, bevel=0.004):
    """A side profile [(y, z)...] cut from plate, `thick` across."""
    n = len(profile)
    verts = [Vector((x + s * thick / 2, y, z)) for s in (-1, 1) for y, z in profile]
    faces = [(i, (i + 1) % n, (i + 1) % n + n, i + n) for i in range(n)] + [tuple(range(n))[::-1], tuple(range(n, 2 * n))]
    solid(verts, faces, mat, bevel)


def strider_leg(s, side):
    hip, knee, hock = Vector(STRIDER_J["thigh." + side]), Vector(STRIDER_J["shin." + side]), Vector(STRIDER_J["foot." + side])
    x = knee.x
    out = Vector((s, 0, 0))
    # ---- thigh: a turbine in its housing between hip and knee
    disc(hip, (1, 0, 0), 0.055, 0.092, BLACK, CERAMIC)
    d = (knee - hip).normalized()
    fwd = d.cross(Vector((1, 0, 0))).normalized()
    if fwd.y > 0:
        fwd = -fwd
    a, b = hip + d * 0.040, knee - d * 0.035
    P.cyl(a, b, 0.040, BLACK, n=20)
    for k in range(14):  # stator vanes
        t = 2 * math.pi * k / 14
        r = fwd * math.cos(t) + out * math.sin(t)
        P.cyl(a + d * 0.012 + r * 0.049, b - d * 0.012 + r * 0.049, 0.0048, STEEL, n=5)
    for f, r in ((0.02, 0.058), (0.20, 0.054), (0.80, 0.054), (0.98, 0.058)):
        P.ring(a.lerp(b, f), d, r - 0.004, 0.0085, BLACK, 24, 6)
    for k in (-1, 0, 1):  # the slot the light shows through
        r = fwd * math.cos(k * 0.16) + out * math.sin(k * 0.16)
        P.cyl(a.lerp(b, 0.27) + r * 0.0555, a.lerp(b, 0.73) + r * 0.0555, 0.0052, AMBER, n=8)
    for k in (-0.34, 0.34):
        r = fwd * math.cos(k) + out * math.sin(k)
        P.cyl(a.lerp(b, 0.22) + r * 0.058, a.lerp(b, 0.78) + r * 0.058, 0.0052, CERAMIC, n=8)
    armour(hip + d * 0.012, knee - d * 0.030, out, [0.040, 0.062, 0.050, 0.030], [0.062, 0.074, 0.068, 0.056], wrap=1.05)
    # the soldier's marks: a toothed rail and an olive serial plate with two bars
    top = hip.lerp(knee, 0.42) + out * 0.077
    rot = Vector((0, 0, -1)).rotation_difference(d).to_matrix()
    P.box(top, (0.006, 0.016, 0.092), BLACK, 0.001, 1, rot)
    for k in range(6):
        P.box(top + d * (-0.036 + 0.0145 * k) + out * 0.005, (0.006, 0.022, 0.007), BLACK, 0.001, 1, rot)
    mid = hip.lerp(knee, 0.45) + out * 0.0715 + fwd * 0.030
    P.box(mid, (0.004, 0.022, 0.040), OLIVE, 0.001, 1, rot)
    for k in (-1, 1):
        P.box(mid + d * k * 0.008 + out * 0.0028, (0.002, 0.016, 0.0045), CERAMIC, 0.0, 1, rot)
    piston(hip + Vector((0, 0.050, -0.005)), knee + Vector((0, 0.045, 0.012)), 0.011)
    on("thigh." + side)
    # ---- shin: a slim black member and its piston under a long greave
    disc(knee, (1, 0, 0), 0.046, 0.084, BLACK, CERAMIC)
    armour(knee + Vector((0, -0.012, 0.045)), knee + Vector((0, -0.002, -0.040)), (0, -1, 0.1), [0.022, 0.040, 0.030], [0.046, 0.060, 0.054])  # knee cap
    d = (hock - knee).normalized()
    front = Vector((0, -d.z, d.y)).normalized()  # square to the shin, up and forward
    if front.y > 0:
        front = -front
    for dx in (-0.020, 0.020):
        P.cyl(knee + Vector((dx, 0, 0)), hock + Vector((dx, 0, 0)), 0.0125, BLACK, n=12)
    piston(knee - front * 0.052 + d * 0.035, hock - front * 0.030 - d * 0.030, 0.012)
    armour(knee + d * 0.042, hock - d * 0.040, front, [0.036, 0.046, 0.040, 0.026, 0.018], [0.030, 0.045, 0.040, 0.030, 0.024], wrap=1.25)
    for f in (0.33, 0.70):
        c = knee.lerp(hock, f)
        P.box(c, (0.062, 0.030, 0.016), BLACK, 0.004, 1, Vector((0, 0, -1)).rotation_difference(d).to_matrix())
        for dx in (-0.034, 0.034):
            P.cyl(c + Vector((dx - 0.003, 0, 0)), c + Vector((dx + 0.003, 0, 0)), 0.006, STEEL, n=6)
    P.cyl(knee + d * 0.06 - front * 0.020 + out * 0.028, hock - d * 0.05 - front * 0.018 + out * 0.026, 0.0045, RUBBER, n=8)
    on("shin." + side)
    # ---- foot: the long bone to the ball, a blade ahead of it and a spur behind
    disc(hock, (1, 0, 0), 0.036, 0.074, BLACK, STEEL)
    ball = Vector((x, -0.030, 0.050))
    for dx in (-0.017, 0.017):
        P.cyl(hock + Vector((dx, 0, 0)), ball + Vector((dx, 0, 0)), 0.0115, BLACK, n=12)
    d = (ball - hock).normalized()
    front = Vector((0, -1, 0)) - d * (-d.y)
    armour(hock + d * 0.040, ball - d * 0.022, front, [0.030, 0.036, 0.024], [0.028, 0.034, 0.024], wrap=1.2)
    piston(hock + Vector((0, 0.040, -0.020)), Vector((x, 0.045, 0.045)), 0.008)
    P.cyl(ball - Vector((0.036, 0, 0)), ball + Vector((0.036, 0, 0)), 0.021, BLACK, n=16, bevel=0.004)
    blade([(-0.010, 0.068), (-0.070, 0.058), (-0.140, 0.032), (-0.190, 0.004), (-0.140, 0.008), (-0.080, 0.016), (-0.030, 0.012), (-0.004, 0.038)], x, 0.052, CERAMIC, 0.006)
    blade([(-0.182, 0.008), (-0.140, 0.012), (-0.080, 0.020), (-0.032, 0.016), (-0.032, 0.0), (-0.120, 0.0), (-0.168, 0.0)], x, 0.062, RUBBER, 0.003)
    blade([(-0.012, 0.062), (0.050, 0.046), (0.112, 0.008), (0.128, 0.0), (0.085, 0.0), (0.040, 0.020), (-0.006, 0.030)], x, 0.026, BLACK, 0.003)
    blade([(0.084, 0.0), (0.128, 0.0), (0.118, 0.010), (0.092, 0.012)], x, 0.040, RUBBER, 0.002)
    for dx in (-0.030, 0.030):
        P.cyl(ball + Vector((dx + (0.008 if dx > 0 else -0.008), -0.004, 0)), ball + Vector((dx, -0.004, 0)), 0.009, STEEL, n=6)
    on("foot." + side)


# ---- Bram's legs: short, wide and older than all else here; riveted sheet and cast iron, a cable drum on each thigh --
DRUM_DROP = 0.05  # the whole body stands this much lower on them
DRUM_J = {"thigh.L": (0.14, 0, 0.63), "shin.L": (0.145, 0, 0.35), "foot.L": (0.15, 0, 0.10),
          "thigh.R": (-0.14, 0, 0.63), "shin.R": (-0.145, 0, 0.35), "foot.R": (-0.15, 0, 0.10)}
B_PAINT, B_RUST, B_IRON, B_CABLE, B_PATCH = "bram_paint", "bram_rust", "bram_iron", "bram_cable", "bram_patch_a"
kit.MATS.update({B_PAINT: ((0.09, 0.115, 0.12), 0.6, 0.2, 1.3, None), B_RUST: ((0.30, 0.13, 0.06), 0.8, 0.3, 1.1, None),
                 B_IRON: ((0.20, 0.20, 0.21), 0.5, 1.0, 0.9, None), B_CABLE: ((0.27, 0.26, 0.25), 0.5, 0.9, 0.35, None),
                 B_PATCH: ((0.24, 0.10, 0.06), 0.85, 0.0, 1.0, None)})


def rivets(points, axis, r=0.0062, mat=B_IRON):
    ax = Vector(axis).normalized()
    for p in points:
        P.cyl(Vector(p), Vector(p) + ax * 0.0055, r, mat, r2=r * 0.55, n=5)


def wound(c, s, half, r, turns, n=20):
    """Steel rope wound on an axle that lies along X: one lathed surface, rope beside rope round the rim
    and coil on coil on the face one sees."""
    w = 2 * half / turns
    prof = [(-half, 0.036)]
    for i in range(turns):
        lift = 0.0 if i in (0, turns - 1) else 0.006  # a second layer part of the way
        for e, h in ((0.04, 0.0), (0.2, 0.75), (0.5, 1.0), (0.8, 0.75), (0.96, 0.0)):
            prof.append((-half + (i + e) * w, r - 0.011 + 0.011 * h + lift))
    coils = 4
    for i in range(coils * 3, -1, -1):
        prof.append((half + (0.010 if i % 3 else 0.0), 0.040 + (r - 0.052) * i / (coils * 3)))
    verts = [c + Vector((s * x, q * math.cos(2 * math.pi * k / n), q * math.sin(2 * math.pi * k / n)))
             for x, q in prof for k in range(n)]
    faces = [(i * n + k, i * n + (k + 1) % n, (i + 1) * n + (k + 1) % n, (i + 1) * n + k)
             for i in range(len(prof) - 1) for k in range(n)]
    solid(verts, faces, B_CABLE)


def rod(points, r, mat, n=8):  # a bent bar through points, with round knuckles
    for a, b in zip(points, points[1:]):
        P.cyl(Vector(a), Vector(b), r, mat, n=n)
    for p in points[1:-1]:
        P.ring(Vector(p), (1, 0, 0), r * 0.45, r * 0.62, mat, 10, 6)


def drum_leg(s, side, toes):
    hip, knee, ankle = (Vector(DRUM_J[n + side]) for n in ("thigh.", "shin.", "foot."))
    out, fore = Vector((s, 0, 0)), Vector((0, -1, 0))
    # ---- thigh: a riveted sheet box on a cast hip, the drum outside it
    disc(hip, (1, 0, 0), 0.066, 0.100, B_IRON)
    x = s * 0.132
    P.box((x, 0.0, 0.490), (0.106, 0.138, 0.215), B_PAINT, 0.012, 1)
    for z in (0.402, 0.578):  # straps round the sheet, riveted
        P.box((x, 0.0, z), (0.114, 0.146, 0.024), B_RUST, 0.003, 1)
        rivets([(x + d, -0.073, z) for d in (-0.036, 0.0, 0.036)], fore)
        rivets([(x + d, 0.073, z) for d in (-0.036, 0.0, 0.036)], -fore)
        rivets([(x - s * 0.057, d, z) for d in (-0.040, 0.040)], -out)
    rivets([(x + d, -0.069, z) for d in (-0.040, 0.040) for z in (0.440, 0.490, 0.540)], fore)
    P.box((x + s * 0.004, -0.071, 0.488), (0.046, 0.005, 0.072), B_PATCH, 0.001, 1)  # a later patch
    rivets([(x + s * 0.004 + d, -0.0735, z) for d in (-0.015, 0.015) for z in (0.464, 0.512)], fore, 0.004)
    c = Vector((s * 0.234, 0.0, 0.468))  # the drum: two spoked flanges, the rope between them
    P.cyl(c - out * 0.050, c + out * 0.046, 0.040, B_IRON, n=18, bevel=0.004)
    wound(c, s, 0.032, 0.137, 4)
    for k in (-1, 1):
        f = c + out * (k * 0.040)
        P.ring(f, out, 0.151, 0.0095, B_IRON if k < 0 else B_RUST, 28, 6)
        for i in range(3):  # three flat straps hold each flange: the rope shows between them
            a = 2 * math.pi * i / 3 + (0.5 if k > 0 else 0.0)
            d = Vector((0, math.cos(a), math.sin(a)))
            rot = Vector((0, 1, 0)).rotation_difference(d).to_matrix()
            at = f + out * (k * 0.006)
            P.box(at + d * 0.094, (0.007, 0.122, 0.030), B_PAINT, 0.002, 1, rot)
            rivets([at + d * q for q in (0.070, 0.147)], out * k)
        P.cyl(f - out * 0.004, f + out * (0.012 if k > 0 else 0.006), 0.050, B_RUST, n=20, bevel=0.003)
    cap = c + out * 0.045
    P.cyl(cap, cap + out * 0.012, 0.022, STEEL, n=6, bevel=0.002)
    rivets([cap + Vector((0, math.cos(a) * 0.034, math.sin(a) * 0.034)) for a in [i * math.pi / 2.5 for i in range(5)]], out)
    P.box((s * 0.196, 0.0, 0.468), (0.026, 0.060, 0.150), B_IRON, 0.004, 1)  # the bracket the axle sits in
    if s < 0:  # the hook, folded flat against the drum, its rope leading onto it
        hx = s * 0.296
        P.ring((hx, -0.050, 0.474), out, 0.019, 0.008, B_IRON, 16, 6)
        rod([(hx, -0.050, 0.454), (hx, -0.050, 0.372), (hx, -0.036, 0.336), (hx, -0.004, 0.314), (hx, 0.038, 0.312),
             (hx, 0.072, 0.330), (hx, 0.088, 0.366), (hx, 0.084, 0.402)], 0.0145, STEEL)
        P.cyl((hx, 0.084, 0.402), (hx, 0.082, 0.434), 0.0145, STEEL, r2=0.002, n=8)
        rod([(hx, -0.050, 0.492), (s * 0.292, -0.090, 0.530), (s * 0.270, -0.102, 0.565), (s * 0.240, -0.085, 0.588)],
            0.009, B_CABLE)
        P.box((s * 0.284, -0.050, 0.410), (0.018, 0.040, 0.016), B_RUST, 0.002, 1)  # the clip that holds it
    else:  # the other rope's end, clamped
        P.box((s * 0.234, -0.060, 0.590), (0.050, 0.036, 0.026), B_IRON, 0.005, 1)
        rivets([(s * 0.234 + d, -0.079, 0.590) for d in (-0.014, 0.014)], fore)
    on("thigh." + side)
    # ---- knee and shin: a cast iron trunk that widens downward, a bent sheet guard
    disc(knee, (1, 0, 0), 0.058, 0.118, B_IRON)
    blade([(-0.050, 0.325), (-0.062, 0.215), (-0.074, 0.140), (0.070, 0.140), (0.064, 0.215), (0.046, 0.325)],
          knee.x, 0.100, B_IRON, 0.014)
    armour(knee + Vector((0, -0.006, 0.045)), knee + Vector((0, -0.004, -0.075)), fore,
           [0.040, 0.060, 0.050], [0.056, 0.074, 0.068], B_PAINT, 0.008, 1.2)
    rivets([(knee.x + d, -0.0805, z) for d in (-0.022, 0.022) for z in (0.368, 0.318)], fore)
    P.box((knee.x, -0.002, 0.160), (0.128, 0.158, 0.030), B_RUST, 0.006, 1)  # the band over the ankle
    rivets([(knee.x + d, -0.081, 0.160) for d in (-0.045, -0.015, 0.015, 0.045)], fore)
    rivets([(knee.x + s * 0.064, d, 0.160) for d in (-0.050, 0.0, 0.050)], out)
    for z in (0.200, 0.232, 0.264):  # cast ribs on the calf
        P.box((knee.x, 0.064, z), (0.070, 0.016, 0.012), B_IRON, 0.003, 1)
    piston((knee.x + s * 0.058, 0.052, 0.340), (knee.x + s * 0.060, 0.060, 0.155), 0.012)
    on("shin." + side)
    # ---- foot: wide and flat, its rubber worn down unevenly
    disc(ankle, (1, 0, 0), 0.046, 0.150, B_IRON)
    fx = ankle.x
    P.box((fx, -0.006, 0.047), (0.188, 0.176, 0.036), B_PAINT, 0.010, 1)
    P.box((fx, 0.000, 0.071), (0.120, 0.110, 0.022), B_IRON, 0.006, 1)
    for k in (-1, 1):
        P.box((fx + k * 0.084, 0.0, 0.082), (0.014, 0.070, 0.050), B_IRON, 0.004, 1)
    P.box((fx, 0.090, 0.040), (0.150, 0.030, 0.040), B_RUST, 0.008, 1)
    P.box((fx, -0.004, 0.0165), (0.204, 0.190, 0.027), RUBBER, 0.007, 1)
    for y, w in ((-0.070, 0.196), (-0.034, 0.204), (0.002, 0.150), (0.038, 0.204), (0.074, 0.180)):
        P.box((fx + s * (0.204 - w) / 2, y, 0.004), (w, 0.015, 0.008), RUBBER, 0.0)
    rivets([(fx + s * 0.0945, y, 0.048) for y in (-0.072, -0.028, 0.016, 0.060)], out)
    on("foot." + side)
    P.box((fx, -0.141, 0.046), (0.180, 0.072, 0.032), B_IRON, 0.012, 1)
    P.cyl((fx - 0.088, -0.100, 0.042), (fx + 0.088, -0.100, 0.042), 0.018, B_RUST, n=14, bevel=0.003)
    P.box((fx, -0.141, 0.0165), (0.198, 0.076, 0.027), RUBBER, 0.007, 1)
    for y, w in ((-0.158, 0.120), (-0.122, 0.190)):
        P.box((fx - s * (0.198 - w) / 2, y, 0.004), (w, 0.014, 0.008), RUBBER, 0.0)
    rivets([(fx + d, -0.146, 0.062) for d in (-0.055, 0.055)], (0, 0, 1), 0.008)
    on("toe." + side if toes else "foot." + side)


def lower_upper_body(body):
    """Shorter legs: everything above them comes down with the hips."""
    legs = {g.index for g in body.vertex_groups if g.name.split(".")[0] in ("thigh", "shin", "foot", "toe")}
    down = body.matrix_world.to_3x3().inverted() @ Vector((0, 0, -DRUM_DROP))
    for v in body.data.vertices:
        if v.groups[0].group not in legs:
            v.co += down
    for name, at in J.items():
        if name != "root" and name.split(".")[0] not in ("thigh", "shin", "foot"):
            J[name] = (at[0], at[1], at[2] - DRUM_DROP)


def build(legs="stock", body=True, toes=False):
    """An empty scene with the robot in it: one joined mesh, rigid vertex groups named after the bones.
    legs: "stock", None (no thighs, shins, feet), "strider" or "drum"; body=False leaves only the legs.
    toes: the skeleton has toe bones (the third-person body), so the drum feet bend at the ball."""
    global P
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = FPS
    P = kit.Piece("WrenBot")
    P.hair = 0  # kit_unit.glb predates the kit's anti-flicker offset
    bones.clear()
    if legs == "strider":
        J.update(STRIDER_J)
    elif legs == "drum":
        J.update(DRUM_J)

    if body:
        upper_body(scene)
    for s, side in ((1, "L"), (-1, "R")):
        if legs == "stock":
            stock_leg(s, side)
        elif legs == "strider":
            strider_leg(s, side)
        elif legs == "drum":
            drum_leg(s, side, toes)

    # ---- one mesh, rigid weights ------------------------------------------------
    ob = join()
    if legs == "drum":
        lower_upper_body(ob)
    return ob


def upper_body(scene):
    # hips: a pelvis block between two hip housings, cable loom in front
    P.box((0, 0.005, 0.715), (0.21, 0.20, 0.13), JOINT, 0.025, 2)
    P.box((0, -0.098, 0.715), (0.13, 0.02, 0.10), SHELL, 0.010, 2)
    P.box((0, 0.108, 0.72), (0.15, 0.02, 0.09), PLATE, 0.008, 2)
    P.bolts([(x, -0.108, z) for x in (-0.05, 0.05) for z in (0.68, 0.75)], 0.007, 0.005)
    P.cyl((0, 0, 0.775), (0, 0, 0.80), 0.098, STEEL, n=28, bevel=0.004)
    on("hips")
    # chest: waist sleeve, a shell in two halves with a seam, vents, plate, status light
    bellows((0, 0, 0.80), (0, 0, 0.90), 0.092, 5)
    P.box((0, 0, 0.925), (0.37, 0.25, 0.08), JOINT, 0.028, 2)
    P.box((0, 0.0, 1.055), (0.48, 0.31, 0.245), SHELL, 0.055, 4)
    P.box((0, 0, 1.055), (0.484, 0.27, 0.016), JOINT, 0.004, 1)                 # seam
    P.box((0, 0, 1.183), (0.36, 0.24, 0.03), JOINT, 0.012, 2)                   # collar
    P.box((0, -0.157, 1.085), (0.315, 0.022, 0.150), PLATE, 0.012, 2)           # chest plate
    P.box((0, -0.150, 0.975), (0.24, 0.020, 0.052), PLATE, 0.008, 2)
    P.bolts([(x, -0.168, z) for x in (-0.140, 0.140) for z in (1.026, 1.144)], 0.008, 0.005)
    P.cyl((0.092, -0.160, 1.105), (0.092, -0.176, 1.105), 0.038, JOINT, n=28, bevel=0.004)
    P.cyl((0.092, -0.172, 1.105), (0.092, -0.179, 1.105), 0.026, GLOW, n=24, bevel=0.003)
    P.box((-0.062, -0.170, 1.122), (0.125, 0.006, 0.026), TEAL, 0.002, 1)
    P.box((-0.062, -0.170, 1.086), (0.125, 0.006, 0.010), JOINT, 0.0)
    P.box((-0.062, -0.170, 1.066), (0.125, 0.006, 0.010), JOINT, 0.0)
    for i in range(5):
        P.box((-0.085 + i * 0.0425, -0.161, 0.975), (0.026, 0.006, 0.030), JOINT, 0.0)
    for s in (-1, 1):  # side vents and lifting eyes
        for i in range(5):
            P.box((s * 0.241, 0.0, 1.10 + i * 0.016), (0.008, 0.15, 0.007), JOINT, 0.0)
        P.ring((s * 0.13, 0.02, 1.196), (1, 0, 0), 0.020, 0.0055, STEEL, 14, 6)
    # back pack: cooling fins, two tanks, the dish on its arm
    P.box((0, 0.185, 1.055), (0.30, 0.10, 0.24), JOINT, 0.018, 2)
    for i in range(9):
        P.box((0, 0.243, 0.965 + i * 0.0225), (0.24, 0.030, 0.008), STEEL, 0.0)
    for s in (-1, 1):
        P.cyl((s * 0.182, 0.185, 0.955), (s * 0.182, 0.185, 1.145), 0.040, TEAL, n=18, bevel=0.012, seg=2)
        P.cyl((s * 0.182, 0.185, 1.145), (s * 0.182, 0.185, 1.172), 0.013, STEEL, n=12)
        P.ring((s * 0.182, 0.185, 1.00), (0, 0, 1), 0.041, 0.005, STEEL, 18, 5)
        P.ring((s * 0.182, 0.185, 1.10), (0, 0, 1), 0.041, 0.005, STEEL, 18, 5)
    arm0, arm1 = Vector((0.06, 0.225, 1.165)), Vector((0.06, 0.315, 1.300))
    P.cyl(arm0, arm1, 0.013, STEEL, n=12)
    P.cyl(arm0 - Vector((0.03, 0, 0)), arm0 + Vector((0.03, 0, 0)), 0.022, JOINT, n=16, bevel=0.003)
    aim = Vector((0.0, 0.55, 0.83)).normalized()  # a real dish: rings of a paraboloid
    R, rings, seg = 0.150, 5, 28
    q = aim.to_track_quat("Z", "Y").to_matrix()
    verts, faces = [], []
    for shell_i, off in ((0, 0.0), (1, -0.007)):
        for k in range(rings + 1):
            r = R * k / rings
            for m in range(seg):
                a = 2 * math.pi * m / seg
                verts.append(arm1 + q @ Vector((r * math.cos(a), r * math.sin(a), 0.030 + 1.9 * r * r + off)))
    n1 = (rings + 1) * seg
    for k in range(rings):
        for m in range(seg):
            a, b = k * seg + m, k * seg + (m + 1) % seg
            faces += [(a, b, b + seg, a + seg), (n1 + a, n1 + a + seg, n1 + b + seg, n1 + b)]
    for m in range(seg):
        a, b = rings * seg + m, rings * seg + (m + 1) % seg
        faces.append((a, b, n1 + b, n1 + a))
    me = bpy.data.meshes.new("dish")
    me.from_pydata(verts, [], faces)
    ob = bpy.data.objects.new("dish", me)
    scene.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    P._finish(ob, PLATE, 0, 1)
    for k in range(3):
        a = 2 * math.pi * k / 3 + 0.5
        P.cyl(arm1 + q @ Vector((R * 0.93 * math.cos(a), R * 0.93 * math.sin(a), 0.066)), arm1 + q @ Vector((0, 0, 0.135)), 0.0035, STEEL, n=8)
    P.cyl(arm1 + q @ Vector((0, 0, 0.120)), arm1 + q @ Vector((0, 0, 0.145)), 0.014, JOINT, n=14, bevel=0.003)
    P.ring(arm1 + q @ Vector((0, 0, 0.0715)), aim, R, 0.0045, JOINT, 40, 6)
    # neck
    bellows((0, 0, 1.195), (0, 0, 1.262), 0.060, 4)
    for s in (-1, 1):
        piston((s * 0.075, 0.03, 1.195), (s * 0.075, 0.02, 1.275), 0.008)
    on("chest")
    # head: shell with a brow, a dark glass visor, two camera eyes, ear housings
    P.box((0, 0.005, 1.372), (0.345, 0.265, 0.205), SHELL, 0.050, 4)
    P.box((0, 0.010, 1.268), (0.24, 0.20, 0.025), JOINT, 0.010, 2)
    P.box((0, -0.115, 1.372), (0.300, 0.050, 0.128), JOINT, 0.022, 2)
    P.box((0, -0.134, 1.372), (0.276, 0.020, 0.104), VISOR, 0.009, 2)
    P.box((0, -0.128, 1.449), (0.318, 0.050, 0.022), SHELL, 0.009, 2, rx(-14))   # brow
    P.box((0, -0.004, 1.476), (0.16, 0.18, 0.012), PLATE, 0.005, 2)             # crown plate
    P.bolts([(x, -0.142, 1.316) for x in (-0.115, 0.115)], 0.005, 0.004)
    for s in (-1, 1):
        e = Vector((s * 0.069, -0.142, 1.375))
        P.ring(e + Vector((0, -0.006, 0)), (0, 1, 0), 0.034, 0.0065, STEEL, 28, 8)
        P.cyl(e, e + Vector((0, -0.008, 0)), 0.031, VISOR, n=28)
        P.ring(e + Vector((0, -0.008, 0)), (0, 1, 0), 0.0205, 0.0052, GLOW, 24, 6)
        P.cyl(e + Vector((0, -0.006, 0)), e + Vector((0, -0.013, 0)), 0.0085, GLOW, n=18, bevel=0.003)
        disc((s * 0.182, 0.0, 1.372), (1, 0, 0), 0.056, 0.032, TEAL)
    for i in range(6):  # grille at the back of the head
        P.box((0, 0.139, 1.335 + i * 0.014), (0.16, 0.006, 0.006), JOINT, 0.0)
    on("head")
    # antenna: a sprung whip
    P.cyl((0.10, 0.02, 1.462), (0.10, 0.02, 1.486), 0.017, JOINT, n=16, bevel=0.003)
    for i in range(4):
        P.ring((0.10, 0.02, 1.492 + i * 0.008), (0, 0, 1), 0.0085, 0.0028, STEEL, 12, 5)
    P.cyl((0.10, 0.02, 1.488), (0.10, 0.02, 1.632), 0.0038, STEEL, n=8)
    P.cyl((0.10, 0.02, 1.626), (0.10, 0.02, 1.650), 0.0125, GLOW, n=16, bevel=0.005, seg=3)
    on("antenna")
    for s, side in ((1, "L"), (-1, "R")):
        # upper arm: shoulder housing, a layered pad, bone and strut
        disc((s * 0.302, 0, 1.14), (1, 0, 0), 0.070, 0.085, JOINT)
        P.box((s * 0.322, 0, 1.196), (0.150, 0.185, 0.062), SHELL, 0.024, 2)
        P.box((s * 0.372, 0, 1.145), (0.022, 0.165, 0.110), SHELL, 0.009, 2)
        P.box((s * 0.3855, 0, 1.128), (0.006, 0.120, 0.034), HAZ, 0.0)
        P.cyl((s * 0.314, 0, 1.085), (s * 0.327, 0, 0.905), 0.034, PLATE, n=20, bevel=0.004)
        P.ring((s * 0.316, 0, 1.055), (s * 0.07, 0, -1), 0.036, 0.006, JOINT, 18, 6)
        P.ring((s * 0.325, 0, 0.935), (s * 0.07, 0, -1), 0.036, 0.006, JOINT, 18, 6)
        piston((s * 0.316, 0.052, 1.095), (s * 0.327, 0.046, 0.895), 0.010)
        on("upper_arm." + side)
        # forearm: elbow, a sleeve that widens to the cuff, cable, hand with fingers
        disc((s * 0.33, 0, 0.86), (1, 0, 0), 0.050, 0.075, JOINT)
        P.cyl((s * 0.331, 0, 0.825), (s * 0.336, 0, 0.665), 0.047, SHELL, r2=0.064, n=24, bevel=0.007, seg=2)
        P.cyl((s * 0.336, 0, 0.668), (s * 0.336, 0, 0.640), 0.067, JOINT, n=24, bevel=0.005, seg=1)
        P.box((s * 0.384, 0, 0.735), (0.014, 0.060, 0.105), PLATE, 0.006, 2, Matrix.Rotation(math.radians(s * -6), 3, "Y"))
        P.box((s * 0.336, -0.058, 0.735), (0.034, 0.012, 0.085), TEAL, 0.005, 2, rx(-6))
        P.cyl((s * 0.322, 0.050, 0.835), (s * 0.330, 0.066, 0.670), 0.007, RUBBER, n=10)
        P.cyl((s * 0.336, 0, 0.645), (s * 0.336, 0, 0.605), 0.036, STEEL, n=20, bevel=0.003)
        P.box((s * 0.336, 0, 0.572), (0.052, 0.092, 0.074), JOINT, 0.014, 2)
        P.box((s * 0.366, 0, 0.576), (0.010, 0.070, 0.052), PLATE, 0.004, 2)
        for i in range(3):
            y = -0.031 + i * 0.031
            P.cyl((s * 0.322, y, 0.540), (s * 0.350, y, 0.540), 0.012, STEEL, n=12)
            P.box((s * 0.335, y, 0.512), (0.022, 0.020, 0.052), JOINT, 0.005, 1)
            P.cyl((s * 0.322, y, 0.484), (s * 0.348, y, 0.484), 0.010, STEEL, n=12)
            P.box((s * 0.328, y, 0.462), (0.018, 0.017, 0.040), RUBBER, 0.005, 1, Matrix.Rotation(math.radians(s * 14), 3, "Y"))
        P.box((s * 0.322, -0.058, 0.560), (0.022, 0.026, 0.050), JOINT, 0.006, 1, rx(-24))
        P.box((s * 0.318, -0.070, 0.525), (0.019, 0.019, 0.040), RUBBER, 0.005, 1, rx(6))
        on("forearm." + side)


def stock_leg(s, side):
    # leg: hip and knee housings, plates over the bone, pistons, a treaded foot
    x = s * 0.12
    disc((x, 0, 0.68), (1, 0, 0), 0.062, 0.095, JOINT)
    P.cyl((x, 0, 0.635), (x, 0, 0.42), 0.032, STEEL, n=20)
    P.box((x, -0.028, 0.535), (0.105, 0.052, 0.165), PLATE, 0.018, 2)
    P.box((x + s * 0.050, 0.008, 0.540), (0.018, 0.085, 0.130), SHELL, 0.007, 2)
    P.box((x, -0.056, 0.535), (0.055, 0.006, 0.085), JOINT, 0.002, 1)
    piston((x, 0.048, 0.640), (x, 0.044, 0.415), 0.012)
    on("thigh." + side)
    disc((x, 0, 0.38), (1, 0, 0), 0.054, 0.090, JOINT)
    P.box((x, -0.056, 0.385), (0.072, 0.020, 0.072), PLATE, 0.009, 2)
    P.cyl((x, 0, 0.335), (x, 0, 0.150), 0.050, SHELL, r2=0.070, n=24, bevel=0.008, seg=2)
    P.box((x, -0.062, 0.240), (0.060, 0.016, 0.125), PLATE, 0.007, 2, rx(-6))
    P.ring((x, 0, 0.150), (0, 0, 1), 0.066, 0.008, JOINT, 24, 6)
    for i in range(4):
        P.box((x, 0.064, 0.205 + i * 0.022), (0.058, 0.010, 0.009), JOINT, 0.0, 1, rx(6))
    P.cyl((x, 0, 0.155), (x, 0, 0.085), 0.030, STEEL, n=18)
    on("shin." + side)
    disc((x, 0, 0.082), (1, 0, 0), 0.036, 0.085, JOINT)
    P.box((x, -0.045, 0.048), (0.135, 0.235, 0.046), SHELL, 0.018, 2)
    P.box((x, -0.150, 0.040), (0.128, 0.060, 0.036), PLATE, 0.012, 2)
    P.box((x, 0.062, 0.050), (0.095, 0.050, 0.055), JOINT, 0.012, 2)
    P.box((x, -0.045, 0.014), (0.146, 0.262, 0.028), RUBBER, 0.007, 2)
    for i in range(7):
        P.box((x, -0.150 + i * 0.036, 0.004), (0.148, 0.014, 0.008), RUBBER, 0.0)
    on("foot." + side)


def join():
    dg = bpy.context.evaluated_depsgraph_get()
    for obj, bone in zip(P.parts, bones, strict=True):
        me = bpy.data.meshes.new_from_object(obj.evaluated_get(dg))  # bakes the bevels, keeps their normals
        obj.modifiers.clear()
        obj.data = me
        vg = obj.vertex_groups.new(name=bone)
        vg.add(range(len(me.vertices)), 1.0, "REPLACE")
    bpy.ops.object.select_all(action="DESELECT")
    for obj in P.parts:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = P.parts[0]
    bpy.ops.object.join()
    body = bpy.context.active_object
    body.name = body.data.name = "WrenBot"
    kit.box_uv(body.data)
    return body


def export(body, out, preview=None):
    """The skeleton, the three clips and the GLB."""
    scene = bpy.context.scene
    body.data.calc_loop_triangles()
    print("UNIT triangles:", len(body.data.loop_triangles))

    # ---- armature: every bone points up, so pose axes are X = right, Y = up,
    # Z = toward the viewer (-Y world); easy to reason about --------------------
    arm_data = bpy.data.armatures.new("WrenRig")
    rig = bpy.data.objects.new("WrenRig", arm_data)
    scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    for name, head in J.items():
        eb = arm_data.edit_bones.new(name)
        eb.head = head
        eb.tail = (head[0], head[1], head[2] + 0.1)
        eb.roll = 0.0
    for name, parent in PARENT.items():
        arm_data.edit_bones[name].parent = arm_data.edit_bones[parent]
    bpy.ops.object.mode_set(mode="OBJECT")
    body.parent = rig
    body.modifiers.new("Armature", "ARMATURE").object = rig

    for pb in rig.pose.bones:
        pb.rotation_mode = "XYZ"
    D = math.radians


    def clip(name, frames, keys):
        """keys: {bone: [(frame, (rx, ry, rz) degrees, optional (lx, ly, lz))]}"""
        rig.animation_data_create()
        ad = rig.animation_data
        ad.action = None
        for pb in rig.pose.bones:
            pb.rotation_euler = (0, 0, 0)
            pb.location = (0, 0, 0)
        for pb in rig.pose.bones:  # every bone keyed at both ends: clips fully override
            ks = keys.get(pb.name, [(0, (0, 0, 0))])
            if ks[-1][0] != frames:
                ks = ks + [(frames, ks[0][1]) + tuple(ks[0][2:])]
            for k in ks:
                pb.rotation_euler = tuple(D(a) for a in k[1])
                pb.keyframe_insert("rotation_euler", frame=k[0] + 1)
                if pb.name == "hips":
                    pb.location = k[2] if len(k) > 2 else (0, 0, 0)
                    pb.keyframe_insert("location", frame=k[0] + 1)
        act = ad.action
        act.name = name
        track = ad.nla_tracks.new()
        track.name = name
        track.strips.new(name, 1, act)
        track.mute = True
        ad.action = None
        return act


    # pose axes: +X pitch = lean/swing BACK, -X = forward; +Z = left arm out to the side
    clip("Idle", 72, {
        "hips": [(0, (0, 0, 0), (0, 0, 0)), (36, (0, 0, 0), (0, -0.012, 0)), (72, (0, 0, 0), (0, 0, 0))],
        "chest": [(0, (0, 0, 0)), (36, (1.5, 0, 0)), (72, (0, 0, 0))],
        "head": [(0, (0, -6, 0)), (36, (-2, 6, 0)), (72, (0, -6, 0))],
        "antenna": [(0, (0, 0, -6)), (18, (0, 0, 6)), (36, (0, 0, -6)), (54, (0, 0, 6)), (72, (0, 0, -6))],
        "upper_arm.L": [(0, (0, 0, 4)), (36, (-3, 0, 6)), (72, (0, 0, 4))],
        "upper_arm.R": [(0, (0, 0, -4)), (36, (-3, 0, -6)), (72, (0, 0, -4))],
        "forearm.L": [(0, (-8, 0, 0)), (36, (-12, 0, 0)), (72, (-8, 0, 0))],
        "forearm.R": [(0, (-8, 0, 0)), (36, (-12, 0, 0)), (72, (-8, 0, 0))],
    })
    clip("Interact", 42, {  # a short "listen, here" gesture with the right hand
        "chest": [(0, (0, 0, 0)), (10, (-4, 8, 0)), (30, (-4, 8, 0)), (42, (0, 0, 0))],
        "head": [(0, (0, -6, 0)), (8, (-10, 0, 0)), (14, (4, 0, 0)), (20, (-8, 0, 0)), (30, (0, 0, 0)), (42, (0, -6, 0))],
        "upper_arm.R": [(0, (0, 0, -4)), (10, (-55, 0, -12)), (30, (-50, 0, -12)), (42, (0, 0, -4))],
        "forearm.R": [(0, (-8, 0, 0)), (10, (-70, 0, 0)), (16, (-50, 0, 0)), (22, (-70, 0, 0)), (30, (-55, 0, 0)), (42, (-8, 0, 0))],
        "upper_arm.L": [(0, (0, 0, 4)), (42, (0, 0, 4))],
        "forearm.L": [(0, (-8, 0, 0)), (42, (-8, 0, 0))],
        "antenna": [(0, (0, 0, -6)), (10, (0, 0, 10)), (20, (0, 0, -10)), (30, (0, 0, 8)), (42, (0, 0, -6))],
    })
    clip("Cheer", 54, {  # both arms up, two hops
        "hips": [(0, (0, 0, 0), (0, 0, 0)), (6, (0, 0, 0), (0, -0.06, 0)), (14, (0, 0, 0), (0, 0.14, 0)),
                 (22, (0, 0, 0), (0, -0.05, 0)), (30, (0, 0, 0), (0, 0.12, 0)), (40, (0, 0, 0), (0, -0.03, 0)),
                 (54, (0, 0, 0), (0, 0, 0))],
        "chest": [(0, (0, 0, 0)), (14, (6, 0, 0)), (40, (4, 0, 0)), (54, (0, 0, 0))],
        "head": [(0, (0, -6, 0)), (14, (12, 0, 0)), (40, (10, 0, 0)), (54, (0, -6, 0))],
        "upper_arm.L": [(0, (0, 0, 4)), (12, (-10, 0, 150)), (22, (-10, 0, 135)), (30, (-10, 0, 152)), (40, (-10, 0, 140)), (54, (0, 0, 4))],
        "upper_arm.R": [(0, (0, 0, -4)), (12, (-10, 0, -150)), (22, (-10, 0, -135)), (30, (-10, 0, -152)), (40, (-10, 0, -140)), (54, (0, 0, -4))],
        "forearm.L": [(0, (-8, 0, 0)), (12, (0, 0, 20)), (40, (0, 0, 20)), (54, (-8, 0, 0))],
        "forearm.R": [(0, (-8, 0, 0)), (12, (0, 0, -20)), (40, (0, 0, -20)), (54, (-8, 0, 0))],
        "thigh.L": [(0, (0, 0, 0)), (6, (-18, 0, 0)), (14, (0, 0, 0)), (22, (-14, 0, 0)), (30, (0, 0, 0)), (54, (0, 0, 0))],
        "thigh.R": [(0, (0, 0, 0)), (6, (-18, 0, 0)), (14, (0, 0, 0)), (22, (-14, 0, 0)), (30, (0, 0, 0)), (54, (0, 0, 0))],
        "shin.L": [(0, (0, 0, 0)), (6, (30, 0, 0)), (14, (0, 0, 0)), (22, (24, 0, 0)), (30, (0, 0, 0)), (54, (0, 0, 0))],
        "shin.R": [(0, (0, 0, 0)), (6, (30, 0, 0)), (14, (0, 0, 0)), (22, (24, 0, 0)), (30, (0, 0, 0)), (54, (0, 0, 0))],
        "antenna": [(0, (0, 0, -6)), (14, (0, 0, 14)), (22, (0, 0, -14)), (30, (0, 0, 14)), (40, (0, 0, -10)), (54, (0, 0, -6))],
    })

    if preview:  # stills for a human look; not needed for the export
        out_dir = os.path.abspath(preview)
        cam_data = bpy.data.cameras.new("cam")
        cam = bpy.data.objects.new("cam", cam_data)
        scene.collection.objects.link(cam)
        cam.location = (1.9, -3.0, 1.25)
        cam.rotation_euler = (Vector((0, 0, 0.82)) - cam.location).to_track_quat("-Z", "Y").to_euler()
        scene.camera = cam
        scene.render.engine = "BLENDER_WORKBENCH"
        scene.display.shading.light = "STUDIO"
        scene.display.shading.color_type = "MATERIAL"
        scene.display.shading.show_cavity = True
        for m in body.data.materials:
            m.diffuse_color = (*kit.MATS[m.name][0], 1.0)
        scene.render.resolution_x, scene.render.resolution_y = 840, 1040
        acts = {a.name: a for a in bpy.data.actions}
        for name, frame in (("Idle", 1), ("Interact", 11), ("Cheer", 13), ("Cheer", 7)):
            rig.animation_data.action = acts[name]
            scene.frame_set(frame)
            scene.render.filepath = os.path.join(out_dir, "unit_%s_%d.png" % (name, frame))
            bpy.ops.render.render(write_still=True)
        rig.animation_data.action = None
        bpy.data.objects.remove(cam)

    for pb in rig.pose.bones:
        pb.rotation_euler = (0, 0, 0)
        pb.location = (0, 0, 0)
    scene.frame_set(1)
    bpy.ops.export_scene.gltf(
        filepath=os.path.normpath(out), export_format="GLB", export_yup=True, export_apply=False,
        export_skins=True, export_animations=True, export_animation_mode="NLA_TRACKS",
        export_force_sampling=True, export_frame_range=False, export_cameras=False, export_lights=False,
        export_materials="EXPORT", export_normals=True, export_texcoords=True)
    print("UNIT written:", os.path.normpath(out), os.path.getsize(out), "bytes")


def strider(out_dir, preview=None):
    export(build("strider"), os.path.join(out_dir, "unit_strider.glb"), preview)
    ob = build("strider", body=False)
    ob.name = ob.data.name = "StriderLegs"
    ob.vertex_groups.clear()
    ob.data.calc_loop_triangles()
    path = os.path.join(out_dir, "strider_legs.glb")
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.ops.export_scene.gltf(filepath=os.path.normpath(path), export_format="GLB", use_selection=True, export_yup=True,
                              export_apply=False, export_animations=False, export_tangents=False)
    print("LEGS triangles:", len(ob.data.loop_triangles), "bytes", os.path.getsize(path))


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if "--strider" in args:
        strider(os.path.dirname(OUT), args[args.index("--preview") + 1] if "--preview" in args else None)
        sys.exit(0)
    if "--drum" in args:
        export(build("drum"), os.path.join(os.path.dirname(OUT), "unit_drum.glb"),
               args[args.index("--preview") + 1] if "--preview" in args else None)
        sys.exit(0)
    export(build(), os.path.abspath(args[args.index("--out") + 1]) if "--out" in args else OUT,
           args[args.index("--preview") + 1] if "--preview" in args else None)
