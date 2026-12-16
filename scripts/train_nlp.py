"""Train the Atlas NLP intent classifier and save it as a joblib model.

Usage:
    python scripts/train_nlp.py

The script loads all six intent datasets from datasets/, trains a
scikit-learn Pipeline (TF-IDF features + calibrated LinearSVC), prints
the cross-validated accuracy and the held-out eval accuracy, and saves
the model to packages/ai-core/atlas_ai/nlp/model/intent_classifier.joblib.

A completely separate eval set lives under datasets/eval/ (one file per
intent). Those examples are never used for training or cross-validation.
Run this script before building the PyInstaller executable so the trained
model is available for bundling.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO_ROOT / "packages" / "ai-core"))
sys.path.insert(0, str(_REPO_ROOT / "apps" / "api"))

from atlas_ai.nlp.classifier import DEFAULT_MODEL_PATH, IntentClassifier, _build_pipeline  # noqa: E402
from atlas_ai.nlp.features import build_feature_union  # noqa: F401, E402
from atlas_ai.nlp.preprocessing import preprocess_to_string  # noqa: E402
from sklearn.model_selection import cross_val_score  # noqa: E402

REPO_ROOT = _REPO_ROOT
DATASET_DIR = REPO_ROOT / "datasets"
EVAL_DIR = REPO_ROOT / "datasets" / "eval"

DATASET_FILES = [
    "greetings.json",
    "download_commands.json",
    "media_commands.json",
    "search_commands.json",
    "system_commands.json",
    "troubleshooting_commands.json",
]

EVAL_FILES: dict[str, str] = {
    "greet.json": "greet",
    "download_file.json": "download_file",
    "media_action.json": "media_action",
    "search_content.json": "search_content",
    "system_control.json": "system_control",
    "troubleshoot.json": "troubleshoot",
}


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


def load_eval_set() -> tuple[list[str], list[str]]:
    """Load the held-out eval examples. Returns (texts, labels)."""
    texts: list[str] = []
    labels: list[str] = []
    if not EVAL_DIR.exists():
        return texts, labels
    for filename, _intent in EVAL_FILES.items():
        path = EVAL_DIR / filename
        if not path.exists():
            print(f"WARNING: Eval file not found: {path}", file=sys.stderr)
            continue
        with path.open(encoding="utf-8") as fh:
            entries = json.load(fh)
        for entry in entries:
            texts.append(entry["input"])
            labels.append(entry["intent"])
        print(f"Loaded {len(entries)} eval examples from {filename}")
    return texts, labels


def main() -> None:
    """Main training entry point."""
    print("Loading training datasets...")
    texts, labels = load_datasets()
    if not texts:
        print("ERROR: No dataset entries found. Aborting.", file=sys.stderr)
        sys.exit(1)

    print(f"\nTotal training examples: {len(texts)}")
    intent_counts: dict[str, int] = {}
    for label in labels:
        intent_counts[label] = intent_counts.get(label, 0) + 1
    for intent, count in sorted(intent_counts.items()):
        print(f"  {intent}: {count} examples")

    min_count = min(intent_counts.values()) if intent_counts else 0
    cv_folds = min(5, min_count)
    if cv_folds < 2:
        print("WARNING: Too few examples per class for cross-validation.", file=sys.stderr)
        cv_folds = 2

    print(f"\nRunning {cv_folds}-fold cross-validation...")
    processed = [preprocess_to_string(t, keep_stop_words=True) for t in texts]
    pipeline = _build_pipeline()
    cv_scores = cross_val_score(pipeline, processed, labels, cv=cv_folds, scoring="accuracy")
    mean_cv = cv_scores.mean()
    print(f"Cross-validation accuracy: {cv_scores}")
    print(f"Mean CV accuracy: {mean_cv:.4f} ({mean_cv * 100:.1f}%)")

    if mean_cv < 0.90:
        print(
            f"WARNING: Mean CV accuracy {mean_cv:.4f} is below 0.90 target.",
            file=sys.stderr,
        )

    print("\nTraining final model on full training dataset...")
    classifier = IntentClassifier.train(texts, labels)

    print("\nLoading held-out eval set...")
    eval_texts, eval_labels = load_eval_set()
    if eval_texts:
        print(f"Eval set size: {len(eval_texts)} examples")
        correct = sum(
            1
            for t, true_label in zip(eval_texts, eval_labels, strict=False)
            if classifier.predict(t).raw_intent == true_label
        )
        eval_accuracy = correct / len(eval_labels)
        print(f"Held-out eval accuracy: {eval_accuracy:.4f} ({eval_accuracy * 100:.1f}%)")

        per_intent: dict[str, list[int]] = {}
        for t, true_label in zip(eval_texts, eval_labels, strict=False):
            pred = classifier.predict(t).raw_intent
            per_intent.setdefault(true_label, []).append(1 if pred == true_label else 0)
        for intent, results in sorted(per_intent.items()):
            acc = sum(results) / len(results) if results else 0.0
            print(f"  {intent}: {acc * 100:.0f}% ({sum(results)}/{len(results)})")

        if eval_accuracy < 0.92:
            print(
                f"WARNING: Held-out eval accuracy {eval_accuracy:.4f} is below the 0.92 target.",
                file=sys.stderr,
            )
    else:
        print("No eval examples found; skipping eval accuracy report.")
        eval_accuracy = 0.0

    model_path = DEFAULT_MODEL_PATH
    print(f"\nSaving model to {model_path}...")
    classifier.save(model_path)
    print("Model saved successfully.")
    print(f"\nFinal mean CV accuracy: {mean_cv * 100:.1f}%")
    if eval_texts:
        print(f"Held-out eval accuracy: {eval_accuracy * 100:.1f}%")


if __name__ == "__main__":
    main()
