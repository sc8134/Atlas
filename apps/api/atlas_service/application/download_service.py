"""Download queue use cases: enqueue, pause, resume, cancel, retry, execute."""

from __future__ import annotations

import asyncio
import heapq
import shutil
import time
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from my_engine.engine import EngineRequest, ProgressReport, TransferStatus

from atlas_service.domain.downloads import (
    Download,
    DownloadPriority,
    DownloadStatus,
    suggested_filename,
)
from atlas_service.domain.errors import DiskSpaceError, DownloadStateError
from atlas_service.domain.storage import destination_in
from atlas_service.infrastructure.chunk_manager import ChunkDownloadError
from atlas_service.logging_setup import get_logger

if TYPE_CHECKING:
    from atlas_agents.bus.message_bus import MessageBus
    from sqlalchemy.orm import Session, sessionmaker

    from atlas_service.application.settings_service import SettingsService
    from atlas_service.domain.ports import DownloadRepository, EngineGateway
    from atlas_service.infrastructure.bandwidth_manager import BandwidthManager
    from atlas_service.infrastructure.chunk_manager import ChunkManager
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
    """Coordinates the download lifecycle on top of the repository and engines.

    The service is the single publisher of ``event.download.*`` bus messages so
    that the Verification and Media agents observe every completed transfer,
    regardless of whether it was created over HTTP, from the UI, or by the AI
    chat pipeline.
    """

    def __init__(
        self,
        repository: DownloadRepository,
        engines: EngineGateway,
        settings: SettingsService,
        bandwidth_manager: BandwidthManager | None = None,
        retry_manager: RetryManager | None = None,
        storage_manager: StorageManager | None = None,
        verification_manager: VerificationManager | None = None,
        bus: MessageBus | None = None,
        chunk_manager: ChunkManager | None = None,
        session_factory: sessionmaker[Session] | None = None,
    ) -> None:
        self._repository = repository
        self._engines = engines
        self._settings = settings
        self._bandwidth = bandwidth_manager
        self._retry = retry_manager
        self._storage = storage_manager
        self._verification = verification_manager
        self._bus = bus
        self._chunks = chunk_manager
        self._session_factory = session_factory
        self._pending: list[tuple[int, int, str]] = []
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._counter = 0
        self._enqueue_times: dict[str, float] = {}
        self._completed_wait_times: list[float] = []
        self._correlations: dict[str, str] = {}
        self._engine_hints: dict[str, str | None] = {}
        self._cancelled: set[str] = set()
        self._completed_ids: set[str] = set()

    @property
    def session_factory(self) -> sessionmaker[Session] | None:
        """Session factory used for analytics/history persistence, when wired."""
        return self._session_factory

    # ------------------------------------------------------------------
    # Bus event publishing
    # ------------------------------------------------------------------

    async def _publish(
        self,
        topic: str,
        download: Download,
        extra: dict[str, Any] | None = None,
    ) -> None:
        """Emit one lifecycle event; bus failures never break the transfer."""
        if self._bus is None:
            return
        payload: dict[str, Any] = {
            "download_id": download.download_id,
            "url": download.url,
            "filename": download.filename,
            "destination": str(download.destination),
            "engine": download.engine_name,
            "correlation_id": self._correlations.get(
                download.download_id, download.download_id
            ),
        }
        if extra:
            payload.update(extra)
        try:

            await self._bus.publish(
                topic,
                payload,
                source_agent="download.service",
                correlation_id=payload["correlation_id"],
            )
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning("bus publish failed for %s: %s", download.download_id, exc)

    def _remember_correlation(self, download_id: str, correlation_id: str | None) -> None:
        if correlation_id:
            self._correlations[download_id] = correlation_id

    # ------------------------------------------------------------------
    # Queue metrics and bulk controls
    # ------------------------------------------------------------------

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

    def cancel_all(self) -> int:
        """Cancel every download in a non-terminal state. Returns count affected."""
        terminal = {DownloadStatus.COMPLETED, DownloadStatus.ARCHIVED}
        affected = 0
        for download in self._repository.list_all():
            if download.status in terminal:
                continue
            try:
                self.cancel(download.download_id)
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
        correlation_id: str | None = None,
        engine_hint: str | None = None,
    ) -> Download:
        """Register a new download and add it to the priority queue."""
        settings = self._settings.current()
        filename = suggested_filename(url)
        base_dir = settings.download_directory
        if settings.organize_by_category:
            candidate = destination_in(base_dir, filename)
        else:
            candidate = base_dir / filename
        # Collision-safe: a second download of the same URL gets its own file
        # instead of overwriting (or, on cancel, deleting) an earlier one.
        if self._storage is not None:
            destination = self._storage.resolve_unique(candidate)
        else:
            destination = candidate

        download = Download.create(
            download_id=uuid.uuid4().hex,
            url=url,
            destination=destination,
            priority=priority,
            format_option=format_option,
        )

        # Disk space guard: refuse to enqueue when the destination volume has
        # less than 10% headroom above a 500 MB estimate (adjusted later when
        # the actual size is known from the engine).
        estimated_size = 500 * 1024 * 1024  # 500 MB fallback estimate
        try:
            free = shutil.disk_usage(destination.parent).free
            if free < estimated_size * 1.1:
                raise DiskSpaceError(
                    f"Not enough free disk space to start download. "
                    f"Need ~{estimated_size // (1024 * 1024)} MB, "
                    f"only {free // (1024 * 1024)} MB available on "
                    f"{destination.parent}."
                )
        except DiskSpaceError:
            raise
        except Exception:
            pass  # disk_usage can fail on unusual paths; don't block the download

        self._repository.add(download)
        self._remember_correlation(download.download_id, correlation_id)
        self._engine_hints[download.download_id] = engine_hint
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
            self._cancelled.add(download_id)
            task.cancel()
        else:
            self._remove_from_queue(download_id)
            download.mark_failed("cancelled by user")
            self._repository.save(download)
        if self._bandwidth is not None:
            self._bandwidth.remove_download(download_id)
        if self._storage is not None:
            download_fresh = self._repository.get(download_id)
            # The destination is unique per attempt (resolve_unique at enqueue),
            # so removing it here can never delete an earlier completed file.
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
        self._correlations.pop(download_id, None)
        self._engine_hints.pop(download_id, None)
        self._cancelled.discard(download_id)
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
        """Put downloads left pending by a previous run back on the queue.

        Also marks any download still in 'downloading' or 'analyzing' state as
        'failed' (interrupted by restart). If the download has retries remaining
        it is immediately re-queued by setting status back to 'pending'.
        """
        interrupted_statuses = {DownloadStatus.DOWNLOADING, DownloadStatus.ANALYZING}
        for download in self._repository.list_all():
            if download.status in interrupted_statuses:
                retries_remaining = getattr(download, "retries_remaining", 0) or 0
                if retries_remaining > 0 and self._retry is not None:
                    # Re-queue: treat as a fresh pending attempt.
                    download.mark_pending()
                    self._repository.save(download)
                    self._enqueue_id(download.download_id, download.priority)
                    if self._bandwidth is not None:
                        self._bandwidth.register_download(download.download_id)
                    logger.info(
                        "re-queued interrupted download %s (retries_remaining=%d)",
                        download.download_id,
                        retries_remaining,
                    )
                else:
                    download.mark_failed("interrupted by restart")
                    self._repository.save(download)
                    logger.info(
                        "marked interrupted download %s as failed (interrupted by restart)",
                        download.download_id,
                    )
            elif download.status is DownloadStatus.PENDING:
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

    # ------------------------------------------------------------------
    # Execution
    # ------------------------------------------------------------------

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
        preference = self._engine_hints.get(download_id) or settings.preferred_engine.value
        try:
            engine = self._engines.select(preference, download.url)
        except RuntimeError as error:
            download.mark_failed(str(error))
            self._repository.save(download)
            logger.warning("engine selection failed for %s: %s", download_id, error)
            await self._publish(
                "event.download.failed", download, {"error": str(error)}
            )
            if self._bandwidth is not None:
                self._bandwidth.remove_download(download_id)
            return

        download.mark_downloading(engine.name)
        self._repository.save(download)
        self._cancelled.discard(download_id)
        logger.info("started %s with engine %s", download_id, engine.name)
        await self._publish("event.download.started", download)

        request = EngineRequest(
            download_id=download.download_id,
            url=download.url,
            destination=download.destination,
            format_option=download.format_option,
        )
        last_write = time.monotonic()
        loop = asyncio.get_event_loop()

        def apply_progress(received_bytes: int, total_bytes: int | None) -> None:
            nonlocal last_write
            speed = 0.0
            if self._bandwidth is not None:
                self._bandwidth.record_sample(download_id, received_bytes)
                speed = self._bandwidth.current_speed(download_id)
            download.apply_progress(received_bytes, total_bytes, speed)
            now = time.monotonic()
            if now - last_write >= PROGRESS_WRITE_INTERVAL_SECONDS:
                last_write = now
                loop.call_soon_threadsafe(self._repository.save, download)

        def report(progress: ProgressReport) -> None:
            apply_progress(progress.received_bytes, progress.total_bytes)

        result = None
        if engine.name == "http" and self._chunks is not None:
            result = await self._run_chunked(download, request, apply_progress)

        if result is None:
            try:
                result = await engine.download(request, report)
            except asyncio.CancelledError:
                if download_id in self._cancelled:
                    download.mark_failed("cancelled by user")
                    self._repository.save(download)
                    self._cancelled.discard(download_id)
                    if self._storage is not None:
                        self._storage.cleanup_partial(download.destination)
                    if self._bandwidth is not None:
                        self._bandwidth.remove_download(download_id)
                    await self._publish(
                        "event.download.failed",
                        download,
                        {"error": "cancelled by user"},
                    )
                    raise
                download.mark_paused()
                self._repository.save(download)
                if self._bandwidth is not None:
                    self._bandwidth.remove_download(download_id)
                raise
            except Exception as error:
                await self._handle_engine_failure(download, str(error))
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
                    await self._publish(
                        "event.download.failed",
                        download,
                        {"error": f"verification failed: {verr}"},
                    )
                    if self._bandwidth is not None:
                        self._bandwidth.remove_download(download_id)
                    self._dispatch()
                    return

            download.mark_completed()
        else:
            error_str = result.error or "engine reported an unknown failure"
            retried = await self._maybe_retry(download, error_str)
            if not retried:
                download.mark_failed(error_str)

        self._repository.save(download)
        self._persist_bandwidth_sample(download)
        if self._bandwidth is not None:
            self._bandwidth.remove_download(download_id)
        if download.status is DownloadStatus.COMPLETED:
            if download.download_id not in self._completed_ids:
                self._completed_ids.add(download.download_id)
                await self._publish(
                    "event.download.completed",
                    download,
                    {
                        "received_bytes": download.received_bytes,
                        "total_bytes": download.total_bytes,
                    },
                )
            else:
                logger.debug(
                    "skipping duplicate event.download.completed for %s",
                    download.download_id,
                )
        elif download.status is DownloadStatus.FAILED:
            await self._publish(
                "event.download.failed", download, {"error": download.error or ""}
            )
        self._dispatch()

    async def _run_chunked(
        self,
        download: Download,
        request: EngineRequest,
        on_progress: Any,
    ) -> Any:
        """Run the parallel-chunk transfer path for plain HTTP downloads.

        Falls back to the engine itself when chunking fails for any reason
        (no range support, connection trouble, and so on).
        """
        assert self._chunks is not None
        try:
            received = await self._chunks.download(
                download.download_id,
                download.url,
                download.destination,
                on_progress=on_progress,
            )
        except ChunkDownloadError as exc:
            logger.warning(
                "chunked transfer failed for %s, falling back to the engine: %s",
                download.download_id,
                exc,
            )
            return None
        from my_engine.engine import EngineResult
        from my_engine.engine import TransferStatus as _TS

        total = download.destination.stat().st_size if download.destination.exists() else received
        return EngineResult(
            status=_TS.COMPLETED,
            received_bytes=received,
            total_bytes=total or None,
            destination=download.destination,
        )

    async def _handle_engine_failure(self, download: Download, error: str) -> None:
        """Record an engine crash, retry when eligible, and publish the failure."""
        download_id = download.download_id
        retried = await self._maybe_retry(download, error)
        if not retried:
            download.mark_failed(error)
        self._repository.save(download)
        self._persist_bandwidth_sample(download)
        if self._bandwidth is not None:
            self._bandwidth.remove_download(download_id)
        if download.status is DownloadStatus.FAILED:
            logger.exception("engine crashed while running %s", download_id)
            await self._publish(
                "event.download.failed", download, {"error": download.error or ""}
            )
        self._dispatch()

    async def _maybe_retry(self, download: Download, error: str) -> bool:
        """Requeue the download when the failure qualifies for a retry."""
        download_id = download.download_id
        should_retry = (
            self._retry is not None
            and self._retry.should_retry(download_id, error)
        )
        if not (should_retry and self._retry is not None):
            return False
        self._retry.record_failure(download_id, error)
        download.mark_pending()
        self._repository.save(download)
        await self._retry.wait_before_retry(download_id)
        self._enqueue_id(download_id, download.priority)
        self._dispatch()
        return True

    def _persist_bandwidth_sample(self, download: Download) -> None:
        """Store one final bandwidth sample row for analytics history."""
        if self._session_factory is None:
            return
        try:
            from atlas_service.infrastructure.models import BandwidthSampleRow

            with self._session_factory() as session:
                session.add(
                    BandwidthSampleRow(
                        id=uuid.uuid4().hex,
                        download_id=download.download_id,
                        bytes_per_second=download.speed_bytes_per_second,
                        sampled_at=download.updated_at,
                    )
                )
                session.commit()
        except Exception as exc:  # pragma: no cover - defensive
            logger.debug("bandwidth sample persist failed for %s: %s", download.download_id, exc)
