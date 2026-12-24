"""Looks things up in a play-through that the game has written down (sandbox/src/PlayLog.hpp, ADR-049).

    python tools/dev/playlog.py                               the newest session: how long, where, deaths, marks
    python tools/dev/playlog.py --at 21:43 [--span 20]        pictures and log lines round that time (player's clock)
    python tools/dev/playlog.py --mark 2                      the same round the second F8 mark
    python tools/dev/playlog.py --near 768 -32 [--r 6]        whenever the player stood there
    python tools/dev/playlog.py --path [--land dam]           the way they walked, drawn from above
Options: --root <folder with playlog/ and play.log> (default: ../play, else .), --session <name or part>, --out <folder>.
Pictures are joined into one sheet (sheet.jpg); nothing is written into the session itself.
"""
import argparse
import csv
import datetime as dt
import math
import os
import re
import sys

from PIL import Image, ImageDraw


def secs(clock):
    p = [float(v) for v in clock.split(":")]
    return p[0] * 3600 + p[1] * 60 + (p[2] if len(p) > 2 else 0)


def load(folder):
    with open(os.path.join(folder, "trace.csv"), encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["t"] = secs(r["clock"])
        for k in ("x", "y", "z", "yaw", "pitch", "seconds", "speed", "ms"):
            r[k] = float(r[k])
    return rows


def log_lines(root, t0, t1, day):
    """play.log runs on UTC, the trace on the player's clock."""
    path = os.path.join(root, "playlog", day, "play.log")  # (PLAY.bat puts the log beside its pictures afterwards)
    if not os.path.exists(path):
        path = os.path.join(root, "play.log")
    if not os.path.exists(path):
        return []
    off = dt.datetime.now().astimezone().utcoffset().total_seconds()
    out = []
    for line in open(path, encoding="utf-8", errors="replace"):
        m = re.match(r"\[(\d\d:\d\d:\d\d\.\d+)\]", line)
        if m and t0 <= (secs(m.group(1)) + off) % 86400 <= t1:
            if not re.search(r"perf:|hitch:|imported|pipeline|game saved", line):
                t = (secs(m.group(1)) + off) % 86400
                out.append("%02d:%02d:%05.2f %s" % (t // 3600, t % 3600 // 60, t % 60, re.sub(r"^\[.*?\]\[FORGE\]\[\w+ *\] ?(\[lua\] )?", "", line.rstrip())))
    return out


def sheet(folder, rows, out, cols=4, w=480):
    rows = [r for r in rows if r["picture"] and os.path.exists(os.path.join(folder, r["picture"]))]
    if not rows:
        return None
    h = int(w * 9 / 16)
    page = Image.new("RGB", (cols * w, ((len(rows) + cols - 1) // cols) * (h + 34)), (14, 15, 18))
    d = ImageDraw.Draw(page)
    for i, r in enumerate(rows):
        x, y = (i % cols) * w, (i // cols) * (h + 34)
        page.paste(Image.open(os.path.join(folder, r["picture"])).resize((w, h), Image.LANCZOS), (x, y))
        d.text((x + 5, y + h + 3), "%s  %s  (%.1f %.1f %.1f) yaw %.0f %s%s" % (r["clock"], r["picture"][:4], r["x"], r["y"], r["z"], r["yaw"], r["view"], "  HOLDS " + r["held"] if r["held"] else ""), fill=(230, 232, 236))
        d.text((x + 5, y + h + 18), (r["event"] or r["prompt"] or r["state"])[:86], fill=(255, 190, 90) if r["event"] else (150, 160, 175))
    path = os.path.join(out, "sheet.jpg")
    page.save(path, quality=86)
    return path


def way(rows, out, land):
    pts = [r for r in rows if not land or r["state"].startswith(land)]
    if not pts:
        return None
    x0, x1 = min(p["x"] for p in pts) - 6, max(p["x"] for p in pts) + 6
    z0, z1 = min(p["z"] for p in pts) - 6, max(p["z"] for p in pts) + 6
    k = min(1500 / (x1 - x0), 1100 / (z1 - z0))
    im = Image.new("RGB", (int((x1 - x0) * k), int((z1 - z0) * k)), (18, 20, 24))
    d = ImageDraw.Draw(im)
    step = 10 if x1 - x0 < 300 else 50
    for gx in range(int(x0 // step) * step, int(x1) + step, step):
        d.line([((gx - x0) * k, 0), ((gx - x0) * k, im.height)], fill=(38, 42, 50))
        d.text(((gx - x0) * k + 2, 2), str(gx), fill=(110, 118, 130))
    for gz in range(int(z0 // step) * step, int(z1) + step, step):
        d.line([(0, (gz - z0) * k), (im.width, (gz - z0) * k)], fill=(38, 42, 50))
        d.text((2, (gz - z0) * k + 2), str(gz), fill=(110, 118, 130))
    lo, hi = min(p["y"] for p in pts), max(p["y"] for p in pts)
    for a, b in zip(pts, pts[1:]):
        if math.dist((a["x"], a["z"]), (b["x"], b["z"])) < 25:
            q = (b["y"] - lo) / max(hi - lo, 0.1)
            d.line([((a["x"] - x0) * k, (a["z"] - z0) * k), ((b["x"] - x0) * k, (b["z"] - z0) * k)], fill=(int(70 + 185 * q), int(150 + 40 * q), int(255 - 175 * q)), width=2)
    for p in pts:
        if p["event"].startswith(("died", "MARK", "hurt")):
            at = ((p["x"] - x0) * k, (p["z"] - z0) * k)
            d.ellipse([at[0] - 5, at[1] - 5, at[0] + 5, at[1] + 5], outline=(255, 90, 60), width=2)
            d.text((at[0] + 7, at[1] - 6), p["clock"][:5] + " " + p["event"][:30], fill=(255, 170, 120))
    path = os.path.join(out, "way.png")
    im.save(path)
    return path


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--root"), a.add_argument("--session", default=""), a.add_argument("--at"), a.add_argument("--span", type=float, default=16)
    a.add_argument("--mark", type=int), a.add_argument("--near", type=float, nargs=2), a.add_argument("--r", type=float, default=6)
    a.add_argument("--path", action="store_true"), a.add_argument("--land", default=""), a.add_argument("--out", default=".")
    a = a.parse_args()
    root = a.root or next((r for r in ("../play", ".") if os.path.isdir(os.path.join(r, "playlog"))), ".")
    have = sorted(d for d in os.listdir(os.path.join(root, "playlog")) if a.session in d) if os.path.isdir(os.path.join(root, "playlog")) else []
    if not have:
        sys.exit("no session in %s/playlog" % root)
    folder = os.path.join(root, "playlog", have[-1])
    rows = load(folder)
    os.makedirs(a.out, exist_ok=True)
    print("session %s: %d pictures, %s to %s" % (have[-1], len(rows), rows[0]["clock"], rows[-1]["clock"]))
    if a.path:
        print("drawn:", way(rows, a.out, a.land))
        return
    at = None
    if a.mark:
        at = next((r["t"] for r in rows if "MARK %d" % a.mark in r["event"]), None)
    elif a.at:
        at = secs(a.at)
    if at is not None:
        pick = [r for r in rows if abs(r["t"] - at) <= a.span]
        print("pictures:", sheet(folder, pick, a.out))
        for line in log_lines(root, at - a.span, at + a.span, have[-1]):
            print(" ", line[:190])
        return
    if a.near:
        pick = [r for r in rows if math.hypot(r["x"] - a.near[0], r["z"] - a.near[1]) <= a.r]
        print("%d moments there: %s" % (len(pick), ", ".join(r["clock"] for r in pick[:24])))
        print("pictures:", sheet(folder, pick[:32], a.out))
        return
    last = None
    for r in rows:
        place = "; ".join(r["state"].split("; ")[:2])
        if place != last:
            print("  %s  %s" % (r["clock"], place))
            last = place
        if r["event"] and not r["event"].startswith("checkpoint"):
            print("  %s      %s   (%.1f %.1f %.1f)" % (r["clock"], r["event"], r["x"], r["y"], r["z"]))
    slow = [r for r in rows if r["ms"] > 40]
    if slow:
        print("slow frames in %d pictures, worst %.0f ms at %s" % (len(slow), max(r["ms"] for r in slow), max(slow, key=lambda r: r["ms"])["clock"]))


if __name__ == "__main__":
    main()
