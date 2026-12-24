#!/usr/bin/env python3
"""The finder of holes: where can a player get to on foot, and what is wrong there?

    python tools/dev/audit_ground.py dam|valley [--keep] [--out DIR]       (about a minute; numpy, matplotlib, Blender)

It starts the game (FORGE_EXE, default build/release) in build/_run/audit with a COPY of the scripts whose first
line includes tools/dev/audit_ground.lua: that notes every spawn, floods the land from its checkpoints with what
the player can do (asking the running physics) and logs both. Blender's ray caster then looks round from the
reached cells at the same models. Findings, each with a place one can teleport to:
  void    one can step off the land there and falls out of the world
  wall    a collider with nothing to see near it
  ghost   something to see, over half a metre tall, that one walks through
  sink    ground one can see that carries nobody
  nothing a look at or below the horizon that meets nothing at all
  back    a surface seen from its missing side
--keep analyses the last run's log again. DIR (default build/_run/audit/<land>): findings.txt, map.png, cells.npy.
"""
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
RUN = os.path.join(ROOT, "build", "_run", "audit")
MODELS = os.path.join(ROOT, "assets", "models")
BLENDER = os.environ.get("BLENDER", "D:/blender/blender.exe")
SOFT = re.compile(r"grass|bush|plant|fern|roots|leaf|foam|stain|smear|tally|slick|breach_fall|chute|spl_fall|lines|fringe|stream|glow|fog|beam|marks|paper")
TREE = re.compile(r"tree")


# ---- the run ------------------------------------------------------------------------------------
def unlink(path):
    if os.path.lexists(path):
        subprocess.run(["cmd", "/c", "rmdir", path.replace("/", "\\")], capture_output=True)


def play(land):
    assets = os.path.join(RUN, "assets")
    os.makedirs(os.path.join(RUN, "build"), exist_ok=True)
    if os.path.isdir(assets):
        for d in os.listdir(assets):  # the links first, never what they point to
            if d != "scripts":
                unlink(os.path.join(assets, d))
        shutil.rmtree(assets)
    os.makedirs(assets)
    for d in os.listdir(os.path.join(ROOT, "assets")):
        if d != "scripts":
            subprocess.run(["cmd", "/c", "mklink", "/J", os.path.join(assets, d), os.path.join(ROOT, "assets", d)], capture_output=True)
    shutil.copytree(os.path.join(ROOT, "assets", "scripts"), os.path.join(assets, "scripts"))
    lua = open(os.path.join(HERE, "audit_ground.lua"), encoding="utf8").read()
    open(os.path.join(assets, "scripts", "audit_ground.lua"), "w", encoding="utf8").write(lua)
    main = os.path.join(assets, "scripts", "scene.lua")
    text = open(main, encoding="utf8").read()
    open(main, "w", encoding="utf8").write('forge.include("assets/scripts/audit_ground.lua")\n' + text)
    shutil.rmtree(os.path.join(RUN, "build", "_saves"), ignore_errors=True)
    open(os.path.join(RUN, "settings.ini"), "w").write("volume=0\nfullscreen=0\n")
    open(os.path.join(RUN, "build", "_cmd.lua"), "w", encoding="utf8").write(f'AUDIT.land = "{land}"\n' + lua)
    exe = os.path.abspath(os.environ.get("FORGE_EXE", os.path.join(ROOT, "build", "release", "bin", "forge_sandbox.exe")))
    env = dict(os.environ, FORGE_DEV="1", FORGE_AUTOPLAY="1", FORGE_RELOAD="0", FORGE_TITLE="Forge audit")
    env.setdefault("FORGE_TEXCACHE", os.path.join(ROOT, "build", "_texcache"))
    log = os.path.join(RUN, land + ".log")
    with open(log, "w") as f:
        p = subprocess.Popen([exe], cwd=RUN, stdout=f, stderr=subprocess.STDOUT, env=env)
        end = time.time() + 240
        while time.time() < end and p.poll() is None:
            time.sleep(0.5)
            with open(log, "rb") as r:
                r.seek(max(0, os.path.getsize(log) - 4000))
                if b"A> DONE" in r.read():
                    break
        p.kill()  # (our own)
        p.wait()
    for d in os.listdir(assets):
        if d != "scripts":
            unlink(os.path.join(assets, d))
    shutil.rmtree(assets)
    return log


