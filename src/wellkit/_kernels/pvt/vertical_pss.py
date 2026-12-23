"""Finite-radius radial PSS productivity, composed with the public closed tank."""
from dataclasses import dataclass, field
from fractions import Fraction
from math import expm1, fsum, isfinite, log, log1p, pi

from .pss_material_balance import pss_material_balance
from .well_rejection import WellRejection, finite, number


class VerticalPSSError(WellRejection):
    """Invalid vertical geometry/context or numerical range, with stable code."""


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
        for name, unit in (('permeability_m2','m2'),('thickness_m','m'),('viscosity_pa_s','Pa*s'),
                           ('well_radius_m','m'),('drainage_radius_m','m')):
            object.__setattr__(self,name,number(getattr(self,name),VerticalPSSError,name,unit))
        skin = number(self.skin,VerticalPSSError,'skin','dimensionless',positive=False)
        object.__setattr__(self,'skin',skin)
        rw,re = self.well_radius_m,self.drainage_radius_m
        if re <= rw:
            raise VerticalPSSError('invalid_radii',
                f'drainage_radius_m must be above well_radius_m = {rw} m, got {re} m',
                field='drainage_radius_m', value=re, unit='m', limit=rw)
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
            raise VerticalPSSError('nonpositive_resistance',
                f'geometric resistance plus skin must be finite and > 0, got {total}',
                field='skin', value=finite(total), unit='dimensionless', limit=0.0)
        exact_j = (Fraction(2*pi)*Fraction(self.permeability_m2)*Fraction(self.thickness_m)
                   / (Fraction(self.viscosity_pa_s)*Fraction(total)))
        try:
            productivity = float(exact_j)
        except OverflowError:
            productivity = 0.0
        if not isfinite(productivity) or productivity <= 0:
            raise VerticalPSSError('productivity_range',
                'productivity_m3_per_pa_s must round to a positive finite float',
                field='productivity_m3_per_pa_s', unit='m3/(Pa*s)')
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
