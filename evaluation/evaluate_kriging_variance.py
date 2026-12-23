"""Measure spatial.kriging_variance against a 60-digit solution, through the installed API.

Run with ``python evaluate_kriging_variance.py``. The reference solves the ordinary
kriging equations of USGS WRIR 98-4145 (eqs. 3-35 and 3-36) in ``decimal``. The
spherical model uses covariances, as printed there. The linear model has no sill, so
it uses semivariances. The script fails when an error exceeds the published bound.
"""

import random
from decimal import Decimal, getcontext

from wellkit import spatial

FRAME = {"crs": "LOCAL", "coordinate_unit": "m"}
MODELS = {
    "linear": spatial.LinearVariogram(nugget=0, slope=0.5),
    "linear_nugget": spatial.LinearVariogram(nugget=2, slope=0.5),
    "spherical": spatial.SphericalVariogram(nugget=0, partial_sill=9, correlation_range=60),
    "spherical_nugget": spatial.SphericalVariogram(nugget=2, partial_sill=9, correlation_range=60),
}
# Largest absolute error divided by the largest semivariance of the system.
BOUND = 1e-12


def semivariance(h, model):
    if h == 0:
        return Decimal(0)
    if isinstance(model, spatial.LinearVariogram):
        return Decimal(model.nugget) + Decimal(model.slope) * h
    t = min(h / Decimal(model.correlation_range), Decimal(1))
    return Decimal(model.nugget) + Decimal(model.partial_sill) * (3 * t - t**3) / 2


def solve(matrix, rhs):
    rows = [[*row, value] for row, value in zip(matrix, rhs, strict=True)]
    for i in range(len(rows)):
        pivot = max(range(i, len(rows)), key=lambda k: abs(rows[k][i]))
        rows[i], rows[pivot] = rows[pivot], rows[i]
        for k in range(i + 1, len(rows)):
            factor = rows[k][i] / rows[i][i]
            rows[k] = [a - factor * b for a, b in zip(rows[k], rows[i], strict=True)]
    solution = [Decimal(0)] * len(rows)
    for i in reversed(range(len(rows))):
        known = sum((rows[i][j] * solution[j] for j in range(i + 1, len(rows))), Decimal(0))
        solution[i] = (rows[i][-1] - known) / rows[i][i]
    return solution


def reference(points, at, model, neighbors):
    """Return the variance and the largest semivariance of the system."""
    def distance(p, q):
        return sum((Decimal(a) - Decimal(b)) ** 2 for a, b in zip(p, q, strict=True)).sqrt()

    near = sorted(points, key=lambda p: (distance(p, at), p))[:neighbors]
    gamma = [[semivariance(distance(p, q), model) for q in near] for p in near]
    target = [semivariance(distance(p, at), model) for p in near]
    largest = max(max(map(max, gamma)), max(target))
    if isinstance(model, spatial.SphericalVariogram):
        sill = Decimal(model.nugget) + Decimal(model.partial_sill)
        gamma = [[sill - g for g in row] for row in gamma]
        target = [sill - g for g in target]
    border = [[*row, Decimal(1)] for row in gamma] + [[Decimal(1)] * len(near) + [Decimal(0)]]
    *weights, multiplier = solve(border, [*target, Decimal(1)])
    total = sum((w * g for w, g in zip(weights, target, strict=True)), Decimal(0)) + multiplier
    if isinstance(model, spatial.SphericalVariogram):
        return sill - total, largest
    return total, largest


def measure():
    getcontext().prec = 60
    draw = random.Random(20261223)
    points = [(draw.uniform(0, 100), draw.uniform(0, 100)) for _ in range(40)]
    x0, y0 = points[0]
    # Scattered centers inside and outside, and centers beside one sample.
    centers = [(draw.uniform(-50, 150), draw.uniform(-50, 150)) for _ in range(60)]
    centers += [(x0 + step, y0) for step in (1e-12, 1e-9, 1e-6, 1e-3)]
    samples = spatial.SampleSet(samples=tuple(spatial.Sample(x=x, y=y, value=0.0) for x, y in points),
                                value_unit="m", **FRAME)
    worst = {}
    for name, model in MODELS.items():
        for count in (2, 5, 12):
            method = spatial.Kriging(variogram=model, max_neighbors=count)
            errors = []
            for x, y in centers:
                target = spatial.GridGeometry(x=(x,), y=(y,), **FRAME)
                value, = spatial.kriging_variance(samples, target, method).values
                expected, largest = reference(points, (x, y), model, count)
                errors.append(float(abs(Decimal(value) - expected) / largest))
            worst[f"{name}.{count}_neighbors"] = max(errors)
    return worst


if __name__ == "__main__":
    measured = measure()
    for key, value in measured.items():
        print(f"{key}: {value:.3g}")
    assert max(measured.values()) <= BOUND, measured
