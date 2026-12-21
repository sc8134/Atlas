"""yt-dlp engine: downloads video and audio from media sites.

Uses yt-dlp as a Python library when available. Falls back gracefully with
available=False when the package is not installed. Format selection is driven
by the format_option field on the request (best, audio-only, or a resolution
string such as 720p).
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from my_engine.engine import (
    EngineRequest,
    EngineResult,
    ProgressReport,
    TransferStatus,
)

try:
    import yt_dlp

    YTDLP_AVAILABLE = True
except ImportError:
    YTDLP_AVAILABLE = False

MEDIA_HOSTNAMES: frozenset[str] = frozenset(
    {
        "youtube.com",
        "www.youtube.com",
        "youtu.be",
        "m.youtube.com",
        "vimeo.com",
        "www.vimeo.com",
        "dailymotion.com",
        "www.dailymotion.com",
        "twitch.tv",
        "www.twitch.tv",
        "soundcloud.com",
        "www.soundcloud.com",
        "bandcamp.com",
        "twitter.com",
        "www.twitter.com",
        "x.com",
        "www.x.com",
        "instagram.com",
        "www.instagram.com",
        "tiktok.com",
        "www.tiktok.com",
        "reddit.com",
        "www.reddit.com",
        "facebook.com",
        "www.facebook.com",
        "bilibili.com",
        "www.bilibili.com",
    }
)


def _format_opts(format_option: str | None) -> dict[str, Any]:
    """Translate a format option string into yt-dlp format specifiers."""
    if format_option is None or format_option == "best":
        return {"format": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best"}
    if format_option == "audio-only":
        return {
            "format": "bestaudio/best",
            "postprocessors": [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "192",
                }
            ],
        }
    match = re.match(r"(\d+)p?$", format_option)
    if match:
        height = match.group(1)
        return {
            "format": (
                f"bestvideo[height<={height}][ext=mp4]+bestaudio[ext=m4a]"
                f"/best[height<={height}][ext=mp4]/best[height<={height}]/best"
            )
        }
    return {"format": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best"}


class YtDlpEngine:
    """Download engine backed by yt-dlp for media sites."""

    def __init__(self, rate_limit_bytes: int = 0) -> None:
        self._rate_limit_bytes = rate_limit_bytes

    @property
    def name(self) -> str:
        return "yt-dlp"

    @property
    def available(self) -> bool:
        return YTDLP_AVAILABLE

    async def download(
        self,
        request: EngineRequest,
        on_progress: Callable[[ProgressReport], None] | None = None,
    ) -> EngineResult:
        if not YTDLP_AVAILABLE:
            return EngineResult(
                status=TransferStatus.FAILED,
                received_bytes=0,
                total_bytes=None,
                error="yt-dlp is not installed; run: pip install yt-dlp",
            )

        destination = request.destination
        destination.parent.mkdir(parents=True, exist_ok=True)

        format_option: str | None = getattr(request, "format_option", None)
        opts = _format_opts(format_option)

        # Extract real video title before downloading so the filename is human readable.
        real_title = await asyncio.to_thread(_extract_title, request.url)
        if real_title:
            safe_title = re.sub(r'[\\/*?:"<>|]', "_", real_title)[:180]
            destination = destination.parent / safe_title
        else:
            destination = destination.with_suffix("")

        outtmpl = str(destination) + ".%(ext)s"
        opts["outtmpl"] = outtmpl
        if self._rate_limit_bytes > 0:
            opts["ratelimit"] = self._rate_limit_bytes
        opts["quiet"] = True
        opts["no_warnings"] = True
        opts.setdefault("merge_output_format", "mp4")

        received_ref: list[int] = [0]
        total_ref: list[int | None] = [None]

        # Capture the event loop so the progress callback (which runs on a
        # worker thread inside asyncio.to_thread) can safely schedule work
        # back onto the async loop.
        loop = asyncio.get_event_loop()

        def _hook(data: dict[str, Any]) -> None:
            if data.get("status") == "downloading":
                downloaded = data.get("downloaded_bytes") or 0
                total = data.get("total_bytes") or data.get("total_bytes_estimate")
                received_ref[0] = int(downloaded)
                total_ref[0] = int(total) if total is not None else None
                if on_progress is not None:
                    report = ProgressReport(received_ref[0], total_ref[0])
                    loop.call_soon_threadsafe(on_progress, report)

        def _pp_hook(data: dict[str, Any]) -> None:
            if data.get("status") in ("started", "processing") and on_progress is not None:
                # FFmpeg post-processing: bytes have stopped incrementing.
                # Re-emit the last known byte counts so the UI stays at 100%
                # instead of freezing on 'calculating'.
                report = ProgressReport(received_ref[0], total_ref[0])
                loop.call_soon_threadsafe(on_progress, report)

        opts["progress_hooks"] = [_hook]
        opts["postprocessor_hooks"] = [_pp_hook]

        try:
            def _run_ydl() -> None:
                with yt_dlp.YoutubeDL(opts) as ydl:
                    ydl.download([request.url])

            await asyncio.to_thread(_run_ydl)
        except Exception as exc:
            return EngineResult(
                status=TransferStatus.FAILED,
                received_bytes=received_ref[0],
                total_bytes=total_ref[0],
                error=str(exc),
            )

        actual_file = _find_output(destination)
        if actual_file is None:
            return EngineResult(
                status=TransferStatus.FAILED,
                received_bytes=received_ref[0],
                total_bytes=total_ref[0],
                error="yt-dlp completed but output file was not found",
            )

        # Keep the extension yt-dlp chose (e.g. .mp4, .mp3, .webm).
        # Only rename when the destination already has the same extension;
        # otherwise update destination to match the real file so the caller
        # records the correct path.
        if actual_file != destination:
            if actual_file.suffix.lower() == destination.suffix.lower():
                actual_file.replace(destination)
            else:
                # The file has a different extension; use it as-is.
                destination = actual_file

        final_size = destination.stat().st_size if destination.exists() else received_ref[0]
        return EngineResult(
            status=TransferStatus.COMPLETED,
            received_bytes=final_size,
            total_bytes=total_ref[0] or final_size,
            destination=destination,
        )


def _extract_title(url: str) -> str | None:
    """Fetch the video title from a URL using yt-dlp without downloading."""
    if not YTDLP_AVAILABLE:
        return None
    try:
        with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "skip_download": True}) as ydl:
            info = ydl.extract_info(url, download=False)
            if isinstance(info, dict):
                return info.get("title") or info.get("fulltitle") or None
    except Exception:
        pass
    return None


def _find_output(destination: Path) -> Path | None:
    """Find the actual file yt-dlp wrote, which may have a different extension."""
    if destination.exists():
        return destination
    stem = destination.stem
    parent = destination.parent
    for candidate in parent.glob(f"{glob_escape(stem)}.*"):
        return candidate
    return None


def glob_escape(name: str) -> str:
    """Escape glob special characters in a filename stem."""
    return re.sub(r"([\[\]*?])", r"[\1]", name)
