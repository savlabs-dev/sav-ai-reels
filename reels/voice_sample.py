"""Find Adi's voice sample: the latest voice note / audio sent to the Telegram bot.

The Telegram file id is remembered in voice_sample.json (useless without the bot token, so safe in a
public repo). The audio itself is never committed. Prints the path of a 24 kHz WAV, or nothing.
"""
import json
import os
import subprocess
import sys
import time

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(ROOT, "voice_sample.json")


def main(out_wav):
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not token:
        return
    api = f"https://api.telegram.org/bot{token}"
    state = json.load(open(STATE)) if os.path.exists(STATE) else {}
    # newest voice/audio message from Adi's chat (Telegram keeps updates for ~24h)
    try:
        ups = requests.get(f"{api}/getUpdates", params={"allowed_updates": json.dumps(["message"])}, timeout=30).json()
        for u in ups.get("result", []):
            m = u.get("message") or {}
            if str(m.get("chat", {}).get("id")) != str(chat):
                continue
            media = m.get("voice") or m.get("audio") or (m.get("document") if str(m.get("document", {}).get("mime_type", "")).startswith("audio") else None)
            if media and media.get("duration", 10) >= 6 and m["date"] > state.get("date", 0):
                state = {"file_id": media["file_id"], "date": m["date"], "duration": media.get("duration")}
                with open(STATE, "w") as f:
                    json.dump(state, f)
                requests.post(f"{api}/sendMessage", data={"chat_id": chat, "text":
                              "Got your new voice sample ✅ Reels will now use your voice."}, timeout=30)
                print(f"[sample] new voice sample ({state.get('duration')}s)", file=sys.stderr)
    except Exception as e:
        print(f"[sample] couldn't check Telegram: {e}", file=sys.stderr)
    if not state.get("file_id"):
        return
    try:
        data = None
        for attempt in range(5):
            try:
                info = requests.get(f"{api}/getFile", params={"file_id": state["file_id"]}, timeout=30).json()
                path = info["result"]["file_path"]
                r = requests.get(f"https://api.telegram.org/file/bot{token}/{path}", timeout=60)
                r.raise_for_status()
                data = r.content
                break
            except Exception as e:
                print(f"[sample] download attempt {attempt + 1} failed: {e}", file=sys.stderr)
                time.sleep(4 * (attempt + 1))
        if data is None:
            return
        raw = out_wav + ".src"
        with open(raw, "wb") as f:
            f.write(data)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", raw, "-ac", "1", "-ar", "24000",
                        "-af", "highpass=f=70,afftdn=nf=-25,loudnorm=I=-18", "-t", "40", out_wav], check=True)
        os.remove(raw)
        print(out_wav)
    except Exception as e:
        print(f"[sample] couldn't download sample: {e}", file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1])
