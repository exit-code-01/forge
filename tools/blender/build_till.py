"""tools/blender/build_till.py: writes assets/models/till_bot.glb, a feller that put its saw down long ago.

The body is foe_feller's with the same skeleton: no saw (an empty mount), no front shield, two warm
lamps for eyes, moss and a nest on one shoulder, the grapple open. The bone "grip" sits in the
cradle of the grapple, so the game can set something down there.
Unlike the foresters' clips these move the legs too, so the feet stay down when it bends.

    blender -b --factory-startup -P tools/blender/build_till.py [-- --preview out_dir [--clips Dig] [--stills]]
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import bpy  # noqa: E402
import foe_kit as F  # noqa: E402
import foe_feller as FF  # noqa: E402
from foe_kit import BLACK, IRON, MUD2, OLIVE, ORANGE, RUBBER, RUST, STEEL, V, WOOD, kit, rot, wave  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402

A = F.A
NAME = "till_bot"
TRIS = 32000
LAMP, MOSS, STRAW, EGG = "bram_lamp", "till_moss", "till_straw", "end_chalk"
kit.MATS.update({LAMP: ((1.0, 0.82, 0.50), 0.4, 0.0, 1.0, (1.0, 0.66, 0.28)),
                 MOSS: ((0.13, 0.21, 0.05), 1.0, 0.0, 1.0, None), STRAW: ((0.52, 0.40, 0.18), 0.95, 0.0, 1.0, None)})

# where something held would rest, from the wrist
CRADLE = V(0.0, -0.49, -0.20)


def joints():
    J, P = FF.joints()
    J["grip"] = tuple(FF.WRIST["grip"] + CRADLE)
    return J, P


def bracket(b):
    """Where the saw was: the mount, its bolt holes, nothing in it."""
    w = FF.WRIST["saw"]
    b.cyl(w + V(0, 0.06, 0), w + V(0, -0.03, 0), 0.075, BLACK, n=14, bevel=0.006)
    b.box(w + V(0, -0.045, 0.0), (0.21, 0.035, 0.18), IRON, 0.008)
    for x in (-0.072, 0.072):
        for z in (-0.056, 0.056):
            b.ring(w + V(x, -0.064, z), (0, 1, 0), 0.016, 0.0055, STEEL, 10, 5)
            b.cyl(w + V(x, -0.060, z), w + V(x, -0.064, z), 0.012, BLACK, n=8)
    for x in (-0.095, 0.095):  # the two ears the gearbox hung between, its pin gone
        b.slab([(w.y - 0.055, w.z - 0.05), (w.y - 0.15, w.z - 0.032), (w.y - 0.17, w.z), (w.y - 0.15, w.z + 0.032),
                (w.y - 0.055, w.z + 0.05)], w.x + x - 0.011, w.x + x + 0.011, ORANGE, 0.005)
        b.ring((w.x + x * 1.13, w.y - 0.135, w.z), (1, 0, 0), 0.020, 0.008, IRON, 12, 5)
    b.tube([w + V(0.05, 0.03, 0.07), w + V(0.09, -0.02, 0.10), w + V(0.11, -0.03, -0.04), w + V(0.09, -0.02, -0.13)],
           0.014, RUBBER)  # a hose tied off
    b.cyl(w + V(0.09, -0.02, -0.12), w + V(0.09, -0.02, -0.15), 0.019, IRON, n=8)
    b.chips(w + V(0, -0.0635, 0.0), (0, -1, 0), (0.07, 0, 0), (0, 0, 0.06), 6, 0.020)
    b.on("saw")


def grapple(b):
    """The feller's grapple, held wide open, with a soft pad on the lower tine."""
    w = FF.WRIST["grip"]
    x = w.x
    b.cyl(w + V(0, 0.06, 0), w + V(0, -0.05, 0), 0.078, BLACK, n=14, bevel=0.006)
    c = w + V(0, -0.15, 0)
    b.cyl(c + V(-0.14, 0, 0), c + V(0.14, 0, 0), 0.085, IRON, n=16, bevel=0.01)
    b.hull([(x + dx, c.y + dy, c.z + dz) for dx in (-0.11, 0.11) for dy, dz in
            ((0.05, 0.07), (-0.07, 0.07), (0.07, -0.02), (-0.11, 0.0))], ORANGE, 0.016)
    for dx, up, z0 in ((-0.105, 1, 0.055), (0.105, 1, 0.055), (0.0, -1, -0.055)):
        pts = [V(0, -0.02, z0), V(0, -0.17, z0 + up * 0.15), V(0, -0.34, z0 + up * 0.21), V(0, -0.48, z0 + up * 0.17),
               V(0, -0.56, z0 + up * 0.07)]
        pts = [c + V(dx, 0, 0) + p for p in pts]
        for i in range(4):
            b.beam(pts[i], pts[i + 1], (1, 0, 0), 0.058 - i * 0.008, 0.085 - i * 0.017, STEEL if i == 3 else IRON, 0.006,
                   w2=0.058 - (i + 1) * 0.008, d2=0.085 - (i + 1) * 0.017)
        b.cyl(pts[0] + V(-0.04, 0, 0), pts[0] + V(0.04, 0, 0), 0.030, BLACK, n=10)
        b.ram(c + V(dx, 0.04, up * 0.12), pts[1] + V(0, 0.0, up * 0.035), 0.018)
        b.chips(pts[1].lerp(pts[2], 0.5) + V(0.029, 0, 0), (1, 0, 0), V(0, 0.07, 0), V(0, 0, 0.022), 4, 0.016)
    # the pad: old hose wound flat, a place to set a small thing down
    p = w + CRADLE
    b.hull([p + V(sx * wd, dy, dz) for sx in (-1, 1) for wd, dy, dz in
            ((0.075, -0.07, -0.022), (0.085, 0.07, -0.022), (0.055, -0.06, -0.050), (0.060, 0.06, -0.050))], RUBBER, 0.008)
    for dy in (-0.05, -0.017, 0.017, 0.05):
        b.cyl(p + V(-0.074, dy, -0.022), p + V(0.074, dy, -0.022), 0.010, RUBBER, n=8)
    b.tube([c + V(0.10, 0.08, 0.07), c + V(0.13, 0.02, 0.14), c + V(0.06, -0.07, 0.10)], 0.014, RUBBER)
    b.on("grip")


