"""Flow up the production tubing in field units, and where it meets the inflow of the well.

``tubing_pressure`` integrates the pressure from the wellhead down to the end of the tubing for
liquid. ``operating_points`` crosses the inflow of ``wellkit.well`` with an outflow curve, with or
without a pump. ``gas_tubing_pressure``, experimental, takes liquid with free gas. You declare every
fluid property, including the viscosity of an emulsion and the temperature along the well. Nothing
here designs a lift system or recommends a change.
"""
from bisect import bisect_right
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from itertools import product
from math import ceil, exp, inf, isfinite, log
from typing import Literal

from ._kernels.tubing import (FT3_PER_BBL, LAMINAR_LIMIT, TURBULENT_LIMIT, Gradient,
                              beggs_brill_gradient, bisect, concave_top,
                              inflow_pressure_psia, liquid_gradient, velocity_ft_per_s)
from ._kernels.well import drawdown_shape_psi
from ._validation import _iterable
from ._warnings import _warn_on_experimental_exports
from .well import Inflow, WellTest, _number, _rejection, calibrate_inflow

__stability__ = "stable"

__all__ = [
    "Station", "TubingSection", "FluidPoint", "ProfilePoint", "TubingPressure", "tubing_pressure",
    "OutflowPoint", "PumpPoint", "inflow_corners",
    "Crossing", "OperatingRange", "OperatingPoints", "operating_points",
    "GasFluidPoint", "GasProfilePoint", "GasTubingPressure", "gas_tubing_pressure",
]

_FIRST_STEP_FT = 200.0
_HALVINGS = 10
# A switch of equations is located to this share of the step, at most this many times in one step.
_SWITCH_SHARE = 1e-9
_SWITCHES = 20
# The largest step tolerance, and so the largest that a crossing may take from it.
_TOLERANCE_PSI = 1.0


def _records(values, kind: type, field: str, code: str, minimum: int) -> tuple:
    rows = tuple(_iterable(values, field, code=code))
    if len(rows) < minimum or any(type(row) is not kind for row in rows):
        raise _rejection(code, field, f"{field} must hold at least {minimum} {kind.__name__}")
    return rows


@dataclass(frozen=True)
class Station:
    """A point of the well: length along the hole, true vertical depth and flowing temperature.

    Both depths are below the wellhead. Between stations all three vary linearly.
    """

    md_ft: float
    tvd_ft: float
    temperature_degf: float

    def __post_init__(self):
        _number(self.md_ft, "invalid_station", "md_ft", "ft", minimum=0)
        _number(self.tvd_ft, "invalid_station", "tvd_ft", "ft", minimum=0)
        _number(self.temperature_degf, "invalid_station", "temperature_degf", "degF",
                above=-459.67)


@dataclass(frozen=True)
class TubingSection:
    """Tubing of one size from the section above down to ``bottom_md_ft``.

    ``roughness_in`` is the absolute roughness. ``rod_diameter_in`` is the body of a rod string,
    taken as centred; couplings, centralizers and rods lying on the wall are not included.
    """

    bottom_md_ft: float
    inner_diameter_in: float
    roughness_in: float
    rod_diameter_in: float = 0.0

    def __post_init__(self):
        _number(self.bottom_md_ft, "invalid_section", "bottom_md_ft", "ft", above=0)
        inner = _number(self.inner_diameter_in, "invalid_section", "inner_diameter_in", "in",
                        above=0)
        _number(self.roughness_in, "invalid_section", "roughness_in", "in", minimum=0,
                maximum=0.05 * inner)
        _number(self.rod_diameter_in, "invalid_section", "rod_diameter_in", "in", minimum=0,
                maximum=0.99 * inner)


def _check_liquid(point) -> None:
    _number(point.temperature_degf, "invalid_fluid", "temperature_degf", "degF", above=-459.67)
    for name, unit in (("pressure_psia", "psia"),
                       ("liquid_volume_factor_bbl_per_stb", "bbl/STB"),
                       ("liquid_density_lb_per_ft3", "lb/ft3"),
                       ("liquid_viscosity_cp", "cP")):
        _number(getattr(point, name), "invalid_fluid", name, unit, above=0)


@dataclass(frozen=True)
class FluidPoint:
    """The flowing fluid at one temperature and pressure, per stock-tank barrel of liquid.

    ``liquid`` is everything that flows as one liquid: oil with its dissolved gas, diluent and
    water. ``liquid_viscosity_cp`` is that of the mixture as it flows. For an emulsion supply
    the emulsion viscosity: the library does not estimate it from the water cut. Free gas has no
    place here: below the bubblepoint the liquid alone is not the well.
    """

    temperature_degf: float
    pressure_psia: float
    liquid_volume_factor_bbl_per_stb: float
    liquid_density_lb_per_ft3: float
    liquid_viscosity_cp: float

    def __post_init__(self):
        _check_liquid(self)
@dataclass(frozen=True)
class ProfilePoint:
    """State of the liquid at one depth."""

    md_ft: float
    tvd_ft: float
    temperature_degf: float
    pressure_psia: float
    reynolds: float


@dataclass(frozen=True)
class TubingPressure:
    """Pressure at the end of the tubing and what makes it up.

    ``bottom_pressure_psia`` takes turbulent friction where the Reynolds number is between 2100
    and 4000, and ``bottom_pressure_low_psia`` takes laminar friction there: no equation is
    established in between. They are equal when no part of the tubing is in that zone, which
    ``transition_zone`` names in ``diagnostics``.
    ``step_error_psi`` is the larger change of the last two halvings of the step, down to
    ``step_ft``; steps end where the equations change, and specs/tubing-flow.md gives how it
    compares with the true error of the integration.
    """

    liquid_rate_stb_day: float
    wellhead_pressure_psia: float
    bottom_pressure_psia: float
    bottom_pressure_low_psia: float
    gravity_psi: float
    friction_psi: float
    step_ft: float
    step_error_psi: float
    profile: tuple[ProfilePoint, ...]
    diagnostics: tuple[str, ...]


@dataclass(frozen=True)
class _Flow:
    volume_factor: float
    density: float
    viscosity: float
    cell: tuple[int, int]


