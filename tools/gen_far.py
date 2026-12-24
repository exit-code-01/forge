"""What lies round the valley, and the trunk line KEEPER leaves by. Our own work, CC0.

    python tools/gen_far.py     -> assets/models/srf_far_near.glb, srf_far_mid.glb,
                                   srf_far_dam.glb, srf_trunk.glb (all in place: spawn at the valley's origin 400 0 0)

Two rings of mountains, each a polar height field with ridged noise, open a little toward
the north-east, where the far dam stands (a rough likeness, not the level). The trunk is a cable with
clamps along TRUNK; assets/scripts/story.lua has the same points for the pulses.
"""
import json, os, struct
import numpy as np

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "models")
EAST = -40.0  # bearing of the gap, degrees from +X toward +Z: clear of the real Spillway, due east
DAM_R = 262.0


def write(name, parts):
    blob, views, accs, prims, mats = b"", [], [], [], []

    def put(arr, comp, typ, target, box=False):
        nonlocal blob
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": arr.nbytes, "target": target})
        a = {"bufferView": len(views) - 1, "componentType": comp, "count": len(arr), "type": typ}
        if box:
            a["min"], a["max"] = arr.min(0).tolist(), arr.max(0).tolist()
        accs.append(a)
        blob += arr.tobytes() + b"\0" * (-arr.nbytes % 4)
        return len(accs) - 1

    tris = 0
    for mat, p, n, i in parts:
        p, n, i = np.asarray(p, np.float32), np.asarray(n, np.float32), np.asarray(i, np.uint32).ravel()
        mats.append({"name": mat})
        prims.append({"attributes": {"POSITION": put(p, 5126, "VEC3", 34962, True), "NORMAL": put(n, 5126, "VEC3", 34962)},
                      "indices": put(i, 5125, "SCALAR", 34963), "material": len(mats) - 1})
        tris += len(i) // 3
    doc = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0, "name": name}],
           "meshes": [{"primitives": prims}], "materials": mats, "accessors": accs, "bufferViews": views, "buffers": [{"byteLength": len(blob)}]}
    j = json.dumps(doc, separators=(",", ":")).encode()
    j += b" " * (-len(j) % 4)
    with open(os.path.join(OUT, name + ".glb"), "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 28 + len(j) + len(blob)) + struct.pack("<II", len(j), 0x4E4F534A) + j
                + struct.pack("<II", len(blob), 0x004E4942) + blob)
    print(name, tris, "triangles", (28 + len(j) + len(blob)) // 1024, "KB")


def smooth_normals(p, i):
    n = np.zeros_like(p)
    t = i.reshape(-1, 3)
    f = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
    for k in range(3):
        np.add.at(n, t[:, k], f)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)


def noise(rng, x, z, cell):  # value noise on a wrapped lattice
    g = rng.random((64, 64))
    u, v = x / cell, z / cell
    iu, iv = np.floor(u).astype(int), np.floor(v).astype(int)
    fu, fv = u - iu, v - iv
    fu, fv = fu * fu * (3 - 2 * fu), fv * fv * (3 - 2 * fv)
    a = lambda p, q: g[(iu + p) % 64, (iv + q) % 64]
    return (a(0, 0) * (1 - fu) + a(1, 0) * fu) * (1 - fv) + (a(0, 1) * (1 - fu) + a(1, 1) * fu) * fv


def ring(name, seed, r0, r1, tall, gap, cells):
    rng = np.random.default_rng(seed)
    A, R = 300, 16
    ang = np.linspace(0, 2 * np.pi, A, endpoint=False)
    rad = np.linspace(0, 1, R)
    aa, rr = np.meshgrid(ang, rad, indexing="ij")
    r = r0 + (r1 - r0) * rr
    x, z = r * np.cos(aa), r * np.sin(aa)
    h, amp, tot = np.zeros_like(x), 1.0, 0.0
    for o in range(5):
        h += amp * (1 - np.abs(2 * noise(rng, x + 900, z + 900, cells / 2 ** o) - 1)) ** 1.7
        tot += amp
        amp *= 0.47
    h /= tot
    crest = np.sin(np.pi * np.clip(rr * 1.06, 0, 1)) ** 0.75
    off = np.abs((np.degrees(aa) - EAST + 180) % 360 - 180)
    door = 1 - (1 - gap) * np.exp(-(off / 17.0) ** 4)
    y = -14 + (tall * (0.30 + 1.05 * h)) * crest * door
    p = np.stack([x, y, z], -1).reshape(-1, 3)
    k = np.arange(A)[:, None] * R + np.arange(R - 1)[None, :]
    n = (np.roll(np.arange(A), -1)[:, None]) * R + np.arange(R - 1)[None, :]
    i = np.stack([k, k + 1, n + 1, k, n + 1, n], -1).reshape(-1)
    nor = smooth_normals(p, i)
    if nor[:, 1].mean() < 0:
        i = i.reshape(-1, 3)[:, ::-1].reshape(-1)
        nor = -nor
    write(name, [("srf_far_rock", p, nor, i)])


