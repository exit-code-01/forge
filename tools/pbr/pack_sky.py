"""Turns a Poly Haven sky (.hdr, equirectangular, CC0) into the 8-bit panorama the engine's sky takes.

Run:  python tools/pbr/pack_sky.py <in.hdr> <out.jpg> [width]      (needs numpy and Pillow)

The sun becomes a soft white spot (the engine's key light is the real sun) and the exposure is set so that the
middle of the sky sits at 0.35 linear; scripts scale it with texture_intensity. Prints where the sun is, for
texture_yaw and the key light. The lower half is replaced by the horizon's colour, darkened: no level looks down
past its own ground, but reflections may. Sources: docs/ASSET_SOURCES.md.
"""
import sys

import numpy as np
from PIL import Image


def read_hdr(path):  # Radiance RGBE, new-style run lengths
    b = open(path, "rb").read()
    i = b.index(b"\n\n") + 2
    j = b.index(b"\n", i)
    _, h, _, w = b[i:j].split()
    h, w, p = int(h), int(w), j + 1
    out = np.empty((h, 4, w), np.uint8)
    for y in range(h):
        assert b[p] == 2 and b[p + 1] == 2 and (b[p + 2] << 8 | b[p + 3]) == w, "old-style .hdr"
        p += 4
        for c in range(4):
            x, row = 0, bytearray(w)
            while x < w:
                n = b[p]
                if n > 128:
                    n -= 128
                    row[x:x + n] = b[p + 1:p + 2] * n
                    p += 2
                else:
                    row[x:x + n] = b[p + 1:p + 1 + n]
                    p += 1 + n
                x += n
            out[y, c] = np.frombuffer(bytes(row), np.uint8)
    rgbe = out.transpose(0, 2, 1).astype(np.float32)
    return rgbe[..., :3] * np.exp2(rgbe[..., 3:] - 136)


def main(src, dst, width=4096):
    a = read_hdr(src)
    h, w = a.shape[:2]
    lum = a @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    small = lum[:h // 2 // 8 * 8, :w // 8 * 8].reshape(h // 2 // 8, 8, w // 8, 8).mean((1, 3))
    y, x = np.unravel_index(small.argmax(), small.shape)
    print(f"sun: azimuth {((x + .5) * 8 / w - .5) * 360:.1f} deg from forward (-Z), clockwise; elevation {90 - (y + .5) * 8 / h * 180:.1f} deg")
    a = a * (0.35 / np.median(lum[: h // 2]))
    glare = np.clip((a.max(-1, keepdims=True) - 2.0) / 4.0, 0, 1)  # sensors clip around the sun: let it go white
    a = a * (1 - glare) + a.max(-1, keepdims=True) * glare
    peak = a.max(-1, keepdims=True)  # shoulder on the brightest channel: keeps the hue of bright cloud
    a = a * (np.where(peak < 0.6, peak, 0.6 + 0.4 * (1 - np.exp(-(peak - 0.6) / 0.9))) / np.maximum(peak, 1e-6))
    horizon = a[h // 2 - 12:h // 2 - 2].mean((0, 1))
    t = np.clip((np.arange(h) - h // 2) / (h * 0.06), 0, 1)[:, None, None]
    a = a * (1 - t) + horizon * 0.45 * t
    srgb = np.where(a <= 0.0031308, a * 12.92, 1.055 * np.maximum(a, 1e-9) ** (1 / 2.4) - 0.055)
    srgb = srgb * 255 + np.random.default_rng(1).random(srgb.shape)  # dither: smooth skies band in 8 bits
    im = Image.fromarray(np.clip(srgb, 0, 255).astype(np.uint8))
    if w != width:
        im = im.resize((width, width // 2), Image.LANCZOS)
    im.save(dst, quality=90)
    print(dst, im.size, "horizon", horizon.round(2), "zenith", a[:40].mean((0, 1)).round(2))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 4096)
