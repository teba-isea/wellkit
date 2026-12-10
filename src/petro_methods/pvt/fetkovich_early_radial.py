"""Verified positive-time extension of finite-radius infinite radial flux.

Only 0.01 <= t_D <= 1; no initial accumulation, Wd, finite outer boundary or
regime selection. See specs/fetkovich-early-radial.md for numerical limits.
"""
from decimal import Context, Decimal, localcontext
from fractions import Fraction
from math import atan, exp, fsum, isfinite, log, pi

from .fetkovich_transient import TransientError, RadialRate, PhysicalRate, RadialScales

__all__ = ['early_radial_rate', 'early_physical_rate']

_PI = Decimal('3.1415926535897932384626433832795028841971693993751058209749445923078164')
_GAMMA = Decimal('0.5772156649015328606065120900824024310421593359399235988057672348848677')
_LOW = -24.
_TAIL = 2/pi*atan(pi/(2*(24+log(2)-float(_GAMMA))))


def _number(value):
    if type(value) not in (int, float):
        raise TransientError('invalid_number')
    try:
        out = float(value)
    except OverflowError:
        raise TransientError('invalid_number') from None
    if not isfinite(out):
        raise TransientError('invalid_number')
    return out


def _bessel_pair(u):
    # DLMF 10.2.2, 10.8.2, evaluated with guard digits to avoid cancellation
    # up to sqrt(45/.01) < 68. The precision does not depend on caller context.
    with localcontext(Context(prec=80)):
        x = Decimal(u)
        z = x*x/4
        term = j = Decimal(1)
        harmonic = hsum = Decimal(0)
        for k in range(1, 400):
            term *= -z/(k*k)
            harmonic += Decimal(1)/k
            j += term
            hsum -= harmonic*term
            if abs(term)*(1+harmonic) < Decimal('1e-65') and k > 40:
                break
        else:
            raise TransientError('bessel_not_converged')
        y = 2/_PI*((x/2).ln()+_GAMMA)*j+2/_PI*hsum
        return float(j), float(y)


def early_radial_rate(t_d, *, relative_tolerance=1e-8, max_evaluations=20000):
    """Return instantaneous radial q_D in [0.01,1], same normalization as #83.

    Simpson error estimate covers quadrature only, not a total certified bound.
    Zero and times below the verified positive threshold are rejected.
    """
    t = _number(t_d)
    if not .01 <= t <= 1:
        raise TransientError('outside_time_domain')
    tol = _number(relative_tolerance)
    if not 1e-10 <= tol <= 1e-4:
        raise TransientError('invalid_tolerance')
    if type(max_evaluations) is not int or not 64 <= max_evaluations <= 100000:
        raise TransientError('invalid_budget')
    cache = {}

    def f(v):
        if v not in cache:
            if len(cache) >= max_evaluations:
                raise TransientError('quadrature_not_converged')
            u = exp(v)
            j, y = _bessel_pair(u)
            value = exp(-t*u*u)/(j*j+y*y)
            if not isfinite(value) or value < 0:
                raise TransientError('numeric_range')
            cache[v] = value
        return cache[v]

    high = .5*log(45/t)
    values, errors = [], []
    for i in range(16):
        a, b = _LOW+(high-_LOW)*i/16, _LOW+(high-_LOW)*(i+1)/16
        m = (a+b)/2
        fa, fm, fb = f(a), f(m), f(b)
        stack = [(a,b,fa,fm,fb,(b-a)*(fa+4*fm+fb)/6,tol/160,0)]
        while stack:
            a,b,fa,fm,fb,coarse,target,depth = stack.pop()
            m = (a+b)/2
            fl, fr = f((a+m)/2), f((m+b)/2)
            left, right = (m-a)*(fa+4*fl+fm)/6, (b-m)*(fm+4*fr+fb)/6
            difference = left+right-coarse
            if abs(difference) <= 15*target:
                values.append(left+right+difference/15)
                errors.append(abs(difference)/15)
            elif depth >= 24:
                raise TransientError('quadrature_not_converged')
            else:
                stack.append((m,b,fm,fr,fb,right,target/2,depth+1))
                stack.append((a,m,fa,fl,fm,left,target/2,depth+1))
    factor = 4/pi**2
    value = _TAIL+factor*fsum(values)
    if not isfinite(value) or value <= 0:
        raise TransientError('numeric_range')
    return RadialRate(t, value, factor*fsum(errors), len(cache))


def early_physical_rate(scales, elapsed_s, *, relative_tolerance=1e-8,
                        max_evaluations=20000):
    """Reuse explicit SI scales, with the separate early-time contract."""
    if not isinstance(scales, RadialScales):
        raise TransientError('invalid_scales')
    elapsed = _number(elapsed_s)
    if elapsed <= 0:
        raise TransientError('positive_required')
    try:
        td = float(Fraction(elapsed)/Fraction(scales.time_scale_s))
        radial = early_radial_rate(td, relative_tolerance=relative_tolerance,
                                   max_evaluations=max_evaluations)
        rate = float(Fraction(radial.q_d)*Fraction(scales.surface_rate_scale_m3_s))
    except OverflowError:
        raise TransientError('numeric_range') from None
    if not isfinite(rate) or rate <= 0:
        raise TransientError('numeric_range')
    return PhysicalRate(elapsed, radial, rate)
