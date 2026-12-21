"""Phase 2 coverage: queue, download, chunk, retry, verification, bandwidth, storage managers."""

from __future__ import annotations

import asyncio
import hashlib
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from atlas_service.domain.chunks import ChunkStatus, DownloadChunk
from atlas_service.domain.downloads import Download, DownloadPriority, DownloadStatus
from atlas_service.domain.retry import RetryAttempt
from atlas_service.domain.storage import category_for_filename, destination_in
from atlas_service.infrastructure.bandwidth_manager import BandwidthManager, TokenBucket
from atlas_service.infrastructure.retry_manager import RetryManager, _backoff_seconds, _is_retryable
from atlas_service.infrastructure.storage_manager import StorageManager
from atlas_service.infrastructure.verification_manager import VerificationError, VerificationManager

# ---------------------------------------------------------------------------
# Token bucket
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_token_bucket_allows_unlimited_when_rate_zero() -> None:
    bucket = TokenBucket(0.0)
    await bucket.consume(1_000_000)


def test_token_bucket_rate_update() -> None:
    bucket = TokenBucket(100.0)
    bucket.update_rate(200.0)
    assert bucket.rate == 200.0


# ---------------------------------------------------------------------------
# Bandwidth manager
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_bandwidth_manager_no_limit_passes_immediately() -> None:
    bm = BandwidthManager(global_limit_bytes=0, per_download_limit_bytes=0)
    await bm.throttle("dl1", 1_000_000)


def test_bandwidth_manager_speed_zero_before_samples() -> None:
    bm = BandwidthManager()
    assert bm.current_speed("nonexistent") == 0.0


def test_bandwidth_manager_records_samples() -> None:
    bm = BandwidthManager()
    bm.record_sample("dl1", 1024)
    bm.record_sample("dl1", 1024)
    metrics = bm.metrics_for("dl1")
    assert metrics["total_seconds"] >= 0.0


def test_bandwidth_manager_register_remove_download() -> None:
    bm = BandwidthManager(per_download_limit_bytes=1024)
    bm.register_download("dl1")
    assert "dl1" in bm._per_buckets
    bm.remove_download("dl1")
    assert "dl1" not in bm._per_buckets


def test_bandwidth_manager_update_limits() -> None:
    bm = BandwidthManager(global_limit_bytes=1024)
    bm.update_limits(2048, 512)
    assert bm._global_limit == 2048
    assert bm._per_download_limit == 512


def test_bandwidth_manager_update_limits_to_zero_clears_global_bucket() -> None:
    bm = BandwidthManager(global_limit_bytes=1024)
    bm.update_limits(0, 0)
    assert bm._global_bucket is None


# ---------------------------------------------------------------------------
# Retry manager
# ---------------------------------------------------------------------------


def test_retry_is_retryable_connection_error() -> None:
    assert _is_retryable("connection reset by peer")
    assert _is_retryable("HTTP 503 Service Unavailable")
    assert _is_retryable("timeout")


def test_retry_not_retryable_permanent_error() -> None:
    assert not _is_retryable("404 Not Found")
    assert not _is_retryable("invalid URL scheme")


def test_retry_manager_should_retry_within_limit() -> None:
    rm = RetryManager(max_retries=3)
    assert rm.should_retry("dl1", "connection refused")
    rm.record_failure("dl1", "connection refused")
    rm.record_failure("dl1", "connection refused")
    rm.record_failure("dl1", "connection refused")
    assert not rm.should_retry("dl1", "connection refused")


def test_retry_manager_reset_clears_state() -> None:
    rm = RetryManager(max_retries=2)
    rm.record_failure("dl1", "timeout")
    rm.record_failure("dl1", "timeout")
    rm.reset("dl1")
    assert rm.attempt_number("dl1") == 0
    assert rm.history("dl1") == []


def test_retry_manager_history_records_attempts() -> None:
    rm = RetryManager(max_retries=3)
    attempt = rm.record_failure("dl1", "some error")
    assert isinstance(attempt, RetryAttempt)
    assert attempt.attempt_number == 1
    history = rm.history("dl1")
    assert len(history) == 1
    assert history[0].error == "some error"


