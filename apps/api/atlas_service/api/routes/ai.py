"""AI chat endpoints for the Atlas service API.

POST /api/v1/ai/chat   -- run the full AI pipeline on a user message
GET  /api/v1/ai/sessions/{session_id}  -- return session history and slots
DELETE /api/v1/ai/sessions/{session_id} -- clear the session

The route handler is the only place that imports both atlas_service and
atlas_ai. All atlas_ai types are free of FastAPI imports.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from atlas_ai.pipeline import AIPipeline
from atlas_ai.routing.actions import ActionType, StartDownloadAction
from fastapi import APIRouter, status
from pydantic import BaseModel, Field

from atlas_service.api.schemas import download_response
from atlas_service.domain.downloads import DownloadPriority

if TYPE_CHECKING:
    from atlas_service.application.download_service import DownloadService

logger = logging.getLogger(__name__)

AUTO_ENQUEUE_CONFIDENCE_THRESHOLD: float = 0.85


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


class SessionResponse(BaseModel):
    """Full session state returned by the GET session endpoint."""

    session_id: str
    intent: str
    slots: dict[str, Any]
    awaiting_slot: str | None
    history: list[dict[str, Any]]
    created_at: str
    last_active: str


def ai_router(pipeline: AIPipeline, downloads: DownloadService) -> APIRouter:
    """Build the AI router around a fully initialized AIPipeline."""

    router = APIRouter(prefix="/ai", tags=["ai"])

    @router.post("/chat", response_model=ChatResponse, status_code=status.HTTP_200_OK)
    async def chat(payload: ChatRequest) -> ChatResponse:
        """Run the full AI pipeline and return the structured response.

        When the action is StartDownload, confidence is >= 0.85, and all
        required slots are filled, the download is enqueued automatically.
        """
        result = pipeline.run(payload.session_id, payload.message)

        download_card: DownloadCardData | None = None

        if (
            result.action.action_type == ActionType.START_DOWNLOAD
            and result.confidence >= AUTO_ENQUEUE_CONFIDENCE_THRESHOLD
            and not result.clarification_needed
        ):
            action = result.action
            assert isinstance(action, StartDownloadAction)
            try:
                priority = DownloadPriority(action.priority)
            except ValueError:
                priority = DownloadPriority.NORMAL
            try:
                download = downloads.enqueue(
                    action.url,
                    priority,
                    action.format,
                )
                dr = download_response(download)
                download_card = DownloadCardData(
                    download_id=dr.download_id,
                    filename=dr.filename,
                    engine=action.engine_hint,
                    priority=dr.priority,
                )
                result.action.reply += f" Download queued with ID {dr.download_id}."
            except Exception as exc:
                logger.warning("Auto-enqueue failed: %s", exc)

        return ChatResponse(
            intent=result.intent,
            confidence=result.confidence,
            action_type=result.action.action_type.value,
            reply=result.action.reply if not result.clarification_needed else result.reply,
            clarification_needed=result.clarification_needed,
            clarification_question=result.clarification_question,
            download_card=download_card,
            session_id=payload.session_id,
        )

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

    return router
