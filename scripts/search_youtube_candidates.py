import json
import re
import sys
import time
from urllib.parse import quote_plus

import requests

sys.stdout.reconfigure(encoding="utf-8")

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
    return json.loads(m.group(1)) if m else None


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


QUERIES = {
    "proof": [
        "Mai Kuraki Proof of being alive official audio",
        "倉木麻衣 Proof of being alive",
        "Proof of being alive 倉木麻衣 official",
        "Mai Kuraki Proof of being alive Arknights",
    ],
    "ploho": [
        "Ploho When Your Soul Hurts official audio",
        "Ploho Когда душе твоей больно official",
        "Когда душе твоей больно Ploho Topic",
    ],
    "running": [
        "MONKEY MAJIK Running In The Dark official audio",
        "MONKEY MAJIK Running In The Dark Topic",
    ],
    "banks": ["BANKS With You Around official audio", "BANKS With You Around Topic"],
    "higuchi": ["Ai Higuchi When We Were the Most Beautiful official audio", "ヒグチアイ ぼくらが一番美しかったとき"],
    "mili": ["Mili Grown-up's Paradise official audio", "Mili Grown-up's Paradise Topic"],
    "starset": ["STARSET INFECTED official audio", "STARSET INFECTED Topic"],
}

for key, queries in QUERIES.items():
    print("#####", key)
    for q in queries:
        r = S.get("https://www.youtube.com/results?search_query=" + quote_plus(q), timeout=40)
        data = initial(r.text)
        print("  Q", q)
        if not data:
            print("   no data")
            continue
        items = []
        walk(data, "videoRenderer", items)
        for it in items[:4]:
            vid = it.get("videoId")
            t = text_of(it.get("title"))
            owner = "".join(x for x in re.findall(r'"text":\s*"([^"]+)"', json.dumps(it.get("ownerText") or {})))
            length = text_of(it.get("lengthText"))
            badges = []
            walk(it, "metadataBadgeRenderer", badges)
            label = [text_of(b.get("label")) for b in badges]
            print("   ", vid, "|", t, "|", owner, "|", length, "|", label)
        time.sleep(0.5)
