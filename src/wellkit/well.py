"""Pumping wells in field units: pressure from an annular fluid level, and oil inflow.

``annulus_pressure`` and ``annulus_pressure_two_levels`` give the pressure at a true vertical
depth from casing pressure, the annular gas and acoustic fluid levels. ``calibrate_inflow`` and
``inflow_rate`` give the inflow of an oil well from dated tests. None of them diagnoses a well or sizes a pump.
``wellkit.reservoir.productivity`` computes an index from geometry and rock properties in SI;
this module calibrates one from measured tests.
"""
from dataclasses import dataclass
from datetime import date
from math import isclose, isfinite
from typing import Literal

from ._errors import WellkitError
from ._kernels.well import (FAHRENHEIT_ZERO_R, LEAN_COLDEST_F, LEAN_GRAVITY, LEAN_IMPURITIES,
                            REDUCED_TEMPERATURES, GasColumn, GasTooDense, drawdown_shape_psi,
                            fit_index, gas_column)
from ._validation import _iterable, shown
from ._boundary import public as _public

__stability__ = "stable"

__all__ = [
    "FluidLevel", "AnnulusGas", "AnnulusPressure", "annulus_pressure",
    "TwoLevelPressure", "annulus_pressure_two_levels",
    "StaticGasColumn", "static_gas_column",
    "WellTest", "FittedTest", "Inflow", "calibrate_inflow",
    "InflowRate", "inflow_rate",
]


# Highest water cut for which a source reports Vogel's curve on total liquid: specs/well-inflow.md.
_WATER_CUT_REPORTED = 0.97


def _rejection(code: str, field: str, message: str, *, value=None, unit: str = "",
               limit: float | None = None, **details) -> WellkitError:
    context: dict[str, object] = {"value": value, "unit": unit, **details}
    if limit is not None:
        context["limit"] = limit
    return WellkitError(f"{code}: {message}", code=code, field=field, context=context)


def _number(value, code: str, field: str, unit: str, *, above: float | None = None,
            minimum: float | None = None, maximum: float | None = None) -> float:
    """A finite float inside the stated bounds; ``above`` is an excluded lower bound."""
    result = None
    if type(value) in (int, float):
        try:
            result = float(value)
        except OverflowError:
            pass
    if result is None or not isfinite(result):
        kind = shown(value)
        raise _rejection(code, field, f"{field} must be a finite number in {unit}, got {kind}",
                         unit=unit)
    for bound, broken, word in (
            (above, above is not None and result <= above, "above"),
            (minimum, minimum is not None and result < minimum, "at least"),
            (maximum, maximum is not None and result > maximum, "at most")):
        if broken:
            raise _rejection(code, field, f"{field} must be {word} {bound:g} {unit}, "
                             f"got {result!r}", value=result, unit=unit, limit=float(bound))
    return result


def _date(value, field: str) -> date:
    if type(value) is not date:
        raise _rejection("invalid_date", field,
                         f"{field} must be a datetime.date, got {shown(value)}")
    return value


def _absolute(pressure, basis, atmosphere_psia: float, code: str, field: str) -> float:
    if basis not in ("gauge", "absolute"):
        raise _rejection("invalid_pressure_basis", field + "_basis",
                         f"{field}_basis must be 'gauge' or 'absolute', got {basis!r}")
    if basis == "gauge":
        return _number(pressure, code, field + "_psi", "psig", minimum=0) + atmosphere_psia
    return _number(pressure, code, field + "_psi", "psia", minimum=atmosphere_psia)


@dataclass(frozen=True)
class FluidLevel:
    """One stabilized acoustic fluid level with the surface pressures read with it.

    ``level_tvd_ft`` is the true vertical depth of the liquid top below ``depth_datum``. An
    acoustic survey measures length along the hole: convert it first. ``atmospheric_pressure_psia``
    is needed for either basis. Tubing pressure is recorded with the survey and reported back, but
    it does not enter any annular calculation.
    """

    date: date
    level_tvd_ft: float
    depth_datum: str
    casing_pressure_psi: float
    casing_pressure_basis: Literal["gauge", "absolute"]
    atmospheric_pressure_psia: float
    tubing_pressure_psi: float | None = None
    tubing_pressure_basis: Literal["gauge", "absolute"] | None = None

    def __post_init__(self):
        _date(self.date, "date")
        _number(self.level_tvd_ft, "invalid_depth", "level_tvd_ft", "ft", minimum=0)
        if type(self.depth_datum) is not str or not self.depth_datum.strip():
            raise _rejection("invalid_datum", "depth_datum",
                             "depth_datum must name the reference of every depth, "
                             "for example 'wellhead'")
        _number(self.atmospheric_pressure_psia, "invalid_atmosphere", "atmospheric_pressure_psia",
                "psia", above=0)
        _casing_psia(self)
        if self.tubing_pressure_psi is not None or self.tubing_pressure_basis is not None:
            _tubing_psia(self)


