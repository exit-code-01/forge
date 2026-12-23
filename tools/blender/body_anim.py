"""The motion of the third-person body: a pose solver with IK, and every clip.

A frame is a handful of controls (where the pelvis is, how the torso turns, where each foot
stands, where each hand reaches); the solver turns them into bone moves. Loops are functions of
phase, so they close exactly; one-shots are key poses joined by eased curves. Authoring it this
way, rather than copying another rig's motion, keeps planted feet exactly still and hands on a
straight line to what they hit. Coordinates: Z up, facing -Y, left is +X, metres, degrees.
Torso angles are (lean forward, turn left, tip left). No bpy here: only mathutils.
"""
import math

from mathutils import Matrix, Vector

FPS = 30
V = lambda *a: Vector(a)


def rot(p=0.0, y=0.0, r=0.0):
    return (Matrix.Rotation(math.radians(y), 3, "Z") @ Matrix.Rotation(math.radians(p), 3, "X")
            @ Matrix.Rotation(math.radians(r), 3, "Y"))


def smooth(u):
    u = min(1.0, max(0.0, u))
    return u * u * (3 - 2 * u)


# ---- controls ---------------------------------------------------------------
# footL/R: (x, y, lift, pitch, yaw, knee_out); pitch + is heel up (rolls on the ball), - is toe up (on the heel)
# handL/R: where the palm goes; poleL/R: which way the elbow points; wrist: bend at the wrist
KEYS = ("root", "pel", "pelr", "spine", "chest", "head", "shL", "shR", "footL", "footR",
        "handL", "handR", "poleL", "poleR", "wristL", "wristR")

# Chest space ("c"): the hand rides with the torso, as given in the rest pose. Root space ("r"): fixed to the ground.
IDLE = dict(
    root=(0, 0, 0), pel=(0, 0, -0.018), pelr=(0, 0, 0), spine=(1, 0, 0), chest=(2, 0, 0), head=(0, 0, 0),
    shL=(0, 0, 0), shR=(0, 0, 0),
    footL=(0.135, 0.0, 0, 0, 7, 4), footR=(-0.135, 0.01, 0, 0, -9, 4),
    handL=("c", 0.362, -0.075, 0.54), handR=("c", -0.368, -0.070, 0.53),
    poleL=(0.35, 1, 0.1), poleR=(-0.35, 1, 0.1), wristL=(0, 0, 0), wristR=(0, 0, 0))

FIGHT = dict(
    IDLE, pel=(0.0, 0.01, -0.075), pelr=(2, -14, 0), spine=(4, -5, 0), chest=(5, -8, 0), head=(-4, 22, 0),
    footL=(0.165, -0.165, 0, 0, -4, 8), footR=(-0.165, 0.150, 0, 8, -34, 12),
    handL=("r", 0.17, -0.38, 1.03), handR=("r", -0.31, -0.29, 0.96),
    poleL=(0.7, 0.35, -0.65), poleR=(-0.55, 0.8, -0.35), wristL=(0, 0, 0), wristR=(0, 0, 0))


def pose(base, **over):
    p = dict(base)
    p.update(over)
    return p


def shifted(p, dx=0.0, dy=0.0):
    """The same pose, stood somewhere else (for the end of a move that travels)."""
    q = dict(p)
    q["root"] = (p["root"][0] + dx, p["root"][1] + dy, p["root"][2])
    for f in ("footL", "footR"):
        a = p[f]
        q[f] = (a[0] + dx, a[1] + dy) + tuple(a[2:])
    return q


# ---- skeleton ---------------------------------------------------------------
class Body:
    """Rest joints of one variant, and what its feet stand on (from the ankle's ground point)."""

    def __init__(self, joints, parent, heel, ball, stand):
        self.J = {k: Vector(v) for k, v in joints.items()}
        self.parent = parent
        self.heel, self.ball = heel, ball  # y of the sole's two pivots, relative to the ankle
        self.stand = stand                 # pelvis height change of this variant's legs
        self.drop = 0.0                    # how much lower than the others its upper body rests
        self.order = list(joints)
        done = []

        def add(n):
            if n in done:
                return
            if n in parent:
                add(parent[n])
            done.append(n)
        for n in joints:
            add(n)
        self.order = done

    def foot_frame(self, side, f):
        """Ankle position and foot turn from a foot control."""
        x, y, lift, pitch, yaw = f[0], f[1], f[2], f[3], f[4]
        J = self.J
        ankle0 = J["foot." + side]
        turn = rot(0, yaw, 0)
        ref = Vector((x, y, 0.0))  # the spot on the ground the foot is given by
        pivot_y = self.ball if pitch > 0 else self.heel
        piv = ref + turn @ Vector((0, pivot_y, 0))
        R = turn @ rot(pitch, 0, 0)
        ankle = piv + R @ Vector((0, ankle0.y - pivot_y, ankle0.z))
        ankle.z += lift
        return ankle, R, turn, piv


