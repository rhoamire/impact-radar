"""Version creation. Port of VersionService.createVersion (@Transactional)."""

import hashlib
from uuid import UUID

from psycopg import AsyncConnection

from app.repositories import documents as docs
from app.repositories import impact as impact_repo
from app.schemas.versions import CreateVersionResponse
from app.scoring import severity as scorer
from app.services import severity_impact, text_diff


class NoCurrentVersion(Exception):
    def __init__(self, file_id: UUID):
        super().__init__(f"No current version found for file: {file_id}")


class IdenticalContent(Exception):
    def __init__(self):
        super().__init__("New content is identical to the current version")


async def create_version(
    conn: AsyncConnection, file_id: UUID, new_content: str
) -> CreateVersionResponse:
    # Explicit transaction: the whole thing commits (or rolls back) BEFORE the response is built
    # and returned, so a client that immediately re-reads sees the new version.
    async with conn.transaction():
        previous = await docs.find_current_version(conn, file_id)
        if previous is None:
            raise NoCurrentVersion(file_id)

        diff = text_diff.diff(previous.content, new_content)
        if diff.lines_added == 0 and diff.lines_removed == 0:
            raise IdenticalContent()

        next_number = previous.version_number + 1
        content_hash = hashlib.sha256(new_content.encode("utf-8")).hexdigest()

        # the partial unique index allows one current version, so flip the old one first
        await docs.mark_not_current(conn, previous.id)
        new_version = await docs.insert_version(
            conn, file_id, next_number, new_content, content_hash
        )

        cosmetic = scorer.is_cosmetic(previous.content, new_content)
        summary = (
            f"Version {next_number} created from version {previous.version_number}: "
            f"{diff.lines_added} lines added, {diff.lines_removed} lines removed."
            + (
                " Cosmetic change (whitespace/formatting only): no downstream impact."
                if cosmetic
                else ""
            )
        )

        change_event_id = await docs.record_change_event(
            conn, file_id, previous.id, new_version.id,
            summary, diff.text, diff.lines_added, diff.lines_removed,
        )

        # impact(B | change) = reach(A -> B) x severity(change, B); cosmetic => no predictions
        reach = await impact_repo.analyze(conn, file_id)
        impact = await severity_impact.adjust_from_db(conn, previous.content, new_content, reach)
        await docs.store_predictions(conn, change_event_id, impact)

    return CreateVersionResponse(
        version_id=new_version.id,
        version_number=new_version.version_number,
        change_event_id=change_event_id,
        diff=diff.text,
        lines_added=diff.lines_added,
        lines_removed=diff.lines_removed,
        impact=impact,
        cosmetic=cosmetic,
    )
