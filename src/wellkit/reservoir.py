"""Closed-tank reservoir physics: well productivity, forecasts, schedules, fits, radial, aquifer
responses and influx, and oil and gas material balance."""
from dataclasses import dataclass, fields, replace
from fractions import Fraction
from math import isfinite, pi
from typing import TYPE_CHECKING, Literal, Union

from ._errors import WellkitError, _ValueRejection
from ._removed import refuse_removed_attribute as _refuse_removed_attribute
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
from ._kernels.pvt.horizontal_well_pss import HorizontalWellPSS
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

from ._boundary import public as _public
from ._validation import _each

__stability__ = "stable"

__all__ = [
    "VerticalDisk", "VerticalRectangle", "HorizontalWell", "FracturedSlabs",
    "FracturedRectangle", "ConstantProductivity", "Well",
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
    "MaterialBalancePoint", "KnownInflux", "ScaledInflux", "MaterialBalanceRow",
    "OilMaterialBalance", "volumetric_oil_in_place", "volumetric_gas_in_place", "VolumetricInPlace",
    "InPlaceSensitivity",
    "oil_material_balance", "oil_material_balance_by_point",
    "PointOilInPlace", "PointMaterialBalance",
    "GasMaterialBalancePoint", "GasMaterialBalanceRow", "GasMaterialBalance",
    "gas_material_balance",
]

for _record in (RadialScales, RadialRate, RadialSurfaceRate, RadialMeanRate, ConstitutivePoint,
                VariablePSSState, VariablePSSResult, PSSState, RateObservation,
                PressureObservation, CumulativeObservation):
    _record.__module__ = __name__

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

    permeability_m2: float
    thickness_m: float
    viscosity_pa_s: float
    well_radius_m: float
    side_x_m: float
    side_y_m: float
    skin: float


@dataclass(frozen=True, kw_only=True)
class HorizontalWell:
    """Horizontal well parallel to y, anywhere in a sealed box: Babu and Odeh's method.

    ``well_x_m`` and ``well_y_m`` place the midpoint of the well from one corner
    of the box, and ``well_z_m`` is its height above the base. Inflow is uniform
    along the well and the bottomhole pressure is that of its midpoint. A well at
    one pressure delivers more: 5 % and 10 % in the two published examples, up to
    60 % in the least favourable boxes measured. The largest errors of J found
    against the exact solution of those conditions are -10 % and +9 %. At constant
    bottomhole pressure ``forecast`` and ``fit`` declined 0.87 to 1.57 times as fast
    as the true late decline in 800 boxes drawn over the accepted range. The extremes
    known are 0.79 and 1.62.
    """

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


@dataclass(frozen=True, kw_only=True)
class FracturedSlabs:
    """Infinite-conductivity fracture between two equal closed linear slabs.

    J is pseudo-steady: at constant bottomhole pressure ``forecast`` and ``fit``
    decline 21.6 % faster than the true late decline.
    """

    permeability_m2: float
    area_per_side_m2: float
    half_width_m: float
    viscosity_pa_s: float


@dataclass(frozen=True, kw_only=True)
class FracturedRectangle:
    """Finite-conductivity fracture across the whole of a sealed rectangle.

    The well is at the middle of the fracture. ``half_width_m`` runs from the
    fracture to each sealed side and ``half_length_m`` from the well to each end of
    the fracture, which is also the end of the rectangle: a shorter fracture is not
    covered. ``fracture_conductivity_m3`` is fracture permeability times width.

    J is pseudo-steady, on the mean pressure, and leaves out damage and non-Darcy
    flow. A published formula checks it in a square for proppant numbers 10 to 100,
    and a numerical solution over the whole accepted range. At constant bottomhole
    pressure ``forecast`` and ``fit`` decline 0.5 % to 22 % faster than the true
    late decline.
    """

    permeability_m2: float
    fracture_conductivity_m3: float
    half_width_m: float
    half_length_m: float
    thickness_m: float
    viscosity_pa_s: float


@dataclass(frozen=True, kw_only=True)
class ConstantProductivity:
    """A productivity index the caller already knows, in reservoir m3/(Pa*s)."""

    productivity_m3_per_pa_s: float


Well = Union[VerticalDisk, VerticalRectangle, HorizontalWell, FracturedSlabs,
             FracturedRectangle, ConstantProductivity]

