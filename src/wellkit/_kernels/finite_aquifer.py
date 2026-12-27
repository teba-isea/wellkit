"""Fetkovich and Carter-Tracy recursions for a radial aquifer with a sealed outer limit.

Dimensionless time is on the inner radius. Inputs are trusted: ``wellkit.finite_aquifer``
validates them.
"""
from math import expm1, log

# Points of the fixed Talbot contour (Abate and Valko, 2004).
_TALBOT = 32


def _transform(s, radius_ratio: float):
    """Laplace transform of p_D at r_D = 1: unit rate inside, no flow at ``radius_ratio``.

    Bessel functions are exponentially scaled; e is K1(Rz)/I1(Rz) times what is left of the
    scales after dividing numerator and denominator by exp(-z).
    """
    import numpy as np
    from scipy.special import ive, kve

    z = np.sqrt(s)
    outer = radius_ratio * z
    e = kve(1, outer) / ive(1, outer) * np.exp(-outer - outer.real + z.real + z)
    return (e * ive(0, z) + kve(0, z)) / (s * z * (kve(1, z) - e * ive(1, z)))


def pressure_and_derivative(time_d: float, radius_ratio: float) -> tuple[float, float]:
    """p_D and dp_D/dt_D at ``time_d`` > 0."""
    import numpy as np

    theta = np.arange(1, _TALBOT) * np.pi / _TALBOT
    cot = 1.0 / np.tan(theta)
    rate = 2.0 * _TALBOT / (5.0 * time_d)
    s = np.concatenate(([rate + 0j], rate * theta * (cot + 1j)))
    weight = np.concatenate(([0.5 + 0j], 1.0 + 1j * (theta + (theta * cot - 1.0) * cot)))
    terms = np.exp(time_d * s) * weight * _transform(s, radius_ratio)
    scale = rate / _TALBOT
    # p_D(0) = 0, so the derivative is the inverse of s times the transform.
    return float(scale * terms.sum().real), float(scale * (s * terms).sum().real)


def fetkovich_resistance(radius_ratio: float) -> float:
    """ln(r_D) - 3/4, the pseudo-steady radial term of a sealed aquifer."""
    return log(radius_ratio) - 0.75


def fetkovich(steps_s: list[float], drops_pa: list[float], capacity: float,
              index: float) -> list[float]:
    """Cumulative influx after each step; ``drops_pa`` are initial minus boundary pressure held."""
    total, result = 0.0, []
    for step, drop in zip(steps_s, drops_pa):
        total += capacity * (drop - total / capacity) * -expm1(-index * step / capacity)
        result.append(total)
    return result


def carter_tracy(times_d: list[float], drops_pa: list[float], constant: float,
                 responses: list[tuple[float, float]]) -> list[float]:
    """Cumulative influx at each time after 0, from the drop at the end of each interval."""
    total, previous, result = 0.0, 0.0, []
    for time, drop, (pressure, slope) in zip(times_d, drops_pa, responses):
        total += ((time - previous) * (constant * drop - total * slope)
                  / (pressure - previous * slope))
        result.append(total)
        previous = time
    return result
