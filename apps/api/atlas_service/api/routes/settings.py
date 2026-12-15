"""Settings endpoints of the service API."""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import APIRouter

from atlas_service.api.schemas import (
    SettingsResponse,
    SettingsUpdateRequest,
    settings_response,
    settings_update_from_request,
)

if TYPE_CHECKING:
    from atlas_service.application.settings_service import SettingsService
    from atlas_service.domain.ports import EngineGateway


def settings_router(
    settings_service: SettingsService,
    engines: EngineGateway,
) -> APIRouter:
    """Build the settings router around the settings use cases."""

    router = APIRouter(prefix="/settings", tags=["settings"])

    @router.get("", response_model=SettingsResponse)
    async def read_settings() -> SettingsResponse:
        return settings_response(settings_service.current(), engines.names())

    @router.put("", response_model=SettingsResponse)
    async def update_settings(payload: SettingsUpdateRequest) -> SettingsResponse:
        updated = settings_service.update(settings_update_from_request(payload))
        return settings_response(updated, engines.names())

    return router
