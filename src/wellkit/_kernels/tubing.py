"""Upward pipe flow gradients and curve crossings, in field units.

Sources: Darcy friction 64/Re and Colebrook as printed in DOE/BC/14600-42, Eq. 3.21; concentric
laminar annulus from Ricco, arXiv 2607.22171, Eq. 3.6; Beggs and Brill (1973) as printed by the
University of Aberdeen EG5099 notes and pengtools, without the later Payne or Palmer factors.
Inputs are trusted: ``wellkit.tubing`` validates them.
"""
from math import asin, exp, log, log10, pi, sin, sqrt
from typing import Callable, NamedTuple

GC = 32.174
FT3_PER_BBL = 5.614583333333333
SECONDS_PER_DAY = 86_400.0
# Re = 1488 rho v d / mu with lb/ft3, ft/s, ft and cP.
REYNOLDS_FACTOR = 1488.16
LAMINAR_LIMIT = 2100.0
TURBULENT_LIMIT = 4000.0


class Gradient(NamedTuple):
    """psi per ft of pipe, with the state that produced it.

    ``branch`` names the equations used: the gradient can jump where it changes.
    """

    gravity: float
    friction: float
    acceleration: float
    reynolds: float
    liquid_holdup: float
    pattern: str
    branch: tuple


def _darcy_friction(reynolds: float, relative_roughness: float, laminar_limit: float) -> float:
    """Darcy factor: 64/Re up to ``laminar_limit``, Colebrook above."""
    if reynolds <= laminar_limit:
        return 64.0 / reynolds
    root = -2.0 * log10(relative_roughness / 3.7 + 5.74 / reynolds**0.9)
    for _ in range(60):
        step = -2.0 * log10(relative_roughness / 3.7 + 2.51 * root / reynolds)
        if abs(step - root) <= 1e-13 * step:
            break
        root = step
    return step**-2


def _annulus_friction_product(diameter_ratio: float) -> float:
    """Darcy factor times Reynolds number, both on the hydraulic diameter; 64 with no rod."""
    if diameter_ratio == 0.0:
        return 64.0
    square = diameter_ratio * diameter_ratio
    logarithm = -log(diameter_ratio)
    return (64.0 * (1.0 - diameter_ratio)**2 * logarithm
            / ((1.0 + square) * logarithm - (1.0 - square)))


def liquid_gradient(*, velocity_ft_per_s: float, density: float, viscosity_cp: float,
                    diameter_ft: float, rod_diameter_ft: float, relative_roughness: float,
                    rise: float, laminar_limit: float) -> Gradient:
    """``rise`` is the vertical fraction of the pipe length."""
    hydraulic = diameter_ft - rod_diameter_ft
    reynolds = REYNOLDS_FACTOR * density * velocity_ft_per_s * hydraulic / viscosity_cp
    if rod_diameter_ft:
        factor = _annulus_friction_product(rod_diameter_ft / diameter_ft) / reynolds
    else:
        factor = _darcy_friction(reynolds, relative_roughness, laminar_limit)
    friction = factor * density * velocity_ft_per_s**2 / (2.0 * GC * hydraulic) / 144.0
    return Gradient(density * rise / 144.0, friction, 0.0, reynolds, 1.0, "liquid",
                    ("liquid", reynolds > laminar_limit))


# a, b, c of the horizontal holdup and d, e, f, g of the uphill inclination correction.
_PATTERNS = {
    "segregated": (0.98, 0.4846, 0.0868, (0.011, -3.768, 3.539, -1.614)),
    "intermittent": (0.845, 0.5351, 0.0173, (2.96, 0.305, -0.4473, 0.0978)),
    "distributed": (1.065, 0.5824, 0.0609, None),
}


def _holdup(pattern: str, fraction: float, froude: float, velocity_number: float,
            rise: float) -> float:
    a, b, c, correction = _PATTERNS[pattern]
    holdup = max(a * fraction**b / froude**c, fraction)
    if correction is not None:
        d, e, f, g = correction
        slope = max(0.0, (1.0 - fraction) * log(
            d * fraction**e * velocity_number**f * froude**g))
        angle = sin(1.8 * asin(rise))
        holdup *= 1.0 + slope * (angle - 0.333 * angle**3)
    return min(1.0, holdup)


