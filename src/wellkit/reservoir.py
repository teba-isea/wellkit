"""Closed-tank reservoir physics: well productivity, forecasts, schedules, fits, radial, aquifer responses and influx."""
from dataclasses import dataclass, fields, replace
from fractions import Fraction
from math import isfinite, pi
from typing import Literal, Union

from ._errors import WellkitError, _ValueRejection
from ._validation import _iterable, shown as _shown
from ._kernels.pvt.aquifer_finite_sealed import sealed_annulus_response
from ._kernels.pvt.aquifer_influx import superposed_influx
from ._kernels.pvt.aquifer_rate_pressure import constant_rate_pressure_dimensionless
from ._kernels.pvt.fetkovich_radial import physical_rate as _physical_rate
from ._kernels.pvt.fetkovich_radial import radial_rate as _radial_rate
from ._kernels.pvt.fetkovich_transient import (RadialMeanRate, RadialRate, RadialScales,
                                               RadialSurfaceRate, interval_mean)
from ._kernels.pvt.fractured_linear_pss import FracturedLinearPSS
from ._kernels.pvt.fractured_rectangle_pss import FracturedRectanglePSS
from ._kernels.pvt.horizontal_anisotropic_pss import CenteredAnisotropicHorizontalPSS
from ._kernels.pvt.horizontal_partial_pss import CenteredPartialHorizontalPSS
from ._kernels.pvt.horizontal_pss import CenteredHorizontalPSS
from ._kernels.pvt.physical_typecurve_fit import RateObservation, fit_storage
from ._kernels.pvt.physical_typecurve_joint_fit import fit_productivity_storage
from ._kernels.pvt.physical_typecurve_observables import (
    CumulativeObservation, PressureObservation, fit_cumulative_productivity_storage,
    fit_cumulative_storage, fit_pressure_storage)
from ._kernels.pvt.pressure_schedule import PressureInterval as _Interval
from ._kernels.pvt.pressure_schedule import (ScheduleUnits as _ScheduleUnits,
                                          evaluate_pressure_schedule as _evaluate_pressure_schedule)
from ._kernels.pvt.pss_material_balance import PSSState, pss_material_balance
from ._kernels.pvt.pss_variable import (ConstitutivePoint, VariablePSSResult, VariablePSSState,
                                        variable_pss)
from ._kernels.pvt.tank_wells import ConstantPSS, scaled_names
from ._kernels.pvt.vertical_pss import VerticalPSS
from ._kernels.pvt.vertical_rectangle_pss import CenteredRectanglePSS
from ._kernels.pvt.wd_infinite_pressure import _pressure_step_tolerance, wd_infinite_pressure

from ._warnings import _warn_experimental, _warn_on_experimental_exports

__stability__ = "experimental"

__all__ = [
    "VerticalDisk", "VerticalRectangle", "HorizontalIsotropic", "HorizontalAnisotropic",
    "HorizontalPartial", "FracturedSlabs", "FracturedRectangle", "ConstantProductivity", "Well",
    "Productivity", "PSSState", "ForecastState", "Forecast", "productivity",
    "PressureInterval", "forecast",
    "ConstitutivePoint", "VariablePSSState", "VariablePSSResult", "TabulatedOptions",
    "forecast_tabulated",
    "RateObservation", "PressureObservation", "CumulativeObservation",
    "FitStorage", "FitProductivityAndStorage", "PhysicalFit", "fit",
    "RadialScales", "RadialRate", "RadialSurfaceRate", "RadialMeanRate",
    "radial_rate", "radial_surface_rate", "radial_mean_rate",
    "InfiniteAquifer", "SealedAquifer", "AquiferSample", "AquiferResponse", "aquifer_response",
    "InfiniteRadialAquifer", "AquiferInfluxSample", "AquiferInflux", "aquifer_influx",
]

for _record in (RadialScales, RadialRate, RadialSurfaceRate, RadialMeanRate, ConstitutivePoint,
                VariablePSSState, VariablePSSResult, PSSState, RateObservation,
                PressureObservation, CumulativeObservation):
    _record.__module__ = __name__
    _record.__stability__ = "stable"

_SI = dict(permeability_unit="m2", length_unit="m", viscosity_unit="Pa*s")
_UNITS = dict(pressure_unit="Pa", volume_unit="m3", time_unit="s")


@dataclass(frozen=True, kw_only=True)
class VerticalDisk:
    """Vertical well at the center of a sealed disk, finite well radius.

    A negative ``skin`` may widen the well, ``well_radius_m * exp(-skin)``, to at
    most 0.1 of ``drainage_radius_m``. J is pseudo-steady: at constant bottomhole
    pressure ``forecast`` and ``fit`` decline up to 22 % faster than the true
    late decline.
    """
    __stability__ = "stable"

    permeability_m2: float
    thickness_m: float
    viscosity_pa_s: float
    well_radius_m: float
    drainage_radius_m: float
    skin: float


@dataclass(frozen=True, kw_only=True)
class VerticalRectangle:
    """Small-radius vertical well at the center of a sealed rectangle, aspect 1 to 4.

    A negative ``skin`` may widen the well, ``well_radius_m * exp(-skin)``, to at
    most 0.1 of the equal-area radius. J is pseudo-steady: at constant bottomhole
    pressure the forecast declines faster than the true late decline: 18 % at
    aspect 4 with the widest well accepted.
    """
    __stability__ = "stable"

    permeability_m2: float
    thickness_m: float
    viscosity_pa_s: float
    well_radius_m: float
    side_x_m: float
    side_y_m: float
    skin: float


@dataclass(frozen=True, kw_only=True)
class HorizontalIsotropic:
    """Babu-Odeh centered horizontal well, full penetration, isotropic box."""
    __stability__ = "experimental"

    permeability_m2: float
    viscosity_pa_s: float
    box_x_m: float
    box_y_m: float
    thickness_m: float
    well_length_m: float
    well_radius_m: float


