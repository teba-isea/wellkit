"""Dead oil viscosity at another temperature, from viscosities measured at two or more.

``fit_temperature`` fits Walther's line and ``viscosity_at`` reads it, between the measured
temperatures, or beyond them when you ask for it. The oil is dead, water-free and Newtonian:
solution gas, emulsions and shear-dependent viscosity are not covered.
"""
from dataclasses import dataclass
from math import isclose, log10
from typing import Literal

from ._kernels import viscosity as _kernel
from ._boundary import public as _public
from ._validation import _iterable
from .well import _number, _rejection

__stability__ = "stable"

__all__ = [
    "ViscosityPoint", "ViscosityLine", "fit_temperature",
    "MeasuredAccuracy", "ViscosityAtTemperature", "viscosity_at",
]

Outside = Literal["refuse", "extrapolate"]
Position = Literal["between", "below", "above"]

# The range of the form with the constant 0.7 alone, cSt.
_FORM_CST = (2.0, 2.0e7)
_LEAST_SPREAD_F = 10.0
_ABSOLUTE_ZERO_F = -459.67
# Densities a dead oil can have, and what a value outside them probably is. An API gravity
# from 40 up reads as a density and cannot be told apart.
_OIL_LBM_FT3 = (40.0, 75.0)
_OTHER_UNITS = (((0.5, 1.3), "g/cm3 or specific gravity (multiply by 62.428)"),
                ((5.0, 40.0), "API gravity (give the density at the temperature)"),
                ((500.0, 1300.0), "kg/m3 (divide by 16.018)"))
# Above it a line through more than 2 points does not describe them; the published oils
# fitted on all their points stay under 13 %.
_EVALUATED_RESIDUAL_PERCENT = 20.0
# Absorbs the rounding of a difference of temperatures in degrees Fahrenheit.
_ROUNDING_F = 1e-9

# Errors of two-point lines on published measurements of 7 heavy oils and bitumens
# (evaluation/evaluate_viscosity.py): predictions, median, 90th percentile and worst, percent.
# The pairs of measured temperatures were at least 36 degF apart.
_EVALUATED_SAMPLES = 7
_EVALUATED_SPREAD_F = 36.0
_EVALUATED_TEMPERATURE_F = (68.0, 347.0)
_EVALUATED_CST = (9.9, 674000.0)
_BETWEEN = (288, 2.3, 7.3, 17.4)
_BEYOND = {  # side: (distance up to, degF, errors)
    "below": ((45.0, (128, 4.7, 13.0, 41.0)), (90.0, (73, 13.3, 32.1, 51.6)),
              (225.0, (31, 37.0, 63.1, 73.5))),
    "above": ((45.0, (128, 2.3, 7.1, 19.8)), (90.0, (73, 6.2, 12.7, 35.3)),
              (225.0, (31, 8.9, 20.1, 45.4))),
}


@dataclass(frozen=True, kw_only=True)
class ViscosityPoint:
    """One laboratory viscosity of the dead oil, with its density at the same temperature."""

    temperature_f: float
    viscosity_cp: float
    density_lbm_ft3: float

    def __post_init__(self):
        _temperature(self.temperature_f, "temperature_f")
        _number(self.viscosity_cp, "invalid_viscosity", "viscosity_cp", "cP", above=0)
        _density(self.density_lbm_ft3)


@dataclass(frozen=True, kw_only=True)
class ViscosityLine:
    """log10(log10(v + 0.7)) = intercept - slope * log10(T), v in cSt and T in kelvin.

    ``residuals_percent`` is 100 (line / measured - 1) for each point, in the order given. It is
    zero with two points and says nothing about their accuracy.
    """

    intercept: float
    slope: float
    points: tuple[ViscosityPoint, ...]
    residuals_percent: tuple[float, ...]


@dataclass(frozen=True, kw_only=True)
class MeasuredAccuracy:
    """Errors found on published oils for predictions placed like this one; not a bound.

    Absolute errors in percent. ``position`` and the distances name the group of predictions:
    ``distance_min_f`` and ``distance_max_f`` are beyond the nearest measured temperature.
    """

    position: Position
    distance_min_f: float
    distance_max_f: float
    predictions: int
    samples: int
    median_percent: float
    p90_percent: float
    worst_percent: float


