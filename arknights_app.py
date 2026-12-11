"""FastAPI backend for the local Arknights asset viewer.

The desktop shell (``arknights_native.py``) starts this app on a free localhost
port.  Everything is read from the installed Bilibili/CN client; only the
operator/skill/event metadata is downloaded from the community game-data
mirror and cached under ``cache/arknights``.
"""

from __future__ import annotations

import re
import threading
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import arknights_hotupdate as ahu
import arknights_lib as al
from zoot_paths import RESOURCE_ROOT

ROOT = RESOURCE_ROOT
WEB_DIR = ROOT / "web" / "arknights"

app = FastAPI(title="ZOOT (Zeroth Order Oil Tank)")


@app.middleware("http")
async def _no_store(request: Request, call_next):
    """Keep the desktop shell from serving stale metadata or UI bundles."""
    response = await call_next(request)
    path = request.url.path
    if path.startswith("/api/") or path in ("/", "/app.js", "/app.css"):
        response.headers["Cache-Control"] = "no-store"
    return response


app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")
app.mount("/fonts", StaticFiles(directory=str(WEB_DIR / "fonts")), name="fonts")

_bootstrap_lock = threading.Lock()
_bootstrap_running = False


def _bootstrap_worker(force: bool) -> None:
    global _bootstrap_running
    try:
        if force:
            _refresh_gamedata()
        else:
            _load_or_download()
    finally:
        with _bootstrap_lock:
            _bootstrap_running = False


def _start_bootstrap(force: bool = False) -> bool:
    """Kick off game-data download/load in the background."""
    global _bootstrap_running
    with _bootstrap_lock:
        if _bootstrap_running or al.gamedata_status().get("loading"):
            return False
        _bootstrap_running = True
    thread = threading.Thread(
        target=_bootstrap_worker,
        args=(force,),
        name="arknights-bootstrap",
        daemon=True,
    )
    thread.start()
    return True


def _load_or_download() -> None:
    try:
        # Always call ensure_gamedata: it skips fresh files, but still fills in
        # optional layers (the English mirror) that may not have been present
        # when the base CN tables were cached.
        al.ensure_gamedata()
        al.load_gamedata(force_reload=True)
        al.warm_bundle_index()
    except Exception:
        al.LOG.exception("arknights bootstrap failed")


def _refresh_gamedata() -> None:
    try:
        al.ensure_gamedata(force=True)
        al.load_gamedata(force_reload=True)
        al.warm_bundle_index()
    except Exception:
        al.LOG.exception("arknights game-data refresh failed")


@app.on_event("startup")
def _startup() -> None:
    if al.game_dir():
        # The bundle walk is independent of the metadata download; overlap the
        # two so the first /api/status request does not pay for both.
        threading.Thread(
            target=al.warm_bundle_index,
            name="arknights-bundle-index",
            daemon=True,
        ).start()
        _start_bootstrap(force=False)


# ---------------------------------------------------------------------------
# Configuration / status
# ---------------------------------------------------------------------------


class SetupBody(BaseModel):
    game_dir: str = ""


class HotUpdateStartBody(BaseModel):
    profile: str = "zoot"
    clean_stale: bool = False
    workers: int = 12


class OnDemandBody(BaseModel):
    enabled: bool = True


@app.get("/")
def index():
    return FileResponse(str(WEB_DIR / "index.html"), media_type="text/html")


@app.get("/app.css")
def app_css():
    return FileResponse(str(WEB_DIR / "app.css"), media_type="text/css")


@app.get("/app.js")
def app_js():
    return FileResponse(str(WEB_DIR / "app.js"), media_type="application/javascript")


@app.get("/api/status")
def api_status():
    return JSONResponse(al.status())


@app.post("/api/setup")
def api_setup(body: SetupBody):
    try:
        path = al.set_game_dir(body.game_dir)
    except Exception as exc:
        raise HTTPException(400, str(exc)) from exc
    _start_bootstrap(force=False)
    return JSONResponse({"ok": True, "game_dir": str(path)})


@app.post("/api/gamedata/refresh")
def api_gamedata_refresh():
    started = _start_bootstrap(force=True)
    return JSONResponse({"ok": True, "started": started, "status": al.gamedata_status()})


@app.post("/api/art/clear")
def api_art_clear():
    al.clear_art_cache()
    return JSONResponse({"ok": True})


@app.post("/api/music/clear")
def api_music_clear():
    al.clear_music_cache()
    return JSONResponse({"ok": True})


