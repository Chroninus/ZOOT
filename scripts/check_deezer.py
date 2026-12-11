import json
import sys
import time
from urllib.parse import quote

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
S.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})

for title, artist in TRACKS:
    q = f"{artist} {title}"
    try:
        r = S.get(
            "https://api.deezer.com/search",
            params={"q": q, "limit": 8},
            timeout=40,
        )
        d = r.json()
    except Exception as exc:
        print("ERR", title, exc)
        continue
    print("###", title, "|", artist, "| status", r.status_code, "count", len(d.get("data", [])))
    for row in (d.get("data") or [])[:5]:
        dur = row.get("duration")
        prev = row.get("preview")
        print(
            "  ",
            row.get("id"),
            "|",
            row.get("title"),
            "|",
            row.get("artist", {}).get("name"),
            "|",
            row.get("album", {}).get("title"),
            "|",
            f"{dur // 60}:{dur % 60:02d}" if dur else "?",
            "| preview" if prev else "| no preview",
            "|",
            (prev or "")[:70],
        )
    time.sleep(0.4)
