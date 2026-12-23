#!/usr/bin/env python3
"""Grass for the Surface (ADR-038): blade patches, a ragged turf edge, and where they stand.

Run from the repo root:  python tools/gen_grass.py        (needs numpy and Pillow; deterministic)

Writes
  assets/models/srf_grass_patch_{a,b,c}.glb   grass as real blades, about 1.8 m across
  assets/models/srf_grass_dry_{a,b}.glb       the same, sparser and straw-coloured
  assets/models/srf_terr_tops_soil.glb, srf_terr_tops_turf.glb   the same for the rock ledges
  assets/models/srf_terr_fringe.glb           turf creeping over the paths: strips laid on the dirt and
                                              scree of srf_terr_ground along its grass edge, visual only
  assets/textures/pbr/pbr_grass_blade.png     blade colours (u: which blade, v: root to tip)
  assets/textures/pbr/pbr_soil_fringe.png     the ledges' strip: pbr_soil thinning into crumbs
  assets/textures/pbr/pbr_grass_fringe.png    the strip: pbr_grass_short with torn alpha
  assets/scripts/surface_grass.lua            the placement list (generated, do not edit)
Reads srf_terr_ground.glb (its materials say what is turf) and surface.lua (boxes to keep clear of).
Everything is project-authored except the grass scan in the strip (docs/ASSET_SOURCES.md).
"""
import json
import math
import re
import struct

import numpy as np
from PIL import Image, ImageDraw

MODELS, PBR = "assets/models/", "assets/textures/pbr/"
OX = 400.0  # srf_terr_* are authored around (400, 0, 0)
TURF, DRY = ("grass_a", "grass_b"), ("grass_dry",)
STRIP_U, STRIP_V, INSET = 4.4, 1.1, 0.05  # metres one strip texture covers; how far it starts inside the turf
REACH = (-INSET, 0.28, 0.65, STRIP_V - INSET)


# ---- GLB in and out ---------------------------------------------------------------------
def read_glb(path):
    b = open(path, "rb").read()
    n = struct.unpack("<I", b[12:16])[0]
    g, data = json.loads(b[20:20 + n]), b[28 + n:]

    def acc(i):
        a = g["accessors"][i]
        v = g["bufferViews"][a["bufferView"]]
        k = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        t = {5126: np.float32, 5125: np.uint32, 5123: np.uint16}[a["componentType"]]
        return np.frombuffer(data, t, a["count"] * k, v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, k)
    pos, mat = [], []
    for p in g["meshes"][0]["primitives"]:
        t = acc(p["attributes"]["POSITION"])[acc(p["indices"]).ravel()].reshape(-1, 3, 3).astype(np.float64)
        pos.append(t)
        mat += [g["materials"][p["material"]]["name"]] * len(t)
    return np.concatenate(pos), np.array(mat)