def two_bone(root, target, l1, l2, pole):
    """Where the middle joint and the end go; the end is pulled in if out of reach."""
    d = target - root
    dist = d.length
    far = (l1 + l2) * 0.9995
    near = abs(l1 - l2) + 0.02
    dist = min(far, max(near, dist))
    u = d.normalized()
    a = (l1 * l1 - l2 * l2 + dist * dist) / (2 * dist)
    h = math.sqrt(max(0.0, l1 * l1 - a * a))
    p = pole - u * pole.dot(u)
    if p.length < 1e-4:
        p = Vector((0, 0, 1)) - u * u.z
    p.normalize()
    return root + u * a + p * h, root + u * dist


def limb_frame(d, side):
    """A bone's frame from where it points and a second direction square to the joint's bend."""
    d = d.normalized()
    p = side - d * side.dot(d)
    if p.length < 1e-5:
        p = Vector((1, 0, 0)) - d * d.x
    p.normalize()
    n = d.cross(p)
    return Matrix((d, p, n)).transposed()


def turn_between(d0, n0, d1, n1):
    return limb_frame(d1, n1) @ limb_frame(d0, n0).transposed()


def bend_normal(root, end, pole):
    """Square to the plane the two segments bend in: unlike the pole itself, never along either of them."""
    u = (end - root).normalized()
    p = pole - u * pole.dot(u)
    if p.length < 1e-4:
        p = Vector((0, 0, 1)) - u * u.z
    return u.cross(p.normalized()).normalized()


def move(head_now, R, head_rest):
    return Matrix.Translation(head_now) @ R.to_4x4() @ Matrix.Translation(-head_rest)


def torso(body, c, fix=None):
    """Moves of root, hips, spine, chest, head and shoulders."""
    J = body.J
    M, R = {}, {}
    R["root"] = Matrix.Identity(3)
    M["root"] = Matrix.Translation(Vector(c["root"]))
    R["hips"] = rot(*c["pelr"])
    hips = J["hips"] + Vector(c["root"]) + Vector(c["pel"]) + Vector((0, 0, body.stand)) + (fix or Vector())
    M["hips"] = move(hips, R["hips"], J["hips"])
    for name, key in (("spine", "spine"), ("chest", "chest"), ("head", "head"), ("shoulder.L", "shL"), ("shoulder.R", "shR")):
        par = body.parent[name]
        R[name] = R[par] @ rot(*c[key])
        M[name] = move(M[par] @ J[name], R[name], J[name])
    return M, R


def resolve_hand(body, c, side, M):
    h = c["hand" + side]
    if h[0] == "c":
        return M["chest"] @ (Vector(h[1:]) - Vector((0, 0, body.drop)))
    return Vector(h[1:]) + Vector(c["root"])


def pelvis_fix(body, c):
    """How the pelvis must shift for the planted feet to be within reach (mostly it sinks)."""
    J = body.J
    fix = Vector()
    for _ in range(6):
        for side in "LR":
            f = c["foot" + side]
            if f[2] > 0.012:
                continue
            ankle = body.foot_frame(side, f)[0]
            reach = ((J["shin." + side] - J["thigh." + side]).length + (J["foot." + side] - J["shin." + side]).length) * 0.99
            M, _ = torso(body, c, fix)
            hip = M["hips"] @ J["thigh." + side]
            flat = math.hypot(hip.x - ankle.x, hip.y - ankle.y)
            tight = reach * 0.42  # a leg cannot fold further than this either
            if (hip - ankle).length < tight:
                fix.z += math.sqrt(max(0.0, tight * tight - flat * flat)) - (hip.z - ankle.z)
                continue
            if (hip - ankle).length <= reach:
                continue
            # first sink; what sinking cannot give, lean over to the foot
            if flat < reach * 0.9:
                fix.z -= hip.z - (ankle.z + math.sqrt(reach * reach - flat * flat))
            else:
                d = ankle - hip
                fix += d.normalized() * (d.length - reach)
    return fix


