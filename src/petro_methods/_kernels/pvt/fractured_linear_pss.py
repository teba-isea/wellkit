"""Infinite-conductivity full fracture between two equal closed linear PSS slabs."""
from ..._errors import PetroMethodsError
from dataclasses import dataclass, field
from fractions import Fraction
from math import isfinite

from .pss_material_balance import pss_material_balance

__all__ = ["FracturedLinearPSSError", "FracturedLinearPSS"]


class FracturedLinearPSSError(PetroMethodsError):
    """Rejected geometry, context or numerical range, with a stable code."""
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def _positive(value, code):
    if type(value) not in (int, float):
        raise FracturedLinearPSSError(code)
    try:
        value = float(value)
    except OverflowError as exc:
        raise FracturedLinearPSSError(code) from exc
    if not isfinite(value) or value <= 0:
        raise FracturedLinearPSSError(code)
    return value


def _representable(exact, code):
    try:
        value = float(exact)
    except OverflowError as exc:
        raise FracturedLinearPSSError(code) from exc
    if not isfinite(value) or value <= 0:
        raise FracturedLinearPSSError(code)
    return value


@dataclass(frozen=True)
class FracturedLinearPSS:
    permeability_m2: float
    area_per_side_m2: float
    half_spacing_m: float
    viscosity_pa_s: float
    context: str
    permeability_unit: str
    area_unit: str
    length_unit: str
    viscosity_unit: str
    resistance_per_side_pa_s_per_m3: float = field(init=False)
    resistance_pa_s_per_m3: float = field(init=False)
    productivity_m3_per_pa_s: float = field(init=False)

    def __post_init__(self):
        if self.context != 'closed_equal_slabs_infinite_conductivity_linear_pss':
            raise FracturedLinearPSSError('unsupported_context')
        if (self.permeability_unit, self.area_unit, self.length_unit, self.viscosity_unit) != ('m2', 'm2', 'm', 'Pa*s'):
            raise FracturedLinearPSSError('unsupported_units')
        for name in ('permeability_m2', 'area_per_side_m2', 'half_spacing_m', 'viscosity_pa_s'):
            object.__setattr__(self, name, _positive(getattr(self, name), 'invalid_'+name))
        k = Fraction(self.permeability_m2)
        area = Fraction(self.area_per_side_m2)
        length = Fraction(self.half_spacing_m)
        viscosity = Fraction(self.viscosity_pa_s)
        # q_side(x)=q_side(0)*(1-x/L); spatial averaging gives R_side=mu*L/(3*k*A).
        # The two equal sides feed a common uniform fracture pressure in parallel.
        side = viscosity*length/(3*k*area)
        total = side/2
        object.__setattr__(self, 'resistance_per_side_pa_s_per_m3',
                           _representable(side, 'resistance_range'))
        object.__setattr__(self, 'resistance_pa_s_per_m3',
                           _representable(total, 'resistance_range'))
        object.__setattr__(self, 'productivity_m3_per_pa_s',
                           _representable(1/total, 'productivity_range'))

    def forecast(self, times_s, *, initial_pressure_pa, bottomhole_pressure_pa,
                 storage_m3_per_pa, pressure_unit, volume_unit, time_unit):
        """Compose public #59 with total J and caller-declared total storage S.

        Reservoir-condition m3, Pa absolute, elapsed seconds; no inferred storage,
        PVT conversion, transient diffusivity solution, skin or fracture pressure loss.
        """
        return pss_material_balance(
            times_s, initial_pressure_pa=initial_pressure_pa,
            bottomhole_pressure_pa=bottomhole_pressure_pa,
            storage_m3_per_pa=storage_m3_per_pa,
            productivity_m3_per_pa_s=self.productivity_m3_per_pa_s,
            pressure_unit=pressure_unit, volume_unit=volume_unit, time_unit=time_unit,
        )
