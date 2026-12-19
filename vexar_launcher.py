"""Desktop app launcher for VEXAR AI NEWS BOT.

This is the entry point of the Windows exe. It starts the dashboard server on
a free local port and shows it inside its own desktop window (pywebview /
Edge WebView2) with a custom title bar. Closing the window hides it to the
system tray so the app keeps running in the background. Only one instance
can run at a time.

Credits: VEXAR AI NEWS BOT by vegzam (aliabdolalinezhad@gmail.com,
https://github.com/vegzam). Open-source parts are listed in vexar/credits.py
and CREDITS.md.
"""
from __future__ import annotations

import argparse
import os
import socket
import sys
import threading
import time
import traceback
import webbrowser

from vexar import config, webapp

HOST = "127.0.0.1"
PREFERRED_PORTS = (8080, 8090, 8091, 8092)
WINDOW_TITLE = f"{config.APP_NAME} — Dashboard"
MUTEX_NAME = "Local\\VexarAINewsBot_SingleInstance"
ERROR_ALREADY_EXISTS = 183
SW_SHOW = 5
SW_RESTORE = 9

# Keep the single-instance mutex handle alive for the whole process lifetime.
_MUTEX_HANDLE = None


def _ensure_std_streams() -> None:
    """In windowed exe mode stdout/stderr are None. Give them a safe sink."""
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")


def _show_error(text: str) -> None:
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(0, text, config.APP_NAME, 0x10)
    except Exception:
        print(text)


