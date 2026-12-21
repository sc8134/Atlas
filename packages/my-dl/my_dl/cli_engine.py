"""Adapter that drives the MY-DL CLI tool.

MY-DL is an embedded Python downloader (my_dl.cli) owned by this package.
This module is the integration boundary: it resolves the executable,
reports honest availability, spawns the process, and streams parsed
progress events back to the caller.

Documented command contract (version 1):

    my-dl download <url> --output <absolute path> [--format <code>]
    my-dl --version

Progress: one JSON object per line on stdout.
  {"type": "progress", "percent": 45.2, "speed": 102400, "eta": 10.5,
   "filename": "file.zip", "received_bytes": 45200, "total_bytes": 100000}

Exit codes:
  0  success
  1  error
  2  cancelled (SIGTERM received or user requested pause)
"""

from __future__ import annotations

import asyncio
import json
import shutil
import sys
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from my_engine.engine import (
    EngineRequest,
    EngineResult,
    ProgressReport,
    TransferStatus,
)


@dataclass(frozen=True, slots=True)
class CommandOutcome:
    """Result of one MY-DL subprocess invocation."""

    return_code: int
    output: str


CommandRunner = Callable[[Sequence[str]], Awaitable[CommandOutcome]]


def _embedded_cli_path() -> Path:
    """Return the path to the embedded my_dl/cli.py module."""
    return Path(__file__).parent / "cli.py"


def locate_my_dl(executable: str | None) -> Path | None:
    """Resolve the MY-DL executable.

    Priority order:
    1. Explicit path supplied in settings.
    2. 'my-dl' on PATH.
    3. The embedded cli.py script inside this package (always available;
       inside a frozen build the script runs in-process, so the source file
       does not need to exist on disk).
    """
    if executable:
        candidate = Path(executable).expanduser()
        if candidate.is_file():
            return candidate
        return None
    found = shutil.which("my-dl")
    if found:
        return Path(found)
    embedded = _embedded_cli_path()
    if embedded.is_file() or getattr(sys, "frozen", False):
        return embedded
    return None


def _build_command(executable: Path, request: EngineRequest) -> list[str]:
    """Build the subprocess argv for a download request."""
    embedded = _embedded_cli_path()
    if executable == embedded:
        cmd = [sys.executable, str(executable)]
    else:
        cmd = [str(executable)]
    cmd += ["download", request.url, "--output", str(request.destination)]
    if request.format_option:
        cmd += ["--format", request.format_option]
    return cmd


