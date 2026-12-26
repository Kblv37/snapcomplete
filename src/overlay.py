"""Event-driven, non-activating ghost text overlay for Windows."""
from __future__ import annotations

import ctypes
import logging
import os
import threading
from ctypes import wintypes

if __package__:
    from .constants import APP_NAME
else:
    from constants import APP_NAME

log = logging.getLogger(__name__)
if os.name != "nt":
    raise OSError("The ghost-text overlay requires Windows")

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)


class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class RECT(ctypes.Structure):
    _fields_ = [("left", wintypes.LONG), ("top", wintypes.LONG),
                ("right", wintypes.LONG), ("bottom", wintypes.LONG)]


class SIZE(ctypes.Structure):
    _fields_ = [("cx", wintypes.LONG), ("cy", wintypes.LONG)]


class GUITHREADINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("hwndActive", wintypes.HWND), ("hwndFocus", wintypes.HWND),
                ("hwndCapture", wintypes.HWND), ("hwndMenuOwner", wintypes.HWND),
                ("hwndMoveSize", wintypes.HWND), ("hwndCaret", wintypes.HWND),
                ("rcCaret", RECT)]


class PAINTSTRUCT(ctypes.Structure):
    _fields_ = [("hdc", wintypes.HDC), ("fErase", wintypes.BOOL), ("rcPaint", RECT),
                ("fRestore", wintypes.BOOL), ("fIncUpdate", wintypes.BOOL),
                ("rgbReserved", ctypes.c_ubyte * 32)]


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC),
                ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
                ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]


user32.GetForegroundWindow.argtypes = []
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.GetGUIThreadInfo.argtypes = [wintypes.DWORD, ctypes.POINTER(GUITHREADINFO)]
user32.GetGUIThreadInfo.restype = wintypes.BOOL
user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(POINT)]
user32.ClientToScreen.restype = wintypes.BOOL
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(RECT)]
user32.GetWindowRect.restype = wintypes.BOOL
user32.GetCursorPos.argtypes = [ctypes.POINTER(POINT)]
user32.GetCursorPos.restype = wintypes.BOOL
user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
user32.RegisterClassW.restype = wintypes.ATOM
user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR,
    wintypes.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
user32.CreateWindowExW.restype = wintypes.HWND
user32.SetLayeredWindowAttributes.argtypes = [wintypes.HWND, wintypes.DWORD, wintypes.BYTE, wintypes.DWORD]
user32.SetLayeredWindowAttributes.restype = wintypes.BOOL
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
    ctypes.c_int, ctypes.c_int, wintypes.UINT]
user32.SetWindowPos.restype = wintypes.BOOL
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.ShowWindow.restype = wintypes.BOOL
user32.InvalidateRect.argtypes = [wintypes.HWND, ctypes.POINTER(RECT), wintypes.BOOL]
user32.InvalidateRect.restype = wintypes.BOOL
user32.BeginPaint.argtypes = [wintypes.HWND, ctypes.POINTER(PAINTSTRUCT)]
user32.BeginPaint.restype = wintypes.HDC
user32.EndPaint.argtypes = [wintypes.HWND, ctypes.POINTER(PAINTSTRUCT)]
user32.EndPaint.restype = wintypes.BOOL
user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(RECT)]
user32.GetClientRect.restype = wintypes.BOOL
user32.FillRect.argtypes = [wintypes.HDC, ctypes.POINTER(RECT), wintypes.HBRUSH]
user32.FillRect.restype = ctypes.c_int
user32.FrameRect.argtypes = [wintypes.HDC, ctypes.POINTER(RECT), wintypes.HBRUSH]
user32.FrameRect.restype = ctypes.c_int
gdi32.SetBkMode.argtypes = [wintypes.HDC, ctypes.c_int]
gdi32.SetBkMode.restype = ctypes.c_int
gdi32.SetTextColor.argtypes = [wintypes.HDC, wintypes.COLORREF]
gdi32.SetTextColor.restype = wintypes.COLORREF
gdi32.TextOutW.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.LPCWSTR, ctypes.c_int]
gdi32.TextOutW.restype = wintypes.BOOL
user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.GetMessageW.restype = ctypes.c_int
user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.TranslateMessage.restype = wintypes.BOOL
user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.DispatchMessageW.restype = LRESULT
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.PostMessageW.restype = wintypes.BOOL
user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.DestroyWindow.restype = wintypes.BOOL
user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = LRESULT
user32.PostQuitMessage.argtypes = [ctypes.c_int]
user32.PostQuitMessage.restype = None
kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
kernel32.GetModuleHandleW.restype = wintypes.HMODULE
kernel32.GetCurrentThreadId.argtypes = []
kernel32.GetCurrentThreadId.restype = wintypes.DWORD
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                ctypes.POINTER(wintypes.DWORD)]
kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL
user32.GetSystemMetrics.argtypes = [ctypes.c_int]
user32.GetSystemMetrics.restype = ctypes.c_int
user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
gdi32.CreateSolidBrush.argtypes = [wintypes.COLORREF]
gdi32.CreateSolidBrush.restype = wintypes.HBRUSH
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.DeleteObject.restype = wintypes.BOOL
gdi32.GetStockObject.argtypes = [ctypes.c_int]
gdi32.GetStockObject.restype = wintypes.HGDIOBJ
gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.SelectObject.restype = wintypes.HGDIOBJ
user32.GetDC.argtypes = [wintypes.HWND]
user32.GetDC.restype = wintypes.HDC
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
user32.ReleaseDC.restype = ctypes.c_int
gdi32.GetTextExtentPoint32W.argtypes = [wintypes.HDC, wintypes.LPCWSTR, ctypes.c_int, ctypes.POINTER(SIZE)]
gdi32.GetTextExtentPoint32W.restype = wintypes.BOOL
gdi32.CreateFontW.argtypes = [ctypes.c_int] * 13 + [wintypes.LPCWSTR]
gdi32.CreateFontW.restype = wintypes.HANDLE

