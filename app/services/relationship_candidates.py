"""Corpus-relative candidate discovery and scoring.

Port of RelationshipCandidateService.java and SignalJson.java.
"""

import json
import math
from uuid import UUID

from psycopg import AsyncConnection

from app.repositories import documents as doc_repo
from app.repositories import semantic_search as search_repo
from app.schemas.candidates import (
    CorpusScoreEntry,
    CorpusScoreReport,
    RelationshipCandidateResult,
)
from app.scoring.corpus_profile import Band, ChunkPair, ConfidenceBreakdown
from app.scoring.javacompat import format_half_up, to_decimal
from app.services import relationship_evidence
from app.services.corpus_profile_provider import CorpusProfileProvider, get_profile_provider

DEFAULT_LIMIT = 5
NEIGHBOUR_POOL = 10
EMBEDDING_MODEL = "all-minilm"
NULL_SAMPLE_SEED = 42


class MissingVersionError(LookupError):
    pass


class NotIndexedError(RuntimeError):
    pass


def _safe_num(v: float) -> float:
    if math.isnan(v) or math.isinf(v):
        return 0.0
    return float(f"{v:.5f}")


def _signals_json(signals: dict[str, float]) -> str:
    return json.dumps({k: _safe_num(v) for k, v in signals.items()})


def _chunk_pairs_json(pairs: list[ChunkPair]) -> str:
    return json.dumps(
        [
            {
                "sourceChunk": p.source_chunk,
                "targetChunk": p.target_chunk,
                "similarity": _safe_num(p.similarity),
            }
            for p in pairs
        ]
    )


def _with_signals(explanation: str, breakdown: ConfidenceBreakdown) -> str:
    band_label = breakdown.band.value.lower().replace("_", " ")
    sig_str = "".join(
        f" {name}={format_half_up(val, 2)}" for name, val in breakdown.signals.items()
    )
    return (
        f"{explanation} Corpus-relative evidence {format_half_up(breakdown.confidence, 2)} "
        f"({band_label}; review floor {format_half_up(breakdown.band_floor, 2)}, "
        f"high {format_half_up(breakdown.band_high, 2)}, "
        f"null sample {breakdown.null_sample_size} pairs). Signals:{sig_str}."
    )


