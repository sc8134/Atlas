"""AI chat endpoints for the Atlas service API.

POST /api/v1/ai/chat   -- run the full AI pipeline on a user message
GET  /api/v1/ai/sessions/{session_id}  -- return session history and slots
DELETE /api/v1/ai/sessions/{session_id} -- clear the session
POST /api/v1/ai/knowledge/reload  -- reload knowledge files from disk

StartDownload and SearchContent actions are routed through the message bus
rather than calling DownloadService directly. The endpoint waits up to 10 s
for a reply keyed by correlation_id.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from typing import TYPE_CHECKING, Any

from atlas_ai.pipeline import AIPipeline
from atlas_ai.routing.actions import (
    ActionType,
    CancelDownloadAction,
    PauseDownloadAction,
    QueueControlAction,
    ResumeDownloadAction,
    RetryDownloadAction,
    SearchContentAction,
    StartDownloadAction,
)
from fastapi import APIRouter, status
from pydantic import BaseModel, Field

from atlas_service.domain.downloads import DownloadPriority
from atlas_service.domain.errors import DownloadNotFoundError, DownloadStateError

if TYPE_CHECKING:
    from atlas_agents.bus.message_bus import MessageBus

    from atlas_service.application.download_service import DownloadService

logger = logging.getLogger(__name__)

CONFIDENCE_THRESHOLD: float = 0.65
AUTO_ENQUEUE_CONFIDENCE_THRESHOLD: float = 0.85

LOW_CONF_ACTIONS_LIST = (
    "StartDownload: download a file from a URL",
    "PauseDownload: pause an active download",
    "ResumeDownload: resume a paused download",
    "CancelDownload: cancel a download",
    "RetryDownload: retry a failed download",
    "QueueControl: pause all, resume all, or clear queue",
    "SystemStatus: show queue and service status",
)

COMING_SOON_REPLY = (
    "That feature is coming in a future phase. "
    "Currently Atlas can download, pause, resume, cancel, and retry downloads."
)

UNKNOWN_REPLY = (
    "I'm not sure what you need. Here is what I can do:\n"
    + "\n".join(f"  {item}" for item in LOW_CONF_ACTIONS_LIST)
)


class ChatRequest(BaseModel):
    """Body accepted by the chat endpoint."""

    session_id: str = Field(..., min_length=1, max_length=200)
    message: str = Field(..., min_length=1, max_length=2000)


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


class LLMStatusResponse(BaseModel):
    """Current state of the local LLM provider."""

    status: str
    model: str
    ready: bool
    download_progress: float
    error: str | None
    groq_available: bool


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


def ai_router(pipeline: AIPipeline, downloads: DownloadService, bus: MessageBus) -> APIRouter:
    """Build the AI router around a fully initialized AIPipeline."""

    router = APIRouter(prefix="/ai", tags=["ai"])

    @router.post("/chat", response_model=ChatResponse, status_code=status.HTTP_200_OK)
    async def chat(payload: ChatRequest) -> ChatResponse:
        """Run the full AI pipeline and return the structured response."""
        result = await pipeline.run(payload.session_id, payload.message)

        reply = result.reply
        download_card: DownloadCardData | None = None
        action = result.action
        action_type_str = action.action_type.value

        if result.confidence < CONFIDENCE_THRESHOLD and not result.clarification_needed:
            logger.info(
                "low-confidence classification: session=%s intent=%s confidence=%.3f message=%r",
                payload.session_id,
                result.intent,
                result.confidence,
                payload.message,
            )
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
                used_llm=False,
            )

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
                used_llm=False,
            )

        if action.action_type == ActionType.START_DOWNLOAD:
            assert isinstance(action, StartDownloadAction)
            if result.confidence >= AUTO_ENQUEUE_CONFIDENCE_THRESHOLD and action.url:
                try:
                    priority = DownloadPriority(action.priority)
                except ValueError:
                    priority = DownloadPriority.NORMAL

                correlation_id = uuid.uuid4().hex

                # Publish to the bus; DownloadAgent handles it from here
                await bus.publish(
                    "command.download.start",
                    {
                        "url": action.url,
                        "priority": priority.value,
                        "format_option": action.format,
                        "engine_hint": action.engine_hint,
                    },
                    source_agent="ai.chat",
                    correlation_id=correlation_id,
                    idempotency_key=f"dl:{action.url}:{correlation_id}",
                )

                # Wait up to 10 s for event.download.started from the agent
                started_payload: dict[str, Any] = {}
                reply_event = asyncio.Event()

                async def _capture(env: Any) -> None:
                    if env.correlation_id == correlation_id:
                        started_payload.update(env.payload)
                        reply_event.set()

                bus.subscribe("event.download.started", _capture)
                try:
                    await asyncio.wait_for(reply_event.wait(), timeout=10.0)
                    download_id = started_payload.get("download_id", "")
                    reply = (
                        f"Download queued successfully. "
                        f"ID: {download_id}, URL: {action.url}."
                    )
                    if action.engine_hint:
                        pipeline._memory.record_successful_download(
                            action.url, action.engine_hint, action.quality
                        )
                except TimeoutError:
                    reply = (
                        f"Download queued for {action.url} but could not confirm start "
                        "within 10 seconds. It may still be processing."
                    )
                finally:
                    bus.unsubscribe("event.download.started", _capture)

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
                count = downloads.pause_all()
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

        elif action.action_type in (ActionType.MEDIA_CONVERT, ActionType.SEARCH_CONTENT):
            if action.action_type == ActionType.SEARCH_CONTENT:
                assert isinstance(action, SearchContentAction)
                correlation_id = uuid.uuid4().hex
                await bus.publish(
                    "command.search.query",
                    {"query": action.query},
                    source_agent="ai.chat",
                    correlation_id=correlation_id,
                )
                search_reply: dict[str, Any] = {}
                reply_event2 = asyncio.Event()

                async def _capture_search(env: Any) -> None:
                    if env.correlation_id == correlation_id:
                        search_reply.update(env.payload)
                        reply_event2.set()

                bus.subscribe("event.search.completed", _capture_search)
                try:
                    await asyncio.wait_for(reply_event2.wait(), timeout=10.0)
                    results = search_reply.get("results", [])
                    if results:
                        lines = [f"Found {len(results)} result(s):"]
                        for r in results[:5]:
                            lines.append(f"  - {r.get('title', 'Result')}: {r.get('url', '')}")
                        reply = "\n".join(lines)
                    else:
                        reply = "No search results found."
                except TimeoutError:
                    reply = "Search timed out. Try again in a moment."
                finally:
                    bus.unsubscribe("event.search.completed", _capture_search)
            else:
                reply = COMING_SOON_REPLY

        elif action.action_type == ActionType.UNKNOWN:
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
            used_llm=result.used_llm,
            used_fallback=result.used_fallback,
        )

    @router.get("/llm/status", response_model=LLMStatusResponse)
    async def llm_status() -> LLMStatusResponse:
        """Return the current state of the local LLM provider."""
        llm = getattr(pipeline, "_llm", None)
        if llm is None:
            return LLMStatusResponse(
                status="disabled",
                model="none",
                ready=False,
                download_progress=0.0,
                error=None,
                groq_available=False,
            )
        info = llm.status_info()
        return LLMStatusResponse(
            status=str(info["status"]),
            model=str(info["model"]),
            ready=bool(info["ready"]),
            download_progress=float(str(info["download_progress"])),
            error=info["error"] if info["error"] else None,
            groq_available=bool(info["groq_available"]),
        )

    @router.post("/llm/init")
    async def init_llm() -> dict[str, str]:
        """Trigger the LLM download and load in the background."""
        llm = getattr(pipeline, "_llm", None)
        if llm is None:
            return {"status": "disabled", "message": "LLM provider not configured"}
        await llm.ensure_ready()
        return {"status": "triggered", "message": "LLM initialisation started in background"}

    @router.get("/training/stats")
    async def training_stats() -> dict[str, object]:
        """Return stats on collected training samples from dataset fallbacks."""
        tl = getattr(pipeline, "_training_logger", None)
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
        session = pipeline._sessions.get_or_create(session_id)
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

    @router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
    async def delete_session(session_id: str) -> None:
        """Clear the specified session."""
        pipeline._sessions.delete(session_id)

    @router.post("/knowledge/reload", response_model=KnowledgeReloadResponse)
    async def reload_knowledge() -> KnowledgeReloadResponse:
        """Reload all knowledge files from disk without restarting the service."""
        try:
            pipeline._knowledge._entries.clear()
            pipeline._knowledge._entry_texts.clear()
            pipeline._knowledge._idf.clear()
            pipeline._knowledge._load()
            pipeline._knowledge._build_idf()
            count = len(pipeline._knowledge._entries)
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
