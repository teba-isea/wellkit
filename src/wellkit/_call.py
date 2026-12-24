"""JSON request boundary for the stable public operations."""

from collections.abc import Iterable
from datetime import date
from functools import cache
from inspect import signature
from math import isfinite
from typing import cast, get_args, get_origin, get_type_hints

from . import __version__, decline, production_clock, series
from ._errors import WellkitError
from ._kernels.decline.arps_monthly_audit import _ledger
from ._registry import OPERATIONS
from ._removed import refuse_removed_name, without_removed_arguments
from ._warnings import _record_experimental_use
from .serialize import _ENVELOPE_KEYS, _VALUE_TYPES, _decode, _export, _say_where, to_dict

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
    function = _export(operation_id)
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
        _say_where(exc, field)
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


def _experimental_option(field, shown):
    return WellkitError(f"experimental_operation: {field} = {shown}. "
                        "Expected an option with a stable call contract",
                        code="experimental_operation", field=field)


def _opened(value):
    """The request as the codec will read it, with plain values taken out of their envelopes.

    ``{"type": "str", "data": "ransac", ...}`` decodes to ``"ransac"``, so an option has to be
    looked for after opening it.
    """
    if type(value) is list:
        return [_opened(item) for item in value]
    if type(value) is not dict:
        return value
    if value.keys() == _ENVELOPE_KEYS and type(value["type"]) is str and value["type"] in _VALUE_TYPES:
        return _opened(value["data"])
    return {key: _opened(item) for key, item in value.items()}


def _refuse_options(options, request, opened):
    """Raise for the first declared experimental option that the request selects, as sent or opened.

    As sent, an option given as an enveloped null still counts as given.
    """
    for option in options:
        if option.find is not None and (found := option.find(request) or option.find(opened)):
            raise _experimental_option(*found)


def _lacks_neighbor_count(method):
    """Whether an interpolation method envelope omits ``max_neighbors`` entirely."""
    if type(method) is not dict or method.get("type") not in ("spatial.IDW", "spatial.ThinPlate",
                                                            "spatial.Kriging"):
        return False
    return type(method.get("data")) is dict and "max_neighbors" not in method["data"]


def call(operation_id: str, request: dict) -> dict:
    """Run a stable operation with JSON values keyed by Python parameter name."""
    name = operation_id if type(operation_id) is str else None
    operation = OPERATIONS.get(name)
    if operation is not None and operation.tier != "stable":
        operation = None
    response = {"operation": {"id": name, "contract": operation.contract if operation else None},
                "wellkit": __version__}
    if operation is None:
        error = WellkitError("unknown stable operation", code="unknown_operation", field="operation_id")
        try:
            refuse_removed_name(name)
        except WellkitError as gone:
            gone.field, error = "operation_id", gone
        return {"ok": False, "error": error.to_dict(), **response}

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
        request_args = without_removed_arguments(name, request_args, _opened)
        opened = _opened(request_args) if operation.refuses else {}
        _refuse_options((option for option in operation.refuses if not option.decoded), request_args, opened)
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
        _refuse_options((option for option in operation.refuses if option.decoded), request_args, opened)
        # The registry should have refused these. Its tests fail if a record gets this far.
        for key, parameter in parameters.parameters.items():
            value = arguments.get(key, parameter.default)
            if getattr(type(value), "__stability__", None) == "experimental":
                raise _experimental_option(key, type(value).__name__)
        if diagnostics and type(arguments.get("spec")) is decline.FreeB:
            raise WellkitError("diagnostics is not available with decline.FreeB",
                               code="invalid_request", field="diagnostics")
        with _record_experimental_use() as used:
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
                result = to_dict(_export(name)(**arguments))
        if used:
            raise WellkitError(f"experimental_operation: {used[0]}", code="experimental_operation")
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
