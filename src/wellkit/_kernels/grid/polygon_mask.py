"""Exact predicates for bounded simple Cartesian polygons with disjoint holes."""

from fractions import Fraction
import math

from .subtract_aligned import GridError, _grid


def _number(value):
    if type(value) not in (int, float):
        raise GridError('INVALID_POLYGON')
    try:
        value = float(value)
    except OverflowError:
        raise GridError('NON_FINITE_INPUT') from None
    if not math.isfinite(value):
        raise GridError('NON_FINITE_INPUT')
    return Fraction.from_float(value)


def _orient(a, b, c):
    return (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])


def _on_segment(p, a, b):
    return (_orient(a, b, p) == 0
            and min(a[0], b[0]) <= p[0] <= max(a[0], b[0])
            and min(a[1], b[1]) <= p[1] <= max(a[1], b[1]))


def _intersects(a, b, c, d):
    if (_on_segment(a, c, d) or _on_segment(b, c, d)
            or _on_segment(c, a, b) or _on_segment(d, a, b)):
        return True
    return _orient(a, b, c)*_orient(a, b, d) < 0 and _orient(c, d, a)*_orient(c, d, b) < 0


def _edges(ring):
    return list(zip(ring, ring[1:] + ring[:1]))


def _location(point, ring):
    """-1 outside, 0 boundary, 1 inside; half-open ray crossings."""
    inside = False
    for a, b in _edges(ring):
        if _on_segment(point, a, b):
            return 0
        if (a[1] > point[1]) != (b[1] > point[1]):
            if (_orient(a, b, point) > 0) == (b[1] > a[1]):
                inside = not inside
    return 1 if inside else -1


def _area(ring):
    origin = ring[0]
    return abs(sum(_orient(origin, a, b) for a, b in _edges(ring))) / 2


def _simple(ring):
    if len(set(ring)) != len(ring):
        raise GridError('INVALID_POLYGON')
    edges = _edges(ring)
    for i, (a, b) in enumerate(edges):
        c = ring[(i+2) % len(ring)]
        # Collinear forward vertices are allowed; retraced adjacent edges are not.
        if (_orient(a, b, c) == 0
                and (b[0]-a[0])*(c[0]-b[0]) + (b[1]-a[1])*(c[1]-b[1]) < 0):
            raise GridError('INVALID_POLYGON')
        for j in range(i+1, len(edges)):
            if j == i+1 or (i == 0 and j == len(edges)-1):
                continue
            if _intersects(a, b, *edges[j]):
                raise GridError('INVALID_POLYGON')
    if _area(ring) == 0:
        raise GridError('INVALID_POLYGON')


def _polygon(polygon):
    if not isinstance(polygon, dict) or set(polygon) != {'rings', 'crs', 'coordinate_unit'}:
        raise GridError('INVALID_POLYGON')
    for key in ('crs', 'coordinate_unit'):
        label = polygon[key]
        if not isinstance(label, str) or not label or label.strip() != label:
            raise GridError('INVALID_POLYGON')
    rings = polygon['rings']
    if type(rings) is not list or not 1 <= len(rings) <= 9:
        raise GridError('INVALID_POLYGON')
    converted = []
    for ring in rings:
        if type(ring) is not list or not 4 <= len(ring) <= 65:
            raise GridError('INVALID_POLYGON')
        points = []
        for point in ring:
            if type(point) is not list or len(point) != 2:
                raise GridError('INVALID_POLYGON')
            points.append(tuple(_number(value) for value in point))
        converted.append(points)
    if sum(len(ring)-1 for ring in converted) > 256:
        raise GridError('INVALID_POLYGON')
    for i, ring in enumerate(converted):
        if ring[0] != ring[-1]:
            raise GridError('INVALID_POLYGON')
        converted[i] = ring[:-1]
        _simple(converted[i])
    # No shared edges, crossings, touching rings, overlapping or nested holes.
    for i, ring in enumerate(converted):
        for other in converted[i+1:]:
            if any(_intersects(a, b, c, d) for a, b in _edges(ring)
                   for c, d in _edges(other)):
                raise GridError('INVALID_POLYGON')
    for i, hole in enumerate(converted[1:], 1):
        if _location(hole[0], converted[0]) != 1:
            raise GridError('INVALID_POLYGON')
        for other in converted[1:i]:
            if _location(hole[0], other) != -1 or _location(other[0], hole) != -1:
                raise GridError('INVALID_POLYGON')
    return converted


def polygon_area(polygon: dict) -> float:
    """Return outer area minus disjoint holes, in squared coordinate units.

    First ring is the exterior, subsequent rings are strictly interior holes;
    all must close explicitly. Orientation may be reversed. Predicates and area
    use exact rational arithmetic on binary64 inputs. Overflow and positive area
    rounding to zero are rejected. See specs/grid-polygon-mask-area.md.
    """
    rings = _polygon(polygon)
    exact = _area(rings[0]) - sum(_area(hole) for hole in rings[1:])
    try:
        result = float(exact)
    except OverflowError:
        raise GridError('NON_FINITE_RESULT') from None
    if not math.isfinite(result):
        raise GridError('NON_FINITE_RESULT')
    if result == 0:
        raise GridError('UNREPRESENTABLE_AREA')
    return result


def mask_polygon(grid: dict, polygon: dict) -> dict:
    """Keep values at centers in the exterior including its boundary.

    Hole interiors and hole boundaries are excluded. Only excluded centers are
    set to None; existing None and zero are preserved. Cartesian coordinates must
    already share CRS and homogeneous units. No fractional raster coverage.
    """
    result = _grid(grid)
    rings = _polygon(polygon)
    for key in ('crs', 'coordinate_unit'):
        if result[key] != polygon[key]:
            raise GridError(key.upper() + '_MISMATCH')
    values = []
    nx = result['shape'][1]
    for j, y in enumerate(result['y']):
        for i, x in enumerate(result['x']):
            point = (Fraction.from_float(x), Fraction.from_float(y))
            keep = (_location(point, rings[0]) >= 0
                    and all(_location(point, hole) == -1 for hole in rings[1:]))
            values.append(result['values'][j*nx+i] if keep else None)
    result['values'] = values
    return result
