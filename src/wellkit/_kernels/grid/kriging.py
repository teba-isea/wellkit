"""Bounded ordinary kriging with explicit isotropic semivariograms."""

import math

from .subtract_aligned import GridError, _finite_result, _grid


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
            or type(source['samples']) is not list or len(source['samples']) > 256):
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


def _model(model):
    if not isinstance(model, dict):
        raise GridError('INVALID_MODEL')
    kind = model.get('kind')
    if kind == 'linear':
        fields = ('nugget', 'slope')
    elif kind == 'spherical':
        fields = ('nugget', 'partial_sill', 'range')
    else:
        raise GridError('INVALID_MODEL')
    if set(model) != {'kind', *fields}:
        raise GridError('INVALID_MODEL')
    result = {'kind': kind}
    for key in fields:
        result[key] = _number(model[key], 'INVALID_MODEL')
    if any(result[key] < 0 for key in fields):
        raise GridError('INVALID_MODEL')
    contribution = result['slope'] if kind == 'linear' else result['partial_sill']
    if (result['nugget'] == contribution == 0
            or (kind == 'spherical' and result['range'] == 0)):
        raise GridError('INVALID_MODEL')
    if kind == 'spherical':
        _finite_result(result['nugget'] + result['partial_sill'])
    return result


def _gamma(distance, model):
    if distance == 0:
        return 0.0
    if model['kind'] == 'linear':
        structure = _finite_result(model['slope'] * distance)
    else:
        ratio = min(distance / model['range'], 1.0) if distance < model['range'] else 1.0
        structure = model['partial_sill'] * (ratio * (1.5 - 0.5 * ratio * ratio))
    return _finite_result(model['nugget'] + structure)


def _sum(terms):
    try:
        return _finite_result(math.fsum(terms))
    except OverflowError:
        raise GridError('NON_FINITE_RESULT') from None


def _norm(matrix):
    return max(_sum(abs(value) for value in row) for row in matrix)


def _solve(matrix, rhs):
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
            if i != column:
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
    residual = max(abs(_sum(a*b for a,b in zip(row, solution)) - value)
                   for row, value in zip(matrix, rhs))
    bound = 1e-12 * (norm * max(map(abs, solution)) + max(map(abs, rhs)))
    if inverse_residual > 1e-9 or residual > bound:
        raise GridError('UNRELIABLE_SYSTEM')
    return solution


def _estimate(neighbors, model):
    n = len(neighbors)
    gamma = [[_gamma(_finite_result(math.hypot(px-qx, py-qy)), model)
              for _, qx, qy, _ in neighbors] for _, px, py, _ in neighbors]
    rhs = [_gamma(distance, model) for distance, _, _, _ in neighbors]
    scale = max(max(map(max, gamma)), max(rhs))
    if scale == 0:
        raise GridError('SINGULAR_SYSTEM')
    matrix = [[v/scale for v in row] + [1.0] for row in gamma]
    matrix.append([1.0]*n + [0.0])
    solution = _solve(matrix, [v/scale for v in rhs] + [1.0])
    weights = solution[:-1]
    if abs(_sum(weights) - 1.0) > 1e-12 or _sum(abs(w) for w in weights) > 1e6:
        raise GridError('UNRELIABLE_SYSTEM')
    value_scale = max(abs(point[3]) for point in neighbors) or 1.0
    value = _sum(w * (point[3]/value_scale) for w, point in zip(weights, neighbors))
    return _finite_result(value * value_scale)


def ordinary_kriging(source: dict, destination: dict, model: dict, *, radius=None,
                     min_neighbors=2, max_neighbors=12) -> dict:
    """Estimate values at grid centers in a shared projected Cartesian frame.

    At most 256 samples, 2..12 neighbors; radius inclusive, ties (distance,x,y).
    Duplicates are rejected. Exact samples preserve observed values including
    nugget. Insufficient neighbors yields None; numerical failures raise
    GridError. Returns estimates only, without uncertainty or model fitting.
    See specs/grid-ordinary-kriging.md for equations and numerical limits.
    """
    points = _samples(source)
    result = _grid(destination)
    model = _model(model)
    if radius is not None:
        radius = _number(radius, 'INVALID_OPTIONS')
    if ((radius is not None and radius < 0) or type(min_neighbors) is not int
            or type(max_neighbors) is not int or not 2 <= min_neighbors <= max_neighbors <= 12):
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
            values.append(None if len(neighbors) < min_neighbors else _estimate(neighbors, model))
    result['values'] = values
    return result
