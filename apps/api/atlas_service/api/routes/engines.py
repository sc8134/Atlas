"""Engine availability endpoint of the service API."""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import APIRouter

from atlas_service.api.schemas import EngineStatusResponse

if TYPE_CHECKING:
    from atlas_service.domain.ports import EngineGateway


def engines_router(engines: EngineGateway) -> APIRouter:
    """Build the engine availability router."""

    router = APIRouter(prefix="/engines", tags=["engines"])

    @router.get("", response_model=list[EngineStatusResponse])
    async def list_engines() -> list[EngineStatusResponse]:
        return [
            EngineStatusResponse(name=name, available=available)
            for name, available in engines.describe()
        ]

    return router
