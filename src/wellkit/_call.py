"""JSON request boundary for the stable public operations."""

from collections.abc import Iterable
from datetime import date
from functools import cache
from inspect import signature
from math import isfinite
from typing import cast, get_args, get_origin, get_type_hints

from . import __version__, decline, diagnostics, diluent, fluids, multiphase, patterns, pcp
from . import production, production_clock, ratio_fit, reservoir, series, spatial
from . import statistical_decline, sweep, tubing, typewell, well
from ._errors import WellkitError
from ._kernels.decline.arps_monthly_audit import _ledger
from ._kernels.pvt.water_state import water_viscosity_kestin
from .serialize import _decode, to_dict

# The wheel contains only the library. Tests compare these entries with
# specs/catalog.toml, where the operation contracts are published.
_OPERATIONS = {
    "decline.compare_monthly_rate_curves": (decline.compare_monthly_rate_curves, 1),
    "decline.convert_decline": (decline.convert_decline, 1),
    "decline.effective_to_nominal": (decline.effective_to_nominal, 1),
    "decline.eur_sensitivity": (decline.eur_sensitivity, 1),
    "decline.fit_cumulative_time": (decline.fit_cumulative_time, 1),
    "decline.fit_interval_rate": (decline.fit_interval_rate, 1),
    "decline.fit_late": (decline.fit_late, 1),
    "decline.fit_monthly": (decline.fit_monthly, 1),
    "decline.fit_monthly_rate_window": (decline.fit_monthly_rate_window, 1),
    "decline.fit_rate_cumulative": (decline.fit_rate_cumulative, 1),
    "decline.fit_rate_time": (decline.fit_rate_time, 1),
    "decline.forecast": (decline.forecast, 1),
    "decline.forecast_to_limits": (decline.forecast_to_limits, 1),
    "decline.late_from_match": (decline.late_from_match, 1),
    "decline.nominal_to_effective": (decline.nominal_to_effective, 1),
    "decline.reanchor": (decline.reanchor, 1),
    "decline.scale_to_monthly_volume": (decline.scale_to_monthly_volume, 1),
    "decline.scale_to_rate": (decline.scale_to_rate, 1),
    "decline.solve_target_eur": (decline.solve_target_eur, 1),
    "diagnostics.chan_diagnostic": (diagnostics.chan_diagnostic, 1),
    "diagnostics.hall_plot": (diagnostics.hall_plot, 1),
    "diagnostics.hall_slope": (diagnostics.hall_slope, 1),
    "diluent.blend_density": (diluent.blend_density, 1),
    "diluent.diluent_for_api": (diluent.diluent_for_api, 1),
    "fluids.binary_gas_viscosity": (fluids.binary_gas_viscosity, 1),
    "fluids.gas_from_composition": (fluids.gas_from_composition, 1),
    "fluids.gas_from_gravity": (fluids.gas_from_gravity, 1),
    "fluids.gas_pseudocritical_mccain": (fluids.gas_pseudocritical_mccain, 1),
    "fluids.gas_volume_factor_from_z": (fluids.gas_volume_factor_from_z, 1),
    "fluids.gas_z_kareem": (fluids.gas_z_kareem, 1),
    "fluids.oil": (fluids.oil, 1),
    "fluids.oil_bubblepoint": (fluids.oil_bubblepoint, 1),
    "fluids.water": (fluids.water, 1),
    "fluids.water_saturated_volumetrics_mccain": (fluids.water_saturated_volumetrics_mccain, 1),
    "fluids.water_solution_gas_mccain": (fluids.water_solution_gas_mccain, 1),
    "fluids.water_viscosity_kestin": (water_viscosity_kestin, 1),
    "multiphase.forecast_gas": (multiphase.forecast_gas, 1),
    "multiphase.forecast_oil": (multiphase.forecast_oil, 1),
    "multiphase.forecast_gas_continuous": (multiphase.forecast_gas_continuous, 1),
    "multiphase.forecast_oil_continuous": (multiphase.forecast_oil_continuous, 1),
    "multiphase.water_cut": (multiphase.water_cut, 1),
    "patterns.aggregate_monthly": (patterns.aggregate_monthly, 1),
    "patterns.allocate_monthly": (patterns.allocate_monthly, 1),
    "patterns.assign_monthly": (patterns.assign_monthly, 1),
    "patterns.geodesic_geometry": (patterns.geodesic_geometry, 1),
    "patterns.planar_geometry": (patterns.planar_geometry, 1),
    "patterns.reconcile_monthly": (patterns.reconcile_monthly, 1),
    "pcp.displacement_from_geometry": (pcp.displacement_from_geometry, 1),
    "pcp.volumetric_efficiency": (pcp.volumetric_efficiency, 1),
    "production.compare_monthly": (production.compare_monthly, 1),
    "production.compare_monthly_or_persistence": (production.compare_monthly_or_persistence, 1),
    "production.forecast_monthly": (production.forecast_monthly, 1),
    "production.forecast_monthly_with_availability": (production.forecast_monthly_with_availability, 1),
    "production.persist_monthly": (production.persist_monthly, 1),
    "production.project_monthly_from_recent_rates": (production.project_monthly_from_recent_rates, 1),
    "production.volume_prediction_interval": (production.volume_prediction_interval, 1),
    "production_clock.prepare_interval_history": (production_clock.prepare_interval_history, 1),
    "production_clock.prepare_monthly_history": (production_clock.prepare_monthly_history, 1),
    "ratio_fit.compare_monthly_ratio_fits": (ratio_fit.compare_monthly_ratio_fits, 1),
    "ratio_fit.derive_monthly_ratios": (ratio_fit.derive_monthly_ratios, 1),
    "ratio_fit.fit_monthly_ratio": (ratio_fit.fit_monthly_ratio, 1),
    "ratio_fit.project_monthly_ratios": (ratio_fit.project_monthly_ratios, 1),
    "reservoir.aquifer_influx": (reservoir.aquifer_influx, 1),
    "reservoir.aquifer_response": (reservoir.aquifer_response, 1),
    "reservoir.fit": (reservoir.fit, 1),
    "reservoir.forecast": (reservoir.forecast, 1),
    "reservoir.forecast_tabulated": (reservoir.forecast_tabulated, 1),
    "reservoir.productivity": (reservoir.productivity, 1),
    "reservoir.radial_mean_rate": (reservoir.radial_mean_rate, 1),
    "reservoir.radial_rate": (reservoir.radial_rate, 1),
    "reservoir.radial_surface_rate": (reservoir.radial_surface_rate, 1),
    "series.average_daily_rate": (series.average_daily_rate, 1),
    "series.bourdet_derivative": (series.bourdet_derivative, 1),
    "series.combine_columns": (series.combine_columns, 1),
    "series.convert_series": (series.convert_series, 1),
    "series.cumulative_reduce": (series.cumulative_reduce, 1),
    "series.difference_dates": (series.difference_dates, 1),
    "series.discount_flows": (series.discount_flows, 1),
    "series.elapsed_time": (series.elapsed_time, 1),
    "series.fit_polynomial": (series.fit_polynomial, 1),
    "series.group_observations": (series.group_observations, 1),
    "series.integrate": (series.integrate, 1),
    "series.interpolate": (series.interpolate, 1),
    "series.log_time_grid": (series.log_time_grid, 1),
    "series.moving_reduce": (series.moving_reduce, 1),
    "series.observation_change": (series.observation_change, 1),
    "series.pearson": (series.pearson, 1),
    "series.r_squared": (series.r_squared, 1),
    "series.reduce_periods": (series.reduce_periods, 1),
    "series.reduce_values": (series.reduce_values, 1),
    "series.scale_series": (series.scale_series, 1),
    "series.select_dates": (series.select_dates, 1),
    "series.select_positions": (series.select_positions, 1),
    "series.shift_date": (series.shift_date, 1),
    "spatial.contours": (spatial.contours, 1),
    "spatial.convex_hull": (spatial.convex_hull, 1),
    "spatial.coverage_integral": (spatial.coverage_integral, 1),
    "spatial.interpolate": (spatial.interpolate, 1),
    "spatial.kriging_variance": (spatial.kriging_variance, 1),
    "spatial.mask_centers": (spatial.mask_centers, 1),
    "spatial.overlay": (spatial.overlay, 1),
    "spatial.polygon_area": (spatial.polygon_area, 1),
    "spatial.resample_bilinear": (spatial.resample_bilinear, 1),
    "spatial.subtract": (spatial.subtract, 1),
    "statistical_decline.objective": (statistical_decline.objective, 1),
    "sweep.allocate": (sweep.allocate, 1),
    "sweep.fronts": (sweep.fronts, 1),
    "sweep.isolated_radial_partition": (sweep.isolated_radial_partition, 1),
    "sweep.radial_travel_time": (sweep.radial_travel_time, 1),
    "sweep.trace": (sweep.trace, 1),
    "tubing.inflow_corners": (tubing.inflow_corners, 1),
    "typewell.align": (typewell.align, 1),
    "typewell.cohort_volumes": (typewell.cohort_volumes, 1),
    "typewell.empirical_cdf": (typewell.empirical_cdf, 1),
    "typewell.fill_events": (typewell.fill_events, 1),
    "typewell.fit_normal_cdf": (typewell.fit_normal_cdf, 1),
    "typewell.forecast_p50": (typewell.forecast_p50, 1),
    "typewell.monthly_percentiles": (typewell.monthly_percentiles, 1),
    "well.annulus_pressure": (well.annulus_pressure, 1),
    "well.annulus_pressure_two_levels": (well.annulus_pressure_two_levels, 1),
    "well.calibrate_inflow": (well.calibrate_inflow, 1),
    "well.inflow_rate": (well.inflow_rate, 1),
}

