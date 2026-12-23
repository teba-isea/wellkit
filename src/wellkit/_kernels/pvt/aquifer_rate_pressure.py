"""Finite-radius, infinite-exterior radial constant-rate pressure response.

Only pD at rD=1, not accumulated water influx Wd. Standard library only;
see specs/pvt-aquifer-rate-pressure.md for normalization and numerical scope.
"""
from ..._errors import _ValueRejection
from functools import lru_cache
import math

__all__ = ['AquiferRatePressureError', 'constant_rate_pressure_dimensionless']


class AquiferRatePressureError(_ValueRejection):
    """Invalid dimensionless input; stable code and field attributes."""


def _bessel_square_sum(x):
    """J1(x)^2+Y1(x)^2, from defining series and large-x expansions.

    This private implementation is restricted to positive x in exp([-28,28]).
    Coefficients are generated mathematically; no vendor approximant/table.
    """
    if x <= 14:
        term = x / 2
        j_terms, y_terms = [term], [term]
        harmonic = 0.0
        for k in range(1, 90):
            term *= -x*x / (4*k*(k+1))
            harmonic += 1/k
            j_terms.append(term)
            y_terms.append(term * (2*harmonic + 1/(k+1)))
            if abs(term) < 1e-18:
                break
        j = math.fsum(j_terms)
        y = (2/math.pi * (math.log(x/2) + .5772156649015328606) * j
             - 2/(math.pi*x) - math.fsum(y_terms)/math.pi)
        return j*j + y*y
    # P and Q in J=sqrt(2/pi/x)*(P*cos(chi)-Q*sin(chi)),
    # Y=sqrt(2/pi/x)*(P*sin(chi)+Q*cos(chi)); phase cancels in J²+Y².
    p_terms, q_terms = [1.0], []
    term, previous = 1.0, 1.0
    for n in range(1, 200):
        term *= (4-(2*n-1)**2) / (8*n*x)
        if abs(term) > previous:  # truncate before divergent asymptotic growth
            break
        sign = -1 if n % 4 in (2, 3) else 1
        (p_terms if n % 2 == 0 else q_terms).append(sign * term)
        if abs(term) < 1e-18:
            break
        previous = abs(term)
    return 2/(math.pi*x) * (math.fsum(p_terms)**2 + math.fsum(q_terms)**2)


@lru_cache(maxsize=3)
def _spectral_grid(panels):
    step = 56 / panels
    nodes = []
    for i in range(panels + 1):
        u = math.exp(-28 + i*step)
        weight = 1 if i in (0, panels) else 4 if i % 2 else 2
        nodes.append((u*u, weight / (u*u*_bessel_square_sum(u))))
    return tuple(nodes)


def _integral(t, panels):
    values = (-math.expm1(-t*u2)*weight for u2, weight in _spectral_grid(panels))
    finite = 4/math.pi**2 * (56/panels)/3 * math.fsum(values)
    # Leading analytic upper tail from J1²+Y1² ~ 2/(pi*u).
    return finite + 2/math.pi * math.exp(-28)


def constant_rate_pressure_dimensionless(time_dimensionless) -> float:
    """Positive drawdown pD for unit constant withdrawal at a finite radius.

    Solve pD_t=pD_rr+pD_r/r for rD>=1, initially zero, pD(infinity)=0,
    pD_r(1)=-1. Return pD(1,tD), dimensionless. Accept tD=0 exactly and
    1e-4<=tD<=1e3; reject other times without extrapolation. The tested relative
    accuracy target is 2e-9, not a rigorous error enclosure or field accuracy.
    No dimensional inputs, rate schedule, skin, storage or Wd are inferred.
    """
    if type(time_dimensionless) not in (int, float):
        raise AquiferRatePressureError(
            "invalid_number", 'times_d', time_dimensionless,
            'a finite real number',
            unit='dimensionless',
        )
    try:
        t = float(time_dimensionless)
    except OverflowError:
        raise AquiferRatePressureError(
            "invalid_number", 'times_d', time_dimensionless,
            'a finite real number',
            unit='dimensionless',
        ) from None
    if not math.isfinite(t):
        raise AquiferRatePressureError(
            "invalid_number", 'times_d', time_dimensionless,
            'a finite real number',
            unit='dimensionless',
        )
    if t == 0:
        return 0.0
    if not 1e-4 <= t <= 1e3:
        raise AquiferRatePressureError(
            "invalid_domain", 'times_d', t,
            '0 or from 0.0001 to 1000, inclusive',
            unit='dimensionless',
        )
    return _integral(t, 4096)
