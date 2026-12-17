"""Connection pool + request-scoped connection dependency.

Plain psycopg 3, no ORM: the Java backend used JdbcClient and keeps its logic in
SQL functions, so the SQL is carried over as-is.
"""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from pgvector.psycopg import register_vector_async
from psycopg import AsyncConnection
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from app.config import Settings


async def _configure(conn: AsyncConnection) -> None:
    await register_vector_async(conn)
    # register_vector issues a query; end the implicit transaction so the pool
    # doesn't see the connection as "in transaction" when it is handed out.
    await conn.commit()


def create_pool(settings: Settings) -> AsyncConnectionPool:
    return AsyncConnectionPool(
        settings.database_url,
        min_size=settings.db_pool_min,
        max_size=settings.db_pool_max,
        kwargs={"row_factory": dict_row},
        configure=_configure,
        open=False,
    )


async def get_conn(request: Request) -> AsyncIterator[AsyncConnection]:
    """One pooled connection per request.

    Reads need nothing more. Anything that writes must wrap itself in ``conn.transaction()`` so it
    commits before the response is built: FastAPI may run this dependency's exit code *after* the
    response is sent, which is too late to be the commit point.
    """
    pool: AsyncConnectionPool = request.app.state.pool
    async with pool.connection() as conn:
        yield conn


Conn = Annotated[AsyncConnection, Depends(get_conn)]
