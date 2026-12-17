from psycopg import AsyncConnection

from app.schemas.files import FileResponse


async def find_all_files(conn: AsyncConnection) -> list[FileResponse]:
    async with conn.cursor() as cur:
        await cur.execute("SELECT id, name FROM files ORDER BY name")
        return [FileResponse.model_validate(r) for r in await cur.fetchall()]
