"""Download entity and its lifecycle vocabulary."""

from __future__ import annotations

import hashlib
import posixpath
import re
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from urllib.parse import unquote, urlparse

from atlas_service.domain.clock import utc_now

MAX_FILENAME_LENGTH = 200
UNSAFE_CHARACTERS = re.compile(r"[^A-Za-z0-9._-]+")


class DownloadStatus(StrEnum):
    """Queue states a download moves through."""

    PENDING = "pending"
    DOWNLOADING = "downloading"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"


class DownloadPriority(StrEnum):
    """Scheduling priorities carried into later queue phases."""

    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass(slots=True)
class Download:
    """A single tracked transfer owned by the download queue."""

    download_id: str
    url: str
    destination: Path
    status: DownloadStatus
    priority: DownloadPriority
    engine_name: str | None
    total_bytes: int | None
    received_bytes: int
    error: str | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def create(
        cls,
        download_id: str,
        url: str,
        destination: Path,
        priority: DownloadPriority = DownloadPriority.NORMAL,
    ) -> Download:
        """Build a new pending download."""
        now = utc_now()
        return cls(
            download_id=download_id,
            url=url,
            destination=destination,
            status=DownloadStatus.PENDING,
            priority=priority,
            engine_name=None,
            total_bytes=None,
            received_bytes=0,
            error=None,
            created_at=now,
            updated_at=now,
        )

    @property
    def filename(self) -> str:
        return self.destination.name

    def mark_pending(self) -> None:
        self._transition(DownloadStatus.PENDING, error=None)

    def mark_downloading(self, engine_name: str) -> None:
        self.engine_name = engine_name
        self._transition(DownloadStatus.DOWNLOADING, error=None)

    def mark_paused(self) -> None:
        self._transition(DownloadStatus.PAUSED)

    def mark_completed(self) -> None:
        self._transition(DownloadStatus.COMPLETED)

    def mark_failed(self, error: str) -> None:
        self._transition(DownloadStatus.FAILED, error=error)

    def apply_progress(self, received_bytes: int, total_bytes: int | None) -> None:
        """Record the latest progress snapshot from the active engine."""
        self.received_bytes = received_bytes
        self.total_bytes = total_bytes
        self.updated_at = utc_now()

    def _transition(self, status: DownloadStatus, error: str | None = None) -> None:
        self.status = status
        self.error = error
        self.updated_at = utc_now()


def suggested_filename(url: str) -> str:
    """Derive a safe local filename from the URL path."""
    parsed = urlparse(url)
    base = UNSAFE_CHARACTERS.sub("-", unquote(posixpath.basename(parsed.path))).strip(".-")
    if not base:
        digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:12]
        base = f"atlas-{digest}"
    return base[:MAX_FILENAME_LENGTH]
