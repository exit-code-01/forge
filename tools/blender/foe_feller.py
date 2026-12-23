"""The feller: the big one. It walks on two legs behind a front shield, carries a bar saw on its
right arm and a log grapple on its left, and keeps its power cell on its back.

The arms are solved here: a clip says where each wrist is and how the tool points, so the saw's
sweep is a truly flat arc and the blow lands where the game says it does."""
import math

from foe_kit import *  # noqa: F401,F403
import body_anim as A

NAME = "foe_feller"
TRIS = 28000
LEGS = ("L", "R")
CELL = "foe_cell"
kit.MATS.update({CELL: ((0.35, 0.9, 0.95), 0.3, 0.0, 1.0, (0.25, 0.85, 0.95))})

TORSO = V(0, 0.02, 1.42)
SHOULDER = {"saw": V(-0.56, 0.03, 2.05), "grip": V(0.56, 0.03, 2.05)}
ELBOW = {"saw": V(-0.70, 0.03, 1.52), "grip": V(0.72, 0.03, 1.52)}
WRIST = {"saw": V(-0.74, -0.33, 1.22), "grip": V(0.76, -0.33, 1.22)}
SKIN = V(-1, 0, 0)


def joints():
    J = {"root": (0, 0, 0), "body": (0, 0.03, 1.24), "torso": tuple(TORSO), "head": (0, -0.20, 2.20),
         "plate": (0, -0.34, 1.82), "saw": tuple(WRIST["saw"]), "grip": tuple(WRIST["grip"])}
    P = {"body": "root", "torso": "body", "head": "torso", "plate": "torso"}
    for arm in ("saw", "grip"):
        J["arm_%s.1" % arm] = tuple(SHOULDER[arm])
        J["arm_%s.2" % arm] = tuple(ELBOW[arm])
        P.update({"arm_%s.1" % arm: "torso", "arm_%s.2" % arm: "arm_%s.1" % arm, arm: "arm_%s.2" % arm})
    for leg in LEGS:
        s = 1 if leg == "L" else -1
        hip = V(s * 0.30, 0.05, 1.19)
        ank = V(s * 0.45, 0.03, 0.21)
        u = (ank - hip).normalized()
        pole = V(s * 0.22, -1.0, 0.0)
        pole = (pole - u * pole.dot(u)).normalized()
        h = math.sqrt(0.62 ** 2 - ((ank - hip).length / 2) ** 2)
        J.update({"upper." + leg: tuple(hip), "lower." + leg: tuple((hip + ank) / 2 + pole * h),
                  "foot." + leg: tuple(ank)})
        P.update({"upper." + leg: "body", "lower." + leg: "upper." + leg, "foot." + leg: "lower." + leg})
    return J, P


LEG_BONES = [("upper." + s, "lower." + s, "foot." + s) for s in LEGS]


# ---- mesh -------------------------------------------------------------------------
def sym(pts):
    """Both halves of a list of (x, y, z) with x >= 0."""
    return [(s * x, y, z) for s in (-1, 1) for x, y, z in pts]


def hips(b):
    b.hull(sym([(0.21, -0.14, 1.13), (0.21, 0.19, 1.13), (0.26, -0.11, 1.30), (0.26, 0.17, 1.30),
                (0.12, -0.19, 1.20), (0.14, 0.02, 1.06)]), BLACK, 0.022)
    b.cyl((-0.34, 0.05, 1.19), (0.34, 0.05, 1.19), 0.080, IRON, n=16, bevel=0.008)
    b.hull(sym([(0.11, -0.215, 1.13), (0.13, -0.20, 1.285), (0.09, -0.17, 1.30), (0.08, -0.19, 1.11)]), ORANGE, 0.012)
    b.box((0, -0.214, 1.20), (0.19, 0.022, 0.075), HAZ, 0.004)
    b.chips((0, -0.212, 1.265), (0, -1, 0.1), (0.11, 0, 0), (0, 0, 0.025), 6, 0.016)
    b.cyl((0, 0.03, 1.28), (0, 0.03, 1.40), 0.19, IRON, n=24, bevel=0.008)  # the slew ring
    for k in range(14):
        a = k * 2 * math.pi / 14
        b.cyl((math.cos(a) * 0.205, 0.03 + math.sin(a) * 0.205, 1.30), (math.cos(a) * 0.205, 0.03 + math.sin(a) * 0.205, 1.33),
              0.014, STEEL, n=6)
    for s in (-1, 1):
        b.tube([(s * 0.12, 0.19, 1.22), (s * 0.20, 0.27, 1.14), (s * 0.29, 0.17, 1.12), (s * 0.31, 0.10, 1.17)], 0.022, RUBBER)
        b.clump((s * 0.17, 0.19, 1.12), 0.06, MUD2, (0.9, 0.6, 0.7))
    b.on("body")


