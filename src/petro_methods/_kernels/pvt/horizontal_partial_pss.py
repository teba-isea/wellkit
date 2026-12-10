"""Centered isotropic longitudinal partial penetration, Babu–Odeh Case 1 only."""
from ..._errors import PetroMethodsError
from dataclasses import dataclass, field
from fractions import Fraction
from math import isfinite, log, log1p, pi

from .horizontal_pss import CenteredHorizontalPSS, HorizontalPSSError
from .pss_material_balance import pss_material_balance


class PartialHorizontalPSSError(PetroMethodsError):
    """Rejected scope or numeric range; code is stable."""
    def __init__(self, code):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class CenteredPartialHorizontalPSS:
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
    penetration_ratio: float = field(init=False)
    restricted_entry_skin: float = field(init=False)
    full_penetration_resistance: float = field(init=False)
    resistance: float = field(init=False)
    productivity_m3_per_pa_s: float = field(init=False)

    def __post_init__(self):
        if self.context != 'babu_odeh_1989_case1_centered_isotropic_longitudinal_partial_pss_midpoint':
            raise PartialHorizontalPSSError('unsupported_context')
        # Explicit full-length reference geometry, not the actual well length.
        try:
            full = CenteredHorizontalPSS(
                permeability_m2=self.permeability_m2, viscosity_pa_s=self.viscosity_pa_s,
                box_x_m=self.box_x_m, box_y_m=self.box_y_m, thickness_m=self.thickness_m,
                well_length_m=self.box_y_m, well_radius_m=self.well_radius_m,
                context='babu_odeh_1989_centered_isotropic_full_penetration_pss',
                permeability_unit=self.permeability_unit, length_unit=self.length_unit,
                viscosity_unit=self.viscosity_unit,
            )
        except HorizontalPSSError as exc:
            raise PartialHorizontalPSSError(exc.code) from exc
        for name in ('permeability_m2','viscosity_pa_s','box_x_m','box_y_m',
                     'thickness_m','well_radius_m'):
            object.__setattr__(self,name,getattr(full,name))
        length = self.well_length_m
        if type(length) not in (int,float):
            raise PartialHorizontalPSSError('invalid_well_length_m')
        try:
            length = float(length)
        except OverflowError:
            raise PartialHorizontalPSSError('invalid_well_length_m') from None
        if not isfinite(length) or length <= 0:
            raise PartialHorizontalPSSError('invalid_well_length_m')
        object.__setattr__(self,'well_length_m',length)
        b, a, h = self.box_y_m, self.box_x_m, self.thickness_m
        penetration = Fraction(length)/Fraction(b)
        if not Fraction(1,2) <= penetration <= 1:
            raise PartialHorizontalPSSError('penetration_domain')
        # Original Case 1 in isotropy: a >= .75*b >= .75*h.
        if Fraction(a) < Fraction(3,4)*Fraction(b):
            raise PartialHorizontalPSSError('case1_domain')
        if length == b:
            skin = 0.0
            productivity = full.productivity_m3_per_pa_s
            resistance = full.resistance
        else:
            # d and q retain a strictly positive deficit even near L=b.
            d = float(1-penetration)
            q = float((1-penetration)/penetration)
            # Eq.8/9 symmetry at ymid=b/2: F(p/2)-F(1-p/2).
            # log1p form avoids subtracting nearly equal F values near p=1.
            difference = (d*(0.145+log(0.5)-0.137*(3+d*d)/4)
                          + 0.5*((1+d)*log1p(d)-(1-d)*log1p(-d)))
            pxyz = q*(-log(self.well_radius_m/h)-1.84)
            pxy = 2*(b/h)*(1+q)*difference
            skin = pxyz+pxy
            resistance = full.resistance+skin
            if not isfinite(skin) or skin <= 0 or not isfinite(resistance):
                raise PartialHorizontalPSSError('skin_range')
            exact = (Fraction(2*pi)*Fraction(self.permeability_m2)*Fraction(b)
                     /(Fraction(self.viscosity_pa_s)*Fraction(resistance)))
            try:
                productivity = float(exact)
            except OverflowError:
                raise PartialHorizontalPSSError('productivity_range') from None
            if not isfinite(productivity) or productivity <= 0:
                raise PartialHorizontalPSSError('productivity_range')
        for name,value in (('penetration_ratio',float(penetration)),
                           ('restricted_entry_skin',skin),
                           ('full_penetration_resistance',full.resistance),
                           ('resistance',resistance),
                           ('productivity_m3_per_pa_s',productivity)):
            object.__setattr__(self,name,value)

    def forecast(self, times_s, *, initial_pressure_pa, bottomhole_pressure_pa,
                 storage_m3_per_pa, pressure_unit, volume_unit, time_unit):
        """Quasi-static closure with representative pressure at the well midpoint."""
        return pss_material_balance(
            times_s, initial_pressure_pa=initial_pressure_pa,
            bottomhole_pressure_pa=bottomhole_pressure_pa,
            storage_m3_per_pa=storage_m3_per_pa,
            productivity_m3_per_pa_s=self.productivity_m3_per_pa_s,
            pressure_unit=pressure_unit, volume_unit=volume_unit, time_unit=time_unit,
        )
