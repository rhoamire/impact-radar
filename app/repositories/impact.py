from uuid import UUID

from psycopg import AsyncConnection

from app.schemas.impact import GraphEdge, GraphNode, ImpactGraphResponse, ImpactPrediction


class FileNotFound(Exception):
    def __init__(self, file_id: UUID):
        super().__init__(f"File not found: {file_id}")
        self.file_id = file_id


async def analyze(conn: AsyncConnection, file_id: UUID) -> list[ImpactPrediction]:
    """Reach-only analysis. The recursive CTE lives in Postgres (analyze_impact)."""
    async with conn.cursor() as cur:
        await cur.execute(
            """
            SELECT affected_file_id, affected_file_name, impact_depth, path_count,
                   min_confidence, impact_score, impact_level,
                   path, relationship_path, provenance_path
            FROM analyze_impact(%s)
            """,
            (file_id,),
        )
        return [ImpactPrediction.model_validate(r) for r in await cur.fetchall()]


# Relationships are stored dependent -> dependency, so impact traversal walks from the
# changed document (target) toward its dependents (source). Same query as the Java side.
_REACHABLE_EDGES = """
WITH RECURSIVE reachable AS (
    SELECT r.source_file_id, r.target_file_id, r.relationship_type, r.provenance, r.evidence,
           ARRAY[r.source_file_id, r.target_file_id] AS visited
    FROM file_relationships r
    WHERE r.target_file_id = %s

    UNION ALL

    SELECT r.source_file_id, r.target_file_id, r.relationship_type, r.provenance, r.evidence,
           reachable.visited || r.source_file_id
    FROM file_relationships r
    JOIN reachable ON r.target_file_id = reachable.source_file_id
    WHERE NOT (r.source_file_id = ANY(reachable.visited))
)
SELECT DISTINCT source_file_id, target_file_id, relationship_type, provenance, evidence
FROM reachable
"""


async def get_graph(conn: AsyncConnection, file_id: UUID) -> ImpactGraphResponse:
    predictions = await analyze(conn, file_id)

    async with conn.cursor() as cur:
        await cur.execute("SELECT name FROM files WHERE id = %s", (file_id,))
        row = await cur.fetchone()
        if row is None:
            raise FileNotFound(file_id)

        root = GraphNode(
            id=file_id, name=row["name"], depth=0,
            impact_score=None, impact_level="ROOT", provenance="ROOT",
        )
        nodes = [
            GraphNode(
                id=p.affected_file_id,
                name=p.affected_file_name,
                depth=p.impact_depth,
                impact_score=p.impact_score,
                impact_level=p.impact_level,
                provenance=p.provenance_path,
            )
            for p in predictions
        ]

        await cur.execute(_REACHABLE_EDGES, (file_id,))
        edges = [
            GraphEdge(
                source=r["source_file_id"],
                target=r["target_file_id"],
                relationship_type=r["relationship_type"],
                provenance=r["provenance"],
                evidence=r["evidence"],
            )
            for r in await cur.fetchall()
        ]

    return ImpactGraphResponse(root=root, nodes=nodes, edges=edges)
