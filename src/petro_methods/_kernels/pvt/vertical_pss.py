"""Finite-radius radial PSS productivity, composed with the public closed tank."""
from ..._errors import PetroMethodsError
from dataclasses import dataclass, field
from fractions import Fraction
from math import expm1, fsum, isfinite, log, log1p, pi

from .pss_material_balance import pss_material_balance


class VerticalPSSError(PetroMethodsError):
    """Invalid vertical geometry/context or numerical range, with stable code."""
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def _number(value, code):
    if type(value) not in (int,float):
        raise VerticalPSSError(code)
    try:
        value = float(value)
    except OverflowError as exc:
        raise VerticalPSSError(code) from exc
    if not isfinite(value):
        raise VerticalPSSError(code)
    return value


@dataclass(frozen=True)
class VerticalPSS:
    permeability_m2: float
    thickness_m: float
    viscosity_pa_s: float
    well_radius_m: float
    drainage_radius_m: float
    skin: float
    context: str
    permeability_unit: str
    length_unit: str
    viscosity_unit: str
    geometric_resistance: float = field(init=False)
    total_resistance: float = field(init=False)
    productivity_m3_per_pa_s: float = field(init=False)

    def __post_init__(self):
        if self.context != 'closed_disk_centered_single_phase_pss':
            raise VerticalPSSError('unsupported_context')
        if (self.permeability_unit,self.length_unit,self.viscosity_unit) != ('m2','m','Pa*s'):
            raise VerticalPSSError('unsupported_units')
        for name in ('permeability_m2','thickness_m','viscosity_pa_s','well_radius_m','drainage_radius_m'):
            value = _number(getattr(self,name),'invalid_'+name)
            if value <= 0:
                raise VerticalPSSError('invalid_'+name)
            object.__setattr__(self,name,value)
        skin = _number(self.skin,'invalid_skin')
        object.__setattr__(self,'skin',skin)
        rw,re = self.well_radius_m,self.drainage_radius_m
        if re <= rw:
            raise VerticalPSSError('invalid_radii')
        relative_gap = (re-rw)/rw
        logarithm = log1p(relative_gap) if isfinite(relative_gap) else log(re)-log(rw)
        z = -expm1(-2*logarithm)  # z = 1-(rw/re)**2, including close radii.
        if z <= .5:
            # Exact convergent series after subtracting the two canceling terms.
            geometric = fsum(z**n/(2*(n+2)) for n in range(1,81))
        else:
            geometric = (logarithm-z/2-z*z/4)/(z*z)
        total = float(Fraction(geometric)+Fraction(skin))
        if not isfinite(total) or total <= 0:
            raise VerticalPSSError('nonpositive_resistance')
        exact_j = (Fraction(2*pi)*Fraction(self.permeability_m2)*Fraction(self.thickness_m)
                   / (Fraction(self.viscosity_pa_s)*Fraction(total)))
        try:
            productivity = float(exact_j)
        except OverflowError as exc:
            raise VerticalPSSError('productivity_range') from exc
        if not isfinite(productivity) or productivity <= 0:
            raise VerticalPSSError('productivity_range')
        object.__setattr__(self,'geometric_resistance',geometric)
        object.__setattr__(self,'total_resistance',total)
        object.__setattr__(self,'productivity_m3_per_pa_s',productivity)

    def forecast(self, times_s, *, initial_pressure_pa, bottomhole_pressure_pa,
                 storage_m3_per_pa, pressure_unit, volume_unit, time_unit):
        """Use public #59 balance, with reservoir-condition volume and declared S.

        PSS radial resistance is a lumped closure, not a transient diffusion
        solution or an inferred storage/phase model. Times are elapsed seconds.
        """
        return pss_material_balance(
            times_s,initial_pressure_pa=initial_pressure_pa,
            bottomhole_pressure_pa=bottomhole_pressure_pa,
            storage_m3_per_pa=storage_m3_per_pa,
            productivity_m3_per_pa_s=self.productivity_m3_per_pa_s,
            pressure_unit=pressure_unit,volume_unit=volume_unit,time_unit=time_unit,
        )
