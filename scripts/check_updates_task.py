"""Background update checker for ZOOT (CN CDN + CN/EN Community Gamedata).

Designed to be run silently via Windows Task Scheduler (`pythonw.exe`).
Checks:
1. Live CN Android `resVersion` from Hypergryph `network_config` vs local
   `Arknights_Android/assets/AB/Android/hot_update_list.json`.
2. Latest GitHub commit SHAs for CN (`Kengxxiao/ArknightsGameData`) and
   Global EN (`ArknightsAssets/ArknightsGamedata`) gamedata tables.

When a new update is detected (and hasn't been notified yet), shows a native
Windows Toast notification (no console window) reminding the user to sync
via ZOOT or `HotUpdate.bat`.
"""

from __future__ import annotations

import argparse
import json
import logging
from logging.handlers import RotatingFileHandler
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Optional

import requests

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import arknights_hotupdate as ahu  # noqa: E402

STATE_FILE = ROOT / "cache" / "arknights" / "hotupdate" / "update_check_state.json"
LOG_FILE = ROOT / "data" / "hotupdate.log"
ICON_FILE = ROOT / "assets" / "zoot.ico"

GITHUB_COMMIT_CHECKS = {
    "cn_gamedata": "https://api.github.com/repos/Kengxxiao/ArknightsGameData/commits?path=zh_CN/gamedata/excel&per_page=1",
    "en_gamedata": "https://api.github.com/repos/ArknightsAssets/ArknightsGamedata/commits?path=en/gamedata/excel&per_page=1",
}

LOG = logging.getLogger("arknights.update_check")


def _setup_log() -> None:
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    if not root.handlers:
        fh = RotatingFileHandler(LOG_FILE, maxBytes=512 * 1024, backupCount=1, encoding="utf-8")
        fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        root.addHandler(fh)


def _read_state() -> dict[str, Any]:
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _write_state(doc: dict[str, Any]) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_suffix(".json.part")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(STATE_FILE)


def _local_res_version() -> str:
    ab_dir = ahu.resolve_default_ab_dir()
    hul = ab_dir / "hot_update_list.json"
    if not hul.is_file():
        return ""
    try:
        return str(json.loads(hul.read_text(encoding="utf-8")).get("versionId") or "")
    except Exception:
        return ""


def _github_latest_sha(url: str) -> Optional[str]:
    try:
        resp = requests.get(
            url,
            headers={"Accept": "application/vnd.github+json", "User-Agent": "ZOOT-UpdateChecker"},
            timeout=12,
        )
        if resp.status_code != 200:
            return None
        items = resp.json()
        if isinstance(items, list) and items:
            return str(items[0].get("sha") or "")[:12]
    except Exception:
        pass
    return None


def show_windows_toast(title: str, body: str) -> None:
    """Show a native Windows 10/11 toast notification without external packages."""
    title_ps = title.replace("'", "''")
    body_ps = body.replace("'", "''")
    icon_uri = ICON_FILE.resolve().as_uri() if ICON_FILE.is_file() else ""
    icon_xml = f"<image placement='appLogoOverride' src='{icon_uri}'/>" if icon_uri else ""

    ps_script = f"""
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null
$xml = New-Object Windows.Data.Xml.Dom.XmlDocument
$xml.LoadXml(@"
<toast>
  <visual>
    <binding template="ToastGeneric">
      {icon_xml}
      <text>{title_ps}</text>
      <text>{body_ps}</text>
    </binding>
  </visual>
</toast>
"@)
$toast = [Windows.UI.Notifications.ToastNotification]::new($xml)
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('ZOOT.Arknights.Archive').Show($toast)
"""
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
            check=True,
            capture_output=True,
            creationflags=flags,
            timeout=15,
        )
    except Exception:
        LOG.exception("Failed to show Windows toast notification")


def check_once(force_notify: bool = False) -> int:
    _setup_log()
    prev = _read_state()
    updates: list[str] = []

    # 1. Check CN CDN resVersion
    local_res = _local_res_version()
    remote_res = ""
    client_ver = ""
    try:
        v_info = ahu.fetch_version_info(channel="bilibili", platform="Android")
        remote_res = v_info.get("resVersion", "")
        client_ver = v_info.get("clientVersion", "")
    except Exception as exc:
        LOG.warning("CN CDN version check failed: %s", exc)

    if remote_res and remote_res != local_res:
        if force_notify or prev.get("notified_res_version") != remote_res:
            updates.append(f"CN CDN ({client_ver or 'Android'}: {remote_res})")

    # 2. Check CN & EN Gamedata GitHub commits
    cn_sha = _github_latest_sha(GITHUB_COMMIT_CHECKS["cn_gamedata"])
    en_sha = _github_latest_sha(GITHUB_COMMIT_CHECKS["en_gamedata"])

    if cn_sha and prev.get("cn_sha") and cn_sha != prev.get("cn_sha"):
        if force_notify or prev.get("notified_cn_sha") != cn_sha:
            updates.append("CN Gamedata (JSON)")
    if en_sha and prev.get("en_sha") and en_sha != prev.get("en_sha"):
        if force_notify or prev.get("notified_en_sha") != en_sha:
            updates.append("Global EN Translation")

    new_state = {
        "checked_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "local_res_version": local_res,
        "remote_res_version": remote_res or prev.get("remote_res_version", ""),
        "cn_sha": cn_sha or prev.get("cn_sha", ""),
        "en_sha": en_sha or prev.get("en_sha", ""),
        "notified_res_version": prev.get("notified_res_version", ""),
        "notified_cn_sha": prev.get("notified_cn_sha", ""),
        "notified_en_sha": prev.get("notified_en_sha", ""),
    }

    if updates:
        msg = "Detected updates: " + ", ".join(updates) + ". Open ZOOT or HotUpdate.bat to sync."
        LOG.info(msg)
        print(msg)
        show_windows_toast("ZOOT · Arknights Update Available", ", ".join(updates) + "\nOpen ZOOT or HotUpdate.bat to sync.")
        if remote_res:
            new_state["notified_res_version"] = remote_res
        if cn_sha:
            new_state["notified_cn_sha"] = cn_sha
        if en_sha:
            new_state["notified_en_sha"] = en_sha
    else:
        LOG.info("No new CN/EN updates (res=%s, cn=%s, en=%s)", remote_res or local_res, cn_sha, en_sha)
        print("Up to date.")

    _write_state(new_state)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="ZOOT CN/EN update checker for Windows Task Scheduler.")
    parser.add_argument("--test-toast", action="store_true", help="Force-send a test Windows notification if any mismatch exists")
    args = parser.parse_args()
    return check_once(force_notify=args.test_toast)


if __name__ == "__main__":
    raise SystemExit(main())
