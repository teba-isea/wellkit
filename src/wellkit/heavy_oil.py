"""Heavy oil with gas, from values measured on your oil.

Give the tank gravity, a measured dead oil viscosity and the measured solution gas. ``state``
returns the viscosity, volume factor and density with that gas at a pressure, and what error
each method showed on published laboratory data of the same gravity, temperature and gas. It
refuses where no such data exists. Up to 16.5 degAPI, ``solubility`` estimates the
bubblepoint or the gas dissolved from a correlation you name; a measured value is better. To move a dead viscosity to another temperature use
``wellkit.viscosity``; for oil with diluent, blend first with ``wellkit.diluent``; the errors
stated were not measured on that chain.
"""
from dataclasses import dataclass
from math import exp
from typing import Literal

from ._kernels import heavy_oil as _kernel
from ._kernels.pvt.oil_density import mccain_hill_density
from ._kernels.pvt.oil_transport import _undersaturated_viscosity
from ._boundary import public as _public
from ._validation import _number, _rejection

__stability__ = "stable"

__all__ = ["HeavyOilAccuracy", "HeavyOilSolubility", "HeavyOilState", "solubility", "state"]

Phase = Literal["saturated", "below_bubblepoint", "above_bubblepoint"]
Estimated = Literal["bubblepoint_pressure", "solution_gor", "neither"]

_HOT_F = 160.0       # above this a case is in the hot temperature class
_HIGH_GOR = 150.0    # above this it is in the high gas class, scf/STB
# Gravity classes: upper limit in degAPI.
_GRAVITY = (10.0, 16.5, 22.3)
_LEAST_API = 6.0
_GAS_GRAVITY = (0.55, 1.52)
# Above the largest measured in De Ghetto's oils, 42.9e-6.
_MOST_COMPRESSIBILITY_PER_PSI = 5e-5
# Gas at the bubblepoint over its pressure; the measured oils reach 0.37.
_MOST_GOR_PER_PSI = 0.4
_LEAST_PRESSURE_PSIA = 14.65
# The undersaturated viscosity was 3 % off (median) up to here and over 20 % off beyond.
_MOST_ABOVE_BUBBLEPOINT_PSI = 2000.0
# TABLES
# Extremes of the measurements in each gravity class: degF, cP, scf/STB and psia.
_RANGES = (
    ((65.4, 428.0), (7.1, 113977.0), 487.0, 5400.0),
    ((68.5, 347.0), (8.6, 7600.0), 587.0, 4300.0),
    ((131.4, 268.7), (7.7, 161.3), 770.0, 3725.0),
)
# The gas left below the bubblepoint was measured up to this gravity, between these
# temperatures and with this much gas at the bubblepoint.
_BELOW_MOST_API = 11.1
_BELOW_TEMPERATURE_F = (86.0, 428.0)
_BELOW_MOST_GOR = 122.0
# Errors by (gravity class, hot, high gas): oils, points, median and worst percent over oils,
# held-out oils and their median. evaluation/evaluate_heavy_oil.py computes every number.
_VISCOSITY = {
    (0, False, False): (4, 32, 8.1, 13.7, 3, 9.7),
    (0, False, True): (3, 6, 17.8, 38.3, 1, 1.8),
    (0, True, False): (16, 64, 8.8, 39.4, 10, 9.5),
    (0, True, True): (2, 3, 32.6, 33.6, 1, 31.6),
    (1, False, False): (3, 24, 16.5, 17.2, 0, None),
    (1, False, True): (6, 11, 10.9, 29.1, 4, 13.4),
    (1, True, False): (12, 66, 27.3, 82.8, 4, 27.3),
    (1, True, True): (5, 7, 13.9, 16.0, 1, 13.9),
    (2, False, False): (3, 6, 6.1, 22.8, 2, 3.6),
    (2, False, True): (3, 5, 15.1, 34.0, 1, 15.1),
    (2, True, False): (12, 14, 11.3, 32.1, 7, 10.5),
    (2, True, True): (10, 16, 16.4, 53.7, 4, 12.9),
}
_VOLUME = {
    (0, False, False): (2, 12, 1.0, 1.2, 2, 1.0),
    (0, False, True): (3, 3, 0.5, 1.4, 1, 1.4),
    (0, True, False): (11, 43, 0.9, 2.9, 7, 0.8),
    (0, True, True): (3, 3, 0.3, 2.6, 1, 0.3),
    (1, False, False): (3, 24, 0.2, 0.3, 0, None),
    (1, False, True): (6, 6, 1.7, 3.1, 4, 1.7),
    (1, True, False): (16, 78, 0.7, 2.0, 8, 0.8),
    (1, True, True): (23, 29, 1.9, 8.8, 10, 1.7),
    (2, False, False): (3, 3, 0.7, 1.0, 2, 0.8),
    (2, False, True): (3, 3, 1.0, 2.7, 1, 0.9),
    (2, True, False): (11, 11, 0.4, 1.2, 7, 0.3),
    (2, True, True): (25, 26, 2.3, 5.2, 12, 2.4),
}
# The same with no pressure given, where the factor is Al-Shammasi.
_VOLUME_NO_PRESSURE = {
    (0, False, False): (2, 12, 1.8, 2.1, 2, 1.8),
    (0, False, True): (3, 3, 1.3, 3.7, 1, 3.7),
    (0, True, False): (11, 43, 3.0, 6.2, 7, 2.7),
    (0, True, True): (3, 3, 1.6, 1.7, 1, 1.7),
    (1, False, False): (3, 24, 0.6, 0.8, 0, None),
    (1, False, True): (6, 6, 0.5, 2.3, 4, 0.8),
    (1, True, False): (16, 78, 1.0, 2.2, 8, 1.0),
    (1, True, True): (23, 29, 1.3, 6.1, 10, 1.6),
    (2, False, False): (3, 3, 2.8, 3.1, 2, 1.6),
    (2, False, True): (3, 3, 3.8, 6.2, 1, 3.8),
    (2, True, False): (11, 11, 2.1, 3.7, 7, 2.1),
    (2, True, True): (25, 26, 1.2, 6.5, 12, 1.1),
}
_VISCOSITY_BELOW = (3, 25, 6.8, 101.6, 1, 6.8)
_GAS_BELOW = (3, 25, 9.6, 18.9, 1, 9.6)

