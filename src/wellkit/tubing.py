"""Flow up the production tubing in field units, and where it meets the inflow of the well.

``tubing_pressure`` integrates the pressure from the wellhead down to the end of the tubing for
liquid and ``gas_liquid_pressure`` for gas and liquid. ``operating_points`` crosses the inflow of ``wellkit.well`` with an outflow curve, with or
without a pump. You declare every
fluid property, including the viscosity of an emulsion and the temperature along the well. Nothing
here designs a lift system or recommends a change.
"""
from bisect import bisect_right
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from itertools import product
from math import ceil, exp, inf, isfinite, log
from typing import Literal

from . import fluids, heavy_oil
from ._errors import WellkitError
from ._kernels.pvt.gas_state import gas_state_from_gravity
from ._kernels.pvt.gas_transport import (HIGHEST_MOLAR_MASS, LOWEST_MOLAR_MASS, VISCOSITY_DOMAIN,
                                        viscosity_lee1966)
from ._kernels.gas_liquid import gas_liquid_gradient, superficial_velocity
from ._kernels.tubing import (FT3_PER_BBL, LAMINAR_LIMIT, TURBULENT_LIMIT, Gradient,
                              bisect, concave_top,
                              inflow_pressure_psia, liquid_gradient, velocity_ft_per_s)
from ._kernels.well import drawdown_shape_psi
from ._validation import _iterable, _number, _rejection
from ._removed import refuse_removed_attribute as _refuse_removed_attribute
from ._boundary import public as _public
from .well import Inflow, WellTest, calibrate_inflow

__stability__ = "stable"

