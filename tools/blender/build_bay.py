"""The bay where bodies are mended (Vault, room 14): a throw lever and its cut line, a repair frame with an arm,
a locker with a door, a rack of spare limbs, a live cable hanging from the ceiling.

Run:  blender -b --factory-startup -P tools/blender/build_bay.py -- <out dir> [names...]     (project-authored, CC0)

All: origin at the bottom centre, front toward -Y (engine +Z), real metres. Moving parts are files of their own:
bay_lever_arm (origin on its axle: 0, 1.02, 0.115 from the lever's), bay_locker_door (origin on its hinge:
-0.42, 0, 0.23 from the locker's), bay_line_core and bay_lever_lamp (the game lights them; same origin as their model).
"""
import json
import math
import os
import sys

import bpy  # noqa: F401
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_kit as kit  # noqa: E402
import build_outdoor as bo  # noqa: E402
import build_items as it  # noqa: E402
from build_items import AMBER, BLACKPAINT, BRASS, COPPER, CREAM, ORANGE, R, WHITE, bolt, gear, piece, smooth_path, sweep  # noqa: E402
from build_outdoor import DARK, METAL, OLIVE, RUBBER, RUST, STEEL  # noqa: E402

V = Vector


def insulator(p, at, d, n=3, r=0.034):
    at, d = V(at), V(d)
    for k in range(n):
        p.lathe([(0, 0), (r * 0.85, 0), (r, 0.008), (r * 0.62, 0.018), (0, 0.018)], WHITE, d, at + d * (0.022 * k), 18)


def frayed(p, at, d, r=0.017, n=9):
    """The end of a cut cable: the sleeve stops, bare strands stand apart."""
    at, d = V(at), V(d).normalized()
    side = d.orthogonal().normalized()
    up = d.cross(side)
    p.cyl(at - d * 0.05, at, r * 0.72, COPPER, n=10)
    for k in range(n):
        a = 2 * math.pi * k / n + 0.3 * math.sin(k * 5)
        out = side * math.cos(a) + up * math.sin(a)
        ln = 0.050 + 0.022 * math.sin(k * 3.7)
        sweep(p, [at - d * 0.01 + out * r * 0.4, at + d * ln * 0.5 + out * r * 0.8, at + d * ln + out * r * (1.6 + 0.8 * math.sin(k * 2.1))], 0.0026, COPPER, 5)


def bay_lever():
    p = piece("bay_lever")
    p.hair = 0.0004
    p.box((0, 0, 0.03), (0.46, 0.40, 0.06), METAL, 0.010, 2)
    p.box((0, 0.02, 0.42), (0.20, 0.16, 0.74), DARK, 0.012, 2)
    p.box((0, 0, 0.98), (0.42, 0.24, 0.52), OLIVE, 0.022, 3)       # the box
    p.box((0, -0.123, 0.98), (0.34, 0.012, 0.44), STEEL, 0.006, 2)
    p.box((0, -0.130, 0.98), (0.10, 0.012, 0.40), DARK, 0.004, 1)  # the slot the arm runs in
    for s in (-1, 1):
        p.box((s * 0.085, -0.150, 0.98), (0.022, 0.05, 0.40), METAL, 0.005, 1)
        p.cyl((s * 0.085, -0.150, 1.02), (s * 0.115, -0.150, 1.02), 0.030, STEEL, n=18, bevel=0.004)
        insulator(p, (s * 0.13, -0.10, 1.26), (0, 0, 1), 3, 0.030)
        p.box((s * 0.13, -0.10, 1.335), (0.05, 0.05, 0.02), BRASS, 0.003, 1)
    for z in (0.80, 1.16):  # the two contacts
        for s in (-1, 1):
            p.box((s * 0.052, -0.150, z), (0.012, 0.055, 0.075), BRASS, 0.003, 1)
    for x in (-0.15, 0.15):
        for z in (0.79, 1.17):
            bolt(p, (x, -0.129, z), (0, -1, 0), 0.007, 0.002)
    for k in range(4):  # yellow and black at the foot
        p.box((-0.165 + 0.11 * k, -0.202, 0.03), (0.055, 0.006, 0.045), ORANGE if k % 2 == 0 else BLACKPAINT, 0.001, 1)
    p.lathe([(0.030, 0), (0.030, 0.012), (0.022, 0.018), (0.022, 0.004), (0, 0.004)], METAL, (0, -1, 0), (0.0, -0.129, 1.205), 22)
    return p.build()


