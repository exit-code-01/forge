#!/usr/bin/env python3
"""Generates the Spillway's canyon as ONE piece of rock: assets/models/spl_terr_*.glb, and what grows on
it: assets/scripts/spillway_green.lua.

Run:   python tools/gen_dam_rock.py [--fast] [--rim]      (numpy, scipy, scikit-image; Blender for the reduction)

Same method, noise and rock beds as the valley (tools/gen_terrain.py, which this file imports): the canyon is
a function F(x, y, z), negative in rock; marching cubes takes its zero surface, Blender thins it out and the
turf / soil / rock borders are cut in as smooth lines. World coordinates around (800, 0, 0): spawn there,
scale 1. The triangles are also the colliders.

Two parts: the foot of the dam (the plaza, the rock on both sides of the gorge, the caravan's terrace) at
0.5 m, and the shores of the reservoir at 1 m.

WHAT MUST STAY (spillway.lua and tools/dev/test_spillway.lua count on it; check() fails the run otherwise):
the hide and the terrace at their heights (CONTRACT), clear air over the stairs, the crest, the rails, the
gorge and the plate (AIR), and no way out of the canyon on foot. The last is not left to the rock alone: its
beds are ledges, and a jump of 1.5 m climbs any of them. rim() (gen_rim.py) draws a line round every place one may stand,
a hand's breadth before the rock at body height, and writes it as upright colliders to
assets/scripts/spillway_rim.lua. tools/dev/audit_ground.py checks the result in the running game. The paving, the dam and the concrete of the
three sub-areas are not rock: spillway.lua and tools/blender/build_dam.py build them.
"""
import os
import sys

import numpy as np
from scipy import ndimage

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_terrain as gt  # noqa: E402
from gen_terrain import n2, noise, rrect, smax, smin, sstep  # noqa: E402

gt.OX = 800.0
MODELS = os.environ.get("FORGE_DAM_OUT", gt.MODELS)
MAP = 0.25
MX0, MX1, MZ0, MZ1 = 728.0, 896.0, -196.0, 62.0
NEAR = (734.0, 872.0, -5.0, 37.0, -62.0, 56.0)      # x, y, z ranges of the two parts
FAR = (732.0, 892.0, 6.0, 41.0, -192.0, -58.0)
FLOOR, TERRACE_Y, LAKE = 1.0, 9.0, 8.6

# the rock on both sides of the gorge: x0, x1, z0, z1, top. The lane between them is x 794 .. 806.
MASS_W, MASS_E = (783.0, 794.0, -28.6, -6.0, 5.6), (806.0, 813.0, -28.6, -6.0, 6.9)
CHUTE = (786.6, 791.4)  # x: the jammed gate's water runs down the dam here and over the west rock ...
FALL = (788.2, 795.0, -15.6, -8.7)  # ... and falls into this notch in the gorge's side (x0, x1, z0, z1)
HIDE = [(761.4, 766.4, 33.25, 36.6, 1.9), (759.4, 762.8, 33.45, 36.8, 2.8)]  # two steps up to a data core
SPURS = [(817.5, 826.0, 28.6, 41.0, 6.2, 141), (833.4, 843.0, 9.5, 17.5, 8.2, 143), (757.0, 763.6, 9.0, 13.6, 4.2, 145)]
# where the wall falls back and a cone of rubble comes down: x, z at the wall's foot, half width, depth, height, reach
GULLIES = [(812.5, 37.0, 4.6, 5.0, 2.6, 6.5), (841.5, 23.5, 4.6, 4.6, 3.6, 7.5), (758.5, 20.5, 4.0, 3.6, 2.5, 5.0), (841.5, 1.5, 3.2, 3.0, 2.2, 4.6),
           (786.0, 37.5, 4.4, 4.2, 1.5, 3.4)]
# level ground that is used: soil and rubble stay off it
CLEAR = [(760, 814, -6, 5.0), (764, 838, -6, 1.2), (758, 809, 29.4, 33.3), (795, 810, 26.0, 34.6), (786, 814, -6, 30), (772, 830, 4, 24)]
CONTRACT = [(764.6, 34.4, 1.9, .05), (761.3, 34.5, 2.8, .05), (851.5, -31.5, 9.0, .03), (849.2, -31.5, 9.0, .03), (845.5, -31.0, 9.0, .03), (842, -32, 9.0, .03)]
AIR = [(760.02, 764, 1.3, 12.0, -7.0, -0.2), (760.05, 764, 9.3, 12, -29.0, -23.0), (794.15, 805.85, 0.9, 9.0, -15.0, -6.2), (796.4, 803.6, -0.9, 1.0, -15.0, -6.2), (794.4, 805.6, 1.2, 9, -28, -15.2),
       (761.4, 806, 1.12, 5.2, 29.9, 33.1), (797, 809, 1.12, 7.0, 27.5, 34.4), (841.2, 860, 9.12, 13, -35.4, -27.8), (764, 836, 1.15, 9, -4.6, 1.0),
       (636, 759.0, 0.8, 4.9, 29.9, 33.1), (767.5, 831, 1.15, 12, 1.0, 24.0), (760.1, 840, 9.3, 14, -37, -28.2)]


# ---- places off the path, cut out of the west wall. Each is a union of capsules (x, z, x, z, radius) in plan.
# THE SHOULDER: from the crest's west end up to a wooded shelf over the stairs, and down to a cove on the lake.
SHOULDER = [(761.0, -30.4, 755.0, -30.2, 2.7), (755.5, -28.5, 753.6, -23.0, 3.2), (753.4, -23.5, 752.8, -14.0, 4.9), (757.0, -23.0, 757.0, -13.0, 3.4),
            (754.0, -31.0, 753.4, -39.0, 1.9), (754.4, -43.0, 760.5, -43.4, 4.6)]
SHELF_Z = (-27.6, -10.2)  # its cliff over the stairs stands straight between these
FENCE_X = 747.7           # west of it the ground climbs on, too densely grown to walk (the fence: spillway_places.lua)
WOOD = (733.0, FENCE_X + 1.0, -30.5, -10.6)
GROUND = [(760, -30.5, 9.0), (760, -28.2, 9.0), (757.6, -31, 9.25), (754, -31.5, 9.8), (753.6, -36, 9.5), (753.5, -39, 9.2), (756, -44, 8.98), (759.2, -43.5, 8.55),
          (763, -43, 7.2), (750.4, -43.5, 9.6), (755.6, -27.4, 10.9), (753.6, -23.4, 12.2), (752, -12, 12.6), (757.5, -20, 12.3), (749, -20, 12.6), (757, -12, 12.45), (749, -12, 12.8)]
