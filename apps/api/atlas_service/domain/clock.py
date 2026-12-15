"""Time helpers shared across the domain model."""

from __future__ import annotations

from datetime import UTC, datetime


def utc_now() -> datetime:
    """Current timezone aware UTC timestamp."""
    return datetime.now(UTC)


def to_iso(value: datetime) -> str:
    """Persist timestamps as unambiguous ISO 8601 strings."""
    return value.isoformat()


def from_iso(value: str) -> datetime:
    """Read back timestamps persisted with `to_iso`."""
    return datetime.fromisoformat(value)
