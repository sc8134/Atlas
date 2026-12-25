"""Download lifecycle endpoints of the service API."""

from __future__ import annotations

import asyncio
import json
import platform
import subprocess
from collections.abc import AsyncGenerator
from pathlib import Path
from typing import TYPE_CHECKING

from fastapi import APIRouter, HTTPException, Query, Request, status
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel

from atlas_service.api.schemas import (
    CreateDownloadRequest,
    DownloadResponse,
    ProgressResponse,
    download_response,
)
from atlas_service.domain.downloads import DownloadPriority
from atlas_service.logging_setup import get_logger

if TYPE_CHECKING:
    from sqlalchemy.orm import Session, sessionmaker

    from atlas_service.application.download_service import DownloadService

logger = get_logger("downloads.routes")

SSE_INTERVAL_SECONDS = 0.5
ACTIVE_STATUSES = {"downloading", "pending", "analyzing"}
TERMINAL_STATUSES = {"completed", "failed", "paused", "archived"}


class VerificationResponse(BaseModel):
    """Latest integrity record for one download."""

    download_id: str
    passed: bool
    sha256: str
    md5: str
    file_size: int
    format_detected: str | None
    error: str | None
    checked_at: str


def _open_folder_windows(file_path: Path) -> None:
    """Open Explorer with the given path selected (Windows only)."""
    # /select, makes Explorer highlight the file rather than just opening the folder.
    subprocess.Popen(
        ["explorer", f"/select,{file_path}"],
        creationflags=0x08000000,  # CREATE_NO_WINDOW – suppress console flash
    )


def downloads_router(
    downloads: DownloadService,
    session_factory: sessionmaker[Session] | None = None,
) -> APIRouter:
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
    async def stream_progress(request: Request) -> StreamingResponse:
        """SSE endpoint streaming download progress every 500ms.

        Active downloads are reported every tick. Whenever a tracked download
        moves to a different status (including the terminal transition to
        completed/failed/paused), one event with the new status is emitted so
        connected clients refresh immediately instead of going stale.

        The generator exits as soon as the client disconnects so no orphaned
        infinite task is left running per closed connection.

        Each event carries a JSON object:
        {"download_id": ..., "percent": ..., "speed_bps": ...,
         "eta_seconds": ..., "status": ..., "filename": ...}
        """
        last_status: dict[str, str] = {}

        def build_event(dl: object) -> dict[str, object]:
            received = int(getattr(dl, "received_bytes", 0) or 0)
            total = getattr(dl, "total_bytes", None)
            pct = 0.0
            if total:
                pct = min(100.0, received / int(total) * 100.0)
            return {
                "download_id": str(getattr(dl, "download_id", "")),
                "percent": round(pct, 1),
                "speed_bps": float(getattr(dl, "speed_bytes_per_second", 0.0) or 0.0),
                "eta_seconds": getattr(dl, "eta_seconds", None),
                "status": str(getattr(getattr(dl, "status", ""), "value", "")),
                "filename": str(getattr(dl, "filename", "")),
            }

        async def event_generator() -> AsyncGenerator[str, None]:
            while True:
                # Stop as soon as the client goes away so the response task
                # terminates instead of spinning forever after disconnect.
                if await request.is_disconnected():
                    break
                # Yield control to the event loop before doing any work so
                # other coroutines (request handlers, download tasks) are not
                # starved by this long-running generator.
                await asyncio.sleep(0)
                items = list(downloads.list_downloads())
                emit: list[dict[str, object]] = []
                seen: set[str] = set()
                for dl in items:
                    event = build_event(dl)
                    download_id = str(event["download_id"])
                    current = str(event["status"])
                    seen.add(download_id)
                    previous = last_status.get(download_id)
                    if current in ACTIVE_STATUSES:
                        emit.append(event)
                    elif previous is not None and previous != current:
                        # Status transition (including the terminal one).
                        emit.append(event)
                    last_status[download_id] = current
                for download_id in list(last_status):
                    if download_id not in seen:
                        last_status.pop(download_id, None)
                for payload in emit:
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

    @router.get("/{download_id}/verification", response_model=VerificationResponse)
    async def get_verification(download_id: str) -> VerificationResponse:
        """Return the newest verification record for a download."""
        if session_factory is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="verification history is not configured",
            )
        from atlas_service.infrastructure.models import VerificationResultRow

        downloads.get(download_id)  # 404 when the download itself is unknown.
        with session_factory() as session:
            from sqlalchemy import select

            row = session.scalars(
                select(VerificationResultRow)
                .where(VerificationResultRow.download_id == download_id)
                .order_by(VerificationResultRow.checked_at.desc())
                .limit(1)
            ).first()
            if row is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"No verification recorded for '{download_id}'",
                )
            return VerificationResponse(
                download_id=download_id,
                passed=bool(row.passed),
                sha256=row.sha256,
                md5=row.md5,
                file_size=row.file_size,
                format_detected=row.format_detected,
                error=row.error,
                checked_at=row.checked_at.isoformat(),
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

    @router.delete(
        "/{download_id}",
        status_code=status.HTTP_204_NO_CONTENT,
        response_model=None,
    )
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