def solve(body, c, fix):
    """All bone moves (rest -> posed, armature space) for one frame."""
    J = body.J
    M, R = torso(body, c, fix)
    info = {}
    for side, s in (("L", 1), ("R", -1)):
        # leg
        th, sh, ft, toe = ("thigh." + side, "shin." + side, "foot." + side, "toe." + side)
        f = c["foot" + side]
        ankle, Rf, turn, piv = body.foot_frame(side, f)
        hip = M["hips"] @ J[th]
        l1, l2 = (J[sh] - J[th]).length, (J[ft] - J[sh]).length
        knee_out = math.radians(f[5]) * s
        pole = turn @ Vector((math.sin(knee_out), -math.cos(knee_out), 0.05))
        # a leg stretched out ahead bends its knee upward (else "forward" runs along the leg)
        reach_dir = (ankle - hip).normalized()
        pole.z += 1.4 * smooth((reach_dir.dot(pole.normalized()) - 0.25) / 0.5)
        knee, end = two_bone(hip, ankle, l1, l2, pole)
        info["short" + side] = (ankle - end).length
        # rest pole of the leg: the side the knee already stands out to (forward)
        n0 = Vector((-1, 0, 0))  # down crossed with "knee forward"
        n1 = bend_normal(hip, end, pole)
        R[th] = turn_between(J[sh] - J[th], n0, knee - hip, n1)
        R[sh] = turn_between(J[ft] - J[sh], n0, end - knee, n1)
        R[ft] = Rf
        air = smooth(f[2] / 0.1)  # flat on the ground while the heel lifts, follows the foot in the air
        R[toe] = turn @ rot(min(0.0, f[3]) * (1 - air) + f[3] * 0.6 * air, 0, 0)
        M[th] = move(hip, R[th], J[th])
        M[sh] = move(knee, R[sh], J[sh])
        M[ft] = move(end, R[ft], J[ft])
        M[toe] = move(M[ft] @ J[toe], R[toe], J[toe])
        info["ankle" + side] = end
        info["pivot" + side] = piv
        # arm: the forearm, wrist and hand are solved as one length to the palm, then the wrist bends
        up, fo, ha, gr = ("upper_arm." + side, "forearm." + side, "hand." + side, "grip." + side)
        shoulder = M["shoulder." + side] @ J[up]
        target = resolve_hand(body, c, side, M)
        a1 = (J[fo] - J[up]).length
        a2 = (J[gr] - J[fo]).length
        wrist = rot(*c["wrist" + side])
        # a bent wrist shortens and turns the last stretch: solve for the effective lever
        lever = (J[ha] - J[fo]) + wrist @ (J[gr] - J[ha])
        a2e = lever.length
        pl = Vector(c["pole" + side]).normalized()
        pl = R["chest"] @ pl if c["hand" + side][0] == "c" else pl
        reach_in = target - shoulder
        if reach_in.length < 0.27:  # (a folded-up arm has no steady elbow)
            target = shoulder + (reach_in if reach_in.length > 0.02 else Vector((0, -1, 0))).normalized() * 0.27
        pl = pl + R["chest"] @ Vector((s * 0.3, 0, 0))
        elbow, tip = two_bone(shoulder, target, a1, a2e, pl)
        info["miss" + side] = (tip - target).length
        n0 = Vector((1, 0, 0))  # down crossed with "elbow back"
        n1 = bend_normal(shoulder, tip, pl)
        R[up] = turn_between(J[fo] - J[up], n0, elbow - shoulder, n1)
        Rl = turn_between(lever, n0, tip - elbow, n1)
        R[fo] = Rl
        R[ha] = Rl @ wrist
        R[gr] = R[ha]
        M[up] = move(shoulder, R[up], J[up])
        M[fo] = move(elbow, R[fo], J[fo])
        M[ha] = move(M[fo] @ J[ha], R[ha], J[ha])
        M[gr] = move(M[ha] @ J[gr], R[gr], J[gr])
        info["grip" + side] = M[gr] @ J[gr]
    R["antenna"] = R["head"]
    M["antenna"] = move(M["head"] @ J["antenna"], R["antenna"], J["antenna"])
    return M, R, info


