package com.impactradar.service;

import static org.assertj.core.api.Assertions.assertThat;

import java.util.List;

import org.junit.jupiter.api.Test;

class ChunkingServiceTest {

    private final ChunkingService service = new ChunkingService();

    @Test
    void shortDocumentStaysOneChunk() {
        List<String> chunks = service.chunk("# Title\nA short document about /payments.");

        assertThat(chunks).hasSize(1);
    }

    @Test
    void longDocumentIsSplitAndNoChunkExceedsTheLimit() {
        StringBuilder text = new StringBuilder();
        for (int i = 0; i < 40; i++) {
            text.append("Sentence number ").append(i)
                    .append(" describes behaviour of the settlement job in detail. ");
        }

        List<String> chunks = service.chunk(text.toString());

        assertThat(chunks.size()).isGreaterThan(1);
        assertThat(chunks).allSatisfy(c -> assertThat(c.length()).isLessThanOrEqualTo(700));
    }

    @Test
    void blankInputYieldsNoChunks() {
        assertThat(service.chunk("  \n ")).isEmpty();
        assertThat(service.chunk(null)).isEmpty();
    }

    @Test
    void noContentIsLostWhenSplitting() {
        String text = "# One\nalpha beta gamma.\n\n# Two\ndelta epsilon zeta.";

        String joined = String.join(" ", service.chunk(text));

        assertThat(joined).contains("alpha beta gamma").contains("delta epsilon zeta");
    }
}
