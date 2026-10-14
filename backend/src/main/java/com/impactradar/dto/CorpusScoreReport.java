package com.impactradar.dto;

import java.util.List;
import java.util.Map;
import java.util.UUID;

/**
 * Read-only view of how one file scores against every other document,
 * including pairs below the review floor that discovery would drop.
 * Nothing here is persisted.
 */
public record CorpusScoreReport(
        String sourceFile,
        int corpusSize,
        /** Random cross-document pairs behind this corpus's null distributions. */
        int nullSampleSize,
        /** Candidates whose evidenceScore is below this are indistinguishable from chance. Defined on the uncapped evidenceScore. */
        double reviewFloor,
        double highEvidenceCutoff,
        List<Entry> neighbours
) {
    public record Entry(
            UUID fileId,
            String fileName,
            boolean alreadyLinkedOrVetoed,
            double confidence,
            /** Uncapped evidence; the band is defined on this. */
            double evidenceScore,
            String band,
            Map<String, Double> signals,
            Map<String, Double> rawValues
    ) {
    }
}
