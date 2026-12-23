"""The lopper: a low four-legged brush cutter with a hydraulic shear for a head."""
import math

from foe_kit import *  # noqa: F401,F403

NAME = "foe_lopper"
TRIS = 14000
SEG = 0.29  # thigh and shin alike
LEGS = ("FL", "FR", "BL", "BR")


def joints():
    J = {"root": (0, 0, 0), "body": (0, 0, 0.50), "neck": (0, -0.30, 0.545), "head": (0, -0.47, 0.565),
         "jaw.L": (0.078, -0.565, 0.548), "jaw.R": (-0.078, -0.565, 0.548), "tail": (0, 0.36, 0.60)}
    P = {"body": "root", "neck": "body", "head": "neck", "jaw.L": "head", "jaw.R": "head", "tail": "body"}
    for leg in LEGS:
        sx = 1 if leg[1] == "L" else -1
        sy = -1 if leg[0] == "F" else 1
        hip = V(sx * 0.19, sy * 0.25, 0.49)
        ank = V(sx * 0.275, sy * 0.375, 0.075)
        u = (ank - hip).normalized()
        pole = V(sx * 0.55, sy * 0.80, 0.30)  # knees out and away: braced like a heavy carrier
        pole = (pole - u * pole.dot(u)).normalized()
        h = math.sqrt(SEG ** 2 - ((ank - hip).length / 2) ** 2)
        knee = (hip + ank) / 2 + pole * h
        J.update({"upper." + leg: tuple(hip), "lower." + leg: tuple(knee), "foot." + leg: tuple(ank)})
        P.update({"upper." + leg: "body", "lower." + leg: "upper." + leg, "foot." + leg: "lower." + leg})
    return J, P


LEG_BONES = [("upper." + s, "lower." + s, "foot." + s) for s in LEGS]