class _FluidGrid:
    """Bilinear reading of a full temperature and pressure grid, never outside it.

    Viscosity is interpolated in its logarithm.
    """

    def __init__(self, points: tuple):
        self.temperatures = sorted({float(p.temperature_degf) for p in points})
        self.pressures = sorted({float(p.pressure_psia) for p in points})
        self.points = {(float(p.temperature_degf), float(p.pressure_psia)): p for p in points}
        size = len(self.temperatures) * len(self.pressures)
        if len(self.points) != len(points) or len(points) != size:
            raise _rejection("incomplete_fluid_grid", "fluid",
                             "fluid must hold one point for every pair of its temperatures "
                             f"and pressures: {size} for these, got {len(points)}",
                             value=len(points), limit=size)

    @staticmethod
    def _neighbours(axis: list[float], value: float, field: str, unit: str):
        if not axis[0] <= value <= axis[-1]:
            raise _rejection("fluid_outside_grid", field,
                             f"the well reaches {value:.6g} {unit}, outside the {axis[0]:g} to "
                             f"{axis[-1]:g} {unit} of fluid; the grid is not extrapolated",
                             value=value, unit=unit,
                             limit=axis[0] if value < axis[0] else axis[-1])
        above = next(i for i, node in enumerate(axis) if node >= value)
        if axis[above] == value:
            return ((axis[above], 1.0),)
        low, high = axis[above - 1], axis[above]
        weight = (value - low) / (high - low)
        return (low, 1.0 - weight), (high, weight)

    def _cells(self, temperature: float, pressure: float) -> list[tuple]:
        return [(self.points[t, p], a * b)
                for t, a in self._neighbours(self.temperatures, temperature,
                                             "temperature_degf", "degF")
                for p, b in self._neighbours(self.pressures, pressure, "pressure_psia", "psia")]

    def at(self, temperature: float, pressure: float) -> _Flow:
        cells = self._cells(temperature, pressure)
        return _Flow(
            volume_factor=sum(w * p.liquid_volume_factor_bbl_per_stb for p, w in cells),
            density=sum(w * p.liquid_density_lb_per_ft3 for p, w in cells),
            viscosity=exp(sum(w * log(p.liquid_viscosity_cp) for p, w in cells)),
            cell=(bisect_right(self.temperatures, temperature),
                  bisect_right(self.pressures, pressure)))


@dataclass(frozen=True)
class _Interval:
    """Pipe of one size and one inclination, with linear temperature and vertical depth."""

    top: Station
    bottom: Station
    section: TubingSection

    @property
    def length(self) -> float:
        return self.bottom.md_ft - self.top.md_ft

    @property
    def rise(self) -> float:
        return (self.bottom.tvd_ft - self.top.tvd_ft) / self.length

    def temperature(self, md: float) -> float:
        share = (md - self.top.md_ft) / self.length
        return self.top.temperature_degf + share * (
            self.bottom.temperature_degf - self.top.temperature_degf)


def _intervals(stations, sections) -> tuple[_Interval, ...]:
    path = _records(stations, Station, "stations", "invalid_station", 2)
    sizes = _records(sections, TubingSection, "sections", "invalid_section", 1)
    if path[0].md_ft != 0 or path[0].tvd_ft != 0:
        raise _rejection("invalid_station", "stations", "the first station must be the wellhead, "
                         "with md_ft and tvd_ft of 0", value=path[0].md_ft, unit="ft", limit=0.0)
    for above, below in zip(path, path[1:]):
        length, fall = below.md_ft - above.md_ft, below.tvd_ft - above.tvd_ft
        if length <= 0 or not 0 <= fall <= length * (1 + 1e-9):
            raise _rejection("invalid_station", "stations",
                             f"between {above.md_ft} and {below.md_ft} ft along the hole the true "
                             "vertical depth must grow by no less than 0 and no more than the "
                             "length; flow downhill is not covered", value=fall, unit="ft",
                             limit=max(length, 0.0))
    if any(a.bottom_md_ft >= b.bottom_md_ft for a, b in zip(sizes, sizes[1:])):
        raise _rejection("invalid_section", "sections", "sections must go down the well")
    if sizes[-1].bottom_md_ft != path[-1].md_ft:
        raise _rejection("invalid_section", "sections",
                         f"the last section ends at {sizes[-1].bottom_md_ft} ft and the last "
                         f"station is at {path[-1].md_ft} ft: they must be the same depth",
                         value=float(sizes[-1].bottom_md_ft), unit="ft",
                         limit=float(path[-1].md_ft))
    nodes = {float(s.md_ft): s for s in path}
    for size in sizes:
        md = float(size.bottom_md_ft)
        if md not in nodes:
            above, below = next((a, b) for a, b in zip(path, path[1:]) if a.md_ft < md < b.md_ft)
            share = (md - above.md_ft) / (below.md_ft - above.md_ft)
            nodes[md] = Station(md, above.tvd_ft + share * (below.tvd_ft - above.tvd_ft),
                                above.temperature_degf + share * (
                                    below.temperature_degf - above.temperature_degf))
    depths = sorted(nodes)
    return tuple(_Interval(nodes[a], nodes[b],
                           next(size for size in sizes if size.bottom_md_ft >= b))
                 for a, b in zip(depths, depths[1:]))


