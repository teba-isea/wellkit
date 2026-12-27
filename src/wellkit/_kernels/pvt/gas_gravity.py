"""Gravity-based pseudocritical properties: McCain 1991, eqs. 23–25."""
from ..._errors import _ValueRejection

from dataclasses import dataclass
import math


class GasGravityInputError(_ValueRejection):
    """Invalid gas-gravity input, with stable code and field attributes."""



@dataclass(frozen=True)
class PseudocriticalProperties:
    pressure_psia: float
    temperature_rankine: float


@dataclass(frozen=True)
class PseudoreducedState:
    pressure_reduced: float
    temperature_reduced: float


def _number(value, field):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise GasGravityInputError("invalid_number", field, value, 'a finite real number')
    try:
        value = float(value)
    except (ValueError, OverflowError):
        raise GasGravityInputError("invalid_number", field, value, 'a finite real number') from None
    if not math.isfinite(value):
        raise GasGravityInputError("invalid_number", field, value, 'a finite real number')
    return value


LOWEST_GAS_GRAVITY = 0.553


def _sutton(gravity):
    return PseudocriticalProperties(
        756.8 - 131.0*gravity - 3.6*gravity**2,
        169.2 + 349.5*gravity - 74.0*gravity**2,
    )


def _pseudocritical(gravity, dry_hydrocarbon_gas):
    # Sutton's data range as reprinted by Blasingame (1988), p. A-6, is 0.57-1.68. The floor
    # reaches pure methane (0.554), checked against a reference equation of state.
    if not LOWEST_GAS_GRAVITY <= gravity <= 1.68:
        raise GasGravityInputError(
            "invalid_domain", "gas_specific_gravity_air", gravity,
            'from 0.553 to 1.68, inclusive',
        )
    if dry_hydrocarbon_gas is not True:
        raise GasGravityInputError("unsupported_gas", "dry_hydrocarbon_gas", dry_hydrocarbon_gas, 'True')
    return _sutton(gravity)


def pseudocritical_mccain(*, gas_specific_gravity_air: float,
                         dry_hydrocarbon_gas: bool) -> PseudocriticalProperties:
    """Return Ppc [psia], Tpc [°R] using McCain's printed Sutton correlations.

    Gravity is relative to air=1; the admitted subset is 0.553–1.68 inclusive.
    Requires a dry hydrocarbon gas, without nonhydrocarbon corrections.
    No physical critical point, Z, phase state or standard volume is predicted.
    """
    gravity = _number(gas_specific_gravity_air, "gas_specific_gravity_air")
    return _pseudocritical(gravity, dry_hydrocarbon_gas)


def pseudoreduced_mccain(*, gas_specific_gravity_air: float,
                        dry_hydrocarbon_gas: bool, pressure_psia: float,
                        temperature_rankine: float) -> PseudoreducedState:
    """Return p/Ppc and T/Tpc, with positive absolute p and T.

    This is an algebraic coordinate transformation, not a Z or phase model;
    no downstream correlation's admissible reduced-state range is implied.
    """
    gravity = _number(gas_specific_gravity_air, "gas_specific_gravity_air")
    p = _number(pressure_psia, "pressure_psia")
    t = _number(temperature_rankine, "temperature_rankine")
    critical = _pseudocritical(gravity, dry_hydrocarbon_gas)
    for value, field in ((p, "pressure_psia"), (t, "temperature_rankine")):
        if value <= 0.0:
            raise GasGravityInputError("invalid_domain", field, value, 'greater than 0.0')
    pr = p / critical.pressure_psia
    tr = t / critical.temperature_rankine
    for value, field in ((pr, "pressure_reduced"), (tr, "temperature_reduced")):
        if not math.isfinite(value) or value <= 0.0:
            raise GasGravityInputError("numeric_range", field, value, 'finite and representable')
    return PseudoreducedState(pr, tr)


@dataclass(frozen=True, kw_only=True)
class FreeGasVolumeFactor:
    """External dry-gas Bg at a liquid row's pressure and temperature.

    Reservoir bbl of the dry gas at (pressure_psia, temperature_f) per scf of the
    same gas at the standard state. Oil and water states check the row and standard.
    """
    bg_rb_scf: float
    pressure_psia: float
    temperature_f: float
    standard_pressure_psia: float
    standard_temperature_f: float


@dataclass(frozen=True)
class GasFormationVolumeFactor:
    """Volume ratios with the explicit standard state carried in the result."""

    bg_rcf_scf: float
    bg_rb_scf: float
    standard_pressure_psia: float
    standard_temperature_rankine: float
    standard_z_factor: float


def _positive_ratio(numerator, denominator, field):
    # Separate binary exponents to avoid overflowing cancellable intermediate
    # products (or silently underflowing a product whose final ratio is finite).
    mantissa = 1.0
    exponent = 0
    for value in numerator:
        m, e = math.frexp(value)
        mantissa *= m
        exponent += e
    for value in denominator:
        m, e = math.frexp(value)
        mantissa /= m
        exponent -= e
    try:
        result = math.ldexp(mantissa, exponent)
    except OverflowError:
        raise GasGravityInputError(
            "numeric_range", field, (numerator, denominator),
            'a representable Bg',
        ) from None
    if not math.isfinite(result) or result <= 0.0:
        raise GasGravityInputError("numeric_range", field, result, 'finite and representable')
    return result


def bg_from_z(*, pressure_psia: float, temperature_rankine: float, z_factor: float,
              standard_pressure_psia: float, standard_temperature_rankine: float,
              standard_z_factor: float, dry_hydrocarbon_gas: bool) -> GasFormationVolumeFactor:
    """Return Bg [reservoir ft³/scf and reservoir bbl/scf] from imposed Z values.

    Both states require positive absolute pressure/temperature and positive Z.
    Every argument is required; neither Z nor a standard state is inferred.
    The caller establishes the same dry gas, amount and single gas phase at both
    states. This is a gas-law volume ratio, not a gravity-to-Z correlation.
    """
    fields = ("pressure_psia", "temperature_rankine", "z_factor",
              "standard_pressure_psia", "standard_temperature_rankine", "standard_z_factor")
    values = tuple(_number(v, f) for v, f in zip(
        (pressure_psia, temperature_rankine, z_factor, standard_pressure_psia,
         standard_temperature_rankine, standard_z_factor), fields))
    for value, field in zip(values, fields):
        if value <= 0.0:
            raise GasGravityInputError("invalid_domain", field, value, 'greater than 0.0')
    if dry_hydrocarbon_gas is not True:
        raise GasGravityInputError("unsupported_gas", "dry_hydrocarbon_gas", dry_hydrocarbon_gas, 'True')
    p, t, z, ps, ts, zs = values
    ft3_ratio = _positive_ratio((z, t, ps), (zs, ts, p), "bg_rcf_scf")
    # One petroleum barrel = 42 US gallons = 42*231/1728 ft³ = 539/96 ft³.
    bbl_ratio = _positive_ratio((z, t, ps, 96.0), (zs, ts, p, 539.0), "bg_rb_scf")
    return GasFormationVolumeFactor(ft3_ratio, bbl_ratio, ps, ts, zs)
