"""Build NetEase-backed album data for the streaming exclusives.

Reads data/deezer_exclusives.json, resolves every track against NetEase
(interface.music.163.com), downloads the release cover art into
cache/exclusives/, and writes data/exclusives_album.json.

Source artist page: https://music.163.com/#/artist/album?id=32540734
"""
import json
import re
import sys
import urllib.parse
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import media_lib as ml  # noqa: E402

NEA = "https://interface.music.163.com"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": UA, "Referer": "https://music.163.com/"})

CACHE = ROOT / "cache" / "exclusives"
CACHE.mkdir(parents=True, exist_ok=True)

ARTIST_ID = 32540734
CJK = re.compile(r"[\u3040-\u30ff\u3400-\u9fff]")

# Official full-length uploads (label / artist channels).  The player only
# asks the local server for the audio track, so no video is ever shown.
STREAMS = {
    3452398984: {"provider": "youtube", "id": "VpVXFUzXQZY"},
    3373534451: {"provider": "youtube", "id": "fL2otRCPCLQ"},
    2753957634: {"provider": "youtube", "id": "jFG959VoT5g"},
    2148397627: {"provider": "youtube", "id": "N1-DC0Pwcqw"},
    1990154664: {"provider": "youtube", "id": "OEePhdVLEh8"},
    1888874634: {"provider": "youtube", "id": "L2rlJu6t788"},
    1840309229: {"provider": "youtube", "id": "pggN6f4h4So"},
}


def stream_for(song_id: int):
    spec = STREAMS.get(song_id)
    if not spec:
        return None
    if spec["provider"] == "youtube":
        return {
            "provider": "YouTube",
            "id": spec["id"],
            "url": f"https://www.youtube.com/watch?v={spec['id']}",
            "embed": (
                f"https://www.youtube.com/embed/{spec['id']}"
                "?autoplay=1&rel=0&modestbranding=1&playsinline=1"
            ),
        }
    track_url = urllib.parse.quote(f"https://api.soundcloud.com/tracks/{spec['id']}", safe="")
    return {
        "provider": "SoundCloud",
        "id": spec["id"],
        "url": f"https://api.soundcloud.com/tracks/{spec['id']}",
        "embed": (
            "https://w.soundcloud.com/player/?url=" + track_url +
            "&color=%2300e5ff&auto_play=true&hide_related=true&show_comments=false" +
            "&show_user=false&show_reposts=false&visual=false"
        ),
    }



def clean_album_name(name: str) -> str:
    """Drop the Chinese qualifier NetEase appends to single titles."""
    out = re.sub(r"\s*[（(\[【][^）)\]】]*[\u3040-\u30ff\u3400-\u9fff][^）)\]】]*[）)\]】]\s*", "", name)
    return out.strip() or name


def display_title(name: str) -> str:
    """Keep the real title, strip a CJK-only qualifier for the UI."""
    stripped = clean_album_name(name)
    return ml.display_song_name(stripped)


def fetch_songs(ids):
    payload = urllib.parse.quote(json.dumps([{"id": i} for i in ids], separators=(",", ":")))
    r = SESSION.get(f"{NEA}/api/v3/song/detail?c={payload}", timeout=40)
    r.raise_for_status()
    return (r.json().get("songs") or [])


def fetch_json(url):
    r = SESSION.get(url, timeout=40)
    r.raise_for_status()
    return r.json()


def fetch_cover(url: str, dest: Path) -> bool:
    if dest.exists() and dest.stat().st_size > 1024:
        return True
    r = SESSION.get(url + "?param=640y640", timeout=60)
    r.raise_for_status()
    if len(r.content) < 1024:
        return False
    dest.write_bytes(r.content)
    return True


