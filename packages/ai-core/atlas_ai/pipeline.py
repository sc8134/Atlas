"""AI pipeline: orchestrates NLP, conversation, memory, knowledge, routing, and local LLM.

This module is the single entry point for the API layer.

Priority order
--------------
1. LLM (PRIMARY): Phi-4 Mini with Atlas knowledge dataset in system prompt.
   Handles ALL messages naturally and fluently when available.

2. NLP Classifier + Rule Router (FALLBACK): kicks in only when the LLM is
   unavailable (downloading, loading, error). Uses our trained dataset to give
   a structured reply. Every fallback exchange is recorded as a training sample
   so the dataset improves continuously and the classifier becomes more accurate
   over time (and feeds future LLM fine-tuning).

Structured intents (download, pause, cancel etc.) always go through the router
regardless of which path replied, so download actions are always executed.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from atlas_ai.conversation.session import ConversationSession
from atlas_ai.conversation.slots import Slots, extract_slots
from atlas_ai.conversation.store import SessionStore
from atlas_ai.knowledge.store import KnowledgeStore
from atlas_ai.llm.training_logger import TrainingLogger
from atlas_ai.memory.long_term import LongTermMemory
from atlas_ai.nlp.classifier import IntentClassifier
from atlas_ai.routing.actions import AtlasAction
from atlas_ai.routing.router import RoutingEngine

if TYPE_CHECKING:
    from atlas_ai.llm.provider import LocalLLMProvider

logger = logging.getLogger(__name__)

_SAME_LINK_RE = re.compile(
    r"\b(do the same|same thing|same for|repeat|again|also)\b",
    re.I,
)


def _resolve_context_references(
    message: str,
    slots: Slots,
    session: ConversationSession,
) -> Slots:
    """Fill empty slots from session history when the user refers back.

    Handles phrases like 'do the same for this link' or 'also download this'.
    When the user says 'do the same' without a new URL, the previous URL is
    reused from the session context.
    """
    lower = message.lower()
    if _SAME_LINK_RE.search(lower) and not slots.url and session.slots.url:
        new_url = extract_slots(message).url
        if not new_url:
            slots.url = session.slots.url
    return slots


@dataclass
class PipelineResult:
    """Full result of one AI pipeline run."""

    intent: str
    confidence: float
    action: AtlasAction
    reply: str
    clarification_needed: bool
    clarification_question: str | None
    session: ConversationSession
    knowledge_snippets: list[dict[str, object]] = field(default_factory=list)
    llm_reply: str | None = None
    used_llm: bool = False
    used_fallback: bool = False


class AIPipeline:
    """Full Atlas AI pipeline.

    LLM is PRIMARY. NLP classifier + router is the FALLBACK.
    Every fallback exchange is logged as a training sample.
    """

    def __init__(
        self,
        classifier: IntentClassifier,
        session_store: SessionStore,
        knowledge: KnowledgeStore,
        long_term_memory: LongTermMemory,
        llm_provider: LocalLLMProvider | None = None,
        training_log_path: Path | None = None,
    ) -> None:
        self._classifier = classifier
        self._sessions = session_store
        self._knowledge = knowledge
        self._memory = long_term_memory
        self._router = RoutingEngine(knowledge)
        self._llm = llm_provider
        self._training_logger = (
            TrainingLogger(training_log_path)
            if training_log_path
            else None
        )

    # ------------------------------------------------------------------
    # Public accessors for the API layer
    # ------------------------------------------------------------------

    @property
    def llm(self) -> LocalLLMProvider | None:
        """The configured LLM provider, or None when chat runs dataset-only."""
        return self._llm

    @property
    def memory(self) -> LongTermMemory:
        """The long-term preference and learned-engine store."""
        return self._memory

    @property
    def sessions(self) -> SessionStore:
        """The conversation session store."""
        return self._sessions

    @property
    def training_logger(self) -> TrainingLogger | None:
        """The fallback training sample logger, when configured."""
        return self._training_logger

    def llm_status(self) -> dict[str, object] | None:
        """Status payload of the LLM provider, or None when not configured."""
        if self._llm is None:
            return None
        return self._llm.status_info()

    def reload_knowledge(self) -> int:
        """Reload the knowledge files from disk; returns the entry count."""
        return self._knowledge.reload()


    async def run(self, session_id: str, message: str) -> PipelineResult:
        """Execute the full pipeline for one user message.

        Flow:
        1. Always run the NLP classifier to extract intent + slots (needed for
           structured actions regardless of which path generates the reply).
        2. If LLM is available → LLM generates the reply (PRIMARY).
        3. If LLM is unavailable → rule-based router generates the reply (FALLBACK)
           and the exchange is recorded as a training sample.
        4. Structured actions (download, pause, etc.) are always executed from
           the router result, even when LLM generated the conversational reply.
        """
        session = self._sessions.get_or_create(session_id)
        session.add_message("user", message)

        # --- Step 1: NLP classifier (always runs for slot extraction + action routing) ---
        self._memory.apply_explicit_preference(message)
        prefs = self._memory.inject_context()

        augmented = message
        if prefs:
            augmented = message + " " + " ".join(f"{k}={v}" for k, v in prefs.items())

        clf_result = self._classifier.predict(augmented)
        intent = clf_result.intent
        confidence = clf_result.confidence

        if session.awaiting_slot:
            new_slots = extract_slots(message)
            slot_name = session.awaiting_slot
            if slot_name == "url" and new_slots.url:
                session.slots.url = new_slots.url
                session.awaiting_slot = None
            else:
                session.merge_slots(new_slots)
        else:
            new_slots = extract_slots(message)
            new_slots = _resolve_context_references(message, new_slots, session)
            session.update_intent(intent)
            session.merge_slots(new_slots)

        if prefs.get("default_priority") and not session.slots.priority:
            session.slots.priority = prefs["default_priority"]
        if prefs.get("preferred_engine") and not session.slots.engine_hint:
            session.slots.engine_hint = prefs["preferred_engine"]

        knowledge_snippets = self._knowledge.retrieve(message, top_k=2)
        clarification_question = session.next_clarification_question()
        clarification_needed = clarification_question is not None

        # Rule-based action (always computed -- needed to execute downloads etc.)
        action = self._router.route(session.intent, session.slots, message)
        fallback_reply: str = (
            clarification_question if clarification_needed else action.reply
        ) or action.reply

        # --- Step 2: Try LLM first (PRIMARY) ---
        llm_reply: str | None = None
        used_llm = False
        used_fallback = False
        reply: str = fallback_reply

        from atlas_ai.llm.provider import LLMStatus  # noqa: PLC0415

        llm_is_live = (
            self._llm is not None
            and hasattr(self._llm, "_status")
            and self._llm._status == LLMStatus.READY  # noqa: SLF001
        )

        if self._llm is not None and not clarification_needed:
            # Build conversation history for the LLM
            history = session.history[-8:]
            llm_messages = [
                {"role": m.role, "content": m.content}
                for m in history
                if m.role in ("user", "assistant")
            ]
            if not llm_messages or llm_messages[-1]["content"] != message:
                llm_messages.append({"role": "user", "content": message})

            try:
                llm_reply = await self._llm.chat(llm_messages)
                # LLM returns a status/progress message when not ready yet
                # (not_downloaded, downloading, loading, error) -- those are
                # informational, not actual replies, so we still use them but
                # mark as fallback for training purposes
                if llm_is_live:
                    reply = llm_reply
                    used_llm = True
                else:
                    # LLM told us its status -- show it, but also log fallback
                    reply = llm_reply
                    used_fallback = True
                    if self._training_logger:
                        self._training_logger.record(
                            user_message=message,
                            intent=intent,
                            reply=fallback_reply,
                            confidence=confidence,
                            source="fallback_llm_unavailable",
                        )
            except Exception as exc:
                # LLM failed -- use dataset reply and log
                logger.warning("LLM call failed, using dataset fallback: %s", exc)
                reply = fallback_reply
                used_fallback = True
                if self._training_logger:
                    self._training_logger.record(
                        user_message=message,
                        intent=intent,
                        reply=fallback_reply,
                        confidence=confidence,
                        source="fallback_llm_error",
                    )
        else:
            # LLM not ready: routing to NLP classifier fallback
            used_fallback = True
            if self._training_logger and not clarification_needed:
                self._training_logger.record(
                    user_message=message,
                    intent=intent,
                    reply=fallback_reply,
                    confidence=confidence,
                    source="fallback_no_llm",
                )

        if not clarification_needed:
            session.add_message("assistant", reply)

        return PipelineResult(
            intent=intent,
            confidence=confidence,
            action=action,
            reply=reply,
            clarification_needed=clarification_needed,
            clarification_question=clarification_question,
            session=session,
            knowledge_snippets=knowledge_snippets,
            llm_reply=llm_reply,
            used_llm=used_llm,
            used_fallback=used_fallback,
        )

    @classmethod
    def build(
        cls,
        model_path: Path,
        memory_db_path: Path,
        session_ttl_seconds: int = 1800,
        llm_provider: LocalLLMProvider | None = None,
        training_log_path: Path | None = None,
    ) -> AIPipeline:
        """Convenience factory that loads all components from disk.

        Args:
            model_path: Path to the trained joblib sklearn model file.
            memory_db_path: Path to the SQLite preferences database.
            session_ttl_seconds: Session idle timeout.
            llm_provider: Optional LocalLLMProvider for conversational replies.
            training_log_path: Path to the JSONL training sample log file.
                Every dataset-fallback exchange is appended here so the
                classifier can be retrained with real user data.

        Returns:
            A fully initialized AIPipeline.
        """
        classifier = IntentClassifier.load(model_path)
        session_store = SessionStore(ttl_seconds=session_ttl_seconds)
        knowledge = KnowledgeStore()
        long_term_memory = LongTermMemory(memory_db_path)
        return cls(
            classifier=classifier,
            session_store=session_store,
            knowledge=knowledge,
            long_term_memory=long_term_memory,
            llm_provider=llm_provider,
            training_log_path=training_log_path,
        )