@dataclass(frozen=True, kw_only=True)
class HorizontalAnisotropic:
    """Babu-Odeh centered horizontal well, full penetration, diagonal kx/kz anisotropy."""
    __stability__ = "experimental"

    permeability_x_m2: float
    permeability_z_m2: float
    viscosity_pa_s: float
    box_x_m: float
    box_y_m: float
    thickness_m: float
    well_length_m: float
    well_radius_m: float


@dataclass(frozen=True, kw_only=True)
class HorizontalPartial:
    """Babu-Odeh Case 1 centered isotropic horizontal well, 0.5 <= L/b <= 1."""
    __stability__ = "experimental"

    permeability_m2: float
    viscosity_pa_s: float
    box_x_m: float
    box_y_m: float
    thickness_m: float
    well_length_m: float
    well_radius_m: float


@dataclass(frozen=True, kw_only=True)
class FracturedSlabs:
    """Infinite-conductivity fracture between two equal closed linear slabs.

    J is pseudo-steady: at constant bottomhole pressure ``forecast`` and ``fit``
    decline 21.6 % faster than the true late decline.
    """
    __stability__ = "stable"

    permeability_m2: float
    area_per_side_m2: float
    half_width_m: float
    viscosity_pa_s: float


@dataclass(frozen=True, kw_only=True)
class FracturedRectangle:
    """Finite-conductivity full-span fracture in a closed rectangle."""
    __stability__ = "experimental"

    permeability_m2: float
    fracture_conductivity_m3: float
    half_width_m: float
    half_length_m: float
    thickness_m: float
    viscosity_pa_s: float


@dataclass(frozen=True, kw_only=True)
class ConstantProductivity:
    """A productivity index the caller already knows, in reservoir m3/(Pa*s)."""
    __stability__ = "stable"

    productivity_m3_per_pa_s: float


Well = Union[VerticalDisk, VerticalRectangle, HorizontalIsotropic, HorizontalAnisotropic,
             HorizontalPartial, FracturedSlabs, FracturedRectangle, ConstantProductivity]

_KERNELS = {
    VerticalDisk: (VerticalPSS, dict(context="closed_disk_centered_single_phase_pss", **_SI)),
    VerticalRectangle: (CenteredRectanglePSS, dict(
        context="closed_rectangle_centered_line_source_single_phase_pss", **_SI)),
    HorizontalIsotropic: (CenteredHorizontalPSS, dict(
        context="babu_odeh_1989_centered_isotropic_full_penetration_pss", **_SI)),
    HorizontalAnisotropic: (CenteredAnisotropicHorizontalPSS, dict(
        context="babu_odeh_1989_centered_anisotropic_full_penetration_pss_mean_extrema", **_SI)),
    HorizontalPartial: (CenteredPartialHorizontalPSS, dict(
        context="babu_odeh_1989_case1_centered_isotropic_longitudinal_partial_pss_midpoint", **_SI)),
    FracturedSlabs: (FracturedLinearPSS, dict(
        context="closed_equal_slabs_infinite_conductivity_linear_pss", permeability_unit="m2",
        area_unit="m2", length_unit="m", viscosity_unit="Pa*s")),
    FracturedRectangle: (FracturedRectanglePSS, dict(
        context="closed_rectangle_full_span_finite_conductivity_pss", permeability_unit="m2",
        fracture_conductivity_unit="m3", length_unit="m", viscosity_unit="Pa*s")),
}


def _kernel_well(well):
    try:
        kernel, fixed = _KERNELS[type(well)]
    except KeyError:
        raise WellkitError("unsupported_well") from None
    return kernel(**{f.name: getattr(well, f.name) for f in fields(well)}, **fixed)


@dataclass(frozen=True, kw_only=True)
class Productivity:
    """Pseudo-steady-state productivity of one well spec, with the geometry terms behind it."""
    __stability__ = "stable"

    well: Well
    productivity_m3_per_pa_s: float
    terms: dict[str, float]


@dataclass(frozen=True)
class ForecastState(PSSState):
    """Tank state at one time, with the bottomhole pressure that applies there."""
    __stability__ = "stable"

    bottomhole_pressure_pa: float


@dataclass(frozen=True, kw_only=True)
class Forecast:
    __stability__ = "stable"

    productivity: Productivity
    states: tuple[ForecastState, ...]


def _rejection(code: str, message: str, field: str, **context) -> WellkitError:
    return WellkitError(f"{code}: {message}", code=code, field=field, context=context or None)


def _items(value, code: str, field: str, expected: str, **context):
    try:
        return iter(value)
    except TypeError:
        raise _rejection(code, f"{field} must be {expected}, got {_shown(value)}", field,
                         **context) from None


def _number(value, code: str, field: str, unit: str, *, positive: bool = False,
            minimum: float | None = None) -> float:
    requirement = "> 0" if positive else ">= 0" if minimum == 0 else "of any sign"
    if type(value) in (int, float):
        try:
            result = float(value)
        except OverflowError:
            shown = "an integer outside floating-point range"
        else:
            if (isfinite(result) and not (positive and result <= 0)
                    and not (minimum is not None and result < minimum)):
                return result
            shown = repr(result)
    else:
        shown = f"a {type(value).__name__}"
    context = dict(value=value if type(value) is float and isfinite(value) else None, unit=unit)
    if positive or minimum is not None:
        context["limit"] = 0.0
    raise _rejection(code, f"{field} must be a finite number {requirement} in {unit}, got {shown}",
                     field, **context)


@dataclass(frozen=True)
class PressureInterval:
    """Bottomhole pressure from ``start_s`` to ``stop_s``: a step, or a linear ramp."""
    __stability__ = "stable"

    start_s: float
    stop_s: float
    pressure_start_pa: float
    pressure_stop_pa: float

    def __post_init__(self):
        for name, unit in (("start_s", "s"), ("stop_s", "s"), ("pressure_start_pa", "Pa"),
                           ("pressure_stop_pa", "Pa")):
            _number(getattr(self, name), "invalid_interval", name, unit, minimum=0)
        if not self.start_s < self.stop_s:
            raise _rejection("invalid_interval",
                             f"stop_s must be above start_s = {self.start_s} s, got {self.stop_s} s",
                             "stop_s", value=self.stop_s, unit="s", limit=self.start_s)


