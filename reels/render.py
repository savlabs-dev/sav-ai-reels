"""Step 5: put it together: backgrounds + voice + captions (+ optional music) -> 1080x1920 MP4."""
import os
import subprocess
from datetime import datetime, timedelta, timezone

W, H, FPS = 1080, 1920, 30
FONT = os.environ.get("FONT", "DejaVu Sans")
SERIES = os.environ.get("SERIES_NAME", "Daily AI Drop")
TAIL = 0.8  # seconds of silence at the end
YELLOW = "&H0000E5FF"
IST = timezone(timedelta(hours=5, minutes=30))


def _run(cmd):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *cmd], check=True)


def _ts(t):
    t = max(0.0, t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def _esc(text):
    return text.replace("\\", "/").replace("{", "(").replace("}", ")").replace("\n", " ")


def build_ass(segments, total, sources, path):
    styles = [
        # name, size, primary, outline colour, back colour, border style, outline, shadow, align, marginV
        ("Caption", 88, "&H00FFFFFF", "&H00000000", "&H80000000", 1, 7, 3, 2, 560),
        ("Keyword", 104, YELLOW, "&H00000000", "&H00000000", 1, 8, 4, 8, 360),
        ("Hook", 124, YELLOW, "&H00000000", "&H00000000", 1, 9, 5, 5, 0),
        ("Header", 54, "&H00FFFFFF", "&H002020D0", "&H002020D0", 3, 14, 0, 8, 120),
        ("Source", 34, "&H33FFFFFF", "&H00000000", "&H80000000", 1, 3, 0, 2, 110),
    ]
    out = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 0", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
    ]
    for n, size, prim, outl, back, bs, ol, sh, al, mv in styles:
        out.append(f"Style: {n},{FONT},{size},{prim},&H000000FF,{outl},{back},-1,0,0,0,100,100,0,0,{bs},{ol},{sh},{al},70,70,{mv},1")
    out += ["", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]

    def ev(start, end, style, text, layer=0):
        out.append(f"Dialogue: {layer},{_ts(start)},{_ts(end)},{style},,0,0,0,,{text}")

    date = datetime.now(IST).strftime("%d %b").upper()
    ev(0, total, "Header", f"{_esc(SERIES.upper())} · {date}")
    if sources:
        ev(0, total, "Source", "Source: " + _esc(", ".join(sources[:3])))

    pop = r"{\fscx70\fscy70\t(0,140,\fscx100\fscy100)}"
    for i, seg in enumerate(segments):
        nxt = segments[i + 1]["start"] if i + 1 < len(segments) else total
        if seg.get("on_screen"):
            if seg["kind"] == "hook":
                ev(seg["start"], nxt, "Hook", pop + _esc(seg["on_screen"].upper()), 1)
            else:
                ev(seg["start"], nxt, "Keyword", pop + _esc(seg["on_screen"].upper()), 1)
        if seg["kind"] == "hook":
            continue  # the hook text is already big on screen; captions would clutter it
        words = seg["words"]
        for g in range(0, len(words), 3):  # 3 words per caption, current word in yellow
            group = words[g:g + 3]
            for j, (w, s, e) in enumerate(group):
                end = group[j + 1][1] if j + 1 < len(group) else (words[g + 3][1] if g + 3 < len(words) else e + 0.15)
                parts = [(r"{\c&H00E5FF&}" + _esc(x.upper()) + r"{\c&H00FFFFFF&}") if k == j else _esc(x.upper()) for k, (x, _, _) in enumerate(group)]
                ev(s, end, "Caption", " ".join(parts), 2)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")


def render(segments, voice_wav, out_mp4, workdir, sources=(), music=None):
    total = segments[-1]["end"] + TAIL
    parts = []
    for i, seg in enumerate(segments):
        start = seg["start"]
        end = segments[i + 1]["start"] if i + 1 < len(segments) else total
        p = os.path.join(workdir, f"part_{i}.mp4")
        _run([
            "-stream_loop", "-1", "-i", seg["bg"], "-t", f"{end - start:.3f}", "-an",
            "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},"
                   "eq=brightness=-0.10:saturation=1.15,setsar=1",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", p,
        ])
        parts.append(p)
    concat = os.path.join(workdir, "concat.txt")
    with open(concat, "w") as f:
        f.writelines(f"file '{os.path.abspath(p)}'\n" for p in parts)
    bg = os.path.join(workdir, "bg.mp4")
    _run(["-f", "concat", "-safe", "0", "-i", concat, "-c", "copy", bg])

    ass = os.path.join(workdir, "captions.ass")
    build_ass(segments, total, list(sources), ass)
    fontsdir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "assets", "fonts"))
    sub = f"ass={ass}" + (f":fontsdir={fontsdir}" if os.path.isdir(fontsdir) else "")

    cmd = ["-i", bg, "-i", voice_wav]
    if music and os.path.exists(music):
        cmd += ["-stream_loop", "-1", "-i", music]
        audio = (f"[2:a]volume=0.07,afade=t=out:st={total - 1.2:.2f}:d=1.2[m];"
                 "[1:a]apad[v];[v][m]amix=inputs=2:duration=first:normalize=0[a]")
    else:
        audio = "[1:a]apad[a]"
    _run(cmd + [
        "-filter_complex", f"[0:v]{sub}[vid];{audio}",
        "-map", "[vid]", "-map", "[a]", "-t", f"{total:.3f}",
        "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", out_mp4,
    ])
    return total
