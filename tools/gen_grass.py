#!/usr/bin/env python3
"""Grass for the Surface (ADR-038): blade patches, a ragged turf edge, and where they stand.

Run from the repo root:  python tools/gen_grass.py        (needs numpy and Pillow; deterministic)

Writes
  assets/models/srf_grass_patch_{a,b,c}.glb   grass as real blades, about 1.8 m across
  assets/models/srf_grass_dry_{a,b}.glb       the same, sparser and straw-coloured
  assets/models/srf_grass_rim_{a,b}.glb       a narrow tuft that leans out, for rims and slopes
  assets/models/srf_terr_fringe.glb           turf creeping over what lies beside it: strips that start inside
                                              the turf and follow the surface, also over a rim; visual only
  assets/models/srf_terr_fringe_soil.glb      the same for bare earth thinning out over rock
  assets/textures/pbr/pbr_grass_blade.png     blade colours (u: which blade, v: root to tip)
  assets/textures/pbr/pbr_soil_fringe.png     the ledges' strip: pbr_soil thinning into crumbs
  assets/textures/pbr/pbr_grass_fringe.png    the strip: pbr_grass_short with torn alpha
  assets/scripts/surface_grass.lua            the placement list (generated, do not edit)
Reads srf_terr_*.glb of gen_terrain.py (their materials say what is turf) and surface.lua (boxes to keep clear of).
Everything is project-authored except the grass scan in the strip (docs/ASSET_SOURCES.md).
"""
import json
import math
import re
import struct

import numpy as np
from PIL import Image, ImageDraw
from scipy.spatial import cKDTree

MODELS, PBR = "assets/models/", "assets/textures/pbr/"
OX = 400.0  # srf_terr_* are authored around (400, 0, 0)
TURF, DRY, EARTH = ("grass_a", "grass_b"), ("grass_dry",), ("dirt", "scree")
PIECES = ("ramps", "ravine", "ground", "outcrops", "cliffs", "cliffs_e", "cliffs_s", "cliffs_w")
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
def patch(name, mat, seed, blades, radius, height, rgb, droop=0.0):  # droop: all lean toward +Z and hang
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
        if droop:
            lean, d = r.uniform(0.7, 1.5), np.array([math.sin(r.normal(0, 0.6)), 0, 1.0])
        root, col, b = np.array([x, -0.035, z]), r.uniform(0.03, 0.97), len(pos)
        mid, tip = root + d * h * lean * 0.35 + [0, h * 0.62 + 0.02, 0], root + d * h * lean + [0, h * (1 - 0.95 * droop) + 0.03, 0]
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
class Surface:  # nearest point on the terrain's triangles, and the heights under a point
    def __init__(self, tri):
        self.tri = tri
        n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        self.area = np.linalg.norm(n, axis=1) / 2
        self.n = n / np.maximum(self.area * 2, 1e-12)[:, None]
        side = np.linalg.norm(np.roll(tri, -1, 1) - tri, axis=2).max(1)
        pts, own = [], []
        for k in range(1, 24):  # triangles need k x k samples to be found from everywhere near them
            t = np.flatnonzero(np.clip(np.ceil(side / 0.45), 1, 23) == k)
            if len(t):
                w = np.array([(i + 1 / 3, j + 1 / 3) for i in range(k) for j in range(k - i)]) / k
                w = np.concatenate([w, [[0, 0], [1, 0], [0, 1]]])
                p = tri[t, None, 0] + w[None, :, :1] * (tri[t, 1] - tri[t, 0])[:, None] + w[None, :, 1:] * (tri[t, 2] - tri[t, 0])[:, None]
                pts.append(p.reshape(-1, 3))
                own.append(np.repeat(t, len(w)))
        self.own, self.tree = np.concatenate(own), cKDTree(np.concatenate(pts))
        self.cells = {}
        lo, hi = np.floor(tri.min(1)).astype(int), np.floor(tri.max(1)).astype(int)
        for i in np.flatnonzero(np.abs(self.n[:, 1]) > 0.05):
            for x in range(lo[i, 0], hi[i, 0] + 1):
                for z in range(lo[i, 2], hi[i, 2] + 1):
                    self.cells.setdefault((x, z), []).append(i)

    def nearest(self, q):
        _, hit = self.tree.query(q, k=10)
        t = self.own[hit]
        P = np.repeat(q[:, None], t.shape[1], 1)
        A, B, C = self.tri[t, 0], self.tri[t, 1], self.tri[t, 2]
        best = None
        for a, b in ((A, B), (B, C), (C, A)):
            d = b - a
            u = np.clip(((P - a) * d).sum(-1) / np.maximum((d * d).sum(-1), 1e-12), 0, 1)[..., None]
            c = a + d * u
            e = ((P - c) ** 2).sum(-1)
            best = (c, e) if best is None else (np.where((e < best[1])[..., None], c, best[0]), np.minimum(e, best[1]))
        n = self.n[t]
        c = P - ((P - A) * n).sum(-1)[..., None] * n
        inside = np.ones(t.shape, bool)
        for a, b in ((A, B), (B, C), (C, A)):
            inside &= (np.cross(b - a, c - a) * n).sum(-1) >= 0
        e = ((P - c) ** 2).sum(-1)
        c, e = np.where(inside[..., None], c, best[0]), np.where(inside, e, best[1])
        k = e.argmin(1)
        r = np.arange(len(q))
        return c[r, k], self.n[t[r, k]]

    def height(self, x, z, y):  # of the surface nearest to height y, or None
        best = None
        for i in self.cells.get((math.floor(x), math.floor(z)), ()):
            a, b, c = self.tri[i]
            det = (b[2] - c[2]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[2] - c[2])
            if abs(det) < 1e-9:
                continue
            u = ((b[2] - c[2]) * (x - c[0]) + (c[0] - b[0]) * (z - c[2])) / det
            v = ((c[2] - a[2]) * (x - c[0]) + (a[0] - c[0]) * (z - c[2])) / det
            if min(u, v, 1 - u - v) > -1e-4:
                h = u * a[1] + v * b[1] + (1 - u - v) * c[1]
                if best is None or abs(h - y) < abs(best - y):
                    best = h
        return best


