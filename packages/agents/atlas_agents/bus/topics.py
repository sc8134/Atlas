"""Named constants for all message bus topics.

Naming convention:
  command.<domain>.<action>   -- imperative, one primary consumer
  event.<domain>.<fact>       -- something that already happened
  telemetry.<component>.<name> -- metrics / heartbeats
"""

from __future__ import annotations


class Topics:
    """All topic names used by the Atlas agent framework."""

    # --- commands (single primary consumer each) ---
    CMD_DOWNLOAD_START = "command.download.start"
    CMD_DOWNLOAD_PAUSE = "command.download.pause"
    CMD_DOWNLOAD_RESUME = "command.download.resume"
    CMD_DOWNLOAD_CANCEL = "command.download.cancel"
    CMD_DOWNLOAD_RETRY = "command.download.retry"
    CMD_SEARCH_QUERY = "command.search.query"
    CMD_SEARCH_INSPECT = "command.search.inspect"
    CMD_MEDIA_CONVERT = "command.media.convert"
    CMD_MEDIA_THUMBNAIL = "command.media.thumbnail"
    CMD_VERIFICATION_VERIFY = "command.verification.verify"
    CMD_BROWSER_FETCH = "command.browser.fetch"
    CMD_SYSTEM_SNAPSHOT = "command.system.snapshot"

    # --- events (may have multiple consumers) ---
    EVT_DOWNLOAD_STARTED = "event.download.started"
    EVT_DOWNLOAD_PROGRESS = "event.download.progress"
    EVT_DOWNLOAD_COMPLETED = "event.download.completed"
    EVT_DOWNLOAD_FAILED = "event.download.failed"
    EVT_DOWNLOAD_PAUSED = "event.download.paused"
    EVT_VERIFICATION_COMPLETED = "event.verification.completed"
    EVT_VERIFICATION_FAILED = "event.verification.failed"
    EVT_MEDIA_THUMBNAIL_READY = "event.media.thumbnail.ready"
    EVT_MEDIA_CONVERT_COMPLETED = "event.media.convert.completed"
    EVT_MEDIA_LIBRARY_UPDATED = "event.media.library.updated"
    EVT_SEARCH_COMPLETED = "event.search.completed"
    EVT_SEARCH_INSPECT_COMPLETED = "event.search.inspect_completed"
    EVT_AGENT_HEALTH = "event.agent.health"
    EVT_AGENT_TASK_STARTED = "event.agent.task_started"
    EVT_AGENT_TASK_COMPLETED = "event.agent.task_completed"
    EVT_AGENT_TASK_FAILED = "event.agent.task_failed"

    # --- telemetry ---
    TELEMETRY_BUS_STATS = "telemetry.bus.stats"
    TELEMETRY_SYSTEM_SNAPSHOT = "telemetry.system.snapshot"

    # --- legacy aliases kept so old tests still resolve ---
    DOWNLOAD_REQUESTED = "command.download.start"
    DOWNLOAD_STARTED = "event.download.started"
    DOWNLOAD_PROGRESS = "event.download.progress"
    DOWNLOAD_COMPLETED = "event.download.completed"
    DOWNLOAD_FAILED = "event.download.failed"
    DOWNLOAD_CANCELLED = "event.download.paused"
    SEARCH_REQUESTED = "command.search.query"
    SEARCH_RESULTS = "event.search.completed"
    MEDIA_CONVERT_REQUESTED = "command.media.convert"
    MEDIA_CONVERT_COMPLETED = "event.media.convert.completed"
    BROWSER_NAVIGATE_REQUESTED = "command.browser.fetch"
    BROWSER_RESOURCE_DISCOVERED = "event.browser.resource_discovered"
    SYSTEM_QUEUE_STATUS = "command.system.snapshot"
    SYSTEM_HEALTH_CHECK = "command.system.snapshot"
    VERIFICATION_REQUESTED = "command.verification.verify"
    VERIFICATION_COMPLETED = "event.verification.completed"
