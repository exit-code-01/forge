"""The one-shot moves of the third-person body (see body_anim.py for how a move is written).

Every blow is: ready -> a wind-up the eye can read -> a fast strike (3-4 frames, "in") -> it carries
on a little -> it settles back. The hips start each move and the hand ends it.
"""
import body_anim as A
from body_anim import FIGHT, IDLE, foot_at, keyed, pose, shifted


def strike1(body):
    """A right straight with a short step of the left foot."""
    go = 0.36
    end = shifted(FIGHT, 0, -go)
    wind = pose(FIGHT, root=(0, -0.015, 0), pel=(-0.012, 0.035, -0.095), pelr=(1, -26, 0), spine=(3, -10, 0),
                chest=(3, -14, 0), head=(-3, 46, 0), handR=("r", -0.34, 0.06, 0.96), poleR=(-0.65, 0.8, -0.1),
                handL=("r", 0.14, -0.43, 1.04), shR=(0, -8, 0))
    hit = pose(FIGHT, root=(0, -0.29, 0), pel=(0.02, -0.035, -0.10), pelr=(4, 14, 0), spine=(4, 12, 0),
               chest=(5, 17, 0), head=(-9, -40, 0), handR=("r", -0.07, -0.85, 1.03), poleR=(-0.8, 0.2, -0.5),
               handL=("r", 0.28, -0.27, 0.96), shR=(0, 14, 0), shL=(0, 6, 0))
    over = pose(hit, root=(0, -0.335, 0), chest=(7, 21, 0), spine=(5, 13, 0), head=(-9, -44, 0),
                handR=("r", -0.03, -0.86, 0.99))
    back = pose(end, root=(0, -go, 0), chest=(6, -3, 0), handR=("r", -0.26, -0.27, 0.91))
    a, b = foot_at(FIGHT, "L"), foot_at(end, "L")
    ra, rb = foot_at(FIGHT, "R"), foot_at(end, "R")
    spun = (ra[0], ra[1] - 0.02, -4, 30, -4)
    return keyed(body, "Strike1",
                 [(0.0, FIGHT), (0.133, wind), (0.233, hit, "in"), (0.300, over, "out"), (0.400, back), (0.467, end)],
                 steps=[("L", 0.08, 0.23, a, b, 0.055, -8), ("R", 0.13, 0.23, ra, spun, 0.0, 0),
                        ("R", 0.30, 0.45, spun, rb, 0.035)],
                 meta={"hit_hand": "R", "cut": 0.30})


def strike2(body):
    """A left hook: the hips unwind, the elbow swings level."""
    go = 0.30
    end = shifted(FIGHT, 0, -go)
    wind = pose(FIGHT, root=(0, -0.01, 0), pel=(0.035, 0.0, -0.10), pelr=(3, 6, 0), spine=(5, 8, 0),
                chest=(6, 12, 0), head=(-5, -20, 0), handL=("r", 0.50, -0.12, 0.99), poleL=(0.6, 0.7, 0.1),
                handR=("r", -0.20, -0.26, 1.02), poleR=(-0.7, 0.3, -0.6))
    mid = pose(FIGHT, root=(0, -0.17, 0), pel=(0.0, -0.03, -0.10), pelr=(4, -10, 0), spine=(5, -6, 0),
               chest=(6, -8, 0), head=(-6, 20, 0), handL=("r", 0.38, -0.66, 1.07), poleL=(1, 0.2, 0.3),
               handR=("r", -0.24, -0.16, 1.00))
    hit = pose(FIGHT, root=(0, -0.26, 0), pel=(-0.025, -0.04, -0.095), pelr=(5, -24, 0), spine=(6, -13, 0),
               chest=(7, -18, -3), head=(-8, 48, 0), handL=("r", -0.08, -0.70, 1.08), poleL=(1, 0.0, 0.35),
               handR=("r", -0.30, -0.05, 0.98), shL=(0, -10, 0))
    over = pose(hit, root=(0, -0.29, 0), chest=(7, -24, -4), head=(-8, 55, 0), handL=("r", -0.24, -0.58, 1.04),
                poleL=(0.75, -0.5, 0.35))
    back = pose(end, chest=(6, -12, 0), handL=("r", 0.10, -0.38 - go, 1.01))
    back["handL"] = ("r", 0.10, -0.38, 1.01)
    a, b = foot_at(FIGHT, "L"), foot_at(end, "L")
    ra, rb = foot_at(FIGHT, "R"), foot_at(end, "R")
    return keyed(body, "Strike2",
                 [(0.0, FIGHT), (0.133, wind), (0.200, mid, "in"), (0.267, hit), (0.333, over, "out"), (0.467, end)],
                 steps=[("L", 0.09, 0.22, a, b, 0.045, -6), ("R", 0.27, 0.43, ra, rb, 0.035)],
                 meta={"hit_hand": "L", "cut": 0.33})


