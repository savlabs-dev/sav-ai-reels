"""Step 2: turn the story into a 25-30 second reel script with Gemini (free tier).

Every reel follows Adi's template:
  hook -> details -> comment prompt -> like/follow call to action
"""
import json
import os
import re

import requests

MODEL = os.environ.get("GEMINI_MODEL", "gemini-flash-latest")
SERIES = os.environ.get("SERIES_NAME", "Daily AI Drop")

PROMPT = """You write scripts for a viral YouTube Shorts / Instagram Reels series called "{series}".
It explains the day's top AI/tech news to a general audience in 25-30 seconds.

STORY (several outlets reporting the same event):
{articles}

Write the voiceover in simple spoken English (a 12-year-old should understand it).
Rules:
- Use ONLY facts stated in the articles above. Never invent numbers, names or quotes.
- Total voiceover 60-75 words.
- hook: max 12 words, surprising, makes people stop scrolling. No clickbait lies.
- details: exactly 3 short sentences: what happened, why it matters, what's next.
- comment_prompt: one line that makes people comment, e.g. a yes/no question or "Comment X and I'll explain...". Max 15 words.
- cta: "Like and follow for your daily AI update." (you may vary it slightly, max 10 words)
- Spell numbers the way they should be spoken ("sixty thousand", "fifty five percent").
- For each part also give on_screen: 1-4 punchy words (may use digits and symbols, e.g. "55% of stores"; no emoji).
- highlight: for each part, 1-2 important words copied exactly from its text (shown in red italic).
- image_prompts: for hook and each detail, 2 short scene descriptions for an illustrator that SHOW the idea
  literally so a child would understand it (e.g. "cute robots pushing shopping carts through a busy mall",
  "a worried shopper holding a wallet away from a robot"). Concrete objects, people and actions; no text,
  no real brand logos, no real people's faces. For comment_prompt and cta use [].
- broll: for each part, 2-3 word stock-video search term (generic visuals, no brands/people's names).
- title: YouTube Shorts title, max 70 chars, ends with #AI #Shorts
- description: 2 lines + the source outlet names.
- hashtags: 5 relevant hashtags.

Return ONLY JSON:
{{"hook": {{"text": "", "on_screen": "", "highlight": [], "image_prompts": [], "broll": ""}},
  "details": [{{"text": "", "on_screen": "", "highlight": [], "image_prompts": [], "broll": ""}}, ...3],
  "comment_prompt": {{"text": "", "on_screen": "", "highlight": [], "image_prompts": [], "broll": ""}},
  "cta": {{"text": "", "on_screen": "", "highlight": [], "image_prompts": [], "broll": ""}},
  "title": "", "description": "", "hashtags": []}}"""


def _articles_text(story):
    lines = []
    for a in story["articles"]:
        lines.append(f"- [{a['outlet']}] {a['title']}\n  {a['summary'][:500]}")
    return "\n".join(lines)


def write_script(story, api_key=None):
    api_key = api_key or os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not set")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"
    body = {
        "contents": [{"parts": [{"text": PROMPT.format(series=SERIES, articles=_articles_text(story))}]}],
        "generationConfig": {"temperature": 0.7, "responseMimeType": "application/json"},
    }
    r = requests.post(url, json=body, headers={"x-goog-api-key": api_key}, timeout=90)
    r.raise_for_status()
    text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
    text = re.sub(r"^```(json)?|```$", "", text.strip(), flags=re.M)
    script = json.loads(text)
    return finalize(script, story)


def finalize(script, story):
    script["sources"] = story.get("outlets", [])
    script["links"] = [a["link"] for a in story.get("articles", [])][:4]
    return script


def segments(script):
    """Flatten into the ordered list of spoken parts."""
    return [
        {"kind": "hook", **script["hook"]},
        *({"kind": "detail", **d} for d in script["details"]),
        {"kind": "comment", **script["comment_prompt"]},
        {"kind": "cta", **script["cta"]},
    ]


def word_count(script):
    return sum(len(s["text"].split()) for s in segments(script))
