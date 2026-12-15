"""Plain HTTP transfer engine for direct file links."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import httpx

from my_engine.engine import (
    EngineRequest,
    EngineResult,
    ProgressReport,
    TransferStatus,
)

ClientFactory = Callable[[], Any]


class HttpEngine:
    """Streams a URL to disk over HTTP and resumes nothing, by design.

    Chunked resume support belongs to later MY-Engine phases. This engine owns
    the single connection path: stream, write, rename into place.
    """

    def __init__(self, client_factory: ClientFactory | None = None) -> None:
        self._client_factory = client_factory or self._default_client

    @staticmethod
    def _default_client() -> httpx.AsyncClient:
        return httpx.AsyncClient(follow_redirects=True, timeout=httpx.Timeout(30.0))

    @property
    def name(self) -> str:
        return "http"

    @property
    def available(self) -> bool:
        return True

    async def download(
        self,
        request: EngineRequest,
        on_progress: Callable[[ProgressReport], None] | None = None,
    ) -> EngineResult:
        destination = request.destination
        partial = destination.with_name(f"{destination.name}.part")
        received = 0
        total: int | None = None
        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
            async with self._client_factory() as client:
                async with client.stream("GET", request.url) as response:
                    response.raise_for_status()
                    header = response.headers.get("content-length")
                    if header is not None and header.isdigit():
                        total = int(header)
                    with partial.open("wb") as handle:
                        async for chunk in response.aiter_bytes():
                            handle.write(chunk)
                            received += len(chunk)
                            if on_progress is not None:
                                on_progress(ProgressReport(received, total))
            partial.replace(destination)
        except (httpx.HTTPError, OSError) as error:
            partial.unlink(missing_ok=True)
            return EngineResult(
                status=TransferStatus.FAILED,
                received_bytes=received,
                total_bytes=total,
                error=str(error),
            )
        return EngineResult(
            status=TransferStatus.COMPLETED,
            received_bytes=received,
            total_bytes=total,
        )
