#!/usr/bin/env python3
"""How loud KEEPER's lines are from moment to moment, for pictures that move with her voice.

    python tools/voice/levels.py [id ...]        needs numpy; ffmpeg on the path

Writes assets/voice/levels.lua: 30 values a second as letters, a (silent) .. z (loudest).
A picture that follows a line must not depend on a sound device, so this is worked out before.
"""
import os
import subprocess
import sys

import numpy as np

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
VOICE = os.path.join(ROOT, "assets", "voice")
RATE, FPS = 24000, 30
ids = sys.argv[1:] or ["r0.in", "r0.step"]
rows = []
for i in ids:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", os.path.join(VOICE, i + ".mp3"), "-f", "f32le", "-ac", "1",
                          "-ar", str(RATE), "-"], capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.float32)
    n = RATE // FPS
    x = np.pad(x, (0, -len(x) % n)).reshape(-1, n)
    level = np.sqrt((x * x).mean(1))
    level = (level / np.percentile(level, 97)).clip(0, 1) ** 0.7
    out = np.zeros(len(level))  # quick to rise, slower to fall: as a needle would
    for k, v in enumerate(level):
        out[k] = max(v, out[k - 1] * 0.80 if k else 0)
    rows.append(f'  ["{i}"] = "' + "".join(chr(97 + int(round(v * 25))) for v in out) + '",')
with open(os.path.join(VOICE, "levels.lua"), "w", encoding="utf-8", newline="\n") as f:
    f.write("-- Written by tools/voice/levels.py: how loud a line is, 30 letters a second, a .. z.\n")
    f.write("VOICE_LEVELS = {\n" + "\n".join(rows) + "\n}\n")
