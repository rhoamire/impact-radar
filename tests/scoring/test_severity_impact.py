"""Port of SeverityAwareImpactServiceTest.java."""

from decimal import ROUND_HALF_UP, Decimal
from uuid import uuid4

from app.schemas.impact import ImpactPrediction
from app.services import severity_impact as svc
from tests.scoring.fixtures import PAYMENT_REWRITE, PAYMENT_TYPO_FIX, PAYMENT_V1, QA_PLAN

QA_ID = uuid4()
PAYMENT_TYPO = PAYMENT_TYPO_FIX


def qa_reach() -> ImpactPrediction:
    # Direct dependent, reach 0.85 (HIGH on reach alone).
    return ImpactPrediction(
        affected_file_id=QA_ID, affected_file_name="QA Test Plan", impact_depth=1, path_count=1,
        min_confidence=Decimal("1.0000"), impact_score=Decimal("0.850000"), impact_level="HIGH",
        path="Payment Service Design -> QA Test Plan",
        relationship_path="depends_on", provenance_path="EXPLICIT",
    )


def run(new_text: str) -> list[ImpactPrediction]:
    return svc.adjust(PAYMENT_V1, new_text, [qa_reach()], {QA_ID: QA_PLAN}.get)


def test_typo_fix_and_rewrite_produce_different_blast_radii():
    typo = run(PAYMENT_TYPO)[0]
    rewrite = run(PAYMENT_REWRITE)[0]

    assert typo.reach_score == rewrite.reach_score  # same file, same graph position
    assert typo.impact_level == "LOW"
    assert rewrite.impact_level in ("MEDIUM", "HIGH")
    assert rewrite.impact_score > typo.impact_score * 4


def test_impact_is_reach_times_severity():
    rewrite = run(PAYMENT_REWRITE)[0]
    expected = (rewrite.reach_score * rewrite.severity).quantize(
        Decimal("0.000001"), rounding=ROUND_HALF_UP
    )

    assert rewrite.impact_score == expected
    assert rewrite.severity_rationale and rewrite.severity_rationale.strip()


def test_cosmetic_edit_triggers_nothing():
    cosmetic = PAYMENT_V1.replace("The Payment Service", "The **Payment Service**")
    assert run(cosmetic) == []


def test_level_thresholds_match_the_sql_analysis():
    assert svc.level_for(Decimal("0.75")) == "HIGH"
    assert svc.level_for(Decimal("0.45")) == "MEDIUM"
    assert svc.level_for(Decimal("0.449999")) == "LOW"


def test_multi_hop_dependent_is_scored_against_its_first_hop():
    first_hop, deep = uuid4(), uuid4()
    reach = [
        ImpactPrediction(
            affected_file_id=first_hop, affected_file_name="QA Test Plan", impact_depth=1,
            path_count=1, min_confidence=Decimal("1"), impact_score=Decimal("0.85"),
            impact_level="HIGH", path="A -> QA Test Plan", relationship_path="depends_on",
            provenance_path="EXPLICIT",
        ),
        ImpactPrediction(
            affected_file_id=deep, affected_file_name="Runbook", impact_depth=2, path_count=1,
            min_confidence=Decimal("1"), impact_score=Decimal("0.7225"), impact_level="MEDIUM",
            path="A -> QA Test Plan -> Runbook", relationship_path="depends_on -> depends_on",
            provenance_path="EXPLICIT -> EXPLICIT",
        ),
    ]
    looked_up: list = []

    def lookup(file_id):
        looked_up.append(file_id)
        return QA_PLAN

    out = svc.adjust(PAYMENT_V1, PAYMENT_REWRITE, reach, lookup)

    assert set(looked_up) == {first_hop}  # the deep dependent never triggers its own lookup
    assert [r.affected_file_name for r in out][0] == "QA Test Plan"
    assert out[0].impact_score >= out[1].impact_score
