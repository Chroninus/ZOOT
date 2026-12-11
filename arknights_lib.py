"""Core support for the local Arknights asset viewer.

The Bilibili/CN client stores Unity bundles under
``Arknights_Data/StreamingAssets/AB/Windows``.  Since the 2.5 update some
blocks are compressed with an Arknights-specific LZ4 variant that UnityPy
calls "LZHAM"; :func:`_install_lz4ak` teaches UnityPy how to decode it.

Everything in this module is intentionally local-first.  The only network
traffic is the community game-data mirror used for operator/skill/activity
metadata, and those files are cached under ``cache/arknights``.
"""

from __future__ import annotations

import hashlib
import html as html_lib
import io
import json
import logging
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import threading
import time
import wave
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Optional

import requests

from zoot_paths import APP_ROOT, RESOURCE_ROOT

LOG = logging.getLogger("arknights")

# Writable state (cache, downloaded metadata, config) always lives next to the
# executable.  Read-only UI resources come from the PyInstaller bundle when
# frozen and from the source tree otherwise.
ROOT = APP_ROOT
CACHE = ROOT / "cache" / "arknights"
DATA_DIR = ROOT / "data"
CONFIG_PATH = ROOT / "arknights_config.json"
WEB_DIR = RESOURCE_ROOT / "web" / "arknights"

for _sub in ("gamedata", "art", "art/thumbs", "art/full", "art/tmp", "music", "music/tmp"):
    (CACHE / _sub).mkdir(parents=True, exist_ok=True)


def _seed_data_file(name: str) -> None:
    """Copy bundled defaults into the writable data folder on first run."""
    target = DATA_DIR / name
    source = RESOURCE_ROOT / "data" / name
    if target == source or target.exists() or not source.exists():
        return
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    except OSError:
        LOG.exception("failed to seed %s", name)


for _name in ("arknights_event_dates.json", "arknights_cg_events.json"):
    _seed_data_file(_name)

CN_TZ = timezone(timedelta(hours=8))

GAMEDATA_BASE = "https://raw.githubusercontent.com/Kengxxiao/ArknightsGameData/master/zh_CN/gamedata/excel"
GAMEDATA_FILES = {
    "character_table.json": f"{GAMEDATA_BASE}/character_table.json",
    "char_patch_table.json": f"{GAMEDATA_BASE}/char_patch_table.json",
    "skill_table.json": f"{GAMEDATA_BASE}/skill_table.json",
    "item_table.json": f"{GAMEDATA_BASE}/item_table.json",
    "skin_table.json": f"{GAMEDATA_BASE}/skin_table.json",
    "activity_table.json": f"{GAMEDATA_BASE}/activity_table.json",
    "range_table.json": f"{GAMEDATA_BASE}/range_table.json",
    "uniequip_table.json": f"{GAMEDATA_BASE}/uniequip_table.json",
    "battle_equip_table.json": f"{GAMEDATA_BASE}/battle_equip_table.json",
    "handbook_info_table.json": f"{GAMEDATA_BASE}/handbook_info_table.json",
    "handbook_team_table.json": f"{GAMEDATA_BASE}/handbook_team_table.json",
    "charword_table.json": f"{GAMEDATA_BASE}/charword_table.json",
}
# Optional supplementary tables (e.g., audio_data.json for accurate Boss OST mapping)
# that enrich metadata without blocking gamedata_ready() if offline.
OPTIONAL_GAMEDATA_FILES = {
    "audio_data.json": f"{GAMEDATA_BASE}/audio_data.json",
}
# English names/descriptions are layered over the CN tables.  The EN mirror
# can lag behind the CN client, so every lookup falls back to the CN entry.
EN_GAMEDATA_BASE = (
    "https://raw.githubusercontent.com/ArknightsAssets/ArknightsGamedata/master/en/gamedata/excel"
)
EN_GAMEDATA_FILES = {
    "character_table.json": f"{EN_GAMEDATA_BASE}/character_table.json",
    "char_patch_table.json": f"{EN_GAMEDATA_BASE}/char_patch_table.json",
    "skill_table.json": f"{EN_GAMEDATA_BASE}/skill_table.json",
    "item_table.json": f"{EN_GAMEDATA_BASE}/item_table.json",
    "skin_table.json": f"{EN_GAMEDATA_BASE}/skin_table.json",
    "activity_table.json": f"{EN_GAMEDATA_BASE}/activity_table.json",
    "range_table.json": f"{EN_GAMEDATA_BASE}/range_table.json",
    "uniequip_table.json": f"{EN_GAMEDATA_BASE}/uniequip_table.json",
    "battle_equip_table.json": f"{EN_GAMEDATA_BASE}/battle_equip_table.json",
    "handbook_info_table.json": f"{EN_GAMEDATA_BASE}/handbook_info_table.json",
    "handbook_team_table.json": f"{EN_GAMEDATA_BASE}/handbook_team_table.json",
    "charword_table.json": f"{EN_GAMEDATA_BASE}/charword_table.json",
}
RELEASEVER_URL = (
    "https://raw.githubusercontent.com/ArknightsAssets/releasever/master/releasever.json"
)

# Re-download community data after this many seconds unless forced.
GAMEDATA_MAX_AGE = 7 * 24 * 3600

KNOWN_GAME_DIRS = [
    Path(r"D:\A9GameDatacn\Arknights_Android\assets\AB\Android"),
    Path(r"D:\A9GameDatacn\Arknights_Android"),
    Path(r"E:\Games\Arknights bilibili\games\Arknights"),
    Path(r"D:\Games\Arknights bilibili\games\Arknights"),
    Path(r"C:\Games\Arknights bilibili\games\Arknights"),
    Path(r"C:\Program Files\Arknights"),
    Path(r"C:\Program Files (x86)\Arknights"),
    Path(r"D:\Program Files\Arknights"),
]

FFMPEG_CANDIDATES = (
    os.environ.get("FFMPEG_PATH", ""),
    str(RESOURCE_ROOT / "tools" / "ffmpeg" / "bin" / "ffmpeg.exe"),
    str(ROOT / "tools" / "ffmpeg" / "bin" / "ffmpeg.exe"),
    shutil.which("ffmpeg") or "",
    r"D:\Softwares\FFmpeg\bin\ffmpeg.exe",
    r"C:\ffmpeg\bin\ffmpeg.exe",
)


# ---------------------------------------------------------------------------
# Small utilities
# ---------------------------------------------------------------------------


