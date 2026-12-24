"""State of a gas with CO2, H2S and N2 from its gravity: Wichert and Aziz (1972).

Equations, constants, evidence and limits: specs/pvt-sour-gas.md.
"""
from dataclasses import dataclass
import math

from ..._errors import _ValueRejection, _number_text
from .gas_gravity import GasGravityInputError, _sutton, bg_from_z
from .gas_state import _kareem_slope
from .gas_transport import (
    VISCOSITY_DOMAIN, GasTransportInputError, cg_from_z_derivative, density_from_z,
    viscosity_lee1966,
)
from .gas_z import GasZInputError, z_kareem

# Critical temperature in degR, critical pressure in psia and molar mass in g/mol.
_KPA_PSI = 6.894757293168361
CARBON_DIOXIDE = (304.1282 * 1.8, 7377.3 / _KPA_PSI, 44.0098)
HYDROGEN_SULFIDE = (373.1 * 1.8, 8999.0 / _KPA_PSI, 34.08088)
NITROGEN = (126.192 * 1.8, 3395.8 / _KPA_PSI, 28.01348)

# Highest fractions and extremes of the state in the measurements the function answers.
FRACTION_LIMITS = {"co2_mole_fraction": 0.545, "h2s_mole_fraction": 0.514,
                   "n2_mole_fraction": 0.252}
ACID_LIMIT, IMPURITY_LIMIT = 0.557, 0.583
STATE_LIMITS = {"pressure_psia": (154.0, 7026.0), "temperature_rankine": (499.67, 759.67)}
GRAVITY_LIMITS = (0.55, 1.6)
# Measurements of viscosity exist up to these, and none for a gas with H2S.
VISCOSITY_FRACTIONS = {"co2_mole_fraction": 0.1, "h2s_mole_fraction": 0.0,
                       "n2_mole_fraction": 0.1}


class SourGasInputError(_ValueRejection):
    """A value outside the measurements, or not a number."""


@dataclass(frozen=True)
class SourGasState:
    pressure_psia: float
    temperature_rankine: float
    gas_specific_gravity_air: float
    co2_mole_fraction: float
    h2s_mole_fraction: float
    n2_mole_fraction: float
    hydrocarbon_specific_gravity: float
    molar_mass_g_mol: float
    wichert_aziz_adjustment_r: float
    pseudocritical_pressure_psia: float
    pseudocritical_temperature_rankine: float
    pressure_reduced: float
    temperature_reduced: float
    z_factor: float
    dz_dp_per_psi: float
    bg_rcf_scf: float
    bg_rb_scf: float
    density_lbm_ft3: float
    density_g_cm3: float
    viscosity_cp: float | None
    cg_per_psi: float
    viscosity_outside: tuple[str, ...]