def strike3(body):
    """The right hammer from overhead, with a long step."""
    go = 0.66
    end = shifted(FIGHT, 0, -go)
    load = pose(FIGHT, root=(0, -0.02, 0), pel=(-0.02, 0.03, -0.055), pelr=(-3, -22, 0), spine=(-5, -10, 0),
                chest=(-8, -13, -4), head=(5, 36, 0), handR=("r", -0.44, 0.06, 1.48), poleR=(-1, 0.5, 0.0),
                handL=("r", 0.15, -0.46, 1.10), shR=(0, -6, 12))
    top = pose(load, root=(0, -0.14, 0), pel=(-0.015, 0.0, -0.035), chest=(-11, -10, -5),
               handR=("r", -0.40, 0.08, 1.70), poleR=(-1, 0.3, 0.2), shR=(0, -4, 20))
    hit = pose(FIGHT, root=(0, -0.57, 0), pel=(0.02, -0.06, -0.175), pelr=(9, 10, 0), spine=(9, 8, 0),
               chest=(13, 14, 0), head=(-18, -28, 0), handR=("r", -0.12, -0.83, 0.68), poleR=(-0.9, 0.2, 0.15),
               handL=("r", 0.46, -0.30, 0.84), shR=(0, 12, -4))
    low = pose(hit, root=(0, -0.61, 0), pel=(0.02, -0.06, -0.20), chest=(17, 16, 0), head=(-14, -30, 0),
               handR=("r", -0.08, -0.72, 0.45))
    rise = pose(end, root=(0, -0.65, 0), pel=(0, 0.0, -0.10), chest=(10, -2, 0), handR=("r", -0.25, -0.33, 0.78))
    rise["handR"] = ("r", -0.25, -0.33, 0.78)
    a, b = foot_at(FIGHT, "L"), foot_at(end, "L")
    ra, rb = foot_at(FIGHT, "R"), foot_at(end, "R")
    drag = (ra[0], ra[1] - 0.30, -20, 26, -20)
    return keyed(body, "Strike3",
                 [(0.0, FIGHT), (0.167, load), (0.300, top), (0.433, hit, "in"), (0.500, low, "out"), (0.633, rise),
                  (0.767, end)],
                 steps=[("L", 0.20, 0.42, a, b, 0.11, -10), ("R", 0.31, 0.45, ra, drag, 0.02),
                        ("R", 0.55, 0.72, drag, rb, 0.045)],
                 meta={"hit_hand": "R", "cut": 0.55})


def strike_run(body):
    """A lunge out of a run: one long stride, the glove driving ahead of the body."""
    go = 1.40
    end = shifted(FIGHT, 0, -go)
    start = pose(FIGHT, pel=(0, -0.01, -0.10), pelr=(10, -6, 0), spine=(8, 0, 0), chest=(8, -4, 0), head=(-18, 8, 0),
                 footL=(0.13, -0.18, 0, -6, 4, 6), footR=(-0.13, 0.24, 0.04, 40, -8, 6),
                 handR=("r", -0.36, 0.02, 0.86), handL=("r", 0.30, -0.36, 0.96))
    wind = pose(start, root=(0, -0.42, 0), pel=(0, 0.0, -0.12), pelr=(9, -28, 0), chest=(8, -18, 0), head=(-14, 46, 0),
                handR=("r", -0.45, 0.02, 0.80), poleR=(-0.35, 1, 0.1), handL=("r", 0.14, -0.52, 1.06))
    hit = pose(FIGHT, root=(0, -1.12, 0), pel=(0.02, -0.14, -0.165), pelr=(16, 12, 0), spine=(10, 10, 0),
               chest=(12, 18, 0), head=(-30, -36, 0), handR=("r", -0.06, -0.84, 0.98), poleR=(-0.8, 0.2, -0.5),
               handL=("r", 0.44, -0.14, 0.86), shR=(0, 14, 0))
    pass_by = pose(hit, root=(0, -0.82, 0), pel=(0.0, -0.07, -0.14), pelr=(13, -8, 0), spine=(9, -2, 0),
                   chest=(10, 0, 0), head=(-24, 4, 0), handR=("r", -0.36, -0.36, 0.90), poleR=(-0.85, 0.5, -0.3),
                   handL=("r", 0.36, -0.34, 0.94), shR=(0, 2, 0))
    over = pose(hit, root=(0, -1.28, 0), pel=(0.02, -0.10, -0.16), chest=(14, 22, 0), handR=("r", -0.02, -0.82, 0.92))
    rise = pose(end, root=(0, -1.38, 0), pel=(0, 0.02, -0.11), chest=(9, 0, 0))
    rise["handR"] = ("r", -0.26, -0.30, 0.90)
    l0, r0 = foot_at(start, "L"), foot_at(start, "R")
    lb, rb = foot_at(end, "L"), foot_at(end, "R")
    r1 = (-0.15, -0.66, -10, 0, -10)
    drag = (-0.17, -0.92, -30, 30, -30)
    return keyed(body, "StrikeRun",
                 [(0.0, start), (0.167, wind), (0.267, pass_by), (0.333, hit, "in"), (0.433, over, "out"), (0.567, rise), (0.700, end)],
                 steps=[("R", 0.0, 0.17, r0, r1, 0.12, 24), ("L", 0.14, 0.33, l0, lb, 0.16, -10),
                        ("R", 0.34, 0.45, r1, drag, 0.02), ("R", 0.50, 0.66, drag, rb, 0.05)],
                 meta={"hit_hand": "R", "cut": 0.47})


