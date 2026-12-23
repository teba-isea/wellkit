"""NaCl liquid viscosity and explicitly approximate undersaturated water state."""
from ..._errors import _number_text
from dataclasses import dataclass
from math import exp, inf, isfinite, log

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


# Haas 1976, USGS Bulletin 1421-A, pp. A4-A8: vapour pressure of NaCl solutions.
def _nacl_vapor_pressure_mpa(t, m):
    """Vapour pressure in MPa at t in C and m in mol NaCl/kg H2O."""
    a = 1+m*(5.93582e-6+m*(-5.19386e-5+m*1.23156e-5))
    b = m*(1.15420e-6+m*(1.41254e-7+m*(-1.92476e-8+m*(-1.70717e-9+m*1.05390e-10))))
    kelvin = t+273.15
    # Temperature at which pure water has the same vapour pressure.
    z = exp(log(kelvin)/(a+b*kelvin))+.01
    w = z*z-293700
    y = 647.27-(z-.01)
    log_bar = (12.50849-4616.913/z+3.193455e-4*w/z*(10**(1.1965e-11*w*w)-1)
               -1.013137e-2*10**(-5.7148e-3*y**1.25))
    return exp(log_bar)/10


def water_viscosity_kestin(*, temperature_c: float, pressure_mpa: float,
                           nacl_molality: float,
                           extrapolate_beyond_measurements: bool = False) -> float:
    """Methane-free NaCl dynamic viscosity, cP; Kestin et al. 1981 Eqs1–10.

    20–150 C and 0–6 mol NaCl/kg H2O. Absolute pressure from p*, the higher of
    0.1 MPa and the vapour pressure of the solution (Haas 1976), to 35 MPa.
    The measurements end at 30 MPa and 5.4 mol/kg. Beyond either, the authors'
    tables extrapolate and give no separate uncertainty, so the call needs
    ``extrapolate_beyond_measurements=True``. This is not viscosity of
    dissolved gas.
    """
    t = _number(temperature_c, 'temperature_c', 20, 150)
    m = _number(nacl_molality, 'nacl_molality', 0, 6)
    floor = max(.1, _nacl_vapor_pressure_mpa(t, m))
    p = _number(pressure_mpa, 'pressure_mpa', -inf, inf)
    if not floor <= p <= 35:
        raise WaterInputError(
            'invalid_domain', 'pressure_mpa', p,
            f'from {_number_text(floor)} to 35, inclusive; the lower end is 0.1 MPa or the '
            'vapour pressure of the solution (Haas 1976), whichever is higher')
    if type(extrapolate_beyond_measurements) is not bool:
        raise WaterInputError('invalid_option', 'extrapolate_beyond_measurements',
                              extrapolate_beyond_measurements, 'True or False')
    if not extrapolate_beyond_measurements:
        for field, value, measured, tabulated, unit in (
                ('pressure_mpa', p, 30, 35, 'MPa'),
                ('nacl_molality', m, 5.4, 6, 'mol/kg')):
            if value > measured:
                raise WaterInputError(
                    'extrapolation_required', field, value,
                    f'at most {_number_text(measured)} {unit}, where the measurements end; '
                    f"the authors' tables extrapolate to {_number_text(tabulated)} {unit}; "
                    'pass extrapolate_beyond_measurements=True to use that range')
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
