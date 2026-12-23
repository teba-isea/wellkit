"""Closed-tank reservoir physics: well productivity, forecasts, schedules, fits, radial and aquifer responses."""
from dataclasses import dataclass, fields, replace
from math import isfinite
from typing import Union

from ._errors import WellkitError, _ValueRejection
from ._validation import _iterable
from ._kernels.pvt.aquifer_finite_sealed import sealed_annulus_response
from ._kernels.pvt.aquifer_rate_pressure import constant_rate_pressure_dimensionless
from ._kernels.pvt.fetkovich_radial import physical_rate as _physical_rate
from ._kernels.pvt.fetkovich_radial import radial_rate as _radial_rate
from ._kernels.pvt.fetkovich_transient import (IntervalMean, PhysicalRate, RadialRate,
                                               RadialScales, interval_mean)
from ._kernels.pvt.fractured_linear_pss import FracturedLinearPSS
from ._kernels.pvt.fractured_rectangle_pss import FracturedRectanglePSS
from ._kernels.pvt.horizontal_anisotropic_pss import CenteredAnisotropicHorizontalPSS
from ._kernels.pvt.horizontal_partial_pss import CenteredPartialHorizontalPSS
from ._kernels.pvt.horizontal_pss import CenteredHorizontalPSS
from ._kernels.pvt.physical_typecurve_fit import RateObservation, fit_storage
from ._kernels.pvt.physical_typecurve_joint_fit import fit_productivity_storage
from ._kernels.pvt.physical_typecurve_observables import (
    CumulativeObservation, PressureObservation, fit_cumulative_productivity_storage,
    fit_pressure_storage)
from ._kernels.pvt.pressure_schedule import (PressureInterval, PressureState, ScheduleEvaluation,
                                             ScheduleUnits, evaluate_pressure_schedule)
from ._kernels.pvt.pss_material_balance import PSSState, pss_material_balance
from ._kernels.pvt.pss_variable import (ConstitutivePoint, VariablePSSResult, VariablePSSState,
                                        variable_pss)
from ._kernels.pvt.vertical_pss import VerticalPSS
from ._kernels.pvt.vertical_rectangle_pss import CenteredRectanglePSS
from ._kernels.pvt.wd_infinite_pressure import _pressure_step_tolerance, wd_infinite_pressure

from ._warnings import _warn_experimental, _warn_on_experimental_exports

__stability__ = "experimental"

__all__ = [
    "VerticalDisk", "VerticalRectangle", "HorizontalIsotropic", "HorizontalAnisotropic",
    "HorizontalPartial", "FracturedSlabs", "FracturedRectangle", "ConstantProductivity", "Well",
    "Productivity", "PSSState", "Forecast", "productivity", "forecast",
    "ConstitutivePoint", "VariablePSSState", "VariablePSSResult", "TabulatedOptions",
    "forecast_tabulated",
    "PressureInterval", "ScheduleUnits", "PressureState", "ScheduleEvaluation", "schedule",
    "RateObservation", "PressureObservation", "CumulativeObservation",
    "FitStorage", "FitProductivityAndStorage", "PhysicalFit", "fit",
    "RadialScales", "RadialRate", "PhysicalRate", "IntervalMean",
    "radial_rate", "radial_surface_rate", "radial_mean_rate",
    "InfiniteAquifer", "SealedAquifer", "AquiferSample", "AquiferResponse", "aquifer_response",
]

for _record in (RadialScales, ScheduleUnits, ConstitutivePoint, VariablePSSState,
                VariablePSSResult):
    _record.__module__ = __name__
    _record.__stability__ = "experimental" if _record in (RadialScales, ScheduleUnits) else "stable"

_SI = dict(permeability_unit="m2", length_unit="m", viscosity_unit="Pa*s")
_UNITS = dict(pressure_unit="Pa", volume_unit="m3", time_unit="s")


@dataclass(frozen=True, kw_only=True)
class VerticalDisk:
    """Vertical well at the center of a sealed disk, finite well radius."""
    __stability__ = "experimental"

    permeability_m2: float
    thickness_m: float
    viscosity_pa_s: float
    well_radius_m: float
    drainage_radius_m: float
    skin: float


