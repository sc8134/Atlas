"""UI handoff endpoint that turns a window token into a session cookie."""

from __future__ import annotations

from typing import TYPE_CHECKING, Annotated

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import RedirectResponse

from atlas_service.application.ui_access import SESSION_TTL_SECONDS, UI_SESSION_COOKIE

if TYPE_CHECKING:
    from atlas_service.application.ui_access import UiAccess

UI_LANDING = "/ui"


def ui_router(ui_access: UiAccess) -> APIRouter:
    """Build the public UI handoff router."""

    router = APIRouter(tags=["ui"])

    @router.get("/ui/start")
    async def start_ui_session(
        token: Annotated[str | None, Query()] = None,
    ) -> RedirectResponse:
        session = ui_access.exchange_handoff(token or "")
        if session is None:
            raise HTTPException(status_code=401, detail="invalid ui handoff token")
        response = RedirectResponse(UI_LANDING, status_code=303)
        response.set_cookie(
            UI_SESSION_COOKIE,
            session.token,
            max_age=SESSION_TTL_SECONDS,
            httponly=True,
            samesite="strict",
            path="/",
        )
        return response

    return router
