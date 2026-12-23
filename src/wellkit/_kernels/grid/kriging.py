"""Bounded ordinary kriging with explicit isotropic semivariograms."""

import math

from .subtract_aligned import GridError, _finite_result, _grid

_RESIDUAL = 1e-12  # accepted solve residual, relative to the system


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
    if len(source['samples']) > 256:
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


def _model(model, coordinate_unit="", value_unit=""):
    square = f"{value_unit}²"
    units = {"nugget": square, "partial_sill": square, "range": coordinate_unit,
             "slope": f"{square}/{coordinate_unit}"}
    if not isinstance(model, dict):
        raise GridError('invalid_model', "variogram", model, 'a linear or spherical model')
    kind = model.get('kind')
    if kind == 'linear':
        fields = ('nugget', 'slope')
    elif kind == 'spherical':
        fields = ('nugget', 'partial_sill', 'range')
    else:
        raise GridError('invalid_model', "variogram.kind", kind, 'linear or spherical')
    if set(model) != {'kind', *fields}:
        raise GridError('invalid_model', "variogram", model, f'exactly kind and {fields!r}')
    # Messages name the public record's fields.
    public = {key: "correlation_range" if key == "range" else key for key in fields}
    result = {'kind': kind}
    for key in fields:
        result[key] = _number(model[key], f"variogram.{public[key]}", units[key])
    given = {public[key]: result[key] for key in fields}
    for key in fields:
        if result[key] < 0:
            raise GridError('invalid_model', f"variogram.{public[key]}", result[key], 'at least 0',
                            unit=units[key])
    contribution = result['slope'] if kind == 'linear' else result['partial_sill']
    if (result['nugget'] == contribution == 0
            or (kind == 'spherical' and result['range'] == 0)):
        raise GridError(
            'invalid_model', "variogram", given,
            'positive total sill or slope plus nugget, and a positive correlation_range',
        )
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
        raise GridError('numeric_range', "values", terms, 'a finite sum') from None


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
            raise GridError('singular_system', "pivot", magnitude, 'greater than 0')
        if magnitude <= 1e-14 * norm:
            raise GridError('unreliable_system', "pivot", magnitude, f'greater than {1e-14 * norm!r}')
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
        raise GridError('unreliable_system', "condition_number", norm * _norm(inverse), 'at most 1e8')
    inverse_residual = max(_sum(abs(_sum(matrix[i][k] * inverse[k][j]
                                        for k in range(n)) - float(i == j))
                                for j in range(n)) for i in range(n))
    residual = max(abs(_sum(a*b for a,b in zip(row, solution)) - value)
                   for row, value in zip(matrix, rhs))
    bound = _RESIDUAL * (norm * max(map(abs, solution)) + max(map(abs, rhs)))
    if inverse_residual > 1e-9 or residual > bound:
        raise GridError(
            'unreliable_system', "residual", (inverse_residual,residual),
            f'inverse residual at most 1e-9 and solve residual at most {bound!r}',
        )
    return solution


def _local_system(neighbors, model, unit):
    """Solve one normalized system: weights, multiplier, right-hand side, scale and residual bound."""
    n = len(neighbors)
    gamma = [[_gamma(_finite_result(math.hypot(px-qx, py-qy)), model)
              for _, qx, qy, _ in neighbors] for _, px, py, _ in neighbors]
    rhs = [_gamma(distance, model) for distance, _, _, _ in neighbors]
    scale = max(max(map(max, gamma)), max(rhs))
    if scale == 0:
        raise GridError('singular_system', "semivariance", scale, 'greater than 0', unit=unit)
    matrix = [[v/scale for v in row] + [1.0] for row in gamma]
    matrix.append([1.0]*n + [0.0])
    rhs = [v/scale for v in rhs]
    solution = _solve(matrix, rhs + [1.0])
    weights = solution[:-1]
    if abs(_sum(weights) - 1.0) > 1e-12 or _sum(abs(w) for w in weights) > 1e6:
        raise GridError(
            'unreliable_system', "weights", weights,
            'sum within 1e-12 of 1 and absolute sum at most 1e6',
        )
    residual = _RESIDUAL * (_norm(matrix) * max(map(abs, solution)) + 1.0)
    return weights, solution[-1], rhs, scale, residual


