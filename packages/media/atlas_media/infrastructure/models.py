"""SQLAlchemy ORM models for the media library tables."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class MediaBase(DeclarativeBase):
    """Declarative base for media package tables."""


class MediaItemRow(MediaBase):
    """Persisted record for one media file tracked by the library."""

    __tablename__ = "media_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    file_path: Mapped[str] = mapped_column(Text, unique=True, index=True)
    filename: Mapped[str] = mapped_column(Text, index=True)
    media_type: Mapped[str] = mapped_column(String(16), index=True)
    file_size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    download_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    codec: Mapped[str | None] = mapped_column(String(64), nullable=True)
    resolution: Mapped[str | None] = mapped_column(String(32), nullable=True)
    bitrate_kbps: Mapped[int | None] = mapped_column(Integer, nullable=True)
    thumbnail_path: Mapped[str | None] = mapped_column(Text, nullable=True)


class ConversionJobRow(MediaBase):
    """Persisted record for a media conversion job."""

    __tablename__ = "conversion_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    media_item_id: Mapped[str] = mapped_column(String(36), index=True)
    target_format: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    target_resolution: Mapped[str | None] = mapped_column(String(32), nullable=True)
    target_bitrate: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    progress_percent: Mapped[float] = mapped_column(Float, default=0.0)
    output_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    ffmpeg_exit_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ffmpeg_stderr: Mapped[str | None] = mapped_column(Text, nullable=True)
