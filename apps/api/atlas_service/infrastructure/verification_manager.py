"""File verification: checksums and size checks after download completes."""

from __future__ import annotations

import asyncio
import hashlib
from pathlib import Path

from atlas_service.logging_setup import get_logger

CHUNK_SIZE = 65536

logger = get_logger("verification_manager")


class VerificationError(Exception):
    """Raised when a file fails a verification check."""


def sha256_of_file(path: Path) -> str:
    """Compute the SHA-256 hex digest of a file."""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(CHUNK_SIZE), b""):
            h.update(chunk)
    return h.hexdigest()


def md5_of_file(path: Path) -> str:
    """Compute the MD5 hex digest of a file."""
    h = hashlib.md5()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(CHUNK_SIZE), b""):
            h.update(chunk)
    return h.hexdigest()


class VerificationManager:
    """Verifies downloaded files against checksums and expected sizes."""

    def verify(
        self,
        path: Path,
        expected_sha256: str | None = None,
        expected_md5: str | None = None,
        expected_size: int | None = None,
    ) -> None:
        """Verify a file and raise VerificationError on the first failure.

        Call order: existence check, size check, MD5, SHA-256.
        """
        if not path.exists():
            raise VerificationError(f"file not found after download: {path}")

        actual_size = path.stat().st_size

        if actual_size == 0:
            raise VerificationError(f"downloaded file is empty: {path}")

        if expected_size is not None and actual_size != expected_size:
            raise VerificationError(
                f"size mismatch: expected {expected_size} bytes, got {actual_size}"
            )

        if expected_md5 is not None:
            actual_md5 = md5_of_file(path)
            if actual_md5.lower() != expected_md5.lower():
                raise VerificationError(
                    f"MD5 mismatch: expected {expected_md5}, got {actual_md5}"
                )

        if expected_sha256 is not None:
            actual_sha256 = sha256_of_file(path)
            if actual_sha256.lower() != expected_sha256.lower():
                raise VerificationError(
                    f"SHA-256 mismatch: expected {expected_sha256}, got {actual_sha256}"
                )

        logger.debug("verified %s (%d bytes)", path.name, actual_size)

    async def verify_async(
        self,
        path: Path,
        expected_sha256: str | None = None,
        expected_md5: str | None = None,
        expected_size: int | None = None,
    ) -> None:
        """Async wrapper around verify() that runs in a thread pool.

        Use this from async contexts so the event loop is not blocked by
        file I/O during checksum computation.
        """
        await asyncio.to_thread(
            self.verify,
            path,
            expected_sha256,
            expected_md5,
            expected_size,
        )

    def is_partial(self, path: Path, expected_size: int) -> bool:
        """Return True when the file exists but is smaller than expected."""
        if not path.exists():
            return False
        return path.stat().st_size < expected_size
