"""The sower: a three-legged planting machine that fires its stakes. A drum of them lies along
its back, a launcher hangs on one side, and a single lens looks round on a stalk."""
import math

from foe_kit import *  # noqa: F401,F403
from foe_stake import stake

NAME = "foe_sower"
TRIS = 16000
LEGS = ("A", "B", "C")
OUT = {"A": V(0, -1, 0), "B": V(0.866, 0.5, 0), "C": V(-0.866, 0.5, 0)}
SEG = 0.54
DRUM = V(0.035, 0.03, 1.135)
PIVOT = V(-0.315, 0.04, 1.075)
MOUTH = V(-0.315, -0.60, 1.075)


def joints():
    J = {"root": (0, 0, 0), "body": (0, 0, 0.86), "drum": tuple(DRUM), "arm": tuple(PIVOT),
         "muzzle": tuple(MOUTH), "head": (0.215, -0.10, 1.25)}
    P = {"body": "root", "drum": "body", "arm": "body", "muzzle": "arm", "head": "body"}
    for leg in LEGS:
        o = OUT[leg]
        hip = o * 0.19 + V(0, 0, 0.83)
        ank = o * 0.62 + V(0, 0, 0.095)
        u = (ank - hip).normalized()
        pole = o + V(0, 0, 0.55)
        pole = (pole - u * pole.dot(u)).normalized()
        h = math.sqrt(SEG ** 2 - ((ank - hip).length / 2) ** 2)
        J.update({"upper." + leg: tuple(hip), "lower." + leg: tuple((hip + ank) / 2 + pole * h),
                  "foot." + leg: tuple(ank)})
        P.update({"upper." + leg: "body", "lower." + leg: "upper." + leg, "foot." + leg: "lower." + leg})
    return J, P


LEG_BONES = [("upper." + s, "lower." + s, "foot." + s) for s in LEGS]


def hub(b):
    """The turntable the three legs hang from, the engine under it and the drum's cradle."""
    b.cyl((0, 0, 0.775), (0, 0, 0.885), 0.175, BLACK, n=18, bevel=0.010)
    b.cyl((0, 0, 0.880), (0, 0, 0.915), 0.195, IRON, n=18, bevel=0.005)
    for k in range(12):
        a = k * math.pi / 6
        b.cyl((math.cos(a) * 0.178, math.sin(a) * 0.178, 0.915), (math.cos(a) * 0.178, math.sin(a) * 0.178, 0.924),
              0.009, STEEL, n=6)
    # slung under: the hydraulic pack, its tank and a drain
    b.hull([(x, y, z) for x, y, z in [(s * 0.115, t, 0.775) for s in (-1, 1) for t in (-0.10, 0.12)]
            + [(s * 0.085, t, 0.645) for s in (-1, 1) for t in (-0.07, 0.09)]], OLIVE, 0.014)
    b.cyl((-0.10, 0.13, 0.715), (0.10, 0.13, 0.715), 0.052, ORANGE, n=14, bevel=0.010)
    b.cyl((0, -0.02, 0.60), (0, -0.02, 0.65), 0.022, IRON, n=8)
    b.chips((0, -0.105, 0.715), (0, -1, -0.3), (0.085, 0, 0), (0, 0, 0.04), 5, 0.012)
    for leg in LEGS:  # hip yokes
        o = OUT[leg]
        side = V(-o.y, o.x, 0)
        for s in (-1, 1):
            b.hull([o * r + side * (s * 0.056 + t) + V(0, 0, z) for t in (-0.011, 0.011) for r, z in
                    ((0.12, 0.79), (0.12, 0.895), (0.215, 0.80), (0.215, 0.865))], BLACK, 0.004)
        b.box(tuple(o * 0.172 + V(0, 0, 0.83)), (0.03, 0.03, 0.06), HAZ, 0.004,
              r=Matrix.Rotation(math.atan2(o.x, -o.y), 3, "Z"))
    # cradle: two saddles and the rails under the drum
    for y in (-0.165, 0.245):
        b.hull([(DRUM.x + x, y + t, z) for t in (-0.022, 0.022) for x, z in
                ((-0.13, 0.91), (0.13, 0.91), (-0.175, 0.99), (0.175, 0.99), (-0.09, 0.925), (0.09, 0.925))], ORANGE, 0.006)
        b.chips((DRUM.x, y - 0.023, 0.95), (0, -1, 0), (0.12, 0, 0), (0, 0, 0.028), 4, 0.010)
    for s in (-1, 1):
        b.beam((DRUM.x + s * 0.15, -0.20, 0.975), (DRUM.x + s * 0.15, 0.29, 0.975), (1, 0, 0), 0.026, 0.026, IRON)
    b.number((DRUM.x + 0.0, -0.1885, 0.950), (1, 0, 0), (0, 0, 1), "34", 0.050)
    # the shoulder the launcher hangs on
    b.beam((-0.10, 0.04, 0.90), (-0.248, 0.04, 1.06), (0, 1, 0), 0.11, 0.07, BLACK, w2=0.085, d2=0.055)
    b.cyl((-0.215, 0.04, 1.075), (-0.262, 0.04, 1.075), 0.060, IRON, n=14, bevel=0.004)
    for s in (-1, 1):
        b.tube([(s * 0.07, 0.10, 0.70), (s * 0.19, 0.19, 0.74), (s * 0.17, 0.16, 0.89)], 0.014, RUBBER)
    b.tube([(-0.09, 0.13, 0.74), (-0.20, 0.17, 0.90), (-0.29, 0.13, 1.03), (-0.315, 0.075, 1.115)], 0.012, RUBBER)
    # a little mast of rust: the lamp post it lost long ago
    b.cyl((0.14, 0.16, 0.91), (0.145, 0.19, 1.02), 0.016, RUST, n=8)
    b.on("body")


