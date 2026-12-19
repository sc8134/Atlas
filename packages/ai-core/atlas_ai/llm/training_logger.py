"""Training sample logger for continuous dataset improvement.

Every time the NLP classifier+router handles a message as a fallback
(because the LLM was unavailable), the exchange is recorded as a training
sample. When the LLM or classifier is next fine-tuned or retrained, these
samples make it more accurate for Atlas-specific conversations.

Format: JSON Lines -- one sample per line.
  {"input": "...", "intent": "...", "reply": "...", "confidence": 0.9, "source": "fallback"}
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


class TrainingLogger:
    """Appends training samples to a JSONL file in the data directory."""

    def __init__(self, log_path: Path) -> None:
        self._path = log_path
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def record(
        self,
        user_message: str,
        intent: str,
        reply: str,
        confidence: float,
        source: str = "fallback",
    ) -> None:
        """Append one training sample to the log file.

        Args:
            user_message: Raw user input that triggered the fallback.
            intent: Intent the classifier predicted.
            reply: The rule-based reply that was sent back.
            confidence: Classifier confidence score.
            source: "fallback" when dataset handled it, "llm" when LLM handled it.
        """
        sample = {
            "input": user_message,
            "intent": intent,
            "reply": reply,
            "confidence": round(confidence, 4),
            "source": source,
        }
        try:
            with self._path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(sample, ensure_ascii=False) + "\n")
        except OSError as exc:
            logger.warning("failed to write training sample: %s", exc)

    def count(self) -> int:
        """Return the number of training samples collected so far."""
        if not self._path.is_file():
            return 0
        try:
            with self._path.open(encoding="utf-8") as fh:
                return sum(1 for line in fh if line.strip())
        except OSError:
            return 0
