"""Independent numerical check of ``reservoir.FracturedRectangle``.

Finite volumes on a quarter of the sealed rectangle, joined to a one-dimensional fracture, on a
grid refined towards the fracture and the well, in units with k = mu = h = half length = 1.
Nothing here uses the library formula. It measures, through the installed public API:

* J against the numerical pseudo-steady solution, over the whole accepted window;
* the constant-J tank against the true late decline at constant bottomhole pressure;
* J against the published optimum of Valkó and Economides, for a square and three rectangles;
* on which pressure that published J is defined: the mean one or that of the sealed side.

Run with the library installed: python evaluation/evaluate_fractured_rectangle.py
"""
import json
from math import log, pi, sqrt
from pathlib import Path

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import splu

from wellkit import reservoir

CASES = json.loads((Path(__file__).resolve().parents[1]
                    / "specs/cases/fractured-rectangle.json").read_text(encoding="utf-8"))
ASPECTS = (0.25, 0.5, 1.0, 1.1, 2.0, 4.0)
CONDUCTIVITIES = (0.01, 0.1, 1.0, 10.0, 100.0, 1e4, 1e6)
# The numbers in specs/pvt-fractured-rectangle-pss.md.
GRID_ERROR = 3e-5
DECLINE = (1.005, 1.216)
NEARLY_WHOLE = 0.93
PUBLISHED = {1.0: 0.009, 0.7: 0.012, 0.5: 0.012, 0.25: 0.018}  # by y_e/x_e


def productivity(aspect, conductivity):
    return reservoir.productivity(reservoir.FracturedRectangle(
        permeability_m2=1.0, fracture_conductivity_m3=conductivity, half_width_m=aspect,
        half_length_m=1.0, thickness_m=1.0, viscosity_pa_s=1.0)).productivity_m3_per_pa_s


def edges(length, cells, first):
    """Cell faces from 0 to ``length`` that grow by one ratio from a cell of size ``first``."""
    low, high = 1.0, 4.0
    for _ in range(200):
        middle = (low + high) / 2
        size = first * cells if middle == 1 else first * (middle ** cells - 1) / (middle - 1)
        low, high = (middle, high) if size < length else (low, middle)
    faces = np.concatenate([[0.0], np.cumsum(first * low ** np.arange(cells))])
    return faces * length / faces[-1]


def flow(aspect, conductivity, cells):
    """Flow matrix and volumes of the quarter block; the fracture cells come last."""
    first = min(conductivity, 0.1) / (3 * cells)
    fx, fy = edges(aspect, cells, first), edges(1.0, cells, first)
    dx, dy = np.diff(fx), np.diff(fy)
    x, y = (fx[1:] + fx[:-1]) / 2, (fy[1:] + fy[:-1]) / 2
    index = np.arange(cells * cells).reshape(cells, cells)
    fracture = cells * cells + np.arange(cells)
    links = [(index[:-1], index[1:], dy / np.diff(x)[:, None]),
             (index[:, :-1], index[:, 1:], dx[:, None] / np.diff(y)),
             (index[0], fracture, dy / x[0]),
             # Half of the fracture belongs to this quarter.
             (fracture[:-1], fracture[1:], conductivity / 2 / np.diff(y))]
    size = cells * cells + cells
    diagonal, rows, columns, values = np.zeros(size), [], [], []
    for one, other, conductance in links:
        one, other = one.ravel(), other.ravel()
        conductance = conductance.ravel()
        np.add.at(diagonal, one, conductance)
        np.add.at(diagonal, other, conductance)
        rows += [one, other]
        columns += [other, one]
        values += [-conductance, -conductance]
    diagonal[fracture[0]] += conductivity / 2 / y[0]  # to the well at zero pressure
    rows, columns, values = (np.concatenate([*part, extra]) for part, extra in (
        (rows, np.arange(size)), (columns, np.arange(size)), (values, diagonal)))
    volumes = np.concatenate([np.outer(dx, dy).ravel(), np.zeros(cells)])
    return splu(coo_matrix((values, (rows, columns)), shape=(size, size)).tocsc()), volumes