def antenna_overlap(body, frames, loop):
    """The whip lags behind the head: a damped spring drags its tip."""
    J = body.J
    tip0 = J["antenna"] + Vector((0, 0, 0.19))
    w, z, dt = 2 * math.pi * 4.2, 0.22, 1.0 / (FPS * 6)
    pos = vel = None
    out = [None] * len(frames)
    n = len(frames) - 1 if loop else len(frames)
    seq = list(range(n)) * (4 if loop else 1)
    prev_goal = None
    for i in seq:
        M, R = frames[i]
        goal = M["head"] @ tip0
        base = M["head"] @ J["antenna"]
        if pos is None or (i == 0 and not loop):
            pos, vel, prev_goal = goal.copy(), Vector(), goal.copy()
        for k in range(6):
            g = prev_goal.lerp(goal, (k + 1) / 6)
            vel += ((g - pos) * w * w - vel * 2 * z * w) * dt
            # in a loop that travels in place the air stands still with the body
            pos += vel * dt
        prev_goal = goal
        d1 = pos - base
        d0 = goal - base
        axis = d0.cross(d1)
        ang = d0.angle(d1, 0.0)
        ang = min(math.radians(26), ang * 1.3)
        q = Matrix.Rotation(ang, 3, axis.normalized()) if axis.length > 1e-7 else Matrix.Identity(3)
        out[i] = q
    if loop:
        out[-1] = out[0]
    for i, (M, R) in enumerate(frames):
        R["antenna"] = out[i] @ R["head"]
        M["antenna"] = move(M["head"] @ J["antenna"], R["antenna"], J["antenna"])


# ---- key curves -------------------------------------------------------------
def flat_values(p):
    v = []
    for k in KEYS:
        a = p[k]
        v.extend(a[1:] if k.startswith("hand") else a)
    return v


def unflat(v):
    p, i = {}, 0
    for k in KEYS:
        n = 6 if k.startswith("foot") else 3
        a = tuple(v[i:i + n])
        i += n
        p[k] = ("r",) + a if k.startswith("hand") else a
    return p


def monotone_slopes(ts, ys):
    n = len(ts)
    d = [(ys[i + 1] - ys[i]) / (ts[i + 1] - ts[i]) for i in range(n - 1)]
    m = [0.0] * n  # ends are at rest
    for i in range(1, n - 1):
        if d[i - 1] * d[i] > 0:
            h0, h1 = ts[i] - ts[i - 1], ts[i + 1] - ts[i]
            w1, w2 = 2 * h1 + h0, h1 + 2 * h0
            m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
    return m


class Curve:
    """Key poses [(time, pose, ease)]; ease shapes the stretch that ENDS at that key:
    "" a smooth curve through the keys, "in" speeds up into it (a blow), "out" brakes into it."""

    def __init__(self, body, keys):
        self.ts = [k[0] for k in keys]
        self.ease = [k[2] if len(k) > 2 else "" for k in keys]
        rows = []
        for k in keys:
            p = dict(k[1])
            M, _ = torso(body, p)
            for side in "LR":  # hands given on the torso become ground-fixed at their key
                h = resolve_hand(body, p, side, M) - Vector(p["root"])
                pl = Vector(p["pole" + side])
                if p["hand" + side][0] == "c":
                    _, R = torso(body, p)
                    pl = R["chest"] @ pl
                p["hand" + side] = ("r", h.x, h.y, h.z)
                p["pole" + side] = tuple(pl)
            rows.append(flat_values(p))
        self.cols = list(zip(*rows))
        self.m = [monotone_slopes(self.ts, c) for c in self.cols]

    def __call__(self, t):
        ts = self.ts
        t = min(ts[-1], max(ts[0], t))
        i = 0
        while i < len(ts) - 2 and t > ts[i + 1]:
            i += 1
        h = ts[i + 1] - ts[i]
        u = (t - ts[i]) / h
        e = self.ease[i + 1]
        out = []
        for c, m in zip(self.cols, self.m):
            a, b = c[i], c[i + 1]
            if e == "in":
                v = a + (b - a) * (0.4 * smooth(u) + 0.6 * u ** 1.8)
            elif e == "out":
                v = a + (b - a) * (1 - (1 - u) ** 2.4)
            else:
                u2, u3 = u * u, u * u * u
                v = ((2 * u3 - 3 * u2 + 1) * a + (u3 - 2 * u2 + u) * h * m[i]
                     + (-2 * u3 + 3 * u2) * b + (u3 - u2) * h * m[i + 1])
            out.append(v)
        return unflat(out)


