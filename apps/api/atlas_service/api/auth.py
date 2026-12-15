"""Bearer token guard for the local service HTTP surface."""

from __future__ import annotations

from typing import Annotated

from fastapi import Header, HTTPException

TOKEN_SCHEME = "Bearer"


class ServiceTokenGuard:
    """Rejects callers that do not present the per-run service token."""

    def __init__(self, token: str) -> None:
        self._expected = f"{TOKEN_SCHEME} {token}"

    async def require(self, authorization: Annotated[str | None, Header()] = None) -> None:
        if authorization != self._expected:
            raise HTTPException(status_code=401, detail="invalid service token")
