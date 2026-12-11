import hashlib
import json
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote, unquote

import requests
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

import media_lib as ml
import nea_stream as ns

ROOT = Path(__file__).parent
CACHE = ROOT / "cache"
for sub in ("api", "covers", "audio", "meta", "deezer", "exclusives"):
    (CACHE / sub).mkdir(parents=True, exist_ok=True)

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
API_BASE = "https://monster-siren.hypergryph.com"
NEA_BASE = "https://interface.music.163.com"

app = FastAPI(title="Monster Siren Local")
app.mount("/images", StaticFiles(directory=str(ROOT / "site/images")), name="images")
# The React bundle references its preload art as /static/<file>, while the
# archive stores those same files under images/.
app.mount("/static", StaticFiles(directory=str(ROOT / "site/images")), name="static")
app.mount("/styles", StaticFiles(directory=str(ROOT / "site/styles")), name="styles")
app.mount("/scripts", StaticFiles(directory=str(ROOT / "site/scripts")), name="scripts")

SESSION = requests.Session()
SESSION.headers.update({"User-Agent": UA, "Referer": API_BASE + "/"})


def cache_key(url: str) -> str:
    return hashlib.sha256(url.encode()).hexdigest()[:32]


def fetch_json(url, ttl=3600):
    key = cache_key(url)
    fp = CACHE / "api" / f"{key}.json"
    if fp.exists():
        try:
            obj = json.loads(fp.read_text(encoding="utf-8"))
            if ttl == 0 or time.time() - fp.stat().st_mtime < ttl:
                return obj
        except Exception:
            pass
    r = SESSION.get(url, timeout=40)
    r.raise_for_status()
    obj = r.json()
    fp.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    return obj


IMG_RE = re.compile(r"\.(?:jpe?g|png|webp|gif|bmp)(?:\?.*)?$", re.I)


def _image_type(fp: Path) -> str:
    ext = fp.suffix.lower()
    return {
        ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
        ".webp": "image/webp", ".gif": "image/gif", ".bmp": "image/bmp",
        ".svg": "image/svg+xml", ".ico": "image/x-icon",
    }.get(ext, "application/octet-stream")


def localize_url(u: str) -> str:
    """Send remote artwork through the local cache proxy (CDN blocks hotlinks)."""
    if not isinstance(u, str) or not u.startswith(("http://", "https://")):
        return u
    if u.startswith("/media/cover"):
        return u
    if IMG_RE.search(u) or "/siren/pic/" in u:
        return "/media/cover?u=" + quote(u, safe="")
    return u


def localize_obj(o):
    if isinstance(o, dict):
        return {k: localize_obj(v) for k, v in o.items()}
    if isinstance(o, list):
        return [localize_obj(v) for v in o]
    if isinstance(o, str):
        return localize_url(o)
    return o


ARTIST_KEYS = {"artistes", "artists", "album_artists"}


def normalize_artists_obj(o):
    """Replace legacy labels and romanise artist names in metadata fields."""
    if isinstance(o, dict):
        out = {}
        for k, v in o.items():
            if k in ARTIST_KEYS and v:
                out[k] = ml.display_artists(v)
            else:
                out[k] = normalize_artists_obj(v)
        return out
    if isinstance(o, list):
        return [normalize_artists_obj(v) for v in o]
    return o


def localize_song_names(o):
    """Add the English translation to every song object, display only."""
    if isinstance(o, dict):
        item = dict(o)
        if (
            item.get("cid")
            and item.get("albumCid")
            and isinstance(item.get("name"), str)
        ):
            item["name"] = ml.display_song_name(item["name"])
        return {k: localize_song_names(v) for k, v in item.items()}
    if isinstance(o, list):
        return [localize_song_names(v) for v in o]
    return o


def song_title_info(cid: str) -> dict:
    """Raw title plus the editable/localised parts for one track."""
    nea = ns.track(cid)
    if nea:
        raw = nea.get("rawName") or nea.get("name") or ""
    else:
        song = ml.get_song(cid)
        raw = (song or {}).get("name") or ""
    parts = ml.title_parts(raw)
    if not parts["original"] and nea:
        parts = ml.title_parts(nea.get("name") or "")
    return parts


