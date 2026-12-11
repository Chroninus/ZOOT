"""Build the streaming-exclusive track list.

Monster Siren Records publishes a handful of image songs on NetEase and the
major streaming services that never appear on monster-siren.hypergryph.com.
This script picks the best playable source for each track in the current
region:

* Deezer - direct 30-second preview MP3 (no login, no iframe)
* YouTube - full-length label upload, played through the embedded player
* NetEase - external link only when neither of the above is licensed here

Run from the repository root:

    python scripts/fetch_deezer_exclusives.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import requests

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CACHE = ROOT / "cache" / "deezer"
CACHE.mkdir(parents=True, exist_ok=True)

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
S = requests.Session()
S.headers.update({"User-Agent": UA})

# Verified Deezer track ids (search checked 2026-11).
DEEZER_IDS = {
    "Когда душе твоей больно": 4366001471,
    "With You Around": 3963665861,
    "When We Were the Most Beautiful": 3594522782,
    "Grown-up's Paradise": 2761085781,
    "INFECTED": 1474495032,
}

# Full-length label uploads that embed and play in this region.
YOUTUBE_IDS = {
    "Когда душе твоей больно": "VpVXFUzXQZY",
    "Grown-up's Paradise": "N1-DC0Pwcqw",
    "Proof of being alive": "L2rlJu6t788",
}

# Metadata for the seven releases that exist on the streaming services but not
# on monster-siren.hypergryph.com. Titles, durations and NetEase ids were
# verified against the label's NetEase artist page (32540734).
BASE = [
    {
        "name": "Когда душе твоей больно",
        "album": "Когда душе твоей больно",
        "artists": ["Monster Siren Records, Ploho"],
        "duration": 254793,
        "neaSongId": 3452398984,
    },
    {
        "name": "With You Around",
        "album": "With You Around (Arknights Image Song)",
        "artists": ["Monster Siren Records, BANKS"],
        "duration": 233218,
        "neaSongId": 3373534451,
    },
    {
        "name": "When We Were the Most Beautiful",
        "album": "When We Were the Most Beautiful",
        "artists": ["Monster Siren Records, Ai Higuchi"],
        "duration": 342562,
        "neaSongId": 2753957634,
    },
    {
        "name": "Grown-up's Paradise",
        "album": "Grown-up's Paradise",
        "artists": ["Monster Siren Records, Mili"],
        "duration": 241680,
        "neaSongId": 2148397627,
    },
    {
        "name": "Running In The Dark",
        "album": "Running In The Dark (Arknights Image Song)",
        "artists": ["Monster Siren Records, MONKEY MAJIK"],
        "duration": 221386,
        "neaSongId": 1990154664,
    },
    {
        "name": "Proof of being alive",
        "album": "Proof of being alive",
        "artists": ["Monster Siren Records, Mai Kuraki"],
        "duration": 297900,
        "neaSongId": 1888874634,
    },
    {
        "name": "INFECTED",
        "album": "INFECTED",
        "artists": ["Monster Siren Records, STARSET"],
        "duration": 188245,
        "neaSongId": 1840309229,
    },
]

DEEZER_ARTIST = "https://www.deezer.com/artist/263009291"


def deezer_track(track_id: int) -> dict:
    r = S.get(f"https://api.deezer.com/track/{track_id}", timeout=40)
    r.raise_for_status()
    data = r.json()
    if data.get("error"):
        raise RuntimeError(f"Deezer track {track_id}: {data['error']}")
    return data


def download(url: str, path: Path) -> None:
    with S.get(url, timeout=90, stream=True) as r:
        r.raise_for_status()
        tmp = path.with_suffix(path.suffix + ".part")
        with tmp.open("wb") as fh:
            for chunk in r.iter_content(65536):
                if chunk:
                    fh.write(chunk)
        tmp.replace(path)


def netease_cover(song_id: int) -> str | None:
    url = f"https://music.163.com/api/song/detail/?id={song_id}&ids=%5B{song_id}%5D"
    headers = {"Referer": "https://music.163.com/"}
    try:
        r = S.get(url, headers=headers, timeout=40)
        data = r.json()
    except Exception as exc:  # noqa: BLE001 - best-effort artwork only
        print("  NetEase cover failed:", exc)
        return None
    for song in data.get("songs") or []:
        pic = (song.get("album") or {}).get("picUrl")
        if pic:
            return pic
    return None


def main() -> int:
    tracks: list[dict] = []

    for entry in BASE:
        name = entry["name"]
        song_id = entry["neaSongId"]
        nea_url = f"https://music.163.com/#/song?id={song_id}"
        record = {
            "id": f"nea-{song_id}",
            "name": name,
            "album": entry["album"],
            "artists": entry["artists"],
            "duration": entry["duration"],
            "neaUrl": nea_url,
            "neaSongId": song_id,
            "streamingOnly": True,
            "cover": None,
            "preview": None,
            "source": "NetEase",
            "url": nea_url,
            "youtube": None,
        }

        deezer_id = DEEZER_IDS.get(name)
        if deezer_id:
            print("Deezer:", name, deezer_id)
            detail = deezer_track(deezer_id)
            record["id"] = str(deezer_id)
            record["source"] = "Deezer"
            record["url"] = detail.get("link") or f"https://www.deezer.com/track/{deezer_id}"
            record["album"] = (detail.get("album") or {}).get("title") or record["album"]
            record["duration"] = (detail.get("duration") or 0) * 1000 or record["duration"]
            cover_url = (detail.get("album") or {}).get("cover_xl") or (
                detail.get("album") or {}
            ).get("cover_big")
            if cover_url:
                cover_path = CACHE / f"{deezer_id}.jpg"
                download(cover_url, cover_path)
                record["cover"] = f"/media/deezer/{cover_path.name}"
            preview_url = detail.get("preview")
            if preview_url:
                preview_path = CACHE / f"{deezer_id}.preview"
                download(preview_url, preview_path)
                record["preview"] = f"/media/deezer/{preview_path.name}"

        video_id = YOUTUBE_IDS.get(name)
        if video_id:
            print("YouTube:", name, video_id)
            record["youtube"] = {
                "id": video_id,
                "url": f"https://www.youtube.com/watch?v={video_id}",
                "embed": f"https://www.youtube.com/embed/{video_id}?autoplay=1&rel=0",
            }
            thumb = CACHE / f"yt-{video_id}.jpg"
            if not record["cover"]:
                for kind in ("maxresdefault", "sddefault", "hqdefault"):
                    try:
                        download(
                            f"https://i.ytimg.com/vi/{video_id}/{kind}.jpg", thumb
                        )
                        record["cover"] = f"/media/deezer/{thumb.name}"
                        break
                    except Exception:  # noqa: BLE001 - try the next size
                        continue
            if record["source"] == "NetEase":
                record["source"] = "YouTube"
                record["id"] = f"yt-{video_id}"
                record["url"] = record["youtube"]["url"]

        if not record["cover"] and record.get("neaSongId"):
            pic = netease_cover(int(record["neaSongId"]))
            if pic:
                cover_path = CACHE / f"nea-{record['neaSongId']}.jpg"
                try:
                    download(pic, cover_path)
                    record["cover"] = f"/media/deezer/{cover_path.name}"
                except Exception as exc:  # noqa: BLE001 - artwork is optional
                    print("  cover download failed:", exc)

        if not record["preview"] and not record["youtube"]:
            record["source"] = "NetEase"
            record["url"] = nea_url

        tracks.append(record)

    payload = {
        "note": (
            "Released on Monster Siren Records' streaming catalog but not published on "
            "monster-siren.hypergryph.com. Deezer supplies 30-second previews; YouTube "
            "plays the full track where the label's upload is available in this region. "
            "No local FLAC download is provided."
        ),
        "deezerArtist": DEEZER_ARTIST,
        "tracks": tracks,
    }
    out = DATA / "deezer_exclusives.json"
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    for track in tracks:
        print(
            f"{track['source']:8} | {track['name']} | cover={bool(track['cover'])} "
            f"preview={bool(track['preview'])} youtube={bool(track['youtube'])}"
        )
    print("wrote", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
