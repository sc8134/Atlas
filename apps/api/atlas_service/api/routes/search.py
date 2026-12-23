"""Media search and inspection endpoints.

GET  /api/v1/search/media   -- search YouTube, SoundCloud, or web
POST /api/v1/search/inspect -- extract format metadata for a media URL

These routes coexist with the existing GET /api/v1/search route in ai.py
(which uses the 'q' and 'source' parameters) by operating under the
/search prefix at distinct path suffixes: /media and /inspect.
"""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import socket
import urllib.parse
import uuid
from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, Query, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from atlas_service.api.bus_helpers import _await_bus_reply

if TYPE_CHECKING:
    from atlas_agents.bus.message_bus import MessageBus

logger = logging.getLogger(__name__)

REPLY_TIMEOUT_SECONDS: float = 10.0
RATE_LIMIT_SECONDS: float = 2.0
LOCK_ACQUIRE_TIMEOUT: float = 1.0

# Private/loopback hostnames that must never be passed to yt-dlp.
_BLOCKED_HOSTNAMES = frozenset({"localhost", "127.0.0.1", "0.0.0.0", "::1"})

# Per-platform rate-limiting state shared across requests within one process.
_platform_locks: dict[str, asyncio.Lock] = {}
_platform_last_call: dict[str, float] = {}


def _get_platform_lock(platform: str) -> asyncio.Lock:
    """Return (or create) the asyncio.Lock for the given platform."""
    if platform not in _platform_locks:
        _platform_locks[platform] = asyncio.Lock()
    return _platform_locks[platform]


def _validate_inspect_url(url: str) -> str | None:
    """Return an error message if *url* should be rejected, else None.

    Checks:
    - Scheme must be http or https.
    - Hostname must not be a known loopback/private/link-local address.
    DNS failures are allowed through (we do not block on DNS errors).
    """
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return f"URL scheme '{parsed.scheme}' is not allowed; use http or https."

    hostname = parsed.hostname or ""
    if not hostname:
        return "URL has no hostname."

    if hostname.lower() in _BLOCKED_HOSTNAMES:
        return f"Requests to '{hostname}' are not allowed."

    # Attempt to resolve and check the IP range.
    try:
        resolved_ip = socket.gethostbyname(hostname)
        addr = ipaddress.ip_address(resolved_ip)
        if addr.is_private or addr.is_loopback or addr.is_link_local:
            return f"Requests to private/loopback address '{resolved_ip}' are not allowed."
    except (socket.gaierror, ValueError):
        # DNS failure or unresolvable: allow through.
        pass

    return None


# --- Pydantic models -------------------------------------------------------


class FormatInfo(BaseModel):
    """One downloadable format entry extracted by yt-dlp."""

    format_id: str
    ext: str
    resolution: str
    vcodec: str | None
    acodec: str | None
    filesize_approx: int | None
    tbr_kbps: float | None
    is_video: bool
    is_audio: bool
    label: str


class MediaSearchResult(BaseModel):
    """A single search result from the media search endpoint."""

    title: str
    url: str
    thumbnail_url: str | None
    duration_seconds: int | None
    view_count: int | None
    channel: str | None
    platform: str
    description_short: str | None


class MediaSearchResponse(BaseModel):
    """Response envelope for GET /api/v1/search/media."""

    query: str
    results: list[MediaSearchResult]


class MediaInspectRequest(BaseModel):
    """Body for POST /api/v1/search/inspect."""

    url: str = Field(..., min_length=1, max_length=2048)


class MediaInspectResult(BaseModel):
    """Full media metadata returned by the inspect endpoint."""

    title: str
    thumbnail_url: str | None
    duration_seconds: int | None
    description: str | None
    uploader: str | None
    formats: list[FormatInfo]
    best_video: FormatInfo | None
    best_audio: FormatInfo | None
    best_combined: FormatInfo | None


# --- Result mapping --------------------------------------------------------


def _map_result(raw: dict[str, Any]) -> MediaSearchResult:
    """Convert a raw bus result dict to a :class:`MediaSearchResult`."""
    source: str = str(raw.get("source") or "web")
    duration_raw = raw.get("duration") or ""
    duration_seconds: int | None = None
    if duration_raw and isinstance(duration_raw, str) and duration_raw.strip():
        # Parse "H:MM:SS" or "M:SS" strings back to seconds
        try:
            parts = duration_raw.strip().split(":")
            if len(parts) == 3:  # noqa: PLR2004
                duration_seconds = int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
            elif len(parts) == 2:  # noqa: PLR2004
                duration_seconds = int(parts[0]) * 60 + int(parts[1])
        except (ValueError, IndexError):
            duration_seconds = None
    elif isinstance(duration_raw, int | float) and duration_raw:
        duration_seconds = int(duration_raw)

    snippet = str(raw.get("snippet") or "")
    channel = raw.get("channel") or raw.get("uploader") or None
    return MediaSearchResult(
        title=str(raw.get("title") or ""),
        url=str(raw.get("url") or ""),
        thumbnail_url=str(raw.get("thumbnail") or "") or None,
        duration_seconds=duration_seconds,
        view_count=int(raw.get("view_count") or 0) or None,
        channel=str(channel) if channel else None,
        platform=source,
        description_short=snippet[:200] if snippet else None,
    )


