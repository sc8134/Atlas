"""Train the Atlas NLP intent classifier and save it as a joblib model.

Usage:
    python scripts/train_nlp.py

The script loads all six intent datasets from datasets/, trains a
scikit-learn Pipeline (TF-IDF features + calibrated LinearSVC), prints
the cross-validated accuracy, and saves the model to
packages/ai-core/atlas_ai/nlp/model/intent_classifier.joblib.

Run this script before building the PyInstaller executable so the trained
model is available for bundling.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# Extend sys.path before importing project packages so the script works
# both from an installed editable package and a bare source checkout.
_REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO_ROOT / "packages" / "ai-core"))
sys.path.insert(0, str(_REPO_ROOT / "apps" / "api"))

from atlas_ai.nlp.classifier import DEFAULT_MODEL_PATH, IntentClassifier, _build_pipeline  # noqa: E402
from atlas_ai.nlp.features import build_feature_union  # noqa: F401, E402
from atlas_ai.nlp.preprocessing import preprocess_to_string  # noqa: E402
from sklearn.model_selection import cross_val_score, train_test_split  # noqa: E402

REPO_ROOT = _REPO_ROOT
DATASET_DIR = REPO_ROOT / "datasets"
DATASET_FILES = [
    "greetings.json",
    "download_commands.json",
    "media_commands.json",
    "search_commands.json",
    "system_commands.json",
    "troubleshooting_commands.json",
]


def load_datasets() -> tuple[list[str], list[str]]:
    """Load all intent datasets and return (texts, labels) lists."""
    texts: list[str] = []
    labels: list[str] = []
    for filename in DATASET_FILES:
        path = DATASET_DIR / filename
        if not path.exists():
            print(f"WARNING: Dataset file not found: {path}", file=sys.stderr)
            continue
        with path.open(encoding="utf-8") as fh:
            entries = json.load(fh)
        file_texts = [entry["input"] for entry in entries]
        file_labels = [entry["intent"] for entry in entries]
        texts.extend(file_texts)
        labels.extend(file_labels)
        print(f"Loaded {len(file_texts)} examples from {filename}")
    return texts, labels


def main() -> None:
    """Main training entry point."""
    print("Loading datasets...")
    texts, labels = load_datasets()
    if not texts:
        print("ERROR: No dataset entries found. Aborting.", file=sys.stderr)
        sys.exit(1)

    print(f"\nTotal examples: {len(texts)}")
    intent_counts: dict[str, int] = {}
    for label in labels:
        intent_counts[label] = intent_counts.get(label, 0) + 1
    for intent, count in sorted(intent_counts.items()):
        print(f"  {intent}: {count} examples")

    print("\nRunning 5-fold cross-validation...")
    processed = [preprocess_to_string(t, keep_stop_words=True) for t in texts]
    pipeline = _build_pipeline()
    cv_scores = cross_val_score(pipeline, processed, labels, cv=5, scoring="accuracy")
    mean_cv = cv_scores.mean()
    print(f"Cross-validation accuracy: {cv_scores}")
    print(f"Mean CV accuracy: {mean_cv:.4f} ({mean_cv * 100:.1f}%)")

    if mean_cv < 0.90:
        print(
            f"WARNING: Mean CV accuracy {mean_cv:.4f} is below 0.90 target.",
            file=sys.stderr,
        )

    print("\nTraining final model on full dataset...")
    classifier = IntentClassifier.train(texts, labels)

    print("\nValidation split (10% held-out):")
    x_train, x_val, y_train, y_val = train_test_split(
        texts, labels, test_size=0.10, random_state=42, stratify=labels
    )
    val_classifier = IntentClassifier.train(x_train, y_train)
    correct = sum(
        1
        for text, true_label in zip(x_val, y_val, strict=False)
        if val_classifier.predict(text).raw_intent == true_label
    )
    val_accuracy = correct / len(y_val) if y_val else 0.0
    print(f"Held-out validation accuracy: {val_accuracy:.4f} ({val_accuracy * 100:.1f}%)")

    if val_accuracy < 0.90:
        print(
            f"WARNING: Held-out accuracy {val_accuracy:.4f} is below 0.90 target.",
            file=sys.stderr,
        )

    model_path = DEFAULT_MODEL_PATH
    print(f"\nSaving model to {model_path}...")
    classifier.save(model_path)
    print("Model saved successfully.")
    print(f"\nFinal mean CV accuracy: {mean_cv * 100:.1f}%")
    print(f"Held-out validation accuracy: {val_accuracy * 100:.1f}%")


if __name__ == "__main__":
    main()
