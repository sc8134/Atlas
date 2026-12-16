"""Logging configuration for the service and its libraries."""

from __future__ import annotations

import logging
import sys
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path

LOG_FILE_NAME = "atlas-service.log"
BACKUP_COUNT = 5
FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"


class DownloadContextFilter(logging.Filter):
    """Injects download_id into log records that carry it as an extra kwarg."""

    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "download_id"):
            record.download_id = ""  # type: ignore[attr-defined]
        return True


def configure_logging(log_directory: Path, level: str) -> None:
    """Route Atlas logs to a daily rotating file and to standard error.

    The file rotates at midnight, keeping the last 5 log files.
    """
    resolved = level.upper()
    if resolved not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
        resolved = "INFO"
    logger = logging.getLogger("atlas")
    logger.setLevel(resolved)
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
    formatter = logging.Formatter(FORMAT)
    file_handler = TimedRotatingFileHandler(
        log_directory / LOG_FILE_NAME,
        when="midnight",
        backupCount=BACKUP_COUNT,
        encoding="utf-8",
        utc=True,
    )
    file_handler.setFormatter(formatter)
    file_handler.addFilter(DownloadContextFilter())
    stream_handler = logging.StreamHandler(sys.stderr)
    stream_handler.setFormatter(formatter)
    stream_handler.addFilter(DownloadContextFilter())
    logger.addHandler(file_handler)
    logger.addHandler(stream_handler)


def get_logger(name: str) -> logging.Logger:
    """Return a child logger under the Atlas namespace."""
    return logging.getLogger("atlas").getChild(name)


def log_with_download(
    logger: logging.Logger,
    level: int,
    msg: str,
    *args: object,
    download_id: str = "",
) -> None:
    """Emit a log message carrying download_id in the extra context."""
    extra = {"download_id": download_id}
    logger.log(level, msg, *args, extra=extra)
