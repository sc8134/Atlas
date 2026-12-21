"""Retry manager with exponential backoff and jitter."""

from __future__ import annotations

import asyncio
import random
import uuid
from collections import defaultdict
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

from atlas_service.domain.clock import utc_now
from atlas_service.domain.retry import RetryAttempt
from atlas_service.logging_setup import get_logger

T = TypeVar("T")

RETRYABLE_ERROR_PATTERNS: tuple[str, ...] = (
    "connection",
    "timeout",
    "reset",
    "refused",
    "unreachable",
    "temporary",
    "503",
    "504",
    "429",
    "500",
)

logger = get_logger("retry_manager")


def _is_retryable(error: str) -> bool:
    """Return True when the error message describes a retriable condition."""
    lower = error.lower()
    return any(pattern in lower for pattern in RETRYABLE_ERROR_PATTERNS)


def _backoff_seconds(attempt: int, base: float = 1.0, cap: float = 60.0) -> float:
    """Exponential backoff with full jitter."""
    delay = min(cap, base * (2**attempt))
    return random.uniform(0, delay)


class RetryManager:
    """Manages retry attempts for downloads with exponential backoff."""

    def __init__(
        self,
        max_retries: int = 3,
        session_factory: Any | None = None,
    ) -> None:
        self._max_retries = max_retries
        self._session_factory = session_factory
        self._attempt_counts: dict[str, int] = defaultdict(int)
        self._history: dict[str, list[RetryAttempt]] = defaultdict(list)

    def reset(self, download_id: str) -> None:
        """Clear retry state for a download (used on explicit user retry)."""
        self._attempt_counts.pop(download_id, None)
        self._history.pop(download_id, None)

    def should_retry(self, download_id: str, error: str) -> bool:
        """Return True when this failure qualifies for automatic retry."""
        count = self._attempt_counts.get(download_id, 0)
        return count < self._max_retries and _is_retryable(error)

    def record_failure(self, download_id: str, error: str) -> RetryAttempt:
        """Record a failure and increment the attempt counter."""
        count = self._attempt_counts[download_id]
        attempt = RetryAttempt(
            attempt_id=uuid.uuid4().hex,
            download_id=download_id,
            attempt_number=count + 1,
            error=error,
            occurred_at=utc_now(),
        )
        self._history[download_id].append(attempt)
        self._attempt_counts[download_id] = count + 1
        self._persist_attempt(attempt)
        return attempt

    def _persist_attempt(self, attempt: RetryAttempt) -> None:
        """Write the attempt into retry_attempts when persistence is wired."""
        if self._session_factory is None:
            return
        try:
            from atlas_service.infrastructure.models import RetryAttemptRow  # noqa: PLC0415

            with self._session_factory() as session:
                session.add(
                    RetryAttemptRow(
                        id=attempt.attempt_id,
                        download_id=attempt.download_id,
                        attempt_number=attempt.attempt_number,
                        error=attempt.error,
                        occurred_at=attempt.occurred_at,
                    )
                )
                session.commit()
        except Exception as exc:  # pragma: no cover - defensive
            logger.debug("retry attempt persist failed: %s", exc)

    def attempt_number(self, download_id: str) -> int:
        """Current attempt count for a download."""
        return self._attempt_counts.get(download_id, 0)

    def history(self, download_id: str) -> list[RetryAttempt]:
        """All recorded retry attempts for a download."""
        return list(self._history.get(download_id, []))

    async def wait_before_retry(self, download_id: str) -> None:
        """Sleep the appropriate backoff duration before the next attempt."""
        attempt = self._attempt_counts.get(download_id, 1)
        delay = _backoff_seconds(attempt)
        logger.debug("download %s: retry backoff %.2fs", download_id, delay)
        await asyncio.sleep(delay)

    async def with_retry(
        self,
        download_id: str,
        operation: Callable[[], Awaitable[T]],
        on_failure: Callable[[str], None] | None = None,
    ) -> T:
        """Execute an async operation with automatic retry on retryable errors."""
        while True:
            try:
                return await operation()
            except Exception as exc:
                error = str(exc)
                self.record_failure(download_id, error)
                if on_failure is not None:
                    on_failure(error)
                if self.should_retry(download_id, error):
                    logger.info(
                        "download %s: attempt %d failed (%s), retrying",
                        download_id,
                        self.attempt_number(download_id),
                        error[:80],
                    )
                    await self.wait_before_retry(download_id)
                else:
                    raise
