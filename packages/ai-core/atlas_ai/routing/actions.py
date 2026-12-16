"""Action types produced by the Atlas AI routing engine.

Each action is a typed dataclass that the API route handler consumes
to drive the download service or other service components.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Literal


class ActionType(StrEnum):
    """All action types the routing engine can produce."""

    START_DOWNLOAD = "StartDownload"
    PAUSE_DOWNLOAD = "PauseDownload"
    RESUME_DOWNLOAD = "ResumeDownload"
    CANCEL_DOWNLOAD = "CancelDownload"
    RETRY_DOWNLOAD = "RetryDownload"
    SEARCH_CONTENT = "SearchContent"
    MEDIA_CONVERT = "MediaConvert"
    SYSTEM_STATUS = "SystemStatus"
    QUEUE_CONTROL = "QueueControl"
    UNKNOWN = "Unknown"
    VALIDATION_ERROR = "ValidationError"


@dataclass
class AtlasAction:
    """Base class for all actions produced by the routing engine."""

    action_type: ActionType
    reply: str = ""
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass
class StartDownloadAction(AtlasAction):
    """Triggers a new download via the download service."""

    action_type: ActionType = ActionType.START_DOWNLOAD
    url: str = ""
    engine_hint: str | None = None
    format: str | None = None
    priority: str = "normal"
    filename: str | None = None
    quality: str | None = None


@dataclass
class PauseDownloadAction(AtlasAction):
    """Requests a pause on an existing download."""

    action_type: ActionType = ActionType.PAUSE_DOWNLOAD
    download_id: str | None = None
    pause_all: bool = False


@dataclass
class ResumeDownloadAction(AtlasAction):
    """Requests resumption of a paused download."""

    action_type: ActionType = ActionType.RESUME_DOWNLOAD
    download_id: str | None = None
    resume_all: bool = False


@dataclass
class CancelDownloadAction(AtlasAction):
    """Cancels one or all downloads."""

    action_type: ActionType = ActionType.CANCEL_DOWNLOAD
    download_id: str | None = None
    cancel_all: bool = False


@dataclass
class RetryDownloadAction(AtlasAction):
    """Retries a failed download."""

    action_type: ActionType = ActionType.RETRY_DOWNLOAD
    download_id: str | None = None


@dataclass
class SearchContentAction(AtlasAction):
    """Requests a content search."""

    action_type: ActionType = ActionType.SEARCH_CONTENT
    query: str = ""


@dataclass
class MediaConvertAction(AtlasAction):
    """Requests media conversion or processing."""

    action_type: ActionType = ActionType.MEDIA_CONVERT
    source_format: str | None = None
    target_format: str | None = None
    operation: str = "convert"


@dataclass
class SystemStatusAction(AtlasAction):
    """Requests a system status or queue overview."""

    action_type: ActionType = ActionType.SYSTEM_STATUS
    scope: Literal["queue", "engines", "settings", "all"] = "all"


@dataclass
class QueueControlAction(AtlasAction):
    """Controls queue-level behavior: speed limits, priority, concurrency."""

    action_type: ActionType = ActionType.QUEUE_CONTROL
    operation: str = ""
    value: str | None = None


@dataclass
class UnknownAction(AtlasAction):
    """Returned when the intent is unknown or confidence is too low."""

    action_type: ActionType = ActionType.UNKNOWN


@dataclass
class ValidationErrorAction(AtlasAction):
    """Returned when required fields for an action are missing or invalid."""

    action_type: ActionType = ActionType.VALIDATION_ERROR
    missing_fields: list[str] = field(default_factory=list)
    validation_message: str = ""