class _March:
    """One integration from the wellhead down with a given step and transition friction."""

    def __init__(self, intervals, grid: _FluidGrid, rate: float, wellhead: float):
        self.intervals, self.grid, self.rate = intervals, grid, rate
        self.wellhead = wellhead

    def gradient(self, interval: _Interval, md: float, pressure: float,
                 laminar_limit: float) -> tuple[Gradient, frozenset[str], tuple]:
        """The gradient, what to doubt in it, and the equations and fluid cell it used."""
        fluid = self.grid.at(interval.temperature(md), pressure)
        size = interval.section
        diameter, rod = size.inner_diameter_in / 12.0, size.rod_diameter_in / 12.0
        state = liquid_gradient(
            velocity_ft_per_s=velocity_ft_per_s(
                self.rate * fluid.volume_factor * FT3_PER_BBL, diameter, rod),
            density=fluid.density, viscosity_cp=fluid.viscosity, diameter_ft=diameter,
            rod_diameter_ft=rod, relative_roughness=size.roughness_in / size.inner_diameter_in,
            rise=min(1.0, interval.rise), laminar_limit=laminar_limit)
        if rod and state.reynolds > LAMINAR_LIMIT:
            raise _rejection("annulus_not_laminar", "rod_diameter_in",
                             f"the Reynolds number around the rods is {state.reynolds:.4g} at "
                             f"{md:.6g} ft; only laminar flow around rods is covered",
                             value=state.reynolds, limit=LAMINAR_LIMIT)
        return state, frozenset(), (fluid.cell, state.branch)

    def step(self, interval: _Interval, md: float, pressure: float, length: float, start,
             laminar_limit: float):
        """One midpoint step from ``start``, the gradient at its top."""
        middle = self.gradient(interval, md + 0.5 * length,
                               pressure + 0.5 * length * sum(start[0][:3]), laminar_limit)
        end_pressure = pressure + length * sum(middle[0][:3])
        end = self.gradient(interval, md + length, end_pressure, laminar_limit)
        return middle, end_pressure, end

    def step_to_switch(self, interval: _Interval, md: float, pressure: float, length: float,
                       start, laminar_limit: float):
        """The whole step, or the shortest one that ends past the first change of equations."""
        taken = self.step(interval, md, pressure, length, start, laminar_limit)
        if start[2] == taken[0][2] == taken[2][2]:
            return length, taken
        inside, past = 0.0, length
        while past - inside > _SWITCH_SHARE * length:
            trial = 0.5 * (inside + past)
            attempt = self.step(interval, md, pressure, trial, start, laminar_limit)
            if start[2] == attempt[0][2] == attempt[2][2]:
                inside = trial
            else:
                past, taken = trial, attempt
        return past, taken

    def run(self, step_ft: float, laminar_limit: float) -> "_Run":
        pressure = self.wellhead
        parts, gas_length, notes, profile = [0.0, 0.0, 0.0], 0.0, set(), []
        for interval in self.intervals:
            count = max(1, ceil(interval.length / step_ft))
            whole = interval.length / count
            top = interval.top.md_ft
            start = self.gradient(interval, top, pressure, laminar_limit)
            profile.append((interval.top, pressure, start[0]))
            for i in range(count):
                done, switches = 0.0, 0
                while done < whole:
                    left = whole - done
                    advance = self.step_to_switch if switches < _SWITCHES else self.whole_step
                    length, (middle, pressure, end) = advance(
                        interval, top + i * whole + done, pressure, left, start, laminar_limit)
                    for state, doubts, _ in (start, middle):
                        notes |= doubts
                        if LAMINAR_LIMIT < state.reynolds < TURBULENT_LIMIT:
                            notes.add("transition_zone")
                    if middle[0].pattern != "liquid":
                        gas_length += length
                    for part in range(3):
                        parts[part] += length * middle[0][part]
                    done = whole if length == left else done + length
                    start = end
                    switches += 1
        profile.append((self.intervals[-1].bottom, pressure, start[0]))
        return _Run(pressure, tuple(parts), gas_length, frozenset(notes), tuple(profile))

    def whole_step(self, interval: _Interval, md: float, pressure: float, length: float, start,
                   laminar_limit: float):
        return length, self.step(interval, md, pressure, length, start, laminar_limit)

    def converge(self, tolerance_psi: float, laminar_limit: float) -> tuple["_Run", float, float]:
        """Halve the step until two halvings in a row change the answer by the tolerance or less."""
        step, run = _FIRST_STEP_FT, self.run(_FIRST_STEP_FT, laminar_limit)
        previous = inf
        for _ in range(_HALVINGS):
            step *= 0.5
            finer = self.run(step, laminar_limit)
            change = abs(finer.pressure - run.pressure)
            run = finer
            if max(change, previous) <= tolerance_psi:
                return run, step, max(change, previous)
            previous = change
        raise _rejection("step_not_converged", "step_tolerance_psi",
                         f"halving the step to {step:g} ft still changes the answer by "
                         f"{change:.3g} psi", value=change, unit="psi", limit=tolerance_psi)

    def solve(self, tolerance_psi: float) -> tuple["_Run", float, float, float]:
        """The run, its bottom pressure with laminar friction in the transition, step and error."""
        run, step, error = self.converge(tolerance_psi, LAMINAR_LIMIT)
        low = run.pressure
        if "transition_zone" in run.notes:
            smooth, _, low_error = self.converge(tolerance_psi, TURBULENT_LIMIT)
            low, error = smooth.pressure, max(error, low_error)
        if not isfinite(run.pressure):
            raise _rejection("numeric_range", "bottom_pressure_psia",
                             "the bottom pressure is not representable as a float")
        return run, low, step, error


@dataclass(frozen=True)
class _Run:
    pressure: float
    parts: tuple[float, ...]
    gas_length: float
    notes: frozenset[str]
    profile: tuple[tuple[Station, float, Gradient], ...]


def _place(station: Station, pressure: float) -> dict[str, float]:
    return {"md_ft": float(station.md_ft), "tvd_ft": float(station.tvd_ft),
            "temperature_degf": float(station.temperature_degf), "pressure_psia": pressure}


def _boundary(rate, wellhead, tolerance) -> tuple[float, float, float]:
    return (_number(rate, "invalid_rate", "liquid_rate_stb_day", "STB/d", above=0),
            _number(wellhead, "invalid_pressure", "wellhead_pressure_psia", "psia", above=0),
            _number(tolerance, "invalid_tolerance", "step_tolerance_psi", "psi", above=0,
                    maximum=_TOLERANCE_PSI))


