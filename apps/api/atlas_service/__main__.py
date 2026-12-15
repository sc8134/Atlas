"""Executable entry point for the Atlas background service."""

from __future__ import annotations

import os
import socket
import sys
import threading

import uvicorn

from atlas_service.api.app import create_app
from atlas_service.application.shutdown import ShutdownSignal
from atlas_service.config import ServiceSettings
from atlas_service.container import build_container
from atlas_service.domain.clock import to_iso, utc_now
from atlas_service.infrastructure.descriptor import (
    ServiceDescriptor,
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
logger = get_logger("service")


def reserve_free_port() -> int:
    """Ask the stack for a free loopback port for this run."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind((BIND_HOST, 0))
        address = probe.getsockname()
        return int(address[1])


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
    try:
        run_migrations(settings.database_url, settings.migrations_path)
    except Exception:
        logger.exception("database migrations failed for %s", settings.database_url)
        return 1
    token = settings.auth_token
    shutdown = ShutdownSignal()
    container = build_container(settings, token, shutdown)
    port = settings.port or reserve_free_port()
    write_descriptor(
        settings.descriptor_path,
        ServiceDescriptor(
            port=port,
            token=token,
            pid=os.getpid(),
            started_at=to_iso(utc_now()),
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
        tray = ServiceTray(
            port=port,
            data_directory=settings.data_directory,
            log_directory=settings.log_directory,
            descriptor_path=settings.descriptor_path,
            on_open_window=window.open,
            on_quit=shutdown.request,
        )
        tray.start()

    if settings.open_window_on_start:
        window.open()

    logger.info("atlas service listening on %s:%s", BIND_HOST, port)

    try:
        host.run_loop()
    finally:
        remove_descriptor(settings.descriptor_path)
        if tray is not None:
            tray.stop()
        server.should_exit = True
        logger.info("atlas service stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
