package com.impactradar.scoring;

import java.util.List;
import java.util.UUID;

/** One tracked document: its current text and its embedded chunks. */
public record CorpusDoc(
        UUID fileId,
        String name,
        String content,
        List<Chunk> chunks
) {
    public record Chunk(int index, String text, float[] embedding) {
    }
}