def drum(b):
    """Eight stakes in an open revolver: end plates, a spindle, straps."""
    c = DRUM
    for y in (-0.185, 0.215):
        b.cyl((c.x, y - 0.014, c.z), (c.x, y + 0.014, c.z), 0.172, OLIVE, n=24, bevel=0.005)
        b.ring((c.x, y, c.z), (0, 1, 0), 0.172, 0.011, IRON, 24, 5)
    b.cyl((c.x, -0.235, c.z), (c.x, 0.265, c.z), 0.034, IRON, n=12, bevel=0.004)
    b.cyl((c.x, -0.245, c.z), (c.x, -0.232, c.z), 0.020, STEEL, n=6)
    for k in range(8):
        a = k * math.pi / 4 + math.pi / 8
        d = V(math.cos(a), 0, math.sin(a))
        at = c + d * 0.190
        stake(b, V(at.x, 0.005, at.z), (0, -1, 0))
        for y in (-0.185, 0.215):  # the clip that holds it
            b.ring((at.x, y, at.z), (0, 1, 0), 0.030, 0.008, BLACK, 10, 4)
            b.beam(c + d * 0.155 + V(0, y - c.y, 0), at - d * 0.022 + V(0, y - c.y, 0), (0, 1, 0), 0.022, 0.018, BLACK, 0.0)
        # ratchet teeth on the back plate
        t = V(-d.z, 0, d.x)
        o = V(c.x, 0.236, c.z)
        b.hull([o + d * 0.10 + t * 0.022 + V(0, y, 0) for y in (0, 0.012)]
               + [o + d * 0.14 - t * 0.012 + V(0, y, 0) for y in (0, 0.012)]
               + [o + d * 0.10 - t * 0.022 + V(0, y, 0) for y in (0, 0.012)], STEEL, 0.001)
        b.chips((c.x + d.x * 0.10, -0.200, c.z + d.z * 0.10), (0, -1, 0), (t.x * 0.03, 0, t.z * 0.03),
                (d.x * 0.04, 0, d.z * 0.04), 2, 0.012)
    b.on("drum")


