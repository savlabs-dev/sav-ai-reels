"""Original background music, generated from maths (no licence issues).

A calm, modern 'tech' bed: minor-key synth pad, soft sub kick, light hi-hats, gentle pluck arpeggio.
If you put your own tracks in assets/music/ (mp3/wav), one is picked at random instead.
"""
import glob
import os
import random
import wave

import numpy as np

SR = 44100
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "music")

# A minor - F - C - G  (and a couple of alternatives so days sound different)
PROGRESSIONS = [
    [[57, 60, 64], [53, 57, 60], [48, 52, 55], [55, 59, 62]],
    [[50, 53, 57], [46, 50, 53], [53, 57, 60], [48, 52, 55]],
    [[52, 55, 59], [48, 52, 55], [55, 59, 62], [50, 54, 57]],
]


def _hz(n):
    return 440.0 * 2 ** ((n - 69) / 12)


def _lowpass(x, cutoff):
    a = np.exp(-2 * np.pi * cutoff / SR)
    y = np.empty_like(x)
    acc = 0.0
    # vectorised one-pole via cumulative trick is unstable; chunked loop is fast enough for ~40 s
    for i in range(len(x)):
        acc = (1 - a) * x[i] + a * acc
        y[i] = acc
    return y


def generate(duration, seed=None, bpm=112, drop=None):
    rng = random.Random(seed)
    prog = rng.choice(PROGRESSIONS)
    n = int(SR * (duration + 1))
    t = np.arange(n) / SR
    beat = 60 / bpm
    bar = beat * 4
    out = np.zeros(n)
    # pad
    pad = np.zeros(n)
    for b in range(int(duration / bar) + 2):
        chord = prog[b % len(prog)]
        s, e = int(b * bar * SR), min(n, int((b + 1) * bar * SR) + int(0.3 * SR))
        if s >= n:
            break
        tt = t[s:e] - b * bar
        env = np.minimum(1, tt / 0.6) * np.minimum(1, (e / SR - b * bar - tt) / 0.4)
        for note in chord:
            f = _hz(note)
            for det in (-0.12, 0.12):
                ph = 2 * np.pi * f * (1 + det / 100) * tt
                pad[s:e] += (np.sin(ph) + 0.35 * np.sin(2 * ph) + 0.15 * np.sin(3 * ph)) * env * 0.08
    out += _lowpass(pad, 1400)
    # pluck arpeggio (16ths)
    step = beat / 2
    for k in range(int(duration / step)):
        chord = prog[int(k * step / bar) % len(prog)]
        note = chord[[0, 1, 2, 1][k % 4]] + 12
        s = int(k * step * SR)
        L = int(0.25 * SR)
        if s + L >= n:
            break
        tt = np.arange(L) / SR
        out[s:s + L] += np.sin(2 * np.pi * _hz(note) * tt) * np.exp(-tt * 14) * 0.07
    # kick, claps on 2 and 4, hats on off-beats
    for k in range(int(duration / beat)):
        s = int(k * beat * SR)
        live = drop is None or k * beat >= drop
        if k % 4 == 0 or live:  # sparse before the drop, four-on-the-floor after
            L = int(0.35 * SR)
            if s + L < n:
                tt = np.arange(L) / SR
                f = 55 + 70 * np.exp(-tt * 30)
                out[s:s + L] += np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt * 9) * 0.35
        if live and k % 2 == 1:  # clap on 2 and 4 once the beat drops
            L = int(0.12 * SR)
            if s + L < n:
                noise = np.random.default_rng(1000 + k).standard_normal(L)
                bp = noise - _lowpass(noise, 900)
                out[s:s + L] += _lowpass(bp, 5000) * np.exp(-np.arange(L) / SR * 32) * 0.16
        hs = s + int(beat / 2 * SR)
        L = int(0.05 * SR)
        if hs + L < n:
            noise = np.random.default_rng(k).standard_normal(L)
            hp = noise - _lowpass(noise, 6000)
            out[hs:hs + L] += hp * np.exp(-np.arange(L) / SR * 80) * 0.05
    fade = int(1.5 * SR)
    out[:int(0.4 * SR)] *= np.linspace(0, 1, int(0.4 * SR))
    out[-fade:] *= np.linspace(1, 0, fade)
    return out / (np.abs(out).max() or 1) * 0.8


def track(duration, path, seed=None, drop=None):
    files = sorted(glob.glob(os.path.join(ROOT, "*.mp3")) + glob.glob(os.path.join(ROOT, "*.wav")))
    if files:
        return random.Random(seed).choice(files)
    x = generate(duration, seed, drop=drop)
    st = np.stack([x, np.roll(x, int(0.012 * SR))], 1)  # tiny stereo widening
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((st * 32767).astype(np.int16).tobytes())
    return path
