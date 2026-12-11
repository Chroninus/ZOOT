"""Borderless Windows desktop shell for the Monster Siren local mirror.

Launch with ``pythonw.exe native.py`` (or double-click ``MonsterSiren.pyw``) to
run without a console window.  The FastAPI mirror is started in a background
thread on a free localhost port, and the pinned Edge WebView2 renderer from
pywebview hosts the site in a frameless window.  The window keeps native
Windows edge-resizing even though it has no title bar or frame.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import json
import logging
from logging.handlers import RotatingFileHandler
import os
import socket
import sys
import threading
import time
import traceback
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

TITLE = "Monster Siren"
NOW_PLAYING_TITLE = "Monster Siren - Now Playing"
HOST = "127.0.0.1"
DEFAULT_PORT = 8787
PORT_SPAN = 40
NP_WIDTH = 320
MINI_WIDTH = 280
MINI_HEIGHT = 200  # 32px shared title bar + a compact Now Playing section
PIN_SETTINGS = ROOT / "data" / "native_settings.json"
LOG_FILE = ROOT / "data" / "native.log"
ICON_FILE = ROOT / "site" / "images" / "favicon.ico"

logger = logging.getLogger("monster_siren.native")


def setup_logging() -> None:
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    target = LOG_FILE.resolve()
    if not any(
        isinstance(item, logging.FileHandler) and Path(item.baseFilename).resolve() == target
        for item in root.handlers
    ):
        handler = RotatingFileHandler(
            LOG_FILE,
            maxBytes=512 * 1024,
            backupCount=1,
            encoding="utf-8",
        )
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
        )
        root.addHandler(handler)


def show_error(message: str) -> None:
    logger.error(message)
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, message, TITLE, 0x10)
    except Exception:
        pass


def pick_port(preferred: int = DEFAULT_PORT) -> int:
    """Return the first free localhost port, starting at the preferred one."""
    for port in range(preferred, preferred + PORT_SPAN):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            try:
                probe.bind((HOST, port))
            except OSError:
                continue
            return port
    raise RuntimeError(
        f"no free TCP port in {preferred}-{preferred + PORT_SPAN - 1}"
    )


def wait_until_ready(port: int, timeout: float = 25.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
            client.settimeout(0.4)
            try:
                client.connect((HOST, port))
                return
            except OSError:
                time.sleep(0.05)
    raise RuntimeError("the local mirror did not start in time")


# --- Borderless window resizing -------------------------------------------
#
# WinForms renders a frameless window without WS_THICKFRAME, so it has no
# native resize borders.  Adding WS_THICKFRAME gives Windows its resizing
# logic back, and WM_NCCALCSIZE is answered without the default frame
# calculation so the client area still covers the whole window.  WM_NCHITTEST
# then reports the window edges as sizing borders.

WM_NCCALCSIZE = 0x0083
WM_NCHITTEST = 0x0084
GWL_WNDPROC = -4
GWL_STYLE = -16
GWL_EXSTYLE = -20
WS_THICKFRAME = 0x00040000
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020
SW_HIDE = 0
SW_SHOW = 5
SW_MINIMIZE = 6
SW_RESTORE = 9
HWND_TOPMOST = -1
HWND_NOTOPMOST = -2
HTCLIENT = 1
HTLEFT = 10
HTRIGHT = 11
HTTOP = 12
HTTOPLEFT = 13
HTTOPRIGHT = 14
HTBOTTOM = 15
HTBOTTOMLEFT = 16
HTBOTTOMRIGHT = 17

_WNDPROC = ctypes.WINFUNCTYPE(
    ctypes.c_ssize_t,
    ctypes.wintypes.HWND,
    ctypes.wintypes.UINT,
    ctypes.wintypes.WPARAM,
    ctypes.wintypes.LPARAM,
)


# A private user32 instance is used here so the argument types we set cannot
# interfere with pywebview's own (untyped) user32 calls.
_win32 = None


def win32():
    global _win32
    if _win32 is not None:
        return _win32

    u = ctypes.WinDLL("user32", use_last_error=True)
    u.IsWindow.argtypes = [ctypes.wintypes.HWND]
    u.IsWindow.restype = ctypes.wintypes.BOOL
    u.GetWindowRect.argtypes = [
        ctypes.wintypes.HWND,
        ctypes.POINTER(ctypes.wintypes.RECT),
    ]
    u.GetWindowRect.restype = ctypes.wintypes.BOOL
    u.SetWindowPos.argtypes = [
        ctypes.wintypes.HWND,
        ctypes.wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.wintypes.UINT,
    ]
    u.SetWindowPos.restype = ctypes.wintypes.BOOL
    u.ShowWindow.argtypes = [ctypes.wintypes.HWND, ctypes.c_int]
    u.ShowWindow.restype = ctypes.wintypes.BOOL
    u.SetForegroundWindow.argtypes = [ctypes.wintypes.HWND]
    u.SetForegroundWindow.restype = ctypes.wintypes.BOOL
    u.IsZoomed.argtypes = [ctypes.wintypes.HWND]
    u.IsZoomed.restype = ctypes.wintypes.BOOL
    u.GetWindowLongPtrW.argtypes = [ctypes.wintypes.HWND, ctypes.c_int]
    u.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    u.SetWindowLongPtrW.argtypes = [
        ctypes.wintypes.HWND,
        ctypes.c_int,
        ctypes.c_ssize_t,
    ]
    u.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    try:
        u.GetDpiForWindow.argtypes = [ctypes.wintypes.HWND]
        u.GetDpiForWindow.restype = ctypes.wintypes.UINT
    except AttributeError:
        pass
    _win32 = u
    return u


def window_handle(window) -> int | None:
    form = getattr(window, "native", None)
    if form is None:
        return None
    try:
        return int(form.Handle.ToInt64())
    except Exception:
        return None


def window_rect(hwnd: int) -> tuple[int, int, int, int] | None:
    rect = ctypes.wintypes.RECT()
    if not win32().GetWindowRect(hwnd, ctypes.byref(rect)):
        return None
    return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top


def move_window(hwnd: int, x: int, y: int, width: int, height: int) -> None:
    win32().SetWindowPos(
        hwnd,
        0,
        int(x),
        int(y),
        int(width),
        int(height),
        SWP_NOZORDER | SWP_NOACTIVATE,
    )


def dpi_scale(hwnd: int) -> float:
    try:
        return max(1.0, win32().GetDpiForWindow(hwnd) / 96.0)
    except (AttributeError, ValueError, ZeroDivisionError):
        return 1.0


def hide_from_taskbar(hwnd: int) -> None:
    """Make a window a tool window so only the main window counts in Windows."""
    if not hwnd or not win32().IsWindow(hwnd):
        return
    style = win32().GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
    style = (style | WS_EX_TOOLWINDOW) & ~WS_EX_APPWINDOW
    win32().SetWindowLongPtrW(hwnd, GWL_EXSTYLE, style)


class BorderlessResizer:
    """Native edge resizing for a frameless WinForms window."""

    _live: list["BorderlessResizer"] = []

    def __init__(self, form, border: float = 6.0) -> None:
        # Use a private WinDLL instance: setting argtypes on the shared
        # ``ctypes.windll.user32`` would also affect pywebview's own calls
        # (its window.move() passes NULL for the size arguments).
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
        user32.SetWindowLongPtrW.argtypes = [
            ctypes.wintypes.HWND,
            ctypes.c_int,
            ctypes.c_ssize_t,
        ]
        user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
        user32.GetWindowLongPtrW.argtypes = [ctypes.wintypes.HWND, ctypes.c_int]
        user32.CallWindowProcW.restype = ctypes.c_ssize_t
        user32.CallWindowProcW.argtypes = [
            ctypes.c_void_p,
            ctypes.wintypes.HWND,
            ctypes.wintypes.UINT,
            ctypes.wintypes.WPARAM,
            ctypes.wintypes.LPARAM,
        ]
        user32.IsZoomed.argtypes = [ctypes.wintypes.HWND]
        user32.IsZoomed.restype = ctypes.wintypes.BOOL
        user32.SetWindowPos.argtypes = [
            ctypes.wintypes.HWND,
            ctypes.wintypes.HWND,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.wintypes.UINT,
        ]
        user32.SetWindowPos.restype = ctypes.wintypes.BOOL
        user32.GetWindowRect.argtypes = [
            ctypes.wintypes.HWND,
            ctypes.POINTER(ctypes.wintypes.RECT),
        ]
        user32.GetWindowRect.restype = ctypes.wintypes.BOOL
        try:
            user32.GetDpiForWindow.argtypes = [ctypes.wintypes.HWND]
            user32.GetDpiForWindow.restype = ctypes.wintypes.UINT
        except AttributeError:
            pass

        self._user32 = user32
        self._hwnd = form.Handle.ToInt64()
        try:
            scale = user32.GetDpiForWindow(self._hwnd) / 96.0
        except AttributeError:
            scale = 1.0
        self._border = max(4, round(border * scale))

        self._proc = _WNDPROC(self._wnd_proc)
        self._previous = user32.SetWindowLongPtrW(
            self._hwnd,
            GWL_WNDPROC,
            ctypes.cast(self._proc, ctypes.c_void_p).value,
        )

        style = user32.GetWindowLongPtrW(self._hwnd, GWL_STYLE)
        user32.SetWindowLongPtrW(self._hwnd, GWL_STYLE, style | WS_THICKFRAME)
        user32.SetWindowPos(
            self._hwnd,
            0,
            0,
            0,
            0,
            0,
            SWP_NOMOVE
            | SWP_NOSIZE
            | SWP_NOZORDER
            | SWP_NOACTIVATE
            | SWP_FRAMECHANGED,
        )
        BorderlessResizer._live.append(self)
        logger.info("native resize borders enabled (%s px)", self._border)

    def _hit_test(self, hwnd, lparam) -> int | None:
        if self._user32.IsZoomed(hwnd):
            return None
        x = ctypes.c_short(lparam & 0xFFFF).value
        y = ctypes.c_short((lparam >> 16) & 0xFFFF).value
        rect = ctypes.wintypes.RECT()
        if not self._user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return None
        b = self._border
        left = rect.left <= x < rect.left + b
        right = rect.right - b <= x < rect.right
        top = rect.top <= y < rect.top + b
        bottom = rect.bottom - b <= y < rect.bottom
        if left and top:
            return HTTOPLEFT
        if right and top:
            return HTTOPRIGHT
        if left and bottom:
            return HTBOTTOMLEFT
        if right and bottom:
            return HTBOTTOMRIGHT
        if left:
            return HTLEFT
        if right:
            return HTRIGHT
        if top:
            return HTTOP
        if bottom:
            return HTBOTTOM
        return None

    def _wnd_proc(self, hwnd, msg, wparam, lparam):
        try:
            if msg == WM_NCCALCSIZE:
                if wparam:
                    # Keep the client area identical to the window rectangle.
                    return 0
            elif msg == WM_NCHITTEST:
                result = self._hit_test(hwnd, lparam)
                if result is not None:
                    return result
        except Exception:
            logger.exception("window procedure error")
        return self._user32.CallWindowProcW(
            self._previous, hwnd, msg, wparam, lparam
        )


def start_server():
    import uvicorn

    from app import app

    port = pick_port()
    config = uvicorn.Config(
        app,
        host=HOST,
        port=port,
        log_level="info",
        log_config=None,
        access_log=False,
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(
        target=server.run, name="monster-siren-server", daemon=True
    )
    thread.start()
    wait_until_ready(port)
    logger.info("server ready at http://%s:%s", HOST, port)
    return server, thread, port


class NativeApi:
    """Window helpers exposed to native.js as window.pywebview.api.*"""

    def __init__(self) -> None:
        self._window = None
        self._np_window = None  # Kept as a None alias for legacy calls.
        self._maximized = False
        self._site_hidden = False  # Expanded by default in the unified window.
        self._compact = False
        self._mini = False
        self._expanded_rect = None
        self._pinned = self._load_pinned()

    # --- small persisted setting ------------------------------------------
    @staticmethod
    def _load_pinned() -> bool:
        try:
            return bool(json.loads(PIN_SETTINGS.read_text(encoding="utf-8")).get("pinned", False))
        except Exception:
            # Not pinned until the user asks for it via the pin button.
            return False

    @staticmethod
    def _save_pinned(pinned: bool) -> None:
        try:
            PIN_SETTINGS.parent.mkdir(parents=True, exist_ok=True)
            PIN_SETTINGS.write_text(
                json.dumps({"pinned": bool(pinned)}), encoding="utf-8"
            )
        except Exception:
            logger.exception("could not save now-playing window settings")

    # --- window helpers ---------------------------------------------------
    def _ui_call(self, func) -> None:
        """Run ``func`` on the WinForms UI thread when one is available."""
        form = getattr(self._window, "native", None)
        if form is None or not getattr(form, "InvokeRequired", False):
            func()
            return
        try:
            from System import Action

            form.Invoke(Action(func))
        except Exception:
            logger.exception("UI thread dispatch failed")
            func()

    def _np_width_px(self, hwnd: int | None = None) -> int:
        hwnd = hwnd or window_handle(self._window) or 0
        return max(1, round(NP_WIDTH * dpi_scale(hwnd)))

    def _mini_width_px(self, hwnd: int | None = None) -> int:
        hwnd = hwnd or window_handle(self._window) or 0
        return max(1, round(MINI_WIDTH * dpi_scale(hwnd)))

    def _set_visible(self, hwnd: int | None, visible: bool) -> None:
        if not hwnd or not win32().IsWindow(hwnd):
            return
        win32().ShowWindow(hwnd, SW_SHOW if visible else SW_HIDE)

    def _work_area(self) -> tuple[int, int, int, int]:
        """Monitor work area (excludes the taskbar) for the primary window."""
        rect = ctypes.wintypes.RECT()
        ok = win32().SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0)
        if not ok:
            return 0, 0, 1920, 1040
        return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top

    def set_compact(self, compact: bool) -> bool:
        """Resize the single window to the sidebar when the site collapses."""
        self._compact = bool(compact)
        # Mini mode owns the window geometry; do not fight its shorter height.
        if self._mini:
            return self._compact
        hwnd = window_handle(self._window)
        if not hwnd or not win32().IsWindow(hwnd) or win32().IsZoomed(hwnd):
            return self._compact

        def apply() -> None:
            rect = window_rect(hwnd)
            if not rect:
                return
            if self._compact:
                if self._expanded_rect is None:
                    self._expanded_rect = rect
                move_window(
                    hwnd, rect[0], rect[1], self._np_width_px(hwnd), rect[3]
                )
            else:
                target = self._expanded_rect or rect
                move_window(hwnd, target[0], target[1], target[2], target[3])
                self._expanded_rect = None

        self._ui_call(apply)
        return self._compact

    def set_mini(self, mini: bool) -> bool:
        """Shrink the window to the top Now Playing control section."""
        mini = bool(mini)
        # If the MSR panel is already collapsed, first restore the full width so
        # the snapshot we keep is the real expanded window, not the narrow one.
        if mini and self._compact:
            self.set_compact(False)
        self._mini = mini
        hwnd = window_handle(self._window)
        if not hwnd or not win32().IsWindow(hwnd):
            return self._mini
        if win32().IsZoomed(hwnd):
            win32().ShowWindow(hwnd, SW_RESTORE)
            self._maximized = False

        def apply() -> None:
            rect = window_rect(hwnd)
            if not rect:
                return
            if self._mini:
                if self._expanded_rect is None:
                    self._expanded_rect = rect
                move_window(
                    hwnd, rect[0], rect[1], self._mini_width_px(hwnd), MINI_HEIGHT
                )
            else:
                target = self._expanded_rect or rect
                move_window(hwnd, target[0], target[1], target[2], target[3])
                self._expanded_rect = None

        self._ui_call(apply)
        return self._mini

    def mini_state(self) -> bool:
        return self._mini

    def minimize_window(self) -> bool:
        """Regular Windows minimize for the unified window."""
        hwnd = window_handle(self._window)
        if hwnd and win32().IsWindow(hwnd):
            win32().ShowWindow(hwnd, SW_MINIMIZE)
        return True

    def minimize(self):
        """Legacy alias used by older panel chrome."""
        return self.minimize_window()

    def hide_main(self):
        """Legacy name: collapse the right panel in the unified window."""
        return self.collapse_site()

    def restore_main(self):
        """Legacy name: expand the right panel in the unified window."""
        return self.expand_site()

    def set_site_collapsed(self, collapsed: bool) -> bool:
        """Store panel state; shell.js mirrors it into the DOM."""
        self._site_hidden = bool(collapsed)
        return not self._site_hidden

    def collapse_site(self):
        self._compact = True
        return self.set_site_collapsed(True)

    def expand_site(self):
        self._compact = False
        return self.set_site_collapsed(False)

    def toggle_site(self):
        return self.set_site_collapsed(not self._site_hidden)

    def site_state(self):
        return not self._site_hidden

    def detach_now_playing(self):
        # One unified window: there is nothing to detach any more.
        return True

    def dock_now_playing(self):
        return self.expand_site()

    def set_pinned(self, pinned: bool):
        """Apply and persist top-most state to both app windows."""
        self._pinned = bool(pinned)
        flag = HWND_TOPMOST if self._pinned else HWND_NOTOPMOST
        hwnd = window_handle(self._window)
        if hwnd and win32().IsWindow(hwnd):
            win32().SetWindowPos(
                hwnd,
                flag,
                0,
                0,
                0,
                0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
            )
        self._save_pinned(self._pinned)
        return self._pinned

    def toggle_pin(self):
        """Keep the whole app above other applications."""
        return self.set_pinned(not self._pinned)

    def pin_state(self):
        return self._pinned

    def maximize_state(self):
        return self._maximized

    def toggle_maximize(self):
        """Bridge for the title-bar maximize/restore button."""
        self._toggle_maximize()
        return self._maximized

    def maximize_main(self):
        """Maximize the whole unified window over the working area."""
        form = getattr(self._window, "native", None)
        if form is None:
            return False

        from System import Action
        from System.Windows.Forms import FormWindowState

        def apply() -> None:
            form.WindowState = FormWindowState.Maximized

        form.Invoke(Action(apply))
        self._maximized = True
        return True

    def close(self):
        return self.close_app()

    def close_app(self):
        """Close the single unified window."""
        try:
            if self._window is not None:
                self._window.destroy()
        except Exception:
            logger.exception("error closing the native window")
        return True

    def save_download(self, url: str, filename: str = ""):
        """Show a native Save As dialog and stream a local URL to disk.

        WebView2's built-in download UI is easy to lose behind a frameless
        window, so downloads go through this method instead.  The dialog is
        marshalled to the WinForms UI thread; the transfer itself happens on
        the pywebview bridge thread.
        """
        try:
            form = getattr(self._window, "native", None)
            if form is None:
                return {"ok": False, "error": "The native window is not ready yet."}

            from System import Action
            from System.Windows.Forms import DialogResult, SaveFileDialog

            safe_name = self._safe_download_name(filename, url)
            suffix = Path(safe_name).suffix.lower()
            filters = {
                ".flac": "FLAC audio (*.flac)|*.flac|All files (*.*)|*.*",
                ".zip": "ZIP archive (*.zip)|*.zip|All files (*.*)|*.*",
            }

            dialog = SaveFileDialog()
            dialog.Title = "Save download"
            dialog.FileName = safe_name
            dialog.Filter = filters.get(suffix, "All files (*.*)|*.*")
            dialog.AddExtension = True
            dialog.OverwritePrompt = True
            dialog.CheckPathExists = True
            dialog.RestoreDirectory = True
            downloads = Path.home() / "Downloads"
            if downloads.is_dir():
                dialog.InitialDirectory = str(downloads)

            picked = {"path": None}

            def show_dialog() -> None:
                try:
                    if dialog.ShowDialog(form) == DialogResult.OK:
                        picked["path"] = dialog.FileName
                finally:
                    dialog.Dispose()

            form.Invoke(Action(show_dialog))
            target = picked["path"]
            if not target:
                logger.info("download cancelled: %s", safe_name)
                return {"ok": False, "cancelled": True}

            target_path = Path(target)
            if suffix and target_path.suffix.lower() != suffix:
                target_path = target_path.with_suffix(suffix)
            target_path.parent.mkdir(parents=True, exist_ok=True)

            logger.info("downloading %s -> %s", url, target_path)
            request = urllib.request.Request(
                url, headers={"User-Agent": "MonsterSiren/1.0"}
            )
            with urllib.request.urlopen(request, timeout=180) as response:
                with target_path.open("wb") as out:
                    while True:
                        chunk = response.read(1024 * 256)
                        if not chunk:
                            break
                        out.write(chunk)
            logger.info("saved %s (%s bytes)", target_path, target_path.stat().st_size)
            return {"ok": True, "path": str(target_path)}
        except Exception as exc:
            logger.exception("native download failed")
            return {"ok": False, "error": str(exc)}

    @staticmethod
    def _safe_download_name(filename: str, url: str) -> str:
        import re
        import urllib.parse

        name = (filename or "").strip()
        if not name:
            path = urllib.parse.urlparse(url).path
            name = urllib.parse.unquote(Path(path).name) or "download"
        name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", name).strip(" .")
        if not name:
            name = "download"
        stem, ext = os.path.splitext(name)
        if stem.upper() in {
            "CON",
            "PRN",
            "AUX",
            "NUL",
            "COM1",
            "COM2",
            "COM3",
            "COM4",
            "COM5",
            "COM6",
            "COM7",
            "COM8",
            "COM9",
            "LPT1",
            "LPT2",
            "LPT3",
            "LPT4",
            "LPT5",
            "LPT6",
            "LPT7",
            "LPT8",
            "LPT9",
        }:
            name = "_" + name
            stem, ext = os.path.splitext(name)
        if len(name) > 180:
            name = stem[: 180 - len(ext)] + ext
        return name

    def _toggle_maximize(self) -> None:
        form = getattr(self._window, "native", None)
        if form is None:
            # Fallback for non-Windows backends (not normally used here).
            if self._maximized:
                self._window.restore()
            else:
                self._window.maximize()
            self._maximized = not self._maximized
            return

        from System import Action
        from System.Windows.Forms import FormWindowState

        def apply():
            if form.WindowState == FormWindowState.Maximized:
                form.WindowState = FormWindowState.Normal
                self._maximized = False
            else:
                # The sidebar is now part of this window, so maximise normally.
                form.WindowState = FormWindowState.Maximized
                self._maximized = True

        form.Invoke(Action(apply))


def run() -> int:
    setup_logging()
    logger.info("starting native shell from %s", ROOT)

    import webview

    # Downloads (FLAC tracks / album ZIPs) use a native save dialog.
    webview.settings["ALLOW_DOWNLOADS"] = True

    server, server_thread, port = start_server()

    api = NativeApi()
    window = webview.create_window(
        TITLE,
        f"http://{HOST}:{port}/shell",
        js_api=api,
        width=1360,
        height=800,
        min_size=(MINI_WIDTH, MINI_HEIGHT),
        frameless=True,
        easy_drag=False,
        shadow=True,
        background_color="#05080c",
        confirm_close=False,
    )
    api._window = window

    resizer: dict[str, BorderlessResizer] = {}

    def enable_resize() -> None:
        try:
            form = getattr(window, "native", None)
            if form is None:
                return

            from System import Action

            def apply() -> None:
                if resizer:
                    return
                try:
                    resizer["value"] = BorderlessResizer(form)
                except Exception:
                    logger.exception("could not enable native resizing")

            form.Invoke(Action(apply))
        except Exception:
            logger.exception("could not schedule native resizing")

    def on_shown() -> None:
        enable_resize()
        if api._pinned:
            api.set_pinned(True)
        api.set_site_collapsed(False)

    window.events.shown += on_shown

    icon = str(ICON_FILE) if ICON_FILE.exists() else None
    try:
        webview.start(
            debug=bool(os.environ.get("MONSTER_SIREN_DEBUG")),
            private_mode=False,
            storage_path=str(ROOT / "data" / "webview"),
            icon=icon,
        )
    finally:
        server.should_exit = True
        server_thread.join(timeout=5)
        logger.info("native shell stopped")

    return 0


def main() -> None:
    try:
        raise SystemExit(run())
    except SystemExit:
        raise
    except Exception:
        detail = traceback.format_exc()
        tail = detail.strip().splitlines()[-1]
        show_error(
            "Monster Siren could not start.\n\n"
            f"{tail}\n\nDetails: {LOG_FILE}"
        )
        logger.exception("fatal error")
        raise SystemExit(1)


if __name__ == "__main__":
    main()

