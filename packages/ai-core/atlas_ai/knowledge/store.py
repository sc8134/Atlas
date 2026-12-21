"""Knowledge base store loaded from JSON files at startup.

Provides keyword TF-IDF similarity retrieval across five knowledge
files: site rules, engine rules, error solutions, file intelligence,
and optimization policies.
"""

from __future__ import annotations

import json
import logging
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

DATA_DIR: Path = Path(__file__).parent / "data"

KNOWLEDGE_FILES: list[str] = [
    "site_rules.json",
    "engine_rules.json",
    "error_solutions.json",
    "file_intelligence.json",
    "optimization_policies.json",
]

_WORD_RE = re.compile(r"[a-zA-Z0-9]+")


def _tokenize(text: str) -> list[str]:
    return _WORD_RE.findall(text.lower())


def _entry_text(entry: dict[str, Any]) -> str:
    """Flatten an entry dict to a single text blob for indexing."""
    parts: list[str] = []
    for value in entry.values():
        if isinstance(value, str):
            parts.append(value)
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, str):
                    parts.append(item)
    return " ".join(parts)


class KnowledgeStore:
    """In-memory knowledge base loaded from JSON files.

    Retrieval uses TF-IDF cosine similarity over keyword tokens.
    No external vector database needed for Phase 3.
    """

    def __init__(self, data_dir: Path = DATA_DIR) -> None:
        self._data_dir = data_dir
        self._entries: list[dict[str, Any]] = []
        self._entry_texts: list[str] = []
        self._idf: dict[str, float] = {}
        self._load()
        self._build_idf()

    def _load(self) -> None:
        for filename in KNOWLEDGE_FILES:
            path = self._data_dir / filename
            try:
                with path.open(encoding="utf-8") as fh:
                    items = json.load(fh)
                for item in items:
                    item["_source_file"] = filename
                    self._entries.append(item)
                    self._entry_texts.append(_entry_text(item))
            except (OSError, json.JSONDecodeError) as exc:
                logger.warning("Failed to load knowledge file %s: %s", path, exc)

    def _build_idf(self) -> None:
        n = len(self._entry_texts)
        if n == 0:
            return
        df: Counter[str] = Counter()
        for text in self._entry_texts:
            df.update(set(_tokenize(text)))
        self._idf = {
            term: math.log((n + 1) / (count + 1)) + 1.0
            for term, count in df.items()
        }

    def _tfidf_vector(self, tokens: list[str]) -> dict[str, float]:
        tf: Counter[str] = Counter(tokens)
        total = max(len(tokens), 1)
        return {
            term: (count / total) * self._idf.get(term, 1.0)
            for term, count in tf.items()
        }

    def _cosine(self, vec_a: dict[str, float], vec_b: dict[str, float]) -> float:
        common = set(vec_a) & set(vec_b)
        if not common:
            return 0.0
        dot = sum(vec_a[t] * vec_b[t] for t in common)
        norm_a = math.sqrt(sum(v * v for v in vec_a.values()))
        norm_b = math.sqrt(sum(v * v for v in vec_b.values()))
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return dot / (norm_a * norm_b)

    def retrieve(self, query: str, top_k: int = 3) -> list[dict[str, Any]]:
        """Find the most relevant knowledge entries for a query string.

        Uses TF-IDF cosine similarity. Returns up to top_k entries sorted
        by relevance descending.

        Args:
            query: Free-text query from the user message or intent context.
            top_k: Maximum number of results to return.

        Returns:
            List of knowledge entry dicts with an added "_score" field.
        """
        if not self._entries:
            return []
        query_tokens = _tokenize(query)
        query_vec = self._tfidf_vector(query_tokens)
        scored: list[tuple[float, dict[str, Any]]] = []
        for entry, text in zip(self._entries, self._entry_texts, strict=False):
            entry_tokens = _tokenize(text)
            entry_vec = self._tfidf_vector(entry_tokens)
            score = self._cosine(query_vec, entry_vec)
            if score > 0:
                scored.append((score, entry))
        scored.sort(key=lambda x: x[0], reverse=True)
        results = []
        for score, entry in scored[:top_k]:
            annotated = dict(entry)
            annotated["_score"] = score
            results.append(annotated)
        return results

    def get_site_rule(self, url: str) -> dict[str, Any] | None:
        """Return the best-matching site rule for a URL, or None."""
        site_entries = [e for e in self._entries if e.get("_source_file") == "site_rules.json"]
        lower_url = url.lower()
        for entry in site_entries:
            for kw in entry.get("keywords", []):
                if kw.lower() in lower_url:
                    return entry
        return None

    def get_engine_rule(self, engine_name: str) -> dict[str, Any] | None:
        """Return the engine rule for a named engine, or None."""
        for entry in self._entries:
            if entry.get("_source_file") == "engine_rules.json":
                if entry.get("engine") == engine_name:
                    return entry
        return None

    def get_file_intelligence(self, extension: str) -> dict[str, Any] | None:
        """Return file type info for an extension (without the dot), or None."""
        for entry in self._entries:
            if entry.get("_source_file") == "file_intelligence.json":
                if entry.get("extension") == extension.lower().lstrip("."):
                    return entry
        return None

    @property
    def entries(self) -> list[dict[str, Any]]:
        """All loaded knowledge entries (read-only view of the list)."""
        return list(self._entries)

    def reload(self) -> int:
        """Clear and reload every knowledge file; returns the entry count."""
        self._entries.clear()
        self._entry_texts.clear()
        self._idf.clear()
        self._load()
        self._build_idf()
        return len(self._entries)