# ---------------------------------------------------------------------------
# Operators
# ---------------------------------------------------------------------------


def _operator_summaries() -> list[dict]:
    gd = al.load_gamedata()
    rows = []
    for char_id, op in gd.operators.items():
        rows.append(
            {
                "id": char_id,
                "name": op["name"],
                "nameZh": op.get("nameZh") or op["name"],
                "appellation": op["appellation"],
                "profession": op["profession"],
                "subProfessionId": op["subProfessionId"],
                "subProfession": op.get("subProfession") or op["subProfessionId"],
                "subProfessionZh": op.get("subProfessionZh") or op["subProfessionId"],
                "faction": op.get("faction") or "",
                "factionZh": op.get("factionZh") or "",
                "artist": op.get("artist") or "",
                "position": op["position"],
                "rarity": op["rarity"],
                "stars": op["stars"],
                "nationId": op["nationId"],
                "displayNumber": op["displayNumber"],
                "tags": op["tags"],
                "isNotObtainable": bool(op.get("isNotObtainable")),
                "modeOnly": bool(op.get("modeOnly")),
                "release": op["release"],
                "skillNames": [s["name"] for s in op["skills"] if not s["hidden"]],
                "searchText": op["searchText"],
            }
        )
    return rows


@app.get("/api/operators")
def api_operators(q: str = "", sort: str = "release", profession: str = ""):
    try:
        rows = _operator_summaries()
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    query = (q or "").strip().lower()
    if query:
        tokens = [t for t in re.split(r"\s+", query) if t]
        rows = [row for row in rows if all(t in row["searchText"] for t in tokens)]
    if profession:
        rows = [row for row in rows if row["profession"] == profession]

    if sort == "name":
        rows.sort(key=lambda r: (r["name"],))
    elif sort == "rarity":
        rows.sort(key=lambda r: (-r["stars"], r["name"]))
    elif sort == "patch":
        rows.sort(key=lambda r: (r["release"]["patch"], r["name"]))
    else:
        rows.sort(key=lambda r: (r["release"]["timestamp"] or 0, r["name"]))
    return JSONResponse({"count": len(rows), "operators": rows})


@app.get("/api/operator/{char_id}")
def api_operator(char_id: str):
    try:
        detail = al.load_gamedata().operator_detail(char_id)
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    if not detail:
        raise HTTPException(404, "operator not found")
    return JSONResponse(detail)


@app.get("/api/scales")
def api_scales(q: str = "", limit: int = 400):
    try:
        gd = al.load_gamedata()
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    query = (q or "").strip().lower()
    rows = gd.scale_keys
    if query:
        rows = [row for row in rows if query in row["key"].lower()]
    return JSONResponse({"count": len(rows), "keys": rows[: max(1, limit)]})


@app.get("/api/avatar/{char_id}")
def api_avatar(char_id: str):
    path = al.avatar_path(char_id)
    if not path:
        raise HTTPException(404, "avatar not found")
    return FileResponse(str(path), media_type="image/webp", headers={"Cache-Control": "public, max-age=86400"})


@app.get("/api/module-icon/{equip_id}")
def api_module_icon(equip_id: str):
    path = al.module_icon_path(equip_id)
    if not path:
        raise HTTPException(404, "module icon not found")
    return FileResponse(str(path), media_type="image/webp", headers={"Cache-Control": "public, max-age=86400"})


@app.get("/api/icon/{kind}/{key}")
def api_operator_icon(kind: str, key: str, size: int = 0):
    path = al.operator_icon_path(kind, key, max_size=size)
    if not path:
        raise HTTPException(404, "icon not found")
    return FileResponse(str(path), media_type="image/webp", headers={"Cache-Control": "public, max-age=86400"})


@app.get("/api/item-icon/{icon_id}")
def api_item_icon(icon_id: str):
    path = al.item_icon_path(icon_id)
    if not path:
        raise HTTPException(404, "item icon not found")
    return FileResponse(str(path), media_type="image/webp", headers={"Cache-Control": "public, max-age=86400"})


# ---------------------------------------------------------------------------
# Art
# ---------------------------------------------------------------------------


