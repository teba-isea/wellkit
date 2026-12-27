"""Additive logarithmic mean Divisia index (LMDI) of a change in net crude rate.

Source: the additive LMDI formula as printed in Al-lami and Torok (2025), equations 4 to 7,
after Ang (2005). Inputs are trusted: ``wellkit.changes`` validates them.
"""
from math import log, log1p

# Below this log ratio the closed form of the slope loses digits and its series is exact enough.
_SERIES_BELOW = 1e-4


def log_ratio(after: float, before: float) -> float:
    """``ln(after / before)``, accurate near 1 and exactly opposite when the two are swapped."""
    low, high = sorted((after, before))
    size = log1p((high - low) / low) if high <= 2.0 * low else log(high) - log(low)
    return size if after >= before else -size


def logarithmic_mean(a: float, b: float) -> float:
    """``(a - b) / ln(a / b)``, and ``a`` when the two are equal."""
    return a if a == b else (a - b) / log_ratio(a, b)


def logarithmic_mean_slope(a: float, b: float) -> float:
    """The derivative of the logarithmic mean of ``a`` and ``b`` with respect to ``a``."""
    t = log_ratio(a, b)
    if abs(t) < _SERIES_BELOW:
        return 0.5 - t / 6.0 + t * t / 24.0
    return (1.0 - logarithmic_mean(a, b) / a) / t
