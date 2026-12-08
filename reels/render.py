"""Step 5: put it together -> 1080x1920 MP4.

Layers (bottom to top):
  1. background clips with a punch-in zoom at each cut and a slow Ken Burns drift, colour graded
  2. animated graphics from overlay.py (captions, cards, buttons, flashes, particles)
  3. audio: voice + synthesised sound effects + optional music bed
"""
import os
import subprocess

from . import music as music_mod, noir, overlay, paper, sfx

W, H, FPS = 1080, 1920, 30
TAIL = 1.2  # seconds after the last word (lets the CTA animation finish)


def _run(cmd):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *cmd], check=True)


def render(segments, voice_wav, out_mp4, workdir, sources=(), music=None, has_stock=True):
    total = segments[-1]["end"] + TAIL
    parts = []
    for i, seg in enumerate(segments):
        start = seg["start"]
        end = segments[i + 1]["start"] if i + 1 < len(segments) else total
        dur = end - start
        p = os.path.join(workdir, f"part_{i}.mp4")
        # z: quick punch-in that settles (first ~0.3 s), then a slow push
        zoom = "zoompan=z='1.0+0.12*exp(-on/5)+0.0009*on':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s=1080x1920:fps=30"
        _run([
            "-stream_loop", "-1", "-i", seg["bg"], "-t", f"{dur:.3f}", "-an",
            "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},setsar=1,{zoom},"
                   "eq=contrast=1.08:saturation=1.25:brightness=-0.02,vignette=PI/5",
            "-t", f"{dur:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", p,
        ])
        parts.append(p)
    concat = os.path.join(workdir, "concat.txt")
    with open(concat, "w") as f:
        f.writelines(f"file '{os.path.abspath(p)}'\n" for p in parts)
    bg = os.path.join(workdir, "bg.mp4")
    _run(["-f", "concat", "-safe", "0", "-i", concat, "-c", "copy", bg])

    fx = sfx.track(segments, total, os.path.join(workdir, "sfx.wav"))

    inputs = ["-i", bg, "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
              "-i", voice_wav, "-i", fx]
    audio = "[2:a]apad,volume=1.0[v];[3:a]volume=0.55[x];"
    if music and os.path.exists(music):
        inputs += ["-stream_loop", "-1", "-i", music]
        audio += (f"[4:a]volume=0.07,afade=t=out:st={total - 1.2:.2f}:d=1.2[m];"
                  "[v][x][m]amix=inputs=3:duration=first:normalize=0,loudnorm=I=-13:TP=-1.2:LRA=9,aresample=48000[a]")
    else:
        audio += "[v][x]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", *inputs,
           "-filter_complex", f"[0:v][1:v]overlay=format=auto,format=yuv420p[vid];{audio}",
           "-map", "[vid]", "-map", "[a]", "-t", f"{total:.3f}",
           "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", out_mp4]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    ov = overlay.Overlay(segments, total, list(sources), has_stock=has_stock)
    try:
        overlay.stream(ov, total, proc.stdin)
    finally:
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError("ffmpeg failed while rendering the final video")
    return total


# Clear, present voice: cut rumble and mud, lift presence and air, then even out the level.
VOICE_CHAIN = ("highpass=f=85,equalizer=f=280:t=q:w=1.2:g=-2.5,equalizer=f=3400:t=q:w=1.0:g=3.5,"
               "equalizer=f=9500:t=q:w=1.0:g=1.5,acompressor=threshold=0.08:ratio=4:attack=3:release=90:makeup=2.5")


def render_paper(segments, voice_wav, out_mp4, workdir, sources=(), music=None, photos=None, style="paper"):
    """Paper / noir styles: every frame is drawn in Python, no background video.
    Music: your own file if given, otherwise an original generated bed that ducks under the voice."""
    total = segments[-1]["end"] + TAIL
    fx = sfx.track(segments, total, os.path.join(workdir, "sfx.wav"))
    if not (music and os.path.exists(music)):
        music = music_mod.track(total, os.path.join(workdir, "music.wav"), seed=segments[0]["text"],
                            drop=segments[1]["start"] if len(segments) > 1 else None) \
            if os.environ.get("MUSIC", "on") != "off" else None
    inputs = ["-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
              "-i", voice_wav, "-i", fx]
    sfx_vol = 0.5
    audio = (f"[1:a]apad,{VOICE_CHAIN},"
             f"asplit=2[v][key];[2:a]volume={sfx_vol}[x];")
    if music:
        inputs += ["-stream_loop", "-1", "-i", music]
        vol = os.environ.get("MUSIC_VOLUME", "0.26")
        audio += (f"[3:a]aformat=channel_layouts=mono,volume={vol},afade=t=out:st={total - 1.5:.2f}:d=1.5[m0];"
                  "[m0][key]sidechaincompress=threshold=0.03:ratio=7:attack=10:release=260[m];"
                  "[v][x][m]amix=inputs=3:duration=first:normalize=0,loudnorm=I=-13:TP=-1.2:LRA=9,aresample=48000[a]")
    else:
        audio += "[key]anullsink;[v][x]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-13:TP=-1.2:LRA=9,aresample=48000[a]"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", *inputs,
           "-filter_complex", f"[0:v]format=yuv420p[vid];{audio}",
           "-map", "[vid]", "-map", "[a]", "-t", f"{total:.3f}",
           "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-tune", "animation", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", out_mp4]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    from . import headline
    cls = {"noir": noir.Noir, "headline": headline.Headline}.get(style, paper.Paper)
    pp = cls(segments, total, list(sources), voice_wav=voice_wav, photos=photos)
    try:
        overlay.stream(pp, total, proc.stdin)
    finally:
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError("ffmpeg failed while rendering the final video")
    return total
