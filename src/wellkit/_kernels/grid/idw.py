"""Inverse-distance interpolation in an already resolved Cartesian frame."""

import math

from .subtract_aligned import GridError, _finite_result, _grid


def _number(value, code):
    if type(value) not in (int, float):
        raise GridError(code)
    try:
        number = float(value)
    except OverflowError:
        raise GridError("NON_FINITE_INPUT") from None
    if not math.isfinite(number):
        raise GridError("NON_FINITE_INPUT")
    return number


def _samples(source):
    if (not isinstance(source, dict)
            or set(source) != {"samples", "crs", "coordinate_unit", "value_unit"}
            or type(source["samples"]) is not list):
        raise GridError("INVALID_SAMPLES")
    for key in ("crs", "coordinate_unit", "value_unit"):
        label = source[key]
        if not isinstance(label, str) or not label or label.strip() != label:
            raise GridError("INVALID_SAMPLES")
    points = []
    for sample in source["samples"]:
        if not isinstance(sample, dict) or set(sample) != {"x", "y", "value"}:
            raise GridError("INVALID_SAMPLES")
        points.append(tuple(_number(sample[key], "INVALID_SAMPLES")
                            for key in ("x", "y", "value")))
    seen = set()
    for x, y, _ in points:
        if (x, y) in seen:
            raise GridError("DUPLICATE_SAMPLE")
        seen.add((x, y))
    return points


def _weighted(neighbors, exponent):
    nearest = neighbors[0][0]
    weights = []
    for distance, _, _, _ in neighbors:
        ratio = nearest / distance
        # The logarithmic fallback retains relative weights for small powers
        # even when the distance ratio itself underflows to zero.
        log_ratio = (math.log(ratio) if ratio else
                     math.log(nearest) - math.log(distance))
        weights.append(math.exp(exponent * log_ratio))
    scale = max(abs(point[3]) for point in neighbors)
    if scale == 0:
        return 0.0
    total = math.fsum(weights)  # nearest weight is always 1
    value = math.fsum((point[3] / scale) * weight
                      for point, weight in zip(neighbors, weights)) / total
    return _finite_result(value * scale)


def interpolate_idw(source: dict, destination: dict, *, exponent=2.0,
                    radius=None, min_neighbors=1, max_neighbors=None) -> dict:
    """Interpolate finite samples at destination grid centers.

    Coordinates must already share a Cartesian frame and homogeneous units;
    this API does not interpret longitude/latitude or resolve projections.
    Radius is inclusive; None means unbounded. Ties sort by (distance, x, y).
    Duplicate coordinates are rejected globally. Exact samples override the
    minimum count. Insufficient support yields None, invalid data raises
    GridError. See specs/grid-idw.md for the full contract and error order.
    """
    points = _samples(source)
    result = _grid(destination)
    exponent = _number(exponent, "INVALID_OPTIONS")
    if radius is not None:
        radius = _number(radius, "INVALID_OPTIONS")
    if (exponent <= 0 or (radius is not None and radius < 0)
            or type(min_neighbors) is not int or min_neighbors < 1
            or (max_neighbors is not None and
                (type(max_neighbors) is not int or max_neighbors < min_neighbors))):
        raise GridError("INVALID_OPTIONS")
    for key in ("crs", "coordinate_unit", "value_unit"):
        if source[key] != result[key]:
            raise GridError(key.upper() + "_MISMATCH")
    values = []
    for y in result["y"]:
        for x in result["x"]:
            # Check all distances before exact-hit or support shortcuts.
            neighbors = [(_finite_result(math.hypot(sx - x, sy - y)), sx, sy, v)
                         for sx, sy, v in points]
            neighbors = sorted(point for point in neighbors
                               if radius is None or point[0] <= radius)
            if neighbors and neighbors[0][0] == 0:
                values.append(neighbors[0][3])
                continue
            neighbors = neighbors[:max_neighbors]
            values.append(None if len(neighbors) < min_neighbors else
                          _weighted(neighbors, exponent))
    result["values"] = values
    return result
