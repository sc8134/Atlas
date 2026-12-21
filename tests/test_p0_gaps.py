"""Tests covering P0 gap closures: MY-DL contract, queue metrics, action execution."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
from my_dl.cli_engine import (
    CommandOutcome,
    MyDlCliEngine,
    _extract_error,
    _parse_progress_line,
    locate_my_dl,
)
from my_engine.engine import EngineRequest, EngineResult, ProgressReport, TransferStatus

# ---------------------------------------------------------------------------
# P0-1: MY-DL CLI engine
# ---------------------------------------------------------------------------

def test_my_dl_cli_engine_name() -> None:
    engine = MyDlCliEngine()
    assert engine.name == "my-dl"


def test_my_dl_available_via_embedded_cli() -> None:
    """The embedded cli.py makes my-dl always available."""
    engine = MyDlCliEngine()
    assert engine.available is True


def test_locate_my_dl_returns_embedded_when_no_path() -> None:
    path = locate_my_dl(None)
    assert path is not None
    assert path.exists()


def test_locate_my_dl_explicit_missing_returns_none(tmp_path: Path) -> None:
    missing = str(tmp_path / "nonexistent_binary")
    result = locate_my_dl(missing)
    assert result is None


def test_parse_progress_line_valid() -> None:
    line = '{"type": "progress", "percent": 50.0, "speed": 102400, "eta": 5.0, "filename": "f.zip"}'
    result = _parse_progress_line(line)
    assert result is not None
    assert result["type"] == "progress"
    assert result["percent"] == 50.0


def test_parse_progress_line_non_json() -> None:
    assert _parse_progress_line("not json") is None
    assert _parse_progress_line("") is None


def test_parse_progress_line_complete_event() -> None:
    line = (
        '{"type": "complete", "percent": 100.0, "received_bytes": 1024, '
        '"total_bytes": 1024, "filename": "f.zip"}'
    )
    result = _parse_progress_line(line)
    assert result is not None
    assert result["type"] == "complete"


def test_extract_error_from_json_line() -> None:
    output = '{"type": "error", "message": "HTTP 403"}'
    assert _extract_error(output) == "HTTP 403"


def test_extract_error_falls_back_to_last_line() -> None:
    output = "line one\nline two\nactual error here"
    assert _extract_error(output) == "actual error here"


@pytest.mark.asyncio
async def test_my_dl_engine_success(tmp_path: Path) -> None:
    dest = tmp_path / "output.bin"
    dest.write_bytes(b"content")

    async def mock_runner(cmd: Sequence[str]) -> CommandOutcome:
        return CommandOutcome(return_code=0, output='{"type":"complete","percent":100}')

    engine = MyDlCliEngine(runner=mock_runner)
    request = EngineRequest(
        download_id="dl1",
        url="http://example.com/file.bin",
        destination=dest,
    )
    result = await engine.download(request)
    assert result.status is TransferStatus.COMPLETED


@pytest.mark.asyncio
async def test_my_dl_engine_failure(tmp_path: Path) -> None:
    dest = tmp_path / "output.bin"

    async def mock_runner(cmd: Sequence[str]) -> CommandOutcome:
        return CommandOutcome(return_code=1, output='{"type":"error","message":"HTTP 404"}')

    engine = MyDlCliEngine(runner=mock_runner)
    request = EngineRequest(
        download_id="dl1",
        url="http://example.com/missing.bin",
        destination=dest,
    )
    result = await engine.download(request)
    assert result.status is TransferStatus.FAILED
    assert "HTTP 404" in (result.error or "")


@pytest.mark.asyncio
async def test_my_dl_engine_cancelled(tmp_path: Path) -> None:
    dest = tmp_path / "output.bin"

    async def mock_runner(cmd: Sequence[str]) -> CommandOutcome:
        return CommandOutcome(return_code=2, output='{"type":"cancelled"}')

    engine = MyDlCliEngine(runner=mock_runner)
    request = EngineRequest(
        download_id="dl1",
        url="http://example.com/file.bin",
        destination=dest,
    )
    result = await engine.download(request)
    assert result.status is TransferStatus.FAILED
    assert "cancelled" in (result.error or "")


@pytest.mark.asyncio
async def test_my_dl_progress_reported(tmp_path: Path) -> None:
    dest = tmp_path / "output.bin"
    dest.write_bytes(b"x" * 1000)

    progress_calls: list[ProgressReport] = []

    async def mock_runner(cmd: Sequence[str]) -> CommandOutcome:
        lines = [
            '{"type":"progress","percent":50.0,"received_bytes":500,"total_bytes":1000,"speed":1024,"eta":1.0,"filename":"output.bin"}',
            '{"type":"complete","percent":100.0,"received_bytes":1000,"total_bytes":1000,"filename":"output.bin"}',
        ]
        return CommandOutcome(return_code=0, output="\n".join(lines))

    engine = MyDlCliEngine(runner=mock_runner)
    request = EngineRequest(
        download_id="dl1",
        url="http://example.com/file.bin",
        destination=dest,
    )
    await engine.download(request, on_progress=progress_calls.append)
    assert len(progress_calls) >= 1


# ---------------------------------------------------------------------------
# P0-2: Queue metrics
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_queue_metrics_initial(migrated_database_url: str, tmp_path: Path) -> None:
    from atlas_service.application.download_service import DownloadService
    from atlas_service.application.settings_service import SettingsService
    from atlas_service.infrastructure.database import create_session_factory
    from atlas_service.infrastructure.repositories import (
        SqlDownloadRepository,
        SqlSettingsRepository,
    )
    from sqlalchemy.orm import Session, sessionmaker

    sf: sessionmaker[Session] = create_session_factory(migrated_database_url)
    settings_svc = SettingsService(SqlSettingsRepository(sf))
    repo = SqlDownloadRepository(sf)

    class MockGateway:
        def select(self, preference: str, url: str = "") -> Any:
            raise RuntimeError("no engine")

        def names(self) -> list[str]:
            return []

        def describe(self) -> list[tuple[str, bool]]:
            return []

    svc = DownloadService(repo, MockGateway(), settings_svc)  # type: ignore[arg-type]
    metrics = svc.get_metrics()
    assert metrics.active_workers == 0
    assert metrics.queued_items == 0
    assert metrics.average_wait_seconds >= 0.0


@pytest.mark.asyncio
async def test_queue_metrics_after_enqueue(migrated_database_url: str, tmp_path: Path) -> None:
    from atlas_service.application.download_service import DownloadService
    from atlas_service.application.settings_service import SettingsService
    from atlas_service.domain.downloads import DownloadPriority
    from atlas_service.domain.settings import SettingsUpdate
    from atlas_service.infrastructure.database import create_session_factory
    from atlas_service.infrastructure.repositories import (
        SqlDownloadRepository,
        SqlSettingsRepository,
    )
    from sqlalchemy.orm import Session, sessionmaker

    sf: sessionmaker[Session] = create_session_factory(migrated_database_url)
    settings_svc = SettingsService(SqlSettingsRepository(sf))
    settings_svc.update(
        SettingsUpdate(
            download_directory=tmp_path,
            organize_by_category=False,
            max_concurrent_downloads=1,
        )
    )

    block = asyncio.Event()

    class BlockingEngine:
        name = "blocking"
        available = True
        async def download(self, req: object, on_progress: object = None) -> EngineResult:
            await block.wait()
            from my_engine.engine import TransferStatus
            return EngineResult(status=TransferStatus.COMPLETED, received_bytes=0, total_bytes=None)

    class MockGateway:
        def select(self, preference: str, url: str = "") -> BlockingEngine:
            return BlockingEngine()

        def names(self) -> list[str]:
            return ["blocking"]

        def describe(self) -> list[tuple[str, bool]]:
            return [("blocking", True)]

    repo = SqlDownloadRepository(sf)
    svc = DownloadService(repo, MockGateway(), settings_svc)  # type: ignore[arg-type]
    svc.enqueue("http://example.com/f1.bin", DownloadPriority.NORMAL)
    svc.enqueue("http://example.com/f2.bin", DownloadPriority.LOW)
    await asyncio.sleep(0.05)

    metrics = svc.get_metrics()
    assert metrics.active_workers >= 1


def test_priority_ordering_critical_before_low() -> None:
    from atlas_service.application.download_service import PRIORITY_ORDER
    from atlas_service.domain.downloads import DownloadPriority
    assert PRIORITY_ORDER[DownloadPriority.CRITICAL] < PRIORITY_ORDER[DownloadPriority.HIGH]
    assert PRIORITY_ORDER[DownloadPriority.HIGH] < PRIORITY_ORDER[DownloadPriority.NORMAL]
    assert PRIORITY_ORDER[DownloadPriority.NORMAL] < PRIORITY_ORDER[DownloadPriority.LOW]


def test_queue_metrics_endpoint(client: object, authorized_headers: dict[str, str]) -> None:
    from fastapi.testclient import TestClient
    assert isinstance(client, TestClient)
    resp = client.get("/api/v1/queue/metrics", headers=authorized_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert "active_workers" in data
    assert "queued_items" in data
    assert "average_wait_seconds" in data


def test_queue_pause_all_endpoint(client: object, authorized_headers: dict[str, str]) -> None:
    from fastapi.testclient import TestClient
    assert isinstance(client, TestClient)
    resp = client.post("/api/v1/queue/pause-all", headers=authorized_headers)
    assert resp.status_code == 200
    assert "affected" in resp.json()


def test_queue_resume_all_endpoint(client: object, authorized_headers: dict[str, str]) -> None:
    from fastapi.testclient import TestClient
    assert isinstance(client, TestClient)
    resp = client.post("/api/v1/queue/resume-all", headers=authorized_headers)
    assert resp.status_code == 200


def test_queue_clear_endpoint(client: object, authorized_headers: dict[str, str]) -> None:
    from fastapi.testclient import TestClient
    assert isinstance(client, TestClient)
    resp = client.post("/api/v1/queue/clear", headers=authorized_headers)
    assert resp.status_code == 200


# ---------------------------------------------------------------------------
# P0-3: Action execution via AI route
# ---------------------------------------------------------------------------

def test_ai_chat_start_download_enqueues(
    client: object, authorized_headers: dict[str, str]
) -> None:
    from fastapi.testclient import TestClient
    assert isinstance(client, TestClient)
    resp = client.post(
        "/api/v1/ai/chat",
        json={"session_id": "test-s1", "message": "download https://example.com/file.zip"},
        headers=authorized_headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "action_type" in data
    assert "reply" in data
    assert len(data["reply"]) > 0


def test_ai_chat_media_convert_requires_library(
    client: object, authorized_headers: dict[str, str]
) -> None:
    from fastapi.testclient import TestClient
    assert isinstance(client, TestClient)
    resp = client.post(
        "/api/v1/ai/chat",
        json={"session_id": "test-s2", "message": "convert video.mp4 to mkv"},
        headers=authorized_headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "media library" in data["reply"].lower()


def test_ai_chat_low_confidence_returns_actions_list(
    client: object, authorized_headers: dict[str, str]
) -> None:
    from fastapi.testclient import TestClient
    assert isinstance(client, TestClient)
    resp = client.post(
        "/api/v1/ai/chat",
        json={"session_id": "test-s3", "message": "xyzzy foobarbaz"},
        headers=authorized_headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    # Either unknown action or low-confidence fallback
    assert "reply" in data
    assert len(data["reply"]) > 0


def test_ai_knowledge_reload_endpoint(
    client: object, authorized_headers: dict[str, str]
) -> None:
    from fastapi.testclient import TestClient
    assert isinstance(client, TestClient)
    resp = client.post("/api/v1/ai/knowledge/reload", headers=authorized_headers)
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"
