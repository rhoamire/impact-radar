package com.impactradar.service;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.Comparator;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import org.springframework.stereotype.Service;

import com.impactradar.dto.ImpactPredictionResponse;
import com.impactradar.model.FileVersion;
import com.impactradar.repository.DocumentRepository;
import com.impactradar.scoring.ChangeSeverity;
import com.impactradar.scoring.ChangeSeverityScorer;
import com.impactradar.scoring.ChangeSeverityScorer.ChangeProfile;

/**
 * impact(B | change to A) = reach(A -> B) x severity(change, B)
 *
 * Reach comes from the recursive graph analysis (unchanged). Severity
 * comes from what actually changed. Both factors are stored separately so
 * the result stays explainable.
 *
 * For a dependent reached through several hops, overlap is measured
 * against the FIRST hop on its best path (the document that directly
 * consumes the changed one); deeper decay is already in reach.
 */
@Service
public class SeverityAwareImpactService {

    /** Same cut-offs as the SQL analysis, applied to the adjusted score. */
    static final BigDecimal HIGH = new BigDecimal("0.75");
    static final BigDecimal MEDIUM = new BigDecimal("0.45");

    private final ChangeSeverityScorer severityScorer;
    private final DocumentRepository documentRepository;

    public SeverityAwareImpactService(
            ChangeSeverityScorer severityScorer,
            DocumentRepository documentRepository
    ) {
        this.severityScorer = severityScorer;
        this.documentRepository = documentRepository;
    }

    /**
     * @return predictions with severity applied; empty for cosmetic edits
     */
    public List<ImpactPredictionResponse> adjust(
            String oldText,
            String newText,
            List<ImpactPredictionResponse> reachPredictions
    ) {
        return adjust(oldText, newText, reachPredictions, this::currentContent);
    }

    /** Content lookup is injectable so the logic is testable without a database. */
    List<ImpactPredictionResponse> adjust(
            String oldText,
            String newText,
            List<ImpactPredictionResponse> reachPredictions,
            java.util.function.Function<UUID, String> contentLookup
    ) {
        ChangeProfile profile = severityScorer.profile(oldText, newText);

        if (profile.cosmetic()) {
            return List.of();
        }

        Map<String, UUID> directDependents = new HashMap<>();
        for (ImpactPredictionResponse p : reachPredictions) {
            if (p.impactDepth() == 1) {
                directDependents.put(p.affectedFileName(), p.affectedFileId());
            }
        }

        Map<UUID, String> contentCache = new HashMap<>();

        return reachPredictions.stream()
                .map(p -> {
                    UUID firstHop = firstHopId(p, directDependents);
                    String dependentText = firstHop == null
                            ? null
                            : contentCache.computeIfAbsent(
                                    firstHop, contentLookup
                            );

                    ChangeSeverity severity =
                            severityScorer.assess(profile, dependentText);

                    return apply(p, severity);
                })
                .sorted(Comparator
                        .comparing(ImpactPredictionResponse::impactScore).reversed()
                        .thenComparingInt(ImpactPredictionResponse::impactDepth))
                .toList();
    }

    static ImpactPredictionResponse apply(
            ImpactPredictionResponse reach,
            ChangeSeverity severity
    ) {
        BigDecimal reachScore = reach.reachScore() != null
                ? reach.reachScore()
                : reach.impactScore();

        BigDecimal sev = BigDecimal.valueOf(severity.severity())
                .setScale(4, RoundingMode.HALF_UP);

        BigDecimal impact = reachScore.multiply(sev)
                .setScale(6, RoundingMode.HALF_UP);

        return new ImpactPredictionResponse(
                reach.affectedFileId(),
                reach.affectedFileName(),
                reach.impactDepth(),
                reach.pathCount(),
                reach.minConfidence(),
                impact,
                levelFor(impact),
                reach.path(),
                reach.relationshipPath(),
                reach.provenancePath(),
                reachScore,
                sev,
                severity.rationale()
        );
    }

    static String levelFor(BigDecimal score) {
        if (score.compareTo(HIGH) >= 0) {
            return "HIGH";
        }
        if (score.compareTo(MEDIUM) >= 0) {
            return "MEDIUM";
        }
        return "LOW";
    }

    private UUID firstHopId(
            ImpactPredictionResponse p,
            Map<String, UUID> directDependents
    ) {
        if (p.impactDepth() <= 1) {
            return p.affectedFileId();
        }
        if (p.path() == null) {
            return null;
        }
        String[] hops = p.path().split(" -> ");
        return hops.length > 1 ? directDependents.get(hops[1]) : null;
    }

    private String currentContent(UUID fileId) {
        return documentRepository.findCurrentVersion(fileId)
                .map(FileVersion::content)
                .orElse(null);
    }
}
