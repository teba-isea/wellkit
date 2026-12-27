"""Reservoir-oil density by McCain and Hill and the solution-gas curve of Velarde.

Sources and equations: specs/pvt-oil-density.md.
"""
from .oil_equilibrium import OilEquilibriumError, _positive

# Velarde, table 5.1: a = c0 * gg**c1 * API**c2 * T**c3 * pb_psig**c4.
_VELARDE = (
    (9.73e-7, 1.672608, 0.929870, 0.247235, 1.056052),
    (0.022339, -1.004750, 0.337711, 0.132795, 0.302065),
    (0.725167, -1.485480, -0.164741, -0.091330, 0.047094),
)
_GAUGE = 14.7


def _velarde(pressure_psia, bubblepoint_psia, api, gas_gravity, temperature_f):
    """Reduced pressure, its unit in psi, and the three coefficients."""
    pb_gauge = bubblepoint_psia - _GAUGE
    a1, a2, a3 = (c0 * gas_gravity**c1 * api**c2 * temperature_f**c3 * pb_gauge**c4
                  for c0, c1, c2, c3, c4 in _VELARDE)
    return (pressure_psia - _GAUGE) / pb_gauge, pb_gauge, a1, a2, a3


def velarde_solution_gor(pressure_psia, bubblepoint_psia, rsb, api, gas_gravity, temperature_f):
    """Rs at or below the bubblepoint, scf/STB. It equals Rsb at the bubblepoint."""
    if pressure_psia >= bubblepoint_psia:
        return rsb
    reduced, _, a1, a2, a3 = _velarde(
        pressure_psia, bubblepoint_psia, api, gas_gravity, temperature_f)
    return rsb * (a1*reduced**a2 + (1-a1)*reduced**a3)


def velarde_solution_gor_slope(
        pressure_psia, bubblepoint_psia, rsb, api, gas_gravity, temperature_f):
    """dRs/dp of the same curve, scf/STB per psi."""
    reduced, unit, a1, a2, a3 = _velarde(
        pressure_psia, bubblepoint_psia, api, gas_gravity, temperature_f)
    return rsb * (a1*a2*reduced**(a2-1) + (1-a1)*a3*reduced**(a3-1)) / unit


def _pseudoliquid_density(rs, api, gas_gravity):
    """rho_po in lbm/ft3 at 60 degF and atmospheric pressure, by iteration."""
    oil_gravity = 141.5 / (131.5 + api)
    density = 52.8 - 0.01*rs
    for _ in range(200):
        apparent = (-49.8930 + 85.0149*gas_gravity - 3.70373*gas_gravity*density
                    + 0.047981*gas_gravity*density**2 + 2.98914*density - 0.035688*density**2)
        if not apparent > 0:
            break
        new = (rs*gas_gravity + 4600*oil_gravity) / (73.71 + rs*gas_gravity/apparent)
        if abs(new - density) < 1e-11:
            return new
        # Half steps: the plain iteration oscillates for gas-rich oils.
        density = 0.5*(density + new)
    raise OilEquilibriumError(
        'numeric_range', 'solution_gor_scf_stb', rs,
        'a solution gas-oil ratio for which the McCain-Hill pseudoliquid density exists')


def mccain_hill_density(rs, pressure_psia, temperature_f, api, gas_gravity):
    """Density of the oil with its dissolved gas at p and T, lbm/ft3."""
    pseudo = _pseudoliquid_density(rs, api, gas_gravity)
    p = pressure_psia / 1000
    at_pressure = (pseudo + (0.167 + 16.181*10**(-0.0425*pseudo))*p
                   - 0.01*(0.299 + 263*10**(-0.0603*pseudo))*p*p)
    _positive(at_pressure, 'density_lbm_ft3')
    degrees = temperature_f - 60
    thermal = ((0.00302 + 1.505*at_pressure**-0.951)*degrees**0.938
               - (0.0216 - 0.0233*10**(-0.0161*at_pressure))*degrees**0.475)
    return _positive(at_pressure - thermal, 'density_lbm_ft3')
