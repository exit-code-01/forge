"""Downloads the CC0 material scans and packs them for the engine.

Run:  python tools/pbr/fetch_pack.py <work_dir> <out_dir> [name ...]
      (out_dir is assets/textures/pbr; work_dir is any empty scratch folder; needs numpy and Pillow)
pbr_water has a normal map only. Writes <name>_albedo.jpg, <name>_normal.jpg (GL, green up) and <name>_orm.jpg (R AO, G roughness, B metallic).
Sources and licences: docs/ASSET_SOURCES.md.
"""
import concurrent.futures as cf
import glob
import io
import json
import os
import sys
import urllib.request
import zipfile

import numpy as np
from PIL import Image

UA = {"User-Agent": "cc0-asset-fetch/1.0"}
# name, source (ph_ = Poly Haven, otherwise ambientCG), size, neutral (drop the hue so a material can tint it)
MATS = [
    ("pbr_floor_concrete", "ph_concrete_floor_worn_001", 2048, False), ("pbr_wall_concrete", "ph_concrete_wall_007", 2048, False),
    ("pbr_wall_plaster", "Concrete034", 1024, False), ("pbr_corrugated", "ph_factory_wall", 1024, True),
    ("pbr_panel_metal", "ph_blue_metal_plate", 2048, True),
    ("pbr_metal", "Metal032", 1024, False), ("pbr_diamond_plate", "DiamondPlate008C", 1024, False),
    ("pbr_painted_metal", "PaintedMetal004", 1024, True), ("pbr_rubber", "Rubber004", 1024, False),
    ("pbr_rock", "Rock058", 1024, False), ("pbr_rock_warm", "ph_rock_face_03", 2048, False), ("pbr_grass", "ph_leafy_grass", 2048, False),
    ("pbr_grass_short", "Grass004", 1024, False), ("pbr_soil", "ph_brown_mud_dry", 1024, False), ("pbr_gravel", "Gravel022", 1024, False),
    ("pbr_dam_concrete", "Concrete042A", 1024, False), ("pbr_rust", "ph_rusty_metal_02", 1024, False), ("pbr_bark", "Bark012", 1024, False),
    ("pbr_wood_floor", "ph_forrest_ground_01", 1024, False), ("pbr_wood_path", "ph_brown_mud_leaves_01", 1024, False),
    ("pbr_wood_moss", "ph_leaves_forest_ground", 1024, False),
]
src, out, only = sys.argv[1], sys.argv[2], set(sys.argv[3:])


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90) as r:
        return r.read()


def fetch(folder):
    d = os.path.join(src, folder)
    os.makedirs(d, exist_ok=True)
    if folder.startswith("ph_"):
        files = json.loads(get(f"https://api.polyhaven.com/files/{folder[3:]}"))
        for k in ("Diffuse", "nor_gl", "arm"):
            open(os.path.join(d, k + ".jpg"), "wb").write(get(files[k]["2k"]["jpg"]["url"]))
        return
    info = json.loads(get(f"https://ambientcg.com/api/v2/full_json?id={folder}&include=downloadData"))
    zips = info["foundAssets"][0]["downloadFolders"]["default"]["downloadFiletypeCategories"]["zip"]["downloads"]
    with zipfile.ZipFile(io.BytesIO(get(next(z for z in zips if z["attribute"] == "1K-JPG")["downloadLink"]))) as zf:
        for n in zf.namelist():
            if n.lower().endswith(".jpg"):
                open(os.path.join(d, os.path.basename(n)), "wb").write(zf.read(n))


def load(p, mode, n): return np.asarray(Image.open(p).convert(mode).resize((n, n), Image.LANCZOS), dtype=np.float32) / 255
def find(d, *keys):
    for k in keys:
        g = glob.glob(os.path.join(d, f"*{k}*.jpg"))
        if g: return g[0]
