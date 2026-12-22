"""MessageEnvelope: the validated typed container for all bus messages.

Every field listed as Required in the architecture checklist is enforced at
construction time. Missing required fields raise ValueError immediately so
invalid messages never reach subscribers.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

SCHEMA_VERSION = "1.0"


def _new_id() -> str:
    return uuid.uuid4().hex


@dataclass(slots=True)
class MessageEnvelope:
    """A single validated message on the Atlas message bus.

    Required fields (architecture checklist section 1.1):
      id, correlation_id, timestamp, source_agent, topic, schema_version,
      payload, retry_count

    Optional fields:
      causation_id, deadline, idempotency_key, trace_id
    """

    topic: str
    payload: dict[str, Any]
    source_agent: str
    id: str = field(default_factory=_new_id)
    correlation_id: str = field(default_factory=_new_id)
    causation_id: str | None = None
    timestamp: datetime = field(default_factory=lambda: datetime.now(tz=UTC))
    schema_version: str = SCHEMA_VERSION
    retry_count: int = 0
    deadline: datetime | None = None
    idempotency_key: str | None = None
    trace_id: str = field(default_factory=lambda: uuid.uuid4().hex)

    def __post_init__(self) -> None:
        """Validate that every required field is present and non-empty."""
        missing = []
        if not self.topic:
            missing.append("topic")
        if not self.source_agent:
            missing.append("source_agent")
        if not self.id:
            missing.append("id")
        if not self.correlation_id:
            missing.append("correlation_id")
        if self.payload is None:
            missing.append("payload")
        if not self.schema_version:
            missing.append("schema_version")
        if missing:
            raise ValueError(f"MessageEnvelope is missing required fields: {missing}")

    def with_retry(self) -> MessageEnvelope:
        """Return a copy of this envelope with retry_count incremented by one."""
        return MessageEnvelope(
            topic=self.topic,
            payload=self.payload,
            source_agent=self.source_agent,
            id=self.id,
            correlation_id=self.correlation_id,
            causation_id=self.causation_id,
            timestamp=self.timestamp,
            schema_version=self.schema_version,
            retry_count=self.retry_count + 1,
            deadline=self.deadline,
            idempotency_key=self.idempotency_key,
            trace_id=self.trace_id,
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize the envelope to a plain dict for storage."""
        return {
            "id": self.id,
            "topic": self.topic,
            "payload": self.payload,
            "source_agent": self.source_agent,
            "correlation_id": self.correlation_id,
            "causation_id": self.causation_id,
            "timestamp": self.timestamp.isoformat(),
            "schema_version": self.schema_version,
            "retry_count": self.retry_count,
            "deadline": self.deadline.isoformat() if self.deadline else None,
            "idempotency_key": self.idempotency_key,
            "trace_id": self.trace_id,
        }
