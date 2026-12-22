"""Scalar validation and log-space arithmetic for fractional decline curves."""

from math import exp, expm1, isfinite, log, log1p

from ..._errors import WellkitError
from .arps_monthly import _finite_number


def _number(value, name, *, zero=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise WellkitError(f"{name} must be a finite number", code="invalid_number")
    try:
        value = float(value)
    except OverflowError:
        raise WellkitError(f"{name} must be finite", code="invalid_number") from None
    if not isfinite(value) or (value < 0 if zero else value <= 0):
        raise WellkitError(f"invalid {name}", code="invalid_number")
    return value


def _age(days: float, *, positive: bool = False) -> float:
    if not _finite_number(days) or days < 0 or (positive and float(days) == 0):
        raise WellkitError("age must be finite and within the model's time domain",
                           code="invalid_time")
    return float(days)


def _width(start: float, stop: float) -> float:
    if stop <= start:
        raise WellkitError("volume interval must have positive duration", code="invalid_interval")
    return stop - start


def _finite_exp(value: float) -> float:
    if value < float("inf"):
        try:
            return exp(value)
        except OverflowError:
            pass
    raise WellkitError("numeric_range: result exceeds floating-point range", code="numeric_range")


def _softplus(x: float) -> float:
    return max(x, 0.0) + log1p(exp(-abs(x)))


def _log_saturation(log_x: float) -> float:
    """Return log(1 - exp(-x)) from log(x), including subnormal x."""
    if log_x < -36:
        return log_x
    if log_x > 4:
        return 0.0
    return log(-expm1(-exp(log_x)))