def step(sample, side, t, t0, t1, a, b, lift, pitchm=18.0, pivot=None):
    """Overrides one foot: planted at a until t0, through the air to b by t1, then planted."""
    f = list(sample["foot" + side])
    if t <= t0:
        u = 0.0
    elif t >= t1:
        u = 1.0
    else:
        u = (t - t0) / (t1 - t0)
    s = smooth(u)
    f[0] = a[0] + (b[0] - a[0]) * s
    f[1] = a[1] + (b[1] - a[1]) * s
    if lift == 0 and pivot is not None:
        yaw = a[4] + (b[4] - a[4]) * s
        ref = ball_of(pivot, (a[0], a[1], 0, 0, a[4])) - rot(0, yaw, 0) @ Vector((0, pivot.ball, 0))
        f[0], f[1] = ref.x, ref.y
    bump = math.sin(math.pi * u) ** 1.3 if 0 < u < 1 else 0.0
    f[2] = lift * bump
    f[3] = (a[3] if len(a) > 3 else 0) * (1 - s) + (b[3] if len(b) > 3 else 0) * s + pitchm * bump
    f[4] = (a[4] if len(a) > 4 else a[2]) * (1 - s) + (b[4] if len(b) > 4 else b[2]) * s
    sample["foot" + side] = tuple(f)


def ball_of(body, f):
    return Vector((f[0], f[1], 0)) + rot(0, f[4], 0) @ Vector((0, body.ball, 0))


def chain_steps(body, steps):
    """Feet as (x, y, yaw, pitch, yaw). A step of no height is a pivot on the ball of the foot; the step
    that follows starts from where the one before really ended."""
    last, out = {}, []
    for s in sorted(steps, key=lambda s: (s[0], s[1])):
        side, t0, t1, a, b, lift = s[:6]
        a = last.get(side, a)
        if lift == 0:
            ball = ball_of(body, (a[0], a[1], 0, 0, a[4]))
            ref = ball - rot(0, b[4], 0) @ Vector((0, body.ball, 0))
            b = (ref.x, ref.y, b[2], b[3], b[4])
        last[side] = b
        out.append((side, t0, t1, a, b, lift) + tuple(s[6:]))
    return out


def foot_at(p, side):
    """(x, y, yaw, pitch, yaw) of a pose's foot, as step() reads it."""
    f = p["foot" + side]
    return (f[0], f[1], f[4], f[3], f[4])


class Clip:
    def __init__(self, name, length, fn, loop=False, planted=None, vel=(0, 0), meta=None, delay=None):
        self.name, self.fn, self.loop, self.vel = name, fn, loop, vel
        self.frames = max(2, round(length * FPS))
        self.len = self.frames / FPS
        self.planted = planted  # phase -> (left down, right down); None: whenever not lifted
        self.meta = meta or {}


def keyed(body, name, keys, steps=(), lag=True, meta=None, loop=False):
    """A one-shot from key poses. steps: (side, t0, t1, from, to, lift[, pitch in the air])."""
    curve = Curve(body, keys)
    length = keys[-1][0]
    steps = chain_steps(body, steps)

    def fn(t):
        p = curve(t)
        if lag:  # head follows the body a frame or two late
            late = curve(t - 0.055)  # nod and tilt trail; the eyes stay on the target
            p["head"] = (late["head"][0], p["head"][1], late["head"][2])
        for side in "LR":
            mine = [s for s in steps if s[0] == side]
            if not mine:
                continue
            cur = mine[0]
            for s in mine:
                if t >= s[1]:
                    cur = s
            step(p, side, t, cur[1], cur[2], cur[3], cur[4], cur[5], pitchm=cur[6] if len(cur) > 6 else 14.0, pivot=body)
        return p
    return Clip(name, length, fn, loop=loop, meta=meta)


# ---- locomotion -------------------------------------------------------------
def hermite(a, b, ma, mb, u):
    u2, u3 = u * u, u * u * u
    return (2 * u3 - 3 * u2 + 1) * a + (u3 - 2 * u2 + u) * ma + (-2 * u3 + 3 * u2) * b + (u3 - u2) * mb


