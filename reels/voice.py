"""Step 3: voiceover with Kokoro (free, Apache-2.0, commercial use OK).

Returns one WAV file plus word timings, which we use for the captions.
"""
import os
import wave

import numpy as np

SR = 24000
VOICE = os.environ.get("KOKORO_VOICE", "af_heart")
SPEED = float(os.environ.get("KOKORO_SPEED", "1.0"))
GAP = 0.18  # short pause between parts, in seconds

_pipeline = None


def _kokoro(text):
    """Return (audio float32 array, [(word, start, end), ...]) for one part."""
    global _pipeline
    from kokoro import KPipeline  # imported lazily: heavy

    if _pipeline is None:
        _pipeline = KPipeline(lang_code="a")
    chunks, words, offset = [], [], 0.0
    for res in _pipeline(text, voice=VOICE, speed=SPEED):
        audio = res.audio.cpu().numpy() if hasattr(res.audio, "cpu") else np.asarray(res.audio)
        toks = getattr(res, "tokens", None) or []
        timed = [t for t in toks if getattr(t, "start_ts", None) is not None and t.text.strip()]
        if timed:
            for t in timed:
                if words and not t.text[0].isalnum() and words[-1]:
                    w, s, _ = words[-1]  # glue punctuation to the previous word
                    words[-1] = (w + t.text, s, offset + t.end_ts)
                else:
                    words.append((t.text, offset + t.start_ts, offset + t.end_ts))
        else:
            words += _even_timing(res.graphemes, offset, len(audio) / SR)
        chunks.append(audio)
        offset += len(audio) / SR
    return np.concatenate(chunks).astype(np.float32), words


def _silent(text):
    """Test engine: silence at ~2.6 words/second (used when Kokoro is unavailable)."""
    dur = max(1.0, len(text.split()) / 2.6)
    return np.zeros(int(dur * SR), dtype=np.float32), _even_timing(text, 0.0, dur)


def _even_timing(text, start, dur):
    ws = text.split()
    total = sum(len(w) + 2 for w in ws) or 1
    out, t = [], start
    for w in ws:
        d = dur * (len(w) + 2) / total
        out.append((w, t, t + d))
        t += d
    return out


def synthesize(segments, out_wav, engine=None):
    engine = engine or os.environ.get("TTS_ENGINE", "kokoro")
    fn = _kokoro if engine == "kokoro" else _silent
    pieces, t = [], 0.0
    for seg in segments:
        audio, words = fn(seg["text"])
        seg["start"] = t
        seg["words"] = [(w, t + s, t + e) for w, s, e in words]
        t += len(audio) / SR
        seg["end"] = t
        pieces += [audio, np.zeros(int(GAP * SR), dtype=np.float32)]
        t += GAP
    audio = np.concatenate(pieces)
    peak = np.abs(audio).max() or 1.0
    audio = (audio / peak * 0.89 * 32767).astype(np.int16)  # normalise loudness
    with wave.open(out_wav, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(audio.tobytes())
    return t