def _casing_psia(level: FluidLevel) -> float:
    return _absolute(level.casing_pressure_psi, level.casing_pressure_basis,
                     float(level.atmospheric_pressure_psia), "invalid_casing_pressure",
                     "casing_pressure")


def _tubing_psia(level: FluidLevel) -> float:
    return _absolute(level.tubing_pressure_psi, level.tubing_pressure_basis,
                     float(level.atmospheric_pressure_psia), "invalid_tubing_pressure",
                     "tubing_pressure")


def _level(value, field: str) -> FluidLevel:
    if type(value) is not FluidLevel:
        raise _rejection("invalid_level", field,
                         f"{field} must be a FluidLevel, got a {type(value).__name__}")
    return value


@dataclass(frozen=True)
class AnnulusGas:
    """The gas between the wellhead and the liquid, at rest, with its temperature.

    ``gas_specific_gravity`` is relative to air, from 0.55 to 1.68. Temperature is a straight line
    from ``surface_temperature_f`` at depth 0 to ``deep_temperature_f`` at
    ``deep_temperature_tvd_ft``, a true vertical depth below the datum of the levels. That depth
    must reach the liquid, or the depth asked for if it is above: nothing is extrapolated.

    Those four are required. The gas is taken as hydrocarbon gas: CO2, H2S and N2 are not corrected.

    ``co2_h2s_n2_mole_fraction`` is the sum of the three. It changes no number: a lean gas that
    declares at most 0.02 is accepted at high pressure, where a gas with an unknown amount is
    refused. ``annulus_pressure`` gives both ranges. The value is trusted. The function cannot check
    it, and one that is too low opens the lean range with no warning. Methane with 16 % nitrogen
    declared as 0.02 reads 15 % high, 68 psi at the bottom of 10,000 ft at 1,500 psig and 65 degF.
    Leave it out unless a gas analysis gives it.

    The lean range is for hydrocarbon gas. One rich in hydrogen can read about 13 % high there, also
    with no warning.
    """

    gas_specific_gravity: float
    surface_temperature_f: float
    deep_temperature_f: float
    deep_temperature_tvd_ft: float
    co2_h2s_n2_mole_fraction: float | None = None

    def __post_init__(self):
        _number(self.gas_specific_gravity, "invalid_gas_gravity", "gas_specific_gravity",
                "air = 1", minimum=0.55, maximum=1.68)
        for field in ("surface_temperature_f", "deep_temperature_f"):
            _number(getattr(self, field), "invalid_temperature", field, "degF",
                    above=-FAHRENHEIT_ZERO_R)
        _number(self.deep_temperature_tvd_ft, "invalid_depth", "deep_temperature_tvd_ft", "ft",
                above=0)
        if self.co2_h2s_n2_mole_fraction is not None:
            _number(self.co2_h2s_n2_mole_fraction, "invalid_fraction", "co2_h2s_n2_mole_fraction",
                    "fraction", minimum=0, maximum=1)


def _gas(value) -> GasColumn:
    """The gas column, with both declared temperatures inside the range of Z."""
    if type(value) is not AnnulusGas:
        raise _rejection("invalid_gas", "gas",
                         f"gas must be an AnnulusGas, got a {type(value).__name__}")
    column = gas_column(float(value.gas_specific_gravity), float(value.surface_temperature_f),
                        float(value.deep_temperature_f), float(value.deep_temperature_tvd_ft),
                        value.co2_h2s_n2_mole_fraction)
    lowest, highest = (reduced * column.pseudocritical_r - FAHRENHEIT_ZERO_R
                       for reduced in REDUCED_TEMPERATURES)
    for field in ("surface_temperature_f", "deep_temperature_f"):
        _number(getattr(value, field), "gas_outside_range", field, "degF", minimum=lowest,
                maximum=highest)
    return column


