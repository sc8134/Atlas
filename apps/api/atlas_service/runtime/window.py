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

    def run_loop(self) -> None: ...


class PyWebViewHost:
    """pywebview backed host, using WebView2 on Windows.

    Call show() to create or reveal the window, then call run_loop()
    from the main thread to start the pywebview GUI loop.  After the
    loop is running, further calls to show() reveal and reload the
    existing window so the tray Open Atlas item works correctly.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._window: object | None = None
        self._running = False

    def show(self, url: str) -> None:
        """Create the window before the loop starts, or reload it after."""
        import webview

        with self._lock:
            if not self._running:
                self._window = webview.create_window(
                    WINDOW_TITLE,
                    url,
                    width=WINDOW_WIDTH,
                    height=WINDOW_HEIGHT,
                )
                return
            win = self._window
        if win is not None:
            win.show()  # type: ignore[attr-defined]
            win.load_url(url)  # type: ignore[attr-defined]
        else:
            with self._lock:
                new_win = webview.create_window(
                    WINDOW_TITLE,
                    url,
                    width=WINDOW_WIDTH,
                    height=WINDOW_HEIGHT,
                )
                self._window = new_win

    def run_loop(self) -> None:
        """Start the pywebview GUI loop.  Must be called from the main thread."""
        import webview

        with self._lock:
            self._running = True
        webview.start()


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
