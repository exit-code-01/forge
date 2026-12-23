"""The map sheets: thin lines, as a drone would draw what it has flown over (project-authored, CC0).

Run from anywhere:   python tools/gen_maps.py [--preview out_dir]
Writes assets/maps/{vault,valley,dam,lands}.map. Plain text, one item per line:

    sheet valley
    bounds x0 z0 x1 z1        world metres; north is -z, up on the sheet
    turn 0 | 90               90: world -z runs to the right and world x down
    cell 6                    metres per fog cell
    line <kind> x z x z ...   one polyline; kinds: contour contour5 cliff water wall rail path cable frame
    text x z size words...    x z is the middle of the words; size 1..3

The rock comes from the top surface of the terrain models (srf_terr_*, spl_terr_*), the buildings from the
boxes in the scripts. The Vault's walls are copied from scene.lua (keep them in step with it).
"""
import json
import math
import os
import re
import struct
import sys

import contourpy
import numpy as np
from scipy import ndimage

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_terrain as gt  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
MODELS = os.path.join(ROOT, "assets", "models")
SCRIPTS = os.path.join(ROOT, "assets", "scripts")
OUT = os.path.join(ROOT, "assets", "maps")
RES = 0.25  # metres per sample of the height maps


def script(name):
    with open(os.path.join(SCRIPTS, name), encoding="utf-8") as f:
        return f.read()


# ---- lines ------------------------------------------------------------------------------------
def simplify(p, eps):
    """Douglas-Peucker."""
    p = np.asarray(p, float)
    if len(p) < 3:
        return p
    if np.hypot(*(p[0] - p[-1])) < 1e-6:  # a ring: cut it at its far point
        k = int(np.argmax(np.hypot(*(p - p[0]).T)))
        if 0 < k < len(p) - 1:
            return np.vstack([simplify(p[:k + 1], eps)[:-1], simplify(p[k:], eps)])
    keep = np.zeros(len(p), bool)
    keep[0] = keep[-1] = True
    todo = [(0, len(p) - 1)]
    while todo:
        a, b = todo.pop()
        if b - a < 2:
            continue
        d, s = p[b] - p[a], p[a + 1:b] - p[a]
        n = math.hypot(*d)
        t = np.clip(s @ d / (n * n), 0, 1) if n else np.zeros(len(s))
        dist = np.hypot(*(s - np.outer(t, d)).T)
        k = int(np.argmax(dist))
        if dist[k] > eps:
            keep[a + 1 + k] = True
            todo += [(a, a + 1 + k), (a + 1 + k, b)]
    return p[keep]


def length(p):
    return float(np.hypot(*np.diff(p, axis=0).T).sum()) if len(p) > 1 else 0.0


class Sheet:
    def __init__(self, name, bounds, turn=0, cell=6):
        self.name, self.bounds, self.turn, self.cell = name, bounds, turn, cell
        self.lines, self.texts = [], []

    def line(self, kind, pts, eps=0.12, minlen=0.0):
        p = simplify(pts, eps)
        if len(p) > 1 and length(p) >= max(minlen, 0.05):
            self.lines.append((kind, p))

    def clip_line(self, kind, pts, **kw):
        """A line cut off at the sheet's edges."""
        x0, z0, x1, z1 = self.bounds
        inside = lambda q: x0 <= q[0] <= x1 and z0 <= q[1] <= z1
        fine = []
        for a, b in zip(pts, pts[1:]):
            a, b = np.array(a, float), np.array(b, float)
            n = max(1, int(np.hypot(*(b - a)) / 0.25))
            fine += [a + (b - a) * k / n for k in range(n)]
        fine.append(np.array(pts[-1], float))
        run = []
        for q in fine + [None]:
            if q is not None and inside(q):
                run.append(q)
            else:
                if len(run) > 1:
                    self.line(kind, run, **kw)
                run = []

    def dashed(self, pts, on=1.2, off=0.8, kind="path"):
        """A trodden way: short strokes."""
        p = np.asarray(pts, float)
        acc = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
        at = lambda s: np.array([np.interp(s, acc, p[:, 0]), np.interp(s, acc, p[:, 1])])
        for s in np.arange(0, acc[-1], on + off):
            e = min(s + on, acc[-1])
            corners = [p[i] for i in range(len(p)) if s < acc[i] < e]
            self.line(kind, [at(s), *corners, at(e)], eps=0.01, minlen=0.4)

    def box(self, x0, x1, z0, z1, kind="wall"):
        self.line(kind, [(x0, z0), (x1, z0), (x1, z1), (x0, z1), (x0, z0)], eps=0.01)

    def turned(self, cx, cz, w, d, deg, kind="wall"):
        a = math.radians(deg)
        c, s = math.cos(a), math.sin(a)
        q = [(cx + c * x + s * z, cz - s * x + c * z) for x, z in ((-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2))]
        self.line(kind, q + q[:1], eps=0.01)

    def circle(self, x, z, r, kind="wall", n=16, a0=0.0, a1=360.0):
        self.line(kind, [(x + r * math.cos(math.radians(a0 + (a1 - a0) * k / n)), z + r * math.sin(math.radians(a0 + (a1 - a0) * k / n))) for k in range(n + 1)], eps=0.01)

    def text(self, x, z, size, words):
        self.texts.append((x, z, size, words))

    def write(self):
        num = lambda v: ("%.2f" % v).rstrip("0").rstrip(".").replace("-0", "-0") if abs(v) > 0.004 else "0"
        out = ["sheet " + self.name, "bounds " + " ".join(num(v) for v in self.bounds), "turn %d" % self.turn, "cell %g" % self.cell]
        out += ["line %s %s" % (k, " ".join(num(v) for q in p for v in q)) for k, p in self.lines]
        out += ["text %s %s %d %s" % (num(x), num(z), s, w) for x, z, s, w in self.texts]
        os.makedirs(OUT, exist_ok=True)
        path = os.path.join(OUT, self.name + ".map")
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(out) + "\n")
        pts = sum(len(p) for _, p in self.lines)
        print("%-7s %4d lines %6d points %6.1f KB" % (self.name, len(self.lines), pts, os.path.getsize(path) / 1024))


# ---- heights from the terrain models ----------------------------------------------------------
def glb_triangles(path):
    with open(path, "rb") as f:
        d = f.read()
    n = struct.unpack_from("<I", d, 12)[0]
    g = json.loads(d[20:20 + n])
    blob = d[28 + n:]

    def read(i):
        a = g["accessors"][i]
        v = g["bufferViews"][a["bufferView"]]
        kind = {5126: np.float32, 5125: np.uint32, 5123: np.uint16}[a["componentType"]]
        width = {"SCALAR": 1, "VEC3": 3}[a["type"]]
        assert v.get("byteStride", 0) in (0, width * kind().itemsize), path
        return np.frombuffer(blob, kind, a["count"] * width, v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, width)
    assert not any(k in node for node in g["nodes"] for k in ("matrix", "rotation", "translation", "scale")), path
    return np.concatenate([read(p["attributes"]["POSITION"])[read(p["indices"]).ravel()].reshape(-1, 3, 3)
                           for m in g["meshes"] for p in m["primitives"]])


