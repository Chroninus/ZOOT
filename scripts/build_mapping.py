"""Build a mapping between Monster Siren albums/songs and NetEase Music.

Run once (and again whenever new albums are published):
    python scripts/build_mapping.py

Outputs:
    data/nea/details/{album_id}.json   cached NetEase album payloads
    data/nea_mapping.json              Monster Siren cid -> NetEase ids
"""
import concurrent.futures as cf
import json
import re
import sys
import time
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

import requests

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
NEA = DATA / "nea" / "details"
NEA.mkdir(parents=True, exist_ok=True)

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": UA, "Referer": "https://music.163.com/"})

ARTIST_ID = 32540734
INTERFACE = "https://interface.music.163.com"


def get_json(url, tries=3):
    last = None
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=40)
            r.raise_for_status()
            return r.json()
        except Exception as e:  # network hiccup
            last = e
            time.sleep(1.0 + i)
    raise last


def load(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "").lower()
    s = s.replace("&", "and")
    s = re.sub(r"\(.*?\)|\[.*?\]|【.*?】|（.*?）|\{.*?\}", "", s)
    s = re.sub(r"original\s*soundtrack|soundtrack|\bost\b|原声带|原声音乐|原声|专辑", "", s)
    s = re.sub(r"[\s\-_·•.,，。!！?？:：;；'\"“”‘’/\\|+&~`@#$%^*=<>—–]", "", s)
    return s


def similarity(a: str, b: str) -> float:
    a, b = norm(a), norm(b)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if a.startswith(b) or b.startswith(a):
        return 0.96
    return SequenceMatcher(None, a, b).ratio()


def fetch_ms_album(cid: str):
    d = DATA / "ms_albums"
    d.mkdir(parents=True, exist_ok=True)
    fp = d / f"{cid}.json"
    if fp.exists() and fp.stat().st_size > 100:
        try:
            return cid, json.loads(fp.read_text(encoding="utf-8"))
        except Exception:
            pass
    url = f"https://monster-siren.hypergryph.com/api/album/{cid}/detail"
    data = get_json(url)
    fp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return cid, data


def fetch_nea_list():
    albums = []
    offset = 0
    while True:
        d = get_json(f"{INTERFACE}/api/artist/albums/{ARTIST_ID}?limit=100&offset={offset}")
        page = d.get("hotAlbums") or []
        albums.extend(page)
        if not d.get("more") or not page:
            break
        offset += len(page)
    # de-dupe
    seen, out = set(), []
    for a in albums:
        if a["id"] not in seen:
            seen.add(a["id"])
            out.append(a)
    return out


def fetch_nea_detail(album_id: int):
    fp = NEA / f"{album_id}.json"
    if fp.exists() and fp.stat().st_size > 100:
        try:
            return album_id, json.loads(fp.read_text(encoding="utf-8"))
        except Exception:
            pass
    d = get_json(f"{INTERFACE}/api/album/{album_id}")
    fp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    return album_id, d


