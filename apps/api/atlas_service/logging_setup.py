"""Logging configuration for the service and its libraries."""

from __future__ import annotations

import json
import logging
import os
import threading
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path

LOG_FILE_NAME = "atlas-service.log"
BACKUP_COUNT = 5
FORMAT = "%(asctime)s %(levelname)s %(name)s [trace=%(trace_id)s] %(message)s"

# Uvicorn logger names that must be routed to the file handler.
UVICORN_LOGGER_NAMES = (
    "uvicorn",
    "uvicorn.error",
    "uvicorn.access",
)

_local = threading.local()


def set_trace_context(trace_id: str) -> None:
    """Store trace_id in thread-local storage for log injection."""
    _local.trace_id = trace_id


class TraceContextFilter(logging.Filter):
    """Injects trace_id from thread-local storage into every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.trace_id = getattr(_local, "trace_id", "")  # type: ignore[attr-defined]
        return True


class DownloadContextFilter(logging.Filter):
    """Injects download_id and job_id into log records that carry them as extra kwargs."""

    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "download_id"):
            record.download_id = ""  # type: ignore[attr-defined]
        if not hasattr(record, "job_id"):
            record.job_id = ""  # type: ignore[attr-defined]
        return True


class JSONFormatter(logging.Formatter):
    """Formats log records as newline-delimited JSON for structured log pipelines.

    Each line contains: timestamp (ISO-8601), level, logger, message,
    trace_id, download_id, and job_id.
    """

    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "timestamp": self.formatTime(record, "%Y-%m-%dT%H:%M:%S.%f+00:00"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "trace_id": getattr(record, "trace_id", ""),
            "download_id": getattr(record, "download_id", ""),
            "job_id": getattr(record, "job_id", ""),
        }
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry, ensure_ascii=False)


def configure_logging(log_directory: Path, level: str) -> None:
    """Route Atlas and uvicorn logs to a daily rotating file only.

    When the environment variable ``ATLAS_LOG_JSON=1`` is set, each log line
    is emitted as a JSON object; otherwise the human-readable FORMAT string
    is used.

    The console window is absent in the packaged executable, so all output
    goes to the rotating file. The file rotates at midnight, keeping the
    last 5 log files.
    """
    resolved = level.upper()
    if resolved not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
        resolved = "INFO"

    use_json = os.environ.get("ATLAS_LOG_JSON") == "1"
    if use_json:
        formatter: logging.Formatter = JSONFormatter()
    else:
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
    file_handler.addFilter(TraceContextFilter())

    atlas_logger = logging.getLogger("atlas")
    atlas_logger.setLevel(resolved)
    for handler in list(atlas_logger.handlers):
        atlas_logger.removeHandler(handler)
        handler.close()
    atlas_logger.addHandler(file_handler)
    atlas_logger.propagate = False

    # Route uvicorn loggers to the same file handler so their output
    # reaches the log file even when there is no console window.
    for name in UVICORN_LOGGER_NAMES:
        uv_logger = logging.getLogger(name)
        uv_logger.setLevel(resolved)
        for handler in list(uv_logger.handlers):
            uv_logger.removeHandler(handler)
            handler.close()
        uv_logger.addHandler(file_handler)
        uv_logger.propagate = False


def get_logger(name: str) -> logging.Logger:
    """Return a child logger under the Atlas namespace."""
    return logging.getLogger("atlas").getChild(name)


def log_with_download(
    logger: logging.Logger,
    level: int,
    msg: str,
    *args: object,
    download_id: str = "",
    job_id: str = "",
) -> None:
    """Emit a log message carrying download_id and job_id in the extra context."""
    extra = {"download_id": download_id, "job_id": job_id}
    logger.log(level, msg, *args, extra=extra)
