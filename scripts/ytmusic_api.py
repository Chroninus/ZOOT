import json
import re
import sys

import requests

sys.stdout.reconfigure(encoding="utf-8")

S = requests.Session()
S.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
})
S.cookies.set("CONSENT", "YES+cb", domain=".youtube.com")
S.cookies.set("SOCS", "CAI", domain=".youtube.com")

page = S.get("https://music.youtube.com/", timeout=40).text
m = re.search(r'"INNERTUBE_API_KEY":"([^"]+)"', page)
print("key", bool(m), m.group(1) if m else None)
m2 = re.search(r'"INNERTUBE_CLIENT_VERSION":"([^"]+)"', page)
print("ver", m2.group(1) if m2 else None)


def walk(obj, key, out):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == key:
                out.append(v)
            walk(v, key, out)
    elif isinstance(obj, list):
        for v in obj:
            walk(v, key, out)


def text_of(node):
    if not node:
        return ""
    if isinstance(node, str):
        return node
    return "".join(r.get("text", "") for r in (node.get("runs") or [])) or node.get("simpleText", "") or ""


if m:
    url = "https://music.youtube.com/youtubei/v1/search"
    params = {"key": m.group(1), "prettyPrint": "false"}
    body = {
        "context": {
            "client": {
                "clientName": "WEB_REMIX",
                "clientVersion": m2.group(1) if m2 else "1.20240101.01.00",
                "hl": "en",
                "gl": "VN",
            }
        },
        "query": "Mai Kuraki Proof of being alive",
        "params": "EgWKAQIIAWoKEAkQBRAKEAMQBA%3D%3D",
    }
    r = S.post(url, params=params, json=body, timeout=40)
    print("status", r.status_code, len(r.text))
    data = r.json()
    items = []
    walk(data, "musicResponsiveListItemRenderer", items)
    print("items", len(items))
    for it in items[:8]:
        cols = it.get("flexColumns") or []
        parts = [text_of(c.get("musicResponsiveListItemFlexColumnRenderer", {}).get("text", {})) for c in cols]
        vids = []
        walk(it, "videoId", vids)
        thumbs = []
        walk(it, "musicThumbnailRenderer", thumbs)
        thumb = ""
        if thumbs:
            ts = thumbs[0].get("thumbnail", {}).get("thumbnails", [])
            if ts:
                thumb = ts[-1].get("url", "")
        print("  ", " | ".join(parts[:4]), "|", vids[:1], "|", thumb[:80])