def torso(b):
    # waist and chest casting, olive; an orange engine cover behind
    b.cyl((0, 0.03, 1.40), (0, 0.03, 1.52), 0.17, BLACK, n=20, bevel=0.01)
    b.hull(sym([(0.22, -0.20, 1.50), (0.22, 0.25, 1.50), (0.40, -0.27, 1.82), (0.43, 0.30, 1.82),
                (0.41, -0.22, 2.12), (0.40, 0.27, 2.14), (0.24, -0.14, 2.24), (0.25, 0.20, 2.25)]), OLIVE, 0.035)
    for s in (-1, 1):
        x = s * 0.435
        b.box((x, 0.07, 1.82), (0.02, 0.30, 0.30), BLACK, 0.006)  # side hatch
        for k in range(5):
            b.box((x + s * 0.012, 0.07, 1.72 + k * 0.05), (0.014, 0.24, 0.022), IRON, 0.003)
        b.chips((s * 0.42, 0.06, 2.01), (s, 0, 0.1), (0, 0.19, 0), (0, 0, 0.07), 7, 0.022)
        b.pin((s * 0.47, 0.03, 2.05), (1, 0, 0), 0.125, 0.14, BLACK, 5)  # shoulder drum
        b.tube([(s * 0.25, 0.27, 2.05), (s * 0.37, 0.34, 2.17), (s * 0.50, 0.16, 2.19), (s * 0.60, 0.07, 2.02)], 0.024, RUBBER)
        b.tube([(s * 0.20, 0.30, 1.62), (s * 0.40, 0.36, 1.66), (s * 0.46, 0.17, 1.86), (s * 0.52, 0.09, 1.98)], 0.018, RUBBER)
    b.number((0.4470, 0.07, 1.82 + 0.20), (0, 1, 0), (0, 0, 1), "08", 0.105)
    b.number((-0.4470, 0.07, 1.82 + 0.20), (0, -1, 0), (0, 0, 1), "08", 0.105)
    # the back: the cell in its cage, under a hood
    b.hull(sym([(0.27, 0.27, 1.60), (0.27, 0.27, 2.10), (0.24, 0.37, 1.62), (0.24, 0.37, 2.08)]), BLACK, 0.015)
    b.cyl((0, 0.425, 1.69), (0, 0.425, 2.01), 0.095, CELL, n=18, bevel=0.012)
    for z in (1.675, 2.025):
        b.cyl((0, 0.425, z - 0.04), (0, 0.425, z + 0.04), 0.125, ORANGE, n=18, bevel=0.012)
        b.box((0, 0.375, z), (0.17, 0.08, 0.06), IRON, 0.008)
    b.ring((0, 0.425, 1.85), (0, 0, 1), 0.108, 0.011, IRON, 20, 6)
    for a in (-58, 0, 58):  # guard bars, open enough to strike between
        d = V(math.sin(math.radians(a)), math.cos(math.radians(a)), 0) * 0.150
        b.cyl(V(0, 0.425, 1.69) + d, V(0, 0.425, 2.01) + d, 0.012, IRON, n=8)
    b.box((0, 0.40, 2.12), (0.46, 0.20, 0.045), HAZ, 0.008, r=Matrix.Rotation(math.radians(-14), 3, "X"))
    b.box((0, 0.36, 1.56), (0.46, 0.16, 0.05), HAZ, 0.008)
    # two stacks, rusted through at the lip
    for s in (-1, 1):
        b.tube([(s * 0.24, 0.20, 2.18), (s * 0.30, 0.27, 2.34), (s * 0.31, 0.28, 2.50)], 0.052, RUST, n=10)
        b.cyl((s * 0.31, 0.28, 2.46), (s * 0.31, 0.281, 2.585), 0.064, IRON, n=14, bevel=0.006)
        b.cyl((s * 0.31, 0.281, 2.583), (s * 0.31, 0.281, 2.590), 0.046, BLACK, n=14)
        b.ring((s * 0.27, 0.235, 2.26), (s * 0.4, 0.45, 1), 0.056, 0.010, IRON, 14, 5)
    for s in (-1, 1):  # grab rails on the roof
        b.tube([(s * 0.14, -0.08, 2.23), (s * 0.15, -0.06, 2.31), (s * 0.155, 0.11, 2.31), (s * 0.16, 0.14, 2.24)], 0.014, IRON)
    b.sawdust((0, 0.06, 2.252), 0.20, 0.15, 22, 0.014)
    b.on("torso")


def head(b):
    c = V(0, -0.25, 2.34)
    b.cyl((0, -0.17, 2.17), (0, -0.215, 2.30), 0.065, BLACK, n=14, bevel=0.006)
    for z in (2.215, 2.255):
        b.ring((0, -0.19 - (z - 2.215) * 0.34, z), (0, -0.34, 1), 0.066, 0.012, RUBBER, 16, 6)
    b.hull(sym([(0.115, -0.15, 2.29), (0.10, -0.16, 2.42), (0.14, -0.30, 2.28), (0.12, -0.31, 2.40),
                (0.07, -0.385, 2.30), (0.06, -0.38, 2.37)]), ORANGE, 0.018)
    b.box((0, -0.378, 2.335), (0.135, 0.022, 0.052), BLACK, 0.004)
    for x in (-0.036, 0.040):  # two unlike lenses: one was replaced
        r = 0.022 if x < 0 else 0.017
        b.cyl((x, -0.385, 2.335), (x, -0.402, 2.335), r + 0.006, IRON, n=12, bevel=0.002)
        b.cyl((x, -0.400, 2.335), (x, -0.406, 2.335), r, LENS, n=12)
    b.hull(sym([(0.125, -0.28, 2.42), (0.085, -0.415, 2.385), (0.125, -0.28, 2.40), (0.085, -0.415, 2.37)]), BLACK, 0.004)
    b.cyl((0.095, -0.17, 2.40), (0.105, -0.13, 2.53), 0.008, IRON, n=6)
    b.chips(c + V(0.135, 0.01, 0.0), (1, -0.1, 0), (0, 0.06, 0), (0, 0, 0.04), 4, 0.014)
    b.on("head")