def display_album(album: dict) -> dict:
    """Copy an album and expose every album contributor for display.

    Keeps the merged value in a single string so the site's ``artistes.join``
    renders ``Monster Siren Records, Nina Storey`` exactly.  Each track keeps
    its own performer credits instead of the album roster.
    """
    if not isinstance(album, dict):
        return album
    names = ml.album_display_artists(album)
    if not names:
        return album
    out = dict(album)
    out["artistes"] = [", ".join(names)]
    tracks = album.get("songs")
    if tracks:
        out["songs"] = []
        for song in tracks:
            if not isinstance(song, dict):
                out["songs"].append(song)
                continue
            track = dict(song)
            track["name"] = ml.display_song_name(song.get("name"))
            track_artists = ml.song_display_artists(song)
            if track_artists:
                track["artists"] = [", ".join(track_artists)]
            out["songs"].append(track)
    return out


def album_detail_artists(data: dict, cid: str) -> None:
    """Fill an upstream album payload with album and per-track artist lines."""
    album = ml.get_album(cid)
    if not album:
        return
    names = ml.album_display_artists(album)
    if names:
        data["artistes"] = [", ".join(names)]
    by_cid = {
        str(song.get("cid")): song
        for song in album.get("songs") or []
        if isinstance(song, dict) and song.get("cid")
    }
    for song in data.get("songs") or []:
        if not isinstance(song, dict):
            continue
        song["name"] = ml.display_song_name(song.get("name"))
        track = by_cid.get(str(song.get("cid")))
        if not track:
            continue
        track_artists = ml.song_display_artists(track)
        if track_artists:
            song["artists"] = [", ".join(track_artists)]


def download_headers(name: str) -> dict:
    ascii_name = name.encode("ascii", "ignore").decode().replace('"', "").strip()
    stem = Path(ascii_name).stem.strip(" -_") if ascii_name else ""
    if not stem:
        ext = Path(name).suffix or ""
        ascii_name = "monster-siren" + ext
    return {"Content-Disposition": f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(name)}"}


HTML_RE = re.compile(r'https://web\.hycdn\.cn/siren/pic/[^"\'\\\s<>]+')


def serve_html(name: str):
    fp = ROOT / "web" / f"{name}.html"
    html = fp.read_text(encoding="utf-8")
    # Rewrite any artwork URLs left in the SSR props.
    html = HTML_RE.sub(lambda m: "/media/cover?u=" + quote(m.group(0), safe=""), html)
    if name == "music":
        html = merge_album_list_artists(html)
    return Response(html, media_type="text/html")


def _asset_version() -> str:
    """Cache-bust the small native shell assets independently of the build."""
    paths = [
        ROOT / "site" / "styles" / "custom.css",
        ROOT / "site" / "styles" / "nowplaying.css",
        ROOT / "site" / "styles" / "shell.css",
        ROOT / "site" / "scripts" / "custom.js",
        ROOT / "site" / "scripts" / "native.js",
        ROOT / "site" / "scripts" / "nowplaying.js",
        ROOT / "site" / "scripts" / "shell.js",
    ]
    mtimes = [p.stat().st_mtime for p in paths if p.exists()]
    return str(int(max(mtimes)) if mtimes else 1)


def _strip_root(html: str) -> str:
    """Drop the pre-rendered body so React builds the route from scratch.

    The archived shell is server-rendered for /music.  A direct song URL asks
    the client for a different route, and React 16 hydration reuses the list
    markup for the player tree (leaving the page half-empty).  Hydrating an
    empty root lets the client render the correct page from g_initialProps.
    """
    start = html.find('<div id="root">')
    if start < 0:
        return html
    i = start
    depth = 0
    while i < len(html):
        lt = html.find("<", i)
        if lt < 0:
            break
        if html.startswith("<!--", lt):
            end = html.find("-->", lt)
            if end < 0:
                break
            i = end + 3
            continue
        gt = html.find(">", lt)
        if gt < 0:
            break
        tag = html[lt + 1:gt].strip()
        if tag.startswith("/"):
            if tag[1:].strip().lower().startswith("div"):
                depth -= 1
                if depth == 0:
                    head_end = start + len('<div id="root">')
                    return html[:head_end] + html[lt:]
        elif tag.lower().startswith("div") and not tag.endswith("/"):
            depth += 1
        i = gt + 1
    return html