class Ground:
    """The highest surface over every (x, z) of the sheet, and contours of it."""

    def __init__(self, files, ox, bounds):
        x0, z0, x1, z1 = bounds
        self.x = np.arange(x0 - 1, x1 + 1 + RES / 2, RES)
        self.z = np.arange(z0 - 1, z1 + 1 + RES / 2, RES)
        h = np.full((len(self.z), len(self.x)), -99.0, np.float32)
        for name in files:
            t = glb_triangles(os.path.join(MODELS, name + ".glb")).astype(np.float64) + (ox, 0, 0)
            xz = t[:, :, [0, 2]]
            side = np.max([np.hypot(*(xz[:, a] - xz[:, b]).T) for a, b in ((0, 1), (1, 2), (2, 0))], axis=0)
            steps = np.clip(np.ceil(side / (RES * 0.6)).astype(int), 1, 64)
            for s in np.unique(steps):
                u, v = np.meshgrid(np.arange(s + 1) / s, np.arange(s + 1) / s)
                k = u + v <= 1 + 1e-9
                w = np.stack([1 - u[k] - v[k], u[k], v[k]], 1)
                tri = t[steps == s]
                for i in range(0, len(tri), 20000):
                    p = np.einsum("ab,tbc->tac", w, tri[i:i + 20000]).reshape(-1, 3)
                    ix = np.rint((p[:, 0] - self.x[0]) / RES).astype(int)
                    iz = np.rint((p[:, 2] - self.z[0]) / RES).astype(int)
                    ok = (ix >= 0) & (ix < len(self.x)) & (iz >= 0) & (iz < len(self.z))
                    np.maximum.at(h, (iz[ok], ix[ok]), p[ok, 1].astype(np.float32))
        holes = h < -90
        if holes.any():  # pinholes and places without rock: from the nearest sample
            idx = ndimage.distance_transform_edt(holes, return_distances=False, return_indices=True)
            h = h[tuple(idx)]
        self.raw = h
        self.h = ndimage.gaussian_filter(ndimage.median_filter(h, 5), 1.6)

    def contours(self, field, level, mask=None):
        """Polylines of field == level, cut where mask is false."""
        for p in contourpy.contour_generator(self.x, self.z, field, line_type="Separate").lines(level):
            if mask is None:
                yield p
                continue
            ix = np.clip(np.rint((p[:, 0] - self.x[0]) / RES).astype(int), 0, len(self.x) - 1)
            iz = np.clip(np.rint((p[:, 1] - self.z[0]) / RES).astype(int), 0, len(self.z) - 1)
            ok = mask[iz, ix]
            run = []
            for q, o in zip(p, ok):
                if o:
                    run.append(q)
                else:
                    if len(run) > 1:
                        yield np.array(run)
                    run = []
            if len(run) > 1:
                yield np.array(run)

    def steep(self, deg=60.0, grow=2):
        base = ndimage.gaussian_filter(self.raw, 1.0)
        gz, gx = np.gradient(base, RES)
        s = np.hypot(gx, gz) > math.tan(math.radians(deg))
        s = ndimage.binary_closing(s, iterations=3)
        lab, n = ndimage.label(s)
        if n:  # crumbs of rock are not cliffs
            size = ndimage.sum_labels(np.ones_like(lab), lab, np.arange(1, n + 1))
            s = np.concatenate([[False], size * RES * RES > 3.0])[lab]
        return s, ndimage.binary_dilation(s, iterations=grow)


def cliffs(sh, g, steep, near, eps=0.05, minlen=4.0, tick=2.6, where=None):
    """A cliff is one line along its upper edge with short ticks down the face."""
    f = ndimage.gaussian_filter(steep.astype(np.float32), 1.4)
    low = ndimage.minimum_filter(g.h, 9)
    high = ndimage.maximum_filter(g.h, 9)
    top = g.h > (low + high) / 2  # the half of the steep band's rim that lies above
    if where is not None:
        top &= where
    for p in g.contours(f, 0.5, top):
        q = simplify(p, eps)
        if length(q) < minlen:
            continue
        sh.lines.append(("cliff", q))
        seg = np.hypot(*np.diff(q, axis=0).T)
        acc = np.concatenate([[0], np.cumsum(seg)])
        for s in np.arange(tick * 0.6, acc[-1] - 0.4, tick):
            i = min(int(np.searchsorted(acc, s, "right")) - 1, len(seg) - 1)
            if seg[i] < 1e-6:
                continue
            at = q[i] + (q[i + 1] - q[i]) * (s - acc[i]) / seg[i]
            d = (q[i + 1] - q[i]) / seg[i]
            n = np.array([-d[1], d[0]])
            h = lambda c: g.h[int(np.clip((c[1] - g.z[0]) / RES, 0, len(g.z) - 1)), int(np.clip((c[0] - g.x[0]) / RES, 0, len(g.x) - 1))]
            if h(at + n * 1.0) > h(at - n * 1.0):
                n = -n
            if h(at - n * 0.8) - h(at + n * 0.8) > 0.8:
                sh.lines.append(("cliff", np.array([at, at + n * 0.7])))


def contour_set(sh, g, levels, mask, minlen=5.0, eps=0.12):
    for level in levels:
        kind = "contour5" if int(level) % 5 == 0 else "contour"
        for p in g.contours(g.h, level, mask):
            sh.line(kind, p, eps=eps, minlen=minlen)


# ---- boxes from the scripts -------------------------------------------------------------------
NUM = r"\s*(-?\d+(?:\.\d+)?)\s*"


def blocks(text):
    """name -> (x0, x1, y0, y1, z0, z1) of every blk(...) written with plain numbers."""
    return {m[1]: tuple(float(v) for v in m.groups()[1:]) for m in re.finditer(r'blk\("([^"]+)",' + ",".join([NUM] * 6) + r"[,)]", text)}


