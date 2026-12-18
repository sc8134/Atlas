"""Download agent: owns all command.download.* topics and publishes event.download.* events.

Validates incoming download commands, selects an engine hint, delegates execution
to DownloadService.enqueue(), and tracks completion. Maintains an independent
agent-level retry budget separate from the engine-level retry.

Topic ownership:
  Consumes: command.download.start
  Publishes: event.download.started, event.download.completed, event.download.failed
"""

from __future__ import annotations

import asyncio
import re
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any
from urllib.parse import urlparse

from atlas_agents.base import AgentHealth, BaseAgent
from atlas_agents.bus.envelope import MessageEnvelope
from atlas_agents.bus.topics import Topics

if TYPE_CHECKING:
    from atlas_agents.bus.message_bus import MessageBus

AGENT_RETRY_BUDGET = 2
AGENT_RETRY_BACKOFF_SECONDS = 3.0

VIDEO_DOMAINS = frozenset(
    {
        "youtube.com",
        "youtu.be",
        "vimeo.com",
        "dailymotion.com",
        "twitch.tv",
        "tiktok.com",
        "twitter.com",
        "x.com",
        "instagram.com",
        "facebook.com",
        "reddit.com",
    }
)


@dataclass(slots=True)
class UrlAnalysis:
    """Result of analyzing a URL for routing purposes.

    Attributes:
        domain: Registered domain extracted from the URL.
        media_type: Broad classification: "video", "audio", "archive", "document", or "unknown".
        engine_hint: Suggested engine name, or None if undetermined.
        estimated_size: Best-effort file size estimate in bytes, or None.
        requires_auth: True when the URL pattern suggests authentication is needed.
    """

    domain: str
    media_type: str
    engine_hint: str | None
    estimated_size: int | None
    requires_auth: bool


