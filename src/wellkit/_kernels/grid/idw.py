"""Inverse-distance interpolation in an already resolved Cartesian frame."""

import math

from .subtract_aligned import GridError, _finite_result, _grid


def _number(value, field, unit=""):
    if type(value) not in (int, float):
        raise GridError("invalid_number", field, value, 'a finite real number', unit=unit)
    try:
        number = float(value)
    except OverflowError:
        raise GridError('invalid_number', field, value, 'a finite real number', unit=unit) from None
    if not math.isfinite(number):
        raise GridError('invalid_number', field, value, 'a finite real number', unit=unit)
    return number


def _samples(source):
    if (not isinstance(source, dict)
            or set(source) != {"samples", "crs", "coordinate_unit", "value_unit"}
            or type(source["samples"]) is not list):
        raise GridError('invalid_samples', "samples", source, 'a valid sample collection')
    for key in ("crs", "coordinate_unit", "value_unit"):
        label = source[key]
        if not isinstance(label, str) or not label or label.strip() != label:
            raise GridError('invalid_samples', key, label, 'nonempty text without surrounding whitespace')
    points = []
    for sample in source["samples"]:
        if not isinstance(sample, dict) or set(sample) != {"x", "y", "value"}:
            raise GridError('invalid_samples', "samples", sample, 'a sample with x, y and value')
        points.append(tuple(_number(sample[key], f"samples.{key}",
                                    source["value_unit" if key == "value" else "coordinate_unit"])
                            for key in ("x", "y", "value")))
    seen = set()
    for x, y, _ in points:
        if (x, y) in seen:
            raise GridError(
                'duplicate_sample', "samples", points,
                'distinct coordinates',
                unit=source["coordinate_unit"],
            )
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
    exponent = _number(exponent, "power")
    if radius is not None:
        radius = _number(radius, "radius", source["coordinate_unit"])
    if exponent <= 0:
        raise GridError("invalid_options", "power", exponent, "greater than 0")
    if radius is not None and radius < 0:
        raise GridError("invalid_options", "radius", radius, "at least 0",
                        unit=source["coordinate_unit"])
    for name, count in (("min_neighbors", min_neighbors), ("max_neighbors", 1 if max_neighbors is None else max_neighbors)):
        if type(count) not in (int, float) or (type(count) is float and not math.isfinite(count)):
            raise GridError('invalid_number', name, count, 'a finite real number')
    if type(min_neighbors) is not int or min_neighbors < 1:
        raise GridError("invalid_options", "min_neighbors", min_neighbors, "an integer at least 1")
    if max_neighbors is not None and (type(max_neighbors) is not int or max_neighbors < min_neighbors):
        raise GridError("invalid_options", "max_neighbors", max_neighbors,
                        f"None or an integer at least {min_neighbors}")
    for key in ("crs", "coordinate_unit", "value_unit"):
        if source[key] != result[key]:
            raise GridError(
                key + "_mismatch", key, result[key],
                f'the same value as the samples ({source[key]!r})',
            )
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
