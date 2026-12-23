"""Exact predicates for bounded simple Cartesian polygons with disjoint holes."""

from fractions import Fraction
import math

from .subtract_aligned import GridError, _grid


def _number(value, unit):
    if type(value) not in (int, float):
        raise GridError('invalid_number', "point", value, 'a finite coordinate', unit=unit)
    try:
        value = float(value)
    except OverflowError:
        raise GridError('invalid_number', "point", value, 'a finite coordinate', unit=unit) from None
    if not math.isfinite(value):
        raise GridError('invalid_number', "point", value, 'a finite coordinate', unit=unit)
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


def _simple(ring, unit):
    if len(set(ring)) != len(ring):
        raise GridError('invalid_polygon', "ring", ring, 'distinct vertices', unit=unit)
    edges = _edges(ring)
    for i, (a, b) in enumerate(edges):
        c = ring[(i+2) % len(ring)]
        # Collinear forward vertices are allowed; retraced adjacent edges are not.
        if (_orient(a, b, c) == 0
                and (b[0]-a[0])*(c[0]-b[0]) + (b[1]-a[1])*(c[1]-b[1]) < 0):
            raise GridError('invalid_polygon', "ring", (a, b, c), 'no backtracking edges', unit=unit)
        for j in range(i+1, len(edges)):
            if j == i+1 or (i == 0 and j == len(edges)-1):
                continue
            if _intersects(a, b, *edges[j]):
                raise GridError(
                    'invalid_polygon', "ring", (a, b, edges[j]),
                    'a simple ring without crossing edges',
                    unit=unit,
                )
    if _area(ring) == 0:
        raise GridError('invalid_polygon', "ring", ring, 'a nonzero signed area', unit=unit)


def _polygon(polygon):
    if not isinstance(polygon, dict) or set(polygon) != {'rings', 'crs', 'coordinate_unit'}:
        raise GridError(
            'invalid_polygon', "polygon", polygon,
            'a polygon with rings, CRS and coordinate unit',
        )
    for key in ('crs', 'coordinate_unit'):
        label = polygon[key]
        if not isinstance(label, str) or not label or label.strip() != label:
            raise GridError('invalid_polygon', key, label, 'nonempty text without surrounding whitespace')
    rings = polygon['rings']
    if type(rings) is not list or not 1 <= len(rings) <= 9:
        raise GridError('invalid_polygon', "rings", rings, '1 to 9 rings, including the exterior')
    converted = []
    for ring in rings:
        if type(ring) is not list or not 4 <= len(ring) <= 65:
            raise GridError(
                'invalid_polygon', "ring", len(ring) if type(ring) is list else ring,
                '4 to 65 vertices including the closing vertex',
                unit="",
            )
        points = []
        for point in ring:
            if type(point) is not list or len(point) != 2:
                raise GridError(
                    'invalid_polygon', "point", point,
                    'exactly two coordinates',
                    unit=polygon["coordinate_unit"],
                )
            points.append(tuple(_number(value, polygon["coordinate_unit"]) for value in point))
        converted.append(points)
    if sum(len(ring)-1 for ring in converted) > 256:
        raise GridError(
            'invalid_polygon', "rings", sum(len(ring)-1 for ring in converted),
            'at most 256 edges',
        )
    for i, ring in enumerate(converted):
        if ring[0] != ring[-1]:
            raise GridError(
                'invalid_polygon', "ring", ring,
                'the same initial and final vertex',
                unit=polygon["coordinate_unit"],
            )
        converted[i] = ring[:-1]
        _simple(converted[i], polygon["coordinate_unit"])
    # No shared edges, crossings, touching rings, overlapping or nested holes.
    for i, ring in enumerate(converted):
        for other in converted[i+1:]:
            contact = next((((a, b), (c, d)) for a, b in _edges(ring)
                            for c, d in _edges(other) if _intersects(a, b, c, d)), None)
            if contact:
                raise GridError(
                    'invalid_polygon', "rings", contact,
                    'rings that do not touch or cross (these two edges do). Move a hole '
                    'strictly inside the exterior and apart from other holes; a hole that '
                    'must reach the boundary belongs in the exterior ring as a notch',
                    unit=polygon["coordinate_unit"],
                )
    for i, hole in enumerate(converted[1:], 1):
        if _location(hole[0], converted[0]) != 1:
            raise GridError(
                'invalid_polygon', "hole", hole,
                'strict containment by the exterior',
                unit=polygon["coordinate_unit"],
            )
        for other in converted[1:i]:
            if _location(hole[0], other) != -1 or _location(other[0], hole) != -1:
                raise GridError(
                    'invalid_polygon', "holes", (hole, other),
                    'disjoint, unnested holes',
                    unit=polygon["coordinate_unit"],
                )
    return converted


def polygon_area(polygon: dict) -> float:
    """Return outer area minus disjoint holes, in squared coordinate units.

    First ring is the exterior, subsequent rings are strictly interior holes;
    all must close explicitly. Orientation may be reversed. Predicates and area
    use exact rational arithmetic on binary64 inputs. Overflow and positive area
    rounding to zero are rejected. See specs/grid-polygon-mask-area.md.
    """
    rings = _polygon(polygon)
    unit = f"{polygon['coordinate_unit']}²"
    exact = _area(rings[0]) - sum(_area(hole) for hole in rings[1:])
    try:
        result = float(exact)
    except OverflowError:
        raise GridError('numeric_range', "area", exact, 'a finite representable area', unit=unit) from None
    if not math.isfinite(result):
        raise GridError('numeric_range', "area", result, 'a finite representable area', unit=unit)
    if result == 0:
        raise GridError('numeric_range', "area", exact, 'a positive representable area', unit=unit)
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
            raise GridError(
                key + "_mismatch", key, polygon[key],
                f'the same value as the grid ({result[key]!r})',
            )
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
