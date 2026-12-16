"""AI routing engine for Atlas.

Takes a classified intent and filled conversation slots, consults the
knowledge base, and produces a typed AtlasAction the API layer can execute.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from atlas_ai.conversation.slots import Slots
from atlas_ai.routing.actions import (
    ActionType,
    AtlasAction,
    CancelDownloadAction,
    MediaConvertAction,
    PauseDownloadAction,
    QueueControlAction,
    ResumeDownloadAction,
    RetryDownloadAction,
    SearchContentAction,
    StartDownloadAction,
    SystemStatusAction,
    UnknownAction,
    ValidationErrorAction,
)

if TYPE_CHECKING:
    from atlas_ai.knowledge.store import KnowledgeStore

logger = logging.getLogger(__name__)

PRIORITY_MAP: dict[str, str] = {
    "critical": "critical",
    "high": "high",
    "normal": "normal",
    "low": "low",
}

PAUSE_KEYWORDS = frozenset({"pause", "stop", "halt", "freeze"})
RESUME_KEYWORDS = frozenset({"resume", "continue", "restart", "unpause"})
CANCEL_KEYWORDS = frozenset({"cancel", "delete", "remove", "clear", "abort"})
RETRY_KEYWORDS = frozenset({"retry", "retry download", "try again", "retryy"})
STATUS_KEYWORDS = frozenset(
    {"status", "queue", "how many", "list", "show", "what is downloading", "stats"}
)
SPEED_LIMIT_KEYWORDS = frozenset({"speed limit", "bandwidth limit", "limit speed"})
CONCURRENCY_KEYWORDS = frozenset({"concurrent", "concurrency", "max downloads", "parallel"})
ENGINE_SET_KEYWORDS = frozenset({"set engine", "change engine", "use engine", "preferred engine"})


class RoutingEngine:
    """Maps intent and slots to a concrete AtlasAction.

    Args:
        knowledge: Loaded KnowledgeStore for engine and site rule lookups.
    """

    def __init__(self, knowledge: KnowledgeStore) -> None:
        self._knowledge = knowledge

    def route(self, intent: str, slots: Slots, raw_message: str = "") -> AtlasAction:
        """Produce an AtlasAction for the given intent and slots.

        Args:
            intent: The classified intent string.
            slots: Filled slot object from the conversation layer.
            raw_message: Original user message for keyword disambiguation.

        Returns:
            A typed AtlasAction subclass.
        """
        lower_msg = raw_message.lower()

        if intent == "unknown":
            return UnknownAction(
                reply=(
                    "I'm not sure what you need. I can help with downloads, "
                    "media conversion, queue management, and troubleshooting."
                )
            )

        if intent == "greet":
            return SystemStatusAction(
                action_type=ActionType.SYSTEM_STATUS,
                scope="all",
                reply=(
                    "Hello! I'm Atlas AI. I can download files, manage your queue, "
                    "convert media, and help you troubleshoot. What do you need?"
                ),
            )

        if intent == "download_file":
            return self._route_download(slots)

        if intent == "system_control":
            return self._route_system_control(slots, lower_msg)

        if intent == "media_action":
            return self._route_media(slots, lower_msg)

        if intent == "search_content":
            query = raw_message
            return SearchContentAction(
                query=query,
                reply=f"Searching for: {query}",
            )

        if intent == "troubleshoot":
            snippets = self._knowledge.retrieve(raw_message, top_k=2)
            solution_text = (
                snippets[0].get("solutions", ["Try retrying the download."])[0]
                if snippets
                else "Try retrying the download or checking your connection."
            )
            return SystemStatusAction(
                scope="all",
                reply=f"Troubleshooting suggestion: {solution_text}",
            )

        return UnknownAction(reply="I didn't understand that request.")

    def _route_download(self, slots: Slots) -> AtlasAction:
        if not slots.url:
            return ValidationErrorAction(
                missing_fields=["url"],
                validation_message="A URL is required to start a download.",
                reply="What URL would you like me to download?",
            )

        engine_hint = slots.engine_hint
        priority = PRIORITY_MAP.get(slots.priority or "normal", "normal")

        if not engine_hint:
            site_rule = self._knowledge.get_site_rule(slots.url)
            if site_rule:
                engine_hint = site_rule.get("preferred_engine")

        if not engine_hint and slots.format:
            file_intel = self._knowledge.get_file_intelligence(slots.format)
            if file_intel:
                engine_hint = file_intel.get("preferred_engine")

        format_code: str | None = None
        if slots.quality == "audio_only":
            format_code = "audio_only"
        elif slots.quality == "4k":
            format_code = "bestvideo[height<=2160]+bestaudio/best"
        elif slots.quality == "1080p":
            format_code = "bestvideo[height<=1080]+bestaudio/best"
        elif slots.quality == "720p":
            format_code = "bestvideo[height<=720]+bestaudio/best"
        elif slots.quality == "best":
            format_code = "bestvideo+bestaudio/best"

        if slots.format and not format_code:
            format_code = slots.format

        reply = f"Starting download of {slots.url}"
        if engine_hint:
            reply += f" using {engine_hint}"
        if slots.quality:
            reply += f" in {slots.quality}"
        reply += "."

        return StartDownloadAction(
            url=slots.url,
            engine_hint=engine_hint,
            format=format_code,
            priority=priority,
            filename=slots.filename,
            quality=slots.quality,
            reply=reply,
        )

    def _route_system_control(self, slots: Slots, lower_msg: str) -> AtlasAction:
        if any(kw in lower_msg for kw in PAUSE_KEYWORDS):
            if "all" in lower_msg:
                return PauseDownloadAction(pause_all=True, reply="Pausing all downloads.")
            return PauseDownloadAction(reply="Which download should I pause?")

        if any(kw in lower_msg for kw in RESUME_KEYWORDS):
            if "all" in lower_msg:
                return ResumeDownloadAction(resume_all=True, reply="Resuming all downloads.")
            return ResumeDownloadAction(reply="Which download should I resume?")

        if any(kw in lower_msg for kw in CANCEL_KEYWORDS):
            if "all" in lower_msg or "queue" in lower_msg:
                return CancelDownloadAction(cancel_all=True, reply="Cancelling all downloads.")
            return CancelDownloadAction(reply="Which download should I cancel?")

        if any(kw in lower_msg for kw in RETRY_KEYWORDS):
            return RetryDownloadAction(reply="Which download should I retry?")

        if any(kw in lower_msg for kw in STATUS_KEYWORDS):
            return SystemStatusAction(scope="queue", reply="Fetching queue status.")

        if any(kw in lower_msg for kw in SPEED_LIMIT_KEYWORDS):
            return QueueControlAction(
                operation="set_speed_limit",
                reply="To set a speed limit, go to Settings and adjust the global speed limit.",
            )

        if any(kw in lower_msg for kw in CONCURRENCY_KEYWORDS):
            return QueueControlAction(
                operation="set_concurrency",
                reply="To change concurrency, go to Settings and adjust max concurrent downloads.",
            )

        if any(kw in lower_msg for kw in ENGINE_SET_KEYWORDS):
            return QueueControlAction(
                operation="set_engine",
                reply="To change the preferred engine, go to Settings.",
            )

        return SystemStatusAction(scope="all", reply="What would you like to control?")

    def _route_media(self, slots: Slots, lower_msg: str) -> AtlasAction:
        source_format: str | None = None
        target_format: str | None = None
        operation = "convert"

        if "extract audio" in lower_msg or "audio only" in lower_msg or "get audio" in lower_msg:
            operation = "extract_audio"
            target_format = "mp3"
        elif "trim" in lower_msg or "cut" in lower_msg or "clip" in lower_msg:
            operation = "trim"
        elif "compress" in lower_msg or "reduce" in lower_msg:
            operation = "compress"

        if slots.format:
            target_format = slots.format

        reply = f"Media operation: {operation}"
        if target_format:
            reply += f" to {target_format}"
        reply += ". Use yt-dlp or a local media tool for conversion."

        return MediaConvertAction(
            source_format=source_format,
            target_format=target_format,
            operation=operation,
            reply=reply,
        )
