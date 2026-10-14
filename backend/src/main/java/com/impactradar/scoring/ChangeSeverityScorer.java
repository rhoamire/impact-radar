package com.impactradar.scoring;

import java.util.HashMap;
import java.util.HashSet;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

import org.springframework.stereotype.Service;

/**
 * Diff-aware severity. Combines with reach as:
 *
 *     impact(B | change to A) = reach(A -> B) * severity(change, B)
 *
 * Severity depends on:
 *   - change magnitude: share of content words that changed, plus a bonus
 *     for added/removed technical identifiers (contract-bearing tokens);
 *   - evidence overlap: how much of what links A to B was touched by the
 *     change (shared identifiers first, then shared content terms);
 *   - a cosmetic filter: whitespace/markdown-only edits score 0.
 *
 *     severity = clamp( sqrt(magnitude) * (0.5 + 0.5 * overlap), MIN, 1 )
 *
 * The sqrt keeps genuinely small-but-real edits from vanishing; the overlap
 * term halves severity when the change is unrelated to the link. These are
 * heuristics, not ground truth, and the weights are not tuned on labels.
 */
@Service
public class ChangeSeverityScorer {

    static final double MIN_SUBSTANTIVE_SEVERITY = 0.05;
    static final double IDENTIFIER_BONUS = 0.5;
    /** Used when the dependent document's text is unavailable. */
    static final double UNKNOWN_OVERLAP = 0.5;

    /** Document-level facts reused across every dependent of the same change. */
    public record ChangeProfile(
            boolean cosmetic,
            double magnitude,
            Set<String> changedIdentifiers,
            Set<String> changedTerms,
            Set<String> oldIdentifiers,
            Set<String> oldTerms,
            double tokenChange,
            double identifierChange
    ) {
    }

    public ChangeProfile profile(String oldText, String newText) {
        if (isCosmetic(oldText, newText)) {
            return new ChangeProfile(
                    true, 0.0, Set.of(), Set.of(), Set.of(), Set.of(), 0.0, 0.0
            );
        }

        Map<String, Integer> oldCounts =
                TextTerms.counts(TextTerms.contentWords(oldText));
        Map<String, Integer> newCounts =
                TextTerms.counts(TextTerms.contentWords(newText));

        int oldTotal = sum(oldCounts);
        int newTotal = sum(newCounts);
        int common = 0;
        Set<String> changedTerms = new HashSet<>();

        Set<String> allTerms = new HashSet<>(oldCounts.keySet());
        allTerms.addAll(newCounts.keySet());
        for (String term : allTerms) {
            int o = oldCounts.getOrDefault(term, 0);
            int n = newCounts.getOrDefault(term, 0);
            common += Math.min(o, n);
            if (o != n) {
                changedTerms.add(term);
            }
        }

        int denominator = Math.max(1, Math.max(oldTotal, newTotal));
        double tokenChange = 1.0 - (double) common / denominator;

        Set<String> oldIds = TextTerms.technicalIdentifiers(oldText);
        Set<String> newIds = TextTerms.technicalIdentifiers(newText);
        Set<String> changedIds = new HashSet<>(oldIds);
        changedIds.addAll(newIds);
        Set<String> unionIds = new HashSet<>(changedIds);
        changedIds.removeAll(intersection(oldIds, newIds));

        double identifierChange = unionIds.isEmpty()
                ? 0.0
                : (double) changedIds.size() / unionIds.size();

        double magnitude = Math.min(
                1.0, tokenChange + IDENTIFIER_BONUS * identifierChange
        );

        // Identifiers also count as changed terms (they are word-like tokens).
        changedTerms.addAll(changedIds);

        return new ChangeProfile(
                false, magnitude, changedIds, changedTerms,
                oldIds, new HashSet<>(oldCounts.keySet()),
                tokenChange, identifierChange
        );
    }

    /**
     * @param dependentText current text of the document being scored, or
     *                      null when unavailable (overlap becomes neutral)
     */
    public ChangeSeverity assess(ChangeProfile profile, String dependentText) {
        if (profile.cosmetic()) {
            return ChangeSeverity.cosmeticChange();
        }

        double overlap;
        boolean known = dependentText != null;
        String overlapNote;

        if (!known) {
            overlap = UNKNOWN_OVERLAP;
            overlapNote = "link evidence unavailable, overlap treated as neutral";
        } else {
            Set<String> depIds = TextTerms.technicalIdentifiers(dependentText);
            Set<String> sharedIds = intersection(profile.oldIdentifiers(), depIds);
            Set<String> depTerms = new HashSet<>(
                    TextTerms.counts(TextTerms.contentWords(dependentText)).keySet()
            );
            Set<String> sharedTerms = intersection(profile.oldTerms(), depTerms);

            double idOverlap = 0.0;
            if (!sharedIds.isEmpty()) {
                idOverlap = (double) intersection(profile.changedIdentifiers(), sharedIds).size()
                        / sharedIds.size();
            }

            double termOverlap = 0.0;
            if (!profile.changedTerms().isEmpty()) {
                termOverlap = (double) intersection(profile.changedTerms(), sharedTerms).size()
                        / profile.changedTerms().size();
            }

            overlap = Math.max(idOverlap, termOverlap);
            overlapNote = String.format(
                    Locale.ROOT,
                    "%.0f%% of shared identifiers touched, %.0f%% of changed terms appear in the dependent",
                    idOverlap * 100, termOverlap * 100
            );
        }

        double raw = Math.sqrt(profile.magnitude()) * (0.5 + 0.5 * overlap);
        double severity = Math.max(MIN_SUBSTANTIVE_SEVERITY, Math.min(1.0, raw));

        String rationale = String.format(
                Locale.ROOT,
                "Severity %.2f = sqrt(magnitude %.2f) x (0.5 + 0.5 x overlap %.2f). "
                        + "Magnitude: %.0f%% of content words changed, %d technical identifier(s) added/removed. "
                        + "Overlap: %s.",
                severity, profile.magnitude(), overlap,
                profile.tokenChange() * 100,
                profile.changedIdentifiers().size(),
                overlapNote
        );

        return new ChangeSeverity(
                false, severity, profile.magnitude(), overlap, known, rationale
        );
    }

    /**
     * Whitespace, markdown emphasis/heading/bullet markers and case-only
     * edits are cosmetic.
     */
    public boolean isCosmetic(String oldText, String newText) {
        return normalize(oldText).equals(normalize(newText));
    }

    static String normalize(String text) {
        if (text == null) {
            return "";
        }
        return text
                .replaceAll("(?m)^\\s*(?:[-*+>]|\\d+[.)])\\s+", "")
                .replaceAll("(?m)^\\s*#{1,6}\\s*", "")
                .replaceAll("[*`~|]|(?<![A-Za-z0-9])_|_(?![A-Za-z0-9])", "")
                .replaceAll("\\s+", " ")
                .trim()
                .toLowerCase(Locale.ROOT);
    }

    private static int sum(Map<String, Integer> counts) {
        int total = 0;
        for (int v : counts.values()) {
            total += v;
        }
        return total;
    }

    private static Set<String> intersection(Set<String> a, Set<String> b) {
        Set<String> out = new HashSet<>(a);
        out.retainAll(b);
        return out;
    }
}
