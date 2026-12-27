"""Equations of wellkit.heavy_oil. Sources and choice: specs/heavy-oil.md."""
from math import exp, log

# Valko and McCain (2003): one row per variable (ln Rs, degAPI, gas gravity, degF),
# lowest power first.
_VALKO_MCCAIN = (
    (-5.48, -0.0378, 0.281, -0.0206),
    (1.27, -0.0449, 4.36e-4, -4.76e-6),
    (4.51, -10.84, 8.39, -2.34),
    (-0.7835, 6.23e-3, -1.22e-5, 1.03e-8),
)


def bubblepoint_pressure(rs: float, temperature_f: float, stock_tank_api: float,
                         gas_specific_gravity: float) -> float:
    """Valko and McCain (2003), psia."""
    values = (log(rs), stock_tank_api, gas_specific_gravity, temperature_f)
    z = sum(c0 + c1 * x + c2 * x * x + c3 * x ** 3
            for (c0, c1, c2, c3), x in zip(_VALKO_MCCAIN, values))
    return exp(7.475 + 0.713 * z + 0.0075 * z * z)


def solution_gor(pressure_psia: float, temperature_f: float, stock_tank_api: float,
                 gas_specific_gravity: float, least: float, most: float) -> float | None:
    """The gas-oil ratio whose bubblepoint is the pressure; None outside least to most."""
    def bubblepoint(rs):
        return bubblepoint_pressure(rs, temperature_f, stock_tank_api, gas_specific_gravity)

    if not bubblepoint(least) <= pressure_psia <= bubblepoint(most):
        return None
    low, high = least, most
    for _ in range(100):
        middle = (low + high) / 2
        low, high = (middle, high) if bubblepoint(middle) < pressure_psia else (low, middle)
    return middle


def saturated_viscosity(dead_cp: float, rs: float) -> float:
    """Bergman and Sutton (2007), equations 4 to 6. Equals the dead oil at Rs = 0."""
    a = 1 / (1 + (rs / 344.198) ** 0.855344)
    b = 0.382323 + (1 - 0.382323) / (1 + (rs / 567.953) ** 0.819326)
    return a * dead_cp ** b


def volume_factor(rs: float, temperature_f: float, stock_tank_api: float,
                  gas_specific_gravity: float) -> float:
    """Al-Shammasi (1999), bubblepoint and saturated Bo in RB/STB."""
    oil = 141.5 / (131.5 + stock_tank_api)
    degrees = temperature_f - 60
    return (1 + 5.53e-7 * rs * degrees + 0.000181 * rs / oil + 0.000449 * degrees / oil
            + 0.000206 * rs * gas_specific_gravity / oil)


def density(rs: float, volume_factor_rb_stb: float, stock_tank_api: float,
            gas_specific_gravity: float) -> float:
    """Mass of the stock-tank oil and its gas over the volume they fill, lbm/ft3."""
    oil = 141.5 / (131.5 + stock_tank_api)
    return (62.368 * oil + 0.01357 * rs * gas_specific_gravity) / volume_factor_rb_stb


def methane_solution_gor(pressure_psia: float, temperature_f: float) -> float:
    """Methane held by bitumen, scf/STB: an empirical fit, not the 1982 law.

    The form of Mehrotra and Svrcek with the constants printed by Coates, Pierce and Fung (2005).
    """
    kelvin = (temperature_f - 32) / 1.8 + 273.15
    mpa = pressure_psia * 0.006894757293168361
    ratio = mpa / kelvin
    return 5.614583 * (-0.018931 - 0.085048 * mpa + 827.26 * ratio - 635.26 * ratio * ratio)


def methane_bubblepoint(rs: float, temperature_f: float, low: float, high: float) -> float | None:
    """The pressure at which that much methane dissolves, psia; None outside low to high."""
    if not methane_solution_gor(low, temperature_f) <= rs <= methane_solution_gor(high,
                                                                                  temperature_f):
        return None
    for _ in range(100):
        middle = (low + high) / 2
        low, high = ((middle, high) if methane_solution_gor(middle, temperature_f) < rs
                     else (low, middle))
    return middle