def _gas_bottom(level: FluidLevel, value: AnnulusGas, column: GasColumn,
                depth_ft: float) -> tuple[float, float, bool]:
    """Pressure and gradient of the gas at ``depth_ft``, in psia and psi/ft, and if it may condense."""
    if depth_ft > value.deep_temperature_tvd_ft:
        raise _rejection("gas_temperature_not_covered", "deep_temperature_tvd_ft",
                         f"the gas reaches {depth_ft} ft: declare a temperature at or below it",
                         value=float(value.deep_temperature_tvd_ft), unit="ft", limit=depth_ft)
    try:
        return column.bottom(_casing_psia(level), depth_ft)
    except GasTooDense as dense:
        if column.lean:
            tier, unit = "lean_gas", "psia"
            message = (f"the gas reaches {dense.value:.0f} psia at {dense.depth_ft:.0f} ft, above "
                       f"the limit of the lean gas range, {dense.limit:.0f} psia")
        else:
            tier, unit = "any_gas", "psi/ft"
            message = (f"the gas weighs {dense.value:.4f} psi/ft at {dense.depth_ft:.0f} ft, above "
                       f"the limit for any gas, {dense.limit} psi/ft. The lean gas range goes "
                       f"higher: gravity up to {LEAN_GRAVITY}, co2_h2s_n2_mole_fraction declared "
                       f"and up to {LEAN_IMPURITIES}, and no temperature below "
                       f"{LEAN_COLDEST_F:g} degF")
        raise _rejection("gas_outside_range", "casing_pressure_psi", message, value=dense.value,
                         unit=unit, limit=dense.limit, tier=tier) from None


def _depths(level: FluidLevel, depth_tvd_ft, intake_tvd_ft, below) -> tuple[float, float, float]:
    depth = _number(depth_tvd_ft, "invalid_depth", "depth_tvd_ft", "ft", minimum=0)
    intake = _number(intake_tvd_ft, "invalid_depth", "intake_tvd_ft", "ft", above=0)
    if depth > level.level_tvd_ft > intake:
        raise _rejection("level_below_intake", "level_tvd_ft",
                         f"the fluid level at {level.level_tvd_ft} ft is below the intake at "
                         f"{intake} ft: check the survey or the intake depth",
                         value=float(level.level_tvd_ft), unit="ft", limit=intake)
    if below is not None:
        below = _number(below, "invalid_gradient", "gradient_below_intake_psi_per_ft", "psi/ft",
                        above=0)
    if depth <= intake or depth <= level.level_tvd_ft:
        return depth, intake, 0.0
    if below is None:
        raise _rejection("gradient_below_intake_required", "gradient_below_intake_psi_per_ft",
                         f"depth_tvd_ft = {depth} ft is below the intake at {intake} ft, where "
                         "the column is not the annular oil: declare its gradient",
                         unit="psi/ft")
    return depth, intake, (depth - intake) * below


# Where the dry sweet column was compared with an equation of state: specs/static-gas-column.md.
_STATIC_GRAVITY = (0.553, 0.81)
_STATIC_SURFACE_PSIA = 5000.0
_STATIC_TEMPERATURE_F = (60.0, 300.0)
_STATIC_DEPTH_FT = 12000.0


@dataclass(frozen=True)
class StaticGasColumn:
    """Pressure under a column of dry sweet gas at rest."""

    surface_pressure_psia: float
    bottom_pressure_psia: float
    gas_column_psi: float
    depth_tvd_ft: float
    surface_temperature_degf: float
    bottom_temperature_degf: float
    gas_specific_gravity: float
    diagnostics: tuple[str, ...]