WM_APP_REFRESH = 0x8001
WM_APP_CLOSE = 0x8002
WM_PAINT = 0x000F
WM_CLOSE = 0x0010
WM_MOUSEACTIVATE = 0x0021
WM_NCHITTEST = 0x0084
MA_NOACTIVATE = 3
HTTRANSPARENT = -1
WS_POPUP = 0x80000000
WS_EX_TOPMOST = 0x00000008
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_LAYERED = 0x00080000
WS_EX_NOACTIVATE = 0x08000000
GWL_EXSTYLE = -20
LWA_ALPHA = 0x00000002
SW_HIDE = 0
SW_SHOWNOACTIVATE = 4
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040
HWND_TOPMOST = wintypes.HWND(-1)
TRANSPARENT = 1
DEFAULT_GUI_FONT = 17


class GhostTextOverlay:
    """A small topmost overlay updated only by explicit show/clear events."""

    def __init__(self, config=None):
        self._text = ""
        self._candidates: list[str] = []
        self._selected_index = 0
        self._prefix = ""
        self._visible = False
        self._settings = config.snapshot() if config else {
            "fallback_corner": "bottom-left", "display_mode": "full", "show_tab_hint": True,
            "overlay_opacity": 0.88, "font_size": 13, "padding_x": 10, "padding_y": 4,
            "border_enabled": True, "border_width": 1, "border_color": "#555555",
            "bg_color": "#1E1E1E", "text_color": "#E0E0E0",
        }
        self.config = config
        self._state_lock = threading.Lock()
        self._ready = threading.Event()
        self._thread: threading.Thread | None = None
        self._thread_id = 0
        self._hwnd = None
        self._wndproc_ref = None
        self._class_name = f"{APP_NAME.title()}GhostText_{id(self):x}"
        if config is not None:
            config.subscribe(self.update_config)

    def start(self):
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run, name="ghost-text-overlay", daemon=True)
        self._thread.start()
        if not self._ready.wait(5) or not self._hwnd:
            raise RuntimeError("Could not start ghost-text overlay window")

    def _render_text(self) -> str:
        if not self._candidates:
            return ""
        count = min(len(self._candidates), self._settings.get("max_suggestions", 3))
        selected = self._selected_index % count
        indexes = [selected] + [i for i in range(count) if i != selected]
        mode = self._settings.get("display_mode")
        shown = [self._prefix + self._candidates[i] if mode == "full" else self._candidates[i]
                 for i in indexes[:count]]
        primary = shown[0]
        if self._settings.get("show_tab_hint", True):
            primary += "  [Tab]"
        if len(shown) > 1:
            primary += "   ·   " + "   ·   ".join(shown[1:])
        return primary

    def show(self, candidates, prefix: str = "", selected: int = 0):
        if isinstance(candidates, str):
            candidates = [candidates]
        with self._state_lock:
            self._candidates = list(candidates)
            self._prefix = prefix
            self._selected_index = selected % len(self._candidates) if self._candidates else 0
            text = self._render_text()
            if text == self._text and bool(text) == self._visible:
                return
            self._text = text
            self._visible = bool(text)
        self._post_refresh()

    def hide(self):
        with self._state_lock:
            if not self._text and not self._visible:
                return
            self._text = ""
            self._candidates = []
            self._prefix = ""
            self._selected_index = 0
            self._visible = False
        self._post_refresh()

    def update_config(self, values: dict):
        with self._state_lock:
            old_text = self._text
            self._settings = dict(values)
            self._text = self._render_text() if self._visible else ""
            should_refresh = self._visible and (self._text != old_text or bool(values))
        if should_refresh:
            self._post_refresh()

    def close(self):
        hwnd = self._hwnd
        if hwnd:
            user32.PostMessageW(hwnd, WM_APP_CLOSE, 0, 0)
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=2)

    def _post_refresh(self):
        hwnd = self._hwnd
        if hwnd:
            user32.PostMessageW(hwnd, WM_APP_REFRESH, 0, 0)

    @staticmethod
    def _color(value: str) -> int:
        value = value.lstrip("#")
        red, green, blue = int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)
        return red | (green << 8) | (blue << 16)

    def _font(self, font_size: int):
        return gdi32.CreateFontW(-font_size, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 5, 0, "Segoe UI")

    def _measure_text(self, text: str, font_size: int) -> tuple[int, int]:
        hdc = user32.GetDC(self._hwnd)
        if not hdc:
            return max(1, len(text) * font_size), font_size + 4
        font = self._font(font_size)
        old_font = gdi32.SelectObject(hdc, font) if font else None
        size = SIZE()
        wide_length = len(text.encode("utf-16-le")) // 2
        success = gdi32.GetTextExtentPoint32W(hdc, text, wide_length, ctypes.byref(size))
        if old_font:
            gdi32.SelectObject(hdc, old_font)
        if font:
            gdi32.DeleteObject(font)
        user32.ReleaseDC(self._hwnd, hdc)
        return (size.cx, size.cy) if success else (max(1, len(text) * font_size), font_size + 4)

    @staticmethod
    def _process_name(hwnd) -> str:
        if not hwnd:
            return "<unknown>"
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        process = kernel32.OpenProcess(0x1000, False, pid.value)
        if not process:
            return "<unknown>"
        try:
            path = ctypes.create_unicode_buffer(32768)
            length = wintypes.DWORD(len(path))
            if kernel32.QueryFullProcessImageNameW(process, 0, path, ctypes.byref(length)):
                return os.path.basename(path.value)
        finally:
            kernel32.CloseHandle(process)
        return "<unknown>"

    @staticmethod
    def _inside_virtual_screen(x: int, y: int) -> bool:
        left, top = user32.GetSystemMetrics(76), user32.GetSystemMetrics(77)
        width, height = user32.GetSystemMetrics(78), user32.GetSystemMetrics(79)
        return left <= x < left + width and top <= y < top + height

    def _position(self, width: int, height: int, corner: str) -> tuple[int, int, str, str]:
        foreground = user32.GetForegroundWindow()
        process_name = self._process_name(foreground)
        rect = RECT()
        has_rect = bool(foreground and user32.GetWindowRect(foreground, ctypes.byref(rect)))
        tid = user32.GetWindowThreadProcessId(foreground, None) if foreground else 0
        info = GUITHREADINFO()
        info.cbSize = ctypes.sizeof(info)
        if tid and user32.GetGUIThreadInfo(tid, ctypes.byref(info)) and info.hwndCaret:
            caret = info.rcCaret
            caret_width = caret.right - caret.left
            caret_height = caret.bottom - caret.top
            raw_caret_valid = 0 <= caret_width <= 80 and 6 <= caret_height <= 100
            point = POINT(info.rcCaret.left, info.rcCaret.bottom)
            converted = bool(raw_caret_valid and user32.ClientToScreen(info.hwndCaret, ctypes.byref(point)))
            inside_window = (has_rect and rect.left < point.x < rect.right
                             and rect.top < point.y < rect.bottom)
            if converted and inside_window and self._inside_virtual_screen(point.x, point.y):
                return point.x + 5, point.y - 2, "caret", process_name
        if corner == "mouse":
            point = POINT()
            if user32.GetCursorPos(ctypes.byref(point)):
                return point.x + 12, point.y + 16, "fallback:mouse", process_name
        if has_rect:
            right = corner.endswith("right")
            bottom = corner.startswith("bottom")
            x = rect.right - width - 14 if right else rect.left + 14
            y = rect.bottom - height - 14 if bottom else rect.top + 14
            return x, y, f"fallback:{corner}", process_name
        return 14, 14, "fallback:default", process_name

    @staticmethod
    def _ensure_window_styles(hwnd):
        required = WS_EX_TOPMOST | WS_EX_NOACTIVATE | WS_EX_TRANSPARENT | WS_EX_LAYERED
        current = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
        if current & required != required:
            user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, current | required)

    def _paint(self, hwnd):
        paint = PAINTSTRUCT()
        hdc = user32.BeginPaint(hwnd, ctypes.byref(paint))
        try:
            client = RECT()
            user32.GetClientRect(hwnd, ctypes.byref(client))
            with self._state_lock:
                text = self._text
                settings = dict(self._settings)
            border_width = settings["border_width"] if settings["border_enabled"] else 0
            background = gdi32.CreateSolidBrush(self._color(settings["bg_color"]))
            user32.FillRect(hdc, ctypes.byref(client), background)
            if border_width:
                border = gdi32.CreateSolidBrush(self._color(settings["border_color"]))
                frame = RECT(client.left, client.top, client.right, client.bottom)
                for _ in range(border_width):
                    user32.FrameRect(hdc, ctypes.byref(frame), border)
                    frame.left += 1
                    frame.top += 1
                    frame.right -= 1
                    frame.bottom -= 1
                gdi32.DeleteObject(border)
            gdi32.DeleteObject(background)
            font = self._font(settings["font_size"])
            old_font = gdi32.SelectObject(hdc, font) if font else None
            gdi32.SetBkMode(hdc, TRANSPARENT)
            gdi32.SetTextColor(hdc, self._color(settings["text_color"]))
            x = settings["padding_x"] + border_width
            y = settings["padding_y"] + border_width
            wide_length = len(text.encode("utf-16-le")) // 2
            gdi32.TextOutW(hdc, x, y, text, wide_length)
            if old_font:
                gdi32.SelectObject(hdc, old_font)
            if font:
                gdi32.DeleteObject(font)
        finally:
            user32.EndPaint(hwnd, ctypes.byref(paint))

    def _window_proc(self, hwnd, message, wparam, lparam):
        if message == WM_MOUSEACTIVATE:
            return MA_NOACTIVATE
        if message == WM_NCHITTEST:
            return HTTRANSPARENT
        if message == WM_PAINT:
            self._paint(hwnd)
            return 0
        if message == WM_APP_REFRESH:
            with self._state_lock:
                text, visible = self._text, self._visible
            if not visible:
                user32.ShowWindow(hwnd, SW_HIDE)
                return 0
            with self._state_lock:
                settings = dict(self._settings)
            text_width, text_height = self._measure_text(text, settings["font_size"])
            border_width = settings["border_width"] if settings["border_enabled"] else 0
            width = max(1, text_width + settings["padding_x"] * 2 + border_width * 2)
            height = max(1, text_height + settings["padding_y"] * 2 + border_width * 2)
            x, y, anchor, process_name = self._position(width, height, settings["fallback_corner"])
            alpha = round(settings["overlay_opacity"] * 255)
            user32.SetLayeredWindowAttributes(hwnd, 0, alpha, LWA_ALPHA)
            self._ensure_window_styles(hwnd)
            user32.ShowWindow(hwnd, SW_SHOWNOACTIVATE)
            user32.SetWindowPos(hwnd, HWND_TOPMOST, x, y, width, height,
                                SWP_NOACTIVATE | SWP_SHOWWINDOW)
            if os.environ.get("AUTOCOMPLETE_DEBUG") == "1":
                log.info("Overlay placement process=%s anchor=%s rect=(%d,%d,%d,%d)",
                         process_name, anchor, x, y, width, height)
            user32.InvalidateRect(hwnd, None, True)
            return 0
        if message in (WM_APP_CLOSE, WM_CLOSE):
            user32.DestroyWindow(hwnd)
            self._hwnd = None
            user32.PostQuitMessage(0)
            return 0
        return user32.DefWindowProcW(hwnd, message, wparam, lparam)

    def _run(self):
        self._thread_id = kernel32.GetCurrentThreadId()
        @WNDPROC
        def wndproc(hwnd, message, wparam, lparam):
            return self._window_proc(hwnd, message, wparam, lparam)
        self._wndproc_ref = wndproc
        instance = kernel32.GetModuleHandleW(None)
        wndclass = WNDCLASSW(0, wndproc, 0, 0, instance, None, None, None, None, self._class_name)
        if not user32.RegisterClassW(ctypes.byref(wndclass)):
            error = ctypes.get_last_error()
            if error != 1410:  # ERROR_CLASS_ALREADY_EXISTS
                log.error("RegisterClassW for overlay failed: %d", error)
                self._ready.set()
                return
        ex_style = WS_EX_TOPMOST | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_LAYERED | WS_EX_NOACTIVATE
        self._hwnd = user32.CreateWindowExW(ex_style, self._class_name, "Autocomplete suggestion",
            WS_POPUP, 0, 0, 90, 30, None, None, instance, None)
        if not self._hwnd:
            log.error("CreateWindowExW for overlay failed: %d", ctypes.get_last_error())
            self._ready.set()
            return
        user32.SetLayeredWindowAttributes(self._hwnd, 0, 224, LWA_ALPHA)
        self._ready.set()
        message = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(message))
            user32.DispatchMessageW(ctypes.byref(message))

