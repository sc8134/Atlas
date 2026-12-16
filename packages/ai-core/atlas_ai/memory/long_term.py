"""Long-term memory store backed by SQLite.

Stores user preferences and learned patterns as key-value pairs.
The schema is intentionally simple: preference_key, preference_value,
updated_at. No ORM dependency; uses the standard library sqlite3.
"""

from __future__ import annotations

import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

SCHEMA: Final[str] = """
CREATE TABLE IF NOT EXISTS preferences (
    preference_key   TEXT PRIMARY KEY,
    preference_value TEXT NOT NULL,
    updated_at       TEXT NOT NULL
);
"""

KNOWN_KEYS: Final[frozenset[str]] = frozenset(
    {
        "preferred_quality",
        "default_priority",
        "preferred_engine",
        "organize_by_category",
        "default_format",
        "max_concurrent_downloads",
    }
)


class LongTermMemory:
    """SQLite-backed store for user preferences.

    Thread-safe; uses a per-instance lock around every write.

    Args:
        db_path: Path to the SQLite file. Directories are created as needed.
    """

    def __init__(self, db_path: Path) -> None:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._db_path = db_path
        self._lock = threading.Lock()
        with self._connect() as conn:
            conn.executescript(SCHEMA)

    def set(self, key: str, value: str) -> None:
        """Upsert a preference value.

        Args:
            key: Preference key name.
            value: String value to store.
        """
        now = datetime.now(UTC).isoformat()
        with self._lock:
            with self._connect() as conn:
                conn.execute(
                    """
                    INSERT INTO preferences (preference_key, preference_value, updated_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT(preference_key) DO UPDATE
                        SET preference_value = excluded.preference_value,
                            updated_at = excluded.updated_at
                    """,
                    (key, value, now),
                )

    def get(self, key: str) -> str | None:
        """Retrieve a stored preference value.

        Args:
            key: Preference key name.

        Returns:
            The stored string value, or None if not set.
        """
        with self._connect() as conn:
            row = conn.execute(
                "SELECT preference_value FROM preferences WHERE preference_key = ?",
                (key,),
            ).fetchone()
        return row[0] if row else None

    def get_all(self) -> dict[str, str]:
        """Return all stored preferences as a plain dict."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT preference_key, preference_value FROM preferences"
            ).fetchall()
        return {row[0]: row[1] for row in rows}

    def delete(self, key: str) -> None:
        """Remove a single preference entry."""
        with self._lock:
            with self._connect() as conn:
                conn.execute(
                    "DELETE FROM preferences WHERE preference_key = ?", (key,)
                )

    def inject_context(self) -> dict[str, str]:
        """Return all preferences for injection into the NLP pipeline context.

        Only well-known preference keys are returned to avoid leaking
        unexpected data into the classifier.
        """
        all_prefs = self.get_all()
        return {k: v for k, v in all_prefs.items() if k in KNOWN_KEYS}

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.row_factory = sqlite3.Row
        return conn
