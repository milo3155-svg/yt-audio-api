import os
import shutil
import time
import urllib.request
import urllib.error
from flask import Flask, jsonify, request, Response, stream_with_context
import yt_dlp

app = Flask(__name__)

_CACHE = {}
_CACHE_TTL = 1800  # 30 minutos


def _extract_stream(video_id):
    now = time.time()
    cached = _CACHE.get(video_id)
    if cached and now - cached["ts"] < _CACHE_TTL:
        return cached

    ydl_opts = {
        "format": "bestaudio/best",
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "extractor_args": {
            "youtube": {
                "player_client": ["tv", "mweb", "web"],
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

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(
            f"https://www.youtube.com/watch?v={video_id}",
            download=False,
        )
        url = info.get("url")
        if not url:
            return None
        entry = {
            "url": url,
            "headers": info.get("http_headers") or {},
            "ts": now,
        }
        _CACHE[video_id] = entry
        return entry


@app.route("/")
def health():
    return jsonify({"status": "ok"})


@app.route("/audio/<video_id>")
def get_audio(video_id):
    try:
        entry = _extract_stream(video_id)
        if not entry:
            return jsonify({"error": "No stream URL found"}), 404
        stream_url = f"https://{request.host}/stream/{video_id}"
        return jsonify({"url": stream_url})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/stream/<video_id>", methods=["GET", "HEAD"])
def stream_audio(video_id):
    try:
        entry = _extract_stream(video_id)
        if not entry:
            return jsonify({"error": "No stream URL found"}), 404

        req_headers = dict(entry["headers"])
        range_header = request.headers.get("Range")
        if range_header:
            req_headers["Range"] = range_header

        req = urllib.request.Request(
            entry["url"],
            headers=req_headers,
            method=request.method,
        )
        upstream = urllib.request.urlopen(req, timeout=30)

        resp_headers = {}
        for h in ("Content-Type", "Content-Length", "Content-Range", "Accept-Ranges"):
            val = upstream.headers.get(h)
            if val:
                resp_headers[h] = val
        if "Accept-Ranges" not in resp_headers:
            resp_headers["Accept-Ranges"] = "bytes"

        status = upstream.status

        if request.method == "HEAD":
            upstream.close()
            return Response(b"", status=status, headers=resp_headers)

        def generate():
            try:
                while True:
                    chunk = upstream.read(65536)
                    if not chunk:
                        break
                    yield chunk
            finally:
                upstream.close()

        return Response(
            stream_with_context(generate()),
            status=status,
            headers=resp_headers,
        )
    except urllib.error.HTTPError as e:
        if e.code in (403, 404, 410):
            _CACHE.pop(video_id, None)
        return jsonify({"error": f"Upstream HTTP {e.code}"}), e.code
    except Exception as e:
        return jsonify({"error": str(e)}), 500
