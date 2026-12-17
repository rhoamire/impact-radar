"""Corpus-level TF-IDF vectors (sublinear tf, smoothed idf) with cosine similarity.

Port of TfIdfModel.java.
"""

import math
from collections import Counter
from collections.abc import Sequence

from app.scoring.text_terms import content_words, counts


class TfIdfModel:
    """Sublinear TF-IDF model over a corpus of document strings."""

    def __init__(self, documents: Sequence[str | None]) -> None:
        n = len(documents)
        tfs = [counts(content_words(doc)) for doc in documents]

        df: Counter[str] = Counter()
        for tf in tfs:
            for term in tf:
                df[term] += 1

        self._vectors: list[dict[str, float]] = []
        for tf in tfs:
            vec: dict[str, float] = {}
            norm = 0.0
            for term, freq in tf.items():
                idf = math.log((1.0 + n) / (1.0 + df[term])) + 1.0
                w = (1.0 + math.log(freq)) * idf
                vec[term] = w
                norm += w * w
            inv = 0.0 if norm == 0.0 else 1.0 / math.sqrt(norm)
            if inv != 1.0:
                for term in vec:
                    vec[term] *= inv
            self._vectors.append(vec)

    def cosine(self, i: int, j: int) -> float:
        a = self._vectors[i]
        b = self._vectors[j]
        small, large = (a, b) if len(a) <= len(b) else (b, a)
        return sum(val * large[term] for term, val in small.items() if term in large)
