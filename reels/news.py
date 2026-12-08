"""Step 1: find today's top AI story from free RSS feeds.

A story scores higher when many different outlets cover it in the last 24 hours.
"""
import calendar
import re
import time

import feedparser

FEEDS = {
    "Google News": "https://news.google.com/rss/search?q=OpenAI+OR+ChatGPT+OR+Gemini+OR+Anthropic+OR+Nvidia+OR+%22AI+model%22+OR+%22AI+chip%22+when:1d&hl=en-IN&gl=IN&ceid=IN:en",
    "Google News Tech": "https://news.google.com/rss/topics/CAAqJggKIiBDQkFTRWdvSUwyMHZNRGRqTVhZU0FtVnVHZ0pWVXlnQVAB?hl=en-US&gl=US&ceid=US:en",
    "TechCrunch": "https://techcrunch.com/category/artificial-intelligence/feed/",
    "The Verge": "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml",
    "VentureBeat": "https://venturebeat.com/category/ai/feed/",
    "Ars Technica": "https://feeds.arstechnica.com/arstechnica/technology-lab",
    "Hacker News": "https://hnrss.org/frontpage?points=150",
    "MIT Tech Review": "https://www.technologyreview.com/topic/artificial-intelligence/feed",
}

AI_WORDS = re.compile(
    r"\b(ai|a\.i\.|artificial intelligence|openai|chatgpt|gpt|gemini|claude|anthropic|"
    r"llm|nvidia|copilot|deepmind|mistral|meta ai|llama|grok|xai|robot|chip|agent)s?\b",
    re.I,
)
STOP = set(
    "the a an and or of to in on for with at by from is are was were be this that it its as "
    "after over into new says say said how why what will can could about more than up out "
    "you your we our their they he she his her has have had not but just now ai artificial intelligence "
    "technology tech 2026 news today report".split()
)
MAX_AGE_HOURS = 30
# Big, trusted outlets count double, so press releases and tiny sites don't win
MAJOR = re.compile(r"reuters|verge|techcrunch|cnbc|bloomberg|bbc|wired|ars technica|engadget|axios|the information|"
                   r"new york times|wall street|financial times|business insider|venturebeat|mit tech|hacker news|"
                   r"guardian|associated press|cnn|forbes|times of india|ndtv|mint|economic times|indian express|"
                   r"hindustan times|moneycontrol|the hindu|zdnet|9to5|tom's hardware|the decoder", re.I)


def _words(text):
    words = re.findall(r"[a-z0-9]+", text.lower().replace(",", ""))
    return {w[:-1] if w.endswith("s") and len(w) > 4 else w for w in words if w not in STOP and len(w) > 1}


def _age_hours(entry):
    t = entry.get("published_parsed") or entry.get("updated_parsed")
    if not t:
        return 12.0
    return (time.time() - calendar.timegm(t)) / 3600


def fetch_items():
    items = []
    for outlet, url in FEEDS.items():
        try:
            feed = feedparser.parse(url, agent="Mozilla/5.0 (news-reels bot)")
        except Exception as e:  # one bad feed must not stop the run
            print(f"[news] {outlet} failed: {e}")
            continue
        for e in feed.entries[:40]:
            title = re.sub(r"\s+-\s+[^-]+$", "", e.get("title", "")) if outlet == "Google News" else e.get("title", "")
            summary = re.sub(r"<[^>]+>", " ", e.get("summary", ""))[:600]
            if not AI_WORDS.search(title + " " + summary):
                continue
            if _age_hours(e) > MAX_AGE_HOURS:
                continue
            src = e.get("source", {}).get("title") if outlet == "Google News" else outlet
            items.append({
                "title": title.strip(),
                "summary": summary.strip(),
                "link": e.get("link", ""),
                "outlet": src or outlet,
                "words": _words(title),
            })
    print(f"[news] {len(items)} AI items from {len(FEEDS)} feeds")
    return items


FINANCE = re.compile(r"nasdaq|tradingview|barron|benzinga|motley|yahoo finance|investing\.com|kotak|seeking alpha|"
                     r"marketbeat|zacks|stocktwits|marketwatch|insidermonkey|gurufocus", re.I)
STOCKY = re.compile(r"\b(stock|shares|price target|buy now|prediction:|dividend|portfolio|valuation|earnings call)\b", re.I)

# Tragedies, violence and personal scandals: never turned into a hype reel.
DARK = re.compile(r"\b(shoot\w*|shooter|killed|kills?|deaths?|dead|died|suicid\w*|murder\w*|terror\w*|attack\w*|"
                  r"abuse\w*|assault\w*|rape|massacre|bomb\w*|war|affairs?|sex\w*|lawsuits?|sued|sues|arrest\w*)\b", re.I)


def cluster(items, min_overlap=0.3):
    """Group headlines about the same event (simple word overlap)."""
    clusters = []
    items = [i for i in items if not FINANCE.search(i["outlet"]) and not STOCKY.search(i["title"]) and not DARK.search(i["title"])]
    for it in items:
        for c in clusters:
            inter = len(it["words"] & c["words"])
            if inter >= 2 and inter / max(1, min(len(it["words"]), len(c["words"]))) >= min_overlap:
                c["items"].append(it)
                c["words"] |= it["words"]
                break
        else:
            clusters.append({"words": set(it["words"]), "items": [it]})
    for c in clusters:
        c["outlets"] = sorted({i["outlet"] for i in c["items"]})
        c["score"] = sum(2 if MAJOR.search(o) else 1 for o in c["outlets"]) * 2 + len(c["items"])
    return sorted(clusters, key=lambda c: c["score"], reverse=True)


def top_stories(n=3, skip_titles=()):
    clusters = cluster(fetch_items())
    out = []
    for c in clusters:
        lead = c["items"][0]
        if any(_words(lead["title"]) & _words(s) and len(_words(lead["title"]) & _words(s)) >= 4 for s in skip_titles):
            continue  # covered recently
        out.append({
            "headline": lead["title"],
            "articles": [{k: i[k] for k in ("title", "summary", "link", "outlet")} for i in c["items"][:6]],
            "outlets": c["outlets"],
            "score": c["score"],
        })
        if len(out) >= n:
            break
    return out


if __name__ == "__main__":
    for s in top_stories():
        print(s["score"], s["outlets"], s["headline"])
