"""Local media library: catalog, NetEase metadata, tagging and album packing."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
import unicodedata
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
CACHE = ROOT / "cache"
for sub in ("api", "covers", "audio", "tagged", "zips", "lyrics", "meta"):
    (CACHE / sub).mkdir(parents=True, exist_ok=True)

API_BASE = "https://monster-siren.hypergryph.com"
NEA_BASE = "https://interface.music.163.com"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": UA, "Referer": API_BASE + "/"})

MIME_BY_EXT = {
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
    ".webp": "image/webp", ".gif": "image/gif", ".bmp": "image/bmp",
}

# The official API still exposes the old Chinese artist label. Everything we
# show, tag or pack uses the English name instead.
# Source: https://music.163.com/#/artist/album?id=32540734
# NetEase lists the artist as "塞壬唱片-MSR" with the aliases "明日方舟" and
# "Arknights"; "Monster Siren Records" is its English name.
NEA_ARTIST_ID = 32540734
ARTIST_NAME = "Monster Siren Records"
ARTIST_ALIASES = {"塞壬唱片-MSR", "塞壬唱片MSR", "塞壬唱片", "明日方舟", "Arknights"}

# Bump when embedded metadata changes so stale files are rebuilt.
TAG_VERSION = 4
ZIP_VERSION = 4
COVER_VERSION = 2

# NetEase credits Chinese and Japanese contributors under their native names.
# The interface is English, so display their romanised stage names instead.
# Keys are matched after alias normalisation; values are the names we show.
ARTIST_TRANSLATIONS = {
    # Mixed Latin / CJK stage names: keep the Latin part.
    "ADÀI宋黛霆": "ADÀI",
    "AIYUE blessed : 理名": "AIYUE blessed : Rina",
    "CA红唐": "CA",
    "EUROPA木卫二": "EUROPA",
    "F.L.O.A.T (白羽）": "F.L.O.A.T",
    "MeLo_绿萝组": "MeLo",
    "Ruǐ蕊": "Rui",
    "Taiga乐队": "Taiga",
    "TerryZhong钟天利": "Terry Zhong",
    "VANTA万塔": "VANTA",
    "大五度Major_Fifth": "Major Fifth",
    "宗立Zongli": "Zongli",
    "星幂Elroy": "Elroy",
    "颜沐宸Ace": "Ace",
    "清源Kiyo": "Kiyo",
    "乃工 Milkman@WS Music": "Milkman@WS Music",
    # Japanese contributors.
    "タイナカ彩智": "Sachi Tainaka",
    "ユリカリパブリック": "Yurika Republic",
    "中迫酒菜": "Sakina Nakasako",
    "二宮愛": "Ai Ninomiya",
    "北村友香": "Yuka Kitamura",
    "原田夏樹": "Natsuki Harada",
    "原田萌喜": "Moeki Harada",
    "土屋裕一": "Yuichi Tsuchiya",
    "大和": "Yamato",
    "山川恵津子": "Etsuko Yamakawa",
    "工藤吉三": "Yoshimi Kudo",
    "平林佑人": "Yuto Hirabayashi",
    "松林凜": "Rin Matsubayashi",
    "林ゆうき": "Yuki Hayashi",
    "柳川和樹": "Kazuki Yanagawa",
    "椎名豪": "Go Shiina",
    "横山克": "Masaru Yokoyama",
    "櫻木咲子": "Sakiko Sakuragi",
    "永塚健登": "Kento Nagatsuka",
    "永島光": "Hikaru Nagashima",
    "浅見武男": "Takeo Asami",
    "澤田かおり": "Kaori Sawada",
    "真名辺あや": "Aya Manabe",
    "秋田真典": "Masanori Akita",
    "糸奇はな": "Hana Itoki",
    "藤井トシ": "Toshi Fujii",
    "辻原": "Tsujihara",
    "遠山明孝": "Akitaka Tohyama",
    "金子麻友美": "Mayumi Kaneko",
    "青木征洋": "Masahiro Aoki",
    # Chinese contributors.
    "一罐盐": "Yiguan Yan",
    "付小远": "Fu Xiaoyuan",
    "何美臻 (Min He)": "Min He",
    "刘伃芳": "Liu Yufang",
    "刘雯": "Liu Wen",
    "刘颖": "Liu Ying",
    "动点": "Dong Dian",
    "十音": "Shi Yin",
    "吴奕妤": "Wu Yiyu",
    "孟煜川": "Meng Yuchuan",
    "宋柏": "Song Bo",
    "封炫宇": "Feng Xuanyu",
    "左乙": "Zuo Yi",
    "张振坤": "Zhang Zhenkun",
    "张晶": "Zhang Jing",
    "拾贰 12": "Shi'er 12",
    "无糖宁宁子": "Ningningzi",
    "星团音乐": "Xingtuan Music",
    "星熊南巫": "Xingxiong Nanwu",
    "普阿山": "Pu Ashan",
    "李化禹": "Li Huayu",
    "李吉吉": "Li Jiji",
    "杨含奇": "Yang Hanqi",
    "杭州爱乐乐团": "Hangzhou Philharmonic Orchestra",
    "林昱": "Lin Yu",
    "桃子假象": "Peach Illusion",
    "橘猫烧鲷鱼": "Jumao Shaodiaoyu",
    "理名": "Rina",
    "留声音乐": "Liusheng Music",
    "祝文越": "Zhu Wenyue",
    "王令翔": "Wang Lingxiang",
    "肥宝": "Fei Bao",
    "蔡一琛": "Cai Yichen",
    "解伟苓": "Xie Weiling",
    "赵可": "Zhao Ke",
    "越": "Yue",
    "迪悗": "Di Man",
    "郭放东": "Guo Fangdong",
    "金小鱼": "Jin Xiaoyu",
    "陈珩": "Chen Heng",
    "陈雪燃": "Chen Xueran",
    "顾忠山": "Lawrence Ku",
    "靖": "Jing",
    "骅翎": "Hua Ling",
    "黎明鑫（阿火）": "Li Mingxin (Ahuo)",
    "黑金雨": "Hei Jinyu",
    "ヒグチアイ": "Ai Higuchi",
    "倉木麻衣": "Mai Kuraki",
}


def norm_artist(name) -> str:
    n = (name or "").strip()
    return ARTIST_NAME if n in ARTIST_ALIASES else n


def display_artist(name) -> str:
    """English name used by the interface (never used for embedded tags)."""
    n = norm_artist(name)
    return ARTIST_TRANSLATIONS.get(n, n)


def norm_artists(artists) -> list:
    if not artists:
        return [ARTIST_NAME]
    if isinstance(artists, str):
        artists = [artists]
    out = []
    for a in artists:
        n = norm_artist(a)
        if n and n not in out:
            out.append(n)
    return out or [ARTIST_NAME]


def display_artists(artists) -> list:
    """Normalise and romanise an artist list for on-screen display."""
    if not artists:
        return [ARTIST_NAME]
    if isinstance(artists, str):
        artists = [artists]
    out = []
    for a in artists:
        n = display_artist(a)
        if n and n not in out:
            out.append(n)
    return out or [ARTIST_NAME]


def album_display_artists(album: dict) -> list:
    """All contributors credited on an album, label first.

    The site only carries the label, while NetEase also lists the performers on
    the album.  Merge both for display so an album header reads
    ``Monster Siren Records, Nina Storey``.  Tagging keeps its own rules.
    """
    if not isinstance(album, dict):
        return []
    nea = album.get("nea") or {}
    out = []
    for name in list(album.get("artistes") or []) + list(nea.get("artists") or []):
        n = display_artist(name)
        if n and n not in out:
            out.append(n)
    return out


def song_display_artists(song: dict) -> list:
    """Per-track credits for the interface, not the whole album roster.

    Albums compile tracks by different contributors, so a song must show its
    own NetEase credits (e.g. ``Monster Siren Records, Go Shiina``) instead of
    inheriting every artist credited on the album.  NetEase sometimes repeats
    only the label at track level while crediting a single performer on the
    album; restore that performer so the line is not just the label.
    """
    if not isinstance(song, dict):
        return []
    nea = song.get("nea") or {}
    track = display_artists(nea.get("artists") or song.get("artists") or [])
    album = get_album(song.get("albumCid") or "")
    album_names = album_display_artists(album) if album else []
    if not album_names:
        return track
    performers = [n for n in album_names if n != ARTIST_NAME]
    title = song.get("name") or nea.get("name") or ""
    if (
        all(n == ARTIST_NAME for n in track)
        and len(performers) == 1
        and not re.search(r"instrumental|off\s*vocal|伴奏", title, re.I)
    ):
        return display_artists([ARTIST_NAME, performers[0]])
    return track


_title_translations = None
_title_overrides = None
_title_lock = threading.Lock()
TITLE_OVERRIDES = DATA / "song_title_overrides.json"


def _title_map() -> dict:
    global _title_translations
    if _title_translations is None:
        with _title_lock:
            if _title_translations is None:
                doc = _read_json(DATA / "song_title_translations.json", {}) or {}
                _title_translations = doc.get("translations") or {}
    return _title_translations


def custom_title_map() -> dict:
    """User-edited display titles, keyed by the original song name."""
    global _title_overrides
    if _title_overrides is None:
        with _title_lock:
            if _title_overrides is None:
                doc = _read_json(TITLE_OVERRIDES, {}) or {}
                _title_overrides = doc.get("titles") or {}
    return _title_overrides


def original_song_name(name) -> str:
    """Recover the raw title from an already-localised display name."""
    original = unicodedata.normalize("NFC", (name or "").strip())
    if not original:
        return original
    if original.endswith("]") and " [" in original:
        tail = original.rsplit(" [", 1)[1][:-1]
        if tail in _title_map() or tail in custom_title_map():
            return tail
    return original


def title_parts(name) -> dict:
    """Editable prefix, locked original suffix and the final display title."""
    original = original_song_name(name)
    if not original:
        return {"original": "", "prefix": "", "suffix": "", "display": ""}
    translated = custom_title_map().get(original) or _title_map().get(original)
    if not translated or translated == original:
        translated = ""
    suffix = f" [{original}]" if translated else ""
    return {
        "original": original,
        "prefix": translated or original,
        "suffix": suffix,
        "display": f"{translated or original}{suffix}",
    }


def display_song_name(name) -> str:
    """English translation with the original title in brackets.

    A user override wins over the generated translation. The bracketed tail is
    always derived from the untouched source title, so it can never be edited
    away. Filenames, tags and downloads still use the original title.
    """
    return title_parts(name)["display"]


def set_custom_song_title(name, title) -> str:
    """Persist a user-edited prefix and return the new display title."""
    global _title_overrides
    original = original_song_name(name)
    if not original:
        return ""
    value = unicodedata.normalize("NFC", (title or "").strip())
    # The trailing bracket is owned by the server.  Strip anything the user
    # typed there so it can never replace or duplicate the locked original.
    value = re.sub(r"\s*\[[^\]]*\]\s*$", "", value).strip()
    with _title_lock:
        overrides = dict(custom_title_map())
        if value and value != original:
            overrides[original] = value
        else:
            overrides.pop(original, None)
        _title_overrides = overrides
        TITLE_OVERRIDES.parent.mkdir(parents=True, exist_ok=True)
        tmp = TITLE_OVERRIDES.with_name(TITLE_OVERRIDES.name + ".tmp")
        tmp.write_text(
            json.dumps({"titles": dict(sorted(overrides.items()))}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        tmp.replace(TITLE_OVERRIDES)
    return display_song_name(original)


def zip_path(cid: str) -> Path:
    return CACHE / "zips" / f"{cid}.v{ZIP_VERSION}.zip"


_catalog = None
_catalog_lock = threading.Lock()
_album_locks = {}
_album_locks_lock = threading.Lock()
_lyric_lock = threading.Lock()


def _read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return default


def cache_key(url: str) -> str:
    return hashlib.sha256(url.encode()).hexdigest()[:32]


def image_mime(path_or_url: str) -> str:
    clean = path_or_url.split("?")[0].lower()
    for ext, mime in MIME_BY_EXT.items():
        if clean.endswith(ext):
            return mime
    return "image/jpeg"


def _ffmpeg() -> str:
    # A copy shipped inside the project keeps the app portable: drop ffmpeg.exe
    # (and its DLLs) into tools\ffmpeg\bin next to app.py.
    candidates = (
        os.environ.get("FFMPEG_PATH", ""),
        str(ROOT / "tools" / "ffmpeg" / "bin" / "ffmpeg.exe"),
        r"D:\Softwares\FFmpeg\bin\ffmpeg.exe",
        r"C:\ffmpeg\bin\ffmpeg.exe",
    )
    for p in candidates:
        if p and Path(p).exists():
            return p
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    return "ffmpeg"


def _run_ffmpeg(cmd, timeout: int):
    """Run ffmpeg without flashing a console window under pythonw.exe."""
    kwargs = {
        "check": True,
        "timeout": timeout,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        info = subprocess.STARTUPINFO()
        info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        info.wShowWindow = subprocess.SW_HIDE
        kwargs["startupinfo"] = info
    subprocess.run(cmd, **kwargs)


def _ms_album_detail(cid: str) -> dict:
    fp = DATA / "ms_albums" / f"{cid}.json"
    doc = _read_json(fp)
    if not doc:
        url = f"{API_BASE}/api/album/{cid}/detail"
        r = SESSION.get(url, timeout=40)
        r.raise_for_status()
        doc = r.json()
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    return doc.get("data") or {}


def get_song_official(cid: str, refresh: bool = False) -> dict:
    fp = DATA / "song_cache" / f"{cid}.json"
    doc = None if refresh else _read_json(fp)
    if not doc:
        url = f"{API_BASE}/api/song/{cid}"
        r = SESSION.get(url, timeout=40)
        r.raise_for_status()
        doc = r.json()
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    return doc.get("data") or {}


def get_catalog():
    global _catalog
    if _catalog is not None:
        return _catalog
    with _catalog_lock:
        if _catalog is not None:
            return _catalog
        props = _read_json(DATA / "music_initial_props.json", {}) or {}
        albums = ((props.get("music") or {}).get("albumList")) or []
        songs_doc = _read_json(DATA / "songs.json", {}) or {}
        songs = (((songs_doc.get("data") or {}).get("list")) or [])
        mapping = _read_json(DATA / "nea_mapping.json", {}) or {}
        amap = mapping.get("albums") or {}

        album_by_cid = {}
        for a in albums:
            cid = str(a.get("cid"))
            mp = amap.get(cid) or {}
            detail = _ms_album_detail(cid) if (DATA / "ms_albums" / f"{cid}.json").exists() else {}
            nea_artists = norm_artists(mp.get("artists")) if mp.get("artists") else None
            if not nea_artists and mp.get("nea_album_id"):
                nd = _read_json(DATA / "nea" / "details" / f"{mp['nea_album_id']}.json", {}) or {}
                nea_artists = norm_artists(
                    [x.get("name") for x in ((nd.get("album") or {}).get("artists") or [])]
                )
            album_by_cid[cid] = {
                "cid": cid,
                "name": a.get("name") or detail.get("name") or "",
                "coverUrl": a.get("coverUrl") or detail.get("coverUrl") or "",
                "coverDeUrl": detail.get("coverDeUrl") or "",
                "artistes": norm_artists(a.get("artistes") or detail.get("artistes") or []),
                "intro": detail.get("intro") or "",
                "belong": detail.get("belong") or "",
                "nea": {
                    "albumId": mp.get("nea_album_id"),
                    "name": mp.get("nea_name"),
                    "picUrl": mp.get("picUrl"),
                    "publishTime": mp.get("publishTime"),
                    "score": mp.get("score"),
                    "artists": nea_artists,
                    "url": f"https://music.163.com/#/album?id={mp['nea_album_id']}" if mp.get("nea_album_id") else None,
                } if mp.get("nea_album_id") else None,
                "songs": [],
            }

        song_by_cid = {}
        for s in songs:
            cid = str(s.get("cid"))
            acid = str(s.get("albumCid"))
            am = amap.get(acid) or {}
            tr = (am.get("tracks") or {}).get(cid)
            item = {
                "cid": cid,
                "name": s.get("name") or (tr or {}).get("name") or "",
                "albumCid": acid,
                "artists": norm_artists(s.get("artists") or (tr or {}).get("artists") or []),
                "nea": {
                    "songId": tr.get("id"),
                    "name": tr.get("name"),
                    "track": tr.get("track"),
                    "disc": tr.get("disc"),
                    "artists": norm_artists(tr.get("artists")) if tr.get("artists") else None,
                    "duration": tr.get("dt"),
                    "url": f"https://music.163.com/#/song?id={tr['id']}" if tr.get("id") else None,
                } if tr else None,
            }
            song_by_cid[cid] = item
            if acid in album_by_cid:
                album_by_cid[acid]["songs"].append(item)

        # Use the official album detail ordering when it differs.
        for acid, al in album_by_cid.items():
            detail = _read_json(DATA / "ms_albums" / f"{acid}.json", {}) or {}
            order = [str(x.get("cid")) for x in ((detail.get("data") or {}).get("songs") or [])]
            if order:
                rank = {c: i for i, c in enumerate(order)}
                al["songs"].sort(key=lambda x: rank.get(x["cid"], 9999))
            al["songCount"] = len(al["songs"])

        _catalog = {
            "albums": sorted(album_by_cid.values(), key=lambda x: list(album_by_cid).index(x["cid"])),
            "songs": list(song_by_cid.values()),
            "stats": {
                "albums": len(album_by_cid),
                "matchedAlbums": sum(1 for a in album_by_cid.values() if a["nea"]),
                "songs": len(song_by_cid),
                "matchedSongs": sum(1 for s in song_by_cid.values() if s["nea"]),
            },
        }
        return _catalog


def get_album(cid: str):
    cat = get_catalog()
    for a in cat["albums"]:
        if a["cid"] == str(cid):
            return a
    return None


def get_song(cid: str):
    cat = get_catalog()
    for s in cat["songs"]:
        if s["cid"] == str(cid):
            return s
    return None


def _sniff_mime(data: bytes) -> str:
    if data.startswith(b"\x89PNG"):
        return "image/png"
    if data.startswith(b"\xff\xd8"):
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    return "image/jpeg"


def _cover_bytes(url: str):
    """Return (bytes, mime). Covers are normalised to a reasonably sized JPEG."""
    if not url:
        return None, None
    key = cache_key(url)
    out = CACHE / "covers" / f"{key}.cover.v{COVER_VERSION}.jpg"
    if out.exists() and out.stat().st_size > 512:
        return out.read_bytes(), "image/jpeg"
    ext = Path(url.split("?")[0]).suffix.lower() or ".jpg"
    src = CACHE / "covers" / (key + ext)
    if not src.exists():
        try:
            r = SESSION.get(url, timeout=40, headers={"Referer": "https://monster-siren.hypergryph.com/"})
            r.raise_for_status()
            src.write_bytes(r.content)
        except Exception:
            return None, None
    tmp = out.with_suffix(".part.jpg")
    # Match the reference album art: square 500x500 JPEG used both as the
    # folder cover and as the embedded FLAC picture.
    cmd = [
        _ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
        "-i", str(src),
        "-vf",
        "scale=500:500:force_original_aspect_ratio=decrease,"
        "pad=500:500:(ow-iw)/2:(oh-ih)/2:color=black",
        "-q:v", "3", "-frames:v", "1", str(tmp),
    ]
    try:
        _run_ffmpeg(cmd, timeout=120)
        tmp.replace(out)
        return out.read_bytes(), "image/jpeg"
    except Exception:
        tmp.unlink(missing_ok=True)
        try:
            data = src.read_bytes()
            return data, _sniff_mime(data)
        except Exception:
            return None, None


def _fetch_lyric(song: dict):
    nea = song.get("nea") or {}
    sid = nea.get("songId")
    if not sid:
        return None
    fp = CACHE / "lyrics" / f"{sid}.json"
    if fp.exists():
        return _read_json(fp, {})
    with _lyric_lock:
        if fp.exists():
            return _read_json(fp, {})
        try:
            r = SESSION.get(
                f"https://music.163.com/api/song/lyric?id={sid}&lv=1&kv=1&tv=-1",
                timeout=40,
                headers={"Referer": "https://music.163.com/"},
            )
            r.raise_for_status()
            doc = r.json()
        except Exception:
            doc = {}
        fp.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        return doc


def _parse_lrc(text: str):
    out = []
    for line in (text or "").splitlines():
        m = re.match(r"\[(\d+):(\d+(?:\.\d+)?)\](.*)", line)
        if m:
            ts = int(m.group(1)) * 60 + float(m.group(2))
            txt = m.group(3).strip()
            out.append((ts, txt))
    return out


KANA_RE = re.compile(r"[\u3040-\u30ff\u31f0-\u31ff]")
CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")


def is_chinese_line(text: str) -> bool:
    """True when this lyric line is Chinese, not Japanese/English/Russian.

    NetEase attaches a Chinese translation to almost every release, which is
    useful under Chinese lines but reads as noise under English, Japanese or
    Russian ones.  Deciding per line also handles bilingual songs; kana rules
    out Japanese, and a line with no ideographs is not Chinese.
    """
    text = (text or "").strip()
    if not text or KANA_RE.search(text):
        return False
    return bool(CJK_RE.search(text))


_romaniser = None


def _romaniser_engine():
    """cutlet gives the best word segmentation; pykakasi is the fallback.

    Romanisation is optional: without either package Japanese lines are shown
    exactly as written instead of failing the lyric request.
    """
    global _romaniser
    if _romaniser is not None:
        return _romaniser or None
    try:
        import cutlet
    except Exception:
        try:
            import pykakasi
        except ImportError:
            _romaniser = False
        else:
            _romaniser = pykakasi.kakasi()
    else:
        _romaniser = cutlet.Cutlet()
    return _romaniser or None


def to_romaji(text: str) -> str:
    """Romanise Japanese text; anything without kana is returned unchanged."""
    text = text or ""
    if not KANA_RE.search(text):
        return text
    engine = _romaniser_engine()
    if not engine:
        return text
    # cutlet reads ASCII numerals digit by digit ("2人" -> "2nin"); the kanji
    # forms carry the irregular reading ("二人" -> "futari").
    text = (
        text.replace("1人", "一人")
        .replace("2人", "二人")
        .replace("1つ", "一つ")
        .replace("2つ", "二つ")
    )
    try:
        if hasattr(engine, "romaji"):
            romanised = engine.romaji(text, capitalize=False)
        else:
            words = []
            for item in engine.convert(text):
                word = (item.get("hepburn") or item.get("orig") or "").strip()
                if word:
                    words.append(word)
            romanised = " ".join(words)
    except Exception:
        return text
    romanised = re.sub(r"\s+", " ", romanised or "").strip()
    romanised = re.sub(r"\s+([,.;:!?)\]])", r"\1", romanised)
    romanised = re.sub(r"([(\[])\s+", r"\1", romanised)
    return romanised or text


def _capitalize_line(text: str) -> str:
    """Upper-case the first letter of a lyric row, skipping leading punctuation."""
    text = (text or "").strip()
    for i, ch in enumerate(text):
        if ch.isalpha():
            if ch.islower():
                return text[:i] + ch.upper() + text[i + 1 :]
            return text
    return text


def lyric_display_line(text: str) -> str:
    """The line to show: romaji for Japanese, otherwise the original text."""
    text = (text or "").strip()
    if KANA_RE.search(text):
        text = to_romaji(text)
    return _capitalize_line(text)


# NetEase lyric files start with credit rows such as "作词 : ...".  They are
# metadata, not lyrics, and their Chinese labels cannot be romanised.
CREDIT_LABELS = {
    "作词", "作曲", "编曲", "制作人", "制作", "监制", "出品", "发行", "企划",
    "统筹", "吉他", "贝斯", "鼓", "键盘", "钢琴", "弦乐", "人声", "和声",
    "混音", "混音师", "母带", "母带工程师", "录音", "录音师", "演唱", "原唱",
    "词", "曲",
}
CREDIT_SPLIT_RE = re.compile(r"[:：]")


def is_credit_line(text: str) -> bool:
    text = (text or "").strip()
    if not text:
        return False
    head = CREDIT_SPLIT_RE.split(text, 1)
    if len(head) != 2:
        return False
    return head[0].strip() in CREDIT_LABELS


def merge_lyric_lines(original, translated) -> str:
    """Timed LRC for display.

    Credit rows are dropped, Japanese lines are romanised without the NetEase
    Chinese translation, Chinese lines keep that translation, and every other
    language is left alone with no translation line underneath.
    """
    merged = []
    for ts, txt in original:
        if is_credit_line(txt):
            continue
        stamp = f"[{int(ts)//60:02d}:{ts%60:05.2f}]"
        shown = lyric_display_line(txt)
        merged.append(stamp + shown)
        if shown != (txt or "").strip():
            continue
        if not is_chinese_line(txt):
            continue
        tr = translated.get(ts)
        if tr and tr != txt:
            merged.append(stamp + _capitalize_line(tr))
    return "\n".join(merged)


def merged_lyrics(song: dict):
    doc = _fetch_lyric(song) or {}
    lrc = (doc.get("lrc") or {}).get("lyric") or ""
    tlrc = (doc.get("tlyric") or {}).get("lyric") or ""
    original = _parse_lrc(lrc)
    translated = dict(_parse_lrc(tlrc))
    if not original:
        return "", "", ""
    return lrc, tlrc, merge_lyric_lines(original, translated)


def official_lyric_url(song: dict) -> str:
    """The site's own LRC URL, from the catalog entry or the official API."""
    url = (song.get("lyricUrl") or "").strip()
    if url.startswith(("http://", "https://")):
        return url
    cid = song.get("cid")
    if not cid:
        return ""
    try:
        doc = get_song_official(str(cid))
    except Exception:
        return ""
    return (doc.get("lyricUrl") or "").strip()