def lamps(b):
    for x, r in ((-0.036, 0.024), (0.040, 0.021)):  # still unlike: one was replaced
        b.ring((x, -0.409, 2.335), (0, 1, 0), r + 0.004, 0.006, IRON, 16, 5)
        b.cyl((x, -0.404, 2.335), (x, -0.413, 2.335), r, LAMP, n=14, bevel=0.002)
    b.on("head")


def moss_patch(b, c, rx, ry, count, size, fall=0.0):
    """Cushions of moss scattered over a patch, a little down the sides if `fall`."""
    c = Vector(c)
    for _ in range(count):
        u, v = b.rng.uniform(-1, 1), b.rng.uniform(-1, 1)
        p = c + V(u * rx, v * ry, -fall * max(u * u, v * v) + b.rng.uniform(-0.006, 0.006))
        b.clump(p, size * b.rng.uniform(0.6, 1.3), MOSS, (1.0, 1.0, 0.45))


def strand(b, top, length, out):
    top, out = Vector(top), Vector(out).normalized()
    pts = [top, top + out * 0.025 + V(0, 0, -length * 0.3), top + out * 0.015 + V(0.012, 0, -length * 0.7),
           top + out * 0.02 + V(-0.008, 0, -length)]
    b.tube(pts, 0.0055, MOSS, n=4)
    for p in pts[1:]:
        b.clump(p, 0.020, MOSS, (1.0, 0.8, 0.9))


