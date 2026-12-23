"""Bilinear sampling at explicit destination centers, without reprojection."""

from bisect import bisect_left
import math

from .subtract_aligned import GridError, _finite_result, _grid


def _bracket(axis, coordinate):
    if coordinate < axis[0] or coordinate > axis[-1]:
        return ()
    right = bisect_left(axis, coordinate)
    if axis[right] == coordinate:
        return ((right, 1.0),)
    left = right - 1
    span = _finite_result(axis[right] - axis[left])
    # Compute each weight from its own distance, avoiding 1 - rounded_weight.
    # Keep both neighbors even if a positive weight underflows to zero.
    return ((left, (axis[right] - coordinate) / span),
            (right, (coordinate - axis[left]) / span))


def _blend(terms):
    try:
        return _finite_result(math.fsum(value * weight for value, weight in terms))
    except OverflowError:
        raise GridError('numeric_range', "values", terms, 'a finite interpolated result') from None


def resample_bilinear(source: dict, destination: dict) -> dict:
    """Sample source values at destination centers; return a new full grid.

    Both arguments use the existing grid contract, including destination values
    (validated, then replaced). CRS and both unit labels must match literally.
    Outside the source center range yields None. Exact centers use only that
    cell; singleton axes support only their exact coordinate. A missing neighbor
    with mathematically positive weight yields None, even on weight underflow.
    See specs/grid-bilinear-resample.md for validation and binary64 policy.
    """
    source, result = _grid(source), _grid(destination)
    for key in ("crs", "coordinate_unit", "value_unit"):
        if source[key] != result[key]:
            raise GridError(
                key + "_mismatch", key, result[key],
                f'the same value as the source ({source[key]!r})',
            )
    columns = [_bracket(source["x"], x) for x in result["x"]]
    rows = [_bracket(source["y"], y) for y in result["y"]]
    nx = source["shape"][1]
    values = []
    for ys in rows:
        for xs in columns:
            if (not xs or not ys or any(
                    source["values"][j * nx + i] is None
                    for j, _ in ys for i, _ in xs)):
                values.append(None)
                continue
            # Separable bilinear blend avoids differences of opposite large
            # values and avoids premature underflow of tensor-product weights.
            values.append(_blend([
                (_blend([(source["values"][j * nx + i], wx)
                         for i, wx in xs]), wy) for j, wy in ys]))
    result["values"] = values
    return result
