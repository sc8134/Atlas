"""Helpers shared by the Atlas test modules."""

from __future__ import annotations

from dataclasses import dataclass

SERVICE_TOKEN = "integration-test-token"
SLOW_PATH_DELAY_SECONDS = 0.4
FAST_PAYLOAD = b"fast-payload" * 8
SLOW_PAYLOAD = b"slow-payload"
POLL_TIMEOUT_SECONDS = 8.0
POLL_INTERVAL_SECONDS = 0.05


@dataclass(frozen=True)
class LoopbackUrls:
    """Addresses of the local fixture HTTP server."""

    fast: str
    slow: str
