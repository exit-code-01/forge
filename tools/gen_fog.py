"""The fog card: assets/textures/pbr/pbr_fog_puff.png (white, soft lumps in the alpha) and
assets/models/fog_puff.glb (a 1 m square facing +Z, material fog_puff). Our own work, CC0."""
import json, os, struct
import numpy as np
from PIL import Image
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets")
N, rng = 256, np.random.default_rng(11)
y, x = np.mgrid[0:N, 0:N] / (N - 1) * 2 - 1
lump = np.zeros((N, N))
for cells, gain in ((3, 1.0), (6, 0.55), (12, 0.30), (24, 0.15)):
    g = Image.fromarray((rng.random((cells + 3, cells + 3)) * 255).astype(np.uint8)).resize((N, N), Image.BICUBIC)
    lump += gain * np.asarray(g, float) / 255
lump = (lump - lump.min()) / np.ptp(lump)
r = np.hypot(x, y)
fall = np.clip(1 - r, 0, 1) ** 1.3
a = np.clip(fall * (0.35 + 1.25 * lump), 0, 1)
a *= np.clip((1 - r) / 0.12, 0, 1)
px = np.dstack([np.full((N, N, 3), 255, np.uint8), (a * 255).astype(np.uint8)])
Image.fromarray(px, "RGBA").save(os.path.join(R, "textures", "pbr", "pbr_fog_puff.png"), optimize=True)
pos = np.array([[-.5, -.5, 0], [.5, -.5, 0], [.5, .5, 0], [-.5, .5, 0]], np.float32)
nor = np.array([[0, .7, .714]] * 4, np.float32)  # tilted up: lit by the ceiling, evenly
uv = np.array([[0, 1], [1, 1], [1, 0], [0, 0]], np.float32)
idx = np.array([0, 1, 2, 0, 2, 3], np.uint16)
blob, views, accs = b"", [], []
for arr, comp, typ, tgt in ((pos, 5126, "VEC3", 34962), (nor, 5126, "VEC3", 34962), (uv, 5126, "VEC2", 34962), (idx, 5123, "SCALAR", 34963)):
    views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": arr.nbytes, "target": tgt})
    acc = {"bufferView": len(views) - 1, "componentType": comp, "count": len(arr), "type": typ}
    if arr is pos:
        acc["min"], acc["max"] = pos.min(0).tolist(), pos.max(0).tolist()
    accs.append(acc)
    blob += arr.tobytes() + b"\0" * (-arr.nbytes % 4)
doc = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0, "name": "fog_puff"}],
       "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1, "TEXCOORD_0": 2}, "indices": 3, "material": 0}]}],
       "materials": [{"name": "fog_puff", "doubleSided": True, "alphaMode": "BLEND"}], "accessors": accs, "bufferViews": views,
       "buffers": [{"byteLength": len(blob)}]}
for name in ("fog_puff", "fog_bank"):  # the same card: thin near by, dense far off (materials.ini)
    doc["materials"][0]["name"] = name
    j = json.dumps(doc, separators=(",", ":")).encode()
    j += b" " * (-len(j) % 4)
    with open(os.path.join(R, "models", name + ".glb"), "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 28 + len(j) + len(blob)) + struct.pack("<II", len(j), 0x4E4F534A) + j + struct.pack("<II", len(blob), 0x004E4942) + blob)
print("fog", round(float(a.mean()), 3))