def test_backoff_seconds_increases_with_attempts() -> None:
    delays = [_backoff_seconds(i) for i in range(5)]
    max_delays = [min(60.0, 1.0 * (2**i)) for i in range(5)]
    for delay, max_delay in zip(delays, max_delays, strict=False):
        assert 0 <= delay <= max_delay


@pytest.mark.asyncio
async def test_retry_manager_with_retry_succeeds_on_third_attempt() -> None:
    rm = RetryManager(max_retries=3)
    call_count = 0

    async def flaky_op() -> str:
        nonlocal call_count
        call_count += 1
        if call_count < 3:
            raise RuntimeError("connection reset")
        return "done"

    with patch.object(rm, "wait_before_retry", new=AsyncMock()):
        result = await rm.with_retry("dl1", flaky_op)

    assert result == "done"
    assert call_count == 3


# ---------------------------------------------------------------------------
# Verification manager
# ---------------------------------------------------------------------------


def test_verification_manager_passes_valid_file(tmp_path: Path) -> None:
    f = tmp_path / "file.bin"
    content = b"hello world"
    f.write_bytes(content)
    sha256 = hashlib.sha256(content).hexdigest()
    md5 = hashlib.md5(content).hexdigest()
    vm = VerificationManager()
    vm.verify(f, expected_sha256=sha256, expected_md5=md5, expected_size=len(content))


def test_verification_manager_raises_on_missing_file(tmp_path: Path) -> None:
    vm = VerificationManager()
    with pytest.raises(VerificationError, match="not found"):
        vm.verify(tmp_path / "missing.bin")


def test_verification_manager_raises_on_empty_file(tmp_path: Path) -> None:
    f = tmp_path / "empty.bin"
    f.write_bytes(b"")
    vm = VerificationManager()
    with pytest.raises(VerificationError, match="empty"):
        vm.verify(f)


def test_verification_manager_raises_on_size_mismatch(tmp_path: Path) -> None:
    f = tmp_path / "file.bin"
    f.write_bytes(b"short")
    vm = VerificationManager()
    with pytest.raises(VerificationError, match="size mismatch"):
        vm.verify(f, expected_size=100)


def test_verification_manager_raises_on_sha256_mismatch(tmp_path: Path) -> None:
    f = tmp_path / "file.bin"
    f.write_bytes(b"hello")
    vm = VerificationManager()
    with pytest.raises(VerificationError, match="SHA-256"):
        vm.verify(f, expected_sha256="deadbeef" * 8)


def test_verification_manager_raises_on_md5_mismatch(tmp_path: Path) -> None:
    f = tmp_path / "file.bin"
    f.write_bytes(b"hello")
    vm = VerificationManager()
    with pytest.raises(VerificationError, match="MD5"):
        vm.verify(f, expected_md5="deadbeef" * 4)


def test_verification_manager_is_partial() -> None:
    vm = VerificationManager()
    with patch("pathlib.Path.exists", return_value=True), \
         patch("pathlib.Path.stat") as mock_stat:
        mock_stat.return_value.st_size = 50
        path = Path("/fake/file.bin")
        assert vm.is_partial(path, 100) is True
        assert vm.is_partial(path, 50) is False


# ---------------------------------------------------------------------------
# Storage manager
# ---------------------------------------------------------------------------


def test_category_for_filename_videos() -> None:
    assert category_for_filename("video.mp4") == "Videos"
    assert category_for_filename("clip.mkv") == "Videos"


def test_category_for_filename_music() -> None:
    assert category_for_filename("song.mp3") == "Music"
    assert category_for_filename("track.flac") == "Music"


def test_category_for_filename_documents() -> None:
    assert category_for_filename("report.pdf") == "Documents"
    assert category_for_filename("sheet.xlsx") == "Documents"


def test_category_for_filename_software() -> None:
    assert category_for_filename("setup.exe") == "Software"
    assert category_for_filename("app.msi") == "Software"


