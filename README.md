# snapcomplete

snapcomplete is a fast, lightweight, system-wide autocomplete utility for Windows. It combines compact word-frequency dictionaries with locally learned bigrams and trigrams. It runs entirely on the CPU and supports native Windows ARM64 as well as x64 Windows.

## Features

- Win32 low-level keyboard hook with 64-bit-safe input structures and foreground keyboard-layout handling.
- Ghost-text overlay positioned from caret information, with fallback placement for Telegram and other Qt/Electron apps.
- Local n-gram learning with batched writes and immediate Backspace rollback.
- Up to three completion candidates; use Ctrl+Tab to cycle forward and Ctrl+Shift+Tab to cycle backward.
- Unicode snippets, configurable from the on-demand settings window.
- EN/RU last-word layout fixer with Ctrl+Alt+L.
- Native Win32 tray icon, a silent `run_hidden.vbs` launcher, and a single-instance mutex.
- One-shot GitHub Releases update checks from the tray or Settings, with an optional startup check and no polling loop.
- Personal words, snippets, and settings remain on the local machine.

## Hotkeys

| Key | Action |
| --- | --- |
| Tab | Accept the visible completion or expand a matching snippet |
| Ctrl+Tab | Cycle to the next completion |
| Ctrl+Shift+Tab | Cycle to the previous completion |
| Ctrl+Alt+S | Open settings |
| Ctrl+Alt+L | Fix the current or most recently committed word's EN/RU layout |
| Ctrl+Alt+Space | Pause or resume autocomplete |
| Ctrl+Alt+Q | Flush learned data and quit |

Plain arrow keys keep their normal cursor-navigation behavior and clear any stale suggestion.

## Quick setup

Use Python 3.10 or newer on Windows 11. `tkinter` must be available in the Python installation. No third-party Python packages are required; the predictor, hook, overlay, and tray use the standard library and Win32 APIs.

In PowerShell, from the project directory:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python .\src\main.py
```

To start without a console window, double-click `run_hidden.vbs` or run:

```powershell
wscript.exe .\run_hidden.vbs
```

The first run creates `data/config.json` and empty local `data/user_words.txt`, `data/user_bigrams.txt`, and `data/user_trigrams.txt` files. These files are ignored by Git. `data/config.example.json` is a safe template with a sample snippet; copy settings by editing it or through the Settings window. The public base dictionaries are `data/en.txt`, `data/ru.txt`, `data/uz.txt`, and the small `data/words.txt` starter list. Dictionary source and licensing notes are in [data/DICTIONARY_SOURCES.md](data/DICTIONARY_SOURCES.md).

snapcomplete is designed for negligible battery and RAM impact: there are no polling loops, predictions are debounced, and learned data is written in batches. Prediction and learning stay entirely on-device. The optional startup release check contacts GitHub for version metadata only; typed text, settings, snippets, and learned data are never sent.

## License

The project code is MIT licensed; see [LICENSE](LICENSE). The dictionary files have their own source licenses, documented in [data/DICTIONARY_SOURCES.md](data/DICTIONARY_SOURCES.md).
