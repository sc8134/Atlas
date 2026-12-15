"""Application settings model owned by the domain layer."""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


class EnginePreference(StrEnum):
    """Engine routing choices exposed to the user."""

    AUTO = "auto"
    HTTP = "http"
    MY_DL = "my-dl"


def default_download_directory() -> Path:
    """Platform downloads folder used until the user picks another one."""
    return Path.home() / "Downloads"


class AppSettings(BaseModel):
    """User preferences persisted in the settings store."""

    model_config = ConfigDict(frozen=True)

    download_directory: Path = Field(default_factory=default_download_directory)
    max_concurrent_downloads: int = Field(default=2, ge=1, le=8)
    preferred_engine: EnginePreference = EnginePreference.AUTO
    my_dl_executable: str | None = None


class SettingsUpdate(BaseModel):
    """Partial update payload accepted by the settings API."""

    download_directory: Path | None = None
    max_concurrent_downloads: int | None = Field(default=None, ge=1, le=8)
    preferred_engine: EnginePreference | None = None
    my_dl_executable: str | None = None