_SOLUBILITY = "valko_mccain_2003"
_SOLUBILITY_MOST_API = 16.5
_METHANE = "coates_2005_methane_bitumen"
# degAPI answered and measured, degF, psia, and gas gravity answered; methane is 0.554.
_METHANE_API, _METHANE_MEASURED_API = (7.0, 10.0), (7.2, 8.4)
_METHANE_TEMPERATURE_F = (80.0, 500.0)
_METHANE_PRESSURE_PSIA = (60.0, 1500.0)
_METHANE_MEASURED_PSIA, _METHANE_MEASURED_GOR = (87.0, 1418.0), (5.16, 111.6)
_METHANE_GAS, _METHANE_MEASURED_GAS = (0.55, 0.60), 0.56
# Errors of six bitumens, one value for each: oils, points, median and worst oil, percent,
# held-out oils and their median. The band is the lowest and highest oil (median measured over
# computed): a span of oils, not a coverage for points or for a new oil.
_METHANE_BUBBLEPOINT = (6, 150, 14.0, 25.0, 2, 12.5)
_METHANE_GAS_ERROR = (6, 150, 12.1, 33.5, 2, 11.1)
_METHANE_BUBBLEPOINT_BAND, _METHANE_GAS_BAND = (0.88, 1.34), (0.75, 1.14)
# Least degAPI, then the extremes of the oils the correlation was checked on: degF, gas
# gravity, scf/STB and psia. evaluation/evaluate_heavy_oil.py computes these and the tables.
_SOLUBILITY_RANGES = (6.0, (147.9, 269.6), (0.675, 1.491), (17.31, 586.67), (208.86, 4021.96))
# By gravity (to 10 degAPI, above): oils, points, median and worst percent, held-out oils and
# their median; then measured over computed at the first and ninth tenth of the oils.
_BUBBLEPOINT = ((15, 15, 11.9, 38.2, 7, 12.3), (42, 42, 13.0, 75.6, 22, 13.5))
_BUBBLEPOINT_BAND = ((1.0, 1.45), (0.78, 1.41))
_GAS_CORRELATED = ((15, 15, 15.8, 83.8, 7, 18.4), (42, 42, 15.9, 432.3, 22, 15.9))
_GAS_CORRELATED_BAND = ((0.66, 0.99), (0.63, 1.34))
# Where the equation is still evaluated to compare it with two measured values.
_CHECK_LIMITS = (("stock_tank_api", "degAPI", 5.0, 30.0), ("temperature_f", "degF", 40.0, 450.0),
                 ("gas_specific_gravity", "1", 0.55, 2.0),
                 ("solution_gor_scf_stb", "scf/STB", 1.1, 5000.0))


