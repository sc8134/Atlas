"""Composition root for the download engines used by the service."""

from __future__ import annotations

import logging
import shutil
from typing import TYPE_CHECKING

from my_dl.cli_engine import MyDlCliEngine
from my_engine.aria2_engine import Aria2Engine
from my_engine.engine import DownloadEngine
from my_engine.http_engine import HttpEngine
from my_engine.registry import EngineRegistry
from my_engine.ytdlp_engine import YtDlpEngine

from atlas_service.domain.settings import AppSettings

if TYPE_CHECKING:
    from atlas_service.application.settings_service import SettingsService
    from atlas_service.infrastructure.dependency_bootstrap import DependencyPaths

logger = logging.getLogger(__name__)

ENGINE_NAMES = ("yt-dlp", "aria2", "my-dl", "http")


class SettingsDrivenEngines:
    """Engine gateway that rebuilds routing from the settings in force.

    MY-DL wiring depends on a user editable executable path, so selection reads
    the current settings instead of a snapshot taken at process start.
    """

    def __init__(
        self,
        settings_service: SettingsService,
        dep_paths: DependencyPaths | None = None,
    ) -> None:
        self._settings_service = settings_service
        self._dep_paths = dep_paths

    def select(self, preference: str, url: str = "") -> DownloadEngine:
        return _registry_from(
            self._settings_service.current(), self._dep_paths
        ).select(preference, url)

    def names(self) -> list[str]:
        return list(ENGINE_NAMES)

    def describe(self) -> list[tuple[str, bool]]:
        return _registry_from(
            self._settings_service.current(), self._dep_paths
        ).describe()


def _registry_from(
    settings: AppSettings,
    dep_paths: DependencyPaths | None = None,
) -> EngineRegistry:
    registry = EngineRegistry(selection_order=("my-dl", "http"))
    rate_limit = (
        settings.per_download_speed_limit_bytes
        or settings.global_speed_limit_bytes
    )
    registry.register(YtDlpEngine(rate_limit_bytes=rate_limit))
    # Use bootstrapped aria2c path when available, otherwise fall back to PATH.
    # If aria2c is not on PATH either, log a warning and fall back to HTTP engine.
    aria2c_exe = dep_paths.aria2c if dep_paths else None
    if aria2c_exe is None and shutil.which("aria2c") is None:
        logger.warning(
            "aria2 not found, falling back to HTTP engine for aria2-routed downloads"
        )
    registry.register(
        Aria2Engine(executable=aria2c_exe, overall_limit_bytes=rate_limit)
    )
    registry.register(MyDlCliEngine(settings.my_dl_executable))
    registry.register(HttpEngine())
    return registry
