"""GenAI summary and impact explanation endpoints."""

from uuid import UUID

from fastapi import APIRouter, HTTPException
from fastapi.responses import PlainTextResponse

from app.db import Conn
from app.repositories.ai import ContextNotFoundError
from app.services import genai

router = APIRouter(prefix="/api/genai", tags=["genai"])


@router.post("/changes/{change_event_id}/summary", response_class=PlainTextResponse)
async def summarize_change(change_event_id: UUID, conn: Conn) -> str:
    try:
        return await genai.summarize_change(conn, change_event_id)
    except ContextNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.post(
    "/changes/{change_event_id}/impact/{affected_file_id}/explanation",
    response_class=PlainTextResponse,
)
async def explain_impact(
    change_event_id: UUID, affected_file_id: UUID, conn: Conn
) -> str:
    try:
        return await genai.explain_impact(conn, change_event_id, affected_file_id)
    except ContextNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
