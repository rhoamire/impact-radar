package com.impactradar.scoring;

import static org.assertj.core.api.Assertions.assertThat;

import java.util.List;

import org.junit.jupiter.api.Test;

class EmpiricalDistributionTest {

    @Test
    void percentileIncreasesWithTheValue() {
        EmpiricalDistribution d = EmpiricalDistribution.of(List.of(0.1, 0.2, 0.3, 0.4, 0.5));

        assertThat(d.percentile(0.05)).isLessThan(d.percentile(0.25));
        assertThat(d.percentile(0.25)).isLessThan(d.percentile(0.55));
    }

    @Test
    void smoothingNeverReturnsExactlyZeroOrOne() {
        EmpiricalDistribution d = EmpiricalDistribution.of(List.of(0.1, 0.2, 0.3));

        assertThat(d.percentile(-1.0)).isGreaterThan(0.0);
        assertThat(d.percentile(10.0)).isLessThan(1.0);
    }

    @Test
    void emptySampleIsUninformative() {
        EmpiricalDistribution d = EmpiricalDistribution.of(List.of());

        assertThat(d.percentile(0.9)).isEqualTo(0.5);
        assertThat(d.quantile(0.95)).isNaN();
    }

    @Test
    void pValueIsOneMinusPercentile() {
        EmpiricalDistribution d = EmpiricalDistribution.of(List.of(0.1, 0.2, 0.3, 0.4));

        assertThat(d.pValue(0.25)).isEqualTo(1.0 - d.percentile(0.25));
    }

    @Test
    void tiesCountAsAtLeastAsExtremeSoCommonDiscreteValuesAreNotRare() {
        // e.g. negated neighbour ranks: three of four random pairs are
        // already at the extreme value -1, so -1 must NOT look unusual.
        EmpiricalDistribution d = EmpiricalDistribution.of(List.of(-1.0, -1.0, -1.0, -5.0));

        assertThat(d.pValue(-1.0)).isGreaterThan(0.5);
        // a value beyond everything seen is still rare
        assertThat(d.pValue(0.0)).isLessThan(0.25);
    }

    @Test
    void reciprocalEvidenceIsZeroWhenMostRandomPairsAreAlsoMutualNeighbours() {
        EmpiricalDistribution mostlyMutual =
                EmpiricalDistribution.of(List.of(-1.0, -1.0, -1.0, -1.0, -2.0, -3.0));

        double evidence = CorpusProfile.evidenceFromPValue(mostlyMutual.pValue(-1.0));

        assertThat(evidence).isZero();
    }
}