def static_gas_column(*, surface_pressure_psia: float, gas_specific_gravity: float,
                      surface_temperature_degf: float, bottom_temperature_degf: float,
                      depth_tvd_ft: float) -> StaticGasColumn:
    """Bottom pressure of a shut-in gas well or of dry gas in an annulus, at any casing pressure.

    Dry sweet gas only (no CO2, H2S or N2 to speak of), at rest, temperature linear in vertical
    depth, no liquid anywhere in the column. Integrates the real gas weight with Sutton's
    pseudocriticals and Kareem's Z. Gravity 0.553-0.81, surface pressure up to 5000 psia,
    60-300 degF, to 12000 ft. On a grid of states compared with an equation of state the largest
    error of the bottom pressure was 0.5 % up to gravity 0.6, 2.1 % at 0.69 and 2.9 % at 0.81
    without ``may_condense``, and with it 2.8 % at 0.69 and 7.5 % at 0.81 (low). With liquid in the annulus use
    :func:`annulus_pressure`. ``may_condense`` in ``diagnostics`` means liquid may drop out, which
    makes the column heavier than computed.
    """
    pressure = _number(surface_pressure_psia, "invalid_pressure", "surface_pressure_psia", "psia",
                       above=0, maximum=_STATIC_SURFACE_PSIA)
    gravity = _number(gas_specific_gravity, "invalid_gas", "gas_specific_gravity", "",
                      minimum=_STATIC_GRAVITY[0], maximum=_STATIC_GRAVITY[1])
    surface, deep = (_number(value, "invalid_temperature", name, "degF",
                             minimum=_STATIC_TEMPERATURE_F[0], maximum=_STATIC_TEMPERATURE_F[1])
                     for value, name in ((surface_temperature_degf, "surface_temperature_degf"),
                                         (bottom_temperature_degf, "bottom_temperature_degf")))
    depth = _number(depth_tvd_ft, "invalid_depth", "depth_tvd_ft", "ft", above=0,
                    maximum=_STATIC_DEPTH_FT)
    column = gas_column(gravity, surface, deep, depth)
    low, high = REDUCED_TEMPERATURES
    for value, name in ((surface, "surface_temperature_degf"), (deep, "bottom_temperature_degf")):
        if not low <= (value + FAHRENHEIT_ZERO_R) / column.pseudocritical_r <= high:
            raise _rejection("invalid_temperature", name,
                             f"{value:g} degF is outside the reduced temperature {low:g} to "
                             f"{high:g} of the Z correlation for gravity {gravity:g}",
                             value=value, unit="degF")
    bottom, condenses = column.static_bottom(pressure, depth)
    if not isfinite(bottom):
        raise _rejection("invalid_pressure", "surface_pressure_psia",
                         "the column passes reduced pressure 15, the end of the Z correlation",
                         value=pressure, unit="psia")
    return StaticGasColumn(pressure, bottom, bottom - pressure, depth, surface, deep, gravity,
                           ("may_condense",) if condenses else ())


@dataclass(frozen=True)
class AnnulusPressure:
    """Pressure at ``depth_tvd_ft`` and its parts.

    ``gas_column_psi`` is the weight of the gas from the wellhead to the liquid, or to the depth
    asked for if it is above.

    ``gas_free_pressure_psia`` is the same sum with no gas in the oil column above the intake, so
    the effect of the declared fraction is visible. ``psi_per_ft_of_level`` is the change of
    ``pressure_psia`` for one foot of additional level depth: multiply it by the level error.

    ``diagnostics`` may hold two codes, and neither changes a number.

    - ``gas_may_condense``: a usual casing gas of this gravity would be below its dew point somewhere
      in the column. The number is that of the gas without condensation.
    - ``level_below_intake``: the fluid level is deeper than the pump intake, so there is no oil over
      the pump. A pumping well rarely stands like that. It often means that a measured depth was given
      as a vertical one, for the level or for the intake, or metres for one of them.
    """

    date: date
    depth_datum: str
    depth_tvd_ft: float
    casing_pressure_psia: float
    tubing_pressure_psia: float | None
    gas_column_psi: float
    oil_column_psi: float
    below_intake_psi: float
    effective_oil_fraction: float
    pressure_psia: float
    gas_free_pressure_psia: float
    psi_per_ft_of_level: float
    diagnostics: tuple[str, ...]


