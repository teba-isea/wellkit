"""Finite-well-radius, infinite-reservoir constant-pressure radial flux.

Dimensionless radial q_D/t_D, never late-decline q_Dd/t_Dd or aquifer Wd.
Numerical contract: 1 <= t_D <= 1e6; no t=0 or outer finite boundary.
"""
from ..._errors import _ValueRejection
from dataclasses import dataclass
from fractions import Fraction
from math import atan, exp, expm1, fsum, isfinite, log, pi

__all__ = ["TransientError", "RadialRate", "RadialMeanRate", "radial_rate",
           "interval_mean", "RadialScales", "RadialSurfaceRate"]

_GAMMA = 0.577215664901532860606512090082
_LOW = -24.0
_FACTOR = 4 / pi**2
# J0~1, Y0~2/pi*(log(u/2)+gamma) on 0<u<exp(-24).
_TAIL = 2 / pi * atan(pi / (2 * (24 + log(2) - _GAMMA)))


class TransientError(_ValueRejection):
    """A rejected radial transient input or unfinished quadrature."""


def _number(value, field, unit="dimensionless"):
    if type(value) not in (int, float):
        raise TransientError("invalid_number", field, value, "a finite real number", unit=unit)
    try:
        out = float(value)
    except OverflowError:
        raise TransientError("invalid_number", field, value, "a finite real number",
                             unit=unit) from None
    if not isfinite(out):
        raise TransientError("invalid_number", field, value, "a finite real number", unit=unit)
    return out


def _positive(value, field, unit):
    number = _number(value, field, unit)
    if number <= 0:
        raise TransientError("invalid_domain", field, number, "greater than 0", unit=unit)
    return number


def _result(value, field):
    """A derived quantity as a positive float, or ``numeric_range``."""
    try:
        out = float(value)
    except OverflowError:
        out = None
    if out is None or not isfinite(out) or out <= 0:
        raise TransientError("numeric_range", field, out,
                             "a positive result within floating-point range", unit="")
    return out


def _time(value, field):
    value = _number(value, field)
    if not 1 <= value <= 1e6:
        raise TransientError("invalid_domain", field, value, "from 1 to 1e6, inclusive",
                             unit="dimensionless")
    return value


def _controls(relative_tolerance, max_evaluations):
    tolerance = _number(relative_tolerance, "relative_tolerance")
    if not 1e-10 <= tolerance <= 1e-4:
        raise TransientError("invalid_tolerance", "relative_tolerance", tolerance,
                             "from 1e-10 to 1e-4, inclusive", unit="dimensionless")
    if type(max_evaluations) is not int or not 64 <= max_evaluations <= 100000:
        raise TransientError("invalid_budget", "max_evaluations", max_evaluations,
                             "an integer from 64 to 100000, inclusive", unit="")
    return tolerance


def _unconverged(max_evaluations):
    return TransientError("quadrature_not_converged", "max_evaluations", max_evaluations,
                          "enough evaluations to meet relative_tolerance", unit="")


def _bessel_pair(u):
    """Own J0/Y0 series (NIST DLMF 10.2.2/10.8.2), u<=sqrt(45)."""
    z, term, harmonic = u*u/4, 1.0, 0.0
    terms, harmonic_terms = [1.0], []
    for k in range(1, 80):
        term *= -z / (k*k)
        harmonic += 1/k
        terms.append(term)
        harmonic_terms.append(-harmonic*term)
        if abs(term) < 1e-18 and k > 3:
            break
    else:
        raise TransientError("bessel_not_converged", "u", u, "a converged Bessel series",
                             unit="dimensionless")
    j = fsum(terms)
    y = 2/pi*((log(u/2)+_GAMMA)*j+fsum(harmonic_terms))
    return j, y


def _quadrature(start, stop, relative_tolerance, max_evaluations):
    tol = _controls(relative_tolerance, max_evaluations)
    cache = {}
    width = None if stop is None else stop-start

    def f(v):
        if v in cache:
            return cache[v]
        if len(cache) >= max_evaluations:
            raise _unconverged(max_evaluations)
        u = exp(v)
        j, y = _bessel_pair(u)
        kernel = exp(-start*u*u)
        if width is not None:
            x = width*u*u
            kernel *= 1.0 if x == 0 else -expm1(-x)/x
        value = kernel/(j*j+y*y)
        if not isfinite(value) or value < 0:
            raise TransientError("numeric_range", "integrand", value,
                                 "a finite nonnegative value", unit="")
        cache[v] = value
        return value

    high = .5*log(45/start)
    values, errors = [], []
    # Seed panels prevent an adaptive rule from overlooking a narrow feature.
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
            refined = left+right
            difference = refined-coarse
            if abs(difference) <= 15*target:
                values.append(refined+difference/15)
                errors.append(abs(difference)/15)
            elif depth >= 24:
                raise _unconverged(max_evaluations)
            else:
                stack.append((m,b,fm,fr,fb,right,target/2,depth+1))
                stack.append((a,m,fa,fl,fm,left,target/2,depth+1))
    value = _result(_TAIL+_FACTOR*fsum(values), "rate_d")
    return value, _FACTOR*fsum(errors), len(cache)


