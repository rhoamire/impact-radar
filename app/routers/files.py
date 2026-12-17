from uuid import UUID

from fastapi import APIRouter, HTTPException

from app.db import Conn
from app.repositories import files as files_repo
from app.repositories import impact as impact_repo
from app.schemas.files import FileResponse
from app.schemas.impact import ImpactGraphResponse, ImpactPrediction

router = APIRouter(prefix="/api/files", tags=["files"])


@router.get("", response_model=list[FileResponse])
async def list_files(conn: Conn):
    return await files_repo.find_all_files(conn)


@router.get("/{file_id}/graph", response_model=ImpactGraphResponse)
async def get_graph(file_id: UUID, conn: Conn):
    try:
        return await impact_repo.get_graph(conn, file_id)
    except impact_repo.FileNotFound as e:
        # Java threw IllegalArgumentException here, which surfaced as a 500. 404 is the
        # correct status; the frontend only handles the happy path.
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.get("/{file_id}/impact", response_model=list[ImpactPrediction])
async def analyze_impact(file_id: UUID, conn: Conn):
    return await impact_repo.analyze(conn, file_id)
