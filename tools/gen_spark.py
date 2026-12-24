"""SPARK's small voice: nine sounds, one for each thing he has to say (project-authored, CC0).

Run from anywhere:   python tools/gen_spark.py        writes assets/sounds/spark_*.wav

He is a machine that never learnt words: two detuned square-ish reeds through a small box, pitch that slides
the way a question or a sigh does, and a rotor's flutter under it. All seeds are fixed.
"""
import os
import wave

import numpy as np

SR = 44100
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "sounds")
rng = np.random.default_rng(41)


def slide(points, secs):
    """Pitch over time: (time 0..1, Hz), joined softly in log pitch."""
    t = np.linspace(0, 1, int(SR * secs), endpoint=False)
    x, y = zip(*points)
    p = np.interp(t, x, np.log2(y))
    k = int(SR * 0.012)
    kernel = np.hanning(k)
    return 2 ** np.convolve(np.pad(p, k, mode="edge"), kernel / kernel.sum(), mode="same")[k:-k]


def reed(f, open_, flutter=0.0, rough=0.0):
    """open_: 0 mouth closed .. 1 open (how much of the bright part comes through)."""
    n = len(f)
    t = np.arange(n) / SR
    f = f * (1 + flutter * np.sin(2 * np.pi * 27 * t) * 0.03)
    ph = 2 * np.pi * np.cumsum(f) / SR
    a = np.tanh(2.6 * np.sin(ph)) + 0.55 * np.tanh(2.2 * np.sin(1.006 * ph + 0.4))
    a += 0.22 * np.sin(2 * ph + 0.7 * np.sin(3 * ph))
    dark = np.sin(ph)
    s = dark * (1 - open_) * 0.9 + a * open_ * 0.6
    if rough:
        s += rough * rng.normal(0, 1, n) * np.abs(np.sin(ph * 0.5))
    return s


def env(n, a=0.012, r=0.05, shape=None):
    e = np.ones(n)
    na, nr = int(SR * a), int(SR * r)
    e[:na] = np.sin(np.linspace(0, np.pi / 2, na)) ** 2
    e[-nr:] *= np.cos(np.linspace(0, np.pi / 2, nr)) ** 2
    if shape is not None:
        e *= np.interp(np.linspace(0, 1, n), *zip(*shape))
    return e


def box(x):
    """The small shell he speaks through: two resonances, no bass, a short slap from the room."""
    n = len(x) + int(SR * 0.18)
    X = np.fft.rfft(np.pad(x, (0, n - len(x))))
    f = np.fft.rfftfreq(n, 1 / SR)
    g = 1 / (1 + (260 / np.maximum(f, 1)) ** 4) / (1 + (f / 6200) ** 4)
    for c, w, k in ((1150, 260, 1.1), (2650, 500, 0.8)):
        g = g * (1 + k * np.exp(-(((f - c) / w) ** 2)))
    y = np.fft.irfft(X * g, n)
    for d, k in ((0.021, 0.20), (0.037, 0.13), (0.061, 0.08)):
        m = int(SR * d)
        y[m:] += k * y[:-m]
    return y


def note(points, secs, mouth, a=0.012, r=0.05, shape=None, flutter=0.4, rough=0.0):
    f = slide(points, secs)
    return reed(f, np.interp(np.linspace(0, 1, len(f)), *zip(*mouth)), flutter, rough) * env(len(f), a, r, shape)


def gap(s):
    return np.zeros(int(SR * s))


def write(name, x, peak=0.62):
    x = box(np.asarray(x))
    x = x / np.max(np.abs(x)) * peak
    n = int(SR * 0.02)
    x[-n:] *= np.linspace(1, 0, n)
    with wave.open(os.path.join(OUT, name + ".wav"), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(SR)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    print("%-16s %.2f s" % (name, len(x) / SR))


def main():
    # hello: shy, then a little surer of himself
    write("spark_hello", np.concatenate([
        note([(0, 620), (0.6, 700), (1, 680)], 0.13, [(0, 0.1), (1, 0.4)], shape=[(0, 0.5), (1, 0.6)]), gap(0.09),
        note([(0, 700), (0.35, 1040), (1, 990)], 0.22, [(0, 0.2), (0.5, 0.9), (1, 0.5)])]))
    # curious: goes up at the end and stays there, open
    write("spark_curious", np.concatenate([
        note([(0, 760), (1, 720)], 0.10, [(0, 0.3), (1, 0.3)]), gap(0.05),
        note([(0, 700), (0.45, 740), (1, 1220)], 0.27, [(0, 0.2), (1, 0.8)], r=0.07)]))
    # happy: three quick ones, the last slides over the top
    write("spark_happy", np.concatenate([
        note([(0, 880), (1, 1010)], 0.075, [(0, 0.5), (1, 0.9)]), gap(0.03), note([(0, 1050), (1, 1210)], 0.075, [(0, 0.5), (1, 0.9)]), gap(0.03),
        note([(0, 1230), (0.4, 1640), (1, 1380)], 0.24, [(0, 0.6), (0.4, 1), (1, 0.3)], flutter=0.9)]))
    # look: "here! here!" - short, bright, twice the same
    one = note([(0, 1100), (0.3, 1420), (1, 1310)], 0.095, [(0, 0.4), (0.3, 1), (1, 0.6)])
    write("spark_look", np.concatenate([one, gap(0.075), one * 0.95]))
    # scared: a drop, shaking
    write("spark_scared", note([(0, 1500), (0.14, 1720), (0.4, 1010), (1, 640)], 0.36, [(0, 1), (0.4, 0.6), (1, 0.1)], flutter=3.6, rough=0.10, r=0.12))
    # sad: a long breath down
    write("spark_sad", note([(0, 760), (0.25, 800), (1, 430)], 0.62, [(0, 0.4), (0.3, 0.5), (1, 0.02)], r=0.22, flutter=0.8))
    # sleepy: he powers down half way, twice
    write("spark_sleepy", np.concatenate([
        note([(0, 520), (0.4, 560), (1, 380)], 0.42, [(0, 0.05), (0.4, 0.25), (1, 0.0)], a=0.08, r=0.2), gap(0.22),
        note([(0, 440), (1, 320)], 0.46, [(0, 0.1), (1, 0.0)], a=0.1, r=0.25) * 0.7]), 0.42)
    # effort: lifting what is too heavy
    write("spark_effort", np.concatenate([
        note([(0, 420), (0.7, 660), (0.85, 690), (1, 560)], 0.52, [(0, 0.3), (0.8, 0.9), (1, 0.4)], flutter=2.4, rough=0.16, shape=[(0, 0.4), (0.8, 1), (1, 0.6)]), gap(0.05),
        note([(0, 700), (1, 330)], 0.20, [(0, 0.6), (1, 0.0)], r=0.1)]))
    # wow: mouth opens and stays open
    write("spark_wow", note([(0, 560), (0.3, 620), (0.7, 1180), (1, 1090)], 0.46, [(0, 0.05), (0.7, 0.95), (1, 0.7)], a=0.03, r=0.14, flutter=0.6))
    # laugh: tumbles down in small steps
    write("spark_laugh", np.concatenate([np.concatenate([note([(0, f), (0.4, f * 1.13), (1, f * 0.97)], 0.062, [(0, 0.5), (0.4, 1), (1, 0.4)]) * (1 - 0.07 * i), gap(0.035)])
                                         for i, f in enumerate((1520, 1420, 1480, 1300, 1210, 1080))]))


if __name__ == "__main__":
    main()