def tubing_pressure(stations: Iterable[Station], sections: Iterable[TubingSection],
                    fluid: Iterable[FluidPoint], *, liquid_rate_stb_day: float,
                    wellhead_pressure_psia: float, step_tolerance_psi: float) -> TubingPressure:
    """Flowing pressure of liquid at the end of the tubing for one rate and wellhead pressure.

    ``fluid`` is a full grid of temperatures and pressures that covers the well. Friction is 64/Re
    up to a Reynolds number of 2100 and Colebrook above. Around a rod string only laminar flow is
    covered. The rate is steady, and heat exchange is not calculated.

    It is for a well without free gas, and cannot tell whether yours has any: compare the pressures
    of ``profile`` with the bubblepoint. Gas makes the column lighter and the flow faster.
    """
    intervals = _intervals(stations, sections)
    grid = _FluidGrid(_records(fluid, FluidPoint, "fluid", "invalid_fluid", 1))
    rate, wellhead, tolerance = _boundary(
        liquid_rate_stb_day, wellhead_pressure_psia, step_tolerance_psi)
    run, low, step, error = _March(intervals, grid, rate, wellhead).solve(tolerance)
    return TubingPressure(
        liquid_rate_stb_day=rate, wellhead_pressure_psia=wellhead,
        bottom_pressure_psia=run.pressure, bottom_pressure_low_psia=low,
        gravity_psi=run.parts[0], friction_psi=run.parts[1], step_ft=step, step_error_psi=error,
        profile=tuple(ProfilePoint(**_place(station, pressure), reynolds=state.reynolds)
                      for station, pressure, state in run.profile),
        diagnostics=tuple(sorted(run.notes)))


_END_NAMES = {
    "pressure_psia": ("pressure_low_psia", "pressure_high_psia"),
    "liquid_rate_stb_day": ("liquid_rate_low_stb_day", "liquid_rate_high_stb_day"),
}


def _check_ends(record, name: str, unit: str, code: str) -> None:
    """The nominal value and its optional ends, given together and in order."""
    value = _number(getattr(record, name), code, name, unit, minimum=0)
    low_name, high_name = _END_NAMES[name]
    low, high = getattr(record, low_name), getattr(record, high_name)
    if low is None and high is None:
        return
    if low is None or high is None:
        raise _rejection(code, low_name if low is None else high_name,
                         f"give both ends of {name} or neither", unit=unit)
    _number(low, code, low_name, unit, minimum=0, maximum=value)
    _number(high, code, high_name, unit, minimum=value)


@dataclass(frozen=True)
class OutflowPoint:
    """Pressure the tubing needs at its lower end to carry one rate, with its declared ends."""

    liquid_rate_stb_day: float
    pressure_psia: float
    pressure_low_psia: float | None = None
    pressure_high_psia: float | None = None

    def __post_init__(self):
        _number(self.liquid_rate_stb_day, "invalid_outflow", "liquid_rate_stb_day", "STB/d",
                minimum=0)
        _check_ends(self, "pressure_psia", "psia", "invalid_outflow")


@dataclass(frozen=True)
class PumpPoint:
    """Rate a pump delivers while it adds one pressure, at one speed, with its declared ends.

    The rate is in stock-tank barrels of liquid. A curve in barrels at pump conditions, such as
    that of ``wellkit.pcp``, must be divided by the volume at the intake of one stock-tank barrel
    of liquid with its free gas. That volume belongs to one intake pressure, which you assume
    before the answer is known: compare it with the ``node_pressure_psia`` of the crossing, and
    convert again at that pressure if they differ.
    """

    added_pressure_psi: float
    liquid_rate_stb_day: float
    liquid_rate_low_stb_day: float | None = None
    liquid_rate_high_stb_day: float | None = None

    def __post_init__(self):
        _number(self.added_pressure_psi, "invalid_pump", "added_pressure_psi", "psi", minimum=0)
        _check_ends(self, "liquid_rate_stb_day", "STB/d", "invalid_pump")


def inflow_corners(tests: Iterable[WellTest], *, reservoir_pressure_psia: float,
                   bubblepoint_pressure_psia: float, reservoir_pressure_uncertainty_psi: float,
                   bottomhole_pressure_uncertainty_psi: float,
                   rate_uncertainty_fraction: float) -> tuple[Inflow, ...]:
    """The inflow calibrated at every combination of the ends of the declared errors.

    Pass the result to ``operating_points`` as ``inflow_alternatives``. The arguments are those
    of ``well.calibrate_inflow``. The two ends that function reports are ranges of the maximum
    rate, and at a higher flowing pressure other combinations can reach further.

    There are always eight, equal to each other for the errors declared as 0. In each, ``low`` and
    ``high`` equal the middle value and ``diagnostics`` holds the codes of the inflow with the
    declared errors. Every test moves to the same end: errors that differ between tests, the
    bubblepoint and the choice of curve are not covered.
    """
    rows = _records(tests, WellTest, "tests", "invalid_test", 1)
    declared = calibrate_inflow(
        rows, reservoir_pressure_psia=reservoir_pressure_psia,
        bubblepoint_pressure_psia=bubblepoint_pressure_psia,
        reservoir_pressure_uncertainty_psi=reservoir_pressure_uncertainty_psi,
        bottomhole_pressure_uncertainty_psi=bottomhole_pressure_uncertainty_psi,
        rate_uncertainty_fraction=rate_uncertainty_fraction)
    corners = []
    for reservoir, bottomhole, factor in product((-1, 1), repeat=3):
        shift = bottomhole * bottomhole_pressure_uncertainty_psi
        moved = tuple(replace(
            row, bottomhole_pressure_psia=max(row.bottomhole_pressure_psia + shift, 0.0),
            liquid_rate_stb_day=row.liquid_rate_stb_day
            * (1 + factor * rate_uncertainty_fraction)) for row in rows)
        corner = calibrate_inflow(
            moved, reservoir_pressure_psia=(
                reservoir_pressure_psia + reservoir * reservoir_pressure_uncertainty_psi),
            bubblepoint_pressure_psia=bubblepoint_pressure_psia,
            reservoir_pressure_uncertainty_psi=0, bottomhole_pressure_uncertainty_psi=0,
            rate_uncertainty_fraction=0)
        # A corner is solved without errors: its own codes would say that none was declared.
        corners.append(replace(corner, diagnostics=declared.diagnostics))
    return tuple(corners)


