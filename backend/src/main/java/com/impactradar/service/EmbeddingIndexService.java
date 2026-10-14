package com.impactradar.service;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;

import org.springframework.stereotype.Service;

import com.impactradar.model.FileVersion;
import com.impactradar.repository.DocumentRepository;
import com.impactradar.repository.EmbeddingRepository;

@Service
public class EmbeddingIndexService {

    private final EmbeddingService embeddingService;
    private final EmbeddingRepository embeddingRepository;
    private final DocumentRepository documentRepository;
    private final ChunkingService chunkingService;

    public EmbeddingIndexService(
            EmbeddingService embeddingService,
            EmbeddingRepository embeddingRepository,
            DocumentRepository documentRepository,
            ChunkingService chunkingService
    ) {
        this.embeddingService = embeddingService;
        this.embeddingRepository = embeddingRepository;
        this.documentRepository = documentRepository;
        this.chunkingService = chunkingService;
    }

    public void indexCurrentVersion(
            java.util.UUID fileId
    ) {
        FileVersion version = documentRepository
                .findCurrentVersion(fileId)
                .orElseThrow(() ->
                        new IllegalArgumentException(
                                "No current version found for file: " + fileId
                        )
                );

        java.util.List<String> chunks =
                chunkingService.chunk(version.content());

        if (chunks.isEmpty()) {
            throw new IllegalArgumentException(
                    "Document has no content to index: " + fileId
            );
        }

        for (int index = 0; index < chunks.size(); index++) {
            String chunk = chunks.get(index);

            var embedding = embeddingService.embed(chunk);

            if (embedding.size() != 384) {
                throw new IllegalStateException(
                        "Expected 384-dimensional embedding, got "
                                + embedding.size()
                );
            }

            embeddingRepository.saveEmbedding(
                    version.id(),
                    index,
                    chunk,
                    sha256(chunk),
                    embedding
            );
        }

        // Re-indexing a version that previously had more chunks.
        embeddingRepository.deleteChunksFrom(version.id(), chunks.size());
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