"""Small local r² log(r) interpolant with affine side constraints."""

import math

from .subtract_aligned import GridError, _finite_result, _grid


_MAX_SAMPLES = 256
_MAX_NEIGHBORS = 12


def _number(value, field, unit=""):
    if type(value) not in (int, float):
        raise GridError("invalid_number", field, value, 'a finite real number', unit=unit)
    try:
        value = float(value)
    except OverflowError:
        raise GridError('invalid_number', field, value, 'a finite real number', unit=unit) from None
    if not math.isfinite(value):
        raise GridError('invalid_number', field, value, 'a finite real number', unit=unit)
    return value


def _samples(source):
    if (not isinstance(source, dict)
            or set(source) != {'samples', 'crs', 'coordinate_unit', 'value_unit'}
            or type(source['samples']) is not list):
        raise GridError('invalid_samples', "samples", source, 'at most 256 samples with CRS and units')
    if len(source['samples']) > _MAX_SAMPLES:
        raise GridError('invalid_samples', "samples", len(source['samples']), 'at most 256 samples')
    for key in ('crs', 'coordinate_unit', 'value_unit'):
        label = source[key]
        if not isinstance(label, str) or not label or label.strip() != label:
            raise GridError('invalid_samples', key, label, 'nonempty text without surrounding whitespace')
    points = []
    for sample in source['samples']:
        if not isinstance(sample, dict) or set(sample) != {'x', 'y', 'value'}:
            raise GridError('invalid_samples', "samples", sample, 'a sample with x, y and value')
        points.append(tuple(_number(sample[key], f"samples.{key}",
                                    source["value_unit" if key == "value" else "coordinate_unit"])
                            for key in ('x', 'y', 'value')))
    seen = set()
    for x, y, _ in points:
        if (x, y) in seen:
            raise GridError(
                'duplicate_sample', "samples", (x, y),
                'distinct coordinates',
                unit=source["coordinate_unit"],
            )
        seen.add((x, y))
    return points


def _sum(terms):
    try:
        return _finite_result(math.fsum(terms))
    except OverflowError:
        raise GridError('numeric_range', "values", terms, 'a finite sum') from None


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
            raise GridError('singular_system', "pivot", magnitude, 'greater than 0')
        if magnitude <= 1e-14 * norm:
            raise GridError('unreliable_system', "pivot", magnitude, f'greater than {1e-14 * norm!r}')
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
        raise GridError('unreliable_system', "condition_number", norm * _norm(inverse), 'at most 1e8')
    inverse_residual = max(_sum(abs(_sum(matrix[i][k] * inverse[k][j]
                                        for k in range(n)) - float(i == j))
                                for j in range(n)) for i in range(n))
    residual = max(abs(_sum(a * b for a, b in zip(row, solution)) - value)
                   for row, value in zip(matrix, rhs))
    bound = 1e-12 * (norm * max(map(abs, solution)) + max(map(abs, rhs)))
    if inverse_residual > 1e-9 or residual > bound:
        raise GridError(
            'unreliable_system', "residual", (inverse_residual,residual),
            f'inverse residual at most 1e-9 and solve residual at most {bound!r}',
        )
    return solution


def _interpolate(points, x, y, unit):
    ox, oy = min(p[1] for p in points), min(p[2] for p in points)
    scale = max(_finite_result(max(p[1] for p in points) - ox),
                _finite_result(max(p[2] for p in points) - oy))
    if scale == 0:
        raise GridError('singular_system', "scale", scale, 'greater than 0', unit=unit)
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
        raise GridError(
            'unreliable_system', "cancellation", _sum(abs(term) for term in terms),
            f'at most {1e8 * max(1.0, abs(value))!r}',
        )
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
        radius = _number(radius, "radius", source["coordinate_unit"])
    if radius is not None and radius < 0:
        raise GridError("invalid_options", "radius", radius, "at least 0",
                        unit=source["coordinate_unit"])
    if type(max_neighbors) not in (int, float) or (type(max_neighbors) is float and not math.isfinite(max_neighbors)):
        raise GridError('invalid_number', "max_neighbors", max_neighbors, 'a finite real number')
    if type(max_neighbors) is not int or not 3 <= max_neighbors <= _MAX_NEIGHBORS:
        raise GridError("invalid_options", "max_neighbors", max_neighbors,
                        f"an integer from 3 to {_MAX_NEIGHBORS}, inclusive")
    for key in ('crs', 'coordinate_unit', 'value_unit'):
        if source[key] != result[key]:
            raise GridError(
                key + "_mismatch", key, result[key],
                f'the same value as the samples ({source[key]!r})',
            )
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
            values.append(None if len(neighbors) < 3 else _interpolate(neighbors, x, y, source["coordinate_unit"]))
    result['values'] = values
    return result
