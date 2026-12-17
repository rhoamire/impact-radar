"""Port of EmpiricalDistributionTest.java."""

import math

from app.scoring.corpus_profile import evidence_from_p_value
from app.scoring.empirical import EmpiricalDistribution


def test_percentile_increases_with_value():
    d = EmpiricalDistribution.of([0.1, 0.2, 0.3, 0.4, 0.5])
    assert d.percentile(0.05) < d.percentile(0.25) < d.percentile(0.55)


def test_smoothing_never_returns_zero_or_one():
    d = EmpiricalDistribution.of([0.1, 0.2, 0.3])
    assert d.percentile(-1.0) > 0.0
    assert d.percentile(10.0) < 1.0


def test_empty_sample_is_uninformative():
    d = EmpiricalDistribution.of([])
    assert d.percentile(0.9) == 0.5
    assert math.isnan(d.quantile(0.95))


def test_p_value_is_one_minus_percentile():
    d = EmpiricalDistribution.of([0.1, 0.2, 0.3, 0.4])
    assert d.p_value(0.25) == 1.0 - d.percentile(0.25)


def test_ties_count_as_at_least_as_extreme():
    d = EmpiricalDistribution.of([-1.0, -1.0, -1.0, -5.0])
    assert d.p_value(-1.0) > 0.5
    assert d.p_value(0.0) < 0.25


def test_reciprocal_evidence_is_zero_when_mostly_mutual():
    mostly_mutual = EmpiricalDistribution.of([-1.0, -1.0, -1.0, -1.0, -2.0, -3.0])
    assert evidence_from_p_value(mostly_mutual.p_value(-1.0)) == 0.0