def _warn_well(operation: str, well: object) -> None:
    """Warn for the well models that are not stable yet; reject unknown records."""
    if type(well) not in _KERNELS and type(well) is not ConstantProductivity:
        raise _rejection("unsupported_well", "well must be a supported well record, got "
                         f"{type(well).__name__}", "well")
    if type(well).__stability__ == "experimental":
        scope = f"wellkit.reservoir.{operation} with {type(well).__name__}"
        _warn_experimental(f"{scope} is experimental and may change in any minor release.",
                           once=scope, stacklevel=4)


def productivity(well: Well) -> Productivity:
    """Return J in reservoir m³/(Pa·s), with resistance terms for geometry inputs."""
    _warn_well("productivity", well)
    return _productivity(well)


productivity.__stability__ = "stable"


def _productivity(well: Well) -> Productivity:
    if type(well) is ConstantProductivity:
        j = _number(well.productivity_m3_per_pa_s, "invalid_productivity",
                    "well.productivity_m3_per_pa_s", "m3/(Pa*s)", minimum=0)
        return Productivity(well=well, productivity_m3_per_pa_s=j, terms={})
    kernel = _kernel_well(well)
    terms = {f.name: getattr(kernel, f.name) for f in fields(kernel)
             if not f.init and f.name != "productivity_m3_per_pa_s"}
    return Productivity(well=well, productivity_m3_per_pa_s=kernel.productivity_m3_per_pa_s,
                        terms=terms)


def forecast(well: Well, times_s: tuple[float, ...], *, initial_pressure_pa: float,
             bottomhole_pressure_pa: float | tuple[PressureInterval, ...],
             storage_m3_per_pa: float, allow_injection: bool = False,
             at_steps: str = "after") -> Forecast:
    """Closed-tank PSS forecast with the well's constant J and a constant storage S.

    ``bottomhole_pressure_pa`` is one constant pressure, or contiguous
    ``PressureInterval`` steps and ramps that start at 0 s and cover every time.
    A bottomhole pressure above the tank pressure is rejected unless
    ``allow_injection`` is true. At a time where the pressure steps, ``at_steps``
    picks the rate just ``"after"`` or just ``"before"`` it.

    J from a well geometry is pseudo-steady. At constant bottomhole pressure the
    forecast declines faster than the true late decline: up to 22 % for
    ``VerticalDisk`` and ``FracturedSlabs``, and 18 % for a ``VerticalRectangle``
    of aspect 4 with the widest well accepted.
    """
    _warn_well("forecast", well)
    j = _productivity(well)
    initial = _number(initial_pressure_pa, "invalid_pressure", "initial_pressure_pa", "Pa",
                      minimum=0)
    storage = _number(storage_m3_per_pa, "invalid_storage", "storage_m3_per_pa", "m3/Pa",
                      positive=True)
    if type(allow_injection) is not bool:
        raise _rejection("invalid_option", "allow_injection must be true or false, got "
                         f"{_shown(allow_injection)}", "allow_injection", limit=[True, False])
    if at_steps not in ("after", "before"):
        raise _rejection("invalid_option", 'at_steps must be "after" or "before", got '
                         f"{_shown(at_steps)}", "at_steps", limit=["after", "before"])
    times = tuple(_number(value, "invalid_time", f"times_s[{index}]", "s", minimum=0)
                  for index, value in enumerate(
        _items(times_s, "invalid_time", "times_s", "a sequence of times in s", unit="s")))
    if type(bottomhole_pressure_pa) in (int, float):
        flowing = _number(bottomhole_pressure_pa, "invalid_pressure", "bottomhole_pressure_pa",
                          "Pa", minimum=0)
        if flowing <= initial:
            try:
                states = pss_material_balance(
                    times, initial_pressure_pa=initial, bottomhole_pressure_pa=flowing,
                    storage_m3_per_pa=storage, productivity_m3_per_pa_s=j.productivity_m3_per_pa_s,
                    **_UNITS)
            except WellkitError as exc:
                if exc.code != "model_range":
                    raise
                raise _rejection("model_range", "J or S times the pressure drawdown is outside "
                                 "floating-point range; rescale the inputs",
                                 "storage_m3_per_pa") from None
            return Forecast(productivity=j, states=tuple(
                ForecastState(state.time_s, state.average_pressure_pa, state.rate_m3_per_s,
                              state.cumulative_m3, flowing) for state in states))
        if not allow_injection:
            raise _rejection(
                "invalid_pressure", f"bottomhole_pressure_pa must be at most initial_pressure_pa "
                f"= {initial} Pa, got {flowing} Pa; set allow_injection=true to inject",
                "bottomhole_pressure_pa", value=flowing, unit="Pa", limit=initial)
        intervals = (PressureInterval(0.0, max(times, default=0.0) or 1.0, flowing, flowing),)
    else:
        intervals = _intervals(bottomhole_pressure_pa)
    return Forecast(productivity=j, states=_scheduled(
        times, intervals, initial, storage, j.productivity_m3_per_pa_s, allow_injection, at_steps))


forecast.__stability__ = "stable"


def _intervals(value) -> tuple[PressureInterval, ...]:
    field = "bottomhole_pressure_pa"
    if isinstance(value, (str, bytes)) or not hasattr(value, "__iter__"):
        raise _rejection("invalid_pressure", f"{field} must be a number in Pa or a sequence of "
                         f"PressureInterval, got a {type(value).__name__}", field, unit="Pa")
    intervals = tuple(value)
    if not intervals:
        raise _rejection("invalid_schedule", f"{field} needs at least one PressureInterval", field)
    end = 0.0
    for index, interval in enumerate(intervals):
        if type(interval) is not PressureInterval:
            raise _rejection("invalid_schedule", f"{field}[{index}] must be a PressureInterval, "
                             f"got a {type(interval).__name__}", f"{field}[{index}]")
        if interval.start_s != end:
            raise _rejection("invalid_schedule", f"{field}[{index}].start_s must be {end} s, the "
                             "end of the previous interval (0 s for the first), got "
                             f"{interval.start_s} s", f"{field}[{index}].start_s",
                             value=interval.start_s, unit="s", limit=end)
        end = float(interval.stop_s)
    return intervals


