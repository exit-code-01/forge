#!/usr/bin/env python3
"""The Spillway's thin things: what water leaves on concrete, and the water that moves (numpy, Pillow; CC0, our own).

Run:  python tools/gen_dam_water.py        after tools/gen_dam_rock.py: the shores are read from its meshes

Writes spl_stains, spl_fall, spl_foam_* (GLB) and pbr_spl_stains.png, pbr_spl_froth.png. World coordinates
around (800, 0, 0), like tools/blender/build_dam.py, whose face() these sheets follow; pieces that move
(spl_foam_dock, spl_foam_wash) have their own origin. Foam and falls have u along the flow, in repeats of the
froth, and v across it, 0 .. 1, where the sheet fades out (mesh.frag, "Running water").
"""
import json
import math
import os
import struct

import numpy as np
from PIL import Image
from scipy import ndimage

ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets")
GATES = [774.0, 789.0, 800.0, 811.0]


def face(x, y):  # the dam's downstream surface: keep in step with build_dam.py
    sag = 2.4 * np.maximum(0.0, 1.0 - ((x - 800.0) / 37.0) ** 2)
    return -28.0 - sag * np.clip((y - 0.5) / 8.0, 0.0, 1.0) ** 1.3


class Sheet:
    """Quads with their own UVs, one material."""
    def __init__(self, name, material):
        self.name, self.material, self.p, self.n, self.uv, self.t, self.count = name, material, [], [], [], [], 0

    def patch(self, f, u, v, uv):
        """f(U, V) -> (x, y, z) arrays over the grid u x v (0..1 each); uv = (u0, u1, v0, v1), v0 at V = 1 (the top)."""
        U, V = np.meshgrid(np.linspace(0, 1, u), np.linspace(0, 1, v), indexing="ij")
        P = np.stack(np.broadcast_arrays(*f(U, V)), -1).astype(float)
        du, dv = np.gradient(P, axis=0), np.gradient(P, axis=1)
        N = np.cross(du, dv)
        N /= np.maximum(np.linalg.norm(N, axis=-1, keepdims=True), 1e-9)
        i = np.arange(u * v).reshape(u, v) + self.count
        a, b, c, d = i[:-1, :-1].ravel(), i[1:, :-1].ravel(), i[1:, 1:].ravel(), i[:-1, 1:].ravel()
        self.t += [np.stack([a, b, c], 1), np.stack([a, c, d], 1)]
        self.p.append(P.reshape(-1, 3) - [800, 0, 0])
        self.n.append(N.reshape(-1, 3))
        self.uv.append(np.stack([uv[0] + (uv[1] - uv[0]) * U, uv[3] + (uv[2] - uv[3]) * V], -1).reshape(-1, 2))
        self.count += u * v

    def write(self, origin=(0.0, 0.0, 0.0)):
        P, N, UV = (np.concatenate(a).astype(np.float32) for a in (self.p, self.n, self.uv))
        T = np.concatenate(self.t).astype(np.uint32).ravel()
        P = (P - np.asarray(origin, np.float32)).astype(np.float32)
        blob, views, accs = b"", [], []
        for arr, comp, typ, tgt in ((P, 5126, "VEC3", 34962), (N, 5126, "VEC3", 34962), (UV, 5126, "VEC2", 34962), (T, 5125, "SCALAR", 34963)):
            views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": arr.nbytes, "target": tgt})
            accs.append({"bufferView": len(views) - 1, "componentType": comp, "count": len(arr), "type": typ})
            if arr is P:
                accs[-1]["min"], accs[-1]["max"] = P.min(0).tolist(), P.max(0).tolist()
            blob += arr.tobytes()
        doc = {"asset": {"version": "2.0", "generator": "tools/gen_dam_water.py"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0, "name": self.name}],
               "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1, "TEXCOORD_0": 2}, "indices": 3, "material": 0}]}],
               "materials": [{"name": self.material}], "accessors": accs, "bufferViews": views, "buffers": [{"byteLength": len(blob)}]}
        j = json.dumps(doc, separators=(",", ":")).encode()
        j += b" " * (-len(j) % 4)
        with open(os.path.join(ASSETS, "models", self.name + ".glb"), "wb") as o:
            o.write(struct.pack("<III", 0x46546C67, 2, 28 + len(j) + len(blob)) + struct.pack("<II", len(j), 0x4E4F534A) + j + struct.pack("<II", len(blob), 0x004E4942) + blob)
        print(f"  {self.name}: {len(T) // 3} triangles")


