"""The forest at the end of the cable line. Our own work, CC0.

    python tools/gen_forest_far.py   -> assets/models/end_wood_a.glb, end_wood_b.glb   48 m tiles of firs, for near the line
                                        end_wood_c.glb, end_wood_d.glb   96 m tiles of lesser ones, further out
                                        end_forest_far.glb               ground, and ridge behind ridge of tree tops

Tiles are planted by assets/scripts/ending.lua (turned by quarters, tilted with the ground); nothing here
is meant to be walked in: it is seen from 20 m above, at night, through fog. Writer from tools/gen_far.py.
"""
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))


def writer():  # gen_far.py builds its own models when it is loaded: take the functions, not the run
    src = open(os.path.join(HERE, "gen_far.py"), encoding="utf8").read()
    src = src[:src.index('\nring("srf_far_near"')]
    ns = {"__file__": os.path.join(HERE, "gen_far.py"), "__name__": "gen_far"}
    exec(compile(src, "gen_far.py", "exec"), ns)
    return ns


F = writer()


def fir(rng, x, z, h, tiers, spikes):
    """Skirts of star-shaped cones, each hanging over the next: (points, normals, indices)."""
    P, N, I = [], [], []
    lean = rng.normal(0, 0.018, 2)
    base = h * rng.uniform(0.02, 0.10)
    wide = h * rng.uniform(0.19, 0.27)
    turn = rng.uniform(0, 6.28)
    for t in range(tiers):
        k = t / tiers
        y0 = base + (h - base) * k ** 0.92                       # hem
        y1 = min(base + (h - base) * (k + 1.75 / tiers) ** 0.95, h)   # tip
        if t == tiers - 1:
            y1 = h
        r = wide * (1 - k) ** 0.85 + 0.05 * h / 10
        top = len(P)
        P.append((x + lean[0] * y1, y1, z + lean[1] * y1))
        N.append((0, 1, 0))
        a = turn + t * 0.7 + np.arange(2 * spikes) * np.pi / spikes
        rr = r * np.where(np.arange(2 * spikes) % 2 == 0, rng.uniform(0.85, 1.12, 2 * spikes), rng.uniform(0.50, 0.62, 2 * spikes))
        yy = y0 + np.where(np.arange(2 * spikes) % 2 == 0, -0.10, 0.16) * r
        for q in range(2 * spikes):
            c, s = np.cos(a[q]), np.sin(a[q])
            P.append((x + lean[0] * y0 + rr[q] * c, yy[q], z + lean[1] * y0 + rr[q] * s))
            N.append((c * 0.55, 0.83, s * 0.55))
        for q in range(2 * spikes):
            I += [top, top + 1 + (q + 1) % (2 * spikes), top + 1 + q]
    return P, N, I


def tile(name, seed, size, count, tiers, spikes, h0, h1):
    rng = np.random.default_rng(seed)
    pts = []
    want = 0.62 * size / np.sqrt(count)
    tries = 0
    while len(pts) < count and tries < 60000:                      # no two in one spot, across the seam too
        tries += 1
        p = rng.uniform(-size / 2, size / 2, 2)
        d = np.array([np.abs(p - q) for q in pts]) if pts else None
        if d is not None and (np.hypot(*np.minimum(d, size - d).T) < want * (0.7 if tries > 20000 else 1)).any():
            continue
        pts.append(p)
    items = []
    for x, z in pts:
        h = rng.uniform(h0, h1) * (0.55 if rng.random() < 0.16 else 1.0)
        items.append(fir(rng, x, z, h, tiers if h > 0.6 * h1 else max(tiers - 1, 2), spikes))
    P, N, I = [], [], []
    for p, n, i in items:
        I += [k + len(P) for k in i]
        P += p
        N += n
    F["write"](name, [("end_needles", P, N, I)])


def ground(x, z):  # the same rolling ground as in ending.lua (GROUND)
    return 5.5 * np.sin(x * 0.0131 + 1.0) * np.cos(z * 0.0113) + 3.4 * np.sin(x * 0.027 + z * 0.021) + 2.0 * np.cos(z * 0.047 - x * 0.016)


