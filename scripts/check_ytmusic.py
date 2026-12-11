import json
import re
import sys
import time
from urllib.parse import quote_plus

import requests

sys.stdout.reconfigure(encoding="utf-8")

TRACKS = [
    ("Когда душе твоей больно", "Ploho"),
    ("With You Around", "BANKS"),
    ("When We Were the Most Beautiful", "ヒグチアイ"),
    ("Grown-up's Paradise", "Mili"),
    ("Running In The Dark", "MONKEY MAJIK"),
    ("Proof of being alive", "倉木麻衣"),
    ("INFECTED", "STARSET"),
]

S = requests.Session()
S.headers.update(
    {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
        "Accept-Language": "en-US,en;q=0.9",
    }
)
S.cookies.set("CONSENT", "YES+cb", domain=".youtube.com")


def extract_initial(html):
    m = re.search(r"var ytInitialData = (\{.*?\});</script>", html, re.S)
    if not m:
        m = re.search(r'window\["ytInitialData"\] = (\{.*?\});', html, re.S)
    if not m:
        return None
    return json.loads(m.group(1))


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
    runs = node.get("runs") or []
    if runs:
        return "".join(r.get("text", "") for r in runs)
    return node.get("simpleText", "") or ""


for title, artist in TRACKS:
    q = f"{artist} {title}"
    url = "https://music.youtube.com/search?q=" + quote_plus(q)
    try:
        r = S.get(url, timeout=40)
        data = extract_initial(r.text)
    except Exception as exc:
        print("ERR", title, exc)
        continue
    print("###", title, "|", artist, "|", r.status_code, len(r.text), "data", bool(data))
    if not data:
        continue
    items = []
    walk(data, "musicResponsiveListItemRenderer", items)
    for it in items[:8]:
        cols = it.get("flexColumns") or []
        parts = [text_of(c.get("musicResponsiveListItemFlexColumnRenderer", {}).get("text", {})) for c in cols]
        thumbs = []
        walk(it, "musicThumbnailRenderer", thumbs)
        thumb = ""
        if thumbs:
            t = thumbs[0].get("thumbnail", {}).get("thumbnails", [])
            if t:
                thumb = t[-1].get("url", "")
        vid = None
        for k in ("videoId",):
            found = []
            walk(it, k, found)
            if found:
                vid = found[0]
                break
        print("  ", " | ".join(parts[:3]), "|", vid, "|", thumb[:80])
    time.sleep(0.4)
