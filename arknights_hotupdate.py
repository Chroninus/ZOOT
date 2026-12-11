"""Emulator-free Android APK Hot-Update manager for Arknights (CN / Bilibili).

Allows updating an extracted Android AssetBundle folder directly from an `.apk`
plus Hypergryph's official CDN (`ak-conf.hypergryph.com` / `ak.hycdn.cn`) without
running an Android emulator:

1. Inspects the `.apk` (`assets/distributor.txt`, `assets/U8Config.json`, and
   `assets/AB/Android/hot_update_list.json`) to detect channel (`bilibili` vs
   `official`) and seed any missing base-package bundles straight from the local
   APK archive at disk speed.
2. Queries live `network_config` -> `Android/version` -> `hot_update_list.json`.
3. Diffs all 16,000+ remote `abInfos` against the target `assets/AB/Android`
   directory by size and optional MD5 cache, supporting selective profiles
   (`gamedata`, `essential`, `art`, `cg`, `music`, `zoot`, `full`), custom folder
   prefixes, stale old-hash cleanup, and on-demand single-bundle fetching for ZOOT.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import io
import json
import logging
from logging.handlers import RotatingFileHandler
import os
import re
import sys
import threading
import time
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable, Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from zoot_paths import APP_ROOT

LOG = logging.getLogger("arknights.hotupdate")

APK_SEARCH_DIR = Path(r"D:\A9GameDatacn")
DEFAULT_AB_DIR = Path(r"D:\A9GameDatacn\Arknights_Android\assets\AB\Android")
CONFIG_PATH = APP_ROOT / "arknights_config.json"


def _apk_sort_key(path: Path) -> tuple[tuple[int, ...], float]:
    """Rank `.apk` files by version numbers in filename (e.g. `mrfz_2.9.01_...`) then mtime."""
    nums = tuple(int(n) for n in re.findall(r"\d+", path.stem)[:6])
    try:
        mtime = path.stat().st_mtime
    except OSError:
        mtime = 0.0
    return (nums, mtime)


def find_latest_apk(search_dir: Optional[Path] = None) -> Optional[Path]:
    """Auto-discover the newest Arknights `.apk` in `D:\\A9GameDatacn` (or workspace)."""
    roots = [r for r in (search_dir, APK_SEARCH_DIR, APP_ROOT.parent, APP_ROOT) if r and r.is_dir()]
    seen: set[Path] = set()
    candidates: list[Path] = []
    for root in roots:
        try:
            for apk in root.glob("*.apk"):
                resolved = apk.resolve()
                if resolved not in seen and apk.is_file():
                    seen.add(resolved)
                    candidates.append(apk)
        except OSError:
            continue
    if not candidates:
        return None
    candidates.sort(key=_apk_sort_key, reverse=True)
    return candidates[0]


def resolve_default_ab_dir(apk_path: Optional[Path] = None) -> Path:
    """Resolve the persistent game data AB folder configured for ZOOT (default: `Arknights_Android/assets/AB/Android`)."""
    try:
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        gd = cfg.get("game_dir")
        if gd:
            p = Path(str(gd))
            if p.name.lower() == "android" or (p / "hot_update_list.json").exists():
                return p
            if (p / "assets" / "AB" / "Android").exists():
                return p / "assets" / "AB" / "Android"
    except Exception:
        pass
    return DEFAULT_AB_DIR


DEFAULT_APK_PATH = find_latest_apk() or (APK_SEARCH_DIR / "arknights.apk")

NETWORK_CONFIG_URLS = {
    "bilibili": "https://ak-conf.hypergryph.com/config/prod/b/network_config",
    "official": "https://ak-conf.hypergryph.com/config/prod/official/network_config",
}

UNITY_UA = "UnityPlayer/2021.3.39f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)"
CACHE_DIR = APP_ROOT / "cache" / "arknights" / "hotupdate"
CACHE_DIR.mkdir(parents=True, exist_ok=True)

# Sync profiles allow downloading only what is needed instead of all ~19 GB at once.
PROFILES: dict[str, dict[str, Any]] = {
    "ui_icons": {
        "description": "All operator portraits, avatars, skill/module/item/class/faction icon atlases (~80 MB missing)",
        "prefixes": (
            "spritepack/char_portrait_",
            "spritepack/ui_equip_big_img_hub_",
            "arts/ui_item_icons_",
            "arts/profession_large_hub.",
            "spritepack/ui_sub_profession_icon_hub_",
            "spritepack/ui_camp_logo_",
            "arts/potential_hub.",
            "spritepack/ui_char_avatar_",
            "spritepack/skill_icons_",
        ),
        "include_root": False,
    },
    "gamedata": {
        "description": "Internal anon/*.bin tables & root .idx index (~110 MB)",
        "prefixes": ("anon/",),
        "include_root": True,
    },
    "essential": {
        "description": "Portraits, avatars, icons, UI hubs & anon gamedata (~1.6 GB)",
        "prefixes": ("anon/", "spritepack/", "arts/", "config/"),
        "include_root": True,
    },
    "art": {
        "description": "All operator splash art, skins, portraits & UI hubs (~4.3 GB)",
        "prefixes": ("chararts/", "skinpack/", "spritepack/", "arts/"),
        "include_root": False,
    },
    "cg": {
        "description": "Event & story CG illustrations (avg/images & avg/imgs, ~480 MB)",
        "prefixes": ("avg/images/", "avg/imgs/"),
        "include_root": False,
    },
    "music": {
        "description": "All in-game BGM tracks (audio/sound_beta_2/music, ~2.1 GB)",
        "prefixes": ("audio/sound_beta_2/music/",),
        "include_root": False,
    },
    "spine": {
        "description": "Operator battle chibis, NPCs & dynamic illusts (charpack, npcpack, arts/dynchars)",
        "prefixes": ("charpack/", "npcpack/", "arts/dynchars/"),
        "include_root": False,
    },
    "zoot": {
        "description": "Everything used by ZOOT (gamedata, portraits, splash art, skins, CGs, BGM, chibis)",
        "prefixes": (
            "anon/",
            "chararts/",
            "skinpack/",
            "spritepack/",
            "arts/",
            "avg/images/",
            "avg/imgs/",
            "audio/sound_beta_2/music/",
            "charpack/",
        ),
        "include_root": True,
    },
    "full": {
        "description": "Complete 1:1 Android client hot-update (all ~16,000+ bundles, ~18.8 GB)",
        "prefixes": (),
        "include_root": True,
        "all": True,
    },
}

_HASH_SUFFIX_RE = re.compile(r"\.[0-9a-fA-F]{6}(\.[^./\\]+)$")


def strip_bundle_hash(rel_path: str) -> str:
    """Normalize ``spritepack/char_portrait_4.a49dd4.ab`` -> ``spritepack/char_portrait_4.ab``."""
    clean = rel_path.replace("\\", "/").lstrip("/")
    return _HASH_SUFFIX_RE.sub(r"\1", clean)


def to_dat_name(rel_name: str) -> str:
    """Convert a manifest ``abInfo['name']`` to its CDN ``.dat`` archive filename."""
    norm = rel_name.replace("\\", "/").lstrip("/")
    base = norm.rsplit("/", 1)[-1]
    stem = norm.rsplit(".", 1)[0] if "." in base else norm
    return stem.replace("/", "_").replace("#", "__") + ".dat"


def _create_session(pool_size: int = 32) -> requests.Session:
    session = requests.Session()
    session.headers.update({"User-Agent": UNITY_UA})
    retry = Retry(
        total=3,
        connect=2,
        read=3,
        backoff_factor=0.4,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("HEAD", "GET"),
    )
    adapter = HTTPAdapter(pool_connections=pool_size, pool_maxsize=pool_size, max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def _read_json(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _write_json_atomic(path: Path, doc: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def _file_md5(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(1 << 20)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------------------
# APK inspection & local base seeding
# ---------------------------------------------------------------------------


def default_ab_dir_for_apk(apk_path: Path) -> Path:
    """Return ``<apk_parent>/<apk_stem>/assets/AB/Android``."""
    return apk_path.resolve().parent / apk_path.stem / "assets" / "AB" / "Android"


def inspect_apk_package(apk_path: Optional[Path]) -> dict[str, Any]:
    """Read distributor/channel metadata and embedded hot_update_list from an `.apk`."""
    info: dict[str, Any] = {
        "apk_path": str(apk_path) if apk_path else "",
        "exists": bool(apk_path and apk_path.is_file()),
        "channel": "bilibili",
        "distributor": "",
        "server_name": "",
        "region": "cn",
        "apk_version_id": "",
        "apk_ab_count": 0,
    }
    if not apk_path or not apk_path.is_file():
        return info

    try:
        with zipfile.ZipFile(apk_path, "r") as zf:
            names = set(zf.namelist())
            if "assets/distributor.txt" in names:
                dist = zf.read("assets/distributor.txt").decode("utf-8", "replace").strip()
                info["distributor"] = dist
            if "assets/U8Config.json" in names:
                u8 = json.loads(zf.read("assets/U8Config.json").decode("utf-8", "replace"))
                prod = ((u8.get("configs") or {}).get("prod") or {})
                info["server_name"] = str(prod.get("SERVER_NAME") or "")
                info["region"] = str((u8.get("globalConfig") or {}).get("region") or "cn")
            if "bilibili" in info["server_name"].lower() or info["distributor"] == "1":
                info["channel"] = "bilibili"
            else:
                info["channel"] = "official"

            if "assets/AB/Android/hot_update_list.json" in names:
                hul = json.loads(zf.read("assets/AB/Android/hot_update_list.json").decode("utf-8"))
                info["apk_version_id"] = str(hul.get("versionId") or "")
                info["apk_ab_count"] = len(hul.get("abInfos") or [])
    except Exception as exc:
        info["error"] = f"{type(exc).__name__}: {exc}"
    return info


def seed_from_apk(
    apk_path: Path,
    ab_dir: Path,
    needed_rels: Optional[set[str]] = None,
    progress_cb: Optional[Callable[[int, int, str], None]] = None,
) -> int:
    """Extract missing `assets/AB/Android/*` files from local `.apk` into `ab_dir`.

    If ``needed_rels`` is provided, only files still relevant to the target
    manifest (plus ``hot_update_list.json`` if absent) are extracted, avoiding
    extracting already-superseded bundles.
    """
    if not apk_path.is_file():
        return 0
    ab_dir.mkdir(parents=True, exist_ok=True)
    prefix = "assets/AB/Android/"
    extracted = 0

    with zipfile.ZipFile(apk_path, "r") as zf:
        candidates: list[zipfile.ZipInfo] = []
        for zi in zf.infolist():
            if zi.is_dir() or not zi.filename.startswith(prefix):
                continue
            rel = zi.filename[len(prefix) :]
            if not rel:
                continue
            if needed_rels is not None and rel != "hot_update_list.json" and rel not in needed_rels:
                continue
            dest = ab_dir / Path(rel)
            if dest.exists() and dest.stat().st_size == zi.file_size:
                continue
            candidates.append(zi)

        total = len(candidates)
        for idx, zi in enumerate(candidates, 1):
            rel = zi.filename[len(prefix) :]
            dest = ab_dir / Path(rel)
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_suffix(dest.suffix + ".part")
            with zf.open(zi, "r") as src, tmp.open("wb") as out:
                while True:
                    chunk = src.read(1 << 20)
                    if not chunk:
                        break
                    out.write(chunk)
            tmp.replace(dest)
            extracted += 1
            if progress_cb:
                progress_cb(idx, total, rel)
    return extracted


# ---------------------------------------------------------------------------
# Remote CDN version & manifest resolution
# ---------------------------------------------------------------------------


@dataclass
class RemoteManifest:
    channel: str
    platform: str
    func_ver: str
    client_version: str
    res_version: str
    hv_url: str
    hu_base: str
    raw_manifest: dict[str, Any]
    ab_by_name: dict[str, dict[str, Any]] = field(init=False)
    ab_by_logical: dict[str, dict[str, Any]] = field(init=False)

    def __post_init__(self) -> None:
        self.ab_by_name = {}
        self.ab_by_logical = {}
        for item in self.raw_manifest.get("abInfos") or []:
            name = str(item.get("name") or "").replace("\\", "/")
            if not name:
                continue
            self.ab_by_name[name] = item
            self.ab_by_logical[strip_bundle_hash(name)] = item

    def bundle_url(self, name: str) -> str:
        return f"{self.hu_base}/{self.res_version}/{to_dat_name(name)}"


def fetch_version_info(
    channel: str = "bilibili",
    platform: str = "Android",
    session: Optional[requests.Session] = None,
) -> dict[str, str]:
    """Resolve `network_config` and live `clientVersion` / `resVersion`."""
    sess = session or _create_session(4)
    net_url = NETWORK_CONFIG_URLS.get(channel, NETWORK_CONFIG_URLS["bilibili"])
    resp = sess.get(net_url, timeout=20)
    resp.raise_for_status()
    outer = resp.json()
    content = json.loads(outer["content"])
    func_ver = str(content["funcVer"])
    net = content["configs"][func_ver]["network"]
    hv_tmpl = str(net["hv"])
    hu_tmpl = str(net["hu"]).rstrip("/")

    hv_url = hv_tmpl.replace("{0}", platform)
    hu_base = hu_tmpl.replace("{0}", platform) if "{0}" in hu_tmpl else f"{hu_tmpl}/{platform}/assets"

    v_resp = sess.get(hv_url, timeout=20)
    v_resp.raise_for_status()
    v_doc = v_resp.json()

    info = {
        "channel": channel,
        "platform": platform,
        "funcVer": func_ver,
        "clientVersion": str(v_doc["clientVersion"]),
        "resVersion": str(v_doc["resVersion"]),
        "hvUrl": hv_url,
        "huBase": hu_base,
        "fetchedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    _write_json_atomic(CACHE_DIR / f"version_{channel}_{platform}.json", info)
    return info


def fetch_remote_manifest(
    channel: str = "bilibili",
    platform: str = "Android",
    ab_dir: Optional[Path] = None,
    force_refresh: bool = False,
    session: Optional[requests.Session] = None,
) -> RemoteManifest:
    """Fetch (or load cached) remote `hot_update_list.json` for the live `resVersion`."""
    sess = session or _create_session(8)
    v_info = fetch_version_info(channel=channel, platform=platform, session=sess)
    res_ver = v_info["resVersion"]
    cache_file = CACHE_DIR / f"hot_update_list_{platform}_{res_ver}.json"

    raw_doc: Optional[dict[str, Any]] = None
    if not force_refresh and cache_file.exists():
        raw_doc = _read_json(cache_file)

    if not isinstance(raw_doc, dict) or not raw_doc.get("abInfos"):
        hul_url = f"{v_info['huBase']}/{res_ver}/hot_update_list.json"
        LOG.info("Downloading remote manifest %s", hul_url)
        resp = sess.get(hul_url, timeout=60)
        resp.raise_for_status()
        raw_doc = resp.json()
        _write_json_atomic(cache_file, raw_doc)

    if ab_dir and ab_dir.exists():
        try:
            _write_json_atomic(ab_dir / ".hot_update_remote.json", {
                "versionInfo": v_info,
                "versionId": raw_doc.get("versionId") or res_ver,
                "abCount": len(raw_doc.get("abInfos") or []),
            })
        except OSError:
            pass

    return RemoteManifest(
        channel=channel,
        platform=platform,
        func_ver=v_info["funcVer"],
        client_version=v_info["clientVersion"],
        res_version=res_ver,
        hv_url=v_info["hvUrl"],
        hu_base=v_info["huBase"],
        raw_manifest=raw_doc,
    )


def load_cached_remote_manifest(
    platform: str = "Android",
    channel: str = "bilibili",
) -> Optional[RemoteManifest]:
    """Load the most recently cached remote manifest without network access."""
    v_info = _read_json(CACHE_DIR / f"version_{channel}_{platform}.json")
    if isinstance(v_info, dict) and v_info.get("resVersion"):
        res_ver = str(v_info["resVersion"])
        cache_file = CACHE_DIR / f"hot_update_list_{platform}_{res_ver}.json"
        raw_doc = _read_json(cache_file)
        if isinstance(raw_doc, dict) and raw_doc.get("abInfos"):
            return RemoteManifest(
                channel=channel,
                platform=platform,
                func_ver=str(v_info.get("funcVer") or ""),
                client_version=str(v_info.get("clientVersion") or ""),
                res_version=res_ver,
                hv_url=str(v_info.get("hvUrl") or ""),
                hu_base=str(v_info.get("huBase") or "https://ak.hycdn.cn/assetbundle/official/Android/assets"),
                raw_manifest=raw_doc,
            )
    # Fallback to newest cached hot_update_list_*.json
    candidates = sorted(CACHE_DIR.glob(f"hot_update_list_{platform}_*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    for cand in candidates:
        raw_doc = _read_json(cand)
        if isinstance(raw_doc, dict) and raw_doc.get("abInfos"):
            res_ver = str(raw_doc.get("versionId") or "")
            return RemoteManifest(
                channel=channel,
                platform=platform,
                func_ver="",
                client_version="",
                res_version=res_ver,
                hv_url="",
                hu_base=f"https://ak.hycdn.cn/assetbundle/official/{platform}/assets",
                raw_manifest=raw_doc,
            )
    return None


# ---------------------------------------------------------------------------
# Filtering, diffing & verification
# ---------------------------------------------------------------------------


def filter_ab_infos(
    ab_infos: Iterable[dict[str, Any]],
    profile: str = "zoot",
    prefixes: Optional[Iterable[str]] = None,
) -> list[dict[str, Any]]:
    """Filter `abInfos` by profile and/or custom relative path prefixes."""
    clean_prefixes = tuple(p.replace("\\", "/").lstrip("/") for p in (prefixes or ()) if p and p.strip())
    if clean_prefixes:
        return [
            item
            for item in ab_infos
            if str(item.get("name") or "").replace("\\", "/").startswith(clean_prefixes)
        ]

    spec = PROFILES.get(profile)
    if not spec:
        raise ValueError(f"Unknown profile '{profile}'. Available: {', '.join(PROFILES)}")
    if spec.get("all"):
        return list(ab_infos)

    prof_prefixes: tuple[str, ...] = tuple(spec.get("prefixes") or ())
    include_root = bool(spec.get("include_root"))
    selected: list[dict[str, Any]] = []
    for item in ab_infos:
        name = str(item.get("name") or "").replace("\\", "/")
        if not name:
            continue
        if include_root and "/" not in name:
            selected.append(item)
        elif prof_prefixes and name.startswith(prof_prefixes):
            selected.append(item)
    return selected


def _load_md5_state(ab_dir: Path) -> dict[str, list[Any]]:
    doc = _read_json(ab_dir / ".hot_update_state.json", {})
    return doc if isinstance(doc, dict) else {}


def _save_md5_state(ab_dir: Path, state: dict[str, list[Any]]) -> None:
    try:
        _write_json_atomic(ab_dir / ".hot_update_state.json", state)
    except OSError:
        pass


def is_local_bundle_up_to_date(
    ab_dir: Path,
    item: dict[str, Any],
    verify_md5: bool = False,
    md5_state: Optional[dict[str, list[Any]]] = None,
) -> bool:
    """Check whether `ab_dir / item['name']` matches the remote manifest entry."""
    name = str(item.get("name") or "").replace("\\", "/")
    path = ab_dir / Path(name)
    if not path.is_file():
        return False
    try:
        st = path.stat()
    except OSError:
        return False

    expected_ab_size = int(item.get("abSize") or 0)
    if expected_ab_size > 0 and st.st_size != expected_ab_size:
        return False

    expected_md5 = str(item.get("md5") or "").strip().lower()
    if len(expected_md5) != 32:
        # Anonymous .bin entries store a 4-hex short tag instead of full MD5.
        return True

    if not verify_md5:
        if md5_state is not None:
            cached = md5_state.get(name)
            if isinstance(cached, list) and len(cached) == 3:
                if cached[0] == st.st_size and cached[1] == st.st_mtime_ns:
                    return str(cached[2]).lower() == expected_md5
        return True

    if md5_state is not None:
        cached = md5_state.get(name)
        if isinstance(cached, list) and len(cached) == 3 and cached[0] == st.st_size and cached[1] == st.st_mtime_ns:
            return str(cached[2]).lower() == expected_md5

    actual_md5 = _file_md5(path)
    if md5_state is not None:
        md5_state[name] = [st.st_size, st.st_mtime_ns, actual_md5]
    return actual_md5 == expected_md5


def plan_hot_update(
    manifest: RemoteManifest,
    ab_dir: Path,
    profile: str = "zoot",
    prefixes: Optional[Iterable[str]] = None,
    verify_md5: bool = False,
) -> dict[str, Any]:
    """Compute up-to-date vs missing/outdated files and stale old-hash files."""
    all_infos = manifest.raw_manifest.get("abInfos") or []
    target_infos = filter_ab_infos(all_infos, profile=profile, prefixes=prefixes)
    md5_state = _load_md5_state(ab_dir) if ab_dir.exists() else {}

    missing: list[dict[str, Any]] = []
    present: list[dict[str, Any]] = []
    for item in target_infos:
        if is_local_bundle_up_to_date(ab_dir, item, verify_md5=verify_md5, md5_state=md5_state):
            present.append(item)
        else:
            missing.append(item)

    if verify_md5 and ab_dir.exists():
        _save_md5_state(ab_dir, md5_state)

    # Identify stale local bundles not present in the remote manifest
    valid_names = set(manifest.ab_by_name)
    stale_files: list[str] = []
    if ab_dir.exists():
        for root, _dirs, files in os.walk(ab_dir):
            for fname in files:
                if fname in ("hot_update_list.json", ".hot_update_remote.json", ".hot_update_state.json"):
                    continue
                if fname.endswith(".part"):
                    continue
                full = Path(root) / fname
                rel = full.relative_to(ab_dir).as_posix()
                if rel not in valid_names:
                    stale_files.append(rel)

    download_bytes = sum(int(x.get("totalSize") or 0) for x in missing)
    unpacked_bytes = sum(int(x.get("abSize") or 0) for x in missing)
    local_hul = _read_json(ab_dir / "hot_update_list.json", {}) if ab_dir.exists() else {}

    return {
        "channel": manifest.channel,
        "platform": manifest.platform,
        "clientVersion": manifest.client_version,
        "localResVersion": str((local_hul or {}).get("versionId") or ""),
        "remoteResVersion": manifest.res_version,
        "profile": "custom" if prefixes else profile,
        "totalRemoteCount": len(all_infos),
        "targetCount": len(target_infos),
        "presentCount": len(present),
        "missingCount": len(missing),
        "downloadBytes": download_bytes,
        "unpackedBytes": unpacked_bytes,
        "staleCount": len(stale_files),
        "staleFiles": stale_files,
        "missingItems": missing,
    }


def summarize_profiles(manifest: RemoteManifest, ab_dir: Path) -> dict[str, dict[str, Any]]:
    """Return missing counts and download MB for every predefined profile."""
    summary: dict[str, dict[str, Any]] = {}
    for prof_name, spec in PROFILES.items():
        plan = plan_hot_update(manifest, ab_dir, profile=prof_name, verify_md5=False)
        summary[prof_name] = {
            "description": spec["description"],
            "targetCount": plan["targetCount"],
            "presentCount": plan["presentCount"],
            "missingCount": plan["missingCount"],
            "downloadBytes": plan["downloadBytes"],
            "downloadMB": round(plan["downloadBytes"] / (1024 * 1024), 2),
        }
    return summary


# ---------------------------------------------------------------------------
# Downloading & atomic extraction
# ---------------------------------------------------------------------------

_ondemand_locks: dict[str, threading.Lock] = {}
_ondemand_locks_guard = threading.Lock()


def _bundle_download_lock(name: str) -> threading.Lock:
    with _ondemand_locks_guard:
        return _ondemand_locks.setdefault(name, threading.Lock())


def download_and_extract_item(
    manifest: RemoteManifest,
    item: dict[str, Any],
    ab_dir: Path,
    session: Optional[requests.Session] = None,
    timeout: float = 90.0,
) -> tuple[Path, int, str]:
    """Download a single `.dat` ZIP from CDN, verify MD5/size, and write atomically.

    Returns ``(output_path, downloaded_compressed_bytes, inner_md5)``.
    """
    name = str(item["name"]).replace("\\", "/")
    out_path = ab_dir / Path(name)
    expected_ab_size = int(item.get("abSize") or 0)
    expected_md5 = str(item.get("md5") or "").strip().lower()

    with _bundle_download_lock(name):
        if is_local_bundle_up_to_date(ab_dir, item, verify_md5=False):
            return out_path, 0, expected_md5

        sess = session or _create_session(8)
        url = manifest.bundle_url(name)
        resp = sess.get(url, timeout=timeout)
        resp.raise_for_status()
        raw_dat = resp.content

        # Extract inner bundle from .dat ZIP archive
        inner_bytes: Optional[bytes] = None
        if zipfile.is_zipfile(io.BytesIO(raw_dat)):
            with zipfile.ZipFile(io.BytesIO(raw_dat), "r") as dz:
                entries = [zi for zi in dz.infolist() if not zi.is_dir()]
                if not entries:
                    raise RuntimeError(f"Empty .dat archive for {name}")
                # Prefer exact relative match or basename match
                chosen = next(
                    (
                        zi
                        for zi in entries
                        if zi.filename.replace("\\", "/") == name
                        or Path(zi.filename).name == Path(name).name
                    ),
                    entries[0],
                )
                inner_bytes = dz.read(chosen.filename)
        else:
            # Fallback if CDN ever serves a raw uncompressed asset
            inner_bytes = raw_dat

        if expected_ab_size > 0 and len(inner_bytes) != expected_ab_size:
            raise RuntimeError(
                f"Size mismatch for {name}: expected {expected_ab_size}, got {len(inner_bytes)}"
            )

        actual_md5 = hashlib.md5(inner_bytes).hexdigest()
        if len(expected_md5) == 32 and actual_md5 != expected_md5:
            raise RuntimeError(
                f"MD5 mismatch for {name}: expected {expected_md5}, got {actual_md5}"
            )

        out_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = out_path.with_suffix(out_path.suffix + f".{threading.get_ident()}.part")
        try:
            tmp_path.write_bytes(inner_bytes)
            tmp_path.replace(out_path)
        finally:
            tmp_path.unlink(missing_ok=True)

        return out_path, len(raw_dat), actual_md5


def fetch_bundle_on_demand(
    rel_or_logical: str,
    ab_dir: Path,
    channel: str = "bilibili",
    platform: str = "Android",
) -> Optional[Path]:
    """Fetch a single bundle on-demand into `ab_dir` if listed in the remote manifest.

    Accepts either an exact manifest path (``spritepack/char_portrait_4.a49dd4.ab``)
    or a logical unhashed path (``chararts/char_003_kalts.ab``, ``skinpack/char_003_kalts.ab``).
    """
    norm = rel_or_logical.replace("\\", "/").lstrip("/")
    manifest = load_cached_remote_manifest(platform=platform, channel=channel)
    if manifest is None:
        try:
            manifest = fetch_remote_manifest(channel=channel, platform=platform, ab_dir=ab_dir)
        except Exception:
            LOG.exception("On-demand manifest fetch failed for %s", norm)
            return None

    item = manifest.ab_by_name.get(norm) or manifest.ab_by_logical.get(strip_bundle_hash(norm))
    if not item:
        return None

    try:
        path, dl_bytes, _md5 = download_and_extract_item(manifest, item, ab_dir)
        if dl_bytes > 0:
            LOG.info("Fetched on-demand bundle %s (%d KB)", item["name"], dl_bytes // 1024)
        return path
    except Exception:
        # Retry once after refreshing manifest in case resVersion advanced
        try:
            fresh = fetch_remote_manifest(channel=channel, platform=platform, ab_dir=ab_dir, force_refresh=True)
            item2 = fresh.ab_by_name.get(norm) or fresh.ab_by_logical.get(strip_bundle_hash(norm))
            if not item2:
                return None
            path, _dl, _md5 = download_and_extract_item(fresh, item2, ab_dir)
            return path
        except Exception:
            LOG.exception("On-demand bundle download failed for %s", norm)
            return None


def clean_stale_bundles(manifest: RemoteManifest, ab_dir: Path) -> list[str]:
    """Delete local files in `ab_dir` that are no longer part of `manifest`."""
    plan = plan_hot_update(manifest, ab_dir, profile="full", verify_md5=False)
    removed: list[str] = []
    for rel in plan["staleFiles"]:
        target = ab_dir / Path(rel)
        try:
            target.unlink(missing_ok=True)
            removed.append(rel)
        except OSError:
            LOG.warning("Could not remove stale bundle %s", target)
    return removed


# ---------------------------------------------------------------------------
# Background / Batch Sync Job Runner (used by both CLI and ZOOT API)
# ---------------------------------------------------------------------------


class HotUpdateJob:
    """Thread-safe batch hot-update controller with progress & cancellation."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._cancel = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._state: dict[str, Any] = {
            "running": False,
            "phase": "idle",
            "profile": "",
            "resVersion": "",
            "done": 0,
            "total": 0,
            "bytesDownloaded": 0,
            "bytesTotal": 0,
            "speedMBps": 0.0,
            "currentFile": "",
            "seededFromApk": 0,
            "cleanedStale": 0,
            "errors": [],
            "startedAt": 0.0,
            "finishedAt": 0.0,
        }

    def status(self) -> dict[str, Any]:
        with self._lock:
            snap = dict(self._state)
            snap["errors"] = list(self._state.get("errors") or [])[-20:]
            return snap

    def cancel(self) -> bool:
        self._cancel.set()
        with self._lock:
            return bool(self._state.get("running"))

    def start(
        self,
        ab_dir: Path,
        apk_path: Optional[Path] = None,
        channel: str = "bilibili",
        platform: str = "Android",
        profile: str = "zoot",
        prefixes: Optional[list[str]] = None,
        workers: int = 12,
        limit: int = 0,
        verify_md5: bool = False,
        clean_stale: bool = False,
        on_complete: Optional[Callable[[dict[str, Any]], None]] = None,
    ) -> bool:
        with self._lock:
            if self._state["running"]:
                return False
            self._cancel.clear()
            self._state = {
                "running": True,
                "phase": "preparing",
                "profile": "custom" if prefixes else profile,
                "resVersion": "",
                "done": 0,
                "total": 0,
                "bytesDownloaded": 0,
                "bytesTotal": 0,
                "speedMBps": 0.0,
                "currentFile": "",
                "seededFromApk": 0,
                "cleanedStale": 0,
                "errors": [],
                "startedAt": time.time(),
                "finishedAt": 0.0,
            }

        self._thread = threading.Thread(
            target=self._run,
            kwargs={
                "ab_dir": ab_dir,
                "apk_path": apk_path,
                "channel": channel,
                "platform": platform,
                "profile": profile,
                "prefixes": prefixes,
                "workers": max(1, min(workers, 32)),
                "limit": max(0, limit),
                "verify_md5": verify_md5,
                "clean_stale": clean_stale,
                "on_complete": on_complete,
            },
            name="arknights-hotupdate-job",
            daemon=True,
        )
        self._thread.start()
        return True

    def wait(self, poll_cb: Optional[Callable[[dict[str, Any]], None]] = None, interval: float = 0.25) -> dict[str, Any]:
        while True:
            st = self.status()
            if poll_cb:
                poll_cb(st)
            if not st["running"]:
                return st
            time.sleep(interval)

    def _update(self, **fields: Any) -> None:
        with self._lock:
            self._state.update(fields)

    def _run(
        self,
        ab_dir: Path,
        apk_path: Optional[Path],
        channel: str,
        platform: str,
        profile: str,
        prefixes: Optional[list[str]],
        workers: int,
        limit: int,
        verify_md5: bool,
        clean_stale: bool,
        on_complete: Optional[Callable[[dict[str, Any]], None]],
    ) -> None:
        session = _create_session(max(16, workers * 2))
        try:
            ab_dir.mkdir(parents=True, exist_ok=True)
            self._update(phase="fetching_manifest")
            manifest = fetch_remote_manifest(
                channel=channel,
                platform=platform,
                ab_dir=ab_dir,
                force_refresh=True,
                session=session,
            )
            self._update(resVersion=manifest.res_version)

            # Seed matching base files from local APK first so we never re-download them
            if apk_path and apk_path.is_file() and not self._cancel.is_set():
                self._update(phase="seeding_from_apk")
                target_set = {
                    str(x.get("name") or "").replace("\\", "/")
                    for x in filter_ab_infos(manifest.raw_manifest.get("abInfos") or [], profile=profile, prefixes=prefixes)
                }
                seeded = seed_from_apk(
                    apk_path,
                    ab_dir,
                    needed_rels=target_set,
                    progress_cb=lambda idx, tot, rel: self._update(currentFile=f"[APK] {rel}"),
                )
                self._update(seededFromApk=seeded)

            if self._cancel.is_set():
                self._update(phase="cancelled", running=False, finishedAt=time.time())
                return

            self._update(phase="planning")
            plan = plan_hot_update(
                manifest,
                ab_dir,
                profile=profile,
                prefixes=prefixes,
                verify_md5=verify_md5,
            )
            missing = plan["missingItems"]
            if limit > 0:
                missing = missing[:limit]

            total_files = len(missing)
            total_bytes = sum(int(x.get("totalSize") or 0) for x in missing)
            self._update(
                phase="downloading",
                total=total_files,
                done=0,
                bytesTotal=total_bytes,
                bytesDownloaded=0,
            )

            md5_state = _load_md5_state(ab_dir)
            dl_start = time.monotonic()

            if total_files > 0:
                with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
                    future_map = {
                        pool.submit(download_and_extract_item, manifest, item, ab_dir, session): item
                        for item in missing
                    }
                    for fut in concurrent.futures.as_completed(future_map):
                        item = future_map[fut]
                        name = str(item.get("name") or "")
                        if self._cancel.is_set():
                            for pending in future_map:
                                pending.cancel()
                            break
                        try:
                            out_path, dl_bytes, actual_md5 = fut.result()
                            st = out_path.stat()
                            with self._lock:
                                md5_state[name] = [st.st_size, st.st_mtime_ns, actual_md5]
                                self._state["done"] += 1
                                self._state["bytesDownloaded"] += dl_bytes or int(item.get("totalSize") or 0)
                                elapsed = max(0.05, time.monotonic() - dl_start)
                                self._state["speedMBps"] = round(
                                    (self._state["bytesDownloaded"] / (1024 * 1024)) / elapsed, 2
                                )
                                self._state["currentFile"] = name
                        except Exception as exc:
                            LOG.warning("Failed downloading %s: %s", name, exc)
                            with self._lock:
                                self._state["done"] += 1
                                self._state["errors"].append(f"{name}: {type(exc).__name__}: {exc}")

            _save_md5_state(ab_dir, md5_state)

            if self._cancel.is_set():
                self._update(phase="cancelled", running=False, finishedAt=time.time())
                return

            # Update hot_update_list.json once full sync succeeds (or keep .hot_update_remote.json updated)
            with self._lock:
                err_count = len(self._state["errors"])
            if (profile == "full" and not prefixes and limit == 0 and err_count == 0) or not (ab_dir / "hot_update_list.json").exists():
                _write_json_atomic(ab_dir / "hot_update_list.json", manifest.raw_manifest)

            if clean_stale and not self._cancel.is_set():
                self._update(phase="cleaning_stale")
                removed = clean_stale_bundles(manifest, ab_dir)
                self._update(cleanedStale=len(removed))

            self._update(phase="completed", running=False, finishedAt=time.time())
        except Exception as exc:
            LOG.exception("Hot-update job failed")
            with self._lock:
                self._state["errors"].append(f"{type(exc).__name__}: {exc}")
                self._state["phase"] = "failed"
                self._state["running"] = False
                self._state["finishedAt"] = time.time()
        finally:
            session.close()
            if on_complete:
                try:
                    on_complete(self.status())
                except Exception:
                    LOG.exception("Hot-update on_complete callback failed")


