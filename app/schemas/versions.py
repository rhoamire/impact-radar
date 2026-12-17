from datetime import datetime
from uuid import UUID

from pydantic import field_validator

from app.schemas.common import CamelModel
from app.schemas.impact import ImpactPrediction


class CreateVersionRequest(CamelModel):
    content: str

    @field_validator("content")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Document content must not be blank")
        return v


class CreateVersionResponse(CamelModel):
    version_id: UUID
    version_number: int
    change_event_id: UUID
    diff: str
    lines_added: int
    lines_removed: int
    impact: list[ImpactPrediction]
    cosmetic: bool  # true when the edit was whitespace/formatting only and triggered no impact


class VersionSummaryResponse(CamelModel):
    version_id: UUID
    version_number: int
    current: bool
    created_at: datetime
    change_event_id: UUID | None
    lines_added: int
    lines_removed: int


class ChangeDetailResponse(CamelModel):
    change_event_id: UUID
    file_id: UUID
    file_name: str
    previous_version_id: UUID | None
    previous_version_number: int | None
    new_version_id: UUID
    new_version_number: int
    created_at: datetime
    change_summary: str | None
    diff_text: str | None
    lines_added: int
    lines_removed: int
