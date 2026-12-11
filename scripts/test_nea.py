import json, sys, urllib.request, urllib.parse
sys.stdout.reconfigure(encoding="utf-8")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36", "Referer": "https://music.163.com/", "Accept": "application/json, text/plain, */*"}

def get(u, headers=None):
    h=dict(UA); h.update(headers or {})
    req=urllib.request.Request(u, headers=h)
    return urllib.request.urlopen(req, timeout=30)

for u in ["https://music.163.com/api/album/407449780",
          "https://music.163.com/api/song/detail?ids=%5B33894312%5D",
          "https://music.163.com/api/song/lyric?id=33894312&lv=1&kv=1&tv=-1",
          "https://music.163.com/api/artist/albums/32540734?limit=100&offset=100"]:
    try:
        r=get(u)
        data=r.read()
        print("URL",u,"STATUS",r.status,"LEN",len(data))
        print(data[:1000].decode("utf-8","replace"))
    except Exception as e:
        print("URL",u,"ERR",repr(e))
    print("---")

# test outer url redirect
u="https://music.163.com/song/media/outer/url?id=33894312.mp3"
try:
    req=urllib.request.Request(u, headers=UA, method="HEAD")
    r=urllib.request.urlopen(req, timeout=30)
    print("OUTER", r.status, r.geturl(), dict(r.headers))
except Exception as e:
    print("OUTER ERR", repr(e))
