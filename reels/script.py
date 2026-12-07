"""Step 2: turn the story into a 25-30 second reel script with Gemini (free tier).

Every reel follows Adi's template:
  hook -> details -> comment prompt -> like/follow call to action
"""
import json
import os
import re
import time

import requests

MODELS = [m for m in [os.environ.get("GEMINI_MODEL"), "gemini-flash-latest", "gemini-flash-lite-latest"] if m]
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


def gemini_json(prompt, temperature=0.7, api_key=None):
    """Call Gemini and parse JSON. Retries when Google is busy (503/429) and falls back to other free models."""
    api_key = api_key or os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not set")
    body = {"contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": temperature, "responseMimeType": "application/json"}}
    last = None
    for model in MODELS:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        for attempt in range(2):
            try:
                r = requests.post(url, json=body, headers={"x-goog-api-key": api_key}, timeout=120)
                if r.status_code in (429, 500, 502, 503, 504):
                    last = f"{model}: HTTP {r.status_code}"
                    print(f"[script] {last}, retrying in {15 * (attempt + 1)}s")
                    time.sleep(15 * (attempt + 1))
                    continue
                if r.status_code == 404:
                    last = f"{model}: not found"
                    break
                r.raise_for_status()
                text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                text = re.sub(r"^```(json)?|```$", "", text.strip(), flags=re.M)
                return json.loads(text)
            except (requests.RequestException, KeyError, ValueError) as e:
                last = f"{model}: {e}"
                print(f"[script] {last}")
                time.sleep(10)
    print(f"[script] Gemini unavailable ({last}); trying Cloudflare backup model")
    res = cloudflare_json(prompt, temperature)
    if res is not None:
        return res
    raise RuntimeError(f"Gemini and the Cloudflare backup both failed: {last}")


CF_MODELS = ["@cf/meta/llama-3.3-70b-instruct-fp8-fast", "@cf/meta/llama-3.1-8b-instruct"]


def cloudflare_json(prompt, temperature=0.7):
    """Backup writer: free Llama models on Cloudflare Workers AI (same account as the images)."""
    acct, token = os.environ.get("CLOUDFLARE_ACCOUNT_ID"), os.environ.get("CLOUDFLARE_API_TOKEN")
    if not (acct and token):
        return None
    for model in CF_MODELS:
        try:
            r = requests.post(
                f"https://api.cloudflare.com/client/v4/accounts/{acct}/ai/run/{model}",
                headers={"Authorization": f"Bearer {token}"},
                json={"messages": [{"role": "system", "content": "Reply with valid JSON only."},
                                   {"role": "user", "content": prompt}],
                      "temperature": temperature, "max_tokens": 1500},
                timeout=120,
            )
            if not r.ok:
                print(f"[script] cloudflare {model} HTTP {r.status_code}: {r.text[:300]}")
                continue
            out = r.json()["result"]["response"]
            if isinstance(out, dict):
                return out
            start = out.find("{")
            obj, _ = json.JSONDecoder().raw_decode(out[start:] if start >= 0 else out)
            return obj
        except Exception as e:
            print(f"[script] cloudflare {model}: {e}")
    return None


PICK = """You pick ONE story for a 30-second viral AI/tech news reel for a general audience in India and worldwide.
Prefer: big companies or products people know (ChatGPT, Google, Apple, Nvidia, Meta, Tesla...), launches, surprising
numbers, things that affect normal people's jobs, money or phones. Avoid: press releases, small company PR,
conferences, sponsored content, stock-tip articles, and stories with no clear fact.

Candidates:
{cands}

Return ONLY JSON: {{"pick": <number>, "why": "<one short line>"}}"""


def pick_story(stories):
    if len(stories) <= 1:
        return stories[0]
    cands = "\n".join(f"{i}. {s['headline']} (outlets: {', '.join(s['outlets'][:5])})" for i, s in enumerate(stories))
    try:
        res = gemini_json(PICK.format(cands=cands), temperature=0.2)
        i = int(res.get("pick", 0))
        print(f"[script] picked #{i}: {res.get('why', '')}")
        return stories[i if 0 <= i < len(stories) else 0]
    except Exception as e:
        print(f"[script] pick failed ({e}); using top-scored story")
        return stories[0]


def write_script(story, api_key=None):
    script = gemini_json(PROMPT.format(series=SERIES, articles=_articles_text(story)), api_key=api_key)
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
