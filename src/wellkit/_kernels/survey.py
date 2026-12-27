"""Minimum curvature between survey stations and the soft-string side load on a rod string.

Sources: minimum curvature from arXiv:2510.07564 (2025), Eqs. 9, 12 and 13, which cites Sawaryn
and Thorogood (2005, unopened). Side load, tension and torque increments are Eqs. 3 to 5 of
WIT Transactions on Engineering Sciences 81 (2012), doi 10.2495/PMR120091, after Johancsik,
Friesen and Dawson (1984, SPE 11380, unopened). Vectors are (north, east, down). Angles are in
radians. Inputs are trusted: ``wellkit.survey`` validates them.
"""

from math import atan2, cos, hypot, pi, sin, sqrt, tan


def tangent(inclination: float, azimuth: float) -> tuple[float, float, float]:
    """Unit vector along the hole."""
    horizontal = sin(inclination)
    return horizontal * cos(azimuth), horizontal * sin(azimuth), cos(inclination)


def dogleg(first, second) -> float:
    """Angle between two unit tangents, accurate also when it is small or near pi."""
    cross = (first[1] * second[2] - first[2] * second[1],
             first[2] * second[0] - first[0] * second[2],
             first[0] * second[1] - first[1] * second[0])
    return atan2(sqrt(sum(c * c for c in cross)), sum(a * b for a, b in zip(first, second)))


def _ratio_factor(beta: float) -> float:
    """``2/beta tan(beta/2)``, 1 for a straight course."""
    return 1.0 if beta < 1e-9 else 2.0 / beta * tan(beta / 2.0)


def displacement(first, second, length: float) -> tuple[float, float, float]:
    """North, east and down gained along an arc of ``length`` from one tangent to the other."""
    factor = 0.5 * length * _ratio_factor(dogleg(first, second))
    return tuple(factor * (a + b) for a, b in zip(first, second))


def tangent_along(first, second, share: float) -> tuple[float, float, float]:
    """Tangent at ``share`` of the arc: it turns at a constant rate in one plane."""
    beta = dogleg(first, second)
    if beta < 1e-9:
        low, high = 1.0 - share, share
    else:
        low, high = sin((1.0 - share) * beta) / sin(beta), sin(share * beta) / sin(beta)
    return tuple(low * a + high * b for a, b in zip(first, second))


def angles(vector) -> tuple[float, float]:
    """Inclination and azimuth of a tangent; the azimuth of a vertical one is 0."""
    north, east, down = vector
    horizontal = hypot(north, east)
    azimuth = atan2(east, north) % (2.0 * pi) if horizontal > 1e-12 else 0.0
    return atan2(horizontal, down), azimuth


def side_force(tension: float, weight: float, upper, lower) -> float:
    """Contact force of one element, lbf.

    ``sqrt((F dA sin I)^2 + (F dI + W sin I)^2)`` with the tension ``F`` at the lower end, the
    mean inclination ``I`` and the changes from the upper to the lower end, taken as
    increasing downward (only their relative sign with the weight matters). ``upper`` and
    ``lower`` are (inclination, azimuth).
    """
    inclination = 0.5 * (upper[0] + lower[0])
    turn = (lower[1] - upper[1] + pi) % (2.0 * pi) - pi
    if min(upper[0], lower[0]) < 1e-9:  # the azimuth of a vertical end says nothing
        turn = 0.0
    # Tension pulls a string that builds angle against the high side, and weight against the low.
    build = lower[0] - upper[0]
    return hypot(tension * turn * sin(inclination), tension * build - weight * sin(inclination))