def launcher(b):
    p = PIVOT
    x = p.x
    b.pin(p, (1, 0, 0), 0.052, 0.085, BLACK, 4)
    # breech block and the barrel: an open-topped rail with hoops
    b.hull([(x + s * w, y, z) for s in (-1, 1) for w, y, z in (
        (0.052, 0.14, 1.035), (0.052, 0.14, 1.125), (0.062, 0.04, 1.135), (0.062, -0.10, 1.130),
        (0.055, -0.13, 1.045), (0.058, 0.05, 1.025))], ORANGE, 0.010)
    b.cyl((x, 0.12, 1.075), (x, 0.19, 1.075), 0.036, BLACK, n=12, bevel=0.004)  # the air bottle's neck
    b.cyl((x, 0.18, 1.075), (x, 0.30, 1.075), 0.058, IRON, n=14, bevel=0.022)
    b.cyl((x, -0.12, 1.075), (x, -0.575, 1.075), 0.038, BLACK, n=12)
    for y in (-0.19, -0.33, -0.47):
        b.cyl((x, y - 0.014, 1.075), (x, y + 0.014, 1.075), 0.048, IRON, n=12, bevel=0.003)
    b.cyl((x, -0.555, 1.075), (x, -0.615, 1.075), 0.052, HAZ, n=12, bevel=0.004)
    b.cyl((x, -0.612, 1.075), (x, -0.622, 1.075), 0.030, "pbr_painted_metal.dark", n=10)
    for s in (-1, 1):  # guide rods
        b.cyl((x + s * 0.040, -0.08, 1.122), (x + s * 0.040, -0.57, 1.122), 0.009, STEEL, n=6)
    b.ram((x, 0.02, 1.015), (x, -0.33, 1.032), 0.020)
    b.box((x - 0.0635, -0.035, 1.082), (0.004, 0.13, 0.050), BLACK, 0.001)
    b.number((x - 0.0665, -0.035, 1.082), (0, -1, 0), (0, 0, 1), "34", 0.034)
    # the lit strip along the mouth, outside and in front
    b.box((x - 0.050, -0.515, 1.075), (0.008, 0.070, 0.016), GLOW, 0.001)
    b.box((x - 0.046, -0.515, 1.075), (0.010, 0.086, 0.030), BLACK, 0.002)
    b.chips((x - 0.063, 0.02, 1.11), (-1, 0, 0), (0, 0.08, 0), (0, 0, 0.018), 4, 0.010)
    b.on("arm")


def head(b):
    """One lens in a hooded can, on a stalk that lets it look past the drum."""
    base = V(0.215, -0.10, 1.25)
    b.beam((0.13, -0.09, 0.90), (0.215, -0.10, 1.23), (0, 1, 0), 0.040, 0.046, BLACK, w2=0.032, d2=0.034)
    b.on("body")
    b.pin(base, (0, 1, 0), 0.034, 0.055, IRON)
    b.beam(base, (0.205, -0.10, 1.47), (1, 0, 0), 0.028, 0.030, OLIVE, 0.004)
    b.tube([(0.24, -0.08, 1.24), (0.275, -0.06, 1.36), (0.235, -0.045, 1.49)], 0.008, RUBBER)
    c = V(0.200, -0.115, 1.525)
    b.cyl(c + V(0, 0.075, 0), c + V(0, -0.075, 0), 0.066, ORANGE, n=16, bevel=0.012)
    b.cyl(c + V(0, -0.070, 0), c + V(0, -0.100, 0), 0.070, BLACK, n=16, bevel=0.004)
    b.cyl(c + V(0, -0.095, 0), c + V(0, -0.106, 0), 0.047, LENS, r2=0.040, n=16)
    b.ring(c + V(0, -0.103, 0), (0, 1, 0), 0.050, 0.006, STEEL, 16, 5)
    b.hull([c + V(s * w, y, z) for s in (-1, 1) for w, y, z in
            ((0.070, -0.02, 0.045), (0.045, -0.02, 0.074), (0.062, -0.135, 0.050), (0.040, -0.135, 0.070))], BLACK, 0.003)
    b.cyl(c + V(0, 0.070, 0), c + V(0, 0.092, 0), 0.042, IRON, n=12, bevel=0.004)
    b.chips(c + V(0.0655, 0.0, 0), (1, 0, 0), (0, 0.055, 0), (0, 0, 0.022), 4, 0.010)
    b.on("head")


