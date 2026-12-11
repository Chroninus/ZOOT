"""Resolve the seven Spotify-only Monster Siren tracks and cache their previews.

These releases are on NetEase/Spotify but were never published on the official
Monster Siren site, so they have no local FLAC.  The player lists them with a
short Spotify preview and an external link instead.
"""
import json
import re
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import media_lib as ml  # noqa: E402

DATA = ROOT / "data"
CACHE = ROOT / "cache" / "spotify"
CACHE.mkdir(parents=True, exist_ok=True)

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})

# Newest first.  Titles and artists follow the original NetEase release.
TRACKS = [
    {
        "spotify_id": "4oJiJpPtZrBhnrpl6KBuIx",
        "nea_album_id": 405374207,
        "nea_song_id": 3452398984,
        "name": "Когда душе твоей больно",
        "album": "Когда душе твоей больно",
        "artists": ["Ploho"],
    },
    {
        "spotify_id": "3KCCWIuxFn3ghegQfX2YaL",
        "nea_album_id": 372489965,
        "nea_song_id": 3373534451,
        "name": "With You Around",
        "album": "With You Around (Arknights Image Song)",
        "artists": ["BANKS"],
    },
    {
        "spotify_id": "1QJRRYWWN0xGnkNuVOrZzT",
        "nea_album_id": 287883202,
        "nea_song_id": 2753957634,
        "name": "When We Were the Most Beautiful",
        "album": "When We Were the Most Beautiful",
        "artists": ["ヒグチアイ"],
    },
    {
        "spotify_id": "062D45fEj6xe1AmX6iAZti",
        "nea_album_id": 193147057,
        "nea_song_id": 2148397627,
        "name": "Grown-up's Paradise",
        "album": "Grown-up's Paradise",
        "artists": ["Mili"],
    },
    {
        "spotify_id": "3SxmyxvD1eZ5SuPyA2d3yN",
        "nea_album_id": 153340389,
        "nea_song_id": 1990154664,
        "name": "Running In The Dark",
        "album": "Running In The Dark (Arknights Image Song)",
        "artists": ["MONKEY MAJIK"],
    },
    {
        "spotify_id": "72JYYMPnsBFoJfXaUbEQsk",
        "nea_album_id": 135110867,
        "nea_song_id": 1888874634,
        "name": "Proof of being alive",
        "album": "Proof of being alive",
        "artists": ["倉木麻衣"],
    },
    {
        "spotify_id": "0gJPHCF06ON7FKzzNqB2hf",
        "nea_album_id": 126550370,
        "nea_song_id": 1840309229,
        "name": "INFECTED",
        "album": "INFECTED",
        "artists": ["STARSET"],
    },
]


def embed_meta(track_id):
    r = SESSION.get(f"https://open.spotify.com/embed/track/{track_id}", timeout=40)
    r.raise_for_status()
    text = r.text

    def find(pattern, default=None):
        m = re.search(pattern, text)
        return m.group(1) if m else default

    title = find(r'"title":"((?:[^"\\]|\\.){1,200})"')
    duration = find(r'"duration":(\d+)')
    preview = find(r'"audioPreview":\{"url":"([^"]+)"')
    cover = find(r'<link rel="preload" as="image" href="([^"]+)"')
    if not cover:
        cover = find(r'<img[^>]+src="(https://image-cdn[^"]+)"')
    if title:
        title = json.loads('"' + title + '"')
    return {
        "title": title,
        "duration": int(duration) if duration else None,
        "preview": preview,
        "cover": cover,
    }


def fetch(url, dest: Path):
    if dest.exists() and dest.stat().st_size > 512:
        return True
    try:
        r = SESSION.get(url, timeout=60)
        r.raise_for_status()
        dest.write_bytes(r.content)
        return True
    except Exception as exc:
        print("  download failed", url, exc)
        return False


def main():
    out = []
    for item in TRACKS:
        sid = item["spotify_id"]
        print(sid, item["name"])
        meta = embed_meta(sid)
        cover = CACHE / f"{sid}.jpg"
        preview = CACHE / f"{sid}.preview"
        has_cover = bool(meta["cover"]) and fetch(meta["cover"], cover)
        has_preview = bool(meta["preview"]) and fetch(meta["preview"], preview)
        artists = ml.display_artists(["塞壬唱片-MSR"] + item["artists"])
        name = item["name"]
        out.append(
            {
                "id": sid,
                "name": name,
                "displayName": ml.display_song_name(name),
                "album": item["album"],
                "artists": [", ".join(artists)],
                "duration": meta.get("duration"),
                "cover": f"/media/spotify/{sid}.jpg" if has_cover else None,
                "preview": f"/media/spotify/{sid}.preview" if has_preview else None,
                "url": f"https://open.spotify.com/track/{sid}",
                "embed": f"https://open.spotify.com/embed/track/{sid}",
                "neaUrl": f"https://music.163.com/#/song?id={item['nea_song_id']}",
                "neaAlbumId": item["nea_album_id"],
                "neaSongId": item["nea_song_id"],
                "spotifyOnly": True,
            }
        )
    doc = {
        "note": (
            "Released on Monster Siren Records' NetEase/Spotify catalog but not "
            "published on monster-siren.hypergryph.com. Playback uses Spotify; "
            "no local FLAC download is available."
        ),
        "tracks": out,
    }
    (DATA / "spotify_exclusives.json").write_text(
        json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("wrote", len(out), "tracks")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
