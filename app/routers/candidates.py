"""Relationship candidate discovery, listing, and human review endpoints."""

from uuid import UUID

from fastapi import APIRouter, HTTPException
from psycopg import Error as PsycopgError

from app.db import Conn
from app.repositories import candidates as cand_repo
from app.schemas.candidates import (
    CorpusScoreReport,
    RelationshipCandidateResponse,
    RelationshipCandidateResult,
    ReviewCandidateRequest,
)
from app.services import relationship_candidates as cand_service

router = APIRouter(prefix="/api", tags=["candidates"])


@router.get("/files/{file_id}/candidates", response_model=list[RelationshipCandidateResponse])
async def get_candidates(file_id: UUID, conn: Conn) -> list[RelationshipCandidateResponse]:
    return await cand_repo.find_by_file(conn, file_id)


@router.post("/candidates/{candidate_id}/accept")
async def accept_candidate(candidate_id: UUID, conn: Conn) -> None:
    try:
        await cand_repo.accept(conn, candidate_id)
    except PsycopgError as e:
        raise HTTPException(
            status_code=409,
            detail="Relationship candidate cannot be accepted in its current state.",
        ) from e


@router.post("/candidates/{candidate_id}/reject")
async def reject_candidate(candidate_id: UUID, conn: Conn) -> None:
    try:
        await cand_repo.reject(conn, candidate_id)
    except PsycopgError as e:
        raise HTTPException(
            status_code=409,
            detail="Relationship candidate cannot be rejected in its current state.",
        ) from e


@router.post("/candidates/{candidate_id}/undo")
async def undo_candidate(candidate_id: UUID, conn: Conn) -> None:
    try:
        await cand_repo.undo(conn, candidate_id)
    except PsycopgError as e:
        raise HTTPException(
            status_code=409,
            detail="Relationship candidate cannot be undone in its current state.",
        ) from e


@router.patch("/semantic-candidates/{candidate_id}", status_code=204)
async def review_candidate(
    candidate_id: UUID, request: ReviewCandidateRequest, conn: Conn
) -> None:
    status = request.status.upper()
    if status == "ACCEPTED":
        await cand_repo.accept(conn, candidate_id)
    elif status == "REJECTED":
        await cand_repo.reject(conn, candidate_id)
    else:
        raise HTTPException(status_code=400, detail="Status must be ACCEPTED or REJECTED")


@router.post("/semantic-candidates/{file_id}", response_model=list[RelationshipCandidateResult])
async def discover_candidates(file_id: UUID, conn: Conn) -> list[RelationshipCandidateResult]:
    try:
        return await cand_service.discover_candidates(conn, file_id)
    except cand_service.MissingVersionError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except cand_service.NotIndexedError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e


@router.get("/semantic-candidates/{file_id}/scores", response_model=CorpusScoreReport)
async def score_against_corpus(file_id: UUID, conn: Conn) -> CorpusScoreReport:
    try:
        return await cand_service.score_against_corpus(conn, file_id)
    except cand_service.NotIndexedError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