# THE LEDGE over the yard, and the steps up to it from the spur beside the winch: x0, x1, z0, z1, top
LEDGE = [(755.0, 4.9, 755.0, 8.2, 3.5)]
LEDGE_Y = 6.4
STAIR = [(759.2, 762.6, 13.4, 16.6, 2.2), (758.6, 762.2, 10.2, 13.8, 3.3), (756.0, 759.6, 9.9, 13.0, 4.4), (753.4, 756.6, 9.6, 12.6, 5.4)]
# THE ALLEY between the hall and the east wall
ALLEY = (838.0, 844.3, -19.6, 0.0)


def capsules(x, z, parts):
    return np.minimum.reduce([gt.seg(x, z, p[:2], p[2:4]) - p[4] for p in parts])


class Maps:
    pass


def at(a, x, z):
    return ndimage.map_coordinates(a, [(x - MX0) / MAP, (z - MZ0) / MAP], order=1, mode="nearest")


def rect_d(x, z, r):  # distance outside a rectangle, 0 inside
    return np.maximum(rrect(x, z, *r), 0)


def lake_line(z):  # the reservoir narrows and winds away from the dam: centre and half width
    t = np.clip(-37.0 - z, 0, None)
    c = 811.0 - 13.0 * sstep(t / 45) + 16.0 * sstep((t - 55) / 60)
    w = 53.0 - 23.0 * sstep(t / 50) + 6.0 * np.sin(t / 19.0) * sstep(t / 30) - 10.0 * sstep((t - 80) / 40)
    return c, w


def build_maps():
    m = Maps()
    x, z = np.meshgrid(np.arange(MX0, MX1 + .01, MAP), np.arange(MZ0, MZ1 + .01, MAP), indexing="ij")
    x, z = x.astype(np.float32), z.astype(np.float32)
    c, w = lake_line(z)
    plaza = -rrect(x, z, 760, 840, -48, 36, 3.0)
    terrace = -rrect(x, z, 836, 863.6, -48, -26.2, 1.5)
    lake = np.minimum(np.minimum(w - np.abs(x - c), -33.0 - z), z + 168.0)
    ring = smax(smax(plaza, terrace, 0.6), lake, 2.5)
    ring = smax(ring, -rrect(x, z, *ALLEY, 1.2), 0.8)
    # headlands and coves, held back where something stands or runs along the wall
    head = 3.4 * n2(x, z, 13.0, 11) + 1.5 * n2(x, z, 5.0, 13) + 1.5
    hold = np.zeros_like(x)
    for r, soft in (((752, 770, -38, 3.5), 4.0), ((752, 768, 28.6, 40), 2.0), ((838, 868, -40, -22), 3.0)):
        hold = np.maximum(hold, 1 - sstep(rect_d(x, z, r) / soft))
    head = np.where((x < 811) & (z > 24), np.maximum(head, -0.4), np.maximum(head, -2.0))
    for gx, gz, gw, gd, _, _ in GULLIES:
        along = np.abs(z - gz) if min(abs(gx - 760), abs(gx - 840)) < 4 and gz < 34 else np.abs(x - gx)
        head = head + np.where(np.hypot(x - gx, z - gz) < 14, gd * np.clip(1 - (along / gw) ** 1.6, 0, 1), 0)
    m.hold = hold
    m.ring = ring + head * (1 - hold)
    m.upper = head * hold  # what the wall does above head height there
    # the walls: two benches, a rim; low in the south-west, where the sun stands
    a, b, e = n2(x, z, 15, 21), n2(x, z, 11, 23), n2(x, z, 21, 25)
    far = sstep((-37.0 - z) / 30)
    m.h1 = 6.8 + 2.4 * a + 8.0 * sstep((-24.0 - z) / 8)
    m.b1 = np.clip(1.7 + 3.4 * b, 0.0, 4.6)
    m.h2 = m.h1 + 5.2 + 2.2 * n2(x, z, 9, 27)
    m.b2 = np.clip(2.4 + 3.6 * n2(x, z, 13, 29), 0.3, 5.2)
    top = 24.0 + 8.0 * e + 3.5 * n2(x, z, 6.5, 28)
    sun = np.where(z > -30, 1.0, 0.0) * np.maximum(sstep((772 - x) / 8), sstep((z - 27) / 5) * sstep((800 - x) / 14))
    m.top = top * (1 - sun) + sun * (13.2 + 2.6 * e + 2.2 * n2(x, z, 6.5, 28))
    for tx, tz, th, tr in ((746, -46, 11, 13), (874, -34, 9, 13), (846, 46, 7, 13), (742, -100, 8, 18), (858, -92, 10, 17), (826, -176, 14, 26)):
        m.top = m.top + th * sstep(1 - np.hypot(x - tx, z - tz) / tr)
    horn = sstep((761.5 - x) / 1.5) * sstep((x - 733) / 3) * np.minimum(sstep((z + 14.5) / 3.5), sstep((3.4 - z) / 2.2))  # between shelf and ledge: nobody
    m.top = np.maximum(m.top, horn * (17.2 + 1.2 * n2(x, z, 4.0, 91)))  # gets from the yard round the crown gate
    over = sstep((x - 838) / 3) * np.minimum(sstep((z + 29) / 4), sstep((-5 - z) / 4))  # over alley and terrace: no bench within a jump
    m.h1, m.h2, m.upper = m.h1 + 14 * horn + 11 * over, m.h2 + 14 * horn + 11 * over, m.upper * (1 - horn)
    m.calm = 1 - 0.6 * horn
    from scipy.interpolate import RBFInterpolator
    q = np.array(GROUND)
    sx, sz = x[::8, ::8], z[::8, ::8]
    h = RBFInterpolator(q[:, :2], q[:, 2], smoothing=0.4)(np.stack([np.clip(sx, FENCE_X, 764), np.clip(sz, -46, -10)], -1).reshape(-1, 2)).reshape(sx.shape)
    g = np.stack([(x - MX0) / MAP / 8, (z - MZ0) / MAP / 8])
    west = np.clip(FENCE_X - x, 0, None)
    m.sg = ndimage.map_coordinates(h, g, order=1, mode="nearest") + 0.36 * west + (0.10 + 0.05 * np.minimum(west, 8)) * n2(x, z, 3.2, 93) * sstep((x * -1 + 759) / 2)
    m.sg = np.where((x > 757.0) & (z > -34.4) & (z < -26.5), np.maximum(m.sg, 9.03), m.sg)  # (flush with the crest's deck)
    m.sd = np.minimum(capsules(x, z, SHOULDER), rrect(x, z, *WOOD, 2.0)) + 0.35 * n2(x, z, 3.0, 95) * sstep((759.5 - x) / 2)
    m.shelf = np.minimum(z - SHELF_Z[0], SHELF_Z[1] - z)
    m.ld = capsules(x, z, LEDGE) + 0.3 * n2(x, z, 2.6, 97)
    m.path = capsules(x, z, [(761, -30.3, 755.5, -30, 0), (755.5, -30, 753.8, -24, 0), (753.8, -24, 755.4, -16, 0), (754.5, -31, 753.4, -39, 0), (753.4, -39, 757.0, -43, 0)])
    # ground: under the paving in the middle, over it toward the walls
    clear = np.minimum.reduce([rect_d(x, z, r) for r in CLEAR])
    free = sstep((clear - 0.2) / 2.0)
    foot = np.clip(m.ring, 0, None)
    reach = 3.4 + 2.6 * n2(x, z, 7.5, 41) + 1.0 * n2(x, z, 2.3, 43)
    soil = np.clip((reach - foot) * 0.17, -0.45, 0.42)
    apron = np.clip(1.0 + 1.8 * n2(x, z, 8, 45), 0.0, 2.6)
    talus = np.clip(apron - foot * 0.62, 0, None)
    for gx, gz, _, _, th, rch in GULLIES:
        d = np.hypot(x - gx, z - gz) * (1 + 0.16 * n2(x, z, 2.6, 47))
        talus = np.maximum(talus, np.clip(th * (1 - d / rch), 0, None))
    for r in (MASS_W, MASS_E):  # crumbs at the feet of the gorge's rock
        d = rect_d(x, z, (r[0] + 1.2, r[1] - 1.6, r[2], r[3]))
        talus = np.maximum(talus, np.where(z > -6.4, np.clip(0.55 + 0.5 * n2(x, z, 2.4, 49) - d * 0.62, 0, None), 0))
        free = np.maximum(free, np.where((d < 1.3) & (z > -6.6), 1.0, 0.0))
    talus = talus * free
    m.talus = talus
    g = FLOOR + np.where(free > 0, soil * free - 0.45 * (1 - free), -0.45) + talus
    rails = 1 - sstep(rect_d(x, z, (757, 808, 29.9, 33.0)) / 0.8)
    g = np.where(rails > 0, np.minimum(g, FLOOR - 0.35 * rails), g)
    alley = (x > 839.0) & (z > -26.0)  # (beside the hall there is ground, too)
    g = np.where((z < -6.05) & ~alley, -4.3, np.where((z < -6.05) & alley, FLOOR + 0.08 + np.clip(soil, 0, 0.3) + talus + 1.7 * sstep((-15.5 - z) / 4.5), g))
    g = np.where((z < -36) & (x < 868), 3.0 + 1.6 * n2(x, z, 9, 55), g)
    m.g = g
    m.soil = np.where((z > -6.05) | alley, soil, -9)
    m.clear = clear

    def bulge(r, seed, amp):
        return rrect(x, z, *r[:4], 0.8) - amp * np.clip(0.35 + 1.1 * n2(x, z, 4.5, seed) + 0.5 * n2(x, z, 1.8, seed + 1), -0.6, 1.2)
    m.mw = bulge(MASS_W, 57, 0.5)
    m.me = bulge(MASS_E, 59, 0.45)
    back = sstep((-20.0 - z) / 6)
    m.mw_t = MASS_W[4] + (0.5 + 1.1 * n2(x, z, 4.5, 61)) * sstep((np.abs(x - 789) - 2.0) / 1.4) * (1 - 0.4 * back) - 0.35 * sstep((-6 - z - 1) / 3) * (np.abs(x - 789) < 2.6)
    m.me_t = MASS_E[4] + 0.3 + 0.9 * n2(x, z, 4.5, 63)
    m.fall = rrect(x, z, *FALL, 1.2) + 0.7 * n2(x, z, 2.2, 65)
    m.spurs = [(rrect(x, z, *s[:4], 1.4) - 1.1 * np.clip(0.2 + n2(x, z, 4.2, s[5]) + 0.5 * n2(x, z, 1.8, s[5] + 1), -0.7, 1.2),
                s[4] + 2.0 * n2(x, z, 4.0, s[5] + 2) - 0.45 * np.minimum(rect_d(x, z, (s[0] + 3, s[1] - 3, s[2] + 3, s[3])), 4)) for s in SPURS]
    m.hide = [rrect(x, z, *h[:4], 0.5) - 0.12 * n2(x, z, 1.6, 67 + i) for i, h in enumerate(HIDE)]
    m.terr = rrect(x, z, 839.4, 866, -36.9, -20, 0.4)
    m.terr_t = TERRACE_Y + 0.5 * np.clip(0.7 + n2(x, z, 4, 71), 0, 2) * sstep((np.maximum(np.abs(x - 850.5) - 9.6, np.abs(z + 31.6) - 3.9)) / 1.4)
    m.stone = np.full_like(x, 9.0)
    for bx, by, bz, size in BOULDERS:
        m.stone = np.minimum(m.stone, np.hypot(x - bx, z - bz) - size)
    for k, v in list(vars(m).items()):
        if isinstance(v, np.ndarray):
            setattr(m, k, v.astype(np.float32))
    return m