def nest(b, c):
    """Twigs laid round a hollow lined with straw, three eggs in it."""
    c = Vector(c)
    r = b.rng
    b.hull([c + V(math.cos(a) * q, math.sin(a) * q, z) for q, z in ((0.075, 0.0), (0.105, 0.035))
            for a in [k * math.pi / 5 for k in range(10)]], STRAW, 0.0)
    for i in range(110):
        a = r.uniform(0, 6.283)
        q = r.uniform(0.082, 0.135)
        z = r.uniform(0.008, 0.078) * (1.0 - (q - 0.082) * 4)
        p = c + V(math.cos(a) * q, math.sin(a) * q, z)
        t = V(-math.sin(a), math.cos(a), r.uniform(-0.35, 0.35)) + V(math.cos(a), math.sin(a), 0) * r.uniform(-0.4, 0.4)
        t.normalize()
        ln = r.uniform(0.035, 0.085)
        b.cyl(p - t * ln, p + t * ln, r.uniform(0.0035, 0.0065), WOOD if i % 3 else STRAW, r2=0.002, n=4)
    for dx, dy in ((-0.022, 0.012), (0.024, 0.018), (0.004, -0.024)):
        at = c + V(dx, dy, 0.052)
        b.hull([at + V(0.019 * math.cos(a) * math.cos(h), 0.019 * math.sin(a) * math.cos(h), 0.025 * math.sin(h))
                for h in (-1.2, -0.6, 0.0, 0.6, 1.2) for a in [k * math.pi / 4 for k in range(8)]], EGG, 0.0)


def age(b):
    """Thirty years out of doors."""
    # the right shoulder: the shield's guard is gone, its stub carries a mossy bed and a nest
    b.pin((-0.40, -0.20, 2.10), (0, 1, 0), 0.045, 0.06, IRON, 3)
    b.pin((0.40, -0.20, 2.10), (0, 1, 0), 0.045, 0.06, IRON, 3)
    b.box((-0.43, 0.03, 2.185), (0.22, 0.27, 0.028), IRON, 0.008)
    moss_patch(b, (-0.42, 0.04, 2.205), 0.13, 0.17, 46, 0.042, 0.035)
    nest(b, (-0.43, 0.03, 2.215))
    moss_patch(b, (-0.24, 0.12, 2.245), 0.10, 0.11, 18, 0.036, 0.015)
    for x, y, ln in ((-0.545, -0.08, 0.20), (-0.555, 0.05, 0.30), (-0.54, 0.13, 0.16), (-0.47, -0.135, 0.13)):
        strand(b, (x, y, 2.20), ln, (-1, 0 if y > -0.1 else -1, 0))
    moss_patch(b, (0.27, 0.14, 2.25), 0.09, 0.09, 12, 0.030, 0.012)
    for p, n in (((0.14, -0.232, 1.66), 9), ((-0.30, -0.262, 1.80), 7)):  # in the lee of the chest
        moss_patch(b, p, 0.07, 0.012, n, 0.026)
    for x in (-0.20, 0.13, 0.02):
        b.chips((x, -0.246, 1.76 + 0.5 * abs(x)), (0, -1, 0.15), (0.06, 0, 0), (0, 0, 0.09), 7, 0.032)
    for s in (-1, 1):
        b.chips((s * 0.425, 0.02, 1.93), (s, 0, 0), (0, 0.2, 0), (0, 0, 0.13), 10, 0.030)
    # where the shield hung: its two arms sawn off short, and the number still on the chest under them
    for side in (-1, 1):
        b.cyl((side * 0.21, -0.22, 1.90), (side * 0.21, -0.33, 1.90), 0.038, IRON, n=10, bevel=0.004)
        b.box((side * 0.21, -0.262, 1.90), (0.12, 0.02, 0.12), BLACK, 0.004)
        for dx in (-0.042, 0.042):
            for dz in (-0.042, 0.042):
                b.cyl((side * 0.21 + dx, -0.272, 1.90 + dz), (side * 0.21 + dx, -0.280, 1.90 + dz), 0.011, STEEL, n=6)
    b.number((0.0, -0.272, 1.83), (1, 0, 0), (0, 0, 1), "08", 0.085)
    b.on("torso")
    moss_patch(b, (-0.05, -0.23, 2.425), 0.055, 0.05, 9, 0.022, 0.012)
    b.on("head")
    for leg, s in (("L", 1), ("R", -1)):
        moss_patch(b, (s * 0.45, 0.02, 0.165), 0.10, 0.12, 10, 0.034, 0.04)
        b.clump((s * 0.56, -0.08, 0.05), 0.07, MUD2)
        b.on("foot." + leg)


