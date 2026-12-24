"""SPARK: a small flying pod with one large eye, two lids, two fins and a pair of hooks (project-authored, CC0).

Run:  blender -b --factory-startup -P tools/blender/build_spark.py -- [out.glb]

Origin in the middle of the body; built with his face toward -Y, turned round at the end (engine: forward = -Z).
Bones, all lying like the model (turn them with forge.anim.bend): eye, lid_up, lid_low (about x through the eye's
middle; 0 = shut, lid_up +82 / lid_low -76 = wide open), fin.L, fin.R, hook.L, hook.R.
"spark_glow.state" (iris, tip of the feeler, the ring under him) takes the entity's emissive.
"""
import math
import os
import sys

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import build_kit as kit  # noqa: E402
import build_outdoor as bo  # noqa: E402
import foe_kit as F  # noqa: E402
from build_items import BRASS, ORANGE, WHITE, smooth_path, sweep  # noqa: E402
from build_outdoor import DARK, METAL, RUBBER, STEEL  # noqa: E402

GLOW, GLASS = "spark_glow.state", "spark_pupil"
kit.MATS.update({GLOW: ((0.20, 0.50, 0.90), 0.3, 0.0, 1.0, (0.12, 0.42, 1.0)), GLASS: ((0.006, 0.010, 0.020), 0.06, 0.0, 1.0, None)})
V = Vector
EYE = V((0, -0.070, 0.004))   # the eyeball's middle
RB = 0.086                    # its radius
J = {"root": (0, 0, 0), "eye": tuple(EYE), "lid_up": tuple(EYE), "lid_low": tuple(EYE),
     "fin.L": (0.128, 0.050, 0.098), "fin.R": (-0.128, 0.050, 0.098), "hook.L": (0.062, 0.010, -0.150), "hook.R": (-0.062, 0.010, -0.150)}
PARENT = {b: "root" for b in J if b != "root"}


def part(name):
    p = bo.Prop(name)
    p.hair = 0.00015
    return p


def cap(p, r, a0, a1, mat, thick=0.0045, n=26, m=9, side=1.0):
    """A piece of a sphere round EYE: from a0 to a1 (degrees above the front, about x), as wide as the ball."""
    verts, faces = [], []
    for shell in (r, r - thick):
        for i in range(m + 1):
            a = math.radians(a0 + (a1 - a0) * i / m)
            for k in range(n + 1):
                b = math.radians(-88 + 176 * k / n) * side
                q = V((math.sin(b), -math.cos(b), 0)) * shell            # round the horizon...
                verts.append(EYE + Matrix.Rotation(-a, 3, "X") @ q)      # ...and up over the ball
    w, off = n + 1, (m + 1) * (n + 1)
    for i in range(m):
        for k in range(n):
            q = (i * w + k, i * w + k + 1, (i + 1) * w + k + 1, (i + 1) * w + k)
            faces.append(q)
            faces.append(tuple(off + v for v in q[::-1]))
    for i in (0, m):  # its two long edges
        for k in range(n):
            a, b = i * w + k, i * w + k + 1
            faces.append((a, b, off + b, off + a) if i else (b, a, off + a, off + b))
    ob = p.mesh(verts, faces, mat)
    return ob