# ---- stains --------------------------------------------------------------------------------
def lumps(r, h, w, cy, cx, wrap=False):
    g = r.random((cy + 3, cx + (0 if wrap else 3)))
    if wrap:
        g = np.concatenate([g, g[:, :1]], 1)
        return np.asarray(Image.fromarray((np.tile(g[:, :-1], (1, 3)) * 255).astype(np.uint8)).resize((w * 3, h), Image.BICUBIC), float)[:, w:2 * w] / 255
    return np.asarray(Image.fromarray((g * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC), float) / 255


def streaks(r, h, w, count, wide):
    y, x = np.mgrid[0:h, 0:w] / np.array([h, w]).reshape(2, 1, 1)
    a = np.zeros((h, w))
    for _ in range(count):
        x0, s, ln, k = r.uniform(0.12, 0.88), r.uniform(0.35, 1.0) * wide, r.uniform(0.35, 1.0), r.uniform(0.3, 1.0)
        path = x0 + 0.02 * np.sin(y * r.uniform(3, 9) + r.uniform(0, 6))
        d = np.abs(x - path) / (s * (0.55 + 0.75 * y))
        a = 1 - (1 - a) * (1 - k * np.exp(-d * d * 2) * np.clip(1 - y / ln, 0, 1) ** 0.8)
    a = a * (0.45 + 0.75 * lumps(r, h, w, 40, 26)) * np.clip(y / 0.015, 0, 1)
    return np.clip(a, 0, 1) * np.clip(np.minimum(x, 1 - x) / 0.10, 0, 1)


CELL = {"dark1": (0, 0), "dark2": (1, 0), "dark3": (2, 0), "rust": (3, 0), "lime1": (0, 1), "lime2": (1, 1), "line": (2, 1)}


def cell(name, wide=1):
    i, j = CELL[name]
    e = 0.004
    return (i / 4 + e, (i + (2 if name == "line" else 1)) / 4 - e, j / 2 + e, (j + 1) / 2 - e)


def stain_atlas():
    r = np.random.default_rng(7)
    px = np.zeros((1024, 1024, 4))
    for name, (i, j) in CELL.items():
        h, w = 512, 512 if name == "line" else 256
        if name == "line":  # a tide mark: dark growth up to the line, a pale crust on it
            y = np.mgrid[0:h, 0:w][0] / h
            top = 0.22 + 0.07 * (lumps(r, h, w, 1, 9, True)[:1] - 0.5) + 0.03 * (lumps(r, h, w, 1, 40, True)[:1] - 0.5)
            grow = np.clip((y - top) / 0.05, 0, 1) * np.clip((1 - y) / 0.35, 0, 1) * (0.55 + 0.6 * lumps(r, h, w, 18, 18, True))
            crust = np.exp(-((y - top + 0.012) / 0.014) ** 2) * (0.35 + 0.65 * lumps(r, h, w, 6, 50, True))
            rgb = np.array([0.105, 0.115, 0.075]) * (0.6 + 0.8 * lumps(r, h, w, 30, 30, True))[..., None]
            rgb = rgb + (np.array([0.62, 0.60, 0.54]) - rgb) * (crust / np.maximum(crust + grow, 1e-3))[..., None]
            a = np.clip(np.maximum(0.88 * grow, 0.7 * crust), 0, 1)
        else:
            a = streaks(r, h, w, 5 if name == "rust" else 11, 0.05 if name.startswith("lime") else 0.085)
            tone = {"d": (0.085, 0.080, 0.062), "r": (0.30, 0.135, 0.055), "l": (0.70, 0.69, 0.64)}[name[0]]
            rgb = np.array(tone) * (0.62 + 0.6 * lumps(r, h, w, 24, 12))[..., None]
            a = np.clip(a * (1.9 if name[0] != "l" else 1.0), 0, 0.96)
        px[j * 512:j * 512 + h, i * 256:i * 256 + w] = np.dstack([np.broadcast_to(rgb, (h, w, 3)), a])
    solid = px[..., 3:] > 0.02  # bleed the colour outward, or mips pull black in
    idx = ndimage.distance_transform_edt(~solid[..., 0], return_distances=False, return_indices=True)
    rgb = px[..., :3][tuple(idx)]
    out = np.dstack([np.clip(rgb, 0, 1) ** (1 / 2.2), px[..., 3]])
    Image.fromarray((out * 255 + 0.5).astype(np.uint8), "RGBA").save(os.path.join(ASSETS, "textures", "pbr", "pbr_spl_stains.png"), optimize=True)


def stains():
    r = np.random.default_rng(3)
    s = Sheet("spl_stains", "spl_stains")
    on_dam = lambda x0, x1, y0, y1, c: s.patch(lambda u, v: (x0 + (x1 - x0) * u, y0 + (y1 - y0) * v, face(x0 + (x1 - x0) * u, y0 + (y1 - y0) * v) + 0.06), 4, 7, cell(c))
    dark = ("dark1", "dark2", "dark3")
    for g in GATES:  # below the gate sills
        for k in range(3):
            x = g - 2.2 + 1.5 * k
            low = 1.05 if g == 774.0 else 5.2
            if g not in (789.0, 800.0):
                on_dam(x, x + 1.6, max(low, 5.95 - r.uniform(3.2, 5.0)), 5.98, "rust" if k == 1 else dark[k % 3])
    for x in (769.6, 778.8, 796.4, 803.6):  # below the drain spouts
        on_dam(x - 0.55, x + 0.55, r.uniform(2.0, 4.0), 7.82, dark[r.integers(3)])
    for x in (768.0, 780.5, 794.4, 805.6, 817.0, 826.5, 834.0):  # lime where the joints weep
        on_dam(x - 0.6, x + 0.6, 7.5 if x > 814 else r.uniform(2.6, 5.0), 8.33, "lime1" if r.random() < 0.5 else "lime2")
    for _ in range(12):
        x = r.uniform(766, 781) if r.random() < 0.5 else r.uniform(795, 805)
        on_dam(x - 0.7, x + 0.7, r.uniform(4.6, 6.5), 8.34, dark[r.integers(3)])
    for x in np.arange(815.2, 839.0, 1.25):  # the hall: under the cornice and the window sills
        if not 822.0 < x < 828.2:
            y1 = 6.86 if r.random() < 0.6 else 3.05
            a = x + r.uniform(-0.3, 0.3)
            s.patch(lambda u, v: (a - 0.5 + 1.0 * u, y1 - 1.7 + 1.7 * v, np.full_like(u, -5.985)), 2, 2, cell(dark[r.integers(3)]))
    for wall, out, top in ((766.0, 1, 9.5), (782.0, -1, 5.5)):  # the sluice chamber's long walls
        at_z = lambda z0, z1, y0, y1, c, e=0.012: s.patch(
            lambda u, v: (np.full_like(u, wall + out * e), y0 + (y1 - y0) * v, (z1 + (z0 - z1) * u) if out > 0 else (z0 + (z1 - z0) * u)), 2, 2, cell(c))
        for k in range(5):  # tide mark: the resting water line, and one lower down
            at_z(-24.0 + 3.0 * k, -21.0 + 3.0 * k, -3.6, 0.95, "line")
        for _ in range(9):
            z, ln = r.uniform(-26.5, -8), r.uniform(1.5, 4.5)
            at_z(z - 0.7, z + 0.7, top - ln, top + 0.03, (dark + ("lime1",))[r.integers(4)], 0.02)
    for k in range(4):  # and across the far shore's front
        s.patch(lambda u, v: (766 + 4 * k + 4.0 * u, -3.0 + 3.9 * v, np.full_like(u, -23.888)), 2, 2, cell("line"))
    s.write()


# ---- froth, foam and falls -------------------------------------------------------------------
def froth_map(n=512):
    """Tileable: a net of bubbles that tears open, thicker here and thinner there."""
    r = np.random.default_rng(21)
    v, u = np.mgrid[0:n, 0:n] / n

    def waves(lo, hi, k, fall):
        f = np.zeros((n, n))
        for _ in range(k):
            q, a = r.uniform(lo, hi), r.uniform(0, 2 * np.pi)
            kx, ky = round(q * np.cos(a)), round(q * np.sin(a))
            f += np.cos(2 * np.pi * (kx * u + ky * v) + r.uniform(0, 6.28)) / max(np.hypot(kx, ky), 1) ** fall
        return f / f.std()
    wu, wv = u + .020 * waves(3, 8, 20, .8), v + .020 * waves(3, 8, 20, .8)

    def net(count):
        p = r.random((count, 2))
        d = np.stack([np.hypot((wu - x + .5) % 1 - .5, (wv - y + .5) % 1 - .5) for x, y in p])
        d = np.partition(d, 1, 0)[:2]
        return np.exp(-(d[1] - d[0]) * count ** .5 / 0.20)
    f = 0.55 * net(38) + 0.40 * net(150) + 0.16 * net(520)
    f = f * np.clip(0.62 + 0.34 * waves(1, 5, 14, .7), 0.05, 1.5) + 0.05 * waves(40, 120, 90, .4)
    f = np.clip(f, 0, None) / np.percentile(f, 98)
    a = (np.clip(f, 0, 1) ** (1 / 2.2) * 255 + .5).astype(np.uint8)
    Image.fromarray(np.dstack([a, a, a])).save(os.path.join(ASSETS, "textures", "pbr", "pbr_spl_froth.png"), optimize=True)


def read_glb(name):  # world positions, triangles
    b = open(os.path.join(ASSETS, "models", name + ".glb"), "rb").read()
    n = struct.unpack_from("<I", b, 12)[0]
    g, d = json.loads(b[20:20 + n]), b[28 + n:]
    P, T, base = [], [], 0
    for q in g["meshes"][0]["primitives"]:
        def acc(i, dtype, k):
            a = g["accessors"][i]
            return np.frombuffer(d, dtype, a["count"] * k, g["bufferViews"][a["bufferView"]]["byteOffset"]).reshape(-1, k)
        p = acc(q["attributes"]["POSITION"], np.float32, 3)
        t = acc(q["indices"], np.uint16 if g["accessors"][q["indices"]]["componentType"] == 5123 else np.uint32, 1).reshape(-1, 3)
        P.append(p + [800, 0, 0])
        T.append(t.astype(np.int64) + base)
        base += len(p)
    return np.concatenate(P), np.concatenate(T)


def shore(names, y, keep, step=0.45):
    """Lines where the rock's triangles cross the level y: [points (x, z)], the water on their left."""
    lines, ends = [], {}
    segs = []
    for name in names:
        P, T = read_glb(name)
        q = P[T]
        s = q[:, :, 1] > y
        for t in np.flatnonzero(s.any(1) & ~s.all(1)):
            pts = []
            for i in range(3):
                a, b = q[t, i], q[t, (i + 1) % 3]
                if (a[1] > y) != (b[1] > y):
                    k = (y - a[1]) / (b[1] - a[1])
                    pts.append((a + (b - a) * k)[[0, 2]])
            n = np.cross(q[t, 1] - q[t, 0], q[t, 2] - q[t, 0])[[0, 2]]  # points out of the rock, over the water
            a, b = pts
            if (b - a)[0] * n[1] - (b - a)[1] * n[0] < 0:
                a, b = b, a
            if np.hypot(*(b - a)) > 1e-4 and keep(*((a + b) / 2)):
                segs.append((a, b))
    key = lambda p: (round(p[0] * 50), round(p[1] * 50))
    start = {}
    for i, (a, b) in enumerate(segs):
        start.setdefault(key(a), []).append(i)
    into = {key(b) for _, b in segs}
    left = set(range(len(segs)))
    order = sorted(left, key=lambda i: key(segs[i][0]) in into)
    for i in order:
        if i not in left:
            continue
        line = [segs[i][0]]
        while i is not None:
            left.discard(i)
            line.append(segs[i][1])
            i = next((j for j in start.get(key(line[-1]), ()) if j in left), None)
        line = np.array(line)
        d = np.r_[0, np.cumsum(np.hypot(*np.diff(line, axis=0).T))]
        if d[-1] > 0.9:
            m = max(2, round(d[-1] / step))
            at = np.linspace(0, d[-1], m + 1)
            line = np.stack([np.interp(at, d, line[:, k]) for k in (0, 1)], 1)
            if m > 4:
                line[1:-1] = 0.25 * line[:-2] + 0.5 * line[1:-1] + 0.25 * line[2:]
            lines.append(line)
    return lines


def ribbon(sheet, line, y, wide, tile, back=0.12, across=(0.5, 1.0)):
    """Foam along a shore: from just behind the line, `wide` metres out over the water (to its left)."""
    line = np.asarray(line, float)
    t = np.gradient(line, axis=0)
    t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9)
    n = np.stack([-t[:, 1], t[:, 0]], 1)
    n = ndimage.uniform_filter1d(n, 5, axis=0, mode="nearest")
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(line, axis=0).T))]
    P = [line - n * back, line + n * wide]
    m = len(line)
    sheet.p.append(np.concatenate([np.stack([q[:, 0] - 800, np.full(m, y), q[:, 1]], 1) for q in P]))
    sheet.n.append(np.tile([0.0, 1.0, 0.0], (2 * m, 1)))
    sheet.uv.append(np.concatenate([np.stack([d / tile, np.full(m, c)], 1) for c in across]))
    i = np.arange(m - 1) + sheet.count
    q = np.stack([i, i + 1, i + 1 + m, i + m], 1)
    a, b, c = (sheet.p[-1][q[0, k] - sheet.count] for k in (0, 1, 2))
    if np.cross(b - a, c - a)[1] < 0:
        q = q[:, ::-1]
    sheet.t += [q[:, [0, 1, 2]], q[:, [0, 2, 3]]]
    sheet.count += 2 * m