def chassis(b):
    # the frame: black channel with the belly pan
    b.slab([(-0.30, 0.42), (-0.24, 0.36), (0.30, 0.36), (0.37, 0.44), (0.37, 0.52), (-0.30, 0.52)], -0.135, 0.135, BLACK)
    for y in (-0.25, 0.25):  # hip axles and their yokes
        b.cyl((-0.17, y, 0.49), (0.17, y, 0.49), 0.045, IRON, n=12)
        for s in (-1, 1):
            b.hull([(s * x, y + dy, z) for x in (0.125, 0.162) for dy, z in
                    ((-0.075, 0.47), (0.075, 0.47), (-0.045, 0.56), (0.045, 0.56), (0, 0.425))], BLACK)
    # the engine hood: olive, sloped to the front, a ridge along the top
    b.hull([(s * x, y, z) for s in (-1, 1) for x, y, z in (
        (0.150, -0.24, 0.52), (0.112, -0.22, 0.645), (0.150, 0.06, 0.52), (0.118, 0.04, 0.700),
        (0.150, 0.13, 0.52), (0.118, 0.13, 0.700), (0.07, -0.29, 0.555))], OLIVE, 0.014)
    b.hull([(s * x, y, z) for s in (-1, 1) for x, y, z in (
        (0.146, 0.145, 0.52), (0.128, 0.145, 0.690), (0.146, 0.36, 0.52), (0.110, 0.355, 0.655))], OLIVE, 0.014)
    b.box((0, 0.137, 0.62), (0.262, 0.016, 0.155), BLACK, 0.004)  # the gap between them
    b.box((0, -0.075, 0.684), (0.125, 0.20, 0.018), BLACK, 0.005, r=Matrix.Rotation(math.radians(12), 3, "X"))
    for i in range(5):  # cooling slats on the rear deck
        b.box((0, 0.19 + i * 0.032, 0.688 - i * 0.0052), (0.17, 0.016, 0.014), BLACK, 0.003,
              r=Matrix.Rotation(math.radians(-9), 3, "X"))
    for s in (-1, 1):  # side guards, orange, stood off the hood
        b.slab([(-0.215, 0.475), (0.17, 0.475), (0.215, 0.53), (0.215, 0.565), (-0.215, 0.565)],
               s * 0.158, s * 0.174, ORANGE)
        for y in (-0.19, 0.0, 0.19):
            b.cyl((s * 0.172, y, 0.545), (s * 0.179, y, 0.545), 0.010, IRON, n=6)
        b.chips((s * 0.1745, -0.0, 0.52), (s, 0, 0), (0, 0.19, 0), (0, 0, 0.042), 9, 0.011)
        b.chips((s * 0.152, -0.02, 0.60), (s, 0, 0.2), (0, 0.10, 0), (0, 0, 0.055), 5, 0.010)
        # filler caps, hand rail
        b.tube([(s * 0.10, 0.15, 0.69), (s * 0.115, 0.17, 0.73), (s * 0.108, 0.30, 0.715), (s * 0.095, 0.33, 0.665)],
               0.009, BLACK)
        b.clump((s * 0.13, 0.30, 0.375), 0.045, MUD, (0.5, 1.4, 0.8))
        b.clump((s * 0.12, -0.20, 0.375), 0.035, MUD2, (0.5, 1.3, 0.8))
    b.cyl((0.055, 0.045, 0.69), (0.055, 0.045, 0.712), 0.026, IRON, n=10)
    for s in (-1, 1):  # the number's own dark field
        b.box((s * 0.1755, -s * 0.085, 0.520), (0.003, 0.088, 0.068), BLACK, 0.001)
    b.number((0.1775, -0.085, 0.520), (0, 1, 0), (0, 0, 1), "17", 0.052)
    b.number((-0.1775, 0.085, 0.520), (0, -1, 0), (0, 0, 1), "17", 0.052)
    # the exhaust, sooted and rusted
    b.tube([(-0.09, 0.24, 0.64), (-0.10, 0.27, 0.72), (-0.10, 0.285, 0.775)], 0.028, RUST, n=8)
    b.cyl((-0.10, 0.285, 0.768), (-0.10, 0.292, 0.800), 0.033, IRON, n=10)
    b.cyl((-0.10, 0.2925, 0.7995), (-0.10, 0.2932, 0.8020), 0.024, BLACK, n=10)
    # rear bumper with hazard stripes, the cable's winch
    b.box((0, 0.385, 0.455), (0.30, 0.04, 0.085), HAZ, 0.008)
    b.cyl((-0.075, 0.355, 0.60), (0.075, 0.355, 0.60), 0.040, CABLE, n=12)
    for s in (-1, 1):
        b.cyl((s * 0.075, 0.355, 0.60), (s * 0.090, 0.355, 0.60), 0.058, IRON, n=12, bevel=0.004)
    # the neck's fixed sleeve seat and its hoses
    b.hull([(s * x, y, z) for s in (-1, 1) for x, y, z in (
        (0.10, -0.29, 0.46), (0.085, -0.29, 0.615), (0.075, -0.335, 0.49), (0.065, -0.335, 0.60))], BLACK)
    for s in (-1, 1):
        b.tube([(s * 0.06, -0.20, 0.655), (s * 0.10, -0.29, 0.70), (s * 0.095, -0.36, 0.66), (s * 0.055, -0.40, 0.60)],
               0.012, RUBBER)
        b.tube([(s * 0.12, -0.10, 0.40), (s * 0.185, -0.17, 0.405), (s * 0.19, -0.245, 0.45)], 0.011, RUBBER)
        b.tube([(s * 0.12, 0.10, 0.40), (s * 0.19, 0.17, 0.41), (s * 0.19, 0.245, 0.455)], 0.011, RUBBER)
    b.on("body")


