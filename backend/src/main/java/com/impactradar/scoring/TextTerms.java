package com.impactradar.scoring;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Tokenisation helpers shared by the lexical signal and the severity scorer. */
public final class TextTerms {

    private static final Pattern WORD = Pattern.compile("[a-z0-9_]+");

    /** Same identifier grammar as RelationshipEvidenceService. */
    private static final Pattern TECHNICAL_IDENTIFIER = Pattern.compile(
            "(?<![A-Za-z0-9_])"
                    + "(/[A-Za-z0-9_./-]+|[A-Za-z][A-Za-z0-9]*_[A-Za-z0-9_]+)"
                    + "(?![A-Za-z0-9_])"
    );

    private static final Set<String> STOPWORDS = Set.of(
            "the", "and", "for", "that", "with", "this", "from", "are", "was",
            "will", "has", "have", "not", "but", "all", "any", "can", "its",
            "into", "when", "which", "their", "they", "each", "must", "should",
            "shall", "also", "than", "then", "use", "used", "uses", "using",
            "may", "per", "via", "such", "these", "those", "other", "about"
    );

    private TextTerms() {
    }

    public static List<String> words(String text) {
        List<String> out = new ArrayList<>();
        if (text == null) {
            return out;
        }
        Matcher m = WORD.matcher(text.toLowerCase(Locale.ROOT));
        while (m.find()) {
            out.add(m.group());
        }
        return out;
    }

    /** Content-bearing words: not a stopword and at least 3 characters. */
    public static List<String> contentWords(String text) {
        List<String> out = new ArrayList<>();
        for (String w : words(text)) {
            if (w.length() >= 3 && !STOPWORDS.contains(w)) {
                out.add(w);
            }
        }
        return out;
    }

    public static Map<String, Integer> counts(List<String> terms) {
        Map<String, Integer> counts = new HashMap<>();
        for (String t : terms) {
            counts.merge(t, 1, Integer::sum);
        }
        return counts;
    }

    public static Set<String> technicalIdentifiers(String text) {
        Set<String> out = new LinkedHashSet<>();
        if (text == null) {
            return out;
        }
        Matcher m = TECHNICAL_IDENTIFIER.matcher(text);
        while (m.find()) {
            out.add(m.group(1).toLowerCase(Locale.ROOT));
        }
        return out;
    }
}