GLOBAL_HOTUPDATE_JOB = HotUpdateJob()


# ---------------------------------------------------------------------------
# Command-Line Interface
# ---------------------------------------------------------------------------


def _fmt_mb(num_bytes: int) -> str:
    if num_bytes >= 1024 ** 3:
        return f"{num_bytes / (1024 ** 3):.2f} GB"
    return f"{num_bytes / (1024 ** 2):.2f} MB"


def _resolve_cli_paths(args: argparse.Namespace) -> tuple[Optional[Path], Path]:
    apk_path = Path(args.apk).resolve() if getattr(args, "apk", "") else find_latest_apk()
    ab_dir = Path(args.out).resolve() if getattr(args, "out", "") else resolve_default_ab_dir(apk_path)
    return apk_path, ab_dir


def _cli_status(args: argparse.Namespace) -> int:
    apk_path, ab_dir = _resolve_cli_paths(args)

    apk_info = inspect_apk_package(apk_path if (apk_path and apk_path.exists()) else None)
    channel = args.channel or apk_info.get("channel") or "bilibili"

    print("======================================================================")
    print(" Arknights Android Hot-Update Environment (Emulator-Free)")
    print("======================================================================")
    apk_label = str(apk_path) if apk_path else "(none in D:/A9GameDatacn)"
    print(f" Latest APK      : {apk_label} ({'FOUND' if apk_info['exists'] else 'OPTIONAL'})")
    if apk_info["exists"]:
        print(f" APK Channel     : {apk_info['channel']} ({apk_info.get('server_name') or 'CN'})")
        print(f" APK Base Ver    : {apk_info.get('apk_version_id') or 'Unknown'} ({apk_info.get('apk_ab_count')} base bundles)")
    print(f" Target AB Dir   : {ab_dir} ({'EXISTS' if ab_dir.exists() else 'WILL CREATE'})")

    try:
        manifest = fetch_remote_manifest(channel=channel, platform="Android", ab_dir=ab_dir, force_refresh=args.refresh)
    except Exception as exc:
        manifest = load_cached_remote_manifest(platform="Android", channel=channel)
        if manifest is None:
            raise
        print(f" [Offline fallback: using cached manifest ({type(exc).__name__})]")
    local_hul = _read_json(ab_dir / "hot_update_list.json", {}) if ab_dir.exists() else {}
    local_ver = str((local_hul or {}).get("versionId") or "none")

    print(f" Live Client Ver : {manifest.client_version} (funcVer {manifest.func_ver})")
    print(f" Local Res Ver   : {local_ver}")
    print(f" Remote Res Ver  : {manifest.res_version}")
    print(f" CDN Endpoint    : {manifest.hu_base}/{manifest.res_version}/")
    print("----------------------------------------------------------------------")
    print(f" {'Profile':11s} | {'Present / Total':17s} | {'Missing':8s} | {'Download':10s} | Description")
    print("----------------------------------------------------------------------")
    summaries = summarize_profiles(manifest, ab_dir)
    for name, row in summaries.items():
        ratio = f"{row['presentCount']:5d} / {row['targetCount']:<5d}"
        dl = _fmt_mb(int(row["downloadBytes"]))
        print(f" {name:11s} | {ratio:17s} | {row['missingCount']:8d} | {dl:>10s} | {row['description']}")
    print("----------------------------------------------------------------------")

    full_plan = plan_hot_update(manifest, ab_dir, profile="full")
    if full_plan["staleCount"]:
        print(f" Stale old-hash files in AB dir: {full_plan['staleCount']} (use `sync --clean-stale` to remove)")
    return 0


