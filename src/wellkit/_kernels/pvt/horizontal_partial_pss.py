"""Centered isotropic longitudinal partial penetration, Babu–Odeh Case 1 only."""
from dataclasses import dataclass, field
from fractions import Fraction
from math import isfinite, log, log1p, pi

from .horizontal_pss import CenteredHorizontalPSS, HorizontalPSSError
from .pss_material_balance import pss_material_balance
from .well_rejection import WellRejection, finite, number
from .well_rejection import ratio as shown_ratio


class PartialHorizontalPSSError(WellRejection):
    """Rejected scope or numeric range; code is stable."""


def _outside_range():
    return PartialHorizontalPSSError(
        'productivity_range', 'productivity_m3_per_pa_s must round to a positive finite float',
        field='productivity_m3_per_pa_s', unit='m3/(Pa*s)')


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
    total_resistance: float = field(init=False)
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
            error = PartialHorizontalPSSError(exc.code)
            error.args, error.field, error.context = exc.args, exc.field, exc.context
            raise error from exc
        for name in ('permeability_m2','viscosity_pa_s','box_x_m','box_y_m',
                     'thickness_m','well_radius_m'):
            object.__setattr__(self,name,getattr(full,name))
        length = number(self.well_length_m,PartialHorizontalPSSError,'well_length_m','m')
        object.__setattr__(self,'well_length_m',length)
        b, a, h = self.box_y_m, self.box_x_m, self.thickness_m
        penetration = Fraction(length)/Fraction(b)
        if not Fraction(1,2) <= penetration <= 1:
            raise PartialHorizontalPSSError('penetration_domain',
                f'well_length_m / box_y_m must be from 0.5 to 1, got {shown_ratio(penetration)}',
                field='well_length_m', value=finite(shown_ratio(penetration)),
                unit='dimensionless', limit=[0.5, 1])
        # Original Case 1 in isotropy: a >= .75*b >= .75*h.
        if Fraction(a) < Fraction(3,4)*Fraction(b):
            raise PartialHorizontalPSSError('case1_domain',
                f'box_x_m must be at least 0.75 * box_y_m = {0.75*b} m, got {a} m',
                field='box_x_m', value=a, unit='m', limit=0.75*b)
        if length == b:
            skin = 0.0
            productivity = full.productivity_m3_per_pa_s
            resistance = full.total_resistance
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
            resistance = full.total_resistance+skin
            if not isfinite(skin) or skin <= 0 or not isfinite(resistance):
                raise PartialHorizontalPSSError('skin_range',
                    f'restricted_entry_skin must be finite and > 0, got {skin}',
                    field='well_length_m', value=finite(skin), unit='dimensionless', limit=0.0)
            exact = (Fraction(2*pi)*Fraction(self.permeability_m2)*Fraction(b)
                     /(Fraction(self.viscosity_pa_s)*Fraction(resistance)))
            try:
                productivity = float(exact)
            except OverflowError:
                raise _outside_range() from None
            if not isfinite(productivity) or productivity <= 0:
                raise _outside_range()
        for name,value in (('penetration_ratio',float(penetration)),
                           ('restricted_entry_skin',skin),
                           ('full_penetration_resistance',full.total_resistance),
                           ('total_resistance',resistance),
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
