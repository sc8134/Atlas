"""Browser agent: owns command.browser.fetch and discovers downloadable resources.

Fetches a URL, parses HTML, and publishes event.browser.resource_discovered for
each downloadable link found. Non-fatal when the page cannot be fetched.

Topic ownership:
  Consumes: command.browser.fetch
  Publishes: event.browser.resource_discovered
"""

from __future__ import annotations

import asyncio
import html
import re
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING
from urllib.parse import urljoin, urlparse

from atlas_agents.base import AgentHealth, BaseAgent
from atlas_agents.bus.envelope import MessageEnvelope
from atlas_agents.bus.topics import Topics

if TYPE_CHECKING:
    from atlas_agents.bus.message_bus import MessageBus

REQUEST_TIMEOUT = 15
MAX_RESOURCES = 100

USER_AGENTS = [
    (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
    ),
    (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
        "(KHTML, like Gecko) Version/17.4 Safari/605.1.15"
    ),
]

DOWNLOADABLE_EXT = frozenset({
    ".mp4", ".mkv", ".webm", ".avi", ".mov", ".flv",
    ".mp3", ".aac", ".flac", ".wav", ".ogg",
    ".zip", ".tar", ".gz", ".7z", ".rar", ".bz2",
    ".pdf", ".epub", ".doc", ".docx", ".xls", ".xlsx",
    ".exe", ".dmg", ".pkg", ".deb", ".rpm",
    ".jpg", ".jpeg", ".png", ".gif", ".webp",
})


@dataclass(slots=True)
class DiscoveredResource:
    """A single downloadable resource found on a page."""

    url: str
    resource_type: str
    link_text: str