@app.get("/api/art")
def api_art(q: str = "", kind: str = "", char: str = "", sort: str = "date"):
    try:
        entries = al.get_art_entries()
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    query = (q or "").strip().lower()
    if query:
        entries = [
            e
            for e in entries
            if query in e["charName"].lower()
            or query in e["label"].lower()
            or query in e["charId"].lower()
            or query in str(e.get("skinGroupName") or "").lower()
            or query in str(e.get("artist") or "").lower()
        ]
    if kind:
        entries = [e for e in entries if e["kind"] == kind]
    if char:
        entries = [e for e in entries if e["charId"] == char]

    if sort == "name":
        entries.sort(key=lambda e: (e["charName"], e["label"]))
    elif sort == "char":
        entries.sort(key=lambda e: (e["charName"], e["kind"], e["label"]))
    else:
        entries.sort(key=lambda e: (0 if e["date"] else 1, -(e["date"] or 0), e["charName"], e["label"]))
    return JSONResponse({"count": len(entries), "art": entries})


@app.get("/api/art/thumb")
def api_art_thumb(char: str, variant: str = "e0", skin: str = "", size: int = 480):
    try:
        path = al.art_thumb_path(char, variant, skin, max_size=max(120, min(size, 720)))
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    if not path:
        raise HTTPException(404, "art not found")
    return FileResponse(
        str(path),
        media_type="image/webp",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.get("/api/art/full")
def api_art_full(char: str, variant: str = "e0", skin: str = "", download: bool = False):
    try:
        path = al.art_image_path(char, variant, skin)
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    if not path:
        raise HTTPException(404, "art not found")
    headers = {"Cache-Control": "public, max-age=86400"}
    filename = None
    if download:
        filename = f"{char}_{variant or 'art'}_{skin or 'full'}.png".replace("#", "_")
        headers["Content-Disposition"] = f"attachment; filename*=UTF-8''{quote(filename)}"
    return FileResponse(str(path), media_type="image/png", filename=filename, headers=headers)


@app.get("/api/cg/thumb")
def api_cg_thumb(rel: str, texture: str, size: int = 480):
    try:
        path = al.cg_thumb_path(rel, texture, max_size=max(160, min(size, 960)))
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    if not path:
        raise HTTPException(404, "event CG not found")
    return FileResponse(
        str(path),
        media_type="image/webp",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.get("/api/cg/full")
def api_cg_full(rel: str, texture: str, download: bool = False):
    try:
        path = al.cg_image_path(rel, texture)
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    if not path:
        raise HTTPException(404, "event CG not found")
    headers = {"Cache-Control": "public, max-age=86400"}
    filename = None
    if download:
        filename = f"{texture or 'event-cg'}.png".replace("#", "_")
        headers["Content-Disposition"] = f"attachment; filename*=UTF-8''{quote(filename)}"
    return FileResponse(str(path), media_type="image/png", filename=filename, headers=headers)


# ---------------------------------------------------------------------------
# Spine 3.8 Chibi Assembler & Animation Viewer
# ---------------------------------------------------------------------------


@app.get("/api/spine/runtime.js")
def api_spine_runtime():
    path = al.spine_runtime_path()
    if not path:
        raise HTTPException(503, "Unable to load Spine 3.8 WebGL runtime")
    return FileResponse(
        str(path),
        media_type="application/javascript",
        headers={"Cache-Control": "public, max-age=604800"},
    )


@app.get("/api/spine/models/{char_id}")
def api_spine_models(char_id: str):
    try:
        models = al.list_spine_models(char_id)
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    return JSONResponse({"charId": char_id, "count": len(models), "models": models})


@app.get("/api/spine/l2d")
def api_spine_l2d(id: str):
    try:
        models = al.list_l2d_models(id)
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    return JSONResponse({"dynIllustId": id, "count": len(models), "models": models})


@app.get("/api/spine/asset/{char_id}/{model_id}/{filename}")
def api_spine_asset(char_id: str, model_id: str, filename: str):
    path = al.spine_asset_path(char_id, model_id, filename)
    if not path:
        raise HTTPException(404, "spine asset not found")
    low = filename.lower()
    if low.endswith(".png"):
        media = "image/png"
    elif low.endswith(".atlas"):
        media = "text/plain; charset=utf-8"
    else:
        media = "application/octet-stream"
    return FileResponse(
        str(path),
        media_type=media,
        headers={"Cache-Control": "public, max-age=86400"},
    )


# ---------------------------------------------------------------------------
# Music
# ---------------------------------------------------------------------------


def _range_response(fp: Path, request: Request, media: str) -> Response:
    file_size = fp.stat().st_size
    range_header = request.headers.get("range")
    if not range_header:
        return FileResponse(str(fp), media_type=media, headers={"Accept-Ranges": "bytes"})
    match = re.match(r"bytes=(\d*)-(\d*)", range_header.strip())
    if not match or (not match.group(1) and not match.group(2)):
        return FileResponse(str(fp), media_type=media, headers={"Accept-Ranges": "bytes"})

    if match.group(1):
        start = int(match.group(1))
        end = int(match.group(2)) if match.group(2) else file_size - 1
        end = min(end, file_size - 1)
    else:
        # Suffix range: bytes=-N means the final N bytes.
        suffix = int(match.group(2))
        if suffix <= 0:
            raise HTTPException(
                416,
                "bad range",
                headers={"Content-Range": f"bytes */{file_size}"},
            )
        start = max(0, file_size - suffix)
        end = file_size - 1

    if start >= file_size or start > end:
        raise HTTPException(
            416,
            "bad range",
            headers={"Content-Range": f"bytes */{file_size}"},
        )
    length = end - start + 1

    def iterator():
        with open(fp, "rb") as handle:
            handle.seek(start)
            remaining = length
            while remaining > 0:
                chunk = handle.read(min(1024 * 128, remaining))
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


@app.get("/api/music")
def api_music(q: str = "", sort: str = "date", folder: str = ""):
    try:
        tracks = al.music_tracks()
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    query = (q or "").strip().lower()
    if query:
        tracks = [
            t
            for t in tracks
            if query in t["name"].lower()
            or query in t["eventName"].lower()
            or query in t["folder"].lower()
            or query in t["base"].lower()
        ]
    if folder:
        tracks = [t for t in tracks if t["folder"] == folder]
    if sort == "name":
        tracks = sorted(tracks, key=lambda t: (t["name"], t["folder"]))
    elif sort == "event":
        tracks = sorted(tracks, key=lambda t: (t["eventName"], t["folder"], t["name"]))
    else:
        tracks = sorted(
            tracks,
            key=lambda t: (0 if t["date"] else 1, -(t["date"] or 0), t["folder"], t["name"]),
        )
    groups = {}
    for track in tracks:
        key = track["eventId"] or track["folder"]
        group = groups.setdefault(
            key,
            {
                "id": key,
                "folder": track["folder"],
                "name": track["eventName"] or track["folder"],
                "date": track["date"],
                "dateText": track["dateText"],
                "year": track.get("year") or "",
                "type": track["eventType"],
                "category": track.get("category") or "sidestory",
                "categoryLabel": track.get("categoryLabel") or "Side Story",
                "tracks": [],
            },
        )
        group["tracks"].append(track)
    folders = sorted({t["folder"] for t in tracks})
    return JSONResponse(
        {
            "count": len(tracks),
            "groups": list(groups.values()),
            "folders": [{"id": f, "count": sum(1 for t in tracks if t["folder"] == f)} for f in folders],
        }
    )


@app.get("/api/music/stream/{track_id}")
def api_music_stream(track_id: str, request: Request):
    track = al.music_track(track_id)
    if not track:
        raise HTTPException(404, "track not found")
    try:
        path = al.ensure_flac(track)
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return _range_response(path, request, "audio/flac")


@app.get("/api/music/download/{track_id}")
def api_music_download(track_id: str):
    track = al.music_track(track_id)
    if not track:
        raise HTTPException(404, "track not found")
    try:
        path = al.ensure_flac(track)
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    name = f"{track['name']} [{track['folder']}]".replace("#", "_")
    safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name)[:150]
    return FileResponse(
        str(path),
        media_type="audio/flac",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(safe)}.flac"},
    )