def one(m):
    name, folder, n, neutral = m; soft = 0.30 if name == 'pbr_painted_metal' else 0.6; d = os.path.join(src, folder)
    a = load(find(d, "Diffuse", "_Color"), "RGB", n); nm = Image.open(find(d, "nor_gl", "NormalGL")).convert("RGB").resize((n, n), Image.LANCZOS)
    arm = find(d, "arm")
    if arm: orm = load(arm, "RGB", n)
    else:
        ao, me = find(d, "AmbientOcclusion"), find(d, "Metalness")
        orm = np.stack([load(ao, "L", n) if ao else np.ones((n, n), np.float32), load(find(d, "Roughness"), "L", n), load(me, "L", n) if me else np.zeros((n, n), np.float32)], -1)
    if name == 'pbr_wall_concrete':  # the scan is sandy; pull it to a cool grey
        g = (a @ np.array([.2126, .7152, .0722], np.float32))[..., None]; a = np.clip((g + (a - g) * .25) * np.array([.96, 1., 1.05], np.float32), 0, 1)
    if name == 'pbr_rock':  # rust-red veins read as embers in the shade: keep the shapes, drop most of the hue
        g = (a @ np.array([.2126, .7152, .0722], np.float32))[..., None]; a = np.clip(g + (a - g) * .30, 0, 1)
    if neutral:  # keep the wear, drop the hue: tint supplies the colour per draw
        lum = (a @ np.array([.2126, .7152, .0722], np.float32)); paint = 1 - np.clip(orm[..., 2], 0, 1)
        lum = lum * (0.72 / max(float((lum * paint).sum() / max(paint.sum(), 1)), 1e-3))
        lum = (0.72 + (np.clip(lum, 0.3, 1.0) - 0.72) * soft) * paint + 0.55 * lum * (1 - paint)  # soft: how much wear shows
        a = np.repeat(np.clip(lum, 0, 1)[..., None], 3, -1)
    Image.fromarray((a * 255 + .5).astype(np.uint8)).save(f"{out}/{name}_albedo.jpg", quality=90)
    nm.save(f"{out}/{name}_normal.jpg", quality=94, subsampling=0)
    Image.fromarray((np.clip(orm, 0, 1) * 255 + .5).astype(np.uint8)).save(f"{out}/{name}_orm.jpg", quality=90, subsampling=0)
    kb = sum(os.path.getsize(f"{out}/{name}_{k}.jpg") for k in ("albedo", "normal", "orm")) // 1024
    return f"{name:20s} {n} {kb:6d} KB  albedo {a.mean((0,1)).round(2)}  AO {orm[...,0].mean():.2f} rough {orm[...,1].mean():.2f} metal {orm[...,2].mean():.2f}"
def hazard(n=1024):  # tileable 45-degree stripes over the painted-metal wear (project-authored pattern)
    y, x = np.mgrid[0:n, 0:n].astype(np.float32) / n
    t = np.abs((((x + y) * 2) % 1) - 0.5) * 2; e = 3.0 / n * 2; k = np.clip((t - 0.5) / e + .5, 0, 1)[..., None]
    d = os.path.join(src, "PaintedMetal004"); wear = load(find(d, "Metalness"), "L", n)[..., None]; ro = load(find(d, "Roughness"), "L", n)
    a = np.array([.78, .50, .03], np.float32) * k + np.array([.035, .035, .04], np.float32) * (1 - k); a = a * (1 - wear) + .30 * wear
    a = np.where(a <= .0031308, a * 12.92, 1.055 * a ** (1 / 2.4) - .055)
    Image.fromarray((a * 255 + .5).astype(np.uint8)).save(f"{out}/pbr_hazard_albedo.jpg", quality=90, subsampling=0)
    Image.open(find(d, "NormalGL")).convert("RGB").resize((n, n)).save(f"{out}/pbr_hazard_normal.jpg", quality=92, subsampling=0)
    orm = np.stack([np.ones((n, n)), np.clip(ro * .5 + .35, 0, 1), wear[..., 0]], -1); Image.fromarray((orm * 255 + .5).astype(np.uint8)).save(f"{out}/pbr_hazard_orm.jpg", quality=90, subsampling=0)
    return "pbr_hazard generated"


def water(n=1024):  # tileable ripples: random waves with whole frequencies (project-authored pattern)
    rng = np.random.default_rng(7)
    y, x = np.mgrid[0:n, 0:n].astype(np.float32) / n
    h = np.zeros((n, n), np.float32)
    for _ in range(90):
        f = rng.uniform(3, 40)
        a = rng.uniform(0, 2 * np.pi)
        fx, fy = round(f * np.cos(a)), round(f * np.sin(a))
        k = max(np.hypot(fx, fy), 1)
        h += np.sin(2 * np.pi * (fx * x + fy * y) + rng.uniform(0, 6.28)) / k ** 1.15
    gx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * n / 2
    gy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * n / 2
    s = 0.16 / max(float(np.std(gx)), 1e-6)
    nrm = np.stack([-gx * s, gy * s, np.ones_like(h)], -1)
    nrm /= np.linalg.norm(nrm, axis=-1, keepdims=True)
    Image.fromarray(((nrm * .5 + .5) * 255 + .5).astype(np.uint8)).save(f"{out}/pbr_water_normal.jpg", quality=94, subsampling=0)
    return "pbr_water generated"
