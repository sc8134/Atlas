"""Executable entry point for the Atlas background service."""

from __future__ import annotations

import os
import socket
import sys
import threading

import uvicorn

import atlas_service
from atlas_service.api.app import create_app
from atlas_service.application.shutdown import ShutdownSignal
from atlas_service.config import ServiceSettings
from atlas_service.container import build_container
from atlas_service.domain.clock import to_iso, utc_now
from atlas_service.infrastructure.dependency_bootstrap import bootstrap
from atlas_service.infrastructure.descriptor import (
    ServiceDescriptor,
    check_descriptor_version,
    remove_descriptor,
    write_descriptor,
)
from atlas_service.infrastructure.migrations import run_migrations
from atlas_service.logging_setup import configure_logging, get_logger
from atlas_service.runtime.tray import ServiceTray
from atlas_service.runtime.window import (
    PyWebViewHost,
    ServiceWindow,
    handoff_url,
)

BIND_HOST = "127.0.0.1"
PORT_RETRY_COUNT = 5
logger = get_logger("service")


def _show_webview2_error() -> None:
    """Show a native Windows message box when WebView2 is missing."""
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(  # type: ignore[attr-defined]
            0,
            (
                "WebView2 Runtime is required by Atlas.\n\n"
                "Download and install it from:\n"
                "https://developer.microsoft.com/en-us/microsoft-edge/webview2/\n\n"
                "After installing, restart Atlas."
            ),
            "Atlas: WebView2 Required",
            0x10,
        )
    except Exception:
        logger.error(
            "WebView2 is not installed. Download from "
            "https://developer.microsoft.com/en-us/microsoft-edge/webview2/"
        )


def _find_free_port(preferred: int | None) -> int:
    """Return a free loopback port, trying preferred first then next 5 ports."""
    candidates = []
    if preferred is not None:
        candidates.append(preferred)
        candidates.extend(range(preferred + 1, preferred + PORT_RETRY_COUNT + 1))

    if not candidates:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.bind((BIND_HOST, 0))
            return int(probe.getsockname()[1])

    for port in candidates:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
                probe.bind((BIND_HOST, port))
                return port
        except OSError:
            logger.warning("Port %s is busy, trying next port", port)
    raise OSError(
        f"Could not bind to any of the {len(candidates)} candidate ports "
        f"starting at {candidates[0]}."
    )


def relay_shutdown(server: uvicorn.Server, shutdown: ShutdownSignal) -> None:
    """Translate a shutdown request from tray or API into a uvicorn exit."""
    shutdown.wait()
    server.should_exit = True


def main() -> int:
    """Run the service, its window, and its tray until quit is requested.

    Thread ownership on Windows:
      - Main thread: pywebview GUI loop (required by pywebview on Windows).
      - Daemon thread: uvicorn / FastAPI.
      - Daemon thread: pystray icon.
    """
    settings = ServiceSettings()
    settings.ensure_directories()
    configure_logging(settings.log_directory, settings.log_level)

    # Provision missing engine binaries (aria2c bundled, ffmpeg downloaded once)
    dep_paths = bootstrap(settings.data_directory)

    check_descriptor_version(settings.descriptor_path)

    try:
        run_migrations(settings.database_url, settings.migrations_path)
    except Exception:
        logger.exception("database migrations failed for %s", settings.database_url)
        return 1

    token = settings.auth_token
    shutdown = ShutdownSignal()
    container = build_container(settings, token, shutdown, dep_paths=dep_paths)

    try:
        port = _find_free_port(settings.port)
    except OSError:
        logger.exception("no free port available")
        return 1

    write_descriptor(
        settings.descriptor_path,
        ServiceDescriptor(
            port=port,
            token=token,
            pid=os.getpid(),
            started_at=to_iso(utc_now()),
            version=atlas_service.__version__,
        ),
    )

    server_config = uvicorn.Config(
        create_app(container),
        host=BIND_HOST,
        port=port,
        log_config=None,
        log_level=settings.log_level.lower(),
    )
    server = uvicorn.Server(server_config)

    watcher = threading.Thread(
        target=relay_shutdown,
        args=(server, shutdown),
        daemon=True,
    )
    watcher.start()

    server_thread = threading.Thread(
        target=server.run,
        daemon=True,
    )
    server_thread.start()

    host = PyWebViewHost()
    window = ServiceWindow(
        host=host,
        url_factory=lambda: handoff_url(
            port, container.ui_access.issue_handoff().token
        ),
    )

    tray: ServiceTray | None = None
    if settings.enable_tray:
        try:
            tray = ServiceTray(
                port=port,
                data_directory=settings.data_directory,
                log_directory=settings.log_directory,
                descriptor_path=settings.descriptor_path,
                on_open_window=window.open,
                on_quit=shutdown.request,
            )
            tray.start()
        except Exception:
            logger.exception("tray icon creation failed; continuing headless")
            tray = None

    if settings.open_window_on_start:
        try:
            window.open()
        except Exception as exc:
            webview2_missing = "webview2" in str(exc).lower() or "edge" in str(exc).lower()
            if webview2_missing:
                _show_webview2_error()
            else:
                logger.exception("window open failed: %s", exc)

    logger.info("atlas service listening on %s:%s", BIND_HOST, port)

    try:
        host.run_loop()
    except Exception as exc:
        webview2_missing = "webview2" in str(exc).lower() or "edge" in str(exc).lower()
        if webview2_missing:
            _show_webview2_error()
        logger.exception("GUI loop error: %s", exc)
        shutdown.request()
        shutdown.wait()
    finally:
        remove_descriptor(settings.descriptor_path)
        if tray is not None:
            try:
                tray.stop()
            except Exception:
                pass
        server.should_exit = True
        logger.info("atlas service stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
