"""Water influx from a radial aquifer with a sealed outer limit.

``fetkovich_influx`` treats the aquifer as a tank behind a constant productivity index.
``carter_tracy_influx`` uses the aquifer's constant-rate pressure response without
superposition. Both are approximations; the spec states their errors against the exact
solution.
"""
from dataclasses import dataclass, fields
from fractions import Fraction
from math import isfinite, pi

from ._boundary import public as _public
from ._kernels import finite_aquifer as _kernel
from ._validation import _iterable
from .well import _number, _rejection

__stability__ = "stable"

__all__ = [
    "FiniteRadialAquifer", "FetkovichSample", "FetkovichInflux", "fetkovich_influx",
    "CarterTracySample", "CarterTracyInflux", "carter_tracy_influx",
]

# Outer over inner radius, the ranges over which the errors were measured.
_LEAST_RATIO = 2.5
_FETKOVICH_RATIO = 20.0
_CARTER_TRACY_RATIO = 100.0
_TIMES_D = (0.01, 1e6)
# Compressibility times pressure change of a slightly compressible liquid.
_COMPRESSION = 0.1


@dataclass(frozen=True, kw_only=True)
class FiniteRadialAquifer:
    """Homogeneous aquifer between a circular reservoir and a sealed outer circle.

    ``inner_radius_m`` is the reservoir-aquifer boundary and ``outer_radius_m`` the sealed
    limit. ``circle_fraction`` is the open part of the circle: 1 for a full circle.
    ``total_compressibility_per_pa`` is water plus rock.
    """

    permeability_m2: float
    porosity: float
    viscosity_pa_s: float
    total_compressibility_per_pa: float
    thickness_m: float
    inner_radius_m: float
    outer_radius_m: float
    circle_fraction: float

    def __post_init__(self):
        for name, unit, most in (
                ("permeability_m2", "m2", None), ("porosity", "dimensionless", 1.0),
                ("viscosity_pa_s", "Pa*s", None), ("total_compressibility_per_pa", "1/Pa", None),
                ("thickness_m", "m", None), ("inner_radius_m", "m", None),
                ("outer_radius_m", "m", None), ("circle_fraction", "dimensionless", 1.0)):
            value = _number(getattr(self, name), "invalid_aquifer", name, unit, above=0,
                            maximum=most)
            object.__setattr__(self, name, value)
        if self.outer_radius_m <= self.inner_radius_m:
            raise _rejection("invalid_aquifer", "outer_radius_m",
                             f"outer_radius_m must be above inner_radius_m, got "
                             f"{self.outer_radius_m} m and {self.inner_radius_m} m",
                             value=self.outer_radius_m, unit="m", limit=self.inner_radius_m)


@dataclass(frozen=True, kw_only=True)
class FetkovichSample:
    """State at ``time_s``. ``time_over_outer_time`` is t_D / (outer / inner radius)^2."""

    time_s: float
    time_d: float
    time_over_outer_time: float
    boundary_pressure_pa: float
    average_aquifer_pressure_pa: float
    cumulative_influx_m3: float


@dataclass(frozen=True, kw_only=True)
class FetkovichInflux:
    """``capacity_m3_per_pa`` is the water the aquifer gives up per Pa of average pressure.

    ``diagnostics`` holds ``"long_interval"`` when an interval is longer than one outer time.
    """

    aquifer: FiniteRadialAquifer
    initial_pressure_pa: float
    capacity_m3_per_pa: float
    productivity_index_m3_s_pa: float
    time_constant_s: float
    samples: tuple[FetkovichSample, ...]
    diagnostics: tuple[str, ...]


@dataclass(frozen=True, kw_only=True)
class CarterTracySample:
    """State at ``time_s``. The response and its slope are 0 at time 0."""

    time_s: float
    time_d: float
    time_over_outer_time: float
    boundary_pressure_pa: float
    pressure_response_d: float
    pressure_slope_d: float
    cumulative_influx_m3: float


@dataclass(frozen=True, kw_only=True)
class CarterTracyInflux:
    """``influx_constant_m3_per_pa`` is B = 2 pi phi c_t h r_i^2 times the circle fraction."""

    aquifer: FiniteRadialAquifer
    initial_pressure_pa: float
    capacity_m3_per_pa: float
    influx_constant_m3_per_pa: float
    samples: tuple[CarterTracySample, ...]


@dataclass(frozen=True)
class _Case:
    initial: float
    times: tuple[float, ...]
    pressures: tuple[float, ...]
    times_d: tuple[float, ...]
    ratio: float
    constant: float
    capacity: float


