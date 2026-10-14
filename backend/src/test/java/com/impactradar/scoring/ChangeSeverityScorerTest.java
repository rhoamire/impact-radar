package com.impactradar.scoring;

import static com.impactradar.scoring.ScoringFixtures.PAYMENT_COSMETIC;
import static com.impactradar.scoring.ScoringFixtures.PAYMENT_REWRITE;
import static com.impactradar.scoring.ScoringFixtures.PAYMENT_TYPO_FIX;
import static com.impactradar.scoring.ScoringFixtures.PAYMENT_V1;
import static com.impactradar.scoring.ScoringFixtures.QA_PLAN;
import static com.impactradar.scoring.ScoringFixtures.UNRELATED_DOC;
import static org.assertj.core.api.Assertions.assertThat;

import org.junit.jupiter.api.Test;

class ChangeSeverityScorerTest {

    private final ChangeSeverityScorer scorer = new ChangeSeverityScorer();

    private ChangeSeverity assess(String oldText, String newText, String dependent) {
        return scorer.assess(scorer.profile(oldText, newText), dependent);
    }

    @Test
    void typoFixAndRewriteInTheSameFileGetDifferentSeverity() {
        ChangeSeverity typo = assess(PAYMENT_V1, PAYMENT_TYPO_FIX, QA_PLAN);
        ChangeSeverity rewrite = assess(PAYMENT_V1, PAYMENT_REWRITE, QA_PLAN);

        assertThat(typo.cosmetic()).isFalse();
        assertThat(typo.severity()).isLessThan(0.15);
        assertThat(rewrite.severity()).isGreaterThan(0.6);
        assertThat(rewrite.severity()).isGreaterThan(typo.severity() * 4);
    }

    @Test
    void whitespaceAndMarkdownOnlyEditsAreCosmetic() {
        ChangeSeverity cosmetic = assess(PAYMENT_V1, PAYMENT_COSMETIC, QA_PLAN);

        assertThat(cosmetic.cosmetic()).isTrue();
        assertThat(cosmetic.severity()).isZero();
        assertThat(scorer.isCosmetic(PAYMENT_V1, PAYMENT_COSMETIC)).isTrue();
    }

    @Test
    void anEditThatChangesAnIdentifierIsNotCosmetic() {
        String renamed = PAYMENT_V1.replace("payment_status", "payment_state");

        assertThat(scorer.isCosmetic(PAYMENT_V1, renamed)).isFalse();
    }

    @Test
    void sameRewriteMattersLessToADependentThatSharesNothingWithIt() {
        ChangeSeverity related = assess(PAYMENT_V1, PAYMENT_REWRITE, QA_PLAN);
        ChangeSeverity unrelated = assess(PAYMENT_V1, PAYMENT_REWRITE, UNRELATED_DOC);

        assertThat(related.evidenceOverlap()).isGreaterThan(unrelated.evidenceOverlap());
        assertThat(related.severity()).isGreaterThan(unrelated.severity());
    }

    @Test
    void missingDependentTextFallsBackToNeutralOverlap() {
        ChangeSeverity unknown = assess(PAYMENT_V1, PAYMENT_REWRITE, null);

        assertThat(unknown.overlapKnown()).isFalse();
        assertThat(unknown.evidenceOverlap()).isEqualTo(0.5);
    }

    @Test
    void rationaleExplainsBothFactors() {
        ChangeSeverity rewrite = assess(PAYMENT_V1, PAYMENT_REWRITE, QA_PLAN);

        assertThat(rewrite.rationale()).contains("magnitude").contains("overlap");
    }
}
