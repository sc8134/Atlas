"""AI chat and search endpoints for the Atlas service API.

POST /api/v1/ai/chat   -- run the full AI pipeline on a user message
GET  /api/v1/ai/sessions/{session_id}  -- return session history and slots
DELETE /api/v1/ai/sessions/{session_id} -- clear the session
POST /api/v1/ai/knowledge/reload  -- reload knowledge files from disk
GET  /api/v1/ai/llm/status       -- local model state
POST /api/v1/ai/llm/init        -- trigger model download/load
GET  /api/v1/ai/training/stats   -- collected fallback training samples
GET  /api/v1/search              -- agent-backed content search

StartDownload and SearchContent actions are routed through the message bus
rather than calling DownloadService directly. The endpoint waits up to 10 s
for a reply keyed by correlation_id.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import uuid
from typing import TYPE_CHECKING, Any

from atlas_ai.pipeline import AIPipeline
from atlas_ai.routing.actions import (
    ActionType,
    CancelDownloadAction,
    MediaConvertAction,
    PauseDownloadAction,
    QueueControlAction,
    ResumeDownloadAction,
    RetryDownloadAction,
    SearchContentAction,
    StartDownloadAction,
)
from atlas_ai.tools.registry import ToolRegistry
from fastapi import APIRouter, Query, status
from pydantic import BaseModel, Field

from atlas_service.api.bus_helpers import _await_bus_reply
from atlas_service.domain.downloads import DownloadPriority
from atlas_service.domain.errors import DownloadNotFoundError, DownloadStateError

if TYPE_CHECKING:
    from atlas_agents.bus.message_bus import MessageBus
    from atlas_media.application.library_service import MediaLibraryService
    from atlas_media.conversion.queue import ConversionQueue

    from atlas_service.application.download_service import DownloadService
    from atlas_service.config import ServiceSettings

logger = logging.getLogger(__name__)

# Media-signal words that gate the concurrent YouTube probe.
_MEDIA_SIGNAL_RE = re.compile(
    r"\b(music|video|song|movie|album|audio|watch|youtube|listen|stream)\b",
    re.IGNORECASE,
)

CONFIDENCE_THRESHOLD: float = 0.65
# Kept as documentation of the historical behaviour: downloads once needed
# 0.85 classifier confidence; any action classified above CONFIDENCE_THRESHOLD
# is now executed because the URL slot itself disambiguates the request.
AUTO_ENQUEUE_CONFIDENCE_THRESHOLD: float = CONFIDENCE_THRESHOLD

ACTION_WAIT_SECONDS: float = 10.0

LOW_CONF_ACTIONS_LIST = (
    "StartDownload: download a file from a URL",
    "PauseDownload: pause an active download",
    "ResumeDownload: resume a paused download",
    "CancelDownload: cancel a download",
    "RetryDownload: retry a failed download",
    "QueueControl: pause all, resume all, or clear queue",
    "MediaConvert: convert an indexed media file",
    "SystemStatus: show queue and service status",
)

UNKNOWN_REPLY = (
    "I'm not sure what you need. Here is what I can do:\n"
    + "\n".join(f"  {item}" for item in LOW_CONF_ACTIONS_LIST)
)

# Replied when Groq was selected (or escalated to) but the cloud hop itself
# failed, so the opt-in Tier 3 path stays diagnosable from the response.
TIER3_ERROR_REPLY = (
    "Cloud AI (Groq, Tier 3) failed for this request, so Atlas is answering "
    "locally. Check the Groq API key and network, then try again."
)

CONFIRM_DOWNLOAD_REPLY = (
    "I found the link but want to be sure before I start: "
    "should I download {url} now?"
)

NO_MEDIA_REPLY = (
    "Your media library does not have an indexed file for that yet. "
    "Open the Media Library page and use Scan Downloads, then ask me again "
    "to convert it."
)

# --- Hybrid 3-tier routing helpers -----------------------------------------
# Tier 1: NLP classifier (CONFIDENCE_THRESHOLD above).
# Tier 2: TinyLLMProvider (Qwen2.5-0.5B, local).
# Tier 3: Groq cloud API, opt-in -- a Groq key alone is not enough; the
#         "Use cloud AI for complex queries" toggle (default off) must be on.

# Multi-step phrasing that hints at reasoning rather than one command.
_MULTI_STEP_RE = re.compile(r"\b(and then|then |after that|step by step)\b", re.IGNORECASE)
_COMPLEX_QUERY_MIN_CHARS = 120

# Tiny-provider replies that signal "Tier 2 could not really answer" and so
# justify escalating to Tier 3 when a Groq key is available.
_TINY_UNCERTAIN_PREFIXES = (
    "I'm downloading the tiny AI model",
    "Still downloading the tiny AI model",
    "Loading the tiny AI model",
    "The tiny AI model failed to load",
    "The tiny AI model is not available",
    "The tiny AI model is disabled",
    "I encountered an error",
)


def _looks_complex(message: str) -> bool:
    """Heuristic for queries that need Tier 3 reasoning power.

    Deliberately narrow: only long or explicitly multi-step phrasing counts as
    complex. Plain questions ("what is downloading right now?") stay local so a
    configured Groq key never turns ordinary command text into cloud traffic;
    Tier 2 replies that could not really answer still escalate separately.
    """
    text = message.strip()
    if len(text) >= _COMPLEX_QUERY_MIN_CHARS:
        return True
    return bool(_MULTI_STEP_RE.search(text))


def _tiny_reply_is_uncertain(reply: str | None) -> bool:
    """True when the Tier 2 reply is a status/error string, not an answer."""
    if not reply:
        return True
    stripped = reply.strip()
    return any(stripped.startswith(prefix) for prefix in _TINY_UNCERTAIN_PREFIXES)


def _cloud_ai_available(service_settings: ServiceSettings | None) -> bool:
    """Groq Tier 3 is usable only with a key and the cloud-AI toggle on."""
    if service_settings is None:
        return False
    return bool(service_settings.groq_api_key and service_settings.enable_cloud_ai)


class _GroqProvider:
    """Adapter exposing the Groq Tier 3 backend like a local provider."""

    def __init__(self, llm: Any, api_key: str) -> None:
        self._llm = llm
        self._api_key = api_key
        self._system_prompt = llm._system_prompt  # noqa: SLF001

    def status_info(self) -> dict[str, object]:
        return {"ready": True, "status": "ready", "model": "groq"}

    async def chat(
        self,
        messages: list[dict[str, str]],
        max_tokens: int = 512,
        temperature: float = 0.7,
    ) -> str:
        return await self._llm.groq_chat(
            messages, max_tokens, temperature, api_key=self._api_key
        )



class ChatRequest(BaseModel):
    """Body accepted by the chat endpoint."""

    session_id: str = Field(..., min_length=1, max_length=200)
    message: str = Field(..., min_length=1, max_length=2000)
    # "drawer" keeps the full Phi-4 Mini model primary (AI chat interface);
    # any other value runs the hybrid quick-command tier routing.
    context: str = Field(default="command", min_length=1, max_length=32)


class DownloadCardData(BaseModel):
    """Compact download info included in the response when auto-enqueued."""

    download_id: str
    filename: str
    engine: str | None
    priority: str


class ChatResponse(BaseModel):
    """Response envelope for the chat endpoint."""

    intent: str
    confidence: float
    action_type: str
    reply: str
    clarification_needed: bool
    clarification_question: str | None
    download_card: DownloadCardData | None = None
    session_id: str
    used_llm: bool = False
    used_fallback: bool = False
    ai_tier: str = "fallback"
    tool_name: str | None = None
    tool_result: dict | None = None
    search_results: list | None = None
    downloads_list: list | None = None
    system_status: dict | None = None


class ModelStatusResponse(BaseModel):
    """Download/load state of the AI model for the UI banner."""

    state: str
    progress_pct: float
    downloaded_mb: float
    total_mb: float
    speed_mbps: float
    eta_seconds: int


class LLMStatusResponse(BaseModel):
    """Current state of the local LLM provider."""

    status: str
    model: str
    ready: bool
    download_progress: float
    error: str | None
    groq_available: bool
    # Magnet URI of this provider's generated BitTorrent swarm; None until a
    # torrent exists.  Surfaced so users can share the link manually.
    bt_seed_magnet: str | None = None


class SessionResponse(BaseModel):
    """Full session state returned by the GET session endpoint."""

    session_id: str
    intent: str
    slots: dict[str, Any]
    awaiting_slot: str | None
    history: list[dict[str, Any]]
    created_at: str
    last_active: str


class KnowledgeReloadResponse(BaseModel):
    """Confirmation of a knowledge base reload."""

    status: str
    message: str


class SearchResponse(BaseModel):
    """Results of one agent-backed search."""

    query: str
    results: list[dict[str, Any]]


def _format_status_reply(
    downloads: DownloadService,
    health_status: str,
) -> str:
    """Build a real queue/system summary the chat can hand to the user."""
    metrics = downloads.get_metrics()
    items = list(downloads.list_downloads())
    completed = sum(1 for d in items if d.status.value == "completed")
    failed = sum(1 for d in items if d.status.value == "failed")
    active = sum(1 for d in items if d.status.value == "downloading")
    lines = [
        f"Service status: {health_status}.",
        f"Queue: {metrics.active_workers} active worker(s), "
        f"{metrics.queued_items} queued.",
        f"Downloads: {len(items)} total, {completed} completed, "
        f"{active} downloading, {failed} failed.",
    ]
    if active:
        names = [
            d.filename
            for d in items
            if d.status.value == "downloading"
        ][:3]
        lines.append("Currently downloading: " + ", ".join(names))
    else:
        lines.append("Nothing is downloading right now.")
    return "\n".join(lines)


def ai_router(
    pipeline: AIPipeline,
    downloads: DownloadService,
    bus: MessageBus,
    media_library: MediaLibraryService | None = None,
    conversion_queue: ConversionQueue | None = None,
    tool_registry: ToolRegistry | None = None,
    service_settings: ServiceSettings | None = None,
) -> APIRouter:
    """Build the AI router around a fully initialized AIPipeline."""

    router = APIRouter(prefix="/ai", tags=["ai"])

    async def chat_with_tools(
        session_id: str,
        message: str,
        pipeline: AIPipeline,
        tool_registry: ToolRegistry,
        provider: Any,
    ) -> tuple[str, str | None, dict | None] | None:
        """Try LLM tool-calling path. Returns (reply, tool_name, tool_result) or None."""
        if provider is None:
            return None
        try:
            if not bool(provider.status_info().get("ready")):
                return None
        except Exception:
            return None

        # Carry the session's prior turns so the model can continue a
        # slot-filling conversation instead of answering in isolation.
        prior_messages: list[dict[str, str]] = []
        try:
            session = pipeline.sessions.get_or_create(session_id)
            history = list(session.history)
        except Exception:
            history = []
        for msg in history:
            role = str(getattr(msg, "role", ""))
            content = str(getattr(msg, "content", ""))
            if role in ("user", "assistant") and content:
                prior_messages.append({"role": role, "content": content})
        # pipeline.run already appended the current user turn; drop the
        # duplicate so the message appears exactly once.
        if prior_messages and prior_messages[-1].get("content") == message:
            prior_messages = prior_messages[:-1]

        try:
            tool_system_prompt = tool_registry.build_tool_system_prompt(
                provider._system_prompt  # noqa: SLF001
            )
            messages_first: list[dict[str, str]] = [
                {"role": "system", "content": tool_system_prompt},
                *prior_messages,
                {"role": "user", "content": message},
            ]
            first_response = await provider.chat(messages=messages_first)

            parsed = tool_registry.parse_tool_call(first_response)
            if parsed is None:
                return (first_response, None, None)

            tool_name, args = parsed
            result_dict = await tool_registry.execute(tool_name, args)

            messages_second: list[dict[str, str]] = [
                {"role": "system", "content": tool_system_prompt},
                *prior_messages,
                {"role": "user", "content": message},
                {"role": "assistant", "content": first_response},
                {"role": "user", "content": f"Tool result: {json.dumps(result_dict)}"},
            ]
            natural_reply = await provider.chat(messages=messages_second)
            return (natural_reply, tool_name, result_dict)
        except Exception as exc:  # noqa: BLE001
            logger.warning("tool-calling path failed, falling back: %s", exc)
            return None

    def _select_tier_provider(
        pipeline: AIPipeline,
        message: str,
        drawer_mode: bool,
    ) -> tuple[Any, str]:
        """Pick (provider, tier) for one chat request.

        Drawer requests keep the full Phi-4 Mini model primary. Quick command
        requests run the hybrid stack: complex queries with a Groq key go
        straight to Tier 3, everything the classifier missed goes to the tiny
        Tier 2 model first.
        """
        cloud_available = _cloud_ai_available(service_settings)
        groq_provider: _GroqProvider | None = None
        if cloud_available and pipeline.llm is not None:
            groq_provider = _GroqProvider(
                pipeline.llm, str(service_settings.groq_api_key)  # type: ignore[arg-type]
            )
        if drawer_mode:
            if pipeline.llm is None:
                return None, "fallback"
            return pipeline.llm, "drawer_llm"
        if cloud_available and groq_provider is not None and _looks_complex(message):
            logger.info("ai tier3=groq (complex query) message=%r", message)
            return groq_provider, "tier3_groq"
        # Tier 2 only counts when the tiny model is actually ready: while it
        # downloads (or after a load failure) the ready primary model answers
        # instead of degrading unknown phrasing to the canned fallback list.
        tiny_ready = False
        if pipeline.tiny_llm is not None:
            try:
                tiny_ready = bool(pipeline.tiny_llm.status_info().get("ready"))
            except Exception:
                tiny_ready = False
        if pipeline.tiny_llm is not None and tiny_ready:
            logger.info("ai tier2=tiny selected message=%r", message)
            return pipeline.tiny_llm, "tier2_tiny"
        if pipeline.tiny_llm is not None:
            logger.info("ai tier2=tiny skipped (not ready) message=%r", message)
        if cloud_available and groq_provider is not None:
            logger.info("ai tier3=groq (tiny tier unavailable) message=%r", message)
            return groq_provider, "tier3_groq"
        if pipeline.llm is not None:
            return pipeline.llm, "llm"
        return None, "fallback"

    @router.post("/chat", response_model=ChatResponse, status_code=status.HTTP_200_OK)
    async def chat(payload: ChatRequest) -> ChatResponse:
        """Run the full AI pipeline and return the structured response."""
        drawer_mode = payload.context == "drawer"
        result = await pipeline.run(
            payload.session_id,
            payload.message,
            prefer_tiny_routing=not drawer_mode,
        )

        reply = result.reply
        download_card: DownloadCardData | None = None
        action = result.action
        action_type_str = action.action_type.value
        used_llm = result.used_llm

        # --- Card payloads shared by the tool path and the deterministic
        # --- action handlers below.
        tool_name_out: str | None = None
        tool_result_out: dict | None = None
        search_results_out: list | None = None
        downloads_list_out: list | None = None
        system_status_out: dict | None = None

        # Slot-filling clarifications must keep working whether or not the
        # local model is ready, so they return before any LLM tool loop.
        if result.clarification_needed:
            return ChatResponse(
                intent=result.intent,
                confidence=result.confidence,
                action_type=action_type_str,
                reply=result.reply,
                clarification_needed=True,
                clarification_question=result.clarification_question,
                download_card=None,
                session_id=payload.session_id,
                used_llm=used_llm,
                used_fallback=result.used_fallback,
                ai_tier=result.ai_tier,
                tool_name=None,
                tool_result=None,
                search_results=None,
                downloads_list=None,
                system_status=None,
            )

        # The classifier occasionally files a plain "download <url>" sentence
        # under system_control; the filled URL slot is the authoritative signal
        # that the user asked for a transfer, so reroute it to the download
        # action instead of answering with a queue summary.
        if (
            action.action_type == ActionType.SYSTEM_STATUS
            and result.session.slots.url
            and "download" in payload.message.lower()
        ):
            action = StartDownloadAction(
                url=str(result.session.slots.url),
                engine_hint=result.session.slots.engine_hint,
                format=result.session.slots.format,
                priority=result.session.slots.priority or "normal",
                filename=result.session.slots.filename,
                quality=result.session.slots.quality,
                reply=action.reply,
            )
            action_type_str = action.action_type.value

        # --- Tool-calling path (LLM ready + tool_registry wired) ---
        # Engage the LLM tool loop only when the classifier produced no
        # executable action (UNKNOWN intent or low confidence). Confident
        # deterministic actions keep flowing through the handlers below so
        # downloads and queue control never depend on the model emitting
        # exact <tool_call> JSON.
        provider, tier = _select_tier_provider(
            pipeline, payload.message, drawer_mode
        )
        if tool_registry is not None and (
            action.action_type == ActionType.UNKNOWN
            or result.confidence < CONFIDENCE_THRESHOLD
        ):
            tools_result = await chat_with_tools(
                payload.session_id, payload.message, pipeline, tool_registry, provider
            )
            # Tier 2 escalation: when the tiny model could only return a
            # status/error string and cloud AI is available, retry the whole
            # tool loop against Groq (Tier 3) before answering.
            if (
                tools_result is not None
                and tier == "tier2_tiny"
                and _cloud_ai_available(service_settings)
                and pipeline.llm is not None
                and _tiny_reply_is_uncertain(tools_result[0])
                and service_settings is not None
                and service_settings.groq_api_key
            ):
                groq_provider = _GroqProvider(
                    pipeline.llm, str(service_settings.groq_api_key)
                )
                groq_result = await chat_with_tools(
                    payload.session_id,
                    payload.message,
                    pipeline,
                    tool_registry,
                    groq_provider,
                )
                if groq_result is not None:
                    logger.info("ai tier3=groq escalated from tier2 message=%r", payload.message)
                    tools_result = groq_result
                    tier = "tier3_groq"
                else:
                    # The Groq escalation itself failed; record that in the
                    # tier label so the attempted cloud hop is diagnosable.
                    logger.warning(
                        "ai tier3=groq escalation failed message=%r", payload.message
                    )
                    tier = "tier3_groq_error"
            if tools_result is not None:
                llm_reply, tool_name_out, tool_result_out = tools_result
                # Populate card fields based on tool used
                if tool_name_out == "list_downloads" and tool_result_out:
                    downloads_list_out = tool_result_out.get("downloads")
                elif tool_name_out == "get_system_status" and tool_result_out:
                    system_status_out = tool_result_out
                elif tool_name_out == "search_media" and tool_result_out:
                    search_results_out = tool_result_out.get("results")
                elif tool_name_out == "start_download" and tool_result_out:
                    download_card = DownloadCardData(
                        download_id=str(tool_result_out.get("download_id", "")),
                        filename=str(tool_result_out.get("filename", "")),
                        engine=(
                            str(tool_result_out["engine"])
                            if tool_result_out.get("engine")
                            else None
                        ),
                        priority="normal",
                    )
                return ChatResponse(
                    intent=result.intent,
                    confidence=result.confidence,
                    action_type=action_type_str,
                    reply=llm_reply,
                    clarification_needed=False,
                    clarification_question=None,
                    download_card=download_card,
                    session_id=payload.session_id,
                    used_llm=True,
                    used_fallback=False,
                    ai_tier=tier,
                    tool_name=tool_name_out,
                    tool_result=tool_result_out,
                    search_results=search_results_out,
                    downloads_list=downloads_list_out,
                    system_status=system_status_out,
                )
            if tools_result is None and tier == "tier3_groq":
                # Tier 3 was chosen but the Groq hop failed (chat error or
                # unavailable adapter) -- surface that instead of silently
                # degrading to the canned fallback reply.
                logger.warning("ai tier3=groq request failed message=%r", payload.message)
                tier = "tier3_groq_error"

        if result.confidence < CONFIDENCE_THRESHOLD:
            logger.info(
                "low-confidence classification: session=%s intent=%s confidence=%.3f message=%r",
                payload.session_id,
                result.intent,
                result.confidence,
                payload.message,
            )
            # A ready local LLM answer still beats the canned action list; only
            # the dataset fallback reply is replaced in that situation.
            if not used_llm:
                if tier == "tier3_groq_error":
                    reply = TIER3_ERROR_REPLY
                else:
                    reply = UNKNOWN_REPLY
                    action_type_str = ActionType.UNKNOWN.value
            return ChatResponse(
                intent=result.intent,
                confidence=result.confidence,
                action_type=action_type_str,
                reply=reply,
                clarification_needed=False,
                clarification_question=None,
                download_card=None,
                session_id=payload.session_id,
                used_llm=used_llm,
                used_fallback=result.used_fallback,
                ai_tier=tier if tier == "tier3_groq_error" else result.ai_tier,
            )

        if action.action_type == ActionType.START_DOWNLOAD:
            assert isinstance(action, StartDownloadAction)
            if not action.url:
                reply = "What URL would you like me to download?"
            elif result.confidence >= CONFIDENCE_THRESHOLD:
                try:
                    priority = DownloadPriority(action.priority)
                except ValueError:
                    priority = DownloadPriority.NORMAL

                correlation_id = uuid.uuid4().hex
                started = await _await_bus_reply(
                    bus,
                    "command.download.start",
                    "event.download.started",
                    {
                        "url": action.url,
                        "priority": priority.value,
                        "format_option": action.format,
                        "engine_hint": action.engine_hint,
                    },
                    correlation_id,
                    source_agent="ai.chat",
                )
                if started is None:
                    reply = (
                        f"Download queued for {action.url} but could not confirm start "
                        "within 10 seconds. It may still be processing."
                    )
                else:
                    download_id = str(started.get("download_id", ""))
                    reply = (
                        f"Download queued successfully. "
                        f"ID: {download_id}, URL: {action.url}."
                    )
                    download_card = DownloadCardData(
                        download_id=download_id,
                        filename=str(started.get("filename", "")),
                        engine=(
                            str(started.get("engine"))
                            if started.get("engine")
                            else action.engine_hint
                        ),
                        priority=priority.value,
                    )
                    pipeline.memory.record_successful_download(
                        action.url, action.engine_hint or "", action.quality
                    )
            else:
                # Not confident enough to act; ask instead of promising.
                reply = CONFIRM_DOWNLOAD_REPLY.format(url=action.url)

        elif action.action_type == ActionType.PAUSE_DOWNLOAD:
            assert isinstance(action, PauseDownloadAction)
            if action.pause_all:
                count = downloads.pause_all()
                reply = f"Paused {count} download(s)."
            elif action.download_id:
                try:
                    dl = downloads.pause(action.download_id)
                    reply = f"Paused download {action.download_id} (status: {dl.status.value})."
                except (DownloadStateError, DownloadNotFoundError) as exc:
                    reply = f"Could not pause: {exc}"
            else:
                reply = "Which download should I pause? Please provide the download ID."

        elif action.action_type == ActionType.RESUME_DOWNLOAD:
            assert isinstance(action, ResumeDownloadAction)
            if action.resume_all:
                count = downloads.resume_all()
                reply = f"Resumed {count} download(s)."
            elif action.download_id:
                try:
                    dl = downloads.resume(action.download_id)
                    reply = f"Resumed download {action.download_id} (status: {dl.status.value})."
                except (DownloadStateError, DownloadNotFoundError) as exc:
                    reply = f"Could not resume: {exc}"
            else:
                reply = "Which download should I resume? Please provide the download ID."

        elif action.action_type == ActionType.CANCEL_DOWNLOAD:
            assert isinstance(action, CancelDownloadAction)
            if action.cancel_all:
                count = downloads.cancel_all()
                reply = f"Cancelled {count} download(s)."
            elif action.download_id:
                try:
                    dl = downloads.cancel(action.download_id)
                    reply = f"Cancelled download {action.download_id} (status: {dl.status.value})."
                except (DownloadStateError, DownloadNotFoundError) as exc:
                    reply = f"Could not cancel: {exc}"
            else:
                reply = "Which download should I cancel? Please provide the download ID."

        elif action.action_type == ActionType.RETRY_DOWNLOAD:
            assert isinstance(action, RetryDownloadAction)
            if action.download_id:
                try:
                    dl = downloads.retry(action.download_id)
                    reply = f"Retrying download {action.download_id} (status: {dl.status.value})."
                except (DownloadStateError, DownloadNotFoundError) as exc:
                    reply = f"Could not retry: {exc}"
            else:
                reply = "Which download should I retry? Please provide the download ID."

        elif action.action_type == ActionType.QUEUE_CONTROL:
            assert isinstance(action, QueueControlAction)
            if action.operation == "pause_all":
                count = downloads.pause_all()
                reply = f"Paused {count} download(s)."
            elif action.operation == "resume_all":
                count = downloads.resume_all()
                reply = f"Resumed {count} download(s)."
            elif action.operation == "clear_queue":
                count = downloads.clear_queue()
                reply = f"Cleared {count} pending download(s) from the queue."
            else:
                reply = action.reply

        elif action.action_type == ActionType.MEDIA_CONVERT:
            assert isinstance(action, MediaConvertAction)
            reply = await _handle_media_convert(
                action,
                media_library,
                conversion_queue,
                payload.message,
            )

        elif action.action_type == ActionType.SEARCH_CONTENT:
            assert isinstance(action, SearchContentAction)

            # Determine whether the query has a media signal or the user
            # explicitly selected the YouTube platform.
            has_media_signal = bool(_MEDIA_SIGNAL_RE.search(action.query or ""))
            platform = str(getattr(action, "platform", "") or "").lower()
            run_youtube = has_media_signal or platform == "youtube"

            # Fire the general web search unconditionally.
            web_corr = uuid.uuid4().hex
            web_fut = asyncio.ensure_future(
                _await_bus_reply(
                    bus,
                    "command.search.query",
                    "event.search.completed",
                    {"query": action.query},
                    web_corr,
                    source_agent="ai.chat",
                )
            )

            if run_youtube:
                media_corr = uuid.uuid4().hex
                yt_fut = asyncio.ensure_future(
                    _await_bus_reply(
                        bus,
                        "command.search.query",
                        "event.search.completed",
                        {"query": action.query, "source": "youtube"},
                        media_corr,
                        source_agent="ai.chat",
                    )
                )
                web_captured, yt_captured = await asyncio.gather(web_fut, yt_fut)
            else:
                web_captured = await web_fut
                yt_captured = None

            web_results: list[dict[str, Any]] = list((web_captured or {}).get("results", []))
            yt_results: list[dict[str, Any]] = list((yt_captured or {}).get("results", []))

            # Merge: YouTube first, then web results, deduplicated by URL.
            seen_urls: set[str] = set()
            merged: list[dict[str, Any]] = []
            for r in yt_results + web_results:
                url = r.get("url", "")
                if url and url not in seen_urls:
                    seen_urls.add(url)
                    normalized = dict(r)
                    normalized["platform"] = str(
                        r.get("source") or r.get("platform") or "web"
                    )
                    merged.append(normalized)
            # Feed the chat SearchResultsCard with the same merged payload
            # the text reply summarises.
            search_results_out = merged

            if yt_results:
                card_lines = []
                for r in yt_results[:3]:
                    title = r.get("title", "")
                    source = r.get("source", "youtube")
                    duration = r.get("duration", "")
                    url = r.get("url", "")
                    card_lines.append(f"  {title} | {source} | {duration} | {url}")
                reply = (
                    f'Found {len(merged)} result(s) for "{action.query}":\n'
                    + "\n".join(card_lines)
                    + "\n\nUse Inspect in the Search page to see "
                    "all available formats before downloading."
                )
            elif web_results:
                lines = [f"Found {len(web_results)} result(s):"]
                for r in web_results[:5]:
                    lines.append(f"  - {r.get('title', 'Result')}: {r.get('url', '')}")
                reply = "\n".join(lines)
            else:
                reply = "No search results found."

        elif action.action_type == ActionType.SYSTEM_STATUS:
            reply = _format_status_reply(downloads, "ok")
            # Also expose the structured payload behind the SystemStatusCard.
            if tool_registry is not None:
                system_status_out = await tool_registry.execute(
                    "get_system_status", {}
                )

        elif action.action_type == ActionType.UNKNOWN:
            if not used_llm:
                reply = UNKNOWN_REPLY

        else:
            reply = action.reply

        return ChatResponse(
            intent=result.intent,
            confidence=result.confidence,
            action_type=action_type_str,
            reply=reply,
            clarification_needed=False,
            clarification_question=None,
            download_card=download_card,
            session_id=payload.session_id,
            used_llm=used_llm,
            used_fallback=result.used_fallback,
            ai_tier=result.ai_tier,
            tool_name=tool_name_out,
            tool_result=tool_result_out,
            search_results=search_results_out,
            downloads_list=downloads_list_out,
            system_status=system_status_out,
        )

    async def _handle_media_convert(
        action: MediaConvertAction,
        library: MediaLibraryService | None,
        queue: ConversionQueue | None,
        raw_message: str,
    ) -> str:
        """Enqueue a real conversion when the library holds a matching file."""
        if library is None or queue is None:
            return NO_MEDIA_REPLY

        from atlas_media.domain.entities import MediaType

        candidates = [
            item
            for item in library.list_items(limit=200)
            if item.media_type in (MediaType.VIDEO, MediaType.AUDIO)
        ]
        chosen = None
        if candidates:
            lowered = raw_message.lower()
            matched = [
                item for item in candidates if item.filename.lower() in lowered
            ]
            chosen = (matched or candidates)[-1]

        if chosen is None:
            return NO_MEDIA_REPLY

        target = action.target_format or ("mp3" if action.operation == "extract_audio" else "mp4")
        job = await queue.enqueue(
            media_item_id=chosen.id,
            target_format=target,
        )
        return (
            f"Conversion queued: {chosen.filename} to {target} "
            f"(job {job.id[:8]}). Watch the Media Library for the output."
        )

    @router.get("/llm/status", response_model=LLMStatusResponse)
    async def llm_status() -> LLMStatusResponse:
        """Return the current state of the local LLM provider."""
        info = pipeline.llm_status()
        if info is None:
            return LLMStatusResponse(
                status="disabled",
                model="none",
                ready=False,
                download_progress=0.0,
                error=None,
                groq_available=False,
            )
        error_value = info.get("error")
        # Reflect aria2 download state so the existing AI card shows progress.
        reported_status = str(info["status"])
        reported_progress = float(str(info.get("download_progress", 0)))
        return LLMStatusResponse(
            status=reported_status,
            model=str(info["model"]),
            ready=bool(info["ready"]),
            download_progress=reported_progress,
            error=str(error_value) if error_value else None,
            # The Groq key lives on service_settings (it is never handed to the
            # primary provider), so key availability cannot flip with the
            # cloud-AI toggle.
            groq_available=(
                bool(service_settings.groq_api_key)
                if service_settings is not None
                else bool(info.get("groq_available"))
            ),
            bt_seed_magnet=(
                str(info["bt_seed_magnet"])
                if info.get("bt_seed_magnet")
                else None
            ),
        )

    @router.get("/tiny/status", response_model=LLMStatusResponse)
    async def tiny_status() -> LLMStatusResponse:
        """Return the current state of the Tier 2 tiny model."""
        info = pipeline.tiny_llm_status()
        if info is None:
            return LLMStatusResponse(
                status="disabled",
                model="none",
                ready=False,
                download_progress=0.0,
                error=None,
                groq_available=False,
            )
        error_value = info.get("error")
        reported_status = str(info["status"])
        reported_progress = float(str(info.get("download_progress", 0)))
        return LLMStatusResponse(
            status=reported_status,
            model=str(info["model"]),
            ready=bool(info["ready"]),
            download_progress=reported_progress,
            error=str(error_value) if error_value else None,
            groq_available=bool(info["groq_available"]),
            bt_seed_magnet=(
                str(info["bt_seed_magnet"])
                if info.get("bt_seed_magnet")
                else None
            ),
        )

    @router.get("/model-status", response_model=ModelStatusResponse)
    async def model_status_v2() -> ModelStatusResponse:
        """GET /api/v1/ai/model-status -- richer download progress for the UI splash."""
        info = pipeline.llm_status()
        if info is None:
            return ModelStatusResponse(
                state="ready",
                progress_pct=100.0,
                downloaded_mb=0.0,
                total_mb=0.0,
                speed_mbps=0.0,
                eta_seconds=0,
            )
        raw_state = str(info["status"])
        # Map internal states to the four states the UI expects.
        state_map = {
            "not_downloaded": "not_started",
            "downloading": "downloading",
            "loading": "downloading",
            "ready": "ready",
            "failed": "error",
            "error": "error",
            "disabled": "ready",
        }
        state = state_map.get(raw_state, raw_state)
        return ModelStatusResponse(
            state=state,
            progress_pct=float(str(info.get("download_progress", 0))),
            downloaded_mb=float(str(info.get("downloaded_mb", 0))),
            total_mb=float(str(info.get("total_mb", 0))),
            speed_mbps=float(str(info.get("speed_mbps", 0))),
            eta_seconds=int(str(info.get("eta_seconds", 0))),
        )

    @router.post("/model-start")
    async def model_start() -> dict[str, bool]:
        """POST /api/v1/ai/model-start -- lazy trigger for the model download."""
        llm = pipeline.llm
        if llm is None:
            return {"started": False}
        await llm.ensure_ready()
        return {"started": True}

    @router.get("/model/status")
    async def model_status() -> dict[str, object]:
        """GET /api/v1/ai/model/status -- LLM state for the UI banner."""
        info = pipeline.llm_status()
        if info is None:
            return {
                "state": "disabled",
                "progress": 0.0,
                "error": None,
                "model_name": "none",
                "model_size_bytes": 0,
            }
        model_path_str = str(info.get("model_path", ""))
        try:
            from pathlib import Path as _Path  # noqa: PLC0415
            model_size = _Path(model_path_str).stat().st_size if model_path_str else 0
        except OSError:
            model_size = 0
        return {
            "state": str(info["status"]),
            "progress": float(str(info["download_progress"])),
            "error": str(info["error"]) if info.get("error") else None,
            "model_name": str(info["model"]),
            "model_size_bytes": model_size,
            "bt_seed_magnet": (
                str(info["bt_seed_magnet"]) if info.get("bt_seed_magnet") else None
            ),
        }

    @router.post("/model/prepare")
    async def model_prepare() -> dict[str, str]:
        """POST /api/v1/ai/model/prepare -- trigger LLM download/load."""
        llm = pipeline.llm
        if llm is None:
            return {"status": "disabled"}
        await llm.ensure_ready()
        return {"status": "triggered"}

    @router.post("/llm/init")
    async def init_llm() -> dict[str, str]:
        """Trigger the LLM download and load in the background."""
        llm = pipeline.llm
        if llm is None:
            return {"status": "disabled", "message": "LLM provider not configured"}
        await llm.ensure_ready()
        return {"status": "triggered", "message": "LLM initialisation started in background"}

    @router.get("/training/stats")
    async def training_stats() -> dict[str, object]:
        """Return stats on collected training samples from dataset fallbacks."""
        tl = pipeline.training_logger
        count = tl.count() if tl is not None else 0
        return {
            "samples_collected": count,
            "note": (
                "Every time the dataset fallback handles a message, the exchange "
                "is logged here. Use these samples to retrain the classifier or "
                "fine-tune the LLM for better Atlas-specific accuracy."
            ),
        }

    @router.get("/sessions/{session_id}", response_model=SessionResponse)
    async def get_session(session_id: str) -> SessionResponse:
        """Return the current session history and context slots."""
        session = pipeline.sessions.get_or_create(session_id)
        data = session.to_dict()
        raw_slots = data["slots"]
        raw_history = data["history"]
        raw_awaiting = data["awaiting_slot"]
        return SessionResponse(
            session_id=str(data["session_id"]),
            intent=str(data["intent"]),
            slots=raw_slots if isinstance(raw_slots, dict) else {},
            awaiting_slot=str(raw_awaiting) if raw_awaiting is not None else None,
            history=list(raw_history) if isinstance(raw_history, list) else [],
            created_at=str(data["created_at"]),
            last_active=str(data["last_active"]),
        )

    @router.delete(
        "/sessions/{session_id}",
        status_code=status.HTTP_204_NO_CONTENT,
        response_model=None,
    )
    async def delete_session(session_id: str) -> None:
        """Clear the specified session."""
        pipeline.sessions.delete(session_id)

    @router.post("/knowledge/reload", response_model=KnowledgeReloadResponse)
    async def reload_knowledge() -> KnowledgeReloadResponse:
        """Reload all knowledge files from disk without restarting the service."""
        try:
            count = pipeline.reload_knowledge()
            return KnowledgeReloadResponse(
                status="ok",
                message=f"Knowledge base reloaded. {count} entries loaded.",
            )
        except Exception as exc:
            logger.exception("knowledge reload failed")
            return KnowledgeReloadResponse(
                status="error",
                message=f"Reload failed: {exc}",
            )

    return router


def search_router(bus: MessageBus) -> APIRouter:
    """Build the agent-backed search endpoint used by the Search page."""

    router = APIRouter(prefix="/search", tags=["search"])

    # Search can hit multiple external backends; give it more time than the
    # default ACTION_WAIT_SECONDS to avoid timing out before the agent replies.
    _SEARCH_WAIT_SECONDS = 20.0

    @router.get("", response_model=SearchResponse)
    async def search(
        q: str = Query(..., min_length=1, max_length=500),
        source: str = Query(default="all"),
    ) -> SearchResponse:
        """Run the SearchAgent over the bus and return its correlated results."""
        correlation_id = uuid.uuid4().hex
        captured = await _await_bus_reply(
            bus,
            "command.search.query",
            "event.search.completed",
            {"query": q, "source": source},
            correlation_id,
            timeout=_SEARCH_WAIT_SECONDS,
            source_agent="api.search",
        )
        results = list((captured or {}).get("results", []))
        return SearchResponse(query=q, results=results)

    return router