def write_glb(name, mat, pos, nrm, uv, idx, rgb, mask=False):
    blob, views, accs = b"", [], []
    for arr, comp, kind, target in ((np.asarray(pos, np.float32), 5126, "VEC3", 34962), (np.asarray(nrm, np.float32), 5126, "VEC3", 34962),
                                    (np.asarray(uv, np.float32), 5126, "VEC2", 34962), (np.asarray(idx, np.uint32).ravel(), 5125, "SCALAR", 34963)):
        raw = arr.tobytes()
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(raw), "target": target})
        a = {"bufferView": len(accs), "componentType": comp, "count": len(arr), "type": kind}
        if not accs:
            a["min"], a["max"] = arr.min(0).tolist(), arr.max(0).tolist()
        accs.append(a)
        blob += raw
    m = {"name": mat, "doubleSided": True, "pbrMetallicRoughness": {"baseColorFactor": [*rgb, 1], "metallicFactor": 0, "roughnessFactor": 0.9}}
    if mask:
        m.update(alphaMode="MASK", alphaCutoff=0.5)
    g = {"asset": {"version": "2.0", "generator": "tools/gen_grass.py"}, "scene": 0, "scenes": [{"nodes": [0]}],
         "nodes": [{"mesh": 0, "name": name}], "materials": [m], "accessors": accs, "bufferViews": views, "buffers": [{"byteLength": len(blob)}],
         "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1, "TEXCOORD_0": 2}, "indices": 3, "material": 0}]}]}
    js = json.dumps(g, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    with open(MODELS + name + ".glb", "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 28 + len(js) + len(blob)) + struct.pack("<II", len(js), 0x4E4F534A) + js
                + struct.pack("<II", len(blob), 0x004E4942) + blob)
    print(f"{name:22s} {len(np.asarray(idx).ravel()) // 3:6d} triangles  {(28 + len(js) + len(blob)) // 1024:5d} KB")


# ---- blades -----------------------------------------------------------------------------
def patch(name, mat, seed, blades, radius, height, rgb):
    r = np.random.default_rng(seed)
    pos, nrm, uv, idx = [], [], [], []
    clumps = [(r.uniform(0, radius * 0.75), r.uniform(0, 2 * math.pi)) for _ in range(max(5, blades // 14))]
    for _ in range(blades):
        cr, ca = clumps[r.integers(len(clumps))]
        x, z = cr * math.cos(ca) + r.normal(0, 0.11), cr * math.sin(ca) + r.normal(0, 0.11)
        away = math.atan2(z - cr * math.sin(ca), x - cr * math.cos(ca)) + r.normal(0, 0.5)  # clumps open outward
        h = height * r.uniform(0.5, 1.15) * (1.1 - 0.4 * min(1, math.hypot(x, z) / radius))
        w, lean, face = r.uniform(0.007, 0.012), r.uniform(0.15, 0.7), r.uniform(0, math.pi)
        side = np.array([math.cos(face), 0, math.sin(face)]) * w
        d = np.array([math.cos(away), 0, math.sin(away)])
        root, col, b = np.array([x, -0.035, z]), r.uniform(0.03, 0.97), len(pos)
        mid, tip = root + d * h * lean * 0.35 + [0, h * 0.62 + 0.02, 0], root + d * h * lean + [0, h + 0.03, 0]
        n = np.array([d[0] * 0.35, 1.0, d[2] * 0.35])  # lit like the ground it grows from
        n /= np.linalg.norm(n)
        for p, v in ((root - side, 0.02), (root + side, 0.02), (mid - side * 0.8, 0.6), (mid + side * 0.8, 0.6), (tip, 0.98)):
            pos.append(p)
            nrm.append(n)
            uv.append((col, v))
        idx += [(b, b + 2, b + 1), (b + 1, b + 2, b + 3), (b + 2, b + 4, b + 3)]
    write_glb(name, mat, pos, nrm, uv, idx, rgb)


def blade_colours():
    r, n = np.random.default_rng(3), 64
    v = np.linspace(0, 1, n)[:, None, None]
    root, tip = np.array([46, 58, 22.0]), np.array([128, 146, 66.0])
    hue = r.uniform(-1, 1, (1, n, 1)) * np.array([16, 6, 5.0]) + r.uniform(0.8, 1.18, (1, n, 1)) * 100 - 100
    old = (r.uniform(0, 1, (1, n, 1)) > 0.86) * np.clip(v * 1.6 - 0.3, 0, 1)  # a few dried tips
    c = root + (tip - root) * v ** 0.8 + hue * (0.4 + 0.6 * v)
    c = c * (1 - old) + np.array([158, 142, 92.0]) * old
    Image.fromarray(np.clip(c, 0, 255).astype(np.uint8)).save(PBR + "pbr_grass_blade.png", optimize=True)


def fringe_texture():
    r, (w, h) = np.random.default_rng(9), (2048, 512)
    turf = Image.open(PBR + "pbr_grass_short_albedo.jpg").convert("RGB").resize((w // 2, w // 2), Image.LANCZOS)
    wide = Image.new("RGB", (w, w // 2))
    wide.paste(turf, (0, 0))
    wide.paste(turf, (w // 2, 0))  # the scan covers 2.2 m, the strip 4.4
    rgb = np.asarray(wide.crop((0, 0, w, h)), np.float32)
    mask = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(mask)
    t = np.arange(w) / w * 2 * math.pi
    edge = 0.36 + sum(a * np.sin(k * t + r.uniform(0, 6.28))
                      for k, a in ((1, .06), (2, .09), (3, .11), (5, .10), (7, .07), (11, .06), (17, .04), (29, .03), (53, .02)))
    edge = np.clip(edge, 0.05, 0.86) * h
    for x in range(w):  # the solid part, then blades reaching over its rim
        d.line((x, 0, x, edge[x]), fill=255)
    for _ in range(2600):
        x = r.uniform(0, w)
        y, a, ln = edge[int(x)] * r.uniform(0.8, 1.0), r.normal(0, 0.6), r.uniform(12, 46) * (1.5 if r.random() > 0.85 else 0.9)
        for off in (-w, 0, w):  # wraps along the edge
            d.polygon([(x + off - 3, y), (x + off + 3, y), (x + off + math.sin(a) * ln, y + math.cos(a) * ln)], fill=255)
    for _ in range(420):  # loose tufts further out
        x = r.uniform(0, w)
        y, k = min(edge[int(x)] + r.uniform(4, 130), h - 24), r.integers(4, 9)
        for off in (-w, 0, w):
            for q in range(k):
                a, ln = q / k * 6.28 + r.uniform(-.5, .5), r.uniform(8, 24)
                d.polygon([(x + off - 2, y - 2), (x + off + 2, y + 2), (x + off + math.cos(a) * ln, y + math.sin(a) * ln)], fill=255)
    m = np.asarray(mask, np.float32) / 255
    m[-6:] = 0
    m[:4] = 1
    Image.fromarray(np.dstack([rgb, m * 255]).astype(np.uint8), "RGBA").save(PBR + "pbr_grass_fringe.png", optimize=True)


def soil_fringe_texture():
    r, (w, h) = np.random.default_rng(21), (2048, 512)
    soil = Image.open(PBR + "pbr_soil_albedo.jpg").convert("RGB").resize((w // 2, w // 2), Image.LANCZOS)
    wide = Image.new("RGB", (w, w // 2))
    wide.paste(soil, (0, 0))
    wide.paste(soil, (w // 2, 0))  # the scan covers 2.5 m, the strip 5
    t, v = np.arange(w) / w * 2 * math.pi, np.arange(h)[:, None] / h
    edge = 0.34 + sum(a * np.sin(k * t + r.uniform(0, 6.28)) for k, a in ((1, .07), (2, .09), (3, .10), (5, .08), (9, .06), (15, .04), (27, .025)))
    grain = r.random((h // 6 + 1, w // 6))
    grain = np.asarray(Image.fromarray((grain * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC), np.float32) / 255
    fine = np.asarray(Image.fromarray((r.random((h // 2, w // 2)) * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC), np.float32) / 255
    m = np.clip((edge[None] - v) * 3.2 + (grain - 0.5) * 1.5 + (fine - 0.5) * 0.9 + 0.5, 0, 1)  # thins out into crumbs
    m[-8:], m[:4] = 0, 1
    Image.fromarray(np.dstack([np.asarray(wide.crop((0, 0, w, h)), np.float32), m * 255]).astype(np.uint8), "RGBA").save(PBR + "pbr_soil_fringe.png", optimize=True)


# ---- the turf edge ----------------------------------------------------------------------
def borders(tri, inside):  # directed (start, end): the turf triangle's own winding, so runs join head to tail
    key = lambda p: (round(p[0], 3), round(p[2], 3))
    seen, segs = {}, []
    for t, a in zip(tri, inside):
        for i in range(3):
            p, q = t[i], t[(i + 1) % 3]
            seen.setdefault(frozenset((key(p), key(q))), []).append((a, p, q))
    for s in seen.values():
        if any(x[0] for x in s) and any(not x[0] for x in s):
            segs.append(next((x[1], x[2]) for x in s if x[0]))
    return segs, key


def runs(tri, inside):
    segs, key = borders(tri, inside)
    ahead, back = {}, {}
    for k, (a, b) in enumerate(segs):
        ahead.setdefault(key(a), []).append(k)
        back.setdefault(key(b), []).append(k)
    used, out = set(), []
    starts = [k for k, (a, _) in enumerate(segs) if len(back.get(key(a), ())) != 1] + list(range(len(segs)))
    for k in starts:
        line = []
        while k is not None and k not in used:
            used.add(k)
            line = line or [segs[k][0]]
            line.append(segs[k][1])
            k = next((j for j in ahead.get(key(segs[k][1]), ()) if j not in used), None)
        if line:
            out.append(np.array(line))
    return out


class Ground:  # height under a point, from the triangles
    def __init__(self, tri):
        self.tri, self.cells = tri, {}
        for i, t in enumerate(tri):
            lo, hi = np.floor(t.min(0)).astype(int), np.floor(t.max(0)).astype(int)
            for x in range(lo[0], hi[0] + 1):
                for z in range(lo[2], hi[2] + 1):
                    self.cells.setdefault((x, z), []).append(i)

    def __call__(self, x, z):
        for i in self.cells.get((math.floor(x), math.floor(z)), ()):
            a, b, c = self.tri[i]
            det = (b[2] - c[2]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[2] - c[2])
            if abs(det) < 1e-9:
                continue
            u = ((b[2] - c[2]) * (x - c[0]) + (c[0] - b[0]) * (z - c[2])) / det
            v = ((c[2] - a[2]) * (x - c[0]) + (a[0] - c[0]) * (z - c[2])) / det
            if min(u, v, 1 - u - v) > -1e-4:
                return u * a[1] + v * b[1] + (1 - u - v) * c[1]
        return None


def fringe(tri, inside, ground, strip_u=STRIP_U):
    pos, nrm, uv, idx, edge = [], [], [], [], []
    for line in runs(tri, inside):
        fine = [line[0]]
        for a, b in zip(line, line[1:]):
            n = max(1, math.ceil(np.linalg.norm(b - a) / 0.6))
            fine += [a + (b - a) * k / n for k in range(1, n + 1)]
        P = np.array(fine)
        d = np.diff(P[:, ::2], axis=0)
        d /= np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-9)
        closed = np.linalg.norm(P[0] - P[-1]) < 1e-3
        before = np.vstack([d[-1:] if closed else d[:1], d])
        after = np.vstack([d, d[:1] if closed else d[-1:]])
        t = before + after
        t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9)
        out = np.stack([-t[:, 1], t[:, 0]], -1)  # away from the turf, which lies on the left of each run
        out /= np.clip((t * after).sum(1), 0.6, 1)[:, None]  # mitre
        edge.append(P)
        s, last = 0.0, None
        for k, p in enumerate(P):
            s += np.linalg.norm(p - P[k - 1]) if k else 0
            row = []
            for reach in REACH:
                x, z = p[0] + out[k, 0] * reach, p[2] + out[k, 1] * reach
                y = ground(x, z)
                row.append((x, (p[1] if y is None else y) + 0.014, z))
            b = len(pos)
            pos += row
            uv += [(s / strip_u, (r + INSET) / STRIP_V * 0.99) for r in REACH]
            nrm += [(0, 1, 0)] * len(REACH)
            if last is not None:
                for q in range(len(REACH) - 1):
                    idx += [(last + q, b + q, last + q + 1), (b + q, b + q + 1, last + q + 1)]
            last = b
    pos, idx = np.array(pos), np.array(idx)
    up = np.cross(pos[idx[:, 1]] - pos[idx[:, 0]], pos[idx[:, 2]] - pos[idx[:, 0]])[:, 1]
    print(f"turf edge: {sum(np.linalg.norm(np.diff(p, axis=0), axis=1).sum() for p in edge):.0f} m, {(up > 0).mean() * 100:.0f} % facing up")
    idx[up < 0] = idx[up < 0][:, ::-1]
    return pos, nrm, uv, idx, np.concatenate(edge)


# ---- placement --------------------------------------------------------------------------
def keep_out():
    src = open("assets/scripts/surface.lua", encoding="utf-8").read()
    num = r"\s*(-?[\d.]+)\s*"
    rects = []
    for m in re.finditer(r'blk\("([^"]+)",' + ",".join([num] * 6) + ",", src):
        x0, x1, y0, y1, z0, z1 = map(float, m.groups()[1:])
        if y0 < 0.6 and y1 > 0.03 and "Ground" not in m[1]:
            rects.append((x0, x1, z0, z1))
    return rects + [(391.0, 409.0, -9.0, 9.0),      # inside the relay compound
                    (397.0, 403.0, 8.0, 12.5),      # its gate
                    (395.4, 404.6, 31.4, 41.6),     # the head-house and the lift pit
                    (402.8, 409.2, 8.6, 12.2),      # the junction box and its cables
                    (424.0, 433.0, 6.0, 33.0),      # the arc floor
                    (390.0, 397.0, 19.5, 26.0)]     # Wren's camp


def noise(x, z, cell, seed):
    def h(i, j):
        n = (np.asarray(i, np.int64) * 73856093 ^ np.asarray(j, np.int64) * 19349663 ^ seed * 83492791) & 0x7FFFFFFF
        return ((n * 1103515245 + 12345) & 0x7FFFFFFF) / 0x7FFFFFFF
    i, j = math.floor(x / cell), math.floor(z / cell)
    u, v = x / cell - i, z / cell - j
    u, v = u * u * (3 - 2 * u), v * v * (3 - 2 * v)
    return (h(i, j) * (1 - u) + h(i + 1, j) * u) * (1 - v) + (h(i, j + 1) * (1 - u) + h(i + 1, j + 1) * u) * v


def scatter(tri, mat, edge):
    r, rects, rows, taken = np.random.default_rng(17), keep_out(), [], {}
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    area, flat = np.linalg.norm(n, axis=1) / 2, np.abs(n[:, 1]) / np.linalg.norm(n, axis=1)
    kind = np.where(np.isin(mat, TURF), 1, np.where(np.isin(mat, DRY), 2, 0))
    pick = r.choice(len(tri), 9000, p=np.where((kind > 0) & (flat > 0.95), area, 0) / np.where((kind > 0) & (flat > 0.95), area, 0).sum())
    a, b = r.random((2, len(pick)))
    fold = a + b > 1
    a, b = np.where(fold, 1 - a, a), np.where(fold, 1 - b, b)
    P = tri[pick, 0] + a[:, None] * (tri[pick, 1] - tri[pick, 0]) + b[:, None] * (tri[pick, 2] - tri[pick, 0])
    d = np.array([np.hypot(edge[:, 0] - p[0], edge[:, 2] - p[2]).min() for p in P])
    for p, k, dd in zip(P, kind[pick], d):
        x, y, z = p[0] + OX, p[1], p[2]
        want = 0.95 if dd < 1.3 else (0.9 if noise(x, z, 6.5, 1) > 0.60 else 0.10)  # edges and meadows; short turf between
        if k == 2:
            want *= 0.45
        gap = 0.75 if dd < 1.3 else 1.0
        if r.random() > want or any(x0 - 0.75 < x < x1 + 0.75 and z0 - 0.75 < z < z1 + 0.75 for x0, x1, z0, z1 in rects):
            continue
        c = (int(x // 1.2), int(z // 1.2))
        if any(math.hypot(x - q[0], z - q[1]) < gap for i in (-1, 0, 1) for j in (-1, 0, 1) for q in taken.get((c[0] + i, c[1] + j), ())):
            continue
        taken.setdefault(c, []).append((x, z))
        rows.append((x, y, z, r.integers(0, 360), r.uniform(0.75, 1.25) if dd < 1.3 else r.uniform(0.9, 1.5), (k, int(r.integers(0, 3 if k == 1 else 2)))))
    names = {(1, 0): "srf_grass_patch_a", (1, 1): "srf_grass_patch_b", (1, 2): "srf_grass_patch_c", (2, 0): "srf_grass_dry_a", (2, 1): "srf_grass_dry_b"}
    with open("assets/scripts/surface_grass.lua", "w", newline="\n", encoding="utf-8") as f:
        f.write("-- assets/scripts/surface_grass.lua - GENERATED by tools/gen_grass.py, do not edit.\n"
                "-- Grass on the valley floor: model = { x, y, z, yaw, scale, ... }. Placed by surface_dress.lua.\nSURFACE_GRASS = {\n")
        for key, name in names.items():
            f.write(f"    {name} = {{\n")
            mine = [q for q in rows if q[5] == key]
            for i in range(0, len(mine), 4):
                f.write("        " + " ".join(f"{x:.1f},{y:.2f},{z:.1f},{yaw},{s:.2f}," for x, y, z, yaw, s, _ in mine[i:i + 4]) + "\n")
            f.write("    },\n")
        f.write("}\n")
    print("patches placed:", len(rows))


def main():
    blade_colours()
    fringe_texture()
    for i, n in enumerate("abc"):
        patch(f"srf_grass_patch_{n}", "grass_blade", 40 + i, 150, 0.9, (0.20, 0.26, 0.16)[i], (0.12, 0.17, 0.05))
    for i, n in enumerate("ab"):
        patch(f"srf_grass_dry_{n}", "grass_blade_dry", 50 + i, 90, 0.9, (0.24, 0.32)[i], (0.30, 0.25, 0.13))
    tri, mat = read_glb(MODELS + "srf_terr_ground.glb")
    P, N, UV, I, edge = fringe(tri, np.isin(mat, TURF), Ground(tri))
    write_glb("srf_terr_fringe", "grass_fringe", P, N, UV, I, (0.12, 0.16, 0.04), mask=True)
    scatter(tri, mat, edge)
    # the same on the rock ledges: earth thins out over the stone, turf creeps over both
    soil_fringe_texture()
    tri, mat = read_glb(MODELS + "srf_terr_tops.glb")
    ground = Ground(tri)
    P, N, UV, I, _ = fringe(tri, np.isin(mat, ("dirt",)), ground, 5.0)
    write_glb("srf_terr_tops_soil", "soil_fringe", P, N, UV, I, (0.12, 0.08, 0.05), mask=True)
    P, N, UV, I, _ = fringe(tri, np.isin(mat, ("grass",)), ground)
    P[:, 1] += 0.004  # over the earth's strip
    write_glb("srf_terr_tops_turf", "grass_fringe", P, N, UV, I, (0.12, 0.16, 0.04), mask=True)


if __name__ == "__main__":
    main()
