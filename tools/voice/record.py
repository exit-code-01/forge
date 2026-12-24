"""Speaks tools/voice/lines.txt into assets/voice/<id>.mp3 and writes assets/voice/lines.lua.

    <venv>/python tools/voice/record.py <model folder> [id or prefix ...]

The model folder holds kokoro.onnx and voices.bin (Kokoro-82M v1.0, Apache-2.0; packages
kokoro-onnx, soundfile, scipy; ffmpeg on the path). Nothing of it ships with the game:
only the recordings do. With ids only those lines are spoken again.

KEEPER is one voice that a number moves: mood 0 is a calm woman close by; toward 0.6 she
speaks faster and a second voice grows under hers; at 1 it is deep, slow, and many.
"""
import json, os, subprocess, sys, tempfile
import numpy as np, soundfile as sf
from scipy.signal import butter, sosfilt, fftconvolve
from kokoro_onnx import Kokoro

SR = 24000
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
OUT = os.path.join(ROOT, "assets", "voice")
rng = np.random.default_rng(7)


def ramp(x, a, b):
    t = min(max((x - a) / (b - a), 0.0), 1.0)
    return t * t * (3 - 2 * t)


def band(x, lo, hi):
    return sosfilt(butter(2, [lo, hi], "bandpass", fs=SR, output="sos"), x)


def low(x, f, n=1):
    return sosfilt(butter(n, f, "lowpass", fs=SR, output="sos"), x)


def shift(x, semis):
    """Another pitch, the same length: resampled, then grains laid where they fit best."""
    r = 2 ** (semis / 12)
    n = int(len(x) / r)
    y = np.interp(np.arange(n) * r, np.arange(len(x)), x)
    w, hop, L = 1200, 300, len(x)
    win = np.hanning(w)
    o, total, last = np.zeros(L + w), np.zeros(L + w), None
    for p in range(0, L, hop):
        c = max(int(p * (n - w - 600) / max(L, 1)), 0)
        best = c
        if last is not None:
            fits = [(float(np.dot(y[q:q + hop], last)), q) for q in range(c, min(c + 480, n - w - hop), 8)]
            if fits:
                best = max(fits)[1]
        g = y[best:best + w]
        if len(g) < w:
            break
        o[p:p + w] += g * win
        total[p:p + w] += win
        last = y[best + hop:best + 2 * hop]
    return (o / np.maximum(total, 0.3))[:L]


def pitch(x):
    """The middle of a voice's notes, in Hz."""
    w, notes = 1600, []
    for i in range(0, len(x) - w, 800):
        g = x[i:i + w] * np.hanning(w)
        if np.sqrt((g ** 2).mean()) > 0.15 * np.abs(x).max() * 0.35:
            a = np.fft.irfft(np.abs(np.fft.rfft(g, 8192)) ** 2)[:w]
            q = SR // 260 + int(np.argmax(a[SR // 260:SR // 55]))
            if a[q] > 0.35 * a[0]:
                notes.append(SR / q)
    return float(np.median(notes))


def chorus(x, ms, depth, rate):
    t = np.arange(len(x))
    return np.interp(t - SR * (ms + depth * np.sin(2 * np.pi * rate * t / SR)) / 1000, t, x, left=0)


def hall(x, secs, wet, dark):
    n = int(SR * secs)
    ir = rng.standard_normal(n) * np.exp(-6.0 * np.arange(n) / n)
    ir[:int(0.012 * SR)] = 0
    ir = low(ir, dark)
    ir /= np.sqrt((ir ** 2).sum())
    y = np.concatenate([x, np.zeros(n)])
    w = fftconvolve(x, ir)
    y[:len(w)] += wet * w
    return y


def trim(x, level=0.006, keep=0.03):
    loud = np.flatnonzero(np.abs(x) > level * max(np.abs(x).max(), 1e-6) / 0.3)
    return x if not len(loud) else x[max(loud[0] - int(keep * SR), 0):loud[-1] + int(4 * keep * SR)]


