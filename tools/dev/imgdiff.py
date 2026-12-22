"""Compare two screenshot sets (tools/dev/shot_gfx.sh).

  python imgdiff.py <before> <after> [--noise <before2>] [--mask x0,y0,x1,y1] [--out dir]

before/after are folders (images matched by file name) or two image files.
Prints per image the mean and 99th-percentile absolute difference (0..255, the
largest of R, G, B per pixel) outside the masks, and writes <out>/<name>.png:
before | after | difference x8 (masked pixels tinted blue).

Masks: the HUD text rows (top and bottom strips), any --mask rectangle (in
fractions of the image, repeatable), and with --noise a second "before" capture:
pixels that already differ between the two (timer digits, SPARK, animated
characters, particles) are ignored.
"""
import argparse
import os
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFilter

HUD = [(0.0, 0.0, 0.34, 0.11), (0.66, 0.0, 1.0, 0.11), (0.25, 0.86, 0.75, 1.0)]


def max_diff(a, b):
    r, g, bl = ImageChops.difference(a, b).split()
    return ImageChops.lighter(ImageChops.lighter(r, g), bl)


def pairs(before, after):
    if os.path.isfile(before):
        yield os.path.basename(after), before, after
        return
    for name in sorted(os.listdir(before)):
        if name.lower().endswith(".png"):
            yield name, os.path.join(before, name), os.path.join(after, name)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("before")
    ap.add_argument("after")
    ap.add_argument("--noise")
    ap.add_argument("--mask", action="append", default=[])
    ap.add_argument("--out", default="imgdiff_out")
    args = ap.parse_args()
    rects = HUD + [tuple(float(v) for v in m.split(",")) for m in args.mask]
    os.makedirs(args.out, exist_ok=True)
    failed = False
    print(f"{'image':<22}{'mean':>7}{'p99':>6}{'>2':>8}{'masked':>8}")
    for name, pa, pb in pairs(args.before, args.after):
        if not os.path.isfile(pb):
            print(f"{name:<22} MISSING in after")
            failed = True
            continue
        a, b = Image.open(pa).convert("RGB"), Image.open(pb).convert("RGB")
        if a.size != b.size:
            print(f"{name:<22} size {a.size} vs {b.size}")
            failed = True
            continue
        w, h = a.size
        mask = Image.new("L", a.size, 0)
        draw = ImageDraw.Draw(mask)
        for x0, y0, x1, y1 in rects:
            draw.rectangle([x0 * w, y0 * h, x1 * w, y1 * h], fill=255)
        if args.noise:
            other = os.path.join(args.noise, name) if os.path.isdir(args.noise) else args.noise
            if os.path.isfile(other):
                noisy = max_diff(a, Image.open(other).convert("RGB"))
                noisy = noisy.point(lambda v: 255 if v > 2 else 0).filter(ImageFilter.MaxFilter(9))
                mask = ImageChops.lighter(mask, noisy)
        diff = max_diff(a, b)
        kept = ImageChops.invert(mask)
        hist = diff.histogram(kept)
        count = max(sum(hist), 1)
        mean = sum(v * n for v, n in enumerate(hist)) / count
        acc, p99 = 0, 0
        for v, n in enumerate(hist):
            acc += n
            if acc >= 0.99 * count:
                p99 = v
                break
        over = 100.0 * sum(hist[3:]) / count
        print(f"{name:<22}{mean:7.2f}{p99:6d}{over:7.2f}%{100.0 * (1 - sum(hist) / (w * h)):7.1f}%")
        shown = diff.point(lambda v: min(v * 8, 255)).convert("RGB")
        shown.paste(Image.new("RGB", a.size, (0, 0, 90)), (0, 0), mask)
        side = Image.new("RGB", (w * 3, h))
        for i, img in enumerate((a, b, shown)):
            side.paste(img, (i * w, 0))
        side.save(os.path.join(args.out, name))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