def parse(log):
    ents, walls, voids, nodes = [], [], [], []
    for line in open(log, encoding="utf8", errors="replace"):
        i = line.find("A> ")
        if i < 0:
            continue
        s = line[i + 3:].rstrip()
        if s[:2] == "E ":
            q = s[2:].split("|")
            v = [[float(t) for t in k.split()] for k in q[3:]]
            ents.append(dict(name=q[0], mesh=q[1], tex=q[2], at=v[0], s=v[1], half=v[2], r=v[3], dyn=v[4][0] > 0, meshcol=v[4][1] > 0))
        elif s[:2] == "W ":
            q = s[2:].split("|")
            walls.append((q[0], [float(t) for t in q[1].split()], [float(t) for t in q[2].split()], float(q[3])))
        elif s[:2] == "V ":
            q = s[2:].split("|")
            voids.append([float(t) for t in q[0].split()] + [int(q[2])])
        elif s[:2] == "N ":
            for t in s[2:].split(";"):
                a = t.split(",")
                nodes.append((int(a[0]) * 0.5, float(a[2]), int(a[1]) * 0.5, a[3][0], a[3][1], int(a[3][2]), int(a[4])))
        elif s[:5] == "ERROR":
            print(s)
    return ents, walls, voids, nodes


# ---- the look round (inside Blender) --------------------------------------------------------------
CUBE_V = np.array([[x, y, z] for x in (-.5, .5) for y in (-.5, .5) for z in (-.5, .5)])
CUBE_T = np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1], [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]])


def ini(path):
    out, now = {}, None
    for line in open(path, encoding="utf8"):
        line = line.split("#")[0].strip()
        if line.startswith("["):
            now = out.setdefault(line[1:-1], {})
        elif "=" in line and now is not None:
            k, v = line.split("=", 1)
            now[k.strip()] = v.strip()
    return out