def _scheduled(times, intervals, initial, storage, productivity, allow_injection, at_steps):
    end = float(intervals[-1].stop_s)
    queries = []
    for index, time in enumerate(times):
        if time > end:
            raise _rejection("outside_schedule", f"times_s[{index}] must be at most {end} s, the "
                             f"end of the last interval, got {time} s; extend the schedule",
                             f"times_s[{index}]", value=time, unit="s", limit=end)
        after = time == 0 or (at_steps == "after" and time != end)
        queries.append((time, "right" if after else "left"))
    try:
        result = _evaluate_pressure_schedule(
            initial_pressure=initial, storage=storage, productivity=productivity,
            intervals=[_Interval(i.start_s, i.stop_s, i.pressure_start_pa, i.pressure_stop_pa)
                       for i in intervals],
            kind="linear", queries=queries, units=_ScheduleUnits("m3", "s", "Pa"),
            flow_mode="signed" if allow_injection else "production_only")
    except WellkitError as exc:
        reason, field = str(exc), "bottomhole_pressure_pa"
        if reason in ("negative_differential", "scaled_duration_out_of_range"):
            index, value = exc.context["interval"], exc.context["value"]
            field = f"{field}[{index}]"
        if reason == "negative_differential":
            limit = exc.context["limit"]
            raise _rejection("negative_differential", f"in {field} the bottomhole pressure "
                             f"{value} Pa is above the tank pressure {limit} Pa; lower it or set "
                             "allow_injection=true", field, value=value, unit="Pa",
                             limit=limit) from None
        if reason == "scaled_duration_out_of_range":
            raise _rejection("scaled_duration_out_of_range", f"{field} lasts {value:g} S/J, more "
                             "than 10000; shorten or split it", field, value=value, unit="S/J",
                             limit=10000) from None
        raise _rejection("result_out_of_range", "a result is outside floating-point range; "
                         "rescale the inputs", field) from None
    return tuple(ForecastState(state.time, state.reservoir_pressure, state.rate,
                               state.cumulative, state.flowing_pressure)
                 for state in result.states)


@dataclass(frozen=True, kw_only=True)
class TabulatedOptions:
    """Calculation settings of ``forecast_tabulated``.

    A time converges when its error is at most ``time_atol_s + time_rtol * t`` and
    the pressure bracket is at most ``pressure_atol_pa + pressure_rtol * p_initial``.
    ``max_evaluations`` counts S/J evaluations over the whole call, ``max_depth``
    (1 to 40) the quadrature subdivisions and ``max_iter`` the steps of each time.
    """
    __stability__ = "stable"

    time_atol_s: float = 1e-10
    time_rtol: float = 1e-11
    pressure_atol_pa: float = 1e-8
    pressure_rtol: float = 1e-11
    max_evaluations: int = 30000
    max_depth: int = 20
    max_iter: int = 100


def forecast_tabulated(times_s: tuple[float, ...], *, table: tuple[ConstitutivePoint, ...],
                       initial_pressure_pa: float, bottomhole_pressure_pa: float,
                       inventory_reference_pressure_pa: float,
                       options: TabulatedOptions = TabulatedOptions()) -> VariablePSSResult:
    """Closed tank with piecewise-linear S(p) and J(p) tables at constant pwf.

    Returns one state per requested time, or raises ``WellkitError`` naming what to change.
    """
    if type(options) is not TabulatedOptions:
        raise _rejection("invalid_options", "options must be a TabulatedOptions, got "
                         f"{type(options).__name__}", "options")
    return variable_pss(
        times_s, table=table, initial_pressure_pa=initial_pressure_pa,
        bottomhole_pressure_pa=bottomhole_pressure_pa,
        inventory_reference_pressure_pa=inventory_reference_pressure_pa, volume_basis="reservoir",
        **_UNITS, **{f.name: getattr(options, f.name) for f in fields(options)})


forecast_tabulated.__stability__ = "stable"


@dataclass(frozen=True, kw_only=True)
class FitStorage:
    """Fit storage S only; J stays fixed by the well."""
    __stability__ = "stable"

    storage_bounds_m3_per_pa: tuple[float, float]


@dataclass(frozen=True, kw_only=True)
class FitProductivityAndStorage:
    """Fit J and S together; J moves through the well's permeability."""
    __stability__ = "stable"

    productivity_bounds_m3_per_pa_s: tuple[float, float]
    storage_bounds_m3_per_pa: tuple[float, float]


@dataclass(frozen=True, kw_only=True)
class PhysicalFit:
    __stability__ = "stable"

    observable: str
    fitted_parameters: tuple[str, ...]
    well: Well
    productivity_m3_per_pa_s: float
    storage_m3_per_pa: float
    decay_per_s: float
    observations: tuple[RateObservation | PressureObservation | CumulativeObservation, ...]
    excluded_count: int
    modeled_states: tuple[PSSState, ...]
    residuals: tuple[float, ...]
    residual_unit: str
    sse: float
    rmse: float
    active_bounds: tuple[str, ...]
    relative_sensitivity_min: float
    relative_sensitivity_max: float
    informative: bool
    status: str
    evaluations: int


_OBSERVATIONS = {
    RateObservation: ("rate_m3_per_s", "m3/s"),
    PressureObservation: ("average_pressure_pa", "Pa"),
    CumulativeObservation: ("cumulative_m3", "m3"),
}