def annulus_pressure(level: FluidLevel, *, gas: AnnulusGas, depth_tvd_ft: float,
                     intake_tvd_ft: float, oil_gradient_psi_per_ft: float,
                     effective_oil_fraction: float,
                     gradient_below_intake_psi_per_ft: float | None = None) -> AnnulusPressure:
    """Casing pressure, plus gas column, plus the liquid column down to ``depth_tvd_ft``.

    The gas column integrates the weight of a real gas at rest over depth, with Sutton's
    pseudocriticals and the Z of Kareem and others, as ``fluids.gas_from_gravity``. Below a reduced
    pressure of 0.2, about 130 psia, Z is a straight line in pressure to 1 at zero pressure.
    ``gas`` is required: with the gravity in doubt, compute both ends of its range.

    Two ranges were compared with an equation of state, and a gas outside both is refused with
    ``gas_outside_range``. Any gas is accepted while it weighs at most 0.010 psi/ft all along the
    column: about 445 psia for gravity 0.61 and 250 for 1.04, from 80 degF at the surface with 1.5
    degF per 100 ft over 3,000 ft. The column was within 6 % for usual casing gases and 10 % for any
    gas tried, pure CO2, H2S, N2 and propane included, at most 1 psi for each 1000 ft. A lean gas is
    accepted up to a reduced pressure of 15, about 10,100 psia, and was within 5 %. It has a gravity
    up to 0.62, at most 0.02 of CO2, H2S and N2 together, declared in ``gas``, and no temperature
    below 65 degF.

    A level at or below ``depth_tvd_ft`` gives casing pressure and gas column only. If it is also
    below the intake, ``diagnostics`` holds ``level_below_intake``: check that both depths are vertical.

    Above the intake the liquid of a stabilized annulus is oil: pass its gas-free gradient and
    ``effective_oil_fraction``, the gradient of the gaseous column over that gradient (SPE 14254,
    Eqs. 2 and 5). Pass 1 only when no gas rises through the annulus. The fraction has no default
    and the library does not estimate it: read it from your correlation or measure it with
    ``annulus_pressure_two_levels``. Below the intake, declare the gradient of the produced mix.

    The answer is as good as the level and the fraction. A level error of 30 ft, usual for an
    acoustic shot, and 0.1 of fraction over 1000 ft of oil are about 6 and 38 psi. Foam, an unstable
    well, or water standing above the intake are not detected: see specs/well-inflow.md.
    """
    _level(level, "level")
    depth, intake, below_psi = _depths(level, depth_tvd_ft, intake_tvd_ft,
                                       gradient_below_intake_psi_per_ft)
    gradient = _number(oil_gradient_psi_per_ft, "invalid_gradient", "oil_gradient_psi_per_ft",
                       "psi/ft", above=0)
    fraction = _number(effective_oil_fraction, "invalid_oil_fraction", "effective_oil_fraction",
                       "fraction", above=0, maximum=1)
    column = _gas(gas)
    casing = _casing_psia(level)
    liquid_top = float(level.level_tvd_ft)
    interface, gas_gradient, condenses = _gas_bottom(level, gas, column, min(depth, liquid_top))
    gas_psi = interface - casing
    oil_length = max(min(depth, intake) - liquid_top, 0.0)
    oil = fraction * gradient * oil_length
    pressure = interface + oil + below_psi
    slope = (gas_gradient - fraction * gradient) if depth > liquid_top else 0.0
    return AnnulusPressure(
        date=level.date, depth_datum=level.depth_datum, depth_tvd_ft=depth,
        casing_pressure_psia=casing,
        tubing_pressure_psia=(None if level.tubing_pressure_psi is None else _tubing_psia(level)),
        gas_column_psi=gas_psi, oil_column_psi=oil, below_intake_psi=below_psi,
        effective_oil_fraction=fraction, pressure_psia=pressure,
        gas_free_pressure_psia=interface + gradient * oil_length + below_psi,
        psi_per_ft_of_level=slope,
        diagnostics=(("gas_may_condense",) if condenses else ())
        + (("level_below_intake",) if liquid_top > intake else ()))


@dataclass(frozen=True)
class TwoLevelPressure:
    """Pressure from two stabilized levels: the gas/liquid interfaces and the line through them.

    The two ``psi_per_ft`` values are the change of ``pressure_psia`` for one foot of additional
    depth of each level. They grow as the two levels get closer: multiply each by its level error.
    ``diagnostics`` may hold ``gas_may_condense``, as in ``AnnulusPressure``, for either survey. A level
    below the intake is refused here.
    """

    depth_datum: str
    depth_tvd_ft: float
    first_interface_psia: float
    second_interface_psia: float
    gradient_psi_per_ft: float
    below_intake_psi: float
    pressure_psia: float
    psi_per_ft_of_first_level: float
    psi_per_ft_of_second_level: float
    diagnostics: tuple[str, ...]


