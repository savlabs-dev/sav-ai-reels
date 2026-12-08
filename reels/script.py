"""Step 2: turn the story into a 25-30 second reel script with Gemini (free tier).

Every reel follows Adi's template:
  hook -> details -> comment prompt -> like/follow call to action
"""
import json
import os
import re
import time

import requests

MODELS = [m for m in [os.environ.get("GEMINI_MODEL"), "gemini-flash-latest", "gemini-2.5-flash-lite", "gemini-flash-lite-latest"] if m]
SERIES = os.environ.get("SERIES_NAME", "Daily AI Drop")
LANGUAGE = os.environ.get("LANGUAGE", "en")
LANG_RULES = {
    "en": ("", (52, 90), "60-72"),
    "te": ("""LANGUAGE: write every spoken "text" field (hook, details, comment_prompt, cta) and hook_options in natural,
conversational spoken TELUGU in Telugu script (తెలుగు లిపి), the way a young Hyderabad/Vijayawada creator talks.
Keep everyday tech words in English letters as people actually say them (AI, ChatGPT, Google, phone, app, update,
robot, chip). Write numbers as spoken Telugu words. "highlight" words must be copied exactly from the Telugu text.
Keep on_screen, image_prompts and broll in ENGLISH (on_screen in short English caps). title: Telugu + English mix.
hashtags: mix English and Telugu (#AI #TeluguTech #AINews ...).

TELUGU STYLE (very important):
- Sound like a friend on a voice note, NOT a news reader. Avoid bookish words (ప్రకటించింది, వెల్లడించింది,
  తెలియజేసింది, నిర్ణయించింది); use spoken ones (చెప్పింది, బయటపెట్టింది, లాంచ్ చేసింది, తెచ్చింది).
- One idea per sentence, max about 10 words each. Spoken connectors are welcome: "అసలు", "కానీ ఇక్కడే ట్విస్ట్",
  "ఇంకో విషయం", "ఊహించండి", "సింపుల్ గా చెప్పాలంటే".
- hook: max 9 words. Name one specific thing (an app, company, gadget or number) and open a question that only
  detail 3 answers. It must work as the very first 2 seconds with the sound OFF too.
- Detail 3 must close the hook's curiosity gap AND end on what it means for the viewer.
- comment_prompt: a two-option question answerable in ONE word (e.g. "... YES ఆ NO? కామెంట్ లో చెప్పండి.").
- cta: under 8 words, never starts with "ఇలాంటి", never "డైలీ AI updates కోసం ఫాలో చేయండి"; give a reason to follow.

TELUGU EXAMPLE (different story, copy the tone, NOT the words):
hook: "మీ next job interview ఒక robot తీసుకోవచ్చు!"
details: ["ఒక కంపెనీ వేల మంది first round interviews ని పూర్తిగా AI తోనే చేయించింది.",
          "కానీ ఇక్కడే ట్విస్ట్. చాలామందికి తాము మనిషితో మాట్లాడట్లేదని కూడా తెలీదు.",
          "ఇది వర్కౌట్ అయితే, మీ next interview లో అవతల ఉండేది AI నే."]
comment_prompt: "AI interview కి మీరు రెడీనా? YES ఆ NO, కామెంట్ చేయండి."
cta: "రోజూ ఒక AI షాక్ కావాలంటే ఫాలో అవ్వండి."
""", (35, 72), "48-58"),
}

PROMPT = """You write scripts for a viral YouTube Shorts / Instagram Reels series called "{series}".
It explains the day's top AI/tech news to a general audience in 25-30 seconds.

STORY (several outlets reporting the same event):
{articles}

VOICE: talk like a smart, slightly hyped friend sending a voice note, not a news anchor. Simple spoken English a
12-year-old gets. Contractions (it's, they're, you'll). Short punchy sentences, with the odd longer one for rhythm.
Every sentence adds something NEW; never repeat or rephrase the hook. Banned filler: "In today's news",
"This is a big deal", "game-changer", "let's dive in", "in a world where", "buckle up", "stay tuned",
"revolutionize", "landscape", "delve", "exciting times".

RETENTION TRICKS (use them):
- Open a curiosity gap in the hook that only gets closed in detail 3, so people watch to the end.
- Make it about the VIEWER: "your phone", "your job", "your feed", "you'll".
- Use one vivid, concrete detail or comparison (e.g. "that's like every person in Mumbai...") built ONLY from
  facts in the articles.
- Put a pattern-break word at the start of detail 2 or 3 ("But.", "Here's the catch.", "Plot twist:").
- End detail 3 on a stake or a cliffhanger, not a summary.

EXAMPLE of the tone (different story, do not copy the words):
hook: "Your next job interview might be with a robot. And it's already happening."
details: ["A company just let an AI run thousands of first-round interviews, start to finish.",
          "Here's the catch. Candidates didn't always know they weren't talking to a human.",
          "And if this works, every big company will want one before next year's hiring season."]
comment_prompt: "Would you rather be interviewed by AI or a human? One word."
cta: "Follow for the AI news that actually affects you."

TODAY'S HOOK STYLE: {hook_style}

DON'T REUSE these lines from recent reels (write something clearly different):
{recent}

Rules:
- Use ONLY facts stated in the articles above. Never invent numbers, names, quotes or comparisons that aren't
  derivable from them.
- Total voiceover 60-72 words (about 27 seconds).
- hook_options: write 3 different hooks (max 12 words each) in today's style, then put the most scroll-stopping
  one in hook.text. Specific (a name, number or object), no clickbait lies.
- details: exactly 3 sentences: (1) what happened, concretely; (2) why it matters to the viewer;
  (3) the twist / what happens next, ending on stakes. Each starts differently.
- comment_prompt: one line about THIS story that invites an opinion or a one-word answer, max 14 words.
  Make it specific to the story, not a generic "yes or no".
- cta: max 9 words asking to like/follow for daily AI news, phrased freshly (not the recent ones above).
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
{{"hook_options": ["", "", ""],
  "hook": {{"text": "", "on_screen": "", "highlight": [], "image_prompts": [], "broll": ""}},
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
                return json.loads(text, strict=False)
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
            obj, _ = json.JSONDecoder(strict=False).raw_decode(out[start:] if start >= 0 else out)
            return obj
        except Exception as e:
            print(f"[script] cloudflare {model}: {e}")
    return None


PICK = """You pick ONE story for a 30-second viral AI/tech news reel for young people (18-30) in India and worldwide.
Test: would someone forward this to a friend with "bro did you see this?!" Pick the story most likely to.
Strongly prefer: new things people can USE or SEE (an app feature, a gadget, a robot, a free tool), a famous
product or person (ChatGPT, Google, Apple, Samsung, Meta, Elon Musk, Tesla...), a jaw-dropping number, something
funny or weird, or a change to jobs, money, phones or social media.
Avoid: government policy and regulation, security/cryptography, lawsuits, stock market and investing pieces,
earnings, conferences, press releases, small-company PR, and anything you'd need background to understand.
NEVER pick tragedies, violence, deaths, crime, or personal scandals (affairs, lawsuits), even if they would spread.

