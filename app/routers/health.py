"""Spring Actuator-compatible health routes so nginx.conf and compose need no changes."""

from fastapi import APIRouter, Request, Response

router = APIRouter(prefix="/actuator", tags=["health"])


@router.get("/health")
async def health() -> dict:
    return {"status": "UP"}


@router.get("/health/liveness")
async def liveness() -> dict:
    return {"status": "UP"}


@router.get("/health/readiness")
async def readiness(request: Request, response: Response) -> dict:
    try:
        async with request.app.state.pool.connection() as conn:
            await conn.execute("SELECT 1")
    except Exception:
        response.status_code = 503
        return {"status": "DOWN"}
    return {"status": "UP"}


@router.get("/info")
async def info() -> dict:
    return {}
