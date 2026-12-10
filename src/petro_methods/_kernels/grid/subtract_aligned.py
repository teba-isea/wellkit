"""Independent implementation of the grid-subtract-aligned/v1 contract."""
from ..._errors import PetroMethodsError

import math

_FIELDS = {"shape", "x", "y", "crs", "coordinate_unit", "value_unit", "values"}


class GridError(PetroMethodsError):
    """A rejected operation; ``code`` is the stable contract error code."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def _number(value):
    if type(value) not in (int, float):
        raise GridError("INVALID_GRID")
    try:
        result = float(value)
    except OverflowError:
        raise GridError("NON_FINITE_INPUT") from None
    if not math.isfinite(result):
        raise GridError("NON_FINITE_INPUT")
    return result


def _finite_result(value):
    if not math.isfinite(value):
        raise GridError("NON_FINITE_RESULT")
    return value


def _axis(axis):
    if any(right <= left for left, right in zip(axis, axis[1:])):
        raise GridError("INVALID_GRID")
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
            raise GridError("INVALID_GRID")


def _grid(grid):
    if not isinstance(grid, dict) or set(grid) != _FIELDS:
        raise GridError("INVALID_GRID")
    shape = grid["shape"]
    if (type(shape) is not list or len(shape) != 2
            or any(type(n) is not int or n <= 0 for n in shape)):
        raise GridError("INVALID_GRID")
    ny, nx = shape
    for key, size in (("x", nx), ("y", ny), ("values", nx * ny)):
        if type(grid[key]) is not list or len(grid[key]) != size:
            raise GridError("INVALID_GRID")
    for key in ("crs", "coordinate_unit", "value_unit"):
        value = grid[key]
        if not isinstance(value, str) or not value or value.strip() != value:
            raise GridError("INVALID_GRID")
    result = {"shape": shape.copy()}
    for key in ("crs", "coordinate_unit", "value_unit"):
        result[key] = grid[key]
    # Validate every number before geometric arithmetic or null propagation.
    for key in ("x", "y", "values"):
        result[key] = [None if key == "values" and n is None else _number(n)
                       for n in grid[key]]
    _axis(result["x"])
    _axis(result["y"])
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
            raise GridError(key.upper() + "_MISMATCH")
    left["values"] = [None if x is None or y is None else _finite_result(x - y)
                      for x, y in zip(left["values"], right["values"])]
    return left
