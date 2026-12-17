"""Document chunking and embedding indexing service.

Port of EmbeddingIndexService.java.
"""

import hashlib
from uuid import UUID

from psycopg import AsyncConnection

from app.repositories import documents as doc_repo
from app.repositories import embeddings as emb_repo
from app.services import ollama
from app.services.chunking import chunk_text


class FileNotFoundError(LookupError):
    pass


class EmptyContentError(ValueError):
    pass


async def index_current_version(conn: AsyncConnection, file_id: UUID) -> None:
    version = await doc_repo.find_current_version(conn, file_id)
    if version is None:
        raise FileNotFoundError(f"No current version found for file: {file_id}")

    chunks = chunk_text(version.content)
    if not chunks:
        raise EmptyContentError(f"Document has no content to index: {file_id}")

    embedded: list[tuple[int, str, str, list[float]]] = []
    for idx, chunk in enumerate(chunks):
        vec = await ollama.embed(chunk)
        if len(vec) != ollama.EMBEDDING_DIMENSIONS:
            raise RuntimeError(
                f"Expected {ollama.EMBEDDING_DIMENSIONS}-dimensional embedding, got {len(vec)}"
            )
        digest = hashlib.sha256(chunk.encode("utf-8")).hexdigest()
        embedded.append((idx, chunk, digest, vec))

    async with conn.transaction():
        for idx, chunk, digest, vec in embedded:
            await emb_repo.save_embedding(conn, version.id, idx, chunk, digest, vec)
        await emb_repo.delete_chunks_from(conn, version.id, len(chunks))
