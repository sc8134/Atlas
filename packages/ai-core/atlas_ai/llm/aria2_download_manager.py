"""Aria2cDownloadManager: background model download via aria2c with resume support.

Wraps aria2c subprocess to download the GGUF model file with full resume
support (--continue=true), parsing real-time progress from aria2c output.

States:  not_started -> downloading -> ready
                                    -> error
         not_started (if model already present -> ready on init)

Opt-in BitTorrent seeding
-------------------------
When ``enable_bt_seeding`` is True, the completed GGUF file is also seeded
over BitTorrent so other Atlas users can pull it from peers.  Hugging Face
publishes no public torrent for these GGUF files, so Atlas builds a minimal
single-file ``<model>.torrent`` itself (bencode writer + SHA-1 piece hashes)
and seeds it DHT-only with ``--enable-dht=true --bt-seed-unverified=true``.
Full tracker-based seeding would additionally require announce access to a
public tracker; the DHT-only seed deliberately avoids announcing to any
third-party tracker.  Seeding failures are logged and never propagate: the
download path stays usable even when aria2c seeding is unavailable.

Seeding lifetime is explicit: aria2c runs with ``--seed-ratio=0.0`` so the
seeder keeps serving until the user turns the toggle off (``stop_seeding``)
or the service exits, instead of exiting after aria2c's default ratio of
one uploaded copy.  A stored ``.torrent`` is only reused while its recorded
file length still matches the model on disk (a torrent hashed from an
interrupted partial download is rebuilt); seeding is skipped entirely while
an aria2 ``.aria2`` control file exists, because the model is still partial.
"""

from __future__ import annotations

import asyncio
import atexit
import hashlib
import logging
import os
import re
import subprocess
import threading
from dataclasses import dataclass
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


# Piece size used for the generated model torrent; matches the common
# single-file torrent convention of 256 KiB pieces.
_TORRENT_PIECE_LENGTH = 256 * 1024


def _bencode(value: object) -> bytes:
    """Encode ints, strs, bytes, lists and dicts in bencode form.

    Minimal encoder for the torrent files Atlas generates locally; enough for
    the single-file metainfo dictionaries written by ``_write_minimal_torrent``.
    """
    if isinstance(value, bool):
        raise TypeError("bencode has no boolean type")
    if isinstance(value, int):
        return b"i%de" % value
    if isinstance(value, str):
        return _bencode(value.encode("utf-8"))
    if isinstance(value, bytes):
        return b"%d:%s" % (len(value), value)
    if isinstance(value, list):
        return b"l" + b"".join(_bencode(item) for item in value) + b"e"
    if isinstance(value, dict):
        body = b""
        sort_key = lambda k: k if isinstance(k, bytes) else str(k).encode()  # noqa: E731
        for key in sorted(value.keys(), key=sort_key):
            body += _bencode(key) + _bencode(value[key])
        return b"d" + body + b"e"
    raise TypeError(f"unsupported bencode type: {type(value)!r}")


def _write_minimal_torrent(model_path: Path) -> tuple[Path, str]:
    """Build a trackerless single-file torrent for the downloaded model.

    Returns the torrent path plus its 40-char hex info hash, which callers use
    to log a magnet link.  ``aria2c`` cannot create metainfo itself
    (``--bt-hash-check-seed`` only re-verifies existing torrents), so Atlas
    hashes the file into SHA-1 pieces and bencodes the ``info`` dictionary
    directly.  The torrent intentionally carries no ``announce`` field: the
    seed is DHT-only and never registers with a third-party tracker.
    """
    pieces = bytearray()
    with model_path.open("rb") as handle:
        while chunk := handle.read(_TORRENT_PIECE_LENGTH):
            pieces.extend(hashlib.sha1(chunk).digest())

    info: dict[bytes, object] = {
        b"length": model_path.stat().st_size,
        b"name": model_path.name,
        b"piece length": _TORRENT_PIECE_LENGTH,
        b"pieces": bytes(pieces),
    }
    info_hash = hashlib.sha1(_bencode(info)).hexdigest()

    torrent_path = model_path.with_name(model_path.name + ".torrent")
    torrent_path.write_bytes(_bencode({b"info": info}))
    torrent_path.with_name(torrent_path.name + ".infohash").write_text(
        info_hash, encoding="ascii"
    )
    # Sidecar recording the model size the torrent was hashed from, so a
    # later run can detect a stale torrent (e.g. built from a partial file)
    # without re-reading or re-hashing the multi-gigabyte model.
    torrent_path.with_name(torrent_path.name + ".size").write_text(
        str(model_path.stat().st_size), encoding="ascii"
    )
    return torrent_path, info_hash


