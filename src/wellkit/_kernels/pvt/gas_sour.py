"""State of a gas with CO2, H2S and N2 from its gravity: Wichert and Aziz (1972).

Equations, constants, evidence and limits: specs/pvt-sour-gas.md.
"""
from dataclasses import dataclass
import math

from ..._errors import _ValueRejection, _number_text
from .gas_gravity import GasGravityInputError, _sutton, bg_from_z
from .gas_state import _kareem_slope
from .gas_transport import GasTransportInputError, cg_from_z_derivative, density_from_z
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


# Where viscosity with CO2 or N2 is answered: the fractions measured, and the molar mass and
# temperatures of the Lee data.
VISCOSITY_MOST_IMPURITY = 0.10
VISCOSITY_MOLAR_MASS = (16.6, 22.31)
VISCOSITY_TEMPERATURE_F = (100.0, 340.0)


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
    cg_per_psi: float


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
    """Z, Bg, density and Cg of the whole gas."""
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
    try:
        # These kernels ask for a dry sweet gas so that nobody forgets the correction. Here
        # it is already in the reduced state, and the molar mass is that of the whole gas.
        z = z_kareem(lowest_reduced_pressure=0.2,
                     pressure_reduced=reduced[0], temperature_reduced=reduced[1],
                     dry_hydrocarbon_gas=True)
        slope = _kareem_slope(*reduced, critical_pressure, z)
        density = density_from_z(
            pressure_psia=pressure, temperature_rankine=temperature, z_factor=z,
            molar_mass_g_mol=mass, dry_sweet_hydrocarbon_gas=True)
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
        volume.bg_rb_scf, density, compressibility)


def viscosity_unavailable(state: SourGasState, temperature_f: float) -> str | None:
    """Why no viscosity is given for this state, or None when one is."""
    co2, h2s, n2 = state.co2_mole_fraction, state.h2s_mole_fraction, state.n2_mole_fraction
    if h2s > 0:
        return "no measured viscosity of a gas with H2S was found"
    if co2 + n2 == 0:
        return "for a sweet gas use gas_from_gravity"
    parts = []
    if co2 + n2 > VISCOSITY_MOST_IMPURITY:
        parts.append(f"CO2 and N2 above {VISCOSITY_MOST_IMPURITY} together")
    low, high = VISCOSITY_MOLAR_MASS
    if not low <= state.molar_mass_g_mol <= high:
        parts.append(f"molar mass outside {low} to {high} g/mol")
    low, high = VISCOSITY_TEMPERATURE_F
    if not low <= temperature_f <= high:
        parts.append(f"temperature outside {low:g} to {high:g} degF")
    return "; ".join(parts) or None


def viscosity_outside(state: SourGasState, temperature_f: float) -> tuple[str, ...]:
    """What lies beyond the measured gases: methane with N2 or CO2, 5000-7000 psia, to 300 degF."""
    return tuple(name for name, beyond in (
        ("pressure_psia", not 5000.0 <= state.pressure_psia <= STATE_LIMITS["pressure_psia"][1]),
        ("temperature_f", temperature_f > 300.0),
        ("hydrocarbon_specific_gravity", state.hydrocarbon_specific_gravity > 0.56)) if beyond)


def viscosity_elsharkawy2006(state: SourGasState) -> float:
    """Elsharkawy (2006), Lee form plus a CO2 term, cP. Sources: specs/pvt-sour-gas.md."""
    mass, t = state.molar_mass_g_mol, state.temperature_rankine
    density = state.density_lbm_ft3 / 62.42796  # g/cm3
    k = (9.379 + 0.01607 * mass) * t**1.5 / (209.2 + 19.26 * mass + t)
    x = 3.448 + 986.4 / t + 0.01009 * mass
    carbon_dioxide = state.co2_mole_fraction * (
        6.4366e-3 * math.log10(state.gas_specific_gravity_air) + 6.7255e-3)
    return 1e-4 * k * math.exp(x * density ** (2.447 - 0.224 * x)) + carbon_dioxide
