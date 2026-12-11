"""Resolve read-only resources and writable data for ZOOT.

Running from source keeps everything next to the project files.  A frozen
PyInstaller build reads bundled resources from ``sys._MEIPASS`` but writes its
cache, logs and webview profile next to the executable, so a portable build
never tries to modify its temporary extraction directory.
"""

from __future__ import annotations

import sys
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))

if FROZEN:
    _bundle = getattr(sys, "_MEIPASS", None)
    RESOURCE_ROOT = Path(_bundle).resolve() if _bundle else Path(sys.executable).resolve().parent
    APP_ROOT = Path(sys.executable).resolve().parent
else:
    RESOURCE_ROOT = Path(__file__).resolve().parent
    APP_ROOT = RESOURCE_ROOT


def resource_path(*parts: str) -> Path:
    """Path to a file shipped inside the app bundle."""
    return RESOURCE_ROOT.joinpath(*parts)


def app_path(*parts: str) -> Path:
    """Path to a writable file or directory owned by this installation."""
    return APP_ROOT.joinpath(*parts)
