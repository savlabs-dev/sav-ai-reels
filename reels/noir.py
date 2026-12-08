"""'Tech noir' style: pure black, cyan accent, UI-mockup storytelling.

Each part of the story is shown as a piece of interface that animates:
  - a phone mockup playing the AI illustration (with a generic social-feed UI around it)
  - a code window that types out the key facts and highlights one in cyan
  - a live stat card with a counting number and a moving waveform
  - a row of buttons that light up one by one (used for the comment prompt + call to action)
Captions are short white phrases on a black tag, appearing word by word.
"""
import datetime
import math
import os
import re

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from .paper import (F, FX, TELUGU, card_from_photo, clamp01, ease_out_back, ease_out_cubic, paste_c, voice_levels)

W, H, FPS = 1080, 1920, 30
BG = (4, 5, 7)
CYAN = (34, 211, 238)
WHITE = (245, 246, 248)
DIM = (120, 124, 134)
PANEL = (14, 15, 18)
EDGE = (42, 44, 52)
SERIES = os.environ.get("SERIES_NAME", "Daily AI Drop")
NUM = re.compile(r"[$₹€]?\d[\d,.]*\s?(%|x|k|m|b|crore|lakh|million|billion)?", re.I)


def _bg():
    rng = np.random.default_rng(5)
    yy, xx = np.mgrid[0:H, 0:W]
    r2 = ((xx - W / 2) / (W * 0.7)) ** 2 + ((yy - H * 0.42) / (H * 0.6)) ** 2
    base = np.array(BG, np.float32) + 10 * np.exp(-r2 * 1.5)[..., None] * np.array([0.6, 1.0, 1.2])
    out = []
    for _ in range(3):
        g = rng.normal(0, 2.2, (H // 2, W // 2)).repeat(2, 0).repeat(2, 1)[..., None]
        out.append(Image.fromarray(np.clip(base + g, 0, 255).astype(np.uint8)).convert("RGBA"))
    return out


def with_alpha_img(img, a):
    if a >= 0.999:
        return img
    img = img.copy()
    img.putalpha(img.getchannel("A").point(lambda v: int(v * a)))
    return img


def _rr(w, h, r, fill, outline=None, width=0):
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(img).rounded_rectangle((0, 0, w - 1, h - 1), r, fill=fill, outline=outline, width=width)
    return img


def _glow(img, color=CYAN, radius=18, strength=0.8):
    pad = radius * 2
    out = Image.new("RGBA", (img.width + pad * 2, img.height + pad * 2), (0, 0, 0, 0))
    g = Image.new("RGBA", img.size, color + (0,))
    g.putalpha(img.getchannel("A").point(lambda v: int(v * strength)))
    out.alpha_composite(g, (pad, pad))
    out = out.filter(ImageFilter.GaussianBlur(radius))
    out.alpha_composite(img, (pad, pad))
    return out


# ---------------- widgets ----------------

def _no_photo_screen(sw, sh, label, lt):
    """When no picture is available: a glowing animated screen with the key words, never an empty grey box."""
    yy = np.linspace(0, 1, sh)[:, None]
    base = np.zeros((sh, sw, 4), np.uint8)
    base[..., 0] = (6 + 10 * (1 - yy)).astype(np.uint8)
    base[..., 1] = (20 + 40 * (1 - yy)).astype(np.uint8)
    base[..., 2] = (30 + 60 * (1 - yy)).astype(np.uint8)
    base[..., 3] = 255
    screen = Image.fromarray(base, "RGBA")
    d = ImageDraw.Draw(screen)
    cx, cy = sw / 2, sh * 0.42
    for i in range(4):  # pulsing rings
        r = ((lt * 140 + i * 110) % 440) + 40
        a = int(120 * (1 - (r - 40) / 440))
        d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=CYAN + (a,), width=3)
    text = (label or "").upper()
    if text:
        words, lines, cur = text.split(), [], ""
        f = FX("black", 84, text)
        for w in words:
            if cur and f.getlength(cur + " " + w) > sw - 70:
                lines.append(cur)
                cur = w
            else:
                cur = (cur + " " + w).strip()
        lines.append(cur)
        k = ease_out_back(lt / 0.4, 1.4)
        for j, ln in enumerate(lines[:3]):
            y = cy + (j - (len(lines[:3]) - 1) / 2) * f.size * 1.08 + (1 - k) * 40
            d.text((cx, y), ln, font=f, fill=WHITE + (255,) if j else CYAN + (255,), anchor="mm")
    return screen


def phone(photo, zoom, label, lt):
    """Generic vertical-video phone mockup (no real app branding)."""
    w, h = 520, 1040
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, w - 1, h - 1), 74, fill=(8, 8, 10), outline=(70, 72, 80), width=4)
    sx, sy, sw, sh = 16, 16, w - 32, h - 32
    if photo is not None:
        cw, ch = int(sw / zoom), int(sh / zoom)
        r = max(cw / photo.width, ch / photo.height)
        ph = photo if r <= 1 else photo.resize((int(photo.width * r) + 1, int(photo.height * r) + 1))
        x0, y0 = (ph.width - cw) // 2, (ph.height - ch) // 2
        screen = ph.crop((x0, y0, x0 + cw, y0 + ch)).resize((sw, sh), Image.BILINEAR).convert("RGBA")
    else:
        screen = _no_photo_screen(sw, sh, label, lt)
    # darken bottom for UI legibility
    grad = Image.new("L", (1, sh))
    for y in range(sh):
        grad.putpixel((0, y), int(170 * clamp01((y - sh * 0.62) / (sh * 0.38))))
    shade = Image.new("RGBA", (sw, sh), (0, 0, 0, 255))
    shade.putalpha(grad.resize((sw, sh)))
    screen.alpha_composite(shade)
    sd = ImageDraw.Draw(screen)
    # right-hand action icons (generic shapes)
    x = sw - 58
    for i, cnt in enumerate(("48.2K", "1,904", "12K")):
        y = sh * 0.52 + i * 120
        if i == 0:
            sd.ellipse((x - 26, y - 26, x + 26, y + 26), fill=(255, 255, 255, 230))
        elif i == 1:
            sd.rounded_rectangle((x - 26, y - 22, x + 26, y + 18), 12, fill=(255, 255, 255, 230))
            sd.polygon([(x - 8, y + 16), (x + 6, y + 16), (x - 10, y + 30)], fill=(255, 255, 255, 230))
        else:
            sd.polygon([(x - 24, y + 8), (x + 26, y - 6), (x - 2, y - 26)], fill=(255, 255, 255, 230))
        sd.text((x, y + 46), cnt, font=F("sansb", 22), fill=(255, 255, 255, 220), anchor="mm")
    sd.text((30, sh - 150), "@" + SERIES.lower().replace(" ", ""), font=F("sansb", 30), fill=WHITE + (255,), anchor="ls")
    if label:
        sd.text((30, sh - 108), label.lower(), font=F("sans", 26), fill=(220, 222, 228, 255), anchor="ls")
    # progress line + home bar
    sd.rectangle((0, sh - 70, int(sw * clamp01(lt / 6)), sh - 66), fill=CYAN + (255,))
    sd.rounded_rectangle((sw / 2 - 70, sh - 34, sw / 2 + 70, sh - 26), 4, fill=(255, 255, 255, 200))
    m = Image.new("L", (sw, sh), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, sw - 1, sh - 1), 60, fill=255)
    img.paste(screen, (sx, sy), m)
    d.rounded_rectangle((w / 2 - 80, 34, w / 2 + 80, 74), 20, fill=(0, 0, 0))  # camera pill
    return img