# Provide wire hints for parameters whose Python signatures predate annotations.
# The function still performs domain validation after conversion.
_NUMBER = float | None
_OBSERVATIONS = Iterable[tuple[date, _NUMBER]]
_KEYED_VALUES = Iterable[tuple[str | int | date, _NUMBER]]
_WIRE_HINTS = {
    "decline.compare_monthly_rate_curves": {
        "reports": Iterable[production_clock.MonthlyReport],
        "candidates": Iterable[decline.ArpsRateCandidate],
        "weights": tuple[tuple[date, float], ...] | None,
        "test_weights": tuple[tuple[date, float], ...] | None},
    "decline.fit_interval_rate": {"reports": Iterable[production_clock.IntervalReport],
                                  "periods": Iterable[series.Period],
                                  "weights": tuple[tuple[date, float], ...] | None},
    "decline.fit_monthly_rate_window": {"reports": Iterable[production_clock.MonthlyReport],
                                        "weights": tuple[tuple[date, float], ...] | None},
    "decline.fit_cumulative_time": {"points": Iterable[decline.CumulativeTimePoint]},
    "ratio_fit.compare_monthly_ratio_fits": {"test_weights": tuple[tuple[date, float], ...] | None},
    "decline.fit_late": {"points": Iterable[decline.RatePoint]},
    "decline.fit_monthly": {"history": Iterable[decline.MonthlyVolume]},
    "decline.fit_rate_time": {"points": Iterable[decline.RatePoint],
                              "weights": tuple[tuple[date, float], ...] | None},
    "decline.fit_rate_cumulative": {"points": Iterable[decline.CumulativePoint]},
    "decline.late_from_match": dict.fromkeys(("origin", "bdf_since", "at"), date),
    "series.group_observations": {"observations": Iterable[tuple[date, object]]},
    "series.pearson": {"left": _KEYED_VALUES, "right": _KEYED_VALUES},
    "series.select_dates": {"observations": _OBSERVATIONS, "dates": Iterable[date]},
    "series.select_positions": {"observations": _OBSERVATIONS},
}