@dataclass(frozen=True, kw_only=True)
class HeavyOilAccuracy:
    """Errors a method showed on published oils like this one; not a bound.

    The error of an oil is the mean absolute percent error of its points; ``median_percent`` and
    ``worst_percent`` are over ``oils``. ``held_out_oils`` of them had no part in choosing the
    method, and ``held_out_median_percent`` is their median, ``None`` when there are none.
    """

    oils: int
    points: int
    median_percent: float
    worst_percent: float
    held_out_oils: int
    held_out_median_percent: float | None


@dataclass(frozen=True, kw_only=True)
class HeavyOilSolubility:
    """Bubblepoint pressure and the gas dissolved there, one of them from a correlation.

    ``estimated`` names the one computed. With both measured it is ``"neither"``:
    ``correlation_difference_percent`` says how far the correlation's bubblepoint is from
    yours, and ``outside_checked_data`` names the inputs unlike any oil it was checked on,
    where ``error`` does not apply. ``error`` and the range belong to the computed quantity (the bubblepoint
    when neither is); the range field held the measurement in 8 of 10 published oils. With
    ``coates_2005_methane_bitumen`` the errors are one value for each of six bitumens and the
    range is the span of those oils, not a coverage.
    """

    correlation: str
    estimated: Estimated
    temperature_f: float
    bubblepoint_pressure_psia: float
    solution_gor_scf_stb: float
    correlation_difference_percent: float | None
    outside_checked_data: tuple[str, ...]
    error: HeavyOilAccuracy
    bubblepoint_pressure_range_psia: tuple[float, float] | None
    solution_gor_range_scf_stb: tuple[float, float] | None


@dataclass(frozen=True, kw_only=True)
class HeavyOilState:
    """Oil with its dissolved gas at one pressure and temperature.

    ``pressure_psia`` is ``None`` for a saturated oil of unstated bubblepoint. The volume factor
    and density are ``None`` where no open measurement exists, and so is their error.
    ``solution_gor_error`` is given only below the bubblepoint, where the gas left is estimated.

    ``solubility_estimated`` names what a correlation supplied, and is ``None`` when the gas and
    any bubblepoint are yours. ``solubility_error`` is that correlation's; the range of the
    estimated quantity held the measurement in 8 of 10 published oils (for the methane fit it is
    the span of six bitumens), and ``viscosity_range_cp`` the viscosity at the two ends. The other errors were measured
    with a measured gas and bubblepoint and do not include it.
    """

    phase: Phase
    pressure_psia: float | None
    temperature_f: float
    solution_gor_scf_stb: float
    viscosity_cp: float
    viscosity_ratio: float
    formation_volume_factor_rb_stb: float | None
    density_lbm_ft3: float | None
    viscosity_error: HeavyOilAccuracy
    volume_factor_error: HeavyOilAccuracy | None
    solution_gor_error: HeavyOilAccuracy | None
    bubblepoint_pressure_psia: float | None
    solubility_estimated: Estimated | None
    solubility_error: HeavyOilAccuracy | None
    bubblepoint_pressure_range_psia: tuple[float, float] | None
    solution_gor_range_scf_stb: tuple[float, float] | None
    viscosity_range_cp: tuple[float, float] | None
    correlations: tuple[str, ...]
    solubility_outside_checked_data: tuple[str, ...] = ()


def _refuse(field: str, message: str, value: float, unit: str, limit: float | None = None):
    return _rejection("outside_measured_error", field, message, value=value, unit=unit,
                      limit=limit)


def _measured(row) -> HeavyOilAccuracy | None:
    if row is None:
        return None
    oils, points, median, worst, held_out, held_out_median = row
    return HeavyOilAccuracy(oils=oils, points=points, median_percent=median, worst_percent=worst,
                         held_out_oils=held_out, held_out_median_percent=held_out_median)


def _inside(value: float, limits: tuple[float, float], field: str, unit: str) -> None:
    low, high = limits
    if not low <= value <= high:
        raise _refuse(field, f"open measurements of this gravity go from {low:g} to {high:g} "
                      f"{unit}, got {value:g}", value, unit, low if value < low else high)