def pulse(body, poses):
    charge = poses["charge"]
    go = -0.20  # it kicks him back
    end = shifted(FIGHT, 0, -go)
    push = pose(FIGHT, pel=(0, -0.07, -0.11), pelr=(5, 12, 0), spine=(5, 10, 0), chest=(7, 16, 0), head=(-9, -34, 0),
                handR=("r", -0.08, -0.76, 1.05), poleR=(-0.8, 0.1, -0.55), wristR=(-18, 0, 0),
                handL=("r", 0.30, -0.02, 0.90), shR=(0, 12, 0))
    kick = pose(push, root=(0, 0.11, 0), pel=(0, 0.0, -0.10), pelr=(-4, 6, 0), spine=(-6, 6, 0), chest=(-10, 8, 0),
                head=(6, -18, 0), handR=("r", -0.12, -0.60, 1.20), shR=(0, 2, 8))
    settle = pose(end, pel=(0, 0.02, -0.09), chest=(3, -8, 0))
    settle["handR"] = ("r", -0.28, -0.24, 0.94)
    a, b = foot_at(FIGHT, "L"), foot_at(end, "L")
    ra, rb = foot_at(FIGHT, "R"), foot_at(end, "R")
    return keyed(body, "Pulse",
                 [(0.0, charge), (0.100, push, "in"), (0.233, kick, "out"), (0.433, settle), (0.600, end)],
                 steps=[("R", 0.12, 0.27, ra, rb, 0.05), ("L", 0.22, 0.42, a, b, 0.035, -6)],
                 meta={"hit_hand": "R", "cut": 0.40})


def guard_moves(body, poses):
    g = poses["guard"]
    jolt = pose(g, pel=(0, 0.075, -0.125), pelr=(-3, -10, 0), spine=(0, -3, 0), chest=(-3, -3, 0), head=(12, 13, 0),
                handR=("r", -0.09, -0.30, 1.25), handL=("r", 0.15, -0.22, 1.00))
    hit = keyed(body, "GuardHit", [(0.0, g), (0.067, jolt, "out"), (0.200, pose(g, pel=(0, 0.015, -0.11), chest=(11, -3, 0))),
                                   (0.333, g)])
    snap = pose(g, pel=(0, -0.03, -0.09), pelr=(3, 6, 0), chest=(8, 10, 0), head=(-2, -8, 0),
                handR=("r", -0.10, -0.66, 1.20), poleR=(-0.85, 0.1, -0.5), wristR=(-30, 0, 0), shR=(0, 10, 0))
    pull = pose(g, pel=(0, 0.05, -0.12), pelr=(0, -18, 0), chest=(4, -12, 0), head=(2, 30, 0),
                handR=("r", -0.20, -0.22, 1.12), wristR=(-6, 0, 0))
    catch = keyed(body, "Catch", [(0.0, g), (0.100, snap, "in"), (0.200, pull, "out"), (0.400, g)],
                  meta={"hit_hand": "R", "cut": 0.25})
    return [hit, catch]


