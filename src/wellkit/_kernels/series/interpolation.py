"""Piecewise linear/step evaluation and signed area on explicit XY support."""
from ..._validation import _iterable, _pairs, point_out
from ._error import SeriesError, refused
from bisect import bisect_left
from dataclasses import dataclass
from fractions import Fraction
from math import isfinite

__all__ = ["AreaResult", "evaluate", "integrate"]
_METHODS = ("linear", "previous", "next")


def _number(value, *, nullable=False):
    if value is None and nullable:
        return None
    if type(value) not in (int, float):
        raise refused("invalid_number", value, "a finite int or float")
    try:
        if not isfinite(float(value)):
            raise refused("invalid_number", value, "a finite int or float")
    except OverflowError as exc:
        raise refused("invalid_number", value, "a finite int or float") from exc
    return Fraction(value)


def _float(value):
    try:
        result = float(value)
    except OverflowError as exc:
        raise SeriesError("result_out_of_range") from exc
    if not isfinite(result):
        raise SeriesError("result_out_of_range")
    return result


def _points(points):
    xs, ys = [], []
    try:
        for x, y in _pairs(points, "points", code="invalid_pairs"):
            x, y = _number(x), _number(y, nullable=True)
            if xs and x <= xs[-1]:
                raise SeriesError("axis_not_strictly_increasing",
                                  f"axis_not_strictly_increasing: x = {float(x)!r} follows {float(xs[-1])!r}")
            xs.append(x)
            ys.append(y)
    except SeriesError as error:
        point_out(error, f"points[{len(xs)}]")
        raise
    if not xs:
        raise SeriesError("empty_points")
    return xs, ys


def _method(method):
    if method not in _METHODS:
        raise SeriesError("invalid_method")


def _supported(ys, index, method):
    if method == "previous":
        return ys[index] is not None
    if method == "next":
        return ys[index + 1] is not None
    return ys[index] is not None and ys[index + 1] is not None


def _linear(xs, ys, index, x):
    weight = (x - xs[index]) / (xs[index + 1] - xs[index])
    return (1 - weight) * ys[index] + weight * ys[index + 1]


def evaluate(points, *, queries, method, outside, missing):
    """Evaluate exact knots or supported interiors; no extrapolation or bridging.

    previous holds the left ordinate on an open segment, next holds the right.
    Exact knots always return their own ordinate. outside='raise'/'null';
    missing='raise'/'null'. Query order and repetition are preserved.
    """
    _method(method)
    if outside not in ("raise", "null"):
        raise SeriesError("invalid_outside_policy")
    if missing not in ("raise", "null"):
        raise SeriesError("invalid_missing_policy")
    xs, ys = _points(points)
    result = []
    for query in _iterable(queries, "queries", code="invalid_iterable"):
        try:
            query = _number(query)
        except SeriesError as error:
            point_out(error, f"queries[{len(result)}]")
            raise
        index = bisect_left(xs, query)
        if index < len(xs) and xs[index] == query:
            value = ys[index]
        elif index == 0 or index == len(xs):
            if outside == "raise":
                raise SeriesError("query_outside_domain", f"query_outside_domain: queries[{len(result)}] = "
                                  f"{float(query)!r}. Expected {float(xs[0])!r} to {float(xs[-1])!r}")
            result.append(None)
            continue
        elif not _supported(ys, index - 1, method):
            value = None
        elif method == "linear":
            value = _linear(xs, ys, index - 1, query)
        else:
            value = ys[index - 1 if method == "previous" else index]
        if value is None and missing == "raise":
            raise SeriesError("missing_support", f"missing_support: a point that queries[{len(result)}] = "
                              f"{float(query)!r} needs has no value")
        result.append(None if value is None else _float(value))
    return tuple(result)


@dataclass(frozen=True)
class AreaResult:
    area: float | None
    complete: bool
    supported_segments: tuple[int, ...]
    missing_segments: tuple[int, ...]


def integrate(points, *, start, stop, method, missing):
    """Signed area over start <= stop within the closed supplied domain.

    Linear uses exact trapezoids, previous/next use left/right rectangles.
    missing='raise', 'propagate' or 'omit'; omitted area is explicitly partial.
    Segment indices refer to the left knot of each positive-length intersection.
    A wholly unsupported positive interval returns None even under omit.
    """
    _method(method)
    if missing not in ("raise", "propagate", "omit"):
        raise SeriesError("invalid_missing_policy")
    xs, ys = _points(points)
    start, stop = _number(start), _number(stop)
    if start > stop:
        raise SeriesError("reversed_interval")
    if start < xs[0] or stop > xs[-1]:
        raise SeriesError("interval_outside_domain")
    if start == stop:
        return AreaResult(0.0, True, (), ())
    area = Fraction(0)
    supported, absent = [], []
    for index in range(len(xs) - 1):
        lo, hi = max(start, xs[index]), min(stop, xs[index + 1])
        if hi <= lo:
            continue
        if not _supported(ys, index, method):
            if missing == "raise":
                raise SeriesError("missing_support")
            absent.append(index)
            continue
        supported.append(index)
        if method == "linear":
            ordinate = (_linear(xs, ys, index, lo) +
                        _linear(xs, ys, index, hi)) / 2
        else:
            ordinate = ys[index if method == "previous" else index + 1]
        area += (hi - lo) * ordinate
    value = None if not supported or (absent and missing == "propagate") else _float(area)
    return AreaResult(value, not absent, tuple(supported), tuple(absent))