# --- Router factory --------------------------------------------------------


def media_search_router(bus: MessageBus) -> APIRouter:
    """Build the media search and inspect router."""

    router = APIRouter(prefix="/search", tags=["media-search"])

    @router.get(
        "/media",
        response_model=MediaSearchResponse,
        status_code=status.HTTP_200_OK,
        summary="Search media across platforms",
    )
    async def search_media(
        q: str = Query(..., min_length=1, max_length=500),
        platform: str = Query(default="all"),
        limit: int = Query(default=12, ge=1, le=50),
    ) -> MediaSearchResponse:
        """Search YouTube, SoundCloud, or the web and return structured results."""
        effective_platform = platform.lower()

        # Per-platform rate limiting
        lock = _get_platform_lock(effective_platform)
        acquired: bool = False
        try:
            await asyncio.wait_for(lock.acquire(), timeout=LOCK_ACQUIRE_TIMEOUT)
            acquired = True
        except TimeoutError:
            acquired = False

        if not acquired:
            retry_after = int(RATE_LIMIT_SECONDS)
            return JSONResponse(  # type: ignore[return-value]
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={"detail": "Rate limit exceeded for this platform. Try again shortly."},
                headers={"Retry-After": str(retry_after)},
            )

        try:
            import time as _time  # noqa: PLC0415

            last = _platform_last_call.get(effective_platform, 0.0)
            gap = _time.monotonic() - last
            if gap < RATE_LIMIT_SECONDS:
                await asyncio.sleep(RATE_LIMIT_SECONDS - gap)
            _platform_last_call[effective_platform] = _time.monotonic()

            correlation_id = uuid.uuid4().hex
            captured = await _await_bus_reply(
                bus,
                "command.search.query",
                "event.search.completed",
                {"query": q, "source": effective_platform, "limit": limit},
                correlation_id,
                source_agent="api.search",
            )
        finally:
            lock.release()

        if captured is None:
            return MediaSearchResponse(query=q, results=[])

        raw_results: list[dict[str, Any]] = list(captured.get("results", []))
        return MediaSearchResponse(
            query=q,
            results=[_map_result(r) for r in raw_results],
        )

    @router.post(
        "/inspect",
        response_model=MediaInspectResult,
        status_code=status.HTTP_200_OK,
        summary="Inspect media URL and return available formats",
    )
    async def inspect_media(body: MediaInspectRequest) -> MediaInspectResult:
        """Extract format metadata for a media URL via the SearchAgent."""
        # SSRF guard: validate scheme and reject private/loopback IPs.
        validation_error = _validate_inspect_url(body.url)
        if validation_error:
            return JSONResponse(  # type: ignore[return-value]
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                content={"detail": validation_error},
            )

        correlation_id = uuid.uuid4().hex
        captured = await _await_bus_reply(
            bus,
            "command.search.inspect",
            "event.search.inspect_completed",
            {"url": body.url},
            correlation_id,
            source_agent="api.search",
        )

        if captured is None:
            return JSONResponse(  # type: ignore[return-value]
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                content={"detail": "Inspection timed out"},
            )

        if "error" in captured:
            return JSONResponse(  # type: ignore[return-value]
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                content={"detail": str(captured["error"])},
            )

        def _to_format(raw: dict[str, Any]) -> FormatInfo:
            return FormatInfo(
                format_id=str(raw.get("format_id") or ""),
                ext=str(raw.get("ext") or ""),
                resolution=str(raw.get("resolution") or ""),
                vcodec=raw.get("vcodec"),
                acodec=raw.get("acodec"),
                filesize_approx=raw.get("filesize_approx"),
                tbr_kbps=raw.get("tbr_kbps"),
                is_video=bool(raw.get("is_video", False)),
                is_audio=bool(raw.get("is_audio", False)),
                label=str(raw.get("label") or ""),
            )

        raw_formats: list[dict[str, Any]] = list(captured.get("formats") or [])
        formats = [_to_format(f) for f in raw_formats]

        best_video_raw = captured.get("best_video")
        best_audio_raw = captured.get("best_audio")
        best_combined_raw = captured.get("best_combined")

        return MediaInspectResult(
            title=str(captured.get("title") or ""),
            thumbnail_url=captured.get("thumbnail_url"),
            duration_seconds=captured.get("duration_seconds"),
            description=captured.get("description"),
            uploader=captured.get("uploader"),
            formats=formats,
            best_video=_to_format(best_video_raw) if best_video_raw else None,
            best_audio=_to_format(best_audio_raw) if best_audio_raw else None,
            best_combined=_to_format(best_combined_raw) if best_combined_raw else None,
        )

    return router
