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
S.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
})
S.cookies.set("CONSENT", "YES+cb", domain=".youtube.com")
S.cookies.set("SOCS", "CAI", domain=".youtube.com")


def initial(html):
    m = re.search(r"var ytInitialData = (\{.*?\});</script>", html, re.S)
    if m:
        return json.loads(m.group(1))
    m = re.search(r'window\["ytInitialData"\]\s*=\s*(\{.*?\});', html, re.S)
    if m:
        return json.loads(m.group(1))
    return None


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
    url = "https://www.youtube.com/results?search_query=" + quote_plus(q)
    r = S.get(url, timeout=40)
    data = initial(r.text)
    print("###", title, "|", artist, "|", r.status_code, len(r.text), "data", bool(data))
    if not data:
        continue
    items = []
    walk(data, "videoRenderer", items)
    for it in items[:8]:
        vid = it.get("videoId")
        t = text_of(it.get("title"))
        owner = ""
        owners = []
        walk(it.get("ownerText") or {}, "text", owners)
        owner = "".join(owners)
        length = text_of(it.get("lengthText"))
        views = text_of(it.get("viewCountText"))
        print("  ", vid, "|", t, "|", owner, "|", length, "|", views)
    time.sleep(0.4)
