"""Coverage for the shutdown coordination shared by tray, API, and host."""

from __future__ import annotations

from atlas_service.application.shutdown import ShutdownSignal
from fastapi.testclient import TestClient


def test_shutdown_signal_starts_silent_and_latches_once() -> None:
    signal = ShutdownSignal()

    assert signal.requested is False
    assert signal.wait(timeout=0.01) is False

    signal.request()
    signal.request()

    assert signal.requested is True
    assert signal.wait(timeout=0.01) is True


def test_shutdown_endpoint_requires_the_service_token(client: TestClient) -> None:
    response = client.post("/api/v1/service/shutdown")

    assert response.status_code == 401


def test_shutdown_endpoint_requests_a_clean_stop(
    client: TestClient,
    authorized_headers: dict[str, str],
    shutdown_signal: ShutdownSignal,
) -> None:
    assert shutdown_signal.requested is False

    response = client.post(
        "/api/v1/service/shutdown", headers=authorized_headers
    )

    assert response.status_code == 202
    assert response.json() == {"status": "stopping"}
    assert shutdown_signal.requested is True
