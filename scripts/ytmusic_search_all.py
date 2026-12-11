import json
import re
import sys
import time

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
KEY = re.search(r'"INNERTUBE_API_KEY":"([^"]+)"', page).group(1)
VER = re.search(r'"INNERTUBE_CLIENT_VERSION":"([^"]+)"', page).group(1)

QUERIES = [
    ("Когда душе твоей больно", "Ploho"),
    ("With You Around", "BANKS"),
    ("When We Were the Most Beautiful", "Ai Higuchi"),
    ("Grown-up's Paradise", "Mili"),
    ("Running In The Dark", "MONKEY MAJIK"),
    ("Proof of being alive", "Mai Kuraki"),
    ("INFECTED", "STARSET"),
]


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


def search(q):
    body = {
        "context": {"client": {"clientName": "WEB_REMIX", "clientVersion": VER, "hl": "en", "gl": "VN"}},
        "query": q,
    }
    r = S.post("https://music.youtube.com/youtubei/v1/search", params={"key": KEY, "prettyPrint": "false"}, json=body, timeout=40)
    return r.json()


for title, artist in QUERIES:
    print("###", title, "|", artist)
    for q in [f"{artist} {title}", title, f"{title} {artist} song"]:
        data = search(q)
        items = []
        walk(data, "musicResponsiveListItemRenderer", items)
        print("  Q", q, "items", len(items))
        for it in items[:5]:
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
            print("   ", " | ".join(parts[:4]), "|", vids[:1], "|", thumb[:70])
        time.sleep(0.3)
