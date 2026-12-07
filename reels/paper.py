"""'Paper editorial' style: warm paper background, mono kickers, word-by-word narration with
red serif-italic accents, stamped condensed headlines with a numbered badge, photo cards that
pop in, halftone transitions and an original robot mascot ("Bit") that talks with the voice.

Draws complete frames (no background video needed) and streams them to FFmpeg.
"""
import datetime
import functools
import math
import os
import re
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1080, 1920, 30
PAPER = (238, 235, 230)
INK = (20, 20, 22)
GREY = (176, 171, 165)
RED = (230, 57, 38)
WHITE = (255, 255, 255)
OUTLINE = (20, 20, 22)          # mascot + pill outlines, same in both themes
MUTED = (120, 116, 110)
CARD, CARD_LINE, DOT = (255, 255, 255), (225, 220, 214), (222, 217, 210)
BADGE_BG, BADGE_FG = INK, WHITE
COMMENT_BG = (24, 24, 28)
BTN = INK
HALFTONE = INK
THEME = "light"


def set_theme(name):
    """'light' = warm paper, 'dark' = charcoal paper with neon-red accents."""
    global PAPER, INK, GREY, RED, MUTED, CARD, CARD_LINE, DOT, BADGE_BG, BADGE_FG, COMMENT_BG, BTN, HALFTONE, THEME
    THEME = name
    if name == "dark":
        PAPER, INK, GREY, RED = (17, 17, 20), (244, 241, 236), (92, 92, 102), (255, 72, 48)
        MUTED = (130, 130, 142)
        CARD, CARD_LINE, DOT = (30, 30, 36), (58, 58, 68), (52, 52, 62)
        BADGE_BG, BADGE_FG = RED, WHITE
        COMMENT_BG = (32, 32, 38)
        BTN = RED
        HALFTONE = RED
    F.cache_clear()
FONTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "fonts")
SERIES = os.environ.get("SERIES_NAME", "Daily AI Drop")
KICKERS = {"hook": ["the hook"], "detail": ["what happened", "why it matters", "what's next"],
           "comment": ["your take"], "cta": ["stay updated"]}


@functools.lru_cache(None)
def F(name, size):
    files = {"head": "Anton-Regular.ttf", "serif": "InstrumentSerif-Italic.ttf", "sans": "InterDisplay-Medium.otf",
             "sansb": "InterDisplay-SemiBold.otf", "black": "InterDisplay-Black.otf", "mono": "JetBrainsMono-Medium.ttf",
             "te": "NotoSansTelugu.ttf", "teb": "NotoSansTelugu.ttf"}
    f = ImageFont.truetype(os.path.join(FONTS, files[name]), size)
    if name in ("te", "teb"):
        f.set_variation_by_name("SemiBold" if name == "te" else "Black")
    return f


TELUGU = re.compile(r"[\u0C00-\u0C7F]")


def FX(name, size, text):
    """Pick a Telugu font automatically when the text contains Telugu letters."""
    if TELUGU.search(text or ""):
        return F("teb" if name in ("black", "head") else "te", size)
    return F(name, size)


def clamp01(x):
    return min(max(x, 0.0), 1.0)


def ease_out_back(x, s=1.7):
    x = clamp01(x) - 1
    return 1 + (s + 1) * x ** 3 + s * x ** 2


def ease_out_cubic(x):
    return 1 - (1 - clamp01(x)) ** 3


def with_alpha(img, a):
    if a >= 0.999:
        return img
    img = img.copy()
    img.putalpha(img.getchannel("A").point(lambda v: int(v * a)))
    return img


def paste_c(fr, img, cx, cy, s=1.0, a=1.0, rot=0.0):
    if a <= 0.01 or s <= 0.01:
        return
    if abs(s - 1) > 0.01:
        img = img.resize((max(1, int(img.width * s)), max(1, int(img.height * s))), Image.BILINEAR)
    if abs(rot) > 0.05:
        img = img.rotate(rot, resample=Image.BICUBIC, expand=True)
    img = with_alpha(img, a)
    x, y = int(cx - img.width / 2), int(cy - img.height / 2)
    sx, sy = max(0, -x), max(0, -y)
    ex, ey = min(img.width, W - x), min(img.height, H - y)
    if ex <= sx or ey <= sy:
        return
    if sx or sy or ex < img.width or ey < img.height:
        img = img.crop((sx, sy, ex, ey))
    fr.alpha_composite(img, (max(0, x), max(0, y)))