@cache
def _binding(operation_id):
    function, _ = _OPERATIONS[operation_id]
    return signature(function), get_type_hints(function) | _WIRE_HINTS.get(operation_id, {})


def _validate_json(value, field):
    kind = type(value)
    if kind is dict and all(type(key) is str for key in value):
        for key, item in value.items():
            _validate_json(item, f"{field}.{key}")
    elif kind is list:
        for index, item in enumerate(value):
            _validate_json(item, f"{field}[{index}]")
    elif kind is float and not isfinite(value):
        raise WellkitError("request contains a non-finite number", code="non_finite_value",
                           field=field)
    elif kind not in (type(None), bool, int, float, str):
        raise WellkitError("request values must be JSON-safe", code="invalid_request",
                           field=field)


def _argument(value, hint, field):
    if get_origin(hint) is Iterable:
        hint = tuple[get_args(hint)[0], ...]
    try:
        return _decode(value, hint)
    except WellkitError as exc:
        if exc.field is None:
            exc.field = field
        raise


def _json_snapshot(value):
    """Keep the JSON-safe portion of a request without aliasing its containers."""
    try:
        _validate_json(value, "value")
    except (WellkitError, RecursionError):
        return None
    if type(value) not in (list, dict):
        return value
    root = value.copy()
    pending = [root]
    while pending:
        container = pending.pop()
        keys = container if type(container) is dict else range(len(container))
        for key in keys:
            child = container[key]
            if type(child) in (dict, list):
                container[key] = child.copy()
                pending.append(container[key])
    return root


