import re
import requests

s = requests.Session()
s.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
})
t = s.get("https://music.youtube.com/search?q=BANKS+With+You+Around", timeout=40).text
print("vars", re.findall(r"var ([A-Za-z0-9_]+)\s*=\s*\{", t)[:20])
print("window assigns", re.findall(r"window\[[\"']([A-Za-z0-9_]+)[\"']\]\s*=", t)[:20])
for key in ["ytInitialData", "ytInitialPlayerResponse", "responseContext", "initialData", "ytcfg"]:
    print(key, t.find(key))
i = t.find("responseContext")
print(repr(t[max(0, i - 200): i + 100]))
