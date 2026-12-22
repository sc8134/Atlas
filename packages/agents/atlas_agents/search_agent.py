"""Search agent: owns command.search.query and publishes event.search.completed.

Implements three backends:
  1. DuckDuckGo HTML scrape (no API key, rate limited).
  2. Local index over completed download filenames/metadata.
  3. YouTube search via yt-dlp (no API key required).

Topic ownership:
  Consumes: command.search.query
  Publishes: event.search.completed
"""

from __future__ import annotations

import asyncio
import html
import re
import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from atlas_agents.base import AgentHealth, BaseAgent
from atlas_agents.bus.envelope import MessageEnvelope
from atlas_agents.bus.topics import Topics

if TYPE_CHECKING:
    from atlas_agents.bus.message_bus import MessageBus

RATE_LIMIT_SECONDS = 2.0
DDG_URL = "https://html.duckduckgo.com/html/"
REQUEST_TIMEOUT = 10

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


class SearchAgent(BaseAgent):
    """Agent that processes command.search.query messages."""

    def __init__(self, bus: MessageBus, download_service: Any) -> None:
        super().__init__(
            name="search",
            description="Content search via DuckDuckGo, YouTube, and local index",
        )
        self._bus = bus
        self._attach_bus(bus)
        self._download_service = download_service
        self._last_external_call: float = 0.0
        self._ua_index: int = 0

    async def start(self) -> None:
        self._bus.subscribe(Topics.CMD_SEARCH_QUERY, self._handle_search_requested)
        self._logger.info("search agent started")

    async def stop(self) -> None:
        self._bus.unsubscribe(Topics.CMD_SEARCH_QUERY, self._handle_search_requested)
        self._logger.info("search agent stopped")

    async def health_check(self) -> AgentHealth:
        return self._healthy()

    def capabilities(self) -> list[str]:
        return [Topics.CMD_SEARCH_QUERY, Topics.EVT_SEARCH_COMPLETED]

    async def _handle_search_requested(self, envelope: MessageEnvelope) -> None:
        self._check_envelope_version(envelope)
        self._record_processed()
        query = str(envelope.payload.get("query", ""))
        correlation_id = envelope.correlation_id
        source_filter = str(envelope.payload.get("source", "all"))

        if not query.strip():
            self._logger.warning("command.search.query received with empty query")
            self._record_error()
            return

        self._logger.info(
            "search query: %r corr=%s source=%s", query, correlation_id, source_filter
        )
        await self._emit_task_started("search", correlation_id)

        results: list[SearchResult] = []
        t0 = time.monotonic()

        if source_filter in ("all", "local"):
            local = await asyncio.to_thread(self._search_local, query)
            results.extend(local)

        if source_filter in ("all", "duckduckgo", "web"):
            ddg = await self._search_duckduckgo(query)
            results.extend(ddg)

        if source_filter in ("all", "youtube"):
            yt = await asyncio.to_thread(self._youtube_search, query)
            results.extend(yt)

        duration = time.monotonic() - t0
        self._record_duration(duration)
        await self._emit_task_completed("search", correlation_id, duration)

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
                    }
                    for r in results
                ],
                "correlation_id": correlation_id,
            },
            source_agent=self.name,
            correlation_id=correlation_id,
        )

    def _search_local(self, query: str) -> list[SearchResult]:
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
        downloading any content.
        """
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
                results.append(SearchResult(
                    title=str(entry.get("title") or ""),
                    url=url,
                    snippet=str(entry.get("description") or "")[:200],
                    source="youtube",
                    thumbnail=thumbnail,
                    duration=duration_str,
                    view_count=view_count,
                ))
            return results
        except Exception as exc:
            self._logger.warning("YouTube search failed: %s", exc)
            return []

    def _youtube_search(self, query: str, max_results: int = 8) -> list[SearchResult]:
        """Thread-safe wrapper for youtube_search."""
        return self.youtube_search(query, max_results=max_results)
