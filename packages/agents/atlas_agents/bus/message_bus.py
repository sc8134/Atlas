"""Async in-process publish/subscribe message bus.

Capabilities (architecture checklist section 1.2):
- Async pub/sub with topic routing
- Typed, validated MessageEnvelope
- Dead Letter Queue: in-memory + SQLite persistence after 3 retries
- Bounded queues per topic with configurable max depth
- Back-pressure: fail-fast when a topic queue is full
- At-least-once delivery semantics
- Idempotency key deduplication on command topics
- Schema version field enforced by envelope
- Metrics: published, consumed, dead-lettered, queue depth, oldest message age
- Graceful drain on shutdown (with timeout)
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections import defaultdict
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from atlas_agents.bus.envelope import MessageEnvelope

logger = logging.getLogger(__name__)

Handler = Callable[[MessageEnvelope], Coroutine[Any, Any, None]]

MAX_RETRIES = 3
BASE_BACKOFF_SECONDS = 0.5
DEFAULT_TOPIC_MAX_DEPTH = 1000
DRAIN_TIMEOUT_SECONDS = 10.0
MAX_IN_MEMORY_DLQ = 100


@dataclass
class TopicStats:
    """Per-topic counters."""

    published: int = 0
    consumed: int = 0
    dead_lettered: int = 0
    queue_depth: int = 0
    oldest_enqueue_time: float | None = None


@dataclass
class BusStats:
    """Aggregate statistics for the message bus."""

    total_published: int
    total_delivered: int
    total_dead_letters: int
    active_topics: list[str]
    topic_counts: dict[str, int]
    topic_stats: dict[str, TopicStats]


class BackPressureError(RuntimeError):
    """Raised when a topic's bounded queue is full."""


