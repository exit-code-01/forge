"""Puts the 64 pictures of tools/blender/sim_smoke.py into one 8 x 8 film sheet (ADR-040).

    python tools/pack_smoke.py <folder of pictures> <kind>   -> assets/textures/pbr/pbr_smoke_<kind>.png

Grey: how bright the smoke is where it is lit from above; alpha: how much it hides. Every
picture fades out toward its edge so that no card shows its border.
"""
import os, sys
import numpy as np
from PIL import Image, ImageFilter
from scipy.ndimage import gaussian_filter
src, kind = sys.argv[1:3]
S, N = 8, 256
sheet = np.zeros((S * N, S * N, 4), np.float32)
y, x = np.mgrid[0:N, 0:N] / (N - 1) * 2 - 1
edge = np.clip((1 - np.abs(x)) / 0.16, 0, 1) * np.clip((1 + y) / 0.16, 0, 1) * np.clip((1 - y) / 0.05, 0, 1)
hidden = 0
for k in range(S * S):
    im = Image.open(os.path.join(src, f"{kind}_{k:02d}.png")).convert("RGBA").resize((N, N), Image.LANCZOS)
    p = np.asarray(im, np.float32) / 255
    # The simulation's finest noise reads as grain: smooth it, by what each pixel hides.
    soft = lambda q, r: gaussian_filter(q, r)
    a0 = p[..., 3]
    a = 0.75 * soft(a0, 1.7) + 0.25 * soft(a0, 0.7)
    p = p.copy()
    lit = soft(p[..., :3].mean(-1) * a0, 1.9) / np.maximum(soft(a0, 1.9), 0.02)
    p[..., :3] = lit[..., None]
    hidden = max(hidden, a.max())
    g = p[..., :3].mean(-1)
    # where nothing hides anything the grey is noise: carry the lit colour outward
    w = np.asarray(Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(9)), np.float32) / 255
    b = np.asarray(Image.fromarray((np.clip(g * a, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(9)), np.float32) / 255
    g = np.where(a > 0.10, g, b / np.maximum(w, 0.02))
    r, c = divmod(k, S)
    sheet[r * N:(r + 1) * N, c * N:(c + 1) * N, :3] = np.clip(g, 0, 1)[..., None]
    sheet[r * N:(r + 1) * N, c * N:(c + 1) * N, 3] = a * edge
lit = sheet[..., 0][sheet[..., 3] > 0.3]
scale = 0.92 / np.percentile(lit, 98)
sheet[..., :3] = np.clip(sheet[..., :3] * scale, 0, 1)
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "textures", "pbr", f"pbr_smoke_{kind}.png")
Image.fromarray((sheet * 255 + 0.5).astype(np.uint8), "RGBA").save(out, optimize=True)
print(kind, "densest", round(float(hidden), 2), "brightness scaled by", round(float(scale), 2), os.path.getsize(out) // 1024, "KB")