def site_lyric(song: dict) -> str:
    """Fetch and cache the site's LRC (CDN rejects hotlinks without a referer)."""
    url = official_lyric_url(song)
    if not url:
        return ""
    fp = CACHE / "lyrics" / f"site_{cache_key(url)}.lrc"
    if fp.exists():
        try:
            return fp.read_text(encoding="utf-8")
        except OSError:
            return ""
    with _lyric_lock:
        if fp.exists():
            try:
                return fp.read_text(encoding="utf-8")
            except OSError:
                return ""
        try:
            r = SESSION.get(url, timeout=30)
            if r.status_code != 200:
                return ""
            text = r.text
            if not text.strip():
                return ""
            fp.write_text(text, encoding="utf-8")
            return text
        except Exception:
            return ""


def _format_plain_lyric(text: str) -> str:
    """Apply the display policy to an untimed lyric file."""
    out = []
    for line in (text or "").splitlines():
        line = line.strip()
        if not line or is_credit_line(line):
            continue
        out.append(lyric_display_line(line))
    return "\n".join(out)


def display_lyric(song: dict) -> str:
    """Best lyrics for the player, in the one consistent display format.

    The site's own LRC is preferred, but it still contains credit rows and
    untransliterated Japanese.  Run it through the same policy as the NetEase
    lyrics so both the site player and the now-playing dock show romaji for
    Japanese and never show a Chinese translation under another language.
    """
    text = site_lyric(song)
    if text.strip():
        rows = _parse_lrc(text)
        if rows:
            return merge_lyric_lines(rows, {})
        return _format_plain_lyric(text)
    try:
        _, _, merged = merged_lyrics(song)
    except Exception:
        merged = ""
    return merged or ""