def gait(name, T, speed, duty, direction, *, height, lean, bob, run, lift, width=0.135, hipyaw=0.0, stagger=0.0,
         swing_arm=0.12, arm_y=-0.07, arm_z=0.56, heel=-14.0, toe=34.0, kick=0.0, sway=0.015, twist=7.0, centre=0.0):
    """direction: where the body travels. A planted foot goes the other way at exactly `speed`."""
    ux, uy = direction
    fwd = -uy  # +1 running forward, -1 backward
    frames = round(T * FPS)
    T = frames / FPS
    D = speed * T * duty  # ground covered while one foot is down

    def foot(phase, s):
        bx = width * s + centre * ux
        by = -stagger * s + centre * uy
        if phase < duty:
            u = phase / duty
            along = D * (0.5 - u)
            z = 0.0
            if fwd >= 0:
                pitch = heel * fwd * max(0.0, 1 - u / 0.2) + toe * smooth((u - 0.55) / 0.45)
            else:
                pitch = 14 * max(0.0, 1 - u / 0.25) * -fwd - 6 * smooth((u - 0.7) / 0.3)
        else:
            u = (phase - duty) / (1 - duty)
            m = -speed * (1 - duty) * T * (0.22 if run else 0.45)
            along = hermite(-D / 2, D / 2, m, m, u)
            z = lift * math.sin(math.pi * u ** (0.8 if run else 1.0)) ** 1.2
            p0 = toe if fwd >= 0 else -6.0
            p1 = heel * fwd if fwd >= 0 else 14.0
            pitch = p0 + (p1 - p0) * smooth(u) + kick * math.sin(math.pi * min(1, u / 0.7)) ** 2
        return (bx + ux * along, by + uy * along, z, pitch, hipyaw * 0.8 + 5 * s, 5.0)

    def fn(t):
        ph = (t / T) % 1.0
        c = math.cos(2 * math.pi * ph)
        sn = math.sin(2 * math.pi * ph)
        mid = math.cos(4 * math.pi * (ph - duty / 2))  # +1 with a foot right under the body
        p = dict(IDLE)
        p["pel"] = (sway * math.sin(2 * math.pi * (ph - duty / 2 + 0.25)), -lean * 0.0015 * fwd,
                    height + (-bob if run else bob) * mid)
        p["pelr"] = (lean * 0.45 * fwd, hipyaw - twist * c * fwd, -2.0 * sn)
        p["spine"] = (lean * 0.30 * fwd, -hipyaw * 0.45 + twist * 0.7 * c * fwd, sn)
        p["chest"] = (lean * 0.25 * fwd + (1.6 if run else 0.8) * -mid, -hipyaw * 0.55 + twist * 0.9 * c * fwd, sn)
        lag = math.cos(4 * math.pi * (ph - duty / 2 - 0.07))
        p["head"] = (-lean * 0.75 * fwd + (2.2 if run else 1.0) * lag, -twist * 0.6 * math.cos(2 * math.pi * (ph - 0.05)) * fwd, 0)
        p["footL"] = foot(ph, 1)
        p["footR"] = foot((ph + 0.5) % 1.0, -1)
        a = math.cos(2 * math.pi * (ph - 0.03))
        for side, s in (("L", 1), ("R", -1)):
            fore = a * s  # + : this hand forward (right hand with the left foot)
            y = arm_y - swing_arm * fore * (fwd if fwd else 0.4) * (1.0 if fore > 0 else 0.75)
            z = arm_z + swing_arm * 0.55 * max(0.0, fore) + swing_arm * 0.12 * max(0.0, -fore)
            p["hand" + side] = ("c", s * (0.375 - 0.03 * max(0.0, fore) * (1 if run else 0)), y, z)
            p["pole" + side] = (s * 0.35, 1, 0.15)
        p["shL"] = (0, -twist * 0.35 * c, 0)
        p["shR"] = (0, -twist * 0.35 * c, 0)
        return p

    return Clip(name, T, fn, loop=True, planted=lambda ph: (ph < duty - 1e-6 or ph > 1 - 1e-6, (ph + 0.5) % 1.0 < duty - 1e-6),
                vel=(ux * speed, uy * speed), meta={"speed": speed})