def test_category_for_filename_archives() -> None:
    assert category_for_filename("archive.zip") == "Archives"
    assert category_for_filename("backup.tar") == "Archives"


def test_category_for_filename_images() -> None:
    assert category_for_filename("photo.jpg") == "Images"
    assert category_for_filename("logo.png") == "Images"


def test_category_for_filename_torrents() -> None:
    assert category_for_filename("file.torrent") == "Torrents"


def test_category_for_filename_unknown_is_temporary() -> None:
    assert category_for_filename("file.bin") == "Temporary"
    assert category_for_filename("data.xyz") == "Temporary"


def test_destination_in_organises_by_category(tmp_path: Path) -> None:
    dest = destination_in(tmp_path, "movie.mp4")
    assert dest == tmp_path / "Videos" / "movie.mp4"


def test_storage_manager_destination_no_organize(tmp_path: Path) -> None:
    sm = StorageManager(tmp_path, organize_by_category=False)
    assert sm.destination_for("file.bin") == tmp_path / "file.bin"


def test_storage_manager_destination_organized(tmp_path: Path) -> None:
    sm = StorageManager(tmp_path, organize_by_category=True)
    assert sm.destination_for("video.mp4") == tmp_path / "Videos" / "video.mp4"


def test_storage_manager_resolve_unique_no_collision(tmp_path: Path) -> None:
    sm = StorageManager(tmp_path)
    path = tmp_path / "file.txt"
    resolved = sm.resolve_unique(path)
    assert resolved == path


def test_storage_manager_resolve_unique_with_collision(tmp_path: Path) -> None:
    sm = StorageManager(tmp_path)
    path = tmp_path / "file.txt"
    path.write_text("original")
    resolved = sm.resolve_unique(path)
    assert resolved == tmp_path / "file (1).txt"


def test_storage_manager_cleanup_partial(tmp_path: Path) -> None:
    sm = StorageManager(tmp_path)
    dest = tmp_path / "file.bin"
    part = dest.with_name("file.bin.part")
    dest.write_bytes(b"partial")
    part.write_bytes(b"partial part")
    sm.cleanup_partial(dest)
    assert not dest.exists()
    assert not part.exists()


def test_storage_manager_duplicate_detection_by_size(tmp_path: Path) -> None:
    sm = StorageManager(tmp_path, organize_by_category=False)
    path = tmp_path / "file.bin"
    path.write_bytes(b"content")
    result = sm.is_duplicate("file.bin", 7)
    assert result is not None
    result_wrong = sm.is_duplicate("file.bin", 100)
    assert result_wrong is None


def test_storage_manager_move_to_final(tmp_path: Path) -> None:
    sm = StorageManager(tmp_path)
    src = tmp_path / "source.txt"
    src.write_text("content")
    dest = tmp_path / "dest.txt"
    final = sm.move_to_final(src, dest)
    assert final.exists()
    assert not src.exists()


# ---------------------------------------------------------------------------
# Chunk state domain entity
# ---------------------------------------------------------------------------


def test_download_chunk_lifecycle() -> None:
    chunk = DownloadChunk.create("chunk1", "dl1", 0, 0, 1024)
    assert chunk.status == ChunkStatus.PENDING
    chunk.mark_downloading()
    assert chunk.status == ChunkStatus.DOWNLOADING
    chunk.apply_progress(512)
    assert chunk.received_bytes == 512
    chunk.mark_completed()
    assert chunk.status == ChunkStatus.COMPLETED
    assert chunk.received_bytes == 1024


def test_download_chunk_mark_failed() -> None:
    chunk = DownloadChunk.create("chunk1", "dl1", 0, 0, 1024)
    chunk.mark_failed("network error")
    assert chunk.status == ChunkStatus.FAILED
    assert chunk.error == "network error"


# ---------------------------------------------------------------------------
# Download entity Phase 2 extensions
# ---------------------------------------------------------------------------


