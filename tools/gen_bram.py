"""tools/gen_bram.py: builds assets/models/bram_bot.glb, the ferryman of the cable line.

An ORIGINAL machine (no third-party geometry): an old freight unit, 2.6 m and hunched, two cable
drums between the ribs, a lashed and patched tarpaulin over the shoulders, one round lamp behind a
wire cage for a face, arms that reach the floor and end in three-fingered cable grips. The hard parts
follow one bone each, the tarpaulin is weighted. Clips: Idle, Talk (loops), Look, Pull, Wave.
Built like tools/gen_wren.py, with the kit's helpers; materials [model:bram_*] in materials.ini.

    blender -b --factory-startup -t 4 -P tools/gen_bram.py [-- --preview out_dir] [--out file.glb]
Authored facing -Y (glTF +Z), origin between the feet. Our own work, CC0.
"""
import math
import os
import random
import sys

import bpy
from mathutils import Matrix, Vector, noise

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "blender"))
import build_kit as kit  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "models", "bram_bot.glb")
FPS = 30
args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
if "--out" in args:
    OUT = os.path.abspath(args[args.index("--out") + 1])
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.fps = FPS
random.seed(7)

kit.MATS.update({  # colour, roughness, metallic, metres per texture repeat, emission
    "bram_paint": ((0.09, 0.115, 0.12), 0.6, 0.2, 1.3, None),     # worn dark paint
    "bram_rust": ((0.30, 0.13, 0.06), 0.8, 0.3, 1.1, None),
    "bram_iron": ((0.20, 0.20, 0.21), 0.5, 1.0, 0.9, None),       # bare, oily
    "bram_cable": ((0.27, 0.26, 0.25), 0.5, 0.9, 0.35, None),     # wound steel rope
    "bram_cloth": ((0.17, 0.155, 0.11), 0.8, 0.0, 1.0, None),     # oilcloth
    "bram_patch_a": ((0.24, 0.10, 0.06), 0.85, 0.0, 1.0, None),
    "bram_patch_b": ((0.16, 0.20, 0.21), 0.85, 0.0, 1.0, None),
    "bram_rope": ((0.40, 0.31, 0.19), 0.9, 0.0, 0.3, None),
    "bram_lamp": ((1.0, 0.95, 0.80), 0.4, 0.0, 1.0, (1.0, 0.86, 0.60)),
    "bram_lens": ((0.05, 0.05, 0.045), 0.2, 0.0, 1.0, None),
})
PAINT, RUST, IRON, CABLE = "bram_paint", "bram_rust", "bram_iron", "bram_cable"
CLOTH, PATCH_A, PATCH_B, ROPE, LAMP, LENS = "bram_cloth", "bram_patch_a", "bram_patch_b", "bram_rope", "bram_lamp", "bram_lens"
P = kit.Piece("BramBot")
bones = []  # the bone each of P.parts follows; None: weighted already


def on(bone):
    bones.extend([bone] * (len(P.parts) - len(bones)))


def V(*a):
    return Vector(a)


def rx(deg):
    return Matrix.Rotation(math.radians(deg), 3, "X")


def ry(deg):
    return Matrix.Rotation(math.radians(deg), 3, "Y")


def rz(deg):
    return Matrix.Rotation(math.radians(deg), 3, "Z")


def mesh(verts, faces, mat, uvs=None):
    me = bpy.data.meshes.new("m")
    me.from_pydata([tuple(v) for v in verts], [], faces)
    if uvs:
        for k, name in enumerate(("cu", "cv")):
            at = me.attributes.new(name, "FLOAT", "POINT")
            for i, q in enumerate(uvs):
                at.data[i].value = q[k]
    ob = bpy.data.objects.new("m", me)
    scene.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    ob.data.materials.append(kit.material(mat))
    for p in me.polygons:
        p.use_smooth = True
    P.parts.append(ob)
    return ob


def bolts(pts, r, h, mat):  # hex heads on a -Y facing surface
    for x, y, z in pts:
        P.cyl((x, y, z), (x, y - h, z), r, mat, n=6)


def tube(pts, r, mat, n=8, uvs=False):
    """A round line through points; its ends are closed."""
    pts = [Vector(p) for p in pts]
    verts, faces, uv = [], [], []
    u = None
    walked = 0.0
    for i, p in enumerate(pts):
        d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        u = (d.orthogonal() if u is None else (u - d * u.dot(d))).normalized()
        w = d.cross(u)
        walked += (p - pts[i - 1]).length if i else 0
        for k in range(n):
            a = 2 * math.pi * k / n
            verts.append(p + (u * math.cos(a) + w * math.sin(a)) * r)
            uv.append((k / n * 0.25, walked))
        if i:
            for k in range(n):
                a, b = (i - 1) * n + k, (i - 1) * n + (k + 1) % n
                faces.append((a, b, b + n, a + n))
    faces += [tuple(range(n))[::-1], tuple(range(len(verts) - n, len(verts)))]
    return mesh(verts, faces, mat, uv if uvs else None)


def arc(c, r, a0, a1, n, plane="YZ"):  # angles from straight down, forward positive
    out = []
    for i in range(n + 1):
        a = math.radians(a0 + (a1 - a0) * i / n)
        s, k = math.sin(a) * r, -math.cos(a) * r
        out.append(Vector(c) + (V(0, -s, k) if plane == "YZ" else V(s, 0, k)))
    return out