def borders(tri, inside):  # directed (start, end): the turf triangle's own winding, so runs join head to tail
    key = lambda p: (round(p[0], 3), round(p[1], 3), round(p[2], 3))
    seen, segs = {}, []
    for t, a in zip(tri, inside):
        k = [key(p) for p in t]
        for i in range(3):
            seen.setdefault(frozenset((k[i], k[(i + 1) % 3])), []).append((a, t[i], t[(i + 1) % 3]))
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
        if len(line) > 1 and np.linalg.norm(np.diff(np.array(line), axis=0), axis=1).sum() > 1.2:
            out.append(np.array(line))
    return out


def even(line, step):  # the same line in even steps
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
    t = np.linspace(0, s[-1], max(3, int(round(s[-1] / step)) + 1))
    return np.stack([np.interp(t, s, line[:, k]) for k in range(3)], 1)


def fringe(tri, inside, surf, strip_u=STRIP_U, lift=0.014, keep=None, step=0.5):
    """Strips that start INSET inside the border and walk outward ON the surface, over rims too. Uphill they stay short."""
    pos, nrm, uv, idx, edge = [], [], [], [], []
    for line in runs(tri, inside):
        closed = np.linalg.norm(line[0] - line[-1]) < 1e-3
        P = even(line, step)
        if keep is not None and not keep(P).any():
            continue
        d = np.diff(P, axis=0)
        d /= np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-9)
        t = np.vstack([d[-1:] if closed else d[:1], d]) + np.vstack([d, d[:1] if closed else d[-1:]])
        t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9)
        base, n = surf.nearest(P)
        out = np.cross(t, n)
        out /= np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-9)
        edge.append(P)

        def march(reach):  # rows of points at the distances REACH * reach
            rows, normals, q, w, nn = [], [], base - out * INSET, out.copy(), n.copy()
            gone = -INSET
            for r in REACH:
                while gone < r - 1e-6:
                    h = min(0.12, r - gone)
                    q, m = surf.nearest(q + w * (h * reach)[:, None])
                    nn = 0.5 * nn + 0.5 * m
                    nn /= np.maximum(np.linalg.norm(nn, axis=1, keepdims=True), 1e-9)
                    w = w - (w * m).sum(1, keepdims=True) * m
                    w /= np.maximum(np.linalg.norm(w, axis=1, keepdims=True), 1e-9)
                    gone += h
                rows.append(q + nn * lift)
                normals.append(nn)
            return np.stack(rows, 1), np.stack(normals, 1)
        rows, _ = march(np.ones(len(P)))
        climb = np.clip((rows[:, -1, 1] - rows[:, 0, 1]) / 0.55, 0, 1)
        for _ in range(3):
            climb = np.maximum(climb, 0.8 * np.maximum(np.roll(climb, 1), np.roll(climb, -1)))
        rows, normals = march(1 - 0.72 * climb)
        s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
        b, m = len(pos), len(REACH)
        for k in range(len(P)):
            pos += list(rows[k])
            nrm += list(normals[k])
            uv += [(s[k] / strip_u, (r + INSET) / STRIP_V * 0.99) for r in REACH]
            if k:
                for q in range(m - 1):
                    i0, i1 = b + (k - 1) * m + q, b + k * m + q
                    if max(np.linalg.norm(pos[i0 + 1] - pos[i1 + 1]), np.linalg.norm(pos[i0] - pos[i1])) < step * 2.6:
                        idx += [(i0, i1, i0 + 1), (i1, i1 + 1, i0 + 1)]
    pos, idx, nrm = np.array(pos), np.array(idx), np.array(nrm)
    f = np.cross(pos[idx[:, 1]] - pos[idx[:, 0]], pos[idx[:, 2]] - pos[idx[:, 0]])
    flip = (f * nrm[idx[:, 0]]).sum(1) < 0
    idx[flip] = idx[flip][:, ::-1]
    print(f"edge strips: {sum(np.linalg.norm(np.diff(p, axis=0), axis=1).sum() for p in edge):.0f} m")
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
                    (412.5, 424.5, 0.8, 3.2),       # the rail cart's ramp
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