def boulder_list():
    r, out = np.random.default_rng(83), []
    for gx, gz, _, _, th, reach in GULLIES:
        inward = np.array([1.0, 0]) if gx < 765 else np.array([-1.0, 0]) if gx > 838 else np.array([0, -1.0])
        for _ in range(5):
            a, d = r.uniform(-1.0, 1.0), reach * r.uniform(0.5, 1.15)
            v = np.array([inward[0] * np.cos(a) - inward[1] * np.sin(a), inward[0] * np.sin(a) + inward[1] * np.cos(a)]) * d
            out.append((gx + v[0], gz + v[1], r.uniform(0.35, 1.1)))
    for x, z, s in ((830.5, 21.5, 1.5), (829.4, 8.4, 1.2), (827.6, 28.4, 1.0), (815.2, 29.6, 1.1), (764.8, 8.0, 0.9), (765.4, 14.8, 0.8), (835.0, 31.5, 1.4),
                    (786.0, -5.0, 0.55), (792.6, -5.3, 0.42), (809.0, -5.2, 0.5)):
        out.append((x, z, s))
    keep = []
    for x, z, s in out:
        if min(float(rect_d(np.array([x]), np.array([z]), q)[0]) for q in CLEAR) > s * 0.7 or (s < 0.6 and z < -4):
            keep.append((x, None, z, s))
    for x, z, s in ((795.0, -12.0, 1.0), (794.6, -9.0, 0.8), (805.6, -9.6, 0.9), (805.2, -13.4, 1.0), (792.2, -11.2, 0.9), (793.4, -14.6, 0.7)):
        keep.append((x, -0.75, z, s))  # in the gorge, awash
    for x, z, s in ((773, -58, 3.4), (776.5, -61, 2.0), (828, -74, 4.2), (793, -96, 5.0), (838, -57, 2.6), (808, -118, 4.0)):
        keep.append((x, 7.6, z, s))  # stacks in the reservoir
    return keep


