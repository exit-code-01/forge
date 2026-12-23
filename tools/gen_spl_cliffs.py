#!/usr/bin/env python3
"""Generates assets/models/spl_terr_cliffs.glb - rock skins for the Spillway's canyon (ADR-038).

Run from the repo root:  python tools/gen_spl_cliffs.py      (needs numpy; deterministic, project-authored)

The canyon walls in spillway.lua are boxes. This is the rock in front of them, in world space around
(800, 0, 0): spawn it there, scale 1. Visual only, the boxes stay the colliders, so near anything a player
can stand on (up to 4.5 m above the floor) it keeps within 0.2 m of the box face; higher up it bulges and
breaks into ledges, and its rim is uneven so the skyline is not a ruler line. If a wall moves in
spillway.lua, change FACES and regenerate.
"""
import json
import math
import struct

import numpy as np

OX = 800.0
# name, one end (x, z), direction along the wall (dx, dz), length, into the open (nx, nz), foot, top, floor, cell, bulge
FACES = [
    ("west", (760, -5.0), (0, 1), 41.0, (1, 0), 0.6, 14, 1, 0.8, 1.7),
    ("south", (760, 36), (1, 0), 80.0, (0, -1), 0.6, 16, 1, 0.8, 1.9),
    ("east", (840, -5.6), (0, 1), 41.6, (-1, 0), 0.6, 14, 1, 0.8, 1.7),
    ("terrace", (840, -26), (1, 0), 24.0, (0, -1), 8.8, 14, 9, 0.8, 0.5),
    ("gorge_w", (784, -6), (1, 0), 10.0, (0, 1), 0.6, 5.6, 1, 0.6, 0.18),
    ("gorge_e", (806, -6), (1, 0), 8.0, (0, 1), 0.6, 7.5, 1, 0.6, 0.18),
    ("lane_w", (794, -28), (0, 1), 22.0, (1, 0), -1.0, 5.6, 1, 0.6, 0.15),
    ("lane_e", (806, -28), (0, 1), 22.0, (-1, 0), -1.0, 7.5, 1, 0.6, 0.15),
    ("lake_w", (760, -180), (0, 1), 142.0, (1, 0), 7.4, 14, 60, 2.0, 1.6),
    ("lake_e", (864, -180), (0, 1), 142.0, (-1, 0), 7.4, 14, 60, 2.0, 1.6),
    ("lake_n", (760, -180), (1, 0), 104.0, (0, 1), 7.4, 16, 60, 2.0, 1.6),
]
MATS = [("rock_mid", (0.47, 0.42, 0.37)), ("rock_grass", (0.34, 0.46, 0.23))]


def vnoise(x, y, seed):
    def h(i, j):
        n = (i.astype(np.int64) * 374761393 + j.astype(np.int64) * 668265263 + seed * 2147483647) & 0xFFFFFFFF
        n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
        return ((n ^ (n >> 16)) & 0xFFFFFF) / float(0x1000000)
    i, j = np.floor(x), np.floor(y)
    u, v = x - i, y - j
    u, v = u * u * (3 - 2 * u), v * v * (3 - 2 * v)
    return (h(i, j) * (1 - u) + h(i + 1, j) * u) * (1 - v) + (h(i, j + 1) * (1 - u) + h(i + 1, j + 1) * u) * v


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def flat_mid(P, ia, ib, ic, id_):  # each cell's centre
    q = P.reshape(-1, 3)
    return ((q[ia] + q[ib] + q[ic] + q[id_]) / 4).reshape(-1, 3)


