"""Sprint B1 tests: correlation IDs and tracing."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_trace_id_flows_through_to_response_header(
    client: TestClient,
    authorized_headers: dict[str, str],
) -> None:
    """Every API response must carry X-Trace-Id."""
    response = client.get("/healthz")
    assert response.status_code == 200
    assert "x-trace-id" in response.headers
    trace_id = response.headers["x-trace-id"]
    assert len(trace_id) == 32  # uuid4().hex produces 32 hex chars


def test_export_endpoint_returns_valid_json(
    client: TestClient,
    authorized_headers: dict[str, str],
) -> None:
    """GET /api/v1/diagnostics/export must return all required keys."""
    response = client.get(
        "/api/v1/diagnostics/export",
        headers=authorized_headers,
    )
    assert response.status_code == 200
    data = response.json()
    required_keys = (
        "version",
        "timestamp",
        "last_100_log_lines",
        "bus_stats",
        "agent_health",
        "recent_traces",
    )
    for key in required_keys:
        assert key in data, f"missing key: {key}"
    assert isinstance(data["last_100_log_lines"], list)
    assert isinstance(data["bus_stats"], dict)
    assert isinstance(data["agent_health"], list)
    assert isinstance(data["recent_traces"], list)
    assert isinstance(data["version"], str)
    assert isinstance(data["timestamp"], str)


def test_traces_endpoint_returns_list(
    client: TestClient,
    authorized_headers: dict[str, str],
) -> None:
    """GET /api/v1/diagnostics/traces must return a JSON list."""
    response = client.get(
        "/api/v1/diagnostics/traces",
        headers=authorized_headers,
    )
    assert response.status_code == 200
    assert isinstance(response.json(), list)
