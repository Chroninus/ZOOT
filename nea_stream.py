"""NetEase singles served through the normal album and player flow.

The seven image songs that only exist on the label's streaming catalogue keep
their NetEase metadata and artwork, but they are presented as ordinary albums in
the Music tab.  Playback is audio-only: the official upload is fetched with
yt-dlp and cached as a plain audio file, so the web player never embeds a video.

Nothing in this module offers a FLAC download.  The cache exists only to keep
the player seekable and to avoid re-extracting the source on every request.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import threading
import time
from pathlib import Path
from urllib.parse import quote

import media_lib as ml

ROOT = Path(__file__).resolve().parent
DOC_PATH = ROOT / "data" / "exclusives_album.json"
CACHE = ROOT / "cache" / "nea"
CACHE.mkdir(parents=True, exist_ok=True)
LYRIC_CACHE = CACHE / "lyrics"
LYRIC_API = "https://music.163.com/api/song/lyric"
LYRIC_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
    "Referer": "https://music.163.com/",
}

_AUDIO_EXTS = (".m4a", ".mp4", ".webm", ".opus", ".mp3", ".ogg", ".aac")
_MIME = {
    ".m4a": "audio/mp4",
    ".mp4": "audio/mp4",
    ".webm": "audio/webm",
    ".opus": "audio/ogg",
    ".ogg": "audio/ogg",
    ".mp3": "audio/mpeg",
    ".aac": "audio/aac",
}

_doc = None
_doc_mtime = 0.0
_doc_lock = threading.Lock()
_download_locks: dict[str, threading.Lock] = {}
_download_locks_lock = threading.Lock()
_lyric_lock = threading.Lock()

_LRC_RE = re.compile(r"\[(\d+):(\d+(?:\.\d+)?)\](.*)")


def _load_doc() -> dict:
    global _doc, _doc_mtime
    try:
        mtime = DOC_PATH.stat().st_mtime
    except OSError:
        return _doc or {}
    with _doc_lock:
        if _doc is None or mtime != _doc_mtime:
            try:
                _doc = json.loads(DOC_PATH.read_text(encoding="utf-8"))
            except Exception:
                _doc = {}
            _doc_mtime = mtime
        return _doc


def albums() -> list[dict]:
    return list((_load_doc() or {}).get("albums") or [])


def album(cid: str) -> dict | None:
    cid = str(cid)
    for item in albums():
        if str(item.get("cid")) == cid:
            return item
    return None


def track(cid: str) -> dict | None:
    cid = str(cid)
    for item in (_load_doc() or {}).get("tracks") or []:
        if str(item.get("cid")) == cid:
            return item
    for item in albums():
        for song in item.get("tracks") or []:
            if str(song.get("cid")) == cid:
                return song
    return None


def album_for_track(item: dict | None) -> dict | None:
    if not item:
        return None
    return album(item.get("albumCid") or "")


def display_artists(item: dict) -> list[str]:
    return list(item.get("displayArtists") or item.get("artists") or [])


def display_name(item: dict) -> str:
    """Show the saved custom prefix with the locked original in brackets."""
    raw = item.get("rawName") or item.get("name") or ""
    parts = ml.title_parts(raw)
    if parts["original"] and ml.custom_title_map().get(parts["original"]):
        return parts["display"]
    return item.get("displayName") or item.get("name") or ""


def _artists_line(item: dict) -> list[str]:
    names = display_artists(item)
    return [", ".join(names)] if names else []


def album_payload(item: dict) -> dict:
    """Shape used by ``/api/album/<cid>/data`` and ``/detail``."""
    return {
        "cid": item.get("cid") or "",
        "name": display_name(item) or item.get("rawName") or "",
        "intro": "",
        "belong": "arknights",
        "coverUrl": item.get("cover") or "",
        "coverDeUrl": item.get("cover") or "",
        "artistes": _artists_line(item),
        "songs": [
            {
                "cid": song.get("cid") or "",
                "name": display_name(song) or song.get("name") or "",
                "artistes": display_artists(song),
                "artists": _artists_line(song),
            }
            for song in item.get("tracks") or []
        ],
    }


def song_payload(item: dict) -> dict:
    """Shape used by ``/api/song/<cid>`` and the direct player route."""
    cid = item.get("cid") or ""
    return {
        "cid": cid,
        "albumCid": item.get("albumCid") or "",
        "mvUrl": None,
        # The NetEase release carries timed lyrics, so the normal player lyric
        # panel works for these tracks exactly as it does for the rest.
        "lyricUrl": f"/api/local/lyric/{quote(cid, safe='')}.lrc" if item.get("neaSongId") else None,
        "sourceUrl": media_url(cid),
        "name": display_name(item),
        "artists": _artists_line(item),
        "duration": item.get("duration") or 0,
    }


def lyrics(cid: str) -> dict:
    """Cached NetEase lyric document for one streaming single."""
    item = track(cid)
    if not item:
        return {}
    song_id = item.get("neaSongId")
    if not song_id:
        return {}
    fp = LYRIC_CACHE / f"{_safe_key(cid)}.json"
    if fp.exists():
        try:
            return json.loads(fp.read_text(encoding="utf-8"))
        except Exception:
            pass
    with _lyric_lock:
        if fp.exists():
            try:
                return json.loads(fp.read_text(encoding="utf-8"))
            except Exception:
                pass
        try:
            import requests

            r = requests.get(
                LYRIC_API,
                params={"id": song_id, "lv": 1, "kv": 1, "tv": -1},
                headers=LYRIC_HEADERS,
                timeout=30,
            )
            doc = r.json() if r.status_code == 200 else {}
        except Exception:
            return {}
        if not isinstance(doc, dict):
            return {}
        LYRIC_CACHE.mkdir(parents=True, exist_ok=True)
        try:
            fp.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
        return doc


def _parse_lrc(text: str) -> list[tuple[float, str]]:
    out = []
    for line in (text or "").splitlines():
        m = _LRC_RE.match(line)
        if m:
            out.append((int(m.group(1)) * 60 + float(m.group(2)), m.group(3).strip()))
    return out


def lyric_text(cid: str) -> str:
    """Timed lyrics: romaji for Japanese, Chinese translations only for Chinese."""
    doc = lyrics(cid)
    original = _parse_lrc((doc.get("lrc") or {}).get("lyric") or "")
    if not original:
        return ""
    translated = dict(_parse_lrc((doc.get("tlyric") or {}).get("lyric") or ""))
    return ml.merge_lyric_lines(original, translated)


def media_url(cid: str) -> str:
    return f"/media/nea/{quote(str(cid), safe='')}.mp3"


def media_type(path: Path) -> str:
    return _MIME.get(path.suffix.lower(), "audio/mp4")


def _safe_key(cid: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "_", str(cid)) or "track"


def _download_lock(key: str) -> threading.Lock:
    with _download_locks_lock:
        return _download_locks.setdefault(key, threading.Lock())


def cached_audio(cid: str) -> Path | None:
    key = _safe_key(cid)
    for ext in _AUDIO_EXTS:
        path = CACHE / f"{key}{ext}"
        if path.exists() and path.stat().st_size > 64 * 1024:
            return path
    return None


def ensure_audio(item: dict) -> Path:
    """Download the official audio once and return the local file."""
    cid = str(item.get("cid") or "")
    existing = cached_audio(cid)
    if existing:
        return existing

    key = _safe_key(cid)
    lock = _download_lock(key)
    with lock:
        existing = cached_audio(cid)
        if existing:
            return existing

        source = item.get("stream") or {}
        url = source.get("url") or ""
        if not url and source.get("id"):
            url = f"https://www.youtube.com/watch?v={source['id']}"
        if not url:
            raise RuntimeError("no official audio source is mapped for this track")

        tmp = CACHE / "_tmp" / key
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True, exist_ok=True)
        try:
            import yt_dlp

            options = {
                "quiet": True,
                "no_warnings": True,
                "noprogress": True,
                "noplaylist": True,
                "format": "bestaudio[ext=m4a]/bestaudio[ext=mp4]/bestaudio",
                "outtmpl": str(tmp / "%(id)s.%(ext)s"),
                "retries": 3,
                "socket_timeout": 40,
                "cachedir": str(ROOT / "cache" / "yt-dlp"),
            }
            with yt_dlp.YoutubeDL(options) as ydl:
                ydl.download([url])

            files = [
                path
                for path in tmp.iterdir()
                if path.is_file() and not path.name.endswith(".part")
            ]
            if not files:
                raise RuntimeError("the official upload did not return an audio file")
            source_file = max(files, key=lambda path: path.stat().st_size)
            if source_file.stat().st_size <= 64 * 1024:
                raise RuntimeError("the official upload returned an empty audio file")

            suffix = source_file.suffix.lower()
            if suffix not in _AUDIO_EXTS:
                suffix = ".m4a"
            dest = CACHE / f"{key}{suffix}"
            os.replace(source_file, dest)
            return dest
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


_remote_lock = threading.Lock()
_remote_cache: dict[str, tuple[float, str, dict, str]] = {}
_REMOTE_TTL = 3 * 60 * 60


def remote_stream(item: dict) -> tuple[str, dict, str]:
    """Resolve a direct audio URL as a fallback when caching is not possible."""
    cid = str(item.get("cid") or "")
    now = time.time()
    with _remote_lock:
        cached = _remote_cache.get(cid)
        if cached and cached[0] > now:
            return cached[1], cached[2], cached[3]

    source = item.get("stream") or {}
    url = source.get("url") or ""
    if not url and source.get("id"):
        url = f"https://www.youtube.com/watch?v={source['id']}"
    if not url:
        raise RuntimeError("no official audio source is mapped for this track")

    import yt_dlp

    options = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "skip_download": True,
        "format": "bestaudio[ext=m4a]/bestaudio[ext=mp4]/bestaudio",
        "cachedir": str(ROOT / "cache" / "yt-dlp"),
    }
    with yt_dlp.YoutubeDL(options) as ydl:
        info = ydl.extract_info(url, download=False)
    direct = info.get("url") or ""
    if not direct:
        raise RuntimeError("the official upload did not return a stream")
    headers = dict(info.get("http_headers") or {})
    audio_type = _MIME.get("." + str(info.get("ext") or "").lower(), "audio/mp4")
    with _remote_lock:
        _remote_cache[cid] = (now + _REMOTE_TTL, direct, headers, audio_type)
    return direct, headers, audio_type