__all__ = [
    "Station", "TubingSection", "FluidPoint", "ProfilePoint", "TubingPressure", "tubing_pressure",
    "gas_liquid_fluid", "GasLiquidFluid", "CorrelationSpread",
    "GasLiquidPoint", "GasLiquidProfilePoint", "GasLiquidPressure", "gas_liquid_pressure",
    "critical_flow_choke", "ChokeFlow", "ChokeAlternative",
    "minimum_unloading_rate", "UnloadingRate",
    "OutflowPoint", "PumpPoint", "inflow_corners",
    "Crossing", "OperatingRange", "OperatingPoints", "operating_points",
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
                             f"{axis[-1]:g} {unit} of fluid; the grid is not extrapolated. Next: add "
                             f"points to fluid that reach {value:.6g} {unit} (one for every pair "
                             "of its temperatures and pressures) and call again",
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


# The window of gas_liquid_pressure: what the measured wells of its check cover.
_GL_DIAMETER_IN = (1.99, 4.3)
_GL_RATE_STB_DAY = (40.0, 7000.0)
_GL_MAXIMUM_RATIO = 2800.0
_GL_MINIMUM_WELLHEAD_PSIA = 20.0
_GL_MAXIMUM_PRESSURE_PSIA = 5200.0
_GL_MAXIMUM_TVD_FT = 12500.0
# No shallower well is among them: a shallower one is named, not refused.
_GL_SHALLOWEST_MEASURED_TVD_FT = 3890.0
_GL_GAS_GRAVITY = (0.57, 1.71)
# Wider than any natural gas and any gas-liquid tension here: they catch another unit or quantity.
_GL_Z_FACTOR = (0.2, 1.6)
_GL_TENSION_DYN_CM = (1.0, 75.0)
# Above this liquid viscosity the wells hold no case with much free gas.
_GL_VISCOUS_CP = 50.0
_GL_VISCOUS_GAS_SHARE = 0.25
_GL_MAXIMUM_KINETIC_SHARE = 0.6
_PSIA_STANDARD, _RANKINE_STANDARD = 14.65, 519.67
_GAS_CONSTANT, _AIR_MOLAR_MASS = 10.7316, 28.964


@dataclass(frozen=True)
class GasLiquidPoint:
    """Liquid and free gas at one temperature and pressure, from your laboratory or PVT model.

    ``liquid`` is oil with its dissolved gas, diluent and water together, per stock-tank barrel of
    that mixture. ``solution_gas_liquid_ratio_scf_stb`` is the gas that stays dissolved in it, per
    stock-tank barrel of liquid: at and above the bubblepoint give the produced ratio. The gas
    values are read only where gas is free, and every point must still hold them.

    Where the table dissolves more gas than the well produces, :func:`gas_liquid_pressure` reads
    the liquid at its bubblepoint, the pressure at which the two are equal.
    """

    temperature_degf: float
    pressure_psia: float
    solution_gas_liquid_ratio_scf_stb: float
    liquid_volume_factor_bbl_per_stb: float
    liquid_density_lb_per_ft3: float
    liquid_viscosity_cp: float
    surface_tension_dyn_cm: float
    gas_z_factor: float
    gas_viscosity_cp: float

    def __post_init__(self):
        _check_liquid(self)
        _number(self.solution_gas_liquid_ratio_scf_stb, "invalid_fluid",
                "solution_gas_liquid_ratio_scf_stb", "scf/STB", minimum=0)
        for name, unit, (low, high) in (("surface_tension_dyn_cm", "dyn/cm", _GL_TENSION_DYN_CM),
                                        ("gas_z_factor", "", _GL_Z_FACTOR)):
            _number(getattr(self, name), "invalid_fluid", name, unit, minimum=low, maximum=high)
        _number(self.gas_viscosity_cp, "invalid_fluid", "gas_viscosity_cp", "cP", above=0)


@dataclass(frozen=True)
class CorrelationSpread:
    """How far another published correlation lies from the one used, over the table.

    ``relative_difference`` is (other - used) / used where its size is largest.
    """

    quantity: Literal["formation_volume_factor", "oil_viscosity", "bubblepoint_pressure"]
    other_correlation: str
    relative_difference: float
    temperature_degf: float
    pressure_psia: float


@dataclass(frozen=True)
class GasLiquidFluid:
    """The fluid table of :func:`gas_liquid_pressure`, built from named correlations.

    Pass ``points`` as its ``fluid`` and ``produced_gas_liquid_ratio_scf_stb`` as its
    ``gas_liquid_ratio_scf_stb``. ``bubblepoint_pressures_psia`` follows ``temperatures_degf``.
    ``spread`` compares correlations; it is not the error against your oil.
    """

    points: tuple[GasLiquidPoint, ...]
    produced_gas_liquid_ratio_scf_stb: float
    gas_specific_gravity: float
    temperatures_degf: tuple[float, ...]
    bubblepoint_pressures_psia: tuple[float, ...]
    correlations: tuple[str, ...]
    spread: tuple[CorrelationSpread, ...]
    diagnostics: tuple[str, ...]


_DEAD_OIL = ("ng_egbogah_1983", "beggs_robinson_1975")
_VOLUME_FACTORS = ("standing_1947", "al_marhoun_1992", "mccain_hill_1995")
_SOLUBILITY = ("valko_mccain_2003", "coates_2005_methane_bitumen")
_MOST_TEMPERATURES, _MOST_PRESSURES = 10, 100
_COARSE_STEP_PSI = 500.0


def _axis(values, field: str, unit: str, most: int) -> tuple[float, ...]:
    numbers = tuple(_number(value, "invalid_fluid", field, unit, above=0)
                    for value in _iterable(values, field, code="invalid_fluid"))
    if not 0 < len(numbers) <= most or any(b <= a for a, b in zip(numbers, numbers[1:])):
        raise _rejection("invalid_fluid", field,
                         f"give 1 to {most} {field}, each higher than the one before")
    return numbers


def _per_temperature(values, field: str, unit: str, count: int) -> tuple[float, ...]:
    numbers = tuple(_number(value, "invalid_fluid", field, unit, above=0)
                    for value in _iterable(values, field, code="invalid_fluid"))
    if len(numbers) != count:
        raise _rejection("invalid_fluid", field,
                         f"give one value of {field} for each of the {count} temperatures_degf",
                         value=len(numbers), limit=count)
    return numbers


def _unused(reason: str, **options) -> None:
    for field, value in options.items():
        if value is not None:
            raise _rejection("invalid_option", field, f"{field} is not used {reason}: leave it out")


def _gas_values(gravity: float, pressure: float, temperature: float) -> tuple[float, float, bool]:
    """Z, Lee viscosity and whether the viscosity was held at the edge of the Lee data."""
    z = gas_state_from_gravity(
        gas_specific_gravity_air=gravity, air_molar_mass_g_mol=28.9647, pressure_psia=pressure,
        temperature_rankine=temperature + 459.67, standard_pressure_psia=_PSIA_STANDARD,
        standard_temperature_rankine=_RANKINE_STANDARD, standard_z_factor=1.0,
        dry_sweet_hydrocarbon_gas=True).z_factor
    given = pressure, temperature + 459.67, gravity * 28.9647
    limits = [VISCOSITY_DOMAIN[name] for name in
              ("pressure_psia", "temperature_rankine", "molar_mass_g_mol")]
    p, t, mass = (min(max(value, low), high) for value, (low, high) in zip(given, limits))
    density = p * mass / (z * _GAS_CONSTANT * t) * 0.45359237 / 0.3048**3 / 1000
    viscosity = viscosity_lee1966(pressure_psia=p, temperature_rankine=t, molar_mass_g_mol=mass,
                                  density_g_cm3=density, dry_sweet_hydrocarbon_gas=True)
    return z, viscosity, (p, t, mass) != given


def gas_liquid_fluid(*, oil_model: str, stock_tank_api: float, gas_specific_gravity: float,
                     gas_oil_ratio_scf_stb: float, water_fraction: float,
                     temperatures_degf: Iterable[float], pressures_psia: Iterable[float],
                     surface_tension_dyn_cm: float,
                     volume_factor_correlation: str | None = None,
                     dead_oil_correlation: str | None = None,
                     dead_oil_viscosities_cp: Iterable[float] | None = None,
                     bubblepoint_pressures_psia: Iterable[float] | None = None,
                     solubility_correlation: str | None = None,
                     water_volume_factor_bbl_per_stb: float | None = None,
                     water_density_lb_per_ft3: float | None = None,
                     water_viscosity_cp: float | None = None) -> GasLiquidFluid:
    """The fluid table of :func:`gas_liquid_pressure` from the oil, its gas and temperatures.

    ``temperatures_degf`` should hold the wellhead and bottom temperatures and
    ``pressures_psia`` run from the wellhead pressure to beyond the pressure at the bottom;
    steps of about 200 psi serve. ``gas_oil_ratio_scf_stb`` is all the produced gas per barrel of
    stock-tank oil; it is taken as dissolved at the bubblepoint. Gas pumped down the casing or
    vented is yours to add or remove.

    ``oil_model="black_oil"`` (16.5-57 degAPI, 100-325 degF, 130-7000 psia) is
    :func:`wellkit.fluids.oil`: name ``volume_factor_correlation`` and either
    ``dead_oil_correlation`` or one measured ``dead_oil_viscosities_cp`` per temperature.
    ``oil_model="heavy_oil"`` is :func:`wellkit.heavy_oil.state`: a measured dead oil viscosity
    per temperature, no water, and ``bubblepoint_pressures_psia`` (one per temperature) or
    ``solubility_correlation``. Gas left below the bubblepoint was measured only up to
    11.1 degAPI.

    Surface tension is yours: none of these correlations gives it. Water is yours too; its
    viscosity is averaged with the oil by volume in the well, which ignores emulsion.
    """
    if oil_model not in ("black_oil", "heavy_oil"):
        raise _rejection("invalid_option", "oil_model", "oil_model must be black_oil or heavy_oil")
    api = _number(stock_tank_api, "invalid_fluid", "stock_tank_api", "degAPI", above=0)
    gravity = _number(gas_specific_gravity, "invalid_fluid", "gas_specific_gravity", "", above=0)
    ratio = _number(gas_oil_ratio_scf_stb, "invalid_fluid", "gas_oil_ratio_scf_stb", "scf/STB",
                    minimum=0)
    water = _number(water_fraction, "invalid_fluid", "water_fraction", "", minimum=0,
                    maximum=0.99)
    tension = _number(surface_tension_dyn_cm, "invalid_fluid", "surface_tension_dyn_cm",
                      "dyn/cm", minimum=_GL_TENSION_DYN_CM[0], maximum=_GL_TENSION_DYN_CM[1])
    temperatures = _axis(temperatures_degf, "temperatures_degf", "degF", _MOST_TEMPERATURES)
    pressures = _axis(pressures_psia, "pressures_psia", "psia", _MOST_PRESSURES)
    count = len(temperatures)
    dead = None if dead_oil_viscosities_cp is None else _per_temperature(
        dead_oil_viscosities_cp, "dead_oil_viscosities_cp", "cP", count)
    bubblepoints = None if bubblepoint_pressures_psia is None else _per_temperature(
        bubblepoint_pressures_psia, "bubblepoint_pressures_psia", "psia", count)

    brine = dict(water_volume_factor_bbl_per_stb=water_volume_factor_bbl_per_stb,
                 water_density_lb_per_ft3=water_density_lb_per_ft3,
                 water_viscosity_cp=water_viscosity_cp)
    if water:
        brine = {name: _number(value, "invalid_fluid", name, "", above=0)
                 for name, value in brine.items()}
    else:
        _unused("without water", **brine)

    spread: dict = {}

    def compare(quantity, other, used, value, temperature, pressure):
        difference = value / used - 1.0
        kept = spread.get((quantity, other))
        if kept is None or abs(difference) > abs(kept.relative_difference):
            spread[quantity, other] = CorrelationSpread(quantity, other, difference,
                                                        temperature, pressure)

    used: list[str] = []
    notes: set[str] = set()
    oils = []
    saturation = []
    if oil_model == "black_oil":
        _unused("by black_oil", solubility_correlation=solubility_correlation)
        if volume_factor_correlation not in _VOLUME_FACTORS:
            raise _rejection("invalid_option", "volume_factor_correlation",
                             "name one of " + ", ".join(_VOLUME_FACTORS))
        if (dead is None) == (dead_oil_correlation is None):
            raise _rejection("invalid_option", "dead_oil_correlation",
                             "give dead_oil_correlation or dead_oil_viscosities_cp, one of them")
        if dead_oil_correlation is not None and dead_oil_correlation not in _DEAD_OIL:
            raise _rejection("invalid_option", "dead_oil_correlation",
                             "name one of " + ", ".join(_DEAD_OIL))
        for index, temperature in enumerate(temperatures):
            fluid = fluids.BlackOil(
                temperature_f=temperature, stock_tank_api=api, gas_specific_gravity=gravity,
                solution_gor_at_bubblepoint_scf_stb=ratio)
            keywords = dict(
                volume_factor_correlation=volume_factor_correlation,
                bubblepoint_pressure_psia=None if bubblepoints is None else bubblepoints[index])
            if dead is not None:
                keywords["dead_oil_viscosity_cp"] = dead[index]
            elif dead_oil_correlation == "beggs_robinson_1975":
                keywords["dead_oil_viscosity_cp"] = fluids.oil_dead_viscosity(
                    stock_tank_api=api, temperature_f=temperature,
                    correlation=dead_oil_correlation)
            for pressure in pressures:
                state = fluids.oil(fluid, pressure_psia=pressure, **keywords)
                if state.viscosity_cp is None:
                    raise _rejection("invalid_fluid", "oil_viscosity",
                                     state.viscosity_unavailable_reason)
                oils.append((temperature, pressure, state.solution_gor_scf_stb,
                             state.formation_volume_factor_rb_stb, state.density_lbm_ft3,
                             state.viscosity_cp))
                notes.update(state.diagnostics or ())
                if state.outside_data_reasons:
                    notes.add("outside_correlation_data")
                for other in _VOLUME_FACTORS:
                    if other == volume_factor_correlation:
                        continue
                    try:
                        value = fluids.oil(fluid, pressure_psia=pressure, **dict(
                            keywords, volume_factor_correlation=other))
                    except WellkitError:
                        continue
                    compare("formation_volume_factor", other,
                            state.formation_volume_factor_rb_stb,
                            value.formation_volume_factor_rb_stb, temperature, pressure)
                for other in _DEAD_OIL if dead is None else ():
                    if other == dead_oil_correlation:
                        continue
                    try:
                        keywords_other = dict(keywords)
                        keywords_other.pop("dead_oil_viscosity_cp", None)
                        if other == "beggs_robinson_1975":
                            keywords_other["dead_oil_viscosity_cp"] = fluids.oil_dead_viscosity(
                                stock_tank_api=api, temperature_f=temperature, correlation=other)
                        value = fluids.oil(fluid, pressure_psia=pressure, **keywords_other)
                    except WellkitError:
                        continue
                    if value.viscosity_cp is not None:
                        compare("oil_viscosity", other, state.viscosity_cp, value.viscosity_cp,
                                temperature, pressure)
            saturation.append(state.bubblepoint_pressure_psia)
        used += ["standing_1947", volume_factor_correlation,
                 state.viscosity_model,
                 dead_oil_correlation or "measured_dead_oil_viscosity"]
    else:
        _unused("by heavy_oil", volume_factor_correlation=volume_factor_correlation,
                dead_oil_correlation=dead_oil_correlation)
        if water:
            raise _rejection("invalid_option", "water_fraction",
                             "a heavy oil with water forms emulsions that no correlation here "
                             "gives: build the points from your own measurements",
                             value=water, limit=0.0)
        if dead is None:
            raise _rejection("invalid_fluid", "dead_oil_viscosities_cp",
                             "heavy oil viscosity is not predicted from gravity: give a measured "
                             "dead oil viscosity for each temperature")
        if (bubblepoints is None) == (solubility_correlation is None):
            raise _rejection("invalid_option", "solubility_correlation",
                             "give bubblepoint_pressures_psia or solubility_correlation, one of "
                             "them")
        for index, temperature in enumerate(temperatures):
            oil = dict(stock_tank_api=api, temperature_f=temperature,
                       dead_oil_viscosity_cp=dead[index], gas_specific_gravity=gravity,
                       solution_gor_scf_stb=ratio)
            if bubblepoints is None:
                bubblepoint = heavy_oil.state(
                    **oil, solubility_correlation=solubility_correlation
                ).bubblepoint_pressure_psia
                for other in _SOLUBILITY:
                    if other == solubility_correlation:
                        continue
                    try:
                        value = heavy_oil.state(**oil, solubility_correlation=other)
                    except WellkitError:
                        continue
                    compare("bubblepoint_pressure", other, bubblepoint,
                            value.bubblepoint_pressure_psia, temperature,
                            value.bubblepoint_pressure_psia)
            else:
                bubblepoint = bubblepoints[index]
            saturation.append(bubblepoint)
            for pressure in pressures:
                state = heavy_oil.state(**oil, pressure_psia=pressure,
                                        bubblepoint_pressure_psia=bubblepoint)
                if state.formation_volume_factor_rb_stb is None:
                    raise _rejection("invalid_fluid", "formation_volume_factor",
                                     "no open measurement of volume factor for this oil at "
                                     f"{temperature:g} degF and {pressure:g} psia")
                oils.append((temperature, pressure, state.solution_gor_scf_stb,
                             state.formation_volume_factor_rb_stb, state.density_lbm_ft3,
                             state.viscosity_cp))
        used += list(state.correlations) + ["measured_dead_oil_viscosity"]
        if solubility_correlation is not None:
            used.insert(0, solubility_correlation)
            notes.add("bubblepoint_from_correlation")

    points = []
    for temperature, pressure, dissolved, factor, density, viscosity in oils:
        z, gas_viscosity, held = _gas_values(gravity, pressure, temperature)
        if held:
            notes.add("gas_viscosity_held_at_edge_of_lee_data")
        if water:
            oil_part = (1.0 - water) * factor
            water_part = water * brine["water_volume_factor_bbl_per_stb"]
            factor = oil_part + water_part
            density = (oil_part * density + water_part * brine["water_density_lb_per_ft3"]) / factor
            viscosity = (oil_part * viscosity + water_part * brine["water_viscosity_cp"]) / factor
            notes.add("water_viscosity_averaged_by_volume")
        points.append(GasLiquidPoint(
            temperature_degf=temperature, pressure_psia=pressure,
            solution_gas_liquid_ratio_scf_stb=dissolved * (1.0 - water),
            liquid_volume_factor_bbl_per_stb=factor, liquid_density_lb_per_ft3=density,
            liquid_viscosity_cp=viscosity, surface_tension_dyn_cm=tension, gas_z_factor=z,
            gas_viscosity_cp=gas_viscosity))
    if any(high - low > _COARSE_STEP_PSI for low, high in zip(pressures, pressures[1:])):
        notes.add("coarse_pressure_grid")
    used += ["sutton_mccain_pseudocriticals", "kareem_2016_z", "lee_gonzalez_eakin_1966"]
    return GasLiquidFluid(
        points=tuple(points), produced_gas_liquid_ratio_scf_stb=ratio * (1.0 - water),
        gas_specific_gravity=gravity, temperatures_degf=temperatures,
        bubblepoint_pressures_psia=tuple(saturation), correlations=tuple(dict.fromkeys(used)),
        spread=tuple(spread.values()), diagnostics=tuple(sorted(notes)))


@dataclass(frozen=True)
class GasLiquidProfilePoint:
    """State of the flow at one depth."""

    md_ft: float
    tvd_ft: float
    temperature_degf: float
    pressure_psia: float
    liquid_holdup: float
    flow_pattern: Literal["liquid", "segregated", "transition", "intermittent", "distributed"]


@dataclass(frozen=True)
class GasLiquidPressure:
    """Pressure at the lower end of the tubing and what makes it up.

    ``bottom_pressure_psia`` and ``bottom_pressure_low_psia`` differ only as in
    :class:`TubingPressure`. ``gas_length_ft`` is the length of pipe with free gas, and
    ``flow_pattern`` is the horizontal pattern from which the correlation reads its holdup, not an
    observation of the well. docs/python-api/tubing.md gives the error measured on published
    wells; it is not an error bar of this result.
    """

    liquid_rate_stb_day: float
    gas_liquid_ratio_scf_stb: float
    gas_specific_gravity: float
    wellhead_pressure_psia: float
    bottom_pressure_psia: float
    bottom_pressure_low_psia: float
    gravity_psi: float
    friction_psi: float
    acceleration_psi: float
    gas_length_ft: float
    step_ft: float
    step_error_psi: float
    profile: tuple[GasLiquidProfilePoint, ...]
    diagnostics: tuple[str, ...]


def _window(value: float, low: float, high: float, field: str, unit: str,
            roundoff: float = 0.0) -> None:
    if not low * (1 - roundoff) <= value <= high * (1 + roundoff):
        raise _rejection("outside_measured_range", field,
                         f"{field} of {value:.6g} {unit} is outside the {low:g} to {high:g} {unit} "
                         "of the measured wells behind this method", value=value, unit=unit,
                         limit=low if value < low else high)


class _GasLiquidGrid(_FluidGrid):
    def bubblepoint(self, temperature: float, ratio: float) -> float:
        """The lowest pressure of the grid at which the liquid holds ``ratio`` of gas."""
        below = None
        for pressure in self.pressures:
            dissolved = self.at(temperature, pressure)[0]
            if dissolved >= ratio:
                if below is None:
                    if dissolved == ratio:
                        return pressure
                    break
                low, held = below
                return low + (pressure - low) * (ratio - held) / (dissolved - held)
            below = pressure, dissolved
        raise _rejection(
            "fluid_outside_grid", "solution_gas_liquid_ratio_scf_stb",
            f"at {temperature:.6g} degF fluid already dissolves more than the produced "
            f"{ratio:g} scf/STB at its lowest pressure, {self.pressures[0]:g} psia: add points "
            "down to the bubblepoint of this liquid",
            value=self.at(temperature, self.pressures[0])[0], unit="scf/STB", limit=ratio)

    def at(self, temperature: float, pressure: float):
        cells = self._cells(temperature, pressure)

        def read(name):
            return sum(w * getattr(p, name) for p, w in cells)

        return (read("solution_gas_liquid_ratio_scf_stb"), read("liquid_volume_factor_bbl_per_stb"),
                read("liquid_density_lb_per_ft3"),
                exp(sum(w * log(p.liquid_viscosity_cp) for p, w in cells)),
                read("surface_tension_dyn_cm"), read("gas_z_factor"), read("gas_viscosity_cp"),
                (bisect_right(self.temperatures, temperature),
                 bisect_right(self.pressures, pressure)))


class _GasLiquidMarch(_March):
    def __init__(self, intervals, grid, rate, wellhead, ratio, gravity):
        super().__init__(intervals, grid, rate, wellhead)
        self.ratio, self.specific_gravity = ratio, gravity

    def gradient(self, interval, md, pressure, laminar_limit):
        _window(pressure, _GL_MINIMUM_WELLHEAD_PSIA, _GL_MAXIMUM_PRESSURE_PSIA,
                "pressure_psia", "psia")
        temperature = interval.temperature(md)
        fluid = self.grid.at(temperature, pressure)
        # More dissolved gas than the well produces: the liquid is above its bubblepoint.
        capped = fluid[0] > self.ratio * (1 + 1e-9)
        if capped:
            fluid = self.grid.at(temperature, self.grid.bubblepoint(temperature, self.ratio))
        dissolved, factor, density, viscosity, tension, z, gas_viscosity, cell = fluid
        rankine = temperature + 459.67
        size = interval.section
        diameter = size.inner_diameter_in / 12.0
        gas_volume = (self.rate * max(self.ratio - dissolved, 0.0) * z
                      * _PSIA_STANDARD / pressure * rankine / _RANKINE_STANDARD)
        state = gas_liquid_gradient(
            liquid_velocity=superficial_velocity(self.rate * factor * FT3_PER_BBL, diameter),
            gas_velocity=superficial_velocity(gas_volume, diameter), liquid_density=density,
            gas_density=_AIR_MOLAR_MASS * self.specific_gravity * pressure
            / (z * _GAS_CONSTANT * rankine),
            liquid_viscosity_cp=viscosity, gas_viscosity_cp=gas_viscosity,
            surface_tension_dyn_cm=tension, pressure_psia=pressure, diameter_ft=diameter,
            relative_roughness=size.roughness_in / size.inner_diameter_in,
            rise=min(1.0, interval.rise), laminar_limit=laminar_limit)
        doubts = {"dissolved_gas_capped_at_ratio"} if capped else set()
        if state.pattern != "liquid" and viscosity > _GL_VISCOUS_CP:
            share = 1.0 - state.liquid_holdup
            if share > _GL_VISCOUS_GAS_SHARE:
                raise _rejection(
                    "outside_measured_range", "liquid_viscosity_cp",
                    f"at {md:.6g} ft the liquid has {viscosity:.4g} cP and gas fills "
                    f"{share:.0%} of the pipe: above {_GL_VISCOUS_CP:g} cP the measured wells "
                    f"reach {_GL_VISCOUS_GAS_SHARE:.0%}", value=viscosity, unit="cP",
                    limit=_GL_VISCOUS_CP)
            doubts.add("viscous_liquid_with_free_gas")
        total = sum(state[:3])
        if not 0 < total < inf or state.acceleration > _GL_MAXIMUM_KINETIC_SHARE * total:
            raise _rejection("outside_measured_range", "acceleration_psi",
                             f"at {md:.6g} ft the flow accelerates too fast for this method",
                             value=pressure, unit="psia")
        return state, frozenset(doubts), (cell, capped, state.branch)


def gas_liquid_pressure(stations: Iterable[Station], sections: Iterable[TubingSection],
                        fluid: Iterable[GasLiquidPoint], *, liquid_rate_stb_day: float,
                        gas_liquid_ratio_scf_stb: float, gas_specific_gravity: float,
                        wellhead_pressure_psia: float,
                        step_tolerance_psi: float) -> GasLiquidPressure:
    """Flowing pressure of gas and liquid at the end of the tubing, from the wellhead down.

    Beggs and Brill (1973) holdup and friction for flow upward. ``gas_liquid_ratio_scf_stb`` is
    all the gas that goes up this tubing, per stock-tank barrel of liquid, at 14.65 psia and
    60 degF. For a well with a pump the end of the tubing is the pump discharge, and gas vented up
    the casing is not part of the ratio.

    It is refused outside the range of the measured wells it was checked on, with a rod string, and
    for viscous liquid with much free gas. Declare the temperature along the well in ``stations``.
    """
    intervals = _intervals(stations, sections)
    grid = _GasLiquidGrid(_records(fluid, GasLiquidPoint, "fluid", "invalid_fluid", 1))
    rate, wellhead, tolerance = _boundary(
        liquid_rate_stb_day, wellhead_pressure_psia, step_tolerance_psi)
    ratio = _number(gas_liquid_ratio_scf_stb, "invalid_rate", "gas_liquid_ratio_scf_stb",
                    "scf/STB", minimum=0)
    gravity = _number(gas_specific_gravity, "invalid_fluid", "gas_specific_gravity", "", above=0)
    _window(gravity, *_GL_GAS_GRAVITY, "gas_specific_gravity", "(air = 1)")
    _window(rate, *_GL_RATE_STB_DAY, "liquid_rate_stb_day", "STB/d")
    _window(ratio, 0.0, _GL_MAXIMUM_RATIO, "gas_liquid_ratio_scf_stb", "scf/STB")
    _window(intervals[-1].bottom.tvd_ft, 0.0, _GL_MAXIMUM_TVD_FT, "tvd_ft", "ft")
    for interval in intervals:
        _window(interval.section.inner_diameter_in, *_GL_DIAMETER_IN, "inner_diameter_in", "in")
        if interval.section.rod_diameter_in:
            raise _rejection("outside_measured_range", "rod_diameter_in",
                             "no measured well behind this method has a rod string",
                             value=interval.section.rod_diameter_in, unit="in", limit=0.0)
        if interval.rise <= 0:
            raise _rejection("invalid_station", "stations",
                             f"from {interval.top.md_ft:g} to {interval.bottom.md_ft:g} ft the "
                             "well does not go down: only flow upward is covered",
                             value=interval.rise)
    march = _GasLiquidMarch(intervals, grid, rate, wellhead, ratio, gravity)
    run, low, step, error = march.solve(tolerance)
    notes = set(run.notes)
    if any(interval.rise < 0.999 for interval in intervals):
        notes.add("deviated_not_checked")
    if intervals[-1].bottom.tvd_ft < _GL_SHALLOWEST_MEASURED_TVD_FT:
        notes.add("shallower_than_measured_wells")
    return GasLiquidPressure(
        liquid_rate_stb_day=rate, gas_liquid_ratio_scf_stb=ratio, gas_specific_gravity=gravity,
        wellhead_pressure_psia=wellhead, bottom_pressure_psia=run.pressure,
        bottom_pressure_low_psia=low, gravity_psi=run.parts[0], friction_psi=run.parts[1],
        acceleration_psi=run.parts[2], gas_length_ft=run.gas_length, step_ft=step,
        step_error_psi=error,
        profile=tuple(GasLiquidProfilePoint(
            **_place(station, pressure), liquid_holdup=state.liquid_holdup,
            flow_pattern=state.pattern) for station, pressure, state in run.profile),
        diagnostics=tuple(sorted(notes)))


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


# Pwh[psig] = C R^n q / S^m, with R in scf/STB, q in STB/d and S in 64ths of an inch: C, n, m and
# the errors on the 485 distinct tests of specs/choke-and-unloading.md (mean absolute, 9 in 10
# within, median with sign; fractions of the measured rate).
_CHOKES = {
    "gilbert_1954": (10.0, 0.546, 1.89, 0.234, 0.358, -0.182),
    "ros_1960": (17.4, 0.5, 2.0, 0.211, 0.475, -0.019),
    "baxendell_1958": (9.56, 0.546, 1.93, 0.2, 0.446, 0.002),
    "achong_1961": (3.82, 0.65, 1.88, 0.201, 0.491, 0.053),
}
_CHOKE_SIZE_64THS = (16.0, 80.0)
_CHOKE_PRESSURE_PSIA = (50.0, 4045.0)
_CHOKE_GLR_SCF_STB = (36.0, 5707.0)
_CHOKE_RATE_STB_DAY = (205.0, 25878.0)
_CRITICAL_PRESSURE_RATIO = 0.588
# A rate or pressure solved from the other returns to a limit only to within roundoff.
_ROUNDOFF = 1e-9


@dataclass(frozen=True)
class ChokeAlternative:
    """The same choke by another correlation."""

    correlation: str
    liquid_rate_stb_day: float
    wellhead_pressure_psia: float


@dataclass(frozen=True)
class ChokeFlow:
    """Critical gas and liquid flow through a wellhead choke.

    One of the rate and the wellhead pressure is the one given; the other is the correlation's.
    The three errors are of the rate on published tests, as fractions of the measured rate; they
    are not an error bar of your well. Under 1000 STB/d they are None: the 14 tests there read
    43 to 92 % high.
    """

    liquid_rate_stb_day: float
    wellhead_pressure_psia: float
    choke_size_64ths: float
    gas_liquid_ratio_scf_stb: float
    correlation: str
    mean_absolute_error_fraction: float | None
    nine_in_ten_error_fraction: float | None
    median_error_fraction: float | None
    alternatives: tuple[ChokeAlternative, ...]
    diagnostics: tuple[str, ...]


def critical_flow_choke(*, correlation: str, choke_size_64ths: float,
                        gas_liquid_ratio_scf_stb: float,
                        wellhead_pressure_psia: float | None = None,
                        liquid_rate_stb_day: float | None = None,
                        downstream_pressure_psia: float | None = None) -> ChokeFlow:
    """Liquid rate from the wellhead pressure through a choke, or the pressure for a rate.

    Give one of ``wellhead_pressure_psia`` and ``liquid_rate_stb_day`` (all liquid, oil and
    water). Name ``correlation``: ``gilbert_1954``, ``ros_1960``, ``baxendell_1958`` or
    ``achong_1961``. They hold for critical flow only: with ``downstream_pressure_psia`` it
    refuses above 0.588 of the wellhead pressure, both absolute; without it nothing checks
    that. On 485 published tests the mean error of the rate was 20-23 %, and Gilbert read low by
    18 % in the middle. Choke 16-80 64ths, 50-4045 psia, 36-5707 scf/STB, 205-25878 STB/d.
    """
    if correlation not in _CHOKES:
        raise _rejection("invalid_option", "correlation", "name one of " + ", ".join(_CHOKES))
    size = _number(choke_size_64ths, "invalid_number", "choke_size_64ths", "64ths in", above=0)
    ratio = _number(gas_liquid_ratio_scf_stb, "invalid_number", "gas_liquid_ratio_scf_stb",
                    "scf/STB", above=0)
    _window(size, *_CHOKE_SIZE_64THS, "choke_size_64ths", "64ths in")
    _window(ratio, *_CHOKE_GLR_SCF_STB, "gas_liquid_ratio_scf_stb", "scf/STB")
    if (wellhead_pressure_psia is None) == (liquid_rate_stb_day is None):
        raise _rejection("invalid_option", "liquid_rate_stb_day",
                         "give wellhead_pressure_psia or liquid_rate_stb_day, one of them")
    pressure = rate = None
    if wellhead_pressure_psia is not None:
        pressure = _number(wellhead_pressure_psia, "invalid_pressure", "wellhead_pressure_psia",
                           "psia", above=0)
        _window(pressure, *_CHOKE_PRESSURE_PSIA, "wellhead_pressure_psia", "psia")
    else:
        rate = _number(liquid_rate_stb_day, "invalid_rate", "liquid_rate_stb_day", "STB/d",
                       above=0)

    def solve(name: str) -> tuple[float, float]:
        constant, exponent, power = _CHOKES[name][:3]
        per_psig = size**power / (constant * ratio**exponent)
        if rate is None:
            return (pressure - _PSIA_STANDARD) * per_psig, pressure
        return rate, rate / per_psig + _PSIA_STANDARD

    flow, wellhead = solve(correlation)
    _window(flow, *_CHOKE_RATE_STB_DAY, "liquid_rate_stb_day", "STB/d", _ROUNDOFF)
    _window(wellhead, *_CHOKE_PRESSURE_PSIA, "wellhead_pressure_psia", "psia", _ROUNDOFF)
    notes = set()
    if downstream_pressure_psia is None:
        notes.add("critical_flow_not_checked")
    else:
        downstream = _number(downstream_pressure_psia, "invalid_pressure",
                             "downstream_pressure_psia", "psia", above=0)
        if downstream > _CRITICAL_PRESSURE_RATIO * wellhead * (1 + _ROUNDOFF):
            raise _rejection("outside_measured_range", "downstream_pressure_psia",
                             f"flow is not critical: {downstream:.6g} psia downstream is above "
                             f"{_CRITICAL_PRESSURE_RATIO:g} of {wellhead:.6g} psia at the "
                             "wellhead", value=downstream, unit="psia",
                             limit=_CRITICAL_PRESSURE_RATIO * wellhead)
    errors = _CHOKES[correlation][3:]
    if flow < 1000 * (1 - _ROUNDOFF):
        # The few tests under 1000 STB/d read far higher than the figures of all of them.
        notes.add("low_rate_tests_read_much_higher")
        errors = (None, None, None)
    alternatives = tuple(ChokeAlternative(name, *solve(name))
                         for name in _CHOKES if name != correlation)
    low, high = _CHOKE_RATE_STB_DAY
    if any(not low * (1 - _ROUNDOFF) <= other.liquid_rate_stb_day <= high * (1 + _ROUNDOFF)
           for other in alternatives):
        notes.add("alternative_outside_tested_rates")
    return ChokeFlow(flow, wellhead, size, ratio, correlation, *errors,
                     alternatives=alternatives, diagnostics=tuple(sorted(notes)))


# v = K sigma^0.25 (rho_liquid - rho_gas)^0.25 / rho_gas^0.5, ft/s, sigma in dyn/cm. K follows
# from the settling of a drop with Weber number 30 and drag coefficient 0.44; Turner raised it 20 %.
_UNLOADING_DIAMETER_IN = (0.5, 13.0)
_DROP_VELOCITY = {"turner_1969": 1.2 * 1.593, "coleman_1991": 1.593}


@dataclass(frozen=True)
class UnloadingRate:
    """Least gas rate that carries drops of liquid up, at the conditions given.

    ``other_gas_rate_mscf_day`` is that of ``other_model``. Neither error was measured here.
    """

    gas_rate_mscf_day: float
    critical_velocity_ft_per_s: float
    model: str
    other_model: str
    other_gas_rate_mscf_day: float
    pressure_psia: float
    temperature_degf: float
    z_factor: float
    gas_density_lb_per_ft3: float


def minimum_unloading_rate(*, model: str, pressure_psia: float, temperature_degf: float,
                           gas_specific_gravity: float, inner_diameter_in: float,
                           liquid_density_lb_per_ft3: float,
                           surface_tension_dyn_cm: float) -> UnloadingRate:
    """Minimum gas rate to lift liquids out of a gas well, Turner or Coleman droplet model.

    Name ``model``: ``turner_1969`` or ``coleman_1991`` (Turner without the 20 % added, proposed
    for low wellhead pressures). Pressure and temperature are usually the wellhead's and the
    diameter that of the tubing where they are (0.5 to 13 in). The liquid's density and surface tension are
    yours: Turner's usual values are 67 lbm/ft3 and 60 dyn/cm for water, 45 and 20 for
    condensate. Z is Kareem's with Sutton's pseudocriticals: dry sweet gas. The rate is
    Mscf/d at 14.65 psia and 60 degF. For vertical or nearly vertical tubing.
    """
    if model not in _DROP_VELOCITY:
        raise _rejection("invalid_option", "model",
                         "name one of " + ", ".join(_DROP_VELOCITY))
    pressure = _number(pressure_psia, "invalid_pressure", "pressure_psia", "psia", above=0)
    temperature = _number(temperature_degf, "invalid_temperature", "temperature_degf", "degF",
                          above=-459.67)
    gravity = _number(gas_specific_gravity, "invalid_fluid", "gas_specific_gravity", "", above=0)
    diameter = _number(inner_diameter_in, "invalid_number", "inner_diameter_in", "in", above=0)
    low, high = _UNLOADING_DIAMETER_IN
    if not low <= diameter <= high:
        millimetres = (f"; {diameter:g} looks like millimetres, that is {diameter / 25.4:.3f} in"
                       if low <= diameter / 25.4 <= high else "")
        raise _rejection("outside_measured_range", "inner_diameter_in",
                         f"inner_diameter_in of {diameter:g} in is outside the {low:g} to {high:g} "
                         f"in of tubing and casing{millimetres}", value=diameter, unit="in",
                         limit=low if diameter < low else high)
    liquid = _number(liquid_density_lb_per_ft3, "invalid_fluid", "liquid_density_lb_per_ft3",
                     "lbm/ft3", minimum=30, maximum=80)
    tension = _number(surface_tension_dyn_cm, "invalid_fluid", "surface_tension_dyn_cm", "dyn/cm",
                      minimum=_GL_TENSION_DYN_CM[0], maximum=_GL_TENSION_DYN_CM[1])
    z = fluids.gas_from_gravity(gas_specific_gravity=gravity, pressure_psia=pressure,
                                temperature_f=temperature).z_factor
    rankine = temperature + 459.67
    density = _AIR_MOLAR_MASS * gravity * pressure / (z * _GAS_CONSTANT * rankine)
    if density >= liquid:
        raise _rejection("invalid_fluid", "liquid_density_lb_per_ft3",
                         "the liquid must be denser than the gas", value=liquid, unit="lbm/ft3")
    other = next(name for name in _DROP_VELOCITY if name != model)
    area = 3.141592653589793 * (diameter / 12.0) ** 2 / 4.0

    def rates(name):
        velocity = (_DROP_VELOCITY[name] * (tension * (liquid - density)) ** 0.25
                    / density**0.5)
        return velocity, (velocity * area * 86400.0 * pressure / z / rankine
                          * _RANKINE_STANDARD / _PSIA_STANDARD / 1000.0)

    velocity, rate = rates(model)
    return UnloadingRate(rate, velocity, model, other, rates(other)[1], pressure, temperature, z,
                         density)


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
    for field, value in (
            ("reservoir_pressure_uncertainty_psi", reservoir_pressure_uncertainty_psi),
            ("bottomhole_pressure_uncertainty_psi", bottomhole_pressure_uncertainty_psi),
            ("rate_uncertainty_fraction", rate_uncertainty_fraction)):
        if value is None:
            raise _rejection("invalid_uncertainty", field,
                             f"{field} must be a number: the corners need the three errors")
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


_public(__name__)


def __getattr__(name):
    _refuse_removed_attribute(__name__, name)
