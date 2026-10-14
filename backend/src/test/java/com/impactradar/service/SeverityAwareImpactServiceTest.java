package com.impactradar.service;

import static org.assertj.core.api.Assertions.assertThat;

import java.math.BigDecimal;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import org.junit.jupiter.api.Test;

import com.impactradar.dto.ImpactPredictionResponse;
import com.impactradar.scoring.ChangeSeverityScorer;

class SeverityAwareImpactServiceTest {

    private static final String PAYMENT_V1 = """
            # Payment Service Design
            The Payment Service implements /payments.
            It returns payment_intent_id and payment_status.
            Clients must send an idempotency_key with every request.
            Refunds are issued through /refunds and the settlement job runs nightly.
            Retries use exponential backoff with a maximum of five attempts.
            """;

    private static final String PAYMENT_TYPO = PAYMENT_V1.replace("exponential", "exponetial");

    private static final String PAYMENT_REWRITE = """
            # Payment Service Design
            The Payment Service now exposes /v2/charges instead of the old endpoint.
            Responses carry charge_id and charge_state, and authorization_token replaces
            idempotency_key. Clients authenticate with signed requests and webhook callbacks
            report asynchronous capture results through /webhooks.
            """;

    private static final String QA_PLAN = """
            QA validates Payment Service behavior.
            Tests cover /payments, payment_intent_id, payment_status, and idempotency_key.
            """;

    private final UUID qaId = UUID.randomUUID();
    private final SeverityAwareImpactService service =
            new SeverityAwareImpactService(new ChangeSeverityScorer(), null);

    private ImpactPredictionResponse qaReach() {
        // Direct dependent, reach 0.85 (HIGH on reach alone).
        return new ImpactPredictionResponse(
                qaId, "QA Test Plan", 1, 1,
                new BigDecimal("1.0000"), new BigDecimal("0.850000"), "HIGH",
                "Payment Service Design -> QA Test Plan",
                "depends_on", "EXPLICIT"
        );
    }

    private List<ImpactPredictionResponse> run(String newText) {
        return service.adjust(
                PAYMENT_V1, newText, List.of(qaReach()),
                Map.of(qaId, QA_PLAN)::get
        );
    }

    @Test
    void typoFixAndRewriteProduceDifferentBlastRadii() {
        ImpactPredictionResponse typo = run(PAYMENT_TYPO).get(0);
        ImpactPredictionResponse rewrite = run(PAYMENT_REWRITE).get(0);

        // Same file, same graph position, same reach...
        assertThat(typo.reachScore()).isEqualByComparingTo(rewrite.reachScore());

        // ...but very different impact.
        assertThat(typo.impactLevel()).isEqualTo("LOW");
        assertThat(rewrite.impactLevel()).isIn("MEDIUM", "HIGH");
        assertThat(rewrite.impactScore())
                .isGreaterThan(typo.impactScore().multiply(new BigDecimal("4")));
    }

    @Test
    void impactIsReachTimesSeverity() {
        ImpactPredictionResponse rewrite = run(PAYMENT_REWRITE).get(0);

        BigDecimal expected = rewrite.reachScore()
                .multiply(rewrite.severity())
                .setScale(6, java.math.RoundingMode.HALF_UP);

        assertThat(rewrite.impactScore()).isEqualByComparingTo(expected);
        assertThat(rewrite.severityRationale()).isNotBlank();
    }

    @Test
    void cosmeticEditTriggersNothing() {
        String cosmetic = PAYMENT_V1.replace("The Payment Service", "The **Payment Service**");

        assertThat(run(cosmetic)).isEmpty();
    }

    @Test
    void levelThresholdsMatchTheSqlAnalysis() {
        assertThat(SeverityAwareImpactService.levelFor(new BigDecimal("0.75"))).isEqualTo("HIGH");
        assertThat(SeverityAwareImpactService.levelFor(new BigDecimal("0.45"))).isEqualTo("MEDIUM");
        assertThat(SeverityAwareImpactService.levelFor(new BigDecimal("0.449999"))).isEqualTo("LOW");
    }
}