def _estimate(neighbors, model, unit):
    weights = _local_system(neighbors, model, unit)[0]
    value_scale = max(abs(point[3]) for point in neighbors) or 1.0
    value = _sum(w * (point[3]/value_scale) for w, point in zip(weights, neighbors))
    return _finite_result(value * value_scale)


def _variance(neighbors, model, unit):
    weights, multiplier, rhs, scale, residual = _local_system(neighbors, model, unit)
    variance = _sum([*(w * g for w, g in zip(weights, rhs)), multiplier])
    # The matrix is symmetric, so an accepted residual r changes the variance by
    # solution . r. A negative value inside that bound is rounding of zero.
    bound = residual * (_sum(map(abs, weights)) + abs(multiplier))
    if variance < -bound:
        raise GridError('unreliable_system', "variance", variance * scale,
                        f'at least {-bound * scale!r}', unit=unit)
    return _finite_result(max(variance, 0.0) * scale, "variance", unit)


def _krige(source, destination, model, radius, min_neighbors, max_neighbors, *, local, at_sample):
    """Validate, choose the neighbors of each center and apply ``local`` to them."""
    points = _samples(source)
    result = _grid(destination)
    model = _model(model, source["coordinate_unit"], source["value_unit"])
    if radius is not None:
        radius = _number(radius, "radius", source["coordinate_unit"])
    if radius is not None and radius < 0:
        raise GridError("invalid_options", "radius", radius, "at least 0",
                        unit=source["coordinate_unit"])
    for name, count in (("min_neighbors", min_neighbors), ("max_neighbors", max_neighbors)):
        if type(count) not in (int, float) or (type(count) is float and not math.isfinite(count)):
            raise GridError('invalid_number', name, count, 'a finite real number')
    if type(min_neighbors) is not int or not 2 <= min_neighbors <= 12:
        raise GridError("invalid_options", "min_neighbors", min_neighbors, "an integer from 2 to 12")
    if type(max_neighbors) is not int or not min_neighbors <= max_neighbors <= 12:
        raise GridError("invalid_options", "max_neighbors", max_neighbors,
                        f"an integer from {min_neighbors} to 12")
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
                values.append(at_sample(neighbors[0][3]))
                continue
            neighbors = neighbors[:max_neighbors]
            values.append(None if len(neighbors) < min_neighbors else local(neighbors, model, f"{source['value_unit']}²"))
    result['values'] = values
    return result


def ordinary_kriging(source: dict, destination: dict, model: dict, *, radius=None,
                     min_neighbors=2, max_neighbors=12) -> dict:
    """Estimate values at grid centers in a shared projected Cartesian frame.

    At most 256 samples, 2..12 neighbors; radius inclusive, ties (distance,x,y).
    Duplicates are rejected. Exact samples preserve observed values including
    nugget. Insufficient neighbors yields None; numerical failures raise
    GridError. Returns estimates only; ordinary_kriging_variance gives their variance.
    See specs/grid-ordinary-kriging.md for equations and numerical limits.
    """
    return _krige(source, destination, model, radius, min_neighbors, max_neighbors,
                  local=_estimate, at_sample=lambda value: value)


def _squared_unit(unit: str) -> str:
    """Label of a squared unit: ``m²`` for ``m``, ``(m/day)²`` for a compound label."""
    return f"{unit}²" if unit.isalpha() else f"({unit})²"


def ordinary_kriging_variance(source: dict, destination: dict, model: dict, *, radius=None,
                              min_neighbors=2, max_neighbors=12) -> dict:
    """Ordinary kriging variance at grid centers, in the squared value unit.

    Same samples, neighbors, limits and missing cells as ordinary_kriging.
    Zero at a sample. See specs/grid-ordinary-kriging.md.
    """
    result = _krige(source, destination, model, radius, min_neighbors, max_neighbors,
                    local=_variance, at_sample=lambda value: 0.0)
    result["value_unit"] = _squared_unit(result["value_unit"])
    return result
