"""Ports the application layer depends on, implemented by infrastructure."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Protocol

from my_engine.engine import DownloadEngine

from atlas_service.domain.downloads import Download


class DownloadRepository(Protocol):
    """Persistence contract for download records."""

    def add(self, download: Download) -> None: ...

    def get(self, download_id: str) -> Download: ...

    def list_all(self) -> Sequence[Download]: ...

    def save(self, download: Download) -> None: ...

    def delete(self, download_id: str) -> None: ...


class SettingsRepository(Protocol):
    """Persistence contract for the settings document."""

    def load(self) -> Mapping[str, object]: ...

    def save(self, values: Mapping[str, object]) -> None: ...


class EngineGateway(Protocol):
    """Selection contract the queue uses to route a transfer."""

    def select(self, preference: str, url: str = "") -> DownloadEngine: ...

    def names(self) -> list[str]: ...

    def describe(self) -> Sequence[tuple[str, bool]]: ...