Candidates:
{cands}

Return ONLY JSON: {{"pick": <number>, "why": "<one short line>"}}"""


def pick_story(stories):
    if len(stories) <= 1:
        return stories[0]
    import random

    order = list(range(len(stories)))
    random.shuffle(order)  # models tend to favour the last item; shuffle so position doesn't matter
    stories = [stories[i] for i in order]
    cands = "\n".join(f"{i}. {s['headline']} | {s['articles'][0]['summary'][:160]} (outlets: {', '.join(s['outlets'][:4])})"
                      for i, s in enumerate(stories))
    try:
        res = gemini_json(PICK.format(cands=cands), temperature=0.2)
        i = int(res.get("pick", 0))
        print(f"[script] picked #{i}: {res.get('why', '')}")
        return stories[i if 0 <= i < len(stories) else 0]
    except Exception as e:
        print(f"[script] pick failed ({e}); using top-scored story")
        return stories[0]


HOOK_STYLES = [
    "a surprising number up front (e.g. 'One point five billion people just got...')",
    "a direct question to the viewer (e.g. 'Would you let an AI...?')",
    "a bold, specific statement (e.g. 'Your next phone call might not be a human.')",
    "a 'this just happened' moment (e.g. 'Google quietly switched on...')",
    "a relatable everyday scene (e.g. 'Imagine ordering lunch and a robot...')",
    "a contrast or twist (e.g. 'Everyone expected X. Instead, Y.')",
]


def write_script(story, recent=None, api_key=None):
    import random

    recent = recent or []
    style = random.Random(story.get("headline", "")).choice(HOOK_STYLES)
    rec = "\n".join(f"- {r}" for r in recent[-12:]) or "- (none yet)"
    lang_rule, _, target = LANG_RULES.get(LANGUAGE, LANG_RULES["en"])
    prompt = PROMPT.format(series=SERIES, articles=_articles_text(story), hook_style=style, recent=rec)
    prompt = prompt.replace("Total voiceover 60-72 words", f"Total voiceover {target} words")
    if lang_rule:
        prompt = lang_rule + "\n" + prompt
    last = None
    for attempt in range(3):
        script = gemini_json(prompt, temperature=0.9, api_key=api_key)
        problem = _check(script)
        if not problem:
            return finalize(script, story)
        last = problem
        print(f"[script] draft rejected ({problem}); writing again")
    raise RuntimeError(f"Could not get a usable script: {last}")


def _check(sc):
    if not isinstance(sc, dict):
        return "not an object"
    for k in ("hook", "comment_prompt", "cta"):
        if not isinstance(sc.get(k), dict) or not str(sc[k].get("text", "")).strip():
            return f"missing {k}"
    det = sc.get("details")
    if not isinstance(det, list) or len(det) < 2 or not all(isinstance(d, dict) and d.get("text") for d in det):
        return "missing details"
    words = sum(len(str(p.get("text", "")).split()) for p in [sc["hook"], *det, sc["comment_prompt"], sc["cta"]])
    lo, hi = LANG_RULES.get(LANGUAGE, LANG_RULES["en"])[1]
    if words < lo or words > hi:
        return f"{words} words (need {lo}-{hi})"
    for part in [sc["hook"], *det, sc["comment_prompt"], sc["cta"]]:
        part.setdefault("on_screen", "")
        part.setdefault("highlight", [])
        part.setdefault("image_prompts", [])
        part.setdefault("broll", "technology")
    sc.setdefault("title", sc["hook"]["text"][:60] + " #AI #Shorts")
    sc.setdefault("description", "")
    sc.setdefault("hashtags", ["#AI", "#AINews", "#Tech", "#Shorts"])
    return None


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
