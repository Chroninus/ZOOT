import sys

import requests

sys.stdout.reconfigure(encoding="utf-8")

S = requests.Session()
S.headers.update(
    {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
        "Referer": "https://music.163.com/",
    }
)

for song in (1990154664, 3452398984):
    for url in (
        f"https://music.163.com/api/song/detail/?id={song}&ids=%5B{song}%5D",
        f"https://music.163.com/api/song/detail?id={song}&ids=%5B{song}%5D",
    ):
        try:
            r = S.get(url, timeout=30)
            print(song, r.status_code, len(r.text), r.text[:160].replace("\n", " "))
            if r.status_code == 200:
                try:
                    d = r.json()
                    songs = d.get("songs") or []
                    if songs:
                        print("   pic", songs[0].get("album", {}).get("picUrl"))
                        break
                except Exception:
                    pass
        except Exception as exc:
            print(song, "ERR", exc)

for vid in ("L2rlJu6t788", "VpVXFUzXQZY", "N1-DC0Pwcqw"):
    for kind in ("maxresdefault", "sddefault", "hqdefault"):
        r = S.get(f"https://i.ytimg.com/vi/{vid}/{kind}.jpg", timeout=30)
        print(vid, kind, r.status_code, len(r.content))
        if r.status_code == 200:
            break
