"""Exact cell-polygon coverage and piecewise-constant planar integration."""

from fractions import Fraction
import math

from .polygon_mask import _area, _orient, _polygon
from ..._errors import _number_text
from .subtract_aligned import GridError, _grid
from ..._validation import _each


def _edges(values, centers, field, unit):
    if type(values) is not list or len(values) != len(centers)+1:
        raise GridError('invalid_edges', field, values, f'exactly {len(centers)+1} cell edges', unit=unit)

    def coordinate(value):
        if type(value) not in (int, float):
            raise GridError('invalid_number', field, value, 'a finite coordinate', unit=unit)
        try:
            value = float(value)
        except OverflowError:
            raise GridError('invalid_number', field, value, 'a finite coordinate', unit=unit) from None
        if not math.isfinite(value):
            raise GridError('invalid_number', field, value, 'a finite coordinate', unit=unit)
        return Fraction.from_float(value)

    converted = list(_each(values, field, coordinate))
    if any(b <= a for a, b in zip(converted, converted[1:])):
        pair = next((a, b) for a, b in zip(converted, converted[1:]) if b <= a)
        raise GridError('invalid_edges', field, pair, 'strictly increasing edges', unit=unit)
    # Regularity envelope admits binary64 rounding, but explicit boundaries
    # remain authoritative; no inferred or snapped edges are used in clipping.
    step = (converted[-1]-converted[0]) / len(centers)
    for i, actual in enumerate(converted):
        expected = converted[0] + i*step
        ulp = max(Fraction.from_float(math.ulp(float(v)))
                  for v in (converted[0], converted[-1], expected))
        tolerance = min(step/4, max(step/10**12, 2*ulp))
        if abs(actual-expected) > tolerance:
            raise GridError(
                'invalid_edges', field, actual,
                f'within {_number_text(tolerance)} of edge {_number_text(expected)}',
                unit=unit,
            )
    for center, lo, hi in zip(centers, converted, converted[1:]):
        if not lo < Fraction.from_float(center) < hi or float((lo+hi)/2) != center:
            raise GridError(
                'invalid_edges', field, (lo, hi),
                f'edges with cell center {center!r} strictly inside at the rounded midpoint',
                unit=unit,
            )
    return converted


def _triangulate(ring):
    points = ring.copy()
    # Remove only forward collinear vertices, already validated by _polygon.
    while len(points) > 3:
        flat = next((i for i in range(len(points))
                     if _orient(points[i-1], points[i], points[(i+1) % len(points)]) == 0), None)
        if flat is None:
            break
        points.pop(flat)
    signed = sum(_orient(points[0], a, b) for a, b in zip(points, points[1:]+points[:1]))
    if signed < 0:
        points.reverse()
    triangles = []
    while len(points) > 3:
        flat = next((i for i in range(len(points))
                     if _orient(points[i-1], points[i], points[(i+1) % len(points)]) == 0), None)
        if flat is not None:
            points.pop(flat)
            continue
        for i in range(len(points)):
            a, b, c = points[i-1], points[i], points[(i+1) % len(points)]
            if _orient(a, b, c) <= 0:
                continue
            if any(_orient(a,b,p) >= 0 and _orient(b,c,p) >= 0 and _orient(c,a,p) >= 0
                   for j, p in enumerate(points) if j not in (i, (i-1) % len(points), (i+1) % len(points))):
                continue
            triangles.append([a,b,c])
            points.pop(i)
            break
        else:
            raise GridError('triangulation_failed', "ring", ring, 'a triangulable ring')
    triangles.append(points)
    if sum(_area(triangle) for triangle in triangles) != _area(ring):
        raise GridError('triangulation_failed', "ring", ring, 'triangles covering exactly the ring area')
    return triangles


def _clip(points, axis, boundary, greater):
    if not points:
        return []
    result = []
    start = points[-1]
    inside_start = start[axis] >= boundary if greater else start[axis] <= boundary
    for end in points:
        inside_end = end[axis] >= boundary if greater else end[axis] <= boundary
        if inside_start != inside_end:
            t = (boundary-start[axis]) / (end[axis]-start[axis])
            result.append(tuple(start[k] + t*(end[k]-start[k]) for k in (0,1)))
        if inside_end:
            result.append(end)
        start, inside_start = end, inside_end
    return result


