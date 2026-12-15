"""One time handoff tokens and cookie sessions for the web UI."""

from __future__ import annotations

import secrets
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from atlas_service.domain.clock import utc_now

UI_SESSION_COOKIE = "atlas_ui_session"
HANDOFF_TTL_SECONDS = 120
SESSION_TTL_SECONDS = 12 * 60 * 60
TOKEN_BYTES = 32


@dataclass(frozen=True, slots=True)
class UiHandoff:
    """Single use token carried by the window launch URL."""

    token: str
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class UiSession:
    """Cookie value authorizing the UI origin for one sitting."""

    token: str
    expires_at: datetime


class UiAccess:
    """Issues the window handoff and exchanges it for a UI session."""

    def __init__(
        self,
        clock: Callable[[], datetime] = utc_now,
        handoff_ttl: timedelta = timedelta(seconds=HANDOFF_TTL_SECONDS),
        session_ttl: timedelta = timedelta(seconds=SESSION_TTL_SECONDS),
    ) -> None:
        self._clock = clock
        self._handoff_ttl = handoff_ttl
        self._session_ttl = session_ttl
        self._handoffs: dict[str, datetime] = {}
        self._sessions: dict[str, datetime] = {}
        self._lock = threading.Lock()

    def issue_handoff(self) -> UiHandoff:
        """Mint a one time token for the window launch URL."""
        now = self._clock()
        token = secrets.token_urlsafe(TOKEN_BYTES)
        expiry = now + self._handoff_ttl
        with self._lock:
            self._purge(now)
            self._handoffs[token] = expiry
        return UiHandoff(token=token, expires_at=expiry)

    def exchange_handoff(self, token: str) -> UiSession | None:
        """Turn a valid handoff token into a session, consuming the token."""
        now = self._clock()
        with self._lock:
            self._purge(now)
            expiry = self._handoffs.pop(token, None)
        if expiry is None or expiry <= now:
            return None
        session_token = secrets.token_urlsafe(TOKEN_BYTES)
        session = UiSession(token=session_token, expires_at=now + self._session_ttl)
        with self._lock:
            self._sessions[session_token] = session.expires_at
        return session

    def authorize_session(self, token: str | None) -> bool:
        """Whether the presented UI session cookie is still valid."""
        if token is None:
            return False
        now = self._clock()
        with self._lock:
            self._purge(now)
            expiry = self._sessions.get(token)
        return expiry is not None and expiry > now

    def _purge(self, now: datetime) -> None:
        for store in (self._handoffs, self._sessions):
            expired = [key for key, expiry in store.items() if expiry <= now]
            for key in expired:
                store.pop(key, None)