@dataclass(frozen=True, kw_only=True)
class ViscosityAtTemperature:
    """Dead oil viscosity read from the line.

    ``outside_evaluated`` names what differs from the cases behind ``measured_error``:
    ``point_spread``, ``point_count``, ``residuals`` (a point more than 20 % off the line, look for
    a wrong value), ``temperature_f`` or ``kinematic_viscosity_cst``.
    """

    temperature_f: float
    viscosity_cp: float
    kinematic_viscosity_cst: float
    position: Position
    distance_beyond_f: float
    measured_error: MeasuredAccuracy
    outside_evaluated: tuple[str, ...]


def _temperature(value, field: str) -> float:
    return _number(value, "invalid_temperature", field, "degF", above=_ABSOLUTE_ZERO_F)


def _density(value) -> float:
    density = _number(value, "invalid_density", "density_lbm_ft3", "lbm/ft3")
    low, high = _OIL_LBM_FT3
    if low <= density <= high:
        return density
    likely = next((f"; it looks like {unit}" for (least, most), unit in _OTHER_UNITS
                   if least <= density < most), "")
    raise _rejection("invalid_density", "density_lbm_ft3",
                     f"an oil has {low:g} to {high:g} lbm/ft3, got {density!r}{likely}",
                     value=density, unit="lbm/ft3", limit=low if density < low else high)


def _form(value_cst: float, field: str) -> None:
    low, high = _FORM_CST
    if not low <= value_cst <= high:
        raise _rejection("outside_viscosity_form", field,
                         f"the line holds from {low:g} to {high:g} cSt, got {value_cst:.4g}",
                         value=value_cst, unit="cSt", limit=low if value_cst < low else high)


def fit_temperature(points: tuple[ViscosityPoint, ...]) -> ViscosityLine:
    """Walther's line through the measured viscosities.

    Two points give it exactly; more are fitted by least squares on the transformed values.
    The temperatures must span at least 10 degF and the kinematic viscosity must fall as the
    temperature rises. A wider span gives a much better line.
    """
    rows = tuple(_iterable(points, "points", code="invalid_points"))
    if any(type(row) is not ViscosityPoint for row in rows):
        raise _rejection("invalid_points", "points", "points must hold ViscosityPoint records")
    if len(rows) < 2:
        raise _rejection("too_few_points", "points",
                         f"a line needs at least 2 points, got {len(rows)}",
                         value=len(rows), limit=2)
    viscosities = [_kernel.cst(row.viscosity_cp, row.density_lbm_ft3) for row in rows]
    for value in viscosities:
        _form(value, "points")
    temperatures = [float(row.temperature_f) for row in rows]
    spread = max(temperatures) - min(temperatures)
    if spread < _LEAST_SPREAD_F - _ROUNDING_F:
        raise _rejection("temperatures_too_close", "points",
                         f"the temperatures must span at least {_LEAST_SPREAD_F:g} degF, "
                         f"got {spread:.3g}", value=spread, unit="degF", limit=_LEAST_SPREAD_F)
    ordered = sorted(zip(temperatures, viscosities))
    for (cold, thick), (hot, thin) in zip(ordered, ordered[1:]):
        if hot > cold and thin >= thick:
            raise _rejection("viscosity_not_falling", "points",
                             f"the kinematic viscosity must fall with temperature: {thick:.4g} "
                             f"cSt at {cold:g} degF and {thin:.4g} cSt at {hot:g} degF",
                             value=thin, unit="cSt", limit=thick)
    kelvin = [_kernel.kelvin(t) for t in temperatures]
    intercept, slope = _kernel.line(kelvin, viscosities)
    residuals = tuple(
        100.0 * (_kernel.viscosity_cst(intercept - slope * log10(t)) / v - 1.0)
        for t, v in zip(kelvin, viscosities))
    return ViscosityLine(intercept=intercept, slope=slope, points=rows,
                         residuals_percent=residuals)


