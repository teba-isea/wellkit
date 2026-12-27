"""Walther's line of viscosity against temperature, with the constant 0.7 of ASTM D341.

log10(log10(v + 0.7)) = A - B log10(T), with v in cSt and T in kelvin.
Inputs are trusted: ``wellkit.viscosity`` validates them.
"""
from math import fsum, log10

# g/cm3 per lbm/ft3, the inverse of 62.427961.
G_CM3_PER_LBM_FT3 = 0.016018463


def kelvin(temperature_f: float) -> float:
    return (temperature_f + 459.67) / 1.8


def cst(viscosity_cp: float, density_lbm_ft3: float) -> float:
    return viscosity_cp / (density_lbm_ft3 * G_CM3_PER_LBM_FT3)


def ordinate(viscosity_cst: float) -> float:
    return log10(log10(viscosity_cst + 0.7))


def viscosity_cst(ordinate_value: float) -> float:
    return 10.0 ** (10.0 ** ordinate_value) - 0.7


def line(temperatures_k: list[float], viscosities_cst: list[float]) -> tuple[float, float]:
    """A and B by least squares on the transformed values; exact through two points."""
    x = [log10(t) for t in temperatures_k]
    y = [ordinate(v) for v in viscosities_cst]
    x_mean, y_mean = fsum(x) / len(x), fsum(y) / len(y)
    slope = (fsum((a - x_mean) * (b - y_mean) for a, b in zip(x, y))
             / fsum((a - x_mean) ** 2 for a in x))
    return y_mean - slope * x_mean, -slope