BOULDERS = boulder_list()


def stair_y(z):  # the crown stairs along the west wall
    return FLOOR + 8.0 * np.clip((-6.9 - z) / 16.2, 0, 1)


def field(m, x, y, z, rough=True):
    x, y, z = (np.asarray(v, np.float32) for v in (x, y, z))
    n = gt.rock(x - 400, y, z) if rough else np.zeros_like(x)
    hold, ring = at(m.hold, x, z), at(m.ring, x, z)
    F = (y - at(m.g, x, z)) * 0.85
    # the canyon's walls
    base = np.where(z < -38, LAKE, np.where(x > 838, np.where(z < -26, TERRACE_Y, FLOOR), np.where(x < 768, stair_y(z), FLOOR)))
    h = y - base
    free = 1 - hold * (1 - sstep((h - 2.8) / 3.0))  # smooth beside the stairs, the tunnel and the crest up to head height
    amp = (0.80 + 1.25 * sstep((h - 2) / 8)) * (0.07 + 0.93 * free) * at(m.calm, x, z)
    h1, h2, b1, b2, top = (at(a, x, z) for a in (m.h1, m.h2, m.b1, m.b2, m.top))
    set_back = 0.12 * np.clip(h, 0, None) * free + b1 * sstep((y - h1) / 1.1) + b2 * sstep((y - h2) / 1.4)
    wall = ring + at(m.upper, x, z) * sstep((h - 3.2) / 3.0) + set_back + 0.16 * (1 - free) - amp * n
    F = smin(F, smax(wall, (y - top) * 0.8, 0.9), 0.6)
    # the places off the path: first the rock they lie on, then the air over them
    sd, sg, sh = at(m.sd, x, z), at(m.sg, x, z), at(m.shelf, x, z)
    front = np.where(z < -34.0, 766.0, np.where(z < -27.8, 760.35, 759.72 + 0.012 * np.clip(y - 1, 0, 12) - 0.10 * np.clip(n - 0.2, 0, 1)))  # upright, even leaning out: no foothold
    F = smin(F, smax(smax(sd - 1.2, x - front, 0.2), (y - sg) * 0.95, 0.25), 0.15)
    over = smax(sd + 0.10 * np.clip(y - sg, 0, 8) - 0.55 * (n - 0.1) - 0.15, (sg - y) * 0.95, 0.35)
    F = smax(F, -over, 0.25)
    F = np.where((sh > 0) & (x > 758.2) & (x < 766.0) & (y > sg + 0.4), np.maximum(F, np.minimum(sh, x - 758.2)), F)  # nothing stands up on the shelf's edge
    ld = at(m.ld, x, z)
    F = smin(F, smax(smax(ld - 0.8, x - 759.5 + 0.35 * n, 0.3), y - LEDGE_Y - 0.12 * n, 0.25), 0.2)
    F = smax(F, -smax(ld + 0.10 * np.clip(y - LEDGE_Y, 0, 8) - 0.5 * (n - 0.1), LEDGE_Y + 0.12 * n - y, 0.3), 0.25)
    for i, (x0, x1, z0, z1, t) in enumerate(STAIR):
        q = rrect(x, z, x0, x1, z0, z1, 0.8)
        F = smax(F, -smax(q + 0.3, t + 0.05 * n - y, 0.2), 0.15)
    for i, (x0, x1, z0, z1, t) in enumerate(STAIR):
        q = rrect(x, z, x0, x1, z0, z1, 0.8) + 0.25 * noise(x / 1.4, y / 1.1, z / 1.4, 410 + i)
        F = smin(F, smax(q + 0.08 * np.clip(y, 0, 9), y - t - 0.06 * n, 0.15), 0.12)
    F = np.where((x > 759.6) & (x < 770) & (z > -11.0) & (z < 1.0) & (y > 1.2), np.maximum(F, x - 759.85), F)  # clear of the gate and the winch
    F = smin(F, np.maximum(rrect(x, z, 855.0, 878, -36.9, -14, 0.4), y - 8.9), 0.12)  # the terrace has ground as far as one sees
    # the rock beside the gorge; its walls stand steep over the water
    for d, t, r in ((m.mw, m.mw_t, MASS_W), (m.me, m.me_t, MASS_E)):
        d, t = at(d, x, z), at(t, x, z)
        lane = np.maximum(r[0] - x, x - r[1])  # the sides: nothing may lean into the lane or the concrete
        a = 0.62
        q = np.maximum(d + 0.07 * np.clip(y - 1, 0, 9) - a * (n - 0.15), lane + 0.05 - 0.55 * np.minimum(n - 0.25, 0))
        F = smin(F, smax(q, y - t - 0.25 * n, 0.35), 0.30)
    F = smax(F, -(np.maximum(at(m.fall, x, z) + 0.10 * (y - 1) - 0.5 * n, -(y + 3.0))), 0.5)  # the notch
    for d, t in m.spurs:
        d, t = at(d.astype(np.float32), x, z), at(t.astype(np.float32), x, z)
        F = smin(F, smax(d + 0.16 * np.clip(y - 1, 0, 9) - 0.85 * (n - 0.1), y - t, 0.4), 0.5)
    for d, r in zip(m.hide, HIDE):
        F = smin(F, smax(at(d.astype(np.float32), x, z) + 0.05 * (r[4] - y) * -1 - 0.10 * n, y - r[4], 0.12), 0.06)
    F = smin(F, smax(at(m.terr, x, z) - 0.3 * n, y - at(m.terr_t, x, z), 0.2), 0.12)
    for i, (bx, by, bz, size) in enumerate(BOULDERS):
        near = np.flatnonzero((np.abs(x - bx) < size * 1.9) & (np.abs(z - bz) < size * 1.9) & (np.abs(y - (by if by is not None else 1)) < size * 1.9 + 3))
        if len(near) == 0:
            continue
        base_y = by if by is not None else max(FLOOR, float(at(m.g, np.array([bx]), np.array([bz]))[0]))
        r = np.random.default_rng(2000 + i)
        q = np.stack([x[near] - bx, y[near] - (base_y + size * 0.22), z[near] - bz])
        R = np.linalg.qr(np.eye(3) * 0.6 + np.linalg.qr(r.normal(size=(3, 3)))[0] * 0.45)[0]
        q = R @ q
        half = size * r.uniform(0.55, 1.0, 3)
        d = smax(smax(np.abs(q[0]) - half[0], np.abs(q[1]) - half[1], size * .4), np.abs(q[2]) - half[2], size * .4)
        for _ in range(4):
            v = r.normal(size=3)
            v /= np.linalg.norm(v)
            d = smax(d, v @ q - size * r.uniform(0.62, 0.85), size * 0.18)
        d = d + 0.10 * size * noise(q[0] / size * 1.7 + i, q[1] / size * 1.7, q[2] / size * 1.7, 200)
        F[near] = smin(F[near], d, 0.15)
    # the rail tunnel (its lining is a model), and the rails before it
    F = np.maximum(F, -np.maximum(np.maximum(np.abs(z - 31.5) - 1.72, x - 760.6), np.maximum(y - 4.95, 0.4 - y)))
    return F