def valley():
    sh = Sheet("valley", (333, -67, 467, 67))
    g = Ground(["srf_terr_" + n for n in ("ground", "ravine", "outcrops", "ramps", "cliffs", "cliffs_e", "cliffs_s", "cliffs_w")], 400.0, sh.bounds)
    zz, xx = np.meshgrid(g.z, g.x, indexing="ij")
    steep, near = g.steep(58.0, 2)
    # what lies inside the cliff ring: the walkable valley; behind it the drone saw only the rim
    inside = (np.maximum(np.abs(xx - 400) - 45, 0) == 0) & (np.abs(zz) < 45)
    low = g.h < 7.6
    lab, _ = ndimage.label(ndimage.binary_opening(low & ~near & inside, iterations=2))
    floor = lab == lab[int((14 - g.z[0]) / RES), int((400 - g.x[0]) / RES)]
    reach = ndimage.distance_transform_edt(~floor) * RES
    built = ((xx > 395.4) & (xx < 404.6) & (zz > 31.4) & (zz < 41.6)) | ((xx > 414.5) & (xx < 425.0) & (zz > -0.6) & (zz < 4.6))
    for x0, x1, z0, z1, *_ in gt.STEPS + gt.RAMPS:  # drawn as themselves
        built |= (xx > x0 - 0.3) & (xx < x1 + 0.3) & (zz > z0 - 0.3) & (zz < z1 + 0.3)
    open_ = ~near & ~built
    valleymask = open_ & (reach < 9.0)
    contour_set(sh, g, [1, 2, 3, 4, 5, 6], valleymask & (g.h > -0.5), minlen=4.0, eps=0.035)
    contour_set(sh, g, [-12, -8, -4], (xx > 355) & (xx < 395) & ~near, minlen=6.0)
    ring = reach < 16.0  # the rock that hems the valley in, and a little of what is on top of it
    contour_set(sh, g, [7, 8, 9, 10, 12, 14, 15, 17, 20], open_ & ~floor & (reach < 20.0), minlen=7.0, eps=0.045)
    zs = np.arange(-46.0, 46.5, 0.5)  # the stream at the bottom of the ravine
    c, _ = gt.centre_line(zs)
    sh.line("water", list(zip(c, zs)), eps=0.04)
    cliffs(sh, g, steep, near, where=ring & ~built, eps=0.045)

    # ---- what was built
    b = blocks(script("surface.lua"))
    head = [(398.0, 31.8), (395.8, 31.8), (395.8, 41.2), (404.2, 41.2), (404.2, 31.8), (402.0, 31.8)]
    sh.line("wall", head, eps=0.01)
    sh.box(398.9, 401.1, 34.4, 38.6)  # the lift's pit
    for name, (x0, x1, y0, y1, z0, z1) in b.items():
        if name.startswith("Srf Fence") or name.startswith("Srf Arc Fence"):
            if x1 - x0 > z1 - z0:
                sh.line("wall", [(x0, (z0 + z1) / 2), (x1, (z0 + z1) / 2)])
            else:
                sh.line("wall", [((x0 + x1) / 2, z0), ((x0 + x1) / 2, z1)])
    for name in ("Srf Gate Post W", "Srf Gate Post E", "Srf Junction", "Srf Hopper"):
        x0, x1, _, _, z0, z1 = b[name]
        sh.box(x0, x1, z0, z1)
    sh.line("wall", [(398.4, 9), (401.6, 9)])  # the gate
    # the shed on the ledge, its door to the west
    sh.line("wall", [(438, -23.8), (438, -26), (443, -26), (443, -20), (438, -20), (438, -22.2)], eps=0.01)
    # the tower: four legs, braced
    sh.box(398.2, 401.8, -4.8, -1.2)
    sh.line("wall", [(398.2, -4.8), (401.8, -1.2)])
    sh.line("wall", [(401.8, -4.8), (398.2, -1.2)])
    sh.circle(400, -3, 0.7)
    sh.box(399.3, 400.7, 1.1, 1.9)  # the transmitter
    sh.box(404.4, 407.6, 10.1, 10.45)  # the bench
    sh.line("wall", [(388.6, 17.4), (388.6, 14.2), (391.8, 14.2), (391.8, 17.4)], eps=0.01)  # the tent, open to the east
    sh.line("wall", [(388.6, 14.2), (390.2, 15.8), (388.6, 17.4)], eps=0.01)
    for x0, x1, z0, z1 in ((392.25, 392.95, 15.25, 15.95), (392.95, 393.45, 16.25, 16.75)):
        sh.box(x0, x1, z0, z1)
    for z in (-23.0, ):  # the bridge's seats, and the two halves lying on the far bank
        sh.box(364.4, 366.0, -24.0, -20.0)
        sh.box(378.0, 379.4, -24.0, -20.0)
    sh.line("path", [(366, -22), (378, -22)])
    sh.circle(360.0, -30.0, 0.9)  # the pad on the mesa
    # the ore belt and the arc yard
    sh.box(425.45, 426.55, 19.0, 31.0)
    for z in np.arange(20.5, 30, 1.5):
        sh.line("wall", [(425.45, z), (426.0, z - 0.6), (426.55, z)], eps=0.01)
    sh.box(422.9, 424.1, 15.4, 16.6)
    for c in ((424.8, 7.2), (432.0, 7.2), (432.0, 31.6), (424.8, 27.0)):
        sh.circle(*c, 0.45, n=10)
    for z in (6.0, 33.0):  # the yard's live floor: a zigzag along both fences
        sh.line("wall", [(424.6 + k * 0.7, z + (0.5 if z < 20 else -0.5) * (1 + k % 2)) for k in range(12)], eps=0.01)
    sh.box(429.8, 432.2, -44.1, -43.2)  # the bell
    for x0, x1, z0, z1, _ in gt.STEPS:  # the ledges up to the lookout
        sh.box(x0, x1, z0, z1, "contour5")
    for x0, x1, z0, z1, rise in gt.RAMPS:  # the earth ramps: rungs, closer toward the top
        sh.line("contour5", [(x0, z0), (x1, z0)])
        sh.line("contour5", [(x0, z1), (x1, z1)])
        for k in range(1, 9):
            x = x0 + (x1 - x0) * (k / 9) ** 0.8
            sh.line("contour", [(x, z0 + 0.25), (x, z1 - 0.25)])
    # ---- cables: the feeds and the signal lines
    text = script("surface_lines.lua")
    feeds, signals = text.split("signals")
    for part in feeds.split("cabinet =")[1:]:
        q = [(float(m[1]), float(m[2])) for m in re.finditer(r"\{" + NUM + r",\s*-?[\d.]+\s*," + NUM + ",", part)]
        sh.line("cable", q + [(406.0, 10.3)], eps=0.05)
        sh.box(q[0][0] - 0.5, q[0][0] + 0.5, q[0][1] - 0.5, q[0][1] + 0.5)
    for row in re.findall(r"(\w+) = \{((?:\s*\{[^}]*\},)+)\s*\}", signals):
        sh.line("cable", [(float(m[1]), float(m[2])) for m in re.finditer(r"\{" + NUM + r",\s*-?[\d.]+\s*," + NUM, row[1])], eps=0.05)
    # ---- the rail to the portal (spillway.lua: CART, RAIL)
    sh.line("rail", [(404.5, 2.0), (424.0, 2.0)])
    for x in np.arange(405.5, 424, 1.6):
        sh.line("rail", [(x, 1.45), (x, 2.55)])
    sh.line("wall", [(415.0, -0.1), (424.0, -0.1), (424.0, 4.1), (415.0, 4.1)], eps=0.01)  # the cut and its portal
    # ---- the trodden paths (gen_terrain.py: PATHS)
    for p in gt.PATHS:
        sh.dashed(p)
    for x, z, s, w in ((400, -9.0 - 3.0, 2, "RELAY"), (400, 44.0, 2, "HEAD-HOUSE"), (372, 6.0, 2, "THE RAVINE"), (440.5, -31.0, 2, "NORTH LEDGE"),
                       (429, 38.0, 2, "ORE BELT"), (390, 20.5, 1, "CAMP"), (362, -38.0, 1, "THE MESA"), (419, 4.8, 1, "TUNNEL")):
        sh.text(x, z, s, w)
    return sh


