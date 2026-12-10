"""Kareem, Iwalewa and Al-Marhoun (2016), equations 14–15, Table 3.

Independent implementation of the explicit correlation, not an implicit HY/DAK
solver. Source and transcription decisions: specs/pvt-gas-explicit-z.md.
"""
from ..._errors import PetroMethodsError

import math


class GasZInputError(PetroMethodsError):
    """Invalid Z-correlation input with stable code and field attributes."""

    def __init__(self, code: str, field: str):
        self.code = code
        self.field = field
        super().__init__(f"{code}: {field}")


# Published Table 3, in a1...a19 order (not Table 4 confidence-fit rounding).
_COEFFICIENTS = (
    0.317842, 0.382216, -7.768354, 14.290531, 0.000002,
    -0.004693, 0.096254, 0.166720, 0.966910, 0.063069,
    -1.966847, 21.0581, -27.0246, 16.23, 207.783,
    -488.161, 176.29, 1.88453, 3.05921,
)


def _number(value, field):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise GasZInputError("INVALID_NUMBER", field)
    try:
        value = float(value)
    except (ValueError, OverflowError):
        raise GasZInputError("INVALID_NUMBER", field) from None
    if not math.isfinite(value):
        raise GasZInputError("INVALID_NUMBER", field)
    return value


def z_kareem(*, pressure_reduced: float, temperature_reduced: float,
             dry_hydrocarbon_gas: bool) -> float:
    """Return dimensionless Z: Ppr=0.2–15 and Tpr=1.15–3 inclusive.

    Ppr and Tpr must be formed from absolute pressures and temperatures.
    The caller establishes a single dry hydrocarbon gas phase without impurity
    corrections. No gravity, composition, phase or standard-state Z is inferred.
    """
    p = _number(pressure_reduced, "pressure_reduced")
    tr = _number(temperature_reduced, "temperature_reduced")
    for value, low, high, field in ((p, 0.2, 15.0, "pressure_reduced"),
                                    (tr, 1.15, 3.0, "temperature_reduced")):
        if not low <= value <= high:
            raise GasZInputError("OUTSIDE_DOMAIN", field)
    if dry_hydrocarbon_gas is not True:
        raise GasZInputError("UNSUPPORTED_GAS", "dry_hydrocarbon_gas")
    (a1, a2, a3, a4, a5, a6, a7, a8, a9, a10,
     a11, a12, a13, a14, a15, a16, a17, a18, a19) = _COEFFICIENTS
    t = 1.0 / tr
    a = a1*t*math.exp(a2*(1.0-t)**2)*p
    b = a3*t + a4*t**2 + a5*t**6*p**6
    c = a9 + a8*t*p + a7*t**2*p**2 + a6*t**3*p**3
    d = a10*t*math.exp(a11*(1.0-t)**2)
    e = a12*t + a13*t**2 + a14*t**3
    f = a15*t + a16*t**2 + a17*t**3
    g = a18 + a19*t
    if c <= 0.0:
        raise GasZInputError("CORRELATION_UNDEFINED", "c")
    seed = (1.0 + a*a)/c - a*a*b/c**3
    if seed <= 0.0:
        raise GasZInputError("CORRELATION_UNDEFINED", "seed")
    y = d*p / seed
    if not 0.0 < y < 1.0:
        raise GasZInputError("CORRELATION_UNDEFINED", "reduced_density")
    denominator = (d*p + e*y**2 - f*y**g)*(1.0-y)**3
    if denominator <= 0.0:
        raise GasZInputError("CORRELATION_UNDEFINED", "denominator")
    z = d*p*(1.0+y+y**2-y**3) / denominator
    if not math.isfinite(z) or z <= 0.0:
        raise GasZInputError("CORRELATION_UNDEFINED", "z_factor")
    return z
