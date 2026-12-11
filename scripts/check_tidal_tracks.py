import json
import sys
import time

import requests

sys.stdout.reconfigure(encoding="utf-8")

QUERIES = [
    ("Когда душе твоей больно", "Ploho", 255),
    ("With You Around", "BANKS", 233),
    ("When We Were the Most Beautiful", "ヒグチアイ", 343),
    ("Grown-up's Paradise", "Mili", 241),
    ("Running In The Dark", "MONKEY MAJIK", 221),
    ("Proof of being alive", "倉木麻衣", 297),
    ("INFECTED", "STARSET", 188),
]
TOKEN = "CzET4vdadNUFQ5JU"
S = requests.Session()
S.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept": "application/json",
    "x-tidal-token": TOKEN,
})

for title, artist, want in QUERIES:
    r = S.get(
        "https://api.tidal.com/v1/search/tracks",
        params={"query": f"{artist} {title}", "limit": 8, "countryCode": "US"},
        timeout=30,
    )
    d = r.json()
    print("###", title, "|", artist, "| status", r.status_code, "total", d.get("totalNumberOfItems"))
    for row in (d.get("items") or [])[:5]:
        print(
            "  ",
            row.get("id"),
            "|",
            row.get("title"),
            "|",
            (row.get("artist") or {}).get("name"),
            "|",
            (row.get("album") or {}).get("title"),
            "|",
            row.get("duration"),
            "| stream",
            row.get("streamReady"),
            "| preview?",
            [k for k in row.keys() if "review" in k.lower() or "url" in k.lower()],
        )
    if (d.get("items") or []):
        print("  keys", sorted((d["items"][0] or {}).keys()))
    time.sleep(0.3)