def level(x, rms=0.11, peak=0.92):
    """As loud as every other line: by the energy of its spoken parts, softly limited."""
    f = 480
    e = np.sqrt((x[:len(x) // f * f].reshape(-1, f) ** 2).mean(1))
    x = x * rms / max(np.sqrt((e[e > 0.25 * e.max()] ** 2).mean()), 1e-6)
    return np.tanh(x / peak) * peak


def keeper(k, text, mood):
    """Below 0.6 the kind woman, more and more eager. Above it something else takes over her
    words: another speaker, six semitones down, an octave below that, metal in the throat, a
    far larger room. By 1.0 nothing of her is left but an echo that comes too early."""
    deep = ramp(mood, 0.60, 1.0)
    voice = 0.92 * ramp(mood, 0.60, 0.92)
    style = (1 - voice) * k.get_voice_style("bf_emma") + voice * k.get_voice_style("bm_george")
    speed = 0.89 + 0.17 * ramp(mood, 0.0, 0.60) - 0.27 * deep
    x = trim(np.asarray(k.create(text, voice=style, speed=speed, lang="en-gb")[0], np.float64))
    her = None
    if deep > 0.6:  # the echo of the first voice, faint, ahead of the new one
        her = trim(np.asarray(k.create(text, voice="bf_emma", speed=speed * 1.02, lang="en-gb")[0], np.float64))
    if deep > 0.02:
        x = shift(x, -5.0 * deep)
    under = 0.30 * ramp(mood, 0.10, 0.60) * (1 - deep)  # her second voice, a fifth below
    y = 0.85 * x + 0.24 * (1 - deep) * chorus(x, 11, 1.2, 0.35)
    if under > 0.01:
        y = y + under * low(shift(x, -7), 2600)
    if deep > 0.02:
        sub = shift(x, -12)
        metal = band(x * np.sign(np.sin(2 * np.pi * 33 * np.arange(len(x)) / SR)), 250, 3800)
        y = y + deep * (0.75 * low(chorus(sub, 18, 2.4, 0.19), 1800) + 0.30 * metal + 0.16 * chorus(shift(x, 7), 31, 3.0, 0.27))
        y = np.tanh((1 + 1.1 * deep) * y)
    buzz = x * np.sin(2 * np.pi * 62 * np.arange(len(x)) / SR)
    y = y + 0.14 * (1 - deep) * band(buzz, 500, 5000)
    if her is not None:
        lead = int(0.16 * SR)
        z = np.zeros(max(len(y) + lead, len(her)))
        z[lead:lead + len(y)] += y
        z[:len(her)] += 0.10 * band(her, 700, 5200)
        y = z
    return hall(y, 0.8 + 2.0 * deep, 0.13 + 0.17 * deep, 3600 - 1500 * deep)


def wren(k, text, _):  # a cheerful tinkerer; his loudspeaker is good, he built it himself
    x = trim(np.asarray(k.create(text.replace(" - ", ", "), voice="am_puck", speed=1.06, lang="en-us")[0], np.float64))
    y = 0.86 * x + 0.34 * band(x, 420, 4800)
    y = y + 0.06 * band(x * np.sign(np.sin(2 * np.pi * 47 * np.arange(len(x)) / SR)), 900, 4200)
    return hall(np.tanh(1.25 * y), 0.22, 0.06, 4500)


def bram(k, text, _):
    """An old freight unit that speaks when it must: slow, low, gravel in it, out of a tin chest."""
    style = 0.65 * k.get_voice_style("bm_lewis") + 0.35 * k.get_voice_style("am_onyx")
    style = np.broadcast_to(style[45:100].mean(0, keepdims=True), style.shape).astype(np.float32)  # (the model has another shade for every length of text)
    x = trim(np.asarray(k.create(text, voice=style, speed=0.80, lang="en-gb")[0], np.float64))
    x = shift(x, 12 * np.log2(79.0 / pitch(x)))  # every line on the same note, long or short
    t = np.arange(len(x)) / SR
    rasp = low(np.abs(rng.standard_normal(len(x))), 55)  # the loudness trembles, never twice alike
    rough = x * (0.72 + 0.56 * rasp / max(rasp.max(), 1e-6)) * (1 + 0.22 * np.sign(np.sin(2 * np.pi * 27 * t)))
    y = 0.70 * x + 0.45 * low(rough, 3000) + 0.22 * low(shift(x, -12), 900)
    y = np.tanh(1.5 * y) + 0.20 * band(np.tanh(4 * y), 260, 900)  # the chest it comes out of
    return hall(low(y, 5200), 0.30, 0.07, 3000)


def till(k, text, _):
    """A felling machine that has put its saw down: huge, very careful, out of a hollow chest."""
    style = 0.7 * k.get_voice_style("bm_daniel") + 0.3 * k.get_voice_style("bf_emma")
    x = trim(np.asarray(k.create(text, voice=style, speed=0.76, lang="en-gb")[0], np.float64))
    x = shift(x, -5.5)
    t = np.arange(len(x)) / SR
    hollow = band(chorus(x, 23, 1.6, 0.17), 110, 640)  # the housing it sounds in
    y = 0.72 * low(x, 4200) + 0.60 * hollow + 0.30 * low(shift(x, -12), 420) * (1 + 0.25 * np.sin(2 * np.pi * 5.3 * t))
    return hall(np.tanh(1.2 * y), 0.55, 0.12, 2600)


def tape(k, text, _):
    """A woman at a kitchen table, on a cassette that has lain in the damp for thirty years."""
    x = trim(np.asarray(k.create(text, voice="bf_isabella", speed=0.90, lang="en-gb")[0], np.float64))
    t = np.arange(len(x)) / SR
    wow = 0.0016 * np.sin(2 * np.pi * 0.7 * t) + 0.0004 * np.sin(2 * np.pi * 6.1 * t)  # seconds the motor is early or late
    x = np.interp(t + wow, t, x)
    y = np.tanh(2.2 * band(x, 260, 3400))
    drop = 1 - 0.55 * (low(np.abs(rng.standard_normal(len(x))), 2.2) > 0.86)  # the coating has come off here and there
    y = y * low(drop, 40)
    pad = int(0.35 * SR)
    y = np.concatenate([np.zeros(pad), y, np.zeros(pad)])
    return y + 0.020 * band(rng.standard_normal(len(y)), 900, 7000) + 0.006 * np.sin(2 * np.pi * 50 * np.arange(len(y)) / SR)


VOICES = {"TAPE": tape, "KEEPER": keeper, "WREN": wren, "BRAM": bram, "TILL": till}


def read_lines():
    who, mood, lines = None, 0.0, []
    for row in open(os.path.join(ROOT, "tools", "voice", "lines.txt"), encoding="utf-8"):
        row = row.strip()
        if not row or row[0] == "#":
            continue
        if row[0] == "@":
            _, who, m = row.split()
            mood = float(m)
            continue
        cells = [c.strip() for c in row.split("|")]
        lines.append((cells[0], who, float(cells[1]) if len(cells) == 3 else mood, cells[-1]))
    ids = [l[0] for l in lines]
    assert len(set(ids)) == len(ids), "an id is used twice"
    return lines


def main():
    folder, only = sys.argv[1], tuple(sys.argv[2:])
    k = Kokoro(os.path.join(folder, "kokoro.onnx"), os.path.join(folder, "voices.bin"))
    os.makedirs(OUT, exist_ok=True)
    note = os.path.join(OUT, "lines.lua")
    known = {}
    if os.path.exists(note):  # durations of the lines not spoken again
        for row in open(note, encoding="utf-8"):
            if row.startswith("  ["):
                known[row.split('"')[1]] = float(row.split("d = ")[1].split(",")[0])
    rows = []
    lines = read_lines()
    for name, who, mood, text in lines:
        path = os.path.join(OUT, name + ".mp3")
        if name not in known or not os.path.exists(path) or (only and name.startswith(only)):
            y = level(VOICES[who](k, text, mood))
            with tempfile.TemporaryDirectory() as t:
                wav = os.path.join(t, "a.wav")
                sf.write(wav, y.astype(np.float32), SR)
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav, "-map_metadata", "-1", "-b:a", "72k", path], check=True)
            known[name] = round(len(y) / SR, 2)
        rows.append(f'  ["{name}"] = {{ s = "{who}", d = {known[name]}, t = {json.dumps(text, ensure_ascii=False)}{", free = true" if who == "KEEPER" and mood >= 0.85 else ""} }},')
    with open(note, "w", encoding="utf-8", newline="\n") as f:
        f.write("-- Written by tools/voice/record.py from tools/voice/lines.txt. s: speaker, d: seconds, t: text, free: KEEPER after the relay.\n")
        f.write("VOICE_LINES = {\n" + "\n".join(rows) + "\n}\n")
    for old in os.listdir(OUT):
        if old.endswith(".mp3") and old[:-4] not in {l[0] for l in lines}:
            os.remove(os.path.join(OUT, old))
    print(len(rows), "lines,", round(sum(known[l[0]] for l in lines)), "s")


main()
