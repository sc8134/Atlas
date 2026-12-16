"""Feature extraction helpers for the Atlas NLP pipeline.

Provides TF-IDF word features and character n-gram features that
are combined into a single feature matrix by the classifier.
"""

from __future__ import annotations

from typing import Any

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import FeatureUnion


def build_feature_union(
    word_ngram_range: tuple[int, int] = (1, 2),
    char_ngram_range: tuple[int, int] = (2, 4),
    max_word_features: int = 20_000,
    max_char_features: int = 30_000,
) -> FeatureUnion:
    """Create a FeatureUnion combining TF-IDF word and character n-grams.

    Args:
        word_ngram_range: Min and max word n-gram sizes for the word vectorizer.
        char_ngram_range: Min and max character n-gram sizes for the char vectorizer.
        max_word_features: Vocabulary cap for word features.
        max_char_features: Vocabulary cap for character features.

    Returns:
        An unfitted sklearn FeatureUnion ready to be used in a Pipeline.
    """
    word_tfidf: Any = TfidfVectorizer(
        analyzer="word",
        ngram_range=word_ngram_range,
        max_features=max_word_features,
        sublinear_tf=True,
        strip_accents="unicode",
        min_df=1,
    )
    char_tfidf: Any = TfidfVectorizer(
        analyzer="char_wb",
        ngram_range=char_ngram_range,
        max_features=max_char_features,
        sublinear_tf=True,
        strip_accents="unicode",
        min_df=1,
    )
    return FeatureUnion(
        [
            ("word", word_tfidf),
            ("char", char_tfidf),
        ]
    )