def lake_line(z):  # tools/gen_dam_rock.py
    sstep = lambda t: (lambda c: c * c * (3 - 2 * c))(np.clip(t, 0, 1))
    t = np.clip(-37.0 - z, 0, None)
    return 811.0 - 13.0 * sstep(t / 45) + 16.0 * sstep((t - 55) / 60), 53.0 - 23.0 * sstep(t / 50) + 6.0 * np.sin(t / 19.0) * sstep(t / 30) - 10.0 * sstep((t - 80) / 40)


def dam():
    sh = Sheet("dam", (740, -190, 872, 62))
    g = Ground(["spl_terr_" + n for n in ("ground", "gorge", "south", "west", "east", "abut_w", "abut_e", "lake_w", "lake_e")], 800.0, sh.bounds)
    zz, xx = np.meshgrid(g.z, g.x, indexing="ij")
    steep, near = g.steep(60.0, 2)
    built = ((xx > 758) & (xx < 842) & (zz > -37.5) & (zz < -5.5)) | ((xx > 757) & (xx < 809) & (zz > 29.3) & (zz < 33.7))
    c, w = lake_line(zz)  # north of the dam the bed lies just under the surface and ripples through it: smoothed, and
    smooth = ndimage.gaussian_filter(g.h, 7)  # inside the generator's own shore, the lake is one piece
    lake = (zz < -37.0) & (np.abs(xx - c) < w + 4.0) & (smooth < 9.7)
    lake = ndimage.binary_fill_holes(ndimage.binary_opening(lake, iterations=4))
    lab, _ = ndimage.label(lake)
    lake = lab == lab[int((-60 - g.z[0]) / RES), int((808 - g.x[0]) / RES)]
    shore = ndimage.distance_transform_edt(~lake) * RES
    walk = (zz > -37.0) & (g.h < 5.0) & ~near
    reach = ndimage.distance_transform_edt(~(walk | lake)) * RES
    free = ~near & ~built & ~lake & (reach < 17.0)
    contour_set(sh, g, [2, 3, 4, 5, 6, 7, 8], free & (zz > -37.0) & (shore > 3.0), minlen=4.5, eps=0.035)
    contour_set(sh, g, [10, 12, 14, 15, 17, 20, 25, 30], free & (shore > 3.0), minlen=8.0, eps=0.045)
    cliffs(sh, g, steep, near, minlen=6.0, tick=3.4, eps=0.045, where=(reach < 9.0) & ~built & (shore > 3.0))
    for p in g.contours(ndimage.gaussian_filter(lake.astype(np.float32), 1.2), 0.5, (zz < -37.6) & (zz > sh.bounds[1] + 0.5)):
        sh.line("water", p, eps=0.08, minlen=12.0)
    for k, z in enumerate(range(-48, -186, -11)):  # a few short waves, so that the lake reads as water
        c, w = lake_line(float(z))
        for side in (-0.45, 0.35):
            x = float(c + w * (side + 0.12 * (k % 2)))
            sh.line("water", [(x + i * 0.8, z + 0.35 * math.sin(i * math.pi / 2)) for i in range(7)], eps=0.01)

    # ---- the dam: an arch (build_dam.py: face, back), broken open between x 822 and 830.5
    sag = lambda x: 2.4 * max(0.0, 1.0 - ((x - 800.0) / 37.0) ** 2)
    front = lambda x: -28.0 - sag(x)
    rear = lambda x: -34.6 - sag(x)
    arc = lambda f, a, b: [(x, f(x)) for x in np.linspace(a, b, max(2, int((b - a) / 2) + 1))]
    hut0, hut1, gap0, gap1 = 803.9, 807.8, 822.0, 830.5
    sh.line("wall", arc(front, 760, gap0), eps=0.06)
    sh.line("wall", arc(front, gap1, 840), eps=0.06)
    for a, b in ((760, hut0), (hut1, gap0), (gap1, 840)):
        sh.line("wall", arc(rear, a, b), eps=0.06)
    for x, lean in ((gap0, 1), (gap1, -1)):  # the broken ends
        a, b = rear(x), front(x)
        sh.line("wall", [(x + lean * dx, a + (b - a) * k / 5) for k, dx in enumerate((0, 0.9, 0.1, 1.1, 0.3, 0))], eps=0.01)
    sh.box(hut0, hut1, rear(805.8) - 2.0, rear(805.8) + 1.45)
    for gx in (774.0, 789.0, 800.0, 811.0):  # the hoist houses
        z = rear(gx) + 0.62
        sh.box(gx - 2.45, gx + 2.45, z - 1.55, z + 0.95)
    sh.line("water", [(822.6, rear(822.6) - 0.5), (824.5, -33.5), (823.6, -30.5), (824.8, -29.4), (828.2, -29.2), (829.4, -31.5), (828.6, -34.0), (829.9, rear(829.9) - 0.5)], eps=0.01)
    # the sluice chamber, the gorge, the turbine hall
    sh.line("wall", [(764, front(764)), (764, -6), (784, -6), (784, front(784))], eps=0.01)
    sh.box(766, 782, -23.9, -9.0, "water")
    sh.line("wall", [(771, -27.7), (777, -27.7)])
    sh.box(772, 776, -12.0, -9.0)
    sh.line("wall", [(794, front(794)), (794, -6)])
    sh.line("wall", [(806, front(806)), (806, -6)])
    sh.line("wall", [(794, -15.2), (806, -15.2)])
    sh.line("water", [(794.6, -14.6), (805.4, -14.6), (805.4, -7.0), (794.6, -7.0), (794.6, -14.6)])
    for z in (-7.75, -10.6, -13.45):  # the docks on their gantries
        sh.box(797.4, 802.6, z - 1.1, z + 1.1)
    sh.line("wall", [(823, -6), (814, -6), (814, front(814))], eps=0.01)
    sh.line("wall", [(827, -6), (840, -6), (840, front(840))], eps=0.01)
    sh.box(818, 834, -23, -11, "water")
    sh.circle(828, -17, 3.6, n=20)
    for k in range(6):
        a = math.radians(60 * k + 15)
        sh.line("wall", [(828 + 0.9 * math.cos(a), -17 + 0.9 * math.sin(a)), (828 + 3.6 * math.cos(a + 0.45), -17 + 3.6 * math.sin(a + 0.45))])
    sh.circle(828, -17, 0.9, n=10)
    sh.line("wall", [(838, -19), (835.15, -19), (835.15, -15), (838, -15)], eps=0.01)  # the cage
    for x, z in ((816.0, -23.8), (836.0, -23.8), (816.0, -9.0), (836.0, -9.0)):
        sh.box(x - 0.46, x + 0.46, z - 0.46, z + 0.46)
    # the crown stairs along the west wall
    sh.line("wall", [(760, -28), (760, -6), (764, -6)], eps=0.01)
    for z in np.arange(-22.5, -6.5, 1.2):
        sh.line("wall", [(760.3, z), (763.7, z)])
    sh.box(760.2, 763.0, -4.4, -0.4)  # the winch
    sh.line("wall", [(840.5, -36), (851, -36.3), (857, -36.6)])  # the terrace's edge over the lake
    sh.line("wall", [(840.5, -26), (840.5, -36)])
    # the camp, the boat, the cut trunk
    sh.turned(818.2, 17.2, 4.4, 3.2, -37)
    sh.circle(816.4, 19.0, 0.45, n=8)
    a = math.radians(24)
    c, s = math.cos(a), math.sin(a)
    hull = [(-2.3, 0), (-1.3, -0.85), (1.2, -0.8), (2.0, -0.55), (2.0, 0.55), (1.2, 0.8), (-1.3, 0.85), (-2.3, 0)]
    sh.line("wall", [(787.4 + c * x + s * z, 14.4 - s * x + c * z) for x, z in hull], eps=0.01)
    sh.box(784.0, 785.3, 26.5, 27.25)
    # the station, the rail and the tunnel's mouth
    sh.line("rail", [(806.8, 31.5), (760, 31.5)])
    for x in np.arange(761.5, 806, 2.2):
        sh.line("rail", [(x, 30.6), (x, 32.4)])
    sh.line("rail", [(760, 31.5), (740, 31.5)])
    sh.line("wall", [(760, 29.2), (760, 33.8)])
    sh.line("wall", [(760, 29.4), (740, 29.4)])
    sh.line("wall", [(760, 33.6), (740, 33.6)])
    sh.box(798.3, 801.7, 30.2, 32.8)
    sh.line("wall", [(807.0, 30.0), (807.0, 33.0)])
    sh.dashed([(800, 29.5), (806, 18), (818, 8), (825, -2), (825, -6)], 1.6, 1.1)
    sh.dashed([(792, 26), (780, 12), (766, -2), (762, -5)], 1.6, 1.1)
    # the pier on the terrace and the cable north from it (ending.lua: ORIGIN, YAW, SUPPORT)
    end = script("ending.lua")
    ox, oz = (float(v) for v in re.search(r"ORIGIN, YAW = vec3\(" + NUM + r",[^,]+," + NUM + r"\)", end).groups())
    yaw = math.radians(float(re.search(r"ORIGIN, YAW = vec3\([^)]*\)," + NUM, end)[1]))
    cy, sy = math.cos(yaw), math.sin(yaw)
    near_ = lambda x, f: (ox + cy * x - sy * f, oz - sy * x - cy * f)
    sh.line("wall", [near_(x, f) for x, f in ((-4.6, -1.5), (-4.6, 6.0), (2.6, 6.0), (2.6, -1.5), (-4.6, -1.5))], eps=0.01)
    sh.clip_line("cable", [near_(-2.97, f) for f in (3.9, 255.0)])
    for f in (42, 92, 142):
        x, z = near_(-2.97, f)
        if z > sh.bounds[1] + 1:
            sh.box(x - 0.9, x + 0.9, z - 0.9, z + 0.9)
    for x, z, s, w in ((782, -41.0, 2, "THE DAM"), (774, -2.5, 1, "SLUICE"), (800, -2.5, 1, "GORGE"), (827, -2.5, 1, "TURBINE HALL"), (822, 22.0, 1, "CAMP"),
                       (800, 37.0, 1, "STATION"), (854, -25.0, 1, "PIER"), (808, -88.0, 3, "THE LAKE")):
        sh.text(x, z, s, w)
    return sh


