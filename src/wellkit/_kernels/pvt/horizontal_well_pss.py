"""Babu-Odeh horizontal well anywhere in a sealed box: Cases 1 and 2, three permeabilities."""
from dataclasses import dataclass, field
from fractions import Fraction
from math import isfinite, log, pi, sin, sqrt

from .pss_material_balance import pss_material_balance
from .well_rejection import WellRejection, finite, number

# Ranges over which evaluation/evaluate_horizontal_well.py measures the error.
ANISOTROPY = (0.01, 1000.0)
WIDTH = 250.0
RADIUS = (1e-7, 0.03)
WALL_RADII = 5.0
PENETRATION = 0.2
LONGEST = 2.0
# Rounding of the inputs may put a well this far past a limit, as a fit does when it scales k.
LOW, HIGH = 1 - 1e-12, 1 + 1e-12


class HorizontalWellError(WellRejection):
    """Rejected well, position or numeric range; code is stable."""


def _entry(x: float) -> float:
    """F of Babu and Odeh's Case 1; F(x) = -F(2 - x) above 1.

    F jumps by 0.016 at 1. Rounding of the inputs must not choose the side.
    """
    if x > HIGH:
        return -_entry(2 - x)
    return -x * (0.145 + log(x) - 0.137 * x * x)


@dataclass(frozen=True)
class HorizontalWellPSS:
    permeability_x_m2: float
    permeability_y_m2: float
    permeability_z_m2: float
    viscosity_pa_s: float
    box_x_m: float
    box_y_m: float
    thickness_m: float
    well_length_m: float
    well_radius_m: float
    well_x_m: float
    well_y_m: float
    well_z_m: float
    effective_permeability_m2: float = field(init=False)
    penetration_ratio: float = field(init=False)
    log_shape_factor: float = field(init=False)
    restricted_entry_skin: float = field(init=False)
    total_resistance: float = field(init=False)
    productivity_m3_per_pa_s: float = field(init=False)

    def __post_init__(self):
        for name, unit in (("permeability_x_m2", "m2"), ("permeability_y_m2", "m2"),
                           ("permeability_z_m2", "m2"), ("viscosity_pa_s", "Pa*s"),
                           ("box_x_m", "m"), ("box_y_m", "m"), ("thickness_m", "m"),
                           ("well_length_m", "m"), ("well_radius_m", "m"), ("well_x_m", "m"),
                           ("well_y_m", "m"), ("well_z_m", "m")):
            object.__setattr__(self, name,
                               number(getattr(self, name), HorizontalWellError, name, unit))
        a, b, h = self.box_x_m, self.box_y_m, self.thickness_m
        length, rw = self.well_length_m, self.well_radius_m
        x, y, z = self.well_x_m, self.well_y_m, self.well_z_m
        if length > b:
            self._refuse("well_outside_box", "well_length_m", length, "m", b,
                         f"well_length_m must be at most box_y_m = {b} m")
        for name, value, low, high in (("well_x_m", x, 0.0, a), ("well_z_m", z, 0.0, h)):
            if not low < value < high:
                self._refuse("well_outside_box", name, value, "m", [low, high],
                             f"{name} must be between {low} and {high} m")
        # The ends may touch the box within rounding of the inputs.
        slack = 1e-12 * b
        if not length / 2 - slack <= y <= b - length / 2 + slack:
            self._refuse("well_outside_box", "well_y_m", y, "m", [length / 2, b - length / 2],
                         "well_y_m, the midpoint of the well, must be from "
                         f"{length / 2} to {b - length / 2} m so that both ends are in the box")

        root_x, root_y, root_z = (sqrt(k) for k in (
            self.permeability_x_m2, self.permeability_y_m2, self.permeability_z_m2))
        x_over_z, x_over_y = root_x / root_z, root_x / root_y
        anisotropy = x_over_z * x_over_z
        self._within("anisotropy_domain", "permeability_x_m2",
                     "permeability_x_m2 / permeability_z_m2", anisotropy, ANISOTROPY)
        width = a / h / x_over_z
        if width > WIDTH * HIGH:
            self._refuse("aspect_domain", "box_x_m", width, "dimensionless", WIDTH,
                         f"(box_x_m / thickness_m) / sqrt(kx/kz) must be at most {WIDTH}")
        self._within("radius_domain", "well_radius_m",
                     "well_radius_m / (thickness_m * (kx/kz)**0.25)",
                     rw / h / sqrt(x_over_z), RADIUS)
        base = min(z, h - z)
        if WALL_RADII * rw > base * HIGH:
            self._refuse("radius_domain", "well_radius_m", rw, "m", base / WALL_RADII,
                         f"well_radius_m must be at most 1/{WALL_RADII:g} of the distance to the "
                         f"nearer of the top and base, {base} m")
        wall, nearest = min(x, a - x), 0.75 * h * x_over_z
        if wall < nearest * LOW:
            self._refuse("side_wall_domain", "well_x_m", wall, "m", nearest,
                         "the distance from the well to the nearer side wall must be at least "
                         f"0.75 * thickness_m * sqrt(kx/kz) = {nearest} m")
        shortest = h * root_y / root_z
        if length < shortest * LOW:
            self._refuse("length_domain", "well_length_m", length, "m", shortest,
                         "well_length_m must be at least "
                         f"thickness_m * sqrt(ky/kz) = {shortest} m")
        penetration = length / b
        if penetration < PENETRATION * LOW:
            self._refuse("penetration_domain", "well_length_m", penetration, "dimensionless",
                         PENETRATION, f"well_length_m / box_y_m must be at least {PENETRATION}")

        # Eq. 4: 2D flow to the well line across the box, for any x and z.
        offset = x / a
        across = 6.28 * width * (1 / 3 - offset + offset * offset)
        sine = -log(sin(pi * base / h))
        log_shape = across + sine - 0.5 * log(width) - 1.088
        # ln(sqrt(a*h)/rw) + ln(CH) - 0.75, evaluated without area products.
        convergence = -log(rw / h / sqrt(x_over_z)) + sine
        resistance = convergence + across - 1.838
        skin = 0.0
        if length < b:
            skin = self._entry_skin(width, convergence, across, x_over_y, x_over_z, wall)
        total = resistance + skin
        effective = root_x * root_z
        try:
            productivity = float(Fraction(2 * pi) * Fraction(effective) * Fraction(b)
                                 / (Fraction(self.viscosity_pa_s) * Fraction(total)))
        except (OverflowError, ValueError, ZeroDivisionError):
            productivity = 0.0
        if not isfinite(productivity) or productivity <= 0:
            raise HorizontalWellError(
                "productivity_range",
                "productivity_m3_per_pa_s must round to a positive finite float",
                field="productivity_m3_per_pa_s", unit="m3/(Pa*s)")
        for name, value in (("effective_permeability_m2", effective),
                            ("penetration_ratio", penetration),
                            ("log_shape_factor", log_shape),
                            ("restricted_entry_skin", skin), ("total_resistance", total),
                            ("productivity_m3_per_pa_s", productivity)):
            object.__setattr__(self, name, value)

    def _entry_skin(self, width, convergence, across, x_over_y, x_over_z, wall):
        """s_R of a well shorter than the box, Eqs. 5-12."""
        a, b, h = self.box_x_m, self.box_y_m, self.thickness_m
        length, y = self.well_length_m, self.well_y_m
        longest = LONGEST * a / x_over_y
        if length > longest * HIGH:
            self._refuse("length_domain", "well_length_m", length, "m", longest,
                         "a well shorter than the box must be at most "
                         f"2 * box_x_m * sqrt(ky/kx) = {longest} m")
        ratio = b / length
        vertical = (ratio - 1) * (convergence - 1.84)  # Pxyz
        if a >= 0.75 * b * x_over_y:  # Case 1: radial flow in plan around the well
            gap = max(y - length / 2, b - y - length / 2)
            clear = 1.25 * gap * x_over_y
            if wall < clear * LOW:
                self._refuse("side_wall_domain", "well_x_m", wall, "m", clear,
                             "the distance from the well to the nearer side wall must be at least "
                             "1.25 * sqrt(kx/ky) times the longer distance from a well end to the end of "
                             f"the box, {clear} m")
            plan = _entry(length / (2 * b)) + 0.5 * (_entry((4 * y + length) / (2 * b))
                                                     - _entry((4 * y - length) / (2 * b)))
            # sqrt(kz/ky): with sqrt(kz/kx) the skin does not match the exact solution.
            return vertical + 2 * ratio * (b / h) * (x_over_y / x_over_z) * plan
        # Case 2: linear flow in plan towards the well
        reach = (0.5 * a + 3 * abs(self.well_x_m - a / 2)) / x_over_y
        if length < reach * LOW:
            self._refuse("length_domain", "well_length_m", length, "m", reach,
                         "in a box this long, well_length_m must be at least sqrt(ky/kx) * "
                         f"(0.5 * box_x_m + 3 * |well_x_m - box_x_m / 2|) = {reach} m")
        middle, share = y / b, length / b
        along = (6.28 * (b / a) * (b / h) * x_over_y * x_over_y / x_over_z
                 * (1 / 3 - middle + middle * middle + share / 24 * (share - 3)))
        return vertical + along + (ratio - 1) * across

    @staticmethod
    def _refuse(code, name, value, unit, limit, message):
        raise HorizontalWellError(code, f"{message}, got {value}", field=name,
                                  value=finite(value), unit=unit,
                                  limit=limit if type(limit) is list else finite(limit))

    def _within(self, code, name, label, value, limits):
        low, high = limits
        if not low * LOW <= value <= high * HIGH:
            self._refuse(code, name, value, "dimensionless", [low, high],
                         f"{label} must be from {low:g} to {high:g}")

    def forecast(self, times_s, *, initial_pressure_pa, bottomhole_pressure_pa,
                 storage_m3_per_pa, pressure_unit, volume_unit, time_unit):
        """Closed tank with this J; the bottomhole pressure is that of the well midpoint."""
        return pss_material_balance(
            times_s, initial_pressure_pa=initial_pressure_pa,
            bottomhole_pressure_pa=bottomhole_pressure_pa, storage_m3_per_pa=storage_m3_per_pa,
            productivity_m3_per_pa_s=self.productivity_m3_per_pa_s,
            pressure_unit=pressure_unit, volume_unit=volume_unit, time_unit=time_unit)
