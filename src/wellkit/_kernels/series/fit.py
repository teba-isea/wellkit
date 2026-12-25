"""Exact least squares for explicitly chosen degree-one/two polynomial families."""
from ..._validation import _iterable, _pairs, point_out
from ._error import SeriesError, refused
from dataclasses import dataclass
from fractions import Fraction
from math import isfinite

__all__ = ["PolynomialFit", "fit_polynomial"]


def _number(value):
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
        raise SeriesError("prediction_out_of_range") from exc
    if not isfinite(result):
        raise SeriesError("prediction_out_of_range")
    return result


def _evaluate(coefficients, z):
    value = Fraction(0)
    for coefficient in reversed(coefficients):
        value = value * z + coefficient
    return value


def _solve(matrix, rhs):
    """Small exact rational elimination: no floating normal-equation instability."""
    rows = [list(row) + [value] for row, value in zip(matrix, rhs)]
    n = len(rows)
    for column in range(n):
        pivot = next((i for i in range(column, n) if rows[i][column] != 0), None)
        if pivot is None:
            raise SeriesError("rank_deficient")
        rows[column], rows[pivot] = rows[pivot], rows[column]
        divisor = rows[column][column]
        rows[column] = [value / divisor for value in rows[column]]
        for i in range(n):
            if i != column:
                multiplier = rows[i][column]
                rows[i] = [a - multiplier*b for a, b in zip(rows[i], rows[column])]
    return tuple(row[-1] for row in rows)


@dataclass(frozen=True)
class PolynomialFit:
    """y = sum(coefficients[k]*z**k), z=(x-center)/scale, all exact Fractions.

    coefficients are in ascending powers, not coefficients on the original x.
    Predictions evaluate the polynomial globally, including outside the fit range.
    """
    center: Fraction
    scale: Fraction
    coefficients: tuple[Fraction, ...]
    count: int
    excluded: int
    omitted: int
    residual_sum_squares: Fraction

    @property
    def degree(self):
        return len(self.coefficients) - 1

    def predict(self, queries):
        """Evaluate finite int/float x values in supplied order, returning floats."""
        return tuple(_float(_evaluate(self.coefficients, (_number(x) - self.center) / self.scale))
                     for x in _iterable(queries, "queries", code="invalid_iterable"))


def fit_polynomial(points, *, degree, missing, selected=None):
    """Unweighted least squares of explicit (x,y) pairs, only degree 1 or 2.

    selected is None or one exact bool per row, already resolved by the caller.
    missing='omit'/'raise' controls selected pairs containing None. All non-null
    values are validated, including excluded rows. Repeated x retain row weight;
    at least degree+1 distinct selected complete x values are required.
    """
    if type(degree) is not int or degree not in (1, 2):
        raise SeriesError("unsupported_degree")
    if missing not in ("omit", "raise"):
        raise SeriesError("invalid_missing_policy")
    points = tuple(_pairs(points, "points", code="invalid_pairs"))
    if selected is None:
        selected = (True,) * len(points)
    else:
        selected = tuple(_iterable(selected, "selected", code="invalid_iterable"))
        if len(selected) != len(points) or any(type(flag) is not bool for flag in selected):
            raise SeriesError("invalid_selection")
    complete = []
    excluded = omitted = 0
    for index, ((x, y), include) in enumerate(zip(points, selected)):
        try:
            x = None if x is None else _number(x)
            y = None if y is None else _number(y)
        except SeriesError as error:
            point_out(error, f"points[{index}]")
            raise
        if not include:
            excluded += 1
        elif x is None or y is None:
            if missing == "raise":
                raise SeriesError("incomplete_pair", f"incomplete_pair: points[{index}] has no "
                                  f"{'x' if x is None else 'y'}")
            omitted += 1
        else:
            complete.append((x, y))
    if len(complete) < degree + 1:
        raise SeriesError("insufficient_points", f"insufficient_points: degree {degree} needs {degree + 1} complete "
                          f"points, got {len(complete)} of {len(points)}: {omitted} without x or y and "
                          f"{excluded} not selected")
    xs = {x for x, _ in complete}
    if len(xs) < degree + 1:
        raise SeriesError("rank_deficient")
    center = (min(xs) + max(xs)) / 2
    scale = (max(xs) - min(xs)) / 2
    normalized = [((x - center) / scale, y) for x, y in complete]
    moments = [sum((z**k for z, _ in normalized), Fraction(0))
               for k in range(2*degree + 1)]
    matrix = [[moments[i+j] for j in range(degree+1)] for i in range(degree+1)]
    rhs = [sum((z**k*y for z, y in normalized), Fraction(0)) for k in range(degree+1)]
    coefficients = _solve(matrix, rhs)
    residual = sum(((y - _evaluate(coefficients, z))**2 for z, y in normalized), Fraction(0))
    return PolynomialFit(center, scale, coefficients, len(complete), excluded, omitted, residual)
