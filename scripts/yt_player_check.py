import json
import re
import sys

import requests

sys.stdout.reconfigure(encoding="utf-8")

S = requests.Session()
S.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "http://127.0.0.1:8787/",
})
S.cookies.set("CONSENT", "YES+cb", domain=".youtube.com")
S.cookies.set("SOCS", "CAI", domain=".youtube.com")

t = S.get("https://www.youtube.com/embed/VpVXFUzXQZY", timeout=40).text
keys = re.findall(r'"INNERTUBE_API_KEY":"([^"]+)"', t)
vers = re.findall(r'"INNERTUBE_CLIENT_VERSION":"([^"]+)"', t)
print("keys", keys[:2], "vers", vers[:2])

IDS = ["VpVXFUzXQZY", "fL2otRCPCLQ", "jFG959VoT5g", "N1-DC0Pwcqw", "M6-vUDih4iA", "L2rlJu6t788", "iImwzIiL33Q"]
if keys:
    for vid in IDS:
        body = {
            "context": {
                "client": {
                    "clientName": "WEB_EMBEDDED_PLAYER",
                    "clientVersion": vers[0] if vers else "1.20240101.00.00",
                    "hl": "en",
                    "gl": "VN",
                }
            },
            "videoId": vid,
            "playbackContext": {"contentPlaybackContext": {"html5Preference": "HTML5_PREF_WANTS"}},
            "contentCheckOk": True,
            "racyCheckOk": True,
        }
        r = S.post(
            "https://www.youtube.com/youtubei/v1/player",
            params={"key": keys[0], "prettyPrint": "false"},
            json=body,
            timeout=40,
        )
        try:
            d = r.json()
        except Exception:
            print(vid, r.status_code, r.text[:200])
            continue
        ps = d.get("playabilityStatus") or {}
        vd = d.get("videoDetails") or {}
        print(
            vid,
            "|",
            ps.get("status"),
            "|",
            ps.get("reason"),
            "|",
            vd.get("lengthSeconds"),
            "|",
            vd.get("author"),
            "|",
            vd.get("title"),
        )