def drum(c, half, r, flange):  # a cable drum across the body, wound full, with spoked flanges
    c = Vector(c)
    turns = int(2 * half / 0.050)
    w = 2 * half / turns
    prof = []                                      # one lathed surface: rope beside rope, a second layer part of the way
    for i in range(turns):
        lift = 0.040 if 1 < i < turns - 3 else 0.0
        for e, h in ((0.0, 0.0), (0.18, 0.62), (0.5, 1.0), (0.82, 0.62)):
            prof.append((-half + (i + e) * w, r * 0.86 + lift + 0.026 * h))
    prof.append((half, r * 0.86))
    n = 18
    verts = [c + V(x, h * math.cos(2 * math.pi * k / n), h * math.sin(2 * math.pi * k / n)) for x, h in prof for k in range(n)]
    faces = [(i * n + k, i * n + (k + 1) % n, (i + 1) * n + (k + 1) % n, (i + 1) * n + k) for i in range(len(prof) - 1) for k in range(n)]
    mesh(verts, faces, CABLE)
    for s in (-1, 1):
        P.ring(c + V(s * (half + 0.012), 0, 0), (1, 0, 0), flange, 0.020, IRON, 22, 5)
        P.cyl(c + V(s * (half - 0.004), 0, 0), c + V(s * (half + 0.006), 0, 0), flange - 0.01, RUST, n=26)
        P.cyl(c + V(s * half, 0, 0), c + V(s * (half + 0.045), 0, 0), 0.075, IRON, n=14, bevel=0.008, seg=1)
        for k in range(6):
            d = V(0, math.cos(k * math.pi / 3), math.sin(k * math.pi / 3))
            P.cyl(c + V(s * (half + 0.014), 0, 0) + d * 0.06, c + V(s * (half + 0.014), 0, 0) + d * flange, 0.014, IRON, n=6)


def hook(top, size, chain):  # a crane hook on a short chain, hanging from `top`
    top = Vector(top)
    for i in range(chain):
        P.ring(top - V(0, 0, 0.030 * (i + 0.5)), (1, 0, 0) if i % 2 else (0, 1, 0), 0.015, 0.0045, IRON, 7, 4)
    b = top - V(0, 0, 0.030 * chain)
    P.cyl(b, b - V(0, 0, size * 0.30), size * 0.13, RUST, r2=size * 0.17, n=12, bevel=0.003, seg=1)
    c = b - V(0, 0, size * 0.80)
    pts = [b - V(0, 0, size * 0.28)] + [c + V(0, -math.sin(a) * size * 0.40, math.cos(a) * size * 0.40)
                                        for a in [math.radians(d) for d in range(10, 251, 24)]]
    tube(pts, size * 0.085, RUST, 8)


def disc(c, axis, r, w, mat, cap=IRON, bolts=5):  # a joint housing with bolted caps
    c, ax = Vector(c), Vector(axis).normalized()
    P.cyl(c - ax * w / 2, c + ax * w / 2, r, mat, n=18, bevel=0.008, seg=1)
    for s in (-1, 1):
        P.cyl(c + ax * s * w / 2, c + ax * s * (w / 2 + 0.012), r * 0.60, cap, n=16, bevel=0.004, seg=1)
        side = ax.orthogonal().normalized()
        for k in range(bolts):
            at = c + (Matrix.Rotation(2 * math.pi * k / bolts, 3, ax) @ side) * r * 0.80 + ax * s * w / 2
            P.cyl(at, at + ax * s * 0.010, 0.011, IRON, n=5)


def piston(a, b, r):
    a, b = Vector(a), Vector(b)
    m = a.lerp(b, 0.55)
    P.cyl(a, m, r * 1.6, PAINT, n=12)
    P.cyl(m, b, r * 0.8, "pbr_metal", n=10)
    P.cyl(m - (b - a).normalized() * 0.02, m + (b - a).normalized() * 0.01, r * 1.85, IRON, n=12)
    for e in (a, b):
        P.cyl(e - V(r * 1.9, 0, 0), e + V(r * 1.9, 0, 0), r * 1.5, IRON, n=10)


# ---- joints (Blender Z up, facing -Y) ------------------------------------------------------
SH = V(0.84, -0.10, 1.90)                         # shoulder; the elbow and the grip hang under it
L1, L2, L3 = 0.80, 0.76, 0.17                     # upper arm, forearm, wrist to the palm of the grip
J = {
    "root": (0, 0, 0), "hips": (0, 0.05, 0.86), "chest": (0, 0.06, 1.02), "neck": (0, -0.36, 1.98), "head": (0, -0.60, 2.16),
    "drum": (0, 0.02, 1.36), "cloak.B": (0, 0.42, 1.75), "cloak.F": (0, -0.30, 1.75),
    "hook.L": (0.50, -0.34, 1.16), "hook.R": (-0.44, -0.38, 1.12), "hook.B": (0.12, 0.62, 1.20),
}
PARENT = {"hips": "root", "chest": "hips", "neck": "chest", "head": "neck", "drum": "chest", "cloak.B": "chest", "cloak.F": "chest",
          "hook.L": "chest", "hook.R": "chest", "hook.B": "chest"}
for s, d in ((1, "L"), (-1, "R")):
    J["leg." + d] = (s * 0.30, 0.05, 0.84)
    PARENT["leg." + d] = "hips"
    J["upper_arm." + d] = (s * SH.x, SH.y, SH.z)
    J["forearm." + d] = (s * SH.x, SH.y, SH.z - L1)
    J["hand." + d] = (s * SH.x, SH.y, SH.z - L1 - L2)
    PARENT["upper_arm." + d], PARENT["forearm." + d], PARENT["hand." + d] = "chest", "upper_arm." + d, "forearm." + d
    for k in range(3):
        J["finger%d.%s" % (k, d)] = (0, 0, 0)     # filled in below
        PARENT["finger%d.%s" % (k, d)] = "hand." + d

