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
  <rect width="100" height="100" fill="#ede9fe"/>
  <path d="M38 65 L38 42 L62 36 L62 59" fill="none" stroke="#8b5cf6" stroke-width="3"
        stroke-linecap="round" stroke-linejoin="round"/>
  <circle cx="34" cy="67" r="6" fill="none" stroke="#8b5cf6" stroke-width="3"/>
  <circle cx="58" cy="61" r="6" fill="none" stroke="#8b5cf6" stroke-width="3"/>
  <text x="50" y="86" font-family="sans-serif" font-size="9" fill="#5b21b6"
        text-anchor="middle" font-weight="bold">AUDIO</text>
</svg>
"""

DOCUMENT_PLACEHOLDER_SVG = """\
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" width="200" height="200">
  <rect width="100" height="100" fill="#eff6ff"/>
  <path d="M28 20 L28 80 L72 80 L72 38 L54 20 Z" fill="none" stroke="#3b82f6" stroke-width="3"
        stroke-linejoin="round"/>
  <path d="M54 20 L54 38 L72 38" fill="none" stroke="#3b82f6" stroke-width="3"
        stroke-linejoin="round"/>
  <line x1="36" y1="52" x2="64" y2="52" stroke="#3b82f6" stroke-width="2.5"
        stroke-linecap="round"/>
  <line x1="36" y1="60" x2="64" y2="60" stroke="#3b82f6" stroke-width="2.5"
        stroke-linecap="round"/>
  <line x1="36" y1="68" x2="52" y2="68" stroke="#3b82f6" stroke-width="2.5"
        stroke-linecap="round"/>
  <text x="50" y="93" font-family="sans-serif" font-size="9" fill="#1d4ed8"
        text-anchor="middle" font-weight="bold">DOC</text>
</svg>
"""

ARCHIVE_PLACEHOLDER_SVG = """\
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" width="200" height="200">
  <rect width="100" height="100" fill="#fef3c7"/>
  <rect x="20" y="30" width="60" height="12" rx="3" fill="none" stroke="#f59e0b" stroke-width="3"/>
  <path d="M24 42 L24 72 L76 72 L76 42" fill="none" stroke="#f59e0b" stroke-width="3"
        stroke-linejoin="round"/>
  <line x1="38" y1="54" x2="62" y2="54" stroke="#f59e0b" stroke-width="2.5"
        stroke-linecap="round"/>
  <line x1="50" y1="48" x2="50" y2="60" stroke="#f59e0b" stroke-width="2.5"
        stroke-linecap="round"/>
  <text x="50" y="87" font-family="sans-serif" font-size="9" fill="#b45309"
        text-anchor="middle" font-weight="bold">ARCHIVE</text>
</svg>
"""

PDF_PLACEHOLDER_SVG = """\
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" width="200" height="200">
  <rect width="100" height="100" fill="#fee2e2"/>
  <path d="M28 20 L28 80 L72 80 L72 38 L54 20 Z" fill="none" stroke="#ef4444" stroke-width="3"
        stroke-linejoin="round"/>
  <path d="M54 20 L54 38 L72 38" fill="none" stroke="#ef4444" stroke-width="3"
        stroke-linejoin="round"/>
  <text x="50" y="66" font-family="sans-serif" font-size="14" fill="#ef4444"
        text-anchor="middle" font-weight="bold">PDF</text>
  <text x="50" y="93" font-family="sans-serif" font-size="9" fill="#991b1b"
        text-anchor="middle" font-weight="bold">PDF</text>
</svg>
"""

OTHER_PLACEHOLDER_SVG = """\
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" width="200" height="200">
  <rect width="100" height="100" fill="#f1f5f9"/>
  <path d="M28 20 L28 80 L72 80 L72 38 L54 20 Z" fill="none" stroke="#94a3b8" stroke-width="3"
        stroke-linejoin="round"/>
  <path d="M54 20 L54 38 L72 38" fill="none" stroke="#94a3b8" stroke-width="3"
        stroke-linejoin="round"/>
  <text x="50" y="93" font-family="sans-serif" font-size="9" fill="#64748b"
        text-anchor="middle" font-weight="bold">FILE</text>
</svg>
"""

_PLACEHOLDER_BY_TYPE: dict[MediaType, str] = {
    MediaType.AUDIO: AUDIO_PLACEHOLDER_SVG,
    MediaType.DOCUMENT: DOCUMENT_PLACEHOLDER_SVG,
    MediaType.ARCHIVE: ARCHIVE_PLACEHOLDER_SVG,
    MediaType.OTHER: OTHER_PLACEHOLDER_SVG,
}


def _svg_for_extension(ext: str) -> str:
    """Return an appropriate placeholder SVG based on file extension."""
    e = ext.lower().lstrip(".")
    if e == "pdf":
        return PDF_PLACEHOLDER_SVG
    return OTHER_PLACEHOLDER_SVG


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

        # Types that get a static SVG placeholder (no real preview needed).
        if media_type in _PLACEHOLDER_BY_TYPE:
            svg_content = _PLACEHOLDER_BY_TYPE[media_type]
            return self._write_svg_placeholder(str(thumb_svg), svg_content)

        if media_type == MediaType.IMAGE:
            thumb = self._write_image_thumbnail(str(thumb_jpg), file_path)
            return thumb

        if media_type != MediaType.VIDEO:
            # Unknown/other type: generate a generic placeholder.
            ext = Path(file_path).suffix
            svg_content = _svg_for_extension(ext)
            return self._write_svg_placeholder(str(thumb_svg), svg_content)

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

    def _write_svg_placeholder(self, path: str, svg_content: str) -> str:
        Path(path).write_text(svg_content, encoding="utf-8")
        return path

    def _write_audio_placeholder(self, path: str) -> str:
        """Kept for backward compatibility."""
        return self._write_svg_placeholder(path, AUDIO_PLACEHOLDER_SVG)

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