class DownloadAgent(BaseAgent):
    """Agent that processes command.download.start messages.

    Only this agent is permitted to call DownloadService directly.
    All other agents must communicate via the bus.
    """

    def __init__(self, bus: MessageBus, download_service: Any) -> None:
        super().__init__(
            name="download",
            description="Owns the download lifecycle via the message bus",
        )
        self._bus = bus
        self._attach_bus(bus)
        self._download_service = download_service
        self._active_downloads: dict[str, asyncio.Task[None]] = {}

    async def start(self) -> None:
        """Subscribe to command.download.start."""
        self._bus.subscribe(Topics.CMD_DOWNLOAD_START, self._handle_download_start)
        self._logger.info("download agent started")

    async def stop(self) -> None:
        """Unsubscribe and cancel any in-flight tasks."""
        self._bus.unsubscribe(Topics.CMD_DOWNLOAD_START, self._handle_download_start)
        for task in list(self._active_downloads.values()):
            task.cancel()
        self._logger.info("download agent stopped")

    async def health_check(self) -> AgentHealth:
        return self._healthy({"active_downloads": len(self._active_downloads)})

    def analyze_url(self, url: str) -> UrlAnalysis:
        """Analyze a URL and return routing metadata."""
        try:
            parsed = urlparse(url)
        except Exception:
            return UrlAnalysis(domain="", media_type="unknown", engine_hint=None,
                               estimated_size=None, requires_auth=False)

        hostname = parsed.hostname or ""
        domain = re.sub(r"^www\.", "", hostname)
        path = parsed.path.lower()
        dot = path.rfind(".")
        ext = path[dot:] if dot != -1 else ""

        media_type = "unknown"
        engine_hint: str | None = None

        if domain in VIDEO_DOMAINS:
            media_type = "video"
            engine_hint = "yt-dlp"
        elif ext in {".mp4", ".mkv", ".webm", ".avi", ".mov", ".flv"}:
            media_type = "video"
            engine_hint = "http"
        elif ext in {".mp3", ".aac", ".flac", ".wav", ".ogg"}:
            media_type = "audio"
            engine_hint = "http"
        elif ext in {".zip", ".tar", ".gz", ".7z", ".rar"}:
            media_type = "archive"
            engine_hint = "http"
        elif ext in {".pdf", ".epub"}:
            media_type = "document"
            engine_hint = "http"
        elif parsed.scheme in ("http", "https"):
            engine_hint = "http"

        requires_auth = bool(parsed.username or "@" in (parsed.netloc or ""))
        return UrlAnalysis(domain=domain, media_type=media_type, engine_hint=engine_hint,
                           estimated_size=None, requires_auth=requires_auth)

    async def _handle_download_start(self, envelope: MessageEnvelope) -> None:
        self._record_processed()
        payload = envelope.payload
        url = str(payload.get("url", ""))
        correlation_id = envelope.correlation_id

        if not url:
            self._logger.warning("command.download.start received with no url")
            self._record_error()
            return

        analysis = self.analyze_url(url)
        self._logger.info(
            "download start: url=%s engine_hint=%s corr=%s",
            url, analysis.engine_hint, correlation_id,
        )

        t0 = time.monotonic()
        await self._emit_task_started("download", correlation_id)

        task = asyncio.ensure_future(
            self._run_download(
                url=url,
                priority_str=str(payload.get("priority", "normal")),
                format_option=str(payload.get("format_option", "")) or None,
                correlation_id=correlation_id,
                analysis=analysis,
                t0=t0,
            )
        )
        self._active_downloads[correlation_id] = task
        task.add_done_callback(lambda _: self._active_downloads.pop(correlation_id, None))

    async def _run_download(
        self,
        url: str,
        priority_str: str,
        format_option: str | None,
        correlation_id: str,
        analysis: UrlAnalysis,
        t0: float,
    ) -> None:
        from atlas_service.domain.downloads import DownloadPriority  # noqa: PLC0415

        try:
            priority = DownloadPriority(priority_str)
        except ValueError:
            priority = DownloadPriority.NORMAL

        agent_retry = 0
        while True:
            try:
                download = self._download_service.enqueue(url, priority, format_option)
            except Exception as exc:
                self._record_error()
                self._logger.error("enqueue failed for %s: %s", url, exc)
                await self._emit_task_failed("download", correlation_id, str(exc))
                await self._bus.publish(
                    Topics.EVT_DOWNLOAD_FAILED,
                    {"url": url, "error": str(exc), "correlation_id": correlation_id,
                     "timestamp": datetime.now(tz=UTC).isoformat()},
                    source_agent=self.name,
                    correlation_id=correlation_id,
                )
                return

            await self._bus.publish(
                Topics.EVT_DOWNLOAD_STARTED,
                {
                    "download_id": download.download_id,
                    "url": url,
                    "engine_hint": analysis.engine_hint,
                    "correlation_id": correlation_id,
                    "timestamp": datetime.now(tz=UTC).isoformat(),
                },
                source_agent=self.name,
                correlation_id=correlation_id,
            )

            final_status = await self._wait_for_terminal(download.download_id)

            if final_status == "completed":
                duration = time.monotonic() - t0
                self._record_duration(duration)
                await self._emit_task_completed("download", correlation_id, duration)
                await self._bus.publish(
                    Topics.EVT_DOWNLOAD_COMPLETED,
                    {
                        "download_id": download.download_id,
                        "url": url,
                        "destination": str(download.destination),
                        "correlation_id": correlation_id,
                        "timestamp": datetime.now(tz=UTC).isoformat(),
                    },
                    source_agent=self.name,
                    correlation_id=correlation_id,
                )
                return

            agent_retry += 1
            if agent_retry <= AGENT_RETRY_BUDGET:
                self._record_retry()
                self._logger.warning(
                    "download %s failed, agent retry %d/%d",
                    download.download_id, agent_retry, AGENT_RETRY_BUDGET,
                )
                await asyncio.sleep(AGENT_RETRY_BACKOFF_SECONDS * agent_retry)
                continue

            self._record_error()
            await self._emit_task_failed("download", correlation_id, "agent retry budget exhausted")
            await self._bus.publish(
                Topics.EVT_DOWNLOAD_FAILED,
                {
                    "download_id": download.download_id,
                    "url": url,
                    "error": "agent retry budget exhausted",
                    "correlation_id": correlation_id,
                    "timestamp": datetime.now(tz=UTC).isoformat(),
                },
                source_agent=self.name,
                correlation_id=correlation_id,
            )
            return

    async def _wait_for_terminal(self, download_id: str, poll_interval: float = 2.0) -> str:
        """Poll download status until a terminal state is reached."""
        terminal = {"completed", "failed", "cancelled", "archived"}
        for _ in range(300):
            await asyncio.sleep(poll_interval)
            try:
                dl = self._download_service.get(download_id)
                if dl.status.value in terminal:
                    return dl.status.value
            except Exception:
                return "failed"
        return "failed"
