"""Long-term memory store backed by SQLite.

Stores user preferences and learned patterns as key-value pairs.
The schema is intentionally simple: preference_key, preference_value,
updated_at. No ORM dependency; uses the standard library sqlite3.
"""

from __future__ import annotations

import re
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
CREATE TABLE IF NOT EXISTS learned_engines (
    domain          TEXT PRIMARY KEY,
    engine          TEXT NOT NULL,
    quality         TEXT,
    use_count       INTEGER NOT NULL DEFAULT 1,
    updated_at      TEXT NOT NULL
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

PREFERENCE_PATTERNS: Final[list[tuple[re.Pattern[str], str, str | None]]] = [
    (re.compile(r"always use (yt-dlp|aria2|http|my-dl) for (.+)", re.I), "engine", "site"),
    (re.compile(r"use (yt-dlp|aria2|http|my-dl) for (.+) always", re.I), "engine", "site"),
    (re.compile(r"prefer (yt-dlp|aria2|http|my-dl) for (.+)", re.I), "engine", "site"),
    (
        re.compile(r"always download in (1080p|720p|480p|360p|4k|best|audio.?only)", re.I),
        "quality",
        None,
    ),
    (
        re.compile(r"default quality (1080p|720p|480p|360p|4k|best|audio.?only)", re.I),
        "quality",
        None,
    ),
    (
        re.compile(r"set default engine to (yt-dlp|aria2|http|my-dl)", re.I),
        "global_engine",
        None,
    ),
    (
        re.compile(r"always use (yt-dlp|aria2|http|my-dl)", re.I),
        "global_engine",
        None,
    ),
]


class LongTermMemory:
    """SQLite-backed store for user preferences and learned download patterns.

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

    def record_successful_download(
        self,
        url: str,
        engine: str,
        quality: str | None = None,
    ) -> None:
        """Store the engine and quality used for a successful download.

        Groups by domain so preferences accumulate per site.
        """
        from urllib.parse import urlparse
        try:
            domain = urlparse(url).hostname or url
        except Exception:
            domain = url
        now = datetime.now(UTC).isoformat()
        with self._lock:
            with self._connect() as conn:
                existing = conn.execute(
                    "SELECT use_count FROM learned_engines WHERE domain = ?",
                    (domain,),
                ).fetchone()
                if existing is None:
                    conn.execute(
                        """INSERT INTO learned_engines
                           (domain, engine, quality, use_count, updated_at)
                           VALUES (?, ?, ?, 1, ?)""",
                        (domain, engine, quality, now),
                    )
                else:
                    conn.execute(
                        """UPDATE learned_engines
                           SET engine = ?, quality = ?,
                               use_count = use_count + 1, updated_at = ?
                           WHERE domain = ?""",
                        (engine, quality, now, domain),
                    )

    def get_learned_engine(self, url: str) -> str | None:
        """Return the most recently learned engine for the domain in the URL."""
        from urllib.parse import urlparse
        try:
            domain = urlparse(url).hostname or url
        except Exception:
            domain = url
        with self._connect() as conn:
            row = conn.execute(
                "SELECT engine FROM learned_engines "
                "WHERE domain = ? ORDER BY updated_at DESC LIMIT 1",
                (domain,),
            ).fetchone()
        return row[0] if row else None

    def apply_explicit_preference(self, text: str) -> bool:
        """Parse a user statement like 'always use yt-dlp for YouTube' and persist it.

        Returns True if a preference was detected and stored.
        """
        for pattern, pref_type, _context_key in PREFERENCE_PATTERNS:
            m = pattern.search(text)
            if m is None:
                continue
            if pref_type == "engine" and len(m.groups()) >= 2:
                engine = m.group(1).lower()
                site = m.group(2).strip().rstrip(".")
                domain_key = f"preferred_engine_for_{site.lower().replace(' ', '_')}"
                self.set(domain_key, engine)
                self.set("preferred_engine", engine)
                return True
            if pref_type == "global_engine":
                engine = m.group(1).lower()
                self.set("preferred_engine", engine)
                return True
            if pref_type == "quality":
                quality = m.group(1).lower().replace("-", "_").replace(" ", "_")
                self.set("preferred_quality", quality)
                return True
        return False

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
