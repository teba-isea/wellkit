"""Well at constant bottomhole pressure in a circular reservoir: rate and cumulative.

Van Everdingen and Hurst (1949), in q_D, Q_D and t_D on the wellbore radius. ``ratio`` is
r_e/r_w of a sealed outer limit; None is the infinite reservoir. Inputs are trusted.
Contract: specs/fetkovich-type-curves.md.
"""
from functools import lru_cache
from math import log, pi, sqrt

import numpy as np

from ..finite_aquifer import _TALBOT, _transform
from .fetkovich_records import FetkovichCurveError

# Below this t_Dd the Laplace inversion is used; from it, the eigenvalue series.
_SERIES_FROM = 0.02
# exp(-40) = 4e-18: the first term left out of the series.
_CUT = 40.0


def scales(ratio: float) -> tuple[float, float]:
    """Pore volume A = (R^2-1)/2 and Fetkovich's L = ln R - 1/2 (SPE 4629, Eqs. 20-21)."""
    return (ratio * ratio - 1.0) / 2.0, log(ratio) - 0.5


def _inversion(t_d, ratio):
    """Fixed Talbot contour (Abate and Valko, 2004): rate and cumulative at each t_d."""
    from scipy.special import kve

    theta = np.arange(1, _TALBOT) * np.pi / _TALBOT
    cot = 1.0 / np.tan(theta)
    path = np.concatenate(([1.0 + 0j], theta * (cot + 1j)))
    weight = np.concatenate(([0.5 + 0j], 1.0 + 1j * (theta + (theta * cot - 1.0) * cot)))
    rate = 2.0 * _TALBOT / (5.0 * t_d[:, None])
    s = rate * path
    if ratio is None:
        z = np.sqrt(s)
        transform = kve(1, z) / (z * kve(0, z))
    else:
        # q and the constant-rate pressure are reciprocal: VEH Eq. VI-32.
        transform = 1.0 / (s * s * _transform(s, ratio))
    terms = np.exp(t_d[:, None] * s) * weight * transform * rate / _TALBOT
    return terms.sum(axis=1).real, (terms / s).sum(axis=1).real


@lru_cache(maxsize=128)
def _eigen(ratio: float, largest: float):
    """Every root a <= ``largest`` of J1(aR)Y0(a) = Y1(aR)J0(a), with its rate coefficient.

    With J + iY = M exp(i theta), the left side minus the right is M1(aR) M0(a)
    sin(theta0(a) - theta1(aR)), so the roots are where p(a) = theta1(aR) - theta0(a) is a
    multiple of pi. p' = 2/(pi a) (1/M1(aR)^2 - 1/M0(a)^2) is positive at every root (the squared
    norm of the eigenfunction is proportional to M0(a)^2/M1(aR)^2 - 1), so p crosses k pi once,
    upwards, for k = 0, 1, 2, ...: one root per level. x M1(x)^2 >= 2/pi gives p' <= R, so roots
    are at least pi/R apart and a grid of step pi/(16 (R-1)) holds at most one in each cell. The
    first is above 1/(R sqrt(ln R)), by the sum of the reciprocal eigenvalues. The count is
    checked against floor(p/pi) at the end of the grid.
    """
    from scipy.special import j0, j1, y0, y1

    def cross(a):
        return j1(a * ratio) * y0(a) - y1(a * ratio) * j0(a)

    def angle(a):
        return np.arctan2(y1(a * ratio), j1(a * ratio)) - np.arctan2(y0(a), j0(a))

    step = pi / (16.0 * (ratio - 1.0))
    grid = step * np.arange(1, int(largest / step) + 2)
    grid = np.concatenate(([0.05 / ratio], grid[grid > 0.05 / ratio]))
    value = cross(grid)
    at = np.nonzero(np.signbit(value[1:]) != np.signbit(value[:-1]))[0]
    phase = np.unwrap(angle(grid))
    # Near a = 0, p is just below 0, on whichever branch arctan2 left it.
    phase -= 2.0 * pi * np.round(phase[0] / (2.0 * pi))
    if at.size != int(np.floor(phase[-1] / pi)) + 1:
        raise FetkovichCurveError("eigenvalue_count_failed", "re_over_rw", ratio,
                                  "a ratio whose eigenvalues can all be counted")
    low, high, sign = grid[at], grid[at + 1], np.signbit(value[at])
    for _ in range(60):
        middle = (low + high) / 2.0
        same = np.signbit(cross(middle)) == sign
        low, high = np.where(same, middle, low), np.where(same, high, middle)
    roots = (low + high) / 2.0
    # At a root (J1(aR), Y1(aR)) is parallel to (J0(a), Y0(a)), so J1(aR)^2/J0(a)^2 is the ratio
    # of the squared moduli, which unlike the quotient is never 0/0 (J0 and J1 can vanish together).
    inner = j0(roots) ** 2 + y0(roots) ** 2
    outer = j1(roots * ratio) ** 2 + y1(roots * ratio) ** 2
    return roots, 2.0 * outer / (inner - outer)


def _series(t_d, ratio):
    """q = sum c exp(-a^2 t); Q = A - sum c exp(-a^2 t) / a^2 (VEH Section VI)."""
    area = scales(ratio)[0]
    largest = sqrt(_CUT / float(t_d.min()))
    # One spacing past the cut, rounded up so that nearby calls share the roots.
    largest = 2.0 ** np.ceil(np.log2(largest + 2.0 * pi / (ratio - 1.0)))
    roots, weight = _eigen(ratio, float(largest))
    terms = weight * np.exp(-np.outer(t_d, roots * roots))
    return terms.sum(axis=1), area - (terms / (roots * roots)).sum(axis=1)


def rate_and_cumulative(t_d, ratio: float | None):
    """q_D and Q_D at every t_d > 0 of a one-dimensional array."""
    t_d = np.asarray(t_d, dtype=float)
    rate, total = np.empty_like(t_d), np.empty_like(t_d)
    late = np.zeros(t_d.shape, dtype=bool)
    if ratio is not None:
        area, size = scales(ratio)
        late = t_d >= _SERIES_FROM * area * size
    if (~late).any():
        rate[~late], total[~late] = _inversion(t_d[~late], ratio)
    if late.any():
        rate[late], total[late] = _series(t_d[late], ratio)
    return rate, total
