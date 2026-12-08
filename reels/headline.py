"""'Headline' style, modelled on the formats of the biggest AI-news reel pages (original design, no copying):

  - a full-screen picture that changes every ~1.5 s, with a slow zoom and a punch on every cut
  - a white headline banner pinned at the top for the whole reel, so it reads with the sound off
  - the hook slams in word by word in huge type over the picture
  - big karaoke captions (spoken word lights up), and a number pop when a part has a stat
  - LIKE / COMMENT / FOLLOW buttons for the last two parts
"""
import math
import re

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from .noir import (CYAN, WHITE, W, H, FPS, NUM, Noir, _glow, _rr, ease_out_back, ease_out_cubic, clamp01,
                   paste_c, pill_row)
from .paper import F, FX

RED = (239, 68, 68)
SWAP = 1.5  # seconds per picture


def _wrap(text, font, width):
    lines, cur = [], ""
    for w in text.split():
        if cur and font.getlength(cur + " " + w) > width:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    if cur:
        lines.append(cur)
    return lines


def _clean_banner(text):
    text = re.sub(r"#\w+", "", text or "")
    text = re.sub(r"[^\w\s%$₹.,:!?'’\-–—()/&+]", "", text)
    return re.sub(r"\s+", " ", text).strip(" -–—")