def annulus_pressure_two_levels(
        first: FluidLevel, second: FluidLevel, *, gas: AnnulusGas, depth_tvd_ft: float,
        intake_tvd_ft: float,
        gradient_below_intake_psi_per_ft: float | None = None) -> TwoLevelPressure:
    """Walker's two-level method: measure the gradient of the gaseous column (SPE 14254, Eqs. 1, 6).

    ``second`` is taken after casing pressure has pushed the level deeper and the well has
    stabilized again at the same production rates, which can take more than a day. The function
    cannot check that stabilization. It extends the straight line from the second interface to
    the intake or to ``depth_tvd_ft``, whichever is shallower. ``gas`` fills the annulus above both
    levels, with the column and range of ``annulus_pressure``.
    """
    _level(first, "first")
    _level(second, "second")
    for field in ("depth_datum", "atmospheric_pressure_psia"):
        if getattr(first, field) != getattr(second, field):
            raise _rejection("inconsistent_levels", field,
                             f"the two levels must share {field}")
    if not second.level_tvd_ft > first.level_tvd_ft:
        raise _rejection("inconsistent_levels", "level_tvd_ft",
                         "the second level must be deeper than the first",
                         value=float(second.level_tvd_ft), unit="ft",
                         limit=float(first.level_tvd_ft))
    depth, intake, below_psi = _depths(second, depth_tvd_ft, intake_tvd_ft,
                                       gradient_below_intake_psi_per_ft)
    if second.level_tvd_ft > intake:
        raise _rejection("level_below_intake", "level_tvd_ft",
                         "the two-level method needs liquid above the intake at both levels",
                         value=float(second.level_tvd_ft), unit="ft", limit=intake)
    if depth < second.level_tvd_ft:
        raise _rejection("depth_above_level", "depth_tvd_ft",
                         "depth_tvd_ft is above the second liquid level: use annulus_pressure "
                         "with one survey for a depth in the gas column", value=depth, unit="ft",
                         limit=float(second.level_tvd_ft))
    column = _gas(gas)
    interfaces, gas_slopes, condense = zip(*(
        _gas_bottom(level, gas, column, float(level.level_tvd_ft)) for level in (first, second)))
    gradient = (interfaces[1] - interfaces[0]) / (second.level_tvd_ft - first.level_tvd_ft)
    if not gradient > 0:
        raise _rejection("inconsistent_levels", "casing_pressure_psi",
                         "the interface pressure must rise with level depth; got a gradient of "
                         f"{gradient!r} psi/ft", value=gradient, unit="psi/ft", limit=0.0)
    reached = min(depth, intake)
    spacing = second.level_tvd_ft - first.level_tvd_ft
    pressure = interfaces[1] + gradient * (reached - second.level_tvd_ft) + below_psi
    return TwoLevelPressure(
        depth_datum=second.depth_datum, depth_tvd_ft=depth, first_interface_psia=interfaces[0],
        second_interface_psia=interfaces[1], gradient_psi_per_ft=gradient,
        below_intake_psi=below_psi, pressure_psia=pressure,
        psi_per_ft_of_first_level=(
            (gradient - gas_slopes[0]) * (reached - second.level_tvd_ft) / spacing),
        psi_per_ft_of_second_level=(
            (gas_slopes[1] - gradient) * (reached - first.level_tvd_ft) / spacing),
        diagnostics=("gas_may_condense",) if any(condense) else ())


@dataclass(frozen=True)
class WellTest:
    """One stabilized production test: surface liquid rate (oil plus water) and flowing pressure."""

    date: date
    liquid_rate_stb_day: float
    water_cut: float
    bottomhole_pressure_psia: float

    def __post_init__(self):
        _date(self.date, "date")
        _number(self.liquid_rate_stb_day, "invalid_rate", "liquid_rate_stb_day", "STB/d",
                above=0)
        _number(self.water_cut, "invalid_water_cut", "water_cut", "fraction", minimum=0,
                maximum=1)
        _number(self.bottomhole_pressure_psia, "invalid_pressure", "bottomhole_pressure_psia",
                "psia", minimum=0)


@dataclass(frozen=True)
class FittedTest:
    """One test against the fitted curve."""

    date: date
    productivity_index_stb_day_per_psi: float
    fitted_liquid_rate_stb_day: float


@dataclass(frozen=True)
class Inflow:
    """A calibrated oil inflow curve, in surface liquid volumes.

    The ``low`` and ``high`` values come from shifting every test and the reservoir pressure to
    the ends of the declared uncertainties. They cover only those pressure and rate errors: not
    the bubblepoint, the choice of curve or disagreement between tests, which ``tests`` shows.
    They are not a confidence interval. ``water_cut`` is that of the latest test.

    ``diagnostics`` names reasons to doubt the answer: ``single_test``, one test with nothing to
    check it against; ``no_declared_uncertainty``, all three uncertainties are zero, so the
    low, middle and high values are equal because no error was declared, not because the rate
    is known; ``tests_disagree``, no single index lies inside every test's range for the declared
    errors; ``water_cut_above_97_percent``, a test above that water cut with a bubblepoint above
    0, where no source supports the curve for total liquid. An empty tuple does not say that the
    tests are good.
    """

    reservoir_pressure_psia: float
    bubblepoint_pressure_psia: float
    productivity_index_stb_day_per_psi: float
    productivity_index_low_stb_day_per_psi: float
    productivity_index_high_stb_day_per_psi: float
    max_liquid_rate_stb_day: float
    max_liquid_rate_low_stb_day: float
    max_liquid_rate_high_stb_day: float
    water_cut: float
    tests: tuple[FittedTest, ...]
    diagnostics: tuple[str, ...]


