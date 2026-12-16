"""Intent classifier for Atlas AI.

Wraps a scikit-learn Pipeline (TF-IDF features + LinearSVC) trained on the
six Atlas intent datasets. Handles confidence scoring via decision function
distances. Returns "unknown" when the top confidence falls below the threshold.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Final

import joblib
import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.pipeline import Pipeline
from sklearn.svm import LinearSVC

from atlas_ai.nlp.features import build_feature_union
from atlas_ai.nlp.preprocessing import preprocess_to_string

logger = logging.getLogger(__name__)

UNKNOWN_INTENT: Final[str] = "unknown"
DEFAULT_CONFIDENCE_THRESHOLD: Final[float] = 0.40

MODEL_DIR: Final[Path] = Path(__file__).parent / "model"
DEFAULT_MODEL_PATH: Final[Path] = MODEL_DIR / "intent_classifier.joblib"


def _build_pipeline() -> Pipeline:
    """Construct an untrained Pipeline combining features and a calibrated SVM."""
    svm = LinearSVC(C=1.0, max_iter=2000, dual=True)
    calibrated = CalibratedClassifierCV(svm, cv=5, method="sigmoid")
    return Pipeline(
        [
            ("features", build_feature_union()),
            ("classifier", calibrated),
        ]
    )


class IntentClassifier:
    """Classifies raw text into one of the Atlas intents.

    Usage:
        classifier = IntentClassifier.load()
        result = classifier.predict("download this file https://example.com/x.zip")
        print(result.intent, result.confidence)
    """

    def __init__(self, pipeline: Pipeline, threshold: float = DEFAULT_CONFIDENCE_THRESHOLD) -> None:
        self._pipeline = pipeline
        self._threshold = threshold

    @property
    def threshold(self) -> float:
        """Minimum confidence required to return a named intent."""
        return self._threshold

    def predict(self, text: str) -> IntentResult:
        """Classify text and return the top intent with a confidence score.

        Args:
            text: Raw user message.

        Returns:
            IntentResult with intent name, confidence, and all class probabilities.
        """
        processed = preprocess_to_string(text, keep_stop_words=True)
        proba: np.ndarray = self._pipeline.predict_proba([processed])[0]
        classes: list[str] = list(self._pipeline.classes_)
        top_idx: int = int(np.argmax(proba))
        top_confidence: float = float(proba[top_idx])
        top_intent: str = classes[top_idx]

        if top_confidence < self._threshold:
            intent = UNKNOWN_INTENT
        else:
            intent = top_intent

        all_scores: dict[str, float] = {cls: float(proba[i]) for i, cls in enumerate(classes)}
        return IntentResult(
            intent=intent,
            confidence=top_confidence,
            raw_intent=top_intent,
            all_scores=all_scores,
        )

    def save(self, path: Path = DEFAULT_MODEL_PATH) -> None:
        """Serialize the trained pipeline to a joblib file."""
        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self._pipeline, path)
        logger.info("Model saved to %s", path)

    @classmethod
    def load(
        cls,
        path: Path = DEFAULT_MODEL_PATH,
        threshold: float = DEFAULT_CONFIDENCE_THRESHOLD,
    ) -> IntentClassifier:
        """Load a previously serialized pipeline from disk.

        Args:
            path: Location of the joblib model file.
            threshold: Confidence threshold applied at prediction time.

        Returns:
            A ready-to-use IntentClassifier.
        """
        if not path.exists():
            raise FileNotFoundError(
                f"Trained model not found at {path}. "
                "Run scripts/train_nlp.py to generate it."
            )
        pipeline: Pipeline = joblib.load(path)
        return cls(pipeline, threshold=threshold)

    @classmethod
    def train(
        cls,
        texts: list[str],
        labels: list[str],
        threshold: float = DEFAULT_CONFIDENCE_THRESHOLD,
    ) -> IntentClassifier:
        """Train a new classifier from raw texts and intent labels.

        Args:
            texts: Input sentences from the datasets.
            labels: Corresponding intent labels.
            threshold: Confidence threshold applied at prediction time.

        Returns:
            A trained IntentClassifier ready for saving or immediate use.
        """
        processed = [preprocess_to_string(t, keep_stop_words=True) for t in texts]
        pipeline = _build_pipeline()
        pipeline.fit(processed, labels)
        return cls(pipeline, threshold=threshold)


class IntentResult:
    """Container for one classification result."""

    __slots__ = ("intent", "confidence", "raw_intent", "all_scores")

    def __init__(
        self,
        intent: str,
        confidence: float,
        raw_intent: str,
        all_scores: dict[str, float],
    ) -> None:
        self.intent = intent
        self.confidence = confidence
        self.raw_intent = raw_intent
        self.all_scores = all_scores

    def __repr__(self) -> str:
        return (
            f"IntentResult(intent={self.intent!r}, "
            f"confidence={self.confidence:.3f}, "
            f"raw_intent={self.raw_intent!r})"
        )