def body():
    p = part("root")
    # the shell, turned about the way he looks
    prof = [(0.103, 0.150), (0.112, 0.156), (0.126, 0.150), (0.150, 0.118), (0.168, 0.068), (0.176, 0.010), (0.172, -0.045), (0.156, -0.098),
            (0.124, -0.142), (0.080, -0.170), (0.034, -0.181), (0.0, -0.182)]
    p.lathe([(r, h) for r, h in prof], WHITE, (0, -1, 0), (0, 0, 0), 48)
    p.lathe([(0.103, 0.150), (0.100, 0.120), (0.097, 0.075), (0.060, 0.030), (0.0, 0.020)], DARK, (0, -1, 0), (0, 0, 0), 40)  # the hollow the eye sits in
    p.ring((0, -0.152, 0), (0, 1, 0), 0.106, 0.0055, DARK, 44, 8)
    for y, r in ((0.030, 0.1735), (0.112, 0.146)):  # seams
        p.ring((0, y, 0), (0, 1, 0), r, 0.0026, DARK, 48, 6)
    # a brow, a chin: painted plates that give him a face
    for s, w in ((1, 0.15), (-1, 0.11)):
        pts = []
        for k in range(9):
            a = math.radians(-34 + 68 * k / 8) * (1 if s > 0 else 0.7)
            pts.append((0.137 * math.sin(a), -0.130 + 0.010 * abs(k - 4) / 4, s * 0.137 * math.cos(a)))
        sweep(p, smooth_path(pts, 3), 0.0085 if s > 0 else 0.0065, ORANGE if s > 0 else METAL, 8)
    # the fan below, in a ring; the light in it
    p.lathe([(0.066, -0.004), (0.090, -0.004), (0.094, 0.004), (0.094, 0.026), (0.088, 0.032), (0.070, 0.032), (0.066, 0.026)], METAL, (0, 0, 1), (0, 0.010, -0.196), 34)
    p.ring((0, 0.010, -0.198), (0, 0, 1), 0.080, 0.0042, GLOW, 34, 6)
    for k in range(4):
        a = math.radians(45 + 90 * k)
        c = V((0.079 * math.cos(a), 0.010 + 0.079 * math.sin(a), -0.166))
        p.cyl(c, V((0.10 * math.cos(a), 0.010 + 0.10 * math.sin(a), -0.128)), 0.0065, STEEL, n=8)
    for k in range(5):
        a = 2 * math.pi * k / 5
        d = V((math.cos(a), math.sin(a), 0))
        p.box(V((0, 0.010, -0.180)) + d * 0.036, (0.056, 0.018, 0.003), DARK, 0.001, 1, Matrix.Rotation(a, 3, "Z") @ Matrix.Rotation(math.radians(24), 3, "X"))
    p.cyl((0, 0.010, -0.190), (0, 0.010, -0.166), 0.013, STEEL, n=14, bevel=0.002)
    # sockets of the fins, screws, a dent somebody hammered out, a stencil of two bars
    for s in (-1, 1):
        p.cyl((s * 0.112, 0.050, 0.098), (s * 0.140, 0.050, 0.098), 0.020, METAL, n=18, bevel=0.003)
        for a in (-52, 58):
            q = math.radians(a)
            p.cyl((s * 0.166 * math.cos(q), 0.030 - 0.012, 0.166 * math.sin(q)), (s * 0.176 * math.cos(q), 0.030 - 0.012, 0.176 * math.sin(q)), 0.0055, STEEL, n=8)
    for k in range(2):
        p.box((0.1725, 0.004 + 0.022 * k, -0.030), (0.004, 0.012, 0.050), ORANGE, 0.0008, 1)
    p.box((-0.052, 0.105, 0.128), (0.060, 0.050, 0.004), METAL, 0.0015, 1, Matrix.Rotation(math.radians(-26), 3, "Y") @ Matrix.Rotation(math.radians(-34), 3, "X"))  # a patch
    for x, y in ((-0.074, 0.094), (-0.030, 0.094), (-0.078, 0.122), (-0.034, 0.126)):
        z = 0.1295 - (x + 0.052) * -0.45 - (y - 0.105) * 0.62
        p.cyl((x, y, z), (x * 1.03, y * 1.02, z + 0.006), 0.0035, STEEL, n=6)
    # the feeler, a little bent
    path = smooth_path([(0.030, 0.090, 0.140), (0.036, 0.098, 0.190), (0.050, 0.112, 0.232), (0.052, 0.128, 0.262)], 5)
    sweep(p, path, 0.0034, STEEL, 7)
    p.lathe([(0, -0.012), (0.008, -0.008), (0.0105, 0), (0.008, 0.008), (0, 0.012)], GLOW, (0, 0, 1), path[-1], 14)
    return p


def eye():
    p = part("eye")
    p.lathe([(RB * math.sin(math.radians(a)), RB * math.cos(math.radians(a))) for a in range(42, 181, 6)], METAL, (0, -1, 0), EYE, 40)
    rim = [(RB * math.sin(math.radians(a)), RB * math.cos(math.radians(a))) for a in (42, 38, 34)]
    p.lathe(rim, DARK, (0, -1, 0), EYE, 40)
    # the iris is a ring of light with twelve ribs before a black pupil
    p.lathe([(RB * 0.56, RB * 0.83), (RB * 0.50, RB * 0.80), (RB * 0.36, RB * 0.80), (RB * 0.26, RB * 0.83)], GLOW, (0, -1, 0), EYE, 40)
    p.lathe([(RB * 0.27, RB * 0.835), (RB * 0.25, RB * 0.87), (RB * 0.14, RB * 0.90), (0, RB * 0.91)], GLASS, (0, -1, 0), EYE, 28)
    for k in range(12):
        a = 2 * math.pi * k / 12
        d = V((math.cos(a), 0, math.sin(a)))
        p.box(EYE + d * RB * 0.43 + V((0, -RB * 0.815, 0)), (0.021, 0.0022, 0.0022), DARK, 0.0, 1, Matrix.Rotation(-a, 3, "Y"))
    p.lathe([(0, 0.0), (0.0062, 0.0008), (0.0062, 0.002), (0, 0.003)], WHITE, (0.0, -1, 0), EYE + V((0.013, -RB * 0.905, 0.015)), 10)  # a glint
    return p


