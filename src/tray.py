"""Small event-driven Win32 notification-area icon, with no external packages."""
from __future__ import annotations

import ctypes
import logging
import os
import threading
import webbrowser
from ctypes import wintypes

if __package__:
    from .constants import APP_NAME, APP_VERSION, asset_path
else:
    from constants import APP_NAME, APP_VERSION, asset_path

log = logging.getLogger(__name__)
if os.name != "nt":
    raise OSError("The notification-area icon requires Windows")

user32 = ctypes.WinDLL("user32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)


class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class GUID(ctypes.Structure):
    _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                ("Data4", ctypes.c_ubyte * 8)]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND), ("uID", wintypes.UINT),
                ("uFlags", wintypes.UINT), ("uCallbackMessage", wintypes.UINT), ("hIcon", wintypes.HICON),
                ("szTip", wintypes.WCHAR * 128), ("dwState", wintypes.DWORD),
                ("dwStateMask", wintypes.DWORD), ("szInfo", wintypes.WCHAR * 256),
                ("uTimeoutOrVersion", wintypes.UINT), ("szInfoTitle", wintypes.WCHAR * 64),
                ("dwInfoFlags", wintypes.DWORD), ("guidItem", GUID), ("hBalloonIcon", wintypes.HICON)]


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE),
                ("hIcon", wintypes.HICON), ("hCursor", wintypes.HANDLE),
                ("hbrBackground", wintypes.HBRUSH), ("lpszMenuName", wintypes.LPCWSTR),
                ("lpszClassName", wintypes.LPCWSTR)]


user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
user32.RegisterClassW.restype = wintypes.ATOM
user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR,
    wintypes.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND,
    wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
user32.CreateWindowExW.restype = wintypes.HWND
user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = LRESULT
user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.GetMessageW.restype = ctypes.c_int
user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.TranslateMessage.restype = wintypes.BOOL
user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.DispatchMessageW.restype = LRESULT
user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.DestroyWindow.restype = wintypes.BOOL
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.PostMessageW.restype = wintypes.BOOL
user32.GetCursorPos.argtypes = [ctypes.POINTER(POINT)]
user32.GetCursorPos.restype = wintypes.BOOL
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.SetForegroundWindow.restype = wintypes.BOOL
user32.CreatePopupMenu.argtypes = []
user32.CreatePopupMenu.restype = wintypes.HMENU
user32.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR]
user32.AppendMenuW.restype = wintypes.BOOL
user32.TrackPopupMenu.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int,
                                  ctypes.c_int, wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.TrackPopupMenu.restype = wintypes.BOOL
user32.DestroyMenu.argtypes = [wintypes.HMENU]
user32.DestroyMenu.restype = wintypes.BOOL
user32.LoadIconW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR]
user32.LoadIconW.restype = wintypes.HICON
user32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT,
                              ctypes.c_int, ctypes.c_int, wintypes.UINT]
user32.LoadImageW.restype = wintypes.HICON
user32.DestroyIcon.argtypes = [wintypes.HICON]
user32.DestroyIcon.restype = wintypes.BOOL
user32.MessageBoxW.argtypes = [wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.UINT]
user32.MessageBoxW.restype = ctypes.c_int
user32.PostQuitMessage.argtypes = [ctypes.c_int]
user32.PostQuitMessage.restype = None
shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]
shell32.Shell_NotifyIconW.restype = wintypes.BOOL
kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
kernel32.GetModuleHandleW.restype = wintypes.HMODULE

WM_APP_TRAY = 0x8030
WM_APP_TRAY_CLOSE = 0x8031
WM_APP_TRAY_STATE = 0x8032
WM_LBUTTONUP, WM_LBUTTONDBLCLK, WM_RBUTTONUP, WM_CONTEXTMENU = 0x0202, 0x0203, 0x0205, 0x007B
NIM_ADD, NIM_DELETE, NIM_SETVERSION = 0, 2, 4
NIF_MESSAGE, NIF_ICON, NIF_TIP, NIF_INFO = 1, 2, 4, 0x10
NIIF_INFO = 1
IDI_APPLICATION = 32512
IMAGE_ICON, LR_LOADFROMFILE, LR_DEFAULTSIZE = 1, 0x0010, 0x0040
TPM_RETURNCMD, TPM_RIGHTBUTTON = 0x0100, 0x0002
ID_SETTINGS, ID_PAUSE, ID_RELOAD, ID_QUIT, ID_UPDATE = 1001, 1002, 1003, 1004, 1005
MB_YESNO, MB_ICONQUESTION, IDYES = 0x0004, 0x0020, 6


