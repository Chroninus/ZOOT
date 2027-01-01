"""Desktop shell for ZOOT (Zeroth Order Oil Tank).

``ZOOT.pyw`` (or ``pythonw arknights_native.py``) starts the FastAPI backend on
a free localhost port in a background thread and opens a pywebview window.  All
assets are read from the installed Bilibili/CN client; operator, skill, event
and story CG metadata comes from the cached community game-data mirror.
"""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
import os
import socket
import sys
import threading
import time
import traceback
from pathlib import Path

SOURCE_ROOT = Path(__file__).resolve().parent
if str(SOURCE_ROOT) not in sys.path:
    sys.path.insert(0, str(SOURCE_ROOT))

from zoot_paths import APP_ROOT, RESOURCE_ROOT  # noqa: E402

# A frozen build keeps logs, cache and the webview profile next to the exe.
ROOT = APP_ROOT

TITLE = "ZOOT (Zeroth Order Oil Tank)"
HOST = "127.0.0.1"
DEFAULT_PORT = 8791
PORT_SPAN = 40
LOG_FILE = ROOT / "data" / "arknights_native.log"
ICON_FILE = RESOURCE_ROOT / "assets" / "zoot.ico"

logger = logging.getLogger("arknights.native")


LOG_MAX_BYTES = 512 * 1024
LOG_BACKUP_COUNT = 1


def setup_logging() -> None:
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    (ROOT / "data" / "webview_arknights").mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    target = str(LOG_FILE.resolve())
    if not any(
        isinstance(item, logging.FileHandler) and Path(item.baseFilename).resolve() == Path(target)
        for item in root.handlers
    ):
        handler = RotatingFileHandler(
            LOG_FILE,
            maxBytes=LOG_MAX_BYTES,
            backupCount=LOG_BACKUP_COUNT,
            encoding="utf-8",
        )
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        root.addHandler(handler)


def show_error(message: str) -> None:
    logger.error(message)
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, message, TITLE, 0x10)
    except Exception:
        pass


def pick_port(preferred: int = DEFAULT_PORT) -> int:
    for port in range(preferred, preferred + PORT_SPAN):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            try:
                probe.bind((HOST, port))
            except OSError:
                continue
            return port
    raise RuntimeError(f"no free TCP port in {preferred}-{preferred + PORT_SPAN - 1}")


def wait_until_ready(port: int, timeout: float = 40.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
            client.settimeout(0.4)
            try:
                client.connect((HOST, port))
                return
            except OSError:
                time.sleep(0.05)
    raise RuntimeError("the local ZOOT server did not start in time")


def start_server():
    import uvicorn

    from arknights_app import app

    port = pick_port()
    config = uvicorn.Config(
        app,
        host=HOST,
        port=port,
        log_level="warning",
        log_config=None,
        access_log=False,
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, name="arknights-server", daemon=True)
    thread.start()
    wait_until_ready(port)
    logger.info("server ready at http://%s:%s", HOST, port)
    return server, thread, port


def run() -> int:
    setup_logging()
    logger.info("starting ZOOT desktop shell from %s", ROOT)

    import webview

    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ZOOT.Arknights.Archive")
    except Exception:
        pass

    webview.settings["ALLOW_DOWNLOADS"] = True

    server, server_thread, port = start_server()

    webview.create_window(
        TITLE,
        f"http://{HOST}:{port}/",
        width=1480,
        height=920,
        min_size=(980, 640),
        background_color="#0e1117",
        confirm_close=False,
    )

    icon = str(ICON_FILE) if ICON_FILE.is_file() else None
    try:
        webview.start(
            debug=bool(os.environ.get("ARKNIGHTS_DEBUG")),
            private_mode=False,
            storage_path=str(ROOT / "data" / "webview_arknights"),
            icon=icon,
        )
    finally:
        server.should_exit = True
        server_thread.join(timeout=5)
        logger.info("ZOOT desktop shell stopped")

    return 0


def main() -> None:
    # Required for frozen Windows builds that use multiprocessing indirectly.
    try:
        import multiprocessing

        multiprocessing.freeze_support()
    except Exception:
        pass
    try:
        raise SystemExit(run())
    except SystemExit:
        raise
    except Exception:
        detail = traceback.format_exc()
        tail = detail.strip().splitlines()[-1]
        show_error(
            "ZOOT (Zeroth Order Oil Tank) could not start.\n\n"
            f"{tail}\n\nDetails: {LOG_FILE}"
        )
        logger.exception("fatal error")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
