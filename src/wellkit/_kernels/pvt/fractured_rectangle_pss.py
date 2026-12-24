"""Closed full-span rectangular fracture: coupled finite-conductivity PSS closure.

SI, two faces and two equal wings, isotropic matrix, zero fracture storage.
See specs/pvt-fractured-rectangle-pss.md for the boundary-value derivation.
"""
from dataclasses import dataclass, field
from fractions import Fraction
from math import exp, expm1, fsum, isfinite, log, pi

from .pss_material_balance import pss_material_balance
from .well_rejection import WellRejection, finite, number, ratio

__all__ = ['FracturedRectanglePSSError', 'FracturedRectanglePSS']

# Rounding of the inputs may put a well this far past a limit, as a fit does when it scales k.
SLACK = Fraction(1, 10**12)


class FracturedRectanglePSSError(WellRejection):
    """Rejected geometry, numerical window or representable range."""


def _representable(exact, code, name, unit):
    try:
        value = float(exact)
    except OverflowError:
        value = 0.0
    if not isfinite(value) or value <= 0:
        raise FracturedRectanglePSSError(code, f'{name} must round to a positive finite float',
                                         field=name, unit=unit)
    return value


def _psi_plus_gamma(a):
    """psi(1+a)+Euler gamma, positive a in the declared conductivity window.

    Recurrence to x>=16 and Bernoulli expansion through x^-14 (DLMF 5.11.2).
    For positive x the asymptotic remainder is bounded by the next term.
    """
    x = 1+a
    recurrence = []
    while x < 16:
        recurrence.append(-1/x)
        x += 1
    z = 1/(x*x)
    expansion = z*(-1/12+z*(1/120+z*(-1/252+z*(1/240+z*(-1/132+
                z*(691/32760-z/12))))))
    return fsum([log(x), -1/(2*x), expansion, 0.5772156649015328606,
                 *recurrence])


def _dimensionless_resistance(aspect, conductivity):
    # Sum 1/[c*pi^2*n^2+2*pi*n*tanh(pi*n*r)]. Sum the tanh=1
    # part analytically; the remaining positive correction decays exponentially.
    base = _psi_plus_gamma(2/(pi*conductivity))/(2*pi)
    correction = []
    for n in range(1, 33):
        v = pi*n
        decay = exp(-2*v*aspect)
        tanh = -expm1(-2*v*aspect)/(1+decay)
        one_minus_tanh = 2*decay/(1+decay)
        correction.append(2*one_minus_tanh /
                          (v*(conductivity*v+2*tanh)*(conductivity*v+2)))
    return fsum([aspect/12, base, *correction])


@dataclass(frozen=True)
class FracturedRectanglePSS:
    """PSS resistance and optional public tank composition, not transient flow.

    Rectangle [-L,L] normal to fracture x=0, [-H,H] along it, thickness h.
    Full fracture length 2H reaches both sealed ends; central well, two wings.
    fracture_conductivity_m3 = fracture permeability * aperture, not kf alone.
    Numerical window: 1/4<=L/H<=4, 1/100<=kf*w/(k*H)<=1e6.
    """
    permeability_m2: float
    fracture_conductivity_m3: float
    half_width_m: float
    half_length_m: float
    thickness_m: float
    viscosity_pa_s: float
    context: str
    permeability_unit: str
    fracture_conductivity_unit: str
    length_unit: str
    viscosity_unit: str
    aspect_ratio: float = field(init=False)
    dimensionless_conductivity: float = field(init=False)
    dimensionless_resistance: float = field(init=False)
    resistance_pa_s_per_m3: float = field(init=False)
    productivity_m3_per_pa_s: float = field(init=False)

    def __post_init__(self):
        if self.context != 'closed_rectangle_full_span_finite_conductivity_pss':
            raise FracturedRectanglePSSError('unsupported_context')
        if (self.permeability_unit, self.fracture_conductivity_unit,
                self.length_unit, self.viscosity_unit) != ('m2', 'm3', 'm', 'Pa*s'):
            raise FracturedRectanglePSSError('unsupported_units')
        for name, unit in (('permeability_m2', 'm2'), ('fracture_conductivity_m3', 'm3'),
                           ('half_width_m', 'm'), ('half_length_m', 'm'), ('thickness_m', 'm'),
                           ('viscosity_pa_s', 'Pa*s')):
            object.__setattr__(self, name, number(getattr(self, name), FracturedRectanglePSSError,
                                                  name, unit))
        k = Fraction(self.permeability_m2)
        h = Fraction(self.thickness_m)
        H = Fraction(self.half_length_m)
        aspect = Fraction(self.half_width_m)/H
        conductivity = Fraction(self.fracture_conductivity_m3)/(k*H)
        # Exact ratios of the supplied floats; not clipped.
        if not Fraction(1, 4)*(1-SLACK) <= aspect <= 4*(1+SLACK):
            raise FracturedRectanglePSSError('aspect_domain',
                f'half_width_m / half_length_m must be from 0.25 to 4, got {ratio(aspect)}',
                field='half_width_m', value=finite(ratio(aspect)), unit='dimensionless',
                limit=[0.25, 4])
        if not Fraction(1, 100)*(1-SLACK) <= conductivity <= 10**6*(1+SLACK):
            raise FracturedRectanglePSSError('conductivity_domain',
                'fracture_conductivity_m3 / (permeability_m2 * half_length_m) must be from 0.01 '
                f'to 1e+06, got {ratio(conductivity)}', field='fracture_conductivity_m3',
                value=finite(ratio(conductivity)), unit='dimensionless', limit=[0.01, 10**6])
        r, c = float(aspect), float(conductivity)
        b = _dimensionless_resistance(r, c)
        resistance = Fraction(self.viscosity_pa_s)*Fraction(b)/(k*h)
        object.__setattr__(self, 'aspect_ratio', r)
        object.__setattr__(self, 'dimensionless_conductivity', c)
        object.__setattr__(self, 'dimensionless_resistance', b)
        for name, exact, code, unit in (
                ('resistance_pa_s_per_m3', resistance, 'resistance_range', 'Pa*s/m3'),
                ('productivity_m3_per_pa_s', 1/resistance, 'productivity_range', 'm3/(Pa*s)')):
            object.__setattr__(self, name, _representable(exact, code, name, unit))

    def forecast(self, times_s, *, initial_pressure_pa, bottomhole_pressure_pa,
                 storage_m3_per_pa, pressure_unit, volume_unit, time_unit):
        """Constant-J PSS shape approximation with explicit TOTAL storage.

        Reservoir-condition m3, Pa absolute, elapsed s. No start-of-PSS prediction,
        fracture storage, transient bilinear kernel, PVT or surface conversion.
        """
        return pss_material_balance(
            times_s, initial_pressure_pa=initial_pressure_pa,
            bottomhole_pressure_pa=bottomhole_pressure_pa,
            storage_m3_per_pa=storage_m3_per_pa,
            productivity_m3_per_pa_s=self.productivity_m3_per_pa_s,
            pressure_unit=pressure_unit, volume_unit=volume_unit, time_unit=time_unit,
        )