def dodge(body, name, dx, dy):
    """A low burst of 2.2 m: push off, skim, land one foot then the other, end ready."""
    far = 2.2
    end = shifted(FIGHT, dx * far, dy * far)
    fwd, side = -dy, dx  # which way the lean goes

    def at(s, **k):
        q = pose(FIGHT, root=(dx * far * s, dy * far * s, 0), **k)
        return q

    lean_p, lean_r = 22 * fwd, 20 * side
    dip = at(0.02, pel=(-dx * 0.02, -dy * 0.02, -0.17), pelr=(lean_p * 0.3, -14, lean_r * 0.3),
             chest=(9 + lean_p * 0.2, -8, lean_r * 0.2))
    fly = at(0.45, pel=(dx * 0.05, dy * 0.05, -0.14), pelr=(lean_p * 0.6, -10, lean_r * 0.6),
             spine=(5 + lean_p * 0.35, -4, lean_r * 0.3), chest=(6 + lean_p * 0.25, -6, lean_r * 0.2),
             head=(-4 - lean_p * 0.8, 20, -lean_r * 0.8),
             handL=("r", 0.30, -0.44, 0.92), handR=("r", -0.34, -0.32, 0.86))
    land = at(0.91, pel=(-dx * 0.02, -dy * 0.02, -0.19), pelr=(-lean_p * 0.15, -14, -lean_r * 0.25),
              chest=(12, -8, -lean_r * 0.1), head=(-8, 22, 0))
    keys = [(0.0, FIGHT), (0.067, dip), (0.167, fly, "in"), (0.333, land, "out"), (0.467, end)]
    a, b = foot_at(FIGHT, "L"), foot_at(end, "L")
    ra, rb = foot_at(FIGHT, "R"), foot_at(end, "R")
    left_first = (dx > 0) or (dy < 0)
    first = ("L", 0.033, 0.30, a, b, 0.09, 16) if left_first else ("R", 0.033, 0.30, ra, rb, 0.09, 16)
    then = ("R", 0.10, 0.367, ra, rb, 0.075, 22) if left_first else ("L", 0.10, 0.367, a, b, 0.075, 22)
    return keyed(body, name, keys, steps=[first, then], meta={"cut": 0.37})


def hits(body):
    f, l = foot_at(FIGHT, "R"), foot_at(FIGHT, "L")
    snap = pose(FIGHT, pel=(0, 0.085, -0.09), pelr=(-9, -18, 0), spine=(-11, -8, 3), chest=(-16, -14, 5), head=(-2, 24, -8),
                handL=("r", 0.36, -0.20, 1.06), handR=("r", -0.40, -0.02, 1.00))
    whip = pose(snap, pel=(0, 0.075, -0.11), chest=(-10, -11, 3), head=(-18, 20, -4))
    ret = pose(FIGHT, pel=(0, 0.02, -0.095), chest=(9, -8, 0), head=(2, 22, 0))
    front = keyed(body, "HitF", [(0.0, FIGHT), (0.067, snap, "out"), (0.133, whip), (0.267, ret), (0.367, FIGHT)])
    jolt = pose(FIGHT, pel=(0, -0.085, -0.10), pelr=(9, -12, 0), spine=(13, -3, 0), chest=(18, -5, 0), head=(-24, 18, 0),
                handL=("r", 0.40, -0.50, 0.90), handR=("r", -0.44, -0.46, 0.86))
    nod = pose(jolt, pel=(0, -0.07, -0.12), chest=(14, -6, 0), head=(12, 18, 0))
    back = keyed(body, "HitB", [(0.0, FIGHT), (0.067, jolt, "out"), (0.133, nod), (0.267, pose(FIGHT, chest=(2, -8, 0))),
                                (0.367, FIGHT)])
    return [front, back]


def stagger(body):
    go = 0.65  # backwards
    end = shifted(FIGHT, 0, go)
    blow = pose(FIGHT, root=(0, 0.08, 0), pel=(0, 0.07, -0.08), pelr=(-10, -20, -4), spine=(-12, -8, 4), chest=(-18, -12, 6),
                head=(-4, 20, -10), handL=("r", 0.50, -0.20, 1.14), handR=("r", -0.52, 0.02, 1.10),
                poleL=(0.5, 0.6, -0.6), poleR=(-0.5, 0.6, -0.6))
    reel = pose(blow, root=(0, 0.40, 0), pel=(-0.03, 0.04, -0.12), pelr=(-3, -10, 3), chest=(-6, 2, -5), head=(-12, 6, 6),
                handL=("r", 0.52, -0.08, 0.94), handR=("r", -0.46, -0.20, 1.14))
    catch = pose(end, root=(0, 0.62, 0), pel=(0, -0.04, -0.16), pelr=(9, -14, 0), chest=(13, -8, 0), head=(-9, 22, 0))
    catch["handL"] = ("r", 0.24, -0.34, 0.86)
    catch["handR"] = ("r", -0.34, -0.18, 0.78)
    a, b = foot_at(FIGHT, "L"), foot_at(end, "L")
    ra, rb = foot_at(FIGHT, "R"), foot_at(end, "R")
    mid = (-0.20, 0.55, -30, 0, -30)
    return keyed(body, "Stagger", [(0.0, FIGHT), (0.100, blow, "out"), (0.300, reel), (0.500, catch), (0.700, end)],
                 steps=[("R", 0.08, 0.26, ra, mid, 0.09, -8), ("L", 0.22, 0.45, a, b, 0.09, -8),
                        ("R", 0.45, 0.62, mid, rb, 0.045)])


