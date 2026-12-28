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
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from atlas_ai.conversation.session import ConversationSession
from atlas_ai.conversation.slots import Slots, extract_slots
from atlas_ai.conversation.store import SessionStore
from atlas_ai.knowledge.store import KnowledgeStore
from atlas_ai.llm.provider import LLMStatus
from atlas_ai.llm.training_logger import TrainingLogger
from atlas_ai.memory.long_term import LongTermMemory
from atlas_ai.nlp.classifier import UNKNOWN_INTENT, IntentClassifier
from atlas_ai.routing.actions import ActionType, AtlasAction
from atlas_ai.routing.router import RoutingEngine

if TYPE_CHECKING:
    from atlas_ai.llm.provider import LocalLLMProvider
    from atlas_ai.llm.tiny_provider import TinyLLMProvider

logger = logging.getLogger(__name__)

# Tier 1 of the hybrid routing stack: any classified intent at or above this
# confidence executes straight from the NLP classifier without loading a model.
TIER1_CONFIDENCE_THRESHOLD: float = 0.65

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


def _llm_history(session: ConversationSession, message: str) -> list[dict[str, str]]:
    """Build the LLM message list from the recent session turns."""
    history = session.history[-8:]
    llm_messages = [
        {"role": m.role, "content": m.content}
        for m in history
        if m.role in ("user", "assistant")
    ]
    if not llm_messages or llm_messages[-1]["content"] != message:
        llm_messages.append({"role": "user", "content": message})
    return llm_messages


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
    ai_tier: str = "fallback"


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
        tiny_provider: TinyLLMProvider | None = None,
        training_log_path: Path | None = None,
    ) -> None:
        self._classifier = classifier
        self._sessions = session_store
        self._knowledge = knowledge
        self._memory = long_term_memory
        self._router = RoutingEngine(knowledge)
        self._llm = llm_provider
        self._tiny = tiny_provider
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
    def tiny_llm(self) -> TinyLLMProvider | None:
        """The Tier 2 tiny provider, or None when chat runs dataset-only."""
        return self._tiny

    @property
    def training_logger(self) -> TrainingLogger | None:
        """The fallback training sample logger, when configured."""
        return self._training_logger

    def llm_status(self) -> dict[str, object] | None:
        """Status payload of the LLM provider, or None when not configured."""
        if self._llm is None:
            return None
        return self._llm.status_info()

    def tiny_llm_status(self) -> dict[str, object] | None:
        """Status payload of the Tier 2 tiny provider, or None."""
        if self._tiny is None:
            return None
        return self._tiny.status_info()

    def reload_knowledge(self) -> int:
        """Reload the knowledge files from disk; returns the entry count."""
        return self._knowledge.reload()

    def start_bt_seeding(self) -> None:
        """Ask the model providers to seed their downloaded files (opt-in).

        Off-thread so a Settings toggle can trigger seeding without blocking
        the API request; providers log and continue when seeding is
        unavailable.
        """
        providers: list[LocalLLMProvider | TinyLLMProvider] = [
            p for p in (self._llm, self._tiny) if p is not None
        ]
        for provider in providers:
            thread = threading.Thread(
                target=provider.start_bt_seeding, daemon=True
            )
            thread.start()

    def stop_bt_seeding(self) -> None:
        """Stop the seeders when the user turns the toggle off; never blocks."""
        providers: list[LocalLLMProvider | TinyLLMProvider] = [
            p for p in (self._llm, self._tiny) if p is not None
        ]
        for provider in providers:
            thread = threading.Thread(
                target=provider.stop_bt_seeding, daemon=True
            )
            thread.start()

    def bt_seed_magnet(self) -> str | None:
        """Magnet URI of the generated model swarm, for manual sharing."""
        for provider in (self._llm, self._tiny):
            if provider is None:
                continue
            magnet = provider.bt_seed_magnet()
            if magnet:
                return magnet
        return None


    async def run(
        self,
        session_id: str,
        message: str,
        *,
        prefer_tiny_routing: bool = False,
    ) -> PipelineResult:
        """Execute the full pipeline for one user message.

        Flow:
        1. Always run the NLP classifier to extract intent + slots (needed for
           structured actions regardless of which path generates the reply).
        2. ``prefer_tiny_routing`` (quick command path) runs the hybrid stack:
           Tier 1 classifier -> Tier 2 tiny model -> Tier 3 Groq (escalated by
           the API layer). No LLM is touched when Tier 1 is confident.
        3. Otherwise (AI drawer path) the LLM is PRIMARY: Phi-4 Mini replies
           naturally, and the rule router stays the FALLBACK. Every fallback
           exchange is recorded as a training sample.
        4. Structured actions (download, pause, etc.) are always executed from
           the router result, even when an LLM generated the conversational reply.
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

        # --- Step 2: pick the reply source ---
        llm_reply: str | None = None
        used_llm = False
        used_fallback = False
        reply: str = fallback_reply
        ai_tier = "fallback"

        llm_is_live = (
            self._llm is not None
            and hasattr(self._llm, "_status")
            and self._llm._status == LLMStatus.READY  # noqa: SLF001
        )

        if prefer_tiny_routing and not clarification_needed:
            tier1_hit = (
                intent != UNKNOWN_INTENT
                and confidence >= TIER1_CONFIDENCE_THRESHOLD
                and action.action_type != ActionType.UNKNOWN
            )
            if tier1_hit:
                # Tier 1: the classifier already resolved a known intent with
                # high confidence, so no model is loaded or called at all.
                logger.info(
                    "ai tier1=nlp session=%s intent=%s confidence=%.3f message=%r",
                    session_id,
                    intent,
                    confidence,
                    message,
                )
                return PipelineResult(
                    intent=intent,
                    confidence=confidence,
                    action=action,
                    reply=reply,
                    clarification_needed=False,
                    clarification_question=None,
                    session=session,
                    knowledge_snippets=knowledge_snippets,
                    llm_reply=None,
                    used_llm=False,
                    used_fallback=False,
                    ai_tier="tier1_nlp",
                )

            # Tier 2: the tiny Qwen model answers phrasing the classifier
            # missed. Groq (Tier 3) escalation happens in the API layer.
            # Tier 2 counts only when the tiny model is actually ready; while
            # it downloads or sits in ERROR the ready primary model answers
            # instead, so unknown phrasing never degrades to the canned list
            # for the whole download window.
            tiny_is_live = (
                self._tiny is not None
                and getattr(self._tiny, "_status", None) == LLMStatus.READY
            )
            if self._tiny is not None and tiny_is_live:
                try:
                    llm_messages = _llm_history(session, message)
                    llm_reply = await self._tiny.chat(llm_messages)
                    reply = llm_reply
                    used_llm = True
                    ai_tier = "tier2_tiny"
                    logger.info(
                        "ai tier2=tiny session=%s ready=%s message=%r",
                        session_id,
                        tiny_is_live,
                        message,
                    )
                except Exception as exc:
                    logger.warning("tiny LLM call failed, using dataset fallback: %s", exc)
                    reply = fallback_reply
                    used_fallback = True
                    ai_tier = "tier2_tiny_error"
                    if self._training_logger:
                        self._training_logger.record(
                            user_message=message,
                            intent=intent,
                            reply=fallback_reply,
                            confidence=confidence,
                            source="fallback_tiny_error",
                        )
            elif self._tiny is not None and self._llm is None:
                # No tiny model ready and no primary model either: surface the
                # tiny provider's live status reply (this also kicks off the
                # first download) instead of a silent canned fallback.
                try:
                    llm_messages = _llm_history(session, message)
                    llm_reply = await self._tiny.chat(llm_messages)
                    reply = llm_reply
                    used_fallback = True
                    ai_tier = "tier2_tiny_unavailable"
                    if self._training_logger:
                        self._training_logger.record(
                            user_message=message,
                            intent=intent,
                            reply=fallback_reply,
                            confidence=confidence,
                            source="fallback_tiny_unavailable",
                        )
                    logger.info(
                        "ai tier2=tiny unavailable session=%s message=%r",
                        session_id,
                        message,
                    )
                except Exception as exc:
                    logger.warning("tiny LLM call failed, using dataset fallback: %s", exc)
                    reply = fallback_reply
                    used_fallback = True
                    ai_tier = "tier2_tiny_error"
                    if self._training_logger:
                        self._training_logger.record(
                            user_message=message,
                            intent=intent,
                            reply=fallback_reply,
                            confidence=confidence,
                            source="fallback_tiny_error",
                        )
            elif self._llm is not None:
                llm_messages = _llm_history(session, message)
                try:
                    llm_reply = await self._llm.chat(llm_messages)
                    reply = llm_reply
                    if llm_is_live:
                        used_llm = True
                        ai_tier = "llm"
                    else:
                        used_fallback = True
                        ai_tier = "llm_unavailable"
                        if self._training_logger:
                            self._training_logger.record(
                                user_message=message,
                                intent=intent,
                                reply=fallback_reply,
                                confidence=confidence,
                                source="fallback_llm_unavailable",
                            )
                except Exception as exc:
                    logger.warning("LLM call failed, using dataset fallback: %s", exc)
                    reply = fallback_reply
                    used_fallback = True
                    ai_tier = "llm_error"
                    if self._training_logger:
                        self._training_logger.record(
                            user_message=message,
                            intent=intent,
                            reply=fallback_reply,
                            confidence=confidence,
                            source="fallback_llm_error",
                        )
            else:
                used_fallback = True
                if self._training_logger:
                    self._training_logger.record(
                        user_message=message,
                        intent=intent,
                        reply=fallback_reply,
                        confidence=confidence,
                        source="fallback_no_llm",
                    )
        elif self._llm is not None and not clarification_needed:
            # AI drawer path: the full Phi-4 Mini model stays PRIMARY.
            llm_messages = _llm_history(session, message)
            try:
                llm_reply = await self._llm.chat(llm_messages)
                # LLM returns a status/progress message when not ready yet
                # (not_downloaded, downloading, loading, error) -- those are
                # informational, not actual replies, so we still use them but
                # mark as fallback for training purposes
                if llm_is_live:
                    reply = llm_reply
                    used_llm = True
                    ai_tier = "llm"
                else:
                    # LLM told us its status -- show it, but also log fallback
                    reply = llm_reply
                    used_fallback = True
                    ai_tier = "llm_unavailable"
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
                ai_tier = "llm_error"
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
            ai_tier=ai_tier,
        )

    @classmethod
    def build(
        cls,
        model_path: Path,
        memory_db_path: Path,
        session_ttl_seconds: int = 1800,
        llm_provider: LocalLLMProvider | None = None,
        tiny_provider: TinyLLMProvider | None = None,
        training_log_path: Path | None = None,
    ) -> AIPipeline:
        """Convenience factory that loads all components from disk.

        Args:
            model_path: Path to the trained joblib sklearn model file.
            memory_db_path: Path to the SQLite preferences database.
            session_ttl_seconds: Session idle timeout.
            llm_provider: Optional LocalLLMProvider for conversational replies
                (Phi-4 Mini; the primary model of the AI drawer).
            tiny_provider: Optional Tier 2 TinyLLMProvider (Qwen2.5-0.5B)
                used for quick command routing outside the drawer.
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
            tiny_provider=tiny_provider,
            training_log_path=training_log_path,
        )