def shadowed(img, off=(10, 16), blur=16, alpha=90):
    pad = blur * 2 + max(off)
    out = Image.new("RGBA", (img.width + pad * 2, img.height + pad * 2), (0, 0, 0, 0))
    sh = Image.new("RGBA", img.size, (40, 30, 20, alpha))
    sh.putalpha(img.getchannel("A").point(lambda v: v * alpha // 255))
    out.alpha_composite(sh, (pad + off[0], pad + off[1]))
    out = out.filter(ImageFilter.GaussianBlur(blur))
    out.alpha_composite(img, (pad, pad))
    return out


def word_img(text, font, fill):
    l, t, r, b = font.getbbox(text)
    asc, desc = font.getmetrics()
    img = Image.new("RGBA", (max(1, r - l + 8), asc + desc + 8), (0, 0, 0, 0))
    ImageDraw.Draw(img).text((4 - l, 4), text, font=font, fill=fill)
    return img


# ---------------- static pieces ----------------

def paper_backgrounds(n=3):
    rng = np.random.default_rng(3)
    base = np.empty((H, W, 3), np.float32)
    base[:] = PAPER
    yy, xx = np.mgrid[0:H, 0:W]
    r2 = ((xx - W / 2) / (W / 2)) ** 2 + ((yy - H * 0.45) / (H / 2)) ** 2
    if THEME == "dark":
        light = 1 + 0.9 * np.exp(-r2 * 1.6)          # soft spotlight in the middle
        grid = (((xx % 36) < 3) & ((yy % 36) < 3)) * 9  # faint dot grid
        glow = np.zeros((H, W, 3), np.float32)
        glow[..., 0] = 26 * np.exp(-(((xx - W) / 500.0) ** 2 + ((yy - H) / 700.0) ** 2))  # red glow behind mascot
    else:
        light, grid, glow = 1 - 0.06 * r2, 0, 0
    out = []
    for _ in range(n):
        g = rng.normal(0, 5.5 if THEME != "dark" else 4.0, (H // 2, W // 2)).repeat(2, 0).repeat(2, 1)
        img = np.clip(base * light[..., None] + glow + (g + grid)[..., None], 0, 255).astype(np.uint8)
        out.append(Image.fromarray(img).convert("RGBA"))
    return out


def card_from_photo(path, w=820, h=700, border=18):
    try:
        ph = Image.open(path).convert("RGB")
    except Exception:
        return None
    r = max(w / ph.width, h / ph.height) * 1.08
    ph = ph.resize((int(ph.width * r) + 1, int(ph.height * r) + 1), Image.LANCZOS)
    return ph


def frame_card(ph, zoom, w=820, h=700, border=18):
    """Crop the photo (slow zoom), add white border + rounded corners."""
    cw, ch = int(w / zoom), int(h / zoom)
    x0, y0 = (ph.width - cw) // 2, (ph.height - ch) // 2
    crop = ph.crop((x0, y0, x0 + cw, y0 + ch)).resize((w, h), Image.BILINEAR)
    card = Image.new("RGBA", (w + border * 2, h + border * 2), (0, 0, 0, 0))
    ImageDraw.Draw(card).rounded_rectangle((0, 0, card.width - 1, card.height - 1), 26, fill=WHITE)
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), 14, fill=255)
    card.paste(crop, (border, border), m)
    return card


def text_card(text, w=780, h=520):
    """Fallback when there is no photo: a big typographic sticker."""
    card = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(card)
    d.rounded_rectangle((0, 0, w - 1, h - 1), 30, fill=CARD, outline=CARD_LINE, width=3)
    for i in range(0, w, 34):  # dotted grid
        for j in range(0, h, 34):
            d.ellipse((i + 16, j + 16, i + 19, j + 19), fill=DOT)
    words = text.upper().split()
    size = 150
    while size > 60:
        f = F("head", size)
        lines, cur = [], ""
        for wd in words:
            cand = (cur + " " + wd).strip()
            if f.getlength(cand) > w - 90 and cur:
                lines.append(cur)
                cur = wd
            else:
                cur = cand
        lines.append(cur)
        if len(lines) * size * 1.05 < h - 80:
            break
        size -= 10
    y = h / 2 - len(lines) * size * 1.02 / 2
    for i, ln in enumerate(lines):
        d.text((w / 2, y + size * 0.5), ln, font=f, fill=RED if i == len(lines) - 1 else INK, anchor="mm")
        y += size * 1.02
    return card


def badge(num, idx, total):
    s = 118
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, s - 1, s - 1), 22, fill=BADGE_BG)
    d.text((s / 2, s / 2 - 10), str(num), font=F("head", 74), fill=BADGE_FG, anchor="mm")
    n = min(total, 6)
    for i in range(n):
        x = s / 2 + (i - (n - 1) / 2) * 13
        d.ellipse((x - 4, s - 22, x + 4, s - 14), fill=(WHITE if THEME == 'dark' else RED) if i == idx else (110, 110, 115))
    return img


