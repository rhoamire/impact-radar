package com.impactradar.scoring;

/**
 * How serious a change to document A is for ONE dependent document B.
 *
 * severity is in [0,1]; 0 means the change is cosmetic and triggers nothing.
 * Each component is kept so the result stays explainable.
 */
public record ChangeSeverity(
        boolean cosmetic,
        double severity,
        double magnitude,
        double evidenceOverlap,
        boolean overlapKnown,
        String rationale
) {
    public static ChangeSeverity cosmeticChange() {
        return new ChangeSeverity(
                true, 0.0, 0.0, 0.0, false,
                "Cosmetic edit (whitespace/formatting only): no downstream impact."
        );
    }
}
