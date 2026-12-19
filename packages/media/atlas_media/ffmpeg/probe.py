"""FFmpegProbe: wraps ffprobe to extract media metadata."""

from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
from dataclasses import dataclass

from atlas_media.domain.errors import FFmpegNotFoundError, MediaError


@dataclass(slots=True)
class ProbeResult:
    """Media metadata returned by ffprobe for a single file."""

    duration_seconds: float | None
    codec: str | None
    resolution: str | None
    bitrate_kbps: int | None
    has_video: bool
    has_audio: bool
    streams: list[dict[str, object]]


class FFmpegProbe:
    """Wraps ffprobe to extract metadata from a media file.

    All public methods are async; the blocking subprocess is offloaded to
    a thread via asyncio.to_thread so the event loop is never stalled.
    """

    def __init__(self, ffprobe_path: str | None = None) -> None:
        resolved = ffprobe_path or shutil.which("ffprobe")
        if resolved is None:
            raise FFmpegNotFoundError()
        self._ffprobe = resolved

    @classmethod
    def available(cls) -> bool:
        """Return True when ffprobe is discoverable on PATH."""
        return shutil.which("ffprobe") is not None

    async def probe(self, file_path: str) -> ProbeResult:
        """Extract metadata from *file_path* using ffprobe.

        Raises MediaError on subprocess failure.
        """
        return await asyncio.to_thread(self._run_probe, file_path)

    def _run_probe(self, file_path: str) -> ProbeResult:
        cmd = [
            self._ffprobe,
            "-v", "quiet",
            "-print_format", "json",
            "-show_streams",
            "-show_format",
            file_path,
        ]
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30,
            )
        except subprocess.TimeoutExpired as exc:
            raise MediaError(f"ffprobe timed out for {file_path}") from exc
        except OSError as exc:
            raise MediaError(f"ffprobe failed to launch: {exc}") from exc

        if result.returncode != 0:
            stderr = result.stderr.strip()
            raise MediaError(
                f"ffprobe exited {result.returncode} for {file_path}: {stderr[:300]}"
            )

        try:
            data: dict[str, object] = json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            raise MediaError(f"ffprobe produced invalid JSON for {file_path}") from exc

        return self._parse(data)

    def _parse(self, data: dict[str, object]) -> ProbeResult:
        fmt = data.get("format") or {}
        assert isinstance(fmt, dict)
        raw_duration = fmt.get("duration")
        duration = float(str(raw_duration)) if raw_duration else None
        raw_bitrate = fmt.get("bit_rate")
        bitrate_bps = int(str(raw_bitrate)) if raw_bitrate else None
        bitrate_kbps = bitrate_bps // 1000 if bitrate_bps else None

        streams: list[dict[str, object]] = []
        raw_streams = data.get("streams")
        if isinstance(raw_streams, list):
            for s in raw_streams:
                if isinstance(s, dict):
                    streams.append(s)

        codec: str | None = None
        resolution: str | None = None
        has_video = False
        has_audio = False
        for stream in streams:
            ctype = stream.get("codec_type")
            if ctype == "video":
                has_video = True
                if codec is None:
                    codec = str(stream["codec_name"]) if stream.get("codec_name") else None
                if resolution is None:
                    w = stream.get("width")
                    h = stream.get("height")
                    if w and h:
                        resolution = f"{w}x{h}"
            elif ctype == "audio":
                has_audio = True
                if codec is None and not has_video:
                    codec = str(stream["codec_name"]) if stream.get("codec_name") else None

        return ProbeResult(
            duration_seconds=duration,
            codec=codec,
            resolution=resolution,
            bitrate_kbps=bitrate_kbps,
            has_video=has_video,
            has_audio=has_audio,
            streams=streams,
        )
