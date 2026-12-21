"""FFmpegConverter: converts video/audio files to target formats."""

from __future__ import annotations

import asyncio
import shutil
import subprocess
from pathlib import Path

from atlas_media.domain.errors import ConversionError, FFmpegNotFoundError

SUPPORTED_VIDEO = frozenset({"mp4", "mkv", "webm"})
SUPPORTED_AUDIO = frozenset({"mp3", "aac", "flac", "wav", "ogg"})
SUPPORTED_FORMATS = SUPPORTED_VIDEO | SUPPORTED_AUDIO

RESOLUTION_PRESETS: dict[str, str] = {
    "720p": "1280x720",
    "1080p": "1920x1080",
    "4k": "3840x2160",
}


class FFmpegConverter:
    """Converts media files via FFmpeg.

    All public methods are async. The blocking subprocess is offloaded via
    asyncio.to_thread so the event loop is never stalled.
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

    async def convert(
        self,
        source: str,
        target_format: str,
        output_path: str | None = None,
        target_resolution: str | None = None,
        target_bitrate_kbps: int | None = None,
    ) -> str:
        """Convert *source* to *target_format*, returning the output file path.

        Args:
            source: Absolute path to the input file.
            target_format: One of SUPPORTED_FORMATS (e.g. "mp4", "mp3").
            output_path: Explicit output path; derived from source when None.
            target_resolution: Optional "720p", "1080p", "4k", or "WxH".
            target_bitrate_kbps: Audio/video bitrate in kbps.

        Raises:
            ConversionError: When FFmpeg exits non-zero.
            ValueError: When target_format is not supported.
        """
        if target_format not in SUPPORTED_FORMATS:
            raise ValueError(
                f"Unsupported target format '{target_format}'. "
                f"Supported: {sorted(SUPPORTED_FORMATS)}"
            )
        dest = output_path or str(Path(source).with_suffix(f".{target_format}"))
        return await asyncio.to_thread(
            self._run_convert, source, target_format, dest,
            target_resolution, target_bitrate_kbps,
        )

    async def extract_audio(
        self,
        source: str,
        target_format: str = "mp3",
        output_path: str | None = None,
        target_bitrate_kbps: int | None = None,
    ) -> str:
        """Extract the audio stream from *source* as *target_format*.

        Raises:
            ConversionError: When FFmpeg exits non-zero.
            ValueError: When target_format is not an audio format.
        """
        if target_format not in SUPPORTED_AUDIO:
            raise ValueError(
                f"'{target_format}' is not a supported audio format. "
                f"Supported: {sorted(SUPPORTED_AUDIO)}"
            )
        dest = output_path or str(Path(source).with_suffix(f".{target_format}"))
        return await asyncio.to_thread(
            self._run_extract_audio, source, target_format, dest, target_bitrate_kbps,
        )

    async def change_resolution(
        self,
        source: str,
        resolution: str,
        output_path: str | None = None,
    ) -> str:
        """Re-encode *source* to a different resolution.

        *resolution* may be a preset ("720p", "1080p", "4k") or "WxH".

        Raises:
            ConversionError: When FFmpeg exits non-zero.
            ValueError: When resolution is unrecognised.
        """
        preset = RESOLUTION_PRESETS.get(resolution.lower(), resolution)
        if "x" not in preset:
            raise ValueError(
                f"Unrecognised resolution '{resolution}'. "
                f"Use a preset ({list(RESOLUTION_PRESETS)}) or WxH format."
            )
        source_ext = Path(source).suffix.lstrip(".")
        fmt = source_ext if source_ext in SUPPORTED_VIDEO else "mp4"
        dest = output_path or str(
            Path(source).with_name(Path(source).stem + f"_{resolution}.{fmt}")
        )
        return await asyncio.to_thread(self._run_resolution, source, preset, dest, fmt)

    # ------------------------------------------------------------------
    # Blocking helpers
    # ------------------------------------------------------------------

    def _run_convert(
        self,
        source: str,
        target_format: str,
        dest: str,
        resolution: str | None,
        bitrate_kbps: int | None,
    ) -> str:
        cmd = [self._ffmpeg, "-y", "-i", source]
        if target_format in SUPPORTED_AUDIO:
            cmd += ["-vn"]
            if target_format == "mp3":
                cmd += ["-acodec", "libmp3lame"]
            elif target_format == "aac":
                cmd += ["-acodec", "aac"]
            elif target_format == "flac":
                cmd += ["-acodec", "flac"]
            elif target_format == "ogg":
                cmd += ["-acodec", "libvorbis"]
            else:
                cmd += ["-acodec", target_format]
            if bitrate_kbps:
                cmd += ["-ab", f"{bitrate_kbps}k"]
        else:
            if target_format == "mp4":
                cmd += ["-c:v", "libx264", "-c:a", "aac"]
            elif target_format == "webm":
                cmd += ["-c:v", "libvpx-vp9", "-c:a", "libopus"]
            else:
                cmd += ["-c:v", "copy", "-c:a", "copy"]
            if resolution:
                preset = RESOLUTION_PRESETS.get(resolution.lower(), resolution)
                if "x" in preset:
                    cmd += ["-vf", f"scale={preset.replace('x', ':')}"]
            if bitrate_kbps:
                cmd += ["-b:v", f"{bitrate_kbps}k"]
        cmd.append(dest)
        self._execute(cmd, source)
        return dest

    def _run_extract_audio(
        self,
        source: str,
        target_format: str,
        dest: str,
        bitrate_kbps: int | None,
    ) -> str:
        cmd = [self._ffmpeg, "-y", "-i", source, "-vn"]
        if target_format == "mp3":
            cmd += ["-acodec", "libmp3lame"]
        elif target_format == "aac":
            cmd += ["-acodec", "aac"]
        elif target_format == "flac":
            cmd += ["-acodec", "flac"]
        elif target_format == "ogg":
            cmd += ["-acodec", "libvorbis"]
        else:
            cmd += ["-acodec", target_format]
        if bitrate_kbps:
            cmd += ["-ab", f"{bitrate_kbps}k"]
        cmd.append(dest)
        self._execute(cmd, source)
        return dest

    def _run_resolution(self, source: str, preset: str, dest: str, fmt: str) -> str:
        scale = preset.replace("x", ":")
        # Stream copy cannot be combined with a scale filter; always re-encode
        # so non-mp4 containers also honour the requested resolution.
        audio_codec = "aac" if fmt == "mp4" else "libvorbis"
        video_codec = "libx264" if fmt == "mp4" else "libvpx-vp9"
        cmd = [
            self._ffmpeg, "-y", "-i", source,
            "-vf", f"scale={scale}",
            "-c:v", video_codec,
            "-c:a", audio_codec,
            dest,
        ]
        self._execute(cmd, source)
        return dest

    def _execute(self, cmd: list[str], source: str) -> None:
        try:
            result = subprocess.run(cmd, capture_output=True, timeout=600)
        except subprocess.TimeoutExpired as exc:
            raise ConversionError(f"FFmpeg timed out processing {source}") from exc
        except OSError as exc:
            raise ConversionError(f"FFmpeg failed to launch: {exc}") from exc
        if result.returncode != 0:
            stderr = result.stderr.decode("utf-8", errors="replace")
            raise ConversionError(
                f"FFmpeg exited {result.returncode} for {source}: {stderr[-500:]}"
            )