def _early_monthly_audit(request, error):
    audit = {
        "schema_version": 1, "target": "measured_production", "clock": "calendar_days",
        "stage": "before_monthly_decisions", "status": "rejected", "fit": None,
        "code": error.code, "message": str(error), "anchor": None, "stop": None,
        "requested_start": _json_snapshot(request.get("start")),
        "requested_stop": _json_snapshot(request.get("stop")),
        "rows": [],
    }
    if "history" not in request:
        return audit
    history = request["history"]
    if (type(history) is dict and history.keys() == {"wellkit", "type", "data"}
            and history["type"] in ("list", "tuple")):
        history = history["data"]
    if type(history) is not list:
        audit["original_history"] = _json_snapshot(request["history"])
        return audit
    for index, item in enumerate(history):
        data = item.get("data") if type(item) is dict and item.get("type") == "decline.MonthlyVolume" else None
        if type(data) is not dict:
            data = {}
        audit["rows"].append({
            "month": _json_snapshot(data.get("month")),
            "input_index": index,
            "original_volume_bbl": _json_snapshot(data.get("volume_bbl")),
            "original_complete": _json_snapshot(data.get("complete")),
            "original_observation": _json_snapshot(item),
            "action": "withheld",
            "reason": error.code,
            "effective_volume_bbl": None,
        })
    return audit


def _experimental_option(field, type_name):
    return WellkitError(f"experimental_operation: {field} = {type_name}. "
                        "Expected an option with a stable call contract",
                        code="experimental_operation", field=field)


def _experimental_continuous_input(request):
    """Return (field, type) of an option the continuous forecasts accept only in Python.

    The codec does not register these records, so they are refused before decoding.
    """
    def kind(value):
        return value.get("type") if type(value) is dict else None

    for key in ("gor", "wor", "cgr", "wgr"):
        if kind(request.get(key)) == "multiphase.PowerRatio":
            return key, "PowerRatio"
    primary = request.get("primary")
    data = primary.get("data") if type(primary) is dict else None
    curve = kind(data.get("curve")) if type(data) is dict else None
    if curve in ("decline.SegmentedTHM", "decline.SmoothTHM"):
        return "primary.curve", curve.removeprefix("decline.")
    return None