def calibrate_inflow(tests: tuple[WellTest, ...], *, reservoir_pressure_psia: float,
                     bubblepoint_pressure_psia: float,
                     reservoir_pressure_uncertainty_psi: float | None = None,
                     bottomhole_pressure_uncertainty_psi: float | None = None,
                     rate_uncertainty_fraction: float | None = None) -> Inflow:
    """Productivity index and maximum rate from one or more tests at one reservoir pressure.

    Straight line above the bubblepoint, Vogel below, joined at the bubblepoint. A reservoir
    pressure at or below the bubblepoint gives Vogel's curve; a bubblepoint of 0 gives the
    straight line. Several tests give the least squares index.

    Vogel (1968) fitted the curve to simulations of 21 solution-gas drive conditions: bubblepoints
    of 2130 and 3000 psi and oil of about 0.5 to 3 cP at the bubblepoint. He expects errors up to
    about 20 % in the maximum rate, more with viscous oil or a damaged well, and excludes other
    drives. He also says that it is not valid when water flows with oil and gas. Water is included
    here by applying the curve to the total liquid at the tested water cut, a later extension that
    its sources report up to a water cut of 97 %: a test above it adds a code to ``diagnostics``.
    The water cut is not predicted at other pressures.

    Give the three uncertainties or none of them. Without them the answer is the plain calculation: no range is given, the
    low, middle and high values are equal and ``diagnostics`` holds ``no_declared_uncertainty``.

    A test whose drawdown does not exceed the two pressure uncertainties together is rejected: it
    places no upper bound on the rate.

    Every test passed is used. A test has no mark of being representative: leave out those you do
    not trust. A test that is wrong but alone, or wrong within the declared errors, is not
    detected. The bubblepoint is used as declared and compared with no fluid correlation.
    """
    rows = tuple(_iterable(tests, "tests", code="invalid_test"))
    if not rows or any(type(row) is not WellTest for row in rows):
        raise _rejection("invalid_test", "tests", "tests must hold at least one WellTest")
    reservoir = _number(reservoir_pressure_psia, "invalid_pressure", "reservoir_pressure_psia",
                        "psia", above=0)
    bubblepoint = _number(bubblepoint_pressure_psia, "invalid_pressure",
                          "bubblepoint_pressure_psia", "psia", minimum=0)
    uncertainties = (reservoir_pressure_uncertainty_psi, bottomhole_pressure_uncertainty_psi,
                     rate_uncertainty_fraction)
    if uncertainties == (None, None, None):
        reservoir_pressure_uncertainty_psi = bottomhole_pressure_uncertainty_psi = 0.0
        rate_uncertainty_fraction = 0.0
    reservoir_error = _number(reservoir_pressure_uncertainty_psi, "invalid_uncertainty",
                              "reservoir_pressure_uncertainty_psi", "psi", minimum=0)
    pressure_error = _number(bottomhole_pressure_uncertainty_psi, "invalid_uncertainty",
                             "bottomhole_pressure_uncertainty_psi", "psi", minimum=0)
    rate_error = _number(rate_uncertainty_fraction, "invalid_uncertainty",
                         "rate_uncertainty_fraction", "fraction", minimum=0)
    if rate_error >= 1:
        raise _rejection("invalid_uncertainty", "rate_uncertainty_fraction",
                         "rate_uncertainty_fraction must be below 1", value=rate_error,
                         unit="fraction", limit=1.0)
    for row in rows:
        drawdown = reservoir - row.bottomhole_pressure_psia
        limit = reservoir_error + pressure_error
        if not drawdown > limit:
            raise _rejection(
                "unconstrained_test", "bottomhole_pressure_psia",
                f"the test of {row.date} has a drawdown of {drawdown:g} psi, not above the "
                f"pressure uncertainty of {limit:g} psi: it does not bound the inflow",
                value=drawdown, unit="psi", limit=limit)
    rates = tuple(float(row.liquid_rate_stb_day) for row in rows)

    def solve(pressure_shift: float, reservoir_shift: float, rate_factor: float):
        static = reservoir + reservoir_shift
        shapes = tuple(drawdown_shape_psi(
            static, bubblepoint, max(row.bottomhole_pressure_psia + pressure_shift, 0.0))
            for row in rows)
        index = fit_index(tuple(rate * rate_factor for rate in rates), shapes)
        return index, index * drawdown_shape_psi(static, bubblepoint, 0.0), shapes

    index, maximum, shapes = solve(0.0, 0.0, 1.0)
    low_index, low_maximum, low_shapes = solve(-pressure_error, reservoir_error, 1.0 - rate_error)
    high_index, high_maximum, high_shapes = solve(pressure_error, -reservoir_error,
                                                  1.0 + rate_error)
    if not all(isfinite(value) for value in (low_index, high_index, high_maximum)):
        raise _rejection("numeric_range", "tests", "the inflow is not representable as floats")
    latest = max(rows, key=lambda row: row.date)
    if any(row.date == latest.date and row.water_cut != latest.water_cut for row in rows):
        raise _rejection("ambiguous_water_cut", "water_cut",
                         f"tests dated {latest.date} report different water cuts")
    # Wellkit's rule: the tests disagree when their one-test index ranges share no value. Each
    # test takes its own end of the reservoir pressure error, so the rule flags less, not more.
    floor = max(rate * (1.0 - rate_error) / shape for rate, shape in zip(rates, low_shapes))
    ceiling = min(rate * (1.0 + rate_error) / shape for rate, shape in zip(rates, high_shapes))
    diagnostics = tuple(code for code, applies in (
        ("single_test", len(rows) == 1),
        ("no_declared_uncertainty", reservoir_error == pressure_error == rate_error == 0),
        ("tests_disagree", floor > ceiling and not isclose(floor, ceiling)),
        ("water_cut_above_97_percent",
         bubblepoint > 0 and any(row.water_cut > _WATER_CUT_REPORTED for row in rows)),
    ) if applies)
    return Inflow(
        reservoir_pressure_psia=reservoir, bubblepoint_pressure_psia=bubblepoint,
        productivity_index_stb_day_per_psi=index,
        productivity_index_low_stb_day_per_psi=low_index,
        productivity_index_high_stb_day_per_psi=high_index,
        max_liquid_rate_stb_day=maximum, max_liquid_rate_low_stb_day=low_maximum,
        max_liquid_rate_high_stb_day=high_maximum, water_cut=float(latest.water_cut),
        tests=tuple(FittedTest(date=row.date,
                            productivity_index_stb_day_per_psi=row.liquid_rate_stb_day / shape,
                            fitted_liquid_rate_stb_day=index * shape)
                    for row, shape in zip(rows, shapes)),
        diagnostics=diagnostics)