def rect_line(x0, x1, z0, z1, inside, step=0.6):  # a pool's edge (inside) or a block's outline, water on the left
    c = [(x0, z0), (x0, z1), (x1, z1), (x1, z0), (x0, z0)]
    c = c[::-1] if inside else c
    out = []
    for a, b in zip(c, c[1:]):
        n = max(1, round(np.hypot(b[0] - a[0], b[1] - a[1]) / step))
        out += [np.array(a) + (np.array(b) - a) * k / n for k in range(n)]
    return np.array(out + [np.array(c[-1])])


def ring(sheet, x, z, y, r0, r1, repeats, v0=0.0, v1=1.0, n=48):
    a = np.linspace(0, 2 * np.pi, n + 1)
    i = np.arange(n) + sheet.count
    sheet.p.append(np.concatenate([np.stack([x - 800 + r * np.cos(a), np.full(n + 1, y), z + r * np.sin(a)], 1) for r in (r0, r1)]))
    sheet.n.append(np.tile([0.0, 1.0, 0.0], (2 * n + 2, 1)))
    sheet.uv.append(np.concatenate([np.stack([a / (2 * np.pi) * repeats, np.full(n + 1, v)], 1) for v in (v0, v1)]))
    sheet.t += [np.stack([i, i + 1, i + n + 2], 1), np.stack([i, i + n + 2, i + n + 1], 1)]
    sheet.count += 2 * n + 2