def bay_lever_lamp():
    p = piece("bay_lever_lamp")
    p.lathe([(0.020, 0.004), (0.017, 0.016), (0.009, 0.022), (0, 0.023)], AMBER, (0, -1, 0), (0.0, -0.129, 1.205), 22)
    return p.build()


def bay_lever_arm():
    """Points straight out and up; the game turns it about x."""
    p = piece("bay_lever_arm")
    p.cyl((-0.074, 0, 0), (0.074, 0, 0), 0.022, STEEL, n=18, bevel=0.003)
    p.box((0, -0.02, 0.10), (0.030, 0.030, 0.26), STEEL, 0.006, 2)
    p.box((0, -0.02, 0.215), (0.050, 0.044, 0.030), BRASS, 0.005, 1)
    p.lathe([(0, 0), (0.024, 0.004), (0.030, 0.03), (0.030, 0.10), (0.024, 0.126), (0, 0.13)], it.RED, (0, 0, 1), (0, -0.02, 0.225), 20)
    return p.build()


def bay_line():
    """A line along a wall, a box torn open, and in it the two ends. The way in is at (0, 1.10)."""
    p = piece("bay_line")
    p.hair = 0.0004
    p.box((0, 0.14, 1.10), (0.62, 0.06, 0.62), METAL, 0.012, 2)
    for s in (-1, 1):
        p.box((s * 0.29, 0.02, 1.10), (0.035, 0.22, 0.60), OLIVE, 0.008, 2)
        p.box((0, 0.02, 1.10 + s * 0.29), (0.60, 0.22, 0.035), OLIVE, 0.008, 2)
        for x in (-0.24, 0.24):
            bolt(p, (x, 0.108, 1.10 + s * 0.24), (0, -1, 0), 0.009, 0.004)
    door = R("Z", 118) @ R("Y", 4)  # its door torn half off
    hinge = V((0.31, -0.09, 1.08))
    p.box(hinge + door @ V((-0.28, 0, 0)), (0.56, 0.020, 0.56), OLIVE, 0.006, 2, door)
    p.box(hinge + door @ V((-0.28, -0.013, 0.05)), (0.26, 0.004, 0.10), CREAM, 0.001, 1, door)
    for z in (-0.18, 0.18):
        p.cyl(hinge + V((0, 0, z - 0.04)), hinge + V((0, 0, z + 0.04)), 0.012, STEEL, n=10)
    # the line comes from the left in a pipe, leaves to the right
    for x0, x1 in ((-2.6, -0.29), (0.29, 1.05)):
        p.cyl((x0, 0.10, 1.10), (x1, 0.10, 1.10), 0.038, METAL, n=18, bevel=0.003)
        n = max(1, int(abs(x1 - x0) / 0.9))
        for k in range(n + 1):
            x = x0 + 0.09 + (x1 - x0 - 0.18) * k / n
            p.box((x, 0.135, 1.10), (0.05, 0.07, 0.13), STEEL, 0.005, 1)
            p.ring((x, 0.10, 1.10), (1, 0, 0), 0.041, 0.006, STEEL, 20, 6)
    sweep(p, smooth_path([(-0.29, 0.10, 1.10), (-0.20, 0.08, 1.12), (-0.13, 0.03, 1.18), (-0.095, 0.0, 1.16)], 6), 0.019, RUBBER, 10)
    frayed(p, (-0.095, 0.0, 1.16), (0.75, -0.35, -0.55))
    sweep(p, smooth_path([(0.29, 0.10, 1.10), (0.21, 0.09, 1.06), (0.14, 0.04, 1.00), (0.10, 0.01, 1.03)], 6), 0.019, RUBBER, 10)
    frayed(p, (0.10, 0.01, 1.03), (-0.7, -0.35, 0.62))
    for s in (-1, 1):
        insulator(p, (s * 0.20, 0.10, 0.90), (0, -1, 0), 3, 0.028)
        p.box((s * 0.20, 0.05, 0.90), (0.03, 0.05, 0.05), BRASS, 0.003, 1)
    return p.build()


