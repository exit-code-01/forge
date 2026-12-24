#!/usr/bin/env python3
"""Generates the sounds of the opening (assets/scripts/title.lua, boot.lua) into assets/sounds.

Filtered noise, sines and an echo made of noise; no samples used. Our own work, CC0.
Deterministic; regenerate with:  python tools/gen_opening_sounds.py        needs numpy
"""
import os
import wave

import numpy as np

RATE = 22050
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "sounds")
rng = np.random.default_rng(23)


def clock(seconds):
    return np.arange(int(RATE * seconds)) / RATE


def noise(n):
    return rng.uniform(-1, 1, n)


def low(x, hz):  # one pole, enough to take the edge off
    a = np.exp(-2 * np.pi * hz / RATE)
    out, last = np.empty_like(x), 0.0
    for i, v in enumerate(x):
        last = v * (1 - a) + last * a
        out[i] = last
    return out


def high(x, hz):
    return x - low(x, hz)


def sweep(hz):  # a tone of changing pitch
    return np.sin(2 * np.pi * np.cumsum(hz) / RATE)


def hall(x, seconds, share, tone=2600):  # a large empty room with water in it
    t = clock(seconds)
    tail = low(noise(len(t)), tone) * np.exp(-t * 5.2 / seconds) * np.minimum(t / 0.012, 1)
    tail /= np.sqrt((tail ** 2).sum())
    n = len(x) + len(tail)
    size = 1 << int(np.ceil(np.log2(n)))
    wet = np.fft.irfft(np.fft.rfft(x, size) * np.fft.rfft(tail, size), size)[:n]
    return np.pad(x, (0, len(tail))) + share * wet


