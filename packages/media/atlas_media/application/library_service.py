"""MediaLibraryService: scan files and directories into the media library."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from atlas_media.domain.entities import MediaItem, MediaType, media_type_from_extension
from atlas_media.ffmpeg.probe import FFmpegProbe

if TYPE_CHECKING:
    from atlas_media.infrastructure.repository import MediaRepository

logger = logging.getLogger(__name__)

# Transfer artifacts that must never be indexed as library media.
TEMP_SUFFIXES = (".part", ".aria2", ".ytdl", ".tmp", ".crdownload", ".chunks")
HIDDEN_PREFIXES = (".",)


def _is_temp_artifact(path: Path) -> bool:
    """True for partial transfers and hidden chunk directories."""
    name = path.name.lower()
    if name.endswith(TEMP_SUFFIXES):
        return True
    return name.startswith(HIDDEN_PREFIXES) and name.endswith(".chunks")


class MediaLibraryService:
    """Use case layer that manages the media item collection.

    Probe logic is best-effort: if FFprobe is unavailable the item is still
    added with the metadata fields left as None.
    """

    def __init__(self, repository: MediaRepository) -> None:
        self._repo = repository
        self._probe: FFmpegProbe | None = None
        if FFmpegProbe.available():
            try:
                self._probe = FFmpegProbe()
            except Exception:
                logger.warning("FFprobe unavailable; metadata extraction disabled")

    async def scan_file(
        self,
        path: str,
        download_id: str | None = None,
    ) -> MediaItem:
        """Index a single file into the library, returning the MediaItem.

        If the file is already indexed, the existing record is updated and
        returned.
        """
        file = Path(path)
        if not file.is_file():
            raise FileNotFoundError(f"File not found: {path}")

        media_type = media_type_from_extension(file)
        size = file.stat().st_size

        duration: float | None = None
        codec: str | None = None
        resolution: str | None = None
        bitrate_kbps: int | None = None

        if self._probe and media_type in (MediaType.VIDEO, MediaType.AUDIO):
            try:
                result = await self._probe.probe(str(file))
                duration = result.duration_seconds
                codec = result.codec
                resolution = result.resolution
                bitrate_kbps = result.bitrate_kbps
            except Exception as exc:
                logger.warning("ffprobe failed for %s: %s", path, exc)

        item = MediaItem(
            id=str(uuid.uuid4()),
            file_path=str(file.resolve()),
            filename=file.name,
            media_type=media_type,
            file_size_bytes=size,
            created_at=datetime.now(tz=UTC),
            download_id=download_id,
            duration_seconds=duration,
            codec=codec,
            resolution=resolution,
            bitrate_kbps=bitrate_kbps,
        )
        return self._repo.add_item(item)

    async def scan_directory(
        self,
        directory: str,
        recursive: bool = True,
    ) -> list[MediaItem]:
        """Scan all files in *directory* and add them to the library.

        Returns the list of newly created or updated MediaItem records.
        """
        base = Path(directory)
        if not base.is_dir():
            raise NotADirectoryError(f"Not a directory: {directory}")

        pattern = "**/*" if recursive else "*"
        items: list[MediaItem] = []
        for file in base.glob(pattern):
            if not file.is_file():
                continue
            if _is_temp_artifact(file):
                continue
            try:
                item = await self.scan_file(str(file))
                items.append(item)
            except Exception as exc:
                logger.warning("scan_file failed for %s: %s", file, exc)
        return items

    def get_item(self, item_id: str) -> MediaItem:
        """Raise MediaItemNotFoundError when item_id is unknown."""
        return self._repo.get_item(item_id)

    def get_by_type(
        self,
        media_type: MediaType,
        limit: int = 100,
        offset: int = 0,
    ) -> list[MediaItem]:
        """Return items of a specific MediaType."""
        return self._repo.list_items(media_type=media_type, limit=limit, offset=offset)

    def search_by_name(
        self,
        query: str,
        limit: int = 100,
        offset: int = 0,
    ) -> list[MediaItem]:
        """Return items whose filename contains *query* (case-insensitive)."""
        return self._repo.list_items(search=query, limit=limit, offset=offset)

    def list_items(
        self,
        media_type: MediaType | None = None,
        search: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[MediaItem]:
        """Return items filtered by optional type and/or search query."""
        return self._repo.list_items(
            media_type=media_type,
            search=search,
            limit=limit,
            offset=offset,
        )

    def delete_item(self, item_id: str) -> None:
        """Remove item from the library. Does not delete the file on disk."""
        self._repo.delete_item(item_id)

    def update_thumbnail(self, item_id: str, thumbnail_path: str) -> None:
        """Associate a thumbnail with an existing MediaItem."""
        self._repo.update_thumbnail(item_id, thumbnail_path)

    def stats(self) -> dict[str, object]:
        """Return aggregate library statistics."""
        return {
            "total_items": sum(self._repo.count_by_type().values()),
            "by_type": self._repo.count_by_type(),
            "total_size_bytes": self._repo.total_size_bytes(),
        }

    async def scan_for_missing(self) -> list[str]:
        """Check all indexed items and mark any whose file is gone.

        Returns the list of item IDs that were marked missing.
        """
        all_items = self._repo.list_items(limit=10_000)
        missing_ids: list[str] = []
        for item in all_items:
            if not Path(item.file_path).exists():
                try:
                    self._repo.mark_missing(item.id)
                    missing_ids.append(item.id)
                    logger.info("Marked item %s as missing (path: %s)", item.id, item.file_path)
                except Exception as exc:
                    logger.warning("Could not mark item %s as missing: %s", item.id, exc)
        return missing_ids