def _series(values, field: str, code: str, unit: str) -> tuple[float, ...]:
    return tuple(_number(value, code, f"{field}[{index}]", unit, minimum=0)
                 for index, value in enumerate(_iterable(values, field, code=code)))


def _scale(value: Fraction, name: str) -> float:
    try:
        result = float(value)
    except OverflowError:
        result = 0.0
    if not 1e-290 < result < 1e290:
        raise _rejection("model_range", "aquifer", f"{name} of the aquifer is outside "
                         "floating-point range; check the units of its properties")
    return result


def _case(times_s, pressures_pa, initial_pressure_pa, aquifer, largest_ratio: float) -> _Case:
    if type(aquifer) is not FiniteRadialAquifer:
        raise _rejection("unsupported_aquifer", "aquifer",
                         f"aquifer must be a FiniteRadialAquifer, got {type(aquifer).__name__}. "
                         "Without an outer limit use reservoir.aquifer_influx")
    initial = _number(initial_pressure_pa, "invalid_pressure", "initial_pressure_pa", "Pa",
                      minimum=0)
    times = _series(times_s, "times_s", "invalid_time", "s")
    pressures = _series(pressures_pa, "boundary_pressures_pa", "invalid_pressure", "Pa")
    if not times or times[0] != 0:
        raise _rejection("invalid_time", "times_s", "times_s must start at 0 s", unit="s",
                         limit=0.0)
    if len(pressures) != len(times):
        raise _rejection("invalid_pressure", "boundary_pressures_pa",
                         "boundary_pressures_pa must have one pressure per time, got "
                         f"{len(pressures)} pressures for {len(times)} times", limit=len(times))
    for index in range(1, len(times)):
        if times[index] <= times[index - 1]:
            raise _rejection("invalid_time", f"times_s[{index}]",
                             f"times_s[{index}] must be above {times[index - 1]} s, got "
                             f"{times[index]} s", value=times[index], unit="s",
                             limit=times[index - 1])
    for index, pressure in enumerate(pressures):
        if aquifer.total_compressibility_per_pa * abs(initial - pressure) > _COMPRESSION:
            raise _rejection("invalid_domain", f"boundary_pressures_pa[{index}]",
                             "total_compressibility_per_pa times the change from "
                             f"initial_pressure_pa must be at most {_COMPRESSION}",
                             value=pressure, unit="Pa")
    exact = {f.name: Fraction(getattr(aquifer, f.name)) for f in fields(aquifer)}
    ratio = _scale(exact["outer_radius_m"] / exact["inner_radius_m"], "radius ratio")
    if not _LEAST_RATIO <= ratio <= largest_ratio:
        raise _rejection("invalid_domain", "aquifer",
                         f"outer_radius_m / inner_radius_m must be from {_LEAST_RATIO:g} to "
                         f"{largest_ratio:g} for this method, got {ratio:.6g}", value=ratio,
                         unit="dimensionless",
                         limit=_LEAST_RATIO if ratio < _LEAST_RATIO else largest_ratio)
    storage = (exact["porosity"] * exact["total_compressibility_per_pa"]
               * exact["inner_radius_m"] ** 2)
    time_scale = _scale(storage * exact["viscosity_pa_s"] / exact["permeability_m2"],
                        "time scale")
    constant = _scale(2 * Fraction(pi) * storage * exact["thickness_m"]
                      * exact["circle_fraction"], "influx constant")
    capacity = _scale(Fraction(constant)
                      * ((exact["outer_radius_m"] / exact["inner_radius_m"]) ** 2 - 1) / 2,
                      "capacity")
    times_d = tuple(time / time_scale for time in times)
    if not all(map(isfinite, times_d)):
        raise _rejection("model_range", "times_s", "dimensionless time is outside "
                         "floating-point range")
    return _Case(initial, times, pressures, times_d, ratio, constant, capacity)


def _finite(values: list[float]) -> list[float]:
    if not all(map(isfinite, values)):
        raise _rejection("model_range", "boundary_pressures_pa", "the influx is outside "
                         "floating-point range; check the units of the inputs")
    return values


