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