def sample(m, box, vox):
    x0, x1, y0, y1, z0, z1 = box
    xs, ys, zs = np.arange(x0, x1, vox) + 0.037, np.arange(y0, y1, vox) + 0.171, np.arange(z0, z1, vox) + 0.053
    F = np.empty((len(xs), len(ys), len(zs)), np.float32)
    Y, Z = np.meshgrid(ys, zs, indexing="ij")
    for i in range(0, len(xs), 6):
        b = np.stack([np.full(Y.shape, v) for v in xs[i:i + 6]])
        y, z, x = np.broadcast_to(Y, b.shape).ravel(), np.broadcast_to(Z, b.shape).ravel(), b.ravel()
        f = field(m, x, y, z, rough=False)
        k = np.abs(f) < 3.8
        f[k] = field(m, x[k], y[k], z[k])
        F[i:i + 6] = f.reshape(b.shape)
    return F, (xs, ys, zs)


MATS = ["turf", "dry", "soil", "scree", "rock", "pale", "rock_wet"]
gt.MATS = MATS
gt.TINTS = dict(gt.TINTS, rock_light=(0.60, 0.55, 0.48))
gt.SLOT = {"turf": "grass_a", "dry": "grass_dry", "soil": "dirt", "scree": "scree", "rock": "rock_mid", "pale": "rock_light", "rock_wet": "rock_wet"}


def masks(m, v, up):  # > 0 is turf, soil, rubble, dry grass, bleached rock, wet rock
    x, y, z = (v[:, i].astype(np.float32) for i in range(3))
    blob, fine = n2(x, z, 4.6, 301), n2(x, z, 1.5, 303)
    ring, talus, g = at(m.ring, x, z), at(m.talus, x, z), at(m.g, x, z)
    slope = (up - 0.80) * 5.0
    high = y > 4.6
    floor = (y < g + 0.35) & ((z > -6) | (x > 839.5) & (z > -26)) & ~high
    sd, path = at(m.sd, x, z), at(m.path, x, z)
    cove = (sd < 1.0) & (z < -38.0) & (y < 9.7)
    shoulder = (sd < 1.0) & (x < 760.2) & (y > 8.0)
    turf = np.where(high, np.minimum(slope + 0.3 * fine, 1.0 + 1.6 * blob + 0.5 * fine), np.minimum(slope + 0.35 * fine, 0.35 + 1.7 * blob + 0.7 * fine))
    turf = np.where(floor, turf, np.where(high, turf, np.minimum(turf, 0.2 + 1.2 * blob)))
    rubble = np.where(floor, (talus - 0.45 - 0.45 * fine) * 1.6, -3.0)
    turf = np.minimum(turf, np.where(rubble > -2, -rubble * 0.9 + 0.5 * blob, 9))
    turf = np.where((at(m.stone, x, z) < 0.35) & (y > g + 0.12) & ~high, -1.0, turf)
    turf = np.where((np.abs(x - 789) < 3.1) & (z < -9) & (z > -29) & (y < 8), -1.0, turf)  # the chute's bed
    terrace = (x > 839.5) & (z > -37) & (z < -25.5) & (y < 9.7) & (y > 8.6)
    turf = np.where(shoulder & (z > -40), np.minimum(turf, (path - 0.75 + 0.45 * fine) * 1.4), turf)  # a trodden way
    turf = np.where(cove, np.minimum(turf, 1.2 * (y - 9.35) * 3 + fine), turf)
    rubble = np.where(cove, 0.9 + 0.8 * fine, rubble)  # shingle
    turf = np.where(terrace, np.minimum(turf, np.hypot((x - 850) / 1.6, z + 31.5) - 3.6 + fine), turf)
    soil = (up - 0.74 + 0.05 * fine) * 5.0
    soil = np.where(floor | terrace | shoulder, soil, np.minimum(soil, turf + 0.3 + 0.3 * fine))
    soil = np.where((at(m.stone, x, z) < 0.35) & (y > g + 0.2) & ~high, -1.0, soil)
    d = n2(x, z, 9.0, 309) * 2.2 - 0.25 + 0.5 * fine
    lake = (z < -37.5) & (y < 14)
    pale = np.where(lake, 1.75 + 0.35 * fine + 0.25 * blob - np.abs(y - (LAKE + 0.55)), -3.0)
    inner = (x > 782) & (x < 814) & (z < -5.4) & (z > -29)
    fall = at(m.fall, x, z)
    wet = np.where(inner, 0.55 + 0.45 * fine + 0.3 * blob - y, -3.0)
    wet = np.where(inner & (y < 8), np.maximum(wet, np.maximum(np.minimum(0.9 - np.abs(fall), 1.0), 1.75 + 0.35 * fine - np.abs(x - 789)) * np.where(z < -9.5, 1, -1)), wet)
    return turf, soil, rubble, d, pale, wet


