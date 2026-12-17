"""Semantic search and candidate persistence queries.

Port of SemanticSearchRepository.java.
"""

from uuid import UUID

from psycopg import AsyncConnection

from app.schemas.candidates import SemanticSearchResult


async def find_similar_documents(
    conn: AsyncConnection, file_id: UUID, limit: int
) -> list[SemanticSearchResult]:
    async with conn.cursor() as cur:
        await cur.execute(
            """
            WITH query_embedding AS (
                SELECT dc.embedding
                FROM document_chunks dc
                JOIN file_versions fv
                    ON fv.id = dc.file_version_id
                WHERE fv.file_id = %s
                  AND fv.is_current = TRUE
                ORDER BY dc.chunk_index
                LIMIT 1
            ),
            similarities AS (
                SELECT
                    f.id AS file_id,
                    f.name AS file_name,
                    MAX(1 - (dc.embedding <=> qe.embedding)) AS similarity
                FROM document_chunks dc
                JOIN file_versions fv
                    ON fv.id = dc.file_version_id
                JOIN files f
                    ON f.id = fv.file_id
                CROSS JOIN query_embedding qe
                WHERE fv.is_current = TRUE
                  AND f.id <> %s
                GROUP BY f.id, f.name
            )
            SELECT file_id, file_name, similarity
            FROM similarities
            ORDER BY similarity DESC
            LIMIT %s
            """,
            (file_id, file_id, limit),
        )
        rows = await cur.fetchall()
        return [SemanticSearchResult.model_validate(r) for r in rows]


async def find_linked_or_vetoed_file_ids(
    conn: AsyncConnection, file_id: UUID
) -> set[UUID]:
    async with conn.cursor() as cur:
        await cur.execute(
            """
            SELECT CASE WHEN source_file_id = %s
                        THEN target_file_id
                        ELSE source_file_id END AS other_id
            FROM file_relationships
            WHERE source_file_id = %s OR target_file_id = %s
            UNION
            SELECT CASE WHEN source_file_id = %s
                        THEN target_file_id
                        ELSE source_file_id END AS other_id
            FROM relationship_overrides
            WHERE source_file_id = %s OR target_file_id = %s
            """,
            (file_id, file_id, file_id, file_id, file_id, file_id),
        )
        rows = await cur.fetchall()
        return {r["other_id"] for r in rows}


async def save_candidate(
    conn: AsyncConnection,
    *,
    source_file_id: UUID,
    target_file_id: UUID,
    source_version_id: UUID,
    target_version_id: UUID,
    similarity: float,
    suggested_relationship_type: str | None,
    confidence: float,
    evidence: str,
    model_name: str,
    signal_contributions_json: str,
    supporting_chunks_json: str,
    review_band: str,
    null_sample_size: int,
) -> None:
    async with conn.cursor() as cur:
        await cur.execute(
            """
            INSERT INTO relationship_candidates (
                source_file_id,
                target_file_id,
                source_version_id,
                target_version_id,
                similarity,
                suggested_relationship_type,
                confidence,
                evidence,
                model_name,
                status,
                signal_contributions,
                supporting_chunks,
                review_band,
                null_sample_size
            )
            SELECT
                %s,
                %s,
                %s,
                %s,
                %s,
                CAST(%s AS relationship_type),
                %s,
                %s,
                %s,
                'CANDIDATE',
                CAST(%s AS jsonb),
                CAST(%s AS jsonb),
                %s,
                %s
            WHERE NOT EXISTS (
                SELECT 1
                FROM relationship_overrides ro
                WHERE ro.source_file_id = %s
                  AND ro.target_file_id = %s
            )
            ON CONFLICT (
                source_file_id,
                target_file_id,
                source_version_id,
                target_version_id
            )
            DO UPDATE SET
                similarity = EXCLUDED.similarity,
                suggested_relationship_type = EXCLUDED.suggested_relationship_type,
                confidence = EXCLUDED.confidence,
                evidence = EXCLUDED.evidence,
                model_name = EXCLUDED.model_name,
                signal_contributions = EXCLUDED.signal_contributions,
                supporting_chunks = EXCLUDED.supporting_chunks,
                review_band = EXCLUDED.review_band,
                null_sample_size = EXCLUDED.null_sample_size,
                status = 'CANDIDATE'
            """,
            (
                source_file_id,
                target_file_id,
                source_version_id,
                target_version_id,
                similarity,
                suggested_relationship_type,
                confidence,
                evidence,
                model_name,
                signal_contributions_json,
                supporting_chunks_json,
                review_band,
                null_sample_size,
                source_file_id,
                target_file_id,
            ),
        )
