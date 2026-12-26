"""ToolRegistry — registers and dispatches the 12 Atlas AI tools."""

from __future__ import annotations

import asyncio
import json
import re
import shutil
import uuid
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from atlas_agents.bus.message_bus import MessageBus
    from atlas_media.application.library_service import MediaLibraryService
    from atlas_media.conversion.queue import ConversionQueue

    from atlas_service.application.download_service import DownloadService
    from atlas_service.application.settings_service import SettingsService

_TOOL_CALL_RE = re.compile(r"<tool_call>(.*?)</tool_call>", re.DOTALL)

COMMAND_WAIT_SECONDS: float = 10.0
# External search backends (DuckDuckGo, YouTube, SoundCloud) need more time
# than a plain bus round-trip, mirroring the API search route's timeout.
SEARCH_WAIT_SECONDS: float = 20.0


async def await_bus_reply(
    bus: Any,
    command_topic: str,
    event_topic: str,
    payload: dict[str, Any],
    correlation_id: str,
    timeout: float = COMMAND_WAIT_SECONDS,
) -> dict[str, Any] | None:
    """Publish *command_topic* and wait for the correlated reply on *event_topic*.

    Same subscribe/publish/wait/unsubscribe pattern the API routes use, kept
    here so ai-core does not depend on the atlas_service application package.
    Returns the event payload dict on success, or ``None`` on timeout.
    """
    captured: dict[str, Any] = {}
    reply_event = asyncio.Event()

    async def _capture(env: Any) -> None:
        if env.correlation_id == correlation_id:
            captured.update(env.payload)
            reply_event.set()

    bus.subscribe(event_topic, _capture)
    try:
        await bus.publish(
            command_topic,
            payload,
            source_agent="ai.tools",
            correlation_id=correlation_id,
        )
        try:
            await asyncio.wait_for(reply_event.wait(), timeout=timeout)
        except TimeoutError:
            return None
        return captured
    finally:
        bus.unsubscribe(event_topic, _capture)