def build():
    b = F.Build(NAME, seed=57)
    J, P = joints()
    FF.CELL = "pbr_painted_metal.dark"  # the cell on its back gives no light any more
    FF.hips(b)
    FF.torso(b)
    FF.head(b)
    lamps(b)
    FF.arm(b, "saw")
    FF.arm(b, "grip")
    bracket(b)
    grapple(b)
    FF.legs(b, FF.joints()[0])
    age(b)
    return b, J, P


# ---- clips ------------------------------------------------------------------------
class Till(FF.Feller):
    """The feller's arms by inverse kinematics; then the wrist kept as the pivot and the feet planted."""

    def pose(self, t):
        turns, offs = FF.Feller.pose(self, t)
        offs["grip"] = turns["grip"] @ CRADLE - CRADLE
        J = {k: Vector(v) for k, v in self.J.items()}
        Rb = turns["body"]
        at = J["body"] + offs.get("body", Vector())
        for upper, lower, foot in FF.LEG_BONES:
            hip0, knee0, ank0 = J[upper], J[lower], J[foot]
            hip = at + Rb @ (hip0 - J["body"])
            knee, end = A.two_bone(hip, ank0, (knee0 - hip0).length, (ank0 - knee0).length, Rb @ (knee0 - (hip0 + ank0) / 2))
            n0 = (knee0 - hip0).cross(ank0 - knee0).normalized()
            n1 = (knee - hip).cross(end - knee).normalized()
            Wu = A.turn_between(knee0 - hip0, n0, knee - hip, n1)
            Wl = A.turn_between(ank0 - knee0, n0, end - knee, n1)
            turns[upper] = Rb.inverted() @ Wu
            turns[lower] = Wu.inverted() @ Wl
            turns[foot] = Wl.inverted()
        return turns, offs


def rest(**over):
    p = FF.base_pose(body=(1, 0, 0, 0, 0, -0.04), torso=(10, 5, 0), head=(21, 24, 0),
                     saw_at=(-0.70, -0.12, 1.12), saw_dir=(52, -4, 0),
                     grip_at=(0.50, -0.58, 1.40), grip_dir=(-6, -14, 0))
    p.update(over)
    return p


def add(v, *d):
    return tuple(a + b for a, b in zip(v, d + (0,) * (len(v) - len(d))))


def idle(t):
    br = wave(t, 5.0)
    p = rest()
    p["body"] = add(p["body"], 0.3 * br, 0, 0, 0, 0, 0.012 * br)
    p["torso"] = add(p["torso"], 1.3 * br)
    p["head"] = add(p["head"], 1.5 * wave(t, 5.0, -0.2), 2.0 * wave(t, 5.0, 0.15), 2.5 * wave(t, 5.0, 0.35))
    p["grip_at"] = add(p["grip_at"], 0, 0.008 * wave(t, 5.0, 0.3), 0.018 * wave(t, 5.0, -0.12))
    p["grip_dir"] = add(p["grip_dir"], 1.5 * wave(t, 5.0, -0.3), 0, 4 * wave(t, 5.0, 0.2))
    p["saw_at"] = add(p["saw_at"], 0, 0, 0.012 * wave(t, 5.0, -0.1))
    return p


def talk(t):
    a, b = wave(t, 3.0), wave(t, 1.5, 0.1)  # both close on the loop
    p = rest()
    p["torso"] = add(p["torso"], -3 + 1.5 * b, 3 * a)
    p["head"] = (9 + 4 * b + 2 * wave(t, 1.0), 6 + 9 * a, 4 * wave(t, 3.0, 0.3))
    p["grip_at"] = add(p["grip_at"], 0.07 * a, -0.03 * b, 0.07 * wave(t, 3.0, -0.2))
    p["grip_dir"] = add(p["grip_dir"], -10 + 6 * b, 8 * a, 14 * wave(t, 3.0, -0.25))
    p["saw_at"] = add(p["saw_at"], 0, -0.03 * a, 0.02 * b)
    return p


