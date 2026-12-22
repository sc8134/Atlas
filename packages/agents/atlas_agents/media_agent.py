"""Media agent: handles command.media.convert, command.media.thumbnail, event.download.completed.

Non-fatal when FFmpeg is missing: logs a warning and skips media operations.

Topic ownership:
  Consumes: command.media.convert, command.media.thumbnail, event.download.completed
  Publishes: event.media.convert.completed, event.media.thumbnail.ready,
             event.media.library.updated
"""

from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from atlas_agents.base import AgentHealth, BaseAgent
from atlas_agents.bus.envelope import MessageEnvelope
from atlas_agents.bus.topics import Topics

if TYPE_CHECKING:
    from atlas_media.application.library_service import MediaLibraryService
    from atlas_media.conversion.queue import ConversionQueue
    from atlas_media.thumbnail.service import ThumbnailService

    from atlas_agents.bus.message_bus import MessageBus

SUPPORTED_VIDEO = frozenset({"mp4", "mkv", "webm"})
SUPPORTED_AUDIO = frozenset({"mp3", "aac", "flac", "wav"})
SUPPORTED_FORMATS = SUPPORTED_VIDEO | SUPPORTED_AUDIO
VIDEO_EXT = frozenset({".mp4", ".mkv", ".webm", ".avi", ".mov", ".flv", ".m4v"})
AUDIO_EXT = frozenset({".mp3", ".aac", ".flac", ".wav", ".ogg", ".m4a"})


@dataclass(slots=True)
class MediaInfo:
    """Metadata extracted from a media file by ffprobe."""

    duration: float | None
    codec: str | None
    resolution: str | None
    bitrate: int | None
    thumbnail_path: str | None


