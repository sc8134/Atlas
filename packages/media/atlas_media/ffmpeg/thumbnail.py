"""FFmpegThumbnail: extracts a JPEG thumbnail at a given timestamp."""

from __future__ import annotations

import asyncio
import shutil
import subprocess
from pathlib import Path

from atlas_media.domain.errors import ConversionError, FFmpegNotFoundError


class FFmpegThumbnail:
    """Extracts a thumbnail frame from a video file using FFmpeg.

    All public methods are async; the blocking subprocess runs in a thread.
    """

    def __init__(self, ffmpeg_path: str | None = None) -> None:
        resolved = ffmpeg_path or shutil.which("ffmpeg")
        if resolved is None:
            raise FFmpegNotFoundError()
        self._ffmpeg = resolved

    @classmethod
    def available(cls) -> bool:
        """Return True when ffmpeg is discoverable on PATH."""
        return shutil.which("ffmpeg") is not None

    async def extract(
        self,
        source: str,
        output_path: str,
        timestamp_seconds: float = 5.0,
    ) -> str:
        """Extract a JPEG thumbnail at *timestamp_seconds* from *source*.

        Args:
            source: Absolute path to the input video file.
            output_path: Where the JPEG will be written.
            timestamp_seconds: Time offset within the video in seconds.

        Returns:
            The *output_path* that was written.

        Raises:
            ConversionError: When FFmpeg exits non-zero.
        """
        return await asyncio.to_thread(
            self._run_extract, source, output_path, timestamp_seconds
        )

    def _run_extract(self, source: str, output_path: str, ts: float) -> str:
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        hh = int(ts // 3600)
        mm = int((ts % 3600) // 60)
        ss = ts % 60
        timestamp_str = f"{hh:02d}:{mm:02d}:{ss:06.3f}"
        cmd = [
            self._ffmpeg,
            "-y",
            "-ss", timestamp_str,
            "-i", source,
            "-vframes", "1",
            "-q:v", "2",
            "-f", "image2",
            output_path,
        ]
        try:
            result = subprocess.run(cmd, capture_output=True, timeout=30)
        except subprocess.TimeoutExpired as exc:
            raise ConversionError(f"FFmpeg thumbnail timed out for {source}") from exc
        except OSError as exc:
            raise ConversionError(f"FFmpeg failed to launch: {exc}") from exc
        if result.returncode != 0 or not Path(output_path).is_file():
            # Retry at t=1s when the requested timestamp falls beyond the stream
            if ts > 1.0:
                return self._run_extract(source, output_path, 1.0)
            stderr = result.stderr.decode("utf-8", errors="replace")
            raise ConversionError(
                f"FFmpeg thumbnail failed for {source}: {stderr[-300:]}"
            )
        return output_path
