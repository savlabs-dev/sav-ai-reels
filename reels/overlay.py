"""Animated graphics layer, drawn frame by frame with Pillow and piped into FFmpeg.

Gives the reel its "premium" look:
  - progress bar + glass series badge with a pulsing LIVE dot
  - hook words that slam in one by one with a glow
  - a label ("WHAT HAPPENED", "WHY IT MATTERS"...) and a glass keyword card that springs up,
    with numbers counting up (0% -> 55%)
  - captions in groups of 3 words, the spoken word popping inside a yellow box
  - flash + whoosh at every cut, floating particles, typing bubble on the comment prompt,
    animated LIKE / FOLLOW buttons with a heart burst on the call to action
"""
import functools
import math
import os
import random
import re
import subprocess
from datetime import datetime, timedelta, timezone

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1080, 1920, 30
ACCENT = (255, 214, 10)        # yellow
ACCENT2 = (255, 138, 0)        # orange (gradient end)
RED = (255, 59, 48)
WHITE = (255, 255, 255)
SERIES = os.environ.get("SERIES_NAME", "Daily AI Drop")
IST = timezone(timedelta(hours=5, minutes=30))
LABELS = {"detail": ["WHAT HAPPENED", "WHY IT MATTERS", "WHAT'S NEXT"], "comment": ["YOUR TAKE"], "cta": ["DAILY AI NEWS"]}


# ---------- helpers ----------

def _font_path(weight):
    family = os.environ.get("FONT", "Inter Display")
    try:
        out = subprocess.run(["fc-match", "-f", "%{file}", f"{family}:weight={weight}"], capture_output=True, text=True)
        if out.stdout and os.path.exists(out.stdout):
            return out.stdout
    except FileNotFoundError:
        pass
    return "DejaVuSans-Bold.ttf"


@functools.lru_cache(None)
def font(size, weight=210):  # 210 = black, 200 = extrabold, 200/180 bold in fontconfig units
    return ImageFont.truetype(_font_path(weight), size)


def ease_out_back(x, s=1.9):
    x = min(max(x, 0.0), 1.0) - 1
    return 1 + (s + 1) * x ** 3 + s * x ** 2


def ease_out_cubic(x):
    x = min(max(x, 0.0), 1.0)
    return 1 - (1 - x) ** 3


def clamp01(x):
    return min(max(x, 0.0), 1.0)


def gradient_text(text, f, c1=ACCENT, c2=ACCENT2, stroke=0, glow=0):
    """Text filled with a vertical gradient, optional dark stroke and soft glow."""
    l, t, r, b = f.getbbox(text, stroke_width=stroke)
    pad = glow * 2 + 6
    w, h = r - l + pad * 2, b - t + pad * 2
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).text((pad - l, pad - t), text, font=f, fill=255)
    grad = Image.new("RGBA", (1, h))
    for y in range(h):
        k = y / max(1, h - 1)
        grad.putpixel((0, y), tuple(int(c1[i] + (c2[i] - c1[i]) * k) for i in range(3)) + (255,))
    grad = grad.resize((w, h))
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    if glow:
        g = Image.new("RGBA", (w, h), c2 + (0,))
        g.putalpha(mask.filter(ImageFilter.GaussianBlur(glow)).point(lambda v: int(v * 0.9)))
        out = Image.alpha_composite(out, g)
    if stroke:
        sm = Image.new("L", (w, h), 0)
        ImageDraw.Draw(sm).text((pad - l, pad - t), text, font=f, fill=255, stroke_width=stroke, stroke_fill=255)
        s = Image.new("RGBA", (w, h), (0, 0, 0, 255))
        s.putalpha(sm)
        out = Image.alpha_composite(out, s)
    fill = grad.copy()
    fill.putalpha(mask)
    return Image.alpha_composite(out, fill)


