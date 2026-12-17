from dataclasses import dataclass
from uuid import UUID

from psycopg import AsyncConnection

from app.schemas.impact import ImpactPrediction


@dataclass(frozen=True)
class FileVersion:
    id: UUID
    file_id: UUID
    version_number: int
    content: str
    content_hash: str
    is_current: bool


_COLS = "id, file_id, version_number, content, content_hash, is_current"


def _to_version(row: dict) -> FileVersion:
    return FileVersion(**row)


async def find_current_version(conn: AsyncConnection, file_id: UUID) -> FileVersion | None:
    async with conn.cursor() as cur:
        await cur.execute(
            f"SELECT {_COLS} FROM file_versions WHERE file_id = %s AND is_current = TRUE",
            (file_id,),
        )
        row = await cur.fetchone()
        return _to_version(row) if row else None


async def find_file_name(conn: AsyncConnection, file_id: UUID) -> str:
    async with conn.cursor() as cur:
        await cur.execute("SELECT name FROM files WHERE id = %s", (file_id,))
        row = await cur.fetchone()
        if not row:
            raise LookupError(f"File not found: {file_id}")
        return row["name"]


async def mark_not_current(conn: AsyncConnection, version_id: UUID) -> None:
    await conn.execute("UPDATE file_versions SET is_current = FALSE WHERE id = %s", (version_id,))


async def insert_version(
    conn: AsyncConnection, file_id: UUID, version_number: int, content: str, content_hash: str
) -> FileVersion:
    async with conn.cursor() as cur:
        await cur.execute(
            f"""
            INSERT INTO file_versions
                (id, file_id, version_number, content, content_hash, is_current)
            VALUES (gen_random_uuid(), %s, %s, %s, %s, TRUE)
            RETURNING {_COLS}
            """,
            (file_id, version_number, content, content_hash),
        )
        return _to_version(await cur.fetchone())


async def record_change_event(
    conn: AsyncConnection,
    file_id: UUID,
    previous_version_id: UUID,
    new_version_id: UUID,
    summary: str,
    diff: str,
    lines_added: int,
    lines_removed: int,
) -> UUID:
    async with conn.cursor() as cur:
        await cur.execute(
            "SELECT record_change_event(%s, %s, %s, %s, %s, %s, %s) AS id",
            (file_id, previous_version_id, new_version_id, summary, diff,
             lines_added, lines_removed),
        )
        return (await cur.fetchone())["id"]


async def store_predictions(
    conn: AsyncConnection, change_event_id: UUID, predictions: list[ImpactPrediction]
) -> None:
    if not predictions:
        return
    async with conn.cursor() as cur:
        await cur.executemany(
            """
            INSERT INTO impact_predictions (
                change_event_id, affected_file_id, impact_depth, impact_score, impact_level,
                min_confidence, path, relationship_path, path_count,
                reach_score, severity, severity_rationale
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            [
                (change_event_id, p.affected_file_id, p.impact_depth, p.impact_score,
                 p.impact_level, p.min_confidence, p.path, p.relationship_path, p.path_count,
                 p.reach_score, p.severity, p.severity_rationale)
                for p in predictions
            ],
        )