def dig(t):
    # down into the soil, draw towards itself, lift a little, shake off, reach out again
    keys = lambda rows: F.track(t, rows)
    at = keys([(0.0, (0.42, -0.98, 0.64)), (0.55, (0.42, -0.98, 0.54), "s"), (0.90, (0.41, -0.86, 0.52)),
               (1.25, (0.40, -0.70, 0.53)), (1.70, (0.43, -0.82, 0.80)), (2.4, (0.42, -0.98, 0.64))])
    pitch = keys([(0.0, 36.0), (0.55, 50.0, "s"), (0.90, 44.0), (1.25, 34.0), (1.70, 16.0), (2.4, 36.0)])
    lean = keys([(0.0, 40.0), (0.55, 46.0), (1.25, 39.0), (1.70, 34.0), (2.4, 40.0)])
    low = keys([(0.0, -0.37), (0.55, -0.43), (1.25, -0.39), (1.70, -0.34), (2.4, -0.37)])
    shake = F.shudder(t, 1.70, 1.0, 5.0, 6.0)
    return rest(body=(9, 0, 0, 0, -0.03, low), torso=(lean, 6, 0),
                head=(0.3 * (lean - 40), 20, 3 * wave(t, 2.4)),
                saw_at=(-0.72, -0.52, 0.80 + 0.02 * wave(t, 2.4, 0.2)), saw_dir=(62, 4, 0), saw_el=(-1.0, 0.7, 0.1),
                grip_at=at, grip_dir=(pitch, -12, 10 * shake), grip_el=(1.0, 0.7, 0.2))


def look(t):
    up = rest(body=(-2, 0, 0, 0, 0.02, -0.02), torso=(-7, 0, 0), head=(-42, -4, 5),
              grip_at=(0.56, -0.46, 1.24), grip_dir=(12, -8, 0), saw_at=(-0.76, -0.08, 1.14))
    lead = rest(head=(-6, 8, 0), torso=(5, 2, 0))  # the head goes first
    later = up.copy()
    later["head"] = (-40, 10, -3)
    return FF.blend(t, [(0.0, rest()), (0.45, lead), (1.15, up), (1.95, later), (3.0, rest())])


def clips():
    Till.J = joints()[0]
    return [Till(n, length, fn, loop) for n, length, fn, loop in (
        ("Idle", 5.0, idle, True), ("Talk", 3.0, talk, True), ("Dig", 2.4, dig, True), ("Look", 3.0, look, False))]


def lows(rig, mesh, all_clips):
    """The lowest point of the grapple, the empty mount and the feet in every clip: nothing sinks deep."""
    names = [g.name for g in mesh.vertex_groups]
    by = {}
    for v in mesh.data.vertices:
        by.setdefault(names[v.groups[0].group], []).append(v.co.copy())
    for clip in all_clips:
        low = {}
        for f in range(0, clip.frames + 1, 2):
            F.set_pose(rig, *clip.pose(f / F.FPS))
            bpy.context.view_layer.update()
            for bone, label in (("grip", "grip"), ("saw", "mount"), ("foot.L", "footL"), ("foot.R", "footR")):
                M = rig.pose.bones[bone].matrix @ rig.data.bones[bone].matrix_local.inverted()
                z = min((M @ co).z for co in by[bone])
                low[label] = min(low.get(label, 9), z)
        print("TILL %-5s lowest" % clip.name, " ".join("%s %.3f" % kv for kv in low.items()))
    F.set_pose(rig, {}, {})


def main(prev, shown, want_stills):
    b, J, parent = build()
    b.bake_parts()
    ob = F.join(list(b.P.parts), NAME)
    rig = F.make_rig("TillRig", ob, J, parent)
    n = F.tri_count(ob.data)
    print("TILL triangles %d bones %d" % (n, len(J)))
    assert n < TRIS
    all_clips = clips()
    F.write_clips(rig, all_clips, [])
    lows(rig, ob, all_clips)
    path = os.path.join(F.MODELS, NAME + ".glb")
    F.export_skinned(path)
    print("TILL written %d bytes" % os.path.getsize(path))
    if prev:
        F.preview(rig, ob, [c for c in all_clips if not shown or c.name in shown], [], prev, (0, -0.35, 1.40), 3.7)
        if want_stills:
            F.set_pose(rig, *all_clips[0].pose(0.0))
            F.stills(ob, prev, "till", (0, -0.3, 1.35), 3.2, (900, 900))


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []

    def arg(name, default=None):
        return args[args.index(name) + 1] if name in args else default
    out = arg("--preview")
    main(os.path.abspath(out) if out else None, set(arg("--clips", "").split(",")) - {""}, "--stills" in args)
