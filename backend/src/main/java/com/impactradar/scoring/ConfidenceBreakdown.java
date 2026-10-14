package com.impactradar.scoring;

import java.util.List;
import java.util.Map;

/**
 * Corpus-relative evidence score for one document pair, with every
 * signal's contribution kept so it can be shown and explained.
 *
 * confidence is RELATIVE EVIDENCE STRENGTH, not a calibrated probability.
 */
public record ConfidenceBreakdown(
        /** Display value, capped at 0.95 so heuristic evidence never claims certainty. */
        double confidence,
        /** Uncapped noisy-OR evidence; the review band is defined on this. */
        double evidenceScore,
        Band band,
        Map<String, Double> signals,
        Map<String, Double> rawValues,
        double docSimilarity,
        List<ChunkPair> supportingPairs,
        int nullSampleSize,
        double bandFloor,
        double bandHigh
) {
    public enum Band {
        /** Not distinguishable from chance for this corpus; dropped. */
        BELOW_FLOOR,
        /** Unusual, but not conclusive; goes to human review. */
        REVIEW,
        /** Strong corpus-relative evidence; still human-confirmable. */
        HIGH_EVIDENCE
    }

    public record ChunkPair(int sourceChunk, int targetChunk, double similarity) {
    }
}