def _cli_sync(args: argparse.Namespace) -> int:
    apk_path, ab_dir = _resolve_cli_paths(args)
    apk_info = inspect_apk_package(apk_path if (apk_path and apk_path.exists()) else None)
    channel = args.channel or apk_info.get("channel") or "bilibili"

    job = HotUpdateJob()
    started = job.start(
        ab_dir=ab_dir,
        apk_path=apk_path if (apk_path and apk_path.exists() and not args.no_apk_seed) else None,
        channel=channel,
        platform="Android",
        profile=args.profile,
        prefixes=args.prefix,
        workers=args.workers,
        limit=args.limit,
        verify_md5=args.verify_md5,
        clean_stale=args.clean_stale,
    )
    if not started:
        print("Another hot-update job is already running.", file=sys.stderr)
        return 1

    last_line_len = 0

    def render_progress(st: dict[str, Any]) -> None:
        nonlocal last_line_len
        phase = st["phase"]
        done = st["done"]
        total = st["total"]
        dl_mb = _fmt_mb(st["bytesDownloaded"])
        tot_mb = _fmt_mb(st["bytesTotal"])
        spd = st["speedMBps"]
        cur = st["currentFile"]
        if len(cur) > 42:
            cur = "..." + cur[-39:]
        pct = (done * 100.0 / total) if total else 100.0
        line = f"\r[{phase}] {done}/{total} ({pct:5.1f}%) | {dl_mb} / {tot_mb} | {spd:5.2f} MB/s | {cur}"
        pad = max(0, last_line_len - len(line))
        sys.stdout.write(line + (" " * pad))
        sys.stdout.flush()
        last_line_len = len(line)

    try:
        final = job.wait(poll_cb=render_progress, interval=0.25)
    except KeyboardInterrupt:
        print("\nCancelling hot-update job...")
        job.cancel()
        final = job.wait(interval=0.2)

    print()
    print(
        f"Finished with status '{final['phase']}': "
        f"downloaded {final['done']}/{final['total']} files ({_fmt_mb(final['bytesDownloaded'])}), "
        f"seeded from APK={final['seededFromApk']}, cleaned stale={final['cleanedStale']}, "
        f"errors={len(final['errors'])}"
    )
    for err in final["errors"][:10]:
        print("  ERROR:", err, file=sys.stderr)
    return 0 if final["phase"] == "completed" and not final["errors"] else 1


