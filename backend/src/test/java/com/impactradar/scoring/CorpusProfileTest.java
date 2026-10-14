package com.impactradar.scoring;

import static org.assertj.core.api.Assertions.assertThat;

import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.Test;

import com.impactradar.scoring.ConfidenceBreakdown.Band;

class CorpusProfileTest {

    @Test
    void noisyOrStacksIndependentEvidenceAndNeverClaimsCertainty() {
        assertThat(CorpusProfile.noisyOr(List.of(0.5, 0.5))).isEqualTo(0.75);
        assertThat(CorpusProfile.noisyOr(List.of(0.99, 0.99)))
                .isEqualTo(CorpusProfile.CONFIDENCE_CAP);
        assertThat(CorpusProfile.noisyOr(List.of(0.0, 0.0))).isZero();
    }

    @Test
    void signalsDerivedFromTheSameSimilaritiesDoNotStack() {
        double both = CorpusProfile.combine(Map.of(
                CorpusProfile.SEMANTIC, 0.9,
                CorpusProfile.RECIPROCAL, 0.9
        ));
        double one = CorpusProfile.combine(Map.of(CorpusProfile.SEMANTIC, 0.9));

        assertThat(both).isEqualTo(one);
    }

    @Test
    void genuinelyDifferentEvidenceDoesStack() {
        double embeddingOnly = CorpusProfile.combine(Map.of(CorpusProfile.SEMANTIC, 0.6));
        double withMention = CorpusProfile.combine(Map.of(
                CorpusProfile.SEMANTIC, 0.6,
                CorpusProfile.MENTION, 0.6
        ));

        assertThat(withMention).isGreaterThan(embeddingOnly);
    }

    @Test
    void aPlantedLinkOutscoresUnrelatedPairsAcrossSeeds() {
        for (long seed = 1; seed <= 3; seed++) {
            CorpusProfile profile =
                    new CorpusProfile(ScoringFixtures.syntheticCorpus(14, seed), seed);

            ConfidenceBreakdown link = profile.score(0, 1);

            assertThat(link.band()).isEqualTo(Band.HIGH_EVIDENCE);
            assertThat(link.confidence()).isGreaterThan(0.9);

            ConfidenceBreakdown noise = profile.score(2, 3);
            assertThat(link.confidence()).isGreaterThan(noise.confidence());
        }
    }

    @Test
    void unrelatedPairsAreMostlyIndistinguishableFromChance() {
        CorpusProfile profile =
                new CorpusProfile(ScoringFixtures.syntheticCorpus(14, 1), 1);

        int total = 0;
        int surfaced = 0;
        for (int i = 2; i < profile.size(); i++) {
            for (int j = i + 1; j < profile.size(); j++) {
                total++;
                if (profile.score(i, j).band() != Band.BELOW_FLOOR) {
                    surfaced++;
                }
            }
        }

        // The band floor is the 95th percentile of the corpus's own null,
        // so only a small share of pure-noise pairs may surface.
        assertThat((double) surfaced / total).isLessThan(0.15);
    }

    @Test
    void explicitMentionDominatesWhenThereIsNoSemanticOverlap() {
        List<CorpusDoc> docs = ScoringFixtures.corpusWithMentionOnlyLink(14, 1);
        CorpusProfile profile = new CorpusProfile(docs, 1);

        int mentionOnly = docs.size() - 1;
        ConfidenceBreakdown breakdown = profile.score(0, mentionOnly);

        assertThat(breakdown.signals().get(CorpusProfile.MENTION)).isGreaterThan(0.9);
        assertThat(breakdown.signals().get(CorpusProfile.MENTION))
                .isGreaterThan(breakdown.signals().get(CorpusProfile.SEMANTIC));
        assertThat(breakdown.signals().get(CorpusProfile.MENTION))
                .isGreaterThan(breakdown.signals().get(CorpusProfile.LEXICAL));
        assertThat(breakdown.band()).isNotEqualTo(Band.BELOW_FLOOR);
    }

    @Test
    void scoresAreReproducibleForAFixedSeed() {
        List<CorpusDoc> docs = ScoringFixtures.syntheticCorpus(10, 7);

        double first = new CorpusProfile(docs, 42).score(0, 1).confidence();
        double second = new CorpusProfile(docs, 42).score(0, 1).confidence();

        assertThat(first).isEqualTo(second);
    }

    @Test
    void everySignalIsReportedForExplanation() {
        CorpusProfile profile =
                new CorpusProfile(ScoringFixtures.syntheticCorpus(10, 7), 42);

        ConfidenceBreakdown breakdown = profile.score(0, 1);

        assertThat(breakdown.signals()).containsOnlyKeys(
                CorpusProfile.SEMANTIC,
                CorpusProfile.LEXICAL,
                CorpusProfile.MENTION,
                CorpusProfile.RECIPROCAL
        );
        assertThat(breakdown.supportingPairs()).isNotEmpty();
        assertThat(breakdown.nullSampleSize()).isPositive();
    }

    @Test
    void bandCutoffsComeFromTheCorpusAndStayOrdered() {
        CorpusProfile profile =
                new CorpusProfile(ScoringFixtures.syntheticCorpus(14, 1), 1);

        assertThat(profile.bandFloor()).isLessThanOrEqualTo(profile.bandHigh());
        assertThat(profile.bandHigh()).isLessThanOrEqualTo(1.0);
    }

    @Test
    void spuriousCandidatesPerDocumentStayNearTheBudgetAsTheCorpusGrows() {
        // A fixed pair-level rate gives a number of spurious candidates that
        // grows with N^2; the per-document budget must keep it roughly flat.
        for (int noiseDocs : new int[] {18, 58, 118}) {
            double perDocTotal = 0.0;
            for (long seed = 1; seed <= 3; seed++) {
                CorpusProfile profile =
                        new CorpusProfile(ScoringFixtures.syntheticCorpus(noiseDocs, seed), seed);
                int n = profile.size();

                int surfaced = 0;
                for (int i = 2; i < n; i++) {          // skip the planted pair (0,1)
                    for (int j = i + 1; j < n; j++) {
                        if (profile.score(i, j).band() != Band.BELOW_FLOOR) {
                            surfaced++;
                        }
                    }
                }
                perDocTotal += 2.0 * surfaced / (n - 2);
            }

            assertThat(perDocTotal / 3).isLessThan(1.6);
        }
    }

    @Test
    void displayedConfidenceIsCappedButTheBandUsesUncappedEvidence() {
        CorpusProfile profile =
                new CorpusProfile(ScoringFixtures.syntheticCorpus(14, 1), 1);

        ConfidenceBreakdown link = profile.score(0, 1);

        assertThat(link.confidence()).isLessThanOrEqualTo(CorpusProfile.CONFIDENCE_CAP);
        assertThat(link.evidenceScore()).isGreaterThanOrEqualTo(link.confidence());
    }
}
