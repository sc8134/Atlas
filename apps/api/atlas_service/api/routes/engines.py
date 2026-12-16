"""Engine availability and capability endpoint of the service API."""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import APIRouter
from pydantic import BaseModel

if TYPE_CHECKING:
    from atlas_service.domain.ports import EngineGateway

ENGINE_CAPABILITIES: dict[str, list[str]] = {
    "yt-dlp": ["video", "audio", "streaming", "media_sites", "format_selection"],
    "aria2": ["http", "ftp", "torrent", "multi_connection", "resume"],
    "my-dl": ["custom_sources"],
    "http": ["http", "https", "resume"],
}


class EngineDetailResponse(BaseModel):
    """Full engine availability report with capabilities."""

    name: str
    available: bool
    capabilities: list[str]


def engines_router(engines: EngineGateway) -> APIRouter:
    """Build the engine availability router."""

    router = APIRouter(prefix="/engines", tags=["engines"])

    @router.get("", response_model=list[EngineDetailResponse])
    async def list_engines() -> list[EngineDetailResponse]:
        return [
            EngineDetailResponse(
                name=name,
                available=available,
                capabilities=ENGINE_CAPABILITIES.get(name, []),
            )
            for name, available in engines.describe()
        ]

    return router
