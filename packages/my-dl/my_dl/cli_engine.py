"""Adapter that drives the external MY-DL command line tool.

MY-DL is a separate runtime owned outside this repository. This module is the
integration boundary: it resolves the executable, reports honest availability,
and executes the documented command contract when the tool is present. When the
executable is missing the engine answers `available=False` and every transfer
attempt fails with an explicit message instead of pretending to work.

Documented command contract, version 1:

    my-dl --version
    my-dl download <url> --output <absolute path>

Exit code zero means the file exists at the output path.
"""

from __future__ import annotations

import asyncio
import shutil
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


def locate_my_dl(executable: str | None) -> Path | None:
    """Resolve the MY-DL executable, explicit path first then PATH lookup."""
    if executable:
        candidate = Path(executable).expanduser()
        if candidate.is_file():
            return candidate
        return None
    found = shutil.which("my-dl")
    return Path(found) if found else None


class MyDlCliEngine:
    """Engine implementation that delegates transfers to MY-DL."""

    def __init__(self, executable: str | None = None, runner: CommandRunner | None = None) -> None:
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
                error="MY-DL executable was not found, set its path in Atlas settings",
            )
        destination = request.destination
        destination.parent.mkdir(parents=True, exist_ok=True)
        command = [
            str(executable),
            "download",
            request.url,
            "--output",
            str(destination),
        ]
        outcome = await self._runner(command)
        if outcome.return_code != 0:
            detail_lines = outcome.output.strip().splitlines()
            detail = detail_lines[-1] if detail_lines else (
                f"MY-DL exited with code {outcome.return_code}"
            )
            destination.unlink(missing_ok=True)
            return EngineResult(
                status=TransferStatus.FAILED,
                received_bytes=0,
                total_bytes=None,
                error=detail,
            )
        received = destination.stat().st_size
        if on_progress is not None:
            on_progress(ProgressReport(received, None))
        return EngineResult(
            status=TransferStatus.COMPLETED,
            received_bytes=received,
            total_bytes=None,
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