def legs(b, J):
    for leg in LEGS:
        o = OUT[leg]
        hip, knee, ank = (Vector(J[n + leg]) for n in ("upper.", "lower.", "foot."))
        side = V(-o.y, o.x, 0)
        pole = (knee - (hip + ank) / 2).normalized()
        u1, u2 = (knee - hip).normalized(), (ank - knee).normalized()
        up, lo = "upper." + leg, "lower." + leg
        b.pin(hip, side, 0.058, 0.090, BLACK, 4)
        for s in (-1, 1):  # twin flat bars, braced
            b.beam(hip + side * s * 0.032, knee + side * s * 0.032, side, 0.018, 0.070, OLIVE, 0.004, d2=0.052)
        for f in (0.33, 0.70):
            b.cyl(hip.lerp(knee, f) - side * 0.032, hip.lerp(knee, f) + side * 0.032, 0.016, IRON, n=8)
        horn = knee + pole * 0.080 - u1 * 0.015
        b.ram(hip + pole * 0.082 + u1 * 0.07, horn, 0.026)  # all of it rides the thigh
        b.tube([hip + side * 0.06, hip.lerp(knee, 0.3) - pole * 0.055, hip.lerp(knee, 0.75) - pole * 0.05,
                knee - pole * 0.05], 0.010, RUBBER)
        b.chips(hip.lerp(knee, 0.5) + side * 0.0415, side, u1 * 0.16, side.cross(u1) * 0.024, 4, 0.010)
        b.chips(hip.lerp(knee, 0.5) - side * 0.0415, -side, u1 * 0.16, side.cross(u1) * 0.024, 3, 0.010)
        b.on(up)
        b.pin(knee, side, 0.050, 0.086, ORANGE, 4)
        b.cyl(knee - side * 0.015, knee + side * 0.015, 0.088, IRON, n=14)  # the cam the ram bears on
        b.hull([knee + side * i * 0.022 + q for i in (-1, 1) for q in
                (pole * 0.025, pole * 0.088 - u1 * 0.015, u2 * 0.10 + pole * 0.016, u2 * 0.02 - pole * 0.02)], IRON, 0.005)
        b.beam(knee, knee.lerp(ank, 0.62), side, 0.052, 0.062, ORANGE, w2=0.040, d2=0.046)
        b.cyl(knee.lerp(ank, 0.60), knee.lerp(ank, 0.68), 0.040, IRON, n=10, bevel=0.003)
        b.cyl(knee.lerp(ank, 0.62), ank, 0.022, STEEL, n=10)
        b.tube([knee - pole * 0.045, knee.lerp(ank, 0.3) - pole * 0.05, knee.lerp(ank, 0.66) - pole * 0.035,
                knee.lerp(ank, 0.88) - pole * 0.02], 0.009, RUBBER)
        w = side.cross(u2).normalized()
        b.chips(knee.lerp(ank, 0.3) + w * 0.031, w, u2 * 0.12, side * 0.022, 4, 0.010)
        b.chips(knee.lerp(ank, 0.3) - w * 0.031, -w, u2 * 0.12, side * 0.022, 3, 0.010)
        b.pin(ank, side, 0.032, 0.062, IRON)
        b.clump(knee.lerp(ank, 0.86) + pole * 0.010, 0.032, MUD, (0.8, 0.8, 1.3))
        b.on(lo)
        # foot: a dished plate on a short shank, a spade tooth toward the outside
        c = V(ank.x, ank.y, 0)
        b.cyl(c, c + V(0, 0, 0.022), 0.082, BLACK, n=14, bevel=0.004)
        b.cyl(c + V(0, 0, 0.020), c + V(0, 0, 0.046), 0.064, IRON, r2=0.030, n=14)
        b.cyl(c + V(0, 0, 0.040), ank, 0.023, IRON, n=8)
        for s in (-1, 1):
            b.beam(c + side * s * 0.030 + V(0, 0, 0.035), ank + side * s * 0.030 + V(0, 0, 0.012), o, 0.040, 0.012, BLACK, 0.002)
        b.hull([c + o * 0.065 + side * s * 0.030 + V(0, 0, z) for s in (-1, 1) for z in (0.002, 0.030)]
               + [c + o * 0.150, c + o * 0.142 + V(0, 0, 0.008)], STEEL, 0.002)
        for s in (-1, 1):
            d = (-o * 0.6 + side * s * 0.8).normalized()
            b.hull([c + d * 0.065 + d.cross(V(0, 0, 1)) * t + V(0, 0, z) for t in (-0.018, 0.018) for z in (0.002, 0.024)]
                   + [c + d * 0.122], STEEL, 0.002)
        b.clump(c + o * 0.040 + V(0, 0, 0.022), 0.044, MUD)
        b.clump(c - o * 0.050 + side * 0.02 + V(0, 0, 0.018), 0.030, MUD2)
        b.sawdust(c + V(0, 0, 0.024), 0.05, 0.05, 6, 0.008)
        b.on("foot." + leg)