def bay_line_core():
    """What burns between the ends once somebody holds them."""
    p = piece("bay_line_core")
    p.lathe([(0, -0.055), (0.022, -0.035), (0.030, 0.0), (0.022, 0.035), (0, 0.055)], AMBER, (0.75, -0.2, -0.5), (0.005, -0.015, 1.095), 16)
    return p.build()


def bay_cradle():
    """The repair frame: a foot, two posts, a yoke at 2.1 m the body hangs in, and an arm folded over it."""
    p = piece("bay_cradle")
    p.hair = 0.0006
    p.box((0, 0.05, 0.05), (1.30, 1.05, 0.10), METAL, 0.015, 2)
    p.box((0, 0.05, 0.106), (1.08, 0.86, 0.014), RUBBER, 0.004, 1)
    for s in (-1, 1):
        p.box((s * 0.56, 0.42, 1.18), (0.12, 0.14, 2.16), OLIVE, 0.016, 2)
        p.box((s * 0.56, 0.345, 1.30), (0.05, 0.012, 1.60), DARK, 0.002, 1)
        p.box((s * 0.56, 0.16, 2.20), (0.10, 0.62, 0.09), OLIVE, 0.014, 2)
        p.cyl((s * 0.56, -0.10, 2.20), (s * 0.30, -0.10, 2.20), 0.034, STEEL, n=16, bevel=0.004)
        # clamps for the shoulders, open
        c = V((s * 0.30, -0.10, 2.20))
        p.cyl(c, c + V((0, 0, -0.42)), 0.020, STEEL, n=12)
        for t in (-1, 1):
            sweep(p, smooth_path([c + V((0, 0, -0.42)), c + V((0, t * 0.09, -0.47)), c + V((0, t * 0.11, -0.56)), c + V((0, t * 0.06, -0.63))], 5), 0.013, ORANGE, 8)
        for k in range(3):
            p.ring(c + V((0, 0, -0.06 - 0.05 * k)), (0, 0, 1), 0.027, 0.005, BRASS, 14, 5)
    p.box((0, 0.42, 2.30), (1.36, 0.16, 0.14), OLIVE, 0.018, 2)
    for k in range(9):
        p.box((-0.52 + 0.13 * k, 0.335, 2.30), (0.065, 0.006, 0.05), ORANGE if k % 2 == 0 else BLACKPAINT, 0.001, 1, R("Y", 24))
    # the arm: from the right post, elbow high, its hand of small tools over the breast
    j = [V((0.56, 0.32, 1.78)), V((0.74, -0.18, 2.02)), V((0.46, -0.62, 1.70)), V((0.22, -0.56, 1.50))]
    for a, b, w in ((j[0], j[1], 0.050), (j[1], j[2], 0.040), (j[2], j[3], 0.028)):
        p.cyl(a, b, w, CREAM, n=16, bevel=0.006)
    for q, w in ((j[0], 0.075), (j[1], 0.066), (j[2], 0.054)):
        p.cyl(q - V((0.075, 0, 0)), q + V((0.075, 0, 0)), w, METAL, n=20, bevel=0.008)
        p.cyl(q - V((0.082, 0, 0)), q + V((0.082, 0, 0)), w * 0.45, BRASS, n=14, bevel=0.003)
    sweep(p, smooth_path([j[0] + V((-0.04, 0.0, 0.08)), j[1] + V((-0.06, 0.05, 0.16)), j[1] + V((-0.10, -0.16, 0.10)), j[2] + V((-0.05, 0.02, 0.11)), j[3] + V((0.0, 0.0, 0.05))], 6), 0.011, RUBBER, 8)
    d = (j[3] - j[2]).normalized()
    for k in range(3):
        a = 2 * math.pi * k / 3
        o = V((math.cos(a) * 0.035, math.sin(a) * 0.035, 0))
        p.cyl(j[3] + o, j[3] + o * 1.4 + d * (0.10 + 0.03 * k), 0.008 - 0.0015 * k, STEEL, n=8)
    gear(p, j[3] - V((0, 0, 0.012)), 0.052, 14, 0.018, STEEL)
    # a panel beside it, dead
    p.box((-0.60, 0.30, 1.36), (0.05, 0.10, 0.40), METAL, 0.008, 2)
    p.box((-0.60, 0.235, 1.40), (0.17, 0.040, 0.24), DARK, 0.008, 2)
    for z in (1.31, 1.335):
        p.box((-0.60, 0.212, z), (0.11, 0.004, 0.008), CREAM, 0.0)
    return p.build()