@dataclass(frozen=True)
class InflowRate:
    """Surface rates at one flowing bottomhole pressure, at the water cut of the latest test."""

    bottomhole_pressure_psia: float
    liquid_rate_stb_day: float
    oil_rate_stb_day: float
    water_rate_stb_day: float


def inflow_rate(inflow: Inflow, *, bottomhole_pressure_psia: float) -> InflowRate:
    """Rate of a calibrated curve at a flowing pressure from 0 up to the reservoir pressure.

    It is the reservoir's inflow. It does not say what a pump delivers.
    """
    if type(inflow) is not Inflow:
        raise _rejection("invalid_inflow", "inflow",
                         f"inflow must be an Inflow, got a {type(inflow).__name__}")
    # A record restored from JSON or built by hand did not pass through calibrate_inflow.
    for field, unit, bounds in (
            ("reservoir_pressure_psia", "psia", {"above": 0}),
            ("bubblepoint_pressure_psia", "psia", {"minimum": 0}),
            ("productivity_index_stb_day_per_psi", "STB/d/psi", {"above": 0}),
            ("water_cut", "fraction", {"minimum": 0, "maximum": 1})):
        _number(getattr(inflow, field), "invalid_inflow", field, unit, **bounds)
    pressure = _number(bottomhole_pressure_psia, "invalid_pressure", "bottomhole_pressure_psia",
                       "psia", minimum=0, maximum=inflow.reservoir_pressure_psia)
    liquid = inflow.productivity_index_stb_day_per_psi * drawdown_shape_psi(
        inflow.reservoir_pressure_psia, inflow.bubblepoint_pressure_psia, pressure)
    return InflowRate(bottomhole_pressure_psia=pressure, liquid_rate_stb_day=liquid,
                      oil_rate_stb_day=liquid * (1.0 - inflow.water_cut),
                      water_rate_stb_day=liquid * inflow.water_cut)


_public(__name__)