# ---- the Vault: walls as single lines, doorways as jambs and a thin leaf (scene.lua) ------------
def vault():
    sh = Sheet("vault", (-11, -273, 11, 9), turn=90, cell=4)
    X = -3.0

    def wall(x0, z0, x1, z1, kind="wall"):
        sh.line(kind, [(x0, z0), (x1, z1)], eps=0.01)

    def door(c, z, w=2.2, along="x"):
        half = w / 2
        if along == "x":
            for s in (-1, 1):
                wall(c + s * half, z - 0.45, c + s * half, z + 0.45)
            wall(c - half, z, c + half, z, "frame")
        else:
            for s in (-1, 1):
                wall(c - 0.45, z + s * half, c + 0.45, z + s * half)
            wall(c, z - half, c, z + half, "frame")

    def framed(z, x0, x1, c=0.0):
        wall(x0, z, c - 1.1, z)
        wall(c + 1.1, z, x1, z)
        door(c, z)

    def sides(x0, x1, z0, z1):
        wall(x0, z0, x0, z1)
        wall(x1, z0, x1, z1)

    def room(n, x0, x1, z0, z1):
        sides(x0, x1, z0, z1)
        lx, lz = {9: (3.0, -112.4), 10: (-1.5, -124.0), 17: (x0 + 5.4, z0 - 2.4)}.get(n, (x0 + 1.9, z0 - 1.9))
        sh.text(lx, lz, 2, str(n))

    def cor(c, z0, z1=None):
        sides(c - 1.3, c + 1.3, z0, z0 - 2.0 if z1 is None else z1)

    def hatch(x0, x1, z0, z1, gap=1.1):
        sh.box(x0, x1, z0, z1, "cliff")
        lo, hi = min(z0, z1), max(z0, z1)
        for c in np.arange(x0 + lo + gap, x1 + hi, gap):  # 45 degree strokes x + z = c
            a, b = max(x0, c - hi), min(x1, c - lo)
            if b - a > 0.2:
                wall(a, c - a, b, c - b, "contour")

    def pad(x, z, r=0.7):
        sh.box(x - r, x + r, z - r, z + r, "contour5")

    def glass(x0, z0, x1, z1):
        dx, dz = (0, 0.12) if z0 == z1 else (0.12, 0)
        wall(x0 - dx, z0 - dz, x1 - dx, z1 - dz, "frame")
        wall(x0 + dx, z0 + dz, x1 + dx, z1 + dz, "frame")

    # the room one wakes in: seven tubes
    wall(-7.2, 7.2, 7.2, 7.2)
    sides(-7.2, 7.2, 7.2, -7.2)
    framed(-7.2, -7.2, 7.2)
    for k in range(7):
        sh.circle(-5.4 + 1.8 * k, 4.6, 0.62, "frame", n=12)
    cor(0, -7.4, -9.4)
    z = -9.4
    for n in range(1, 9):
        room(n, -5, 5, z, z - 10)
        framed(z, -5, 5)
        framed(z - 10, -5, 5)
        cor(0, z - 10)
        z -= 12
    for bz in (-26.0, -74.0, -97.0):  # beams
        wall(-4.6, bz, 4.6, bz, "cable")
        for x in (-4.6, 4.6):
            sh.box(x - 0.2, x + 0.2, bz - 0.2, bz + 0.2, "frame")
    glass(-1.1, -44.1, 1.1, -44.1)
    wall(-5, -85, -1.1, -85)
    wall(1.1, -85, 5, -85)
    glass(-1.1, -85, 1.1, -85)
    # 9, the ring
    room(9, -7, 7, -105.4, -119.4)
    framed(-105.4, -7, 7)
    framed(-119.4, -7, 7)
    sh.line("wall", [(7, -110.4), (-2.0, -110.4), (-2.0, -114.4), (7, -114.4)], eps=0.01)
    for gz in (-110.4, -114.4):
        wall(-7, gz, -5.2, gz)
        wall(-3.6, gz, -2.0, gz)
        door(-4.4, gz, 1.6)
    for bz, x1 in ((-108.0, 6.6), (-112.4, -2.2), (-117.0, 6.6)):
        wall(-6.6, bz, x1, bz, "cable")
    cor(0, -119.4)
    # 10, the hub and its three wings
    room(10, -8, 8, -121.4, -137.4)
    framed(-121.4, -8, 8)
    framed(-137.4, -8, 8)
    for s, a, b, c in ((-1, -126.0, -131.0, -128.5), (1, -128.0, -133.0, -130.5)):
        wall(s * 8, a, s * 4, a)
        wall(s * 8, b, s * 4, b)
        wall(s * 4, a, s * 4, c + 0.8)
        wall(s * 4, c - 0.8, s * 4, b)
        door(s * 4, c, 1.6, "z")
    wall(-8, -133.4, -4, -133.4)
    wall(-4, -133.4, -4, -134.3)
    wall(-4, -136.5, -4, -137.4)
    glass(-4, -134.3, -4, -136.5)
    cor(0, -137.4)
    # 11, the range
    room(11, -6, 6, -139.4, -157.4)
    framed(-139.4, -6, 6)
    framed(-157.4, -6, 6)
    wall(-6, -146.0, 1.0, -146.0, "frame")
    for x, bz in ((-3, -149.0), (3.4, -154.0), (-3, -156.3)):
        sh.circle(x, bz, 0.5, "frame", n=10)
    wall(-6, -154.8, -4.1, -154.8)
    glass(-4.1, -154.8, -1.9, -154.8)
    cor(0, -157.4)
    # 12, the errand: a chasm
    room(12, -5, 5, -159.4, -173.4)
    framed(-159.4, -5, 5)
    framed(-173.4, -5, 5)
    hatch(-4.8, 4.8, -169.4, -164.4)
    sh.box(-1.5, 1.5, -173.4, -169.4, "rail")  # the bridge, drawn back
    cor(0, -173.4)
    # 13, pitch and catch: a chasm and a ledge
    room(13, -6, 6, -175.4, -191.4)
    framed(-175.4, -6, 6)
    framed(-191.4, -6, 6)
    hatch(-5.8, 4.1, -186.4, -179.4)
    wall(-6, -186.4, 6, -186.4, "frame")  # the ledge's lip
    for a, b in ((-179.4, -181.4), (-181.4, -183.4), (-183.4, -186.4)):
        sh.box(4.2, 5.8, b, a, "frame")
    pad(-3, -187.3, 0.6)
    pad(2.5, -187.6, 0.9)
    cor(0, -191.4)
    # 14, the duet: a divider with gates on the west side
    room(14, -6, 6, -193.4, -209.4)
    framed(-193.4, -6, 6)
    framed(-209.4, -6, 6, X)
    wall(0, -195.4, 0, -197.7)
    wall(0, -199.1, 0, -201.4)
    glass(0, -201.4, 0, -209.4)
    for gz in (-201.4, -204.9):
        wall(-6, gz, -3.95, gz)
        wall(-2.35, gz, 0, gz)
        door(-3.15, gz, 1.6)
    sh.circle(2.0, -198.4, 0.5, "frame", n=10)
    pad(3.5, -207.4, 0.6)
    cor(X, -209.4, -213.4)
    # 15, the belt
    room(15, X - 6, X + 6, -213.4, -229.4)
    framed(-213.4, X - 6, X + 6, X)
    framed(-229.4, X - 6, X + 6, X)
    wall(-9, -221.4, -4.1, -221.4)
    wall(-1.9, -221.4, 0.4, -221.4)
    wall(1.6, -221.4, 3, -221.4)
    door(X, -221.4)
    sh.box(0.45, 1.55, -226.9, -215.9, "rail")
    for bz in np.arange(-217.0, -226.5, -1.6):
        sh.line("rail", [(0.45, bz), (1.0, bz - 0.6), (1.55, bz)], eps=0.01)
    cor(X, -229.4)
    # 16, the carousel: the molten bed
    room(16, X - 6, X + 6, -231.4, -249.4)
    framed(-231.4, X - 6, X + 6, X)
    framed(-249.4, X - 6, X + 6, X)
    hatch(-8.8, 2.8, -246.0, -236.0, 1.4)
    sh.box(-4.3, -1.7, -238.45, -236.05, "frame")
    cor(X, -249.4)
    # 17, the reactor
    room(17, X - 7, X + 7, -251.4, -267.4)
    framed(-251.4, X - 7, X + 7, X)
    framed(-267.4, X - 7, X + 7, X)
    wall(-7.8, -251.4, -7.8, -252.0)
    wall(-7.8, -254.2, -7.8, -254.8)
    wall(-10, -254.8, -7.8, -254.8)
    glass(-7.8, -252.0, -7.8, -254.2)
    sh.line("cable", [(3.6, -258.0), (-6.0, -258.0), (-6.0, -267.0)])
    sh.circle(1.0, -264.0, 0.6, "frame", n=10)
    pad(1.0, -262.5, 0.6)
    # the freight lift
    sides(X - 1.3, X + 1.3, -267.4, -272.0)
    wall(X - 1.3, -272.0, X + 1.3, -272.0)
    sh.box(X - 1.05, X + 1.05, -271.7, -267.6, "frame")
    wall(X - 1.05, -271.7, X + 1.05, -267.6, "frame")
    wall(X + 1.05, -271.7, X - 1.05, -267.6, "frame")
    for n, pz in ((1, (3.5, -13)), (3, (-3.5, -38)), (4, (-3, -50)), (4, (3, -50)), (5, (3.5, -63)), (6, (-3.5, -75)), (7, (-3.5, -88)), (8, (-3, -99)), (8, (3, -99)),
                  (10, (-5.5, -123.5)), (10, (6, -124)), (10, (-2, -132)), (10, (0, -132)), (10, (2, -132)), (12, (0, -170.9)), (14, (3.5, -203.4)),
                  (15, (-6, -217.4)), (15, (1, -227.8)), (15, (-6, -226.5)), (16, (0.5, -233.5)), (16, (-6.5, -247.9))):
        pad(*pz)
    sh.text(8.6, -4.0, 1, "TUBES")
    sh.text(7.6, -269.6, 1, "LIFT")
    return sh


