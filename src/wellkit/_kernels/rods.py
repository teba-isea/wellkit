"""Viscous drag on a rotating rod and the static stress of a solid round rod.

Sources: MIT 2.25 Advanced Fluid Mechanics, problem 6.05 (Shapiro and Sonin), for the torque per
unit length of the laminar flow between concentric cylinders; D. Roylance, MIT, "Shear and
Torsion" (2000), Eq. 14, for torsion, and "Yield and Plastic Flow" (2001) for the von Mises
stress; the thin-gap Taylor number and its critical value as given in Wikipedia, Taylor-Couette
flow (Davey, 1962, unopened). Field units are converted with the exact unit definitions.
Inputs are trusted: ``wellkit.rods`` validates them.
"""

from math import pi, sqrt

M_PER_FT = 0.3048
M_PER_IN = 0.0254
PA_S_PER_CP = 0.001
NM_PER_LBF_FT = 1.3558179483314004
WATER_KG_M3 = 999.016  # water at 60 degrees F, the basis of the specific gravity
CRITICAL_TAYLOR = 1708.0


def _angular_speed(speed_rpm: float) -> float:
    return speed_rpm * 2.0 * pi / 60.0


def drag_torque_lbf_ft(length_ft: float, rod_diameter_in: float, inner_diameter_in: float,
                       viscosity_cp: float, speed_rpm: float) -> float:
    """``4 pi mu omega L r^2 R^2 / (R^2 - r^2)`` with rod radius r and tubing radius R."""
    r = rod_diameter_in / 2.0 * M_PER_IN
    big = inner_diameter_in / 2.0 * M_PER_IN
    newton_metre = (4.0 * pi * viscosity_cp * PA_S_PER_CP * _angular_speed(speed_rpm)
                    * length_ft * M_PER_FT * r * r * big * big / ((big - r) * (big + r)))
    return newton_metre / NM_PER_LBF_FT


def taylor_number(rod_diameter_in: float, inner_diameter_in: float, viscosity_cp: float,
                  specific_gravity: float, speed_rpm: float) -> float:
    """``2 eta^2 d^4 omega^2 / ((1 - eta^2) nu^2)``: inner cylinder turning, outer at rest."""
    eta = rod_diameter_in / inner_diameter_in
    gap = (inner_diameter_in - rod_diameter_in) / 2.0 * M_PER_IN
    nu = viscosity_cp * PA_S_PER_CP / (specific_gravity * WATER_KG_M3)
    ratio = gap * gap * _angular_speed(speed_rpm) / nu
    return 2.0 * eta * eta * ratio * ratio / (1.0 - eta * eta)


def stresses_psi(rod_diameter_in: float, torque_lbf_ft: float,
                 axial_load_lbf: float) -> tuple[float, float, float]:
    """Axial ``F / A``, surface shear ``16 T / (pi d^3)`` and ``sqrt(s^2 + 3 t^2)``."""
    d = rod_diameter_in
    axial = axial_load_lbf / (pi * d * d / 4.0)
    shear = 16.0 * torque_lbf_ft * 12.0 / (pi * d * d * d)
    return axial, shear, sqrt(axial * axial + 3.0 * shear * shear)