def _observed(observations, fit_start_s: float, fit_stop_s: float, minimum: int) -> tuple:
    rows = tuple(_items(observations, "invalid_observation", "observations",
                        "a sequence of observations"))
    if not rows:
        raise _rejection("insufficient_observations",
                         f"observations needs at least {minimum} selected rows, got 0",
                         "observations", value=0, limit=minimum)
    kind = type(rows[0])
    if kind not in _OBSERVATIONS:
        raise _rejection("invalid_observation", "observations[0] must be a RateObservation, "
                         "PressureObservation or CumulativeObservation, got a "
                         f"{kind.__name__}", "observations[0]")
    name, unit = _OBSERVATIONS[kind]
    seen, selected = set(), 0
    for index, row in enumerate(rows):
        label = f"observations[{index}]"
        if type(row) is not kind:
            raise _rejection("invalid_observation", f"{label} must be a {kind.__name__} like the "
                             f"first row, got a {type(row).__name__}", label)
        time = _number(row.time_s, "invalid_time", f"{label}.time_s", "s", positive=True)
        if time in seen:
            raise _rejection("duplicate_time", f"{label}.time_s repeats {time} s; keep one row "
                             "per time", f"{label}.time_s", value=time, unit="s")
        seen.add(time)
        if type(row.selected) is not bool:
            raise _rejection("invalid_selection", f"{label}.selected must be true or false, "
                             f"got {_shown(row.selected)}", f"{label}.selected",
                             limit=[True, False])
        value = getattr(row, name)
        if value is not None:
            _number(value, "invalid_rate" if kind is RateObservation else "invalid_value",
                    f"{label}.{name}", unit, minimum=0)
            selected += row.selected and fit_start_s <= time < fit_stop_s
    if not minimum <= selected <= 1024:
        code = "history_limit" if selected > 1024 else "insufficient_observations"
        limit = 1024 if selected > 1024 else minimum
        raise _rejection(code, f"the fit needs {minimum} to 1024 selected rows with a value and "
                         f"fit_start_s <= time_s < fit_stop_s, got {selected}", "observations",
                         value=selected, limit=limit)
    return rows


def _bounds(values, field: str, unit: str) -> tuple[float, float]:
    if type(values) not in (tuple, list) or len(values) != 2:
        raise _rejection("invalid_bounds", f"{field} must be a (low, high) pair in {unit}", field,
                         unit=unit)
    low, high = (_number(value, "invalid_bounds", f"{field}[{index}]", unit, positive=True)
                 for index, value in enumerate(values))
    if not low < high:
        raise _rejection("invalid_bounds", f"{field} must have low < high, got {low} and {high} "
                         f"{unit}", field, value=high, unit=unit, limit=low)
    return low, high