def code_window(title, lines, lt, hl_line):
    """Typed code window. lines = list of (text, is_comment)."""
    w = 940
    f = F("mono", 34)
    lh = 52
    h = 120 + lh * len(lines) + 40
    img = _rr(w, h, 26, PANEL + (245,), outline=EDGE, width=3)
    d = ImageDraw.Draw(img)
    for i, c in enumerate(((237, 106, 94), (245, 191, 79), (97, 197, 84))):
        d.ellipse((30 + i * 34, 30, 50 + i * 34, 50), fill=c)
    d.text((w / 2, 41), title, font=F("mono", 24), fill=DIM, anchor="mm")
    d.line((0, 80, w, 80), fill=EDGE, width=2)
    total = sum(len(t) for t, _ in lines)
    shown = int(total * clamp01(lt / 1.3))
    y = 120
    for i, (text, comment) in enumerate(lines):
        n = max(0, min(len(text), shown))
        shown -= len(text)
        part = text[:n]
        if i == hl_line and n == len(text) and lt > 1.4:
            m = re.match(r'(\s*)("[^"]+")(.*)', text)
            if m:
                x0 = 36 + f.getlength(m.group(1))
                x1 = x0 + f.getlength(m.group(2))
                k = ease_out_cubic((lt - 1.4) / 0.25)
                d.rectangle((x0 - 6, y - 38, x0 - 6 + (x1 - x0 + 12) * k, y + 10), fill=CYAN)
                d.text((36, y), m.group(1), font=f, fill=WHITE, anchor="ls")
                d.text((x0, y), m.group(2), font=f, fill=(0, 0, 0) if k > 0.95 else WHITE, anchor="ls")
                d.text((x1, y), m.group(3), font=f, fill=WHITE, anchor="ls")
                y += lh
                continue
        d.text((36, y), part, font=f, fill=DIM if comment else WHITE, anchor="ls")
        if 0 < n < len(text) or (n == len(text) and shown < 0 and shown > -3):
            cx = 36 + f.getlength(part) + 4
            d.rectangle((cx, y - 32, cx + 16, y + 4), fill=CYAN)
        y += lh
    return img