def plate(b):
    """The front shield: three thick slabs and two shoulder guards, scarred bright."""
    b.hull(sym([(0.335, -0.365, 1.63), (0.335, -0.315, 1.63), (0.40, -0.385, 2.05), (0.40, -0.33, 2.05),
                (0.16, -0.43, 1.66), (0.18, -0.45, 2.06)]), OLIVE, 0.016)
    b.hull(sym([(0.18, -0.452, 2.075), (0.19, -0.40, 2.085), (0.13, -0.385, 2.16), (0.14, -0.335, 2.165),
                (0.38, -0.385, 2.075), (0.34, -0.30, 2.15)]), ORANGE, 0.012)
    b.hull(sym([(0.30, -0.36, 1.615), (0.30, -0.31, 1.615), (0.19, -0.35, 1.47), (0.19, -0.30, 1.47),
                (0.14, -0.43, 1.645)]), BLACK, 0.012)
    b.box((0, -0.437, 1.66), (0.34, 0.028, 0.085), HAZ, 0.005)
    for s in (-1, 1):
        b.tube([(s * 0.20, -0.30, 1.90), (s * 0.20, -0.38, 1.90)], 0.035, IRON, n=8)
        for z in (1.74, 1.88, 2.00):
            b.cyl((s * 0.30, -0.40, z), (s * 0.30, -0.432, z), 0.020, STEEL, n=8, bevel=0.003)
        # shoulder guards: a bent sheet over the joint
        b.hull([(s * x, y, z) for x, y, z in (
            (0.36, -0.21, 2.20), (0.36, 0.20, 2.22), (0.58, -0.17, 2.245), (0.58, 0.19, 2.26),
            (0.60, -0.17, 2.21), (0.60, 0.19, 2.22), (0.36, -0.20, 2.17), (0.36, 0.19, 2.19))], ORANGE, 0.012)
        b.hull([(s * x, y, z) for x, y, z in (
            (0.57, -0.17, 2.245), (0.57, 0.19, 2.26), (0.685, -0.15, 2.115), (0.685, 0.17, 2.13),
            (0.655, -0.15, 2.09), (0.655, 0.17, 2.105), (0.56, -0.17, 2.20), (0.56, 0.19, 2.215))], OLIVE, 0.012)
        b.tube([(s * 0.36, -0.21, 2.19), (s * 0.37, -0.34, 2.10)], 0.026, IRON, n=8)
        b.chips((s * 0.48, -0.01, 2.243), (s * 0.12, 0, 1), (0.09, 0, 0), (0, 0.17, 0), 7, 0.018)
        b.chips((s * 0.27, -0.425, 1.86), (s * 0.3, -1, 0), (0.07, s * 0.014, 0), (0, 0, 0.17), 8, 0.022)
    b.number((0.06, -0.4525, 1.93), (1, 0, 0), (0, 0, 1), "08", 0.13)
    # old gouges across the middle
    for i, (x, z, a) in enumerate(((-0.07, 1.80, 0.5), (-0.03, 1.775, 0.5), (0.09, 2.02, -0.3))):
        b.chip((x, -0.447 - i * 0.0004, z), (0, -1, 0), 0.028, STEEL, (3.2, 0.22))
    b.on("plate")


def arm(b, which):
    s = -1 if which == "saw" else 1
    sh, el, wr = SHOULDER[which], ELBOW[which], WRIST[which]
    u1, u2 = (el - sh).normalized(), (wr - el).normalized()
    side = V(1, 0, 0)
    one, two = "arm_%s.1" % which, "arm_%s.2" % which
    b.pin(sh + V(s * 0.04, 0, 0), side, 0.095, 0.13, IRON, 5)
    b.beam(sh, el, side, 0.115, 0.135, OLIVE, 0.016, w2=0.095, d2=0.11)
    b.beam(sh.lerp(el, 0.18) + V(s * 0.062, 0, 0), sh.lerp(el, 0.82) + V(s * 0.056, 0, 0), side, 0.018, 0.155, ORANGE, 0.005,
           d2=0.13)
    b.chips(sh.lerp(el, 0.5) + V(s * 0.072, 0, 0), (s, 0, 0.2), u1 * 0.15, V(0, 0.06, 0), 7, 0.018)
    back = u1.cross(side).normalized()
    if back.y < 0:
        back = -back
    b.ram(sh + back * 0.14 + u1 * 0.02, el + back * 0.125 - u1 * 0.02, 0.042)
    b.beam(el - u1 * 0.04, el + back * 0.135 - u1 * 0.02, side, 0.08, 0.06, BLACK, 0.008, d2=0.045)
    b.on(one)
    b.pin(el, side, 0.082, 0.15, BLACK, 5)
    b.hull([el + V(i * 0.045, 0, 0) + q for i in (-1, 1) for q in
            (V(0, 0.04, 0), V(0, 0.155, 0.02), V(0, 0.01, -0.06), u2 * 0.16)], IRON, 0.008)
    b.beam(el, el.lerp(wr, 0.82), side, 0.105, 0.115, ORANGE, 0.014, w2=0.09, d2=0.095)
    b.ram(el + V(0, -0.02, 0.125), wr + V(0, 0.02, 0.105), 0.030)
    b.cyl(el.lerp(wr, 0.76), el.lerp(wr, 0.86), 0.078, IRON, n=14, bevel=0.008)
    for t in (-1, 1):
        b.tube([el + V(t * 0.062, 0.05, 0.02), el.lerp(wr, 0.35) + V(t * 0.075, 0.035, 0.05),
                el.lerp(wr, 0.75) + V(t * 0.06, 0.02, 0.08), wr + V(t * 0.055, 0.04, 0.085)], 0.014, RUBBER)
    b.chips(el.lerp(wr, 0.45) + V(s * 0.054, 0, 0), (s, 0, 0), u2 * 0.13, V(0, 0, 0.035), 5, 0.015)
    b.on(two)


