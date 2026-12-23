#!/usr/bin/env python3
"""Finds z-fighting inside models: faces of two parts that lie in one plane, face the same way and overlap.

Run from the repo root:  python tools/check_coplanar.py [model.glb ...]      (default: the project-built ones; needs numpy)
Prints each model with the overlapping area and where it is. Exit status 1 if any is above 2 cm2.
"""
import glob
import json
import struct
import sys

import numpy as np

SKIP = ("srf_tree", "srf_bush", "srf_plant", "srf_grass", "srf_rock", "srf_stone", "srf_terr", "srf_log", "srf_stump", "spl_terr", "knight", "srf_crate",
        "srf_barrel", "kit_sign", "crust")
GAP, MIN_CM2 = 0.0006, 2.0


def triangles(path):
    b = open(path, "rb").read()
    n = struct.unpack("<I", b[12:16])[0]
    g, data = json.loads(b[20:20 + n]), b[28 + n:]

    def acc(i):
        a = g["accessors"][i]
        v = g["bufferViews"][a["bufferView"]]
        k = {"SCALAR": 1, "VEC3": 3}[a["type"]]
        t = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8}[a["componentType"]]
        return np.frombuffer(data, t, a["count"] * k, v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, k)
    T, M = [], []
    for m in g["meshes"]:
        for p in m["primitives"]:
            t = acc(p["attributes"]["POSITION"])[acc(p["indices"]).ravel().astype(int)].reshape(-1, 3, 3).astype(np.float64)
            T.append(t)
            M += [g["materials"][p["material"]]["name"] if "material" in p else "-"] * len(t)
    return np.concatenate(T), np.array(M)


def clip_area(p, q):  # area shared by two triangles in 2D
    poly = [tuple(v) for v in p]
    if (q[1][0] - q[0][0]) * (q[2][1] - q[0][1]) - (q[1][1] - q[0][1]) * (q[2][0] - q[0][0]) < 0:
        q = q[::-1]
    for a, b in zip(q, np.roll(q, -1, 0)):
        d = b - a
        side = lambda v: d[0] * (v[1] - a[1]) - d[1] * (v[0] - a[0])
        out = []
        for u, v in zip(poly[-1:] + poly[:-1], poly):
            su, sv = side(u), side(v)
            if (su >= 0) != (sv >= 0):
                t = su / (su - sv)
                out.append((u[0] + (v[0] - u[0]) * t, u[1] + (v[1] - u[1]) * t))
            if sv >= 0:
                out.append(v)
        poly = out
        if len(poly) < 3:
            return 0.0
    x, y = np.array(poly).T
    return 0.5 * abs(np.dot(x, np.roll(y, 1)) - np.dot(y, np.roll(x, 1)))


def check(path):
    T, M = triangles(path)
    size = np.ptp(T.reshape(-1, 3), 0).max()
    unit = 1.0
    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    area = np.linalg.norm(n, axis=1) / 2
    ok = area > 1e-5 * max(size, 1) ** 2 * unit
    T, M, n = T[ok], M[ok], n[ok] / (2 * area[ok, None])
    if not len(T):  # nothing but slivers next to its size (a cable)
        return 0.0, (0.0, ('', ''), (0, 0, 0))
    low = T[..., 1].min()
    seen_side = ~((n[:, 1] < -0.9) & (T[..., 1].max(1) < low + 0.02 * max(size, 1)))  # undersides rest on something
    T, M, n = T[seen_side], M[seen_side], n[seen_side]
    d = (T[:, 0] * n).sum(1)
    buckets = {}
    for i, (k, o) in enumerate(zip(np.round(n, 2), d)):
        for s in (0, 1):
            buckets.setdefault((*(k + 0.0), int(np.floor(o / 0.002)) + s), []).append(i)
    seen, total, worst = set(), 0.0, (0.0, None, None)
    for ids in buckets.values():
        for x in range(len(ids)):
            for y in range(x + 1, len(ids)):
                i, j = ids[x], ids[y]
                if (i, j) in seen or M[i] == M[j] or n[i] @ n[j] < 0.9998 or abs(d[i] - d[j]) > GAP:
                    continue
                seen.add((i, j))
                ax = int(np.abs(n[i]).argmax())
                keep = [k for k in range(3) if k != ax]
                P, Q = T[i][:, keep], T[j][:, keep]
                if (P.max(0) < Q.min(0)).any() or (Q.max(0) < P.min(0)).any():
                    continue
                a = clip_area(P, Q) / max(abs(n[i][ax]), 1e-3) * 1e4
                total += a
                if a > worst[0]:
                    worst = (a, (M[i], M[j]), T[i].mean(0).round(3).tolist())
    return total, worst


def main():
    files = sys.argv[1:] or [f for f in sorted(glob.glob("assets/models/*.glb")) if not any(s in f for s in SKIP)]
    bad = 0
    for f in files:
        total, (a, pair, at) = check(f)
        if total > MIN_CM2:
            bad += 1
            print(f"{f.replace(chr(92), '/').split('/')[-1]:26s} {total:9.1f} cm2  worst: {pair[0]} / {pair[1]} at {at}")
    print(f"{len(files)} models checked, {bad} with overlapping faces")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
