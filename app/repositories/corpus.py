"""Loads the current corpus (versions + embedded chunks) for corpus-relative scoring.

Port of CorpusRepository.java.
"""

from uuid import UUID

from psycopg import AsyncConnection

from app.scoring.corpus_profile import Chunk, CorpusDoc


def parse_vector(text: str) -> list[float]:
    body = text.strip()
    if body.startswith("["):
        body = body[1:]
    if body.endswith("]"):
        body = body[:-1]
    if not body:
        return []
    return [float(part.strip()) for part in body.split(",")]


async def load_current_corpus(conn: AsyncConnection) -> list[CorpusDoc]:
    async with conn.cursor() as cur:
        await cur.execute(
            """
            SELECT
                f.id AS file_id,
                f.name AS file_name,
                fv.content AS doc_content,
                dc.chunk_index,
                dc.content AS chunk_content,
                dc.embedding::text AS embedding
            FROM document_chunks dc
            JOIN file_versions fv
                ON fv.id = dc.file_version_id
               AND fv.is_current = TRUE
            JOIN files f
                ON f.id = fv.file_id
            ORDER BY f.id, dc.chunk_index
            """
        )
        rows = await cur.fetchall()

    by_file: dict[UUID, list[dict]] = {}
    for row in rows:
        by_file.setdefault(row["file_id"], []).append(row)

    docs: list[CorpusDoc] = []
    for file_rows in by_file.values():
        first = file_rows[0]
        chunks = [
            Chunk(
                index=r["chunk_index"],
                text=r["chunk_content"],
                embedding=parse_vector(r["embedding"]),
            )
            for r in file_rows
        ]
        docs.append(
            CorpusDoc(
                file_id=first["file_id"],
                name=first["file_name"],
                content=first["doc_content"],
                chunks=chunks,
            )
        )
    return docs


async def fingerprint(conn: AsyncConnection) -> str:
    async with conn.cursor() as cur:
        await cur.execute(
            """
            SELECT COALESCE(
                md5(string_agg(
                    f.name || '|' || fv.id::text || '|'
                        || dc.chunk_index || '|' || dc.content_hash,
                    ',' ORDER BY fv.id, dc.chunk_index
                )),
                'empty'
            ) AS fp
            FROM document_chunks dc
            JOIN file_versions fv
                ON fv.id = dc.file_version_id
               AND fv.is_current = TRUE
            JOIN files f
                ON f.id = fv.file_id
            """
        )
        row = await cur.fetchone()
        return row["fp"] if row else "empty"