class MediaAgent(BaseAgent):
    """Agent that handles media conversion, thumbnail extraction, and library indexing."""

    def __init__(
        self,
        bus: MessageBus,
        library_service: MediaLibraryService | None = None,
        thumbnail_service: ThumbnailService | None = None,
        conversion_queue: ConversionQueue | None = None,
    ) -> None:
        super().__init__(name="media", description="Media conversion and metadata via FFmpeg")
        self._bus = bus
        self._attach_bus(bus)
        self._ffmpeg: str | None = shutil.which("ffmpeg")
        self._ffprobe: str | None = shutil.which("ffprobe")
        self._library = library_service
        self._thumbnail_svc = thumbnail_service
        self._conversion_queue = conversion_queue
        self._processed_ids: set[str] = set()
        if not self._ffmpeg:
            self._logger.warning("FFmpeg not found. Media operations will be skipped.")

    async def start(self) -> None:
        self._bus.subscribe(Topics.CMD_MEDIA_CONVERT, self._handle_convert)
        self._bus.subscribe(Topics.CMD_MEDIA_THUMBNAIL, self._handle_thumbnail)
        self._bus.subscribe(Topics.EVT_DOWNLOAD_COMPLETED, self._handle_download_completed)
        if self._conversion_queue is not None:
            await self._conversion_queue.start()
        self._logger.info("media agent started (ffmpeg=%s)", self._ffmpeg or "unavailable")

    async def stop(self) -> None:
        self._bus.unsubscribe(Topics.CMD_MEDIA_CONVERT, self._handle_convert)
        self._bus.unsubscribe(Topics.CMD_MEDIA_THUMBNAIL, self._handle_thumbnail)
        self._bus.unsubscribe(Topics.EVT_DOWNLOAD_COMPLETED, self._handle_download_completed)
        if self._conversion_queue is not None:
            await self._conversion_queue.stop()
        self._logger.info("media agent stopped")

    async def health_check(self) -> AgentHealth:
        if self._ffmpeg:
            return self._healthy({"ffmpeg_available": True})
        return self._degraded({"ffmpeg_available": False, "note": "FFmpeg not installed"})

    def capabilities(self) -> list[str]:
        return [
            Topics.CMD_MEDIA_CONVERT,
            Topics.CMD_MEDIA_THUMBNAIL,
            Topics.EVT_DOWNLOAD_COMPLETED,
            Topics.EVT_MEDIA_CONVERT_COMPLETED,
            Topics.EVT_MEDIA_THUMBNAIL_READY,
            Topics.EVT_MEDIA_LIBRARY_UPDATED,
        ]

    async def get_media_info(self, path: str) -> MediaInfo:
        """Extract media metadata using ffprobe."""
        if not self._ffprobe:
            return MediaInfo(None, None, None, None, None)
        return await asyncio.to_thread(self._run_ffprobe, path)

    def _run_ffprobe(self, path: str) -> MediaInfo:
        assert self._ffprobe is not None
        cmd = [self._ffprobe, "-v", "quiet", "-print_format", "json",
               "-show_streams", "-show_format", path]
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            if result.returncode != 0:
                return MediaInfo(None, None, None, None, None)
            data = json.loads(result.stdout)
        except Exception as exc:
            self._logger.warning("ffprobe failed for %s: %s", path, exc)
            return MediaInfo(None, None, None, None, None)

        fmt = data.get("format", {})
        duration = float(fmt["duration"]) if fmt.get("duration") else None
        bitrate = int(fmt["bit_rate"]) if fmt.get("bit_rate") else None
        codec: str | None = None
        resolution: str | None = None
        for stream in data.get("streams", []):
            if stream.get("codec_type") in ("video", "audio") and codec is None:
                codec = stream.get("codec_name")
            if stream.get("codec_type") == "video" and resolution is None:
                w, h = stream.get("width"), stream.get("height")
                if w and h:
                    resolution = f"{w}x{h}"
        return MediaInfo(duration=duration, codec=codec, resolution=resolution,
                         bitrate=bitrate, thumbnail_path=None)

    async def _handle_download_completed(self, envelope: MessageEnvelope) -> None:
        """Index the completed file and generate a thumbnail."""
        self._check_envelope_version(envelope)
        self._record_processed()
        destination = str(envelope.payload.get("destination", ""))
        if not destination:
            return
        download_id = str(envelope.payload.get("download_id", "")) or None
        # Idempotency: skip duplicate events for the same (download_id, destination).
        idempotency_key = (download_id or "") + ":" + destination
        if idempotency_key in self._processed_ids:
            self._logger.debug(
                "skipping duplicate download.completed for %s", idempotency_key
            )
            return
        self._processed_ids.add(idempotency_key)

        # Library scan
        if self._library is not None:
            try:
                item = await self._library.scan_file(destination, download_id=download_id)
                # Thumbnail generation
                if self._thumbnail_svc is not None:
                    thumb_path = await self._thumbnail_svc.generate_thumbnail(
                        item_id=item.id,
                        file_path=destination,
                        media_type=item.media_type,
                    )
                    if thumb_path:
                        self._library.update_thumbnail(item.id, thumb_path)
                        item = self._library.get_item(item.id)

                await self._bus.publish(
                    Topics.EVT_MEDIA_LIBRARY_UPDATED,
                    {"item_id": item.id, "file_path": destination,
                     "media_type": item.media_type.value,
                     "correlation_id": envelope.correlation_id},
                    source_agent=self.name,
                    correlation_id=envelope.correlation_id,
                )
            except Exception as exc:
                self._logger.warning("library scan failed for %s: %s", destination, exc)
                self._record_error()
            return

        # Fallback: legacy thumbnail extraction when no library wired
        if not self._ffmpeg:
            return
        ext = Path(destination).suffix.lower()
        if ext not in VIDEO_EXT and ext not in AUDIO_EXT:
            return
        self._logger.info("auto-extracting thumbnail for %s", destination)
        try:
            t0 = time.monotonic()
            thumb = await asyncio.to_thread(self._extract_thumbnail, destination)
            if thumb:
                await self._bus.publish(
                    Topics.EVT_MEDIA_THUMBNAIL_READY,
                    {"source": destination, "thumbnail": thumb,
                     "correlation_id": envelope.correlation_id},
                    source_agent=self.name,
                    correlation_id=envelope.correlation_id,
                )
            self._record_duration(time.monotonic() - t0)
        except Exception as exc:
            self._logger.warning("thumbnail extraction failed for %s: %s", destination, exc)
            self._record_error()

    async def _handle_thumbnail(self, envelope: MessageEnvelope) -> None:
        self._check_envelope_version(envelope)
        self._record_processed()
        if not self._ffmpeg:
            self._logger.warning("thumbnail requested but FFmpeg unavailable")
            return
        source = str(envelope.payload.get("source", ""))
        item_id = str(envelope.payload.get("item_id", "")) or None
        correlation_id = envelope.correlation_id
        if not source:
            self._record_error()
            return
        await self._emit_task_started("thumbnail", correlation_id)
        t0 = time.monotonic()
        try:
            if self._thumbnail_svc is not None and item_id:
                from atlas_media.domain.entities import media_type_from_extension
                media_type = media_type_from_extension(source)
                thumb = await self._thumbnail_svc.generate_thumbnail(
                    item_id=item_id,
                    file_path=source,
                    media_type=media_type,
                )
            else:
                thumb = await asyncio.to_thread(self._extract_thumbnail, source)
            duration = time.monotonic() - t0
            self._record_duration(duration)
            await self._emit_task_completed("thumbnail", correlation_id, duration)
            await self._bus.publish(
                Topics.EVT_MEDIA_THUMBNAIL_READY,
                {"source": source, "thumbnail": thumb, "correlation_id": correlation_id},
                source_agent=self.name,
                correlation_id=correlation_id,
            )
        except Exception as exc:
            self._record_error()
            await self._emit_task_failed("thumbnail", correlation_id, str(exc))

    async def _handle_convert(self, envelope: MessageEnvelope) -> None:
        self._check_envelope_version(envelope)
        self._record_processed()
        source = str(envelope.payload.get("source", ""))
        target_format = str(envelope.payload.get("target_format", ""))
        correlation_id = envelope.correlation_id
        item_id = str(envelope.payload.get("item_id", "")) or None

        if not source or not target_format:
            self._record_error()
            return

        # Route via ConversionQueue when wired
        if self._conversion_queue is not None and item_id:
            await self._emit_task_started("convert", correlation_id)
            try:
                job = await self._conversion_queue.enqueue(
                    media_item_id=item_id,
                    target_format=target_format,
                    target_resolution=str(envelope.payload.get("target_resolution", "")) or None,
                    target_bitrate=int(str(envelope.payload.get("target_bitrate", 0))) or None,
                )
                await self._emit_task_completed("convert", correlation_id, 0.0)
                await self._bus.publish(
                    Topics.EVT_MEDIA_CONVERT_COMPLETED,
                    {"source": source, "job_id": job.id, "success": True,
                     "error": None, "correlation_id": correlation_id},
                    source_agent=self.name,
                    correlation_id=correlation_id,
                )
            except Exception as exc:
                self._record_error()
                await self._emit_task_failed("convert", correlation_id, str(exc))
            return

        # Fallback: legacy in-process conversion
        if not self._ffmpeg:
            self._logger.warning("conversion requested but FFmpeg unavailable")
            self._record_error()
            return
        operation = str(envelope.payload.get("operation", "convert"))
        if target_format not in SUPPORTED_FORMATS:
            self._logger.warning("unsupported target_format: %s", target_format)
            self._record_error()
            return
        await self._emit_task_started("convert", correlation_id)
        t0 = time.monotonic()
        try:
            output = await asyncio.to_thread(self._run_conversion, source, target_format, operation)
            duration = time.monotonic() - t0
            self._record_duration(duration)
            await self._emit_task_completed("convert", correlation_id, duration)
            await self._bus.publish(
                Topics.EVT_MEDIA_CONVERT_COMPLETED,
                {"source": source, "output": output, "success": True,
                 "error": None, "correlation_id": correlation_id},
                source_agent=self.name,
                correlation_id=correlation_id,
            )
        except Exception as exc:
            self._record_error()
            await self._emit_task_failed("convert", correlation_id, str(exc))
            await self._bus.publish(
                Topics.EVT_MEDIA_CONVERT_COMPLETED,
                {"source": source, "output": None, "success": False,
                 "error": str(exc), "correlation_id": correlation_id},
                source_agent=self.name,
                correlation_id=correlation_id,
            )

    def _extract_thumbnail(self, path: str) -> str | None:
        assert self._ffmpeg is not None
        thumb = Path(path).with_suffix(".thumb.jpg")
        cmd = [self._ffmpeg, "-y", "-i", path, "-ss", "00:00:01",
               "-vframes", "1", "-q:v", "2", str(thumb)]
        try:
            subprocess.run(cmd, capture_output=True, timeout=30, check=False)
            return str(thumb) if thumb.is_file() else None
        except Exception:
            return None

    def _run_conversion(self, source: str, target_format: str, operation: str) -> str:
        assert self._ffmpeg is not None
        dest = Path(source).with_suffix(f".{target_format}")
        if operation == "extract_audio":
            cmd = [self._ffmpeg, "-y", "-i", source, "-vn", "-acodec",
                   "copy" if target_format in {"aac", "mp3"} else target_format, str(dest)]
        elif target_format in SUPPORTED_AUDIO:
            cmd = [self._ffmpeg, "-y", "-i", source, "-vn", "-acodec", target_format, str(dest)]
        else:
            codec = "libx264" if target_format == "mp4" else "copy"
            cmd = [self._ffmpeg, "-y", "-i", source, "-c:v", codec, "-c:a", "aac", str(dest)]
        result = subprocess.run(cmd, capture_output=True, timeout=600, check=False)
        if result.returncode != 0:
            stderr = result.stderr.decode("utf-8", errors="replace")
            raise RuntimeError(f"FFmpeg exited {result.returncode}: {stderr[-500:]}")
        return str(dest)