@dataclass(frozen=True)
class Crossing:
    """A rate at which inflow, pump and tubing balance.

    ``stability`` is ``stable`` when a small rise in rate leaves the well short of pressure, so
    the rate falls back; ``unstable`` when it leaves a surplus; ``neutral`` when the curves touch
    within the pressure tolerance, or the searched rates end inside it so that one side is unknown.
    A neutral crossing gives the rates between which the curves stay within the tolerance: any
    crossings inside them are merged into this one. The two are None otherwise.
    ``node_pressure_psia`` is the pressure at the end of the tubing, or at the pump intake.
    The crossing is interpolated between outflow points at the two ``outflow_rate`` values.
    """

    liquid_rate_stb_day: float
    oil_rate_stb_day: float
    water_rate_stb_day: float
    bottomhole_pressure_psia: float
    node_pressure_psia: float
    added_pressure_psi: float
    stability: Literal["stable", "unstable", "neutral"]
    outflow_rate_below_stb_day: float
    outflow_rate_above_stb_day: float
    neutral_rate_low_stb_day: float | None
    neutral_rate_high_stb_day: float | None


@dataclass(frozen=True)
class OperatingRange:
    """The stable rate of largest value over every combination of the declared ends.

    The rates and pressures are None when no combination has a stable crossing.
    ``cases_without_stable_crossing`` above 0 means that the declared errors include a well that
    does not settle inside the rates searched.
    """

    liquid_rate_low_stb_day: float | None
    liquid_rate_high_stb_day: float | None
    bottomhole_pressure_low_psia: float | None
    bottomhole_pressure_high_psia: float | None
    cases: int
    cases_without_stable_crossing: int


@dataclass(frozen=True)
class OperatingPoints:
    """Every crossing between the searched rates, in order of rate.

    ``status`` is ``crossing``, ``outflow_above_inflow`` when the tubing needs more pressure
    than the well and pump give at every rate searched, or ``inflow_above_outflow`` when it needs
    less at every one, so that any balance lies outside the rates or pressures supplied.
    ``gap_in_searched_rates`` means that the side changes across rates the curves do not cover.
    ``pressure_tolerance_psi`` is the tolerance applied to a touch.
    ``diagnostics`` holds ``inflow_errors_not_in_range`` when the inflow has declared errors and
    no alternatives were passed, and ``pump_curve_not_corrected`` with any pump: its curve was
    taken as given, so check the intake pressure it was converted at against each crossing.
    ``inflow_diagnostics`` holds the ``diagnostics`` of the ``inflow`` argument, unchanged: read
    them as reasons to doubt every rate here. Those of the alternatives are not included.
    """

    status: Literal["crossing", "outflow_above_inflow", "inflow_above_outflow",
                    "gap_in_searched_rates"]
    crossings: tuple[Crossing, ...]
    searched_rate_low_stb_day: float
    searched_rate_high_stb_day: float
    pressure_tolerance_psi: float
    declared_range: OperatingRange
    diagnostics: tuple[str, ...]
    inflow_diagnostics: tuple[str, ...]


Knots = tuple[tuple[float, float], ...]


def _linear(knots: Knots, x: float) -> float:
    for (x0, y0), (x1, y1) in zip(knots, knots[1:]):
        if x <= x1:
            return y1 if x == x1 else y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return knots[-1][1]


@dataclass(frozen=True)
class _Balance:
    """Surplus pressure along a parameter: the rate, or the pressure a pump adds.

    ``rate_of`` and ``added_of`` are linear between ``knots``, and the inflow is concave in
    rate, so the surplus is concave in each cell.
    """

    inflow: Inflow
    below_node: float
    outflow: Knots
    rate_of: Callable[[float], float]
    added_of: Callable[[float], float]

    def bottomhole(self, rate: float) -> float:
        return inflow_pressure_psia(self.inflow.reservoir_pressure_psia,
                                    self.inflow.bubblepoint_pressure_psia,
                                    rate / self.inflow.productivity_index_stb_day_per_psi)

    def surplus(self, parameter: float) -> float:
        rate = self.rate_of(parameter)
        return (self.bottomhole(rate) - self.below_node + self.added_of(parameter)
                - _linear(self.outflow, rate))


def _balance(inflow: Inflow, below_node: float, outflow: Knots,
             pump: Knots | None) -> tuple[_Balance, list[tuple[float, float]]]:
    """The balance and the cells of its parameter that both curves cover.

    A cell of no length is a single common rate.
    """
    reach = -1.0
    if inflow.reservoir_pressure_psia >= below_node:
        reach = inflow.productivity_index_stb_day_per_psi * drawdown_shape_psi(
            inflow.reservoir_pressure_psia, inflow.bubblepoint_pressure_psia, below_node)
    low, high = outflow[0][0], min(outflow[-1][0], reach)
    slack = 1e-12 * max(high, 1.0)
    if low - slack <= high < low:
        high = low
    rates = {low, high} | {q for q, _ in outflow if low < q < high}
    if pump is None:
        balance = _Balance(inflow, below_node, outflow, lambda q: q, lambda q: 0.0)
        if low >= high:
            return balance, [(low, low)] if low == high else []
        knots = sorted(rates)
        return balance, list(zip(knots, knots[1:]))
    balance = _Balance(inflow, below_node, outflow, lambda dp: _linear(pump, dp), lambda dp: dp)
    cells, ends = [], set()
    for (p0, q0), (p1, q1) in zip(pump, pump[1:]):
        inside = [p0 + (p1 - p0) * (q - q0) / (q1 - q0) for q in rates
                  if min(q0, q1) < q < max(q0, q1)] if q0 != q1 else []
        knots = sorted({p0, p1, *inside})
        ends |= set(knots)
        cells += [(a, b) for a, b in zip(knots, knots[1:])
                  if low - slack <= _linear(pump, 0.5 * (a + b)) <= high + slack]
    cells += [(p, p) for p in ends if low - slack <= _linear(pump, p) <= high + slack
              and not any(a <= p <= b for a, b in cells)]
    return balance, sorted(cells)


# A parameter with zero surplus, its stability and, when neutral, the rates of the touch.
_Root = tuple[float, str, tuple[float, float] | None]