def _magnet_link(info_hash: str, name: str) -> str:
    """Magnet URI for a trackerless (DHT-only) swarm."""
    return f"magnet:?xt=urn:btih:{info_hash}&dn={name}"


def _aria2_control_path(model_path: Path) -> Path:
    """aria2 control file for the model; present only while a run is partial."""
    return model_path.with_name(model_path.name + ".aria2")


def _terminate_seed_process(proc: subprocess.Popen[bytes]) -> None:
    """Stop one seeding process; terminate first, kill when it ignores that."""
    try:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
    except Exception as exc:  # pragma: no cover - teardown is best effort
        logger.warning("BitTorrent seeding process teardown failed: %s", exc)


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
        enable_bt_seeding: bool = False,
    ) -> None:
        self._model_path = model_path
        self._download_url = download_url
        self._aria2c_path = aria2c_path
        self._enable_bt_seeding = enable_bt_seeding
        self._seed_process: subprocess.Popen[bytes] | None = None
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
            # Opt-in seeding also covers models that were downloaded on an
            # earlier run, so existing installs can join the swarm.
            self._spawn_seeding_thread()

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
    # BitTorrent seeding (opt-in)
    # ------------------------------------------------------------------

    def start_seeding(self) -> bool:
        """Seed the downloaded model via aria2c; never raises.

        Runs aria2c as a detached background process so seeding never blocks
        the app.  Returns True only when a seeding process was started.
        """
        if not self._enable_bt_seeding:
            return False
        with self._lock:
            running = self._seed_process is not None and self._seed_process.poll() is None
        if running:
            return True

        # An aria2 control file means the model on disk is still a partial
        # download; seeding it would announce a hash for wrong-length data.
        if _aria2_control_path(self._model_path).exists():
            logger.debug(
                "BitTorrent seeding deferred: %s still has an aria2 control file",
                self._model_path.name,
            )
            return False

        aria2c = str(self._aria2c_path)
        if not os.path.isfile(aria2c):
            logger.warning(
                "BitTorrent seeding skipped: aria2c not found at %s", aria2c
            )
            return False
        if not self._model_path.is_file():
            return False

        try:
            torrent_path, info_hash = self._ensure_torrent()
        except Exception as exc:
            logger.warning("BitTorrent seeding skipped: torrent build failed: %s", exc)
            return False
        if torrent_path is None:
            return False

        cmd = [
            aria2c,
            # Seed the already downloaded file without re-hashing 2.3 GB.
            "--bt-seed-unverified=true",
            # Trackerless swarm discovery; no third-party tracker is used.
            "--enable-dht=true",
            # Seed indefinitely: the user's toggle (stop_seeding) and service
            # exit bound the seeder, not aria2c's default one-copy ratio.
            "--seed-ratio=0.0",
            "--dir=" + str(self._model_path.parent),
            "--console-log-level=warn",
            "--summary-interval=0",
            str(torrent_path),
        ]

        popen_kwargs: dict[str, object] = {
            "stdout": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL,
            "stdin": subprocess.DEVNULL,
        }
        if os.name == "nt":
            popen_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

        try:
            proc = subprocess.Popen(cmd, **popen_kwargs)  # type: ignore[arg-type]
        except Exception as exc:
            logger.warning("BitTorrent seeding failed to start: %s", exc)
            return False

        self._seed_process = proc
        # Stop seeding with the service process instead of leaking a seeder
        # that outlives Atlas after a quit; terminate then kill if needed.
        atexit.register(_terminate_seed_process, proc)

        if info_hash:
            logger.info(
                "BitTorrent seeding started for %s (DHT-only, magnet: %s)",
                self._model_path.name,
                _magnet_link(info_hash, self._model_path.name),
            )
        else:
            logger.info("BitTorrent seeding started for %s", self._model_path.name)
        return True

    def set_seeding_enabled(self, enabled: bool) -> None:
        """Update the opt-in flag at runtime (Settings toggle changes)."""
        self._enable_bt_seeding = enabled

    def stop_seeding(self) -> None:
        """Stop the running seeder so the opt-out takes effect immediately.

        Also disables further automatic seeding triggers until the toggle is
        turned back on.  Never raises.
        """
        self._enable_bt_seeding = False
        with self._lock:
            proc = self._seed_process
            self._seed_process = None
        if proc is None:
            return
        _terminate_seed_process(proc)
        logger.info("BitTorrent seeding stopped for %s", self._model_path.name)

    def is_seeding(self) -> bool:
        """Whether a seeding process is currently running."""
        with self._lock:
            return self._seed_process is not None and self._seed_process.poll() is None

    def magnet_link(self) -> str | None:
        """Magnet URI of the generated swarm, when a torrent already exists.

        Reads only the ``.infohash`` sidecar, so surfacing the magnet to the
        settings/status API never re-hashes the model.  Never raises.
        """
        torrent_path = self._model_path.with_name(self._model_path.name + ".torrent")
        infohash_path = torrent_path.with_name(torrent_path.name + ".infohash")
        try:
            if not torrent_path.is_file() or not infohash_path.is_file():
                return None
            stored = infohash_path.read_text(encoding="ascii").strip()
        except OSError:
            return None
        if not stored:
            return None
        return _magnet_link(stored, self._model_path.name)

    def _ensure_torrent(self) -> tuple[Path | None, str | None]:
        """Return the torrent path + info hash, building the file when absent.

        A stored torrent is reused only while its recorded model length still
        matches the file on disk; otherwise it was hashed from a different
        (typically partial) download and is rebuilt.
        """
        torrent_path = self._model_path.with_name(self._model_path.name + ".torrent")
        if torrent_path.is_file():
            infohash_path = torrent_path.with_name(torrent_path.name + ".infohash")
            size_path = torrent_path.with_name(torrent_path.name + ".size")
            stored = (
                infohash_path.read_text(encoding="ascii").strip()
                if infohash_path.is_file()
                else ""
            )
            torrent_size: int | None = None
            model_size: int | None = None
            try:
                torrent_size = (
                    int(size_path.read_text(encoding="ascii").strip())
                    if size_path.is_file()
                    else None
                )
                model_size = self._model_path.stat().st_size
            except (OSError, ValueError):
                torrent_size = None
            if (
                torrent_size is not None
                and model_size is not None
                and torrent_size == model_size
                and stored
            ):
                return torrent_path, stored
            logger.info(
                "Rebuilding stale BitTorrent torrent for %s", self._model_path.name
            )
        built_path, info_hash = _write_minimal_torrent(self._model_path)
        return built_path, info_hash

    def _spawn_seeding_thread(self) -> None:
        """Kick seeding off the caller's thread; failures only log warnings."""
        if not self._enable_bt_seeding:
            return
        thread = threading.Thread(target=self.start_seeding, daemon=True)
        thread.start()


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
            # Opt-in: share the finished file back over BitTorrent.
            try:
                self.start_seeding()
            except Exception as exc:  # pragma: no cover - defensive
                logger.warning("BitTorrent seeding failed after download: %s", exc)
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