def falls():
    """The jammed gate's water: down the dam, over the west rock in its bed, into the notch beside the gorge."""
    import gen_terrain as gt
    P, T = read_glb("spl_terr_gorge")
    drop = gt.Drop(P, T)

    def bed(x, z):
        h = drop.all(x, z)
        return h[0][0] if h else -9.0
    g = 789.0
    s = Sheet("spl_fall", "spl_fall")
    lip = float(face(np.array(g), np.array(6.35)))
    path = [(6.62, -30.75), (6.52, -30.2), (6.44, lip + 0.10), (6.34, lip + 0.46), (6.05, lip + 0.62)]
    foot = max(bed(g + d, -27.7) for d in (-1, 0, 1)) + 0.10
    path += [(foot + 0.35, float(face(np.array(g), np.array(foot))) + 0.42), (foot, -28.2 + 0.35)]
    zs = np.arange(-27.2, -15.7, 0.6)
    ys = np.array([max(bed(g + d, z) for d in (-0.9, -0.3, 0.3, 0.9)) for z in zs]) + 0.05
    ys = np.minimum.accumulate(ndimage.uniform_filter1d(ys, 5, mode="nearest") + 0.02)
    path += [(float(y), float(z)) for y, z in zip(ys, zs)]
    top, z0 = path[-1]
    path += [(top - 0.10, z0 + 0.45)] + [(top - 0.10 - h, z0 + 0.45 + 0.62 * h ** 0.5) for h in (0.25, 0.7, 1.3, 2.0, 2.8, 3.6, 4.4) if top - h > 0.3] + [(-0.12, z0 + 0.45 + 0.62 * (top ** 0.5))]
    # the middle gate's: over its lip and down the face into the trench behind the key's pedestal
    lip2 = float(face(np.array(800.0), np.array(6.35)))
    second = [(6.62, -30.75), (6.52, -30.2), (6.44, lip2 + 0.10), (6.34, lip2 + 0.46)]
    for y in (6.0, 5.5, 4.9, 4.2, 3.4, 2.6, 1.8, 1.02):
        second.append((y, max(float(face(np.array(800.0), np.array(y))) + 0.10, lip2 + 0.50 + 0.42 * (6.34 - y) ** 0.5)))
    curtain(s, second, 800.0, ((0.0, 1.55, 2.6, 3.4), (0.09, 1.30, 2.9, 2.6)))
    path = np.array(path)
    print("  the water falls from y %.2f at z %.2f to z %.2f" % (top, z0, path[-1, 1]))
    curtain(s, path, g - 0.1, ((0.0, 1.35, 1.55, 3.6), (0.10, 1.1, 1.75, 2.7)))
    s.write()
    return top, float(path[-1, 1]), second[-1][1]