def build(m, box, vox, target, crop):
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    from skimage import measure
    F, axes = sample(m, box, vox)
    v, f, _, _ = measure.marching_cubes(F, 0.0, spacing=(vox,) * 3, gradient_direction="ascent")
    v, f = v.astype(np.float64) + [a[0] for a in axes], f.astype(np.int64)
    _, lab = connected_components(coo_matrix((np.ones(len(f) * 2), (np.r_[f[:, 0], f[:, 1]], np.r_[f[:, 1], f[:, 2]])), shape=(len(v),) * 2), directed=False)
    size = np.bincount(lab)
    f = f[size[lab[f[:, 0]]] > 260]  # no crumbs
    f = f[crop(m, v[f])]
    used = np.unique(f)
    remap = np.full(len(v), -1)
    remap[used] = np.arange(len(used))
    v, f = v[used], remap[f]
    if gt.face_normals(v, f)[0][:, 1].sum() < 0:
        f = f[:, ::-1]
    n0 = len(f)
    v, f = gt.decimate(v, f, target)
    S = ndimage.gaussian_filter(F, 0.9)
    grad = [ndimage.sobel(S, axis=a) for a in range(3)]
    lo = np.array([a[0] for a in axes])

    def upness(p):
        q = ((p - lo) / vox).T
        g = np.stack([ndimage.map_coordinates(a, q, order=1, mode="nearest") for a in grad])
        return g[1] / np.maximum(np.linalg.norm(g, axis=0), 1e-6)
    vals = lambda: masks(m, v, upness(v))
    tag = np.zeros(len(f), int)
    for limit in (3.4 * vox * 2, 2.0 * vox * 2, 1.25 * vox * 2):
        s = np.stack(vals(), 1) > 0
        t = s[f][:, :, [0, 1, 2, 4, 5]]
        mixed = (t.any(1) & ~t.all(1)).any(1) & (v[f][:, :, 1].min(1) < 13)
        ln = np.linalg.norm(v[np.roll(f, -1, 1)] - v[f], axis=2)
        (p, q), ids, _ = gt.split_edges(v, f, tag, (ln > limit) & mixed[:, None])
        v = np.concatenate([v, (p + q) / 2])
        f, tag = gt.retriangulate(f, tag, ids)
    K = MATS.index
    kind = np.full(len(f), K("rock"))
    v, f, kind, on = gt.cut(v, f, kind, vals()[1])
    kind[on] = K("soil")
    v, f, kind, on = gt.cut(v, f, kind, vals()[2], kind == K("soil"))
    kind[on & (kind == K("soil"))] = K("scree")
    v, f, kind, on = gt.cut(v, f, kind, vals()[0])
    kind[on] = K("turf")
    v, f, kind, on = gt.cut(v, f, kind, vals()[3], kind == K("turf"))
    kind[on & (kind == K("turf"))] = K("dry")
    for i, name in ((4, "pale"), (5, "rock_wet")):
        v, f, kind, on = gt.cut(v, f, kind, vals()[i], kind == K("rock"))
        kind[on & (kind == K("rock"))] = K(name)
    ok = gt.face_normals(v, f)[1] > 1e-5
    f, kind = f[ok], kind[ok]
    print(f"grid {F.shape}: {n0} -> {target} -> {len(f)} triangles", {a: int((kind == i).sum()) for i, a in enumerate(MATS)})
    return v, f, kind, F, axes


INSIDE = [(764.2, 783.6, -9, 5.5, -28.2, -5.9), (813.2, 839.9, -9, 7.4, -28.2, -6.1), (760.2, 841.0, -9, 8.9, -36.8, -28.2)]  # behind concrete


def crop_near(m, t):
    lo, hi = t.min(1), t.max(1)
    c = t.mean(1)
    keep = hi[:, 1] > -3.2
    for x0, x1, y0, y1, z0, z1 in INSIDE:
        keep &= ~((lo[:, 0] > x0) & (hi[:, 0] < x1) & (lo[:, 1] > y0) & (hi[:, 1] < y1) & (lo[:, 2] > z0) & (hi[:, 2] < z1))
    keep &= ~((hi[:, 1] < FLOOR - 0.12) & (c[:, 2] > -5.9))  # under the paving
    keep &= ~((c[:, 2] < -37.5) & (hi[:, 1] < LAKE - 1.4)) & ~((c[:, 0] > 840) & (c[:, 0] < 863) & (c[:, 2] < -26) & (hi[:, 1] < 8.4)) & (c[:, 2] > -60.6)
    x, z = c[:, 0].astype(np.float32), c[:, 2].astype(np.float32)
    wood = (c[:, 0] > 736.5) & (c[:, 0] < 762) & (c[:, 2] > -33) & (c[:, 2] < -8)
    far_end = (c[:, 0] > 846) & (c[:, 2] > -46) & (c[:, 2] < -4) & (at(m.ring, x, z) > -24)  # one looks up at it from close by
    return keep & ((at(m.ring, x, z) > -13.5) | wood | far_end)


def crop_far(m, t):
    c = t.mean(1)
    x, z = c[:, 0].astype(np.float32), c[:, 2].astype(np.float32)
    return (t.max(1)[:, 1] > LAKE - 1.4) & (at(m.ring, x, z) > -19) & (c[:, 2] < -59.6)


BUILT = ((758, 842, 1, -6, 37), (760, 764, 9, -29, -23), (760, 764, 1, -7, -5.5), (758, 842, 9, -37, -28), (782, 784, 5.6, -28, -6), (764, 766, 9.6, -28, -6), (814, 840, 7.5, -28, -6), (794, 806, 1, -28, -15.2))


def limit(x, z):  # how high one is meant to get, place by place
    L = np.full_like(x, 3.5)
    L = np.where((x > 751) & (x < 764.5) & (z > 1.0) & (z < 14.2), 7.4, L)          # the ledge over the yard
    L = np.where((x > 837) & (z > 18.0) & (z < 29.0), 6.0, L)                       # the rubble behind the container
    L = np.where((x > 758) & (x < 842) & (z > -37.2) & (z < -5.8), 10.3, L)         # what is built
    L = np.where((x > 839.5) & (z < -19.4), 11.4, L)                                # the terrace
    L = np.where((x < 760.2) & (z < -9.0), np.where(z > -31.5, 14.6, 10.6), L)      # the shoulder and the cove
    return L


def rim(F, axes, vox):
    import gen_rim
    xs, ys, zs = axes
    X, Z = np.meshgrid(xs.astype(np.float32), zs.astype(np.float32), indexing="ij")
    G = F.copy()
    k = ys > 10.0  # the fence of the shelf
    side = np.where((Z > WOOD[2] - 1) & (Z < WOOD[3] + 1), X - FENCE_X, 99.0)
    G[:, k, :] = np.minimum(G[:, k, :], side[:, None, :])
    B = G.copy()
    for x0, x1, y1, z0, z1 in BUILT:
        B[np.ix_((xs > x0) & (xs < x1), ys < y1, (zs > z0) & (zs < z1))] = -1
    for j in np.flatnonzero((zs < -6.9) & (zs > -23.1)):
        B[np.ix_((xs > 760) & (xs < 764), ys < stair_y(zs[j]), [j])] = -1
    gen_rim.rim(G, B, axes, vox, limit(X, Z), np.where(Z < -37.2, 8.1, -0.6), seeds=((800, 12), (762, -26), (850, -31.5)), wanted=((800, 12), (762, -26), (850, -31.5), (752.5, -18)),
                skip=lambda x, y, z: x < 759.6 and 28.5 < z < 34.5 or z < -36.6 and 760 < x < 863,  # (the rail tunnel has walls; the lake)
                path=os.path.join(gt.ROOT, "assets", "scripts", "spillway_rim.lua"), var="SPILLWAY_RIM", by="tools/gen_dam_rock.py", what="canyon")