def neck_and_head(b):
    # the thrust ram: a fixed collar on the body, the chromed second stage, a short last stage
    b.cyl((0, -0.285, 0.549), (0, -0.375, 0.556), 0.064, BLACK, n=14, bevel=0.004)
    b.ring((0, -0.368, 0.5555), (0, -1, 0.083), 0.060, 0.010, IRON, 14, 5)
    b.on("body")
    b.cyl((0, -0.050, 0.534), (0, -0.445, 0.563), 0.046, STEEL, n=12)
    for y in (-0.405, -0.445):
        b.ring((0, y, 0.5525 + (-y - 0.30) * 0.075), (0, -1, 0.075), 0.047, 0.009, IRON, 14, 5)
    b.on("neck")
    b.cyl((0, -0.365, 0.558), (0, -0.475, 0.565), 0.032, STEEL, n=10)
    b.pin((0, -0.470, 0.565), (1, 0, 0), 0.042, 0.11, IRON)
    # the shear's gearbox: an orange casting with a steel wear lip
    b.hull([(s * x, y, z) for s in (-1, 1) for x, y, z in (
        (0.085, -0.47, 0.515), (0.075, -0.465, 0.615), (0.125, -0.53, 0.505), (0.110, -0.53, 0.640),
        (0.105, -0.610, 0.580), (0.090, -0.605, 0.625), (0.115, -0.585, 0.505))], ORANGE, 0.012)
    b.box((0, -0.600, 0.512), (0.20, 0.035, 0.040), HAZ, 0.004)
    b.chips((0, -0.535, 0.640), (0, -0.1, 1), (0.085, 0, 0), (0, 0.045, 0), 6, 0.010)
    for s in (-1, 1):
        b.chips((s * 0.119, -0.53, 0.57), (s, -0.1, 0.1), (0, 0.04, 0), (0, 0, 0.05), 5, 0.009)
    # the eye: a hooded lens, and the one lit strip under its brow
    b.box((0, -0.6115, 0.585), (0.162, 0.016, 0.046), BLACK, 0.004)
    b.box((0, -0.6215, 0.589), (0.145, 0.008, 0.013), GLOW, 0.001)
    b.hull([(s * x, y, z) for s in (-1, 1) for x, y, z in (
        (0.098, -0.595, 0.632), (0.092, -0.642, 0.615), (0.098, -0.595, 0.615), (0.092, -0.642, 0.605))], BLACK, 0.003)
    for s in (-1, 1):  # guard bars over the top, and the pivot bosses
        b.tube([(s * 0.06, -0.47, 0.625), (s * 0.085, -0.52, 0.672), (s * 0.088, -0.60, 0.652),
                (s * 0.082, -0.640, 0.615)], 0.009, IRON)
        b.cyl((s * 0.078, -0.565, 0.500), (s * 0.078, -0.565, 0.522), 0.034, IRON, n=12, bevel=0.003)
        b.cyl((s * 0.078, -0.565, 0.570), (s * 0.078, -0.565, 0.592), 0.030, BLACK, n=12, bevel=0.003)
        b.cyl((s * 0.078, -0.565, 0.588), (s * 0.078, -0.565, 0.602), 0.013, STEEL, n=8)
    b.sawdust((0, -0.54, 0.641), 0.07, 0.04, 10, 0.007)
    b.on("head")


def jaws(b):
    """Two hooked blades that close past each other; modelled 12 degrees open."""
    for s, side, z in ((1, "L", 0.546), (-1, "R", 0.514)):
        pivot = V(s * 0.078, -0.565, 0)
        turn = Matrix.Rotation(math.radians(s * 12.0), 3, "Z")

        def at(pts):  # x positive = outward, from the pivot
            out = []
            for x, y in pts:
                p = turn @ V(s * x, y, 0) + pivot
                out.append((p.x, p.y))
            return out
        body = [(0.030, 0.012), (0.048, -0.060), (0.046, -0.130), (0.020, -0.190), (-0.035, -0.232),
                (-0.080, -0.245), (-0.044, -0.208), (-0.016, -0.165), (-0.005, -0.110), (-0.018, -0.050),
                (-0.030, 0.012)]
        b.plate(at(body), z, z + 0.032, IRON)
        edge = [(-0.078, -0.245), (-0.044, -0.208), (-0.016, -0.165), (-0.005, -0.110), (-0.018, -0.050),
                (-0.008, -0.050), (0.008, -0.110), (-0.004, -0.166), (-0.034, -0.210)]
        b.plate(at(edge), z + 0.006, z + 0.036, STEEL, 0.0015)  # the honed edge, bright
        b.plate(at([(0.047, -0.075), (0.044, -0.128), (0.030, -0.160), (0.026, -0.085)]), z + 0.031, z + 0.0345,
                RUST, 0.0)
        heel = at([(0.020, 0.018), (0.062, 0.008), (0.070, -0.022), (0.030, -0.030)])
        b.plate(heel, z + 0.004, z + 0.028, IRON)
        for x, y in at([(0.012, -0.070), (0.026, -0.125)]):
            b.cyl((x, y, z + 0.028), (x, y, z + 0.041), 0.009, STEEL, n=6)
        b.on("jaw." + side)
        hx, hy = at([(0.054, -0.006)])[0]
        b.ram((s * 0.135, -0.470, z + 0.010), (hx, hy, z + 0.022), 0.019, rod_bone="jaw." + side, body_bone="head")
        b.box((s * 0.116, -0.475, z + 0.008), (0.042, 0.035, 0.022), BLACK, 0.004)
        b.on("head")


