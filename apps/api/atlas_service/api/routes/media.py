"""Media library API endpoints.

GET    /api/v1/media                        list items (type filter, search)
GET    /api/v1/media/{id}                   single item details
GET    /api/v1/media/{id}/stream            stream file (Range header support)
GET    /api/v1/media/{id}/thumbnail         serve thumbnail image
POST   /api/v1/media/{id}/convert           request conversion, returns job_id
GET    /api/v1/media/convert/{job_id}       poll conversion progress
DELETE /api/v1/media/{id}                   remove from library (file kept)
POST   /api/v1/media/scan                   trigger scan of download directory
GET    /api/v1/analytics/media              media analytics stats
GET    /api/v1/analytics/storage             download disk usage stats
"""

from __future__ import annotations

import mimetypes
import shutil
from pathlib import Path
from typing import TYPE_CHECKING, Any

from atlas_media.domain.entities import ConversionJob, MediaItem, MediaType
from atlas_media.domain.errors import (
    ConversionJobNotFoundError,
    MediaItemNotFoundError,
)
from fastapi import APIRouter, HTTPException, Query, Request, status
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

if TYPE_CHECKING:
    from atlas_media.application.library_service import MediaLibraryService
    from atlas_media.conversion.queue import ConversionQueue


# ------------------------------------------------------------------
# Response models
# ------------------------------------------------------------------


class MediaItemResponse(BaseModel):
    """Public representation of one media library item."""

    id: str
    file_path: str
    filename: str
    media_type: str
    file_size_bytes: int
    created_at: str
    download_id: str | None
    duration_seconds: float | None
    codec: str | None
    resolution: str | None
    bitrate_kbps: int | None
    thumbnail_path: str | None


class ConversionJobResponse(BaseModel):
    """Public representation of one conversion job."""

    id: str
    media_item_id: str
    target_format: str
    target_resolution: str | None
    target_bitrate: int | None
    status: str
    progress_percent: float
    output_path: str | None
    error: str | None
    created_at: str


class ConversionRequest(BaseModel):
    """Body for POST /api/v1/media/{id}/convert."""

    target_format: str
    target_resolution: str | None = None
    target_bitrate_kbps: int | None = None


class ScanRequest(BaseModel):
    """Body for POST /api/v1/media/scan."""

    directory: str | None = None


class MediaAnalyticsResponse(BaseModel):
    """Media statistics for the analytics endpoint."""

    total_media_items: int
    media_by_type: dict[str, int]
    total_media_size_bytes: int
    conversion_count: int


class StorageAnalyticsResponse(BaseModel):
    """Disk usage snapshot for the download directory."""

    download_directory: str
    total_bytes: int
    free_bytes: int
    used_bytes: int
    media_library_bytes: int


# ------------------------------------------------------------------
# Mapping helpers
# ------------------------------------------------------------------


def _item_response(item: MediaItem) -> MediaItemResponse:
    return MediaItemResponse(
        id=item.id,
        file_path=item.file_path,
        filename=item.filename,
        media_type=item.media_type.value,
        file_size_bytes=item.file_size_bytes,
        created_at=item.created_at.isoformat(),
        download_id=item.download_id,
        duration_seconds=item.duration_seconds,
        codec=item.codec,
        resolution=item.resolution,
        bitrate_kbps=item.bitrate_kbps,
        thumbnail_path=item.thumbnail_path,
    )


def _job_response(job: ConversionJob) -> ConversionJobResponse:
    return ConversionJobResponse(
        id=job.id,
        media_item_id=job.media_item_id,
        target_format=job.target_format,
        target_resolution=job.target_resolution,
        target_bitrate=job.target_bitrate,
        status=job.status.value,
        progress_percent=job.progress_percent,
        output_path=job.output_path,
        error=job.error,
        created_at=job.created_at.isoformat(),
    )


# ------------------------------------------------------------------
# Router factory
# ------------------------------------------------------------------


