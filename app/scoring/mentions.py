"""Detects whether one document's text explicitly refers to another document by title.

Port of DocumentMentions.java.
"""

import re
from dataclasses import dataclass

MIN_TITLE_WORDS = 2

_NON_ALNUM = re.compile(r"[^a-z0-9]+", re.ASCII)
_WHITESPACE = re.compile(r"\s+", re.ASCII)
_TEST_PLAN_SUFFIX = re.compile(r"\s+test\s+plan$", re.ASCII)
_DOC_TYPE_SUFFIX = re.compile(r"\s+(design|specification|schema|runbook)$", re.ASCII)


@dataclass(frozen=True, slots=True)
class PreparedTitle:
    full: str
    base: str


def normalize_phrase(text: str | None) -> str:
    if not text:
        return ""
    cleaned = _NON_ALNUM.sub(" ", text.lower())
    return _WHITESPACE.sub(" ", cleaned).strip()


def remove_document_type_suffix(file_name: str) -> str:
    result = _TEST_PLAN_SUFFIX.sub("", file_name)
    result = _DOC_TYPE_SUFFIX.sub("", result)
    return result.strip()


def prepare(file_name: str) -> PreparedTitle:
    full = normalize_phrase(file_name)
    return PreparedTitle(full=full, base=remove_document_type_suffix(full))


def normalize_content(text: str | None) -> str:
    return normalize_phrase(text)


def _contains_phrase(normalized_content: str, phrase: str) -> bool:
    if not phrase.strip():
        return False
    return f" {phrase} " in f" {normalized_content} "


def _word_count(phrase: str) -> int:
    stripped = phrase.strip()
    return len(stripped.split()) if stripped else 0


def mentions_prepared(normalized_content: str, title: PreparedTitle) -> bool:
    return (
        _word_count(title.full) >= MIN_TITLE_WORDS
        and _contains_phrase(normalized_content, title.full)
    ) or (
        _word_count(title.base) >= MIN_TITLE_WORDS
        and _contains_phrase(normalized_content, title.base)
    )


def mentions(content: str, other_file_name: str) -> bool:
    return mentions_prepared(normalize_content(content), prepare(other_file_name))
