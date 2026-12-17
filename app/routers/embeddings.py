"""Document chunking and embedding indexing endpoints."""

from uuid import UUID

from fastapi import APIRouter, HTTPException

from app.db import Conn
from app.services import embeddings

router = APIRouter(prefix="/api/embeddings", tags=["embeddings"])


@router.post("/{file_id}", status_code=202)
async def index_file(file_id: UUID, conn: Conn) -> None:
    try:
        await embeddings.index_current_version(conn, file_id)
    except embeddings.FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except embeddings.EmptyContentError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
