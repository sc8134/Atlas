"""Shared bus helper: publish a command and wait for a correlated event reply.

Both ai.py and search.py import :func:`_await_bus_reply` from here so the
subscribe/publish/wait/unsubscribe pattern lives in exactly one place.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from atlas_agents.bus.message_bus import MessageBus

ACTION_WAIT_SECONDS: float = 10.0


async def _await_bus_reply(
    bus: MessageBus,
    command_topic: str,
    event_topic: str,
    payload: dict[str, Any],
    correlation_id: str,
    timeout: float = ACTION_WAIT_SECONDS,
    *,
    source_agent: str = "api",
) -> dict[str, Any] | None:
    """Publish *command_topic* and wait up to *timeout* seconds for the correlated reply.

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
            source_agent=source_agent,
            correlation_id=correlation_id,
        )
        try:
            await asyncio.wait_for(reply_event.wait(), timeout=timeout)
        except TimeoutError:
            return None
        return captured
    finally:
        bus.unsubscribe(event_topic, _capture)