def _year(ts):
    if not ts:
        return ""
    try:
        return str(datetime.fromtimestamp(ts / 1000, timezone(timedelta(hours=8))).year)
    except Exception:
        return ""


def _date(ts):
    if not ts:
        return ""
    try:
        return datetime.fromtimestamp(ts / 1000, timezone(timedelta(hours=8))).strftime("%Y-%m-%d")
    except Exception:
        return ""


def song_metadata(song: dict):
    album = get_album(song.get("albumCid")) or {}
    nea = song.get("nea") or {}
    anea = album.get("nea") or {}
    official_url = f"{API_BASE}/music/{song['cid']}"
    nea_song_url = f"https://music.163.com/#/song?id={nea['songId']}" if nea.get("songId") else ""
    nea_album_url = anea.get("url") or ""
    title = nea.get("name") or song.get("name") or ""
    album_name = anea.get("name") or album.get("name") or ""
    cover_url = anea.get("picUrl") or album.get("coverUrl") or ""

    # NetEase lists the performers on the album (the "contributing artists")
    # while each track often only repeats the label.  Merge both so a song is
    # tagged with the full credits, e.g. "Monster Siren Records, Nina Storey".
    # Instrumental cuts have no vocalist, so they keep only their own credits
    # (usually just the label) instead of inheriting the album's singer.
    album_artists = norm_artists(anea.get("artists") or album.get("artistes"))
    track_artists = norm_artists(nea.get("artists") or song.get("artists") or [])
    artists = []
    if re.search(r"instrumental|off\s*vocal|伴奏", title, re.I):
        artists = list(track_artists)
    else:
        for name in list(album_artists) + list(track_artists):
            if name and name not in artists:
                artists.append(name)
    if ARTIST_NAME in artists:
        artists.remove(ARTIST_NAME)
        artists.insert(0, ARTIST_NAME)
    artists = artists or [ARTIST_NAME]

    return {
        "title": title,
        "artists": artists,
        "album": album_name,
        "album_artists": norm_artists(album.get("artistes")),
        "composer": ARTIST_NAME,
        "track": nea.get("track") or 0,
        "disc": nea.get("disc") or "01",
        "total": album.get("songCount") or len(album.get("songs") or []),
        "year": _year(anea.get("publishTime")),
        "date": _date(anea.get("publishTime")),
        "cover_url": cover_url,
        "official_url": official_url,
        "nea_song_url": nea_song_url,
        "nea_album_url": nea_album_url,
        "nea_song_id": nea.get("songId"),
        "nea_album_id": anea.get("albumId"),
        "intro": album.get("intro") or "",
        "cid": song["cid"],
        "album_cid": song.get("albumCid"),
    }


