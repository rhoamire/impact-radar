package com.impactradar.scoring;

import java.util.ArrayList;
import java.util.List;
import java.util.Random;
import java.util.UUID;

/** Deterministic fixtures shared by the scoring tests. Test-only. */
final class ScoringFixtures {

    private ScoringFixtures() {
    }

    static final String PAYMENT_V1 = """
            # Payment Service Design
            The Payment Service implements /payments.
            It returns payment_intent_id and payment_status.
            Clients must send an idempotency_key with every request.
            Refunds are issued through /refunds and the settlement job runs nightly.
            Retries use exponential backoff with a maximum of five attempts.
            """;

    /** One misspelled word. Nothing else changes. */
    static final String PAYMENT_TYPO_FIX = PAYMENT_V1.replace("exponential", "exponetial");

    /** Formatting only: emphasis, extra blank lines, bullet markers. */
    static final String PAYMENT_COSMETIC = """
            # Payment Service Design

            The **Payment Service** implements `/payments`.

            It returns payment_intent_id and payment_status.   
            Clients must send an idempotency_key with every request.
            Refunds are issued through /refunds and the settlement job runs nightly.
            Retries use exponential backoff with a maximum of five attempts.
            """;

    /** The contract is rewritten: new endpoint, new fields, new auth. */
    static final String PAYMENT_REWRITE = """
            # Payment Service Design
            The Payment Service now exposes /v2/charges instead of the old endpoint.
            Responses carry charge_id and charge_state, and authorization_token replaces
            idempotency_key. Clients authenticate with signed requests and webhook callbacks
            report asynchronous capture results through /webhooks.
            """;

    static final String QA_PLAN = """
            QA validates Payment Service behavior.
            Tests cover /payments, payment_intent_id, payment_status, and idempotency_key.
            """;

    static final String UNRELATED_DOC = """
            The onboarding handbook describes laptop setup, badge access and the first
            week schedule for new engineers joining the platform organisation.
            """;

    /**
     * Synthetic corpus: docs 0 and 1 are a planted true link (shared
     * embedding direction, shared vocabulary, doc 1 mentions doc 0 by
     * title); the rest are independent noise.
     */
    static List<CorpusDoc> syntheticCorpus(int noiseDocs, long seed) {
        Random random = new Random(seed);
        String[] vocabulary = new String[300];
        for (int i = 0; i < vocabulary.length; i++) {
            vocabulary[i] = "term" + i;
        }

        List<CorpusDoc> docs = new ArrayList<>();

        float[] base = randomUnit(random, 32);
        String sharedWords = words(random, vocabulary, 25);

        docs.add(doc(
                "Alpha Design",
                "Alpha design covers " + sharedWords + " " + words(random, vocabulary, 25),
                perturb(random, base, 0.05f)
        ));
        docs.add(doc(
                "Beta Plan",
                "This plan relies on the alpha design and reuses " + sharedWords + " "
                        + words(random, vocabulary, 25),
                perturb(random, base, 0.05f)
        ));

        for (int i = 0; i < noiseDocs; i++) {
            docs.add(doc(
                    "Noise Doc " + i + " Schema",
                    words(random, vocabulary, 55),
                    randomUnit(random, 32)
            ));
        }
        return docs;
    }

    /**
     * Same corpus as syntheticCorpus, plus one extra document that is
     * otherwise random (random embedding, random vocabulary) but names
     * "Alpha Design" explicitly. Mimics a seeded link with no semantic
     * overlap, so only the explicit-mention signal can explain it.
     */
    static List<CorpusDoc> corpusWithMentionOnlyLink(int noiseDocs, long seed) {
        List<CorpusDoc> docs = new ArrayList<>(syntheticCorpus(noiseDocs, seed));
        Random random = new Random(seed + 1000);
        String[] vocabulary = new String[300];
        for (int i = 0; i < vocabulary.length; i++) {
            vocabulary[i] = "term" + i;
        }
        docs.add(doc(
                "Gamma Runbook",
                "Operators should consult the alpha design before changes. "
                        + words(random, vocabulary, 50),
                randomUnit(random, 32)
        ));
        return docs;
    }

    private static CorpusDoc doc(String name, String content, float[] embedding) {
        return new CorpusDoc(
                UUID.randomUUID(),
                name,
                content,
                List.of(new CorpusDoc.Chunk(0, content, embedding))
        );
    }

    private static String words(Random random, String[] vocabulary, int count) {
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < count; i++) {
            sb.append(vocabulary[random.nextInt(vocabulary.length)]).append(' ');
        }
        return sb.toString().trim();
    }

    private static float[] randomUnit(Random random, int dim) {
        float[] v = new float[dim];
        double norm = 0.0;
        for (int i = 0; i < dim; i++) {
            v[i] = (float) random.nextGaussian();
            norm += v[i] * v[i];
        }
        for (int i = 0; i < dim; i++) {
            v[i] /= (float) Math.sqrt(norm);
        }
        return v;
    }

    private static float[] perturb(Random random, float[] base, float noise) {
        float[] v = new float[base.length];
        for (int i = 0; i < base.length; i++) {
            v[i] = base[i] + noise * (float) random.nextGaussian();
        }
        return v;
    }
}
