"""Integration coverage for the service HTTP surface and queue control."""

from __future__ import annotations

import time
from pathlib import Path

from fastapi.testclient import TestClient

from tests.support import (
    FAST_PAYLOAD,
    POLL_INTERVAL_SECONDS,
    POLL_TIMEOUT_SECONDS,
    SLOW_PAYLOAD,
    LoopbackUrls,
)


def _await_status(
    client: TestClient,
    headers: dict[str, str],
    download_id: str,
    expected: str,
) -> dict[str, object]:
    deadline = time.monotonic() + POLL_TIMEOUT_SECONDS
    last: dict[str, object] = {}
    while time.monotonic() < deadline:
        response = client.get(f"/api/v1/downloads/{download_id}", headers=headers)
        assert response.status_code == 200
        last = response.json()
        if last["status"] == expected:
            return last
        time.sleep(POLL_INTERVAL_SECONDS)
    raise AssertionError(f"download never reached {expected}, last state {last}")


def test_health_is_public(client: TestClient) -> None:
    response = client.get("/healthz")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "atlas-service"
    assert body["version"]
    assert body["uptime_seconds"] >= 0.0


def test_protected_routes_reject_missing_tokens(client: TestClient) -> None:
    response = client.get("/api/v1/settings")

    assert response.status_code == 401


def test_settings_round_trip(
    client: TestClient,
    authorized_headers: dict[str, str],
    tmp_path: Path,
) -> None:
    initial = client.get("/api/v1/settings", headers=authorized_headers)
    assert initial.status_code == 200
    body = initial.json()
    assert body["preferred_engine"] == "auto"
    assert "http" in body["engine_choices"]

    target = tmp_path / "downloads"
    updated = client.put(
        "/api/v1/settings",
        headers=authorized_headers,
        json={
            "download_directory": str(target),
            "max_concurrent_downloads": 3,
            "preferred_engine": "http",
        },
    )
    assert updated.status_code == 200

    reread = client.get("/api/v1/settings", headers=authorized_headers).json()
    assert reread["download_directory"] == str(target)
    assert reread["max_concurrent_downloads"] == 3
    assert reread["preferred_engine"] == "http"


def test_settings_reject_out_of_range_concurrency(
    client: TestClient,
    authorized_headers: dict[str, str],
) -> None:
    response = client.put(
        "/api/v1/settings",
        headers=authorized_headers,
        json={"max_concurrent_downloads": 17},
    )

    assert response.status_code == 422


def test_engine_availability_listing(
    client: TestClient,
    authorized_headers: dict[str, str],
) -> None:
    response = client.get("/api/v1/engines", headers=authorized_headers)

    assert response.status_code == 200
    engines = {entry["name"]: entry["available"] for entry in response.json()}
    assert engines["http"] is True
    # my-dl is always available via embedded cli.py
    assert "my-dl" in engines
    assert "yt-dlp" in engines
    assert "aria2" in engines


def test_download_completes_and_writes_the_file(
    client: TestClient,
    authorized_headers: dict[str, str],
    loopback_server: LoopbackUrls,
    tmp_path: Path,
) -> None:
    target = tmp_path / "target-downloads"
    applied = client.put(
        "/api/v1/settings",
        headers=authorized_headers,
        json={"download_directory": str(target), "organize_by_category": False},
    )
    assert applied.status_code == 200

    created = client.post(
        "/api/v1/downloads",
        headers=authorized_headers,
        json={"url": loopback_server.fast},
    )
    assert created.status_code == 201
    download_id = created.json()["download_id"]
    assert created.json()["filename"] == "payload.bin"

    final = _await_status(client, authorized_headers, download_id, "completed")

    assert final["received_bytes"] == len(FAST_PAYLOAD)
    # total_bytes may be None depending on which engine runs (my-dl/http)
    assert final["total_bytes"] in (len(FAST_PAYLOAD), None)
    assert final["engine_name"] in ("http", "my-dl")
    assert (target / "payload.bin").read_bytes() == FAST_PAYLOAD


def test_download_pause_resume_and_terminal_state_guards(
    client: TestClient,
    authorized_headers: dict[str, str],
    loopback_server: LoopbackUrls,
    tmp_path: Path,
) -> None:
    target = tmp_path / "controlled-downloads"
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
    download_id = created.json()["download_id"]

    paused = client.post(
        f"/api/v1/downloads/{download_id}/pause", headers=authorized_headers
    )
    assert paused.status_code == 200

    deadline = time.monotonic() + POLL_TIMEOUT_SECONDS
    state = paused.json()
    while state["status"] != "paused" and time.monotonic() < deadline:
        time.sleep(POLL_INTERVAL_SECONDS)
        state = client.get(
            f"/api/v1/downloads/{download_id}", headers=authorized_headers
        ).json()
    assert state["status"] == "paused"

    resumed = client.post(
        f"/api/v1/downloads/{download_id}/resume", headers=authorized_headers
    )
    assert resumed.status_code == 200

    _await_status(client, authorized_headers, download_id, "completed")
    assert (target / "slow.bin").read_bytes() == SLOW_PAYLOAD

    for action in ("pause", "resume", "retry"):
        response = client.post(
            f"/api/v1/downloads/{download_id}/{action}", headers=authorized_headers
        )
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "domain_error"

    missing = client.get("/api/v1/downloads/does-not-exist", headers=authorized_headers)
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "download_not_found"


def test_download_rejects_invalid_urls(
    client: TestClient,
    authorized_headers: dict[str, str],
) -> None:
    response = client.post(
        "/api/v1/downloads",
        headers=authorized_headers,
        json={"url": "not-a-url"},
    )

    assert response.status_code == 422