def face(k, spec):
    name, (x0, z0), (dx, dz), length, (nx, nz), foot, top, floor, cell, bulge = spec
    nu, nv = max(2, math.ceil(length / cell)), max(3, math.ceil((top - foot) / (cell * 0.8)))
    u, y = np.meshgrid(np.linspace(0, length, nu + 1), np.linspace(foot, top, nv + 1), indexing="ij")
    # jitter the grid a little so the facets do not line up
    inner = np.zeros_like(u)
    inner[1:-1, 1:-1] = 1
    u = u + (vnoise(u * 1.7, y * 1.7, 11 + k) - 0.5) * cell * 0.7 * inner
    y = y + (vnoise(u * 1.9, y * 1.9, 21 + k) - 0.5) * cell * 0.5 * inner
    big, mid, fine = vnoise(u / 7.5, y / 6.0, 31 + k), vnoise(u / 2.6, y / 2.0, 41 + k), vnoise(u / 0.9, y / 0.8, 51 + k)
    strata = y + (vnoise(u / 9.0, y / 9.0, 61 + k) - 0.5) * 2.4
    ledge = 1 - smooth(0.0, 0.8, np.mod(strata, 2.7) / 2.7)
    rough = 0.45 * big + 0.27 * mid + 0.10 * fine + 0.18 * ledge
    reach = 0.18 + (bulge - 0.18) * smooth(floor + 4.5, floor + 8.0, y) if bulge > 0.2 and floor < 50 else np.full_like(y, bulge)
    out = 0.03 + reach * rough
    ends = smooth(0, 1.6, u) * smooth(0, 1.6, length - u)  # sinks into the box where the wall ends
    out = (out + 0.12) * ends - 0.12
    # the rim: over the edge, up to an uneven crest, then back down onto the box top
    rim_u = u[:, -1]
    crest = 0.25 + 1.1 * vnoise(rim_u / 4.0, rim_u * 0, 71 + k) + 0.5 * vnoise(rim_u / 1.3, rim_u * 0, 81 + k)
    low = 0.35 if bulge < 0.2 else 1.0
    rows = [(out[:, -1] * 0.5 - 0.25, top + crest * 0.45 * low), (-1.3 * np.ones(nu + 1), top + crest * low),
            (-2.8 * np.ones(nu + 1), top + crest * 0.75 * low), (-4.6 * np.ones(nu + 1), np.full(nu + 1, top - 0.15))]
    if bulge < 0.2:
        rows = [(r[0] * 0.5, r[1]) for r in rows]
    U = np.column_stack([u] + [rim_u] * len(rows))
    Y = np.column_stack([y] + [r[1] for r in rows])
    O = np.column_stack([out] + [r[0] for r in rows])
    P = np.stack([x0 - OX + dx * U + nx * O, Y, z0 + dz * U + nz * O], -1)
    a, b, c, d = P[:-1, :-1], P[1:, :-1], P[1:, 1:], P[:-1, 1:]
    idx = np.arange(P.shape[0] * P.shape[1]).reshape(P.shape[:2])
    ia, ib, ic, id_ = idx[:-1, :-1], idx[1:, :-1], idx[1:, 1:], idx[:-1, 1:]
    T = np.concatenate([np.stack([ia, ib, ic], -1).reshape(-1, 3), np.stack([ia, ic, id_], -1).reshape(-1, 3)])
    middle = flat_mid(P, ia, ib, ic, id_)
    top_row = np.tile((np.arange(P.shape[1] - 1) >= nv + 1).repeat(1), (P.shape[0] - 1, 1)).reshape(-1)
    grass = np.concatenate([top_row, top_row])
    keep = np.ones(len(T), bool)
    if name == "west":  # the rail tunnel's mouth (spl_portal frames it)
        c = np.concatenate([middle, middle])
        keep = ~((np.abs(c[:, 2] - 31.5) < 2.1) & (c[:, 1] < 5.3))
    flat = P.reshape(-1, 3)
    n = np.cross(flat[T[:, 1]] - flat[T[:, 0]], flat[T[:, 2]] - flat[T[:, 0]])
    first = np.arange(len(T)) % ((P.shape[1] - 1)) < 2
    if (n[first] @ np.array([nx, 0, nz])).sum() < 0:  # keep triangles counter-clockwise toward the open
        T, n = T[:, ::-1], -n
    N = np.zeros_like(flat)
    for i in range(3):
        np.add.at(N, T[:, i], n)
    N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9)
    return flat, N, T[keep], grass[keep]


def main():
    parts = {0: [[], [], []], 1: [[], [], []]}
    base = {0: 0, 1: 0}
    for k, spec in enumerate(FACES):
        P, N, T, grass = face(k, spec)
        for m, keep in ((0, ~grass), (1, grass)):
            used, inv = np.unique(T[keep], return_inverse=True)
            parts[m][0].append(P[used])
            parts[m][1].append(N[used])
            parts[m][2].append(inv.reshape(-1, 3) + base[m])
            base[m] += len(used)
    blob, views, accs, prims = b"", [], [], []
    for m, (P, N, T) in parts.items():
        first = len(accs)
        P, N, T = np.concatenate(P).astype(np.float32), np.concatenate(N).astype(np.float32), np.concatenate(T).astype(np.uint32)
        for arr, comp, kind, target in ((P, 5126, "VEC3", 34962), (N, 5126, "VEC3", 34962), (T.ravel(), 5125, "SCALAR", 34963)):
            raw = arr.tobytes()
            views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(raw), "target": target})
            a = {"bufferView": len(views) - 1, "componentType": comp, "count": len(arr), "type": kind}
            if arr is P:
                a["min"], a["max"] = P.min(0).tolist(), P.max(0).tolist()
            accs.append(a)
            blob += raw
        prims.append({"attributes": {"POSITION": first, "NORMAL": first + 1}, "indices": first + 2, "material": m})
        print(MATS[m][0], len(T), "triangles")
    g = {"asset": {"version": "2.0", "generator": "tools/gen_spl_cliffs.py"}, "scene": 0, "scenes": [{"nodes": [0]}],
         "nodes": [{"mesh": 0, "name": "spl_terr_cliffs"}], "accessors": accs, "bufferViews": views,
         "buffers": [{"byteLength": len(blob)}], "meshes": [{"primitives": prims}],
         "materials": [{"name": n, "pbrMetallicRoughness": {"baseColorFactor": [*c, 1], "metallicFactor": 0, "roughnessFactor": 0.95}} for n, c in MATS]}
    js = json.dumps(g, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    with open("assets/models/spl_terr_cliffs.glb", "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 28 + len(js) + len(blob)) + struct.pack("<II", len(js), 0x4E4F534A) + js
                + struct.pack("<II", len(blob), 0x004E4942) + blob)
    print("spl_terr_cliffs.glb", (28 + len(js) + len(blob)) // 1024, "KB")


if __name__ == "__main__":
    main()