def safe_filename(name: str, max_len=120) -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name or "")
    name = re.sub(r"\s+", " ", name).strip(" .")
    return (name[:max_len] or "untitled").rstrip(" .")


def _transcode(cid: str, ext: str, codec_args: list, timeout: int):
    """Fetch the official audio and encode it, refreshing expired signed URLs."""
    out = CACHE / "audio" / f"{cid}.{ext}"
    if out.exists() and out.stat().st_size > 1024:
        return out
    data = get_song_official(cid)
    for attempt in (0, 1):
        src = (data or {}).get("sourceUrl")
        if src:
            tmp = CACHE / "audio" / f"{cid}.part.{ext}"
            cmd = [
                _ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
                "-i", src, "-vn", *codec_args, str(tmp),
            ]
            try:
                _run_ffmpeg(cmd, timeout=timeout)
                tmp.replace(out)
                return out
            except Exception:
                tmp.unlink(missing_ok=True)
        if attempt == 0:
            # Cached song JSON can contain an expired signed CDN URL.
            data = get_song_official(cid, refresh=True)
    return None


def ensure_mp3(cid: str):
    """Convert official WAV to a cached 320k MP3 for browser playback."""
    return _transcode(
        cid, "mp3",
        ["-codec:a", "libmp3lame", "-b:a", "320k", "-id3v2_version", "3"],
        900,
    )


