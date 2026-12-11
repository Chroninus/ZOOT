"""Add official album 5182 and its three tracks to the local catalog data."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

CID = "5182"
SONG_CIDS = ["880380", "953932", "306861"]
NEA_ALBUM_ID = 408807007


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write(path, obj):
    Path(path).write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


def find_props_span(html):
    marker = "g_initialProps = "
    start = html.find(marker)
    if start < 0:
        raise SystemExit("g_initialProps not found")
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
                    return brace, i + 1, json.loads(
                        html[brace:i + 1].replace(":undefined", ":null")
                    )
    raise SystemExit("unbalanced props")


album = read(DATA / "ms_albums" / f"{CID}.json")["data"]
songs = [read(DATA / "song_cache" / f"{c}.json")["data"] for c in SONG_CIDS]

# 1. songs.json
songs_doc = read(DATA / "songs.json")
song_list = songs_doc["data"]["list"]
have = {str(s["cid"]) for s in song_list}
for item in reversed(songs):
    if str(item["cid"]) not in have:
        song_list.insert(0, item)
write(DATA / "songs.json", songs_doc)
print("songs:", len(song_list))

# 2. music_initial_props.json
props = read(DATA / "music_initial_props.json")
album_list = props["music"]["albumList"]
album_list[:] = [a for a in album_list if str(a.get("cid")) != CID]
album_list.insert(0, album)
write(DATA / "music_initial_props.json", props)
print("props albums:", len(album_list))

# 3. data/pages/music.html SSR props
page = DATA / "pages" / "music.html"
html = page.read_text(encoding="utf-8")
start, end, doc = find_props_span(html)
al = doc["music"]["albumList"]
al[:] = [a for a in al if str(a.get("cid")) != CID]
al.insert(0, album)
html = html[:start] + json.dumps(doc, ensure_ascii=False) + html[end:]
page.write_text(html, encoding="utf-8")
print("page albums:", len(al))

# 4. NetEase mapping
nea = read(DATA / "nea" / "details" / f"{NEA_ALBUM_ID}.json")["album"]
tracks = {}
for s in nea.get("songs") or []:
    # Match by normalised title against the official song.
    key = None
    for off in songs:
        if (off.get("name") or "").strip().lower() == (s.get("name") or "").strip().lower():
            key = str(off["cid"])
            break
    if not key:
        continue
    tracks[key] = {
        "id": s.get("id"),
        "name": s.get("name"),
        "track": s.get("no"),
        "disc": "01",
        "artists": [a.get("name") for a in (s.get("artists") or [])],
        "dt": s.get("duration"),
    }
mapping = read(DATA / "nea_mapping.json")
mapping["albums"][CID] = {
    "nea_album_id": NEA_ALBUM_ID,
    "nea_name": nea.get("name"),
    "score": 1.0,
    "publishTime": nea.get("publishTime"),
    "picUrl": nea.get("picUrl"),
    "artists": [a.get("name") for a in (nea.get("artists") or [])],
    "tracks": tracks,
}
write(DATA / "nea_mapping.json", mapping)
print("mapping tracks:", len(tracks))
