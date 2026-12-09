"""Small local r² log(r) interpolant with affine side constraints."""

import math

from .subtract_aligned import GridError, _finite_result, _grid


_MAX_SAMPLES = 256
_MAX_NEIGHBORS = 12


def _number(value, code):
    if type(value) not in (int, float):
        raise GridError(code)
    try:
        value = float(value)
    except OverflowError:
        raise GridError('NON_FINITE_INPUT') from None
    if not math.isfinite(value):
        raise GridError('NON_FINITE_INPUT')
    return value


def _samples(source):
    if (not isinstance(source, dict)
            or set(source) != {'samples', 'crs', 'coordinate_unit', 'value_unit'}
            or type(source['samples']) is not list
            or len(source['samples']) > _MAX_SAMPLES):
        raise GridError('INVALID_SAMPLES')
    for key in ('crs', 'coordinate_unit', 'value_unit'):
        label = source[key]
        if not isinstance(label, str) or not label or label.strip() != label:
            raise GridError('INVALID_SAMPLES')
    points = []
    for sample in source['samples']:
        if not isinstance(sample, dict) or set(sample) != {'x', 'y', 'value'}:
            raise GridError('INVALID_SAMPLES')
        points.append(tuple(_number(sample[key], 'INVALID_SAMPLES')
                            for key in ('x', 'y', 'value')))
    if len({(x, y) for x, y, _ in points}) != len(points):
        raise GridError('DUPLICATE_SAMPLE')
    return points


def _sum(terms):
    try:
        return _finite_result(math.fsum(terms))
    except OverflowError:
        raise GridError('NON_FINITE_RESULT') from None


def _phi(x, y):
    radius = _finite_result(math.hypot(x, y))
    if radius == 0:
        return 0.0
    return _finite_result(_finite_result(radius * radius) * math.log(radius))


def _norm(matrix):
    return max(_sum(abs(value) for value in row) for row in matrix)


def _solve(matrix, rhs):
    """Partial-pivot elimination, explicit inverse, condition/residual gates."""
    n = len(rhs)
    norm = _norm(matrix)
    work = [row.copy() + [float(i == j) for j in range(n)] + [rhs[i]]
            for i, row in enumerate(matrix)]
    for column in range(n):
        pivot = max(range(column, n), key=lambda i: abs(work[i][column]))
        magnitude = abs(work[pivot][column])
        if magnitude == 0:
            raise GridError('SINGULAR_SYSTEM')
        if magnitude <= 1e-14 * norm:
            raise GridError('UNRELIABLE_SYSTEM')
        work[column], work[pivot] = work[pivot], work[column]
        divisor = work[column][column]
        work[column] = [_finite_result(v / divisor) for v in work[column]]
        for i in range(n):
            if i == column:
                continue
            factor = work[i][column]
            work[i] = [_finite_result(a - _finite_result(factor * b))
                       for a, b in zip(work[i], work[column])]
    inverse = [row[n:2*n] for row in work]
    solution = [row[-1] for row in work]
    if _finite_result(norm * _norm(inverse)) > 1e8:
        raise GridError('UNRELIABLE_SYSTEM')
    inverse_residual = max(_sum(abs(_sum(matrix[i][k] * inverse[k][j]
                                        for k in range(n)) - float(i == j))
                                for j in range(n)) for i in range(n))
    residual = max(abs(_sum(a * b for a, b in zip(row, solution)) - value)
                   for row, value in zip(matrix, rhs))
    bound = 1e-12 * (norm * max(map(abs, solution)) + max(map(abs, rhs)))
    if inverse_residual > 1e-9 or residual > bound:
        raise GridError('UNRELIABLE_SYSTEM')
    return solution


def _interpolate(points, x, y):
    ox, oy = min(p[1] for p in points), min(p[2] for p in points)
    scale = max(_finite_result(max(p[1] for p in points) - ox),
                _finite_result(max(p[2] for p in points) - oy))
    if scale == 0:
        raise GridError('SINGULAR_SYSTEM')
    xy = [((px - ox) / scale, (py - oy) / scale) for _, px, py, _ in points]
    qx = _finite_result(_finite_result(x - ox) / scale)
    qy = _finite_result(_finite_result(y - oy) / scale)
    n = len(points)
    matrix = [[_phi(px - sx, py - sy) for sx, sy in xy] + [1.0, px, py]
              for px, py in xy]
    matrix += [[1.0]*n + [0.0]*3,
               [px for px, _ in xy] + [0.0]*3,
               [py for _, py in xy] + [0.0]*3]
    value_scale = max(abs(p[3]) for p in points) or 1.0
    rhs = [p[3] / value_scale for p in points] + [0.0]*3
    coefficients = _solve(matrix, rhs)
    basis = [_phi(qx-px, qy-py) for px, py in xy] + [1.0, qx, qy]
    terms = [_finite_result(a*b) for a, b in zip(coefficients, basis)]
    value = _sum(terms)
    # Reject evaluation dominated by cancellation, even after a reliable solve.
    if _sum(abs(term) for term in terms) > 1e8 * max(1.0, abs(value)):
        raise GridError('UNRELIABLE_SYSTEM')
    return _finite_result(value * value_scale)


def interpolate_thin_plate(source: dict, destination: dict, *, radius=None,
                           max_neighbors=12) -> dict:
    """Local exact spline at grid centers in a shared Cartesian frame.

    At most 256 finite samples and 3..12 selected neighbors. Radius is inclusive;
    ties sort by (distance, x, y). Duplicates are rejected. Exact samples return
    their values; fewer than three neighbors yields None. Singular or unreliable
    non-exact systems raise GridError. No projection or smoothing is performed.
    See specs/grid-thin-plate.md for the numerical gates and scope limitations.
    """
    points = _samples(source)
    result = _grid(destination)
    if radius is not None:
        radius = _number(radius, 'INVALID_OPTIONS')
    if ((radius is not None and radius < 0) or type(max_neighbors) is not int
            or not 3 <= max_neighbors <= _MAX_NEIGHBORS):
        raise GridError('INVALID_OPTIONS')
    for key in ('crs', 'coordinate_unit', 'value_unit'):
        if source[key] != result[key]:
            raise GridError(key.upper() + '_MISMATCH')
    values = []
    for y in result['y']:
        for x in result['x']:
            neighbors = [(_finite_result(math.hypot(px-x, py-y)), px, py, value)
                         for px, py, value in points]
            neighbors = sorted(p for p in neighbors if radius is None or p[0] <= radius)
            if neighbors and neighbors[0][0] == 0:
                values.append(neighbors[0][3])
                continue
            neighbors = neighbors[:max_neighbors]
            values.append(None if len(neighbors) < 3 else _interpolate(neighbors, x, y))
    result['values'] = values
    return result