# ---------------------------------------------------------------------------
# Events / patches
# ---------------------------------------------------------------------------


@app.get("/api/events")
def api_events(q: str = "", type: str = ""):
    try:
        gd = al.load_gamedata()
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    rows = gd.activities
    query = (q or "").strip().lower()
    if query:
        rows = [r for r in rows if query in r["name"].lower() or query in r["id"].lower()]
    if type:
        rows = [r for r in rows if r["type"] == type]
    return JSONResponse({"count": len(rows), "events": rows})


@app.get("/api/event-cover")
def api_event_cover(name: str = "", alt: str = "", id: str = ""):
    hit = al.resolve_event_cover(name=name, alt_name=alt, event_id=id)
    if not hit:
        raise HTTPException(404, "event cover not found")
    data, mime = hit
    return Response(
        content=data,
        media_type=mime,
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.get("/api/patches")
def api_patches():
    try:
        gd = al.load_gamedata()
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    return JSONResponse({"count": len(gd.patches), "patches": gd.patches})


@app.get("/api/gamedata/status")
def api_gamedata_status():
    return JSONResponse(al.gamedata_status())


# ---------------------------------------------------------------------------
# Emulator-free Android Hot-Update endpoints
# ---------------------------------------------------------------------------


def _hotupdate_payload(refresh_remote: bool = False) -> dict:
    ar = al.asset_root()
    apk = al.apk_source_path() or ahu.find_latest_apk()
    apk_info = ahu.inspect_apk_package(apk)
    channel = apk_info.get("channel") or "bilibili"
    plat = al.client_platform() if ar else "Android"

    manifest = None
    manifest_error = ""
    if plat == "Android":
        if refresh_remote:
            try:
                manifest = ahu.fetch_remote_manifest(channel=channel, platform="Android", ab_dir=ar, force_refresh=True)
                al.invalidate_all_asset_indices()
            except Exception as exc:
                manifest_error = f"{type(exc).__name__}: {exc}"
        if manifest is None:
            manifest = ahu.load_cached_remote_manifest(platform="Android", channel=channel)

    profiles = {}
    stale_count = 0
    if manifest and ar and ar.exists():
        profiles = ahu.summarize_profiles(manifest, ar)
        stale_count = ahu.plan_hot_update(manifest, ar, profile="full")["staleCount"]

    local_hul = al._read_json(ar / "hot_update_list.json", {}) if (ar and (ar / "hot_update_list.json").is_file()) else {}

    return {
        "platform": plat,
        "asset_root": str(ar) if ar else "",
        "apk": apk_info,
        "on_demand": al.on_demand_enabled(),
        "local_res_version": str((local_hul or {}).get("versionId") or ""),
        "remote_res_version": manifest.res_version if manifest else "",
        "remote_client_version": manifest.client_version if manifest else "",
        "manifest_ready": manifest is not None,
        "manifest_error": manifest_error,
        "stale_count": stale_count,
        "profiles": profiles,
        "job": ahu.GLOBAL_HOTUPDATE_JOB.status(),
    }


@app.get("/api/hotupdate/status")
def api_hotupdate_status():
    return JSONResponse(_hotupdate_payload(refresh_remote=False))


@app.post("/api/hotupdate/check")
def api_hotupdate_check():
    return JSONResponse(_hotupdate_payload(refresh_remote=True))


@app.post("/api/hotupdate/start")
def api_hotupdate_start(body: HotUpdateStartBody):
    ar = al.asset_root()
    if not ar:
        ar = ahu.DEFAULT_AB_DIR
    if al.client_platform() != "Android" and ar != ahu.DEFAULT_AB_DIR:
        raise HTTPException(400, "Hot-Update sync is only applicable to Android APK / AB folders.")
    if body.profile not in ahu.PROFILES:
        raise HTTPException(400, f"Unknown profile: {body.profile}")

    apk = al.apk_source_path() or ahu.find_latest_apk()
    apk_info = ahu.inspect_apk_package(apk)
    channel = apk_info.get("channel") or "bilibili"

    def _after_sync(_final: dict) -> None:
        al.invalidate_all_asset_indices()
        al.warm_bundle_index()

    started = ahu.GLOBAL_HOTUPDATE_JOB.start(
        ab_dir=ar,
        apk_path=apk,
        channel=channel,
        platform="Android",
        profile=body.profile,
        workers=max(1, min(body.workers, 24)),
        clean_stale=bool(body.clean_stale),
        on_complete=_after_sync,
    )
    return JSONResponse({"ok": True, "started": started, "job": ahu.GLOBAL_HOTUPDATE_JOB.status()})


@app.post("/api/hotupdate/cancel")
def api_hotupdate_cancel():
    cancelled = ahu.GLOBAL_HOTUPDATE_JOB.cancel()
    return JSONResponse({"ok": True, "cancelled": cancelled, "job": ahu.GLOBAL_HOTUPDATE_JOB.status()})


@app.post("/api/hotupdate/ondemand")
def api_hotupdate_ondemand(body: OnDemandBody):
    enabled = al.set_on_demand_enabled(body.enabled)
    return JSONResponse({"ok": True, "on_demand": enabled})


if __name__ == "__main__":
    import uvicorn

    from arknights_native import setup_logging

    setup_logging()
    uvicorn.run(app, host="127.0.0.1", port=8791)