# ---- the frame ----------------------------------------------------------------------------
P.box((0, 0.05, 0.86), (0.66, 0.40, 0.20), PAINT, 0.03, 2)
P.box((0, -0.165, 0.86), (0.40, 0.04, 0.13), RUST, 0.012, 2)
bolts([(x, -0.186, z) for x in (-0.16, 0.16) for z in (0.82, 0.90)], 0.013, 0.010, IRON)
P.cyl((0, 0.05, 0.95), (0, 0.05, 1.03), 0.21, IRON, n=26, bevel=0.01, seg=1)
on("hips")
P.cyl((0, 0.06, 1.03), (0, 0.06, 1.08), 0.27, PAINT, n=26, bevel=0.012, seg=1)
for s in (-1, 1):                                  # ribs: a cage of flat bars round the drum, a yoke over them
    x = s * 0.50
    P.box((x, 0.04, 1.36), (0.055, 0.66, 0.10), PAINT, 0.012, 1)
    P.box((x, -0.28, 1.45), (0.050, 0.055, 0.86), PAINT, 0.012, 1)
    P.box((x, 0.34, 1.50), (0.050, 0.055, 0.98), PAINT, 0.012, 1)
    P.box((x * 0.82, 0.04, 1.06), (0.30, 0.52, 0.055), RUST, 0.012, 1)
    disc((x, 0.02, 1.36), (1, 0, 0), 0.115, 0.10, RUST)
    P.box((s * 0.33, -0.10, 1.90), (0.86, 0.17, 0.17), PAINT, 0.030, 2)
    P.box((s * 0.30, 0.20, 1.93), (0.52, 0.10, 0.10), RUST, 0.015, 1)
    bolts([(s * (0.18 + 0.13 * k), -0.187, 1.90) for k in range(4)], 0.013, 0.010, IRON)
    P.cyl((s * 0.52, 0.32, 1.94), (s * 0.24, 0.30, 2.40), 0.022, IRON, n=10)   # the hoops the tarpaulin hangs on
P.cyl((-0.24, 0.30, 2.40), (0.24, 0.30, 2.40), 0.022, IRON, n=10)
P.box((0, -0.29, 1.055), (0.98, 0.05, 0.085), RUST, 0.012, 1)
P.box((0, 0.35, 1.70), (0.98, 0.05, 0.10), PAINT, 0.012, 1)
P.cyl((0.30, 0.40, 1.85), (0.30, 0.42, 2.62), 0.050, RUST, n=16, bevel=0.004)  # an exhaust through the cloth, with a flap
P.cyl((0.30, 0.42, 2.60), (0.30, 0.42, 2.66), 0.060, IRON, n=16, bevel=0.006)
P.box((0.30, 0.405, 2.695), (0.13, 0.13, 0.012), IRON, 0.003, 1, rx(24))
drum((0, 0.22, 2.02), 0.30, 0.20, 0.235)           # the small drum rides high: the hump
for s in (-1, 1):
    tube([V(s * 0.43, -0.29, 1.04), V(s * 0.40, -0.35, 1.20), V(s * 0.41, -0.36, 1.45), V(s * 0.34, -0.34, 1.68), V(s * 0.16, -0.26, 1.84)], 0.017, "pbr_rubber", 7)
on("chest")
drum((0, 0.02, 1.36), 0.42, 0.235, 0.275)
on("drum")
hook((0.50, -0.34, 1.16), 0.17, 5)
on("hook.L")
hook((-0.44, -0.38, 1.12), 0.13, 7)
on("hook.R")
hook((0.12, 0.62, 1.20), 0.15, 6)
on("hook.B")
# neck: a bent boom that carries the lamp low and forward
boom = [V(0, -0.02, 1.96), V(0, -0.22, 2.06), V(0, -0.38, 2.16), V(0, -0.52, 2.19), V(0, -0.60, 2.17)]
tube(boom, 0.060, PAINT, 14)
for a, b in zip(boom, boom[1:]):
    P.ring(a.lerp(b, 0.55), b - a, 0.062, 0.012, IRON, 14, 5)
for s in (-1, 1):
    piston((s * 0.10, -0.16, 1.95), (s * 0.075, -0.50, 2.13), 0.014)
on("neck")
# head: a bulkhead lamp. A short drum with a brim, the glowing glass, a wire cage over it
c = V(0, -0.70, 2.08)
f = V(0, -0.985, -0.17).normalized()               # where it looks: ahead, a little down
q = f.to_track_quat("Z", "Y").to_matrix()


def fr(x, y, z):                                   # lamp space: z out of the glass
    return c + q @ V(x, y, z)


P.cyl(fr(0, 0, -0.20), fr(0, 0, 0.02), 0.150, PAINT, r2=0.215, n=30, bevel=0.012, seg=2)
P.cyl(fr(0, 0, -0.245), fr(0, 0, -0.19), 0.095, RUST, n=20, bevel=0.01, seg=1)
P.ring(fr(0, 0, 0.025), f, 0.208, 0.022, RUST, 34, 8)
P.cyl(fr(0, 0, 0.0), fr(0, 0, 0.032), 0.188, LENS, n=30)
verts, faces, R0 = [], [], 0.165                   # the glass: a shallow dome
for i in range(7):
    a = i / 6 * math.radians(74)
    for k in range(28):
        t = 2 * math.pi * k / 28
        verts.append(fr(R0 * math.sin(a) * math.cos(t), R0 * math.sin(a) * math.sin(t), 0.018 + 0.115 * math.cos(a)))
for i in range(6):
    for k in range(28):
        a, b = i * 28 + k, i * 28 + (k + 1) % 28
        faces.append((a, a + 28, b + 28, b))
mesh(verts, faces, LAMP)
for k in range(4):                                 # the cage: four hoops over the dome, two rings round it
    t = math.pi * k / 4 + 0.2
    tube([fr(math.cos(t) * 0.200 * math.sin(a), math.sin(t) * 0.200 * math.sin(a), 0.035 + 0.150 * math.cos(a))
          for a in [math.radians(d) for d in range(-90, 91, 15)]], 0.0085, IRON, 5)
for a in (34, 62):
    P.ring(fr(0, 0, 0.035 + 0.152 * math.cos(math.radians(a))), f, 0.202 * math.sin(math.radians(a)), 0.0085, IRON, 24, 5)
