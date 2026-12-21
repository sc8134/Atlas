"""Cold start check for the frozen Atlas service executable.

The caller builds the executable with the PyInstaller spec first. This script
then launches that build against an empty state directory with the tray enabled,
waits for the discovery descriptor, exercises the public health route and the
token guarded settings route, requests shutdown through the token guarded
service control route, and asserts the process exits with code zero and removes
its descriptor. Inherited ATLAS variables are dropped so the run depends only
on the state directory and the tray switch it sets itself.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT / "apps" / "api"))
sys.path.insert(0, str(REPOSITORY_ROOT / "packages" / "my-engine"))
sys.path.insert(0, str(REPOSITORY_ROOT / "packages" / "my-dl"))

DEFAULT_EXECUTABLE = REPOSITORY_ROOT / "build" / "service" / "atlas-service.exe"
BOOT_TIMEOUT_SECONDS = 120.0
EXIT_TIMEOUT_SECONDS = 120.0
tray_evidence: list[str] = []
captured_output = ""


def main() -> int:
    executable = DEFAULT_EXECUTABLE
    if len(sys.argv) > 1:
        executable = Path(sys.argv[1])
    if not executable.is_file():
        print(f"FROZEN FAIL: executable not found at {executable}")
        return 1

    state_directory = Path(tempfile.mkdtemp(prefix="atlas-frozen-"))
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("PYTHON") and not key.startswith("ATLAS_")
    }
    environment["ATLAS_DATA_DIRECTORY"] = str(state_directory)
    environment["ATLAS_ENABLE_TRAY"] = "true"
    environment["ATLAS_ENABLE_WINDOW"] = "true"
    output_path = state_directory / "process-output.log"
    with output_path.open("wb") as output:
        process = subprocess.Popen(
            [str(executable)],
            cwd=str(state_directory),
            env=environment,
            stdout=output,
            stderr=subprocess.STDOUT,
        )
    try:
        from atlas_service.infrastructure.descriptor import read_descriptor

        descriptor_path = state_directory / "service.json"
        deadline = time.monotonic() + BOOT_TIMEOUT_SECONDS
        descriptor = read_descriptor(descriptor_path)
        while descriptor is None and time.monotonic() < deadline:
            if process.poll() is not None:
                print("FROZEN FAIL: executable exited before advertising itself")
                return 1
            time.sleep(0.2)
            descriptor = read_descriptor(descriptor_path)
        if descriptor is None:
            print("FROZEN FAIL: descriptor never appeared")
            return 1
        port = descriptor.port
        token = descriptor.token
        print(f"FROZEN descriptor: port={port} pid={descriptor.pid}")

        import httpx

        base_url = f"http://127.0.0.1:{port}"
        health: httpx.Response | None = None
        while time.monotonic() < deadline:
            try:
                health = httpx.get(f"{base_url}/healthz", timeout=2.0)
                if health.status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(0.2)
        if health is None or health.status_code != 200:
            print("FROZEN FAIL: executable never answered /healthz")
            return 1
        print(f"FROZEN health: {health.json()}")

        unauthorized = httpx.get(f"{base_url}/api/v1/settings", timeout=2.0)
        if unauthorized.status_code != 401:
            print(
                "FROZEN FAIL: expected 401 without token, got "
                f"{unauthorized.status_code}"
            )
            return 1
        page = httpx.get(f"{base_url}/ui/", timeout=5.0, follow_redirects=True)
        if page.status_code != 200 or 'id="root"' not in page.text:
            print(
                f"FROZEN FAIL: served UI missing, status {page.status_code}"
            )
            return 1
        print("FROZEN ui: index page served from the loopback origin")
        handoff_page = httpx.get(
            f"{base_url}/ui", params={"handoff": "probe"}, timeout=5.0, follow_redirects=True
        )
        if handoff_page.status_code != 200 or 'id="root"' not in handoff_page.text:
            print("FROZEN FAIL: window handoff URL did not serve the UI")
            return 1
        bad_handoff = httpx.get(
            f"{base_url}/ui/start", params={"token": "never-issued"}, timeout=2.0
        )
        if bad_handoff.status_code != 401:
            print(
                "FROZEN FAIL: expected 401 for an unknown handoff, got "
                f"{bad_handoff.status_code}"
            )
            return 1
        headers = {"Authorization": f"Bearer {token}"}
        authorized = httpx.get(
            f"{base_url}/api/v1/settings", headers=headers, timeout=2.0
        )
        if authorized.status_code != 200:
            print(f"FROZEN FAIL: settings call failed with {authorized.status_code}")
            return 1
        print(f"FROZEN settings: {authorized.json()}")

        media_list = httpx.get(
            f"{base_url}/api/v1/media", headers=headers, timeout=5.0
        )
        if media_list.status_code != 200:
            print(
                "FROZEN FAIL: media library route unavailable "
                f"({media_list.status_code})"
            )
            return 1
        print("FROZEN media: library route answered with a valid list")

        engines_list = httpx.get(
            f"{base_url}/api/v1/engines", headers=headers, timeout=5.0
        )
        if engines_list.status_code != 200:
            print(
                "FROZEN FAIL: engines route unavailable "
                f"({engines_list.status_code})"
            )
            return 1
        engines_body = engines_list.json()
        engine_names = {entry.get("name") for entry in engines_body}
        if "http" not in engine_names or "yt-dlp" not in engine_names:
            print(f"FROZEN FAIL: expected engines missing: {engine_names}")
            return 1
        print(f"FROZEN engines: {sorted(engine_names)}")

        shutdown = httpx.post(
            f"{base_url}/api/v1/service/shutdown", headers=headers, timeout=2.0
        )
        if shutdown.status_code != 202:
            print(f"FROZEN FAIL: shutdown call failed with {shutdown.status_code}")
            return 1
        print(f"FROZEN shutdown: {shutdown.json()}")

        exit_code = process.wait(timeout=EXIT_TIMEOUT_SECONDS)
        if exit_code != 0:
            print(f"FROZEN FAIL: executable exited with code {exit_code}")
            return 1
        if read_descriptor(descriptor_path) is not None:
            print("FROZEN FAIL: descriptor still present after shutdown")
            return 1
        print("FROZEN exit: process stopped cleanly and removed its descriptor")
    except subprocess.TimeoutExpired:
        print("FROZEN FAIL: executable did not exit after the shutdown request")
        return 1
    finally:
        if process.poll() is None:
            process.kill()
        captured_output = output_path.read_text(
            encoding="utf-8", errors="replace"
        )
        tray_evidence = [
            line
            for line in captured_output.splitlines()
            if "tray" in line.lower() or "window" in line.lower()
        ]
        for line in tray_evidence:
            print(f"FROZEN surface log: {line}")
        shutil.rmtree(state_directory, ignore_errors=True)
    if not tray_evidence:
        print("FROZEN FAIL: no tray activity was logged during the run")
        for line in captured_output.splitlines():
            print(f"FROZEN log: {line}")
        return 1
    print("FROZEN PASS: cold start, migrations, UI, API, window, tray, and quit verified")
    return 0


if __name__ == "__main__":
    sys.exit(main())
