"""Build the standalone ``ZOOT.exe`` desktop application.

Run from the project root:

    python build_zoot_exe.py

The result is a single windowed executable at ``dist/ZOOT.exe`` and a copy at
``ZOOT.exe`` in the project root.  The existing ``cache``, ``data`` and
``tools/ffmpeg`` folders are used at runtime, so a build in this folder keeps
the current library without re-downloading anything.

FFmpeg is intentionally not embedded: the official Windows binary is ~165 MB
and would make every one-file launch re-extract it.  ZOOT looks for
``tools/ffmpeg/bin/ffmpeg.exe`` next to the executable first.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
BUILD = ROOT / "build" / "pyinstaller"
ICON = ROOT / "assets" / "zoot.ico"
WEB = ROOT / "web" / "arknights"
ENTRY = ROOT / "ZOOT.pyw"


def main() -> int:
    if not ENTRY.exists():
        raise SystemExit(f"missing entry point: {ENTRY}")

    args = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",
        "--onefile",
        "--noupx",
        "--name",
        "ZOOT",
        "--icon",
        str(ICON),
        "--distpath",
        str(DIST),
        "--workpath",
        str(BUILD),
        "--specpath",
        str(BUILD),
        "--paths",
        str(ROOT),
        "--add-data",
        f"{WEB};web/arknights",
        "--add-data",
        f"{ROOT / 'data' / 'arknights_event_dates.json'};data",
        "--add-data",
        f"{ROOT / 'data' / 'arknights_cg_events.json'};data",
        # Uvicorn imports its loop/protocol implementations dynamically.
        "--collect-submodules",
        "uvicorn",
        # UnityPy ships type trees plus a native extension and decoder wheels.
        "--collect-all",
        "UnityPy",
        # UnityPy.export imports its audio converter (and fmod_toolkit) even for
        # texture decoding, so the bundled FMOD runtime is required at runtime.
        "--collect-all",
        "fmod_toolkit",
        "--collect-all",
        "pyfmodex",
        # astc_encoder reads archspec's bundled CPU JSON at import time.
        "--collect-all",
        "archspec",
        "--hidden-import",
        "texture2ddecoder",
        "--hidden-import",
        "astc_encoder",
        "--hidden-import",
        "etcpak",
        "--hidden-import",
        "lz4.block",
        "--hidden-import",
        "anyio._backends._asyncio",
        # pywebview selects the Windows backend at runtime.
        "--hidden-import",
        "webview.platforms.winforms",
        "--hidden-import",
        "webview.platforms.edgechromium",
        "--exclude-module",
        "tkinter",
        str(ENTRY),
    ]

    print("Building ZOOT.exe ...")
    subprocess.run(args, cwd=ROOT, check=True)

    built = DIST / "ZOOT.exe"
    if not built.exists():
        raise SystemExit(f"build finished but {built} is missing")

    portable = ROOT / "ZOOT.exe"
    shutil.copy2(built, portable)
    size_mb = portable.stat().st_size / (1024 * 1024)
    print(f"Built {portable} ({size_mb:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