@dataclass(frozen=True, kw_only=True)
class VerticalRectangle:
    """Small-radius vertical well at the center of a sealed rectangle, aspect 1 to 4."""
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
    """Infinite-conductivity fracture between two equal closed linear slabs."""
    __stability__ = "experimental"

    permeability_m2: float
    area_per_side_m2: float
    half_spacing_m: float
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
    __stability__ = "experimental"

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


@dataclass(frozen=True, kw_only=True)
class Forecast:
    productivity: Productivity
    states: tuple[PSSState, ...]


def productivity(well: Well) -> Productivity:
    """Return J in reservoir m³/(Pa·s), with resistance terms for geometry inputs."""
    if type(well) in _KERNELS or type(well) is ConstantProductivity:
        if type(well) is not VerticalRectangle:
            scope = f"wellkit.reservoir.productivity with {type(well).__name__}"
            _warn_experimental(f"{scope} is experimental and may change in any minor release.",
                               once=scope)
        return _productivity(well)
    raise WellkitError(f"expected a supported well record, got {type(well).__name__}",
                       code="unsupported_well", field="well")


productivity.__stability__ = "stable"


def _productivity(well: Well) -> Productivity:
    if type(well) is ConstantProductivity:
        j = well.productivity_m3_per_pa_s
        if type(j) not in (int, float) or not isfinite(j) or j < 0:
            raise WellkitError("invalid_productivity")
        return Productivity(well=well, productivity_m3_per_pa_s=float(j), terms={})
    kernel = _kernel_well(well)
    terms = {f.name: getattr(kernel, f.name) for f in fields(kernel)
             if not f.init and f.name != "productivity_m3_per_pa_s"}
    return Productivity(well=well, productivity_m3_per_pa_s=kernel.productivity_m3_per_pa_s,
                        terms=terms)


def forecast(well: Well, times_s, *, initial_pressure_pa: float, bottomhole_pressure_pa: float,
             storage_m3_per_pa: float) -> Forecast:
    """Closed-tank PSS forecast at constant bottomhole pressure with the well's constant J."""
    j = _productivity(well)
    states = pss_material_balance(
        times_s, initial_pressure_pa=initial_pressure_pa,
        bottomhole_pressure_pa=bottomhole_pressure_pa, storage_m3_per_pa=storage_m3_per_pa,
        productivity_m3_per_pa_s=j.productivity_m3_per_pa_s, **_UNITS)
    return Forecast(productivity=j, states=states)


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
        raise WellkitError(f"options must be a TabulatedOptions, got {type(options).__name__}",
                           code="invalid_options", field="options")
    return variable_pss(
        times_s, table=table, initial_pressure_pa=initial_pressure_pa,
        bottomhole_pressure_pa=bottomhole_pressure_pa,
        inventory_reference_pressure_pa=inventory_reference_pressure_pa, volume_basis="reservoir",
        **_UNITS, **{f.name: getattr(options, f.name) for f in fields(options)})


forecast_tabulated.__stability__ = "stable"


def schedule(queries, *, intervals, initial_pressure: float, storage: float,
             productivity: float, flow_mode: str, units: ScheduleUnits) -> ScheduleEvaluation:
    """Closed tank under contiguous step or linear-ramp bottomhole-pressure intervals."""
    return evaluate_pressure_schedule(
        initial_pressure=initial_pressure, storage=storage, productivity=productivity,
        intervals=intervals, kind="linear", queries=queries, flow_mode=flow_mode, units=units)


@dataclass(frozen=True, kw_only=True)
class FitStorage:
    """Fit storage S only; J stays fixed by the well geometry."""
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


