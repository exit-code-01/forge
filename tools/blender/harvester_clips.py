"""The harvester's motion and its preview frames (used by build_harvester.py).

A frame is a few controls: how the chest leans, where the middle of the claw is, where the
saw of the trimming arm is (angle round the machine, distance, height). Both arms are solved
from those, so what the claw holds is where the rules of the fight expect it. Angles: az 0 is
ahead, +90 the machine's left, 180 behind. The turret is never turned here (the game does that).
"""
import math
import os

import bpy
from mathutils import Matrix, Vector

import body_anim as A
import foe_kit as F
import build_harvester as H
from foe_kit import V, rot, track, shudder, wave


def P(body=(0, 0, 0, 0, 0, 0), head=(0, 0, 0), muz=(-4.5, -3.9, 2.2), cp=0.0, jaw=16.0, pole=(0.0, 0.3, 1.0),
      saw=(124.0, 4.1, 3.4), hub=0.0, knock=0.0, shake=0.0):
    return dict(body=body, head=head, muz=muz, cp=(cp,), jaw=(jaw,), pole=pole, saw=saw, hub=(hub,), knock=(knock,),
                shake=(shake,))


def blend(t, keys):
    """keys: [(time, pose, ease into it)]; every control eased on its own."""
    return {k: track(t, [(kt, tuple(p[k]), *e) for kt, p, *e in keys]) for k in keys[0][1]}


def add(p, key, i, v):
    q = list(p[key])
    q[i] += v
    p[key] = tuple(q)


def stop(p, t, at, size=1.0):
    """The whole machine rings when something heavy stops."""
    q = shudder(t, at, size, 7.5, 7.0)
    add(p, "body", 0, 1.8 * q)
    add(p, "body", 5, -0.05 * q)
    add(p, "muz", 2, -0.22 * q)
    add(p, "head", 0, 3.0 * q)
    add(p, "saw", 2, -0.12 * q)


IDLE = P()
HOLD = P(body=(-5, -5, -3, 0, 0.12, 0.02), head=(2, 0, 0), muz=(-3.7, 1.5, 8.5), cp=-12, jaw=0, pole=(-1.0, -0.5, 0.2),
         saw=(118, 4.0, 3.2))
DOWN = P(body=(9, -16, -9, -0.1, -0.1, -0.55), head=(22, -28, 0), muz=(-6.4, -1.5, 0.62), jaw=44, pole=(-0.5, 0.4, 1.0),
         saw=(100, 4.4, 4.0))
SLEEP = P(body=(30, 4, 5, 0, -0.10, -1.40), head=(30, 14, 8), muz=(-1.9, -5.5, 0.50), cp=12, jaw=-4,
          pole=(-0.45, 0.5, 1.0), saw=(64, 4.4, 0.75))
REST = P(body=(14, -5, -4, 0, -0.20, -0.75), head=(14, -6, 3), muz=(-3.9, -5.3, 0.58), jaw=30, pole=(-0.7, 0.3, 1.0),
         saw=(104, 3.9, 1.9))


def idle(t):
    scan = track(t, [(0, 0.0), (0.5, 0.0), (1.0, 20.0, "b"), (2.0, 19.0), (2.7, -18.0, "b"), (3.4, -17.0), (4.0, 0.0)])
    br = wave(t, 4.0)
    p = P(body=(0.8 * br, scan * 0.12, 0, 0, 0, 0.07 * br), head=(2.5 * wave(t, 4.0, 0.3), scan, 0),
          muz=(-4.5, -3.9 + 0.12 * wave(t, 4.0, -0.2), 2.2 + 0.20 * wave(t, 4.0, -0.15)),
          jaw=track(t, [(0, 16.0), (1.6, 16.0), (1.82, 34.0, "b"), (2.2, 34.0), (2.36, 4.0, "i"), (3.0, 16.0)]),
          saw=(124 + track(t, [(0, 0.0), (0.8, 0.0), (1.1, 16.0, "b"), (2.6, 16.0), (2.9, 0.0, "b")]), 4.1,
               3.4 + 0.1 * br), hub=6 * wave(t, 4.0, 0.1))
    stop(p, t, 2.36, 0.25)
    return p


