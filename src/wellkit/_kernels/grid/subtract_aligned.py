"""Independent implementation of the grid-subtract-aligned/v1 contract."""
from ..._errors import _ValueRejection

import math

_FIELDS = {"shape", "x", "y", "crs", "coordinate_unit", "value_unit", "values"}


class GridError(_ValueRejection):
    """A rejected grid operation."""


def _number(value, field, unit=""):
    if type(value) not in (int, float):
        raise GridError('invalid_number', field, value, 'a finite real number', unit=unit)
    try:
        result = float(value)
    except OverflowError:
        raise GridError('invalid_number', field, value, 'a finite real number', unit=unit) from None
    if not math.isfinite(result):
        raise GridError('invalid_number', field, value, 'a finite real number', unit=unit)
    return result


def _finite_result(value, field="result", unit=""):
    if not math.isfinite(value):
        raise GridError('numeric_range', field, value, 'a finite result', unit=unit)
    return value


def _axis(axis, field, unit):
    if any(right <= left for left, right in zip(axis, axis[1:])):
        pair = next((a, b) for a, b in zip(axis, axis[1:]) if b <= a)
        raise GridError('invalid_grid', field, pair, 'strictly increasing centers', unit=unit)
    if len(axis) < 2:
        return
    _finite_result(axis[1] - axis[0])
    if len(axis) < 3:
        return
    # Endpoint spacing avoids amplifying the rounding of the first difference.
    step = _finite_result(axis[-1] - axis[0]) / (len(axis) - 1)
    for i, actual in enumerate(axis):
        expected = _finite_result(axis[0] + _finite_result(i * step))
        rounding = 2 * max(math.ulp(axis[0]), math.ulp(axis[-1]), math.ulp(expected))
        tolerance = min(step / 4, max(1e-12 * step, rounding))
        if abs(actual - expected) > tolerance:
            raise GridError(
                'invalid_grid', field, actual,
                f'within {tolerance!r} of center {expected!r}',
                unit=unit,
            )


def _grid(grid):
    if not isinstance(grid, dict) or set(grid) != _FIELDS:
        raise GridError('invalid_grid', "grid", grid, 'a grid with all required fields')
    shape = grid["shape"]
    if (type(shape) is not list or len(shape) != 2
            or any(type(n) is not int or n <= 0 for n in shape)):
        raise GridError('invalid_grid', "shape", shape, 'two positive integer sizes')
    ny, nx = shape
    for key, size in (("x", nx), ("y", ny), ("values", nx * ny)):
        if type(grid[key]) is not list or len(grid[key]) != size:
            given = len(grid[key]) if type(grid[key]) is list else grid[key]
            raise GridError('invalid_grid', key, given, f'exactly {size} entries')
    for key in ("crs", "coordinate_unit", "value_unit"):
        value = grid[key]
        if not isinstance(value, str) or not value or value.strip() != value:
            raise GridError('invalid_grid', key, value, 'nonempty text without surrounding whitespace')
    result = {"shape": shape.copy()}
    for key in ("crs", "coordinate_unit", "value_unit"):
        result[key] = grid[key]
    # Validate every number before geometric arithmetic or null propagation.
    for key in ("x", "y", "values"):
        result[key] = [None if key == "values" and n is None else _number(n, key, grid["value_unit" if key == "values" else "coordinate_unit"])
                       for n in grid[key]]
    _axis(result["x"], "x", grid["coordinate_unit"])
    _axis(result["y"], "y", grid["coordinate_unit"])
    return result


def subtract_aligned(a: dict, b: dict) -> dict:
    """Return a new grid containing ``a - b``, or raise :class:`GridError`.

    Inputs are JSON-shaped dictionaries, with list axes and row-major values.
    Numbers are interpreted as binary64; only None denotes a missing value.
    No resampling, metadata normalization, or coordinate tolerance is applied
    between operands. See specs/grid-subtract-aligned.md for validation order.
    """
    left, right = _grid(a), _grid(b)
    for key in ("shape", "crs", "coordinate_unit", "value_unit", "x", "y"):
        if left[key] != right[key]:
            raise GridError(
                key + "_mismatch", key, right[key],
                f'the same value as the left grid ({left[key]!r})',
            )
    left["values"] = [None if x is None or y is None else _finite_result(x - y)
                      for x, y in zip(left["values"], right["values"])]
    return left
