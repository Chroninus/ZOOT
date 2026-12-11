import json
import sys
import time

import requests

sys.stdout.reconfigure(encoding="utf-8")

S = requests.Session()
S.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})

IDS = [4366001471, 3963665861, 3594522782, 3595679962, 2761085781, 1474495032]
for tid in IDS:
    r = S.get(f"https://api.deezer.com/track/{tid}", timeout=40)
    d = r.json()
    print("###", tid, r.status_code)
    print("  ", d.get("title"), "|", (d.get("artist") or {}).get("name"), "|", (d.get("album") or {}).get("title"))
    print("   dur", d.get("duration"), "preview", (d.get("preview") or "")[:100])
    print("   cover", ((d.get("album") or {}).get("cover_xl") or "")[:100])
    p = d.get("preview")
    if p:
        pr = S.get(p, timeout=30, stream=True)
        print("   preview http", pr.status_code, pr.headers.get("content-type"), pr.headers.get("content-length"))
        pr.close()
    time.sleep(0.3)

for q in [
    "MONKEY MAJIK Arknights",
    "MONKEY MAJIK アークナイツ",
    "Running In The Dark アークナイツ",
    "Running In The Dark Arknights",
    "MONKEY MAJIK Running",
]:
    r = S.get("https://api.deezer.com/search", params={"q": q, "limit": 10}, timeout=40)
    d = r.json()
    print("### Q", q, "count", len(d.get("data") or []))
    for row in (d.get("data") or [])[:6]:
        print("  ", row.get("id"), "|", row.get("title"), "|", (row.get("artist") or {}).get("name"), "|", (row.get("album") or {}).get("title"))
    time.sleep(0.3)