def _experimental_rate_input(name, request):
    """Return (field, value) of an experimental option of the monthly and interval rate fits."""
    if name == "decline.fit_monthly_rate_window":
        for key in ("start_rule", "b_grid"):
            if request.get(key) is not None:
                return key, "latest_peak" if key == "start_rule" else "a grid of b"
    options = request.get("options")
    data = options.get("data") if type(options) is dict else None
    if type(data) is dict and data.get("method") == "soft_l1":
        if options.get("type") == "decline.TransformedRateOptions":
            return "options.method", "soft_l1 transformed rates"
        if request.get("b_bounds") is not None:
            return "options.method", "soft_l1 with b_bounds"
    return None


def _experimental_comparison_input(request):
    """Return (field, value) of an experimental input the codec cannot decode or name."""
    if request.get("start_rule") is not None:
        return "start_rule", "latest_peak"
    candidates = request.get("candidates")
    if type(candidates) is dict:
        candidates = candidates.get("data")
    for index, candidate in enumerate(candidates if type(candidates) is list else ()):
        if type(candidate) is dict and candidate.get("type") == "decline.DuongRateCandidate":
            return f"candidates[{index}]", "DuongRateCandidate"
    return None


def _experimental_candidate(candidates):
    """Return (field, value) of an experimental fit option inside decoded candidates."""
    for index, candidate in enumerate(candidates):
        if type(candidate) is not decline.ArpsRateCandidate:
            continue
        if candidate.b_grid is not None:
            return f"candidates[{index}].b_grid", "a grid of b"
        if getattr(candidate.options, "method", None) == "soft_l1":
            if type(candidate.options) is decline.TransformedRateOptions:
                return f"candidates[{index}].options.method", "soft_l1 transformed rates"
            if candidate.b_bounds is not None:
                return f"candidates[{index}].options.method", "soft_l1 with b_bounds"
    return None


def _lacks_neighbor_count(method):
    """Whether an interpolation method envelope omits ``max_neighbors`` entirely."""
    if type(method) is not dict or method.get("type") not in ("spatial.IDW", "spatial.ThinPlate",
                                                            "spatial.Kriging"):
        return False
    return type(method.get("data")) is dict and "max_neighbors" not in method["data"]


