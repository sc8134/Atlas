"""Shared fixtures for the Atlas Python test suites."""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from atlas_service.api.app import create_app
from atlas_service.application.shutdown import ShutdownSignal
from atlas_service.config import ServiceSettings
from atlas_service.container import ServiceContainer, build_container
from atlas_service.infrastructure.database import create_session_factory
from atlas_service.infrastructure.migrations import run_migrations
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from tests.support import (
    FAST_PAYLOAD,
    SERVICE_TOKEN,
    SLOW_PATH_DELAY_SECONDS,
    SLOW_PAYLOAD,
    LoopbackUrls,
)

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS_PATH = REPOSITORY_ROOT / "database" / "migrations"

# Tests must never attempt the 2.3 GB first-run model download.
os.environ.setdefault("ATLAS_DISABLE_LLM_DOWNLOAD", "1")


class _PayloadHandler(BaseHTTPRequestHandler):
    """Serves deterministic payloads for the real HTTP engine."""

    def do_GET(self) -> None:  # noqa: N802, http.server API naming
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
def migrations_directory() -> Path:
    return MIGRATIONS_PATH


@pytest.fixture
def migrated_database_url(tmp_path: Path) -> Iterator[str]:
    """A fresh SQLite database taken to head by the real migration runner."""
    database_file = tmp_path / "atlas.db"
    url = f"sqlite+pysqlite:///{database_file}"
    run_migrations(url, MIGRATIONS_PATH)
    yield url


@pytest.fixture
def session_factory(
    migrated_database_url: str,
) -> Iterator[sessionmaker[Session]]:
    yield create_session_factory(migrated_database_url)


@pytest.fixture
def loopback_server() -> Iterator[LoopbackUrls]:
    """Local HTTP server the download queue can really transfer from."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), _PayloadHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield LoopbackUrls(
            fast=f"http://127.0.0.1:{port}/payload.bin",
            slow=f"http://127.0.0.1:{port}/slow.bin",
        )
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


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
    loopback_server: LoopbackUrls,
) -> Iterator[ServiceContainer]:
    """A fully wired container against a migrated temporary database."""
    service_settings.ensure_directories()
    run_migrations(service_settings.database_url, MIGRATIONS_PATH)
    yield build_container(service_settings, SERVICE_TOKEN, shutdown_signal)


@pytest.fixture
def client(container: ServiceContainer) -> Iterator[TestClient]:
    with TestClient(create_app(container)) as client:
        yield client


@pytest.fixture
def authorized_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {SERVICE_TOKEN}"}
