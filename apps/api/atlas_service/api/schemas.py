"""Request and response payloads for the service HTTP surface."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from atlas_service.domain.downloads import Download
from atlas_service.domain.settings import AppSettings, EnginePreference, SettingsUpdate

EngineName = Literal["auto", "http", "my-dl", "yt-dlp", "aria2"]
PriorityName = Literal["low", "normal", "high", "critical"]


class CreateDownloadRequest(BaseModel):
    """Body accepted when enqueueing a new download."""

    url: str
    priority: PriorityName = "normal"
    format_option: str | None = None

    @field_validator("url")
    @classmethod
    def url_must_have_scheme(cls, v: str) -> str:
        from urllib.parse import urlparse  # noqa: PLC0415
        parsed = urlparse(v)
        if parsed.scheme not in ("http", "https", "ftp", "magnet"):
            raise ValueError(
                f"URL must start with http://, https://, ftp://, or magnet:. Got: {v!r}"
            )
        return v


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
    speed_bytes_per_second: float
    eta_seconds: float | None
    format_option: str | None


class ProgressResponse(BaseModel):
    """Live progress snapshot for a download."""

    download_id: str
    status: str
    received_bytes: int
    total_bytes: int | None
    speed_bytes_per_second: float
    eta_seconds: float | None


class SettingsResponse(BaseModel):
    """Current application settings plus the engine routing vocabulary."""

    download_directory: str
    max_concurrent_downloads: int
    preferred_engine: EngineName
    my_dl_executable: str | None
    engine_choices: list[str]
    global_speed_limit_bytes: int
    per_download_speed_limit_bytes: int
    max_retries: int
    chunk_count: int
    organize_by_category: bool
    verify_checksums: bool
    enable_cloud_ai: bool
    enable_bt_seeding: bool


class SettingsUpdateRequest(BaseModel):
    """Partial settings update accepted from local API clients."""

    download_directory: str | None = None
    max_concurrent_downloads: int | None = Field(default=None, ge=1, le=16)
    preferred_engine: EngineName | None = None
    my_dl_executable: str | None = None
    global_speed_limit_bytes: int | None = Field(default=None, ge=0)
    per_download_speed_limit_bytes: int | None = Field(default=None, ge=0)
    max_retries: int | None = Field(default=None, ge=0, le=10)
    chunk_count: int | None = Field(default=None, ge=1, le=16)
    organize_by_category: bool | None = None
    verify_checksums: bool | None = None
    enable_cloud_ai: bool | None = None
    enable_bt_seeding: bool | None = None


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
        speed_bytes_per_second=download.speed_bytes_per_second,
        eta_seconds=download.eta_seconds,
        format_option=download.format_option,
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
        global_speed_limit_bytes=settings.global_speed_limit_bytes,
        per_download_speed_limit_bytes=settings.per_download_speed_limit_bytes,
        max_retries=settings.max_retries,
        chunk_count=settings.chunk_count,
        organize_by_category=settings.organize_by_category,
        verify_checksums=settings.verify_checksums,
        enable_cloud_ai=settings.enable_cloud_ai,
        enable_bt_seeding=settings.enable_bt_seeding,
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
    if payload.global_speed_limit_bytes is not None:
        changes["global_speed_limit_bytes"] = payload.global_speed_limit_bytes
    if payload.per_download_speed_limit_bytes is not None:
        changes["per_download_speed_limit_bytes"] = payload.per_download_speed_limit_bytes
    if payload.max_retries is not None:
        changes["max_retries"] = payload.max_retries
    if payload.chunk_count is not None:
        changes["chunk_count"] = payload.chunk_count
    if payload.organize_by_category is not None:
        changes["organize_by_category"] = payload.organize_by_category
    if payload.verify_checksums is not None:
        changes["verify_checksums"] = payload.verify_checksums
    if payload.enable_cloud_ai is not None:
        changes["enable_cloud_ai"] = payload.enable_cloud_ai
    if payload.enable_bt_seeding is not None:
        changes["enable_bt_seeding"] = payload.enable_bt_seeding
    return SettingsUpdate.model_validate(changes)
