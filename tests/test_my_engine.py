"""Unit coverage for the MY-Engine contracts and both engine adapters."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path

import httpx
import pytest
from my_dl.cli_engine import CommandOutcome, MyDlCliEngine, locate_my_dl
from my_engine.engine import (
    DownloadEngine,
    EngineRequest,
    EngineResult,
    ProgressReport,
    TransferStatus,
)
from my_engine.http_engine import HttpEngine
from my_engine.registry import EngineRegistry, EngineSelectionError


def _installed_stub(tmp_path: Path) -> Path:
    """Placeholder executable file so the adapter resolves a present runtime."""
    executable = tmp_path / "my-dl.exe"
    executable.write_bytes(b"")
    return executable


class _UnavailableEngine:
    """Registered engine used to exercise selection rules only."""

    @property
    def name(self) -> str:
        return "unavailable"

    @property
    def available(self) -> bool:
        return False

    async def download(
        self,
        request: EngineRequest,
        on_progress: Callable[[ProgressReport], None] | None = None,
    ) -> EngineResult:
        raise AssertionError("an unavailable engine must never run")


def test_http_engine_satisfies_the_contract() -> None:
    assert isinstance(HttpEngine(), DownloadEngine)


def test_registry_selects_the_first_available_engine() -> None:
    registry = EngineRegistry()
    registry.register(_UnavailableEngine())
    registry.register(HttpEngine())

    assert registry.select("auto").name == "http"
    assert [name for name, available in registry.describe()] == ["unavailable", "http"]


def test_registry_rejects_unknown_or_unavailable_engines() -> None:
    registry = EngineRegistry()
    registry.register(_UnavailableEngine())

    with pytest.raises(EngineSelectionError):
        registry.select("missing")
    with pytest.raises(EngineSelectionError):
        registry.select("unavailable")


async def test_http_engine_writes_the_payload_to_disk(tmp_path: Path) -> None:
    payload = b"atlas-payload" * 4
    transport = httpx.MockTransport(lambda request: httpx.Response(200, content=payload))
    engine = HttpEngine(
        client_factory=lambda: httpx.AsyncClient(
            transport=transport,
            base_url="http://atlas.test",
        )
    )
    destination = tmp_path / "downloads" / "atlas.bin"
    request = EngineRequest(
        download_id="abc",
        url="http://atlas.test/file.bin",
        destination=destination,
    )
    progress: list[tuple[int, int | None]] = []

    result = await engine.download(
        request,
        lambda report: progress.append((report.received_bytes, report.total_bytes)),
    )

    assert result.status is TransferStatus.COMPLETED
    assert result.received_bytes == len(payload)
    assert destination.read_bytes() == payload
    assert progress and progress[-1][0] == len(payload)


async def test_http_engine_reports_failed_transfers(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="server exploded")

    transport = httpx.MockTransport(handler)
    engine = HttpEngine(
        client_factory=lambda: httpx.AsyncClient(
            transport=transport,
            base_url="http://atlas.test",
        )
    )
    request = EngineRequest(
        download_id="abc",
        url="http://atlas.test/file.bin",
        destination=tmp_path / "atlas.bin",
    )

    result = await engine.download(request)

    assert result.status is TransferStatus.FAILED
    assert result.error is not None


async def test_my_dl_reports_missing_executable(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("my_dl.cli_engine.shutil.which", lambda name: None)
    # Also patch embedded CLI path to simulate a fully missing executable
    monkeypatch.setattr(
        "my_dl.cli_engine._embedded_cli_path",
        lambda: tmp_path / "nonexistent_cli.py",
    )
    engine = MyDlCliEngine(executable=str(tmp_path / "my-dl.exe"))
    request = EngineRequest(
        download_id="id",
        url="http://atlas.test/media",
        destination=tmp_path / "out.bin",
    )

    assert engine.available is False
    assert locate_my_dl(None) is None

    result = await engine.download(request)

    assert result.status is TransferStatus.FAILED
    assert result.error is not None and "MY-DL executable" in result.error


async def test_my_dl_builds_the_documented_command(tmp_path: Path) -> None:
    commands: list[list[str]] = []

    async def runner(command: Sequence[str]) -> CommandOutcome:
        argv = list(command)
        commands.append(argv)
        destination = Path(argv[-1])
        destination.write_bytes(b"mydl")
        return CommandOutcome(return_code=0, output="downloaded")

    executable = _installed_stub(tmp_path)
    engine = MyDlCliEngine(executable=str(executable), runner=runner)
    destination = tmp_path / "out.bin"
    request = EngineRequest(
        download_id="id",
        url="http://atlas.test/media",
        destination=destination,
    )

    result = await engine.download(request)

    assert result.status is TransferStatus.COMPLETED
    assert result.received_bytes == len(b"mydl")
    assert commands == [
        [
            str(executable),
            "download",
            "http://atlas.test/media",
            "--output",
            str(destination),
        ]
    ]


async def test_my_dl_surfaces_command_failures(tmp_path: Path) -> None:
    async def runner(command: Sequence[str]) -> CommandOutcome:
        # exit code 1 means error, exit code 2 means cancelled
        return CommandOutcome(return_code=1, output='{"type":"error","message":"boom"}')

    engine = MyDlCliEngine(executable=str(_installed_stub(tmp_path)), runner=runner)
    request = EngineRequest(
        download_id="id",
        url="http://atlas.test/media",
        destination=tmp_path / "out.bin",
    )

    result = await engine.download(request)

    assert result.status is TransferStatus.FAILED
    assert result.error == "boom"
