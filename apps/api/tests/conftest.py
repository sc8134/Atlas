"""Shared fixtures for apps/api/tests."""

from __future__ import annotations

import os
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler
from pathlib import Path

import pytest
from atlas_service.api.app import create_app
from atlas_service.application.shutdown import ShutdownSignal
from atlas_service.config import ServiceSettings
from atlas_service.container import ServiceContainer, build_container
from atlas_service.infrastructure.migrations import run_migrations
from fastapi.testclient import TestClient

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
MIGRATIONS_PATH = REPOSITORY_ROOT / "database" / "migrations"
SERVICE_TOKEN = "integration-test-token"

FAST_PAYLOAD = b"fast-payload" * 8
SLOW_PAYLOAD = b"slow-payload"
SLOW_PATH_DELAY_SECONDS = 0.4

os.environ.setdefault("ATLAS_DISABLE_LLM_DOWNLOAD", "1")


class _PayloadHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        if self.path.endswith("slow.bin"):
            time.sleep(SLOW_PATH_DELAY_SECONDS)
            body = SLOW_PAYLOAD
        else:
            body = FAST_PAYLOAD
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        return


@pytest.fixture
def service_settings(tmp_path: Path) -> ServiceSettings:
    return ServiceSettings(
        data_directory=tmp_path / "state",
        service_token=SERVICE_TOKEN,
        enable_tray=False,
        migrations_directory=MIGRATIONS_PATH,
    )


@pytest.fixture
def shutdown_signal() -> ShutdownSignal:
    return ShutdownSignal()


@pytest.fixture
def container(
    service_settings: ServiceSettings,
    shutdown_signal: ShutdownSignal,
) -> Iterator[ServiceContainer]:
    service_settings.ensure_directories()
    run_migrations(service_settings.database_url, MIGRATIONS_PATH)
    yield build_container(service_settings, SERVICE_TOKEN, shutdown_signal)


@pytest.fixture
def client(container: ServiceContainer) -> Iterator[TestClient]:
    with TestClient(create_app(container)) as c:
        yield c


@pytest.fixture
def authorized_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {SERVICE_TOKEN}"}
