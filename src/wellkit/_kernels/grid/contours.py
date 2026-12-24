"""Marching Squares on explicit Cartesian sample centers, without hole filling."""
from dataclasses import dataclass
from fractions import Fraction
from math import isfinite, isnan

from .subtract_aligned import GridError
from ..._validation import _each


def _number(value, field, unit):
    if type(value) not in (int, float):
        raise GridError("invalid_number", field, value, 'a finite real number', unit=unit)
    try:
        value = float(value)
    except OverflowError as exc:
        raise GridError("invalid_number", field, value, 'a finite real number', unit=unit) from exc
    if not isfinite(value):
        raise GridError("invalid_number", field, value, 'a finite real number', unit=unit)
    return value


def _axis(values, field, unit):
    axis = tuple(_number(v, field, unit) for v in values)
    if len(axis) < 2 or any(a >= b for a, b in zip(axis, axis[1:])):
        raise GridError('invalid_axis', field, axis, 'at least 2 strictly increasing centers', unit=unit)
    return axis


@dataclass(frozen=True)
class ContourLine:
    level: float
    points: tuple[tuple[float, float], ...]
    closed: bool


def _canonical(points, closed):
    clean = []
    for point in points:
        if not clean or point != clean[-1]:
            clean.append(point)
    if closed:
        if len(clean) > 1 and clean[0] == clean[-1]:
            clean.pop()
        if len(set(clean)) < 3:
            return None
        smallest = min(clean)
        choices = []
        for sequence in (clean, list(reversed(clean))):
            for index, point in enumerate(sequence):
                if point == smallest:
                    rotated = tuple(sequence[index:] + sequence[:index])
                    choices.append(rotated)
        canonical = min(choices)
        return canonical + canonical[:1]
    if len(clean) < 2:
        return None
    points = tuple(clean)
    return min(points, tuple(reversed(points)))


def _lines(values, x, y, level, saddle):
    graph, positions = {}, {}

    def crossing(key, a, b):
        if key in positions:
            return key
        ja, ia = a
        jb, ib = b
        va, vb = values[ja][ia], values[jb][ib]
        if va == level:
            point = (x[ia], y[ja])
        elif vb == level:
            point = (x[ib], y[jb])
        else:
            weight = (Fraction(level) - Fraction(va)) / (Fraction(vb) - Fraction(va))
            point = tuple(float((1 - weight) * Fraction(left) + weight * Fraction(right))
                          for left, right in ((x[ia], x[ib]), (y[ja], y[jb])))
            if point in ((x[ia], y[ja]), (x[ib], y[jb])):
                raise GridError(
                    'coordinate_resolution', "point", point,
                    'a representable interior intersection',
                )
        positions[key] = point
        return key

    for j in range(len(y) - 1):
        for i in range(len(x) - 1):
            corners = ((j, i), (j, i + 1), (j + 1, i + 1), (j + 1, i))
            samples = [values[r][c] for r, c in corners]
            if None in samples:
                continue
            high = [v >= level for v in samples]
            keys = (("h", j, i), ("v", j, i + 1), ("h", j + 1, i), ("v", j, i))
            edges = {}
            for edge in range(4):
                other = (edge + 1) % 4
                if high[edge] != high[other]:
                    # Canonical edge direction gives one numerical position shared by cells.
                    a, b = sorted((corners[edge], corners[other]))
                    edges[edge] = crossing(keys[edge], a, b)
            if len(edges) == 2:
                pairs = [tuple(edges.values())]
            elif len(edges) == 4:
                # Connect high regions by isolating each low corner, or vice versa.
                isolate_high = saddle == "low"
                pairs = [(edges[(corner - 1) % 4], edges[corner])
                         for corner in range(4) if high[corner] == isolate_high]
            else:
                continue
            for a, b in pairs:
                graph.setdefault(a, set()).add(b)
                graph.setdefault(b, set()).add(a)
    # Nodes are grid edges, not rounded coordinates. Equal-level vertices can
    # coincide geometrically while retaining distinct topological connections.
    visited = set()
    output = []
    starts = sorted(graph, key=lambda node: (len(graph[node]) != 1, node))
    for start in starts:
        if start in visited:
            continue
        path = [start]
        visited.add(start)
        previous, current = None, start
        closed = False
        while True:
            following = sorted(graph[current] - ({previous} if previous is not None else set()))
            if not following:
                break
            nxt = following[0]
            path.append(nxt)
            if nxt == start:
                closed = True
                break
            if nxt in visited:
                raise GridError(
                    'topology_error', "contour", nxt,
                    'a vertex that does not repeat in the same path',
                )
            visited.add(nxt)
            previous, current = current, nxt
        points = _canonical([positions[node] for node in path], closed)
        if points is not None:
            output.append(ContourLine(level, points, closed))
    return sorted(output, key=lambda line: (line.points, line.closed))


def contours(values, *, x, y, levels, saddle="high", coordinate_unit="", value_unit="") -> tuple[ContourLine, ...]:
    """Trace levels between adjacent sample centers; x/y increase strictly.

    Rows run along increasing y, columns along increasing x. None/NaN invalidate
    all incident cells. Equality is high; flat equal edges have no crossing.
    Saddle policy selects diagonal connectivity of high or low samples. Rings
    close only by returning to the same grid-edge node, never by proximity.
    """
    if saddle not in ("high", "low"):
        raise GridError('invalid_saddle', "saddle", saddle, 'high or low')
    x, y = _axis(x, "x", coordinate_unit), _axis(y, "y", coordinate_unit)
    grid = []
    for row in values:
        parsed = []
        for value in row:
            if value is None or (type(value) is float and isnan(value)):
                parsed.append(None)
            else:
                parsed.append(_number(value, "values", value_unit))
        if len(parsed) != len(x):
            raise GridError('invalid_shape', "values", len(parsed), f'exactly {len(x)} values per row')
        grid.append(tuple(parsed))
    if len(grid) != len(y):
        raise GridError('invalid_shape', "values", len(grid), f'exactly {len(y)} rows')
    levels = _each(levels, 'levels', lambda v: _number(v, 'levels', value_unit))
    if len(set(levels)) != len(levels):
        raise GridError('duplicate_level', "levels", levels, 'distinct levels', unit=value_unit)
    return tuple(line for level in sorted(levels)
                 for line in _lines(grid, x, y, level, saddle))