def _solve(balance: _Balance, cells, tolerance: float) -> tuple[list[_Root], set[int]]:
    """Parameters where the surplus is zero, and the signs it takes.

    The surplus is monotonic between ``nodes``. Values within ``tolerance`` of zero count as
    zero, so curves that touch within it give one neutral crossing.
    """
    found, signs = [], set()
    while cells:
        size = next((i for i in range(1, len(cells)) if cells[i][0] != cells[i - 1][1]), len(cells))
        joined, cells = cells[:size], cells[size:]
        nodes = sorted({x for low, high in joined
                        for x in (low, concave_top(balance.surplus, low, high), high)})
        values = [balance.surplus(x) for x in nodes]
        marks = [0 if abs(value) <= tolerance else _sign(value) for value in values]
        signs |= set(marks) - {0}
        outer = [i for i, mark in enumerate(marks) if mark]
        for left, right in zip([-1, *outer], [*outer, len(nodes)]):
            before = marks[left] if left >= 0 else 0
            after = marks[right] if right < len(nodes) else 0
            near = range(left + 1, right)
            if before * after < 0:
                low, high = nodes[left], nodes[right]
                root = bisect(balance.surplus, *((low, high) if before < 0 else (high, low)))
                found.append((root, _stability(balance, joined, root, before), None))
            elif near:
                # The curves touch: the point where they come closest, or cross by the most.
                side = before or after
                root = nodes[max(near, key=lambda i: -side * values[i] if side else
                                 -abs(values[i]))]
                span = [nodes[i] for i in near]
                for mark, outside, inside in ((before, left, span[0]), (after, right, span[-1])):
                    if mark:
                        span.append(bisect(lambda x: tolerance - mark * balance.surplus(x),
                                           nodes[outside], inside))
                rates = [balance.rate_of(x) for x in span]
                found.append((root, "neutral", (min(rates), max(rates))))
    return found, signs


def _stability(balance: _Balance, cells, root: float, before: int) -> str:
    """From the sign of the surplus below the root, which is the opposite above it."""
    low, high = next((a, b) for a, b in cells if a <= root <= b)
    falling = balance.rate_of(high) <= balance.rate_of(low)
    return "stable" if (before > 0) != falling else "unstable"


def _sign(value: float) -> int:
    return (value > 0) - (value < 0)


def _case(points, name: str, x: str, end: int | None) -> Knots:
    """The curve at its nominal values, or at the low (0) or high (1) declared end."""
    rows = []
    for point in points:
        value = getattr(point, name)
        if end is not None:
            declared = getattr(point, _END_NAMES[name][end])
            value = value if declared is None else declared
        rows.append((float(getattr(point, x)), float(value)))
    return tuple(rows)


def _cases(points, name: str, x: str) -> tuple[Knots, ...]:
    return tuple(dict.fromkeys(_case(points, name, x, end) for end in (None, 0, 1)))


def _increasing(points, x: str, unit: str, field: str, code: str) -> None:
    if any(getattr(a, x) >= getattr(b, x) for a, b in zip(points, points[1:])):
        raise _rejection(code, field, f"{field} must be in order of increasing {x}", unit=unit)


def operating_points(inflow: Inflow, outflow: Iterable[OutflowPoint], *,
                     inflow_to_node_psi: float, pressure_tolerance_psi: float,
                     pump: Iterable[PumpPoint] | None = None,
                     inflow_alternatives: Iterable[Inflow] = ()) -> OperatingPoints:
    """Where the well, and the pump if there is one, give the pressure the tubing needs.

    ``outflow`` is the pressure needed at the lower end of the tubing against rate, from
    ``tubing_pressure`` or from another source, taken as linear between points: a crossing pair
    between two points is missed if the curve dips there, so supply close rates.
    ``inflow_to_node_psi`` is the pressure at the depth of the inflow minus the pressure at
    the end of the tubing or the pump intake, 0 when they are the same depth. It is held at every
    rate. ``pressure_tolerance_psi`` is the error of the outflow pressures as calculated: use the
    ``step_tolerance_psi`` they were made with. Curves that come within it without passing
    beyond it give one neutral crossing.

    ``pump`` is the curve of one pump at one speed, for the liquid and the intake volume you
    converted it with, linear between points and never extended. With it each crossing balances
    that curve as given: nothing corrects it for the intake pressure found, and
    ``pump_curve_not_corrected`` says so in ``diagnostics``. The answer is steady state at today's
    inflow: it does not say that the pump can turn, fill or last there.
    """
    if type(inflow) is not Inflow:
        raise _rejection("invalid_inflow", "inflow",
                         f"inflow must be an Inflow, got a {type(inflow).__name__}")
    alternatives = _records(inflow_alternatives, Inflow, "inflow_alternatives", "invalid_inflow", 0)
    curve = _records(outflow, OutflowPoint, "outflow", "invalid_outflow", 2)
    _increasing(curve, "liquid_rate_stb_day", "STB/d", "outflow", "invalid_outflow")
    below = _number(inflow_to_node_psi, "invalid_pressure", "inflow_to_node_psi", "psi", minimum=0)
    tolerance = _number(pressure_tolerance_psi, "invalid_tolerance", "pressure_tolerance_psi",
                        "psi", above=0, maximum=_TOLERANCE_PSI)
    # Not below the rounding of the pressures themselves.
    tolerance = max(tolerance, 1e-13 * max(inflow.reservoir_pressure_psia, *(
        point.pressure_psia for point in curve)))
    outflows = _cases(curve, "pressure_psia", "liquid_rate_stb_day")
    pumps: tuple[Knots | None, ...] = (None,)
    if pump is not None:
        machine = _records(pump, PumpPoint, "pump", "invalid_pump", 2)
        _increasing(machine, "added_pressure_psi", "psi", "pump", "invalid_pump")
        pumps = _cases(machine, "liquid_rate_stb_day", "added_pressure_psi")

    balance, cells = _balance(inflow, below, outflows[0], pumps[0])
    if not cells:
        raise _rejection("no_common_rates", "outflow",
                         "the inflow, the outflow and the pump share no range of rates, or the "
                         "pressure from the inflow to the node leaves no rate that reaches it",
                         value=float(curve[0].liquid_rate_stb_day), unit="STB/d")
    roots, signs = _solve(balance, cells, tolerance)
    crossings = tuple(sorted(
        (_crossing(balance, *root) for root in roots),
        key=lambda crossing: crossing.liquid_rate_stb_day))
    status = "crossing"
    if not crossings:
        status = ("gap_in_searched_rates" if len(signs) == 2 else
                  "inflow_above_outflow" if 1 in signs else "outflow_above_inflow")
    ends = [balance.rate_of(edge) for cell in cells for edge in cell]

    settled, count = [], 0
    for case in product((inflow, *alternatives), outflows, pumps):
        count += 1
        trial, trial_cells = _balance(case[0], below, case[1], case[2])
        stable = [trial.rate_of(parameter)
                  for parameter, stability, _ in _solve(trial, trial_cells, tolerance)[0]
                  if stability == "stable"]
        if stable:
            settled.append((max(stable), trial.bottomhole(max(stable))))
    rates = [rate for rate, _ in settled] or [None]
    pressures = [pressure for _, pressure in settled] or [None]
    errors = (inflow.productivity_index_low_stb_day_per_psi
              != inflow.productivity_index_high_stb_day_per_psi)
    diagnostics = (("inflow_errors_not_in_range",) if errors and not alternatives else ()) + (
        ("pump_curve_not_corrected",) if pump is not None else ())
    return OperatingPoints(
        status=status, crossings=crossings, searched_rate_low_stb_day=min(ends),
        searched_rate_high_stb_day=max(ends), pressure_tolerance_psi=tolerance,
        declared_range=OperatingRange(
            liquid_rate_low_stb_day=min(rates), liquid_rate_high_stb_day=max(rates),
            bottomhole_pressure_low_psia=min(pressures),
            bottomhole_pressure_high_psia=max(pressures), cases=count,
            cases_without_stable_crossing=count - len(settled)),
        diagnostics=diagnostics,
        inflow_diagnostics=inflow.diagnostics)


