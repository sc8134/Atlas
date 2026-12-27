"""FastAPI application factory for Atlas Service."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import TYPE_CHECKING

from fastapi import APIRouter, Depends, FastAPI

import atlas_service
from atlas_service.api.error_handlers import install_error_handlers
from atlas_service.api.middleware import TracingMiddleware
from atlas_service.api.routes.agents import agents_router
from atlas_service.api.routes.ai import ai_router, search_router
from atlas_service.api.routes.search import media_search_router
from atlas_service.api.routes.diagnostics import diagnostics_router
from atlas_service.api.routes.downloads import downloads_router
from atlas_service.api.routes.engines import engines_router
from atlas_service.api.routes.health import health_router
from atlas_service.api.routes.media import media_router
from atlas_service.api.routes.queue import queue_router
from atlas_service.api.routes.service import service_router
from atlas_service.api.routes.settings import settings_router
from atlas_service.api.routes.ui import ui_router
from atlas_service.api.static import install_web_app

if TYPE_CHECKING:
    from atlas_service.container import ServiceContainer

API_PREFIX = "/api/v1"


def create_app(
    container: ServiceContainer,
    web_root: Path | None = None,
) -> FastAPI:
    """Assemble the service application around a wired container."""

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        await container.downloads.restore_pending()
        await container.agent_registry.start_all()
        # Start ConversionQueue unconditionally so FFmpeg availability is checked
        # and the worker runs regardless of whether MediaAgent is enabled.
        # (When MediaAgent is enabled it also calls start() internally, but
        # ConversionQueue.start() is idempotent and returns early when already running.)
        await container.conversion_queue.start()
        # Load the local model when it is already on disk; the download itself
        # is deferred to the lazy trigger (POST /api/v1/ai/model-start) so app
        # startup never starts a multi-gigabyte download.
        llm = container.ai_pipeline.llm
        if llm is not None:
            await llm.ensure_ready(allow_download=False)
        # Tier 2 tiny model: same lazy rule -- load only when already on disk.
        tiny = container.ai_pipeline.tiny_llm
        if tiny is not None:
            await tiny.ensure_ready(allow_download=False)
        try:
            yield
        finally:
            await container.agent_registry.stop_all()
            await container.conversion_queue.stop()
            await container.bus.drain(timeout=10.0)

    app = FastAPI(
        title="Atlas Service",
        version=atlas_service.__version__,
        summary="Local background core of the Atlas AI platform",
        lifespan=lifespan,
    )
    app.add_middleware(TracingMiddleware)
    install_error_handlers(app)
    app.include_router(health_router(container.uptime_origin))
    app.include_router(ui_router(container.ui_access))
    api = APIRouter(
        prefix=API_PREFIX,
        dependencies=[Depends(container.guard.require)],
    )
    api.include_router(settings_router(
        container.settings_service, container.engines, container.settings,
        container.ai_pipeline,
    ))
    api.include_router(engines_router(container.engines))
    api.include_router(downloads_router(
        container.downloads,
        session_factory=container.downloads.session_factory,
    ))
    api.include_router(queue_router(container.downloads))
    api.include_router(service_router(container.shutdown))
    api.include_router(ai_router(
        container.ai_pipeline,
        container.downloads,
        container.bus,
        media_library=container.media_library,
        conversion_queue=container.conversion_queue,
        tool_registry=container.tool_registry,
        service_settings=container.settings,
    ))
    api.include_router(search_router(container.bus))
    api.include_router(media_search_router(container.bus))
    api.include_router(agents_router(container.agent_registry, container.bus))
    api.include_router(media_router(
        library=container.media_library,
        queue=container.conversion_queue,
        download_directory=str(
            container.settings_service.current().download_directory
        ),
    ))
    api.include_router(diagnostics_router(
        settings=container.settings,
        bus=container.bus,
        agent_registry=container.agent_registry,
    ))
    app.include_router(api)
    install_web_app(app, web_root)
    return app