class MessageBus:
    """Async publish/subscribe message bus for the Atlas agent framework.

    Usage::

        bus = MessageBus(dlq_db_path="/path/to/dlq.db")
        bus.subscribe("command.download.start", my_handler)
        await bus.publish("command.download.start",
                          {"url": "https://example.com"},
                          source_agent="ai")
        bus.unsubscribe("command.download.start", my_handler)
        await bus.drain(timeout=10.0)
    """

    def __init__(
        self,
        dlq_db_path: str | Path | None = None,
        default_max_depth: int = DEFAULT_TOPIC_MAX_DEPTH,
        topic_max_depths: dict[str, int] | None = None,
    ) -> None:
        self._handlers: dict[str, list[Handler]] = defaultdict(list)
        self._topic_stats: dict[str, TopicStats] = defaultdict(TopicStats)
        self._total_published: int = 0
        self._total_delivered: int = 0
        self._dlq_in_memory: list[dict[str, Any]] = []
        self._seen_idempotency_keys: dict[str, float] = {}
        self._idempotency_ttl: float = 3600.0
        self._default_max_depth = default_max_depth
        self._topic_max_depths: dict[str, int] = topic_max_depths or {}
        self._active_tasks: set[asyncio.Task[None]] = set()

        self._dlq: Any = None
        if dlq_db_path is not None:
            try:
                from atlas_agents.bus.dlq_store import DlqStore  # noqa: PLC0415

                self._dlq = DlqStore(dlq_db_path)
            except Exception as exc:
                logger.warning("Could not open DLQ store at %s: %s", dlq_db_path, exc)

    # ------------------------------------------------------------------
    # Subscription management
    # ------------------------------------------------------------------

    def subscribe(self, topic: str, handler: Handler) -> None:
        """Register handler as a subscriber for the given topic."""
        # Guard: only add the handler if it is not already in the list,
        # so re-subscribing on restart does not create duplicate deliveries.
        if handler not in self._handlers[topic]:
            self._handlers[topic].append(handler)
            logger.debug("subscribed %s to topic %s", handler.__qualname__, topic)

    def unsubscribe(self, topic: str, handler: Handler) -> None:
        """Remove a previously registered handler from the given topic."""
        try:
            self._handlers[topic].remove(handler)
            logger.debug("unsubscribed %s from topic %s", handler.__qualname__, topic)
        except ValueError:
            pass

    # ------------------------------------------------------------------
    # Publishing
    # ------------------------------------------------------------------

    async def publish(
        self,
        topic: str,
        payload: dict[str, Any],
        source_agent: str,
        correlation_id: str | None = None,
        causation_id: str | None = None,
        idempotency_key: str | None = None,
        deadline: datetime | None = None,
    ) -> MessageEnvelope:
        """Publish a message to topic.

        Each registered handler runs as an async task. Raises BackPressureError
        if the topic queue is at max depth. Silently deduplicates messages whose
        idempotency_key was already processed within the TTL window.

        Returns the MessageEnvelope that was created and dispatched.
        """
        # Idempotency check
        if idempotency_key:
            self._expire_old_idempotency_keys()
            if idempotency_key in self._seen_idempotency_keys:
                logger.debug("duplicate message suppressed (key=%s)", idempotency_key)
                envelope = MessageEnvelope(
                    topic=topic,
                    payload=payload,
                    source_agent=source_agent,
                    idempotency_key=idempotency_key,
                )
                return envelope
            self._seen_idempotency_keys[idempotency_key] = time.monotonic()

        # Back-pressure check
        depth = self._topic_stats[topic].queue_depth
        max_depth = self._topic_max_depths.get(topic, self._default_max_depth)
        if depth >= max_depth:
            raise BackPressureError(
                f"Topic '{topic}' queue is full ({depth}/{max_depth}). "
                "Message rejected (back-pressure)."
            )

        import uuid as _uuid  # noqa: PLC0415

        envelope = MessageEnvelope(
            topic=topic,
            payload=payload,
            source_agent=source_agent,
            correlation_id=correlation_id or _uuid.uuid4().hex,
            causation_id=causation_id,
            deadline=deadline,
            idempotency_key=idempotency_key,
        )

        self._total_published += 1
        stats = self._topic_stats[topic]
        stats.published += 1

        handlers = list(self._handlers.get(topic, []))
        if not handlers:
            logger.debug("no subscribers for topic %s", topic)
            return envelope

        # One queue slot per dispatched handler task so the bounded depth
        # matches the number of in-flight deliveries, not the publish count.
        stats.queue_depth += len(handlers)
        if stats.oldest_enqueue_time is None:
            stats.oldest_enqueue_time = time.monotonic()

        for handler in handlers:
            task = asyncio.ensure_future(
                self._dispatch_with_retry(envelope, handler)
            )
            self._active_tasks.add(task)
            task.add_done_callback(self._active_tasks.discard)

        return envelope

    # ------------------------------------------------------------------
    # Internal dispatch
    # ------------------------------------------------------------------

    async def _dispatch_with_retry(
        self, envelope: MessageEnvelope, handler: Handler
    ) -> None:
        """Invoke handler with exponential back-off; persist to DLQ on final failure."""
        retry_history: list[dict[str, Any]] = []
        current = envelope
        last_error = ""

        for attempt in range(MAX_RETRIES + 1):
            # Check deadline
            if current.deadline and datetime.now(tz=UTC) > current.deadline:
                logger.warning(
                    "envelope %s expired before delivery to %s",
                    current.id,
                    handler.__qualname__,
                )
                self._on_handler_done(envelope.topic)
                return

            try:
                await handler(current)
                self._total_delivered += 1
                self._topic_stats[envelope.topic].consumed += 1
                self._on_handler_done(envelope.topic)
                return
            except Exception as exc:
                last_error = str(exc)
                retry_history.append({"attempt": attempt, "error": last_error})
                if attempt < MAX_RETRIES:
                    delay = BASE_BACKOFF_SECONDS * (2**attempt)
                    logger.warning(
                        "handler %s failed (attempt %d/%d) topic=%s retrying in %.1fs: %s",
                        handler.__qualname__,
                        attempt + 1,
                        MAX_RETRIES,
                        envelope.topic,
                        delay,
                        exc,
                    )
                    await asyncio.sleep(delay)
                    current = current.with_retry()
                else:
                    logger.error(
                        "handler %s exhausted %d retries for topic %s: %s",
                        handler.__qualname__,
                        MAX_RETRIES,
                        envelope.topic,
                        exc,
                    )
                    self._topic_stats[envelope.topic].dead_lettered += 1
                    dlq_entry: dict[str, Any] = {
                        "envelope": envelope.to_dict(),
                        "handler_name": handler.__qualname__,
                        "last_error": last_error,
                        "retry_history": retry_history,
                        "recorded_at": datetime.now(tz=UTC).isoformat(),
                    }
                    self._dlq_in_memory.append(dlq_entry)
                    if len(self._dlq_in_memory) > MAX_IN_MEMORY_DLQ:
                        self._dlq_in_memory = self._dlq_in_memory[-MAX_IN_MEMORY_DLQ:]
                    if self._dlq is not None:
                        try:
                            self._dlq.persist(
                                envelope, handler.__qualname__, last_error, retry_history
                            )
                        except Exception as persist_exc:
                            logger.error("DLQ persistence failed: %s", persist_exc)
                    self._on_handler_done(envelope.topic)

    def _on_handler_done(self, topic: str) -> None:
        stats = self._topic_stats[topic]
        stats.queue_depth = max(0, stats.queue_depth - 1)
        if stats.queue_depth == 0:
            stats.oldest_enqueue_time = None

    # ------------------------------------------------------------------
    # Idempotency key housekeeping
    # ------------------------------------------------------------------

    def _expire_old_idempotency_keys(self) -> None:
        cutoff = time.monotonic() - self._idempotency_ttl
        expired = [k for k, t in self._seen_idempotency_keys.items() if t < cutoff]
        for k in expired:
            del self._seen_idempotency_keys[k]

    # ------------------------------------------------------------------
    # Stats / DLQ accessors
    # ------------------------------------------------------------------

    @property
    def dead_letters(self) -> list[dict[str, Any]]:
        """In-memory dead letter entries (last MAX_RETRIES failure per handler)."""
        return list(self._dlq_in_memory)

    @property
    def dlq_store(self) -> Any:
        """The persistent DlqStore instance, or None if not configured."""
        return self._dlq

    def stats(self) -> BusStats:
        """Return aggregate statistics about the bus."""
        total_dl = sum(s.dead_lettered for s in self._topic_stats.values())
        topic_counts = {t: s.published for t, s in self._topic_stats.items()}
        return BusStats(
            total_published=self._total_published,
            total_delivered=self._total_delivered,
            total_dead_letters=total_dl,
            active_topics=sorted(t for t, s in self._topic_stats.items() if s.published > 0),
            topic_counts=topic_counts,
            topic_stats=dict(self._topic_stats),
        )

    def clear_dead_letters(self) -> int:
        """Remove all in-memory dead letter entries. Returns the count removed."""
        count = len(self._dlq_in_memory)
        self._dlq_in_memory.clear()
        return count

    # ------------------------------------------------------------------
    # Graceful drain
    # ------------------------------------------------------------------

    async def drain(self, timeout: float = DRAIN_TIMEOUT_SECONDS) -> None:
        """Wait for all in-flight handler tasks to complete.

        Returns when all tasks finish or when timeout is reached.
        """
        if not self._active_tasks:
            return
        pending = list(self._active_tasks)
        logger.info("draining %d in-flight message tasks (timeout=%.1fs)", len(pending), timeout)
        try:
            await asyncio.wait_for(
                asyncio.gather(*pending, return_exceptions=True),
                timeout=timeout,
            )
        except TimeoutError:
            logger.warning("bus drain timed out after %.1fs; some messages may be lost", timeout)
