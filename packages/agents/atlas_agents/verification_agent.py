"""Verification agent: checksums, size checks, and magic-byte format validation.

Automatically runs on event.download.completed. Also accepts explicit
command.verification.verify commands.

Topic ownership:
  Consumes: event.download.completed, command.verification.verify
  Publishes: event.verification.completed, event.verification.failed

Results are stored in SQLite via the VerificationResultRow ORM model.
"""

from __future__ import annotations

import asyncio
import hashlib
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from atlas_agents.base import AgentHealth, BaseAgent
from atlas_agents.bus.envelope import MessageEnvelope
from atlas_agents.bus.topics import Topics

if TYPE_CHECKING:
    from atlas_agents.bus.message_bus import MessageBus

# Magic bytes for common formats (offset 0 unless noted)
MAGIC_SIGNATURES: dict[str, list[bytes]] = {
    "mp4": [b"\x00\x00\x00\x18ftyp", b"\x00\x00\x00\x1cftyp", b"\x00\x00\x00\x20ftyp"],
    "mp3": [b"\xff\xfb", b"\xff\xf3", b"\xff\xf2", b"ID3"],
    "zip": [b"PK\x03\x04"],
    "pdf": [b"%PDF"],
    "png": [b"\x89PNG\r\n\x1a\n"],
    "jpg": [b"\xff\xd8\xff"],
    "mkv": [b"\x1a\x45\xdf\xa3"],
    "webm": [b"\x1a\x45\xdf\xa3"],
    "flac": [b"fLaC"],
    "ogg": [b"OggS"],
    "gz": [b"\x1f\x8b"],
    "bz2": [b"BZh"],
    "7z": [b"7z\xbc\xaf\x27\x1c"],
    "rar": [b"Rar!\x1a\x07"],
    "exe": [b"MZ"],
}

READ_CHUNK = 65536


@dataclass(slots=True)
class VerificationResult:
    """Outcome of a file verification run.

    Attributes:
        passed: True when all checks passed.
        sha256: Computed SHA-256 hex digest.
        md5: Computed MD5 hex digest.
        file_size: Measured file size in bytes.
        format_detected: Format identified from magic bytes, or None.
        error: Error message if verification failed, otherwise None.
    """

    passed: bool
    sha256: str
    md5: str
    file_size: int
    format_detected: str | None
    error: str | None


