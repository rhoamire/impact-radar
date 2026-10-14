package com.impactradar.dto;

import java.math.BigDecimal;
import java.util.List;
import java.util.Map;
import java.util.UUID;

public record RelationshipCandidateResult(
        UUID sourceFileId,
        UUID targetFileId,
        String searchedTargetFileName,
        BigDecimal similarity,
        String suggestedRelationshipType,
        /** Corpus-relative evidence strength, not a calibrated probability. */
        double confidence,
        String directionalSignal,
        List<String> sharedIdentifiers,
        String evidence,
        /** Per-signal evidence in [0,1]: semantic, lexical, mention, reciprocal. */
        Map<String, Double> signals,
        /** REVIEW or HIGH_EVIDENCE, derived from this corpus's own null distribution. */
        String reviewBand
) {
}