def main():
    props = load("data/music_initial_props.json")
    ms_albums = props["music"]["albumList"]
    songs_doc = load("data/songs.json")
    ms_songs = songs_doc["data"]["list"]
    print(f"Monster Siren: {len(ms_albums)} albums, {len(ms_songs)} songs")

    print("Fetching Monster Siren album details...")
    with cf.ThreadPoolExecutor(max_workers=8) as ex:
        ms_details = dict(ex.map(fetch_ms_album, [a["cid"] for a in ms_albums]))
    print("  got", len(ms_details))

    print("Fetching NetEase album list...")
    nea_albums = fetch_nea_list()
    print("  got", len(nea_albums))

    print("Fetching NetEase album details (cached)...")
    with cf.ThreadPoolExecutor(max_workers=6) as ex:
        nea_details = dict(ex.map(fetch_nea_detail, [a["id"] for a in nea_albums]))
    ok = sum(1 for v in nea_details.values() if v.get("code") == 200 and v.get("album"))
    print("  usable", ok)

    # Index by normalized name; prefer exact matches.
    nea_by_norm = {}
    for a in nea_albums:
        nea_by_norm.setdefault(norm(a["name"]), []).append(a)

    overrides = {}
    ov_path = DATA / "nea_overrides.json"
    if ov_path.exists():
        overrides = json.loads(ov_path.read_text(encoding="utf-8"))

    used = set()
    mapping = {"albums": {}, "unmatched": []}
    for a in ms_albums:
        cid = a["cid"]
        chosen = None
        score = 0.0
        if cid in overrides:
            chosen = next((x for x in nea_albums if x["id"] == overrides[cid]), None)
            score = 1.0
        if not chosen:
            exact = nea_by_norm.get(norm(a["name"]))
            if exact:
                # Duplicate NetEase releases share a normalized name (for
                # example "Fleeting Wish" and "Fleeting Wish (Monster Siren
                # Records)").  Prefer the newest release, then the closest
                # name, so re-releases win over older uploads.
                chosen = max(
                    exact,
                    key=lambda x: (
                        x.get("publishTime") or 0,
                        similarity(a["name"], x["name"]),
                        -len(x["name"]),
                    ),
                )
                score = 1.0
        if not chosen:
            best = max(
                nea_albums,
                key=lambda x: (
                    similarity(a["name"], x["name"]),
                    x.get("publishTime") or 0,
                ),
            )
            best_score = similarity(a["name"], best["name"])
            if best_score >= 0.82 and (best["id"] not in used or best_score >= 0.98):
                chosen = best
                score = best_score
        if not chosen:
            mapping["unmatched"].append({"cid": cid, "name": a["name"]})
            continue

        used.add(chosen["id"])
        detail = nea_details.get(chosen["id"], {}).get("album") or {}
        nea_songs = detail.get("songs") or []
        ms_songs_album = (ms_details.get(cid) or {}).get("data", {}).get("songs") or []

        # Match songs by name first, then by position.
        pending = list(nea_songs)
        pair = {}
        for s in ms_songs_album:
            best = max(pending, key=lambda x: similarity(s["name"], x["name"]), default=None)
            if best and similarity(s["name"], best["name"]) >= 0.9:
                pair[s["cid"]] = best
                pending.remove(best)
        for s in ms_songs_album:
            if s["cid"] in pair or not pending:
                continue
            pair[s["cid"]] = pending.pop(0)

        tracks = {}
        for s in ms_songs_album:
            n = pair.get(s["cid"])
            if not n:
                continue
            tracks[s["cid"]] = {
                "id": n["id"],
                "name": n.get("name") or s["name"],
                "track": n.get("no") or 0,
                "disc": n.get("cd") or "01",
                "artists": [x.get("name") for x in (n.get("ar") or n.get("artists") or []) if x.get("name")],
                "dt": n.get("dt") or n.get("duration") or 0,
            }

        mapping["albums"][cid] = {
            "nea_album_id": chosen["id"],
            "nea_name": chosen["name"],
            "score": round(score, 3),
            "publishTime": chosen.get("publishTime"),
            "picUrl": chosen.get("picUrl") or detail.get("picUrl"),
            # Album-level credits (the "contributing artists" shown by
            # NetEase); individual tracks often only repeat the label.
            "artists": [
                x.get("name")
                for x in (detail.get("artists") or chosen.get("artists") or [])
                if x.get("name")
            ],
            "tracks": tracks,
        }

    # Attach album names to songs for convenience.
    for s in ms_songs:
        am = mapping["albums"].get(s.get("albumCid"))
        s["_nea"] = (am or {}).get("tracks", {}).get(s["cid"])

    out = DATA / "nea_mapping.json"
    out.write_text(json.dumps(mapping, ensure_ascii=False, indent=1), encoding="utf-8")

    matched = len(mapping["albums"])
    track_total = sum(len(v["tracks"]) for v in mapping["albums"].values())
    print(f"Matched albums: {matched}/{len(ms_albums)}  tracks: {track_total}/{len(ms_songs)}")
    for u in mapping["unmatched"]:
        print("  unmatched:", u["cid"], u["name"])
    low = [(c, v["score"], v["nea_name"]) for c, v in mapping["albums"].items() if v["score"] < 0.98]
    for c, s, n in sorted(low, key=lambda x: x[1]):
        print(f"  fuzzy {c} {s:.2f} {next((x['name'] for x in ms_albums if x['cid']==c), '')} -> {n}")


if __name__ == "__main__":
    main()
