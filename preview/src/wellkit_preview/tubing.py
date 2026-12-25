"""Tubing pressure with free gas. See preview/docs/gas-tubing.md."""

from bisect import bisect_right
from collections.abc import Iterable
from dataclasses import dataclass
from math import ceil, exp, inf, isfinite, log

from wellkit import WellkitError
from wellkit.tubing import Station, TubingSection

from ._boundary import public as _public
from ._kernels.tubing_flow import (
    FT3_PER_BBL, LAMINAR_LIMIT, TURBULENT_LIMIT, Gradient, beggs_brill_gradient, liquid_gradient,
    velocity_ft_per_s,
)
from ._validation import _iterable, shown

__all__ = ["GasFluidPoint", "GasProfilePoint", "GasTubingPressure", "gas_tubing_pressure"]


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


def _check_liquid(point) -> None:
    _number(point.temperature_degf, "invalid_fluid", "temperature_degf", "degF", above=-459.67)
    for name, unit in (("pressure_psia", "psia"),
                       ("liquid_volume_factor_bbl_per_stb", "bbl/STB"),
                       ("liquid_density_lb_per_ft3", "lb/ft3"),
                       ("liquid_viscosity_cp", "cP")):
        _number(getattr(point, name), "invalid_fluid", name, unit, above=0)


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


_public(__name__)