def write(name, x, peak):
    x = np.asarray(x, float)
    x = x / np.abs(x).max() * peak
    n = min(400, len(x))
    x[-n:] *= np.linspace(1, 0, n)  # no click at the end
    with wave.open(os.path.join(OUT, name), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((x * 32767).astype("<i2").tobytes())
    print(f"{name}: {len(x) / RATE:.2f} s")


# A ceiling lamp goes out: the relay, the hum that sinks, the tube's glass ticking as it cools.
t = clock(0.55)
x = 0.9 * noise(len(t)) * np.exp(-t * 420) + 0.5 * np.sin(2 * np.pi * 880 * t) * np.exp(-t * 90)
x += 0.55 * np.sign(sweep(100 * np.exp(-t * 1.6))) * 0.4 * np.exp(-t * 11)
x += 0.8 * sweep(75 - 40 * t) * np.exp(-t * 14)
for at, hz in ((0.19, 5200), (0.31, 4300)):
    k = np.maximum(t - at, 0)
    x += 0.10 * (t >= at) * np.sin(2 * np.pi * hz * k) * np.exp(-k * 160)
write("lamp_out.wav", hall(low(x, 6500), 0.5, 0.30), 0.62)

# A picture tears: a tone and noise held in steps that change their mind.
t = clock(0.42)
x, i = np.zeros(len(t)), 0
while i < len(t):
    n = int(RATE * rng.uniform(0.006, 0.034))
    kind = rng.random()
    s = np.arange(n) / RATE
    if kind < 0.45:
        part = np.repeat(noise(n // 6 + 1), 6)[:n]
    elif kind < 0.8:
        part = np.sign(np.sin(2 * np.pi * rng.choice([110, 220, 440, 1320, 1760]) * s))
    else:
        part = np.zeros(n)
    x[i:i + n] = (part * rng.uniform(0.3, 1.0))[:len(x) - i]
    i += n
write("tear.wav", low(x, 5200) * np.exp(-t * 4.5), 0.50)

# One drop falls into deep water below a high ceiling.
t = clock(0.30)
x = sweep(620 + 900 * np.minimum(t / 0.05, 1) ** 2) * np.exp(-t * 34) * np.minimum(t / 0.002, 1)
k = np.maximum(t - 0.085, 0)
x += 0.5 * (t >= 0.085) * sweep(900 + 1500 * k / 0.05) * np.exp(-k * 60)
write("drop.wav", hall(x, 1.9, 0.55, 3400), 0.50)

# Too much current: it builds, cracks, and leaves the room ringing.
build, crack = 0.62, 0.9
t = clock(build)
k = t / build
buzz = sum(np.sin(2 * np.pi * 50 * h * t + h) / h ** 0.7 for h in range(1, 26)) * k ** 2.2
buzz *= 0.75 + 0.25 * np.sign(np.sin(2 * np.pi * (9 + 26 * k) * t))
whine = 0.5 * sweep(700 + 3300 * k ** 2) * k ** 3
t = clock(crack)
burst = 3.0 * noise(len(t)) * np.exp(-t * 26) + 3.4 * sweep(120 * np.exp(-t * 5) + 27) * np.exp(-t * 4.2)
snaps = high(noise(len(t)), 2500) * (rng.random(len(t)) > 0.9965) * 9
burst += low(snaps, 7000) * np.exp(-t * 3.5)
write("surge.wav", hall(np.concatenate([0.24 * buzz + 0.3 * whine, burst]), 2.4, 0.50, 1800), 0.92)

# Sparks go out on the water, one after the other.
t = clock(1.7)
x = np.zeros(len(t))
for _ in range(13):
    at, n = rng.uniform(0.02, 1.35), int(RATE * rng.uniform(0.05, 0.16))
    i = int(at * RATE)
    s = np.arange(n) / RATE
    x[i:i + n] += (high(noise(n), 3200) * np.exp(-s * 38) * rng.uniform(0.3, 1) * np.minimum(s / 0.004, 1))[:len(x) - i]
write("sizzle.wav", hall(x, 1.0, 0.25, 5000), 0.34)

# The eye's screen comes on: a dull blow, and a tone that finds its height.
t = clock(1.1)
x = 1.2 * sweep(150 * np.exp(-t * 9) + 38) * np.exp(-t * 6)
x += 0.35 * sweep(300 + 2100 * (1 - np.exp(-t * 7))) * np.exp(-t * 3.4) * np.minimum(t / 0.05, 1)
x += 0.5 * noise(len(t)) * np.exp(-t * 60)
write("boot_in.wav", low(x, 5200), 0.72)

# A letter is written; a value settles.
t = clock(0.030)
write("tick.wav", high(noise(len(t)), 1800) * np.exp(-t * 260) + 0.7 * np.sin(2 * np.pi * 1900 * t) * np.exp(-t * 190), 0.30)

# More power arrives: a swell with a hard front, an open fifth.
t = clock(0.85)
env = np.minimum(t / 0.018, 1) * np.exp(-t * 4.6)
x = sum(np.sin(2 * np.pi * 73.4 * h * t * (1 + 0.004 * np.sin(2 * np.pi * 5 * t))) / h for h in (1, 1.5, 2, 3, 4, 6))
x = x * env + 0.8 * noise(len(t)) * np.exp(-t * 120) + 0.9 * sweep(110 * np.exp(-t * 7) + 44) * np.exp(-t * 8)
write("feed.wav", low(x, 3600), 0.66)

# The memory is searched: a head that steps over fourteen places and finds nothing to read.
step = 0.115
t = clock(step * 14 + 0.25)
x = np.zeros(len(t))
for n in range(14):
    i = int(n * step * RATE)
    s = np.arange(int(0.10 * RATE)) / RATE
    part = np.sign(np.sin(2 * np.pi * (190 + 24 * (n % 5)) * s)) * np.exp(-s * 55) * 0.8
    grain = np.repeat(noise(len(s) // 5 + 1), 5)[:len(s)] * (s > 0.018) * (s < 0.085) * 0.33
    x[i:i + len(s)] += part + grain
x[int(14 * step * RATE):] += 0.7 * np.sin(2 * np.pi * 98 * clock(0.3)[:len(x) - int(14 * step * RATE)])
write("search.wav", low(x, 3300), 0.36)

# A lens looks for its focus: past it, back, there.
t = clock(0.95)
hz = np.interp(t, [0, 0.30, 0.42, 0.62, 0.72, 0.95], [420, 1250, 1250, 700, 860, 860])
env = np.interp(t, [0, 0.03, 0.30, 0.36, 0.43, 0.46, 0.60, 0.64, 0.68, 0.70, 0.78, 0.82, 0.95],
                [0, 1, 1, 0.1, 0.1, 1, 1, 0.1, 0.1, 0.8, 0.8, 0, 0])
x = (0.6 * sweep(hz) + 0.4 * np.sign(sweep(hz / 2)) + 0.35 * high(noise(len(t)), 2500)) * env
k = np.maximum(t - 0.80, 0)
x += 1.3 * (t >= 0.80) * noise(len(t)) * np.exp(-k * 300)
write("focus.wav", low(x, 4200), 0.34)

# The glass will not move: a blow, and rubber that holds on.
t = clock(0.62)
x = 1.5 * sweep(120 * np.exp(-t * 11) + 46) * np.exp(-t * 13) + 0.8 * noise(len(t)) * np.exp(-t * 90)
hz = 330 + 160 * t + 28 * np.sin(2 * np.pi * 31 * t)
x += 0.45 * np.sign(sweep(hz)) * np.interp(t, [0, 0.07, 0.12, 0.40, 0.55, 0.62], [0, 0, 1, 0.7, 0, 0])
write("glass_stick.wav", hall(low(x, 2600), 0.6, 0.30), 0.62)

# One finger of the glove: a small motor there, and its stop.
t = clock(0.20)
hz = np.interp(t, [0, 0.05, 0.15, 0.20], [500, 980, 900, 420])
x = (0.6 * np.sign(sweep(hz)) + 0.5 * sweep(2 * hz)) * np.interp(t, [0, 0.02, 0.14, 0.17, 0.2], [0, 1, 0.8, 0, 0])
k = np.maximum(t - 0.155, 0)
x += 1.6 * (t >= 0.155) * noise(len(t)) * np.exp(-k * 260)
write("servo.wav", low(x, 3800), 0.30)
