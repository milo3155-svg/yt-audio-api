import os
import shutil
from flask import Flask, jsonify
import yt_dlp

app = Flask(__name__)

@app.route("/")
def health():
    return jsonify({"status": "ok"})

@app.route("/audio/<video_id>")
def get_audio(video_id):
    ydl_opts = {
        "format": "bestaudio[ext=m4a]/bestaudio/best",
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "extractor_args": {
            "youtube": {
                "player_client": ["android_vr", "ios", "tv_embedded"],
            }
        },
    }

    secret_cookies = "/etc/secrets/cookies.txt"
    tmp_cookies = "/tmp/cookies.txt"

    if os.path.exists(secret_cookies):
        shutil.copy(secret_cookies, tmp_cookies)
        ydl_opts["cookiefile"] = tmp_cookies
    elif os.path.exists("cookies.txt"):
        ydl_opts["cookiefile"] = "cookies.txt"

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(
                f"https://www.youtube.com/watch?v={video_id}",
                download=False,
            )
            url = info.get("url")
            if not url:
                return jsonify({"error": "No stream URL found"}), 404
            return jsonify({"url": url})
    except Exception as e:
        return jsonify({"error": str(e)}), 500