async def discover_candidates(
    conn: AsyncConnection,
    file_id: UUID,
    provider: CorpusProfileProvider | None = None,
) -> list[RelationshipCandidateResult]:
    source_version = await doc_repo.find_current_version(conn, file_id)
    if source_version is None:
        raise MissingVersionError(f"No current version found for file: {file_id}")

    source_file_name = await doc_repo.find_file_name(conn, file_id)
    profile = await (provider or get_profile_provider()).current(conn, NULL_SAMPLE_SEED)

    source_index = profile.index_of(file_id)
    if source_index < 0:
        raise NotIndexedError(
            f"File has no embedded chunks yet. Index it first: POST /api/embeddings/{file_id}"
        )

    excluded = await search_repo.find_linked_or_vetoed_file_ids(conn, file_id)

    scored: list[tuple[UUID, str, float, ConfidenceBreakdown]] = []
    for neighbour in profile.ranked_neighbours(source_index, NEIGHBOUR_POOL + len(excluded)):
        doc = profile.doc(neighbour)
        if doc.file_id in excluded:
            continue
        breakdown = profile.score(source_index, neighbour)
        if breakdown.band == Band.BELOW_FLOOR:
            continue
        sim = max(0.0, min(1.0, breakdown.doc_similarity))
        scored.append((doc.file_id, doc.name, sim, breakdown))

    scored.sort(key=lambda item: item[3].confidence, reverse=True)
    top = scored[:DEFAULT_LIMIT]

    results: list[RelationshipCandidateResult] = []
    async with conn.transaction():
        for cand_id, cand_name, sim, breakdown in top:
            cand_version = await doc_repo.find_current_version(conn, cand_id)
            if cand_version is None:
                raise MissingVersionError(f"No current version found for file: {cand_id}")

            evidence = relationship_evidence.analyze(
                source_file_name,
                source_version.content,
                cand_name,
                cand_version.content,
            )

            sig = evidence.directional_signal
            if sig in ("SOURCE_DEPENDS_ON_TARGET", "SOURCE_REFERENCES_TARGET"):
                rel_src_id, rel_tgt_id = file_id, cand_id
                rel_src_ver_id, rel_tgt_ver_id = source_version.id, cand_version.id
            elif sig in ("TARGET_DEPENDS_ON_SOURCE", "TARGET_REFERENCES_SOURCE"):
                rel_src_id, rel_tgt_id = cand_id, file_id
                rel_src_ver_id, rel_tgt_ver_id = cand_version.id, source_version.id
            else:
                results.append(
                    RelationshipCandidateResult(
                        source_file_id=file_id,
                        target_file_id=cand_id,
                        searched_target_file_name=cand_name,
                        similarity=to_decimal(sim),
                        suggested_relationship_type=None,
                        confidence=breakdown.confidence,
                        directional_signal=sig,
                        shared_identifiers=evidence.shared_identifiers,
                        evidence=_with_signals(evidence.explanation, breakdown),
                        signals=breakdown.signals,
                        review_band=breakdown.band.value,
                    )
                )
                continue

            cand_is_source = rel_src_id == cand_id
            supporting = (
                [
                    ChunkPair(
                        source_chunk=p.target_chunk,
                        target_chunk=p.source_chunk,
                        similarity=p.similarity,
                    )
                    for p in breakdown.supporting_pairs
                ]
                if cand_is_source
                else breakdown.supporting_pairs
            )
            explanation = _with_signals(evidence.explanation, breakdown)

            await search_repo.save_candidate(
                conn,
                source_file_id=rel_src_id,
                target_file_id=rel_tgt_id,
                source_version_id=rel_src_ver_id,
                target_version_id=rel_tgt_ver_id,
                similarity=sim,
                suggested_relationship_type=evidence.suggested_relationship_type,
                confidence=breakdown.confidence,
                evidence=explanation,
                model_name=EMBEDDING_MODEL,
                signal_contributions_json=_signals_json(breakdown.signals),
                supporting_chunks_json=_chunk_pairs_json(supporting),
                review_band=breakdown.band.value,
                null_sample_size=breakdown.null_sample_size,
            )

            results.append(
                RelationshipCandidateResult(
                    source_file_id=rel_src_id,
                    target_file_id=rel_tgt_id,
                    searched_target_file_name=cand_name,
                    similarity=to_decimal(sim),
                    suggested_relationship_type=evidence.suggested_relationship_type,
                    confidence=breakdown.confidence,
                    directional_signal=sig,
                    shared_identifiers=evidence.shared_identifiers,
                    evidence=explanation,
                    signals=breakdown.signals,
                    review_band=breakdown.band.value,
                )
            )

    return results


async def score_against_corpus(
    conn: AsyncConnection,
    file_id: UUID,
    provider: CorpusProfileProvider | None = None,
) -> CorpusScoreReport:
    profile = await (provider or get_profile_provider()).current(conn, NULL_SAMPLE_SEED)
    source_index = profile.index_of(file_id)
    if source_index < 0:
        raise NotIndexedError(
            f"File has no embedded chunks yet. Index it first: POST /api/embeddings/{file_id}"
        )

    excluded = await search_repo.find_linked_or_vetoed_file_ids(conn, file_id)
    entries: list[CorpusScoreEntry] = []
    for neighbour in profile.ranked_neighbours(source_index, profile.size()):
        doc = profile.doc(neighbour)
        breakdown = profile.score(source_index, neighbour)
        entries.append(
            CorpusScoreEntry(
                file_id=doc.file_id,
                file_name=doc.name,
                already_linked_or_vetoed=doc.file_id in excluded,
                confidence=breakdown.confidence,
                evidence_score=breakdown.evidence_score,
                band=breakdown.band.value,
                signals=breakdown.signals,
                raw_values=breakdown.raw_values,
            )
        )

    return CorpusScoreReport(
        source_file=profile.doc(source_index).name,
        corpus_size=profile.size(),
        null_sample_size=profile.null_sample_size,
        review_floor=profile.band_floor,
        high_evidence_cutoff=profile.band_high,
        neighbours=entries,
    )
