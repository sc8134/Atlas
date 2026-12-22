"""Domain error types for the media package."""

from __future__ import annotations


class MediaError(Exception):
    """Base class for all media package errors."""


class FFmpegNotFoundError(MediaError):
    """Raised when ffmpeg or ffprobe cannot be located on PATH."""

    def __init__(self) -> None:
        super().__init__(
            "FFmpeg is not installed or not on PATH. "
            "Install FFmpeg and ensure it is accessible from the system PATH."
        )


class MediaItemNotFoundError(MediaError):
    """Raised when a requested MediaItem does not exist."""

    def __init__(self, item_id: str) -> None:
        super().__init__(f"MediaItem '{item_id}' not found")
        self.item_id = item_id


class ConversionJobNotFoundError(MediaError):
    """Raised when a requested ConversionJob does not exist."""

    def __init__(self, job_id: str) -> None:
        super().__init__(f"ConversionJob '{job_id}' not found")
        self.job_id = job_id


class ConversionError(MediaError):
    """Raised when a conversion subprocess fails."""


class DiskSpaceError(MediaError):
    """Raised when there is insufficient disk space to start a conversion."""