def call(operation_id: str, request: dict) -> dict:
    """Run a stable operation with JSON values keyed by Python parameter name."""
    name = operation_id if type(operation_id) is str else None
    operation = _OPERATIONS.get(name)
    response = {"operation": {"id": name, "contract": operation[1] if operation else None},
                "wellkit": __version__}
    if operation is None:
        error = WellkitError("unknown stable operation", code="unknown_operation", field="operation_id")
        return {"ok": False, "error": error.to_dict(), **response}

    function, _ = operation
    monthly_call = name == "decline.fit_monthly" and type(request) is dict
    diagnostics = monthly_call and request.get("diagnostics") is True
    window = None
    fit_inputs = {}
    try:
        if type(request) is not dict:
            raise WellkitError("request must be a JSON object", code="invalid_request", field="request")
        _validate_json(request, "request")
        request_args = request
        if monthly_call and "diagnostics" in request:
            request_args = request.copy()
            if type(request_args.pop("diagnostics")) is not bool:
                raise WellkitError("diagnostics must be a boolean", code="invalid_request",
                                   field="diagnostics")
        # The codec does not register Prior, so name the refusal before decoding rejects it.
        prior = request_args.get("prior")
        if (name == "statistical_decline.objective" and type(prior) is dict
                and prior.get("type") == "statistical_decline.Prior"):
            raise _experimental_option("prior", "Prior")
        if name.endswith("_continuous") and (refused := _experimental_continuous_input(request_args)):
            raise _experimental_option(*refused)
        if (name in ("decline.fit_interval_rate", "decline.fit_monthly_rate_window")
                and (refused := _experimental_rate_input(name, request_args))):
            raise _experimental_option(*refused)
        if (name == "decline.compare_monthly_rate_curves"
                and (refused := _experimental_comparison_input(request_args))):
            raise _experimental_option(*refused)
        # RansacControls has no record either, so refuse ransac before decoding.
        spec = request_args.get("spec")
        if (name == "decline.fit_rate_time" and type(spec) is dict
                and type(spec.get("data")) is dict):
            method = spec["data"].get("method")
            if method == "ransac":
                raise _experimental_option("spec.method", method)
            if method == "soft_l1" and request_args.get("b_bounds") is not None:
                raise _experimental_option("spec.method", "soft_l1 with b_bounds")
        if (name == "decline.fit_cumulative_time" and "b" in request_args
                and request_args["b"] is None):
            raise WellkitError("experimental_operation: b = null (free b) has no stable call "
                               "contract. Declare b, or fit rates with decline.fit_rate_time",
                               code="experimental_operation", field="b")
        if name == "fluids.oil" and request_args.get("dead_oil_viscosity_cp") is not None:
            raise _experimental_option("dead_oil_viscosity_cp", "a supplied value")
        # The codec would only say "unexpected fields"; name the missing one.
        if (name in ("spatial.interpolate", "spatial.kriging_variance")
                and _lacks_neighbor_count(request_args.get("method"))):
            raise WellkitError("invalid_options: method.max_neighbors is missing. Expected the number "
                               "of nearest samples to use, for example 8",
                               code="invalid_options", field="max_neighbors")
        parameters, hints = _binding(name)
        bound = parameters.bind(**request_args)
        arguments = {key: _argument(value, hints.get(key), key)
                     for key, value in bound.arguments.items()}
        for key, parameter in parameters.parameters.items():
            value = arguments.get(key, parameter.default)
            if getattr(type(value), "__stability__", None) == "experimental":
                raise _experimental_option(key, type(value).__name__)
        if (name == "decline.compare_monthly_rate_curves"
                and (refused := _experimental_candidate(arguments["candidates"]))):
            raise _experimental_option(*refused)
        if (name == "decline.eur_sensitivity"
                and getattr(arguments.get("options"), "method", None) in ("soft_l1", "ransac")):
            raise WellkitError("only method='ordinary' has a stable call contract",
                               code="experimental_operation", field="options.method")
        if diagnostics and type(arguments.get("spec")) is decline.FreeB:
            raise WellkitError("diagnostics is not available with decline.FreeB",
                               code="invalid_request", field="diagnostics")
        if diagnostics:
            window = {key: arguments.get(key) for key in ("history", "start", "stop")}

            def record_fit_inputs(rows, root_weights):
                months = (row.month for row in rows)
                fit_inputs.update(dict.fromkeys(months) if root_weights is None else
                                  zip(months, root_weights, strict=True))

            fitted = decline._fit_stable_monthly(
                **arguments, _on_fit_inputs=record_fit_inputs,
            )
            result = to_dict(_ledger(**window, fit_inputs=fit_inputs, fitted=fitted))
        else:
            result = to_dict(function(**arguments))
    except WellkitError as exc:
        error = exc
    except (TypeError, ValueError, AttributeError, ArithmeticError, RecursionError) as exc:
        error = WellkitError(str(exc), code="invalid_request")
    else:
        return {"ok": True, "result": result, **response}

    details = error.to_dict()
    if diagnostics:
        audit = None
        if window is not None:
            try:
                audit = to_dict(_ledger(**window, fit_inputs=fit_inputs, error=error))["data"]
            except (WellkitError, RecursionError):
                pass
        if audit is None:
            audit = _early_monthly_audit(request, error)
        context = cast(dict, details.setdefault("context", {}))
        context["monthly_audit"] = audit
    return {"ok": False, "error": details, **response}