def plain_text(text, f, fill=WHITE, stroke=6, shadow=True):
    l, t, r, b = f.getbbox(text, stroke_width=stroke)
    pad = 14
    w, h = r - l + pad * 2, b - t + pad * 2
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    if shadow:
        sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(sh).text((pad - l + 4, pad - t + 6), text, font=f, fill=(0, 0, 0, 170), stroke_width=stroke, stroke_fill=(0, 0, 0, 170))
        img = Image.alpha_composite(img, sh.filter(ImageFilter.GaussianBlur(5)))
    ImageDraw.Draw(img).text((pad - l, pad - t), text, font=f, fill=fill, stroke_width=stroke, stroke_fill=(0, 0, 0))
    return img


def rounded(w, h, r, fill, outline=None, width=0):
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(img).rounded_rectangle((0, 0, w - 1, h - 1), r, fill=fill, outline=outline, width=width)
    return img


def scaled(img, s):
    if abs(s - 1) < 0.01:
        return img
    w, h = max(1, int(img.width * s)), max(1, int(img.height * s))
    return img.resize((w, h), Image.BILINEAR)


def with_alpha(img, a):
    if a >= 0.999:
        return img
    img = img.copy()
    img.putalpha(img.getchannel("A").point(lambda v: int(v * a)))
    return img


def paste_center(frame, img, cx, cy):
    x, y = int(cx - img.width / 2), int(cy - img.height / 2)
    if x >= W or y >= H or x + img.width <= 0 or y + img.height <= 0:
        return
    sx, sy = max(0, -x), max(0, -y)
    if sx or sy or x + img.width > W or y + img.height > H:
        img = img.crop((sx, sy, min(img.width, W - x), min(img.height, H - y)))
    frame.alpha_composite(img, (max(0, x), max(0, y)))


