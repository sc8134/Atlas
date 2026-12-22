"""SQLAlchemy-backed repositories for media entities."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import func, select

from atlas_media.domain.entities import ConversionJob, ConversionStatus, MediaItem, MediaType
from atlas_media.domain.errors import ConversionJobNotFoundError, MediaItemNotFoundError
from atlas_media.infrastructure.models import ConversionJobRow, MediaItemRow

if TYPE_CHECKING:
    from sqlalchemy.orm import Session, sessionmaker


class MediaRepository:
    """CRUD repository for MediaItem records backed by SQLite via SQLAlchemy."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._factory = session_factory

    # ------------------------------------------------------------------
    # MediaItem
    # ------------------------------------------------------------------

    def add_item(self, item: MediaItem) -> MediaItem:
        """Persist a new MediaItem. Raises ValueError on duplicate file_path."""
        with self._factory() as session:
            existing = session.execute(
                select(MediaItemRow).where(MediaItemRow.file_path == item.file_path)
            ).scalar_one_or_none()
            if existing is not None:
                # Update the existing row instead of failing
                existing.filename = item.filename
                existing.media_type = item.media_type.value
                existing.file_size_bytes = item.file_size_bytes
                existing.download_id = item.download_id
                existing.duration_seconds = item.duration_seconds
                existing.codec = item.codec
                existing.resolution = item.resolution
                existing.bitrate_kbps = item.bitrate_kbps
                existing.thumbnail_path = item.thumbnail_path
                session.commit()
                return _row_to_item(existing)
            row = _item_to_row(item)
            session.add(row)
            session.commit()
            session.refresh(row)
            return _row_to_item(row)

    def get_item(self, item_id: str) -> MediaItem:
        """Raise MediaItemNotFoundError when *item_id* is unknown."""
        with self._factory() as session:
            row = session.get(MediaItemRow, item_id)
            if row is None:
                raise MediaItemNotFoundError(item_id)
            return _row_to_item(row)

    def get_item_by_path(self, file_path: str) -> MediaItem | None:
        """Return None when no item with *file_path* exists."""
        with self._factory() as session:
            row = session.execute(
                select(MediaItemRow).where(MediaItemRow.file_path == file_path)
            ).scalar_one_or_none()
            return _row_to_item(row) if row else None

    def list_items(
        self,
        media_type: MediaType | None = None,
        search: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[MediaItem]:
        """Return items filtered by optional media_type or filename search."""
        with self._factory() as session:
            stmt = select(MediaItemRow)
            if media_type is not None:
                stmt = stmt.where(MediaItemRow.media_type == media_type.value)
            if search:
                stmt = stmt.where(MediaItemRow.filename.ilike(f"%{search}%"))
            stmt = stmt.order_by(MediaItemRow.created_at.desc()).offset(offset).limit(limit)
            rows = session.execute(stmt).scalars().all()
            return [_row_to_item(r) for r in rows]

    def update_thumbnail(self, item_id: str, thumbnail_path: str) -> None:
        """Update the thumbnail_path for an existing MediaItem."""
        with self._factory() as session:
            row = session.get(MediaItemRow, item_id)
            if row is None:
                raise MediaItemNotFoundError(item_id)
            row.thumbnail_path = thumbnail_path
            session.commit()

    def delete_item(self, item_id: str) -> None:
        """Remove the MediaItem record. Raises MediaItemNotFoundError when missing."""
        with self._factory() as session:
            row = session.get(MediaItemRow, item_id)
            if row is None:
                raise MediaItemNotFoundError(item_id)
            session.delete(row)
            session.commit()

    def count_by_type(self) -> dict[str, int]:
        """Return a mapping of media_type -> count for all items."""
        with self._factory() as session:
            rows = session.execute(
                select(MediaItemRow.media_type, func.count())
                .group_by(MediaItemRow.media_type)
            ).all()
            return {str(media_type): int(count) for media_type, count in rows}

    def total_size_bytes(self) -> int:
        """Return the sum of file_size_bytes across all items."""
        with self._factory() as session:
            value = session.execute(
                select(func.coalesce(func.sum(MediaItemRow.file_size_bytes), 0))
            ).scalar_one()
            return int(value)

    # ------------------------------------------------------------------
    # ConversionJob
    # ------------------------------------------------------------------

    def add_job(self, job: ConversionJob) -> ConversionJob:
        """Persist a new ConversionJob."""
        with self._factory() as session:
            row = _job_to_row(job)
            session.add(row)
            session.commit()
            session.refresh(row)
            return _row_to_job(row)

    def get_job(self, job_id: str) -> ConversionJob:
        """Raise ConversionJobNotFoundError when *job_id* is unknown."""
        with self._factory() as session:
            row = session.get(ConversionJobRow, job_id)
            if row is None:
                raise ConversionJobNotFoundError(job_id)
            return _row_to_job(row)

    def update_job(self, job: ConversionJob) -> ConversionJob:
        """Persist the updated state of an existing ConversionJob."""
        with self._factory() as session:
            row = session.get(ConversionJobRow, job.id)
            if row is None:
                raise ConversionJobNotFoundError(job.id)
            row.status = job.status.value
            row.progress_percent = job.progress_percent
            row.output_path = job.output_path
            row.error = job.error
            row.ffmpeg_exit_code = job.ffmpeg_exit_code
            row.ffmpeg_stderr = job.ffmpeg_stderr
            session.commit()
            session.refresh(row)
            return _row_to_job(row)

    def count_jobs(self) -> int:
        """Return the total number of conversion jobs ever created."""
        with self._factory() as session:
            return len(session.execute(select(ConversionJobRow)).scalars().all())

    def list_jobs_by_status(self, status: str) -> list[ConversionJob]:
        """Return all conversion jobs with the given status string."""
        with self._factory() as session:
            rows = session.execute(
                select(ConversionJobRow).where(ConversionJobRow.status == status)
            ).scalars().all()
            return [_row_to_job(r) for r in rows]

    # ------------------------------------------------------------------
    # MediaItem extras
    # ------------------------------------------------------------------

    def mark_missing(self, item_id: str) -> None:
        """Mark a MediaItem as missing by setting its file_size_bytes to -1."""
        with self._factory() as session:
            row = session.get(MediaItemRow, item_id)
            if row is None:
                raise MediaItemNotFoundError(item_id)
            row.file_size_bytes = -1
            session.commit()


# ------------------------------------------------------------------
# Mapping helpers
# ------------------------------------------------------------------


def _item_to_row(item: MediaItem) -> MediaItemRow:
    return MediaItemRow(
        id=item.id,
        file_path=item.file_path,
        filename=item.filename,
        media_type=item.media_type.value,
        file_size_bytes=item.file_size_bytes,
        created_at=item.created_at,
        download_id=item.download_id,
        duration_seconds=item.duration_seconds,
        codec=item.codec,
        resolution=item.resolution,
        bitrate_kbps=item.bitrate_kbps,
        thumbnail_path=item.thumbnail_path,
    )


def _row_to_item(row: MediaItemRow) -> MediaItem:
    return MediaItem(
        id=row.id,
        file_path=row.file_path,
        filename=row.filename,
        media_type=MediaType(row.media_type),
        file_size_bytes=row.file_size_bytes,
        created_at=row.created_at,
        download_id=row.download_id,
        duration_seconds=row.duration_seconds,
        codec=row.codec,
        resolution=row.resolution,
        bitrate_kbps=row.bitrate_kbps,
        thumbnail_path=row.thumbnail_path,
    )


def _job_to_row(job: ConversionJob) -> ConversionJobRow:
    return ConversionJobRow(
        id=job.id,
        media_item_id=job.media_item_id,
        target_format=job.target_format,
        created_at=job.created_at,
        target_resolution=job.target_resolution,
        target_bitrate=job.target_bitrate,
        status=job.status.value,
        progress_percent=job.progress_percent,
        output_path=job.output_path,
        error=job.error,
        ffmpeg_exit_code=job.ffmpeg_exit_code,
        ffmpeg_stderr=job.ffmpeg_stderr,
    )


def _row_to_job(row: ConversionJobRow) -> ConversionJob:
    return ConversionJob(
        id=row.id,
        media_item_id=row.media_item_id,
        target_format=row.target_format,
        created_at=row.created_at,
        target_resolution=row.target_resolution,
        target_bitrate=row.target_bitrate,
        status=ConversionStatus(row.status),
        progress_percent=row.progress_percent,
        output_path=row.output_path,
        error=row.error,
        ffmpeg_exit_code=row.ffmpeg_exit_code,
        ffmpeg_stderr=row.ffmpeg_stderr,
    )