# Flat on his back, propped on the pack and dish (used by Knock's end and GetUp's start).
def lying():
    return pose(IDLE, pel=(0.0, 0.10, -0.40), pelr=(-42, 0, 3), spine=(-4, 0, 0), chest=(-4, 4, 0), head=(24, -14, 6),
                footL=(0.21, -0.34, 0, -18, 16, 20), footR=(-0.22, -0.20, 0, 0, -22, 26),
                handL=("r", 0.56, 0.20, 0.13), handR=("r", -0.60, 0.08, 0.13),
                poleL=(0.3, 0.2, 1), poleR=(-0.3, 0.2, 1))


def knock(body):
    go = 1.30
    lie = shifted(lying(), 0, go)
    blow = pose(FIGHT, root=(0, 0.16, 0), pel=(0, 0.08, -0.06), pelr=(-18, -14, 0), spine=(-14, -6, 0), chest=(-20, -8, 0),
                head=(16, 14, 0), handL=("r", 0.44, -0.24, 1.18), handR=("r", -0.46, -0.20, 1.16),
                poleL=(0.6, 0.4, -0.6), poleR=(-0.6, 0.4, -0.6))
    air = pose(blow, root=(0, 0.72, 0), pel=(0, 0.10, -0.08), pelr=(-36, -6, 0), head=(20, 4, 0),
               footL=(0.20, 0.32, 0.20, -26, 6, 10), footR=(-0.19, 0.72, 0.09, -10, -20, 10),
               handL=("r", 0.56, 0.06, 0.92), handR=("r", -0.58, 0.10, 0.90))
    slam = pose(lie, root=(0, 1.16, 0), pel=(0, 0.10, -0.43), pelr=(-48, 0, 3), head=(6, -10, 4),
                footL=(0.21, 0.92, 0.14, -30, 16, 20), footR=(-0.22, 1.02, 0.08, -16, -22, 26),
                handL=("r", 0.55, 0.28, 0.32), handR=("r", -0.60, 0.20, 0.32))
    bounce = pose(lie, root=(0, 1.25, 0), pel=(0, 0.10, -0.37), pelr=(-39, 0, 3), head=(30, -14, 6))
    bounce["footL"] = (0.21, 0.96, 0.05, -20, 16, 20)
    bounce["footR"] = (-0.22, 1.10, 0.02, -6, -22, 26)
    for q in (slam, bounce):  # hands fixed to the ground are given from the root
        q["handL"] = ("r", 0.56, 0.24, q["handL"][3])
        q["handR"] = ("r", -0.60, 0.16, q["handR"][3])
    lie_end = dict(lie)
    lie_end["handL"] = lying()["handL"]
    lie_end["handR"] = lying()["handR"]
    return keyed(body, "Knock", [(0.0, FIGHT), (0.100, blow, "out"), (0.300, air), (0.500, slam, "in"),
                                 (0.633, bounce, "out"), (0.800, lie_end), (1.000, lie_end)], lag=False)