def fetkovich_influx(times_s: tuple[float, ...], boundary_pressures_pa: tuple[float, ...], *,
                     initial_pressure_pa: float,
                     aquifer: FiniteRadialAquifer) -> FetkovichInflux:
    """Cumulative water influx by Fetkovich's method (1971).

    ``boundary_pressures_pa`` are absolute pressures at the reservoir-aquifer boundary at
    ``times_s``, which start at 0 s. Between two times the boundary is held at the mean of
    the two. The productivity index is 2 pi k h f / (mu (ln(r_o/r_i) - 3/4)), that of
    pseudo-steady flow, so the early transient is not described: the error is large until
    ``time_over_outer_time`` is about 1. ``r_o / r_i`` must be from 2.5 to 20.

    An interval longer than one outer time is reported as ``"long_interval"``. A pressure
    that changes steadily over it gets too little water, up to half after a single interval,
    however late: use ``carter_tracy_influx`` then. For a sudden drop that then holds this
    method is the closer of the two.
    """
    case = _case(times_s, boundary_pressures_pa, initial_pressure_pa, aquifer, _FETKOVICH_RATIO)
    index = _scale(Fraction(case.constant) * Fraction(aquifer.permeability_m2)
                   / (Fraction(aquifer.porosity)
                      * Fraction(aquifer.total_compressibility_per_pa)
                      * Fraction(aquifer.inner_radius_m) ** 2
                      * Fraction(aquifer.viscosity_pa_s)
                      * Fraction(_kernel.fetkovich_resistance(case.ratio))),
                   "productivity index")
    steps = [after - before for before, after in zip(case.times, case.times[1:])]
    drops = [case.initial - (before + (after - before) / 2)
             for before, after in zip(case.pressures, case.pressures[1:])]
    totals = [0.0] + _finite(_kernel.fetkovich(steps, drops, case.capacity, index))
    return FetkovichInflux(
        aquifer=aquifer, initial_pressure_pa=case.initial, capacity_m3_per_pa=case.capacity,
        productivity_index_m3_s_pa=index, time_constant_s=case.capacity / index,
        diagnostics=("long_interval",) if any(
            after - before > case.ratio ** 2
            for before, after in zip(case.times_d, case.times_d[1:])) else (),
        samples=tuple(
            FetkovichSample(time_s=time, time_d=time_d,
                            time_over_outer_time=time_d / case.ratio ** 2,
                            boundary_pressure_pa=pressure,
                            average_aquifer_pressure_pa=case.initial - total / case.capacity,
                            cumulative_influx_m3=total)
            for time, time_d, pressure, total in zip(case.times, case.times_d, case.pressures,
                                                     totals)))


def carter_tracy_influx(times_s: tuple[float, ...], boundary_pressures_pa: tuple[float, ...], *,
                        initial_pressure_pa: float,
                        aquifer: FiniteRadialAquifer) -> CarterTracyInflux:
    """Cumulative water influx by the method of Carter and Tracy (1960).

    The inputs are those of ``fetkovich_influx``. Each interval uses the pressure at its end
    and the pressure response p_D of this sealed aquifer to a constant rate. The method
    follows a sudden or changing pressure only after several intervals: check it by halving
    them. Every time after 0 s needs t_D from 0.01 to 1e6, and ``r_o / r_i`` from 2.5 to 100.
    """
    case = _case(times_s, boundary_pressures_pa, initial_pressure_pa, aquifer,
                 _CARTER_TRACY_RATIO)
    low, high = _TIMES_D
    for index, time_d in enumerate(case.times_d[1:], 1):
        if not low <= time_d <= high:
            raise _rejection("invalid_domain", f"times_s[{index}]",
                             f"times_s[{index}] = {case.times[index]} s is t_D = {time_d:.6g}, "
                             f"expected {low:g} to {high:g}", value=case.times[index], unit="s")
    responses = [_kernel.pressure_and_derivative(time_d, case.ratio)
                 for time_d in case.times_d[1:]]
    drops = [case.initial - pressure for pressure in case.pressures[1:]]
    totals = [0.0] + _finite(_kernel.carter_tracy(list(case.times_d[1:]), drops,
                                                  case.constant, responses))
    return CarterTracyInflux(
        aquifer=aquifer, initial_pressure_pa=case.initial, capacity_m3_per_pa=case.capacity,
        influx_constant_m3_per_pa=case.constant,
        samples=tuple(
            CarterTracySample(time_s=time, time_d=time_d,
                              time_over_outer_time=time_d / case.ratio ** 2,
                              boundary_pressure_pa=pressure, pressure_response_d=response,
                              pressure_slope_d=slope, cumulative_influx_m3=total)
            for time, time_d, pressure, (response, slope), total in zip(
                case.times, case.times_d, case.pressures, [(0.0, 0.0)] + responses, totals)))


_public(__name__)