POOL = 4.3  # the water in the shaft: as in build_dam.py


def back(x):  # the dam's lake side
    return -34.6 - 2.4 * np.maximum(0.0, 1.0 - ((x - 800.0) / 37.0) ** 2)


def breach():
    """The lake over the broken crest: tongues of water that bend over the sill and fall into the shaft, the
    froth they beat up, and the stream of it to the penstock's mouth."""
    fall = np.array([(8.60, -1.6), (8.60, -0.9), (8.585, -0.35), (8.52, 0.15), (8.36, 0.55), (8.05, 0.92), (7.5, 1.26), (6.7, 1.58), (5.8, 1.84), (4.9, 2.05), (POOL - 0.05, 2.17)])
    n = len(fall)
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(fall, axis=0).T))]

    def ways(u, x, out):  # u 0..1 along the fall, at x, `out` metres in front of it
        i = u * (n - 1)
        y, dz = np.interp(i, np.arange(n), fall[:, 0]), np.interp(i, np.arange(n), fall[:, 1])
        bend = np.clip((dz + 0.2) / 2.4, 0, 1)
        thick = 0.13 * np.sin(x * 1.7 + 0.6) + 0.07 * np.sin(x * 4.3)  # it comes thicker here and thinner there
        z = back(x) + dz + bend * (0.10 + thick + out)
        return y + 0.07 * thick * (1 - bend) * np.clip(u * 4, 0, 1) + out * (1 - bend), np.where(u < 1e-6, -37.7, z)  # (from under the lake's own slab)

    def face_up(s):
        if s.n[-1][:, 1].mean() < 0:  # seen from the valley and from above
            s.n[-1] = -s.n[-1]
            s.t[-2:] = [q[:, ::-1] for q in s.t[-2:]]
    s = Sheet("spl_breach_slick", "spl_slick")  # the water itself: smooth and dark where it bends over
    s.patch(lambda u, v: (820.9 + 10.8 * v, *ways(u, 820.9 + 10.8 * v, 0.0)), n, 45, (0, 1, 0, 1))
    face_up(s)
    s.write()
    s = Sheet("spl_breach_fall", "spl_fall")  # and what tears white out of it on the way down
    first = 3.4 / (n - 1)
    for k, (mid, wide, start, tile) in enumerate([(822.1, 2.6, 0.08, 2.7), (823.5, 2.9, 0.02, 3.3), (825.0, 3.2, 0.12, 2.5), (826.4, 2.7, 0.04, 3.1), (827.7, 3.3, 0.10, 2.8), (829.1, 2.8, 0.02, 3.2), (830.3, 2.6, 0.12, 2.6),
                                                  (822.8, 2.6, 0.34, 2.3), (825.3, 2.9, 0.40, 2.2), (827.9, 2.8, 0.36, 2.4), (829.8, 2.4, 0.42, 2.2)]):
        off = 0.03 + 0.035 * (k % 3) + (0.09 if start > 0.3 else 0.0)

        def f(u, v, mid=mid, wide=wide, start=start, off=off):
            w = first + (1 - first) * (start + (1 - start) * u)
            x = mid + (v - 0.5) * wide * (0.80 + 0.20 * u) + 0.10 * np.sin(u * 5 + k)
            # (it begins under the smooth water and comes through it: a ragged line, not an edge)
            rise = np.clip((u - 0.02) / 0.30, 0, 1)
            y, z = ways(w, x, -0.10 + (0.10 + off) * rise + 0.045 * np.sin(x * 9.0 + k) * (1 - rise) + 0.05 * np.sin(np.pi * v) * rise)
            return x, y, z
        m = 16
        s.patch(f, m, 11, (0, 0, 0, 1))
        uu, vv = np.meshgrid(np.linspace(0, 1, m), np.linspace(0, 1, 11), indexing="ij")
        along = np.interp((first + (1 - first) * (start + (1 - start) * uu)) * (n - 1), np.arange(n), d)
        s.uv[-1] = np.stack([along / tile + 0.37 * k, vv], -1).reshape(-1, 2)
        face_up(s)
    s.write()
    s = Sheet("spl_foam_breach", "spl_foam")
    foot = float(back(np.array(826.0))) + 2.2

    def lie(f, n, m, u1, v0=0.0):
        s.patch(f, n, m, (0, 0, 0, 1))
        s.uv[-1] = np.stack(np.meshgrid(np.linspace(0, u1, n), np.linspace(v0, 1, m), indexing="ij"), -1).reshape(-1, 2)
        s.n[-1] = np.tile([0.0, 1.0, 0.0], (n * m, 1))
        a, b, c = (s.p[-1][s.t[-2][0, q] - (s.count - n * m)] for q in range(3))
        if np.cross(b - a, c - a)[1] < 0:
            s.t[-2:] = [q[:, ::-1] for q in s.t[-2:]]
    for k in range(4):  # beaten white where it comes down
        x = 821.4 + 2.35 * k
        lie(lambda u, v, x=x: (x + 3.0 * v, np.full_like(u, POOL + 0.03 + 0.004 * k), foot - 0.55 + (2.0 + 0.3 * (k % 2)) * u), 7, 5, 0.9)
    lie(lambda u, v: (826.2 + (v - 0.5) * (7.4 - 4.9 * u), np.full_like(u, POOL + 0.05), foot + 0.9 + (float(face(np.array(826.2), np.array(4.6))) - 0.55 - foot - 0.9) * u), 9, 7, 1.6)
    ribbon(s, rect_line(821.3, 831.2, float(back(np.array(831.0))) + 1.5, float(face(np.array(826.0), np.array(4.3))) - 0.45, True), POOL + 0.02, 0.55, 1.7, 0.1)
    s.write()