def _crossing(balance: _Balance, parameter: float, stability: str,
              touch: tuple[float, float] | None) -> Crossing:
    rate = balance.rate_of(parameter)
    bottomhole = balance.bottomhole(rate)
    water = rate * balance.inflow.water_cut
    known = [q for q, _ in balance.outflow]
    return Crossing(
        liquid_rate_stb_day=rate, oil_rate_stb_day=rate - water, water_rate_stb_day=water,
        bottomhole_pressure_psia=bottomhole, node_pressure_psia=bottomhole - balance.below_node,
        added_pressure_psi=balance.added_of(parameter), stability=stability,
        outflow_rate_below_stb_day=max((q for q in known if q <= rate), default=known[0]),
        outflow_rate_above_stb_day=min((q for q in known if q >= rate), default=known[-1]),
        neutral_rate_low_stb_day=touch and touch[0],
        neutral_rate_high_stb_day=touch and touch[1])


# Liquid with free gas: experimental. It only adds to the liquid march above, so it can move out of
# this module without a change to ``tubing_pressure``.

# What the gas and liquid correlation has been compared with: see specs/tubing-flow.md. Outside it
# the well is refused.
_BEGGS_BRILL_EVIDENCE = (
    ("liquid_viscosity", 0.0, 6.557, "cP"),
    ("inner_diameter", 1.0, 11.7, "in"),
    ("liquid_velocity", 0.0, 14.3, "ft/s"),
    ("gas_velocity", 0.0, 98.0, "ft/s"),
)
# Where the measured error inside those ranges was largest: liquid below 0.2 m/s under gas above
# 1 m/s, and acceleration above this share of the gradient.
_SLOW_LIQUID_FT_PER_S = 0.2 / 0.3048
_FAST_GAS_FT_PER_S = 1.0 / 0.3048
_ACCELERATION_SHARE = 0.2
# Between the 1.5 in of the original tests and the narrowest pipe of the air and water runs, one
# measured well was accepted.
_ONE_WELL_ABOVE_IN, _ONE_WELL_BELOW_IN = 1.5, 3.82


@dataclass(frozen=True)
class GasFluidPoint:
    """The flowing fluid at one temperature and pressure where gas can be free.

    The liquid fields are those of ``FluidPoint``. Leave the last three out where no gas is free.
    """

    temperature_degf: float
    pressure_psia: float
    liquid_volume_factor_bbl_per_stb: float
    liquid_density_lb_per_ft3: float
    liquid_viscosity_cp: float
    free_gas_ft3_per_stb: float
    gas_density_lb_per_ft3: float | None = None
    gas_viscosity_cp: float | None = None
    surface_tension_dyn_per_cm: float | None = None

    def __post_init__(self):
        _check_liquid(self)
        gas = _number(self.free_gas_ft3_per_stb, "invalid_fluid", "free_gas_ft3_per_stb",
                      "ft3/STB", minimum=0)
        for name, unit in (("gas_density_lb_per_ft3", "lb/ft3"), ("gas_viscosity_cp", "cP"),
                           ("surface_tension_dyn_per_cm", "dyn/cm")):
            value = getattr(self, name)
            if gas and value is None:
                raise _rejection("gas_properties_required", name,
                                 f"{name} is needed where free_gas_ft3_per_stb is above 0",
                                 unit=unit)
            if value is not None:
                _number(value, "invalid_fluid", name, unit, above=0)


@dataclass(frozen=True)
class GasProfilePoint:
    """State at one depth. ``flow_pattern`` is ``liquid`` or the horizontal pattern of the
    correlation, which is a step of its method and not what the well would show."""

    md_ft: float
    tvd_ft: float
    temperature_degf: float
    pressure_psia: float
    reynolds: float
    liquid_holdup: float
    flow_pattern: str


@dataclass(frozen=True)
class GasTubingPressure:
    """Pressure at the end of a tubing with liquid and free gas, and what makes it up.

    The two bottom pressures and the step are those of ``TubingPressure``. ``gas_length_ft`` is the
    length with free gas. ``step_error_psi`` leaves out the error of the correlation, which can be
    tens of percent of the pressure drop.

    ``diagnostics`` holds ``transition_zone`` and these reasons to doubt the correlation:
    ``tubing_size_rests_on_one_well`` with gas in tubing between 1.5 and 3.82 in, the common sizes,
    where one measured well supports it; ``slow_liquid_under_fast_gas`` and ``large_acceleration``,
    where its measured error was largest.
    """

    liquid_rate_stb_day: float
    wellhead_pressure_psia: float
    bottom_pressure_psia: float
    bottom_pressure_low_psia: float
    gravity_psi: float
    friction_psi: float
    acceleration_psi: float
    gas_length_ft: float
    step_ft: float
    step_error_psi: float
    profile: tuple[GasProfilePoint, ...]
    diagnostics: tuple[str, ...]