def build():
    b = Build(NAME, seed=29)
    J, P = joints()
    hub(b)
    drum(b)
    launcher(b)
    head(b)
    b.on("body")
    b.bones.extend([])
    legs(b, J)
    return b, J, P


def pieces(J):
    hip, knee, ank = (Vector(J[n + "A"]) for n in ("upper.", "lower.", "foot."))
    return [
        ("body", NAME + "_p_body", ("body", "arm", "head"),
         [((0.035, 0.03, 0.99), (0, 0, 1), 0.07), ((0, -0.20, 0.83), (0, -1, 0), 0.04),
          ((0.175, 0.10, 0.83), (0.866, 0.5, 0), 0.04)], 700),
        ("drum", NAME + "_p_drum", ("drum",), [((DRUM.x, DRUM.y, DRUM.z - 0.13), (0, 0, -1), 0.05)], 600),
    ], (NAME + "_p_leg", ("upper.A", "lower.A", "foot.A"), [(hip, hip - knee, 0.045)],
        [("upper." + s, s) for s in LEGS], 800)


# ---- clips ------------------------------------------------------------------------
def idle(t):
    br = wave(t, 3.0)
    scan = track(t, [(0, 0.0), (0.2, -5.0), (0.7, 48.0, "b"), (1.25, 46.0), (1.95, -44.0, "b"), (2.5, -42.0), (3.0, 0.0)])
    nod = track(t, [(0, 0.0), (0.7, 7.0), (1.3, 10.0), (2.0, -4.0), (3.0, 0.0)])
    click = track(t, [(0, 0.0), (1.55, 0.0), (1.62, -4.0, "o"), (1.72, 6.0, "i"), (1.80, 0.0)])
    return {"body": (0.7 * br, 0, 1.3 * wave(t, 3.0, 0.25), 0, 0, 0.012 * br),
            "drum": (0, 0, click),
            "arm": (52.0 + 2.0 * wave(t, 3.0, -0.18), 0, 0),
            "muzzle": (0, 0, 0),
            "head": (nod, scan, -scan * 0.10)}


def sleep(t):
    br = wave(t, 4.0)
    return {"body": (3.0 + 0.5 * br, 0, 2.5, 0, 0, -0.27 + 0.008 * br),
            "drum": (0, 0, 10),
            "arm": (68.0 + br, 0, 0),
            "muzzle": (0, 0, 0),
            "head": (96.0 + 1.5 * br, 26.0, 6.0)}


LOW = 52.0  # the launcher's hang at rest; 0 is level