def saw(b):
    """A gearbox, a 1.1 m bar lying flat, and the chain round it."""
    w = WRIST["saw"]
    x, z = w.x, w.z
    b.cyl(w + V(0, 0.06, 0), w + V(0, -0.02, 0), 0.075, BLACK, n=14, bevel=0.006)
    b.hull([(x + dx, w.y + dy, z + dz) for dx, dy, dz in (
        (-0.14, -0.02, -0.06), (0.11, -0.02, -0.06), (-0.14, -0.02, 0.09), (0.11, -0.02, 0.09),
        (-0.11, -0.24, -0.05), (0.09, -0.24, -0.05), (-0.11, -0.22, 0.065), (0.09, -0.22, 0.065))], ORANGE, 0.022)
    b.cyl((x - 0.02, w.y - 0.12, z + 0.07), (x - 0.02, w.y - 0.12, z + 0.14), 0.062, IRON, n=16, bevel=0.01)  # the motor
    b.cyl((x - 0.02, w.y - 0.12, z + 0.135), (x - 0.02, w.y - 0.12, z + 0.165), 0.028, STEEL, n=8)
    b.box((x, w.y - 0.236, z + 0.005), (0.17, 0.022, 0.105), HAZ, 0.004)
    b.chips((x - 0.13, w.y - 0.12, z + 0.01), (-1, 0.1, 0), (0, 0.09, 0), (0, 0, 0.05), 6, 0.018)
    b.tube([(x - 0.11, w.y + 0.01, z + 0.06), (x - 0.10, w.y - 0.02, z + 0.17), (x - 0.04, w.y - 0.09, z + 0.155)], 0.016, RUBBER)
    # the bar
    y0, y1 = w.y - 0.20, w.y - 1.25
    half = 0.105
    outline = [(x - half, y0), (x + half, y0), (x + half * 0.86, y1 + 0.07)]
    outline += [(x + half * 0.86 * math.cos(a), y1 + 0.07 - 0.085 * math.sin(a))
                for a in [math.pi * k / 7 for k in range(1, 7)]]
    outline += [(x - half * 0.86, y1 + 0.07)]
    b.plate(outline, z - 0.014, z + 0.014, IRON, 0.004)
    for t in (-1, 1):
        b.box((x + t * 0.030, (y0 + y1) / 2 - 0.05, z), (0.014, 0.74, 0.033), STEEL, 0.002)
    for k in range(3):
        b.cyl((x, y0 - 0.09 - k * 0.07, z - 0.022), (x, y0 - 0.09 - k * 0.07, z + 0.022), 0.017, STEEL, n=8)
    b.cyl((x, y1 + 0.075, z - 0.020), (x, y1 + 0.075, z + 0.020), 0.030, BLACK, n=10)
    # the chain: links and hooked cutters all round
    path = []
    n = 22
    for i in range(n):
        path.append((V(x + half - (half * 0.14) * i / n, y0 + (y1 + 0.07 - y0) * i / n, z), V(1, 0, 0)))
    for i in range(8):
        a = math.pi * i / 7
        path.append((V(x + half * 0.86 * math.cos(a), y1 + 0.07 - 0.085 * math.sin(a), z), V(math.cos(a), -math.sin(a), 0)))
    for i in range(1, n):
        path.append((V(x - half * 0.86 - (half * 0.14) * i / n, y1 + 0.07 + (y0 - y1 - 0.07) * i / n, z), V(-1, 0, 0)))
    for i, (p, out) in enumerate(path):
        along = out.cross(V(0, 0, 1))
        b.hull([p + along * t * 0.022 + V(0, 0, h) for t in (-1, 1) for h in (-0.010, 0.010)]
               + [p + out * 0.016 + along * t * 0.018 + V(0, 0, h) for t in (-1, 1) for h in (-0.008, 0.008)], BLACK, 0.0)
        if i % 2 == 0:  # a cutter
            up = 1 if i % 4 == 0 else -1
            b.hull([p + out * 0.014 - along * 0.020, p + out * 0.014 + along * 0.016,
                    p + out * 0.052 - along * 0.014 + V(0, 0, up * 0.012), p + out * 0.014 + V(0, 0, up * 0.022),
                    p + out * 0.014 - V(0, 0, up * 0.006)], STEEL, 0.0)
    # the lit edge: along the top of the bar
    b.box((x, y0 - 0.66, z + 0.0185), (0.020, 0.60, 0.009), GLOW, 0.001)
    b.sawdust((x, y0 - 0.20, z + 0.017), 0.06, 0.16, 14, 0.012)
    b.sawdust((x - 0.02, w.y - 0.10, z + 0.092), 0.08, 0.09, 10, 0.012)
    b.on("saw")


def grapple(b):
    w = WRIST["grip"]
    x = w.x
    b.cyl(w + V(0, 0.06, 0), w + V(0, -0.05, 0), 0.078, BLACK, n=14, bevel=0.006)
    c = w + V(0, -0.15, 0)
    b.cyl(c + V(-0.14, 0, 0), c + V(0.14, 0, 0), 0.085, IRON, n=16, bevel=0.01)  # rotator
    b.hull([(x + dx, c.y + dy, c.z + dz) for dx in (-0.11, 0.11) for dy, dz in
            ((0.05, 0.07), (-0.07, 0.07), (0.07, -0.02), (-0.11, 0.0))], ORANGE, 0.016)
    # three curved tines: two above, one below, closing on nothing
    for dx, up, z0 in ((-0.105, 1, 0.055), (0.105, 1, 0.055), (0.0, -1, -0.055)):
        pts = [V(0, -0.02, z0), V(0, -0.19, z0 + up * 0.10), V(0, -0.37, z0 + up * 0.09), V(0, -0.49, z0 - up * 0.02),
               V(0, -0.52, z0 - up * 0.10)]
        pts = [c + V(dx, 0, 0) + p for p in pts]
        for i in range(4):
            d0, d1 = 0.085 - i * 0.017, 0.085 - (i + 1) * 0.017
            b.beam(pts[i], pts[i + 1], (1, 0, 0), 0.058 - i * 0.008, d0, STEEL if i == 3 else IRON, 0.006,
                   w2=0.058 - (i + 1) * 0.008, d2=d1)
        b.cyl(pts[0] + V(-0.04, 0, 0), pts[0] + V(0.04, 0, 0), 0.030, BLACK, n=10)
        b.ram(c + V(dx, 0.04, up * 0.12), pts[1] + V(0, 0.0, up * 0.035), 0.018)
        b.chips(pts[1].lerp(pts[2], 0.5) + V(0.029, 0, 0), (1, 0, 0), V(0, 0.07, 0), V(0, 0, 0.022), 3, 0.014)
        b.clump(pts[3] + V(0, 0, -up * 0.02), 0.034, MUD2)
    b.tube([c + V(0.10, 0.08, 0.07), c + V(0.13, 0.02, 0.14), c + V(0.06, -0.07, 0.10)], 0.014, RUBBER)
    b.on("grip")


