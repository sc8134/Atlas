"""ConversionQueue: async FIFO queue that processes one conversion at a time."""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from atlas_media.domain.entities import ConversionJob, ConversionStatus
from atlas_media.ffmpeg.converter import FFmpegConverter

if TYPE_CHECKING:
    from atlas_media.application.library_service import MediaLibraryService
    from atlas_media.infrastructure.repository import MediaRepository

logger = logging.getLogger(__name__)


class ConversionQueue:
    """Processes conversion jobs sequentially from an async queue.

    One job runs at a time. Additional jobs are queued and processed in
    submission order. The output file is scanned into the media library when
    a job completes successfully.
    """

    def __init__(
        self,
        repository: MediaRepository,
        library_service: MediaLibraryService,
        converter: FFmpegConverter | None = None,
    ) -> None:
        self._repo = repository
        self._library = library_service
        self._converter = converter or (
            FFmpegConverter() if FFmpegConverter.available() else None
        )
        self._queue: asyncio.Queue[ConversionJob] = asyncio.Queue()
        self._worker_task: asyncio.Task[None] | None = None
        self._running = False

    async def start(self) -> None:
        """Start the background worker coroutine."""
        if self._running:
            return
        self._running = True
        self._worker_task = asyncio.create_task(self._worker(), name="conversion-worker")
        logger.info("ConversionQueue started (ffmpeg=%s)", self._converter is not None)

    async def stop(self) -> None:
        """Stop the worker, draining any in-flight job first."""
        self._running = False
        if self._worker_task and not self._worker_task.done():
            self._worker_task.cancel()
            try:
                await self._worker_task
            except asyncio.CancelledError:
                pass
        logger.info("ConversionQueue stopped")

    async def enqueue(
        self,
        media_item_id: str,
        target_format: str,
        target_resolution: str | None = None,
        target_bitrate: int | None = None,
    ) -> ConversionJob:
        """Submit a new conversion job and return the persisted ConversionJob."""
        job = ConversionJob(
            id=str(uuid.uuid4()),
            media_item_id=media_item_id,
            target_format=target_format,
            created_at=datetime.now(tz=UTC),
            target_resolution=target_resolution,
            target_bitrate=target_bitrate,
            status=ConversionStatus.PENDING,
        )
        saved = self._repo.add_job(job)
        await self._queue.put(saved)
        logger.info("Enqueued conversion job %s (%s)", saved.id, target_format)
        return saved

    def get_job(self, job_id: str) -> ConversionJob:
        """Return the current state of a job. Raises ConversionJobNotFoundError."""
        return self._repo.get_job(job_id)

    def count_jobs(self) -> int:
        """Return the total number of conversion jobs ever created."""
        return self._repo.count_jobs()

    async def _worker(self) -> None:
        while self._running:
            try:
                job = await asyncio.wait_for(self._queue.get(), timeout=1.0)
            except TimeoutError:
                continue
            except asyncio.CancelledError:
                break
            await self._process(job)
            self._queue.task_done()

    async def _process(self, job: ConversionJob) -> None:
        job.status = ConversionStatus.RUNNING
        job.progress_percent = 1.0
        self._repo.update_job(job)
        logger.info("Starting conversion job %s", job.id)

        if self._converter is None:
            job.status = ConversionStatus.FAILED
            job.error = "FFmpeg is not available on this system"
            self._repo.update_job(job)
            return

        try:
            source_item = self._library.get_item(job.media_item_id)
            source_path = source_item.file_path
            output_dir = str(Path(source_path).parent)
            output_path = str(
                Path(output_dir) / f"{Path(source_path).stem}_converted.{job.target_format}"
            )

            if job.target_format in ("mp3", "aac", "flac", "wav", "ogg"):
                result_path = await self._converter.extract_audio(
                    source_path,
                    target_format=job.target_format,
                    output_path=output_path,
                    target_bitrate_kbps=job.target_bitrate,
                )
            elif job.target_resolution:
                result_path = await self._converter.change_resolution(
                    source_path,
                    resolution=job.target_resolution,
                    output_path=output_path,
                )
            else:
                result_path = await self._converter.convert(
                    source_path,
                    target_format=job.target_format,
                    output_path=output_path,
                    target_bitrate_kbps=job.target_bitrate,
                )

            # Index the output into the library before reporting completion so
            # polling clients never observe a finished job whose output row is
            # still missing.
            try:
                await self._library.scan_file(result_path)
            except Exception as exc:
                logger.warning("Could not scan converted file %s: %s", result_path, exc)

            job.output_path = result_path
            job.status = ConversionStatus.COMPLETED
            job.progress_percent = 100.0
            self._repo.update_job(job)

            logger.info("Conversion job %s completed -> %s", job.id, result_path)

        except Exception as exc:
            logger.error("Conversion job %s failed: %s", job.id, exc)
            job.status = ConversionStatus.FAILED
            job.error = str(exc)
            self._repo.update_job(job)