def legs(b, J):
    for leg in LEGS:
        sx = 1 if leg[1] == "L" else -1
        sy = -1 if leg[0] == "F" else 1
        hip, knee, ank = (Vector(J[n + leg]) for n in ("upper.", "lower.", "foot."))
        side = (knee - hip).cross(ank - knee).normalized()  # the joints' axis
        if side.dot(V(sx, -sy, 0)) < 0:
            side = -side
        pole = (knee - (hip + ank) / 2).normalized()
        u1, u2 = (knee - hip).normalized(), (ank - knee).normalized()
        up, lo = "upper." + leg, "lower." + leg
        # thigh: a girder with an orange guard, motor at the hip
        b.pin(hip, side, 0.064, 0.085, BLACK)
        b.beam(hip, knee, side, 0.050, 0.078, IRON, w2=0.042, d2=0.060)
        mid = hip.lerp(knee, 0.50)
        out = side if side.dot(V(sx, 0, 0)) > 0 else -side
        b.beam(hip.lerp(knee, 0.16) + out * 0.031, hip.lerp(knee, 0.84) + out * 0.031, side, 0.012, 0.096, ORANGE,
               0.004, d2=0.070)
        b.chips(mid + out * 0.0375, out, u1 * 0.085, side.cross(u1) * 0.036, 4, 0.009)
        # its ram lies on the outer side of the bend, pushing on a horn behind the knee
        horn = knee + pole * 0.066 - u1 * 0.012
        b.ram(hip + pole * 0.075 + u1 * 0.03, horn, 0.022)  # all of it rides the thigh
        b.tube([hip + side * 0.05, hip.lerp(knee, 0.3) - pole * 0.055, hip.lerp(knee, 0.75) - pole * 0.05,
                knee - pole * 0.035], 0.009, RUBBER)
        b.on(up)
        # shin
        b.pin(knee, side, 0.047, 0.076, BLACK)
        b.cyl(knee - side * 0.013, knee + side * 0.013, 0.072, IRON, n=12)  # the cam the ram bears on
        b.hull([knee + side * i * 0.022 + q for i in (-1, 1) for q in
                (pole * 0.022, pole * 0.074 - u1 * 0.012, u2 * 0.07 + pole * 0.012, u2 * 0.02 - pole * 0.02)], IRON, 0.005)
        b.beam(knee, knee.lerp(ank, 0.60), side, 0.052, 0.064, OLIVE, w2=0.046, d2=0.052)
        b.beam(knee.lerp(ank, 0.55), ank, side, 0.030, 0.034, STEEL, 0.004)
        b.cyl(knee.lerp(ank, 0.56), knee.lerp(ank, 0.64), 0.036, IRON, n=10, bevel=0.003)
        b.tube([knee - pole * 0.035, knee.lerp(ank, 0.3) - pole * 0.05, knee.lerp(ank, 0.75) - pole * 0.035, ank - pole * 0.02],
               0.008, RUBBER)
        b.pin(ank, side, 0.030, 0.060, IRON, 3)
        b.clump(knee.lerp(ank, 0.80) + pole * 0.012, 0.030, MUD, (0.8, 0.8, 1.2))
        b.on(lo)
        # foot: a round bog pad with three short spurs, sole on the ground
        c = V(ank.x, ank.y, 0)
        b.cyl(c, c + V(0, 0, 0.020), 0.070, BLACK, n=12, bevel=0.003)
        b.cyl(c + V(0, 0, 0.018), c + V(0, 0, 0.040), 0.056, IRON, r2=0.030, n=12)
        b.cyl(c + V(0, 0, 0.035), ank, 0.022, IRON, n=8)
        for s in (-1, 1):
            b.box(c + V(s * 0.030, 0, 0.058), (0.012, 0.042, 0.050), BLACK, 0.003)
        for a in (-math.pi / 2, math.pi / 6, 5 * math.pi / 6):
            d = V(math.cos(a), math.sin(a), 0)
            sd = V(-d.y, d.x, 0)
            b.hull([c + d * 0.055 + sd * 0.018, c + d * 0.055 - sd * 0.018, c + d * 0.055 + V(0, 0, 0.028),
                    c + d * 0.108, c + d * 0.100 + V(0, 0, 0.007)], STEEL, 0.002)
        b.clump(c + V(sx * 0.035, sy * 0.028, 0.022), 0.038, MUD)
        b.clump(c + V(-sx * 0.02, -sy * 0.045, 0.018), 0.028, MUD2)
        b.sawdust(c + V(0, 0, 0.022), 0.045, 0.045, 6, 0.007)
        b.on("foot." + leg)


