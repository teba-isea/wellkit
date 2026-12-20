"""JSON request boundary for the stable public operations."""

from collections.abc import Iterable
from datetime import date
from functools import cache
from inspect import signature
from math import isfinite
from typing import get_args, get_origin, get_type_hints

from . import __version__, decline, production, series, typewell
from ._errors import WellkitError
from .serialize import _decode, to_dict


# The wheel contains only the library. Tests compare these entries with
# specs/catalog.toml, where the operation contracts are published.
_OPERATIONS = {
    "decline.effective_to_nominal": (decline.effective_to_nominal, 1),
    "decline.fit_late": (decline.fit_late, 1),
    "decline.fit_monthly": (decline.fit_monthly, 1),
    "decline.fit_rate_cumulative": (decline.fit_rate_cumulative, 1),
    "decline.fit_rate_time": (decline.fit_rate_time, 1),
    "decline.forecast": (decline.forecast, 1),
    "decline.forecast_to_limits": (decline.forecast_to_limits, 1),
    "decline.late_from_match": (decline.late_from_match, 1),
    "decline.nominal_to_effective": (decline.nominal_to_effective, 1),
    "decline.reanchor": (decline.reanchor, 1),
    "decline.scale_to_monthly_volume": (decline.scale_to_monthly_volume, 1),
    "decline.scale_to_rate": (decline.scale_to_rate, 1),
    "production.compare_monthly": (production.compare_monthly, 1),
    "production.compare_monthly_or_persistence": (production.compare_monthly_or_persistence, 1),
    "production.forecast_monthly": (production.forecast_monthly, 1),
    "production.forecast_monthly_with_availability": (production.forecast_monthly_with_availability, 1),
    "production.persist_monthly": (production.persist_monthly, 1),
    "production.project_monthly_from_recent_rates": (production.project_monthly_from_recent_rates, 1),
    "production.volume_prediction_interval": (production.volume_prediction_interval, 1),
    "series.average_daily_rate": (series.average_daily_rate, 1),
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
    "typewell.align": (typewell.align, 1),
    "typewell.cohort_volumes": (typewell.cohort_volumes, 1),
    "typewell.empirical_cdf": (typewell.empirical_cdf, 1),
    "typewell.fill_events": (typewell.fill_events, 1),
    "typewell.fit_normal_cdf": (typewell.fit_normal_cdf, 1),
    "typewell.forecast_p50": (typewell.forecast_p50, 1),
    "typewell.monthly_percentiles": (typewell.monthly_percentiles, 1),
}

# Provide wire hints for parameters whose Python signatures predate annotations.
# The function still performs domain validation after conversion.
_NUMBER = float | None
_OBSERVATIONS = Iterable[tuple[date, _NUMBER]]
_KEYED_VALUES = Iterable[tuple[str | int | date, _NUMBER]]
_WIRE_HINTS = {
    "decline.fit_late": {"points": Iterable[decline.RatePoint]},
    "decline.fit_monthly": {"history": Iterable[decline.MonthlyVolume]},
    "decline.fit_rate_time": {"points": Iterable[decline.RatePoint]},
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
    try:
        if type(request) is not dict:
            raise WellkitError("request must be a JSON object", code="invalid_request", field="request")
        _validate_json(request, "request")
        parameters, hints = _binding(name)
        bound = parameters.bind(**request)
        arguments = {key: _argument(value, hints.get(key), key)
                     for key, value in bound.arguments.items()}
        for key, value in arguments.items():
            if getattr(type(value), "__stability__", None) == "experimental":
                raise WellkitError("experimental options have no stable call contract",
                                   code="experimental_operation", field=key)
        result = to_dict(function(**arguments))
    except WellkitError as error:
        return {"ok": False, "error": error.to_dict(), **response}
    except (TypeError, ValueError, AttributeError, ArithmeticError, RecursionError) as exc:
        error = WellkitError(str(exc), code="invalid_request")
        return {"ok": False, "error": error.to_dict(), **response}
    return {"ok": True, "result": result, **response}