def heart(size, fill):
    img = Image.new("RGBA", (size * 4, size * 4), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = size * 4
    r = s * 0.27
    d.ellipse((s * 0.05, s * 0.12, s * 0.05 + 2 * r, s * 0.12 + 2 * r), fill=fill)
    d.ellipse((s * 0.95 - 2 * r, s * 0.12, s * 0.95, s * 0.12 + 2 * r), fill=fill)
    d.polygon([(s * 0.07, s * 0.36), (s * 0.93, s * 0.36), (s * 0.5, s * 0.9)], fill=fill)
    return img.resize((size, size), Image.LANCZOS)


# ---------- static layers ----------

def shade_layer():
    """Dark gradient at the top and bottom + vignette, so text is always readable."""
    a = Image.new("L", (1, H))
    for y in range(H):
        top = clamp01(1 - y / 520) ** 1.6 * 200
        bot = clamp01((y - 1050) / 870) ** 1.3 * 215
        a.putpixel((0, y), int(max(top, bot, 55)))
    a = a.resize((W, H))
    v = Image.new("L", (W // 8, H // 8), 0)
    ImageDraw.Draw(v).ellipse((-W // 16, -H // 32, W // 8 + W // 16, H // 8 + H // 32), fill=255)
    v = v.filter(ImageFilter.GaussianBlur(18)).resize((W, H)).point(lambda p: 255 - p)
    a = Image.fromarray(np.maximum(np.array(a), np.array(v) * 0.75).astype("uint8"))
    img = Image.new("RGBA", (W, H), (5, 5, 15, 255))
    img.putalpha(a)
    return img


def badge():
    date = datetime.now(IST).strftime("%d %b").upper()
    f = font(40, 200)
    txt = f"{SERIES.upper()}   ·   {date}"
    tw = int(f.getlength(txt))
    w, h = tw + 120, 84
    img = rounded(w, h, h // 2, (20, 20, 30, 150), outline=(255, 255, 255, 70), width=2)
    ImageDraw.Draw(img).text((84, h // 2), txt, font=f, fill=WHITE, anchor="lm")
    return img


def progress_bar():
    img = Image.new("RGBA", (W, 12))
    for x in range(W):
        k = x / W
        img.putpixel((x, 0), tuple(int(ACCENT[i] + (ACCENT2[i] - ACCENT[i]) * k) for i in range(3)) + (255,))
    return img.resize((W, 12))


def source_chip(sources):
    if not sources:
        return None
    f = font(30, 180)
    txt = "SOURCE  ·  " + ", ".join(sources[:3])
    w = int(f.getlength(txt)) + 60
    img = rounded(w, 60, 30, (0, 0, 0, 120))
    ImageDraw.Draw(img).text((30, 30), txt, font=f, fill=(255, 255, 255, 200), anchor="lm")
    return img


# ---------- dynamic pieces ----------

NUM_RE = re.compile(r"^([^\d]*)(\d[\d,]*\.?\d*)(.*)$")


def keyword_card(text, count_k=1.0):
    """Glass card with gradient keyword. count_k < 1 animates the leading number."""
    m = NUM_RE.match(text)
    shown = text
    if m and count_k < 1:
        raw = m.group(2).replace(",", "")
        val = float(raw) * ease_out_cubic(count_k)
        num = f"{val:.1f}" if "." in raw else f"{int(round(val)):,}" if "," in m.group(2) else f"{int(round(val))}"
        shown = m.group(1) + num + m.group(3)
    size = 112 if len(text) <= 12 else 92 if len(text) <= 18 else 76
    t = gradient_text(shown, font(size), stroke=0, glow=10)
    w = max(t.width + 90, 520)
    h = t.height + 60
    card = rounded(w, h, 44, (16, 16, 28, 175), outline=(255, 214, 10, 200), width=4)
    card.alpha_composite(t, ((w - t.width) // 2, (h - t.height) // 2))
    return card


@functools.lru_cache(None)
def label_img(text):
    f = font(36, 200)
    w = int(f.getlength(text)) + 56
    img = rounded(w, 62, 31, ACCENT + (255,))
    ImageDraw.Draw(img).text((w // 2, 31), text, font=f, fill=(15, 15, 20), anchor="mm")
    return img


class Captions:
    def __init__(self):
        self.f = font(84, 210)
        self.cache = {}

    def word(self, w, active):
        key = (w, active)
        if key not in self.cache:
            if active:
                t = plain_text(w, self.f, fill=(15, 15, 20), stroke=0, shadow=False)
                box = rounded(t.width + 16, t.height + 4, 22, ACCENT + (255,))
                box.alpha_composite(t, (8, 2))
                self.cache[key] = box
            else:
                self.cache[key] = plain_text(w, self.f, fill=WHITE, stroke=7)
        return self.cache[key]

    def draw(self, frame, group, active_idx, t_in, t_word, cy):
        imgs = [self.word(w.upper(), i == active_idx) for i, w in enumerate(group)]
        gap = 6
        total = sum(i.width for i in imgs) + gap * (len(imgs) - 1)
        lines = [imgs]
        if total > W - 120 and len(imgs) > 1:  # wrap to two lines
            lines = [imgs[:2], imgs[2:]] if len(imgs) == 3 else [imgs[:1], imgs[1:]]
        e = ease_out_cubic(t_in / 0.14)
        y0 = cy + (1 - e) * 40 - (len(lines) - 1) * 55
        idx = 0
        for line in lines:
            lw = sum(i.width for i in line) + gap * (len(line) - 1)
            x = (W - lw) / 2
            for img in line:
                s = 1.0
                if idx == active_idx:
                    s = 0.85 + 0.15 * ease_out_back(t_word / 0.12, 3.0)
                im = with_alpha(scaled(img, s), e)
                paste_center(frame, im, x + img.width / 2, y0)
                x += img.width + gap
                idx += 1
            y0 += 115


# ---------- main renderer ----------

class Overlay:
    def __init__(self, segments, total, sources, has_stock=True):
        self.segs, self.total = segments, total
        self.shade = shade_layer()
        self.badge = badge()
        self.bar = progress_bar()
        self.chip = source_chip(sources)
        self.caps = Captions()
        self.cards = {}
        rnd = random.Random(7)
        self.particles = [(rnd.uniform(0, W), rnd.uniform(0, H), rnd.uniform(3, 9), rnd.uniform(18, 60), rnd.uniform(0, 6.28))
                          for _ in range(28 if has_stock else 45)]
        self.hook_words = self._layout_hook()
        counters = {"detail": 0, "comment": 0, "cta": 0}
        for s in segments:
            if s["kind"] in counters:
                labels = LABELS[s["kind"]]
                s["label"] = labels[min(counters[s["kind"]], len(labels) - 1)]
                counters[s["kind"]] += 1

    def _layout_hook(self):
        hook = self.segs[0]
        text = (hook.get("on_screen") or hook["text"]).upper()
        words = text.split()
        f = font(132 if len(text) < 22 else 112)
        imgs = [gradient_text(w, f, c1=WHITE, c2=(235, 235, 245), stroke=6, glow=0) for w in words]
        hot = max(range(len(words)), key=lambda i: len(re.sub(r"\W", "", words[i])))
        imgs[hot] = gradient_text(words[hot], f, stroke=6, glow=14)  # one hero word in yellow glow
        lines, cur, cw = [], [], 0
        for im in imgs:
            if cur and cw + im.width > W - 110:
                lines.append(cur)
                cur, cw = [], 0
            cur.append(im)
            cw += im.width
        lines.append(cur)
        placed, lh = [], max(i.height for i in imgs) - 10
        y = 860 - (len(lines) - 1) * lh / 2
        hs, he = hook["start"], hook["end"]
        n = len(imgs)
        k = 0
        for line in lines:
            x = (W - sum(i.width for i in line)) / 2
            for im in line:
                appear = hs + (he - hs) * 0.75 * k / max(1, n)  # words land through the first 3/4 of the hook
                placed.append((im, x + im.width / 2, y, appear))
                x += im.width
                k += 1
            y += lh
        return placed

    def frame(self, t):
        fr = self.shade.copy()
        # floating particles
        d = ImageDraw.Draw(fr)
        for (px, py, r, sp, ph) in self.particles:
            y = (py - sp * t) % (H + 40) - 20
            x = px + 14 * math.sin(t * 0.8 + ph)
            a = int(60 + 50 * math.sin(t * 2 + ph))
            d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 230, 150, a))
        # progress bar + badge with pulsing live dot
        fr.alpha_composite(self.bar.crop((0, 0, max(1, int(W * t / self.total)), 12)), (0, 0))
        bx = (W - self.badge.width) // 2
        fr.alpha_composite(self.badge, (bx, 100))
        pulse = 0.5 + 0.5 * math.sin(t * 6)
        d.ellipse((bx + 36 - 8 - 6 * pulse, 142 - 8 - 6 * pulse, bx + 36 + 8 + 6 * pulse, 142 + 8 + 6 * pulse), fill=RED + (int(90 * (1 - pulse)),))
        d.ellipse((bx + 28, 134, bx + 44, 150), fill=RED + (255,))
        if self.chip:
            paste_center(fr, self.chip, W / 2, H - 150)

        seg_i = max(i for i, s in enumerate(self.segs) if s["start"] <= t + 1e-6) if t >= self.segs[0]["start"] else 0
        seg = self.segs[seg_i]
        nxt = self.segs[seg_i + 1]["start"] if seg_i + 1 < len(self.segs) else self.total
        lt = t - seg["start"]

        if seg["kind"] == "hook":
            for im, cx, cy, appear in self.hook_words:
                if t < appear:
                    continue
                k = (t - appear) / 0.22
                s = 1.0 + 0.6 * (1 - ease_out_back(k, 1.4))
                paste_center(fr, with_alpha(scaled(im, s), clamp01(k * 2)), cx, cy)
        else:
            self._card(fr, seg, lt, nxt - seg["start"])
            self._captions(fr, seg, t)
            if seg["kind"] == "comment":
                self._typing(fr, lt)
            if seg["kind"] == "cta":
                self._cta(fr, lt)

        # flash at each cut
        if seg_i > 0 and lt < 0.22:
            a = int(150 * (1 - lt / 0.22))
            fr.alpha_composite(Image.new("RGBA", (W, H), (255, 255, 255, a)))
        return fr

    def _card(self, fr, seg, lt, dur):
        text = (seg.get("on_screen") or "").upper()
        e = ease_out_back(lt / 0.45, 1.6)
        out = clamp01((dur - lt) / 0.15)  # fade just before the cut
        if seg.get("label"):
            le = ease_out_cubic(lt / 0.3)
            paste_center(fr, with_alpha(label_img(seg["label"]), le * out), W / 2 - (1 - le) * 300, 330)
        if not text:
            return
        counting = NUM_RE.match(text) and lt < 0.9
        if counting:
            card = keyword_card(text, lt / 0.9)
        else:
            if text not in self.cards:
                self.cards[text] = keyword_card(text)
            card = self.cards[text]
        s = 0.7 + 0.3 * e
        paste_center(fr, with_alpha(scaled(card, s), clamp01(lt / 0.2) * out), W / 2, 470 + (1 - e) * 120)

    def _captions(self, fr, seg, t):
        words = seg["words"]
        if not words or t < words[0][1]:
            return
        wi = max(i for i, w in enumerate(words) if w[1] <= t)
        g0 = wi - wi % 3
        group = [w[0].strip() for w in words[g0:g0 + 3]]
        self.caps.draw(fr, group, wi - g0, t - words[g0][1], t - words[wi][1], 1330)

    def _typing(self, fr, lt):
        bub = rounded(190, 96, 48, (255, 255, 255, 235))
        d = ImageDraw.Draw(bub)
        for i in range(3):
            yy = 48 - 10 * max(0, math.sin(lt * 7 - i * 0.9))
            d.ellipse((45 + i * 50 - 12, yy - 12, 45 + i * 50 + 12, yy + 12), fill=(60, 60, 70))
        e = ease_out_back(lt / 0.4)
        paste_center(fr, with_alpha(scaled(bub, 0.6 + 0.4 * e), clamp01(lt / 0.2)), W / 2, 700)

    def _cta(self, fr, lt):
        f = font(52, 210)
        like = rounded(300, 116, 58, (255, 255, 255, 245))
        liked = lt > 0.9
        hrt = heart(54, RED + (255,) if liked else (40, 40, 50, 255))
        like.alpha_composite(hrt, (44, 31))
        ImageDraw.Draw(like).text((116, 58), "LIKE", font=f, fill=(20, 20, 25), anchor="lm")
        fol = rounded(360, 116, 58, RED + (255,))
        ImageDraw.Draw(fol).text((180, 58), "FOLLOW", font=f, fill=WHITE, anchor="mm")
        e1, e2 = ease_out_back((lt - 0.15) / 0.4), ease_out_back((lt - 0.35) / 0.4)
        press = 1 - 0.08 * math.sin(clamp01((lt - 0.8) / 0.2) * math.pi)
        paste_center(fr, with_alpha(scaled(like, max(0.01, e1 * press)), clamp01((lt - 0.15) * 5)), W / 2 - 200, 720)
        pulse = 1 + 0.05 * math.sin(lt * 8) if lt > 1 else 1
        paste_center(fr, with_alpha(scaled(fol, max(0.01, e2 * pulse)), clamp01((lt - 0.35) * 5)), W / 2 + 175, 720)
        if 0.9 < lt < 1.6:  # heart burst
            k = (lt - 0.9) / 0.7
            for i in range(10):
                ang = i / 10 * 2 * math.pi
                r = 40 + 170 * ease_out_cubic(k)
                paste_center(fr, with_alpha(heart(int(34 * (1 - k * 0.5)), RED + (255,)), 1 - k),
                             W / 2 - 320 + 46 + r * math.cos(ang), 720 + r * math.sin(ang))


def stream(overlay, total, proc_stdin):
    n = int(math.ceil(total * FPS))
    for i in range(n):
        proc_stdin.write(overlay.frame(i / FPS).tobytes())