def tail(b):
    """A broken winch cable, stiff with rust, that trails like a whip."""
    b.cyl((0, 0.375, 0.600), (0, 0.405, 0.612), 0.026, IRON, n=10, bevel=0.003)
    line = [V(0, 0.37, 0.60), V(0, 0.45, 0.665), V(0.008, 0.52, 0.700), V(0.022, 0.575, 0.668), V(0.030, 0.600, 0.585)]
    b.tube(line, 0.015, CABLE, n=7)
    end = line[-1]
    d = (line[-1] - line[-2]).normalized()
    b.cyl(end - d * 0.01, end + d * 0.040, 0.023, IRON, n=10, bevel=0.003)
    for k in range(5):  # frayed strands
        a = k * 1.26
        o = V(math.cos(a) * 0.018, math.sin(a) * 0.018, 0)
        b.tube([end + d * 0.035 + o * 0.3, end + d * 0.065 + o, end + d * 0.085 + o * 2.1], 0.0032, STEEL, n=4)
    b.on("tail")


def build():
    b = Build(NAME, seed=17)
    J, P = joints()
    chassis(b)
    neck_and_head(b)
    jaws(b)
    legs(b, J)
    tail(b)
    return b, J, P


def pieces(J):
    hip, knee, ank = (Vector(J[n + "FL"]) for n in ("upper.", "lower.", "foot."))
    return [
        ("body", NAME + "_p_body", ("body", "neck", "tail"),
         [((0, -0.335, 0.55), (0, -1, 0), 0.055), ((0.172, -0.25, 0.49), (1, 0, 0), 0.04),
          ((-0.172, 0.25, 0.49), (-1, 0, 0), 0.04)], 700),
        ("head", NAME + "_p_head", ("head", "jaw.L", "jaw.R"), [((0, -0.46, 0.563), (0, 1, 0), 0.05)], 900),
    ], (NAME + "_p_leg", ("upper.FL", "lower.FL", "foot.FL"), [(hip, hip - knee, 0.045)],
        [("upper." + s, s) for s in LEGS], 800)


# ---- clips ------------------------------------------------------------------------
def jaws_at(a):
    """Opening of both blades from the modelled 12 degrees."""
    return {"jaw.L": (0, a, 0), "jaw.R": (0, -a, 0)}


def idle(t):
    br = wave(t, 3.0)
    scan = track(t, [(0, 0.0), (0.25, -3.0), (0.75, 24.0, "b"), (1.35, 23.0), (1.95, -22.0, "b"), (2.55, -20.0),
                     (3.0, 0.0)])
    tick = track(t, [(0, 0.0), (1.50, 0.0), (1.60, 9.0, "o"), (1.68, -6.0, "i"), (1.85, 0.0)])
    nod = track(t, [(0, 0.0), (0.75, 4.0), (1.35, 6.0), (1.95, -3.0), (3.0, 0.0)])
    return {"body": (0.8 * br, 0, 0, 0, 0, 0.011 * br),
            "neck": (1.5 * wave(t, 3.0, -0.12), scan * 0.35, 0),
            "head": (nod, scan * 0.65, scan * -0.08),
            "tail": (5 * wave(t, 3.0, 0.3), 8 * wave(t, 1.5) - scan * 0.2, 0),
            **jaws_at(tick)}


def sleep(t):
    br = wave(t, 4.0)
    twitch = track(t, [(0, 0.0), (2.3, 0.0), (2.4, 5.0, "o"), (2.55, -1.0), (2.75, 0.0)])
    return {"body": (3.0 + 0.6 * br, 0, 2.0, 0, 0.0, -0.215 + 0.007 * br),
            "neck": (15.0, 14.0, 0, 0, 0.02, -0.012),
            "head": (14.0 + 1.0 * br, 26.0 + twitch * 0.4, -9.0, 0, 0.035, -0.020),
            "tail": (-44.0 + 2 * br, 46.0 + twitch, 0),
            **jaws_at(-11.0 + twitch * 0.5)}


ALERT = {"body": (7.0, 0, 0, 0, 0.0, -0.055), "neck": (9.0, 0, 0, 0, -0.015, -0.030),
         "head": (7.0, 0, 0, 0, -0.025, -0.042), "tail": (26.0, 0, 0), "jaw": 9.0}


def alert(t):
    def k(bone):
        a = ALERT[bone]
        up = tuple(-0.45 * v for v in a)  # it starts up before it lowers
        v = track(t, [(0, (0,) * len(a)), (0.10, up, "o"), (0.34, tuple(1.12 * x for x in a), "i"), (0.50, a, "o")])
        q = shudder(t, 0.34, 1.0)
        return tuple(x + (q * 2.2 if i == 0 else 0) for i, x in enumerate(v))
    j = track(t, [(0, 0.0), (0.12, -6.0), (0.36, 14.0, "i"), (0.50, ALERT["jaw"], "o")])
    return {"body": k("body"), "neck": k("neck"), "head": k("head"), "tail": k("tail"), **jaws_at(j)}