def crust(n=1024):  # tileable: dark cracked slabs, heat in the cracks (project-authored pattern)
    r = np.random.default_rng(12); v, u = np.mgrid[0:n, 0:n].astype(np.float32) / n
    def waves(lo, hi, k, fall):
        f = np.zeros((n, n), np.float32)
        for _ in range(k):
            q = r.uniform(lo, hi); a = r.uniform(0, 2 * np.pi); kx, ky = int(round(q * np.cos(a))), int(round(q * np.sin(a)))
            f += np.cos(2 * np.pi * (kx * u + ky * v) + r.uniform(0, 6.28)) / max(np.hypot(kx, ky), 1) ** fall
        return f / f.std()
    wu, wv = u + .016 * waves(3, 9, 24, .8) + .004 * waves(14, 40, 40, .6), v + .016 * waves(3, 9, 24, .8) + .004 * waves(14, 40, 40, .6)
    pts, size = r.random((26, 2)).astype(np.float32), r.uniform(.8, 1.15, 26).astype(np.float32)
    d = np.stack([np.hypot((wu - x + .5) % 1 - .5, (wv - y + .5) % 1 - .5) * k for (x, y), k in zip(pts, size)])
    near = np.argsort(d, 0)[:2]; d1, d2 = np.take_along_axis(d, near[:1], 0)[0], np.take_along_axis(d, near[1:2], 0)[0]
    gap = d2 - d1; fine = waves(20, 90, 90, .5); open_ = np.clip(.55 + .45 * waves(2, 6, 20, .8), .08, 1.4)  # some cracks wide and hot, some shut
    hot = np.exp(-(gap / (.0075 * open_ + .002)) ** 2); halo = np.exp(-gap / (.030 * open_ + .004)) * open_
    veins = np.exp(-(np.abs(waves(6, 22, 60, .7)) / .035) ** 2) * np.clip(waves(2, 5, 16, .7) - .7, 0, 1) * .35
    h = np.clip(gap / .05, 0, 1) ** .55 * .9 + .10 * fine * np.clip(gap / .02, 0, 1) + .25 * r.random(26).astype(np.float32)[near[0]]
    gx, gy = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * 9, (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * 9
    nrm = np.stack([-gx, gy, np.ones_like(h)], -1); nrm /= np.linalg.norm(nrm, axis=-1, keepdims=True)
    tone = np.clip(.115 + .018 * fine + .05 * (r.random(26).astype(np.float32)[near[0]] - .5), .03, .3) * (.35 + .65 * np.clip(gap / .03, 0, 1))
    albedo = np.stack([tone * 1.05, tone, tone * .97], -1); e = np.clip(hot + .42 * halo + veins, 0, 1)
    glow = np.stack([np.clip(e * 1.25, 0, 1), np.clip(e ** 1.9 * .78, 0, 1), np.clip(e ** 5 * .42, 0, 1)], -1)
    orm = np.stack([.35 + .65 * np.clip(gap / .04, 0, 1), np.clip(.80 + .05 * fine, .5, 1), np.zeros_like(h)], -1)
    for k, img, q in (("albedo", albedo ** (1 / 2.2), 90), ("normal", nrm * .5 + .5, 94), ("orm", orm, 90), ("glow", glow, 92)):
        Image.fromarray((np.clip(img, 0, 1) * 255 + .5).astype(np.uint8)).save(f"{out}/pbr_crust_{k}.jpg", quality=q, subsampling=0)
    return "pbr_crust generated"
def foam(n=512):  # torn streaks running down the image, holes in alpha (project-authored pattern)
    r = np.random.default_rng(5); v, u = np.mgrid[0:n, 0:n] / n; f = np.zeros((n, n))
    for kx, ky, a in ((3, 1, .9), (6, 1, .8), (9, 2, .7), (14, 3, .6), (21, 5, .5), (33, 9, .45), (47, 17, .35)):
        for _ in range(3): f += a * np.sin(2 * np.pi * (kx * u + int(r.integers(-ky, ky + 1)) * v) + r.uniform(0, 6.28) + 1.3 * np.sin(2 * np.pi * ky * v + r.uniform(0, 6.28)))
    f = (f - f.mean()) / f.std() + 1.35 - 7.5 * np.abs(u - .5) ** 1.6 - 9 * np.abs(v - .5) ** 3
    a = np.clip(f * .8 + .1, 0, 1); c = np.clip(205 + 40 * a, 0, 255)
    Image.fromarray(np.dstack([c * .95, c * .99, c, a * 255]).astype(np.uint8), "RGBA").save(f"{out}/pbr_foam.png", optimize=True)
    return "pbr_foam generated"


if __name__ == "__main__":
    os.makedirs(out, exist_ok=True)
    todo = [m for m in MATS if not only or m[0] in only]
    want_hazard = not only or "pbr_hazard" in only
    with cf.ThreadPoolExecutor(5) as ex:
        list(ex.map(fetch, sorted({m[1] for m in todo} | ({"PaintedMetal004"} if want_hazard else set()))))
    if want_hazard:
        print(hazard())
    if not only or "pbr_water" in only:
        print(water())
    if not only or "pbr_crust" in only:
        print(crust())
    if not only or "pbr_foam" in only:
        print(foam())
    with cf.ThreadPoolExecutor(4) as ex:
        for line in ex.map(one, todo):
            print(line)
