from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.db import create_pool
from app.mcp_server import mcp, set_pool
from app.routers import (
    candidates,
    embeddings,
    evaluation,
    files,
    genai,
    health,
    semantic_search,
    versions,
)


def create_app() -> FastAPI:
    settings = get_settings()
    mcp_app = mcp.http_app(path="/")

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        pool = create_pool(settings)
        await pool.open(wait=True, timeout=30)
        app.state.pool = pool
        set_pool(pool)
        try:
            async with mcp_app.lifespan(app):
                yield
        finally:
            set_pool(None)
            await pool.close()

    app = FastAPI(title="Impact Radar", version="0.1.0", lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    app.include_router(health.router)
    app.include_router(files.router)
    app.include_router(versions.router)
    app.include_router(embeddings.router)
    app.include_router(semantic_search.router)
    app.include_router(candidates.router)
    app.include_router(evaluation.router)
    app.include_router(genai.router)
    app.mount("/mcp", mcp_app)
    return app


app = create_app()
