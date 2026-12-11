import sys
import time

import requests

sys.stdout.reconfigure(encoding="utf-8")

S = requests.Session()
S.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})

ARTISTS = {
    "Ai Higuchi": 74613812,
    "Monkey Majik": 15010,
    "Ploho": 8120133,
}
for name, aid in ARTISTS.items():
    r = S.get(f"https://api.deezer.com/artist/{aid}/albums", params={"limit": 100}, timeout=40)
    d = r.json()
    print("###", name, aid, "albums", len(d.get("data") or []), "next", d.get("next"))
    for a in (d.get("data") or []):
        print("  ", a.get("id"), "|", a.get("title"), "|", a.get("release_date"))
    time.sleep(0.3)

QUERIES = [
    "ぼくらが一番美しかったとき",
    "When We Were the Most Beautiful",
    "Running In The Dark",
    "Running in the Dark MONKEY MAJIK",
    "Proof of being alive",
    "Proof of Being Alive Kuraki",
    "倉木麻衣",
    "Mai Kuraki",
    "Kuraki Mai",
]
for q in QUERIES:
    r = S.get("https://api.deezer.com/search", params={"q": q, "limit": 10}, timeout=40)
    d = r.json()
    print("### Q", q, "count", len(d.get("data") or []))
    for row in (d.get("data") or [])[:8]:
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
            "preview" if row.get("preview") else "no preview",
        )
    time.sleep(0.3)
