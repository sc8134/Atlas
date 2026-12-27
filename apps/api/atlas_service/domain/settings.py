"""Application settings model owned by the domain layer."""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


class EnginePreference(StrEnum):
    """Engine routing choices exposed to the user."""

    AUTO = "auto"
    HTTP = "http"
    YTDLP = "yt-dlp"
    ARIA2 = "aria2"
    MY_DL = "my-dl"


def default_download_directory() -> Path:
    """Platform downloads folder used until the user picks another one."""
    return Path.home() / "Downloads"


class AppSettings(BaseModel):
    """User preferences persisted in the settings store."""

    model_config = ConfigDict(frozen=True)

    download_directory: Path = Field(default_factory=default_download_directory)
    max_concurrent_downloads: int = Field(default=3, ge=1, le=16)
    preferred_engine: EnginePreference = EnginePreference.AUTO
    my_dl_executable: str | None = None
    global_speed_limit_bytes: int = Field(default=0, ge=0, description="0 means unlimited")
    per_download_speed_limit_bytes: int = Field(default=0, ge=0, description="0 means unlimited")
    max_retries: int = Field(default=3, ge=0, le=10)
    chunk_count: int = Field(default=4, ge=1, le=16)
    organize_by_category: bool = True
    verify_checksums: bool = False
    # Opt-in gate for Tier 3 Groq cloud escalation; persisted so the Settings
    # toggle survives a service restart without an env var.
    enable_cloud_ai: bool = False
    # Opt-in BitTorrent seeding of downloaded AI models. Seeding starts in a
    # background aria2c process after a model download completes (or at service
    # start when the file is already on disk), so it never blocks the app.
    enable_bt_seeding: bool = False


class SettingsUpdate(BaseModel):
    """Partial update payload accepted by the settings API."""

    download_directory: Path | None = None
    max_concurrent_downloads: int | None = Field(default=None, ge=1, le=16)
    preferred_engine: EnginePreference | None = None
    my_dl_executable: str | None = None
    global_speed_limit_bytes: int | None = Field(default=None, ge=0)
    per_download_speed_limit_bytes: int | None = Field(default=None, ge=0)
    max_retries: int | None = Field(default=None, ge=0, le=10)
    chunk_count: int | None = Field(default=None, ge=1, le=16)
    organize_by_category: bool | None = None
    verify_checksums: bool | None = None
    enable_cloud_ai: bool | None = None
    enable_bt_seeding: bool | None = None