def wood():
    """The Hollow Wood, from its own generator's pictures and lines (tools/gen_wood.py)."""
    sh = Sheet("wood", (2070, -250, 2570, 262), cell=14)
    data = script("wood_data.lua")
    folder = os.path.join(MODELS, "..", "worlds", "wood")
    from PIL import Image
    h16 = np.asarray(Image.open(os.path.join(folder, "height.png")), np.float64)
    low, high = (float(re.search(k + r" = (-?[\d.]+)", data)[1]) for k in ("low", "high"))
    g = object.__new__(Ground)
    k = int(round(1 / RES))
    h = ndimage.zoom(low + (high - low) * h16 / 65535, k, order=1)
    g.raw = h
    g.h = ndimage.gaussian_filter(h, 3.0 * k)
    g.x, g.z = 2000 + np.arange(h.shape[1]) * 640 / (h.shape[1] - 1), -320 + np.arange(h.shape[0]) * 640 / (h.shape[0] - 1)
    zz, xx = np.meshgrid(g.z, g.x, indexing="ij")
    inside = (xx > 2070) & (xx < 2570) & (zz > -250) & (zz < 262)
    water = float(re.search(r"water = (-?[\d.]+)", data)[1])
    contour_set(sh, g, list(range(-2, 45, 4)), inside & (g.h > water + 1), minlen=40.0, eps=0.6)
    for p in g.contours(np.where(zz > 150, g.h, 99.0), water, inside):
        sh.line("water", p, eps=0.5, minlen=20.0)
    nums = lambda t: np.array([[float(a), float(b)] for a, b in re.findall(r"\{ (-?[\d.]+), (-?[\d.]+) \}", t)])
    for m in re.finditer(r"        (\w+) = (\{ \{ .*\}) \},?\n", data[data.index("paths = {"):data.index("stream = {")]):
        sh.dashed(nums(m[2] + " }"), on=4.0, off=3.0)
    stream = np.array([[float(a), float(b)] for a, b in re.findall(r"\{ (-?[\d.]+), -?[\d.]+, (-?[\d.]+) \}", data[data.index("stream = {"):])])
    for s in (-1.4, 1.4):
        d = np.gradient(stream, axis=0)
        n = np.stack([-d[:, 1], d[:, 0]], 1) / np.maximum(np.hypot(*d.T), 1e-6)[:, None]
        sh.clip_line("water", stream + n * s, eps=0.3, minlen=4.0)
    at = {m[1]: (float(m[2]), float(m[3])) for m in re.finditer(r"(\w+) = vec3\((-?[\d.]+), -?[\d.]+, (-?[\d.]+)\)", data)}
    for name, (w, d, deg) in {"mill": (20, 11, 12), "station": (12, 9, 0)}.items():
        sh.turned(*at[name], w, d, deg)
    x, z = at["moth"]
    sh.turned(x, z, 9, 6, 0)
    for k in range(3):
        sh.turned(at["moth"][0] - 24 - 12 * k, at["moth"][1] - 4, 7, 16, 0)
    x, z = at["yard"]
    sh.circle(x, z, 23, "frame", n=40)
    x, z = at["mast"]
    sh.line("wall", [(x - 3, z + 5), (x, z - 7), (x + 3, z + 5)], eps=0.01)
    for name, words in (("station", "THE END OF THE LINE"), ("mill", "SAW MILL"), ("nursery", "NURSERY"), ("mast", "MAST"), ("hollow", "THE HOLLOW")):
        x, z = at[name]
        sh.text(x, z + (18 if name != "mast" else -14), 2, words)
    return sh


