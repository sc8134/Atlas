"""Shared fixtures for the Atlas Python test suites."""

from __future__ import annotations

import json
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

# Tests must never attempt the ~2.3 GB first-run model download.
os.environ.setdefault("ATLAS_DISABLE_LLM_DOWNLOAD", "1")

_NLP_MODEL_PATH = (
    REPOSITORY_ROOT
    / "packages"
    / "ai-core"
    / "atlas_ai"
    / "nlp"
    / "model"
    / "intent_classifier.joblib"
)
_DATASET_DIR = REPOSITORY_ROOT / "datasets"
_DATASET_FILES = [
    "greetings.json",
    "download_commands.json",
    "media_commands.json",
    "search_commands.json",
    "system_commands.json",
    "troubleshooting_commands.json",
]


@pytest.fixture(scope="session", autouse=True)
def trained_nlp_model() -> None:
    """Train the intent classifier once per session if the model file is absent.

    Several tests (test_ai_core, test_reliability_pass, test_integration_pipelines)
    require the trained joblib model on disk.  When the model is missing – e.g. in a
    fresh checkout or a new worktree – this fixture builds it from the datasets so
    those tests can run without a manual pre-step.
    """
    if _NLP_MODEL_PATH.exists():
        return

    from atlas_ai.nlp.classifier import IntentClassifier  # noqa: PLC0415

    texts: list[str] = []
    labels: list[str] = []
    for filename in _DATASET_FILES:
        path = _DATASET_DIR / filename
        if not path.exists():
            continue
        with path.open(encoding="utf-8") as fh:
            entries = json.load(fh)
        for entry in entries:
            texts.append(entry["input"])
            labels.append(entry["intent"])

    if not texts:
        return  # Cannot train; individual tests will skip/fail with a clear message.

    classifier = IntentClassifier.train(texts, labels)
    classifier.save(_NLP_MODEL_PATH)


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
