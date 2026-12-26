"""Unit tests for atlas_ai.tools.registry.ToolRegistry."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from atlas_ai.tools.registry import ToolRegistry


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_registry(**overrides: object) -> ToolRegistry:
    """Build a ToolRegistry with mock services."""
    downloads = MagicMock()
    downloads.list_downloads.return_value = []
    downloads.get_metrics.return_value = SimpleNamespace(
        active_workers=0, queued_items=0, average_wait_seconds=0.0
    )
    bus = AsyncMock()
    bus.publish = AsyncMock()
    media_library = MagicMock()
    media_library.list_items.return_value = []
    conversion_queue = AsyncMock()
    settings_service = MagicMock()
    settings_service.current.return_value = SimpleNamespace(download_directory=".")

    kwargs = dict(
        downloads=downloads,
        bus=bus,
        media_library=media_library,
        conversion_queue=conversion_queue,
        settings_service=settings_service,
    )
    kwargs.update(overrides)
    return ToolRegistry(**kwargs)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# parse_tool_call
# ---------------------------------------------------------------------------


def test_parse_tool_call_valid() -> None:
    registry = _make_registry()
    text = 'Here is my reply <tool_call>{"tool": "start_download", "args": {"url": "https://example.com"}}</tool_call>'
    result = registry.parse_tool_call(text)
    assert result is not None
    tool_name, args = result
    assert tool_name == "start_download"
    assert args == {"url": "https://example.com"}


def test_parse_tool_call_no_tag() -> None:
    registry = _make_registry()
    result = registry.parse_tool_call("Just a plain text message with no tool call.")
    assert result is None


def test_parse_tool_call_malformed_json() -> None:
    registry = _make_registry()
    result = registry.parse_tool_call("<tool_call>not-json</tool_call>")
    assert result is None


# ---------------------------------------------------------------------------
# get_catalogue
# ---------------------------------------------------------------------------


def test_get_catalogue_contains_tools() -> None:
    registry = _make_registry()
    catalogue = registry.get_catalogue()
    expected_tools = [
        "start_download",
        "search_media",
        "inspect_url",
        "list_downloads",
        "pause_download",
        "resume_download",
        "cancel_download",
        "get_media_library",
        "convert_file",
        "get_system_status",
        "update_setting",
        "get_analytics",
    ]
    for tool in expected_tools:
        assert tool in catalogue, f"Missing tool in catalogue: {tool}"


# ---------------------------------------------------------------------------
# list_downloads handler
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_list_downloads_handler() -> None:
    """Handler returns correct count and does not iterate the sequence twice."""
    downloads = MagicMock()
    # Return a list of 2 items; track call count to detect double-iteration
    item1 = SimpleNamespace(
        download_id="id-1",
        filename="a.mp4",
        status=SimpleNamespace(value="downloading"),
        received_bytes=50,
        total_bytes=100,
    )
    item2 = SimpleNamespace(
        download_id="id-2",
        filename="b.mp4",
        status=SimpleNamespace(value="completed"),
        received_bytes=200,
        total_bytes=200,
    )
    downloads.list_downloads.return_value = [item1, item2]
    downloads.get_metrics.return_value = SimpleNamespace(
        active_workers=1, queued_items=0, average_wait_seconds=0.0
    )

    registry = _make_registry(downloads=downloads)
    result = await registry.execute("list_downloads", {})

    assert result["count"] == 2
    assert len(result["downloads"]) == 2
    # list_downloads should have been called exactly once
    assert downloads.list_downloads.call_count == 1


# ---------------------------------------------------------------------------
# get_system_status — no private attrs
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_system_status_no_private_attrs() -> None:
    """Handler works when _storage_manager does not exist on downloads."""
    downloads = MagicMock(spec=[])  # spec=[] means no attributes
    downloads.get_metrics = MagicMock(
        return_value=SimpleNamespace(
            active_workers=0, queued_items=0, average_wait_seconds=0.0
        )
    )
    downloads.list_downloads = MagicMock(return_value=[])

    settings_service = MagicMock()
    settings_service.current.return_value = SimpleNamespace(download_directory=".")

    registry = _make_registry(downloads=downloads, settings_service=settings_service)

    result = await registry.execute("get_system_status", {})
    assert result["health"] == "ok"
    assert "disk_free_gb" in result
    assert "disk_total_gb" in result


# ---------------------------------------------------------------------------
# build_tool_system_prompt
# ---------------------------------------------------------------------------


def test_build_tool_system_prompt() -> None:
    registry = _make_registry()
    base = "You are Atlas AI."
    result = registry.build_tool_system_prompt(base)
    assert result.startswith(base)
    assert "Available Tools" in result
    assert "<tool_call>" in result
    assert "start_download" in result
    assert "--- End Tools ---" in result


# ---------------------------------------------------------------------------
# Bus-correlated handlers (start_download / search_media / inspect_url)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_start_download_returns_real_download_id() -> None:
    """The card must carry the download id from event.download.started."""
    registry = _make_registry()
    reply_payload = {
        "download_id": "dl-123",
        "filename": "a.mp4",
        "engine": "http",
        "url": "https://example.com/a.mp4",
    }
    with patch(
        "atlas_ai.tools.registry.await_bus_reply",
        new=AsyncMock(return_value=reply_payload),
    ) as mocked:
        result = await registry.execute(
            "start_download", {"url": "https://example.com/a.mp4"}
        )
    assert result["status"] == "queued"
    assert result["download_id"] == "dl-123"
    assert result["filename"] == "a.mp4"
    assert result["engine"] == "http"
    # The command must be awaited on the bus, not fired and forgotten.
    assert mocked.await_count == 1
    assert mocked.await_args.args[1] == "command.download.start"
    assert mocked.await_args.args[2] == "event.download.started"
    assert mocked.await_args.args[3]["url"] == "https://example.com/a.mp4"


@pytest.mark.asyncio
async def test_search_media_returns_bus_results() -> None:
    """search_media must return the results captured from event.search.completed."""
    registry = _make_registry()
    bus_payload = {
        "results": [
            {
                "title": "Cool song",
                "url": "https://youtube.com/watch?v=1",
                "source": "youtube",
                "duration": "3:21",
            }
        ]
    }
    with patch(
        "atlas_ai.tools.registry.await_bus_reply",
        new=AsyncMock(return_value=bus_payload),
    ) as mocked:
        result = await registry.execute(
            "search_media", {"query": "cool song", "platform": "youtube"}
        )
    assert result["count"] == 1
    assert result["results"][0]["title"] == "Cool song"
    # Frontend card field: platform derived from the bus 'source' field.
    assert result["results"][0]["platform"] == "youtube"
    assert mocked.await_count == 1
    # Platform selection must ride the payload's source field.
    assert mocked.await_args.args[3]["source"] == "youtube"


@pytest.mark.asyncio
async def test_search_media_timeout_returns_empty() -> None:
    registry = _make_registry()
    with patch(
        "atlas_ai.tools.registry.await_bus_reply",
        new=AsyncMock(return_value=None),
    ):
        result = await registry.execute("search_media", {"query": "anything"})
    assert result == {"results": [], "query": "anything", "count": 0}


@pytest.mark.asyncio
async def test_inspect_url_returns_bus_payload() -> None:
    registry = _make_registry()
    bus_payload = {"title": "A Video", "formats": [{"format_id": "22"}]}
    with patch(
        "atlas_ai.tools.registry.await_bus_reply",
        new=AsyncMock(return_value=bus_payload),
    ) as mocked:
        result = await registry.execute(
            "inspect_url", {"url": "https://youtube.com/watch?v=2"}
        )
    assert result["url"] == "https://youtube.com/watch?v=2"
    assert result["title"] == "A Video"
    assert result["formats"] == [{"format_id": "22"}]
    assert mocked.await_args.args[1] == "command.search.inspect"
    assert mocked.await_args.args[2] == "event.search.inspect_completed"