def curtain(s, path, mid, layers):
    """Water along a (y, z) path; layer after layer, each a little further out: they pass each other."""
    path = np.array(path)
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(path, axis=0).T))]
    for off, w0, w1, tile in layers:
        m, k = len(path), 7
        a = np.linspace(0, 1, k)
        t = np.gradient(path, axis=0)
        t /= np.linalg.norm(t, axis=1, keepdims=True)
        nrm = np.stack([-t[:, 1], t[:, 0]], 1)
        nrm *= np.sign(nrm[:, :1] + 1e-6 + (np.abs(nrm[:, :1]) < 0.3) * nrm[:, 1:] * 9)
        half = w0 + (w1 - w0) * d / d[-1]
        x = mid + (a[None] * 2 - 1) * half[:, None]
        sag = 0.10 * np.sin(np.pi * a)[None] * off * 8
        y, z = path[:, :1] + nrm[:, :1] * (off + sag), path[:, 1:] + nrm[:, 1:] * (off + sag)
        s.p.append(np.stack([x - 800, np.broadcast_to(y, x.shape), np.broadcast_to(z, x.shape)], -1).reshape(-1, 3))
        s.n.append(np.repeat(np.stack([np.zeros(m), nrm[:, 0], nrm[:, 1]], 1), k, 0))
        s.uv.append(np.stack([np.repeat(d / tile + off * 3, k), np.tile(a, m)], 1))
        i = (np.arange(m - 1)[:, None] * k + np.arange(k - 1)[None]).ravel() + s.count
        s.t += [np.stack([i, i + k, i + 1], 1), np.stack([i + 1, i + k, i + k + 1], 1)]
        s.count += m * k