P.cyl(fr(0, 0, 0.178), fr(0, 0, 0.194), 0.020, IRON, n=10)
verts, faces = [], []                              # the brim: bent sheet over the upper half
for j, (rr, zz) in enumerate(((0.225, -0.04), (0.236, 0.17), (0.243, 0.17), (0.232, -0.04))):
    for k in range(19):
        t = math.radians(8 + 164 * k / 18)
        lift = 0.030 * math.sin(math.radians(180 * k / 18)) * (zz > 0)
        verts.append(fr(rr * math.cos(t), rr * math.sin(t) + lift, zz + 0.05 * math.sin(t) * (zz > 0)))
for j in range(4):
    for k in range(18):
        a, b = j * 19 + k, ((j + 1) % 4) * 19 + k
        faces.append((a, a + 1, b + 1, b))
faces += [(0, 19, 38, 57), (18, 75, 56, 37)]
mesh(verts, faces, RUST)
for s in (-1, 1):                                  # trunnions, and a bracket up to the boom
    P.cyl(fr(s * 0.19, 0, -0.08), fr(s * 0.265, 0, -0.08), 0.034, IRON, n=14, bevel=0.005, seg=1)
    tube([fr(s * 0.25, 0, -0.08), fr(s * 0.24, 0.12, -0.13), fr(s * 0.13, 0.225, -0.14), fr(0, 0.25, -0.13)], 0.017, IRON, 8)
P.box(fr(0, -0.235, -0.02), (0.10, 0.03, 0.05), IRON, 0.005, 1, q)
on("head")

# ---- arms --------------------------------------------------------------------------------
GRIP = 0.17
for s, d in ((1, "L"), (-1, "R")):
    X, y = s * SH.x, SH.y
    zs, ze, zw = SH.z, SH.z - L1, SH.z - L1 - L2
    disc((X - s * 0.02, y, zs), (1, 0, 0), 0.150, 0.20, PAINT, bolts=6)
    for k in (-1, 1):                              # upper arm: a small crane jib, two rails and lacing
        P.box((X, y + k * 0.068, zs - 0.42), (0.060, 0.036, 0.62), PAINT, 0.008, 1)
        P.box((X, y + k * 0.068, zs - 0.13), (0.10, 0.045, 0.10), RUST, 0.01, 1)
    for i in range(5):
        a, b = V(X, y - 0.06, zs - 0.18 - i * 0.105), V(X, y + 0.06, zs - 0.18 - (i + 1) * 0.105)
        if i % 2:
            a.y, b.y = b.y, a.y
        P.cyl(a, b, 0.011, IRON, n=6)
    piston((X + s * 0.060, y + 0.03, zs - 0.12), (X + s * 0.060, y - 0.01, ze + 0.10), 0.017)
    on("upper_arm." + d)
    disc((X, y, ze), (1, 0, 0), 0.095, 0.17, RUST)
    P.cyl((X, y, ze - 0.05), (X, y, zw + 0.24), 0.066, PAINT, r2=0.088, n=20, bevel=0.008, seg=1)
    P.cyl((X, y, zw + 0.25), (X, y, zw + 0.11), 0.105, RUST, n=22, bevel=0.012, seg=2)
    P.cyl((X, y, zw + 0.12), (X, y, zw), 0.045, "pbr_metal", n=16)
    P.box((X + s * 0.088, y, ze - 0.27), (0.020, 0.075, 0.24), "pbr_hazard" if s > 0 else PAINT, 0.004, 1)
    for i in range(9):                             # rope wound round the forearm, against the cold
        P.ring((X, y, ze - 0.16 - i * 0.031), (0.07 * math.sin(i * 2.1), 0.07, 1), 0.079 + 0.0008 * i, 0.0165, ROPE, 12, 4)
    tube([V(X + s * 0.05, y - 0.075, ze - 0.42), V(X + s * 0.07, y - 0.11, ze - 0.50), V(X + s * 0.055, y - 0.115, ze - 0.60)], 0.013, ROPE, 6)
    tube([V(X - s * 0.07, y + 0.05, ze + 0.05), V(X - s * 0.105, y + 0.05, ze - 0.12), V(X - s * 0.09, y + 0.03, ze - 0.45)], 0.013, "pbr_rubber", 8)
    on("forearm." + d)
    P.cyl((X, y, zw + 0.02), (X, y, zw - 0.05), 0.088, PAINT, n=22, bevel=0.012, seg=2)
    P.cyl((X, y, zw - 0.05), (X, y, zw - 0.075), 0.055, IRON, n=18)
    on("hand." + d)
    for k in range(3):                             # the grip: three curved fingers with a groove for the cable
        t = math.radians(120 * k + (90 if s > 0 else 90))
        out = V(math.cos(t), math.sin(t), 0)
        side = V(-out.y, out.x, 0)
        root = V(X, y, zw - 0.045) + out * 0.070
        J["finger%d.%s" % (k, d)] = tuple(root)
        P.cyl(root - side * 0.034, root + side * 0.034, 0.026, IRON, n=12, bevel=0.004, seg=1)
        curl = [root + out * (0.070 * math.sin(a) + 0.012 * a) - V(0, 0, 1) * (0.115 * (1 - math.cos(a)) + 0.050 * a)
                for a in [math.radians(g) for g in (0, 25, 50, 75, 100, 125, 150)]]
        for e in (-1, 1):
            tube([p + side * e * 0.017 for p in curl], 0.0155, RUST, 6)
        P.cyl(curl[-1] - side * 0.030, curl[-1] + side * 0.030, 0.020, IRON, n=10)
        P.cyl(curl[3] - side * 0.028, curl[3] + side * 0.028, 0.012, IRON, n=8)
        on("finger%d.%s" % (k, d))
    # legs: short, thick, a winch block on a broad foot
    x = s * 0.30
    disc((x, 0.05, 0.80), (1, 0, 0), 0.125, 0.22, PAINT)
    P.cyl((x, 0.05, 0.74), (x, 0.03, 0.20), 0.095, IRON, n=20)
    P.box((x, 0.02, 0.45), (0.27, 0.29, 0.36), PAINT, 0.04, 3)
    P.box((x, -0.135, 0.45), (0.17, 0.03, 0.24), RUST, 0.010, 1)
    bolts([(x + i * 0.06, -0.152, z) for i in (-1, 1) for z in (0.36, 0.54)], 0.012, 0.009, IRON)
    piston((x + s * 0.02, 0.19, 0.72), (x + s * 0.02, 0.17, 0.18), 0.018)
    P.box((x, -0.02, 0.115), (0.33, 0.52, 0.11), PAINT, 0.03, 2)
    P.box((x, -0.25, 0.085), (0.31, 0.12, 0.09), RUST, 0.025, 2)
    P.box((x, -0.03, 0.032), (0.36, 0.58, 0.062), "pbr_rubber", 0.012, 1)
    on("leg." + d)


