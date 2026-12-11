"""Build a static CN event-date map for the local Arknights asset viewer.

The installed client only ships ``activity_table.basicInfo`` for activities
that are still visible, so older music/art folders have no dates.  This script
combines two community datasets to recover them:

* ``arkpedia-data/source/data/regional-schedules.json`` maps EN event names to
  their ``activityId`` (the same id used by the client folders).
* ``arkpedia-data/source/data/events/events_YYYY.json`` carries the CN date
  range for each event name.

Output: ``data/arknights_event_dates.json`` (safe to ship with the app).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import requests

BASE = "https://raw.githubusercontent.com/arkpedia/arkpedia-data/main/source/data/"
OUT = Path(__file__).resolve().parent.parent / "data" / "arknights_event_dates.json"


def get_json(url: str):
    response = requests.get(url, timeout=180)
    response.raise_for_status()
    return response.json()


def norm(name: str) -> str:
    text = (name or "").replace("\u2013", "-").replace("\u2014", "-")
    text = re.sub(r"^\[[^\]]+\]\s*", "", text)
    text = re.sub(r"\s+", " ", text).strip().lower()
    return text


def parse_cn_range(value: str) -> tuple[str, str]:
    """Return (start, end) as YYYY-MM-DD from ``2020/09/24–2020/10/08``."""
    value = (value or "").replace("\u2013", "-").replace("\u2014", "-")
    parts = [p.strip() for p in value.split("-") if p.strip()]
    # Dates contain slashes, so a plain split on "-" would break them.  The
    # en dash was already normalised, giving exactly two date halves.
    match = re.findall(r"(\d{4}[/-]\d{1,2}[/-]\d{1,2})", value)
    if len(match) < 1:
        return "", ""
    start = match[0].replace("/", "-")
    end = match[1].replace("/", "-") if len(match) > 1 else ""

    def pad(text: str) -> str:
        y, m, d = text.split("-")
        return f"{int(y):04d}-{int(m):02d}-{int(d):02d}"

    return pad(start), pad(end) if end else ""


def main() -> None:
    schedules = get_json(BASE + "regional-schedules.json")
    cn_events = []
    for year in range(2020, 2028):
        try:
            cn_events.extend(get_json(BASE + f"events/events_{year}.json"))
        except Exception as exc:  # pragma: no cover - network diagnostic
            print(f"skip events_{year}: {exc}")

    by_name: dict[str, dict] = {}
    for event in cn_events:
        name = event.get("name") or ""
        date_range = (event.get("cn") or {}).get("dateRange") or ""
        if not name or not date_range:
            continue
        start, end = parse_cn_range(date_range)
        if not start:
            continue
        by_name[norm(name)] = {
            "name": name,
            "start": start,
            "end": end,
            "dateRange": date_range,
        }

    rows: dict[str, dict] = {}
    missing = []
    for key, info in (schedules.get("servers", {}).get("en", {}).get("events") or {}).items():
        activity_id = info.get("activityId") or ""
        if not activity_id:
            continue
        local = info.get("localName") or key
        found = by_name.get(norm(local)) or by_name.get(norm(key))
        if not found:
            missing.append((key, local, activity_id))
            continue
        rows[activity_id] = {
            "id": activity_id,
            "name": found["name"],
            "start": found["start"],
            "end": found["end"],
            "cnRange": found["dateRange"],
            "enName": local,
            "enStart": info.get("startAt") or "",
            "enEnd": info.get("endAt") or "",
        }

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(
        json.dumps(
            {
                "source": BASE + "regional-schedules.json",
                "generated": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
                "events": dict(sorted(rows.items())),
                "unmatched": [
                    {"key": key, "localName": local, "activityId": aid}
                    for key, local, aid in missing
                ],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"wrote {OUT} with {len(rows)} event ids ({len(missing)} unmatched)")
    for activity_id in ("act13d0", "act10d5", "act10d0", "act9d0", "act56side", "act1crisisv2"):
        print(activity_id, rows.get(activity_id))


if __name__ == "__main__":
    main()