def beggs_brill_gradient(*, liquid_velocity_ft_per_s: float, gas_velocity_ft_per_s: float,
                         liquid_density: float, gas_density: float, liquid_viscosity_cp: float,
                         gas_viscosity_cp: float, surface_tension_dyn_per_cm: float,
                         diameter_ft: float, relative_roughness: float, rise: float,
                         pressure_psia: float, laminar_limit: float) -> Gradient:
    """Uphill or horizontal gas and liquid. An ``acceleration`` of ``inf`` is critical flow."""
    mixture = liquid_velocity_ft_per_s + gas_velocity_ft_per_s
    fraction = liquid_velocity_ft_per_s / mixture
    froude = mixture**2 / (GC * diameter_ft)
    number = 1.938 * liquid_velocity_ft_per_s * (
        liquid_density / surface_tension_dyn_per_cm)**0.25
    first = 316.0 * fraction**0.302
    second = 0.0009252 * fraction**-2.4684
    third = 0.1 * fraction**-1.4516
    fourth = 0.5 * fraction**-6.738
    if froude < (first if fraction < 0.01 else second):
        pattern = "segregated"
    elif fraction >= 0.01 and froude <= third:
        pattern = "transition"
    elif fraction >= 0.01 and froude <= (first if fraction < 0.4 else fourth):
        pattern = "intermittent"
    else:
        pattern = "distributed"
    if pattern == "transition":
        weight = (third - froude) / (third - second)
        holdup = (weight * _holdup("segregated", fraction, froude, number, rise)
                  + (1.0 - weight) * _holdup("intermittent", fraction, froude, number, rise))
    else:
        holdup = _holdup(pattern, fraction, froude, number, rise)

    no_slip_density = liquid_density * fraction + gas_density * (1.0 - fraction)
    no_slip_viscosity = liquid_viscosity_cp * fraction + gas_viscosity_cp * (1.0 - fraction)
    reynolds = REYNOLDS_FACTOR * no_slip_density * mixture * diameter_ft / no_slip_viscosity
    ratio = fraction / holdup**2
    if 1.0 < ratio < 1.2:
        exponent = log(2.2 * ratio - 1.2)
    else:
        x = log(ratio)
        exponent = x / (-0.0523 + 3.182 * x - 0.8725 * x**2 + 0.01853 * x**4)
    factor = _darcy_friction(reynolds, relative_roughness, laminar_limit) * exp(exponent)
    density = liquid_density * holdup + gas_density * (1.0 - holdup)
    gravity = density * rise / 144.0
    friction = factor * no_slip_density * mixture**2 / (2.0 * GC * diameter_ft) / 144.0
    kinetic = density * mixture * gas_velocity_ft_per_s / (GC * 144.0 * pressure_psia)
    acceleration = ((gravity + friction) * kinetic / (1.0 - kinetic)
                    if kinetic < 1.0 else float("inf"))
    return Gradient(gravity, friction, acceleration, reynolds, holdup, pattern,
                    (pattern, reynolds > laminar_limit, ratio > 1.0, ratio >= 1.2))


def velocity_ft_per_s(volume_ft3_per_d: float, diameter_ft: float, rod_diameter_ft: float) -> float:
    return volume_ft3_per_d / SECONDS_PER_DAY / (pi / 4.0 * (diameter_ft**2 - rod_diameter_ft**2))


def inflow_pressure_psia(reservoir_psia: float, bubblepoint_psia: float,
                         shape_psi: float) -> float:
    """Flowing pressure at ``q / J``: the inverse of ``well.drawdown_shape_psi``."""
    knee = min(bubblepoint_psia, reservoir_psia)
    below = shape_psi - (reservoir_psia - knee)
    if below <= 0.0:
        return reservoir_psia - shape_psi
    if knee == 0.0:
        return 0.0
    room = max(0.0, 1.0 - 1.8 * below / knee)
    return knee * (sqrt(0.04 + 3.2 * room) - 0.2) / 1.6


def concave_top(function: Callable[[float], float], low: float, high: float) -> float:
    """Where a concave function is largest on ``[low, high]``."""
    left, right = low, high
    for _ in range(200):
        third = (right - left) / 3.0
        if left + third <= left or right - third >= right:
            break
        if function(left + third) < function(right - third):
            left += third
        else:
            right -= third
    return max((low, high, 0.5 * (left + right)), key=function)


def bisect(function: Callable[[float], float], negative: float, positive: float) -> float:
    """The root between a point where the function is negative and one where it is positive."""
    while True:
        middle = 0.5 * (negative + positive)
        if middle in (negative, positive):
            return middle
        if function(middle) <= 0.0:
            negative = middle
        else:
            positive = middle
