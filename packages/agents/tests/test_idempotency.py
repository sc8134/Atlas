"""Idempotency tests for VerificationAgent and MediaAgent (Sprint A3)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
from atlas_agents.bus.envelope import MessageEnvelope
from atlas_agents.bus.message_bus import MessageBus

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_completed_envelope(download_id: str, destination: str) -> MessageEnvelope:
    return MessageEnvelope(
        topic="event.download.completed",
        payload={"download_id": download_id, "destination": destination},
        source_agent="download.service",
        correlation_id="corr-" + download_id,
    )


def _make_bus() -> MessageBus:
    return MessageBus(dlq_db_path=None)


# ---------------------------------------------------------------------------
# VerificationAgent idempotency
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_verification_agent_ignores_duplicate_event() -> None:
    """Sending event.download.completed twice must trigger only one verification."""
    from atlas_agents.verification_agent import VerificationAgent  # noqa: PLC0415

    bus = _make_bus()

    mock_session_factory = MagicMock()

    agent = VerificationAgent(bus=bus, session_factory=mock_session_factory)

    verification_count = 0

    async def _fake_run_verification(**kwargs: object) -> None:
        nonlocal verification_count
        verification_count += 1

    agent._run_verification = _fake_run_verification  # type: ignore[assignment]

    env = _make_completed_envelope("dl-001", "/downloads/file.mp4")
    await agent._handle_download_completed(env)
    await agent._handle_download_completed(env)  # duplicate

    assert verification_count == 1, "verification should run exactly once per unique event"


@pytest.mark.asyncio
async def test_verification_agent_processes_different_downloads() -> None:
    """Two different downloads must each trigger their own verification."""
    from atlas_agents.verification_agent import VerificationAgent  # noqa: PLC0415

    bus = _make_bus()
    mock_sf = MagicMock()
    agent = VerificationAgent(bus=bus, session_factory=mock_sf)

    verification_count = 0

    async def _fake_run_verification(**kwargs: object) -> None:
        nonlocal verification_count
        verification_count += 1

    agent._run_verification = _fake_run_verification  # type: ignore[assignment]

    env1 = _make_completed_envelope("dl-001", "/downloads/file1.mp4")
    env2 = _make_completed_envelope("dl-002", "/downloads/file2.mp4")

    await agent._handle_download_completed(env1)
    await agent._handle_download_completed(env2)

    assert verification_count == 2


# ---------------------------------------------------------------------------
# MediaAgent idempotency
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_media_agent_ignores_duplicate_event() -> None:
    """Sending event.download.completed twice must trigger only one library scan."""
    from atlas_agents.media_agent import MediaAgent  # noqa: PLC0415

    bus = _make_bus()
    mock_library = AsyncMock()
    mock_library.scan_file = AsyncMock(return_value=MagicMock(
        id="item-1", media_type=MagicMock(value="video")
    ))

    agent = MediaAgent(bus=bus, library_service=mock_library)

    env = _make_completed_envelope("dl-002", "/downloads/video.mp4")
    await agent._handle_download_completed(env)
    await agent._handle_download_completed(env)  # duplicate

    assert mock_library.scan_file.call_count == 1, (
        "scan_file should run exactly once per unique event"
    )


@pytest.mark.asyncio
async def test_media_agent_processes_different_downloads() -> None:
    """Two different downloads must each trigger their own indexing."""
    from atlas_agents.media_agent import MediaAgent  # noqa: PLC0415

    bus = _make_bus()
    mock_library = AsyncMock()
    mock_library.scan_file = AsyncMock(return_value=MagicMock(
        id="item-1", media_type=MagicMock(value="video")
    ))

    agent = MediaAgent(bus=bus, library_service=mock_library)

    env1 = _make_completed_envelope("dl-001", "/downloads/a.mp4")
    env2 = _make_completed_envelope("dl-002", "/downloads/b.mp4")
    await agent._handle_download_completed(env1)
    await agent._handle_download_completed(env2)

    assert mock_library.scan_file.call_count == 2
