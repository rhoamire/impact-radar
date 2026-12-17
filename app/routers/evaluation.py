"""Semantic discovery evaluation endpoint."""

from fastapi import APIRouter

from app.db import Conn
from app.repositories import semantic_evaluation as eval_repo
from app.schemas.candidates import SemanticEvaluationResult

router = APIRouter(prefix="/api/semantic-evaluation", tags=["evaluation"])


@router.get("", response_model=SemanticEvaluationResult)
async def evaluate(conn: Conn) -> SemanticEvaluationResult:
    return await eval_repo.evaluate(conn)
