"""Debounced prediction worker; key handling never waits for inference."""
from __future__ import annotations

import asyncio
import logging
import threading
from concurrent.futures import ThreadPoolExecutor

log = logging.getLogger(__name__)


class DebouncedWorker:
    def __init__(self, predictor, debounce: float = 0.250, min_word_chars: int = 2,
                 on_suggestion=None, on_clear=None, config=None):
        self.predictor = predictor
        self.debounce = debounce
        self.min_word_chars = min_word_chars
        self.loop = asyncio.new_event_loop()
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="autocomplete-inference")
        self.pending: asyncio.Task | None = None
        self.latest = ""
        self.latest_context: tuple[str, ...] = ()
        self.completion = ""
        self.candidates: list[str] = []
        self.selected_index = 0
        self.on_suggestion = on_suggestion
        self.on_clear = on_clear
        self.config = config
        self.use_ngrams = True
        self.append_space_on_accept = False
        self.max_suggestions = 3
        self._lock = threading.Lock()
        if config is not None:
            config.subscribe(self._apply_config)

    def _apply_config(self, values: dict):
        with self._lock:
            self.debounce = values.get("debounce_ms", 250) / 1000.0
            self.use_ngrams = values.get("use_ngrams", True)
            self.append_space_on_accept = values.get("append_space_on_accept", False)
            self.max_suggestions = values.get("max_suggestions", 3)
            word, context = self.latest, self.latest_context
            self.completion = ""
            self.candidates = []
            self.selected_index = 0
        if self.on_clear:
            self.on_clear()
        if self.loop.is_running():
            self.loop.call_soon_threadsafe(self._schedule, word, context)

    def start(self):
        threading.Thread(target=self.loop.run_forever, name="autocomplete-worker", daemon=True).start()

    def submit(self, word: str, context=None):
        # Clear the previous result synchronously so Tab cannot accept stale text.
        context_snapshot = tuple(context or ())[-2:] if self.use_ngrams else ()
        with self._lock:
            self.latest = word
            self.latest_context = context_snapshot
            self.completion = ""
            self.candidates = []
            self.selected_index = 0
        if self.on_clear:
            self.on_clear()
        self.loop.call_soon_threadsafe(self._schedule, word, context_snapshot)

    def cancel_pending(self):
        with self._lock:
            self.completion = ""
            self.candidates = []
            self.selected_index = 0
        if self.on_clear:
            self.on_clear()
        self.loop.call_soon_threadsafe(self._cancel_pending)

    def refresh(self):
        """Re-run the current prefix after dictionaries or settings change."""
        with self._lock:
            word, context = self.latest, self.latest_context
        if self.loop.is_running():
            self.loop.call_soon_threadsafe(self._schedule, word, context)

    def close(self):
        if self.loop.is_running():
            self.loop.call_soon_threadsafe(self.loop.stop)
        self.executor.shutdown(wait=False, cancel_futures=True)

    def _cancel_pending(self):
        if self.pending and not self.pending.done():
            self.pending.cancel()
        self.pending = None

    def _schedule(self, word: str, context: tuple[str, ...]):
        if self.pending and not self.pending.done():
            self.pending.cancel()
        if len(word) < self.min_word_chars:
            log.info("Prediction skipped: prefix=%r has fewer than %d characters", word, self.min_word_chars)
            self.pending = None
            return
        self.pending = self.loop.create_task(self._predict_after_delay(word, context))

    async def _predict_after_delay(self, word: str, context: tuple[str, ...]):
        try:
            await asyncio.sleep(self.debounce)
            with self._lock:
                if word != self.latest or context != self.latest_context:
                    return
            log.info("Prediction request started: prefix=%r", word)
            result = await self.loop.run_in_executor(self.executor, self.predictor.predict, word, context)
            raw_candidates = [result] if isinstance(result, str) else list(result or [])
            candidates = []
            seen = set()
            for candidate in raw_candidates:
                if not isinstance(candidate, str) or not candidate or candidate in seen:
                    continue
                seen.add(candidate)
                candidates.append(candidate)
                if len(candidates) >= self.max_suggestions:
                    break
            with self._lock:
                if word == self.latest and context == self.latest_context:
                    self.candidates = candidates
                    self.selected_index = 0
                    self.completion = candidates[0] if candidates else ""
                    log.info("Prediction suggestion: prefix=%r candidates=%r", word, candidates)
                    current_result = self.completion
                    if current_result and self.on_suggestion:
                        self.on_suggestion(list(candidates), word, 0)
                    elif not current_result and self.on_clear:
                        self.on_clear()
                else:
                    current_result = None
        except asyncio.CancelledError:
            return
        except Exception:
            log.exception("Autocomplete prediction failed")

    def accept(self, *, append_space: bool | None = None) -> str:
        with self._lock:
            if len(self.latest) < self.min_word_chars or not self.completion:
                self.completion = ""
                return ""
            value = self.completion
            self.completion = ""
            self.candidates = []
            self.selected_index = 0
            log.info("Tab accepted current suggestion: prefix=%r suffix=%r", self.latest, value)
            add_space = self.append_space_on_accept if append_space is None else append_space
        if self.on_clear:
            self.on_clear()
        return value + " " if add_space else value

    def cycle(self, direction: int = 1) -> bool:
        with self._lock:
            if len(self.candidates) < 2:
                return False
            self.selected_index = (self.selected_index + direction) % len(self.candidates)
            self.completion = self.candidates[self.selected_index]
            candidates = list(self.candidates)
            prefix = self.latest
            selected = self.selected_index
        if self.on_suggestion:
            self.on_suggestion(candidates, prefix, selected)
        return True
