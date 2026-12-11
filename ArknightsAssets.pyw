"""Console-free entry point: ``pythonw.exe ArknightsAssets.pyw`` (auto-uses local .venv)."""

import site
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV_SITE = ROOT / ".venv" / "Lib" / "site-packages"
if not getattr(sys, "frozen", False) and VENV_SITE.is_dir():
    sys.path.insert(0, str(VENV_SITE))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import arknights_native

arknights_native.main()