def check(v, f, F, axes, vox):
    bad, drop = [], gt.Drop(v, f)
    for x, z, y, tol in CONTRACT:
        hit = drop.all(x + 0.013, z + 0.017)
        if not hit or min(abs(h[0] - y) for h in hit) > tol:
            bad.append(f"height at ({x}, {z}) is {[round(float(h[0]), 3) for h in hit[:3]]}, wanted {y}")
    xs, ys, zs = axes
    for x0, x1, y0, y1, z0, z1 in AIR:
        s = F[np.ix_((xs > x0) & (xs < x1), (ys > y0) & (ys < y1), (zs > z0) & (zs < z1))]
        if s.size and (s < 0).any():
            i = np.argwhere(s < 0)[0]
            bad.append(f"rock in the air box {(x0, x1, y0, y1, z0, z1)}: {(s < 0).mean() * 100:.2f} %, e.g. ({xs[xs > x0][i[0]]:.1f}, {ys[ys > y0][i[1]]:.1f}, {zs[zs > z0][i[2]]:.1f})")
    # who can walk where: the rock with the built floors laid in
    G = F.copy()
    X, Y, Z = np.meshgrid(xs, ys, zs, indexing="ij")
    solid = lambda x0, x1, y1, z0, z1: (X > x0) & (X < x1) & (Y < y1) & (Z > z0) & (Z < z1)
    for b in ((758, 842, 1, -6, 37), (760, 764, 9, -29, -23), (760, 764, 1, -7, -5.5), (758, 842, 9, -37, -28), (782, 784, 5.6, -28, -6), (764, 766, 9.6, -28, -6), (814, 840, 7.5, -28, -6), (794, 806, 1, -28, -15.2)):
        G[solid(*b)] = -1
    G[(X > 760) & (X < 764) & (Z < -6.9) & (Z > -23.1) & (Y < stair_y(Z))] = -1
    G[(X > 764) & (X < 840) & (Z > -28.6) & (Z < -28) & (Y < 10.8)] = -1
    air = G > 0
    head = air.copy()
    for d in range(1, int(1.7 / vox) + 1):
        head[:, :-d] &= air[:, d:]
    stand = np.zeros_like(air)
    stand[:, 1:] = head[:, 1:] & ~air[:, :-1]
    gx, gy, gz = np.gradient(ndimage.gaussian_filter(F, 0.7), vox)
    up = gy / np.maximum(np.sqrt(gx * gx + gy * gy + gz * gz), 1e-6)
    walk = stand & ((up > 0.60) | (G < F) | np.roll(G < F, 1, 1))
    jump = int(round(1.55 / vox))
    level = [np.flatnonzero(walk[i, :, j]) for i in range(len(xs)) for j in range(len(zs))]
    ncol = len(zs)

    def reach(x, z):
        si, sj = np.searchsorted(xs, x), np.searchsorted(zs, z)
        stack = [(si, sj, int(level[si * ncol + sj][-1]))]
        seen = set(stack)
        while stack:
            i, j, y = stack.pop()
            for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, 1), (1, -1), (-1, -1)):
                p, q = i + a, j + b
                if 0 <= p < len(xs) and 0 <= q < ncol:
                    for h in level[p * ncol + q]:
                        if h - y <= jump and (p, q, int(h)) not in seen and ys[h] > (LAKE if zs[q] < -37.2 else -0.6):
                            seen.add((p, q, int(h)))
                            stack.append((p, q, int(h)))
        S = np.array(list(seen))
        return np.stack([xs[S[:, 0]], ys[S[:, 2]], zs[S[:, 1]]], 1)
    P = reach(800.0, 12.0)
    print(f"  {len(P)} cells on foot, were it not for the rim")
    for what, x, z, y in (("the hide", 761.3, 34.5, 2.8), ("the landing", 762, -26, 9), ("the terrace", 850, -31.5, 9), ("the station", 802, 30, 1), ("the tunnel mouth", 763, 31.5, 1), ("the plate", 771, -3, 1)):
        if not ((np.abs(P[:, 0] - x) < 1) & (np.abs(P[:, 2] - z) < 1) & (np.abs(P[:, 1] - y) < 0.8)).any():
            bad.append(f"no way on foot to {what}")
    for b in bad:
        print("  BROKEN:", b)
    return not bad


