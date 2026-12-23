"""Well closures a closed-tank fit accepts, and how each one takes a new J."""
from dataclasses import dataclass, replace
from fractions import Fraction

from ..._errors import WellkitError

from .fractured_linear_pss import FracturedLinearPSS
from .fractured_rectangle_pss import FracturedRectanglePSS
from .horizontal_anisotropic_pss import CenteredAnisotropicHorizontalPSS
from .horizontal_partial_pss import CenteredPartialHorizontalPSS
from .horizontal_pss import CenteredHorizontalPSS
from .pss_material_balance import pss_material_balance
from .vertical_pss import VerticalPSS
from .vertical_rectangle_pss import CenteredRectanglePSS


@dataclass(frozen=True)
class ConstantPSS:
    """A productivity index supplied by the caller."""
    productivity_m3_per_pa_s: float

    def forecast(self, times_s, **closure):
        return pss_material_balance(
            times_s, productivity_m3_per_pa_s=self.productivity_m3_per_pa_s, **closure)


# J is proportional to these inputs when they are scaled together. Anisotropy
# (kx/kz) and dimensionless fracture conductivity stay as supplied.
_SCALED = {
    VerticalPSS: ("permeability_m2",),
    CenteredRectanglePSS: ("permeability_m2",),
    CenteredHorizontalPSS: ("permeability_m2",),
    CenteredAnisotropicHorizontalPSS: ("permeability_x_m2", "permeability_z_m2"),
    CenteredPartialHorizontalPSS: ("permeability_m2",),
    FracturedLinearPSS: ("permeability_m2",),
    FracturedRectanglePSS: ("permeability_m2", "fracture_conductivity_m3"),
}
TANK_WELLS = (ConstantPSS, *_SCALED)


def scaled_names(geometry) -> tuple[str, ...]:
    """The inputs that change when ``geometry`` is given another J."""
    return ("productivity_m3_per_pa_s",) if type(geometry) is ConstantPSS else _SCALED[type(geometry)]


def with_productivity(geometry, productivity: float):
    """``geometry`` with the inputs that give it the requested J."""
    if type(geometry) is ConstantPSS:
        return replace(geometry, productivity_m3_per_pa_s=productivity)
    factor = Fraction(productivity)/Fraction(geometry.productivity_m3_per_pa_s)
    try:
        inputs = {name: float(Fraction(getattr(geometry, name))*factor)
                  for name in scaled_names(geometry)}
    except OverflowError as exc:
        raise WellkitError("numerical_domain", code="numerical_domain") from exc
    return replace(geometry, **inputs)