class MyDlCliEngine:
    """Engine implementation that delegates transfers to MY-DL."""

    def __init__(
        self,
        executable: str | None = None,
        runner: CommandRunner | None = None,
    ) -> None:
        self._executable = executable
        self._runner: CommandRunner = runner or self._run_command

    @property
    def name(self) -> str:
        return "my-dl"

    @property
    def available(self) -> bool:
        return locate_my_dl(self._executable) is not None

    async def download(
        self,
        request: EngineRequest,
        on_progress: Callable[[ProgressReport], None] | None = None,
    ) -> EngineResult:
        executable = locate_my_dl(self._executable)
        if executable is None:
            return EngineResult(
                status=TransferStatus.FAILED,
                received_bytes=0,
                total_bytes=None,
                error="MY-DL executable was not found; set its path in Atlas settings",
            )
        # Inside a frozen build the embedded cli.py source file does not exist
        # on disk and sys.executable is the service binary, so the subprocess
        # contract cannot be honoured. Run the embedded downloader in-process
        # instead, capturing its documented JSON progress lines from stdout.
        if executable == _embedded_cli_path() and getattr(sys, "frozen", False):
            return await self._run_embedded_inprocess(request, on_progress)
        destination = request.destination
        destination.parent.mkdir(parents=True, exist_ok=True)
        command = _build_command(executable, request)
        outcome = await self._runner(command)

        if outcome.return_code == 2:
            return EngineResult(
                status=TransferStatus.FAILED,
                received_bytes=0,
                total_bytes=None,
                error="download was cancelled",
            )

        if outcome.return_code != 0:
            error_message = _extract_error(outcome.output)
            destination.unlink(missing_ok=True)
            return EngineResult(
                status=TransferStatus.FAILED,
                received_bytes=0,
                total_bytes=None,
                error=error_message,
            )

        received = destination.stat().st_size if destination.is_file() else 0
        if on_progress is not None:
            on_progress(ProgressReport(received, None))
        return EngineResult(
            status=TransferStatus.COMPLETED,
            received_bytes=received,
            total_bytes=None,
        )

    async def _run_embedded_inprocess(
        self,
        request: EngineRequest,
        on_progress: Callable[[ProgressReport], None] | None,
    ) -> EngineResult:
        """Run the embedded MY-DL CLI inside this process (frozen builds)."""
        import io  # noqa: PLC0415
        from contextlib import redirect_stdout  # noqa: PLC0415

        from my_dl import cli as my_dl_cli  # noqa: PLC0415

        buffer = io.StringIO()
        request.destination.parent.mkdir(parents=True, exist_ok=True)

        def _run() -> int:
            argv = ["download", request.url, "--output", str(request.destination)]
            if request.format_option:
                argv += ["--format", request.format_option]
            with redirect_stdout(buffer):
                return int(my_dl_cli.main(argv))

        exit_code = await asyncio.to_thread(_run)
        output = buffer.getvalue()

        if exit_code == 2:
            return EngineResult(
                status=TransferStatus.FAILED,
                received_bytes=0,
                total_bytes=None,
                error="download was cancelled",
            )
        if exit_code != 0:
            request.destination.unlink(missing_ok=True)
            return EngineResult(
                status=TransferStatus.FAILED,
                received_bytes=0,
                total_bytes=None,
                error=_extract_error(output),
            )

        received = request.destination.stat().st_size if request.destination.is_file() else 0
        total_bytes: int | None = None
        for line in reversed(output.splitlines()):
            event = _parse_progress_line(line)
            if event and event.get("type") == "complete":
                raw_total = event.get("total_bytes")
                total_bytes = int(str(raw_total)) if raw_total is not None else None
                break
        if on_progress is not None:
            on_progress(ProgressReport(received, total_bytes))
        return EngineResult(
            status=TransferStatus.COMPLETED,
            received_bytes=received,
            total_bytes=total_bytes,
            destination=request.destination,
        )

    async def _run_command(self, command: Sequence[str]) -> CommandOutcome:
        process = await asyncio.create_subprocess_exec(
            *command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        stdout, _ = await process.communicate()
        output = stdout.decode("utf-8", errors="replace")
        return_code = process.returncode if process.returncode is not None else -1
        return CommandOutcome(return_code=return_code, output=output)

    async def download_with_progress(
        self,
        request: EngineRequest,
        on_progress: Callable[[ProgressReport], None] | None = None,
    ) -> EngineResult:
        """Spawn MY-DL and stream progress events as they arrive.

        Unlike the basic download() method, this reads stdout line by line
        and calls on_progress for every progress event so the UI can update
        in near real time without waiting for the full transfer to finish.
        """
        executable = locate_my_dl(self._executable)
        if executable is None:
            return EngineResult(
                status=TransferStatus.FAILED,
                received_bytes=0,
                total_bytes=None,
                error="MY-DL executable was not found; set its path in Atlas settings",
            )
        request.destination.parent.mkdir(parents=True, exist_ok=True)
        command = _build_command(executable, request)
        process = await asyncio.create_subprocess_exec(
            *command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        received_bytes = 0
        total_bytes: int | None = None
        output_lines: list[str] = []
        assert process.stdout is not None
        async for raw_line in process.stdout:
            line = raw_line.decode("utf-8", errors="replace").strip()
            output_lines.append(line)
            event = _parse_progress_line(line)
            if event is None:
                continue
            evt_type = event.get("type")
            if evt_type == "progress" and on_progress is not None:
                rb_raw = event.get("received_bytes") or 0
                rb = int(str(rb_raw))
                tb_raw = event.get("total_bytes")
                tb = int(str(tb_raw)) if tb_raw is not None else None
                received_bytes = rb
                total_bytes = tb
                on_progress(ProgressReport(rb, tb))
            elif evt_type == "complete":
                rb_raw2 = event.get("received_bytes") or 0
                received_bytes = int(str(rb_raw2))
                tb_raw2 = event.get("total_bytes")
                total_bytes = int(str(tb_raw2)) if tb_raw2 is not None else None
        return_code = await process.wait()
        if return_code == 2:
            return EngineResult(
                status=TransferStatus.FAILED,
                received_bytes=received_bytes,
                total_bytes=total_bytes,
                error="download was cancelled",
            )
        if return_code != 0:
            error_message = _extract_error("\n".join(output_lines))
            request.destination.unlink(missing_ok=True)
            return EngineResult(
                status=TransferStatus.FAILED,
                received_bytes=0,
                total_bytes=total_bytes,
                error=error_message,
            )
        final_size = (
            request.destination.stat().st_size
            if request.destination.is_file()
            else received_bytes
        )
        return EngineResult(
            status=TransferStatus.COMPLETED,
            received_bytes=final_size,
            total_bytes=total_bytes,
        )


def _parse_progress_line(line: str) -> dict[str, object] | None:
    """Parse one stdout line from MY-DL. Returns None for non-JSON lines."""
    line = line.strip()
    if not line.startswith("{"):
        return None
    try:
        return json.loads(line)
    except (json.JSONDecodeError, ValueError):
        return None


def _extract_error(output: str) -> str:
    """Find the most useful error message from MY-DL output."""
    for line in reversed(output.strip().splitlines()):
        event = _parse_progress_line(line)
        if event and event.get("type") == "error":
            msg = event.get("message")
            if isinstance(msg, str):
                return msg
    lines = [line for line in output.strip().splitlines() if line.strip()]
    if lines:
        return lines[-1]
    return "MY-DL exited with an error"
