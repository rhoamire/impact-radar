package com.impactradar.service;

import com.impactradar.dto.CreateVersionResponse;
import com.impactradar.dto.ImpactPredictionResponse;
import com.impactradar.model.FileVersion;
import com.impactradar.repository.DocumentRepository;
import com.impactradar.scoring.ChangeSeverityScorer;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.List;
import java.util.UUID;

import static org.springframework.http.HttpStatus.NOT_FOUND;

@Service
public class VersionService {

    private final DocumentRepository documentRepository;
    private final TextDiffService textDiffService;
    private final ImpactRepository impactRepository;
    private final SeverityAwareImpactService severityAwareImpactService;
    private final ChangeSeverityScorer changeSeverityScorer;

    public VersionService(
            DocumentRepository documentRepository,
            TextDiffService textDiffService,
            ImpactRepository impactRepository,
            SeverityAwareImpactService severityAwareImpactService,
            ChangeSeverityScorer changeSeverityScorer
    ) {
        this.documentRepository = documentRepository;
        this.textDiffService = textDiffService;
        this.impactRepository = impactRepository;
        this.severityAwareImpactService = severityAwareImpactService;
        this.changeSeverityScorer = changeSeverityScorer;
    }

    @Transactional
    public CreateVersionResponse createVersion(
            UUID fileId,
            String newContent
    ) {
        FileVersion previousVersion = documentRepository
                .findCurrentVersion(fileId)
                .orElseThrow(() ->
                        new ResponseStatusException(
                                NOT_FOUND,
                                "No current version found for file: " + fileId
                        )
                );

        TextDiffService.DiffResult diff =
                textDiffService.diff(previousVersion.content(), newContent);

        if (diff.linesAdded() == 0 && diff.linesRemoved() == 0) {
            throw new IllegalArgumentException(
                    "New content is identical to the current version"
            );
        }

        int nextVersionNumber =
                previousVersion.versionNumber() + 1;

        String contentHash = sha256(newContent);

        documentRepository.markNotCurrent(previousVersion.id());

        FileVersion newVersion =
                documentRepository.insertVersion(
                        fileId,
                        nextVersionNumber,
                        newContent,
                        contentHash
                );

        boolean cosmetic =
                changeSeverityScorer.isCosmetic(
                        previousVersion.content(),
                        newContent
                );

        String summary =
                String.format(
                        "Version %d created from version %d: %d lines added, %d lines removed.%s",
                        nextVersionNumber,
                        previousVersion.versionNumber(),
                        diff.linesAdded(),
                        diff.linesRemoved(),
                        cosmetic
                                ? " Cosmetic change (whitespace/formatting only): no downstream impact."
                                : ""
                );

        UUID changeEventId =
                documentRepository.recordChangeEvent(
                        fileId,
                        previousVersion.id(),
                        newVersion.id(),
                        summary,
                        diff.text(),
                        diff.linesAdded(),
                        diff.linesRemoved()
                );

        /*
         * impact(B | change) = reach(A -> B) x severity(change, B)
         *
         * Reach is the existing recursive graph analysis. Severity depends
         * on what changed; a cosmetic edit yields no predictions at all.
         */
        List<ImpactPredictionResponse> reach =
                impactRepository.analyze(fileId);

        List<ImpactPredictionResponse> impact =
                severityAwareImpactService.adjust(
                        previousVersion.content(),
                        newContent,
                        reach
                );

        impactRepository.storePredictions(changeEventId, impact);

        return new CreateVersionResponse(
                newVersion.id(),
                newVersion.versionNumber(),
                changeEventId,
                diff.text(),
                diff.linesAdded(),
                diff.linesRemoved(),
                impact,
                cosmetic
        );
    }

    private String sha256(String content) {
        try {
            MessageDigest digest =
                    MessageDigest.getInstance("SHA-256");

            byte[] hash =
                    digest.digest(
                            content.getBytes(StandardCharsets.UTF_8)
                    );

            StringBuilder hex = new StringBuilder();

            for (byte b : hash) {
                hex.append(String.format("%02x", b));
            }

            return hex.toString();

        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException(
                    "SHA-256 algorithm is unavailable",
                    e
            );
        }
    }
}