def solve(aspect, conductivity, cells=120):
    """J of the whole block and its true late decline rate at constant bottomhole pressure."""
    inverse, volumes = flow(aspect, conductivity, cells)
    total = volumes.sum()  # The quarter gives a quarter of the rate.
    j = 4 * total / (volumes @ inverse.solve(volumes) / total)
    shape, rate = np.ones(volumes.size), 0.0
    for _ in range(200):
        shape = inverse.solve(volumes * shape)
        previous, rate = rate, 1 / shape.max()
        shape *= rate
        if abs(rate - previous) <= 1e-12 * rate:
            break
    return j, rate


def published(case, proppant):
    """Largest J_D and the span x_f/(x_e/2) that gives it: equation A7, proppant number above 0.1."""
    aspect, a, b, c, d = (case[name] for name in ("ye_over_xe", "a", "b", "c", "d"))
    start = 1.6 if aspect > 0.25 else 4.5 * aspect + 0.25
    optimum = (100 * aspect - start) / 100 * (proppant - 0.1) + start
    u = log(optimum)
    f = (a + b * u + c * u ** 2 + d * u ** 3) / (10 + 36 * u + 33 * u ** 2)
    return 1 / (-0.63 - 0.5 * log(proppant) + f), sqrt(proppant * aspect / optimum)


def main():
    print("J over the numerical J minus 1, and tank decline over the true late decline")
    ratios = []
    for aspect in ASPECTS:
        line = []
        for conductivity in CONDUCTIVITIES:
            j = productivity(aspect, conductivity)
            (coarse, slow), (fine, rate) = (solve(aspect, conductivity, n) for n in (60, 120))
            reference = fine + (fine - coarse) / 3  # The error falls four times per refinement.
            rate += (rate - slow) / 3
            assert abs(j / fine - 1) < 1e-3
            ratios.append(j / (4 * aspect) / rate)
            line.append(f"{conductivity:g}: {j / reference - 1:+.1e} {ratios[-1]:.3f}")
            assert abs(j / reference - 1) < GRID_ERROR, (aspect, conductivity, j / reference - 1)
        print(f"  half width / half length {aspect:g}  ", "  ".join(line))
    assert DECLINE[0] < min(ratios) and max(ratios) < DECLINE[1], (min(ratios), max(ratios))

    print("J_D of the full-span fracture over the published largest J_D, minus 1 (span of the optimum)")
    for case in CASES["optimum"]:
        aspect, line = case["ye_over_xe"], []
        for proppant in (10, 20, 50, 100, 500, 1000):
            ours = productivity(aspect, proppant * aspect) / (2 * pi)
            largest, span = published(case, proppant)
            difference = ours / largest - 1
            line.append(f"{proppant}: {difference:+.4f} ({span:.2f})")
            if span > NEARLY_WHOLE and proppant <= 100:
                assert abs(difference) < PUBLISHED[aspect], (aspect, proppant, difference)
        print(f"  ye/xe {aspect:g}  ", "  ".join(line))

    print("J_D of the square over the published one, minus 1, on the mean pressure and on the side's")
    for proppant in (10, 20, 50, 100):
        inverse, volumes = flow(1.0, proppant, 120)
        pressure = inverse.solve(volumes) / volumes.sum()  # A quarter of the rate is 1.
        mean = volumes @ pressure / volumes.sum()
        side = pressure[:120 * 120].reshape(120, 120)[-1].mean()
        largest, _ = published(CASES["optimum"][0], proppant)
        on_mean, on_side = (4 / drop / (2 * pi) / largest - 1 for drop in (mean, side))
        print(f"  N = {proppant}  {on_mean:+.4f}  {on_side:+.4f}")
        assert abs(on_mean) < PUBLISHED[1.0] and on_side < -0.29


if __name__ == "__main__":
    main()