def viscosity_at(line: ViscosityLine, *, temperature_f: float, density_lbm_ft3: float,
                 outside: Outside) -> ViscosityAtTemperature:
    """Viscosity of the dead oil at ``temperature_f``, where its density is ``density_lbm_ft3``.

    ``outside`` says what to do beyond the measured temperatures. ``"refuse"`` raises
    ``outside_measured_temperatures``. ``"extrapolate"`` answers with the errors measured at
    that side and distance, and refuses where none were measured: more than 225 degF beyond, or
    a line whose temperatures span less than 36 degF. Predicting colder than the measurements
    is much less accurate than predicting hotter.
    """
    if type(line) is not ViscosityLine:
        raise _rejection("invalid_line", "line", "line must be a ViscosityLine from "
                         "fit_temperature")
    fitted = fit_temperature(line.points)
    for name in ("intercept", "slope"):
        given = _number(getattr(line, name), "invalid_line", name, "1")
        if not isclose(given, getattr(fitted, name), rel_tol=1e-9, abs_tol=1e-12):
            raise _rejection("inconsistent_line", "line",
                             f"the {name} of the line is not that of its points", value=given)
    target = _temperature(temperature_f, "temperature_f")
    density = _density(density_lbm_ft3)
    if type(outside) is not str or outside not in ("refuse", "extrapolate"):
        raise _rejection("unknown_outside_choice", "outside",
                         "outside must be 'refuse' or 'extrapolate'")
    temperatures = [float(row.temperature_f) for row in fitted.points]
    low, high = min(temperatures), max(temperatures)
    position: Position = "below" if target < low else "above" if target > high else "between"
    distance = max(low - target, target - high, 0.0)
    if position != "between" and outside == "refuse":
        raise _rejection("outside_measured_temperatures", "temperature_f",
                         f"{target:g} degF is outside the measured {low:g} to {high:g} degF",
                         value=target, unit="degF", limit=low if position == "below" else high)
    narrow = high - low < _EVALUATED_SPREAD_F - _ROUNDING_F
    if position == "between":
        floor, ceiling, errors = 0.0, 0.0, _BETWEEN
    else:
        if narrow:
            raise _rejection("outside_measured_error", "line",
                             f"no error was measured beyond lines spanning under "
                             f"{_EVALUATED_SPREAD_F:g} degF, this one spans {high - low:.3g}",
                             value=high - low, unit="degF", limit=_EVALUATED_SPREAD_F)
        floor = 0.0
        for ceiling, errors in _BEYOND[position]:
            if distance <= ceiling + _ROUNDING_F:
                break
            floor = ceiling
        else:
            raise _rejection("outside_measured_error", "temperature_f",
                             f"no error was measured more than {ceiling:g} degF beyond the "
                             f"points, this is {distance:.4g}", value=distance, unit="degF",
                             limit=ceiling)
    ordinate = fitted.intercept - fitted.slope * log10(_kernel.kelvin(target))
    # Compared before the double exponential, which overflows far from the points.
    least, most = (_kernel.ordinate(value) for value in _FORM_CST)
    if not least <= ordinate <= most:
        bound = _FORM_CST[0] if ordinate < least else _FORM_CST[1]
        raise _rejection("outside_viscosity_form", "temperature_f",
                         f"at {target:g} degF the line passes {bound:g} cSt, where it no longer "
                         "holds", value=target, unit="degF")
    kinematic = _kernel.viscosity_cst(ordinate)
    outside_evaluated = tuple(name for name, beyond in (
        ("point_spread", narrow),
        ("point_count", len(temperatures) > 2),
        ("residuals", max(map(abs, fitted.residuals_percent)) > _EVALUATED_RESIDUAL_PERCENT),
        ("temperature_f", not _EVALUATED_TEMPERATURE_F[0] - _ROUNDING_F <= target
         <= _EVALUATED_TEMPERATURE_F[1] + _ROUNDING_F),
        ("kinematic_viscosity_cst", not _EVALUATED_CST[0] <= kinematic <= _EVALUATED_CST[1]),
    ) if beyond)
    predictions, median, p90, worst = errors
    return ViscosityAtTemperature(
        temperature_f=target,
        viscosity_cp=kinematic * density * _kernel.G_CM3_PER_LBM_FT3,
        kinematic_viscosity_cst=kinematic, position=position, distance_beyond_f=distance,
        measured_error=MeasuredAccuracy(
            position=position, distance_min_f=floor, distance_max_f=ceiling,
            predictions=predictions, samples=_EVALUATED_SAMPLES, median_percent=median,
            p90_percent=p90, worst_percent=worst),
        outside_evaluated=outside_evaluated)


_public(__name__)
