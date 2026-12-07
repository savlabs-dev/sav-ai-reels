"""Step 6: send the finished reel to Adi's phone on Telegram for a quick fact-check."""
import os

import requests


def _post_text(script):
    tags = " ".join(script.get("hashtags", []))
    links = "\n".join(script.get("links", []))
    return (
        f"TITLE:\n{script.get('title', '')}\n\n"
        f"DESCRIPTION:\n{script.get('description', '')}\n{tags}\n\n"
        f"CHECK THESE SOURCES BEFORE POSTING:\n{links}"
    )


def send_telegram(video_path, script):
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not (token and chat):
        print("[notify] Telegram not configured; download the reel from the GitHub run instead.")
        return False
    base = f"https://api.telegram.org/bot{token}"
    with open(video_path, "rb") as f:
        r = requests.post(f"{base}/sendVideo", data={"chat_id": chat, "caption": "Today's reel is ready 👇",
                                                    "supports_streaming": "true"},
                          files={"video": f}, timeout=300)
    if not r.ok:
        print(f"[notify] Telegram sendVideo failed HTTP {r.status_code}: {r.text[:300]}")
        return False
    m = requests.post(f"{base}/sendMessage", data={"chat_id": chat, "text": _post_text(script)[:4000],
                                                   "disable_web_page_preview": "true"}, timeout=60)
    if not m.ok:
        print(f"[notify] Telegram sendMessage failed HTTP {m.status_code}: {m.text[:300]}")
    print("[notify] sent to Telegram")
    return True
