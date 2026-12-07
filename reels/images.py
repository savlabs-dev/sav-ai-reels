"""AI illustrations for each part of the reel (free: Cloudflare Workers AI, FLUX.1 [schnell], Apache-2.0).

Free allowance is 10,000 "neurons" a day; one 1024px image is roughly 60, so ~8 images per reel is
well inside it. Falls back to Pexels photos when Cloudflare is not set up.
"""
import base64
import os

import requests

STYLE = os.environ.get(
    "IMAGE_STYLE",
    "vibrant 3D cartoon illustration, playful and clear, soft studio lighting, simple uncluttered background, "
    "bold colours, high detail, centered subject, no text, no letters, no logos, no watermark",
)
MODEL = "@cf/black-forest-labs/flux-1-schnell"


def cloudflare_image(prompt, out_path):
    acct, token = os.environ.get("CLOUDFLARE_ACCOUNT_ID"), os.environ.get("CLOUDFLARE_API_TOKEN")
    if not (acct and token):
        return None
    try:
        r = requests.post(
            f"https://api.cloudflare.com/client/v4/accounts/{acct}/ai/run/{MODEL}",
            headers={"Authorization": f"Bearer {token}"},
            json={"prompt": f"{prompt}. {STYLE}"[:2000], "steps": 6},
            timeout=120,
        )
        if not r.ok:
            print(f"[images] cloudflare HTTP {r.status_code}: {r.text[:300]}")
            return None
        img = r.json()["result"]["image"]
        with open(out_path, "wb") as f:
            f.write(base64.b64decode(img))
        return out_path
    except Exception as e:
        print(f"[images] cloudflare failed for {prompt[:60]!r}: {e}")
        return None


def for_segments(segments, workdir, pexels_fallback=None):
    """Returns {segment index: [image paths]}. Hook + details get up to 2 images each."""
    out = {}
    for i, seg in enumerate(segments):
        if seg["kind"] in ("comment", "cta"):
            continue
        prompts = seg.get("image_prompts") or ([seg["image_prompt"]] if seg.get("image_prompt") else [])
        paths = []
        for j, p in enumerate(prompts[:2]):
            got = cloudflare_image(p, os.path.join(workdir, f"img_{i}_{j}.jpg"))
            if got:
                paths.append(got)
        if not paths and pexels_fallback:
            got = pexels_fallback(seg.get("broll") or "technology", os.path.join(workdir, f"photo_{i}.jpg"))
            if got:
                paths.append(got)
        if paths:
            out[i] = paths
        print(f"[images] part {i}: {len(paths)} image(s)")
    return out