def lies_flat(surf, x, y, z, radius):  # how far the ground under a round patch strays from its middle
    worst = 0.0
    for k in range(8):
        h = surf.height(x + radius * math.cos(k * 0.785), z + radius * math.sin(k * 0.785), y)
        if h is None:
            return 9.0
        worst = max(worst, abs(h - y))
    return worst


def scatter(tri, mat, edge, rims, surf):
    r, rects, rows, taken = np.random.default_rng(17), keep_out(), [], {}
    n, area = surf.n, surf.area
    kind = np.where(np.isin(mat, TURF), 1, np.where(np.isin(mat, DRY), 2, 0))
    seen = (kind > 0) & (n[:, 1] > 0.80) & (tri[:, :, 1].mean(1) > -3.5) & (tri[:, :, 1].mean(1) < 6.6)
    pick = r.choice(len(tri), 11000, p=np.where(seen, area, 0) / np.where(seen, area, 0).sum())
    a, b = r.random((2, len(pick)))
    fold = a + b > 1
    a, b = np.where(fold, 1 - a, a), np.where(fold, 1 - b, b)
    P = tri[pick, 0] + a[:, None] * (tri[pick, 1] - tri[pick, 0]) + b[:, None] * (tri[pick, 2] - tri[pick, 0])
    d, _ = cKDTree(edge).query(P)
    small = 0

    def free(x, z, y, gap):
        c = (int(x // 1.2), int(z // 1.2))
        if any(math.hypot(x - q[0], z - q[1]) < gap and abs(y - q[2]) < 1 for i in (-1, 0, 1) for j in (-1, 0, 1) for q in taken.get((c[0] + i, c[1] + j), ())):
            return False
        taken.setdefault(c, []).append((x, z, y))
        return True
    for p, k, dd in zip(P, kind[pick], d):
        x, y, z = p[0] + OX, p[1], p[2]
        want = 0.95 if dd < 1.3 else (0.9 if noise(x, z, 6.5, 1) > 0.60 else 0.10)  # edges and meadows; short turf between
        if k == 2:
            want *= 0.45
        gap = 0.75 if dd < 1.3 else 1.0
        if r.random() > want or any(x0 - 0.75 < x < x1 + 0.75 and z0 - 0.75 < z < z1 + 0.75 for x0, x1, z0, z1 in rects):
            continue
        s = r.uniform(0.75, 1.25) if dd < 1.3 else r.uniform(0.9, 1.5)
        for s in (s, 0.75):  # a patch is a flat thing 1.8 m across: only where the ground is as flat
            if lies_flat(surf, p[0], y, z, 0.85 * s) < 0.09:
                if free(x, z, y, gap):
                    rows.append((x, y, z, r.integers(0, 360), s, (k, int(r.integers(0, 3 if k == 1 else 2)))))
                break
        else:  # near a rim or on a slope: a narrow tuft
            if lies_flat(surf, p[0], y, z, 0.16) < 0.16 and free(x, z, y, 0.5):
                rows.append((x, y - 0.03, z, r.integers(0, 360), r.uniform(0.8, 1.3), (3, int(r.integers(0, 2)))))
                small += 1
    # tufts leaning out over the ravine's rim, between the turf and the drop
    for (x, y, z), yaw in rims:
        if r.random() < 0.8 and free(x + OX, z, y, 0.42):
            rows.append((x + OX, y - 0.04, z, int(yaw + r.uniform(-25, 25)) % 360, r.uniform(0.75, 1.35), (3, int(r.integers(0, 2)))))
            small += 1
    # roots that hang out of the bank, ferns and bushes on its edge
    last = {}
    for (x, y, z), yaw in rims:
        a = math.radians(yaw)
        if all(math.hypot(x - q[0], z - q[1]) > q[2] for q in last.get("roots", [])) and not (x + OX < 380 and x + OX > 364 and abs(z + 22) < 4):
            last.setdefault("roots", []).append((x, z, r.uniform(2.2, 5.5)))
            rows.append((x + OX - math.sin(a) * 0.05, y - r.uniform(0.18, 0.42), z - math.cos(a) * 0.05, int(yaw) % 360, r.uniform(0.8, 1.5), (4, int(r.integers(0, 2)))))
        if all(math.hypot(x - q[0], z - q[1]) > q[2] for q in last.get("green", [])) and abs(z + 25) > 9:
            last.setdefault("green", []).append((x, z, r.uniform(3.5, 9.0)))
            back = r.uniform(0.5, 1.1)
            h = surf.height(x - math.sin(a) * back, z - math.cos(a) * back, y)
            if h is not None:
                rows.append((x + OX - math.sin(a) * back, h - 0.05, z - math.cos(a) * back, int(r.integers(0, 360)), r.uniform(0.7, 1.15), (5, int(r.integers(0, 4)))))
    names = {(4, 0): "srf_roots_a", (4, 1): "srf_roots_b", (5, 0): "srf_plant_flat", (5, 1): "srf_grass_leafs", (5, 2): "srf_bush_a", (5, 3): "srf_bush_large",
             (1, 0): "srf_grass_patch_a", (1, 1): "srf_grass_patch_b", (1, 2): "srf_grass_patch_c", (2, 0): "srf_grass_dry_a", (2, 1): "srf_grass_dry_b",
             (3, 0): "srf_grass_rim_a", (3, 1): "srf_grass_rim_b"}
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
    print("patches placed:", len(rows), "of them narrow tufts:", small)


def rim_points(tri, mat, surf):  # where turf ends at the ravine: points and the yaw that leans them over it
    out = []
    for line in runs(tri, np.isin(mat, TURF + DRY)):
        P = even(line, 0.55)
        t = np.gradient(P, axis=0)
        t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9)
        for p, d in zip(P, t):
            o = np.array([-d[2], 0, d[0]])
            q = p + o * 0.9
            h = surf.height(q[0], q[2], p[1])
            if abs(p[0] + OX - 372) < 12 and -2.5 < p[1] < 0.7 and (h is None or h < p[1] - 1.0):
                b = p - o * 0.12
                out.append((b, math.degrees(math.atan2(o[0], o[2]))))
    return out


def main():
    blade_colours()
    fringe_texture()
    for i, n in enumerate("abc"):
        patch(f"srf_grass_patch_{n}", "grass_blade", 40 + i, 150, 0.9, (0.20, 0.26, 0.16)[i], (0.12, 0.17, 0.05))
    for i, n in enumerate("ab"):
        patch(f"srf_grass_dry_{n}", "grass_blade_dry", 50 + i, 90, 0.9, (0.24, 0.32)[i], (0.30, 0.25, 0.13))
        patch(f"srf_grass_rim_{n}", "grass_blade", 60 + i, 46, 0.24, (0.24, 0.30)[i], (0.12, 0.17, 0.05), droop=1.0)
    parts = [read_glb(MODELS + f"srf_terr_{p}.glb") for p in PIECES]
    tri, mat = np.concatenate([p[0] for p in parts]), np.concatenate([p[1] for p in parts])
    surf = Surface(tri)
    low = lambda P: P[:, 1] < 8.5  # nobody sees the strips on top of the cliffs
    turf, earth = np.isin(mat, TURF + DRY), np.isin(mat, TURF + DRY + EARTH)
    P, N, UV, I, edge = fringe(tri, turf, surf, keep=low, lift=0.018)
    P2, N2, UV2, I2, _ = fringe(tri[turf], np.isin(mat[turf], TURF), surf, keep=low, lift=0.012, step=0.8)  # green over dry
    P, N, UV, I = np.concatenate([P, P2]), np.concatenate([N, N2]), UV + UV2, np.concatenate([I, I2 + len(P)])
    write_glb("srf_terr_fringe", "grass_fringe", P, N, UV, I, (0.12, 0.16, 0.04), mask=True)
    soil_fringe_texture()
    P, N, UV, I, _ = fringe(tri, earth, surf, 5.0, keep=lambda P: P[:, 1] < 7.0)
    write_glb("srf_terr_fringe_soil", "soil_fringe", P, N, UV, I, (0.12, 0.08, 0.05), mask=True)
    scatter(tri, mat, edge, rim_points(tri, mat, surf), surf)


if __name__ == "__main__":
    main()
