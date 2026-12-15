"""Download queue use cases: enqueue, pause, resume, retry, execute."""

from __future__ import annotations

import asyncio
import time
import uuid
from collections import deque
from collections.abc import Sequence
from typing import TYPE_CHECKING

from my_engine.engine import EngineRequest, ProgressReport, TransferStatus

from atlas_service.domain.downloads import Download, DownloadStatus, suggested_filename
from atlas_service.domain.errors import DownloadStateError
from atlas_service.logging_setup import get_logger

if TYPE_CHECKING:
    from atlas_service.application.settings_service import SettingsService
    from atlas_service.domain.ports import DownloadRepository, EngineGateway

PROGRESS_WRITE_INTERVAL_SECONDS = 0.25
PAUSABLE_STATUSES = frozenset({DownloadStatus.PENDING, DownloadStatus.DOWNLOADING})
logger = get_logger("downloads")


class DownloadService:
    """Coordinates the download lifecycle on top of the repository and engines."""

    def __init__(
        self,
        repository: DownloadRepository,
        engines: EngineGateway,
        settings: SettingsService,
    ) -> None:
        self._repository = repository
        self._engines = engines
        self._settings = settings
        self._pending: deque[str] = deque()
        self._tasks: dict[str, asyncio.Task[None]] = {}

    def list_downloads(self) -> Sequence[Download]:
        return self._repository.list_all()

    def get(self, download_id: str) -> Download:
        return self._repository.get(download_id)

    def enqueue(self, url: str) -> Download:
        """Register a new download and hand it to the scheduler."""
        settings = self._settings.current()
        destination = settings.download_directory / suggested_filename(url)
        download = Download.create(
            download_id=uuid.uuid4().hex,
            url=url,
            destination=destination,
        )
        self._repository.add(download)
        self._pending.append(download.download_id)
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
            self._pending = deque(
                pending_id for pending_id in self._pending if pending_id != download_id
            )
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
        self._pending.append(download_id)
        self._dispatch()
        return self._repository.get(download_id)

    def retry(self, download_id: str) -> Download:
        """Requeue a failed download."""
        download = self._repository.get(download_id)
        if download.status is not DownloadStatus.FAILED:
            raise DownloadStateError(
                f"download '{download_id}' cannot be retried while {download.status}"
            )
        download.mark_pending()
        self._repository.save(download)
        self._pending.append(download_id)
        self._dispatch()
        return self._repository.get(download_id)

    async def restore_pending(self) -> None:
        """Put downloads left pending by a previous run back on the queue."""
        for download in self._repository.list_all():
            if download.status is DownloadStatus.PENDING:
                self._pending.append(download.download_id)
        self._dispatch()

    def _dispatch(self) -> None:
        """Start workers while slots remain, honoring the concurrency setting."""
        limit = self._settings.current().max_concurrent_downloads
        while self._pending and len(self._tasks) < limit:
            download_id = self._pending.popleft()
            if download_id in self._tasks:
                continue
            task = asyncio.ensure_future(self._execute(download_id))
            self._tasks[download_id] = task

            def forget(finished: object, download_id: str = download_id) -> None:
                self._tasks.pop(download_id, None)

            task.add_done_callback(forget)

    async def _execute(self, download_id: str) -> None:
        """Run one download to a terminal state or a pause."""
        download = self._repository.get(download_id)
        settings = self._settings.current()
        try:
            engine = self._engines.select(settings.preferred_engine.value)
        except RuntimeError as error:
            download.mark_failed(str(error))
            self._repository.save(download)
            logger.warning("engine selection failed for %s: %s", download_id, error)
            return
        download.mark_downloading(engine.name)
        self._repository.save(download)
        logger.info("started %s with engine %s", download_id, engine.name)
        request = EngineRequest(
            download_id=download.download_id,
            url=download.url,
            destination=download.destination,
        )
        last_write = time.monotonic()

        def report(progress: ProgressReport) -> None:
            nonlocal last_write
            download.apply_progress(progress.received_bytes, progress.total_bytes)
            now = time.monotonic()
            if now - last_write >= PROGRESS_WRITE_INTERVAL_SECONDS:
                last_write = now
                self._repository.save(download)

        try:
            result = await engine.download(request, report)
        except asyncio.CancelledError:
            download.mark_paused()
            self._repository.save(download)
            raise
        except Exception as error:
            download.mark_failed(str(error))
            self._repository.save(download)
            logger.exception("engine crashed while running %s", download_id)
            return
        if download.status is DownloadStatus.PAUSED:
            return
        if result.status is TransferStatus.COMPLETED:
            download.apply_progress(result.received_bytes, result.total_bytes)
            download.mark_completed()
        else:
            download.mark_failed(result.error or "engine reported an unknown failure")
        self._repository.save(download)
        self._dispatch()