def _cli_fetch(args: argparse.Namespace) -> int:
    apk_path, ab_dir = _resolve_cli_paths(args)
    apk_info = inspect_apk_package(apk_path if (apk_path and apk_path.exists()) else None)
    channel = args.channel or apk_info.get("channel") or "bilibili"
    manifest = fetch_remote_manifest(channel=channel, platform="Android", ab_dir=ab_dir)

    queries = [q.replace("\\", "/").lower() for q in args.queries]
    matches = [
        item
        for item in (manifest.raw_manifest.get("abInfos") or [])
        if any(q in str(item.get("name") or "").lower() for q in queries)
    ]
    if not matches:
        print(f"No bundles matched: {', '.join(args.queries)}")
        return 1
    if len(matches) > args.max_matches:
        print(f"Matched {len(matches)} bundles; downloading first {args.max_matches} (override with --max-matches).")
        matches = matches[: args.max_matches]

    sess = _create_session(8)
    for idx, item in enumerate(matches, 1):
        out_path, dl_bytes, md5 = download_and_extract_item(manifest, item, ab_dir, session=sess)
        state_lbl = f"downloaded {_fmt_mb(dl_bytes)}" if dl_bytes > 0 else "already up-to-date"
        print(f"[{idx}/{len(matches)}] {item['name']} -> {out_path} ({state_lbl}, md5={md5[:8]})")
    return 0