def _cell_area(triangles, xlo, xhi, ylo, yhi):
    result = Fraction(0)
    for triangle in triangles:
        if (max(p[0] for p in triangle) <= xlo or min(p[0] for p in triangle) >= xhi
                or max(p[1] for p in triangle) <= ylo or min(p[1] for p in triangle) >= yhi):
            continue
        points = triangle
        for axis, boundary, greater in ((0,xlo,True),(0,xhi,False),(1,ylo,True),(1,yhi,False)):
            points = _clip(points, axis, boundary, greater)
        if len(points) >= 3:
            result += _area(points)
    return result


def _output(value, field, unit):
    try:
        result = float(value)
    except OverflowError:
        raise GridError('numeric_range', field, value, 'a finite representable result', unit=unit) from None
    if not math.isfinite(result):
        raise GridError('numeric_range', field, result, 'a finite representable result', unit=unit)
    if value != 0 and result == 0:
        raise GridError(
            'numeric_range', field, value,
            'a nonzero result representable as a float',
            unit=unit,
        )
    return result


def coverage_integral(grid: dict, polygon: dict, *, x_edges: list, y_edges: list) -> dict:
    """Return valid covered area and integral, using explicit cell boundaries.

    Surface is constant per cell. Zero contributes coverage; None does not.
    At most 1024 cells; polygon domain is inherited unchanged from polygon_mask.
    Exact rational clipping of triangles handles disconnected intersections of
    concave polygons with a cell. No center-mask approximation or geodetic GIS.
    With no valid positive-area overlap: covered_area=0, integral=None and
    has_coverage=False. See specs/grid-coverage-integral.md for units and limits.
    """
    grid = _grid(grid)
    if len(grid['values']) > 1024:
        raise GridError('unsupported_size', "values", len(grid['values']), 'at most 1024 cells')
    rings = _polygon(polygon)
    for key in ('crs', 'coordinate_unit'):
        if grid[key] != polygon[key]:
            raise GridError(
                key + "_mismatch", key, polygon[key],
                f'the same value as the grid ({grid[key]!r})',
            )
    unit = grid["coordinate_unit"]
    xs = _edges(x_edges, grid["x"], "x_edges", unit)
    ys = _edges(y_edges, grid["y"], "y_edges", unit)
    triangulated = [_triangulate(ring) for ring in rings]
    covered, integral = Fraction(0), Fraction(0)
    nx = grid['shape'][1]
    for j, (ylo, yhi) in enumerate(zip(ys, ys[1:])):
        for i, (xlo, xhi) in enumerate(zip(xs, xs[1:])):
            area = (_cell_area(triangulated[0], xlo,xhi,ylo,yhi)
                    - sum(_cell_area(hole, xlo,xhi,ylo,yhi) for hole in triangulated[1:]))
            if not 0 <= area <= (xhi-xlo)*(yhi-ylo):
                raise GridError(
                    'triangulation_failed', "covered_area", area,
                    f'from 0 to {_number_text((xhi-xlo)*(yhi-ylo))}, inclusive',
                    unit=f"{grid['coordinate_unit']}²",
                )
            value = grid['values'][j*nx+i]
            if value is not None:
                covered += area
                integral += area * Fraction.from_float(value)
    area_unit = f"{unit}²"
    uncovered = _area(rings[0]) - sum(_area(hole) for hole in rings[1:]) - covered
    return dict(covered_area=_output(covered, "covered_area", area_unit),
                uncovered_area=_output(uncovered, "uncovered_area", area_unit),
                integral=_output(integral, "integral", f"{grid['value_unit']}·{area_unit}") if covered else None,
                has_coverage=bool(covered), crs=grid['crs'],
                area_unit=dict(coordinate_unit=grid['coordinate_unit'], power=2),
                integral_unit=dict(value_unit=grid['value_unit'],
                                   coordinate_unit=grid['coordinate_unit'], coordinate_power=2))
