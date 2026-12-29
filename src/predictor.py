"""Lightweight local prefix prediction from frequency lists and learned n-grams."""
from __future__ import annotations

import atexit
import logging
import os
import re
import tempfile
import threading
import time
import unicodedata
from pathlib import Path

if __package__:
    from .constants import asset_path, user_data_dir
else:
    from constants import asset_path, user_data_dir

log = logging.getLogger(__name__)


class PrefixPredictor:
    """Complete typed prefixes from compact lists and a batched personal lexicon."""

    def __init__(self, words_path: str | Path | None = None,
                 data_dir: str | Path | None = None, flush_interval: float = 30.0, config=None):
        self.data_dir = Path(data_dir) if data_dir else user_data_dir()
        self.user_path = self.data_dir / "user_words.txt"
        self.bigram_path = self.data_dir / "user_bigrams.txt"
        self.trigram_path = self.data_dir / "user_trigrams.txt"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        for user_path in (self.user_path, self.bigram_path, self.trigram_path):
            user_path.touch(exist_ok=True)
        if words_path is not None:
            sources = [Path(words_path)]
        else:
            sources = [asset_path("data", name) for name in ("en.txt", "ru.txt", "uz.txt", "words.txt")]
        self._word_sources = sources
        self.entries: dict[str, tuple[str, int]] = {}
        for path in sources:
            self._load_words(path)

        self.user_words: dict[str, tuple[str, int]] = {}
        self._load_user_words()
        self.user_bigrams: dict[str, dict[str, int]] = {}
        self.user_trigrams: dict[tuple[str, str], dict[str, int]] = {}
        self._bigram_entry_count = 0
        self._trigram_entry_count = 0
        self._load_user_ngrams()
        self.flush_interval = flush_interval
        self.min_word_commits = 3
        self.use_ngrams = True
        self.max_suggestions = 3
        self._config_unsubscribe = None
        self._lock = threading.RLock()
        self._pending: dict[str, int] = {}
        self._pending_bigrams: dict[tuple[str, str], int] = {}
        self._pending_trigrams: dict[tuple[str, str, str], int] = {}
        self.pending_words: dict[str, int] = {}
        self._timer: threading.Timer | None = None
        if config is not None:
            self._config_unsubscribe = config.subscribe(self._apply_config)
        atexit.register(self.flush)

    def _apply_config(self, values: dict):
        with self._lock:
            self.min_word_commits = values.get("min_word_commits", 3)
            self.use_ngrams = values.get("use_ngrams", True)
            self.max_suggestions = values.get("max_suggestions", 3)

    def _load_words(self, path: Path) -> None:
        try:
            with path.open("r", encoding="utf-8-sig") as source:
                for line in source:
                    line = line.strip()
                    if not line or line.startswith("#"):
                        continue
                    parts = line.split()
                    word = parts[0]
                    if not word or any(ch.isspace() for ch in word):
                        continue
                    try:
                        frequency = max(1, int(parts[1])) if len(parts) > 1 else 1
                    except ValueError:
                        frequency = 1
                    key = word.casefold()
                    current = self.entries.get(key)
                    if current is None or frequency > current[1]:
                        self.entries[key] = (word, frequency)
        except FileNotFoundError:
            log.debug("Dictionary not present yet: %s", path)

    def _load_user_words(self) -> None:
        try:
            with self.user_path.open("r", encoding="utf-8-sig") as source:
                for line in source:
                    parts = line.split()
                    if not parts:
                        continue
                    word = parts[0]
                    try:
                        count = max(1, int(parts[1])) if len(parts) > 1 else 1
                    except ValueError:
                        count = 1
                    self.user_words[word.casefold()] = (word, count)
        except FileNotFoundError:
            pass

    def _load_user_ngrams(self) -> None:
        try:
            with self.bigram_path.open("r", encoding="utf-8-sig") as source:
                for line in source:
                    parts = line.split()
                    if len(parts) != 3 or self._bigram_entry_count >= 50_000:
                        continue
                    previous, following, count = parts
                    try:
                        value = int(count)
                    except ValueError:
                        continue
                    if value > 0:
                        self.user_bigrams.setdefault(previous.casefold(), {})[following.casefold()] = value
                        self._bigram_entry_count += 1
        except FileNotFoundError:
            pass
        try:
            with self.trigram_path.open("r", encoding="utf-8-sig") as source:
                for line in source:
                    parts = line.split()
                    if len(parts) != 4 or self._trigram_entry_count >= 50_000:
                        continue
                    first, second, following, count = parts
                    try:
                        value = int(count)
                    except ValueError:
                        continue
                    if value > 0:
                        self.user_trigrams.setdefault((first.casefold(), second.casefold()), {})[following.casefold()] = value
                        self._trigram_entry_count += 1
        except FileNotFoundError:
            pass

    def predict(self, prefix: str, context=None) -> str:
        if len(prefix) < 2:
            return ""
        folded = prefix.casefold()
        context_words = self._normalize_context(context) if self.use_ngrams else []
        with self._lock:
            ranked: list[tuple[int, int, int, str]] = []
            if len(context_words) >= 2:
                for word, count in self.user_trigrams.get((context_words[-2], context_words[-1]), {}).items():
                    if word.startswith(folded) and len(word) > len(prefix):
                        ranked.append((0, count, self.entries.get(word, (word, 0))[1], word))
            if context_words:
                for word, count in self.user_bigrams.get(context_words[-1], {}).items():
                    if word.startswith(folded) and len(word) > len(prefix):
                        ranked.append((1, count, self.entries.get(word, (word, 0))[1], word))
            for key, (word, count) in self.user_words.items():
                if key.startswith(folded) and len(word) > len(prefix):
                    ranked.append((2, count, self.entries.get(key, (word, 0))[1], key))
            for key, (word, frequency) in self.entries.items():
                if key.startswith(folded) and len(word) > len(prefix):
                    ranked.append((3, frequency, 0, key))
            ranked.sort(key=lambda item: (item[0], -item[1], -item[2]))
            result = []
            seen = set()
            for _, _, _, key in ranked:
                if key in seen:
                    continue
                seen.add(key)
                result.append(self._display_word(key)[len(prefix):])
                if len(result) >= self.max_suggestions:
                    break
            return result

    def _display_word(self, key: str) -> str:
        if key in self.user_words:
            return self.user_words[key][0]
        if key in self.entries:
            return self.entries[key][0]
        return key

    @classmethod
    def _normalize_context(cls, context) -> list[str]:
        if not context:
            return []
        result = []
        for token in context:
            if isinstance(token, str):
                normalized = token.strip().casefold()
                if cls._valid_context_token(normalized):
                    result.append(normalized)
        return result[-2:]

    @staticmethod
    def _valid_context_token(word: str) -> bool:
        if (not word or len(word) > 128 or any(ch.isspace() for ch in word)
                or not re.fullmatch(r"[^\W_]+(?:['’ʻʼ-][^\W_]+)*", word, flags=re.UNICODE)
                or not any(ch.isalpha() for ch in word)):
            return False
        has_latin = has_cyrillic = False
        for char in word:
            if char.isalpha():
                name = unicodedata.name(char, "")
                has_latin |= "LATIN" in name
                has_cyrillic |= "CYRILLIC" in name
        return not (has_latin and has_cyrillic)

    @staticmethod
    def _valid_learned_word(word: str) -> bool:
        return len(word) >= 2 and PrefixPredictor._valid_context_token(word.casefold())

    def _should_learn_token(self, word: str) -> bool:
        key = word.casefold()
        if not self._valid_context_token(key) or len(key) < 2:
            return False
        if re.search(r"(.)\1{2,}", key, flags=re.IGNORECASE):
            return False
        movement_sets = (set("wasd"), set("цфыв"))
        if len(key) >= 4 and any(set(key) <= letters for letters in movement_sets):
            return False
        # Preserve genuine short words from the shipped dictionaries.
        if key in self.entries:
            return True
        return not any(set(key) <= letters for letters in movement_sets)

    def accept_word(self, word: str, context=None) -> None:
        """Promote an explicitly Tab-accepted word immediately."""
        self.learn_word(word, context, accepted=True)

    def add_custom_word(self, word: str) -> bool:
        word = word.strip()
        if not self._valid_learned_word(word):
            return False
        with self._lock:
            self.pending_words.pop(word.casefold(), None)
            self._increment_user_word(word.casefold(), word, 1)
        self.flush()
        return True

    def delete_user_word(self, word: str) -> bool:
        key = word.strip().casefold()
        with self._lock:
            existed = self.user_words.pop(key, None) is not None
            self.pending_words.pop(key, None)
            if existed:
                self._pending[key] = -1
        if existed:
            self.flush()
        return existed

    def delete_user_bigram(self, previous: str, following: str) -> bool:
        previous, following = previous.casefold(), following.casefold()
        with self._lock:
            counts = self.user_bigrams.get(previous)
            existed = bool(counts and following in counts)
            if existed:
                old = counts.pop(following)
                if not counts:
                    self.user_bigrams.pop(previous, None)
                self._bigram_entry_count -= 1
                key = (previous, following)
                self._pending_bigrams[key] = self._pending_bigrams.get(key, 0) - old
        if existed:
            self.flush()
        return existed

    def delete_user_trigram(self, first: str, second: str, following: str) -> bool:
        context = (first.casefold(), second.casefold())
        following = following.casefold()
        with self._lock:
            counts = self.user_trigrams.get(context)
            existed = bool(counts and following in counts)
            if existed:
                old = counts.pop(following)
                if not counts:
                    self.user_trigrams.pop(context, None)
                self._trigram_entry_count -= 1
                key = (*context, following)
                self._pending_trigrams[key] = self._pending_trigrams.get(key, 0) - old
        if existed:
            self.flush()
        return existed

    def list_user_entries(self, kind: str, query: str = "") -> list[tuple[str, int]]:
        query = query.casefold()
        with self._lock:
            if kind == "words":
                entries = [(word, count) for word, count in self.user_words.values()]
            elif kind == "bigrams":
                entries = [(f"{a} {b}", count) for a, values in self.user_bigrams.items()
                           for b, count in values.items()]
            elif kind == "trigrams":
                entries = [(f"{a} {b} {c}", count) for (a, b), values in self.user_trigrams.items()
                           for c, count in values.items()]
            else:
                raise ValueError(f"Unknown learned entry kind: {kind}")
        return sorted((entry, count) for entry, count in entries if query in entry.casefold())

    def reload(self) -> int:
        """Reload all local dictionary and phrase files after flushing pending changes."""
        self.flush()
        with self._lock:
            self.entries.clear()
            self.user_words.clear()
            self.user_bigrams.clear()
            self.user_trigrams.clear()
            self.pending_words.clear()
            self._bigram_entry_count = 0
            self._trigram_entry_count = 0
            for path in self._word_sources:
                self._load_words(path)
            self._load_user_words()
            self._load_user_ngrams()
            return len(self.entries)

    def unlearn_word(self, word: str, context=None) -> None:
        """Undo one recent commit in memory and include the correction in the next batch flush."""
        word = word.strip()
        if not self._should_learn_token(word):
            return
        key = word.casefold()
        context_words = self._normalize_context(context)
        context_words = [token for token in context_words if self._should_learn_token(token)]
        with self._lock:
            if self._valid_learned_word(word):
                pending_count = self.pending_words.get(key)
                if pending_count is not None:
                    if pending_count <= 1:
                        self.pending_words.pop(key, None)
                    else:
                        self.pending_words[key] = pending_count - 1
                else:
                    existing = self.user_words.get(key)
                    if existing is not None:
                        canonical, count = existing
                        if count <= 1:
                            self.user_words.pop(key, None)
                        else:
                            self.user_words[key] = (canonical, count - 1)
                        delta = self._pending.get(key, 0) - 1
                        if delta:
                            self._pending[key] = delta
                        else:
                            self._pending.pop(key, None)
            if context_words:
                self._change_bigram(context_words[-1], key, -1)
                if len(context_words) >= 2:
                    self._change_trigram(context_words[-2], context_words[-1], key, -1)

    def learn_word(self, word: str, context=None, *, accepted: bool = False) -> None:
        word = word.strip()
        if not self._should_learn_token(word):
            return
        key = word.casefold()
        context_words = self._normalize_context(context)
        context_words = [token for token in context_words if self._should_learn_token(token)]
        with self._lock:
            if context_words and self.use_ngrams:
                self._change_bigram(context_words[-1], key, 1)
                if len(context_words) >= 2:
                    self._change_trigram(context_words[-2], context_words[-1], key, 1)
            if self._valid_learned_word(word):
                if accepted:
                    promoted_count = self.pending_words.pop(key, 0) + 1
                    self._increment_user_word(key, word, promoted_count)
                elif key in self.entries or key in self.user_words:
                    self._increment_user_word(key, word, 1)
                else:
                    count = self.pending_words.get(key, 0) + 1
                    if count >= self.min_word_commits:
                        self.pending_words.pop(key, None)
                        self._increment_user_word(key, word, count)
                    else:
                        self.pending_words[key] = count

    def _change_bigram(self, previous: str, following: str, delta: int) -> None:
        following_counts = self.user_bigrams.get(previous)
        old_count = following_counts.get(following, 0) if following_counts else 0
        new_count = old_count + delta
        if old_count == 0 and delta > 0:
            if self._bigram_entry_count >= 50_000:
                return
            self._bigram_entry_count += 1
            following_counts = self.user_bigrams.setdefault(previous, {})
        elif old_count == 0:
            return
        if new_count <= 0:
            following_counts.pop(following, None)
            if not following_counts:
                self.user_bigrams.pop(previous, None)
            self._bigram_entry_count -= 1
        else:
            self.user_bigrams.setdefault(previous, {})[following] = new_count
        pending_key = (previous, following)
        pending_delta = self._pending_bigrams.get(pending_key, 0) + delta
        if pending_delta:
            self._pending_bigrams[pending_key] = pending_delta
        else:
            self._pending_bigrams.pop(pending_key, None)
        self._ensure_flush_timer()

    def _change_trigram(self, first: str, second: str, following: str, delta: int) -> None:
        context = (first, second)
        following_counts = self.user_trigrams.get(context)
        old_count = following_counts.get(following, 0) if following_counts else 0
        new_count = old_count + delta
        if old_count == 0 and delta > 0:
            if self._trigram_entry_count >= 50_000:
                return
            self._trigram_entry_count += 1
            following_counts = self.user_trigrams.setdefault(context, {})
        elif old_count == 0:
            return
        if new_count <= 0:
            following_counts.pop(following, None)
            if not following_counts:
                self.user_trigrams.pop(context, None)
            self._trigram_entry_count -= 1
        else:
            self.user_trigrams.setdefault(context, {})[following] = new_count
        pending_key = (first, second, following)
        pending_delta = self._pending_trigrams.get(pending_key, 0) + delta
        if pending_delta:
            self._pending_trigrams[pending_key] = pending_delta
        else:
            self._pending_trigrams.pop(pending_key, None)
        self._ensure_flush_timer()

    def _ensure_flush_timer(self) -> None:
        if self._timer is None:
            self._timer = threading.Timer(self.flush_interval, self.flush)
            self._timer.daemon = True
            self._timer.start()

    def _increment_user_word(self, key: str, word: str, increment: int) -> None:
        existing = self.user_words.get(key)
        canonical, count = existing if existing else (word, 0)
        self.user_words[key] = (canonical, count + increment)
        self._pending[key] = self._pending.get(key, 0) + increment
        self._ensure_flush_timer()

    def flush(self) -> None:
        """Persist a batch atomically; called periodically and at process exit."""
        with self._lock:
            if not (self._pending or self._pending_bigrams or self._pending_trigrams):
                self._timer = None
                return
            words_snapshot = dict(self.user_words)
            bigrams_snapshot = {previous: dict(counts) for previous, counts in self.user_bigrams.items()}
            trigrams_snapshot = {context: dict(counts) for context, counts in self.user_trigrams.items()}
            pending = dict(self._pending)
            pending_bigrams = dict(self._pending_bigrams)
            pending_trigrams = dict(self._pending_trigrams)
            self._pending.clear()
            self._pending_bigrams.clear()
            self._pending_trigrams.clear()
            timer, self._timer = self._timer, None
        if timer is not None and timer is not threading.current_thread():
            timer.cancel()
        try:
            self.data_dir.mkdir(parents=True, exist_ok=True)
            if pending:
                self._atomic_write_lines(
                    self.user_path,
                    (f"{word} {count}\n" for _, (word, count) in sorted(words_snapshot.items())),
                )
            if pending_bigrams:
                self._atomic_write_lines(
                    self.bigram_path,
                    (f"{previous} {following} {count}\n"
                     for previous, counts in sorted(bigrams_snapshot.items())
                     for following, count in sorted(counts.items())),
                )
            if pending_trigrams:
                self._atomic_write_lines(
                    self.trigram_path,
                    (f"{first} {second} {following} {count}\n"
                     for (first, second), counts in sorted(trigrams_snapshot.items())
                     for following, count in sorted(counts.items())),
                )
        except OSError:
            log.exception("Could not persist learned words or n-grams")
            with self._lock:
                for key, delta in pending.items():
                    self._pending[key] = self._pending.get(key, 0) + delta
                for key, delta in pending_bigrams.items():
                    self._pending_bigrams[key] = self._pending_bigrams.get(key, 0) + delta
                for key, delta in pending_trigrams.items():
                    self._pending_trigrams[key] = self._pending_trigrams.get(key, 0) + delta
                if self._timer is None:
                    self._timer = threading.Timer(self.flush_interval, self.flush)
                    self._timer.daemon = True
                    self._timer.start()

    @staticmethod
    def _atomic_write_lines(path: Path, lines) -> None:
        """Write beside the target and retry transient Windows replacement locks."""
        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                    "w", encoding="utf-8", newline="\n", dir=path.parent,
                    prefix=f".{path.name}.", suffix=".tmp", delete=False) as output:
                temp_path = Path(output.name)
                output.writelines(lines)
            for attempt in range(5):
                try:
                    os.replace(temp_path, path)
                    temp_path = None
                    return
                except OSError:
                    if attempt == 4:
                        raise
                    time.sleep(0.05)
        finally:
            if temp_path is not None:
                try:
                    temp_path.unlink()
                except FileNotFoundError:
                    pass
                except OSError:
                    log.warning("Could not remove temporary dictionary file %s", temp_path)