def fit(observations, *, well: Well, parameters: FitStorage | FitProductivityAndStorage,
        initial_pressure_pa: float, bottomhole_pressure_pa: float,
        fit_start_s: float, fit_stop_s: float) -> PhysicalFit:
    """Bounded physical type-curve fit; the observation type picks rate, pressure or cumulative."""
    rows = tuple(_iterable(observations, "observations"))
    if not rows:
        raise WellkitError("insufficient_observations")
    observed, fitted = type(rows[0]), type(parameters)
    if observed not in (RateObservation, PressureObservation, CumulativeObservation) or \
            fitted not in (FitStorage, FitProductivityAndStorage):
        raise WellkitError("unsupported_fit")
    if (observed, fitted) in ((PressureObservation, FitProductivityAndStorage),
                              (CumulativeObservation, FitStorage)):
        raise WellkitError("unsupported_fit")
    kernel = _kernel_well(well)
    common = dict(geometry=kernel, initial_pressure_pa=initial_pressure_pa,
                  bottomhole_pressure_pa=bottomhole_pressure_pa, fit_start_s=fit_start_s,
                  fit_stop_s=fit_stop_s, storage_unit="m3/Pa", **_UNITS)
    if observed is RateObservation and fitted is FitStorage:
        r = fit_storage(rows, bounds_m3_per_pa=parameters.storage_bounds_m3_per_pa,
                        rate_unit="m3/s", **common)
        active = (("S_lower",) if r.at_lower_bound else ()) + (("S_upper",) if r.at_upper_bound else ())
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
            rows, productivity_bounds=parameters.productivity_bounds_m3_per_pa_s,
            storage_bounds=parameters.storage_bounds_m3_per_pa, rate_unit="m3/s",
            productivity_unit="m3/(Pa*s)", **common)
        residuals, unit, sse, rmse = r.residuals_m3_per_s, "m3/s", r.sse_m6_per_s2, r.rmse_m3_per_s
        observable = "rate_m3_per_s"
    elif observed is PressureObservation:
        r = fit_pressure_storage(rows, storage_bounds=parameters.storage_bounds_m3_per_pa,
                                 pressure_basis="absolute_reservoir_average", **common)
        residuals, unit, sse, rmse, observable = r.residuals, r.residual_unit, r.sse, r.rmse, r.observable
    else:
        r = fit_cumulative_productivity_storage(
            rows, productivity_bounds=parameters.productivity_bounds_m3_per_pa_s,
            storage_bounds=parameters.storage_bounds_m3_per_pa, productivity_unit="m3/(Pa*s)",
            volume_basis="reservoir_reference", cumulative_origin="model_time_zero", **common)
        residuals, unit, sse, rmse, observable = r.residuals, r.residual_unit, r.sse, r.rmse, r.observable
    return PhysicalFit(
        observable=observable, fitted_parameters=("S",) if fitted is FitStorage else ("J", "S"),
        well=replace(well, permeability_m2=r.geometry.permeability_m2),
        productivity_m3_per_pa_s=r.productivity_m3_per_pa_s, storage_m3_per_pa=r.storage_m3_per_pa,
        decay_per_s=r.decay_per_s, observations=r.observations, excluded_count=r.excluded_count,
        modeled_states=r.modeled_states, residuals=residuals, residual_unit=unit, sse=sse,
        rmse=rmse, active_bounds=r.active_bounds,
        relative_sensitivity_min=r.relative_sensitivity_min,
        relative_sensitivity_max=r.relative_sensitivity_max, informative=r.informative,
        status=r.status, evaluations=r.evaluations)


def radial_rate(t_d: float, *, relative_tolerance: float = 1e-8,
                max_evaluations: int = 20000) -> RadialRate:
    """Dimensionless constant-pwf radial rate q_D for 0.01 <= t_D <= 1e6, infinite exterior."""
    return _radial_rate(t_d, relative_tolerance=relative_tolerance,
                        max_evaluations=max_evaluations)


def radial_surface_rate(elapsed_s: float, *, scales: RadialScales,
                        relative_tolerance: float = 1e-8,
                        max_evaluations: int = 20000) -> PhysicalRate:
    """Surface rate in m3/s at an elapsed time, from explicit SI radial scales."""
    return _physical_rate(scales, elapsed_s, relative_tolerance=relative_tolerance,
                          max_evaluations=max_evaluations)


def radial_mean_rate(start_t_d: float, stop_t_d: float, *, relative_tolerance: float = 1e-8,
                     max_evaluations: int = 20000) -> IntervalMean:
    """Mean q_D over [start, stop] with both ends in [1, 1e6]."""
    return interval_mean(start_t_d, stop_t_d, relative_tolerance=relative_tolerance,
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
    atol: float = 3e-5
    rtol: float = 1e-5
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


def aquifer_response(times_d, *, inner_boundary: str,
                     exterior: InfiniteAquifer | SealedAquifer) -> AquiferResponse:
    """Dimensionless aquifer response: Wd for a pressure step, pD for a constant rate."""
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
                                    atol=exterior.atol, rtol=exterior.rtol,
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


_warn_on_experimental_exports(__name__)
