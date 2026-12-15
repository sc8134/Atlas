"""Application level shutdown coordination for the running service."""

from __future__ import annotations

import threading


class ShutdownSignal:
    """Latch shared by the tray menu and the API to stop the service."""

    def __init__(self) -> None:
        self._event = threading.Event()

    def request(self) -> None:
        """Ask the host to stop the service; repeat calls are harmless."""
        self._event.set()

    @property
    def requested(self) -> bool:
        """Whether any surface asked the service to stop."""
        return self._event.is_set()

    def wait(self, timeout: float | None = None) -> bool:
        """Block until a request arrives, mirroring Event.wait semantics."""
        return self._event.wait(timeout)