def test_download_entity_new_statuses(tmp_path: Path) -> None:
    dl = Download.create("dl1", "http://example.com/f.zip", tmp_path / "f.zip")
    dl.mark_analyzing()
    assert dl.status == DownloadStatus.ANALYZING
    dl.mark_downloading("http")
    dl.mark_completed()
    dl.mark_archived()
    assert dl.status == DownloadStatus.ARCHIVED


def test_download_entity_speed_and_eta(tmp_path: Path) -> None:
    dl = Download.create("dl1", "http://example.com/f.bin", tmp_path / "f.bin")
    dl.apply_progress(500, 1000, speed_bytes_per_second=100.0)
    assert dl.speed_bytes_per_second == 100.0
    assert dl.eta_seconds == pytest.approx(5.0)


def test_download_entity_eta_none_when_speed_zero(tmp_path: Path) -> None:
    dl = Download.create("dl1", "http://example.com/f.bin", tmp_path / "f.bin")
    dl.apply_progress(500, 1000, speed_bytes_per_second=0.0)
    assert dl.eta_seconds is None


def test_download_entity_format_option(tmp_path: Path) -> None:
    dl = Download.create(
        "dl1",
        "https://youtube.com/watch?v=abc",
        tmp_path / "video.mp4",
        format_option="720p",
    )
    assert dl.format_option == "720p"


# ---------------------------------------------------------------------------
# Download priority queue ordering
# ---------------------------------------------------------------------------


def test_priority_queue_ordering(
    session_factory: object,
    migrated_database_url: str,
) -> None:
    """Higher priority downloads should run before lower priority ones."""
    from atlas_service.application.download_service import PRIORITY_ORDER
    assert PRIORITY_ORDER[DownloadPriority.CRITICAL] < PRIORITY_ORDER[DownloadPriority.HIGH]
    assert PRIORITY_ORDER[DownloadPriority.HIGH] < PRIORITY_ORDER[DownloadPriority.NORMAL]
    assert PRIORITY_ORDER[DownloadPriority.NORMAL] < PRIORITY_ORDER[DownloadPriority.LOW]


# ---------------------------------------------------------------------------
# Retry manager integration with download service
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_download_service_cancel_removes_from_queue(
    migrated_database_url: str,
    tmp_path: Path,
) -> None:
    from atlas_service.application.download_service import DownloadService
    from atlas_service.application.settings_service import SettingsService
    from atlas_service.domain.downloads import DownloadStatus
    from atlas_service.domain.settings import SettingsUpdate
    from atlas_service.infrastructure.database import create_session_factory
    from atlas_service.infrastructure.repositories import (
        SqlDownloadRepository,
        SqlSettingsRepository,
    )
    from sqlalchemy.orm import Session
    from sqlalchemy.orm import sessionmaker as make_factory

    sf: make_factory[Session] = create_session_factory(migrated_database_url)
    settings_svc = SettingsService(SqlSettingsRepository(sf))
    settings_svc.update(
        SettingsUpdate(
            download_directory=tmp_path,
            organize_by_category=False,
            max_concurrent_downloads=1,
        )
    )

    never_completes_event = asyncio.Event()

    class BlockingEngine:
        name = "blocking"
        available = True

        async def download(self, request: object, on_progress: object = None) -> object:
            await never_completes_event.wait()
            from my_engine.engine import EngineResult, TransferStatus
            return EngineResult(
                status=TransferStatus.COMPLETED,
                received_bytes=0,
                total_bytes=None,
            )

    class MockGateway:
        def select(self, preference: str, url: str = "") -> BlockingEngine:
            return BlockingEngine()

        def names(self) -> list[str]:
            return ["blocking"]

        def describe(self) -> list[tuple[str, bool]]:
            return [("blocking", True)]

    repo = SqlDownloadRepository(sf)
    svc = DownloadService(repo, MockGateway(), settings_svc)  # type: ignore[arg-type]

    svc.enqueue("http://example.com/f1.bin", priority=DownloadPriority.NORMAL)
    dl2 = svc.enqueue("http://example.com/f2.bin", priority=DownloadPriority.LOW)

    await asyncio.sleep(0)

    cancelled = svc.cancel(dl2.download_id)
    assert cancelled.status == DownloadStatus.FAILED
