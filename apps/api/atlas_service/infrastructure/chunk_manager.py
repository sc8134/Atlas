"""Chunk manager: parallel multi-connection HTTP chunk downloads with SQLite resume."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Callable, Coroutine
from pathlib import Path
from typing import TYPE_CHECKING, Any

import httpx

from atlas_service.domain.chunks import DownloadChunk
from atlas_service.infrastructure.bandwidth_manager import BandwidthManager
from atlas_service.logging_setup import get_logger

if TYPE_CHECKING:
    from sqlalchemy.orm import Session, sessionmaker

logger = get_logger("chunk_manager")

CHUNK_DOWNLOAD_TIMEOUT = httpx.Timeout(60.0)

ProgressCallback = Callable[[int, int | None], None]
AsyncProgressCallback = Callable[[int], Coroutine[Any, Any, None]]


class ChunkDownloadError(Exception):
    """Raised when a chunk fails to download after all retries."""


class ChunkManager:
    """Downloads a URL in parallel byte-range chunks and merges to one file."""

    def __init__(
        self,
        chunk_count: int = 4,
        bandwidth_manager: BandwidthManager | None = None,
        session_factory: sessionmaker[Session] | None = None,
    ) -> None:
        self._chunk_count = chunk_count
        self._bandwidth = bandwidth_manager
        self._session_factory = session_factory

    async def download(
        self,
        download_id: str,
        url: str,
        destination: Path,
        on_progress: ProgressCallback | None = None,
    ) -> int:
        """Download url to destination using parallel chunks.

        Returns the number of bytes written. Raises ChunkDownloadError on
        failure. Falls back to single-stream download when the server does not
        support range requests.
        """
        destination.parent.mkdir(parents=True, exist_ok=True)
        total_size = await self._probe_size(url)

        if total_size is None or total_size < self._chunk_count * 1024:
            return await self._single_stream(download_id, url, destination, on_progress)

        chunks = self._plan_chunks(download_id, total_size)
        temp_dir = destination.parent / f".{destination.name}.chunks"
        temp_dir.mkdir(parents=True, exist_ok=True)

        received_total = 0
        total_lock = asyncio.Lock()

        async def track(added: int) -> None:
            nonlocal received_total
            async with total_lock:
                received_total += added
                if on_progress is not None:
                    on_progress(received_total, total_size)

        try:
            await asyncio.gather(
                *[self._download_chunk(chunk, url, temp_dir, track) for chunk in chunks]
            )
        except Exception as exc:
            self._cleanup_temp(temp_dir)
            self._clear_chunk_state(download_id)
            raise ChunkDownloadError(str(exc)) from exc

        self._merge_chunks(chunks, temp_dir, destination)
        self._cleanup_temp(temp_dir)
        self._clear_chunk_state(download_id)
        return destination.stat().st_size

    def _persist_chunk(self, chunk: DownloadChunk, temp_path: Path | None = None) -> None:
        """Save chunk progress to the database when a session factory is available."""
        if self._session_factory is None:
            return
        from atlas_service.domain.clock import utc_now
        from atlas_service.infrastructure.models import ChunkStateRow
        try:
            with self._session_factory() as session:
                row = session.get(ChunkStateRow, chunk.chunk_id)
                now = utc_now()
                if row is None:
                    row = ChunkStateRow(
                        id=chunk.chunk_id,
                        download_id=chunk.download_id,
                        chunk_index=chunk.index,
                        byte_offset=chunk.byte_offset,
                        byte_length=chunk.byte_length,
                        received_bytes=chunk.received_bytes,
                        status=chunk.status.value,
                        temp_path=str(temp_path) if temp_path else None,
                        created_at=now,
                        updated_at=now,
                    )
                    session.add(row)
                else:
                    row.received_bytes = chunk.received_bytes
                    row.status = chunk.status.value
                    row.updated_at = now
                    if temp_path:
                        row.temp_path = str(temp_path)
                session.commit()
        except Exception as exc:
            logger.debug("chunk state persist failed for %s: %s", chunk.chunk_id, exc)

    def _clear_chunk_state(self, download_id: str) -> None:
        """Remove all chunk state rows for a download after completion or cancel."""
        if self._session_factory is None:
            return
        from sqlalchemy import delete

        from atlas_service.infrastructure.models import ChunkStateRow
        try:
            with self._session_factory() as session:
                session.execute(
                    delete(ChunkStateRow).where(ChunkStateRow.download_id == download_id)
                )
                session.commit()
        except Exception as exc:
            logger.debug("chunk state clear failed for %s: %s", download_id, exc)

    def _plan_chunks(self, download_id: str, total_size: int) -> list[DownloadChunk]:
        """Split total_size into equal chunks."""
        base = total_size // self._chunk_count
        chunks: list[DownloadChunk] = []
        offset = 0
        for i in range(self._chunk_count):
            if i == self._chunk_count - 1:
                length = total_size - offset
            else:
                length = base
            chunks.append(
                DownloadChunk.create(
                    chunk_id=uuid.uuid4().hex,
                    download_id=download_id,
                    index=i,
                    byte_offset=offset,
                    byte_length=length,
                )
            )
            offset += length
        return chunks

    async def _probe_size(self, url: str) -> int | None:
        """HEAD request to discover Content-Length and range support."""
        try:
            async with httpx.AsyncClient(
                follow_redirects=True,
                timeout=httpx.Timeout(10.0),
            ) as client:
                response = await client.head(url)
                if response.status_code != 200:
                    return None
                cl = response.headers.get("content-length")
                accept_ranges = response.headers.get("accept-ranges", "")
                if cl is not None and cl.isdigit() and accept_ranges.lower() == "bytes":
                    return int(cl)
        except Exception:
            pass
        return None

    async def _download_chunk(
        self,
        chunk: DownloadChunk,
        url: str,
        temp_dir: Path,
        on_progress: AsyncProgressCallback | None,
    ) -> None:
        """Download one byte range chunk to a temp file."""
        chunk.mark_downloading()
        part_path = temp_dir / f"chunk_{chunk.index:04d}.part"
        end = chunk.byte_offset + chunk.byte_length - 1
        headers = {"Range": f"bytes={chunk.byte_offset}-{end}"}
        received = 0
        try:
            async with httpx.AsyncClient(
                follow_redirects=True,
                timeout=CHUNK_DOWNLOAD_TIMEOUT,
            ) as client:
                async with client.stream("GET", url, headers=headers) as response:
                    response.raise_for_status()
                    with part_path.open("wb") as fh:
                        async for data in response.aiter_bytes(65536):
                            if self._bandwidth is not None:
                                await self._bandwidth.throttle(chunk.download_id, len(data))
                                self._bandwidth.record_sample(chunk.download_id, len(data))
                            fh.write(data)
                            received += len(data)
                            chunk.apply_progress(received)
                            if on_progress is not None:
                                await on_progress(len(data))
        except Exception as exc:
            chunk.mark_failed(str(exc))
            raise
        chunk.mark_completed()

    def _merge_chunks(
        self,
        chunks: list[DownloadChunk],
        temp_dir: Path,
        destination: Path,
    ) -> None:
        """Write all chunk parts sequentially into the final file."""
        sorted_chunks = sorted(chunks, key=lambda c: c.index)
        partial = destination.with_name(f"{destination.name}.part")
        try:
            with partial.open("wb") as out:
                for chunk in sorted_chunks:
                    part_path = temp_dir / f"chunk_{chunk.index:04d}.part"
                    with part_path.open("rb") as inp:
                        out.write(inp.read())
            partial.replace(destination)
        except Exception:
            partial.unlink(missing_ok=True)
            raise

    async def _single_stream(
        self,
        download_id: str,
        url: str,
        destination: Path,
        on_progress: ProgressCallback | None,
    ) -> int:
        """Fallback: single-stream download when chunking is not viable."""
        partial = destination.with_name(f"{destination.name}.part")
        received = 0
        total: int | None = None
        try:
            async with httpx.AsyncClient(
                follow_redirects=True,
                timeout=CHUNK_DOWNLOAD_TIMEOUT,
            ) as client:
                async with client.stream("GET", url) as response:
                    response.raise_for_status()
                    cl = response.headers.get("content-length")
                    if cl is not None and cl.isdigit():
                        total = int(cl)
                    with partial.open("wb") as fh:
                        async for data in response.aiter_bytes(65536):
                            if self._bandwidth is not None:
                                await self._bandwidth.throttle(download_id, len(data))
                                self._bandwidth.record_sample(download_id, len(data))
                            fh.write(data)
                            received += len(data)
                            if on_progress is not None:
                                on_progress(received, total)
            partial.replace(destination)
        except Exception as exc:
            partial.unlink(missing_ok=True)
            raise ChunkDownloadError(str(exc)) from exc
        return received

    @staticmethod
    def _cleanup_temp(temp_dir: Path) -> None:
        """Remove all temp chunk files."""
        if temp_dir.exists():
            for f in temp_dir.iterdir():
                f.unlink(missing_ok=True)
            try:
                temp_dir.rmdir()
            except OSError:
                pass