def locomotion():
    f, b, l, r = (0, -1), (0, 1), (1, 0), (-1, 0)
    walk = dict(height=-0.062, lean=5.0, bob=0.012, run=False, lift=0.075, swing_arm=0.13, arm_z=0.55, heel=-16, toe=28)
    run = dict(height=-0.090, lean=14.0, bob=0.024, run=True, lift=0.15, swing_arm=0.17, arm_y=-0.16, arm_z=0.68,
               kick=34, toe=40, centre=0.02)
    side = dict(run, lean=3.0, kick=8, toe=24, lift=0.12, width=0.15, swing_arm=0.11)
    return [
        gait("Walk", 0.667, 1.6, 0.58, f, **walk),
        gait("WalkBack", 0.667, 1.6, 0.58, b, **dict(walk, lean=3.0, lift=0.065, height=-0.07)),
        gait("Run", 0.533, 4.5, 0.27, f, **run),
        gait("RunBack", 0.533, 4.5, 0.25, b, **dict(run, lean=8.0, kick=0, lift=0.12, centre=0.0, swing_arm=0.12)),
        gait("StrafeL", 0.533, 4.5, 0.21, l, hipyaw=42, stagger=0.08, **side),
        gait("StrafeR", 0.533, 4.5, 0.21, r, hipyaw=-42, stagger=-0.08, **side),
        gait("Sprint", 0.467, 7.0, 0.20, f, **dict(run, lean=30.0, height=-0.105, bob=0.028, lift=0.21, kick=48, swing_arm=0.27,
                                                   arm_y=-0.20, arm_z=0.72, centre=0.05, twist=10)),
    ]


# ---- standing loops ---------------------------------------------------------
def breathing(name, length, base, fn_extra=None, meta=None):
    frames = round(length * FPS)
    T = frames / FPS

    def fn(t):
        w = 2 * math.pi * t / T
        p = dict(base)
        x, y, z = base["pel"]
        p["pel"] = (x, y, z - 0.006 * (1 - math.cos(w)) / 2)
        c = base["chest"]
        p["chest"] = (c[0] + 1.6 * math.sin(w), c[1], c[2])
        h = base["head"]
        p["head"] = (h[0] - 1.6 * math.sin(w - 0.5), h[1], h[2])
        for side in "LR":
            hand = base["hand" + side]
            d = 0.007 * math.sin(w - 0.9)
            p["hand" + side] = (hand[0], hand[1], hand[2], hand[3] + d)
        if fn_extra:
            fn_extra(p, t / T)
        return p
    return Clip(name, T, fn, loop=True, meta=meta)


