"""FastMCP server exposing Impact Radar tools at /mcp.

Port of ImpactRadarTools.java.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID

from fastmcp import FastMCP
from mcp.types import ToolAnnotations
from psycopg import AsyncConnection
from psycopg_pool import AsyncConnectionPool

from app.repositories import ai as ai_repo
from app.repositories import impact as impact_repo
from app.services import genai

mcp = FastMCP(
    name="impact-radar",
    instructions=(
        "Impact Radar provides document change-impact analysis, "
        "relationship analysis, and change summaries."
    ),
)

_pool: AsyncConnectionPool | None = None


def set_pool(pool: AsyncConnectionPool | None) -> None:
    global _pool
    _pool = pool


@asynccontextmanager
async def _connection() -> AsyncIterator[AsyncConnection]:
    if _pool is None:
        raise RuntimeError("Database pool is not initialized")
    async with _pool.connection() as conn:
        yield conn


@mcp.tool(
    name="analyze_impact",
    description="Analyze the downstream documents affected by a change to a technical document.",
    annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False),
)
async def analyze_impact(file_id: UUID) -> list[dict]:
    async with _connection() as conn:
        predictions = await impact_repo.analyze(conn, file_id)
    return [p.model_dump(by_alias=True, mode="json") for p in predictions]


@mcp.tool(
    name="explain_relationship",
    description="Explain the authoritative relationship between two technical documents.",
    annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False),
)
async def explain_relationship(file_a: UUID, file_b: UUID) -> dict:
    async with _connection() as conn:
        explanation = await ai_repo.explain_relationship(conn, file_a, file_b)
    return explanation.model_dump(by_alias=True, mode="json")


@mcp.tool(
    name="summarize_change",
    description="Generate a concise technical summary of a document version change.",
    annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False),
)
async def summarize_change(version_id: UUID) -> str:
    async with _connection() as conn:
        change_event_id = await ai_repo.find_change_event_id_by_version(conn, version_id)
        return await genai.summarize_change(conn, change_event_id)
