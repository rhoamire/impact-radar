from decimal import Decimal

from app.scoring import severity as scorer
from app.scoring import text_terms
from app.scoring.javacompat import format_half_up, java_trim, set_scale, to_decimal


def test_format_half_up_matches_java_not_python():
    # Python's "%.2f" % 0.125 == "0.12" and "%.0f" % 2.5 == "2"; Java gives 0.13 and 3
    assert format_half_up(0.125, 2) == "0.13"
    assert format_half_up(2.675, 2) == "2.68"
    assert format_half_up(2.5, 0) == "3"
    assert format_half_up(0.5, 0) == "1"
    assert format_half_up(87.0, 0) == "87"
    assert format_half_up(1e-05, 2) == "0.00"


def test_java_trim_strips_control_chars_but_not_nbsp():
    assert java_trim("\x00 a \xa0") == "a \xa0"
    assert "\x00 a \xa0".strip() != java_trim("\x00 a \xa0")


def test_decimal_helpers_use_half_up():
    assert to_decimal(0.1) == Decimal("0.1")  # not 0.1000000000000000055...
    assert set_scale(Decimal("0.0000005"), 6) == Decimal("0.000001")  # banker's would give 0
    assert set_scale(Decimal("2.5"), 0) == Decimal("3")


def test_identifier_grammar():
    ids = text_terms.technical_identifiers(
        "The /payments and /v2/charges endpoints return Payment_Status, idempotency_key."
    )
    assert ids == {"/payments", "/v2/charges", "payment_status", "idempotency_key"}


def test_content_words_drop_stopwords_and_short_words():
    assert text_terms.content_words("The API of an ID uses idempotency_key") == [
        "api", "idempotency_key",
    ]


def test_normalize_is_ascii_whitespace_only_like_java():
    # Java's \s does not match NBSP, so it is NOT collapsed; Python's default \s would
    assert scorer.normalize("a\u00a0b") == "a\u00a0b"
    assert scorer.normalize("  - Item  *one*\n\n## Head ") == "item one head"
