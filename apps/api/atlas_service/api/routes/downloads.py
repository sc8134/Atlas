"""Download lifecycle endpoints of the service API."""

from __future__ import annotations

import asyncio
import json
import platform
import subprocess
from collections.abc import AsyncGenerator
from pathlib import Path
from typing import TYPE_CHECKING

from fastapi import APIRouter, Query, status
from fastapi.responses import JSONResponse, StreamingResponse

from atlas_service.api.schemas import (
    CreateDownloadRequest,
    DownloadResponse,
    ProgressResponse,
    download_response,
)
from atlas_service.domain.downloads import DownloadPriority
from atlas_service.logging_setup import get_logger

if TYPE_CHECKING:
    from atlas_service.application.download_service import DownloadService

logger = get_logger("downloads.routes")

SSE_INTERVAL_SECONDS = 0.5


def _open_folder_windows(file_path: Path) -> None:
    """Open Explorer with the given path selected (Windows only)."""
    # /select, makes Explorer highlight the file rather than just opening the folder.
    subprocess.Popen(["explorer", f"/select,{file_path}"])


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

    # NOTE: /stream must be registered before /{download_id} so the
    # literal path wins over the parametric capture.
    @router.get("/stream")
    async def stream_progress() -> StreamingResponse:
        """SSE endpoint streaming progress for all active downloads every 500ms.

        Each event carries a JSON object:
        {"download_id": ..., "percent": ..., "speed_bps": ...,
         "eta_seconds": ..., "status": ...}

        Connect with:  new EventSource('/api/v1/downloads/stream')
        """
        active_statuses = {"downloading", "pending", "analyzing"}

        async def event_generator() -> AsyncGenerator[str, None]:
            while True:
                # Yield control to the event loop before doing any work so
                # other coroutines (request handlers, download tasks) are not
                # starved by this long-running generator.
                await asyncio.sleep(0)
                items = downloads.list_downloads()
                active = [d for d in items if d.status.value in active_statuses]
                for dl in active:
                    pct = 0.0
                    if dl.total_bytes and dl.total_bytes > 0:
                        pct = min(100.0, dl.received_bytes / dl.total_bytes * 100.0)
                    payload = {
                        "download_id": dl.download_id,
                        "percent": round(pct, 1),
                        "speed_bps": dl.speed_bytes_per_second,
                        "eta_seconds": dl.eta_seconds,
                        "status": dl.status.value,
                        "filename": dl.filename,
                    }
                    yield f"data: {json.dumps(payload)}\n\n"
                yield ": keep-alive\n\n"
                await asyncio.sleep(SSE_INTERVAL_SECONDS)

        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
                "Connection": "keep-alive",
            },
        )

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

    @router.delete("/{download_id}", status_code=status.HTTP_204_NO_CONTENT)
    async def delete_download(download_id: str) -> None:
        downloads.remove(download_id)

    @router.get("/{download_id}/open-folder")
    async def open_folder(download_id: str) -> JSONResponse:
        if platform.system() != "Windows":
            msg = "open-folder is only supported on Windows"
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={"error": {"code": "unsupported_platform", "message": msg}},
            )
        download = downloads.get(download_id)
        file_path = Path(str(download.destination))
        try:
            _open_folder_windows(file_path)
        except Exception as exc:
            logger.warning("open-folder failed for %s: %s", download_id, exc)
            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content={"error": {"code": "open_folder_failed", "message": str(exc)}},
            )
        return JSONResponse(status_code=status.HTTP_200_OK, content={"status": "ok"})

    return router
