"""FastAPI application factory for Atlas Service."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

from fastapi import APIRouter, Depends, FastAPI

import atlas_service
from atlas_service.api.error_handlers import install_error_handlers
from atlas_service.api.routes.downloads import downloads_router
from atlas_service.api.routes.engines import engines_router
from atlas_service.api.routes.health import health_router
from atlas_service.api.routes.service import service_router
from atlas_service.api.routes.settings import settings_router

if TYPE_CHECKING:
    from atlas_service.container import ServiceContainer

API_PREFIX = "/api/v1"


def create_app(container: ServiceContainer) -> FastAPI:
    """Assemble the service application around a wired container."""

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        await container.downloads.restore_pending()
        yield

    app = FastAPI(
        title="Atlas Service",
        version=atlas_service.__version__,
        summary="Local background core of the Atlas AI platform",
        lifespan=lifespan,
    )
    install_error_handlers(app)
    app.include_router(health_router(container.uptime_origin))
    api = APIRouter(
        prefix=API_PREFIX,
        dependencies=[Depends(container.guard.require)],
    )
    api.include_router(settings_router(container.settings_service, container.engines))
    api.include_router(engines_router(container.engines))
    api.include_router(downloads_router(container.downloads))
    api.include_router(service_router(container.shutdown))
    app.include_router(api)
    return app
