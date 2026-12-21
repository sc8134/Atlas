"""ThumbnailService: generates and caches media thumbnails."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING

from atlas_media.domain.entities import MediaType
from atlas_media.ffmpeg.thumbnail import FFmpegThumbnail

if TYPE_CHECKING:
    pass

logger = logging.getLogger(__name__)

AUDIO_PLACEHOLDER_SVG = """\
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" width="200" height="200">
  <rect width="100" height="100" fill="#f8fafc"/>
  <circle cx="50" cy="45" r="18" fill="none" stroke="#f59e0b" stroke-width="3"/>
  <circle cx="50" cy="45" r="6" fill="#f59e0b"/>
  <line x1="68" y1="27" x2="68" y2="45" stroke="#b45309" stroke-width="3"/>
  <text x="50" y="80" font-family="sans-serif" font-size="10" fill="#64748b"
        text-anchor="middle">AUDIO</text>
</svg>
"""


class ThumbnailService:
    """Generates thumbnails for media items and caches them on disk.

    Thumbnails are stored under *thumbnail_dir* and named by media item id.
    Re-generation is skipped when a file for that id already exists.
    """

    def __init__(self, thumbnail_dir: str | Path) -> None:
        self._dir = Path(thumbnail_dir)
        self._dir.mkdir(parents=True, exist_ok=True)
        self._extractor: FFmpegThumbnail | None = None
        if FFmpegThumbnail.available():
            try:
                self._extractor = FFmpegThumbnail()
            except Exception:
                logger.warning("FFmpegThumbnail unavailable; video thumbnails disabled")

    async def generate_thumbnail(
        self,
        item_id: str,
        file_path: str,
        media_type: MediaType,
        timestamp_seconds: float = 5.0,
    ) -> str | None:
        """Generate and return the thumbnail path for *file_path*.

        Returns:
            The absolute path to the generated thumbnail, or None when
            thumbnail generation is not possible (FFmpeg missing, non-visual
            type, etc.).

        Does not raise: errors are logged and None is returned.
        """
        thumb_jpg = self._dir / f"{item_id}.jpg"
        thumb_svg = self._dir / f"{item_id}.svg"

        if thumb_jpg.is_file():
            return str(thumb_jpg)
        if thumb_svg.is_file():
            return str(thumb_svg)

        if media_type == MediaType.AUDIO:
            return self._write_audio_placeholder(str(thumb_svg))

        if media_type == MediaType.IMAGE:
            thumb = self._write_image_thumbnail(str(thumb_jpg), file_path)
            return thumb

        if media_type != MediaType.VIDEO:
            return None

        if self._extractor is None:
            logger.warning("Cannot generate thumbnail for %s: FFmpeg unavailable", file_path)
            return None

        try:
            return await self._extractor.extract(
                file_path,
                str(thumb_jpg),
                timestamp_seconds=timestamp_seconds,
            )
        except Exception as exc:
            logger.warning("Thumbnail extraction failed for %s: %s", file_path, exc)
            return None

    def _write_audio_placeholder(self, path: str) -> str:
        Path(path).write_text(AUDIO_PLACEHOLDER_SVG, encoding="utf-8")
        return path

    def _write_image_thumbnail(self, thumb_path: str, source_path: str) -> str | None:
        """Produce a small JPEG copy of an image so cards get real previews."""
        try:
            from PIL import Image  # noqa: PLC0415

            with Image.open(source_path) as img:
                preview = img.convert("RGB")
                preview.thumbnail((480, 270))
                preview.save(thumb_path, "JPEG", quality=85)
            return thumb_path
        except Exception as exc:
            logger.warning("image thumbnail failed for %s: %s", source_path, exc)
            return None

    def thumbnail_path(self, item_id: str) -> str | None:
        """Return the cached thumbnail path for *item_id*, or None."""
        for ext in ("jpg", "svg"):
            p = self._dir / f"{item_id}.{ext}"
            if p.is_file():
                return str(p)
        return None
