"""Diff-aware severity. Port of ChangeSeverityScorer.java / ChangeSeverity.java.

    impact(B | change to A) = reach(A -> B) * severity(change, B)

Severity depends on:
  - change magnitude: share of content words that changed, plus a bonus for
    added/removed technical identifiers (contract-bearing tokens);
  - evidence overlap: how much of what links A to B was touched by the change
    (shared identifiers first, then shared content terms);
  - a cosmetic filter: whitespace/markdown-only edits score 0.

    severity = clamp( sqrt(magnitude) * (0.5 + 0.5 * overlap), MIN, 1 )

These are heuristics, not ground truth; the weights are not tuned on labels.
"""

import math
import re
from dataclasses import dataclass

from app.scoring import text_terms
from app.scoring.javacompat import format_half_up, java_trim

MIN_SUBSTANTIVE_SEVERITY = 0.05
IDENTIFIER_BONUS = 0.5
UNKNOWN_OVERLAP = 0.5  # used when the dependent document's text is unavailable

# NOTE: Java's (?m)^ also matches after a lone \r, U+0085, U+2028 and U+2029; Python's only
# after \n. Normalisation collapses whitespace afterwards, so this only matters for a list
# marker on a line that follows one of those rare separators.
_FLAGS = re.MULTILINE | re.ASCII
_LIST_MARKER = re.compile(r"^\s*(?:[-*+>]|\d+[.)])\s+", _FLAGS)
_HEADING = re.compile(r"^\s*#{1,6}\s*", _FLAGS)
_EMPHASIS = re.compile(r"[*`~|]|(?<![A-Za-z0-9])_|_(?![A-Za-z0-9])", re.ASCII)
_WHITESPACE = re.compile(r"\s+", re.ASCII)


@dataclass(frozen=True)
class ChangeSeverity:
    """How serious a change to document A is for ONE dependent document B."""

    cosmetic: bool
    severity: float
    magnitude: float
    evidence_overlap: float
    overlap_known: bool
    rationale: str

    @staticmethod
    def cosmetic_change() -> "ChangeSeverity":
        return ChangeSeverity(
            True, 0.0, 0.0, 0.0, False,
            "Cosmetic edit (whitespace/formatting only): no downstream impact.",
        )


@dataclass(frozen=True)
class ChangeProfile:
    """Document-level facts reused across every dependent of the same change."""

    cosmetic: bool
    magnitude: float
    changed_identifiers: frozenset[str]
    changed_terms: frozenset[str]
    old_identifiers: frozenset[str]
    old_terms: frozenset[str]
    token_change: float
    identifier_change: float


def normalize(text: str | None) -> str:
    if text is None:
        return ""
    text = _LIST_MARKER.sub("", text)
    text = _HEADING.sub("", text)
    text = _EMPHASIS.sub("", text)
    text = _WHITESPACE.sub(" ", text)
    return java_trim(text).lower()


def is_cosmetic(old_text: str | None, new_text: str | None) -> bool:
    """Whitespace, markdown emphasis/heading/bullet markers and case-only edits."""
    return normalize(old_text) == normalize(new_text)


def profile(old_text: str, new_text: str) -> ChangeProfile:
    if is_cosmetic(old_text, new_text):
        empty: frozenset[str] = frozenset()
        return ChangeProfile(True, 0.0, empty, empty, empty, empty, 0.0, 0.0)

    old_counts = text_terms.counts(text_terms.content_words(old_text))
    new_counts = text_terms.counts(text_terms.content_words(new_text))

    common = 0
    changed_terms: set[str] = set()
    for term in old_counts.keys() | new_counts.keys():
        o, n = old_counts.get(term, 0), new_counts.get(term, 0)
        common += min(o, n)
        if o != n:
            changed_terms.add(term)

    denominator = max(1, max(sum(old_counts.values()), sum(new_counts.values())))
    token_change = 1.0 - common / denominator

    old_ids = text_terms.technical_identifiers(old_text)
    new_ids = text_terms.technical_identifiers(new_text)
    union_ids = old_ids | new_ids
    changed_ids = union_ids - (old_ids & new_ids)

    identifier_change = len(changed_ids) / len(union_ids) if union_ids else 0.0
    magnitude = min(1.0, token_change + IDENTIFIER_BONUS * identifier_change)

    # Identifiers also count as changed terms (they are word-like tokens).
    changed_terms |= changed_ids

    return ChangeProfile(
        False, magnitude, frozenset(changed_ids), frozenset(changed_terms),
        frozenset(old_ids), frozenset(old_counts), token_change, identifier_change,
    )


def assess(p: ChangeProfile, dependent_text: str | None) -> ChangeSeverity:
    """``dependent_text`` is the current text of the document being scored, or None when
    unavailable (overlap then becomes neutral)."""
    if p.cosmetic:
        return ChangeSeverity.cosmetic_change()

    known = dependent_text is not None
    if not known:
        overlap = UNKNOWN_OVERLAP
        overlap_note = "link evidence unavailable, overlap treated as neutral"
    else:
        dep_ids = text_terms.technical_identifiers(dependent_text)
        shared_ids = p.old_identifiers & dep_ids
        dep_terms = set(text_terms.counts(text_terms.content_words(dependent_text)))
        shared_terms = p.old_terms & dep_terms

        id_overlap = 0.0
        if shared_ids:
            id_overlap = len(p.changed_identifiers & shared_ids) / len(shared_ids)

        term_overlap = 0.0
        if p.changed_terms:
            term_overlap = len(p.changed_terms & shared_terms) / len(p.changed_terms)

        overlap = max(id_overlap, term_overlap)
        overlap_note = (
            f"{format_half_up(id_overlap * 100, 0)}% of shared identifiers touched, "
            f"{format_half_up(term_overlap * 100, 0)}% of changed terms appear in the dependent"
        )

    raw = math.sqrt(p.magnitude) * (0.5 + 0.5 * overlap)
    severity = max(MIN_SUBSTANTIVE_SEVERITY, min(1.0, raw))

    rationale = (
        f"Severity {format_half_up(severity, 2)} = sqrt(magnitude {format_half_up(p.magnitude, 2)})"
        f" x (0.5 + 0.5 x overlap {format_half_up(overlap, 2)}). "
        f"Magnitude: {format_half_up(p.token_change * 100, 0)}% of content words changed, "
        f"{len(p.changed_identifiers)} technical identifier(s) added/removed. "
        f"Overlap: {overlap_note}."
    )

    return ChangeSeverity(False, severity, p.magnitude, overlap, known, rationale)
