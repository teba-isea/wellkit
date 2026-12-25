"""Geometric elapsed-time grids and the three-point Bourdet derivative."""

from bisect import bisect_left, bisect_right
from fractions import Fraction
from math import exp, expm1, isfinite, log, log1p
from numbers import Real
from sys import maxsize
from typing import Iterable

from ..._errors import WellkitError
from ..._validation import _iterable, shown
from ._error import SeriesError

_LN10 = log(10)


def _number(value, code):
    # The first test only spares a float the slower check against the abstract class.
    if type(value) is not float and (isinstance(value, bool) or not isinstance(value, Real)):
        raise SeriesError(code)
    try:
        result = float(value)
    except OverflowError as exc:
        raise SeriesError(code) from exc
    if not isfinite(result):
        raise SeriesError(code)
    return result


def _log_span(left, right):
    relative = (right - left) / left
    return log1p(relative) if isfinite(relative) else log(right) - log(left)


def _grid_endpoint(value: float, field: str) -> float:
    try:
        return _number(value, "invalid_time")
    except SeriesError as exc:
        if isinstance(exc.__cause__, OverflowError):
            raise SeriesError("invalid_time", f"{field} exceeds finite floating-point range",
                              field=field) from exc
        raise SeriesError("invalid_time", f"{field} must be a finite real time, got {value!r}",
                          field=field) from exc


def log_time_grid(start: float, stop: float, *, count: int) -> tuple[float, ...]:
    """Return count equally log-spaced times with exact positive endpoints."""
    start = _grid_endpoint(start, "start")
    stop = _grid_endpoint(stop, "stop")
    if not 0 < start < stop:
        raise SeriesError("invalid_time", f"require 0 < start < stop, got start={start}, stop={stop}")
    if type(count) is not int:
        raise SeriesError("invalid_count", f"count must be an integer >= 2, got {count!r}", field="count")
    if not 2 <= count <= maxsize:
        bits = count.bit_length()
        label = str(count) if bits <= 128 else f"a {'negative' if count < 0 else 'positive'} {bits}-bit integer"
        code = "invalid_count" if count < 2 else "numeric_range"
        raise SeriesError(code, f"count must be from 2 through {maxsize}, got {label}", field="count")
    span = _log_span(start, stop)
    if span < 1:
        points = (start + start * expm1(span * (i / (count - 1))) for i in range(1, count - 1))
    else:
        left, right = log(start), log(stop)
        points = (exp(left + (right - left) * (i / (count - 1))) for i in range(1, count - 1))
    grid = [start]
    for point in points:
        if not grid[-1] < point < stop:
            raise SeriesError("numeric_range",
                              f"cannot represent {count} distinct log-spaced times from {start} to {stop}")
        grid.append(point)
    grid.append(stop)
    return tuple(grid)


def _weighted_slope(values, i, left, right, h_left, h_right):
    width = h_left + h_right
    slope = 0.0
    if h_left:
        weight = h_right / width if h_right else 1.0
        slope += (values[i] - values[left]) / h_left * weight
    if h_right:
        weight = h_left / width if h_left else 1.0
        slope += (values[right] - values[i]) / h_right * weight
    if isfinite(slope):
        return slope

    # Finite samples can overflow when subtracted. Preserve a representable
    # weighted result by evaluating that stencil before rounding to float.
    before, center, after = (Fraction(values[j]) for j in (left, i, right))
    a, b = Fraction(h_left), Fraction(h_right)
    if a and b:
        exact = ((center - before) * b / a + (after - center) * a / b) / (a + b)
    elif a:
        exact = (center - before) / a
    else:
        exact = (after - center) / b
    try:
        return float(exact)
    except OverflowError as exc:
        raise SeriesError("numeric_range",
                          f"the derivative at sample {i} exceeds floating-point range",
                          field=f"values[{i}]") from exc


def _sample(value, code: str, field: str) -> float:
    try:
        return _number(value, code)
    except SeriesError as exc:
        if isinstance(exc.__cause__, OverflowError):
            got = "a number beyond the floating-point range"
        else:
            got = shown(value)
        raise SeriesError(code, f"{field} must be a finite real number, got {got}",
                          field=field) from exc


def _samples(values, code: str, field: str) -> tuple[float, ...]:
    try:
        items = _iterable(values, field, code="invalid_samples")
    except WellkitError as exc:
        raise SeriesError("invalid_samples", str(exc), field=field) from exc
    return tuple(_sample(value, code, f"{field}[{index}]") for index, value in enumerate(items))


def bourdet_derivative(times: Iterable[float], values: Iterable[float], *,
                       smoothing_decades: float) -> tuple[float, ...]:
    """Estimate dy/dln(t) at positive, strictly increasing sample times.

    ``times`` take any one time unit and the result has the unit of ``values``.
    ``smoothing_decades`` is the smoothing length in log10(t) cycles.
    """
    window = _sample(smoothing_decades, "invalid_smoothing", "smoothing_decades")
    if window < 0:
        raise SeriesError("invalid_smoothing",
                          f"smoothing_decades must be 0 or more log10 cycles, got {window!r}",
                          field="smoothing_decades")
    t = _samples(times, "invalid_time", "times")
    y = _samples(values, "invalid_samples", "values")
    if len(t) != len(y) or len(t) < 2:
        raise SeriesError("invalid_samples",
                          f"times and values need the same length of at least 2, got {len(t)} and {len(y)}",
                          field="values" if len(t) != len(y) else "times")
    if t[0] <= 0:
        raise SeriesError("invalid_time", f"times[0] must be greater than 0, got {t[0]!r}",
                          field="times[0]")
    for index in range(1, len(t)):
        if t[index - 1] >= t[index]:
            raise SeriesError("invalid_time",
                              f"times must increase strictly, got {t[index]!r} after {t[index - 1]!r}",
                              field=f"times[{index}]")

    last = len(t) - 1
    result = []
    for i, time in enumerate(t):
        if not window:
            left, right = max(0, i - 1), min(last, i + 1)
        else:
            left = max(0, bisect_right(t, -window, hi=i,
                                       key=lambda x: -_log_span(x, time) / _LN10) - 1)
            right = min(last, bisect_left(t, window, lo=i + 1,
                                         key=lambda x: _log_span(time, x) / _LN10))
        h_left, h_right = _log_span(t[left], time), _log_span(time, t[right])
        result.append(_weighted_slope(y, i, left, right, h_left, h_right))
    return tuple(result)
