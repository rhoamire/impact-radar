"""Persistence for document chunk embeddings.

Port of EmbeddingRepository.java.
"""

from collections.abc import Sequence
from uuid import UUID

from psycopg import AsyncConnection


async def save_embedding(
    conn: AsyncConnection,
    version_id: UUID,
    chunk_index: int,
    content: str,
    content_hash: str,
    embedding: Sequence[float],
) -> None:
    vector_literal = "[" + ",".join(str(x) for x in embedding) + "]"
    async with conn.cursor() as cur:
        await cur.execute(
            """
            INSERT INTO document_chunks (
                file_version_id,
                chunk_index,
                content,
                content_hash,
                embedding
            )
            VALUES (%s, %s, %s, %s, CAST(%s AS vector))
            ON CONFLICT (file_version_id, chunk_index)
            DO UPDATE SET
                content = EXCLUDED.content,
                content_hash = EXCLUDED.content_hash,
                embedding = EXCLUDED.embedding
            """,
            (version_id, chunk_index, content, content_hash, vector_literal),
        )


async def delete_chunks_from(
    conn: AsyncConnection, version_id: UUID, first_stale_index: int
) -> None:
    async with conn.cursor() as cur:
        await cur.execute(
            """
            DELETE FROM document_chunks
            WHERE file_version_id = %s
              AND chunk_index >= %s
            """,
            (version_id, first_stale_index),
        )
