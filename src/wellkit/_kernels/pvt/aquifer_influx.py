"""Superposed influx of an infinite radial aquifer under a stepwise boundary pressure.

van Everdingen and Hurst (1949), Eq. IV-13; see specs/pvt-aquifer-influx.md.
"""
from functools import lru_cache
from math import fsum, gamma, log

from .wd_infinite_pressure import wd_infinite_pressure

__all__ = ["superposed_influx"]

# W_D at t_D = 10**(i/3), i = -4..18, joined by six-point interpolation of
# ln W_D against ln t_D. The lattice is fixed so that W_D at a time never depends
# on the other times of a request.
_PER_DECADE, _FIRST, _LAST, _POINTS = 3, -4, 18, 6
# Below the lattice: K1(z)/K0(z) for large z, DLMF 10.40.2, inverted term by term.
_SERIES = tuple((c / gamma(1.5 + n / 2), 0.5 + n / 2) for n, c in enumerate(
    (1, 1/2, -1/8, 1/8, -25/128, 13/32, -1073/1024)))


@lru_cache(maxsize=None)
def _log_node(index):
    return log(wd_infinite_pressure(10 ** (index / _PER_DECADE)).wd)


def _step_response(times_d):
    """W_D of a unit pressure step at an array of t_D from 1e-8 to 1e6."""
    import numpy as np

    x = np.log10(times_d) * _PER_DECADE
    early = x <= _FIRST
    result = np.empty_like(times_d)
    result[early] = sum(c * times_d[early] ** power for c, power in _SERIES)
    x = x[~early]
    start = np.clip(np.floor(x).astype(int) - _POINTS // 2 + 1, _FIRST, _LAST - _POINTS + 1)
    nodes = np.zeros(_LAST + 1 - _FIRST)
    for first in np.unique(start):
        for index in range(first, first + _POINTS):
            nodes[index - _FIRST] = _log_node(int(index))
    offset, value = x - start, np.zeros_like(x)
    for i in range(_POINTS):
        weight = np.ones_like(x)
        for j in range(_POINTS):
            if j != i:
                weight *= (offset - j) / (i - j)
        value += weight * nodes[start + i - _FIRST]
    result[~early] = np.exp(value)
    return result


def superposed_influx(times, drops, time_scale):
    """Sum of drops[j] * W_D((times[n] - times[j]) / time_scale) over j < n, for each n.

    ``drops[j]`` is the pressure drop that starts at ``times[j]``. Zero drops are
    skipped, so splitting a constant pressure gives the same bits.
    """
    import numpy as np

    drops = np.array(drops, dtype=float)
    starts = np.array(times[:len(drops)], dtype=float)
    active = drops != 0
    starts, drops = starts[active], drops[active]
    totals = []
    for time in times:
        count = int(np.searchsorted(starts, time))
        response = _step_response((time - starts[:count]) / time_scale)
        totals.append(fsum((drops[:count] * response).tolist()))
    return totals