def _cli_texts() -> int:
    print("Refreshing CN + Global English (EN) game-data translation tables...")
    import arknights_lib as al

    done: list[str] = []
    al.ensure_gamedata(force=True, progress=done)
    gd = al.load_gamedata(force_reload=True)
    print(f"Updated {len(done)} files -> {len(gd.operators)} operators, {len(gd.activities)} events ready (CN + EN).")
    return 0


def _cli_interactive(args: argparse.Namespace) -> int:
    args.refresh = False
    _cli_status(args)
    menu = [
        ("1", "ui_icons", True, "Sync UI Icons & Portraits (+ clean stale)"),
        ("2", "gamedata", True, "Sync Gamedata anon/*.bin (+ clean stale)"),
        ("3", "cg", False, "Sync Event & Story CGs"),
        ("4", "music", False, "Sync All In-Game Music (612 BGM tracks)"),
        ("5", "zoot", True, "Sync Complete ZOOT Pack (Art + Skins + CG + Music + Chibis + clean stale)"),
        ("6", "full", True, "Sync Full 1:1 Android Client (+ clean stale)"),
    ]
    print("\n Quick Sync Menu (reuses existing files in Arknights_Android):")
    for key, prof, _clean, label in menu:
        print(f"   [{key}] {label} (--profile {prof})")
    print("   [7] Update CN + English (EN) Text & Translation Tables (texts)")
    print("   [Enter / 0] Exit")
    try:
        choice = input("\n Select option [0-7]: ").strip()
    except (EOFError, KeyboardInterrupt):
        return 0
    if choice == "7":
        return _cli_texts()
    picked = next((row for row in menu if row[0] == choice), None)
    if not picked:
        return 0
    _key, prof, clean_flag, _label = picked
    sync_ns = argparse.Namespace(
        apk=args.apk,
        out=args.out,
        channel=args.channel,
        profile=prof,
        prefix=[],
        workers=12,
        limit=0,
        verify_md5=False,
        clean_stale=clean_flag,
        no_apk_seed=False,
    )
    return _cli_sync(sync_ns)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="arknights_hotupdate",
        description="Emulator-free Android APK Hot-Update tool for Arknights (CN/Bilibili).",
    )
    parser.add_argument("--apk", default="", help="Path to Android .apk file (auto-picks newest *.apk in D:\\A9GameDatacn if omitted)")
    parser.add_argument("--out", default="", help="Target assets/AB/Android folder (defaults to D:\\A9GameDatacn\\Arknights_Android\\assets\\AB\\Android)")
    parser.add_argument("--channel", choices=("bilibili", "official"), default="", help="Server channel (auto-detected from APK)")
    parser.add_argument("--interactive", action="store_true", help="Show status and interactive sync menu")

    sub = parser.add_subparsers(dest="cmd")

    p_status = sub.add_parser("status", help="Inspect APK, query live CDN version, and show missing sizes per profile")
    p_status.add_argument("--refresh", action="store_true", help="Force re-download remote hot_update_list.json")

    p_sync = sub.add_parser("sync", help="Download and extract hot-update bundles into assets/AB/Android")
    p_sync.add_argument("--profile", choices=tuple(PROFILES.keys()), default="zoot", help="Bundle subset profile (default: zoot)")
    p_sync.add_argument("--prefix", action="append", default=[], help="Custom relative folder/file prefix (repeatable)")
    p_sync.add_argument("--workers", type=int, default=12, help="Concurrent download workers (default: 12)")
    p_sync.add_argument("--limit", type=int, default=0, help="Download at most N missing files (0 = all)")
    p_sync.add_argument("--verify-md5", action="store_true", help="Verify MD5 checksums of existing local files")
    p_sync.add_argument("--clean-stale", action="store_true", help="Delete local old-hash .ab files not in remote manifest")
    p_sync.add_argument("--no-apk-seed", action="store_true", help="Skip seeding missing base files from local .apk")

    p_fetch = sub.add_parser("fetch", help="Fetch specific bundle(s) matching name/substring")
    p_fetch.add_argument("queries", nargs="+", help="Bundle relative path or substring (e.g. char_003_kalts)")
    p_fetch.add_argument("--max-matches", type=int, default=25, help="Maximum matched bundles to fetch (default: 25)")

    sub.add_parser("texts", help="Force-update CN + Global English (EN) text & translation tables")

    return parser


