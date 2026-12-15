"""Health endpoint used by the desktop shell to detect the service."""

from __future__ import annotations

import time

from fastapi import APIRouter

import atlas_service
from atlas_service.api.schemas import ServiceHealthResponse


def health_router(uptime_origin: float) -> APIRouter:
    """Build the health router bound to the service start time."""

    router = APIRouter(tags=["health"])

    @router.get("/healthz", response_model=ServiceHealthResponse)
    async def health() -> ServiceHealthResponse:
        return ServiceHealthResponse(
            status="ok",
            service="atlas-service",
            version=atlas_service.__version__,
            uptime_seconds=round(time.monotonic() - uptime_origin, 3),
        )

    return router
