"""Download lifecycle endpoints of the service API."""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import APIRouter, Query, status

from atlas_service.api.schemas import (
    CreateDownloadRequest,
    DownloadResponse,
    ProgressResponse,
    download_response,
)
from atlas_service.domain.downloads import DownloadPriority

if TYPE_CHECKING:
    from atlas_service.application.download_service import DownloadService


def downloads_router(downloads: DownloadService) -> APIRouter:
    """Build the download router around the queue use cases."""

    router = APIRouter(prefix="/downloads", tags=["downloads"])

    @router.post("", response_model=DownloadResponse, status_code=status.HTTP_201_CREATED)
    async def create_download(payload: CreateDownloadRequest) -> DownloadResponse:
        priority = DownloadPriority(payload.priority)
        return download_response(
            downloads.enqueue(str(payload.url), priority, payload.format_option)
        )

    @router.get("", response_model=list[DownloadResponse])
    async def list_downloads(
        status: str | None = Query(default=None, description="Filter by status"),
        limit: int = Query(default=100, ge=1, le=1000),
        offset: int = Query(default=0, ge=0),
    ) -> list[DownloadResponse]:
        items = downloads.list_downloads(status=status)
        return [download_response(item) for item in list(items)[offset : offset + limit]]

    @router.get("/{download_id}", response_model=DownloadResponse)
    async def read_download(download_id: str) -> DownloadResponse:
        return download_response(downloads.get(download_id))

    @router.get("/{download_id}/progress", response_model=ProgressResponse)
    async def get_progress(download_id: str) -> ProgressResponse:
        progress = downloads.get_progress(download_id)
        return ProgressResponse(
            download_id=str(progress["download_id"]),
            status=str(progress["status"]),
            received_bytes=int(str(progress["received_bytes"])),
            total_bytes=(
                int(str(progress["total_bytes"])) if progress["total_bytes"] is not None else None
            ),
            speed_bytes_per_second=float(str(progress["speed_bytes_per_second"])),
            eta_seconds=(
                float(str(progress["eta_seconds"])) if progress["eta_seconds"] is not None else None
            ),
        )

    @router.post("/{download_id}/pause", response_model=DownloadResponse)
    async def pause_download(download_id: str) -> DownloadResponse:
        return download_response(downloads.pause(download_id))

    @router.post("/{download_id}/resume", response_model=DownloadResponse)
    async def resume_download(download_id: str) -> DownloadResponse:
        return download_response(downloads.resume(download_id))

    @router.post("/{download_id}/cancel", response_model=DownloadResponse)
    async def cancel_download(download_id: str) -> DownloadResponse:
        return download_response(downloads.cancel(download_id))

    @router.post("/{download_id}/retry", response_model=DownloadResponse)
    async def retry_download(download_id: str) -> DownloadResponse:
        return download_response(downloads.retry(download_id))

    return router
