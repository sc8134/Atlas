"""Service control endpoints of the service API."""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import APIRouter

from atlas_service.api.schemas import ServiceShutdownResponse

if TYPE_CHECKING:
    from atlas_service.application.shutdown import ShutdownSignal


def service_router(shutdown: ShutdownSignal) -> APIRouter:
    """Build the service control router around the shutdown use case."""

    router = APIRouter(prefix="/service", tags=["service"])

    @router.post("/shutdown", response_model=ServiceShutdownResponse, status_code=202)
    async def stop_service() -> ServiceShutdownResponse:
        shutdown.request()
        return ServiceShutdownResponse(status="stopping")

    return router