def standing():
    def idle(p, u):
        w = 2 * math.pi * u
        p["pel"] = (0.012 * math.sin(w), p["pel"][1], p["pel"][2])
        p["pelr"] = (0, 0, 1.2 * math.sin(w))
        p["spine"] = (1, 0, -1.0 * math.sin(w))
        p["head"] = (p["head"][0], 9 * math.sin(w) * smooth(abs(math.sin(w)) * 1.6), 0)

    def fight(p, u):
        w = 2 * math.pi * u
        x, y, z = p["pel"]
        p["pel"] = (x + 0.008 * math.sin(w), y, z - 0.012 * (1 - math.cos(2 * w)) / 2)
        for side, ph in (("L", 0.0), ("R", 1.6)):
            h = p["hand" + side]
            p["hand" + side] = (h[0], h[1] + 0.008 * math.sin(w * 2 + ph), h[2], h[3] + 0.012 * math.sin(w * 2 + ph - 0.8))

    guard = pose(FIGHT, pel=(0, 0.02, -0.095), pelr=(2, -10, 0), spine=(6, -3, 0), chest=(7, -3, 0), head=(3, 13, 0),
                 handR=("r", -0.085, -0.40, 1.245), poleR=(-0.75, 0.05, -0.65), wristR=(-24, 0, 0),
                 handL=("r", 0.14, -0.30, 1.02), poleL=(0.75, 0.2, -0.6))
    charge = pose(FIGHT, pel=(-0.01, 0.03, -0.11), pelr=(3, -26, 0), spine=(5, -9, 0), chest=(5, -10, 0), head=(-4, 40, 0),
                  handR=("r", -0.40, 0.13, 0.76), poleR=(0.1, 1, -0.55), handL=("r", 0.06, -0.50, 1.00),
                  poleL=(0.6, 0.1, -0.8), wristL=(-30, 0, 0))

    def tremble(p, u):  # the glove holds back what it has gathered
        w = 2 * math.pi * u
        h = p["handR"]
        p["handR"] = (h[0], h[1] + 0.006 * math.sin(9 * w), h[2], h[3] + 0.005 * math.sin(7 * w))
        p["chest"] = (p["chest"][0], p["chest"][1] + 0.7 * math.sin(8 * w), 0)

    carry = pose(IDLE, pel=(0, 0.02, -0.03), chest=(-2, -4, 0), head=(4, 0, 0),
                 handR=("c", -0.24, -0.50, 0.93), poleR=(-0.6, 0.5, -0.7), wristR=(-30, 0, 0),
                 handL=("c", 0.39, -0.08, 0.57))
    repair = pose(IDLE, pel=(0, 0.06, -0.22), pelr=(12, 0, 0), spine=(12, 0, 0), chest=(14, 0, 0), head=(2, 0, 0),
                  footL=(0.16, -0.14, 0, 0, 10, 14), footR=(-0.17, 0.12, 0, 14, -20, 16),
                  handL=("r", 0.14, -0.50, 0.72), handR=("r", -0.13, -0.53, 0.70),
                  poleL=(0.8, 0.3, -0.5), poleR=(-0.8, 0.3, -0.5))

    def work(p, u):
        w = 2 * math.pi * u
        h = p["handR"]
        tap = max(0.0, math.sin(3 * w)) ** 2
        p["handR"] = (h[0], h[1] + 0.03 * math.sin(w), h[2] + 0.02 * math.sin(2 * w), h[3] - 0.06 * tap)
        p["wristR"] = (14 * tap, 0, 0)
        h = p["handL"]
        p["handL"] = (h[0], h[1] + 0.015 * math.sin(2 * w), h[2], h[3] + 0.012 * math.sin(w))
        p["head"] = (2, 7 * math.sin(w), 0)

    fall = pose(IDLE, pel=(0, 0, 0.0), pelr=(5, 0, 0), chest=(4, 0, 0), head=(8, 0, 0),
                footL=(0.15, -0.07, 0.11, 22, 7, 8), footR=(-0.15, 0.09, 0.07, 36, -9, 8),
                handL=("c", 0.57, -0.20, 0.90), handR=("c", -0.57, -0.16, 0.86),
                poleL=(0.2, 1, 0.3), poleR=(-0.2, 1, 0.3))

    def falling(p, u):
        w = 2 * math.pi * u
        for side, ph in (("L", 0.0), ("R", 2.2)):
            f = p["foot" + side]
            p["foot" + side] = (f[0], f[1] + 0.02 * math.sin(w + ph), f[2] + 0.018 * math.sin(w + ph + 1)) + f[3:]
            h = p["hand" + side]
            p["hand" + side] = (h[0], h[1], h[2] + 0.02 * math.sin(2 * w + ph), h[3] + 0.028 * math.sin(2 * w + ph))

    hang = pose(IDLE, pel=(0, 0, 0.0), pelr=(-3, 6, 3), spine=(-2, 3, 3), chest=(-3, 6, 4), head=(-10, -5, -6),
                shR=(0, 0, 16), footL=(0.11, 0.02, 0.05, 30, 4, 4), footR=(-0.10, 0.07, 0.03, 42, -6, 4),
                handR=("r", -0.27, -0.05, 1.82), poleR=(-1, 0.3, -0.2),
                handL=("c", 0.38, 0.01, 0.55), poleL=(0.35, 1, 0.1))

    def swing(p, u):
        w = 2 * math.pi * u
        x, y, z = p["pel"]
        p["pel"] = (x + 0.02 * math.sin(w), y + 0.015 * math.sin(w + 1.3), z)
        for side, ph in (("L", 0.0), ("R", 0.9)):
            f = p["foot" + side]
            p["foot" + side] = (f[0] + 0.035 * math.sin(w - 0.6 + ph), f[1] + 0.03 * math.sin(w + 0.7 + ph), f[2]) + f[3:]
        h = p["handL"]
        p["handL"] = (h[0], h[1] + 0.02 * math.sin(w - 1), h[2] + 0.025 * math.sin(w), h[3])

    return [
        breathing("Idle", 3.0, IDLE, idle),
        breathing("IdleFight", 2.0, FIGHT, fight),
        breathing("Guard", 1.6, guard, meta={}),
        breathing("PulseCharge", 0.8, charge, tremble),
        breathing("Carry", 2.0, carry),
        breathing("Repair", 1.6, repair, work),
        breathing("Fall", 0.8, fall, falling),
        breathing("Hang", 2.4, hang, swing),
    ], {"guard": guard, "charge": charge, "carry": carry, "fall": fall, "hang": hang}
