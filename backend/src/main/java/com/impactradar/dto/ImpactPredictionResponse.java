package com.impactradar.dto;

import java.math.BigDecimal;
import java.util.UUID;

/**
 * One affected document.
 *
 * For a recorded change, impactScore = reachScore x severity. For the
 * what-if view (no concrete change) only reachScore applies and severity
 * fields are null.
 */
public record ImpactPredictionResponse(
        UUID affectedFileId,
        String affectedFileName,
        int impactDepth,
        int pathCount,
        BigDecimal minConfidence,
        BigDecimal impactScore,
        String impactLevel,
        String path,
        String relationshipPath,
        String provenancePath,
        /** Graph reach: confidence x weight x hop decay along the best path. */
        BigDecimal reachScore,
        /** Diff-aware severity of this change for this dependent, in [0,1]. */
        BigDecimal severity,
        String severityRationale
) {

    /** Reach-only prediction (no concrete change). */
    public ImpactPredictionResponse(
            UUID affectedFileId,
            String affectedFileName,
            int impactDepth,
            int pathCount,
            BigDecimal minConfidence,
            BigDecimal impactScore,
            String impactLevel,
            String path,
            String relationshipPath,
            String provenancePath
    ) {
        this(
                affectedFileId, affectedFileName, impactDepth, pathCount,
                minConfidence, impactScore, impactLevel, path,
                relationshipPath, provenancePath,
                impactScore, null, null
        );
    }
}
