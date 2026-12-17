"""Wire-format contract with the React client (no database needed)."""

import json
from decimal import Decimal
from uuid import uuid4

from app.schemas.impact import GraphNode, ImpactPrediction


def _prediction(**overrides) -> ImpactPrediction:
    base = dict(
        affected_file_id=uuid4(),
        affected_file_name="Payment Service Design",
        impact_depth=1,
        path_count=1,
        min_confidence=Decimal("1.0000"),
        impact_score=Decimal("0.850000"),
        impact_level="HIGH",
        path="A -> B",
        relationship_path="depends_on",
        provenance_path="EXPLICIT",
    )
    return ImpactPrediction(**{**base, **overrides})


def test_prediction_is_camel_case_with_numeric_scores():
    data = json.loads(_prediction().model_dump_json(by_alias=True))

    assert set(data) == {
        "affectedFileId", "affectedFileName", "impactDepth", "pathCount", "minConfidence",
        "impactScore", "impactLevel", "path", "relationshipPath", "provenancePath",
        "reachScore", "severity", "severityRationale",
    }
    # Jackson emits BigDecimal as a JSON number, never a string.
    assert isinstance(data["impactScore"], float) and data["impactScore"] == 0.85
    assert isinstance(data["minConfidence"], float)


def test_reach_only_prediction_mirrors_java_constructor():
    data = json.loads(_prediction().model_dump_json(by_alias=True))
    assert data["reachScore"] == data["impactScore"]
    assert data["severity"] is None and data["severityRationale"] is None


def test_severity_prediction_keeps_reach_separate():
    p = _prediction(
        impact_score=Decimal("0.4250"), reach_score=Decimal("0.85"),
        severity=Decimal("0.5000"), severity_rationale="identifier changed",
    )
    data = json.loads(p.model_dump_json(by_alias=True))
    assert data["reachScore"] == 0.85 and data["severity"] == 0.5


def test_decimal_stays_decimal_in_memory():
    # scoring code needs ROUND_HALF_UP on Decimal, never float round()
    assert isinstance(_prediction().impact_score, Decimal)


def test_root_node_nulls_are_emitted():
    node = GraphNode(
        id=uuid4(), name="x", depth=0, impact_score=None, impact_level="ROOT", provenance="ROOT"
    )
    data = json.loads(node.model_dump_json(by_alias=True))
    assert data["impactScore"] is None and data["impactLevel"] == "ROOT"
