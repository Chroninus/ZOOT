import json
import re

tr = json.load(open("data/song_title_translations.json", encoding="utf-8"))["translations"]
print("total", len(tr))
for k in [
    "Bailar en la Cuerda Floja",
    "Der Tag neigt sich",
    "Ens Inexorable",
    "Mare Natus",
    "Summum Voti",
    "“诺言”",
    "Las Salvas",
    "冷却命运 (юродивый)",
    "FIVE超新星☆全能live时刻！",
    "8-bit弹雨与断罪之拳",
    "A Thousand Years Later",
    "Thin Snow (Instrumental)",
]:
    print(repr(k), "->", repr(tr.get(k)))
print("has Arsonist", "Arsonist" in tr, "Jobimesque" in tr)
bad = [(k, v) for k, v in tr.items() if re.search(r"[^\x00-\x7f]", v)]
print("non-ascii values", len(bad))
for row in bad:
    print(" ", row)