class ToolRegistry:
    """Central registry for all LLM-callable tools."""

    def __init__(
        self,
        downloads: DownloadService,
        bus: MessageBus,
        media_library: MediaLibraryService | None = None,
        conversion_queue: ConversionQueue | None = None,
        settings_service: SettingsService | None = None,
    ) -> None:
        self._downloads = downloads
        self._bus = bus
        self._media_library = media_library
        self._conversion_queue = conversion_queue
        self._settings_service = settings_service

        # Schema: {tool_name: (description, arg_schema_str)}
        self._catalogue: dict[str, tuple[str, str]] = {}
        self._handlers: dict[str, Any] = {}
        self._register_tools()

    # ------------------------------------------------------------------
    # Registration
    # ------------------------------------------------------------------

    def _register(self, name: str, description: str, schema: str, handler: Any) -> None:
        self._catalogue[name] = (description, schema)
        self._handlers[name] = handler

    def _register_tools(self) -> None:
        self._register(
            "start_download",
            "Download a file from a URL",
            'url: str, quality: str="best", filename: str=""',
            self._start_download,
        )
        self._register(
            "search_media",
            "Search for media content across platforms",
            'query: str, platform: str="all"',
            self._search_media,
        )
        self._register(
            "inspect_url",
            "Inspect a URL to get title and available formats",
            "url: str",
            self._inspect_url,
        )
        self._register(
            "list_downloads",
            "List current downloads, optionally filtered by status",
            'status: str=""',
            self._list_downloads,
        )
        self._register(
            "pause_download",
            "Pause an active download by ID",
            "id: str",
            self._pause_download,
        )
        self._register(
            "resume_download",
            "Resume a paused download by ID",
            "id: str",
            self._resume_download,
        )
        self._register(
            "cancel_download",
            "Cancel a download by ID",
            "id: str",
            self._cancel_download,
        )
        self._register(
            "get_media_library",
            "List items in the media library, optionally filtered by type",
            'type: str=""',
            self._get_media_library,
        )
        self._register(
            "convert_file",
            "Convert a media file to a different format",
            'file_id: str, format: str, quality: str=""',
            self._convert_file,
        )
        self._register(
            "get_system_status",
            "Get system health, active downloads, queue size, and disk usage",
            "",
            self._get_system_status,
        )
        self._register(
            "update_setting",
            "Update an Atlas setting by key and value",
            "key: str, value: str",
            self._update_setting,
        )
        self._register(
            "get_analytics",
            "Get download analytics for a time period",
            'period: str="day"',
            self._get_analytics,
        )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get_catalogue(self) -> str:
        """Return a compact listing of all tools."""
        lines: list[str] = []
        for name, (desc, schema) in self._catalogue.items():
            if schema:
                lines.append(f"{name}({schema}) — {desc}")
            else:
                lines.append(f"{name}() — {desc}")
        return "\n".join(lines)

    def build_tool_system_prompt(self, base_prompt: str) -> str:
        """Append the tool catalogue section to base_prompt."""
        catalogue = self.get_catalogue()
        tool_section = (
            "\n--- Available Tools ---\n"
            "Call a tool by outputting exactly: "
            '<tool_call>{"tool": "name", "args": {...}}</tool_call>\n'
            "After receiving the tool result, give a natural language response.\n"
            "Only call one tool per message.\n"
            "\n"
            + catalogue
            + "\n--- End Tools ---"
        )
        return base_prompt + tool_section

    def parse_tool_call(self, text: str) -> tuple[str, dict[str, Any]] | None:
        """Extract the first <tool_call>{...}</tool_call> JSON block from text.

        Returns (tool_name, args_dict) or None if no valid block found.
        """
        match = _TOOL_CALL_RE.search(text)
        if match is None:
            return None
        raw = match.group(1).strip()
        try:
            data = json.loads(raw)
        except (json.JSONDecodeError, ValueError):
            return None
        if not isinstance(data, dict):
            return None
        tool_name = data.get("tool")
        args = data.get("args", {})
        if not isinstance(tool_name, str) or not tool_name:
            return None
        if not isinstance(args, dict):
            args = {}
        return tool_name, args

    async def execute(self, tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
        """Call the registered handler for tool_name with args."""
        handler = self._handlers.get(tool_name)
        if handler is None:
            return {"error": f"Unknown tool: {tool_name}"}
        try:
            result = await handler(**args)
            return result
        except Exception as exc:  # noqa: BLE001
            return {"error": str(exc), "tool": tool_name}

    # ------------------------------------------------------------------
    # Handlers
    # ------------------------------------------------------------------

    async def _start_download(
        self,
        url: str,
        quality: str = "best",
        filename: str = "",
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {"url": url, "priority": "normal"}
        if quality and quality != "best":
            payload["format_option"] = quality
        started = await await_bus_reply(
            self._bus,
            "command.download.start",
            "event.download.started",
            payload,
            uuid.uuid4().hex,
        )
        if started is None:
            return {
                "status": "queued",
                "download_id": "",
                "filename": filename or url.split("/")[-1],
                "url": url,
                "confirmed": False,
            }
        return {
            "status": "queued",
            "download_id": str(started.get("download_id", "")),
            "filename": str(started.get("filename", "")) or filename or url.split("/")[-1],
            "url": url,
            "engine": started.get("engine"),
            "confirmed": True,
        }

    async def _search_media(
        self,
        query: str,
        platform: str = "all",
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {"query": query}
        if platform and platform != "all":
            payload["source"] = platform
        captured = await await_bus_reply(
            self._bus,
            "command.search.query",
            "event.search.completed",
            payload,
            uuid.uuid4().hex,
            timeout=SEARCH_WAIT_SECONDS,
        )
        raw = list((captured or {}).get("results", []))
        # Normalize each result so the frontend card fields (platform) and the
        # raw bus fields (source/snippet/thumbnail) are both available.
        results: list[dict[str, Any]] = []
        for r in raw:
            if not isinstance(r, dict):
                continue
            normalized = dict(r)
            normalized["platform"] = (
                str(r.get("source") or r.get("platform") or "web")
            )
            results.append(normalized)
        return {"results": results, "query": query, "count": len(results)}

    async def _inspect_url(self, url: str) -> dict[str, Any]:
        captured = await await_bus_reply(
            self._bus,
            "command.search.inspect",
            "event.search.inspect_completed",
            {"url": url},
            uuid.uuid4().hex,
            timeout=SEARCH_WAIT_SECONDS,
        )
        if captured is None:
            return {"url": url, "title": "", "formats": []}
        if captured.get("error"):
            return {
                "url": url,
                "title": "",
                "formats": [],
                "error": str(captured["error"]),
            }
        return {
            "url": url,
            "title": str(captured.get("title", "")),
            "formats": list(captured.get("formats", [])),
        }

    async def _list_downloads(self, status: str = "") -> dict[str, Any]:
        items = list(self._downloads.list_downloads(status or None))
        downloads_list = [
            {
                "id": d.download_id,
                "filename": d.filename,
                "status": d.status.value,
                "progress": float(
                    d.received_bytes / d.total_bytes * 100
                    if d.total_bytes and d.total_bytes > 0
                    else 0.0
                ),
                "speed": "",
            }
            for d in items
        ]
        return {"downloads": downloads_list, "count": len(downloads_list)}

    async def _pause_download(self, id: str) -> dict[str, Any]:  # noqa: A002
        self._downloads.pause(id)
        return {"status": "paused", "id": id}

    async def _resume_download(self, id: str) -> dict[str, Any]:  # noqa: A002
        self._downloads.resume(id)
        return {"status": "resumed", "id": id}

    async def _cancel_download(self, id: str) -> dict[str, Any]:  # noqa: A002
        self._downloads.cancel(id)
        return {"status": "cancelled", "id": id}

    async def _get_media_library(self, type: str = "") -> dict[str, Any]:  # noqa: A002
        if self._media_library is None:
            return {"items": [], "count": 0}
        raw_items = list(self._media_library.list_items(limit=50))
        items = [
            {
                "id": item.id,
                "filename": item.filename,
                "media_type": item.media_type.value
                if hasattr(item.media_type, "value")
                else str(item.media_type),
                "size_bytes": item.file_size_bytes if hasattr(item, "file_size_bytes") else 0,
            }
            for item in raw_items
            if not type
            or (
                hasattr(item.media_type, "value")
                and item.media_type.value == type
            )
            or str(item.media_type) == type
        ]
        return {"items": items, "count": len(items)}

    async def _convert_file(
        self,
        file_id: str,
        format: str,  # noqa: A002
        quality: str = "",
    ) -> dict[str, Any]:
        if self._conversion_queue is None:
            return {"error": "Conversion not available"}
        job = await self._conversion_queue.enqueue(
            media_item_id=file_id,
            target_format=format,
        )
        return {"status": "queued", "job_id": job.id, "format": format}

    async def _get_system_status(self) -> dict[str, Any]:
        metrics = self._downloads.get_metrics()

        disk_free_gb = 0.0
        disk_total_gb = 0.0
        try:
            download_dir = str(
                self._settings_service.current().download_directory
            ) if self._settings_service is not None else "."
            usage = shutil.disk_usage(download_dir)
            disk_free_gb = round(usage.free / 1024**3, 2)
            disk_total_gb = round(usage.total / 1024**3, 2)
        except (AttributeError, OSError):
            pass

        return {
            "health": "ok",
            "active_downloads": metrics.active_workers,
            "queued": metrics.queued_items,
            "disk_free_gb": disk_free_gb,
            "disk_total_gb": disk_total_gb,
        }

    async def _update_setting(self, key: str, value: str) -> dict[str, Any]:
        if self._settings_service is None:
            return {"error": "Settings service not available"}
        from atlas_service.domain.settings import SettingsUpdate  # noqa: PLC0415

        field_names = set(SettingsUpdate.model_fields)
        changes = {key: value} if key in field_names else {}
        if not changes:
            return {"error": f"Unknown setting: {key}"}
        self._settings_service.update(SettingsUpdate(**changes))  # type: ignore[arg-type]
        return {"status": "updated", "key": key, "value": value}

    async def _get_analytics(self, period: str = "day") -> dict[str, Any]:
        metrics = self._downloads.get_metrics()
        items = list(self._downloads.list_downloads())
        total = len(items)
        completed = sum(1 for d in items if d.status.value == "completed")
        failed = sum(1 for d in items if d.status.value == "failed")
        active = sum(1 for d in items if d.status.value == "downloading")
        return {
            "period": period,
            "total": total,
            "completed": completed,
            "failed": failed,
            "active": active,
        }