def legs(b, J):
    for leg in LEGS:
        s = 1 if leg == "L" else -1
        hip, knee, ank = (Vector(J[n + leg]) for n in ("upper.", "lower.", "foot."))
        side = (knee - hip).cross(ank - knee).normalized()
        if side.x < 0:
            side = -side
        pole = (knee - (hip + ank) / 2).normalized()
        u1, u2 = (knee - hip).normalized(), (ank - knee).normalized()
        out = V(s, 0, 0)
        up, lo = "upper." + leg, "lower." + leg
        b.pin(hip + out * 0.03, side, 0.115, 0.17, BLACK, 5)
        b.beam(hip, knee, side, 0.135, 0.19, OLIVE, 0.022, w2=0.11, d2=0.15)
        w1 = u1.cross(side).normalized()
        if w1.y > 0:
            w1 = -w1
        b.hull([hip.lerp(knee, f) + w1 * (d + o) + side * t * wid for f, wid, o in ((0.16, 0.085, 0.0), (0.82, 0.068, -0.012))
                for d in (0.075, 0.115) for t in (-1, 1)], ORANGE, 0.012)
        b.chips(hip.lerp(knee, 0.5) + w1 * 0.114, w1, u1 * 0.18, side * 0.06, 7, 0.020)
        b.ram(hip - w1 * 0.15 + u1 * 0.05, knee - w1 * 0.14 - u1 * 0.04, 0.048)
        b.beam(knee - u1 * 0.05, knee - w1 * 0.15 - u1 * 0.04, side, 0.09, 0.07, BLACK, 0.008, d2=0.05)
        b.tube([hip + out * 0.10, hip.lerp(knee, 0.3) - w1 * 0.12, hip.lerp(knee, 0.75) - w1 * 0.11, knee - w1 * 0.09],
               0.022, RUBBER)
        b.on(up)
        b.pin(knee, side, 0.100, 0.17, ORANGE, 5)
        b.hull([knee + pole * p + u + side * t * 0.07 for t in (-1, 1) for p, u in
                ((0.075, u1 * -0.06), (0.135, u2 * 0.0), (0.085, u2 * 0.12), (0.02, u2 * 0.02))], BLACK, 0.015)  # knee cap
        b.beam(knee, knee.lerp(ank, 0.66), side, 0.13, 0.155, OLIVE, 0.022, w2=0.11, d2=0.12)
        b.cyl(knee.lerp(ank, 0.63), knee.lerp(ank, 0.72), 0.092, IRON, n=14, bevel=0.01)
        b.cyl(knee.lerp(ank, 0.66), ank, 0.052, STEEL, n=14)
        w2 = u2.cross(side).normalized()
        if w2.y > 0:
            w2 = -w2
        b.beam(knee.lerp(ank, 0.16) + w2 * 0.082, knee.lerp(ank, 0.60) + w2 * 0.072, side, 0.11, 0.02, HAZ, 0.004, w2=0.09)
        b.tube([knee - w2 * 0.09, knee.lerp(ank, 0.3) - w2 * 0.11, knee.lerp(ank, 0.70) - w2 * 0.085,
                knee.lerp(ank, 0.90) - w2 * 0.055], 0.018, RUBBER)
        b.chips(knee.lerp(ank, 0.4) + side * s * 0.064, side * s, u2 * 0.16, w2 * 0.05, 6, 0.018)
        b.pin(ank, side, 0.068, 0.14, IRON, 4)
        for f, dx in ((0.80, 0.03), (0.90, -0.04), (0.72, 0.05)):
            b.clump(knee.lerp(ank, f) + side * dx + w2 * 0.03, 0.055, MUD, (0.8, 0.8, 1.3))
        b.on(lo)
        # foot: a wide steel-shod sole, two front claws and a heel spade
        c = V(ank.x, ank.y, 0)
        b.hull([c + V(x, y, z) for x, y, z in (
            (-0.17, -0.22, 0.006), (0.17, -0.22, 0.006), (-0.18, 0.17, 0.006), (0.18, 0.17, 0.006),
            (-0.15, -0.20, 0.075), (0.15, -0.20, 0.075), (-0.16, 0.15, 0.080), (0.16, 0.15, 0.080))], BLACK, 0.012)
        b.hull([c + V(x, y, z) for x, y, z in (
            (-0.11, -0.15, 0.075), (0.11, -0.15, 0.075), (-0.11, 0.11, 0.080), (0.11, 0.11, 0.080),
            (-0.06, -0.07, 0.15), (0.06, -0.07, 0.15), (-0.06, 0.05, 0.155), (0.06, 0.05, 0.155))], OLIVE, 0.012)
        for t in (-1, 1):
            b.beam(c + V(t * 0.070, 0, 0.12), ank + V(t * 0.070, 0, 0.02), (1, 0, 0), 0.028, 0.11, BLACK, 0.006, d2=0.08)
            b.hull([c + V(t * 0.095 + dx, y, z) for dx, y, z in (
                (-0.055, -0.20, 0.0), (0.055, -0.20, 0.0), (-0.050, -0.19, 0.072), (0.050, -0.19, 0.072),
                (-0.018, -0.36, 0.0), (0.018, -0.36, 0.0), (0.0, -0.335, 0.035))], STEEL, 0.004)
        b.hull([c + V(x, y, z) for x, y, z in (
            (-0.10, 0.16, 0.0), (0.10, 0.16, 0.0), (-0.09, 0.15, 0.072), (0.09, 0.15, 0.072),
            (-0.07, 0.285, 0.0), (0.07, 0.285, 0.0), (0.0, 0.255, 0.04))], IRON, 0.004)
        b.chips(c + V(0, -0.05, 0.1525), (0, 0, 1), V(0.05, 0, 0), V(0, 0.05, 0), 3, 0.015)
        for p, r in ((V(s * 0.15, -0.09, 0.06), 0.072), (V(-s * 0.13, 0.11, 0.075), 0.055), (V(s * 0.03, 0.17, 0.05), 0.06),
                     (V(-s * 0.05, -0.19, 0.055), 0.05)):
            b.clump(c + p, r, MUD if r > 0.055 else MUD2)
        b.sawdust(c + V(0, 0.02, 0.083), 0.13, 0.13, 14, 0.014)
        b.on("foot." + leg)


