"""Fetch compact EN/RU frequency lists and a trimmed Uzbek Hunspell list.

FrequencyWords data is CC BY-SA 4.0. Uzbek Hunspell data is GPL-3.0.
Generated dictionaries are ignored by git; review source licenses before
redistributing the resulting files with a packaged application.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
FREQUENCY_REV = "525f9b560de45753a5ea01069454e72e9aa541c6"
FREQUENCY_BASE = f"https://raw.githubusercontent.com/hermitdave/FrequencyWords/{FREQUENCY_REV}/content/2018"
SOURCES = {
    "en": f"{FREQUENCY_BASE}/en/en_50k.txt",
    "ru": f"{FREQUENCY_BASE}/ru/ru_50k.txt",
    "uz": "https://raw.githubusercontent.com/uzbek-net/uz-hunspell/main/uz_UZ.dic",
}
WORD_RE = re.compile(r"^[^\W\d_]+(?:['’ʻʼ-][^\W\d_]+)*$", re.UNICODE)
STARTER_UZ = "salom salomlar rahmat iltimos assalomu alaykum bugun ertaga yaxshi yaxshimisiz qanday qilaman qilish kerak mumkin bo'ladi o'zbekiston o'zbekcha loyiha ish ishlaydi".split()


def fetch(url: str) -> str:
    request = Request(url, headers={"User-Agent": "snapcomplete-dictionary-fetcher/1.0"})
    with urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8-sig")


def write_frequency(language: str, raw: str, limit: int) -> int:
    rows = []
    seen = set()
    for line in raw.splitlines():
        fields = line.split()
        if not fields or len(fields) < 2 or not fields[1].isdigit():
            continue
        word = fields[0]
        key = word.casefold()
        if key in seen or not WORD_RE.fullmatch(word):
            continue
        seen.add(key)
        rows.append((word, int(fields[1])))
        if len(rows) >= limit:
            break
    if not rows:
        raise ValueError(f"No usable {language} word-frequency rows found")
    target = DATA / f"{language}.txt"
    target.write_text("".join(f"{word} {frequency}\n" for word, frequency in rows), encoding="utf-8")
    print(f"{language.upper()}: {len(rows):,} frequency entries from {SOURCES[language]}")
    return len(rows)


def write_uzbek(raw: str, limit: int) -> int:
    rows = []
    seen = set()
    lines = raw.splitlines()
    for line in lines[1:]:  # Hunspell .dic starts with an entry count
        fields = line.strip().split("/", 1)[0].split(maxsplit=1)
        word = fields[0] if fields else ""
        key = word.casefold()
        if not word or key in seen or not WORD_RE.fullmatch(word):
            continue
        seen.add(key)
        rows.append(word)
        if len(rows) >= limit:
            break
    if not rows:
        raise ValueError("Uzbek Hunspell file had no usable entries")
    target = DATA / "uz.txt"
    target.write_text("".join(f"{word}\n" for word in rows), encoding="utf-8")
    print(f"UZ: {len(rows):,} words from {SOURCES['uz']} (Hunspell order; plain-word format)")
    return len(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=20_000, help="maximum entries per dictionary (default: 20,000)")
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit must be positive")
    DATA.mkdir(parents=True, exist_ok=True)
    failures = []
    for language in ("en", "ru"):
        try:
            write_frequency(language, fetch(SOURCES[language]), args.limit)
        except (URLError, TimeoutError, UnicodeError, ValueError, OSError) as error:
            print(f"{language.upper()}: download failed ({error})", file=sys.stderr)
            failures.append(language)
    try:
        write_uzbek(fetch(SOURCES["uz"]), args.limit)
    except (URLError, TimeoutError, UnicodeError, ValueError, OSError) as error:
        target = DATA / "uz.txt"
        target.write_text("".join(f"{word}\n" for word in STARTER_UZ), encoding="utf-8")
        print(f"UZ: Hunspell download failed ({error}); wrote {len(STARTER_UZ)} clean starter words from the built-in fallback.", file=sys.stderr)
        failures.append("uz")
    if failures:
        print("Dictionary run incomplete for: " + ", ".join(failures), file=sys.stderr)
        return 1
    print("Done. FrequencyWords data is CC BY-SA 4.0; uz-hunspell data is GPL-3.0.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