def main():
    track_doc = json.loads((ROOT / "data" / "deezer_exclusives.json").read_text(encoding="utf-8"))
    tracks = track_doc.get("tracks") or []
    ids = [t.get("neaSongId") for t in tracks if t.get("neaSongId")]
    songs = {s["id"]: s for s in fetch_songs(ids)}

    artist = (fetch_json(f"{NEA}/api/artist/{ARTIST_ID}") or {}).get("artist") or {}
    if artist.get("picUrl"):
        fetch_cover(artist["picUrl"], CACHE / "artist.jpg")

    albums = {}
    out_tracks = []
    for t in tracks:
        song = songs.get(t.get("neaSongId"))
        if not song:
            print(f"  ! no NetEase match for {t.get('name')}")
            continue
        al = song.get("al") or {}
        album_id = al.get("id")
        cover = CACHE / f"{album_id}.jpg"
        ok = fetch_cover(al.get("picUrl") or "", cover) if al.get("picUrl") else False

        raw_artists = [a.get("name") for a in (song.get("ar") or [])]
        display_artists = ml.display_artists(raw_artists)
        raw_name = song.get("name") or t.get("name") or ""

        album = albums.setdefault(str(album_id), {
            "cid": f"nea-{album_id}",
            "neaAlbumId": album_id,
            "rawName": al.get("name") or "",
            "name": clean_album_name(al.get("name") or ""),
            "displayName": display_title(al.get("name") or ""),
            "cover": f"/media/exclusives/{album_id}.jpg" if ok else "",
            "artists": raw_artists,
            "displayArtists": display_artists,
            "publishTime": song.get("publishTime"),
            "url": f"https://music.163.com/#/album?id={album_id}",
            "tracks": [],
        })
        if not album["cover"] and ok:
            album["cover"] = f"/media/exclusives/{album_id}.jpg"

        item = {
            "id": f"nea-{album_id}-{song['id']}",
            "neaSongId": song["id"],
            "cid": f"nea-{song['id']}",
            "name": raw_name,
            "displayName": display_title(raw_name),
            "albumCid": album["cid"],
            "neaAlbumId": album_id,
            "album": album["name"],
            "artists": raw_artists,
            "displayArtists": display_artists,
            "duration": song.get("dt") or t.get("duration"),
            "cover": album["cover"],
            "streamingOnly": True,
            "url": f"https://music.163.com/#/song?id={song['id']}",
            "stream": stream_for(song["id"]),
            "links": {
                "netease": f"https://music.163.com/#/song?id={song['id']}",
                "deezer": t.get("url") if str(t.get("url", "")).startswith("https://www.deezer.com") else None,
                "youtube": (
                    f"https://www.youtube.com/watch?v={STREAMS[song['id']]['id']}"
                    if STREAMS.get(song["id"], {}).get("provider") == "youtube"
                    else None
                ),
            },
        }
        album["tracks"].append(item)
        out_tracks.append(item)

        # Repair the mojibake the previous builder wrote into the Deezer doc.
        t["name"] = raw_name
        t["album"] = al.get("name") or t.get("album")
        t["artists"] = [", ".join(ml.display_artists(raw_artists))]
        t["duration"] = item["duration"]
        t["cover"] = album["cover"]
        t["neaAlbumId"] = album_id
        t["neaAlbumUrl"] = album["url"]

    doc = {
        "note": "NetEase metadata and cover art for tracks released on Monster Siren Records' streaming catalog but not on monster-siren.hypergryph.com.",
        "source": f"https://music.163.com/#/artist/album?id={ARTIST_ID}",
        "artist": {
            "id": ARTIST_ID,
            "name": ml.ARTIST_NAME,
            "neaName": artist.get("name"),
            "avatar": "/media/exclusives/artist.jpg" if (CACHE / "artist.jpg").exists() else "",
            "url": f"https://music.163.com/#/artist?id={ARTIST_ID}",
        },
        "albums": list(albums.values()),
        "tracks": out_tracks,
    }
    (ROOT / "data" / "exclusives_album.json").write_text(
        json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    (ROOT / "data" / "deezer_exclusives.json").write_text(
        json.dumps(track_doc, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(f"albums: {len(albums)}  tracks: {len(out_tracks)}  covers: {len(list(CACHE.glob('*.jpg')))}")
    for a in albums.values():
        print(f"  {a['neaAlbumId']:>9}  {a['name']}  ({len(a['tracks'])} track)")


if __name__ == "__main__":
    main()
