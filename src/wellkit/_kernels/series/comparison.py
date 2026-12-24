"""Explicit keyed comparisons and column reductions of resolved numeric series."""
from ..._validation import _iterable, _pairs, point_out, shown
from ._error import SeriesError, refused
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from fractions import Fraction
from math import isfinite

__all__ = ["PearsonResult", "Change", "pearson", "combine_columns",
           "observation_change"]


def _number(value):
    if value is None:
        return None
    if type(value) not in (int, float):
        raise refused("invalid_value", value, "a finite int or float")
    try:
        if not isfinite(float(value)):
            raise refused("invalid_value", value, "a finite int or float")
    except OverflowError as exc:
        raise refused("invalid_value", value, "a finite int or float") from exc
    return Fraction(value)


def _float(value):
    try:
        result = float(value)
    except OverflowError as exc:
        raise SeriesError("result_out_of_range") from exc
    if not isfinite(result):
        raise SeriesError("result_out_of_range")
    return result


def _keyed(rows, side):
    result = {}
    try:
        for key, value in _pairs(rows, "observations", code="invalid_pairs"):
            if (type(key) not in (str, int, date)
                    or (type(key) is str and not key.strip())):
                raise refused("invalid_key", key, "text, an int or a datetime.date")
            if key in result:
                raise SeriesError("duplicate_key", f"duplicate_key: {key} appears more than once")
            result[key] = _number(value)
    except SeriesError as error:
        point_out(error, f"{side}[{len(result)}]")
        raise
    return result


@dataclass(frozen=True)
class PearsonResult:
    keys: tuple
    coefficient: float | None
    status: str

    @property
    def count(self):
        return len(self.keys)


def pearson(left, right, *, min_pairs):
    """Pearson correlation by explicit unique keys, retaining complete pairs only.

    Input rows are (key, value). Keys may be exact str, int or datetime.date;
    null/unmatched rows are excluded, zero is measured. Output keys follow left.
    """
    if type(min_pairs) is not int or min_pairs < 2:
        raise SeriesError("invalid_min_pairs")
    left, right = _keyed(left, "left"), _keyed(right, "right")
    keys = tuple(k for k, v in left.items()
                 if v is not None and k in right and right[k] is not None)
    if len(keys) < min_pairs:
        return PearsonResult(keys, None, "insufficient_pairs")
    n = len(keys)
    xs, ys = [left[k] for k in keys], [right[k] for k in keys]
    mx, my = sum(xs) / n, sum(ys) / n
    xx = sum((x - mx) ** 2 for x in xs)
    yy = sum((y - my) ** 2 for y in ys)
    if xx == 0 or yy == 0:
        status = "constant_both" if xx == yy == 0 else (
            "constant_left" if xx == 0 else "constant_right")
        return PearsonResult(keys, None, status)
    xy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    squared = xy ** 2 / (xx * yy)
    with localcontext() as context:
        context.prec = 80
        coefficient = float((Decimal(squared.numerator) /
                             Decimal(squared.denominator)).sqrt())
    if xy < 0:
        coefficient = -coefficient
    return PearsonResult(keys, coefficient, "ok")


def combine_columns(rows, *, columns, operation, null_policy, min_points):
    """Sum/mean selected named columns independently in each supplied mapping.

    Every selected column must exist in every row. Extras are ignored. Columns
    are unique, ordered names; rows and returned values retain their input order.
    """
    if isinstance(columns, (str, bytes)):
        raise SeriesError("invalid_columns")
    columns = tuple(_iterable(columns, "columns", code="invalid_iterable"))
    if (not columns or any(type(c) is not str or not c.strip() for c in columns)
            or len(set(columns)) != len(columns)):
        raise SeriesError("invalid_columns")
    if operation not in ("sum", "mean"):
        raise SeriesError("invalid_operation")
    if null_policy not in ("omit", "propagate"):
        raise SeriesError("invalid_null_policy")
    if type(min_points) is not int or min_points < 1:
        raise SeriesError("invalid_min_points")
    result = []
    for row in _iterable(rows, "rows", code="invalid_iterable"):
        if not isinstance(row, Mapping):
            raise SeriesError("mapping_required", f"mapping_required: rows[{len(result)}] is {shown(row)}. "
                              "Expected a mapping of column names to values")
        if absent := [c for c in columns if c not in row]:
            raise SeriesError("missing_column", f"missing_column: rows[{len(result)}] has no {absent[0]!r}")
        values = []
        try:
            for column in columns:
                values.append(_number(row[column]))
        except SeriesError as error:
            point_out(error, f"rows[{len(result)}][{columns[len(values)]!r}]")
            raise
        valid = [v for v in values if v is not None]
        if len(valid) < min_points or (null_policy == "propagate" and None in values):
            result.append(None)
        else:
            value = sum(valid)
            result.append(_float(value if operation == "sum" else value / len(valid)))
    return tuple(result)


@dataclass(frozen=True)
class Change:
    absolute: float | None
    percentage: float | None
    status: str


def observation_change(*, base, current):
    """Signed current-base and 100*(current-base)/base, without an inferred pair.

    Negative bases use their signed denominator. Base zero yields a valid
    absolute difference and percentage=None, status='zero_base'.
    """
    base, current = _number(base), _number(current)
    if base is None or current is None:
        return Change(None, None, "missing")
    difference = current - base
    absolute = _float(difference)
    if base == 0:
        return Change(absolute, None, "zero_base")
    return Change(absolute, _float(100 * difference / base), "ok")
