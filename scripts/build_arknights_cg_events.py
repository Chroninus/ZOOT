"""Build data/arknights_cg_events.json from the terra-archive CG gallery.

The gallery at https://terra-archive.pages.dev/ (saved locally as HTML) groups
story CGs by the event that introduced them.  The game asset names alone are
ambiguous: numeric prefixes are reused between events, and a single texture can
appear in several later events.  This script resolves the gallery grouping into
a deterministic texture -> event index used by arknights_lib._cg_context().

Usage:
    python scripts/build_arknights_cg_events.py [path/to/terra_gallery.html]

The gallery file defaults to the copy in the OpenCode temp directory.  Dates
are CN release dates; re-run this script when a new gallery snapshot is
available.
"""

from __future__ import annotations

import html
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
OUT_PATH = DATA_DIR / "arknights_cg_events.json"
DEFAULT_GALLERY = Path.home() / "AppData/Local/Temp/opencode/terra_gallery.html"

# Main Theme episodes.  CN release dates; episodes 0-4 launched together.
MAIN_DATES = {
    0: "2019-05-01",
    1: "2019-05-01",
    2: "2019-05-01",
    3: "2019-05-01",
    4: "2019-05-01",
    5: "2019-06-09",
    6: "2019-12-24",
    7: "2020-05-01",
    8: "2020-11-01",
    9: "2021-09-17",
    10: "2022-04-14",
    11: "2022-10-11",
    12: "2023-04-06",
    13: "2023-10-08",
    14: "2024-05-01",
    15: "2025-04-07",
    16: "2025-10-09",
    17: "2026-04-30",
}

# The community date file only carries the rerun date for some older events,
# and is missing a few others.  These are the original CN release dates.
EVENT_DATE_OVERRIDES = {
    "Ancient Forge": "2020-01-09",
    "Near Light": "2021-11-01",
    "Break the Ice": "2021-12-21",
    "Invitation to Wine": "2022-01-25",
    "Guide Ahead": "2022-03-15",
    "Stultifera Navis": "2022-05-01",
    "Lingering Echoes": "2022-06-09",
    "Until the Land Becomes a Lime": "2026-08-01",
    "The Moon Walks on Water": "2026-09-04",
    "Yet Another Wave": "2026-10-09",
    "Time, Forward!": "2026-11-01",
}

# Events whose CG bundles are absent from the gallery snapshot, but whose
# numeric texture prefix is known from the CN release schedule.
EXTRA_EVENTS = [
    {
        "order": 90,
        "name": "Stars Won't Sleep",
        "groupName": "Stars Won't Sleep",
        "kind": "event",
        "episode": None,
        "date": "2026-12-02",
        "prefixes": ["80"],
        "textures": [],
    },
]

# Extra numeric prefixes used by an existing gallery event.
EVENT_PREFIX_OVERRIDES = {
    "To the Grinning Valley": ["75"],  # 075_mini* mini-story CGs
}


def norm(text: str) -> str:
    text = text.lower()
    text = re.sub(r"\[[^\]]*\]", " ", text)
    text = re.sub(r"\b(re-?run)\b", " ", text)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def load_date_lookup() -> dict[str, str]:
    """Normalized English event name -> earliest known CN date."""
    raw = json.loads((DATA_DIR / "arknights_event_dates.json").read_text(encoding="utf-8"))
    lookup: dict[str, str] = {}
    for row in (raw.get("events") or {}).values():
        names = [row.get("enName"), row.get("name")]
        start = (row.get("start") or "").strip()
        if not start:
            continue
        for name in names:
            if not name:
                continue
            key = norm(name)
            if key and (key not in lookup or start < lookup[key]):
                lookup[key] = start
    return lookup


def match_date(name: str, lookup: dict[str, str]) -> str:
    key = norm(name)
    if key in lookup:
        return lookup[key]
    candidates = [
        (other_key, date)
        for other_key, date in lookup.items()
        if other_key.startswith(key) or key.startswith(other_key)
    ]
    if candidates:
        return min(date for _key, date in candidates)
    return ""