class Shapes:
    def __init__(self):
        self.cache, self.fix = {}, ini(os.path.join(MODELS, "import.ini"))
        self.mats = ini(os.path.join(ROOT, "assets", "materials", "materials.ini"))

    def load(self, name):  # vertices, triangles, seen from both sides?
        if name in self.cache:
            return self.cache[name]
        path = os.path.join(MODELS, name + ".glb")
        if not os.path.exists(path):
            self.cache[name] = None
            return None
        b = open(path, "rb").read()
        n = struct.unpack_from("<I", b, 12)[0]
        g, d = json.loads(b[20:20 + n]), b[28 + n:]

        def acc(i):
            a = g["accessors"][i]
            v = g["bufferViews"][a["bufferView"]]
            k = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
            t = np.dtype({5121: "<u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}[a["componentType"]])
            start, stride = v.get("byteOffset", 0) + a.get("byteOffset", 0), v.get("byteStride", k * t.itemsize)
            return np.ndarray((a["count"], k), t, d, start, (stride, t.itemsize)).copy()
        P, T, D, base = [], [], [], 0

        def walk(i, m):
            nonlocal base
            q = g["nodes"][i]
            if "matrix" in q:
                l = np.array(q["matrix"], float).reshape(4, 4).T
            else:
                l = np.eye(4)
                x, y, z, w = q.get("rotation", [0, 0, 0, 1])
                l[:3, :3] = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                                      [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]) * np.array(q.get("scale", [1, 1, 1]))
                l[:3, 3] = q.get("translation", [0, 0, 0])
            m = m @ l
            if "mesh" in q:
                for r in g["meshes"][q["mesh"]]["primitives"]:
                    p = acc(r["attributes"]["POSITION"]).astype(float)
                    t = acc(r["indices"]).astype(np.int64).reshape(-1, 3) if "indices" in r else np.arange(len(p)).reshape(-1, 3)
                    mat = g["materials"][r["material"]] if "material" in r else {}
                    own = self.mats.get("model:" + mat.get("name", ""), {})
                    P.append((m[:3, :3] @ p.T).T + m[:3, 3])
                    T.append(t + base)
                    D.append(np.full(len(t), own.get("double_sided", "1" if mat.get("doubleSided") else "0") == "1"))
                    base += len(p)
            for c in q.get("children", []):
                walk(c, m)
        for i in g["scenes"][g.get("scene", 0)]["nodes"]:
            walk(i, np.eye(4))
        P, T, D = np.concatenate(P), np.concatenate(T), np.concatenate(D)
        f = self.fix.get(name, {})
        if "rotate" in f:
            for a, w in zip((0, 1, 2), f["rotate"].split()):
                P = P @ rot(a, float(w)).T
        P = P * float(f.get("scale", 1))
        self.cache[name] = (P, T, D)
        return self.cache[name]


def rot(axis, deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    i, j = [(1, 2), (2, 0), (0, 1)][axis]
    m = np.eye(3)
    m[i, i], m[i, j], m[j, i], m[j, j] = c, -s, s, c
    return m


def look(log, land, out):
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    t0 = time.time()
    ents, walls, voids, nodes = parse(log)
    shapes = Shapes()

    def tree(parts):  # [(vertices, triangles, entity index, both sides)]
        P, T, who, both, base = [], [], [], [], 0
        for p, t, w, d in parts:
            P.append(p)
            T.append(t + base)
            who.append(np.full(len(t), w))
            both.append(d if isinstance(d, np.ndarray) else np.full(len(t), d))
            base += len(p)
        P, T = np.concatenate(P), np.concatenate(T)
        return BVHTree.FromPolygons(P.tolist(), T.tolist(), all_triangles=True), np.concatenate(who), np.concatenate(both)
    vis, col, soft = [], [], []
    for i, e in enumerate(ents):
        R = rot(1, e["r"][1]) @ rot(0, e["r"][0]) @ rot(2, e["r"][2])
        at, s = np.array(e["at"]), np.array(e["s"])
        shape = shapes.load(e["mesh"]) if e["mesh"] else None
        soft.append(bool(SOFT.search(e["mesh"]) or e["tex"] in ("water",)))
        if e["at"][1] < -45 or e["dyn"]:
            continue
        if shape is None and e["mesh"] == "" and s.max() > 0.01:
            shape = (CUBE_V, CUBE_T, np.zeros(12, bool))
        if shape is not None and s.max() > 0.01:
            p = (R @ (shape[0] * s).T).T + at
            vis.append((p, shape[1], i, shape[2]))
            if e["meshcol"]:
                col.append((p, shape[1], i, True))
        h = np.array(e["half"])
        if h.max() > 0 and not e["meshcol"]:
            col.append(((R @ (CUBE_V * 2 * h).T).T + at, CUBE_T, i, True))
    vt, vw, vb = tree(vis)
    ct, cw, _ = tree(col)
    print(f"  {len(ents)} entities, {len(vw)} triangles to see, {len(cw)} to bump into ({time.time() - t0:.0f} s)")

    def see(o, d, far=600.0, through=True):
        """First surface seen: (point, normal, entity, distance, a missing side passed on the way or None)."""
        o, d = Vector(o), Vector(d)
        gone, back = 0.0, None
        for _ in range(12):
            p, n, k, t = vt.ray_cast(o + d * gone, d, far - gone)
            if p is None:
                return None, None, -1, None, back
            gone += t + 1e-3
            if n.dot(d) > 0 and not vb[k]:
                if back is None and not soft[vw[k]] and gone > 0.05:
                    back = (int(vw[k]), tuple(p), gone)
                continue
            return p, n, int(vw[k]), gone, back
        return None, None, -1, None, back

    found = {}

    def note(kind, what, at, text, cell):
        key = (kind, what, round(at[0] / 3), round(at[1] / 4), round(at[2] / 3))
        if key not in found:
            found[key] = dict(kind=kind, what=what, at=[round(float(v), 2) for v in at], text=text, stand=[round(float(v), 2) for v in cell], n=0)
        found[key]["n"] += 1

    for x, y, z, i in voids:
        note("void", "", (x, y, z), "the ground ends", (x, y, z))
    for name, o, d, hit in walls:
        ok = False
        at = [o[k] + d[k] * hit for k in range(3)]
        for ahead in (0.0, 0.35):
            ok = ok or vt.find_nearest(Vector(at) + Vector(d) * ahead, 0.5)[0] is not None
        if not ok:
            q = vt.find_nearest(Vector(at), 6.0)
            note("wall", name, at, "bumps into nothing to see for %.1f m" % (q[3] if q[0] is not None else 6), o)

    feet = [q for q in nodes if q[3] == "o"]
    dirs8 = [(math.cos(a * math.pi / 4), 0, math.sin(a * math.pi / 4)) for a in range(8)]
    for x, y, z, _, _, _, _ in feet:
        for h in (0.55, 1.2):
            for d in dirs8:
                o = Vector((x, y + h, z))
                p, n, k, t = vt.ray_cast(o, Vector(d), 0.5)
                if p is None or soft[vw[k]]:
                    continue
                q = ct.ray_cast(o, Vector(d), t + 0.35)
                if q[0] is None and ct.find_nearest(p, 0.3)[0] is None:
                    e = ents[int(vw[k])]
                    if TREE.search(e["mesh"]) and math.hypot(p[0] - e["at"][0], p[2] - e["at"][2]) > 0.45:
                        continue  # a bough
                    note("ghost", f'{e["name"]} ({e["mesh"]})', p, "one walks through it", (x, y, z))

    seen, eyes = set(), []
    for q in feet:  # a view about every 2.5 m, and from every storey
        k = (int(q[0] // 2.5), int(q[1] // 2), int(q[2] // 2.5))
        if k not in seen:
            seen.add(k)
            eyes.append(q)
    rays = 0
    for x, y, z, _, _, _, _ in eyes:
        eye = (x, y + 1.62, z)
        for pitch in (-70, -50, -35, -24, -16, -10, -6, -3, -1.2, 4, 12):
            cp, sp = math.cos(math.radians(pitch)), math.sin(math.radians(pitch))
            for a in range(0, 72, 3 if pitch < -40 else 1):
                yaw = math.radians(a * 5 + pitch)
                d = (cp * math.cos(yaw), sp, cp * math.sin(yaw))
                p, n, k, t, back = see(eye, d)
                rays += 1
                if back and back[2] < 60:
                    e = ents[back[0]]
                    note("back", f'{e["name"]} ({e["mesh"]})', back[1], "seen from its missing side", (x, y, z))
                if p is None:
                    if pitch < 0 and all(see((eye[0] + j, eye[1] + j, eye[2] - j), d)[0] is None for j in (-0.03, 0.03)):  # (not just a joint)
                        far = (eye[0] + d[0] * 25, eye[1] + d[1] * 25, eye[2] + d[2] * 25)
                        note("nothing", "", (x, y, z), f"looking {math.degrees(math.atan2(d[0], -d[2])):.0f} deg, pitch {pitch}: nothing there", far)
                    continue
                if n[1] > 0.6 and t < 45 and not soft[k] and pitch < 0:
                    e = ents[k]
                    if ct.ray_cast(p + Vector((0, 0.45, 0)), Vector((0, -1, 0)), 1.0)[0] is None and not TREE.search(e["mesh"]):
                        note("sink", f'{e["name"]} ({e["mesh"]})', p, "ground that carries nobody", (x, y, z))
    print(f"  {len(nodes)} cells, {len(feet)} to stand on, {len(eyes)} views, {rays} looks ({time.time() - t0:.0f} s)")
    rows = sorted(found.values(), key=lambda f: ("void wall ghost sink nothing back".split().index(f["kind"]), -f["n"]))
    json.dump(dict(rows=rows, nodes=nodes), open(os.path.join(out, "found.json"), "w"))


# ---- the map ---------------------------------------------------------------------------------------
def draw(land, out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    got = json.load(open(os.path.join(out, "found.json")))
    rows, nodes = got["rows"], got["nodes"]
    with open(os.path.join(out, "findings.txt"), "w") as f:
        for i, r in enumerate(rows):
            f.write("%3d %-7s x%-4d at %7.1f %6.1f %7.1f   from %7.1f %6.1f %7.1f   %s %s\n" % (i + 1, r["kind"], r["n"], *r["at"], *r["stand"], r["what"], r["text"]))
    dry = np.array([(q[0], q[2], q[1], q[5]) for q in nodes if q[3] != "w"])
    wet = np.array([(q[0], q[2]) for q in nodes if q[3] == "w"] or [(np.nan, np.nan)])
    steep = np.array([(q[0], q[2]) for q in nodes if q[3] == "s"] or [(np.nan, np.nan)])
    rim = os.path.join(ROOT, "assets", "scripts", "%s_rim.lua" % dict(dam="spillway", valley="surface")[land])
    w, h = np.ptp(dry[:, 0]) + 16, np.ptp(dry[:, 1]) + 16
    fig, ax = plt.subplots(figsize=(18, max(6, 18 * h / w)), dpi=100)
    ax.scatter(wet[:, 0], wet[:, 1], s=5, c="#9ec7ea", marker="s", linewidths=0)
    p = ax.scatter(dry[:, 0], dry[:, 1], s=7, c=dry[:, 2], cmap="viridis", marker="s", linewidths=0)
    ax.scatter(steep[:, 0], steep[:, 1], s=1, c="k", linewidths=0)
    if os.path.exists(rim):
        for q in re.findall(r"\{ ([-\d., ]+) \}", open(rim).read()):
            x, _, z, hx, _, _, yaw = (float(t) for t in q.split(","))
            c, s_ = math.cos(math.radians(yaw)) * hx, -math.sin(math.radians(yaw)) * hx
            ax.plot([x - c, x + c], [z - s_, z + s_], color="red", lw=1)
    fig.colorbar(p, ax=ax, fraction=0.02, pad=0.01, label="height, m")
    tint = dict(void="red", wall="magenta", ghost="orange", sink="brown", nothing="black", back="gray")
    for i, r in enumerate(rows):
        if r["kind"] == "back" and r["n"] < 3:
            continue
        ax.text(r["at"][0], r["at"][2], str(i + 1), color="white", fontsize=6.5, ha="center", va="center", bbox=dict(boxstyle="round,pad=0.12", fc=tint[r["kind"]], ec="none", alpha=0.85))
    ax.set_xlim(dry[:, 0].min() - 8, dry[:, 0].max() + 8)
    ax.set_ylim(dry[:, 1].max() + 8, dry[:, 1].min() - 8)
    ax.set_aspect("equal")
    ax.set_title(f"{land}: reached cells by height (blue: water, dotted: too steep); " + ", ".join(f"{k} {sum(r['kind'] == k for r in rows)} ({c})" for k, c in tint.items()))
    fig.tight_layout()
    fig.savefig(os.path.join(out, "map.png"))
    print(f"  {len(rows)} findings: " + ", ".join(f"{k} {sum(r['kind'] == k for r in rows)}" for k in tint))


def main():
    if "--" in sys.argv and "look" in sys.argv:
        a = sys.argv[sys.argv.index("--") + 1:]
        return look(a[1], a[2], a[3])
    land = next((a for a in sys.argv[1:] if a in ("dam", "valley")), "dam")
    out = os.path.abspath(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv else os.path.join(RUN, land)
    os.makedirs(out, exist_ok=True)
    log = os.path.join(RUN, land + ".log")
    t0 = time.time()
    if "--keep" not in sys.argv:
        play(land)
        print(f"{land}: played ({time.time() - t0:.0f} s)")
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "-P", os.path.abspath(__file__), "--", "look", log, land, out], capture_output=True, text=True)
    print("\n".join(s for s in (r.stdout + r.stderr).splitlines() if s.startswith("  ") or "Error" in s or "line" in s))
    draw(land, out)
    print(f"  {os.path.join(out, 'findings.txt')}, map.png ({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
