package com.impactradar.scoring;

import static org.assertj.core.api.Assertions.assertThat;

import org.junit.jupiter.api.Test;

class DocumentMentionsTest {

    @Test
    void fullTitleIsAMention() {
        assertThat(DocumentMentions.mentions(
                "follows the charge api specification closely",
                "Charge API Specification")).isTrue();
    }

    @Test
    void titleWithoutItsDocumentTypeIsAMentionWhenStillSpecific() {
        assertThat(DocumentMentions.mentions(
                "qa validates payment service behavior",
                "Payment Service Design")).isTrue();
    }

    @Test
    void aSingleGenericWordLeftAfterStrippingTheTypeIsNotAMention() {
        // "API Specification" shrinks to "api"; plain "api" must not count.
        assertThat(DocumentMentions.mentions(
                "the api returns json and the api is versioned",
                "API Specification")).isFalse();
    }

    @Test
    void matchingIsOnWholeWordsNotSubstrings() {
        assertThat(DocumentMentions.mentions(
                "the rapid payment servicenow connector",
                "Payment Service Design")).isFalse();
    }

    @Test
    void punctuationAndCaseDoNotMatter() {
        assertThat(DocumentMentions.mentions(
                "see the observability-runbook, section 2",
                "Observability Runbook")).isTrue();
    }

    @Test
    void unrelatedTextIsNotAMention() {
        assertThat(DocumentMentions.mentions(
                "new engineers receive a laptop and a badge",
                "Authentication Design")).isFalse();
    }

    @Test
    void aOneWordTitleIsNeverAMention() {
        assertThat(DocumentMentions.mentions(
                "decorators are applied to functions and classes",
                "Decorators")).isFalse();
    }

    @Test
    void preparedTitlesGiveTheSameAnswerAsTheStringForm() {
        String text = "the observability runbook describes the alerts";
        var prepared = DocumentMentions.prepare("Observability Runbook");

        assertThat(DocumentMentions.mentions(DocumentMentions.normalizeContent(text), prepared))
                .isEqualTo(DocumentMentions.mentions(text, "Observability Runbook"));
    }
}
