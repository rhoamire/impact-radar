package com.impactradar.controller;

import java.util.List;
import java.util.UUID;

import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

import com.impactradar.dto.CorpusScoreReport;
import com.impactradar.dto.RelationshipCandidateResult;
import com.impactradar.service.RelationshipCandidateService;

/**
 * Runs corpus-relative candidate discovery for one file.
 *
 * The service existed but had no HTTP route, so the README's
 * POST /api/semantic-candidates/{fileId} returned 405 (only the
 * PATCH /{candidateId} review route was mapped on this path).
 */
@RestController
@RequestMapping("/api/semantic-candidates")
public class RelationshipCandidateDiscoveryController {

    private final RelationshipCandidateService candidateService;

    public RelationshipCandidateDiscoveryController(
            RelationshipCandidateService candidateService
    ) {
        this.candidateService = candidateService;
    }

    @PostMapping("/{fileId}")
    public List<RelationshipCandidateResult> discover(
            @PathVariable UUID fileId
    ) {
        try {
            return candidateService.discoverCandidates(fileId);
        } catch (IllegalArgumentException ex) {
            throw new ResponseStatusException(
                    HttpStatus.NOT_FOUND, ex.getMessage(), ex
            );
        } catch (IllegalStateException ex) {
            throw new ResponseStatusException(
                    HttpStatus.CONFLICT, ex.getMessage(), ex
            );
        }
    }

    /** Read-only: how this file scores against every other document. */
    @GetMapping("/{fileId}/scores")
    public CorpusScoreReport scores(@PathVariable UUID fileId) {
        try {
            return candidateService.scoreAgainstCorpus(fileId);
        } catch (IllegalStateException ex) {
            throw new ResponseStatusException(
                    HttpStatus.CONFLICT, ex.getMessage(), ex
            );
        }
    }
}
