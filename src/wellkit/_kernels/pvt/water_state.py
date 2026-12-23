"""NaCl liquid viscosity and explicitly approximate undersaturated water state."""
from ..._errors import _number_text
from dataclasses import dataclass
from math import isfinite

from .water import WaterInputError, compressibility_above_bubble_point_osif
from .water_equilibrium import WaterEquilibrium, equilibrium_mccain_osif

__all__ = ['water_viscosity_kestin', 'WaterLiquidState', 'liquid_state']


def _number(value, field, lower, upper):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise WaterInputError('invalid_number', field, value, 'a finite real number')
    try:
        value = float(value)
    except (OverflowError, ValueError):
        raise WaterInputError('invalid_number', field, value, 'a finite real number') from None
    if not isfinite(value):
        raise WaterInputError('invalid_number', field, value, 'a finite real number')
    if not lower <= value <= upper:
        raise WaterInputError('invalid_domain', field, value, f'from {_number_text(lower)} to {_number_text(upper)}, inclusive')
    return value


def water_viscosity_kestin(*, temperature_c: float, pressure_mpa: float,
                           nacl_molality: float) -> float:
    """Methane-free NaCl dynamic viscosity, cP; Kestin et al. 1981 Eqs1–10.

    Deliberately bounded to 20–150 C, 1–30 MPa absolute, 0–5.4 mol NaCl/kg
    H2O. The pressure floor keeps this API within the liquid region without an
    implicit vapor-pressure correlation. This is not viscosity of dissolved gas.
    """
    t = _number(temperature_c, 'temperature_c', 20, 150)
    p = _number(pressure_mpa, 'pressure_mpa', 1, 30)
    m = _number(nacl_molality, 'nacl_molality', 0, 5.4)
    d = 20-t
    log_water_ratio = d*(1.2378+d*(-1.303e-3+d*(3.06e-6+d*2.55e-8)))/(96+t)
    a = m*(3.324e-2+m*(3.624e-3-m*1.879e-4))
    b = m*(-3.96e-2+m*(1.02e-2-m*7.02e-4))
    # Source tables and 1978 original specify 1002 microPa s = 1.002 cP.
    mu_zero_cp = 1.002*10**(a+(1+b)*log_water_ratio)
    beta_water = -1.297+t*(5.74e-2+t*(-6.97e-4+t*(4.47e-6-t*1.05e-8)))
    saturation_molality = 6.044+t*(2.8e-3+t*3.6e-5)
    r = m/saturation_molality
    reduced_beta = r*(2.5+r*(-2+r*.5))
    beta = beta_water+(.545+2.8e-3*t-beta_water)*reduced_beta
    # beta is GPa^-1, whereas pressure input is MPa.
    result = mu_zero_cp*(1+beta*p/1000)
    if not isfinite(result) or result <= 0:
        raise WaterInputError('numeric_range', 'viscosity_cp', result, 'finite and greater than 0')
    return result


water_viscosity_kestin.__module__ = "wellkit.fluids"
water_viscosity_kestin.__stability__ = "stable"


@dataclass(frozen=True)
class WaterLiquidState:
    equilibrium: WaterEquilibrium
    liquid_compressibility_per_psi: float
    viscosity_cp: float | None
    nacl_molality: float
    viscosity_basis: str = 'methane_free_nacl_surrogate'
    compressibility_side: str = 'liquid_right_at_pb'


def liquid_state(*, temperature_f, pressure_psia, salinity_weight_percent,
                 bubble_point_psia, salinity_basis, viscosity_basis) -> WaterLiquidState:
    """Compose #79 above/equal Pb with Osif Cw and acknowledged NaCl surrogate.

    200–250 F, 1000 <= Pb <= 5000 psia, Pb <= p <= 10000 psia, converted Osif
    salinity <=200000 mg/L. viscosity_cp is None above Kestin's 30 MPa. wt% denotes NaCl/(NaCl+water) for this API.
    Requires explicit surrogate acknowledgement; no below-Pb effective Cw/Bg.
    At Pb, Cw is the liquid derivative approached from above, not the saturated
    derivative of McCain's Eq49 approached from below.
    """
    if viscosity_basis != 'methane_free_nacl_surrogate':
        raise WaterInputError(
            'unsupported_viscosity_basis', 'viscosity_basis', viscosity_basis,
            'methane_free_nacl_surrogate',
        )
    # Exact psi definition in Pa (lb force uses standard gravity).
    psi_to_mpa = 0.45359237*9.80665/0.0254**2/1e6
    p = _number(pressure_psia, 'pressure_psia', 1000, 10000)
    pb = _number(bubble_point_psia, 'bubble_point_psia', 1000, 5000)
    if p < pb:
        raise WaterInputError(
            'unsupported_regime', 'pressure_psia', p,
            f'at least the bubble point, {_number_text(pb)} psia',
        )
    eq = equilibrium_mccain_osif(temperature_f=temperature_f, pressure_psia=p,
        salinity_weight_percent=salinity_weight_percent, bubble_point_psia=pb,
        salinity_basis=salinity_basis)
    # Adopt M(NaCl)=58.44277 g/mol; mass fraction -> mol/kg pure H2O.
    w = float(salinity_weight_percent)/100
    m = 1000*w/(58.44277*(1-w))
    mu = None if p > 30/psi_to_mpa else water_viscosity_kestin(
        temperature_c=(float(temperature_f)-32)*5/9,
        pressure_mpa=min(p*psi_to_mpa, 30), nacl_molality=m)
    cw = compressibility_above_bubble_point_osif(temperature_f=temperature_f,
        pressure_psia=p, salinity_mg_l=eq.salinity_mg_l, bubble_point_psia=pb)
    return WaterLiquidState(eq, cw, mu, m)
