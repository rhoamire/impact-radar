from uuid import UUID

from pydantic import model_validator

from app.schemas.common import CamelModel, Num


class ImpactPrediction(CamelModel):
    """One affected document.

    For a recorded change, impact_score = reach_score x severity. For the what-if
    view (no concrete change) only reach_score applies and severity fields are null.
    """

    affected_file_id: UUID
    affected_file_name: str
    impact_depth: int
    path_count: int
    min_confidence: Num
    impact_score: Num
    impact_level: str
    path: str | None
    relationship_path: str | None
    provenance_path: str | None
    reach_score: Num | None = None
    severity: Num | None = None
    severity_rationale: str | None = None

    @model_validator(mode="after")
    def _default_reach(self) -> "ImpactPrediction":
        # Mirrors the Java reach-only constructor: reachScore = impactScore.
        if self.reach_score is None and self.severity is None:
            self.reach_score = self.impact_score
        return self


class GraphNode(CamelModel):
    id: UUID
    name: str
    depth: int
    impact_score: Num | None
    impact_level: str
    provenance: str | None


class GraphEdge(CamelModel):
    source: UUID
    target: UUID
    relationship_type: str
    provenance: str | None
    evidence: str | None


class ImpactGraphResponse(CamelModel):
    root: GraphNode
    nodes: list[GraphNode]
    edges: list[GraphEdge]