def sleep(t):
    br = wave(t, 5.0)
    p = P(**{k: (v[0] if len(v) == 1 else v) for k, v in SLEEP.items()})
    add(p, "body", 5, 0.04 * br)
    add(p, "head", 0, 1.2 * br)
    add(p, "muz", 2, 0.02 * br)
    return p


def wake(t):
    jerk = P(body=(25, 4, 4, 0, -0.08, -1.22), head=(34, 14, 8), muz=(-2.0, -5.4, 0.62), cp=12, jaw=10,
             pole=(-0.45, 0.5, 1.0), saw=(64, 4.4, 0.85))
    heave = P(body=(19, -3, -2, 0, -0.05, -0.75), head=(30, 6, 3), muz=(-4.4, -5.0, 1.5), jaw=38, pole=(-0.5, 0.4, 1.0),
              saw=(90, 4.4, 2.2))
    tall = P(body=(-7, 0, 0, 0, 0.1, 0.14), head=(26, 0, 0), muz=(-3.6, -2.2, 8.2), jaw=46, pole=(-1.0, -0.2, 0.4),
             saw=(132, 4.2, 5.0))
    back = P(body=(1, 0, 0, 0, 0, -0.02), head=(-12, 0, 0), muz=(-3.4, -4.4, 3.0), saw=(124, 4.1, 3.4))
    p = blend(t, [(0, SLEEP), (0.25, SLEEP), (0.42, jerk, "o"), (0.62, jerk), (1.35, heave, "s"), (2.20, tall, "b"),
                  (2.42, tall), (2.95, back, "b"), (3.2, IDLE)])
    # shaking the earth off: fast and dying away
    k = max(0.0, min(1.0, (t - 0.9) * 4)) * max(0.0, min(1.0, (1.9 - t) * 3))
    add(p, "body", 1, 7.0 * k * math.sin(t * 2 * math.pi * 4.2))
    add(p, "body", 2, 4.0 * k * math.sin(t * 2 * math.pi * 4.2 + 1.4))
    add(p, "muz", 0, 0.30 * k * math.sin(t * 2 * math.pi * 4.2 + 0.6))
    p["shake"] = (k + max(0.0, 1 - abs(t - 0.45) * 5),)
    # the eye comes up last
    p["head"] = (track(t, [(0, 30.0), (0.42, 34.0), (1.35, 30.0), (2.45, 27.0), (2.85, -13.0, "b"), (3.2, 0.0)]),
                 p["head"][1], p["head"][2])
    stop(p, t, 0.42, 0.6)
    stop(p, t, 2.20, 0.8)
    return p


def pull(t):
    ready = P(body=(-3, 4, 2, 0, 0.05, 0.05), head=(8, -18, 0), muz=(-4.4, -4.0, 3.6), jaw=40, pole=(-0.3, 0.3, 1.0))
    strain = dict(DOWN)
    strain.update(body=(13, -18, -11, -0.12, -0.14, -0.75), jaw=(0.0,))
    rip = P(body=(-6, -10, -3, 0, 0.1, 0.10), head=(4, -20, 0), muz=(-6.2, -1.3, 3.4), jaw=0, pole=(-0.8, 0.2, 1.0),
            saw=(108, 4.3, 4.4))
    mid = P(body=(-5, -8, -4, 0, 0.1, 0.05), head=(0, -10, 0), muz=(-5.6, -0.2, 6.6), jaw=0, pole=(-1.0, -0.2, 0.5))
    closed = dict(DOWN)
    closed.update(jaw=(0.0,))
    p = blend(t, [(0, IDLE), (0.18, ready, "o"), (0.60, DOWN, "i"), (0.70, DOWN), (0.82, closed, "i"),
                  (1.06, strain, "o"), (1.32, rip, "o"), (1.60, mid, "l"), (1.96, HOLD, "o"), (2.0, HOLD)])
    k = max(0.0, min(1.0, (t - 0.84) * 8)) * max(0.0, min(1.0, (1.08 - t) * 14))
    add(p, "muz", 2, 0.10 * k * math.sin(t * 2 * math.pi * 12))
    add(p, "body", 2, 1.6 * k * math.sin(t * 2 * math.pi * 12 + 1))
    p["shake"] = (k + max(0.0, 1 - abs(t - 1.2) * 4),)
    stop(p, t, 0.60, 0.7)
    stop(p, t, 0.82, 0.4)
    if t < 1.9:
        stop(p, t, 1.32, 0.7)
    return p