@dataclass(frozen=True)
class _Gas:
    volume: float
    density: float
    viscosity: float
    tension: float


class _GasFluidGrid(_FluidGrid):
    """Free gas and gas density are read as p V and rho / p, constant for an ideal gas.

    Gas properties come from the points that state them.
    """

    def gas_at(self, temperature: float, pressure: float) -> _Gas | None:
        cells = self._cells(temperature, pressure)
        volume = sum(w * p.free_gas_ft3_per_stb * p.pressure_psia for p, w in cells) / pressure
        if not volume:
            return None
        stated = [(p, w) for p, w in cells if p.free_gas_ft3_per_stb]
        total = sum(w for _, w in stated)
        return _Gas(
            volume=volume,
            density=pressure * sum(
                w * p.gas_density_lb_per_ft3 / p.pressure_psia for p, w in stated) / total,
            viscosity=sum(w * p.gas_viscosity_cp for p, w in stated) / total,
            tension=sum(w * p.surface_tension_dyn_per_cm for p, w in stated) / total)


class _GasMarch(_March):
    """The liquid march, with Beggs and Brill where gas is free."""

    grid: _GasFluidGrid

    def gradient(self, interval: _Interval, md: float, pressure: float,
                 laminar_limit: float) -> tuple[Gradient, frozenset[str], tuple]:
        temperature, size = interval.temperature(md), interval.section
        gas = self.grid.gas_at(temperature, pressure)
        if gas is None:
            return super().gradient(interval, md, pressure, laminar_limit)
        if size.rod_diameter_in:
            raise _rejection("gas_with_rods", "rod_diameter_in",
                             f"there is free gas around the rods at {md:.6g} ft; no equation "
                             "for gas and liquid around rods is covered",
                             value=float(size.rod_diameter_in), unit="in", limit=0.0)
        fluid = self.grid.at(temperature, pressure)
        diameter = size.inner_diameter_in / 12.0
        liquid_velocity = velocity_ft_per_s(
            self.rate * fluid.volume_factor * FT3_PER_BBL, diameter, 0.0)
        gas_velocity = velocity_ft_per_s(self.rate * gas.volume, diameter, 0.0)
        self._check_evidence(md, fluid.viscosity, size.inner_diameter_in, liquid_velocity,
                             gas_velocity)
        state = beggs_brill_gradient(
            liquid_velocity_ft_per_s=liquid_velocity, gas_velocity_ft_per_s=gas_velocity,
            liquid_density=fluid.density, gas_density=gas.density,
            liquid_viscosity_cp=fluid.viscosity, gas_viscosity_cp=gas.viscosity,
            surface_tension_dyn_per_cm=gas.tension, diameter_ft=diameter,
            relative_roughness=size.roughness_in / size.inner_diameter_in,
            rise=min(1.0, interval.rise), pressure_psia=pressure, laminar_limit=laminar_limit)
        if state.acceleration == inf:
            raise _rejection("critical_flow", "liquid_rate_stb_day",
                             f"gas and liquid reach critical flow at {md:.6g} ft: this rate does "
                             "not pass at this wellhead pressure", value=self.rate, unit="STB/d")
        doubts = set()
        if _ONE_WELL_ABOVE_IN < size.inner_diameter_in < _ONE_WELL_BELOW_IN:
            doubts.add("tubing_size_rests_on_one_well")
        if liquid_velocity < _SLOW_LIQUID_FT_PER_S and gas_velocity > _FAST_GAS_FT_PER_S:
            doubts.add("slow_liquid_under_fast_gas")
        if state.acceleration > _ACCELERATION_SHARE * sum(state[:3]):
            doubts.add("large_acceleration")
        return state, frozenset(doubts), (fluid.cell, state.branch)

    @staticmethod
    def _check_evidence(md: float, *values: float) -> None:
        """Refuse a state outside the measurements the correlation has been compared with."""
        for (name, low, high, unit), value in zip(_BEGGS_BRILL_EVIDENCE, values):
            if not low <= value <= high:
                raise _rejection("outside_gas_evidence", name,
                                 f"{name} is {value:.4g} {unit} at {md:.6g} ft, outside the "
                                 f"{low:g} to {high:g} {unit} where the correlation has been "
                                 "compared with measurements", value=value, unit=unit,
                                 limit=low if value < low else high)


def gas_tubing_pressure(stations: Iterable[Station], sections: Iterable[TubingSection],
                        fluid: Iterable[GasFluidPoint], *, liquid_rate_stb_day: float,
                        wellhead_pressure_psia: float,
                        step_tolerance_psi: float) -> GasTubingPressure:
    """Experimental: ``tubing_pressure`` for a well where gas is free in part of the tubing.

    Beggs and Brill, built on air and water. It is refused wherever the liquid viscosity is above
    6.557 cP, the tubing outside 1 to 11.7 in, the liquid above 14.3 ft/s or the gas above 98 ft/s:
    a heavy oil with free gas has no answer here. Those limits are the ends of separate sets of
    measurements, not a range tested throughout, and in common tubing sizes one well supports it.
    Read ``diagnostics``, and expect errors of tens of percent of the pressure drop.
    """
    intervals = _intervals(stations, sections)
    grid = _GasFluidGrid(_records(fluid, GasFluidPoint, "fluid", "invalid_fluid", 1))
    rate, wellhead, tolerance = _boundary(
        liquid_rate_stb_day, wellhead_pressure_psia, step_tolerance_psi)
    run, low, step, error = _GasMarch(intervals, grid, rate, wellhead).solve(tolerance)
    return GasTubingPressure(
        liquid_rate_stb_day=rate, wellhead_pressure_psia=wellhead,
        bottom_pressure_psia=run.pressure, bottom_pressure_low_psia=low,
        gravity_psi=run.parts[0], friction_psi=run.parts[1], acceleration_psi=run.parts[2],
        gas_length_ft=run.gas_length, step_ft=step, step_error_psi=error,
        profile=tuple(GasProfilePoint(
            **_place(station, pressure), reynolds=state.reynolds,
            liquid_holdup=state.liquid_holdup, flow_pattern=state.pattern)
            for station, pressure, state in run.profile),
        diagnostics=tuple(sorted(run.notes)))


_warn_on_experimental_exports(__name__)