def get_up(body):
    lie = lying()
    lift = pose(lie, pel=(0.02, 0.06, -0.42), pelr=(-28, -8, -4), spine=(8, -4, 0), chest=(12, -6, 0), head=(12, 0, 0),
                footL=(0.20, -0.30, 0, 0, 12, 18), footR=(-0.24, -0.06, 0, 0, -28, 28),
                handL=("r", 0.40, -0.08, 0.50), handR=("r", -0.40, 0.34, 0.08), poleR=(-1, 0.4, 0.4))
    over = pose(lie, pel=(0.02, -0.14, -0.34), pelr=(14, -8, -2), spine=(14, -4, 0), chest=(16, -4, 0), head=(-18, 10, 0),
                footL=(0.18, -0.28, 0, 0, 8, 14), footR=(-0.20, 0.10, 0, 34, -28, 20),
                handL=("r", 0.30, -0.36, 0.62), handR=("r", -0.36, -0.22, 0.14), poleR=(-1, 0.4, 0.2))
    kneel = pose(FIGHT, pel=(0.01, -0.02, -0.22), pelr=(10, -14, 0), chest=(12, -8, 0), head=(-12, 20, 0),
                 handL=("r", 0.22, -0.36, 0.82), handR=("r", -0.33, -0.18, 0.62))
    a, ra = foot_at(lie, "L"), foot_at(lie, "R")
    b, rb = foot_at(FIGHT, "L"), foot_at(FIGHT, "R")
    r1 = (-0.20, 0.10, -28, 34, -28)
    return keyed(body, "GetUp", [(0.0, lie), (0.300, lift), (0.600, over), (0.833, kneel), (1.100, FIGHT)],
                 steps=[("L", 0.16, 0.36, a, (0.18, -0.28, 8, 0, 8), 0.06, 0), ("R", 0.30, 0.56, ra, r1, 0.08, 10),
                        ("L", 0.70, 0.90, (0.18, -0.28, 8, 0, 8), b, 0.05), ("R", 0.84, 1.03, r1, rb, 0.04)], lag=False)


def jumps(body, poses):
    fall = poses["fall"]
    crouch = pose(IDLE, pel=(0, 0.035, -0.15), pelr=(10, 0, 0), spine=(8, 0, 0), chest=(8, 0, 0), head=(-12, 0, 0),
                  handL=("c", 0.40, 0.10, 0.60), handR=("c", -0.40, 0.10, 0.60))
    rise = pose(IDLE, pel=(0, -0.02, 0.02), pelr=(3, 0, 0), chest=(-4, 0, 0), head=(4, 0, 0),
                footL=(0.14, -0.01, 0.015, 40, 7, 4), footR=(-0.14, 0.02, 0.01, 40, -9, 4),
                handL=("c", 0.42, -0.26, 0.82), handR=("c", -0.42, -0.24, 0.80))
    start = keyed(body, "JumpStart", [(0.0, IDLE), (0.100, crouch, "out"), (0.200, rise, "in"), (0.333, fall, "out")],
                  lag=False)
    touch = pose(IDLE, pel=(0, 0.0, -0.035), pelr=(4, 0, 0), head=(6, 0, 0),
                 footL=(0.15, -0.02, 0, 10, 7, 6), footR=(-0.15, 0.03, 0, 14, -9, 6),
                 handL=("c", 0.48, -0.14, 0.72), handR=("c", -0.48, -0.12, 0.70))
    deep = pose(IDLE, pel=(0, 0.05, -0.17), pelr=(12, 0, 0), spine=(9, 0, 0), chest=(9, 0, 0), head=(-4, 0, 0),
                footL=(0.155, -0.02, 0, 0, 9, 10), footR=(-0.155, 0.03, 0, 0, -11, 10),
                handL=("c", 0.42, -0.16, 0.56), handR=("c", -0.42, -0.14, 0.55))
    up = pose(IDLE, pel=(0, 0.01, -0.012), chest=(-1, 0, 0), head=(-4, 0, 0))
    land = keyed(body, "Land", [(0.0, touch), (0.100, deep, "out"), (0.300, up), (0.400, IDLE)])
    hit = pose(IDLE, pel=(0, 0.02, -0.12), pelr=(12, -4, 0), chest=(8, 0, 0), head=(4, 0, 0),
               footL=(0.19, -0.20, 0, 0, 12, 10), footR=(-0.17, 0.30, 0, 28, -14, 8),
               handL=("r", 0.36, -0.34, 0.60), handR=("r", -0.52, 0.04, 0.90))
    knee = pose(hit, pel=(0.02, 0.01, -0.36), pelr=(16, -10, 0), spine=(14, -4, 0), chest=(16, 2, 0), head=(6, 8, 0),
                footL=(0.19, -0.20, 0, 0, 12, 24), footR=(-0.17, 0.30, 0, 62, -14, 6),
                handL=("r", 0.27, -0.46, 0.14), poleL=(0.8, 0.5, 0.2), handR=("r", -0.66, -0.10, 0.64),
                poleR=(-0.4, 1, 0.3))
    low = pose(knee, pel=(0.02, 0.01, -0.375), chest=(19, 2, 0), head=(14, 8, 0))
    rise2 = pose(knee, pel=(0.01, 0.01, -0.22), pelr=(10, -4, 0), chest=(8, 0, 0), head=(-14, 2, 0),
                 handL=("r", 0.36, -0.28, 0.55), handR=("r", -0.42, -0.04, 0.60))
    ra = foot_at(knee, "R")
    hard = keyed(body, "LandHard", [(0.0, hit), (0.133, knee, "out"), (0.267, low), (0.433, rise2), (0.600, IDLE)],
                 steps=[("L", 0.36, 0.55, foot_at(knee, "L"), foot_at(IDLE, "L"), 0.05),
                        ("R", 0.30, 0.50, ra, foot_at(IDLE, "R"), 0.06)])
    return [start, land, hard]


