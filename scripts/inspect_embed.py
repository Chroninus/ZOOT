import re
import sys

import requests

sys.stdout.reconfigure(encoding="utf-8")

S = requests.Session()
S.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "http://127.0.0.1:8787/",
})
S.cookies.set("CONSENT", "YES+cb", domain=".youtube.com")
S.cookies.set("SOCS", "CAI", domain=".youtube.com")
t = S.get("https://www.youtube.com/embed/VpVXFUzXQZY?autoplay=1&rel=0", timeout=40).text
for key in ["ytInitialPlayerResponse", "playabilityStatus", "videoDetails", "UNPLAYABLE", "LOGIN_REQUIRED"]:
    print(key, t.find(key))
i = t.find("playabilityStatus")
print(repr(t[max(0, i - 300): i + 400]))
print("scripts", re.findall(r"<script[^>]*src=\"([^\"]+)\"", t)[:8])