def _find_json_block(html: str, key: str):
    """Locate `"key":{...}` and return (start, end) covering the object value."""
    start = html.find(f'"{key}":{{')
    if start < 0:
        return None
    brace = html.index("{", start)
    depth = 0
    in_str = False
    esc = False
    for i in range(brace, len(html)):
        ch = html[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        else:
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return brace, i + 1
    return None


def _replace_json_block(html: str, key: str, obj) -> str:
    span = _find_json_block(html, key)
    if not span:
        return html
    return html[: span[0]] + json.dumps(obj, ensure_ascii=False) + html[span[1]:]


def _read_initial_props(html: str):
    """Parse ``window.g_initialProps`` out of the SSR shell."""
    marker = "g_initialProps = "
    start = html.find(marker)
    if start < 0:
        return None
    brace = html.index("{", start)
    depth = 0
    in_str = False
    esc = False
    for i in range(brace, len(html)):
        ch = html[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        else:
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    raw = html[brace : i + 1].replace(":undefined", ":null")
                    return brace, i + 1, json.loads(raw)
    return None


def _write_initial_props(html: str, span, obj) -> str:
    start, end = span[0], span[1]
    return html[:start] + json.dumps(obj, ensure_ascii=False) + html[end:]


def _streaming_singles():
    """NetEase singles that belong in the Music grid alongside the rest."""
    doc = ml._read_json(ROOT / "data" / "exclusives_album.json", {}) or {}
    out = []
    for album in doc.get("albums") or []:
        tracks = album.get("tracks") or []
        names = album.get("displayArtists") or album.get("artists") or []
        entry = {
            "cid": album.get("cid") or "",
            "name": album.get("displayName") or album.get("name") or "",
            "intro": "",
            "belong": "arknights",
            "artistes": [", ".join(names)] if names else [],
            "coverUrl": album.get("cover") or "",
            "coverDeUrl": album.get("cover") or "",
            "songs": [
                {
                    "cid": f"nea-{track.get('neaSongId')}",
                    "name": track.get("displayName") or track.get("name") or "",
                    "artistes": [", ".join(track.get("displayArtists") or [])],
                }
                for track in tracks
            ],
        }
        out.append((entry, _album_release_date(album)))
    return out


def _album_release_date(album: dict) -> int:
    """Return YYYYMMDD for an album, from its cover path or publish time."""
    for key in ("coverUrl", "coverDeUrl", "cover"):
        match = re.search(r"pic(?:%2F|/)(\d{8})", str(album.get(key) or ""), re.I)
        if match:
            return int(match.group(1))
    stamp = album.get("publishTime")
    if stamp:
        try:
            when = datetime.fromtimestamp(
                float(stamp) / 1000.0, tz=timezone(timedelta(hours=8))
            )
            return int(when.strftime("%Y%m%d"))
        except (TypeError, ValueError, OSError):
            pass
    return 0


def merge_album_entries(albums: list) -> bool:
    """Merge display artists and slot the streaming singles into an album list."""
    changed = False
    for album in albums:
        cid = str(album.get("cid") or "")
        if not cid:
            continue
        names = ml.album_display_artists(ml.get_album(cid) or album)
        if names:
            album["artistes"] = [", ".join(names)]
            changed = True

    # The label's streaming-only singles are ordinary albums on NetEase, so
    # they share the Music grid instead of a separate section, slotted in by
    # release date so the list keeps its newest-first order.
    present = {str(a.get("cid") or "") for a in albums}
    extras = []
    for album, when in _streaming_singles():
        if album["cid"] and album["cid"] not in present:
            extras.append((album, when))
    for album, when in sorted(extras, key=lambda item: item[1], reverse=True):
        index = len(albums)
        for position, existing in enumerate(albums):
            if when and 0 < _album_release_date(existing) < when:
                index = position
                break
        albums.insert(index, album)
        changed = True
    return changed


def merge_album_list_artists(html: str) -> str:
    """Give the SSR album grid the same merged artist line as the API."""
    props = _read_initial_props(html)
    if not props:
        return html
    start, end, doc = props
    albums = ((doc.get("music") or {}).get("albumList")) or []
    if not merge_album_entries(albums):
        return html
    return html[:start] + json.dumps(doc, ensure_ascii=False) + html[end:]


def music_html(cid: str):
    """Serve the music SPA shell, bootstrapping the player for direct song URLs."""
    html = serve_html("music").body.decode("utf-8")
    nea_track = ns.track(cid)
    if nea_track:
        song = ns.song_payload(nea_track)
        album = ns.album_payload(ns.album_for_track(nea_track) or {})
        cat_song = None
        cat_album = None
        lyric_text = ""
    else:
        single = ns.album(cid)
        if single and single.get("tracks"):
            return RedirectResponse(f"/music/{single['tracks'][0]['cid']}", status_code=307)
        try:
            doc = fetch_json(f"{API_BASE}/api/song/{cid}", ttl=600)
            song = (doc or {}).get("data") or {}
        except Exception:
            song = {}
        if not song:
            return Response(html, media_type="text/html")

        cat_song = ml.get_song(cid) or {}
        lyric_text = ml.display_lyric(cat_song) if cat_song else ""

        album = {}
        acid = song.get("albumCid")
        if acid:
            try:
                album = fetch_json(f"{API_BASE}/api/album/{acid}/detail", ttl=3600).get("data") or {}
            except Exception:
                album = {}
        cat_album = ml.get_album(acid) if acid else None

    song = normalize_artists_obj(song)
    song["name"] = ml.display_song_name(song.get("name"))
    if not nea_track:
        song["sourceUrl"] = f"/media/audio/{cid}.mp3"
        song["lyricUrl"] = f"/api/local/lyric/{cid}.lrc" if lyric_text.strip() else None
    song["mvUrl"] = None
    album = normalize_artists_obj(localize_obj(album))
    album = localize_song_names(album)
    display_artists = ml.album_display_artists(cat_album) if cat_album else []
    if display_artists:
        album["artistes"] = [", ".join(display_artists)]
    # The player page renders songDetail.artists.  Tracks on one album can be
    # by different contributors, so show this song's own credits rather than
    # the album roster.  A single comma-joined string keeps the site's
    # join(' / ') from splitting the names.
    track_artists = ml.song_display_artists(cat_song) if cat_song else []
    if track_artists:
        song["artists"] = [", ".join(track_artists)]
    album.setdefault("cid", song.get("albumCid") or "")
    album.setdefault("name", "")
    album.setdefault("intro", "")
    album.setdefault("belong", "")
    album.setdefault("coverUrl", None)
    album.setdefault("coverDeUrl", None)
    album.setdefault("songs", [])

    html = html.replace(
        '"pathname":"\\u002Fmusic"',
        f'"pathname":"\\u002Fmusic\\u002F{cid}"',
        1,
    )
    html = _replace_json_block(html, "songDetail", song)
    html = _replace_json_block(html, "albumDetail", album)
    player_start = html.find('"player":{')
    if player_start >= 0:
        cur = html.find('"current":null', player_start)
        if cur >= 0:
            html = html[:cur] + f'"current":{json.dumps(cid)}' + html[cur + len('"current":null'):]

    # The page wrappers only render a route when it is present in
    # section.pageStatus. The list shell is SSR'd for /music, so swap that
    # entry for the player route or the list component mounts and immediately
    # redirects back to /music.
    props = _read_initial_props(html)
    if props:
        start, end, doc = props
        doc.setdefault("router", {}).setdefault("location", {})
        loc = doc["router"]["location"]
        loc["pathname"] = f"/music/{cid}"
        loc["search"] = ""
        loc["hash"] = ""
        loc["query"] = {}
        section = doc.setdefault("section", {})
        section["pageStatus"] = {"/music/:cid": {"initiated": True, "active": False}}
        section["firstInitial"] = True
        section["canRoute"] = False
        player = doc.setdefault("player", {})
        player["current"] = cid
        player["songDetail"] = song
        doc.setdefault("musicPlay", {})["albumDetail"] = album
        html = _write_initial_props(html, (start, end), doc)
    return Response(_strip_root(html), media_type="text/html")


@app.get("/")
def index():
    return serve_html("index")


@app.get("/nowplaying")
def nowplaying():
    """Standalone window for the docked now-playing panel."""
    fp = ROOT / "site" / "nowplaying.html"
    html = fp.read_text(encoding="utf-8")
    return Response(html.replace("__V__", _asset_version()), media_type="text/html")


@app.get("/shell")
def shell():
    """Single frameless window hosting both original views side by side."""
    fp = ROOT / "site" / "shell.html"
    html = fp.read_text(encoding="utf-8")
    return Response(html.replace("__V__", _asset_version()), media_type="text/html")


@app.get("/music")
def music_list():
    html = serve_html("music").body.decode("utf-8")
    # The archived shell was rendered from an older album list, so hydration
    # would keep that stale grid. Let React render the list from the rewritten
    # props instead.
    return Response(_strip_root(html), media_type="text/html")


@app.get("/music/{cid}")
def music(cid: str):
    return music_html(cid)



@app.get("/about")
def about():
    return serve_html("about")


@app.get("/contact")
def contact():
    return serve_html("contact")


@app.get("/service-worker.js")
def service_worker():
    return Response("/* local no-op service worker */\n", media_type="application/javascript")


@app.get("/manifest.json")
def manifest():
    return JSONResponse({
        "name": "Monster Siren Records",
        "short_name": "Monster Siren",
        "start_url": "/",
        "display": "standalone",
        "background_color": "#000000",
        "theme_color": "#000000",
        "icons": [],
    })


# ---------------------------------------------------------------------------
# Local library API (must be registered before the /api catch-all proxy)
# ---------------------------------------------------------------------------

@app.get("/api/local/catalog")
def local_catalog():
    cat = ml.get_catalog()
    return JSONResponse(localize_song_names(normalize_artists_obj(localize_obj({
        "stats": cat["stats"],
        "albums": [display_album(a) for a in cat["albums"]],
        "songs": cat["songs"],
    }))))


@app.get("/api/local/stats")
def local_stats():
    cat = ml.get_catalog()
    return JSONResponse(cat["stats"])


@app.get("/api/local/deezer")
def local_deezer():
    """Streaming-only tracks released on Deezer/NetEase but absent from the official site."""
    doc = ml._read_json(ROOT / "data" / "deezer_exclusives.json", {}) or {}
    tracks = []
    for track in doc.get("tracks") or []:
        item = dict(track)
        if item.get("name"):
            item["displayName"] = ml.display_song_name(item["name"])
        tracks.append(item)
    return JSONResponse({
        "note": doc.get("note") or "",
        "deezerArtist": doc.get("deezerArtist") or "",
        "tracks": tracks,
    })


@app.get("/media/deezer/{filename}")
def deezer_media(filename: str):
    safe = Path(filename).name
    fp = CACHE / "deezer" / safe
    if not fp.exists():
        raise HTTPException(404, "media not found")
    media = "audio/mpeg" if safe.endswith(".preview") else "image/jpeg"
    return FileResponse(
        str(fp), media_type=media, headers={"Cache-Control": "public, max-age=86400"}
    )


@app.get("/api/local/exclusives")
def local_exclusives():
    """NetEase album view of the streaming-only releases."""
    doc = ml._read_json(ROOT / "data" / "exclusives_album.json", {}) or {}
    return JSONResponse(doc)


@app.get("/media/exclusives/{filename}")
def exclusives_media(filename: str):
    safe = Path(filename).name
    fp = CACHE / "exclusives" / safe
    if not fp.exists():
        raise HTTPException(404, "media not found")
    return FileResponse(
        str(fp), media_type=_image_type(fp), headers={"Cache-Control": "public, max-age=86400"}
    )


@app.get("/api/local/album/{cid}")
def local_album(cid: str):
    nea = ns.album(cid)
    if nea:
        return JSONResponse(ns.album_payload(nea))
    album = ml.get_album(cid)
    if not album:
        raise HTTPException(404, "album not found")
    data = normalize_artists_obj(localize_obj(display_album(album)))
    data["downloads"] = {
        "zip": f"/download/album/{cid}.zip?v={ml.ZIP_VERSION}",
        "prepare": f"/api/local/album/{cid}/prepare",
        "status": f"/api/local/album/{cid}/status",
    }
    for s in data.get("songs") or []:
        s["download"] = f"/download/song/{s['cid']}.flac"
    return JSONResponse(data)


@app.get("/api/local/title/{cid}")
def local_title(cid: str):
    info = song_title_info(cid)
    if not info["original"]:
        raise HTTPException(404, "song not found")
    return JSONResponse(dict(info, cid=str(cid)))


@app.post("/api/local/title/{cid}")
async def local_title_save(cid: str, request: Request):
    info = song_title_info(cid)
    if not info["original"]:
        raise HTTPException(404, "song not found")
    try:
        body = await request.json()
    except Exception:
        body = {}
    value = body.get("title", "")
    if value is None:
        value = ""
    ml.set_custom_song_title(info["original"], value)
    return JSONResponse(dict(ml.title_parts(info["original"]), cid=str(cid)))


@app.delete("/api/local/title/{cid}")
def local_title_reset(cid: str):
    info = song_title_info(cid)
    if not info["original"]:
        raise HTTPException(404, "song not found")
    ml.set_custom_song_title(info["original"], "")
    return JSONResponse(dict(ml.title_parts(info["original"]), cid=str(cid)))


@app.get("/api/local/song/{cid}")
def local_song(cid: str):
    nea_track = ns.track(cid)
    if nea_track:
        data = ns.song_payload(nea_track)
        data["albumDetail"] = ns.album_payload(ns.album_for_track(nea_track) or {})
        return JSONResponse(data)
    song = ml.get_song(cid)
    if not song:
        raise HTTPException(404, "song not found")
    data = normalize_artists_obj(localize_obj(ml.song_metadata(song)))
    data["name"] = ml.display_song_name(data.get("name") or song.get("name"))
    # song_metadata carries the full tag credits; the interface shows the
    # track's own performers.
    track_artists = ml.song_display_artists(song)
    if track_artists:
        data["artists"] = [", ".join(track_artists)]
    data["download"] = f"/download/song/{cid}.flac"
    album = ml.get_album(song["albumCid"])
    data["albumDetail"] = normalize_artists_obj(localize_obj(display_album(album) if album else {}))
    return JSONResponse(data)


@app.get("/api/local/lyric/{cid}")
def local_lyric(cid: str):
    plain = cid.endswith(".lrc")
    if plain:
        cid = cid[:-4]
    nea_track = ns.track(cid)
    if nea_track:
        text = ns.lyric_text(cid)
        if plain:
            if not text.strip():
                raise HTTPException(404, "no lyrics")
            return Response(text, media_type="text/plain; charset=utf-8")
        doc = ns.lyrics(cid)
        return JSONResponse(
            {
                "lrc": (doc.get("lrc") or {}).get("lyric") or "",
                "translation": (doc.get("tlyric") or {}).get("lyric") or "",
                "merged": text,
            }
        )
    song = ml.get_song(cid)
    if not song:
        raise HTTPException(404, "song not found")
    if plain:
        text = ml.display_lyric(song)
        if not text.strip():
            raise HTTPException(404, "no lyrics")
        return Response(text, media_type="text/plain; charset=utf-8")
    lrc, tlrc, merged = ml.merged_lyrics(song)
    return JSONResponse({"lrc": lrc, "translation": tlrc, "merged": merged})


# ---------------------------------------------------------------------------
# Downloads
# ---------------------------------------------------------------------------

_zip_jobs = {}
_zip_jobs_lock = threading.Lock()


def _zip_state(cid: str) -> dict:
    with _zip_jobs_lock:
        return dict(_zip_jobs.get(cid) or {"state": "idle", "done": 0, "total": 0, "current": ""})


def _set_zip_state(cid: str, **kwargs):
    with _zip_jobs_lock:
        job = _zip_jobs.setdefault(cid, {"state": "idle", "done": 0, "total": 0, "current": ""})
        job.update(kwargs)


def _zip_url(cid: str) -> str:
    fp = ml.zip_path(cid)
    if fp.exists() and fp.stat().st_size > 1024:
        return f"/download/album/{cid}.zip?v={ml.ZIP_VERSION}"
    return ""


def _run_zip_job(cid: str):
    def progress(done, total, current):
        _set_zip_state(cid, done=done, total=total, current=str(current), state="running")

    _set_zip_state(cid, state="running", done=0, total=0, current="", error="")
    try:
        out = ml.album_zip(cid, progress=progress)
        if out:
            _set_zip_state(cid, state="done", done=1, total=1, current="", url=_zip_url(cid))
        else:
            _set_zip_state(cid, state="error", error="Packaging failed, please try again")
    except Exception as e:  # pragma: no cover - defensive
        _set_zip_state(cid, state="error", error=str(e))


@app.post("/api/local/album/{cid}/prepare")
def prepare_album(cid: str):
    album = ml.get_album(cid)
    if not album:
        raise HTTPException(404, "album not found")
    url = _zip_url(cid)
    if url:
        _set_zip_state(cid, state="done", url=url)
        return JSONResponse({"state": "done", "url": url})
    state = _zip_state(cid)
    if state.get("state") != "running":
        threading.Thread(target=_run_zip_job, args=(cid,), daemon=True).start()
        _set_zip_state(cid, state="running", done=0, total=album.get("songCount") or 0, current="")
    return JSONResponse(_zip_state(cid))


@app.get("/api/local/album/{cid}/status")
def album_status(cid: str):
    album = ml.get_album(cid)
    if not album:
        raise HTTPException(404, "album not found")
    state = _zip_state(cid)
    url = _zip_url(cid)
    if url and state.get("state") != "running":
        state.update(state="done", url=url)
    state["total"] = state.get("total") or album.get("songCount") or 0
    return JSONResponse(state)


@app.get("/download/song/{filename}")
def download_song(filename: str):
    cid = re.sub(r"\.(?:flac|mp3)$", "", filename, flags=re.I)
    song = ml.get_song(cid)
    if not song:
        raise HTTPException(404, "song not found")
    fp = ml.ensure_tagged(cid)
    if not fp:
        raise HTTPException(502, "Could not fetch the audio source")
    meta = ml.song_metadata(song)
    name = ml.safe_filename(f"{meta['track']:02d} - {meta['title']}") + ".flac"
    return FileResponse(str(fp), media_type="audio/flac", filename=None, headers=download_headers(name))


@app.get("/download/album/{filename}")
def download_album(filename: str):
    cid = filename.removesuffix(".zip")
    album = ml.get_album(cid)
    if not album:
        raise HTTPException(404, "album not found")
    fp = ml.zip_path(cid)
    if not (fp.exists() and fp.stat().st_size > 1024):
        fp = ml.album_zip(cid)
    if not fp:
        raise HTTPException(502, "Packaging failed, please try again")
    name = ml.safe_filename(album["name"]) + ".zip"
    return FileResponse(str(fp), media_type="application/zip", filename=None, headers=download_headers(name))


# ---------------------------------------------------------------------------
# Upstream proxy (keep the original site fully functional)
# ---------------------------------------------------------------------------

@app.get("/api/{path:path}")
def api_proxy(path: str):
    # The streaming-catalogue singles are ordinary albums with local metadata;
    # answer their album/song requests before touching the official API.
    if path.startswith("song/"):
        nea_track = ns.track(path.split("/", 1)[1])
        if nea_track:
            return JSONResponse(
                {"code": 0, "msg": "", "data": ns.song_payload(nea_track)}
            )
    nea_album_match = re.match(r"album/([^/]+)/(?:data|detail)$", path)
    if nea_album_match:
        nea_album = ns.album(nea_album_match.group(1))
        if nea_album:
            return JSONResponse(
                {"code": 0, "msg": "", "data": ns.album_payload(nea_album)}
            )

    url = f"{API_BASE}/api/{path}"
    try:
        data = fetch_json(url)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))

    data = normalize_artists_obj(localize_obj(data))
    data = localize_song_names(data)

    # Client-side navigation from the home page to the Music tab builds the
    # grid from this list, so it must carry the same merged artists and the
    # seven streaming singles as the server-rendered /music shell.
    if path == "albums" and isinstance(data, dict) and isinstance(data.get("data"), list):
        if merge_album_entries(data["data"]):
            return JSONResponse(data)

    # Rewrite playable audio URL so the original player streams through us.
    if path.startswith("song/"):
        d = data.get("data") if isinstance(data, dict) else None
        if isinstance(d, dict) and d.get("cid"):
            song_cid = str(d["cid"])
            d["sourceUrl"] = f"/media/audio/{song_cid}.mp3"
            cat_song = ml.get_song(song_cid)
            lyric_text = ml.display_lyric(cat_song) if cat_song else ""
            d["lyricUrl"] = f"/api/local/lyric/{song_cid}.lrc" if lyric_text.strip() else None
            track_artists = ml.song_display_artists(cat_song) if cat_song else []
            if track_artists:
                d["artists"] = [", ".join(track_artists)]
        return JSONResponse(data)

    # Album data/detail drive the album header plus its "Download album" flow;
    # the site only stores the label, so merge the NetEase album credits here.
    m = re.match(r"album/([^/]+)/(?:data|detail)$", path)
    if m and isinstance(data, dict) and isinstance(data.get("data"), dict):
        album_detail_artists(data["data"], m.group(1))
        return JSONResponse(data)

    return JSONResponse(data)


