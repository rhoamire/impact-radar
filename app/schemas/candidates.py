"""Schemas for embeddings, semantic search, relationship candidates, and evaluation."""

from datetime import datetime
from uuid import UUID

from pydantic import field_validator

from app.schemas.common import CamelModel, Num


class SemanticSearchResult(CamelModel):
    file_id: UUID
    file_name: str
    similarity: Num


class RelationshipCandidateResponse(CamelModel):
    id: UUID
    source_file_id: UUID
    source_file_name: str
    target_file_id: UUID
    target_file_name: str
    source_version_id: UUID
    target_version_id: UUID
    similarity: Num
    suggested_relationship_type: str | None = None
    confidence: Num | None = None
    evidence: str | None = None
    model_name: str
    status: str
    created_at: datetime
    reviewed_at: datetime | None = None
    signal_contributions: str | None = None
    review_band: str | None = None


class RelationshipCandidateResult(CamelModel):
    source_file_id: UUID
    target_file_id: UUID
    searched_target_file_name: str
    similarity: Num
    suggested_relationship_type: str | None = None
    confidence: float
    directional_signal: str
    shared_identifiers: list[str]
    evidence: str
    signals: dict[str, float]
    review_band: str


class ReviewCandidateRequest(CamelModel):
    status: str

    @field_validator("status")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("status must not be blank")
        return v


class CorpusScoreEntry(CamelModel):
    file_id: UUID
    file_name: str
    already_linked_or_vetoed: bool
    confidence: float
    evidence_score: float
    band: str
    signals: dict[str, float]
    raw_values: dict[str, float]


class CorpusScoreReport(CamelModel):
    source_file: str
    corpus_size: int
    null_sample_size: int
    review_floor: float
    high_evidence_cutoff: float
    neighbours: list[CorpusScoreEntry]


class SemanticEvaluationResult(CamelModel):
    true_positives: int
    false_positives: int
    false_negatives: int
    unresolved_candidates: int
    precision: float
    recall: float
    f1: float
