"""Port of ChangeSeverityScorerTest.java."""

from app.scoring import severity as scorer
from tests.scoring.fixtures import (
    PAYMENT_COSMETIC,
    PAYMENT_REWRITE,
    PAYMENT_TYPO_FIX,
    PAYMENT_V1,
    QA_PLAN,
    UNRELATED_DOC,
)


def assess(old, new, dependent):
    return scorer.assess(scorer.profile(old, new), dependent)


def test_typo_fix_and_rewrite_in_the_same_file_get_different_severity():
    typo = assess(PAYMENT_V1, PAYMENT_TYPO_FIX, QA_PLAN)
    rewrite = assess(PAYMENT_V1, PAYMENT_REWRITE, QA_PLAN)

    assert typo.cosmetic is False
    assert typo.severity < 0.15
    assert rewrite.severity > 0.6
    assert rewrite.severity > typo.severity * 4


def test_whitespace_and_markdown_only_edits_are_cosmetic():
    cosmetic = assess(PAYMENT_V1, PAYMENT_COSMETIC, QA_PLAN)

    assert cosmetic.cosmetic is True
    assert cosmetic.severity == 0
    assert scorer.is_cosmetic(PAYMENT_V1, PAYMENT_COSMETIC) is True


def test_an_edit_that_changes_an_identifier_is_not_cosmetic():
    renamed = PAYMENT_V1.replace("payment_status", "payment_state")
    assert scorer.is_cosmetic(PAYMENT_V1, renamed) is False


def test_same_rewrite_matters_less_to_a_dependent_that_shares_nothing_with_it():
    related = assess(PAYMENT_V1, PAYMENT_REWRITE, QA_PLAN)
    unrelated = assess(PAYMENT_V1, PAYMENT_REWRITE, UNRELATED_DOC)

    assert related.evidence_overlap > unrelated.evidence_overlap
    assert related.severity > unrelated.severity


def test_missing_dependent_text_falls_back_to_neutral_overlap():
    unknown = assess(PAYMENT_V1, PAYMENT_REWRITE, None)

    assert unknown.overlap_known is False
    assert unknown.evidence_overlap == 0.5


def test_rationale_explains_both_factors():
    rewrite = assess(PAYMENT_V1, PAYMENT_REWRITE, QA_PLAN)
    assert "magnitude" in rewrite.rationale and "overlap" in rewrite.rationale
