"""Slot extraction for the Atlas conversation layer.

Extracts structured entities from raw user messages including URLs,
quality keywords, priority indicators, file format extensions, and
custom filenames.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Final

URL_RE: Final = re.compile(
    r"https?://[^\s\"'<>()]+",
    re.IGNORECASE,
)

QUALITY_KEYWORDS: Final[dict[str, str]] = {
    "4k": "4k",
    "2160p": "4k",
    "1440p": "1440p",
    "1080p": "1080p",
    "full hd": "1080p",
    "fhd": "1080p",
    "720p": "720p",
    "hd": "720p",
    "480p": "480p",
    "360p": "360p",
    "audio only": "audio_only",
    "audio-only": "audio_only",
    "mp3 only": "audio_only",
    "sound only": "audio_only",
    "best quality": "best",
    "highest quality": "best",
    "best": "best",
    "worst": "worst",
    "lowest quality": "worst",
}

PRIORITY_KEYWORDS: Final[dict[str, str]] = {
    "urgent": "critical",
    "urgently": "critical",
    "asap": "critical",
    "immediately": "critical",
    "right now": "critical",
    "critical": "critical",
    "high priority": "high",
    "high": "high",
    "low priority": "low",
    "low": "low",
    "normal priority": "normal",
    "normal": "normal",
}

FORMAT_EXTENSIONS: Final[frozenset[str]] = frozenset(
    {
        "mp4", "mkv", "webm", "avi", "mov", "flv", "wmv", "ts",
        "mp3", "aac", "flac", "ogg", "wav", "opus", "m4a",
        "jpg", "jpeg", "png", "gif", "webp", "bmp", "svg",
        "pdf", "epub", "doc", "docx", "xlsx", "pptx", "txt",
        "zip", "tar", "gz", "bz2", "7z", "rar", "iso",
        "exe", "dmg", "deb", "rpm", "apk",
        "csv", "json", "xml", "db", "sqlite",
    }
)

FORMAT_EXT_RE: Final = re.compile(
    r"\b(" + "|".join(re.escape(ext) for ext in FORMAT_EXTENSIONS) + r")\b",
    re.IGNORECASE,
)

FILENAME_RE: Final = re.compile(
    r"\b(?:name(?:d)?|save\s+as|filename|call\s+it|as)\s+([A-Za-z0-9._\-]+\.[a-z0-9]{1,10})\b",
    re.IGNORECASE,
)

ENGINE_KEYWORDS: Final[dict[str, str]] = {
    "yt-dlp": "yt-dlp",
    "ytdlp": "yt-dlp",
    "aria2": "aria2",
    "aria2c": "aria2",
    "http": "http",
    "my-dl": "my-dl",
    "mydl": "my-dl",
}


@dataclass
class Slots:
    """Filled entity slots extracted from a conversation turn."""

    url: str | None = None
    quality: str | None = None
    priority: str | None = None
    format: str | None = None
    filename: str | None = None
    engine_hint: str | None = None
    extra: dict[str, str] = field(default_factory=dict)

    def merge(self, other: Slots) -> None:
        """Update this slot set with non-None values from another."""
        if other.url is not None:
            self.url = other.url
        if other.quality is not None:
            self.quality = other.quality
        if other.priority is not None:
            self.priority = other.priority
        if other.format is not None:
            self.format = other.format
        if other.filename is not None:
            self.filename = other.filename
        if other.engine_hint is not None:
            self.engine_hint = other.engine_hint
        self.extra.update(other.extra)

    def to_dict(self) -> dict[str, str | None]:
        """Return a plain dict representation for serialization."""
        return {
            "url": self.url,
            "quality": self.quality,
            "priority": self.priority,
            "format": self.format,
            "filename": self.filename,
            "engine_hint": self.engine_hint,
        }


def extract_slots(text: str) -> Slots:
    """Parse a user message and return all discovered slot values.

    Extraction order: URL, quality keywords, priority keywords, format
    extension, explicit filename, engine hint. The first match wins for
    each category to keep behavior deterministic.

    Args:
        text: Raw user message string.

    Returns:
        A Slots object with any found values populated.
    """
    slots = Slots()

    url_match = URL_RE.search(text)
    if url_match:
        slots.url = url_match.group(0).rstrip(".,;:")

    lower = text.lower()

    for keyword, normalized in QUALITY_KEYWORDS.items():
        if keyword in lower:
            slots.quality = normalized
            break

    for keyword, normalized in PRIORITY_KEYWORDS.items():
        if keyword in lower:
            slots.priority = normalized
            break

    fn_match = FILENAME_RE.search(text)
    if fn_match:
        slots.filename = fn_match.group(1)
    else:
        fmt_match = FORMAT_EXT_RE.search(lower)
        if fmt_match:
            slots.format = fmt_match.group(1).lower()

    for keyword, engine in ENGINE_KEYWORDS.items():
        if keyword in lower:
            slots.engine_hint = engine
            break

    return slots