def hold(t):
    p = P(**{k: (v[0] if len(v) == 1 else v) for k, v in HOLD.items()})
    tr = math.sin(t / 1.6 * 2 * math.pi * 14)
    add(p, "muz", 0, 0.035 * tr)
    add(p, "muz", 2, 0.05 * math.sin(t / 1.6 * 2 * math.pi * 17) + 0.10 * wave(t, 1.6))
    add(p, "body", 0, 0.8 * wave(t, 1.6) + 0.25 * tr)
    add(p, "head", 0, -1.5 * wave(t, 1.6, 0.2))
    p["shake"] = (0.5,)
    return p


def throw(t):
    cock = P(body=(-9, -9, -4, 0, 0.22, 0.05), head=(-6, 4, 0), muz=(-3.6, 2.4, 8.9), cp=-28, jaw=0,
             pole=(-1.0, -0.5, 0.2), saw=(118, 4.0, 3.4))
    over = P(body=(2, -2, -1, 0, 0, 0), head=(2, 2, 0), muz=(-2.3, -1.6, 8.9), jaw=0, pole=(-1.0, -0.2, 0.5),
             saw=(122, 4.0, 3.2))
    letgo = P(body=(15, 9, 3, 0, -0.30, -0.25), head=(6, 2, 0), muz=(-0.5, -5.7, 5.4), cp=6, jaw=6,
              pole=(-1.0, 0.0, 0.6), saw=(130, 4.2, 3.6))
    through = P(body=(23, 17, 5, 0, -0.45, -0.55), head=(-6, -10, 0), muz=(0.3, -5.6, 1.6), cp=30, jaw=50,
                pole=(-1.0, 0.1, 0.6), saw=(142, 4.3, 3.8))
    end = P(body=(17, 10, 3, 0, -0.32, -0.45), head=(2, -4, 0), muz=(-0.9, -5.5, 1.7), cp=18, jaw=36,
            pole=(-1.0, 0.2, 0.7), saw=(128, 4.1, 3.4))
    p = blend(t, [(0, HOLD), (0.07, cock, "o"), (0.14, over, "i"), (0.22, letgo, "l"), (0.36, through, "o"),
                  (0.6, end)])
    stop(p, t, 0.36, 1.0)
    return p


def rest(t):
    br = wave(t, 2.4)
    p = P(**{k: (v[0] if len(v) == 1 else v) for k, v in REST.items()})
    add(p, "body", 0, 1.6 * br)
    add(p, "body", 5, 0.09 * br)
    add(p, "head", 0, 4.0 * wave(t, 2.4, -0.2))
    add(p, "saw", 2, 0.18 * wave(t, 2.4, -0.15))
    p["hub"] = (-9 * wave(t, 2.4, 0.2),)
    p["shake"] = (max(0.0, br) * 0.6,)
    return p


def hurt(t):
    hit = P(body=(-20, 12, 8, 0.15, 0.55, 0.15), head=(-26, -30, -14), muz=(-5.8, -1.6, 6.4), cp=-20, jaw=46,
            pole=(-1.0, 0.0, 0.5), saw=(150, 4.4, 5.6), hub=-70, knock=1.0)
    sink = P(body=(17, -6, -6, -0.1, -0.15, -1.20), head=(34, 10, 8), muz=(-4.4, -4.8, 0.65), jaw=30,
             pole=(-0.7, 0.3, 1.0), saw=(100, 4.0, 1.3), hub=-320, knock=0.3)
    low = dict(sink)
    low.update(body=(14, -4, -5, -0.08, -0.12, -1.05), head=(26, 6, 6), hub=(-345.0,), knock=(0.0,))
    up = dict(IDLE)
    up.update(hub=(-360.0,))
    p = blend(t, [(0, IDLE), (0.11, hit, "o"), (0.24, hit), (0.58, sink, "i"), (0.82, low), (1.4, up, "b")])
    q = shudder(t, 0.11, 1.0, 8.0, 6.0)
    add(p, "body", 2, 5.0 * q)
    add(p, "head", 1, 12.0 * q)
    add(p, "muz", 0, 0.35 * q)
    p["shake"] = (max(0.0, 1 - t * 1.6),)
    stop(p, t, 0.58, 1.0)
    return p


