import json
import sys
import time

import requests

sys.stdout.reconfigure(encoding="utf-8")

S = requests.Session()
S.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})

ARTISTS = ["Ai Higuchi", "ヒグチアイ", "MONKEY MAJIK", "Mai Kuraki", "倉木麻衣", "Ploho", "BANKS", "Mili", "STARSET"]
for q in ARTISTS:
    r = S.get("https://api.deezer.com/search/artist", params={"q": q, "limit": 5}, timeout=30)
    print("###", q)
    for a in (r.json().get("data") or [])[:4]:
        print("  ", a.get("id"), a.get("name"), "| albums", a.get("nb_album"), "| fans", a.get("nb_fan"))
    time.sleep(0.2)