# ---- the lands: beads on a line ---------------------------------------------------------------
def lands():
    sh = Sheet("lands", (0, 0, 24, 10), cell=1)
    L = lambda pts, kind="wall": sh.line(kind, pts, eps=0.01)
    places = [(1.8, 6.0), (5.2, 4.4), (8.6, 5.8), (12.0, 4.0), (15.4, 5.6), (18.8, 4.2), (22.2, 5.4)]
    r = 1.15
    for (ax, az), (bx, bz) in zip(places, places[1:]):  # the way between them, dashed
        d = np.array([bx - ax, bz - az])
        n = np.linalg.norm(d)
        d /= n
        s = r + 0.15
        while s < n - r - 0.15:
            e = min(s + 0.22, n - r - 0.15)
            L([np.array([ax, az]) + d * s, np.array([ax, az]) + d * e], "path")
            s += 0.4
    for x, z in places:
        sh.circle(x, z, r, "frame", n=40)
    x, z = places[0]  # the Vault: seven tubes
    for k in range(7):
        a = x - 0.66 + 0.22 * k
        h = 0.42 if k != 3 else 0.5
        L([(a - 0.07, z + h), (a - 0.07, z - h + 0.08), (a, z - h), (a + 0.07, z - h + 0.08), (a + 0.07, z + h), (a - 0.07, z + h)])
    L([(x - 0.82, z + 0.56), (x + 0.82, z + 0.56)])
    x, z = places[1]  # the Valley: the relay mast
    L([(x - 0.35, z + 0.65), (x - 0.08, z - 0.55), (x + 0.08, z - 0.55), (x + 0.35, z + 0.65)])
    for k in range(4):
        a, b = 0.65 - 0.3 * k, 0.65 - 0.3 * (k + 1)
        wa, wb = 0.35 - 0.0675 * k, 0.35 - 0.0675 * (k + 1)
        L([(x - wa, z + a), (x + wb, z + b)])
        L([(x + wa, z + a), (x - wb, z + b)])
    L([(x, z - 0.55), (x, z - 0.78)])
    for rr in (0.22, 0.4):
        sh.circle(x, z - 0.72, rr, "cable", 8, -40, 40)
        sh.circle(x, z - 0.72, rr, "cable", 8, 140, 220)
    L([(x - 0.85, z + 0.66), (x + 0.85, z + 0.66)], "cliff")
    x, z = places[2]  # the Dam: an arch holding water
    L([(x - 0.85 + 1.7 * k / 16, z - 0.15 - 0.28 * math.sin(math.pi * k / 16)) for k in range(17)])
    L([(x - 0.85 + 1.7 * k / 16, z + 0.08 - 0.28 * math.sin(math.pi * k / 16)) for k in range(17)])
    L([(x - 0.85, z + 0.6), (x - 0.85, z - 0.15)])
    L([(x + 0.85, z + 0.6), (x + 0.85, z - 0.15)])
    for k in (-1, 0, 1):
        L([(x + k * 0.38, z - 0.1), (x + k * 0.42, z + 0.5)], "water")
    for dz in (-0.62, -0.8):
        L([(x - 0.5 + 0.125 * i, z + dz + 0.05 * (i % 2 * 2 - 1)) for i in range(9)], "water")
    x, z = places[3]  # the Hollow Wood: firs
    for cx, base, h in ((x - 0.48, z + 0.55, 0.95), (x + 0.05, z + 0.68, 1.45), (x + 0.55, z + 0.5, 0.85)):
        w = h * 0.3
        L([(cx - w, base - h * 0.15), (cx - w * 0.35, base - h * 0.45), (cx - w * 0.7, base - h * 0.45), (cx - w * 0.2, base - h * 0.72), (cx - w * 0.45, base - h * 0.72),
           (cx, base - h), (cx + w * 0.45, base - h * 0.72), (cx + w * 0.2, base - h * 0.72), (cx + w * 0.7, base - h * 0.45), (cx + w * 0.35, base - h * 0.45),
           (cx + w, base - h * 0.15), (cx - w, base - h * 0.15)])
        L([(cx, base - h * 0.15), (cx, base)])
    x, z = places[4]  # Hearth: roofs
    for cx, base, w, h in ((x - 0.5, z + 0.5, 0.56, 0.4), (x + 0.12, z + 0.56, 0.6, 0.55), (x + 0.68, z + 0.44, 0.4, 0.3)):
        L([(cx - w / 2, base), (cx - w / 2, base - h), (cx, base - h - w * 0.45), (cx + w / 2, base - h), (cx + w / 2, base), (cx - w / 2, base)])
        L([(cx - w * 0.1, base), (cx - w * 0.1, base - h * 0.5), (cx + w * 0.1, base - h * 0.5), (cx + w * 0.1, base)])
    L([(x + 0.26, z - 0.2), (x + 0.26, z - 0.42), (x + 0.36, z - 0.42), (x + 0.36, z - 0.1)])
    x, z = places[5]  # the City: towers
    base = z + 0.62
    for a, w, h in ((-0.78, 0.3, 0.6), (-0.42, 0.34, 1.15), (-0.02, 0.28, 0.85), (0.32, 0.3, 1.35), (0.66, 0.2, 0.55)):
        L([(x + a, base), (x + a, base - h), (x + a + w, base - h), (x + a + w, base)])
        for k in range(1, int(h / 0.24)):
            L([(x + a + 0.07, base - 0.24 * k), (x + a + w - 0.07, base - 0.24 * k)], "contour")
    L([(x - 0.85, base), (x + 0.9, base)])
    x, z = places[6]  # the Spire: one needle
    L([(x - 0.16, z + 0.66), (x, z - 0.98), (x + 0.16, z + 0.66), (x - 0.16, z + 0.66)])
    for dz, w in ((0.2, 0.3), (-0.2, 0.22)):
        L([(x - w, z + dz), (x + w, z + dz)])
    L([(x - 0.7, z + 0.68), (x + 0.7, z + 0.68)], "cliff")
    for (x, z), s, w in zip(places, (1, 1, 1, 1, 1, 1, 1), ("THE VAULT", "THE VALLEY", "THE DAM", "THE HOLLOW WOOD", "HEARTH", "THE CITY", "THE SPIRE")):
        sh.text(x, z + r + 0.55, s, w)
    return sh


