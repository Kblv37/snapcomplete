"""Shared application identity and bundled asset paths."""

import sys
from pathlib import Path

APP_NAME = "snapcomplete"
APP_VERSION = "1.0.1"
GITHUB_REPO = "Kblv37/snapcomplete"
SUPPORTED_LANGUAGES = {"en": "English", "ru": "Русский", "uz": "O'zbekcha"}


def asset_path(*parts: str) -> Path:
    """Resolve bundled assets in source and PyInstaller frozen builds."""
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    else:
        base = Path(__file__).resolve().parents[1]
    return base.joinpath(*parts)


def user_data_dir() -> Path:
    """Return portable writable data beside a frozen executable, or source data."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / "data"
    return Path(__file__).resolve().parents[1] / "data"
