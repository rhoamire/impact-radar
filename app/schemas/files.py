from uuid import UUID

from app.schemas.common import CamelModel


class FileResponse(CamelModel):
    id: UUID
    name: str