def build():
    b = Build(NAME, seed=41)
    J, P = joints()
    hips(b)
    torso(b)
    head(b)
    plate(b)
    arm(b, "saw")
    arm(b, "grip")
    saw(b)
    grapple(b)
    legs(b, J)
    return b, J, P


def pieces(J):
    hip, knee = (Vector(J[n + "L"]) for n in ("upper.", "lower."))
    return [
        ("torso", NAME + "_p_torso", ("torso", "head", "arm_saw.1", "arm_grip.1"),
         [((0, 0.03, 1.43), (0, 0, -1), 0.15), ((-0.70, 0.03, 1.52), (0, 0, -1), 0.08),
          ((0.72, 0.03, 1.52), (0, 0, -1), 0.08)], 420),
        ("body", NAME + "_p_hips", ("body",), [((0, 0.03, 1.38), (0, 0, 1), 0.16), ((0.34, 0.05, 1.19), (1, 0, 0), 0.08),
                                             ((-0.34, 0.05, 1.19), (-1, 0, 0), 0.08)], 700),
        ("arm_saw.2", NAME + "_p_saw", ("arm_saw.2", "saw"), [(ELBOW["saw"], (0, 0.3, 1), 0.07)], 600),
        ("arm_grip.2", NAME + "_p_grip", ("arm_grip.2", "grip"), [(ELBOW["grip"], (0, 0.3, 1), 0.07)], 600),
        ("plate", NAME + "_p_plate", ("plate",), [], 800),
    ], (NAME + "_p_leg", ("upper.L", "lower.L", "foot.L"), [(hip, hip - knee, 0.09)],
        [("upper." + s, s) for s in LEGS], 500)


# ---- clips ------------------------------------------------------------------------
# A pose is a dict of controls. body/torso/head/plate: (pitch, yaw, roll[, dx, dy, dz]).
# saw_at/grip_at: where the wrist is, over the ground. saw_dir/grip_dir: how the tool points
# (pitch, yaw, roll; 0 = straight ahead and level). saw_el/grip_el: which way the elbow sticks out.
def base_pose(**over):
    p = dict(body=(0, 0, 0, 0, 0, 0), torso=(3, 0, 0), head=(0, 0, 0), plate=(0, 0, 0),
             saw_at=(-0.74, -0.33, 1.20), saw_dir=(14, -4, 0), saw_el=(-0.55, 1.0, -0.1),
             grip_at=(0.76, -0.33, 1.18), grip_dir=(30, 4, 0), grip_el=(0.55, 1.0, -0.1))
    p.update(over)
    return p


def blend(t, keys):
    """keys: [(time, pose, ease)]; every control eased on its own."""
    return {k: track(t, [(kt, tuple(p[k]), *e) for kt, p, *e in keys]) for k in keys[0][1]}


class Feller(Clip):
    """Poses the arms by inverse kinematics before the bones are turned."""
    J = None

    def pose(self, t):
        c = self.fn(t)
        J = self.J
        turns, offs = {}, {}
        for bone in ("body", "torso", "head", "plate"):
            v = c[bone]
            turns[bone] = rot(v[0], v[1], v[2])
            if len(v) > 3:
                offs[bone] = Vector(v[3:6])
        Rb = turns["body"]
        at_body = Vector(J["body"]) + offs.get("body", Vector())
        at_torso = at_body + Rb @ (TORSO - Vector(J["body"]))
        Rt = Rb @ turns["torso"]
        for which in ("saw", "grip"):
            sh0, el0, wr0 = SHOULDER[which], ELBOW[which], WRIST[which]
            sh = at_torso + Rt @ (sh0 - TORSO)
            # the elbow's side turns with the chest
            pole = Rt @ Vector(c[which + "_el"])
            elbow, end = A.two_bone(sh, Vector(c[which + "_at"]), (el0 - sh0).length, (wr0 - el0).length, pole)
            n0 = (el0 - sh0).cross(wr0 - el0).normalized()
            n1 = (elbow - sh).cross(end - elbow)
            if n1.length < 1e-5:
                n1 = Rt @ n0
            n1.normalize()
            W1 = A.turn_between(el0 - sh0, n0, elbow - sh, n1)
            W2 = A.turn_between(wr0 - el0, n0, end - elbow, n1)
            turns["arm_%s.1" % which] = Rt.inverted() @ W1
            turns["arm_%s.2" % which] = W1.inverted() @ W2
            turns[which] = W2.inverted() @ rot(*c[which + "_dir"])
        return turns, offs


REST = base_pose()


