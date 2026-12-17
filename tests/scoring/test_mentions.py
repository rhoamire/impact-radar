"""Port of DocumentMentionsTest.java."""

from app.scoring import mentions


def test_full_title_is_a_mention():
    assert mentions.mentions(
        "follows the charge api specification closely", "Charge API Specification"
    )


def test_title_without_document_type_is_a_mention_when_specific():
    assert mentions.mentions("qa validates payment service behavior", "Payment Service Design")


def test_single_generic_word_left_after_stripping_type_is_not_a_mention():
    assert not mentions.mentions(
        "the api returns json and the api is versioned", "API Specification"
    )


def test_matching_is_on_whole_words_not_substrings():
    assert not mentions.mentions(
        "the rapid payment servicenow connector", "Payment Service Design"
    )


def test_punctuation_and_case_do_not_matter():
    assert mentions.mentions(
        "see the observability-runbook, section 2", "Observability Runbook"
    )


def test_unrelated_text_is_not_a_mention():
    assert not mentions.mentions(
        "new engineers receive a laptop and a badge", "Authentication Design"
    )


def test_one_word_title_is_never_a_mention():
    assert not mentions.mentions(
        "decorators are applied to functions and classes", "Decorators"
    )


def test_prepared_titles_match_string_form():
    text = "the observability runbook describes the alerts"
    prepared = mentions.prepare("Observability Runbook")
    assert mentions.mentions_prepared(
        mentions.normalize_content(text), prepared
    ) == mentions.mentions(text, "Observability Runbook")