def sweep(t):
    low = P(body=(10, 0, 0, 0, -0.05, -1.00), head=(-6, 0, 0), muz=(-5.2, -2.6, 5.6), cp=0, jaw=2,
            pole=(-1.0, 0.1, 0.6), saw=(180, 4.7, 1.4))
    set_ = dict(low)
    set_.update(body=(13, 0, 0, 0, -0.05, -1.12), saw=(180.0, 5.1, 0.62), jaw=(20.0,))
    up = dict(IDLE)
    p = blend(t, [(0, IDLE), (0.50, low, "b"), (0.72, low), (0.98, set_, "i"), (1.95, set_), (2.2, up, "s")])
    # the whole chest goes round with the chain: it starts behind, and the rules start it there too
    k = max(0.0, min(1.0, (t - 1.0) / 0.95))
    lead = track(t, [(0, 0.0), (0.72, 0.0), (0.96, -9.0, "o"), (1.02, 0.0, "i"), (2.2, 0.0)])
    add(p, "body", 1, lead + 360.0 * k)
    add(p, "body", 2, 3.0 * math.sin(math.pi * k))
    if t >= 1.95:
        q = shudder(t, 1.95, 1.0, 6.0, 8.0)
        add(p, "body", 1, 7.0 * q)
    p["shake"] = (max(0.0, 1 - abs(t - 0.5) * 6) + max(0.0, 1 - abs(t - 1.0) * 6) + (0.8 if 0 < k < 1 else 0.0),)
    stop(p, t, 0.50, 0.9)
    stop(p, t, 0.98, 0.5)
    return p


def feint(t):
    lunge = P(body=(14, 4, 1, 0, -0.20, -0.20), head=(4, 0, 0), muz=(-2.0, -2.8, 8.2), cp=4, jaw=0,
              pole=(-1.0, -0.2, 0.5), saw=(126, 4.1, 3.4))
    p = blend(t, [(0, HOLD), (0.10, P(body=(-8, -8, -4, 0, 0.18, 0.04), muz=(-3.7, 2.1, 8.8), cp=-22, jaw=0,
                                      pole=(-1.0, -0.5, 0.2), saw=(118, 4.0, 3.2)), "o"),
                  (0.30, lunge, "i"), (0.46, lunge), (0.9, HOLD, "s")])
    stop(p, t, 0.30, 1.3)
    return p