def foams():
    _, zf, zt = falls()
    # the gorge and the notch: still things in running water
    s = Sheet("spl_foam_gorge", "spl_foam")
    for l in shore(["spl_terr_gorge"], 0.0, lambda x, z: 786.5 < x < 806.6 and -16.6 < z < -6.2):
        ribbon(s, l, 0.022, 0.75, 1.9)
    for x in (798.5, 801.5):
        for z in (-7.75, -10.6, -13.45):  # wakes of the guide poles
            s.patch(lambda u, v: (x + (v - 0.5) * (0.34 + 0.55 * u), np.full_like(u, 0.030), z - 0.16 + 1.7 * u), 5, 3, (0.0, 0.0, 0.0, 1.0))
            i = -1
            s.uv[i] = np.stack(np.meshgrid(np.linspace(0, 0.8, 5), np.linspace(0, 1, 3), indexing="ij"), -1).reshape(-1, 2)
            s.n[i] = np.tile([0.0, 1.0, 0.0], (15, 1))
    ribbon(s, np.stack([np.linspace(794, 806, 21), np.full(21, -6.75)], 1), 0.026, 0.9, 1.7)  # against the rack
    s.write()
    s = Sheet("spl_foam_out", "spl_foam")  # what comes out of the culvert, and the fall's foot
    s.patch(lambda u, v: (800 + (v - 0.5) * (4.6 + 3.0 * u), np.full_like(u, 0.036), -15.05 + 5.2 * u), 9, 7, (0, 0, 0, 1))
    s.uv[-1] = np.stack(np.meshgrid(np.linspace(0, 1.7, 9), np.linspace(0, 1, 7), indexing="ij"), -1).reshape(-1, 2)
    s.n[-1] = np.tile([0.0, 1.0, 0.0], (63, 1))
    s.write()
    s = Sheet("spl_foam_boil", "spl_foam")
    ring(s, 788.9, zf + 0.1, 0.034, 0.05, 2.5, 3, 0.45, 1.0, 40)
    s.patch(lambda u, v: (795.6 + 8.8 * u, np.full_like(u, 1.075), zt - 0.75 + 1.7 * v), 13, 3, (0, 0, 0, 1))  # and what splashes over the trench
    s.uv[-1] = np.stack(np.meshgrid(np.linspace(0, 4, 13), np.linspace(0, 1, 3), indexing="ij"), -1).reshape(-1, 2)
    s.n[-1] = np.tile([0.0, 1.0, 0.0], (39, 1))
    s.write()
    # the reservoir's shore
    s = Sheet("spl_foam_lake", "spl_foam")
    for l in shore(["spl_terr_lake_w", "spl_terr_lake_e", "spl_terr_abut_w", "spl_terr_abut_e"], 8.6, lambda x, z: z < -34 and 756 < x < 866):
        ribbon(s, l, 8.622, 1.0, 3.1)
    for x in (np.linspace(841, 831.4, 9), np.linspace(821.2, 759.5, 46)):  # (not where it runs over)
        ribbon(s, np.stack([x, back(x)], 1), 8.625, 0.8, 2.7)
    s.write()
    breach()
    # pools with straight walls; the sluice chamber's moves with its water
    s = Sheet("spl_foam_sluice", "spl_foam")
    ribbon(s, rect_line(766, 782, -23.9, -9, True), 0.022, 0.42, 1.7, 0.02)
    s.write()
    s = Sheet("spl_foam_hall", "spl_foam")
    ribbon(s, rect_line(818, 834, -23, -11, True), 0.020, 0.40, 1.7, 0.02)
    s.write()
    s = Sheet("spl_foam_dock", "spl_foam")  # round a dock that floats
    ribbon(s, rect_line(800 - 1.62, 800 + 1.62, -1.17, 1.17, False, 0.4), 0.04, 0.55, 1.3, 0.05)
    s.write()
    s = Sheet("spl_foam_wash", "spl_foam")  # the runner's wash: a ring that chases round, and what it sends out
    ring(s, 800, 0, 0.0, 2.55, 4.1, 5, 0.25, 1.0)
    ring(s, 800, 0, -0.012, 3.5, 5.9, 4, 0.0, 1.0)
    s.write()


if __name__ == "__main__":
    stain_atlas()
    stains()
    froth_map()
    foams()