def alert(t):
    z = track(t, [(0, 0.0), (0.09, -0.045, "o"), (0.30, 0.070, "i"), (0.40, 0.038), (0.50, 0.040)])
    arm = track(t, [(0, LOW), (0.10, LOW + 9.0, "o"), (0.34, 24.0, "i"), (0.50, 28.0, "o")]) + shudder(t, 0.34, 4.0)
    nod = track(t, [(0, 0.0), (0.08, 18.0, "o"), (0.24, -12.0, "i"), (0.34, 6.0), (0.50, 4.0)])
    look = track(t, [(0, 0.0), (0.24, -10.0, "b"), (0.50, -10.0)])
    return {"body": (track(t, [(0, 0.0), (0.30, -4.0), (0.50, -2.0)]) + shudder(t, 0.30, 1.8), 0, 0, 0, 0, z),
            "drum": (0, 0, shudder(t, 0.30, 6.0)), "arm": (arm, 0, 0), "muzzle": (0, 0, 0),
            "head": (nod + shudder(t, 0.26, 5.0), look, 0)}


AIM = {"body": (3.0, -5.0, 0, 0, -0.02, -0.055), "head": (9.0, -22.0, -6.0)}


def wind(t):
    # one notch of the drum: the pawl draws back, it jumps and rings
    drum_roll = track(t, [(0, 0.0), (0.08, 0.0), (0.17, -8.0, "o"), (0.34, 49.0, "i"), (0.42, 43.0), (0.50, 45.0)])
    arm = track(t, [(0, 28.0), (0.16, 36.0, "o"), (0.56, -3.0, "s"), (0.68, 0.0), (0.80, 0.0)]) + shudder(t, 0.56, 3.5)
    brace = track(t, [(0, 0.0), (0.30, 0.3), (0.62, 1.0, "i"), (0.80, 1.0)])
    body = [a * brace for a in AIM["body"]]
    body[2] += shudder(t, 0.34, 3.5)
    body[5] += (1 - brace) * 0.04
    z = [track(t, [(0, a), (0.45, b), (0.80, b)]) for a, b in zip((4.0, -10.0, 0.0), AIM["head"])]
    return {"body": tuple(body), "drum": (0, 0, drum_roll), "arm": (arm, 0, 0), "muzzle": (0, 0, 0), "head": tuple(z)}


def shoot(t):
    kick = track(t, [(0, 0.0), (0.05, 1.0, "o"), (0.13, 0.72), (0.30, -0.14), (0.40, 0.03), (0.45, 0.0)])
    q = shudder(t, 0.05, 1.0, 13, 10)
    body = list(AIM["body"])
    body[0] -= 8.0 * kick
    body[2] += 3.0 * q
    body[4] += 0.055 * kick
    z = list(AIM["head"])
    z[0] -= 13.0 * kick
    notch = track(t, [(0, 45.0), (0.17, 45.0), (0.22, 39.0, "o"), (0.34, 93.0, "i"), (0.40, 88.0), (0.45, 90.0)])
    return {"body": tuple(body), "drum": (0, 0, notch),
            "arm": (-13.0 * kick + 3.0 * q, 0, 0, 0, 0.11 * kick, 0.0), "muzzle": (0, 0, 0), "head": tuple(z)}


def hurt(t):
    def hit(peak, rest=None):
        rest = rest or (0,) * len(peak)
        over = tuple(r - 0.18 * (p - r) for p, r in zip(peak, rest))
        return track(t, [(0, rest), (0.08, peak, "o"), (0.17, tuple(r + 0.7 * (p - r) for p, r in zip(peak, rest))),
                         (0.34, over), (0.45, rest)])
    q = shudder(t, 0.09, 1.0, 10, 9)
    body = hit((-10.0, 8.0, 11.0, 0.01, 0.07, -0.07))
    head_ = hit((-30.0, 42.0, 18.0))
    return {"body": body, "drum": (0, 0, hit((22.0,))[0] + 9 * q),
            "arm": (hit((18.0,), (28.0,))[0] + 8 * q, 0, hit((-7.0,))[0]), "muzzle": (0, 0, 0),
            "head": (head_[0], head_[1] + 9 * q, head_[2])}


def clips():
    return [Clip("Idle", 3.0, idle, True), Clip("Sleep", 4.0, sleep, True), Clip("Alert", 0.5, alert),
            Clip("Wind", 0.8, wind), Clip("Shoot", 0.45, shoot), Clip("Hurt", 0.45, hurt)]


LOOK, SCALE, STILL = (0, 0, 0.82), 2.05, 2.2
