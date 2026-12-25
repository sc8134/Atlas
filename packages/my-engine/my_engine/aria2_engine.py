"""aria2 engine: multi-connection HTTP and torrent downloads via aria2c subprocess.

Probes for aria2c on PATH at startup. If not installed, available returns False
and every transfer attempt returns a clear error. When present, aria2c is
invoked directly (not via RPC) with the configured connection count and progress
is parsed from its stdout.
"""

from __future__ import annotations

import asyncio
import re
import shutil
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from my_engine.engine import (
    EngineRequest,
    EngineResult,
    ProgressReport,
    TransferStatus,
)

PROGRESS_PATTERN = re.compile(
    r"\[#\w+\s+(\d+[KMGT]?iB)/(\d+[KMGT]?iB).*?DL:(\d+[KMGT]?iB)"
)
UNIT_MAP = {"K": 1024, "M": 1024**2, "G": 1024**3, "T": 1024**4}


def _parse_size(text: str) -> int:
    """Parse aria2c size strings like 1.5MiB into bytes."""
    match = re.match(r"([\d.]+)([KMGT]?)i?B", text)
    if not match:
        return 0
    value = float(match.group(1))
    unit = match.group(2)
    return int(value * UNIT_MAP.get(unit, 1))


@dataclass(frozen=True, slots=True)
class Aria2CommandOutcome:
    """Result of one aria2c subprocess invocation."""

    return_code: int
    output: str


class Aria2Engine:
    """Engine that delegates to the aria2c subprocess for transfers."""

    def __init__(
        self,
        connections: int = 4,
        executable: str | None = None,
        overall_limit_bytes: int = 0,
    ) -> None:
        self._connections = connections
        self._executable = executable
        self._overall_limit_bytes = overall_limit_bytes

    @property
    def name(self) -> str:
        return "aria2"

    @property
    def available(self) -> bool:
        return self._find_executable() is not None

    def _find_executable(self) -> str | None:
        if self._executable:
            candidate = Path(self._executable).expanduser()
            return str(candidate) if candidate.is_file() else None
        return shutil.which("aria2c")

    async def download(
        self,
        request: EngineRequest,
        on_progress: Callable[[ProgressReport], None] | None = None,
    ) -> EngineResult:
        exe = self._find_executable()
        if exe is None:
            return EngineResult(
                status=TransferStatus.FAILED,
                received_bytes=0,
                total_bytes=None,
                error="aria2c is not installed or not on PATH",
            )

        destination = request.destination
        destination.parent.mkdir(parents=True, exist_ok=True)

        cmd = [
            exe,
            "--dir",
            str(destination.parent),
            "--out",
            destination.name,
            f"--split={self._connections}",
            f"--max-connection-per-server={self._connections}",
            "--continue=true",
            "--auto-file-renaming=false",
            *(["--max-overall-download-limit", str(self._overall_limit_bytes)]
              if self._overall_limit_bytes > 0 else []),
            "--summary-interval=1",
            "--console-log-level=notice",
            request.url,
        ]

        received = 0
        total: int | None = None

        # On Windows, CREATE_NO_WINDOW suppresses the console window that would
        # otherwise flash open when aria2c is launched from a non-frozen process.
        creation_flags = 0
        if sys.platform == "win32":
            creation_flags = 0x08000000  # CREATE_NO_WINDOW

        try:
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                creationflags=creation_flags,
            )

            if process.stdout is None:
                await process.wait()
            else:
                while True:
                    line_bytes = await process.stdout.readline()
                    if not line_bytes:
                        break
                    line = line_bytes.decode("utf-8", errors="replace")
                    match = PROGRESS_PATTERN.search(line)
                    if match:
                        received = _parse_size(match.group(1))
                        total = _parse_size(match.group(2))
                        if on_progress is not None:
                            on_progress(ProgressReport(received, total))

                await process.wait()

            return_code = process.returncode if process.returncode is not None else -1
        except Exception as exc:
            return EngineResult(
                status=TransferStatus.FAILED,
                received_bytes=received,
                total_bytes=total,
                error=str(exc),
            )

        if return_code != 0:
            return EngineResult(
                status=TransferStatus.FAILED,
                received_bytes=received,
                total_bytes=total,
                error=f"aria2c exited with code {return_code}",
            )

        if destination.exists():
            final_size = destination.stat().st_size
        else:
            final_size = received

        return EngineResult(
            status=TransferStatus.COMPLETED,
            received_bytes=final_size,
            total_bytes=total or final_size,
        )
