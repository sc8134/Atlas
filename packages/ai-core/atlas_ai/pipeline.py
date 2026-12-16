"""AI pipeline: orchestrates NLP, conversation, memory, knowledge, and routing.

This module is the single entry point for the API layer. It runs the full
pipeline and returns a structured PipelineResult with no FastAPI imports.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

from atlas_ai.conversation.session import ConversationSession
from atlas_ai.conversation.slots import Slots, extract_slots
from atlas_ai.conversation.store import SessionStore
from atlas_ai.knowledge.store import KnowledgeStore
from atlas_ai.memory.long_term import LongTermMemory
from atlas_ai.nlp.classifier import IntentClassifier
from atlas_ai.routing.actions import AtlasAction
from atlas_ai.routing.router import RoutingEngine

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


class AIPipeline:
    """Runs the full Atlas AI pipeline on a single user message.

    Wires together: session store, intent classifier, slot extractor,
    long-term memory, knowledge base, and routing engine.

    Args:
        classifier: Trained IntentClassifier.
        session_store: In-memory session store.
        knowledge: Loaded KnowledgeStore.
        long_term_memory: SQLite-backed preference store.
    """

    def __init__(
        self,
        classifier: IntentClassifier,
        session_store: SessionStore,
        knowledge: KnowledgeStore,
        long_term_memory: LongTermMemory,
    ) -> None:
        self._classifier = classifier
        self._sessions = session_store
        self._knowledge = knowledge
        self._memory = long_term_memory
        self._router = RoutingEngine(knowledge)

    def run(self, session_id: str, message: str) -> PipelineResult:
        """Execute the full pipeline for one user message.

        Args:
            session_id: Unique session identifier from the caller.
            message: Raw user input text.

        Returns:
            PipelineResult with intent, action, reply, and session state.
        """
        session = self._sessions.get_or_create(session_id)
        session.add_message("user", message)

        # Apply explicit preference statement before reading prefs
        self._memory.apply_explicit_preference(message)
        prefs = self._memory.inject_context()

        augmented_message = message
        if prefs:
            context_parts = [f"{k}={v}" for k, v in prefs.items()]
            augmented_message = message + " " + " ".join(context_parts)

        result = self._classifier.predict(augmented_message)
        intent = result.intent
        confidence = result.confidence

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
            # Resolve contextual references ("do the same for this", etc.)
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

        if clarification_needed:
            action = self._router.route(session.intent, session.slots, message)
            reply = clarification_question or ""
        else:
            action = self._router.route(session.intent, session.slots, message)
            reply = action.reply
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
        )

    @classmethod
    def build(
        cls,
        model_path: Path,
        memory_db_path: Path,
        session_ttl_seconds: int = 1800,
    ) -> AIPipeline:
        """Convenience factory that loads all components from disk.

        Args:
            model_path: Path to the trained joblib model file.
            memory_db_path: Path to the SQLite preferences database.
            session_ttl_seconds: Session idle timeout.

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
        )