class Headline(Noir):
    def __init__(self, segments, total, sources, voice_wav=None, photos=None):
        super().__init__(segments, total, sources, voice_wav=voice_wav, photos=photos)
        # full-screen versions of every picture; parts without pictures borrow from the pool
        self.full = {}
        pool = []
        for i, s in enumerate(segments):
            fulls = [self._fullscreen(p) for p in s["_photos"]]
            self.full[i] = fulls
            pool += fulls
        self.pool = pool
        self.banner = _clean_banner(segments[0].get("banner", "")) if segments else ""
        self._banner_img = self._make_banner(self.banner) if self.banner else None

    @staticmethod
    def _fullscreen(ph):
        r = max(W * 1.15 / ph.width, H * 1.15 / ph.height)
        return ph.resize((int(ph.width * r) + 1, int(ph.height * r) + 1), Image.BILINEAR).convert("RGBA")

    @staticmethod
    def _make_banner(text):
        f = FX("black", 60, text)
        lines = _wrap(text, f, 900)
        while len(lines) > 3 and f.size > 40:
            f = FX("black", f.size - 4, text)
            lines = _wrap(text, f, 900)
        lh = int(f.size * 1.18)
        h = 56 + lh * len(lines) + 30
        img = Image.new("RGBA", (980, h + 30), (0, 0, 0, 0))
        img.alpha_composite(_rr(980, h, 26, (255, 255, 255, 250)), (0, 30))
        d = ImageDraw.Draw(img)
        tag = _rr(200, 54, 14, RED + (255,))
        ImageDraw.Draw(tag).text((100, 28), "AI NEWS", font=F("black", 32), fill=WHITE, anchor="mm")
        img.alpha_composite(tag, (34, 0))
        for j, ln in enumerate(lines):
            d.text((40, 30 + 56 + j * lh + f.size * 0.85), ln, font=f, fill=(12, 12, 14), anchor="ls")
        return img

    def _pictures(self, fr, idx, seg, lt, dur):
        pics = self.full.get(idx) or []
        if not pics and self.pool:
            pics = [self.pool[(idx + k) % len(self.pool)] for k in range(2)]
        if not pics:
            return False
        n = int(lt / SWAP)
        ph = pics[n % len(pics)]
        slot = lt - n * SWAP
        z = 1.0 + 0.10 * clamp01(slot / SWAP) + 0.06 * (1 - ease_out_cubic(clamp01(slot / 0.22)))
        cw, ch = W / z * 1.0, H / z * 1.0
        # drift a little so consecutive pictures don't feel static
        ox = (ph.width - cw) / 2 + math.sin(idx * 1.7 + n) * 30 * clamp01(slot / SWAP)
        oy = (ph.height - ch) / 2
        img = ph.resize((W, H), Image.BILINEAR, box=(ox, oy, ox + cw, oy + ch))
        fr.alpha_composite(img)
        # darken top and bottom so the banner and captions always read
        fr.alpha_composite(self._shade)
        if n > 0 and slot < 0.06:
            fr.alpha_composite(Image.new("RGBA", (W, H), (255, 255, 255, int(60 * (1 - slot / 0.06)))))
        return True

    @property
    def _shade(self):
        if "shade" not in self.cache:
            y = np.linspace(0, 1, H)[:, None]
            a = np.clip(np.maximum((0.32 - y) / 0.32 * 120, (y - 0.55) / 0.45 * 215), 0, 255)
            arr = np.zeros((H, W, 4), np.uint8)
            arr[..., 3] = np.repeat(a, W, 1).astype(np.uint8)
            self.cache["shade"] = Image.fromarray(arr, "RGBA")
        return self.cache["shade"]

    def _stat(self, fr, seg, lt):
        text = (seg.get("on_screen") or "").upper()
        if not text or lt < 0.15:
            return
        key = ("stat", text)
        if key not in self.cache:
            f = FX("black", 88, text)
            while f.getlength(text) > 880 and f.size > 48:
                f = FX("black", f.size - 6, text)
            pill = _rr(int(f.getlength(text)) + 80, int(f.size * 1.5), 30, (8, 9, 12, 235), outline=CYAN, width=4)
            d = ImageDraw.Draw(pill)
            m = NUM.search(text)
            x = 40
            parts = [(text[:m.start()], WHITE), (text[m.start():m.end()], CYAN), (text[m.end():], WHITE)] if m \
                else [(text, WHITE)]
            for part, col in parts:
                d.text((x, pill.height / 2), part, font=f, fill=col, anchor="lm")
                x += f.getlength(part)
            self.cache[key] = _glow(pill, radius=16, strength=0.5)
        k = ease_out_back((lt - 0.15) / 0.35, 1.6)
        paste_c(fr, self.cache[key], W / 2, 1180, s=0.6 + 0.4 * k, a=clamp01((lt - 0.15) * 5))

    def _buttons(self, fr, seg, lt):
        labels = ["LIKE", "COMMENT", "SHARE", "FOLLOW"]
        target = 1 if seg["kind"] == "comment" else 3
        active = min(target, int(lt / 0.3)) if seg["kind"] == "cta" else (1 if lt > 0.4 else -1)
        pills = pill_row(labels, active, lt)
        gap = 16
        tot = sum(p.width for p in pills) + gap * (len(pills) - 1)
        sc = min(1.25, 1000 / tot)
        x = W / 2 - tot * sc / 2
        for i, p in enumerate(pills):
            kk = ease_out_back((lt - i * 0.06) / 0.35)
            paste_c(fr, p, x + p.width * sc / 2, 1150, s=sc * (0.6 + 0.4 * kk), a=clamp01((lt - i * 0.06) * 4))
            x += (p.width + gap) * sc

    def frame(self, t):
        fi = int(t * FPS)
        fr = self.bgs[(fi // 2) % 3].copy()
        idx = max([i for i, s in enumerate(self.segs) if s["start"] <= t + 1e-6] or [0])
        seg = self.segs[idx]
        nxt = self.segs[idx + 1]["start"] if idx + 1 < len(self.segs) else self.total
        lt, dur = t - seg["start"], nxt - seg["start"]
        has_pic = self._pictures(fr, idx, seg, lt, dur)
        if seg["kind"] == "hook":
            if not has_pic:
                self._hook(fr, seg, t, lt)
            else:
                self._hook_over_picture(fr, seg, t, lt)
        elif seg["kind"] in ("comment", "cta"):
            self._buttons(fr, seg, lt)
        elif NUM.search(seg.get("on_screen", "")):
            self._stat(fr, seg, lt)
        elif not has_pic:
            self._widget(fr, seg, lt, dur, idx)
        fr = self._camera(fr, seg, t, lt, dur, idx)
        if seg["kind"] != "hook":
            self._captions(fr, seg, t)
        if self._banner_img is not None:
            k = ease_out_cubic(t / 0.4)
            paste_c(fr, self._banner_img, W / 2, 110 + self._banner_img.height / 2 - (1 - k) * 60, a=k)
        d = ImageDraw.Draw(fr)
        d.rectangle((0, 0, int(W * t / self.total), 8), fill=CYAN)
        if self.sources:
            d.text((W / 2, H - 70), "source: " + ", ".join(self.sources[:2]).lower(), font=F("mono", 24),
                   fill=(170, 172, 180), anchor="ms")
        if idx > 0 and lt < 0.07:
            fr.alpha_composite(Image.new("RGBA", (W, H), (255, 255, 255, int(70 * (1 - lt / 0.07)))))
        return fr

    def _hook_over_picture(self, fr, seg, t, lt):
        """Hook words slam in, huge, in the middle of the picture (lower than the banner)."""
        if "hook2" not in self.cache:
            words = [w for w, _, _ in seg["words"]] or seg["text"].split()
            hl = {h.lower().strip(".,!?") for h in seg.get("highlight", [])}
            joined = " ".join(words)
            f = FX("black", 132 if len(joined) < 40 else 112 if len(joined) < 60 else 96, joined)
            lines, cur, cw = [], [], 0
            for i, w in enumerate(words):
                ww = f.getlength(w.upper() + " ")
                if cur and cw + ww > 960:
                    lines.append(cur)
                    cur, cw = [], 0
                cur.append(i)
                cw += ww
            lines.append(cur)
            lh = f.size * 1.06
            y0 = 1080 - (len(lines) - 1) * lh / 2
            lay = []
            for li, line in enumerate(lines):
                tw = sum(f.getlength(words[i].upper() + " ") for i in line) - f.getlength(" ")
                x = (W - tw) / 2
                for i in line:
                    w = words[i].upper()
                    hot = w.lower().strip(".,!?'\"") in hl or bool(NUM.search(w))
                    img = Image.new("RGBA", (int(f.getlength(w)) + 40, int(f.size * 1.4)), (0, 0, 0, 0))
                    ImageDraw.Draw(img).text((20, f.size * 1.1), w, font=f, fill=CYAN if hot else WHITE, anchor="ls",
                                             stroke_width=8, stroke_fill=(0, 0, 0))
                    lay.append((i, img, x + f.getlength(w) / 2, y0 + li * lh))
                    x += f.getlength(w + " ")
            self.cache["hook2"] = lay
        words = seg["words"]
        for i, img, cx, cy in self.cache["hook2"]:
            start = words[i][1] if i < len(words) else seg["start"] + i * 0.25
            k = (t - start + 0.06) / 0.16
            if k <= 0:
                continue
            paste_c(fr, img, cx, cy, s=1 + 0.45 * (1 - ease_out_cubic(k)), a=clamp01(k * 2))
        if lt < 0.12:
            fr.alpha_composite(Image.new("RGBA", (W, H), (255, 255, 255, int(110 * (1 - lt / 0.12)))))