def box(c, s, yaw=0.0):
    c, s = np.array(c, float), np.array(s, float) / 2
    P, N, I = [], [], []
    cy, sy = np.cos(yaw), np.sin(yaw)
    M = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    for ax in range(3):
        for d in (-1, 1):
            u, v = np.eye(3)[(ax + 1) % 3], np.eye(3)[(ax + 2) % 3]
            nn = np.eye(3)[ax] * d
            q = [nn + a * u + b * v for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            if d < 0:
                q = q[::-1]
            b = len(P)
            P += [(M @ (t * s)) + c for t in q]
            N += [M @ nn] * 4
            I += [b, b + 1, b + 2, b, b + 2, b + 3]
    return P, N, I


def join(items):
    P, N, I = [], [], []
    for p, n, i in items:
        I += [k + len(P) for k in i]
        P += list(p)
        N += list(n)
    return P, N, I


def dam():
    """A curved wall between two shoulders, 150 m wide and 62 high, two gate towers, dark spillways."""
    con, dark = [], []
    centre = np.array([DAM_R, 0, 0])  # built due east, then turned
    a0 = np.radians(EAST)
    turn = np.array([[np.cos(a0), 0, -np.sin(a0)], [0, 1, 0], [np.sin(a0), 0, np.cos(a0)]])
    S = 26
    for k in range(S):
        t = (k + 0.5) / S * 2 - 1                       # along the wall, z
        bow = 18 * (1 - t * t)                          # toward the reservoir behind
        slope = np.arctan(-36 * t / 75.0) * 0.5
        for lift in range(6):                           # leaning back as it rises
            con.append(box(centre + [bow + lift * 1.8, -14 + 6 + lift * 11.6, t * 75], (13 - lift * 1.4, 11.7, 150 / S + 0.6), slope))
        con.append(box(centre + [bow + 10.5, 55.5, t * 75], (7.0, 1.8, 150 / S + 0.6), slope))
    for t in (-0.42, 0.42):
        bow = 18 * (1 - t * t)
        con.append(box(centre + [bow + 9, 62, t * 75], (12, 22, 12)))
        con.append(box(centre + [bow + 9, 74.5, t * 75], (15, 3.0, 15)))
        dark.append(box(centre + [bow + 2.8, 64, t * 75], (0.6, 9, 5)))
    for t in np.linspace(-0.26, 0.26, 5):
        bow = 18 * (1 - t * t)
        dark.append(box(centre + [bow - 1.2, 38, t * 75], (9.0, 13, 5.2)))
        con.append(box(centre + [bow - 3.0, 31, t * 75], (9.0, 1.4, 7.4)))
    p, n, i = join(con)
    q, m, j = join(dark)
    p, n, q, m = (np.array(a) @ turn.T for a in (p, n, q, m))
    write("srf_far_dam", [("srf_far_wall", p, n, i), ("srf_far_dark", q, m, j)])


# From the lift house, along the path, through the gate, to the bench of the transmitter, up a leg, to the dish.
TRUNK = [(1.75, 0.09, 34.2), (1.95, 0.08, 29.0), (1.62, 0.07, 22.5), (1.90, 0.08, 16.0), (1.42, 0.07, 9.4), (1.40, 0.08, 4.6),
         (1.62, 0.10, 1.4), (1.92, 0.35, -0.62), (1.92, 11.9, -0.62), (1.92, 23.6, -0.62), (1.95, 24.75, -1.6), (1.75, 24.72, -3.4)]


# From under the word KEEP over the wet ground into the back of a tube (assets/scripts/title.lua has the same points).
TITLE = [(0.20, 0.10, -0.16), (0.20, -0.30, -0.18), (-0.30, -0.37, 0.20), (-1.80, -0.37, 1.30), (-5.00, -0.37, 2.20), (-8.80, -0.37, 0.90),
         (-12.20, -0.37, 1.40), (-13.30, -0.36, 1.40), (-13.38, 0.60, 1.40), (-13.38, 2.30, 1.40), (-13.62, 2.52, 1.40)]


def trunk(name="srf_trunk", points=TRUNK, clamp=1.9):
    pts = np.array(points, float)
    fine = [pts[0]]
    for a, b in zip(pts, pts[1:]):
        m = max(int(np.linalg.norm(b - a) / 0.35), 1)
        fine += [a + (b - a) * (k + 1) / m for k in range(m)]
    f = np.array(fine)
    for _ in range(6):  # round the corners
        f[1:-1] = (f[:-2] + 2 * f[1:-1] + f[2:]) / 4
    S, r, P, N, I = 10, 0.055, [], [], []
    d = np.gradient(f, axis=0)
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    u = np.array([0.0, 1, 0]) if abs(d[0][1]) < 0.9 else np.array([1.0, 0, 0])
    for k, (c, t) in enumerate(zip(f, d)):
        u = u - t * (u @ t)
        u /= np.linalg.norm(u)
        v = np.cross(t, u)
        for s in range(S):
            a = 2 * np.pi * s / S
            n = u * np.cos(a) + v * np.sin(a)
            P.append(c + n * r)
            N.append(n)
        if k:
            for s in range(S):
                a, b = (k - 1) * S + s, (k - 1) * S + (s + 1) % S
                I += [a, b, b + S, a, b + S, a + S]
    clamps = []
    walked, last = 0.0, f[0]
    for c, t in zip(f, d):
        walked += np.linalg.norm(c - last)
        last = c
        if walked > clamp:
            walked = 0.0
            clamps.append(box(c, (0.20, 0.05, 0.20) if abs(t[1]) > 0.7 else (0.24, 0.17, 0.07)))
    p, n, i = join(clamps)
    write(name, [("pbr_rubber", P, N, I), ("pbr_metal", p, n, i)])


ring("srf_far_near", 3, 150, 235, 46, 0.30, 90)
ring("srf_far_mid", 5, 215, 330, 92, 0.22, 120)
dam()
trunk()
trunk("title_cable", TITLE, 2.6)
trunk("title_cable_below", [(x, -0.84 - y, z) for x, y, z in TITLE], 2.6)  # its image in the still water