def _range_response(fp: Path, request: Request, media: str):
    """Serve a local media file with byte-range support for seeking."""
    file_size = fp.stat().st_size
    range_header = request.headers.get("range")
    if not range_header:
        return FileResponse(str(fp), media_type=media, headers={"Accept-Ranges": "bytes"})
    m = re.match(r"bytes=(\d*)-(\d*)", range_header)
    if not m:
        return FileResponse(str(fp), media_type=media)
    start = int(m.group(1) or 0)
    end = int(m.group(2)) if m.group(2) else file_size - 1
    end = min(end, file_size - 1)
    if start > end:
        raise HTTPException(416, "bad range")
    length = end - start + 1

    def iterator():
        with open(fp, "rb") as f:
            f.seek(start)
            remaining = length
            while remaining > 0:
                chunk = f.read(min(1024 * 128, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)
                yield chunk

    headers = {
        "Content-Range": f"bytes {start}-{end}/{file_size}",
        "Accept-Ranges": "bytes",
        "Content-Length": str(length),
    }
    return StreamingResponse(iterator(), status_code=206, media_type=media, headers=headers)


def _proxy_audio(url: str, headers: dict, request: Request, media: str):
    """Fallback: relay an expiring direct audio URL, preserving ranges."""
    upstream_headers = dict(headers or {})
    range_header = request.headers.get("range")
    if range_header:
        upstream_headers["Range"] = range_header
    upstream = SESSION.get(url, headers=upstream_headers, stream=True, timeout=60)
    if upstream.status_code >= 400:
        upstream.close()
        raise HTTPException(502, "the official audio source is unavailable")
    out_headers = {"Accept-Ranges": "bytes"}
    for key in ("Content-Range", "Content-Length"):
        if key in upstream.headers:
            out_headers[key] = upstream.headers[key]
    status = 206 if upstream.status_code == 206 else 200

    def iterator():
        try:
            for chunk in upstream.iter_content(1024 * 128):
                if chunk:
                    yield chunk
        finally:
            upstream.close()

    return StreamingResponse(iterator(), status_code=status, media_type=media, headers=out_headers)


@app.get("/media/audio/{filename}")
def audio(filename: str, request: Request):
    cid = filename.removesuffix(".mp3")
    fp = ml.ensure_mp3(cid)
    if not fp:
        raise HTTPException(404, "audio unavailable")
    return _range_response(fp, request, "audio/mpeg")


@app.get("/media/nea/{filename}")
def nea_audio(filename: str, request: Request):
    """Audio-only playback for the streaming-catalogue singles."""
    cid = filename.removesuffix(".mp3")
    item = ns.track(cid)
    if not item:
        raise HTTPException(404, "audio unavailable")
    try:
        fp = ns.ensure_audio(item)
    except Exception:
        try:
            direct, headers, media = ns.remote_stream(item)
        except Exception:
            raise HTTPException(502, "the official audio source is unavailable")
        return _proxy_audio(direct, headers, request, media)
    return _range_response(fp, request, ns.media_type(fp))


@app.get("/media/cover")
def cover(u: str, request: Request):
    """Cache and proxy remote cover art."""
    u = unquote(u)
    if not (u.startswith("http://") or u.startswith("https://")):
        raise HTTPException(400, "bad url")
    key = cache_key(u) + Path(u.split("?")[0]).suffix.lower()
    fp = CACHE / "covers" / key
    if not fp.exists():
        r = SESSION.get(u, timeout=40, headers={"Referer": "https://monster-siren.hypergryph.com/"})
        r.raise_for_status()
        fp.write_bytes(r.content)
    return FileResponse(str(fp), media_type=_image_type(fp))


@app.get("/api/netease/ping")
def nea_ping():
    return fetch_json(f"{NEA_BASE}/api/artist/albums/32540734?limit=5&offset=0", ttl=600)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8787)
