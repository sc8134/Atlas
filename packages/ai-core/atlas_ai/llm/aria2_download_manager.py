"""Aria2cDownloadManager: background model download via aria2c with resume support.

Wraps aria2c subprocess to download the GGUF model file with full resume
support (--continue=true), parsing real-time progress from aria2c output.

States:  not_started -> downloading -> ready
                                    -> error
         not_started (if model already present -> ready on init)
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
import subprocess
import threading
import time
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

logger = logging.getLogger(__name__)

# Matches lines like:
#   [#abc123 1.5MiB/2.3GiB(65%) CN:1 DL:3.2MiB ETA:12m3s]
_ARIA2_PROGRESS_RE = re.compile(
    r"\[#\w+\s+"
    r"(?P<dl_size>[\d.]+(?:Ki?B|Mi?B|Gi?B|B))"
    r"/"
    r"(?P<total_size>[\d.]+(?:Ki?B|Mi?B|Gi?B|B))"
    r"\((?P<pct>\d+)%\)"
    r".*?"
    r"DL:(?P<speed>[\d.]+(?:Ki?B|Mi?B|Gi?B|B))"
    r"(?:\s+ETA:(?P<eta>[\dms]+))?"
    r"\]",
    re.IGNORECASE,
)

# Simple size unit multipliers to bytes
_UNIT_BYTES: dict[str, float] = {
    "b": 1,
    "kib": 1024,
    "kb": 1000,
    "mib": 1024**2,
    "mb": 1000**2,
    "gib": 1024**3,
    "gb": 1000**3,
}


def _parse_size_mb(text: str) -> float:
    """Parse a size string like '1.5MiB' into megabytes."""
    m = re.match(r"^([\d.]+)(Ki?B|Mi?B|Gi?B|B)$", text, re.IGNORECASE)
    if not m:
        return 0.0
    value = float(m.group(1))
    unit = m.group(2).lower()
    return value * _UNIT_BYTES.get(unit, 1) / (1000**2)


def _parse_eta_seconds(text: str | None) -> int:
    """Parse aria2c ETA like '12m3s', '45s', '2h3m' into seconds."""
    if not text:
        return 0
    total = 0
    for m in re.finditer(r"(\d+)([hms])", text):
        v = int(m.group(1))
        u = m.group(2)
        if u == "h":
            total += v * 3600
        elif u == "m":
            total += v * 60
        else:
            total += v
    return total


class DownloadState(StrEnum):
    NOT_STARTED = "not_started"
    DOWNLOADING = "downloading"
    READY = "ready"
    ERROR = "error"


@dataclass
class DownloadProgress:
    state: DownloadState = DownloadState.NOT_STARTED
    progress_pct: float = 0.0
    downloaded_mb: float = 0.0
    total_mb: float = 0.0
    speed_mbps: float = 0.0
    eta_seconds: int = 0
    error_message: str | None = None


class Aria2cDownloadManager:
    """Downloads a model file using aria2c with --continue=true.

    Thread-safe. Designed to be shared between asyncio event-loop callers
    and the background download thread.
    """

    def __init__(
        self,
        model_path: Path,
        download_url: str,
        aria2c_path: Path,
    ) -> None:
        self._model_path = model_path
        self._download_url = download_url
        self._aria2c_path = aria2c_path
        self._lock = threading.Lock()
        self._progress = DownloadProgress()

        model_path.parent.mkdir(parents=True, exist_ok=True)

        if model_path.exists():
            with self._lock:
                self._progress.state = DownloadState.READY
                self._progress.progress_pct = 100.0
                try:
                    size_bytes = model_path.stat().st_size
                    mb = size_bytes / (1000**2)
                    self._progress.downloaded_mb = mb
                    self._progress.total_mb = mb
                except OSError:
                    pass

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get_progress(self) -> DownloadProgress:
        """Return a snapshot of current download progress (thread-safe)."""
        with self._lock:
            return DownloadProgress(
                state=self._progress.state,
                progress_pct=self._progress.progress_pct,
                downloaded_mb=self._progress.downloaded_mb,
                total_mb=self._progress.total_mb,
                speed_mbps=self._progress.speed_mbps,
                eta_seconds=self._progress.eta_seconds,
                error_message=self._progress.error_message,
            )

    def is_ready(self) -> bool:
        with self._lock:
            return self._progress.state == DownloadState.READY

    async def ensure_started(self) -> None:
        """Start the download in background if not already started/done."""
        with self._lock:
            state = self._progress.state
        if state in (DownloadState.DOWNLOADING, DownloadState.READY):
            return
        with self._lock:
            # Double-checked locking
            if self._progress.state in (DownloadState.DOWNLOADING, DownloadState.READY):
                return
            self._progress.state = DownloadState.DOWNLOADING
            self._progress.progress_pct = 0.0
            self._progress.error_message = None

        asyncio.create_task(asyncio.to_thread(self._run_download))

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _run_download(self) -> None:
        """Blocking download loop; run via asyncio.to_thread."""
        aria2c = str(self._aria2c_path)
        out_dir = str(self._model_path.parent)
        filename = self._model_path.name

        if not os.path.isfile(aria2c):
            with self._lock:
                self._progress.state = DownloadState.ERROR
                self._progress.error_message = (
                    f"aria2c not found at: {aria2c}"
                )
            logger.error("aria2c not found at %s", aria2c)
            return

        cmd = [
            aria2c,
            "--continue=true",
            "--max-connection-per-server=4",
            "--split=4",
            "--dir=" + out_dir,
            "--out=" + filename,
            "--console-log-level=notice",
            "--summary-interval=1",
        ]

        hf_token = os.environ.get("HUGGINGFACE_TOKEN") or os.environ.get("HF_TOKEN")
        if hf_token:
            cmd.append(f"--header=Authorization: Bearer {hf_token}")
            logger.info("Using Hugging Face token for authenticated download")
        else:
            logger.warning(
                "No HUGGINGFACE_TOKEN or HF_TOKEN env var found. "
                "Download may fail with 401 for gated models."
            )

        cmd.append(self._download_url)

        logger.info("Starting aria2c download: %s", self._download_url)
        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
        except Exception as exc:
            with self._lock:
                self._progress.state = DownloadState.ERROR
                self._progress.error_message = f"Failed to start aria2c: {exc}"
            logger.error("Failed to start aria2c: %s", exc)
            return

        assert proc.stdout is not None
        for line in proc.stdout:
            self._parse_progress_line(line.rstrip())

        proc.wait()

        if proc.returncode == 0 and self._model_path.exists():
            with self._lock:
                self._progress.state = DownloadState.READY
                self._progress.progress_pct = 100.0
                self._progress.speed_mbps = 0.0
                self._progress.eta_seconds = 0
                try:
                    size_bytes = self._model_path.stat().st_size
                    mb = size_bytes / (1000**2)
                    self._progress.downloaded_mb = mb
                    self._progress.total_mb = mb
                except OSError:
                    pass
            logger.info("aria2c download complete: %s", self._model_path)
        else:
            with self._lock:
                if self._progress.state != DownloadState.READY:
                    self._progress.state = DownloadState.ERROR
                    if not self._progress.error_message:
                        self._progress.error_message = (
                            f"aria2c exited with code {proc.returncode}"
                        )
            logger.error(
                "aria2c exited with code %d for %s",
                proc.returncode,
                self._download_url,
            )

    def _parse_progress_line(self, line: str) -> None:
        """Extract progress info from an aria2c console output line."""
        m = _ARIA2_PROGRESS_RE.search(line)
        if not m:
            # Log non-progress lines at debug level for diagnostics
            if line:
                logger.debug("aria2c: %s", line)
            return

        try:
            pct = float(m.group("pct"))
            dl_mb = _parse_size_mb(m.group("dl_size"))
            total_mb = _parse_size_mb(m.group("total_size"))
            speed_mb = _parse_size_mb(m.group("speed"))
            eta = _parse_eta_seconds(m.group("eta"))
            with self._lock:
                self._progress.progress_pct = pct
                self._progress.downloaded_mb = dl_mb
                self._progress.total_mb = total_mb
                self._progress.speed_mbps = speed_mb
                self._progress.eta_seconds = eta
        except (ValueError, AttributeError) as exc:
            logger.debug("Failed to parse aria2c progress line %r: %s", line, exc)
