"""Low-level Windows keyboard hook. Hook callback does no model work."""
from __future__ import annotations

import ctypes
import logging
import os
import threading
from collections import deque
from ctypes import wintypes

log = logging.getLogger(__name__)
if __package__:
    from .pause_state import PauseState
else:
    from pause_state import PauseState
if os.name != "nt":
    raise OSError("keyboard_hook requires Windows")

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
WH_KEYBOARD_LL, WM_KEYDOWN, WM_SYSKEYDOWN, WM_QUIT = 13, 0x0100, 0x0104, 0x0012
VK_BACK, VK_TAB, VK_SPACE, VK_ESCAPE = 0x08, 0x09, 0x20, 0x1B
VK_CONTROL, VK_MENU, VK_SHIFT = 0x11, 0x12, 0x10
VK_Q = 0x51
VK_S, VK_LEFT, VK_UP, VK_DOWN, VK_RIGHT, VK_L = 0x53, 0x25, 0x26, 0x28, 0x27, 0x4C
ULONG_PTR = ctypes.c_size_t

class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]

class INPUT_UNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]
class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("union", INPUT_UNION)]

INPUT_MOUSE, INPUT_KEYBOARD, INPUT_HARDWARE = 0, 1, 2
KEYEVENTF_KEYUP, KEYEVENTF_UNICODE = 0x0002, 0x0004
EXPECTED_INPUT_SIZE = 40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28
if ctypes.sizeof(INPUT) != EXPECTED_INPUT_SIZE:
    raise RuntimeError(f"Unexpected Win32 INPUT size: {ctypes.sizeof(INPUT)} (expected {EXPECTED_INPUT_SIZE})")

HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
WINEVENTPROC = ctypes.WINFUNCTYPE(None, wintypes.HANDLE, wintypes.DWORD, wintypes.HWND,
                                 wintypes.LONG, wintypes.LONG, wintypes.DWORD, wintypes.DWORD)
user32.GetForegroundWindow.argtypes = []
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.GetKeyboardLayout.argtypes = [wintypes.DWORD]
user32.GetKeyboardLayout.restype = wintypes.HKL
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL
kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
kernel32.GetModuleHandleW.restype = wintypes.HMODULE
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]
user32.SetWindowsHookExW.restype = wintypes.HHOOK
user32.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
user32.CallNextHookEx.restype = ctypes.c_ssize_t
user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SendInput.restype = wintypes.UINT
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.GetKeyboardState.argtypes = [ctypes.POINTER(ctypes.c_ubyte)]
user32.GetKeyboardState.restype = wintypes.BOOL
user32.MapVirtualKeyW.argtypes = [wintypes.UINT, wintypes.UINT]
user32.MapVirtualKeyW.restype = wintypes.UINT
user32.ToUnicodeEx.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_ubyte),
                               ctypes.POINTER(ctypes.c_wchar), ctypes.c_int, wintypes.UINT, wintypes.HKL]
user32.ToUnicodeEx.restype = ctypes.c_int
user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.GetMessageW.restype = ctypes.c_int
user32.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT]
user32.PeekMessageW.restype = wintypes.BOOL
user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.TranslateMessage.restype = wintypes.BOOL
user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.DispatchMessageW.restype = ctypes.c_ssize_t
user32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
user32.UnhookWindowsHookEx.restype = wintypes.BOOL
user32.PostQuitMessage.argtypes = [ctypes.c_int]
user32.PostQuitMessage.restype = None
user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.PostThreadMessageW.restype = wintypes.BOOL
kernel32.GetCurrentThreadId.argtypes = []
kernel32.GetCurrentThreadId.restype = wintypes.DWORD
user32.SetWinEventHook.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.HMODULE,
                                   WINEVENTPROC, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD]
user32.SetWinEventHook.restype = wintypes.HANDLE
user32.UnhookWinEvent.argtypes = [wintypes.HANDLE]
user32.UnhookWinEvent.restype = wintypes.BOOL
EVENT_SYSTEM_FOREGROUND = 0x0003
WINEVENT_OUTOFCONTEXT = 0x0000