class VerificationAgent(BaseAgent):
    """Agent that verifies completed downloads for integrity and format."""

    def __init__(self, bus: MessageBus, session_factory: Any) -> None:
        super().__init__(name="verification", description="File integrity and format verification")
        self._bus = bus
        self._attach_bus(bus)
        self._session_factory = session_factory
        self._processed_ids: set[str] = set()

    async def start(self) -> None:
        self._bus.subscribe(Topics.EVT_DOWNLOAD_COMPLETED, self._handle_download_completed)
        self._bus.subscribe(Topics.CMD_VERIFICATION_VERIFY, self._handle_verify_command)
        self._logger.info("verification agent started")

    async def stop(self) -> None:
        self._bus.unsubscribe(Topics.EVT_DOWNLOAD_COMPLETED, self._handle_download_completed)
        self._bus.unsubscribe(Topics.CMD_VERIFICATION_VERIFY, self._handle_verify_command)
        self._logger.info("verification agent stopped")

    async def health_check(self) -> AgentHealth:
        return self._healthy()

    def capabilities(self) -> list[str]:
        return [
            Topics.EVT_DOWNLOAD_COMPLETED,
            Topics.CMD_VERIFICATION_VERIFY,
            Topics.EVT_VERIFICATION_COMPLETED,
            Topics.EVT_VERIFICATION_FAILED,
        ]

    async def _handle_download_completed(self, envelope: MessageEnvelope) -> None:
        self._check_envelope_version(envelope)
        self._record_processed()
        download_id = str(envelope.payload.get("download_id", ""))
        destination = str(envelope.payload.get("destination", ""))
        correlation_id = envelope.correlation_id
        if not destination:
            return
        # Idempotency: skip duplicate events for the same (download_id, destination).
        idempotency_key = download_id + ":" + destination
        if idempotency_key in self._processed_ids:
            self._logger.debug(
                "skipping duplicate download.completed for %s", idempotency_key
            )
            return
        self._processed_ids.add(idempotency_key)
        await self._run_verification(
            file_path=destination,
            download_id=download_id,
            correlation_id=correlation_id,
            expected_sha256=None,
            expected_md5=None,
            expected_size=None,
        )

    async def _handle_verify_command(self, envelope: MessageEnvelope) -> None:
        self._check_envelope_version(envelope)
        self._record_processed()
        payload = envelope.payload
        await self._run_verification(
            file_path=str(payload.get("file_path", "")),
            download_id=str(payload.get("download_id", "")),
            correlation_id=envelope.correlation_id,
            expected_sha256=payload.get("expected_sha256"),
            expected_md5=payload.get("expected_md5"),
            expected_size=payload.get("expected_size"),
        )

    async def _run_verification(
        self,
        file_path: str,
        download_id: str,
        correlation_id: str,
        expected_sha256: Any,
        expected_md5: Any,
        expected_size: Any,
    ) -> None:
        if not file_path:
            return

        await self._emit_task_started("verify", correlation_id)
        t0 = time.monotonic()

        result = await asyncio.to_thread(
            self._verify_file,
            file_path,
            expected_sha256,
            expected_md5,
            expected_size,
        )

        duration = time.monotonic() - t0
        self._record_duration(duration)

        if result.passed:
            await self._emit_task_completed("verify", correlation_id, duration)
        else:
            self._record_error()
            await self._emit_task_failed("verify", correlation_id, result.error or "unknown")

        # Persist to SQLite
        try:
            await asyncio.to_thread(self._persist_result, download_id, file_path, result)
        except Exception as exc:
            self._logger.warning("could not persist verification result: %s", exc)

        topic = (
            Topics.EVT_VERIFICATION_COMPLETED if result.passed
            else Topics.EVT_VERIFICATION_FAILED
        )
        await self._bus.publish(
            topic,
            {
                "download_id": download_id,
                "file_path": file_path,
                "passed": result.passed,
                "sha256": result.sha256,
                "md5": result.md5,
                "file_size": result.file_size,
                "format_detected": result.format_detected,
                "error": result.error,
                "correlation_id": correlation_id,
                "timestamp": datetime.now(tz=UTC).isoformat(),
            },
            source_agent=self.name,
            correlation_id=correlation_id,
        )

    def _verify_file(
        self,
        file_path: str,
        expected_sha256: Any,
        expected_md5: Any,
        expected_size: Any,
    ) -> VerificationResult:
        path = Path(file_path)
        if not path.is_file():
            return VerificationResult(
                passed=False, sha256="", md5="", file_size=0,
                format_detected=None, error=f"file not found: {file_path}"
            )

        sha256_h = hashlib.sha256()
        md5_h = hashlib.md5()
        file_size = 0
        first_bytes = b""

        try:
            with path.open("rb") as fh:
                chunk = fh.read(READ_CHUNK)
                if chunk:
                    first_bytes = chunk[:32]
                while chunk:
                    sha256_h.update(chunk)
                    md5_h.update(chunk)
                    file_size += len(chunk)
                    chunk = fh.read(READ_CHUNK)
        except OSError as exc:
            return VerificationResult(
                passed=False, sha256="", md5="", file_size=0,
                format_detected=None, error=str(exc)
            )

        sha256 = sha256_h.hexdigest()
        md5 = md5_h.hexdigest()
        fmt = self._detect_format(first_bytes)
        errors: list[str] = []

        if expected_sha256 and sha256 != str(expected_sha256):
            errors.append(f"SHA-256 mismatch: expected {expected_sha256}, got {sha256}")
        if expected_md5 and md5 != str(expected_md5):
            errors.append(f"MD5 mismatch: expected {expected_md5}, got {md5}")
        if expected_size is not None:
            try:
                if file_size != int(expected_size):
                    errors.append(f"size mismatch: expected {expected_size}, got {file_size}")
            except (ValueError, TypeError):
                pass

        if errors:
            return VerificationResult(
                passed=False, sha256=sha256, md5=md5, file_size=file_size,
                format_detected=fmt, error="; ".join(errors)
            )
        return VerificationResult(
            passed=True, sha256=sha256, md5=md5, file_size=file_size,
            format_detected=fmt, error=None
        )

    @staticmethod
    def _detect_format(first_bytes: bytes) -> str | None:
        for fmt, signatures in MAGIC_SIGNATURES.items():
            for sig in signatures:
                if first_bytes[:len(sig)] == sig:
                    return fmt
        return None

    def _persist_result(
        self, download_id: str, file_path: str, result: VerificationResult
    ) -> None:
        import uuid  # noqa: PLC0415

        from atlas_service.infrastructure.models import VerificationResultRow  # noqa: PLC0415

        with self._session_factory() as session:
            row = VerificationResultRow(
                id=uuid.uuid4().hex,
                download_id=download_id,
                file_path=file_path,
                passed=result.passed,
                sha256=result.sha256,
                md5=result.md5,
                file_size=result.file_size,
                format_detected=result.format_detected,
                error=result.error,
                checked_at=datetime.now(tz=UTC),
            )
            session.add(row)
            # Keep only the newest results per download so the table cannot
            # grow without bound over years of use.
            from sqlalchemy import select  # noqa: PLC0415

            rows = session.scalars(
                select(VerificationResultRow)
                .where(VerificationResultRow.download_id == download_id)
                .order_by(VerificationResultRow.checked_at.desc())
            ).all()
            for stale in rows[5:]:
                session.delete(stale)
            session.commit()
