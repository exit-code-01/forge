#!/usr/bin/env python3
"""The rustle of pushing through leaves (ADR-047) - own work, no samples. Needs numpy; deterministic.
  assets/sounds/rustle_1.wav .. rustle_3.wav   0.4 s each: filtered noise in many small crackles
Regenerate with:  python tools/gen_rustle.py
"""
import os
import wave

import numpy as np

RATE = 22050
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "sounds")


def rustle(seed):
    r = np.random.default_rng(seed)
    n = int(RATE * 0.4)
    f = np.fft.rfftfreq(n, 1 / RATE)
    # leaves: mostly 1.5 - 7 kHz, soft at both ends of that
    shape = np.exp(-((np.log2(np.maximum(f, 1) / 3300.0) / 1.3) ** 4))
    noise = np.fft.irfft(shape * np.exp(2j * np.pi * r.random(len(f))), n)
    noise /= np.abs(noise).max()
    t = np.arange(n) / RATE
    env = np.zeros(n)
    for _ in range(int(r.integers(26, 38))):  # single leaves and twigs
        at, fall = r.uniform(0.0, 0.3), r.uniform(0.006, 0.03)
        env += np.where(t >= at, np.exp(-(t - at) / fall), 0.0) * r.uniform(0.2, 1.0)
    env *= np.sin(np.pi * np.clip(t / 0.4, 0, 1)) ** 0.7  # one push: swells and is gone
    x = noise * env
    return x / np.abs(x).max() * 0.55


for i in (1, 2, 3):
    x = rustle(70 + i)
    with wave.open(os.path.join(OUT, f"rustle_{i}.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((x * 32767).astype("<i2").tobytes())
    print(f"rustle_{i}.wav: rms {np.sqrt((x ** 2).mean()):.3f}")
