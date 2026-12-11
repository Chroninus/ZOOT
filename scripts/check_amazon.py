import re
import sys

import requests

sys.stdout.reconfigure(encoding="utf-8")

S = requests.Session()
S.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
})

for q in ["BANKS With You Around", "Mili Grown-up's Paradise", "STARSET INFECTED"]:
    url = "https://music.amazon.com/search/" + requests.utils.quote(q)
    try:
        r = S.get(url, timeout=40)
    except Exception as exc:
        print("ERR", q, exc)
        continue
    t = r.text
    print("###", q, r.status_code, len(t), "preview", t.lower().count("preview"), "trackAsin", t.count("trackAsin"))
    print("  title", re.findall(r"<title>(.*?)</title>", t, re.S)[:1])
    for m in list(re.finditer(r"previewUrl|previewAudio|preview", t, re.I))[:3]:
        print("  ctx", t[max(0, m.start() - 120): m.start() + 220].replace("\n", " ")[:340])
