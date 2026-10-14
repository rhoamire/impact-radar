package com.impactradar.service;

import java.util.ArrayList;
import java.util.List;

import org.springframework.stereotype.Service;

/**
 * Splits a document into paragraph-sized chunks for embedding.
 *
 * Headings and blank lines start new paragraphs; small neighbouring
 * paragraphs are merged up to MAX_CHARS, and oversized paragraphs are
 * split at sentence boundaries. Short documents stay a single chunk, so
 * behaviour for small documents is unchanged.
 */
@Service
public class ChunkingService {

    static final int MAX_CHARS = 700;

    public List<String> chunk(String text) {
        List<String> chunks = new ArrayList<>();
        if (text == null || text.isBlank()) {
            return chunks;
        }

        StringBuilder current = new StringBuilder();

        for (String paragraph : splitParagraphs(text)) {
            for (String piece : splitOversized(paragraph)) {
                if (current.length() > 0
                        && current.length() + piece.length() + 2 > MAX_CHARS) {
                    chunks.add(current.toString().trim());
                    current.setLength(0);
                }
                if (current.length() > 0) {
                    current.append("\n\n");
                }
                current.append(piece);
            }
        }

        if (current.length() > 0) {
            chunks.add(current.toString().trim());
        }
        return chunks;
    }

    private List<String> splitParagraphs(String text) {
        List<String> paragraphs = new ArrayList<>();
        StringBuilder paragraph = new StringBuilder();

        for (String line : text.split("\\R", -1)) {
            boolean heading = line.stripLeading().startsWith("#");
            if (line.isBlank() || heading) {
                flush(paragraphs, paragraph);
            }
            if (!line.isBlank()) {
                if (paragraph.length() > 0) {
                    paragraph.append('\n');
                }
                paragraph.append(line.strip());
            }
        }
        flush(paragraphs, paragraph);
        return paragraphs;
    }

    private void flush(List<String> out, StringBuilder paragraph) {
        if (paragraph.length() > 0) {
            out.add(paragraph.toString());
            paragraph.setLength(0);
        }
    }

    private List<String> splitOversized(String paragraph) {
        if (paragraph.length() <= MAX_CHARS) {
            return List.of(paragraph);
        }
        List<String> pieces = new ArrayList<>();
        StringBuilder piece = new StringBuilder();
        for (String sentence : paragraph.split("(?<=[.!?])\\s+")) {
            if (piece.length() > 0 && piece.length() + sentence.length() + 1 > MAX_CHARS) {
                pieces.add(piece.toString());
                piece.setLength(0);
            }
            if (sentence.length() > MAX_CHARS) {
                for (int i = 0; i < sentence.length(); i += MAX_CHARS) {
                    pieces.add(sentence.substring(i, Math.min(sentence.length(), i + MAX_CHARS)));
                }
                continue;
            }
            if (piece.length() > 0) {
                piece.append(' ');
            }
            piece.append(sentence);
        }
        if (piece.length() > 0) {
            pieces.add(piece.toString());
        }
        return pieces;
    }
}