# ---- what grows ---------------------------------------------------------------------------
def green(m, v, f, kind):
    """Plants on the finished triangles: {model, x, y, z, yaw, scale}, thick where turf is, none on built ground."""
    r, rows = np.random.default_rng(19), []
    n, area = gt.face_normals(v, f)
    c = v[f].mean(1)
    K = MATS.index
    built = np.minimum.reduce([rect_d(c[:, 0], c[:, 2], q) for q in ((757, 811, 28.8, 33.9), (760, 840, -29, 4.5))])

    def scatter(mask, count, models, gap, size, sink=0.02, tilt=False):
        idx = np.flatnonzero(mask)
        if len(idx) == 0:
            return
        placed = []
        for _ in range(count * 12):
            i = idx[np.searchsorted(np.cumsum(area[idx]), r.random() * area[idx].sum())]
            a, b = r.random(2)
            if a + b > 1:
                a, b = 1 - a, 1 - b
            p = v[f[i, 0]] + a * (v[f[i, 1]] - v[f[i, 0]]) + b * (v[f[i, 2]] - v[f[i, 0]])
            if all((p[0] - q[0]) ** 2 + (p[2] - q[2]) ** 2 > gap * gap for q in placed):
                placed.append(p)
                rows.append((models[r.integers(len(models))], *np.round(p - [0, sink, 0], 2), int(r.integers(360)), round(float(r.uniform(*size)), 2)))
                if len(placed) >= count:
                    break
    sd, path, ld = (at(a, c[:, 0].astype(np.float32), c[:, 2].astype(np.float32)) for a in (m.sd, m.path, m.ld))
    wood = (c[:, 0] < FENCE_X - 0.7) & (c[:, 0] > 736.8) & (c[:, 2] > -31.5) & (c[:, 2] < -9.5) & (c[:, 1] > 11.5) & (n[:, 1] > 0.75)
    shelf = (sd < 0) & (c[:, 0] > FENCE_X + 0.2) & (c[:, 0] < 759.0) & (c[:, 1] > 8.9) & (n[:, 1] > 0.85)
    turf, soil = (kind == K("turf")) | (kind == K("dry")), (kind == K("soil")) | (kind == K("scree"))
    low, flat = c[:, 1] < 4.6, n[:, 1] > 0.93
    near = (c[:, 2] > -7) & (built > 0.8) & (c[:, 1] > 1.06)  # nothing sprouts from the paving
    ring = at(m.ring, c[:, 0].astype(np.float32), c[:, 2].astype(np.float32))
    ter = (c[:, 0] > 842) & (c[:, 2] > -37) & (c[:, 2] < -26) & (np.abs(c[:, 1] - 9.1) < 0.5)
    grass = ["srf_grass_patch_a", "srf_grass_patch_b", "srf_grass_dry_a", "srf_grass_dry_b"]
    scatter(turf & low & near & flat, 120, grass, 0.75, (0.8, 1.35))
    scatter(soil & low & near & flat, 34, grass[2:], 1.3, (0.6, 1.0))
    scatter(turf & low & near & (n[:, 1] > 0.8), 20, ["srf_bush_a", "srf_bush_large", "srf_bush_detailed", "srf_plant_flat"], 2.0, (0.8, 1.4), 0.08)
    scatter(turf & ter & flat, 14, grass, 0.8, (0.7, 1.2))
    chute = (np.abs(c[:, 0] - 789) < 3.2) & (c[:, 2] < -9)
    scatter((c[:, 1] > 4.6) & (c[:, 1] < 17) & (n[:, 1] > 0.78) & (c[:, 2] > -29) & ~chute, 36, ["srf_bush_a", "srf_bush_large", "srf_bush_detailed"], 2.6, (1.0, 1.9), 0.12)
    rim = (n[:, 1] > 0.80) & (c[:, 1] > 9.5) & ~ter & (ring > -11) & (sd > 1.0) & (ld > 1.0)
    scatter(rim & (c[:, 2] > -60), 19, ["srf_tree_pine_a", "srf_tree_pine_b", "srf_tree_pine_a", "srf_tree_tall", "srf_tree_dead"], 4.0, (1.0, 1.6), 0.25)
    scatter(rim & (c[:, 2] <= -60), 18, ["srf_tree_pine_a", "srf_tree_pine_b", "srf_tree_tall"], 6.0, (1.2, 2.0), 0.4)
    # the wood behind the shelf's fence, too dense to see far into; the shelf itself; the cove; the alley; the ledge
    pines = ["srf_tree_pine_a", "srf_tree_pine_b", "srf_tree_tall"]
    scatter(wood & (c[:, 0] < FENCE_X - 3.6), 20, pines, 2.1, (0.9, 1.45), 0.25)
    scatter(wood & (c[:, 0] >= FENCE_X - 3.6), 11, pines[1:], 1.5, (0.8, 1.3), 0.2)
    scatter(wood & (c[:, 0] > FENCE_X - 5), 30, ["srf_bush_a", "srf_bush_large", "srf_bush_detailed"], 0.9, (1.0, 1.9), 0.12)
    scatter(shelf & turf & (path > 2.3) & (c[:, 0] < 752.5) & (c[:, 2] > -29), 3, pines[1:], 4.5, (1.1, 1.5), 0.2)
    scatter(shelf & turf & (path > 0.9), 46, grass, 0.7, (0.8, 1.35))
    scatter(shelf & turf & (path > 1.8) & (c[:, 0] < 754), 6, ["srf_bush_a", "srf_bush_detailed", "srf_plant_flat"], 1.8, (0.8, 1.3), 0.08)
    beside = (c[:, 0] > 840.3) & (c[:, 0] < 845) & (c[:, 2] > -20) & (c[:, 2] < -6) & (c[:, 1] < 4) & flat
    scatter(beside & turf, 18, grass, 0.7, (0.8, 1.3))
    scatter(beside & turf & (c[:, 0] > 843), 3, ["srf_bush_a", "srf_bush_detailed"], 1.8, (0.8, 1.2), 0.08)
    scatter((ld < -0.4) & (np.abs(c[:, 1] - LEDGE_Y) < 0.7) & (turf | soil) & flat, 14, grass, 0.6, (0.8, 1.2))
    path = os.path.join(gt.ROOT, "assets", "scripts", "spillway_green.lua")
    # The cable line (assets/scripts/ending.lua) leaves the terrace's edge at x 852, z -36.2, turned 24
    # degrees: no tree stands where the cabin goes by.
    turn = np.radians(24.0)

    def in_the_way(r):
        dx, dz = r[1] - 852.0, r[3] + 36.2
        across, along = np.cos(turn) * dx - np.sin(turn) * dz, -np.sin(turn) * dx - np.cos(turn) * dz
        return "tree" in r[0] and -9.0 < across < 5.0 and 4.0 < along < 110.0
    rows = [r for r in rows if not in_the_way(r)]
    with open(path, "w", newline="\n") as o:
        o.write("-- Written by tools/gen_dam_rock.py, do not edit: what grows on the canyon's rock.\n"
                "-- { model, x, y, z, yaw, scale }; spillway_dress.lua places them (no colliders: the reachable ones give way).\nSPILLWAY_GREEN = {\n")
        for q in rows:
            o.write('    { "%s", %g, %g, %g, %d, %g },\n' % q)
        o.write("}\n")
    print("  plants:", len(rows))


def main():
    fast = "--fast" in sys.argv
    m = build_maps()
    vox = 1.0 if fast else 0.5
    if "--rim" in sys.argv:  # only the colliders round it
        F, axes = sample(m, NEAR, vox)
        return rim(F, axes, vox)
    v, f, kind, F, axes = build(m, NEAR, vox, 14000 if fast else 46000, crop_near)
    good = check(v, f, F, axes, vox)
    rim(F, axes, vox)
    v2, f2, k2, _, _ = build(m, FAR, 2.0 if fast else 1.0, 6000 if fast else 17000, crop_far)
    q = v[f].mean(1)
    piece = np.full(len(f), 0, int)
    names = ["spl_terr_ground", "spl_terr_gorge", "spl_terr_south", "spl_terr_west", "spl_terr_east", "spl_terr_abut_w", "spl_terr_abut_e"]
    ring = at(m.ring, q[:, 0].astype(np.float32), q[:, 2].astype(np.float32))
    wall = (ring < 1.2) | (q[:, 1] > 4.4)
    side = np.argmin(np.stack([36 - q[:, 2], q[:, 0] - 760, 840 - q[:, 0]]), 0)
    piece = np.where(wall, 2 + side, piece)
    piece = np.where((q[:, 0] > 782) & (q[:, 0] < 814.5) & (q[:, 2] < -4.6) & (q[:, 2] > -30), 1, piece)
    piece = np.where((q[:, 2] < -24) & (piece != 1), np.where(q[:, 0] < 800, 5, 6), piece)
    os.makedirs(MODELS, exist_ok=True)
    nrm = gt.corner_normals(v, f)
    for i, name in enumerate(names):
        t = piece == i
        gt.write_glb(os.path.join(MODELS, name + ".glb"), name, v, f[t], nrm[t], kind[t])
    nrm = gt.corner_normals(v2, f2)
    c = v2[f2].mean(1)
    east = c[:, 0] > lake_line(c[:, 2])[0]
    for name, t in (("spl_terr_lake_w", ~east), ("spl_terr_lake_e", east)):
        gt.write_glb(os.path.join(MODELS, name + ".glb"), name, v2, f2[t], nrm[t], k2[t])
    if not fast:
        green(m, np.concatenate([v, v2]), np.concatenate([f, f2 + len(v)]), np.concatenate([kind, k2]))
    print("CHECKS OK" if good else "CHECKS FAILED")
    sys.exit(0 if good else 1)


if __name__ == "__main__":
    main()
