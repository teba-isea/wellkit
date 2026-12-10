"""Explicit single-series reductions, without resampling or missing-value filling."""
from ..._errors import PetroMethodsError
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from fractions import Fraction
from math import isfinite

from .calendar import Period, group_observations

__all__ = ["PeriodReduction", "reduce_values", "moving_reduce", "reduce_periods",
           "cumulative_reduce"]

_OPERATIONS = ("sum", "mean", "min", "max", "first", "last", "variance",
               "stddev", "absolute_deviation")


def _options(operation, min_points, null_policy, normalization, center):
    if operation not in _OPERATIONS:
        raise PetroMethodsError("invalid_operation")
    if type(min_points) is not int or min_points < 1:
        raise PetroMethodsError("invalid_min_points")
    if null_policy not in ("omit", "propagate"):
        raise PetroMethodsError("invalid_null_policy")
    if operation in ("variance", "stddev"):
        if normalization not in ("population", "sample") or center != "mean":
            raise PetroMethodsError("dispersion_convention_required")
    elif operation == "absolute_deviation":
        if normalization != "population" or center not in ("mean", "median"):
            raise PetroMethodsError("dispersion_convention_required")
    elif normalization is not None or center is not None:
        raise PetroMethodsError("unexpected_dispersion_convention")


def _values(values):
    result = []
    for value in values:
        if value is None:
            result.append(None)
            continue
        if type(value) not in (int, float):
            raise PetroMethodsError("invalid_value")
        try:
            finite = isfinite(float(value))
        except OverflowError as exc:
            raise PetroMethodsError("invalid_value") from exc
        if not finite:
            raise PetroMethodsError("invalid_value")
        # Preserve integers and the exact supplied binary float, including zeros.
        result.append(Fraction(value))
    return tuple(result)


def _finish(value, *, root=False):
    try:
        if root:
            # Avoid overflow/underflow in variance before taking its square root.
            with localcontext() as context:
                context.prec = 80
                result = float((Decimal(value.numerator) /
                                Decimal(value.denominator)).sqrt())
        else:
            result = float(value)
    except (OverflowError, ValueError) as exc:
        raise PetroMethodsError("result_out_of_range") from exc
    if not isfinite(result):
        raise PetroMethodsError("result_out_of_range")
    return result


def _reduce(values, operation, min_points, null_policy, normalization, center):
    valid = [v for v in values if v is not None]
    n = len(valid)
    if (n < min_points or (null_policy == "propagate" and n != len(values))
            or (normalization == "sample" and n < 2)):
        return None
    if operation == "sum":
        return _finish(sum(valid))
    if operation == "mean":
        return _finish(sum(valid) / n)
    if operation in ("first", "last", "min", "max"):
        value = {"first": lambda: valid[0], "last": lambda: valid[-1],
                 "min": lambda: min(valid), "max": lambda: max(valid)}[operation]()
        return _finish(value)
    mean = sum(valid) / n
    if operation == "absolute_deviation":
        if center == "median":
            ordered = sorted(valid)
            mean = (ordered[(n - 1) // 2] + ordered[n // 2]) / 2
        return _finish(sum(abs(v - mean) for v in valid) / n)
    variance = sum((v - mean) ** 2 for v in valid) / (n - (normalization == "sample"))
    return _finish(variance, root=operation == "stddev")


def reduce_values(values, *, operation, min_points, null_policy,
                  normalization=None, center=None):
    """Reduce one ordered sample. Insufficient valid points return None.

    Variance/stddev require normalization='population' or 'sample', center='mean'.
    Absolute deviation requires normalization='population', center='mean' or
    'median'. Other operations require both conventions to be None.
    """
    _options(operation, min_points, null_policy, normalization, center)
    return _reduce(_values(values), operation, min_points, null_policy,
                   normalization, center)


def moving_reduce(values, *, windows, operation, min_points, null_policy):
    """Sum/mean in supplied half-open index windows, in nondecreasing order.

    Both boundaries must be nondecreasing; overlap and repeated windows are valid.
    Empty windows produce None. No automatic prefix or padded window is added.
    """
    _options(operation, min_points, null_policy, None, None)
    if operation not in ("sum", "mean"):
        raise PetroMethodsError("invalid_moving_operation")
    values = _values(values)
    previous = (0, 0)
    result = []
    for start, stop in windows:
        if (type(start) is not int or type(stop) is not int
                or not 0 <= start <= stop <= len(values)):
            raise PetroMethodsError("invalid_window")
        if start < previous[0] or stop < previous[1]:
            raise PetroMethodsError("unordered_windows")
        previous = (start, stop)
        result.append(_reduce(values[start:stop], operation, min_points,
                              null_policy, None, None))
    return tuple(result)


@dataclass(frozen=True)
class PeriodReduction:
    period: Period
    count: int
    value: float | None


def reduce_periods(observations, *, periods, operation, min_points, null_policy,
                   normalization=None, center=None):
    """Reduce dated observations in explicit calendar.Period intervals.

    Dates must be nondecreasing; repeated dates retain input order and weight.
    All rows must be covered; count is the number of non-null observations.
    """
    _options(operation, min_points, null_policy, normalization, center)
    rows = tuple(observations)
    previous = date.min
    for at, value in rows:
        if type(at) is not date:
            raise PetroMethodsError("date_required")
        if at < previous:
            raise PetroMethodsError("unordered_observations")
        previous = at
    values = _values(value for at, value in rows)
    groups = group_observations(zip((at for at, value in rows), values), periods=periods)
    return tuple(PeriodReduction(group.period,
                                sum(v is not None for _, v in group.observations),
                                _reduce(tuple(v for _, v in group.observations),
                                        operation, min_points, null_policy,
                                        normalization, center)) for group in groups)


def cumulative_reduce(values, *, reset_before, operation, min_points, null_policy,
                      normalization=None, center=None):
    """Reduce each prefix since the latest explicit reset index (before its row).

    reset_before is a strictly increasing sequence of valid input indices; []
    means no resets. Index zero is an optional explicit reset. Null does not reset.
    """
    _options(operation, min_points, null_policy, normalization, center)
    values = _values(values)
    resets = tuple(reset_before)
    previous = -1
    for index in resets:
        if type(index) is not int or not 0 <= index < len(values) or index <= previous:
            raise PetroMethodsError("invalid_reset_indices")
        previous = index
    resets = set(resets)
    start = 0
    result = []
    for index in range(len(values)):
        if index in resets:
            start = index
        result.append(_reduce(values[start:index + 1], operation, min_points,
                              null_policy, normalization, center))
    return tuple(result)