def fit(observations: tuple[RateObservation | PressureObservation | CumulativeObservation, ...], *,
        well: Well, parameters: FitStorage | FitProductivityAndStorage,
        initial_pressure_pa: float, bottomhole_pressure_pa: float,
        fit_start_s: float, fit_stop_s: float) -> PhysicalFit:
    """Bounded least-squares fit of the closed tank at constant bottomhole pressure.

    The observation type picks rate, average reservoir pressure or cumulative
    volume. ``parameters`` picks S alone, with J from the well, or J and S.

    The model keeps the pseudo-steady J at constant bottomhole pressure, where it
    declines faster than the true late decline: up to 22 % for ``VerticalDisk``
    and ``FracturedSlabs``, and 18 % for a ``VerticalRectangle`` of aspect 4 with
    the widest well accepted. Fitted values carry that bias.
    """
    _warn_well("fit", well)
    fitted = type(parameters)
    if fitted not in (FitStorage, FitProductivityAndStorage):
        raise _rejection("unsupported_fit", "parameters must be FitStorage or "
                         f"FitProductivityAndStorage, got a {fitted.__name__}", "parameters")
    start = _number(fit_start_s, "invalid_window", "fit_start_s", "s", minimum=0)
    stop = _number(fit_stop_s, "invalid_window", "fit_stop_s", "s", positive=True)
    if not start < stop:
        raise _rejection("invalid_window", f"fit_stop_s must be above fit_start_s = {start} s, "
                         f"got {stop} s", "fit_stop_s", value=stop, unit="s", limit=start)
    joint = fitted is FitProductivityAndStorage
    rows = _observed(observations, start, stop, 4 if joint else 3)
    observed = type(rows[0])
    if observed is PressureObservation and joint:
        raise _rejection("unsupported_fit", "average pressure depends only on J/S, so it cannot "
                         "give J and S; use FitStorage, or rate or cumulative observations",
                         "parameters")
    initial = _number(initial_pressure_pa, "invalid_pressure", "initial_pressure_pa", "Pa",
                      minimum=0)
    bottom = _number(bottomhole_pressure_pa, "invalid_pressure", "bottomhole_pressure_pa", "Pa",
                     minimum=0)
    equal_allowed = observed is RateObservation and not joint
    if not (bottom < initial or equal_allowed and bottom == initial):
        relation = "at most" if equal_allowed else "below"
        raise _rejection("invalid_pressure", f"bottomhole_pressure_pa must be {relation} "
                         f"initial_pressure_pa = {initial} Pa, got {bottom} Pa",
                         "bottomhole_pressure_pa", value=bottom, unit="Pa", limit=initial)
    storage = _bounds(parameters.storage_bounds_m3_per_pa,
                      "parameters.storage_bounds_m3_per_pa", "m3/Pa")
    if joint:
        productivity_bounds = _bounds(parameters.productivity_bounds_m3_per_pa_s,
                                      "parameters.productivity_bounds_m3_per_pa_s", "m3/(Pa*s)")
    if joint or observed is not RateObservation:
        highest = productivity_bounds[1] if joint else None
        if highest is None:
            highest = _productivity(well).productivity_m3_per_pa_s
        last = max((float(row.time_s) for row in rows if start <= row.time_s < stop), default=0.0)
        decayed = Fraction(highest)*Fraction(last)/Fraction(storage[0])
        if decayed > 10**6:
            raise _rejection("numerical_domain", "the highest J times the last fitted time over the "
                             "lowest storage bound must be at most 1e6; raise the lower storage "
                             "bound, lower the productivity bound or shorten the window",
                             "parameters", limit=10**6)
    if type(well) is ConstantProductivity:
        given = _productivity(well).productivity_m3_per_pa_s
        if given == 0 and not joint:
            raise _rejection("invalid_productivity", "well.productivity_m3_per_pa_s must be > 0 "
                             "to fit S", "well.productivity_m3_per_pa_s", value=0.0,
                             unit="m3/(Pa*s)", limit=0.0)
        kernel = ConstantPSS(given)
    else:
        kernel = _kernel_well(well)
    common = dict(geometry=kernel, initial_pressure_pa=initial, bottomhole_pressure_pa=bottom,
                  fit_start_s=start, fit_stop_s=stop, storage_unit="m3/Pa", **_UNITS)
    try:
        if observed is RateObservation and not joint:
            r = fit_storage(rows, bounds_m3_per_pa=storage, rate_unit="m3/s", **common)
            active = (("S_lower",) if r.at_lower_bound else ()) + (
                ("S_upper",) if r.at_upper_bound else ())
            j = kernel.productivity_m3_per_pa_s
            return PhysicalFit(
                observable="rate_m3_per_s", fitted_parameters=("S",), well=well,
                productivity_m3_per_pa_s=j, storage_m3_per_pa=r.storage_m3_per_pa,
                decay_per_s=j/r.storage_m3_per_pa, observations=r.observations,
                excluded_count=r.excluded_count, modeled_states=r.modeled_states,
                residuals=r.residuals_m3_per_s, residual_unit="m3/s", sse=r.sse_m6_per_s2,
                rmse=r.rmse_m3_per_s, active_bounds=active,
                relative_sensitivity_min=r.rms_log_storage_sensitivity,
                relative_sensitivity_max=r.rms_log_storage_sensitivity, informative=r.informative,
                status="active_bounds" if r.status in ("lower_bound", "upper_bound") else r.status,
                evaluations=r.evaluations)
        if observed is RateObservation:
            r = fit_productivity_storage(
                rows, productivity_bounds=productivity_bounds, storage_bounds=storage,
                rate_unit="m3/s", productivity_unit="m3/(Pa*s)", **common)
            residuals, unit, sse, rmse = (r.residuals_m3_per_s, "m3/s", r.sse_m6_per_s2,
                                          r.rmse_m3_per_s)
            observable = "rate_m3_per_s"
        else:
            if observed is PressureObservation:
                r = fit_pressure_storage(rows, storage_bounds=storage,
                                         pressure_basis="absolute_reservoir_average", **common)
            elif joint:
                r = fit_cumulative_productivity_storage(
                    rows, productivity_bounds=productivity_bounds, storage_bounds=storage,
                    productivity_unit="m3/(Pa*s)", volume_basis="reservoir_reference",
                    cumulative_origin="model_time_zero", **common)
            else:
                r = fit_cumulative_storage(
                    rows, storage_bounds=storage, volume_basis="reservoir_reference",
                    cumulative_origin="model_time_zero", **common)
            residuals, unit, sse, rmse, observable = (r.residuals, r.residual_unit, r.sse,
                                                      r.rmse, r.observable)
    except WellkitError as exc:
        advice = ("floating-point range; narrow the storage and productivity bounds or rescale "
                  "the data")
        if exc.code == "metric_range":
            raise _rejection("metric_range", "the squared residuals are outside " + advice,
                             "observations") from None
        if exc.code in ("numerical_domain", "model_range"):
            raise _rejection("numerical_domain", "the observations, pressures and bounds give "
                             "numbers outside " + advice, "parameters") from None
        raise
    fitted_well = well
    if joint:
        fitted_well = replace(well, **{name: getattr(r.geometry, name)
                                       for name in scaled_names(kernel)})
    return PhysicalFit(
        observable=observable, fitted_parameters=("J", "S") if joint else ("S",),
        well=fitted_well,
        productivity_m3_per_pa_s=r.productivity_m3_per_pa_s, storage_m3_per_pa=r.storage_m3_per_pa,
        decay_per_s=r.decay_per_s, observations=r.observations, excluded_count=r.excluded_count,
        modeled_states=r.modeled_states, residuals=residuals, residual_unit=unit, sse=sse,
        rmse=rmse, active_bounds=r.active_bounds,
        relative_sensitivity_min=r.relative_sensitivity_min,
        relative_sensitivity_max=r.relative_sensitivity_max, informative=r.informative,
        status=r.status, evaluations=r.evaluations)


fit.__stability__ = "stable"


def radial_surface_rate(elapsed_s: float, *, scales: RadialScales,
                        relative_tolerance: float = 1e-8,
                        max_evaluations: int = 20000) -> RadialSurfaceRate:
    """Surface rate in m3/s of a well at constant bottomhole pressure, at an elapsed time.

    Finite well radius, infinite reservoir, no skin or storage. The time since the
    pressure step must give t_D = elapsed_s / scales.time_scale_s in [0.01, 1e6].
    """
    return _physical_rate(scales, elapsed_s, relative_tolerance=relative_tolerance,
                          max_evaluations=max_evaluations)


radial_surface_rate.__stability__ = "stable"


def radial_rate(time_d: float, *, relative_tolerance: float = 1e-8,
                max_evaluations: int = 20000) -> RadialRate:
    """Dimensionless rate q_D of the same solution, for 0.01 <= t_D <= 1e6."""
    return _radial_rate(time_d, relative_tolerance=relative_tolerance,
                        max_evaluations=max_evaluations)


radial_rate.__stability__ = "stable"


def radial_mean_rate(start_time_d: float, stop_time_d: float, *, relative_tolerance: float = 1e-8,
                     max_evaluations: int = 20000) -> RadialMeanRate:
    """Mean q_D over [start_time_d, stop_time_d] with both ends in [1, 1e6]."""
    return interval_mean(start_time_d, stop_time_d, relative_tolerance=relative_tolerance,
                         max_evaluations=max_evaluations)


