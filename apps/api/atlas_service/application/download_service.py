"""Download queue use cases: enqueue, pause, resume, cancel, retry, execute."""

from __future__ import annotations

import asyncio
import heapq
import time
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from my_engine.engine import EngineRequest, ProgressReport, TransferStatus

from atlas_service.domain.downloads import (
    Download,
    DownloadPriority,
    DownloadStatus,
    suggested_filename,
)
from atlas_service.domain.errors import DownloadStateError
from atlas_service.domain.storage import destination_in
from atlas_service.logging_setup import get_logger

if TYPE_CHECKING:
    from atlas_service.application.settings_service import SettingsService
    from atlas_service.domain.ports import DownloadRepository, EngineGateway
    from atlas_service.infrastructure.bandwidth_manager import BandwidthManager
    from atlas_service.infrastructure.retry_manager import RetryManager
    from atlas_service.infrastructure.storage_manager import StorageManager
    from atlas_service.infrastructure.verification_manager import VerificationManager

PROGRESS_WRITE_INTERVAL_SECONDS = 0.25
PAUSABLE_STATUSES = frozenset({DownloadStatus.PENDING, DownloadStatus.DOWNLOADING})

PRIORITY_ORDER: dict[DownloadPriority, int] = {
    DownloadPriority.CRITICAL: 0,
    DownloadPriority.HIGH: 1,
    DownloadPriority.NORMAL: 2,
    DownloadPriority.LOW: 3,
}

logger = get_logger("downloads")


@dataclass(frozen=True, slots=True)
class QueueMetrics:
    """Live snapshot of queue health statistics."""

    active_workers: int
    queued_items: int
    average_wait_seconds: float


