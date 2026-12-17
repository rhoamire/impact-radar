"""Tokenisation helpers shared by the lexical signal and the severity scorer.

Port of TextTerms.java. All patterns are ASCII-only (re.ASCII) because Java's \\s, \\d and \\w are
ASCII-only by default while Python's are Unicode-aware.
"""

import re
from collections import Counter

_WORD = re.compile(r"[a-z0-9_]+", re.ASCII)

# Same identifier grammar as RelationshipEvidenceService.
_TECHNICAL_IDENTIFIER = re.compile(
    r"(?<![A-Za-z0-9_])"
    r"(/[A-Za-z0-9_./-]+|[A-Za-z][A-Za-z0-9]*_[A-Za-z0-9_]+)"
    r"(?![A-Za-z0-9_])",
    re.ASCII,
)

_STOPWORDS = frozenset(
    "the and for that with this from are was will has have not but all any can its "
    "into when which their they each must should shall also than then use used uses "
    "using may per via such these those other about".split()
)


def words(text: str | None) -> list[str]:
    if text is None:
        return []
    return _WORD.findall(text.lower())


def content_words(text: str | None) -> list[str]:
    """Content-bearing words: not a stopword and at least 3 characters."""
    return [w for w in words(text) if len(w) >= 3 and w not in _STOPWORDS]


def counts(terms: list[str]) -> Counter[str]:
    return Counter(terms)


def technical_identifiers(text: str | None) -> set[str]:
    if text is None:
        return set()
    return {m.group(1).lower() for m in _TECHNICAL_IDENTIFIER.finditer(text)}
