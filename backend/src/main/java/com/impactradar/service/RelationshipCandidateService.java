package com.impactradar.service;

import java.math.BigDecimal;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.UUID;

import org.springframework.stereotype.Service;

import com.impactradar.dto.CorpusScoreReport;
import com.impactradar.dto.RelationshipCandidateResult;
import com.impactradar.dto.RelationshipEvidence;
import com.impactradar.dto.SemanticSearchResult;
import com.impactradar.model.FileVersion;
import com.impactradar.repository.DocumentRepository;
import com.impactradar.repository.SemanticSearchRepository;
import com.impactradar.scoring.ConfidenceBreakdown;
import com.impactradar.scoring.ConfidenceBreakdown.Band;
import com.impactradar.scoring.CorpusProfile;

@Service
public class RelationshipCandidateService {

    private static final int DEFAULT_LIMIT = 5;
    /** Neighbours examined per file before the corpus-relative band filters them. */
    private static final int NEIGHBOUR_POOL = 10;
    private static final String EMBEDDING_MODEL = "all-minilm";
    /** Fixed so the null sample, and therefore every score, is reproducible. */
    private static final long NULL_SAMPLE_SEED = 42L;

    private final SemanticSearchRepository semanticSearchRepository;
    private final DocumentRepository documentRepository;
    private final RelationshipEvidenceService evidenceService;
    private final CorpusProfileProvider profileProvider;

    public RelationshipCandidateService(
            SemanticSearchRepository semanticSearchRepository,
            DocumentRepository documentRepository,
            RelationshipEvidenceService evidenceService,
            CorpusProfileProvider profileProvider
    ) {
        this.semanticSearchRepository = semanticSearchRepository;
        this.documentRepository = documentRepository;
        this.evidenceService = evidenceService;
        this.profileProvider = profileProvider;
    }

    public List<RelationshipCandidateResult> discoverCandidates(
            UUID fileId
    ) {
        FileVersion sourceVersion =
                documentRepository.findCurrentVersion(fileId)
                        .orElseThrow(() ->
                                new IllegalArgumentException(
                                        "No current version found for file: " + fileId
                                )
                        );

        String sourceFileName =
                documentRepository.findFileName(fileId);

        /*
         * Confidence is unsupervised and corpus-relative: every signal is
         * normalised against random cross-document pairs from THIS corpus.
         * No labels, no training, and the graph is not an input.
         */
        CorpusProfile profile = profileProvider.current(NULL_SAMPLE_SEED);

        int sourceIndex = profile.indexOf(fileId);

        if (sourceIndex < 0) {
            throw new IllegalStateException(
                    "File has no embedded chunks yet. Index it first: "
                            + "POST /api/embeddings/" + fileId
            );
        }

        Set<UUID> excluded =
                semanticSearchRepository.findLinkedOrVetoedFileIds(fileId);

        record Scored(SemanticSearchResult hit, ConfidenceBreakdown breakdown) {
        }

        List<Scored> scored = new ArrayList<>();

        for (int neighbour : profile.rankedNeighbours(sourceIndex, NEIGHBOUR_POOL + excluded.size())) {
            var doc = profile.doc(neighbour);

            if (excluded.contains(doc.fileId())) {
                continue;
            }

            ConfidenceBreakdown breakdown = profile.score(sourceIndex, neighbour);

            if (breakdown.band() == Band.BELOW_FLOOR) {
                continue; // indistinguishable from chance for this corpus
            }

            scored.add(new Scored(
                    new SemanticSearchResult(
                            doc.fileId(),
                            doc.name(),
                            BigDecimal.valueOf(
                                    Math.max(0.0, Math.min(1.0, breakdown.docSimilarity()))
                            )
                    ),
                    breakdown
            ));
        }

        scored.sort(Comparator.comparingDouble(
                (Scored x) -> x.breakdown().confidence()
        ).reversed());

        List<Scored> top = scored.subList(0, Math.min(DEFAULT_LIMIT, scored.size()));

        List<SemanticSearchResult> semanticCandidates =
                top.stream().map(Scored::hit).toList();

        List<RelationshipCandidateResult> results =
                new ArrayList<>();

        for (int rank = 0; rank < semanticCandidates.size(); rank++) {

            SemanticSearchResult candidate = semanticCandidates.get(rank);
            ConfidenceBreakdown breakdown = top.get(rank).breakdown();

            FileVersion candidateVersion =
                    documentRepository.findCurrentVersion(
                            candidate.fileId()
                    )
                    .orElseThrow(() ->
                            new IllegalArgumentException(
                                    "No current version found for file: "
                                            + candidate.fileId()
                            )
                    );

            RelationshipEvidence evidence =
                    evidenceService.analyze(
                            sourceFileName,
                            sourceVersion.content(),
                            candidate.fileName(),
                            candidateVersion.content()
                    );

            /*
             * Semantic search direction:
             *
             *     searched file -> candidate
             *
             * does NOT necessarily equal relationship direction.
             *
             * Example:
             *
             *     Search from QA
             *          finds
             *     API
             *
             * Evidence can say:
             *
             *     QA -> depends_on -> API
             */
            UUID relationshipSourceId;
            UUID relationshipTargetId;
            UUID relationshipSourceVersionId;
            UUID relationshipTargetVersionId;

            switch (evidence.directionalSignal()) {

                case "SOURCE_DEPENDS_ON_TARGET" -> {
                    relationshipSourceId = fileId;
                    relationshipTargetId = candidate.fileId();

                    relationshipSourceVersionId = sourceVersion.id();
                    relationshipTargetVersionId = candidateVersion.id();
                }

                case "TARGET_DEPENDS_ON_SOURCE" -> {
                    relationshipSourceId = candidate.fileId();
                    relationshipTargetId = fileId;

                    relationshipSourceVersionId = candidateVersion.id();
                    relationshipTargetVersionId = sourceVersion.id();
                }

                case "SOURCE_REFERENCES_TARGET" -> {
                    relationshipSourceId = fileId;
                    relationshipTargetId = candidate.fileId();

                    relationshipSourceVersionId = sourceVersion.id();
                    relationshipTargetVersionId = candidateVersion.id();
                }

                case "TARGET_REFERENCES_SOURCE" -> {
                    relationshipSourceId = candidate.fileId();
                    relationshipTargetId = fileId;

                    relationshipSourceVersionId = candidateVersion.id();
                    relationshipTargetVersionId = sourceVersion.id();
                }

                default -> {
                    /*
                     * We don't actually know the relationship direction.
                     *
                     * In this case, do not invent one.
                     *
                     * The candidate is still returned, but we don't
                     * persist it because there is no trustworthy direction.
                     */
                    results.add(
                            new RelationshipCandidateResult(
                                    fileId,
                                    candidate.fileId(),
                                    candidate.fileName(),
                                    candidate.similarity(),
                                    null,
                                    breakdown.confidence(),
                                    evidence.directionalSignal(),
                                    evidence.sharedIdentifiers(),
                                    withSignals(evidence.explanation(), breakdown),
                                    breakdown.signals(),
                                    breakdown.band().name()
                            )
                    );

                    continue;
                }
            }

            boolean candidateIsSource =
                    relationshipSourceId.equals(candidate.fileId());

            // Chunk pairs were computed as (searched file, candidate); flip
            // them when the stored relationship runs the other way.
            List<ConfidenceBreakdown.ChunkPair> supporting =
                    candidateIsSource
                            ? breakdown.supportingPairs().stream()
                                    .map(p -> new ConfidenceBreakdown.ChunkPair(
                                            p.targetChunk(),
                                            p.sourceChunk(),
                                            p.similarity()))
                                    .toList()
                            : breakdown.supportingPairs();

            String explanation =
                    withSignals(evidence.explanation(), breakdown);

            semanticSearchRepository.saveCandidate(
                    relationshipSourceId,
                    relationshipTargetId,
                    relationshipSourceVersionId,
                    relationshipTargetVersionId,
                    candidate.similarity().doubleValue(),
                    evidence.suggestedRelationshipType(),
                    breakdown.confidence(),
                    explanation,
                    EMBEDDING_MODEL,
                    SignalJson.signals(breakdown.signals()),
                    SignalJson.chunkPairs(supporting),
                    breakdown.band().name(),
                    breakdown.nullSampleSize()
            );

            results.add(
                    new RelationshipCandidateResult(
                            relationshipSourceId,
                            relationshipTargetId,
                            candidate.fileName(),
                            candidate.similarity(),
                            evidence.suggestedRelationshipType(),
                            breakdown.confidence(),
                            evidence.directionalSignal(),
                            evidence.sharedIdentifiers(),
                            explanation,
                            breakdown.signals(),
                            breakdown.band().name()
                    )
            );
        }

        return results;
    }