def far():
    rng = np.random.default_rng(3)
    parts = []
    # the ground under it all: a polar sheet, dark; the trees hide it nearly everywhere
    A, rad = 72, np.array([0, 30, 60, 95, 135, 180, 230, 290, 360, 450, 560, 700.0])
    a = np.linspace(0, 2 * np.pi, A, endpoint=False)
    aa, rr = np.meshgrid(a, rad, indexing="ij")
    x, z = rr * np.cos(aa), rr * np.sin(aa)
    p = np.stack([x, ground(x, z), z], -1).reshape(-1, 3)
    R = len(rad)
    k = np.arange(A)[:, None] * R + np.arange(R - 1)[None, :]
    n = np.roll(np.arange(A), -1)[:, None] * R + np.arange(R - 1)[None, :]
    i = np.stack([k, n + 1, k + 1, k, n, n + 1], -1).reshape(-1)
    nor = F["smooth_normals"](p, i)
    if nor[:, 1].mean() < 0:
        i = i.reshape(-1, 3)[:, ::-1].reshape(-1)
        nor = -nor
    parts.append(("end_litter", p, nor, i))
    # tree tops in rows, one behind and above the other, up the hills at the edge: saw teeth of uneven height
    P, N, I = [], [], []
    for row, r in enumerate(np.concatenate([np.arange(330, 520, 19.0), np.arange(520, 700, 26.0)])):
        rise = 70.0 * np.clip((r - 400) / 290, 0, 1) ** 1.5
        step = 3.6 + 0.0045 * r
        m = int(2 * np.pi * r / step)
        t = (np.arange(m) + rng.uniform(-0.3, 0.3, m)) * 2 * np.pi / m
        rj = r + rng.uniform(-6, 6, m)
        hill = rise * (0.62 + 0.38 * np.sin(3 * t + 0.6) + 0.22 * np.sin(7 * t + 2.0) + 0.10 * np.sin(17 * t))
        gx, gz = rj * np.cos(t), rj * np.sin(t)
        y = ground(gx, gz) + hill
        h = rng.uniform(9, 17, m)
        w = h * 0.24
        for j in range(m):
            cx, sz = np.cos(t[j]), np.sin(t[j])
            tx, tz = -sz, cx
            b = len(P)
            P += [(gx[j] + tx * w[j], y[j] - 7, gz[j] + tz * w[j]), (gx[j] - tx * w[j], y[j] - 7, gz[j] - tz * w[j]),
                  (gx[j] - cx * w[j], y[j] - 7, gz[j] - sz * w[j]), (gx[j], y[j] + h[j], gz[j])]
            N += [(tx * .8 - cx * .4, .45, tz * .8 - sz * .4), (-tx * .8 - cx * .4, .45, -tz * .8 - sz * .4), (-cx * .85, .5, -sz * .85), (-cx * .3, .95, -sz * .3)]
            I += [b, b + 2, b + 3, b + 2, b + 1, b + 3]
    P, N, I = np.array(P), np.array(N), np.array(I)
    f = np.cross(P[I[1::3]] - P[I[0::3]], P[I[2::3]] - P[I[0::3]])     # seen from the middle
    flip = (f * -P[I[0::3]] * (1, 0, 1)).sum(1) < 0
    T = I.reshape(-1, 3)
    T[flip] = T[flip][:, ::-1]
    parts.append(("end_needles", P, N, T.reshape(-1)))
    F["write"]("end_forest_far", parts)


tile("end_wood_a", 21, 48.0, 74, 6, 7, 10, 20)
tile("end_wood_b", 22, 48.0, 66, 6, 7, 11, 23)
tile("end_wood_c", 23, 96.0, 215, 3, 4, 10, 21)
tile("end_wood_d", 24, 96.0, 205, 3, 4, 10, 22)
far()


def spark():  # a lamp seen from far: a ball of 1 m, it only shines (forge.scene.setEmissive)
    P, N, I = [], [], []
    for i in range(7):
        for k in range(12):
            a, b = np.pi * i / 6, 2 * np.pi * k / 12
            n = (np.sin(a) * np.cos(b), np.cos(a), np.sin(a) * np.sin(b))
            N.append(n)
            P.append(tuple(0.5 * v for v in n))
            if i < 6:
                q, w = i * 12 + k, i * 12 + (k + 1) % 12
                I += [q, w, q + 12, w, w + 12, q + 12]
    F["write"]("end_spark", [("end_board", P, N, I)])


spark()
