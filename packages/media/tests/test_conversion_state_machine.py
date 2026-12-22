"""Tests for ConversionQueue state machine (Sprint A1)."""

from __future__ import annotations

import subprocess
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from atlas_media.conversion.queue import ConversionQueue
from atlas_media.domain.entities import ConversionJob, ConversionStatus
from atlas_media.domain.errors import ConversionJobNotFoundError, DiskSpaceError

# ---------------------------------------------------------------------------
# Minimal fakes
# ---------------------------------------------------------------------------

def _make_job(
    job_id: str | None = None,
    status: ConversionStatus = ConversionStatus.PENDING,
) -> ConversionJob:
    return ConversionJob(
        id=job_id or str(uuid.uuid4()),
        media_item_id="item-1",
        target_format="mp4",
        created_at=datetime.now(tz=UTC),
        status=status,
    )


class FakeRepo:
    def __init__(self, jobs: list[ConversionJob] | None = None) -> None:
        self._jobs: dict[str, ConversionJob] = {j.id: j for j in (jobs or [])}

    def add_job(self, job: ConversionJob) -> ConversionJob:
        self._jobs[job.id] = job
        return job

    def get_job(self, job_id: str) -> ConversionJob:
        if job_id not in self._jobs:
            raise ConversionJobNotFoundError(job_id)
        return self._jobs[job_id]

    def update_job(self, job: ConversionJob) -> ConversionJob:
        self._jobs[job.id] = job
        return job

    def count_jobs(self) -> int:
        return len(self._jobs)

    def list_jobs_by_status(self, status: str) -> list[ConversionJob]:
        return [j for j in self._jobs.values() if j.status.value == status]

    def mark_missing(self, item_id: str) -> None:
        pass


class FakeLibrary:
    def __init__(self, file_path: str = "/fake/source.mp4") -> None:
        self._file_path = file_path

    def get_item(self, item_id: str) -> Any:
        item = MagicMock()
        item.file_path = self._file_path
        return item

    async def scan_file(self, path: str, download_id: str | None = None) -> Any:
        pass


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_cancel_running_job_kills_process() -> None:
    """cancel() on a RUNNING job must terminate the subprocess."""
    repo = FakeRepo()
    lib = FakeLibrary()
    queue = ConversionQueue(repository=repo, library_service=lib, converter=None)  # type: ignore[arg-type]

    job = _make_job(status=ConversionStatus.RUNNING)
    repo.add_job(job)

    mock_proc = MagicMock(spec=subprocess.Popen)
    mock_proc.terminate = MagicMock()
    mock_proc.wait = MagicMock(return_value=0)
    queue._current_process = mock_proc  # type: ignore[assignment]

    result = await queue.cancel(job.id)

    mock_proc.terminate.assert_called_once()
    mock_proc.wait.assert_called_once_with(timeout=5)
    assert result.status == ConversionStatus.CANCELLED
    assert repo.get_job(job.id).status == ConversionStatus.CANCELLED


@pytest.mark.asyncio
async def test_cancel_pending_job_removes_from_queue() -> None:
    """cancel() on a PENDING job removes it from the asyncio queue."""
    repo = FakeRepo()
    lib = FakeLibrary()
    queue = ConversionQueue(repository=repo, library_service=lib, converter=None)  # type: ignore[arg-type]

    job = _make_job(status=ConversionStatus.PENDING)
    repo.add_job(job)
    await queue._queue.put(job)

    result = await queue.cancel(job.id)

    assert result.status == ConversionStatus.CANCELLED
    assert repo.get_job(job.id).status == ConversionStatus.CANCELLED
    # Queue should be empty after removal.
    assert queue._queue.empty()


@pytest.mark.asyncio
async def test_cancel_terminal_job_raises_value_error() -> None:
    """cancel() on a COMPLETED job must raise ValueError."""
    repo = FakeRepo()
    lib = FakeLibrary()
    queue = ConversionQueue(repository=repo, library_service=lib, converter=None)  # type: ignore[arg-type]

    job = _make_job(status=ConversionStatus.COMPLETED)
    repo.add_job(job)

    with pytest.raises(ValueError, match="terminal state"):
        await queue.cancel(job.id)