def die(t):
    reach1 = P(body=(-12, -6, -3, 0, 0.3, 0.12), head=(-24, -14, -6), muz=(-3.2, -4.2, 8.6), cp=-20, jaw=50,
               pole=(-1.0, 0.0, 0.5), saw=(140, 4.4, 5.4), hub=420, knock=0.4)
    grab1 = P(body=(-4, -10, -5, 0, 0.1, -0.1), head=(-6, -18, -4), muz=(-4.6, -5.6, 5.0), cp=20, jaw=-4,
              pole=(-1.0, 0.0, 0.6), saw=(110, 4.3, 3.0), hub=900, knock=0.2)
    reach2 = P(body=(-8, 6, 2, 0, 0.2, 0.0), head=(-18, 16, 6), muz=(-1.8, -4.6, 7.6), cp=-10, jaw=46,
               pole=(-1.0, -0.1, 0.5), saw=(135, 4.4, 4.6), hub=1360, knock=0.3)
    grab2 = P(body=(4, 0, -2, 0, 0, -0.35), head=(10, 0, 2), muz=(-3.4, -5.6, 4.0), jaw=0, pole=(-0.8, 0.2, 0.8),
              saw=(116, 4.2, 2.6), hub=1700)
    give = P(body=(12, -2, -4, 0, -0.1, -0.7), head=(34, -8, 6), muz=(-3.6, -5.8, 2.2), jaw=20, pole=(-0.7, 0.3, 1.0),
             saw=(100, 4.0, 1.4), hub=1800)
    down = P(body=(36, -4, -9, -0.1, -0.35, -1.30), head=(34, -12, 14), muz=(-3.0, -6.4, 0.48), cp=16, jaw=34,
             pole=(-0.8, 0.3, 1.0), saw=(96, 3.9, 0.55), hub=1800)
    p = blend(t, [(0, IDLE), (0.55, reach1, "b"), (1.05, grab1, "i"), (1.55, reach2, "b"), (2.05, grab2, "i"),
                  (2.50, give, "s"), (2.70, give), (3.35, down, "i"), (4.5, down)])
    p["hub"] = (track(t, [(0, 0.0), (0.3, -20.0), (2.2, 1760.0, "s"), (2.6, 1800.0, "o")]),)
    k = max(0.0, 1.0 - t / 2.6)
    add(p, "body", 2, 2.5 * k * math.sin(t * 2 * math.pi * 7))
    add(p, "muz", 2, 0.14 * k * math.sin(t * 2 * math.pi * 8))
    p["shake"] = (k,)
    stop(p, t, 0.55, 0.6)
    stop(p, t, 1.55, 0.6)
    stop(p, t, 3.35, 1.4)
    stop(p, t, 3.70, 0.4)
    return p


CLIPS = (("Sleep", 5.0, sleep, True), ("Wake", 3.2, wake, False), ("Idle", 4.0, idle, True),
         ("Pull", 2.0, pull, False), ("Hold", 1.6, hold, True), ("Throw", 0.6, throw, False),
         ("Rest", 2.4, rest, True), ("Hurt", 1.4, hurt, False), ("Sweep", 2.2, sweep, False),
         ("Feint", 0.9, feint, False), ("Die", 4.5, die, False))


class Harvest(F.Clip):
    def pose(self, t):
        c = self.fn(t)
        turns, offs = {}, {}
        bp, by, br, dx, dy, dz = c["body"]
        Rb = turns["body"] = rot(bp, by, br)
        offs["body"] = Vector((dx, dy, dz))
        at_body = H.BODY + offs["body"]
        turns["head"] = rot(*c["head"])
        yaw = rot(0, by, 0)

        def turned(p):  # targets go round with the chest
            return Vector((H.BODY.x, H.BODY.y, 0)) + yaw @ (Vector(p) - Vector((H.BODY.x, H.BODY.y, 0)))

        def two(sh0, el0, end0, target, pole, a, b):
            sh = at_body + Rb @ (sh0 - H.BODY)
            elbow, end = A.two_bone(sh, target, (el0 - sh0).length, (end0 - el0).length, pole)
            n0 = (el0 - sh0).cross(end0 - el0).normalized()
            n1 = (elbow - sh).cross(end - elbow)
            if n1.length < 1e-5:
                n1 = Rb @ n0
            W1 = A.turn_between(el0 - sh0, n0, elbow - sh, n1.normalized())
            W2 = A.turn_between(end0 - el0, n0, end - elbow, n1.normalized())
            turns[a] = Rb.inverted() @ W1
            turns[b] = W1.inverted() @ W2
            return W2
        claw = yaw @ rot(c["cp"][0], 0, 0)
        wrist = turned(c["muz"]) - claw @ (H.MUZ0 - H.WR0)
        W2 = two(H.SH, H.EL0, H.WR0, wrist, yaw @ Vector(c["pole"]), "arm.1", "arm.2")
        turns["wrist"] = W2.inverted() @ claw
        jaw = c["jaw"][0]
        turns["claw.L"], turns["claw.R"] = rot(jaw, 0, 0), rot(-jaw, 0, 0)
        az, r, z = c["saw"]
        q = math.radians(az)
        two(H.SH2, H.EL20, H.END20, turned((r * math.sin(q), -r * math.cos(q), z)), Vector((0, 0, 1)), "arm2.1",
            "arm2.2")
        turns["hub"] = rot(0, 0, c["hub"][0])
        k = c["knock"][0]
        offs["hub"] = Vector((0, 0.22 * k, -0.10 * k))
        s = c["shake"][0]
        for i, name in enumerate(("exhaust.L", "exhaust.R")):
            turns[name] = rot(3.0 * s * math.sin(t * 2 * math.pi * 9 + i * 2), 0,
                              3.0 * s * math.sin(t * 2 * math.pi * 11 + i))
            offs[name] = Vector((0, 0, 0.04 * s * math.sin(t * 2 * math.pi * 12.5 + i * 3)))
        return turns, offs