def parse_gallery(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8")
    groups = re.split(r'<div class="gl-group[^"]*">', text)
    lookup = load_date_lookup()
    events: list[dict] = []

    for order, group in enumerate(groups[1:], 1):
        heading = re.search(r"<h3>(.*?)</h3>", group, re.S)
        if not heading:
            continue
        title = html.unescape(
            re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", heading.group(1)))
        ).strip()
        unreleased = "Unreleased" in title
        clean = re.sub(r"\s*Unreleased\s*$", "", title).strip()

        episode = None
        main = re.match(r"^Main story Episode (\d+) (.+?) \d+$", clean)
        if main:
            episode = int(main.group(1))
            name = main.group(2).strip()
            group_name = f"Episode {episode:02d} \u00b7 {name}"
            date = MAIN_DATES.get(episode, "")
            kind = "main"
        else:
            event = re.match(r"^Event (.+?) \d+$", clean)
            if not event:
                continue
            name = event.group(1).strip()
            group_name = name
            date = match_date(name, lookup)
            kind = "event"

        date = EVENT_DATE_OVERRIDES.get(name, date)
        textures = sorted(
            {
                texture.lower()
                for texture in re.findall(r'/assets/story/cut/([^"?]+)\.webp', group)
            }
        )
        if not textures and not any(item["name"] == name for item in EXTRA_EVENTS):
            continue

        events.append(
            {
                "order": order,
                "name": name,
                "groupName": group_name,
                "kind": kind,
                "episode": episode,
                "date": date,
                "unreleased": unreleased and not date,
                "textures": textures,
            }
        )

    for extra in EXTRA_EVENTS:
        if not any(event["name"] == extra["name"] for event in events):
            events.append(dict(extra))

    for event in events:
        event["prefixes"] = sorted(
            set(event.get("prefixes") or [])
            | set(EVENT_PREFIX_OVERRIDES.get(event["name"], []))
        )

    return events


def resolve_owners(events: list[dict]) -> tuple[dict[str, int], dict[str, int]]:
    """Resolve each texture and numeric prefix to a single owning event order."""
    occurrences: dict[str, list[dict]] = defaultdict(list)
    for event in events:
        for texture in event["textures"]:
            occurrences[texture].append(event)

    def owner_key(event: dict) -> tuple:
        # Prefer released events, then the earliest appearance.
        return (0 if event["date"] else 1, event["date"] or "9999-99-99", event["order"])

    texture_owners: dict[str, int] = {}
    for texture, candidates in occurrences.items():
        texture_owners[texture] = min(candidates, key=owner_key)["order"]

    by_order = {event["order"]: event for event in events}
    prefix_counts: dict[str, Counter] = defaultdict(Counter)
    for texture, order in texture_owners.items():
        match = re.match(r"^(\d{1,3})[_.]", texture)
        if match:
            prefix_counts[str(int(match.group(1)))][order] += 1
    for event in events:
        for prefix in event["prefixes"]:
            prefix_counts[str(int(prefix))][event["order"]] += 1000

    prefix_owners: dict[str, int] = {}
    for prefix, counts in prefix_counts.items():
        # Highest texture count, then the earliest dated event.
        top = max(counts.values())
        tied = [by_order[order] for order, count in counts.items() if count == top]
        prefix_owners[prefix] = min(tied, key=owner_key)["order"]

    return texture_owners, prefix_owners


def main() -> int:
    gallery = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_GALLERY
    if not gallery.exists():
        print(f"gallery not found: {gallery}", file=sys.stderr)
        return 1

    events = parse_gallery(gallery)
    texture_owners, prefix_owners = resolve_owners(events)

    payload = {
        "version": 2,
        "source": "terra-archive CG gallery + CN release dates",
        "generated": datetime.now().strftime("%Y-%m-%d"),
        "events": events,
        "textureOwners": texture_owners,
        "prefixOwners": prefix_owners,
    }
    OUT_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8"
    )

    dated = sum(1 for event in events if event["date"])
    print(
        f"wrote {OUT_PATH}: {len(events)} events ({dated} dated), "
        f"{len(texture_owners)} textures, {len(prefix_owners)} prefixes"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
