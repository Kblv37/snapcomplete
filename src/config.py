"""Persistent, validated application settings with change notifications."""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Callable

if __package__:
    from .constants import user_data_dir
else:
    from constants import user_data_dir

DEFAULT_SETTINGS = {
    "append_space_on_accept": False,
    "fallback_corner": "bottom-right",
    "display_mode": "full",
    "show_tab_hint": True,
    "debounce_ms": 250,
    "min_word_commits": 3,
    "use_ngrams": True,
    "max_suggestions": 3,
    "snippets": {},
    "start_with_windows": False,
    "check_updates_on_startup": True,
    "language": "en",
    "overlay_opacity": 0.88,
    "font_size": 13,
    "padding_x": 10,
    "padding_y": 4,
    "border_enabled": True,
    "border_width": 1,
    "border_color": "#555555",
    "bg_color": "#1E1E1E",
    "text_color": "#E0E0E0",
    "blacklist": ["wt.exe", "windowsterminal.exe", "cmd.exe", "powershell.exe",
                  "pwsh.exe", "code.exe", "wezterm.exe", "keepass.exe",
                  "1password.exe", "bitwarden.exe"],
}
FALLBACK_CORNERS = ("bottom-left", "bottom-right", "top-left", "top-right", "mouse")
DISPLAY_MODES = ("full", "suffix")


class AppConfig:
    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else user_data_dir() / "config.json"
        self._lock = threading.RLock()
        self._callbacks: list[Callable[[dict], None]] = []
        self._values = dict(DEFAULT_SETTINGS)
        try:
            loaded = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                self._values.update(self._validate(loaded))
        except (FileNotFoundError, OSError, json.JSONDecodeError):
            pass
        if not self.path.exists():
            self.save()

    @staticmethod
    def _color(value, default: str) -> str:
        if isinstance(value, str) and len(value) == 7 and value[0] == "#":
            try:
                int(value[1:], 16)
                return value.upper()
            except ValueError:
                pass
        return default

    @classmethod
    def _validate(cls, values: dict) -> dict:
        result = {}
        for key in ("append_space_on_accept", "show_tab_hint", "use_ngrams", "border_enabled",
                    "start_with_windows", "check_updates_on_startup"):
            if key in values:
                result[key] = bool(values[key])
        corner = values.get("fallback_corner")
        if corner in FALLBACK_CORNERS:
            result["fallback_corner"] = corner
        display = values.get("display_mode")
        if display in DISPLAY_MODES:
            result["display_mode"] = display
        language = values.get("language")
        if language in ("en", "ru", "uz"):
            result["language"] = language
        integer_ranges = {
            "debounce_ms": (30, 2000), "min_word_commits": (1, 20),
            "max_suggestions": (1, 3),
            "font_size": (9, 28), "padding_x": (0, 60),
            "padding_y": (0, 40), "border_width": (0, 4),
        }
        for key, (minimum, maximum) in integer_ranges.items():
            if key in values:
                try:
                    result[key] = min(maximum, max(minimum, int(values[key])))
                except (TypeError, ValueError):
                    pass
        if "overlay_opacity" in values:
            try:
                result["overlay_opacity"] = min(1.0, max(0.2, float(values["overlay_opacity"])))
            except (TypeError, ValueError):
                pass
        for key in ("border_color", "bg_color", "text_color"):
            if key in values:
                result[key] = cls._color(values[key], DEFAULT_SETTINGS[key])
        if isinstance(values.get("blacklist"), (list, tuple)):
            result["blacklist"] = list(dict.fromkeys(
                os.path.basename(str(item).strip()).casefold()
                for item in values["blacklist"] if str(item).strip()))
        if isinstance(values.get("snippets"), dict):
            result["snippets"] = {
                str(trigger): str(expansion)
                for trigger, expansion in list(values["snippets"].items())[:200]
                if str(trigger) and len(str(trigger)) <= 32 and len(str(expansion)) <= 4000
            }
        return result

    def snapshot(self) -> dict:
        with self._lock:
            return dict(self._values)

    def get(self, key: str, default=None):
        with self._lock:
            return self._values.get(key, default)

    def subscribe(self, callback: Callable[[dict], None]) -> Callable[[], None]:
        with self._lock:
            self._callbacks.append(callback)
        callback(self.snapshot())
        def unsubscribe():
            with self._lock:
                if callback in self._callbacks:
                    self._callbacks.remove(callback)
        return unsubscribe

    def update(self, values: dict) -> bool:
        validated = self._validate(values)
        with self._lock:
            updated = dict(self._values)
            updated.update(validated)
            if updated == self._values:
                return False
            self._values = updated
            snapshot = dict(updated)
            callbacks = tuple(self._callbacks)
            self._save_locked()
        for callback in callbacks:
            callback(snapshot)
        return True

    def save(self) -> None:
        with self._lock:
            self._save_locked()

    def reload(self) -> bool:
        try:
            loaded = json.loads(self.path.read_text(encoding="utf-8"))
        except (FileNotFoundError, OSError, json.JSONDecodeError):
            loaded = {}
        values = dict(DEFAULT_SETTINGS)
        if isinstance(loaded, dict):
            values.update(self._validate(loaded))
        with self._lock:
            if values == self._values:
                return False
            self._values = values
            snapshot = dict(values)
            callbacks = tuple(self._callbacks)
        for callback in callbacks:
            callback(snapshot)
        return True

    def _save_locked(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = self.path.with_suffix(self.path.suffix + ".tmp")
        with temp_path.open("w", encoding="utf-8", newline="\n") as output:
            json.dump(self._values, output, ensure_ascii=False, indent=2)
            output.write("\n")
        os.replace(temp_path, self.path)