# ---- the tarpaulin: one sheet as a surface over (round the body, from the hump down to the hem) --------------
def mix(a, b, k):
    return a + (b - a) * k


def sst(a, b, x):
    k = max(0.0, min(1.0, (x - a) / (b - a)))
    return k * k * (3 - 2 * k)


PROFILE = [(0.00, 0.09, 0.07, 2.62, 0.24), (0.10, 0.26, 0.19, 2.56, 0.21), (0.22, 0.44, 0.31, 2.35, 0.15), (0.34, 0.74, 0.41, 2.13, 0.08),
           (0.44, 0.99, 0.45, 1.98, 0.05), (0.52, 1.045, 0.47, 1.80, 0.05)]  # v, half width, half depth, height, centre y


def sheet(u, v, off=0.0):
    """u -1..1 round the back from one front edge to the other, v 0..1 from the hump to the hem."""
    wide = mix(180.0, 152.0, sst(0.26, 0.55, v))
    deg = u * wide
    ph = math.radians(deg)
    a = abs(deg)
    if v <= 0.52:
        for p0, p1 in zip(PROFILE, PROFILE[1:]):
            if v <= p1[0]:
                k = (v - p0[0]) / (p1[0] - p0[0])
                A, B, z, cy = (mix(p0[i], p1[i], k) for i in (1, 2, 3, 4))
                break
    else:
        k = (v - 0.52) / 0.48
        side = math.exp(-((a - 88) / 34) ** 4)     # short over the arms, long behind, a strip each side in front
        hem = mix(mix(0.52, 0.92, sst(96, 140, a)), 1.42, side)
        hem += 0.16 * noise.noise(V(deg * 0.045, 3.1, 0)) + 0.13 * noise.noise(V(deg * 0.16, 9.7, 0)) + 0.10 * max(0.0, noise.noise(V(deg * 0.33, 4.2, 0)))
        z = mix(1.80, hem, k)
        A, B, cy = 1.045 + 0.05 * k - 0.16 * k * (1 - side), 0.47 + 0.17 * k, 0.05
    # a ridge pole feel over the shoulders, slack between the hoops
    x = math.sin(ph) * A
    y = cy + math.cos(ph) * B
    # flatten the ellipse: a body is not a pipe
    y = cy + math.copysign(abs(math.cos(ph)) ** 0.75, math.cos(ph)) * B
    fold = sst(0.30, 0.95, v)
    wave = 0.50 * math.sin(ph * 9 + 1.0 + 1.4 * v) + 0.32 * math.sin(ph * 15 + 2.0 - 2.0 * v) + 0.9 * noise.noise(V(deg * 0.05, v * 2.5, 1.7))
    n = V(math.sin(ph) / max(A, 0.1), math.cos(ph) / max(B, 0.1), 0.0).normalized()
    if v < 0.52:
        n = (n + V(0, 0, 1.4 * (1 - v / 0.52))).normalized()
    sag = 0.020 * math.sin(ph * 6 + 0.7) * sst(0.06, 0.25, v) * (1 - fold)
    return V(x, y, z) + n * (0.062 * fold * wave + sag + 0.018 * noise.noise(V(x * 5, y * 5, z * 5)) + off)


def weigh(ob):
    """The hem swings, the side flaps follow the upper arms, the rest is the back's."""
    names = ("chest", "cloak.B", "cloak.F", "upper_arm.L", "upper_arm.R")
    vg = {n: ob.vertex_groups.new(name=n) for n in names}
    for v in ob.data.vertices:
        p = v.co
        low = sst(1.80, 0.75, p.z) if p.z < 1.80 else 0.0
        back = sst(-0.15, 0.25, p.y)
        arm = 0.75 * sst(0.62, 0.98, abs(p.x)) * (1 - sst(1.90, 2.15, p.z))
        w = {"upper_arm.L": arm if p.x > 0 else 0, "upper_arm.R": arm if p.x < 0 else 0,
             "cloak.B": (1 - arm) * low * back, "cloak.F": (1 - arm) * low * (1 - back)}
        w["chest"] = 1 - sum(w.values())
        for n, k in w.items():
            if k > 0.002:
                vg[n].add([v.index], k, "REPLACE")


def cloth(u0, u1, v0, v1, nu, nv, mat, off, thick, turn=0.0):
    um, vm = (u0 + u1) / 2, (v0 + v1) / 2
    verts, faces, uv = [], [], []
    for side in (0, 1):
        for i in range(nu + 1):
            for j in range(nv + 1):
                a, b = mix(u0, u1, i / nu), mix(v0, v1, j / nv)
                if turn:                           # a patch is never sewn on straight
                    ca, sa = math.cos(turn), math.sin(turn)
                    da, db = (a - um) * 3.2, (b - vm) * 2.2
                    a, b = um + (da * ca - db * sa) / 3.2, vm + (da * sa + db * ca) / 2.2
                verts.append(sheet(a, b, off - side * thick))
                uv.append((a * 2.6, b * 2.3))
    m, w = (nu + 1) * (nv + 1), nv + 1
    for i in range(nu):
        for j in range(nv):
            a, b, c2, e = i * w + j, i * w + j + 1, (i + 1) * w + j + 1, (i + 1) * w + j
            faces += [(a, b, c2, e), (m + a, m + e, m + c2, m + b)]
    rim = [i * w for i in range(nu + 1)] + [nu * w + j for j in range(1, nv + 1)] + [i * w + nv for i in range(nu - 1, -1, -1)] + \
          [j for j in range(nv - 1, 0, -1)]
    for a, b in zip(rim, rim[1:] + rim[:1]):
        faces.append((a, b, m + b, m + a))
    return mesh(verts, faces, mat, uv)


