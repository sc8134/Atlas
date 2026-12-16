"""Text preprocessing pipeline for Atlas NLP.

Applies tokenization, lowercasing, punctuation normalization, and
stop word filtering to raw user messages before feature extraction.
"""

from __future__ import annotations

import re
import string
from typing import Final

STOP_WORDS: Final[frozenset[str]] = frozenset(
    {
        "a", "an", "the", "is", "it", "in", "on", "at", "to", "for",
        "of", "and", "or", "but", "not", "with", "this", "that", "these",
        "those", "are", "was", "were", "be", "been", "being", "have", "has",
        "had", "do", "does", "did", "will", "would", "could", "should",
        "may", "might", "can", "shall", "i", "you", "he", "she", "we",
        "they", "me", "him", "her", "us", "them", "my", "your", "his",
        "our", "their", "its", "so", "if", "then", "than", "from",
        "into", "by", "about", "up", "out", "just", "as", "also",
        "very", "too", "more", "some", "any", "all", "no", "am",
    }
)

_PUNCTUATION_TABLE: Final = str.maketrans(
    string.punctuation, " " * len(string.punctuation)
)
_WHITESPACE_RE: Final = re.compile(r"\s+")


def tokenize(text: str) -> list[str]:
    """Split text into word tokens after lowercasing and stripping punctuation."""
    lowered = text.lower()
    cleaned = lowered.translate(_PUNCTUATION_TABLE)
    parts = _WHITESPACE_RE.split(cleaned.strip())
    return [t for t in parts if t]


def remove_stop_words(tokens: list[str]) -> list[str]:
    """Remove common English stop words from a token list."""
    return [t for t in tokens if t not in STOP_WORDS]


def preprocess(text: str, *, keep_stop_words: bool = False) -> list[str]:
    """Full preprocessing pipeline: tokenize then optionally filter stop words.

    Args:
        text: Raw user input string.
        keep_stop_words: When True the stop word filter is skipped.

    Returns:
        A list of lowercase word tokens.
    """
    tokens = tokenize(text)
    if keep_stop_words:
        return tokens
    return remove_stop_words(tokens)


def preprocess_to_string(text: str, *, keep_stop_words: bool = False) -> str:
    """Preprocess text and rejoin into a single space-separated string.

    Scikit-learn vectorizers expect string input, so use this variant
    when feeding into a TF-IDF pipeline.
    """
    return " ".join(preprocess(text, keep_stop_words=keep_stop_words))