def idle(t):
    br = wave(t, 4.0)
    scan = track(t, [(0, 0.0), (0.4, -4.0), (1.1, 32.0, "b"), (1.8, 30.0), (2.7, -30.0, "b"), (3.4, -28.0), (4.0, 0.0)])
    rev = shudder(t, 2.0, 1.0, 12, 5)  # the saw blips once
    return base_pose(body=(0.4 * br, 0, 0, 0, 0, 0.018 * br), torso=(3 + 1.2 * br, scan * 0.12, 0),
                     head=(2 + 2 * wave(t, 4.0, 0.25), scan, 0),
                     saw_at=(-0.74, -0.33 + 0.02 * wave(t, 4.0, -0.2), 1.20 + 0.025 * wave(t, 4.0, -0.15)),
                     saw_dir=(14 + 2 * br + 2.5 * rev, -4, 0),
                     grip_at=(0.76, -0.33, 1.18 + 0.022 * wave(t, 4.0, -0.2)), grip_dir=(30 + 3 * br, 4, 10 * wave(t, 4.0, 0.1)))


def sleep(t):
    br = wave(t, 5.0)
    return base_pose(body=(5, 0, 0, 0, 0.03, -0.34 + 0.006 * br), torso=(27 + 1.2 * br, 0, 3), head=(34 + br, 9, 4),
                     saw_at=(-0.78, -0.50, 0.60), saw_dir=(19, 6, 0), saw_el=(-1.0, 0.7, 0.2),
                     grip_at=(0.80, -0.52, 0.58), grip_dir=(24, -8, 14), grip_el=(1.0, 0.7, 0.2))


UP = base_pose(body=(-2, 0, 0, 0, 0.02, 0.035), torso=(-5, 0, 0), head=(-7, 0, 0),
               saw_at=(-0.92, -0.40, 1.42), saw_dir=(-20, -14, 0), grip_at=(0.92, -0.40, 1.40), grip_dir=(-10, 14, 0))
READY = base_pose(body=(3, 0, 0, 0, -0.02, -0.08), torso=(10, 0, 0), head=(-4, 0, 0),
                  saw_at=(-0.84, -0.46, 1.16), saw_dir=(8, -12, 0), grip_at=(0.82, -0.48, 1.16), grip_dir=(22, 10, 0))
DOWN = base_pose(body=(3, 0, 0, 0, 0, -0.09), torso=(12, 0, 0), head=(14, 0, 0),
                 saw_at=(-0.72, -0.30, 1.04), grip_at=(0.74, -0.30, 1.02))


def alert(t):
    p = blend(t, [(0, REST), (0.14, DOWN, "o"), (0.45, UP, "i"), (0.66, UP), (1.0, READY)])
    q = shudder(t, 0.45, 1.0, 10, 8)
    rev = math.sin(t * 2 * math.pi * 14) * max(0.0, min(1.0, (t - 0.45) * 8)) * max(0.0, min(1.0, (0.85 - t) * 6))
    p["torso"] = (p["torso"][0] + 2.5 * q, p["torso"][1], p["torso"][2])
    p["head"] = (p["head"][0] - 6 * q, p["head"][1], p["head"][2])
    p["saw_dir"] = (p["saw_dir"][0] + 2.5 * rev + 3 * q, p["saw_dir"][1], p["saw_dir"][2])
    return p


# the sweep: the wrist rides a flat circle round the body's middle, the bar pointing outward
def arc_pose(a, body, torso_yaw, lean, **over):
    """a: where the wrist is round the circle, degrees; 0 ahead, negative to its right."""
    r = 0.80
    q = math.radians(a)
    at = (r * math.sin(q), -r * math.cos(q) * 0.95, 0.92)
    el = Matrix.Rotation(math.radians(-torso_yaw), 3, "Z") @ Vector((-math.cos(q), -math.sin(q), 0.9))
    p = base_pose(body=body, torso=(lean, torso_yaw, 0), head=(0, -torso_yaw * 0.6, 0),
                  saw_at=at, saw_dir=(0, a, 0), saw_el=tuple(el), grip_at=(0.80, -0.20, 1.20), grip_dir=(20, 40, 0))
    p.update(over)
    return p


DRAWN = arc_pose(-112.0, (5, -16, 0, 0.02, 0.05, -0.24), -60.0, 14, grip_at=(0.42, -0.62, 1.25), grip_dir=(5, -20, 0))


def sweep_wind(t):
    start = READY
    out = base_pose(body=(2, -5, 0, 0, 0, -0.12), torso=(8, -18, 0), head=(0, 12, 0),
                    saw_at=(-1.02, -0.28, 1.06), saw_dir=(4, -48, 0), grip_at=(0.66, -0.52, 1.20), grip_dir=(15, -5, 0))
    p = blend(t, [(0, start), (0.28, out), (0.72, DRAWN, "o"), (1.0, DRAWN)])
    # fully drawn, it holds and the engine strains
    k = max(0.0, min(1.0, (t - 0.68) * 5))
    p["saw_dir"] = (p["saw_dir"][0] + shudder(t, 0.72, 4.0, 10, 7), p["saw_dir"][1] - 4 * k * (t - 0.7), 0)
    buzz = k * 0.8 * math.sin(t * 2 * math.pi * 11)
    p["torso"] = (p["torso"][0] + buzz, p["torso"][1], p["torso"][2])
    return p


