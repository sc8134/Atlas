"""Single run smoke check that the Atlas service boots over a real socket.

The API integration tests exercise the ASGI application through the test
transport. This script additionally boots uvicorn on a loopback socket, reads
the discovery descriptor, calls the guarded settings route with the issued
token, and shuts the server down cleanly so descriptor cleanup runs.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT / "apps" / "api"))
sys.path.insert(0, str(REPOSITORY_ROOT / "packages" / "my-engine"))
sys.path.insert(0, str(REPOSITORY_ROOT / "packages" / "my-dl"))

BOOT_TIMEOUT_SECONDS = 20.0


def main() -> int:
    state_directory = Path(tempfile.mkdtemp(prefix="atlas-smoke-"))
    os.environ["ATLAS_DATA_DIRECTORY"] = str(state_directory)
    os.environ["ATLAS_ENABLE_TRAY"] = "false"
    os.environ["ATLAS_ENABLE_WINDOW"] = "false"

    import httpx
    import uvicorn
    from atlas_service.__main__ import BIND_HOST, reserve_free_port
    from atlas_service.api.app import create_app
    from atlas_service.application.shutdown import ShutdownSignal
    from atlas_service.config import ServiceSettings
    from atlas_service.container import build_container
    from atlas_service.domain.clock import to_iso, utc_now
    from atlas_service.infrastructure.descriptor import (
        ServiceDescriptor,
        read_descriptor,
        remove_descriptor,
        write_descriptor,
    )
    from atlas_service.infrastructure.migrations import run_migrations
    from atlas_service.logging_setup import configure_logging

    settings = ServiceSettings()
    settings.ensure_directories()
    configure_logging(settings.log_directory, "INFO")
    run_migrations(settings.database_url, settings.migrations_path)

    token = settings.auth_token
    container = build_container(settings, token, ShutdownSignal())
    port = reserve_free_port()
    write_descriptor(
        settings.descriptor_path,
        ServiceDescriptor(
            port=port,
            token=token,
            pid=os.getpid(),
            started_at=to_iso(utc_now()),
        ),
    )
    server = uvicorn.Server(
        uvicorn.Config(
            create_app(container),
            host=BIND_HOST,
            port=port,
            log_config=None,
            log_level="warning",
        )
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        base_url = f"http://{BIND_HOST}:{port}"
        deadline = time.monotonic() + BOOT_TIMEOUT_SECONDS
        health: httpx.Response | None = None
        while time.monotonic() < deadline:
            try:
                health = httpx.get(f"{base_url}/healthz", timeout=2.0)
                if health.status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(0.1)
        if health is None or health.status_code != 200:
            print("SMOKE FAIL: service never answered /healthz")
            return 1
        print(f"SMOKE health: {health.json()}")

        descriptor = read_descriptor(settings.descriptor_path)
        if descriptor is None or descriptor.port != port:
            print("SMOKE FAIL: descriptor missing or mismatched")
            return 1
        print(f"SMOKE descriptor: port={descriptor.port} pid={descriptor.pid}")

        unauthorized = httpx.get(f"{base_url}/api/v1/settings", timeout=2.0)
        if unauthorized.status_code != 401:
            print(f"SMOKE FAIL: expected 401 without token, got {unauthorized.status_code}")
            return 1
        authorized = httpx.get(
            f"{base_url}/api/v1/settings",
            headers={"Authorization": f"Bearer {token}"},
            timeout=2.0,
        )
        if authorized.status_code != 200:
            print(f"SMOKE FAIL: settings call failed with {authorized.status_code}")
            return 1
        print(f"SMOKE settings: {authorized.json()}")
    finally:
        server.should_exit = True
        thread.join(timeout=BOOT_TIMEOUT_SECONDS)
        remove_descriptor(settings.descriptor_path)
        leftover = read_descriptor(settings.descriptor_path)
        shutil.rmtree(state_directory, ignore_errors=True)
    if leftover is not None:
        print("SMOKE FAIL: descriptor still present after shutdown")
        return 1
    print("SMOKE PASS: service boot, descriptor, auth, and shutdown verified")
    return 0


if __name__ == "__main__":
    sys.exit(main())
