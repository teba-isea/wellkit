"""Measure the map functions of wellkit.spatial against exact surfaces, through the installed API.

Run with ``python evaluate_spatial_precision.py``. It prints each measured error
and fails when one exceeds the bound the specifications publish.
"""

import math
import warnings

from wellkit import ExperimentalWarning, spatial

SURFACES = {
    "plane": lambda x, y: 10 + 0.2 * x - 0.1 * y,
    "bilinear": lambda x, y: 10 + 0.2 * x - 0.1 * y + 0.004 * x * y,
    "smooth": lambda x, y: 10 + 5 * math.sin(x / 30) * math.cos(y / 40),
}
FRAME = {"crs": "LOCAL", "coordinate_unit": "m"}


def _halton(index, base):
    value, scale = 0.0, 1.0
    while index:
        scale /= base
        index, digit = divmod(index, base)
        value += digit * scale
    return value


# 60 scattered samples and two sets of targets on the square 0 to 100 m.
POINTS = [(100 * _halton(i, 2), 100 * _halton(i, 3)) for i in range(1, 61)]
INSIDE = tuple(20 + 7.5 * i for i in range(9))
OUTSIDE = (115.0, 130.0)

METHODS = {
    "idw": spatial.IDW(power=2, max_neighbors=8),
    "thin_plate": spatial.ThinPlate(max_neighbors=12),
    "kriging": spatial.Kriging(variogram=spatial.LinearVariogram(nugget=0, slope=1), max_neighbors=12),
}


def scattered(surface, method, x, y):
    samples = spatial.SampleSet(samples=tuple(spatial.Sample(x=a, y=b, value=surface(a, b)) for a, b in POINTS),
                                value_unit="m", **FRAME)
    result = spatial.interpolate(samples, spatial.GridGeometry(x=x, y=y, **FRAME), METHODS[method])
    return max(abs(value - surface(a, b)) for value, (a, b) in
               zip(result.values, ((a, b) for b in y for a in x), strict=True))


def regular(surface, step):
    axis = tuple(step * i for i in range(round(100 / step) + 1))
    return spatial.Grid(x=axis, y=axis, values=tuple(surface(a, b) for b in axis for a in axis),
                        value_unit="m", **FRAME)


def resample(surface, step):
    axis = tuple(3.0 + 7.0 * i for i in range(14))
    result = spatial.resample_bilinear(regular(surface, step), spatial.GridGeometry(x=axis, y=axis, **FRAME))
    return max(abs(value - surface(a, b)) for value, (a, b) in
               zip(result.values, ((a, b) for b in axis for a in axis), strict=True))


def contour(surface, step, level):
    """Largest value error at the vertices and at the segment midpoints of one level."""
    lines = spatial.contours(regular(surface, step), levels=(level,), saddle="high")
    assert lines
    vertex = max(abs(surface(*point) - level) for line in lines for point in line.points)
    middle = max(abs(surface((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) - level)
                 for line in lines for a, b in zip(line.points, line.points[1:]))
    return vertex, middle


def coverage(surface, step):
    """Relative error of the integral over a triangle that cuts cells."""
    axis = tuple(step * (i + 0.5) for i in range(round(100 / step)))
    edges = tuple(step * i for i in range(len(axis) + 1))
    grid = spatial.Grid(x=axis, y=axis, values=tuple(surface(a, b) for b in axis for a in axis),
                        value_unit="m", **FRAME)
    corners = ((3.0, 5.0), (97.0, 12.0), (40.0, 93.0))
    triangle = spatial.Polygon(exterior=corners + corners[:1], **FRAME)
    measured = spatial.coverage_integral(grid, triangle, x_edges=edges, y_edges=edges)
    # Midpoint rule on 160 000 congruent subtriangles, independent of the library.
    n = 400
    (ax, ay), (bx, by), (cx, cy) = corners
    total = []
    for i in range(n):
        for j in range(n - i):
            for offset in ((1 / 3, 2 / 3) if j < n - i - 1 else (1 / 3,)):
                u, v = (i + offset) / n, (j + offset) / n
                total.append(surface(ax + u * (bx - ax) + v * (cx - ax), ay + u * (by - ay) + v * (cy - ay)))
    area = abs((bx - ax) * (cy - ay) - (by - ay) * (cx - ax)) / 2
    exact = area * math.fsum(total) / len(total)
    assert math.isclose(measured.covered_area, area, rel_tol=1e-12) and measured.uncovered_area == 0
    return abs(measured.integral / exact - 1)


# Upper bounds published in the specifications, in value units (metres here) except
# coverage, which is relative. "inside" is within the samples' hull, "outside" 15 to
# 30 m beyond it.
BOUNDS = {
    "idw": {"plane": (0.8, 6), "bilinear": (1.6, 47), "smooth": (0.45, 6)},
    "thin_plate": {"plane": (1e-9, 1e-9), "bilinear": (0.08, 11), "smooth": (0.05, 6)},
    "kriging": {"plane": (0.12, 4.5), "bilinear": (0.25, 42), "smooth": (0.15, 6)},
    "resample": {"plane": (1e-9, 1e-9), "bilinear": (1e-9, 1e-9), "smooth": (0.11, 0.027)},
    "coverage": {"plane": (2e-4, 2e-5), "bilinear": (5e-4, 2e-5), "smooth": (1.5e-3, 3.5e-4)},
    "contour_vertex": {"plane": (1e-9, 1e-9), "bilinear": (1e-9, 1e-9), "smooth": (0.03, 0.008)},
    "contour_midpoint": {"plane": (1e-9, 1e-9), "bilinear": (0.065, 0.025), "smooth": (0.085, 0.027)},
}


def measure():
    results = {}
    for name, surface in SURFACES.items():
        for method in METHODS:
            results[f"{method}.{name}.inside"] = scattered(surface, method, INSIDE, INSIDE)
            results[f"{method}.{name}.outside"] = scattered(surface, method, OUTSIDE, OUTSIDE)
        for step in (10, 5):
            results[f"resample.{name}.{step}m"] = resample(surface, step)
            results[f"coverage.{name}.{step}m"] = coverage(surface, step)
    for name, level in (("plane", 12.0), ("bilinear", 25.0), ("smooth", 12.0)):
        for step in (10, 5):
            vertex, middle = contour(SURFACES[name], step, level)
            results[f"contour_vertex.{name}.{step}m"] = vertex
            results[f"contour_midpoint.{name}.{step}m"] = middle
    return results


if __name__ == "__main__":
    warnings.simplefilter("error", ExperimentalWarning)
    measured = measure()
    for key, value in measured.items():
        print(f"{key}: {value:.3g}")
    for method, surfaces in BOUNDS.items():
        for name, bounds in surfaces.items():
            keys = ("inside", "outside") if method in METHODS else ("10m", "5m")
            for key, bound in zip(keys, bounds):
                assert measured[f"{method}.{name}.{key}"] <= bound, (method, name, key)