def ensure_flac(cid: str):
    """Losslessly convert the official 24-bit WAV to a cached 24-bit FLAC."""
    return _transcode(
        cid, "flac",
        ["-codec:a", "flac", "-compression_level", "8", "-sample_fmt", "s32"],
        1800,
    )


def _tagged_artist_is_current(path: Path) -> bool:
    """Return True when an existing FLAC already carries the English artist."""
    try:
        from mutagen.flac import FLAC

        audio = FLAC(str(path))
        values = list(audio.get("artist") or []) + list(audio.get("albumartist") or [])
        values = [str(v).strip() for v in values if str(v).strip()]
        if not values:
            return False
        return not any(v in ARTIST_ALIASES for v in values)
    except Exception:
        return False


def ensure_tagged(cid: str):
    """Build a 24-bit FLAC download tagged with NetEase metadata and cover art."""
    from mutagen.flac import FLAC, Picture

    base = ensure_flac(cid)
    if not base:
        return None
    out = CACHE / "tagged" / f"{cid}.flac"
    stamp = CACHE / "tagged" / f"{cid}.v{TAG_VERSION}"
    if out.exists() and out.stat().st_size > 1024 and out.stat().st_mtime >= base.stat().st_mtime:
        # Regenerate old files that embedded an oversized cover (>3 MB) and
        # anything tagged by an older TAG_VERSION.
        if out.stat().st_size <= base.stat().st_size + 3_000_000 and stamp.exists():
            if stamp.read_text(encoding="ascii", errors="ignore").strip() != str(TAG_VERSION):
                stamp.write_text(str(TAG_VERSION), encoding="ascii")
            return out
    song = get_song(cid)
    if not song:
        return base
    meta = song_metadata(song)
    lrc, tlrc, merged = merged_lyrics(song)
    cover, mime = _cover_bytes(meta["cover_url"])

    tmp = CACHE / "tagged" / f"{cid}.part.flac"
    shutil.copy2(base, tmp)
    try:
        audio = FLAC(str(tmp))
        audio.clear()
        audio["TITLE"] = meta["title"]
        audio["ARTIST"] = ", ".join(meta["artists"])
        audio["ALBUM"] = meta["album"]
        audio["ALBUMARTIST"] = ", ".join(meta["album_artists"])
        audio["COMPOSER"] = meta["composer"]
        if meta["track"]:
            audio["TRACKNUMBER"] = str(meta["track"])
            audio["TRACKTOTAL"] = str(meta["total"])
            audio["TOTALTRACKS"] = str(meta["total"])
        audio["DISCNUMBER"] = str(meta["disc"])
        if meta["date"]:
            audio["DATE"] = meta["date"]
        elif meta["year"]:
            audio["DATE"] = meta["year"]
        audio["GENRE"] = ["Game Soundtrack"]
        audio["COMMENT"] = (
            f"{meta['intro']}\n\n"
            f"Monster Siren: {meta['official_url']}\n"
            f"NetEase: {meta['nea_song_url'] or 'not matched'}"
        ).strip()
        if meta["official_url"]:
            audio["WEBSITE"] = meta["official_url"]
        pairs = [
            ("MONSTER_SIREN_CID", meta["cid"]),
            ("MONSTER_SIREN_ALBUM_CID", meta["album_cid"] or ""),
            ("MONSTER_SIREN_URL", meta["official_url"]),
            ("NETEASE_SONG_ID", str(meta["nea_song_id"] or "")),
            ("NETEASE_ALBUM_ID", str(meta["nea_album_id"] or "")),
            ("NETEASE_SONG_URL", meta["nea_song_url"]),
            ("NETEASE_ALBUM_URL", meta["nea_album_url"]),
            ("RELEASE_DATE", meta["date"]),
            ("ENCODED_BY", "Monster Siren local downloader"),
        ]
        for key, text in pairs:
            if text:
                audio[key] = text
        if merged:
            audio["LYRICS"] = merged
            audio["UNSYNCEDLYRICS"] = merged
        if cover:
            pic = Picture()
            pic.type = 3
            pic.mime = mime
            pic.desc = ""
            pic.width = 500
            pic.height = 500
            pic.depth = 24
            pic.data = cover
            audio.add_picture(pic)
        audio.save()
        tmp.replace(out)
        stamp.write_text(str(TAG_VERSION), encoding="ascii")
        return out
    except Exception:
        tmp.unlink(missing_ok=True)
        return base


