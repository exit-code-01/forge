#!/usr/bin/env python3
"""Molten floors with depth (ADR-038): loose cracked slabs over a glowing bed.

Run from the repo root:  python tools/gen_crust.py      (needs numpy and Pillow; deterministic, project-authored)

Writes assets/models/kit_crust_pit.glb (Room 16, 12 x 10 m) and srf_crust_yard.glb (the arc yard, 9 x 27 m):
slabs of a Voronoi pattern, each with its own height and tilt, bevelled, their flanks lit from below; and the bed
under them. y = 0 is the slabs' mean height. Visual only. Textures: pbr_crust_flank.jpg (dark at the top, hot at
the bottom) and pbr_molten.jpg. The slabs' faces use the rock scan, darkened (materials.ini, [model:crust_top]).
"""
import json
import math
import struct

import numpy as np
from PIL import Image

from gen_grass import PBR, noise


def fbm(x, z, cell, seed):
    return 0.6 * noise(x, z, cell, seed) + 0.4 * noise(x, z, cell * 0.41, seed + 7) - 0.5


def cells(W, D, size, rng):
    pts, tries = [], 0
    while tries < 6000:
        p = (rng.uniform(-W / 2 - 0.3, W / 2 + 0.3), rng.uniform(-D / 2 - 0.3, D / 2 + 0.3))
        r = size * (0.62 + 0.75 * noise(p[0] + 90, p[1] + 90, 3.1, 5))
        if all((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 > r * r for q in pts):
            pts.append(p)
        tries += 1
    out = []
    for i, p in enumerate(pts):
        poly = [(-W / 2, -D / 2), (W / 2, -D / 2), (W / 2, D / 2), (-W / 2, D / 2)]
        for j, q in enumerate(pts):
            if i == j or abs(p[0] - q[0]) + abs(p[1] - q[1]) > 6 * size:
                continue
            n = (q[0] - p[0], q[1] - p[1])
            c = (n[0] * (p[0] + q[0]) + n[1] * (p[1] + q[1])) / 2
            side = [n[0] * v[0] + n[1] * v[1] - c for v in poly]
            cut = []
            for k in range(len(poly)):
                a, b, sa, sb = poly[k - 1], poly[k], side[k - 1], side[k]
                if (sa <= 0) != (sb <= 0):
                    t = sa / (sa - sb)
                    cut.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
                if sb <= 0:
                    cut.append(b)
            poly = cut
            if len(poly) < 3:
                break
        if len(poly) >= 3:
            out.append(np.array(poly))
    return out


def outline(poly, W, D):  # broken edges: short steps, pushed in by noise; hot places gape wider
    c = poly.mean(0)
    pts = []
    for a, b in zip(poly, np.roll(poly, -1, 0)):
        n = max(1, round(np.hypot(*(b - a)) / 0.17))
        pts += [a + (b - a) * k / n for k in range(n)]
    ring = []
    for p in pts:
        d = c - p
        L = max(np.hypot(*d), 1e-6)
        wall = abs(p[0]) > W / 2 - 1e-3 or abs(p[1]) > D / 2 - 1e-3
        gap = 0.0 if wall else 0.036 + 0.21 * max(0.0, noise(p[0], p[1], 2.7, 21) - 0.30) + 0.05 * (fbm(p[0], p[1], 0.33, 31) + 0.5)
        ring.append(p + d / L * min(gap, 0.42 * L))
    return np.array(ring)


class Mesh:
    def __init__(self):
        self.pos, self.uv, self.idx = [], [], []

    def add(self, pos, uv, idx):
        b = len(self.pos)
        self.pos += list(pos)
        self.uv += list(uv)
        self.idx += [(i + b, j + b, k + b) for i, j, k in idx]


def build(name, W, D, size, depth, lift, seed):
    rng = np.random.default_rng(seed)
    top, flank, bed = Mesh(), Mesh(), Mesh()
    for poly in cells(W, D, size, rng):
        ring = outline(poly, W, D)
        c, n = ring.mean(0), len(ring)
        area = 0.5 * abs(np.dot(ring[:, 0], np.roll(ring[:, 1], 1)) - np.dot(ring[:, 1], np.roll(ring[:, 0], 1)))
        if area < 0.05 or (rng.random() < 0.05 and np.abs(c / (W / 2, D / 2)).max() < 0.85):
            continue  # some places are open pools
        h, tilt = rng.normal(0, lift), rng.normal(0, 0.030, 2) * min(1.0, 0.8 / math.sqrt(area))
        y = lambda p, extra=0.0: h + tilt[0] * (p[0] - c[0]) + tilt[1] * (p[1] - c[1]) + 0.045 * fbm(p[0], p[1], 0.55, 41) + extra
        inner, mid = c + (ring - c) * 0.90, c + (ring - c) * 0.55
        rings = [(ring, -0.040), (inner, 0.0), (mid, 0.012)]
        pos = [(p[0], y(p, e), p[1]) for r, e in rings for p in r] + [(c[0], y(c, 0.015), c[1])]
        idx = []
        for r in range(2):
            for k in range(n):
                a, b = r * n + k, r * n + (k + 1) % n
                idx += [(a, a + n, b), (b, a + n, b + n)]
        idx += [(2 * n + k, 3 * n, 2 * n + (k + 1) % n) for k in range(n)]
        top.add(pos, [(p[0] / 2.5, p[2] / 2.5) for p in pos], idx)
        length, s = [0.0], 0.0
        for k in range(n):
            s += np.hypot(*(ring[(k + 1) % n] - ring[k]))
            length.append(s)
        pos, uv, idx = [], [], []
        under = c + (ring - c) * 1.05  # wider below: the flanks catch the light
        for k in range(n + 1):
            p, q = ring[k % n], under[k % n]
            pos += [(p[0], y(p, -0.040), p[1]), (q[0], -depth - 0.05, q[1])]
            uv += [(length[k] / 1.6, 0.02), (length[k] / 1.6, 0.98)]
        for k in range(n):
            a = 2 * k
            idx += [(a, a + 2, a + 1), (a + 2, a + 3, a + 1)]
        flank.add(pos, uv, idx)
    nx, nz = math.ceil(W / 0.5), math.ceil(D / 0.5)
    pos = [(-W / 2 + W * i / nx, -depth + 0.05 * fbm(i * 0.5, j * 0.5, 1.3, 61), -D / 2 + D * j / nz) for i in range(nx + 1) for j in range(nz + 1)]
    idx = []
    for i in range(nx):
        for j in range(nz):
            a = i * (nz + 1) + j
            idx += [(a, a + 1, a + nz + 1), (a + nz + 1, a + 1, a + nz + 2)]
    bed.add(pos, [(p[0] / 3, p[2] / 3) for p in pos], idx)
    write(name, [("crust_top", (0.05, 0.05, 0.05), top), ("crust_flank", (0.05, 0.04, 0.04), flank), ("molten", (0.05, 0.02, 0.01), bed)])


def write(name, parts):
    blob, views, accs, prims, tris = b"", [], [], [], 0
    for m, (_, _, mesh) in enumerate(parts):
        P, U, T = np.array(mesh.pos, np.float32), np.array(mesh.uv, np.float32), np.array(mesh.idx, np.uint32)
        N = np.zeros_like(P)
        f = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
        if m != 1 and f[:, 1].sum() < 0:
            T, f = T[:, ::-1], -f
        for i in range(3):
            np.add.at(N, T[:, i], f)
        N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9)
        first = len(accs)
        for arr, comp, kind, target in ((P, 5126, "VEC3", 34962), (N, 5126, "VEC3", 34962), (U, 5126, "VEC2", 34962), (T.ravel(), 5125, "SCALAR", 34963)):
            raw = np.ascontiguousarray(arr).tobytes()
            views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(raw), "target": target})
            a = {"bufferView": len(views) - 1, "componentType": comp, "count": len(arr), "type": kind}
            if arr is P:
                a["min"], a["max"] = P.min(0).tolist(), P.max(0).tolist()
            accs.append(a)
            blob += raw
        prims.append({"attributes": {"POSITION": first, "NORMAL": first + 1, "TEXCOORD_0": first + 2}, "indices": first + 3, "material": m})
        tris += len(T)
    g = {"asset": {"version": "2.0", "generator": "tools/gen_crust.py"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0, "name": name}],
         "accessors": accs, "bufferViews": views, "buffers": [{"byteLength": len(blob)}], "meshes": [{"primitives": prims}],
         "materials": [{"name": n, "doubleSided": n == "crust_flank", "pbrMetallicRoughness": {"baseColorFactor": [*c, 1], "metallicFactor": 0, "roughnessFactor": 0.9}} for n, c, _ in parts]}
    js = json.dumps(g, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    with open(f"assets/models/{name}.glb", "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 28 + len(js) + len(blob)) + struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", len(blob), 0x004E4942) + blob)
    print(f"{name:18s} {tris:6d} triangles {(28 + len(js) + len(blob)) // 1024} KB")


