import json, sys, urllib.request, urllib.parse, os

sys.stdout.reconfigure(encoding="utf-8")

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Referer": "https://music.163.com/",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}


def fetch(url, headers=None, timeout=30):
    h = dict(UA)
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read()


def try_json(name, url):
    try:
        status, data = fetch(url)
        print(name, status, len(data))
        try:
            obj = json.loads(data.decode("utf-8"))
            os.makedirs("data", exist_ok=True)
            with open(f"data/{name}.json", "w", encoding="utf-8") as f:
                json.dump(obj, f, ensure_ascii=False, indent=2)
            print(json.dumps(obj, ensure_ascii=False)[:800])
            print("saved data/%s.json" % name)
        except Exception as e:
            print("parse error", e, data[:300])
    except Exception as e:
        print(name, "ERR", repr(e))


try_json("songs", "https://monster-siren.hypergryph.com/api/songs")
try_json("news", "https://monster-siren.hypergryph.com/api/news")
try_json("recommends", "https://monster-siren.hypergryph.com/api/recommends")
try_json("nea_albums_0", "https://music.163.com/api/artist/albums/32540734?limit=100&offset=0")