def clips(shown=None):
    return [Harvest(n, length, fn, loop) for n, length, fn, loop in CLIPS if not shown or n in shown]


# ---- preview --------------------------------------------------------------------------
def figure():
    """A person 1.55 m tall, for scale."""
    b = F.Build.__new__(F.Build)
    b.P, b.bones, b.rng = F.kit.Piece("man"), [], None
    for s in (-1, 1):
        b.cyl((s * 0.12, 0, 0), (s * 0.10, 0, 0.75), 0.085, F.CHALK, n=8)
        b.cyl((s * 0.27, 0, 0.70), (s * 0.22, 0, 1.25), 0.055, F.CHALK, n=8)
    b.cyl((0, 0, 0.72), (0, 0, 1.30), 0.19, F.ORANGE, n=10)
    b.cyl((0, 0, 1.33), (0, 0, 1.55), 0.11, F.CHALK, n=10)
    return b.P.parts


def setup(size):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    sh = scene.display.shading
    sh.light, sh.color_type, sh.show_cavity = "STUDIO", "MATERIAL", True
    scene.display.render_aa = "5"
    for m in bpy.data.materials:
        if m.name in F.kit.MATS:
            m.diffuse_color = (*F.kit.MATS[m.name][0], 1.0)
    scene.render.resolution_x, scene.render.resolution_y = size
    scene.render.film_transparent = True
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    scene.collection.objects.link(cam)
    scene.camera = cam
    cam.data.type = "ORTHO"
    return scene, cam


def shot(scene, cam, d, look, scale, path):
    d = d.normalized()
    cam.data.ortho_scale = scale
    cam.location = Vector(look) + d * 40
    cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)


def preview(rig, mesh, clip_list, out, want_stills):
    for ob in figure():
        ob.location = (4.6, -5.4, 0)
    ground = bpy.data.meshes.new("g")
    ground.from_pydata([(-9, -9, -0.02), (9, -9, -0.02), (9, 9, -0.02), (-9, 9, -0.02)], [], [(0, 1, 2, 3)])
    mat = bpy.data.materials.new("g")
    mat.diffuse_color = (0.20, 0.22, 0.20, 1)
    ground.materials.append(mat)
    scene, cam = setup((400, 360))
    scene.collection.objects.link(bpy.data.objects.new("g", ground))
    for clip in clip_list:
        rig.animation_data.action = None
        for i in range(8):
            t = clip.len * i / (8 if clip.loop else 7)
            turns, offs = clip.pose(t)
            F.set_pose(rig, turns, offs)
            bpy.context.view_layer.update()
            for vn, d in (("side", V(-1, 0, 0.10)), ("quarter", V(-0.55, -0.80, 0.30))):
                shot(scene, cam, d, (0, -1.2, 4.3), 15.0, os.path.join(out, "%s__%s__%d.png" % (clip.name, vn, i)))
    F.set_pose(rig, {}, {})
    if want_stills:
        idle_pose = Harvest("Idle", 4.0, idle, True).pose(0.0)
        F.set_pose(rig, *idle_pose)
        bpy.context.view_layer.update()
        scene.render.resolution_x, scene.render.resolution_y = 1100, 950
        for vn, d in (("front34", V(-0.55, -0.80, 0.30)), ("front34L", V(0.6, -0.75, 0.25)), ("back34", V(0.7, 0.7, 0.45)),
                      ("front", V(0, -1, 0.05))):
            shot(scene, cam, d, (0, -0.8, 4.2), 13.0, os.path.join(out, "still_%s.png" % vn))
        F.set_pose(rig, {}, {})
