"""ConversionQueue: async FIFO queue that processes one conversion at a time."""

from __future__ import annotations

import asyncio
import logging
import shutil
import subprocess
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from atlas_media.domain.entities import ConversionJob, ConversionStatus
from atlas_media.domain.errors import DiskSpaceError
from atlas_media.ffmpeg.converter import FFmpegConverter

if TYPE_CHECKING:
    from atlas_media.application.library_service import MediaLibraryService
    from atlas_media.infrastructure.repository import MediaRepository

logger = logging.getLogger(__name__)

# Terminal states that cannot be cancelled.
_TERMINAL_STATUSES = frozenset({
    ConversionStatus.COMPLETED,
    ConversionStatus.FAILED,
    ConversionStatus.CANCELLED,
})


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
        self._current_job: ConversionJob | None = None
        self._current_process: subprocess.Popen[bytes] | None = None
        self._unavailable: bool = False

    def is_available(self) -> bool:
        """Return False when FFmpeg was not found on PATH at startup."""
        return not self._unavailable

    async def start(self) -> None:
        """Start the background worker coroutine.

        On startup, scan the repository for any jobs still marked RUNNING
        (orphaned from a previous crash) and mark them FAILED so the library
        never has zombie entries.
        """
        if self._running:
            return

        # Check whether FFmpeg is on PATH; if not, mark the queue unavailable.
        if shutil.which("ffmpeg") is None:
            self._unavailable = True
            logger.warning(
                "FFmpeg not found on PATH; ConversionQueue will reject conversion requests. "
                "Install FFmpeg from https://ffmpeg.org/download.html"
            )

        # Restart recovery: mark orphaned RUNNING jobs as FAILED.
        try:
            orphans = self._repo.list_jobs_by_status("running")
            for job in orphans:
                job.status = ConversionStatus.FAILED
                job.error = "interrupted by restart"
                job.ffmpeg_exit_code = -1
                self._repo.update_job(job)
                logger.warning(
                    "marked orphaned running job %s as failed (interrupted by restart)", job.id
                )
        except Exception as exc:
            logger.warning("restart recovery scan failed: %s", exc)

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

    async def cancel(self, job_id: str) -> ConversionJob:
        """Cancel a job by ID.

        - RUNNING: kills the FFmpeg subprocess, marks CANCELLED.
        - PENDING: removes from the queue, marks CANCELLED.
        - Terminal states: raises ValueError.
        """
        job = self._repo.get_job(job_id)

        if job.status in _TERMINAL_STATUSES:
            raise ValueError(
                f"Cannot cancel job {job_id}: already in terminal state {job.status}"
            )

        if job.status == ConversionStatus.RUNNING:
            proc = self._current_process
            if proc is not None:
                try:
                    proc.terminate()
                    await asyncio.to_thread(proc.wait, timeout=5)
                except Exception as exc:
                    logger.warning("terminate failed for job %s: %s", job_id, exc)
            job.status = ConversionStatus.CANCELLED
            self._repo.update_job(job)
            logger.info("Cancelled running job %s (process killed)", job_id)
            return job

        # PENDING: drain it from the asyncio queue by rebuilding without it.
        if job.status == ConversionStatus.PENDING:
            remaining: list[ConversionJob] = []
            while not self._queue.empty():
                try:
                    item = self._queue.get_nowait()
                    if item.id != job_id:
                        remaining.append(item)
                    else:
                        self._queue.task_done()
                except asyncio.QueueEmpty:
                    break
            for item in remaining:
                await self._queue.put(item)
            job.status = ConversionStatus.CANCELLED
            self._repo.update_job(job)
            logger.info("Cancelled pending job %s", job_id)
            return job

        raise ValueError(f"Cannot cancel job {job_id} in state {job.status}")

    async def _worker(self) -> None:
        while self._running:
            try:
                job = await asyncio.wait_for(self._queue.get(), timeout=1.0)
            except TimeoutError:
                continue
            except asyncio.CancelledError:
                break
            # Skip jobs that were cancelled while in the queue.
            if job.status == ConversionStatus.CANCELLED:
                self._queue.task_done()
                continue
            try:
                await self._process(job)
            except Exception:
                # A failed job must never take the worker down with it; the
                # job itself is already marked FAILED by _process.
                logger.exception("conversion worker survived failure of job %s", job.id)
            self._queue.task_done()

    async def _process(self, job: ConversionJob) -> None:
        self._current_job = job
        job.status = ConversionStatus.RUNNING
        job.progress_percent = 1.0
        self._repo.update_job(job)
        logger.info("Starting conversion job %s", job.id)

        if self._converter is None:
            job.status = ConversionStatus.FAILED
            job.error = "FFmpeg is not available on this system"
            self._repo.update_job(job)
            self._current_job = None
            return

        try:
            source_item = self._library.get_item(job.media_item_id)
            source_path = source_item.file_path
            output_dir = str(Path(source_path).parent)
            output_path = str(
                Path(output_dir) / f"{Path(source_path).stem}_converted.{job.target_format}"
            )

            # Disk space check: need at least 2× source file size free.
            source_size = Path(source_path).stat().st_size
            free = shutil.disk_usage(Path(output_dir)).free
            if free < 2 * source_size:
                raise DiskSpaceError(
                    f"Insufficient disk space: need {2 * source_size} bytes, have {free} bytes"
                )

            # Use direct subprocess with stderr capture when the converter is
            # an FFmpegConverter (has a _ffmpeg attribute). Fall back to the
            # converter's high-level async methods for custom/stub converters.
            ffmpeg_exe = getattr(self._converter, "_ffmpeg", None)
            if ffmpeg_exe is not None:
                result_path = await self._run_ffmpeg_capture(
                    job,
                    ffmpeg_exe,
                    source_path,
                    output_path,
                    job.target_format,
                    job.target_bitrate,
                    job.target_resolution,
                )
            else:
                # Custom converter (e.g. in tests) -- delegate to its async API.
                result_path = await self._run_via_converter(
                    job, source_path, output_path
                )

            # Only scan into library if output file exists and has size > 0.
            out = Path(result_path)
            if out.exists() and out.stat().st_size > 0:
                try:
                    await self._library.scan_file(result_path)
                except Exception as exc:
                    logger.warning("Could not scan converted file %s: %s", result_path, exc)
            else:
                logger.warning(
                    "Output file missing or empty after job %s, skipping library scan",
                    job.id,
                )

            job.output_path = result_path
            job.status = ConversionStatus.COMPLETED
            job.progress_percent = 100.0
            self._repo.update_job(job)
            logger.info("Conversion job %s completed -> %s", job.id, result_path)

        except DiskSpaceError as exc:
            logger.error("Conversion job %s failed (disk space): %s", job.id, exc)
            if job.status != ConversionStatus.CANCELLED:
                job.status = ConversionStatus.FAILED
                job.error = str(exc)
                self._repo.update_job(job)
            raise
        except Exception as exc:
            logger.error("Conversion job %s failed: %s", job.id, exc)
            if job.status != ConversionStatus.CANCELLED:
                job.status = ConversionStatus.FAILED
                job.error = str(exc)
                self._repo.update_job(job)
        finally:
            self._current_job = None
            self._current_process = None

    async def _run_via_converter(
        self,
        job: ConversionJob,
        source_path: str,
        output_path: str,
    ) -> str:
        """Delegate to the converter's high-level async methods (used for custom converters)."""
        if job.target_format in ("mp3", "aac", "flac", "wav", "ogg"):
            return await self._converter.extract_audio(  # type: ignore[union-attr]
                source_path,
                target_format=job.target_format,
                output_path=output_path,
                target_bitrate_kbps=job.target_bitrate,
            )
        if job.target_resolution:
            return await self._converter.change_resolution(  # type: ignore[union-attr]
                source_path,
                resolution=job.target_resolution,
                output_path=output_path,
            )
        return await self._converter.convert(  # type: ignore[union-attr]
            source_path,
            target_format=job.target_format,
            output_path=output_path,
            target_bitrate_kbps=job.target_bitrate,
        )

    async def _run_ffmpeg_capture(
        self,
        job: ConversionJob,
        ffmpeg: str,
        source_path: str,
        output_path: str,
        target_format: str,
        bitrate: int | None,
        resolution: str | None = None,
    ) -> str:
        """Build and run the FFmpeg command, capturing stderr and exit code."""
        from atlas_media.domain.errors import ConversionError  # noqa: PLC0415
        from atlas_media.ffmpeg.converter import RESOLUTION_PRESETS, SUPPORTED_AUDIO  # noqa: PLC0415

        cmd: list[str] = [ffmpeg, "-y", "-i", source_path]

        if target_format in SUPPORTED_AUDIO:
            cmd += ["-vn"]
            codec_map = {
                "mp3": "libmp3lame", "aac": "aac", "flac": "flac",
                "ogg": "libvorbis", "wav": "pcm_s16le",
            }
            cmd += ["-acodec", codec_map.get(target_format, target_format)]
            if bitrate:
                cmd += ["-ab", f"{bitrate}k"]
        elif resolution is not None:
            preset = RESOLUTION_PRESETS.get(resolution.lower(), resolution)
            scale = preset.replace("x", ":")
            audio_codec = "aac" if target_format == "mp4" else "libvorbis"
            video_codec = "libx264" if target_format == "mp4" else "libvpx-vp9"
            cmd += ["-vf", f"scale={scale}", "-c:v", video_codec, "-c:a", audio_codec]
        else:
            if target_format == "mp4":
                cmd += ["-c:v", "libx264", "-c:a", "aac"]
            elif target_format == "webm":
                cmd += ["-c:v", "libvpx-vp9", "-c:a", "libopus"]
            else:
                cmd += ["-c:v", "copy", "-c:a", "copy"]
            if bitrate:
                cmd += ["-b:v", f"{bitrate}k"]
        cmd.append(output_path)

        def _run() -> tuple[int, bytes]:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )
            self._current_process = proc
            stderr_bytes = b""
            try:
                _, stderr_bytes = proc.communicate(timeout=600)
            except subprocess.TimeoutExpired:
                proc.kill()
                _, stderr_bytes = proc.communicate()
            return proc.returncode, stderr_bytes

        returncode, stderr_bytes = await asyncio.to_thread(_run)
        stderr_text = stderr_bytes.decode("utf-8", errors="replace")

        if returncode != 0:
            job.ffmpeg_exit_code = returncode
            job.ffmpeg_stderr = stderr_text[-2000:]
            raise ConversionError(
                f"FFmpeg exited {returncode}: {stderr_text[-500:]}"
            )

        return output_path
