"""Native desktop window onto the local service origin."""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Protocol

from atlas_service.logging_setup import get_logger

logger = get_logger("window")

WINDOW_TITLE = "Atlas"
WINDOW_WIDTH = 1180
WINDOW_HEIGHT = 800


class WindowHost(Protocol):
    """Surface that can show a URL inside a native window."""

    def show(self, url: str) -> None: ...


class PyWebViewHost:
    """pywebview backed host, which uses WebView2 on Windows."""

    def __init__(self) -> None:
        self._started = False
        self._lock = threading.Lock()

    def show(self, url: str) -> None:
        import webview

        with self._lock:
            webview.create_window(
                WINDOW_TITLE,
                url,
                width=WINDOW_WIDTH,
                height=WINDOW_HEIGHT,
            )
            if self._started:
                return
            self._started = True
            threading.Thread(target=webview.start, daemon=True).start()


def handoff_url(port: int, token: str) -> str:
    """Launch URL that carries the one time UI handoff token."""
    return f"http://127.0.0.1:{port}/ui/start?token={token}"


class ServiceWindow:
    """Desktop window over the service origin, reopened on demand."""

    def __init__(self, host: WindowHost, url_factory: Callable[[], str]) -> None:
        self._host = host
        self._url_factory = url_factory
        self._lock = threading.Lock()

    def open(self) -> None:
        """Show the window with a freshly minted handoff token."""
        url = self._url_factory()
        with self._lock:
            self._host.show(url)
        logger.info("atlas window opened at %s", url.rsplit("?", 1)[0])
