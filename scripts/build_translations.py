"""Build English translations for every non-English song title.

The map is display-only: tags, filenames and downloads keep the original title.
"""
import json
import re
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = DATA / "song_title_translations.json"

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": UA})

NON_LATIN = re.compile(
    r"[\u0400-\u04ff\u0530-\u058f\u0590-\u05ff\u0600-\u06ff\u0900-\u097f"
    r"\u0e00-\u0e7f\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af]"
)

# Human-reviewed fixes for names where machine translation loses the meaning.
OVERRIDES = {
    "......已至。": "...It Has Arrived.",
    "37℃": "37°C",
    "8-bit弹雨与断罪之拳": "8-bit Bullet Rain and the Fist of Conviction",
    "FIVE超新星☆全能live时刻！": "FIVE Supernova ☆ All-Round Live Moment!",
    "“坏家伙”来了！": "\"Bad Guys\" Are Here!",
    "Абсолю́тный нуль температу́ры(absolute zero)": "Absolute Zero Temperature",
    "Непоколебимость（不屈）": "Unyielding (Unyielding)",
    "УраУра": "Hooray Hooray",
    "ложь": "Lie",
    "Дом": "Home",
    "Прощание": "Farewell",
    "Прощание (Instrumental)": "Farewell (Instrumental)",
    "Тонкий снег": "Thin Snow",
    "Тонкий снег (Instrumental)": "Thin Snow (Instrumental)",
    "Тысячу лет спустя": "A Thousand Years Later",
    "冰面之下": "Under the Ice",
    "击壤歌": "Song of the Beaten Earth",
    "冲破穹顶": "Break Through the Dome",
    "水花": "Splash",
    "滑梯冲浪": "Slide Surfing",
    "沙滩小憩": "Beach Break",
    "倾潮": "Crashing Tide",
    "醉飞尘": "Drunken Flying Dust",
    "迟日": "Lingering Sun",
    "冷却命运 (юродивый)": "Cooling Fate (Holy Fool)",
    "海愿": "Sea Wish",
    "Las Salvas": "The Salvoes",
    "Когда душе твоей больно": "When Your Soul Hurts",
}

# Titles that only exist in the Spotify-exclusive list.
EXTRA_TITLES = ["Когда душе твоей больно"]

SMALL_WORDS = {
    "a", "an", "the", "and", "or", "of", "in", "on", "at", "to", "for",
    "with", "from", "by", "as", "but", "nor", "so", "yet", "per", "via",
    "vs", "vs.",
}

# Coined English names / proper nouns that Google mis-detects as another
# language; translating them produces nonsense, so leave them as-is.
REMOVE = {
    "Arsonist",
    "Jobimesque",
    "Mirari",
    "Somniomancer [null set]",
}


def _cap_word(word):
    for i, ch in enumerate(word):
        if ch.isalpha():
            return word[:i] + ch.upper() + word[i + 1:]
    return word


def polish(value):
    """Tidy machine output: drop zero-width spaces, title-case the result."""
    value = value.replace("\u200b", " ").replace("\ufeff", " ")
    value = re.sub(r"\s+", " ", value).strip()
    if not value:
        return value
    words = value.split(" ")
    last = len(words) - 1
    out = []
    for i, word in enumerate(words):
        core = re.sub(r"^[^\w]+|[^\w]+$", "", word).lower()
        if 0 < i < last and core in SMALL_WORDS:
            out.append(word.lower())
        else:
            out.append(_cap_word(word))
    return " ".join(out)



def clean(text):
    text = (text or "").strip()
    text = text.replace("（", "(").replace("）", ")")
    text = text.replace("：", ": ").replace("，", ", ")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def accepted(original, translated, lang):
    """Only keep translations that add real information."""
    translated = clean(translated)
    if not translated:
        return None
    if translated.casefold() == original.casefold():
        return None
    # Compare letters/numbers only: punctuation-only changes are noise.
    key = lambda s: re.sub(r"[\W_]+", "", s, flags=re.UNICODE).casefold()
    if key(translated) == key(original):
        return None
    if lang and lang.lower().startswith("en") and not NON_LATIN.search(original):
        return None
    return translated


def translate_batch(items):
    params = [
        ("client", "dict-chrome-ex"),
        ("sl", "auto"),
        ("tl", "en"),
        ("ie", "UTF-8"),
        ("oe", "UTF-8"),
    ]
    params += [("q", t) for t in items]
    for attempt in range(4):
        try:
            r = SESSION.get(
                "https://clients5.google.com/translate_a/t",
                params=params,
                timeout=40,
            )
            if r.status_code == 200:
                parsed = r.json()
                if isinstance(parsed, list) and len(parsed) == len(items):
                    return parsed
            elif r.status_code in (429, 500, 502, 503):
                time.sleep(3 + attempt * 4)
                continue
        except Exception:
            time.sleep(2 + attempt * 2)
    return None


def main():
    songs = json.loads((DATA / "songs.json").read_text(encoding="utf-8"))["data"]["list"]
    names = []
    seen = set()
    for s in songs:
        name = (s.get("name") or "").strip()
        if name and name not in seen:
            seen.add(name)
            names.append(name)
    for name in EXTRA_TITLES:
        if name and name not in seen:
            seen.add(name)
            names.append(name)

    existing = {}
    langs = {}
    skipped = []
    if OUT.exists():
        try:
            doc = json.loads(OUT.read_text(encoding="utf-8"))
            existing = doc.get("translations", {})
            langs = doc.get("langs", {})
            skipped = doc.get("skipped", [])
        except Exception:
            existing = {}

    todo = [
        n for n in names
        if n not in existing and n not in skipped and n not in REMOVE
    ]
    print(f"titles: {len(names)}, cached: {len(existing)}, todo: {len(todo)}")

    translations = dict(existing)
    skipped = set(skipped)
    # The clients5 endpoint silently returns empty rows for batches larger
    # than ~10 titles, so keep batches small.
    for i in range(0, len(todo), 10):
        batch = todo[i:i + 10]
        parsed = translate_batch(batch)
        if parsed is None:
            print("  batch failed:", batch[:2])
            continue
        for original, row in zip(batch, parsed):
            if not isinstance(row, list) or len(row) < 2:
                continue
            translated, lang = row[0], row[1]
            langs[original] = lang
            if original in OVERRIDES:
                translations[original] = OVERRIDES[original]
                continue
            value = accepted(original, translated, lang)
            if value:
                translations[original] = value
            else:
                skipped.add(original)
        print(f"  {min(i + 10, len(todo))}/{len(todo)}")
        time.sleep(1.2)

    for original, value in OVERRIDES.items():
        if original in seen:
            translations[original] = value

    translations = {
        original: polish(value)
        for original, value in translations.items()
        if polish(value) and original not in REMOVE
    }

    OUT.write_text(
        json.dumps(
            {
                "translations": dict(sorted(translations.items())),
                "langs": dict(sorted(langs.items())),
                "skipped": sorted(n for n in skipped if n not in translations),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print("wrote", len(translations), "translations ->", OUT)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