def _port_free(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind((host, port))
            return True
        except OSError:
            return False


def _pick_port(host: str, wanted: int) -> int:
    if wanted:
        return wanted
    for port in PREFERRED_PORTS:
        if _port_free(host, port):
            return port
    return 0


# ---------- Single instance ----------

def _focus_existing_window() -> None:
    """Bring the window of the running instance to the front."""
    if sys.platform != "win32":
        return
    import ctypes

    user32 = ctypes.windll.user32
    for _ in range(20):
        hwnd = user32.FindWindowW(None, WINDOW_TITLE)
        if hwnd:
            if user32.IsIconic(hwnd):
                user32.ShowWindow(hwnd, SW_RESTORE)
            else:
                user32.ShowWindow(hwnd, SW_SHOW)
            user32.SetForegroundWindow(hwnd)
            return
        time.sleep(0.1)


def _acquire_single_instance() -> bool:
    """Return True if this is the only running instance.

    If another instance is running, focus its window and return False.
    """
    global _MUTEX_HANDLE
    if sys.platform != "win32":
        return True
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    handle = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        if handle:
            kernel32.CloseHandle(handle)
        _focus_existing_window()
        return False
    _MUTEX_HANDLE = handle
    return True


# ---------- Server ----------

def _run_server(host: str, port: int) -> tuple:
    server = webapp.create_server(host, port)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def _open_browser(url: str, thread: threading.Thread) -> None:
    threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        thread.join()
    except KeyboardInterrupt:
        pass


# ---------- Desktop window (title bar buttons + tray) ----------

class DesktopAPI:
    """Methods that the dashboard page can call with window.pywebview.api."""

    def __init__(self) -> None:
        self._window = None
        self._tray = None  # WinForms NotifyIcon (must be used on the UI thread)
        self._tray_menu = None
        self._tray_icon = None
        self._quitting = False

    # JS API
    def minimize(self) -> bool:
        if self._window is not None:
            self._window.minimize()
        return True

    def toggle_maximize(self) -> bool:
        if self._window is None:
            return False
        if _is_maximized(self._window):
            self._window.restore()
            return False
        self._window.maximize()
        return True

    def close(self) -> bool:
        """Close button: hide to the tray so the app keeps running."""
        self._hide_to_tray()
        return True

    # Internal
    def _hide_to_tray(self) -> None:
        if self._window is None:
            return
        if self._tray is None:
            # No tray available: a normal close ends the app.
            self._quitting = True
            self._window.destroy()
            return
        self._window.hide()

    def _show_window(self) -> None:
        if self._window is None:
            return
        try:
            self._window.show()
            self._window.restore()
        except Exception:
            pass

    def _on_closing(self) -> bool:
        """pywebview closing event: cancel the close and hide to the tray."""
        if self._quitting or self._tray is None:
            return True
        self._window.hide()
        return False

    def _dispose_tray(self) -> None:
        try:
            if self._notify is not None:
                self._notify.Visible = False
                self._notify.Dispose()
                self._notify = None
                self._tray = None
        except Exception:
            pass

    def _quit(self) -> None:
        self._quitting = True
        try:
            native = getattr(self._window, "native", None) if self._window is not None else None
            if native is not None:
                from System import Action

                if native.InvokeRequired:
                    native.Invoke(Action(self._dispose_tray))
                else:
                    self._dispose_tray()
        except Exception:
            pass
        try:
            if self._window is not None:
                self._window.destroy()
        except Exception:
            pass

    def _tray_open(self, sender=None, args=None) -> None:
        self._show_window()

    def _tray_quit(self, sender=None, args=None) -> None:
        threading.Thread(target=self._quit, name="vexar-quit", daemon=True).start()

    def _start_tray(self) -> None:
        """Create the system tray icon with WinForms (runs on the UI thread)."""
        try:
            from System.Drawing import Icon as WinIcon
            from System.Windows.Forms import ContextMenuStrip, NotifyIcon, ToolStripMenuItem

            icon_file = webapp.UI_DIR / "assets" / "logo.ico"
            icon = WinIcon(str(icon_file))
            menu = ContextMenuStrip()
            open_item = ToolStripMenuItem("Open dashboard")
            open_item.Click += self._tray_open
            quit_item = ToolStripMenuItem("Quit")
            quit_item.Click += self._tray_quit
            menu.Items.Add(open_item)
            menu.Items.Add(quit_item)
            notify = NotifyIcon()
            notify.Icon = icon
            notify.Text = config.APP_NAME
            notify.ContextMenuStrip = menu
            notify.MouseClick += self._tray_click
            notify.Visible = True
            self._notify = notify
            self._tray = notify
            self._tray_menu = menu
            self._tray_icon = icon
        except Exception:
            self._tray = None
            print(f"{config.APP_NAME}: tray icon failed.\n{traceback.format_exc()}")

    def _tray_click(self, sender, args) -> None:
        try:
            from System.Windows.Forms import MouseButtons

            if args.Button == MouseButtons.Left:
                self._tray_open()
        except Exception:
            pass

    def _setup_on_ui_thread(self) -> None:
        self._start_tray()
        try:
            _enable_resize(self._window)
        except Exception:
            pass

    def _on_started(self) -> None:
        """Runs in a helper thread after webview.start()."""
        for _ in range(150):
            native = getattr(self._window, "native", None) if self._window is not None else None
            if native is not None:
                break
            time.sleep(0.1)
        try:
            from System import Action

            native = self._window.native
            if native.InvokeRequired:
                native.Invoke(Action(self._setup_on_ui_thread))
            else:
                self._setup_on_ui_thread()
        except Exception:
            print(f"{config.APP_NAME}: tray setup failed.\n{traceback.format_exc()}")


def _hwnd(window) -> int:
    native = getattr(window, "native", None)
    handle = getattr(native, "Handle", None)
    if handle is None:
        return 0
    try:
        return int(handle.ToInt32())
    except Exception:
        try:
            return int(handle.ToInt64())
        except Exception:
            return 0


def _is_maximized(window) -> bool:
    if sys.platform != "win32":
        return False
    try:
        import ctypes

        hwnd = _hwnd(window)
        return bool(hwnd and ctypes.windll.user32.IsZoomed(hwnd))
    except Exception:
        return False


def _enable_resize(window) -> None:
    """Allow resizing a frameless window from its edges."""
    if sys.platform != "win32" or window is None:
        return
    import ctypes

    user32 = ctypes.windll.user32
    hwnd = _hwnd(window)
    if not hwnd:
        return
    GWL_STYLE = -16
    WS_THICKFRAME = 0x00040000
    WS_MAXIMIZEBOX = 0x00010000
    style = user32.GetWindowLongW(hwnd, GWL_STYLE)
    user32.SetWindowLongW(hwnd, GWL_STYLE, style | WS_THICKFRAME | WS_MAXIMIZEBOX)
    SWP_NOSIZE = 0x0001
    SWP_NOMOVE = 0x0002
    SWP_NOZORDER = 0x0004
    SWP_FRAMECHANGED = 0x0020
    user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER | SWP_FRAMECHANGED)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the VEXAR AI NEWS BOT desktop app.")
    parser.add_argument("--host", default=HOST)
    parser.add_argument("--port", type=int, default=0, help="0 finds a free port automatically")
    parser.add_argument("--browser", action="store_true", help="Open in the browser instead of a window")
    parser.add_argument("--self-test", action="store_true", help="Check bundled libraries and exit")
    args = parser.parse_args()

    _ensure_std_streams()

    if args.self_test:
        _self_test()
        return

    if args.browser:
        port = _pick_port(args.host, args.port)
        server, thread = _run_server(args.host, port)
        actual_port = server.server_address[1]
        url = f"http://{args.host}:{actual_port}"
        print(f"{config.APP_NAME}: {url}")
        try:
            _open_browser(url, thread)
        finally:
            server.shutdown()
            server.server_close()
        return

    # Second launch: focus the window that is already open and stop here.
    if not _acquire_single_instance():
        return

    port = _pick_port(args.host, args.port)
    server, thread = _run_server(args.host, port)
    actual_port = server.server_address[1]
    url = f"http://{args.host}:{actual_port}"

    try:
        try:
            import webview

            storage = config.BASE_DIR / "data" / "webview"
            storage.mkdir(parents=True, exist_ok=True)
            api = DesktopAPI()
            window = webview.create_window(
                WINDOW_TITLE,
                url,
                width=1280,
                height=840,
                min_size=(980, 640),
                frameless=True,
                easy_drag=False,
                background_color="#0a0e1a",
                js_api=api,
            )
            api._window = window
            window.events.closing += api._on_closing
            webview.start(
                gui="edgechromium",
                private_mode=False,
                storage_path=str(storage),
                func=api._on_started,
            )
        except Exception:
            print(f"{config.APP_NAME}: window failed, opening browser.\n{traceback.format_exc()}")
            _open_browser(url, thread)
    finally:
        try:
            server.shutdown()
            server.server_close()
        except Exception:
            pass


def _self_test() -> None:
    """Print which bundled parts work. Used to check the packaged exe."""
    checks = {}
    for name in ("torch", "transformers", "sentencepiece", "telegram", "webview", "clr"):
        try:
            __import__(name)
            checks[name] = "ok"
        except Exception as exc:
            checks[name] = f"FAIL: {exc}"
    text = (
        f"version={config.PROJECT_VERSION}\n"
        f"base_dir={config.BASE_DIR}\n"
        f"resource_dir={config.RESOURCE_DIR}\n"
        + "\n".join(f"{key}={value}" for key, value in checks.items())
        + "\n"
    )
    print(text)
    try:
        (config.BASE_DIR / "self_test.txt").write_text(text, encoding="utf-8")
    except Exception:
        pass


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # show errors even without a console window
        _show_error(f"{config.APP_NAME} could not start:\n\n{exc}\n\n{traceback.format_exc()}")
        raise
