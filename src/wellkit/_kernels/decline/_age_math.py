"""Scalar validation and log-space arithmetic for fractional decline curves."""

from math import exp, expm1, inf, isfinite, log, log1p

from ..._errors import WellkitError, _ValueRejection
from .arps_monthly import _finite_number
from .classic_production import _got


def _number(value, name, *, zero=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise WellkitError(f"{name} must be a finite number, got {_got(value)}",
                           code="invalid_number", field=name)
    try:
        number = float(value)
    except OverflowError:
        number = inf
    if not isfinite(number) or (number < 0 if zero else number <= 0):
        limit = "at least 0" if zero else "above 0"
        raise WellkitError(f"{name} must be finite and {limit}, got {_got(value)}",
                           code="invalid_number", field=name)
    return number


def _age(days: float, name: str, *, positive: bool = False) -> float:
    if not _finite_number(days) or days < 0 or (positive and float(days) == 0):
        raise _ValueRejection("invalid_time", name, days,
                              f"a finite number {'above 0' if positive else 'of 0 or more'}", unit="days")
    return float(days)


def _width(start: float, stop: float, name: str = "stop") -> float:
    if stop <= start:
        raise WellkitError(f"volume interval must have positive duration: {name} is at {stop!r} days, "
                           f"not above the start at {start!r} days", code="invalid_interval", field=name)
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