DRAWN = {"body": (3.0, 0, 0, 0, 0.045, -0.085), "neck": (-4.0, 0, 0, 0, 0.040, -0.012),
         "head": (-6.0, 0, 0, 0, 0.085, -0.010), "tail": (40.0, 0, 0)}


def wind(t):
    out = {}
    for bone, d in DRAWN.items():
        a = ALERT[bone]
        v = track(t, [(0, a), (0.30, d, "s"), (0.55, d)])
        out[bone] = v
    buzz = shudder(t, 0.30, 0.006, 13, 9)
    y = out["head"]
    out["head"] = (y[0], y[1], y[2], y[3], y[4] + buzz, y[5])
    # shut with a clack twice (the sounds are at 0 and 0.27), then wide
    j = track(t, [(0, ALERT["jaw"]), (0.04, 26.0, "o"), (0.08, -12.0, "i"), (0.12, -9.0), (0.20, 27.0, "o"),
                  (0.26, 29.0), (0.30, -12.0, "i"), (0.34, -9.0), (0.46, 36.0, "b"), (0.55, 36.0)])
    out["tail"] = (out["tail"][0] + 6 * wave(t, 0.2) * min(1, t * 4), 14 * wave(t, 0.28), 0)
    out.update(jaws_at(j))
    return out


def bite(t):
    def tr(bone, hit, back):
        return track(t, [(0, DRAWN[bone]), (0.10, hit, "i"), (0.16, back, "o"), (0.35, back)])
    # 0.35 m of thrust in the neck and the ram, past the drawn-back place
    body = tr("body", (8.0, 0, 0, 0, -0.045, -0.05), (7.0, 0, 0, 0, -0.030, -0.05))
    neck = tr("neck", (2.0, 0, 0, 0, -0.265, -0.008), (2.0, 0, 0, 0, -0.225, -0.008))
    head = tr("head", (3.0, 0, 0, 0, -0.085, -0.004), (2.0, 0, 0, 0, -0.075, -0.008))
    q = shudder(t, 0.10, 1.0, 12, 11)
    head = (head[0] + 3.0 * q, head[1], head[2] + 4.0 * q, head[3], head[4] + 0.022 * q, head[5])
    j = track(t, [(0, 36.0), (0.05, 40.0, "o"), (0.10, -13.0, "i"), (0.18, -8.0), (0.35, -11.0)])
    tl = track(t, [(0, (40.0, 0, 0)), (0.08, (55.0, 10, 0)), (0.20, (-30.0, -12, 0), "i"), (0.35, (-8.0, 6, 0), "o")])
    return {"body": body, "neck": neck, "head": head, "tail": tl, **jaws_at(j)}


def hurt(t):
    def hit(peak):
        zero = (0,) * len(peak)
        return track(t, [(0, zero), (0.07, peak, "o"), (0.15, tuple(0.75 * v for v in peak)),
                         (0.32, tuple(-0.16 * v for v in peak)), (0.40, zero)])
    head = hit((-14.0, 38.0, 17.0, 0.02, 0.055, 0.015))
    q = shudder(t, 0.08, 1.0, 10, 9)
    head = (head[0], head[1] + 6 * q, head[2], head[3], head[4], head[5])
    return {"body": hit((-6.0, 5.0, 8.0, 0.015, 0.045, -0.035)), "neck": hit((-7.0, 15.0, 4.0, 0, 0.03, 0)),
            "head": head,
            "tail": track(t, [(0, (0, 0, 0)), (0.10, (30, -35, 0), "o"), (0.24, (-12, 24, 0)), (0.40, (0, 0, 0))]),
            **jaws_at(track(t, [(0, 0.0), (0.06, 24.0, "o"), (0.18, 16.0), (0.28, -10.0, "i"), (0.40, 0.0)]))}


def clips():
    return [Clip("Idle", 3.0, idle, True), Clip("Sleep", 4.0, sleep, True), Clip("Alert", 0.5, alert),
            Clip("Wind", 0.55, wind), Clip("Bite", 0.35, bite), Clip("Hurt", 0.40, hurt)]


LOOK, SCALE, STILL = (0, -0.20, 0.42), 2.10, 1.55