_KERNELS = {
    VerticalDisk: (VerticalPSS, dict(context="closed_disk_centered_single_phase_pss", **_SI)),
    VerticalRectangle: (CenteredRectanglePSS, dict(
        context="closed_rectangle_centered_line_source_single_phase_pss", **_SI)),
    HorizontalWell: (HorizontalWellPSS, {}),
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

    well: Well
    productivity_m3_per_pa_s: float
    terms: dict[str, float]


@dataclass(frozen=True)
class ForecastState(PSSState):
    """Tank state at one time, with the bottomhole pressure that applies there."""

    bottomhole_pressure_pa: float


@dataclass(frozen=True, kw_only=True)
class Forecast:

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
        shown = _shown(value)
    context = dict(value=value if type(value) is float and isfinite(value) else None, unit=unit)
    if positive or minimum is not None:
        context["limit"] = 0.0
    raise _rejection(code, f"{field} must be a finite number {requirement} in {unit}, got {shown}",
                     field, **context)


@dataclass(frozen=True)
class PressureInterval:
    """Bottomhole pressure from ``start_s`` to ``stop_s``: a step, or a linear ramp."""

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


def _check_well(well: object) -> None:
    if type(well) not in _KERNELS and type(well) is not ConstantProductivity:
        raise _rejection("unsupported_well", "well must be a supported well record, got "
                         f"{type(well).__name__}", "well")


def productivity(well: Well) -> Productivity:
    """Return J in reservoir m³/(Pa·s), with resistance terms for geometry inputs."""
    _check_well(well)
    return _productivity(well)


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
    ``VerticalDisk``, ``FracturedSlabs`` and ``FracturedRectangle``, and 18 % for a ``VerticalRectangle``
    of aspect 4 with the widest well accepted. For ``HorizontalWell`` it was
    0.87 to 1.57 times the true late rate in 800 boxes drawn over the accepted range,
    and the extremes known are 0.79 and 1.62.
    """
    _check_well(well)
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


@dataclass(frozen=True, kw_only=True)
class FitStorage:
    """Fit storage S only; J stays fixed by the well."""

    storage_bounds_m3_per_pa: tuple[float, float]


@dataclass(frozen=True, kw_only=True)
class FitProductivityAndStorage:
    """Fit J and S together; J moves through the well's permeability."""

    productivity_bounds_m3_per_pa_s: tuple[float, float]
    storage_bounds_m3_per_pa: tuple[float, float]


@dataclass(frozen=True, kw_only=True)
class PhysicalFit:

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
    declines faster than the true late decline: up to 22 % for ``VerticalDisk``,
    ``FracturedSlabs`` and ``FracturedRectangle``, and 18 % for a ``VerticalRectangle``
    of aspect 4 with the widest well accepted. For ``HorizontalWell`` it was 0.87 to
    1.57 times the true late rate in 800 boxes drawn over the accepted range, and the
    extremes known are 0.79 and 1.62. Fitted values carry that bias.
    """
    _check_well(well)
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


def radial_surface_rate(elapsed_s: float, *, scales: RadialScales,
                        relative_tolerance: float = 1e-8,
                        max_evaluations: int = 20000) -> RadialSurfaceRate:
    """Surface rate in m3/s of a well at constant bottomhole pressure, at an elapsed time.

    Finite well radius, infinite reservoir, no skin or storage. The time since the
    pressure step must give t_D = elapsed_s / scales.time_scale_s in [0.01, 1e6].
    """
    return _physical_rate(scales, elapsed_s, relative_tolerance=relative_tolerance,
                          max_evaluations=max_evaluations)


def radial_rate(time_d: float, *, relative_tolerance: float = 1e-8,
                max_evaluations: int = 20000) -> RadialRate:
    """Dimensionless rate q_D of the same solution, for 0.01 <= t_D <= 1e6."""
    return _radial_rate(time_d, relative_tolerance=relative_tolerance,
                        max_evaluations=max_evaluations)


def radial_mean_rate(start_time_d: float, stop_time_d: float, *, relative_tolerance: float = 1e-8,
                     max_evaluations: int = 20000) -> RadialMeanRate:
    """Mean q_D over [start_time_d, stop_time_d] with both ends in [1, 1e6]."""
    return interval_mean(start_time_d, stop_time_d, relative_tolerance=relative_tolerance,
                         max_evaluations=max_evaluations)


@dataclass(frozen=True, kw_only=True)
class InfiniteAquifer:
    """Infinite radial exterior. The controls apply to the pressure-step mesh solve only."""

    relative_tolerance: float = 1e-4
    max_cells: int = 2048


@dataclass(frozen=True, kw_only=True)
class SealedAquifer:
    """Sealed radial annulus with outer/inner radius ratio 1.5 to 3."""

    radius_ratio: float
    absolute_tolerance: float = 3e-5
    relative_tolerance: float = 1e-5
    max_cells: int = 1024
    max_modes: int = 128


@dataclass(frozen=True, kw_only=True)
class AquiferSample:

    time_d: float
    response_d: float


@dataclass(frozen=True, kw_only=True)
class AquiferResponse:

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
        rows = _each(times, "times_d", lambda t: wd_infinite_pressure(
            t, relative_tolerance=exterior.relative_tolerance, max_cells=exterior.max_cells))
        pairs = [(row.t_d, row.wd) for row in rows]
        change = max((row.absolute_mesh_change for row in rows), default=0.0)
    elif type(exterior) is InfiniteAquifer:
        if exterior != InfiniteAquifer():
            raise _ValueRejection("controls_not_used", "exterior", exterior,
                                  "default InfiniteAquifer controls for constant rate")
        values = _each(times, "times_d", constant_rate_pressure_dimensionless)
        pairs = [(float(t), v) for t, v in zip(times, values)]
        change = None
    else:
        raise _ValueRejection("unsupported_exterior", "exterior", exterior,
                              "an InfiniteAquifer or SealedAquifer")
    return AquiferResponse(inner_boundary=inner_boundary, exterior=exterior,
                           quantity=_QUANTITY[inner_boundary],
                           samples=tuple(AquiferSample(time_d=t, response_d=v) for t, v in pairs),
                           mesh_change_d=change)


@dataclass(frozen=True, kw_only=True)
class InfiniteRadialAquifer:
    """Homogeneous aquifer around a circular reservoir, with no outer limit.

    ``inner_radius_m`` is the radius of the reservoir-aquifer boundary.
    ``circle_fraction`` is the open part of that circle: 1 for a full circle,
    0.5 for a reservoir against a straight sealing fault.
    ``total_compressibility_per_pa`` is water plus rock.
    """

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

    time_s: float
    time_d: float
    boundary_pressure_pa: float
    cumulative_influx_m3: float


@dataclass(frozen=True, kw_only=True)
class AquiferInflux:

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


def _influx_scale(value: Fraction, name: str) -> float:
    try:
        result = float(value)
    except OverflowError:
        result = 0.0
    if not 1e-290 < result < 1e290:
        raise _rejection("model_range", f"{name} of the aquifer is outside floating-point range; "
                         "check the units of its properties", "aquifer")
    return result


@dataclass(frozen=True, kw_only=True)
class MaterialBalancePoint:
    """Average reservoir pressure, volumes produced up to it and fluid properties at it.

    Net volumes are produced minus injected, at standard conditions. The volume
    factors are reservoir m3 per standard m3: oil equals RB/STB and gas equals
    rcf/scf. ``solution_gas_ratio_m3_m3`` is scf/STB times 0.178108. The three gas
    fields are all None when every gas volume stayed dissolved in the oil.
    """

    pressure_pa: float
    cumulative_oil_m3: float
    cumulative_net_gas_m3: float | None
    cumulative_net_water_m3: float
    oil_volume_factor_m3_m3: float
    solution_gas_ratio_m3_m3: float | None
    gas_volume_factor_m3_m3: float | None


@dataclass(frozen=True, kw_only=True)
class KnownInflux:
    """Water influx taken as given: one reservoir volume per point, 0 at the first.

    ``relative_error`` is the standard deviation of one factor shared by all of them.
    """

    cumulative_m3: tuple[float, ...]
    relative_error: float


@dataclass(frozen=True, kw_only=True)
class ScaledInflux:
    """Water influx known only up to a multiplier, which the balance fits.

    ``cumulative_shape`` has one value per point and is 0 at the first. Use
    ``aquifer_influx`` volumes, and the multiplier corrects the aquifer constant.
    """

    cumulative_shape: tuple[float, ...]


@dataclass(frozen=True, kw_only=True)
class MaterialBalanceRow:
    """Balance terms of one point after the first.

    The expansions are per m3 of oil in place at standard conditions, without the
    gas cap ratio. The residual is the withdrawal less the line. The shares are fractions
    of the withdrawal, do not add to 1 where a residual remains, and are None where the
    withdrawal is not positive.
    """

    pressure_pa: float
    withdrawal_m3: float
    oil_expansion_m3_m3: float
    gas_cap_expansion_m3_m3: float
    rock_water_expansion_m3_m3: float
    influx_m3: float
    residual_m3: float
    oil_share: float | None
    gas_cap_share: float | None
    rock_water_share: float | None
    influx_share: float | None


@dataclass(frozen=True, kw_only=True)
class OilMaterialBalance:
    """The fitted line: oil in place, the free drives, their 95 % limits and the fit statistics.

    It holds only if no drive is missing and the influx given has the right form, so
    ``diagnostics`` always has ``undeclared_drives_not_excluded``. A missing aquifer or gas
    cap makes ``oil_in_place_m3`` too high, by an amount that depends on that drive, and the true value
    can be outside ``oil_in_place_interval_m3``: the limits cover the declared errors and no
    missing drive.

    ``diagnostics`` also has ``unphysical_estimate`` when the oil in place is not above the oil
    produced, or a fitted gas cap ratio or influx multiplier is negative.

    ``r_squared`` is 1 less the sum of squared residuals over that of F - We, both from the
    initial point. A value near 1 does not show that the drives are right.
    ``error_probability`` is the chance of a scatter this large from the declared errors.
    ``trend_probability`` is the chance of a bend this large, with production, about a true line,
    None if the points cannot show one. An interval is None for a gas cap ratio you gave.
    """

    oil_in_place_m3: float
    oil_in_place_interval_m3: tuple[float, float]
    gas_cap_ratio: float
    gas_cap_ratio_interval: tuple[float, float] | None
    influx_multiplier: float | None
    influx_multiplier_interval: tuple[float, float] | None
    degrees_of_freedom: int
    r_squared: float
    error_probability: float
    trend_probability: float | None
    diagnostics: tuple[str, ...]
    rows: tuple[MaterialBalanceRow, ...]


_POINT_UNITS = {"pressure_pa": "Pa", "cumulative_oil_m3": "m3",
                "cumulative_net_gas_m3": "m3", "cumulative_net_water_m3": "m3",
                "oil_volume_factor_m3_m3": "m3/m3",
                "solution_gas_ratio_m3_m3": "m3/m3", "gas_volume_factor_m3_m3": "m3/m3"}
_POINT_GAS = ("cumulative_net_gas_m3", "solution_gas_ratio_m3_m3", "gas_volume_factor_m3_m3")


def _balance_points(points, free: int, least: int | None = None
                    ) -> tuple[dict[str, list[float]], bool]:
    """Columns of the points and whether they carry gas properties."""
    rows = tuple(_items(points, "invalid_observation", "points",
                        "a sequence of MaterialBalancePoint"))
    if least is not None:
        if not least <= len(rows) <= 1024:
            raise _rejection("insufficient_observations", f"points needs the initial point and at "
                             f"least {least - 1} more, got {len(rows)} points", "points",
                             value=len(rows), limit=least)
    elif not free + 4 <= len(rows) <= 1024:
        code = "history_limit" if len(rows) > 1024 else "insufficient_observations"
        raise _rejection(code, f"points needs the initial point and {free + 3} to 1023 more to fit "
                         f"{free} unknowns, got {len(rows)} points", "points", value=len(rows),
                         limit=1024 if len(rows) > 1024 else free + 4)
    columns = {name: [] for name in _POINT_UNITS}
    has_gas = None
    for index, row in enumerate(rows):
        label = f"points[{index}]"
        if type(row) is not MaterialBalancePoint:
            raise _rejection("invalid_observation", f"{label} must be a MaterialBalancePoint, got "
                             f"a {type(row).__name__}", label)
        given = {getattr(row, name) is not None for name in _POINT_GAS}
        has_gas = True in given if has_gas is None else has_gas
        if given != {has_gas}:
            raise _rejection("invalid_observation", f"{label}: {', '.join(_POINT_GAS)} must be "
                             "all given or all None, the same in every point", label)
        for name, unit in _POINT_UNITS.items():
            value = getattr(row, name)
            signed = name.startswith("cumulative_net")
            columns[name].append(0.0 if name in _POINT_GAS and not has_gas else _number(
                value, "invalid_observation", f"{label}.{name}", unit,
                positive=name in ("pressure_pa", "oil_volume_factor_m3_m3",
                                  "gas_volume_factor_m3_m3"),
                minimum=None if signed else 0))
            if index == 0 and name.startswith("cumulative") and columns[name][0] != 0:
                raise _rejection("invalid_observation", f"points[0] is the initial state, so "
                                 f"{name} must be 0 there, got {value} {unit}", f"{label}.{name}",
                                 value=value, unit=unit, limit=0.0)
        oil = columns["cumulative_oil_m3"]
        if index and oil[-1] < oil[-2]:
            raise _rejection("invalid_observation", f"{label}.cumulative_oil_m3 must not fall "
                             f"below the {oil[-2]} m3 of the point before it, got {oil[-1]} m3",
                             f"{label}.cumulative_oil_m3", value=oil[-1], unit="m3",
                             limit=oil[-2])
    if columns["cumulative_oil_m3"][-1] == 0:
        raise _rejection("invalid_observation", "the points have no oil production, and the "
                         "balance needs some", f"points[{len(rows) - 1}].cumulative_oil_m3",
                         value=0.0, unit="m3", limit=0.0)
    return columns, bool(has_gas)


def _influx_series(values, field: str, count: int) -> list[float]:
    series = [_number(value, "invalid_influx", f"{field}[{index}]", "m3")
              for index, value in enumerate(_items(
                  values, "invalid_influx", field, "a sequence with one value per point"))]
    if len(series) != count or series[0] != 0:
        raise _rejection("invalid_influx", f"{field} must have one value per point, {count}, and "
                         f"start at 0, got {len(series)} values"
                         + (f" starting at {series[0]}" if series else ""), field, limit=count)
    return series


def oil_material_balance(points: tuple[MaterialBalancePoint, ...], *,
                         water_volume_factor_m3_m3: float, connate_water_saturation: float,
                         water_compressibility_per_pa: float, rock_compressibility_per_pa: float,
                         gas_cap_ratio: float | None, influx: KnownInflux | ScaledInflux | None,
                         pressure_error_pa: float, initial_pressure_error_pa: float,
                         production_relative_error: float) -> OilMaterialBalance:
    """Oil originally in place from the straight line of Havlena and Odeh (1964).

    F = N [Eo + m Eg + (1 + m) Efw] + We, fitted by least squares on F.
    ``points[0]`` is the initial state and the rest follow in order of production.
    ``gas_cap_ratio`` is m, the reservoir volume of the initial gas cap over that of
    the initial oil, or None to fit it. ``influx`` is None for no aquifer.

    The errors are standard deviations. ``pressure_error_pa`` is independent at each
    point after the first. ``initial_pressure_error_pa`` and
    ``production_relative_error`` move all the points together. The 95 % intervals
    follow from them, and widen when the scatter about the line is larger than they explain.

    The line is returned whatever it shows. Read its limits and statistics, and compare N with
    a volumetric estimate. A drive you did not declare makes N too high, and pressures and
    production can seldom exclude one. The limits do not cover it.
    The intervals leave out errors in the fluid properties, in the compressibilities,
    in a given gas cap ratio and in the form of the influx. A line whose free terms the points
    cannot tell apart is refused with ``dependent_terms``. N is the oil in pressure
    communication with the wells, not the recoverable oil. Volatile oil is out of scope.
    """
    if influx is not None and type(influx) not in (KnownInflux, ScaledInflux):
        raise _rejection("invalid_influx", "influx must be a KnownInflux, a ScaledInflux or None, "
                         f"got a {type(influx).__name__}", "influx")
    scaled = type(influx) is ScaledInflux
    free = 1 + (gas_cap_ratio is None) + scaled
    columns, has_gas = _balance_points(points, free)
    if gas_cap_ratio is not None:
        gas_cap_ratio = _number(gas_cap_ratio, "invalid_gas_cap", "gas_cap_ratio", "m3/m3",
                                minimum=0)
    if gas_cap_ratio != 0 and not has_gas:
        raise _rejection("invalid_gas_cap", "a gas cap needs the gas fields of every point; pass "
                         "gas_cap_ratio=0 without them", "gas_cap_ratio")
    water_factor = _number(water_volume_factor_m3_m3, "invalid_rock_water",
                           "water_volume_factor_m3_m3", "m3/m3", positive=True)
    saturation = _number(connate_water_saturation, "invalid_rock_water",
                         "connate_water_saturation", "dimensionless", minimum=0)
    if saturation >= 1:
        raise _rejection("invalid_rock_water", "connate_water_saturation must be below 1, got "
                         f"{saturation}", "connate_water_saturation", value=saturation, limit=1.0)
    water, rock = (_number(value, "invalid_rock_water", name, "1/Pa", minimum=0)
                   for name, value in (
                       ("water_compressibility_per_pa", water_compressibility_per_pa),
                       ("rock_compressibility_per_pa", rock_compressibility_per_pa)))
    error = _number(pressure_error_pa, "invalid_error", "pressure_error_pa", "Pa", positive=True)
    initial_error = _number(initial_pressure_error_pa, "invalid_error",
                            "initial_pressure_error_pa", "Pa", minimum=0)
    production_error = _number(production_relative_error, "invalid_error",
                               "production_relative_error", "dimensionless", minimum=0)
    count = len(columns["pressure_pa"])
    known, shape, influx_error = [0.0] * count, None, 0.0
    if scaled:
        shape = _influx_series(influx.cumulative_shape, "influx.cumulative_shape", count)
    elif influx is not None:
        known = _influx_series(influx.cumulative_m3, "influx.cumulative_m3", count)
        influx_error = _number(influx.relative_error, "invalid_influx", "influx.relative_error",
                               "dimensionless", minimum=0)
    return _balance(columns, gas_cap_ratio, known, shape, dict(
        pressure_error=error, initial_pressure_error=initial_error,
        production_error=production_error, influx_error=influx_error,
        water_factor=water_factor,
        rock_water_compressibility=(water * saturation + rock) / (1 - saturation)))


def _balance(columns, gas_cap_ratio, known, shape, settings) -> OilMaterialBalance:
    import numpy as np

    from ._kernels.pvt.oil_material_balance import fit_terms

    column = {name: np.array(values) for name, values in columns.items()}
    pressure = column["pressure_pa"]
    terms = fitted = None
    with np.errstate(all="ignore"):
        try:
            terms, fitted = fit_terms(
                pressure,
                (column["oil_volume_factor_m3_m3"], column["solution_gas_ratio_m3_m3"],
                 column["gas_volume_factor_m3_m3"]),
                gas_cap_ratio=gas_cap_ratio, influx=np.array(known)[1:],
                shape=None if shape is None else np.array(shape)[1:],
                oil=column["cumulative_oil_m3"], net_gas=column["cumulative_net_gas_m3"],
                net_water=column["cumulative_net_water_m3"], **settings)
        except (np.linalg.LinAlgError, ValueError):
            pass
    checked = () if terms is None else (terms.withdrawal, terms.oil, terms.gas_cap,
                                        terms.rock_water)
    if checked and fitted is None and all(np.isfinite(values).all() for values in checked):
        raise _rejection("dependent_terms", "the points cannot tell the free terms apart: the "
                         "pressures or the fluid properties do not change, or a free gas cap or "
                         "influx follows the oil expansion", "points")
    if fitted is not None:
        checked += fitted.coefficients, fitted.covariance, np.array(fitted.r_squared)
    if (fitted is None or not fitted.coefficients[0]
            or not all(np.isfinite(values).all() for values in checked)):
        raise _rejection("model_range", "the balance is outside floating-point range; check the "
                         "units of the points and of the influx", "points")

    estimates = _balance_estimates(fitted, gas_cap_ratio, shape is not None)
    oil, ratio, multiplier = (estimates.get(name, (None, None)) for name in (
        "oil_in_place", "gas_cap_ratio", "influx_multiplier"))
    influx = known if shape is None else [multiplier[0] * value for value in shape]
    unphysical = (oil[0] <= columns["cumulative_oil_m3"][-1] or ratio[0] < 0
                  or (multiplier[0] or 0) < 0)
    return OilMaterialBalance(
        oil_in_place_m3=oil[0], oil_in_place_interval_m3=oil[1],
        gas_cap_ratio=ratio[0], gas_cap_ratio_interval=ratio[1],
        influx_multiplier=multiplier[0], influx_multiplier_interval=multiplier[1],
        degrees_of_freedom=fitted.degrees_of_freedom, r_squared=fitted.r_squared,
        error_probability=fitted.error_probability, trend_probability=fitted.trend_probability,
        diagnostics=("undeclared_drives_not_excluded",
                     *(["unphysical_estimate"] if unphysical else [])),
        rows=tuple(_balance_row(pressure_pa, influx_m3, oil[0], ratio[0], *map(float, row))
                   for pressure_pa, influx_m3, *row in zip(
                       columns["pressure_pa"][1:], influx[1:], *checked[:4])))


def _balance_estimates(fitted, gas_cap_ratio, scaled: bool) -> dict:
    """Each quantity with its 95 % limits, or None for a given one."""
    import numpy as np
    from scipy.stats import t as student

    values, covariance = fitted.coefficients, fitted.covariance
    reach = float(student.ppf(0.975, fitted.degrees_of_freedom))

    def interval(value, variance):
        half = reach * float(np.sqrt(variance))
        return float(value), (float(value) - half, float(value) + half)

    estimates = {"oil_in_place": interval(values[0], covariance[0, 0]),
                 "gas_cap_ratio": (gas_cap_ratio, None)}
    if gas_cap_ratio is None:
        ratio = values[1] / values[0]
        slope = np.array([-ratio, 1.0]) / values[0]
        estimates["gas_cap_ratio"] = interval(ratio, slope @ covariance[:2, :2] @ slope)
    if scaled:
        estimates["influx_multiplier"] = interval(values[-1], covariance[-1, -1])
    return estimates


def _balance_row(pressure, influx, amount, ratio, withdrawal, oil, gas_cap,
                 rock_water) -> MaterialBalanceRow:
    drives = (amount * oil, amount * ratio * gas_cap, amount * (1 + ratio) * rock_water, influx)
    shares = [None if withdrawal <= 0 else part / withdrawal for part in drives]
    return MaterialBalanceRow(
        pressure_pa=pressure, withdrawal_m3=withdrawal, oil_expansion_m3_m3=oil,
        gas_cap_expansion_m3_m3=gas_cap, rock_water_expansion_m3_m3=rock_water,
        influx_m3=influx, residual_m3=withdrawal - sum(drives), oil_share=shares[0],
        gas_cap_share=shares[1], rock_water_share=shares[2], influx_share=shares[3])


@dataclass(frozen=True, kw_only=True)
class PointOilInPlace:
    """The balance of one point: oil in place = (withdrawal - influx) / expansion."""

    pressure_pa: float
    oil_in_place_m3: float
    withdrawal_m3: float
    influx_m3: float
    expansion_m3_m3: float


@dataclass(frozen=True, kw_only=True)
class PointMaterialBalance:
    """Oil in place from each point by itself. No range: none was declared.

    Points that disagree are the only sign of a wrong datum or a missing drive here; points
    that agree do not prove either absent. ``diagnostics`` holds ``no_range_given``, and
    ``unphysical_estimate`` when a value is not above the oil produced.
    """

    points: tuple[PointOilInPlace, ...]
    gas_cap_ratio: float
    diagnostics: tuple[str, ...]


def oil_material_balance_by_point(points: tuple[MaterialBalancePoint, ...], *,
                                  water_volume_factor_m3_m3: float,
                                  connate_water_saturation: float,
                                  water_compressibility_per_pa: float,
                                  rock_compressibility_per_pa: float, gas_cap_ratio: float,
                                  influx_m3: tuple[float, ...] | None) -> PointMaterialBalance:
    """Oil in place by the material balance at each point, as a hand calculation does it.

    N = (F - We) / [Eo + m Eg + (1 + m) Efw], the terms of :func:`oil_material_balance`
    (Havlena and Odeh, 1964). ``points[0]`` is the initial state and one more point is enough.
    ``gas_cap_ratio`` is m, known. ``influx_m3`` is None for no aquifer, or one reservoir volume
    per point, 0 at the first. Nothing is fitted and no range is given; with five or more points
    and errors you can state, use :func:`oil_material_balance`.
    """
    import numpy as np

    from ._kernels.pvt.oil_material_balance import _expansion_terms

    ratio = _number(gas_cap_ratio, "invalid_gas_cap", "gas_cap_ratio", "m3/m3", minimum=0)
    columns, has_gas = _balance_points(points, 1, least=2)
    if ratio and not has_gas:
        raise _rejection("invalid_gas_cap", "a gas cap needs the gas fields of every point; pass "
                         "gas_cap_ratio=0 without them", "gas_cap_ratio")
    water_factor = _number(water_volume_factor_m3_m3, "invalid_rock_water",
                           "water_volume_factor_m3_m3", "m3/m3", positive=True)
    saturation = _number(connate_water_saturation, "invalid_rock_water",
                         "connate_water_saturation", "dimensionless", minimum=0)
    if saturation >= 1:
        raise _rejection("invalid_rock_water", "connate_water_saturation must be below 1, got "
                         f"{saturation}", "connate_water_saturation", value=saturation, limit=1.0)
    water, rock = (_number(value, "invalid_rock_water", name, "1/Pa", minimum=0)
                   for name, value in (
                       ("water_compressibility_per_pa", water_compressibility_per_pa),
                       ("rock_compressibility_per_pa", rock_compressibility_per_pa)))
    count = len(columns["pressure_pa"])
    influx = ([0.0] * count if influx_m3 is None
              else _influx_series(influx_m3, "influx_m3", count))
    column = {name: np.array(values) for name, values in columns.items()}
    with np.errstate(all="ignore"):
        terms = _expansion_terms(
            column["pressure_pa"], column["oil_volume_factor_m3_m3"],
            column["solution_gas_ratio_m3_m3"], column["gas_volume_factor_m3_m3"],
            oil=column["cumulative_oil_m3"], net_gas=column["cumulative_net_gas_m3"],
            net_water=column["cumulative_net_water_m3"], water_factor=water_factor,
            rock_water_compressibility=(water * saturation + rock) / (1 - saturation))
        expansion = terms.oil + ratio * terms.gas_cap + (1 + ratio) * terms.rock_water
    rows = []
    unphysical = False
    for index, (pressure, withdrawal, total) in enumerate(
            zip(columns["pressure_pa"][1:], terms.withdrawal, expansion), start=1):
        if not total > 0 or not np.isfinite(withdrawal / total):
            raise _rejection("model_range", f"points[{index}] has no expansion from the initial "
                             "state, so it holds no information on the oil in place",
                             f"points[{index}]", value=float(total), limit=0.0)
        oil = float((withdrawal - influx[index]) / total)
        unphysical |= oil <= columns["cumulative_oil_m3"][index]
        rows.append(PointOilInPlace(
            pressure_pa=pressure, oil_in_place_m3=oil, withdrawal_m3=float(withdrawal),
            influx_m3=influx[index], expansion_m3_m3=float(total)))
    return PointMaterialBalance(
        points=tuple(rows), gas_cap_ratio=ratio,
        diagnostics=("no_range_given", *(["unphysical_estimate"] if unphysical else [])))


_BBL_PER_ACRE_FT = 43560.0 * 0.3048**3 / (42 * 231 * 0.0254**3)  # 7758.4
_Ranged = float | tuple[float, float, float]
_VOLUME_INPUTS = ("area_acres", "net_thickness_ft", "porosity", "water_saturation",
                  "volume_factor")


@dataclass(frozen=True, kw_only=True)
class InPlaceSensitivity:
    """The volume with one input at each of its ends and the others at their best values."""

    input: str
    low_input_volume: float
    high_input_volume: float


@dataclass(frozen=True, kw_only=True)
class VolumetricInPlace:
    """Volume in place at standard conditions, in ``volume_unit``.

    ``low_volume`` and ``high_volume`` take every ranged input at its worst and best end at
    once. They are bounds of what was declared, not percentiles such as P90 and P10, and they
    are equal to ``volume`` when no range was given (``no_range_given``).
    """

    volume: float
    low_volume: float
    high_volume: float
    volume_unit: str
    sensitivity: tuple[InPlaceSensitivity, ...]
    diagnostics: tuple[str, ...]


def _declared(value: _Ranged, field: str, unit: str, low: float, high: float) -> tuple[float, float, float]:
    """A best value alone, or (low, best, high)."""
    given = (value,) * 3 if isinstance(value, (int, float)) else tuple(
        _items(value, "invalid_number", field, "a number or (low, best, high)"))
    if len(given) != 3:
        raise _rejection("invalid_number", f"{field} must be a number or (low, best, high)", field)
    numbers = tuple(_number(item, "invalid_number", field, unit) for item in given)
    if not (low <= numbers[0] <= numbers[1] <= numbers[2] <= high):
        raise _rejection("invalid_number", f"{field} must lie from {low:g} to {high:g} {unit}, "
                         "in the order low, best, high", field, unit=unit)
    return numbers


# No unit refusal: gas_from_gravity takes any positive standard pressure, so no factor is too
# low for it. A small one can still be a value in RB/scf, which is only flagged.
_DOUBTFUL_GAS_FACTOR = 0.005


def _gas_factor(value: _Ranged) -> tuple[float, float, float]:
    numbers = _declared(value, "gas_volume_factor_rcf_scf", "rcf/scf", 0.0, 2.0)
    if numbers[0] == 0:
        raise _rejection("invalid_number", "gas_volume_factor_rcf_scf must be above 0 rcf/scf",
                         "gas_volume_factor_rcf_scf", unit="rcf/scf")
    return numbers


def _in_place(constant: float, unit: str, inputs: dict,
              doubts: tuple[str, ...] = ()) -> VolumetricInPlace:
    def volume(values) -> float:
        area, thickness, porosity, saturation, factor = values
        return constant * area * thickness * porosity * (1 - saturation) / factor

    best = [numbers[1] for numbers in inputs.values()]
    ends = [(numbers[0], numbers[2]) for numbers in inputs.values()]
    # Water saturation and the volume factor lower the volume as they rise.
    rising = (True, True, True, False, False)
    low = volume([pair[0] if up else pair[1] for pair, up in zip(ends, rising)])
    high = volume([pair[1] if up else pair[0] for pair, up in zip(ends, rising)])
    sensitivity = []
    for index, name in enumerate(inputs):
        if ends[index][0] != ends[index][1]:
            values = [volume(best[:index] + [end] + best[index + 1:]) for end in ends[index]]
            sensitivity.append(InPlaceSensitivity(input=name, low_input_volume=values[0],
                                                  high_input_volume=values[1]))
    if not all(isfinite(value) for value in (low, volume(best), high)):
        raise _rejection("model_range", "the volume is outside floating-point range", "area_acres")
    return VolumetricInPlace(
        volume=volume(best), low_volume=low, high_volume=high, volume_unit=unit,
        sensitivity=tuple(sensitivity),
        diagnostics=(*doubts, *(() if sensitivity else ("no_range_given",))))


def volumetric_oil_in_place(*, area_acres: _Ranged, net_thickness_ft: _Ranged,
                            porosity: _Ranged, water_saturation: _Ranged,
                            oil_volume_factor_rb_stb: _Ranged) -> VolumetricInPlace:
    """Stock-tank oil originally in place from rock volume: 7758 A h phi (1 - Sw) / Bo, STB.

    Each input is a number, or (low, best, high) to carry its range. Porosity and water
    saturation are fractions, Sw and Bo the initial ones. No recovery factor: this is not
    recoverable oil.
    """
    return _in_place(_BBL_PER_ACRE_FT, "STB", dict(zip(_VOLUME_INPUTS, (
        _declared(area_acres, "area_acres", "acres", 1e-9, 1e9),
        _declared(net_thickness_ft, "net_thickness_ft", "ft", 1e-9, 1e5),
        _declared(porosity, "porosity", "fraction", 1e-9, 0.6),
        _declared(water_saturation, "water_saturation", "fraction", 0.0, 0.999),
        _declared(oil_volume_factor_rb_stb, "oil_volume_factor_rb_stb", "RB/STB", 0.9, 5.0)))))


def volumetric_gas_in_place(*, area_acres: _Ranged, net_thickness_ft: _Ranged,
                            porosity: _Ranged, water_saturation: _Ranged,
                            gas_volume_factor_rcf_scf: _Ranged) -> VolumetricInPlace:
    """Free gas originally in place from rock volume: 43560 A h phi (1 - Sw) / Bg, scf.

    As :func:`volumetric_oil_in_place`; Bg is in rcf/scf, the
    ``formation_volume_factor_rcf_scf`` of ``fluids.gas_from_gravity`` at initial conditions.
    Gas dissolved in oil or water is not counted.

    Any Bg above 0 and at most 2 is taken. One under 0.005 carries
    ``gas_volume_factor_may_be_rb_scf`` in ``diagnostics``: check its unit. A value in RB/scf
    of 0.005 or more cannot be told apart and is not flagged.
    """
    factor = _gas_factor(gas_volume_factor_rcf_scf)
    doubts = ("gas_volume_factor_may_be_rb_scf",) if factor[0] < _DOUBTFUL_GAS_FACTOR else ()
    return _in_place(43560.0, "scf", dict(zip(_VOLUME_INPUTS, (
        _declared(area_acres, "area_acres", "acres", 1e-9, 1e9),
        _declared(net_thickness_ft, "net_thickness_ft", "ft", 1e-9, 1e5),
        _declared(porosity, "porosity", "fraction", 1e-9, 0.6),
        _declared(water_saturation, "water_saturation", "fraction", 0.0, 0.999),
        factor))), doubts)


@dataclass(frozen=True, kw_only=True)
class GasMaterialBalancePoint:
    """Average reservoir pressure, gas produced up to it and Z at it.

    ``pressure_pa`` is absolute and is the average of the reservoir, from a shut-in long
    enough to reach it and taken to the reservoir datum. A flowing or wellhead pressure is
    not it. ``cumulative_gas_m3`` is produced minus injected gas at standard conditions.
    """

    pressure_pa: float
    z_factor: float
    cumulative_gas_m3: float


@dataclass(frozen=True, kw_only=True)
class GasMaterialBalanceRow:
    """One point on the plot of p/z, the line there and the point less the line."""

    cumulative_gas_m3: float
    p_over_z_pa: float
    line_p_over_z_pa: float
    residual_pa: float


@dataclass(frozen=True, kw_only=True)
class GasMaterialBalance:
    """The p/z line: gas in place, its 95 % limits and the fit statistics.

    ``diagnostics`` always has two codes, because nothing in the points can settle either:

    - ``undeclared_drives_not_excluded``: water influx, or the expansion of rock and water in an
      abnormally pressured reservoir, can leave a straight line whose G is too high.
    - ``pressures_not_verified_as_reservoir_average``: shut-ins too short can leave a perfectly
      straight line with G a third too low.

    ``gas_in_place_interval_m3`` covers the errors you declared, for a volumetric reservoir, and
    neither of those two. Its upper limit is None when the points set none. ``diagnostics`` also
    has ``unphysical_estimate`` when the gas in place is not above the gas produced.

    ``r_squared`` is 1 less the sum of squared residuals over that of the falls of p/z, both from
    the initial point. A value near 1 does not show that the reservoir is volumetric.
    ``error_probability`` is the chance of a scatter this large from the declared errors, None
    with one point after the initial one. ``trend_probability`` is the chance of a bend this
    large about a true line, None with fewer than three.
    """

    gas_in_place_m3: float
    gas_in_place_interval_m3: tuple[float, float | None]
    degrees_of_freedom: int
    r_squared: float
    error_probability: float | None
    trend_probability: float | None
    diagnostics: tuple[str, ...]
    rows: tuple[GasMaterialBalanceRow, ...]


_GAS_POINT_UNITS = {"pressure_pa": "Pa", "z_factor": "dimensionless",
                    "cumulative_gas_m3": "m3"}


def _gas_points(points) -> dict[str, list[float]]:
    rows = tuple(_items(points, "invalid_observation", "points",
                        "a sequence of GasMaterialBalancePoint"))
    if not 2 <= len(rows) <= 1024:
        code = "history_limit" if len(rows) > 1024 else "insufficient_observations"
        raise _rejection(code, "points needs the initial point and 1 to 1023 more, got "
                         f"{len(rows)} points", "points", value=len(rows),
                         limit=1024 if len(rows) > 1024 else 2)
    columns = {name: [] for name in _GAS_POINT_UNITS}
    for index, row in enumerate(rows):
        label = f"points[{index}]"
        if type(row) is not GasMaterialBalancePoint:
            raise _rejection("invalid_observation", f"{label} must be a GasMaterialBalancePoint, "
                             f"got a {type(row).__name__}", label)
        for name, unit in _GAS_POINT_UNITS.items():
            value = _number(getattr(row, name), "invalid_observation", f"{label}.{name}", unit,
                            positive=name in ("pressure_pa", "z_factor"), minimum=0)
            before = columns[name][-1] if index else None
            columns[name].append(value)
            if name != "cumulative_gas_m3":
                continue
            if index == 0 and value != 0:
                raise _rejection("invalid_observation", f"points[0] is the initial state, so "
                                 f"{name} must be 0 there, got {value} {unit}", f"{label}.{name}",
                                 value=value, unit=unit, limit=0.0)
            if index and value < before:
                raise _rejection("invalid_observation", f"{label}.{name} must not fall below the "
                                 f"{before} m3 of the point before it, got {value} m3",
                                 f"{label}.{name}", value=value, unit="m3", limit=before)
    if columns["cumulative_gas_m3"][-1] == 0:
        raise _rejection("invalid_observation", "the points have no gas production, and the "
                         "balance needs some", f"points[{len(rows) - 1}].cumulative_gas_m3",
                         value=0.0, unit="m3", limit=0.0)
    return columns


def gas_material_balance(points: tuple[GasMaterialBalancePoint, ...], *,
                         pressure_error_pa: float, initial_pressure_error_pa: float,
                         production_relative_error: float,
                         z_relative_error: float) -> GasMaterialBalance:
    """Gas originally in place from the straight line of p/z against cumulative gas.

    p/z = (pi/zi) (1 - Gp/G) for a volumetric reservoir of dry gas. The line passes through
    ``points[0]``, the initial state, and the rest follow in order of production. The pressures
    must be average reservoir pressures: a flowing or wellhead pressure gives a wrong G, and nothing
    here can detect it. Z is yours, for example from ``fluids.sour_gas``.

    The errors are standard deviations. ``pressure_error_pa`` is independent at each point
    after the first. ``initial_pressure_error_pa``, ``production_relative_error`` and
    ``z_relative_error``, the error of Z relative to the initial Z, move all of them together.
    The limits cover these errors and no other.

    The line is returned whatever it shows, except that a p/z that does not fall along it is
    refused with ``no_depletion``: it never reaches zero. Read the limits and the statistics,
    and compare G with a volumetric estimate.

    A straight line is not proof of a volumetric reservoir. Water influx, and rock and water
    expansion in an abnormally pressured one, can leave a straight line whose G is too high.
    Shut-ins too short to reach the average pressure make G too low and leave the line straight.
    Neither influx nor abnormal pressure is estimated.
    Condensate and several tanks in communication are out of scope.
    """
    columns = _gas_points(points)
    error = _number(pressure_error_pa, "invalid_error", "pressure_error_pa", "Pa", positive=True)
    initial, production, z_error = (
        _number(value, "invalid_error", name, unit, minimum=0) for name, value, unit in (
            ("initial_pressure_error_pa", initial_pressure_error_pa, "Pa"),
            ("production_relative_error", production_relative_error, "dimensionless"),
            ("z_relative_error", z_relative_error, "dimensionless")))

    import numpy as np

    from ._kernels.pvt.gas_material_balance import fit_line

    pressure, z, gas = (np.array(columns[name])
                        for name in ("pressure_pa", "z_factor", "cumulative_gas_m3"))
    fitted = None
    with np.errstate(all="ignore"):
        ratio = pressure / z
        try:
            fitted = fit_line(pressure, z, gas, pressure_error=error,
                              initial_pressure_error=initial, production_error=production,
                              z_error=z_error)
        except (np.linalg.LinAlgError, ValueError):
            pass
    if fitted is None or not np.isfinite([fitted.slope, *fitted.limits, *ratio]).all():
        raise _rejection("model_range", "the balance is outside floating-point range; check the "
                         "units of the points and of the errors", "points")
    if fitted.slope <= 0:
        raise _rejection("no_depletion", "p/z does not fall along the line, so the line has no gas "
                         "in place; check the pressures and Z", "points")
    low, high = fitted.limits
    amount = 1 / fitted.slope
    lines = [float(value) for value in ratio[0] * (1 - fitted.slope * gas)]
    return GasMaterialBalance(
        gas_in_place_m3=amount, gas_in_place_interval_m3=(1 / high, 1 / low if low > 0 else None),
        degrees_of_freedom=fitted.degrees_of_freedom, r_squared=fitted.r_squared,
        error_probability=fitted.error_probability, trend_probability=fitted.trend_probability,
        diagnostics=("undeclared_drives_not_excluded",
                     "pressures_not_verified_as_reservoir_average",
                     *(["unphysical_estimate"] if amount <= columns["cumulative_gas_m3"][-1]
                       else [])),
        rows=tuple(GasMaterialBalanceRow(
            cumulative_gas_m3=float(produced), p_over_z_pa=float(value), line_p_over_z_pa=line,
            residual_pa=float(value) - line)
            for produced, value, line in zip(gas, ratio, lines)))


_public(__name__)


if not TYPE_CHECKING:
    def __getattr__(name):
        _refuse_removed_attribute(__name__, name)
