"""Search agent: owns command.search.query, command.search.inspect.

Publishes event.search.completed and event.search.inspect_completed.

Implements four backends:
  1. DuckDuckGo HTML scrape (no API key, rate limited).
  2. Local index over completed download filenames/metadata.
  3. YouTube search via yt-dlp (no API key required).
  4. SoundCloud search via yt-dlp (no API key required).

Topic ownership:
  Consumes: command.search.query, command.search.inspect
  Publishes: event.search.completed, event.search.inspect_completed
"""

from __future__ import annotations

import asyncio
import html
import re
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, TypedDict

from atlas_agents.base import AgentHealth, BaseAgent
from atlas_agents.bus.envelope import MessageEnvelope
from atlas_agents.bus.topics import Topics

if TYPE_CHECKING:
    from atlas_agents.bus.message_bus import MessageBus

RATE_LIMIT_SECONDS = 2.0
DDG_URL = "https://html.duckduckgo.com/html/"
REQUEST_TIMEOUT = 10
SEARCH_CACHE_TTL = 300.0
SEARCH_CACHE_MAX_SIZE = 256

USER_AGENTS = [
    (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
        "(KHTML, like Gecko) Version/17.4 Safari/605.1.15"
    ),
]


class FormatInfo(TypedDict):
    """Describes one downloadable format extracted by yt-dlp."""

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


class MediaInspectResult(TypedDict):
    """Full media metadata returned by :meth:`SearchAgent.media_inspect`."""

    title: str
    thumbnail_url: str | None
    duration_seconds: int | None
    description: str | None
    uploader: str | None
    formats: list[FormatInfo]
    best_video: FormatInfo | None
    best_audio: FormatInfo | None
    best_combined: FormatInfo | None


@dataclass(slots=True)
class SearchResult:
    """A single result returned by a search backend."""

    title: str
    url: str
    snippet: str
    source: str
    thumbnail: str = field(default="")
    duration: str = field(default="")
    view_count: int = field(default=0)
    channel: str | None = field(default=None)


def _is_codec_present(codec: str | None) -> bool:
    """Return True when codec is a real codec string, not absent/unknown."""
    if not codec:
        return False
    return codec.lower() not in ("none", "unknown")


def _build_format_info(entry: dict[str, Any]) -> FormatInfo:
    """Convert a raw yt-dlp format dict into a :class:`FormatInfo`."""
    vcodec: str | None = entry.get("vcodec") or None
    acodec: str | None = entry.get("acodec") or None
    height: int | None = entry.get("height")
    tbr: float | None = entry.get("tbr")
    ext: str = str(entry.get("ext") or "unknown")
    filesize: int | None = entry.get("filesize") or entry.get("filesize_approx")

    is_video = _is_codec_present(vcodec)
    is_audio = _is_codec_present(acodec)

    resolution = f"{height}p" if height else "audio"

    if is_video:
        label = f"{resolution} {ext.upper()}"
    else:
        kbps_part = f" {round(tbr)}kbps" if tbr else ""
        label = f"Audio {ext.upper()}{kbps_part}"

    return FormatInfo(
        format_id=str(entry.get("format_id") or ""),
        ext=ext,
        resolution=resolution,
        vcodec=vcodec if _is_codec_present(vcodec) else None,
        acodec=acodec if _is_codec_present(acodec) else None,
        filesize_approx=int(filesize) if filesize else None,
        tbr_kbps=float(tbr) if tbr else None,
        is_video=is_video,
        is_audio=is_audio,
        label=label,
    )