class TrayIcon:
    def __init__(self, open_settings, toggle_pause, reload_dictionaries, quit_app, is_paused,
                 check_updates=None, get_language=None):
        self.open_settings = open_settings
        self.toggle_pause = toggle_pause
        self.reload_dictionaries = reload_dictionaries
        self.quit_app = quit_app
        self.is_paused = is_paused
        self.check_updates = check_updates
        self.get_language = get_language or (lambda: "en")
        self._thread = None
        self._ready = threading.Event()
        self._hwnd = None
        self._nid = None
        self._wndproc_ref = None
        self._class_name = f"{APP_NAME.title()}Tray_{id(self):x}"
        self._paused = False
        self._icons = {"running": None, "paused": None}
        self._owned_icons = []

    def set_paused(self, paused: bool):
        self._paused = bool(paused)
        if self._hwnd:
            user32.PostMessageW(self._hwnd, WM_APP_TRAY_STATE, int(self._paused), 0)

    def start(self):
        self._thread = threading.Thread(target=self._run, name="autocomplete-tray", daemon=True)
        self._thread.start()
        if not self._ready.wait(5) or not self._hwnd:
            raise RuntimeError("Could not create the notification-area icon")

    def close(self):
        if self._hwnd:
            user32.PostMessageW(self._hwnd, WM_APP_TRAY_CLOSE, 0, 0)
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=2)

    def _show_menu(self):
        if __package__:
            from .i18n import translate
        else:
            from i18n import translate
        tr = lambda key: translate(self.get_language(), key)
        menu = user32.CreatePopupMenu()
        if not menu:
            return
        paused_label = tr("tray_resume" if self.is_paused() else "tray_pause") + " (Ctrl+Alt+Space)"
        user32.AppendMenuW(menu, 0, ID_SETTINGS, tr("tray_settings") + " (Ctrl+Alt+S)")
        user32.AppendMenuW(menu, 0, ID_PAUSE, paused_label)
        user32.AppendMenuW(menu, 0, ID_RELOAD, tr("tray_reload"))
        user32.AppendMenuW(menu, 0, ID_UPDATE, tr("tray_update"))
        user32.AppendMenuW(menu, 0, ID_QUIT, tr("tray_quit") + " (Ctrl+Alt+Q)")
        point = POINT()
        user32.GetCursorPos(ctypes.byref(point))
        user32.SetForegroundWindow(self._hwnd)
        command = user32.TrackPopupMenu(menu, TPM_RETURNCMD | TPM_RIGHTBUTTON,
                                        point.x, point.y, 0, self._hwnd, None)
        user32.DestroyMenu(menu)
        if command == ID_SETTINGS:
            self.open_settings()
        elif command == ID_PAUSE:
            self.toggle_pause()
        elif command == ID_RELOAD:
            self.reload_dictionaries()
        elif command == ID_UPDATE:
            self._start_update_check()
        elif command == ID_QUIT:
            self.quit_app()

    def _start_update_check(self):
        if self.check_updates is None:
            return
        threading.Thread(target=self._check_updates, name="snapcomplete-release-check", daemon=True).start()

    def _check_updates(self):
        try:
            release = self.check_updates()
        except Exception as exc:
            log.debug("Release check callback failed: %s", exc)
            release = None
        if release is None:
            self._show_balloon("Update check", "Could not reach GitHub. Try again later.")
        elif not release.get("update_available"):
            self._show_balloon("Update check", f"{APP_NAME} v{APP_VERSION} is up to date.")
        else:
            self.show_update_available(release)

    def show_update_available(self, release):
        version = release.get("version", "")
        release_url = release.get("html_url", "")
        body = release.get("body", "")
        notes = " ".join(body.split())[:500]
        message = f"Version v{version} is available.\n\n{notes}\n\nOpen the release page?" if notes else \
            f"Version v{version} is available.\n\nOpen the release page?"
        answer = user32.MessageBoxW(None, message, f"{APP_NAME} update", MB_YESNO | MB_ICONQUESTION)
        if answer == IDYES and release_url:
            webbrowser.open(release_url)

    def _show_balloon(self, title: str, message: str):
        if not self._nid:
            return
        self._nid.uFlags = NIF_INFO
        self._nid.szInfoTitle = title[:63]
        self._nid.szInfo = message[:255]
        self._nid.dwInfoFlags = NIIF_INFO
        shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(self._nid))

    def _window_proc(self, hwnd, message, wparam, lparam):
        if message == WM_APP_TRAY_STATE:
            if self._nid is not None:
                if __package__:
                    from .i18n import translate
                else:
                    from i18n import translate
                state_icon = self._icons["paused" if wparam else "running"]
                if state_icon:
                    self._nid.hIcon = state_icon
                self._nid.uFlags |= NIF_ICON | NIF_TIP
                self._nid.szTip = f"{APP_NAME} - {translate(self.get_language(), 'paused' if wparam else 'running')}"
                shell32.Shell_NotifyIconW(1, ctypes.byref(self._nid))  # NIM_MODIFY
            return 0
        if message == WM_APP_TRAY:
            event = lparam & 0xFFFF
            if event in (WM_LBUTTONUP, WM_LBUTTONDBLCLK):
                self.open_settings()
            elif event in (WM_RBUTTONUP, WM_CONTEXTMENU):
                self._show_menu()
            return 0
        if message == WM_APP_TRAY_CLOSE:
            if self._nid is not None:
                shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(self._nid))
            self._release_icons()
            user32.DestroyWindow(hwnd)
            self._hwnd = None
            user32.PostQuitMessage(0)
            return 0
        return user32.DefWindowProcW(hwnd, message, wparam, lparam)

    def _load_icon(self, filename: str):
        path = asset_path("assets", filename)
        try:
            icon = user32.LoadImageW(None, str(path), IMAGE_ICON, 0, 0,
                                     LR_LOADFROMFILE | LR_DEFAULTSIZE)
            if icon:
                self._owned_icons.append(icon)
                return icon
        except (OSError, TypeError):
            log.debug("Could not load tray icon %s", path, exc_info=True)
        return None

    def _release_icons(self):
        for icon in self._owned_icons:
            try:
                user32.DestroyIcon(icon)
            except OSError:
                pass
        self._owned_icons.clear()
        self._icons = {"running": None, "paused": None}

    def _run(self):
        @WNDPROC
        def wndproc(hwnd, message, wparam, lparam):
            return self._window_proc(hwnd, message, wparam, lparam)
        self._wndproc_ref = wndproc
        instance = kernel32.GetModuleHandleW(None)
        wndclass = WNDCLASSW(0, wndproc, 0, 0, instance, None, None, None, None, self._class_name)
        if not user32.RegisterClassW(ctypes.byref(wndclass)):
            error = ctypes.get_last_error()
            if error != 1410:
                log.error("Tray RegisterClassW failed: %d", error)
                self._ready.set()
                return
        hwnd_message = wintypes.HWND(-3)  # HWND_MESSAGE
        self._hwnd = user32.CreateWindowExW(0, self._class_name, f"{APP_NAME} tray", 0,
                                            0, 0, 0, 0, hwnd_message, None, instance, None)
        if not self._hwnd:
            log.error("Tray CreateWindowExW failed: %d", ctypes.get_last_error())
            self._ready.set()
            return
        icon_resource = ctypes.cast(ctypes.c_void_p(IDI_APPLICATION), wintypes.LPCWSTR)
        fallback_icon = user32.LoadIconW(None, icon_resource)
        running_icon = self._load_icon("snapcomplete.ico") or fallback_icon
        paused_icon = self._load_icon("snapcomplete_paused.ico") or running_icon
        self._icons = {"running": running_icon, "paused": paused_icon}
        icon = paused_icon if self._paused else running_icon
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(nid)
        nid.hWnd = self._hwnd
        nid.uID = 1
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = WM_APP_TRAY
        nid.hIcon = icon
        nid.szTip = f"{APP_NAME} v{APP_VERSION}"
        self._nid = nid
        if not shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid)):
            log.error("Shell_NotifyIconW(NIM_ADD) failed: %d", ctypes.get_last_error())
            self._ready.set()
            self._release_icons()
            return
        nid.uTimeoutOrVersion = 4  # NOTIFYICON_VERSION_4
        shell32.Shell_NotifyIconW(NIM_SETVERSION, ctypes.byref(nid))
        self._ready.set()
        message = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(message))
            user32.DispatchMessageW(ctypes.byref(message))