HOTUPDATE_LOG_FILE = APP_ROOT / "data" / "hotupdate.log"


def _setup_cli_logging() -> None:
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    root = logging.getLogger()
    root.setLevel(logging.INFO)

    if not any(isinstance(h, logging.StreamHandler) and not isinstance(h, logging.FileHandler) for h in root.handlers):
        console = logging.StreamHandler()
        console.setLevel(logging.WARNING)
        console.setFormatter(fmt)
        root.addHandler(console)

    try:
        HOTUPDATE_LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        target = HOTUPDATE_LOG_FILE.resolve()
        if not any(
            isinstance(h, logging.FileHandler) and Path(h.baseFilename).resolve() == target
            for h in root.handlers
        ):
            fh = RotatingFileHandler(
                HOTUPDATE_LOG_FILE,
                maxBytes=512 * 1024,
                backupCount=1,
                encoding="utf-8",
            )
            fh.setLevel(logging.INFO)
            fh.setFormatter(fmt)
            root.addHandler(fh)
    except OSError:
        pass


def main(argv: Optional[list[str]] = None) -> int:
    _setup_cli_logging()
    LOG.info("CLI invoked with args=%s", argv if argv is not None else sys.argv[1:])
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    if getattr(args, "interactive", False):
        return _cli_interactive(args)
    if not args.cmd or args.cmd == "status":
        if not hasattr(args, "refresh"):
            args.refresh = False
        return _cli_status(args)
    if args.cmd == "sync":
        return _cli_sync(args)
    if args.cmd == "fetch":
        return _cli_fetch(args)
    if args.cmd == "texts":
        return _cli_texts()
    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