def stat_card(value_text, unit, lt, levels_t):
    w, h = 940, 560
    img = _rr(w, h, 26, PANEL + (245,), outline=EDGE, width=3)
    d = ImageDraw.Draw(img)
    d.ellipse((34, 40, 50, 56), fill=(255, 69, 58) if int(lt * 2) % 2 == 0 else (120, 30, 26))
    d.text((64, 48), "LIVE", font=F("mono", 26), fill=WHITE, anchor="lm")
    d.text((w - 34, 48), datetime.datetime.now().strftime("%H:%M:%S"), font=F("mono", 24), fill=DIM, anchor="rm")
    m = re.match(r"([^\d]*)(\d[\d,]*\.?\d*)(.*)", value_text)
    shown = value_text
    if m and lt < 1.1:
        raw = m.group(2).replace(",", "")
        v = float(raw) * ease_out_cubic(lt / 1.1)
        num = f"{v:.1f}" if "." in raw else (f"{int(v):,}" if "," in m.group(2) else str(int(v)))
        shown = m.group(1) + num + m.group(3)
    size = 170 if len(shown) < 7 else 130 if len(shown) < 10 else 100
    d.text((40, 250), shown, font=F("black", size), fill=WHITE, anchor="ls")
    if unit:
        d.text((44, 310), unit.upper(), font=F("mono", 34), fill=CYAN, anchor="ls")
    pts = []
    for i in range(0, w - 80, 6):
        x = 40 + i
        y = 450 + math.sin(i * 0.045 + lt * 5) * 26 * (0.5 + levels_t) + math.sin(i * 0.11 - lt * 3) * 14
        pts.append((x, y))
    d.line(pts, fill=CYAN, width=4, joint="curve")
    for i, lab in enumerate(("source", "verified", "trend", "today")):
        d.text((40 + i * 220, 530), lab, font=F("mono", 22), fill=DIM, anchor="ls")
    return img


def pill_row(labels, active_upto, lt, accent_last=True):
    f = F("sansb", 38)
    pills = []
    for i, lab in enumerate(labels):
        on = i <= active_upto
        tw = int(f.getlength(lab))
        p = _rr(tw + 56, 84, 42, CYAN + (255,) if on else (232, 233, 236, 255))
        ImageDraw.Draw(p).text(((tw + 56) / 2, 42), lab, font=f, fill=(5, 8, 10), anchor="mm")
        pills.append(_glow(p, radius=14, strength=0.7) if on and i == active_upto else p)
    return pills


