"""Bracketed bisection and centered R² on explicitly paired observations."""
from ..._validation import _pairs, point_out
from ._error import SeriesError, refused
from dataclasses import dataclass
from fractions import Fraction
from math import isfinite

__all__ = ["RootResult", "R2Result", "bisect_root", "r_squared"]


def _number(value, code="invalid_number"):
    if type(value) not in (int, float):
        raise refused(code, value, "a finite int or float")
    try:
        if not isfinite(float(value)):
            raise refused(code, value, "a finite int or float")
    except OverflowError as exc:
        raise refused(code, value, "a finite int or float") from exc
    return Fraction(value)


def _float(value):
    try:
        result = float(value)
    except OverflowError as exc:
        raise SeriesError("result_out_of_range") from exc
    if not isfinite(result):
        raise SeriesError("result_out_of_range")
    return result


@dataclass(frozen=True)
class RootResult:
    root: float | None
    value: float | None
    bracket: tuple[float, float]
    endpoint_values: tuple[float, float]
    iterations: int
    evaluations: int
    status: str

    @property
    def converged(self):
        return self.root is not None


def bisect_root(function, *, lower, upper, x_atol, x_rtol, f_atol, max_iter):
    """Bisection of a finite deterministic continuous function on a finite bracket.

    All tolerances are explicit and nonnegative, with x_atol or x_rtol positive.
    Opposite signs are required unless an endpoint is exactly zero. No optimizer,
    extrapolation or global root search is performed. Failure to converge returns
    root/value=None and the remaining bracket, never an unqualified estimate.
    """
    if not callable(function):
        raise SeriesError("function_required")
    lower, upper = float(_number(lower)), float(_number(upper))
    if lower >= upper:
        raise SeriesError("invalid_bracket")
    atol, rtol, ftol = (_number(v, "invalid_tolerance") for v in (x_atol, x_rtol, f_atol))
    if min(atol, rtol, ftol) < 0 or atol + rtol == 0:
        raise SeriesError("invalid_tolerance")
    if type(max_iter) is not int or max_iter < 1:
        raise SeriesError("invalid_max_iter")
    evaluations = 0
    iterations = 0

    def call(x):
        nonlocal evaluations
        evaluations += 1
        try:
            value = function(x)
        except Exception as exc:
            raise SeriesError("function_evaluation_failed") from exc
        return float(_number(value, "invalid_function_value"))

    fl, fu = call(lower), call(upper)

    def result(root, value, status):
        return RootResult(root, value, (lower, upper), (fl, fu),
                          iterations, evaluations, status)

    if fl == 0:
        return result(lower, fl, "endpoint")
    if fu == 0:
        return result(upper, fu, "endpoint")
    if (fl > 0) == (fu > 0):
        raise SeriesError("not_bracketed")
    if abs(Fraction(fl)) <= ftol:
        return result(lower, fl, "residual")
    if abs(Fraction(fu)) <= ftol:
        return result(upper, fu, "residual")
    for _ in range(max_iter):
        lo, hi = Fraction(lower), Fraction(upper)
        midpoint = float((lo + hi) / 2)
        radius = max(Fraction(midpoint) - lo, hi - Fraction(midpoint))
        interval_ok = radius <= atol + rtol * abs(Fraction(midpoint))
        if midpoint == lower or midpoint == upper:
            if interval_ok:
                return result(midpoint, fl if midpoint == lower else fu, "interval")
            return result(None, None, "stagnated")
        fm = call(midpoint)
        iterations += 1
        if fm == 0:
            return result(midpoint, fm, "exact")
        if abs(Fraction(fm)) <= ftol:
            return result(midpoint, fm, "residual")
        if interval_ok:
            return result(midpoint, fm, "interval")
        if (fm > 0) == (fl > 0):
            lower, fl = midpoint, fm
        else:
            upper, fu = midpoint, fm
    return result(None, None, "max_iterations")


@dataclass(frozen=True)
class R2Result:
    count: int
    omitted: int
    score: float | None
    status: str


def r_squared(pairs, *, missing, min_pairs):
    """Centered 1-SSE/SST for explicit (observed, predicted) pairs, without fitting.

    Null policies: omit incomplete pairs, propagate an undefined score, or raise.
    A constant observed sample always has undefined score, including perfect fit.
    """
    if missing not in ("omit", "propagate", "raise"):
        raise SeriesError("invalid_missing_policy")
    if type(min_pairs) is not int or min_pairs < 2:
        raise SeriesError("invalid_min_pairs")
    complete, omitted, first_omitted = [], 0, 0
    for observed, predicted in _pairs(pairs, "pairs", code="invalid_pairs"):
        try:
            observed = None if observed is None else _number(observed)
            predicted = None if predicted is None else _number(predicted)
        except SeriesError as error:
            point_out(error, f"pairs[{len(complete) + omitted}]")
            raise
        if observed is None or predicted is None:
            first_omitted = len(complete) + omitted if not omitted else first_omitted
            omitted += 1
        else:
            complete.append((observed, predicted))
    n = len(complete)
    if omitted:
        if missing == "raise":
            raise SeriesError("incomplete_pair", f"incomplete_pair: {omitted} of {n + omitted} pairs lack a value, "
                              f"the first is pairs[{first_omitted}]")
        if missing == "propagate":
            return R2Result(n, omitted, None, "missing_pairs")
    if n < min_pairs:
        return R2Result(n, omitted, None, "insufficient_pairs")
    center = sum(observed for observed, _ in complete) / n
    total = sum((observed - center) ** 2 for observed, _ in complete)
    if total == 0:
        return R2Result(n, omitted, None, "constant_observed")
    residual = sum((observed - predicted) ** 2 for observed, predicted in complete)
    return R2Result(n, omitted, _float(1 - residual / total), "ok")