def _number(field, value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SourGasInputError("invalid_number", field, value, "a finite real number")
    try:
        value = float(value)
    except OverflowError:
        value = math.inf
    if not math.isfinite(value):
        raise SourGasInputError("invalid_number", field, value, "a finite real number")
    return value


def _within(field, value, low, high, note=""):
    if not low <= value <= high:
        raise SourGasInputError(
            "invalid_domain", field, value,
            f"from {_number_text(low)} to {_number_text(high)}, inclusive{note}")


def _pseudocritical_sour(gravity, co2, h2s, n2, *, air_molar_mass):
    """Hydrocarbon gravity, epsilon, and the corrected Tpc [degR] and ppc [psia].

    Sutton gives the pseudocriticals of the hydrocarbon part, and Kay's rule joins it with
    the other three gases before the Wichert and Aziz adjustment.
    """
    parts = ((co2, CARBON_DIOXIDE), (h2s, HYDROGEN_SULFIDE), (n2, NITROGEN))
    rest = 1 - (co2 + h2s + n2)
    hydrocarbon = (gravity - sum(y * gas[2] for y, gas in parts) / air_molar_mass) / rest
    _within("hydrocarbon_specific_gravity", hydrocarbon, *GRAVITY_LIMITS,
            "; it is the gravity left for the hydrocarbons once CO2, H2S and N2 are taken out "
            "of the gravity of the whole gas")
    sutton = _sutton(hydrocarbon)
    temperature = rest * sutton.temperature_rankine + sum(y * gas[0] for y, gas in parts)
    pressure = rest * sutton.pressure_psia + sum(y * gas[1] for y, gas in parts)
    adjustment, corrected, corrected_pressure = _wichert_aziz(temperature, pressure, co2, h2s)
    return hydrocarbon, adjustment, corrected, corrected_pressure


def _wichert_aziz(temperature, pressure, co2, h2s):
    """Epsilon [degR] and the adjusted pseudocritical temperature and pressure."""
    acid = co2 + h2s
    adjustment = 120 * (acid**0.9 - acid**1.6) + 15 * (h2s**0.5 - h2s**4)
    corrected = temperature - adjustment
    return (adjustment, corrected,
            pressure * corrected / (temperature + h2s * (1 - h2s) * adjustment))


def sour_gas_state(*, gas_specific_gravity_air, co2_mole_fraction, h2s_mole_fraction,
                   n2_mole_fraction, air_molar_mass_g_mol, pressure_psia, temperature_rankine,
                   standard_pressure_psia, standard_temperature_rankine,
                   standard_z_factor) -> SourGasState:
    """Z, Bg, density, Cg and, where measured, Lee viscosity of the whole gas."""
    gravity = _number("gas_specific_gravity_air", gas_specific_gravity_air)
    fractions = {name: _number(name, value) for name, value in (
        ("co2_mole_fraction", co2_mole_fraction), ("h2s_mole_fraction", h2s_mole_fraction),
        ("n2_mole_fraction", n2_mole_fraction))}
    co2, h2s, n2 = fractions.values()
    air = _number("air_molar_mass_g_mol", air_molar_mass_g_mol)
    state = {"pressure_psia": _number("pressure_psia", pressure_psia),
             "temperature_rankine": _number("temperature_rankine", temperature_rankine)}
    for name, value in fractions.items():
        _within(name, value, 0.0, FRACTION_LIMITS[name])
    _within("co2_mole_fraction + h2s_mole_fraction", co2 + h2s, 0.0, ACID_LIMIT)
    _within("co2_mole_fraction + h2s_mole_fraction + n2_mole_fraction", co2 + h2s + n2, 0.0,
            IMPURITY_LIMIT)
    _within("air_molar_mass_g_mol", air, 28.964, 29.0)
    for name, value in state.items():
        _within(name, value, *STATE_LIMITS[name])
    pressure, temperature = state.values()
    mass = gravity * air
    hydrocarbon, adjustment, critical_temperature, critical_pressure = _pseudocritical_sour(
        gravity, co2, h2s, n2, air_molar_mass=air)
    reduced = pressure / critical_pressure, temperature / critical_temperature
    outside = tuple(
        [name for name, high in VISCOSITY_FRACTIONS.items() if fractions[name] > high]
        + [name for name, (low, high) in VISCOSITY_DOMAIN.items()
           if not low <= (state | {"molar_mass_g_mol": mass})[name] <= high])
    try:
        # These kernels ask for a dry sweet gas so that nobody forgets the correction. Here
        # it is already in the reduced state, and the molar mass is that of the whole gas.
        z = z_kareem(pressure_reduced=reduced[0], temperature_reduced=reduced[1],
                     dry_hydrocarbon_gas=True)
        slope = _kareem_slope(*reduced, critical_pressure, z)
        density = density_from_z(
            pressure_psia=pressure, temperature_rankine=temperature, z_factor=z,
            molar_mass_g_mol=mass, dry_sweet_hydrocarbon_gas=True)
        metric = density * .45359237 / .3048**3 / 1000
        viscosity = None if outside else viscosity_lee1966(
            pressure_psia=pressure, temperature_rankine=temperature, molar_mass_g_mol=mass,
            density_g_cm3=metric, dry_sweet_hydrocarbon_gas=True)
        compressibility = cg_from_z_derivative(
            pressure_psia=pressure, z_factor=z, dz_dp_per_psi=slope,
            dry_sweet_hydrocarbon_gas=True)
        volume = bg_from_z(
            pressure_psia=pressure, temperature_rankine=temperature, z_factor=z,
            standard_pressure_psia=standard_pressure_psia,
            standard_temperature_rankine=standard_temperature_rankine,
            standard_z_factor=standard_z_factor, dry_hydrocarbon_gas=True)
    except (GasGravityInputError, GasTransportInputError, GasZInputError) as error:
        expected = error.expected
        origin = {"pressure_reduced": ("pressure", pressure, critical_pressure),
                  "temperature_reduced": ("absolute temperature", temperature,
                                          critical_temperature)}
        if error.field in origin:
            name, value, divisor = origin[error.field]
            expected = (f"{expected}; it is the {name} {_number_text(value)} over the corrected "
                        f"pseudocritical {name.split()[-1]} {_number_text(divisor)}")
        raise SourGasInputError(error.code, error.field, error.value, expected,
                                unit=error.unit) from error
    return SourGasState(
        pressure, temperature, gravity, co2, h2s, n2, hydrocarbon, mass, adjustment,
        critical_pressure, critical_temperature, *reduced, z, slope, volume.bg_rcf_scf,
        volume.bg_rb_scf, density, metric, viscosity, compressibility, outside)
