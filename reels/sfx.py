"""Synthesised sound effects (made from maths, so no licence issues): whoosh, pop, ding."""
import wave

import numpy as np

SR = 48000


def _env(n, attack=0.01, release=None):
    t = np.linspace(0, 1, n)
    a = np.clip(t / max(attack, 1e-3), 0, 1)
    r = (1 - t) ** (release or 2)
    return a * r


def whoosh(dur=0.45):
    n = int(SR * dur)
    noise = np.random.default_rng(1).standard_normal(n)
    # sweep a simple resonant band-pass from low to high
    out = np.zeros(n)
    y1 = y2 = 0.0
    for i in range(n):
        f = 300 + 3500 * (i / n) ** 1.5
        w = 2 * np.pi * f / SR
        r = 0.97
        y = noise[i] * (1 - r) + 2 * r * np.cos(w) * y1 - r * r * y2
        y2, y1 = y1, y
        out[i] = y
    env = np.sin(np.linspace(0, np.pi, n)) ** 2
    out = out * env
    return out / (np.abs(out).max() or 1) * 0.5


def pop(dur=0.09):
    n = int(SR * dur)
    t = np.arange(n) / SR
    f = 900 - 500 * t / dur
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(n, 0.02, 4) * 0.45


def ding(dur=0.7):
    n = int(SR * dur)
    t = np.arange(n) / SR
    s = np.sin(2 * np.pi * 1320 * t) + 0.5 * np.sin(2 * np.pi * 1980 * t) + 0.25 * np.sin(2 * np.pi * 2640 * t)
    return s * _env(n, 0.005, 5) * 0.25


def impact(dur=1.2):
    n = int(SR * dur)
    t = np.arange(n) / SR
    f = 38 + 90 * np.exp(-t * 18)
    boom = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 3.2)
    noise = np.random.default_rng(9).standard_normal(n) * np.exp(-t * 22) * 0.35
    s = boom + noise
    return s / np.abs(s).max() * 0.9


def riser(dur=0.9):
    n = int(SR * dur)
    t = np.arange(n) / SR
    f = 300 + 2200 * (t / dur) ** 2
    s = np.sin(2 * np.pi * np.cumsum(f) / SR) * 0.15 + np.random.default_rng(4).standard_normal(n) * 0.12
    return s * (t / dur) ** 2 * 0.6


def track(segments, total, path):
    buf = np.zeros(int(SR * (total + 1)))
    w, p, d = whoosh(), pop(), ding()
    hit, rise = impact(), riser()

    def put(sound, t):
        i = max(0, int(t * SR))
        j = min(len(buf), i + len(sound))
        buf[i:j] += sound[: j - i]

    tick = pop() * 0.45
    thud = impact()[: int(0.25 * SR)] * 0.35
    for k, seg in enumerate(segments):
        words = seg.get("words") or []
        if seg["kind"] == "hook":  # a soft thud as each hook word slams on screen
            for wd in words[1:8]:
                put(thud, wd[1])
        else:  # a light tick when a highlighted word is spoken (it pops on screen too)
            hl = {h.lower().strip(".,!?") for h in seg.get("highlight", [])}
            for wd in words:
                if wd[0].lower().strip(".,!?") in hl:
                    put(tick, wd[1])
        if k > 0:
            put(w, seg["start"] - 0.2)
        if seg["kind"] == "hook":
            put(hit, max(0.0, seg["start"]))
            if len(segments) > 1:
                put(rise, segments[1]["start"] - len(rise) / SR)
        elif seg.get("on_screen"):
            put(p, seg["start"] + 0.05)
        if seg["kind"] == "cta":
            put(d, seg["start"] + 0.9)
    buf = np.clip(buf, -1, 1)
    with wave.open(path, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(SR)
        f.writeframes((buf * 32767).astype(np.int16).tobytes())
    return path
