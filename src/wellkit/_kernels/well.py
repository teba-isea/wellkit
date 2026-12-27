"""Annular static pressure and oil inflow shape, in field units.

Sources: ERCB, Theory and Practice of the Testing of Gas Wells (1975), Eq. B-3, for the static gas
column; SPE 14254 (McCoy, Podio and Huddleston, 1988), Eqs. 1, 5 and 6, for the gaseous liquid
column; Vogel (1968), Eq. 1, for the inflow. ``wellkit.well`` validates the inputs.
"""
from dataclasses import dataclass
from math import log

from .pvt.gas_gravity import _sutton
from .pvt.gas_z import z_kareem

# g M / R per unit of gas gravity, in degR/ft: 28.9647 g/mol, 9.80665 m/s2, 8.314462618 J/(mol K).
# The source prints its inverse as 53.34 ft/degR.
WEIGHT_R_PER_FT = 0.0289647 * 9.80665 * 0.3048 * 1.8 / 8.314462618
FAHRENHEIT_ZERO_R = 459.67
# Range of the stable Z correlation, in reduced pressure and temperature.
LOWEST_REDUCED_PRESSURE = 0.2
HIGHEST_REDUCED_PRESSURE = 15.0
REDUCED_TEMPERATURES = (1.15, 3.0)
# Two ranges compared with an equation of state: specs/well-inflow.md. Any gas is held to a gradient.
# A lean gas, inside the three limits below, is held only to the highest pressure with a Z.
HIGHEST_GAS_GRADIENT = 0.010  # psi/ft
LEAN_GRAVITY = 0.62
LEAN_IMPURITIES = 0.02
LEAN_COLDEST_F = 65.0
_STEPS = 64


class GasTooDense(Exception):
    """The gas passes the limit of its range at ``depth_ft``: a gradient, or a pressure if lean."""

    def __init__(self, value: float, limit: float, depth_ft: float):
        super().__init__(value, limit, depth_ft)
        self.value, self.limit, self.depth_ft = value, limit, depth_ft


