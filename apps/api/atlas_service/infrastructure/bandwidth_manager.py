"""Token bucket rate limiter and bandwidth metrics collection."""

from __future__ import annotations

import asyncio
import time
from collections import defaultdict


class TokenBucket:
    """Thread-safe token bucket for a single rate limit."""

    def __init__(self, rate_bytes_per_second: float) -> None:
        self._rate = rate_bytes_per_second
        self._tokens = rate_bytes_per_second
        self._last_refill = time.monotonic()
        self._lock = asyncio.Lock()

    @property
    def rate(self) -> float:
        return self._rate

    def update_rate(self, rate_bytes_per_second: float) -> None:
        self._rate = rate_bytes_per_second
        if rate_bytes_per_second > 0:
            self._tokens = min(self._tokens, rate_bytes_per_second)

    def _refill(self) -> None:
        now = time.monotonic()
        elapsed = now - self._last_refill
        if self._rate > 0:
            self._tokens = min(self._rate, self._tokens + elapsed * self._rate)
        self._last_refill = now

    async def consume(self, bytes_wanted: int) -> None:
        """Block until enough tokens are available, then consume them."""
        if self._rate <= 0:
            return
        async with self._lock:
            self._refill()
            while self._tokens < bytes_wanted:
                deficit = bytes_wanted - self._tokens
                sleep_for = deficit / self._rate
                await asyncio.sleep(sleep_for)
                self._refill()
            self._tokens -= bytes_wanted


class BandwidthManager:
    """Global and per-download speed limits with usage metrics."""

    def __init__(
        self,
        global_limit_bytes: int = 0,
        per_download_limit_bytes: int = 0,
    ) -> None:
        self._global_limit = global_limit_bytes
        self._per_download_limit = per_download_limit_bytes
        self._global_bucket: TokenBucket | None = (
            TokenBucket(float(global_limit_bytes)) if global_limit_bytes > 0 else None
        )
        self._per_buckets: dict[str, TokenBucket] = {}
        self._speed_samples: dict[str, list[tuple[float, int]]] = defaultdict(list)
        self._lock = asyncio.Lock()

    def update_limits(
        self,
        global_limit_bytes: int,
        per_download_limit_bytes: int,
    ) -> None:
        """Replace the active limits without restarting downloads."""
        self._global_limit = global_limit_bytes
        self._per_download_limit = per_download_limit_bytes
        if global_limit_bytes > 0:
            if self._global_bucket is None:
                self._global_bucket = TokenBucket(float(global_limit_bytes))
            else:
                self._global_bucket.update_rate(float(global_limit_bytes))
        else:
            self._global_bucket = None
        for bucket in self._per_buckets.values():
            bucket.update_rate(float(per_download_limit_bytes))

    async def throttle(self, download_id: str, chunk_size: int) -> None:
        """Consume bandwidth quota for a chunk. Blocks if limits are active."""
        if self._global_bucket is not None:
            await self._global_bucket.consume(chunk_size)
        per_bucket = self._per_buckets.get(download_id)
        if per_bucket is not None:
            await per_bucket.consume(chunk_size)

    def register_download(self, download_id: str) -> None:
        """Create a per-download bucket when limits are active."""
        if self._per_download_limit > 0:
            self._per_buckets[download_id] = TokenBucket(float(self._per_download_limit))

    def remove_download(self, download_id: str) -> None:
        """Remove the per-download bucket after a transfer ends."""
        self._per_buckets.pop(download_id, None)

    def record_sample(self, download_id: str, bytes_transferred: int) -> None:
        """Record a bytes-transferred sample for speed calculations."""
        self._speed_samples[download_id].append((time.monotonic(), bytes_transferred))
        samples = self._speed_samples[download_id]
        if len(samples) > 120:
            self._speed_samples[download_id] = samples[-120:]

    def current_speed(self, download_id: str) -> float:
        """Calculate bytes/sec over the last 5 seconds of samples."""
        samples = self._speed_samples.get(download_id, [])
        if not samples:
            return 0.0
        now = time.monotonic()
        window = [(ts, bs) for ts, bs in samples if now - ts <= 5.0]
        if len(window) < 2:
            return 0.0
        total_bytes = sum(bs for _, bs in window)
        elapsed = window[-1][0] - window[0][0]
        return total_bytes / elapsed if elapsed > 0 else 0.0

    def metrics_for(self, download_id: str) -> dict[str, float]:
        """Return peak, average, and total metrics for a download."""
        samples = self._speed_samples.get(download_id, [])
        if not samples:
            return {"peak": 0.0, "average": 0.0, "total_seconds": 0.0}
        total_bytes = sum(bs for _, bs in samples)
        elapsed = samples[-1][0] - samples[0][0]
        average = total_bytes / elapsed if elapsed > 0 else 0.0
        window_size = 5
        peak = 0.0
        for i in range(len(samples)):
            window = [
                bs
                for ts, bs in samples[max(0, i - window_size) : i + 1]
                if samples[i][0] - ts <= window_size
            ]
            speed = sum(window) / window_size
            if speed > peak:
                peak = speed
        return {"peak": peak, "average": average, "total_seconds": elapsed}
