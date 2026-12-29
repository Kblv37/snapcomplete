"""Thread-safe shared pause state for the hook, settings window, and tray."""
from __future__ import annotations

import threading


class PauseState:
    def __init__(self, paused: bool = False):
        self._paused = bool(paused)
        self._lock = threading.RLock()
        self._listeners = []

    @property
    def paused(self) -> bool:
        with self._lock:
            return self._paused

    def subscribe(self, listener):
        with self._lock:
            self._listeners.append(listener)
        return lambda: self._unsubscribe(listener)

    def _unsubscribe(self, listener):
        with self._lock:
            if listener in self._listeners:
                self._listeners.remove(listener)

    def set(self, paused: bool) -> bool:
        paused = bool(paused)
        with self._lock:
            if paused == self._paused:
                return False
            self._paused = paused
            listeners = tuple(self._listeners)
        for listener in listeners:
            listener(paused)
        return True

    def toggle(self) -> bool:
        self.set(not self.paused)
        return self.paused