class BrowserAgent(BaseAgent):
    """Agent that fetches pages and discovers downloadable resources."""

    def __init__(self, bus: MessageBus) -> None:
        super().__init__(
            name="browser",
            description="Discovers downloadable resources from web pages",
        )
        self._bus = bus
        self._attach_bus(bus)
        self._ua_index: int = 0

    async def start(self) -> None:
        self._bus.subscribe(Topics.CMD_BROWSER_FETCH, self._handle_fetch)
        self._logger.info("browser agent started")

    async def stop(self) -> None:
        self._bus.unsubscribe(Topics.CMD_BROWSER_FETCH, self._handle_fetch)
        self._logger.info("browser agent stopped")

    async def health_check(self) -> AgentHealth:
        return self._healthy()

    def capabilities(self) -> list[str]:
        return [Topics.CMD_BROWSER_FETCH, Topics.BROWSER_RESOURCE_DISCOVERED]

    async def _handle_fetch(self, envelope: MessageEnvelope) -> None:
        self._check_envelope_version(envelope)
        self._record_processed()
        url = str(envelope.payload.get("url", ""))
        correlation_id = envelope.correlation_id
        auth_header = str(envelope.payload.get("auth_header", ""))

        if not url:
            self._record_error()
            return

        self._logger.info("browser fetch: %s corr=%s", url, correlation_id)
        await self._emit_task_started("browser_fetch", correlation_id)
        t0 = time.monotonic()

        try:
            resources = await asyncio.to_thread(self._fetch_and_parse, url, auth_header)
        except Exception as exc:
            self._record_error()
            self._logger.warning("page fetch failed for %s: %s", url, exc)
            await self._emit_task_failed("browser_fetch", correlation_id, str(exc))
            await self._bus.publish(
                Topics.BROWSER_RESOURCE_DISCOVERED,
                {"source_url": url, "resources": [], "error": str(exc),
                 "correlation_id": correlation_id},
                source_agent=self.name,
                correlation_id=correlation_id,
            )
            return

        duration = time.monotonic() - t0
        self._record_duration(duration)
        await self._emit_task_completed("browser_fetch", correlation_id, duration)

        for resource in resources[:MAX_RESOURCES]:
            await self._bus.publish(
                Topics.BROWSER_RESOURCE_DISCOVERED,
                {
                    "source_url": url,
                    "resource_url": resource.url,
                    "resource_type": resource.resource_type,
                    "link_text": resource.link_text,
                    "error": None,
                    "correlation_id": correlation_id,
                },
                source_agent=self.name,
                correlation_id=correlation_id,
            )

        if not resources:
            await self._bus.publish(
                Topics.BROWSER_RESOURCE_DISCOVERED,
                {"source_url": url, "resources": [], "error": None,
                 "correlation_id": correlation_id},
                source_agent=self.name,
                correlation_id=correlation_id,
            )

    def _next_ua(self) -> str:
        ua = USER_AGENTS[self._ua_index % len(USER_AGENTS)]
        self._ua_index += 1
        return ua

    def _fetch_and_parse(self, url: str, auth_header: str) -> list[DiscoveredResource]:
        import requests  # noqa: PLC0415

        headers: dict[str, str] = {
            "User-Agent": self._next_ua(),
            "Accept": "text/html,application/xhtml+xml,*/*",
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "gzip, deflate",
        }
        if auth_header:
            headers["Authorization"] = auth_header

        resp = requests.get(url, headers=headers, timeout=REQUEST_TIMEOUT,
                            allow_redirects=True, stream=False)
        resp.raise_for_status()

        ct = resp.headers.get("Content-Type", "").lower()
        if "text/html" not in ct and "xhtml" not in ct:
            ext = self._ext_from_url(url)
            if ext in DOWNLOADABLE_EXT:
                return [DiscoveredResource(url=url, resource_type="direct_link", link_text="")]
            return []

        return self._parse_html(resp.text, url)

    def _parse_html(self, text: str, base_url: str) -> list[DiscoveredResource]:
        resources: list[DiscoveredResource] = []
        seen: set[str] = set()

        for match in re.finditer(
            r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>',
            text, re.DOTALL | re.IGNORECASE,
        ):
            href = html.unescape(match.group(1).strip())
            link_text = re.sub(r"<[^>]+>", "", match.group(2)).strip()
            abs_url = self._resolve(href, base_url)
            if abs_url and self._ext_from_url(abs_url) in DOWNLOADABLE_EXT and abs_url not in seen:
                seen.add(abs_url)
                resources.append(DiscoveredResource(
                    url=abs_url, resource_type="direct_link", link_text=link_text[:200]
                ))

        for tag, attr in [("video", "src"), ("audio", "src"), ("source", "src")]:
            pat = rf'<{tag}[^>]+{attr}=["\']([^"\']+)["\']'
            for match in re.finditer(pat, text, re.IGNORECASE):
                href = html.unescape(match.group(1).strip())
                abs_url = self._resolve(href, base_url)
                if abs_url and abs_url not in seen:
                    seen.add(abs_url)
                    resources.append(
                        DiscoveredResource(url=abs_url, resource_type="media_embed", link_text="")
                    )

        for match in re.finditer(r'<iframe[^>]+src=["\']([^"\']+)["\']', text, re.IGNORECASE):
            href = html.unescape(match.group(1).strip())
            abs_url = self._resolve(href, base_url)
            if abs_url and abs_url not in seen:
                seen.add(abs_url)
                resources.append(
                    DiscoveredResource(url=abs_url, resource_type="iframe", link_text="")
                )

        return resources

    @staticmethod
    def _resolve(href: str, base_url: str) -> str | None:
        if not href or href.startswith(("javascript:", "mailto:", "#")):
            return None
        try:
            parsed = urlparse(href)
            if parsed.scheme in ("http", "https"):
                return href
            abs_url = urljoin(base_url, href)
            if urlparse(abs_url).scheme not in ("http", "https"):
                return None
            return abs_url
        except Exception:
            return None

    @staticmethod
    def _ext_from_url(url: str) -> str:
        path = urlparse(url).path
        dot = path.rfind(".")
        return path[dot:].lower().split("?")[0] if dot != -1 else ""
