"""Progressing cavity pump displacement, hydraulic torque and bench interpolation.

Sources: Gamboa, Olivet, Iglesias and Gonzalez (PDVSA-Intevep), 20th International Pump Users
Symposium, 2003, Eqs. 2 to 4, for the single lobe displacement with a clearance; J. L. David
Garcia, Universidad Industrial de Santander monograph, Eq. 3.2, for rate and slip; Petroleum
Engineering Handbook, Progressing Cavity Pumping Systems, Eq. 15.8, for hydraulic torque, here
with the exact unit definitions and not the rounded constant.
Inputs are trusted: ``wellkit.pcp`` validates them.
"""

from bisect import bisect_left
from math import pi

M3_PER_BBL = 0.158987294928
PA_PER_PSI = 6894.757293168361
NM_PER_LBF_FT = 1.3558179483314004

# lbf ft of torque for one bbl/d per rpm of displacement and one psi: V * dP / (2 pi).
TORQUE_FACTOR = M3_PER_BBL / 1440.0 * PA_PER_PSI / (2.0 * pi) / NM_PER_LBF_FT


def single_lobe_volume_mm3(eccentricity_mm: float, rotor_diameter_mm: float,
                           stator_pitch_mm: float, clearance_mm: float) -> float:
    """Free section ``4ed + 8ec + pi (dc + c^2)`` times the stator pitch."""
    area = (4.0 * eccentricity_mm * rotor_diameter_mm + 8.0 * eccentricity_mm * clearance_mm
            + pi * (rotor_diameter_mm * clearance_mm + clearance_mm * clearance_mm))
    return area * stator_pitch_mm


def bbl_per_d_per_rpm(volume_per_revolution_mm3: float) -> float:
    return volume_per_revolution_mm3 * 1e-9 * 1440.0 / M3_PER_BBL


def interpolate(x: float, xs: tuple[float, ...], ys: tuple[float, ...]) -> float:
    """Straight line between the neighbours of ``x``; ``xs`` rises and contains ``x``."""
    i = bisect_left(xs, x)
    if xs[i] == x:
        return ys[i]
    share = (x - xs[i - 1]) / (xs[i] - xs[i - 1])
    return ys[i - 1] + share * (ys[i] - ys[i - 1])
