# Daily AI Drop: automatic AI news reels

Every morning at **6:00 AM IST** this repo makes a 25-30 second vertical reel
about the day's top AI/tech story and sends it to your phone on Telegram.
You fact-check it (2 minutes) and post it to YouTube Shorts / Instagram Reels.

Cost: **₹0**. Everything runs on free tiers.

## What happens each morning

| Step | Tool (free) | File |
|---|---|---|
| 1. Find the story most outlets are covering | RSS feeds (Google News, TechCrunch, The Verge, ...) | `reels/news.py` |
| 2. Write the script: hook → 3 details → comment prompt → like/follow | Gemini API free tier | `reels/script.py` |
| 3. Voiceover | Kokoro TTS (Apache-2.0, commercial use OK) | `reels/voice.py` |
| 4. Background video | Pexels (free licence) or colour gradient | `reels/visuals.py` |
| 5. Captions + assembly, 1080×1920 | FFmpeg | `reels/render.py` |
| 6. Send to your phone | Telegram bot | `reels/notify.py` |

The schedule lives in `.github/workflows/daily-reel.yml`.

## One-time setup (about 15 minutes)

Add these in GitHub: **Settings → Secrets and variables → Actions → New repository secret**.

| Secret | Where to get it |
|---|---|
| `GEMINI_API_KEY` | https://aistudio.google.com/apikey → "Create API key" |
| `PEXELS_API_KEY` | https://www.pexels.com/api/ → sign up → "Your API key" |
| `TELEGRAM_BOT_TOKEN` | In Telegram, message **@BotFather** → `/newbot` → copy the token |
| `TELEGRAM_CHAT_ID` | Send any message to your new bot, then open `https://api.telegram.org/bot<TOKEN>/getUpdates` and copy `"chat":{"id": ...}` |

Optional: put a background track at `assets/music.mp3` (YouTube Audio Library, "no attribution required").
Optional: set a repository **variable** `SERIES_NAME` to rename the series, and `STYLE` to `paper` (default: paper texture, red serif accents, robot mascot "Bit") or `neon` (stock video + glowing captions), and `THEME` to `light` or `dark` for the paper style.

## Run it now (without waiting for 6 AM)

GitHub → **Actions** → **Daily AI reel** → **Run workflow**.
To render a hand-written script instead, type its path, e.g. `samples/2026-12-04_black_friday_agents.json`.
The video is attached to the run under **Artifacts** and also sent to Telegram.

## Before you post: 2-minute checklist

1. Open the source links in the Telegram message. Do the numbers match?
2. Watch once with sound. Any word pronounced badly?
3. Paste the title, description and hashtags, then post.