def _named(correlation: str) -> None:
    if correlation not in (_SOLUBILITY, _METHANE):
        raise _rejection("invalid_option", "correlation",
                         f"the correlation is {_SOLUBILITY!r} or {_METHANE!r}, "
                         f"got {correlation!r}")


def _methane(api: float, temperature: float, gas: float, rs: float | None,
             pressure: float | None) -> tuple[float, float]:
    """(bubblepoint, gas) from the methane law, with the one that is None computed."""
    for field, unit, value, (low, high) in (
            ("stock_tank_api", "degAPI", api, _METHANE_API),
            ("temperature_f", "degF", temperature, _METHANE_TEMPERATURE_F),
            ("gas_specific_gravity", "1", gas, _METHANE_GAS)):
        if not low <= value <= high:
            raise _refuse(field, f"the methane law is answered from {low:g} to {high:g} {unit}, "
                          f"got {value:g}", value, unit, low if value < low else high)
    low, high = _METHANE_PRESSURE_PSIA
    if pressure is not None:
        _inside(pressure, _METHANE_PRESSURE_PSIA, "pressure_psia", "psia")
        return pressure, _kernel.methane_solution_gor(pressure, temperature)
    found = _kernel.methane_bubblepoint(rs, temperature, low, high)
    if found is None:
        least, most = (_kernel.methane_solution_gor(end, temperature) for end in (low, high))
        raise _refuse("solution_gor_scf_stb", f"from {low:g} to {high:g} psia methane dissolves "
                      f"{least:.3g} to {most:.3g} scf/STB at this temperature, got {rs:g}", rs,
                      "scf/STB")
    return found, rs


def _outside_outputs(correlation: str, estimated: str, bubblepoint: float,
                     ratio: float) -> tuple[str, ...]:
    """The computed quantity, named when no checked oil reached it."""
    if correlation == _METHANE:
        ratios, pressures = _METHANE_MEASURED_GOR, _METHANE_MEASURED_PSIA
    else:
        ratios, pressures = _SOLUBILITY_RANGES[3], _SOLUBILITY_RANGES[4]
    name, value, (low, high) = (
        ("solution_gor_scf_stb", ratio, ratios) if estimated == "solution_gor"
        else ("bubblepoint_pressure_psia", bubblepoint, pressures))
    return () if low <= value <= high else (name,)


def _methane_extrapolated(api: float, gas: float, pressure: float | None,
                          rs: float | None) -> tuple[str, ...]:
    """The inputs answered beyond what was measured."""
    low, high = _METHANE_MEASURED_API
    return ((() if low <= api <= high else ("stock_tank_api",))
            + (("gas_specific_gravity",) if gas > _METHANE_MEASURED_GAS else ())
            + tuple(name for name, value, (least, most) in (
                ("pressure_psia", pressure, _METHANE_MEASURED_PSIA),
                ("solution_gor_scf_stb", rs, _METHANE_MEASURED_GOR))
                if value is not None and not least <= value <= most))


def _correlated(correlation: str, api: float, temperature: float, gas: float,
                rs: float | None, pressure: float | None) -> tuple[float, float]:
    """(bubblepoint, gas) with the one that is None computed, inside the measured oils."""
    if correlation == _METHANE:
        return _methane(api, temperature, gas, rs, pressure)
    least_api, temperatures, gravities, ratios, pressures = _SOLUBILITY_RANGES
    if not least_api <= api <= _SOLUBILITY_MOST_API:
        raise _refuse("stock_tank_api", f"the correlation was checked from {least_api:g} to "
                      f"{_SOLUBILITY_MOST_API:g} degAPI, got {api:g}; fluids.oil_bubblepoint "
                      "covers lighter oil", api, "degAPI")
    _inside(temperature, temperatures, "temperature_f", "degF")
    if not gravities[0] <= gas <= gravities[1]:
        raise _refuse("gas_specific_gravity", f"the correlation was checked with gas of gravity "
                      f"{gravities[0]:g} to {gravities[1]:g}, got {gas:g}. On bitumen holding "
                      "methane alone it found about 60 % less gas than was measured: measure "
                      "the gas and bubblepoint", gas, "1")
    if rs is not None:
        _inside(rs, ratios, "solution_gor_scf_stb", "scf/STB")
    if pressure is not None:
        _inside(pressure, pressures, "pressure_psia", "psia")
    if rs is None:
        _, _, low, high = _CHECK_LIMITS[-1]
        found = _kernel.solution_gor(pressure, temperature, api, gas, low, high)
        if found is None:
            raise _refuse("pressure_psia", f"the correlation holds no gas-oil ratio from {low:g} "
                          f"to {high:g} scf/STB at {pressure:g} psia", pressure, "psia")
        return pressure, found
    return _kernel.bubblepoint_pressure(rs, temperature, api, gas), rs


