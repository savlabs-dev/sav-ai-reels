"""Step 4: background video for each part, from Pexels (free licence, no attribution needed).

Falls back to a moving colour gradient when there is no Pexels key or no result.
No news footage and no logos: that keeps the channel safe from copyright claims.
"""
import os
import random
import subprocess

import requests

W, H = 1080, 1920


def pexels_clip(query, out_path, min_dur, api_key=None, used=None):
    api_key = api_key or os.environ.get("PEXELS_API_KEY")
    if not api_key:
        return None
    used = used if used is not None else set()
    try:
        r = requests.get(
            "https://api.pexels.com/videos/search",
            params={"query": query, "orientation": "portrait", "size": "medium", "per_page": 15},
            headers={"Authorization": api_key},
            timeout=30,
        )
        r.raise_for_status()
        videos = [v for v in r.json().get("videos", []) if v["id"] not in used and v["duration"] >= min(min_dur, 4)]
    except Exception as e:
        print(f"[visuals] pexels search failed for {query!r}: {e}")
        return None
    random.shuffle(videos)
    for v in videos[:5]:
        files = [f for f in v["video_files"] if f.get("height") and f["height"] >= 1280 and f["height"] <= 2160 and f.get("width", 0) < f["height"]]
        if not files:
            continue
        f = min(files, key=lambda f: f["height"])
        try:
            with requests.get(f["link"], stream=True, timeout=60) as d:
                d.raise_for_status()
                with open(out_path, "wb") as fh:
                    for chunk in d.iter_content(1 << 20):
                        fh.write(chunk)
            used.add(v["id"])
            return out_path
        except Exception as e:
            print(f"[visuals] download failed: {e}")
    return None


PALETTES = [
    [(20, 24, 82), (124, 58, 237), (14, 165, 233)],
    [(10, 10, 35), (236, 72, 153), (99, 102, 241)],
    [(5, 20, 40), (16, 185, 129), (59, 130, 246)],
    [(25, 10, 30), (249, 115, 22), (168, 85, 247)],
]


def gradient_clip(out_path, dur, idx=0, fps=30):
    """Animated 'aurora' background: soft colour blobs drifting over a dark base + a faint tech grid."""
    import numpy as np

    w, h = 270, 480
    base, c1, c2 = (np.array(c, dtype=np.float32) for c in PALETTES[idx % len(PALETTES)])
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    grid = (((xx % 30) < 0.6) | ((yy % 30) < 0.6)).astype(np.float32)[..., None] * 10
    proc = subprocess.Popen([
        "ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps),
        "-i", "-", "-vf", f"scale={W}:{H}:flags=bicubic,gblur=sigma=2,noise=alls=6:allf=t",
        "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", out_path,
    ], stdin=subprocess.PIPE)
    for i in range(int(dur * fps) + 1):
        t = i / fps + idx * 3
        img = np.broadcast_to(base * 0.6, (h, w, 3)).copy()
        for c, (ax, ay, sx, sy, r) in ((c1, (0.3, 0.35, 0.21, 0.17, 150)), (c2, (0.7, 0.65, 0.16, 0.23, 170)), (c1 * 0.8 + c2 * 0.2, (0.5, 0.15, 0.27, 0.13, 120))):
            cx = w * (ax + 0.22 * np.sin(t * sx * 2.2))
            cy = h * (ay + 0.18 * np.cos(t * sy * 2.2))
            m = np.exp(-(((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * r * r)))[..., None]
            img = img * (1 - m * 0.85) + c * m * 0.85
        img = np.clip(img + grid, 0, 255).astype(np.uint8)
        proc.stdin.write(img.tobytes())
    proc.stdin.close()
    proc.wait()
    return out_path


def pexels_photo(query, out_path, api_key=None, used=None):
    api_key = api_key or os.environ.get("PEXELS_API_KEY")
    if not api_key:
        return None
    used = used if used is not None else set()
    try:
        r = requests.get("https://api.pexels.com/v1/search",
                         params={"query": query, "orientation": "landscape", "per_page": 10},
                         headers={"Authorization": api_key}, timeout=30)
        r.raise_for_status()
        photos = [p for p in r.json().get("photos", []) if p["id"] not in used]
        if not photos:
            return None
        p = random.choice(photos[:5])
        d = requests.get(p["src"]["large"], timeout=60)
        d.raise_for_status()
        with open(out_path, "wb") as fh:
            fh.write(d.content)
        used.add(p["id"])
        return out_path
    except Exception as e:
        print(f"[visuals] pexels photo failed for {query!r}: {e}")
        return None


def photos(segments, workdir):
    """One photo per part for the paper style (comment + call to action parts don't need one)."""
    used, out = set(), {}
    for i, seg in enumerate(segments):
        if seg["kind"] in ("comment", "cta"):
            continue
        p = pexels_photo(seg.get("broll") or "technology", os.path.join(workdir, f"photo_{i}.jpg"), used=used)
        if p:
            out[i] = p
    return out


def backgrounds(segments, workdir):
    used = set()
    for i, seg in enumerate(segments):
        dur = seg["end"] - seg["start"] + 0.3
        path = os.path.join(workdir, f"bg_{i}.mp4")
        seg["bg"] = pexels_clip(seg.get("broll") or "technology", path, dur, used=used) or gradient_clip(path, dur, i)
