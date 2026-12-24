"""Gas in place from the p/z line of a volumetric reservoir, with declared errors.

Derivation, rules and evidence: specs/gas-material-balance.md.
"""
from dataclasses import dataclass

import numpy as np
from scipy.linalg import solve_triangular
from scipy.stats import chi2, norm, t as student

from .oil_material_balance import _aquifer_shapes, _lowest_oil, _slopes

__all__ = ["Fit", "fit_line"]


@dataclass(frozen=True)
class Fit:
    """The line through the initial point: depletion = slope * production.

    ``limits`` are the 95 % limits of the slope, 1/G, for a volumetric reservoir.
    ``lowest_gas`` is the 95 % lower limit of G when influx or expansion of rock and
    water could be missing, or None when the data set no limit above the gas produced.
    The probabilities are None where too few points are left to test anything.
    """

    slope: float
    limits: tuple[float, float]
    error_probability: float | None
    trend_probability: float | None
    lowest_gas: float | None


def fit_line(time, pressure, z_factor, gas, *, pressure_error, initial_pressure_error,
             production_error, z_error):
    """Least squares of 1 - (p/z)/(pi/zi) on cumulative gas, over the points after the first.

    The errors are standard deviations: one per point for pressure, and one shared by all
    the points for the initial pressure, for z against the initial z, and for production.
    """
    ratio = pressure / z_factor / (pressure[0] / z_factor[0])
    depletion, produced = 1 - ratio[1:], gas[1:]
    inverse = produced / (produced @ produced)
    slope = float(inverse @ depletion)

    # The relative error of p/z that a relative error of p gives, with z along its slope.
    follow = 1 - pressure * _slopes(pressure, z_factor) / z_factor
    single = np.abs(pressure_error / pressure * follow * ratio)[1:]
    single = np.maximum(single, 0.1 * np.sqrt(np.mean(single**2)))
    shared = np.column_stack([
        ratio[1:] * follow[0] * initial_pressure_error / pressure[0],
        ratio[1:] * z_error, slope * produced * production_error])
    covariance = np.diag(single**2) + shared @ shared.T
    white = np.linalg.cholesky(covariance)

    def judged(columns):
        """Generalized sum of squares and degrees of freedom left by the columns."""
        target = solve_triangular(white, depletion, lower=True)
        columns = solve_triangular(white, columns, lower=True)
        columns = columns / np.sqrt((columns**2).sum(axis=0))
        left = target - columns @ np.linalg.lstsq(columns, target, rcond=None)[0]
        return float(left @ left), len(target) - columns.shape[1]

    square, free = judged(produced[:, None])
    error_probability = float(chi2.sf(square, free)) if free else None
    # The declared errors are taken as known unless the scatter refutes them.
    reach = float(norm.ppf(0.975))
    if free and error_probability < 0.01:
        reach = max(reach, float(student.ppf(0.975, free)) * np.sqrt(square / free))
    half = reach * float(np.sqrt(inverse @ covariance @ inverse))

    trend_probability = None
    if free > 1:
        left, rest = judged(np.column_stack([produced, produced**2]))
        gain = max(0.0, square - left) / max(1.0, left / rest)
        trend_probability = float(2 * student.sf(np.sqrt(gain), rest))

    lowest = None
    if free and slope > 0:
        # In volumes, Gp = G x + (influx) (p/z)/(pi/zi), and rock and water expansion has the
        # shape of an aquifer in equilibrium, so one search covers them.
        drives = [shape * ratio[1:] for shape in _aquifer_shapes(time, pressure)]
        scale = white / slope
        try:
            lowest = _lowest_oil(
                solve_triangular(scale, depletion[:, None], lower=True),
                [solve_triangular(scale, drive, lower=True) for drive in drives if drive.any()],
                solve_triangular(scale, produced, lower=True), produced[-1], reach)
        except RuntimeError:    # nnls did not converge, so no limit is claimed
            pass
    return Fit(slope, (slope - half, slope + half), error_probability, trend_probability,
               lowest)