class SearchAgent(BaseAgent):
    """Agent that processes command.search.query and command.search.inspect messages."""

    def __init__(self, bus: MessageBus, download_service: Any) -> None:
        super().__init__(
            name="search",
            description=(
                "Content search via DuckDuckGo, YouTube, SoundCloud, "
                "local index, and media inspection"
            ),
        )
        self._bus = bus
        self._attach_bus(bus)
        self._download_service = download_service
        self._last_external_call: float = 0.0
        self._last_yt_call: float = 0.0
        self._last_sc_call: float = 0.0
        self._ua_index: int = 0
        # LRU cache capped at SEARCH_CACHE_MAX_SIZE entries.
        # key = "query::source", value = (timestamp, results)
        self._search_cache: OrderedDict[str, tuple[float, list[SearchResult]]] = OrderedDict()
        # Per-key locks prevent concurrent misses writing the same key twice.
        self._cache_locks: dict[str, asyncio.Lock] = {}

    def _get_cache_lock(self, key: str) -> asyncio.Lock:
        """Return (or create) the per-key asyncio.Lock."""
        if key not in self._cache_locks:
            self._cache_locks[key] = asyncio.Lock()
        return self._cache_locks[key]

    def _cache_put(self, key: str, results: list[SearchResult]) -> None:
        """Insert *key* into the LRU cache, evicting the oldest entry if full."""
        self._search_cache[key] = (time.monotonic(), results)
        self._search_cache.move_to_end(key)
        while len(self._search_cache) > SEARCH_CACHE_MAX_SIZE:
            self._search_cache.popitem(last=False)

    async def start(self) -> None:
        """Subscribe to bus topics."""
        self._bus.subscribe(Topics.CMD_SEARCH_QUERY, self._handle_search_requested)
        self._bus.subscribe("command.search.inspect", self._handle_inspect_requested)
        self._logger.info("search agent started")

    async def stop(self) -> None:
        """Unsubscribe from all topics."""
        self._bus.unsubscribe(Topics.CMD_SEARCH_QUERY, self._handle_search_requested)
        self._bus.unsubscribe("command.search.inspect", self._handle_inspect_requested)
        self._logger.info("search agent stopped")

    async def health_check(self) -> AgentHealth:
        """Return current agent health."""
        return self._healthy()

    def capabilities(self) -> list[str]:
        """Return handled topics."""
        return [
            Topics.CMD_SEARCH_QUERY,
            "command.search.inspect",
            Topics.EVT_SEARCH_COMPLETED,
            "event.search.inspect_completed",
            "command.soundcloud.search",
            "event.soundcloud.search_completed",
        ]

    # ------------------------------------------------------------------
    # Handlers
    # ------------------------------------------------------------------

    async def _handle_search_requested(self, envelope: MessageEnvelope) -> None:
        """Handle command.search.query and publish event.search.completed."""
        self._check_envelope_version(envelope)
        self._record_processed()
        query = str(envelope.payload.get("query", ""))
        correlation_id = envelope.correlation_id

        # Accept 'platform' as an alias for 'source'
        source_filter = str(
            envelope.payload.get("source")
            or envelope.payload.get("platform")
            or "all"
        )
        # Normalise platform names to source names
        _platform_map: dict[str, str] = {
            "youtube": "youtube",
            "yt": "youtube",
            "soundcloud": "soundcloud",
            "sc": "soundcloud",
            "web": "duckduckgo",
            "duckduckgo": "duckduckgo",
            "local": "local",
            "all": "all",
        }
        source_filter = _platform_map.get(source_filter.lower(), source_filter)

        limit: int = int(envelope.payload.get("limit", 8))

        if not query.strip():
            self._logger.warning("command.search.query received with empty query")
            self._record_error()
            return

        self._logger.info(
            "search query: %r corr=%s source=%s", query, correlation_id, source_filter
        )
        await self._emit_task_started("search", correlation_id)

        cache_key = f"{query}::{source_filter}"

        # Use a per-key lock to prevent concurrent misses writing the same key.
        async with self._get_cache_lock(cache_key):
            cached = self._search_cache.get(cache_key)
            if cached is not None:
                ts, cached_results = cached
                if (time.monotonic() - ts) < SEARCH_CACHE_TTL:
                    # Move to end to mark as recently used.
                    self._search_cache.move_to_end(cache_key)
                    self._logger.debug("search cache hit for %r", cache_key)
                    await self._bus.publish(
                        Topics.EVT_SEARCH_COMPLETED,
                        {
                            "query": query,
                            "results": [
                                {
                                    "title": r.title,
                                    "url": r.url,
                                    "snippet": r.snippet,
                                    "source": r.source,
                                    "thumbnail": r.thumbnail,
                                    "duration": r.duration,
                                    "view_count": r.view_count,
                                    "channel": r.channel,
                                }
                                for r in cached_results
                            ],
                            "correlation_id": correlation_id,
                            "cached": True,
                        },
                        source_agent=self.name,
                        correlation_id=correlation_id,
                    )
                    return

            results: list[SearchResult] = []
            t0 = time.monotonic()

            # Backend per-call timeout: external backends (DDG, YT, SC) should
            # not delay the reply beyond what the API caller is willing to wait.
            # Local search is fast; external ones are capped individually so a
            # single slow backend cannot block local results from being returned.
            # Keep this well below ACTION_WAIT_SECONDS (10s) so the reply always
            # arrives before the API caller times out.
            EXTERNAL_BACKEND_TIMEOUT = 5.0

            async def _safe_local() -> list[SearchResult]:
                return await asyncio.to_thread(self._search_local, query)

            async def _safe_ddg() -> list[SearchResult]:
                try:
                    return await asyncio.wait_for(
                        self._search_duckduckgo(query),
                        timeout=EXTERNAL_BACKEND_TIMEOUT,
                    )
                except (TimeoutError, asyncio.TimeoutError):
                    self._logger.warning("DuckDuckGo search timed out")
                    return []

            async def _safe_yt() -> list[SearchResult]:
                try:
                    return await asyncio.wait_for(
                        asyncio.to_thread(self._youtube_search, query, min(limit, 8)),
                        timeout=EXTERNAL_BACKEND_TIMEOUT,
                    )
                except (TimeoutError, asyncio.TimeoutError):
                    self._logger.warning("YouTube search timed out")
                    return []

            async def _safe_sc() -> list[SearchResult]:
                try:
                    return await asyncio.wait_for(
                        asyncio.to_thread(self._soundcloud_search, query, min(limit, 8)),
                        timeout=EXTERNAL_BACKEND_TIMEOUT,
                    )
                except (TimeoutError, asyncio.TimeoutError):
                    self._logger.warning("SoundCloud search timed out")
                    return []

            tasks = []
            if source_filter in ("all", "local"):
                tasks.append(_safe_local())
            if source_filter in ("all", "duckduckgo", "web"):
                tasks.append(_safe_ddg())
            if source_filter in ("all", "youtube"):
                tasks.append(_safe_yt())
            if source_filter in ("all", "soundcloud"):
                tasks.append(_safe_sc())

            backend_results = await asyncio.gather(*tasks, return_exceptions=False)
            for batch in backend_results:
                results.extend(batch)

            duration = time.monotonic() - t0
            self._record_duration(duration)
            await self._emit_task_completed("search", correlation_id, duration)

            # Store in LRU cache.
            self._cache_put(cache_key, results)

        await self._bus.publish(
            Topics.EVT_SEARCH_COMPLETED,
            {
                "query": query,
                "results": [
                    {
                        "title": r.title,
                        "url": r.url,
                        "snippet": r.snippet,
                        "source": r.source,
                        "thumbnail": r.thumbnail,
                        "duration": r.duration,
                        "view_count": r.view_count,
                        "channel": r.channel,
                    }
                    for r in results
                ],
                "correlation_id": correlation_id,
                "cached": False,
            },
            source_agent=self.name,
            correlation_id=correlation_id,
        )

    async def _handle_inspect_requested(self, envelope: MessageEnvelope) -> None:
        """Handle command.search.inspect and publish event.search.inspect_completed."""
        self._check_envelope_version(envelope)
        self._record_processed()
        url = str(envelope.payload.get("url", ""))
        correlation_id = envelope.correlation_id

        if not url.strip():
            self._logger.warning("command.search.inspect received with empty url")
            self._record_error()
            return

        self._logger.info("inspect url: %r corr=%s", url, correlation_id)
        await self._emit_task_started("inspect", correlation_id)

        t0 = time.monotonic()
        try:
            result = await asyncio.to_thread(self.media_inspect, url)
            duration = time.monotonic() - t0
            self._record_duration(duration)
            await self._emit_task_completed("inspect", correlation_id, duration)
            await self._bus.publish(
                "event.search.inspect_completed",
                {"url": url, "correlation_id": correlation_id, **result},
                source_agent=self.name,
                correlation_id=correlation_id,
            )
        except Exception as exc:
            duration = time.monotonic() - t0
            self._record_error()
            await self._emit_task_failed("inspect", correlation_id, str(exc))
            await self._bus.publish(
                "event.search.inspect_completed",
                {
                    "url": url,
                    "correlation_id": correlation_id,
                    "error": str(exc),
                },
                source_agent=self.name,
                correlation_id=correlation_id,
            )

    # ------------------------------------------------------------------
    # Search backends
    # ------------------------------------------------------------------

    def _search_local(self, query: str) -> list[SearchResult]:
        """Search the local download index for completed items matching query."""
        results: list[SearchResult] = []
        try:
            downloads = self._download_service.list_downloads(status="completed")
            q = query.lower()
            for dl in downloads:
                if q in str(dl.filename).lower() or q in str(dl.url).lower():
                    results.append(SearchResult(
                        title=str(dl.filename),
                        url=str(dl.url),
                        snippet=f"Local file: {dl.destination}",
                        source="local",
                    ))
        except Exception as exc:
            self._logger.warning("local search error: %s", exc)
        return results

    async def _search_duckduckgo(self, query: str) -> list[SearchResult]:
        """Search DuckDuckGo and return structured results."""
        elapsed = time.monotonic() - self._last_external_call
        if elapsed < RATE_LIMIT_SECONDS:
            await asyncio.sleep(RATE_LIMIT_SECONDS - elapsed)
        self._last_external_call = time.monotonic()
        try:
            return await asyncio.to_thread(self._fetch_ddg, query)
        except Exception as exc:
            self._logger.warning("DuckDuckGo search failed: %s", exc)
            return []

    def _fetch_ddg(self, query: str) -> list[SearchResult]:
        """Fetch and parse DuckDuckGo HTML results."""
        import requests  # noqa: PLC0415

        ua = USER_AGENTS[self._ua_index % len(USER_AGENTS)]
        self._ua_index += 1
        headers = {
            "User-Agent": ua,
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "en-US,en;q=0.9",
        }
        resp = requests.post(
            DDG_URL,
            data={"q": query, "b": "", "kl": "us-en"},
            headers=headers,
            timeout=REQUEST_TIMEOUT,
            allow_redirects=True,
        )
        resp.raise_for_status()

        results: list[SearchResult] = []
        block_pattern = re.compile(
            r'<a[^>]+class="[^"]*result__a[^"]*"[^>]+href="([^"]+)"[^>]*>(.*?)</a>'
            r'.*?<a[^>]+class="[^"]*result__snippet[^"]*"[^>]*>(.*?)</a>',
            re.DOTALL,
        )
        for match in block_pattern.finditer(resp.text):
            raw_url = html.unescape(match.group(1).strip())
            raw_title = re.sub(r"<[^>]+>", "", match.group(2)).strip()
            raw_snippet = re.sub(r"<[^>]+>", "", match.group(3)).strip()
            url_clean = raw_url
            uddg = re.search(r"uddg=([^&]+)", raw_url)
            if uddg:
                from urllib.parse import unquote  # noqa: PLC0415

                url_clean = unquote(uddg.group(1))
            if url_clean and raw_title:
                results.append(SearchResult(
                    title=html.unescape(raw_title),
                    url=url_clean,
                    snippet=html.unescape(raw_snippet),
                    source="duckduckgo",
                ))
        return results[:10]

    def youtube_search(self, query: str, max_results: int = 8) -> list[SearchResult]:
        """Search YouTube using yt-dlp and return structured results.

        Uses ``ytsearch{n}:query`` to retrieve video metadata without
        downloading any content. Respects the per-platform rate limit of
        :data:`RATE_LIMIT_SECONDS` between consecutive calls.
        """
        elapsed = time.monotonic() - self._last_yt_call
        if elapsed < RATE_LIMIT_SECONDS:
            time.sleep(RATE_LIMIT_SECONDS - elapsed)
        self._last_yt_call = time.monotonic()

        try:
            import yt_dlp  # noqa: PLC0415

            ydl_opts = {
                "quiet": True,
                "no_warnings": True,
                "extract_flat": True,
                "skip_download": True,
            }
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(
                    f"ytsearch{max_results}:{query}",
                    download=False,
                )
            entries = info.get("entries", []) if info else []
            results: list[SearchResult] = []
            for entry in entries:
                if not entry:
                    continue
                video_id = entry.get("id", "")
                url = entry.get("url") or entry.get("webpage_url") or (
                    f"https://www.youtube.com/watch?v={video_id}" if video_id else ""
                )
                if not url:
                    continue
                thumbnails = entry.get("thumbnails") or []
                thumbnail = ""
                if thumbnails:
                    thumbnail = str(thumbnails[-1].get("url", ""))
                elif video_id:
                    thumbnail = f"https://img.youtube.com/vi/{video_id}/mqdefault.jpg"
                duration_secs = entry.get("duration") or 0
                duration_str = ""
                if duration_secs:
                    h = int(duration_secs) // 3600
                    m = (int(duration_secs) % 3600) // 60
                    s = int(duration_secs) % 60
                    duration_str = (
                        f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"
                    )
                view_count = int(entry.get("view_count") or 0)
                channel = entry.get("channel") or entry.get("uploader") or None
                results.append(SearchResult(
                    title=str(entry.get("title") or ""),
                    url=url,
                    snippet=str(entry.get("description") or "")[:200],
                    source="youtube",
                    thumbnail=thumbnail,
                    duration=duration_str,
                    view_count=view_count,
                    channel=str(channel) if channel else None,
                ))
            return results
        except Exception as exc:
            self._logger.warning("YouTube search failed: %s", exc)
            return []

    def soundcloud_search(self, query: str, max_results: int = 8) -> list[SearchResult]:
        """Search SoundCloud using yt-dlp and return structured results.

        Uses ``scsearch{n}:query`` to retrieve track metadata without
        downloading any content. Respects the per-platform rate limit of
        :data:`RATE_LIMIT_SECONDS` between consecutive calls.
        """
        elapsed = time.monotonic() - self._last_sc_call
        if elapsed < RATE_LIMIT_SECONDS:
            time.sleep(RATE_LIMIT_SECONDS - elapsed)
        self._last_sc_call = time.monotonic()

        try:
            import yt_dlp  # noqa: PLC0415

            ydl_opts = {
                "quiet": True,
                "no_warnings": True,
                "extract_flat": True,
                "skip_download": True,
            }
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(
                    f"scsearch{max_results}:{query}",
                    download=False,
                )
            entries = info.get("entries", []) if info else []
            results: list[SearchResult] = []
            for entry in entries:
                if not entry:
                    continue
                url = entry.get("url") or entry.get("webpage_url") or ""
                if not url:
                    continue
                thumbnails = entry.get("thumbnails") or []
                thumbnail = str(thumbnails[-1].get("url", "")) if thumbnails else ""
                duration_secs = entry.get("duration") or 0
                duration_str = ""
                if duration_secs:
                    h = int(duration_secs) // 3600
                    m = (int(duration_secs) % 3600) // 60
                    s = int(duration_secs) % 60
                    duration_str = (
                        f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"
                    )
                view_count = int(entry.get("view_count") or 0)
                channel = entry.get("channel") or entry.get("uploader") or None
                results.append(SearchResult(
                    title=str(entry.get("title") or ""),
                    url=url,
                    snippet=str(entry.get("description") or "")[:200],
                    source="soundcloud",
                    thumbnail=thumbnail,
                    duration=duration_str,
                    view_count=view_count,
                    channel=str(channel) if channel else None,
                ))
            return results
        except Exception as exc:
            self._logger.warning("SoundCloud search failed: %s", exc)
            return []

    def media_inspect(self, url: str) -> MediaInspectResult:
        """Extract full media metadata and available formats for a given URL.

        Calls yt-dlp with ``skip_download=True`` to retrieve all available
        formats without transferring any media content.

        Returns a :class:`MediaInspectResult` dict with keys:
        - title, thumbnail_url, duration_seconds, description, uploader
        - formats: list of :class:`FormatInfo` for every available format
        - best_video: highest-bitrate video-only format
        - best_audio: highest-bitrate audio-only format
        - best_combined: highest-bitrate muxed (video+audio) format
        """
        import yt_dlp  # noqa: PLC0415

        ydl_opts = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)

        if not info:
            raise ValueError(f"yt-dlp returned no info for URL: {url}")

        raw_formats: list[dict[str, Any]] = info.get("formats") or []
        formats: list[FormatInfo] = [_build_format_info(f) for f in raw_formats]

        best_video: FormatInfo | None = None
        best_audio: FormatInfo | None = None
        best_combined: FormatInfo | None = None

        for fmt in formats:
            tbr = fmt["tbr_kbps"] or 0.0
            has_video = fmt["is_video"]
            has_audio = fmt["is_audio"]
            if has_video and not has_audio:
                if best_video is None or tbr > (best_video["tbr_kbps"] or 0.0):
                    best_video = fmt
            elif has_audio and not has_video:
                if best_audio is None or tbr > (best_audio["tbr_kbps"] or 0.0):
                    best_audio = fmt
            elif has_video and has_audio:
                if best_combined is None or tbr > (best_combined["tbr_kbps"] or 0.0):
                    best_combined = fmt

        thumbnails: list[dict[str, Any]] = info.get("thumbnails") or []
        thumbnail_url: str | None = None
        if thumbnails:
            thumbnail_url = str(thumbnails[-1].get("url", "")) or None

        duration_raw = info.get("duration")
        duration_seconds: int | None = int(duration_raw) if duration_raw else None

        return MediaInspectResult(
            title=str(info.get("title") or ""),
            thumbnail_url=thumbnail_url,
            duration_seconds=duration_seconds,
            description=str(info.get("description") or "") or None,
            uploader=str(info.get("uploader") or "") or None,
            formats=formats,
            best_video=best_video,
            best_audio=best_audio,
            best_combined=best_combined,
        )

    # ------------------------------------------------------------------
    # Private thread-safe wrappers
    # ------------------------------------------------------------------

    def _youtube_search(self, query: str, max_results: int = 8) -> list[SearchResult]:
        """Thread-safe wrapper for :meth:`youtube_search`."""
        return self.youtube_search(query, max_results=max_results)

    def _soundcloud_search(self, query: str, max_results: int = 8) -> list[SearchResult]:
        """Thread-safe wrapper for :meth:`soundcloud_search`."""
        return self.soundcloud_search(query, max_results=max_results)
