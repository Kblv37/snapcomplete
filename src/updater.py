"""One-shot GitHub Releases checks and allowlisted update archive application."""
from __future__ import annotations

import json
import logging
import shutil
import stat
import tempfile
import urllib.error
import urllib.request
import webbrowser
import zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

if __package__:
    from .constants import APP_VERSION, GITHUB_REPO
else:
    from constants import APP_VERSION, GITHUB_REPO

log = logging.getLogger(__name__)

MAX_ARCHIVE_BYTES = 128 * 1024 * 1024
UPDATE_ALLOWED_PREFIXES = ("src/", "scripts/")
UPDATE_ALLOWED_FILES = frozenset({
    ".gitignore", "LICENSE", "README.md", "requirements.txt", "run_hidden.vbs",
    "data/DICTIONARY_SOURCES.md", "data/config.example.json", "data/en.txt", "data/ru.txt",
    "data/uz.txt", "data/words.txt",
})
PROJECT_ROOT = Path(__file__).resolve().parents[1]


def version_tuple(version: str) -> tuple[int, int, int]:
    """Parse a stable numeric semantic version, treating omitted patch as zero."""
    value = version.strip()
    if value[:1].casefold() == "v":
        value = value[1:]
    parts = value.split(".")
    if not 1 <= len(parts) <= 3 or any(not part.isdigit() for part in parts):
        raise ValueError(f"Invalid stable version: {version!r}")
    numbers = [int(part) for part in parts]
    return tuple((numbers + [0, 0, 0])[:3])


def is_newer_version(latest: str, current: str = APP_VERSION) -> bool:
    return version_tuple(latest) > version_tuple(current)


def check_for_update(current_version: str = APP_VERSION, repo: str = GITHUB_REPO,
                     timeout: float = 5) -> dict | None:
    """Return parsed latest-release data, or None for unavailable/invalid responses."""
    url = f"https://api.github.com/repos/{repo}/releases/latest"
    request = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": f"snapcomplete/{current_version}",
    })
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
        tag = payload.get("tag_name")
        if not isinstance(tag, str):
            raise ValueError("GitHub release is missing tag_name")
        version = tag[1:] if tag[:1].casefold() == "v" else tag
        latest_tuple = version_tuple(version)
        current_tuple = version_tuple(current_version)
        assets = payload.get("assets", [])
        zip_asset = next((item for item in assets
                          if isinstance(item, dict)
                          and isinstance(item.get("browser_download_url"), str)
                          and urlsplit(item["browser_download_url"]).path.casefold().endswith(".zip")), None)
        return {
            "version": version,
            "tag_name": tag,
            "html_url": payload.get("html_url") if isinstance(payload.get("html_url"), str) else "",
            "body": payload.get("body") if isinstance(payload.get("body"), str) else "",
            "download_url": zip_asset.get("browser_download_url") if zip_asset else None,
            "zipball_url": payload.get("zipball_url") if isinstance(payload.get("zipball_url"), str) else None,
            "update_available": latest_tuple > current_tuple,
        }
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, TypeError,
            AttributeError, json.JSONDecodeError) as exc:
        log.debug("Release check failed for %s: %s", repo, exc)
        return None


def is_allowed_update_path(path: str) -> bool:
    """True only for public code and explicitly shipped public project files."""
    normalized = path.replace("\\", "/").lstrip("/")
    if normalized in UPDATE_ALLOWED_FILES:
        return True
    return any(normalized.startswith(prefix)
               and normalized[len(prefix):].endswith(".py")
               and "__pycache__/" not in normalized
               for prefix in UPDATE_ALLOWED_PREFIXES)


def _archive_relative_path(name: str) -> str | None:
    if "\\" in name:
        return None
    path = PurePosixPath(name)
    if path.is_absolute() or any(part in ("..", "") for part in path.parts):
        return None
    full = path.as_posix()
    if is_allowed_update_path(full):
        return full
    if len(path.parts) > 1:
        stripped = PurePosixPath(*path.parts[1:]).as_posix()
        if is_allowed_update_path(stripped):
            return stripped
    return None


def download_and_apply_update(release_info: dict, *, root: str | Path | None = None,
                              timeout: float = 20, open_manual_on_failure: bool = True) -> bool:
    """Download a release zip and replace only allowlisted public project files.

    Personal settings and learned dictionaries are never accepted from an archive.
    If download or application fails, the release page is opened when available.
    """
    root_path = Path(root) if root is not None else PROJECT_ROOT
    release_url = release_info.get("html_url")
    download_url = release_info.get("download_url") or release_info.get("zipball_url")
    applied = False
    try:
        if not isinstance(download_url, str) or not download_url.startswith("https://"):
            raise ValueError("Release does not provide a secure zip download URL")
        request = urllib.request.Request(download_url, headers={
            "User-Agent": f"snapcomplete/{APP_VERSION}",
            "Accept": "application/octet-stream",
        })
        with tempfile.TemporaryDirectory(prefix="snapcomplete-update-") as temp_dir:
            archive_path = Path(temp_dir) / "release.zip"
            total_downloaded = 0
            with urllib.request.urlopen(request, timeout=timeout) as response, archive_path.open("wb") as output:
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    total_downloaded += len(chunk)
                    if total_downloaded > MAX_ARCHIVE_BYTES:
                        raise ValueError("Release archive exceeds the size limit")
                    output.write(chunk)
            staging = Path(temp_dir) / "staged"
            staged_paths: list[tuple[Path, Path]] = []
            with zipfile.ZipFile(archive_path) as archive:
                total_uncompressed = 0
                for member in archive.infolist():
                    relative = _archive_relative_path(member.filename)
                    if relative is None or member.is_dir():
                        continue
                    mode = member.external_attr >> 16
                    if stat.S_ISLNK(mode):
                        continue
                    total_uncompressed += member.file_size
                    if member.file_size < 0 or total_uncompressed > MAX_ARCHIVE_BYTES:
                        raise ValueError("Release archive expands beyond the size limit")
                    staged = staging / Path(*PurePosixPath(relative).parts)
                    staged.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(member, "r") as source, staged.open("wb") as output:
                        shutil.copyfileobj(source, output)
                    staged_paths.append((staged, root_path / Path(*PurePosixPath(relative).parts)))
            if not staged_paths:
                raise ValueError("Release archive contains no allowlisted project files")
            for staged, destination in staged_paths:
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(staged, destination)
            applied = True
    except (OSError, ValueError, zipfile.BadZipFile, urllib.error.URLError) as exc:
        log.debug("Could not apply snapcomplete update: %s", exc)
    if not applied and open_manual_on_failure and isinstance(release_url, str) and release_url:
        try:
            webbrowser.open(release_url)
        except Exception as exc:
            log.debug("Could not open release page %s: %s", release_url, exc)
    return applied
