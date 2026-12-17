"""Repositories for AI grounding, AI generation audit log, and relationship explanations.

Port of AIGroundingRepository.java, AIGenerationRepository.java, ChangeEventRepository.java,
and RelationshipExplanationService.java.
"""

from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from psycopg import AsyncConnection

from app.schemas.common import CamelModel, Num


class ContextNotFoundError(LookupError):
    pass


@dataclass(frozen=True, slots=True)
class ChangeContext:
    change_event_id: UUID
    file_name: str
    change_summary: str
    diff: str
    lines_added: int
    lines_removed: int


@dataclass(frozen=True, slots=True)
class ImpactContext:
    change_event_id: UUID
    changed_file_name: str
    affected_file_name: str
    impact_depth: int
    path_count: int
    min_confidence: Decimal
    impact_score: Decimal
    impact_level: str
    path: str
    relationship_path: str
    relationship_type: str | None
    relationship_confidence: Decimal | None
    evidence: str | None


class RelationshipExplanation(CamelModel):
    source_file_id: UUID
    source_file_name: str
    target_file_id: UUID
    target_file_name: str
    relationship_type: str
    provenance: str
    confidence: Num
    evidence: str | None = None


async def get_change_context(conn: AsyncConnection, change_event_id: UUID) -> ChangeContext:
    async with conn.cursor() as cur:
        await cur.execute(
            """
            SELECT
                ce.id AS change_event_id,
                f.name AS file_name,
                ce.change_summary,
                ce.diff_text AS diff,
                ce.lines_added,
                ce.lines_removed
            FROM change_events ce
            JOIN files f ON f.id = ce.file_id
            WHERE ce.id = %s
            """,
            (change_event_id,),
        )
        row = await cur.fetchone()
    if not row:
        raise ContextNotFoundError(f"Change event not found: {change_event_id}")
    return ChangeContext(**row)


async def get_impact_context(
    conn: AsyncConnection, change_event_id: UUID, affected_file_id: UUID
) -> ImpactContext:
    async with conn.cursor() as cur:
        await cur.execute(
            """
            SELECT
                ce.id AS change_event_id,
                changed.name AS changed_file_name,
                affected.name AS affected_file_name,
                ip.impact_depth,
                ip.path_count,
                ip.min_confidence,
                ip.impact_score,
                ip.impact_level,
                ip.path,
                ip.relationship_path,
                fr.relationship_type,
                fr.confidence AS relationship_confidence,
                fr.evidence
            FROM impact_predictions ip
            JOIN change_events ce ON ce.id = ip.change_event_id
            JOIN files changed ON changed.id = ce.file_id
            JOIN files affected ON affected.id = ip.affected_file_id
            LEFT JOIN file_relationships fr
                ON fr.source_file_id = ce.file_id
               AND fr.target_file_id = ip.affected_file_id
            WHERE ip.change_event_id = %s
              AND ip.affected_file_id = %s
            """,
            (change_event_id, affected_file_id),
        )
        row = await cur.fetchone()
    if not row:
        raise ContextNotFoundError(
            f"Impact prediction not found for change={change_event_id}, file={affected_file_id}"
        )
    return ImpactContext(**row)


async def save_generation(
    conn: AsyncConnection,
    *,
    generation_type: str,
    change_event_id: UUID,
    affected_file_id: UUID | None,
    model_name: str,
    source_context: str,
    generated_text: str,
) -> None:
    async with conn.cursor() as cur:
        await cur.execute(
            """
            INSERT INTO ai_generations (
                generation_type,
                change_event_id,
                affected_file_id,
                model_name,
                source_context,
                generated_text
            )
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                generation_type,
                change_event_id,
                affected_file_id,
                model_name,
                source_context,
                generated_text,
            ),
        )


async def find_change_event_id_by_version(conn: AsyncConnection, version_id: UUID) -> UUID:
    async with conn.cursor() as cur:
        await cur.execute(
            """
            SELECT id
            FROM change_events
            WHERE new_version_id = %s
            LIMIT 1
            """,
            (version_id,),
        )
        row = await cur.fetchone()
    if not row:
        raise ContextNotFoundError(f"No change event found for version: {version_id}")
    return row["id"]


async def explain_relationship(
    conn: AsyncConnection, file_a: UUID, file_b: UUID
) -> RelationshipExplanation:
    async with conn.cursor() as cur:
        await cur.execute(
            """
            SELECT
                r.source_file_id,
                source.name AS source_file_name,
                r.target_file_id,
                target.name AS target_file_name,
                r.relationship_type,
                r.provenance,
                r.confidence,
                r.evidence
            FROM file_relationships r
            JOIN files source ON source.id = r.source_file_id
            JOIN files target ON target.id = r.target_file_id
            WHERE (r.source_file_id = %s AND r.target_file_id = %s)
               OR (r.source_file_id = %s AND r.target_file_id = %s)
            ORDER BY r.created_at DESC
            LIMIT 1
            """,
            (file_a, file_b, file_b, file_a),
        )
        row = await cur.fetchone()
    if not row:
        raise ContextNotFoundError(
            f"No authoritative relationship exists between {file_a} and {file_b}"
        )
    return RelationshipExplanation.model_validate(row)
