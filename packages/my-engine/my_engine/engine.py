"""Contracts every download engine implements.

MY-Engine owns these types because the engine abstraction is shared vocabulary
between the service domain and every engine implementation, current and future.
Implementations must stay import free of the service package so the dependency
arrow always points from implementation to contract.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Protocol, runtime_checkable


class TransferStatus(StrEnum):
    """Outcome of a single transfer attempt reported back to the caller."""

    COMPLETED = "completed"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class EngineRequest:
    """One unit of transfer work handed to an engine."""

    download_id: str
    url: str
    destination: Path
    format_option: str | None = field(default=None)


@dataclass(frozen=True, slots=True)
class ProgressReport:
    """Progress snapshot emitted while bytes move."""

    received_bytes: int
    total_bytes: int | None


@dataclass(frozen=True, slots=True)
class EngineResult:
    """Final outcome of a transfer attempt."""

    status: TransferStatus
    received_bytes: int
    total_bytes: int | None
    error: str | None = None
    destination: Path | None = None


@runtime_checkable
class DownloadEngine(Protocol):
    """Behaviour Atlas expects from anything that calls itself an engine."""

    @property
    def name(self) -> str:
        """Stable identifier used for engine selection and persistence."""

    @property
    def available(self) -> bool:
        """True when the engine can actually run on this machine."""

    async def download(
        self,
        request: EngineRequest,
        on_progress: Callable[[ProgressReport], None] | None = None,
    ) -> EngineResult:
        """Transfer the request payload and report the outcome."""
