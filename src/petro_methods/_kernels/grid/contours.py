"""Marching Squares on explicit Cartesian sample centers, without hole filling."""
from ..._errors import PetroMethodsError
from dataclasses import dataclass
from fractions import Fraction
from math import isfinite, isnan


def _number(value, code):
    if type(value) not in (int, float):
        raise PetroMethodsError(code)
    try:
        value = float(value)
    except OverflowError as exc:
        raise PetroMethodsError(code) from exc
    if not isfinite(value):
        raise PetroMethodsError(code)
    return value


def _axis(values):
    axis = tuple(_number(v, "invalid_axis") for v in values)
    if len(axis) < 2 or any(a >= b for a, b in zip(axis, axis[1:])):
        raise PetroMethodsError("invalid_axis")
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
                raise PetroMethodsError("coordinate_resolution")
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
                raise PetroMethodsError("topology_error")
            visited.add(nxt)
            previous, current = current, nxt
        points = _canonical([positions[node] for node in path], closed)
        if points is not None:
            output.append(ContourLine(level, points, closed))
    return sorted(output, key=lambda line: (line.points, line.closed))


def contours(values, *, x, y, levels, saddle="high") -> tuple[ContourLine, ...]:
    """Trace levels between adjacent sample centers; x/y increase strictly.

    Rows run along increasing y, columns along increasing x. None/NaN invalidate
    all incident cells. Equality is high; flat equal edges have no crossing.
    Saddle policy selects diagonal connectivity of high or low samples. Rings
    close only by returning to the same grid-edge node, never by proximity.
    """
    if saddle not in ("high", "low"):
        raise PetroMethodsError("invalid_saddle")
    x, y = _axis(x), _axis(y)
    grid = []
    for row in values:
        parsed = []
        for value in row:
            if value is None or (type(value) is float and isnan(value)):
                parsed.append(None)
            else:
                parsed.append(_number(value, "invalid_value"))
        if len(parsed) != len(x):
            raise PetroMethodsError("invalid_shape")
        grid.append(tuple(parsed))
    if len(grid) != len(y):
        raise PetroMethodsError("invalid_shape")
    levels = tuple(_number(v, "invalid_level") for v in levels)
    if len(set(levels)) != len(levels):
        raise PetroMethodsError("duplicate_level")
    return tuple(line for level in sorted(levels)
                 for line in _lines(grid, x, y, level, saddle))
