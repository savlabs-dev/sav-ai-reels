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


PALETTES = [("0x0f172a", "0x1e3a8a"), ("0x111827", "0x4c1d95"), ("0x0b1120", "0x0e7490"), ("0x1a1a2e", "0x7c2d12")]


def gradient_clip(out_path, dur, idx=0):
    c0, c1 = PALETTES[idx % len(PALETTES)]
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
        "-i", f"gradients=s={W}x{H}:c0={c0}:c1={c1}:x0=0:y0=0:x1={W}:y1={H}:speed=0.015:r=30",
        "-t", f"{dur:.2f}", "-pix_fmt", "yuv420p", out_path,
    ], check=True)
    return out_path


def backgrounds(segments, workdir):
    used = set()
    for i, seg in enumerate(segments):
        dur = seg["end"] - seg["start"] + 0.3
        path = os.path.join(workdir, f"bg_{i}.mp4")
        seg["bg"] = pexels_clip(seg.get("broll") or "technology", path, dur, used=used) or gradient_clip(path, dur, i)