@dataclass(frozen=True)
class RadialRate:
    """Dimensionless rate q_D at dimensionless time t_D."""

    time_d: float
    rate_d: float
    quadrature_error_estimate: float
    evaluations: int


@dataclass(frozen=True)
class RadialMeanRate:
    """Mean dimensionless rate over a dimensionless time interval."""

    start_time_d: float
    stop_time_d: float
    mean_rate_d: float
    quadrature_error_estimate: float
    evaluations: int


def radial_rate(t_d, *, relative_tolerance=1e-8, max_evaluations=20000):
    """Instantaneous flux at t_D, finite well radius, infinite outer domain.

    q_D=4/pi^2 * integral exp(-u^2*t_D)/(u*(J0(u)^2+Y0(u)^2)) du.
    Error estimate is quadrature only, not a rigorous total error bound.
    """
    t_d = _time(t_d, "time_d")
    value, error, count = _quadrature(t_d, None, relative_tolerance, max_evaluations)
    return RadialRate(t_d, value, error, count)


def interval_mean(start_t_d, stop_t_d, *, relative_tolerance=1e-8, max_evaluations=20000):
    """Mean flux over an explicit positive interval, both ends >=1; not q(t=0)."""
    start, stop = _time(start_t_d, "start_time_d"), _time(stop_t_d, "stop_time_d")
    if stop <= start:
        raise TransientError("invalid_interval", "stop_time_d", stop,
                             f"above start_time_d = {start!r}", unit="dimensionless")
    value, error, count = _quadrature(start, stop, relative_tolerance, max_evaluations)
    return RadialMeanRate(start, stop, value, error, count)


@dataclass(frozen=True)
class RadialSurfaceRate:
    """Surface rate at an elapsed time, with the dimensionless rate behind it."""

    elapsed_s: float
    radial: RadialRate
    surface_rate_m3_s: float


_SCALE_UNITS = {
    "permeability_m2": "m2", "thickness_m": "m", "viscosity_pa_s": "Pa*s",
    "porosity": "dimensionless", "total_compressibility_per_pa": "1/Pa", "well_radius_m": "m",
    "initial_pressure_pa": "Pa", "bottomhole_pressure_pa": "Pa",
    "formation_volume_factor_m3_m3": "m3/m3",
}


@dataclass(frozen=True, kw_only=True)
class RadialScales:
    """SI properties of one well that turn t_D and q_D into seconds and surface m3/s."""

    permeability_m2: float
    thickness_m: float
    viscosity_pa_s: float
    porosity: float
    total_compressibility_per_pa: float
    well_radius_m: float
    initial_pressure_pa: float
    bottomhole_pressure_pa: float
    formation_volume_factor_m3_m3: float

    def __post_init__(self):
        for name, unit in _SCALE_UNITS.items():
            object.__setattr__(self, name, _positive(getattr(self, name), name, unit))
        if self.porosity > 1:
            raise TransientError("invalid_domain", "porosity", self.porosity, "at most 1",
                                 unit="dimensionless")
        if self.initial_pressure_pa <= self.bottomhole_pressure_pa:
            raise TransientError("invalid_domain", "bottomhole_pressure_pa",
                                 self.bottomhole_pressure_pa,
                                 f"below initial_pressure_pa = {self.initial_pressure_pa!r} Pa",
                                 unit="Pa")
        c = Fraction(self.total_compressibility_per_pa)
        drawdown = Fraction(self.initial_pressure_pa)-Fraction(self.bottomhole_pressure_pa)
        if c*drawdown > Fraction(1,10):
            raise TransientError("invalid_domain", "total_compressibility_per_pa",
                                 self.total_compressibility_per_pa,
                                 "compressibility times drawdown "
                                 "(initial_pressure_pa - bottomhole_pressure_pa) at most 0.1",
                                 unit="1/Pa")
        # Validate scales now; no object with unusable physical scales is returned.
        self.time_scale_s
        self.surface_rate_scale_m3_s

    @property
    def time_scale_s(self):
        f = Fraction
        return _result(f(self.porosity)*f(self.viscosity_pa_s)*f(self.total_compressibility_per_pa)
                       *f(self.well_radius_m)**2/f(self.permeability_m2), "time_scale_s")

    @property
    def surface_rate_scale_m3_s(self):
        f = Fraction
        return _result(f(2*pi)*f(self.permeability_m2)*f(self.thickness_m)
                       *(f(self.initial_pressure_pa)-f(self.bottomhole_pressure_pa))
                       /(f(self.viscosity_pa_s)*f(self.formation_volume_factor_m3_m3)),
                       "surface_rate_scale_m3_s")
