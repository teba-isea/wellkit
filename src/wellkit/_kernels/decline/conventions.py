"""Nominal and window-effective decline conversions; see specs/decline-conventions.md."""
from ..._errors import WellkitError

import math

__all__ = ["DeclineConventionError", "nominal_to_effective", "effective_to_nominal"]


class DeclineConventionError(WellkitError):
    """Invalid input or unrepresentable result, identified by a stable ``code``."""

    def __init__(self, code: str, message: str, *, field: str | None = None):
        super().__init__(f"{code}: {message}", code=code, field=field)


def _number(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise DeclineConventionError("invalid_number", f"{name} must be an int or float")
    try:
        value = float(value)
    except OverflowError:
        raise DeclineConventionError("invalid_number", f"{name} must be finite") from None
    if not math.isfinite(value):
        raise DeclineConventionError("invalid_number", f"{name} must be finite")
    return value


def _options(interval, b, convention, effective_unit):
    interval = _number(interval, "interval")
    if interval <= 0:
        raise DeclineConventionError("invalid_interval", "interval must be positive")
    b = _number(b, "b")
    if not 0 <= b <= 1:
        raise DeclineConventionError("invalid_b", "b must be between zero and one")
    if convention not in ("secant", "tangent"):
        raise DeclineConventionError("invalid_convention", "use secant or tangent")
    if effective_unit not in ("fraction", "percent"):
        raise DeclineConventionError("invalid_unit", "use fraction or percent")
    return interval, b, 100.0 if effective_unit == "percent" else 1.0


def _positive_finite(value):
    if not math.isfinite(value) or value <= 0:
        raise DeclineConventionError("numeric_range", "positive result is outside float range")
    return value


def nominal_to_effective(nominal: float, *, interval: float, b: float = 0.0,
                         convention: str = "secant",
                         effective_unit: str = "fraction") -> float:
    """Convert nominal inverse-time rate at window start to effective window loss.

    ``interval`` uses the time unit reciprocal to ``nominal``. Secant uses Arps
    b in [0, 1]; tangent uses the exponential equivalent, independent of b.
    The nominal rate is always fractional, never a percentage.
    """
    nominal = _number(nominal, "nominal")
    interval, b, scale = _options(interval, b, convention, effective_unit)
    if nominal < 0:
        raise DeclineConventionError("invalid_nominal", "nominal must be nonnegative")
    if nominal == 0:
        return 0.0
    exposure = _positive_finite(nominal * interval)
    x = b * exposure if convention == "secant" else 0.0
    # log1p(x)/x -> 1 even when b*exposure underflows to zero.
    exponent = exposure * (math.log1p(x) / x if x else 1.0)
    result = _positive_finite(-math.expm1(-exponent)) * scale
    if result >= scale:
        raise DeclineConventionError("numeric_range", "effective decline rounds to full loss")
    return result


def effective_to_nominal(effective: float, *, interval: float, b: float = 0.0,
                         convention: str = "secant",
                         effective_unit: str = "fraction") -> float:
    """Convert effective window loss to nominal fractional inverse-time rate.

    Effective must be in [0, 1), or [0, 100) for effective_unit='percent'.
    For hyperbolic secant decline, the result is the rate at window start.
    """
    effective = _number(effective, "effective")
    interval, b, scale = _options(interval, b, convention, effective_unit)
    if not 0 <= effective < scale:
        raise DeclineConventionError("invalid_effective", "effective must be below full loss")
    if effective == 0:
        return 0.0
    fraction = _positive_finite(effective / scale)
    loss = -math.log1p(-fraction)
    x = b * loss if convention == "secant" else 0.0
    # expm1(x)/x -> 1 without dividing by a potentially subnormal b.
    exposure = loss * (math.expm1(x) / x if x else 1.0)
    return _positive_finite(exposure / interval)


def _effective_loss(value, scale):
    fraction = value / scale
    if fraction >= 1:
        raise DeclineConventionError("invalid_effective", "effective must be below full loss")
    if not fraction and value:
        raise DeclineConventionError("numeric_range", "effective fraction rounds to zero")
    return -math.log1p(-fraction)


def _scale_period(value, source_days, target_days):
    # Keep the period ratio in range even when no single float can store it.
    fraction, exponent = math.frexp(value)
    source, source_exponent = math.frexp(source_days)
    target, target_exponent = math.frexp(target_days)
    return math.ldexp(fraction * target / source, exponent + target_exponent - source_exponent)


def _got(value):
    # repr() of a huge int raises; describe it by size instead.
    if type(value) is int and value.bit_length() > 128:
        return f"a {value.bit_length()}-bit integer"
    if isinstance(value, str) and len(value) > 40:
        return f"{value[:40]!r}..."
    return repr(value) if isinstance(value, (str, int, float, type(None))) else type(value).__name__


def _field(value, name):
    try:
        return _number(value, name)
    except DeclineConventionError:
        raise DeclineConventionError(
            "invalid_number", f"{name} must be a finite int or float, got {_got(value)}",
            field=name) from None


def convert_decline(value: float, *, from_period_days: float, to_period_days: float,
                    from_convention: str, to_convention: str,
                    b: float, from_unit: str, to_unit: str) -> float:
    """Convert signed decline between conventions, fixed periods, and units."""
    value = _field(value, "value")
    source_days = _field(from_period_days, "from_period_days")
    target_days = _field(to_period_days, "to_period_days")
    b = _field(b, "b")
    for name, days in (("from_period_days", source_days), ("to_period_days", target_days)):
        if days <= 0:
            raise DeclineConventionError(
                "invalid_interval", f"{name} must be greater than 0 days, got {days!r}", field=name)
    for name, convention in (("from_convention", from_convention), ("to_convention", to_convention)):
        if convention not in ("nominal", "secant", "tangent"):
            raise DeclineConventionError(
                "invalid_convention",
                f"{name} must be 'nominal', 'secant' or 'tangent', got {_got(convention)}", field=name)
    for name, unit in (("from_unit", from_unit), ("to_unit", to_unit)):
        if unit not in ("fraction", "percent"):
            raise DeclineConventionError(
                "invalid_unit", f"{name} must be 'fraction' or 'percent', got {_got(unit)}", field=name)
    if (value and b and (value < 0) != (b < 0)
            and "secant" in (from_convention, to_convention)):
        raise DeclineConventionError(
            "invalid_b", f"b={b!r} and a nonzero secant value={value!r} must share a sign", field="b")
    if from_convention != "nominal" and value >= (100.0 if from_unit == "percent" else 1.0):
        limit = "100 percent" if from_unit == "percent" else "1 (fraction)"
        raise DeclineConventionError(
            "invalid_effective", f"value must be below {limit} for {from_convention}, got {value!r}",
            field="value")
    source_scale = 100.0 if from_unit == "percent" else 1.0
    target_scale = 100.0 if to_unit == "percent" else 1.0

    try:
        exposure = (value / source_scale if from_convention == "nominal"
                    else _effective_loss(value, source_scale))
        if from_convention == "secant":
            shape = b * exposure
            if shape > 700:
                exposure = math.copysign(math.exp(shape - math.log(abs(b))), b)
            elif shape:
                exposure *= math.expm1(shape) / shape
        if value and not exposure:
            raise DeclineConventionError(
                "numeric_range", f"decline exposure from value={value!r} rounds to zero", field="value")

        exposure = _scale_period(exposure, source_days, target_days)
        if to_convention == "secant":
            shape = b * exposure
            if not math.isfinite(shape):
                raise DeclineConventionError(
                    "numeric_range", f"secant exposure of value={value!r} with b={b!r} over "
                    f"{target_days!r} days exceeds float range", field="value")
            if shape > 0.5:
                exposure = math.log1p(shape) / b
            elif shape:
                exposure *= math.log1p(shape) / shape
        result = (exposure if to_convention == "nominal" else -math.expm1(-exposure))
        result *= target_scale
    except OverflowError:
        raise DeclineConventionError(
            "numeric_range", f"converting value={value!r} from {source_days!r} to {target_days!r} days "
            f"with b={b!r} exceeds float range", field="value") from None
    if (not math.isfinite(result) or (value and not result)
            or (to_convention != "nominal" and result >= target_scale)):
        raise DeclineConventionError(
            "numeric_range", f"converting value={value!r} from {source_days!r} to {target_days!r} days "
            "gives a result outside float range or at full loss", field="value")
    return result
