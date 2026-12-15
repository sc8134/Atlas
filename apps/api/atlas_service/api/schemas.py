"""Request and response payloads for the service HTTP surface."""

from __future__ import annotations

from typing import Literal

from pydantic import AnyHttpUrl, BaseModel, Field

from atlas_service.domain.downloads import Download
from atlas_service.domain.settings import AppSettings, EnginePreference, SettingsUpdate

EngineName = Literal["auto", "http", "my-dl"]


class CreateDownloadRequest(BaseModel):
    """Body accepted when enqueueing a new download."""

    url: AnyHttpUrl


class DownloadResponse(BaseModel):
    """Download representation returned to local API clients."""

    download_id: str
    url: str
    filename: str
    status: str
    priority: str
    engine_name: str | None
    received_bytes: int
    total_bytes: int | None
    error: str | None
    created_at: str
    updated_at: str


class SettingsResponse(BaseModel):
    """Current application settings plus the engine routing vocabulary."""

    download_directory: str
    max_concurrent_downloads: int
    preferred_engine: EngineName
    my_dl_executable: str | None
    engine_choices: list[str]


class SettingsUpdateRequest(BaseModel):
    """Partial settings update accepted from local API clients."""

    download_directory: str | None = None
    max_concurrent_downloads: int | None = Field(default=None, ge=1, le=8)
    preferred_engine: EngineName | None = None
    my_dl_executable: str | None = None


class EngineStatusResponse(BaseModel):
    """Availability report for one engine."""

    name: str
    available: bool


class ServiceHealthResponse(BaseModel):
    """Health payload used to detect a live service."""

    status: str
    service: str
    version: str
    uptime_seconds: float


class ServiceShutdownResponse(BaseModel):
    """Reply sent after a shutdown request has been accepted."""

    status: str


class UiHandoffRequest(BaseModel):
    """One time handoff code carried by the window URL."""

    handoff: str


class UiSessionResponse(BaseModel):
    """Reply sent once the page holds its session cookie."""

    status: str


class ErrorBody(BaseModel):
    """Error envelope shared by every failure response."""

    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorBody


def download_response(download: Download) -> DownloadResponse:
    return DownloadResponse(
        download_id=download.download_id,
        url=download.url,
        filename=download.filename,
        status=download.status.value,
        priority=download.priority.value,
        engine_name=download.engine_name,
        received_bytes=download.received_bytes,
        total_bytes=download.total_bytes,
        error=download.error,
        created_at=download.created_at.isoformat(),
        updated_at=download.updated_at.isoformat(),
    )


def settings_response(
    settings: AppSettings,
    engine_choices: list[str],
) -> SettingsResponse:
    return SettingsResponse(
        download_directory=str(settings.download_directory),
        max_concurrent_downloads=settings.max_concurrent_downloads,
        preferred_engine=settings.preferred_engine.value,  # type: ignore[arg-type]
        my_dl_executable=settings.my_dl_executable,
        engine_choices=engine_choices,
    )


def settings_update_from_request(payload: SettingsUpdateRequest) -> SettingsUpdate:
    changes: dict[str, object] = {}
    if payload.download_directory is not None:
        changes["download_directory"] = payload.download_directory
    if payload.max_concurrent_downloads is not None:
        changes["max_concurrent_downloads"] = payload.max_concurrent_downloads
    if payload.preferred_engine is not None:
        changes["preferred_engine"] = EnginePreference(payload.preferred_engine)
    if payload.my_dl_executable is not None:
        changes["my_dl_executable"] = payload.my_dl_executable or None
    return SettingsUpdate.model_validate(changes)