def _read_json(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _write_json(path: Path, doc: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _atomic_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_bytes(data)
    tmp.replace(path)


def _sha1(*parts: Any) -> str:
    h = hashlib.sha1()
    for part in parts:
        h.update(str(part).encode("utf-8", "replace"))
        h.update(b"\0")
    return h.hexdigest()


def _mtime(path: Path) -> float:
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0


def _ffmpeg() -> Optional[str]:
    for candidate in FFMPEG_CANDIDATES:
        if candidate and Path(candidate).exists():
            return candidate
    found = shutil.which("ffmpeg")
    return found


def _fmt_date(ts: Optional[float]) -> str:
    if not ts:
        return ""
    try:
        return datetime.fromtimestamp(float(ts), CN_TZ).strftime("%Y-%m-%d")
    except (OSError, OverflowError, ValueError):
        return ""


def _fmt_datetime(ts: Optional[float]) -> str:
    if not ts:
        return ""
    try:
        return datetime.fromtimestamp(float(ts), CN_TZ).strftime("%Y-%m-%d %H:%M")
    except (OSError, OverflowError, ValueError):
        return ""


def _slug(text: str) -> str:
    text = re.sub(r"[^\w.#+\-]+", "_", text, flags=re.UNICODE).strip("_")
    return text or "item"


_CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
_CYRILLIC_RE = re.compile(r"[\u0400-\u04ff]")
_CYRILLIC_TO_LATIN = str.maketrans(
    {
        "А": "A", "Б": "B", "В": "V", "Г": "G", "Д": "D", "Е": "E", "Ё": "Yo",
        "Ж": "Zh", "З": "Z", "И": "I", "Й": "Y", "К": "K", "Л": "L", "М": "M",
        "Н": "N", "О": "O", "П": "P", "Р": "R", "С": "S", "Т": "T", "У": "U",
        "Ф": "F", "Х": "Kh", "Ц": "Ts", "Ч": "Ch", "Ш": "Sh", "Щ": "Shch",
        "Ъ": "", "Ы": "Y", "Ь": "", "Э": "E", "Ю": "Yu", "Я": "Ya",
        "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo",
        "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m",
        "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
        "ф": "f", "х": "kh", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "shch",
        "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
        "І": "I", "і": "i", "Ї": "Yi", "ї": "yi", "Є": "Ye", "є": "ye", "Ґ": "G", "ґ": "g",
    }
)


def _latinize_codename(value: str) -> str:
    """Romanize Cyrillic codenames such as ``Тоска`` → ``Toska``."""
    value = (value or "").strip()
    if not value or not _CYRILLIC_RE.search(value):
        return value
    return value.translate(_CYRILLIC_TO_LATIN)


def _english_display_name(en_name: str, appellation: str, zh_name: str) -> str:
    """Prefer the Global name, then the Latin/Cyrillic codename, then Chinese."""
    for candidate in (en_name, appellation):
        candidate = (candidate or "").strip()
        if candidate and not _CJK_RE.search(candidate):
            return _latinize_codename(candidate)
    return zh_name


# ---------------------------------------------------------------------------
# UnityPy Arknights LZ4 variant
# ---------------------------------------------------------------------------

_LZ4AK_INSTALLED = False
_LZ4AK_LOCK = threading.Lock()


def _install_lz4ak() -> None:
    """Patch UnityPy's LZHAM decompressor with Arknights' nibble-swapped LZ4.

    Arknights marks the blocks as LZHAM (flag 4), but the payload is actually
    LZ4 with the low/high nibbles of the token and the 16-bit offset byte
    order swapped.  UnityPy's stock implementation raises NotImplementedError.
    """

    global _LZ4AK_INSTALLED
    if _LZ4AK_INSTALLED:
        return
    with _LZ4AK_LOCK:
        if _LZ4AK_INSTALLED:
            return

        import lz4.block
        from UnityPy.enums import CompressionFlags
        from UnityPy.helpers import CompressionHelper

        def _read_extra_length(data: bytearray, pos: int, end: int) -> tuple[int, int]:
            total = 0
            while pos < end:
                value = data[pos]
                total += value
                pos += 1
                if value != 0xFF:
                    break
            return total, pos

        def decompress_lz4ak(compressed: bytes, uncompressed_size: int) -> bytes:
            data = bytearray(compressed)
            size = len(data)
            ip = 0
            op = 0
            while ip < size:
                literal_length = data[ip] & 0xF
                match_length = (data[ip] >> 4) & 0xF
                data[ip] = (literal_length << 4) | match_length
                ip += 1
                if literal_length == 0xF:
                    extra, ip = _read_extra_length(data, ip, size)
                    literal_length += extra
                ip += literal_length
                op += literal_length
                if op >= uncompressed_size:
                    break
                offset = (data[ip] << 8) | data[ip + 1]
                data[ip] = offset & 0xFF
                data[ip + 1] = (offset >> 8) & 0xFF
                ip += 2
                if match_length == 0xF:
                    extra, ip = _read_extra_length(data, ip, size)
                    match_length += extra
                match_length += 4
                op += match_length
            return lz4.block.decompress(bytes(data), uncompressed_size)

        CompressionHelper.decompress_lzham = decompress_lz4ak
        CompressionHelper.DECOMPRESSION_MAP[CompressionFlags.LZHAM] = decompress_lz4ak
        _LZ4AK_INSTALLED = True


# ---------------------------------------------------------------------------
# Game location and bundle lookup
# ---------------------------------------------------------------------------


_BUNDLE_HASH_RE = re.compile(r"\.[0-9a-fA-F]{6}(\.[^./\\]+)$")


def _strip_bundle_hash(rel: str) -> str:
    """Normalize ``spritepack/char_portrait_4.a49dd4.ab`` -> ``spritepack/char_portrait_4.ab``."""
    clean = rel.replace("\\", "/").lstrip("/")
    return _BUNDLE_HASH_RE.sub(r"\1", clean)


def _find_companion_apk(ab_or_apk_dir: Path) -> Optional[Path]:
    """Detect a sibling ``<name>.apk`` next to an unpacked ``<name>/assets/AB/Android`` folder."""
    cur = ab_or_apk_dir
    for _ in range(4):
        cand = cur.with_suffix(".apk")
        if cand.is_file():
            return cand
        if cur.parent == cur:
            break
        cur = cur.parent
    return None


def _looks_like_ab_root(path: Path) -> bool:
    if not path.is_dir():
        return False
    if (path / "hot_update_list.json").is_file() or (path / ".hot_update_remote.json").is_file():
        return True
    hits = sum(1 for sub in ("charpack", "spritepack", "arts", "audio", "anon", "chararts") if (path / sub).is_dir())
    return hits >= 2


def _resolve_install_layout(path: Optional[Path]) -> Optional[dict[str, Any]]:
    """Accept Windows PC client, unpacked APK root, direct `AB/Android` folder, or `.apk` file."""
    if not path:
        return None
    try:
        p = path.expanduser()
    except Exception:
        p = path

    # 1. Direct .apk archive path -> resolves to <parent>/<stem>/assets/AB/Android
    if p.is_file() and p.suffix.lower() == ".apk":
        ab_root = p.parent / p.stem / "assets" / "AB" / "Android"
        return {
            "game_dir": p,
            "asset_root": ab_root,
            "persistent_root": None,
            "platform": "Android",
            "apk_path": p,
        }

    if not p.exists():
        return None

    # 2. Windows PC client root (Arknights_Data/StreamingAssets/AB/Windows)
    win_ab = p / "Arknights_Data" / "StreamingAssets" / "AB" / "Windows"
    if (win_ab / "hot_update_list.json").is_file() or _looks_like_ab_root(win_ab):
        win_pers = p / "Arknights_Data" / "PersistentData" / "Bundles"
        return {
            "game_dir": p,
            "asset_root": win_ab,
            "persistent_root": win_pers if win_pers.is_dir() else None,
            "platform": "Windows",
            "apk_path": None,
        }

    # 3. Unpacked APK root (<apk_dir>/assets/AB/Android) or pulled device folder (<dir>/files/AB/Android)
    for sub_rel in (
        ("assets", "AB", "Android"),
        ("AB", "Android"),
        ("files", "AB", "Android"),
        ("StreamingAssets", "AB", "Windows"),
    ):
        sub_ab = p.joinpath(*sub_rel)
        if _looks_like_ab_root(sub_ab):
            plat = "Windows" if sub_rel[-1].lower() == "windows" else "Android"
            return {
                "game_dir": p,
                "asset_root": sub_ab,
                "persistent_root": None,
                "platform": plat,
                "apk_path": _find_companion_apk(sub_ab) if plat == "Android" else None,
            }

    # 4. Direct AB root folder (e.g. .../assets/AB/Android or .../AB/Windows)
    if _looks_like_ab_root(p):
        plat = "Windows" if p.name.lower() == "windows" else "Android"
        return {
            "game_dir": p,
            "asset_root": p,
            "persistent_root": None,
            "platform": plat,
            "apk_path": _find_companion_apk(p) if plat == "Android" else None,
        }

    return None


def _valid_game_dir(path: Optional[Path]) -> bool:
    return _resolve_install_layout(path) is not None


def load_config() -> dict:
    doc = _read_json(CONFIG_PATH, {})
    return doc if isinstance(doc, dict) else {}


def save_config(doc: dict) -> None:
    _write_json(CONFIG_PATH, doc)


def on_demand_enabled() -> bool:
    cfg = load_config()
    val = cfg.get("on_demand_hotupdate")
    return True if val is None else bool(val)


def set_on_demand_enabled(enabled: bool) -> bool:
    cfg = load_config()
    cfg["on_demand_hotupdate"] = bool(enabled)
    save_config(cfg)
    _invalidate_derived_caches()
    return bool(enabled)


def _discover_sibling_apks() -> list[Path]:
    """Auto-discover `mrfz_*` APK/folders in the parent `D:/A9GameDatacn` workspace."""
    found: list[Path] = []
    parent = ROOT.parent
    try:
        for entry in sorted(parent.glob("mrfz_*"), reverse=True):
            if entry.is_dir() and (entry / "assets" / "AB" / "Android").is_dir():
                found.append(entry / "assets" / "AB" / "Android")
            elif entry.is_file() and entry.suffix.lower() == ".apk":
                found.append(entry)
    except OSError:
        pass
    return found


def _active_layout() -> Optional[dict[str, Any]]:
    override = os.environ.get("ARKNIGHTS_DIR")
    if override:
        layout = _resolve_install_layout(Path(override))
        if layout:
            return layout
    cfg = load_config()
    configured = cfg.get("game_dir")
    if configured:
        layout = _resolve_install_layout(Path(str(configured)))
        if layout:
            return layout
    for candidate in KNOWN_GAME_DIRS + _discover_sibling_apks():
        layout = _resolve_install_layout(candidate)
        if layout:
            return layout
    return None


def game_dir() -> Optional[Path]:
    layout = _active_layout()
    return layout["game_dir"] if layout else None


def client_platform() -> str:
    layout = _active_layout()
    return str(layout["platform"]) if layout else "Android"


def apk_source_path() -> Optional[Path]:
    cfg_apk = load_config().get("apk_path")
    if cfg_apk:
        p = Path(str(cfg_apk))
        if p.is_file():
            return p
    layout = _active_layout()
    if layout and layout.get("apk_path"):
        return layout["apk_path"]
    try:
        import arknights_hotupdate as ahu

        return ahu.find_latest_apk()
    except Exception:
        return None


def set_game_dir(path: str) -> Path:
    raw = Path(path.strip().strip('"')).expanduser().resolve()
    layout = _resolve_install_layout(raw)
    if not layout:
        raise ValueError(
            "That path does not look like an Arknights Windows install, "
            "Android AB folder (assets/AB/Android), or .apk file."
        )
    # If the user selected a raw .apk whose AB folder hasn't been created yet, seed hot_update_list.json
    ar: Path = layout["asset_root"]
    apk: Optional[Path] = layout.get("apk_path")
    if apk and apk.is_file() and not ar.exists():
        try:
            import arknights_hotupdate as ahu

            ahu.seed_from_apk(apk, ar)
        except Exception:
            LOG.exception("failed initial APK seed into %s", ar)

    cfg = load_config()
    cfg["game_dir"] = str(ar if ar.exists() else raw)
    if apk and apk.is_file():
        cfg["apk_path"] = str(apk)
    save_config(cfg)
    invalidate_all_asset_indices()
    return Path(cfg["game_dir"])


def asset_root() -> Optional[Path]:
    layout = _active_layout()
    return layout["asset_root"] if layout else None


def persistent_root() -> Optional[Path]:
    layout = _active_layout()
    return layout.get("persistent_root") if layout else None


def extra_bundle_roots() -> list[Path]:
    raw_list = load_config().get("extra_bundle_dirs") or []
    roots: list[Path] = []
    if isinstance(raw_list, list):
        for entry in raw_list:
            if not entry:
                continue
            p = Path(str(entry)).expanduser()
            if p.is_dir():
                roots.append(p)
    return roots


def _active_manifest_names() -> set[str]:
    """Return canonical bundle paths from the cached remote manifest or local hot_update_list."""
    try:
        import arknights_hotupdate as ahu

        rm = ahu.load_cached_remote_manifest(platform=client_platform())
        if rm and rm.ab_by_name:
            return set(rm.ab_by_name.keys())
    except Exception:
        pass
    ar = asset_root()
    if ar and (ar / "hot_update_list.json").is_file():
        hul = _read_json(ar / "hot_update_list.json", {})
        if isinstance(hul, dict):
            return {
                str(item.get("name") or "").replace("\\", "/")
                for item in (hul.get("abInfos") or [])
                if isinstance(item, dict) and item.get("name")
            }
    return set()


class _FileIndex:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._stamp: tuple | None = None
        self._map: dict[str, Path] = {}
        self._exact_map: dict[str, Path] = {}
        self._logical_map: dict[str, tuple[str, Path]] = {}
        self._anon_map: dict[str, Path] = {}

    def invalidate(self) -> None:
        with self._lock:
            self._stamp = None
            self._map = {}
            self._exact_map = {}
            self._logical_map = {}
            self._anon_map = {}

    def _roots(self) -> list[Path]:
        ar = asset_root()
        pr = persistent_root()
        extras = extra_bundle_roots()
        # Later hot-update / persistent / extra overlays take precedence over older base copies
        ordered: list[Path] = []
        for r in [ar, pr, *extras]:
            if r and r.exists() and r not in ordered:
                ordered.append(r)
        return ordered

    def _build(self) -> None:
        roots = self._roots()
        stamp = tuple(str(r) + ":" + str(_mtime(r)) for r in roots)
        if self._stamp == stamp and (self._map or self._anon_map):
            return

        manifest_names = _active_manifest_names()
        exact_map: dict[str, Path] = {}
        anon_map: dict[str, Path] = {}
        # logical_rel -> (priority_tuple, actual_rel, Path)
        best_by_logical: dict[str, tuple[tuple[int, int, float], str, Path]] = {}

        for root_idx, root in enumerate(roots):
            try:
                root_str = str(root)
                for dirpath, _dirnames, filenames in os.walk(root_str):
                    for name in filenames:
                        low = name.lower()
                        if low.endswith(".part"):
                            continue
                        is_ab = low.endswith(".ab")
                        is_bin = low.endswith(".bin")
                        if not is_ab and not is_bin:
                            continue
                        path = Path(dirpath) / name
                        rel = os.path.relpath(str(path), root_str).replace(os.sep, "/")
                        if is_bin:
                            anon_map[rel] = path
                            continue
                        exact_map[rel] = path
                        logical = _strip_bundle_hash(rel)
                        in_manifest = 1 if (not manifest_names or rel in manifest_names) else 0
                        prio = (in_manifest, root_idx, _mtime(path))
                        prev = best_by_logical.get(logical)
                        if prev is None or prio >= prev[0]:
                            best_by_logical[logical] = (prio, rel, path)
            except OSError:
                LOG.exception("failed to scan bundle directory %s", root)

        dedup_map = {actual_rel: path for _prio, actual_rel, path in best_by_logical.values()}
        logical_map = {logical: (actual_rel, path) for logical, (_prio, actual_rel, path) in best_by_logical.items()}

        self._map = dedup_map
        self._exact_map = exact_map
        self._logical_map = logical_map
        self._anon_map = anon_map
        self._stamp = stamp

    def register_file(self, path: Path) -> Optional[str]:
        """Incrementally add a newly fetched bundle without rescanning the disk."""
        if not path or not path.exists():
            return None
        with self._lock:
            self._build()
            ar = asset_root()
            rel = None
            for root in self._roots() or ([ar] if ar else []):
                try:
                    rel = path.resolve().relative_to(root.resolve()).as_posix()
                    break
                except Exception:
                    continue
            if not rel:
                return None
            if rel.lower().endswith(".bin"):
                self._anon_map[rel] = path
                return rel
            logical = _strip_bundle_hash(rel)
            old = self._logical_map.get(logical)
            if old and old[0] != rel:
                self._map.pop(old[0], None)
            self._exact_map[rel] = path
            self._map[rel] = path
            self._logical_map[logical] = (rel, path)
            return rel

    def get(self, rel: str) -> Optional[Path]:
        rel = rel.replace("\\", "/").lstrip("/")
        with self._lock:
            self._build()
            if rel.lower().endswith(".bin"):
                p = self._anon_map.get(rel)
                return p if p and p.exists() else None

            path = self._map.get(rel) or self._exact_map.get(rel)
            if path and path.exists():
                return path

            logical = _strip_bundle_hash(rel)
            hit = self._logical_map.get(logical)
            if hit and hit[1].exists():
                return hit[1]

            # Fallback only to flat root-level bundles (e.g. Windows PersistentData/Bundles/<file>.ab),
            # never crossing distinct directories such as chararts/ vs charpack/ vs skinpack/.
            target_base = Path(logical).name
            matches = [
                p
                for log_key, (_actual, p) in self._logical_map.items()
                if "/" not in log_key and log_key == target_base and p.exists()
            ]
            if len(matches) == 1:
                return matches[0]
            return None

    def all(self) -> dict[str, Path]:
        with self._lock:
            self._build()
            return dict(self._map)

    def anon_all(self) -> dict[str, Path]:
        with self._lock:
            self._build()
            return dict(self._anon_map)

    def under(self, prefixes: tuple[str, ...]) -> list[tuple[str, Path]]:
        with self._lock:
            self._build()
            return [(rel, path) for rel, path in self._map.items() if rel.startswith(prefixes)]

    def count(self) -> int:
        with self._lock:
            self._build()
            return len(self._map)

    def anon_count(self) -> int:
        with self._lock:
            self._build()
            return len(self._anon_map)


_file_index = _FileIndex()


def _invalidate_derived_caches() -> None:
    global _music_index_cache, _art_entries_cache, _cg_entries_cache
    global _portrait_index_data, _module_icon_index, _item_icon_index, _operator_icon_index
    with _music_index_lock:
        _music_index_cache = None
    with _art_entries_lock:
        _art_entries_cache = None
    with _cg_entries_lock:
        _cg_entries_cache = None
    with _portrait_index_lock:
        _portrait_index_data = None
    with _module_icon_lock:
        _module_icon_index = None
    with _item_icon_lock:
        _item_icon_index = None
    with _operator_icon_lock:
        _operator_icon_index = None


def invalidate_all_asset_indices() -> None:
    _file_index.invalidate()
    _invalidate_derived_caches()


def warm_bundle_index() -> int:
    """Build the bundle map ahead of the first artwork/CG request."""
    return _file_index.count()


def _remote_manifest():
    try:
        import arknights_hotupdate as ahu

        return ahu.load_cached_remote_manifest(platform=client_platform())
    except Exception:
        return None


def _remote_bundle_exists(rel: str) -> bool:
    if not on_demand_enabled() or client_platform() != "Android":
        return False
    rm = _remote_manifest()
    if not rm:
        return False
    norm = rel.replace("\\", "/").lstrip("/")
    return norm in rm.ab_by_name or _strip_bundle_hash(norm) in rm.ab_by_logical


def find_bundle(rel: str, allow_remote: bool = False) -> Optional[Path]:
    local = _file_index.get(rel)
    if local is not None:
        return local
    if not allow_remote or not on_demand_enabled() or client_platform() != "Android":
        return None
    ar = asset_root()
    if not ar:
        return None
    try:
        import arknights_hotupdate as ahu

        fetched = ahu.fetch_bundle_on_demand(rel, ar, platform="Android")
        if fetched and fetched.exists():
            _file_index.register_file(fetched)
            return fetched
    except Exception:
        LOG.exception("on-demand bundle fetch failed for %s", rel)
    return None


def _load_unity(path: Path):
    _install_lz4ak()
    import UnityPy

    return UnityPy.load(str(path))


# ---------------------------------------------------------------------------
# Community game data
# ---------------------------------------------------------------------------

_gamedata_lock = threading.Lock()
_download_lock = threading.Lock()
_gamedata: Optional["GameData"] = None
_gamedata_error: Optional[str] = None
_gamedata_loading = False


def gamedata_ready() -> bool:
    return all((CACHE / "gamedata" / name).exists() for name in GAMEDATA_FILES) and (
        CACHE / "gamedata" / "releasever.json"
    ).exists()


def _download_file(url: str, path: Path, force: bool = False) -> bool:
    if not force and path.exists() and time.time() - _mtime(path) < GAMEDATA_MAX_AGE:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    LOG.info("downloading %s", url)
    with requests.get(url, timeout=120, stream=True) as response:
        response.raise_for_status()
        with tmp.open("wb") as fh:
            for chunk in response.iter_content(chunk_size=1 << 20):
                if chunk:
                    fh.write(chunk)
    tmp.replace(path)
    return True


def ensure_gamedata(force: bool = False, progress: Optional[list] = None) -> None:
    global _gamedata_loading, _gamedata_error
    # Downloads can take a while.  Keep them out of _gamedata_lock so status
    # checks and data requests can still read the previously loaded tables
    # instead of blocking until the refresh finishes.
    with _download_lock:
        _gamedata_loading = True
        try:
            for name, url in GAMEDATA_FILES.items():
                target = CACHE / "gamedata" / name
                if progress is not None:
                    progress.append(name)
                _download_file(url, target, force=force)
            # The English mirror is optional.  A failed download should not
            # prevent the CN data from loading, because the UI falls back to
            # the original names when a translation is unavailable.
            for name, url in EN_GAMEDATA_FILES.items():
                target = CACHE / "gamedata" / "en" / name
                if progress is not None:
                    progress.append(f"en/{name}")
                try:
                    _download_file(url, target, force=force)
                except Exception:
                    LOG.exception("failed to download English game data %s", name)
            for name, url in OPTIONAL_GAMEDATA_FILES.items():
                target = CACHE / "gamedata" / name
                if progress is not None:
                    progress.append(name)
                try:
                    _download_file(url, target, force=force)
                except Exception:
                    LOG.exception("failed to download optional game data %s", name)
            release_target = CACHE / "gamedata" / "releasever.json"
            if progress is not None:
                progress.append("releasever.json")
            _download_file(RELEASEVER_URL, release_target, force=force)
            _gamedata_error = None
        except Exception as exc:
            _gamedata_error = f"{type(exc).__name__}: {exc}"
            LOG.exception("failed to download game data")
            raise
        finally:
            _gamedata_loading = False


def gamedata_status() -> dict:
    files = {}
    total = 0
    for name in list(GAMEDATA_FILES) + ["releasever.json"]:
        p = CACHE / "gamedata" / name
        size = p.stat().st_size if p.exists() else 0
        total += size
        files[name] = {
            "exists": p.exists(),
            "size": size,
            "modified": _fmt_datetime(_mtime(p)) if p.exists() else "",
        }
    return {
        "ready": gamedata_ready(),
        "loading": _gamedata_loading,
        "error": _gamedata_error,
        "files": files,
        "total_bytes": total,
    }


# ---------------------------------------------------------------------------
# Description / blackboard rendering
# ---------------------------------------------------------------------------

_PLACEHOLDER_RE = re.compile(r"\{([^{}]+)\}")
_BA_TAG_RE = re.compile(r"<(?:(@|\$)?ba\.([a-zA-Z0-9_]+)|/)>")


def _format_number(value: Any, spec: str = "") -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)

    if spec.endswith("%"):
        digits = 0
        core = spec[:-1]
        if "." in core:
            digits = len(core.split(".", 1)[1])
        return f"{number * 100:.{digits}f}%"

    if spec.startswith("0"):
        digits = len(spec.split(".", 1)[1]) if "." in spec else 0
        return f"{number:.{digits}f}"

    if math.isfinite(number) and abs(number - round(number)) < 1e-9:
        return str(int(round(number)))
    text = f"{number:.4f}".rstrip("0").rstrip(".")
    return text or "0"


def render_description(description: str, blackboard: Iterable[dict]) -> tuple[str, str]:
    """Return ``(html, plain_text)`` with blackboard values substituted."""

    values: dict[str, dict] = {}
    for entry in blackboard or []:
        key = entry.get("key")
        if key is not None:
            values[str(key)] = entry

    tag_html: dict[str, str] = {}

    def tag_repl(match: re.Match[str]) -> str:
        name = match.group(2) or "kw"
        token = f"\x00BA{len(tag_html)}\x00"
        if match.group(0) == "</>":
            tag_html[token] = "</span>"
        else:
            tag_html[token] = f'<span class="ba-{html_lib.escape(name)}">'
        return token

    def placeholder_repl(match: re.Match[str]) -> str:
        content = match.group(1)
        key = content
        spec = ""
        if ":" in content:
            left, right = content.rsplit(":", 1)
            if re.fullmatch(r"0*(?:\.0+)?%?", right):
                key = left
                spec = right
        entry = values.get(key)
        if entry is None:
            return match.group(0)
        if entry.get("valueStr") not in (None, ""):
            return html_lib.escape(str(entry["valueStr"]))
        return html_lib.escape(_format_number(entry.get("value"), spec))

    # Preserve markup while resolving placeholders.
    text = _BA_TAG_RE.sub(tag_repl, description or "")
    text = _PLACEHOLDER_RE.sub(placeholder_repl, text)
    text = html_lib.escape(text)
    for token, span in tag_html.items():
        text = text.replace(token, span)
    text = text.replace("\\n", "<br>").replace("\n", "<br>")

    plain = _BA_TAG_RE.sub("", description or "")
    plain = _PLACEHOLDER_RE.sub(placeholder_repl, plain)
    plain = plain.replace("\\n", " ")
    plain = re.sub(r"\s+", " ", plain).strip()
    return text, plain


def _sp_summary(sp: Optional[dict]) -> dict:
    if not isinstance(sp, dict):
        return {}
    return {
        "spType": sp.get("spType"),
        "spCost": sp.get("spCost"),
        "initSp": sp.get("initSp"),
        "increment": sp.get("increment"),
        "maxChargeTime": sp.get("maxChargeTime"),
    }


def _level_label(index: int, total: int) -> str:
    if total == 10:
        if index < 7:
            return str(index + 1)
        return ["M1", "M2", "M3"][index - 7]
    return str(index + 1)


def _blackboard_rows(levels: list[dict]) -> list[dict]:
    keys: list[str] = []
    seen: set[str] = set()
    for level in levels:
        for entry in level.get("blackboard") or []:
            key = str(entry.get("key") or "")
            if key and key not in seen:
                seen.add(key)
                keys.append(key)

    def sort_key(key: str) -> tuple[int, str]:
        low = key.lower()
        if "_scale" in low or low.endswith("scale"):
            return (0, key)
        if low.startswith("attack@") or "trigger" in low:
            return (1, key)
        if any(word in low for word in ("atk", "damage", "hp", "def", "res", "heal")):
            return (2, key)
        if any(word in low for word in ("time", "duration", "interval", "prob", "stun", "sp", "cost")):
            return (3, key)
        return (4, key)

    rows = []
    for key in sorted(keys, key=sort_key):
        row_values = []
        for level in levels:
            entry = next(
                (b for b in (level.get("blackboard") or []) if str(b.get("key")) == key),
                None,
            )
            if entry is None:
                row_values.append("")
            elif entry.get("valueStr") not in (None, ""):
                row_values.append(str(entry["valueStr"]))
            else:
                row_values.append(_format_number(entry.get("value")))
        rows.append({"key": key, "values": row_values})
    return rows


# ---------------------------------------------------------------------------
# Game data model
# ---------------------------------------------------------------------------


def _parse_release(value: str) -> dict:
    raw = str(value or "").strip()
    match = re.match(
        r"^(\d{2})-(\d{2})-(\d{2})(?:-(\d{2})-(\d{2})-(\d{2}))?(?:[-_][0-9a-fA-F]+)?$",
        raw,
    )
    if not match:
        return {"raw": raw, "date": "", "timestamp": 0, "patch": raw, "time": ""}
    year, month, day, hour, minute, second = match.groups()
    dt = datetime(
        2000 + int(year),
        int(month),
        int(day),
        int(hour or 0),
        int(minute or 0),
        int(second or 0),
        tzinfo=CN_TZ,
    )
    return {
        "raw": raw,
        "date": dt.strftime("%Y-%m-%d"),
        "time": dt.strftime("%H:%M:%S") if hour else "",
        "patch": raw,
        "timestamp": dt.timestamp(),
    }


_EVENT_PREFIX_RE = re.compile(r"^\s*\[([^\]]+)\]\s*")


def _strip_event_prefix(name: str) -> str:
    return _EVENT_PREFIX_RE.sub("", name or "").strip() or (name or "")


def _legacy_event_type(name: str) -> str:
    match = _EVENT_PREFIX_RE.match(name or "")
    if not match:
        return "DEFAULT"
    label = match.group(1).lower()
    if "rerun" in label:
        return "RERUN"
    if "story collection" in label:
        return "MINISTORY"
    if "intermezzo" in label or "interlude" in label:
        return "INTERMEZZO"
    if "crossover" in label:
        return "CROSSOVER"
    if "side story" in label:
        return "SIDESTORY"
    if "festival" in label or "carnival" in label:
        return "FESTIVAL"
    if "celebration" in label:
        return "CELEBRATION"
    return "DEFAULT"


def _parse_date_ts(value: str) -> float:
    """Parse ``YYYY-MM-DD`` as midnight in the CN server timezone."""
    text = (value or "").strip()
    if not text:
        return 0.0
    try:
        year, month, day = (int(part) for part in text.split("-")[:3])
        return datetime(year, month, day, tzinfo=CN_TZ).timestamp()
    except (TypeError, ValueError):
        return 0.0


def _rarity_stars(rarity: str) -> int:
    match = re.search(r"(\d+)", str(rarity or ""))
    return int(match.group(1)) if match else 0


# Operator sheet labels shared by the stats table and the module/trust bonuses.
_STAT_FIELDS = [
    ("maxHp", "HP", "生命值"),
    ("atk", "ATK", "攻击力"),
    ("def", "DEF", "防御力"),
    ("magicResistance", "RES", "法术抗性"),
    ("respawnTime", "Redeploy", "再部署"),
    ("cost", "DP Cost", "部署费用"),
    ("blockCnt", "Block", "阻挡数"),
    ("baseAttackTime", "Attack Interval", "攻击间隔"),
]

_BONUS_LABELS = {
    "max_hp": ("HP", "生命值"),
    "atk": ("ATK", "攻击力"),
    "def": ("DEF", "防御力"),
    "magic_resistance": ("RES", "法术抗性"),
    "attack_speed": ("Attack Speed", "攻击速度"),
    "cost": ("DP Cost", "部署费用"),
    "block_cnt": ("Block", "阻挡数"),
    "respawn_time": ("Redeploy", "再部署"),
    "sp_recovery_per_sec": ("SP Recovery", "技力回复"),
    "hp_recovery_per_sec": ("HP Recovery", "生命回复"),
    "attack_interval": ("Attack Interval", "攻击间隔"),
    "base_attack_time": ("Attack Interval", "攻击间隔"),
    "move_speed": ("Move Speed", "移动速度"),
    "taunt_level": ("Taunt", "嘲讽等级"),
    "mass_level": ("Weight", "重量"),
    "max_deploy_count": ("Deploy Limit", "部署上限"),
}


def _bonus_rows(blackboard: Iterable[dict]) -> list[dict]:
    rows = []
    for entry in blackboard or []:
        key = str(entry.get("key") or "")
        value = entry.get("value")
        if key not in _BONUS_LABELS or value in (None, 0, 0.0):
            continue
        label, label_zh = _BONUS_LABELS[key]
        text = _format_number(value)
        try:
            if float(value) > 0:
                text = "+" + text
        except (TypeError, ValueError):
            pass
        rows.append(
            {
                "key": key,
                "label": label,
                "labelZh": label_zh,
                "value": text,
            }
        )
    return rows


def _bonus_rows_from_mapping(data: dict) -> list[dict]:
    return _bonus_rows(
        [{"key": key, "value": value} for key, value in (data or {}).items()]
    )


def _item_rows(
    cost: Optional[list[dict]],
    items: dict[str, dict],
    en_items: dict[str, dict],
) -> list[dict]:
    """Resolve a gamedata cost list into displayable material rows."""
    rows = []
    for entry in cost or []:
        if not isinstance(entry, dict):
            continue
        item_id = str(entry.get("id") or "").strip()
        if not item_id:
            continue
        item = (items or {}).get(item_id) or {}
        en_item = (en_items or {}).get(item_id) or {}
        rows.append(
            {
                "id": item_id,
                "count": entry.get("count") or 0,
                "type": entry.get("type") or item.get("itemType") or "",
                "name": en_item.get("name") or item.get("name") or item_id,
                "nameZh": item.get("name") or en_item.get("name") or item_id,
                "iconId": item.get("iconId") or en_item.get("iconId") or item_id,
                "rarity": item.get("rarity") or en_item.get("rarity") or "",
            }
        )
    return rows


def _trait_part_text(part: dict) -> tuple[str, list]:
    bundle = part.get("overrideTraitDataBundle") or {}
    for candidate in bundle.get("candidates") or []:
        text = (
            candidate.get("overrideDescripton")
            or candidate.get("additionalDescription")
            or ""
        )
        if text:
            return str(text), candidate.get("blackboard") or []
    return "", []


def _section_text(book: dict, char_id: str, index: int = 0) -> str:
    record = (book or {}).get(char_id) or {}
    sections = record.get("storyTextAudio") or []
    if index >= len(sections):
        return ""
    return "\n".join(
        str(story.get("storyText") or "")
        for story in (sections[index].get("stories") or [])
        if str(story.get("storyText") or "").strip()
    ).strip()


def _range_payload(range_table: dict, range_id: str) -> Optional[dict]:
    """Normalize a range grid so the client can draw it without game logic."""
    grid = (range_table or {}).get(range_id) or {}
    cells = set()
    for entry in grid.get("grids") or []:
        try:
            cells.add((int(entry.get("row") or 0), int(entry.get("col") or 0)))
        except (TypeError, ValueError):
            continue
    if not cells:
        return None
    cells.add((0, 0))
    min_row = min(row for row, _ in cells)
    max_row = max(row for row, _ in cells)
    min_col = min(col for _, col in cells)
    max_col = max(col for _, col in cells)
    width = max_col - min_col + 1
    height = max_row - min_row + 1
    return {
        "id": range_id,
        "width": width,
        "height": height,
        "origin": f"{-min_col},{-min_row}",
        "cells": [f"{col - min_col},{row - min_row}" for row, col in sorted(cells)],
    }


def _profile_rows(zh_book: dict, en_book: dict, char_id: str) -> list[dict]:
    zh_sections = ((zh_book.get(char_id) or {}).get("storyTextAudio") or [])
    en_sections = ((en_book.get(char_id) or {}).get("storyTextAudio") or [])
    rows = []
    title_counts: dict[str, int] = {}
    title_zh_counts: dict[str, int] = {}
    for index, zh_section in enumerate(zh_sections):
        en_section = en_sections[index] if index < len(en_sections) else {}
        zh_text = "\n".join(
            str(story.get("storyText") or "")
            for story in (zh_section.get("stories") or [])
            if str(story.get("storyText") or "").strip()
        ).strip()
        en_text = "\n".join(
            str(story.get("storyText") or "")
            for story in (en_section.get("stories") or [])
            if str(story.get("storyText") or "").strip()
        ).strip()
        if not zh_text and not en_text:
            continue
        zh_title = str(zh_section.get("storyTitle") or "").strip()
        en_title = str(en_section.get("storyTitle") or "").strip()
        if zh_title in ("？？？", "???") and en_title in ("", "？？？", "???"):
            continue
        zh_html, _ = render_description(zh_text, [])
        en_html, _ = render_description(en_text, [])
        title = en_title or zh_title
        title_zh = zh_title or en_title
        # Multi-form operators repeat archive titles; disambiguate duplicates.
        title_counts[title] = title_counts.get(title, 0) + 1
        title_zh_counts[title_zh] = title_zh_counts.get(title_zh, 0) + 1
        if title_counts[title] > 1:
            title = f"{title} ({title_counts[title]})"
        if title_zh_counts[title_zh] > 1:
            title_zh = f"{title_zh} ({title_zh_counts[title_zh]})"
        rows.append(
            {
                "title": title,
                "titleZh": title_zh,
                "html": en_html or zh_html,
                "htmlZh": zh_html or en_html,
            }
        )
    return rows


def _parse_gender(zh_text: str, en_text: str) -> tuple[str, str]:
    zh_match = re.search(r"【性别】\s*([^\n【]+)", zh_text or "")
    en_match = re.search(r"\[Gender\]\s*([^\n\[]+)", en_text or "")
    zh_value = zh_match.group(1).strip() if zh_match else ""
    en_value = en_match.group(1).strip() if en_match else ""
    if not en_value and zh_value:
        en_value = {"男": "Male", "女": "Female"}.get(zh_value, zh_value)
    return en_value, zh_value


class GameData:
    def __init__(self) -> None:
        self.character_table: dict = _read_json(CACHE / "gamedata" / "character_table.json", {})
        self.char_patch_table: dict = _read_json(CACHE / "gamedata" / "char_patch_table.json", {})
        self.skill_table: dict = _read_json(CACHE / "gamedata" / "skill_table.json", {})
        self.skin_table: dict = _read_json(CACHE / "gamedata" / "skin_table.json", {})
        self.activity_table: dict = _read_json(CACHE / "gamedata" / "activity_table.json", {})
        self.range_table: dict = _read_json(CACHE / "gamedata" / "range_table.json", {})
        self.uniequip_table: dict = _read_json(CACHE / "gamedata" / "uniequip_table.json", {})
        self.battle_equip_table: dict = _read_json(CACHE / "gamedata" / "battle_equip_table.json", {})
        self.handbook_info: dict = _read_json(CACHE / "gamedata" / "handbook_info_table.json", {})
        self.handbook_team_table: dict = _read_json(CACHE / "gamedata" / "handbook_team_table.json", {})
        self.charword_table: dict = _read_json(CACHE / "gamedata" / "charword_table.json", {})
        self.item_table: dict = _read_json(CACHE / "gamedata" / "item_table.json", {})
        self.releasever: dict = _read_json(CACHE / "gamedata" / "releasever.json", {})
        self.event_dates: dict = _read_json(DATA_DIR / "arknights_event_dates.json", {})

        en_dir = CACHE / "gamedata" / "en"
        self.en_character_table: dict = _read_json(en_dir / "character_table.json", {})
        self.en_char_patch_table: dict = _read_json(en_dir / "char_patch_table.json", {})
        self.en_skill_table: dict = _read_json(en_dir / "skill_table.json", {})
        self.en_skin_table: dict = _read_json(en_dir / "skin_table.json", {})
        self.en_activity_table: dict = _read_json(en_dir / "activity_table.json", {})
        self.en_range_table: dict = _read_json(en_dir / "range_table.json", {})
        self.en_uniequip_table: dict = _read_json(en_dir / "uniequip_table.json", {})
        self.en_battle_equip_table: dict = _read_json(en_dir / "battle_equip_table.json", {})
        self.en_handbook_info: dict = _read_json(en_dir / "handbook_info_table.json", {})
        self.en_handbook_team_table: dict = _read_json(en_dir / "handbook_team_table.json", {})
        self.en_charword_table: dict = _read_json(en_dir / "charword_table.json", {})
        self.en_item_table: dict = _read_json(en_dir / "item_table.json", {})

        self.operators: dict[str, dict] = {}
        self.operator_order: list[str] = []
        self.activities: list[dict] = []
        self.activity_by_id: dict[str, dict] = {}
        self.patches: list[dict] = []
        self.scale_keys: list[dict] = []
        self._build()

    def _build(self) -> None:
        chars: dict[str, dict] = {}
        chars.update(self.character_table or {})
        patch_chars = (self.char_patch_table or {}).get("patchChars") or {}
        chars.update(patch_chars)

        # A patch character (e.g. Amiya2) inherits its base release when needed.
        parent_release: dict[str, str] = {}
        for base, info in ((self.char_patch_table or {}).get("infos") or {}).items():
            raw = self.releasever.get(base) or self.releasever.get(info.get("default") or "")
            for tmpl in info.get("tmplIds") or []:
                if raw:
                    parent_release[tmpl] = raw

        scale_counter: dict[str, int] = {}

        en_chars: dict[str, dict] = {}
        en_chars.update(self.en_character_table or {})
        en_chars.update((self.en_char_patch_table or {}).get("patchChars") or {})

        zh_sub_dict = (self.uniequip_table or {}).get("subProfDict") or {}
        en_sub_dict = (self.en_uniequip_table or {}).get("subProfDict") or {}
        zh_teams = self.handbook_team_table or {}
        en_teams = self.en_handbook_team_table or {}
        char_skins = (self.skin_table or {}).get("charSkins") or {}
        default_artists: dict[str, str] = {}
        for sk_val in char_skins.values():
            if not isinstance(sk_val, dict):
                continue
            cid = str(sk_val.get("charId") or "")
            if not cid or cid in default_artists:
                continue
            drawers = [
                str(d).strip()
                for d in ((sk_val.get("displaySkin") or {}).get("drawerList") or [])
                if str(d).strip()
            ]
            if drawers:
                default_artists[cid] = ", ".join(dict.fromkeys(drawers))

        for char_id, char in chars.items():
            if not isinstance(char, dict):
                continue
            if char.get("profession") in ("TOKEN", "TRAP"):
                continue

            en_char = en_chars.get(char_id) or {}
            zh_name = str(char.get("name") or char.get("appellation") or "").strip()
            en_name = str(en_char.get("name") or "").strip()
            appellation = (
                str(en_char.get("appellation") or "").strip()
                or str(char.get("appellation") or "").strip()
            )
            # The CN client is ahead of Global, so newest operators have no
            # translated character_table entry yet.  Their appellation is still
            # an English (or romanizable) codename, which is far better than
            # showing the Chinese name in an English UI.
            name = _english_display_name(en_name, appellation, zh_name)
            if not name:
                continue
            release_raw = self.releasever.get(char_id) or parent_release.get(char_id) or ""
            release = _parse_release(release_raw)
            skills = []
            search_bits = [
                zh_name,
                en_name,
                name,
                char.get("appellation") or "",
                en_char.get("appellation") or "",
                _latinize_codename(appellation),
                char.get("profession") or "",
            ]
            search_bits.extend(char.get("tagList") or [])
            search_bits.extend(en_char.get("tagList") or [])
            for entry in char.get("skills") or []:
                skill_id = entry.get("skillId")
                skill = self.skill_table.get(skill_id) if skill_id else None
                if not skill:
                    continue
                en_skill = self.en_skill_table.get(skill_id) if skill_id else None
                levels = skill.get("levels") or []
                first = levels[0] if levels else {}
                en_levels = (en_skill or {}).get("levels") or []
                en_first = en_levels[0] if en_levels else {}
                skill_name = en_first.get("name") or first.get("name") or skill_id
                skills.append(
                    {
                        "skillId": skill_id,
                        "name": skill_name,
                        "iconId": skill.get("iconId"),
                        "hidden": bool((en_skill or skill).get("hidden")),
                        "levels": len(levels),
                    }
                )
                search_bits.extend(
                    [
                        first.get("name") or "",
                        en_first.get("name") or "",
                    ]
                )
                for level in levels:
                    for bb in level.get("blackboard") or []:
                        key = str(bb.get("key") or "")
                        if key:
                            search_bits.append(key)
                            scale_counter[key] = scale_counter.get(key, 0) + 1

            talents = []
            zh_talents = char.get("talents") or []
            en_talents = en_char.get("talents") or []
            for talent_index, talent in enumerate(zh_talents):
                candidates = []
                zh_candidates = talent.get("candidates") or []
                en_talent = en_talents[talent_index] if talent_index < len(en_talents) else {}
                en_candidates = (en_talent or {}).get("candidates") or []
                for candidate_index, cand in enumerate(zh_candidates):
                    en_cand = (
                        en_candidates[candidate_index]
                        if candidate_index < len(en_candidates)
                        else {}
                    )
                    source = en_cand or cand
                    bb = source.get("blackboard") or cand.get("blackboard") or []
                    zh_bb = cand.get("blackboard") or bb
                    text, plain = render_description(source.get("description") or "", bb)
                    zh_text, zh_plain = render_description(cand.get("description") or "", zh_bb)
                    candidates.append(
                        {
                            "name": source.get("name") or cand.get("name") or "",
                            "nameZh": cand.get("name") or "",
                            "description_html": text,
                            "description_text": plain,
                            "description_html_zh": zh_text,
                            "description_text_zh": zh_plain,
                            "unlockCondition": source.get("unlockCondition")
                            or cand.get("unlockCondition"),
                            "requiredPotentialRank": source.get("requiredPotentialRank")
                            or cand.get("requiredPotentialRank"),
                            "blackboard": [
                                {
                                    "key": b.get("key"),
                                    "value": b.get("value"),
                                    "valueStr": b.get("valueStr"),
                                }
                                for b in bb
                            ],
                        }
                    )
                    search_bits.append(str(cand.get("name") or ""))
                    search_bits.append(str(en_cand.get("name") or ""))
                    for bb_entry in bb:
                        key = str(bb_entry.get("key") or "")
                        if key:
                            search_bits.append(key)
                            scale_counter[key] = scale_counter.get(key, 0) + 1
                if candidates:
                    talents.append({"candidates": candidates})

            sub_id = char.get("subProfessionId") or ""
            sub_en = str((en_sub_dict.get(sub_id) or {}).get("subProfessionName") or "").strip()
            sub_zh = str((zh_sub_dict.get(sub_id) or {}).get("subProfessionName") or "").strip()
            faction_en = ""
            faction_zh = ""
            for t_key in (char.get("groupId"), char.get("nationId"), char.get("teamId")):
                if t_key and (t_key in en_teams or t_key in zh_teams):
                    faction_en = str((en_teams.get(t_key) or {}).get("powerName") or "").strip()
                    faction_zh = str((zh_teams.get(t_key) or {}).get("powerName") or "").strip()
                    break
            op_artist = default_artists.get(char_id, "")
            search_bits.extend([sub_en, sub_zh, faction_en, faction_zh, op_artist])

            record = {
                "id": char_id,
                "name": name,
                "nameZh": zh_name,
                "appellation": appellation,
                "profession": char.get("profession") or "",
                "subProfessionId": sub_id,
                "subProfession": sub_en or sub_zh or sub_id,
                "subProfessionZh": sub_zh or sub_en or sub_id,
                "faction": faction_en or faction_zh,
                "factionZh": faction_zh or faction_en,
                "artist": op_artist,
                "position": char.get("position") or "",
                "rarity": char.get("rarity") or "",
                "stars": _rarity_stars(char.get("rarity")),
                "nationId": char.get("nationId") or "",
                "groupId": char.get("groupId") or "",
                "teamId": char.get("teamId") or "",
                "displayNumber": char.get("displayNumber") or "",
                "tags": en_char.get("tagList") or char.get("tagList") or [],
                "tagsZh": char.get("tagList") or [],
                "isNotObtainable": bool(char.get("isNotObtainable")),
                "isSpChar": bool(char.get("isSpChar")),
                "modeOnly": bool(char.get("isNotObtainable")),
                "release": release,
                "skills": skills,
                "talentGroups": talents,
                "searchText": " ".join(str(b) for b in search_bits).lower(),
            }
            self.operators[char_id] = record

        # Special game-mode operators (Integrated Strategies, station defence,
        # etc.) are flagged so the UI can label them and so they never leak
        # into an official operator's "alternate versions" list.
        by_name: dict[str, list[dict]] = {}
        for record in self.operators.values():
            by_name.setdefault(record["name"], []).append(record)
        for name, group in by_name.items():
            if len(group) < 2 or name.startswith("Reserve Operator"):
                continue
            if not any(record["isNotObtainable"] for record in group):
                continue
            for record in group:
                if record["isNotObtainable"]:
                    record["modeOnly"] = True

        self.operator_order = sorted(
            self.operators,
            key=lambda cid: (
                self.operators[cid]["release"]["timestamp"] or 0,
                self.operators[cid]["name"],
            ),
        )

        self.scale_keys = [
            {"key": key, "count": count}
            for key, count in sorted(scale_counter.items(), key=lambda kv: (-kv[1], kv[0]))
            if count
        ]

        self.activities = self._build_activities()
        self.patches = self._build_patches()

    def _build_activities(self) -> list[dict]:
        basic = (self.activity_table or {}).get("basicInfo") or {}
        en_basic = (self.en_activity_table or {}).get("basicInfo") or {}
        legacy = (self.event_dates or {}).get("events") or {}
        merged: dict[str, dict] = {}

        # Older activities are gone from the client's basicInfo; the static
        # community map restores their CN dates and names.  If the English
        # mirror still knows the same activity id, prefer its label.
        for activity_id, info in legacy.items():
            start = _parse_date_ts(info.get("start"))
            end = _parse_date_ts(info.get("end"))
            if not start:
                continue
            full_name = info.get("name") or activity_id
            en_info = en_basic.get(activity_id) or {}
            en_name = str(en_info.get("name") or "").strip()
            merged[activity_id] = {
                "id": activity_id,
                "name": en_name or _strip_event_prefix(full_name),
                "nameZh": _strip_event_prefix(full_name),
                "fullName": en_name or full_name,
                "type": en_info.get("type") or _legacy_event_type(full_name),
                "start": start,
                "end": end,
                "source": "community",
            }

        # The installed client wins for anything it still tracks.
        for activity_id, info in basic.items():
            start = info.get("startTime") or 0
            end = info.get("endTime") or 0
            en_info = en_basic.get(activity_id) or {}
            zh_act_name = str(info.get("name") or "").strip()
            en_act_name = str(en_info.get("name") or "").strip()
            merged[activity_id] = {
                "id": activity_id,
                "name": en_act_name or zh_act_name or activity_id,
                "nameZh": zh_act_name or en_act_name or activity_id,
                "fullName": en_act_name or zh_act_name or activity_id,
                "type": info.get("type") or en_info.get("type") or "",
                "start": start,
                "end": end,
                "source": "client",
            }

        rows = []
        for row in merged.values():
            start = row.get("start") or 0
            end = row.get("end") or 0
            cat_key, cat_label, is_minor = classify_event_category(
                str(row.get("type") or ""),
                str(row.get("id") or ""),
                str(row.get("fullName") or row.get("name") or ""),
            )
            start_text = _fmt_date(start)
            rows.append(
                {
                    **row,
                    "category": cat_key,
                    "categoryLabel": cat_label,
                    "isMinor": is_minor,
                    "year": start_text[:4] if len(start_text) >= 4 else "",
                    "startText": start_text,
                    "endText": _fmt_date(end),
                    "startDateTime": _fmt_datetime(start),
                    "endDateTime": _fmt_datetime(end),
                    "durationDays": round((end - start) / 86400, 1) if start and end else None,
                }
            )
        rows.sort(key=lambda row: (row["start"] or 0, row["id"]), reverse=True)
        self.activity_by_id = {row["id"]: row for row in rows}
        return rows

    def _build_patches(self) -> list[dict]:
        groups: dict[str, dict] = {}
        for char_id, op in self.operators.items():
            release = op["release"]
            patch = release.get("patch") or "Unknown"
            group = groups.setdefault(
                patch,
                {
                    "patch": patch,
                    "date": release.get("date") or "",
                    "timestamp": release.get("timestamp") or 0,
                    "operators": [],
                },
            )
            group["operators"].append(
                {
                    "id": char_id,
                    "name": op["name"],
                    "rarity": op["rarity"],
                    "stars": op["stars"],
                    "profession": op["profession"],
                }
            )
        rows = list(groups.values())
        for group in rows:
            group["count"] = len(group["operators"])
            group["operators"].sort(key=lambda o: (-o["stars"], o["name"]))
        rows.sort(key=lambda row: (row["timestamp"] or 0, row["patch"]), reverse=True)
        return rows

    # -- operator details -------------------------------------------------

    def operator_summary(self, char_id: str) -> Optional[dict]:
        op = self.operators.get(char_id)
        if not op:
            return None
        return {
            "id": op["id"],
            "name": op["name"],
            "nameZh": op.get("nameZh") or op["name"],
            "appellation": op["appellation"],
            "profession": op["profession"],
            "subProfessionId": op["subProfessionId"],
            "position": op["position"],
            "rarity": op["rarity"],
            "stars": op["stars"],
            "nationId": op["nationId"],
            "displayNumber": op["displayNumber"],
            "tags": op["tags"],
            "tagsZh": op.get("tagsZh") or [],
            "isNotObtainable": op["isNotObtainable"],
            "modeOnly": bool(op.get("modeOnly")),
            "release": op["release"],
            "skillNames": [s["name"] for s in op["skills"] if not s["hidden"]],
        }

    def _operator_variants(self, char_id: str) -> list[dict]:
        """Find alternate playable versions of the same character.

        Gamedata only links Amiya's forms explicitly (``char_patch_table``);
        other alters share a codename root ("Skadi" -> "Skadi the Corrupting
        Heart") or reuse the Chinese name with a modifier prefix/suffix.
        """
        op = self.operators.get(char_id) or {}
        ids: set[str] = set()
        for base, info in ((self.char_patch_table or {}).get("infos") or {}).items():
            group = [base] + list(info.get("tmplIds") or [])
            if char_id in group:
                ids.update(group)
        appellation = str(op.get("appellation") or "").strip().lower()
        zh_name = str(op.get("nameZh") or "").strip()
        for other_id, other in self.operators.items():
            if other_id == char_id:
                continue
            other_app = str(other.get("appellation") or "").strip()
            if appellation and (
                other_app.lower() == appellation
                or other_app.lower().startswith(appellation + " ")
            ):
                ids.add(other_id)
                continue
            other_zh = str(other.get("nameZh") or "").strip()
            if (
                zh_name
                and len(zh_name) >= 2
                and other_zh
                and other_zh != zh_name
                and len(other_zh) <= len(zh_name) + 6
                and (other_zh.startswith(zh_name) or other_zh.endswith(zh_name))
            ):
                ids.add(other_id)
        rows = []
        for variant_id in ids:
            variant = self.operators.get(variant_id)
            if not variant or variant_id == char_id or variant.get("modeOnly"):
                continue
            rows.append(
                {
                    "id": variant_id,
                    "name": variant.get("name"),
                    "nameZh": variant.get("nameZh") or variant.get("name"),
                    "appellation": variant.get("appellation") or "",
                    "profession": variant.get("profession") or "",
                    "stars": variant.get("stars") or 0,
                }
            )
        rows.sort(key=lambda item: (-(item["stars"] or 0), item["name"] or ""))
        return rows

    def operator_detail(self, char_id: str) -> Optional[dict]:
        op = self.operators.get(char_id)
        if not op:
            return None
        zh_char = (self.character_table or {}).get(char_id) or (
            (self.char_patch_table or {}).get("patchChars") or {}
        ).get(char_id) or {}
        en_char = (self.en_character_table or {}).get(char_id) or (
            (self.en_char_patch_table or {}).get("patchChars") or {}
        ).get(char_id) or {}
        summary = self.operator_summary(char_id) or {}
        zh_items = (self.item_table or {}).get("items") or {}
        en_items = (self.en_item_table or {}).get("items") or {}
        all_skill_costs = zh_char.get("allSkillLvlup") or []
        zh_char_skills = {
            entry.get("skillId"): entry
            for entry in (zh_char.get("skills") or [])
            if isinstance(entry, dict) and entry.get("skillId")
        }
        skills = []
        for skill_summary in op["skills"]:
            skill = self.skill_table.get(skill_summary["skillId"])
            if not skill:
                continue
            en_skill = self.en_skill_table.get(skill_summary["skillId"]) or {}
            en_levels_raw = en_skill.get("levels") or []
            levels_raw = skill.get("levels") or []
            levels = []
            for index, level in enumerate(levels_raw):
                blackboard = [
                    {
                        "key": b.get("key"),
                        "value": b.get("value"),
                        "valueStr": b.get("valueStr"),
                    }
                    for b in (level.get("blackboard") or [])
                ]
                en_level = en_levels_raw[index] if index < len(en_levels_raw) else {}
                zh_desc_source = level.get("description") or ""
                desc_source = en_level.get("description") or zh_desc_source
                desc_html, desc_text = render_description(desc_source, blackboard)
                zh_desc_html, zh_desc_text = render_description(zh_desc_source, blackboard)
                cost = []
                if 1 <= index <= 6 and index - 1 < len(all_skill_costs):
                    cost = _item_rows(
                        (all_skill_costs[index - 1] or {}).get("lvlUpCost"),
                        zh_items,
                        en_items,
                    )
                elif index >= 7:
                    mastery_costs = (
                        zh_char_skills.get(skill_summary["skillId"]) or {}
                    ).get("levelUpCostCond") or []
                    mastery_index = index - 7
                    if mastery_index < len(mastery_costs):
                        cost = _item_rows(
                            (mastery_costs[mastery_index] or {}).get("levelUpCost"),
                            zh_items,
                            en_items,
                        )
                levels.append(
                    {
                        "level": index + 1,
                        "label": _level_label(index, len(levels_raw)),
                        "name": en_level.get("name") or level.get("name") or skill_summary["name"],
                        "nameZh": level.get("name") or skill_summary["name"],
                        "description_html": desc_html,
                        "description_text": desc_text,
                        "description_html_zh": zh_desc_html,
                        "description_text_zh": zh_desc_text,
                        "skillType": level.get("skillType"),
                        "durationType": level.get("durationType"),
                        "duration": level.get("duration"),
                        "spData": _sp_summary(level.get("spData")),
                        "blackboard": blackboard,
                        "cost": cost,
                    }
                )
            if not levels:
                continue
            skills.append(
                {
                    "skillId": skill_summary["skillId"],
                    "name": skill_summary["name"],
                    "nameZh": (levels_raw[0].get("name") if levels_raw else "") or skill_summary["name"],
                    # Newer CN skills ship with a null iconId; the client still
                    # names the atlas texture after the skill id.
                    "iconId": skill_summary.get("iconId") or skill_summary.get("skillId"),
                    "hidden": skill_summary["hidden"],
                    "levels": levels,
                    "matrix": _blackboard_rows(levels_raw),
                }
            )
        # Elite stats and the range grid used at each promotion.  The table
        # stores a level-1 and a max-level key frame per phase; the client
        # interpolates between them for a per-level readout.
        stats = []
        for phase_index, phase in enumerate(zh_char.get("phases") or []):
            raw_frames = phase.get("attributesKeyFrames") or []
            frames = []
            for frame in raw_frames:
                data = frame.get("data") or {}
                frames.append(
                    {
                        "level": frame.get("level") or 1,
                        "values": {
                            key: data.get(key) for key, _label, _label_zh in _STAT_FIELDS
                        },
                    }
                )
            frames.sort(key=lambda item: item["level"])
            if not frames:
                continue
            range_payload = _range_payload(
                self.range_table or self.en_range_table,
                str(phase.get("rangeId") or ""),
            )
            stats.append(
                {
                    "phase": phase_index,
                    "label": f"E{phase_index}",
                    "maxLevel": phase.get("maxLevel") or frames[-1]["level"],
                    "values": frames[-1]["values"],
                    "frames": frames,
                    "range": range_payload,
                }
            )

        # Potential upgrades.
        en_pots = en_char.get("potentialRanks") or []
        potentials = []
        for index, pot in enumerate(zh_char.get("potentialRanks") or []):
            en_pot = en_pots[index] if index < len(en_pots) else {}
            potentials.append(
                {
                    "index": index + 1,
                    "description": en_pot.get("description") or pot.get("description") or "",
                    "descriptionZh": pot.get("description") or "",
                }
            )

        # Trust bonus (the final key frame is the 100% trust bonus).
        trust = None
        for frame in zh_char.get("favorKeyFrames") or []:
            bonuses = _bonus_rows_from_mapping(frame.get("data") or {})
            if bonuses:
                trust = {
                    "level": frame.get("level") or 0,
                    "bonuses": bonuses,
                }

        # Modules: equipment unlocks, lore, missions, and stage upgrades.
        zh_ue = self.uniequip_table or {}
        en_ue = self.en_uniequip_table or {}
        zh_be = self.battle_equip_table or {}
        en_be = self.en_battle_equip_table or {}
        zh_equip_dict = zh_ue.get("equipDict") or {}
        en_equip_dict = en_ue.get("equipDict") or {}
        zh_missions = zh_ue.get("missionList") or {}
        en_missions = en_ue.get("missionList") or {}
        modules = []
        for equip_id in (zh_ue.get("charEquip") or {}).get(char_id) or []:
            zh_equip = zh_equip_dict.get(equip_id) or {}
            en_equip = en_equip_dict.get(equip_id) or {}
            if not zh_equip and not en_equip:
                continue
            type_zh = " ".join(
                str(part)
                for part in (zh_equip.get("typeName1"), zh_equip.get("typeName2"))
                if part
            ) or "MODULE"
            type_en = " ".join(
                str(part)
                for part in (en_equip.get("typeName1"), en_equip.get("typeName2"))
                if part
            ) or type_zh

            mission_rows = []
            mission_ids = en_equip.get("missionList") or zh_equip.get("missionList") or []
            for mission_index, mission_id in enumerate(mission_ids):
                zh_mission = zh_missions.get(mission_id) or {}
                en_mission = en_missions.get(mission_id) or {}
                zh_desc = str(zh_mission.get("desc") or "").strip()
                en_desc = str(en_mission.get("desc") or "").strip()
                if not zh_desc and not en_desc:
                    continue
                mission_rows.append(
                    {
                        "index": mission_index + 1,
                        "text": en_desc or zh_desc,
                        "textZh": zh_desc or en_desc,
                    }
                )

            stages = []
            equip_costs = zh_equip.get("itemCost") or {}
            zh_stages = (zh_be.get(equip_id) or {}).get("phases") or []
            en_stages = (en_be.get(equip_id) or {}).get("phases") or []
            for stage_index, zh_stage in enumerate(zh_stages):
                en_stage = en_stages[stage_index] if stage_index < len(en_stages) else {}
                zh_parts = zh_stage.get("parts") or []
                en_parts = (en_stage or {}).get("parts") or []
                trait_zh_parts = []
                trait_en_parts = []
                for part_index, zh_part in enumerate(zh_parts):
                    en_part = en_parts[part_index] if part_index < len(en_parts) else {}
                    zh_text, zh_bb = _trait_part_text(zh_part)
                    en_text, en_bb = _trait_part_text(en_part)
                    if zh_text:
                        trait_zh_parts.append((zh_text, zh_bb))
                    if en_text:
                        trait_en_parts.append((en_text, en_bb))
                    elif zh_text:
                        trait_en_parts.append((zh_text, zh_bb))
                trait_en_html = "<br>".join(
                    render_description(text, bb)[0]
                    for text, bb in trait_en_parts
                    if text
                )
                trait_zh_html = "<br>".join(
                    render_description(text, bb)[0]
                    for text, bb in trait_zh_parts
                    if text
                )
                stages.append(
                    {
                        "level": zh_stage.get("equipLevel") or (stage_index + 1),
                        "trait_html": trait_en_html or trait_zh_html,
                        "trait_html_zh": trait_zh_html or trait_en_html,
                        "bonuses": _bonus_rows(zh_stage.get("attributeBlackboard") or []),
                        "cost": _item_rows(
                            equip_costs.get(str(stage_index + 1))
                            or equip_costs.get(str(zh_stage.get("equipLevel") or "")),
                            zh_items,
                            en_items,
                        ),
                    }
                )

            unlock_phase = (
                en_equip.get("unlockEvolvePhase")
                or zh_equip.get("unlockEvolvePhase")
                or ""
            )
            unlock_level = en_equip.get("unlockLevel")
            if unlock_level is None:
                unlock_level = zh_equip.get("unlockLevel")
            modules.append(
                {
                    "id": equip_id,
                    "name": en_equip.get("uniEquipName")
                    or zh_equip.get("uniEquipName")
                    or equip_id,
                    "nameZh": zh_equip.get("uniEquipName")
                    or en_equip.get("uniEquipName")
                    or equip_id,
                    "type": type_en,
                    "typeZh": type_zh,
                    "description": en_equip.get("uniEquipDesc")
                    or zh_equip.get("uniEquipDesc")
                    or "",
                    "descriptionZh": zh_equip.get("uniEquipDesc")
                    or en_equip.get("uniEquipDesc")
                    or "",
                    "unlockPhase": unlock_phase,
                    "unlockLevel": unlock_level or 0,
                    "missions": mission_rows,
                    "stages": stages,
                }
            )

        # Profile / lore sections from the operator archive.
        profile = _profile_rows(
            (self.handbook_info or {}).get("handbookDict") or {},
            (self.en_handbook_info or {}).get("handbookDict") or {},
            char_id,
        )
        gender, gender_zh = _parse_gender(
            _section_text(
                (self.handbook_info or {}).get("handbookDict") or {},
                char_id,
            ),
            _section_text(
                (self.en_handbook_info or {}).get("handbookDict") or {},
                char_id,
            ),
        )

        # Voice actors by language.
        zh_voice = (self.charword_table.get("voiceLangDict") or {}).get(char_id) or {}
        en_voice = (self.en_charword_table.get("voiceLangDict") or {}).get(char_id) or {}
        zh_langs = zh_voice.get("dict") or {}
        en_langs = en_voice.get("dict") or {}
        voice_actors = []
        for lang_key, lang_label in (
            ("JP", "JP"),
            ("CN_MANDARIN", "CN"),
            ("EN", "EN"),
            ("KR", "KR"),
            ("CN_TOPOLECT", "CN Dialect"),
        ):
            zh_names = [
                str(name)
                for name in ((zh_langs.get(lang_key) or {}).get("cvName") or [])
                if str(name).strip()
            ]
            en_names = [
                str(name)
                for name in ((en_langs.get(lang_key) or {}).get("cvName") or [])
                if str(name).strip()
            ]
            if not zh_names and not en_names:
                continue
            voice_actors.append(
                {
                    "lang": lang_label,
                    "name": ", ".join(en_names or zh_names),
                    "nameZh": ", ".join(zh_names or en_names),
                }
            )

        # Illustrator comes from the default skin's drawer list.
        artist = ""
        skins = (self.skin_table.get("charSkins") or {})
        ordered_skins = []
        default_skin = skins.get(f"{char_id}#1")
        if default_skin:
            ordered_skins.append(default_skin)
        ordered_skins.extend(
            skin for skin in skins.values() if skin is not default_skin
        )
        for skin in ordered_skins:
            if skin.get("charId") != char_id:
                continue
            artists = [
                str(name).strip()
                for name in ((skin.get("displaySkin") or {}).get("drawerList") or [])
                if str(name).strip()
            ]
            if artists:
                artist = ", ".join(dict.fromkeys(artists))
                break

        sub_id = op.get("subProfessionId") or ""
        zh_sub = (zh_ue.get("subProfDict") or {}).get(sub_id) or {}
        en_sub = (en_ue.get("subProfDict") or {}).get(sub_id) or {}

        # Faction resolves group -> nation -> team, matching the in-game archive.
        zh_teams = self.handbook_team_table or {}
        en_teams = self.en_handbook_team_table or {}
        zh_team = {}
        en_team = {}
        faction_id = ""
        for team_key in (
            zh_char.get("groupId") or en_char.get("groupId"),
            zh_char.get("nationId") or en_char.get("nationId"),
            zh_char.get("teamId") or en_char.get("teamId"),
        ):
            if not team_key:
                continue
            if team_key in zh_teams or team_key in en_teams:
                zh_team = zh_teams.get(team_key) or {}
                en_team = en_teams.get(team_key) or {}
                faction_id = str(team_key)
                break

        # Summoned tokens (if the operator has any) resolve to avatar textures
        # plus the same promotion stats the operator sheet exposes.
        summons = []
        for token_id in (zh_char.get("displayTokenDict") or {}):
            token_char = (self.character_table or {}).get(token_id) or (
                (self.char_patch_table or {}).get("patchChars") or {}
            ).get(token_id) or {}
            token_en = (self.en_character_table or {}).get(token_id) or {}
            token_name = (
                token_en.get("name")
                or token_char.get("appellation")
                or token_char.get("name")
                or token_id
            )
            token_stats = {}
            token_range = None
            for phase in reversed(token_char.get("phases") or []):
                frames = sorted(
                    phase.get("attributesKeyFrames") or [],
                    key=lambda frame: frame.get("level") or 1,
                )
                if not frames:
                    continue
                data = frames[-1].get("data") or {}
                token_stats = {
                    key: data.get(key)
                    for key, _label, _label_zh in _STAT_FIELDS
                    if data.get(key) is not None
                }
                token_range = _range_payload(
                    self.range_table or self.en_range_table,
                    str(phase.get("rangeId") or ""),
                )
                break
            summons.append(
                {
                    "id": token_id,
                    "name": token_name,
                    "nameZh": token_char.get("name") or token_name,
                    "stats": token_stats,
                    "range": token_range,
                }
            )

        return {
            **summary,
            "description": en_char.get("description") or zh_char.get("description") or "",
            "descriptionZh": zh_char.get("description") or "",
            "skills": skills,
            "talents": op["talentGroups"],
            "art": operator_art(char_id),
            "subProfession": en_sub.get("subProfessionName")
            or zh_sub.get("subProfessionName")
            or "",
            "subProfessionZh": zh_sub.get("subProfessionName")
            or en_sub.get("subProfessionName")
            or "",
            "faction": en_team.get("powerName") or zh_team.get("powerName") or "",
            "factionZh": zh_team.get("powerName") or en_team.get("powerName") or "",
            "factionId": faction_id,
            "summons": summons,
            "artist": artist,
            "gender": gender,
            "genderZh": gender_zh,
            "voiceActors": voice_actors,
            "stats": stats,
            "potentials": potentials,
            "trust": trust,
            "modules": modules,
            "profile": profile,
            "variants": self._operator_variants(char_id),
        }


def load_gamedata(force_reload: bool = False) -> GameData:
    global _gamedata
    with _gamedata_lock:
        if _gamedata is not None and not force_reload:
            return _gamedata
        if not gamedata_ready():
            raise RuntimeError("Game data is not downloaded yet.")
        _gamedata = GameData()
        return _gamedata


def bootstrap_gamedata() -> None:
    global _gamedata_error
    try:
        ensure_gamedata()
        load_gamedata(force_reload=True)
    except Exception as exc:
        _gamedata_error = f"{type(exc).__name__}: {exc}"
        LOG.exception("game data bootstrap failed")


# ---------------------------------------------------------------------------
# Music
# ---------------------------------------------------------------------------

MUSIC_REL = "audio/sound_beta_2/music"

_FOLDER_EVENT_ALIASES = {
    "sandbox_1": "act1sandbox",
    "rogue_1": "act12d6",  # Ceobe's Fungimist
    "a001": "1stact",  # Grani and the Knights' Treasure
    "v007": "act7d5",  # Stories of Afternoon
    "act74d8d0": "act13d5",  # Maria Nearl
    "act5un": "act5fun",  # April Fools typo folder
}

_SYNTHETIC_EVENTS = {
    # Main Theme Episodes (00 - 16)
    "obt": {"name": "Main Theme Ep. 00–05 & Launch OST", "type": "TYPE_MAINSS", "start": 1556640000},
    "static": {"name": "Episode 06: Partial Necrosis & Core Story", "type": "TYPE_MAINSS", "start": 1577116800},
    "act1d1d0": {"name": "Episode 06–07: Chernobog & FrostNova Battle", "type": "TYPE_MAINSS", "start": 1577116800},
    "act9d2d0": {"name": "Episode 07: The Birth of Tragedy", "type": "TYPE_MAINSS", "start": 1588262400},
    "act9d2d1": {"name": "Episode 07: Patriot Boss Finale", "type": "TYPE_MAINSS", "start": 1588262400},
    "act14d0d0": {"name": "Episode 08: Roaring Flare", "type": "TYPE_MAINSS", "start": 1604160000},
    "act22d0d0": {"name": "Episode 09: Stormwatch", "type": "TYPE_MAINSS", "start": 1631808000},
    "act27d0d0": {"name": "Episode 10: Shatterpoint", "type": "TYPE_MAINSS", "start": 1649865600},
    "act32d3d0": {"name": "Episode 11: Return to Mist", "type": "TYPE_MAINSS", "start": 1665417600},
    "act37d0d0": {"name": "Episode 12: All Quiet Under the Thunder", "type": "TYPE_MAINSS", "start": 1680710400},
    "act43d0": {"name": "Episode 13: The Whirlpool that is Passion", "type": "TYPE_MAINSS", "start": 1696694400},
    "act15main": {"name": "Episode 15: Dissociative Recombination", "type": "TYPE_MAINSS", "start": 1743955200},
    "act16main": {"name": "Episode 16: Awakening", "type": "TYPE_MAINSS", "start": 1759939200},
    # Integrated Strategies & Reclamation Algorithm
    "rogue_2": {"name": "IS#2: Phantom & Crimson Solitaire", "type": "ROGUELIKE", "start": 1641312000},
    "rogue_3": {"name": "IS#3: Mizuki & Caerula Arbor", "type": "ROGUELIKE", "start": 1664208000},
    "rogue_4": {"name": "IS#4: Expeditioner's Joklumarkar", "type": "ROGUELIKE", "start": 1689177600},
    "rogue_5": {"name": "IS#5: Sarkaz's Furnaceside Fables", "type": "ROGUELIKE", "start": 1721232000},
    "rogue_6": {"name": "IS#6: Integrated Strategies VI", "type": "ROGUELIKE", "start": 1752508800},
    "sandbox_2": {"name": "RA#2: Tales Within the Sand", "type": "ROGUELIKE", "start": 1706889600},
    # Contingency Contract (#1 - #12 & Battleplan #1 - #5)
    "act10d0d0": {"name": "Contingency Contract #1: Operation Pyrite", "type": "BOSS_RUSH", "start": 1591027200},
    "act16d0d0": {"name": "Contingency Contract #4: Operation Lead Seal", "type": "BOSS_RUSH", "start": 1610985600},
    "act18d5d0": {"name": "Contingency Contract #5: Operation Spectrum", "type": "BOSS_RUSH", "start": 1621008000},
    "act7rune": {"name": "Contingency Contract #7: Operation Pine Soot", "type": "BOSS_RUSH", "start": 1637510400},
    "act8rune": {"name": "Contingency Contract #8: Operation Dawnseeker", "type": "BOSS_RUSH", "start": 1645632000},
    "act9rune": {"name": "Contingency Contract #9: Operation Deepness", "type": "BOSS_RUSH", "start": 1652889600},
    "act10rune": {"name": "Contingency Contract #10: Operation Ashring", "type": "BOSS_RUSH", "start": 1661356800},
    "act11rune": {"name": "Contingency Contract #11: Operation Fake Waves", "type": "BOSS_RUSH", "start": 1668441600},
    "act12rune": {"name": "Contingency Contract #12: Operation Basepoint", "type": "BOSS_RUSH", "start": 1679328000},
    "act1crisisv2": {"name": "CC Battleplan #1: Operation Pyrolysis", "type": "BOSS_RUSH", "start": 1705334400},
    "act1crisisv2_2": {"name": "CC Battleplan #2: Operation Underdawn", "type": "BOSS_RUSH", "start": 1716393600},
    "act1crisisv2_3": {"name": "CC Battleplan #3: Operation Cinder", "type": "BOSS_RUSH", "start": 1726675200},
    "act1crisisv2_4": {"name": "CC Battleplan #4: Operation Arclight", "type": "BOSS_RUSH", "start": 1740009600},
    "act1crisisv2_5": {"name": "CC Battleplan #5", "type": "BOSS_RUSH", "start": 1755705600},
    "recalrune": {"name": "Contingency Contract Training & Recall", "type": "BOSS_RUSH", "start": 1748707200},
    # Crossovers, Specials, System & Beta
    "avemujica": {"name": "BanG Dream! Ave Mujica Crossover", "type": "CROSSOVER", "start": 1756915200},
    "character": {"name": "BanG Dream! Ave Mujica Stage Themes", "type": "CROSSOVER", "start": 1756915200},
    "museum": {"name": "Terra Historicus / Museum Exhibition", "type": "FESTIVAL", "start": 1747238400},
    "avg": {"name": "Story & Visual Novel Common Themes", "type": "SYSTEM", "start": 1556640000},
    "external": {"name": "RIIC Base & Furniture Audio Player", "type": "SYSTEM", "start": 1556640000},
    "ui": {"name": "UI & Lobby Themes", "type": "SYSTEM", "start": 1556640000},
    "general": {"name": "General System & Menu Themes", "type": "SYSTEM", "start": 1556640000},
    "title": {"name": "Title & Login Screen Themes", "type": "SYSTEM", "start": 1556640000},
    "beta1_180603": {"name": "Closed Beta Test I", "type": "BETA", "start": 1527955200},
    "beta2_180603": {"name": "Closed Beta Test II", "type": "BETA", "start": 1527955200},
    "beta3_181101": {"name": "Closed Beta III / Launch Eve", "type": "BETA", "start": 1541001600},
}

_MUSIC_NAME_RE = re.compile(r"^(.*?)\.[0-9a-fA-F]{6}\.ab$")


def _music_root() -> Optional[Path]:
    ar = asset_root()
    if not ar:
        return None
    root = ar / "audio" / "sound_beta_2" / "music"
    return root if root.exists() else None


def _event_for_folder(folder: str, activities: dict[str, dict]) -> Optional[dict]:
    if folder in _SYNTHETIC_EVENTS:
        info = _SYNTHETIC_EVENTS[folder]
        return {
            "id": folder,
            "name": info["name"],
            "type": info.get("type") or "BETA",
            "start": info["start"],
            "end": 0,
        }
    target = folder
    if target not in activities:
        alias = _FOLDER_EVENT_ALIASES.get(folder)
        if alias and alias in activities:
            target = alias
        else:
            # Music folders append a stage suffix (act13d0d0 -> act13d0).
            # Only accept a candidate that is a real activity id.
            candidate = folder
            while re.search(r"d\d$", candidate):
                candidate = candidate[:-2]
                if candidate in activities:
                    target = candidate
                    break
    info = activities.get(target)
    if not info:
        return None
    return {
        "id": target,
        "name": info.get("name") or target,
        "type": info.get("type") or "",
        "start": info.get("start") or 0,
        "end": info.get("end") or 0,
    }


_BOSS_CODENAME_RE = re.compile(
    r"(?:^|_)(?:"
    r"boss\d*|frostnova|patriot|talulah|mephisto|faust|crownslayer|skullshatterer|"
    r"mudrock|mandragora|steamknight|damazti|sanguinarch|theresis|kristen|anduin|"
    r"gertrude|kreide|witchking|isharmla|izumik|eikthyrnir|fremont|priestess|"
    r"bigbob|pompeii|ratking|blackknight|degenbrecher|zaaro|parvis|troupe|lucien|cresson"
    r")(?:$|_|\d)",
    re.IGNORECASE,
)
_BOSS_PHASE_RE = re.compile(
    r"(?:evolution(?:hard)?|_b[12]|_phase[123]|_p[23])$",
    re.IGNORECASE,
)
_NUMBERED_BAT_RE = re.compile(r"^(.*?)_0*(\d+)$", re.IGNORECASE)


def _load_audio_bank_tags() -> dict[str, set[str]]:
    """Map normalized audio asset stem -> bank/music IDs from optional ``audio_data.json``."""
    doc = _read_json(CACHE / "gamedata" / "audio_data.json", {})
    if not isinstance(doc, dict):
        return {}
    bank_to_ids: dict[str, set[str]] = {}
    for entry in doc.get("musics") or []:
        if not isinstance(entry, dict):
            continue
        bank = str(entry.get("bank") or "").strip().lower()
        mid = str(entry.get("id") or "").strip().lower()
        name = str(entry.get("name") or "").strip().lower()
        if bank:
            bucket = bank_to_ids.setdefault(bank, set())
            if mid:
                bucket.add(mid)
            if name:
                bucket.add(name)

    stem_tags: dict[str, set[str]] = {}
    for bank_entry in doc.get("bgmBanks") or []:
        if not isinstance(bank_entry, dict):
            continue
        bname = str(bank_entry.get("name") or "").strip().lower()
        tags = set(bank_to_ids.get(bname, ()))
        if bname:
            tags.add(bname)
        for key in ("intro", "loop"):
            asset = str(bank_entry.get(key) or "").strip().lower().replace("\\", "/")
            if not asset:
                continue
            stem = Path(asset).stem
            for suffix in ("_intro", "_loop2", "_loop"):
                if stem.endswith(suffix):
                    stem = stem[: -len(suffix)]
                    break
            if stem:
                stem_tags.setdefault(stem, set()).update(tags)
    return stem_tags


def _load_music_role_overrides() -> dict[str, str]:
    """Optional user overrides in ``data/music_role_overrides.json`` (base/rel -> role)."""
    doc = _read_json(DATA_DIR / "music_role_overrides.json", {})
    if not isinstance(doc, dict):
        return {}
    return {str(k).strip().lower(): str(v).strip() for k, v in doc.items() if k and v}


def _folder_boss_bases(bases: list[str]) -> set[str]:
    """Detect Boss OSTs among multiple battle tracks in the same event folder.

    Arknights Side Stories (``actXXside``) commonly ship ``..._01`` for normal
    stages and ``..._02`` (or ``m_bat2_...``) for the final Boss stage.  We only
    promote ``_02``+ / ``m_bat2_`` when a ``_01`` / ``m_bat1_`` battle track also
    exists in the same folder, avoiding false positives on single-track events.
    """
    bat_bases = [b for b in bases if b.lower().startswith(("m_bat", "bat_"))]
    if len(bat_bases) < 2:
        return set()

    bosses: set[str] = set()
    # Case 1: paired m_bat1_* and m_bat2_* in the same folder
    has_bat1 = any(b.lower().startswith("m_bat1_") for b in bat_bases)
    if has_bat1:
        for b in bat_bases:
            if b.lower().startswith("m_bat2_"):
                bosses.add(b.lower())

    # Case 2: numbered suffixes (..._01, ..._02, ...) in the same folder
    numbered: list[tuple[int, str]] = []
    for b in bat_bases:
        low = b.lower()
        # Strip _b1/_b2/evolution before checking stage track numbering
        cleaned = _BOSS_PHASE_RE.sub("", low)
        m = _NUMBERED_BAT_RE.match(cleaned)
        if m:
            numbered.append((int(m.group(2)), low))
    nums = {n for n, _ in numbered}
    if 1 in nums and max(nums) >= 2:
        max_n = max(nums)
        for n, low in numbered:
            if n == max_n:
                bosses.add(low)
    return bosses


def _music_track_role(
    base: str,
    rel: str = "",
    folder_boss_bases: Optional[set[str]] = None,
    bank_tags: Optional[dict[str, set[str]]] = None,
    overrides: Optional[dict[str, str]] = None,
) -> str:
    low = (base or "").lower()
    if overrides:
        hit = overrides.get(low) or overrides.get((rel or "").lower())
        if hit:
            return hit

    if low.startswith(("m_avg", "d_avg", "m_dia", "avg_")):
        return "Story"
    if low.startswith("furniture"):
        return "Base"
    if low.startswith(("m_sys", "sys_")):
        return "Menu"

    if "boss" in low:
        return "Boss"
    if bank_tags:
        tags = bank_tags.get(low) or set()
        if any("boss" in tag for tag in tags):
            return "Boss"
    if _BOSS_PHASE_RE.search(low):
        return "Boss"
    if _BOSS_CODENAME_RE.search(low):
        return "Boss"
    if folder_boss_bases and low in folder_boss_bases:
        return "Boss"

    if low.startswith(("m_bat", "bat_")):
        return "Battle"
    return "BGM"


def _prettify_music_name(base: str) -> str:
    name = base or ""
    for prefix in ("d_avg_", "m_boss_", "m_bat1_", "m_bat2_", "m_bat_", "bat_", "m_avg1_", "m_avg2_", "m_avg3_", "m_avg_", "m_dia_", "m_sys1_", "m_sys2_", "m_sys3_", "m_sys_"):
        if name.lower().startswith(prefix):
            name = name[len(prefix) :]
            break
    else:
        if name.startswith("m_"):
            name = name[2:]

    tag_suffix = ""
    if name.lower().endswith("evolutionhard"):
        name = name[:-13] + "_evolution"
        tag_suffix = " (Hard)"
    elif name.lower().endswith("evolution"):
        name = name[:-9] + "_evolution"

    for suffix in ("_animationintro", "_autoloop", "_intro", "_loop2", "_loop", "_b1", "_b2"):
        if name.lower().endswith(suffix):
            name = name[: -len(suffix)]
            break
    name = re.sub(r"([a-z])(\d+)$", r"\1 \2", name)
    name = name.replace("_", " ").strip()
    if not name:
        return base
    words = []
    for word in name.split():
        if word.isupper() and len(word) > 1:
            words.append(word)
        else:
            words.append(word[:1].upper() + word[1:])
    return " ".join(words) + tag_suffix


def _is_extra_music_bundle(rel: str, base: str, bank_tags: dict[str, set[str]]) -> bool:
    """Return True if an audio bundle outside ``music/`` is a BGM/music track."""
    low_rel = rel.lower()
    if "/voice" in low_rel:
        return False
    low = base.lower()
    if low.startswith(("m_", "bat_", "bgm_")):
        return True
    stem = low
    for suffix in ("_intro", "_loop2", "_loop"):
        if stem.endswith(suffix):
            stem = stem[: -len(suffix)]
            break
    return low in bank_tags or stem in bank_tags


def _extra_music_folder(rel: str, activities: dict[str, dict]) -> str:
    low = rel.lower()
    for pfx in ("audio/sound_beta_2/", "audio/"):
        if low.startswith(pfx):
            sub = rel[len(pfx) :]
            break
    else:
        sub = rel
    parts = [p for p in sub.split("/") if p]
    if len(parts) >= 3:
        cand = parts[1].lower()
        if cand in activities or cand in _SYNTHETIC_EVENTS or cand in _FOLDER_EVENT_ALIASES:
            return parts[1]
    if len(parts) >= 2:
        return parts[0]
    return "misc"


def _music_index() -> list[dict]:
    ar = asset_root()
    if not ar:
        return []
    gd = load_gamedata()
    activities = gd.activity_by_id
    prefix = MUSIC_REL + "/"
    audio_prefix = "audio/"
    bank_tags = _load_audio_bank_tags()

    # Collect local audio bundles across all active roots (deduplicated by logical name)
    local_rels: dict[str, str] = {}
    for rel, _path in _file_index.under((audio_prefix,)):
        local_rels[_strip_bundle_hash(rel)] = rel

    all_entries: list[tuple[str, bool]] = [(rel, True) for rel in local_rels.values()]

    # Include remote hot-update audio bundles when on-demand fetching is active
    if on_demand_enabled() and client_platform() == "Android":
        rm = _remote_manifest()
        if rm:
            for rem_rel in rm.ab_by_name:
                if rem_rel.startswith(audio_prefix) and rem_rel.endswith(".ab"):
                    log_key = _strip_bundle_hash(rem_rel)
                    if log_key not in local_rels:
                        all_entries.append((rem_rel, False))

    parsed_items: list[tuple[str, bool, str, str]] = []
    bases_by_folder: dict[str, list[str]] = {}
    for rel, is_local in all_entries:
        fname = rel.rsplit("/", 1)[-1]
        match = _MUSIC_NAME_RE.match(fname)
        base = match.group(1) if match else Path(fname).stem
        if rel.startswith(prefix):
            sub_rel = rel[len(prefix) :]
            parts = sub_rel.split("/")
            folder = parts[0] if len(parts) > 1 else "misc"
        else:
            if not _is_extra_music_bundle(rel, base, bank_tags):
                continue
            folder = _extra_music_folder(rel, activities)
        parsed_items.append((rel, is_local, folder, base))
        bases_by_folder.setdefault(folder, []).append(base)

    boss_by_folder = {
        folder: _folder_boss_bases(bases) for folder, bases in bases_by_folder.items()
    }
    overrides = _load_music_role_overrides()

    rows: list[dict] = []
    for rel, is_local, folder, base in parsed_items:
        event = _event_for_folder(folder, activities)
        start = event["start"] if event else 0
        event_name = event["name"] if event else folder
        ev_type = event["type"] if event else ""
        cat_key, cat_label, _minor = classify_music_category(ev_type, folder, event_name)
        date_text = _fmt_date(start)
        logical_id_src = _strip_bundle_hash(rel)
        rows.append(
            {
                "id": _sha1(logical_id_src)[:16],
                "rel": rel,
                "folder": folder,
                "base": base,
                "name": _prettify_music_name(base),
                "role": _music_track_role(
                    base,
                    rel=rel,
                    folder_boss_bases=boss_by_folder.get(folder),
                    bank_tags=bank_tags,
                    overrides=overrides,
                ),
                "eventId": event["id"] if event else folder,
                "eventName": event_name,
                "eventType": ev_type,
                "category": cat_key,
                "categoryLabel": cat_label,
                "year": date_text[:4] if len(date_text) >= 4 else "",
                "date": start,
                "dateText": date_text,
                "sort": start or 0,
                "local": is_local,
            }
        )
    rows.sort(
        key=lambda row: (
            0 if row["sort"] else 1,
            -row["sort"] if row["sort"] else 0,
            row["folder"],
            row["name"],
        )
    )
    return rows


_music_index_cache: Optional[tuple[tuple, list[dict]]] = None
_music_index_lock = threading.Lock()


def music_tracks() -> list[dict]:
    global _music_index_cache
    ar = asset_root()
    if not ar:
        return []
    root = _music_root()
    rm = _remote_manifest() if (on_demand_enabled() and client_platform() == "Android") else None
    stamp = (
        str(ar),
        _mtime(root) if root else 0.0,
        _file_index.count(),
        rm.res_version if rm else "",
        on_demand_enabled(),
        os.path.getmtime(CACHE / "gamedata" / "activity_table.json")
        if (CACHE / "gamedata" / "activity_table.json").exists()
        else 0,
        _mtime(CACHE / "gamedata" / "audio_data.json"),
        _mtime(DATA_DIR / "arknights_event_dates.json"),
        _mtime(DATA_DIR / "music_role_overrides.json"),
    )
    with _music_index_lock:
        if _music_index_cache and _music_index_cache[0] == stamp:
            return _music_index_cache[1]
        rows = _music_index()
        _music_index_cache = (stamp, rows)
        return rows


def music_track(track_id: str) -> Optional[dict]:
    return next((row for row in music_tracks() if row["id"] == track_id), None)


_audio_locks: dict[str, threading.Lock] = {}
_audio_locks_lock = threading.Lock()


def _track_lock(key: str) -> threading.Lock:
    with _audio_locks_lock:
        return _audio_locks.setdefault(key, threading.Lock())


def _load_audio_clips(path: Path) -> list[tuple[str, bytes]]:
    env = _load_unity(path)
    clips: list[tuple[str, bytes]] = []
    for obj in env.objects:
        if obj.type.name != "AudioClip":
            continue
        data = obj.read()
        samples = getattr(data, "samples", None) or {}
        if isinstance(samples, dict):
            for name, wav in samples.items():
                if wav:
                    clips.append((str(name), bytes(wav)))
        elif isinstance(samples, (bytes, bytearray)) and samples:
            clips.append((str(getattr(data, "m_Name", "audio")), bytes(samples)))
    clips.sort(key=lambda item: _clip_order(item[0]))
    return clips


def _clip_order(name: str) -> tuple[int, str]:
    low = name.lower()
    if low.endswith("_intro"):
        return (0, name)
    if low.endswith("_loop") or low.endswith("_loop2"):
        return (2, name)
    return (1, name)


def _combine_wavs(clips: list[tuple[str, bytes]], target: Path) -> None:
    """Concatenate WAV byte strings into one WAV when their formats match."""
    parsed = []
    for name, raw in clips:
        with wave.open(io.BytesIO(raw), "rb") as reader:
            params = reader.getparams()
            frames = reader.readframes(reader.getnframes())
        parsed.append((name, params, frames))

    first = parsed[0][1]
    compatible = all(
        (p.nchannels, p.sampwidth, p.framerate, p.comptype)
        == (first.nchannels, first.sampwidth, first.framerate, first.comptype)
        for _, p, _ in parsed
    )

    if compatible:
        with wave.open(str(target), "wb") as writer:
            writer.setnchannels(first.nchannels)
            writer.setsampwidth(first.sampwidth)
            writer.setframerate(first.framerate)
            for _, _, frames in parsed:
                writer.writeframes(frames)
        return

    # Fall back to ffmpeg for mismatched formats.
    ffmpeg = _ffmpeg()
    if not ffmpeg:
        raise RuntimeError("FFmpeg is required to combine audio clips with different formats.")
    temp_files = []
    try:
        for index, (name, raw) in enumerate(clips):
            temp = target.parent / f"{target.stem}.part{index}.wav"
            temp.write_bytes(raw)
            temp_files.append(temp)
        cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y"]
        for temp in temp_files:
            cmd += ["-i", str(temp)]
        filters = "".join(f"[{i}:a]" for i in range(len(temp_files)))
        filters += f"concat=n={len(temp_files)}:v=0:a=1[out]"
        cmd += ["-filter_complex", filters, "-map", "[out]", str(target)]
        subprocess.run(cmd, check=True, capture_output=True, timeout=600)
    finally:
        for temp in temp_files:
            temp.unlink(missing_ok=True)


def ensure_flac(track: dict) -> Path:
    path = find_bundle(track["rel"], allow_remote=True)
    if not path:
        raise FileNotFoundError(f"Bundle not found: {track['rel']}")
    key = _sha1(track["rel"], _mtime(path))
    out = CACHE / "music" / f"{key[:20]}.flac"
    if out.exists() and out.stat().st_size > 1024:
        return out
    ffmpeg = _ffmpeg()
    if not ffmpeg:
        raise RuntimeError("FFmpeg was not found. Put ffmpeg.exe in tools/ffmpeg/bin or set FFMPEG_PATH.")

    with _track_lock(key):
        if out.exists() and out.stat().st_size > 1024:
            return out
        clips = _load_audio_clips(path)
        if not clips:
            raise RuntimeError("This bundle does not contain an AudioClip.")
        tmp_wav = CACHE / "music" / "tmp" / f"{key[:20]}.wav"
        tmp_flac = CACHE / "music" / "tmp" / f"{key[:20]}.flac"
        try:
            _combine_wavs(clips, tmp_wav)
            album = track.get("eventName") or "Arknights Music"
            cmd = [
                ffmpeg,
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-i",
                str(tmp_wav),
                "-c:a",
                "flac",
                "-compression_level",
                "5",
                "-metadata",
                f"title={track.get('name') or track.get('base')}",
                "-metadata",
                "artist=Arknights",
                "-metadata",
                f"album={album}",
                "-metadata",
                f"comment={track.get('folder')}/{track.get('base')}",
                str(tmp_flac),
            ]
            if track.get("dateText"):
                cmd += ["-metadata", f"date={track['dateText'][:4]}"]
            subprocess.run(cmd, check=True, capture_output=True, timeout=900)
            if not tmp_flac.exists() or tmp_flac.stat().st_size <= 1024:
                raise RuntimeError("FFmpeg produced an empty FLAC.")
            tmp_flac.replace(out)
            return out
        finally:
            tmp_wav.unlink(missing_ok=True)
            tmp_flac.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# Art
# ---------------------------------------------------------------------------

DEFAULT_VARIANTS = [
    ("e1", "Base Art", ["_1"]),
    ("e1b", "Base Art (alt)", ["_1+"]),
    ("e2", "Elite 2", ["_2"]),
    ("e2b", "Elite 2 (background)", ["_2b"]),
]

_ART_BAD_NAME = re.compile(r"(\[alpha\]$|^build_|^illust_|_Material$|\[alpha\]b$)")
_CHIBI_BAD_NAME = re.compile(r"(\[alpha\]$|_Material$|\[alpha\]b$)")


def art_entries() -> list[dict]:
    gd = load_gamedata()
    skins = (gd.skin_table or {}).get("charSkins") or {}
    en_skins = (gd.en_skin_table or {}).get("charSkins") or {}
    entries: list[dict] = []

    for char_id, op in gd.operators.items():
        release = op["release"]
        base_artist = op.get("artist") or ""
        for variant, label, suffixes in DEFAULT_VARIANTS:
            suffix = suffixes[0]
            v_skin = skins.get(f"{char_id}#2") if variant in ("e2", "e2b") else skins.get(f"{char_id}#1")
            v_drawers = [
                str(d).strip()
                for d in (((v_skin or {}).get("displaySkin") or {}).get("drawerList") or [])
                if str(d).strip()
            ]
            v_artist = ", ".join(dict.fromkeys(v_drawers)) if v_drawers else base_artist
            v_dyn_id = str((v_skin or {}).get("dynIllustId") or "").strip() if variant == "e2" else ""
            entries.append(
                {
                    "id": f"{char_id}|{variant}|",
                    "charId": char_id,
                    "charName": op["name"],
                    "charNameZh": op.get("nameZh") or op["name"],
                    "stars": op["stars"],
                    "profession": op["profession"],
                    "kind": "default",
                    "variant": variant,
                    "skinId": "",
                    "skinKey": f"{char_id}#{variant}",
                    "dynIllustId": v_dyn_id,
                    "label": label,
                    "skinName": "",
                    "skinGroupName": "",
                    "artist": v_artist,
                    "date": release["timestamp"] or 0,
                    "dateText": release["date"],
                    "patch": release["patch"],
                    "bundles": [f"chararts/{char_id}.ab"],
                    "prefixes": [char_id + suffix],
                }
            )
            if v_dyn_id:
                entries.append(
                    {
                        "id": f"{char_id}|l2d|{v_dyn_id}",
                        "charId": char_id,
                        "charName": op["name"],
                        "charNameZh": op.get("nameZh") or op["name"],
                        "stars": op["stars"],
                        "profession": op["profession"],
                        "kind": "l2d",
                        "variant": "e2",
                        "skinId": "",
                        "skinKey": f"{char_id}#2",
                        "dynIllustId": v_dyn_id,
                        "label": "Elite 2 · Live2D",
                        "skinName": "",
                        "skinGroupName": "",
                        "artist": v_artist,
                        "date": release["timestamp"] or 0,
                        "dateText": release["date"],
                        "patch": release["patch"],
                        "bundles": [f"arts/dynchars/{v_dyn_id.lower()}.ab"],
                        "prefixes": [char_id + "_2"],
                    }
                )
        entries.append(
            {
                "id": f"{char_id}|chibi|",
                "charId": char_id,
                "charName": op["name"],
                "charNameZh": op.get("nameZh") or op["name"],
                "stars": op["stars"],
                "profession": op["profession"],
                "kind": "chibi",
                "variant": "chibi",
                "skinId": "",
                "skinKey": f"{char_id}#chibi",
                "label": "Chibi Spine",
                "skinName": "",
                "skinGroupName": "",
                "artist": base_artist,
                "date": release["timestamp"] or 0,
                "dateText": release["date"],
                "patch": release["patch"],
                "bundles": [f"charpack/{char_id}.ab", f"chararts/{char_id}.ab"],
                "prefixes": [char_id, f"build_{char_id}"],
            }
        )

    for skin_key, skin in skins.items():
        if "@" not in skin_key:
            continue
        char_id, skin_id = skin_key.split("@", 1)
        op = gd.operators.get(char_id)
        if not op:
            continue
        display = skin.get("displaySkin") or {}
        en_display = (en_skins.get(skin_key) or {}).get("displaySkin") or {}
        skin_name = en_display.get("skinName") or display.get("skinName") or ""
        group_name = en_display.get("skinGroupName") or display.get("skinGroupName") or ""
        if not skin_name:
            continue
        if str(display.get("skinGroupId") or "").startswith("ILLUST_"):
            continue
        s_drawers = [
            str(d).strip()
            for d in (en_display.get("drawerList") or display.get("drawerList") or [])
            if str(d).strip()
        ]
        s_artist = ", ".join(dict.fromkeys(s_drawers)) if s_drawers else (op.get("artist") or "")
        get_time = display.get("getTime") or 0
        date_ts = get_time or op["release"]["timestamp"] or 0
        prefix = f"{char_id}_{skin_id.replace('@', '_')}"
        s_dyn_id = str(skin.get("dynIllustId") or "").strip()
        entries.append(
            {
                "id": f"{char_id}|skin|{skin_id}",
                "charId": char_id,
                "charName": op["name"],
                "charNameZh": op.get("nameZh") or op["name"],
                "stars": op["stars"],
                "profession": op["profession"],
                "kind": "skin",
                "variant": "skin",
                "skinId": skin_id,
                "skinKey": skin_key,
                "dynIllustId": s_dyn_id,
                "label": skin_name,
                "skinName": skin_name,
                "skinGroupName": group_name,
                "artist": s_artist,
                "date": date_ts,
                "dateText": _fmt_date(date_ts),
                "patch": _fmt_date(get_time) if get_time else op["release"]["patch"],
                "bundles": [f"skinpack/{char_id}.ab", f"chararts/{char_id}.ab"],
                "prefixes": [prefix],
            }
        )
        if s_dyn_id:
            entries.append(
                {
                    "id": f"{char_id}|l2d|{s_dyn_id}",
                    "charId": char_id,
                    "charName": op["name"],
                    "charNameZh": op.get("nameZh") or op["name"],
                    "stars": op["stars"],
                    "profession": op["profession"],
                    "kind": "l2d",
                    "variant": "skin",
                    "skinId": skin_id,
                    "skinKey": skin_key,
                    "dynIllustId": s_dyn_id,
                    "label": f"{skin_name} · Live2D",
                    "skinName": skin_name,
                    "skinGroupName": group_name,
                    "artist": s_artist,
                    "date": date_ts,
                    "dateText": _fmt_date(date_ts),
                    "patch": _fmt_date(get_time) if get_time else op["release"]["patch"],
                    "bundles": [f"arts/dynchars/{s_dyn_id.lower()}.ab"],
                    "prefixes": [prefix],
                }
            )

    entries.sort(
        key=lambda e: (
            0 if e["date"] else 1,
            -(e["date"] or 0),
            e["charName"],
            e["label"],
        )
    )
    return entries


_art_entries_cache: Optional[tuple[tuple, list[dict]]] = None
_art_entries_lock = threading.Lock()


def _art_entries_stamp() -> tuple:
    names = ["character_table.json", "skin_table.json", "releasever.json", "char_patch_table.json"]
    return tuple(
        _mtime(CACHE / "gamedata" / name) for name in names
    ) + (
        _mtime(CACHE / "gamedata" / "en" / "skin_table.json"),
        asset_root() is not None,
    )


def _cached_art_rows() -> list[dict]:
    """Cached operator and skin artwork entries (without event CGs)."""
    global _art_entries_cache
    stamp = _art_entries_stamp()
    with _art_entries_lock:
        if _art_entries_cache and _art_entries_cache[0] == stamp:
            return _art_entries_cache[1]
        rows = art_entries()
        _art_entries_cache = (stamp, rows)
        return rows


def get_art_entries() -> list[dict]:
    # Event CGs are indexed separately (and may still be scanning), so append
    # them after the cached operator/skin rows.
    return _cached_art_rows() + get_cg_entries()


_bundle_textures_lock = threading.RLock()
_bundle_textures: dict[str, tuple[float, dict[str, tuple[int, int]]]] = {}


def _scan_textures(rel: str, allow_remote: bool = False) -> dict[str, tuple[int, int]]:
    path = find_bundle(rel, allow_remote=allow_remote)
    if not path:
        return {}
    stamp = _mtime(path)
    with _bundle_textures_lock:
        cached = _bundle_textures.get(rel)
        if cached and cached[0] == stamp:
            return cached[1]

    found: dict[str, tuple[int, int]] = {}
    try:
        env = _load_unity(path)
        for obj in env.objects:
            if obj.type.name != "Texture2D":
                continue
            # read_typetree is much faster than obj.read(): it returns the
            # metadata we need without decoding the texture pixels.
            try:
                data = obj.read_typetree()
            except Exception:
                try:
                    data = obj.read()
                    data = {
                        "m_Name": getattr(data, "m_Name", ""),
                        "m_Width": getattr(data, "m_Width", 0),
                        "m_Height": getattr(data, "m_Height", 0),
                    }
                except Exception:
                    continue
            name = str(data.get("m_Name") or "")
            if not name:
                continue
            dims = (int(data.get("m_Width") or 0), int(data.get("m_Height") or 0))
            old = found.get(name)
            if old is None or dims[0] * dims[1] > old[0] * old[1]:
                found[name] = dims
    except Exception:
        LOG.exception("failed to scan textures in %s", rel)
    with _bundle_textures_lock:
        _bundle_textures[rel] = (stamp, found)
    return found


def _pick_texture(
    prefixes: list[str],
    textures: dict[str, tuple[int, int]],
    bad_re: re.Pattern = _ART_BAD_NAME,
) -> Optional[str]:
    # Exact match first, largest duplicate wins.
    for prefix in prefixes:
        candidates = [
            name
            for name in textures
            if name == prefix and not bad_re.search(name)
        ]
        if candidates:
            return max(candidates, key=lambda n: textures[n][0] * textures[n][1])
    # Tolerate skin textures ending in "b" (background layer).
    for prefix in prefixes:
        candidates = [
            name
            for name in textures
            if name.startswith(prefix)
            and not bad_re.search(name)
            and name[len(prefix) :] in ("", "b")
        ]
        if candidates:
            return max(candidates, key=lambda n: textures[n][0] * textures[n][1])
    return None


def resolve_art(char_id: str, variant: str, skin_id: str = "", allow_remote: bool = False) -> Optional[dict]:
    bad_re = _ART_BAD_NAME
    if variant == "skin":
        bundles = [f"skinpack/{char_id}.ab", f"chararts/{char_id}.ab"]
        prefix = f"{char_id}_{skin_id.replace('@', '_')}"
        prefixes = [prefix]
    elif variant == "chibi":
        bundles = [f"charpack/{char_id}.ab", f"chararts/{char_id}.ab"]
        prefixes = [char_id, f"build_{char_id}"]
        bad_re = _CHIBI_BAD_NAME
    else:
        target_variant = "e1" if variant == "e0" else variant
        bundles = [f"chararts/{char_id}.ab"]
        suffix = next((suffix for key, _, suffixes in DEFAULT_VARIANTS if key == target_variant for suffix in suffixes), "_1")
        prefixes = [char_id + suffix] if suffix else [char_id + "_1"]

    for rel in bundles:
        if not find_bundle(rel, allow_remote=allow_remote):
            continue
        textures = _scan_textures(rel, allow_remote=allow_remote)
        name = _pick_texture(prefixes, textures, bad_re=bad_re)
        if name:
            width, height = textures[name]
            return {
                "rel": rel,
                "texture": name,
                "width": width,
                "height": height,
            }
    return None


_OPERATOR_ART_FIELDS = (
    "id", "charId", "charName", "kind", "variant", "skinId", "dynIllustId",
    "label", "skinName", "skinGroupName", "dateText", "patch",
)


def operator_art(char_id: str) -> list[dict]:
    """Elite 1, Elite 2, and available skins for the operator info panel."""
    gd = load_gamedata()
    op = gd.operators.get(char_id)
    if not op:
        return []
    stars = int(op.get("stars") or 0)
    rows: list[dict] = []
    for entry in _cached_art_rows():
        if entry.get("charId") != char_id:
            continue
        kind = entry.get("kind")
        variant = entry.get("variant")
        if kind == "default":
            if variant not in ("e1", "e2"):
                continue
            if resolve_art(char_id, variant, allow_remote=False):
                pass
            elif _remote_bundle_exists(f"chararts/{char_id}.ab"):
                # Avoid downloading every operator bundle during detail view:
                # 4★+ operators have Elite 2 art; 3★ operators only have initial/E1 portrait.
                if variant == "e2" and stars < 4:
                    continue
                if variant == "e1":
                    # Most operators use E0 + E2 splash art; only Amiya/special operators carry a separate _1 splash
                    if char_id != "char_002_amiya":
                        continue
            else:
                continue
        elif kind == "skin":
            skin_id = entry.get("skinId") or ""
            if resolve_art(char_id, "skin", skin_id, allow_remote=False):
                pass
            elif _remote_bundle_exists(f"skinpack/{char_id}.ab") or _remote_bundle_exists(f"chararts/{char_id}.ab"):
                pass
            else:
                continue
        else:
            continue
        rows.append({field: entry.get(field) for field in _OPERATOR_ART_FIELDS})
    return rows


_art_locks: dict[str, threading.Lock] = {}
_art_locks_lock = threading.Lock()


def _art_lock(key: str) -> threading.Lock:
    with _art_locks_lock:
        return _art_locks.setdefault(key, threading.Lock())


def _ensure_fmod_available() -> None:
    """UnityPy's export package imports ``fmod_toolkit`` even for textures.

    The FMOD runtime is only needed for Unity audio clips.  When it cannot be
    loaded (for example a frozen build without the native DLL), register a
    placeholder module so artwork decoding still works.
    """
    if "fmod_toolkit" in sys.modules:
        return
    try:
        import fmod_toolkit  # noqa: F401
    except Exception:
        import types

        LOG.warning("fmod_toolkit unavailable; Unity audio decoding is disabled")
        stub = types.ModuleType("fmod_toolkit")
        stub.__doc__ = "Placeholder: FMOD audio decoding is unavailable."
        sys.modules["fmod_toolkit"] = stub


def _load_texture_image(env, name: str):
    from PIL import Image

    _ensure_fmod_available()

    # Reading every Texture2D with obj.read() decodes all of the bundle's
    # pixels.  Use the cheap typetree pass to locate the requested texture
    # (and its optional alpha companion), then decode only those objects.
    target_obj = None
    alpha_obj = None
    target_area = -1
    alpha_area = -1
    alpha_name = name + "[alpha]"
    for obj in env.objects:
        if obj.type.name != "Texture2D":
            continue
        try:
            meta = obj.read_typetree()
        except Exception:
            continue
        tex_name = str(meta.get("m_Name") or "")
        if tex_name != name and tex_name != alpha_name:
            continue
        area = int(meta.get("m_Width") or 0) * int(meta.get("m_Height") or 0)
        if tex_name == name:
            if area > target_area:
                target_obj, target_area = obj, area
        elif area > alpha_area:
            alpha_obj, alpha_area = obj, area
    if target_obj is None:
        return None

    try:
        data = target_obj.read()
        image = data.image
    except Exception:
        LOG.exception("failed to decode texture %s", name)
        return None
    if image is None:
        return None
    image = image.convert("RGBA")

    # Some art textures store RGB and keep the real alpha in a companion
    # "[alpha]" texture.  The companion is a grayscale mask, so the mask lives
    # in its luminance/red channel -- *not* its alpha channel (which is opaque).
    if alpha_obj is not None:
        try:
            alpha_data = alpha_obj.read()
            alpha_image = alpha_data.image
            if alpha_image is not None:
                alpha_image = alpha_image.convert("RGBA")
                alpha_min, _alpha_max = image.getchannel("A").getextrema()
                # The baked textures are effectively opaque (255/254); genuine
                # cut-outs carry their own alpha and should be left alone.
                if alpha_min >= 250:
                    mask = alpha_image.convert("L")
                    if mask.size != image.size:
                        mask = mask.resize(image.size, Image.Resampling.LANCZOS)
                    image.putalpha(mask)
        except Exception:
            LOG.exception("failed to apply alpha mask for %s", name)
    return image


def _art_cache_key(resolved: dict) -> str:
    return _sha1(resolved["rel"], resolved["texture"], _mtime(find_bundle(resolved["rel"]) or Path(".")))[:24]


def art_image_path(char_id: str, variant: str, skin_id: str = "") -> Optional[Path]:
    resolved = resolve_art(char_id, variant, skin_id, allow_remote=True)
    if not resolved:
        return None
    key = _art_cache_key(resolved)
    out = CACHE / "art" / "full" / f"{key}.png"
    if out.exists() and out.stat().st_size > 256:
        return out
    with _art_lock(key):
        if out.exists() and out.stat().st_size > 256:
            return out
        path = find_bundle(resolved["rel"], allow_remote=True)
        if not path:
            return None
        env = _load_unity(path)
        image = _load_texture_image(env, resolved["texture"])
        if image is None:
            return None
        image.save(out, "PNG", optimize=False, compress_level=6)
        return out


def art_thumb_path(char_id: str, variant: str, skin_id: str = "", max_size: int = 480) -> Optional[Path]:
    resolved = resolve_art(char_id, variant, skin_id, allow_remote=True)
    if not resolved:
        return None
    key = _art_cache_key(resolved)
    out = CACHE / "art" / "thumbs" / f"{key}_{max_size}.webp"
    if out.exists() and out.stat().st_size > 128:
        return out
    with _art_lock(key + f":{max_size}"):
        if out.exists() and out.stat().st_size > 128:
            return out
        full = art_image_path(char_id, variant, skin_id)
        if not full:
            return None
        from PIL import Image

        with Image.open(full) as image:
            image = image.convert("RGBA")
            bbox = image.getchannel("A").getbbox()
            if bbox:
                pad = 8
                image = image.crop(
                    (
                        max(0, bbox[0] - pad),
                        max(0, bbox[1] - pad),
                        min(image.width, bbox[2] + pad),
                        min(image.height, bbox[3] + pad),
                    )
                )
            image.thumbnail((max_size, max_size), Image.Resampling.LANCZOS)
            image.save(out, "WEBP", quality=85, method=4)
        return out


_PORTRAIT_BUNDLE_PREFIX = "spritepack/char_portrait_"
_PORTRAIT_INDEX_VERSION = 2
_PORTRAIT_INDEX_FILE = CACHE / "art" / "portrait_index.json"

# spritepack/char_portrait_* textures are tiny 180x360 busts named after the
# operator, e.g. char_002_amiya_1 (E0), char_002_amiya_1+ (E1) and
# char_002_amiya_2 (E2).  Skin portraits use char_002_amiya_<skin>#<n> and are
# intentionally ignored for the operator grid.
_PORTRAIT_NAME_RE = re.compile(r"^(?P<base>.+)_(?P<variant>1\+|1|2)$")
# Operator cards default to Elite 1 art, then initial art, then Elite 2.
_PORTRAIT_VARIANT_RANK = {"1+": 0, "1": 1, "2": 2}

_portrait_index_lock = threading.RLock()
_portrait_index_data: Optional[dict[str, dict]] = None


def _portrait_bundles() -> list[tuple[str, Path]]:
    return sorted(_file_index.under((_PORTRAIT_BUNDLE_PREFIX,)), key=lambda row: row[0])


def _portrait_bundle_stamp(rows: list[tuple[str, Path]]) -> dict[str, float]:
    return {rel: round(_mtime(path), 3) for rel, path in rows}


def _build_portrait_index(rows: list[tuple[str, Path]], stamp: dict[str, float]) -> dict[str, dict]:
    best: dict[str, dict] = {}
    for rel, _path in rows:
        for name, dims in _scan_textures(rel).items():
            match = _PORTRAIT_NAME_RE.match(name)
            if not match:
                continue
            base = match.group("base")
            if base.startswith("sp_"):
                continue
            rank = _PORTRAIT_VARIANT_RANK[match.group("variant")]
            area = int(dims[0]) * int(dims[1])
            current = best.get(base)
            if current is None or (rank, -area) < (current["rank"], -current["area"]):
                best[base] = {
                    "rel": rel,
                    "texture": name,
                    "rank": rank,
                    "area": area,
                }
    portraits = {
        char_id: {"rel": item["rel"], "texture": item["texture"]}
        for char_id, item in best.items()
    }
    _write_json(
        _PORTRAIT_INDEX_FILE,
        {"version": _PORTRAIT_INDEX_VERSION, "bundles": stamp, "portraits": portraits},
    )
    return portraits


def _load_portrait_index() -> dict[str, dict]:
    global _portrait_index_data
    with _portrait_index_lock:
        if _portrait_index_data is not None:
            return _portrait_index_data
        rows = _portrait_bundles()
        stamp = _portrait_bundle_stamp(rows)
        cached = _read_json(_PORTRAIT_INDEX_FILE, {})
        if (
            isinstance(cached, dict)
            and cached.get("version") == _PORTRAIT_INDEX_VERSION
            and cached.get("bundles") == stamp
        ):
            portraits = {}
            for char_id, item in (cached.get("portraits") or {}).items():
                if isinstance(item, dict) and item.get("rel") and item.get("texture"):
                    portraits[str(char_id)] = {
                        "rel": str(item["rel"]),
                        "texture": str(item["texture"]),
                    }
            if portraits:
                _portrait_index_data = portraits
                return portraits
        _portrait_index_data = _build_portrait_index(rows, stamp)
        return _portrait_index_data


def portrait_source(char_id: str) -> Optional[dict]:
    return _load_portrait_index().get(char_id)


def portrait_thumb_path(char_id: str, max_size: int = 320) -> Optional[Path]:
    source = portrait_source(char_id)
    if not source:
        return None
    path = find_bundle(source["rel"])
    if not path:
        return None
    key = _sha1(source["rel"], source["texture"], _mtime(path), max_size)[:24]
    out = CACHE / "art" / "portraits" / f"{key}.webp"
    if out.exists() and out.stat().st_size > 128:
        return out
    with _art_lock(key):
        if out.exists() and out.stat().st_size > 128:
            return out
        env = _load_unity(path)
        image = _load_texture_image(env, source["texture"])
        if image is None:
            return None
        from PIL import Image

        image = image.convert("RGBA")
        width, height = image.size
        # Portraits are 1:2 busts.  The cards use a 3:4 frame, so keep the top
        # head-and-torso crop instead of the whole body.
        crop_height = min(height, max(1, round(width * 4 / 3)))
        image = image.crop((0, 0, width, crop_height))
        image.thumbnail((max_size, max_size * 4 // 3), Image.Resampling.LANCZOS)
        out.parent.mkdir(parents=True, exist_ok=True)
        image.save(out, "WEBP", quality=88, method=4)
    return out


def avatar_path(char_id: str) -> Optional[Path]:
    # Operator cards use the client's portrait busts, not the full splash art.
    # The portrait index is ordered to prefer the Elite 1 bust.
    path = portrait_thumb_path(char_id)
    if path:
        return path
    for variant in ("e1", "e1b", "e0", "e2", "e2b"):
        path = art_thumb_path(char_id, variant, max_size=200)
        if path:
            return path
    return None


# ---------------------------------------------------------------------------
# Module icons
# ---------------------------------------------------------------------------

_MODULE_ICON_PREFIX = "spritepack/ui_equip_big_img_hub_"
_MODULE_ICON_INDEX_VERSION = 1
_MODULE_ICON_INDEX_FILE = CACHE / "art" / "module_icon_index.json"
_module_icon_lock = threading.RLock()
_module_icon_index: Optional[dict[str, dict]] = None


def _module_icon_bundles() -> list[tuple[str, Path]]:
    return sorted(_file_index.under((_MODULE_ICON_PREFIX,)), key=lambda row: row[0])


def _build_module_icon_index(
    rows: list[tuple[str, Path]], stamp: dict[str, float]
) -> dict[str, dict]:
    mapping: dict[str, dict] = {}
    for rel, _path in rows:
        for name in _scan_textures(rel):
            if name.startswith("uniequip_"):
                mapping.setdefault(name, {"rel": rel, "texture": name})
    _write_json(
        _MODULE_ICON_INDEX_FILE,
        {"version": _MODULE_ICON_INDEX_VERSION, "bundles": stamp, "icons": mapping},
    )
    return mapping


def _load_module_icon_index() -> dict[str, dict]:
    global _module_icon_index
    with _module_icon_lock:
        if _module_icon_index is not None:
            return _module_icon_index
        rows = _module_icon_bundles()
        if not rows:
            _module_icon_index = {}
            return _module_icon_index
        stamp = {rel: round(_mtime(path), 3) for rel, path in rows}
        cached = _read_json(_MODULE_ICON_INDEX_FILE, {})
        if (
            isinstance(cached, dict)
            and cached.get("version") == _MODULE_ICON_INDEX_VERSION
            and cached.get("bundles") == stamp
        ):
            icons = {}
            for equip_id, item in (cached.get("icons") or {}).items():
                if isinstance(item, dict) and item.get("rel") and item.get("texture"):
                    icons[str(equip_id)] = {
                        "rel": str(item["rel"]),
                        "texture": str(item["texture"]),
                    }
            if icons:
                _module_icon_index = icons
                return icons
        _module_icon_index = _build_module_icon_index(rows, stamp)
        return _module_icon_index


def module_icon_path(equip_id: str, max_size: int = 256) -> Optional[Path]:
    source = _load_module_icon_index().get(equip_id)
    if not source:
        return None
    path = find_bundle(source["rel"])
    if not path:
        return None
    key = _sha1(source["rel"], source["texture"], _mtime(path), max_size)[:24]
    out = CACHE / "art" / "modules" / f"{key}.webp"
    if out.exists() and out.stat().st_size > 128:
        return out
    with _art_lock(key):
        if out.exists() and out.stat().st_size > 128:
            return out
        env = _load_unity(path)
        image = _load_texture_image(env, source["texture"])
        if image is None:
            return None
        from PIL import Image

        image = image.convert("RGBA")
        image.thumbnail((max_size, max_size), Image.Resampling.LANCZOS)
        out.parent.mkdir(parents=True, exist_ok=True)
        image.save(out, "WEBP", quality=90, method=4)
        return out


# ---------------------------------------------------------------------------
# Material icons
# ---------------------------------------------------------------------------

_ITEM_ICON_PREFIX = "arts/ui_item_icons_"
_ITEM_ICON_INDEX_VERSION = 1
_ITEM_ICON_INDEX_FILE = CACHE / "art" / "item_icon_index.json"
_item_icon_lock = threading.RLock()
_item_icon_index: Optional[dict[str, dict]] = None


def _item_icon_bundles() -> list[tuple[str, Path]]:
    return sorted(_file_index.under((_ITEM_ICON_PREFIX,)), key=lambda row: row[0])


def _build_item_icon_index(
    rows: list[tuple[str, Path]], stamp: dict[str, float]
) -> dict[str, dict]:
    mapping: dict[str, dict] = {}
    for rel, _path in rows:
        for name in _scan_textures(rel):
            mapping.setdefault(name.lower(), {"rel": rel, "texture": name})
    _write_json(
        _ITEM_ICON_INDEX_FILE,
        {"version": _ITEM_ICON_INDEX_VERSION, "bundles": stamp, "icons": mapping},
    )
    return mapping


def _load_item_icon_index() -> dict[str, dict]:
    global _item_icon_index
    with _item_icon_lock:
        if _item_icon_index is not None:
            return _item_icon_index
        rows = _item_icon_bundles()
        if not rows:
            _item_icon_index = {}
            return _item_icon_index
        stamp = {rel: round(_mtime(path), 3) for rel, path in rows}
        cached = _read_json(_ITEM_ICON_INDEX_FILE, {})
        if (
            isinstance(cached, dict)
            and cached.get("version") == _ITEM_ICON_INDEX_VERSION
            and cached.get("bundles") == stamp
        ):
            icons = {
                str(key).lower(): {"rel": str(item["rel"]), "texture": str(item["texture"])}
                for key, item in (cached.get("icons") or {}).items()
                if isinstance(item, dict) and item.get("rel") and item.get("texture")
            }
            if icons:
                _item_icon_index = icons
                return icons
        _item_icon_index = _build_item_icon_index(rows, stamp)
        return _item_icon_index


def item_icon_path(icon_id: str, max_size: int = 96) -> Optional[Path]:
    lookup = str(icon_id or "").strip().lower()
    if not lookup:
        return None
    source = _load_item_icon_index().get(lookup)
    if not source:
        return None
    path = find_bundle(source["rel"])
    if not path:
        return None
    key = _sha1(source["rel"], source["texture"], _mtime(path), max_size)[:24]
    out = CACHE / "art" / "items" / f"{key}.webp"
    if out.exists() and out.stat().st_size > 128:
        return out
    with _art_lock(key):
        if out.exists() and out.stat().st_size > 128:
            return out
        env = _load_unity(path)
        image = _load_texture_image(env, source["texture"])
        if image is None:
            return None
        from PIL import Image

        image = image.convert("RGBA")
        image.thumbnail((max_size, max_size), Image.Resampling.LANCZOS)
        out.parent.mkdir(parents=True, exist_ok=True)
        image.save(out, "WEBP", quality=90, method=4)
        return out


# ---------------------------------------------------------------------------
# Operator sigil icons (class, subclass, faction, potential, summons, skills)
# ---------------------------------------------------------------------------

_OPERATOR_ICON_INDEX_VERSION = 1
_OPERATOR_ICON_INDEX_FILE = CACHE / "art" / "operator_icon_index.json"

# Each category maps a game-data key to a texture in one of the client's icon
# atlases.  Prefixes are broad enough to survive hash changes in bundle names.
_OPERATOR_ICON_SPECS: dict[str, tuple[tuple[str, ...], "re.Pattern[str]", bool]] = {
    "profession": (
        ("arts/profession_large_hub.",),
        re.compile(r"^icon_profession_(?P<key>.+)_large$"),
        True,
    ),
    "subclass": (
        ("spritepack/ui_sub_profession_icon_hub_",),
        re.compile(r"^sub_(?P<key>.+)_icon$"),
        False,
    ),
    "faction": (
        ("spritepack/ui_camp_logo_",),
        re.compile(r"^logo_(?P<key>.+)$"),
        True,
    ),
    "potential": (
        ("arts/potential_hub.",),
        re.compile(r"^potential_(?P<key>\d+)$"),
        False,
    ),
    "token": (
        ("spritepack/ui_char_avatar_",),
        re.compile(r"^(?P<key>token_[^#]+)$"),
        False,
    ),
    "skill": (
        ("spritepack/skill_icons_",),
        re.compile(r"^skill_icon_(?P<key>.+)$"),
        False,
    ),
}

_OPERATOR_ICON_KINDS = tuple(_OPERATOR_ICON_SPECS)
_OPERATOR_ICON_MAX = {
    "profession": 128,
    "subclass": 96,
    "faction": 200,
    "potential": 128,
    "token": 180,
    "skill": 128,
}

_operator_icon_lock = threading.RLock()
_operator_icon_index: Optional[dict[str, dict[str, dict]]] = None


def _operator_icon_bundles() -> list[tuple[str, Path]]:
    prefixes = tuple(
        prefix for spec in _OPERATOR_ICON_SPECS.values() for prefix in spec[0]
    )
    return sorted(_file_index.under(prefixes), key=lambda row: row[0])


def _build_operator_icon_index(
    rows: list[tuple[str, Path]], stamp: dict[str, float]
) -> dict[str, dict[str, dict]]:
    mapping: dict[str, dict[str, dict]] = {kind: {} for kind in _OPERATOR_ICON_SPECS}
    for rel, _path in rows:
        for kind, (prefixes, pattern, lowered) in _OPERATOR_ICON_SPECS.items():
            if not rel.startswith(prefixes):
                continue
            for name in _scan_textures(rel):
                match = pattern.match(name)
                if not match:
                    continue
                key = match.group("key")
                if lowered:
                    key = key.lower()
                mapping[kind].setdefault(key, {"rel": rel, "texture": name})
    _write_json(
        _OPERATOR_ICON_INDEX_FILE,
        {"version": _OPERATOR_ICON_INDEX_VERSION, "bundles": stamp, "icons": mapping},
    )
    return mapping


def _load_operator_icon_index() -> dict[str, dict[str, dict]]:
    global _operator_icon_index
    with _operator_icon_lock:
        if _operator_icon_index is not None:
            return _operator_icon_index
        rows = _operator_icon_bundles()
        if not rows:
            _operator_icon_index = {kind: {} for kind in _OPERATOR_ICON_SPECS}
            return _operator_icon_index
        stamp = {rel: round(_mtime(path), 3) for rel, path in rows}
        cached = _read_json(_OPERATOR_ICON_INDEX_FILE, {})
        if (
            isinstance(cached, dict)
            and cached.get("version") == _OPERATOR_ICON_INDEX_VERSION
            and cached.get("bundles") == stamp
        ):
            icons = cached.get("icons") or {}
            if isinstance(icons, dict) and icons:
                cleaned: dict[str, dict[str, dict]] = {}
                for kind in _OPERATOR_ICON_SPECS:
                    bucket = icons.get(kind) or {}
                    cleaned[kind] = {
                        str(key): {"rel": str(item["rel"]), "texture": str(item["texture"])}
                        for key, item in bucket.items()
                        if isinstance(item, dict) and item.get("rel") and item.get("texture")
                    }
                _operator_icon_index = cleaned
                return _operator_icon_index
        _operator_icon_index = _build_operator_icon_index(rows, stamp)
        return _operator_icon_index


def operator_icon_source(kind: str, key: str) -> Optional[dict]:
    if kind not in _OPERATOR_ICON_SPECS:
        return None
    lookup = str(key or "").strip()
    if not lookup:
        return None
    if _OPERATOR_ICON_SPECS[kind][2]:
        lookup = lookup.lower()
    return _load_operator_icon_index().get(kind, {}).get(lookup)


def operator_icon_path(kind: str, key: str, max_size: int = 0) -> Optional[Path]:
    source = operator_icon_source(kind, key)
    if not source:
        return None
    path = find_bundle(source["rel"])
    if not path:
        return None
    limit = int(max_size) if max_size else _OPERATOR_ICON_MAX.get(kind, 128)
    limit = max(32, min(limit, 512))
    cache_key = _sha1(kind, source["rel"], source["texture"], _mtime(path), limit)[:24]
    out = CACHE / "art" / "operator_icons" / f"{cache_key}.webp"
    if out.exists() and out.stat().st_size > 128:
        return out
    with _art_lock(cache_key):
        if out.exists() and out.stat().st_size > 128:
            return out
        env = _load_unity(path)
        image = _load_texture_image(env, source["texture"])
        if image is None:
            return None
        from PIL import Image

        image = image.convert("RGBA")
        image.thumbnail((limit, limit), Image.Resampling.LANCZOS)
        out.parent.mkdir(parents=True, exist_ok=True)
        image.save(out, "WEBP", quality=90, method=4)
        return out


# ---------------------------------------------------------------------------
# Event CG
# ---------------------------------------------------------------------------

_CG_PREFIXES = ("avg/images/", "avg/imgs/")
_CG_INDEX_VERSION = 1
_CG_INDEX_FILE = CACHE / "art" / "cg_index.json"
_CG_MIN_WIDTH = 800
_CG_MIN_ASPECT = 1.15
_CG_MAX_ASPECT = 2.6

_CG_EVENT_FILE = DATA_DIR / "arknights_cg_events.json"

_cg_index_lock = threading.RLock()
_cg_index_data: Optional[dict[str, dict]] = None
_cg_index_thread: Optional[threading.Thread] = None
_cg_progress = {"done": 0, "total": 0}
_cg_number_re = re.compile(r"^(\d{1,3})[_\.]")
_cg_rogue_re = re.compile(r"^pic_rogue_(\d+)", re.IGNORECASE)

_cg_event_lock = threading.Lock()
_cg_event_cache: Optional[tuple[float, dict[str, tuple[str, float]], dict[str, tuple[str, float]]]] = None


def _load_cg_event_map() -> tuple[dict[str, tuple[str, float]], dict[str, tuple[str, float]]]:
    """Load the exact texture/prefix -> (event name, release timestamp) index."""
    global _cg_event_cache
    stamp = _mtime(_CG_EVENT_FILE)
    with _cg_event_lock:
        if _cg_event_cache and _cg_event_cache[0] == stamp:
            return _cg_event_cache[1], _cg_event_cache[2]

        textures: dict[str, tuple[str, float]] = {}
        prefixes: dict[str, tuple[str, float]] = {}
        try:
            raw = _read_json(_CG_EVENT_FILE, {})
            events: dict[int, tuple[str, float]] = {}
            for event in raw.get("events") or []:
                if not isinstance(event, dict):
                    continue
                try:
                    order = int(event.get("order") or 0)
                except (TypeError, ValueError):
                    continue
                name = str(event.get("groupName") or event.get("name") or f"Event {order}")
                events[order] = (name, _parse_date_ts(str(event.get("date") or "")))
            for texture, order in (raw.get("textureOwners") or {}).items():
                try:
                    meta = events.get(int(order))
                except (TypeError, ValueError):
                    meta = None
                if meta:
                    textures[str(texture).lower()] = meta
            for prefix, order in (raw.get("prefixOwners") or {}).items():
                try:
                    meta = events.get(int(order))
                except (TypeError, ValueError):
                    meta = None
                if meta:
                    prefixes[str(prefix)] = meta
        except Exception:
            LOG.exception("failed to read the event CG map")

        _cg_event_cache = (stamp, textures, prefixes)
        return textures, prefixes


def _cg_mapped_context(text: str) -> Optional[tuple[str, float]]:
    textures, prefixes = _load_cg_event_map()
    name = (text or "").lower()
    meta = textures.get(name)
    if meta:
        return meta

    # Alternate art often appends variant suffixes such as ``_a`` or ``_1``.
    base = name
    while True:
        trimmed = re.sub(r"_[a-z0-9]+$", "", base)
        if not trimmed or trimmed == base:
            break
        base = trimmed
        meta = textures.get(base)
        if meta:
            return meta

    match = _cg_number_re.match(name)
    if match:
        return prefixes.get(str(int(match.group(1))))
    return None


def _load_cg_index() -> dict[str, dict]:
    global _cg_index_data
    with _cg_index_lock:
        if _cg_index_data is not None:
            return _cg_index_data
        data: dict[str, dict] = {}
        try:
            raw = _read_json(_CG_INDEX_FILE, {})
            if isinstance(raw, dict) and raw.get("version") == _CG_INDEX_VERSION:
                for rel, item in (raw.get("bundles") or {}).items():
                    if not isinstance(item, dict):
                        continue
                    textures: dict[str, tuple[int, int]] = {}
                    for name, dims in (item.get("textures") or {}).items():
                        if isinstance(dims, list) and len(dims) >= 2:
                            textures[str(name)] = (int(dims[0]), int(dims[1]))
                    if textures:
                        data[str(rel)] = {
                            "mtime": float(item.get("mtime") or 0),
                            "textures": textures,
                        }
        except Exception:
            LOG.exception("failed to read the event CG index")
        _cg_index_data = data
        return data


def _save_cg_index() -> None:
    with _cg_index_lock:
        index = _cg_index_data or {}
        payload = {
            "version": _CG_INDEX_VERSION,
            "bundles": {
                rel: {
                    "mtime": item.get("mtime") or 0,
                    "textures": {
                        name: [dims[0], dims[1]] for name, dims in (item.get("textures") or {}).items()
                    },
                }
                for rel, item in index.items()
            },
        }
    _write_json(_CG_INDEX_FILE, payload)


def _cg_scan_worker(rels: list[str]) -> None:
    global _cg_index_thread
    try:
        for rel in rels:
            try:
                path = find_bundle(rel)
                textures = _scan_textures(rel) if path else {}
                if textures:
                    with _cg_index_lock:
                        _load_cg_index()
                        _cg_index_data[rel] = {  # type: ignore[index]
                            "mtime": _mtime(path) if path else 0,
                            "textures": dict(textures),
                        }
            except Exception:
                LOG.exception("failed to index event CG bundle %s", rel)
            with _cg_index_lock:
                _cg_progress["done"] += 1
    finally:
        try:
            _save_cg_index()
        except Exception:
            LOG.exception("failed to save the event CG index")
        with _cg_index_lock:
            _cg_index_thread = None


def _ensure_cg_scan() -> None:
    global _cg_index_thread
    with _cg_index_lock:
        if _cg_index_thread and _cg_index_thread.is_alive():
            return
        index = _load_cg_index()
        rels: list[str] = []
        for rel, path in _file_index.under(("avg/imgs/",)):
            cached = index.get(rel)
            if not cached or abs(float(cached.get("mtime") or 0) - _mtime(path)) > 0.5:
                rels.append(rel)
        _cg_progress["done"] = 0
        _cg_progress["total"] = len(rels)
        if not rels:
            return
        _cg_index_thread = threading.Thread(
            target=_cg_scan_worker,
            args=(rels,),
            name="arknights-cg-index",
            daemon=True,
        )
        _cg_index_thread.start()


def cg_index_status() -> dict:
    with _cg_index_lock:
        indexing = bool(_cg_index_thread and _cg_index_thread.is_alive())
        done = int(_cg_progress.get("done") or 0)
        total = int(_cg_progress.get("total") or 0)
        index = _load_cg_index()
        texts = sum(len(item.get("textures") or {}) for item in index.values())
    return {
        "indexing": indexing,
        "done": done,
        "total": total,
        "bundles": len(index),
        "textures": texts,
    }


def _cg_usable(name: str, dims: tuple[int, int]) -> bool:
    width, height = dims
    if width < _CG_MIN_WIDTH or height < 400:
        return False
    aspect = width / max(1, height)
    if aspect < _CG_MIN_ASPECT or aspect > _CG_MAX_ASPECT:
        return False
    if _ART_BAD_NAME.search(name):
        return False
    return True


def _cg_context(text: str) -> tuple[str, float]:
    """Return a display group and release timestamp for a CG texture name."""
    mapped = _cg_mapped_context(text)
    if mapped:
        return mapped

    # Fallback for textures that are not in the gallery snapshot.  The numeric
    # activity lookup is only a last resort: asset prefixes are reused between
    # unrelated events, so the generated map above is authoritative.
    number = None
    match = _cg_number_re.match(text)
    if match:
        number = int(match.group(1))
    if number is not None:
        try:
            gd = load_gamedata()
        except Exception:
            gd = None
        if gd is not None:
            pattern = re.compile(rf"^act0*{number}(?=[a-z])", re.IGNORECASE)
            matches = [row for row in gd.activities if pattern.match(str(row.get("id") or ""))]
            # Login/check-in events share numeric ids with story events but do
            # not own the event CG artwork.  Ignore them for naming.
            story_matches = [
                row
                for row in matches
                if str(row.get("type") or "").upper()
                not in ("CHECKIN_ONLY", "LOGIN_ONLY", "PRAY_ONLY")
            ]
            if story_matches:
                best = max(story_matches, key=lambda row: float(row.get("start") or 0))
                return str(best.get("name") or best.get("fullName") or f"Event {number}"), float(
                    best.get("start") or 0
                )
        return f"Event CG {number}", 0.0

    rogue = _cg_rogue_re.match(text)
    if rogue:
        return f"Integrated Strategies #{int(rogue.group(1))}", 0.0
    return "Story CG", 0.0


_cg_entries_cache: Optional[tuple[tuple, list[dict]]] = None
_cg_entries_lock = threading.Lock()


def _cg_entries_stamp() -> tuple:
    rm = _remote_manifest() if (on_demand_enabled() and client_platform() == "Android") else None
    return (
        _mtime(_CG_INDEX_FILE),
        _mtime(_CG_EVENT_FILE),
        _mtime(CACHE / "gamedata" / "activity_table.json"),
        _mtime(DATA_DIR / "arknights_event_dates.json"),
        asset_root() is not None,
        _file_index.count(),
        rm.res_version if rm else "",
        on_demand_enabled(),
    )


def _all_cg_image_rels(bundle_rows: list[tuple[str, Path]]) -> list[str]:
    rels: list[str] = [rel for rel, _p in bundle_rows if rel.startswith("avg/images/")]
    if on_demand_enabled() and client_platform() == "Android":
        rm = _remote_manifest()
        if rm:
            seen_log = {_strip_bundle_hash(r) for r in rels}
            for rem_rel in rm.ab_by_name:
                if rem_rel.startswith("avg/images/") and rem_rel.endswith(".ab"):
                    if _strip_bundle_hash(rem_rel) not in seen_log:
                        rels.append(rem_rel)
    return rels


def cg_entries() -> list[dict]:
    _ensure_cg_scan()
    bundle_rows = _file_index.under(_CG_PREFIXES)
    index = _load_cg_index()
    entries: list[dict] = []
    seen: set[str] = set()

    # Individual CG bundles expose one texture named after the bundle.
    for rel in _all_cg_image_rels(bundle_rows):
        texture = Path(rel).name.split(".", 1)[0]
        if not texture or texture in seen:
            continue
        seen.add(texture)
        group, date = _cg_context(texture)
        entries.append(
            {
                "id": f"cg|{rel}|{texture}",
                "charId": "",
                "charName": group,
                "stars": 0,
                "profession": "",
                "kind": "cg",
                "variant": "cg",
                "skinId": "",
                "skinKey": rel,
                "label": texture,
                "skinName": "",
                "skinGroupName": "",
                "date": date,
                "dateText": _fmt_date(date),
                "patch": "",
                "bundles": [rel],
                "prefixes": [texture],
                "cgRel": rel,
                "cgTexture": texture,
            }
        )

    # Compiled CG bundles (avg/imgs) are indexed in the background.
    for rel, _path in bundle_rows:
        if not rel.startswith("avg/imgs/"):
            continue
        item = index.get(rel) or {}
        for texture, dims in (item.get("textures") or {}).items():
            if texture in seen or not _cg_usable(texture, dims):
                continue
            seen.add(texture)
            group, date = _cg_context(texture)
            entries.append(
                {
                    "id": f"cg|{rel}|{texture}",
                    "charId": "",
                    "charName": group,
                    "stars": 0,
                    "profession": "",
                    "kind": "cg",
                    "variant": "cg",
                    "skinId": "",
                    "skinKey": rel,
                    "label": texture,
                    "skinName": "",
                    "skinGroupName": "",
                    "date": date,
                    "dateText": _fmt_date(date),
                    "patch": "",
                    "bundles": [rel],
                    "prefixes": [texture],
                    "cgRel": rel,
                    "cgTexture": texture,
                }
            )

    entries.sort(key=lambda entry: (0 if entry["date"] else 1, -(entry["date"] or 0), entry["charName"], entry["label"]))
    return entries


def cg_entry_count() -> int:
    """Count visible event CGs without building the full entry list."""
    _ensure_cg_scan()
    bundle_rows = _file_index.under(_CG_PREFIXES)
    index = _load_cg_index()
    seen: set[str] = set()

    for rel in _all_cg_image_rels(bundle_rows):
        texture = Path(rel).name.split(".", 1)[0]
        if texture and texture not in seen:
            seen.add(texture)

    for rel, _path in bundle_rows:
        if not rel.startswith("avg/imgs/"):
            continue
        item = index.get(rel) or {}
        for texture, dims in (item.get("textures") or {}).items():
            if texture in seen or not _cg_usable(texture, dims):
                continue
            seen.add(texture)

    return len(seen)


def get_cg_entries() -> list[dict]:
    global _cg_entries_cache
    stamp = _cg_entries_stamp()
    with _cg_entries_lock:
        if _cg_entries_cache and _cg_entries_cache[0] == stamp:
            return _cg_entries_cache[1]
        rows = cg_entries()
        _cg_entries_cache = (stamp, rows)
        return rows


def resolve_cg(rel: str, texture: str, allow_remote: bool = False) -> Optional[dict]:
    rel = (rel or "").replace("\\", "/")
    if not rel.startswith(_CG_PREFIXES):
        return None
    textures = _scan_textures(rel, allow_remote=allow_remote)
    dims = textures.get(texture)
    if not dims:
        return None
    return {"rel": rel, "texture": texture, "width": dims[0], "height": dims[1]}


def cg_image_path(rel: str, texture: str) -> Optional[Path]:
    resolved = resolve_cg(rel, texture, allow_remote=True)
    if not resolved:
        return None
    path = find_bundle(resolved["rel"], allow_remote=True)
    key = _sha1(resolved["rel"], resolved["texture"], _mtime(path) if path else 0)[:24]
    out = CACHE / "art" / "cg" / "full" / f"{key}.png"
    if out.exists() and out.stat().st_size > 256:
        return out
    with _art_lock(key):
        if out.exists() and out.stat().st_size > 256:
            return out
        if not path:
            return None
        env = _load_unity(path)
        image = _load_texture_image(env, resolved["texture"])
        if image is None:
            return None
        out.parent.mkdir(parents=True, exist_ok=True)
        image.save(out, "PNG", optimize=False, compress_level=6)
        return out


def cg_thumb_path(rel: str, texture: str, max_size: int = 480) -> Optional[Path]:
    resolved = resolve_cg(rel, texture, allow_remote=True)
    if not resolved:
        return None
    path = find_bundle(resolved["rel"], allow_remote=True)
    key = _sha1(resolved["rel"], resolved["texture"], _mtime(path) if path else 0)[:24]
    out = CACHE / "art" / "cg" / "thumbs" / f"{key}_{max_size}.webp"
    if out.exists() and out.stat().st_size > 128:
        return out
    with _art_lock(key + f":cg:{max_size}"):
        if out.exists() and out.stat().st_size > 128:
            return out
        full = cg_image_path(rel, texture)
        if not full:
            return None
        from PIL import Image

        out.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(full) as image:
            image = image.convert("RGBA")
            image.thumbnail((max_size, max_size), Image.Resampling.LANCZOS)
            image.save(out, "WEBP", quality=84, method=4)
        return out


# ---------------------------------------------------------------------------
# Event helpers
# ---------------------------------------------------------------------------


def classify_event_category(raw_type: str, event_id: str = "", name: str = "") -> tuple[str, str, bool]:
    """Normalize 65+ Hypergryph internal activity enums into 6 clean user-facing categories."""
    t = (raw_type or "").strip().upper()
    eid = (event_id or "").strip().lower()
    low_name = (name or "").strip().lower()

    minor_types = {
        "CHECKIN_ONLY",
        "CHECKIN_VIDEO",
        "CHECKIN_VS",
        "CHECKIN_ACCESS",
        "CHECKIN_ALL_PLAYER",
        "LOGIN_ONLY",
        "PRAY_ONLY",
        "BLESS_ONLY",
        "SWITCH_ONLY",
        "FLIP_ONLY",
        "RECRUIT_ONLY",
        "REWARD_ONLY",
        "MAIN_BUFF",
        "MAINLINE_BP",
        "MISSION_ONLY",
        "UNIQUE_ONLY",
        "GRID_GACHA",
        "GRID_GACHA_V2",
        "ACT_DP",
    }
    if t in minor_types or t.startswith("CHECKIN_") or "login" in low_name or "sign-in" in low_name:
        return ("minor", "Login & Check-in", True)

    if t == "TYPE_MAINSS" or "main" in eid and not eid.startswith("act1main"):
        return ("main", "Main Story", False)
    if eid in ("act1mainss", "act4mainss", "act15main", "act16main"):
        return ("main", "Main Story", False)

    if t == "ROGUELIKE" or "rogue" in eid or "sandbox" in eid:
        return ("roguelike", "Integrated Strategies & RA", False)

    if t in ("MINISTORY", "AVG_ONLY") or eid.endswith("mini"):
        return ("ministory", "Story Collection", False)

    challenge_types = {
        "VEC_BREAK",
        "VEC_BREAK_V2",
        "BOSS_RUSH",
        "AUTOCHESS",
        "AUTOCHESS_VERIFY1",
        "MULTIPLAY",
        "MULTIPLAY_V3",
        "MULTIPLAY_VERIFY2",
        "ENEMY_DUEL",
        "INTERLOCK",
        "ARCADE",
        "ACT_FOOTBALL",
        "HALFIDLE_VERIFY1",
        "TEAM_QUEST",
        "ARK_HUB",
    }
    if t in challenge_types or "rune" in eid or "crisis" in eid or "contingency contract" in low_name:
        return ("challenge", "Challenge & Modes", False)

    festival_types = {
        "CROSSOVER",
        "FESTIVAL",
        "CELEBRATION",
        "APRIL_FOOL",
        "FLOAT_PARADE",
        "YEAR_5_GENERAL",
        "COLLECTION",
        "BETA",
    }
    if t in festival_types or eid.endswith("fun"):
        return ("festival", "Crossover & Festival", False)

    if t in ("SIDESTORY", "INTERMEZZO", "RERUN", "DEFAULT") or t.startswith("TYPE_ACT"):
        return ("sidestory", "Side Story", False)

    return ("sidestory", "Side Story", False)


def classify_music_category(raw_type: str, folder: str = "", name: str = "") -> tuple[str, str, bool]:
    t = (raw_type or "").strip().upper()
    f = (folder or "").strip().lower()
    if t == "SYSTEM" or f in ("avg", "external", "ui", "general", "title", "audio"):
        return ("system", "System & Common", False)
    if t == "TYPE_MAINSS" or f in ("obt", "static") or f.endswith("main"):
        return ("main", "Main Story", False)
    if f.startswith(("rogue_", "sandbox_")) or t == "ROGUELIKE":
        return ("roguelike", "Integrated Strategies & RA", False)
    if "rune" in f or "crisis" in f or t in ("BOSS_RUSH", "VEC_BREAK", "VEC_BREAK_V2", "AUTOCHESS", "MULTIPLAY", "ENEMY_DUEL"):
        return ("cc", "CC & Modes", False)
    if t in ("CROSSOVER", "FESTIVAL", "APRIL_FOOL", "BETA") or f.endswith("fun") or f in ("avemujica", "character", "museum"):
        return ("festival", "Special & Crossover", False)
    if t in ("MINISTORY", "AVG_ONLY") or f.endswith("mini"):
        return ("ministory", "Story Collection", False)
    return ("sidestory", "Side Story", False)


def event_type_label(raw: str) -> str:
    labels = {
        "MINISTORY": "Mini Story",
        "CHECKIN_ONLY": "Check-in",
        "LOGIN_ONLY": "Login Event",
        "PRAY_ONLY": "Prayer / Lucky Wall",
        "COLLECTION": "Milestone",
        "ROGUELIKE": "Integrated Strategies",
        "AUTOCHESS": "Stationary Security",
        "MULTIPLAY": "Co-op",
        "DEFAULT": "Event",
        "AVG_ONLY": "Story Event",
        "GRID_GACHA": "Mining Event",
        "BETA": "Beta",
        "SIDESTORY": "Side Story",
        "RERUN": "Rerun",
        "INTERMEZZO": "Intermezzo",
        "CROSSOVER": "Crossover",
        "FESTIVAL": "Festival",
        "CELEBRATION": "Celebration",
    }
    if raw in labels:
        return labels[raw]
    if raw.startswith("TYPE_ACT"):
        return "Side Story"
    if raw.startswith("TYPE_"):
        return raw[5:].replace("_", " ").title()
    return raw or "Event"


def status() -> dict:
    gd = None
    error = None
    try:
        if gamedata_ready():
            gd = load_gamedata()
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"

    ar = asset_root()
    track_count = len(music_tracks()) if gd else 0
    if gd:
        # Count operator/skin artwork and CGs without building the full artwork
        # list.  The unscanned CG bundles are counted from the index instead of
        # decoding every texture before the user opens the Artwork tab.
        try:
            art_count = len(art_entries()) + cg_entry_count()
        except Exception:
            LOG.exception("failed to count artwork")
            art_count = 0
        op_count = len(gd.operators)
        event_count = len(gd.activities)
    else:
        art_count = op_count = event_count = 0

    rm = _remote_manifest() if client_platform() == "Android" else None
    local_hul = _read_json(ar / "hot_update_list.json", {}) if (ar and (ar / "hot_update_list.json").is_file()) else {}
    hu_job = {}
    try:
        import arknights_hotupdate as ahu

        hu_job = ahu.GLOBAL_HOTUPDATE_JOB.status()
    except Exception:
        pass

    return {
        "game_dir": str(game_dir()) if game_dir() else "",
        "asset_root": str(ar) if ar else "",
        "persistent_root": str(persistent_root()) if persistent_root() and persistent_root().exists() else "",
        "platform": client_platform() if ar else "",
        "apk_path": str(apk_source_path()) if apk_source_path() else "",
        "on_demand": on_demand_enabled(),
        "bundle_count": _file_index.count() if ar else 0,
        "anon_count": _file_index.anon_count() if ar else 0,
        "local_res_version": str((local_hul or {}).get("versionId") or ""),
        "remote_res_version": rm.res_version if rm else "",
        "remote_client_version": rm.client_version if rm else "",
        "remote_bundle_total": len(rm.ab_by_name) if rm else 0,
        "hotupdate_job": hu_job,
        "ffmpeg": _ffmpeg() or "",
        "gamedata": gamedata_status(),
        "gamedata_error": error,
        "cg": cg_index_status(),
        "counts": {
            "operators": op_count,
            "art": art_count,
            "music": track_count,
            "events": event_count,
        },
    }


_event_cover_lock = threading.Lock()
_event_cover_index: Optional[dict[str, list[str]]] = None
_EVENT_COVER_SUFFIX_RE = re.compile(
    r"(?:\s*[·\-_:：]*\s*(?:ost|original\s+soundtrack|原声集|ep|复刻|rerun))+$",
    re.IGNORECASE,
)


def _norm_cover_key(text: str) -> str:
    s = re.sub(r"[\s·\-_:：'\"!！?？,，.。()（）\[\]【】]+", "", str(text or "").strip().lower())
    return s


def _cover_key_variants(text: str) -> list[str]:
    raw = str(text or "").strip()
    if not raw:
        return []
    out: list[str] = []
    for cand in (raw, _EVENT_COVER_SUFFIX_RE.sub("", raw).strip()):
        k = _norm_cover_key(cand)
        if k and k not in out:
            out.append(k)
    return out


def _build_event_cover_index() -> dict[str, list[str]]:
    global _event_cover_index
    if _event_cover_index is not None:
        return _event_cover_index
    with _event_cover_lock:
        if _event_cover_index is not None:
            return _event_cover_index
        index: dict[str, list[str]] = {}

        def add_urls(names: Iterable[str], urls: Iterable[str]) -> None:
            clean_urls = [str(u).strip() for u in urls if u and str(u).strip()]
            if not clean_urls:
                return
            for name in names:
                for key in _cover_key_variants(name):
                    bucket = index.setdefault(key, [])
                    for u in clean_urls:
                        if u not in bucket:
                            bucket.append(u)

        props = _read_json(DATA_DIR / "music_initial_props.json", {}) or {}
        albums = ((props.get("music") or {}).get("albumList")) or []
        mapping = _read_json(DATA_DIR / "nea_mapping.json", {}) or {}
        nea_albums = mapping.get("albums") or {}

        for album in albums:
            cid = str(album.get("cid") or "")
            if not cid:
                continue
            detail_doc = _read_json(DATA_DIR / "ms_albums" / f"{cid}.json", {}) or {}
            detail = detail_doc.get("data") or {}
            mp = nea_albums.get(cid) or {}
            add_urls(
                (album.get("name") or "", detail.get("name") or "", mp.get("nea_name") or ""),
                (
                    detail.get("coverDeUrl") or "",
                    album.get("coverUrl") or "",
                    detail.get("coverUrl") or "",
                    mp.get("picUrl") or "",
                ),
            )

        for mp in nea_albums.values():
            if not isinstance(mp, dict):
                continue
            add_urls((mp.get("nea_name") or "",), (mp.get("picUrl") or "",))

        _event_cover_index = index
        return _event_cover_index


def _sniff_image_mime(data: bytes) -> str:
    if data.startswith(b"\x89PNG"):
        return "image/png"
    if data.startswith(b"\xff\xd8"):
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    return "image/jpeg"


def _fetch_cover_url_bytes(url: str) -> Optional[tuple[bytes, str]]:
    if not url:
        return None
    covers_dir = ROOT / "cache" / "covers"
    covers_dir.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(url.encode()).hexdigest()[:32]
    ext = Path(url.split("?")[0]).suffix.lower() or ".jpg"
    raw_fp = covers_dir / f"{key}{ext}"
    if raw_fp.is_file() and raw_fp.stat().st_size > 512:
        data = raw_fp.read_bytes()
        return data, _sniff_image_mime(data)
    for cached in sorted(covers_dir.glob(f"{key}.cover.v*.jpg")):
        if cached.is_file() and cached.stat().st_size > 512:
            return cached.read_bytes(), "image/jpeg"
    try:
        import media_lib as ml  # local Monster Siren cover cache helper

        data, mime = ml._cover_bytes(url)
        if data:
            return data, mime or _sniff_image_mime(data)
    except Exception:
        pass
    try:
        resp = requests.get(
            url,
            timeout=20,
            headers={"Referer": "https://monster-siren.hypergryph.com/"},
        )
        if resp.ok and len(resp.content) > 512:
            raw_fp.write_bytes(resp.content)
            return resp.content, _sniff_image_mime(resp.content)
    except Exception:
        pass
    return None


def resolve_event_cover(
    name: str = "",
    alt_name: str = "",
    event_id: str = "",
) -> Optional[tuple[bytes, str]]:
    """Return ``(image_bytes, mime_type)`` for an event/OST cover if available."""
    index = _build_event_cover_index()
    cand_keys: list[str] = []
    for raw in (name, alt_name, event_id):
        for k in _cover_key_variants(raw):
            if k not in cand_keys:
                cand_keys.append(k)

    tried_urls: set[str] = set()
    for key in cand_keys:
        for url in index.get(key) or ():
            if url in tried_urls:
                continue
            tried_urls.add(url)
            hit = _fetch_cover_url_bytes(url)
            if hit:
                return hit

    # Fallback: use a matching event CG illustration if already cached/available.
    try:
        for entry in cg_entries():
            cg_keys = _cover_key_variants(entry.get("charName") or "")
            if any(k in cand_keys for k in cg_keys):
                path = cg_image_path(entry["rel"], entry["texture"], thumb=True)
                if path and path.is_file():
                    data = path.read_bytes()
                    return data, _sniff_image_mime(data)
    except Exception:
        pass
    return None


# ---------------------------------------------------------------------------
# Spine 3.8 Chibi Extractor & Runtime Cache
# ---------------------------------------------------------------------------

_spine_locks: dict[str, threading.Lock] = {}
_spine_locks_lock = threading.Lock()
_SPINE_RUNTIME_URLS = (
    "https://cdn.jsdelivr.net/gh/EsotericSoftware/spine-runtimes@3.8/spine-ts/build/spine-webgl.js",
    "https://raw.githubusercontent.com/EsotericSoftware/spine-runtimes/3.8/spine-ts/build/spine-webgl.js",
)


def _spine_lock(key: str) -> threading.Lock:
    with _spine_locks_lock:
        return _spine_locks.setdefault(key, threading.Lock())


def spine_runtime_path() -> Optional[Path]:
    """Return cached local copy of Spine 3.8 WebGL JS runtime (downloads once)."""
    target = CACHE / "spine" / "spine-webgl-3.8.js"
    if target.is_file() and target.stat().st_size > 20_000:
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    with _spine_lock("__runtime__"):
        if target.is_file() and target.stat().st_size > 20_000:
            return target
        for url in _SPINE_RUNTIME_URLS:
            try:
                resp = requests.get(url, timeout=30)
                if resp.ok and len(resp.content) > 20_000 and b"spine" in resp.content[:4096]:
                    tmp = target.with_suffix(".js.tmp")
                    tmp.write_bytes(resp.content)
                    tmp.replace(target)
                    return target
            except Exception:
                LOG.warning("failed to fetch Spine 3.8 runtime from %s", url)
    return None


def _strip_spine_ext(name: str) -> str:
    low = name.lower()
    for ext in (".skel.bytes", ".atlas.txt", ".skel", ".atlas", ".bytes", ".txt"):
        if low.endswith(ext):
            return name[: -len(ext)]
    return name


def _read_text_asset_bytes(obj) -> tuple[str, bytes]:
    data = obj.read()
    name = str(getattr(data, "m_Name", "") or "")
    raw = getattr(data, "script", None)
    if raw is None:
        raw = getattr(data, "m_Script", b"")
    if isinstance(raw, str):
        raw_bytes = raw.encode("utf-8", errors="surrogateescape")
    elif isinstance(raw, (bytes, bytearray, memoryview)):
        raw_bytes = bytes(raw)
    else:
        raw_bytes = b""
    return name, raw_bytes


def _parse_atlas_pages_and_parts(atlas_text: str) -> tuple[list[str], list[str]]:
    pages: list[str] = []
    parts: list[str] = []
    for raw_line in atlas_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if raw_line.startswith((" ", "\t")) or ":" in line:
            continue
        if line.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
            pages.append(line)
        else:
            if line not in parts:
                parts.append(line)
    return pages, parts


def _detect_spine_mode(container_dir: str, stem: str) -> tuple[str, str]:
    c = (container_dir or "").lower()
    s = (stem or "").lower()
    is_skin = "#" in s or "skin" in c
    if s.startswith("build_") or "/building" in c or "dorm" in c:
        mode = "build"
        base_label = "RIIC Base (Dorm)"
    elif "/back" in c or s.endswith("_back"):
        mode = "back"
        base_label = "Battle Back"
    elif "/front" in c or s.endswith("_front"):
        mode = "front"
        base_label = "Battle Front"
    else:
        mode = "front"
        base_label = "Battle Front"
    if is_skin:
        suffix = stem.split("#", 1)[-1] if "#" in stem else "skin"
        return mode, f"Skin ({suffix}) · {base_label}"
    return mode, base_label


def _safe_url_token(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", str(text or "")).strip("_") or "model"


def _extract_spine_from_bundle(
    rel: str,
    char_id: str,
    allow_remote: bool = False,
    is_l2d: bool = False,
) -> list[dict]:
    path = find_bundle(rel, allow_remote=allow_remote)
    if not path or not path.is_file():
        return []
    mtime = _mtime(path)
    safe_dir_key = _safe_url_token(char_id)
    bundle_key = _sha1(rel, mtime)[:12]
    lock_key = f"{safe_dir_key}:{bundle_key}"

    with _spine_lock(lock_key):
        env = _load_unity(path)
        container_by_pid: dict[int, str] = {}
        try:
            for cpath, pptr in (getattr(env, "container", None) or {}).items():
                pid = getattr(pptr, "path_id", None)
                if pid is not None:
                    container_by_pid[int(pid)] = str(cpath).replace("\\", "/")
        except Exception:
            pass

        skels: list[dict] = []
        atlases: list[dict] = []
        tex_names_by_dir: dict[str, list[str]] = {}
        all_tex_names: list[str] = []

        for obj in env.objects:
            tname = obj.type.name
            cpath = container_by_pid.get(int(obj.path_id), "")
            cdir = cpath.rsplit("/", 1)[0].lower() if "/" in cpath else ""
            if tname == "Texture2D":
                try:
                    meta = obj.read_typetree()
                    t_mname = str(meta.get("m_Name") or "")
                except Exception:
                    continue
                if t_mname and not t_mname.endswith("[alpha]"):
                    all_tex_names.append(t_mname)
                    tex_names_by_dir.setdefault(cdir, []).append(t_mname)
                continue
            if tname != "TextAsset":
                continue
            try:
                name, raw = _read_text_asset_bytes(obj)
            except Exception:
                continue
            if not raw:
                continue
            low_name = name.lower()
            low_cpath = cpath.lower()
            stem = _strip_spine_ext(name or Path(cpath).name)
            is_atlas = low_name.endswith((".atlas", ".atlas.txt")) or low_cpath.endswith((".atlas", ".atlas.txt"))
            is_skel = low_name.endswith((".skel", ".skel.bytes")) or low_cpath.endswith((".skel", ".skel.bytes"))
            if not is_atlas and not is_skel:
                head = raw[:512]
                if b".png" in head and b"size:" in head:
                    is_atlas = True
                elif b"3.8." in raw[:64] or b"3.7." in raw[:64]:
                    is_skel = True
            if is_skel:
                skels.append({"name": name, "stem": stem, "cdir": cdir, "raw": raw})
            elif is_atlas:
                atlases.append({"name": name, "stem": stem, "cdir": cdir, "raw": raw})

        if not skels or not atlases:
            return []

        models: list[dict] = []
        for sk in skels:
            atlas = next(
                (a for a in atlases if a["cdir"] == sk["cdir"] and a["stem"].lower() == sk["stem"].lower()),
                None,
            ) or next(
                (a for a in atlases if a["stem"].lower() == sk["stem"].lower()),
                None,
            ) or next(
                (a for a in atlases if a["cdir"] == sk["cdir"]),
                None,
            )
            if not atlas:
                continue

            atlas_text = atlas["raw"].decode("utf-8", errors="replace")
            pages, parts = _parse_atlas_pages_and_parts(atlas_text)
            if not pages:
                continue

            if is_l2d:
                mode, label = "l2d", "Live2D Illustration"
            else:
                mode, label = _detect_spine_mode(sk["cdir"], sk["stem"])
            model_id = f"{mode}_{_sha1(rel, sk['cdir'], sk['stem'], mtime)[:10]}"
            out_dir = CACHE / "spine" / safe_dir_key / model_id
            out_dir.mkdir(parents=True, exist_ok=True)

            safe_stem = _safe_url_token(sk["stem"])
            skel_fname = f"{safe_stem}.skel"
            atlas_fname = f"{safe_stem}.atlas"
            skel_fp = out_dir / skel_fname
            atlas_fp = out_dir / atlas_fname

            exported_textures: list[str] = []
            rewritten_atlas = atlas_text
            for page in pages:
                tex_stem = Path(page).stem
                target_tex_name = tex_stem
                if target_tex_name not in all_tex_names:
                    dir_cands = tex_names_by_dir.get(sk["cdir"]) or []
                    hit = next((t for t in dir_cands if t.lower() == tex_stem.lower()), None)
                    if not hit:
                        hit = next((t for t in all_tex_names if t.lower() == tex_stem.lower()), None)
                    if not hit and dir_cands:
                        hit = dir_cands[0]
                    if hit:
                        target_tex_name = hit
                png_name = f"{_safe_url_token(tex_stem)}.png"
                png_fp = out_dir / png_name
                if not png_fp.is_file() or png_fp.stat().st_size < 128:
                    img = _load_texture_image(env, target_tex_name)
                    if img is None:
                        continue
                    tmp_png = png_fp.with_suffix(".png.tmp")
                    img.save(tmp_png, format="PNG")
                    tmp_png.replace(png_fp)
                exported_textures.append(png_name)
                if page != png_name:
                    rewritten_atlas = rewritten_atlas.replace(page, png_name)

            if not exported_textures:
                continue

            if not skel_fp.is_file() or skel_fp.stat().st_size != len(sk["raw"]):
                skel_fp.write_bytes(sk["raw"])
            atlas_bytes = rewritten_atlas.encode("utf-8")
            if not atlas_fp.is_file() or atlas_fp.stat().st_size != len(atlas_bytes):
                atlas_fp.write_bytes(atlas_bytes)

            models.append(
                {
                    "id": model_id,
                    "charId": char_id,
                    "label": label,
                    "mode": mode,
                    "isL2d": bool(is_l2d),
                    "stem": sk["stem"],
                    "bundle": rel,
                    "skel": skel_fname,
                    "atlas": atlas_fname,
                    "textures": exported_textures,
                    "parts": parts,
                    "partCount": len(parts),
                    "skelUrl": f"/api/spine/asset/{safe_dir_key}/{model_id}/{skel_fname}",
                    "atlasUrl": f"/api/spine/asset/{safe_dir_key}/{model_id}/{atlas_fname}",
                    "textureUrl": f"/api/spine/asset/{safe_dir_key}/{model_id}/{exported_textures[0]}",
                }
            )
        return models


def list_spine_models(char_id: str) -> list[dict]:
    """Extract and list all Spine 3.8 chibi models for ``char_id``."""
    safe_char = Path(char_id).name
    if not safe_char:
        return []
    models: list[dict] = []
    seen: set[tuple[str, str]] = set()

    # Primary chibi bundle (auto-fetches via On-Demand CDN if enabled)
    candidates: list[tuple[str, bool]] = [
        (f"charpack/{safe_char}.ab", True),
        (f"skinpack/{safe_char}.ab", False),
        (f"chararts/{safe_char}.ab", False),
    ]
    for rel, allow_remote in candidates:
        found = _extract_spine_from_bundle(rel, safe_char, allow_remote=allow_remote)
        for m in found:
            key = (m["mode"], m["stem"].lower())
            if key not in seen:
                seen.add(key)
                models.append(m)

    if not models:
        # Fallback: try fetching chararts remotely if charpack was unavailable
        for m in _extract_spine_from_bundle(f"chararts/{safe_char}.ab", safe_char, allow_remote=True):
            key = (m["mode"], m["stem"].lower())
            if key not in seen:
                seen.add(key)
                models.append(m)

    order = {"front": 0, "build": 1, "back": 2}
    models.sort(key=lambda m: ("skin" in m["label"].lower(), order.get(m["mode"], 9), m["label"]))
    return models


def list_l2d_models(dyn_id: str) -> list[dict]:
    """Extract and list Spine 3.8 Live2D Dynamic Art models for ``dyn_id``."""
    raw = str(dyn_id or "").strip()
    if not raw:
        return []
    low_target = raw.lower()
    short_target = low_target[len("dyn_illust_") :] if low_target.startswith("dyn_illust_") else low_target
    norm_target = low_target.replace("#", "_")
    norm_short = short_target.replace("#", "_")

    exact_hits: list[str] = []
    dyn_hits: list[str] = []

    def _consider(rel: str) -> None:
        if not rel.endswith(".ab"):
            return
        low_rel = rel.lower()
        stem = Path(_strip_bundle_hash(low_rel)).stem
        if stem in (low_target, norm_target) or low_target in low_rel or norm_target in low_rel:
            if rel not in exact_hits:
                exact_hits.append(rel)
            return
        if "dyn" in low_rel and (stem in (short_target, norm_short) or short_target in low_rel or norm_short in low_rel):
            if rel not in dyn_hits:
                dyn_hits.append(rel)

    for rel in _file_index.all():
        _consider(rel)

    if on_demand_enabled() and client_platform() == "Android":
        rm = _remote_manifest()
        if rm:
            for rem_rel in rm.ab_by_name:
                _consider(rem_rel)

    candidates = exact_hits + [r for r in dyn_hits if r not in exact_hits]
    if not candidates:
        candidates = [
            f"dynchars/{low_target}.ab",
            f"arts/dynchars/{low_target}.ab",
            f"arts/dynchararts/{low_target}.ab",
        ]

    for rel in candidates:
        models = _extract_spine_from_bundle(rel, f"l2d_{low_target}", allow_remote=True, is_l2d=True)
        if models:
            return models
    return []


def spine_asset_path(char_id: str, model_id: str, filename: str) -> Optional[Path]:
    safe_char = Path(char_id).name
    safe_model = Path(model_id).name
    safe_file = Path(filename).name
    if not (safe_char and safe_model and safe_file):
        return None
    base = (CACHE / "spine").resolve()
    target = (base / safe_char / safe_model / safe_file).resolve()
    if not str(target).startswith(str(base)) or not target.is_file():
        return None
    return target


def clear_art_cache() -> None:
    for sub in ("thumbs", "full", "tmp", "portraits", "cg/full", "cg/thumbs"):
        target = CACHE / "art" / sub
        if target.exists():
            shutil.rmtree(target, ignore_errors=True)
        target.mkdir(parents=True, exist_ok=True)
    with _bundle_textures_lock:
        _bundle_textures.clear()


def clear_music_cache() -> None:
    target = CACHE / "music"
    if target.exists():
        shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True, exist_ok=True)
    (target / "tmp").mkdir(parents=True, exist_ok=True)


def clear_gamedata_cache() -> None:
    global _gamedata
    target = CACHE / "gamedata"
    if target.exists():
        shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True, exist_ok=True)
    with _gamedata_lock:
        _gamedata = None
