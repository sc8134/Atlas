"""Composition root for the download engines used by the service."""

from __future__ import annotations

from typing import TYPE_CHECKING

from my_dl.cli_engine import MyDlCliEngine
from my_engine.engine import DownloadEngine
from my_engine.http_engine import HttpEngine
from my_engine.registry import EngineRegistry

from atlas_service.domain.settings import AppSettings

if TYPE_CHECKING:
    from atlas_service.application.settings_service import SettingsService

ENGINE_NAMES = ("my-dl", "http")


class SettingsDrivenEngines:
    """Engine gateway that rebuilds routing from the settings in force.

    MY-DL wiring depends on a user editable executable path, so selection reads
    the current settings instead of a snapshot taken at process start.
    """

    def __init__(self, settings_service: SettingsService) -> None:
        self._settings_service = settings_service

    def select(self, preference: str) -> DownloadEngine:
        return _registry_from(self._settings_service.current()).select(preference)

    def names(self) -> list[str]:
        return list(ENGINE_NAMES)

    def describe(self) -> list[tuple[str, bool]]:
        return _registry_from(self._settings_service.current()).describe()


def _registry_from(settings: AppSettings) -> EngineRegistry:
    registry = EngineRegistry()
    registry.register(MyDlCliEngine(settings.my_dl_executable))
    registry.register(HttpEngine())
    return registry
