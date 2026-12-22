"""Restart recovery tests for DownloadService (Sprint A4)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from atlas_service.domain.downloads import Download, DownloadPriority, DownloadStatus

# ---------------------------------------------------------------------------
# Minimal fakes
# ---------------------------------------------------------------------------


def _make_download(download_id: str, status: DownloadStatus) -> Download:
    return Download(
        download_id=download_id,
        url="http://example.com/file.zip",
        destination=Path("/downloads/file.zip"),
        status=status,
        priority=DownloadPriority.NORMAL,
        engine_name="http",
        total_bytes=None,
        received_bytes=0,
        error=None,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
        speed_bytes_per_second=0.0,
        eta_seconds=None,
        checksum_sha256=None,
        checksum_md5=None,
        format_option=None,
    )


class FakeDownloadRepository:
    def __init__(self, downloads: list[Download]) -> None:
        self._downloads: dict[str, Download] = {d.download_id: d for d in downloads}

    def list_all(self) -> list[Download]:
        return list(self._downloads.values())

    def get(self, download_id: str) -> Download:
        return self._downloads[download_id]

    def save(self, download: Download) -> None:
        self._downloads[download.download_id] = download

    def add(self, download: Download) -> None:
        self._downloads[download.download_id] = download

    def delete(self, download_id: str) -> None:
        self._downloads.pop(download_id, None)


def _build_service(downloads: list[Download]) -> Any:
    from atlas_service.application.download_service import DownloadService  # noqa: PLC0415

    mock_engines = MagicMock()
    mock_settings = MagicMock()
    mock_settings.current.return_value = MagicMock(
        max_concurrent_downloads=0,  # prevent actual dispatch in tests
        preferred_engine=MagicMock(value="http"),
        global_speed_limit_bytes=0,
        per_download_speed_limit_bytes=0,
        verify_checksums=False,
    )

    repo = FakeDownloadRepository(downloads)

    svc = DownloadService(
        repository=repo,
        engines=mock_engines,
        settings=mock_settings,
    )
    return svc, repo


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_orphaned_downloading_marked_failed_on_restore() -> None:
    """Downloads stuck in 'downloading' are marked failed by restore_pending()."""
    dl = _make_download("dl-001", DownloadStatus.DOWNLOADING)
    svc, repo = _build_service([dl])

    await svc.restore_pending()

    recovered = repo.get("dl-001")
    assert recovered.status == DownloadStatus.FAILED
    assert "interrupted by restart" in (recovered.error or "")


@pytest.mark.asyncio
async def test_orphaned_analyzing_marked_failed_on_restore() -> None:
    """Downloads stuck in 'analyzing' are also marked failed by restore_pending()."""
    dl = _make_download("dl-002", DownloadStatus.ANALYZING)
    svc, repo = _build_service([dl])

    await svc.restore_pending()

    recovered = repo.get("dl-002")
    assert recovered.status == DownloadStatus.FAILED


@pytest.mark.asyncio
async def test_pending_downloads_re_enqueued_on_restore() -> None:
    """PENDING downloads from before restart are re-enqueued normally."""
    dl = _make_download("dl-004", DownloadStatus.PENDING)
    svc, repo = _build_service([dl])

    await svc.restore_pending()

    # The download should still be PENDING (not modified by restore_pending itself).
    recovered = repo.get("dl-004")
    assert recovered.status == DownloadStatus.PENDING
    # And it should appear in the pending queue (max_concurrent=0 prevents dispatch).
    assert any(item[2] == "dl-004" for item in svc._pending)


@pytest.mark.asyncio
async def test_completed_downloads_untouched_on_restore() -> None:
    """COMPLETED downloads must not be re-queued or modified."""
    dl = _make_download("dl-005", DownloadStatus.COMPLETED)
    svc, repo = _build_service([dl])

    await svc.restore_pending()

    recovered = repo.get("dl-005")
    assert recovered.status == DownloadStatus.COMPLETED


@pytest.mark.asyncio
async def test_multiple_orphaned_statuses_handled() -> None:
    """Both DOWNLOADING and ANALYZING orphans are cleaned up in one restore."""
    dl1 = _make_download("dl-010", DownloadStatus.DOWNLOADING)
    dl2 = _make_download("dl-011", DownloadStatus.ANALYZING)
    dl3 = _make_download("dl-012", DownloadStatus.PENDING)
    svc, repo = _build_service([dl1, dl2, dl3])

    await svc.restore_pending()

    assert repo.get("dl-010").status == DownloadStatus.FAILED
    assert repo.get("dl-011").status == DownloadStatus.FAILED
    assert repo.get("dl-012").status == DownloadStatus.PENDING