weighted = [cloth(-1, 1, 0.0, 1.0, 60, 20, CLOTH, 0.0, 0.014)]
for u, v, du, dv, mat, turn in ((-0.16, 0.74, 0.085, 0.13, PATCH_A, 0.12), (0.20, 0.52, 0.075, 0.09, PATCH_B, -0.16), (0.10, 0.88, 0.055, 0.08, PATCH_B, 0.25),
                                (-0.42, 0.40, 0.050, 0.08, PATCH_B, 0.2), (0.88, 0.70, 0.070, 0.10, PATCH_A, -0.1), (-0.90, 0.60, 0.060, 0.08, PATCH_B, 0.1),
                                (0.50, 0.36, 0.06, 0.07, PATCH_A, -0.3)):
    weighted.append(cloth(u - du, u + du, v - dv, v + dv, 7, 6, mat, 0.013, 0.010, turn))
    for k in range(18):                            # stitches over the edge, uneven
        side, t = k % 4, (k // 4 + 0.6) / 4.6
        a, b = [(-du, mix(-dv, dv, t)), (du, mix(-dv, dv, t)), (mix(-du, du, t), -dv), (mix(-du, du, t), dv)][side]
        ea, eb = [(0.012, 0.004), (0.012, -0.005), (0.004, 0.014), (-0.003, 0.014)][side]
        ca, sa = math.cos(turn), math.sin(turn)

        def at(p, q2):
            p, q2 = p * 3.2, q2 * 2.2
            return u + (p * ca - q2 * sa) / 3.2, v + (p * sa + q2 * ca) / 2.2
        p0, p1 = sheet(*at(a - ea, b - eb), 0.020), sheet(*at(a + ea, b + eb), 0.018)
        weighted.append(tube([p0, p1], 0.0045, ROPE, 3))
for path, r in (([(-0.66 + 1.10 * t, 0.36 + 0.63 * t) for t in [i / 30 for i in range(31)]], 0.016),
                ([(0.66 - 1.16 * t, 0.36 + 0.63 * t) for t in [i / 30 for i in range(31)]], 0.016),
                ([(-0.98 + 1.96 * t, 0.300 + 0.035 * math.sin(3.1 * t)) for t in [i / 60 for i in range(61)]], 0.019)):
    weighted.append(tube([sheet(a, b, r * 0.8) for a, b in path], r, ROPE, 7, True))
for ob in weighted:
    weigh(ob)
knot = sheet(-0.005, 0.735, 0.03)                    # where the two lashings cross
for k in range(3):
    P.ring(knot, (0.3 * (k - 1), 1, 0.4 * (k - 1)), 0.030, 0.014, ROPE, 14, 6)
bones.extend([None] * len(weighted))
on("chest")

# ---- one mesh ----------------------------------------------------------------------------
dg = bpy.context.evaluated_depsgraph_get()
for obj, bone in zip(P.parts, bones, strict=True):
    me = bpy.data.meshes.new_from_object(obj.evaluated_get(dg))  # bakes the bevels, keeps their normals
    obj.modifiers.clear()
    obj.data = me
    if bone:
        obj.vertex_groups.new(name=bone).add(range(len(me.vertices)), 1.0, "REPLACE")
bpy.ops.object.select_all(action="DESELECT")
for obj in P.parts:
    obj.select_set(True)
bpy.context.view_layer.objects.active = P.parts[0]
bpy.ops.object.join()
body = bpy.context.active_object
body.name = body.data.name = "BramBot"
kit.box_uv(body.data)
me = body.data
cu, cv = me.attributes["cu"].data, me.attributes["cv"].data
soft = {i for i, m in enumerate(me.materials) if m.name in (CLOTH, PATCH_A, PATCH_B)}
uv = me.uv_layers["UVMap"].data
for p in me.polygons:                              # the sheet has its own coordinates: no seams at the folds
    if p.material_index in soft:
        for li in p.loop_indices:
            i = me.loops[li].vertex_index
            uv[li].uv = (cu[i].value, cv[i].value)
for n in ("cu", "cv"):
    me.attributes.remove(me.attributes[n])
me.calc_loop_triangles()
if "--count" in args:
    from collections import Counter
    c2 = Counter(me.materials[t.material_index].name for t in me.loop_triangles)
    print("BRAM by material", dict(c2))
print("BRAM triangles:", len(me.loop_triangles), "joints:", len(J))

# ---- armature: every bone points up, pose axes X = right, Y = up, Z = toward the viewer --------------------
arm_data = bpy.data.armatures.new("BramRig")
rig = bpy.data.objects.new("BramRig", arm_data)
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
    """keys: {bone: [(frame, (rx, ry, rz) degrees, optional (lx, ly, lz))]}; bones left out stand still."""
    rig.animation_data_create()
    ad = rig.animation_data
    ad.action = None
    for pb in rig.pose.bones:
        ks = keys.get(pb.name, [(0, REST.get(pb.name, (0, 0, 0)))])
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


# The rest stance: bent forward a little, arms a little away from the body and ahead of it, fingers half shut.
FING = {0: (90, 1), 1: (210, 1), 2: (330, 1)}


def finger(k, deg):  # positive: shut. The hinge of finger k lies across its direction round the wrist
    t = math.radians(120 * k + 90)
    # hinge axis in the world = side; pose axes are X, Z(up)=Y, -Y=Z
    sx, sy = -math.sin(t), math.cos(t)
    return (deg * sx, 0.0, deg * -sy)


LEAN = 7.0
REST = {"chest": (LEAN, 0, 0), "neck": (-3, 0, 0), "head": (0, 0, 0), "cloak.B": (-3, 0, 0),
        "upper_arm.L": (-19, 0, 7), "upper_arm.R": (-15, 0, -7), "forearm.L": (-14, 0, -4), "forearm.R": (-19, 0, 4),
        "hand.L": (12, 0, 0), "hand.R": (14, 0, 0)}
for d in "LR":
    for k in range(3):
        REST["finger%d.%s" % (k, d)] = finger(k, 8)


def sway(bone, frames, add, phase=0.0, n=8):  # REST plus a full sine of `add` over the clip
    base = REST.get(bone, (0, 0, 0))
    out = []
    for i in range(n + 1):
        k = math.sin(2 * math.pi * (i / n + phase))
        out.append((round(frames * i / n), tuple(b + a * k for b, a in zip(base, add))))
    return out


HOOKS = {"hook.L": 0.1, "hook.R": 0.35, "hook.B": 0.6}


def breath(frames, times=1, head=True):
    b = {"chest": [], "cloak.B": [], "cloak.F": [], "hips": []}
    n = 8 * times
    for i in range(n + 1):
        t, w = round(frames * i / n), 0.5 - 0.5 * math.cos(2 * math.pi * times * i / n)
        b["chest"].append((t, (LEAN - 2.6 * w, 0, 0)))
        b["cloak.B"].append((t, (-3 - 3.0 * w, 0, 0)))
        b["cloak.F"].append((t, (2.4 * w, 0, 0)))
        b["hips"].append((t, (0, 0, 0), (0, -0.012 + 0.012 * w, 0)))
    for h, ph in HOOKS.items():
        b[h] = sway(h, frames, (3.0, 0, 5.0), ph, n)
    for d, sg in (("L", 1), ("R", -1)):
        b["upper_arm." + d] = sway("upper_arm." + d, frames, (1.6, 0, sg * 1.0), 0.30, n)
        b["forearm." + d] = sway("forearm." + d, frames, (-1.8, 0, 0), 0.30, n)
    if head:                                       # the lamp swings a little on its boom, slower than the breath
        b["neck"] = sway("neck", frames, (1.2, 0, 1.2), 0.15, n)
        b["head"] = [(round(frames * i / 12), (3.0 * math.sin(2 * math.pi * i / 12 + 0.9), 4.0 * math.sin(2 * math.pi * i / 12),
                                               3.4 * math.sin(4 * math.pi * i / 12))) for i in range(13)]
    return b


clip("Idle", 150, breath(150))
t = breath(120, head=False)                         # speaking: the lamp nods, the free hand opens
t["neck"] = [(0, (-3, 0, 0)), (20, (2, 0, 2)), (45, (-6, 0, 0)), (70, (1, 0, -2)), (95, (-5, 0, 0)), (120, (-3, 0, 0))]
t["head"] = [(0, (0, 0, 0)), (12, (7, 3, 4)), (26, (-3, 5, 2)), (44, (6, -2, -4)), (62, (-2, -5, -5)), (84, (8, 0, 2)), (104, (-2, 2, 3)), (120, (0, 0, 0))]
t["upper_arm.R"] = [(0, REST["upper_arm.R"]), (24, (-34, 0, -12)), (60, (-31, 0, -14)), (92, (-18, 0, -8)), (120, REST["upper_arm.R"])]
t["forearm.R"] = [(0, REST["forearm.R"]), (24, (-46, 0, 4)), (60, (-40, 0, 2)), (92, (-22, 0, 4)), (120, REST["forearm.R"])]
clip("Talk", 120, t)
t = breath(120, head=False)                         # looks out along the line, then over the other shoulder
t["neck"] = [(0, (-3, 0, 0)), (28, (-8, 22, 0)), (56, (-8, 22, 0)), (84, (-4, -20, 0)), (102, (-4, -20, 0)), (120, (-3, 0, 0))]
t["head"] = [(0, (0, 0, 0)), (28, (-6, 32, 6)), (56, (-4, 36, 4)), (84, (2, -30, -5)), (102, (4, -32, -5)), (120, (0, 0, 0))]
clip("Look", 120, t)


# Pull: the left grip takes the lever ahead of him and hauls it over. Where the lever stands, from his feet, and
# how it leans (degrees from upright, negative = away from him), is in assets/scripts/ending.lua too.
LEVER, LONG, FROM, TO = V(SH.x, -1.16, 0.06), 1.42, -24.0, 22.0


def place(target, chest):
    """Angles of upper arm and forearm that put the palm of the left grip on a point ahead (plane x = SH.x)."""
    ch = V(*J["chest"])
    a = D(chest)
    v = SH - ch
    S = V(SH.x, ch.y + v.y * math.cos(a) - v.z * math.sin(a), ch.z + v.y * math.sin(a) + v.z * math.cos(a))
    r = V(0, target.y - S.y, target.z - S.z)
    l2 = L2 + L3
    dist = min(r.length, L1 + l2 - 0.004)
    aim = math.atan2(r.y, -r.z)                      # of a hanging arm: 0 down, negative ahead
    bend = math.acos(max(-1, min(1, (L1 * L1 + dist * dist - l2 * l2) / (2 * L1 * dist))))
    up = aim + bend                                  # the elbow stays behind and below
    el = V(0, S.y + L1 * math.sin(up), S.z - L1 * math.cos(up))
    fo = math.atan2(target.y - el.y, -(target.z - el.z))
    return math.degrees(up) - chest, math.degrees(fo - up)


def handle(k):
    a = D(FROM + (TO - FROM) * k)
    return LEVER + V(0, LONG * math.sin(a), LONG * math.cos(a))


frames = 108
t = breath(frames, head=False)
up, fo, ch = [(0, REST["upper_arm.L"])], [(0, REST["forearm.L"])], [(0, REST["chest"])]
for f0, k, lean in [(26, 0.0, 15), (36, 0.0, 15)] + [(36 + 4 * i, sst(0, 1, i / 8), 15 - 21 * sst(0, 1, i / 8)) for i in range(1, 9)] + [(74, 1.0, -6)]:
    a, b = place(handle(k), lean)
    up.append((f0, (a, 0, 0)))
    fo.append((f0, (b, 0, 0)))
    ch.append((f0, (lean, 0, 0)))
up += [(frames, REST["upper_arm.L"])]
fo += [(frames, REST["forearm.L"])]
ch += [(frames, REST["chest"])]
t["upper_arm.L"], t["forearm.L"], t["chest"] = up, fo, ch
t["hand.L"] = [(0, REST["hand.L"]), (26, (0, 0, 0)), (74, (0, 0, 0)), (frames, REST["hand.L"])]
for k in range(3):
    t["finger%d.L" % k] = [(0, finger(k, 8)), (18, finger(k, -26)), (28, finger(k, -20)), (34, finger(k, 20)), (72, finger(k, 20)), (80, finger(k, -20)),
                           (frames, finger(k, 8))]
t["neck"] = [(0, (-3, 0, 0)), (28, (-10, -14, 0)), (40, (-8, -12, 0)), (68, (4, 0, 0)), (frames, (-3, 0, 0))]
t["head"] = [(0, (0, 0, 0)), (24, (8, -16, 0)), (44, (4, -10, 4)), (68, (-6, 6, -3)), (frames, (0, 0, 0))]
t["drum"] = [(0, (0, 0, 0)), (40, (0, 0, 0)), (70, (150, 0, 0)), (frames, (150, 0, 0))]
clip("Pull", frames, t)

frames = 150                                        # one hand, slow: up beside the lamp, three times to and fro
t = breath(frames, head=False)
t["upper_arm.R"] = [(0, REST["upper_arm.R"]), (34, (-38, 0, -62)), (110, (-38, 0, -62)), (frames, REST["upper_arm.R"])]
t["forearm.R"] = [(0, REST["forearm.R"]), (34, (-70, 0, -66))] + \
    [(34 + 13 * i, (-70, 0, -66 + (24 if i % 2 else -18))) for i in range(1, 6)] + [(110, (-70, 0, -66)), (frames, REST["forearm.R"])]
t["hand.R"] = [(0, REST["hand.R"]), (34, (-6, 0, 0)), (110, (-6, 0, 0)), (frames, REST["hand.R"])]
for k in range(3):
    t["finger%d.R" % k] = [(0, finger(k, 8)), (30, finger(k, -24)), (112, finger(k, -24)), (frames, finger(k, 8))]
t["neck"] = [(0, (-3, 0, 0)), (36, (-9, 0, 3)), (112, (-9, 0, 3)), (frames, (-3, 0, 0))]
t["head"] = [(0, (0, 0, 0)), (36, (-4, 0, 7)), (74, (-2, 0, 3)), (112, (-4, 0, 7)), (frames, (0, 0, 0))]
clip("Wave", frames, t)

if "--preview" in args:
    out_dir = os.path.abspath(args[args.index("--preview") + 1])
    os.makedirs(out_dir, exist_ok=True)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    scene.collection.objects.link(cam)
    scene.camera = cam
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "MATERIAL"
    scene.display.shading.show_cavity = True
    scene.display.shading.show_shadows = True
    for m in body.data.materials:
        m.diffuse_color = (*[min(1, v * 2.0) for v in kit.MATS[m.name][0]], 1.0)
    scene.render.resolution_x, scene.render.resolution_y = 520, 640
    acts = {a.name: a for a in bpy.data.actions}
    lever = [bpy.data.objects.new("lv", bpy.data.meshes.new("lv"))]
    for name, frame, eye in (("Idle", 1, (2.6, -4.6, 1.9)), ("Idle", 60, (-3.4, 4.2, 2.2)), ("Talk", 30, (0.4, -5.4, 1.7)), ("Pull", 34, (5.2, -1.6, 1.7)),
                             ("Pull", 72, (5.2, -1.6, 1.7)), ("Wave", 60, (-1.6, -5.2, 1.7))):
        rig.animation_data.action = acts[name]
        scene.frame_set(frame)
        cam.location = eye
        cam.rotation_euler = (V(0, -0.15, 1.35) - cam.location).to_track_quat("-Z", "Y").to_euler()
        extra = None
        if name == "Pull":
            h = handle(0.0 if frame < 40 else 1.0)
            bpy.ops.mesh.primitive_cylinder_add(radius=0.03, depth=(h - LEVER).length, location=(h + LEVER) / 2,
                                                rotation=(h - LEVER).to_track_quat("Z", "Y").to_euler())
            extra = bpy.context.active_object
        scene.render.filepath = os.path.join(out_dir, "bram_%s_%d.png" % (name, frame))
        bpy.ops.render.render(write_still=True)
        if extra:
            bpy.data.objects.remove(extra)
    rig.animation_data.action = None
    bpy.data.objects.remove(cam)

for pb in rig.pose.bones:
    pb.rotation_euler = (0, 0, 0)
    pb.location = (0, 0, 0)
scene.frame_set(1)
bpy.ops.export_scene.gltf(
    filepath=os.path.normpath(OUT), export_format="GLB", export_yup=True, export_apply=False,
    export_skins=True, export_animations=True, export_animation_mode="NLA_TRACKS",
    export_force_sampling=True, export_frame_range=False, export_cameras=False, export_lights=False,
    export_materials="EXPORT", export_normals=True, export_texcoords=True)
print("BRAM written:", os.path.getsize(OUT) // 1024, "KB")