def lid(up):
    p = part("lid_up" if up else "lid_low")
    s = 1 if up else -1
    ob = cap(p, RB + 0.0085, 0.0 if up else 0.0, s * 84.0, WHITE if up else METAL)
    return p


def fin(side):
    s = 1 if side == "L" else -1
    p = part("fin." + side)
    at = V(J["fin." + side])
    # a leaf standing up and back from its joint
    out = [(0.000, -0.012), (0.018, 0.030), (0.020, 0.075), (0.008, 0.125), (-0.010, 0.150), (-0.026, 0.118), (-0.034, 0.066), (-0.026, 0.020), (-0.010, -0.012)]
    lean = Matrix.Rotation(math.radians(-24), 3, "X") @ Matrix.Rotation(math.radians(s * 16), 3, "Y")
    for x0, x1, k, mat in ((-0.0040, 0.0040, 1.0, WHITE), (0.0040, 0.0058, 0.72, ORANGE)):
        verts = [at + lean @ V((s * (0.016 + x), -a * k - 0.004, 0.012 + (b - 0.012) * k + 0.012 * (1 - k))) for x in (x0, x1) for a, b in out]
        n = len(out)
        faces = [(i, (i + 1) % n, (i + 1) % n + n, i + n) for i in range(n)] + [tuple(range(n))[::-1], tuple(range(n, 2 * n))]
        if s < 0:
            faces = [f[::-1] for f in faces]
        p.mesh(verts, faces, mat)
    p.cyl(at + V((s * 0.004, 0, 0)), at + V((s * 0.026, 0, 0)), 0.0125, STEEL, n=16, bevel=0.002)
    p.cyl(at + V((s * 0.026, 0, 0)), at + V((s * 0.031, 0, 0)), 0.0060, BRASS, n=10)
    return p


def hook(side):
    s = 1 if side == "L" else -1
    p = part("hook." + side)
    at = V(J["hook." + side])
    path = smooth_path([at, at + V((s * 0.046, -0.004, -0.030)), at + V((s * 0.058, -0.008, -0.078)), at + V((s * 0.026, -0.010, -0.106))], 5)
    sweep(p, path, 0.0072, STEEL, 9)
    p.cyl(at - V((0, 0.012, 0)), at + V((0, 0.012, 0)), 0.0115, METAL, n=14, bevel=0.002)
    p.box(path[-1] + V((-s * 0.006, 0, 0.002)), (0.022, 0.026, 0.010), RUBBER, 0.003, 2)
    return p


def main(out):
    bo.reset()
    obs = []
    for name, make in (("root", body), ("eye", eye), ("lid_up", lambda: lid(True)), ("lid_low", lambda: lid(False)), ("fin.L", lambda: fin("L")),
                       ("fin.R", lambda: fin("R")), ("hook.L", lambda: hook("L")), ("hook.R", lambda: hook("R"))):
        ob = make().build()
        ob.data.transform(Matrix.Rotation(math.pi, 4, "Z"))  # the engine's drone looks along -Z
        ob.vertex_groups.clear()
        ob.vertex_groups.new(name=name).add(range(len(ob.data.vertices)), 1.0, "REPLACE")
        obs.append(ob)
    mesh = F.join(obs, "spark")
    n = F.tri_count(mesh.data)
    rig = F.make_rig("sparkRig", mesh, {b: (-x, -y, z) for b, (x, y, z) in J.items()}, PARENT)
    # (his moods are bent from Lua; the clip only breathes, so that the model counts as animated)
    F.write_clips(rig, [F.Clip("Idle", 3.0, lambda t: {"fin.L": (2.5 * math.sin(2 * math.pi * t / 3.0), 0, 0), "fin.R": (2.5 * math.sin(2 * math.pi * t / 3.0 + 0.4), 0, 0)}, loop=True)], [])
    F.export_skinned(out)
    co = [v.co for v in mesh.data.vertices]
    print("SPARK triangles %d, %s, %d bytes" % (n, " ".join("%.3f..%.3f" % (min(v[i] for v in co), max(v[i] for v in co)) for i in range(3)), os.path.getsize(out)))


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    main(os.path.abspath(args[0] if args else os.path.join(F.MODELS, "spark.glb")))