def media_router(
    library: MediaLibraryService,
    queue: ConversionQueue,
    download_directory: str,
) -> APIRouter:
    """Build the media router."""

    router = APIRouter(tags=["media"])

    # NOTE: /media/scan and /media/convert/{job_id} use literal path
    # segments; they must be registered before /{id} to avoid being
    # captured by the parametric route.

    @router.get("/media/convert/{job_id}", response_model=ConversionJobResponse)
    async def get_conversion_job(job_id: str) -> ConversionJobResponse:
        """Poll the status of a conversion job."""
        try:
            job = queue.get_job(job_id)
        except ConversionJobNotFoundError:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Conversion job '{job_id}' not found",
            ) from None
        return _job_response(job)

    @router.post("/media/scan", status_code=status.HTTP_202_ACCEPTED)
    async def scan_media(payload: ScanRequest) -> dict[str, Any]:
        """Trigger an async scan of the download directory (or a given path)."""
        directory = payload.directory or download_directory
        try:
            items = await library.scan_directory(directory)
        except NotADirectoryError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from None
        return {"scanned": len(items), "directory": directory}

    @router.get("/analytics/media", response_model=MediaAnalyticsResponse)
    async def media_analytics() -> MediaAnalyticsResponse:
        """Return aggregate media library statistics."""
        stats = library.stats()
        by_type = stats["by_type"]
        assert isinstance(by_type, dict)
        total = stats["total_items"]
        assert isinstance(total, int)
        total_size = stats["total_size_bytes"]
        assert isinstance(total_size, int)
        return MediaAnalyticsResponse(
            total_media_items=total,
            media_by_type={str(k): int(str(v)) for k, v in by_type.items()},
            total_media_size_bytes=total_size,
            conversion_count=queue.count_jobs(),
        )

    @router.get("/analytics/storage", response_model=StorageAnalyticsResponse)
    async def storage_analytics() -> StorageAnalyticsResponse:
        """Return disk usage for the download directory plus library size."""
        directory = Path(download_directory)
        total_bytes = 0
        free_bytes = 0
        try:
            usage = shutil.disk_usage(directory if directory.exists() else directory.anchor)
            total_bytes = int(usage.total)
            free_bytes = int(usage.free)
        except OSError:
            pass
        stats = library.stats()
        media_size = stats["total_size_bytes"]
        assert isinstance(media_size, int)
        return StorageAnalyticsResponse(
            download_directory=str(directory),
            total_bytes=total_bytes,
            free_bytes=free_bytes,
            used_bytes=max(0, total_bytes - free_bytes),
            media_library_bytes=media_size,
        )

    @router.get("/media", response_model=list[MediaItemResponse])
    async def list_media(
        type: str | None = Query(default=None, description="Filter by media type"),
        search: str | None = Query(default=None, description="Search filename"),
        limit: int = Query(default=100, ge=1, le=1000),
        offset: int = Query(default=0, ge=0),
    ) -> list[MediaItemResponse]:
        """List media library items with optional type filter and filename search."""
        media_type: MediaType | None = None
        if type:
            try:
                media_type = MediaType(type)
            except ValueError:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Unknown media type '{type}'. "
                    f"Valid values: {[t.value for t in MediaType]}",
                ) from None
        items = library.list_items(
            media_type=media_type,
            search=search,
            limit=limit,
            offset=offset,
        )
        return [_item_response(item) for item in items]

    @router.get("/media/{item_id}", response_model=MediaItemResponse)
    async def get_media_item(item_id: str) -> MediaItemResponse:
        """Return details for a single media item."""
        try:
            item = library.get_item(item_id)
        except MediaItemNotFoundError:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Media item '{item_id}' not found",
            ) from None
        return _item_response(item)

    @router.get("/media/{item_id}/stream")
    async def stream_media(
        item_id: str,
        request: Request,
    ) -> Response:
        """Stream a media file with Range header support for seeking."""
        try:
            item = library.get_item(item_id)
        except MediaItemNotFoundError:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND) from None

        file_path = Path(item.file_path)
        if not file_path.is_file():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="File not found on disk",
            )

        content_type, _ = mimetypes.guess_type(str(file_path))
        if content_type is None:
            content_type = "application/octet-stream"

        file_size = file_path.stat().st_size
        range_header = request.headers.get("range")

        if range_header:
            # Parse "bytes=start-end"
            try:
                range_spec = range_header.replace("bytes=", "").strip()
                parts = range_spec.split("-")
                if len(parts) != 2:
                    raise ValueError("malformed range")
                if parts[0]:
                    start = int(parts[0])
                    end = int(parts[1]) if parts[1] else file_size - 1
                elif parts[1]:
                    # Suffix range: the final N bytes of the file.
                    length = int(parts[1])
                    start = max(0, file_size - length)
                    end = file_size - 1
                else:
                    raise ValueError("empty range")
            except (ValueError, IndexError):
                raise HTTPException(
                    status_code=status.HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE,
                ) from None

            end = min(end, file_size - 1)
            if start > end or start >= file_size:
                raise HTTPException(
                    status_code=status.HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE,
                )

            chunk_size = end - start + 1
            with file_path.open("rb") as fh:
                fh.seek(start)
                data = fh.read(chunk_size)

            return Response(
                content=data,
                status_code=206,
                headers={
                    "Content-Range": f"bytes {start}-{end}/{file_size}",
                    "Accept-Ranges": "bytes",
                    "Content-Length": str(chunk_size),
                    "Content-Type": content_type,
                },
            )

        return FileResponse(
            path=str(file_path),
            media_type=content_type,
            headers={"Accept-Ranges": "bytes"},
        )

    @router.get("/media/{item_id}/thumbnail")
    async def get_thumbnail(item_id: str) -> Response:
        """Serve the thumbnail image for a media item."""
        try:
            item = library.get_item(item_id)
        except MediaItemNotFoundError:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND) from None

        if not item.thumbnail_path:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No thumbnail available for this item",
            )

        thumb = Path(item.thumbnail_path)
        if not thumb.is_file():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)

        content_type = "image/jpeg" if thumb.suffix.lower() == ".jpg" else "image/svg+xml"
        return FileResponse(path=str(thumb), media_type=content_type)

    @router.post("/media/{item_id}/convert", status_code=status.HTTP_202_ACCEPTED)
    async def request_conversion(
        item_id: str,
        payload: ConversionRequest,
    ) -> dict[str, str]:
        """Submit a conversion job for an existing media item."""
        if not queue.is_available():
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail={
                    "error": "FFmpeg is not installed",
                    "install_url": "https://ffmpeg.org/download.html",
                },
            )
        try:
            library.get_item(item_id)
        except MediaItemNotFoundError:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Media item '{item_id}' not found",
            ) from None
        job = await queue.enqueue(
            media_item_id=item_id,
            target_format=payload.target_format,
            target_resolution=payload.target_resolution,
            target_bitrate=payload.target_bitrate_kbps,
        )
        return {"job_id": job.id, "status": job.status.value}

    @router.delete(
        "/media/{item_id}",
        status_code=status.HTTP_204_NO_CONTENT,
        response_model=None,
    )
    async def delete_media_item(item_id: str) -> None:
        """Remove a media item from the library. The file on disk is kept."""
        try:
            library.delete_item(item_id)
        except MediaItemNotFoundError:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Media item '{item_id}' not found",
            ) from None

    return router
