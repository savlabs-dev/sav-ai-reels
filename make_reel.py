"""Make today's AI news reel.

  python make_reel.py                      # full run: news -> script -> voice -> video -> Telegram
  python make_reel.py --script my.json     # skip news + Gemini, use a hand-written script
  python make_reel.py --dry-run            # just print today's top stories
"""
import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone

from reels import images, news, notify, render, script as scr, visuals, voice

ROOT = os.path.dirname(os.path.abspath(__file__))
IST = timezone(timedelta(hours=5, minutes=30))
HISTORY = os.path.join(ROOT, "history.json")


def load_history():
    try:
        with open(HISTORY) as f:
            return json.load(f)
    except FileNotFoundError:
        return []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--script", help="use this script JSON instead of fetching news")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--out", default=os.path.join(ROOT, "output"))
    args = ap.parse_args()

    day = datetime.now(IST).strftime("%Y-%m-%d")
    out_dir = os.path.join(args.out, day)
    work = os.path.join(out_dir, "work")
    os.makedirs(work, exist_ok=True)
    history = load_history()
    if os.environ.get("GITHUB_EVENT_NAME") == "schedule" and any(h.get("date") == day for h in history):
        print(f"[skip] a reel for {day} was already made today (manual run); nothing to do.")
        return

    if args.script:
        with open(args.script) as f:
            s = json.load(f)
        story = {"headline": s.get("title", ""), "outlets": s.get("sources", []), "articles": []}
    else:
        stories = news.top_stories(n=10, skip_titles=[h["headline"] for h in history[-7:]])
        for st in stories:
            print(f"[news] score {st['score']:>2} | {', '.join(st['outlets'])} | {st['headline']}")
        if not stories:
            sys.exit("No AI stories found in the feeds today.")
        if args.dry_run:
            return
        story = scr.pick_story(stories)
        print(f"[news] chosen: {story['headline']}")
        recent = [line for h in history[-6:] for line in h.get("lines", [])]
        s = scr.write_script(story, recent=recent)
        n = scr.word_count(s)
        print(f"[script] {n} words")
    s.setdefault("sources", story["outlets"])

    with open(os.path.join(out_dir, "script.json"), "w") as f:
        json.dump(s, f, indent=2, ensure_ascii=False)

    segs = scr.segments(s)
    wav = os.path.join(work, "voice.wav")
    dur = voice.synthesize(segs, wav)
    print(f"[voice] {dur:.1f}s")
    mp4 = os.path.join(out_dir, f"reel_{day}.mp4")
    music = os.path.join(ROOT, "assets", "music.mp3")
    style = os.environ.get("STYLE", "noir")
    if style in ("paper", "noir", "headline"):
        segs[0]["banner"] = s.get("banner") or s.get("title", "")
        pics = images.for_segments(segs, work, pexels_fallback=visuals.pexels_photo)
        total = render.render_paper(segs, wav, mp4, work, sources=s["sources"], music=music, photos=pics, style=style)
    else:  # "neon": stock video backgrounds + glowing overlay
        visuals.backgrounds(segs, work)
        total = render.render(segs, wav, mp4, work, sources=s["sources"], music=music)
    print(f"[render] {mp4} ({total:.1f}s)")

    notify.send_telegram(mp4, s)
    lines = [s["hook"]["text"], s["comment_prompt"]["text"], s["cta"]["text"]]
    history.append({"date": day, "headline": story["headline"], "title": s.get("title", ""), "lines": lines})
    with open(HISTORY, "w") as f:
        json.dump(history[-60:], f, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    main()