def bay_locker():
    p = piece("bay_locker")
    w, d, h = 0.90, 0.46, 1.86
    p.box((0, d / 2 - 0.012, h / 2), (w, 0.024, h), OLIVE, 0.006, 1)
    for s in (-1, 1):
        p.box((s * (w / 2 - 0.012), 0, h / 2), (0.024, d, h), OLIVE, 0.006, 2)
    for z in (0.05, 0.62, 1.20, h - 0.012):
        p.box((0, 0, z), (w - 0.04, d - 0.03, 0.022), OLIVE if z in (0.05, h - 0.012) else STEEL, 0.004, 1)
    p.box((0, 0, 0.02), (w - 0.02, d - 0.04, 0.04), DARK, 0.004, 1)
    # what somebody left on the shelves: a rag, a tin, a hand
    p.box((-0.25, 0.02, 1.235), (0.22, 0.16, 0.05), it.CLOTH, 0.018, 3, R("Z", 12))
    p.cyl((0.24, 0.05, 1.211), (0.24, 0.05, 1.36), 0.050, CREAM, n=22, bevel=0.005)
    for k in range(4):
        p.cyl((-0.10 + 0.032 * k, -0.02, 0.655), (-0.10 + 0.032 * k, -0.15 + 0.008 * abs(k - 1), 0.668), 0.011, METAL, n=8, bevel=0.002)
    p.box((-0.05, 0.05, 0.66), (0.13, 0.13, 0.045), ORANGE, 0.012, 2)
    return p.build()


def bay_locker_door():
    p = piece("bay_locker_door")
    w, h = 0.86, 1.78
    p.box((w / 2 - 0.005, 0, 0.93), (w, 0.022, h), OLIVE, 0.006, 2)
    for k in range(5):
        p.box((w / 2, -0.013, 1.52 + 0.04 * k), (0.42, 0.006, 0.014), DARK, 0.0)
        p.box((w / 2, -0.013, 0.20 + 0.04 * k), (0.42, 0.006, 0.014), DARK, 0.0)
    p.box((w - 0.07, -0.028, 0.98), (0.030, 0.034, 0.20), STEEL, 0.007, 2)
    p.box((w / 2, -0.0125, 1.26), (0.20, 0.004, 0.09), CREAM, 0.001, 1)
    for z in (0.25, 0.93, 1.61):
        p.cyl((-0.005, 0.0, z - 0.05), (-0.005, 0.0, z + 0.05), 0.012, STEEL, n=10)
    return p.build()


def _hand(p, at, rot, mat):
    at = V(at)
    p.box(at, (0.11, 0.055, 0.12), mat, 0.012, 2, rot)
    for k in range(4):
        a = at + rot @ V((-0.040 + 0.027 * k, 0, 0.06))
        b = a + rot @ V((0, -0.006, 0.055))
        p.cyl(a, b, 0.0105, METAL, n=8, bevel=0.002)
        p.cyl(b, b + rot @ V((0, -0.026, 0.040)), 0.009, METAL, n=8, bevel=0.002)


