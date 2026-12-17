"""Semantic similarity search endpoints."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, Query

from app.db import Conn
from app.repositories import semantic_search as search_repo
from app.schemas.candidates import SemanticSearchResult

router = APIRouter(prefix="/api/semantic-search", tags=["semantic-search"])


@router.get("/{file_id}", response_model=list[SemanticSearchResult])
async def search(
    file_id: UUID,
    conn: Conn,
    limit: int = Query(default=5),
) -> list[SemanticSearchResult]:
    if limit < 1 or limit > 20:
        raise HTTPException(status_code=400, detail="Limit must be between 1 and 20")
    return await search_repo.find_similar_documents(conn, file_id, limit)
