"""SQLAlchemy ORM models backing the Atlas local schema."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Declarative base shared by every Atlas table."""


class DownloadRow(Base):
    """Persisted download record, one row per queued transfer."""

    __tablename__ = "downloads"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    url: Mapped[str] = mapped_column(Text)
    destination: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), index=True)
    priority: Mapped[str] = mapped_column(String(16))
    engine_name: Mapped[str | None] = mapped_column(String(32), nullable=True)
    total_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    received_bytes: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    speed_bytes_per_second: Mapped[float] = mapped_column(Float, default=0.0)
    eta_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    checksum_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    checksum_md5: Mapped[str | None] = mapped_column(String(32), nullable=True)
    format_option: Mapped[str | None] = mapped_column(String(64), nullable=True)


class SettingsRow(Base):
    """Single document row holding the serialized application settings."""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    payload: Mapped[dict[str, object]] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class RetryAttemptRow(Base):
    """One recorded retry attempt for a download."""

    __tablename__ = "retry_attempts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    download_id: Mapped[str] = mapped_column(String(36), index=True)
    attempt_number: Mapped[int] = mapped_column(Integer)
    error: Mapped[str] = mapped_column(Text)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class BandwidthSampleRow(Base):
    """One bandwidth speed sample for a download."""

    __tablename__ = "bandwidth_samples"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    download_id: Mapped[str] = mapped_column(String(36), index=True)
    bytes_per_second: Mapped[float] = mapped_column(Float)
    sampled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ChunkStateRow(Base):
    """Persisted progress for a single byte-range chunk."""

    __tablename__ = "chunk_state"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    download_id: Mapped[str] = mapped_column(String(36), index=True)
    chunk_index: Mapped[int] = mapped_column(Integer)
    byte_offset: Mapped[int] = mapped_column(Integer)
    byte_length: Mapped[int] = mapped_column(Integer)
    received_bytes: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(16), default="pending")
    temp_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class VerificationResultRow(Base):
    """Stored result of a file integrity verification run."""

    __tablename__ = "verification_results"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    download_id: Mapped[str] = mapped_column(String(36), index=True)
    file_path: Mapped[str] = mapped_column(Text)
    passed: Mapped[bool] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    md5: Mapped[str] = mapped_column(String(32))
    file_size: Mapped[int] = mapped_column(Integer, default=0)
    format_detected: Mapped[str | None] = mapped_column(String(32), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
