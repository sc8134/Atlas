"""Bandwidth metrics collected per download."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(slots=True)
class BandwidthSample:
    """One point-in-time speed sample for a download."""

    sample_id: str
    download_id: str
    bytes_per_second: float
    sampled_at: datetime


@dataclass(slots=True)
class BandwidthMetrics:
    """Aggregated bandwidth data for a completed or active download."""

    download_id: str
    peak_bytes_per_second: float
    average_bytes_per_second: float
    total_seconds: float
    sample_count: int
    samples: list[BandwidthSample] = field(default_factory=list)
