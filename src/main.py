"""System-wide CPU autocomplete application entry point."""
from __future__ import annotations

import logging
import os
import threading
import ctypes
from ctypes import wintypes

if __package__:
    from .config import AppConfig
    from .constants import APP_NAME, user_data_dir
    from .keyboard_hook import KeyboardHook
    from .overlay import GhostTextOverlay
    from .predictor import PrefixPredictor
    from .settings_gui import SettingsWindow
    from .tray import TrayIcon
    from .updater import check_for_update
    from .worker import DebouncedWorker
else:
    from config import AppConfig
    from constants import APP_NAME, user_data_dir
    from keyboard_hook import KeyboardHook
    from overlay import GhostTextOverlay
    from predictor import PrefixPredictor
    from settings_gui import SettingsWindow
    from tray import TrayIcon
    from updater import check_for_update
    from worker import DebouncedWorker

DEBUG_LOGGING = os.environ.get("AUTOCOMPLETE_DEBUG", "0").casefold() in {"1", "true", "yes"}
LOG_PATH = user_data_dir() / "snapcomplete.log"
try:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO if DEBUG_LOGGING else logging.WARNING,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        filename=str(LOG_PATH), encoding="utf-8")
except OSError:
    logging.basicConfig(level=logging.INFO if DEBUG_LOGGING else logging.WARNING,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger(__name__)


def _run_application():
    config = AppConfig()
    learner = PrefixPredictor(config=config)
    predictor = learner

    overlay = GhostTextOverlay(config=config)
    try:
        overlay.start()
    except RuntimeError as exc:
        log.warning("Ghost-text overlay unavailable: %s", exc)
    worker = DebouncedWorker(predictor, debounce=0.250, min_word_chars=2,
                             on_suggestion=overlay.show, on_clear=overlay.hide, config=config)
    worker.start()
    settings_window = SettingsWindow(config, predictor=learner)
    tray = None
    def set_paused(paused):
        hook.set_paused(paused)
    settings_window.get_paused = lambda: hook.paused
    settings_window.set_paused = set_paused
    hook = KeyboardHook(worker.submit, worker.accept, on_keypress=worker.cancel_pending,
                        on_word_commit=learner.learn_word, on_word_accept=learner.accept_word,
                        on_word_unlearn=learner.unlearn_word,
                        on_settings=settings_window.open, on_cycle_candidates=worker.cycle,
                        config=config)
    shutdown_lock = threading.Lock()
    shutdown_done = False

    def shutdown():
        nonlocal shutdown_done
        with shutdown_lock:
            if shutdown_done:
                return
            shutdown_done = True
        learner.flush()
        worker.close()
        overlay.close()
        if tray is not None:
            tray.close()

    def reload_dictionaries():
        config.reload()
        learner.reload()
        worker.refresh()

    settings_window.on_reload = reload_dictionaries
    tray = TrayIcon(settings_window.open, hook.toggle_pause, reload_dictionaries,
                    hook.request_quit, lambda: hook.paused, check_updates=check_for_update,
                    get_language=lambda: config.get("language", "en"))
    hook.on_pause_changed = lambda paused: tray.set_paused(paused) if tray is not None else None
    try:
        tray.start()
    except RuntimeError as exc:
        log.warning("Tray icon unavailable: %s", exc)
        tray = None

    if config.get("check_updates_on_startup", True) and tray is not None:
        def startup_update_check():
            release = check_for_update()
            if release is not None and release.get("update_available"):
                tray.show_update_available(release)

        update_timer = threading.Timer(3.0, startup_update_check)
        update_timer.daemon = True
        update_timer.start()

    hook.on_exit = shutdown
    hook.run()


def _acquire_instance_mutex():
    if os.name != "nt":
        return None
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    ctypes.set_last_error(0)
    handle = kernel32.CreateMutexW(None, False, f"Local\\{APP_NAME}.Singleton.v1")
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        kernel32.CloseHandle(handle)
        return None
    return kernel32, handle


def main():
    instance = _acquire_instance_mutex()
    if instance is None:
        log.info("Another %s instance is already running", APP_NAME)
        return
    kernel32, handle = instance
    try:
        _run_application()
    finally:
        kernel32.CloseHandle(handle)


if __name__ == "__main__":
    main()
