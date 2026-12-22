"""Lightweight span-based tracing for the Atlas service."""

from __future__ import annotations

import collections
import logging
import threading
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

logger = logging.getLogger("atlas.tracing")


@dataclass
class SpanContext:
    """A single recorded span."""

    trace_id: str
    span_id: str
    parent_span_id: str | None
    name: str
    started_at: datetime
    ended_at: datetime | None = None
    duration_ms: float | None = None
    success: bool | None = None
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "trace_id": self.trace_id,
            "span_id": self.span_id,
            "parent_span_id": self.parent_span_id,
            "name": self.name,
            "started_at": self.started_at.isoformat(),
            "ended_at": self.ended_at.isoformat() if self.ended_at else None,
            "duration_ms": self.duration_ms,
            "success": self.success,
            "error": self.error,
        }


class Tracer:
    """Collects spans in a bounded in-memory deque."""

    def __init__(self) -> None:
        self._spans: collections.deque[SpanContext] = collections.deque(maxlen=500)
        self._lock = threading.Lock()

    def generate_trace_id(self) -> str:
        return uuid.uuid4().hex

    def generate_span_id(self) -> str:
        return uuid.uuid4().hex

    def start_span(
        self,
        name: str,
        trace_id: str,
        parent_span_id: str | None = None,
    ) -> SpanContext:
        return SpanContext(
            trace_id=trace_id,
            span_id=self.generate_span_id(),
            parent_span_id=parent_span_id,
            name=name,
            started_at=datetime.now(tz=UTC),
        )

    def end_span(
        self,
        span: SpanContext,
        success: bool = True,
        error: str | None = None,
    ) -> None:
        span.ended_at = datetime.now(tz=UTC)
        span.duration_ms = (
            (span.ended_at - span.started_at).total_seconds() * 1000
        )
        span.success = success
        span.error = error
        logger.debug(
            "span trace_id=%s span_id=%s name=%s duration_ms=%.2f",
            span.trace_id,
            span.span_id,
            span.name,
            span.duration_ms,
        )
        with self._lock:
            self._spans.append(span)

    def get_recent(self, limit: int = 50) -> list[SpanContext]:
        with self._lock:
            items = list(self._spans)
        return items[-limit:]


_tracer = Tracer()


def get_tracer() -> Tracer:
    return _tracer