@pytest.mark.asyncio
async def test_restart_recovery_marks_running_jobs_failed() -> None:
    """start() must mark any RUNNING jobs left over from a previous crash as FAILED."""
    orphan = _make_job(status=ConversionStatus.RUNNING)
    repo = FakeRepo(jobs=[orphan])
    lib = FakeLibrary()
    queue = ConversionQueue(repository=repo, library_service=lib, converter=None)  # type: ignore[arg-type]

    await queue.start()
    await queue.stop()

    recovered = repo.get_job(orphan.id)
    assert recovered.status == ConversionStatus.FAILED
    assert recovered.error == "interrupted by restart"
    assert recovered.ffmpeg_exit_code == -1


@pytest.mark.asyncio
async def test_disk_full_raises_disk_space_error(tmp_path: Path) -> None:
    """_process() raises DiskSpaceError when free disk < 2× source size."""
    source = tmp_path / "source.mp4"
    source.write_bytes(b"x" * 1024)  # 1 KiB

    repo = FakeRepo()

    class SmallDiskLibrary(FakeLibrary):
        def get_item(self, item_id: str) -> Any:
            item = MagicMock()
            item.file_path = str(source)
            return item

    lib = SmallDiskLibrary()

    mock_converter = MagicMock()
    mock_converter._ffmpeg = "ffmpeg"  # noqa: SLF001

    queue = ConversionQueue(repository=repo, library_service=lib, converter=mock_converter)  # type: ignore[arg-type]

    job = _make_job()
    repo.add_job(job)

    # Patch shutil.disk_usage to simulate full disk (only 100 bytes free).
    def _fake_disk_usage(path: Any) -> Any:
        result = MagicMock()
        result.free = 100  # only 100 bytes free
        return result

    with patch("atlas_media.conversion.queue.shutil.disk_usage", side_effect=_fake_disk_usage):
        job.status = ConversionStatus.PENDING
        with pytest.raises(DiskSpaceError):
            await queue._process(job)


@pytest.mark.asyncio
async def test_stderr_captured_on_failure(tmp_path: Path) -> None:
    """_process() stores ffmpeg_exit_code and ffmpeg_stderr on FAILED jobs."""
    source = tmp_path / "source.mp4"
    source.write_bytes(b"x" * 2048)

    repo = FakeRepo()

    class LocalLib(FakeLibrary):
        def get_item(self, item_id: str) -> Any:
            item = MagicMock()
            item.file_path = str(source)
            return item

    lib = LocalLib()

    mock_converter = MagicMock()
    mock_converter._ffmpeg = "ffmpeg"  # noqa: SLF001

    queue = ConversionQueue(repository=repo, library_service=lib, converter=mock_converter)  # type: ignore[arg-type]

    job = _make_job()
    repo.add_job(job)

    async def _fake_run_ffmpeg_capture(*args: Any, **kwargs: Any) -> str:
        from atlas_media.domain.errors import ConversionError  # noqa: PLC0415
        job.ffmpeg_exit_code = 1
        job.ffmpeg_stderr = "Error: codec not found"
        raise ConversionError("FFmpeg exited 1: Error: codec not found")

    queue._run_ffmpeg_capture = _fake_run_ffmpeg_capture  # type: ignore[method-assign]

    # Patch disk_usage to allow enough space.
    with patch("atlas_media.conversion.queue.shutil.disk_usage") as mock_du:
        mock_du.return_value.free = 100 * 1024 * 1024  # 100 MB free
        await queue._process(job)

    assert job.status == ConversionStatus.FAILED
    assert job.ffmpeg_exit_code == 1
    assert job.ffmpeg_stderr is not None
    assert "codec" in job.ffmpeg_stderr
