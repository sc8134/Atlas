"""Persistent Dead Letter Queue backed by SQLite.

Failed messages (after MAX_RETRIES exhausted) are written here so they
survive service restarts. Provides list, inspect, replay, and discard APIs.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from atlas_agents.bus.envelope import MessageEnvelope

logger = logging.getLogger(__name__)

CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS dead_letters (
    id          TEXT PRIMARY KEY,
    envelope_id TEXT NOT NULL,
    topic       TEXT NOT NULL,
    source_agent TEXT NOT NULL,
    correlation_id TEXT NOT NULL,
    handler_name TEXT NOT NULL,
    last_error  TEXT NOT NULL,
    retry_history TEXT NOT NULL,
    envelope_json TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    replayed    INTEGER NOT NULL DEFAULT 0
)
"""


@dataclass
class DlqEntry:
    """One entry in the persistent dead letter queue.

    Attributes:
        dlq_id: Unique DLQ record identifier.
        envelope_id: ID of the original message envelope.
        topic: Topic the message was published to.
        source_agent: Agent that published the message.
        correlation_id: Correlation ID of the original message.
        handler_name: Qualified name of the handler that failed.
        last_error: Error text from the final attempt.
        retry_history: List of (attempt, error) pairs.
        envelope: The full original envelope.
        recorded_at: UTC time the DLQ entry was written.
        replayed: Whether the entry has been replayed.
    """

    dlq_id: str
    envelope_id: str
    topic: str
    source_agent: str
    correlation_id: str
    handler_name: str
    last_error: str
    retry_history: list[dict[str, Any]]
    envelope: MessageEnvelope
    recorded_at: datetime
    replayed: bool


class DlqStore:
    """Thread-safe SQLite-backed dead letter queue store."""

    def __init__(self, db_path: str | Path) -> None:
        self._db_path = str(db_path)
        self._lock = threading.Lock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(CREATE_TABLE)
                conn.commit()
            finally:
                conn.close()

    def persist(
        self,
        envelope: MessageEnvelope,
        handler_name: str,
        last_error: str,
        retry_history: list[dict[str, Any]],
    ) -> str:
        """Write a failed envelope to the DLQ. Returns the new DLQ entry ID."""
        dlq_id = uuid.uuid4().hex
        now = datetime.now(tz=UTC).isoformat()
        env_json = json.dumps(envelope.to_dict())
        history_json = json.dumps(retry_history)
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO dead_letters
                        (id, envelope_id, topic, source_agent, correlation_id,
                         handler_name, last_error, retry_history, envelope_json, recorded_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        dlq_id,
                        envelope.id,
                        envelope.topic,
                        envelope.source_agent,
                        envelope.correlation_id,
                        handler_name,
                        last_error,
                        history_json,
                        env_json,
                        now,
                    ),
                )
                conn.commit()
            finally:
                conn.close()
        logger.warning(
            "DLQ: persisted message id=%s topic=%s handler=%s",
            envelope.id,
            envelope.topic,
            handler_name,
        )
        return dlq_id

    def list_entries(self, limit: int = 100, offset: int = 0) -> list[DlqEntry]:
        """Return up to limit DLQ entries ordered newest first."""
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT * FROM dead_letters ORDER BY recorded_at DESC LIMIT ? OFFSET ?",
                    (limit, offset),
                ).fetchall()
            finally:
                conn.close()
        return [self._row_to_entry(r) for r in rows]

    def get_entry(self, dlq_id: str) -> DlqEntry | None:
        """Return one DLQ entry by ID, or None if not found."""
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM dead_letters WHERE id = ?", (dlq_id,)
                ).fetchone()
            finally:
                conn.close()
        if row is None:
            return None
        return self._row_to_entry(row)

    def mark_replayed(self, dlq_id: str) -> bool:
        """Mark a DLQ entry as replayed. Returns True if the row existed."""
        with self._lock:
            conn = self._connect()
            try:
                cur = conn.execute(
                    "UPDATE dead_letters SET replayed = 1 WHERE id = ?", (dlq_id,)
                )
                conn.commit()
                return cur.rowcount > 0
            finally:
                conn.close()

    def discard(self, dlq_id: str) -> bool:
        """Delete a DLQ entry. Returns True if the row existed."""
        with self._lock:
            conn = self._connect()
            try:
                cur = conn.execute("DELETE FROM dead_letters WHERE id = ?", (dlq_id,))
                conn.commit()
                return cur.rowcount > 0
            finally:
                conn.close()

    def count(self) -> int:
        """Return the total number of DLQ entries (including replayed)."""
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute("SELECT COUNT(*) FROM dead_letters").fetchone()
                return int(row[0]) if row else 0
            finally:
                conn.close()

    @staticmethod
    def _row_to_entry(row: sqlite3.Row) -> DlqEntry:
        raw = dict(row)
        env_dict = json.loads(raw["envelope_json"])
        ts_raw = env_dict.get("timestamp", "")
        try:
            ts = datetime.fromisoformat(ts_raw)
        except Exception:
            ts = datetime.now(tz=UTC)
        envelope = MessageEnvelope(
            id=env_dict.get("id", uuid.uuid4().hex),
            topic=env_dict["topic"],
            payload=env_dict.get("payload", {}),
            source_agent=env_dict.get("source_agent", "unknown"),
            correlation_id=env_dict.get("correlation_id", uuid.uuid4().hex),
            causation_id=env_dict.get("causation_id"),
            timestamp=ts,
            schema_version=env_dict.get("schema_version", "1.0"),
            retry_count=int(env_dict.get("retry_count", 0)),
            idempotency_key=env_dict.get("idempotency_key"),
        )
        recorded_raw = raw.get("recorded_at", "")
        try:
            recorded_at = datetime.fromisoformat(recorded_raw)
        except Exception:
            recorded_at = datetime.now(tz=UTC)
        return DlqEntry(
            dlq_id=raw["id"],
            envelope_id=raw["envelope_id"],
            topic=raw["topic"],
            source_agent=raw["source_agent"],
            correlation_id=raw["correlation_id"],
            handler_name=raw["handler_name"],
            last_error=raw["last_error"],
            retry_history=json.loads(raw.get("retry_history", "[]")),
            envelope=envelope,
            recorded_at=recorded_at,
            replayed=bool(raw.get("replayed", 0)),
        )
