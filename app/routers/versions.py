"""Versions and change events."""

from uuid import UUID

from fastapi import APIRouter, HTTPException

from app.db import Conn
from app.repositories import version_history as history
from app.schemas.versions import (
    ChangeDetailResponse,
    CreateVersionRequest,
    CreateVersionResponse,
    VersionSummaryResponse,
)
from app.services import versions

router = APIRouter(prefix="/api", tags=["versions"])


@router.post("/files/{file_id}/versions", status_code=201, response_model=CreateVersionResponse)
async def create_version(file_id: UUID, request: CreateVersionRequest, conn: Conn):
    try:
        return await versions.create_version(conn, file_id, request.content)
    except versions.NoCurrentVersion as e:
        raise HTTPException(404, str(e)) from e
    except versions.IdenticalContent as e:
        # Java threw IllegalArgumentException here (a 500). 409 says what actually happened.
        raise HTTPException(409, str(e)) from e


@router.get("/files/{file_id}/versions", response_model=list[VersionSummaryResponse])
async def get_versions(file_id: UUID, conn: Conn):
    return await history.find_versions(conn, file_id)


@router.get("/versions/{version_id}/change", response_model=ChangeDetailResponse)
async def get_change(version_id: UUID, conn: Conn):
    try:
        return await history.find_change(conn, version_id)
    except history.ChangeNotFound as e:
        raise HTTPException(404, str(e)) from e
