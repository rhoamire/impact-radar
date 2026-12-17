"""Extracts directional and textual evidence between two documents.

Port of RelationshipEvidenceService.java.
"""

import re
from dataclasses import dataclass

from app.scoring import mentions as doc_mentions

_TECHNICAL_IDENTIFIER = re.compile(
    r"(?<![A-Za-z0-9_])"
    r"(/[A-Za-z0-9_./-]+|[A-Za-z][A-Za-z0-9]*_[A-Za-z0-9_]+)"
    r"(?![A-Za-z0-9_])",
    re.ASCII,
)
_TRAILING_PUNCT = re.compile(r"[.,;:!?]+$")
_DEPENDENCY_PHRASES = (
    "depends on",
    "dependency",
    "implements",
    "consumes",
    "validates",
    "tests",
)


@dataclass(frozen=True, slots=True)
class RelationshipEvidence:
    shared_identifiers: list[str]
    source_mentions_target: bool
    target_mentions_source: bool
    source_has_dependency_language: bool
    target_has_dependency_language: bool
    directional_signal: str
    suggested_relationship_type: str | None
    evidence_confidence: float
    explanation: str


def _contains_dependency_language(content_lower: str) -> bool:
    return any(phrase in content_lower for phrase in _DEPENDENCY_PHRASES)


def _normalize_identifier(identifier: str) -> str:
    if identifier.startswith("/"):
        return _TRAILING_PUNCT.sub("", identifier)
    return identifier


def _extract_technical_identifiers(content: str) -> set[str]:
    return {
        _normalize_identifier(m.group(1).lower())
        for m in _TECHNICAL_IDENTIFIER.finditer(content)
    }


def _find_shared_identifiers(source_content: str, target_content: str) -> list[str]:
    shared = _extract_technical_identifiers(source_content) & _extract_technical_identifiers(
        target_content
    )
    return sorted(shared)[:20]


def _determine_direction(
    source_lower: str,
    target_lower: str,
    source_mentions_target: bool,
    target_mentions_source: bool,
) -> str:
    if source_mentions_target and _contains_dependency_language(source_lower):
        return "SOURCE_DEPENDS_ON_TARGET"
    if target_mentions_source and _contains_dependency_language(target_lower):
        return "TARGET_DEPENDS_ON_SOURCE"
    if source_mentions_target:
        return "SOURCE_REFERENCES_TARGET"
    if target_mentions_source:
        return "TARGET_REFERENCES_SOURCE"
    return "UNDETERMINED"


def _suggest_relationship_type(directional_signal: str) -> str | None:
    if directional_signal in ("SOURCE_DEPENDS_ON_TARGET", "TARGET_DEPENDS_ON_SOURCE"):
        return "depends_on"
    if directional_signal in ("SOURCE_REFERENCES_TARGET", "TARGET_REFERENCES_SOURCE"):
        return "references"
    return None


def _calculate_evidence_confidence(
    source_mentions_target: bool,
    target_mentions_source: bool,
    source_has_dependency_language: bool,
    target_has_dependency_language: bool,
    shared_identifiers: list[str],
    directional_signal: str,
) -> float:
    score = min(len(shared_identifiers) * 0.05, 0.25)
    if source_mentions_target:
        score += 0.10
    if target_mentions_source:
        score += 0.10
    if source_mentions_target and source_has_dependency_language:
        score += 0.15
    if target_mentions_source and target_has_dependency_language:
        score += 0.15
    if directional_signal != "UNDETERMINED":
        score += 0.15
    return min(score, 0.95)


def _build_explanation(
    shared_identifiers: list[str],
    source_mentions_target: bool,
    target_mentions_source: bool,
    directional_signal: str,
) -> str:
    parts: list[str] = []
    if shared_identifiers:
        parts.append("shared technical identifiers: " + ", ".join(shared_identifiers))
    if source_mentions_target:
        parts.append("source document mentions the target document")
    if target_mentions_source:
        parts.append("target document mentions the source document")
    if directional_signal != "UNDETERMINED":
        parts.append(f"directional evidence: {directional_signal}")
    if not parts:
        return "Semantic similarity found, but no additional textual evidence was detected."
    return "; ".join(parts) + "."


def analyze(
    source_file_name: str,
    source_content: str,
    target_file_name: str,
    target_content: str,
) -> RelationshipEvidence:
    source_lower = source_content.lower()
    target_lower = target_content.lower()

    source_mentions_target = doc_mentions.mentions(source_lower, target_file_name)
    target_mentions_source = doc_mentions.mentions(target_lower, source_file_name)
    source_has_dep = _contains_dependency_language(source_lower)
    target_has_dep = _contains_dependency_language(target_lower)
    shared = _find_shared_identifiers(source_content, target_content)
    direction = _determine_direction(
        source_lower, target_lower, source_mentions_target, target_mentions_source
    )
    rel_type = _suggest_relationship_type(direction)
    confidence = _calculate_evidence_confidence(
        source_mentions_target,
        target_mentions_source,
        source_has_dep,
        target_has_dep,
        shared,
        direction,
    )
    explanation = _build_explanation(
        shared, source_mentions_target, target_mentions_source, direction
    )
    return RelationshipEvidence(
        shared_identifiers=shared,
        source_mentions_target=source_mentions_target,
        target_mentions_source=target_mentions_source,
        source_has_dependency_language=source_has_dep,
        target_has_dependency_language=target_has_dep,
        directional_signal=direction,
        suggested_relationship_type=rel_type,
        evidence_confidence=confidence,
        explanation=explanation,
    )
