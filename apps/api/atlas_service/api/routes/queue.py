"""Queue metrics and control endpoints of the service API."""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import APIRouter
from pydantic import BaseModel

if TYPE_CHECKING:
    from atlas_service.application.download_service import DownloadService


class QueueMetricsResponse(BaseModel):
    """Live queue health statistics."""

    active_workers: int
    queued_items: int
    average_wait_seconds: float


class QueueControlResponse(BaseModel):
    """Result of a bulk queue control operation."""

    affected: int
    message: str


def queue_router(downloads: DownloadService) -> APIRouter:
    """Build the queue metrics and control router."""

    router = APIRouter(prefix="/queue", tags=["queue"])

    @router.get("/metrics", response_model=QueueMetricsResponse)
    async def get_metrics() -> QueueMetricsResponse:
        """Return a live snapshot of queue health statistics."""
        m = downloads.get_metrics()
        return QueueMetricsResponse(
            active_workers=m.active_workers,
            queued_items=m.queued_items,
            average_wait_seconds=m.average_wait_seconds,
        )

    @router.post("/pause-all", response_model=QueueControlResponse)
    async def pause_all() -> QueueControlResponse:
        """Pause all active and pending downloads."""
        count = downloads.pause_all()
        return QueueControlResponse(
            affected=count,
            message=f"Paused {count} download(s).",
        )

    @router.post("/resume-all", response_model=QueueControlResponse)
    async def resume_all() -> QueueControlResponse:
        """Resume all paused downloads."""
        count = downloads.resume_all()
        return QueueControlResponse(
            affected=count,
            message=f"Resumed {count} download(s).",
        )

    @router.post("/clear", response_model=QueueControlResponse)
    async def clear_queue() -> QueueControlResponse:
        """Cancel all pending (not yet downloading) items in the queue."""
        count = downloads.clear_queue()
        return QueueControlResponse(
            affected=count,
            message=f"Cleared {count} pending download(s) from the queue.",
        )

    return router
