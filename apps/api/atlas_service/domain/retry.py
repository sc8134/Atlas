"""Retry attempt records stored per download."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(slots=True)
class RetryAttempt:
    """One retry event attached to a download."""

    attempt_id: str
    download_id: str
    attempt_number: int
    error: str
    occurred_at: datetime