    /**
     * Scores one file against every other document without persisting
     * anything. Shows why discovery returned what it did, including pairs
     * that fell below the corpus-derived review floor.
     */
    public CorpusScoreReport scoreAgainstCorpus(UUID fileId) {
        CorpusProfile profile = profileProvider.current(NULL_SAMPLE_SEED);

        int sourceIndex = profile.indexOf(fileId);

        if (sourceIndex < 0) {
            throw new IllegalStateException(
                    "File has no embedded chunks yet. Index it first: "
                            + "POST /api/embeddings/" + fileId
            );
        }

        Set<UUID> excluded =
                semanticSearchRepository.findLinkedOrVetoedFileIds(fileId);

        List<CorpusScoreReport.Entry> entries = new ArrayList<>();

        for (int neighbour : profile.rankedNeighbours(sourceIndex, profile.size())) {
            var doc = profile.doc(neighbour);
            ConfidenceBreakdown breakdown = profile.score(sourceIndex, neighbour);

            entries.add(new CorpusScoreReport.Entry(
                    doc.fileId(),
                    doc.name(),
                    excluded.contains(doc.fileId()),
                    breakdown.confidence(),
                    breakdown.evidenceScore(),
                    breakdown.band().name(),
                    breakdown.signals(),
                    breakdown.rawValues()
            ));
        }

        return new CorpusScoreReport(
                profile.doc(sourceIndex).name(),
                profile.size(),
                profile.nullSampleSize(),
                profile.bandFloor(),
                profile.bandHigh(),
                entries
        );
    }

    /** Appends the per-signal breakdown so the UI shows why a score is what it is. */
    private String withSignals(
            String explanation,
            ConfidenceBreakdown breakdown
    ) {
        StringBuilder sb = new StringBuilder(explanation);
        sb.append(String.format(
                Locale.ROOT,
                " Corpus-relative evidence %.2f (%s; review floor %.2f, high %.2f, null sample %d pairs). Signals:",
                breakdown.confidence(),
                breakdown.band().name().toLowerCase(Locale.ROOT).replace('_', ' '),
                breakdown.bandFloor(),
                breakdown.bandHigh(),
                breakdown.nullSampleSize()
        ));
        breakdown.signals().forEach((name, value) ->
                sb.append(String.format(Locale.ROOT, " %s=%.2f", name, value))
        );
        sb.append('.');
        return sb.toString();
    }
}
