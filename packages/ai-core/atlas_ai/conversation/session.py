"""Conversation session model for Atlas AI.

Tracks message history, current intent, and context slots for a single user
session. Supports multi-turn clarification when required slots are missing.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal

from atlas_ai.conversation.slots import Slots

MAX_HISTORY: int = 10

MessageRole = Literal["user", "assistant"]

REQUIRED_SLOTS_BY_INTENT: dict[str, list[str]] = {
    "download_file": ["url"],
    "media_action": [],
    "search_content": [],
    "system_control": [],
    "troubleshoot": [],
    "greet": [],
    "unknown": [],
}

CLARIFICATION_QUESTIONS: dict[str, dict[str, str]] = {
    "download_file": {
        "url": "What URL would you like me to download?",
    },
}


@dataclass
class Message:
    """A single turn in the conversation history."""

    role: MessageRole
    content: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass
class ConversationSession:
    """Full state for one user session.

    Attributes:
        session_id: Unique identifier for this session.
        history: Last N messages in chronological order.
        intent: Most recently classified intent.
        slots: Accumulated context slots from all turns.
        awaiting_slot: Name of the slot we are currently asking about, or None.
        created_at: When the session was created.
        last_active: Timestamp of the most recent message.
    """

    session_id: str
    history: list[Message] = field(default_factory=list)
    intent: str = "unknown"
    slots: Slots = field(default_factory=Slots)
    awaiting_slot: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    last_active: datetime = field(default_factory=lambda: datetime.now(UTC))

    def add_message(self, role: MessageRole, content: str) -> None:
        """Append a message and trim history to MAX_HISTORY."""
        self.history.append(Message(role=role, content=content))
        if len(self.history) > MAX_HISTORY:
            self.history = self.history[-MAX_HISTORY:]
        self.last_active = datetime.now(UTC)

    def update_intent(self, intent: str) -> None:
        """Record the latest classified intent."""
        self.intent = intent

    def merge_slots(self, new_slots: Slots) -> None:
        """Integrate newly extracted slots, overwriting any existing values."""
        self.slots.merge(new_slots)

    def missing_required_slots(self) -> list[str]:
        """Return names of required slots that are not yet filled for the current intent."""
        required = REQUIRED_SLOTS_BY_INTENT.get(self.intent, [])
        slots_dict = self.slots.to_dict()
        return [name for name in required if not slots_dict.get(name)]

    def next_clarification_question(self) -> str | None:
        """Return the clarifying question for the first missing required slot, or None."""
        missing = self.missing_required_slots()
        if not missing:
            self.awaiting_slot = None
            return None
        slot_name = missing[0]
        self.awaiting_slot = slot_name
        questions = CLARIFICATION_QUESTIONS.get(self.intent, {})
        return questions.get(slot_name, f"Could you provide the {slot_name}?")

    def to_dict(self) -> dict[str, object]:
        """Serialize session state for the API response."""
        return {
            "session_id": self.session_id,
            "intent": self.intent,
            "slots": self.slots.to_dict(),
            "awaiting_slot": self.awaiting_slot,
            "history": [
                {
                    "role": msg.role,
                    "content": msg.content,
                    "timestamp": msg.timestamp.isoformat(),
                }
                for msg in self.history
            ],
            "created_at": self.created_at.isoformat(),
            "last_active": self.last_active.isoformat(),
        }