# ---------------- renderer ----------------

class Noir:
    def __init__(self, segments, total, sources, voice_wav=None, photos=None):
        self.segs, self.total, self.sources = segments, total, sources
        self.bgs = _bg()
        self.levels = voice_levels(voice_wav) if voice_wav else np.zeros(1)
        self.cache = {}
        detail_i = 0
        for i, s in enumerate(segments):
            ph = (photos or {}).get(i) or []
            ph = [ph] if isinstance(ph, str) else ph
            s["_photos"] = [c for c in (card_from_photo(p, 600, 1100) for p in ph) if c is not None]
            if s["kind"] == "hook":
                s["_widget"] = "phone"
            elif s["kind"] == "detail":
                has_num = bool(NUM.search(s.get("on_screen", "")))
                if detail_i == 0:
                    s["_widget"] = "phone"
                elif detail_i == 1:
                    s["_widget"] = "stat" if has_num else "code"
                else:
                    s["_widget"] = "code" if segments[i - 1].get("_widget") == "stat" else "phone"
                detail_i += 1
            else:
                s["_widget"] = s["kind"]
            s["_chunks"] = self._chunks(s["words"])
            hl = {h.lower().strip(".,!?") for h in s.get("highlight", [])}
            s["_hot"] = [w[1] for w in s["words"] if w[0].lower().strip(".,!?") in hl]

    @staticmethod
    def _chunks(words, n=3):
        out, cur = [], []
        for i, (w, _, _) in enumerate(words):
            cur.append(i)
            if len(cur) >= n or w.rstrip().endswith((".", "?", "!", ",")):
                out.append(cur)
                cur = []
        if cur:
            out.append(cur)
        return out

    def _hook(self, fr, seg, t, lt):
        """Opening: the hook sentence in huge text, each word slamming in as it's spoken."""
        if "hook_layout" not in self.cache:
            words = [w for w, _, _ in seg["words"]] or seg["text"].split()
            hl = {h.lower().strip(".,!?") for h in seg.get("highlight", [])}
            joined = " ".join(words)
            f = FX("black", 150 if len(joined) < 34 else 124 if len(joined) < 52 else 104, joined)
            lines, cur, cw = [], [], 0
            for i, w in enumerate(words):
                ww = f.getlength(w.upper() + " ")
                if cur and cw + ww > 960:
                    lines.append(cur)
                    cur, cw = [], 0
                cur.append(i)
                cw += ww
            lines.append(cur)
            lh = f.size * 1.05
            y0 = 900 - (len(lines) - 1) * lh / 2
            lay = []
            for li, line in enumerate(lines):
                tw = sum(f.getlength(words[i].upper() + " ") for i in line) - f.getlength(" ")
                x = (W - tw) / 2
                for i in line:
                    w = words[i].upper()
                    hot = w.lower().strip(".,!?'\"") in hl or bool(NUM.search(w))
                    img = Image.new("RGBA", (int(f.getlength(w)) + 20, int(f.size * 1.3)), (0, 0, 0, 0))
                    ImageDraw.Draw(img).text((10, f.size * 1.05), w, font=f, fill=CYAN if hot else WHITE, anchor="ls")
                    if hot:
                        img = _glow(img, radius=22, strength=0.9)
                    lay.append((i, img, x + f.getlength(w) / 2, y0 + li * lh))
                    x += f.getlength(w + " ")
            bgph = None
            if seg["_photos"]:
                ph = seg["_photos"][0].copy()
                r = max(W / ph.width, H / ph.height)
                ph = ph.resize((int(ph.width * r) + 1, int(ph.height * r) + 1)).crop((0, 0, W, H))
                ph = ph.filter(ImageFilter.GaussianBlur(14)).convert("RGBA")
                ph.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, 185)))
                bgph = ph
            self.cache["hook_layout"] = (lay, bgph)
        lay, bgph = self.cache["hook_layout"]
        if bgph is not None:
            fr.alpha_composite(with_alpha_img(bgph, clamp01(lt / 0.6)))
        words = seg["words"]
        for i, img, cx, cy in lay:
            start = words[i][1] if i < len(words) else seg["start"] + i * 0.25
            k = (t - start + 0.06) / 0.16
            if k <= 0:
                continue
            sc = 1 + 0.45 * (1 - ease_out_cubic(k))
            paste_c(fr, img, cx, cy, s=sc, a=clamp01(k * 2))
        # flash on the very first frames
        if lt < 0.15:
            fr.alpha_composite(Image.new("RGBA", (W, H), CYAN + (int(90 * (1 - lt / 0.15)),)))

    def _title(self, fr, seg, lt):
        text = (seg.get("on_screen") or "").upper()
        if not text or seg["kind"] in ("cta",):
            return
        key = ("title", text)
        if key not in self.cache:
            f = FX("black", 92, text)
            while f.getlength(text) > 920 and f.size > 50:
                f = FX("black", f.size - 6, text)
            m = NUM.search(text)
            img = Image.new("RGBA", (1000, f.size + 40), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            x = (1000 - f.getlength(text)) / 2
            if m:
                a, b = m.span()
                for part, col in ((text[:a], WHITE), (text[a:b], CYAN), (text[b:], WHITE)):
                    d.text((x, f.size + 10), part, font=f, fill=col, anchor="ls")
                    x += f.getlength(part)
            else:
                d.text((x, f.size + 10), text, font=f, fill=WHITE, anchor="ls")
            self.cache[key] = img
        k = ease_out_cubic(lt / 0.35)
        paste_c(fr, self.cache[key], W / 2, 250 + (1 - k) * 30, a=k)

    def _captions(self, fr, seg, t):
        """Karaoke captions: the whole phrase in bold white with a black outline, the spoken word pops in cyan."""
        words = seg["words"]
        if not words or t < words[0][1] - 0.05:
            return
        wi = max(i for i, w in enumerate(words) if w[1] <= t + 0.05)
        ci, chunk = next((n, c) for n, c in enumerate(seg["_chunks"]) if wi in c)
        key = ("cap", id(seg), ci)
        if key not in self.cache:
            text = " ".join(words[i][0].strip() for i in chunk)
            f = FX("black", 76, text)
            while f.getlength(text) > 960 and f.size > 48:
                f = FX("black", f.size - 6, text)
            items, x = [], 0.0
            for i in chunk:
                w = words[i][0].strip().upper()
                ww = f.getlength(w)
                imgs = []
                for col in (WHITE, CYAN):
                    im = Image.new("RGBA", (int(ww) + 30, int(f.size * 1.5)), (0, 0, 0, 0))
                    ImageDraw.Draw(im).text((15, f.size * 1.1), w, font=f, fill=col, anchor="ls",
                                            stroke_width=7, stroke_fill=(0, 0, 0))
                    imgs.append(im)
                items.append((i, imgs, x + ww / 2))
                x += ww + f.getlength(" ") + 26  # room for the outline and the pop
            self.cache[key] = (items, x - f.getlength(" ") - 26)
        items, tw = self.cache[key]
        x0 = W / 2 - tw / 2
        first = words[chunk[0]][1]
        rise = ease_out_cubic((t - first + 0.05) / 0.18)
        for i, (white, cyan), cx in items:
            on = i == wi
            k = clamp01((t - words[i][1] + 0.05) / 0.12)
            sc = 1.0 if i > wi else (1.0 + 0.14 * (1 - k)) * (1.06 if on else 1.0)
            paste_c(fr, cyan if on else white, x0 + cx, 1585 + (1 - rise) * 24, s=sc,
                    a=rise * (1.0 if i <= wi else 0.6))

    def _widget(self, fr, seg, lt, dur, idx):
        kind = seg["_widget"]
        k = ease_out_back(lt / 0.45, 1.3)
        a = clamp01(lt / 0.25) * clamp01((dur - lt) / 0.18 + 0.2)
        if kind == "phone":
            pics = seg["_photos"]
            cur = min(len(pics) - 1, int(lt / (max(dur, 0.1) / len(pics)))) if pics else 0
            slot_lt = lt - cur * (max(dur, 0.1) / max(1, len(pics)))
            img = phone(pics[cur] if pics else None, 1.0 + 0.06 * clamp01(lt / dur), seg.get("on_screen", ""), lt)
            if pics and cur > 0 and slot_lt < 0.2:  # quick swipe-up between images
                a2 = slot_lt / 0.2
                paste_c(fr, img, W / 2, 920 + (1 - ease_out_cubic(a2)) * 60, s=0.95 + 0.05 * k, a=a)
            else:
                paste_c(fr, img, W / 2, 920 + (1 - k) * 80, s=0.92 + 0.08 * k, a=a)
            # mini side stat chip
            if lt > 0.6 and seg.get("highlight"):
                chip_t = (seg["highlight"][0] if seg["highlight"] else "").upper()
                f = FX("mono", 28, chip_t)
                chip = _rr(int(f.getlength(chip_t)) + 70, 64, 32, PANEL + (240,), outline=CYAN, width=2)
                d = ImageDraw.Draw(chip)
                d.ellipse((20, 26, 32, 38), fill=CYAN)
                d.text((44, 33), chip_t, font=f, fill=WHITE, anchor="lm")
                kk = ease_out_back((lt - 0.6) / 0.35)
                paste_c(fr, chip, W - 60 - chip.width / 2 - (1 - kk) * 60, 560, a=clamp01((lt - 0.6) * 4) * a)
        elif kind == "code":
            lines = [("// " + SERIES.lower() + " · fact check", True), ("story.meta {", False)]
            kw = (seg.get("highlight") or [""])[0]
            fields = [("headline", seg.get("on_screen", "")), ("keyword", "" if TELUGU.search(kw) else kw),
                      ("source", (self.sources or ["multiple outlets"])[0]), ("status", "confirmed")]
            for kname, v in fields:
                if v:
                    lines.append((f'  "{kname}": "{str(v)[:22]}",', False))
            lines.append(("}", False))
            img = code_window("live from today's feed", lines, lt, 2)
            paste_c(fr, img, W / 2, 820 + (1 - k) * 60, a=a)
            if seg.get("_photos"):
                th = seg["_photos"][0].resize((300, int(300 * seg["_photos"][0].height / seg["_photos"][0].width)))
                th = th.convert("RGBA").crop((0, 0, 300, min(300, th.height)))
                m = Image.new("L", th.size, 0)
                ImageDraw.Draw(m).rounded_rectangle((0, 0, th.width - 1, th.height - 1), 22, fill=255)
                th.putalpha(m)
                kk = ease_out_back((lt - 1.0) / 0.4)
                if lt > 1.0:
                    paste_c(fr, th, W - 240, 1230, s=0.7 + 0.3 * kk, a=clamp01((lt - 1) * 4) * a, rot=-4)
        elif kind == "stat":
            text = seg.get("on_screen", "")
            m = NUM.search(text)
            val = m.group(0).strip() if m else text
            unit = (text[:m.start()] + text[m.end():]).strip() if m else ""
            lvl = float(self.levels[min(int((seg["start"] + lt) * FPS), len(self.levels) - 1)])
            img = stat_card(val, unit, lt, lvl)
            paste_c(fr, img, W / 2, 860 + (1 - k) * 60, a=a)
        elif kind in ("comment", "cta"):
            labels = ["SKIP", "LIKE", "COMMENT", "SHARE", "FOLLOW"]
            target = 2 if kind == "comment" else 4
            step = int(lt / 0.32)
            active = min(target, step) if kind == "cta" else (2 if lt > 0.5 else -1)
            pills = pill_row(labels, active, lt)
            gap = 14
            tot = sum(p.width for p in pills) + gap * (len(pills) - 1)
            scale = min(1.0, 1000 / tot)
            x = W / 2 - tot * scale / 2
            for i, p in enumerate(pills):
                kk = ease_out_back((lt - i * 0.06) / 0.35)
                paste_c(fr, p, x + p.width * scale / 2, 1180, s=scale * (0.6 + 0.4 * kk), a=clamp01((lt - i * 0.06) * 4))
                x += (p.width + gap) * scale
            if kind == "comment":
                lines = [("// your turn", True), ("comment.draft {", False),
                         (f'  "reply": "{(seg.get("on_screen") or "YES")[:20]}",', False), ("}", False)]
                paste_c(fr, code_window("comments", lines, lt, 2), W / 2, 760 + (1 - k) * 60, a=a)
            else:
                f = F("black", 120)
                for j, (txt, col) in enumerate((("FOLLOW", WHITE), ("FOR DAILY AI", CYAN))):
                    kk = ease_out_cubic((lt - j * 0.15) / 0.35)
                    key = ("cta", txt)
                    if key not in self.cache:
                        im = Image.new("RGBA", (1000, 150), (0, 0, 0, 0))
                        ImageDraw.Draw(im).text((500, 120), txt, font=f if j == 0 else F("black", 96), fill=col, anchor="ms")
                        self.cache[key] = im
                    paste_c(fr, self.cache[key], W / 2, 640 + j * 150 + (1 - kk) * 40, a=kk)

    def _camera(self, fr, seg, t, lt, dur, idx):
        sc = 1.0 + 0.035 * clamp01(lt / max(dur, 0.1))            # slow push-in
        if idx > 0:
            sc += 0.09 * (1 - ease_out_cubic(clamp01(lt / 0.25)))  # punch on every cut
        for ht in seg.get("_hot", []):                              # punch on key words
            if 0 <= t - ht < 0.2:
                sc += 0.04 * (1 - (t - ht) / 0.2)
        dx = dy = 0.0
        if seg["kind"] == "hook":                                   # shake as hook words slam in
            for w in seg["words"][1:8]:
                if 0 <= t - w[1] < 0.12:
                    e = 1 - (t - w[1]) / 0.12
                    dx += math.sin(t * 177) * 9 * e
                    dy += math.cos(t * 131) * 9 * e
        if sc < 1.002 and abs(dx) < 0.5 and abs(dy) < 0.5:
            return fr
        cw, ch = W / sc, H / sc
        cx = min(max(W / 2 + dx, cw / 2), W - cw / 2)
        cy = min(max(H * 0.5 + dy, ch / 2), H - ch / 2)
        return fr.resize((W, H), Image.BILINEAR, box=(cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2))

    def frame(self, t):
        fi = int(t * FPS)
        fr = self.bgs[(fi // 2) % 3].copy()
        idx = max([i for i, s in enumerate(self.segs) if s["start"] <= t + 1e-6] or [0])
        seg = self.segs[idx]
        nxt = self.segs[idx + 1]["start"] if idx + 1 < len(self.segs) else self.total
        lt = t - seg["start"]
        if seg["kind"] == "hook":
            self._hook(fr, seg, t, lt)
        else:
            self._title(fr, seg, lt)
            self._widget(fr, seg, lt, nxt - seg["start"], idx)
        fr = self._camera(fr, seg, t, lt, nxt - seg["start"], idx)
        if seg["kind"] != "hook":
            self._captions(fr, seg, t)  # captions stay rock-steady for reading
        d = ImageDraw.Draw(fr)
        d.ellipse((60, 104, 76, 120), fill=CYAN)
        d.text((92, 112), SERIES.upper(), font=F("mono", 28), fill=WHITE, anchor="lm")
        d.text((W - 60, 112), datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5, minutes=30))).strftime("%d %b").upper(),
               font=F("mono", 28), fill=DIM, anchor="rm")
        d.rectangle((0, 0, int(W * t / self.total), 8), fill=CYAN)
        if self.sources:
            d.text((W / 2, H - 90), "source: " + ", ".join(self.sources[:2]).lower(), font=F("mono", 24), fill=DIM, anchor="ms")
        # a white flash frame on each cut (reads as a hard, fast edit)
        if idx > 0 and lt < 0.07:
            fr.alpha_composite(Image.new("RGBA", (W, H), (255, 255, 255, int(70 * (1 - lt / 0.07)))))
        return fr
