import os

import pytest
from fastapi.testclient import TestClient

DB_URL = os.environ.get(
    "DATABASE_URL", "postgresql://impact_radar:impact_radar@localhost:15433/impact_radar"
)


@pytest.fixture(scope="session")
def client():
    os.environ["DATABASE_URL"] = DB_URL
    import psycopg

    try:
        psycopg.connect(DB_URL, connect_timeout=3).close()
    except Exception as e:  # pragma: no cover
        pytest.skip(f"PostgreSQL not reachable at {DB_URL}: {e}")

    from app.config import get_settings

    get_settings.cache_clear()
    from app.main import create_app

    with TestClient(create_app()) as c:  # runs the lifespan (opens the pool)
        yield c
