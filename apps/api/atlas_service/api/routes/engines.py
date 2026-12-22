"""Engine availability and capability endpoint of the service API."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from fastapi import APIRouter
from pydantic import BaseModel

if TYPE_CHECKING:
    from atlas_service.domain.ports import EngineGateway

logger = logging.getLogger(__name__)

ENGINE_CAPABILITIES: dict[str, list[str]] = {
    "yt-dlp": ["video", "audio", "streaming", "media_sites", "format_selection"],
    "aria2": ["http", "ftp", "torrent", "multi_connection", "resume"],
    "my-dl": ["http", "https", "resume", "progress_streaming"],
    "http": ["http", "https"],
}

ENGINE_PROTOCOLS: dict[str, list[str]] = {
    "yt-dlp": ["https", "http"],
    "aria2": ["http", "https", "ftp", "magnet"],
    "my-dl": ["http", "https"],
    "http": ["http", "https"],
}

ENGINE_FORMATS: dict[str, list[str]] = {
    "yt-dlp": ["mp4", "webm", "mp3", "m4a", "flac", "opus", "best", "audio-only"],
    "aria2": ["*"],
    "my-dl": ["*"],
    "http": ["*"],
}

ENGINE_INSTALL_TIPS: dict[str, str] = {
    "yt-dlp": "Install with: pip install yt-dlp",
    "aria2": "Download from: https://aria2.github.io",
    "my-dl": "Built-in engine, no install required",
    "http": "Built-in engine, no install required",
}


def get_engine_capabilities(engine_name: str) -> dict[str, list[str] | str]:
    """Return {engine, formats, protocols} for a named engine."""
    return {
        "engine": engine_name,
        "formats": ENGINE_FORMATS.get(engine_name, ["*"]),
        "protocols": ENGINE_PROTOCOLS.get(engine_name, ["http", "https"]),
        "capabilities": ENGINE_CAPABILITIES.get(engine_name, []),
    }


class EngineDetailResponse(BaseModel):
    """Full engine availability report with capabilities."""

    name: str
    available: bool
    capabilities: list[str]
    install_tip: str | None


class EngineCapabilitiesResponse(BaseModel):
    """Full capabilities of one engine."""

    engine: str
    formats: list[str]
    protocols: list[str]
    capabilities: list[str]


class RefreshEnginesResponse(BaseModel):
    """Result of a re-probe request."""

    message: str
    engines: list[EngineDetailResponse]


def engines_router(engines: EngineGateway) -> APIRouter:
    """Build the engine availability router."""

    router = APIRouter(prefix="/engines", tags=["engines"])

    @router.get("", response_model=list[EngineDetailResponse])
    async def list_engines() -> list[EngineDetailResponse]:
        return _build_engine_list(engines)

    @router.get("/capabilities", response_model=list[EngineCapabilitiesResponse])
    async def engine_capabilities_all() -> list[EngineCapabilitiesResponse]:
        """Return capability details (formats and protocols) for every engine."""
        result = []
        for name, _available in engines.describe():
            cap = get_engine_capabilities(name)
            result.append(EngineCapabilitiesResponse(
                engine=name,
                formats=cap.get("formats", ["*"]) if isinstance(cap.get("formats"), list) else ["*"],  # type: ignore[arg-type]
                protocols=cap.get("protocols", ["http", "https"]) if isinstance(cap.get("protocols"), list) else ["http", "https"],  # type: ignore[arg-type]
                capabilities=cap.get("capabilities", []) if isinstance(cap.get("capabilities"), list) else [],  # type: ignore[arg-type]
            ))
        return result

    @router.get("/refresh", response_model=RefreshEnginesResponse)
    async def refresh_engines() -> RefreshEnginesResponse:
        """Re-probe all engine availability without restarting the service."""
        logger.debug("Engine re-probe requested via /engines/refresh")
        engine_list = _build_engine_list(engines)
        for eng in engine_list:
            logger.debug(
                "Engine %s: available=%s",
                eng.name,
                eng.available,
            )
        return RefreshEnginesResponse(
            message="Engine availability refreshed.",
            engines=engine_list,
        )

    return router


def _build_engine_list(engines: EngineGateway) -> list[EngineDetailResponse]:
    result = []
    for name, available in engines.describe():
        tip: str | None = None
        if not available:
            tip = ENGINE_INSTALL_TIPS.get(name)
        result.append(
            EngineDetailResponse(
                name=name,
                available=available,
                capabilities=ENGINE_CAPABILITIES.get(name, []),
                install_tip=tip,
            )
        )
    return result
