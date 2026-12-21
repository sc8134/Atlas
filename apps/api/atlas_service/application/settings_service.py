"""Use cases around reading and updating application settings."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from pydantic import ValidationError

from atlas_service.domain.errors import SettingsError
from atlas_service.domain.ports import SettingsRepository
from atlas_service.domain.settings import AppSettings, SettingsUpdate

if TYPE_CHECKING:
    pass


class SettingsService:
    """Owns settings validation, defaults, persistence, and change notification."""

    def __init__(
        self,
        repository: SettingsRepository,
        listeners: list[Callable[[AppSettings], None]] | None = None,
    ) -> None:
        self._repository = repository
        self._listeners = listeners if listeners is not None else []

    def add_listener(self, listener: Callable[[AppSettings], None]) -> None:
        """Register a callback invoked with the merged settings after each update."""
        self._listeners.append(listener)

    def current(self) -> AppSettings:
        """Merge stored values over the model defaults."""
        stored = dict(self._repository.load())
        try:
            return AppSettings.model_validate(stored)
        except ValidationError as error:
            raise SettingsError(f"stored settings are invalid: {error}") from error

    def update(self, changes: SettingsUpdate) -> AppSettings:
        """Apply a partial update and persist the merged document."""
        current = self.current()
        merged = current.model_copy(update=changes.model_dump(exclude_unset=True))
        merged = AppSettings.model_validate(merged.model_dump())
        merged.download_directory.expanduser().mkdir(parents=True, exist_ok=True)
        self._repository.save(merged.model_dump(mode="json"))
        for listener in list(self._listeners):
            try:
                listener(merged)
            except Exception:  # pragma: no cover - defensive
                continue
        return merged