class KeyboardHook:
    def __init__(self, on_context, on_accept, *, on_keypress=None, on_word_commit=None,
                 on_word_accept=None, on_word_unlearn=None, on_exit=None,
                 on_settings=None, on_cycle_candidates=None, config=None,
                 on_pause_changed=None,
                 blacklist=("wt.exe", "windowsterminal.exe", "cmd.exe", "powershell.exe", "pwsh.exe", "code.exe", "wezterm.exe", "keepass.exe", "1password.exe", "bitwarden.exe")):
        self.on_context, self.on_accept = on_context, on_accept
        self.on_keypress = on_keypress
        self.on_word_commit = on_word_commit
        self.on_word_accept = on_word_accept
        self.on_word_unlearn = on_word_unlearn
        self.on_exit = on_exit
        self.on_settings = on_settings
        self.on_cycle_candidates = on_cycle_candidates
        self.config = config
        self.on_pause_changed = on_pause_changed
        self.blacklist = {p.casefold() for p in blacklist}
        self.buffer = ""
        self.context_words = deque(maxlen=2)
        self.pause_state = PauseState()
        self.last_committed_word: str | None = None
        self.last_committed_process: str | None = None
        self.last_committed_context: tuple[str, ...] = ()
        self.last_committed_separator = " "
        self._commit_rollback_armed = False
        self._active_window_id: int | None = None
        self._active_process_name: str | None = None
        self._hook = None
        self._foreground_event_hook = None
        self._callback_ref = None
        self._win_event_callback_ref = None
        self._thread_id = kernel32.GetCurrentThreadId()
        user32.PeekMessageW(ctypes.byref(wintypes.MSG()), None, 0, 0, 0)  # create this thread's message queue
        self._exit_called = False
        self._lock = threading.Lock()
        if config is not None:
            config.subscribe(self._apply_config)

    def _apply_config(self, values: dict):
        self.blacklist = {item.casefold() for item in values.get("blacklist", [])}

    def toggle_pause(self):
        self.set_paused(not self.pause_state.paused)

    @property
    def paused(self):
        return self.pause_state.paused

    def set_paused(self, paused: bool):
        paused = bool(paused)
        if not self.pause_state.set(paused):
            return
        if self.paused:
            self.buffer = ""
            self.context_words.clear()
            if self.on_keypress:
                self.on_keypress()
            self.on_context("", ())
        if self.on_pause_changed:
            self.on_pause_changed(self.paused)
        log.info("Autocomplete %s", "paused" if self.paused else "resumed")

    def request_quit(self):
        if self._thread_id:
            user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)

    @staticmethod
    def _convert_layout(word: str) -> str:
        en = "`qwertyuiop[]asdfghjkl;'\\zxcvbnm,."
        ru = "ёйцукенгшщзхъфывапролджэ\\ячсмитьбю"
        forward = dict(zip(en, ru))
        reverse = dict(zip(ru, en))
        has_latin = any("LATIN" in __import__("unicodedata").name(ch, "") for ch in word if ch.isalpha())
        table = forward if has_latin else reverse
        converted = []
        for char in word:
            lower = char.lower()
            target = table.get(lower, char)
            converted.append(target.upper() if char.isupper() else target)
        result = "".join(converted)
        return result if result != word else ""

    def _foreground_process(self) -> tuple[str, bool, int | None]:
        hwnd = user32.GetForegroundWindow()
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        hproc = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not hproc:
            return "<unknown>", False, hwnd
        try:
            buf = ctypes.create_unicode_buffer(32768)
            size = wintypes.DWORD(len(buf))
            if kernel32.QueryFullProcessImageNameW(hproc, 0, buf, ctypes.byref(size)):
                process_name = os.path.basename(buf.value)
                return process_name, process_name.casefold() in self.blacklist, hwnd
        finally:
            kernel32.CloseHandle(hproc)
        return "<unknown>", False, hwnd

    def _send_text(self, text: str, backspaces: int = 0) -> None:
        # SendInput takes UTF-16 code units, not Unicode scalar values.
        encoded = text.encode("utf-16-le", errors="surrogatepass")
        inputs = []
        for _ in range(backspaces):
            inputs.append(INPUT(INPUT_KEYBOARD, INPUT_UNION(ki=KEYBDINPUT(VK_BACK, 0, 0, 0, 0))))
            inputs.append(INPUT(INPUT_KEYBOARD, INPUT_UNION(
                ki=KEYBDINPUT(VK_BACK, 0, KEYEVENTF_KEYUP, 0, 0))))
        for offset in range(0, len(encoded), 2):
            unit = int.from_bytes(encoded[offset:offset + 2], "little")
            inputs.append(INPUT(INPUT_KEYBOARD, INPUT_UNION(
                ki=KEYBDINPUT(0, unit, KEYEVENTF_UNICODE, 0, 0))))
            inputs.append(INPUT(INPUT_KEYBOARD, INPUT_UNION(
                ki=KEYBDINPUT(0, unit, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0, 0)))
            )
        if not inputs:
            return
        arr = (INPUT * len(inputs))(*inputs)
        expected_events = len(inputs)
        sent_events = user32.SendInput(expected_events, arr, ctypes.sizeof(INPUT))
        last_error = ctypes.get_last_error()
        if sent_events < expected_events:
            log.info("Unicode injection suffix=%r SendInput=%d/%d last_error=%d",
                     text, sent_events, expected_events, last_error)
        else:
            log.info("Unicode injection suffix=%r SendInput=%d/%d",
                     text, sent_events, expected_events)

    def _commit_word(self, process_name: str, foreground_window: int | None, separator: str = " "):
        if not self.buffer:
            return
        context = tuple(self.context_words)
        self.last_committed_word = self.buffer
        self.last_committed_process = process_name.casefold()
        self.last_committed_context = context
        self.last_committed_separator = separator
        self._commit_rollback_armed = True
        if self.on_word_commit:
            self.on_word_commit(self.buffer, context)
        self.context_words.append(self.buffer)

    def _handle(self, vk: int, process_name: str, blocked: bool,
                foreground_window: int | None = None) -> bool:
        ctrl = bool(user32.GetAsyncKeyState(VK_CONTROL) & 0x8000)
        alt = bool(user32.GetAsyncKeyState(VK_MENU) & 0x8000)
        if ctrl and alt and vk == VK_Q:
            user32.PostQuitMessage(0)
            return True
        if ctrl and alt and vk == VK_SPACE:
            self.toggle_pause()
            return True
        if self.paused:
            return False
        process_key = process_name.casefold()
        window_changed = (self._active_window_id is not None
                          and (foreground_window != self._active_window_id
                               or (self._active_process_name is not None
                                   and process_key != self._active_process_name)))
        if window_changed:
            self.context_words.clear()
            self.buffer = ""
            self._commit_rollback_armed = False
            self.last_committed_word = None
            self.last_committed_process = None
            self.last_committed_context = ()
            if self.on_keypress:
                self.on_keypress()
            self.on_context("", ())
        self._active_window_id = foreground_window
        self._active_process_name = process_key
        if self._commit_rollback_armed:
            same_allowed_process = (not blocked and self.last_committed_process == process_name.casefold())
            if vk == VK_BACK and same_allowed_process and self.last_committed_word and self.on_word_unlearn:
                self.on_word_unlearn(self.last_committed_word, self.last_committed_context)
                log.info("Rolled back just-committed word after Backspace: %r", self.last_committed_word)
                if self.context_words and self.context_words[-1].casefold() == self.last_committed_word.casefold():
                    self.context_words.pop()
            self.last_committed_word = None
            self.last_committed_process = None
            self.last_committed_context = ()
            self._commit_rollback_armed = False
        shift = bool(user32.GetAsyncKeyState(VK_SHIFT) & 0x8000)
        cycle_shortcut = vk == VK_TAB and ctrl and not alt
        plain_tab = vk == VK_TAB and not ctrl and not alt and not shift
        if self.on_keypress and not cycle_shortcut and not plain_tab:
            self.on_keypress()
        if vk == VK_TAB:
            log.info("Tab pressed: process=%s blocked=%s buffer=%r paused=%s",
                     process_name, blocked, self.buffer, self.paused)
        if ctrl and alt and vk == VK_S:
            if self.on_settings:
                self.on_settings()
            return True
        if ctrl and alt and vk == VK_L and not blocked:
            source = self.buffer or self.last_committed_word or ""
            converted = self._convert_layout(source)
            if converted:
                is_committed = not self.buffer and bool(self.last_committed_word)
                context = self.last_committed_context if is_committed else tuple(self.context_words)
                if is_committed and self.on_word_unlearn:
                    self.on_word_unlearn(source, context)
                    if self.context_words and self.context_words[-1].casefold() == source.casefold():
                        self.context_words.pop()
                self.buffer = converted
                if is_committed:
                    self.last_committed_word = None
                    self.last_committed_process = None
                    self.last_committed_context = ()
                    self._commit_rollback_armed = False
                if self.on_keypress:
                    self.on_keypress()
                self.on_context(converted, tuple(self.context_words))
                erase = len(source) + (1 if is_committed else 0)
                restore = converted + (self.last_committed_separator if is_committed else "")
                threading.Thread(target=self._send_text, args=(restore, erase),
                                 name="autocomplete-layout-fix", daemon=True).start()
                log.info("Layout converted %r -> %r", source, converted)
            return True
        if blocked:
            if vk != VK_TAB:
                log.info("Key suppressed: vk=0x%02X process=%s blocked=True buffer=<hidden>", vk, process_name)
            self.buffer = ""
            self.context_words.clear()
            self.on_context("", ())
            return False
        if vk in (VK_LEFT, VK_UP, VK_DOWN, VK_RIGHT) and not ctrl and not alt and not shift:
            # Cursor movement invalidates the suggestion's insertion point. Clear state,
            # then let the original key continue to the foreground application.
            self.buffer = ""
            self.on_context("", tuple(self.context_words))
            return False
        if cycle_shortcut:
            if not self.paused and self.on_cycle_candidates:
                direction = -1 if shift else 1
                if self.on_cycle_candidates(direction):
                    if os.environ.get("AUTOCOMPLETE_DEBUG", "0").casefold() in {"1", "true", "yes"}:
                        log.info("Tab debug: suggestion_active=True snippet_active=False accepted=None swallowed=True cycle=%+d",
                                 direction)
                    return True
            # Preserve native Ctrl+Tab behavior and leave debounce/state untouched.
            if os.environ.get("AUTOCOMPLETE_DEBUG", "0").casefold() in {"1", "true", "yes"}:
                log.info("Tab debug: suggestion_active=False snippet_active=False accepted=None swallowed=False cycle=none")
            return False
        snippets = self.config.get("snippets", {}) if self.config else {}
        expansion = snippets.get(self.buffer) if self.buffer else None
        snippet_key = plain_tab if vk == VK_TAB else (vk == VK_SPACE and not ctrl and not alt and not shift)
        if expansion is not None and snippet_key and not self.paused:
            trigger = self.buffer
            self.buffer = ""
            if self.on_keypress:
                self.on_keypress()
            self.on_context("", tuple(self.context_words))
            if vk == VK_SPACE and not expansion.endswith((" ", "\t", "\n")):
                expansion += " "
            threading.Thread(target=self._send_text, args=(expansion, len(trigger)),
                             name="autocomplete-snippet", daemon=True).start()
            if vk == VK_TAB and os.environ.get("AUTOCOMPLETE_DEBUG", "0").casefold() in {"1", "true", "yes"}:
                log.info("Tab debug: suggestion_active=False snippet_active=True accepted=%r swallowed=True", expansion)
            return True
        if plain_tab and not self.paused:
            append_space = bool(self.config.get("append_space_on_accept", False)) if self.config else False
            suggestion = self.on_accept(append_space=append_space) if self.config else self.on_accept()
            if suggestion:
                suffix = suggestion[:-1] if append_space and suggestion.endswith(" ") else suggestion
                log.info("Tab accepting suffix=%r for buffer=%r", suffix, self.buffer)
                accepted_word = self.buffer + suffix
                context = tuple(self.context_words)
                if self.on_word_accept:
                    self.on_word_accept(accepted_word, context)
                elif self.on_word_commit:
                    self.on_word_commit(accepted_word, context)
                self.last_committed_word = accepted_word
                self.last_committed_process = process_name.casefold()
                self.last_committed_context = context
                self._commit_rollback_armed = True
                self.context_words.append(accepted_word)
                self.buffer = ""
                self.on_context("", tuple(self.context_words))
                injected_text = suggestion
                threading.Thread(target=self._send_text, args=(injected_text,),
                                 name="autocomplete-sendinput", daemon=True).start()
                if os.environ.get("AUTOCOMPLETE_DEBUG", "0").casefold() in {"1", "true", "yes"}:
                    log.info("Tab debug: suggestion_active=True snippet_active=False accepted=%r swallowed=True",
                             injected_text)
                return True
            log.info("Tab has no current non-empty suggestion: process=%s buffer=%r",
                     process_name, self.buffer)
            if os.environ.get("AUTOCOMPLETE_DEBUG", "0").casefold() in {"1", "true", "yes"}:
                log.info("Tab debug: suggestion_active=False snippet_active=False accepted=None swallowed=False")
        if vk == VK_BACK:
            self.buffer = self.buffer[:-1]
            log.info("Backspace: process=%s blocked=False buffer=%r", process_name, self.buffer)
        elif vk in (VK_SPACE, 0x0D):
            log.info("Word boundary %s: process=%s blocked=False buffer=%r",
                     "space" if vk == VK_SPACE else "enter", process_name, self.buffer)
            self._commit_word(process_name, foreground_window, "\n" if vk == 0x0D else " ")
            self.buffer = ""
            if vk == 0x0D:
                self.context_words.clear()
        elif vk == VK_ESCAPE:
            self.buffer = ""
        elif not ctrl and not alt and 0x20 <= vk <= 0xFE:
            # Translate key using current keyboard layout, including shifted letters.
            state = (ctypes.c_ubyte * 256)()
            user32.GetKeyboardState(state)
            hwnd = user32.GetForegroundWindow()
            tid = user32.GetWindowThreadProcessId(hwnd, None)
            hkl = user32.GetKeyboardLayout(tid)
            scan = user32.MapVirtualKeyW(vk, 0)
            out = ctypes.create_unicode_buffer(8)
            count = user32.ToUnicodeEx(vk, scan, state, out, 8, 0, hkl)
            if count > 0:
                for char in out.value[:count]:
                    candidate = self.buffer + char
                    snippet_prefix = any(trigger.startswith(candidate) for trigger in snippets)
                    if char.isalnum() or char in "_'\u2019\u02bb\u02bc" or snippet_prefix:
                        self.buffer = (self.buffer + char)[-512:]
                    elif self.buffer:
                        log.info("Word boundary punctuation=%r process=%s blocked=False buffer=%r",
                                 char, process_name, self.buffer)
                        self._commit_word(process_name, foreground_window, char)
                        self.buffer = ""
                    if char in ".!?":
                        self.context_words.clear()
                    log.info("Captured char=%r process=%s blocked=False buffer=%r",
                             char, process_name, self.buffer)
        if not self.paused:
            self.on_context(self.buffer, tuple(self.context_words))
        return False

    def _on_foreground_changed(self, hwnd):
        self.context_words.clear()
        self.buffer = ""
        self.last_committed_word = None
        self.last_committed_process = None
        self.last_committed_context = ()
        self._commit_rollback_armed = False
        self._active_window_id = hwnd
        self._active_process_name = None
        if self.on_keypress:
            self.on_keypress()
        self.on_context("", ())

    def run(self):
        self._thread_id = kernel32.GetCurrentThreadId()
        @HOOKPROC
        def callback(code, message, data):
            if code >= 0 and message in (WM_KEYDOWN, WM_SYSKEYDOWN):
                event = ctypes.cast(data, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                if event.flags & 0x10:  # LLKHF_INJECTED: ignore our own Tab completion text
                    return user32.CallNextHookEx(self._hook, code, message, data)
                try:
                    process_name, blocked, foreground_window = self._foreground_process()
                    if self._handle(event.vkCode, process_name, blocked, foreground_window):
                        return 1
                except Exception:
                    log.exception("Keyboard hook callback failed")
            return user32.CallNextHookEx(self._hook, code, message, data)
        self._callback_ref = callback
        self._hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, callback, None, 0)
        if not self._hook:
            raise ctypes.WinError(ctypes.get_last_error())
        @WINEVENTPROC
        def foreground_callback(hook, event, hwnd, object_id, child_id, event_thread, event_time):
            try:
                self._on_foreground_changed(hwnd)
            except Exception:
                log.exception("Foreground-change callback failed")
        self._win_event_callback_ref = foreground_callback
        self._foreground_event_hook = user32.SetWinEventHook(
            EVENT_SYSTEM_FOREGROUND, EVENT_SYSTEM_FOREGROUND, None, foreground_callback,
            0, 0, WINEVENT_OUTOFCONTEXT)
        if not self._foreground_event_hook:
            log.warning("Could not monitor foreground-window changes: %s", ctypes.get_last_error())
        log.info("Global keyboard hook active; Ctrl+Alt+Space toggles pause")
        msg = wintypes.MSG()
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(msg)); user32.DispatchMessageW(ctypes.byref(msg))
        finally:
            if self.on_exit and not self._exit_called:
                self._exit_called = True
                self.on_exit()
            if self._foreground_event_hook:
                user32.UnhookWinEvent(self._foreground_event_hook)
            user32.UnhookWindowsHookEx(self._hook)
