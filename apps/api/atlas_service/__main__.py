"""Executable entry point for the Atlas background service."""

from __future__ import annotations

import os
import socket
import sys

import uvicorn

from atlas_service.api.app import create_app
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

BIND_HOST = "127.0.0.1"
logger = get_logger("service")


def reserve_free_port() -> int:
    """Ask the stack for a free loopback port for this run."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind((BIND_HOST, 0))
        address = probe.getsockname()
        return int(address[1])


def main() -> int:
    """Run the service until the tray quit entry or process termination."""
    settings = ServiceSettings()
    settings.ensure_directories()
    configure_logging(settings.log_directory, settings.log_level)
    try:
        run_migrations(settings.database_url, settings.migrations_path)
    except Exception:
        logger.exception("database migrations failed for %s", settings.database_url)
        return 1
    token = settings.auth_token
    container = build_container(settings, token)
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

    def request_shutdown() -> None:
        server.should_exit = True

    tray: ServiceTray | None = None
    if settings.enable_tray:
        tray = ServiceTray(
            tooltip=f"Atlas Service, listening on port {port}",
            on_quit=request_shutdown,
        )
        tray.start()
    logger.info("atlas service listening on %s:%s", BIND_HOST, port)
    try:
        server.run()
    finally:
        remove_descriptor(settings.descriptor_path)
        if tray is not None:
            tray.stop()
        logger.info("atlas service stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
