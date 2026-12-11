"""Rewrite the mirrored React bundle for offline/native use.

Run after copying the upstream bundle into ``site/scripts``.

Patches
-------
1. Public path: ``https://web.hycdn.cn/siren/site/`` -> ``/`` so lazy chunks
   and images resolve locally.
2. Startup auto-selection: the global layout effect dispatches
   ``player/selectSong`` with ``player.autoplay`` (the first song of the newest
   album) on every non-``/music/<cid>`` route.  That preselected song made the
   now-playing bar appear on launch and made the first click start audio.  The
   effect is replaced with a no-op; a song is only selected when the user picks
   one.
"""

import sys
from pathlib import Path

BUNDLE = Path(__file__).resolve().parent.parent / "site/scripts/umi.87fedd26.js"

PATCHES = [
    (
        'n.p="https://web.hycdn.cn/siren/site/"',
        'n.p="/"',
    ),
    (
        's(n)||d.current||f({type:"player/selectSong",'
        'cid:d.autoplay?d.autoplay:d.list.length>0?d.list[0].cid:null})',
        "void 0",
    ),
]


def main() -> int:
    text = BUNDLE.read_text(encoding="utf-8")
    changed = False
    for old, new in PATCHES:
        count = text.count(old)
        print(f"{count} occurrence(s) of {old[:60]!r}")
        if count:
            text = text.replace(old, new)
            changed = True
    if changed:
        BUNDLE.write_text(text, encoding="utf-8")
        print("bundle patched")
    else:
        print("bundle already patched")
    return 0


if __name__ == "__main__":
    sys.exit(main())
