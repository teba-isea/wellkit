"""Gas and liquid flowing upward in a pipe: the Beggs and Brill gradient, in field units.

Source: Beggs, H.D. and Brill, J.P. (1973), "A Study of Two-Phase Flow in Inclined Pipes",
J. Pet. Technol. 25(5), 607-617, uphill coefficients, without the later holdup factor of Payne.
specs/gas-liquid-tubing.md gives every equation. Inputs are trusted: ``wellkit.tubing`` validates
them.
"""
from math import asin, exp, log, pi, sin

from .tubing import GC, REYNOLDS_FACTOR, Gradient, _darcy_friction

# coefficient a, exponents of no-slip holdup and Froude number in the horizontal holdup
_HORIZONTAL = {"segregated": (0.98, 0.4846, 0.0868), "intermittent": (0.845, 0.5351, 0.0173),
               "distributed": (1.065, 0.5824, 0.0609)}
# d, e, f, g of the uphill inclination coefficient; distributed flow has none
_UPHILL = {"segregated": (0.011, -3.768, 3.539, -1.614),
           "intermittent": (2.96, 0.305, -0.4473, 0.0978)}


def _flow_pattern(no_slip_holdup: float, froude: float) -> str:
    """The horizontal flow pattern that the correlation reads its holdup from."""
    lam = no_slip_holdup
    first, second = 316.0 * lam**0.302, 0.0009252 * lam**-2.4684
    third, fourth = 0.10 * lam**-1.4516, 0.5 * lam**-6.738
    if froude < (first if lam < 0.01 else second):
        return "segregated"
    if lam >= 0.01 and froude <= third:
        return "transition"
    if (0.01 <= lam < 0.4 and froude <= first) or (lam >= 0.4 and froude <= fourth):
        return "intermittent"
    return "distributed"


def _inclined_holdup(pattern: str, lam: float, froude: float, velocity_number: float,
                     rise: float) -> float:
    a, b, c = _HORIZONTAL[pattern]
    horizontal = max(a * lam**b / froude**c, lam)
    if pattern == "distributed":
        return horizontal
    d, e, f, g = _UPHILL[pattern]
    coefficient = max((1.0 - lam) * log(d * lam**e * velocity_number**f * froude**g), 0.0)
    # sine of 1.8 times the angle from horizontal; ``rise`` is the sine of that angle
    swing = sin(1.8 * asin(min(rise, 1.0)))
    return horizontal * (1.0 + coefficient * (swing - swing**3 / 3.0))


def gas_liquid_gradient(*, liquid_velocity: float, gas_velocity: float, liquid_density: float,
                        gas_density: float, liquid_viscosity_cp: float, gas_viscosity_cp: float,
                        surface_tension_dyn_cm: float, pressure_psia: float, diameter_ft: float,
                        relative_roughness: float, rise: float, laminar_limit: float) -> Gradient:
    """Superficial velocities in ft/s, densities in lb/ft3; ``rise`` is the sine of the angle.

    With no free gas this is the single-phase liquid gradient.
    """
    mixture = liquid_velocity + gas_velocity
    lam = liquid_velocity / mixture
    no_slip_density = liquid_density * lam + gas_density * (1.0 - lam)
    viscosity = liquid_viscosity_cp * lam + gas_viscosity_cp * (1.0 - lam)
    reynolds = REYNOLDS_FACTOR * no_slip_density * mixture * diameter_ft / viscosity
    factor = _darcy_friction(reynolds, relative_roughness, laminar_limit)
    if gas_velocity == 0.0:
        pattern, holdup = "liquid", 1.0
    else:
        froude = mixture * mixture / (GC * diameter_ft)
        pattern = _flow_pattern(lam, froude)
        number = 1.938 * liquid_velocity * (liquid_density / surface_tension_dyn_cm)**0.25
        if pattern == "transition":
            second, third = 0.0009252 * lam**-2.4684, 0.10 * lam**-1.4516
            share = (third - froude) / (third - second)
            holdup = (share * _inclined_holdup("segregated", lam, froude, number, rise)
                      + (1.0 - share) * _inclined_holdup("intermittent", lam, froude, number, rise))
        else:
            holdup = _inclined_holdup(pattern, lam, froude, number, rise)
        holdup = min(holdup, 1.0)
    ratio = lam / holdup**2
    if 1.0 < ratio < 1.2:
        exponent = log(2.2 * ratio - 1.2)
    else:
        x = log(ratio)
        exponent = x / (-0.0523 + 3.182 * x - 0.8725 * x**2 + 0.01853 * x**4)
    factor *= exp(exponent)
    gravity = (liquid_density * holdup + gas_density * (1.0 - holdup)) * rise / 144.0
    friction = factor * no_slip_density * mixture**2 / (2.0 * GC * diameter_ft) / 144.0
    # the kinetic term divides the gradient by 1 - Ek
    kinetic = no_slip_density * mixture * gas_velocity / (GC * pressure_psia * 144.0)
    total = (gravity + friction) / (1.0 - kinetic) if kinetic < 1.0 else float("inf")
    acceleration = total - gravity - friction if kinetic else 0.0
    return Gradient(gravity, friction, acceleration, reynolds, holdup, pattern,
                    (pattern, reynolds > laminar_limit, 1.0 < ratio < 1.2))


def superficial_velocity(volume_ft3_per_d: float, diameter_ft: float) -> float:
    return volume_ft3_per_d / 86_400.0 / (pi / 4.0 * diameter_ft**2)
