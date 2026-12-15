"""Composition root that wires the service object graph."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import TYPE_CHECKING

from atlas_service.api.auth import ServiceTokenGuard
from atlas_service.application.download_service import DownloadService
from atlas_service.application.settings_service import SettingsService
from atlas_service.application.shutdown import ShutdownSignal
from atlas_service.application.ui_access import UiAccess
from atlas_service.config import ServiceSettings
from atlas_service.infrastructure.database import create_session_factory
from atlas_service.infrastructure.engines import SettingsDrivenEngines
from atlas_service.infrastructure.repositories import (
    SqlDownloadRepository,
    SqlSettingsRepository,
)

if TYPE_CHECKING:
    from sqlalchemy.orm import Session, sessionmaker


@dataclass(slots=True)
class ServiceContainer:
    """The complete set of collaborators the API layer is served from."""

    settings: ServiceSettings
    settings_service: SettingsService
    downloads: DownloadService
    engines: SettingsDrivenEngines
    guard: ServiceTokenGuard
    shutdown: ShutdownSignal
    ui_access: UiAccess
    uptime_origin: float


def build_container(
    settings: ServiceSettings,
    token: str,
    shutdown: ShutdownSignal,
) -> ServiceContainer:
    """Build the container from settings, repositories, and use cases."""
    session_factory: sessionmaker[Session] = create_session_factory(settings.database_url)
    settings_service = SettingsService(SqlSettingsRepository(session_factory))
    engines = SettingsDrivenEngines(settings_service)
    downloads = DownloadService(
        SqlDownloadRepository(session_factory),
        engines,
        settings_service,
    )
    ui_access = UiAccess()
    return ServiceContainer(
        settings=settings,
        settings_service=settings_service,
        downloads=downloads,
        engines=engines,
        guard=ServiceTokenGuard(token, ui_access),
        shutdown=shutdown,
        ui_access=ui_access,
        uptime_origin=time.monotonic(),
    )