class DownloadService:
    """Coordinates the download lifecycle on top of the repository and engines."""

    def __init__(
        self,
        repository: DownloadRepository,
        engines: EngineGateway,
        settings: SettingsService,
        bandwidth_manager: BandwidthManager | None = None,
        retry_manager: RetryManager | None = None,
        storage_manager: StorageManager | None = None,
        verification_manager: VerificationManager | None = None,
    ) -> None:
        self._repository = repository
        self._engines = engines
        self._settings = settings
        self._bandwidth = bandwidth_manager
        self._retry = retry_manager
        self._storage = storage_manager
        self._verification = verification_manager
        self._pending: list[tuple[int, int, str]] = []
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._counter = 0
        self._progress: dict[str, dict[str, object]] = {}
        self._enqueue_times: dict[str, float] = {}
        self._completed_wait_times: list[float] = []

    def get_metrics(self) -> QueueMetrics:
        """Return a live snapshot of queue metrics."""
        recent = self._completed_wait_times[-100:] if self._completed_wait_times else []
        avg_wait = sum(recent) / len(recent) if recent else 0.0
        return QueueMetrics(
            active_workers=len(self._tasks),
            queued_items=len(self._pending),
            average_wait_seconds=avg_wait,
        )

    def pause_all(self) -> int:
        """Pause every active or pending download. Returns count affected."""
        affected = 0
        for download in self._repository.list_all():
            if download.status in PAUSABLE_STATUSES:
                try:
                    self.pause(download.download_id)
                    affected += 1
                except DownloadStateError:
                    pass
        return affected

    def resume_all(self) -> int:
        """Resume every paused download. Returns count affected."""
        affected = 0
        for download in self._repository.list_all():
            if download.status is DownloadStatus.PAUSED:
                try:
                    self.resume(download.download_id)
                    affected += 1
                except DownloadStateError:
                    pass
        return affected

    def clear_queue(self) -> int:
        """Cancel every pending download (not downloading). Returns count affected."""
        affected = 0
        for download in self._repository.list_all():
            if download.status is DownloadStatus.PENDING:
                try:
                    self.cancel(download.download_id)
                    affected += 1
                except DownloadStateError:
                    pass
        return affected

    def list_downloads(self, status: str | None = None) -> Sequence[Download]:
        all_downloads = self._repository.list_all()
        if status is not None:
            return [d for d in all_downloads if d.status.value == status]
        return all_downloads

    def get(self, download_id: str) -> Download:
        return self._repository.get(download_id)

    def get_progress(self, download_id: str) -> dict[str, object]:
        """Return live progress for an active download."""
        download = self._repository.get(download_id)
        base: dict[str, object] = {
            "download_id": download_id,
            "status": download.status.value,
            "received_bytes": download.received_bytes,
            "total_bytes": download.total_bytes,
            "speed_bytes_per_second": download.speed_bytes_per_second,
            "eta_seconds": download.eta_seconds,
        }
        if self._bandwidth is not None:
            base["speed_bytes_per_second"] = self._bandwidth.current_speed(download_id)
        return base

    def enqueue(
        self,
        url: str,
        priority: DownloadPriority = DownloadPriority.NORMAL,
        format_option: str | None = None,
    ) -> Download:
        """Register a new download and add it to the priority queue."""
        settings = self._settings.current()
        filename = suggested_filename(url)
        base_dir = settings.download_directory
        if settings.organize_by_category:
            destination = destination_in(base_dir, filename)
        else:
            destination = base_dir / filename

        download = Download.create(
            download_id=uuid.uuid4().hex,
            url=url,
            destination=destination,
            priority=priority,
            format_option=format_option,
        )
        self._repository.add(download)
        self._enqueue_id(download.download_id, priority)
        self._enqueue_times[download.download_id] = time.monotonic()
        if self._bandwidth is not None:
            self._bandwidth.register_download(download.download_id)
        self._dispatch()
        logger.info("queued download %s for %s", download.download_id, url)
        return download

    def pause(self, download_id: str) -> Download:
        """Stop an active or waiting transfer and keep it resumable."""
        download = self._repository.get(download_id)
        if download.status not in PAUSABLE_STATUSES:
            raise DownloadStateError(
                f"download '{download_id}' cannot be paused while {download.status}"
            )
        task = self._tasks.get(download_id)
        if task is None:
            self._remove_from_queue(download_id)
            download.mark_paused()
            self._repository.save(download)
        else:
            task.cancel()
        return self._repository.get(download_id)

    def resume(self, download_id: str) -> Download:
        """Move a paused download back into the pending queue."""
        download = self._repository.get(download_id)
        if download.status is not DownloadStatus.PAUSED:
            raise DownloadStateError(
                f"download '{download_id}' cannot be resumed while {download.status}"
            )
        download.mark_pending()
        self._repository.save(download)
        self._enqueue_id(download.download_id, download.priority)
        self._dispatch()
        return self._repository.get(download_id)

    def cancel(self, download_id: str) -> Download:
        """Cancel a download in any non-terminal state."""
        download = self._repository.get(download_id)
        terminal = {DownloadStatus.COMPLETED, DownloadStatus.ARCHIVED}
        if download.status in terminal:
            raise DownloadStateError(
                f"download '{download_id}' cannot be cancelled while {download.status}"
            )
        task = self._tasks.get(download_id)
        if task is not None:
            task.cancel()
        else:
            self._remove_from_queue(download_id)
            download.mark_failed("cancelled by user")
            self._repository.save(download)
        if self._bandwidth is not None:
            self._bandwidth.remove_download(download_id)
        if self._storage is not None:
            download_fresh = self._repository.get(download_id)
            self._storage.cleanup_partial(download_fresh.destination)
        return self._repository.get(download_id)

    def retry(self, download_id: str) -> Download:
        """Requeue a failed download, resetting its retry counter."""
        download = self._repository.get(download_id)
        if download.status is not DownloadStatus.FAILED:
            raise DownloadStateError(
                f"download '{download_id}' cannot be retried while {download.status}"
            )
        if self._retry is not None:
            self._retry.reset(download_id)
        download.mark_pending()
        self._repository.save(download)
        self._enqueue_id(download.download_id, download.priority)
        if self._bandwidth is not None:
            self._bandwidth.register_download(download_id)
        self._dispatch()
        return self._repository.get(download_id)

    def remove(self, download_id: str) -> None:
        """Delete a download record permanently.

        If the download is still active (pending, downloading, analyzing, paused),
        it is cancelled first so the engine stops before the row is deleted.
        """
        download = self._repository.get(download_id)
        active_statuses = {
            DownloadStatus.PENDING,
            DownloadStatus.DOWNLOADING,
            DownloadStatus.ANALYZING,
            DownloadStatus.PAUSED,
        }
        if download.status in active_statuses:
            try:
                self.cancel(download_id)
            except Exception:
                pass
        self._repository.delete(download_id)
        logger.info("download %s removed by user", download_id)

    def reorder(self, download_id: str, priority: DownloadPriority) -> Download:
        """Change the priority of a pending download."""
        download = self._repository.get(download_id)
        if download.status is not DownloadStatus.PENDING:
            raise DownloadStateError(
                f"download '{download_id}' cannot be reordered while {download.status}"
            )
        download.priority = priority
        self._repository.save(download)
        self._remove_from_queue(download_id)
        self._enqueue_id(download_id, priority)
        return self._repository.get(download_id)

    async def restore_pending(self) -> None:
        """Put downloads left pending by a previous run back on the queue."""
        for download in self._repository.list_all():
            if download.status is DownloadStatus.PENDING:
                self._enqueue_id(download.download_id, download.priority)
                if self._bandwidth is not None:
                    self._bandwidth.register_download(download.download_id)
        self._dispatch()

    def _enqueue_id(self, download_id: str, priority: DownloadPriority) -> None:
        order: int = PRIORITY_ORDER.get(priority, 2)
        self._counter += 1
        item: tuple[int, int, str] = (order, self._counter, download_id)
        heapq.heappush(self._pending, item)

    def _remove_from_queue(self, download_id: str) -> None:
        self._pending = [
            item for item in self._pending if item[2] != download_id
        ]
        heapq.heapify(self._pending)

    def _dispatch(self) -> None:
        """Start workers while slots remain, honouring the concurrency setting."""
        limit = self._settings.current().max_concurrent_downloads
        while self._pending and len(self._tasks) < limit:
            _, _, download_id = heapq.heappop(self._pending)
            if download_id in self._tasks:
                continue
            task = asyncio.ensure_future(self._execute(download_id))
            self._tasks[download_id] = task

            def forget(finished: object, download_id: str = download_id) -> None:
                self._tasks.pop(download_id, None)

            task.add_done_callback(forget)

    async def _execute(self, download_id: str) -> None:
        """Run one download to a terminal state or a pause."""
        enqueue_time = self._enqueue_times.pop(download_id, None)
        if enqueue_time is not None:
            wait = time.monotonic() - enqueue_time
            self._completed_wait_times.append(wait)
            if len(self._completed_wait_times) > 1000:
                self._completed_wait_times = self._completed_wait_times[-1000:]
        download = self._repository.get(download_id)
        settings = self._settings.current()
        try:
            engine = self._engines.select(settings.preferred_engine.value, download.url)
        except RuntimeError as error:
            download.mark_failed(str(error))
            self._repository.save(download)
            logger.warning("engine selection failed for %s: %s", download_id, error)
            if self._bandwidth is not None:
                self._bandwidth.remove_download(download_id)
            return

        download.mark_downloading(engine.name)
        self._repository.save(download)
        logger.info("started %s with engine %s", download_id, engine.name)

        # For media URLs resolve the real title now so the filename shown in
        # the UI is human readable before the download completes.
        if engine.name == "yt-dlp":
            try:
                import re as _re

                from my_engine.ytdlp_engine import _extract_title
                real_title = await asyncio.to_thread(_extract_title, download.url)
                if real_title:
                    safe = _re.sub(r'[\\/*?:"<>|]', "_", real_title)[:180]
                    new_dest = download.destination.parent / safe
                    download.destination = new_dest
                    self._repository.save(download)
                    logger.info("resolved title for %s: %s", download_id, real_title)
            except Exception:
                logger.debug("title extraction failed for %s, using URL name", download_id)

        request = EngineRequest(
            download_id=download.download_id,
            url=download.url,
            destination=download.destination,
            format_option=download.format_option,
        )
        last_write = time.monotonic()
        loop = asyncio.get_event_loop()

        def report(progress: ProgressReport) -> None:
            nonlocal last_write
            speed = 0.0
            if self._bandwidth is not None:
                self._bandwidth.record_sample(download_id, progress.received_bytes)
                speed = self._bandwidth.current_speed(download_id)
            download.apply_progress(progress.received_bytes, progress.total_bytes, speed)
            now = time.monotonic()
            if now - last_write >= PROGRESS_WRITE_INTERVAL_SECONDS:
                last_write = now
                # schedule the DB write back on the event loop so it runs on
                # the correct thread and does not race with the SQLAlchemy session
                loop.call_soon_threadsafe(self._repository.save, download)

        try:
            result = await engine.download(request, report)
        except asyncio.CancelledError:
            download.mark_paused()
            self._repository.save(download)
            if self._bandwidth is not None:
                self._bandwidth.remove_download(download_id)
            raise
        except Exception as error:
            error_str = str(error)
            should_retry = (
                self._retry is not None
                and self._retry.should_retry(download_id, error_str)
            )
            if should_retry and self._retry is not None:
                self._retry.record_failure(download_id, error_str)
                download.mark_pending()
                self._repository.save(download)
                await self._retry.wait_before_retry(download_id)
                self._enqueue_id(download_id, download.priority)
                self._dispatch()
            else:
                download.mark_failed(error_str)
                self._repository.save(download)
                logger.exception("engine crashed while running %s", download_id)
            if self._bandwidth is not None:
                self._bandwidth.remove_download(download_id)
            return

        if download.status is DownloadStatus.PAUSED:
            if self._bandwidth is not None:
                self._bandwidth.remove_download(download_id)
            return

        if result.status is TransferStatus.COMPLETED:
            download.apply_progress(result.received_bytes, result.total_bytes)

            # Use the actual output path the engine wrote (yt-dlp may choose a
            # different extension than the requested destination).
            actual_dest = result.destination or download.destination
            if actual_dest != download.destination:
                download.destination = actual_dest

            if self._verification is not None and settings.verify_checksums:
                try:
                    await self._verification.verify_async(
                        actual_dest,
                        expected_sha256=download.checksum_sha256,
                        expected_md5=download.checksum_md5,
                        expected_size=result.total_bytes,
                    )
                except Exception as verr:
                    download.mark_failed(f"verification failed: {verr}")
                    self._repository.save(download)
                    if self._bandwidth is not None:
                        self._bandwidth.remove_download(download_id)
                    self._dispatch()
                    return

            download.mark_completed()
        else:
            error_str = result.error or "engine reported an unknown failure"
            should_retry = (
                self._retry is not None
                and self._retry.should_retry(download_id, error_str)
            )
            if should_retry and self._retry is not None:
                self._retry.record_failure(download_id, error_str)
                download.mark_pending()
                self._repository.save(download)
                await self._retry.wait_before_retry(download_id)
                self._enqueue_id(download_id, download.priority)
                if self._bandwidth is not None:
                    self._bandwidth.remove_download(download_id)
                self._dispatch()
                return
            download.mark_failed(error_str)

        self._repository.save(download)
        if self._bandwidth is not None:
            self._bandwidth.remove_download(download_id)
        self._dispatch()
