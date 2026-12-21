"""Regression coverage for the 2026-12-18 hardening fixes.

Covers:
- REST-created downloads fan out bus events so verification + media agents run
- chat: strict StartDownload download_card, cancel-all, system status replies
- GET /api/v1/search and /api/v1/analytics/storage endpoints
- GET /api/v1/downloads/{id}/verification
- media scan ignores .part transfer artifacts
- conversion job lifecycle reaches COMPLETED and indexes the output
- MY-DL restarts cleanly when a server ignores the Range header
- engine hints reach the engine gateway selection
"""

from __future__ import annotations

import asyncio
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from tests.support import FAST_PAYLOAD, POLL_INTERVAL_SECONDS, POLL_TIMEOUT_SECONDS


def _await_status(
    client: TestClient,
    headers: dict[str, str],
    download_id: str,
    wanted: str,
) -> dict[str, Any]:
    deadline = time.monotonic() + POLL_TIMEOUT_SECONDS
    state: dict[str, Any] = {}
    while time.monotonic() < deadline:
        state = client.get(
            f"/api/v1/downloads/{download_id}", headers=headers
        ).json()
        if state.get("status") == wanted:
            return state
        time.sleep(POLL_INTERVAL_SECONDS)
    raise AssertionError(f"download never reached {wanted}: {state}")


def _poll_until(predicate: Any, timeout: float = POLL_TIMEOUT_SECONDS) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(POLL_INTERVAL_SECONDS)
    raise AssertionError("condition never became true before the timeout")


# ---------------------------------------------------------------------------
# Bus fan-out for REST downloads
# ---------------------------------------------------------------------------


def test_rest_download_triggers_verification_and_media_indexing(
    client: TestClient,
    authorized_headers: dict[str, str],
    loopback_server: Any,
    tmp_path: Path,
) -> None:
    target = tmp_path / "fanout-downloads"
    client.put(
        "/api/v1/settings",
        headers=authorized_headers,
        json={"download_directory": str(target), "organize_by_category": False},
    )

    created = client.post(
        "/api/v1/downloads",
        headers=authorized_headers,
        json={"url": loopback_server.fast},
    )
    assert created.status_code == 201
    download_id = created.json()["download_id"]

    _await_status(client, authorized_headers, download_id, "completed")

    def has_verification() -> bool:
        resp = client.get(
            f"/api/v1/downloads/{download_id}/verification",
            headers=authorized_headers,
        )
        if resp.status_code != 200:
            return False
        body = resp.json()
        return bool(body["passed"]) and body["file_size"] == len(FAST_PAYLOAD)

    _poll_until(has_verification)

    def media_contains_payload() -> bool:
        resp = client.get("/api/v1/media", headers=authorized_headers)
        if resp.status_code != 200:
            return False
        return any(
            item["filename"] == "payload.bin" for item in resp.json()
        )

    _poll_until(media_contains_payload)


def test_verification_endpoint_404_for_unknown_download(
    client: TestClient,
    authorized_headers: dict[str, str],
) -> None:
    resp = client.get(
        "/api/v1/downloads/does-not-exist/verification",
        headers=authorized_headers,
    )
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Chat behaviour
# ---------------------------------------------------------------------------


