from uuid import UUID

from psycopg import AsyncConnection

from app.schemas.versions import ChangeDetailResponse, VersionSummaryResponse


class ChangeNotFound(Exception):
    def __init__(self, version_id: UUID):
        super().__init__(f"No change event found for version: {version_id}")


async def find_versions(conn: AsyncConnection, file_id: UUID) -> list[VersionSummaryResponse]:
    async with conn.cursor() as cur:
        await cur.execute(
            """
            SELECT fv.id AS version_id, fv.version_number, fv.is_current AS current,
                   fv.created_at, ce.id AS change_event_id,
                   COALESCE(ce.lines_added, 0) AS lines_added,
                   COALESCE(ce.lines_removed, 0) AS lines_removed
            FROM file_versions fv
            LEFT JOIN change_events ce ON ce.new_version_id = fv.id
            WHERE fv.file_id = %s
            ORDER BY fv.version_number DESC
            """,
            (file_id,),
        )
        return [VersionSummaryResponse.model_validate(r) for r in await cur.fetchall()]


async def find_change(conn: AsyncConnection, version_id: UUID) -> ChangeDetailResponse:
    async with conn.cursor() as cur:
        await cur.execute(
            """
            SELECT ce.id AS change_event_id, ce.file_id, f.name AS file_name,
                   ce.previous_version_id, pv.version_number AS previous_version_number,
                   ce.new_version_id, nv.version_number AS new_version_number,
                   ce.created_at, ce.change_summary, ce.diff_text,
                   ce.lines_added, ce.lines_removed
            FROM change_events ce
            JOIN files f ON f.id = ce.file_id
            JOIN file_versions nv ON nv.id = ce.new_version_id
            LEFT JOIN file_versions pv ON pv.id = ce.previous_version_id
            WHERE ce.new_version_id = %s
            LIMIT 1
            """,
            (version_id,),
        )
        row = await cur.fetchone()
        if row is None:
            raise ChangeNotFound(version_id)
        return ChangeDetailResponse.model_validate(row)
