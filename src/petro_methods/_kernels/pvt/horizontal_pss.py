"""Bounded Babu-Odeh centered isotropic full-penetration rectangular PSS closure."""
from ..._errors import PetroMethodsError
from dataclasses import dataclass, field
from fractions import Fraction
from math import isfinite, log, pi

from .pss_material_balance import pss_material_balance


class HorizontalPSSError(PetroMethodsError):
    """Rejected physical scope or numerical range; .code is stable."""
    def __init__(self, code):
        self.code=code
        super().__init__(code)


def _number(value,code):
    if type(value) not in (int,float):
        raise HorizontalPSSError(code)
    try:
        value=float(value)
    except OverflowError as exc:
        raise HorizontalPSSError(code) from exc
    if not isfinite(value) or value <= 0:
        raise HorizontalPSSError(code)
    return value


@dataclass(frozen=True)
class CenteredHorizontalPSS:
    permeability_m2: float
    viscosity_pa_s: float
    box_x_m: float
    box_y_m: float
    thickness_m: float
    well_length_m: float
    well_radius_m: float
    context: str
    permeability_unit: str
    length_unit: str
    viscosity_unit: str
    log_shape_factor: float = field(init=False)
    resistance: float = field(init=False)
    productivity_m3_per_pa_s: float = field(init=False)

    def __post_init__(self):
        if self.context != 'babu_odeh_1989_centered_isotropic_full_penetration_pss':
            raise HorizontalPSSError('unsupported_context')
        if (self.permeability_unit,self.length_unit,self.viscosity_unit) != ('m2','m','Pa*s'):
            raise HorizontalPSSError('unsupported_units')
        for name in ('permeability_m2','viscosity_pa_s','box_x_m','box_y_m',
                     'thickness_m','well_length_m','well_radius_m'):
            object.__setattr__(self,name,_number(getattr(self,name),'invalid_'+name))
        if self.well_length_m != self.box_y_m:
            raise HorizontalPSSError('unsupported_penetration')
        aspect=self.box_x_m/self.thickness_m
        if not 5 <= aspect <= 20:
            raise HorizontalPSSError('aspect_domain')
        if Fraction(self.box_y_m)/Fraction(self.thickness_m) < 10:
            raise HorizontalPSSError('length_domain')
        radius_ratio=self.well_radius_m/self.thickness_m
        if not 1e-6 <= radius_ratio <= 1e-3:
            raise HorizontalPSSError('radius_domain')
        # Original rounded Eq. 4 constants, specialized at x0=a/2, z0=h/2.
        log_shape=6.28*aspect/12-.5*log(aspect)-1.088
        # Eq. 3 with A=a*h, sR=0. Algebra cancels the half-log(aspect).
        resistance=-log(radius_ratio)+6.28*aspect/12-1.838
        exact=(Fraction(2*pi)*Fraction(self.permeability_m2)*Fraction(self.box_y_m)
               /(Fraction(self.viscosity_pa_s)*Fraction(resistance)))
        try:
            productivity=float(exact)
        except OverflowError as exc:
            raise HorizontalPSSError('productivity_range') from exc
        if not isfinite(productivity) or productivity <= 0:
            raise HorizontalPSSError('productivity_range')
        object.__setattr__(self,'log_shape_factor',log_shape)
        object.__setattr__(self,'resistance',resistance)
        object.__setattr__(self,'productivity_m3_per_pa_s',productivity)

    def forecast(self,times_s,*,initial_pressure_pa,bottomhole_pressure_pa,
                 storage_m3_per_pa,pressure_unit,volume_unit,time_unit):
        """Compose public closed-tank balance; no transient-PDE or surface-volume claim."""
        return pss_material_balance(
            times_s,initial_pressure_pa=initial_pressure_pa,
            bottomhole_pressure_pa=bottomhole_pressure_pa,
            storage_m3_per_pa=storage_m3_per_pa,
            productivity_m3_per_pa_s=self.productivity_m3_per_pa_s,
            pressure_unit=pressure_unit,volume_unit=volume_unit,time_unit=time_unit,
        )