radial_mean_rate.__stability__ = "stable"


@dataclass(frozen=True, kw_only=True)
class InfiniteAquifer:
    """Infinite radial exterior. The controls apply to the pressure-step mesh solve only."""
    __stability__ = "stable"

    relative_tolerance: float = 1e-4
    max_cells: int = 2048


@dataclass(frozen=True, kw_only=True)
class SealedAquifer:
    """Sealed radial annulus with outer/inner radius ratio 1.5 to 3."""
    __stability__ = "stable"

    radius_ratio: float
    absolute_tolerance: float = 3e-5
    relative_tolerance: float = 1e-5
    max_cells: int = 1024
    max_modes: int = 128


@dataclass(frozen=True, kw_only=True)
class AquiferSample:
    __stability__ = "stable"

    time_d: float
    response_d: float


@dataclass(frozen=True, kw_only=True)
class AquiferResponse:
    __stability__ = "stable"

    inner_boundary: str
    exterior: InfiniteAquifer | SealedAquifer
    quantity: str
    samples: tuple[AquiferSample, ...]
    mesh_change_d: float | None


_QUANTITY = {"pressure_step": "cumulative_influx_d", "constant_rate": "pressure_drop_d"}


def aquifer_response(times_d: tuple[float, ...], *,
                     inner_boundary: Literal["pressure_step", "constant_rate"],
                     exterior: InfiniteAquifer | SealedAquifer) -> AquiferResponse:
    """Dimensionless aquifer response at unit inner radius.

    ``"pressure_step"`` gives the cumulative influx W_D for a unit pressure drop,
    ``"constant_rate"`` the inner pressure drop p_D for a unit rate.
    """
    if not isinstance(inner_boundary, str) or inner_boundary not in _QUANTITY:
        raise _ValueRejection("unsupported_inner_boundary", "inner_boundary", inner_boundary,
                              "pressure_step or constant_rate")
    if type(exterior) is InfiniteAquifer and inner_boundary == "pressure_step":
        _pressure_step_tolerance(exterior.relative_tolerance, exterior.max_cells)
    try:
        times = tuple(times_d)
    except TypeError as exc:
        raise _ValueRejection("invalid_iterable", "times_d", times_d,
                              "an iterable of dimensionless times") from exc
    if type(exterior) is SealedAquifer:
        r = sealed_annulus_response(times, radius_ratio=exterior.radius_ratio, mode=inner_boundary,
                                    atol=exterior.absolute_tolerance, rtol=exterior.relative_tolerance,
                                    max_cells=exterior.max_cells, max_modes=exterior.max_modes)
        pairs, change = [(s.time_D, s.response_D) for s in r.samples], r.mesh_change_D
    elif type(exterior) is InfiniteAquifer and inner_boundary == "pressure_step":
        rows = [wd_infinite_pressure(t, relative_tolerance=exterior.relative_tolerance,
                                     max_cells=exterior.max_cells) for t in times]
        pairs = [(row.t_d, row.wd) for row in rows]
        change = max((row.absolute_mesh_change for row in rows), default=0.0)
    elif type(exterior) is InfiniteAquifer:
        if exterior != InfiniteAquifer():
            raise _ValueRejection("controls_not_used", "exterior", exterior,
                                  "default InfiniteAquifer controls for constant rate")
        values = [constant_rate_pressure_dimensionless(t) for t in times]
        pairs = [(float(t), v) for t, v in zip(times, values)]
        change = None
    else:
        raise _ValueRejection("unsupported_exterior", "exterior", exterior,
                              "an InfiniteAquifer or SealedAquifer")
    return AquiferResponse(inner_boundary=inner_boundary, exterior=exterior,
                           quantity=_QUANTITY[inner_boundary],
                           samples=tuple(AquiferSample(time_d=t, response_d=v) for t, v in pairs),
                           mesh_change_d=change)


aquifer_response.__stability__ = "stable"


@dataclass(frozen=True, kw_only=True)
class InfiniteRadialAquifer:
    """Homogeneous aquifer around a circular reservoir, with no outer limit.

    ``inner_radius_m`` is the radius of the reservoir-aquifer boundary.
    ``circle_fraction`` is the open part of that circle: 1 for a full circle,
    0.5 for a reservoir against a straight sealing fault.
    ``total_compressibility_per_pa`` is water plus rock.
    """
    __stability__ = "stable"

    permeability_m2: float
    porosity: float
    viscosity_pa_s: float
    total_compressibility_per_pa: float
    thickness_m: float
    inner_radius_m: float
    circle_fraction: float

    def __post_init__(self):
        for name, unit in (("permeability_m2", "m2"), ("porosity", "dimensionless"),
                           ("viscosity_pa_s", "Pa*s"), ("total_compressibility_per_pa", "1/Pa"),
                           ("thickness_m", "m"), ("inner_radius_m", "m"),
                           ("circle_fraction", "dimensionless")):
            value = _number(getattr(self, name), "invalid_aquifer", name, unit, positive=True)
            if unit == "dimensionless" and value > 1:
                raise _rejection("invalid_aquifer", f"{name} must be above 0 and at most 1, "
                                 f"got {value}", name, value=value, unit=unit, limit=1.0)
            object.__setattr__(self, name, value)


@dataclass(frozen=True, kw_only=True)
class AquiferInfluxSample:
    """Water that has entered the reservoir up to ``time_s``, at reservoir conditions."""
    __stability__ = "stable"

    time_s: float
    time_d: float
    boundary_pressure_pa: float
    cumulative_influx_m3: float


@dataclass(frozen=True, kw_only=True)
class AquiferInflux:
    __stability__ = "stable"

    aquifer: InfiniteRadialAquifer
    initial_pressure_pa: float
    influx_constant_m3_per_pa: float
    samples: tuple[AquiferInfluxSample, ...]


