"""Chunk state domain entity for multi-connection parallel downloads."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class ChunkStatus(StrEnum):
    """Lifecycle state of one download chunk."""

    PENDING = "pending"
    DOWNLOADING = "downloading"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass(slots=True)
class DownloadChunk:
    """One byte range of a parallel chunked download."""

    chunk_id: str
    download_id: str
    index: int
    byte_offset: int
    byte_length: int
    received_bytes: int
    status: ChunkStatus
    error: str | None

    @classmethod
    def create(
        cls,
        chunk_id: str,
        download_id: str,
        index: int,
        byte_offset: int,
        byte_length: int,
    ) -> DownloadChunk:
        """Build a fresh pending chunk."""
        return cls(
            chunk_id=chunk_id,
            download_id=download_id,
            index=index,
            byte_offset=byte_offset,
            byte_length=byte_length,
            received_bytes=0,
            status=ChunkStatus.PENDING,
            error=None,
        )

    def mark_downloading(self) -> None:
        self.status = ChunkStatus.DOWNLOADING
        self.error = None

    def apply_progress(self, received_bytes: int) -> None:
        self.received_bytes = received_bytes

    def mark_completed(self) -> None:
        self.received_bytes = self.byte_length
        self.status = ChunkStatus.COMPLETED
        self.error = None

    def mark_failed(self, error: str) -> None:
        self.status = ChunkStatus.FAILED
        self.error = error
