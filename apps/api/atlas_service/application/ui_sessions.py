"""Short lived UI sessions issued when the native window opens."""

from __future__ import annotations

import secrets
from dataclasses import dataclass

from atlas_service.domain.clock import utc_now

HANDOFF_TOKEN_TTL_SECONDS = 30
SESSION_TOKEN_TTL_SECONDS = 12 * 60 * 60
TOKEN_BYTES = 32


@dataclass(frozen=True, slots=True)
class _IssuedToken:
    """One issued secret together with the moment it stops being valid."""

    value: str
    expires_at: float


class UiSessionService:
    """Issues one time handoff codes and the UI sessions they unlock.

    The window URL carries a handoff code with a short lifetime. The web page
    exchanges that code once for a session cookie, so the per-run service
    token never reaches the browser or any file the browser can read.
    """

    def __init__(self) -> None:
        self._handoffs: dict[str, _IssuedToken] = {}
        self._sessions: dict[str, _IssuedToken] = {}

    def issue_handoff(self) -> str:
        """Create a fresh one time code for the next window open."""
        self._prune_expired()
        value = secrets.token_urlsafe(TOKEN_BYTES)
        self._handoffs[value] = _IssuedToken(
            value=value,
            expires_at=utc_now().timestamp() + HANDOFF_TOKEN_TTL_SECONDS,
        )
        return value

    def exchange_handoff(self, handoff: str) -> str | None:
        """Consume a handoff code and return a session token for the page."""
        self._prune_expired()
        issued = self._handoffs.pop(handoff, None)
        if issued is None:
            return None
        session_value = secrets.token_urlsafe(TOKEN_BYTES)
        self._sessions[session_value] = _IssuedToken(
            value=session_value,
            expires_at=utc_now().timestamp() + SESSION_TOKEN_TTL_SECONDS,
        )
        return session_value

    def is_valid_session(self, session_token: str) -> bool:
        """Whether a presented session token is still active."""
        self._prune_expired()
        return session_token in self._sessions

    def session_ttl_seconds(self) -> int:
        """Lifetime advertised to the browser cookie."""
        return SESSION_TOKEN_TTL_SECONDS

    def _prune_expired(self) -> None:
        now = utc_now().timestamp()
        self._handoffs = {
            value: issued
            for value, issued in self._handoffs.items()
            if issued.expires_at > now
        }
        self._sessions = {
            value: issued
            for value, issued in self._sessions.items()
            if issued.expires_at > now
        }
