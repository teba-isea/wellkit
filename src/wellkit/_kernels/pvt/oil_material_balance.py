"""Straight-line oil material balance with declared errors.

Havlena and Odeh (1964), Eq. 3c and Tables 1-4; see specs/oil-material-balance.md.
"""
from dataclasses import dataclass

import numpy as np
from scipy.linalg import solve_triangular
from scipy.stats import chi2, t as student

__all__ = ["Fit", "Terms", "fit_terms"]

@dataclass(frozen=True)
class Terms:
    """Columns over the points after the initial one, per unit of oil in place."""

    withdrawal: np.ndarray
    oil: np.ndarray
    gas_cap: np.ndarray
    rock_water: np.ndarray


@dataclass(frozen=True)
class Fit:
    """Coefficients of the free columns, their covariance and the tests of the residuals.

    ``r_squared`` is measured from the initial point, where the line is fixed.
    """

    coefficients: np.ndarray
    covariance: np.ndarray
    degrees_of_freedom: int
    r_squared: float
    error_probability: float
    trend_probability: float | None


def _expansion_terms(pressure, oil_factor, gas_ratio, gas_factor, *, oil, net_gas, net_water,
                     water_factor, rock_water_compressibility):
    """F, Eo, Eg and Efw of every point after the first. Eg and Efw exclude m and 1 + m."""
    withdrawal = (oil * (oil_factor - gas_ratio * gas_factor) + net_gas * gas_factor
                  + net_water * water_factor)
    expansion = oil_factor - oil_factor[0] + (gas_ratio[0] - gas_ratio) * gas_factor
    cap = (oil_factor[0] * (gas_factor / gas_factor[0] - 1) if gas_factor[0]
           else np.zeros_like(expansion))
    rock_water = oil_factor[0] * rock_water_compressibility * (pressure[0] - pressure)
    return Terms(withdrawal[1:], expansion[1:], cap[1:], rock_water[1:])


def _slopes(pressure, values):
    """Local slope against pressure at each point, from its neighbours in pressure."""
    unique, index = np.unique(pressure, return_inverse=True)
    mean = np.bincount(index, values) / np.bincount(index)
    if len(unique) == 1:
        return np.zeros_like(pressure)
    padded = np.concatenate(([0], np.arange(len(unique)), [len(unique) - 1]))
    low, high = padded[:-2], padded[2:]
    return ((mean[high] - mean[low]) / (unique[high] - unique[low]))[index]


def _columns(terms, gas_cap_ratio, shape):
    """Free columns: N first, then N m when the ratio is free, then the influx scale."""
    if gas_cap_ratio is None:
        columns = [terms.oil + terms.rock_water, terms.gas_cap + terms.rock_water]
    else:
        columns = [terms.oil + gas_cap_ratio * terms.gas_cap
                   + (1 + gas_cap_ratio) * terms.rock_water]
    if shape is not None:
        columns.append(shape)
    return np.column_stack(columns)


def _solve(columns, target):
    size = np.sqrt((columns**2).sum(axis=0))
    if not size.all():
        return None
    scaled = columns / size
    if np.linalg.matrix_rank(scaled, tol=1e-9) < columns.shape[1]:
        return None
    inverse = np.linalg.pinv(scaled) / size[:, None]
    return inverse @ target, inverse


def fit_terms(pressure, properties, *, gas_cap_ratio, influx, shape, pressure_error,
              initial_pressure_error, production_error, influx_error, **volumes):
    """Least squares of F - We on the free columns, or None when they are not independent.

    ``influx`` is a known volume and ``shape`` a series with a free multiplier. The errors
    are standard deviations: one per point for pressure, and one shared by all the points
    for the initial pressure, the produced volumes and the known influx.
    """
    terms = _expansion_terms(pressure, *properties, **volumes)
    columns = _columns(terms, gas_cap_ratio, shape)
    target = terms.withdrawal - influx
    solved = _solve(columns, target)
    if solved is None:
        return terms, None
    coefficients, inverse = solved

    slopes = [_slopes(pressure, values) for values in properties]

    def misfit(shift):
        moved = _expansion_terms(pressure + shift, *(values + slope * shift for values, slope
                                                     in zip(properties, slopes)), **volumes)
        return moved.withdrawal - influx - _columns(moved, gas_cap_ratio, shape) @ coefficients

    residuals = target - columns @ coefficients
    each = np.full(len(pressure), pressure_error)
    each[0] = 0
    initial = np.zeros(len(pressure))
    initial[0] = initial_pressure_error
    single = np.abs(misfit(each) - residuals)
    single = np.maximum(single, 0.1 * np.sqrt(np.mean(single**2)))
    shared = np.column_stack([misfit(initial) - residuals,
                              production_error * terms.withdrawal, influx_error * influx])

    covariance = np.diag(single**2) + shared @ shared.T
    white = np.linalg.cholesky(covariance)

    def judged(columns):
        """Generalized sum of squares, covariance and degrees of freedom of the columns."""
        solved = _solve(columns, target)
        best = _solve(solve_triangular(white, columns, lower=True),
                      solve_triangular(white, target, lower=True))
        if solved is None or best is None:
            return None
        left = solve_triangular(white, target - columns @ best[0], lower=True)
        square, free = float(left @ left), len(target) - columns.shape[1]
        # Scatter above the declared errors widens the intervals (Birge ratio).
        return square, max(1.0, square / free) * solved[1] @ covariance @ solved[1].T, free

    whitened = judged(columns)
    if whitened is None:
        return terms, None
    square, spread, free = whitened
    bend = columns @ coefficients * volumes["oil"][1:]
    trend_probability = None
    bent = judged(np.column_stack([columns, bend]))
    if bent is not None:
        left, _, rest = bent
        gain = max(0.0, square - left) / max(1.0, left / rest)
        trend_probability = float(2 * student.sf(np.sqrt(gain), rest))
    return terms, Fit(coefficients, spread, free,
                      float(1 - residuals @ residuals / (target @ target)),
                      float(chi2.sf(square, free)), trend_probability)
