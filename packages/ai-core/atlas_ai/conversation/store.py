"""In-memory session store with TTL expiry.

Sessions are keyed by session_id. Expired sessions are pruned lazily
on access and on each explicit call to prune_expired().
"""

from __future__ import annotations

import threading
from datetime import UTC, datetime, timedelta

from atlas_ai.conversation.session import ConversationSession

DEFAULT_TTL_SECONDS: int = 1800


class SessionStore:
    """Thread-safe in-memory store for ConversationSession objects.

    Args:
        ttl_seconds: Idle timeout in seconds before a session is evicted.
    """

    def __init__(self, ttl_seconds: int = DEFAULT_TTL_SECONDS) -> None:
        self._sessions: dict[str, ConversationSession] = {}
        self._lock = threading.Lock()
        self._ttl = timedelta(seconds=ttl_seconds)

    def get_or_create(self, session_id: str) -> ConversationSession:
        """Return an existing live session or create a new one.

        Expired sessions are replaced with a fresh one.

        Args:
            session_id: Unique identifier for the session.

        Returns:
            The ConversationSession for this id.
        """
        with self._lock:
            existing = self._sessions.get(session_id)
            if existing is not None and self._is_alive(existing):
                return existing
            session = ConversationSession(session_id=session_id)
            self._sessions[session_id] = session
            return session

    def get(self, session_id: str) -> ConversationSession | None:
        """Return the session if it exists and is alive, otherwise None."""
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None or not self._is_alive(session):
                return None
            return session

    def delete(self, session_id: str) -> bool:
        """Remove a session explicitly. Returns True if the session was present."""
        with self._lock:
            return self._sessions.pop(session_id, None) is not None

    def prune_expired(self) -> int:
        """Remove all sessions that have exceeded the TTL.

        Returns:
            The number of sessions removed.
        """
        with self._lock:
            now = datetime.now(UTC)
            dead = [
                sid
                for sid, session in self._sessions.items()
                if now - session.last_active > self._ttl
            ]
            for sid in dead:
                del self._sessions[sid]
            return len(dead)

    def _is_alive(self, session: ConversationSession) -> bool:
        return datetime.now(UTC) - session.last_active <= self._ttl