def sweep(t):
    # contact 0.10..0.38: the bar passes from its right, across the front, to its left
    a = track(t, [(0, -112.0), (0.07, -108.0, "i"), (0.24, -5.0, "i"), (0.38, 78.0, "o"), (0.50, 88.0, "o")])
    yaw = track(t, [(0, -60.0), (0.07, -62.0), (0.33, 70.0, "s"), (0.50, 74.0, "o")])
    body = track(t, [(0, DRAWN["body"]), (0.36, (6, 18, -3, -0.02, -0.06, -0.26)), (0.50, (6, 20, -4, -0.02, -0.06, -0.24), "o")])
    lean = track(t, [(0, 14.0), (0.2, 19.0), (0.5, 15.0)])
    grip = track(t, [(0, DRAWN["grip_at"]), (0.22, (0.95, -0.10, 1.15)), (0.50, (0.78, 0.38, 1.12), "o")])
    return arc_pose(a, body, yaw, lean, grip_at=grip, grip_dir=track(t, [(0, DRAWN["grip_dir"]), (0.5, (30, 110, 0))]))


HIGH = base_pose(body=(-6, 0, 0, 0, 0.07, 0.04), torso=(-17, 0, 0), head=(-10, 0, 0),
                 saw_at=(-0.55, 0.02, 2.92), saw_dir=(-108, 3, 0), saw_el=(-1.0, -0.5, 0.0),
                 grip_at=(0.55, -0.02, 2.90), grip_dir=(-95, -3, 0), grip_el=(1.0, -0.5, 0.0))
HALF = base_pose(body=(2, 0, 0, 0, 0, -0.07), torso=(6, 0, 0), head=(-6, 0, 0),
                 saw_at=(-0.82, -0.66, 1.78), saw_dir=(-40, -6, 0), saw_el=(-1.0, 0.2, -0.3),
                 grip_at=(0.82, -0.66, 1.76), grip_dir=(-30, 6, 0), grip_el=(1.0, 0.2, -0.3))
LAND = base_pose(body=(10, 0, 0, 0, -0.14, -0.34), torso=(37, 0, 0), head=(-22, 0, 0),
                 saw_at=(-0.50, -1.03, 0.62), saw_dir=(27, 8, 0), saw_el=(-1.0, 0.5, 0.3),
                 grip_at=(0.52, -1.10, 0.50), grip_dir=(36, -8, 0), grip_el=(1.0, 0.5, 0.3))


def slam_wind(t):
    crouch = base_pose(body=(4, 0, 0, 0, -0.01, -0.16), torso=(14, 0, 0), head=(6, 0, 0),
                       saw_at=(-0.74, -0.55, 0.98), saw_dir=(20, -6, 0), grip_at=(0.74, -0.55, 0.96), grip_dir=(30, 6, 0))
    mid = base_pose(body=(-1, 0, 0, 0, 0.02, -0.06), torso=(-2, 0, 0), head=(-6, 0, 0),
                    saw_at=(-0.92, -0.62, 1.95), saw_dir=(-35, -10, 0), saw_el=(-1.0, 0.1, -0.4),
                    grip_at=(0.92, -0.62, 1.93), grip_dir=(-25, 10, 0), grip_el=(1.0, 0.1, -0.4))
    p = blend(t, [(0, READY), (0.30, crouch), (0.68, mid, "i"), (1.12, HIGH, "o"), (1.4, HIGH)])
    k = max(0.0, min(1.0, (t - 1.0) * 4))
    q = shudder(t, 1.12, 1.0, 10, 7) + 0.25 * k * math.sin(t * 2 * math.pi * 11)
    p["torso"] = (p["torso"][0] - 2.5 * q, 0, 0)
    p["saw_dir"] = (p["saw_dir"][0] + 4 * q, p["saw_dir"][1], 0)
    p["grip_dir"] = (p["grip_dir"][0] - 4 * q, p["grip_dir"][1], 0)
    return p


def slam(t):
    p = blend(t, [(0, HIGH), (0.05, HIGH), (0.12, HALF, "i"), (0.17, LAND, "l"), (0.5, LAND)])
    q = shudder(t, 0.18, 1.0, 9, 9)
    p["torso"] = (p["torso"][0] + 3.5 * q, 0, 0)
    p["head"] = (p["head"][0] + 14 * q, 0, 0)
    p["body"] = p["body"][:5] + (p["body"][5] - 0.05 * q,)
    p["plate"] = (2.5 * q, 0, 0)
    # the arms bounce off the ground, the wrists do not sink into it
    for k in ("saw_at", "grip_at"):
        p[k] = (p[k][0], p[k][1], p[k][2] + 0.06 * abs(q))
    return p


def hurt(t):
    hit = base_pose(body=(-5, 6, 4, 0, 0.09, -0.07), torso=(-13, 17, 7), head=(-20, -28, -12), plate=(-5, 0, 3),
                    saw_at=(-0.98, -0.02, 1.30), saw_dir=(4, -36, 14), grip_at=(1.00, -0.05, 1.42), grip_dir=(6, 40, -16))
    back = base_pose(body=(2, -2, -1, 0, -0.02, -0.03), torso=(8, -5, -2), head=(6, 8, 3),
                     saw_at=(-0.72, -0.40, 1.16), grip_at=(0.74, -0.40, 1.14))
    p = blend(t, [(0, REST), (0.09, hit, "o"), (0.18, hit), (0.36, back), (0.50, REST)])
    q = shudder(t, 0.09, 1.0, 9, 8)
    p["head"] = (p["head"][0] + 5 * q, p["head"][1] + 8 * q, p["head"][2])
    p["torso"] = (p["torso"][0] + 2 * q, p["torso"][1], p["torso"][2])
    return p


def clips():
    Feller.J = joints()[0]
    return [Feller(n, length, fn, loop) for n, length, fn, loop in (
        ("Idle", 4.0, idle, True), ("Sleep", 5.0, sleep, True), ("Alert", 1.0, alert, False),
        ("SweepWind", 1.0, sweep_wind, False), ("Sweep", 0.5, sweep, False), ("SlamWind", 1.4, slam_wind, False),
        ("Slam", 0.5, slam, False), ("Hurt", 0.5, hurt, False))]


LOOK, SCALE, STILL = (0, -0.35, 1.70), 4.7, 4.0
