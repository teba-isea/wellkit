"""Convex hull of scattered samples with exact predicates."""

import math
from fractions import Fraction

from .idw import _samples
from .polygon_mask import _orient
from .subtract_aligned import GridError

_MAX_VERTICES = 64  # the ring limit of polygon_mask


def _chain(points):
    chain = []
    for point in points:
        while len(chain) > 1 and _orient(chain[-2], chain[-1], point) <= 0:
            chain.pop()
        chain.append(point)
    return chain


def _in_line(points):
    """Whether every point is within coordinate rounding of the line through the two extremes."""
    spans = [max(p[axis] for p in points) - min(p[axis] for p in points) for axis in (0, 1)]
    axis = 0 if spans[0] >= spans[1] else 1
    a = min(points, key=lambda p: p[axis])
    b = max(points, key=lambda p: p[axis])
    ulp = Fraction(math.ulp(max(abs(float(value)) for point in points for value in point)))
    bound = 2 * ulp * (abs(b[0] - a[0]) + abs(b[1] - a[1]))
    return all(abs(_orient(a, b, point)) <= bound for point in points)


def convex_hull(source: dict) -> dict:
    """Return the convex hull of the sample coordinates as a one-ring polygon.

    Vertices are sample coordinates, counterclockwise from the smallest (x, y),
    without collinear vertices. See specs/grid-convex-hull.md.
    """
    points = sorted((Fraction(x), Fraction(y)) for x, y, _ in _samples(source))
    unit = source["coordinate_unit"]
    if len(points) < 3:
        raise GridError("insufficient_points", "samples", len(points), "at least 3 samples")
    if _in_line(points):
        raise GridError("collinear_samples", "samples",
                        tuple(tuple(map(float, p)) for p in (points[0], points[-1])),
                        "at least 3 samples that are not in a line (these are its ends)", unit=unit)
    ring = _chain(points)[:-1] + _chain(points[::-1])[:-1]
    if len(ring) > _MAX_VERTICES:
        raise GridError("output_limit", "vertices", len(ring),
                        f"at most {_MAX_VERTICES} hull vertices, the limit of a Polygon ring")
    return {"rings": [[[float(x), float(y)] for x, y in ring + ring[:1]]],
            "crs": source["crs"], "coordinate_unit": unit}
