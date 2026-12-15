"""Download lifecycle endpoints of the service API."""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import APIRouter, status

from atlas_service.api.schemas import (
    CreateDownloadRequest,
    DownloadResponse,
    download_response,
)

if TYPE_CHECKING:
    from atlas_service.application.download_service import DownloadService


def downloads_router(downloads: DownloadService) -> APIRouter:
    """Build the download router around the queue use cases."""

    router = APIRouter(prefix="/downloads", tags=["downloads"])

    @router.post("", response_model=DownloadResponse, status_code=status.HTTP_201_CREATED)
    async def create_download(payload: CreateDownloadRequest) -> DownloadResponse:
        return download_response(downloads.enqueue(str(payload.url)))

    @router.get("", response_model=list[DownloadResponse])
    async def list_downloads() -> list[DownloadResponse]:
        return [download_response(item) for item in downloads.list_downloads()]

    @router.get("/{download_id}", response_model=DownloadResponse)
    async def read_download(download_id: str) -> DownloadResponse:
        return download_response(downloads.get(download_id))

    @router.post("/{download_id}/pause", response_model=DownloadResponse)
    async def pause_download(download_id: str) -> DownloadResponse:
        return download_response(downloads.pause(download_id))

    @router.post("/{download_id}/resume", response_model=DownloadResponse)
    async def resume_download(download_id: str) -> DownloadResponse:
        return download_response(downloads.resume(download_id))

    @router.post("/{download_id}/retry", response_model=DownloadResponse)
    async def retry_download(download_id: str) -> DownloadResponse:
        return download_response(downloads.retry(download_id))

    return router