def _compared(api: float, temperature: float, gas: float, rs: float,
              pressure: float) -> tuple[float, tuple[str, ...]]:
    """The correlation's bubblepoint beside a measured one, and what is unlike its oils."""
    for (field, unit, low, high), value in zip(_CHECK_LIMITS, (api, temperature, gas, rs)):
        if not low <= value <= high:
            raise _refuse(field, f"the correlation is evaluated from {low:g} to {high:g} "
                          f"{unit}, got {value:g}", value, unit, low if value < low else high)
    least_api, *limits = _SOLUBILITY_RANGES
    outside = [] if least_api <= api <= _SOLUBILITY_MOST_API else ["stock_tank_api"]
    names = ("temperature_f", "gas_specific_gravity", "solution_gor_scf_stb", "pressure_psia")
    outside += [name for name, value, (low, high)
                in zip(names, (temperature, gas, rs, pressure), limits)
                if not low <= value <= high]
    return _kernel.bubblepoint_pressure(rs, temperature, api, gas), tuple(outside)


def _solubility_accuracy(correlation: str, api: float, estimated: Estimated):
    """The error row and the 8-in-10 factors of the computed quantity."""
    if correlation == _METHANE:
        if estimated == "solution_gor":
            return _measured(_METHANE_GAS_ERROR), _METHANE_GAS_BAND
        return _measured(_METHANE_BUBBLEPOINT), _METHANE_BUBBLEPOINT_BAND
    gravity = 0 if api <= _GRAVITY[0] else 1
    if estimated == "solution_gor":
        return _measured(_GAS_CORRELATED[gravity]), _GAS_CORRELATED_BAND[gravity]
    return _measured(_BUBBLEPOINT[gravity]), _BUBBLEPOINT_BAND[gravity]


def _ranges(estimated: Estimated | None, band: tuple[float, float] | None) -> dict:
    return {"bubblepoint_pressure_range_psia":
            band if estimated == "bubblepoint_pressure" else None,
            "solution_gor_range_scf_stb": band if estimated == "solution_gor" else None}


def solubility(*, stock_tank_api: float, temperature_f: float, gas_specific_gravity: float,
               correlation: str, solution_gor_scf_stb: float | None = None,
               pressure_psia: float | None = None) -> HeavyOilSolubility:
    """Bubblepoint from the gas, or gas from the bubblepoint, of oil of 16.5 degAPI or less.

    Give ``solution_gor_scf_stb`` to estimate the bubblepoint, or ``pressure_psia``, a
    bubblepoint or saturation pressure, to estimate the gas dissolved there. Give both, as
    measured, to see how far ``correlation`` is from your oil; that comparison also answers
    for oils unlike those it was checked on, and says so. ``correlation`` is
    ``"valko_mccain_2003"``, or for extra-heavy oil with methane
    ``"coates_2005_methane_bitumen"`` (7 to 10 degAPI, 80 to 500 degF, 60 to 1500 psia, gas
    gravity to 0.60), an empirical fit whose ``outside_checked_data`` names inputs beyond the
    measurements. Its range is the span of six bitumens, not 8 in 10.
    A laboratory value is better than any estimate.
    """
    api = _number(stock_tank_api, "invalid_gravity", "stock_tank_api", "degAPI", above=0)
    temperature = _number(temperature_f, "invalid_temperature", "temperature_f", "degF",
                          above=-459.67)
    gas = _number(gas_specific_gravity, "invalid_gas_gravity", "gas_specific_gravity", "1",
                  above=0)
    _named(correlation)
    rs = pressure = None
    if solution_gor_scf_stb is not None:
        rs = _number(solution_gor_scf_stb, "invalid_fluid", "solution_gor_scf_stb", "scf/STB",
                     above=0)
    if pressure_psia is not None:
        pressure = _number(pressure_psia, "invalid_pressure", "pressure_psia", "psia",
                           minimum=_LEAST_PRESSURE_PSIA)
    if rs is None and pressure is None:
        raise _rejection("invalid_option", "solution_gor_scf_stb",
                         "give solution_gor_scf_stb, pressure_psia or both")
    difference = band = None
    outside: tuple[str, ...] = ()
    if rs is not None and pressure is not None:
        if correlation == _METHANE:
            computed, _ = _methane(api, temperature, gas, rs, None)
            outside = _methane_extrapolated(api, gas, pressure, rs)
        else:
            computed, outside = _compared(api, temperature, gas, rs, pressure)
        estimated: Estimated = "neither"
        difference = 100 * (computed / pressure - 1)
        error, _ = _solubility_accuracy(correlation, api, estimated)
        bubblepoint, ratio = pressure, rs
    else:
        estimated = "bubblepoint_pressure" if pressure is None else "solution_gor"
        bubblepoint, ratio = _correlated(correlation, api, temperature, gas, rs, pressure)
        error, factors = _solubility_accuracy(correlation, api, estimated)
        if correlation == _METHANE:
            outside = _methane_extrapolated(api, gas, pressure, rs)
        beyond = _outside_outputs(correlation, estimated, bubblepoint, ratio)
        outside += beyond
        if not beyond:
            value = bubblepoint if pressure is None else ratio
            band = (value * factors[0], value * factors[1])
    return HeavyOilSolubility(
        correlation=correlation, estimated=estimated, temperature_f=temperature,
        bubblepoint_pressure_psia=bubblepoint, solution_gor_scf_stb=ratio,
        correlation_difference_percent=difference, outside_checked_data=outside, error=error,
        **_ranges(estimated, band))