def _album_lock(cid: str):
    with _album_locks_lock:
        lock = _album_locks.get(cid)
        if lock is None:
            lock = _album_locks[cid] = threading.Lock()
        return lock


def album_zip(cid: str, progress=None):
    album = get_album(cid)
    if not album:
        return None
    out = zip_path(cid)
    if out.exists() and out.stat().st_size > 1024:
        if progress:
            progress(1, 1, "cached")
        return out
    with _album_lock(cid):
        if out.exists() and out.stat().st_size > 1024:
            if progress:
                progress(1, 1, "cached")
            return out
        work = CACHE / "zips" / f"{cid}.work"
        if work.exists():
            shutil.rmtree(work, ignore_errors=True)
        work.mkdir(parents=True, exist_ok=True)
        try:
            songs = album.get("songs") or []
            album_name = safe_filename(album.get("name") or "Album")
            album_dir = work / album_name
            album_dir.mkdir(parents=True, exist_ok=True)
            entries = []
            used_stems = set()
            total = len(songs)
            if progress:
                progress(0, total, "preparing")
            for i, s in enumerate(songs, 1):
                if progress:
                    progress(i - 1, total, s.get("name") or s["cid"])
                flac = ensure_tagged(s["cid"])
                if not flac:
                    continue
                meta = song_metadata(s)
                track = meta["track"] or i
                stem = safe_filename(f"{track}. {meta['title']}")
                if stem in used_stems:
                    stem = safe_filename(f"{track}. {meta['title']} ({i})")
                used_stems.add(stem)
                shutil.copy2(flac, album_dir / (stem + ".flac"))
                entries.append((s, meta, stem))
            if progress:
                progress(total, total, "packing")

            cover, cmime = _cover_bytes((album.get("nea") or {}).get("picUrl") or album.get("coverUrl") or "")
            cover_name = None
            if cover:
                ext = ".png" if "png" in (cmime or "") else ".jpg"
                cover_name = album_name + ext
                (album_dir / cover_name).write_bytes(cover)

            for s, meta, stem in entries:
                lrc, tlrc, merged = merged_lyrics(s)
                if lrc:
                    (album_dir / (stem + ".lrc")).write_text(lrc, encoding="utf-8")

            tmp_zip = CACHE / "zips" / f"{cid}.part.zip"
            with zipfile.ZipFile(tmp_zip, "w", zipfile.ZIP_STORED) as z:
                for f in sorted(album_dir.iterdir(), key=lambda p: p.name.lower()):
                    if f.is_file():
                        # Keep the album folder at the top level so extracting
                        # the ZIP produces the same layout as a music library:
                        # <Album>/1. Title.flac, 1. Title.lrc, <Album>.jpg
                        arcname = f"{album_name}/{f.name}"
                        # FLAC is already compressed; only deflate text files.
                        if f.suffix.lower() == ".flac":
                            z.write(f, arcname, compress_type=zipfile.ZIP_STORED)
                        else:
                            z.write(f, arcname, compress_type=zipfile.ZIP_DEFLATED)
            tmp_zip.replace(out)
            shutil.rmtree(work, ignore_errors=True)
            return out
        except Exception:
            shutil.rmtree(work, ignore_errors=True)
            (CACHE / "zips" / f"{cid}.part.zip").unlink(missing_ok=True)
            return None
