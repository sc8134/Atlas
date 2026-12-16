"""Storage category mapping and file organisation rules."""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path

CATEGORY_EXTENSIONS: dict[str, frozenset[str]] = {
    "Videos": frozenset(
        {".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm", ".m4v", ".mpeg", ".mpg"}
    ),
    "Music": frozenset(
        {".mp3", ".flac", ".aac", ".ogg", ".wav", ".wma", ".m4a", ".opus", ".aiff"}
    ),
    "Documents": frozenset(
        {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt", ".csv", ".epub"}
    ),
    "Software": frozenset(
        {".exe", ".msi", ".dmg", ".pkg", ".deb", ".rpm", ".appimage", ".apk", ".jar"}
    ),
    "Images": frozenset(
        {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".svg", ".webp", ".tiff", ".ico"}
    ),
    "Archives": frozenset(
        {".zip", ".tar", ".gz", ".bz2", ".xz", ".7z", ".rar", ".zst", ".lzma"}
    ),
    "Torrents": frozenset({".torrent"}),
}

DEFAULT_CATEGORY = "Temporary"


class StorageCategory(StrEnum):
    """Folder categories that downloads are sorted into."""

    VIDEOS = "Videos"
    MUSIC = "Music"
    DOCUMENTS = "Documents"
    SOFTWARE = "Software"
    IMAGES = "Images"
    ARCHIVES = "Archives"
    TORRENTS = "Torrents"
    TEMPORARY = "Temporary"


def category_for_filename(filename: str) -> str:
    """Return the storage category name for a filename based on its extension."""
    suffix = Path(filename).suffix.lower()
    for category, extensions in CATEGORY_EXTENSIONS.items():
        if suffix in extensions:
            return category
    return DEFAULT_CATEGORY


def destination_in(base_directory: Path, filename: str) -> Path:
    """Compute the organised destination path for a download."""
    category = category_for_filename(filename)
    return base_directory / category / filename
