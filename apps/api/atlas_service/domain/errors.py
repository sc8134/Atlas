"""Domain level error types surfaced through the API layer."""

from __future__ import annotations


class DomainError(RuntimeError):
    """Base class for domain failures with a user presentable message."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class DownloadNotFoundError(DomainError):
    """A download identifier is unknown to the repository."""

    def __init__(self, download_id: str) -> None:
        super().__init__(f"download '{download_id}' does not exist")
        self.download_id = download_id


class DownloadStateError(DomainError):
    """A requested lifecycle change does not fit the current status."""


class SettingsError(DomainError):
    """Persisted settings could not be applied."""


class DiskSpaceError(DomainError):
    """Insufficient disk space to start a download."""
