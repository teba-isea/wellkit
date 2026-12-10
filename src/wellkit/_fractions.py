"""JSON representation of exact rational values."""

from fractions import Fraction


def _fraction_text(value: Fraction) -> str:
    return f"{value.numerator}/{value.denominator}"
