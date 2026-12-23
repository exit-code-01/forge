#!/usr/bin/env python3
"""Generates the Surface's own sounds (ADR-038) - own work, no samples. Needs numpy; deterministic.
  assets/sounds/valley_loop.wav   16 s seamless: wind over rock with slow gusts, a few birds far off
  assets/sounds/birds.wav         3.4 s: two birds answering each other (the head-house door opens)
  assets/sounds/lift_groan.wav    1.8 s: the freight lift takes the load: a jolt, stressed steel, a rattle
  assets/sounds/door_roll.wav     2.0 s: a heavy sliding door on its rail
Regenerate with:  python tools/gen_srf_sounds.py
"""
import os
import wave

import numpy as np

RATE = 22050
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "sounds")


def write(name, x):
    x = np.clip(x, -1, 1)
    with wave.open(os.path.join(OUT, name), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((x * 32767).astype("<i2").tobytes())
    print(f"{name}: {len(x) / RATE:.1f} s, peak {np.abs(x).max():.2f}, rms {np.sqrt((x ** 2).mean()):.3f}")


def band(r, n, lo, hi, slope=0.0):
    """Noise between two frequencies, seamless when repeated (made from a spectrum)."""
    f = np.fft.rfftfreq(n, 1 / RATE)
    a = np.exp(-((np.log2(np.maximum(f, 1) / np.sqrt(lo * hi)) / (0.5 * np.log2(hi / lo))) ** 4)) * np.maximum(f, 1) ** slope
    a[0] = 0
    x = np.fft.irfft(a * np.exp(2j * np.pi * r.random(len(f))), n)
    return x / np.abs(x).max()


def bird(r, base, kind):
    """One short phrase: a row of fast sweeps with a little vibrato."""
    out = []
    for _ in range(r.integers(3, 7)):
        n = int(RATE * r.uniform(0.05, 0.13))
        t = np.linspace(0, 1, n)
        sweep = base * (1 + r.uniform(-0.05, 0.05)) * (1 + (0.22 * np.sin(np.pi * t) if kind else 0.28 * (0.5 - t)) + 0.03 * np.sin(2 * np.pi * 9 * t))
        s = np.sin(2 * np.pi * np.cumsum(sweep) / RATE) + 0.18 * np.sin(4 * np.pi * np.cumsum(sweep) / RATE)
        out += [s * np.sin(np.pi * t) ** 1.5 * r.uniform(0.6, 1), np.zeros(int(RATE * r.uniform(0.03, 0.09)))]
    return np.concatenate(out)


def distant(x, r, ms=60, wet=0.5):  # early reflections off the cliffs
    y = np.concatenate([x, np.zeros(RATE // 2)])
    for _ in range(9):
        d = int(RATE * r.uniform(0.02, ms / 1000 * 6))
        y[d:] += wet * r.uniform(0.1, 0.5) * np.concatenate([x, np.zeros(RATE // 2)])[:len(y) - d]
    return y


def valley():
    r, n = np.random.default_rng(12), RATE * 16
    t = np.arange(n) / n
    gust = 0.55 + 0.25 * np.sin(2 * np.pi * (t * 2 + 0.1)) + 0.20 * np.sin(2 * np.pi * (t * 5 + 0.4))
    x = 0.30 * band(r, n, 90, 420, -0.6) * gust + 0.10 * band(r, n, 500, 1500, -0.4) * gust ** 2
    for at, base, level in ((1.7, 3400, .035), (4.9, 2900, .022), (5.6, 3500, .03), (9.2, 4100, .016), (11.8, 3300, .034), (12.7, 2850, .022), (14.6, 3900, .014)):
        b = distant(bird(r, base, base < 3000), r) * level
        i = (int(at * RATE) + np.arange(len(b))) % n
        np.add.at(x, i, b)
    write("valley_loop.wav", x * 1.6)


def birds():
    r = np.random.default_rng(31)
    x = np.zeros(int(RATE * 3.4))
    for at, base, level in ((0.15, 3500, .30), (1.25, 2900, .22), (2.0, 3600, .26)):
        b = distant(bird(r, base, base < 3000), r) * level
        i = int(at * RATE)
        x[i:i + len(b)] += b[:len(x) - i]
    write("birds.wav", x)


def groan():
    r, n = np.random.default_rng(8), int(RATE * 1.8)
    t = np.arange(n) / RATE
    f = 74 + 26 * np.sin(2 * np.pi * 0.7 * t) + 9 * np.sin(2 * np.pi * 3.1 * t)
    ph = 2 * np.pi * np.cumsum(f) / RATE
    steel = (np.sin(ph) + 0.6 * np.sin(2.76 * ph) + 0.35 * np.sin(5.4 * ph + np.sin(ph))) * np.exp(-((t - 0.65) / 0.42) ** 2)
    jolt = np.sin(2 * np.pi * 46 * t * (1 - 0.15 * t)) * np.exp(-t * 7) + 0.5 * band(r, n, 200, 1800) * np.exp(-t * 26)
    rattle = band(r, n, 900, 3600) * np.clip(np.sin(2 * np.pi * 17 * t), 0, 1) ** 6 * np.exp(-((t - 1.0) / 0.4) ** 2)
    write("lift_groan.wav", 0.62 * jolt + 0.22 * steel + 0.14 * rattle)


def roll():
    r, n = np.random.default_rng(9), int(RATE * 2.0)
    t = np.arange(n) / RATE
    env = np.clip(t / 0.25, 0, 1) * np.clip((1.75 - t) / 0.2, 0, 1)
    x = env * (0.35 * band(r, n, 60, 260) + 0.16 * band(r, n, 700, 2600) * (0.4 + 0.6 * np.clip(np.sin(2 * np.pi * 11 * t), 0, 1)))
    stop = t > 1.72
    u = t[stop] - 1.72
    x[stop] += 0.55 * np.sin(2 * np.pi * 62 * u) * np.exp(-u * 16) + 0.3 * band(r, stop.sum(), 300, 2400) * np.exp(-u * 40)
    write("door_roll.wav", x)


if __name__ == "__main__":
    valley(), birds(), groan(), roll()
