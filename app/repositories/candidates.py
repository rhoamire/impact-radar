"""Relationship candidate listing and review actions.

Port of RelationshipCandidateRepository.java & RelationshipCandidateReviewService.java.
"""

from uuid import UUID

from psycopg import AsyncConnection

from app.schemas.candidates import RelationshipCandidateResponse


async def find_by_file(
    conn: AsyncConnection, file_id: UUID
) -> list[RelationshipCandidateResponse]:
    async with conn.cursor() as cur:
        await cur.execute(
            """
            SELECT
                c.id,
                c.source_file_id,
                sf.name AS source_file_name,
                c.target_file_id,
                tf.name AS target_file_name,
                c.source_version_id,
                c.target_version_id,
                c.similarity,
                c.suggested_relationship_type,
                c.confidence,
                c.evidence,
                c.model_name,
                c.status,
                c.created_at,
                c.reviewed_at,
                c.signal_contributions::text AS signal_contributions,
                c.review_band
            FROM relationship_candidates c
            JOIN files sf ON sf.id = c.source_file_id
            JOIN files tf ON tf.id = c.target_file_id
            WHERE c.source_file_id = %s
               OR c.target_file_id = %s
            ORDER BY
                CASE
                    WHEN c.status = 'CANDIDATE' THEN 0
                    WHEN c.status = 'ACCEPTED' THEN 1
                    ELSE 2
                END,
                c.confidence DESC NULLS LAST,
                c.similarity DESC
            """,
            (file_id, file_id),
        )
        rows = await cur.fetchall()
        return [RelationshipCandidateResponse.model_validate(r) for r in rows]


async def accept(conn: AsyncConnection, candidate_id: UUID) -> None:
    async with conn.transaction():
        async with conn.cursor() as cur:
            await cur.execute("SELECT accept_relationship_candidate(%s)", (candidate_id,))


async def reject(conn: AsyncConnection, candidate_id: UUID) -> None:
    async with conn.transaction():
        async with conn.cursor() as cur:
            await cur.execute("SELECT reject_relationship_candidate(%s)", (candidate_id,))


async def undo(conn: AsyncConnection, candidate_id: UUID) -> None:
    async with conn.transaction():
        async with conn.cursor() as cur:
            await cur.execute("SELECT undo_relationship_candidate(%s)", (candidate_id,))