def waves(n, lo, hi, k, fall, r):
    v, u = np.mgrid[0:n, 0:n].astype(np.float32) / n
    f = np.zeros((n, n), np.float32)
    for _ in range(k):
        q, a = r.uniform(lo, hi), r.uniform(0, 2 * np.pi)
        kx, ky = int(round(q * np.cos(a))), int(round(q * np.sin(a)))
        f += np.cos(2 * np.pi * (kx * u + ky * v) + r.uniform(0, 6.28)) / max(np.hypot(kx, ky), 1) ** fall
    return f / f.std()


def heat(e):  # 0 cold .. 1 white-hot, as display values
    return np.stack([np.clip(e * 1.5, 0, 1) ** 0.8, np.clip(e ** 1.7 * 0.86, 0, 1), np.clip(e ** 4 * 0.5, 0, 1)], -1)


def textures():
    r, n = np.random.default_rng(8), 1024
    a, b = waves(n, 2, 7, 26, 0.9, r), waves(n, 9, 34, 60, 0.7, r)
    ridge = np.exp(-(np.abs(a + 0.35 * b) / 0.42) ** 2)  # bright currents between darker skin
    e = np.clip(0.30 + 0.62 * ridge + 0.09 * b, 0.05, 1)
    Image.fromarray((heat(e) * 255).astype(np.uint8)).save(PBR + "pbr_molten.jpg", quality=90)
    n = 512
    v = np.linspace(0, 1, n, dtype=np.float32)[:, None]
    k = np.clip((v - 0.28 + 0.07 * waves(n, 3, 14, 30, 0.7, r)) / 0.72, 0, 1) ** 1.9
    Image.fromarray((heat(k * 0.92) * 255).astype(np.uint8)).save(PBR + "pbr_crust_flank.jpg", quality=90)


if __name__ == "__main__":
    textures()
    build("kit_crust_pit", 12.0, 10.0, 0.95, 0.34, 0.055, 4)
    build("srf_crust_yard", 9.0, 27.0, 1.10, 0.12, 0.022, 9)