@dataclass(frozen=True)
class GasColumn:
    """A static gas whose temperature is linear in depth."""

    gravity: float
    surface_f: float
    deep_f: float
    deep_ft: float
    pseudocritical_psia: float
    pseudocritical_r: float
    lean: bool

    def temperature_f(self, depth_ft: float) -> float:
        return self.surface_f + (self.deep_f - self.surface_f) * (depth_ft / self.deep_ft)

    def z(self, pressure_psia: float, depth_ft: float) -> float:
        """Kareem's Z; below its lowest pressure, linear in pressure from 1 at zero pressure.

        The line is the virial equation cut after its second coefficient.
        """
        reduced = pressure_psia / self.pseudocritical_psia
        low, high = REDUCED_TEMPERATURES
        # The caller checked the temperature: this only absorbs rounding at the ends.
        temperature = min(max((self.temperature_f(depth_ft) + FAHRENHEIT_ZERO_R)
                              / self.pseudocritical_r, low), high)
        z = z_kareem(pressure_reduced=min(max(reduced, LOWEST_REDUCED_PRESSURE),
                                          HIGHEST_REDUCED_PRESSURE),
                     temperature_reduced=temperature, dry_hydrocarbon_gas=True)
        return z if reduced >= LOWEST_REDUCED_PRESSURE else (
            1.0 + (z - 1.0) * reduced / LOWEST_REDUCED_PRESSURE)

    def gradient_psi_per_ft(self, pressure_psia: float, depth_ft: float) -> float:
        return (WEIGHT_R_PER_FT * self.gravity * pressure_psia / (
            self.z(pressure_psia, depth_ft) * (self.temperature_f(depth_ft) + FAHRENHEIT_ZERO_R)))

    def checked_gradient(self, pressure_psia: float, depth_ft: float) -> float:
        highest = HIGHEST_REDUCED_PRESSURE * self.pseudocritical_psia
        if self.lean and pressure_psia > highest:
            raise GasTooDense(pressure_psia, highest, depth_ft)
        # The gradient rises with pressure, so its value at the highest pressure with a Z already
        # shows that a denser gas is past the limit.
        gradient = self.gradient_psi_per_ft(min(pressure_psia, highest), depth_ft)
        if not self.lean and gradient > HIGHEST_GAS_GRADIENT:
            raise GasTooDense(gradient, HIGHEST_GAS_GRADIENT, depth_ft)
        return gradient

    def may_condense(self, pressure_psia: float, depth_ft: float) -> bool:
        """Whether a usual casing gas of this gravity would be below its dew point.

        The line was fitted to dew points of the Peng-Robinson equation for gases whose amounts
        fall by one ratio from methane to hexane: specs/well-inflow.md. Above a reduced pressure of
        1 it stays flat, near the highest temperature at which those gases condense.
        """
        temperature = (self.temperature_f(depth_ft) + FAHRENHEIT_ZERO_R) / self.pseudocritical_r
        return temperature < 1.395 + 0.098 * log(
            min(pressure_psia / self.pseudocritical_psia, 1.0))

    def static_bottom(self, surface_psia: float, depth_ft: float) -> tuple[float, bool]:
        """``bottom`` without the casing gas limits: the caller holds the column in its own.

        The pressure returned is infinite once a step passes the highest reduced pressure of Z.
        """
        highest = HIGHEST_REDUCED_PRESSURE * self.pseudocritical_psia
        pressure, step = surface_psia, depth_ft / _STEPS
        condenses = self.may_condense(pressure, 0.0)
        for index in range(_STEPS):
            top, middle, bottom = (depth_ft * (index + part) / _STEPS for part in (0.0, 0.5, 1.0))
            first = self.gradient_psi_per_ft(pressure, top)
            second = self.gradient_psi_per_ft(pressure + step * first / 2, middle)
            third = self.gradient_psi_per_ft(pressure + step * second / 2, middle)
            fourth = self.gradient_psi_per_ft(pressure + step * third, bottom)
            pressure += step * (first + 2 * (second + third) + fourth) / 6
            if pressure > highest:
                return float("inf"), condenses
            condenses = condenses or self.may_condense(pressure, bottom)
        return pressure, condenses

    def bottom(self, surface_psia: float, depth_ft: float) -> tuple[float, float, bool]:
        """Pressure and gradient at ``depth_ft``, and whether the gas may condense on the way.

        Classical fourth-order Runge-Kutta from the surface, in a fixed number of steps.
        """
        pressure, step = surface_psia, depth_ft / _STEPS
        condenses = self.may_condense(pressure, 0.0)
        for index in range(_STEPS):
            top, middle, bottom = (depth_ft * (index + part) / _STEPS for part in (0.0, 0.5, 1.0))
            first = self.checked_gradient(pressure, top)
            second = self.gradient_psi_per_ft(pressure + step * first / 2, middle)
            third = self.gradient_psi_per_ft(pressure + step * second / 2, middle)
            fourth = self.gradient_psi_per_ft(pressure + step * third, bottom)
            pressure += step * (first + 2 * (second + third) + fourth) / 6
            condenses = condenses or self.may_condense(pressure, bottom)
        return pressure, self.checked_gradient(pressure, depth_ft), condenses


def gas_column(gravity: float, surface_f: float, deep_f: float, deep_ft: float,
               impurities: float | None = None) -> GasColumn:
    # The public correlation starts at gravity 0.57. Methane, 0.554, was measured for this column.
    critical = _sutton(gravity)
    return GasColumn(gravity, surface_f, deep_f, deep_ft, critical.pressure_psia,
                     critical.temperature_rankine,
                     lean=(gravity <= LEAN_GRAVITY and impurities is not None
                           and impurities <= LEAN_IMPURITIES
                           and min(surface_f, deep_f) >= LEAN_COLDEST_F))


def drawdown_shape_psi(reservoir_psia: float, bubblepoint_psia: float,
                       pressure_psia: float) -> float:
    """``q / J`` at a flowing pressure: straight line above the bubblepoint, Vogel below."""
    knee = min(bubblepoint_psia, reservoir_psia)
    linear = reservoir_psia - max(pressure_psia, knee)
    if pressure_psia >= knee:
        return linear
    ratio = pressure_psia / knee
    return linear + knee / 1.8 * (1.0 - 0.2 * ratio - 0.8 * ratio * ratio)


def fit_index(rates: tuple[float, ...], shapes_psi: tuple[float, ...]) -> float:
    """Least squares ``J`` of ``rate = J * shape``; the single test returns ``rate / shape``."""
    return (sum(rate * shape for rate, shape in zip(rates, shapes_psi))
            / sum(shape * shape for shape in shapes_psi))