def throws(body, poses):
    carry = poses["carry"]

    def throw(name, length, go, hard):
        k = length / 0.6
        end = shifted(FIGHT, 0, -go)
        back = pose(FIGHT, root=(0, -0.02, 0), pel=(-0.02, 0.05, -0.08 - 0.02 * hard), pelr=(-3, -30 - 10 * hard, 0),
                    spine=(-4, -12, 0), chest=(-6 - 4 * hard, -16 - 6 * hard, -4), head=(4, 52 + 12 * hard, 0),
                    handR=("r", -0.42, 0.18 + 0.04 * hard, 1.20 + 0.14 * hard), poleR=(-1, 0.4, -0.3),
                    handL=("r", 0.18, -0.50, 1.08), shR=(0, -10, 8))
        fling = pose(FIGHT, root=(0, -go * 0.8, 0), pel=(0.01, -0.07, -0.11), pelr=(8, 14, 0), spine=(8 + 4 * hard, 12, 0),
                     chest=(10 + 6 * hard, 18, 0), head=(-14, -38, 0), handR=("r", -0.10, -0.74, 1.10), poleR=(-0.9, 0.1, -0.3),
                     handL=("r", 0.32, -0.02, 0.90), shR=(0, 14, 4))
        over = pose(fling, root=(0, -go * 0.93, 0), chest=(16 + 8 * hard, 26, 0), head=(-14, -46, 0),
                    handR=("r", 0.14, -0.50, 0.68), poleR=(-0.9, -0.1, 0.1))
        a, b = foot_at(FIGHT, "L"), foot_at(end, "L")
        ra, rb = foot_at(FIGHT, "R"), foot_at(end, "R")
        return keyed(body, name, [(0.0, carry), (0.233 * k, back), (0.333 * k, fling, "in"), (0.433 * k, over, "out"),
                                  (length, end)],
                     steps=[("L", 0.14 * k, 0.32 * k, foot_at(carry, "L"), b, 0.06 + 0.03 * hard, -8),
                            ("R", 0.0, 0.14 * k, foot_at(carry, "R"), ra, 0.035), ("R", 0.38 * k, 0.56 * k, ra, rb, 0.04)],
                     meta={"hit_hand": "R", "cut": round(0.44 * k, 3)})

    return [throw("Throw", 0.6, 0.18, 0), throw("ThrowHard", 0.8, 0.42, 1)]