def _viscosity(dead: float, rsb: float, pressure: float | None,
               bubblepoint: float | None) -> float:
    if pressure is None or pressure == bubblepoint:
        return _kernel.saturated_viscosity(dead, rsb)
    if pressure < bubblepoint:
        return _kernel.saturated_viscosity(dead, rsb * pressure / bubblepoint)
    return _undersaturated_viscosity(_kernel.saturated_viscosity(dead, rsb), bubblepoint,
                                     pressure)


def state(*, stock_tank_api: float, temperature_f: float, dead_oil_viscosity_cp: float,
          gas_specific_gravity: float, solution_gor_scf_stb: float | None = None,
          pressure_psia: float | None = None, bubblepoint_pressure_psia: float | None = None,
          compressibility_per_psi: float | None = None,
          solubility_correlation: str | None = None) -> HeavyOilState:
    """Viscosity, volume factor and density of a heavy oil with its gas.

    ``dead_oil_viscosity_cp`` is the laboratory dead oil viscosity at ``temperature_f`` and
    atmospheric pressure, and ``solution_gor_scf_stb`` the gas dissolved at the bubblepoint.
    Without ``pressure_psia`` and ``bubblepoint_pressure_psia`` the answer is the saturated oil
    holding that gas. Give both or neither. Below the bubblepoint the gas left is taken as
    proportional to pressure, which was measured only up to 11.1 degAPI. With pressures the
    volume factor and density are McCain-Hill, without them Al-Shammasi.

    ``solubility_correlation``, one of those of ``solubility``, supplies only what you
    did not measure, as ``solubility`` does: without ``solution_gor_scf_stb``, the gas at
    ``bubblepoint_pressure_psia``, or else the oil saturated at ``pressure_psia``; with the gas
    and no bubblepoint, the bubblepoint. It refuses when both are yours.

    Refuses what lies outside the published measurements: see specs/heavy-oil.md.
    """
    api = _number(stock_tank_api, "invalid_gravity", "stock_tank_api", "degAPI", above=0)
    temperature = _number(temperature_f, "invalid_temperature", "temperature_f", "degF",
                          above=-459.67)
    if dead_oil_viscosity_cp is None:
        raise _rejection(
            "invalid_viscosity", "dead_oil_viscosity_cp",
            "heavy oil viscosity is not predicted from gravity: measure the dead oil viscosity "
            "of this crude. With laboratory points at two or more temperatures, "
            "wellkit.viscosity.fit_temperature and viscosity_at give it at temperature_f")
    dead = _number(dead_oil_viscosity_cp, "invalid_viscosity", "dead_oil_viscosity_cp", "cP",
                   above=0)
    rsb = None
    if solution_gor_scf_stb is not None or solubility_correlation is None:
        rsb = _number(solution_gor_scf_stb, "invalid_fluid", "solution_gor_scf_stb",
                      "scf/STB", minimum=0)
    gas = _number(gas_specific_gravity, "invalid_gas_gravity", "gas_specific_gravity", "1",
                  minimum=_GAS_GRAVITY[0], maximum=_GAS_GRAVITY[1])
    if solubility_correlation is None and (
            (pressure_psia is None) != (bubblepoint_pressure_psia is None)):
        raise _rejection("invalid_option", "bubblepoint_pressure_psia",
                         "give pressure_psia and bubblepoint_pressure_psia together, or neither")
    pressure, bubblepoint = (
        None if value is None else
        _number(value, "invalid_pressure", field, "psia", minimum=_LEAST_PRESSURE_PSIA)
        for value, field in ((pressure_psia, "pressure_psia"),
                             (bubblepoint_pressure_psia, "bubblepoint_pressure_psia")))
    compressibility = None
    if compressibility_per_psi is not None:
        compressibility = _number(compressibility_per_psi, "invalid_number",
                                  "compressibility_per_psi", "1/psi", minimum=0, maximum=_MOST_COMPRESSIBILITY_PER_PSI)

    estimated: Estimated | None = None
    solubility_error = factors = None
    outside: tuple[str, ...] = ()
    if solubility_correlation is not None:
        _named(solubility_correlation)
        if rsb is None:
            saturation = bubblepoint if bubblepoint is not None else pressure
            if saturation is None:
                raise _rejection("invalid_option", "solubility_correlation",
                                 "give a pressure, a bubblepoint or the gas-oil ratio")
            estimated = "solution_gor"
            bubblepoint, rsb = _correlated(solubility_correlation, api, temperature, gas, None,
                                           saturation)
        elif bubblepoint is None:
            estimated = "bubblepoint_pressure"
            bubblepoint, _ = _correlated(solubility_correlation, api, temperature, gas, rsb,
                                         None)
        else:
            raise _rejection("invalid_option", "solubility_correlation",
                             "the gas and the bubblepoint are both given: drop the correlation")
        if solubility_correlation == _METHANE:
            outside = _methane_extrapolated(
                api, gas, saturation if estimated == "solution_gor" else None,
                rsb if estimated == "bubblepoint_pressure" else None)
        beyond = _outside_outputs(solubility_correlation, estimated, bubblepoint, rsb)
        outside += beyond
        pressure = bubblepoint if pressure is None else pressure
        solubility_error, factors = _solubility_accuracy(solubility_correlation, api,
                                                         estimated)

    if not _LEAST_API <= api <= _GRAVITY[-1]:
        raise _refuse("stock_tank_api", f"open measurements go from {_LEAST_API:g} to "
                      f"{_GRAVITY[-1]:g} degAPI, got {api:g}", api, "degAPI")
    gravity = next(index for index, limit in enumerate(_GRAVITY) if api <= limit)
    temperatures, dead_limits, most_gor, highest = _RANGES[gravity]
    _inside(temperature, temperatures, "temperature_f", "degF")
    _inside(dead, dead_limits, "dead_oil_viscosity_cp", "cP")
    _inside(rsb, (0.0, most_gor), "solution_gor_scf_stb", "scf/STB")

    phase: Phase = "saturated"
    rs = rsb
    if pressure is not None and bubblepoint is not None:
        for value, field in ((pressure, "pressure_psia"),
                             (bubblepoint, "bubblepoint_pressure_psia")):
            if value > highest:
                raise _refuse(field, f"open measurements of this gravity go to {highest:g} psia, "
                              f"got {value:g}", value, "psia", highest)
        if rsb > _MOST_GOR_PER_PSI * bubblepoint:
            raise _refuse("bubblepoint_pressure_psia", f"no measured oil holds {rsb:g} scf/STB "
                          f"at {bubblepoint:g} psia", bubblepoint, "psia",
                          rsb / _MOST_GOR_PER_PSI)
        if pressure - bubblepoint > _MOST_ABOVE_BUBBLEPOINT_PSI:
            raise _refuse("pressure_psia", f"the viscosity was checked up to "
                          f"{_MOST_ABOVE_BUBBLEPOINT_PSI:g} psi above the bubblepoint, this is "
                          f"{pressure - bubblepoint:g}", pressure - bubblepoint, "psi",
                          _MOST_ABOVE_BUBBLEPOINT_PSI)
        if pressure > bubblepoint:
            phase = "above_bubblepoint"
        elif pressure < bubblepoint:
            phase = "below_bubblepoint"
            if api > _BELOW_MOST_API:
                raise _refuse("pressure_psia", "below the bubblepoint, the gas left was measured "
                              f"only up to {_BELOW_MOST_API:g} degAPI; give the gas dissolved "
                              "at this pressure without pressures", api, "degAPI",
                              _BELOW_MOST_API)
            _inside(temperature, _BELOW_TEMPERATURE_F, "temperature_f", "degF")
            _inside(rsb, (0.0, _BELOW_MOST_GOR), "solution_gor_scf_stb", "scf/STB")
            rs = rsb * pressure / bubblepoint

    key = (gravity, temperature > _HOT_F, rs > _HIGH_GOR)
    if phase == "below_bubblepoint":
        viscosity_error, gas_error = _measured(_VISCOSITY_BELOW), _measured(_GAS_BELOW)
    else:
        viscosity_error, gas_error = _measured(_VISCOSITY.get(key)), None
    if viscosity_error is None:
        raise _refuse("solution_gor_scf_stb", "no open measurement of viscosity with this much "
                      "gas exists at this gravity and temperature", rs, "scf/STB")
    viscosity = _viscosity(dead, rsb, pressure, bubblepoint)
    methods = [] if solubility_correlation is None else [solubility_correlation]
    methods.append("bergman_sutton_2007")
    if phase == "above_bubblepoint":
        methods.append("vazquez_beggs_1980")
    if phase == "below_bubblepoint":
        methods.append("gas_proportional_to_pressure")

    volume = density = None
    volume_error = _measured((_VOLUME if pressure is not None else _VOLUME_NO_PRESSURE).get(key))
    if volume_error is not None:
        if pressure is None:
            volume = _kernel.volume_factor(rs, temperature, api, gas)
            density = _kernel.density(rs, volume, api, gas)
            methods.append("al_shammasi_1999")
        else:
            # Above the bubblepoint McCain-Hill is taken there; only a given co compresses.
            density = mccain_hill_density(rs, min(pressure, bubblepoint), temperature, api, gas)
            volume = _kernel.density(rs, density, api, gas)
            if phase == "above_bubblepoint" and compressibility is not None:
                factor = exp(-compressibility * (pressure - bubblepoint))
                volume, density = volume * factor, density / factor
            methods.append("mccain_hill_1995")
    if compressibility is not None and (pressure is None or phase == "below_bubblepoint"
                                        or volume is None):
        raise _rejection("unused_compressibility", "compressibility_per_psi",
                         "a compressibility applies to the volume factor at or above a given "
                         "bubblepoint")
    estimate_range = viscosity_range = None
    if estimated is not None and not beyond:
        value = rsb if estimated == "solution_gor" else bubblepoint
        estimate_range = (value * factors[0], value * factors[1])
        ends = [_viscosity(dead, end, pressure, bubblepoint) if estimated == "solution_gor"
                else _viscosity(dead, rsb, pressure, pressure if pressure == bubblepoint else end)
                for end in estimate_range]
        # Above and below the bubblepoint the viscosity turns where it equals the pressure,
        # and the error band need not hold the estimate itself.
        low, high = estimate_range
        if estimated == "bubblepoint_pressure" and low <= pressure <= high:
            ends.append(_viscosity(dead, rsb, pressure, pressure))
        ends.append(viscosity)
        viscosity_range = (min(ends), max(ends))
    return HeavyOilState(
        bubblepoint_pressure_psia=bubblepoint, solubility_estimated=estimated,
        solubility_error=solubility_error, solubility_outside_checked_data=outside,
        **_ranges(estimated, estimate_range),
        viscosity_range_cp=viscosity_range,
        phase=phase, pressure_psia=pressure, temperature_f=temperature, solution_gor_scf_stb=rs,
        viscosity_cp=viscosity, viscosity_ratio=viscosity / dead,
        formation_volume_factor_rb_stb=volume, density_lbm_ft3=density,
        viscosity_error=viscosity_error, volume_factor_error=volume_error,
        solution_gor_error=gas_error, correlations=tuple(methods))


_public(__name__)