def bay_rack():
    """Spare limbs on hooks, 1.9 m wide, against a wall."""
    p = piece("bay_rack")
    for s in (-1, 1):
        p.box((s * 0.92, 0.10, 0.96), (0.05, 0.09, 1.92), METAL, 0.008, 2)
        p.box((s * 0.92, -0.02, 0.03), (0.07, 0.40, 0.06), METAL, 0.010, 1)
    for z in (0.72, 1.24, 1.86):
        p.box((0, 0.10, z), (1.90, 0.045, 0.05), STEEL, 0.006, 1)
    p.box((0, -0.02, 0.36), (1.78, 0.34, 0.025), STEEL, 0.004, 1)
    for i, x in enumerate((-0.74, -0.44, -0.14, 0.18, 0.50, 0.78)):  # arms, hanging hand down; one hook is empty
        p.cyl((x, 0.10, 1.86), (x, -0.06, 1.88), 0.009, STEEL, n=8)
        if i == 3:
            continue
        mat = ORANGE if i % 2 == 0 else CREAM
        z = 1.80 - 0.02 * (i % 3)
        p.cyl((x, -0.04, z), (x, -0.04, z - 0.07), 0.052, METAL, n=18, bevel=0.008)
        p.cyl((x, -0.04, z - 0.07), (x, -0.035, z - 0.34), 0.038, mat, n=16, bevel=0.008)
        p.cyl((x - 0.05, -0.035, z - 0.37), (x + 0.05, -0.035, z - 0.37), 0.042, METAL, n=18, bevel=0.006)
        p.cyl((x, -0.035, z - 0.40), (x, -0.045, z - 0.62), 0.032, mat, n=16, bevel=0.008)
        _hand(p, (x, -0.045, z - 0.70), R("X", 180) @ R("Z", 12 * math.sin(i * 2.3)), METAL)
    for i, x in enumerate((-0.66, -0.30, 0.12, 0.52)):  # feet and shins below
        z = 0.372
        p.box((x, -0.05, z + 0.035), (0.12, 0.24, 0.07), DARK if i % 2 else METAL, 0.014, 2, R("Z", 9 * math.sin(i * 1.7)))
        p.cyl((x, 0.0, z + 0.06), (x + 0.02 * (i % 2), 0.02, z + 0.30), 0.036, ORANGE if i % 2 else CREAM, n=14, bevel=0.006)
    return p.build()


def bay_cable():
    """Torn out of the ceiling (origin on the floor under its end; it comes down from 4.6 m)."""
    p = piece("bay_cable")
    path = smooth_path([(0.55, 0.30, 4.66), (0.50, 0.28, 4.10), (0.62, 0.20, 3.30), (0.52, 0.16, 2.40), (0.30, 0.10, 1.55), (0.06, 0.02, 0.98), (-0.02, 0.0, 0.72)], 9)
    sweep(p, path, 0.030, RUBBER, 12)
    for k in (8, 17, 26, 34):
        a, b = path[k], path[k + 1]
        p.ring((a + b) / 2, (b - a), 0.033, 0.006, STEEL, 14, 5)
    frayed(p, path[-1], path[-1] - path[-2], 0.026, 13)
    p.box((0.55, 0.30, 4.60), (0.50, 0.34, 0.10), RUST, 0.010, 1, R("X", 7) @ R("Y", -5))
    # where it has burnt the floor again and again
    for k in range(7):
        a = k * 0.9
        p.cyl((0.07 * math.cos(a), 0.05 * math.sin(a), 0.0), (0.07 * math.cos(a), 0.05 * math.sin(a), 0.003 + 0.0006 * k), 0.20 + 0.05 * math.sin(k * 2.1), DARK, n=18)
    return p.build()


ALL = {f.__name__: f for f in (bay_lever, bay_lever_lamp, bay_lever_arm, bay_line, bay_line_core, bay_cradle, bay_locker, bay_locker_door, bay_rack, bay_cable)}


def main(out, names):
    os.makedirs(out, exist_ok=True)
    for name in names or ALL:
        bo.reset()
        ob = ALL[name]()
        kit.export(ob, os.path.join(out, name + ".glb"))
        ob.data.calc_loop_triangles()
        lo = [min(v.co[i] for v in ob.data.vertices) for i in range(3)]
        hi = [max(v.co[i] for v in ob.data.vertices) for i in range(3)]
        print("OUT", json.dumps([name, len(ob.data.loop_triangles), "x %.3f..%.3f" % (lo[0], hi[0]), "up %.3f..%.3f" % (lo[2], hi[2]),
                                 "front %.3f..%.3f" % (-hi[1], -lo[1])]), flush=True)


if __name__ == "__main__" and "--" in sys.argv:
    argv = sys.argv[sys.argv.index("--") + 1:]
    main(argv[0], argv[1:])
