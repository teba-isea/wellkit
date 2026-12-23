"""Dry sweet gas density, Lee et al. (1966) viscosity and imposed-derivative Cg.

See specs/pvt-gas-transport.md for source versions, units and restricted domains.
"""
from ..._errors import _ValueRejection, _number_text

import math


class GasTransportInputError(_ValueRejection):
    """An invalid transport input or result with stable code/field attributes."""



def _numbers(fields, values):
    result = []
    for field, value in zip(fields, values):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise GasTransportInputError("invalid_number", field, value, 'a finite real number')
        try:
            value = float(value)
        except (ValueError, OverflowError):
            raise GasTransportInputError("invalid_number", field, value, 'a finite real number') from None
        if not math.isfinite(value):
            raise GasTransportInputError("invalid_number", field, value, 'a finite real number')
        result.append(value)
    return result


def _positive(fields, values):
    for field, value in zip(fields, values):
        if value <= 0.0:
            raise GasTransportInputError("invalid_domain", field, value, 'greater than 0.0')


def _gas(assertion):
    if assertion is not True:
        raise GasTransportInputError("unsupported_gas", "dry_sweet_hydrocarbon_gas", assertion, 'True')


def _finite_positive(value, field):
    if not math.isfinite(value) or value <= 0.0:
        raise GasTransportInputError("numeric_range", field, value, 'finite and representable')
    return value


def density_from_z(*, pressure_psia: float, temperature_rankine: float,
                   z_factor: float, molar_mass_g_mol: float,
                   dry_sweet_hydrocarbon_gas: bool) -> float:
    """Return gas density [lbm/ft³] = p M / (Z R T), R=10.732 field units.

    Inputs are positive finite; M [g/mol] has the same numerical value in
    lbm/lbmol. M is not specific gravity. Z and phase/composition are external.
    """
    fields = ("pressure_psia", "temperature_rankine", "z_factor", "molar_mass_g_mol")
    p, t, z, mass = _numbers(fields, (pressure_psia, temperature_rankine,
                                    z_factor, molar_mass_g_mol))
    _positive(fields, (p, t, z, mass))
    _gas(dry_sweet_hydrocarbon_gas)
    mantissa, exponent = 1.0, 0
    for value in (p, mass):
        m, e = math.frexp(value)
        mantissa *= m
        exponent += e
    for value in (z, 10.732, t):
        m, e = math.frexp(value)
        mantissa /= m
        exponent -= e
    try:
        rho = math.ldexp(mantissa, exponent)
    except OverflowError:
        raise GasTransportInputError(
            "numeric_range",
            "density_lbm_ft3",
            {'pressure_psia': p, 'temperature_rankine': t, 'molar_mass_g_mol': mass, 'z_factor': z},
            'a representable density',
        ) from None
    return _finite_positive(rho, "density_lbm_ft3")


# Lightest and heaviest of the eight natural gases behind the fit (16.60 and
# 22.31 g/mol from their compositions), to one decimal and not inside them.
LOWEST_MOLAR_MASS, HIGHEST_MOLAR_MASS = 16.6, 22.31
# Every range of the viscosity data, by field, as this kernel takes it.
VISCOSITY_DOMAIN = {
    "pressure_psia": (100., 8000.),
    "temperature_rankine": (559.67, 799.67),
    "molar_mass_g_mol": (LOWEST_MOLAR_MASS, HIGHEST_MOLAR_MASS),
}


def viscosity_lee1966(*, pressure_psia: float, temperature_rankine: float,
                      molar_mass_g_mol: float, density_g_cm3: float,
                      dry_sweet_hydrocarbon_gas: bool) -> float:
    """Return viscosity [cP] from Lee/Gonzalez/Eakin 1966 eqs. 6–9.

    Restricted contract: p=100–8000 psia, T=559.67–799.67 °R (100–340 °F) and
    M=16.6–22.31 g/mol, the eight gases of Lee, Gonzalez and Eakin (1970),
    Table III-1. The imposed density need only be positive. No density prediction.
    """
    fields = ("pressure_psia", "temperature_rankine", "molar_mass_g_mol", "density_g_cm3")
    p, t, mass, rho = _numbers(fields, (pressure_psia, temperature_rankine,
                                       molar_mass_g_mol, density_g_cm3))
    for field, value in zip(fields, (p, t, mass)):
        lo, hi = VISCOSITY_DOMAIN[field]
        if not lo <= value <= hi:
            raise GasTransportInputError(
                "invalid_domain", field, value,
                f'from {_number_text(lo)} to {_number_text(hi)}, inclusive',
            )
    _positive(fields[3:], (rho,))
    _gas(dry_sweet_hydrocarbon_gas)
    k = (9.4 + 0.02*mass)*t**1.5 / (209.0 + 19.0*mass + t)
    x = 3.5 + 986.0/t + 0.01*mass
    y = 2.4 - 0.2*x
    # Original output is micropoise: 1 micropoise = 1e-4 cP.
    return _finite_positive(1e-4*k*math.exp(x*rho**y), "viscosity_cp")


def cg_from_z_derivative(*, pressure_psia: float, z_factor: float,
                        dz_dp_per_psi: float, dry_sweet_hydrocarbon_gas: bool) -> float:
    """Return isothermal gas compressibility [psi^-1] = 1/p - (dZ/dp)/Z.

    The signed derivative must be at fixed absolute temperature/composition,
    with respect to absolute pressure in psi. No derivative/model is inferred.
    Only a finite, strictly positive compressibility is admitted.
    """
    fields = ("pressure_psia", "z_factor", "dz_dp_per_psi")
    p, z, derivative = _numbers(fields, (pressure_psia, z_factor, dz_dp_per_psi))
    _positive(fields[:2], (p, z))
    _gas(dry_sweet_hydrocarbon_gas)
    cg = 1.0/p - derivative/z
    if not math.isfinite(cg):
        raise GasTransportInputError("numeric_range", "cg_per_psi", cg, 'finite and greater than 0')
    if cg <= 0.0:
        raise GasTransportInputError(
            "nonpositive_compressibility", "cg_per_psi", cg,
            'finite and greater than 0',
        )
    return cg
