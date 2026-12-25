"""Media domain entities."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from pathlib import Path


class MediaType(StrEnum):
    """Classification of a file managed by the media library."""

    VIDEO = "video"
    AUDIO = "audio"
    IMAGE = "image"
    DOCUMENT = "document"
    ARCHIVE = "archive"
    PDF = "pdf"
    OTHER = "other"


class ConversionStatus(StrEnum):
    """Life-cycle states of a conversion job."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


_VIDEO_EXT = frozenset(
    {".mp4", ".mkv", ".webm", ".avi", ".mov", ".flv", ".m4v", ".wmv", ".ts", ".mpg", ".mpeg"}
)
_AUDIO_EXT = frozenset(
    {".mp3", ".aac", ".flac", ".wav", ".ogg", ".m4a", ".wma", ".opus", ".alac"}
)
_IMAGE_EXT = frozenset({".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tiff", ".svg"})
_DOCUMENT_EXT = frozenset(
    {".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt", ".md"}
)
_PDF_EXT = frozenset({".pdf"})
_ARCHIVE_EXT = frozenset({".zip", ".tar", ".gz", ".bz2", ".7z", ".rar", ".xz", ".zst"})


def media_type_from_extension(path: str | Path) -> MediaType:
    """Derive a MediaType from the file extension of *path*."""
    ext = Path(path).suffix.lower()
    if ext in _VIDEO_EXT:
        return MediaType.VIDEO
    if ext in _AUDIO_EXT:
        return MediaType.AUDIO
    if ext in _IMAGE_EXT:
        return MediaType.IMAGE
    if ext in _PDF_EXT:
        return MediaType.PDF
    if ext in _DOCUMENT_EXT:
        return MediaType.DOCUMENT
    if ext in _ARCHIVE_EXT:
        return MediaType.ARCHIVE
    return MediaType.OTHER


@dataclass(slots=True)
class MediaItem:
    """A file tracked by the media library."""

    id: str
    file_path: str
    filename: str
    media_type: MediaType
    file_size_bytes: int
    created_at: datetime
    download_id: str | None = None
    duration_seconds: float | None = None
    codec: str | None = None
    resolution: str | None = None
    bitrate_kbps: int | None = None
    thumbnail_path: str | None = None


@dataclass(slots=True)
class ConversionJob:
    """A pending or finished media conversion task."""

    id: str
    media_item_id: str
    target_format: str
    created_at: datetime
    target_resolution: str | None = None
    target_bitrate: int | None = None
    status: ConversionStatus = field(default=ConversionStatus.PENDING)
    progress_percent: float = 0.0
    output_path: str | None = None
    error: str | None = None
    ffmpeg_exit_code: int | None = None
    ffmpeg_stderr: str | None = None
