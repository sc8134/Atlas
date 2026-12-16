"""Coverage for the settings driven engine composition used by the service."""

from __future__ import annotations

from pathlib import Path

import pytest
from atlas_service.application.settings_service import SettingsService
from atlas_service.domain.settings import SettingsUpdate
from atlas_service.infrastructure.engines import ENGINE_NAMES, SettingsDrivenEngines
from atlas_service.infrastructure.repositories import SqlSettingsRepository
from my_engine.http_engine import HttpEngine
from sqlalchemy.orm import Session, sessionmaker


def _gateway(session_factory: sessionmaker[Session]) -> SettingsDrivenEngines:
    repository = SqlSettingsRepository(session_factory)
    return SettingsDrivenEngines(SettingsService(repository))


def _settings_service(session_factory: sessionmaker[Session]) -> SettingsService:
    return SettingsService(SqlSettingsRepository(session_factory))


def test_gateway_routes_to_http_when_my_dl_is_absent(
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr("my_dl.cli_engine.shutil.which", lambda name: None)
    monkeypatch.setattr("my_engine.ytdlp_engine.YTDLP_AVAILABLE", False)
    monkeypatch.setattr("my_engine.aria2_engine.shutil.which", lambda name: None)
    # Patch the embedded cli path to simulate fully absent my-dl
    monkeypatch.setattr(
        "my_dl.cli_engine._embedded_cli_path",
        lambda: tmp_path / "nonexistent_cli.py",
    )

    gateway = _gateway(session_factory)

    assert isinstance(gateway.select("auto"), HttpEngine)
    assert set(gateway.names()) == set(ENGINE_NAMES)
    assert dict(gateway.describe())["http"] is True


def test_gateway_tracks_my_dl_avability_from_settings(
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr("my_dl.cli_engine.shutil.which", lambda name: None)
    settings_service = _settings_service(session_factory)
    gateway = _gateway(session_factory)

    missing = settings_service.update(
        SettingsUpdate(my_dl_executable=str(tmp_path / "missing-my-dl.exe"))
    )
    assert missing.my_dl_executable is not None
    assert dict(gateway.describe())["my-dl"] is False

    installed = tmp_path / "my-dl.exe"
    installed.write_bytes(b"")
    settings_service.update(SettingsUpdate(my_dl_executable=str(installed)))

    assert dict(gateway.describe())["my-dl"] is True
    assert gateway.select("my-dl").name == "my-dl"
