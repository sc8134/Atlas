"""Bearer token guard for the local service HTTP surface."""

from __future__ import annotations

from typing import TYPE_CHECKING, Annotated

from fastapi import Cookie, Header, HTTPException

from atlas_service.application.ui_access import UI_SESSION_COOKIE

if TYPE_CHECKING:
    from atlas_service.application.ui_access import UiAccess

TOKEN_SCHEME = "Bearer"


class ServiceTokenGuard:
    """Accepts the per-run service token or a live UI session cookie."""

    def __init__(self, token: str, ui_access: UiAccess) -> None:
        self._expected = f"{TOKEN_SCHEME} {token}"
        self._ui_access = ui_access

    async def require(
        self,
        authorization: Annotated[str | None, Header()] = None,
        atlas_ui_session: Annotated[
            str | None, Cookie(alias=UI_SESSION_COOKIE)
        ] = None,
    ) -> None:
        if authorization == self._expected:
            return
        if self._ui_access.authorize_session(atlas_ui_session):
            return
        raise HTTPException(status_code=401, detail="invalid service token")
