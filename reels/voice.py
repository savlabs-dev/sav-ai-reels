"""Step 3: voiceover with Kokoro (free, Apache-2.0, commercial use OK).

Returns one WAV file plus word timings, which we use for the captions.
"""
import os
import re
import wave

import numpy as np

SR = 24000
VOICE = os.environ.get("KOKORO_VOICE", "af_heart")
LANGUAGE = os.environ.get("LANGUAGE", "en")
EDGE_VOICE = os.environ.get("EDGE_VOICE") or {"te": "te-IN-MohanNeural"}.get(LANGUAGE, "en-US-AndrewMultilingualNeural")
EDGE_RATE = os.environ.get("EDGE_RATE", "+14%" if os.environ.get("LANGUAGE", "en") == "te" else "+6%")
EDGE_PITCH = os.environ.get("EDGE_PITCH", "+2Hz" if os.environ.get("LANGUAGE", "en") == "te" else "+0Hz")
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


def _edge(text):
    """Microsoft neural voice via edge-tts: very natural, free, gives word timings."""
    import asyncio
    import subprocess

    import edge_tts

    async def run():
        audio, words = bytearray(), []
        com = edge_tts.Communicate(text, EDGE_VOICE, rate=EDGE_RATE, pitch=EDGE_PITCH, boundary="WordBoundary")
        async for chunk in com.stream():
            if chunk["type"] == "audio":
                audio += chunk["data"]
            elif chunk["type"] == "WordBoundary":
                st = chunk["offset"] / 1e7
                words.append((chunk["text"], st, st + chunk["duration"] / 1e7))
        return bytes(audio), words

    mp3, words = asyncio.run(run())
    pcm = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", "pipe:0", "-f", "f32le", "-ac", "1", "-ar", str(SR), "pipe:1"],
                         input=mp3, capture_output=True, check=True).stdout
    audio = np.frombuffer(pcm, dtype=np.float32)
    # trim leading/trailing silence so parts flow together
    loud = np.where(np.abs(audio) > 0.01)[0]
    lead = max(0, loud[0] - int(0.03 * SR)) if len(loud) else 0
    tail = min(len(audio), loud[-1] + int(0.08 * SR)) if len(loud) else len(audio)
    audio = audio[lead:tail]
    shift = lead / SR
    # glue punctuation from the original text back onto the spoken words (for captions)
    src = text.split()
    out, j = [], 0
    for w, a, b in words:
        if not re.sub(r"\W", "", w):
            continue
        tok = w
        while j < len(src):
            if re.sub(r"\W", "", src[j]).lower().startswith(re.sub(r"\W", "", w).lower()[:3]):
                tok = src[j]
                j += 1
                break
            j += 1
        out.append((tok, max(0.0, a - shift), max(0.0, b - shift)))
    if not out:
        out = _even_timing(text, 0.0, len(audio) / SR)
    return audio.copy(), out


def clone_all(texts):
    """All parts at once in Adi's cloned voice (separate Python env, see clone_voice.py)."""
    import json
    import subprocess
    import tempfile

    py, sample = os.environ.get("CLONE_PY"), os.environ.get("VOICE_SAMPLE")
    work = tempfile.mkdtemp()
    with open(os.path.join(work, "parts.json"), "w") as f:
        json.dump(texts, f)
    here = os.path.dirname(os.path.abspath(__file__))
    subprocess.run([py, os.path.join(here, "clone_voice.py"), sample, os.path.join(work, "parts.json"), work],
                   check=True, timeout=1500)
    out = []
    for i, text in enumerate(texts):
        pcm = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", os.path.join(work, f"part_{i}.wav"),
                              "-f", "f32le", "-ac", "1", "-ar", str(SR), "pipe:1"], capture_output=True, check=True).stdout
        audio = np.frombuffer(pcm, dtype=np.float32)
        loud = np.where(np.abs(audio) > 0.015)[0]
        if len(loud):
            audio = audio[max(0, loud[0] - int(0.03 * SR)): loud[-1] + int(0.1 * SR)]
        out.append((audio.copy(), _even_timing(text, 0.0, len(audio) / SR)))
    return out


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
    engine = engine or os.environ.get("TTS_ENGINE", "edge")
    if os.environ.get("VOICE_SAMPLE") and os.environ.get("CLONE_PY") and engine != "silent" and LANGUAGE == "en":
        try:
            results = clone_all([seg["text"] for seg in segments])
            print("[voice] using Adi's cloned voice")
            engine = "done"
        except Exception as e:
            print(f"[voice] voice clone failed ({str(e)[:150]}); using the standard voice")
    fns = {"edge": _edge, "kokoro": _kokoro, "silent": _silent}
    if engine != "done":
        results = []
    for seg in (segments if engine != "done" else []):
        for attempt in range(4):
            try:
                results.append(fns.get(engine, _silent)(seg["text"]))
                break
            except Exception as e:
                if engine != "edge" or attempt == 3:
                    if engine != "edge":
                        raise
                    print(f"[voice] edge voice failed 4 times ({str(e)[:120]}); using Kokoro for the WHOLE reel")
                    results = None
                    break
                print(f"[voice] edge hiccup, retrying in {5 * (attempt + 1)}s")
                import time
                time.sleep(5 * (attempt + 1))
        if results is None:
            break
    if results is None:  # keep one consistent voice
        if LANGUAGE != "en":
            raise RuntimeError("Telugu voice unavailable right now (Microsoft voice failed 4 times)")
        results = [_kokoro(seg["text"]) for seg in segments]
    pieces, t = [], 0.0
    for seg, (audio, words) in zip(segments, results):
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