def aquifer_influx(times_s: tuple[float, ...], boundary_pressures_pa: tuple[float, ...], *,
                   initial_pressure_pa: float, aquifer: InfiniteRadialAquifer) -> AquiferInflux:
    """Cumulative water influx from an infinite radial aquifer under a pressure history.

    ``boundary_pressures_pa`` are absolute pressures at the reservoir-aquifer
    boundary at ``times_s``, which start at 0 s. Before 0 s the aquifer is at rest at
    ``initial_pressure_pa``. A first pressure below it is a sudden step at 0 s. With
    varying pressures that step goes to the mean pressure of the first interval.

    Between two times the pressure is held at the mean of its two ends, and the
    steps are superposed (van Everdingen and Hurst, 1949). In a steady decline this
    gives too little water: up to 25 % at the end of the first interval, falling as
    intervals accumulate. Interpolate the pressures to shorter intervals to see
    whether the answer moves. The arithmetic itself is within 4e-5 of the sum of the
    absolute contributions of the steps.

    The result does not say whether the aquifer is infinite, radial or large enough,
    and no input can show when its outer limit is felt. Once a sealed limit is felt the
    influx is too high. For a finite aquifer use ``forecast`` with ``ConstantProductivity``. The
    pressure is that of the original boundary, not the average reservoir pressure.
    Negative influx is water returned to the aquifer.
    """
    if type(aquifer) is not InfiniteRadialAquifer:
        raise _rejection("unsupported_aquifer", "aquifer must be an InfiniteRadialAquifer, got "
                         f"{type(aquifer).__name__}. For a finite aquifer use reservoir.forecast "
                         "with ConstantProductivity", "aquifer")
    initial = _number(initial_pressure_pa, "invalid_pressure", "initial_pressure_pa", "Pa",
                      minimum=0)
    times = tuple(_number(value, "invalid_time", f"times_s[{index}]", "s", minimum=0)
                  for index, value in enumerate(
        _items(times_s, "invalid_time", "times_s", "a sequence of times in s", unit="s")))
    pressures = tuple(_number(value, "invalid_pressure", f"boundary_pressures_pa[{index}]", "Pa",
                              minimum=0)
                      for index, value in enumerate(
        _items(boundary_pressures_pa, "invalid_pressure", "boundary_pressures_pa",
               "a sequence of pressures in Pa", unit="Pa")))
    if not times or times[0] != 0:
        raise _rejection("invalid_time", "times_s must start at 0 s, got "
                         f"{f'{times[0]} s' if times else 'no times'}", "times_s", unit="s",
                         limit=0.0)
    if len(pressures) != len(times):
        raise _rejection("invalid_pressure", "boundary_pressures_pa must have one pressure per "
                         f"time, got {len(pressures)} pressures for {len(times)} times",
                         "boundary_pressures_pa", limit=len(times))
    for index in range(1, len(times)):
        if times[index] <= times[index - 1]:
            raise _rejection("invalid_time", f"times_s[{index}] must be above times_s[{index - 1}] "
                             f"= {times[index - 1]} s, got {times[index]} s", f"times_s[{index}]",
                             value=times[index], unit="s", limit=times[index - 1])
    compressibility = aquifer.total_compressibility_per_pa
    for index, pressure in enumerate(pressures):
        if compressibility * abs(initial - pressure) > 0.1:
            raise _rejection(
                "invalid_domain", f"boundary_pressures_pa[{index}] = {pressure} Pa: "
                "total_compressibility_per_pa times its change from initial_pressure_pa must be "
                "at most 0.1 for a slightly compressible aquifer",
                f"boundary_pressures_pa[{index}]", value=pressure, unit="Pa")
    exact = {f.name: Fraction(getattr(aquifer, f.name)) for f in fields(aquifer)}
    storage = (exact["porosity"] * exact["total_compressibility_per_pa"]
               * exact["inner_radius_m"] ** 2)
    scale = _influx_scale(storage * exact["viscosity_pa_s"] / exact["permeability_m2"],
                          "time_scale_s")
    constant = _influx_scale(2 * Fraction(pi) * storage * exact["thickness_m"]
                             * exact["circle_fraction"], "influx_constant_m3_per_pa")
    for index in range(1, len(times)):
        interval_d, elapsed_d = (times[index] - times[index - 1]) / scale, times[index] / scale
        if interval_d < 1e-8 or elapsed_d > 1e6:
            raise _rejection(
                "invalid_domain", f"times_s[{index}] = {times[index]} s: the interval before it "
                f"is t_D = {interval_d:.6g} and the time since 0 s is t_D = {elapsed_d:.6g}. "
                "Expected intervals of at least 1e-8 and times of at most 1e6, that is "
                f"{1e-8 * scale:.6g} s and {1e6 * scale:.6g} s for this aquifer",
                f"times_s[{index}]", value=times[index], unit="s")
    held = [initial] + [before + (after - before) / 2
                        for before, after in zip(pressures, pressures[1:])]
    drops = [before - after for before, after in zip(held, held[1:])]
    if not isfinite(constant * (1e6 * sum(map(abs, drops)))):
        raise _rejection("model_range", "the influx is outside floating-point range; check the "
                         "units of the inputs", "boundary_pressures_pa")
    return AquiferInflux(
        aquifer=aquifer, initial_pressure_pa=initial, influx_constant_m3_per_pa=constant,
        samples=tuple(
            AquiferInfluxSample(time_s=time, time_d=time / scale, boundary_pressure_pa=pressure,
                                cumulative_influx_m3=constant * total)
            for time, pressure, total in zip(times, pressures,
                                             superposed_influx(times, drops, scale))))


aquifer_influx.__stability__ = "stable"


def _influx_scale(value: Fraction, name: str) -> float:
    try:
        result = float(value)
    except OverflowError:
        result = 0.0
    if not 1e-290 < result < 1e290:
        raise _rejection("model_range", f"{name} of the aquifer is outside floating-point range; "
                         "check the units of its properties", "aquifer")
    return result


_warn_on_experimental_exports(__name__)