def gestures(body, poses):
    I = IDLE
    lean = pose(I, pel=(0, 0.0, -0.035), pelr=(4, 6, 0), chest=(7, 8, 0), head=(2, -10, 0),
                handR=("r", -0.16, -0.50, 0.96), poleR=(-0.8, 0.4, -0.5), wristR=(-10, 0, 0))
    press = pose(lean, pel=(0, -0.025, -0.04), chest=(11, 9, 0), head=(9, -10, 0), handR=("r", -0.14, -0.60, 0.95), wristR=(8, 0, 0))
    interact = keyed(body, "Interact", [(0.0, I), (0.400, lean), (0.567, press), (0.733, lean), (0.900, lean), (1.333, I)],
                     meta={"cut": 0.9})
    down = pose(I, pel=(0.01, 0.09, -0.27), pelr=(22, 8, 0), spine=(20, 4, 0), chest=(22, 4, 0), head=(-12, -8, 0),
                footL=(0.17, -0.12, 0, 0, 12, 18), footR=(-0.18, 0.13, 0, 24, -22, 16),
                handR=("r", -0.14, -0.54, 0.24), poleR=(-1, 0.3, 0.1), handL=("r", 0.36, -0.28, 0.52), poleL=(1, 0.2, 0.2))
    grab = pose(down, pel=(0.01, 0.09, -0.285), handR=("r", -0.12, -0.55, 0.17), wristR=(12, 0, 0))
    lift = pose(I, pel=(0, 0.02, -0.07), chest=(4, -2, 0), head=(12, -8, 0), handR=("r", -0.22, -0.38, 0.92),
                poleR=(-0.7, 0.5, -0.5), wristR=(-20, 0, 0))
    a, ra = foot_at(I, "L"), foot_at(I, "R")
    al, rl = foot_at(down, "L"), foot_at(down, "R")
    pickup = keyed(body, "PickUp", [(0.0, I), (0.433, down), (0.567, grab), (0.933, lift), (1.333, I)],
                   steps=[("L", 0.02, 0.28, a, al, 0.05), ("R", 0.08, 0.34, ra, rl, 0.05),
                          ("L", 0.86, 1.14, al, a, 0.05), ("R", 0.96, 1.22, rl, ra, 0.05)], meta={"cut": 0.93})
    gather = pose(I, pel=(0, 0.02, -0.09), pelr=(6, 0, 0), chest=(8, 0, 0), head=(8, 0, 0),
                  handL=("r", 0.32, -0.20, 0.72), handR=("r", -0.32, -0.20, 0.72), poleL=(1, 0.4, -0.3), poleR=(-1, 0.4, -0.3))
    pump = pose(I, pel=(0, -0.01, -0.004), pelr=(-3, -8, 0), chest=(-8, -8, 0), head=(-12, 8, 0),
                handR=("r", -0.36, -0.14, 1.66), poleR=(-1, -0.1, -0.3), handL=("r", 0.36, -0.22, 0.90),
                poleL=(0.8, 0.5, -0.4), shR=(0, 0, 16))
    half = pose(pump, pel=(0, 0.0, -0.065), chest=(0, -4, 0), head=(2, 4, 0), handR=("r", -0.40, -0.22, 1.30), shR=(0, 0, 8))
    cheer = keyed(body, "Cheer", [(0.0, I), (0.267, gather), (0.467, pump, "in"), (0.700, half), (0.900, pump, "in"),
                                  (1.233, pump), (1.800, I)], meta={"cut": 1.3})
    draw = pose(I, pel=(0, 0.02, -0.05), pelr=(0, 8, 0), chest=(2, 12, 0), head=(0, -16, 0),
                handL=("r", 0.40, -0.02, 1.02), poleL=(0.9, 0.6, -0.4))
    point = pose(I, pel=(0, -0.025, -0.045), pelr=(3, -10, 0), chest=(5, -16, 0), head=(-4, 24, 0),
                 handL=("r", 0.18, -0.68, 1.16), poleL=(0.9, 0.1, -0.45), shL=(0, -10, 6), handR=("r", -0.40, 0.04, 0.60))
    command = keyed(body, "Command", [(0.0, I), (0.200, draw), (0.333, point, "in"), (0.700, pose(point, handL=("r", 0.18, -0.66, 1.15))),
                                      (1.067, I)], meta={"cut": 0.7})
    cock = pose(I, pel=(-0.02, 0.04, -0.09), pelr=(-4, -28, 0), spine=(-4, -10, 0), chest=(-6, -14, -4), head=(-10, 46, 0),
                handR=("r", -0.46, 0.18, 0.90), poleR=(-0.7, 0.8, 0.2), handL=("r", 0.20, -0.40, 1.10))
    fire = pose(I, pel=(0, -0.05, -0.01), pelr=(4, 14, 0), spine=(-2, 10, 0), chest=(-7, 16, 4), head=(-22, -34, 0),
                handR=("r", -0.14, -0.50, 1.66), poleR=(-1, -0.1, -0.2), shR=(0, 12, 16),
                handL=("r", 0.36, 0.14, 0.78), footR=(-0.135, 0.01, 0, 24, -9, 4))
    hook = keyed(body, "Hook", [(0.0, I), (0.167, cock), (0.300, fire, "in"),
                                (0.500, pose(fire, handR=("r", -0.14, -0.47, 1.69)), "out")],
                 meta={"hit_hand": "R", "cut": 0.33})
    return [interact, pickup, cheer, command, hook]


def all_clips(body):
    loops, poses = A.standing()
    out = loops + A.locomotion()
    out += [strike1(body), strike2(body), strike3(body), strike_run(body), pulse(body, poses)]
    out += guard_moves(body, poses)
    out += [dodge(body, "DodgeF", 0, -1), dodge(body, "DodgeB", 0, 1), dodge(body, "DodgeL", 1, 0), dodge(body, "DodgeR", -1, 0)]
    out += hits(body) + [stagger(body), knock(body), get_up(body)]
    out += jumps(body, poses) + throws(body, poses) + gestures(body, poses)
    return out
