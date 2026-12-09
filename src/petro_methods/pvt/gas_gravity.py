"""Gravity-based pseudocritical properties: McCain 1991, eqs. 23–25."""

from dataclasses import dataclass
import math


class GasGravityInputError(ValueError):
    """Invalid gas-gravity input, with stable code and field attributes."""

    def __init__(self, code: str, field: str):
        self.code = code
        self.field = field
        super().__init__(f"{code}: {field}")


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
        raise GasGravityInputError("INVALID_NUMBER", field)
    try:
        value = float(value)
    except (ValueError, OverflowError):
        raise GasGravityInputError("INVALID_NUMBER", field) from None
    if not math.isfinite(value):
        raise GasGravityInputError("INVALID_NUMBER", field)
    return value


def _pseudocritical(gravity, dry_hydrocarbon_gas):
    if not 0.6 <= gravity <= 1.6:
        raise GasGravityInputError("OUTSIDE_DOMAIN", "gas_specific_gravity_air")
    if dry_hydrocarbon_gas is not True:
        raise GasGravityInputError("UNSUPPORTED_GAS", "dry_hydrocarbon_gas")
    return PseudocriticalProperties(
        756.8 - 131.0*gravity - 3.6*gravity**2,
        169.2 + 349.5*gravity - 74.0*gravity**2,
    )


def pseudocritical_mccain(*, gas_specific_gravity_air: float,
                         dry_hydrocarbon_gas: bool) -> PseudocriticalProperties:
    """Return Ppc [psia], Tpc [°R] using McCain's printed Sutton correlations.

    Gravity is relative to air=1; the admitted subset is 0.6–1.6 inclusive.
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
            raise GasGravityInputError("OUTSIDE_DOMAIN", field)
    pr = p / critical.pressure_psia
    tr = t / critical.temperature_rankine
    for value, field in ((pr, "pressure_reduced"), (tr, "temperature_reduced")):
        if not math.isfinite(value) or value <= 0.0:
            raise GasGravityInputError("UNREPRESENTABLE_RESULT", field)
    return PseudoreducedState(pr, tr)