def test_chat_download_returns_download_card(
    client: TestClient,
    authorized_headers: dict[str, str],
    loopback_server: Any,
    tmp_path: Path,
) -> None:
    target = tmp_path / "card-downloads"
    client.put(
        "/api/v1/settings",
        headers=authorized_headers,
        json={"download_directory": str(target), "organize_by_category": False},
    )

    resp = client.post(
        "/api/v1/ai/chat",
        headers=authorized_headers,
        json={
            "session_id": "hardening-card",
            "message": f"download file {loopback_server.fast}",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["action_type"] == "StartDownload"
    card = body["download_card"]
    assert card is not None
    assert card["download_id"]
    assert card["filename"]


def test_chat_cancel_all_cancels_not_pauses(
    client: TestClient,
    authorized_headers: dict[str, str],
    loopback_server: Any,
    tmp_path: Path,
) -> None:
    target = tmp_path / "cancel-all"
    client.put(
        "/api/v1/settings",
        headers=authorized_headers,
        json={"download_directory": str(target), "organize_by_category": False},
    )
    created = client.post(
        "/api/v1/downloads",
        headers=authorized_headers,
        json={"url": loopback_server.slow},
    )
    assert created.status_code == 201

    resp = client.post(
        "/api/v1/ai/chat",
        headers=authorized_headers,
        json={
            "session_id": "hardening-cancel",
            "message": "cancel all downloads",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert "cancelled" in body["reply"].lower()

    items = client.get("/api/v1/downloads", headers=authorized_headers).json()
    tracked = [i for i in items if i["download_id"] == created.json()["download_id"]]
    assert tracked, "the cancelled download record disappeared"

    def reached_terminal() -> bool:
        fresh = client.get(
            f"/api/v1/downloads/{tracked[0]['download_id']}",
            headers=authorized_headers,
        ).json()
        tracked[0]["status"] = fresh["status"]
        tracked[0]["error"] = fresh["error"]
        return fresh["status"] in ("failed", "cancelled")

    _poll_until(reached_terminal)
    assert "cancelled" in (tracked[0]["error"] or "").lower()


def test_chat_system_status_reports_real_metrics(
    client: TestClient,
    authorized_headers: dict[str, str],
) -> None:
    resp = client.post(
        "/api/v1/ai/chat",
        headers=authorized_headers,
        json={
            "session_id": "hardening-status",
            "message": "what is currently downloading",
        },
    )
    assert resp.status_code == 200
    reply = resp.json()["reply"].lower()
    assert "queue" in reply
    assert "downloads" in reply


# ---------------------------------------------------------------------------
# New endpoints
# ---------------------------------------------------------------------------


def test_search_endpoint_returns_results(
    client: TestClient,
    authorized_headers: dict[str, str],
    loopback_server: Any,
    tmp_path: Path,
) -> None:
    target = tmp_path / "search-downloads"
    client.put(
        "/api/v1/settings",
        headers=authorized_headers,
        json={"download_directory": str(target), "organize_by_category": False},
    )
    created = client.post(
        "/api/v1/downloads",
        headers=authorized_headers,
        json={"url": loopback_server.fast},
    )
    download_id = created.json()["download_id"]
    _await_status(client, authorized_headers, download_id, "completed")

    resp = client.get(
        "/api/v1/search",
        headers=authorized_headers,
        params={"q": "payload"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["query"] == "payload"
    assert any(r.get("source") == "local" for r in body["results"])


def test_storage_analytics_endpoint(
    client: TestClient,
    authorized_headers: dict[str, str],
) -> None:
    resp = client.get("/api/v1/analytics/storage", headers=authorized_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["total_bytes"] >= 0
    assert body["free_bytes"] >= 0
    assert body["used_bytes"] >= 0
    assert body["media_library_bytes"] >= 0
    assert body["download_directory"]


# ---------------------------------------------------------------------------
# Media library and conversion lifecycle
# ---------------------------------------------------------------------------


def test_scan_directory_skips_part_artifacts(tmp_path: Path) -> None:
    from atlas_media.application.library_service import MediaLibraryService
    from atlas_media.infrastructure.repository import MediaRepository

    (tmp_path / "clip.mp4").write_bytes(b"video")
    (tmp_path / "clip.mp4.part").write_bytes(b"partial")
    (tmp_path / "bundle.zip.aria2").write_bytes(b"control")

    repo = MediaRepository(_media_factory(tmp_path))
    svc = MediaLibraryService(repo)
    items = asyncio.run(svc.scan_directory(str(tmp_path)))
    names = [item.filename for item in items]
    assert names == ["clip.mp4"]


def test_conversion_lifecycle_completes_and_indexes_output(tmp_path: Path) -> None:
    from atlas_media.application.library_service import MediaLibraryService
    from atlas_media.conversion.queue import ConversionQueue
    from atlas_media.domain.entities import ConversionStatus, MediaType
    from atlas_media.infrastructure.repository import MediaRepository

    source = tmp_path / "song.mp4"
    source.write_bytes(b"source")
    output = tmp_path / "song_converted.mp3"
    output.write_bytes(b"converted")

    repo = MediaRepository(_media_factory(tmp_path))
    library = MediaLibraryService(repo)
    item = repo.add_item(
        _media_item(str(source), "song.mp4", MediaType.VIDEO)
    )

    class StubConverter:
        async def convert(self, source_path: str, target_format: str,
                          output_path: str | None = None,
                          target_bitrate_kbps: int | None = None) -> str:
            return str(output)

        async def extract_audio(self, source_path: str, target_format: str = "mp3",
                                output_path: str | None = None,
                                target_bitrate_kbps: int | None = None) -> str:
            return str(output)

        async def change_resolution(self, source_path: str, resolution: str,
                                     output_path: str | None = None) -> str:
            return str(output)

    queue = ConversionQueue(
        repository=repo,
        library_service=library,
        converter=StubConverter(),  # type: ignore[arg-type]
    )

    async def run_job() -> None:
        await queue.start()
        try:
            enqueued = await queue.enqueue(item.id, "mp3")
            job_holder["id"] = enqueued.id
            deadline = time.monotonic() + POLL_TIMEOUT_SECONDS
            while time.monotonic() < deadline:
                if queue.get_job(job_holder["id"]).status is ConversionStatus.COMPLETED:
                    return
                await asyncio.sleep(POLL_INTERVAL_SECONDS)
        finally:
            await queue.stop()

    job_holder: dict[str, Any] = {}
    asyncio.run(run_job())

    final = queue.get_job(job_holder["id"])
    assert final.status is ConversionStatus.COMPLETED
    assert final.progress_percent == 100.0
    assert final.output_path == str(output)
    assert queue.count_jobs() == 1

    indexed = [i.filename for i in repo.list_items()]
    assert "song_converted.mp3" in indexed


def _media_factory(tmp_path: Path) -> Any:
    from atlas_media.infrastructure.models import MediaBase
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    db_dir = tmp_path.parent / f"atlas-media-db-{uuid.uuid4().hex}"
    db_dir.mkdir(parents=True, exist_ok=True)
    db_path = db_dir / "media.db"
    engine = create_engine(f"sqlite+pysqlite:///{db_path}")
    MediaBase.metadata.create_all(engine)
    return sessionmaker(engine, expire_on_commit=False)


def _media_item(file_path: str, filename: str, media_type: Any) -> Any:
    from atlas_media.domain.entities import MediaItem

    return MediaItem(
        id=str(uuid.uuid4()),
        file_path=file_path,
        filename=filename,
        media_type=media_type,
        file_size_bytes=6,
        created_at=datetime.now(tz=UTC),
    )


# ---------------------------------------------------------------------------
# MY-DL resume correctness
# ---------------------------------------------------------------------------


def test_my_dl_restarts_when_server_ignores_range(tmp_path: Path) -> None:
    from my_dl import cli as my_dl_cli

    destination = tmp_path / "resume.bin"
    partial = destination.with_name(destination.name + ".part")
    partial.write_bytes(b"stale bytes")

    class StubResponse:
        status_code = 200
        headers: dict[str, str] = {}

        def iter_content(self, chunk_size: int) -> Any:
            yield b"fresh"

    class StubRequests:
        @staticmethod
        def get(url: str, headers: dict[str, str], stream: bool, timeout: int) -> Any:
            return StubResponse()

    original_get = my_dl_cli.requests.get
    my_dl_cli.requests.get = StubRequests.get  # type: ignore[assignment]
    try:
        exit_code = my_dl_cli.download(
            "http://example.com/resume.bin", destination, None
        )
    finally:
        my_dl_cli.requests.get = original_get  # type: ignore[assignment]

    assert exit_code == 0
    assert destination.read_bytes() == b"fresh"


# ---------------------------------------------------------------------------
# Engine hint wiring
# ---------------------------------------------------------------------------


def test_engine_hint_reaches_gateway_selection(
    migrated_database_url: str, tmp_path: Path
) -> None:
    from atlas_service.application.download_service import DownloadService
    from atlas_service.application.settings_service import SettingsService
    from atlas_service.domain.settings import SettingsUpdate
    from atlas_service.infrastructure.database import create_session_factory
    from atlas_service.infrastructure.repositories import (
        SqlDownloadRepository,
        SqlSettingsRepository,
    )
    from my_engine.engine import EngineResult, TransferStatus

    factory = create_session_factory(migrated_database_url)
    settings_service = SettingsService(SqlSettingsRepository(factory))
    settings_service.update(
        SettingsUpdate(
            download_directory=tmp_path,
            organize_by_category=False,
            max_concurrent_downloads=1,
        )
    )

    selected: list[str] = []
    done = asyncio.Event()

    class HintEngine:
        name = "hint-engine"
        available = True

        async def download(self, request: Any, on_progress: Any = None) -> EngineResult:
            done.set()
            return EngineResult(
                status=TransferStatus.COMPLETED,
                received_bytes=0,
                total_bytes=None,
            )

    class CapturingGateway:
        def select(self, preference: str, url: str = "") -> HintEngine:
            selected.append(preference)
            return HintEngine()

        def names(self) -> list[str]:
            return ["hint-engine"]

        def describe(self) -> list[tuple[str, bool]]:
            return [("hint-engine", True)]

    service = DownloadService(
        SqlDownloadRepository(factory),
        CapturingGateway(),
        settings_service,
    )
    asyncio.run(_enqueue_and_wait(service, done))

    assert selected and selected[0] == "aria2"


async def _enqueue_and_wait(service: Any, done: asyncio.Event) -> None:
    from atlas_service.domain.downloads import DownloadPriority

    service.enqueue(
        "https://example.com/hint.bin",
        DownloadPriority.NORMAL,
        engine_hint="aria2",
    )
    await asyncio.wait_for(done.wait(), timeout=5.0)