# ---- preview ----------------------------------------------------------------------------------
STYLE = {"contour": ((58, 98, 142), 1), "contour5": ((92, 140, 188), 1), "cliff": ((150, 190, 232), 1), "water": ((70, 190, 215), 1),
         "wall": ((228, 240, 255), 2), "rail": ((235, 205, 140), 1), "path": ((170, 190, 205), 1), "cable": ((240, 170, 80), 1), "frame": ((130, 165, 205), 1)}


def preview(sh, out, width=1600):
    from PIL import Image, ImageDraw, ImageFont
    x0, z0, x1, z1 = sh.bounds
    w, h = (z1 - z0, x1 - x0) if sh.turn else (x1 - x0, z1 - z0)
    k = min(width / w, 1500 / h) if not sh.turn else width * 1.5 / w
    ss = 2
    pad = 16
    im = Image.new("RGB", (int((w * k + 2 * pad) * ss), int((h * k + 2 * pad) * ss)), (10, 22, 44))
    d = ImageDraw.Draw(im)
    if sh.turn:
        P = lambda x, z: ((pad + (z1 - z) * k) * ss, (pad + (x - x0) * k) * ss)
    else:
        P = lambda x, z: ((pad + (x - x0) * k) * ss, (pad + (z - z0) * k) * ss)
    for kind, p in sh.lines:
        col, wd = STYLE[kind]
        d.line([P(*q) for q in p], fill=col, width=int(wd * ss * 1.1), joint="curve")
    for x, z, s, words in sh.texts:
        size = int((11 + 5 * s) * ss)
        try:
            f = ImageFont.truetype(os.path.join(ROOT, "assets", "fonts", next(n for n in sorted(os.listdir(os.path.join(ROOT, "assets", "fonts"))) if n.lower().endswith(".ttf"))), size)
        except (StopIteration, OSError):
            f = ImageFont.load_default(size)
        d.text(P(x, z), words, fill=(236, 244, 255), font=f, anchor="mm", stroke_width=3 * ss, stroke_fill=(10, 22, 44))
    im = im.resize((im.width // ss, im.height // ss), Image.LANCZOS)
    os.makedirs(out, exist_ok=True)
    im.save(os.path.join(out, "map_%s.png" % sh.name))


def main():
    args = sys.argv[1:]
    for make in (vault, valley, dam, wood, lands):
        sh = make()
        sh.write()
        if "--preview" in args:
            preview(sh, args[args.index("--preview") + 1])


if __name__ == "__main__":
    main()
