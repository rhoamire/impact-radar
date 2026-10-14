package com.impactradar.scoring;

import java.util.Locale;

/**
 * Detects whether one document's text explicitly refers to another
 * document by title.
 *
 * Shared by RelationshipEvidenceService (direction/type evidence) and the
 * corpus profile (mention signal) so both always agree on what counts as
 * an explicit mention.
 */
public final class DocumentMentions {

    private DocumentMentions() {
    }

    /** A document title prepared once so pair loops do not re-normalise it. */
    public record PreparedTitle(String full, String base) {
    }

    public static PreparedTitle prepare(String fileName) {
        String full = normalizePhrase(fileName);
        return new PreparedTitle(full, removeDocumentTypeSuffix(full));
    }

    /** Normalised form of a document's text, for use with {@link #mentions(String, PreparedTitle)}. */
    public static String normalizeContent(String text) {
        return normalizePhrase(text);
    }

    /**
     * @param contentLower document text (any case)
     *
     * Matching is on whole words, not substrings. Both the full title and
     * the shortened "base name" (title without a trailing document type such
     * as "Design" or "Specification") only count when they have at least two
     * words. A single common word is not a reference: "API Specification"
     * would otherwise shrink to "api", and a one-word title such as
     * "Decorators" would match every document that uses the word.
     */
    public static boolean mentions(String contentLower, String otherFileName) {
        return mentions(normalizeContent(contentLower), prepare(otherFileName));
    }

    public static boolean mentions(String normalizedContent, PreparedTitle title) {
        return (wordCount(title.full()) >= MIN_TITLE_WORDS
                && containsPhrase(normalizedContent, title.full()))
                || (wordCount(title.base()) >= MIN_TITLE_WORDS
                && containsPhrase(normalizedContent, title.base()));
    }

    static final int MIN_TITLE_WORDS = 2;

    private static boolean containsPhrase(String normalizedContent, String phrase) {
        if (phrase.isBlank()) {
            return false;
        }
        return (" " + normalizedContent + " ").contains(" " + phrase + " ");
    }

    private static int wordCount(String phrase) {
        return phrase.isBlank() ? 0 : phrase.trim().split("\\s+").length;
    }

    public static boolean mentions(String content, String otherFileName, boolean lowerCase) {
        return mentions(
                lowerCase ? content.toLowerCase(Locale.ROOT) : content,
                otherFileName
        );
    }

    static String normalizePhrase(String text) {
        return text
                .toLowerCase(Locale.ROOT)
                .replaceAll("[^a-z0-9]+", " ")
                .replaceAll("\\s+", " ")
                .trim();
    }

    static String removeDocumentTypeSuffix(String fileName) {
        String result = fileName;
        result = result.replaceFirst("\\s+test\\s+plan$", "");
        result = result.replaceFirst("\\s+(design|specification|schema|runbook)$", "");
        return result.trim();
    }
}
