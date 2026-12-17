"""Helpers that reproduce Java semantics the Python stdlib gets subtly wrong.

Each one exists because the Java backend's output is the reference and the scores /
rationale strings are stored and compared:

* ``format_half_up`` - ``String.format("%.2f", x)`` rounds the *shortest decimal
  representation* HALF_UP (0.125 -> "0.13", 2.675 -> "2.68"). Python's ``"%.2f"`` rounds the
  exact binary value half-even (0.125 -> "0.12", 2.675 -> "2.67").
* ``java_trim`` - ``String.trim()`` strips every char <= U+0020 and nothing else;
  ``str.strip()`` strips Unicode whitespace (including NBSP) but not e.g. NUL.
* ``to_decimal`` - ``BigDecimal.valueOf(double)`` goes through ``Double.toString``; the closest
  Python equivalent is ``Decimal(repr(x))``, never ``Decimal(x)`` (which exposes binary noise).
"""

from decimal import ROUND_HALF_UP, Decimal

_JAVA_TRIM_CHARS = "".join(chr(i) for i in range(0x21))


def format_half_up(value: float, digits: int) -> str:
    quantum = Decimal(1).scaleb(-digits)
    return format(Decimal(repr(value)).quantize(quantum, rounding=ROUND_HALF_UP), "f")


def java_trim(text: str) -> str:
    return text.strip(_JAVA_TRIM_CHARS)


def to_decimal(value: float) -> Decimal:
    return Decimal(repr(value))


def set_scale(value: Decimal, scale: int) -> Decimal:
    """BigDecimal.setScale(scale, RoundingMode.HALF_UP)."""
    return value.quantize(Decimal(1).scaleb(-scale), rounding=ROUND_HALF_UP)