def stamp(text, color=RED):
    f = F("head", 64)
    tw = int(f.getlength(text))
    img = Image.new("RGBA", (tw + 70, 110), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((4, 4, img.width - 5, img.height - 5), 14, outline=color, width=7)
    d.text((img.width / 2, img.height / 2 - 2), text, font=f, fill=color, anchor="mm")
    # rubber-stamp texture: punch random tiny holes
    rng = np.random.default_rng(len(text))
    a = np.array(img.getchannel("A"))
    holes = rng.random(a.shape) < 0.07
    a[holes] = (a[holes] * 0.35).astype(np.uint8)
    img.putalpha(Image.fromarray(a))
    return img


def check_badge(r=56):
    img = Image.new("RGBA", (r * 2 * 2, r * 2 * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((0, 0, r * 4 - 1, r * 4 - 1), fill=RED, outline=WHITE, width=14)
    d.line([(r * 1.15, r * 2.05), (r * 1.8, r * 2.7), (r * 2.95, r * 1.35)], fill=WHITE, width=22, joint="curve")
    return img.resize((r * 2, r * 2), Image.LANCZOS)


# ---------------- mascot ----------------

class Mascot:
    """'Bit', an original little TV-head robot. Drawn at 2x and downsampled for smooth edges."""

    def __init__(self, scale=0.5):
        self.s = scale
        self.body = self._body()
        self.faces = {}

    def _body(self):
        img = Image.new("RGBA", (900, 1000), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        ol = 12
        # halftone shadow
        for i in range(0, 900, 22):
            for j in range(250, 1000, 22):
                if (i - 470) ** 2 / 380 ** 2 + (j - 640) ** 2 / 420 ** 2 < 1:
                    d.ellipse((i + 30, j + 20, i + 37, j + 27), fill=(60, 55, 50, 120))
        # shoulders / hoodie
        d.rounded_rectangle((90, 700, 810, 1300), 190, fill=(52, 54, 62), outline=OUTLINE, width=ol)
        d.line([(450, 730), (450, 1000)], fill=(30, 30, 36), width=8)
        d.ellipse((380, 760, 410, 790), fill=RED, outline=OUTLINE, width=4)
        # neck
        d.rectangle((380, 620, 520, 720), fill=(150, 152, 160), outline=OUTLINE, width=ol)
        # antenna
        d.line([(450, 220), (450, 95)], fill=OUTLINE, width=14)
        d.ellipse((412, 40, 488, 116), fill=RED, outline=OUTLINE, width=ol)
        # ears
        d.rounded_rectangle((120, 360, 200, 500), 26, fill=(200, 202, 208), outline=OUTLINE, width=ol)
        d.rounded_rectangle((700, 360, 780, 500), 26, fill=(200, 202, 208), outline=OUTLINE, width=ol)
        # head + screen
        d.rounded_rectangle((170, 200, 730, 660), 120, fill=(250, 248, 243), outline=OUTLINE, width=ol)
        d.rounded_rectangle((228, 258, 672, 602), 86, fill=(30, 32, 40), outline=OUTLINE, width=8)
        d.ellipse((640, 600, 668, 628), fill=RED)
        return img

    def face(self, blink, mouth):
        key = (blink, mouth)
        if key not in self.faces:
            img = self.body.copy()
            d = ImageDraw.Draw(img)
            eye = (120, 230, 255)
            for ex in (360, 540):
                if blink:
                    d.rounded_rectangle((ex - 38, 390, ex + 38, 404), 7, fill=eye)
                else:
                    d.rounded_rectangle((ex - 32, 340, ex + 32, 440), 30, fill=eye)
                    d.ellipse((ex - 6, 356, ex + 14, 376), fill=WHITE)
            if mouth == 0:
                d.arc((380, 440, 520, 530), 20, 160, fill=eye, width=12)
            else:
                h = 10 + mouth * 13
                d.rounded_rectangle((395, 500 - h / 2, 505, 500 + h / 2), 16, fill=eye)
            if THEME == "dark":  # light sticker outline so Bit pops on the dark background
                rim = Image.new("RGBA", img.size, (70, 72, 84, 255))
                rim.putalpha(img.getchannel("A").point(lambda v: 255 if v > 200 else 0).filter(ImageFilter.MaxFilter(15)))
                rim.alpha_composite(img)
                img = rim
            self.faces[key] = img.resize((int(img.width * self.s), int(img.height * self.s)), Image.LANCZOS)
        return self.faces[key]


def voice_levels(wav_path):
    with wave.open(wav_path) as w:
        sr = w.getframerate()
        a = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
    hop = sr // FPS
    n = len(a) // hop
    rms = np.sqrt((a[: n * hop].reshape(n, hop) ** 2).mean(1)) if n else np.zeros(1)
    peak = np.percentile(rms, 95) if rms.max() > 0 else 1
    return np.clip(rms / (peak or 1), 0, 1)


# ---------------- renderer ----------------

def _hero_index(words):
    for i, w in enumerate(words):
        if re.search(r"\d", w):
            return i
    return max(range(len(words)), key=lambda i: len(words[i])) if words else 0


class Paper:
    def __init__(self, segments, total, sources, voice_wav=None, photos=None):
        self.segs, self.total = segments, total
        set_theme(os.environ.get("THEME", "light"))
        self.bgs = paper_backgrounds()
        self.mascot = Mascot(0.52)
        self.levels = voice_levels(voice_wav) if voice_wav else np.zeros(1)
        self.sources = sources
        self.check = check_badge()
        self.cache = {}
        counts = {}
        steps = [s for s in segments if s["kind"] != "hook"]
        for i, s in enumerate(segments):
            k = counts.get(s["kind"], 0)
            counts[s["kind"]] = k + 1
            names = KICKERS[s["kind"]]
            s["kicker"] = f"// {i + 1:02d} · {names[min(k, len(names) - 1)]}"
            s["step"] = steps.index(s) if s in steps else -1
            s["n_steps"] = len(steps)
            ph = (photos or {}).get(i) or []
            ph = [ph] if isinstance(ph, str) else ph
            s["_photos"] = [c for c in (card_from_photo(p) for p in ph) if c is not None]
            s["_chunks"] = self._chunks(s["words"])
            hl = {w.lower().strip(".,!?'\"") for w in s.get("highlight", [])}
            s["_hl"] = hl
        ist = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
        self.date = datetime.datetime.now(ist).strftime("%d %b").upper()

    @staticmethod
    def _chunks(words, max_words=6):
        out, cur = [], []
        for i, (w, s, e) in enumerate(words):
            cur.append(i)
            if len(cur) >= max_words or w.rstrip().endswith((".", "?", "!", ",")) and len(cur) >= 3:
                out.append(cur)
                cur = []
        if cur:
            out.append(cur)
        return out

    # --- pieces ---
    def _narration(self, fr, seg, t):
        words = seg["words"]
        if not words:
            return
        spoken = [i for i, w in enumerate(words) if w[1] <= t + 0.02]
        cur = spoken[-1] if spoken else 0
        chunk = next((c for c in seg["_chunks"] if cur in c), seg["_chunks"][0])
        x, y, lh = 70, 250, 84
        for i in chunk:
            if i > cur + 1 or (not spoken and i > 0):
                break
            w = words[i][0].strip()
            clean = w.lower().strip(".,!?'\"")
            hl = clean in seg["_hl"] or bool(re.search(r"\d", w))
            upcoming = i == cur + 1 or not spoken
            if hl:
                f, col = F("serif", 74), (RED if not upcoming else (236, 170, 160))
            else:
                f, col = F("sans", 62), (INK if not upcoming else GREY)
            ww = f.getlength(w + " ")
            if x + ww > W - 70 and x > 70:
                x, y = 70, y + lh
            age = t - words[i][1]
            dy = 0 if upcoming else (1 - ease_out_cubic(age / 0.15)) * 12
            ImageDraw.Draw(fr).text((x, y + dy), w, font=f, fill=col, anchor="ls")
            x += ww

    def _headline(self, fr, seg, lt):
        text = (seg.get("on_screen") or "").upper()
        if not text or seg["kind"] == "cta":
            return
        words = text.split()
        hero = _hero_index(words)
        size = 128
        while size > 70 and F("head", size).getlength(text) > 820:
            size -= 6
        f = F("head", size)
        y = 590
        ImageDraw.Draw(fr).text((72, y - size - 26), "// key " + ("number" if re.search(r"\d", text) else "point"),
                                font=F("mono", 26), fill=MUTED, anchor="ls")
        x = 70
        for i, w in enumerate(words):
            key = ("hw", w, i == hero, size)
            if key not in self.cache:
                self.cache[key] = word_img(w, f, RED if i == hero else INK)
            im = self.cache[key]
            k = (lt - 0.12 - i * 0.09) / 0.22
            if k > 0:
                s = 1 + 0.35 * (1 - ease_out_back(k, 2.2))
                paste_c(fr, im, x + im.width / 2, y - size * 0.55, s=s, a=clamp01(k * 2.5))
            x += im.width + 4
        if seg["step"] >= 0:
            b = badge(seg["step"] + 1, seg["step"], seg["n_steps"])
            k = (lt - 0.2) / 0.3
            paste_c(fr, b, W - 70 - b.width / 2, y - size * 0.6, s=0.6 + 0.4 * ease_out_back(k), a=clamp01(k * 3), rot=(1 - ease_out_cubic(k)) * 25)

    def _card(self, fr, seg, lt, dur, i):
        cx, cy = W / 2, 1060
        rot = 2.5 if i % 2 else -2.2
        k = lt / 0.4
        s = 0.55 + 0.45 * ease_out_back(k, 1.5)
        a = clamp01(k * 3)
        pics = seg["_photos"]
        if pics:
            n = len(pics)
            slot = max(dur, 0.1) / n
            cur = min(n - 1, int(lt / slot))
            if cur > 0:  # previous image stays underneath, pushed aside like a stack of prints
                prev = frame_card(pics[cur - 1], 1.05)
                paste_c(fr, shadowed(prev), cx - 70, cy + 40, s=0.9, a=1.0, rot=rot - 10)
            klt = lt - cur * slot
            k = klt / 0.4
            s = 0.55 + 0.45 * ease_out_back(k, 1.5)
            a = clamp01(k * 3)
            card = frame_card(pics[cur], 1.0 + 0.05 * clamp01(klt / slot))
            if cur % 2:
                rot = -rot
        else:
            key = ("tc", seg.get("on_screen", ""), seg.get("broll", ""))
            if key not in self.cache:
                num = re.search(r"[$₹€]?\d[\d,.]*\s?%?[KMBx]?", seg.get("on_screen", ""))
                self.cache[key] = text_card(num.group(0) if num else (seg.get("broll") or seg.get("on_screen") or "AI"))
            card = self.cache[key]
        paste_c(fr, shadowed(card), cx, cy, s=s, a=a, rot=rot + (1 - ease_out_cubic(k)) * 8)
        # decorations
        if seg["kind"] == "hook":
            kk = (lt - 0.45) / 0.25
            if kk > 0:
                st = self.cache.setdefault(("stamp", self.date), stamp(f"AI NEWS · {self.date}"))
                paste_c(fr, st, cx + 150, cy + 300, s=1 + 1.2 * (1 - ease_out_cubic(kk)), a=clamp01(kk * 2), rot=-8)
        elif seg["kind"] == "detail":
            kk = (lt - 0.55) / 0.3
            if kk > 0:
                paste_c(fr, self.check, cx + 360, cy - 280, s=ease_out_back(kk, 2.5), a=clamp01(kk * 3))
                # red ring that draws itself around the check
                rr = 92
                ImageDraw.Draw(fr).arc((cx + 360 - rr, cy - 280 - rr, cx + 360 + rr, cy - 280 + rr), -90,
                                       -90 + 360 * ease_out_cubic(kk * 0.8), fill=RED + (140,), width=4)

    def _comment(self, fr, seg, lt):
        cx, cy = W / 2, 1000
        k = ease_out_back(lt / 0.4)
        card = self.cache.get("cmt")
        if card is None:
            card = Image.new("RGBA", (820, 520), (0, 0, 0, 0))
            d = ImageDraw.Draw(card)
            d.rounded_rectangle((0, 0, 819, 519), 36, fill=COMMENT_BG, outline=CARD_LINE if THEME == 'dark' else None, width=3)
            d.text((410, 50), "Comments", font=F("sansb", 34), fill=WHITE, anchor="mm")
            for j in range(3):
                y = 120 + j * 100
                d.ellipse((40, y, 100, y + 60), fill=(70, 72, 80))
                d.rounded_rectangle((122, y + 6, 122 + 220 + j * 60, y + 24), 9, fill=(80, 82, 90))
                d.rounded_rectangle((122, y + 36, 122 + 420 - j * 70, y + 52), 8, fill=(56, 58, 66))
                d.text((770, y + 30), "♡", font=F("sans", 36), fill=(150, 150, 160), anchor="mm")
            self.cache["cmt"] = card = shadowed(card)
        paste_c(fr, card, cx, cy, s=0.6 + 0.4 * k, a=clamp01(lt * 5), rot=-1.5)
        # comment pill typing the keyword
        word = (seg.get("on_screen") or "YES").upper()
        m = re.search(r"COMMENT\s+(\w+)", seg["text"], re.I)
        word = (m.group(1).upper() if m else word.split()[0])
        typed = word[: int(clamp01((lt - 0.5) / 0.6) * len(word) + 0.999)] if lt > 0.5 else ""
        pill = Image.new("RGBA", (700, 130), (0, 0, 0, 0))
        d = ImageDraw.Draw(pill)
        sent = lt > 1.4
        d.rounded_rectangle((0, 0, 699, 129), 65, fill=RED if sent else WHITE, outline=OUTLINE, width=6)
        d.ellipse((24, 24, 106, 106), fill=WHITE if sent else RED)
        d.text((65, 66), "”", font=F("serif", 80), fill=RED if sent else WHITE, anchor="mm")
        caret = "" if sent or int(lt * 3) % 2 else "|"
        d.text((134, 66), typed + caret, font=F("head", 70), fill=WHITE if sent else OUTLINE, anchor="lm")
        d.ellipse((594, 24, 676, 106), fill=WHITE if sent else (40, 110, 240))
        d.text((635, 64), "✓" if sent else "↑", font=F("black", 50), fill=RED if sent else WHITE, anchor="mm")
        kk = (lt - 0.25) / 0.35
        paste_c(fr, shadowed(pill, blur=10), cx, cy - 330, s=0.7 + 0.3 * ease_out_back(kk), a=clamp01(kk * 3))
        tag = self.cache.setdefault("ctag", stamp("COMMENT", INK))
        paste_c(fr, tag, cx - 230, cy - 440, s=0.7, a=clamp01(kk * 3), rot=6)

    def _cta(self, fr, seg, lt):
        cx = W / 2
        f = F("head", 150)
        k1 = (lt - 0.05) / 0.3
        for j, (txt, col) in enumerate((("LIKE +", INK), ("FOLLOW", RED))):
            kk = (lt - 0.05 - j * 0.18) / 0.3
            key = ("cta", txt)
            if key not in self.cache:
                self.cache[key] = word_img(txt, f, col)
            paste_c(fr, self.cache[key], cx, 560 + j * 170, s=1 + 0.4 * (1 - ease_out_back(kk, 2)), a=clamp01(kk * 3))
        # follow button + heart
        btn = Image.new("RGBA", (560, 140), (0, 0, 0, 0))
        d = ImageDraw.Draw(btn)
        pressed = 0.9 < lt < 1.1
        d.rounded_rectangle((0, 0, 559, 139), 70, fill=BTN)
        d.text((280, 70), "+ FOLLOW", font=F("head", 70), fill=WHITE, anchor="mm")
        kk = (lt - 0.45) / 0.35
        paste_c(fr, shadowed(btn, blur=10), cx, 1000, s=(0.94 if pressed else 1) * (0.6 + 0.4 * ease_out_back(kk)), a=clamp01(kk * 3))
        series = self.cache.setdefault("series", stamp(SERIES.upper(), RED))
        k3 = (lt - 0.8) / 0.25
        if k3 > 0:
            paste_c(fr, series, cx, 1180, s=1 + 1.0 * (1 - ease_out_cubic(k3)), a=clamp01(k3 * 2), rot=-4)

    def _halftone(self, fr, t):
        bounds = [s["start"] for s in self.segs[1:]]
        if not bounds:
            return
        tb = min(bounds, key=lambda b: abs(b - t))
        p = 1 - abs(t - tb) / 0.24
        if p <= 0:
            return
        d = ImageDraw.Draw(fr)
        step = 40
        for gx in range(0, W + step, step):
            for gy in range(0, H + step, step):
                r = step * 0.62 * clamp01(p * 1.8 - 0.8 * (gx + gy) / (W + H))
                if r > 1:
                    d.ellipse((gx - r, gy - r, gx + r, gy + r), fill=HALFTONE)

    def frame(self, t):
        fi = int(t * FPS)
        fr = self.bgs[(fi // 3) % len(self.bgs)].copy()
        idx = max([i for i, s in enumerate(self.segs) if s["start"] <= t + 1e-6] or [0])
        seg = self.segs[idx]
        nxt = self.segs[idx + 1]["start"] if idx + 1 < len(self.segs) else self.total
        lt = t - seg["start"]
        d = ImageDraw.Draw(fr)
        d.text((70, 120), seg["kicker"], font=F("mono", 28), fill=MUTED, anchor="ls")
        # top-right series tag
        d.text((W - 70, 120), SERIES.upper(), font=F("mono", 28), fill=RED, anchor="rs")
        self._narration(fr, seg, t)
        if seg["kind"] == "comment":
            self._comment(fr, seg, lt)
        elif seg["kind"] == "cta":
            self._cta(fr, seg, lt)
        else:
            self._headline(fr, seg, lt)
            self._card(fr, seg, lt, nxt - seg["start"], idx)
        # mascot bottom-right, bobbing and talking
        lvl = self.levels[min(fi, len(self.levels) - 1)] if len(self.levels) else 0
        mouth = 0 if lvl < 0.08 else min(4, 1 + int(lvl * 4))
        blink = (fi % 97) < 4
        m = self.mascot.face(blink, mouth)
        bob = math.sin(t * 3.2) * 8 + lvl * 6
        tilt = math.sin(t * 1.7) * 2.5
        paste_c(fr, m, W - 230, H - m.height / 2 + 70 + bob, rot=tilt)
        if self.sources:
            d.text((70, H - 70), "source: " + ", ".join(self.sources[:2]).lower(), font=F("mono", 24), fill=MUTED, anchor="ls")
        # progress bar
        d.rectangle((0, 0, int(W * t / self.total), 8), fill=RED)
        self._halftone(fr, t)
        return fr
